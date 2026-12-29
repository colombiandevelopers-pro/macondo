/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Thomson MO5: 320x200 forme/couleur video (2 colours per 8x1 run), 1-bit
 * buzzer, keyboard + optional joystick (Music & Game extension). Built with
 * CMOC (6809, --thommo), loaded from tape by LOADM"",,R.
 *
 * Memory map:
 *   $0000-$1F3F  video RAM: forme bank ($A7C0 bit 0 = 1) / couleur bank (0)
 *   $2000-$2FFF  monitor and BASIC 1.0 work areas (left alone)
 *   $3000-       program (code, data, BSS), C stack below $9F00
 *
 * Video: rows 0-1 (lines 0..15) HUD, rows 2..24 (lines 16..199) playfield =
 * world rows 7..29 (MACO_CAM_Y 56), 40 tile columns of 8 pixels. Each tile
 * is 8 forme + 8 couleur bytes (tools/make_thomson_assets.py picks the two
 * colours of every 8x1 run). The 640x240 world streams from precomputed
 * columns; a per-cell shadow makes each view update (8-pixel coarse scroll,
 * level change) redraw only the cells whose tile changes.
 *
 * Sprites: pixel-exact OR-drawn 16x16 sprites with one ink per sprite row:
 * the covered bytes take that ink as set-bit colour (clash documented in
 * LEVEL2_PORTS.md); the forme and couleur bytes underneath are saved and put
 * back in reverse order.
 * Fades: no palette, so the screen goes black below fade level 4 and is
 * repainted when it comes back.
 * Timing: interrupts masked; frames are paced on the frame-sync bit $A7C3
 * bit 7 (50 Hz); the idle time of the wait clocks the buzzer square wave.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_autoinput.h"

#define LINES 200
#define TCOLS 40
#define CELL_H 25
#define LEVEL_ROW0 2
#define LEVEL_ROWS 23
#define LEVEL_LINE0 16

#define PIA_A (*(volatile uint8_t *)0xA7C0u)
#define PIA_B (*(volatile uint8_t *)0xA7C1u)
#define EXT_PA (*(volatile uint8_t *)0xA7CCu)
#define EXT_PB (*(volatile uint8_t *)0xA7CDu)
#define EXT_CRA (*(volatile uint8_t *)0xA7CEu)
#define EXT_CRB (*(volatile uint8_t *)0xA7CFu)

/* MO5 keyboard scan codes (key number written to $A7C1 bits 1..6). */
#define KEY_UP 0x31
#define KEY_DOWN 0x21
#define KEY_RIGHT 0x19
#define KEY_LEFT 0x29
#define KEY_SPACE 0x20
#define KEY_ENTER 0x34
#define KEY_STOP 0x37

#if MACO_COL_ROWS != LEVEL_ROWS
#error "thomson: the asset columns must cover the 23 playfield rows (MACO_CAM_Y 56)"
#endif

/* thomson_fast.s parameters. */
const uint8_t *mo_tbase;
const uint8_t *mo_ctbase;
const uint8_t *mo_ttable;
const uint8_t *mo_srows;
const uint8_t *mo_revmap;
const uint8_t *mo_sp;
uint8_t *mo_dst;
const uint8_t *mo_src;
uint8_t *mo_shd;
uint8_t *mo_save;
uint8_t mo_tile, mo_rows, mo_fac, mo_flags, mo_cnt, mo_fillb, mo_kbd, mo_waited, mo_burst, mo_flip;
uint8_t mo_v[4];
uint16_t mo_period;
extern void mo_di(void);
extern void mo_cell(void);
extern void mo_sync_col(void);
extern void mo_sprite(void);
extern void mo_unsprite(void);
extern void mo_fill(void);
extern void mo_wait_vsync(void);

#ifndef MACO_MAP_UNIFORM
#define maps maco_level_maps
#endif
static uint8_t col_buf[LEVEL_ROWS];
static const uint16_t row40[15] = {0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560};
static const uint16_t p10[4] = {10000, 1000, 100, 10};
static const uint8_t fac_tab[8] = {1, 128, 64, 32, 16, 8, 4, 2};
static uint8_t shadow[TCOLS * LEVEL_ROWS];   /* tile shown in each playfield cell, column-major */

uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count, blanked;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;

#define MAX_TEXTS 10
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, length; } Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;

typedef struct { uint8_t graph, flip; int16_t x, y; } QueuedSprite;
static QueuedSprite queue[8];
static uint8_t queue_count;
typedef struct { uint8_t *dst; uint8_t rows, flags, qi; uint8_t bytes[96]; } SavedSprite;
static SavedSprite saved[8];
static uint8_t saved_count;

