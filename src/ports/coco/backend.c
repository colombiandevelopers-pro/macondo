/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native TRS-80 Color Computer 3 backend (GIME, 160x192, 4 colours).
 *
 * Two rendering modes share the GIME native 160x192 4-colour 2bpp screen:
 *
 *  - Overlay screens without a level map use two 7,680-byte stride-40
 *    framebuffers in physical RAM banks 0x30/0x31 mapped through CPU slot 0.
 *    Each buffer remembers the byte-aligned overlay rectangles drawn on it;
 *    when a buffer is reused as the back buffer two frames later only those
 *    rectangles are cleared to the black backdrop instead of clearing the
 *    complete screen.
 *
 *  - Level maps use the GIME horizontal virtual-screen mode ($FF9F bit 7):
 *    scanlines advance by 256 bytes and the low seven bits select an even
 *    byte column (8-pixel granularity) as the horizontal scroll origin.
 *    The compact 1-byte map cells are expanded once into a pristine
 *    640x192 stride-256 map (6 RAM pages) and copied into two display
 *    buffers. The back buffer restores only its old overlay rectangles from
 *    the pristine map before sprites/text are drawn; the GIME scans the
 *    completed buffer directly. No per-frame map row copy is needed.
 *
 * Globals/stack live in CPU slot 3 (0x6000-0x7FFF, bank 0x3B). Two non-map
 * buffers and three map buffers (pristine + A + B) fit comfortably in the
 * 512 KiB CoCo 3 RAM. Overlay blitters and rectangle copies run from
 * coco_helpers.s. */
#include <stdint.h>
#include <string.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define COCO_W 160u
#define COCO_H 192u
#define COCO_STRIDE 40u
#define COCO_MAP_STRIDE 256u
#define COCO_MAP_CROP_TILES 3u

#define VREG(a) (*(uint8_t *)(uint16_t)(a))

#define FB_A_BANK 0x30u
#define FB_B_BANK 0x31u
#define COCO_GLOBALS_BANK 0x3Bu
#define MAP_PRISTINE_BASE 0x00u
#define MAP_A_BASE 0x06u
#define MAP_B_BASE 0x0Cu
#define RECT_MAX 96u

/* Globals shared with coco_helpers.s. */
uint8_t coco_fill_byte;
const char *coco_text_src;
uint16_t coco_text_dst;
const uint8_t *coco_sprite_src;
uint16_t coco_sprite_dst;
uint8_t coco_sprite_flags;
uint8_t coco_sprite_rows;
uint8_t coco_blend_tmp;
uint16_t coco_rect_src;
uint16_t coco_rect_dst;
uint8_t coco_rect_words;
uint16_t coco_rect_delta;
uint8_t coco_rect_rows;

extern void coco_clear_fb(void);
extern void coco_fill_window(void);
extern void coco_copy_8k(void);
extern void coco_copy_rect(void);
extern void coco_clear_rect(void);
extern void coco_draw_text40(void);
extern void coco_draw_text256(void);
extern void coco_draw_sprite16(void);
extern void coco_wait_vsync(void);

static uint8_t rect_y[4][RECT_MAX];
static uint8_t rect_x[4][RECT_MAX];
static uint8_t rect_w[4][RECT_MAX];
static uint8_t rect_h[4][RECT_MAX];
static uint8_t rect_count[4];
static uint8_t front_idx, back_idx;
static uint8_t frame_mode;       /* 0 none, 1 non-map stride 40, 2 map stride 256 */
static uint8_t map_mapped_bank;
static uint8_t pending_scroll_byte;
static uint16_t frame_clock;
static const ConsoleImage *current_map;

static void wait_vsync(void)
{
    coco_wait_vsync();
}

