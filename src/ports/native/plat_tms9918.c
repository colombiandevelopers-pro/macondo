/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SG-1000 / ColecoVision: TMS9918 Graphics II, SN76489 tones.
 * Pixel-exact camera using eight pre-shifted tile phases (no hardware scroll),
 * monochrome 16x16 sprites.
 * Small queues fit both machines' 1 KiB RAM, with a reserved stack. */
#include "maco_rt.h"
#include "maco_assets.h"
#ifdef MACO_TMS_BANKED
uint8_t tms_cur_bank;
#ifdef MACO_COLECO
#define TMS_SET_BANK(b) do { tms_cur_bank = (uint8_t)(b); (void)(*(volatile uint8_t *)(0xFFC0u + (uint8_t)(b))); } while (0)
#else
#define TMS_SET_BANK(b) do { tms_cur_bank = (uint8_t)(b); (*(volatile uint8_t *)0xFFFFu) = (uint8_t)(b); } while (0)
#endif
#define TMS_ENTER_BANK(b) uint8_t _tms_prev = tms_cur_bank; TMS_SET_BANK(b)
#define TMS_EXIT_BANK() TMS_SET_BANK(_tms_prev)
#else
#define TMS_ENTER_BANK(b) ((void)0)
#define TMS_EXIT_BANK() ((void)0)
#endif
#ifdef MACO_COLECO
__sfr __at(0xBE) vdp_data;
__sfr __at(0xBF) vdp_cmd;
__sfr __at(0xFF) psg;
__sfr __at(0xC0) controller_mode;
__sfr __at(0xFC) controller;
#else
__sfr __at(0xBE) vdp_data;
__sfr __at(0xBF) vdp_cmd;
__sfr __at(0x7F) psg;
__sfr __at(0xDC) controller;
#endif
#define maps maco_maps
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
#define keys maco_keys
#define pressed maco_pressed
static uint8_t loaded_level = 255, sprite_count, text_count;
static uint8_t loaded_phase = 255;
static int16_t loaded_col = -1;
static uint8_t sat[16 * 4];
/* Each 5-byte entry (union + x/y + numeric flag) keeps the queue within the
 * TMS9918 1 KiB RAM budget; 8 entries cover the HUD and all title cards. */
#define MAX_TEXTS 8
typedef struct {
    union { const char *text; int16_t value; } u;
    uint8_t x, y, number;
} Text;
static Text texts[MAX_TEXTS], shown[MAX_TEXTS];
static uint8_t shown_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint16_t fade_frames, fade_left;
static uint8_t fade_hidden, fade_in;
#if MACO_MAP_OVERLAY
#define OVERLAY_QUEUE 8
#define OVERLAY_SCAN_BATCH 16
static uint8_t ov_qx[OVERLAY_QUEUE], ov_qy[OVERLAY_QUEUE];
static uint8_t ov_qcount, ov_scan, ov_scan_next;
static int16_t ov_first;
static uint8_t ov_phase;
#endif

static void address(uint16_t addr) { vdp_cmd = (uint8_t)addr; vdp_cmd = 0x40 | (addr >> 8); }
static void reg(uint8_t index, uint8_t value) { vdp_cmd = value; vdp_cmd = 0x80 | index; }
static void copy(uint16_t addr, const uint8_t *data, uint16_t size) {
    address(addr);
    while (size--) vdp_data = *data++;
}
static void tone(uint8_t ch, uint16_t period) {
    ch = ch ? 0x20 : 0;
    if (!period) { psg = 0x9f | ch; return; }
    psg = 0x80 | ch | (period & 15);
    psg = (period >> 4) & 63;
    psg = 0x90 | ch | 3;
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]);
        TMS_EXIT_BANK();
    }
}
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]);
        TMS_EXIT_BANK();
    }
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]);
        TMS_EXIT_BANK();
    }
    if (sfx_on && !--sfx_left) {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
        TMS_EXIT_BANK();
    }
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
/* The TMS9918 has a fixed palette: transitions use a timed blank, not an RGB fade. */
void maco_fade(uint8_t in, uint16_t frames) {
    fade_in = in; fade_frames = fade_left = frames;
    if (in) fade_hidden = 1;
    if (!frames) fade_hidden = !in;
}
void plat_init(void) {
#ifdef MACO_TMS_BANKED
#ifndef MACO_COLECO
    (*(volatile uint8_t *)0xFFFDu) = 0;
    (*(volatile uint8_t *)0xFFFEu) = 1;
#endif
    TMS_SET_BANK(MACO_TMS_ASSETS_BANK);
#endif
    reg(1, 0x82); reg(0, 2); reg(2, 6); reg(3, 0xff); reg(4, 3);
    reg(5, 0x36); reg(6, 7); reg(7, MACO_SKY_COLOR);
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        for (uint8_t bank = 0; bank < 3; bank++) {
            copy((uint16_t)bank * 0x800, maco_bg_tiles, sizeof(maco_bg_tiles));
            copy(0x2000 + (uint16_t)bank * 0x800, maco_bg_colors, sizeof(maco_bg_colors));
        }
        copy(0x3800, maco_sprite_tiles, sizeof(maco_sprite_tiles));
        TMS_EXIT_BANK();
    }
    address(0x1800);
    for (uint16_t i = 0; i < 768; i++) vdp_data = 0;
    address(0x1b00); vdp_data = 208;
    psg = 0x9f; psg = 0xbf; psg = 0xdf; psg = 0xff;
