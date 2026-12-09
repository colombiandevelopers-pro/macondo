/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Commodore 64: VIC-II hires character mode, hardware sprites and SID tones.
 *
 * The 640x240 world is streamed one 8-pixel column at a time into a 40x23
 * character playfield under a two-row HUD. Pre-shifted columns and per-cell
 * colours come from the shared asset generator, so identical maps/columns are
 * stored once. A raster interrupt switches the horizontal scroll back to zero
 * for the HUD rows; sprites are native VIC-II objects and do not touch the
 * character screen. Program/charset/sprites live below the KERNAL ROM window;
 * the playfield uses $C000, the charset $C800 and 32 sprite patterns $D000.
 */
#include <6502.h>
#include <cbm.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"

#define M_SYS_SCREEN ((volatile uint8_t *)0xC000)
#define M_SYS_COLORS  ((volatile uint8_t *)0xD800)
#define M_SYS_VIC   ((volatile uint8_t *)0xD000)
#define M_SYS_SID   ((volatile uint8_t *)0xD400)
#define M_SYS_CIA2    ((volatile uint8_t *)0xDD00)

#define CELL_W 40
#define CELL_H 25
#define LEVEL_ROW0 2
#define LEVEL_ROWS (CELL_H - LEVEL_ROW0)

static const uint8_t *const maps[2] = {maco_map_0, maco_map_1};
static const uint16_t row40[25] = {
    0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560,
    600, 640, 680, 720, 760, 800, 840, 880, 920, 960
};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t level_phase;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t sprite_count, sprite_mask, sprite_enable;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

typedef struct { const char *text; int16_t value, x, y; uint8_t is_int; } Text;
static Text texts[12], shown[12];
static uint8_t text_count, shown_count;
static uint8_t irq_stack[256];

static uint8_t key_mask(uint8_t key) {
    switch (key) {
        case 0: return 0x04;
        case 1: return 0x08;
        case 2: return 0x01;
        case 3: return 0x02;
        default: return 0x10;
    }
}

static uint8_t raster_irq(void) {
    if (M_SYS_VIC[0x19] & 0x01) {
        M_SYS_VIC[0x19] = 0x01;
        M_SYS_VIC[0x16] = (uint8_t)(0x08 | level_phase);
        return IRQ_HANDLED;
    }
    return IRQ_NOT_HANDLED;
}

static uint8_t color_at(uint8_t palette) {
    return (uint8_t)maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE + palette * 4 + 1];
}

static void put_cell(uint8_t col, uint8_t row, uint8_t tile, uint8_t color) {
    uint16_t at = row40[row] + col;
    M_SYS_SCREEN[at] = tile;
    M_SYS_COLORS[at] = color;
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    uint16_t offset;
    const uint8_t *tiles, *attrs;
    if (loaded_level == 0xFF || wc < 0 || wc >= 80) {
        for (row = 0; row < LEVEL_ROWS; ++row)
            put_cell(screen_col, LEVEL_ROW0 + row, 0, color_at(MACO_FONT_PALETTE));
        return;
    }
    offset = (uint16_t)wc * MACO_COL_ROWS;
    tiles = (loaded_level ? maco_col_1 : maco_col_0) + offset;
    attrs = (loaded_level ? maco_colattr_1 : maco_colattr_0) + offset;
    for (row = 0; row < LEVEL_ROWS; ++row)
        put_cell(screen_col, LEVEL_ROW0 + row, tiles[row], color_at(attrs[row]));
}

static void draw_view(int16_t first) {
    uint8_t col;
    for (col = 0; col < CELL_W; ++col) write_column(first + col, col);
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
        uint8_t pad = 0;
        if (row >= CELL_H) { shown[i] = *t; continue; }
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
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            /* cc65 encodes C64 string literals in PETSCII: A..Z = 0xC1..0xDA, a..z = 0x41..0x5A */
            if (c >= 0xC1u && c <= 0xDAu) c = (uint8_t)(c - 0x80u);
            else if (c >= 0x61u && c <= 0x7Au) c = (uint8_t)(c - 0x20u);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            put_cell(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST), color_at(MACO_FONT_PALETTE));
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < CELL_W) put_cell(col++, row, 0, color_at(MACO_FONT_PALETTE));
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

