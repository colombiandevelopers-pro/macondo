/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GBDK-2020 platform layer for the native Game Boy Color, Master System and
 * Game Gear ports. The world (640x240) is shown 1:1 through a camera; the
 * level scrolls horizontally with one name-table column streamed per 8 px.
 *
 * The top 16 lines are a fixed HUD band: an LCD/line interrupt switches the
 * horizontal scroll from 0 (HUD) to the camera, so script text drawn in the
 * first two text rows stays still while the level scrolls underneath.
 *
 *            name table rows        HUD rows   view        line split
 *   GBC      world row = NT row     12-13      160x144     LYC 15
 *   SMS      world row - 6          0-1        256x192     line 15
 *   GG       world row - 12         0-1        160x144     line 39 (vscroll 200)
 */
#include <gbdk/platform.h>
/* Game Boy family: GBDK targets "gb" and "duck" (Mega Duck / Cougar Boy) share the SM83 core,
   the LCD and the portable *_REG names (GBDK remaps the Mega Duck registers). */
#if defined(__TARGET_gb) || defined(__TARGET_duck)
#define MACO_TARGET_GB 1
#endif
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"

#ifdef MACO_GB_ASSETS_BANK
#define MACO_ENTER_ASSETS_BANK() uint8_t _prev_rom_bank = _current_bank; SWITCH_ROM(MACO_GB_ASSETS_BANK)
#define MACO_EXIT_ASSETS_BANK() SWITCH_ROM(_prev_rom_bank)
#else
#define MACO_ENTER_ASSETS_BANK()
#define MACO_EXIT_ASSETS_BANK()
#endif
#include "maco_compress.h"

#if defined(MACO_TARGET_GB)
#ifdef MACO_MONO_GB
/* CGB hardware running a DMG-only cartridge ignores VRAM bank switching;
 * writing CGB attributes would overwrite the actual tile numbers. */
#define MACO_COLOR_GB 0
#else
#define MACO_COLOR_GB (_cpu == CGB_TYPE)
#endif
#endif

#if defined(MACO_TARGET_GB)
#define NT_HUD_ROW 12
#define NT_ROW_OFFSET 0
#define TEXT_COLS 20
#define TEXT_ROWS 18
/* Keep one off-screen column on each side so both scroll directions update a
 * hidden cell before the hardware scroll register exposes it. With only a
 * right-hand lookahead, moving left revealed a column while GBDK was still
 * writing it, which showed as a one-frame flicker. */
#define LOAD_COLS 22
#define LOAD_SHIFT (-1)
#define HUD_COL0 0
#ifdef MACO_SPRITE_TILE_BASE
#define SPR_TILE_BASE MACO_SPRITE_TILE_BASE
#else
#define SPR_TILE_BASE 128
#endif
#elif defined(__TARGET_sms)
#define NT_HUD_ROW 0
#define NT_ROW_OFFSET (-6)
#define TEXT_COLS 31
#define TEXT_ROWS 24
#define LOAD_COLS 32
#define LOAD_SHIFT 1
#define HUD_COL0 0
#ifdef MACO_SPRITE_TILE_BASE
#define SPR_TILE_BASE MACO_SPRITE_TILE_BASE
#else
#define SPR_TILE_BASE 0
#endif
#define SPLIT_LINE 15
#else
#define NT_HUD_ROW 0
#define NT_ROW_OFFSET (-12)
#define TEXT_COLS 20
#define TEXT_ROWS 18
/* Same two-sided lookahead as the Game Boy path. */
#define LOAD_COLS 22
#define LOAD_SHIFT (-1)
#define HUD_COL0 6
#ifdef MACO_SPRITE_TILE_BASE
#define SPR_TILE_BASE MACO_SPRITE_TILE_BASE
#else
#define SPR_TILE_BASE 0
#endif
#define SPLIT_LINE 38
#endif

/* The SMS hides its leftmost column (scroll artefacts): text starts at 1. */
#if defined(__TARGET_sms)
#define TEXT_COL0 1
#else
#define TEXT_COL0 0
#endif
#define FIRST_WORLD_ROW (MACO_CAM_Y / 8 + 2)
#define LEVEL_ROWS (30 - FIRST_WORLD_ROW)
#define MAX_TEXTS 12

typedef struct {
    const char *text;
    int16_t value, x, y;
    uint8_t row, column, is_int, length;
} TextDraw;

static TextDraw texts[MAX_TEXTS], shown[MAX_TEXTS];
static TextDraw *next_text, *next_shown;
static uint8_t text_count, shown_count, text_force, text_changed;
static uint8_t keys, previous_keys, pressed_keys;
static uint8_t oam_count, oam_used;
static uint8_t loaded_level;          /* 0xFF: name table holds no level */
static int16_t loaded_col;            /* first world column in the name table */
static int16_t cam_x;
static uint8_t hud_scroll, level_scroll;
static uint8_t fade_level, fade_target, fade_delay, fade_count;
static const uint8_t *level_cells;
#ifndef MACO_MAP_COUNT
#define MACO_MAP_COUNT 2
#endif

static const uint16_t row40[15] = {0, 40, 80, 120, 160, 200, 240, 280, 320, 360, 400, 440, 480, 520, 560};

/* ---- audio: square tones (.m8t) ---------------------------------------- */
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;

/* Mega Duck: NR12/NR22 (volume envelope) hold their two nybbles swapped
   compared with the Game Boy; GBDK remaps the addresses, not the values. */
#if defined(__TARGET_duck)
#define GB_ENV(v) ((uint8_t)((((v) << 4) | ((v) >> 4)) & 0xFF))
#else
#define GB_ENV(v) (v)
#endif

static void tone(uint8_t channel, uint16_t period) {
#if defined(MACO_TARGET_GB)
    if (channel == 0) {
        if (!period) { NR12_REG = 0; NR14_REG = 0x80; return; }
        NR11_REG = 0x80; NR12_REG = GB_ENV(0x73); NR13_REG = (uint8_t)period; NR14_REG = 0x80 | (uint8_t)(period >> 8);
    } else {
        if (!period) { NR22_REG = 0; NR24_REG = 0x80; return; }
        NR21_REG = 0x80; NR22_REG = GB_ENV(0xA1); NR23_REG = (uint8_t)period; NR24_REG = 0x80 | (uint8_t)(period >> 8);
    }
#else
    uint8_t ch = channel ? PSG_CH1 : PSG_CH0;
    if (!period) { PSG = PSG_LATCH | ch | PSG_VOLUME | 0x0F; return; }
    PSG = PSG_LATCH | ch | (uint8_t)(period & 0x0F);
    PSG = (uint8_t)((period >> 4) & 0x3F);
    PSG = PSG_LATCH | ch | PSG_VOLUME | (channel ? 0x00 : 0x03);
#endif
}

