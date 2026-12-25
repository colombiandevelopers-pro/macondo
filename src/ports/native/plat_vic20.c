/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Commodore VIC-20: VIC-I hires character playfield, software sprites,
 * two-voice VIC sound. The build targets an 8 KiB or larger RAM expansion:
 * screen RAM at $1000, custom 256-character set at $1800, colour RAM at $9400
 * and code/data from $2000. Sprites are four hires characters per frame.
 */
#include <vic20.h>
#include <joystick.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#ifndef MACO_SCREEN_ADDR
#define MACO_SCREEN_ADDR 0x1000u
#endif
#ifndef MACO_CHARSET_ADDR
#define MACO_CHARSET_ADDR 0x1800u
#endif

#define M_SCREEN ((volatile uint8_t *)MACO_SCREEN_ADDR)
#define M_COLOR  ((volatile uint8_t *)0x9400u)
#define CELL_W 22
#define CELL_H 23
#define LEVEL_ROW0 0
#define LEVEL_ROWS CELL_H

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

#define maps maco_level_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t vbl_line;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[10], shown[10];
static uint8_t text_count, shown_count;

typedef struct { uint8_t graph; int16_t x, y; uint8_t flip; } QueuedSprite;
static QueuedSprite queue[8];
static uint8_t queue_count;
static uint8_t dirty_col[16], dirty_row[16], dirty_count;
static uint16_t dirty_at[16];

#define WORLD_ROW0 (MACO_CAM_Y / 8)

static uint8_t bg_color(void) {
    return (uint8_t)maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE + 1];
}

static const uint16_t row22[CELL_H] = {
    0, 22, 44, 66, 88, 110, 132, 154, 176, 198, 220, 242,
    264, 286, 308, 330, 352, 374, 396, 418, 440, 462, 484
};

static void put_cell(uint8_t col, uint8_t row, uint8_t tile, uint8_t color) {
    uint16_t at = row22[row] + col;
    M_SCREEN[at] = tile;
    M_COLOR[at] = color;
}

static uint8_t world_tile(uint8_t level, int16_t wc, uint8_t row) {
    uint8_t wr = (uint8_t)(WORLD_ROW0 + row);
    uint8_t meta = maps[level < MACO_MAP_COUNT ? level : 0][row40[wr >> 1] + (uint8_t)(wc >> 1)];
    return maco_meta_tile[meta * 4 + ((wr & 1) * 2) + (uint8_t)(wc & 1)];
}

static void write_cell(int16_t wc, uint8_t screen_col, uint8_t screen_row) {
    uint8_t row;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80 || screen_row < LEVEL_ROW0 ||
        screen_row >= CELL_H) {
        put_cell(screen_col, screen_row, 0, bg_color());
        return;
    }
    row = (uint8_t)(screen_row - LEVEL_ROW0);
    if (row >= MACO_COL_ROWS) { put_cell(screen_col, screen_row, 0, bg_color()); return; }
    put_cell(screen_col, screen_row, world_tile(loaded_level, wc, row), bg_color());
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row)
            put_cell(screen_col, LEVEL_ROW0 + row, 0, bg_color());
        return;
    }
    for (row = 0; row < LEVEL_ROWS; ++row)
        put_cell(screen_col, LEVEL_ROW0 + row, world_tile(loaded_level, wc, row), bg_color());
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < CELL_W; ++col) write_column(first + col, col);
    loaded_col = first;
}

