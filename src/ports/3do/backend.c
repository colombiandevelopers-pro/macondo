/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native 3DO (ARM60, Portfolio OS) backend. GPL-2.0.
 *
 * Uses the public Portfolio graphics folio (CreateBasicDisplay) for a
 * double-buffered 320x240 NTSC display. The game draws into a 320x240
 * 15-bit RGB software canvas (320x240) which is converted each frame into
 * the 3DO left/right paired 16-bit frame buffer words (even row in the high
 * half, odd row in the low half). Input is read with the Portfolio control
 * pad API. Audio lives in audio.c (square.dsp synthesis oscillators). */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "maco_rt.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#include "displayutils.h"
#include "graphics.h"
#include "io.h"
#include "controlpad.h"
#include "event.h"

#define DO_W 320u
#define DO_H 240u
#define DO_PIXELS (DO_W * DO_H)

static ScreenContext sc;
static Item vbl_ioreq;
static uint8_t video_ok;
static int cur_screen;
static union {
    uint32_t words[DO_PIXELS / 2u];
    uint16_t pix[DO_PIXELS];
} canvas;
static uint16_t overlay_lut[32768];
static uint16_t frame_clock;

static void clear_canvas(void) {
    unsigned i;
    for (i = 0; i < DO_PIXELS / 2u; i++) canvas.words[i] = 0;
}

void console_video_init(void) {
    int i;
    Item disp;
    for (i = 0; i < (int)DO_PIXELS; i++) canvas.pix[i] = 0;
    video_ok = 0;
    cur_screen = 0;
    frame_clock = 0;
    InitControlPad(1);
    disp = CreateBasicDisplay(&sc, DI_TYPE_NTSC, 2);
    if (disp < 0) return;
    for (i = 0; i < (int)sc.sc_NumScreens; i++) {
        DisableHAVG(sc.sc_ScreenItems[i]);
        DisableVAVG(sc.sc_ScreenItems[i]);
    }
    vbl_ioreq = CreateVBLIOReq();
    DisplayScreen(sc.sc_ScreenItems[0], 0);
    video_ok = 1;
}

void console_video_shutdown(void) {
    if (!video_ok) return;
    if (vbl_ioreq >= 0) DeleteVBLIOReq(vbl_ioreq);
    DeleteBasicDisplay(&sc);
    video_ok = 0;
}