static void audio_tick(void) {
    MACO_ENTER_ASSETS_BANK();
    if (music_on && !--music_left) {
        if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos];
        tone(0, maco_music_period[music_pos]);
    }
    if (sfx_on && !--sfx_left) {
        if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
    }
    MACO_EXIT_ASSETS_BANK();
}

void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    {
        MACO_ENTER_ASSETS_BANK();
        music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
        tone(0, maco_music_period[0]);
        MACO_EXIT_ASSETS_BANK();
    }
}

void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }

void maco_play_sound(uint8_t id) {
    if (id != MACO_SFX_ID) return;
    {
        MACO_ENTER_ASSETS_BANK();
        sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0];
        tone(1, maco_sfx_period[0]);
        MACO_EXIT_ASSETS_BANK();
    }
}

/* ---- palettes and fades -------------------------------------------------- */
/* Palettes for each fade level (0..8) are precomputed by the asset tool. */
#if defined(MACO_TARGET_GB) && defined(MACO_GB_LEVEL_TILESETS)
static uint8_t loaded_tile_level = 0xFF;
#endif
static void apply_palettes(void) {
    MACO_ENTER_ASSETS_BANK();
#if defined(MACO_TARGET_GB)
#ifdef MACO_MONO_GB
    {
        uint8_t i, bg = 0, spr0 = 0, spr1 = 0;
        for (i = 0; i < 4; ++i) {
            bg |= (uint8_t)maco_bg_palette[i] << (i * 2);
            spr0 |= (uint8_t)maco_spr_palette[i] << (i * 2);
            spr1 |= (uint8_t)maco_spr_palette[4 + i] << (i * 2);
        }
        BGP_REG = fade_level ? bg : 0xff;
        OBP0_REG = fade_level ? spr0 : 0xff;
        OBP1_REG = fade_level ? spr1 : 0xff;
    }
#else
    if (_cpu == CGB_TYPE) {
#ifdef MACO_GB_LEVEL_TILESETS
        uint8_t pl = loaded_tile_level < MACO_GB_LEVEL_COUNT ? loaded_tile_level : 0;
        set_bkg_palette(0, MACO_BG_PALETTES, maco_level_bg_fade[pl] + (uint16_t)fade_level * MACO_BG_FADE_STRIDE);
#else
        set_bkg_palette(0, MACO_BG_PALETTES, maco_bg_fade + (uint16_t)fade_level * MACO_BG_FADE_STRIDE);
#endif
        set_sprite_palette(0, MACO_SPR_PALETTES, maco_spr_fade + (uint16_t)fade_level * MACO_SPR_FADE_STRIDE);
    }
#endif
#else
    set_palette(0, 1, maco_bg_fade + (uint16_t)fade_level * MACO_BG_FADE_STRIDE);
    set_palette(1, 1, maco_spr_fade + (uint16_t)fade_level * MACO_SPR_FADE_STRIDE);
#endif
    MACO_EXIT_ASSETS_BANK();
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

/* ---- name table access ---------------------------------------------------- */
#if !defined(MACO_TARGET_GB)
static uint16_t nt_base;

/* Direct VDP port writes; callers run with interrupts disabled so the line
   interrupt cannot interleave a register write with the address latch. */
static void put_cell(uint8_t col, uint8_t row, uint8_t tile) {
    uint16_t addr = nt_base + ((((uint16_t)row << 5) | col) << 1);
    VDP_CMD = (uint8_t)addr;
    VDP_CMD = (uint8_t)(addr >> 8);
    VDP_DATA = tile;
    VDP_DATA = 0;
}
#endif

static uint16_t gb_map_w(uint8_t level) {
#ifdef MACO_WIDE_MAPS
    return maco_map_widths[level < MACO_MAP_COUNT ? level : 0];
#else
    (void)level;
    return 40u;
#endif
}

static uint8_t level_meta_at(int16_t wc, uint8_t wr, uint16_t w) {
    uint8_t meta;
#ifdef MACO_GB_ASSETS_BANK
    uint8_t _prev_map_bank = _current_bank;
    /* Compact maps live in separate MBC5 map banks (gb_mbc_code.py), not in
       the assets bank.  Reading them through the assets bank returned
       unrelated bytes, leaving the blank sky tile behind erased text. */
    SWITCH_ROM(maco_gb_map_banks[loaded_level < MACO_MAP_COUNT ? loaded_level : 0]);
#endif
#ifdef MACO_WIDE_MAPS
    meta = level_cells[(uint16_t)(wr >> 1) * w + (uint8_t)(wc >> 1)];
#else
    meta = level_cells[row40[wr >> 1] + (uint8_t)(wc >> 1)];
#endif
#ifdef MACO_GB_ASSETS_BANK
    SWITCH_ROM(_prev_map_bank);
#endif
    return meta;
}

static uint8_t level_tile(int16_t wc, uint8_t wr, uint8_t *pal) {
    uint8_t meta, q;
    uint16_t w = gb_map_w(loaded_level);
    if (loaded_level == 0xFF || wc < 0 || wc >= (int16_t)(w << 1)) { *pal = MACO_FONT_PALETTE; return 0; }
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        meta = (uint8_t)maco_map_get((uint8_t)(wc >> 1), wr >> 1);
    } else {
        meta = level_meta_at(wc, wr, w);
    }
#else
    meta = level_meta_at(wc, wr, w);
#endif
    q = (uint8_t)((meta << 2) | ((wr & 1) << 1) | (wc & 1));
    {
        uint8_t t;
        MACO_ENTER_ASSETS_BANK();
#if defined(MACO_TARGET_GB) && defined(MACO_GB_LEVEL_TILESETS)
        {
            uint8_t pl = loaded_level < MACO_GB_LEVEL_COUNT ? loaded_level : 0;
            *pal = maco_level_meta_pal[pl][q];
            t = (uint8_t)maco_level_meta_tile[pl][q];
        }
#else
        *pal = maco_meta_pal[q];
        t = (uint8_t)maco_meta_tile[q];
#endif
        MACO_EXIT_ASSETS_BANK();
        return t;
    }
}

/* Column-major tile data (MACO_COL_ROWS per world column) is precomputed by
   the asset tool, so streaming a column is a straight copy. */
