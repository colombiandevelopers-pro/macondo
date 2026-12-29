/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native GBA: hardware tile scroll, independent HUD BG and shadow OAM.
 * Script events are compiled ahead of time; no VM or fixed game logic. */
#include <tonc.h>
#include <string.h>
#include "maco_rt.h"
#include "maco_assets.h"

static OBJ_ATTR objects[128];
static OBJ_AFFINE *const gba_aff = (OBJ_AFFINE *)objects;
static uint8_t gba_aff_next;
static uint8_t object_count, oam_used;
static uint16_t keys, pressed, previous;
static uint8_t pal_dirty = 1, hud_dirty = 1, hud_had_text;
static uint8_t loaded_level = 255;
static int16_t loaded_col;
static uint8_t fade_level = 8, fade_target = 8;
static uint16_t fade_delay, fade_left;
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint16_t hud[32 * 32];
#ifdef MACO_GBA_LEVEL_TILESETS
static uint8_t loaded_tile_level = 255;
static void gba_load_level_tiles(uint8_t level) {
    if (level >= MACO_GBA_LEVEL_COUNT || level == loaded_tile_level) return;
    dma_cpy(&tile_mem[0][0], maco_level_tiles[level], maco_level_tile_bytes[level] / 2, 3, DMA_CPY16);
    loaded_tile_level = level;
    pal_dirty = 1;
}
#endif
#if MACO_SCRIPT_MAP || MACO_MAP_OVERLAY
/* Up to 255 16px cells = 510 8px columns for streamed wide maps. */
static uint8_t map_dirty[64];
static void map_dirty_set(uint8_t col) {
    if (col < 512) map_dirty[col >> 3] |= (uint8_t)(1u << (col & 7));
}
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    (void)ty;
    map_dirty_set((uint8_t)(tx * 2));
    map_dirty_set((uint8_t)(tx * 2 + 1));
}
void plat_map_dirty_all(void) {
    for (uint8_t i = 0; i < sizeof(map_dirty); i++) map_dirty[i] = 0xFF;
    loaded_level = 255;
}
#endif
#if MACO_MAP_OVERLAY
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty) {
    if (tx >= 40 || ty >= 15) return 0;
#ifdef MACO_GBA_LEVEL_TILESETS
    return maco_level_cells[maco_platform_level < MACO_GBA_LEVEL_COUNT ? maco_platform_level : 0][ty * 40 + tx];
#else
    return maco_maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0][ty * 40 + tx];
#endif
}
#endif

static void tone(uint8_t channel, uint16_t period) {
    volatile uint16_t *reg = (volatile uint16_t *)(channel ? 0x04000068 : 0x04000060);
    if (channel) {
        reg[0] = period ? 0xA080 : 0;
        reg[2] = 0x8000 | period;
    } else {
        reg[0] = 0;
        reg[1] = period ? 0x7080 : 0;
        reg[2] = 0x8000 | period;
    }
}
void maco_play_music(uint8_t id) {
    if (id != MACO_MUSIC_ID || music_on) return;
    music_on = 1; music_pos = 0; music_left = maco_music_frames[0];
    tone(0, maco_music_period[0]);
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
void maco_fade(uint8_t in, uint16_t frames) {
    fade_target = in ? 8 : 0;
    if (in) fade_level = 0;
    fade_delay = (frames + 7) / 8;
    fade_left = 1;
    if (!frames) fade_level = fade_target;
    pal_dirty = 1;
}
void plat_init(void) {
    REG_DISPCNT = DCNT_BLANK;
#ifdef MACO_GBA_LEVEL_TILESETS
    gba_load_level_tiles(0);
#else
    dma_cpy(&tile_mem[0][0], maco_bg_tiles, sizeof(maco_bg_tiles) / 2, 3, DMA_CPY16);
#endif
    dma_cpy(&tile_mem[4][0], maco_sprite_tiles, sizeof(maco_sprite_tiles) / 2, 3, DMA_CPY16);
    memset16(&se_mem[28][0], 0, 1024);
    memset16(&se_mem[29][0], 0, 1024);
    memset16(&se_mem[30][0], 0, 1024);
    REG_BG0CNT = BG_CBB(0) | BG_SBB(28) | BG_REG_64x32 | BG_PRIO(2);
    REG_BG1CNT = BG_CBB(0) | BG_SBB(30) | BG_PRIO(0);
    REG_BG0VOFS = MACO_CAM_Y;
    REG_SOUNDCNT_X = 0x80;
    REG_SOUNDCNT_L = 0x3377;
    REG_SOUNDCNT_H = 2;
    REG_DISPCNT = DCNT_MODE0 | DCNT_BG0 | DCNT_BG1 | DCNT_OBJ | DCNT_OBJ_1D;
    for (unsigned i = 0; i < 128; ++i) objects[i].attr0 = ATTR0_HIDE;
    oam_used = 128;
    pal_dirty = 1;
    hud_dirty = 1;
    hud_had_text = 0;
}
static inline uint16_t gba_map_w(uint8_t level) {
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) return maco_script_map_w;
#endif
#ifdef MACO_WIDE_MAPS
    return maco_map_widths[level < MACO_MAP_COUNT ? level : 0];
#else
    (void)level;
    return 40;
#endif
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    uint16_t w = gba_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        int cell = (y >> 4) * (int)w + (x >> 4);
        if (maco_script_map_solid[cell] != 0xFF) return maco_script_map_solid[cell];
        return maco_meta_solid[maco_script_map_cells[cell]];
    }
