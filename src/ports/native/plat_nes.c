/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* NES NROM/CHR-RAM native platform. No bytecode interpreter. GPL-2.0.
 * Level loads use a short PPU-off rebuild; normal scrolling streams the exposed
 * nametable column during VBlank and scrolls the two-table ring in hardware. */
#include <string.h>
#include "neslib.h"
#include "maco_rt.h"
#define MACO_COMPRESS_NO_EXPAND
#include "maco_assets.h"
#ifndef MACO_MAP_WIDTH
#define MACO_MAP_WIDTH 40
#endif
#define NES_MAP_COLS (MACO_MAP_WIDTH * 2)
#define NES_ROW_OFF(r) ((uint16_t)(r) * MACO_MAP_WIDTH)
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING) && !MACO_MAP_OVERLAY
#define NES_FAST_PLAT 1
#endif
#if defined(MACO_BG_TILES_COMPRESSED) || defined(MACO_SPRITE_TILES_COMPRESSED)
#include "maco_compress.h"
#endif

static uint8_t keys, pressed, previous, oam, prev_oam;
#ifdef MACO_DIRECT_KEYS
uint8_t maco_keys, maco_pressed;
#endif
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
extern void maco_nes_use_palette_lut(void);
extern volatile uint8_t maco_frame_ready;
extern uint8_t maco_split_next_active, maco_split_next_ctrl, maco_split_next_x;
#ifdef __CC65__
#pragma zpsym("maco_frame_ready")
#pragma zpsym("maco_split_next_active")
#pragma zpsym("maco_split_next_ctrl")
#pragma zpsym("maco_split_next_x")
#endif
extern const uint8_t *maco_stream_cells, *maco_stream_r2;
extern const void *maco_stream_meta;
extern uint8_t *maco_stream_out;
extern uint8_t maco_stream_qx, maco_stream_q2, maco_stream_ahi, maco_stream_alo, maco_stream_hud;
extern void maco_nes_stream_tiles(void);
extern void maco_nes_stream_attrs(void);
#ifdef MACO_NES_MMC3
extern void maco_nes_mmc3_init(void);
extern void __fastcall__ maco_mmc3_set_data(uint8_t bank);
#if defined(MACO_NES_LEVEL_TILESETS) || defined(MACO_NES_CODE_BANKING)
extern uint8_t __fastcall__ maco_mmc3_data_enter(uint8_t bank);
extern uint8_t __fastcall__ maco_mmc3_data_leave(void);
#endif
#ifdef MACO_NES_LEVEL_TILESETS
extern const uint8_t *maco_row_cells, *maco_row_meta;
extern uint8_t maco_row_first, maco_row_half, maco_row_phys;
extern void maco_nes_expand_row(void);
#endif
#ifndef MACO_GFX_BANK
#define MACO_GFX_BANK 1
#endif
#ifndef MACO_MAP_BANK
#define MACO_MAP_BANK 2
#endif
#define MACO_NES_SELECT_GFX() maco_mmc3_set_data(MACO_GFX_BANK)
#define MACO_NES_SELECT_MAP() maco_mmc3_set_data(MACO_MAP_BANK)
#ifdef MACO_NES_CODE_BANKING
#define NES_BANK_ENTER(b) maco_mmc3_data_enter(b)
#define NES_BANK_LEAVE() maco_mmc3_data_leave()
#else
#define NES_BANK_ENTER(b) (maco_mmc3_set_data(b), 1)
#define NES_BANK_LEAVE() ((void)0)
#endif
#else
#define MACO_NES_SELECT_GFX() ((void)0)
#define MACO_NES_SELECT_MAP() ((void)0)
#define NES_BANK_ENTER(b) (1)
#define NES_BANK_LEAVE() ((void)0)
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma rodata-name(push, "GAMEDATA")
#endif
const uint8_t maco_nes_palette_lut[64] = {
    0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,
    16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,
    32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,
    48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63
};
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma rodata-name(pop)
#endif
static uint8_t loaded_level = 255, loaded_tiled;
static int16_t loaded_x = -1;
static uint8_t stream_update_queued;
/* Worst case in queue_frame_update: 33 (stream column) + 64 (diff_upd) + 1 (EOF) = 98 bytes;
   also doubles as lz_buffer during ppu_off boot asset decompression. */
static uint8_t text_buffer[132];
#if MACO_MAP_OVERLAY
#define NES_OVERLAY_DIRTY_MAX 64
/* Queue up to 10 overlay cells per VBlank (13 update bytes each + EOF fits
   text_buffer's 132 bytes) so menu/board transitions never blank the PPU. */
static uint8_t overlay_dirty_x[NES_OVERLAY_DIRTY_MAX], overlay_dirty_y[NES_OVERLAY_DIRTY_MAX];
static uint8_t overlay_dirty_count, overlay_dirty_full, overlay_direct_vram;
static uint8_t make_attribute(uint8_t tiled, int16_t first_col, uint8_t pcol, uint8_t arow, uint8_t hud_top);
#endif
/* Map-overlay code-banked builds have 8 KiB PRG-RAM for BSS and games with
   richer HUDs need more than 8 text runs. NROM keeps the tight 8-entry table. */
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING) && MACO_MAP_OVERLAY
#define MACO_NES_TEXT_MAX 16
#else
#define MACO_NES_TEXT_MAX 8
#endif
typedef struct { const char *text; int16_t value; uint8_t col, row, is_int, len; } NesText;
static NesText ntexts[MACO_NES_TEXT_MAX], nshown[MACO_NES_TEXT_MAX];
static uint8_t ntext_count, nshown_count, ntext_changed, ntext_dirty_mask;
static int16_t shown_col;
static uint8_t fade_level = 4, fade_target = 4, fade_delay, fade_left;
#define PPU_CTRL (*(volatile uint8_t *)0x2000)
#define PPU_STATUS (*(volatile uint8_t *)0x2002)
#define PPU_SCROLL (*(volatile uint8_t *)0x2005)
#define PPU_ADDR (*(volatile uint8_t *)0x2006)
#define PPU_DATA (*(volatile uint8_t *)0x2007)
#define APU(a) (*(volatile uint8_t *)(a))
static void ppu_vram_adr(uint16_t address) {
    (void)PPU_STATUS;
    PPU_ADDR = (uint8_t)(address >> 8);
    PPU_ADDR = (uint8_t)address;
}
static void write_sprite0_bg_tile(void) {
    uint8_t i;
    ppu_vram_adr(0x0FF0);
    for (i = 0; i < 7; ++i) PPU_DATA = 0;
    PPU_DATA = 0x80;
    for (i = 0; i < 8; ++i) PPU_DATA = 0;
}
static void write_sprite0_spr_tile(void) {
    uint8_t i;
    ppu_vram_adr(0x1FF0);
    PPU_DATA = 0x80;
    for (i = 0; i < 15; ++i) PPU_DATA = 0;
}
#ifdef MACO_NES_LEVEL_TILESETS
static uint8_t loaded_tileset = 255;
/* Copy the selected level's background patterns into CHR RAM. The caller
   must hold the PPU in forced blank (plat_init or a full level reload). */
static void maco_nes_load_level_tiles(uint8_t level) {
    if (level >= maco_nes_level_count) level = 0;
    if (level == loaded_tileset) return;
    if (maco_mmc3_data_enter(maco_nes_level_bank[level])) {
        ppu_vram_adr(0);
        vram_write(maco_level_tiles[level], (unsigned)maco_level_tile_count[level] * 16);
        if (maco_level_tile_count[level] < 256) write_sprite0_bg_tile();
        maco_mmc3_data_leave();
        loaded_tileset = level;
    }
}
#endif
#ifndef MACO_DIRECT_KEYS
static const uint8_t key_masks[8] = {PAD_LEFT,PAD_RIGHT,PAD_UP,PAD_DOWN,PAD_A,PAD_B,PAD_START,PAD_SELECT};
#endif
static void tone(uint8_t channel, uint16_t period) {
    if (channel) {
        APU(0x4004) = period ? 0x7a : 0x30;
        APU(0x4006) = (uint8_t)period; APU(0x4007) = (uint8_t)(period >> 8);
    } else {
        APU(0x4000) = period ? 0x7a : 0x30;
        APU(0x4002) = (uint8_t)period; APU(0x4003) = (uint8_t)(period >> 8);
    }
}
void maco_play_music(uint8_t id) {
    if (!id || id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0;
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_LEVEL_TILESETS)
    if (NES_BANK_ENTER(MACO_GFX_BANK)) {
        music_left = maco_music_frames[0];
        tone(0, maco_music_period[0]);
        NES_BANK_LEAVE();
    }
#else
    music_left = maco_music_frames[0];
    tone(0, maco_music_period[0]);
#endif
}
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
#if !defined(MACO_NES_CODE_BANKING) || MACO_NES_HAS_STOP_SFX
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
#endif
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) {
    if (!id || id != MACO_SFX_ID) return;
    sfx_on = 1; sfx_pos = 0;
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_LEVEL_TILESETS)
    if (NES_BANK_ENTER(MACO_GFX_BANK)) {
        sfx_left = maco_sfx_frames[0];
        tone(1, maco_sfx_period[0]);
        NES_BANK_LEAVE();
    }
#else
    sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]);
#endif
}
static void audio_tick(void) {
    uint8_t adv_m = music_on && !--music_left;
    uint8_t adv_s = sfx_on && !--sfx_left;
    if (!adv_m && !adv_s) return;
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_LEVEL_TILESETS)
    if (!NES_BANK_ENTER(MACO_GFX_BANK)) return;
#endif
    if (adv_m) {
        if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0;
        music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]);
    }
    if (adv_s) {
        if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); }
        else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); }
    }
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_LEVEL_TILESETS)
    NES_BANK_LEAVE();
