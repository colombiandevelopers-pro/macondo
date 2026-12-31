/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SNES platform layer for natively compiled Macondo games (PVSnesLib).
 *
 * Video layout (mode 1):
 *   BG1  level, pre-rendered 4bpp tiles, 64x32 map, hardware scrolled
 *   BG2  bitmap background (draw_background), 4bpp
 *   BG3  text, 2bpp font with shadow, high priority
 *   OBJ  16x16 actors
 * VRAM (words): OBJ 0000, BG2 map 2000, font 3000, BG2 tiles 4000,
 *               BG1 tiles 5000, text map 6800, BG1 map 7000.
 */
#include <snes.h>
#include <string.h>
#include "maco_rt.h"
#define MACONDO_SNES_GFX_EXTERN
#include "game_snes_gfx.h"
#include "game_snes_map.h"
#include "game_snes_bg.h"
#include "game_snes_audio.h"
#include "game_snes_level.h"
#include "game_snes_spc.h"
#include "superfx.h"

#define VRAM_LEVEL_GFX 0x0000
#define VRAM_BG2_MAP 0x2000
#define VRAM_BG2_GFX 0x3000 /* must be 0x1000-word aligned for BG12NBA ($210B) */
#define VRAM_OBJ 0x4000
#define VRAM_FONT 0x6000
#define VRAM_TEXT_MAP 0x6800
#define VRAM_LEVEL_MAP 0x7000
#define VRAM_SKY_MAP 0x6C00     /* 32x32 BG2 map for the Mode 7 sky strip (2 KiB) */
#define VRAM_SKY_GFX 0x5000     /* BG2 4bpp sky tiles in the free half of the OBJ area */
#define TEXT_ROWS 28
#define MAX_TEXTS 64
#define M7_GROUND_ROW 84
#define M7_HORIZON 78
#define M7_LINES 140

/* Mode 7 perspective: per-scanline matrix tables streamed by HDMA channels 0-3. */
static u8 m7_hdma_buf[4][4][424];
static u8 m7_buf_shown, m7_buf_pending;
static u8 m7_tables_ready;
static s16 m7_cam_x, m7_cam_y, m7_angle, m7_zoom = 100;
static s16 m7_next_x, m7_next_y;
static u8 m7_next_valid;
static volatile u8 m7_building;
static s16 m7_last_angle, m7_last_zoom = 100;
static s16 m7_sc_s, m7_sc_c;
static u8 m7_sky_loaded_id;

typedef struct {
    const char *text;
    char copy[28];
    int16_t value;
    u8 column, row, is_int, length;
} TextDraw;

static u16 sprite_tile[256];
static u8 sprite_long[256];    /* 1 = 32x32 OBJ, 0 = 16x16 OBJ */
static u16 text_map[32 * TEXT_ROWS];
static u8 font_tiles[128 * 16];
static TextDraw texts[MAX_TEXTS], shown[MAX_TEXTS];
static u8 text_count, shown_count;
static u8 text_dirty;
static u8 text_dirty_lo = TEXT_ROWS;
static u8 text_dirty_hi = 0;
static u8 oam_used, current_oam;
static u16 scroll_hw;
static u8 level_loaded = 0xFF;
static u8 level_enabled;
static u8 background_shown;
static u8 background_enabled;
static u8 mode7_loaded_id;
static u8 m7_world_scale;
static u8 snes_hw_mode = 1;
static u16 fade_pos = 15u << 8;
static u16 fade_target = 15u << 8;
static u16 fade_step;
static u8 blanked;
static u8 audio_ready;
static void spc_upload(void);
static u8 rc_active;
static u8 rc_map_dirty;
#if !MACO_SNES_SUPERFX
static u16 rc_wram_map[32 * 24];
#endif
#if MACONDO_SNES_FULL_WIDTH
static u16 ring_lo;
static int16_t pending_col = -1;
static void write_column(u8 level, u16 col);
#endif
static int16_t music_playing = -1;

static const u8 font_letters[26][7] = {
    {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14},
    {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
    {14,17,16,23,17,17,15}, {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14},
    {7,2,2,2,18,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17}, {17,25,21,19,17,17,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14},
    {17,17,17,17,17,10,4}, {17,17,17,21,21,21,10}, {17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4}, {31,1,2,4,8,16,31}
};
static const u8 font_digits[10][7] = {
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31},
    {30,1,1,14,1,1,30}, {2,6,10,18,31,2,2}, {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14}, {31,1,2,4,8,8,8}, {14,17,17,14,17,17,14},
    {14,17,17,15,1,1,14}
};
static const u16 text_palette[4] = {0x0000, 0x7FFF, 0x0000, 0x0000};

static u8 font_row(u8 c, u8 row) {
    if (c >= 'a' && c <= 'z') c = (u8)(c - 32);
    if (c >= 'A' && c <= 'Z') return font_letters[c - 'A'][row];
    if (c >= '0' && c <= '9') return font_digits[c - '0'][row];
    switch (c) {
        case ':': return (row == 1 || row == 2 || row == 4 || row == 5) ? 4 : 0;
        case '-': return row == 3 ? 31 : 0;
        case '=': return (row == 2 || row == 3) ? 31 : 0;
        case '.': return row >= 5 ? 12 : 0;
        case '!': return row == 5 ? 0 : 4;
        case '+': return row == 3 ? 31 : ((row == 2 || row == 4) ? 4 : 0);
        case '/': return (u8)(row < 7 ? (1 << (row * 5 / 7)) : 0);
        case '?': return row == 0 ? 14 : row == 1 ? 17 : row == 2 ? 1 : row == 3 ? 2 : (row == 4 || row == 6) ? 4 : 0;
        default: return 0;
    }
}

static void build_font(void) {
    u16 c;
    u8 row, bits;
    memset(font_tiles, 0, sizeof(font_tiles));
    for (c = 33; c < 127; c++) {
        for (row = 0; row < 7; row++) {
            bits = (u8)(font_row((u8)c, row) << 1);
            font_tiles[c * 16 + row * 2] |= bits;
            /* Plane 1 holds a one-pixel drop shadow (color 2). */
            font_tiles[c * 16 + (row + 1) * 2 + 1] |= (u8)(bits >> 1);
        }
        for (row = 0; row < 8; row++)
            font_tiles[c * 16 + row * 2 + 1] &= (u8)~font_tiles[c * 16 + row * 2];
    }
}

static void maco_snes_apply_hw(void);
static void m7_update_hdma_channels(void);
static u8 mode7_perspective_active(void);
static void snes_hw_init(void);
static void vblank(void) {
    if (!vblank_flag) return;
    /* The PPU only latches Mode 7 scroll/centre writes after the first
       few cycles of a scanline; burn a short delay at NMI entry so the
       register writes below are not dropped on emulators (and hardware). */
    {
        volatile u16 dly;
        for (dly = 0; dly < 16; dly++) { }
    }
    if (text_dirty) {
        if (text_dirty_lo <= text_dirty_hi && text_dirty_hi < TEXT_ROWS) {
            u16 start_cell = (u16)text_dirty_lo * 32u;
            u16 bytes = (u16)(text_dirty_hi - text_dirty_lo + 1u) * 64u;
            dmaCopyVram((u8 *)&text_map[start_cell], (u16)(VRAM_TEXT_MAP + start_cell), bytes);
        }
        text_dirty = 0;
        text_dirty_lo = TEXT_ROWS;
        text_dirty_hi = 0;
    }
#if MACONDO_SNES_FULL_WIDTH
    if (pending_col >= 0 && level_loaded < MACONDO_SNES_LEVEL_MAP_COUNT) {
        write_column(level_loaded, (u16)pending_col);
        pending_col = -1;
    }
#endif
    if (rc_active && rc_map_dirty) {
#if MACO_SNES_SUPERFX
        u8 *map_ptr = maco_sfx_rc_tilemap_ptr();
        if (map_ptr) {
            dmaCopyVram(map_ptr, VRAM_LEVEL_MAP, 32 * 24 * 2);
            rc_map_dirty = 0;
        }
#else
        dmaCopyVram((u8 *)rc_wram_map, VRAM_LEVEL_MAP, 32 * 24 * 2);
        rc_map_dirty = 0;
#endif
    }
    REG_BG1HOFS = (u8)scroll_hw;
    REG_BG1HOFS = (u8)(scroll_hw >> 8);
    maco_snes_apply_hw();
    /* PVSnesLib DMA uses channel 0, which shares registers with HDMA ch0.
       Re-arm the four Mode 7 matrix channels every VBlank after any DMA. */
    if (snes_hw_mode == 7 && mode7_perspective_active() && m7_tables_ready)
        m7_update_hdma_channels();
    if (!blanked) REG_INIDISP = (u8)(fade_pos >> 8);
}

#if MACONDO_SNES_FULL_WIDTH
/* Full-width 1:1 levels: each map is column-major 16x16 metatile indices
 * (width * 15 bytes).  The 64-column BG1 map is a ring; ring_lo is the first
 * 8x8 world column currently held in VRAM (slot = col & 63). */
static void write_column(u8 level, u16 col) {
    u8 slot = (u8)(col & 63), row;
    u16 address = VRAM_LEVEL_MAP + (slot >= 32 ? 0x400 : 0) + (slot & 31);
#if MACONDO_SNES_METATILE_MAPS
    u16 meta_col = col >> 1;
    u8 odd = (u8)(col & 1);
    const u8 *src = macondo_snes_level_maps[level] + meta_col * 15u;
    REG_VMAIN = 0x81;
    REG_VMADDLH = address;
    for (row = 0; row < 28; row++) {
        u8 mt = src[row >> 1];
        u16 q = ((u16)mt << 2) | (u16)((row & 1) << 1) | odd;
        REG_VMDATALH = macondo_snes_metatiles[q];
    }
    REG_VMAIN = 0x80;
#else
    const u16 *src = macondo_snes_level_maps[level] + col * 28u;
    REG_VMAIN = 0x81;
    REG_VMADDLH = address;
    for (row = 0; row < 28; row++) REG_VMDATALH = src[row];
    REG_VMAIN = 0x80;
#endif
}
#endif

static void load_level_map(u8 level) {
    if (level >= MACONDO_SNES_LEVEL_MAP_COUNT) level = 0;
    blanked = 1;
    REG_INIDISP = 0x80;
#if MACONDO_SNES_FULL_WIDTH
    {
        u16 col, max_c;
        pending_col = -1;
#if MACONDO_SNES_METATILE_MAPS || (defined(MACONDO_SNES_WIDE_SCALED) && MACONDO_SNES_WIDE_SCALED)
        max_c = macondo_snes_map_cols[level];
        if (max_c > 64) max_c = 64;
#else
        max_c = 64;
#endif
        for (col = 0; col < max_c; col++) write_column(level, col);
        ring_lo = 0;
    }
#else
    dmaCopyVram((u8 *)macondo_snes_level_maps[level], VRAM_LEVEL_MAP, 4096);
#endif
    level_loaded = level;
    REG_INIDISP = (u8)(fade_pos >> 8);
    blanked = 0;
}