#endif
#ifdef MACO_GBA_LEVEL_TILESETS
    if (level >= MACO_GBA_LEVEL_COUNT) level = 0;
    return maco_level_meta_solid[level][maco_level_cells[level][(y >> 4) * (int)w + (x >> 4)]];
#else
    if (level >= MACO_MAP_COUNT) level = 0;
    return maco_meta_solid[maco_maps[level][(y >> 4) * (int)w + (x >> 4)]];
#endif
}
void plat_begin_frame(void) {
    for (unsigned i = 0; i < object_count; ++i) objects[i].attr0 = ATTR0_HIDE;
    object_count = 0;
    gba_aff_next = 0;
    if (hud_had_text) {
        memset(hud, 0, sizeof(hud));
        hud_had_text = 0;
        hud_dirty = 1;
    }
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (graph > MACO_SPRITE_ID_MAX || maco_sprite_slot[graph] == 255 || object_count == 128) return;
    x -= 8; y -= 8;
    if (x <= -16 || x >= MACO_VIEW_W || y <= -16 || y >= MACO_VIEW_H) return;
    OBJ_ATTR *o = &objects[object_count++];
    o->attr0 = (y & 255) | ATTR0_SQUARE;
    o->attr1 = (x & 511) | ATTR1_SIZE_16 | (flip ? ATTR1_HFLIP : 0);
    o->attr2 = maco_sprite_base[maco_sprite_slot[graph]] | ATTR2_PRIO(1);
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    int col = x / 8, row = y / 8;
    if (!text || y < 0 || row >= 20) return;
    hud_had_text = 1;
    hud_dirty = 1;
    while (*text && col < 30) {
        unsigned char c = *text++;
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c < 32 || c > 95) c = '?';
        if (col >= 0) hud[row * 32 + col] = MACO_FONT_BASE + c - 32;
        col++;
    }
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buf[7]; unsigned n = 6; uint16_t v = value < 0 ? -(uint16_t)value : value;
    buf[n] = 0;
    do { buf[--n] = '0' + v % 10; v /= 10; } while (v);
    if (value < 0) buf[--n] = '-';
    maco_draw_text(buf + n, x, y);
}
static void column(int wc, uint8_t level) {
    unsigned col = (unsigned)wc & 63;
    uint16_t w = gba_map_w(level);
    int max_wc = (int)(w << 1);
    volatile uint16_t *nt = &se_mem[28 + (col >> 5)][col & 31];
    for (unsigned row = 0; row < 32; row++) {
        uint16_t tile = 0;
        if (level != 255 && wc >= 0 && wc < max_wc && row >= MACO_CAM_Y / 8 + 2 && row < 30) {
            unsigned meta;
#if MACO_SCRIPT_MAP
            if (maco_script_map_active)
                meta = maco_script_map_cells[(row >> 1) * (unsigned)w + (wc >> 1)];
            else
#endif
#if MACO_MAP_OVERLAY
                meta = (unsigned)maco_map_get((int16_t)(wc >> 1), (int16_t)(row >> 1));
#else
#ifdef MACO_GBA_LEVEL_TILESETS
                meta = maco_level_cells[level < MACO_GBA_LEVEL_COUNT ? level : 0][(row >> 1) * (unsigned)w + (wc >> 1)];
#else
                meta = maco_maps[level < MACO_MAP_COUNT ? level : 0][(row >> 1) * (unsigned)w + (wc >> 1)];
#endif
#endif
#ifdef MACO_GBA_LEVEL_TILESETS
            tile = maco_level_meta_tile[level < MACO_GBA_LEVEL_COUNT ? level : 0][meta * 4 + (row & 1) * 2 + (wc & 1)];
#else
            tile = maco_meta_tile[meta * 4 + (row & 1) * 2 + (wc & 1)];
#endif
        }
        nt[row * 32] = tile;
    }
}
void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    uint8_t level = tiled ? maco_platform_level : 255;
    if (!tiled) scroll_x = 0;
    /* Let the core camera and actor clamps use the real map width. */
    if (level != 255) maco_world_width = (int16_t)(gba_map_w(level) << 4);
    int first = scroll_x >> 3;
    while (REG_VCOUNT >= 160) {}
    while (REG_VCOUNT < 160) {}
