/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari Lynx: direct 160x102 4bpp framebuffer with streamed 8x8 columns.
 *
 * Tiles are copied as four bytes per scanline, so a full column costs only
 * 32 bytes. Software sprites use per-pixel transparency and the same 16-colour
 * palette. The TGI driver is not used: the port writes the standard Lynx
 * framebuffer at $C038 and updates the hardware palette directly, avoiding the
 * per-pixel function-call overhead of the generic graphics API.
 */
#include <stdint.h>
#include <string.h>
#include <lynx.h>
#include "maco_rt.h"
#include "maco_assets.h"

#ifndef MACO_SCREEN_ADDR
#define MACO_SCREEN_ADDR 0xC038u
#endif
#define FB_W 160
#define FB_BYTES_PER_ROW 80
#define FB_LEVEL_Y 16
#define SCREEN_COLS 20
#define LEVEL_ROWS MACO_COL_ROWS
#define SCREEN_BYTES (FB_W * 102 / 2)

#define FB ((uint8_t *)MACO_SCREEN_ADDR)

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

static const uint16_t row80[102] = {
    0,80,160,240,320,400,480,560,640,720,800,880,960,1040,1120,1200,1280,1360,1440,1520,
    1600,1680,1760,1840,1920,2000,2080,2160,2240,2320,2400,2480,2560,2640,2720,2800,2880,2960,3040,3120,
    3200,3280,3360,3440,3520,3600,3680,3760,3840,3920,4000,4080,4160,4240,4320,4400,4480,4560,4640,4720,
    4800,4880,4960,5040,5120,5200,5280,5360,5440,5520,5600,5680,5760,5840,5920,6000,6080,6160,6240,6320,
    6400,6480,6560,6640,6720,6800,6880,6960,7040,7120,7200,7280,7360,7440,7520,7600,7680,7760,7840,7920,
    8000,8080
};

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
static uint8_t text_force;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, len; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y, sx, sy, angle; uint8_t alpha, ex; } SpriteDraw;
static Text texts[8], shown[8];
static uint8_t text_count, shown_count;
static SpriteDraw sprites[8], prev_sprites[8];
static uint8_t sprite_count, prev_sprite_count;

static void put_tile(uint8_t col, uint8_t row, uint8_t tile, uint8_t transparent) {
    const uint8_t *src;
    uint8_t *dst;
    uint8_t y, x;
    if (tile >= MACO_BG_TILE_COUNT) return;
    src = maco_bg_tiles + (uint16_t)tile * MACO_BG_TILE_BYTES;
    dst = FB + row80[FB_LEVEL_Y + (row << 3)] + ((uint16_t)col << 2);
    if (!transparent) {
        for (y = 0; y < 8; ++y) {
            dst[0] = src[0];
            dst[1] = src[1];
            dst[2] = src[2];
            dst[3] = src[3];
            src += 4;
            dst += FB_BYTES_PER_ROW;
        }
    } else {
        for (y = 0; y < 8; ++y) {
            for (x = 0; x < 8; ++x) {
                uint8_t value = (uint8_t)((src[x >> 1] >> ((x & 1) ? 0 : 4)) & 15);
                if (!value) continue;
                {
                    uint8_t *p = dst + (x >> 1);
                    if (x & 1) *p = (uint8_t)((*p & 0xF0) | value);
                    else *p = (uint8_t)((*p & 0x0F) | (value << 4));
                }
            }
            src += 4;
            dst += FB_BYTES_PER_ROW;
        }
    }
}

static void write_column_from(int16_t wc, uint8_t screen_col, uint8_t first_row) {
    uint8_t row;
    const uint8_t *tiles;
    uint16_t offset;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = first_row; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, 0, 0);
        return;
    }
    (void)offset; (void)tiles;
    for (row = first_row; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, compact_tile(loaded_level, wc, row), 0);
}

static void write_column(int16_t wc, uint8_t screen_col) {
    write_column_from(wc, screen_col, 0);
}

static void shift_view(uint8_t left) {
    uint8_t py;
    uint8_t *p = FB + row80[FB_LEVEL_Y];
    for (py = 0; py < LEVEL_ROWS * 8u; ++py) {
        if (left) {
            uint8_t i;
            for (i = 0; i < 76; ++i) p[i] = p[i + 4];
        } else {
            uint8_t i = 79;
            do { p[i] = p[i - 4]; --i; } while (i >= 4);
        }
        p += FB_BYTES_PER_ROW;
    }
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < SCREEN_COLS; ++col) write_column(first + col, col);
    loaded_col = first;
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