static void restore_dirty(void) {
    uint8_t i;
    if (loaded_level == 0xFF) {
        for (i = 0; i < dirty_count; ++i) M_SCREEN[dirty_at[i]] = 0;
        dirty_count = 0;
        return;
    }
    for (i = 0; i < dirty_count; ++i)
        write_cell(loaded_col + dirty_col[i], dirty_col[i], dirty_row[i]);
    dirty_count = 0;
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

static void draw_texts(void) {
    uint8_t i;
    static const uint16_t p10[4] = {10000, 1000, 100, 10};
    uint8_t bgc = bg_color();
    for (i = 0; i < text_count; ++i) {
        Text *t = &texts[i];
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0;
        uint16_t at;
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
        at = row22[row] + col;
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            /* cc65 encodes VIC-20 string literals in PETSCII: A..Z = 0xC1..0xDA */
            if (c >= 0xC1u && c <= 0xDAu) c = (uint8_t)(c - 0x80u);
            else if (c >= 0x61u && c <= 0x7Au) c = (uint8_t)(c - 0x20u);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            M_SCREEN[at] = (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST);
            M_COLOR[at] = bgc;
            at++;
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < CELL_W) { M_SCREEN[at++] = 0; col++; }
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

static void apply_fade(void) {
    uint8_t bg = (uint8_t)maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE];
    /* Bit 3 = 1 enables normal (non-reversed) video on VIC-I $900F. */
    VIC.bg_border_color = (uint8_t)((bg << 4) | 0x08u | (bg & 7u));
    text_force = 1;
    loaded_level = 254;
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

static void vic_tone(uint8_t ch, uint16_t period) {
    uint8_t value = period ? (uint8_t)(0x80u | (period > 127 ? 127 : period)) : 0;
    if (ch == 0) VIC.voice2 = value;
    else VIC.voice3 = value;
}
static void vic_volume(void) {
    VIC.volume_color = (uint8_t)((maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE] << 4) |
                                 ((music_on || sfx_on) ? 15 : 0));
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    vic_tone(0, maco_music_period[0]); vic_volume();
}
void maco_stop_music(void) { music_on = 0; vic_tone(0, 0); vic_volume(); }
void maco_stop_sound_effects(void) { sfx_on = 0; vic_tone(1, 0); vic_volume(); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    vic_tone(1, maco_sfx_period[0]); vic_volume();
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        vic_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; vic_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; vic_tone(1, maco_sfx_period[sfx_pos]); }
    }
    vic_volume();
}