static void keyboard_init(void)
{
    /* PIA0 CA2/CB2 are the sound-mux SEL1/SEL2 lines and must be low outputs
     * (set/reset mode: bits 5/4 = 11, bit 3 = 0 resets low). PA rows are
     * inputs; PB columns are outputs. */
    VREG(0xFF01u) = 0x30u; /* CRA: select DDRA, CA2 reset low */
    VREG(0xFF00u) = 0x00u; /* rows are inputs */
    VREG(0xFF01u) = 0x34u; /* select ORA data register, CA2 low */
    VREG(0xFF03u) = 0x30u; /* CRB: select DDRB, CB2 reset low */
    VREG(0xFF02u) = 0xFFu; /* columns are outputs */
    VREG(0xFF03u) = 0x34u; /* select ORB data register, CB2 low */
}

static uint8_t scan_column(uint8_t column)
{
    VREG(0xFF02u) = (uint8_t)(0xFFu ^ (uint8_t)(1u << column));
    {
        uint8_t rows = VREG(0xFF00u);
        return (uint8_t)((rows ^ 0x7Fu) & 0x7Fu);
    }
}

static uint8_t back_fb_bank(void)
{
    return (uint8_t)(back_idx ? FB_B_BANK : FB_A_BANK);
}

static uint8_t back_map_base(void)
{
    return (uint8_t)(back_idx ? MAP_B_BASE : MAP_A_BASE);
}

static uint8_t map_group_bank(uint16_t row)
{
    uint8_t bank = (uint8_t)(back_map_base() + (uint8_t)((row >> 6) << 1));
    if (bank != map_mapped_bank) {
        VREG(0xFFA1u) = bank;
        VREG(0xFFA2u) = (uint8_t)(bank + 1u);
        map_mapped_bank = bank;
    }
    return bank;
}

/* Map buffer row pointer inside the currently mapped 64-row window. */
static uint8_t *map_row_ptr(uint16_t row)
{
    map_group_bank(row);
    return (uint8_t *)(uint16_t)(0x2000u + ((row & 63u) << 8));
}

static void add_rect(uint8_t y, uint8_t x0, uint8_t x1, uint8_t h)
{
    uint8_t slot, count, x, xe, w;
    if (frame_mode == 2u) {
        x0 = (uint8_t)(x0 + pending_scroll_byte);
        x1 = (uint8_t)(x1 + pending_scroll_byte);
    }
    x = (uint8_t)(x0 & 0xFEu);
    xe = (uint8_t)((x1 + 1u) & 0xFEu);
    if (xe <= x) return;
    w = (uint8_t)(xe - x);
    if (w == 0u) return;
    slot = (uint8_t)((frame_mode == 2u ? 2u : 0u) + back_idx);
    count = rect_count[slot];
    if (count >= RECT_MAX) return;
    rect_y[slot][count] = y;
    rect_x[slot][count] = x;
    rect_w[slot][count] = w;
    rect_h[slot][count] = h;
    rect_count[slot] = (uint8_t)(count + 1u);
}

static void clear_nonmap_rect(uint8_t y, uint8_t x, uint8_t w, uint8_t h)
{
    coco_rect_dst = (uint16_t)((uint16_t)y * COCO_STRIDE + x);
    coco_rect_words = (uint8_t)(w >> 1);
    coco_rect_delta = (uint16_t)(COCO_STRIDE - w);
    coco_rect_rows = h;
    coco_clear_rect();
}

static void restore_map_rect(uint8_t y, uint8_t x, uint8_t w, uint8_t h)
{
    uint16_t row = y;
    uint16_t end = (uint16_t)(y + h);
    while (row < end) {
        uint16_t page = (uint16_t)(row >> 5);
        uint16_t left = (uint16_t)(end - row);
        uint16_t chunk = (uint16_t)(32u - (row & 31u));
        uint16_t local = (uint16_t)(row & 31u);
        if (chunk > left) chunk = left;
        VREG(0xFFA0u) = (uint8_t)(MAP_PRISTINE_BASE + page);
        VREG(0xFFA1u) = (uint8_t)(back_map_base() + page);
        coco_rect_src = (uint16_t)((local << 8) + x);
        coco_rect_dst = (uint16_t)(0x2000u + (local << 8) + x);
        coco_rect_words = (uint8_t)(w >> 1);
        coco_rect_delta = (uint16_t)(COCO_MAP_STRIDE - w);
        coco_rect_rows = (uint8_t)chunk;
        coco_copy_rect();
        row += chunk;
    }
    map_mapped_bank = 0xFFu;
}

