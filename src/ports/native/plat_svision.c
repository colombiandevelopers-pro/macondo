/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Watara Supervision (65C02, 160x160 2bpp LCD, 2 square channels + noise).
 *
 * The LCD scans a 192-pixel wide VRAM line (48 bytes) and shows 160 pixels
 * starting at the XPOS register, so the tile view is a 24-column buffer and
 * horizontal scrolling is done by moving XPOS in 4-pixel (one byte) steps; the
 * buffer is only repainted when XPOS would leave 0..32. Tiles are stored in
 * hardware shades (0 = lightest .. 3 = darkest), so the tile blit is a plain
 * two-byte copy per scanline. Software sprites carry a "keep" mask:
 * dst = (dst & keep) | shade.
 *
 * Dirty-rectangle redraw as in the Lynx port: the tiles under the previous
 * sprites are restored instead of repainting the whole view.
 */
#include <stdint.h>
#include <string.h>
#include <supervision.h>
#include "maco_rt.h"
#include "maco_assets.h"

#define FB ((uint8_t *)0x4000u)
#define STRIDE 48
#define SCREEN_W 160
#define SCREEN_H 160
#define BUF_COLS 24
#define SCREEN_COLS 20
#define LEVEL_ROWS MACO_COL_ROWS
#define XPOS_MAX 32
#define HW_FB_BYTES (SCREEN_H * STRIDE)

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

uint8_t maco_keys, maco_pressed;

static uint16_t row48[SCREEN_H];
uint8_t sv_rev2[256];                       /* mirror four 2-bit pixels */
uint8_t sv_shl[3][256], sv_shr[3][256];     /* sub-byte sprite alignment */
uint8_t sv_fade_lut[256];
static const uint8_t lo_fill[3] = {0x03, 0x0F, 0x3F};
static const uint8_t hi_fill[3] = {0xFC, 0xF0, 0xC0};
#define maps maco_level_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
static uint8_t compact_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + row);
    uint8_t meta = maps[level < MACO_MAP_COUNT ? level : 0][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
}

static uint8_t loaded_level = 255;
static int16_t col0;
static uint8_t xpos;
static uint8_t fade_level, fade_target, fade_delay, fade_count, fade_on, fade_dirty;
static uint8_t text_force;
static uint8_t bg_fill;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, len; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
static Text texts[8], shown[8];
static uint8_t text_count, shown_count;
static SpriteDraw sprites[8], prev_sprites[8];
static uint8_t sprite_count, prev_sprite_count;

/* Assembly tile copy (svision_fast.s): source and destination in zero page. */
extern const uint8_t *sv_src;
extern uint8_t *sv_dst;
#pragma zpsym("sv_src")
#pragma zpsym("sv_dst")
void sv_blit_tile(void);
void sv_blit_tile_lut(void);

static void put_tile(uint8_t bcol, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    uint8_t *dst;
    uint8_t y;
    if (tile >= MACO_BG_TILE_COUNT) return;
    src = maco_bg_tiles + ((uint16_t)tile << 4);
    dst = FB + row48[(uint8_t)(row << 3)] + (bcol << 1);
    if (!fade_on) {
        sv_src = src;
        sv_dst = dst;
        sv_blit_tile();
    } else {
        sv_src = src;
        sv_dst = dst;
        sv_blit_tile_lut();
    }
}

static void write_column(int16_t wc, uint8_t bcol) {
    uint8_t row;
    const uint8_t *tiles;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row) put_tile(bcol, row, 0);
        return;
    }
    (void)tiles;
    for (row = 0; row < LEVEL_ROWS; ++row) put_tile(bcol, row, compact_tile(loaded_level, wc, row));
}

/* Per buffer column: pointer to its column of tile indexes (0 = blank). Built
 * once per repaint so restoring a tile costs no multiplication. */
static uint8_t colptr[BUF_COLS];      /* 1: buffer column shows level cells */