/* Speed counters, read from the RAM dump (addresses in the link map). */
uint16_t mo_prof_frames, mo_prof_late;

static void copy_text(Text *to, const Text *from) {
    to->text = from->text; to->value = from->value; to->x = from->x; to->y = from->y;
    to->is_int = from->is_int; to->length = from->length;
}

static void draw_tile(uint8_t col, uint8_t row, uint8_t tile) {
    mo_dst = (uint8_t *)((uint16_t)row * 320u + col);
    mo_tile = tile;
    mo_cell();
}

static void write_cell(uint8_t col, uint8_t row) {
    int16_t wc = loaded_col + col;
    uint8_t tile = 0;
    if (row >= LEVEL_ROW0 && loaded_level < MACO_MAP_COUNT && wc >= 0 && wc < 80) {
        uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + (row - LEVEL_ROW0));
#ifdef MACO_MAP_UNIFORM
        uint8_t meta = MACO_MAP_UNIFORM;
#else
        uint8_t meta = maps[loaded_level][row40[wr >> 1] + (uint8_t)(wc >> 1)];
#endif
        tile = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
    }
    if (row >= LEVEL_ROW0) shadow[(uint16_t)col * LEVEL_ROWS + (uint8_t)(row - LEVEL_ROW0)] = tile;
    draw_tile(col, row, tile);
}

static void sync_view(int16_t first) {
    uint8_t col;
    uint8_t *shd = shadow;
    loaded_col = first;
    mo_rows = LEVEL_ROWS;
    for (col = 0; col < TCOLS; ++col, shd += LEVEL_ROWS) {
        int16_t wc = first + col;
        if (loaded_level < MACO_MAP_COUNT && wc >= 0 && wc < 80) {
#ifndef MACO_MAP_UNIFORM
            const uint8_t *cells = maps[loaded_level];
#endif
            uint8_t wx = (uint8_t)(wc >> 1), odd = (uint8_t)(wc & 1), r;
            for (r = 0; r < LEVEL_ROWS; ++r) {
                uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + r);
#ifdef MACO_MAP_UNIFORM
                uint8_t meta = MACO_MAP_UNIFORM;
#else
                uint8_t meta = cells[row40[wr >> 1] + wx];
#endif
                col_buf[r] = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | odd];
            }
            mo_src = col_buf;
        } else {
            uint8_t r;
            for (r = 0; r < LEVEL_ROWS; ++r) col_buf[r] = 0;
            mo_src = col_buf;
        }
        mo_shd = shd;
        mo_dst = (uint8_t *)(LEVEL_ROW0 * 320u + col);
        mo_sync_col();
    }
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

static void clear_text_entry(const Text *t) {
    uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
    uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
    uint8_t n = t->length;
    if (row >= CELL_H) return;
    while (n-- && col < TCOLS) write_cell(col++, row);
}

static void draw_texts(void) {
    uint8_t i;
    Text *t = texts, *sh = shown;
    char digits[8];
    for (i = text_count; i < shown_count; ++i) clear_text_entry(&shown[i]);
    for (i = 0; i < text_count; ++i, ++t, ++sh) {
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        uint8_t start_col = col, old_len, pad = 0;
        const char *s = t->text;
        if (row >= CELL_H) { t->length = 0; copy_text(sh, t); continue; }
        if (!text_force && i < shown_count &&
            t->text == sh->text && t->value == sh->value &&
            t->x == sh->x && t->y == sh->y && t->is_int == sh->is_int) {
            t->length = sh->length;
            continue;
        }
        old_len = (i < shown_count && sh->x == t->x && sh->y == t->y) ? sh->length : 0;
        if (i < shown_count && sh->length && !old_len) clear_text_entry(sh);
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
        while (s && *s && col < TCOLS) {
            uint8_t c = (uint8_t)*s++;
            if (c >= 'a' && c <= 'z') c = (uint8_t)(c - 32);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            draw_tile(col, row, (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST));
            if (row >= LEVEL_ROW0) shadow[(uint16_t)col * LEVEL_ROWS + (uint8_t)(row - LEVEL_ROW0)] = 0xFE;
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < TCOLS) write_cell(col++, row);
        t->length = (uint8_t)(col - start_col);
        while (t->length < old_len && col < TCOLS && col < start_col + old_len) write_cell(col++, row);
        copy_text(sh, t);
    }
    shown_count = text_count;
}

