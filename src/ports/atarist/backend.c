/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari ST/STE native backend: 320x200 16-colour Shifter 4-bitplane screen.
 * Renders into a nibble-packed 4bpp chunky buffer, converts to Shifter
 * bitplanes with a 256-entry table during the frame and flips between two
 * 32 KiB planar screens at VBlank. Input uses IKBD joystick events and
 * keyboard scan codes polled from the ACIA; TOS VBlank runs the frame clock.
 * GPL-2.0. */
#include <string.h>
#include <stdint.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define ST_W 320
#define ST_H 200
#define ST_ROW_BYTES 160
#define ST_SCREEN_BYTES (ST_H * ST_ROW_BYTES)
#define ST_VIEW_Y MACO_CAM_Y

static uint8_t chunky[ST_SCREEN_BYTES] __attribute__((aligned(4)));
static uint8_t chunky_prev[ST_SCREEN_BYTES] __attribute__((aligned(4)));
static uint16_t screen_vram[ST_SCREEN_BYTES / 2] __attribute__((aligned(256)));
static uint16_t palette_target[16];
static uint8_t palette_dirty;
static uint32_t text_mask[256];
/* For each source byte position i (two pixels) and byte value b, these two
 * 32-bit entries hold pre-positioned bit pairs for planewords 0/1 and 2/3.
 * OR-ing the eight lookups produces the complete 16-pixel Shifter chunk. */
static uint32_t c2p_pairs[8][256][2];

#define ACIA_STATUS (*(volatile uint8_t *)0xFFFFFC00u)
#define ACIA_DATA   (*(volatile uint8_t *)0xFFFFFC02u)
#define VIDEO_BASE_H (*(volatile uint8_t *)0xFFFF8201u)
#define VIDEO_BASE_M (*(volatile uint8_t *)0xFFFF8203u)
#define VIDEO_MODE   (*(volatile uint8_t *)0xFFFF8260u)
#define PALETTE      ((volatile uint16_t *)0xFFFF8240u)
#define VBLOCK       (*(volatile uint32_t *)0x00000462u)
#define PALMODE      (*(volatile uint16_t *)0x00000448u)

static uint8_t joy_state[2];
static uint8_t key_state[128];
static uint8_t acia_state, acia_header, acia_skip;

static void poll_acia_once(void);

static void set_video_base(const void *address) {
    uint32_t value = (uint32_t)address;
    VIDEO_BASE_H = (uint8_t)(value >> 16);
    VIDEO_BASE_M = (uint8_t)(value >> 8);
}

static void use_palette(void) {
    for (unsigned i = 0; i < 16; i++) palette_target[i] = console_atarist_palette[i];
    palette_dirty = 1;
}

static void acia_send(uint8_t value) {
    /* MC6850 TDRE is status bit 1. TOS configures 8N1 at /64 for the IKBD. */
    for (unsigned timeout = 0; timeout < 100000u; timeout++)
        if (ACIA_STATUS & 0x02u) break;
    ACIA_DATA = value;
}

static uint16_t scancode_hal(uint8_t code) {
    switch (code) {
        case 0x4B: return (uint16_t)(1u << HAL_KEY_LEFT);
        case 0x4D: return (uint16_t)(1u << HAL_KEY_RIGHT);
        case 0x48: return (uint16_t)(1u << HAL_KEY_UP);
        case 0x50: return (uint16_t)(1u << HAL_KEY_DOWN);
        case 0x1C: return (uint16_t)(1u << HAL_KEY_ENTER); /* Return */
        case 0x39: return (uint16_t)(1u << HAL_KEY_ENTER); /* Space (RetroPad Y) */
        case 0x01: return (uint16_t)(1u << HAL_KEY_ESC);
        case 0x1D: return (uint16_t)(1u << HAL_KEY_FIRE);  /* Left Ctrl */
        case 0x0F: return (uint16_t)(1u << HAL_KEY_SELECT);/* Tab */
        case 0x2C: return (uint16_t)(1u << HAL_KEY_X);     /* Z */
        case 0x2D: return (uint16_t)(1u << HAL_KEY_Y);     /* X */
        case 0x1E: return (uint16_t)(1u << HAL_KEY_L);     /* A */
        case 0x1F: return (uint16_t)(1u << HAL_KEY_R);     /* S */
        default: return 0;
    }
}