static const uint8_t blank_column[MACO_COL_ROWS];
#if defined(MACO_TARGET_GB)
static const uint8_t blank_attrs[MACO_COL_ROWS] = {MACO_FONT_PALETTE};
#endif

#if MACO_MAP_OVERLAY
static uint8_t overlay_direct;
#endif

static void write_column(int16_t wc) {
    uint8_t col = (uint8_t)wc & 31;
#if !defined(MACO_TARGET_GB)
    uint8_t i;
#endif
    const uint8_t *tiles = blank_column;
#if defined(MACO_TARGET_GB)
    const uint8_t *attrs = blank_attrs;
    uint8_t attr_buf[MACO_COL_ROWS];
#endif
    uint8_t col_buf[MACO_COL_ROWS];
    if (loaded_level != 0xFF && loaded_level < MACO_MAP_COUNT && wc >= 0 && wc < (int16_t)(gb_map_w(loaded_level) << 1)) {
        uint8_t _prev_mb = _current_bank;
        uint8_t wx = (uint8_t)(wc >> 1);
        uint8_t odd = (uint8_t)(wc & 1);
        uint8_t r;
        uint16_t w = gb_map_w(loaded_level);
        const uint8_t *cells = level_maps[loaded_level];
        SWITCH_ROM(maco_gb_map_banks[loaded_level]);
        for (r = 0; r < MACO_COL_ROWS; ++r) {
            uint8_t wr = (uint8_t)(r + FIRST_WORLD_ROW);
#ifdef MACO_WIDE_MAPS
            uint8_t meta = cells[(uint16_t)(wr >> 1) * w + wx];
#else
            uint8_t meta = cells[row40[wr >> 1] + wx];
#endif
            uint8_t q = (uint8_t)((meta << 2) | ((wr & 1) << 1) | odd);
            col_buf[r] = (uint8_t)maco_meta_tile[q];
#if defined(MACO_TARGET_GB)
            attr_buf[r] = (uint8_t)maco_meta_pal[q];
#endif
        }
        SWITCH_ROM(_prev_mb);
        tiles = col_buf;
#if defined(MACO_TARGET_GB)
        attrs = attr_buf;
#endif
    }
    {
        MACO_ENTER_ASSETS_BANK();
#if defined(MACO_TARGET_GB)
    set_bkg_tiles(col, FIRST_WORLD_ROW + NT_ROW_OFFSET, 1, LEVEL_ROWS, tiles);
    if (MACO_COLOR_GB) {
        VBK_REG = 1;
        set_bkg_tiles(col, FIRST_WORLD_ROW + NT_ROW_OFFSET, 1, LEVEL_ROWS, attrs);
        VBK_REG = 0;
    }
#else
    {
        uint16_t addr = nt_base + ((((uint16_t)(FIRST_WORLD_ROW + NT_ROW_OFFSET) << 5) | col) << 1);
        __asm__("di");
        for (i = LEVEL_ROWS; i; --i) {
            VDP_CMD = (uint8_t)addr;
            VDP_CMD = (uint8_t)(addr >> 8);
            VDP_DATA = *tiles++;
            VDP_DATA = 0;
            addr += 64;
        }
        __asm__("ei");
    }
#endif
        MACO_EXIT_ASSETS_BANK();
    }
#if MACO_MAP_OVERLAY
    if (!overlay_direct) maco_overlay_apply_column(wc);
#endif
}

#if MACO_MAP_OVERLAY
/* The largest board repaint (a full 8x8 metatile puzzle) patches 64 cells;
   a smaller queue forced a full load_view() with the LCD off for dozens of
   frames, which showed as a white flash on real DMG timing. */
#define GBDK_OVERLAY_DIRTY_MAX 64
static uint8_t overlay_dirty_x[GBDK_OVERLAY_DIRTY_MAX];
static uint8_t overlay_dirty_y[GBDK_OVERLAY_DIRTY_MAX];
static uint8_t overlay_dirty_count;
static uint8_t overlay_dirty_full;

uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    const uint8_t* cells;
    uint8_t res;
    uint8_t lvl = maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0;
    uint16_t w = gb_map_w(lvl);
    if (tx >= w || ty >= 15) return 0;
    {
        uint8_t _prev_mb = _current_bank;
        cells = level_maps[lvl];
        SWITCH_ROM(maco_gb_map_banks[lvl]);
        res = cells[(uint16_t)ty * w + tx];
        SWITCH_ROM(_prev_mb);
    }
    return res;
}

static void write_overlay_cell(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    meta = (uint8_t)maco_map_get(tx, ty);
    {
        MACO_ENTER_ASSETS_BANK();
#if defined(MACO_TARGET_GB)
    for (r = 0; r < 2; r++) {
        uint8_t row = (uint8_t)(NT_ROW_OFFSET + ty * 2 + r);
        if (row < FIRST_WORLD_ROW + NT_ROW_OFFSET ||
            row >= FIRST_WORLD_ROW + NT_ROW_OFFSET + LEVEL_ROWS) continue;
        for (c = 0; c < 2; c++) {
            uint8_t col = (uint8_t)((tx * 2 + c) & 31);
            uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
            set_bkg_tile_xy(col, row, maco_meta_tile[q]);
            if (MACO_COLOR_GB) {
                VBK_REG = 1;
                set_bkg_tile_xy(col, row, maco_meta_pal[q]);
                VBK_REG = 0;
            }
        }
    }
#else
    __asm__("di");
    for (r = 0; r < 2; r++) {
        uint8_t row = (uint8_t)(NT_ROW_OFFSET + ty * 2 + r);
        if (row < FIRST_WORLD_ROW + NT_ROW_OFFSET ||
            row >= FIRST_WORLD_ROW + NT_ROW_OFFSET + LEVEL_ROWS) continue;
        for (c = 0; c < 2; c++) {
            uint8_t col = (uint8_t)((tx * 2 + c) & 31);
            uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
            put_cell(col, row, maco_meta_tile[q]);
        }
    }
    __asm__("ei");
#endif
        MACO_EXIT_ASSETS_BANK();
    }
}

