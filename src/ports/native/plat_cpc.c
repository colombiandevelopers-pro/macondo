/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Amstrad CPC 464/6128: Mode 1 (320x200, four inks), software bitmap blits,
 * AY-3-8912 tones and K1 joystick/keyboard input. The screen uses the normal
 * $C000 base; the CRT places code/data in low RAM.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#define SCREEN_COLS 40
#define SCREEN_ROWS 25
#define LEVEL_ROWS MACO_COL_ROWS
#define SCREEN ((volatile uint8_t *)0xC000u)

static const uint8_t *const maps[2] = {maco_map_0, maco_map_1};
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;
static uint16_t tone_a, tone_b;
static uint8_t psg_reg, psg_val, psg_line, psg_result;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[12], shown[12];
static uint8_t text_count, shown_count;

/* Firmware ink mapping for the four asset-pipeline pens. */
static const uint8_t cpc_ink[4] = {0, 1, 9, 13};
/* A coarse fade table: each logical pen reaches black at level 0. */
static const uint8_t cpc_fade_ink[9][4] = {
    {0, 0, 0, 0},
    {0, 0, 0, 0},
    {0, 0, 0, 0},
    {0, 0, 0, 0},
    {0, 1, 1, 1},
    {0, 1, 1, 9},
    {0, 1, 9, 9},
    {0, 1, 9, 13},
    {0, 1, 9, 13},
};

static void psg_write(uint8_t reg, uint8_t value) {
    psg_reg = reg; psg_val = value;
    __asm
        ld bc, #0xf782
        out (c), c
        ld a, (_psg_reg)
        ld c, a
        ld b, #0xf4
        out (c), c
        ld bc, #0xf6c0
        out (c), c
        ld bc, #0xf600
        out (c), c
        ld a, (_psg_val)
        ld c, a
        ld b, #0xf4
        out (c), c
        ld bc, #0xf680
        out (c), c
        ld bc, #0xf600
        out (c), c
    __endasm;
}

static uint8_t cpc_scan(uint8_t line) {
    psg_line = (uint8_t)(0x40 | (line & 0x0F));
    __asm
        ld bc, #0xf782
        out (c), c
        ld bc, #0xf40e
        out (c), c
        ld bc, #0xf6c0
        out (c), c
        ld bc, #0xf600
        out (c), c
        ld bc, #0xf792
        out (c), c
        ld a, (_psg_line)
        ld c, a
        ld b, #0xf6
        out (c), c
        ld b, #0xf4
        in a, (c)
        ld (_psg_result), a
        ld bc, #0xf782
        out (c), c
        ld bc, #0xf600
        out (c), c
    __endasm;
    return psg_result;
}

static void cpc_set_ink(uint8_t pen, uint8_t colour) {
    psg_reg = pen; psg_val = colour;
    __asm
        ld a, (_psg_reg)
        ld a, (_psg_val)
        ld b, a
        ld c, b
        ld a, (_psg_reg)
        call 0xbc32
    __endasm;
}

static uint8_t cpc_set_mode(uint8_t mode) {
    psg_val = mode;
    __asm
        ld a, (_psg_val)
        call 0xbc0e
    __endasm;
    return 0;
}

static void apply_fade(void) {
    uint8_t i;
    uint8_t level = fade_level > 8 ? 8 : fade_level;
    for (i = 0; i < 4; ++i) cpc_set_ink(i, cpc_fade_ink[level][i]);
}

static volatile uint8_t *pixel_addr(uint8_t col, uint8_t row, uint8_t y) {
    return SCREEN + (uint16_t)(row * 8u + y) * 80u + (uint16_t)col * 2u;
}

static void put_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    volatile uint8_t *dst;
    uint8_t y;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    src = MACO_BG_TILES + (uint16_t)tile * MACO_BG_TILE_BYTES;
    dst = pixel_addr(col, row, 0);
    for (y = 0; y < 8; ++y) {
        dst[0] = src[0];
        dst[1] = src[1];
        src += 2;
        dst += 80;
    }
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    uint16_t offset;
    const uint8_t *tiles;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, 0);
        return;
    }
    offset = (uint16_t)wc * MACO_COL_ROWS;
    tiles = (loaded_level ? maco_col_1 : maco_col_0) + offset;
    for (row = 0; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, tiles[row]);
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < SCREEN_COLS; ++col) write_column(first + col, col);
    loaded_col = first;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 12) return;
    texts[text_count].text = text; texts[text_count].value = 0;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 0;
    text_count++;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 12) return;
    texts[text_count].text = 0; texts[text_count].value = value;
    texts[text_count].x = x; texts[text_count].y = y; texts[text_count].is_int = 1;
    text_count++;
}

