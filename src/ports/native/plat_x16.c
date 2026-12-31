/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Commander X16: VERA tile layers, hardware sprites, PSG tones.
 *
 * VRAM layout (128 KiB):
 *   $00000  layer 0 map, 128 x 32 entries (2 bytes): the whole 80 x 30 world
 *           of 8x8 tiles; hardware HSCROLL follows the camera pixel by pixel
 *   $02000  layer 1 map, 64 x 32 entries: HUD / text (tile 0 is transparent)
 *   $04000  4bpp 8x8 tiles shared by both layers (font + map), 32 bytes each
 *   $08000  16x16 4bpp sprite frames, 128 bytes each (deduplicated)
 *   $1F9C0  PSG, $1FA00 palette, $1FC00 sprite attributes (fixed by VERA)
 *   The KERNAL text screen ($1B000) and its character set ($1F000) are not
 *   used while the game runs.
 *
 * Palette: background palettes at offsets 0..7, sprite palettes at 8..15;
 * entry 0 is the sky (VERA shows palette entry 0 behind colour 0). Fades
 * upload pre-faded 12-bit tables (maco_bg_fade / maco_spr_fade).
 *
 * Video: 320x240 (DC_HSCALE = DC_VSCALE = 64), world rows 0..29 all visible
 * (MACO_CAM_Y 0). Sprites sit between layer 0 and layer 1 (Z = 2) so the
 * HUD text stays on top.
 *
 * The KERNAL IRQ keeps running (keyboard, joystick scan, jiffy clock); all
 * VERA register sequences run with interrupts masked so the IRQ cannot move
 * the VERA address between two data-port writes. Frames are paced on the
 * 60 Hz jiffy clock (RDTIM).
 */
#include <stdint.h>
#include "maco_rt.h"
#include "maco_assets.h"
#include "maco_autoinput.h"

#define VERA_ADDR_L (*(volatile uint8_t *)0x9F20u)
#define VERA_ADDR_M (*(volatile uint8_t *)0x9F21u)
#define VERA_ADDR_H (*(volatile uint8_t *)0x9F22u)
#define VERA_DATA0  (*(volatile uint8_t *)0x9F23u)
#define VERA_CTRL   (*(volatile uint8_t *)0x9F25u)
#define VERA_DC_VIDEO  (*(volatile uint8_t *)0x9F29u)
#define VERA_DC_HSCALE (*(volatile uint8_t *)0x9F2Au)
#define VERA_DC_VSCALE (*(volatile uint8_t *)0x9F2Bu)
#define VERA_DC_BORDER (*(volatile uint8_t *)0x9F2Cu)
#define VERA_L0_CONFIG   (*(volatile uint8_t *)0x9F2Du)
#define VERA_L0_MAPBASE  (*(volatile uint8_t *)0x9F2Eu)
#define VERA_L0_TILEBASE (*(volatile uint8_t *)0x9F2Fu)
#define VERA_L0_HSCROLL_L (*(volatile uint8_t *)0x9F30u)
#define VERA_L0_HSCROLL_H (*(volatile uint8_t *)0x9F31u)
#define VERA_L0_VSCROLL_L (*(volatile uint8_t *)0x9F32u)
#define VERA_L0_VSCROLL_H (*(volatile uint8_t *)0x9F33u)
#define VERA_L1_CONFIG   (*(volatile uint8_t *)0x9F34u)
#define VERA_L1_MAPBASE  (*(volatile uint8_t *)0x9F35u)
#define VERA_L1_TILEBASE (*(volatile uint8_t *)0x9F36u)
#define VERA_L1_HSCROLL_L (*(volatile uint8_t *)0x9F37u)
#define VERA_L1_HSCROLL_H (*(volatile uint8_t *)0x9F38u)
#define VERA_L1_VSCROLL_L (*(volatile uint8_t *)0x9F39u)
#define VERA_L1_VSCROLL_H (*(volatile uint8_t *)0x9F3Au)
#define EMU_GIF   (*(volatile uint8_t *)0x9FB5u)   /* x16emu: 1 = capture one -gif frame */
#define EMU_CLOCK ((volatile uint8_t *)0x9FB8u)    /* x16emu: CPU cycle counter (read) */
#define EMU_PUTC  (*(volatile uint8_t *)0x9FBBu)   /* x16emu: write a character to stdout */

#define INC1 0x10u
#define MAP0 0x0000u            /* + bank 0 */
#define MAP1 0x2000u
#define TILES 0x4000u
#define SPRITES 0x8000u
#define PSG 0xF9C0u             /* + bank 1 */
#define PALETTE 0xFA00u
#define SPRATTR 0xFC00u
#define CELL_W 40
#define CELL_H 30
#define MAX_SPRITES 16
#define SPR_PAL0 8

