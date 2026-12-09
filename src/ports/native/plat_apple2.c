/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Apple II: HGR 280x192 software bitmap, one-bit speaker and keyboard input.
 * Code/data are loaded at $4000; HGR page 1 starts at $2000. No hardware
 * sprites are used: tiles and 16x16 sprites are blitted with masks.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#define SCREEN_COLS 35
#define SCREEN_ROWS 24
#define LEVEL_ROWS MACO_COL_ROWS
#define HGR ((volatile uint8_t *)0x2000u)
#define SPEAKER (*(volatile uint8_t *)0xC030u)
#define KEYBOARD (*(volatile uint8_t *)0xC000u)
#define KEYSTROBE (*(volatile uint8_t *)0xC010u)
#define VBL (*(volatile uint8_t *)0xC019u)

static const uint8_t *const maps[2] = {maco_map_0, maco_map_1};
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;
static uint8_t speaker, tone_period, tone_counter;
static uint8_t hold_left, hold_right, hold_up, hold_down, hold_fire;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[12], shown[12];
static uint8_t text_count, shown_count;

static const uint16_t hgr_row_base[24] = {
    0x0000, 0x0080, 0x0100, 0x0180, 0x0200, 0x0280, 0x0300, 0x0380,
    0x0028, 0x00A8, 0x0128, 0x01A8, 0x0228, 0x02A8, 0x0328, 0x03A8,
    0x0050, 0x00D0, 0x0150, 0x01D0, 0x0250, 0x02D0, 0x0350, 0x03D0
};

static volatile uint8_t *hgr_addr(uint8_t col, uint8_t row, uint8_t y) {
    return HGR + hgr_row_base[row] + ((uint16_t)y << 10) + col;
}

static void put_tile(uint8_t col, uint8_t row, uint8_t tile) {
    const uint8_t *src;
    volatile uint8_t *dst;
    uint8_t y;
    if (tile >= MACO_BG_TILE_COUNT || col >= SCREEN_COLS || row >= SCREEN_ROWS) return;
    src = MACO_BG_TILES + (uint16_t)tile * MACO_BG_TILE_BYTES;
    dst = HGR + hgr_row_base[row] + col;
    for (y = 0; y < 8; ++y) { *dst = src[y]; dst += 0x400u; }
}

#define WORLD_ROW0 (MACO_CAM_Y / 8)

static uint8_t world_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)(WORLD_ROW0 + row);
    uint8_t meta = maps[level & 1][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[meta * 4 + ((wr & 1) * 2) + (uint8_t)(wc & 1)];
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row) put_tile(screen_col, row, 0);
        return;
    }
    for (row = 0; row < LEVEL_ROWS; ++row)
        put_tile(screen_col, row, world_tile(loaded_level, wc, row));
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
    text_force = 1;
    loaded_level = 0xFF;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

static void set_tone(uint8_t period) {
    tone_period = period;
    if (!period) speaker = 0;
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    set_tone((uint8_t)maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; set_tone(0); }
void maco_stop_sound_effects(void) { sfx_on = 0; if (!music_on) set_tone(0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    set_tone((uint8_t)maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        set_tone((uint8_t)maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; set_tone(0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; set_tone((uint8_t)maco_sfx_period[sfx_pos]); }
    }
}

static void beeper_frame(void) {
    uint8_t n = 8;
    if (!tone_period || (!music_on && !sfx_on)) return;
    while (n--) {
        uint8_t d = tone_period >> 4;
        if (d < 4) d = 4;
        while (d--) __asm__("nop");
        speaker ^= 1;
        SPEAKER = speaker;
    }
}

static void read_keyboard(void) {
    uint8_t key = KEYBOARD;
    if (!(key & 0x80)) return;
    KEYSTROBE = 0;
    key &= 0x7F;
    if (key >= 'a' && key <= 'z') key -= 32;
    if (key == 'A' || key == 'J') hold_left = 12;
    else if (key == 'D' || key == 'L') hold_right = 12;
    else if (key == 'W' || key == 'I') hold_up = 12;
    else if (key == 'S' || key == 'K') hold_down = 12;
    else if (key == ' ') hold_fire = 12;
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
    speaker = tone_period = tone_counter = 0;
    hold_left = hold_right = hold_up = hold_down = hold_fire = 0;
    for (i = 0; i < 8192; ++i) HGR[i] = 0;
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
            uint8_t bits = tile[yb];
            int16_t py = sy + qy + yb;
            if (py < 0 || py >= 192) continue;
            for (srcx = 0; srcx < 8; ++srcx) {
                uint8_t bit = flip ? (uint8_t)(7 - srcx) : srcx;
                int16_t px = sx + qx + srcx;
                if (!(bits & (0x80u >> bit)) || px < 0 || px >= 280) continue;
                {
                    uint8_t row = (uint8_t)(py >> 3);
                    uint8_t col = (uint8_t)(px >> 3);
                    *hgr_addr(col, row, (uint8_t)(py & 7)) |= (uint8_t)(0x80u >> (px & 7));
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
    beeper_frame();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        loaded_level = 0xFF;
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    while (!(VBL & 0x80)) { }
    read_keyboard();
    next = 0;
    if (hold_left) { next |= 1; hold_left--; }
    if (hold_right) { next |= 2; hold_right--; }
    if (hold_up) { next |= 4; hold_up--; }
    if (hold_down) { next |= 8; hold_down--; }
    if (hold_fire) { next |= 16 | 32; hold_fire--; }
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