static void upload_graphics(void) {
#ifdef MACO_BG_TILES_COMPRESSED
    static uint8_t buffer[256];
    uint16_t tile = 0;
    uint8_t c;
    for (c = 0; c < MACO_BG_TILES_CHUNKS; ++c) {
        const MacoRomChunk *chunk = &maco_bg_tiles_chunks[c];
        uint16_t n;
        maco_lz_decompress(maco_bg_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
        for (n = 0; n < chunk->out; ++n) ((uint8_t *)MACO_CHARSET_ADDR)[tile * 8 + n] = buffer[n];
        tile += chunk->out / MACO_BG_TILE_BYTES;
    }
#else
    {
        const uint8_t *src = MACO_BG_TILES;
        volatile uint8_t *dst = (volatile uint8_t *)MACO_CHARSET_ADDR;
        uint16_t n, size = (uint16_t)MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES;
        for (n = 0; n < size; ++n) dst[n] = src[n];
    }
#endif
#ifdef MACO_SPRITE_TILES_COMPRESSED
    {
        static uint8_t buffer[256];
        uint16_t tile = 0;
        uint8_t c;
        for (c = 0; c < MACO_SPRITE_TILES_CHUNKS; ++c) {
            const MacoRomChunk *chunk = &maco_sprite_tiles_chunks[c];
            uint16_t n;
            maco_lz_decompress(maco_sprite_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
            for (n = 0; n < chunk->out; ++n)
                ((uint8_t *)MACO_CHARSET_ADDR)[(MACO_BG_TILE_COUNT + tile) * 8 + n] = buffer[n];
            tile += chunk->out / MACO_SPRITE_TILE_BYTES;
        }
    }
#else
    {
        const uint8_t *src = MACO_SPRITE_TILES;
        volatile uint8_t *dst = (volatile uint8_t *)MACO_CHARSET_ADDR;
        uint16_t n, size = (uint16_t)MACO_SPRITE_TILE_COUNT * MACO_SPRITE_TILE_BYTES;
        for (n = 0; n < size; ++n) dst[(MACO_BG_TILE_COUNT * 8) + n] = src[n];
    }
#endif
    {
        uint16_t n;
        uint16_t used = (uint16_t)(MACO_BG_TILE_COUNT + MACO_SPRITE_TILE_COUNT);
        for (n = used * 8; n < 256 * 8; ++n) ((uint8_t *)MACO_CHARSET_ADDR)[n] = 0;
    }
}

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    maco_prepare_tiles();
    upload_graphics();
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = dirty_count = 0;
    music_on = sfx_on = 0;

    vbl_line = VIC.upperborder >= 32u ? 115u : 105u;
    VIC.charsperline = CELL_W;
    VIC.linecount = (uint8_t)(CELL_H << 1);   /* bits 1..6 are the row count */
    VIC.addr = 0xCE;                  /* screen $1000 (0xC0), charset $1800 (0x0E) */
    VIC.voice1 = VIC.voice2 = VIC.voice3 = 0;
    VIC.noise = 0;
    VIC.volume_color = 0;
    VIC.bg_border_color = 0x08;
    for (i = 0; i < CELL_W * CELL_H; ++i) { M_SCREEN[i] = 0; M_COLOR[i] = 0; }
    joy_install(joy_static_stddrv);
    apply_fade();
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) {
    text_count = 0;
    queue_count = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (graph > MACO_SPRITE_ID_MAX || queue_count == 8) return;
    queue[queue_count].graph = graph;
    queue[queue_count].x = x;
    queue[queue_count].y = y;
    queue[queue_count].flip = flip;
    queue_count++;
}

static void draw_sprites(void) {
    uint8_t n, q;
    const uint8_t *spr_fade = &maco_spr_fade[(uint16_t)fade_level * MACO_SPR_FADE_STRIDE];
    for (n = 0; n < queue_count; ++n) {
        uint8_t slot = maco_sprite_slot[queue[n].graph];
        uint8_t base;
        int16_t c0, r0;
        const uint8_t *qp;
        if (slot == 0xFF) continue;
        base = (uint8_t)(MACO_BG_TILE_COUNT + maco_sprite_base[slot]);
        c0 = (queue[n].x - 4) >> 3;
        r0 = (queue[n].y - 2) >> 3;
        qp = &maco_sprite_qpal[slot * 4];
        for (q = 0; q < 4; ++q) {
            uint8_t col = (uint8_t)(c0 + (q >= 2 ? 1 : 0));
            uint8_t row = (uint8_t)(r0 + (q & 1));
            uint16_t at;
            uint8_t i;
            if (col >= CELL_W || row >= CELL_H) continue;
            at = row22[row] + col;
            M_SCREEN[at] = (uint8_t)(base + q);
            M_COLOR[at] = spr_fade[(uint8_t)(qp[q] << 4) + 1];
            for (i = 0; i < dirty_count; ++i)
                if (dirty_at[i] == at) goto next_q;
            if (dirty_count < 16) {
                dirty_col[dirty_count] = col;
                dirty_row[dirty_count] = row;
                dirty_at[dirty_count] = at;
                dirty_count++;
            }
        next_q:;
        }
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, pad, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    while (VIC.rasterline >= vbl_line) { }
    while (VIC.rasterline < vbl_line) { }
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; dirty_count = 0; }
        if (!tiled) draw_view(0);
        else if (loaded_col < 0) draw_view(first);
        else if (first == loaded_col + 1) { write_column(first + CELL_W - 1, CELL_W - 1); loaded_col = first; }
        else if (first == loaded_col - 1) { write_column(first, 0); loaded_col = first; }
        else draw_view(first);
    }
    restore_dirty();
    if (text_changed) { draw_texts(); text_force = 0; }
    draw_sprites();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    pad = joy_read(JOY_1);
    next = 0;
    if (JOY_LEFT(pad)) next |= 1;
    if (JOY_RIGHT(pad)) next |= 2;
    if (JOY_UP(pad)) next |= 4;
    if (JOY_DOWN(pad)) next |= 8;
    if (JOY_BTN_1(pad)) next |= 16 | 32;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) { loaded_level = 254; dirty_count = 0; }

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
