/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Playdate (Cortex-M7, 400x240 1-bit LCD) backend. GPL-2.0.
 *
 * The game renders into a software 320x240 1bpp canvas (stride 40 bytes,
 * bit set = white) which is copied into the centred viewport (x=40..359) of
 * the Playdate LCD framebuffer each frame. Colour assets stay in the shared
 * RGBA5551 format; opaque pixels are thresholded to black/white by weighted
 * luminance while source alpha=0 pixels leave the canvas untouched. Input
 * uses the Playdate D-pad plus A (ENTER) and B (FIRE). */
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
#include "pd_platform.h"

#define PD_W 320u
#define PD_H 240u
#define PD_STRIDE (PD_W / 8u)       /* 40 bytes */
#define PD_XOFF 40u                 /* centred in 400px LCD */
#define PD_LCD_STRIDE 52u
#define PD_LUMA_THRESHOLD 6000u     /* out of 31*256 = 7936 */

static uint8_t canvas[PD_H * PD_STRIDE];
static uint16_t frame_clock;
static uint8_t video_ok;
static uint8_t overlay_active;

static unsigned pd_pixel_white(uint16_t p) {
    unsigned r, g, b, luma;
    if (!(p & 1u)) return 0;
    r = (p >> 11) & 31u;
    g = (p >> 6) & 31u;
    b = (p >> 1) & 31u;
    luma = r * 77u + g * 150u + b * 29u;
    return luma >= PD_LUMA_THRESHOLD;
}

static void pd_set_pixel(int x, int y, int white) {
    uint8_t *cell;
    uint8_t mask;
    if (x < 0 || y < 0 || x >= (int)PD_W || y >= (int)PD_H) return;
    cell = &canvas[(unsigned)y * PD_STRIDE + (unsigned)x / 8u];
    mask = (uint8_t)(0x80u >> ((unsigned)x & 7u));
    if (white) *cell |= mask;
    else *cell &= (uint8_t)~mask;
}

static void pd_or_pixel(int x, int y) {
    if (x < 0 || y < 0 || x >= (int)PD_W || y >= (int)PD_H) return;
    canvas[(unsigned)y * PD_STRIDE + (unsigned)x / 8u] |=
        (uint8_t)(0x80u >> ((unsigned)x & 7u));
}

void console_video_init(void) {
    memset(canvas, 0, sizeof(canvas));
    frame_clock = 0;
    overlay_active = 0;
    video_ok = (maco_pd && maco_pd->graphics && maco_pd->graphics->getFrame &&
                maco_pd->graphics->markUpdatedRows) ? 1u : 0u;
    if (maco_pd && maco_pd->display && maco_pd->display->setRefreshRate)
        maco_pd->display->setRefreshRate(50.0f);
}

void console_video_shutdown(void) {
    if (video_ok && maco_pd && maco_pd->graphics && maco_pd->graphics->getFrame) {
        uint8_t *fb = maco_pd->graphics->getFrame();
        if (fb) memset(fb, 0, PD_LCD_STRIDE * PD_H);
    }
    video_ok = 0;
}

void console_video_begin(void) {
    memset(canvas, 0, sizeof(canvas));
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    unsigned row, x;
    int s, max_scroll;
    unsigned width;
    if (!image || !image->pixels || image->width < PD_W) return;
    max_scroll = (int)image->width - (int)PD_W;
    s = scroll;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    width = image->width;
    for (row = 0; row < PD_H; row++) {
        uint8_t *dst = canvas + row * PD_STRIDE;
        unsigned sy = (unsigned)MACO_CAM_Y + row;
        if (sy >= image->height) {
            memset(dst, 0, PD_STRIDE);
            continue;
        }
        {
            const uint16_t *src = image->pixels + (uint32_t)sy * width + (unsigned)s;
            for (x = 0; x < PD_W; x += 8u) {
                uint8_t byte = 0;
                unsigned bit;
                for (bit = 0; bit < 8u; bit++) {
                    uint16_t p = src[x + bit];
                    if (pd_pixel_white(p)) byte |= (uint8_t)(0x80u >> bit);
                }
                dst[x >> 3] = byte;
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
    right = (int)x + (int)width > (int)PD_W ? (int)PD_W - x : (int)width;
    bottom = (int)y + (int)height > (int)PD_H ? (int)PD_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    stride = image->width;
    src = image->pixels;
    for (dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        for (dx = left; dx < right; dx++) {
            unsigned px = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
            uint16_t p = srow[sx + px];
            if (p & 1u) pd_set_pixel((int)x + dx, (int)y + dy, (int)pd_pixel_white(p));
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < (int)PD_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        int row;
        for (row = 0; row < 8; row++) {
            int py = (int)y + row;
            unsigned bits;
            if (py < 0 || py >= (int)PD_H) continue;
            bits = glyph[row];
            if (!bits) continue;
            if (x >= 0 && (x & 7) == 0 && x + 8 <= (int)PD_W) {
                canvas[(unsigned)py * PD_STRIDE + (unsigned)(x >> 3)] |= (uint8_t)bits;
            } else {
                int col;
                for (col = 0; col < 8; col++) {
                    if (bits & (0x80u >> col)) pd_or_pixel((int)x + col, py);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    (void)red; (void)green; (void)blue;
    /* The 1-bit display has no palette; keep the current frame stable
       through ordered fades instead of trying to blend colours. */
    if (!alpha) overlay_active = 0;
    else overlay_active = 1;
}

void console_video_present(void) {
    uint8_t *fb;
    unsigned y;
    if (!video_ok) {
        frame_clock++;
        return;
    }
    fb = maco_pd->graphics->getFrame();
    if (!fb) {
        frame_clock++;
        return;
    }
    for (y = 0; y < PD_H; y++) {
        uint8_t *drow = fb + y * PD_LCD_STRIDE;
        memset(drow, 0, PD_LCD_STRIDE);
        memcpy(drow + (PD_XOFF >> 3), canvas + y * PD_STRIDE, PD_STRIDE);
    }
    maco_pd->graphics->markUpdatedRows(0, LCD_ROWS);
    frame_clock++;
}

uint8_t console_input_poll(void) {
    PDButtons cur = 0, pushed = 0, released = 0;
    uint8_t keys = 0;
    if (!maco_pd || !maco_pd->system || !maco_pd->system->getButtonState) return 0;
    maco_pd->system->getButtonState(&cur, &pushed, &released);
    (void)pushed; (void)released;
    if (cur & kButtonLeft) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (cur & kButtonRight) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (cur & kButtonUp) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (cur & kButtonDown) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (cur & kButtonA) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    if (cur & kButtonB) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 50; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas c;
    c.pixels = NULL;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