static void prepare_mode(uint8_t mode)
{
    uint8_t slot, i;
    if (frame_mode == mode) return;
    frame_mode = mode;
    slot = (uint8_t)((mode == 2u ? 2u : 0u) + back_idx);
    i = rect_count[slot];
    if (mode == 1u) {
        VREG(0xFFA0u) = back_fb_bank();
        while (i) {
            i--;
            clear_nonmap_rect(rect_y[slot][i], rect_x[slot][i],
                              rect_w[slot][i], rect_h[slot][i]);
        }
    } else {
        while (i) {
            i--;
            restore_map_rect(rect_y[slot][i], rect_x[slot][i],
                             rect_w[slot][i], rect_h[slot][i]);
        }
        map_mapped_bank = 0xFFu;
    }
    rect_count[slot] = 0;
}

void console_video_init(void)
{
    uint8_t i;
    asm
    {
        orcc #$50
    }
    VREG(0xFFD9u) = 0x00u;  /* request 1.79 MHz CPU clock */
    VREG(0xFF90u) = 0x47u;  /* native GIME, MMU on, SCS on, 32K ext cart */
    VREG(0xFF91u) = 0x00u;  /* MMU task 0 */
    VREG(0xFF92u) = 0x00u;
    VREG(0xFF93u) = 0x00u;
    VREG(0xFFA3u) = COCO_GLOBALS_BANK;
    VREG(0xFF98u) = 0x80u;  /* graphics, 1 line per row, 60 Hz */
    VREG(0xFF99u) = 0x0Du;  /* 192 lines, 40 bytes/row, 4 colours (160px) */
    VREG(0xFF9Au) = 0x00u;  /* black border */
    VREG(0xFF9Cu) = 0x00u;
    VREG(0xFF9Fu) = 0x00u;
    for (i = 0; i < 16u; i++)
        VREG(0xFFB0u + i) = i < 4u ? console_coco_palette[i] : 0x00u;

    /* Clear both stride-40 non-map buffers once; subsequent frames erase only
     * the previous overlay rectangles. */
    VREG(0xFFA0u) = FB_A_BANK;
    coco_clear_fb();
    VREG(0xFFA0u) = FB_B_BANK;
    coco_clear_fb();

    /* GIME display base = physical bank 0x30 * 0x2000 = 0x60000. */
    VREG(0xFF9Du) = 0xC0u;
    VREG(0xFF9Eu) = 0x00u;
    VREG(0xFF9Fu) = 0x00u;
    for (i = 0; i < 4u; i++) rect_count[i] = 0u;
    front_idx = 0u;
    back_idx = 1u;
    frame_mode = 0u;
    map_mapped_bank = 0xFFu;
    pending_scroll_byte = 0u;
    frame_clock = 0;
    current_map = 0;
    VREG(0xFFA0u) = back_fb_bank();
    keyboard_init();
}

void console_video_shutdown(void)
{
    VREG(0xFF98u) = 0x00u;
}

void console_video_begin(void)
{
    frame_mode = 0u;
    pending_scroll_byte = 0u;
}