#ifdef MACO_GBA_LEVEL_TILESETS
    if (level != 255) gba_load_level_tiles(level);
#endif
    if (level != loaded_level || first > loaded_col + 1 || first < loaded_col - 1) {
        for (int i = 0; i < 31; i++) column(first + i, level);
    } else if (first > loaded_col) column(first + 30, level);
    else if (first < loaded_col) column(first, level);
    loaded_level = level; loaded_col = first;
#if MACO_SCRIPT_MAP || MACO_MAP_OVERLAY
    {
        unsigned dirty_cols = level != 255 ? (unsigned)gba_map_w(level) * 2u : 80u;
        if (dirty_cols > 512u) dirty_cols = 512u;
        for (unsigned c = 0; c < dirty_cols; c++) {
            uint8_t mask = (uint8_t)(1u << (c & 7));
            if (!(map_dirty[c >> 3] & mask)) continue;
            if (level != 255 && c >= (unsigned)first && c < (unsigned)first + 31)
                column((int)c, level);
            map_dirty[c >> 3] &= (uint8_t)~mask;
        }
    }
#endif
    REG_BG0HOFS = scroll_x;
    if (hud_dirty) {
        dma_cpy(&se_mem[30][0], hud, 640, 3, DMA_CPY16);
        hud_dirty = 0;
    }
    {
        unsigned copy_count = object_count > oam_used ? object_count : oam_used;
        if (copy_count) oam_copy(oam_mem, objects, copy_count);
        oam_used = object_count;
    }
    if (fade_left && !--fade_left) {
        if (fade_level < fade_target) fade_level++;
        else if (fade_level > fade_target) fade_level--;
        fade_left = fade_level == fade_target ? 0 : fade_delay;
        pal_dirty = 1;
    }
    if (pal_dirty) {
#ifdef MACO_GBA_LEVEL_TILESETS
        {
            uint8_t pl = loaded_tile_level < MACO_GBA_LEVEL_COUNT ? loaded_tile_level : 0;
            dma_cpy(pal_bg_mem, maco_level_bg_fade[pl] + fade_level * MACO_BG_FADE_STRIDE, MACO_BG_FADE_STRIDE, 3, DMA_CPY16);
        }
#else
        dma_cpy(pal_bg_mem, maco_bg_fade + fade_level * MACO_BG_FADE_STRIDE, MACO_BG_FADE_STRIDE, 3, DMA_CPY16);
#endif
        dma_cpy(pal_obj_mem, maco_spr_fade + fade_level * MACO_SPR_FADE_STRIDE, MACO_SPR_FADE_STRIDE, 3, DMA_CPY16);
        pal_dirty = 0;
    }
    audio_tick();
    unsigned input = ~REG_KEYINPUT;
    previous = keys; keys = 0;
    if (input & KEY_LEFT) keys |= 1;
    if (input & KEY_RIGHT) keys |= 2;
    if (input & KEY_UP) keys |= 4;
    if (input & KEY_DOWN) keys |= 8;
    /* Standard action layout: A = FIRE (jump/action), B = ESC
       (fire/aim/secondary), Start = ENTER.  Select is kept as an ESC alias
       for older GBA scripts. */
    if (input & KEY_A) keys |= 1u << 4;
    if (input & KEY_B) keys |= 1u << 5;
    if (input & KEY_START) keys |= 1u << 6;
    if (input & KEY_SELECT) keys |= (uint16_t)((1u << 7) | (1u << 5));
    if (input & KEY_L) keys |= 1u << 10;
    if (input & KEY_R) keys |= 1u << 11;
    pressed = (uint16_t)(keys & (uint16_t)~previous);
}
void plat_clear_scene(void) {}
uint8_t maco_key_down(uint8_t key) { return key < 12 && (keys & (1u << key)) != 0; }
uint8_t maco_key_pressed(uint8_t key) { return key < 12 && (pressed & (1u << key)) != 0; }
/* SRAM save values, with a per-game namespace generated by the build driver. */
void maco_save_var(uint8_t id, int16_t *value) {
    volatile uint8_t *ram = (volatile uint8_t *)0x0E000000;
    unsigned match = 1;
    for (unsigned i = 0; i < 4; ++i) if (ram[i] != ((MACO_SAVE_ID >> (i * 8)) & 255)) match = 0;
    if (!match) {
        for (unsigned i = 0; i < 64; ++i) ram[6 + i * 3] = 0;
        for (unsigned i = 0; i < 4; ++i) ram[i] = (MACO_SAVE_ID >> (i * 8)) & 255;
    }
    ram[4 + id * 3] = (uint16_t)*value & 255;
    ram[5 + id * 3] = (uint16_t)*value >> 8;
    ram[6 + id * 3] = 0xA5;
}
void maco_restore_var(uint8_t id, int16_t *value) {
    volatile uint8_t *ram = (volatile uint8_t *)0x0E000000;
    for (unsigned i = 0; i < 4; ++i) if (ram[i] != ((MACO_SAVE_ID >> (i * 8)) & 255)) return;
    if (ram[6 + id * 3] == 0xA5) *value = ram[4 + id * 3] | ((uint16_t)ram[5 + id * 3] << 8);
}
/* Hardware capability hooks (GBA PPU: mode, scroll, blend, mosaic, window). */
void maco_gba_set_video_mode(int16_t mode) {
    uint16_t hw = DCNT_MODE0;
    if (mode == 2) hw = DCNT_MODE2;       /* AFFINE */
    else if (mode == 4) hw = DCNT_MODE3;  /* BITMAP 15bpp */
    else if (mode == 5) hw = DCNT_MODE4;  /* 256-color bitmap */
    REG_DISPCNT = (uint16_t)((REG_DISPCNT & ~7u) | hw);
}
void maco_gba_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    switch (layer) {
        case 0: REG_BG0HOFS = (uint16_t)sx; REG_BG0VOFS = (uint16_t)sy; break;
        case 1: REG_BG1HOFS = (uint16_t)sx; REG_BG1VOFS = (uint16_t)sy; break;
        case 2: REG_BG2HOFS = (uint16_t)sx; REG_BG2VOFS = (uint16_t)sy; break;
        case 3: REG_BG3HOFS = (uint16_t)sx; REG_BG3VOFS = (uint16_t)sy; break;
        default: break;
    }
}
void maco_gba_set_blend(uint8_t mode, uint8_t alpha) {
    uint16_t eva = (uint16_t)(alpha >> 4);
    uint16_t evb = (uint16_t)(16u - eva);
    if (mode == 0) {
        REG_BLDCNT = 0;
    } else if (mode == 1) {
        REG_BLDCNT = BLD_BUILD(BLD_OBJ | BLD_BG0, BLD_BG0 | BLD_BG1 | BLD_BACKDROP, 1);
        REG_BLDALPHA = BLDA_BUILD(eva, evb);
    } else if (mode == 2) {
        REG_BLDCNT = BLD_BUILD(BLD_OBJ | BLD_BG0, 0, 2);
        REG_BLDY = BLDY_BUILD(eva);
    } else {
        REG_BLDCNT = BLD_BUILD(BLD_OBJ | BLD_BG0, 0, 3);
        REG_BLDY = BLDY_BUILD(eva);
    }
}
void maco_gba_set_mosaic(uint8_t level) {
    uint16_t m = level > 15 ? 15 : level;
    REG_MOSAIC = (uint16_t)(m | (m << 4) | (m << 8) | (m << 12));
    if (m) {
        REG_BG0CNT |= BG_MOSAIC;
        REG_BG1CNT |= BG_MOSAIC;
    } else {
        REG_BG0CNT &= (uint16_t)~BG_MOSAIC;
        REG_BG1CNT &= (uint16_t)~BG_MOSAIC;
    }
}
void maco_gba_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    if (x2 > x1 && y2 > y1) {
        uint16_t lx = (uint16_t)(x1 < 0 ? 0 : x1 > 240 ? 240 : x1);
        uint16_t rx = (uint16_t)(x2 < 0 ? 0 : x2 > 240 ? 240 : x2);
        uint16_t ty = (uint16_t)(y1 < 0 ? 0 : y1 > 160 ? 160 : y1);
        uint16_t by = (uint16_t)(y2 < 0 ? 0 : y2 > 160 ? 160 : y2);
        REG_WIN0H = (uint16_t)((lx << 8) | rx);
        REG_WIN0V = (uint16_t)((ty << 8) | by);
        REG_WININ = WIN_BUILD(WIN_BG0 | WIN_BG1 | WIN_OBJ | WIN_BLD, 0);
        REG_WINOUT = WIN_BUILD(0, 0);
        REG_DISPCNT |= DCNT_WIN0;
    } else {
        REG_DISPCNT &= (uint16_t)~DCNT_WIN0;
    }
}

