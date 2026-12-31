/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Sharp X68000 native backend: 320x200 16-colour game viewport centred in a
 * 512x512 16-colour GVRAM page (IOCS CRTMOD mode 4). The game renders into a
 * nibble-packed 4bpp chunky buffer; each frame the nibbles are expanded into
 * X68000 16-bit GVRAM words (low nibble = palette index). Palette lives in the
 * 16-word graphic palette at 0xE82000. Input reads PIA port A (active-low
 * joystick 0) and frame sync polls the MFP GPIP vertical display bit. */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define X68_W 320
#define X68_H 200
#define X68_ROW_BYTES 160
#define X68_SCREEN_BYTES (X68_H * X68_ROW_BYTES)
#define X68_VIEW_Y MACO_CAM_Y
#define X68_XOFF 96
#define X68_YOFF 156

static uint8_t chunky[X68_SCREEN_BYTES] __attribute__((aligned(4)));
static uint32_t expand_nibbles[256] __attribute__((aligned(4)));
static uint16_t palette_target[16];
static uint8_t palette_dirty;
static uint32_t text_mask[256];
static uint16_t frame_clock;

#define GVRAM_BASE 0x00C00000u
#define GPAL ((volatile uint16_t *)0x00E82000u)
#define PIA_PORTA (*(volatile uint8_t *)0x00E9A001u)
#define PIA_PORTB (*(volatile uint8_t *)0x00E9A003u)
#define MFP_GPIP  (*(volatile uint8_t *)0x00E88001u)

static void iocs_crtmod4(void) {
    __asm__ volatile(
        "moveq #0x10,%%d0\n\t"
        "moveq #4,%%d1\n\t"
        "trap #15"
        ::: "d0", "d1", "d2", "a0", "a1", "memory");
}

static void iocs_g_clr_on(void) {
    __asm__ volatile(
        "moveq #-112,%%d0\n\t"
        "trap #15"
        ::: "d0", "d1", "d2", "a0", "a1", "memory");
}

static void use_palette(void) {
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_x68000_palette[i];
    palette_dirty = 1;
}

void console_video_init(void) {
    iocs_crtmod4();
    iocs_g_clr_on();
    for (unsigned bits = 0; bits < 256; bits++) {
        uint32_t mask = 0;
        for (unsigned col = 0; col < 8; col++) {
            if (bits & (0x80u >> col)) {
                unsigned byte = col >> 1;
                unsigned shift = (3u - byte) * 8u + ((col & 1u) ? 4u : 0u);
                mask |= (uint32_t)0x0Fu << shift;
            }
        }
        text_mask[bits] = mask;
        expand_nibbles[bits] = ((uint32_t)(bits & 15u) << 16) | (uint32_t)(bits >> 4);
    }
    memset(chunky, 0, sizeof(chunky));
    /* Clear the complete 512x512 page to palette index 0. */
    uint32_t *clear = (uint32_t *)(uintptr_t)GVRAM_BASE;
    for (unsigned i = 0; i < (512u * 512u) / 2u; i++) clear[i] = 0;
    for (unsigned i = 0; i < sizeof(palette_target) / sizeof(palette_target[0]); i++)
        palette_target[i] = console_x68000_palette[i];
    for (unsigned i = 0; i < 16; i++) GPAL[i] = palette_target[i];
    palette_dirty = 0;
    frame_clock = 0;
}

void console_video_shutdown(void) {
    for (unsigned i = 0; i < 16; i++) GPAL[i] = 0;
}