#if MACO_MAP_OVERLAY
    ov_qcount = 0; ov_scan = 0; ov_scan_next = 0; ov_first = 0; ov_phase = 0;
#endif
    reg(1, 0xc2);
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    uint8_t res;
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        res = maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
        TMS_EXIT_BANK();
    }
    return res;
}
void plat_begin_frame(void) { sprite_count = text_count = 0; }
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    if (graph > MACO_SPRITE_ID_MAX || sprite_count == 15) return;
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        slot = maco_sprite_slot[graph];
        if (slot == 255) { TMS_EXIT_BANK(); return; }
        x -= 8; y -= 8;
        if (x <= -16 || x >= 256 || y <= -16 || y >= 192) { TMS_EXIT_BANK(); return; }
        uint8_t n = sprite_count++ * 4;
        sat[n] = y - 1;
        sat[n + 1] = x < 0 ? x + 32 : x;
        /* Each generated 16x16 frame owns eight consecutive 8x8 patterns:
           four for the normal frame (TL, BL, TR, BR) and four for its mirror. */
        sat[n + 2] = slot * 8 + (flip ? 4 : 0);
        sat[n + 3] = maco_sprite_color[slot] | (x < 0 ? 0x80 : 0);
        TMS_EXIT_BANK();
    }
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == MAX_TEXTS || x < 0 || y < 0 || x >= 256 || y >= 192) return;
    texts[text_count].u.text = text; texts[text_count].number = 0;
    texts[text_count].x = (uint8_t)x; texts[text_count++].y = (uint8_t)y;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == MAX_TEXTS || x < 0 || y < 0 || x >= 256 || y >= 192) return;
    texts[text_count].u.value = value; texts[text_count].number = 1;
    texts[text_count].x = (uint8_t)x; texts[text_count++].y = (uint8_t)y;
}
/* Z80 OTIR writes are 21 cycles apart, satisfying TMS9918 timing.
   Precomputed row-major map data removes per-cell arithmetic. */