static void restore_tile(uint8_t col, uint8_t row) {
    if (col >= SCREEN_COLS || row >= LEVEL_ROWS) return;
    if (loaded_level != 0xFF) {
        int16_t wc = loaded_col + col;
        if (wc >= 0 && wc < 80) {
            put_tile(col, row, compact_tile(loaded_level, wc, row), 0);
            return;
        }
    }
    put_tile(col, row, 0, 0);
}

static void erase_sprite_box(int16_t x, int16_t y, uint8_t pad) {
    int16_t x0 = (int16_t)(x - pad), y0 = (int16_t)(y - pad);
    int16_t x1 = (int16_t)(x + pad - 1), y1 = (int16_t)(y + pad - 1);
    if (loaded_level == 0xFF) {
        int16_t sy0 = y0 + FB_LEVEL_Y, sy1 = y1 + FB_LEVEL_Y;
        uint8_t b0, len, py;
        uint8_t *p;
        if (x1 < 0 || sy1 < 0 || x0 >= FB_W || sy0 >= 102) return;
        if (x0 < 0) x0 = 0;
        if (sy0 < 0) sy0 = 0;
        if (x1 >= FB_W) x1 = FB_W - 1;
        if (sy1 >= 102) sy1 = 101;
        b0 = (uint8_t)(x0 >> 1);
        len = (uint8_t)(((uint8_t)(x1 >> 1) - b0) + 1u);
        p = FB + row80[(uint8_t)sy0] + b0;
        for (py = (uint8_t)sy0; py <= (uint8_t)sy1; ++py) {
            memset(p, 0, len);
            p += FB_BYTES_PER_ROW;
        }
        return;
    }
    {
        uint8_t c, r, c0, c1, r0, r1;
        if (x1 < 0 || y1 < 0 || x0 >= FB_W || y0 >= LEVEL_ROWS * 8) return;
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 >= FB_W) x1 = FB_W - 1;
        if (y1 >= LEVEL_ROWS * 8) y1 = LEVEL_ROWS * 8 - 1;
        c0 = (uint8_t)(x0 >> 3); c1 = (uint8_t)(x1 >> 3);
        r0 = (uint8_t)(y0 >> 3); r1 = (uint8_t)(y1 >> 3);
        for (r = r0; r <= r1; ++r)
            for (c = c0; c <= c1; ++c)
                restore_tile(c, r);
    }
}

static void clear_shown_texts(void) {
    uint8_t i;
    for (i = 0; i < shown_count; ++i) {
        uint8_t col = shown[i].x < 0 ? 0 : (uint8_t)(shown[i].x / 8);
        uint8_t row = shown[i].y < 0 ? 0 : (uint8_t)(shown[i].y / 8);
        uint8_t n = shown[i].len;
        if (row >= 12) continue;
        while (n-- && col < SCREEN_COLS) { restore_tile(col, row); col++; }
    }
}

static void draw_texts(void) {
    uint8_t i;
    clear_shown_texts();
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        uint8_t start_col = col;
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= 12) { t->len = 0; shown[i] = *t; continue; }
        if (t->is_int) {
            static const uint16_t p10[4] = {10000, 1000, 100, 10};
            uint16_t v;
            uint8_t n = 0, k, d, started = 0;
            if (t->value < 0) { digits[n++] = '-'; v = (uint16_t)(-(t->value + 1)) + 1u; }
            else v = (uint16_t)t->value;
            for (k = 0; k < 4; ++k) {
                uint16_t p = p10[k];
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
            uint8_t c = (uint8_t)*s++;
            uint8_t x = col * 8, y = row * 8;
            const uint8_t *tile;
            uint8_t yy;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            tile = maco_bg_tiles + (uint16_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST) * MACO_BG_TILE_BYTES;
            {
                uint8_t *p = FB + row80[y] + (uint16_t)(x >> 1);
                for (yy = 0; yy < 8; ++yy) {
                    p[0] = tile[0]; p[1] = tile[1]; p[2] = tile[2]; p[3] = tile[3];
                    tile += 4;
                    p += FB_BYTES_PER_ROW;
                }
            }
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) { restore_tile(col, row); col++; }
        t->len = (uint8_t)(col - start_col);
        shown[i] = *t;
    }
    shown_count = text_count;
}