void console_video_begin(void) {
    use_palette();
    uint32_t *words = (uint32_t *)(void *)chunky;
    for (unsigned i = 0; i < X68_SCREEN_BYTES / 32; i++) {
        words[0] = 0; words[1] = 0; words[2] = 0; words[3] = 0;
        words[4] = 0; words[5] = 0; words[6] = 0; words[7] = 0;
        words += 8;
    }
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < X68_W) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    int s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - X68_W) s = (int)image->width - X68_W;
    for (unsigned row = 0; row < X68_H; row++) {
        int sy = (int)X68_VIEW_Y + (int)row;
        uint8_t *dst = chunky + row * X68_ROW_BYTES;
        if (sy < 0 || sy >= (int)image->height) {
            memset(dst, 0, X68_ROW_BYTES);
        } else {
            const uint8_t *srow = src + (unsigned)sy * stride;
            if ((s & 7) == 0) {
                const uint32_t *sp = (const uint32_t *)(const void *)(srow + (unsigned)(s >> 1));
                uint32_t *dp = (uint32_t *)(void *)dst;
                for (unsigned i = 0; i < X68_ROW_BYTES / 4; i += 8) {
                    dp[0] = sp[0]; dp[1] = sp[1]; dp[2] = sp[2]; dp[3] = sp[3];
                    dp[4] = sp[4]; dp[5] = sp[5]; dp[6] = sp[6]; dp[7] = sp[7];
                    sp += 8; dp += 8;
                }
            } else if ((s & 1) == 0) {
                memcpy(dst, srow + (unsigned)(s >> 1), X68_ROW_BYTES);
            } else {
                const uint8_t *sp = srow + (unsigned)(s >> 1);
                for (unsigned i = 0; i < X68_ROW_BYTES; i++)
                    dst[i] = (uint8_t)((sp[i] >> 4) | (sp[i + 1] << 4));
            }
        }
    }
}

