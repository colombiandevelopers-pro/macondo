/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Oric Atmos: 240x200 HIRES with serial attributes, AY-3-8912 tones,
 * keyboard matrix input.
 *
 * HIRES memory: 200 lines x 40 bytes at $A000. A byte with bit 6 set holds
 * six pixels (bit 5 leftmost); a byte with bit 6 clear is an attribute that
 * occupies its 6-pixel cell (drawn in the paper colour) and changes the ink
 * (0..7) or paper (16..23) for the rest of the scanline. Every line starts
 * with ink 7 / paper 0.
 *
 * Colour plan (documented in LEVEL2_PORTS.md):
 *   column 0 = paper attribute (sky colour), column 1 = ink attribute of the
 *   line, columns 2..39 = 38 tile columns. One ink per scanline: the asset
 *   generator picks, for every world line, the most frequent map colour on
 *   that line (maco_oric_ink_N); sprites and texts on a line use its ink.
 *   Fades rewrite only the 400 attribute bytes.
 *
 * Layout: rows 0-1 (lines 0..15) HUD, rows 2..24 (lines 16..199) playfield =
 * world rows 7..29 (MACO_CAM_Y 56). Each world tile column (8 script pixels)
 * is one 6-pixel byte column, so the view covers 38 x 8 = 304 script pixels.
 * The 640x240 world streams from precomputed columns; a per-cell shadow
 * makes every view update (scroll, level change) redraw only the cells
 * whose tile changes (oric_fast.s or_sync_col).
 *
 * Sprites: 12x16 OR-drawn software sprites (pre-mirrored frames), pixel
 * exact vertically, snapped to the 6-pixel byte grid horizontally; the bytes
 * underneath are saved and restored in reverse order.
 *
 * Timing: the ROM IRQ handler is replaced by a VIA timer-1 tick at 50 Hz;
 * the game paces itself on that tick. The bottom three text lines ($BF68)
 * use the font copied to the HIRES-mode character set at $9800 (status line
 * of profile builds).
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_autoinput.h"

#define HIRES_BASE 0xA000u
#define HIRES ((volatile uint8_t *)HIRES_BASE)
#define TEXT_ROWS ((volatile uint8_t *)0xBF68u)   /* 3 text rows below the bitmap */
#define CHARSET ((uint8_t *)0x9800u)              /* HIRES-mode standard charset */
#define MODE_ATTR (*(volatile uint8_t *)0xBFDFu)  /* last text cell: 30 = HIRES 50 Hz */
#define LINES 200
#define COL0 2                 /* first tile column (0 = paper, 1 = ink) */
#define TCOLS 38               /* tile columns */
#define CELL_H 25
#define LEVEL_ROW0 2
#define LEVEL_ROWS 23
#define LEVEL_LINE0 16

#define VIA_ACR (*(volatile uint8_t *)0x030Bu)
#define VIA_IER (*(volatile uint8_t *)0x030Eu)
#define VIA_IFR (*(volatile uint8_t *)0x030Du)
#define VIA_T1CL (*(volatile uint8_t *)0x0304u)
#define VIA_T1CH (*(volatile uint8_t *)0x0305u)
#define VIA_T1LL (*(volatile uint8_t *)0x0306u)
#define VIA_T1LH (*(volatile uint8_t *)0x0307u)
#define VIA_DDRA (*(volatile uint8_t *)0x0303u)
#define VIA_DDRB (*(volatile uint8_t *)0x0302u)
#define VIA_PCR (*(volatile uint8_t *)0x030Cu)
#define IRQ_JMP ((volatile uint8_t *)0x0244u)
#define FRAME_CYCLES 20000u    /* 50 Hz at 1 MHz */

#if MACO_COL_ROWS != LEVEL_ROWS
#error "oric: the asset columns must cover the 23 playfield rows (MACO_CAM_Y 56)"
#endif

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

