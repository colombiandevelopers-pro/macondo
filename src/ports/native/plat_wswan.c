/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* WonderSwan Color: 4bpp tile screen, hardware sprites and .m8t assets.
 *
 * Screen 1 is streamed one 8-pixel column at a time; the 32x32 tilemap gives
 * the same horizontal lookahead used by the GBC/SMS family. Background and
 * sprite tiles occupy separate 256-tile halves of the 512-tile 4bpp bank, so
 * the sprite attribute's 9-bit tile index never aliases the playfield. Text is
 * redrawn from the map when it changes; fades reload only the 16-colour RAM
 * palette.
 */
#include <wonderful.h>
#include <ws.h>
#include <wse.h>
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"

#define CELL_W 28
#define CELL_H 18
#define SPRITE_TILE_BASE 256
#define OFFSCREEN_Y 200

static const uint8_t __far *const maps[2] = {maco_map_0, maco_map_1};
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t text_force;
static uint8_t sprite_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static ws_screen_t __wf_iram screen1 __attribute__((section(".iramx_screen.maco1")));
static ws_sprite_table_t __wf_iram sprites1 __attribute__((section(".iramx_sprite.maco1")));
static ws_sound_wavetable_t __wf_iram sound_waves __attribute__((section(".iramx_wave.maco")));

typedef struct { MACO_TEXT text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[10], shown[10];
static uint8_t text_count, shown_count;

static void put_cell(uint8_t col, uint8_t row, uint16_t tile) {
    screen1.cell[(uint16_t)row * 32u + col] = WS_SCREEN_ATTR_TILE(tile);
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    const uint8_t __far *tiles;
    uint16_t offset;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < MACO_COL_ROWS; ++row) put_cell(screen_col, row, 0);
        return;
    }
    offset = (uint16_t)wc * MACO_COL_ROWS;
    tiles = (loaded_level ? maco_col_1 : maco_col_0) + offset;
    for (row = 0; row < MACO_COL_ROWS; ++row) put_cell(screen_col, row, tiles[row]);
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < CELL_W; ++col) write_column(first + col, col);
    loaded_col = first;
}