static void row_copy(uint16_t addr, const uint8_t *data) __sdcccall(0) __naked {
    addr; data;
    __asm
        push ix
        ld ix,#0
        add ix,sp
        ld a,4(ix)
        out (#0xbf),a
        ld a,5(ix)
        or #0x40
        out (#0xbf),a
        ld l,6(ix)
        ld h,7(ix)
        ld b,#32
        ld c,#0xbe
        otir
        pop ix
        ret
    __endasm;
}
static const uint8_t blank_row[32];
static void sat_copy(uint8_t bytes) __sdcccall(0) __naked {
    bytes;
    __asm
        push ix
        ld ix,#0
        add ix,sp
        ld a,#0
        out (#0xbf),a
        ld a,#0x5b
        out (#0xbf),a
        ld hl,#_sat
        ld b,4(ix)
        ld c,#0xbe
        otir
        pop ix
        ret
    __endasm;
}
/* Only name table rows 8..23 are visible below the fixed 8-row HUD band.
   Streaming those 16 rows (512 bytes) fits one TMS9918 VBlank period. */
#define VIEW_VRAM_LO 0x00
#define VIEW_VRAM_HI 0x59
#define VIEW_ROWS 16
static void view_copy(const uint8_t *const *rows, uint8_t first) __sdcccall(0) __naked {
    rows; first;
    __asm
        push ix
        ld ix,#0
        add ix,sp
        push iy
        ld l,4(ix)
        ld h,5(ix)
        push hl
        pop iy
        ld e,6(ix)
        ld d,#0
        ld a,#VIEW_VRAM_LO
        out (#0xbf),a
        ld a,#VIEW_VRAM_HI
        out (#0xbf),a
        ld a,#VIEW_ROWS
        ld c,#0xbe
001$:
        ld l,0(iy)
        ld h,1(iy)
        inc iy
        inc iy
        add hl,de
        ld b,#32
        otir
        dec a
        jr nz,001$
        pop iy
        pop ix
        ret
    __endasm;
}
static const uint8_t phase_rows[8] = {0,22,44,66,88,110,132,154};
static void draw_level(uint8_t level, int16_t first, uint8_t phase) {
    if (level == 255) {
        for (uint8_t row = 0; row < 24; row++) row_copy(0x1800 + (uint16_t)row * 32, blank_row);
    } else {
        TMS_ENTER_BANK((level & 1) ? MACO_TMS_SCROLL1_BANK : MACO_TMS_SCROLL0_BANK);
        view_copy((level & 1 ? maco_scroll_rows_1 : maco_scroll_rows_0) + phase_rows[phase] + 6, (uint8_t)first);
        TMS_EXIT_BANK();
    }
}
static void clear_hud_rows(void) {
    for (uint8_t row = 0; row < 8; row++) row_copy(0x1800 + (uint16_t)row * 32, blank_row);
}
#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    uint8_t res;
    if (tx >= 40 || ty >= 15) return 0;
    {
        TMS_ENTER_BANK(MACO_TMS_ASSETS_BANK);
        res = maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0][(uint16_t)ty * 40 + tx];
        TMS_EXIT_BANK();
    }
    return res;
}
static void write_overlay_cell(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_overlay_active || ov_phase) return;
    meta = (uint8_t)maco_map_get(tx, ty);
    for (r = 0; r < 2; r++) {
        /* draw_level places world 8-pixel row wr at nametable row wr - 6. */
        int16_t row = (int16_t)ty * 2 + r - 6;
        if (row < 8 || row >= 24) continue;
        for (c = 0; c < 2; c++) {
            int16_t col = (int16_t)tx * 2 + c - ov_first;
            if (col < 0 || col >= 32) continue;
            address(0x1800 + (uint16_t)row * 32 + (uint16_t)col);
            vdp_data = maco_meta_tile[meta * 4 + r * 2 + c];
        }
    }
}
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    if (tx >= 40 || ty >= 15) return;
    if (ov_scan) { ov_scan_next = 0; return; }
    for (uint8_t i = 0; i < ov_qcount; i++)
        if (ov_qx[i] == tx && ov_qy[i] == ty) return;
    if (ov_qcount >= OVERLAY_QUEUE) {
        ov_qcount = 0; ov_scan = 1; ov_scan_next = 0;
        return;
    }
    ov_qx[ov_qcount] = tx; ov_qy[ov_qcount] = ty; ov_qcount++;
}
void plat_map_dirty_all(void) {
    ov_qcount = 0; ov_scan = 1; ov_scan_next = 0;
}
static void reset_overlay_scan(void) {
    ov_qcount = 0; ov_scan = 1; ov_scan_next = 0;
}
static void flush_overlay(void) {
    uint8_t i, n;
    for (i = 0; i < ov_qcount; i++) write_overlay_cell(ov_qx[i], ov_qy[i]);
    ov_qcount = 0;
    if (!ov_scan) return;
    n = maco_overlay_patch_count();
    for (i = 0; i < OVERLAY_SCAN_BATCH && ov_scan_next < n; i++, ov_scan_next++) {
        uint16_t word;
        if (!maco_overlay_patch_has_tile(ov_scan_next)) continue;
        word = maco_overlay_patch_word(ov_scan_next);
        write_overlay_cell((uint8_t)(word & 0x3F), (uint8_t)((word >> 6) & 0x0F));
    }
    if (ov_scan_next >= n) ov_scan = 0;
}
#endif
void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 255;
    if (!tiled) scroll_x = 0;
    int16_t first = scroll_x >> 3;
    uint8_t phase = scroll_x & 7;
    /* Poll the latched VBlank flag; IRQ/NMI is disabled in the VDP. */
    while (!(vdp_cmd & 0x80)) {}
    uint8_t text_changed = text_count != shown_count;
    for (uint8_t i = 0; i < text_count && !text_changed; i++) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->x != b->x || a->y != b->y || a->number != b->number ||
            (a->number ? a->u.value != b->u.value : a->u.text != b->u.text)) text_changed = 1;
    }
    uint8_t level_changed = first != loaded_col || phase != loaded_phase || level != loaded_level;
#if MACO_MAP_OVERLAY
    ov_first = first; ov_phase = phase;
