/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PC-FX (NEC V810) backend. GPL-2.0.
 *
 * Software rendering into a 256x240 8-bit palettized framebuffer in main RAM,
 * uploaded each frame into KING BG0's 256-color linear bitmap (KRAM CG area,
 * 256x256 pixels).  The 3-3-2 RGB cube is converted to the Tetsu Y8U4V4
 * palette.  Tetsu is configured for 262 lines, 5 MHz dot clock (256x232/240
 * visible), KING BG0 shown, 7up/RAINBOW hidden.  Input uses the FX-PAD serial
 * latch on ports 0x00/0x40 and audio is handled by the SoundBox PSG driver. */
#include <stdint.h>
#include <stddef.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "maco_rt.h"
#include "game_console_font.h"

#define PCFX_W 256u
#define PCFX_H 240u
#define PCFX_Y_OFFSET 4u
#define PCFX_MAX_ROWS (PCFX_H - PCFX_Y_OFFSET)

#define FB_BYTES (PCFX_W * PCFX_H)
#define FB_HALFWORDS (FB_BYTES / 2u)

/* Port-mapped PC-FX hardware (mapped in the 0x80000000 I/O window). */
#define KING_DATA16 (*(volatile uint16_t *)0x80000604u)
#define KING_DATA16H (*(volatile uint16_t *)0x80000606u)
#define VCE_INDEX   (*(volatile uint16_t *)0x80000300u)
#define VCE_DATA    (*(volatile uint16_t *)0x80000304u)
#define PAD_CONTROL (*(volatile uint16_t *)0x80000000u)
#define PAD_STATUS  (*(volatile uint16_t *)0x80000000u)
#define PAD_DATA    (*(volatile uint16_t *)0x80000040u)

static uint8_t fb[FB_BYTES];
static uint16_t frame_clock;
/* Two 256x256 8-bit bitmaps in KRAM page 0: CG address 0 and 32 (units of
 * 1024 halfwords).  The frame is uploaded into the hidden one and BG0 is
 * switched during VBlank, so the display never scans a half-written frame. */
#define KRAM_BUFFER_CG 32u
static uint8_t shown_buffer;

static inline void king_w16(unsigned reg, uint16_t value) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
    KING_DATA16 = value;
}

static inline void king_w32(unsigned reg, uint32_t value) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
    KING_DATA16 = (uint16_t)(value & 0xFFFFu);
    KING_DATA16H = (uint16_t)(value >> 16);
}

static inline void king_select(unsigned reg) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
}

static inline void vce_w16(unsigned reg, uint16_t value) {
    VCE_INDEX = (uint16_t)reg;
    VCE_DATA = value;
}

static inline uint8_t rgb555_to_index(uint16_t p) {
    unsigned r = (p >> 11) & 31u;
    unsigned g = (p >> 6) & 31u;
    unsigned b = (p >> 1) & 31u;
    return (uint8_t)(((r >> 2) << 5) | ((g >> 2) << 2) | (b >> 3));
}

static void build_palette(void) {
    VCE_INDEX = 1;
    VCE_DATA = 0; /* palette write offset = entry 0 */
    VCE_INDEX = 2; /* palette data port; auto-advances after each write */
    for (unsigned i = 0; i < 256u; i++) {
        unsigned r3 = (i >> 5) & 7u;
        unsigned g3 = (i >> 2) & 7u;
        unsigned b2 = i & 3u;
        int r = (int)(r3 * 255u / 7u);
        int g = (int)(g3 * 255u / 7u);
        int b = (int)(b2 * 255u / 3u);
        int y = (77 * r + 150 * g + 29 * b) >> 8;
        int u = ((-43 * r - 85 * g + 128 * b) >> 8) + 128;
        int v = ((128 * r - 107 * g - 21 * b) >> 8) + 128;
        if (y < 0) y = 0; else if (y > 255) y = 255;
        if (u < 0) u = 0; else if (u > 255) u = 255;
        if (v < 0) v = 0; else if (v > 255) v = 255;
        VCE_DATA = (uint16_t)((y << 8) | ((u >> 4) << 4) | (v >> 4));
    }
}

