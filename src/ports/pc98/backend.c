/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* NEC PC-9801/9821 native backend: 640x400 16-colour analog graphics.
 * The game draws into the same nibble-packed 320x200 4bpp chunky canvas as
 * the Amiga backend (same assets and palette words). console_video_present
 * converts only the 16-pixel groups that changed since the last frame into
 * the four GVRAM planes (B A8000, R B0000, G B8000, I E0000), doubling every
 * pixel horizontally through a lookup table and every line vertically, and
 * programs the analog palette (ports A8/AA/AC/AE) when it changes. Input
 * reads the keyboard 8251 FIFO (ports 41/43) and tracks make/break codes;
 * frames are paced by the GDC vertical retrace (port 60 bit 5). GPL-2.0. */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define P98_W 320
#define P98_H 200
#define P98_ROW_BYTES 160
#define P98_SCREEN_BYTES (P98_H * P98_ROW_BYTES)
#define P98_VIEW_Y MACO_CAM_Y
#define P98_GROUPS (P98_ROW_BYTES / 8)   /* 16-pixel groups per row */
#define P98_VRAM_ROW 80                  /* bytes per 640-pixel plane line */

static uint8_t chunky[P98_SCREEN_BYTES] __attribute__((aligned(4)));
static uint8_t chunky_prev[P98_SCREEN_BYTES] __attribute__((aligned(4)));
static uint16_t palette_target[16], palette_shown[16];
static uint8_t palette_dirty;
static uint32_t text_mask[256];
/* For one chunky byte (two pixels) at position pos (0..7) inside a 16-pixel
 * group: the 4 doubled bits it sets in the 32-bit little-endian plane word. */
static uint32_t c2p[4][8][256];
static uint16_t frame_clock;
static uint16_t key_state;

static volatile uint8_t *const plane_base[4] = {
    (volatile uint8_t *)0x000A8000u, (volatile uint8_t *)0x000B0000u,
    (volatile uint8_t *)0x000B8000u, (volatile uint8_t *)0x000E0000u,
};

static inline void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" : : "a"(value), "Nd"(port) : "memory");
}
static inline uint8_t in8(uint16_t port) {
    uint8_t value;
    __asm__ volatile("inb %1,%0" : "=a"(value) : "Nd"(port) : "memory");
    return value;
}

static void use_palette(void) {
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_amiga_palette[i];
    palette_dirty = 1;
}

static void write_palette(void) {
    for (unsigned i = 0; i < 16; i++) {
        uint16_t w = palette_target[i];
        if (w == palette_shown[i]) continue;
        out8(0xA8, (uint8_t)i);
        out8(0xAA, (uint8_t)((w >> 4) & 15u));  /* green */
        out8(0xAC, (uint8_t)((w >> 8) & 15u));  /* red   */
        out8(0xAE, (uint8_t)(w & 15u));         /* blue  */
        palette_shown[i] = w;
    }
}

static void c2p_init(void) {
    for (unsigned pos = 0; pos < 8; pos++) {
        for (unsigned byte = 0; byte < 256; byte++) {
            unsigned px[2] = { byte & 15u, byte >> 4 };   /* low nibble = left */
            for (unsigned plane = 0; plane < 4; plane++) {
                uint32_t word = 0;
                for (unsigned k = 0; k < 2; k++) {
                    if (!((px[k] >> plane) & 1u)) continue;
                    unsigned p = pos * 2u + k;             /* pixel 0..15 */
                    unsigned bit = (p * 2u) & 7u;          /* from the MSB */
                    unsigned base = (p / 4u) * 8u;         /* byte in the dword */
                    word |= (uint32_t)3u << (base + 6u - bit);
                }
                c2p[plane][pos][byte] = word;
            }
        }
    }
}

static void wait_vsync(void) {
    while (in8(0x60) & 0x20u) { }
    while (!(in8(0x60) & 0x20u)) { }
}

void console_video_init(void) {
    c2p_init();
    for (unsigned bits = 0; bits < 256; bits++) {
        uint32_t mask = 0;
        for (unsigned col = 0; col < 8; col++) {
            if (bits & (0x80u >> col)) {
                unsigned byte = col >> 1;
                unsigned shift = byte * 8u + ((col & 1u) ? 4u : 0u);
                mask |= (uint32_t)0x0Fu << shift;
            }
        }
        text_mask[bits] = mask;
    }
    memset(chunky, 0, sizeof(chunky));
    memset(chunky_prev, 0, sizeof(chunky_prev));
    /* Clear all four GVRAM planes simultaneously via PC-98 GRCG TDW mode. */
    out8(0x7C, 0x80u); /* GRCG enable, TDW mode, all 4 planes enabled */
    out8(0x7E, 0x00u);
    out8(0x7E, 0x00u);
    out8(0x7E, 0x00u);
    out8(0x7E, 0x00u);
    memset((void *)plane_base[0], 0, 32000);
    out8(0x7C, 0x00u); /* disable GRCG */
    for (unsigned i = 0; i < 16; i++) palette_shown[i] = 0xFFFFu;
    use_palette();
    write_palette();
    palette_dirty = 0;
    frame_clock = 0;
    key_state = 0;
}

