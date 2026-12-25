/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Commodore Plus/4 (and 64 KiB C16/C116): TED hires character playfield,
 * software sprites in characters, two TED tone channels.
 *
 * Layout: the default TED video matrix (attributes $0800, characters $0C00),
 * a custom 256-character set in RAM at $E800 (the cc65 stack/heap top is
 * moved down to $E800 by the builder), code and data from $1001.
 *
 * The 640x240 world is streamed one 8-pixel column at a time into a 40x23
 * playfield under a two-row HUD, like the C64 port. Each cell's attribute
 * byte is one of the 121 TED colours (luminance << 4 | hue) chosen by the
 * asset generator; precomputed column tables give the character and the
 * colour slot of every world cell, and a one-column scroll is a block move
 * in plus4_fast.s. The TED has no sprites: every frame is four characters
 * (the VIC-20 scheme) whose cells are restored from the column tables on
 * the next frame. TED interrupts are masked (no KERNAL IRQ touching the TED
 * registers); frames are paced by polling the raster counter.
 */
#include <plus4.h>
#include <joystick.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_compress.h"
#include "maco_tiles.h"

#ifndef MACO_CHARSET_ADDR
#define MACO_CHARSET_ADDR 0xE800u
#endif

#define M_ATTR   ((volatile uint8_t *)0x0800u)
#define M_SCREEN ((volatile uint8_t *)0x0C00u)
#define M_CHARS  ((uint8_t *)MACO_CHARSET_ADDR)
#define CELL_W 40
#define CELL_H 25
#define LEVEL_ROW0 2
#define LEVEL_ROWS (CELL_H - LEVEL_ROW0)
#define VBLANK_LINE 204u          /* first raster line below the 25-row window */

#if MACO_COL_ROWS != LEVEL_ROWS
#error "plus4: the asset columns must cover the 23 playfield rows (MACO_CAM_Y 56)"
#endif

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

/* plus4_fast.s */
extern void p4_shift_left(void);
extern void p4_shift_right(void);
extern void p4_write_column(void);
extern void p4_compose(void);
extern const uint8_t *p4_col_tiles, *p4_col_attrs;
extern uint8_t p4_col_x;
extern const uint8_t *p4_comp_src, *p4_comp_under;
extern uint8_t *p4_comp_dst;
extern uint8_t p4_comp_flip;
extern void p4_sprite_cell(void);
extern void p4_restore(void);
extern uint16_t p4_cell_at;
extern uint8_t p4_cell_char, p4_cell_color, p4_chars_hi, p4_dirty_n;
/* Current (faded) TED colour of every background colour slot; read by
   p4_write_column. p4_mirror is the bit-reversal table for flipped sprites. */
uint8_t p4_cur_bg[MACO_BG_PALETTES > 1 ? MACO_BG_PALETTES : 1];
uint8_t p4_mirror[256];
#define cur_bg p4_cur_bg
#define mirror p4_mirror
static uint16_t col_offset[80];         /* world column * 23 */

#define maps maco_level_maps
static uint8_t col_buf[LEVEL_ROWS];
static uint8_t attr_buf[LEVEL_ROWS];
static const uint16_t row40[25] = {
    0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560,
    600, 640, 680, 720, 760, 800, 840, 880, 920, 960
};
uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left, snd_bits;
static uint8_t text_force;
uint8_t p4_cur_spr[MACO_SPR_PALETTES > 1 ? MACO_SPR_PALETTES : 1];   /* read by p4_sprite */
#define cur_spr p4_cur_spr
extern void p4_sprite(void);
extern const uint8_t *p4_spr_frame, *p4_spr_qpal;
extern uint8_t p4_spr_col, p4_spr_row, p4_dyn, p4_dyn_base;

#define MAX_TEXTS 10
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, length; } Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;

typedef struct { uint8_t graph, flip; int16_t x, y; } QueuedSprite;
/* Sprite characters are composited at run time after the background set. */
#define DYN_BASE MACO_BG_TILE_COUNT
#define DYN_CHARS 32
#if MACO_BG_TILE_COUNT + DYN_CHARS > 256
#error "plus4: background characters + 32 sprite characters exceed the 256-character set"
#endif
static QueuedSprite queue[8];
static uint8_t queue_count;
#define dirty_count p4_dirty_n