static const MacondoSnesBackgroundInfo *find_background(u8 id) {
    u8 i;
    for (i = 0; i < MACONDO_SNES_BACKGROUND_COUNT; i++)
        if (macondo_snes_backgrounds[i].id == id) return &macondo_snes_backgrounds[i];
    return 0;
}

static u8 mode7_perspective_active(void) {
    const MacondoSnesBackgroundInfo *bg;
    u8 id = mode7_loaded_id ? mode7_loaded_id : maco_background_id;
    bg = find_background(id);
    return (bg && bg->m7map) ? 1 : 0;
}

static void show_background(u8 id) {
    const MacondoSnesBackgroundInfo *bg;
    if (rc_active) {
        if (background_enabled) { bgSetDisable(1); background_enabled = 0; }
        return;
    }
    if (snes_hw_mode == 7) {
        if (mode7_perspective_active()) {
            if (m7_sky_loaded_id && !background_enabled) {
                bgSetEnable(1);
                background_enabled = 1;
            }
            return;
        }
        if (background_enabled) { bgSetDisable(1); background_enabled = 0; }
        return;
    }
    if (!id) {
        if (background_enabled) { bgSetDisable(1); background_enabled = 0; }
        return;
    }
    if (id != background_shown) {
        bg = find_background(id);
        if (!bg) return;
        blanked = 1;
        REG_INIDISP = 0x80;
        dmaCopyVram((u8 *)bg->tiles, VRAM_BG2_GFX, bg->tile_size);
        dmaCopyVram((u8 *)bg->map, VRAM_BG2_MAP, 32 * 32 * 2);
        /* 4bpp BG palette 7 lives at CGRAM 112..127; BG3 text uses the
           2bpp palette 7 at 28..31, so they no longer collide. */
        dmaCopyCGram((u8 *)bg->palette, 112, 32);
        REG_INIDISP = (u8)(fade_pos >> 8);
        blanked = 0;
        background_shown = id;
    }
    if (!background_enabled) { bgSetEnable(1); background_enabled = 1; }
}

/* Sky strip for the perspective Mode 7 track.  The second background asset
   (id != ground id) is copied to the free top of VRAM (BG2 map 0x6C00 words,
   tiles 0x7800 words) so it coexists with the 32 KiB Mode 7 map/tile area. */
static void upload_sky_background(u8 ground_id) {
    const MacondoSnesBackgroundInfo *sky = 0;
    u8 i;
    for (i = 0; i < MACONDO_SNES_BACKGROUND_COUNT; i++) {
        if (macondo_snes_backgrounds[i].id != ground_id && !macondo_snes_backgrounds[i].m7map) {
            sky = &macondo_snes_backgrounds[i];
            break;
        }
    }
    if (!sky) return;
    if (m7_sky_loaded_id != sky->id) {
        dmaCopyVram((u8 *)sky->tiles, VRAM_SKY_GFX, sky->tile_size);
        dmaCopyVram((u8 *)sky->map, VRAM_SKY_MAP, 32 * 32 * 2);
        dmaCopyCGram((u8 *)sky->palette, 112, 32);
        m7_sky_loaded_id = sky->id;
    }
    bgSetGfxPtr(1, VRAM_SKY_GFX);
    bgSetMapPtr(1, VRAM_SKY_MAP, SC_32x32);
}

static void upload_mode7_background(u8 id) {
    const MacondoSnesBackgroundInfo *bg;
    u16 my, mx, t, tile_count, i;
    u8 row, col;
    if (!id) id = maco_background_id;
    if (!id || mode7_loaded_id == id) return;
    bg = find_background(id);
    if (!bg) return;
    blanked = 1;
    REG_INIDISP = 0x80;
    if (bg->m7map) {
        /* Full 128x128 Mode 7 tilemap (16 KiB) + 8bpp chunky tiles.  Let
           PVSnesLib interleave the map low/high bytes into VRAM correctly. */
        (void)i; (void)my; (void)mx; (void)t; (void)row; (void)col; (void)tile_count;
        bgInitMapTileSet7((u8 *)bg->tiles, (u8 *)bg->m7map, (u8 *)bg->palette,
                          bg->tile_size, 0x0000);
        {
            u8 new_scale = (bg->m7_tiles & 0x8000u) ? 2u : 1u;
            if (new_scale != m7_world_scale) {
                m7_world_scale = new_scale;
                m7_tables_ready = 0;
            }
        }
        dmaCopyCGram((u8 *)text_palette, 28, sizeof(text_palette));
        upload_sky_background(id);
        /* Mode 7 palette upload fills all 256 CGRAM colours; restore OBJ palette. */
        dmaCopyCGram((u8 *)macondo_snes_sprite_palette, 128,
                     sizeof(macondo_snes_sprite_palette));
        if (m7_sky_loaded_id) {
            if (!background_enabled) { bgSetEnable(1); background_enabled = 1; }
        } else if (background_enabled) {
            bgSetDisable(1);
            background_enabled = 0;
        }
    } else {
        /* Low bytes ($2118): 128x128 tilemap repeating the 32x28 source map. */
        REG_VMAIN = 0x00;
        REG_VMADDLH = 0x0000;
        for (my = 0; my < 128; my++) {
            u16 sy = (u16)(my % 28);
            const u16 *src_row = &bg->map[sy * 32];
            for (mx = 0; mx < 128; mx++) {
                (*(vuint8 *)0x2118) = (u8)(src_row[mx & 31] & 0xFF);
            }
        }
        /* High bytes ($2119): decode 4bpp planar tiles to 8bpp chunky pixels. */
        tile_count = (u16)(bg->tile_size >> 5);
        if (tile_count > 256) tile_count = 256;
        REG_VMAIN = 0x80;
        REG_VMADDLH = 0x0000;
        for (t = 0; t < tile_count; t++) {
            const u8 *src = &bg->tiles[t << 5];
            for (row = 0; row < 8; row++) {
                u8 p0 = src[row * 2];
                u8 p1 = src[row * 2 + 1];
                u8 p2 = src[16 + row * 2];
                u8 p3 = src[16 + row * 2 + 1];
                for (col = 0; col < 8; col++) {
                    u8 mask = (u8)(0x80 >> col);
                    u8 px = 0;
                    if (p0 & mask) px |= 1;
                    if (p1 & mask) px |= 2;
                    if (p2 & mask) px |= 4;
                    if (p3 & mask) px |= 8;
                    (*(vuint8 *)0x2119) = px;
                }
            }
        }
        /* Mode 7 palette in CGRAM 0..15; BG3 HUD text palette in CGRAM 28..31. */
        dmaCopyCGram((u8 *)bg->palette, 0, 32);
        dmaCopyCGram((u8 *)text_palette, 28, sizeof(text_palette));
        if (background_enabled) { bgSetDisable(1); background_enabled = 0; }
    }
    (*(vuint8 *)0x211A) = bg->m7map ? 0xC0 : 0x00; /* M7SEL: fill outside 128x128 with tile 0 (grass) */
    REG_BG1HOFS = 0;
    REG_BG1HOFS = 0;
    REG_BG1VOFS = 0;
    REG_BG1VOFS = 0;
    mode7_loaded_id = id;
    REG_INIDISP = (u8)(fade_pos >> 8);
    blanked = 0;
}

void plat_init(void) {
    u8 i;
    snes_hw_init();
    consoleInit();
    maco_sfx_init();
    setScreenOff();
    blanked = 1;
    text_count = shown_count = text_dirty = oam_used = current_oam = 0;
    text_dirty_lo = TEXT_ROWS;
    text_dirty_hi = 0;
    scroll_hw = 0;
    level_enabled = background_shown = background_enabled = mode7_loaded_id = 0;
    m7_world_scale = 1;
    fade_pos = fade_target = 15u << 8;
    fade_step = 1;
    music_playing = -1;
    audio_ready = 0;
    spc_upload();

    memset(sprite_tile, 0xFF, sizeof(sprite_tile));
    for (i = 0; i < MACONDO_SNES_SPRITE_COUNT; i++) {
        sprite_tile[macondo_snes_sprites[i].id & 255] = macondo_snes_sprites[i].tile_offset;
        sprite_long[macondo_snes_sprites[i].id & 255] = (u8)(macondo_snes_sprites[i].flags & 1);
    }

    build_font();
    memset(text_map, 0, sizeof(text_map));
    dmaCopyVram(font_tiles, VRAM_FONT, sizeof(font_tiles));
    dmaCopyVram((u8 *)text_map, VRAM_TEXT_MAP, sizeof(text_map));
    dmaCopyCGram((u8 *)text_palette, 0, sizeof(text_palette));
    dmaCopyVram((u8 *)macondo_snes_level_tiles, VRAM_LEVEL_GFX, MACONDO_SNES_LEVEL_TILE_BYTES);
    dmaCopyCGram((u8 *)macondo_snes_level_palette, MACONDO_SNES_LEVEL_PALETTE * 16, 32);
#if MACONDO_SNES_FULL_WIDTH
    load_level_map(0);
    blanked = 1;
#else
    dmaCopyVram((u8 *)macondo_snes_level_map_0, VRAM_LEVEL_MAP, 4096);
#endif
    level_loaded = 0;

    setMode(BG_MODE1, BG3_MODE1_PRIORITY_HIGH);
    bgSetGfxPtr(0, VRAM_LEVEL_GFX);
    bgSetMapPtr(0, VRAM_LEVEL_MAP, SC_64x32);
    bgSetGfxPtr(1, VRAM_BG2_GFX);
    bgSetMapPtr(1, VRAM_BG2_MAP, SC_32x32);
    bgSetGfxPtr(2, VRAM_FONT);
    bgSetMapPtr(2, VRAM_TEXT_MAP, SC_32x32);
    oamInitGfxSet((u8 *)macondo_snes_sprite_tiles, sizeof(macondo_snes_sprite_tiles),
                  (u8 *)macondo_snes_sprite_palette, sizeof(macondo_snes_sprite_palette),
                  0, VRAM_OBJ, OBJ_SIZE16_L32);
    for (i = 0; i < 128; i++) {
        oamSet((u16)i << 2, 0, 224, 3, 0, 0, 0, 0);
        oamSetEx((u16)i << 2, OBJ_SMALL, OBJ_HIDE);
    }
    bgSetEnable(0);
    level_enabled = 1;
    bgSetDisable(1);
    bgSetEnable(2);
    nmiSet(vblank);
    blanked = 0;
    setScreenOn();
}

uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
#if MACONDO_SNES_SOLID_BITS
    u16 w, cx, cy, idx;
    if (level >= MACONDO_SNES_MAP_COUNT) level = 0;
    w = macondo_snes_map_widths[level];
    if (x < 0 || (u16)x >= (u16)(w << 4) || y >= MACONDO_SNES_MAP_HEIGHT * 16) return 1;
    if (y < 0) return 0;
    cx = (u16)(x >> 4);
    cy = (u16)(y >> 4);
    idx = (u16)(macondo_snes_solid_offsets[level] + cy * macondo_snes_map_row_bytes[level] + (cx >> 3));
    return (macondo_snes_solid_bits[idx] & (u8)(1u << (cx & 7))) ? 1 : 0;