static void handle_acia_byte(uint8_t value) {
    if (acia_state == 1) {
        /* Joystick status has only bits 0-3 and 7; anything else means the
         * previous status byte was lost and this byte starts a new record. */
        if ((value & 0x70u) == 0u) {
            if (acia_header == 0xFE) joy_state[0] = value;
            else joy_state[1] = value;
            acia_state = 0;
            return;
        }
        acia_state = 0;
    }
    if (acia_state == 2) {
        if (acia_skip) acia_skip--;
        if (!acia_skip) acia_state = 0;
        return;
    }
    if (acia_state == 3) {
        joy_state[0] = value;
        acia_state = 4;
        return;
    }
    if (acia_state == 4) {
        joy_state[1] = value;
        acia_state = 0;
        return;
    }
    if (value == 0xFE || value == 0xFF) {
        acia_header = value;
        acia_state = 1;
    } else if (value == 0xFD) {
        acia_state = 3;
    } else if (value >= 0xF8 && value <= 0xFB) {
        acia_state = 2;
        acia_skip = 2;
    } else if (value == 0xF7) {
        acia_state = 2;
        acia_skip = 4;
    } else if (value == 0xFC) {
        acia_state = 2;
        acia_skip = 5;
    } else if (value < 0x80) {
        if (scancode_hal(value)) key_state[value & 127] = 1;
    } else if (value < 0xF6) {
        uint8_t code = (uint8_t)(value & 0x7F);
        if (scancode_hal(code)) key_state[code & 127] = 0;
    }
}

static void poll_acia_once(void) {
    for (unsigned budget = 0; budget < 16; budget++) {
        if (!(ACIA_STATUS & 0x01u)) break;
        handle_acia_byte(ACIA_DATA);
    }
}

static void input_init(void) {
    /* Stop TOS's ACIA interrupt handler from consuming IKBD bytes; VBlank and
       timer interrupt handlers stay alive for the TOS clock. */
    /* ACIA/IKBD IRQ is MFP GPIP4, i.e. interrupt mask B bit 6 (0x40). */
    *(volatile uint8_t *)0xFFFFFA09u &= (uint8_t)~0x40u;
    *(volatile uint8_t *)0xFFFFFA15u &= (uint8_t)~0x40u;
    (void)ACIA_STATUS;
    (void)ACIA_DATA;
    joy_state[0] = joy_state[1] = 0;
    memset(key_state, 0, sizeof(key_state));
    acia_state = acia_header = acia_skip = 0;
    acia_send(0x12); /* disable mouse reporting */
    acia_send(0x14); /* joystick event reporting */
    poll_acia_once();
}

static void c2p_init(void) {
    for (unsigned pos = 0; pos < 8; pos++) {
        unsigned high_bit = 15u - pos * 2u;
        for (unsigned byte = 0; byte < 256; byte++) {
            unsigned left = byte & 15u, right = byte >> 4;
            uint32_t planes[4];
            for (unsigned plane = 0; plane < 4; plane++) {
                unsigned pair = (((left >> plane) & 1u) << high_bit) |
                                (((right >> plane) & 1u) << (high_bit - 1u));
                planes[plane] = pair;
            }
            c2p_pairs[pos][byte][0] = (planes[0] << 16) | planes[1];
            c2p_pairs[pos][byte][1] = (planes[2] << 16) | planes[3];
        }
    }
}

static void convert_screen(void) {
    uint32_t *dst = (uint32_t *)(void *)screen_vram;
    const uint32_t *src32 = (const uint32_t *)(const void *)chunky;
    uint32_t *prev32 = (uint32_t *)(void *)chunky_prev;
    for (unsigned y = 0; y < ST_H; y++) {
        for (unsigned group = 0; group < 20; group++) {
            uint32_t c0 = src32[0], c1 = src32[1];
            if ((group & 3u) == 3u) poll_acia_once();
            if (c0 != prev32[0] || c1 != prev32[1]) {
                const uint8_t *src = (const uint8_t *)(const void *)src32;
                uint32_t lo = 0, hi = 0;
                uint32_t index;
                index = src[0]; lo |= c2p_pairs[0][index][0]; hi |= c2p_pairs[0][index][1];
                index = src[1]; lo |= c2p_pairs[1][index][0]; hi |= c2p_pairs[1][index][1];
                index = src[2]; lo |= c2p_pairs[2][index][0]; hi |= c2p_pairs[2][index][1];
                index = src[3]; lo |= c2p_pairs[3][index][0]; hi |= c2p_pairs[3][index][1];
                index = src[4]; lo |= c2p_pairs[4][index][0]; hi |= c2p_pairs[4][index][1];
                index = src[5]; lo |= c2p_pairs[5][index][0]; hi |= c2p_pairs[5][index][1];
                index = src[6]; lo |= c2p_pairs[6][index][0]; hi |= c2p_pairs[6][index][1];
                index = src[7]; lo |= c2p_pairs[7][index][0]; hi |= c2p_pairs[7][index][1];
                dst[0] = lo;
                dst[1] = hi;
                prev32[0] = c0;
                prev32[1] = c1;
            }
            src32 += 2;
            prev32 += 2;
            dst += 2;
        }
        poll_acia_once();
    }
}

