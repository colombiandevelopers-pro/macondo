/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* MSX1: TMS9918 Graphics II and AY-3-8910 tones.
 *
 * Reuses the pixel-exact eight-phase scroll and pre-expanded columns from the
 * SG-1000/Coleco layer, but drives the MSX VDP ports, reads the two joysticks
 * through PSG registers 14/15 and uses the AY tone registers. The 16 KiB VDP
 * VRAM layout is identical to the TMS9918A, so the shared asset generator
 * emits the same patterns, colours, sprite attributes and scroll rows.
 */
#include "maco_rt.h"
#include "maco_assets.h"

__sfr __at(0x98) vdp_data;
__sfr __at(0x99) vdp_cmd;
__sfr __at(0xA0) psg_addr;
__sfr __at(0xA1) psg_data;
__sfr __at(0xA2) psg_read;

#ifdef MACO_MSX_ASCII8
/* Tiny RAM-resident ASCII8 bank-copy stub (runs in $C000+ Work RAM so it
 * can safely swap bank $A000-$BFFF even when code resides in $A000-$BFFF). */
static uint8_t msx_ram_buf[256];
static uint8_t msx_byte_val;
static const uint8_t msx_stub_code[] = {
    0xDD, 0xE5,                   /* push ix           */
    0xDD, 0x21, 0x00, 0x00,       /* ld ix, #0         */
    0xDD, 0x39,                   /* add ix, sp        */
    0xDD, 0x7E, 0x04,             /* ld a, (ix+4)      */
    0x32, 0x00, 0x78,             /* ld (0x7800), a    */
    0xDD, 0x6E, 0x05,             /* ld l, (ix+5)      */
    0xDD, 0x66, 0x06,             /* ld h, (ix+6)      */
    0xDD, 0x5E, 0x07,             /* ld e, (ix+7)      */
    0xDD, 0x56, 0x08,             /* ld d, (ix+8)      */
    0xDD, 0x4E, 0x09,             /* ld c, (ix+9)      */
    0xDD, 0x46, 0x0A,             /* ld b, (ix+10)     */
    0xED, 0xB0,                   /* ldir              */
    0x3E, 0x03,                   /* ld a, #3          */
    0x32, 0x00, 0x78,             /* ld (0x7800), a    */
    0xDD, 0xE1,                   /* pop ix            */
    0xC9                          /* ret               */
};
static uint8_t msx_stub_ram[sizeof(msx_stub_code)];
static void msx_bank_copy_raw(uint8_t bank, uint16_t src, uint8_t *dst, uint16_t len) __sdcccall(0) __naked {
    bank; src; dst; len;
    __asm
        jp _msx_stub_ram
    __endasm;
}
static void msx_stub_init(void) {
    for (uint8_t i = 0; i < sizeof(msx_stub_code); i++) msx_stub_ram[i] = msx_stub_code[i];
}
static void address(uint16_t addr);
static void msx_bank_vdp_copy(uint16_t vdp_addr, uint8_t bank, uint16_t src, uint16_t len) {
    address(vdp_addr);
    while (len) {
        uint16_t n = len > 256 ? 256 : len;
        msx_bank_copy_raw(bank, src, msx_ram_buf, n);
        for (uint16_t i = 0; i < n; i++) vdp_data = msx_ram_buf[i];
        src += n;
        len -= n;
    }
}
static uint8_t msx_map_cell(uint8_t level, uint16_t idx) {
    uint8_t lvl = level & 1;
    msx_bank_copy_raw(maco_msx_map_bank[lvl], maco_msx_map_addr[lvl] + idx, &msx_byte_val, 1);
    return msx_byte_val;
}
#else
#define maps maco_maps
#endif
static const uint16_t row40[15] = {0,40,80,120,160,200,240,280,320,360,400,440,480,520,560};
uint8_t maco_keys, maco_pressed;
#define keys maco_keys
#define pressed maco_pressed
static uint8_t loaded_level = 255, sprite_count, text_count;
static uint8_t loaded_phase = 255;
static int16_t loaded_col = -1;
static uint8_t sat[32 * 4];
#define MAX_TEXTS 10
typedef struct { const char *text; int16_t value; uint8_t x, y, number; } Text;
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