#else
    if (x < 0 || x >= MACONDO_SNES_MAP_WIDTH * 16 || y >= MACONDO_SNES_MAP_HEIGHT * 16) return 1;
    if (y < 0) return 0;
    if (level >= MACONDO_SNES_MAP_COUNT) level = 0;
    return macondo_snes_solid_maps[level][(u16)(y >> 4) * MACONDO_SNES_MAP_WIDTH + (u16)(x >> 4)];
#endif
}

void plat_begin_frame(void) {
    text_count = 0;
}

void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    u16 tile = sprite_tile[graph];
    u8 is_long = sprite_long[graph];
    int16_t sx, sy;
    u8 slot;
    if (tile == 0xFFFF || current_oam >= 128) return;
    if (x < -32 || x > 352 || y < -32 || y > 272) return;
    if (is_long) {
        sx = (int16_t)(macondo_snes_x_scale[x + 32] - 16);
        sy = (int16_t)(macondo_snes_y_scale[y + 32] - 16);
    } else {
        sx = (int16_t)(macondo_snes_x_scale[x + 32] - 8);
        sy = (int16_t)(macondo_snes_y_scale[y + 32] - 8);
    }
    if (sx < -32 || sx > 255 || sy < -32 || sy > 223) return;
    /* Scripts draw far -> near.  SNES shows lower OAM indexes in front, so
       allocate OAM entries from 127 downwards: later draws win. */
    slot = (u8)(127 - current_oam);
    oamSet((u16)slot << 2, (u16)sx, (u16)sy, 3, (u8)(flip & 1), (u8)((flip >> 1) & 1), tile, 0);
    oamSetEx((u16)slot << 2, is_long ? OBJ_LARGE : OBJ_SMALL, OBJ_SHOW);
    current_oam++;
}

static u8 text_column(int16_t x) {
    int16_t c = (x >= -32 && x <= 352) ? macondo_snes_x_scale[x + 32] : (int16_t)(x * 4 / 5);
    c >>= 3;
    if (c < 0) return 0;
    return c > 31 ? 31 : (u8)c;
}

static u8 text_row(int16_t y) {
    int16_t r = (y >= -32 && y <= 272) ? macondo_snes_y_scale[y + 32] : (int16_t)(y * 14 / 15);
    r >>= 3;
    if (r < 0) return 0;
    return r > TEXT_ROWS - 1 ? TEXT_ROWS - 1 : (u8)r;
}

void maco_draw_text(const char *text, int16_t x, int16_t y) {
    TextDraw *t;
    u8 k = 0;
    if (text_count >= MAX_TEXTS || !text) return;
    t = &texts[text_count++];
    while (k < 27 && text[k]) {
        t->copy[k] = text[k];
        k++;
    }
    t->copy[k] = 0;
    t->text = t->copy; t->is_int = 0; t->value = 0;
    t->column = text_column(x); t->row = text_row(y);
}

void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    TextDraw *t;
    if (text_count >= MAX_TEXTS) return;
    t = &texts[text_count++];
    t->text = 0; t->is_int = 1; t->value = value;
    t->column = text_column(x); t->row = text_row(y);
}

static u8 write_text(TextDraw *t) {
    char digits[8];
    const char *s = t->text;
    u16 cell = (u16)t->row * 32 + t->column;
    u8 column = t->column, length = 0;
    if (t->is_int) {
        u16 v = (u16)(t->value < 0 ? -t->value : t->value);
        u8 n = 7;
        digits[7] = 0;
        do { digits[--n] = (char)('0' + v % 10); v /= 10; } while (v);
        if (t->value < 0) digits[--n] = '-';
        s = &digits[n];
    }
    while (*s && column < 32) {
        u8 c = (u8)*s++;
        u16 attr = (snes_hw_mode == 7) ? 0x3C00 : 0x2000;
        text_map[cell++] = (c > 32 && c < 127) ? (u16)(c | attr) : 0;
        column++; length++;
    }
    return length;
}

static void mark_text_row_dirty(u8 row) {
    if (row >= TEXT_ROWS) return;
    if (row < text_dirty_lo) text_dirty_lo = row;
    if (row > text_dirty_hi) text_dirty_hi = row;
    text_dirty = 1;
}

static void commit_text(void) {
    u8 i, same = (text_count == shown_count), only_int_updates = (text_count == shown_count);
    u16 cell;
    for (i = 0; i < text_count && i < shown_count; i++) {
        TextDraw *a = &texts[i], *b = &shown[i];
        if (a->is_int != b->is_int || a->column != b->column || a->row != b->row) {
            same = 0;
            only_int_updates = 0;
            break;
        }
        if (a->is_int) {
            if (a->value != b->value) same = 0;
        } else if (strcmp(a->copy, b->copy) != 0) {
            same = 0;
            only_int_updates = 0;
            break;
        }
    }
    if (same) return;
    /* Fast path: only integer HUD counters changed in-place (common every frame).
       Skip clearing/rewriting static labels and DMA only the modified row(s). */
    if (only_int_updates) {
        for (i = 0; i < text_count; i++) {
            TextDraw *a = &texts[i], *b = &shown[i];
            if (a->is_int && a->value != b->value) {
                u8 old_len = b->length;
                u8 new_len = write_text(a);
                if (new_len < old_len) {
                    cell = (u16)a->row * 32u + a->column + new_len;
                    memset(&text_map[cell], 0, (u16)(old_len - new_len) * 2u);
                }
                b->value = a->value;
                b->length = new_len;
                mark_text_row_dirty(a->row);
            }
        }
        return;
    }
    for (i = 0; i < shown_count; i++) {
        mark_text_row_dirty(shown[i].row);
        cell = (u16)shown[i].row * 32 + shown[i].column;
        memset(&text_map[cell], 0, (u16)shown[i].length * 2);
    }
    for (i = 0; i < text_count; i++) {
        texts[i].length = write_text(&texts[i]);
        shown[i] = texts[i];
        shown[i].text = shown[i].copy;
        mark_text_row_dirty(texts[i].row);
    }
    shown_count = text_count;
}

void plat_end_frame(uint8_t has_tiled, int16_t scroll_x) {
    u8 i;
    /* Sprites occupy slots 127..128-current_oam; hide only slots that were
       shown on the previous frame (avoids ~100 redundant OAM writes/frame). */
    if (oam_used > current_oam) {
        u8 first = (u8)(128 - oam_used);
        u8 end = (u8)(128 - current_oam);
        for (i = first; i < end; i++) {
            oamSetXY((u16)i << 2, 0, 224);
            oamSetEx((u16)i << 2, OBJ_SMALL, OBJ_HIDE);
        }
    }
    oam_used = current_oam;
    current_oam = 0;
    if (has_tiled) {
        maco_world_width = (int16_t)(macondo_snes_map_widths[maco_platform_level] << 4);
        if (level_loaded != maco_platform_level) load_level_map(maco_platform_level);
        if (!level_enabled) { bgSetEnable(0); level_enabled = 1; }
#if MACONDO_SNES_FULL_WIDTH
#if defined(MACONDO_SNES_WIDE_SCALED) && MACONDO_SNES_WIDE_SCALED
        scroll_hw = (u16)macondo_snes_x_scale[scroll_x + 32];
#else
        scroll_hw = (u16)scroll_x;
#endif
        if (pending_col < 0) {
            /* Keep the 33 visible 8x8 columns inside the 64-column ring. */
            u16 first = (u16)(scroll_hw >> 3);
            u16 last = (u16)((scroll_hw + 263u) >> 3);
#if MACONDO_SNES_METATILE_MAPS || (defined(MACONDO_SNES_WIDE_SCALED) && MACONDO_SNES_WIDE_SCALED)
            u16 max_col = macondo_snes_map_cols[level_loaded] - 1u;
#else
            u16 max_col = 79u;
#endif
            if (last > max_col) last = max_col;
            if (last > (u16)(ring_lo + 63u)) {
                pending_col = (int16_t)(ring_lo + 64u);
                ring_lo++;
            } else if (first < ring_lo) {
                ring_lo--;
                pending_col = (int16_t)ring_lo;
            }
        }
#else
        scroll_hw = (u16)macondo_snes_x_scale[scroll_x + 32];
#endif
    } else if (level_enabled && !rc_active) {
        bgSetDisable(0);
        level_enabled = 0;
    }
    show_background(maco_background_ready() ? maco_background_id : 0);
    commit_text();
    if (fade_pos != fade_target) {
        if (fade_pos < fade_target) {
            fade_pos = (u16)(fade_target - fade_pos > fade_step ? fade_pos + fade_step : fade_target);
        } else {
            fade_pos = (u16)(fade_pos - fade_target > fade_step ? fade_pos - fade_step : fade_target);
        }
    }
    WaitForVBlank();
}

void plat_clear_scene(void) {
    show_background(0);
}

static u16 key_mask(uint8_t key) {
    switch (key) {
        case 0: return KEY_LEFT;
        case 1: return KEY_RIGHT;
        case 2: return KEY_UP;
        case 3: return KEY_DOWN;
        /* Separate action buttons: A = FIRE (jump/action), B = ESC
           (fire/aim/secondary), Start = ENTER.  Keeping A and B distinct
           prevents the fire button from also triggering jump. */
        case 4: return KEY_A;
        case 5: return KEY_B;
        case 6: return KEY_START;
        case 7: return KEY_SELECT;
        case 8: return KEY_X;
        case 9: return KEY_Y;
        case 10: return KEY_L;
        case 11: return KEY_R;
        default: return 0;
    }
}

uint8_t maco_key_down(uint8_t key) {
    u8 player = (u8)(key / 12u);
    u8 btn = (u8)(key % 12u);
    if (player >= 2u) return 0;
    return (padsCurrent(player) & key_mask(btn)) != 0;
}
uint8_t maco_key_pressed(uint8_t key) {
    u8 player = (u8)(key / 12u);
    u8 btn = (u8)(key % 12u);
    if (player >= 2u) return 0;
    return (padsDown(player) & key_mask(btn)) != 0;
}

static int16_t audio_index(uint8_t id, uint8_t type) {
    u8 i;
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++)
        if (macondo_snes_audio[i].id == id && macondo_snes_audio[i].type == type) return i;
    return -1;
}

/* ---- audio: own SPC700 driver (spc/driver.asm) -------------------------
 * All BRR samples are uploaded once at boot through the IPL ROM; playing a
 * sound is then a single, non-blocking port command. Voice 0 plays music
 * (looping samples), voice 1 effects. */
#define APU0 (*(vuint8 *)0x2140)
#define APU1 (*(vuint8 *)0x2141)
#define APU2 (*(vuint8 *)0x2142)
#define APU3 (*(vuint8 *)0x2143)
#define SPC_DIR 0x0300u
#define SPC_SAMPLES 0x0400u
#define SPC_PITCH_8KHZ 0x0400u

u8 spc_ipl_index;          /* shared with spcIplBytes (spc_ipl.asm) */
static u8 spc_seq;
void spcIplBytes(const u8 *data, u16 length);
#define ipl_index spc_ipl_index