static void render_map(const ConsoleImage *image)
{
    const uint8_t *cells = image->pixels;
    uint8_t bg_byte;
    uint8_t group, sub, col;
    if (!cells || image->width < 640u || image->height < 240u) return;
    bg_byte = (uint8_t)((uint8_t)image->native_palette * 0x55u);
    coco_fill_byte = bg_byte;
    for (group = 0; group < 3u; group++) {
        uint8_t bank = (uint8_t)(MAP_PRISTINE_BASE + group * 2u);
        VREG(0xFFA1u) = bank;
        VREG(0xFFA2u) = (uint8_t)(bank + 1u);
        coco_fill_window();
        for (sub = 0; sub < 4u; sub++) {
            uint8_t tr = (uint8_t)(group * 4u + sub);
            uint16_t src_row = (uint16_t)(COCO_MAP_CROP_TILES + tr);
            uint16_t base = (uint16_t)(0x2000u + (uint16_t)sub * 0x1000u);
            for (col = 0; col < 40u; col++) {
                uint8_t cell = cells[(uint16_t)(src_row * 40u + col)];
                uint8_t ident, flags;
                const uint8_t *tile;
                uint8_t *dst;
                if (!cell) continue;
                ident = (uint8_t)(cell & 0x3Fu);
                if (!ident || ident > CONSOLE_IMAGE_COUNT) continue;
                tile = console_images[ident - 1u].pixels;
                if (!tile) continue;
                flags = (uint8_t)(cell & 0xC0u);
                dst = (uint8_t *)(uint16_t)(base + (uint16_t)col * 4u);
                if (!flags) {
                    uint8_t row;
                    for (row = 0; row < 16u; row++) {
                        dst[0] = tile[0];
                        dst[1] = tile[1];
                        dst[2] = tile[2];
                        dst[3] = tile[3];
                        tile += 4;
                        dst += COCO_MAP_STRIDE;
                    }
                } else {
                    int16_t row, px;
                    for (row = 0; row < 16; row++) {
                        int16_t sy = (flags & 0x40u) ? (int16_t)(15 - row) : row;
                        uint8_t *drow = (uint8_t *)(uint16_t)(base +
                            (uint16_t)col * 4u + (uint16_t)row * COCO_MAP_STRIDE);
                        for (px = 0; px < 16; px++) {
                            int16_t sx = (flags & 0x80u) ? (int16_t)(15 - px) : px;
                            uint8_t pixel = (uint8_t)((tile[(uint16_t)sy * 4u +
                                ((uint16_t)sx >> 2)] >> ((3u - ((uint16_t)sx & 3u)) * 2u)) & 3u);
                            uint8_t shift;
                            if (!pixel) continue;
                            shift = (uint8_t)((3u - ((uint16_t)px & 3u)) * 2u);
                            drow[(uint16_t)px >> 2] = (uint8_t)(
                                (drow[(uint16_t)px >> 2] & (uint8_t)~(3u << shift)) |
                                (uint8_t)(pixel << shift));
                        }
                    }
                }
            }
        }
    }
    map_mapped_bank = 0xFFu;
}