/* MSX2 (MACO_MSX2): the V9938 runs the same tables in Graphic 3 (SCREEN 4),
   which is Graphic II plus sprite mode 2: 8 sprites per scanline instead of
   4, so the 16x16 entities stop flickering/disappearing on shared lines.
   Mode 2 moves the attribute table to $1E00 with its per-line colour table
   at $1C00 (16 bytes per sprite, cached so it is rewritten only when a
   slot's colour or early-clock bit changes) and ends the list with Y=216. */
#ifdef MACO_MSX2
#define SAT_END 216
#define MACO_SAT_HI 0x5e
#else
#define MACO_SAT_HI 0x5b
#endif
#ifdef MACO_MSX2
static uint8_t sat_color_shown[32];
#else
#define SAT_END 208
#endif

static void address(uint16_t addr) { vdp_cmd = (uint8_t)addr; vdp_cmd = 0x40 | (addr >> 8); }
static void reg(uint8_t index, uint8_t value) { vdp_cmd = value; vdp_cmd = 0x80 | index; }
static void copy(uint16_t addr, const uint8_t *data, uint16_t size) {
    address(addr);
    while (size--) vdp_data = *data++;
}
static void psg(uint8_t index, uint8_t value) { psg_addr = index; psg_data = value; }
static void tone(uint8_t ch, uint16_t period) {
    uint8_t base = ch ? 2 : 0;
    psg(base, (uint8_t)period);
    psg(base + 1, (uint8_t)(period >> 8));
    /* AY volume is 4-bit; 12 keeps music above the effect channel. */
    psg(8 + ch, period ? (ch ? 10 : 12) : 0);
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
#ifdef MACO_MSX_ASCII8
    msx_stub_init();
#endif
#ifdef MACO_MSX2
    /* Graphic 3, SAT $1E00 (sprite colours $1C00), 64 KiB VRAM type,
       sprites on, 192 lines at 60 Hz; R#11/R#14 keep everything in page 0. */
    reg(1, 0x82); reg(0, 4); reg(8, 0x08); reg(9, 0x00); reg(11, 0); reg(14, 0);
    reg(2, 6); reg(3, 0xff); reg(4, 3);
    reg(5, 0x3f); reg(6, 7); reg(7, MACO_SKY_COLOR);
    address(0x1c00);
    for (uint16_t i = 0; i < 512; i++) vdp_data = 0;
    for (uint8_t i = 0; i < 32; i++) sat_color_shown[i] = 0xff;
#else
    reg(1, 0x82); reg(0, 2); reg(2, 6); reg(3, 0xff); reg(4, 3);
    reg(5, 0x36); reg(6, 7); reg(7, MACO_SKY_COLOR);
#endif
    for (uint8_t bank = 0; bank < 3; bank++) {
#ifdef MACO_MSX_ASCII8
        msx_bank_vdp_copy((uint16_t)bank * 0x800, MACO_MSX_BG_TILES_BANK, MACO_MSX_BG_TILES_ADDR, MACO_MSX_BG_TILES_SIZE);
        msx_bank_vdp_copy(0x2000 + (uint16_t)bank * 0x800, MACO_MSX_BG_COLORS_BANK, MACO_MSX_BG_COLORS_ADDR, MACO_MSX_BG_COLORS_SIZE);
#else
        copy((uint16_t)bank * 0x800, maco_bg_tiles, sizeof(maco_bg_tiles));
        copy(0x2000 + (uint16_t)bank * 0x800, maco_bg_colors, sizeof(maco_bg_colors));
#endif
    }
#ifdef MACO_MSX_ASCII8
    msx_bank_vdp_copy(0x3800, MACO_MSX_SPRITE_TILES_BANK, MACO_MSX_SPRITE_TILES_ADDR, MACO_MSX_SPRITE_TILES_SIZE);
#else
    copy(0x3800, maco_sprite_tiles, sizeof(maco_sprite_tiles));
#endif
    address(0x1800);
    for (uint16_t i = 0; i < 768; i++) vdp_data = 0;
#ifdef MACO_MSX2
    address(0x1e00); vdp_data = SAT_END;
#else
    address(0x1b00); vdp_data = SAT_END;
#endif
    psg(7, 0xB8);                       /* Port A input, port B output, noise off. */
    psg(8, 0); psg(9, 0); psg(10, 0);
#if MACO_MAP_OVERLAY
    ov_qcount = 0; ov_scan = 0; ov_scan_next = 0; ov_first = 0; ov_phase = 0;
#endif
    reg(1, 0xc2);
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
#ifdef MACO_MSX_ASCII8
    return maco_meta_solid[msx_map_cell(level, row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4))];