static void upload_framebuffer(uint8_t buffer) {
    uint32_t base = (uint32_t)buffer * KRAM_BUFFER_CG * 1024u;
    king_w32(0x0C, base);                 /* KRAM read address */
    king_w32(0x0D, base | (1u << 18));    /* KRAM write address, increment 1 */
    king_select(0x0E);          /* data port */
    volatile uint16_t *dst = &KING_DATA16;
    for (unsigned i = 0; i < FB_HALFWORDS; i++) {
        unsigned p0 = fb[i * 2u];
        unsigned p1 = fb[i * 2u + 1u];
        *dst = (uint16_t)((p0 << 8) | p1);
    }
}

static void video_hw_init(void) {
    /* Stop display while setting up and clear leftover BIOS VCE state. */
    vce_w16(0, 0);
    for (unsigned reg = 4; reg <= 0x15u; reg++) vce_w16(reg, 0);
    vce_w16(0xA, 0x00FF);
    vce_w16(0xB, 0x00FF);
    vce_w16(0xC, 0x00FF);
    vce_w16(4, 0); /* 7up BG palette offset */
    vce_w16(5, 0); /* KING palettes */
    vce_w16(6, 0);
    vce_w16(7, 0); /* RAINBOW palette */
    vce_w16(8, 0);
    vce_w16(9, 1); /* Tetsu priority: KING BG0 visible */
    build_palette();

    king_w32(0x0F, 0);          /* PageSetting: KING BG page 0 */
    king_w16(0x10, 0x0003);     /* BG0 = 256-color mode, BG1-3 disabled */
    king_w16(0x12, 0x0004);     /* KING BG0 priority = foremost */
    king_w16(0x20, 0);          /* BAT address 0 (unused in linear mode) */
    king_w16(0x21, 0);          /* CG address 0 (linear bitmap base) */
    king_w16(0x2C, 0x8888);     /* BG0 256x256 main and sub size */
    king_w16(0x30, 0);          /* X scroll */
    king_w16(0x31, 0);          /* Y scroll */

    /* Microprogram: 4 CG fetch entries for BG0 (bytes 0-3 of each 4-halfword
     * group), followed by NOPs. */
    king_w16(0x13, 0);
    king_w16(0x14, 0x0000);
    king_w16(0x14, 0x0001);
    king_w16(0x14, 0x0002);
    king_w16(0x14, 0x0003);
    for (unsigned i = 4; i < 16u; i++) king_w16(0x14, 0x0100);
    king_w16(0x15, 1);          /* enable microprogram */

    /* 262 lines, 5 MHz dot clock (256 pixels), 256-color BG depth, BG0 on. */
    vce_w16(0, 0x0441);
}

static void show_buffer(uint8_t buffer) {
    uint16_t cg = (uint16_t)(buffer * KRAM_BUFFER_CG);
    king_w16(0x21, cg);         /* BG0 main CG address */
    king_w16(0x23, cg);         /* BG0 sub CG address */
    shown_buffer = buffer;
}

/* VCE status (0x80000300): bits 13-5 are the raster counter; lines 22-261
 * are the active display, 262 and 0-21 are vertical blanking. */
static void wait_vblank(void) {
    unsigned timeout = 200000u;
    while (--timeout) {
        unsigned line = (VCE_INDEX >> 5) & 0x1FFu;
        if (line < 22u || line >= 262u) break;
    }
}

void console_video_init(void) {
    for (unsigned i = 0; i < FB_BYTES; i++) fb[i] = 0;
    video_hw_init();
    upload_framebuffer(0);
    upload_framebuffer(1);
    show_buffer(0);
    frame_clock = 0;
}

void console_video_shutdown(void) {
    vce_w16(0, 0);
}

