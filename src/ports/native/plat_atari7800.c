/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Atari 7800: Maria 160A direct-mode window backed by a 160x64 RAM bitmap.
 * The small window keeps the framebuffer, display lists and C runtime inside
 * the console's 4 KiB RAM. Tiles and sprites are software-blitted; TIA audio
 * and the standard two-button joystick are used.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#define SCREEN_COLS 20
#define SCREEN_ROWS 8
#define LEVEL_ROWS MACO_COL_ROWS
#define FB1_ADDR 0x1800u
#define FB2_ADDR 0x2200u
#define FB1_SIZE 2048u
#define FB2_SIZE 640u
/* 5 top blank (16L) + 6 active (8L) + 16 active (1L) + 8 bottom blank (16L) = 35 zones */
#define DLL_ZONES 35u
#define DLL_BYTES (DLL_ZONES * 3u)

#define MARIA_BACKGRND (*(volatile uint8_t *)0x20u)
#define MARIA_P0C1     (*(volatile uint8_t *)0x21u)
#define MARIA_P0C2     (*(volatile uint8_t *)0x22u)
#define MARIA_P0C3     (*(volatile uint8_t *)0x23u)
#define MARIA_MSTAT    (*(volatile uint8_t *)0x28u)
#define MARIA_DPPH     (*(volatile uint8_t *)0x2Cu)
#define MARIA_DPPL     (*(volatile uint8_t *)0x30u)
#define MARIA_OFFSET   (*(volatile uint8_t *)0x38u)
#define MARIA_CTRL     (*(volatile uint8_t *)0x3Cu)
#define PIA_SWCHA      (*(volatile uint8_t *)0x280u)
#define TIA_INPT4      (*(volatile uint8_t *)0x0Cu)
#define TIA_AUDC0      (*(volatile uint8_t *)0x15u)
#define TIA_AUDC1      (*(volatile uint8_t *)0x16u)
#define TIA_AUDF0      (*(volatile uint8_t *)0x17u)
#define TIA_AUDF1      (*(volatile uint8_t *)0x18u)
#define TIA_AUDV0      (*(volatile uint8_t *)0x19u)
#define TIA_AUDV1      (*(volatile uint8_t *)0x1Au)

#pragma bss-name(push, "FB1")
static uint8_t fb1[FB1_SIZE];
#pragma bss-name(pop)
#pragma bss-name(push, "FB2")
static uint8_t fb2[FB2_SIZE];
#pragma bss-name(pop)

/* Constant Maria 160A direct-mode Display Lists in ROM (0 bytes RAM).
 * Each zone draws two 20-byte (80px) strips using 5-byte extended headers
 * (WM=0 -> 160A 2bpp, IND=0 -> direct, width=-20 -> 12, palette 0). */
#define DL_STRIP(addr) \
    (uint8_t)((addr) & 0xFFu), 0x40u, (uint8_t)((addr) >> 8), 12u, 0u, \
    (uint8_t)(((addr) + 20u) & 0xFFu), 0x40u, (uint8_t)(((addr) + 20u) >> 8), 12u, 80u, \
    0u, 0u

static const uint8_t dl_empty[2] = {0, 0};
static const uint8_t dl_z8[6 * 12] = {
    DL_STRIP(FB1_ADDR + 0u),   DL_STRIP(FB1_ADDR + 40u),
    DL_STRIP(FB1_ADDR + 80u),  DL_STRIP(FB1_ADDR + 120u),
    DL_STRIP(FB1_ADDR + 160u), DL_STRIP(FB1_ADDR + 200u)
};
static const uint8_t dl_z1[16 * 12] = {
    DL_STRIP(FB2_ADDR + 0u),   DL_STRIP(FB2_ADDR + 40u),
    DL_STRIP(FB2_ADDR + 80u),  DL_STRIP(FB2_ADDR + 120u),
    DL_STRIP(FB2_ADDR + 160u), DL_STRIP(FB2_ADDR + 200u),
    DL_STRIP(FB2_ADDR + 240u), DL_STRIP(FB2_ADDR + 280u),
    DL_STRIP(FB2_ADDR + 320u), DL_STRIP(FB2_ADDR + 360u),
    DL_STRIP(FB2_ADDR + 400u), DL_STRIP(FB2_ADDR + 440u),
    DL_STRIP(FB2_ADDR + 480u), DL_STRIP(FB2_ADDR + 520u),
    DL_STRIP(FB2_ADDR + 560u), DL_STRIP(FB2_ADDR + 600u)
};
static uint8_t dll[DLL_BYTES];