static void draw_texts(void) {
    uint8_t i;
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x / 8);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y / 8);
        char digits[7];
        const char *s = t->text;
        if (row >= SCREEN_ROWS) { shown[i] = *t; continue; }
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 6;
            digits[6] = 0;
            do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
            if (t->value < 0) digits[--n] = '-';
            s = &digits[n];
        }
        while (s && *s && col < SCREEN_COLS) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            col++;
        }
        shown[i] = texts[i];
    }
    shown_count = text_count;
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

static void ay_tone(uint8_t ch, uint16_t period) {
    if (ch == 0) {
        tone_a = period;
        psg_write(0, (uint8_t)(period & 0xFF));
        psg_write(1, (uint8_t)(period >> 8));
        psg_write(8, (uint8_t)(period ? 15 : 0));
    } else {
        tone_b = period;
        psg_write(2, (uint8_t)(period & 0xFF));
        psg_write(3, (uint8_t)(period >> 8));
        psg_write(9, (uint8_t)(period ? 15 : 0));
    }
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    ay_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; ay_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; ay_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    ay_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        ay_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; ay_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; ay_tone(1, maco_sfx_period[sfx_pos]); }
    }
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
    text_force = 1;
    music_on = sfx_on = 0;
    tone_a = tone_b = 0;
    cpc_set_mode(1);
    for (i = 0; i < 16 * 1024; ++i) SCREEN[i] = 0;
    psg_write(7, 0x38);                    /* tone A/B/C, no noise */
    psg_write(8, 0);
    psg_write(9, 0);
    psg_write(10, 0);
    apply_fade();
    __asm ei __endasm;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level & 1][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) { text_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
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
        for (yb = 0; yb < 8; ++yb) {
            int16_t py = sy + qy + yb;
            if (py < 0 || py >= 200) continue;
            for (srcx = 0; srcx < 8; ++srcx) {
                uint8_t bit = flip ? (uint8_t)(7 - srcx) : srcx;
                uint8_t value, byte;
                int16_t px = sx + qx + srcx;
                uint8_t within = (uint8_t)(bit & 3);
                if (px < 0 || px >= 320) continue;
                byte = tile[yb * 2 + (bit >> 2)];
                value = (uint8_t)(((byte >> within) & 1) | (((byte >> (within + 4)) & 1) << 1));
                if (!value) continue;
                {
                    uint8_t row = (uint8_t)(py >> 3);
                    uint8_t col = (uint8_t)(px >> 3);
                    volatile uint8_t *dst = pixel_addr(col, row, (uint8_t)(py & 7));
                    uint8_t shift = (uint8_t)(6 - (px & 3) * 2);
                    dst[(px & 7) >> 2] = (uint8_t)((dst[(px & 7) >> 2] & ~(3u << shift)) |
                                                    ((value << shift) & (3u << shift)));
                }
            }
        }
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; }
        if (!tiled) draw_view(0);
        else if (loaded_col < 0) draw_view(first);
        else if (first == loaded_col + 1) { write_column(first + SCREEN_COLS - 1, SCREEN_COLS - 1); loaded_col = first; }
        else if (first == loaded_col - 1) { write_column(first, 0); loaded_col = first; }
        else draw_view(first);
    }
    if (text_changed) { draw_texts(); text_force = 0; }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    __asm halt __endasm;
    {
        uint8_t k = cpc_scan(9);
        next = 0;
        if (!(k & 0x04)) next |= 1;
        if (!(k & 0x08)) next |= 2;
        if (!(k & 0x01)) next |= 4;
        if (!(k & 0x02)) next |= 8;
        if (!(k & 0x10) || !(cpc_scan(5) & 0x80)) next |= 16 | 32;
    }
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) { loaded_level = 254; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

void main(void) { maco_run(); }