static void ipl_block(u16 address, u8 first) {
    u8 kick;
    APU2 = (u8)address;
    APU3 = (u8)(address >> 8);
    APU1 = 1;
    if (first) {
        kick = 0xCC;
    } else {
        kick = (u8)(ipl_index + 2);
        if (!kick) kick = 1;
    }
    APU0 = kick;
    while (APU0 != kick) {}
    ipl_index = 0;
}

#define ipl_bytes spcIplBytes

static void spc_upload(void) {
    u8 i, directory[4 * (MACONDO_SNES_AUDIO_COUNT + 1)];
    u16 address = SPC_SAMPLES;
    /* A zero-length IPL block never gets an acknowledgement. Games without
     * audio must not enter this upload sequence or their boot hangs. */
    if (MACONDO_SNES_AUDIO_COUNT == 0) return;
    while (APU0 != 0xAA || APU1 != 0xBB) {}
    ipl_block(0x0200, 1);
    ipl_bytes(macondo_snes_spc_driver, sizeof(macondo_snes_spc_driver));
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++) {
        directory[i * 4] = (u8)address;
        directory[i * 4 + 1] = (u8)(address >> 8);
        directory[i * 4 + 2] = (u8)address;          /* loops restart the sample */
        directory[i * 4 + 3] = (u8)(address >> 8);
        address += macondo_snes_audio[i].length;
    }
    ipl_block(SPC_DIR, 0);
    ipl_bytes(directory, 4 * MACONDO_SNES_AUDIO_COUNT);
    ipl_block(SPC_SAMPLES, 0);
    for (i = 0; i < MACONDO_SNES_AUDIO_COUNT; i++) {
        ipl_bytes(macondo_snes_audio[i].data, macondo_snes_audio[i].part_len);
        if (macondo_snes_audio[i].part_len < macondo_snes_audio[i].length)
            ipl_bytes(macondo_snes_audio[i].data2, macondo_snes_audio[i].length - macondo_snes_audio[i].part_len);
    }
    /* Start the driver: address with a zero "transfer" flag. */
    APU2 = 0x00;
    APU3 = 0x02;
    APU1 = 0;
    spc_seq = (u8)(ipl_index + 2);
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
    while (APU0 != spc_seq) {}
    audio_ready = 1;
}

static void spc_command(u8 command) {
    if (!audio_ready) return;
    APU1 = command;
    APU2 = (u8)SPC_PITCH_8KHZ;
    APU3 = (u8)(SPC_PITCH_8KHZ >> 8);
    spc_seq++;
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
}

void maco_play_sound(uint8_t id) {
    int16_t i = audio_index(id, 2);
    if (i >= 0) spc_command((u8)(0x80 | i));
}

void maco_play_music(uint8_t id) {
    int16_t i = audio_index(id, 6);
    if (i < 0 || music_playing == (int16_t)id) return;
    spc_command((u8)i);
    music_playing = id;
}

void maco_stop_music(void) {
    if (music_playing >= 0) spc_command(0x7F);
    music_playing = -1;
}

void maco_stop_sound_effects(void) {
    if (audio_ready) spc_command(0xFF);
}

void plat_stop_music_if(uint8_t id) {
    if (music_playing == (int16_t)id) maco_stop_music();
}

void maco_set_fade_color(int16_t r, int16_t g, int16_t b) {
    u16 color = (u16)(((u8)r >> 3) | ((u16)((u8)g >> 3) << 5) | ((u16)((u8)b >> 3) << 10));
    setPaletteColor(0, color);
}

void maco_fade(uint8_t fade_in, uint16_t frames) {
    if (!frames) {
        fade_pos = fade_target = fade_in ? (15u << 8) : 0;
        return;
    }
    if (fade_in) fade_pos = 0;
    fade_target = fade_in ? (15u << 8) : 0;
    fade_step = (u16)((15u << 8) / frames);
    if (!fade_step) fade_step = 1;
}

/* Save record: magic, presence bits and one 16-bit value per variable. */
typedef struct {
    char magic[4];
    u8 present[8];
    int16_t values[64];
    u16 checksum;
} SaveRecord;
static SaveRecord save_record;

static u16 save_checksum(void) {
    const u8 *bytes = (const u8 *)&save_record;
    u16 sum = 0x6D2Bu, i;
    for (i = 0; i < sizeof(save_record) - 2; i++) sum = (u16)((sum << 5) | (sum >> 11)) ^ bytes[i];
    return sum;
}

static u8 load_save(void) {
    consoleLoadSram((u8 *)&save_record, sizeof(save_record));
    if (!memcmp(save_record.magic, "MCN1", 4) && save_record.checksum == save_checksum()) return 1;
    memset(&save_record, 0, sizeof(save_record));
    memcpy(save_record.magic, "MCN1", 4);
    return 0;
}

void maco_save_var(uint8_t id, int16_t *value) {
    if (id >= 64) return;
    load_save();
    save_record.values[id] = *value;
    save_record.present[id >> 3] |= (u8)(1u << (id & 7));
    save_record.checksum = save_checksum();
    consoleCopySram((u8 *)&save_record, sizeof(save_record));
}

void maco_restore_var(uint8_t id, int16_t *value) {
    if (id >= 64 || !load_save()) return;
    if (save_record.present[id >> 3] & (1u << (id & 7))) *value = save_record.values[id];
}

/* ---- hardware capability hooks (SNES PPU registers) ------------------ */
static int16_t snes_bg_sx[4], snes_bg_sy[4];
static u8 snes_hw_mosaic;
static u8 snes_hw_blend_mode, snes_hw_blend_alpha = 255;
static u8 snes_hw_win_on, snes_hw_win_x1, snes_hw_win_x2;
static int16_t snes_m7_a = 256, snes_m7_b, snes_m7_c, snes_m7_d = 256;
static int16_t snes_m7_x = 128, snes_m7_y = 112;
static u8 snes_hw_dirty;
static u8 snes_hdma_dirty;
static u8 snes_hdma_mask;
static void snes_hdma_set(u8 bits, u8 on) {
    if (on) snes_hdma_mask |= bits;
    else snes_hdma_mask &= (u8)~bits;
    REG_HDMAEN = snes_hdma_mask;
}
static u8 snes_m7_hud_mode_table[8];
static u8 snes_m7_hud_tm_table[8];

/* -------------------------------------------------------------------------
 * Mode 7 perspective helpers
 *
 * The desktop preview projects the track with:
 *   depth = 4200 / (sy - 84),  horizon at sy = 84 (320x240 coordinates)
 * On the SNES the same layout maps to scanline 84..223 with horizon at row 78:
 * rows 0..83 are Mode 1 (sky BG2 + HUD/countdown text BG3 + OBJ) and rows
 * 84..223 are Mode 7.  For each ground scanline p = row - 78 (6..145):
 *   Tx = cam_x + (D/p) * (fx + rx*(sx-128)/128)
 *   Ty = cam_y + (D/p) * (fy + ry*(sx-128)/128),  D = 3920
 * With Mode 7 pivot M7X/Y = (cam_x, cam_y) and scroll = (cam_x-128, cam_y-78)
 * the matrix registers are (8.8 fixed):
 *   A = -(61.25*s)/p   B = 7840*c/p^2   C = 61.25*c/p   D = 7840*s/p^2
 * where (s, c) = (sin, cos) in -256..256.  A/C fit in one 16-bit multiply
 * (TA table), B/D use the SNES 8x8 hardware multiplier twice (TB table).
 * Tables are double-buffered in WRAM and swapped during VBlank.
 * ------------------------------------------------------------------------- */
static unsigned int m7_hw_mul8(unsigned char a, unsigned char b) {
    (*(volatile unsigned char *)0x4202) = a;
    (*(volatile unsigned char *)0x4203) = b;
    (void)(*(volatile unsigned char *)0x4216);
    return *(volatile unsigned short *)0x4216;
}

static const int16_t m7_sin_q[91] = {
    0,4,9,13,18,22,27,31,36,40,44,49,53,58,62,66,71,75,79,83,88,92,96,100,104,
    108,112,116,120,124,128,132,136,139,143,147,150,154,158,161,165,168,171,175,
    178,181,184,187,190,193,196,199,202,204,207,210,212,215,217,219,222,224,226,
    228,230,232,234,236,237,239,241,242,243,245,246,247,248,249,250,251,252,253,
    254,254,255,255,255,256,256,256,256
};

static const u16 m7_ta[140] = {
    2613,2240,1960,1742,1568,1425,1307,1206,1120,1045,980,922,871,825,
    784,747,713,682,653,627,603,581,560,541,523,506,490,475,
    461,448,436,424,413,402,392,382,373,365,356,348,341,334,
    327,320,314,307,302,296,290,285,280,275,270,266,261,257,
    253,249,245,241,238,234,231,227,224,221,218,215,212,209,
    206,204,201,198,196,194,191,189,187,184,182,180,178,176,
    174,172,170,169,167,165,163,162,160,158,157,155,154,152,
    151,149,148,147,145,144,143,141,140,139,138,136,135,134,
    133,132,131,130,129,127,126,125,124,123,122,122,121,120,
    119,118,117,116,115,114,114,113,112,111,110,110,109,108,
};
static const u16 m7_tb[140] = {
    55751,40960,31360,24778,20070,16587,13938,11876,10240,8920,7840,6945,6195,5560,
    5018,4551,4147,3794,3484,3211,2969,2753,2560,2386,2230,2088,1960,1843,
    1736,1638,1549,1466,1390,1320,1254,1194,1138,1085,1037,991,949,909,
    871,836,803,772,742,715,688,663,640,618,597,577,558,539,
    522,506,490,475,461,447,434,422,410,398,387,377,367,357,
    347,339,330,322,314,306,298,291,284,278,271,265,259,253,
    248,242,237,232,227,222,218,213,209,205,201,197,193,189,
    186,182,179,175,172,169,166,163,160,157,154,152,149,147,
    144,142,139,137,135,133,131,128,126,124,122,121,119,117,
    115,113,112,110,109,107,105,104,102,101,100,98,97,95,
};

static u16 m7_scale_u16_q8(u16 val, u16 scale_q8) {
    u32 r = ((u32)val * (u32)scale_q8) >> 8;
    return (r > 65535u) ? 65535u : (u16)r;
}

u8 m7_ta_lo[140], m7_ta_hi[140];
u8 m7_tb_lo[140], m7_tb_hi[140];
u16 m7f_dst;
u8 m7f_mag, m7f_neg, m7f_use_tb;
extern void m7_fill_chan_asm(void);
static int16_t m7_scaled_zoom = -1;
static u8 m7_scaled_world = 0;