#endif
}
#if !defined(MACO_NES_CODE_BANKING)
/* Hardware capability hook (drives Sprite-0 split-scroll offset cleanly). */
static uint8_t nes_hdma_type, nes_hdma_tick;
static int16_t nes_hdma_p1, nes_hdma_p2;
void maco_nes_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    nes_hdma_type = type;
    nes_hdma_p1 = p1;
    nes_hdma_p2 = p2;
    (void)nes_hdma_p1;
}
#endif
#ifndef MACO_DIRECT_KEYS
uint8_t maco_key_down(uint8_t key) { return key < 8 && (keys & key_masks[key]); }
uint8_t maco_key_pressed(uint8_t key) { return key < 8 && (pressed & key_masks[key]); }
#endif
static uint8_t glyph_tile(uint8_t ch) {
    if (ch >= 'a' && ch <= 'z') ch -= 32;
    if (ch < 32 || ch > 95) ch = '?';
    return (uint8_t)(ch - 32 + MACO_FONT_BASE);
}
#ifdef NES_FAST_PLAT
#ifdef __CC65__
#pragma static-locals(push, on)
#endif
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    uint8_t i, col, row;
    NesText *t, *s;
    if (!text || (uint16_t)x >= 256u || (uint16_t)y >= 240u) return;
    i = ntext_count;
    if (i >= MACO_NES_TEXT_MAX) return;
    col = (uint8_t)((uint8_t)x >> 3); row = (uint8_t)((uint8_t)y >> 3);
    if (i < nshown_count) {
        s = &nshown[i];
        if (s->text == text && s->value == 0 && s->col == col &&
            s->row == row && s->is_int == 0) {
            ntext_count = (uint8_t)(i + 1);
            return;
        }
    }
    ntext_changed = 1;
    ntext_dirty_mask = (uint8_t)(ntext_dirty_mask | (uint8_t)(1u << i));
    t = &ntexts[i];
    t->text = text; t->value = 0; t->col = col; t->row = row;
    t->is_int = 0; t->len = 0;
    ntext_count = (uint8_t)(i + 1);
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    uint8_t i, col, row;
    NesText *t, *s;
    if ((uint16_t)x >= 256u || (uint16_t)y >= 240u) return;
    i = ntext_count;
    if (i >= MACO_NES_TEXT_MAX) return;
    col = (uint8_t)((uint8_t)x >> 3); row = (uint8_t)((uint8_t)y >> 3);
    if (i < nshown_count) {
        s = &nshown[i];
        if (s->text == 0 && s->value == value && s->col == col &&
            s->row == row && s->is_int == 1) {
            ntext_count = (uint8_t)(i + 1);
            return;
        }
    }
    ntext_changed = 1;
    ntext_dirty_mask = (uint8_t)(ntext_dirty_mask | (uint8_t)(1u << i));
    t = &ntexts[i];
    t->text = 0; t->value = value; t->col = col; t->row = row;
    t->is_int = 1; t->len = 0;
    ntext_count = (uint8_t)(i + 1);
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif
#else
#ifdef __CC65__
#pragma static-locals(push, on)
#endif
static void queue_nes_text(const char *text, int16_t value, uint8_t is_int, int16_t x, int16_t y) {
    uint8_t col, row, i = ntext_count;
    NesText *t, *s;
    if ((uint16_t)x >= 256u || (uint16_t)y >= 240u || i >= MACO_NES_TEXT_MAX) return;
    col = (uint8_t)((uint8_t)x >> 3); row = (uint8_t)((uint8_t)y >> 3);
    t = &ntexts[i];
    t->text = text; t->value = value; t->col = col; t->row = row; t->is_int = is_int; t->len = 0;
    if (i >= nshown_count) {
        ntext_changed = 1;
    } else {
        s = &nshown[i];
        if (s->text != text || s->value != value || s->col != col || s->row != row || s->is_int != is_int)
            ntext_changed = 1;
    }
    ntext_count = (uint8_t)(i + 1);
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    if (text) queue_nes_text(text, 0, 0, x, y);
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    queue_nes_text(0, value, 1, x, y);
}
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "NESHELP_3")
#endif
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
void maco_fade(uint8_t in, uint16_t frames) {
    fade_target = in ? 4 : 0; if (in) fade_level = 0;
    fade_delay = (uint8_t)(frames > 1020 ? 255 : (frames + 3) / 4); fade_left = 1;
    if (!frames) fade_level = fade_target;
}
#if defined(MACO_NES_MMC3) && (!defined(MACO_NES_CODE_BANKING) || MACO_ENABLE_SAVE)
/* MMC3 battery-backed WRAM save slots at $6000 (readback-safe, 32 int16 vars).
 * Enables PRG-RAM via $A001 = $80 and disables via $A001 = $40 after write. */
#define NES_WRAM_CTRL (*(volatile uint8_t *)0xA001u)
#define NES_WRAM      ((volatile uint8_t *)0x6000u)
void maco_save_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    NES_WRAM_CTRL = 0x80u;
    if (NES_WRAM[0] != 'M' || NES_WRAM[1] != 'C' || NES_WRAM[2] != 0x65u || NES_WRAM[3] != 0xA5u) {
        uint8_t i;
        NES_WRAM[0] = 'M'; NES_WRAM[1] = 'C'; NES_WRAM[2] = 0x65u; NES_WRAM[3] = 0xA5u;
        if (NES_WRAM[0] != 'M' || NES_WRAM[3] != 0xA5u) { NES_WRAM_CTRL = 0x40u; return; }
        for (i = 0; i < 32u; i++) NES_WRAM[4u + (uint16_t)i * 3u + 2u] = 0;
    }
    off = 4u + (uint16_t)id * 3u;
    NES_WRAM[off] = (uint8_t)((uint16_t)*value & 0xFFu);
    NES_WRAM[off + 1u] = (uint8_t)((uint16_t)*value >> 8);
    NES_WRAM[off + 2u] = 0xA5u;
    NES_WRAM_CTRL = 0x40u;
}
void maco_restore_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    NES_WRAM_CTRL = 0x80u;
    if (NES_WRAM[0] == 'M' && NES_WRAM[1] == 'C' && NES_WRAM[2] == 0x65u && NES_WRAM[3] == 0xA5u) {
        off = 4u + (uint16_t)id * 3u;
        if (NES_WRAM[off + 2u] == 0xA5u)
            *value = (int16_t)((uint16_t)NES_WRAM[off] | ((uint16_t)NES_WRAM[off + 1u] << 8));
    }
    NES_WRAM_CTRL = 0x40u;
}
#elif !defined(MACO_NES_CODE_BANKING)
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma rodata-name(push, "GAMEDATA")
#endif
static const uint16_t nes_row_off[15] = {
    0, MACO_MAP_WIDTH, 2 * MACO_MAP_WIDTH, 3 * MACO_MAP_WIDTH,
    4 * MACO_MAP_WIDTH, 5 * MACO_MAP_WIDTH, 6 * MACO_MAP_WIDTH,
    7 * MACO_MAP_WIDTH, 8 * MACO_MAP_WIDTH, 9 * MACO_MAP_WIDTH,
    10 * MACO_MAP_WIDTH, 11 * MACO_MAP_WIDTH, 12 * MACO_MAP_WIDTH,
    13 * MACO_MAP_WIDTH, 14 * MACO_MAP_WIDTH
};
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma rodata-name(pop)
#endif

#ifdef __CC65__
#pragma static-locals(push, on)
#endif
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
#if defined(NES_FAST_PLAT) && defined(MACO_NES_SOLID_BITS)
    uint8_t tx, ty;
    const uint8_t *bits;
    if ((uint16_t)x >= (uint16_t)(MACO_MAP_WIDTH * 16) || y >= 240) return 1;
    if (y < 0) return 0;
    tx = (uint8_t)((uint16_t)x >> 4);
    ty = (uint8_t)((uint8_t)y >> 4);
#if MACO_MAP_COUNT > 1
    bits = level ? maco_solid_bits_1 : maco_solid_bits_0;
#else
    bits = maco_solid_bits_0;
#endif
    {
        static const uint8_t bit_mask[8] = {1, 2, 4, 8, 16, 32, 64, 128};
        uint8_t byte = bits[(uint8_t)((ty << 3) | (tx >> 3))];
        return (uint8_t)((byte & bit_mask[tx & 7u]) != 0);
    }
#elif defined(MACO_NES_LEVEL_TILESETS)
    uint8_t solid = 1;
    if (x < 0 || x >= MACO_MAP_WIDTH * 16 || y >= 240) return 1;
    if (y < 0) return 0;
    if (level >= maco_nes_level_count) level = 0;
    if (!maco_mmc3_data_enter(maco_nes_level_bank[level])) return 1;
    solid = maco_level_meta_solid[level][
        maco_level_cells[level][(uint16_t)(y / 16) * MACO_MAP_WIDTH + x / 16]];
    maco_mmc3_data_leave();
    return solid;
#else
#if MACO_MAP_COUNT > 1
    const uint8_t *cells = level ? maco_map_1 : maco_map_0;
#elif MACO_MAP_COUNT > 0
    const uint8_t *cells = maco_map_0;
#else
    (void)level;
    if (x < 0 || x >= MACO_MAP_WIDTH * 16 || y >= 240) return 1;
    if (y < 0) return 0;
    return 0;
#endif
#if MACO_MAP_COUNT > 0
    if ((uint16_t)x >= (uint16_t)(MACO_MAP_WIDTH * 16) || y >= 240) return 1;
    if (y < 0) return 0;
#ifdef MACO_NES_CODE_BANKING
    /* The caller may be an event running from an R7 bank.  Enter/leave restore
       the event bank after reading the map, so the rest of the event still
       executes from its own bank. */
    if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return 1;
    {
        uint8_t result = maco_meta_solid[cells[nes_row_off[(uint8_t)y >> 4] + (uint8_t)((uint16_t)x >> 4)]];
        maco_mmc3_data_leave();
        return result;
    }
#else
    MACO_NES_SELECT_MAP();
    return maco_meta_solid[cells[nes_row_off[(uint8_t)y >> 4] + (uint8_t)((uint16_t)x >> 4)]];
#endif
#endif
#endif
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif

static uint8_t palette_at(uint8_t tiled, int16_t wc, uint8_t row) {
    uint8_t meta;
    uint16_t quarter;
    if (!tiled || wc < 0 || wc >= NES_MAP_COLS || row >= 30) return MACO_FONT_PALETTE;
#ifdef MACO_NES_LEVEL_TILESETS
    {
        uint8_t level = maco_platform_level, palette;
        if (level >= maco_nes_level_count) level = 0;
        if (!maco_mmc3_data_enter(maco_nes_level_bank[level])) return MACO_FONT_PALETTE;
        meta = maco_level_cells[level][nes_row_off[row >> 1] + ((uint8_t)wc >> 1)];
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
        palette = (uint8_t)(maco_level_meta_pal[level][quarter] & 3);
        maco_mmc3_data_leave();
        return palette;
    }
#else
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        meta = (uint8_t)maco_map_get((uint8_t)wc >> 1, row >> 1);
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return MACO_FONT_PALETTE;
        {
            uint8_t p = (uint8_t)(maco_meta_pal[quarter] & 3);
            maco_mmc3_data_leave();
            return p;
        }
#else
        MACO_NES_SELECT_MAP();
        return (uint8_t)(maco_meta_pal[quarter] & 3);
#endif
    }
#endif
#if MACO_MAP_COUNT > 0
    {
        const uint8_t *cells =
#if MACO_MAP_COUNT > 1
            maco_platform_level ? maco_map_1 : maco_map_0;
#else
            maco_map_0;
#endif
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return MACO_FONT_PALETTE;
#else
        MACO_NES_SELECT_MAP();
#endif
        meta = cells[nes_row_off[row >> 1] + ((uint8_t)wc >> 1)];
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
        {
            uint8_t p = (uint8_t)(maco_meta_pal[quarter] & 3);
#ifdef MACO_NES_CODE_BANKING
            maco_mmc3_data_leave();
#endif
            return p;
        }
    }
#else
    return MACO_FONT_PALETTE;
#endif
#endif
}

static int16_t world_column(uint8_t physical, int16_t first_col) {
    return first_col + ((physical - ((uint8_t)first_col & 63)) & 63);
}

static uint8_t make_attribute(uint8_t tiled, int16_t first_col, uint8_t physical_col,
                              uint8_t attr_row, uint8_t hud) {
    uint8_t row = attr_row * 4;
    uint8_t p0 = palette_at(tiled, world_column(physical_col, first_col), row);
    uint8_t p1 = palette_at(tiled, world_column(physical_col + 2, first_col), row);
    uint8_t p2 = palette_at(tiled, world_column(physical_col, first_col), row + 2);
    uint8_t p3 = palette_at(tiled, world_column(physical_col + 2, first_col), row + 2);
    if (hud && attr_row == 0) {
        int16_t left = world_column(physical_col, first_col);
        int16_t right = world_column(physical_col + 2, first_col);
        if (left < first_col + 32 && left + 2 > first_col) p0 = MACO_FONT_PALETTE;
        if (right < first_col + 32 && right + 2 > first_col) p1 = MACO_FONT_PALETTE;
    }
    return (uint8_t)(p0 | (p1 << 2) | (p2 << 4) | (p3 << 6));
}