#ifdef MACO_SV_PROFILE
static uint16_t prof_redraws;
#endif
static void draw_view(void) {
    uint8_t col;
    int16_t wc;
#ifdef MACO_SV_PROFILE
    prof_redraws++;
#endif
    for (col = 0; col < BUF_COLS; ++col) {
        wc = col0 + col;
        colptr[col] = (loaded_level != 0xFF && wc >= 0 && wc < 80) ? 1 : 0;
        write_column(wc, col);
    }
}

static void restore_tile(uint8_t bcol, uint8_t row) {
    if (bcol >= BUF_COLS || row >= LEVEL_ROWS) return;
    put_tile(bcol, row, colptr[bcol] ? compact_tile(loaded_level, col0 + bcol, row) : 0);
}

/* Restore every tile touched by a 16x16 sprite centred at screen (x, y). */
static void erase_sprite_box(int16_t x, int16_t y) {
    int16_t x0 = x - 8, y0 = y - 8, x1 = x + 7, y1 = y + 7;
    uint8_t c, r, c0, c1, r0, r1;
    if (x1 < 0 || y1 < 0 || x0 >= SCREEN_W || y0 >= SCREEN_H) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= SCREEN_W) x1 = SCREEN_W - 1;
    if (y1 >= SCREEN_H) y1 = SCREEN_H - 1;
    c0 = (uint8_t)((x0 + xpos) >> 3); c1 = (uint8_t)((x1 + xpos) >> 3);
    r0 = (uint8_t)(y0 >> 3); r1 = (uint8_t)(y1 >> 3);
    for (r = r0; r <= r1; ++r)
        for (c = c0; c <= c1; ++c)
            restore_tile(c, r);
}

/* Text is rasterised into a character-cell map and only the cells that changed
 * since the previous frame are repainted (a counter digit costs one glyph
 * instead of the whole HUD line). */
#define TEXT_CELLS (LEVEL_ROWS * SCREEN_COLS)
static uint8_t want[TEXT_CELLS], have[TEXT_CELLS];
static uint8_t row_now[LEVEL_ROWS], row_prev[LEVEL_ROWS];

static void erase_cell(uint8_t col, uint8_t row) {
    uint8_t bcol = (uint8_t)(col + (xpos >> 3));
    restore_tile(bcol, row);
    if (xpos & 7) restore_tile((uint8_t)(bcol + 1), row);   /* 4-px offset straddles two tiles */
}

/* Erase every drawn glyph (used before XPOS changes and on redraw). */
static void clear_shown_texts(void) {
    uint8_t row, col;
    uint16_t i;
    for (row = 0; row < LEVEL_ROWS; ++row) {
        if (!row_prev[row]) continue;
        i = (uint16_t)row * SCREEN_COLS;
        for (col = 0; col < SCREEN_COLS; ++col, ++i) {
            if (have[i]) { erase_cell(col, row); have[i] = 0; }
            want[i] = 0;
        }
        row_prev[row] = 0;
    }
    shown_count = 0;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 8) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 8) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

/* Opaque 8x8 glyph at screen column ``col`` (0..19); XPOS is a multiple of
 * four so the destination is always byte aligned. */
static void put_glyph(uint8_t col, uint8_t row, const uint8_t *tile) {
    uint8_t *p = FB + row48[(uint8_t)(row << 3)] + (uint8_t)((col << 1) + (xpos >> 2));
    uint8_t yy;
    if (!fade_on) {
        sv_src = tile;
        sv_dst = p;
        sv_blit_tile();
    } else {
        sv_src = tile;
        sv_dst = p;
        sv_blit_tile_lut();
    }
}