void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y) {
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

static void draw_texts(void) {
    uint8_t i;
    static const uint16_t p10[4] = {10000, 1000, 100, 10};
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        char digits[7];
        const char __far *s = t->text;
        uint8_t pad = 0;
        if (row >= CELL_H) { shown[i] = *t; continue; }
        if (!text_force && i < shown_count &&
            t->text == shown[i].text && t->value == shown[i].value &&
            t->x == shown[i].x && t->y == shown[i].y && t->is_int == shown[i].is_int) {
            continue;
        }
        if (t->is_int) {
            uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
            uint8_t n = 0, k, started = 0;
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
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_cell(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < CELL_W) { put_cell(col, row, 0); col++; }
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

static void apply_palette(void) {
    const uint8_t __far *bg = (const uint8_t __far *)maco_bg_fade +
                              (uint16_t)fade_level * MACO_BG_FADE_STRIDE * 2u;
    const uint8_t __far *spr = (const uint8_t __far *)maco_spr_fade +
                               (uint16_t)fade_level * MACO_SPR_FADE_STRIDE * 2u;
    ws_display_load_palette_color_4bpp(bg, 0, MACO_BG_PALETTES);
    /* Sprites use palettes 8-15; loading the background palette here made
       actors either transparent or the wrong colour. */
    ws_sprite_load_palette_color_4bpp(spr, 0, MACO_SPR_PALETTES);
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

static void ws_tone(uint8_t ch, uint16_t hz) {
    if (!hz) {
        outportb((uint8_t)(WS_SOUND_VOL_CH1_PORT + ch), 0);
        return;
    }
    outportw(ch ? WS_SOUND_FREQ_CH2_PORT : WS_SOUND_FREQ_CH1_PORT,
             WS_SOUND_WAVE_HZ_TO_FREQ(hz, 32));
    outportb((uint8_t)(WS_SOUND_VOL_CH1_PORT + ch), 8);
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    ws_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; ws_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; ws_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    ws_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        ws_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; ws_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; ws_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

void plat_init(void) {
    uint16_t i;
    ws_display_set_control(0);
    ws_system_set_mode(WS_MODE_COLOR_4BPP);
    ws_display_set_screen_addresses(&screen1, &screen1);
    ws_display_set_sprite_address(&sprites1);
    ws_display_scroll_screen1_to(0, 0);
    memcpy(WS_TILE_4BPP_MEM(0), (const void __far *)maco_bg_tiles,
           (uint16_t)MACO_BG_TILE_COUNT * 32u);
    memcpy(WS_TILE_4BPP_MEM(SPRITE_TILE_BASE), (const void __far *)maco_sprite_tiles,
           (uint16_t)MACO_SPRITE_TILE_COUNT * 32u);
    for (i = 0; i < 32u * 32u; ++i) screen1.cell[i] = WS_SCREEN_ATTR_TILE(0);
    for (i = 0; i < WS_SPRITE_MAX_COUNT; ++i) {
        sprites1.entry[i].attr = 0;
        sprites1.entry[i].y = OFFSCREEN_Y;
        sprites1.entry[i].x = 0;
    }
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    sprite_count = 0;
    apply_palette();
    ws_sound_reset();
    for (i = 0; i < 4; ++i) {
        uint8_t j;
        for (j = 0; j < 16; ++j) sound_waves.wave[i].data[j] = (uint8_t)(j < 8 ? 0xFF : 0x00);
    }
    ws_sound_set_wavetable_address(&sound_waves);
    outportb(WS_SOUND_CH_CTRL_PORT,
             WS_SOUND_CH_CTRL_CH1_ENABLE | WS_SOUND_CH_CTRL_CH2_ENABLE);
    outportb(WS_SOUND_OUT_CTRL_PORT,
             WS_SOUND_OUT_CTRL_SPEAKER_ENABLE | WS_SOUND_OUT_CTRL_SPEAKER_VOLUME_800);
    ws_display_set_control(WS_DISPLAY_CTRL_SCR1_ENABLE | WS_DISPLAY_CTRL_SPR_ENABLE);
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level & 1][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) { text_count = 0; sprite_count = 0; }

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, base, pal, q, n;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    if (sprite_count >= 8) return;
    base = maco_sprite_base[slot];
    pal = maco_sprite_pal[slot];
    sx = x - 8;
    sy = y - 8;
    n = sprite_count * 4;
    sprite_count++;
    for (q = 0; q < 4; ++q) {
        uint8_t qx = flip ? ((q & 2) ? 0 : 8) : ((q & 2) ? 8 : 0);
        uint8_t qy = (q & 1) ? 8 : 0;
        int16_t px = sx + qx, py = sy + qy;
        uint16_t attr = WS_SPRITE_ATTR_TILE((uint16_t)(SPRITE_TILE_BASE + base + q)) |
                        WS_SPRITE_ATTR_PALETTE(pal) | WS_SPRITE_ATTR_PRIORITY;
        if (flip) attr |= WS_SPRITE_ATTR_FLIP_H;
        sprites1.entry[n + q].attr = attr;
        sprites1.entry[n + q].y = (uint8_t)py;
        sprites1.entry[n + q].x = (uint8_t)px;
    }
}

static void finish_sprites(void) {
    uint8_t i;
    uint8_t count = (uint8_t)(sprite_count * 4u);
    for (i = count; i < 32; ++i) {
        sprites1.entry[i].attr = 0;
        sprites1.entry[i].y = OFFSCREEN_Y;
    }
    outportb(WS_SPR_FIRST_PORT, 0);
    outportb(WS_SPR_COUNT_PORT, count);
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    while (inportb(WS_DISPLAY_LINE_PORT) >= 144u) { }
    while (inportb(WS_DISPLAY_LINE_PORT) < 144u) { }
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; }
        if (!tiled) draw_view(0);
        else if (loaded_col < 0) draw_view(first);
        else if (first == loaded_col + 1) write_column(first + CELL_W - 1, CELL_W - 1);
        else if (first == loaded_col - 1) write_column(first, 0);
        else draw_view(first);
        loaded_col = first;
        text_force = 1;
        text_changed = 1;
    }
    if (text_changed) {
        draw_texts();
        text_force = 0;
    }
    finish_sprites();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palette();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    {
        uint16_t pad = ws_keypad_scan();
        uint8_t next = 0;
        if (pad & WS_KEY_X4) next |= 1;
        if (pad & WS_KEY_X2) next |= 2;
        if (pad & WS_KEY_X1) next |= 4;
        if (pad & WS_KEY_X3) next |= 8;
        if (pad & WS_KEY_A) next |= 16;
        if (pad & WS_KEY_B) next |= 32;
        if (pad & WS_KEY_START) next |= 64;
        maco_pressed = next & (uint8_t)~maco_keys; maco_keys = next;
    }
}

void plat_clear_scene(void) { loaded_level = 254; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

void main(void) { maco_run(); }






