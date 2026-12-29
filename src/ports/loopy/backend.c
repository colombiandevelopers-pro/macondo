/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Casio Loopy (SH7021, 256x224, 8bpp palette bitmap layer). GPL-2.0.
 *
 * The game renders into a 256x224 8-bit canvas in work RAM (0x09000000-
 * 0x0907FFFF). Each present DMA-copies the canvas into the hidden page of the
 * RH-7500 8bpp bitmap VRAM (two 256x256 pages, 0x0C000000 / 0x0C010000),
 * waits for vertical blank and flips pages with a single BM_SCROLLY store.
 * Palette index 0 is the black backdrop/transparent colour, index 1 is the
 * diagnostic white and the rest are the project's RGB555 colours emitted by
 * tools/make_console_assets.py. Input reads the raw gamepad VDP registers
 * (D-pad, Start = ENTER, A = FIRE). */
#include <stdint.h>
#include <string.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define LOOPY_W 256u
#define LOOPY_H 224u
#define LOOPY_STRIDE 256u
#define LOOPY_WHITE 1u

#define VDP_BASE          0x0C000000u
#define VDP_BITMAP        0x0C000000u
#define VDP_PALETTE       0x0C051000u
#define VDP_MODE          0x0C058000u
#define VDP_VCOUNT        0x0C058004u
#define VDP_BM_SCROLLX    0x0C059000u
#define VDP_BM_SCROLLY    0x0C059008u
#define VDP_BM_SCREENX    0x0C059010u
#define VDP_BM_SCREENY    0x0C059018u
#define VDP_BM_WIDTH      0x0C059020u
#define VDP_BM_HEIGHT     0x0C059028u
#define VDP_BM_CTRL       0x0C059030u
#define VDP_BM_SUBPAL     0x0C059040u
#define VDP_BLEND         0x0C05B000u
#define VDP_LAYER_CTRL    0x0C05B002u
#define VDP_SCREENPRIO    0x0C05B004u
#define VDP_BACKDROP_B    0x0C05B006u
#define VDP_BACKDROP_A    0x0C05B008u
#define VDP_GAMEPAD0      0x0C05D010u
#define VDP_GAMEPAD1      0x0C05D012u
#define DMA_SAR0          0x05FFFF40u
#define DMA_DAR0          0x05FFFF44u
#define DMA_DMAOR         0x05FFFF48u
#define DMA_TCR0          0x05FFFF4Au
#define DMA_CHCR0         0x05FFFF4Eu

#define V8(a)  (*(volatile uint8_t *)(uintptr_t)(a))
#define V16(a) (*(volatile uint16_t *)(uintptr_t)(a))
#define V32(a) (*(volatile uint32_t *)(uintptr_t)(a))

static uint8_t canvas[LOOPY_H * LOOPY_STRIDE] __attribute__((aligned(4)));
static uint16_t frame_clock;
static uint8_t back_page;
static uint8_t clear_pending;

static void wait_vblank(void)
{
    while (V16(VDP_VCOUNT) & 0x100u) {}
    while (!(V16(VDP_VCOUNT) & 0x100u)) {}
}

static void dma_wait(void)
{
    volatile uint32_t spin = 0;
    while (!(V16(DMA_CHCR0) & 0x0002u) && spin < 100000u) spin++;
}

static void dma_copy_bytes(void *dst, const void *src, uint32_t count)
{
    V32(DMA_SAR0) = (uint32_t)(uintptr_t)src;
    V32(DMA_DAR0) = (uint32_t)(uintptr_t)dst;
    V16(DMA_TCR0) = (uint16_t)count;
    V16(DMA_CHCR0) = 0x5C11u; /* auto-request burst, byte, both increment */
    dma_wait();
}

static void dma_copy_words(void *dst, const void *src, uint32_t words)
{
    V32(DMA_SAR0) = (uint32_t)(uintptr_t)src;
    V32(DMA_DAR0) = (uint32_t)(uintptr_t)dst;
    V16(DMA_TCR0) = (uint16_t)words;
    V16(DMA_CHCR0) = 0x5C19u; /* auto-request burst, word, both increment */
    dma_wait();
}

static void ensure_cleared(void)
{
    if (!clear_pending) return;
    memset(canvas, 0, sizeof(canvas));
    clear_pending = 0;
}