static void flush_row(uint8_t row) {
    uint8_t col, erased = 0, c;
    uint16_t i, base = (uint16_t)row * SCREEN_COLS;
    i = base;
    for (col = 0; col < SCREEN_COLS; ++col, ++i)
        if (!want[i] && have[i]) { erase_cell(col, row); have[i] = 0; erased = 1; }
    i = base;
    for (col = 0; col < SCREEN_COLS; ++col, ++i) {
        c = want[i];
        if (c && (c != have[i] || (erased && (xpos & 7)))) {
            put_glyph(col, row, maco_bg_tiles + (uint16_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST) * MACO_BG_TILE_BYTES);
            have[i] = c;
        }
    }
}

static void text_cell(uint8_t col, uint8_t row, uint8_t c) {
    if (c >= 'a' && c <= 'z') c -= 32;
    if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
    want[(uint16_t)row * SCREEN_COLS + col] = c;
    row_now[row] = 1;
}

static void draw_texts(void) {
    uint8_t i, row, col, any;
    uint16_t k;
    for (row = 0; row < LEVEL_ROWS; ++row)
        if (row_prev[row]) {
            k = (uint16_t)row * SCREEN_COLS;
            for (col = 0; col < SCREEN_COLS; ++col) want[k + col] = 0;
        }
    for (row = 0; row < LEVEL_ROWS; ++row) row_now[row] = 0;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        if (row >= LEVEL_ROWS) { shown[i] = *t; continue; }
        if (t->is_int) {
            static const uint16_t p10[4] = {10000, 1000, 100, 10};
            uint16_t v;
            uint8_t n = 0, kk, d, started = 0;
            if (t->value < 0) { digits[n++] = '-'; v = (uint16_t)(-(t->value + 1)) + 1u; }
            else v = (uint16_t)t->value;
            for (kk = 0; kk < 4; ++kk) {
                uint16_t p = p10[kk];
                d = 0;
                while (v >= p) { v -= p; ++d; }
                if (d || started) { digits[n++] = (char)('0' + d); started = 1; }
            }
            digits[n++] = (char)('0' + (uint8_t)v);
            digits[n] = 0;
            s = digits;
            pad = 4;
        }
        while (s && *s && col < SCREEN_COLS) {
            text_cell(col, row, (uint8_t)*s++);
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) { text_cell(col, row, ' '); col++; }
        shown[i] = *t;
    }
    shown_count = text_count;
    any = 0;
    for (row = 0; row < LEVEL_ROWS; ++row) {
        if (row_now[row] || row_prev[row]) { flush_row(row); any = 1; }
        row_prev[row] = row_now[row];
    }
    (void)any;
}

/* ---- sprites --------------------------------------------------------- */

/* Assembly sprite quadrant blitter (svision_fast.s). A tile is 8 rows of four
 * bytes: shade0, shade1, keep0, keep1 (the keep mask is set for transparent
 * pixels), so one pointer walk feeds data and mask. */
extern uint8_t sv_rows, sv_shift, sv_flip, sv_lof, sv_hif;
extern const uint8_t *sv_L;
extern const uint8_t *sv_R;
#pragma zpsym("sv_rows")
#pragma zpsym("sv_shift")
#pragma zpsym("sv_flip")
#pragma zpsym("sv_lof")
#pragma zpsym("sv_hif")
#pragma zpsym("sv_L")
#pragma zpsym("sv_R")
void sv_sprite_quad(void);