#if !defined(MACO_NES_LEVEL_TILESETS) && MACO_MAP_COUNT == 0
static void draw_attributes(uint8_t tiled, int16_t first_col) {
    uint8_t table, row, col;
    for (table = 0; table < 2; ++table) {
        for (row = 0; row < 8; ++row) {
            for (col = 0; col < 8; ++col) {
                ppu_vram_adr((uint16_t)(0x23c0 + ((uint16_t)table << 10) + (uint16_t)row * 8 + col));
                vram_put(make_attribute(tiled, first_col, (uint8_t)(table * 32 + col * 4), row, 0));
            }
        }
    }
}
#endif

static void draw_hud_attributes(int16_t camera_col, uint8_t hud_text_mask) {
    uint8_t col;
    ppu_vram_adr(0x23c0);
    for (col = 0; col < 8; ++col) {
        uint8_t p2 = palette_at(loaded_tiled, world_column((uint8_t)(col * 4), camera_col), 2);
        uint8_t p3 = palette_at(loaded_tiled, world_column((uint8_t)(col * 4 + 2), camera_col), 2);
        uint8_t p0 = (hud_text_mask & (1u << col)) ? MACO_FONT_PALETTE
                     : palette_at(loaded_tiled, (int16_t)(col * 4), 0);
        uint8_t p1 = (hud_text_mask & (1u << col)) ? MACO_FONT_PALETTE
                     : palette_at(loaded_tiled, (int16_t)(col * 4 + 2), 0);
        PPU_DATA = (uint8_t)(p0 | (p1 << 2) | (p2 << 4) | (p3 << 6));
    }
}

#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING) && !defined(MACO_NES_LEVEL_TILESETS)
#pragma code-name(push, "NESHELP_4")
#endif
static void write_palette(void) {
    uint8_t palette[16], i, k;
    uint16_t bg_base = (uint16_t)fade_level * MACO_BG_FADE_STRIDE;
    uint16_t spr_base = (uint16_t)fade_level * MACO_SPR_FADE_STRIDE;
#ifdef MACO_NES_LEVEL_TILESETS
    {
        uint8_t level = maco_platform_level, loaded = 0;
        if (level >= maco_nes_level_count) level = 0;
        loaded = maco_mmc3_data_enter(maco_nes_level_bank[level]);
        if (loaded) {
            for (i = 0; i < 16; ++i) palette[i] = maco_level_bg_fade[level][bg_base + i];
            maco_mmc3_data_leave();
        }
        if (!loaded)
            for (i = 0; i < 16; ++i) palette[i] = (uint8_t)maco_bg_fade[bg_base + i];
    }
#else
#ifdef MACO_NES_MMC3
    if (!NES_BANK_ENTER(MACO_GFX_BANK)) return;
#endif
    k = 0;
    for (i = 0; i < 16; ++i) {
        palette[i] = (uint8_t)maco_bg_fade[bg_base + k];
        if (++k >= MACO_BG_FADE_STRIDE) k = 0;
    }
#endif
    pal_bg(palette);
    k = 0;
    for (i = 0; i < 16; ++i) {
        if (i & 3) palette[i] = (uint8_t)maco_spr_fade[spr_base + k];
        if (++k >= MACO_SPR_FADE_STRIDE) k = 0;
    }
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_LEVEL_TILESETS)
    NES_BANK_LEAVE();
#endif
    pal_spr(palette);
    maco_nes_use_palette_lut();
}

#if defined(MACO_BG_TILES_COMPRESSED) || defined(MACO_SPRITE_TILES_COMPRESSED)
static void upload_lz_to_vram(const uint8_t *lz, const MacoRomChunk *chunks,
                              uint8_t count, uint16_t address) {
    uint8_t i;
    ppu_vram_adr(address);
    for (i = 0; i < count; ++i) {
        const MacoRomChunk *chunk = &chunks[i];
        maco_lz_decompress(lz + chunk->offset, chunk->packed, text_buffer, chunk->out);
        vram_write(text_buffer, chunk->out);
    }
}
#endif

#ifndef MACO_NES_LEVEL_TILESETS
static void upload_bg_tiles(void) {
#if defined(MACO_BG_TILES_COMPRESSED)
    upload_lz_to_vram(maco_bg_tiles_lz, maco_bg_tiles_chunks,
                      MACO_BG_TILES_CHUNKS, 0);
#else
    ppu_vram_adr(0);
    vram_write(maco_bg_tiles, MACO_BG_TILE_COUNT * 16);
#endif
#if MACO_BG_TILE_COUNT < 256
    write_sprite0_bg_tile();
#endif
}
#endif

static void upload_sprite_tiles(void) {
#if defined(MACO_SPRITE_TILES_COMPRESSED)
    upload_lz_to_vram(maco_sprite_tiles_lz, maco_sprite_tiles_chunks,
                      MACO_SPRITE_TILES_CHUNKS, 0x1000);
#else
    ppu_vram_adr(0x1000);
    vram_write(maco_sprite_tiles, MACO_SPRITE_TILE_COUNT * 16);
#endif
#if MACO_SPRITE_TILE_COUNT < 256
    write_sprite0_spr_tile();
#endif
}

#ifndef MACO_NES_LEVEL_TILESETS
static void upload_boot_map(uint8_t level) {
#if MACO_MAP_COUNT > 1
#if MACO_NES_BOOT_MAP_0_COMPRESSED
    if (!level) {
        upload_lz_to_vram(maco_nes_boot_map_0_lz, maco_nes_boot_map_0_chunks,
                          MACO_NES_BOOT_MAP_0_CHUNKS, 0x2000);
        return;
    }
#endif
#if MACO_NES_BOOT_MAP_1_COMPRESSED
    upload_lz_to_vram(maco_nes_boot_map_1_lz, maco_nes_boot_map_1_chunks,
                      MACO_NES_BOOT_MAP_1_CHUNKS, 0x2000);
#else
    {
        const uint8_t *map = level ? maco_nes_boot_map_1 : maco_nes_boot_map_0;
        ppu_vram_adr(0x2000);
        vram_write(map, 1024);
        ppu_vram_adr(0x2400);
        vram_write(map + 1024, 1024);
    }
#endif
#elif MACO_MAP_COUNT > 0
    (void)level;
#if MACO_NES_BOOT_MAP_0_COMPRESSED
    upload_lz_to_vram(maco_nes_boot_map_0_lz, maco_nes_boot_map_0_chunks,
                      MACO_NES_BOOT_MAP_0_CHUNKS, 0x2000);
#else
    {
        const uint8_t *map = maco_nes_boot_map_0;
        ppu_vram_adr(0x2000);
        vram_write(map, 1024);
        ppu_vram_adr(0x2400);
        vram_write(map + 1024, 1024);
    }
#endif
#else
    (void)level;
#endif
}
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING) && !defined(MACO_NES_LEVEL_TILESETS)
#pragma code-name(pop)
#endif

void plat_init(void) {
    uint8_t ppu_ctrl;
#ifdef MACO_NES_MMC3
    maco_nes_mmc3_init();
#endif
    set_vram_update(0); stream_update_queued = 0;
    ppu_off();
    ppu_ctrl = get_ppu_ctrl_var() & (uint8_t)~0x04;
    set_ppu_ctrl_var(ppu_ctrl); PPU_CTRL = ppu_ctrl;
#ifdef MACO_NES_LEVEL_TILESETS
    loaded_tileset = 255;
    maco_nes_load_level_tiles(maco_platform_level);
    if (maco_mmc3_data_enter(maco_nes_sprite_bank)) {
        upload_sprite_tiles();
        maco_mmc3_data_leave();
    }
#else
    MACO_NES_SELECT_GFX();
    upload_bg_tiles();
    upload_sprite_tiles();
#endif
    write_palette();
    bank_spr(1); bank_bg(0);
    ppu_vram_adr(0x2000); vram_fill(0, 1024); oam_clear(); scroll(0, 0);
    APU(0x4015) = 3; APU(0x4001) = 8; APU(0x4005) = 8;
    keys = previous = pressed = ntext_count = nshown_count = ntext_changed = ntext_dirty_mask = 0;
#ifdef MACO_DIRECT_KEYS
    maco_keys = maco_pressed = 0;
#endif
    oam = 4;
    prev_oam = 4;
#if MACO_MAP_OVERLAY
    overlay_dirty_count = overlay_dirty_full = 0;
#endif
    music_on = sfx_on = 0; loaded_level = 255; loaded_x = -1; loaded_tiled = 0;
    maco_split_next_active = 0; maco_frame_ready = 1;
    ppu_on_all();
}
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "NESHELP_5")
#endif
#ifdef __CC65__
#pragma static-locals(push, on)
#endif
void plat_begin_frame(void) {
    previous = keys; keys = pad_poll(0); pressed = keys & ~previous;
#ifdef MACO_DIRECT_KEYS
    if (keys == previous) {
        maco_pressed = 0;
    } else {
        uint8_t prev_m = maco_keys, m = 0, raw = keys;
        if (raw & PAD_LEFT) m |= 1;
        if (raw & PAD_RIGHT) m |= 2;
        if (raw & PAD_UP) m |= 4;
        if (raw & PAD_DOWN) m |= 8;
        if (raw & PAD_A) m |= 16;
        if (raw & PAD_B) m |= 32;
        if (raw & PAD_START) m |= 64;
        if (raw & PAD_SELECT) m |= 128;
        maco_keys = m;
        maco_pressed = (uint8_t)(m & ~prev_m);
    }
#endif
    ntext_count = 0; ntext_changed = 0; ntext_dirty_mask = 0; oam = 4;
}
#define OAM_BUF ((uint8_t *)0x0200)
/* Per-quadrant OAM attributes. In quadrant mode the table already carries the
   hardware H/V flips recorded by the asset packer; otherwise it is a palette
   index and a mirrored frame sets H flip on every quadrant. */
static uint8_t quadrant_attr(uint8_t index, uint8_t mirror) {
#ifdef MACO_SPRITE_QUADRANT_TILES
    uint8_t attr = maco_sprite_quadrant_pal[index];
    return mirror ? (uint8_t)(attr ^ OAM_FLIP_H) : attr;
#else
    uint8_t attr = (uint8_t)(maco_sprite_quadrant_pal[index] & 3);
    return mirror ? (uint8_t)(attr | OAM_FLIP_H) : attr;
#endif
}
#ifdef NES_FAST_PLAT
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, attr, q, tile, flip_bit, on_screen;
#ifndef MACO_SPRITE_QUADRANT_TILES
    uint8_t base_tile;
#endif
    int16_t x0, y0, px, py;
    uint8_t x8, y8;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255 || oam >= 252) return;
    x0 = x - 8; y0 = y - 9;
    flip_bit = flip & 1;
    x8 = (uint8_t)x0; y8 = (uint8_t)y0;
