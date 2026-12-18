/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Bally Astrocade backend (Z80, 160x102 2bpp / 4 colours).
 *
 * The full 4080-byte screen RAM at 0x4000 is used for the 160x102 display.
 * Code and variables execute from a Blue Ram 32K expansion at 0x6000-0xDFFF;
 * image pixels live in banked 256K cartridge banks and are read through the
 * 0x3000-0x3FBF window (bank selected by reading 0x3FC0+bank). GPL-2.0. */
#include <stdint.h>
#include "maco_config.h"
#include "maco_rt.h"
#include "console_backend.h"
#include "console_assets.h"
#include "raster.h"
#include "game_console_assets.h"
#include "game_console_font.h"

#define ASTRO_W 160u
#define ASTRO_H 102u
#define ASTRO_STRIDE 40u
#define MAX_RECTS 40u
#define VRAM ((volatile uint8_t *)0x4000u)
#define BWIN ((const uint8_t *)0x3000u)
#define MAP_ROWS_PER_BANK 25u
#define MAP_ROW_BYTES 160u

__sfr __at 0x00 ASTRO_COL0;
__sfr __at 0x01 ASTRO_COL1;
__sfr __at 0x02 ASTRO_COL2;
__sfr __at 0x03 ASTRO_COL3;
__sfr __at 0x08 ASTRO_VIDMODE;
__sfr __at 0x09 ASTRO_COLBOUND;
__sfr __at 0x0A ASTRO_VBLANK;
__sfr __at 0x10 ASTRO_SND0;
__sfr __at 0x11 ASTRO_SND1;
__sfr __at 0x12 ASTRO_SND2;
__sfr __at 0x13 ASTRO_SND3;
__sfr __at 0x14 ASTRO_SND4;
__sfr __at 0x15 ASTRO_SND5;
__sfr __at 0x16 ASTRO_SND6;
__sfr __at 0x17 ASTRO_SND7;

typedef struct {
    uint8_t x0, x1, y0, y1;
} Rect;

static const uint8_t astro_spread[16] = {
    0x00, 0x01, 0x04, 0x05, 0x10, 0x11, 0x14, 0x15,
    0x40, 0x41, 0x44, 0x45, 0x50, 0x51, 0x54, 0x55
};

static Rect cur_rects[MAX_RECTS], prev_rects[MAX_RECTS];
static uint8_t cur_count, prev_count;
static uint8_t bank_cur;
static const ConsoleImage *bg_image;
static int16_t bg_scroll;
static uint8_t bg_valid;
static uint8_t map_drawn_now;
static uint16_t frame_clock;

/* Tables shared with the hand-written Z80 hot paths below. */
uint8_t astro_nz_mask[256], astro_rev2_lut[256];
uint8_t astro_glyph_lut[256][4]; /* [v0, ~mask0, v1, ~mask1] */
uint8_t astro_sprite_lut[256][16]; /* [d*4 + 0..3] = [vlo,vhi,mlo,mhi] */

/* Map row copy state. */
uint8_t astro_mr_bank, astro_mr_wrap, astro_mr_rows, astro_mr_len;
uint16_t astro_mr_src, astro_mr_dst;

/* 16x16 sprite blit state. */
uint8_t astro_sp_bank, astro_sp_flip, astro_sp_dy;
uint16_t astro_sp_lbase, astro_sp_drow;

/* Text blit state. */
const char *astro_tx_ptr;
uint8_t astro_tx_cols, astro_tx_rows;
uint16_t astro_tx_dbase;

static void bank_select(uint8_t bank)
{
    const volatile uint8_t *probe;
    if (bank == bank_cur) return;
    probe = (const volatile uint8_t *)(uint16_t)(0x3FC0u + (uint16_t)bank);
    (void)*probe;
    bank_cur = bank;
}

static void clear_screen(void) __naked
{
    __asm
        ld hl, #0x4000
        ld de, #0x4001
        ld bc, #4079
        xor a
        ld (hl), a
        ldir
        ret
    __endasm;
}

static void add_rect(int16_t x, int16_t y, uint16_t w, uint16_t h)
{
    int16_t x0 = x, y0 = y;
    int16_t x1 = (int16_t)(x + (int16_t)w);
    int16_t y1 = (int16_t)(y + (int16_t)h);
    Rect *r;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > (int16_t)ASTRO_W) x1 = (int16_t)ASTRO_W;
    if (y1 > (int16_t)ASTRO_H) y1 = (int16_t)ASTRO_H;
    if (x0 >= x1 || y0 >= y1) return;
    if (cur_count >= MAX_RECTS) return;
    r = &cur_rects[cur_count++];
    r->x0 = (uint8_t)x0;
    r->x1 = (uint8_t)x1;
    r->y0 = (uint8_t)y0;
    r->y1 = (uint8_t)y1;
}

