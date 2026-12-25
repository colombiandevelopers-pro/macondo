/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari 8-bit / 5200: ANTIC mode E (160x192 four-colour bitmap), POKEY tones.
 *
 * The 8-bit build streams a 32-column ring per mode-E scanline and uses
 * HSCROL for pixel-exact horizontal scrolling; the display list has one LMS
 * pointer per line.  The 5200 keeps the smaller 160x128 direct window and the
 * column-streamed renderer so its 16 KiB RAM budget stays untouched.
 */
#include <stdint.h>
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#ifdef __ATARI5200__
#include <atari5200.h>
#include <joystick.h>
#else
#include <atari.h>
#endif
#ifndef __ATARI5200__
extern void atari_draw_sprite_fast(void);
#endif

#ifndef MACO_SCREEN_ADDR
#define MACO_SCREEN_ADDR 0xA000u
#endif
#ifndef MACO_DL_ADDR
#define MACO_DL_ADDR 0x9C00u
#endif
#ifndef MACO_VIEW_H
#define MACO_VIEW_H 192
#endif
#define SCREEN_COLS 20
#define ANTIC_E 0x0E

#define ANTIC_DMACTL (*(volatile uint8_t *)0xD400)
#define ANTIC_DLISTL (*(volatile uint8_t *)0xD402)
#define ANTIC_DLISTH (*(volatile uint8_t *)0xD403)
#define ANTIC_HSCROL (*(volatile uint8_t *)0xD404)
#define ANTIC_VSCROL (*(volatile uint8_t *)0xD405)
#ifdef __ATARI5200__
#define ANTIC_COLPM0 (*(volatile uint8_t *)0xC012)
#define ANTIC_COLPF0 (*(volatile uint8_t *)0xC016)
#define ANTIC_COLPF1 (*(volatile uint8_t *)0xC017)
#define ANTIC_COLPF2 (*(volatile uint8_t *)0xC018)
#define ANTIC_COLPF3 (*(volatile uint8_t *)0xC019)
#define ANTIC_COLBK  (*(volatile uint8_t *)0xC01A)
#define POKEY_AUDC1  (*(volatile uint8_t *)0xE801)
#define POKEY_AUDC2  (*(volatile uint8_t *)0xE803)
#define POKEY_AUDF1  (*(volatile uint8_t *)0xE800)
#define POKEY_AUDF2  (*(volatile uint8_t *)0xE802)
#define POKEY_AUDCTL (*(volatile uint8_t *)0xE808)
#else
#define ANTIC_COLPM0 (*(volatile uint8_t *)0xD012)
#define ANTIC_COLPF0 (*(volatile uint8_t *)0xD016)
#define ANTIC_COLPF1 (*(volatile uint8_t *)0xD017)
#define ANTIC_COLPF2 (*(volatile uint8_t *)0xD018)
#define ANTIC_COLPF3 (*(volatile uint8_t *)0xD019)
#define ANTIC_COLBK  (*(volatile uint8_t *)0xD01A)
#define POKEY_AUDC1  (*(volatile uint8_t *)0xD201)
#define POKEY_AUDC2  (*(volatile uint8_t *)0xD203)
#define POKEY_AUDF1  (*(volatile uint8_t *)0xD200)
#define POKEY_AUDF2  (*(volatile uint8_t *)0xD202)
#define POKEY_AUDCTL (*(volatile uint8_t *)0xD208)
#endif
#define ANTIC_CHBASE (*(volatile uint8_t *)0xD409)
#define PORTB        (*(volatile uint8_t *)0xD301)

#ifndef __ATARI5200__
#define ROW_STRIDE 64
#define ROW_COLS 32
#define VIS_COLS 21
#define ROW_MAX_P 11
#define HUD_OFFSET 0x300u
#define SPR_SAVE_OFFSET 0x500u
#define HUD_PTR ((uint8_t *)(MACO_DL_ADDR + HUD_OFFSET))
#define SPR_SAVE_PTR ((uint8_t *)(MACO_DL_ADDR + SPR_SAVE_OFFSET))
#define DL_LINE(y) ((uint8_t *)(MACO_DL_ADDR + 3u + (uint16_t)(y) * 3u))
#endif