/* oric_fast.s */
extern const uint8_t *or_src;
extern uint8_t *or_shd, *or_save;
extern uint16_t or_dst;
extern uint8_t or_tile, or_rows, or_mask, or_ay_reg;
extern volatile uint16_t or_ticks;
extern void or_sync_col(void);
extern void or_cell(void);
extern void or_sprite(void);
extern void or_unsprite(void);
extern void or_irq(void);
extern void __fastcall__ or_ay_write(uint8_t value);
extern uint8_t or_read_keys(void);

#define maps maco_level_maps
static uint8_t col_buf[LEVEL_ROWS];
static const uint8_t *const level_ink[2] = {maco_oric_ink_0, maco_oric_ink_1};
static const uint16_t row40[15] = {0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560};
static uint16_t line_addr[LINES];
static uint8_t ink_line[LINES];           /* unfaded ink of every scanline */
static uint8_t shadow[TCOLS * LEVEL_ROWS]; /* tile shown in each playfield cell, column-major */
static const uint8_t blank_column[LEVEL_ROWS];
static uint16_t col_offset[80];

uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static int16_t loaded_col = -1;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force;
static uint16_t last_tick;

#define MAX_TEXTS 10
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, length; } Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;

typedef struct { uint8_t graph, flip; int16_t x, y; } QueuedSprite;
static QueuedSprite queue[8];
static uint8_t queue_count;
typedef struct { uint16_t dst; uint8_t rows, mask; uint8_t bytes[32]; } SavedSprite;
static SavedSprite saved[8];
static uint8_t saved_count;

#ifdef MACO_ORIC_PROFILE
/* Page 4 counters (also shown on the status line every 25 frames):
   $0400 frames drawn, $0402 late frames (more than one 50 Hz tick since the
   previous frame), $0404 elapsed 50 Hz ticks. */
#define PROF ((volatile uint16_t *)0x0400u)
static uint8_t prof_show;
static void status_number(uint8_t col, uint16_t v) {
    uint8_t i;
    for (i = 0; i < 5; ++i) { TEXT_ROWS[col + 4 - i] = (uint8_t)('0' + v % 10u); v /= 10u; }
}
#endif

static uint16_t ticks(void) {
    uint16_t t;
    __asm__("sei");
    t = or_ticks;
    __asm__("cli");
    return t;
}

static uint8_t faded(uint8_t color) {
    return maco_oric_fade[(uint8_t)(fade_level << 3) + (color & 7)];
}

/* Paper and ink attributes of every line (columns 0 and 1). */
static void apply_attrs(void) {
    uint8_t line;
    uint8_t paper = (uint8_t)(16 + faded(MACO_ORIC_PAPER));
    for (line = 0; line < LINES; ++line) {
        volatile uint8_t *p = (volatile uint8_t *)line_addr[line];
        p[0] = paper;
        p[1] = faded(ink_line[line]);
    }
}

static void set_level_inks(uint8_t level) {
    uint8_t line;
    for (line = 0; line < LEVEL_LINE0; ++line) ink_line[line] = MACO_ORIC_TEXT_INK;
    for (line = LEVEL_LINE0; line < LINES; ++line)
        ink_line[line] = level < 2 ? level_ink[level][line - LEVEL_LINE0] : MACO_ORIC_TEXT_INK;
}

static void draw_tile(uint8_t col, uint8_t row, uint8_t tile) {
    or_dst = line_addr[(uint8_t)(row << 3)] + COL0 + col;
    or_tile = tile;
    or_cell();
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
            or_src = col_buf;
        } else {
            or_src = blank_column;
        }
        or_shd = shadow + (uint16_t)col * LEVEL_ROWS;
        or_dst = line_addr[LEVEL_LINE0] + COL0 + col;
        or_sync_col();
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
    for (i = text_count; i < shown_count; ++i) clear_text_entry(&shown[i]);
    for (i = 0; i < text_count; ++i, ++t, ++sh) {
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t row = t->y < 0 ? 0 : (uint8_t)(t->y >> 3);
        uint8_t start_col = col, old_len, pad = 0;
        char digits[7];
        const char *s = t->text;
        if (row >= CELL_H) { t->length = 0; *sh = *t; continue; }
        if (!text_force && i < shown_count &&
            t->text == sh->text && t->value == sh->value &&
            t->x == sh->x && t->y == sh->y && t->is_int == sh->is_int) {
            t->length = sh->length;
            continue;
        }
        old_len = (i < shown_count && sh->x == t->x && sh->y == t->y) ? sh->length : 0;
        if (i < shown_count && sh->length && !old_len) clear_text_entry(sh);
        if (t->is_int) {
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
        *sh = *t;
    }
    shown_count = text_count;
}