void console_video_init(void) {
    c2p_init();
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
    }
    VIDEO_MODE = 0; /* 320x200 four bitplanes */
    for (unsigned i = 0; i < 16; i++) {
        palette_target[i] = console_atarist_palette[i];
        PALETTE[i] = console_atarist_palette[i];
    }
    palette_dirty = 0;
    memset(chunky, 0, sizeof(chunky));
    memset(chunky_prev, 0, sizeof(chunky_prev));
    memset(screen_vram, 0, sizeof(screen_vram));
    set_video_base(screen_vram);
    input_init();
}

void console_video_shutdown(void) {
    PALETTE[0] = 0;
}

void console_video_begin(void) {
    use_palette();
    uint32_t *words = (uint32_t *)(void *)chunky;
    for (unsigned i = 0; i < ST_SCREEN_BYTES / 32; i++) {
        words[0] = 0; words[1] = 0; words[2] = 0; words[3] = 0;
        words[4] = 0; words[5] = 0; words[6] = 0; words[7] = 0;
        words += 8;
        if ((i & 31u) == 31u) poll_acia_once();
    }
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < ST_W) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    int s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - ST_W) s = (int)image->width - ST_W;
    for (unsigned row = 0; row < ST_H; row++) {
        int sy = (int)ST_VIEW_Y + (int)row;
        uint8_t *dst = chunky + row * ST_ROW_BYTES;
        if (sy < 0 || sy >= (int)image->height) {
            memset(dst, 0, ST_ROW_BYTES);
        } else {
            const uint8_t *srow = src + (unsigned)sy * stride;
            if ((s & 7) == 0) {
                const uint32_t *sp = (const uint32_t *)(const void *)(srow + (unsigned)(s >> 1));
                uint32_t *dp = (uint32_t *)(void *)dst;
                for (unsigned i = 0; i < ST_ROW_BYTES / 4; i += 8) {
                    dp[0] = sp[0]; dp[1] = sp[1]; dp[2] = sp[2]; dp[3] = sp[3];
                    dp[4] = sp[4]; dp[5] = sp[5]; dp[6] = sp[6]; dp[7] = sp[7];
                    sp += 8; dp += 8;
                }
            } else if ((s & 1) == 0) {
                memcpy(dst, srow + (unsigned)(s >> 1), ST_ROW_BYTES);
            } else {
                const uint8_t *sp = srow + (unsigned)(s >> 1);
                for (unsigned i = 0; i < ST_ROW_BYTES; i++)
                    dst[i] = (uint8_t)((sp[i] >> 4) | (sp[i + 1] << 4));
            }
        }
        if ((row & 3u) == 3u) poll_acia_once();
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
    int right = (int)x + (int)width > ST_W ? ST_W - x : (int)width;
    int bottom = (int)y + (int)height > ST_H ? ST_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    const uint8_t *src = (const uint8_t *)(const void *)image->pixels;
    unsigned stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *drow = chunky + (uint32_t)(y + dy) * ST_ROW_BYTES + (unsigned)((x + left) >> 1);
            int pairs = (right - left) >> 1;
            for (int k = 0; k < pairs; k++) {
                uint8_t value = srow[k];
                if (!value) continue;
                unsigned low = value & 0x0Fu, high = value >> 4;
                uint8_t mask = (uint8_t)((low ? 0x0Fu : 0u) | (high ? 0xF0u : 0u));
                drow[k] = (uint8_t)((drow[k] & (uint8_t)~mask) | (value & mask));
            }
            poll_acia_once();
        }
    } else if (flip == 0) {
        for (int dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * ST_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = sx + (unsigned)dx;
                uint8_t color = (uint8_t)((srow[source_x >> 1] >> ((source_x & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
            poll_acia_once();
        }
    } else {
        for (int dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * ST_ROW_BYTES;
            for (int dx = left; dx < right; dx++) {
                unsigned source_x = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint8_t color = (uint8_t)((srow[(sx + source_x) >> 1] >>
                                          (((sx + source_x) & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
            poll_acia_once();
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    /* Palette fade: interpolate each of the 16 colour registers toward the
     * fade colour. This is how ST games fade and costs only 16 register
     * writes per frame instead of touching 64,000 pixels. */
    if (!alpha) {
        use_palette();
        return;
    }
    unsigned tr = ((unsigned)red * 7u + 127u) / 255u;
    unsigned tg = ((unsigned)green * 7u + 127u) / 255u;
    unsigned tb = ((unsigned)blue * 7u + 127u) / 255u;
    unsigned keep = 255u - alpha;
    for (unsigned i = 0; i < 16; i++) {
        unsigned word = console_atarist_palette[i];
        unsigned r = (word >> 8) & 7u, g = (word >> 4) & 7u, b = word & 7u;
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
    while (*text && x < ST_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        if ((x & 7) == 0 && x >= 0 && x + 8 <= ST_W && y >= 0 && y + 8 <= ST_H) {
            for (int row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint32_t *word = (uint32_t *)(void *)(chunky +
                                   (unsigned)(y + row) * ST_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
            }
        } else {
            for (int row = 0; row < 8; row++) {
                int py = y + row;
                if (py < 0 || py >= ST_H) continue;
                uint8_t bits = glyph[row];
                if (!bits) continue;
                uint8_t *drow = chunky + (unsigned)py * ST_ROW_BYTES;
                for (int col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px < 0 || px >= ST_W) continue;
                    if (bits & (0x80u >> col)) put_pixel(drow, (unsigned)px, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_present(void) {
    convert_screen();
    uint32_t start = VBLOCK;
    while (VBLOCK == start) poll_acia_once();
    /* VBlank just started: latch palette changes. */
    if (palette_dirty) {
        for (unsigned i = 0; i < 16; i++) PALETTE[i] = palette_target[i];
        palette_dirty = 0;
    }
}

static uint16_t decode_st_joy(uint8_t joy) {
    uint16_t keys = 0;
    if (joy & 0x01u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (joy & 0x02u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (joy & 0x04u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (joy & 0x08u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (joy & 0x80u) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    return keys;
}

uint16_t console_input_poll_player(uint8_t player) {
    poll_acia_once();
    if (player == 1) return decode_st_joy(joy_state[0]);
    if (player != 0) return 0;
    uint16_t keys = decode_st_joy(joy_state[1]);
    if (key_state[0x4B]) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (key_state[0x4D]) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (key_state[0x48]) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (key_state[0x50]) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (key_state[0x1C] || key_state[0x39]) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (key_state[0x01]) keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (key_state[0x1D]) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (key_state[0x0F]) keys |= (uint16_t)(1u << HAL_KEY_SELECT);
    if (key_state[0x2C]) keys |= (uint16_t)(1u << HAL_KEY_X);
    if (key_state[0x2D]) keys |= (uint16_t)(1u << HAL_KEY_Y);
    if (key_state[0x1E]) keys |= (uint16_t)(1u << HAL_KEY_L);
    if (key_state[0x1F]) keys |= (uint16_t)(1u << HAL_KEY_R);
    return keys;
}

uint16_t console_input_poll_ex(void) {
    return (uint16_t)(console_input_poll_player(0) | decode_st_joy(joy_state[0]));
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)VBLOCK;
}

uint16_t console_clock_hz(void) {
    return PALMODE ? 50 : 60;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {NULL, 0, 0, 0, CONSOLE_RGBA5551};
    return canvas;
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
#define ST_MPA_ADDR 0x0000F800u
static uint32_t st_asset_cursor;
static uint32_t st_asset_end;

static int st_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        if (a[i] != b[i]) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

void *macondo_asset_alloc(unsigned size) {
    const uint32_t *hdr = (const uint32_t *)ST_MPA_ADDR;
    uint32_t base, end;
    if (!size || hdr[0] != 0x4D504131u) return NULL;
    if (!st_asset_cursor) {
        st_asset_cursor = hdr[2];
        st_asset_end = hdr[3];
    }
    base = (st_asset_cursor + 15u) & ~15u;
    end = base + (uint32_t)size;
    if (end < base || end > st_asset_end) return NULL;
    st_asset_cursor = end;
    return (void *)(uintptr_t)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    const uint8_t *tbl = (const uint8_t *)ST_MPA_ADDR;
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
        if (st_name_eq(ename, path)) {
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
