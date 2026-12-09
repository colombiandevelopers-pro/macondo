/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SG-1000 / ColecoVision: TMS9918 Graphics II, SN76489 tones.
 * Pixel-exact camera using eight pre-shifted tile phases (no hardware scroll),
 * monochrome 16x16 sprites.
 * Small queues fit both machines' 1 KiB RAM, with a reserved stack. */
#include "maco_rt.h"
#include "maco_assets.h"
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
static const uint8_t *const maps[2] = {maco_map_0, maco_map_1};
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
#define keys maco_keys
#define pressed maco_pressed
static uint8_t loaded_level = 255, sprite_count, text_count;
static uint8_t loaded_phase = 255;
static int16_t loaded_col = -1;
static uint8_t sat[32 * 4];
typedef struct { const char *text; int16_t value, x, y; uint8_t number, col, row; } Text;
static Text texts[8], shown[8];
static uint8_t shown_count;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint16_t fade_frames, fade_left;
static uint8_t fade_hidden, fade_in;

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
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]);
}
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]);
}
static void audio_tick(void) {
    if (music_on && !--music_left) {
        if (++music_pos == MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos == MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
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
    reg(1, 0x82); reg(0, 2); reg(2, 6); reg(3, 0xff); reg(4, 3);
    reg(5, 0x36); reg(6, 7); reg(7, MACO_SKY_COLOR);
    for (uint8_t bank = 0; bank < 3; bank++) {
        copy((uint16_t)bank * 0x800, maco_bg_tiles, sizeof(maco_bg_tiles));
        copy(0x2000 + (uint16_t)bank * 0x800, maco_bg_colors, sizeof(maco_bg_colors));
    }
    copy(0x3800, maco_sprite_tiles, sizeof(maco_sprite_tiles));
    address(0x1800);
    for (uint16_t i = 0; i < 768; i++) vdp_data = 0;
    address(0x1b00); vdp_data = 208;
    psg = 0x9f; psg = 0xbf; psg = 0xdf; psg = 0xff;
    reg(1, 0xc2);
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    return maco_meta_solid[maps[level & 1][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
}
void plat_begin_frame(void) { sprite_count = text_count = 0; }
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255 || sprite_count == 31) return;
    x -= 8; y -= 8;
    if (x <= -16 || x >= 256 || y <= -16 || y >= 192) return;
    uint8_t n = sprite_count++ * 4;
    sat[n] = y - 1;
    sat[n + 1] = x < 0 ? x + 32 : x;
    /* Each generated 16x16 frame owns eight consecutive 8x8 patterns:
       four for the normal frame (TL, BL, TR, BR) and four for its mirror. */
    sat[n + 2] = slot * 8 + (flip ? 4 : 0);
    sat[n + 3] = maco_sprite_color[slot] | (x < 0 ? 0x80 : 0);
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (!text || text_count == 8 || x < 0 || y < 0 || x >= 320 || y >= 240) return;
    texts[text_count].text = text; texts[text_count].number = 0;
    texts[text_count].x = x; texts[text_count++].y = y;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == 8 || x < 0 || y < 0 || x >= 320 || y >= 240) return;
    texts[text_count].value = value; texts[text_count].number = 1;
    texts[text_count].x = x; texts[text_count++].y = y;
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
        ld a,#MACO_SCROLL_VRAM_LO
        out (#0xbf),a
        ld a,#MACO_SCROLL_VRAM_HI
        out (#0xbf),a
        ld a,#MACO_SCROLL_ROWS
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
        for (uint8_t row = 2; row < 24; row++) row_copy(0x1800 + (uint16_t)row * 32, blank_row);
    } else view_copy((level & 1 ? maco_scroll_rows_1 : maco_scroll_rows_0) + phase_rows[phase] + MACO_SCROLL_FIRST_ROW - 8, (uint8_t)first);
}
void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 255;
    if (!tiled) scroll_x = 0;
    int16_t first = scroll_x >> 3;
    uint8_t phase = scroll_x & 7;
    /* Poll the latched VBlank flag; IRQ/NMI is disabled in the VDP. */
    while (!(vdp_cmd & 0x80)) {}
    /* Restore old text cells before writing this frame's list. A full name
       table redraw is necessary on camera changes (TMS has no scroll regs). */
    uint8_t text_changed = text_count != shown_count;
    for (uint8_t i = 0; i < text_count && !text_changed; i++) {
        Text *a = &texts[i], *b = &shown[i];
        if (a->text != b->text || a->value != b->value || a->x != b->x || a->y != b->y || a->number != b->number) text_changed = 1;
    }
    uint8_t changed = first != loaded_col || phase != loaded_phase || level != loaded_level || text_changed;
    if (changed) draw_level(level, first, phase);
    if (text_changed) {
        row_copy(0x1800, blank_row); row_copy(0x1820, blank_row);
        for (uint8_t i = 0; i < shown_count; i++) if (shown[i].y >= 20) {
            uint8_t row = shown[i].row;
            if (row < MACO_SCROLL_FIRST_ROW - 6) row_copy(0x1800 + (uint16_t)row * 32, blank_row);
        }
    }
    loaded_col = first; loaded_level = level; loaded_phase = phase;
    for (uint8_t i = 0; i < text_count && changed; i++) {
        if (!text_changed && texts[i].y < 20) continue;
        uint8_t col, row;
        if (i < shown_count && texts[i].x == shown[i].x && texts[i].y == shown[i].y) {
            col = shown[i].col; row = shown[i].row;
        } else { col = texts[i].x / 10; row = texts[i].y / 10; }
        texts[i].col = col; texts[i].row = row;
        shown[i] = texts[i];
        char buf[7]; const char *str = texts[i].text;
        if (texts[i].number) {
            uint16_t v = texts[i].value < 0 ? -(uint16_t)texts[i].value : texts[i].value;
            uint8_t n = 6; buf[n] = 0;
            do { buf[--n] = '0' + v % 10; v /= 10; } while (v);
            if (texts[i].value < 0) buf[--n] = '-';
            str = buf + n;
        }
        address(0x1800 + (uint16_t)row * 32 + col);
        while (*str && col++ < 32) {
            uint8_t c = *str++;
            if (c >= 'a' && c <= 'z') c -= 32;
            if (c < 32 || c > 95) c = '?';
            vdp_data = 1 + c - 32;
        }
    }
    shown_count = text_count;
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
    /* Either SG-1000 button starts; button 1 jumps, button 2 is ESC. */
    if (input & 0x10) next |= 16 | 64;
    if (input & 0x20) next |= 32 | 64;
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