#define maps maco_level_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
static uint8_t compact_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + row);
    uint8_t meta = maps[level < MACO_MAP_COUNT ? level : 0][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
}
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
#ifdef __ATARI5200__
static Text texts[10], shown[10];
#else
#define TEXTS_PTR ((Text *)0xB800u)
#define SHOWN_PTR ((Text *)0xB85Au)
#define texts TEXTS_PTR
#define shown SHOWN_PTR
#endif
static uint8_t text_count, shown_count;
static SpriteDraw sprites[8];
static uint8_t sprite_count;

#ifdef __ATARI5200__
#define SPLIT_LINE 48u
#define SCREEN_ADDR2 0x1000u
static SpriteDraw prev_sprites[8];
static uint8_t prev_sprite_count;
#else
static uint8_t frame_phase;
static int16_t last_scroll_x;
static uint8_t rot_cursor;
static uint8_t spr_save_count;
static uint8_t spr_save_bx[8];
static int16_t spr_save_sy[8];
#endif

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

static const uint8_t atari_pix_shift[4] = {6, 4, 2, 0};
static const uint8_t atari_pix_mask[4] = {0x3Fu, 0xCFu, 0xF3u, 0xFCu};
#ifndef __ATARI5200__
#define BYTE_MASK(v) ((uint8_t)(((((v) | ((v) >> 1)) & 0x55u) | ((((v) | ((v) >> 1)) & 0x55u) << 1))))
#define REV_PIX(b) ((uint8_t)((((b) & 3u) << 6) | (((b) & 12u) << 2) | (((b) & 48u) >> 2) | (((b) >> 6) & 3u)))
#endif

#ifdef __ATARI5200__
static uint8_t *atari_row_ptr(uint8_t py) {
    if (py < SPLIT_LINE) return (uint8_t *)MACO_SCREEN_ADDR + (uint16_t)py * 40u;
    return (uint8_t *)SCREEN_ADDR2 + (uint16_t)(py - SPLIT_LINE) * 40u;
}

static void put_tile(uint8_t col, uint8_t row, uint8_t tile, uint8_t transparent) {
    const uint8_t *src;
    uint8_t y, base_y;
    uint16_t col2;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= MACO_COL_ROWS) return;
    src = maco_bg_tiles + (uint16_t)tile * MACO_BG_TILE_BYTES;
    base_y = (uint8_t)(row << 3);
    col2 = (uint16_t)col << 1;
    y = 0;
    while (y < 8) {
        uint8_t *dst = atari_row_ptr((uint8_t)(base_y + y)) + col2;
        dst[0] = src[0];
        dst[1] = src[1];
        src += 2;
        ++y;
    }
    (void)transparent;
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    const uint8_t *tiles;
    uint16_t offset;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        row = 0;
        while (row < MACO_COL_ROWS) { put_tile(screen_col, row, 0, 0); ++row; }
        return;
    }
    row = 0;
    while (row < MACO_COL_ROWS) { put_tile(screen_col, row, compact_tile(loaded_level, wc, row), 0); ++row; }
    (void)tiles; (void)offset;
}

static void draw_view(int16_t first) {
    uint8_t col = 0;
    while (col < SCREEN_COLS) { write_column(first + col, col); ++col; }
    loaded_col = first;
}
#else
static uint8_t *row_base(uint8_t y) {
    return (uint8_t *)(MACO_SCREEN_ADDR + (uint16_t)y * ROW_STRIDE);
}