static void m7_ensure_scaled_tables(int16_t zoom) {
    u16 inv_z_q8 = 256u;
    u16 line;
    u8 w2 = (m7_world_scale == 2u);
    if (m7_scaled_zoom == zoom && m7_scaled_world == m7_world_scale) return;
    if (zoom != 100) inv_z_q8 = (u16)(25600u / (u16)zoom);
    for (line = 0; line < M7_LINES; line++) {
        u16 ta = m7_ta[line];
        u16 tb = m7_tb[line];
        u32 ta32, tb32;
        if (zoom != 100) {
            ta = m7_scale_u16_q8(ta, inv_z_q8);
            tb = m7_scale_u16_q8(tb, inv_z_q8);
        }
        /* Pre-apply world_scale == 2 once so m7_fill_chan_asm only needs
           hi * mag + RDMPYH(lo * mag) with zero shifts! */
        ta32 = w2 ? ((u32)ta << 1) : (u32)ta;
        tb32 = w2 ? ((u32)tb << 1) : (u32)tb;
        if (ta32 > 65535u) ta32 = 65535u;
        if (tb32 > 65535u) tb32 = 65535u;
        m7_ta_lo[line] = (u8)ta32;
        m7_ta_hi[line] = (u8)(ta32 >> 8);
        m7_tb_lo[line] = (u8)tb32;
        m7_tb_hi[line] = (u8)(tb32 >> 8);
    }
    m7_scaled_zoom = zoom;
    m7_scaled_world = m7_world_scale;
}

static void m7_build_tables(int16_t angle, int16_t zoom) {
    int16_t a = angle % 360;
    int16_t s, c, s7, c7;
    u8 buf, ch;
    u8 *base;
    u8 *pa, *pb, *pc, *pd;
    u8 neg_a, neg_c, neg_b, neg_d;
    u16 line, s_abs, c_abs;
    if (zoom < 50) zoom = 50;
    if (zoom > 200) zoom = 200;
    m7_ensure_scaled_tables(zoom);
    if (a < 0) a += 360;
    if (a < 90) { s = m7_sin_q[a]; c = m7_sin_q[90 - a]; }
    else if (a < 180) { s = m7_sin_q[180 - a]; c = -m7_sin_q[a - 90]; }
    else if (a < 270) { s = -m7_sin_q[a - 180]; c = -m7_sin_q[270 - a]; }
    else { s = -m7_sin_q[360 - a]; c = m7_sin_q[a - 270]; }
    m7_sc_s = s;
    m7_sc_c = c;
    m7_last_angle = angle;
    m7_last_zoom = zoom;
    buf = (u8)((m7_buf_pending + 1u) & 3u);
    base = m7_hdma_buf[buf][0];
    for (ch = 0; ch < 4; ch++) {
        u8 *t = &base[ch * 424];
        t[0] = M7_GROUND_ROW; t[1] = 0; t[2] = 0;
        t[3] = (u8)(0x80 | 127);
        t[4 + 127 * 2] = (u8)(0x80 | (M7_LINES - 127));
        t[4 + 127 * 2 + 1 + (M7_LINES - 127) * 2] = 0;
    }
    s7 = (int16_t)(s >> 1);
    c7 = (int16_t)(c >> 1);
    neg_a = (s7 >= 0);
    neg_c = (c7 < 0);
    neg_b = (c7 < 0);
    neg_d = (s7 < 0);
    s_abs = (u16)(s7 < 0 ? -s7 : s7);
    c_abs = (u16)(c7 < 0 ? -c7 : c7);
    pa = base + 4;
    pb = base + 424 + 4;
    pc = base + 848 + 4;
    pd = base + 1272 + 4;
    /* Hand-tuned 65816 assembly fills all 4 channels x 140 scanlines in ~7 ms! */
    (void)pa; (void)pb; (void)pc; (void)pd; (void)line;
    m7f_dst = (u16)base;
    m7f_mag = (u8)s_abs;
    m7f_neg = neg_a;
    m7f_use_tb = 0;
    m7_fill_chan_asm();

    m7f_dst = (u16)(base + 424);
    m7f_mag = (u8)c_abs;
    m7f_neg = neg_b;
    m7f_use_tb = 1;
    m7_fill_chan_asm();

    m7f_dst = (u16)(base + 848);
    m7f_mag = (u8)c_abs;
    m7f_neg = neg_c;
    m7f_use_tb = 0;
    m7_fill_chan_asm();

    m7f_dst = (u16)(base + 1272);
    m7f_mag = (u8)s_abs;
    m7f_neg = neg_d;
    m7f_use_tb = 1;
    m7_fill_chan_asm();
    m7_buf_pending = buf;
    m7_tables_ready = 1;
}

static void snes_m7_hud_hdma_update(void) {
    if (snes_hw_mode != 7) {
        snes_hdma_set(0x60, 0);
        return;
    }
    if (mode7_perspective_active()) {
        /* Lines 0..83: Mode 1 with sky BG2, HUD/overlay text BG3 and OBJ.
           Lines 84..223: Mode 7 perspective ground + OBJ. */
        snes_m7_hud_mode_table[0] = M7_GROUND_ROW;
        snes_m7_hud_mode_table[1] = 0x09; /* Mode 1, BG3 high priority */
        snes_m7_hud_mode_table[2] = 1;
        snes_m7_hud_mode_table[3] = 0x07; /* Mode 7 */
        snes_m7_hud_mode_table[4] = 0;

        snes_m7_hud_tm_table[0] = M7_GROUND_ROW;
        snes_m7_hud_tm_table[1] = 0x16;   /* BG2 sky + BG3 text + OBJ */
        snes_m7_hud_tm_table[2] = 1;
        snes_m7_hud_tm_table[3] = 0x11;   /* BG1 (Mode 7) + OBJ */
        snes_m7_hud_tm_table[4] = 0;
    } else {
        /* Lines 0..23: Mode 1 with BG3 text + OBJ; lines 24..223: Mode 7 + OBJ. */
        snes_m7_hud_mode_table[0] = 24;
        snes_m7_hud_mode_table[1] = 0x09; /* Mode 1, BG3 high priority */
        snes_m7_hud_mode_table[2] = 1;
        snes_m7_hud_mode_table[3] = 0x07; /* Mode 7 */
        snes_m7_hud_mode_table[4] = 0;

        snes_m7_hud_tm_table[0] = 24;
        snes_m7_hud_tm_table[1] = 0x14;   /* BG3 + OBJ */
        snes_m7_hud_tm_table[2] = 1;
        snes_m7_hud_tm_table[3] = 0x11;   /* BG1 (Mode 7) + OBJ */
        snes_m7_hud_tm_table[4] = 0;
    }

    /* HDMA ch 4 -> REG_BGMODE ($2105) */
    (*(vuint8 *)0x4350) = 0x00;
    (*(vuint8 *)0x4351) = 0x05;
    (*(vuint16 *)0x4352) = (u16)snes_m7_hud_mode_table;
    (*(vuint8 *)0x4354) = 0x7E;

    /* HDMA ch 5 -> REG_TM ($212C) */
    (*(vuint8 *)0x4360) = 0x00;
    (*(vuint8 *)0x4361) = 0x2C;
    (*(vuint16 *)0x4362) = (u16)snes_m7_hud_tm_table;
    (*(vuint8 *)0x4364) = 0x7E;

    snes_hdma_set(0x60, 1);
}

static void m7_update_hdma_channels(void) {
    u8 ch;
    if (!m7_tables_ready) return;
    if (m7_buf_pending != m7_buf_shown) m7_buf_shown = m7_buf_pending;
    for (ch = 0; ch < 4; ch++) {
        u16 reg = (u16)(0x4310u + (u16)ch * 0x10u);
        (*(vuint8 *)(reg + 0)) = 0x02;      /* 2 bytes to same register */
        (*(vuint8 *)(reg + 1)) = (u8)(0x1B + ch); /* M7A..M7D */
        (*(vuint8 *)(reg + 4)) = 0x7E;      /* WRAM bank */
        (*(vuint16 *)(reg + 2)) = (u16)(&m7_hdma_buf[m7_buf_shown][ch][0]);
        /* Seed the matrix registers with line 0 (HDMA takes over at row 84). */
        {
            u8 *p = &m7_hdma_buf[m7_buf_shown][ch][4];
            int16_t v = (int16_t)(p[0] | ((u16)p[1] << 8));
            if (ch == 0) snes_m7_a = v;
            else if (ch == 1) snes_m7_b = v;
            else if (ch == 2) snes_m7_c = v;
            else snes_m7_d = v;
        }
    }
    snes_hdma_set(0x1E, 1);
}

static void snes_hdma_update(void);
void maco_snes_apply_hw(void) {
    if (!snes_hw_dirty) return;
    snes_hw_dirty = 0;
    if (m7_next_valid && !m7_building) {
        m7_cam_x = m7_next_x;
        m7_cam_y = m7_next_y;
        m7_next_valid = 0;
    }
    if (snes_hdma_dirty) {
        snes_hdma_dirty = 0;
        snes_hdma_update();
    }
    if (snes_hw_mode == 7) {
        upload_mode7_background(maco_background_id);
        snes_m7_hud_hdma_update();
        if (mode7_perspective_active()) {
            if (!m7_tables_ready) m7_build_tables(m7_angle, m7_zoom);
            REG_BGMODE = 0x09; /* HUD + sky rows are Mode 1 (text/sky) */
            REG_TM = 0x16;     /* BG2 sky + BG3 text + OBJ, then HDMA -> Mode 7 */
            m7_update_hdma_channels();
        } else {
            snes_hdma_set(0x1E, 0);
            REG_BGMODE = 0x09; /* top 24 lines Mode 1 (HUD text), then HDMA -> Mode 7 */
            REG_TM = 0x14;     /* BG3 + OBJ for HUD, then HDMA -> BG1 (Mode 7) + OBJ */
        }
    } else {
        snes_hdma_set(0x1E, 0);
        snes_m7_hud_hdma_update();
        /* PPU Mode 0..7 selection */
        REG_BGMODE = (u8)((snes_hw_mode & 7) | (snes_hw_mode == 1 ? 0x08 : 0x00));
    }
    /* Mosaic block size on BG1/BG2/BG3 */
    REG_MOSAIC = (u8)((snes_hw_mosaic << 4) | 0x07);
    /* Color math (additive / subtractive / half-blend / shadow) */
    if (snes_hw_blend_mode == 0) {
        REG_CGWSEL = 0x00;
        REG_CGADSUB = 0x00;
    } else if (snes_hw_blend_mode == 2) {
        REG_CGWSEL = 0x02;
        REG_CGADSUB = 0x3F; /* add all main layers */
    } else if (snes_hw_blend_mode == 3) {
        REG_CGWSEL = 0x02;
        REG_CGADSUB = 0xBF; /* subtract all main layers */
    } else {
        REG_CGWSEL = 0x02;
        REG_CGADSUB = (u8)(snes_hw_blend_alpha < 180 ? 0x7F : 0x3F);
    }
    /* Hardware Window 1 horizontal mask */
    if (snes_hw_win_on) {
        REG_WH0 = snes_hw_win_x1;
        REG_WH1 = snes_hw_win_x2;
        REG_W12SEL = 0x22;
        REG_TMW = 0x07;
    } else {
        REG_W12SEL = 0x00;
        REG_TMW = 0x00;
    }
    /* Layer 1..3 scroll offsets */
    if (snes_hw_mode != 7) {
        REG_BG1VOFS = (u8)snes_bg_sy[0];
        REG_BG1VOFS = (u8)(snes_bg_sy[0] >> 8);
        REG_BG2HOFS = (u8)snes_bg_sx[1];
        REG_BG2HOFS = (u8)(snes_bg_sx[1] >> 8);
        REG_BG2VOFS = (u8)snes_bg_sy[1];
        REG_BG2VOFS = (u8)(snes_bg_sy[1] >> 8);
        REG_BG3HOFS = (u8)snes_bg_sx[2];
        REG_BG3HOFS = (u8)(snes_bg_sx[2] >> 8);
        REG_BG3VOFS = (u8)snes_bg_sy[2];
        REG_BG3VOFS = (u8)(snes_bg_sy[2] >> 8);
    } else {
        if (mode7_perspective_active() && m7_sky_loaded_id) {
            /* Rotate the 256px sky panorama seamlessly with camera heading. */
            u16 sky_x = (u16)(((u16)m7_angle * 64u) / 45u);
            REG_BG2HOFS = (u8)sky_x;
            REG_BG2HOFS = (u8)(sky_x >> 8);
            REG_BG2VOFS = 0;
            REG_BG2VOFS = 0;
        }
        REG_BG3HOFS = 0;
        REG_BG3HOFS = 0;
        REG_BG3VOFS = 0;
        REG_BG3VOFS = 0;
    }
    /* Mode 7 affine matrix (8.8 fixed point) */
    if (snes_hw_mode == 7) {
        int16_t mx, my, ho, vo;
        if (mode7_perspective_active()) {
            mx = (m7_world_scale == 2u) ? (int16_t)(m7_cam_x << 1) : m7_cam_x;
            my = (m7_world_scale == 2u) ? (int16_t)(m7_cam_y << 1) : m7_cam_y;
            ho = (int16_t)(mx - 128);
            vo = (int16_t)(my - (M7_HORIZON + 1));
        } else {
            mx = snes_m7_x;
            my = snes_m7_y;
            ho = (int16_t)(mx - 128);
            vo = (int16_t)(my - 112);
        }
        (*(vuint8 *)0x211A) = mode7_perspective_active() ? 0xC0 : 0x00; /* M7SEL: fill outside 128x128 with tile 0 (grass) */
        REG_BG1HOFS = (u8)ho;
        REG_BG1HOFS = (u8)(ho >> 8);
        REG_BG1VOFS = (u8)vo;
        REG_BG1VOFS = (u8)(vo >> 8);
        (*(vuint8 *)0x211B) = (u8)snes_m7_a;
        (*(vuint8 *)0x211B) = (u8)(snes_m7_a >> 8);
        (*(vuint8 *)0x211C) = (u8)snes_m7_b;
        (*(vuint8 *)0x211C) = (u8)(snes_m7_b >> 8);
        (*(vuint8 *)0x211D) = (u8)snes_m7_c;
        (*(vuint8 *)0x211D) = (u8)(snes_m7_c >> 8);
        (*(vuint8 *)0x211E) = (u8)snes_m7_d;
        (*(vuint8 *)0x211E) = (u8)(snes_m7_d >> 8);
        (*(vuint8 *)0x211F) = (u8)mx;
        (*(vuint8 *)0x211F) = (u8)(mx >> 8);
        (*(vuint8 *)0x2120) = (u8)my;
        (*(vuint8 *)0x2120) = (u8)(my >> 8);
    }
}