void plat_map_dirty(uint8_t tx, uint8_t ty) {
    uint8_t i;
    if (tx >= 40 || ty >= 15) return;
    if (overlay_direct) {
        write_overlay_cell(tx, ty);
        return;
    }
    if (overlay_dirty_full) return;
    for (i = 0; i < overlay_dirty_count; ++i) {
        if (overlay_dirty_x[i] == tx && overlay_dirty_y[i] == ty) return;
    }
    if (overlay_dirty_count >= GBDK_OVERLAY_DIRTY_MAX) {
        overlay_dirty_full = 1;
        overlay_dirty_count = 0;
        return;
    }
    overlay_dirty_x[overlay_dirty_count] = tx;
    overlay_dirty_y[overlay_dirty_count] = ty;
    overlay_dirty_count++;
}

void plat_map_dirty_all(void) {
    overlay_dirty_full = 1;
    overlay_dirty_count = 0;
}

static void flush_overlay_vblank(void) {
    uint8_t i, batch;
    if (!overlay_dirty_count) return;
#if defined(MACO_TARGET_GB)
    batch = overlay_dirty_count > 6 ? 6 : overlay_dirty_count;
#else
    batch = overlay_dirty_count > 5 ? 5 : overlay_dirty_count;
#endif
    for (i = 0; i < batch; ++i) {
        write_overlay_cell(overlay_dirty_x[i], overlay_dirty_y[i]);
    }
    for (i = batch; i < overlay_dirty_count; ++i) {
        overlay_dirty_x[i - batch] = overlay_dirty_x[i];
        overlay_dirty_y[i - batch] = overlay_dirty_y[i];
    }
    overlay_dirty_count = (uint8_t)(overlay_dirty_count - batch);
}
#endif

static void put_text_cell(uint8_t col, uint8_t row, uint8_t tile, uint8_t pal) {
#if defined(MACO_TARGET_GB)
    set_bkg_tile_xy(col, row, tile);
    if (MACO_COLOR_GB) { VBK_REG = 1; set_bkg_tile_xy(col, row, pal); VBK_REG = 0; }
#else
    (void)pal;
    __asm__("di");
    put_cell(col, row, tile);
    __asm__("ei");
#endif
}

/* MACO_DUCK_PROFILE: frame counters kept in WRAM (addresses in game.map), read
   from an emulator RAM dump. gb_prof_frames = frames drawn, gb_prof_late =
   frames whose work did not finish within one 59.7 Hz VBlank period. */
#ifdef MACO_DUCK_PROFILE
volatile uint16_t gb_prof_vbl;
uint16_t gb_prof_frames, gb_prof_late, gb_prof_last;
const uint8_t gb_prof_magic[4] = {0x4D, 0x50, 0x52, 0x46};
#endif

/* ---- interrupts: HUD band split + optional parallax band split -------- */
static uint8_t gbdk_hdma_type, gbdk_hdma_tick, gbdk_band_stage;
static uint8_t gbdk_split_line, gbdk_band_scroll;

static void vbl_isr(void) {
#ifdef MACO_DUCK_PROFILE
    gb_prof_vbl++;
#endif
    gbdk_band_stage = 0;
#if defined(MACO_TARGET_GB)
    SCX_REG = hud_scroll;
    LYC_REG = 15;
#else
    __WRITE_VDP_REG_UNSAFE(VDP_RSCX, hud_scroll);
    /* Re-arm the first line interrupt (end of HUD) for the next frame. */
    __WRITE_VDP_REG_UNSAFE(VDP_R10, SPLIT_LINE);
#endif
}

static void line_isr(void) {
#if defined(MACO_TARGET_GB)
    if (gbdk_hdma_type && !gbdk_band_stage && gbdk_split_line > 16 && gbdk_split_line < 136) {
        gbdk_band_stage = 1;
        SCX_REG = gbdk_band_scroll;
        LYC_REG = gbdk_split_line;
        return;
    }
    gbdk_band_stage = 0;
    SCX_REG = level_scroll;
    LYC_REG = 15;
#else
    if (gbdk_hdma_type && !gbdk_band_stage && gbdk_split_line > (SPLIT_LINE + 4) && gbdk_split_line < 176) {
        gbdk_band_stage = 1;
        __WRITE_VDP_REG_UNSAFE(VDP_RSCX, gbdk_band_scroll);
        __WRITE_VDP_REG_UNSAFE(VDP_R10, (uint8_t)(gbdk_split_line - SPLIT_LINE));
        return;
    }
    gbdk_band_stage = 0;
    __WRITE_VDP_REG_UNSAFE(VDP_RSCX, level_scroll);
    /* The VDP reloads its line counter after each interrupt; disable further
       ones this frame so none coincides with the VBlank interrupt. */
    __WRITE_VDP_REG_UNSAFE(VDP_R10, R10_INT_OFF);
#endif
}

void maco_gbdk_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    gbdk_hdma_type = type;
    if (type == 4) { /* FX_SPLIT_SCROLL: p1 = horizon scanline, p2 = upper band X */
        gbdk_split_line = (uint8_t)(p1 < 24 ? 24 : (p1 > 128 ? 128 : p1));
#if defined(MACO_TARGET_GB)
        gbdk_band_scroll = (uint8_t)p2;
#elif defined(__TARGET_gg)
        gbdk_band_scroll = (uint8_t)(48 - p2);
#else
        gbdk_band_scroll = (uint8_t)(-p2);
#endif
    } else if (type == 1) { /* FX_RASTER_WAVE: p1 = amplitude, p2 = speed */
        static const int8_t sin16[16] = {0, 2, 4, 5, 6, 5, 4, 2, 0, -2, -4, -5, -6, -5, -4, -2};
        uint8_t amp = (uint8_t)(p1 > 0 ? (p1 > 8 ? 8 : p1) : 3);
        gbdk_hdma_tick = (uint8_t)(gbdk_hdma_tick + (p2 > 0 ? (uint8_t)p2 : 1u));
        gbdk_split_line = 72;
        gbdk_band_scroll = (uint8_t)(level_scroll + (uint8_t)((sin16[(gbdk_hdma_tick >> 1) & 15u] * amp) >> 2));
    } else {
        gbdk_hdma_type = 0;
        gbdk_split_line = 0;
    }
}

static void init_sprite_table(void);

/* ROM resources are expanded one 256-byte block at a time. Tiles go straight
   to VRAM; maps/columns are unpacked to WRAM by maco_unpack_rom(). */
#if defined(MACO_BG_TILES_COMPRESSED) || defined(MACO_SPRITE_TILES_COMPRESSED)
static uint8_t rom_gfx_buffer[256];
#endif

#if defined(MACO_TARGET_GB)
/* Game Boy Color hardware General-Purpose DMA (GDMA, 0xFF51..0xFF55) copies
 * 16-byte-aligned blocks to VRAM twice as fast as CPU tile loops. */