static void copy_pristine_to_maps(void)
{
    uint8_t i;
    for (i = 0; i < 6u; i++) {
        VREG(0xFFA0u) = (uint8_t)(MAP_PRISTINE_BASE + i);
        VREG(0xFFA1u) = (uint8_t)(MAP_A_BASE + i);
        coco_copy_8k();
    }
    for (i = 0; i < 6u; i++) {
        VREG(0xFFA0u) = (uint8_t)(MAP_PRISTINE_BASE + i);
        VREG(0xFFA1u) = (uint8_t)(MAP_B_BASE + i);
        coco_copy_8k();
    }
    map_mapped_bank = 0xFFu;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    int16_t max_scroll;
    if (!image || !image->pixels) return;
    if (image->width < 640u || image->height < 240u) return;
    max_scroll = (int16_t)(image->width - COCO_W);
    if (scroll < 0) scroll = 0;
    if (scroll > max_scroll) scroll = max_scroll;
    if (image != current_map) {
        current_map = image;
        render_map(image);
        copy_pristine_to_maps();
        rect_count[2] = 0u;
        rect_count[3] = 0u;
        frame_mode = 2u;
        map_mapped_bank = 0xFFu;
    } else {
        prepare_mode(2u);
    }
    /* Horizontal virtual screen offset is even bytes: 8-pixel granularity. */
    pending_scroll_byte = (uint8_t)(((uint16_t)scroll >> 2) & 0xFEu);
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    const uint8_t *pixels;
    uint16_t stride, src_row;
    int16_t px0, px1, py0, py1, py, px;
    int16_t x0, x1, y0, y1;
    uint8_t fast;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint16_t)sx + width > image->width ||
        (uint16_t)sy + height > image->height) return;
    if (x >= (int16_t)COCO_W || y >= (int16_t)COCO_H ||
        x + (int16_t)width <= 0 || y + (int16_t)height <= 0) return;
    if (frame_mode == 0u) prepare_mode(1u);

    fast = (image->width == 16u && image->height == 16u &&
            sx == 0u && sy == 0u && width == 16u && height == 16u &&
            x >= 0 && x <= 144 && y >= 0 && y <= 176) ? 1u : 0u;
    if (fast && frame_mode == 2u && (y & 63) > 48) fast = 0u;
    if (fast) x = (int16_t)(x & ~3);

    x0 = x; x1 = (int16_t)(x + (int16_t)width);
    y0 = y; y1 = (int16_t)(y + (int16_t)height);
    if (x0 < 0) x0 = 0;
    if (x1 > (int16_t)COCO_W) x1 = (int16_t)COCO_W;
    if (y0 < 0) y0 = 0;
    if (y1 > (int16_t)COCO_H) y1 = (int16_t)COCO_H;
    add_rect((uint8_t)y0, (uint8_t)((uint16_t)x0 >> 2),
             (uint8_t)(((uint16_t)x1 + 3u) >> 2), (uint8_t)(y1 - y0));

    pixels = image->pixels;
    stride = (uint16_t)(image->width >> 2);
    if (fast) {
        coco_sprite_src = pixels;
        coco_sprite_flags = (uint8_t)((flip & 1u) | (flip & 2u) |
                                      (frame_mode == 2u ? 4u : 0u));
        coco_sprite_rows = 16u;
        if (frame_mode == 2u) {
            map_group_bank((uint16_t)y);
            coco_sprite_dst = (uint16_t)(0x2000u + (((uint16_t)y & 63u) << 8) +
                                         pending_scroll_byte + ((uint16_t)x >> 2));
            coco_draw_sprite16();
        } else {
            prepare_mode(1u);
            coco_sprite_dst = (uint16_t)((uint16_t)y * COCO_STRIDE + ((uint16_t)x >> 2));
            coco_draw_sprite16();
        }
        return;
    }

    px0 = x < 0 ? (int16_t)(-x) : 0;
    px1 = (x + (int16_t)width > (int16_t)COCO_W)
        ? (int16_t)((int16_t)COCO_W - x) : (int16_t)width;
    py0 = y < 0 ? (int16_t)(-y) : 0;
    py1 = (y + (int16_t)height > (int16_t)COCO_H)
        ? (int16_t)((int16_t)COCO_H - y) : (int16_t)height;
    for (py = py0; py < py1; py++) {
        int16_t src_py = (flip & 2u) ? (int16_t)(height - 1u - py) : py;
        const uint8_t *srow = pixels + (uint16_t)(sy + (uint16_t)src_py) * stride;
        uint8_t *drow;
        uint16_t rowbase;
        if (frame_mode == 2u) {
            drow = map_row_ptr((uint16_t)(y + py)) + pending_scroll_byte;
        } else {
            drow = (uint8_t *)0;
            rowbase = (uint16_t)((uint16_t)(y + py) * COCO_STRIDE);
        }
        for (px = px0; px < px1; px++) {
            int16_t src_px = (flip & 1u) ? (int16_t)(width - 1u - px) : px;
            uint16_t sx2 = (uint16_t)(sx + (uint16_t)src_px);
            uint8_t pixel = (uint8_t)((srow[sx2 >> 2] >>
                ((3u - (sx2 & 3u)) * 2u)) & 3u);
            uint16_t dx;
            uint8_t shift, mask;
            if (!pixel) continue;
            dx = (uint16_t)(x + px);
            shift = (uint8_t)((3u - (dx & 3u)) * 2u);
            mask = (uint8_t)(3u << shift);
            if (frame_mode == 2u) {
                drow[dx >> 2] = (uint8_t)((drow[dx >> 2] & (uint8_t)~mask) |
                                          (uint8_t)(pixel << shift));
            } else {
                uint8_t *cell = (uint8_t *)(uint16_t)(rowbase + (dx >> 2));
                *cell = (uint8_t)((*cell & (uint8_t)~mask) | (uint8_t)(pixel << shift));
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    const char *p;
    uint16_t len = 0, i;
    int16_t x1, y1;
    uint8_t fast = 1u;
    (void)color;
    if (!text || !*text) return;
    if (frame_mode == 0u) prepare_mode(1u);
    p = text;
    while (p[len]) {
        unsigned char ch = (unsigned char)p[len];
        if (ch < 32u || ch > 126u) fast = 0u;
        len++;
    }
    if (len == 0u) return;
    x1 = (int16_t)(x + (int16_t)(len << 3));
    y1 = (int16_t)(y + 8);
    if (x1 <= 0 || x >= (int16_t)COCO_W || y1 <= 0 || y >= (int16_t)COCO_H) return;
    {
        int16_t cx0 = x < 0 ? 0 : x;
        int16_t cx1 = x1 > (int16_t)COCO_W ? (int16_t)COCO_W : x1;
        int16_t cy0 = y < 0 ? 0 : y;
        int16_t cy1 = y1 > (int16_t)COCO_H ? (int16_t)COCO_H : y1;
        add_rect((uint8_t)cy0, (uint8_t)((uint16_t)cx0 >> 2),
                 (uint8_t)(((uint16_t)cx1 + 3u) >> 2), (uint8_t)(cy1 - cy0));
    }
    if (!(fast && x >= 0 && y >= 0 && (x & 3) == 0 &&
          x1 <= (int16_t)COCO_W && y1 <= (int16_t)COCO_H)) {
        /* Generic clipped fallback from the generated 2bpp LUT rows. */
        const char *str = text;
        while (*str && x < (int16_t)COCO_W) {
            unsigned char ch = (unsigned char)*str++;
            unsigned char idx = (ch >= 32u && ch <= 126u)
                ? (unsigned char)(ch - 32u) : 0u;
            int16_t row, col;
            for (row = 0; row < 8; row++) {
                int16_t py = (int16_t)(y + row);
                uint16_t off;
                uint8_t val_hi, val_lo;
                if (py < 0 || py >= (int16_t)COCO_H) continue;
                off = (uint16_t)((uint16_t)idx * 32u + (uint16_t)row * 4u);
                val_hi = coco_font_lut[off];
                val_lo = coco_font_lut[off + 1u];
                for (col = 0; col < 8; col++) {
                    int16_t px = (int16_t)(x + col);
                    uint8_t *cell;
                    uint8_t bit, shift;
                    if (!(col < 4 ? (val_hi & (0x40u >> (col << 1)))
                                  : (val_lo & (0x40u >> ((col - 4) << 1))))) continue;
                    if (px < 0 || px >= (int16_t)COCO_W) continue;
                    if (frame_mode == 2u) {
                        cell = map_row_ptr((uint16_t)py) + pending_scroll_byte +
                               ((uint16_t)px >> 2);
                    } else {
                        cell = (uint8_t *)(uint16_t)((uint16_t)py * COCO_STRIDE +
                                                     ((uint16_t)px >> 2));
                    }
                    shift = (uint8_t)((3u - ((uint16_t)px & 3u)) * 2u);
                    bit = (uint8_t)(1u << shift);
                    *cell = (uint8_t)((*cell & (uint8_t)~(3u << shift)) | bit);
                }
            }
            x = (int16_t)(x + 8);
        }
        return;
    }
    if (frame_mode == 2u) {
        if ((y & 63) > 56) {
            /* Line crosses a 64-row map window: slow per-row fallback. */
            /* Reuse generic path by temporarily marking fast=0 is overkill here;
             * this case is rare, so map rows directly. */
            const char *str = text;
            while (*str && x < (int16_t)COCO_W) {
                unsigned char ch = (unsigned char)*str++;
                unsigned char idx = (ch >= 32u && ch <= 126u)
                    ? (unsigned char)(ch - 32u) : 0u;
                int16_t row, col;
                for (row = 0; row < 8; row++) {
                    int16_t py = (int16_t)(y + row);
                    uint16_t off = (uint16_t)((uint16_t)idx * 32u + (uint16_t)row * 4u);
                    uint8_t val_hi = coco_font_lut[off];
                    uint8_t val_lo = coco_font_lut[off + 1u];
                    uint8_t *drow = map_row_ptr((uint16_t)py) + pending_scroll_byte;
                    for (col = 0; col < 8; col++) {
                        int16_t px = (int16_t)(x + col);
                        uint8_t *cell;
                        uint8_t bit, shift;
                        if (!(col < 4 ? (val_hi & (0x40u >> (col << 1)))
                                      : (val_lo & (0x40u >> ((col - 4) << 1))))) continue;
                        cell = drow + ((uint16_t)px >> 2);
                        shift = (uint8_t)((3u - ((uint16_t)px & 3u)) * 2u);
                        bit = (uint8_t)(1u << shift);
                        *cell = (uint8_t)((*cell & (uint8_t)~(3u << shift)) | bit);
                    }
                }
                x = (int16_t)(x + 8);
            }
            return;
        }
        map_group_bank((uint16_t)y);
        coco_text_src = text;
        coco_text_dst = (uint16_t)(0x2000u + (((uint16_t)y & 63u) << 8) +
                                   pending_scroll_byte + ((uint16_t)x >> 2));
        coco_draw_text256();
    } else {
        prepare_mode(1u);
        coco_text_src = text;
        coco_text_dst = (uint16_t)((uint16_t)y * COCO_STRIDE + ((uint16_t)x >> 2));
        coco_draw_text40();
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha)
{
    (void)red; (void)green; (void)blue; (void)alpha;
}

void console_video_present(void)
{
    uint8_t base;
    if (frame_mode == 0u) prepare_mode(1u);
    wait_vsync();
    if (frame_mode == 2u) {
        base = back_map_base();
        {
            /* Map buffers already hold the 192 cropped rows (48..239). */
            uint16_t v = (uint16_t)((uint16_t)base * 0x0400u);
            VREG(0xFF9Du) = (uint8_t)(v >> 8);
            VREG(0xFF9Eu) = (uint8_t)(v & 0xFFu);
        }
        VREG(0xFF9Fu) = (uint8_t)(0x80u | (uint8_t)(pending_scroll_byte >> 1));
    } else {
        base = back_fb_bank();
        VREG(0xFF9Du) = (uint8_t)(base << 2);
        VREG(0xFF9Eu) = 0x00u;
        VREG(0xFF9Fu) = 0x00u;
    }
    front_idx = back_idx;
    back_idx = (uint8_t)(back_idx ^ 1u);
    frame_mode = 0u;
    frame_clock++;
}

uint8_t console_input_poll(void)
{
    uint8_t keys = 0;
    uint8_t rows;
    rows = scan_column(3u);
    if (rows & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_UP);
    rows = scan_column(4u);
    if (rows & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    rows = scan_column(5u);
    if (rows & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    rows = scan_column(6u);
    if (rows & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    rows = scan_column(7u);
    if (rows & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    rows = scan_column(0u);
    if (rows & 0x40u) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    rows = scan_column(1u);
    if (rows & 0x40u) keys |= (uint8_t)(1u << HAL_KEY_ESC);
    VREG(0xFF02u) = 0xFFu;
    return keys;
}

void console_hal_poll(void)
{
    (void)console_input_poll();
}

uint16_t console_clock(void)
{
    return frame_clock;
}

uint16_t console_clock_hz(void)
{
    return 60u;
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = 0;
    c.width = 0;
    c.height = 0;
    c.stride = 0;
    c.format = CONSOLE_RGBA5551;
    return c;
}