#if MACO_BG_TILE_COUNT > 448
#error "x16: more than 448 background tiles do not fit below the sprite frames at $08000"
#endif
#if MACO_SPRITE_TILE_COUNT > 255
#error "x16: more than 255 sprite frames"
#endif

#ifdef __CC65__
#pragma static-locals(push, on)
#endif

/* x16_fast.s */
extern uint16_t x16_joy(void);
extern uint16_t x16_jiffy(void);

#define maps maco_level_maps
static const uint16_t row40[15] = {0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560};

uint8_t maco_keys, maco_pressed;
static uint8_t loaded_level = 255;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t text_force, palette_dirty;
static uint16_t last_jiffy;
static int16_t shown_scroll = -1;

#define MAX_TEXTS 12
typedef struct { const char *text; int16_t value, x, y; uint8_t is_int, length; } Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t text_count, shown_count;

typedef struct { uint8_t graph, flip; int16_t x, y; } QueuedSprite;
static QueuedSprite queue[MAX_SPRITES];
static uint8_t queue_count, shown_sprites;

static void vset(uint8_t bank, uint16_t addr) {
    VERA_CTRL = 0;
    VERA_ADDR_L = (uint8_t)addr;
    VERA_ADDR_M = (uint8_t)(addr >> 8);
    VERA_ADDR_H = (uint8_t)(INC1 | (bank & 1u));
}

static void vfill(uint8_t bank, uint16_t addr, uint16_t count, uint8_t value) {
    vset(bank, addr);
    while (count--) VERA_DATA0 = value;
}

static void vcopy(uint8_t bank, uint16_t addr, const uint8_t *src, uint16_t count) {
    vset(bank, addr);
    while (count--) VERA_DATA0 = *src++;
}

#ifdef MACO_X16_PROFILE
/* Every 60 frames: "F<drawn> L<late> T<jiffies> G<game cycles> P<platform
   cycles> GM<max> PM<max>" on the emulator's stdout (x16emu -echo not needed). */
static uint16_t prof_frames, prof_late, prof_ticks;
static uint32_t prof_mark, prof_game, prof_plat, prof_game_max, prof_plat_max;
static uint8_t prof_show;
static uint32_t cycles(void) {
    uint32_t v = EMU_CLOCK[0];                 /* reading $9FB8 latches the counter */
    v |= (uint32_t)EMU_CLOCK[1] << 8;
    v |= (uint32_t)EMU_CLOCK[2] << 16;
    v |= (uint32_t)EMU_CLOCK[3] << 24;
    return v;
}
static void out_char(char c) {
    /* cc65 encodes cx16 string literals in PETSCII: A..Z = 0xC1..0xDA. */
    uint8_t u = (uint8_t)c;
    if (u >= 0xC1u && u <= 0xDAu) u = (uint8_t)(u - 0x80u);
    EMU_PUTC = u;
}
static void out_text(const char *s) { while (*s) out_char(*s++); }
static void out_number(uint32_t v) {
    char digits[11];
    uint8_t n = 0;
    do { digits[n++] = (char)('0' + (uint8_t)(v % 10u)); v /= 10u; } while (v);
    while (n) EMU_PUTC = (uint8_t)digits[--n];
}
static void prof_report(void) {
    out_text("PROF F"); out_number(prof_frames);
    out_text(" L"); out_number(prof_late);
    out_text(" T"); out_number(prof_ticks);
    out_text(" G"); out_number(prof_game);
    out_text(" P"); out_number(prof_plat);
    out_text(" GM"); out_number(prof_game_max);
    out_text(" PM"); out_number(prof_plat_max);
    EMU_PUTC = 10;
}
#endif

static void upload_palette(void) {
    uint8_t p;
    const uint16_t *bg = &maco_bg_fade[(uint16_t)fade_level * MACO_BG_FADE_STRIDE];
    const uint16_t *spr = &maco_spr_fade[(uint16_t)fade_level * MACO_SPR_FADE_STRIDE];
    vset(1, PALETTE);
    for (p = 0; p < MACO_BG_FADE_STRIDE; ++p) { VERA_DATA0 = (uint8_t)bg[p]; VERA_DATA0 = (uint8_t)(bg[p] >> 8); }
    vset(1, PALETTE + SPR_PAL0 * 32u);
    for (p = 0; p < MACO_SPR_FADE_STRIDE; ++p) { VERA_DATA0 = (uint8_t)spr[p]; VERA_DATA0 = (uint8_t)(spr[p] >> 8); }
    palette_dirty = 0;
}