static void astro_map_rect_asm(void) __naked
{
    __asm
        push bc
        push de
        push hl
    amr_loop:
        ld a, (_astro_mr_rows)
        or a
        jp z, amr_done
        ld a, (_astro_mr_bank)
        add a, #0xC0
        ld l, a
        ld h, #0x3F
        ld a, (hl)
        ld hl, (_astro_mr_src)
        ld de, (_astro_mr_dst)
        ld a, (_astro_mr_len)
        ld c, a
        ld b, #0
        ldir
        ld hl, (_astro_mr_src)
        ld de, #160
        add hl, de
        ld (_astro_mr_src), hl
        ld hl, (_astro_mr_dst)
        ld de, #40
        add hl, de
        ld (_astro_mr_dst), hl
        ld a, (_astro_mr_rows)
        dec a
        ld (_astro_mr_rows), a
        jp z, amr_done
        ld a, (_astro_mr_wrap)
        dec a
        ld (_astro_mr_wrap), a
        jr nz, amr_loop
        ld a, (_astro_mr_bank)
        inc a
        ld (_astro_mr_bank), a
        ld a, #25
        ld (_astro_mr_wrap), a
        ld hl, (_astro_mr_src)
        ld de, #4000
        or a
        sbc hl, de
        ld (_astro_mr_src), hl
        jp amr_loop
    amr_done:
        pop hl
        pop de
        pop bc
        ret
    __endasm;
}

static void astro_text_asm(void) __naked
{
    __asm
        push bc
        push de
        push hl
        push ix
        push iy
    atx_char_loop:
        ld a, (_astro_tx_cols)
        or a
        jp z, atx_done
        dec a
        ld (_astro_tx_cols), a
        ld hl, (_astro_tx_ptr)
        ld a, (hl)
        or a
        jp z, atx_done
        inc hl
        ld (_astro_tx_ptr), hl
        and a, #0x7F
        ld l, a
        ld h, #0
        add hl, hl
        add hl, hl
        add hl, hl
        ld de, _console_font
        add hl, de
        push hl
        pop iy
        ld ix, (_astro_tx_dbase)
        ld a, (_astro_tx_rows)
        ld b, a
    atx_row_loop:
        ld a, (iy)
        inc iy
        or a
        jr z, atx_row_skip
        ld l, a
        ld h, #0
        add hl, hl
        add hl, hl
        ld de, _astro_glyph_lut
        add hl, de
        ld a, (hl)
        ld c, a
        inc hl
        ld a, (hl)
        and (ix+0)
        or c
        ld (ix+0), a
        inc hl
        ld a, (hl)
        ld c, a
        inc hl
        ld a, (hl)
        and (ix+1)
        or c
        ld (ix+1), a
    atx_row_skip:
        ld de, #40
        add ix, de
        djnz atx_row_loop
        ld hl, (_astro_tx_dbase)
        inc hl
        inc hl
        ld (_astro_tx_dbase), hl
        jp atx_char_loop
    atx_done:
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ret
    __endasm;
}