#define maps maco_level_maps
static const uint16_t row40[16] = {
    0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560, 600
};
static uint8_t compact_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)((30 - MACO_COL_ROWS) + row);
    uint8_t meta = maps[level < MACO_MAP_COUNT ? level : 0][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
}
static const uint8_t pix_shift[4] = {6, 4, 2, 0};
static const uint8_t pix_mask[4] = {0x3Fu, 0xCFu, 0xF3u, 0xFCu};
static const uint8_t palette_native[4] = {0x00, 0x9E, 0xCE, 0x0E};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, len; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
static Text texts[10], shown[10];
static uint8_t text_count, shown_count;
static SpriteDraw sprites[8], prev_sprites[8];
static uint8_t sprite_count, prev_sprite_count;

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

/* Map scanline py (0..63) to its 40-byte framebuffer row without multiplies.
 * Rows 0..47 live page-strided in fb1 ($1800..$1FFF) for 8-line Maria zones
 * (offset 7 down to 0); rows 48..63 live linearly in fb2 ($2200..$247F). */
static uint8_t *fb_row(uint8_t py) {
    if (py < 48u) {
        return fb1 + ((uint16_t)(7u - (py & 7u)) << 8) + row40[py >> 3];
    }
    return fb2 + row40[py - 48u];
}

static uint8_t fade_native(uint8_t native) {
    uint8_t luma = (uint8_t)((native & 0x0F) * fade_level / 8);
    return (uint8_t)((native & 0xF0) | luma);
}

static void apply_palette(void) {
    MARIA_BACKGRND = fade_native(palette_native[0]);
    MARIA_P0C1 = fade_native(palette_native[1]);
    MARIA_P0C2 = fade_native(palette_native[2]);
    MARIA_P0C3 = fade_native(palette_native[3]);
}

static void put_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    uint8_t y;
    uint16_t col2;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    src = MACO_BG_TILES + (uint16_t)tile * MACO_BG_TILE_BYTES;
    col2 = (uint16_t)col << 1;
    if (row < 6u) {
        uint16_t base = row40[row] + col2;
        for (y = 0; y < 8u; ++y) {
            uint8_t *dst = fb1 + ((uint16_t)(7u - y) << 8) + base;
            dst[0] = src[0];
            dst[1] = src[1];
            src += 2;
        }
    } else {
        uint8_t *dst = fb2 + row40[(uint8_t)((row - 6u) << 3)] + col2;
        for (y = 0; y < 8u; ++y) {
            dst[0] = src[0];
            dst[1] = src[1];
            src += 2;
            dst += 40;
        }
    }
}

static void write_column_from(int16_t wc, uint8_t screen_col, uint8_t first_row) {
    uint8_t row;
    uint16_t offset;
    const uint8_t *tiles;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = first_row; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, 0);
        return;
    }
    for (row = first_row; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, compact_tile(loaded_level, wc, row));
    (void)offset; (void)tiles;
}

static void write_column(int16_t wc, uint8_t screen_col) {
    write_column_from(wc, screen_col, 0);
}

static void shift_view(uint8_t left) {
    uint8_t py;
    for (py = 8; py < SCREEN_ROWS * 8; ++py) {
        uint8_t *r = fb_row(py);
        if (left) {
            uint8_t i;
            for (i = 0; i < 38; ++i) r[i] = r[i + 2];
        } else {
            uint8_t i = 39;
            do { r[i] = r[i - 2]; --i; } while (i >= 2);
        }
    }
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < SCREEN_COLS; ++col) write_column(first + col, col);
    loaded_col = first;
}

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