/* Before a view update: mark the playfield cells under shown texts as stale
   so or_sync_col repaints the map there; the texts are drawn again. */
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

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    apply_attrs();
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* AY-3-8912: channel A = music, channel B = effects. */
static void ay(uint8_t reg, uint8_t value) { or_ay_reg = reg; or_ay_write(value); }
static void ay_tone(uint8_t ch, uint16_t period) {
    uint8_t base = (uint8_t)(ch << 1);
    if (period) {
        ay(base, (uint8_t)period);
        ay((uint8_t)(base + 1), (uint8_t)((period >> 8) & 15u));
        ay((uint8_t)(8 + ch), 12);
    } else {
        ay((uint8_t)(8 + ch), 0);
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
    uint8_t line;
    /* Replace the ROM IRQ (keyboard scan, cursor) with a 50 Hz VIA tick. */
    __asm__("sei");
    VIA_IER = 0x7F;
    VIA_ACR = (uint8_t)((VIA_ACR & 0x3Fu) | 0x40u);       /* timer 1 free-running */
    VIA_T1LL = (uint8_t)(FRAME_CYCLES - 2u);
    VIA_T1LH = (uint8_t)((FRAME_CYCLES - 2u) >> 8);
    VIA_T1CL = (uint8_t)(FRAME_CYCLES - 2u);
    VIA_T1CH = (uint8_t)((FRAME_CYCLES - 2u) >> 8);
    IRQ_JMP[0] = 0x4C;                                     /* JMP or_irq */
    IRQ_JMP[1] = (uint8_t)((uint16_t)or_irq);
    IRQ_JMP[2] = (uint8_t)((uint16_t)or_irq >> 8);
    VIA_IFR = 0x7F;
    VIA_IER = 0xC0;                                        /* timer 1 only */
    VIA_DDRA = 0xFF;
    VIA_DDRB = 0xF7;
    VIA_PCR = 0xDD;
    __asm__("cli");

    for (line = 0; line < LINES; ++line) line_addr[line] = (uint16_t)(HIRES_BASE + (uint16_t)line * 40u);
    for (i = 0; i < 80; ++i) col_offset[i] = (uint16_t)(i * LEVEL_ROWS);
    for (i = 0; i < 8000u; ++i) HIRES[i] = 0x40;          /* empty pixel bytes */
    /* Font for the three text rows under the bitmap (status line). */
    for (i = 0; i < MACO_FONT_COUNT; ++i) {
        uint8_t k;
        for (k = 0; k < 8; ++k)
            CHARSET[((MACO_FONT_FIRST + i) << 3) + k] =
                (uint8_t)(maco_oric_planes[(uint16_t)k * 256u + MACO_FONT_BASE + i] & 0x3Fu);
    }
    for (i = 0; i < 119; ++i) TEXT_ROWS[i] = 0x10;         /* paper black, no glyphs */
    MODE_ATTR = 30;                                        /* HIRES, 50 Hz, from the next frame */

    /* AY: tones A and B on, noise off, I/O port A output (keyboard columns). */
    ay(7, 0x7C);
    ay(8, 0); ay(9, 0); ay(10, 0);

    maco_unpack_rom();
    loaded_level = 0xFF;
    loaded_col = -1;
    for (i = 0; i < sizeof(shadow); ++i) shadow[i] = 0xFF;
    fade_level = fade_target = 8;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = saved_count = 0;
    music_on = sfx_on = 0;
    set_level_inks(0xFF);
    apply_attrs();
    last_tick = ticks();
#ifdef MACO_ORIC_PROFILE
    PROF[0] = PROF[1] = PROF[2] = 0;
    prof_show = 0;
#endif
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

static void restore_sprites(void) {
    while (saved_count) {
        SavedSprite *s = &saved[--saved_count];
        or_dst = s->dst;
        or_rows = s->rows;
        or_mask = s->mask;
        or_save = s->bytes;
        or_src = s->bytes;
        or_unsprite();
    }
}

/* x, y = sprite centre in view coordinates (playfield line 0 = screen line 16). */
static void draw_sprites(void) {
    uint8_t n;
    QueuedSprite *qs = queue;
    for (n = 0; n < queue_count; ++n, ++qs) {
        uint8_t slot = maco_sprite_slot[qs->graph];
        int16_t top, col;
        uint8_t first, last, mask;
        SavedSprite *s;
        if (slot == 0xFF) continue;
        top = qs->y - 8 + LEVEL_LINE0;
        col = (int16_t)(((qs->x - 4 + 64) >> 3) - 8) + COL0;   /* nearest byte column */
        if (top >= LINES || top <= LEVEL_LINE0 - 16 || col < COL0 - 1 || col >= COL0 + TCOLS) continue;
        first = top < LEVEL_LINE0 ? (uint8_t)(LEVEL_LINE0 - top) : 0;
        last = top + 16 > LINES ? (uint8_t)(LINES - top) : 16;
        mask = 0;
        if (col >= COL0) mask |= 1;
        if (col + 1 < COL0 + TCOLS) mask |= 2;
        s = &saved[saved_count++];
        s->dst = line_addr[(uint8_t)(top + first)] + (uint8_t)col;
        s->rows = (uint8_t)(last - first);
        s->mask = mask;
        or_dst = s->dst;
        or_rows = s->rows;
        or_mask = mask;
        or_save = s->bytes;
        or_src = maco_sprite_tiles + ((uint16_t)maco_sprite_base[slot] << 6) + (qs->flip ? 32 : 0) + (uint8_t)(first << 1);
        or_sprite();
    }
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? (uint8_t)(maco_platform_level & 1) : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    int16_t first;
    uint8_t i, next;
    uint16_t now;
    if (!tiled) scroll_x = 0;
    first = scroll_x >> 3;
    {
        Text *a = texts, *b = shown;
        for (i = 0; i < text_count && !text_changed; ++i, ++a, ++b) {
            if (a->text != b->text || a->value != b->value || a->x != b->x ||
                a->y != b->y || a->is_int != b->is_int) text_changed = 1;
        }
    }
    /* Pace on the 50 Hz tick: wait for the next one unless the frame is late. */
    while ((now = ticks()) == last_tick) { }
#ifdef MACO_ORIC_PROFILE
    PROF[0]++;
    PROF[2] += (uint16_t)(now - last_tick);
    if ((uint16_t)(now - last_tick) > 1u) PROF[1]++;
#endif
    last_tick = now;
    restore_sprites();
    if (level != loaded_level) {
        uint8_t c;
        loaded_level = level;
        set_level_inks(level);
        apply_attrs();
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
        apply_attrs();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    next = (uint8_t)(or_read_keys() | maco_auto_keys());
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
#ifdef MACO_ORIC_PROFILE
    if (++prof_show >= 25) {
        prof_show = 0;
        TEXT_ROWS[0] = 7;                 /* white ink */
        TEXT_ROWS[1] = 'F'; status_number(2, PROF[0]);
        TEXT_ROWS[8] = 'L'; status_number(9, PROF[1]);
        TEXT_ROWS[15] = 'T'; status_number(16, PROF[2]);
    }
#endif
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

#ifdef __CC65__
#pragma static-locals(pop)
#endif

void main(void) { maco_run(); }