static void astro_sprite16_asm(void) __naked
{
    __asm
        push bc
        push de
        push hl
        push ix
        push iy
        ld a, (_astro_sp_bank)
        add a, #0xC0
        ld l, a
        ld h, #0x3F
        ld a, (hl)
        xor a
        ld (_astro_sp_dy), a
    asp_row_loop:
        ld a, (_astro_sp_dy)
        ld b, a
        ld a, (_astro_sp_flip)
        and a, #2
        jr z, asp_no_vflip
        ld a, #15
        sub b
        jr asp_got_row
    asp_no_vflip:
        ld a, b
    asp_got_row:
        add a, a
        add a, a
        ld l, a
        ld h, #0
        ld de, #0x3000
        add hl, de
        ld a, (_astro_sp_flip)
        and a, #1
        jr z, asp_no_hflip
        inc hl
        inc hl
        inc hl
    asp_no_hflip:
        push hl
        pop iy
        ld ix, (_astro_sp_drow)
        ld b, #4
        ld a, (_astro_sp_flip)
        and a, #1
        jr nz, asp_chunk_flip
    asp_chunk_loop:
        ld a, (iy)
        inc iy
        ld c, a
    asp_apply:
        ld l, c
        ld h, #0
        add hl, hl
        add hl, hl
        add hl, hl
        add hl, hl
        ld de, (_astro_sp_lbase)
        add hl, de
        ld e, (hl)
        inc hl
        ld d, (hl)
        inc hl
        ld c, (hl)
        inc hl
        ld a, (hl)
        and (ix+0)
        or d
        ld (ix+0), a
        ld a, c
        and (ix+1)
        or e
        ld (ix+1), a
        inc ix
        djnz asp_chunk_loop
        jr asp_row_done
    asp_chunk_flip:
        ld a, (iy)
        dec iy
        ld l, a
        ld h, #0
        ld de, _astro_rev2_lut
        add hl, de
        ld c, (hl)
        ld l, c
        ld h, #0
        add hl, hl
        add hl, hl
        add hl, hl
        add hl, hl
        ld de, (_astro_sp_lbase)
        add hl, de
        ld e, (hl)
        inc hl
        ld d, (hl)
        inc hl
        ld c, (hl)
        inc hl
        ld a, (hl)
        and (ix+0)
        or d
        ld (ix+0), a
        ld a, c
        and (ix+1)
        or e
        ld (ix+1), a
        inc ix
        djnz asp_chunk_flip
    asp_row_done:
        ld hl, (_astro_sp_drow)
        ld de, #40
        add hl, de
        ld (_astro_sp_drow), hl
        ld a, (_astro_sp_dy)
        inc a
        ld (_astro_sp_dy), a
        cp #16
        jp nz, asp_row_loop
        pop iy
        pop ix
        pop hl
        pop de
        pop bc
        ret
    __endasm;
}

static void draw_map_rect(const ConsoleImage *image, int16_t scroll,
                          uint8_t xb0, uint8_t xb1, uint8_t y0, uint8_t y1)
{
    uint16_t meta = image->native_palette;
    uint8_t base = (uint8_t)(meta & 0x3Fu);
    uint8_t variant_banks = (uint8_t)((meta >> 11) & 0x0Fu);
    uint8_t r = (uint8_t)(scroll & 3);
    uint8_t q = (uint8_t)(scroll >> 2);
    uint8_t tmp = y0, bankoff = 0;
    if (xb0 >= xb1 || y0 >= y1) return;
    while (tmp >= MAP_ROWS_PER_BANK) {
        tmp = (uint8_t)(tmp - MAP_ROWS_PER_BANK);
        bankoff++;
    }
    astro_mr_bank = (uint8_t)(base + (uint8_t)(r * variant_banks) + bankoff);
    astro_mr_wrap = (uint8_t)(MAP_ROWS_PER_BANK - tmp);
    astro_mr_rows = (uint8_t)(y1 - y0);
    astro_mr_len = (uint8_t)(xb1 - xb0);
    astro_mr_src = (uint16_t)(0x3000u + (uint16_t)tmp * MAP_ROW_BYTES +
                              (uint16_t)q + xb0);
    astro_mr_dst = (uint16_t)(0x4000u + (uint16_t)y0 * ASTRO_STRIDE + xb0);
    astro_map_rect_asm();
}

static void restore_rect_bytes(uint8_t xb0, uint8_t xb1, uint8_t y0, uint8_t y1)
{
    uint8_t y;
    if (xb0 >= xb1 || y0 >= y1) return;
    if (bg_valid && bg_image) {
        if (xb1 > ASTRO_STRIDE) xb1 = ASTRO_STRIDE;
        draw_map_rect(bg_image, bg_scroll, xb0, xb1, y0, y1);
        return;
    }
    for (y = y0; y < y1; y++) {
        uint16_t idx = (uint16_t)y * ASTRO_STRIDE + xb0;
        uint8_t n = (uint8_t)(xb1 - xb0);
        while (n--) VRAM[idx++] = 0;
    }
}