static void render_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, base, q, row, r0, r1, s, d0, d1, k0, k1, bit;
    int16_t sx, sy, qsx, qsy;
    const uint8_t *trow;
    const uint8_t *L, *R;
    uint8_t *dst;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    base = maco_sprite_base[slot];
    sx = x - 8;
    sy = y - 8;
    if (sx <= -16 || sx >= SCREEN_W || sy <= -16 || sy >= SCREEN_H) return;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = (q & 2) ? 8 : 0;
        uint8_t qy = (q & 1) ? 8 : 0;
        if (flip) qx = (uint8_t)(8 - qx);
        qsx = sx + qx;
        qsy = sy + qy;
        if (qsx <= -8 || qsx >= SCREEN_W || qsy <= -8 || qsy >= SCREEN_H) continue;
        r0 = qsy < 0 ? (uint8_t)(-qsy) : 0u;
        r1 = qsy + 8 > SCREEN_H ? (uint8_t)(SCREEN_H - qsy) : 8u;
        trow = maco_sprite_tiles + (uint16_t)(base + q) * 32u + ((uint16_t)r0 << 2);
        if (qsx >= 0 && qsx + 8 <= SCREEN_W) {
            uint16_t bx = (uint16_t)qsx + xpos;
            s = (uint8_t)(bx & 3);
            dst = FB + row48[(uint8_t)(qsy + r0)] + (bx >> 2);
            if (!fade_on) {
                sv_src = trow;
                sv_dst = dst;
                sv_rows = (uint8_t)(r1 - r0);
                sv_shift = s;
                sv_flip = flip;
                if (s) {
                    sv_L = sv_shl[s - 1];
                    sv_R = sv_shr[s - 1];
                    sv_lof = lo_fill[s - 1];
                    sv_hif = hi_fill[s - 1];
                }
                sv_sprite_quad();
                continue;
            }
            /* Fading: apply the shade LUT to the data plane in plain C. */
            L = s ? sv_shl[s - 1] : 0;
            R = s ? sv_shr[s - 1] : 0;
            for (row = r0; row < r1; ++row, trow += 4, dst += STRIDE) {
                if (flip) { d0 = sv_rev2[trow[1]]; d1 = sv_rev2[trow[0]]; k0 = sv_rev2[trow[3]]; k1 = sv_rev2[trow[2]]; }
                else { d0 = trow[0]; d1 = trow[1]; k0 = trow[2]; k1 = trow[3]; }
                d0 = (uint8_t)(sv_fade_lut[d0] & (uint8_t)~k0);
                d1 = (uint8_t)(sv_fade_lut[d1] & (uint8_t)~k1);
                if (!s) {
                    dst[0] = (uint8_t)((dst[0] & k0) | d0);
                    dst[1] = (uint8_t)((dst[1] & k1) | d1);
                } else {
                    dst[0] = (uint8_t)((dst[0] & (L[k0] | lo_fill[s - 1])) | L[d0]);
                    dst[1] = (uint8_t)((dst[1] & (R[k0] | L[k1])) | R[d0] | L[d1]);
                    dst[2] = (uint8_t)((dst[2] & (R[k1] | hi_fill[s - 1])) | R[d1]);
                }
            }
            continue;
        }
        /* Partly off-screen horizontally: per-pixel clipping. */
        for (row = r0; row < r1; ++row, trow += 4) {
            uint8_t *fb_row = FB + row48[(uint8_t)(qsy + row)];
            for (bit = 0; bit < 8; ++bit) {
                uint8_t sb = flip ? (uint8_t)(7 - bit) : bit;
                uint8_t sh = (uint8_t)((sb & 3) << 1);
                uint8_t shade, bsh;
                int16_t px, bpx;
                if (((trow[2 + (sb >> 2)] >> sh) & 3) == 3) continue;
                shade = (uint8_t)((trow[sb >> 2] >> sh) & 3);
                if (fade_on) shade = (uint8_t)(sv_fade_lut[(uint8_t)(shade * 0x55)] & 3);
                px = qsx + bit;
                if (px < 0 || px >= SCREEN_W) continue;
                bpx = px + xpos;
                dst = fb_row + (bpx >> 2);
                bsh = (uint8_t)((bpx & 3) << 1);
                *dst = (uint8_t)((*dst & (uint8_t)~(3u << bsh)) | (shade << bsh));
            }
        }
    }
}

/* ---- fade ------------------------------------------------------------ */