#ifdef MACO_SPRITE_QUADRANT_TILES
    /* Fully visible 16x16 sprites are by far the common case: emit the four
       OAM quads without the per-quadrant culling loop. */
    if ((uint16_t)x0 <= 240u && (uint16_t)y0 <= 223u && oam <= 236u) {
        uint8_t base = (uint8_t)(slot << 2);
        uint8_t i0, i1, i2, i3, o = oam;
        uint8_t y2 = (uint8_t)(y8 + 8), x2 = (uint8_t)(x8 + 8);
        if (flip_bit) {
            i0 = (uint8_t)(base + 2); i1 = (uint8_t)(base + 3);
            i2 = base; i3 = (uint8_t)(base + 1);
        } else {
            i0 = base; i1 = (uint8_t)(base + 1);
            i2 = (uint8_t)(base + 2); i3 = (uint8_t)(base + 3);
        }
        OAM_BUF[o] = y8;
        OAM_BUF[(uint8_t)(o + 1)] = maco_sprite_quadrant_tile[i0];
        OAM_BUF[(uint8_t)(o + 2)] = quadrant_attr(i0, flip_bit);
        OAM_BUF[(uint8_t)(o + 3)] = x8;
        OAM_BUF[(uint8_t)(o + 4)] = y2;
        OAM_BUF[(uint8_t)(o + 5)] = maco_sprite_quadrant_tile[i1];
        OAM_BUF[(uint8_t)(o + 6)] = quadrant_attr(i1, flip_bit);
        OAM_BUF[(uint8_t)(o + 7)] = x8;
        OAM_BUF[(uint8_t)(o + 8)] = y8;
        OAM_BUF[(uint8_t)(o + 9)] = maco_sprite_quadrant_tile[i2];
        OAM_BUF[(uint8_t)(o + 10)] = quadrant_attr(i2, flip_bit);
        OAM_BUF[(uint8_t)(o + 11)] = x2;
        OAM_BUF[(uint8_t)(o + 12)] = y2;
        OAM_BUF[(uint8_t)(o + 13)] = maco_sprite_quadrant_tile[i3];
        OAM_BUF[(uint8_t)(o + 14)] = quadrant_attr(i3, flip_bit);
        OAM_BUF[(uint8_t)(o + 15)] = x2;
        oam = (uint8_t)(o + 16);
        return;
    }
#endif
    on_screen = ((uint16_t)x0 <= 240u && (uint16_t)y0 <= 223u);
#ifndef MACO_SPRITE_QUADRANT_TILES
    base_tile = maco_sprite_base[slot];
#endif
    for (q = 0; q < 4; ++q) {
        uint8_t source_q = (uint8_t)(flip_bit ? (q ^ 2) : q);
        uint8_t idx = (uint8_t)(slot * 4 + source_q);
        uint8_t o;
        if (oam >= 252) return;
        if (on_screen) {
            px = (q & 2) ? (uint8_t)(x8 + 8) : x8;
            py = (q & 1) ? (uint8_t)(y8 + 8) : y8;
        } else {
            px = (q & 2) ? (x0 + 8) : x0;
            py = (q & 1) ? (y0 + 8) : y0;
            if ((uint16_t)px > 248u || (uint16_t)py > 231u) continue;
        }
#ifdef MACO_SPRITE_QUADRANT_TILES
        tile = maco_sprite_quadrant_tile[idx];
#else
        tile = (uint8_t)(base_tile + source_q);
#endif
        attr = quadrant_attr(idx, flip_bit);
        o = oam;
        OAM_BUF[o] = (uint8_t)py;
        OAM_BUF[(uint8_t)(o + 1)] = tile;
        OAM_BUF[(uint8_t)(o + 2)] = attr;
        OAM_BUF[(uint8_t)(o + 3)] = (uint8_t)px;
        oam = (uint8_t)(o + 4);
    }
}
#else
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot, attr, q, tile, flip_bit, on_screen;
#ifndef MACO_SPRITE_QUADRANT_TILES
    uint8_t base_tile;
#endif
    int16_t x0, y0, px, py;
    uint8_t x8, y8;
    if (graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255 || oam >= 252) return;
    x0 = x - 8; y0 = y - 9;
    flip_bit = flip & 1;
    on_screen = ((uint16_t)x0 <= 240u && (uint16_t)y0 <= 223u);
    x8 = (uint8_t)x0; y8 = (uint8_t)y0;
#ifndef MACO_SPRITE_QUADRANT_TILES
    base_tile = maco_sprite_base[slot];
#endif
    for (q = 0; q < 4; ++q) {
        uint8_t source_q = (uint8_t)(flip_bit ? (q ^ 2) : q);
        uint8_t idx = (uint8_t)(slot * 4 + source_q);
        uint8_t *op;
        if (oam >= 252) return;
        if (on_screen) {
            px = (q & 2) ? (uint8_t)(x8 + 8) : x8;
            py = (q & 1) ? (uint8_t)(y8 + 8) : y8;
        } else {
            px = (q & 2) ? (x0 + 8) : x0;
            py = (q & 1) ? (y0 + 8) : y0;
            if ((uint16_t)px > 248u || (uint16_t)py > 231u) continue;
        }
#ifdef MACO_SPRITE_QUADRANT_TILES
        tile = maco_sprite_quadrant_tile[idx];
#else
        tile = (uint8_t)(base_tile + source_q);
#endif
        attr = quadrant_attr(idx, flip_bit);
        op = OAM_BUF + oam;
        op[0] = (uint8_t)py;
        op[1] = tile;
        op[2] = attr;
        op[3] = (uint8_t)px;
        oam = (uint8_t)(oam + 4);
    }
}
#endif
void plat_clear_scene(void) { loaded_x = -1; nshown_count = 0; }
#ifdef __CC65__
#pragma static-locals(pop)
#endif
static uint8_t tile_at(uint8_t tiled, int16_t wc, uint8_t row) {
    uint8_t meta;
    uint16_t quarter;
    if (!tiled || wc < 0 || wc >= NES_MAP_COLS) return 0;
#ifdef MACO_NES_LEVEL_TILESETS
    {
        uint8_t level = maco_platform_level, tile;
        if (level >= maco_nes_level_count) level = 0;
        if (!maco_mmc3_data_enter(maco_nes_level_bank[level])) return 0;
        meta = maco_level_cells[level][nes_row_off[row >> 1] + ((uint8_t)wc >> 1)];
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
        tile = maco_level_meta_tile[level][quarter];
        maco_mmc3_data_leave();
        return tile;
    }
#else
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        meta = (uint8_t)maco_map_get((uint8_t)wc >> 1, row >> 1);
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return 0;
        {
            uint8_t tile = maco_meta_tile[quarter];
            maco_mmc3_data_leave();
            return tile;
        }
#else
        MACO_NES_SELECT_MAP();
        return maco_meta_tile[quarter];
#endif
    }
#endif
#if MACO_MAP_COUNT > 0
    {
        const uint8_t *cells =
#if MACO_MAP_COUNT > 1
            maco_platform_level ? maco_map_1 : maco_map_0;
#else
            maco_map_0;
#endif
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return 0;
#else
        MACO_NES_SELECT_MAP();
#endif
        meta = cells[nes_row_off[row >> 1] + ((uint8_t)wc >> 1)];
        quarter = (uint16_t)(meta * 4 + (row & 1) * 2 + (wc & 1));
        {
            uint8_t tile = maco_meta_tile[quarter];
#ifdef MACO_NES_CODE_BANKING
            maco_mmc3_data_leave();
#endif
            return tile;
        }
    }
#else
    return 0;
#endif
#endif
}

#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    if (tx >= MACO_MAP_WIDTH || ty >= 15) return 0;
#ifdef MACO_NES_LEVEL_TILESETS
    if (maco_platform_level >= MACO_NES_LEVEL_COUNT) return 0;
    if (!maco_mmc3_data_enter(maco_nes_level_bank[maco_platform_level])) return 0;
    {
        uint8_t val = maco_level_cells[maco_platform_level][nes_row_off[ty] + tx];
        maco_mmc3_data_leave();
        return val;
    }
#elif MACO_MAP_COUNT > 1
    {
        const uint8_t *cells = maco_platform_level ? maco_map_1 : maco_map_0;
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return 0;
        {
            uint8_t val = cells[nes_row_off[ty] + tx];
            maco_mmc3_data_leave();
            return val;
        }
#else
        MACO_NES_SELECT_MAP();
        return cells[nes_row_off[ty] + tx];
#endif
    }
#elif MACO_MAP_COUNT > 0
    {
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) return 0;
        {
            uint8_t val = maco_map_0[nes_row_off[ty] + tx];
            maco_mmc3_data_leave();
            return val;
        }
#else
        MACO_NES_SELECT_MAP();
        return maco_map_0[nes_row_off[ty] + tx];
#endif
    }
#else
    return 0;
#endif
}