void maco_gba_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    static const int16_t sin_q[91] = {
        0,4,9,13,18,22,27,31,36,40,44,49,53,58,62,66,71,75,79,83,88,92,96,100,104,
        108,112,116,120,124,128,132,136,139,143,147,150,154,158,161,165,168,171,175,
        178,181,184,187,190,193,196,199,202,204,207,210,212,215,217,219,222,224,226,
        228,230,232,234,236,237,239,241,242,243,245,246,247,248,249,250,251,252,253,
        254,254,255,255,255,256,256,256,256
    };
    (void)alpha;
    if (id > MACO_SPRITE_ID_MAX || maco_sprite_slot[id] == 255 || object_count == 128) return;
    if (sx == 100 && sy == 100 && angle == 0) {
        plat_draw_sprite((uint8_t)id, x, y, flip);
        return;
    }
    uint8_t aff_id = gba_aff_next;
    if (aff_id >= 32) {
        plat_draw_sprite((uint8_t)id, x, y, flip);
        return;
    }
    gba_aff_next = (uint8_t)(aff_id + 1);
    int16_t a = angle % 360;
    int16_t s, c;
    if (a < 0) a += 360;
    if (a < 90) { s = sin_q[a]; c = sin_q[90 - a]; }
    else if (a < 180) { s = sin_q[180 - a]; c = -sin_q[a - 90]; }
    else if (a < 270) { s = -sin_q[a - 180]; c = -sin_q[270 - a]; }
    else { s = -sin_q[360 - a]; c = sin_q[a - 270]; }
    int32_t inv_x = sx > 0 ? (25600 / sx) : 256;
    int32_t inv_y = sy > 0 ? (25600 / sy) : 256;
    if (flip & 1) inv_x = -inv_x;
    if (flip & 2) inv_y = -inv_y;
    gba_aff[aff_id].pa = (int16_t)((c * inv_x) >> 8);
    gba_aff[aff_id].pb = (int16_t)((s * inv_x) >> 8);
    gba_aff[aff_id].pc = (int16_t)((-s * inv_y) >> 8);
    gba_aff[aff_id].pd = (int16_t)((c * inv_y) >> 8);
    int16_t dx = (int16_t)(x - 16);
    int16_t dy = (int16_t)(y - 16);
    OBJ_ATTR *o = &objects[object_count++];
    o->attr0 = (uint16_t)((dy & 255) | ATTR0_SQUARE | ATTR0_AFF_DBL);
    o->attr1 = (uint16_t)((dx & 511) | ATTR1_SIZE_16 | ATTR1_AFF_ID(aff_id));
    o->attr2 = (uint16_t)(maco_sprite_base[maco_sprite_slot[id]] | ATTR2_PRIO(1));
}