static uint8_t world_tile(uint8_t level, int16_t wc, uint8_t tr) {
    uint8_t wr = (uint8_t)((MACO_CAM_Y / 8) + tr);
    uint8_t meta = maps[level & 1][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[meta * 4 + ((wr & 1) << 1) + ((uint8_t)wc & 1)];
}

static uint8_t tile_id_at(uint8_t level, int16_t wc, uint8_t tr) {
    if (level == 0xFF || wc < 0 || wc >= 80 || tr >= MACO_COL_ROWS) return 0;
    return world_tile(level, wc, tr);
}

static void write_col_scanline(uint8_t y, uint8_t slot, uint8_t tile) {
    const uint8_t *src = maco_bg_tiles + (uint16_t)tile * MACO_BG_TILE_BYTES;
    uint8_t *dst = row_base(y) + (uint16_t)slot * 2u;
    uint8_t sub = (uint8_t)(y & 7u);
    dst[0] = src[(uint16_t)sub * 2u];
    dst[1] = src[(uint16_t)sub * 2u + 1u];
}

static void write_column_slot(uint8_t slot, uint8_t level, int16_t wc) {
    uint8_t tr, y = 8u;
    for (tr = 1; tr < MACO_COL_ROWS; ++tr) {
        const uint8_t *src = maco_bg_tiles + (uint16_t)tile_id_at(level, wc, tr) * MACO_BG_TILE_BYTES;
        uint8_t sub;
        for (sub = 0; sub < 8u; ++sub, ++y) {
            uint8_t *dst = (uint8_t *)(MACO_SCREEN_ADDR + (uint16_t)y * ROW_STRIDE) + (uint16_t)slot * 2u;
            dst[0] = src[0];
            dst[1] = src[1];
            src += 2;
        }
    }
}

static void draw_view(int16_t first, uint8_t level) {
    uint8_t slot, y;
    uint8_t *dl = (uint8_t *)MACO_DL_ADDR;
    dl[0] = dl[1] = dl[2] = 0x70;
    for (y = 0; y < 8u; ++y) {
        uint8_t *e = DL_LINE(y);
        uint16_t addr = (uint16_t)(HUD_PTR + (uint16_t)y * 40u);
        e[0] = 0x4E; e[1] = (uint8_t)addr; e[2] = (uint8_t)(addr >> 8);
    }
    for (y = 8u; y < MACO_VIEW_H; ++y) {
        uint8_t *e = DL_LINE(y);
        uint16_t addr = (uint16_t)row_base(y);
        e[0] = 0x5E; e[1] = (uint8_t)addr; e[2] = (uint8_t)(addr >> 8);
    }
    dl[3u + 192u * 3u] = 0x41;
    dl[3u + 192u * 3u + 1u] = (uint8_t)MACO_DL_ADDR;
    dl[3u + 192u * 3u + 2u] = (uint8_t)(MACO_DL_ADDR >> 8);
    for (slot = 0; slot < VIS_COLS; ++slot)
        write_column_slot(slot, level, (int16_t)(first + slot));
    loaded_col = first;
}

static void copy_rows_forward(uint8_t *dst, const uint8_t *src, uint8_t n) {
    while (n--) *dst++ = *src++;
}
static void copy_rows_backward(uint8_t *dst, const uint8_t *src, uint8_t n) {
    dst += n; src += n;
    while (n--) *--dst = *--src;
}

static void rotate_row_to(uint8_t y, uint8_t target_slot) {
    uint8_t *base = row_base(y);
    uint8_t *e = DL_LINE(y);
    uint16_t addr = (uint16_t)e[1] | ((uint16_t)e[2] << 8);
    uint8_t *ptr = (uint8_t *)addr;
    uint8_t *dst = base + (uint16_t)target_slot * 2u;
    if (ptr != dst) {
        if (dst < ptr) copy_rows_forward(dst, ptr, VIS_COLS * 2u);
        else copy_rows_backward(dst, ptr, VIS_COLS * 2u);
        addr = (uint16_t)dst;
        e[1] = (uint8_t)addr;
        e[2] = (uint8_t)(addr >> 8);
    }
}

static void scroll_coarse(uint8_t level, int16_t new_first, uint8_t dir) {
    uint8_t y;
    int16_t new_wc = dir > 0 ? (int16_t)(new_first + (VIS_COLS - 1)) : new_first;
    for (y = 8u; y < MACO_VIEW_H; ++y) {
        uint8_t *base = row_base(y);
        uint8_t *e = DL_LINE(y);
        uint16_t addr = (uint16_t)e[1] | ((uint16_t)e[2] << 8);
        uint8_t p = (uint8_t)((addr - (uint16_t)base) >> 1);
        uint8_t newp, tile;
        if (dir > 0) {
            if (p >= ROW_MAX_P) {
                rotate_row_to(y, 0);
                e = DL_LINE(y);
                addr = (uint16_t)e[1] | ((uint16_t)e[2] << 8);
                p = (uint8_t)((addr - (uint16_t)base) >> 1);
            }
            newp = (uint8_t)(p + 1u);
            tile = tile_id_at(level, new_wc, y >> 3);
            write_col_scanline(y, (uint8_t)(newp + VIS_COLS - 1u), tile);
        } else {
            if (p == 0) {
                rotate_row_to(y, ROW_MAX_P);
                e = DL_LINE(y);
                addr = (uint16_t)e[1] | ((uint16_t)e[2] << 8);
                p = (uint8_t)((addr - (uint16_t)base) >> 1);
            }
            newp = (uint8_t)(p - 1u);
            tile = tile_id_at(level, new_wc, y >> 3);
            write_col_scanline(y, newp, tile);
        }
        addr = (uint16_t)(base + (uint16_t)newp * 2u);
        e[1] = (uint8_t)addr;
        e[2] = (uint8_t)(addr >> 8);
    }
}

static void rotate_some_rows(uint8_t dir) {
    uint8_t i;
    uint8_t target = dir > 0 ? 0u : ROW_MAX_P;
    for (i = 0; i < 8u; ++i) {
        rotate_row_to(rot_cursor, target);
        rot_cursor++;
        if (rot_cursor >= MACO_VIEW_H) rot_cursor = 8u;
    }
}
#endif

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 10) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 10) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

