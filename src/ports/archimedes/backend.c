/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Acorn Archimedes native backend (RISC OS 3, Norcroft C90). The game draws
 * into the same nibble-packed 320x200 4bpp chunky canvas as the Amiga
 * backend; screen mode 9 (320x256, 16 colours) stores pixels exactly that
 * way (leftmost pixel in the low nibble), so present() copies only the
 * 32-bit words that changed since the previous frame into screen memory,
 * centred vertically. The 16 palette entries are set with VDU 19 when they
 * change (fades), frames are paced with OS_Byte 19 (VSync) and keys are
 * scanned with OS_Byte 129. GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

extern void arc_writec(int c);
extern int arc_byte(int a, int x, int y);
extern void arc_vduvars(const int *in, int *out);

#define ARC_W 320
#define ARC_H 200
#define ARC_ROW_BYTES 160
#define ARC_SCREEN_BYTES (ARC_H * ARC_ROW_BYTES)
#define ARC_WORDS (ARC_SCREEN_BYTES / 4)
#define ARC_TOP 28                      /* (256 - 200) / 2 lines */

extern int arc_dynamic_size(int area);
extern void arc_dynamic_change(int area, int delta);

/* With two screen banks the game draws straight into the hidden bank (mode
 * 9 already uses the canvas pixel format), so present() only flips banks.
 * If the screen dynamic area cannot hold two banks, the game draws into a
 * RAM canvas and present() copies the changed words. */
#define ARC_BANK_BYTES (256 * ARC_ROW_BYTES)
static uint32_t ram_canvas_w[ARC_WORDS];
static uint32_t prev_w[ARC_WORDS];
static uint32_t *chunky_w = ram_canvas_w;
#define chunky ((uint8_t *)chunky_w)
static uint8_t banked, draw_bank;
static uint16_t palette_target[16], palette_shown[16];
static uint8_t palette_dirty;
static uint32_t text_mask[256];
static volatile uint32_t *screen_w;
static uint16_t frame_clock;
static uint8_t first_frame;

static void use_palette(void) {
    unsigned i;
    for (i = 0; i < 16; i++) palette_target[i] = console_amiga_palette[i];
    palette_dirty = 1;
}

static void write_palette(void) {
    unsigned i;
    for (i = 0; i < 16; i++) {
        uint16_t w = palette_target[i];
        if (w == palette_shown[i]) continue;
        arc_writec(19); arc_writec((int)i); arc_writec(16);
        arc_writec((int)(((w >> 8) & 15u) * 17u));
        arc_writec((int)(((w >> 4) & 15u) * 17u));
        arc_writec((int)((w & 15u) * 17u));
        palette_shown[i] = w;
    }
}

static volatile uint32_t *read_screen_start(void) {
    static const int vars[2] = { 148, -1 };   /* ScreenStart (VDU driver bank) */
    int out[2];
    arc_vduvars(vars, out);
    return (volatile uint32_t *)(uintptr_t)out[0];
}

static void select_draw_bank(uint8_t bank) {
    arc_byte(112, bank, 0);                  /* VDU drivers write to this bank */
    screen_w = read_screen_start();
    chunky_w = (uint32_t *)(uintptr_t)(screen_w + (ARC_TOP * ARC_ROW_BYTES) / 4);
    draw_bank = bank;
}