void maco_snes_set_video_mode(int16_t mode) {
    /* Map common VIDEO_MODE_* to native SNES PPU BGMODE 0..7 */
    switch (mode) {
        case 0: snes_hw_mode = 1; break; /* TILE -> Mode 1 */
        case 1: snes_hw_mode = 0; break; /* PARALLAX -> Mode 0 (4x 2bpp) */
        case 2: snes_hw_mode = 7; break; /* AFFINE -> Mode 7 */
        case 3: snes_hw_mode = 5; break; /* HIRES -> Mode 5 (512px) */
        case 5: snes_hw_mode = 3; break; /* 256C -> Mode 3 (8bpp BG1) */
        case 6: snes_hw_mode = 2; break; /* OFFSET_TILE -> Mode 2 */
        case 7: snes_hw_mode = 7; break; /* MODE7 -> Mode 7 */
        default: snes_hw_mode = 1; break;
    }
    snes_hw_dirty = 1;
}

void maco_snes_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer >= 4) return;
    snes_bg_sx[layer] = sx;
    snes_bg_sy[layer] = sy;
    snes_hw_dirty = 1;
}

void maco_snes_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                                int16_t angle, int16_t px, int16_t py) {
    static const int16_t sin_q[91] = {
        0,4,9,13,18,22,27,31,36,40,44,49,53,58,62,66,71,75,79,83,88,92,96,100,104,
        108,112,116,120,124,128,132,136,139,143,147,150,154,158,161,165,168,171,175,
        178,181,184,187,190,193,196,199,202,204,207,210,212,215,217,219,222,224,226,
        228,230,232,234,236,237,239,241,242,243,245,246,247,248,249,250,251,252,253,
        254,254,255,255,255,256,256,256,256
    };
    int16_t a = angle % 360;
    int16_t s, c;
    int32_t inv_sx, inv_sy;
    (void)layer;
    if (a < 0) a += 360;
    if (a < 90) { s = sin_q[a]; c = sin_q[90 - a]; }
    else if (a < 180) { s = sin_q[180 - a]; c = -sin_q[a - 90]; }
    else if (a < 270) { s = -sin_q[a - 180]; c = -sin_q[270 - a]; }
    else { s = -sin_q[360 - a]; c = sin_q[a - 270]; }
    if (snes_hw_mode == 7 && mode7_perspective_active()) {
        /* Perspective Mode 7: build the new per-scanline tables first (with
           angle and zoom), then publish camera + buffer during VBlank. */
        int16_t z = sx > 0 ? sx : 100;
        /* 2-deg step now runs silky fast thanks to 65816 m7_fill_chan_asm! */
        int16_t a_snap = (int16_t)(a & ~1);
        if (z < 50) z = 50;
        if (z > 200) z = 200;
        m7_building = 1;
        if (!m7_tables_ready || a_snap != m7_last_angle || z != m7_last_zoom)
            m7_build_tables(a_snap, z);
        m7_next_x = px;
        m7_next_y = py;
        m7_angle = a_snap; /* lock sky angle to exact ground matrix angle (zero shear) */
        m7_zoom = z;
        m7_next_valid = 1;
        m7_building = 0;
        snes_hw_dirty = 1;
        return;
    }
    inv_sx = sx > 0 ? (25600L / sx) : 256L;
    inv_sy = sy > 0 ? (25600L / sy) : 256L;
    snes_m7_a = (int16_t)((c * inv_sx) >> 8);
    snes_m7_b = (int16_t)((s * inv_sx) >> 8);
    snes_m7_c = (int16_t)((-s * inv_sy) >> 8);
    snes_m7_d = (int16_t)((c * inv_sy) >> 8);
    snes_m7_x = (px >= -32 && px <= 352) ? macondo_snes_x_scale[px + 32] : (int16_t)(px * 4 / 5);
    snes_m7_y = (py >= -32 && py <= 272) ? macondo_snes_y_scale[py + 32] : (int16_t)(py * 14 / 15);
    snes_hw_dirty = 1;
}

static u8 snes_hdma_type;
static int16_t snes_hdma_p1, snes_hdma_p2;
static u8 snes_hdma_table[64];

/* ---- Built-in 2.5D raycaster renderer (SuperFX 2 GSU-2 + C fallback) ---- */
extern int16_t maco_array_cells[];
static u16 rc_map_base;
static u16 rc_zbuf_base;
static int16_t rc_px, rc_py;
static u8 rc_flash_r, rc_flash_c;
static u8 rc_hud_uploaded;

static void rc_make_tile_solid(u8 *dst, u8 c) {
    u8 y;
    u8 p0 = (c & 1) ? 0xFF : 0x00;
    u8 p1 = (c & 2) ? 0xFF : 0x00;
    u8 p2 = (c & 4) ? 0xFF : 0x00;
    u8 p3 = (c & 8) ? 0xFF : 0x00;
    for (y = 0; y < 8; y++) {
        dst[y * 2] = p0; dst[y * 2 + 1] = p1;
        dst[16 + y * 2] = p2; dst[16 + y * 2 + 1] = p3;
    }
}

static void rc_set_px(u8 *tile, u8 x, u8 y, u8 c) {
    u8 mask = (u8)(0x80u >> x);
    if (c & 1) tile[y * 2] |= mask; else tile[y * 2] &= (u8)~mask;
    if (c & 2) tile[y * 2 + 1] |= mask; else tile[y * 2 + 1] &= (u8)~mask;
    if (c & 4) tile[16 + y * 2] |= mask; else tile[16 + y * 2] &= (u8)~mask;
    if (c & 8) tile[16 + y * 2 + 1] |= mask; else tile[16 + y * 2 + 1] &= (u8)~mask;
}

static void rc_build_wall_set(u8 *base, u8 c_main, u8 c_hi, u8 c_dk, u8 c_acc, u8 door) {
    u8 x, y;
    /* +0 body */
    rc_make_tile_solid(base + 0 * 32, c_main);
    for (y = 0; y < 8; y++) {
        rc_set_px(base + 0 * 32, 0, y, c_dk);
        rc_set_px(base + 0 * 32, 7, y, c_hi);
    }
    if (door) {
        for (x = 1; x < 7; x++) rc_set_px(base + 0 * 32, x, 3, c_acc);
        for (y = 0; y < 8; y++) rc_set_px(base + 0 * 32, 4, y, c_dk);
    } else {
        rc_set_px(base + 0 * 32, 2, 2, c_acc);
        rc_set_px(base + 0 * 32, 3, 2, c_acc);
        for (x = 2; x <= 5; x++) rc_set_px(base + 0 * 32, x, 5, c_dk);
    }
    /* +1 top trim */
    rc_make_tile_solid(base + 1 * 32, c_main);
    for (x = 0; x < 8; x++) {
        rc_set_px(base + 1 * 32, x, 0, c_dk);
        rc_set_px(base + 1 * 32, x, 1, c_hi);
    }
    for (x = 2; x <= 5; x++) rc_set_px(base + 1 * 32, x, 2, c_acc);
    for (y = 2; y < 8; y++) {
        rc_set_px(base + 1 * 32, 0, y, c_dk);
        rc_set_px(base + 1 * 32, 7, y, c_hi);
    }
    /* +2 bottom trim */
    rc_make_tile_solid(base + 2 * 32, c_main);
    for (x = 0; x < 8; x++) {
        rc_set_px(base + 2 * 32, x, 5, c_hi);
        rc_set_px(base + 2 * 32, x, 6, c_dk);
        rc_set_px(base + 2 * 32, x, 7, c_dk);
    }
    for (y = 0; y < 5; y++) {
        rc_set_px(base + 2 * 32, 0, y, c_dk);
        rc_set_px(base + 2 * 32, 7, y, c_hi);
    }
    /* +3 unused copy of body */
    memcpy(base + 3 * 32, base + 0 * 32, 32);
}

#define RGB555(r,g,b) ((u16)(((r)>>3)|(((g)>>3)<<5)|(((b)>>3)<<10)))