static uint8_t gbc_gdma_tiles(uint16_t vram_dst, uint8_t count, const uint8_t *src) {
#if !defined(MACO_MONO_GB) && !defined(__TARGET_duck)
    uint16_t s = (uint16_t)src;
    if (!MACO_COLOR_GB || !count || count > 128u) return 0;
    if ((s & 15u) != 0u || (vram_dst & 15u) != 0u) return 0;
    if (s >= 0xE000u) return 0; /* echo/HRAM invalid for GBC DMA */
    HDMA1_REG = (uint8_t)(s >> 8);
    HDMA2_REG = (uint8_t)(s & 0xF0u);
    HDMA3_REG = (uint8_t)((vram_dst >> 8) & 0x1Fu);
    HDMA4_REG = (uint8_t)(vram_dst & 0xF0u);
    HDMA5_REG = (uint8_t)(count - 1u); /* bit7=0: immediate GDMA */
    return 1;
#else
    (void)vram_dst; (void)count; (void)src;
    return 0;
#endif
}
static void gb_upload_bkg(uint8_t tile, uint8_t count, const uint8_t *src) {
    uint16_t dst = (LCDC_REG & 0x10u) ? (uint16_t)(0x8000u + (uint16_t)tile * 16u)
                                      : (uint16_t)(0x9000u + (int16_t)(int8_t)tile * 16);
    if (gbc_gdma_tiles(dst, count, src)) return;
    set_bkg_data(tile, count, src);
}
static void gb_upload_spr(uint8_t tile, uint8_t count, const uint8_t *src) {
    if (gbc_gdma_tiles((uint16_t)(0x8000u + (uint16_t)tile * 16u), count, src)) return;
    set_sprite_data(tile, count, src);
}
#endif

#if defined(MACO_TARGET_GB) && defined(MACO_GB_LEVEL_TILESETS)
static void gb_load_level_tiles(uint8_t level) {
    if (level >= MACO_GB_LEVEL_COUNT || level == loaded_tile_level) return;
    MACO_ENTER_ASSETS_BANK();
    gb_upload_bkg(0, (uint8_t)maco_level_tile_count[level], maco_level_tiles[level]);
    MACO_EXIT_ASSETS_BANK();
    loaded_tile_level = level;
    apply_palettes();
}
#endif

static void upload_bkg_tiles(void) {
#if defined(MACO_TARGET_GB) && defined(MACO_GB_LEVEL_TILESETS)
    gb_load_level_tiles(0);
#else
    MACO_ENTER_ASSETS_BANK();
#if defined(MACO_BG_TILES_COMPRESSED)
    uint8_t i;
#if defined(MACO_TARGET_GB)
    uint8_t tile = 0;
#else
    uint16_t tile = 0;
#endif
    for (i = 0; i < MACO_BG_TILES_CHUNKS; ++i) {
        const MacoRomChunk *chunk = &maco_bg_tiles_chunks[i];
        maco_lz_decompress(maco_bg_tiles_lz + chunk->offset, chunk->packed,
                           rom_gfx_buffer, chunk->out);
#if defined(MACO_TARGET_GB)
        gb_upload_bkg(tile, (uint8_t)(chunk->out / MACO_BG_TILE_BYTES), rom_gfx_buffer);
#else
        set_bkg_4bpp_data(tile, (uint16_t)(chunk->out / MACO_BG_TILE_BYTES), rom_gfx_buffer);
#endif
        tile += (uint16_t)(chunk->out / MACO_BG_TILE_BYTES);
    }
#else
#if defined(MACO_TARGET_GB)
    gb_upload_bkg(0, MACO_BG_TILE_COUNT, maco_bg_tiles);
#else
    set_bkg_4bpp_data(0, MACO_BG_TILE_COUNT, maco_bg_tiles);
#endif
#endif
    MACO_EXIT_ASSETS_BANK();
#endif
}

static void upload_sprite_tiles(void) {
    MACO_ENTER_ASSETS_BANK();
#if defined(MACO_SPRITE_TILES_COMPRESSED)
    uint8_t i;
    uint8_t tile = SPR_TILE_BASE;
    for (i = 0; i < MACO_SPRITE_TILES_CHUNKS; ++i) {
        const MacoRomChunk *chunk = &maco_sprite_tiles_chunks[i];
        maco_lz_decompress(maco_sprite_tiles_lz + chunk->offset, chunk->packed,
                           rom_gfx_buffer, chunk->out);
#if defined(MACO_TARGET_GB)
        gb_upload_spr(tile, (uint8_t)(chunk->out / MACO_SPRITE_TILE_BYTES), rom_gfx_buffer);
#else
        set_sprite_4bpp_data(tile, (uint8_t)(chunk->out / MACO_SPRITE_TILE_BYTES), rom_gfx_buffer);
#endif
        tile += (uint8_t)(chunk->out / MACO_SPRITE_TILE_BYTES);
    }
#else
#if defined(MACO_TARGET_GB)
    gb_upload_spr(SPR_TILE_BASE, MACO_SPRITE_TILE_COUNT, maco_sprite_tiles);
#else
    set_sprite_4bpp_data(SPR_TILE_BASE, MACO_SPRITE_TILE_COUNT, maco_sprite_tiles);
#endif
#endif
    MACO_EXIT_ASSETS_BANK();
}