void console_video_init(void) {
    unsigned bits, col, i;
    int size;
    arc_byte(229, 1, 0);                     /* Escape key generates no escape */
    size = arc_dynamic_size(2);              /* screen memory */
    if (size < 2 * ARC_BANK_BYTES) arc_dynamic_change(2, 2 * ARC_BANK_BYTES - size);
    banked = (uint8_t)(arc_dynamic_size(2) >= 2 * ARC_BANK_BYTES);
    arc_writec(22); arc_writec(9);           /* MODE 9: 320x256, 16 colours */
    arc_writec(23); arc_writec(1);           /* cursor off */
    for (i = 0; i < 8; i++) arc_writec(0);
    screen_w = read_screen_start();
    if (banked) {
        select_draw_bank(1);
        for (i = 0; i < ARC_BANK_BYTES / 4; i++) screen_w[i] = 0;
        select_draw_bank(2);
        for (i = 0; i < ARC_BANK_BYTES / 4; i++) screen_w[i] = 0;
        arc_byte(113, 1, 0);                 /* show bank 1, draw into bank 2 */
    }
    for (bits = 0; bits < 256; bits++) {
        uint32_t mask = 0;
        for (col = 0; col < 8; col++) {
            if (bits & (0x80u >> col)) {
                unsigned byte = col >> 1;
                unsigned shift = byte * 8u + ((col & 1u) ? 4u : 0u);
                mask |= (uint32_t)0x0Fu << shift;
            }
        }
        text_mask[bits] = mask;
    }
    for (i = 0; i < ARC_WORDS; i++) { chunky_w[i] = 0; prev_w[i] = 0; }
    for (i = 0; i < (256u * ARC_ROW_BYTES) / 4u; i++) screen_w[i] = 0;
    for (i = 0; i < 16; i++) palette_shown[i] = 0xFFFFu;
    use_palette();
    write_palette();
    palette_dirty = 0;
    frame_clock = 0;
    first_frame = 1;
}

void console_video_shutdown(void) { }

void console_video_begin(void) {
    uint32_t *w = chunky_w;
    unsigned i;
    use_palette();
    for (i = 0; i < ARC_WORDS / 8; i++) {
        w[0] = 0; w[1] = 0; w[2] = 0; w[3] = 0; w[4] = 0; w[5] = 0; w[6] = 0; w[7] = 0;
        w += 8;
    }
}

static void copy_bytes(uint8_t *dst, const uint8_t *src, unsigned n) {
    while (n--) *dst++ = *src++;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    const uint8_t *src;
    unsigned stride, row, i;
    int s;
    uint8_t aligned;
    if (!image || !image->pixels || image->width < ARC_W) return;
    src = (const uint8_t *)(const void *)image->pixels;
    stride = (unsigned)((image->width + 1) >> 1);
    s = scroll;
    if (s < 0) s = 0;
    if (s > (int)image->width - ARC_W) s = (int)image->width - ARC_W;
    aligned = (uint8_t)(((((uintptr_t)src) | stride) & 3u) == 0 && (int)image->width >= s + ARC_W + 8);
    for (row = 0; row < ARC_H; row++) {
        int sy = (int)MACO_CAM_Y + (int)row;
        uint8_t *dst = chunky + row * ARC_ROW_BYTES;
        if (sy < 0 || sy >= (int)image->height) {
            for (i = 0; i < ARC_ROW_BYTES; i++) dst[i] = 0;
        } else if (aligned) {
            /* 8 pixels per word, leftmost pixel in the low nibble: a scroll of
             * s pixels is a right shift of 4*s bits across word pairs. */
            const uint32_t *s32 = (const uint32_t *)(const void *)
                (src + (unsigned)sy * stride) + (unsigned)(s >> 3);
            uint32_t *d32 = (uint32_t *)(void *)dst;
            unsigned shift = ((unsigned)s & 7u) * 4u;
            if (!shift) {
                for (i = 0; i < ARC_ROW_BYTES / 4; i += 8) {
                    d32[0] = s32[0]; d32[1] = s32[1]; d32[2] = s32[2]; d32[3] = s32[3];
                    d32[4] = s32[4]; d32[5] = s32[5]; d32[6] = s32[6]; d32[7] = s32[7];
                    s32 += 8; d32 += 8;
                }
            } else {
                unsigned back = 32u - shift;
                uint32_t a = s32[0], b;
                for (i = 0; i < ARC_ROW_BYTES / 4; i++) {
                    b = s32[i + 1];
                    d32[i] = (a >> shift) | (b << back);
                    a = b;
                }
            }
        } else {
            const uint8_t *sp = src + (unsigned)sy * stride + (unsigned)(s >> 1);
            if ((s & 1) == 0) {
                copy_bytes(dst, sp, ARC_ROW_BYTES);
            } else {
                for (i = 0; i < ARC_ROW_BYTES; i++)
                    dst[i] = (uint8_t)((sp[i] >> 4) | (sp[i + 1] << 4));
            }
        }
    }
}