void plat_map_dirty(uint8_t tx, uint8_t ty) {
    uint8_t i;
    if (tx >= MACO_MAP_WIDTH || ty >= 15) return;
    if (overlay_direct_vram) {
        int16_t camera_col = loaded_x >= 0 ? (loaded_x >> 3) : 0;
        uint8_t wc2 = (uint8_t)(tx * 2), r0 = (uint8_t)(ty * 2);
        uint8_t pcol = (uint8_t)(wc2 & 63), tbl = (uint8_t)(pcol >> 5);
        uint8_t arow = (uint8_t)(r0 >> 2), acol = (uint8_t)((pcol & 31) >> 2);
        uint16_t address = (uint16_t)(0x2000 + ((uint16_t)tbl << 10) + (uint16_t)r0 * 32 + (pcol & 31));
        uint8_t t0, t1, t2, t3, attr;
        if ((int16_t)wc2 < camera_col || (int16_t)wc2 + 1 >= camera_col + 64) return;
        t0 = tile_at(1, wc2, r0); t1 = tile_at(1, wc2 + 1, r0);
        t2 = tile_at(1, wc2, r0 + 1); t3 = tile_at(1, wc2 + 1, r0 + 1);
        attr = make_attribute(1, camera_col & ~1, (uint8_t)(pcol & ~3), arow, arow == 0 && tbl == 0);
        ppu_vram_adr(address); vram_put(t0); vram_put(t1);
        ppu_vram_adr((uint16_t)(address + 32)); vram_put(t2); vram_put(t3);
        ppu_vram_adr((uint16_t)(0x23c0 + ((uint16_t)tbl << 10) + (uint16_t)arow * 8 + acol));
        vram_put(attr);
        return;
    }
    if (overlay_dirty_full) return;
    if (overlay_dirty_count >= NES_OVERLAY_DIRTY_MAX) {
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
#endif
/* Fill one exposed ring column (and its attribute block) directly into
   text_buffer while the level bank stays open. Running this from fixed PRG
   keeps the scroll path cheap: the per-tile helper would cost several frames
   per column on a 1.79 MHz CPU. */
#ifdef __CC65__
#pragma static-locals(push, on)
#endif
static uint8_t prepare_stream_column(uint8_t tiled, int16_t wc, int16_t camera_col, uint8_t update_attrs) {
    uint8_t row, out, col = (uint8_t)wc & 63;
    uint8_t table = col >> 5;
    uint8_t attr_col = col & (uint8_t)~3;
    uint8_t ahi = (uint8_t)(0x23 + (table << 2));
    uint8_t alo = (uint8_t)(0xc0 + ((col & 31) >> 2));
    uint16_t address = (uint16_t)(0x2040 + ((uint16_t)table << 10) + (col & 31));
    (void)camera_col;
    text_buffer[0] = (uint8_t)((address >> 8) | NT_UPD_VERT);
    text_buffer[1] = (uint8_t)address;
    text_buffer[2] = 28;
    out = 3;
#ifdef MACO_NES_LEVEL_TILESETS
    {
        uint8_t level = maco_platform_level, half, wc8 = (uint8_t)wc;
        const uint8_t *cells, *meta_tile, *meta_pal, *crow;
        (void)tiled;
        if (level >= maco_nes_level_count) level = 0;
        if (!maco_mmc3_data_enter(maco_nes_level_bank[level])) {
            for (row = 2; row < 30; ++row) text_buffer[out++] = 0;
            if (update_attrs) {
                for (row = 0; row < 8; ++row) {
                    text_buffer[out++] = ahi;
                    text_buffer[out++] = alo;
                    text_buffer[out++] = 0;
                    alo += 8;
                }
            }
            return out;
        }
        cells = maco_level_cells[level];
        meta_tile = maco_level_meta_tile[level];
        meta_pal = maco_level_meta_pal[level];
        for (row = 2; row < 30; ++row) {
            uint8_t tile = 0;
            if (wc8 < NES_MAP_COLS) {
                crow = cells + (uint16_t)(row >> 1) * MACO_MAP_WIDTH;
                half = (uint8_t)((row & 1) << 1);
                tile = meta_tile[(uint16_t)(crow[wc8 >> 1] * 4 + half + (wc8 & 1))];
            }
            text_buffer[out++] = tile;
        }
        if (update_attrs) {
            uint8_t first = (uint8_t)(wc8 & ~3);
            for (row = 0; row < 8; ++row) {
                const uint8_t *c0 = cells + (uint16_t)(row * 2) * MACO_MAP_WIDTH;
                uint8_t k, byte = 0;
                for (k = 0; k < 4; ++k) {
                    uint8_t pcol = (uint8_t)(attr_col + (k & 1) * 2);
                    uint8_t w = (uint8_t)(first + (uint8_t)((pcol - (first & 63)) & 63));
                    uint8_t p;
                    if (row == 0 && col < 32 && k < 2) {
                        p = MACO_FONT_PALETTE;
                    } else if (w < NES_MAP_COLS) {
                        const uint8_t *cr = c0 + ((k >> 1) ? MACO_MAP_WIDTH : 0);
                        p = (uint8_t)(meta_pal[(uint16_t)(cr[w >> 1] * 4 + (w & 1))] & 3);
                    } else p = MACO_FONT_PALETTE;
                    byte = (uint8_t)(byte | (p << (k * 2)));
                }
                text_buffer[out++] = ahi;
                text_buffer[out++] = alo;
                text_buffer[out++] = byte;
                alo += 8;
            }
        }
        maco_mmc3_data_leave();
    }
#else
#if MACO_MAP_COUNT > 0
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        for (row = 2; row < 30; ++row) text_buffer[out++] = tile_at(tiled, wc, row);
        if (update_attrs) {
            int16_t attr_base = wc & ~3;
            for (row = 0; row < 8; ++row) {
                uint8_t attr = make_attribute(tiled, attr_base, attr_col, row, 0);
                if (row == 0 && col < 32)
                    attr = (uint8_t)((attr & 0xf0) | (MACO_FONT_PALETTE * 5));
                text_buffer[out++] = ahi;
                text_buffer[out++] = alo;
                text_buffer[out++] = attr;
                alo += 8;
            }
        }
        return out;
    }
#endif
    {
        const uint8_t *cells =
#if MACO_MAP_COUNT > 1
            maco_platform_level ? maco_map_1 : maco_map_0;
#else
            maco_map_0;
#endif
#ifdef MACO_NES_CODE_BANKING
        if (!maco_mmc3_data_enter(MACO_MAP_BANK)) {
            for (row = 2; row < 30; ++row) text_buffer[out++] = 0;
            if (update_attrs) {
                for (row = 0; row < 8; ++row) {
                    text_buffer[out++] = ahi;
                    text_buffer[out++] = alo;
                    text_buffer[out++] = 0;
                    alo += 8;
                }
            }
            return out;
        }
#else
        MACO_NES_SELECT_MAP();
#endif
        if (!tiled || wc < 0 || wc >= NES_MAP_COLS) {
            memset(text_buffer + out, 0, 28);
            out = 31;
        } else {
            maco_stream_cells = cells + MACO_MAP_WIDTH + ((uint8_t)wc >> 1);
            maco_stream_meta = maco_meta_tile;
            maco_stream_out = text_buffer + out;
            maco_stream_qx = (uint8_t)wc & 1;
            maco_nes_stream_tiles();
            out = 31;
        }
        if (update_attrs) {
            int16_t first = wc & ~3;
            int16_t w0 = world_column(attr_col, first);
            int16_t w2 = world_column(attr_col + 2, first);
            uint8_t ok0 = tiled && w0 >= 0 && w0 < NES_MAP_COLS;
            uint8_t ok2 = tiled && w2 >= 0 && w2 < NES_MAP_COLS;
            uint8_t q0 = (uint8_t)w0 & 1;
            uint8_t q2 = (uint8_t)w2 & 1;
            uint8_t c0 = (uint8_t)w0 >> 1;
            uint8_t c2 = (uint8_t)w2 >> 1;
            if (ok0 && ok2) {
                maco_stream_cells = cells + c0;
                maco_stream_r2 = cells + c2;
                maco_stream_meta = maco_meta_pal;
                maco_stream_out = text_buffer + out;
                maco_stream_qx = q0;
                maco_stream_q2 = q2;
                maco_stream_ahi = ahi;
                maco_stream_alo = alo;
                maco_stream_hud = (uint8_t)(MACO_FONT_PALETTE | (col < 32 ? 0 : 0x80));
                maco_nes_stream_attrs();
                out = (uint8_t)(out + 24);
            } else if (!ok0 && !ok2) {
                uint8_t fill = (uint8_t)(MACO_FONT_PALETTE * 0x55);
                for (row = 0; row < 8; ++row) {
                    text_buffer[out++] = ahi;
                    text_buffer[out++] = alo;
                    text_buffer[out++] = fill;
                    alo += 8;
                }
            } else {
                uint8_t c0_40 = (uint8_t)(c0 + MACO_MAP_WIDTH);
                uint8_t c2_40 = (uint8_t)(c2 + MACO_MAP_WIDTH);
                const uint8_t *rptr = cells;
                for (row = 0; row < 8; ++row) {
                    uint8_t p0, p1, p2, p3;
                    if (row == 0 && col < 32) {
                        p0 = p1 = MACO_FONT_PALETTE;
                    } else {
#if defined(MACO_META_COUNT) && MACO_META_COUNT <= 64
                        p0 = ok0 ? (uint8_t)(maco_meta_pal[(uint8_t)((rptr[c0] << 2) | q0)] & 3) : MACO_FONT_PALETTE;
                        p1 = ok2 ? (uint8_t)(maco_meta_pal[(uint8_t)((rptr[c2] << 2) | q2)] & 3) : MACO_FONT_PALETTE;
#else
                        p0 = ok0 ? (uint8_t)(maco_meta_pal[(uint16_t)rptr[c0] * 4 + q0] & 3) : MACO_FONT_PALETTE;
                        p1 = ok2 ? (uint8_t)(maco_meta_pal[(uint16_t)rptr[c2] * 4 + q2] & 3) : MACO_FONT_PALETTE;
#endif
                    }
                    if (row == 7) {
                        p2 = p3 = MACO_FONT_PALETTE;
                    } else {
#if defined(MACO_META_COUNT) && MACO_META_COUNT <= 64
                        p2 = ok0 ? (uint8_t)(maco_meta_pal[(uint8_t)((rptr[c0_40] << 2) | q0)] & 3) : MACO_FONT_PALETTE;
                        p3 = ok2 ? (uint8_t)(maco_meta_pal[(uint8_t)((rptr[c2_40] << 2) | q2)] & 3) : MACO_FONT_PALETTE;
#else
                        p2 = ok0 ? (uint8_t)(maco_meta_pal[(uint16_t)rptr[c0_40] * 4 + q0] & 3) : MACO_FONT_PALETTE;
                        p3 = ok2 ? (uint8_t)(maco_meta_pal[(uint16_t)rptr[c2_40] * 4 + q2] & 3) : MACO_FONT_PALETTE;
#endif
                    }
                    rptr += MACO_MAP_WIDTH * 2;
                    text_buffer[out++] = ahi;
                    text_buffer[out++] = alo;
                    text_buffer[out++] = (uint8_t)((((((p3 << 2) | p2) << 2) | p1) << 2) | p0);
                    alo += 8;
                }
            }
        }
#ifdef MACO_NES_CODE_BANKING
        maco_mmc3_data_leave();
#endif
    }
#else
    (void)wc; (void)camera_col;
    for (row = 2; row < 30; ++row) text_buffer[out++] = 0;
    if (update_attrs) {
        for (row = 0; row < 8; ++row) {
            text_buffer[out++] = ahi;
            text_buffer[out++] = alo;
            text_buffer[out++] = (uint8_t)(MACO_FONT_PALETTE * 0x55);
            alo += 8;
        }
    }
#endif
#endif
    return out;
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif

static uint16_t world_cell_addr(int16_t wc, uint8_t row) {
    uint8_t col = (uint8_t)wc & 63;
    uint8_t hi = (uint8_t)(0x20 + ((col >> 3) & 4) + (row >> 3));
    uint8_t lo = (uint8_t)((row << 5) | (col & 31));
    return ((uint16_t)hi << 8) | lo;
}

/* The two NROM nametables form a 512-pixel horizontal ring. */
#ifdef MACO_NES_LEVEL_TILESETS
/* Full-screen rebuild with the level bank open: each metatile cell is read
   once per four tiles instead of routing every tile through tile_at(). The
   row expansion itself lives in nes_level_row.s; this path brings a level
   swap below half a second instead of several seconds.
   Resident in fixed PRG: R6 bank 0 has no room for the extra loops. */
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
static uint8_t draw_level_banked(int16_t first_col) {
    uint8_t level = maco_platform_level, row, col, table, half;
    uint8_t attr_base = (uint8_t)(first_col & ~1);
    uint8_t phase_col = attr_base & 63;
    const uint8_t *cells, *meta_tile, *meta_pal, *crow;
    if (level >= maco_nes_level_count) level = 0;
    if (!maco_mmc3_data_enter(maco_nes_level_bank[level])) return 0;
    cells = maco_level_cells[level];
    meta_tile = maco_level_meta_tile[level];
    meta_pal = maco_level_meta_pal[level];
    for (row = 0; row < 30; ++row) {
        /* 8-bit indexing keeps each metatile lookup to a few instructions. */
        crow = cells + (uint16_t)(row >> 1) * MACO_MAP_WIDTH;
        half = (uint8_t)((row & 1) << 1);
        for (table = 0; table < 2; ++table) {
            ppu_vram_adr((uint16_t)(0x2000 + ((uint16_t)table << 10) + (uint16_t)row * 32));
            maco_row_cells = crow;
            maco_row_meta = meta_tile;
            maco_row_first = (uint8_t)first_col;
            maco_row_half = half;
            maco_row_phys = (uint8_t)(table << 5);
            maco_nes_expand_row();
        }
    }
    for (table = 0; table < 2; ++table) {
        for (row = 0; row < 8; ++row) {
            const uint8_t *c0 = cells + (uint16_t)(row * 2) * MACO_MAP_WIDTH;
            const uint8_t *c1 = c0 + MACO_MAP_WIDTH;
            ppu_vram_adr((uint16_t)(0x23c0 + ((uint16_t)table << 10) + (uint16_t)row * 8));
            for (col = 0; col < 8; ++col) {
                uint8_t phys = (uint8_t)((table << 5) + col * 4);
                uint8_t wc = (uint8_t)(attr_base +
                                       (uint8_t)((phys - phase_col) & 63));
                uint8_t byte;
                if (wc < NES_MAP_COLS) {
                    uint8_t lo = (uint8_t)(wc >> 1), q = (uint8_t)(wc & 1);
                    uint8_t p0 = (uint8_t)(meta_pal[(uint16_t)c0[lo] * 4 + q] & 3);
                    uint8_t p2 = (uint8_t)(meta_pal[(uint16_t)c1[lo] * 4 + q] & 3);
                    uint8_t p1 = MACO_FONT_PALETTE, p3 = MACO_FONT_PALETTE;
                    if (wc < 78) {
                        p1 = (uint8_t)(meta_pal[(uint16_t)c0[lo + 1] * 4 + q] & 3);
                        p3 = (uint8_t)(meta_pal[(uint16_t)c1[lo + 1] * 4 + q] & 3);
                    }
                    byte = (uint8_t)(p0 | (p1 << 2) | (p2 << 4) | (p3 << 6));
                } else {
                    byte = (uint8_t)(MACO_FONT_PALETTE | (MACO_FONT_PALETTE << 2) |
                                     (MACO_FONT_PALETTE << 4) | (MACO_FONT_PALETTE << 6));
                }
                PPU_DATA = byte;
            }
        }
    }
    maco_mmc3_data_leave();
    return 1;
}
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#endif

#if !defined(NES_FAST_PLAT) && defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
#if !defined(MACO_NES_LEVEL_TILESETS) && MACO_MAP_COUNT > 0
static uint8_t raw_pal(const uint8_t *crow, uint8_t wc) {
    if (!crow || wc >= NES_MAP_COLS) return MACO_FONT_PALETTE;
    return (uint8_t)(maco_meta_pal[(uint16_t)crow[wc >> 1] * 4 + (wc & 1)] & 3);
}
#endif

static void draw_level(uint8_t tiled, int16_t first_col) {
    if (!tiled) {
        ppu_vram_adr(0x2000); vram_fill(0, 2048);
        return;
    }
#ifdef MACO_NES_LEVEL_TILESETS
    if (!draw_level_banked(first_col)) { ppu_vram_adr(0x2000); vram_fill(0, 2048); }
#elif MACO_MAP_COUNT > 0
    if (first_col == 0) {
#ifdef MACO_NES_CODE_BANKING
        if (maco_mmc3_data_enter(MACO_MAP_BANK)) {
            upload_boot_map(maco_platform_level);
            maco_mmc3_data_leave();
        }
#else
        MACO_NES_SELECT_MAP();
        upload_boot_map(maco_platform_level);
#endif
    } else {
        uint8_t row, col, table, fcol = (uint8_t)first_col;
        const uint8_t *cells =
#if MACO_MAP_COUNT > 1
            maco_platform_level ? maco_map_1 : maco_map_0;
#else
            maco_map_0;
#endif
#ifdef MACO_NES_CODE_BANKING
        if (maco_mmc3_data_enter(MACO_MAP_BANK)) {
#else
        MACO_NES_SELECT_MAP();
        {
#endif
            for (row = 0; row < 30; ++row) {
                const uint8_t *crow = cells + nes_row_off[row >> 1];
                uint8_t half = (uint8_t)((row & 1) << 1);
                for (table = 0; table < 2; ++table) {
                    uint8_t pbase = (uint8_t)(table << 5);
                    ppu_vram_adr((uint16_t)(0x2000 + ((uint16_t)table << 10) + (uint16_t)row * 32));
                    for (col = 0; col < 32; ++col) {
                        uint8_t wc = (uint8_t)(fcol + (uint8_t)((pbase + col - fcol) & 63));
                        PPU_DATA = (wc < NES_MAP_COLS) ? (uint8_t)maco_meta_tile[(uint16_t)crow[wc >> 1] * 4 + half + (wc & 1)] : 0;
                    }
                }
            }
            {
                uint8_t attr_base = (uint8_t)(fcol & ~1);
                for (table = 0; table < 2; ++table) {
                    for (row = 0; row < 8; ++row) {
                        const uint8_t *c0 = cells + nes_row_off[row * 2];
                        const uint8_t *c1 = row < 7 ? (c0 + MACO_MAP_WIDTH) : 0;
                        uint8_t pbase = (uint8_t)(table << 5);
                        ppu_vram_adr((uint16_t)(0x23c0 + ((uint16_t)table << 10) + (uint16_t)row * 8));
                        for (col = 0; col < 8; ++col) {
                            uint8_t phys = (uint8_t)(pbase + (col << 2));
                            uint8_t wc0 = (uint8_t)(attr_base + (uint8_t)((phys - attr_base) & 63));
                            uint8_t wc2 = (uint8_t)(attr_base + (uint8_t)((phys + 2 - attr_base) & 63));
                            PPU_DATA = (uint8_t)(raw_pal(c0, wc0) | (raw_pal(c0, wc2) << 2) |
                                                 (raw_pal(c1, wc0) << 4) | (raw_pal(c1, wc2) << 6));
                        }
                    }
                }
            }
#ifdef MACO_NES_CODE_BANKING
            maco_mmc3_data_leave();
#endif
        }
    }
#if MACO_MAP_OVERLAY
    if (maco_overlay_active) {
        overlay_direct_vram = 1;
        maco_overlay_apply_all();
        overlay_direct_vram = 0;
    }
#endif
#else
    {
        uint8_t row, col, table;
        uint8_t *tiles = text_buffer;
        for (row = 0; row < 30; ++row) {
            for (table = 0; table < 2; ++table) {
                for (col = 0; col < 32; ++col) {
                    uint8_t physical = (uint8_t)(table * 32 + col);
                    uint8_t offset = (uint8_t)(physical - ((uint8_t)first_col & 63));
                    int16_t wc = first_col + (offset & 63);
                    tiles[col] = tile_at(tiled, wc, row);
                }
                ppu_vram_adr((uint16_t)(0x2000 + ((uint16_t)table << 10) + (uint16_t)row * 32));
                vram_write(tiles, 32);
            }
        }
        draw_attributes(tiled, first_col);
    }
#endif
}
#if !defined(NES_FAST_PLAT) && defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif

#ifdef NES_FAST_PLAT
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
#ifdef __CC65__
#pragma static-locals(push, on)
#endif
static const char *format_nes_text(const NesText *t, char buf[7]) {
    int16_t v = t->value;
    uint16_t mag;
    uint8_t n = 0, d, started = 0;
    if (!t->is_int) return t->text;
    if (v >= 0 && v < 10) {
        buf[0] = (char)('0' + (uint8_t)v);
        buf[1] = 0;
        return buf;
    }
    if (v >= 10 && v < 100) {
        mag = (uint16_t)v;
        d = 0;
        if (mag >= 80) { mag -= 80; d = (uint8_t)(d + 8); }
        if (mag >= 40) { mag -= 40; d = (uint8_t)(d + 4); }
        if (mag >= 20) { mag -= 20; d = (uint8_t)(d + 2); }
        if (mag >= 10) { mag -= 10; d = (uint8_t)(d + 1); }
        buf[0] = (char)('0' + d);
        buf[1] = (char)('0' + (uint8_t)mag);
        buf[2] = 0;
        return buf;
    }
    if (v < 0) {
        buf[n++] = '-';
        mag = (uint16_t)(-(v + 1)) + 1u;
    } else {
        mag = (uint16_t)v;
    }
    if (mag >= 10000) {
        d = 0;
        do { mag -= 10000; ++d; } while (mag >= 10000);
        buf[n++] = (char)('0' + d);
        started = 1;
    }
    if (started || mag >= 1000) {
        d = 0;
        if (mag >= 8000) { mag -= 8000; d = (uint8_t)(d + 8); }
        if (mag >= 4000) { mag -= 4000; d = (uint8_t)(d + 4); }
        if (mag >= 2000) { mag -= 2000; d = (uint8_t)(d + 2); }
        if (mag >= 1000) { mag -= 1000; d = (uint8_t)(d + 1); }
        buf[n++] = (char)('0' + d);
        started = 1;
    }
    if (started || mag >= 100) {
        d = 0;
        if (mag >= 800) { mag -= 800; d = (uint8_t)(d + 8); }
        if (mag >= 400) { mag -= 400; d = (uint8_t)(d + 4); }
        if (mag >= 200) { mag -= 200; d = (uint8_t)(d + 2); }
        if (mag >= 100) { mag -= 100; d = (uint8_t)(d + 1); }
        buf[n++] = (char)('0' + d);
        started = 1;
    }
    if (mag >= 10) {
        d = 0;
        if (mag >= 80) { mag -= 80; d = (uint8_t)(d + 8); }
        if (mag >= 40) { mag -= 40; d = (uint8_t)(d + 4); }
        if (mag >= 20) { mag -= 20; d = (uint8_t)(d + 2); }
        if (mag >= 10) { mag -= 10; d = (uint8_t)(d + 1); }
        buf[n++] = (char)('0' + d);
        buf[n++] = (char)('0' + (uint8_t)mag);
    } else {
        if (started) buf[n++] = '0';
        buf[n++] = (char)('0' + (uint8_t)mag);
    }
    buf[n] = 0;
    return buf;
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#else
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
static const char *format_nes_text(const NesText *t, char buf[7]) {
    if (!t->is_int) return t->text;
    if (t->value >= 0 && t->value < 10) {
        buf[0] = (char)('0' + (uint8_t)t->value);
        buf[1] = 0;
        return buf;
    }
    {
        static const uint16_t p10[4] = {10000, 1000, 100, 10};
        uint16_t mag;
        uint8_t n = 0, d, k, started = 0;
        if (t->value < 0) {
            buf[n++] = '-';
            mag = (uint16_t)(-(t->value + 1)) + 1u;
        } else {
            mag = (uint16_t)t->value;
        }
        for (k = 0; k < 4; ++k) {
            uint16_t p = p10[k];
            d = 0;
            while (mag >= p) { mag -= p; ++d; }
            if (d || started) { buf[n++] = (char)('0' + d); started = 1; }
        }
        buf[n++] = (char)('0' + (uint8_t)mag);
        buf[n] = 0;
        return buf;
    }
}
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#endif

static char fmt_buf[7];

#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "CODE")
#endif
/* HUD rows live in nametable 0 ($2000, rows 0..1) at scroll 0 and stay fixed
   while the level below scanline 15 scrolls via Sprite 0 split. */
static void draw_hud(void) {
    uint8_t row, i, hud_mask = 0;
    uint8_t *cells = text_buffer + 96;
    int16_t camera_col = loaded_x >= 0 ? (loaded_x >> 3) : 0;
    for (i = 0; i < ntext_count; ++i) {
        if (ntexts[i].row < 2) hud_mask = 0xFF;
    }
    for (row = 0; row < 2; ++row) {
#if !defined(MACO_NES_LEVEL_TILESETS) && MACO_MAP_COUNT > 0 && !MACO_MAP_OVERLAY
        if (loaded_tiled) {
            const uint8_t *row_cells =
#if MACO_MAP_COUNT > 1
                maco_platform_level ? maco_map_1 : maco_map_0;
#else
                maco_map_0;
#endif
            uint8_t half = (uint8_t)(row << 1);
#ifdef MACO_NES_CODE_BANKING
            if (maco_mmc3_data_enter(MACO_MAP_BANK)) {
                for (i = 0; i < 16; ++i) {
                    uint16_t base = (uint16_t)row_cells[i] * 4 + half;
                    cells[i * 2] = (uint8_t)maco_meta_tile[base];
                    cells[i * 2 + 1] = (uint8_t)maco_meta_tile[base + 1];
                }
                maco_mmc3_data_leave();
            } else {
                for (i = 0; i < 32; ++i) cells[i] = 0;
            }
#else
            MACO_NES_SELECT_MAP();
            for (i = 0; i < 16; ++i) {
                uint16_t base = (uint16_t)row_cells[i] * 4 + half;
                cells[i * 2] = (uint8_t)maco_meta_tile[base];
                cells[i * 2 + 1] = (uint8_t)maco_meta_tile[base + 1];
            }
#endif
        } else {
            for (i = 0; i < 32; ++i) cells[i] = 0;
        }
#else
        for (i = 0; i < 32; ++i) cells[i] = loaded_tiled ? tile_at(loaded_tiled, i, row) : 0;
#endif
        for (i = 0; i < ntext_count; ++i) {
            if (ntexts[i].row == row) {
                const char *s = format_nes_text(&ntexts[i], fmt_buf);
                uint8_t c = ntexts[i].col;
                uint8_t limit = (row == 1) ? 31 : 32;
                while (s && *s && c < limit) cells[c++] = glyph_tile((uint8_t)*s++);
            }
        }
        /* Column 31 of row 1 always holds the opaque pixel used by the
           Sprite-0 hit that starts the playfield scroll split, so left-edge
           HUD labels (e.g. "S" / "SCORE" at x=0..7) never clobber it. */
        if (row == 1) cells[31] = 255;
        ppu_vram_adr((uint16_t)(0x2000 + (uint16_t)row * 32));
        for (i = 0; i < 32; ++i) PPU_DATA = cells[i];
    }
    draw_hud_attributes(camera_col, hud_mask);
}
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#pragma code-name(push, "GAMECODE")
#endif

/* The text buffer is reused only after the current text has been snapshotted. */
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_CODE_BANKING)
#pragma code-name(push, "GAMECODE")
#endif
#if MACO_MAP_OVERLAY
static void queue_frame_update(uint8_t tiled, uint8_t stream, int16_t wc, int16_t camera_col,
                               uint8_t changed, uint8_t update_attrs, const uint8_t *tiles,
                               const uint8_t *attrs, const uint8_t *diff_upd, uint8_t diff_len) {
#else
static void queue_frame_update(uint8_t stream, uint8_t changed, uint8_t update_attrs,
                               const uint8_t *diff_upd, uint8_t diff_len) {
#endif
    uint8_t out = stream ? (uint8_t)(update_attrs ? 55 : 31) : 0;
#if MACO_MAP_OVERLAY
    (void)tiled; (void)wc; (void)camera_col; (void)tiles; (void)attrs;
#endif
    if (changed) {
        memcpy(text_buffer + out, diff_upd, diff_len);
        out = (uint8_t)(out + diff_len);
    }
#if MACO_MAP_OVERLAY
    if (!stream && tiled && overlay_dirty_count > 0) {
        uint8_t i, batch = 0;
        /* Keep VBlank VRAM updates comfortably inside the NTSC ~1,740-cycle
           budget remaining after OAM DMA (~514 cycles): each 2x2 overlay cell
           with attribute byte costs ~225 cycles in _flush_vram_update_nmi. */
        uint8_t max_batch = (out == 0) ? 4 : 2;
        uint16_t address, last_attr = 0xFFFFu;
        while (batch < overlay_dirty_count && batch < max_batch && out <= 92) {
            uint8_t tx = overlay_dirty_x[batch], ty = overlay_dirty_y[batch];
            uint8_t wc2 = (uint8_t)(tx * 2), r0 = (uint8_t)(ty * 2);
            uint8_t pcol = (uint8_t)(wc2 & 63), tbl = (uint8_t)(pcol >> 5);
            uint8_t arow = (uint8_t)(r0 >> 2), acol = (uint8_t)((pcol & 31) >> 2);
            uint8_t t0 = 0, t1 = 0, t2 = 0, t3 = 0;
#ifndef MACO_NES_LEVEL_TILESETS
            if (maco_overlay_active) {
                uint16_t q = (uint16_t)((uint8_t)maco_map_get(tx, ty) << 2);
#ifdef MACO_NES_CODE_BANKING
                if (maco_mmc3_data_enter(MACO_MAP_BANK)) {
                    t0 = maco_meta_tile[q];
                    t1 = maco_meta_tile[q + 1];
                    t2 = maco_meta_tile[q + 2];
                    t3 = maco_meta_tile[q + 3];
                    maco_mmc3_data_leave();
                }
#else
                MACO_NES_SELECT_MAP();
                t0 = maco_meta_tile[q];
                t1 = maco_meta_tile[q + 1];
                t2 = maco_meta_tile[q + 2];
                t3 = maco_meta_tile[q + 3];
#endif
            } else
#endif
            {
                t0 = tile_at(tiled, wc2, r0);
                t1 = tile_at(tiled, wc2 + 1, r0);
                t2 = tile_at(tiled, wc2, r0 + 1);
                t3 = tile_at(tiled, wc2 + 1, r0 + 1);
            }
            address = (uint16_t)(0x2000 + ((uint16_t)tbl << 10) + (uint16_t)r0 * 32 + (pcol & 31));
            text_buffer[out++] = (uint8_t)((address >> 8) | NT_UPD_HORZ);
            text_buffer[out++] = (uint8_t)address;
            text_buffer[out++] = 2;
            text_buffer[out++] = t0;
            text_buffer[out++] = t1;
            address += 32;
            text_buffer[out++] = (uint8_t)((address >> 8) | NT_UPD_HORZ);
            text_buffer[out++] = (uint8_t)address;
            text_buffer[out++] = 2;
            text_buffer[out++] = t2;
            text_buffer[out++] = t3;
            address = (uint16_t)(0x23c0 + ((uint16_t)tbl << 10) + (uint16_t)arow * 8 + acol);
            if (address != last_attr) {
                text_buffer[out++] = (uint8_t)(address >> 8);
                text_buffer[out++] = (uint8_t)address;
                text_buffer[out++] = make_attribute(tiled, camera_col & ~1, (uint8_t)(pcol & ~3), arow, arow == 0 && tbl == 0);
                last_attr = address;
            }
            batch++;
        }
        if (batch) {
            for (i = batch; i < overlay_dirty_count; ++i) {
                overlay_dirty_x[i - batch] = overlay_dirty_x[i];
                overlay_dirty_y[i - batch] = overlay_dirty_y[i];
            }
            overlay_dirty_count = (uint8_t)(overlay_dirty_count - batch);
        }
    }
#endif
    text_buffer[out] = NT_UPD_EOF;
    set_vram_update(text_buffer);
    stream_update_queued = 1;
}

static uint8_t diff_upd[64];

static uint8_t append_diff_restore(uint8_t tiled, int16_t base_col, uint8_t row,
                                   uint8_t start_j, uint8_t end_j, uint8_t max_bytes,
                                   uint8_t *diff_out, uint8_t *diff_len) {
    uint8_t j;
    for (j = start_j; j < end_j; ++j) {
        uint8_t restore;
        uint16_t address;
        if (tiled && row == 1 && base_col + j == 31) continue;
        restore = (!tiled) ? 0 : tile_at(tiled, base_col + j, row);
        if (*diff_len + 3 > max_bytes) return 0;
        address = world_cell_addr(base_col + j, row);
        diff_out[(*diff_len)++] = (uint8_t)(address >> 8);
        diff_out[(*diff_len)++] = (uint8_t)address;
        diff_out[(*diff_len)++] = restore;
    }
    return 1;
}

#ifdef __CC65__
#pragma static-locals(push, on)
#endif
void plat_end_frame(uint8_t tiled, int16_t sx) {
    uint8_t i, j, changed = ntext_changed || ntext_count != nshown_count, palette_changed = 0, small_change, diff_len = 0;
    uint8_t stream_needed, update_attrs = 0, overlay_queued = 0;
    int16_t camera_col = tiled ? sx >> 3 : 0;
    int16_t old_col = loaded_x >> 3, stream_edge = 0;
    uint8_t map_changed = loaded_x < 0 || loaded_tiled != tiled || loaded_level != maco_platform_level;
    uint8_t full_reload;
#ifdef NES_FAST_PLAT
    uint8_t *diff_out;
#endif
    if (tiled) maco_world_width = (int16_t)(MACO_MAP_WIDTH << 4);
    full_reload = map_changed || (camera_col - old_col > 1) || (old_col - camera_col > 1);
#if MACO_MAP_OVERLAY
    if (overlay_dirty_full) {
        full_reload = 1;
        overlay_dirty_full = 0;
        overlay_dirty_count = 0;
    }
#endif
    stream_needed = !full_reload && tiled && camera_col != old_col;
    if (stream_needed) {
        /* Stream right 16 columns inside the offscreen gap (never on the same
           4-column attribute block as the visible left edge of the viewport). */
        stream_edge = camera_col > old_col ? camera_col + 48 : camera_col;
        update_attrs = (uint8_t)((stream_edge & 1) == (camera_col < old_col));
        prepare_stream_column(tiled, stream_edge, camera_col, update_attrs);
    }
    OAM_BUF[0] = (uint8_t)(tiled && sx ? 14 : 240);
    OAM_BUF[1] = 255;
    OAM_BUF[2] = 0;
    OAM_BUF[3] = 248;
    if (oam < prev_oam) oam_hide_rest(oam);
    prev_oam = oam;
    small_change = changed && !full_reload;
#ifdef NES_FAST_PLAT
#if MACO_MAP_OVERLAY
    diff_out = diff_upd;
#else
    diff_out = stream_needed ? diff_upd : text_buffer;
#endif
    if (small_change) {
        uint8_t dirty = ntext_dirty_mask;
        uint8_t only_one = (dirty & (uint8_t)(dirty - 1)) == 0;
        uint8_t max_bytes = stream_needed ? (update_attrs ? 36 : 54) : 64;
        uint16_t address;
        for (i = ntext_count; i < nshown_count; ++i) {
            int16_t prev_col = (tiled && nshown[i].row < 2) ? 0 : shown_col;
            if (!append_diff_restore(tiled, prev_col + nshown[i].col, nshown[i].row,
                                     0, nshown[i].len, max_bytes, diff_out, &diff_len)) {
                small_change = 0; break;
            }
        }
        for (i = 0; i < ntext_count && small_change; ++i) {
            NesText *t;
            int16_t target_col, prev_col;
            NesText *s_prev;
            const char *s;
            uint8_t c, len, limit, same_pos, count_idx;
            if (!(dirty & (uint8_t)(1u << i))) continue;
            t = &ntexts[i];
            target_col = (tiled && t->row < 2) ? 0 : camera_col;
            s_prev = (i < nshown_count) ? &nshown[i] : 0;
            prev_col = s_prev ? ((tiled && s_prev->row < 2) ? 0 : shown_col) : target_col;
            s = format_nes_text(t, fmt_buf);
            c = t->col; len = 0;
            same_pos = (s_prev && prev_col == target_col &&
                        s_prev->col == t->col && s_prev->row == t->row);
            if (s_prev && !same_pos) {
                if (!append_diff_restore(tiled, prev_col + s_prev->col, s_prev->row,
                                         0, s_prev->len, max_bytes, diff_out, &diff_len)) {
                    small_change = 0; break;
                }
            }
            limit = (t->row == 1) ? 31 : 32;
            if (tiled && t->row < 2 && s && *s && c < limit) {
                /* The fixed HUD lives in nametable 0 rows 0..1: emit one
                   horizontal VRAM run instead of a separate address/value
                   command per character. */
                if (diff_len + 4 > max_bytes) { small_change = 0; break; }
                address = (uint16_t)(0x2000 + (uint16_t)((uint8_t)t->row << 5) + c);
                diff_out[diff_len++] = (uint8_t)((address >> 8) | NT_UPD_HORZ);
                diff_out[diff_len++] = (uint8_t)address;
                count_idx = diff_len++;
                while (s && *s && c < limit) {
                    uint8_t ch;
                    if (diff_len >= max_bytes) { small_change = 0; break; }
                    ch = (uint8_t)*s++;
                    if (ch >= 'a' && ch <= 'z') ch = (uint8_t)(ch - 32);
                    else if (ch < 32 || ch > 95) ch = '?';
                    diff_out[diff_len++] = (uint8_t)(ch - 32 + MACO_FONT_BASE);
                    c++; len++;
                }
                diff_out[count_idx] = len;
            } else {
                while (s && *s && c < limit) {
                    if (diff_len + 3 > max_bytes) { small_change = 0; break; }
                    address = world_cell_addr(target_col + c, t->row);
                    diff_out[diff_len++] = (uint8_t)(address >> 8);
                    diff_out[diff_len++] = (uint8_t)address;
                    diff_out[diff_len++] = glyph_tile((uint8_t)*s++);
                    c++; len++;
                }
            }
            t->len = len;
            if (small_change && same_pos && len < s_prev->len) {
                if (!append_diff_restore(tiled, target_col + t->col, t->row,
                                         len, s_prev->len, max_bytes, diff_out, &diff_len)) {
                    small_change = 0;
                }
            }
            /* With a single dirty entry there can be no later failure, so
               commit immediately and skip the extra scan. */
            if (small_change && only_one) nshown[i] = *t;
        }
        /* Commit the new snapshot only if the whole diff fits.  Otherwise
           the full-reload fallback must still see every previous text cell
           so it can restore removed/moved strings (for example the title). */
        if (small_change && !only_one) {
            for (i = 0; i < ntext_count; ++i)
                if (dirty & (uint8_t)(1u << i)) nshown[i] = ntexts[i];
        }
    }
#else
    if (small_change) {
        uint8_t max_bytes = stream_needed ? (update_attrs ? 36 : 54) : 64;
        uint16_t address;
        for (i = ntext_count; i < nshown_count; ++i) {
            int16_t prev_col = (tiled && nshown[i].row < 2) ? 0 : shown_col;
            if (!append_diff_restore(tiled, prev_col + nshown[i].col, nshown[i].row,
                                     0, nshown[i].len, max_bytes, diff_upd, &diff_len)) {
                small_change = 0; break;
            }
        }
        for (i = 0; i < ntext_count && small_change; ++i) {
            NesText *t = &ntexts[i];
            int16_t target_col = (tiled && t->row < 2) ? 0 : camera_col;
            NesText *s_prev = (i < nshown_count) ? &nshown[i] : 0;
            int16_t prev_col = s_prev ? ((tiled && s_prev->row < 2) ? 0 : shown_col) : target_col;
            if (s_prev && prev_col == target_col &&
                s_prev->col == t->col && s_prev->row == t->row &&
                s_prev->is_int == t->is_int &&
                s_prev->value == t->value && s_prev->text == t->text) {
                t->len = s_prev->len;
                continue;
            }
            {
                const char *s = format_nes_text(t, fmt_buf);
                uint8_t c = t->col, len = 0;
                uint8_t limit = (tiled && t->row == 1) ? 31 : 32;
                uint8_t same_pos = (s_prev && prev_col == target_col &&
                                    s_prev->col == t->col && s_prev->row == t->row);
                if (s_prev && !same_pos) {
                    if (!append_diff_restore(tiled, prev_col + s_prev->col, s_prev->row,
                                             0, s_prev->len, max_bytes, diff_upd, &diff_len)) {
                        small_change = 0; break;
                    }
                }
                while (s && *s && c < limit) {
                    if (diff_len + 3 > max_bytes) { small_change = 0; break; }
                    address = world_cell_addr(target_col + c, t->row);
                    diff_upd[diff_len++] = (uint8_t)(address >> 8);
                    diff_upd[diff_len++] = (uint8_t)address;
                    diff_upd[diff_len++] = glyph_tile((uint8_t)*s++);
                    c++; len++;
                }
                t->len = len;
                if (small_change && same_pos && len < s_prev->len) {
                    if (!append_diff_restore(tiled, target_col + t->col, t->row,
                                             len, s_prev->len, max_bytes, diff_upd, &diff_len)) {
                        small_change = 0;
                    }
                }
            }
        }
    }
#endif
    if (fade_level != fade_target && (!fade_left || !--fade_left)) {
        fade_left = fade_delay; fade_level += fade_level < fade_target ? 1 : -1;
        palette_changed = 1;
    }
    if (palette_changed) write_palette();
    {
        int16_t split_sx = sx;
#if !defined(MACO_NES_CODE_BANKING)
        if (nes_hdma_type == 1) { /* FX_RASTER_WAVE */
            static const int8_t w16[16] = {0,2,4,5,6,5,4,2,0,-2,-4,-5,-6,-5,-4,-2};
            int8_t amp = (int8_t)(nes_hdma_p1 ? nes_hdma_p1 : 4);
            nes_hdma_tick++;
            split_sx = (int16_t)((sx + ((int16_t)w16[(nes_hdma_tick >> 1) & 15] * amp) / 6) & 511);
        }
        /* FX_SPLIT_SCROLL requires a second mid-screen scanline split;
           offsetting the whole playfield by p2 would desync BG and sprites. */
#endif
        maco_split_next_active = (uint8_t)(tiled && split_sx != 0);
        if (maco_split_next_active) {
            maco_split_next_ctrl = (uint8_t)((get_ppu_ctrl_var() & ~0x01) | (((uint16_t)split_sx >> 8) & 1));
            maco_split_next_x = (uint8_t)split_sx;
        }
    }
    if (full_reload || (changed && !small_change)) {
        ppu_off();
        if (full_reload) {
#ifdef MACO_NES_LEVEL_TILESETS
            if (loaded_level != maco_platform_level)
                write_palette();
            if (tiled && loaded_tileset != maco_platform_level)
                maco_nes_load_level_tiles(maco_platform_level);
#endif
            loaded_x = camera_col * 8;
            draw_level(tiled, camera_col);
        } else {
            for (i = 0; i < nshown_count; ++i) {
                if (!tiled || nshown[i].row >= 2) {
                    for (j = 0; j < nshown[i].len; ++j) {
                        ppu_vram_adr(world_cell_addr(shown_col + nshown[i].col + j, nshown[i].row));
                        vram_put((!tiled || nshown[i].row < 2) ? 0 : tile_at(tiled, shown_col + nshown[i].col + j, nshown[i].row));
                    }
                }
            }
        }
        for (i = 0; i < ntext_count; ++i) {
            const char *s = format_nes_text(&ntexts[i], fmt_buf);
            uint8_t c = ntexts[i].col, len = 0;
            uint8_t limit = (tiled && ntexts[i].row == 1) ? 31 : 32;
            while (s && *s && c < limit) {
                if (!tiled || ntexts[i].row >= 2) {
                    ppu_vram_adr(world_cell_addr(camera_col + c, ntexts[i].row));
                    vram_put(glyph_tile((uint8_t)*s));
                }
                s++; c++; len++;
            }
            ntexts[i].len = len;
            nshown[i] = ntexts[i];
        }
        nshown_count = ntext_count; shown_col = camera_col;
        if (full_reload) {
            loaded_tiled = tiled; loaded_level = maco_platform_level;
            loaded_x = camera_col * 8;
        } else if (tiled) loaded_x = camera_col * 8;
        scroll(0, 0);
        maco_frame_ready = 1;
        /* Keep the direct nametable writes out of active rendering. */
        if (tiled) draw_hud();
        ppu_on_all();
    }
#if MACO_MAP_OVERLAY
    overlay_queued = !full_reload && !stream_needed && tiled && overlay_dirty_count > 0;
#endif
    if (stream_needed || small_change || overlay_queued) {
        if (small_change) {
#ifndef NES_FAST_PLAT
            if (ntext_count) memcpy(nshown, ntexts, (uint8_t)(ntext_count * sizeof(NesText)));
#endif
            nshown_count = ntext_count; shown_col = camera_col;
        }
#if MACO_MAP_OVERLAY
        queue_frame_update(tiled, stream_needed, stream_edge, camera_col, small_change,
                           update_attrs, 0, 0, diff_upd, diff_len);
#elif defined(NES_FAST_PLAT)
        if (stream_needed) {
            queue_frame_update(1, small_change, update_attrs, diff_upd, diff_len);
        } else if (small_change) {
            diff_out[diff_len] = NT_UPD_EOF;
            set_vram_update(diff_out);
            stream_update_queued = 1;
        }
#else
        queue_frame_update(stream_needed, small_change, update_attrs, diff_upd, diff_len);
#endif
        if (stream_needed) loaded_x = camera_col * 8;
    } else if (full_reload) loaded_x = camera_col * 8;
    scroll(0, 0);
    maco_frame_ready = 1;
    ppu_wait_nmi();
    if (stream_update_queued) {
        set_vram_update(0); stream_update_queued = 0;
    }
    audio_tick();
}
#ifdef __CC65__
#pragma static-locals(pop)
#endif
#if defined(MACO_NES_MMC3) && !defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#if defined(MACO_NES_MMC3) && defined(MACO_NES_CODE_BANKING)
#pragma code-name(pop)
#endif
#if !defined(MACO_NES_CODE_BANKING)
/* Hardware capability hooks (NES PPU: scroll). */
void maco_nes_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    (void)layer;
    scroll((uint16_t)sx, (uint16_t)sy);
}
#endif
#if !defined(MACO_NES_CODE_BANKING) || MACO_NES_HAS_BLEND
/* NES PPUMASK color emphasis; updates neslib's shadow mask via ppu_mask(). */
void maco_nes_set_blend(uint8_t mode, uint8_t alpha) {
    uint8_t mask = 0x1Eu; /* standard BG + SPR visible */
    (void)alpha;
    if (mode == 2) mask |= 0x20u;      /* red tint (additive/warm) */
    else if (mode == 3) mask |= 0x80u; /* blue tint (subtractive/cool) */
    else if (mode == 4) mask |= 0xE0u; /* shadow / dim all emphasis bits */
    ppu_mask(mask);
}
#endif

void main(void) { maco_run(); }