static void build_sv_fade_lut(void) {
    uint16_t b;
    for (b = 0; b < 256; ++b) {
        uint8_t out = 0, i;
        for (i = 0; i < 4; ++i) {
            uint8_t shade = (uint8_t)((b >> (i << 1)) & 3);
            uint8_t light = (uint8_t)(3 - shade);
            uint8_t faded = (uint8_t)(3 - (((uint16_t)light * fade_level + 4) >> 3));
            out |= (uint8_t)(faded << (i << 1));
        }
        sv_fade_lut[b] = out;
    }
}

static void set_fade_level(uint8_t level) {
    fade_level = level;
    fade_on = level != 8;
    if (fade_on) build_sv_fade_lut();
    fade_dirty = 1;
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) set_fade_level(0);
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) set_fade_level(fade_target);
    fade_count = 1;
    text_force = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* ---- audio ----------------------------------------------------------- */

static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;

#define SV_AUDIO_REG(ch, n) (*(volatile uint8_t *)(0x2010u + (uint16_t)(ch) * 4u + (n)))

/* period = 125000 / frequency; the 11-bit counter register holds period - 1. */
static void sv_tone(uint8_t ch, uint16_t period) {
    if (!period) {
        SV_AUDIO_REG(ch, 2) = 0;
        SV_AUDIO_REG(ch, 3) = 0;
        return;
    }
    --period;
    SV_AUDIO_REG(ch, 0) = (uint8_t)period;
    SV_AUDIO_REG(ch, 1) = (uint8_t)(period >> 8) & 7u;
    SV_AUDIO_REG(ch, 2) = 0x6Cu;        /* on, 50% square, volume 12 */
    SV_AUDIO_REG(ch, 3) = 255u;         /* long gate; notes are stopped by audio_tick */
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    sv_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; sv_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; sv_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    sv_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        sv_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; sv_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; sv_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

/* ---- platform hooks -------------------------------------------------- */

static void build_tables(void) {
    uint16_t i, b;
    uint8_t s;
    for (i = 0; i < SCREEN_H; ++i) row48[i] = (uint16_t)(i * STRIDE);
    for (b = 0; b < 256; ++b) {
        sv_rev2[b] = (uint8_t)(((b & 3) << 6) | ((b & 0x0C) << 2) | ((b & 0x30) >> 2) | ((b >> 6) & 3));
        for (s = 1; s < 4; ++s) {
            sv_shl[s - 1][b] = (uint8_t)(b << (s << 1));
            sv_shr[s - 1][b] = (uint8_t)(b >> (8 - (s << 1)));
        }
    }
}

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    build_tables();
    bg_fill = (uint8_t)(MACO_SKY_COLOR * 0x55u);
    loaded_level = 0xFF;
    col0 = 0;
    xpos = 0;
    fade_level = fade_target = 8;
    fade_on = fade_dirty = fade_count = 0;
    text_count = shown_count = 0;
    sprite_count = prev_sprite_count = 0;
    text_force = 1;
    for (i = 0; i < HW_FB_BYTES; ++i) FB[i] = bg_fill;
    SV_LCD.width = SCREEN_W;
    SV_LCD.height = SCREEN_H;
    SV_LCD.xpos = 0;
    SV_LCD.ypos = 0;
    SV_BANK = 0x09u;                    /* NMI (vblank) on, LCD on, ROM bank 0 */
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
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

/* Frame pacing: the NMI counter advances once per LCD frame. If the frame's
 * work finished early the CPU waits for the next NMI; if it overran, the next
 * frame starts at once (no extra idle frame) and the overrun is counted. */
static uint8_t last_nmi;
#ifdef MACO_SV_PROFILE
static uint16_t prof_frames, prof_missed;
#endif
#ifdef MACO_SV_PROFILE
/* Overlay: missed NMI frames (left) and executed frames (right), repainted
 * every 16 frames straight into VRAM so it is independent of the text path. */
static void prof_number(uint16_t v, uint8_t col) {
    uint8_t k;
    for (k = 5; k-- > 0;) {
        uint8_t d = (uint8_t)(v % 10u);
        v /= 10u;
        put_glyph((uint8_t)(col + k), 19, maco_bg_tiles + (uint16_t)(MACO_FONT_BASE + '0' + d - MACO_FONT_FIRST) * MACO_BG_TILE_BYTES);
    }
}
static void prof_draw(void) {
    if (prof_frames & 15) return;
    prof_number(prof_missed, 0);
    prof_number(prof_frames, 10);
    prof_number(prof_redraws, 5);
}
#endif
static void wait_vblank(void) {
    uint8_t now = sv_nmi_counter;
    uint8_t elapsed = (uint8_t)(now - last_nmi);
#ifdef MACO_SV_PROFILE
    prof_frames++;
    prof_missed += elapsed;
#endif
    if (elapsed == 0) { while (now == sv_nmi_counter) {} }
    last_nmi = sv_nmi_counter;
}

static void erase_dynamic(void) {
    uint8_t i;
    for (i = 0; i < prev_sprite_count; ++i)
        erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y);
    prev_sprite_count = 0;
    clear_shown_texts();
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed, i, redrew = 0;
    int16_t rel;
    if (!tiled) scroll_x = 0;
    scroll_x &= (int16_t)~3;                 /* XPOS moves one byte (4 px) at a time */
    text_changed = text_force || text_count != shown_count;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    wait_vblank();
    if (level != loaded_level || fade_dirty) {
        loaded_level = level;
        fade_dirty = 0;
        col0 = scroll_x >> 3;
        xpos = (uint8_t)(scroll_x & 7);
        draw_view();
        redrew = 1;
    } else {
        rel = scroll_x - (col0 << 3);
        if (rel < 0 || rel > XPOS_MAX) {
            col0 = rel < 0 ? (int16_t)((scroll_x >> 3) - 3) : (int16_t)(scroll_x >> 3);
            if (col0 < 0) col0 = 0;
            xpos = (uint8_t)(scroll_x - (col0 << 3));
            draw_view();
            redrew = 1;
        } else if ((uint8_t)rel != xpos) {
            erase_dynamic();
            xpos = (uint8_t)rel;
            text_changed = 1;
        }
    }
    if (redrew) {
        prev_sprite_count = 0;
        shown_count = 0;
        memset(have, 0, sizeof(have));
        memset(want, 0, sizeof(want));
        memset(row_prev, 0, sizeof(row_prev));
        text_changed = 1;
    }
    SV_LCD.xpos = xpos;
#ifndef MACO_SV_NOERASE
    if (!redrew) {
        for (i = 0; i < prev_sprite_count; ++i)
            erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y);
    }