void plat_init(void) {
    uint8_t i;
    {
        MACO_ENTER_ASSETS_BANK();
        maco_unpack_rom();
        MACO_EXIT_ASSETS_BANK();
    }
    DISPLAY_OFF;
    text_count = shown_count = text_force = text_changed = keys = previous_keys = pressed_keys = 0;
    oam_count = oam_used = 0;
    loaded_level = 0xFF;
    loaded_col = 0;
    cam_x = 0;
    music_on = sfx_on = 0;
    fade_level = fade_target = 8;
    fade_count = 0;
#if defined(MACO_TARGET_GB)
    if (MACO_COLOR_GB) cpu_fast();
    NR52_REG = 0x80; NR50_REG = 0x77; NR51_REG = 0x33; NR10_REG = 0;
    upload_bkg_tiles();
    upload_sprite_tiles();
    fill_bkg_rect(0, 0, 32, 32, 1);
    if (MACO_COLOR_GB) { VBK_REG = 1; fill_bkg_rect(0, 0, 32, 32, MACO_FONT_PALETTE); VBK_REG = 0; }
    BGP_REG = 0xe4;
    OBP0_REG = 0xe4;
    hud_scroll = 0;
    SCY_REG = MACO_CAM_Y;
    SPRITES_8x16;
    for (i = 0; i < 40; ++i) hide_sprite(i);
    CRITICAL {
        STAT_REG |= STATF_LYC;
        LYC_REG = 15;
        add_VBL(vbl_isr);
        add_LCD(line_isr);
    }
    set_interrupts(VBL_IFLAG | LCD_IFLAG);
    SHOW_BKG; SHOW_SPRITES;
#else
    /* The name table is 2 KiB aligned; masking drops GBDK's Game Gear offset. */
    nt_base = (uint16_t)get_bkg_xy_addr(0, 0) & 0xF800u;
    upload_bkg_tiles();
    upload_sprite_tiles();
    __asm__("di");
    for (i = 0; i < 28; ++i) {
        uint8_t c;
        for (c = 0; c < 32; ++c) put_cell(c, i, 0);
    }
    __asm__("ei");
    hud_scroll = 0;
#if defined(__TARGET_gg)
    __WRITE_VDP_REG(VDP_RSCY, 200);
#else
    __WRITE_VDP_REG(VDP_RSCY, 0);
    HIDE_LEFT_COLUMN;
#endif
    SPRITES_8x16;
    for (i = 0; i < 64; ++i) hide_sprite(i);
    PSG = PSG_LATCH | PSG_CH0 | PSG_VOLUME | 0x0F;
    PSG = PSG_LATCH | PSG_CH1 | PSG_VOLUME | 0x0F;
    PSG = PSG_LATCH | PSG_CH2 | PSG_VOLUME | 0x0F;
    PSG = PSG_LATCH | PSG_CH3 | PSG_VOLUME | 0x0F;
    __WRITE_VDP_REG(VDP_R10, SPLIT_LINE);
    CRITICAL {
        add_VBL(vbl_isr);
        add_LCD(line_isr);
    }
    set_interrupts(VBL_IFLAG | LCD_IFLAG);
#endif
    init_sprite_table();
    apply_palettes();
#if defined(MACO_TARGET_GB)
    fill_bkg_rect(0, FIRST_WORLD_ROW + NT_ROW_OFFSET, 32, LEVEL_ROWS, 0);
    if (MACO_COLOR_GB) { VBK_REG = 1; fill_bkg_rect(0, FIRST_WORLD_ROW + NT_ROW_OFFSET, 32, LEVEL_ROWS, MACO_FONT_PALETTE); VBK_REG = 0; }
#endif
    DISPLAY_ON;
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    const uint8_t *cells;
    uint16_t w = gb_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_MAP_OVERLAY
    {
        int16_t override = maco_overlay_solid((int16_t)(x >> 4), (int16_t)(y >> 4));
        if (override >= 0) return (uint8_t)override;
    }
#endif
    {
        uint8_t solid;
        uint8_t lvl = level < MACO_MAP_COUNT ? level : 0;
        uint8_t _prev_mb = _current_bank;
        uint8_t meta;
        cells = level_maps[lvl];
        SWITCH_ROM(maco_gb_map_banks[lvl]);
#ifdef MACO_WIDE_MAPS
        meta = cells[(uint16_t)((uint8_t)y >> 4) * w + (uint8_t)(x >> 4)];
#else
        meta = cells[row40[(uint8_t)y >> 4] + (uint8_t)(x >> 4)];
#endif
        SWITCH_ROM(_prev_mb);
        solid = maco_meta_solid[meta];
        return solid;
    }
}

void plat_begin_frame(void) {
    text_count = 0;
    next_text = texts;
    next_shown = shown;
    oam_count = 0;
}

static uint8_t spr_tile[MACO_SPRITE_ID_MAX + 1];
#if defined(MACO_TARGET_GB)
static uint8_t spr_pal[MACO_SPRITE_ID_MAX + 1];
#endif

static void init_sprite_table(void) {
    uint8_t g, slot;
    MACO_ENTER_ASSETS_BANK();
    for (g = 0; g <= MACO_SPRITE_ID_MAX; ++g) {
        slot = maco_sprite_slot[g];
        spr_tile[g] = slot == 0xFF ? 0xFF : (uint8_t)(SPR_TILE_BASE + maco_sprite_base[slot]);
#if defined(MACO_TARGET_GB)
        spr_pal[g] = slot == 0xFF ? 0 : maco_sprite_pal[slot];
#endif
    }
    MACO_EXIT_ASSETS_BANK();
}

/* Writes the two 8x16 halves of a 16x16 actor straight into shadow OAM. */
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t tile, n, sy;
    int16_t sx;
    if (graph > MACO_SPRITE_ID_MAX || (tile = spr_tile[graph]) == 0xFF) return;
    sx = x - 8;
    if (sx <= -16 || sx >= MACO_VIEW_W || y <= -8 || y >= MACO_VIEW_H + 8) return;
    n = oam_count;
#if defined(MACO_TARGET_GB)
    if (n > 38) return;
    oam_count = n + 2;
    {
        OAM_item_t *o = &shadow_OAM[n];
        uint8_t prop = spr_pal[graph];
#ifdef MACO_MONO_GB
        if (prop) prop = S_PALETTE;
#endif
        sy = (uint8_t)(y - 8 + DEVICE_SPRITE_PX_OFFSET_Y);
        sx += DEVICE_SPRITE_PX_OFFSET_X;
        if (flip) { prop |= S_FLIPX; tile += 2; }
        o->y = sy; o->x = (uint8_t)sx; o->tile = tile; o->prop = prop;
        ++o;
        o->y = sy; o->x = (uint8_t)(sx + 8); o->tile = flip ? tile - 2 : tile + 2; o->prop = prop;
    }
#else
    if (n > 62) return;
    oam_count = n + 2;
    {
        uint8_t *xt = (uint8_t *)&shadow_OAM[0x40 + (n << 1)];
        sy = (uint8_t)(y - 8 + DEVICE_SPRITE_PX_OFFSET_Y);
        if (sy == VDP_SAT_TERM) sy++;
        sx += DEVICE_SPRITE_PX_OFFSET_X;
        if (flip) tile += 4;
        shadow_OAM[n] = sx >= 0 ? sy : 0xC0;
        shadow_OAM[n + 1] = sy;
        xt[0] = (uint8_t)sx; xt[1] = tile;
        xt[2] = (uint8_t)(sx + 8); xt[3] = tile + 2;
    }
#endif
}