#ifdef MACO_P4_PROFILE
/* Frame counters in the unused bytes after the 1000-byte character matrix,
   so a RAM dump (or a monitor) reads them at fixed addresses:
   $0FF0 frames drawn, $0FF2 late frames, $0FF4 elapsed frame periods,
   $0FF6 timer ticks per frame (calibrated at start-up). */
#define PROF ((volatile uint16_t *)0x0FF0u)
static uint16_t prof_last, prof_done;
/* $0FE8..$0FEF: ticks from the raster sync to the end of the view update,
   dirty-cell restore, texts and sprites of the last frame. */
#define PMARK(n) (((volatile uint16_t *)0x0FE8u)[n] = (uint16_t)(prof_last - timer3()))
static uint16_t timer3(void) {
    uint8_t hi, lo;
    do { hi = TED.t3_hi; lo = TED.t3_lo; } while (hi != TED.t3_hi);
    return (uint16_t)((hi << 8) | lo);
}
#endif

#ifndef MACO_P4_PROFILE
#define PMARK(n)
#endif

static void wait_vblank(void) {
    /* Leave the window that starts at VBLANK_LINE, then wait for its start:
       exactly one call per displayed frame when the work fits in a frame. */
    while (!(TED.rasterline_hi & 1) && TED.rasterline_lo >= VBLANK_LINE) { }
    while ((TED.rasterline_hi & 1) || TED.rasterline_lo < VBLANK_LINE) { }
}

static void update_colors(void) {
    uint8_t p;
    const uint8_t *bg = &maco_bg_fade[(uint16_t)fade_level * MACO_BG_FADE_STRIDE];
    const uint8_t *spr = &maco_spr_fade[(uint16_t)fade_level * MACO_SPR_FADE_STRIDE];
    for (p = 0; p < MACO_BG_PALETTES; ++p) cur_bg[p] = bg[(uint8_t)(p << 2) + 1];
    for (p = 0; p < MACO_SPR_PALETTES; ++p) cur_spr[p] = spr[(uint8_t)(p << 2) + 1];
    TED.bgcolor = bg[0];
    TED.bordercolor = bg[0];
}

static void put_cell(uint8_t col, uint8_t row, uint8_t tile, uint8_t color) {
    uint16_t at = row40[row] + col;
    M_SCREEN[at] = tile;
    M_ATTR[at] = color;
}

/* Restore one playfield cell from the precomputed columns. */
static void write_cell(uint8_t col, uint8_t row) {
    int16_t wc = loaded_col + col;
    if (loaded_level < MACO_MAP_COUNT && row >= LEVEL_ROW0 && wc >= 0 && wc < 80) {
        uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + (row - LEVEL_ROW0));
        uint8_t meta = maps[loaded_level][row40[wr >> 1] + (uint8_t)(wc >> 1)];
        uint8_t q = (uint8_t)((meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1));
        put_cell(col, row, maco_meta_tile[q], cur_bg[MACO_FONT_PALETTE]);
    } else {
        put_cell(col, row, 0, cur_bg[MACO_FONT_PALETTE]);
    }
}

static void write_column(int16_t wc, uint8_t screen_col) {
    uint8_t row;
    volatile uint8_t *s = M_SCREEN + 80 + screen_col;
    volatile uint8_t *a = M_ATTR + 80 + screen_col;
    if (loaded_level >= MACO_MAP_COUNT || wc < 0 || wc >= 80) {
        uint8_t blank = cur_bg[MACO_FONT_PALETTE];
        for (row = 0; row < LEVEL_ROWS; ++row) { *s = 0; *a = blank; s += 40; a += 40; }
        return;
    }
    {
        const uint8_t *cells = maps[loaded_level];
        uint8_t wx = (uint8_t)(wc >> 1), odd = (uint8_t)(wc & 1), r;
        for (r = 0; r < LEVEL_ROWS; ++r) {
            uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + r);
            uint8_t meta = cells[row40[wr >> 1] + wx];
            col_buf[r] = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | odd];
            attr_buf[r] = MACO_FONT_PALETTE;
        }
        p4_col_tiles = col_buf;
        p4_col_attrs = attr_buf;
        p4_col_x = screen_col;
        p4_write_column();
    }
}