#ifdef __ATARI5200__
static void restore_tile(uint8_t col, uint8_t row) {
    if (col >= SCREEN_COLS || row >= MACO_COL_ROWS) return;
    if (loaded_level != 0xFF) {
        int16_t wc = loaded_col + col;
        if (wc >= 0 && wc < 80) {
            put_tile(col, row, compact_tile(loaded_level, wc, row), 0);
            return;
        }
    }
    put_tile(col, row, 0, 0);
}

static void erase_sprite_box(int16_t x, int16_t y) {
    int16_t x0 = x - 8, y0 = y - 8;
    int16_t x1 = x + 7, y1 = y + 7;
    if (x1 < 0 || y1 < 0 || x0 >= 160 || y0 >= MACO_VIEW_H) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= 160) x1 = 159;
    if (y1 >= MACO_VIEW_H) y1 = MACO_VIEW_H - 1;
    if (loaded_level == 0xFF) {
        uint8_t b0 = (uint8_t)(x0 >> 2);
        uint8_t len = (uint8_t)(((uint8_t)(x1 >> 2) - b0) + 1u);
        uint8_t py;
        for (py = (uint8_t)y0; py <= (uint8_t)y1; ++py)
            memset(atari_row_ptr(py) + b0, 0, len);
    } else {
        uint8_t c, r;
        uint8_t c0 = (uint8_t)(x0 >> 3), c1 = (uint8_t)(x1 >> 3);
        uint8_t r0 = (uint8_t)(y0 >> 3), r1 = (uint8_t)(y1 >> 3);
        for (r = r0; r <= r1; ++r)
            for (c = c0; c <= c1; ++c)
                restore_tile(c, r);
    }
}

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= MACO_COL_ROWS) { shown[i] = *t; continue; }
        if (!text_force && i < shown_count &&
            t->text == shown[i].text && t->value == shown[i].value &&
            t->x == shown[i].x && t->y == shown[i].y && t->is_int == shown[i].is_int) {
            continue;
        }
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 6;
            digits[6] = 0;
            do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
            if (t->value < 0) digits[--n] = '-';
            s = &digits[n];
            pad = 4;
        }
        while (s && *s && col < SCREEN_COLS) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST), 0);
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) restore_tile(col++, row);
        shown[i] = texts[i];
    }
    shown_count = text_count;
}
#else
static void put_text_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src = maco_bg_tiles + (uint16_t)tile * MACO_BG_TILE_BYTES;
    uint8_t yy;
    if (row == 0) {
        uint8_t *dst = HUD_PTR + (uint16_t)col * 2u;
        for (yy = 0; yy < 8u; ++yy) {
            dst[0] = src[(uint16_t)yy * 2u];
            dst[1] = src[(uint16_t)yy * 2u + 1u];
            dst += 40u;
        }
    } else {
        uint8_t y0 = (uint8_t)(row * 8u);
        uint8_t *dst = row_base(y0) + (uint16_t)col * 2u;
        for (yy = 0; yy < 8u; ++yy) {
            if (y0 + yy < MACO_VIEW_H) {
                dst[0] = src[(uint16_t)yy * 2u];
                dst[1] = src[(uint16_t)yy * 2u + 1u];
            }
            dst += ROW_STRIDE;
        }
    }
}