static void restore_tile(uint8_t col, uint8_t row) {
    if (col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    if (loaded_level != 0xFF && row < LEVEL_ROWS) {
        int16_t wc = loaded_col + col;
        if (wc >= 0 && wc < 80) {
            put_tile(col, row, compact_tile(loaded_level, wc, row));
            return;
        }
    }
    put_tile(col, row, 0);
}

static void erase_sprite_box(int16_t x, int16_t y) {
    int16_t x0 = x - 8, y0 = y - 8;
    int16_t x1 = x + 7, y1 = y + 7;
    if (x1 < 0 || y1 < 0 || x0 >= 160 || y0 >= SCREEN_ROWS * 8) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= 160) x1 = 159;
    if (y1 >= SCREEN_ROWS * 8) y1 = SCREEN_ROWS * 8 - 1;
    if (loaded_level == 0xFF) {
        uint8_t b0 = (uint8_t)(x0 >> 2), b1 = (uint8_t)(x1 >> 2);
        uint8_t py, b;
        for (py = (uint8_t)y0; py <= (uint8_t)y1; ++py) {
            uint8_t *row_ptr = fb_row(py);
            for (b = b0; b <= b1; ++b) row_ptr[b] = 0;
        }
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
    for (i = 0; i < shown_count; ++i) {
        uint8_t col = shown[i].x < 0 ? 0 : (uint8_t)(shown[i].x / 8);
        uint8_t row = shown[i].y < 0 ? 0 : (uint8_t)(shown[i].y / 8);
        uint8_t n = shown[i].len;
        if (row >= SCREEN_ROWS) continue;
        while (n-- && col < SCREEN_COLS) { restore_tile(col, row); col++; }
    }
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        uint8_t start_col = col;
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= SCREEN_ROWS) { t->len = 0; shown[i] = *t; continue; }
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
            put_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) restore_tile(col++, row);
        t->len = (uint8_t)(col - start_col);
        shown[i] = *t;
    }
    shown_count = text_count;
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

static void tia_tone(uint8_t ch, uint16_t period) {
    if (ch == 0) {
        TIA_AUDF0 = (uint8_t)(period & 0x1F);
        TIA_AUDC0 = period ? 0x04 : 0x00;
        TIA_AUDV0 = period ? 12 : 0;
    } else {
        TIA_AUDF1 = (uint8_t)(period & 0x1F);
        TIA_AUDC1 = period ? 0x04 : 0x00;
        TIA_AUDV1 = period ? 12 : 0;
    }
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    tia_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; tia_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tia_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    tia_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        tia_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; tia_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tia_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

static void add_dll(uint8_t *j, uint8_t offset, const uint8_t *list) {
    uint16_t addr = (uint16_t)list;
    dll[(*j)++] = offset;
    dll[(*j)++] = (uint8_t)(addr >> 8);
    dll[(*j)++] = (uint8_t)(addr & 0xFFu);
}

static void build_display_list(void) {
    uint8_t i, j = 0;
    for (i = 0; i < 5u; ++i) add_dll(&j, 15u, dl_empty);
    for (i = 0; i < 6u; ++i) add_dll(&j, 7u, dl_z8 + (uint16_t)i * 12u);
    for (i = 0; i < 16u; ++i) add_dll(&j, 0u, dl_z1 + (uint16_t)i * 12u);
    for (i = 0; i < 8u; ++i) add_dll(&j, 15u, dl_empty);
}

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    maco_prepare_tiles();
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    sprite_count = prev_sprite_count = 0;
    text_force = 1;
    music_on = sfx_on = 0;
    for (i = 0; i < FB1_SIZE; ++i) fb1[i] = 0;
    for (i = 0; i < FB2_SIZE; ++i) fb2[i] = 0;
    build_display_list();
    MARIA_CTRL = 0x00;
    MARIA_OFFSET = 0;
    MARIA_DPPH = (uint8_t)((uint16_t)dll >> 8);
    MARIA_DPPL = (uint8_t)((uint16_t)dll & 0xFF);
    MARIA_CTRL = 0x40;                         /* DMA on, 160A */
    TIA_AUDC0 = TIA_AUDC1 = 0;
    TIA_AUDV0 = TIA_AUDV1 = 0;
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
    sprite_count++;
}

