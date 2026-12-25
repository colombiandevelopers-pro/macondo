/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Dragon 32/64: MC6847 PMODE 4 (256x192, 1 bit per pixel), 6-bit DAC tones,
 * PIA keyboard matrix. Built with CMOC (6809), runs from RAM.
 *
 * Memory map (Dragon 32, 32 KiB RAM, BASIC ROM never called):
 *   $0400-$05FF  text page filled with $80 (black semigraphics): shown while
 *                the screen is faded out
 *   $0600-$1DFF  PMODE 4 bitmap, 32 bytes per line, 192 lines
 *   $1E00-       program (code, data, BSS), C stack below $7F00
 *
 * Video: rows 0-1 (lines 0..15) HUD, rows 2..23 (lines 16..191) playfield =
 * world rows 8..29 (MACO_CAM_Y 64), 32 tile columns of 8 pixels. The 640x240
 * world streams from precomputed columns; a per-cell shadow makes each view
 * update (8-pixel coarse scroll, level change) redraw only the cells whose
 * tile changes (dragon_fast.s drg_sync_col).
 *
 * Sprites: 16x16, 1 bit per pixel, ORed into the bitmap (no mask; the sky is
 * black), pixel-exact: MUL shifts the rows into three bytes; the bytes
 * underneath are saved and put back in reverse order.
 * Fades: 1-bit video has no intermediate levels, so the display is switched to
 * the black text page while the fade level is below 4.
 * Timing: IRQ masked; frames are paced on the PIA0 CB1 field sync (50 Hz PAL);
 * the idle time of the wait loop clocks the DAC square wave.
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_autoinput.h"

#define VID_BASE 0x0600u
#define TEXT_PAGE 0x0400u
#define LINES 192
#define TCOLS 32
#define CELL_H 24
#define LEVEL_ROW0 2
#define LEVEL_ROWS 22
#define LEVEL_LINE0 16

#define PIA0_PA (*(volatile uint8_t *)0xFF00u)
#define PIA0_CRA (*(volatile uint8_t *)0xFF01u)
#define PIA0_PB (*(volatile uint8_t *)0xFF02u)
#define PIA0_CRB (*(volatile uint8_t *)0xFF03u)
#define PIA1_PA (*(volatile uint8_t *)0xFF20u)
#define PIA1_CRA (*(volatile uint8_t *)0xFF21u)
#define PIA1_PB (*(volatile uint8_t *)0xFF22u)
#define PIA1_CRB (*(volatile uint8_t *)0xFF23u)
#define SAM(addr) (*(volatile uint8_t *)(addr) = 0)
#define IRQ_HOOK ((volatile uint8_t *)0x010Cu)   /* ROM IRQ vector jumps here */

/* Keyboard matrix: (strobed PIA0 port B column, port A row bit) of each key. */
#include "dragon_keys.h"

#if MACO_COL_ROWS != LEVEL_ROWS
#error "dragon: the asset columns must cover the 22 playfield rows (MACO_CAM_Y 64)"
#endif

/* dragon_fast.s parameters. */
const uint8_t *drg_tbase;
uint8_t *drg_dst;
const uint8_t *drg_src;
uint8_t *drg_shd;
uint8_t *drg_save;
uint8_t drg_tile, drg_rows, drg_fac, drg_flags, drg_elapsed, drg_burst;
uint8_t drg_t[8];
uint16_t drg_words, drg_fillw, drg_period, drg_ticks, drg_last;
extern void drg_di(void);
extern void drg_ei(void);
extern void drg_irq(void);
extern void drg_cell(void);
extern void drg_sync_col(void);
extern void drg_sprite(void);
extern void drg_unsprite(void);
extern void drg_fill(void);
extern void drg_wait_vsync(void);