static void draw_hud(uint8_t level, int16_t first, uint8_t tiled) {
    uint8_t col, yy, *hud = HUD_PTR;
    memset(hud, 0, 8u * 40u);
    if (tiled) {
        for (col = 0; col < SCREEN_COLS; ++col) {
            int16_t wc = (int16_t)(first + col);
            uint8_t tile = tile_id_at(level, wc, 0);
            const uint8_t *src = maco_bg_tiles + (uint16_t)tile * MACO_BG_TILE_BYTES;
            uint8_t *dst = hud + (uint16_t)col * 2u;
            for (yy = 0; yy < 8u; ++yy) {
                dst[0] = src[(uint16_t)yy * 2u];
                dst[1] = src[(uint16_t)yy * 2u + 1u];
                dst += 40u;
            }
        }
    }
}

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= (MACO_VIEW_H / 8)) continue;
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 0, k, started = 0;
            static const uint16_t p10[4] = {10000, 1000, 100, 10};
            if (t->value < 0) digits[n++] = '-';
            for (k = 0; k < 4; ++k) {
                uint16_t unit = p10[k];
                uint8_t d = 0;
                while (v >= unit) { v -= unit; d++; }
                if (d || started) { digits[n++] = (char)('0' + d); started = 1; }
            }
            digits[n++] = (char)('0' + (uint8_t)v);
            digits[n] = 0;
            s = digits;
            pad = 4;
        }
        while (s && *s && col < SCREEN_COLS) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_text_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) {
            put_text_tile(col, row, 0);
            col++;
        }
        shown[i] = *t;
    }
    shown_count = text_count;
}

static void restore_sprites(void) {
    uint8_t i;
    for (i = 0; i < spr_save_count; ++i) {
        uint8_t n = (uint8_t)(spr_save_count - 1u - i);
        uint8_t *src = SPR_SAVE_PTR + (uint16_t)n * 80u;
        int16_t py = spr_save_sy[n];
        uint8_t bx = spr_save_bx[n];
        uint8_t r;
        for (r = 0; r < 16u; ++r, ++py, src += 5u) {
            if (py >= 8 && py < MACO_VIEW_H) {
                uint8_t *dst = (uint8_t *)(MACO_SCREEN_ADDR + ((uint16_t)(uint8_t)py << 6)) + bx;
                dst[0] = src[0]; dst[1] = src[1]; dst[2] = src[2]; dst[3] = src[3]; dst[4] = src[4];
            }
        }
    }
    spr_save_count = 0;
}

static void save_sprite_bg(uint8_t idx, int16_t x, int16_t y) {
    int16_t sx = x - 8, sy = y - 8;
    int16_t mem0 = sx + (int16_t)frame_phase;
    int16_t mem1 = mem0 + 15;
    int16_t fp0 = frame_phase;
    int16_t fp1 = (int16_t)frame_phase + 159;
    int16_t bx0;
    uint8_t *slot = SPR_SAVE_PTR + (uint16_t)idx * 80u;
    int16_t py = sy;
    uint8_t r;
    if (mem0 < fp0) mem0 = fp0;
    if (mem1 > fp1) mem1 = fp1;
    bx0 = (mem0 <= mem1) ? (mem0 >> 2) : 0;
    if (bx0 < 0) bx0 = 0;
    if (bx0 > 41) bx0 = 41;
    spr_save_bx[idx] = (uint8_t)bx0;
    spr_save_sy[idx] = sy;
    for (r = 0; r < 16u; ++r, ++py, slot += 5u) {
        if (py >= 8 && py < MACO_VIEW_H) {
            const uint8_t *src = (const uint8_t *)(MACO_SCREEN_ADDR + ((uint16_t)(uint8_t)py << 6)) + (uint8_t)bx0;
            slot[0] = src[0]; slot[1] = src[1]; slot[2] = src[2]; slot[3] = src[3]; slot[4] = src[4];
        }
    }
}
#endif