/* Whole 80 x 30 world into layer 0 (2400 entries) from the metatile tables. */
static void upload_map(uint8_t level) {
    uint8_t wr, wc;
    for (wr = 0; wr < 30; ++wr) {
        vset(0, MAP0 + ((uint16_t)wr << 8));
        if (level >= 2) {
            for (wc = 0; wc < 80; ++wc) { VERA_DATA0 = 0; VERA_DATA0 = 0; }
            continue;
        }
        {
            const uint8_t *cells = maps[level] + row40[wr >> 1];
            uint8_t qrow = (uint8_t)((wr & 1) << 1);
            for (wc = 0; wc < 80; wc += 2) {
                uint16_t q = ((uint16_t)*cells++ << 2) + qrow;
                uint16_t t = maco_meta_tile[q];
                VERA_DATA0 = (uint8_t)t;
                VERA_DATA0 = (uint8_t)((maco_meta_pal[q] << 4) | (uint8_t)(t >> 8));
                t = maco_meta_tile[q + 1];
                VERA_DATA0 = (uint8_t)t;
                VERA_DATA0 = (uint8_t)((maco_meta_pal[q + 1] << 4) | (uint8_t)(t >> 8));
            }
        }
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

static void text_cell_address(int16_t x, int16_t y) {
    uint8_t col = x < 0 ? 0 : (uint8_t)(x >> 3);
    uint8_t row = y < 0 ? 0 : (uint8_t)(y >> 3);
    vset(0, MAP1 + ((uint16_t)row << 7) + ((uint16_t)col << 1));
}

static void clear_text_entry(const Text *t) {
    uint8_t n = t->length;
    if (t->y >= CELL_H * 8 || !n) return;
    text_cell_address(t->x, t->y);
    while (n--) { VERA_DATA0 = 0; VERA_DATA0 = 0; }
}

static void draw_texts(void) {
    uint8_t i;
    Text *t = texts, *sh = shown;
    for (i = text_count; i < shown_count; ++i) clear_text_entry(&shown[i]);
    for (i = 0; i < text_count; ++i, ++t, ++sh) {
        uint8_t col = t->x < 0 ? 0 : (uint8_t)(t->x >> 3);
        uint8_t start_col = col, old_len, pad = 0;
        char digits[7];
        const char *s = t->text;
        if (t->y >= CELL_H * 8) { t->length = 0; *sh = *t; continue; }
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
        text_cell_address(t->x, t->y);
        while (s && *s && col < CELL_W) {
            uint8_t c = (uint8_t)*s++;
            /* cc65 encodes cx16 string literals in PETSCII: A..Z = 0xC1..0xDA */
            if (c >= 0xC1u && c <= 0xDAu) c = (uint8_t)(c - 0x80u);
            else if (c >= 0x61u && c <= 0x7Au) c = (uint8_t)(c - 0x20u);
            if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
            VERA_DATA0 = (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST);
            VERA_DATA0 = (uint8_t)(MACO_FONT_PALETTE << 4);
            col++;
            if (pad) pad--;
        }
        while (((pad && pad--) || (col < start_col + old_len)) && col < CELL_W) {
            VERA_DATA0 = 0; VERA_DATA0 = 0; col++;
        }
        t->length = (uint8_t)(col - start_col);
        *sh = *t;
    }
    shown_count = text_count;
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    fade_target = fade_in ? 8 : 0;
    if (fade_in) fade_level = 0;
    fade_delay = (uint8_t)(frames >= 8 * 255 ? 255 : (frames + 7) >> 3);
    if (!frames) fade_level = fade_target;
    fade_count = 1;
    palette_dirty = 1;
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }

/* VERA PSG: voice 0 = music, voice 1 = effects; pulse wave, 50% duty. */
static void psg_tone(uint8_t voice, uint16_t word) {
    __asm__("sei");
    vset(1, PSG + ((uint16_t)voice << 2));
    if (word) {
        VERA_DATA0 = (uint8_t)word;
        VERA_DATA0 = (uint8_t)(word >> 8);
        VERA_DATA0 = 0xC0u | 40u;            /* left + right, volume 40 of 63 */
        VERA_DATA0 = 0x00u | 63u;            /* pulse, width 63 = square */
    } else {
        VERA_DATA0 = 0;
        VERA_DATA0 = 0;
        VERA_DATA0 = 0;
    }
    __asm__("cli");
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    psg_tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; psg_tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; psg_tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
    psg_tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        psg_tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; psg_tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; psg_tone(1, maco_sfx_period[sfx_pos]); }
    }
}