void console_video_init(void)
{
    uint16_t i;
    V16(VDP_MODE) = 0x0010u;       /* 224-line display, gamepad scan enable */
    for (i = 0; i < 256u; i++)
        V16(VDP_PALETTE + (uint32_t)i * 2u) = console_loopy_palette[i];
    V16(VDP_BM_SCROLLX) = 0;
    V16(VDP_BM_SCROLLY) = 0;       /* page 0 visible initially */
    V16(VDP_BM_SCREENX) = 0;
    V16(VDP_BM_SCREENY) = 0;
    V16(VDP_BM_WIDTH) = LOOPY_W - 1u;
    V16(VDP_BM_HEIGHT) = LOOPY_H - 1u;
    V16(VDP_BM_CTRL) = 1;          /* 8bpp shared 256x512 bitmap pages */
    V16(VDP_BM_SUBPAL) = 0;
    V16(VDP_BLEND) = 0;
    V16(VDP_SCREENPRIO) = 0x40;    /* screen A enable, priority mode 4 */
    V16(VDP_BACKDROP_B) = 0;
    V16(VDP_BACKDROP_A) = console_loopy_palette[0];
    V16(DMA_DMAOR) = 1;            /* DMAC master enable */
    V16(VDP_LAYER_CTRL) = 0xAA04;  /* screens A + bitmap layer BM0 only */
    memset(canvas, 0, sizeof(canvas));
    clear_pending = 0;
    frame_clock = 0;
    back_page = 1;
    wait_vblank();                 /* let the controller matrix scan settle */
}

void console_video_shutdown(void)
{
    V16(VDP_LAYER_CTRL) = 0;
}

void console_video_begin(void)
{
    clear_pending = 1;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    unsigned row;
    int s = scroll;
    int max_scroll;
    if (!image || !image->pixels || image->width < LOOPY_W) return;
    if (image->height < (uint16_t)(MACO_CAM_Y + LOOPY_H)) return;
    max_scroll = (int)image->width - (int)LOOPY_W;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    for (row = 0; row < LOOPY_H; row++) {
        const uint8_t *src = image->pixels +
            (uint32_t)(MACO_CAM_Y + row) * image->width + (unsigned)s;
        dma_copy_bytes(canvas + row * LOOPY_STRIDE, src, LOOPY_W);
    }
    clear_pending = 0;
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    int dx0, dx1, dy0, dy1, dy;
    uint32_t stride;
    const uint8_t *src;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width ||
        (uint32_t)sy + height > image->height) return;
    if ((int)x >= (int)LOOPY_W || (int)y >= (int)LOOPY_H ||
        (int)x + (int)width <= 0 || (int)y + (int)height <= 0) return;
    ensure_cleared();
    dx0 = x < 0 ? -(int)x : 0;
    dx1 = ((int)x + (int)width > (int)LOOPY_W) ? (int)LOOPY_W - (int)x : (int)width;
    dy0 = y < 0 ? -(int)y : 0;
    dy1 = ((int)y + (int)height > (int)LOOPY_H) ? (int)LOOPY_H - (int)y : (int)height;
    stride = image->width;
    src = image->pixels;
    for (dy = dy0; dy < dy1; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1u - dy) : (unsigned)dy;
        const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
        uint8_t *drow = canvas + (unsigned)((int)y + dy) * LOOPY_STRIDE;
        int dx;
        for (dx = dx0; dx < dx1; dx++) {
            unsigned px = (flip & 1u) ? (unsigned)(width - 1u - dx) : (unsigned)dx;
            uint8_t pixel = srow[sx + px];
            if (pixel) drow[(int)x + dx] = pixel;
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    (void)color;
    if (!text) return;
    ensure_cleared();
    while (*text && x < (int16_t)LOOPY_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits = glyph[row];
            int col;
            if (!bits || py < 0 || py >= (int)LOOPY_H) continue;
            for (col = 0; col < 8; col++) {
                int px = (int)x + col;
                if (px < 0 || px >= (int)LOOPY_W) continue;
                if (bits & (0x80u >> col))
                    canvas[(unsigned)py * LOOPY_STRIDE + (unsigned)px] = LOOPY_WHITE;
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha)
{
    (void)red; (void)green; (void)blue; (void)alpha;
}

void console_video_present(void)
{
    ensure_cleared();
    dma_copy_words((void *)(uintptr_t)(VDP_BITMAP + (back_page ? 0x10000u : 0u)),
                   canvas, (LOOPY_W * LOOPY_H) / 2u);
    wait_vblank();
    V16(VDP_BM_SCROLLY) = back_page ? 0x0100u : 0x0000u;
    back_page = (uint8_t)(back_page ^ 1u);
    frame_clock++;
}

uint16_t console_input_poll_ex(void)
{
    uint16_t keys = 0;
    uint16_t pad0 = V16(VDP_GAMEPAD0);
    uint16_t pad1 = V16(VDP_GAMEPAD1);
    if (pad1 & 0x0001u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad1 & 0x0002u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad1 & 0x0004u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad1 & 0x0008u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad0 & 0x0100u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* A */
    if (pad0 & 0x0800u) keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* B */
    if (pad0 & 0x0002u) keys |= (uint16_t)(1u << HAL_KEY_ENTER);  /* Start */
    if (pad0 & 0x0400u) keys |= (uint16_t)(1u << HAL_KEY_SELECT); /* C */
    if (pad0 & 0x0200u) keys |= (uint16_t)(1u << HAL_KEY_X);      /* D */
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60u; }

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