#else
    return maco_meta_solid[maps[level < MACO_MAP_COUNT ? level : 0][row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)]];
#endif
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
    if (!text || text_count == MAX_TEXTS || x < 0 || y < 0 || x >= 256 || y >= 192) return;
    texts[text_count].text = text; texts[text_count].number = 0;
    texts[text_count].x = (uint8_t)x; texts[text_count++].y = (uint8_t)y;
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    if (text_count == MAX_TEXTS || x < 0 || y < 0 || x >= 256 || y >= 192) return;
    texts[text_count].value = value; texts[text_count].number = 1;
    texts[text_count].x = (uint8_t)x; texts[text_count++].y = (uint8_t)y;
}
/* Z80 OTIR writes are 21 cycles apart, satisfying TMS9918 timing. The V9938
   in Graphic 3 with sprite mode 2 needs about 29 cycles between writes
   outside vblank, so MSX2 uses an OUTI/NOP/JR loop (32 cycles per byte).
   Precomputed row-major map data removes per-cell arithmetic. */
static void row_copy(uint16_t addr, const uint8_t *data) __sdcccall(0) __naked {
    addr; data;
    __asm
        push ix
        ld ix,#0
        add ix,sp
        ld a,4(ix)
        out (#0x99),a
        ld a,5(ix)
        or #0x40
        out (#0x99),a
        ld l,6(ix)
        ld h,7(ix)
        ld b,#32
        ld c,#0x98
#ifdef MACO_MSX2
090$:
        outi
        nop
        jr nz,090$
#else
        otir
#endif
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
        out (#0x99),a
        ld a,#MACO_SAT_HI
        out (#0x99),a
        ld hl,#_sat
        ld b,4(ix)
        ld c,#0x98
#ifdef MACO_MSX2
091$:
        outi
        nop
        jr nz,091$
#else
        otir
#endif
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
        out (#0x99),a
        ld a,#VIEW_VRAM_HI
        out (#0x99),a
        ld a,#VIEW_ROWS
        ld c,#0x98
001$:
        ld l,0(iy)
        ld h,1(iy)
        inc iy
        inc iy
        add hl,de
        ld b,#32
#ifdef MACO_MSX2
092$:
        outi
        nop
        jr nz,092$
#else
        otir
#endif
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
#ifdef MACO_MSX_ASCII8
        const uint8_t *const *rows = (level & 1 ? maco_scroll_rows_1 : maco_scroll_rows_0) + phase_rows[phase] + 6;
        uint8_t b = maco_msx_phase_bank[phase];
        uint16_t vaddr = 0x1900;
        for (uint8_t r = 0; r < VIEW_ROWS; r++) {
            msx_bank_copy_raw(b, (uint16_t)rows[r] + (uint8_t)first, msx_ram_buf, 32);
            row_copy(vaddr, msx_ram_buf);
            vaddr += 32;
        }
#else
        view_copy((level & 1 ? maco_scroll_rows_1 : maco_scroll_rows_0) + phase_rows[phase] + 6, (uint8_t)first);
#endif
    }
}
static void clear_hud_rows(void) {
    for (uint8_t row = 0; row < 8; row++) row_copy(0x1800 + (uint16_t)row * 32, blank_row);
}
#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    if (tx >= 40 || ty >= 15) return 0;
#ifdef MACO_MSX_ASCII8
    return msx_map_cell(maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0, (uint16_t)ty * 40 + tx);
#else
    return maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0][(uint16_t)ty * 40 + tx];
#endif
}
static void write_overlay_cell(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_overlay_active || ov_phase) return;
    meta = (uint8_t)maco_map_get(tx, ty);
    for (r = 0; r < 2; r++) {
        /* draw_level starts at world row 14 (after HUD + hidden rows), so
           screen row = ty*2 + r - 6 on every map height/profile. */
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
        if (a->text != b->text || a->value != b->value || a->x != b->x || a->y != b->y || a->number != b->number) text_changed = 1;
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
            for (uint8_t i = 0; i < shown_count; i++) {
                uint8_t col = shown[i].x >> 3;
                uint8_t row = shown[i].y >> 3;
                uint8_t len = 1;
                if (row >= 8 || row >= 24) continue;
                if (shown[i].number) {
                    uint16_t v = shown[i].value < 0 ? -(uint16_t)shown[i].value : shown[i].value;
                    while (v >= 10) { v /= 10; len++; }
                    if (shown[i].value < 0) len++;
                } else if (shown[i].text) {
                    const char *s = shown[i].text;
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
            shown[i] = texts[i];
        }
        shown_count = text_count;
    }
#ifdef MACO_MSX2
    for (uint8_t s = 0; s < sprite_count; s++) {
        uint8_t color = sat[s * 4 + 3];
        if (color != sat_color_shown[s]) {
            sat_color_shown[s] = color;
            address(0x1c00 + (uint16_t)s * 16);
            for (uint8_t line = 0; line < 16; line++) vdp_data = color;
        }
    }
#endif
    sat[sprite_count * 4] = SAT_END;
    sat_copy(sprite_count * 4 + 1);
    if (fade_left) {
        fade_left--;
        if (fade_left <= fade_frames / 2) fade_hidden = !fade_in;
    }
    reg(1, fade_hidden ? 0x82 : 0xc2);
    audio_tick();
    /* Register 15 selects general port 1 in standard joystick mode; register
       14 returns active-low up/down/left/right and triggers A/B in bits 0..5.
       On MSX register data is read from port 0xA2 (0xA1 is write-only). */
    psg_addr = 15; psg_data = 0x0F;
    psg_addr = 14; uint8_t pad = psg_read;
    uint8_t next = 0;
    if (!(pad & 0x01)) next |= 4;
    if (!(pad & 0x02)) next |= 8;
    if (!(pad & 0x04)) next |= 1;
    if (!(pad & 0x08)) next |= 2;
    if (!(pad & 0x10)) next |= 16 | 64;
    if (!(pad & 0x20)) next |= 32;
    pressed = next & ~keys; keys = next;
}
void plat_clear_scene(void) { loaded_level = 254; }
#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 7 && (keys & (1 << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 7 && (pressed & (1 << key)) != 0; }
#endif
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
#ifdef MACO_MSX2
/* Hardware capability hook (MSX2 V9938 R#26 horizontal / R#23 vertical scroll). */
void maco_msx2_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    (void)layer;
    vdp_cmd = (uint8_t)((uint16_t)sx >> 3);
    vdp_cmd = (uint8_t)(0x80u | 26u);
    vdp_cmd = (uint8_t)(sy & 0xFFu);
    vdp_cmd = (uint8_t)(0x80u | 23u);
}
#endif
void main(void) { maco_run(); }