static uint8_t scrub_playfield_texts(void) {
    uint8_t i, any = 0;
    for (i = 0; i < shown_count; ++i) {
        const Text *t = &shown[i];
        uint8_t col, row, n;
        if (!t->length || t->y < LEVEL_ROW0 * 8 || t->y >= CELL_H * 8) continue;
        col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        row = (uint8_t)(t->y >> 3);
        for (n = t->length; n && col < TCOLS; --n, ++col)
            shadow[(uint16_t)col * LEVEL_ROWS + (uint8_t)(row - LEVEL_ROW0)] = 0xFE;
        any = 1;
    }
    if (any) text_force = 1;
    return any;
}

/* Unchanged leading sprites keep their pixels (see plat_dragon.c). */
static QueuedSprite shown_q[8];
static uint8_t shown_qn, keep;

static uint8_t unchanged_prefix(void) {
    uint8_t i;
    QueuedSprite *a = queue, *b = shown_q;
    for (i = 0; i < queue_count && i < shown_qn; ++i, ++a, ++b)
        if (a->graph != b->graph || a->flip != b->flip || a->x != b->x || a->y != b->y) break;
    return i;
}

static void restore_sprites(void) {
    while (saved_count && saved[saved_count - 1].qi >= keep) {
        SavedSprite *s = &saved[--saved_count];
        mo_dst = s->dst;
        mo_rows = s->rows;
        mo_flags = s->flags;
        mo_save = s->bytes;
        mo_unsprite();
    }
}

/* Whole screen to one colour: black for a faded screen, the sky (= blank
   tile 0) when it comes back; then every cell is repainted from the shadow. */
static void fill_screen(uint8_t colour) {
    uint16_t i;
    mo_fillb = colour;
    mo_fill();
    for (i = 0; i < sizeof(shadow); ++i) shadow[i] = 0;
}
static void apply_fade(void) {
    uint8_t blank = fade_level < 4;
    if (blank == blanked) return;
    blanked = blank;
    keep = 0;
    restore_sprites();
    shown_qn = 0;
    if (blank) {
        fill_screen(0x00);
    } else {
        fill_screen((uint8_t)((MACO_SKY_INDEX << 4) | MACO_SKY_INDEX));
        loaded_col = -1;
        shown_count = 0;
        text_force = 1;
    }
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* Audio: music and effects share the buzzer; the effect has priority. */
static void set_tone(void) {
    uint16_t p = 0;
    if (sfx_on) p = maco_sfx_period[sfx_pos];
    else if (music_on) p = maco_music_period[music_pos];
    mo_period = p;
    if (p) {
        uint16_t b = (uint16_t)(2000u / (uint16_t)(8u * p + 32u));
        mo_burst = (uint8_t)(b < 2u ? 2u : b > 120u ? 120u : b);
    }
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    set_tone();
}
void maco_stop_music(void) { music_on = 0; set_tone(); }
void maco_stop_sound_effects(void) { sfx_on = 0; set_tone(); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    set_tone();
}
static void audio_tick(void) {
    uint8_t changed = 0;
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        changed = 1;
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) sfx_on = 0;
        else sfx_left = maco_sfx_frames[sfx_pos];
        changed = 1;
    }
    if (changed) set_tone();
}

void plat_init(void) {
    mo_di();
    mo_tbase = maco_mo5_formes;
    mo_ctbase = maco_mo5_colours;
    mo_ttable = maco_mo5_tiles;
    mo_srows = maco_mo5_sprite_rows;
    mo_revmap = maco_mo5_sprite_rev;
    PIA_A = 0x00;                                    /* couleur bank, black border */
    mo_kbd = 0;
    PIA_B = 0;
    EXT_CRA = 0x04;                                  /* joystick ports: data registers */
    EXT_CRB = 0x04;
    maco_unpack_rom();
    blanked = 0;
    fill_screen((uint8_t)((MACO_SKY_INDEX << 4) | MACO_SKY_INDEX));
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = saved_count = 0;
    music_on = sfx_on = 0;
    mo_period = 0;
    mo_prof_frames = mo_prof_late = 0;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
#ifdef MACO_MAP_UNIFORM
    (void)level;
    return maco_meta_solid[MACO_MAP_UNIFORM];
#else
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
#endif
}

void plat_begin_frame(void) {
    text_count = 0;
    queue_count = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    QueuedSprite *qs;
    if (graph > MACO_SPRITE_ID_MAX || queue_count == 8) return;
    qs = &queue[queue_count++];
    qs->graph = graph;
    qs->flip = flip;
    qs->x = x;
    qs->y = y;
}