static uint8_t text_col(int16_t x) {
    int16_t c = x >> 3;
    if (c < 0) return TEXT_COL0;
    return (uint8_t)((c >= TEXT_COLS ? TEXT_COLS - 1 : c) + TEXT_COL0);
}

static uint8_t text_row(int16_t y) {
    int16_t r;
    /* Top HUD text uses screen coordinates (0..15); map text includes the
       camera base added by the game scripts. */
    if (y >= MACO_CAM_Y) y -= MACO_CAM_Y;
    r = y >> 3;
    if (r < 0) return 0;
    return r >= TEXT_ROWS ? TEXT_ROWS - 1 : (uint8_t)r;
}

/* Draws are compared with the previous frame as they are queued; the name
   table is only touched (and grid positions computed) when something changed. */

static void queue_text(const char *text, int16_t value, uint8_t is_int, int16_t x, int16_t y) {
    TextDraw *t = next_text, *old = next_shown;
    if (text_count >= MAX_TEXTS) return;
    if (text_count >= shown_count || old->text != text || old->value != value ||
        old->x != x || old->y != y || old->is_int != is_int)
        text_changed = 1;
    text_count++;
    next_text = t + 1;
    next_shown = old + 1;
    t->text = text; t->value = value; t->is_int = is_int; t->x = x; t->y = y;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) { if (text) queue_text(text, 0, 0, x, y); }
void maco_draw_int(int16_t value, int16_t x, int16_t y) { queue_text(0, value, 1, x, y); }

/* Screen text position -> name table cell (column relative to the camera
   outside the HUD band so the text appears where it was drawn). */
static uint8_t nt_row(uint8_t row) {
#if defined(MACO_TARGET_GB)
    return row < 2 ? (uint8_t)(NT_HUD_ROW + row) : (uint8_t)(row + 12);
#else
    return row;
#endif
}

static void restore_cell(uint8_t row, int16_t wc) {
    uint8_t pal, tile = 0;
    if (row < 2) { put_text_cell((uint8_t)(HUD_COL0 + wc), nt_row(row), 0, MACO_FONT_PALETTE); return; }
    tile = level_tile(wc, (uint8_t)(nt_row(row) - NT_ROW_OFFSET), &pal);
    put_text_cell((uint8_t)wc & 31, nt_row(row), tile, pal);
}

static uint8_t write_text(TextDraw *t) {
    char digits[7];
    const char *s = t->text;
    uint8_t col = t->column, length = 0, c;
    int16_t base = t->row < 2 ? 0 : (cam_x >> 3);
    if (t->is_int) {
        uint16_t v = (uint16_t)(t->value < 0 ? -t->value : t->value);
        uint8_t n = 6;
        digits[6] = 0;
        do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
        if (t->value < 0) digits[--n] = '-';
        s = &digits[n];
    }
    while (*s && col < TEXT_COLS + TEXT_COL0) {
        c = (uint8_t)*s++;
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c < MACO_FONT_FIRST || c >= MACO_FONT_FIRST + MACO_FONT_COUNT) c = '?';
        if (t->row < 2) put_text_cell((uint8_t)(HUD_COL0 + col), nt_row(t->row), (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST), MACO_FONT_PALETTE);
        else put_text_cell((uint8_t)(base + col) & 31, nt_row(t->row), (uint8_t)(MACO_FONT_BASE + c - MACO_FONT_FIRST), MACO_FONT_PALETTE);
        col++; length++;
    }
    t->length = length;
    return length;
}

static uint8_t text_base_col[MAX_TEXTS];

static void commit_text(void) {
    uint8_t i, j, force = text_force;
    if (text_count == shown_count && !force && !text_changed) return;
    text_force = 0;
    text_changed = 0;
    /* Erase removed trailing entries first. */
    for (i = text_count; i < shown_count; i++)
        for (j = 0; j < shown[i].length; j++)
            restore_cell(shown[i].row, (int16_t)(text_base_col[i] + shown[i].column + j));
    /* Update only entries that actually changed (or all when forced). */
    for (i = 0; i < text_count; i++) {
        uint8_t same = !force && i < shown_count &&
                       texts[i].text == shown[i].text &&
                       texts[i].value == shown[i].value &&
                       texts[i].x == shown[i].x &&
                       texts[i].y == shown[i].y &&
                       texts[i].is_int == shown[i].is_int;
        if (same) {
            texts[i].column = shown[i].column;
            texts[i].row = shown[i].row;
            texts[i].length = shown[i].length;
            continue;
        }
        texts[i].column = text_col(texts[i].x);
        texts[i].row = text_row(texts[i].y);
        {
            uint8_t new_base = texts[i].row < 2 ? 0 : (uint8_t)(cam_x >> 3);
            uint8_t old_len = (i < shown_count) ? shown[i].length : 0;
            uint8_t same_pos = (i < shown_count) &&
                               shown[i].row == texts[i].row &&
                               shown[i].column == texts[i].column &&
                               text_base_col[i] == new_base;
            if (old_len && !same_pos) {
                for (j = 0; j < old_len; j++)
                    restore_cell(shown[i].row, (int16_t)(text_base_col[i] + shown[i].column + j));
            }
            text_base_col[i] = new_base;
            write_text(&texts[i]);
            if (same_pos && texts[i].length < old_len) {
                for (j = texts[i].length; j < old_len; j++)
                    restore_cell(texts[i].row, (int16_t)(new_base + texts[i].column + j));
            }
        }
        shown[i] = texts[i];
    }
    shown_count = text_count;
}

static void load_view(void) {
    uint8_t i;
    int16_t first = (cam_x >> 3) + LOAD_SHIFT;
    DISPLAY_OFF;
#if MACO_MAP_OVERLAY
    overlay_direct = 1;
#endif
    for (i = 0; i < LOAD_COLS; ++i) write_column(first + i);
#if MACO_MAP_OVERLAY
    maco_overlay_apply_all();
    overlay_direct = 0;
    overlay_dirty_full = 0;
    overlay_dirty_count = 0;
#endif
    loaded_col = first;
    text_force = 1;       /* text cells may have been overwritten */
    DISPLAY_ON;
}

static void stream_columns(void) {
    int16_t first = (cam_x >> 3) + LOAD_SHIFT;
    int16_t diff = first - loaded_col;
    if (!diff) return;
    if (diff == 1) { write_column(first + LOAD_COLS - 1); loaded_col = first; }
    else if (diff == -1) { write_column(first); loaded_col = first; }
    else load_view();
}

void plat_clear_scene(void) {}