static void draw_view(int16_t first) {
    uint8_t col;
    loaded_col = first;
    for (col = 0; col < CELL_W; ++col) write_column(first + col, col);
}

#define restore_dirty() p4_restore()   /* puts back the cells saved under the sprites */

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
    /* Text can sit over the playfield (title screen): restore the map cells. */
    while (n-- && col < CELL_W) write_cell(col++, row);
}

static void draw_texts(void) {
    uint8_t i;
    uint8_t ink = cur_bg[MACO_FONT_PALETTE];
    Text *t = texts, *sh = shown;
    for (i = text_count; i < shown_count; ++i) clear_text_entry(&shown[i]);
    /* Walk both arrays with pointers: cc65 multiplies for every texts[i]. */
    for (i = 0; i < text_count; ++i, ++t, ++sh) {
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        uint8_t start_col = col;
        char digits[7];
        const char *s = t->text;
        uint8_t pad = 0, old_len;
        volatile uint8_t *scr, *att;
        if (row >= CELL_H) { t->length = 0; *sh = *t; continue; }
        if (!text_force && i < shown_count &&
            t->text == sh->text && t->value == sh->value &&
            t->x == sh->x && t->y == sh->y && t->is_int == sh->is_int) {
            t->length = sh->length;
            continue;
        }
        /* Same place as before (a changing number): overwrite in place and
           only restore the cells the shorter new text no longer covers. */
        old_len = (i < shown_count && sh->x == t->x && sh->y == t->y) ? sh->length : 0;
        if (i < shown_count && sh->length && !old_len) clear_text_entry(sh);
        if (t->is_int) {
            /* Repeated subtraction: cc65's 16-bit division costs ~400 cycles. */
            static const uint16_t p10[4] = {10000, 1000, 100, 10};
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
        scr = M_SCREEN + row40[row] + col;
        att = M_ATTR + row40[row] + col;
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            /* cc65 encodes Plus/4 string literals in PETSCII: A..Z = 0xC1..0xDA */
            if (c >= 0xC1u && c <= 0xDAu) c = (uint8_t)(c - 0x80u);
            else if (c >= 0x61u && c <= 0x7Au) c = (uint8_t)(c - 0x20u);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            *scr++ = (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST);
            *att++ = ink;
            col++;
            if (pad) pad--;
        }
        while (pad-- && col < CELL_W) { *scr++ = 0; *att++ = ink; col++; }
        t->length = (uint8_t)(col - start_col);
        while (t->length < old_len && col < CELL_W && col < start_col + old_len) write_cell(col++, row);
        *sh = *t;
    }
    shown_count = text_count;
}

/* Erase shown texts that sit on the scrolling playfield; returns 1 if any
   was erased (they are redrawn by draw_texts with text_force set). */
static uint8_t scrub_playfield_texts(void) {
    uint8_t i, any = 0;
    for (i = 0; i < shown_count; ++i) {
        if (shown[i].length && shown[i].y >= LEVEL_ROW0 * 8) {
            clear_text_entry(&shown[i]);
            any = 1;
        }
    }
    if (any) text_force = 1;
    return any;
}