static void rc_setup_gpu(void) {
    static u8 tiles[32 * 32];
    static u16 pals[6][16];
    static u16 hud_rows[32 * 4];
    u8 x, i;
    memset(tiles, 0, sizeof(tiles));
    memset(pals, 0, sizeof(pals));

    /* Palette 6: crisp Blake Stone-style neutral ceiling, dark charcoal floor, HUD */
    pals[5][0] = RGB555(12, 16, 24);
    pals[5][1] = RGB555(28, 32, 42);   /* ceil far */
    pals[5][2] = RGB555(44, 48, 60);   /* ceil mid */
    pals[5][3] = RGB555(60, 64, 78);   /* ceil near */
    pals[5][4] = RGB555(180, 232, 248);/* ceiling saucer light */
    pals[5][5] = RGB555(24, 28, 36);   /* floor far A */
    pals[5][6] = RGB555(36, 40, 50);   /* floor far B */
    pals[5][7] = RGB555(38, 42, 52);   /* floor near A */
    pals[5][8] = RGB555(54, 60, 72);   /* floor near B */
    pals[5][9] = RGB555(12, 16, 26);   /* HUD dark bg */
    pals[5][10] = RGB555(235, 185, 45);/* HUD gold border */

    /* Palette 1: Cool Silver Titanium (wall 1) — bright X vs ~76% shaded Y */
    pals[0][1] = RGB555(168, 174, 182); pals[0][2] = RGB555(218, 224, 232);
    pals[0][3] = RGB555(84, 90, 100);   pals[0][4] = RGB555(160, 156, 56);
    pals[0][5] = RGB555(124, 130, 138); pals[0][6] = RGB555(164, 170, 178);
    pals[0][7] = RGB555(62, 66, 74);    pals[0][8] = RGB555(118, 114, 42);

    /* Palette 2: Operations Ribbed Silver / Cyan Glass (wall 2) */
    pals[1][1] = RGB555(142, 148, 158); pals[1][2] = RGB555(204, 210, 218);
    pals[1][3] = RGB555(56, 62, 72);    pals[1][4] = RGB555(64, 208, 224);
    pals[1][5] = RGB555(104, 110, 118); pals[1][6] = RGB555(152, 158, 166);
    pals[1][7] = RGB555(40, 46, 54);    pals[1][8] = RGB555(48, 156, 168);

    /* Palette 3: Bio-Lab Teal/Glass (wall 3) */
    pals[2][1] = RGB555(48, 122, 126); pals[2][2] = RGB555(92, 192, 194);
    pals[2][3] = RGB555(26, 52, 62);   pals[2][4] = RGB555(108, 248, 224);
    pals[2][5] = RGB555(30, 80, 86);   pals[2][6] = RGB555(60, 128, 132);
    pals[2][7] = RGB555(16, 34, 40);   pals[2][8] = RGB555(64, 168, 152);

    /* Palette 4: Alien Gold Vault & Gold Door (wall 4, 6) */
    pals[3][1] = RGB555(142, 102, 46); pals[3][2] = RGB555(232, 184, 64);
    pals[3][3] = RGB555(62, 40, 22);   pals[3][4] = RGB555(252, 228, 112);
    pals[3][5] = RGB555(96, 68, 30);   pals[3][6] = RGB555(162, 124, 42);
    pals[3][7] = RGB555(40, 26, 14);   pals[3][8] = RGB555(184, 162, 74);

    /* Palette 5: Exit Blast Door (wall 5) */
    pals[4][1] = RGB555(68, 136, 92);  pals[4][2] = RGB555(120, 220, 140);
    pals[4][3] = RGB555(26, 48, 36);   pals[4][4] = RGB555(112, 252, 160);
    pals[4][5] = RGB555(44, 92, 62);   pals[4][6] = RGB555(80, 152, 96);
    pals[4][7] = RGB555(16, 30, 22);   pals[4][8] = RGB555(72, 176, 108);

    /* Ceiling tiles 0..2 (sleek dark panels, subtle horizon rib) */
    rc_make_tile_solid(tiles + 0 * 32, 1);
    rc_make_tile_solid(tiles + 1 * 32, 2);
    for (x = 0; x < 8; x++) rc_set_px(tiles + 1 * 32, x, 7, 1);
    rc_make_tile_solid(tiles + 2 * 32, 3);
    for (x = 2; x <= 5; x++) rc_set_px(tiles + 2 * 32, x, 2, 4);
    /* Floor tiles 3..6 */
    rc_make_tile_solid(tiles + 3 * 32, 5);
    rc_make_tile_solid(tiles + 4 * 32, 6);
    rc_make_tile_solid(tiles + 5 * 32, 7);
    rc_make_tile_solid(tiles + 6 * 32, 8);
    /* HUD tiles 7 (dark fill), 8 (gold top border) */
    rc_make_tile_solid(tiles + 7 * 32, 9);
    rc_make_tile_solid(tiles + 8 * 32, 9);
    for (x = 0; x < 8; x++) rc_set_px(tiles + 8 * 32, x, 0, 10);

    /* Wall tiles: 0x10..0x13 (bright), 0x14..0x17 (dark), 0x18..0x1F (door) */
    rc_build_wall_set(tiles + 16 * 32, 1, 2, 3, 4, 0);
    rc_build_wall_set(tiles + 20 * 32, 5, 6, 7, 8, 0);
    rc_build_wall_set(tiles + 24 * 32, 1, 2, 3, 4, 1);
    rc_build_wall_set(tiles + 28 * 32, 5, 6, 7, 8, 1);

    blanked = 1;
    REG_INIDISP = 0x80;
    dmaCopyVram(tiles, VRAM_LEVEL_GFX, sizeof(tiles));
    dmaCopyCGram((u8 *)pals, 16, sizeof(pals));
    dmaCopyCGram((u8 *)text_palette, 0, sizeof(text_palette));
    /* Pre-fill bottom HUD rows 24..27 in BG1 map */
    for (i = 0; i < 32; i++) {
        hud_rows[i] = 0x1808;
        hud_rows[32 + i] = 0x1807;
        hud_rows[64 + i] = 0x1807;
        hud_rows[96 + i] = 0x1807;
    }
    dmaCopyVram((u8 *)hud_rows, VRAM_LEVEL_MAP + 24 * 32, sizeof(hud_rows));
    bgSetDisable(1);
    background_enabled = 0;
    bgSetEnable(0);
    level_enabled = 1;
    REG_INIDISP = (u8)(fade_pos >> 8);
    blanked = 0;
    rc_hud_uploaded = 1;
    maco_sfx_rc_init();
}

#if !MACO_SNES_SUPERFX
static const int8_t rc_fb_sin_q[65] = {
    0, 1, 2, 2, 3, 4, 5, 5, 6, 7, 8, 9, 9, 10, 11, 12,
    12, 13, 14, 14, 15, 16, 17, 17, 18, 18, 19, 20, 20, 21, 21, 22,
    23, 23, 24, 24, 25, 25, 26, 26, 26, 27, 27, 28, 28, 28, 29, 29,
    29, 30, 30, 30, 31, 31, 31, 31, 31, 32, 32, 32, 32, 32, 32, 32, 32
};
static const int8_t rc_fb_ray_off[32] = {
    -23, -22, -20, -19, -17, -16, -14, -13, -11, -10, -8, -7, -5, -4, -2, -1,
      1,   2,   4,   5,   7,   8,  10,  11,  13,  14, 16, 17, 19, 20, 22, 23
};
static const u8 rc_fb_ray_cos[32] = {
    216, 219, 226, 229, 234, 237, 241, 243, 247, 249, 251, 252, 254, 255, 255, 255,
    255, 255, 255, 254, 252, 251, 249, 247, 243, 241, 237, 234, 229, 226, 219, 216
};
static const u16 rc_fb_wall_attr[8] = {
    0x0410, 0x0410, 0x0810, 0x0C10, 0x1010, 0x1410, 0x1018, 0x0410
};
static int8_t rc_fb_sin(u8 a) {
    if (a < 64) return rc_fb_sin_q[a];
    if (a < 128) return rc_fb_sin_q[128 - a];
    if (a < 192) return (int8_t)(-rc_fb_sin_q[a - 128]);
    return (int8_t)(-rc_fb_sin_q[256 - a]);
}
static void rc_render_c_fallback(int16_t px_m, int16_t py_m, int16_t ang_deg) {
    /* Exact sub-pixel DDA with camera-plane projection (zero fisheye, crisp 90 deg corners) */
    u8 col, row, wt, shade, side, top_r, bot_r, perp, hpx, a256;
    int16_t a = ang_deg % 360;
    int16_t dir_x, dir_y, plane_x, plane_y;
    u16 px256, py256, wbody, t;
    if (a < 0) a += 360;
    a256 = (u8)(((u32)a * 256u) / 360u);
    px256 = (u16)(((int32_t)px_m * 256L) / 100L);
    py256 = (u16)(((int32_t)py_m * 256L) / 100L);
    dir_x = (int16_t)rc_fb_sin((u8)(a256 + 64)) << 3; /* -256..+256 */
    dir_y = (int16_t)rc_fb_sin(a256) << 3;
    /* FOV plane = 0.66 => 169/256 */
    plane_x = (int16_t)(((int32_t)(-dir_y) * 169L) >> 8);
    plane_y = (int16_t)(((int32_t)( dir_x) * 169L) >> 8);

    for (col = 0; col < 32; col++) {
        int16_t cam_x = (int16_t)((((int16_t)col * 2 - 31) * 256) / 32); /* -248..+248 */
        int16_t rdx = (int16_t)(dir_x + (int16_t)(((int32_t)plane_x * cam_x) >> 8));
        int16_t rdy = (int16_t)(dir_y + (int16_t)(((int32_t)plane_y * cam_x) >> 8));
        int16_t abs_x = rdx < 0 ? (int16_t)(-rdx) : rdx;
        int16_t abs_y = rdy < 0 ? (int16_t)(-rdy) : rdy;
        u16 delta_x = abs_x < 2 ? 0x7FFFu : (u16)(65536UL / (u16)abs_x);
        u16 delta_y = abs_y < 2 ? 0x7FFFu : (u16)(65536UL / (u16)abs_y);
        int8_t mx = (int8_t)(px256 >> 8);
        int8_t my = (int8_t)(py256 >> 8);
        int8_t sx_step, sy_step;
        u32 side_x, side_y, dist_fp;
        u16 frac_x = (u16)(px256 & 255u);
        u16 frac_y = (u16)(py256 & 255u);
        u8 step;

        if (rdx < 0) {
            sx_step = -1;
            side_x = ((u32)frac_x * (u32)delta_x) >> 8;
        } else {
            sx_step = 1;
            side_x = ((u32)(256u - frac_x) * (u32)delta_x) >> 8;
        }
        if (rdy < 0) {
            sy_step = -1;
            side_y = ((u32)frac_y * (u32)delta_y) >> 8;
        } else {
            sy_step = 1;
            side_y = ((u32)(256u - frac_y) * (u32)delta_y) >> 8;
        }

        wt = 0; side = 0;
        for (step = 0; step < 32; step++) {
            if (side_x < side_y) {
                side_x += delta_x;
                mx = (int8_t)(mx + sx_step);
                side = 0;
            } else {
                side_y += delta_y;
                my = (int8_t)(my + sy_step);
                side = 1;
            }
            if (mx < 0 || mx >= 16 || my < 0 || my >= 16) {
                wt = 1;
                break;
            }
            wt = (u8)(maco_array_cells[rc_map_base + (((u8)my) << 4) + (u8)mx] & 7);
            if (wt) break;
        }
        if (!wt) wt = 1;
        dist_fp = (side == 0) ? (side_x - delta_x) : (side_y - delta_y);
        /* Convert 1/256 tile units -> 1/16 tile units matching SuperFX zbuf/half_px */
        perp = (u8)(dist_fp >> 4 > 127u ? 127u : (dist_fp >> 4));
        if (perp < 1) perp = 1;
        maco_array_cells[rc_zbuf_base + col] = (int16_t)(((u32)dist_fp * 100u) >> 8);
        shade = side ? 4 : 0; /* Y faces ~75% darker for crisp 90 deg corners */
        wbody = (u16)(rc_fb_wall_attr[wt & 7] + shade);
        hpx = (perp < 4) ? 96 : (u8)(1760u / perp > 96u ? 96u : (1760u / perp < 6u ? 6u : 1760u / perp));
        top_r = (u8)((96 - hpx) >> 3);
        bot_r = (u8)((95 + hpx) >> 3);
        for (row = 0; row < 24; row++) {
            if (row < top_r) t = (u16)(0x1800 + (row >> 2));
            else if (row > bot_r) t = (u16)(0x1803 + ((row ^ col) & 1) + (row >= 18 ? 2 : 0));
            else {
                t = wbody;
                if (row == top_r) t++;
                else if (row == bot_r) t += 2;
            }
            rc_wram_map[(u16)row * 32u + col] = t;
        }
    }
}
#endif