#endif
    for (i = 0; i < sprite_count; ++i) {
#ifndef MACO_SV_NOSPR
        render_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
#endif
        prev_sprites[i] = sprites[i];
    }
    prev_sprite_count = sprite_count;
#ifndef MACO_SV_NOTEXT
    if (text_changed || redrew) {
        draw_texts();
        text_force = 0;
    }
#endif
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) set_fade_level((uint8_t)(fade_level + 1));
        else if (fade_level > fade_target) set_fade_level((uint8_t)(fade_level - 1));
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
#ifdef MACO_SV_PROFILE
    prof_draw();
#endif
    {
        uint8_t v = (uint8_t)~SV_CONTROL, next = 0;
        if (v & JOY_LEFT_MASK) next |= 1;
        if (v & JOY_RIGHT_MASK) next |= 2;
        if (v & JOY_UP_MASK) next |= 4;
        if (v & JOY_DOWN_MASK) next |= 8;
        if (v & JOY_BTN_A_MASK) next |= 16 | 32 | 64;
        if (v & JOY_BTN_2_MASK) next |= 16 | 64;
        if (v & JOY_START_MASK) next |= 64;
        if (v & JOY_SELECT_MASK) next |= 32;
        maco_pressed = next & (uint8_t)~maco_keys; maco_keys = next;
    }
}

void plat_clear_scene(void) { loaded_level = 254; prev_sprite_count = 0; }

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