void plat_init(void) {
    maco_unpack_rom();
    __asm__("sei");
    VERA_CTRL = 0;
    VERA_DC_VIDEO = (uint8_t)((VERA_DC_VIDEO & 0x0Fu) | 0x70u);   /* sprites, layer 1, layer 0 */
    VERA_DC_HSCALE = 64;
    VERA_DC_VSCALE = 64;
    VERA_DC_BORDER = 0;
    VERA_L0_CONFIG = 0x22;              /* map 128 x 32, 4bpp tiles */
    VERA_L0_MAPBASE = (uint8_t)(MAP0 >> 9);
    VERA_L0_TILEBASE = (uint8_t)((TILES >> 11) << 2);   /* 8x8 tiles */
    VERA_L1_CONFIG = 0x12;              /* map 64 x 32, 4bpp tiles */
    VERA_L1_MAPBASE = (uint8_t)(MAP1 >> 9);
    VERA_L1_TILEBASE = (uint8_t)((TILES >> 11) << 2);
    VERA_L0_HSCROLL_L = VERA_L0_HSCROLL_H = VERA_L0_VSCROLL_L = VERA_L0_VSCROLL_H = 0;
    VERA_L1_HSCROLL_L = VERA_L1_HSCROLL_H = VERA_L1_VSCROLL_L = VERA_L1_VSCROLL_H = 0;
    vfill(0, MAP0, 128u * 32u * 2u, 0);
    vfill(0, MAP1, 64u * 32u * 2u, 0);
    vcopy(0, TILES, maco_bg_tiles, (uint16_t)MACO_BG_TILE_COUNT * MACO_BG_TILE_BYTES);
    vcopy(0, SPRITES, maco_sprite_tiles, (uint16_t)MACO_SPRITE_TILE_COUNT * MACO_SPRITE_TILE_BYTES);
    vfill(1, SPRATTR, 128u * 8u, 0);    /* every sprite disabled (Z = 0) */
    vfill(1, PSG, 64, 0);
    fade_level = fade_target = 8;
    upload_palette();
    __asm__("cli");
    loaded_level = 0xFF;
    shown_scroll = -1;
    fade_count = 0;
    text_count = shown_count = 0;
    text_force = 1;
    queue_count = shown_sprites = 0;
    music_on = sfx_on = 0;
    last_jiffy = x16_jiffy();
#ifdef MACO_X16_PROFILE
    prof_frames = prof_late = prof_ticks = 0;
    prof_game_max = prof_plat_max = 0;
    prof_show = 0;
    prof_mark = cycles();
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
    if (graph > MACO_SPRITE_ID_MAX || queue_count == MAX_SPRITES) return;
    qs = &queue[queue_count++];
    qs->graph = graph;
    qs->flip = flip;
    qs->x = x;
    qs->y = y;
}

/* Hardware sprites 0..queue_count-1; x, y = sprite centre on screen. */
static void write_sprites(void) {
    uint8_t n, used = 0;
    QueuedSprite *qs = queue;
    vset(1, SPRATTR);
    for (n = 0; n < queue_count; ++n, ++qs) {
        uint8_t slot = maco_sprite_slot[qs->graph];
        uint16_t frame, sx, sy;
        if (slot == 0xFF) continue;
        frame = (uint16_t)((SPRITES >> 5) + ((uint16_t)maco_sprite_base[slot] << 2));
        sx = (uint16_t)(qs->x - 8);
        sy = (uint16_t)(qs->y - 8);
        VERA_DATA0 = (uint8_t)frame;
        VERA_DATA0 = (uint8_t)((frame >> 8) & 0x0Fu);   /* 4bpp */
        VERA_DATA0 = (uint8_t)sx;
        VERA_DATA0 = (uint8_t)((sx >> 8) & 3u);
        VERA_DATA0 = (uint8_t)sy;
        VERA_DATA0 = (uint8_t)((sy >> 8) & 3u);
        VERA_DATA0 = (uint8_t)((2u << 2) | (qs->flip ? 1u : 0u));   /* between layer 0 and layer 1 */
        VERA_DATA0 = (uint8_t)(0x50u | (SPR_PAL0 + maco_sprite_pal[slot]));  /* 16x16 */
        used++;
    }
    for (n = used; n < shown_sprites; ++n) {
        vset(1, SPRATTR + ((uint16_t)n << 3) + 6u);
        VERA_DATA0 = 0;                              /* Z = 0: disabled */
    }
    shown_sprites = used;
}