static void apply_palette(void) {
    uint16_t base = (uint16_t)fade_level * MACO_BG_FADE_STRIDE;
    uint8_t c0 = (uint8_t)maco_bg_fade[base];
    uint8_t c1 = (uint8_t)maco_bg_fade[base + 1];
    uint8_t c2 = (uint8_t)maco_bg_fade[base + 2];
    uint8_t c3 = (uint8_t)maco_bg_fade[base + 3];
    OS.color4 = c0;
    OS.color0 = c1;
    OS.color1 = c2;
    OS.color2 = c3;
    OS.color3 = c3;
    ANTIC_COLBK = c0;
    ANTIC_COLPF0 = c1;
    ANTIC_COLPF1 = c2;
    ANTIC_COLPF2 = c3;
    ANTIC_COLPF3 = c3;
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_palette();
    text_force = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void pokey_tone(uint8_t ch, uint16_t period) {
    if (ch == 0) {
        POKEY_AUDF1 = (uint8_t)(period > 255 ? 255 : period);
        POKEY_AUDC1 = period ? 0xA8 : 0x00;
    } else {
        POKEY_AUDF2 = (uint8_t)(period > 255 ? 255 : period);
        POKEY_AUDC2 = period ? 0xA8 : 0x00;
    }
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; pokey_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; pokey_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; pokey_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; pokey_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; pokey_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; pokey_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; pokey_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

#ifdef __ATARI5200__
static void build_display_list(void) {
    uint8_t *dl = (uint8_t *)MACO_DL_ADDR;
    uint16_t i;
    uint8_t blank_blocks = (uint8_t)((240u - MACO_VIEW_H) / 16u);
    if (blank_blocks < 3u) blank_blocks = 3u;
    for (i = 0; i < blank_blocks; ++i) *dl++ = 0x70;
    *dl++ = (uint8_t)(ANTIC_E | 0x40);
    *dl++ = (uint8_t)(MACO_SCREEN_ADDR & 0xFF);
    *dl++ = (uint8_t)(MACO_SCREEN_ADDR >> 8);
    for (i = 1; i < SPLIT_LINE; ++i) *dl++ = ANTIC_E;
    *dl++ = (uint8_t)(ANTIC_E | 0x40);
    *dl++ = (uint8_t)(SCREEN_ADDR2 & 0xFF);
    *dl++ = (uint8_t)(SCREEN_ADDR2 >> 8);
    for (i = SPLIT_LINE + 1u; i < MACO_VIEW_H; ++i) *dl++ = ANTIC_E;
    *dl++ = 0x41;
    *dl++ = (uint8_t)(MACO_DL_ADDR & 0xFF);
    *dl++ = (uint8_t)(MACO_DL_ADDR >> 8);
}
#else
static void build_display_list(void) {
    uint8_t *dl = (uint8_t *)MACO_DL_ADDR;
    uint8_t y;
    dl[0] = dl[1] = dl[2] = 0x70;
    for (y = 0; y < 8u; ++y) {
        uint8_t *e = DL_LINE(y);
        uint16_t addr = (uint16_t)(HUD_PTR + (uint16_t)y * 40u);
        e[0] = 0x4E; e[1] = (uint8_t)addr; e[2] = (uint8_t)(addr >> 8);
    }
    for (y = 8u; y < MACO_VIEW_H; ++y) {
        uint8_t *e = DL_LINE(y);
        uint16_t addr = (uint16_t)row_base(y);
        e[0] = 0x5E; e[1] = (uint8_t)addr; e[2] = (uint8_t)(addr >> 8);
    }
    dl[3u + 192u * 3u] = 0x41;
    dl[3u + 192u * 3u + 1u] = (uint8_t)MACO_DL_ADDR;
    dl[3u + 192u * 3u + 2u] = (uint8_t)(MACO_DL_ADDR >> 8);
}
#endif

void plat_init(void) {
#ifdef __ATARI5200__
    PORTB |= 0x02;
#else
    PORTB |= 0x02;
#endif
    maco_unpack_rom();
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    sprite_count = 0;
    text_force = 1;
    music_on = sfx_on = 0;
    OS.sdmctl = 0;
    ANTIC_DMACTL = 0;
    build_display_list();
#ifndef __ATARI5200__
    memset((void *)MACO_SCREEN_ADDR, 0, (uint16_t)MACO_VIEW_H * ROW_STRIDE);
    memset(HUD_PTR, 0, 8u * 40u);
    frame_phase = 0;
    last_scroll_x = 0;
    rot_cursor = 8;
    spr_save_count = 0;
#else
    memset((void *)MACO_SCREEN_ADDR, 0, (uint16_t)SPLIT_LINE * 40u);
    memset((void *)SCREEN_ADDR2, 0, (uint16_t)(MACO_VIEW_H - SPLIT_LINE) * 40u);
    prev_sprite_count = 0;
#endif
    OS.sdlst = (void *)MACO_DL_ADDR;
    ANTIC_DLISTL = (uint8_t)(MACO_DL_ADDR & 0xFF);
    ANTIC_DLISTH = (uint8_t)(MACO_DL_ADDR >> 8);
    ANTIC_HSCROL = 0;
    ANTIC_VSCROL = 0;
    ANTIC_COLPM0 = 0;
    apply_palette();
    POKEY_AUDCTL = 0;
    POKEY_AUDC1 = POKEY_AUDC2 = 0;
    OS.sdmctl = 0x22;
    ANTIC_DMACTL = 0x22;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level & 1][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) { text_count = 0; sprite_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_count >= 8) return;
    sprites[sprite_count].graph = graph;
    sprites[sprite_count].x = x;
    sprites[sprite_count].y = y;
    sprites[sprite_count].flip = flip;
    sprite_count++;
}

#ifdef __ATARI5200__
static void render_sprite_5200(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, base, q, row, aligned;
    int16_t sx, sy, px, py;
    const uint8_t *tile;
    uint8_t *row_ptr;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    base = maco_sprite_base[slot];
    sx = x - 8;
    sy = y - 8;
    if (sx <= -16 || sx >= 160 || sy <= -16 || sy >= MACO_VIEW_H) return;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = (q & 2) ? 8 : 0;
        uint8_t qy = (q & 1) ? 8 : 0;
        if (flip) qx = (uint8_t)(8 - qx);
        px = sx + qx;
        if (px <= -8 || px >= 160) continue;
        tile = maco_sprite_tiles + (uint16_t)(base + q) * 16u;
        aligned = (uint8_t)(!flip && !(px & 3) && px >= 0 && px + 8 <= 160);
        for (row = 0; row < 8; ++row, tile += 2) {
            uint8_t a = tile[0], b = tile[1];
            py = sy + qy + row;
            if ((!a && !b) || py < 0 || py >= MACO_VIEW_H) continue;
            row_ptr = atari_row_ptr((uint8_t)py);
            if (aligned) {
                uint8_t *dst = row_ptr + ((uint8_t)px >> 2);
                if (a) {
                    uint8_t m = 0;
                    if (a & 0xC0u) m |= 0xC0u;
                    if (a & 0x30u) m |= 0x30u;
                    if (a & 0x0Cu) m |= 0x0Cu;
                    if (a & 0x03u) m |= 0x03u;
                    dst[0] = (uint8_t)((dst[0] & (uint8_t)~m) | a);
                }
                if (b) {
                    uint8_t m = 0;
                    if (b & 0xC0u) m |= 0xC0u;
                    if (b & 0x30u) m |= 0x30u;
                    if (b & 0x0Cu) m |= 0x0Cu;
                    if (b & 0x03u) m |= 0x03u;
                    dst[1] = (uint8_t)((dst[1] & (uint8_t)~m) | b);
                }
            } else {
                uint8_t bit;
                for (bit = 0; bit < 8; ++bit) {
                    uint8_t sb = flip ? (uint8_t)(7 - bit) : bit;
                    uint8_t tbyte = (sb & 4) ? b : a;
                    uint8_t value, sub;
                    int16_t dx;
                    if (!tbyte) {
                        if (!flip) bit |= 3;
                        continue;
                    }
                    value = (uint8_t)((tbyte >> atari_pix_shift[sb & 3]) & 3u);
                    if (!value) continue;
                    dx = px + bit;
                    if (dx < 0 || dx >= 160) continue;
                    sub = (uint8_t)(dx & 3);
                    row_ptr[(uint8_t)dx >> 2] = (uint8_t)((row_ptr[(uint8_t)dx >> 2] & atari_pix_mask[sub]) | (value << atari_pix_shift[sub]));
                }
            }
        }
    }

}
#define render_sprite render_sprite_5200
#else
static void render_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    sx = x - 8;
    sy = y - 8;
    *(volatile uint8_t *)0xB900u = maco_sprite_base[slot];
    *(volatile uint8_t *)0xB901u = (uint8_t)sx;
    *(volatile uint8_t *)0xB902u = (uint8_t)(sx >> 8);
    *(volatile uint8_t *)0xB903u = (uint8_t)sy;
    *(volatile uint8_t *)0xB904u = (uint8_t)(sy >> 8);
    *(volatile uint8_t *)0xB905u = flip;
    *(volatile uint8_t *)0xB906u = frame_phase;
    {
        uint16_t tp = (uint16_t)maco_sprite_tiles;
        *(volatile uint8_t *)0xB908u = (uint8_t)tp;
        *(volatile uint8_t *)0xB909u = (uint8_t)(tp >> 8);
    }
    atari_draw_sprite_fast();
}
#endif