void console_video_shutdown(void) { }

void console_video_begin(void) {
    use_palette();
    uint32_t *words = (uint32_t *)(void *)chunky;
    for (unsigned i = 0; i < P98_SCREEN_BYTES / 32; i++) {
        words[0] = 0; words[1] = 0; words[2] = 0; words[3] = 0;
        words[4] = 0; words[5] = 0; words[6] = 0; words[7] = 0;
        words += 8;
    }
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < P98_W) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    int s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - P98_W) s = (int)image->width - P98_W;
    for (unsigned row = 0; row < P98_H; row++) {
        int sy = (int)P98_VIEW_Y + (int)row;
        uint8_t *dst = chunky + row * P98_ROW_BYTES;
        if (sy < 0 || sy >= (int)image->height) {
            memset(dst, 0, P98_ROW_BYTES);
        } else {
            const uint8_t *srow = src + (unsigned)sy * stride;
            if ((s & 1) == 0) {
                memcpy(dst, srow + (unsigned)(s >> 1), P98_ROW_BYTES);
            } else {
                const uint8_t *sp = srow + (unsigned)(s >> 1);
                for (unsigned i = 0; i < P98_ROW_BYTES; i++)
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
    int right = (int)x + (int)width > P98_W ? P98_W - x : (int)width;
    int bottom = (int)y + (int)height > P98_H ? P98_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *drow = chunky + (uint32_t)(y + dy) * P98_ROW_BYTES + (unsigned)((x + left) >> 1);
            int pairs = (right - left) >> 1;
            for (int k = 0; k < pairs; k++) {
                uint8_t value = srow[k];
                if (!value) continue;
                uint8_t mask = (uint8_t)(((value & 0x0Fu) ? 0x0Fu : 0u) | ((value & 0xF0u) ? 0xF0u : 0u));
                drow[k] = (uint8_t)((drow[k] & (uint8_t)~mask) | (value & mask));
            }
        }
    } else {
        for (int dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * P98_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                unsigned sxx = sx + source_x;
                uint8_t color = (uint8_t)((srow[sxx >> 1] >> ((sxx & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha) { use_palette(); return; }
    unsigned tr = ((unsigned)red * 15u + 127u) / 255u;
    unsigned tg = ((unsigned)green * 15u + 127u) / 255u;
    unsigned tb = ((unsigned)blue * 15u + 127u) / 255u;
    unsigned keep = 255u - alpha;
    for (unsigned i = 0; i < 16; i++) {
        unsigned word = console_amiga_palette[i];
        unsigned r = (word >> 8) & 15u, g = (word >> 4) & 15u, b = word & 15u;
        r = (r * keep + tr * alpha + 127u) / 255u;
        g = (g * keep + tg * alpha + 127u) / 255u;
        b = (b * keep + tb * alpha + 127u) / 255u;
        palette_target[i] = (uint16_t)((r << 8) | (g << 4) | b);
    }
    palette_dirty = 1;
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < P98_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        if ((x & 7) == 0 && x >= 0 && x + 8 <= P98_W && y >= 0 && y + 8 <= P98_H) {
            for (int row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint32_t *word = (uint32_t *)(void *)(chunky +
                                   (unsigned)(y + row) * P98_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
            }
        } else {
            for (int row = 0; row < 8; row++) {
                int py = y + row;
                if (py < 0 || py >= P98_H) continue;
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint8_t *drow = chunky + (unsigned)py * P98_ROW_BYTES;
                for (int col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px >= 0 && px < P98_W && (bits & (0x80u >> col))) put_pixel(drow, (unsigned)px, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

/* Convert changed 16-pixel groups to the four planes, two lines each. */
static void convert_screen(void) {
    const uint32_t *src32 = (const uint32_t *)(const void *)chunky;
    uint32_t *prev32 = (uint32_t *)(void *)chunky_prev;
    for (unsigned y = 0; y < P98_H; y++) {
        unsigned line = y * 2u * P98_VRAM_ROW;
        for (unsigned group = 0; group < P98_GROUPS; group++) {
            uint32_t c0 = src32[0], c1 = src32[1];
            if (c0 != prev32[0] || c1 != prev32[1]) {
                const uint8_t *src = (const uint8_t *)(const void *)src32;
                uint32_t w0 = 0, w1 = 0, w2 = 0, w3 = 0;
                for (unsigned pos = 0; pos < 8; pos++) {
                    unsigned index = src[pos];
                    w0 |= c2p[0][pos][index];
                    w1 |= c2p[1][pos][index];
                    w2 |= c2p[2][pos][index];
                    w3 |= c2p[3][pos][index];
                }
                unsigned offset = line + group * 4u;
                *(volatile uint32_t *)(plane_base[0] + offset) = w0;
                *(volatile uint32_t *)(plane_base[0] + offset + P98_VRAM_ROW) = w0;
                *(volatile uint32_t *)(plane_base[1] + offset) = w1;
                *(volatile uint32_t *)(plane_base[1] + offset + P98_VRAM_ROW) = w1;
                *(volatile uint32_t *)(plane_base[2] + offset) = w2;
                *(volatile uint32_t *)(plane_base[2] + offset + P98_VRAM_ROW) = w2;
                *(volatile uint32_t *)(plane_base[3] + offset) = w3;
                *(volatile uint32_t *)(plane_base[3] + offset + P98_VRAM_ROW) = w3;
                prev32[0] = c0;
                prev32[1] = c1;
            }
            src32 += 2;
            prev32 += 2;
        }
    }
}

void console_video_present(void) {
    wait_vsync();
    if (palette_dirty) { write_palette(); palette_dirty = 0; }
    convert_screen();
    frame_clock++;
}

/* PC-98 keyboard scan codes (bit 7 = release). */
static void key_event(uint8_t code) {
    uint16_t bit;
    switch (code & 0x7Fu) {
    case 0x3A: bit = (uint16_t)(1u << HAL_KEY_UP); break;      /* up    */
    case 0x3D: bit = (uint16_t)(1u << HAL_KEY_DOWN); break;    /* down  */
    case 0x3B: bit = (uint16_t)(1u << HAL_KEY_LEFT); break;    /* left  */
    case 0x3C: bit = (uint16_t)(1u << HAL_KEY_RIGHT); break;   /* right */
    case 0x29: case 0x34: bit = (uint16_t)(1u << HAL_KEY_FIRE); break;  /* Z, SPACE */
    case 0x1C: bit = (uint16_t)(1u << HAL_KEY_ENTER); break;   /* RETURN */
    case 0x00: case 0x2A: bit = (uint16_t)(1u << HAL_KEY_ESC); break;   /* ESC, X */
    case 0x0F: bit = (uint16_t)(1u << HAL_KEY_SELECT); break;  /* TAB */
    case 0x2B: bit = (uint16_t)(1u << HAL_KEY_X); break;       /* C */
    case 0x2C: bit = (uint16_t)(1u << HAL_KEY_Y); break;       /* V */
    case 0x1D: bit = (uint16_t)(1u << HAL_KEY_L); break;       /* A */
    case 0x1E: bit = (uint16_t)(1u << HAL_KEY_R); break;       /* S */
    default: return;
    }
    if (code & 0x80u) key_state = (uint16_t)(key_state & (uint16_t)~bit);
    else key_state = (uint16_t)(key_state | bit);
}

uint16_t console_input_poll_ex(void) {
    for (unsigned guard = 0; guard < 32 && (in8(0x43) & 0x02u); guard++)
        key_event(in8(0x41));
    return key_state;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 56; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {NULL, 0, 0, 0, CONSOLE_RGBA5551};
    return canvas;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    m7_4bpp_render_linear(chunky, P98_W, P98_H, floor_img, sky_img,
                          cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    m7_4bpp_sprite_ex_linear(chunky, P98_W, P98_H, image, cx, cy, flip,
                             sx_pct, sy_pct, angle_deg, alpha);
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
#define P98_MPA_ADDR 0x0009F800u
static uint32_t p98_asset_cursor;
static uint32_t p98_asset_end;

static int p98_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

void *macondo_asset_alloc(unsigned size) {
    const uint32_t *hdr = (const uint32_t *)P98_MPA_ADDR;
    uint32_t base, end;
    if (!size || hdr[0] != 0x4D504131u) return NULL;
    if (!p98_asset_cursor) {
        p98_asset_cursor = hdr[2];
        p98_asset_end = hdr[3];
    }
    base = (p98_asset_cursor + 15u) & ~15u;
    end = base + (uint32_t)size;
    if (end < base || end > p98_asset_end) return NULL;
    p98_asset_cursor = end;
    return (void *)(uintptr_t)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    const uint8_t *tbl = (const uint8_t *)P98_MPA_ADDR;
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
        if (p98_name_eq(ename, path)) {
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