void console_video_begin(void) {
    clear_canvas();
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    unsigned row, x;
    int s, max_scroll;
    if (!image || !image->pixels || image->width < DO_W) return;
    max_scroll = (int)image->width - (int)DO_W;
    s = scroll;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    for (row = 0; row < DO_H; row++) {
        unsigned sy = (unsigned)MACO_CAM_Y + row;
        uint16_t *dst = canvas.pix + row * DO_W;
        if (sy >= image->height) {
            for (x = 0; x < DO_W / 2u; x++) canvas.words[row * (DO_W / 2u) + x] = 0;
            continue;
        }
        {
            const uint16_t *src = image->pixels + (uint32_t)sy * image->width + (unsigned)s;
            uint32_t *dstw = canvas.words + row * (DO_W / 2u);
            if (((uintptr_t)src & 3u) == 0u && ((uintptr_t)dstw & 3u) == 0u) {
                const uint32_t *srcw = (const uint32_t *)(const void *)src;
                for (x = 0; x < DO_W / 2u; x++) {
                    uint32_t w = srcw[x];
                    dstw[x] = (w >> 1) & 0x7FFF7FFFu;
                }
            } else {
                for (x = 0; x < DO_W; x++) {
                    uint16_t p = src[x];
                    dst[x] = (p & 1u) ? (uint16_t)(p >> 1) : 0u;
                }
            }
        }
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    int left, top, right, bottom, dy, dx;
    unsigned stride;
    const uint16_t *src;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    left = x < 0 ? -x : 0;
    top = y < 0 ? -y : 0;
    right = (int)x + (int)width > (int)DO_W ? (int)DO_W - x : (int)width;
    bottom = (int)y + (int)height > (int)DO_H ? (int)DO_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    stride = image->width;
    src = image->pixels;
    for (dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        uint16_t *drow = canvas.pix + (uint32_t)(y + dy) * DO_W;
        if (flip == 0) {
            for (dx = left; dx < right; dx++) {
                uint16_t p = srow[sx + (unsigned)dx];
                if (p & 1u) drow[x + dx] = (uint16_t)(p >> 1);
            }
        } else {
            for (dx = left; dx < right; dx++) {
                unsigned px = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint16_t p = srow[sx + px];
                if (p & 1u) drow[x + dx] = (uint16_t)(p >> 1);
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < (int)DO_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits;
            int col;
            if (py < 0 || py >= (int)DO_H) continue;
            bits = glyph[row];
            if (!bits) continue;
            for (col = 0; col < 8; col++) {
                int px = (int)x + col;
                if (px < 0 || px >= (int)DO_W) continue;
                if (bits & (0x80u >> col)) canvas.pix[py * DO_W + px] = 0x7FFFu;
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    unsigned i, v;
    unsigned tr, tg, tb, keep;
    uint8_t rlut[32], glut[32], blut[32];
    if (!alpha) return;
    tr = ((unsigned)red * 31u + 127u) / 255u;
    tg = ((unsigned)green * 31u + 127u) / 255u;
    tb = ((unsigned)blue * 31u + 127u) / 255u;
    if (alpha == 255u) {
        uint16_t color = (uint16_t)((tr << 10) | (tg << 5) | tb);
        for (i = 0; i < DO_PIXELS; i++) canvas.pix[i] = color;
        return;
    }
    keep = 255u - alpha;
    for (v = 0; v < 32u; v++) {
        rlut[v] = (uint8_t)((v * keep + tr * alpha + 127u) / 255u);
        glut[v] = (uint8_t)((v * keep + tg * alpha + 127u) / 255u);
        blut[v] = (uint8_t)((v * keep + tb * alpha + 127u) / 255u);
    }
    for (v = 0; v < 32768u; v++) {
        overlay_lut[v] = (uint16_t)(((uint16_t)rlut[(v >> 10) & 31u] << 10) |
                                    ((uint16_t)glut[(v >> 5) & 31u] << 5) |
                                    (uint16_t)blut[v & 31u]);
    }
    for (i = 0; i < DO_PIXELS; i++) canvas.pix[i] = overlay_lut[canvas.pix[i] & 0x7FFFu];
}

void console_video_present(void) {
    unsigned pair, x;
    uint32_t *fb;
    Bitmap *bm;
    if (!video_ok) {
        frame_clock++;
        return;
    }
    bm = sc.sc_Bitmaps[cur_screen];
    fb = (uint32_t *)(void *)bm->bm_Buffer;
    for (pair = 0; pair < DO_H / 2u; pair++) {
        const uint16_t *r0 = canvas.pix + (pair * 2u) * DO_W;
        const uint16_t *r1 = r0 + DO_W;
        uint32_t *dst = fb + pair * DO_W;
        for (x = 0; x < DO_W; x += 4u) {
            uint16_t a0 = r0[x], b0 = r1[x];
            uint16_t a1 = r0[x + 1u], b1 = r1[x + 1u];
            uint16_t a2 = r0[x + 2u], b2 = r1[x + 2u];
            uint16_t a3 = r0[x + 3u], b3 = r1[x + 3u];
            dst[x] = ((uint32_t)a0 << 16) | (uint32_t)b0;
            dst[x + 1u] = ((uint32_t)a1 << 16) | (uint32_t)b1;
            dst[x + 2u] = ((uint32_t)a2 << 16) | (uint32_t)b2;
            dst[x + 3u] = ((uint32_t)a3 << 16) | (uint32_t)b3;
        }
    }
    if (vbl_ioreq >= 0) WaitVBL(vbl_ioreq, 1);
    DisplayScreen(sc.sc_ScreenItems[cur_screen], 0);
    cur_screen ^= 1;
    frame_clock++;
}

uint8_t console_input_poll(void) {
    u32 buttons = 0;
    uint8_t keys = 0;
    /* Continuous bits return the held state every frame instead of edges. */
    if (DoControlPad(1, &buttons,
                     ControlUp | ControlDown | ControlLeft | ControlRight |
                     ControlA | ControlB | ControlC | ControlStart | ControlX) < 0)
        buttons = 0;
    if (buttons & ControlUp) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (buttons & ControlDown) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (buttons & ControlLeft) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (buttons & ControlRight) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (buttons & (ControlB | ControlC)) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (buttons & (ControlStart | ControlA)) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    if (buttons & ControlX) keys |= (uint8_t)(1u << HAL_KEY_ESC);
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return frame_clock;
}

uint16_t console_clock_hz(void) {
    return 60;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