void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? (uint8_t)(maco_platform_level & 1) : 0xFF;
    uint8_t text_changed = text_force || text_count != shown_count;
    uint8_t i, next;
    uint16_t now, pad;
    if (!tiled) scroll_x = 0;
    {
        Text *a = texts, *b = shown;
        for (i = 0; i < text_count && !text_changed; ++i, ++a, ++b) {
            if (a->text != b->text || a->value != b->value || a->x != b->x ||
                a->y != b->y || a->is_int != b->is_int) text_changed = 1;
        }
    }
#ifdef MACO_X16_PROFILE
    {
        uint32_t c = cycles();
        prof_game = c - prof_mark;
        if (prof_game > prof_game_max) prof_game_max = prof_game;
    }
#endif
    while ((now = x16_jiffy()) == last_jiffy) { }
#ifdef MACO_X16_PROFILE
    prof_frames++;
    prof_ticks += (uint16_t)(now - last_jiffy);
    if ((uint16_t)(now - last_jiffy) > 1u) prof_late++;
    prof_mark = cycles();
#endif
    last_jiffy = now;
    __asm__("sei");
    if (palette_dirty) upload_palette();
    if (level != loaded_level) {
        loaded_level = level;
        upload_map(level);
        shown_scroll = -1;
        text_force = 1;
        text_changed = 1;
    }
    if (scroll_x != shown_scroll) {
        shown_scroll = scroll_x;
        VERA_L0_HSCROLL_L = (uint8_t)scroll_x;
        VERA_L0_HSCROLL_H = (uint8_t)((uint16_t)scroll_x >> 8);
    }
    write_sprites();
    if (text_changed) { draw_texts(); text_force = 0; }
    __asm__("cli");
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        palette_dirty = 1;
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    pad = x16_joy();
    next = 0;
    if (pad & 0x02u) next |= 1;
    if (pad & 0x01u) next |= 2;
    if (pad & 0x08u) next |= 4;
    if (pad & 0x04u) next |= 8;
    /* Key bits (compiler.c parse_key): 16 A, 32 B, 64 START, 128 SELECT.
       x16_joy(): low byte B Y SEL START U D L R; high byte A X L R. */
    if (pad & 0xC000u) next |= 16;           /* A, X */
    if (pad & 0x00C0u) next |= 32;           /* B, Y */
    if (pad & 0x0010u) next |= 64;           /* START */
    if (pad & 0x0020u) next |= 128;          /* SELECT */
    next |= maco_auto_keys();
    maco_pressed = next & (uint8_t)~maco_keys;
    maco_keys = next;
#ifdef MACO_X16_SNAP_AT
    /* x16emu -gif <file>,wait: capture single frames at fixed game frames. */
    {
        static uint16_t snap_frame;
        ++snap_frame;
        if (snap_frame == (uint16_t)(MACO_X16_SNAP_AT)
#ifdef MACO_X16_SNAP2_AT
            || snap_frame == (uint16_t)(MACO_X16_SNAP2_AT)
#endif
#ifdef MACO_X16_SNAP3_AT
            || snap_frame == (uint16_t)(MACO_X16_SNAP3_AT)
#endif
            ) EMU_GIF = 1;
    }
#endif
#ifdef MACO_X16_PROFILE
    {
        uint32_t c = cycles();
        prof_plat = c - prof_mark;
        if (prof_plat > prof_plat_max) prof_plat_max = prof_plat;
        prof_mark = c;
    }
    if (++prof_show >= 60) { prof_show = 0; prof_report(); }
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

/* Hardware capability hook (Commander X16 VERA Layer 0/1 12-bit hardware scroll). */
void maco_x16_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    uint16_t x = (uint16_t)sx & 0x0FFFu;
    uint16_t y = (uint16_t)sy & 0x0FFFu;
    if (layer == 0u) {
        (*(volatile uint8_t *)0x9F30u) = (uint8_t)(x & 0xFFu);
        (*(volatile uint8_t *)0x9F31u) = (uint8_t)(x >> 8);
        (*(volatile uint8_t *)0x9F32u) = (uint8_t)(y & 0xFFu);
        (*(volatile uint8_t *)0x9F33u) = (uint8_t)(y >> 8);
    } else if (layer == 1u) {
        (*(volatile uint8_t *)0x9F37u) = (uint8_t)(x & 0xFFu);
        (*(volatile uint8_t *)0x9F38u) = (uint8_t)(x >> 8);
        (*(volatile uint8_t *)0x9F39u) = (uint8_t)(y & 0xFFu);
        (*(volatile uint8_t *)0x9F3Au) = (uint8_t)(y >> 8);
    }
}

void main(void) { maco_run(); }