static void apply_background(void) {
    M_SYS_VIC[0x21] = maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE];
    M_SYS_VIC[0x20] = maco_bg_fade[fade_level * MACO_BG_FADE_STRIDE];
}

static void apply_fade(void) {
    apply_background();
    text_force = 1;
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

static void sid_tone(uint8_t ch, uint16_t period) {
    uint8_t base = ch ? 7 : 0;
    if (!period) { M_SYS_SID[ch ? 0x0B : 0x04] = 0; return; }
    M_SYS_SID[base] = (uint8_t)period;
    M_SYS_SID[base + 1] = (uint8_t)(period >> 8);
    M_SYS_SID[base + 2] = 0x00;
    M_SYS_SID[base + 3] = 0xF0;
    M_SYS_SID[base + 4] = 0x11;
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; sid_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; sid_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; sid_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; sid_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; sid_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; sid_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; sid_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

static void upload_graphics(void) {
#if defined(MACO_BG_TILES_COMPRESSED)
    static uint8_t buffer[256];
    uint16_t tile = 0;
    uint8_t c;
    for (c = 0; c < MACO_BG_TILES_CHUNKS; ++c) {
        const MacoRomChunk *chunk = &maco_bg_tiles_chunks[c];
        uint16_t n;
        maco_lz_decompress(maco_bg_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
        for (n = 0; n < chunk->out; ++n) ((uint8_t *)0xC800)[tile * 8 + n] = buffer[n];
        tile += chunk->out / MACO_BG_TILE_BYTES;
    }
    while (tile < 256) {
        uint16_t n;
        for (n = 0; n < MACO_BG_TILE_BYTES; ++n) ((uint8_t *)0xC800)[tile * 8 + n] = 0;
        tile++;
    }
#else
    {
        const uint8_t *src = maco_bg_tiles;
        volatile uint8_t *dst = (volatile uint8_t *)0xC800;
        uint16_t n, size = (uint16_t)MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES;
        for (n = 0; n < size; ++n) dst[n] = src[n];
        for (; n < 256 * 8; ++n) dst[n] = 0;
    }
#endif
#if defined(MACO_SPRITE_TILES_COMPRESSED)
    {
        static uint8_t buffer[256];
        uint16_t tile = 0;
        uint8_t c;
        for (c = 0; c < MACO_SPRITE_TILES_CHUNKS; ++c) {
            const MacoRomChunk *chunk = &maco_sprite_tiles_chunks[c];
            uint16_t n;
            maco_lz_decompress(maco_sprite_tiles_lz + chunk->offset, chunk->packed, buffer, chunk->out);
            /* Write sprites to RAM at $E000 (writes pass through KERNAL ROM directly
               to underlying RAM without touching $D000 VIC/SID I/O registers). */
            for (n = 0; n < chunk->out; ++n) ((uint8_t *)0xE000)[tile * 64 + n] = buffer[n];
            tile += chunk->out / 64;
        }
    }
#else
    {
        const uint8_t *src = maco_sprite_tiles;
        volatile uint8_t *dst = (volatile uint8_t *)0xE000;
        uint16_t n, size = (uint16_t)MACO_SPRITE_TILE_COUNT * 64;
        for (n = 0; n < size; ++n) dst[n] = src[n];
    }
#endif
}

void plat_init(void) {
    uint16_t i;
    maco_unpack_rom();
    upload_graphics();
    sprite_count = sprite_mask = sprite_enable = 0;
    loaded_level = 0xFF;
    loaded_col = -1;
    level_phase = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    music_on = sfx_on = 0;

    /* Select VIC-II Bank 3 ($C000-$FFFF): CIA2 PA0..PA1 = 00 (inverted). */
    *(volatile uint8_t *)0xDD02 |= 0x03;
    *M_SYS_CIA2 = (uint8_t)(*M_SYS_CIA2 & 0xFCu);
    /* Screen at $C000 (offset $0000 -> bits 7..4 = 0), charset at $C800 (offset $0800 -> bits 3..1 = 1 -> 0x02). */
    M_SYS_VIC[0x18] = 0x02;
    M_SYS_VIC[0x16] = 0x08;
    M_SYS_VIC[0x11] = 0x1B;
    M_SYS_VIC[0x15] = 0;
    M_SYS_VIC[0x1A] = 0;
    M_SYS_VIC[0x1D] = 0;
    M_SYS_VIC[0x1C] = 0;
    M_SYS_VIC[0x23] = 0;
    apply_background();
    M_SYS_SID[0x18] = 0x0F;
    M_SYS_SID[0x17] = 0;
    for (i = 0; i < 256; ++i) {
        uint16_t at = (uint16_t)i * 4;
        M_SYS_SCREEN[at] = 0; M_SYS_SCREEN[at + 1] = 0; M_SYS_SCREEN[at + 2] = 0; M_SYS_SCREEN[at + 3] = 0;
        M_SYS_COLORS[at] = 0; M_SYS_COLORS[at + 1] = 0; M_SYS_COLORS[at + 2] = 0; M_SYS_COLORS[at + 3] = 0;
    }
    M_SYS_VIC[0x12] = 67;
    M_SYS_VIC[0x1A] = 0x01;
    M_SYS_VIC[0x19] = 0x01;
    set_irq(raster_irq, irq_stack, sizeof(irq_stack));
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level & 1][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}

void plat_begin_frame(void) {
    text_count = 0;
    sprite_count = 0;
    sprite_mask = 0;
    sprite_enable = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, n, base, color;
    int16_t sx, sy;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 0xFF) return;
    if (sprite_count == 8) return;
    base = flip ? maco_sprite_flip_base[slot] : maco_sprite_base[slot];
    color = maco_sprite_pal[slot];
    /* VIC-II visible display starts at X=24, Y=50; sprites are centered at (x, y). */
    sx = x + 16;
    sy = y + 42;
    if (sx < 0 || sx >= 344 || sy < 0 || sy >= 255) return;
    n = sprite_count++;
    M_SYS_VIC[n * 2] = (uint8_t)(sx & 0xFF);
    M_SYS_VIC[n * 2 + 1] = (uint8_t)(sy & 0xFF);
    if (sx >= 256) sprite_mask |= (uint8_t)(1u << n);
    sprite_enable |= (uint8_t)(1u << n);
    M_SYS_VIC[0x27 + n] = color;
    /* Sprites live at $E000 -> ($E000 - $C000) / 64 = 0x80. */
    M_SYS_SCREEN[0x3F8 + n] = (uint8_t)(0x80 + base);
}

static void finish_sprites(void) {
    M_SYS_VIC[0x10] = sprite_mask;
    M_SYS_VIC[0x15] = sprite_enable;
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t phase, i, pad, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    phase = scroll_x & 7;
    for (i = 0; i < text_count && !text_changed; ++i) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x ||
            a->y != b->y || a->is_int != b->is_int) text_changed = 1;
    }
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) { loaded_level = level; loaded_col = -1; }
        if (!tiled) {
            draw_view(0);
        } else if (loaded_col < 0) {
            draw_view(first);
        } else if (first == loaded_col + 1) {
            write_column(first + CELL_W - 1, (uint8_t)((first + CELL_W - 1) & (CELL_W - 1)));
            loaded_col = first;
        } else if (first == loaded_col - 1) {
            write_column(first, (uint8_t)(first & (CELL_W - 1)));
            loaded_col = first;
        } else {
            draw_view(first);
        }
        text_changed = 1;
        text_force = 1;
    }
    if (text_changed) {
        draw_texts();
        text_force = 0;
    }
    level_phase = phase;
    M_SYS_VIC[0x16] = (uint8_t)(0x08 | phase);
    finish_sprites();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    waitvsync();
    M_SYS_VIC[0x16] = 0x08;
    pad = (uint8_t)~(*(volatile uint8_t *)0xDC00);
    next = 0;
    if (pad & 0x01) next |= 4;
    if (pad & 0x02) next |= 8;
    if (pad & 0x04) next |= 1;
    if (pad & 0x08) next |= 2;
    if (pad & 0x10) next |= 16 | 32;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) { loaded_level = 254; }

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & key_mask(key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & key_mask(key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

#ifdef __CC65__
#pragma static-locals(pop)
#endif

void main(void) {
    maco_run();
}