void plat_end_frame(uint8_t has_tiled, int16_t scroll_x) {
    uint8_t i, level = has_tiled ? maco_platform_level : 0xFF;
    for (i = oam_count; i < oam_used; ++i) hide_sprite(i);
    oam_used = oam_count;
    if (!has_tiled) scroll_x = 0;
#ifdef MACO_WIDE_MAPS
    /* Let the core camera and actor clamps use the real map width. */
    if (level != 0xFF) maco_world_width = (int16_t)(gb_map_w(level) << 4);
#endif
    vsync();
#ifdef MACO_DUCK_PROFILE
    {
        uint16_t now = gb_prof_vbl;
        if (gb_prof_frames && (uint16_t)(now - gb_prof_last) > 1) gb_prof_late++;
        gb_prof_last = now;
        gb_prof_frames++;
    }
#endif
    /* VRAM updates run at the start of vertical blank. */
    if (level != loaded_level) {
        loaded_level = level;
        if (level != 0xFF) level_cells = level_maps[level < MACO_MAP_COUNT ? level : 0];
        cam_x = scroll_x;
        load_view();
    } else if (level != 0xFF) {
        cam_x = scroll_x;
        stream_columns();
#if MACO_MAP_OVERLAY
        if (overlay_dirty_full) load_view();
        else flush_overlay_vblank();
#endif
    }
#if defined(MACO_TARGET_GB)
    level_scroll = (uint8_t)cam_x;
#elif defined(__TARGET_gg)
    level_scroll = (uint8_t)(48 - cam_x);
#else
    level_scroll = (uint8_t)(-cam_x);
#endif
    commit_text();
    if (fade_count && !--fade_count) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        apply_palettes();
        fade_count = fade_level != fade_target ? fade_delay : 0;
    }
    audio_tick();
    previous_keys = keys;
    keys = joypad();
    pressed_keys = keys & ~previous_keys;
}

static uint8_t key_mask(uint8_t key) {
    switch (key) {
        case 0: return J_LEFT;
        case 1: return J_RIGHT;
        case 2: return J_UP;
        case 3: return J_DOWN;
        /* Separate action buttons on every GBDK target (GB / GBC / SMS / GG):
           FIRE = A (jump/action), ESC = B (fire/aim/secondary), ENTER = Start.
           Previously A and B were merged into FIRE and ESC reused Start, which
           made B jump instead of firing in run-and-gun scripts. */
        case 4: return J_A;
        case 5: return J_B;
        case 6: return J_START;
#ifdef J_SELECT
        case 7: return J_SELECT;
#endif
        default: return 0;
    }
}

uint8_t maco_key_down(uint8_t key) { return (keys & key_mask(key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return (pressed_keys & key_mask(key)) != 0; }
#if defined(MACO_TARGET_GB)
/* MBC SRAM battery-backed save slots at 0xA000 (magic-guarded, readback-safe). */
void maco_save_var(uint8_t id, int16_t *value) {
    volatile uint8_t *ram = (volatile uint8_t *)0xA000u;
    uint16_t off;
    if (!value || id >= 32u) return;
    ENABLE_RAM;
    if (ram[0] != 'M' || ram[1] != 'C' || ram[2] != 0x83u || ram[3] != 0xA5u) {
        uint8_t i;
        ram[0] = 'M'; ram[1] = 'C'; ram[2] = 0x83u; ram[3] = 0xA5u;
        if (ram[0] != 'M' || ram[3] != 0xA5u) { DISABLE_RAM; return; }
        for (i = 0; i < 32u; i++) ram[4u + (uint16_t)i * 3u + 2u] = 0;
    }
    off = 4u + (uint16_t)id * 3u;
    ram[off] = (uint8_t)((uint16_t)*value & 0xFFu);
    ram[off + 1u] = (uint8_t)((uint16_t)*value >> 8);
    ram[off + 2u] = 0xA5u;
    DISABLE_RAM;
}
void maco_restore_var(uint8_t id, int16_t *value) {
    volatile uint8_t *ram = (volatile uint8_t *)0xA000u;
    uint16_t off;
    if (!value || id >= 32u) return;
    ENABLE_RAM;
    if (ram[0] == 'M' && ram[1] == 'C' && ram[2] == 0x83u && ram[3] == 0xA5u) {
        off = 4u + (uint16_t)id * 3u;
        if (ram[off + 2u] == 0xA5u)
            *value = (int16_t)((uint16_t)ram[off] | ((uint16_t)ram[off + 1u] << 8));
    }
    DISABLE_RAM;
}
#else
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
#endif

#if defined(MACO_TARGET_GB)
/* Hardware capability hooks (Game Boy / GBC: window plane & NR51 stereo pan). */
void maco_gbdk_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer == 0) {
        move_bkg((uint8_t)sx, (uint8_t)sy);
    } else if (layer == 1) {
        move_win((uint8_t)(sx + 7), (uint8_t)sy);
    }
}
void maco_gbdk_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    if (x2 > x1 && y2 > y1) {
        uint8_t wx = (uint8_t)(x1 < 0 ? 7 : (x1 > 160 ? 167 : x1 + 7));
        uint8_t wy = (uint8_t)(y1 < 0 ? 0 : (y1 > 144 ? 144 : y1));
        move_win(wx, wy);
        SHOW_WIN;
    } else {
        HIDE_WIN;
    }
}
void maco_gbdk_set_audio_pan(int16_t handle, int16_t pan) {
    uint8_t left = 0x30u;  /* CH1+CH2 left */
    uint8_t right = 0x03u; /* CH1+CH2 right */
    (void)handle;
    if (pan < -33) right = 0;
    else if (pan > 33) left = 0;
    NR51_REG = (uint8_t)(left | right);
}
#elif defined(__TARGET_sms) || defined(__TARGET_gg)
/* Hardware capability hooks (SMS/GG: VDP scroll & Game Gear stereo port 0x06). */
#if defined(__TARGET_gg)
static __sfr __at(0x06) gg_stereo_port;
#endif
void maco_gbdk_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer == 0) move_bkg((uint8_t)sx, (uint8_t)sy);
}
void maco_gbdk_set_audio_pan(int16_t handle, int16_t pan) {
    (void)handle;
#if defined(__TARGET_gg)
    {
        uint8_t mask = 0xFFu;
        if (pan < -33) mask = 0xF0u;      /* Left only */
        else if (pan > 33) mask = 0x0Fu;  /* Right only */
        gg_stereo_port = mask;
    }
#else
    (void)pan;
#endif
}
#endif

void main(void) {
    maco_run();
}