#define maps maco_level_maps
static uint8_t col_buf[LEVEL_ROWS];
static const uint16_t row40[15] = {0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560};
static const uint16_t p10[4] = {10000, 1000, 100, 10};
static const uint8_t col_mask[8] = {1, 2, 4, 8, 16, 32, 64, 128};
static uint8_t shadow[TCOLS * LEVEL_ROWS];   /* tile shown in each playfield cell, column-major */
static uint8_t blank_column[LEVEL_ROWS];
static uint16_t col_offset[80];
static const uint8_t fac_tab[8] = {1, 128, 64, 32, 16, 8, 4, 2};
static uint16_t line_addr[LINES];
static uint16_t frame_off[MACO_SPRITE_FRAME_COUNT];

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
typedef struct { uint8_t *dst; uint8_t rows, flags, qi; uint8_t bytes[48]; } SavedSprite;
static SavedSprite saved[8];
static uint8_t saved_count;

/* Speed counters read by build/dragon_run.py through XRoar's GDB stub
   (addresses from the link map): frames drawn, late frames (more than one
   50 Hz field since the previous frame) and elapsed fields. */
uint16_t drg_prof_frames, drg_prof_late, drg_prof_fields;

static void copy_text(Text *to, const Text *from) {
    to->text = from->text; to->value = from->value; to->x = from->x; to->y = from->y;
    to->is_int = from->is_int; to->length = from->length;
}

static void draw_tile(uint8_t col, uint8_t row, uint8_t tile) {
    drg_dst = (uint8_t *)(VID_BASE + ((uint16_t)row << 8) + col);
    drg_tile = tile;
    drg_cell();
}

/* Restore one cell: map tile on the playfield, blank in the HUD. */
static void write_cell(uint8_t col, uint8_t row) {
    int16_t wc = loaded_col + col;
    uint8_t tile = 0;
    if (row >= LEVEL_ROW0 && loaded_level < MACO_MAP_COUNT && wc >= 0 && wc < 80) {
        uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + (row - LEVEL_ROW0));
        uint8_t meta = maps[loaded_level][row40[wr >> 1] + (uint8_t)(wc >> 1)];
        tile = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | (uint8_t)(wc & 1)];
    }
    if (row >= LEVEL_ROW0) shadow[(uint16_t)col * LEVEL_ROWS + (uint8_t)(row - LEVEL_ROW0)] = tile;
    draw_tile(col, row, tile);
}