static void draw_sprites(void) {
    uint8_t n, qi;
    QueuedSprite *qs = queue + keep;
    SavedSprite *s = saved + saved_count;
    for (qi = keep; qi < queue_count; ++qi) {
        shown_q[qi].graph = queue[qi].graph; shown_q[qi].flip = queue[qi].flip;
        shown_q[qi].x = queue[qi].x; shown_q[qi].y = queue[qi].y;
    }
    shown_qn = queue_count;
    for (n = (uint8_t)(queue_count - keep), qi = keep; n; --n, ++qs, ++qi) {
        uint8_t slot = maco_sprite_slot[qs->graph];
        int16_t top, left;
        int8_t c;
        uint8_t first, rows, shift, flags;
        if (slot == 0xFF) continue;
        top = qs->y + (LEVEL_LINE0 - 8);
        left = qs->x - 8;
        if (top >= LINES || top <= LEVEL_LINE0 - 16 || left <= -16 || left >= 320) continue;
        shift = (uint8_t)left & 7u;
        c = (int8_t)(left >> 3);
        if (!shift) c--;
        mo_fac = fac_tab[shift];
        if (c >= 0 && c <= TCOLS - 3) flags = 7;
        else {
            flags = 0;
            if (c >= 0 && c < TCOLS) flags = 1;
            if (c + 1 >= 0 && c + 1 < TCOLS) flags |= 2;
            if (c + 2 >= 0 && c + 2 < TCOLS) flags |= 4;
        }
        first = 0;
        rows = 16;
        if (top < LEVEL_LINE0) { first = (uint8_t)(LEVEL_LINE0 - (uint8_t)top); rows = (uint8_t)(16 - first); }
        else if ((uint8_t)top > LINES - 16) rows = (uint8_t)(LINES - (uint8_t)top);
        s->dst = (uint8_t *)((uint16_t)((uint8_t)top + first) * 40u + (int16_t)c);
        s->rows = rows;
        s->flags = flags;
        s->qi = qi;
        mo_dst = s->dst;
        mo_rows = rows;
        mo_flags = flags;
        mo_save = s->bytes;
        mo_src = maco_mo5_sprite_index + ((uint16_t)maco_sprite_base[slot] << 4) + first;
        mo_flip = qs->flip ? 1 : 0;
        mo_sprite();
        ++s;
        ++saved_count;
    }
}

static uint8_t key(uint8_t code) {
    PIA_B = (uint8_t)((code << 1) | (mo_kbd & 1u));
    return (uint8_t)(!(PIA_B & 0x80u));
}
static uint8_t read_keys(void) {
    uint8_t keys = 0, joy;
    if (key(KEY_LEFT)) keys |= 1;
    if (key(KEY_RIGHT)) keys |= 2;
    if (key(KEY_UP)) keys |= 4;
    if (key(KEY_DOWN)) keys |= 8;
    if (key(KEY_SPACE)) keys |= 16;
    if (key(KEY_ENTER)) keys |= 64;
    if (key(KEY_STOP)) keys |= 32;
    /* Music & Game extension, joystick 1: PA0..3 = up/down/left/right (0 = on),
       PB6 = fire (0 = pressed). */
    joy = EXT_PA;
    if (!(joy & 1u)) keys |= 4;
    if (!(joy & 2u)) keys |= 8;
    if (!(joy & 4u)) keys |= 1;
    if (!(joy & 8u)) keys |= 2;
    if (!(EXT_PB & 0x40u)) keys |= 16 | 64;
    return keys;
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? (uint8_t)(maco_platform_level & 1) : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    {
        Text *a = texts, *b = shown;
        for (i = 0; i < text_count && !text_changed; ++i, ++a, ++b) {
            if (a->text != b->text || a->value != b->value || a->x != b->x ||
                a->y != b->y || a->is_int != b->is_int) text_changed = 1;
        }
    }
    mo_wait_vsync();
    mo_prof_frames++;
    if (mo_waited) mo_prof_late++;
    keep = (!blanked && level == loaded_level && first == loaded_col && !text_changed) ? unchanged_prefix() : 0;
    restore_sprites();
    if (level != loaded_level) {
        uint8_t c;
        loaded_level = level;
        if (!blanked) for (c = 0; c < TCOLS; ++c) { draw_tile(c, 0, 0); draw_tile(c, 1, 0); }
        shown_count = 0;
        text_force = 1;
        text_changed = 1;
        loaded_col = -1;
    }
    if (!blanked) {
        if (first != loaded_col) {
            if (scrub_playfield_texts()) text_changed = 1;
            sync_view(tiled ? first : 0);
        }
        if (text_changed || text_force) { draw_texts(); text_force = 0; }
        draw_sprites();
    }
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    apply_fade();
    audio_tick();
    next = (uint8_t)(read_keys() | maco_auto_keys());
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
}

void plat_clear_scene(void) {
    if (loaded_level < 2) loaded_level = 254;
}

#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (maco_keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (maco_pressed & (1u << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }

int main(void) { maco_run(); return 0; }