static void astro_init_tables(void)
{
    uint16_t i;
    for (i = 0; i < 256u; i++) {
        uint8_t g = (uint8_t)i;
        uint8_t m = 0;
        uint8_t v0, v1;
        if (g & 0xC0u) m |= 0xC0u;
        if (g & 0x30u) m |= 0x30u;
        if (g & 0x0Cu) m |= 0x0Cu;
        if (g & 0x03u) m |= 0x03u;
        astro_nz_mask[g] = m;
        astro_rev2_lut[g] = (uint8_t)(((g & 0x03u) << 6) |
                                      ((g & 0x0Cu) << 2) |
                                      ((g & 0x30u) >> 2) |
                                      ((g & 0xC0u) >> 6));
        v0 = astro_spread[g >> 4];
        v1 = astro_spread[g & 15u];
        astro_glyph_lut[g][0] = v0;
        astro_glyph_lut[g][1] = (uint8_t)~((uint8_t)(v0 | (uint8_t)(v0 << 1)));
        astro_glyph_lut[g][2] = v1;
        astro_glyph_lut[g][3] = (uint8_t)~((uint8_t)(v1 | (uint8_t)(v1 << 1)));
        {
            uint8_t d0m = (uint8_t)~m;
            uint8_t d1lo = (uint8_t)(m << 6), d1hi = (uint8_t)(m >> 2);
            uint8_t d2lo = (uint8_t)(m << 4), d2hi = (uint8_t)(m >> 4);
            uint8_t d3lo = (uint8_t)(m << 2), d3hi = (uint8_t)(m >> 6);
            astro_sprite_lut[g][0] = 0;
            astro_sprite_lut[g][1] = g;
            astro_sprite_lut[g][2] = 0xFFu;
            astro_sprite_lut[g][3] = d0m;
            astro_sprite_lut[g][4] = (uint8_t)(g << 6);
            astro_sprite_lut[g][5] = (uint8_t)(g >> 2);
            astro_sprite_lut[g][6] = (uint8_t)~d1lo;
            astro_sprite_lut[g][7] = (uint8_t)~d1hi;
            astro_sprite_lut[g][8] = (uint8_t)(g << 4);
            astro_sprite_lut[g][9] = (uint8_t)(g >> 4);
            astro_sprite_lut[g][10] = (uint8_t)~d2lo;
            astro_sprite_lut[g][11] = (uint8_t)~d2hi;
            astro_sprite_lut[g][12] = (uint8_t)(g << 2);
            astro_sprite_lut[g][13] = (uint8_t)(g >> 6);
            astro_sprite_lut[g][14] = (uint8_t)~d3lo;
            astro_sprite_lut[g][15] = (uint8_t)~d3hi;
        }
    }
}

void console_video_init(void)
{
    __asm
        di
    __endasm;
    ASTRO_VIDMODE = 0;
    ASTRO_COLBOUND = 0;
    ASTRO_VBLANK = 204;
    ASTRO_COL0 = 0x00;
    ASTRO_COL1 = 0x07;
    ASTRO_COL2 = 0xF5;
    ASTRO_COL3 = 0x54;
    clear_screen();
    astro_init_tables();
    bg_valid = 0;
    bg_image = NULL;
    bg_scroll = 0;
    map_drawn_now = 0;
    bank_cur = 0xFFu;
    cur_count = prev_count = 0;
    frame_clock = 0;
}

void console_video_shutdown(void)
{
    clear_screen();
}

void console_video_begin(void)
{
    uint8_t i;
    for (i = 0; i < prev_count; i++) {
        Rect *r = &prev_rects[i];
        uint8_t xb0 = (uint8_t)(r->x0 >> 2);
        uint8_t xb1 = (uint8_t)((uint16_t)(r->x1 + 3u) >> 2);
        if (xb1 > ASTRO_STRIDE) xb1 = ASTRO_STRIDE;
        restore_rect_bytes(xb0, xb1, r->y0, r->y1);
    }
    cur_count = 0;
    map_drawn_now = 0;
}