static void apply_fade(void) {
    update_colors();
    text_force = 1;
    if (loaded_level < 2) loaded_level = 254;     /* repaint with the new colours */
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

/* TED voice 1 ($FF0E + $FF12 bits 0-1) plays music, voice 2 ($FF0F/$FF10)
   effects; $FF11 = voice enables (bits 4/5) and volume 0..8. */
static void ted_tone(uint8_t ch, uint16_t reg) {
    if (!ch) {
        if (reg) {
            TED.snd1_freq_lo = (uint8_t)reg;
            TED.misc = (uint8_t)((TED.misc & 0xF8u) | ((reg >> 8) & 3u));   /* bit 2 = 0: RAM charset */
            snd_bits |= 0x10;
        } else {
            snd_bits &= (uint8_t)~0x10;
        }
    } else {
        if (reg) {
            TED.snd2_freq_lo = (uint8_t)reg;
            TED.snd2_freq_hi = (uint8_t)((reg >> 8) & 3u);
            snd_bits |= 0x20;
        } else {
            snd_bits &= (uint8_t)~0x20;
        }
    }
    TED.snd_ctrl = (uint8_t)(snd_bits | (snd_bits ? 8 : 0));
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    ted_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; ted_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; ted_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    ted_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        ted_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; ted_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; ted_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

static void upload_graphics(void) {
    const uint8_t *src = MACO_BG_TILES;
    uint8_t *dst = M_CHARS;
    uint16_t n, size = (uint16_t)MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES;
    for (n = 0; n < size; ++n) dst[n] = src[n];
    for (; n < 256 * 8; ++n) dst[n] = 0;
    for (n = 0; n < 80; ++n) col_offset[n] = (uint16_t)(n * LEVEL_ROWS);
    for (n = 0; n < 256; ++n) {             /* bit-reversal table for mirrored sprites */
        uint8_t v = (uint8_t)n, r = 0, b;
        for (b = 0; b < 8; ++b) { r = (uint8_t)((r << 1) | (v & 1)); v >>= 1; }
        mirror[n] = r;
    }
}

void plat_init(void) {
    uint16_t i;
    /* No TED interrupts: the KERNAL IRQ would rewrite the video registers. */
    __asm__("sei");
    TED.imr = 0;
    TED.irr = 0xFF;
    __asm__("cli");
    maco_unpack_rom();
    maco_prepare_tiles();
    upload_graphics();
    p4_chars_hi = (uint8_t)(MACO_CHARSET_ADDR >> 8);
    loaded_level = 0xFF;
    loaded_col = -1;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = dirty_count = 0;
    music_on = sfx_on = 0;
    snd_bits = 0;
    TED.snd_ctrl = 0;

    /* Hires text mode, 25 rows / 40 columns, no hardware reverse (all 256
       characters), RAM character set at MACO_CHARSET_ADDR. */
    TED.vscroll = 0x1B;
    TED.hscroll = (uint8_t)((TED.hscroll & 0x40u) | 0x88u);
    TED.misc &= 0xF8u;
    TED.char_addr = (uint8_t)((TED.char_addr & 0x03u) | (uint8_t)(MACO_CHARSET_ADDR >> 8));
    TED.video_addr = (uint8_t)((TED.video_addr & 0x07u) | 0x08u);
    update_colors();
    for (i = 0; i < 1000; ++i) { M_SCREEN[i] = 0; M_ATTR[i] = 0; }
    joy_install(joy_static_stddrv);
#ifdef MACO_P4_PROFILE
    TED.t3_lo = 0xFF;
    TED.t3_hi = 0xFF;
    wait_vblank();
    prof_last = timer3();
    wait_vblank();
    i = timer3();
    PROF[3] = (uint16_t)(prof_last - i);
    prof_last = i;
    PROF[0] = PROF[1] = PROF[2] = 0;
    PROF[4] = PROF[5] = PROF[6] = PROF[7] = 0;
    prof_done = i;
#endif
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
    QueuedSprite *qs;
    if (graph > MACO_SPRITE_ID_MAX || queue_count == 8) return;
    qs = &queue[queue_count++];
    qs->graph = graph;
    qs->flip = flip;
    qs->x = x;
    qs->y = y;
}

/* Software sprites: each visible 8x8 quarter is composited into one of
   DYN_CHARS RAM characters (background character OR sprite bits, optionally
   mirrored), so the map shows through the transparent pixels. The cell takes
   the quarter's TED colour. */
static void draw_sprites(void) {
    uint8_t n;
    QueuedSprite *qs = queue;
    p4_dyn = 0;
    p4_dyn_base = DYN_BASE;
    p4_comp_dst = M_CHARS + ((uint16_t)DYN_BASE << 3);
    for (n = 0; n < queue_count; ++n, ++qs) {
        uint8_t slot = maco_sprite_slot[qs->graph];
        int16_t c0, r0;
        if (slot == 0xFF) continue;
        /* Nearest character cell; the playfield starts LEVEL_ROW0 rows down.
           p4_sprite clips per quarter (column -1 wraps to 255). */
        c0 = (qs->x + 4) >> 3;
        r0 = ((qs->y + 4) >> 3) + LEVEL_ROW0;
        if (c0 < -1 || c0 >= CELL_W || r0 < LEVEL_ROW0 - 1 || r0 >= CELL_H) continue;
        p4_spr_col = (uint8_t)c0;
        p4_spr_row = (uint8_t)r0;
        p4_spr_frame = MACO_SPRITE_TILES + ((uint16_t)maco_sprite_base[slot] << 3);
        p4_spr_qpal = &maco_sprite_qpal[(uint8_t)(slot << 2)];
        p4_comp_flip = qs->flip;
        p4_sprite();                        /* plus4_fast.s: up to four composited cells */
        if (p4_dyn == DYN_CHARS) return;
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? (uint8_t)(maco_platform_level & 1) : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, pad, next;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    {
        Text *a = texts, *b = shown;
        for (i = 0; i < text_count && !text_changed; ++i, ++a, ++b) {
            if (a->text != b->text || a->value != b->value || a->x != b->x ||
                a->y != b->y || a->is_int != b->is_int) text_changed = 1;
        }
    }
#ifdef MACO_P4_PROFILE
    {
        /* $0FF8 game ticks of the last frame (end of the previous platform
           pass to here), $0FFA platform ticks after the raster sync,
           $0FFC / $0FFE their maxima. One tick = 1/886724 s. */
        uint16_t game = (uint16_t)(prof_done - timer3());
        PROF[4] = game;
        if (game > PROF[6]) PROF[6] = game;
    }
#endif
    wait_vblank();
#ifdef MACO_P4_PROFILE
    {
        uint16_t now = timer3();
        uint16_t elapsed = (uint16_t)(prof_last - now);
        uint16_t period = PROF[3];
        uint8_t frames = 1;
        prof_last = now;
        while (period && elapsed > period + (period >> 1)) { elapsed -= period; frames++; }
        PROF[0]++;
        PROF[2] += frames;
        if (frames > 1) PROF[1]++;
    }
#endif
    if (level != loaded_level || first != loaded_col) {
        if (level != loaded_level) {
            uint8_t c, blank = cur_bg[MACO_FONT_PALETTE];
            loaded_level = level;
            loaded_col = -1;
            dirty_count = 0;
            /* A new screen repaints the playfield; clear the HUD rows and
               redraw every text instead of erasing stale entries. */
            for (c = 0; c < CELL_W; ++c) { put_cell(c, 0, 0, blank); put_cell(c, 1, 0, blank); }
            shown_count = 0;
            text_force = 1;
            text_changed = 1;
        }
        if (!tiled) draw_view(0);
        else if (loaded_col < 0) draw_view(first);
        else if (first == loaded_col + 1 || first == loaded_col - 1) {
            /* The block move carries everything in rows 2..24 along: put the
               map back under the old sprites and playfield texts first. */
            restore_dirty();
            if (scrub_playfield_texts()) text_changed = 1;
            if (first > loaded_col) {
                p4_shift_left();
                loaded_col = first;
                write_column(first + CELL_W - 1, CELL_W - 1);
            } else {
                p4_shift_right();
                loaded_col = first;
                write_column(first, 0);
            }
        } else draw_view(first);
    }
    PMARK(0);
    restore_dirty();
    PMARK(1);
    if (text_changed) { draw_texts(); text_force = 0; }
    PMARK(2);
    draw_sprites();
    PMARK(3);
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    pad = (uint8_t)(joy_read(JOY_1) | joy_read(JOY_2));
    next = 0;
    if (JOY_LEFT(pad)) next |= 1;
    if (JOY_RIGHT(pad)) next |= 2;
    if (JOY_UP(pad)) next |= 4;
    if (JOY_DOWN(pad)) next |= 8;
    if (JOY_BTN_1(pad)) next |= 16 | 32 | 64;
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
#ifdef MACO_P4_PROFILE
    prof_done = timer3();
    {
        uint16_t plat = (uint16_t)(prof_last - prof_done);
        PROF[5] = plat;
        if (plat > PROF[7]) PROF[7] = plat;
    }
#endif
}

void plat_clear_scene(void) { if (loaded_level < 2) loaded_level = 254; dirty_count = 0; }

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
