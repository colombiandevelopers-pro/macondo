/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* BBC Micro Model B: Mode 5 (160x256, four colours), software bitmap blits,
 * SN76489 tones and direct keyboard-matrix input. Code/data live below $5800;
 * the Mode 5 screen occupies $5800-$7FFF.
 */
#include <stdint.h>
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#define SCREEN_COLS 20
#define SCREEN_ROWS 32
#define LEVEL_ROW0 0
#define LEVEL_ROWS MACO_COL_ROWS
#define SCREEN ((uint8_t *)0x5800u)

#ifdef __CC65__
#pragma static-locals(push, on)
#endif
#define SOUND_DATA (*(volatile uint8_t *)0xFE4Fu)
#define SOUND_CTRL (*(volatile uint8_t *)0xFE40u)
#define VIA_DDRA   (*(volatile uint8_t *)0xFE43u)

extern void bbc_init_video(void);
extern void bbc_wait_vsync(void);
extern void __fastcall__ bbc_oswrch(uint8_t c);
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
extern void bbc_load_spill_files(void);
#endif

#define maps maco_level_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
typedef struct { uint8_t graph, flip; int16_t x, y; } SpriteDraw;
#define MAX_TEXTS 6
#define MAX_SPRITES 7
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;
static SpriteDraw sprites[MAX_SPRITES], prev_sprites[MAX_SPRITES];
static uint8_t sprite_count, prev_sprite_count;

static const uint16_t row320[32] = {
    0, 320, 640, 960, 1280, 1600, 1920, 2240,
    2560, 2880, 3200, 3520, 3840, 4160, 4480, 4800,
    5120, 5440, 5760, 6080, 6400, 6720, 7040, 7360,
    7680, 8000, 8320, 8640, 8960, 9280, 9600, 9920
};

static void put_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    volatile uint8_t *dst;
    uint8_t y;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    src = MACO_BG_TILES + (uint16_t)tile * MACO_BG_TILE_BYTES;
    dst = SCREEN + row320[row] + ((uint16_t)col << 4);
    for (y = 0; y < 8; ++y) {
        dst[y] = src[0];
        dst[y + 8] = src[1];
        src += 2;
    }
}

#define WORLD_ROW0 (MACO_CAM_Y / 8)

static uint8_t map_meta(uint8_t level, uint16_t index) {
    const uint8_t *m = maps[level < MACO_MAP_COUNT ? level : 0];
    uint8_t b = m[index >> 1];
    return (uint8_t)((index & 1u) ? (b >> 4) : (b & 15u));
}

static uint8_t world_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)(WORLD_ROW0 + row);
    uint8_t meta = map_meta(level, (uint16_t)(row40[wr >> 1] + (uint8_t)(wc >> 1)));
    return maco_meta_tile[meta * 4 + ((wr & 1) * 2) + (uint8_t)(wc & 1)];
}

static void write_column_from(int16_t wc, uint8_t screen_col, uint8_t first_row) {
    uint8_t row;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = first_row; row < LEVEL_ROWS; ++row) put_tile(screen_col, LEVEL_ROW0 + row, 0);
        return;
    }
    for (row = first_row; row < LEVEL_ROWS; ++row)
        put_tile(screen_col, LEVEL_ROW0 + row, world_tile(loaded_level, wc, row));
}

static void write_column(int16_t wc, uint8_t screen_col) {
    write_column_from(wc, screen_col, 0);
}

uint8_t bbc_shift_left;
extern void bbc_shift_frame(void);

static void shift_view(uint8_t left) {
    bbc_shift_left = left;
    bbc_shift_frame();
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < SCREEN_COLS; ++col) write_column(first + col, col);
    loaded_col = first;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == MAX_TEXTS) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == MAX_TEXTS) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void restore_tile(uint8_t col, uint8_t row) {
    if (col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    if (loaded_level != 0xFF && row >= LEVEL_ROW0 && row < LEVEL_ROW0 + LEVEL_ROWS) {
        int16_t wc = loaded_col + col;
        if (wc >= 0 && wc < 80) {
            put_tile(col, row, world_tile(loaded_level, wc, (uint8_t)(row - LEVEL_ROW0)));
            return;
        }
    }
    put_tile(col, row, 0);
}

#if defined(__CC65__) && defined(MACONDO_DISC_EXTERNAL_ASSETS)
#pragma code-name(push, "EXTCODE")
#endif
static void erase_sprite_box(int16_t x, int16_t y) {
    int16_t x0 = x - 8, y0 = y - 8;
    int16_t x1 = x + 7, y1 = y + 7;
    uint8_t c, r, c0, c1, r0, r1;
    if (x1 < 0 || y1 < 0 || x0 >= 160 || y0 >= 256) return;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 >= 160) x1 = 159;
    if (y1 >= 256) y1 = 255;
    c0 = (uint8_t)(x0 >> 3); c1 = (uint8_t)(x1 >> 3);
    r0 = (uint8_t)(y0 >> 3); r1 = (uint8_t)(y1 >> 3);
    for (r = r0; r <= r1; ++r)
        for (c = c0; c <= c1; ++c)
            restore_tile(c, r);
}
#if defined(__CC65__) && defined(MACONDO_DISC_EXTERNAL_ASSETS)
#pragma code-name(pop)
#endif

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        if (row >= SCREEN_ROWS) continue;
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
            put_tile(col, row, maco_font_tile[c - MACO_FONT_FIRST]);
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < SCREEN_COLS) restore_tile(col++, row);
    }
    shown_count = text_count;
}