static void put_pixel(uint8_t *row, unsigned x, uint8_t color) {
    uint8_t *cell = &row[x >> 1];
    if (x & 1u) *cell = (uint8_t)((*cell & 0x0Fu) | (color << 4));
    else *cell = (uint8_t)((*cell & 0xF0u) | color);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    int left, top, right, bottom, dy, dx;
    const uint8_t *src;
    unsigned stride;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    left = x < 0 ? -x : 0;
    top = y < 0 ? -y : 0;
    right = (int)x + (int)width > ARC_W ? ARC_W - x : (int)width;
    bottom = (int)y + (int)height > ARC_H ? ARC_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    src = (const uint8_t *)(const void *)image->pixels;
    stride = (unsigned)((image->width + 1) >> 1);
    if (flip == 0 && (x & 1) == 0 && (sx & 1) == 0 && ((right - left) & 1) == 0) {
        for (dy = top; dy < bottom; dy++) {
            const uint8_t *srow = src + (uint32_t)(sy + dy) * stride + ((sx + left) >> 1);
            uint8_t *drow = chunky + (uint32_t)(y + dy) * ARC_ROW_BYTES + (unsigned)((x + left) >> 1);
            int pairs = (right - left) >> 1, k;
            for (k = 0; k < pairs; k++) {
                uint8_t value = srow[k], mask;
                if (!value) continue;
                mask = (uint8_t)(((value & 0x0Fu) ? 0x0Fu : 0u) | ((value & 0xF0u) ? 0xF0u : 0u));
                drow[k] = (uint8_t)((drow[k] & (uint8_t)~mask) | (value & mask));
            }
        }
    } else {
        for (dy = top; dy < bottom; dy++) {
            unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
            const uint8_t *srow = src + (uint32_t)(sy + py) * stride;
            uint8_t *drow = chunky + (uint32_t)(y + dy) * ARC_ROW_BYTES;
            for (dx = left; dx < right; dx++) {
                unsigned source_x = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                unsigned sxx = sx + source_x;
                uint8_t color = (uint8_t)((srow[sxx >> 1] >> ((sxx & 1u) ? 4 : 0)) & 0x0Fu);
                if (color) put_pixel(drow, (unsigned)(x + dx), color);
            }
        }
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    unsigned tr, tg, tb, keep, i;
    if (!alpha) { use_palette(); return; }
    tr = ((unsigned)red * 15u + 127u) / 255u;
    tg = ((unsigned)green * 15u + 127u) / 255u;
    tb = ((unsigned)blue * 15u + 127u) / 255u;
    keep = 255u - alpha;
    for (i = 0; i < 16; i++) {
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
    while (*text && x < ARC_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127];
        int row, col;
        for (row = 0; row < 8; row++) {
            int sy = y + row + 1;
            uint8_t bits = glyph[row];
            uint8_t *srow;
            if (!bits || sy < 0 || sy >= ARC_H) continue;
            srow = chunky + (unsigned)sy * ARC_ROW_BYTES;
            for (col = 0; col < 8; col++) {
                int sx = x + col + 1;
                if (sx >= 0 && sx < ARC_W && (bits & (0x80u >> col))) put_pixel(srow, (unsigned)sx, 0);
            }
        }
        if ((x & 7) == 0 && x >= 0 && x + 8 <= ARC_W && y >= 0 && y + 8 <= ARC_H) {
            for (row = 0; row < 8; row++) {
                uint8_t bits = glyph[row];
                uint32_t *word;
                if (!bits) continue;
                word = (uint32_t *)(void *)(chunky + (unsigned)(y + row) * ARC_ROW_BYTES + (unsigned)(x >> 1));
                *word |= text_mask[bits];
            }
        } else {
            for (row = 0; row < 8; row++) {
                int py = y + row;
                uint8_t bits;
                uint8_t *drow;
                if (py < 0 || py >= ARC_H) continue;
                bits = glyph[row];
                if (!bits) continue;
                drow = chunky + (unsigned)py * ARC_ROW_BYTES;
                for (col = 0; col < 8; col++) {
                    int px = x + col;
                    if (px >= 0 && px < ARC_W && (bits & (0x80u >> col))) put_pixel(drow, (unsigned)px, 15);
                }
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_present(void) {
    const uint32_t *src = chunky_w;
    uint32_t *prev = prev_w;
    volatile uint32_t *dst = screen_w + (ARC_TOP * ARC_ROW_BYTES) / 4;
    unsigned i;
    if (banked) {
        arc_byte(113, draw_bank, 0);         /* display the finished bank ... */
        arc_byte(19, 0, 0);                  /* ... from the next vertical sync */
        if (palette_dirty) { write_palette(); palette_dirty = 0; }
        select_draw_bank((uint8_t)(draw_bank == 1 ? 2 : 1));
        frame_clock++;
        return;
    }
    arc_byte(19, 0, 0);                      /* wait for vertical sync */
    if (palette_dirty) { write_palette(); palette_dirty = 0; }
    if (first_frame) {
        for (i = 0; i < ARC_WORDS; i++) { dst[i] = src[i]; prev[i] = src[i]; }
        first_frame = 0;
    } else {
        for (i = 0; i < ARC_WORDS; i++) {
            uint32_t v = src[i];
            if (v != prev[i]) { dst[i] = v; prev[i] = v; }
        }
    }
    frame_clock++;
}

static int key_down(int inkey_code) {
    return (arc_byte(129, inkey_code & 0xFF, 0xFF) & 0xFF) == 0xFF;
}

uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    if (key_down(-26)) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (key_down(-122)) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (key_down(-58)) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (key_down(-42)) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (key_down(-74)) keys |= (uint8_t)(1u << HAL_KEY_ENTER);   /* Return */
    if (key_down(-99) || key_down(-98)) keys |= (uint8_t)(1u << HAL_KEY_FIRE); /* Space, Z */
    if (key_down(-113) || key_down(-67)) keys |= (uint8_t)(1u << HAL_KEY_ESC); /* Escape, X */
    return keys;
}

void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 50; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas;
    canvas.pixels = NULL; canvas.width = 0; canvas.height = 0; canvas.stride = 0;
    canvas.format = CONSOLE_RGBA5551;
    return canvas;
}

#include "../common/mode7_4bpp.h"

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    m7_4bpp_render_linear(chunky, ARC_W, ARC_H, floor_img, sky_img,
                          cam_x, cam_y, cam_a, zoom, sky_scroll, sky_sy);
}

void console_video_image_ex(const ConsoleImage *image, int16_t cx, int16_t cy,
                            uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                            int16_t angle_deg, uint8_t alpha) {
    m7_4bpp_sprite_ex_linear(chunky, ARC_W, ARC_H, image, cx, cy, flip,
                             sx_pct, sy_pct, angle_deg, alpha);
}

#ifdef MACONDO_DISC_EXTERNAL_ASSETS
extern int arc_file_load(const char *path, void *dst);
extern void *arc_rma_alloc(unsigned int size);

void *macondo_asset_alloc(unsigned size) {
    if (!size) return NULL;
    return arc_rma_alloc((size + 15u) & ~15u);
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    char riscos_path[48];
    unsigned i = 0u, j = 0u;
    static const char prefix[] = "ADFS::0.$.";
    if (!path || !buffer) return 0;
    if (size == 0u) return 1;
    while (prefix[i]) { riscos_path[i] = prefix[i]; i++; }
    while (path[j] && path[j] != '.' && i < sizeof(riscos_path) - 1u) {
        char c = path[j++];
        if (c >= 'a' && c <= 'z') c = (char)(c - 'a' + 'A');
        riscos_path[i++] = c;
    }
    riscos_path[i] = '\0';
    return arc_file_load(riscos_path, buffer) == 0 ? 1 : 0;
}
#endif