#endif
    uint8_t hud_text = 1;
    for (uint8_t i = 0; i < text_count; i++)
        if ((uint8_t)(texts[i].y >> 3) >= 8) hud_text = 0;
    for (uint8_t i = 0; i < shown_count; i++)
        if ((uint8_t)(shown[i].y >> 3) >= 8) hud_text = 0;

    uint8_t redraw_text = 0;
    if (level_changed) {
        draw_level(level, first, phase);
        loaded_col = first; loaded_level = level; loaded_phase = phase;
#if MACO_MAP_OVERLAY
        if (level != 255 && maco_overlay_active) reset_overlay_scan();
#endif
        if (level == 255 || text_changed || !hud_text) {
            clear_hud_rows();
            redraw_text = 1;
        }
    } else if (text_changed) {
        if (hud_text) {
            /* All text lives in the cleared HUD band: erase only old glyph
               cells and draw the new list without repainting the map. */
            for (uint8_t i = 0; i < shown_count; i++) {
                uint8_t col = shown[i].x >> 3;
                uint8_t row = shown[i].y >> 3;
                uint8_t len = 1;
                if (row >= 8 || row >= 24) continue;
                if (shown[i].number) {
                    uint16_t v = shown[i].u.value < 0 ? -(uint16_t)shown[i].u.value : shown[i].u.value;
                    while (v >= 10) { v /= 10; len++; }
                    if (shown[i].u.value < 0) len++;
                } else if (shown[i].u.text) {
                    const char *s = shown[i].u.text;
                    len = 0;
                    while (*s++) len++;
                }
                if ((uint16_t)col + len > 32) len = (uint8_t)(col < 32 ? 32 - col : 0);
                if (len) {
                    address(0x1800 + (uint16_t)row * 32 + col);
                    while (len--) vdp_data = 0;
                }
            }
            redraw_text = 1;
        } else {
            draw_level(level, first, phase);
            clear_hud_rows();
            redraw_text = 1;
        }
    }
#if MACO_MAP_OVERLAY
    if (level != 255 && maco_overlay_active) flush_overlay();
#endif
    if (redraw_text) {
        for (uint8_t i = 0; i < text_count; i++) {
            uint8_t col = texts[i].x >> 3;
            uint8_t row = texts[i].y >> 3;
            if (row >= 24) { shown[i] = texts[i]; continue; }
            char buf[7]; const char *str = texts[i].u.text;
            if (texts[i].number) {
                uint16_t v = texts[i].u.value < 0 ? -(uint16_t)texts[i].u.value : texts[i].u.value;
                uint8_t n = 6; buf[n] = 0;
                do { buf[--n] = '0' + v % 10; v /= 10; } while (v);
                if (texts[i].u.value < 0) buf[--n] = '-';
                str = buf + n;
            }
            address(0x1800 + (uint16_t)row * 32 + col);
            while (*str && col++ < 32) {
                uint8_t c = *str++;
                if (c >= 'a' && c <= 'z') c -= 32;
                if (c < 32 || c > 95) c = '?';
                vdp_data = 1 + c - 32;
            }
            shown[i] = texts[i];
        }
        shown_count = text_count;
    }
    sat[sprite_count * 4] = 208;
    sat_copy(sprite_count * 4 + 1);
    if (fade_left) {
        fade_left--;
        if (fade_left <= fade_frames / 2) fade_hidden = !fade_in;
    }
    reg(1, fade_hidden ? 0x82 : 0xc2);
    audio_tick();
    uint8_t input;
#ifdef MACO_COLECO
    controller_mode = 0xc0; input = ~controller;
#else
    input = ~controller;
#endif
    uint8_t next = 0;
#ifdef MACO_COLECO
    /* Joystick bits: up/right/down/left = 0/1/2/3, left fire = 6. */
    if (input & 8) next |= 1;
    if (input & 2) next |= 2;
    if (input & 1) next |= 4;
    if (input & 4) next |= 8;
    if (input & 0x40) next |= 16 | 64;
#else
    if (input & 4) next |= 1;
    if (input & 8) next |= 2;
    if (input & 1) next |= 4;
    if (input & 2) next |= 8;
    /* Both SG-1000 buttons start/act as fire (libretro maps A to button 2);
       button 2 also keeps ESC so pause-style scripts still see it. */
    if (input & 0x10) next |= 16 | 64;
    if (input & 0x20) next |= 16 | 32 | 64;
#endif
    pressed = next & ~keys; keys = next;
}
void plat_clear_scene(void) { loaded_level = 254; }
#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (keys & (1 << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (pressed & (1 << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void main(void) { maco_run(); }