void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
#ifdef __ATARI5200__
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, redrew = 0;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    waitvsync();
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; }
        draw_view(tiled ? first : 0);
        text_changed = 1;
        text_force = 1;
        redrew = 1;
    }
    if (!redrew) {
        for (i = 0; i < prev_sprite_count; ++i)
            erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y);
    }
    for (i = 0; i < sprite_count; ++i) {
        render_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
        prev_sprites[i] = sprites[i];
    }
    prev_sprite_count = sprite_count;
    if (text_changed) {
        draw_texts();
        text_force = 0;
    }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palette();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    {
        uint8_t v = joy_read(JOY_1);
        uint8_t next = 0;
        if (JOY_LEFT(v)) next |= 1;
        if (JOY_RIGHT(v)) next |= 2;
        if (JOY_UP(v)) next |= 4;
        if (JOY_DOWN(v)) next |= 8;
        if (JOY_BTN_1(v)) next |= 16 | 32 | 64;
        maco_pressed = next & (uint8_t)~maco_keys; maco_keys = next;
    }
#else
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    int16_t first;
    uint8_t i, text_changed, hud_dirty = 0;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    frame_phase = (uint8_t)(scroll_x & 7);
    text_changed = (uint8_t)(text_force || text_count != shown_count);
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    waitvsync();
    restore_sprites();
    if (level != loaded_level || (first != loaded_col && (first < loaded_col - 1 || first > loaded_col + 1))) {
        if (level != loaded_level) loaded_level = level;
        draw_view(tiled || level != 0xFF ? first : 0, level);
        rot_cursor = 8;
        hud_dirty = 1;
        text_changed = 1;
    } else if (first != loaded_col) {
        scroll_coarse(level, first, (uint8_t)(first > loaded_col ? 1 : 0));
        loaded_col = first;
    }
    ANTIC_HSCROL = frame_phase;
    if (scroll_x != last_scroll_x) {
        uint8_t dir = (uint8_t)(scroll_x > last_scroll_x ? 1 : 0);
        if (scroll_x != 0) rotate_some_rows(dir);
        last_scroll_x = scroll_x;
    }
    if (hud_dirty) draw_hud(level, first, (uint8_t)(tiled && level != 0xFF));
    if (text_changed) { draw_texts(); text_force = 0; }
    for (i = 0; i < sprite_count; ++i) {
        save_sprite_bg(i, sprites[i].x, sprites[i].y);
        render_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
    }
    spr_save_count = sprite_count;
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palette();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    {
        uint8_t pad = (uint8_t)~(*(volatile uint8_t *)0xD300);
        uint8_t next = 0;
        if (pad & 0x04) next |= 1;
        if (pad & 0x08) next |= 2;
        if (pad & 0x01) next |= 4;
        if (pad & 0x02) next |= 8;
        if (pad & 0x10) next |= 16 | 32 | 64;
        maco_pressed = next & (uint8_t)~maco_keys; maco_keys = next;
    }
#endif
}

void plat_clear_scene(void) {
    loaded_level = 254;
#ifdef __ATARI5200__
    prev_sprite_count = 0;
#else
    spr_save_count = 0;
#endif
}

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

#ifdef __CC65__
#pragma static-locals(pop)
#endif

void main(void) { maco_run(); }