/* Mesen and hardware identify the save type from this standard marker. */
void maco_gba_set_audio_pan(int16_t handle, int16_t pan) {
    (void)handle;
    int16_t p = pan < -100 ? -100 : pan > 100 ? 100 : pan;
    uint16_t cnt = REG_SOUNDCNT_L;
    /* Bits 8..11 enable channels 1..4 on right; bits 12..15 on left. */
    uint16_t lr = 0;
    if (p <= 60) lr |= 0xF000u;   /* Left speaker enabled */
    if (p >= -60) lr |= 0x0F00u;  /* Right speaker enabled */
    REG_SOUNDCNT_L = (uint16_t)((cnt & 0x00FFu) | lr);
}
void maco_gba_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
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
    if (a < 0) a += 360;
    if (a < 90) { s = sin_q[a]; c = sin_q[90 - a]; }
    else if (a < 180) { s = sin_q[180 - a]; c = -sin_q[a - 90]; }
    else if (a < 270) { s = -sin_q[a - 180]; c = -sin_q[270 - a]; }
    else { s = -sin_q[360 - a]; c = sin_q[a - 270]; }
    int32_t inv_x = sx > 0 ? (25600 / sx) : 256;
    int32_t inv_y = sy > 0 ? (25600 / sy) : 256;
    if (layer == 2) {
        REG_BG2PA = (int16_t)((c * inv_x) >> 8);
        REG_BG2PB = (int16_t)((s * inv_x) >> 8);
        REG_BG2PC = (int16_t)((-s * inv_y) >> 8);
        REG_BG2PD = (int16_t)((c * inv_y) >> 8);
        REG_BG2X = (int32_t)px << 8;
        REG_BG2Y = (int32_t)py << 8;
    } else if (layer == 3) {
        REG_BG3PA = (int16_t)((c * inv_x) >> 8);
        REG_BG3PB = (int16_t)((s * inv_x) >> 8);
        REG_BG3PC = (int16_t)((-s * inv_y) >> 8);
        REG_BG3PD = (int16_t)((c * inv_y) >> 8);
        REG_BG3X = (int32_t)px << 8;
        REG_BG3Y = (int32_t)py << 8;
    }
}
static uint8_t gba_hdma_type;
static int16_t gba_hdma_p1, gba_hdma_p2;
static uint8_t gba_irq_ready;
static void gba_hblank_isr(void) {
    uint16_t v = REG_VCOUNT;
    if (gba_hdma_type == 4 && v >= (uint16_t)gba_hdma_p1 && v < 160u) {
        REG_BG0HOFS = (uint16_t)gba_hdma_p2;
    } else if (gba_hdma_type == 1 && v < 160u) {
        static const int8_t sin32[32] = {
            0,3,6,9,11,13,15,16,16,16,15,13,11,9,6,3,
            0,-3,-6,-9,-11,-13,-15,-16,-16,-16,-15,-13,-11,-9,-6,-3
        };
        int16_t amp = gba_hdma_p1 > 0 ? gba_hdma_p1 : 4;
        REG_BG0HOFS = (uint16_t)(REG_BG0HOFS + ((sin32[(v + (uint16_t)gba_hdma_p2) & 31u] * amp) >> 4));
    }
}
void maco_gba_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    gba_hdma_type = type;
    gba_hdma_p1 = p1;
    gba_hdma_p2 = p2;
    if ((type == 1 || type == 4) && !gba_irq_ready) {
        irq_init(NULL);
        irq_add(II_HBLANK, gba_hblank_isr);
        gba_irq_ready = 1;
    } else if (type == 0 && gba_irq_ready) {
        irq_delete(II_HBLANK);
        gba_irq_ready = 0;
    }
}
const char maco_sram_type[] __attribute__((used)) = "SRAM_V113";
int main(void) { maco_run(); return 0; }