static void render_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, q, yb, srcx;
    uint8_t base;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    base = maco_sprite_base[slot];
    sx = x - 8;
    sy = y - 8;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = (q & 2) ? 8 : 0;
        uint8_t qy = (q & 1) ? 8 : 0;
        const uint8_t *tile = MACO_SPRITE_TILES + (uint16_t)(base + q) * MACO_SPRITE_TILE_BYTES;
        if (flip) qx = (uint8_t)(8 - qx);
        for (yb = 0; yb < 8; ++yb) {
            int16_t py = sy + qy + yb;
            uint8_t *row_ptr;
            const uint8_t *trow = tile + (yb << 1);
            uint8_t b0 = trow[0], b1 = trow[1];
            if ((!b0 && !b1) || py < 0 || py >= SCREEN_ROWS * 8) continue;
            row_ptr = fb_row((uint8_t)py);
            if (!flip && !(sx & 3) && sx + qx >= 0 && sx + qx + 8 <= 160) {
                uint8_t *dst = row_ptr + ((uint8_t)(sx + qx) >> 2);
                if (b0) {
                    uint8_t m = 0;
                    if (b0 & 0xC0u) m |= 0xC0u;
                    if (b0 & 0x30u) m |= 0x30u;
                    if (b0 & 0x0Cu) m |= 0x0Cu;
                    if (b0 & 0x03u) m |= 0x03u;
                    dst[0] = (uint8_t)((dst[0] & (uint8_t)~m) | b0);
                }
                if (b1) {
                    uint8_t m = 0;
                    if (b1 & 0xC0u) m |= 0xC0u;
                    if (b1 & 0x30u) m |= 0x30u;
                    if (b1 & 0x0Cu) m |= 0x0Cu;
                    if (b1 & 0x03u) m |= 0x03u;
                    dst[1] = (uint8_t)((dst[1] & (uint8_t)~m) | b1);
                }
                continue;
            }
            for (srcx = 0; srcx < 8; ++srcx) {
                uint8_t bit = flip ? (uint8_t)(7 - srcx) : srcx;
                uint8_t tbyte = (bit & 4) ? b1 : b0;
                uint8_t value;
                int16_t px;
                uint8_t sub;
                if (!tbyte) {
                    if (!flip) srcx |= 3;
                    continue;
                }
                value = (uint8_t)((tbyte >> pix_shift[bit & 3]) & 3u);
                px = sx + qx + srcx;
                if (!value || px < 0 || px >= 160) continue;
                sub = (uint8_t)(px & 3);
                row_ptr[px >> 2] = (uint8_t)((row_ptr[px >> 2] & pix_mask[sub]) | (value << pix_shift[sub]));
            }
        }
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next, pad, redrew = 0;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    while (!(MARIA_MSTAT & 0x80)) { }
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
            erase_sprite_box(prev_sprites[i].x, prev_sprites[i].y);
        prev_sprite_count = 0;
        if (first > loaded_col) {
            shift_view(1);
            write_column_from((int16_t)(first + SCREEN_COLS - 1), SCREEN_COLS - 1, 1);
        } else {
            shift_view(0);
            write_column_from(first, 0, 1);
        }
        loaded_col = first;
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
    if (text_changed) { draw_texts(); text_force = 0; }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palette();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    while (MARIA_MSTAT & 0x80) { }
    pad = (uint8_t)~PIA_SWCHA;
    next = 0;
    if (pad & 0x01) next |= 4;
    if (pad & 0x02) next |= 8;
    if (pad & 0x04) next |= 1;
    if (pad & 0x08) next |= 2;
    if (!(TIA_INPT4 & 0x80)) next |= 16 | 32 | 64;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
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