void console_video_map(const ConsoleImage *image, int16_t scroll)
{
    if (!image) return;
    if (scroll < 0) scroll = 0;
    if (scroll > (int16_t)(640u - ASTRO_W)) scroll = (int16_t)(640u - ASTRO_W);
    map_drawn_now = 1;
    if (bg_valid && bg_image == image && bg_scroll == scroll) return;
    bg_image = image;
    bg_scroll = scroll;
    bg_valid = 1;
    draw_map_rect(image, scroll, 0, ASTRO_STRIDE, 0, (uint8_t)ASTRO_H);
    prev_count = 0;
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip)
{
    uint16_t meta;
    uint8_t base, log2, opaque, row_bytes;
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width ||
        (uint32_t)sy + height > image->height) return;
    add_rect(x, y, width, height);
    meta = image->native_palette;
    base = (uint8_t)(meta & 0x3Fu);
    log2 = (uint8_t)((meta >> 6) & 0x0Fu);
    opaque = (uint8_t)((meta >> 10) & 1u);
    row_bytes = (uint8_t)((image->width + 3u) >> 2);

    if (sx == 0 && sy == 0 && width == 16u && height == 16u &&
        image->width == 16u && image->height == 16u && !opaque && log2 >= 4u &&
        x >= 0 && y >= 0 && (int16_t)(x + 16) <= (int16_t)ASTRO_W &&
        (int16_t)(y + 16) <= (int16_t)ASTRO_H) {
        uint8_t bx = (uint8_t)((uint16_t)x >> 2);
        uint8_t d = (uint8_t)((uint16_t)x & 3u);
        astro_sp_bank = base;
        astro_sp_flip = flip;
        astro_sp_lbase = (uint16_t)((uint16_t)astro_sprite_lut + ((uint16_t)d << 2));
        astro_sp_drow = (uint16_t)(0x4000u + (uint16_t)y * ASTRO_STRIDE + bx);
        astro_sprite16_asm();
        return;
    }

    if (sx == 0 && sy == 0 && width == image->width && height == image->height &&
        x >= 0 && y >= 0 && (int16_t)(x + (int16_t)width) <= (int16_t)ASTRO_W &&
        (int16_t)(y + (int16_t)height) <= (int16_t)ASTRO_H &&
        (width & 3u) == 0u && row_bytes > 0 && log2 >= 3u) {
        uint16_t rowmask = (uint16_t)((1u << log2) - 1u);
        uint8_t dy;
        uint8_t d = (uint8_t)((uint16_t)x & 3u);
        uint8_t byte_x = (uint8_t)((uint16_t)x >> 2);
        for (dy = 0; dy < (uint8_t)height; dy++) {
            uint8_t py = (flip & 2u) ? (uint8_t)(height - 1u - dy) : dy;
            uint16_t off;
            uint8_t bank;
            const uint8_t *src;
            volatile uint8_t *dst;
            uint8_t cx;
            bank = (uint8_t)(base + (uint8_t)(py >> log2));
            off = (uint16_t)((uint16_t)(py & rowmask) * row_bytes);
            bank_select(bank);
            src = BWIN + off;
            dst = VRAM + (uint16_t)((uint16_t)y + dy) * ASTRO_STRIDE + byte_x;
            for (cx = 0; cx < row_bytes; cx++) {
                uint8_t b = (flip & 1u) ? astro_rev2_lut[src[row_bytes - 1u - cx]] : src[cx];
                uint8_t m = opaque ? 0xFFu : astro_nz_mask[b];
                if (!opaque && !m) continue;
                if (d == 0) {
                    dst[cx] = (uint8_t)((dst[cx] & (uint8_t)~m) | (b & m));
                } else {
                    uint8_t sh = (uint8_t)(d * 2u);
                    uint8_t m0 = (uint8_t)(m >> sh);
                    uint8_t m1 = (uint8_t)(m << (8u - sh));
                    uint8_t v0 = (uint8_t)(b >> sh);
                    uint8_t v1 = (uint8_t)(b << (8u - sh));
                    uint8_t idx = (uint8_t)(byte_x + cx);
                    dst[cx] = (uint8_t)((dst[cx] & (uint8_t)~m0) | (v0 & m0));
                    if ((uint8_t)(idx + 1u) < ASTRO_STRIDE)
                        dst[cx + 1u] = (uint8_t)((dst[cx + 1u] & (uint8_t)~m1) |
                                                 (v1 & m1));
                }
            }
        }
        return;
    }

    if (log2 < 3u) return;
    {
        uint16_t rowmask = (uint16_t)((1u << log2) - 1u);
        uint16_t dy;
        for (dy = 0; dy < height; dy++) {
            uint8_t py = (flip & 2u) ? (uint8_t)(height - 1u - dy) : (uint8_t)dy;
            uint16_t row = (uint16_t)sy + py;
            uint16_t off;
            uint8_t bank;
            const uint8_t *line;
            uint16_t dx;
            int16_t dest_y = (int16_t)(y + (int16_t)dy);
            if (dest_y < 0 || dest_y >= (int16_t)ASTRO_H) continue;
            bank = (uint8_t)(base + (uint8_t)(row >> log2));
            off = (uint16_t)((uint16_t)(row & rowmask) * row_bytes);
            bank_select(bank);
            line = BWIN + off;
            for (dx = 0; dx < width; dx++) {
                uint16_t px = (flip & 1u) ? (uint16_t)(width - 1u - dx) : dx;
                uint16_t sxr = sx + px;
                uint8_t b = line[sxr >> 2];
                uint8_t p = (uint8_t)((b >> (6u - 2u * (uint8_t)(sxr & 3u))) & 3u);
                int16_t dest_x;
                uint16_t didx;
                uint8_t sh;
                if (!opaque && p == 0) continue;
                dest_x = (int16_t)(x + (int16_t)dx);
                if (dest_x < 0 || dest_x >= (int16_t)ASTRO_W) continue;
                didx = (uint16_t)((uint16_t)dest_y * ASTRO_STRIDE + ((uint16_t)dest_x >> 2));
                sh = (uint8_t)(6u - 2u * ((uint16_t)dest_x & 3u));
                VRAM[didx] = (uint8_t)((VRAM[didx] & (uint8_t)~(3u << sh)) |
                                       (uint8_t)(p << sh));
            }
        }
    }
}