void console_video_begin(void) {
    /* Sky blue 3-3-2 index matching rgba(88, 176, 248): (2<<5)|(5<<2)|3 = 0x57. */
    for (unsigned i = 0; i < FB_BYTES / 4u; i++) ((uint32_t *)fb)[i] = 0x57575757u;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < PCFX_W) return;
    int s = scroll;
    int max_scroll = (int)image->width - (int)PCFX_W;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    unsigned stride = image->width;
    const uint16_t *src = image->pixels + s;
    unsigned rows = image->height < MACO_VIEW_H ? image->height : MACO_VIEW_H;
    for (unsigned row = 0; row < rows; row++) {
        unsigned fy = row + PCFX_Y_OFFSET;
        if (fy >= PCFX_H) break;
        const uint16_t *sp = src + (unsigned)((int)MACO_CAM_Y + (int)row) * stride;
        uint8_t *dst = fb + fy * PCFX_W;
        for (unsigned x = 0; x < PCFX_W; x++) {
            uint16_t p = sp[x];
            dst[x] = p ? rgb555_to_index(p) : 0;
        }
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int right = (int)x + (int)width > (int)PCFX_W ? (int)PCFX_W - x : (int)width;
    int top = y < 0 ? -y : 0;
    int bottom = (int)y + (int)height > (int)PCFX_H ? (int)PCFX_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    unsigned stride = image->width;
    const uint16_t *src = image->pixels;
    for (int dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1u - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        int fy = (int)y + dy + (int)PCFX_Y_OFFSET;
        if (fy < 0 || fy >= (int)PCFX_H) continue;
        uint8_t *drow = fb + (unsigned)fy * PCFX_W;
        if (flip == 0) {
            for (int dx = left; dx < right; dx++) {
                uint16_t p = srow[sx + (unsigned)dx];
                if (p) drow[x + dx] = rgb555_to_index(p);
            }
        } else {
            for (int dx = left; dx < right; dx++) {
                unsigned px = (flip & 1u) ? (unsigned)(width - 1u - dx) : (unsigned)dx;
                uint16_t p = srow[sx + px];
                if (p) drow[x + dx] = rgb555_to_index(p);
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < (int)PCFX_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        for (unsigned row = 0; row < 8u; row++) {
            int py = (int)y + (int)row + (int)PCFX_Y_OFFSET;
            if (py < 0 || py >= (int)PCFX_H) continue;
            unsigned bits = glyph[row];
            if (!bits) continue;
            uint8_t *drow = fb + (unsigned)py * PCFX_W;
            for (unsigned col = 0; col < 8u; col++) {
                int px = (int)x + (int)col;
                if (px < 0 || px >= (int)PCFX_W) continue;
                if (bits & (0x80u >> col)) drow[px] = 0xFFu; /* white */
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    (void)red; (void)green; (void)blue; (void)alpha;
}

void console_video_present(void) {
    uint8_t hidden = (uint8_t)(shown_buffer ^ 1u);
    upload_framebuffer(hidden);
    wait_vblank();
    show_buffer(hidden);
    frame_clock++;
}

uint8_t console_input_poll(void) {
    uint16_t pad = 0;
    /* Clear the trigger bit before setting it so the latch edge fires even if
     * the BIOS left the pad control register armed. */
    PAD_CONTROL = 0;
    PAD_CONTROL = 7;
    unsigned timeout = 20000u;
    while (!(PAD_STATUS & 0x8u) && --timeout) { }
    pad = PAD_DATA;
    PAD_CONTROL = 0;
    /* FX-PAD serial word (Mednafen/Beetle pcfx/input/gamepad.cpp; bits 28-31
     * hold the device ID 0xF):
     *   0=I, 1=II, 2=III, 3=IV, 4=V, 5=VI, 6=SELECT, 7=RUN,
     *   8=UP, 9=RIGHT, 10=DOWN, 11=LEFT, 12=MODE1, 14=MODE2.
     * Beetle maps RetroPad A->I, B->II, X->III, Y->IV, L->V, R->VI. */
    uint8_t keys = 0;
    if (pad & (1u << 8))  keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (pad & (1u << 10)) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (pad & (1u << 11)) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (pad & (1u << 9))  keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (pad & (1u << 0))  keys |= (uint8_t)(1u << HAL_KEY_FIRE);   /* I: jump */
    if (pad & (1u << 1))  keys |= (uint8_t)(1u << HAL_KEY_ESC);    /* II: run/fire */
    if (pad & (1u << 7))  keys |= (uint8_t)(1u << HAL_KEY_ENTER);  /* RUN */
    if (pad & (1u << 6))  keys |= (uint8_t)(1u << HAL_KEY_SELECT); /* SELECT */
    /* HAL_KEY_X/Y/L/R (bits 8-11) do not fit the 8-bit console input word. */
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60u; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {0, 0, 0, 0, 0};
    return canvas;
}

int main(void) {
    maco_run();
    return 0;
}