static uint8_t spr_pal_or, spr_or_hi, spr_or_both;
static uint8_t spr_msk[256], spr_val[256], spr_swp_msk[256], spr_swp_val[256];

static void build_spr_lut(void) {
    uint16_t tb;
    for (tb = 0; tb < 256; ++tb) {
        uint8_t b = (uint8_t)tb;
        uint8_t m = 0xFFu, v = 0;
        if (b & 0xF0u) { m &= 0x0Fu; v |= (uint8_t)((b & 0xF0u) | spr_or_hi); }
        if (b & 0x0Fu) { m &= 0xF0u; v |= (uint8_t)((b & 0x0Fu) | spr_pal_or); }
        spr_msk[tb] = m;
        spr_val[tb] = v;
        spr_swp_msk[tb] = (uint8_t)((m << 4) | (m >> 4));
        spr_swp_val[tb] = (uint8_t)((v << 4) | (v >> 4));
    }
}

static void apply_palette(void) {
    uint16_t base = (uint16_t)fade_level * 16u;
    uint8_t i, bg_hi = 0, new_or;
    for (i = 8; i < 16; ++i)
        if (maco_bg_fade[base + i]) { bg_hi = 1; break; }
    new_or = bg_hi ? 0u : 8u;
    if (new_or != spr_pal_or || !spr_msk[0]) {
        spr_pal_or = new_or;
        spr_or_hi = (uint8_t)(spr_pal_or << 4);
        spr_or_both = (uint8_t)(spr_or_hi | spr_pal_or);
        build_spr_lut();
    }
    for (i = 0; i < 16; ++i) {
        uint16_t c = maco_bg_fade[base + i];
        if (!bg_hi && i >= 8) c = maco_spr_fade[base + (i - 8)];
        MIKEY.palette[i] = (uint8_t)((c >> 4) & 0x0Fu);
        MIKEY.palette[16 + i] = (uint8_t)(((c & 0x0Fu) << 4) | ((c >> 8) & 0x0Fu));
    }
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

static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;

static void mikey_tone(uint8_t ch, uint16_t period) {
    volatile uint8_t *c = (volatile uint8_t *)(0xFD20u + (uint16_t)ch * 8u);
    if (!period) {
        c[0] = 0;
        c[5] = 0;
        return;
    }
    c[5] = 0;                                  /* stop the polynomial counter */
    c[4] = (uint8_t)(period > 255 ? 255 : period); /* backup / pitch */
    c[6] = (uint8_t)(period > 255 ? 255 : period); /* initial counter */
    c[3] = 0x05;                               /* shift register low bits */
    c[7] = 0x00;                               /* counter high byte */
    c[1] = 0x24;                               /* feedback taps > 0 */
    c[0] = 0x40;                               /* signed volume */
    c[5] = 0x1C;                               /* reload + count + 16us prescaler */
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    mikey_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; mikey_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; mikey_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    mikey_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        mikey_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; mikey_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; mikey_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    sprite_count = prev_sprite_count = 0;
    text_force = 1;
    for (i = 0; i < SCREEN_BYTES; ++i) FB[i] = 0;
    MIKEY.scrbase = (unsigned char *)MACO_SCREEN_ADDR;
    MIKEY.timer0.reload = 158;             /* 159 us/line -> 60 Hz */
    MIKEY.timer0.control = 0x18;           /* reload + count + 1 us clock */
    MIKEY.timer2.reload = 104;             /* 105 lines/frame */
    MIKEY.timer2.control = 0x1F;           /* reload + count + linked to HBL */
    MIKEY.pkbkup = 0x29;                   /* 60 Hz magic P count */
    MIKEY.dispctl = 0x0D;                  /* Video DMA, 4bpp, colour. */
    MIKEY.mstereo = 0x00;                  /* all four channels, both sides */
    MIKEY.panning = 0x00;
    SUZY.suzybusen = 1;                    /* enable Suzy hardware sprite bus */
    SUZY.sprinit = 0x00;
    SUZY.sprsys = NO_COLLIDE;
    apply_palette();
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
    sprites[sprite_count].ex = 0;
    sprite_count++;
}

static void render_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, base, q, row, r0, r1, fast_mode, tb, sv;
    int16_t sx, sy, qsx, qsy;
    const uint8_t *trow;
    uint8_t *fb_row, *dst;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    base = maco_sprite_base[slot];
    sx = x - 8;
    sy = y - 8 + FB_LEVEL_Y;
    if (sx <= -16 || sx >= FB_W || sy <= -16 || sy >= 102) return;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = (q & 2) ? 8 : 0;
        uint8_t qy = (q & 1) ? 8 : 0;
        if (flip) qx = (uint8_t)(8 - qx);
        qsx = sx + qx;
        qsy = sy + qy;
        if (qsx <= -8 || qsx >= FB_W || qsy <= -8 || qsy >= 102) continue;
        r0 = qsy < 0 ? (uint8_t)(-qsy) : 0u;
        r1 = qsy + 8 > 102 ? (uint8_t)(102 - qsy) : 8u;
        trow = maco_sprite_tiles + (uint16_t)(base + q) * 32u + ((uint16_t)r0 << 2);
        fast_mode = 0;
        if (qsx >= 0 && qsx + 8 <= FB_W) {
            if (!flip) fast_mode = (qsx & 1) ? 2 : 1;
            else fast_mode = (qsx & 1) ? 4 : 3;
        }
        if (fast_mode == 1) {
            dst = FB + row80[(uint8_t)(qsy + r0)] + ((uint8_t)qsx >> 1);
            for (row = r0; row < r1; ++row, trow += 4, dst += FB_BYTES_PER_ROW) {
                if ((tb = trow[0]) != 0) dst[0] = (uint8_t)((dst[0] & spr_msk[tb]) | spr_val[tb]);
                if ((tb = trow[1]) != 0) dst[1] = (uint8_t)((dst[1] & spr_msk[tb]) | spr_val[tb]);
                if ((tb = trow[2]) != 0) dst[2] = (uint8_t)((dst[2] & spr_msk[tb]) | spr_val[tb]);
                if ((tb = trow[3]) != 0) dst[3] = (uint8_t)((dst[3] & spr_msk[tb]) | spr_val[tb]);
            }
            continue;
        }
        if (fast_mode == 2) {
            dst = FB + row80[(uint8_t)(qsy + r0)] + ((uint8_t)qsx >> 1);
            for (row = r0; row < r1; ++row, trow += 4, dst += FB_BYTES_PER_ROW) {
                if ((tb = trow[0]) != 0) { sv = spr_swp_val[tb]; if (sv & 0x0Fu) dst[0] = (uint8_t)((dst[0] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[1] = (uint8_t)((dst[1] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[1]) != 0) { sv = spr_swp_val[tb]; if (sv & 0x0Fu) dst[1] = (uint8_t)((dst[1] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[2] = (uint8_t)((dst[2] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[2]) != 0) { sv = spr_swp_val[tb]; if (sv & 0x0Fu) dst[2] = (uint8_t)((dst[2] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[3] = (uint8_t)((dst[3] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[3]) != 0) { sv = spr_swp_val[tb]; if (sv & 0x0Fu) dst[3] = (uint8_t)((dst[3] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[4] = (uint8_t)((dst[4] & 0x0Fu) | (sv & 0xF0u)); }
            }
            continue;
        }
        if (fast_mode == 3) {
            dst = FB + row80[(uint8_t)(qsy + r0)] + ((uint8_t)qsx >> 1);
            for (row = r0; row < r1; ++row, trow += 4, dst += FB_BYTES_PER_ROW) {
                if ((tb = trow[3]) != 0) dst[0] = (uint8_t)((dst[0] & spr_swp_msk[tb]) | spr_swp_val[tb]);
                if ((tb = trow[2]) != 0) dst[1] = (uint8_t)((dst[1] & spr_swp_msk[tb]) | spr_swp_val[tb]);
                if ((tb = trow[1]) != 0) dst[2] = (uint8_t)((dst[2] & spr_swp_msk[tb]) | spr_swp_val[tb]);
                if ((tb = trow[0]) != 0) dst[3] = (uint8_t)((dst[3] & spr_swp_msk[tb]) | spr_swp_val[tb]);
            }
            continue;
        }
        if (fast_mode == 4) {
            dst = FB + row80[(uint8_t)(qsy + r0)] + ((uint8_t)qsx >> 1);
            for (row = r0; row < r1; ++row, trow += 4, dst += FB_BYTES_PER_ROW) {
                if ((tb = trow[3]) != 0) { sv = spr_val[tb]; if (sv & 0x0Fu) dst[0] = (uint8_t)((dst[0] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[1] = (uint8_t)((dst[1] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[2]) != 0) { sv = spr_val[tb]; if (sv & 0x0Fu) dst[1] = (uint8_t)((dst[1] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[2] = (uint8_t)((dst[2] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[1]) != 0) { sv = spr_val[tb]; if (sv & 0x0Fu) dst[2] = (uint8_t)((dst[2] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[3] = (uint8_t)((dst[3] & 0x0Fu) | (sv & 0xF0u)); }
                if ((tb = trow[0]) != 0) { sv = spr_val[tb]; if (sv & 0x0Fu) dst[3] = (uint8_t)((dst[3] & 0xF0u) | (sv & 0x0Fu)); if (sv & 0xF0u) dst[4] = (uint8_t)((dst[4] & 0x0Fu) | (sv & 0xF0u)); }
            }
            continue;
        }
        for (row = r0; row < r1; ++row, trow += 4) {
            uint8_t bit;
            if (!(trow[0] | trow[1] | trow[2] | trow[3])) continue;
            fb_row = FB + row80[(uint8_t)(qsy + row)];
            for (bit = 0; bit < 8; ++bit) {
                uint8_t bx = flip ? (uint8_t)(7 - bit) : bit;
                uint8_t value;
                int16_t px;
                tb = trow[bx >> 1];
                if (!tb) continue;
                value = (uint8_t)((bx & 1) ? (tb & 15u) : (tb >> 4));
                if (!value) continue;
                value |= spr_pal_or;
                px = qsx + bit;
                if (px < 0 || px >= FB_W) continue;
                dst = fb_row + ((uint8_t)px >> 1);
                if (px & 1) *dst = (uint8_t)((*dst & 0xF0u) | value);
                else *dst = (uint8_t)((*dst & 0x0Fu) | (value << 4));
            }
        }
    }
}

static void lynx_wait_vblank(void) {
    /* Wait for MIKEY Timer 2 (VBL) to enter VBlank (count <= 2). */
    volatile uint8_t *t2 = (volatile uint8_t *)0xFD0Au;
    while (*t2 <= 2u) {}
    while (*t2 > 2u) {}
}

static void render_sprite_ex_now(uint8_t id, int16_t x, int16_t y, uint8_t flip,
                                 int16_t sx, int16_t sy, int16_t angle, uint8_t alpha);

static uint8_t sprite_erase_pad(const SpriteDraw *sp) {
    int16_t m;
    if (!sp->ex) return 8;
    m = sp->sx < 0 ? (int16_t)-sp->sx : sp->sx;
    if ((sp->sy < 0 ? (int16_t)-sp->sy : sp->sy) > m) m = sp->sy < 0 ? (int16_t)-sp->sy : sp->sy;
    m = (int16_t)((16L * m) / 100L);
    if (sp->angle) m = (int16_t)((m * 3) >> 1);
    m = (int16_t)((m >> 1) + 2);
    if (m < 8) m = 8; else if (m > 28) m = 28;
    return (uint8_t)m;
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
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
    lynx_wait_vblank();
    if (level != loaded_level || (first != loaded_col && (first < loaded_col - 1 || first > loaded_col + 1))) {
        if (level != loaded_level) loaded_level = level;
        draw_view(tiled ? first : 0);
        loaded_col = tiled ? first : 0;
        text_changed = 1;
        text_force = 1;
        redrew = 1;
        prev_sprite_count = 0;
    } else if (first != loaded_col) {
        for (i = 0; i < prev_sprite_count; ++i)
            erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y, sprite_erase_pad(&prev_sprites[i]));
        prev_sprite_count = 0;
        clear_shown_texts();
        if (first > loaded_col) {
            shift_view(1);
            write_column_from((int16_t)(first + SCREEN_COLS - 1), SCREEN_COLS - 1, 0);
        } else {
            shift_view(0);
            write_column_from(first, 0, 0);
        }
        loaded_col = first;
        text_changed = 1;
        text_force = 1;
        redrew = 1;
    }
    if (!redrew) {
        for (i = 0; i < prev_sprite_count; ++i)
            erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y, sprite_erase_pad(&prev_sprites[i]));
    }
    for (i = 0; i < sprite_count; ++i) {
        if (sprites[i].ex) {
            render_sprite_ex_now(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip,
                                 sprites[i].sx, sprites[i].sy, sprites[i].angle, sprites[i].alpha);
        } else {
            render_sprite(sprites[i].graph, sprites[i].x, sprites[i].y, sprites[i].flip);
        }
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
        uint8_t v = SUZY.joystick, next = 0;
        if (v & JOYPAD_LEFT) next |= 1;
        if (v & JOYPAD_RIGHT) next |= 2;
        if (v & JOYPAD_UP) next |= 4;
        if (v & JOYPAD_DOWN) next |= 8;
        if (v & BUTTON_OUTER) next |= 16;    /* A */
        if (v & BUTTON_INNER) next |= 32;    /* B */
        if (SUZY.switches & BUTTON_PAUSE) next |= 64; /* START */
        if (v & (BUTTON_OPTION1 | BUTTON_OPTION2)) next |= 128;
        maco_pressed = next & (uint8_t)~maco_keys; maco_keys = next;
    }
}

void plat_clear_scene(void) { loaded_level = 254; prev_sprite_count = 0; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 8 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 8 && (maco_pressed & (1u << key)) != 0; }
#endif
static uint8_t suzy_lit_buf[16 * 9 + 1];
static SCB_REHV_PAL suzy_scb;

static void render_sprite_suzy_hw(uint8_t base, int16_t x, int16_t y, uint8_t flip,
                                  int16_t sx, int16_t sy) {
    uint8_t row, k, o = 0, i;
    int16_t dw = (int16_t)((16L * (sx < 0 ? -sx : sx)) / 100L);
    int16_t dh = (int16_t)((16L * (sy < 0 ? -sy : sy)) / 100L);
    if (dw < 1) dw = 1; else if (dw > 64) dw = 64;
    if (dh < 1) dh = 1; else if (dh > 64) dh = 64;
    /* Pack 16x16 4bpp sprite into Suzy literal format: [next_off=9, 8 data bytes] x 16 + 0x00. */
    for (row = 0; row < 16; ++row) {
        uint8_t qy = (row >= 8) ? 1u : 0u;
        uint8_t ry = (uint8_t)((row & 7u) << 2);
        const uint8_t *tL = maco_sprite_tiles + (uint16_t)(base + qy) * 32u + ry;
        const uint8_t *tR = maco_sprite_tiles + (uint16_t)(base + 2u + qy) * 32u + ry;
        suzy_lit_buf[o++] = 9u;
        for (k = 0; k < 4; ++k) suzy_lit_buf[o++] = tL[k];
        for (k = 0; k < 4; ++k) suzy_lit_buf[o++] = tR[k];
    }
    suzy_lit_buf[o] = 0u;
    suzy_scb.sprctl0 = (uint8_t)(BPP_4 | TYPE_NORMAL |
                                 ((flip & 1u) ? HFLIP : 0u) |
                                 ((flip & 2u) ? VFLIP : 0u));
    suzy_scb.sprctl1 = (uint8_t)(LITERAL | REHV);
    suzy_scb.sprcoll = NO_COLLIDE;
    suzy_scb.next = 0;
    suzy_scb.data = suzy_lit_buf;
    suzy_scb.hpos = (signed int)((flip & 1u) ? (x + (dw >> 1) - 1) : (x - (dw >> 1)));
    suzy_scb.vpos = (signed int)((flip & 2u) ? (y + (dh >> 1) + FB_LEVEL_Y - 1) : (y - (dh >> 1) + FB_LEVEL_Y));
    suzy_scb.hsize = (unsigned int)(((uint32_t)(sx < 0 ? -sx : sx) * 256u) / 100u);
    suzy_scb.vsize = (unsigned int)(((uint32_t)(sy < 0 ? -sy : sy) * 256u) / 100u);
    for (i = 0; i < 8; ++i) {
        uint8_t lo = (uint8_t)(i ? ((i << 1) | spr_pal_or) : 0u);
        uint8_t hi = (uint8_t)(((i << 1) + 1u) | spr_pal_or);
        suzy_scb.penpal[i] = (uint8_t)((lo << 4) | hi);
    }
    SUZY.sprsys = NO_COLLIDE;
    SUZY.hoff = 0;
    SUZY.voff = 0;
    SUZY.sprbase = (unsigned char *)MACO_SCREEN_ADDR;
    SUZY.scbnext = (unsigned char *)&suzy_scb;
    SUZY.sprgo = SPRITE_GO;
    while (SUZY.sprsys & SPRITEWORKING) {}
}

static void render_sprite_ex_now(uint8_t id, int16_t x, int16_t y, uint8_t flip,
                                 int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    static const int8_t sin32[32] = {
        0,12,24,36,45,53,59,63,64,63,59,53,45,36,24,12,
        0,-12,-24,-36,-45,-53,-59,-63,-64,-63,-59,-53,-45,-36,-24,-12
    };
    uint8_t slot, base;
    int16_t dw, dh, dx, dy, px, py, cs, sn, aidx;
    if (alpha == 0) return;
    if (id > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[id]) == 0xFF) return;
    base = maco_sprite_base[slot];
    if ((angle % 360) == 0) {
        render_sprite_suzy_hw(base, x, y, flip, sx, sy);
        return;
    }
    dw = (int16_t)((16L * (sx < 0 ? -sx : sx)) / 100L);
    dh = (int16_t)((16L * (sy < 0 ? -sy : sy)) / 100L);
    if (dw < 1) dw = 1; else if (dw > 48) dw = 48;
    if (dh < 1) dh = 1; else if (dh > 48) dh = 48;
    aidx = (int16_t)(((angle % 360) + 360) % 360);
    aidx = (int16_t)((aidx * 32) / 360) & 31;
    sn = sin32[aidx];
    cs = sin32[(aidx + 8) & 31];
    dx = (int16_t)(x - (dw >> 1));
    dy = (int16_t)(y - (dh >> 1) + FB_LEVEL_Y);
    for (py = 0; py < dh; ++py) {
        int16_t sy_p = (int16_t)(dy + py);
        int16_t ry = (int16_t)(py - (dh >> 1));
        if (sy_p < 0 || sy_p >= 102) continue;
        for (px = 0; px < dw; ++px) {
            int16_t sx_p = (int16_t)(dx + px);
            int16_t rx, src_x, src_y;
            uint8_t q, byte, val;
            uint8_t *p;
            if (sx_p < 0 || sx_p >= FB_W) continue;
            rx = (int16_t)(px - (dw >> 1));
            if (aidx) {
                int16_t ux = (int16_t)((rx * cs + ry * sn) >> 6);
                int16_t uy = (int16_t)((-rx * sn + ry * cs) >> 6);
                src_x = (int16_t)(((ux + (dw >> 1)) * 16) / dw);
                src_y = (int16_t)(((uy + (dh >> 1)) * 16) / dh);
                if ((uint16_t)src_x >= 16u || (uint16_t)src_y >= 16u) continue;
            } else {
                src_x = (int16_t)((px * 16) / dw);
                src_y = (int16_t)((py * 16) / dh);
            }
            if (flip & 1) src_x = (int16_t)(15 - src_x);
            if (flip & 2) src_y = (int16_t)(15 - src_y);
            q = (uint8_t)(((src_x >= 8) ? 2u : 0u) | ((src_y >= 8) ? 1u : 0u));
            byte = maco_sprite_tiles[(uint16_t)(base + q) * 32u + ((uint16_t)(src_y & 7) << 2) + ((uint8_t)(src_x & 7) >> 1)];
            val = (uint8_t)((src_x & 1) ? (byte & 0x0Fu) : (byte >> 4));
            if (!val) continue;
            val |= spr_pal_or;
            p = FB + row80[sy_p] + ((uint8_t)sx_p >> 1);
            if (sx_p & 1) *p = (uint8_t)((*p & 0xF0u) | val);
            else *p = (uint8_t)((*p & 0x0Fu) | (uint8_t)(val << 4));
        }
    }
}
void maco_lynx_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                              int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    if (alpha == 0 || sprite_count >= 8) return;
    if (sx == 0) sx = 100;
    if (sy == 0) sy = 100;
    if (sx == 100 && sy == 100 && (angle % 360) == 0) {
        plat_draw_sprite((uint8_t)id, x, y, flip);
        return;
    }
    sprites[sprite_count].graph = (uint8_t)id;
    sprites[sprite_count].x = x;
    sprites[sprite_count].y = y;
    sprites[sprite_count].flip = flip;
    sprites[sprite_count].sx = sx;
    sprites[sprite_count].sy = sy;
    sprites[sprite_count].angle = angle;
    sprites[sprite_count].alpha = alpha;
    sprites[sprite_count].ex = 1;
    sprite_count++;
}
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

#ifdef __CC65__
#pragma static-locals(pop)
#endif

void main(void) { maco_run(); }