static void text_slow(const char *text, int16_t x, int16_t y)
{
    while (*text && x < (int16_t)ASTRO_W) {
        const unsigned char *glyph =
            console_font[(unsigned int)((uint8_t)*text++) & 127u];
        int16_t row;
        for (row = 0; row < 8; row++) {
            int16_t py = (int16_t)(y + row);
            uint8_t g;
            uint8_t col;
            if (py < 0 || py >= (int16_t)ASTRO_H) continue;
            g = glyph[row];
            if (!g) continue;
            for (col = 0; col < 8; col++) {
                int16_t px;
                uint16_t didx;
                uint8_t sh;
                if (!(g & (uint8_t)(0x80u >> col))) continue;
                px = (int16_t)(x + col);
                if (px < 0 || px >= (int16_t)ASTRO_W) continue;
                didx = (uint16_t)((uint16_t)py * ASTRO_STRIDE + ((uint16_t)px >> 2));
                sh = (uint8_t)(6u - 2u * ((uint16_t)px & 3u));
                VRAM[didx] = (uint8_t)((VRAM[didx] & (uint8_t)~(3u << sh)) |
                                       (uint8_t)(1u << sh));
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color)
{
    const char *s;
    uint16_t len = 0;
    uint8_t rows;
    (void)color;
    if (!text) return;
    if (x >= (int16_t)ASTRO_W || y >= (int16_t)ASTRO_H) return;
    s = text;
    while (*s++) len++;
    add_rect(x, y, (uint16_t)(len * 8u), 8u);
    if (x < 0 || (x & 7) != 0 || y < 0) {
        text_slow(text, x, y);
        return;
    }
    astro_tx_ptr = text;
    astro_tx_dbase = (uint16_t)(0x4000u + (uint16_t)y * ASTRO_STRIDE +
                                ((uint16_t)x >> 2));
    astro_tx_cols = (uint8_t)((ASTRO_W - (uint16_t)x) >> 3);
    rows = (uint8_t)(ASTRO_H - (uint16_t)y);
    if (rows > 8u) rows = 8u;
    astro_tx_rows = rows;
    astro_text_asm();
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha)
{
    (void)red; (void)green; (void)blue; (void)alpha;
}

static void frame_pace(void)
{
    __asm
        push bc
        ld bc, #120
astro_delay_loop:
        dec bc
        ld a, b
        or c
        jr nz, astro_delay_loop
        pop bc
    __endasm;
}

void console_video_present(void)
{
    uint8_t i;
    if (!map_drawn_now && bg_valid) {
        clear_screen();
        bg_valid = 0;
        prev_count = 0;
        cur_count = 0;
    }
    prev_count = cur_count;
    for (i = 0; i < cur_count; i++) prev_rects[i] = cur_rects[i];
    cur_count = 0;
    frame_clock++;
    frame_pace();
}

uint8_t console_input_poll(void)
{
    uint8_t keys = 0;
    uint8_t sw = ASTRO_SND0;
    uint8_t kp = ASTRO_SND4;
    if (sw & 0x01u) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (sw & 0x02u) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (sw & 0x04u) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (sw & 0x08u) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (sw & 0x10u) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (kp & 0x20u) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    return keys;
}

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