static inline void put_pixel(uint8_t *row, unsigned x, uint8_t color) {
    uint8_t *cell = &row[x >> 1];
    if (x & 1u) *cell = (uint8_t)((*cell & 0x0Fu) | (color << 4));
    else *cell = (uint8_t)((*cell & 0xF0u) | color);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int top = y < 0 ? -y : 0;
    int right = (int)x + (int)width > X68_W ? X68_W - x : (int)width;
    int bottom = (int)y + (int)height > X68_H ? X68_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *drow = chunky + (uint32_t)(y + dy) * X68_ROW_BYTES + (unsigned)((x + left) >> 1);
            int pairs = (right - left) >> 1;
            for (int k = 0; k < pairs; k++) {
                uint8_t value = srow[k];
                if (!value) continue;
                unsigned low = value & 0x0Fu, high = value >> 4;
                uint8_t mask = (uint8_t)((low ? 0x0Fu : 0u) | (high ? 0xF0u : 0u));
                drow[k] = (uint8_t)((drow[k] & (uint8_t)~mask) | (value & mask));
            }
        }
    } else if (flip == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * X68_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = sx + (unsigned)dx;
                uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    } else {
        for (int dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * X68_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint8_t color = (uint8_t)((srow[(sx + source_x) >> 1] >>
                                          (((sx + source_x) & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha) {
        use_palette();
        return;
    }
    unsigned tr = ((unsigned)red * 31u + 127u) / 255u;
    unsigned tg = ((unsigned)green * 31u + 127u) / 255u;
    unsigned tb = ((unsigned)blue * 31u + 127u) / 255u;
    unsigned keep = 255u - alpha;
    for (unsigned i = 0; i < 16; i++) {
        unsigned word = console_x68000_palette[i];
        unsigned g = (word >> 11) & 31u, r = (word >> 6) & 31u, b = (word >> 1) & 31u;
        r = (r * keep + tr * alpha + 127u) / 255u;
        g = (g * keep + tg * alpha + 127u) / 255u;
        b = (b * keep + tb * alpha + 127u) / 255u;
        palette_target[i] = (uint16_t)((g << 11) | (r << 6) | (b << 1));
    }
    palette_dirty = 1;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < X68_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        if ((x & 7) == 0 && x >= 0 && x + 8 <= X68_W && y >= 0 && y + 8 <= X68_H) {
            for (int row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint32_t *word = (uint32_t *)(void *)(chunky +
                                   (unsigned)(y + row) * X68_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
            }
        } else {
            for (int row = 0; row < 8; row++) {
                int py = y + row;
                if (py < 0 || py >= X68_H) continue;
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint8_t *drow = chunky + (unsigned)py * X68_ROW_BYTES;
                for (int col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px < 0 || px >= X68_W) continue;
                    if (bits & (0x80u >> col)) put_pixel(drow, (unsigned)px, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_present(void) {
    for (unsigned y = 0; y < X68_H; y++) {
        const uint8_t *src = chunky + y * X68_ROW_BYTES;
        uint32_t *dst = (uint32_t *)(uintptr_t)(GVRAM_BASE +
            (uint32_t)(((X68_YOFF + y) * 512u + X68_XOFF) * 2u));
        for (unsigned i = 0; i < X68_ROW_BYTES; i++) dst[i] = expand_nibbles[src[i]];
    }
    if (palette_dirty) {
        for (unsigned i = 0; i < 16; i++) GPAL[i] = palette_target[i];
        palette_dirty = 0;
    }
    while (MFP_GPIP & 0x10u) { }
    while (!(MFP_GPIP & 0x10u)) { }
    frame_clock++;
}

static uint16_t decode_x68_joy(uint8_t pia) {
    uint16_t keys = 0;
    if (!(pia & 0x01u)) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (!(pia & 0x02u)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (!(pia & 0x04u)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (!(pia & 0x08u)) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (!(pia & 0x20u)) keys |= (uint16_t)(1u << HAL_KEY_ENTER); /* A / TRG2 */
    if (!(pia & 0x40u)) keys |= (uint16_t)(1u << HAL_KEY_FIRE);  /* B / TRG1 */
    return keys;
}

uint16_t console_input_poll_player(uint8_t player) {
    if (player == 0) return decode_x68_joy(PIA_PORTA);
    if (player == 1) return decode_x68_joy(PIA_PORTB);
    return 0;
}

uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_player(0); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return frame_clock;
}

uint16_t console_clock_hz(void) {
    return 55;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {NULL, 0, 0, 0, CONSOLE_RGBA5551};
    return canvas;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    m7_4bpp_render_linear(chunky, X68_W, X68_H, floor_img, sky_img,
                          cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    m7_4bpp_sprite_ex_linear(chunky, X68_W, X68_H, image, cx, cy, flip,
                             sx_pct, sy_pct, angle_deg, alpha);
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
#define X68_MPA_ADDR 0x0000F800u
static uint32_t x68_asset_cursor;
static uint32_t x68_asset_end;

static int x68_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

void *macondo_asset_alloc(unsigned size) {
    const uint32_t *hdr = (const uint32_t *)X68_MPA_ADDR;
    uint32_t base, end;
    if (!size || hdr[0] != 0x4D504131u) return NULL;
    if (!x68_asset_cursor) {
        x68_asset_cursor = hdr[2];
        x68_asset_end = hdr[3];
    }
    base = (x68_asset_cursor + 15u) & ~15u;
    end = base + (uint32_t)size;
    if (end < base || end > x68_asset_end) return NULL;
    x68_asset_cursor = end;
    return (void *)(uintptr_t)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    const uint8_t *tbl = (const uint8_t *)X68_MPA_ADDR;
    uint32_t count, i;
    if (!path || !buffer) return 0;
    if (size == 0u) return 1;
    if (*(const uint32_t *)tbl != 0x4D504131u) return 0;
    count = *(const uint32_t *)(tbl + 4u);
    if (count > 8u) count = 8u;
    for (i = 0u; i < count; i++) {
        const uint8_t *e = tbl + 16u + i * 24u;
        char ename[17];
        unsigned k;
        for (k = 0u; k < 16u; k++) ename[k] = (char)e[k];
        ename[16] = '\0';
        if (x68_name_eq(ename, path)) {
            uint32_t addr = *(const uint32_t *)(e + 16u);
            uint32_t esize = *(const uint32_t *)(e + 20u);
            if (!addr || esize < size) return 0;
            if ((uintptr_t)buffer != (uintptr_t)addr)
                memcpy(buffer, (const void *)(uintptr_t)addr, size);
            return 1;
        }
    }
    return 0;
}
#endif