static void sync_view(int16_t first) {
    uint8_t col;
    loaded_col = first;
    drg_rows = LEVEL_ROWS;
    for (col = 0; col < TCOLS; ++col) {
        int16_t wc = first + col;
        if (loaded_level < MACO_MAP_COUNT && wc >= 0 && wc < 80) {
            const uint8_t *cells = maps[loaded_level];
            uint8_t wx = (uint8_t)(wc >> 1), odd = (uint8_t)(wc & 1), r;
            for (r = 0; r < LEVEL_ROWS; ++r) {
                uint8_t wr = (uint8_t)((30 - LEVEL_ROWS) + r);
                uint8_t meta = cells[row40[wr >> 1] + wx];
                col_buf[r] = maco_meta_tile[(meta << 2) | ((wr & 1) << 1) | odd];
            }
            drg_src = col_buf;
        } else {
            drg_src = blank_column;
        }
        drg_shd = shadow + (uint16_t)col * LEVEL_ROWS;
        drg_dst = (uint8_t *)(VID_BASE + ((uint16_t)LEVEL_ROW0 << 8) + col);
        drg_sync_col();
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
            /* A text cell on the playfield no longer matches its map tile. */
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

/* Before a view update: mark the playfield cells under shown texts as stale
   so drg_sync_col repaints the map there; the texts are drawn again. */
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

/* ---- video mode (SAM + VDG) ---- */
static void video_graphics(void) {
    PIA1_PB = (uint8_t)((PIA1_PB & 7u) | 0xF8u);    /* A/G, GM2..GM0 = PMODE 4, CSS = 1 (buff) */
    SAM(0xFFC0u); SAM(0xFFC3u); SAM(0xFFC5u);        /* V = 6 (RG6) */
    SAM(0xFFC7u); SAM(0xFFC9u);                      /* display base $0600 */
}
static void video_blank(void) {
    PIA1_PB = (uint8_t)(PIA1_PB & 7u);               /* alphanumeric */
    SAM(0xFFC0u); SAM(0xFFC2u); SAM(0xFFC4u);        /* V = 0 */
    SAM(0xFFC6u); SAM(0xFFC9u);                      /* display base $0400 */
}
static void apply_fade(void) {
    uint8_t blank = fade_level < 4;
    if (blank != blanked) {
        blanked = blank;
        if (blank) video_blank(); else video_graphics();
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

/* Audio: music and effects share the DAC; the effect has priority. */
static void set_tone(void) {
    uint16_t p = 0;
    if (sfx_on) p = maco_sfx_period[sfx_pos];
    else if (music_on) p = maco_music_period[music_pos];
    drg_period = p;
    if (p) {
        uint16_t b = (uint16_t)(2000u / (uint16_t)(8u * p + 29u));
        drg_burst = (uint8_t)(b < 2u ? 2u : b > 120u ? 120u : b);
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
    uint16_t i;
    drg_di();
    drg_tbase = maco_dragon_tiles;
    /* PIA0: keyboard columns are outputs on port B, rows inputs on port A; CA2/CB2
       low select the DAC as analog source. PIA1: DAC on port A bits 2..7, sound on. */
    PIA0_CRA = 0x30u; PIA0_PA = 0x00u; PIA0_CRA = 0x34u;
    PIA0_CRB = 0x30u; PIA0_PB = 0xFFu; PIA0_CRB = 0x34u;
    PIA1_CRA = 0x30u; PIA1_PA = 0xFCu; PIA1_CRA = 0x34u;
    PIA1_PA = 0x00u;
    PIA1_CRB = 0x3Cu;
    drg_words = 256u; drg_fillw = 0x8080u;
    drg_dst = (uint8_t *)TEXT_PAGE; drg_fill();      /* black semigraphics text page */
    drg_words = 3072u; drg_fillw = 0u;
    drg_dst = (uint8_t *)VID_BASE; drg_fill();       /* empty bitmap */
    for (i = 0; i < 80; ++i) col_offset[i] = (uint16_t)(i * LEVEL_ROWS);
    for (i = 0; i < LINES; ++i) line_addr[i] = (uint16_t)(VID_BASE + i * 32u);
    for (i = 0; i < MACO_SPRITE_FRAME_COUNT; ++i) frame_off[i] = (uint16_t)(i * 64u);
    for (i = 0; i < LEVEL_ROWS; ++i) blank_column[i] = 0;
    maco_unpack_rom();
    loaded_level = 0xFF;
    loaded_col = -1;
    for (i = 0; i < sizeof(shadow); ++i) shadow[i] = 0xFF;
    fade_level = fade_target = 8;
    fade_count = 0;
    blanked = 255;
    apply_fade();
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = saved_count = 0;
    music_on = sfx_on = 0;
    drg_period = 0;
    drg_prof_frames = drg_prof_late = drg_prof_fields = 0;
    /* 50 Hz field-sync IRQ: JMP drg_irq at the RAM hook $010C, PIA0 CB1 enabled. */
    IRQ_HOOK[0] = 0x7E;
    IRQ_HOOK[1] = (uint8_t)((uint16_t)drg_irq >> 8);
    IRQ_HOOK[2] = (uint8_t)(uint16_t)drg_irq;
    drg_ticks = drg_last = 0;
    (void)PIA0_PB;
    PIA0_CRB = 0x35u;                                /* CB1 IRQ on, CB2 low, data register */
    drg_ei();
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

/* Sprites that did not change keep their pixels: when the view and the texts
   stay the same, the leading queue entries identical to the previous frame
   (gems between animation steps, an idle hero) are neither restored nor
   redrawn. Later sprites are restored in reverse order, so the saved bytes of
   the kept ones stay valid. */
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
        drg_dst = s->dst;
        drg_rows = s->rows;
        drg_flags = s->flags;
        drg_save = s->bytes;
        drg_unsprite();
    }
}

/* x, y = sprite centre in view coordinates (playfield line 0 = screen line 16). */
/* CMOC turns variable shifts and 16-bit multiplies into library calls, so the
   per-sprite setup uses small tables instead (shift factor, clip flags, line
   addresses, sprite frame offsets). */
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
        if (top >= LINES || top <= LEVEL_LINE0 - 16 || left <= -16 || left >= 256) continue;
        shift = (uint8_t)left & 7u;
        c = (int8_t)(left >> 3);
        if (!shift) c--;
        drg_fac = fac_tab[shift];
        if (c >= 0 && c <= TCOLS - 3) flags = 7;
        else {
            flags = 0;
            if (c >= 0 && c < TCOLS) flags = 1;
            if (c + 1 >= 0 && c + 1 < TCOLS) flags |= 2;
            if (c + 2 >= 0 && c + 2 < TCOLS) flags |= 4;
        }
        first = 0;
        rows = 16;
        if ((uint8_t)top < LEVEL_LINE0 || top < 0) { first = (uint8_t)(LEVEL_LINE0 - (uint8_t)top); rows = (uint8_t)(16 - first); }
        else if ((uint8_t)top > LINES - 16) rows = (uint8_t)(LINES - (uint8_t)top);
        s->dst = (uint8_t *)(line_addr[(uint8_t)top + first] + c);
        s->rows = rows;
        s->flags = flags;
        s->qi = qi;
        drg_dst = s->dst;
        drg_rows = rows;
        drg_flags = flags;
        drg_save = s->bytes;
        drg_src = maco_dragon_sprites + frame_off[maco_sprite_base[slot]] + (qs->flip ? 32u : 0u) + first + first;
        drg_sprite();
        ++s;
        ++saved_count;
    }
}

/* PIA0 matrix: strobe column on port B (active low), read rows on port A.
   Right joystick fire button = port A bit 0 with no column strobed. */
static uint8_t scan_column(uint8_t column) {
    PIA0_PB = (uint8_t)~col_mask[column];
    return (uint8_t)(~PIA0_PA & 0x7Fu);
}
static uint8_t read_keys(void) {
    uint8_t keys = 0, rows;
    rows = scan_column(DRAGON_COL_UP);    if (rows & DRAGON_ROW_UP) keys |= 4;
    rows = scan_column(DRAGON_COL_DOWN);  if (rows & DRAGON_ROW_DOWN) keys |= 8;
    rows = scan_column(DRAGON_COL_LEFT);  if (rows & DRAGON_ROW_LEFT) keys |= 1;
    rows = scan_column(DRAGON_COL_RIGHT); if (rows & DRAGON_ROW_RIGHT) keys |= 2;
    rows = scan_column(DRAGON_COL_SPACE); if (rows & DRAGON_ROW_SPACE) keys |= 16;
    rows = scan_column(DRAGON_COL_ENTER); if (rows & DRAGON_ROW_ENTER) keys |= 64;
    rows = scan_column(DRAGON_COL_BREAK); if (rows & DRAGON_ROW_BREAK) keys |= 32;
    PIA0_PB = 0xFFu;
    if (!(PIA0_PA & 1u)) keys |= 16 | 64;            /* right joystick button */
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
    /* Pace on the field sync; the wait loop plays the DAC tone. */
    drg_wait_vsync();
    drg_prof_frames++;
    drg_prof_fields += drg_elapsed;
    if (drg_elapsed > 1) drg_prof_late++;
    keep = (level == loaded_level && first == loaded_col && !text_changed) ? unchanged_prefix() : 0;
    restore_sprites();
    if (level != loaded_level) {
        uint8_t c;
        loaded_level = level;
        for (c = 0; c < TCOLS; ++c) { draw_tile(c, 0, 0); draw_tile(c, 1, 0); }
        shown_count = 0;
        text_force = 1;
        text_changed = 1;
        loaded_col = -1;
    }
    if (first != loaded_col) {
        if (scrub_playfield_texts()) text_changed = 1;
        sync_view(tiled ? first : 0);
    }
    if (text_changed) { draw_texts(); text_force = 0; }
    draw_sprites();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_fade();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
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