static const uint8_t bbc_fade_ink[9][4] = {
    {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0}, {0, 0, 0, 0},
    {0, 4, 4, 4}, {0, 4, 4, 6}, {0, 4, 6, 6}, {0, 4, 6, 7}, {0, 4, 6, 7},
};

static void apply_fade(void) {
    uint8_t pen;
    uint8_t level = fade_level > 8 ? 8 : fade_level;
    for (pen = 0; pen < 4; ++pen) {
        uint8_t colour = bbc_fade_ink[level][pen];
        bbc_oswrch(19);
        bbc_oswrch(pen);
        bbc_oswrch(colour);
        bbc_oswrch(0);
        bbc_oswrch(0);
        bbc_oswrch(0);
    }
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_fade();
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void sn_write(uint8_t value) {
    VIA_DDRA = 0xFF;
    SOUND_DATA = value;
    SOUND_CTRL = 0;
    SOUND_CTRL = 8;
}
static void sn_tone(uint8_t ch, uint16_t period) {
    sn_write((uint8_t)(0x80 | (ch << 5) | (period & 0x0F)));
    sn_write((uint8_t)((period >> 4) & 0x3F));
    sn_write((uint8_t)(0x90 | (ch << 5) | (period ? 0 : 15)));
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    sn_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; sn_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; sn_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    sn_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        sn_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; sn_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; sn_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

static uint8_t bbc_key(uint8_t ikn) {
    uint8_t value;
    VIA_DDRA = 0x7F;
    SOUND_CTRL = 3;
    *(volatile uint8_t *)0xFE4F = ikn;
    value = *(volatile uint8_t *)0xFE4F;
    SOUND_CTRL = 0x0B;
    return (uint8_t)((value & 0x80) ? 1 : 0);
}

void plat_init(void) {
    uint16_t i;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    bbc_load_spill_files();
#endif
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
    bbc_init_video();
    for (i = 0; i < 10240; ++i) SCREEN[i] = 0;
    apply_fade();
    VIA_DDRA = 0xFF;
    SOUND_CTRL = 0x0B;
    sn_write(0x9F);                       /* silence channel 0 */
    sn_write(0xBF);                       /* silence channel 1 */
    sn_write(0xFF);                       /* silence channel 2 */
    sn_write(0xDF);                       /* silence noise */
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[map_meta(level, (uint16_t)(row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)))];
}

void plat_begin_frame(void) { text_count = 0; sprite_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_count >= MAX_SPRITES) return;
    sprites[sprite_count].graph = graph;
    sprites[sprite_count].x = x;
    sprites[sprite_count].y = y;
    sprites[sprite_count].flip = flip;
    sprite_count++;
}

#if defined(__CC65__) && defined(MACONDO_DISC_EXTERNAL_ASSETS)
#pragma code-name(push, "EXTCODE")
#endif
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
            volatile uint8_t *row_base;
            const uint8_t *trow = tile + ((uint16_t)yb << 1);
            if (py < 0 || py >= 256 || (!trow[0] && !trow[1])) continue;
            row_base = SCREEN + row320[(uint8_t)(py >> 3)] + (uint8_t)(py & 7);
            for (srcx = 0; srcx < 8; ++srcx) {
                uint8_t bx = flip ? (uint8_t)(7 - srcx) : srcx;
                uint8_t tbyte = trow[bx >> 2];
                if (!tbyte) {
                    if (!flip) srcx |= 3;
                    continue;
                }
                {
                    uint8_t sbit = (uint8_t)(3 - (bx & 3));
                    uint8_t lo = (uint8_t)((tbyte >> sbit) & 1);
                    uint8_t hi = (uint8_t)((tbyte >> (sbit + 4)) & 1);
                    int16_t px = sx + qx + srcx;
                    if ((!lo && !hi) || px < 0 || px >= 160) continue;
                    {
                        volatile uint8_t *dst = row_base + ((uint16_t)(px >> 2) << 3);
                        uint8_t xb = (uint8_t)(3 - (px & 3));
                        uint8_t mask = (uint8_t)((1u << xb) | (1u << (xb + 4)));
                        *dst = (uint8_t)((*dst & ~mask) | (lo << xb) | (hi << (xb + 4)));
                    }
                }
            }
        }
    }
}
#if defined(__CC65__) && defined(MACONDO_DISC_EXTERNAL_ASSETS)
#pragma code-name(pop)
#endif

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next, redrew = 0;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    bbc_wait_vsync();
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
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    next = 0;
    if (bbc_key(0x19)) next |= 1;   /* cursor left */
    if (bbc_key(0x79)) next |= 2;   /* cursor right */
    if (bbc_key(0x39)) next |= 4;   /* cursor up */
    if (bbc_key(0x29)) next |= 8;   /* cursor down */
    if (bbc_key(0x62) || bbc_key(0x61)) next |= 16 | 32 | 64;  /* space / Z */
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