static void rc_render_frame(int16_t ang_deg) {
    if (!rc_active) return;
    if (!rc_hud_uploaded) rc_setup_gpu();
#if MACO_SNES_SUPERFX
    if (maco_sfx_available()) {
        maco_sfx_rc_render(rc_px, rc_py, ang_deg,
                           &maco_array_cells[rc_map_base],
                           &maco_array_cells[rc_zbuf_base]);
        rc_map_dirty = 1;
        return;
    }
#else
    rc_render_c_fallback(rc_px, rc_py, ang_deg);
    rc_map_dirty = 1;
#endif
}

static void snes_hdma_update(void) {
    u8 i;
    if (snes_hdma_type == 0) {
        snes_hdma_set(0x80, 0);
        return;
    }
    if (snes_hdma_type == 1) {
        /* FX_RASTER_WAVE: 16 horizontal bands modulating BG1HOFS ($210D) */
        static const int8_t wave[8] = {0, 3, 5, 3, 0, -3, -5, -3};
        u8 off = 0;
        int16_t amp = snes_hdma_p2 > 0 ? snes_hdma_p2 : 1;
        for (i = 0; i < 14; i++) {
            int16_t val = (int16_t)(snes_hdma_p1 + (wave[(i + (u8)(snes_hdma_p1 >> 2)) & 7] * amp) / 4);
            snes_hdma_table[off++] = 16;
            snes_hdma_table[off++] = (u8)(val & 0xFF);
            snes_hdma_table[off++] = (u8)((val >> 8) & 0xFF);
        }
        snes_hdma_table[off] = 0;
        (*(vuint8 *)0x4370) = 0x02; /* 2 bytes, write twice to 1 register */
        (*(vuint8 *)0x4371) = 0x0D; /* BG1HOFS ($210D) */
    } else if (snes_hdma_type == 2) {
        /* FX_MODE7_ROAD: keep M7A..M7D coherent during rotating Mode 7 so the
         * affine matrix isn't torn by overwriting M7A alone mid-rotation. */
        snes_hdma_set(0x80, 0);
        return;
    } else if (snes_hdma_type == 3) {
        /* FX_SKY_GRADIENT: 4 horizontal color bands on COLDATA ($2132) via HDMA ch 6 */
        u8 base = (u8)((snes_hdma_p1 & 15) + 4);
        snes_hdma_table[0] = 56;  snes_hdma_table[1] = (u8)(0xE0 | (base > 31 ? 31 : base));
        snes_hdma_table[2] = 56;  snes_hdma_table[3] = (u8)(0xE0 | ((base + 6) > 31 ? 31 : (base + 6)));
        snes_hdma_table[4] = 56;  snes_hdma_table[5] = (u8)(0xE0 | ((base + 12) > 31 ? 31 : (base + 12)));
        snes_hdma_table[6] = 56;  snes_hdma_table[7] = (u8)(0xE0 | ((base + 18) > 31 ? 31 : (base + 18)));
        snes_hdma_table[8] = 0;
        (*(vuint8 *)0x4370) = 0x00; /* 1 byte, 1 reg write */
        (*(vuint8 *)0x4371) = 0x32; /* COLDATA ($2132) */
    } else if (snes_hdma_type == 4) {
        /* FX_SPLIT_SCROLL: fixed top HUD band, scrolled playfield below */
        u8 split = (u8)(snes_hdma_p2 > 0 && snes_hdma_p2 < 200 ? snes_hdma_p2 : 32);
        snes_hdma_table[0] = split;
        snes_hdma_table[1] = 0;
        snes_hdma_table[2] = 0;
        snes_hdma_table[3] = (u8)(224 - split);
        snes_hdma_table[4] = (u8)(snes_hdma_p1 & 0xFF);
        snes_hdma_table[5] = (u8)((snes_hdma_p1 >> 8) & 0xFF);
        snes_hdma_table[6] = 0;
        (*(vuint8 *)0x4370) = 0x02; /* 2 bytes, write twice to 1 register */
        (*(vuint8 *)0x4371) = 0x0D; /* BG1HOFS ($210D) */
    } else {
        snes_hdma_set(0x80, 0);
        return;
    }
    (*(vuint16 *)0x4372) = (u16)snes_hdma_table;
    (*(vuint8 *)0x4374) = 0x7E;
    snes_hdma_set(0x80, 1);
}

void maco_snes_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    if (type == 5) {
        rc_map_base = (u16)p1;
        rc_zbuf_base = (u16)p2;
        rc_active = 1;
        rc_setup_gpu();
        return;
    }
    if (type == 6) {
        rc_px = p1;
        rc_py = p2;
        return;
    }
    if (type == 7) {
        rc_render_frame(p1);
        return;
    }
    if (type == 8) {
        rc_flash_r = (u8)(p1 > 0 ? p1 : 0);
        rc_flash_c = (u8)(p2 > 0 ? p2 : 0);
        if (rc_flash_r) {
            REG_COLDATA = (u8)(0xE0 | 0);
            REG_COLDATA = (u8)(0x20 | (rc_flash_r > 15 ? 15 : rc_flash_r));
            REG_CGWSEL = 0x00;
            REG_CGADSUB = 0x31; /* add fixed red to BG1 + OBJ */
        } else if (rc_flash_c) {
            REG_COLDATA = (u8)(0xE0 | 0);
            REG_COLDATA = (u8)(0xC0 | (rc_flash_c > 12 ? 12 : rc_flash_c));
            REG_CGWSEL = 0x00;
            REG_CGADSUB = 0x31; /* add fixed cyan to BG1 + OBJ */
        } else {
            REG_COLDATA = 0xE0;
            REG_CGWSEL = 0x00;
            REG_CGADSUB = 0x00;
        }
        return;
    }
    snes_hdma_type = type;
    snes_hdma_p1 = p1;
    snes_hdma_p2 = p2;
    snes_hdma_dirty = 1;
    snes_hw_dirty = 1;
}

void maco_snes_set_blend(uint8_t mode, uint8_t alpha) {
    snes_hw_blend_mode = mode;
    snes_hw_blend_alpha = alpha;
    snes_hw_dirty = 1;
}

void maco_snes_set_mosaic(uint8_t level) {
    snes_hw_mosaic = level > 15 ? 15 : level;
    snes_hw_dirty = 1;
}

void maco_snes_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)y1; (void)y2;
    if (x2 > x1) {
        snes_hw_win_on = 1;
        snes_hw_win_x1 = (u8)(x1 < 0 ? 0 : x1 > 255 ? 255 : x1);
        snes_hw_win_x2 = (u8)(x2 < 0 ? 0 : x2 > 255 ? 255 : x2);
    } else {
        snes_hw_win_on = 0;
    }
    snes_hw_dirty = 1;
}

/* Uninitialized statics live in SNES WRAM, which the PVSnesLib startup does
 * not clear (snes9x/real WRAM powers up with arbitrary values).  Seed every
 * hardware-capability field explicitly before the first vblank applies them. */
static void snes_hw_init(void) {
    u8 i;
    snes_hw_mode = 1;
    for (i = 0; i < 4; i++) { snes_bg_sx[i] = 0; snes_bg_sy[i] = 0; }
    snes_hw_mosaic = 0;
    snes_hw_blend_mode = 0;
    snes_hw_blend_alpha = 255;
    snes_hw_win_on = 0;
    snes_hw_win_x1 = 0;
    snes_hw_win_x2 = 0;
    snes_m7_a = 256; snes_m7_b = 0; snes_m7_c = 0; snes_m7_d = 256;
    snes_m7_x = 128; snes_m7_y = 112;
    m7_buf_shown = 0;
    m7_buf_pending = 0;
    m7_tables_ready = 0;
    m7_cam_x = 0; m7_cam_y = 0; m7_angle = 0; m7_zoom = 100;
    m7_next_x = 0; m7_next_y = 0; m7_next_valid = 0;
    m7_building = 0;
    m7_last_angle = 0; m7_last_zoom = 100;
    m7_scaled_zoom = -1; m7_scaled_world = 0;
    m7_sc_s = 0; m7_sc_c = 0;
    m7_sky_loaded_id = 0xFF;
    snes_hdma_type = 0;
    snes_hdma_dirty = 0;
    snes_hdma_mask = 0;
    snes_hdma_p1 = 0;
    snes_hdma_p2 = 0;
    snes_hw_dirty = 0;
    rc_active = 0;
    rc_map_dirty = 0;
    rc_map_base = 0;
    rc_zbuf_base = 256;
    rc_px = 250;
    rc_py = 250;
    rc_flash_r = 0;
    rc_flash_c = 0;
    rc_hud_uploaded = 0;
}

void maco_snes_set_reverb(uint8_t depth) {
    u8 d = (u8)(depth >> 1); /* scale 0..255 -> 0..127 */
    if (!audio_ready) return;
    APU1 = 0x7E;
    APU2 = d;
    APU3 = 0;
    spc_seq++;
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
}

void maco_snes_set_audio_pan(int16_t handle, int16_t pan) {
    int16_t p = pan < -100 ? -100 : pan > 100 ? 100 : pan;
    u8 vl = (u8)((100 - p) * 127 / 200);
    u8 vr = (u8)((100 + p) * 127 / 200);
    (void)handle;
    if (!audio_ready) return;
    APU1 = 0x7D;
    APU2 = vl;
    APU3 = vr;
    spc_seq++;
    if (!spc_seq) spc_seq = 1;
    APU0 = spc_seq;
}

int main(void) {
    maco_run();
    return 0;
}
