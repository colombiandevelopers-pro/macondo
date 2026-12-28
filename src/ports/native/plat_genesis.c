/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SGDK native event backend: selected Maco game, not the fixed platform demo.
 * GPL-2.0. Assets are preconverted; no P-code/VM is linked. */
#include <genesis.h>
#include "maco_rt.h"
#include "maco_assets.h"
#define TILE_BASE 16
#define SPR_BASE (TILE_BASE + MACO_BG_TILE_COUNT)
#define GENESIS_SPRITE_CAP 80
static uint8_t keys, previous, pressed, sprite_count, shown_sprites;
static uint16_t gen_tile[GENESIS_SPRITE_CAP];
static int16_t gen_sx[GENESIS_SPRITE_CAP], gen_sy[GENESIS_SPRITE_CAP];
static uint8_t gen_flip[GENESIS_SPRITE_CAP];
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t loaded_level = 255, loaded_tiled;
static int16_t loaded_col = -999;
#if MACO_SCRIPT_MAP
static uint8_t script_drawn;
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_script_map_active || tx >= maco_script_map_w || ty >= maco_script_map_h) return;
    if (loaded_col < -900) return;
    /* Only repaint cells inside the streamed plane window. */
    if (tx * 2 < loaded_col || tx * 2 >= loaded_col + 44) return;
    meta = maco_script_map_cells[ty * maco_script_map_w + tx];
    for (r = 0; r < 2; r++) for (c = 0; c < 2; c++) {
        uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
        uint16_t pc = (uint16_t)(tx * 2 + c) & 127;
        VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_BASE + maco_meta_tile[q]),
                         pc, ty * 2 + r);
    }
}
void plat_map_dirty_all(void) { script_drawn = 0; loaded_level = 255; loaded_col = -999; }
#endif
static uint16_t texts[28][40], shown[28][40];
static uint8_t fade_level = 8, fade_target = 8, fade_delay, fade_left, pal_dirty = 1;
static void tone(uint8_t ch, uint16_t period) { PSG_setEnvelope(ch, period ? (ch ? 0 : 3) : 15); if (period) PSG_setTone(ch, period); }
void maco_play_music(uint8_t id) { if (!id || id != MACO_MUSIC_ID || music_on) return; music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]); }
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) { if (!id || id != MACO_SFX_ID) return; sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]); }
static void audio_tick(void) {
    if (music_on && !--music_left) { if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0; music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]); }
    if (sfx_on && !--sfx_left) { if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); } else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); } }
}
uint8_t maco_key_down(uint8_t k) { return k < 7 && (keys & (1u << k)); }
uint8_t maco_key_pressed(uint8_t k) { return k < 7 && (pressed & (1u << k)); }
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    uint8_t col, row; char ch;
    if (x < 0 || y < 0 || x >= 320 || y >= 240) return;
    col = (uint8_t)(x >> 3); row = (uint8_t)(y >> 3);
    if (row >= 28) row = 27; /* clamp 224..239 script Y to the last row */
    while (*text && col < 40) {
        ch = *text++; if (ch >= 'a' && ch <= 'z') ch -= 32; if (ch < 32 || ch > 95) ch = '?';
        texts[row][col++] = TILE_ATTR_FULL(PAL0, 1, 0, 0, TILE_BASE + MACO_FONT_BASE + ch - 32);
    }
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buffer[7]; uint8_t n = 6; uint16_t magnitude;
    buffer[n] = 0; magnitude = value < 0 ? (uint16_t)(-(int32_t)value) : (uint16_t)value;
    do { buffer[--n] = '0' + magnitude % 10; magnitude /= 10; } while (magnitude);
    if (value < 0) buffer[--n] = '-';
    maco_draw_text(buffer + n, x, y);
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
void maco_fade(uint8_t in, uint16_t frames) { fade_target = in ? 8 : 0; if (in) fade_level = 0; fade_delay = frames > 2040 ? 255 : (frames + 7) / 8; fade_left = 1; if (!frames) fade_level = fade_target; pal_dirty = 1; }
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
static inline uint16_t gen_map_w(uint8_t level) {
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
    const uint8_t *cells;
    uint16_t w;
    if (level >= MACO_MAP_COUNT) level = 0;
    cells = maco_maps[level];
    w = gen_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        int cell = ((uint16_t)y >> 4) * (int)maco_script_map_w + ((uint16_t)x >> 4);
        if (maco_script_map_solid[cell] != 0xFF) return maco_script_map_solid[cell];
        return maco_meta_solid[maco_script_map_cells[cell]];
    }
#endif
    return maco_meta_solid[cells[((uint16_t)y >> 4) * w + ((uint16_t)x >> 4)]];
}
void plat_init(void) {
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
    VDP_setScreenWidth320(); VDP_setPlaneSize(128, 32, TRUE);
    VDP_clearPlane(BG_A, TRUE); VDP_clearPlane(BG_B, TRUE);
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_bg_palette, 16, CPU); PAL_setColors(16, maco_spr_palette, 16, CPU);
    memset(shown, 0, sizeof(shown)); keys = previous = pressed = sprite_count = shown_sprites = 0;
#ifdef MACO_PICO
    music_on = sfx_on = 0; PSG_reset();
#else
    music_on = sfx_on = 0; PSG_reset(); JOY_init();
#endif
}
void plat_begin_frame(void) {
#ifdef MACO_PICO
    /* Sega Pico: no MD I/O ports. $800003 holds the pad, active low:
       bit0 up, bit1 down, bit2 left, bit3 right, bit4 red button,
       bit7 pen button. The red button acts as A, the pen as B and Start. */
    uint8_t p = (uint8_t)~*(volatile uint8_t *)0x800003;
    uint16_t b = 0;
    if (p & 0x01) b |= BUTTON_UP;
    if (p & 0x02) b |= BUTTON_DOWN;
    if (p & 0x04) b |= BUTTON_LEFT;
    if (p & 0x08) b |= BUTTON_RIGHT;
    if (p & 0x10) b |= BUTTON_A;
    if (p & 0x80) b |= BUTTON_B | BUTTON_START;
#else
    uint16_t b = JOY_readJoypad(JOY_1);
#endif
    previous = keys; keys = 0;
    if (b & BUTTON_LEFT) keys |= 1;
    if (b & BUTTON_RIGHT) keys |= 2;
    if (b & BUTTON_UP) keys |= 4;
    if (b & BUTTON_DOWN) keys |= 8;
    if (b & BUTTON_A) keys |= 16;
    if (b & (BUTTON_B | BUTTON_C)) keys |= 32;
    if (b & BUTTON_START) keys |= 64;
    pressed = keys & ~previous; sprite_count = 0; memset(texts, 0, sizeof(texts));
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    if (sprite_count >= GENESIS_SPRITE_CAP || graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255) return;
    /* Syntax/data are queued and emitted in reverse SAT order at end of frame:
       on Mega Drive the lower sprite index wins, while Macondo callers draw
       back-to-front (later sprites, such as the cursor, must stay on top). */
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + maco_sprite_base[slot]);
    gen_sx[sprite_count] = (int16_t)(x - 8);
    gen_sy[sprite_count] = (int16_t)(y - 8);
    gen_flip[sprite_count] = flip;
    ++sprite_count;
}
void plat_clear_scene(void) {
    loaded_level = 255;
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
}
void plat_end_frame(uint8_t tiled, int16_t sx) {
    uint8_t row, col, meta, q, i;
    const uint8_t *cells = maco_maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0];
    int16_t first = sx >> 3;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active && tiled) {
        uint16_t w = maco_script_map_w;
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (!script_drawn || tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            script_drawn = 1;
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else
#endif
#ifdef MACO_WIDE_MAPS
    if (tiled) {
        uint16_t w = gen_map_w(maco_platform_level);
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else if (tiled != loaded_tiled) {
        VDP_clearPlane(BG_A, TRUE);
        loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = -999;
    }
#else
    if (tiled != loaded_tiled || loaded_level != maco_platform_level) {
        VDP_clearPlane(BG_A, TRUE);
        if (tiled) for (row = 0; row < 30; ++row) for (col = 0; col < 80; ++col) {
            meta = cells[(uint16_t)(row / 2) * 40 + col / 2]; q = meta * 4 + (row & 1) * 2 + (col & 1);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), col, row);
        }
        loaded_level = maco_platform_level; loaded_tiled = tiled;
    }
#endif
    VDP_setHorizontalScroll(BG_A, tiled ? -sx : 0); VDP_setVerticalScroll(BG_A, tiled ? MACO_CAM_Y : 0);
    for (row = 0; row < 28; ++row) for (col = 0; col < 40; ++col) if (shown[row][col] != texts[row][col]) {
        shown[row][col] = texts[row][col]; VDP_setTileMapXY(BG_B, shown[row][col], col, row);
    }
    if (sprite_count) {
        for (i = 0; i < sprite_count; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1 - i);
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s], SPRITE_SIZE(2,2),
                              TILE_ATTR_FULL(PAL1, 1, 0, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
        VDP_setSpriteLink(sprite_count - 1, 0);
    } else VDP_setSpriteFull(0, 0, 0, SPRITE_SIZE(1,1), 0, 0);
    for (i = sprite_count; i < shown_sprites; ++i) VDP_setSpritePosition(i, 0, 0);
    shown_sprites = sprite_count; VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
    if (fade_level != fade_target && (!fade_left || !--fade_left)) {
        fade_left = fade_delay;
        fade_level += fade_level < fade_target ? 1 : -1;
        pal_dirty = 1;
    }
    if (pal_dirty) {
        PAL_setColors(0, maco_bg_fade + fade_level * MACO_BG_FADE_STRIDE, 16, CPU);
        PAL_setColors(16, maco_spr_fade + fade_level * MACO_SPR_FADE_STRIDE, 16, CPU);
        pal_dirty = 0;
    }
    audio_tick(); SYS_doVBlankProcess();
}
/* Hardware capability hooks (Genesis VDP: scroll, window, shadow/highlight) */
void maco_gen_set_video_mode(int16_t mode) {
    if (mode == 3) VDP_setScreenWidth320();
    else VDP_setScreenWidth320();
}
void maco_gen_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    if (layer == 0) {
        VDP_setHorizontalScroll(BG_A, -sx);
        VDP_setVerticalScroll(BG_A, sy);
    } else if (layer == 1) {
        VDP_setHorizontalScroll(BG_B, -sx);
        VDP_setVerticalScroll(BG_B, sy);
    }
}
void maco_gen_set_blend(uint8_t mode, uint8_t alpha) {
    (void)alpha;
    VDP_setHilightShadow(mode == 4 ? TRUE : FALSE);
}
void maco_gen_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    if (x2 > x1 && y2 > y1) {
        VDP_setWindowHPos(FALSE, (uint16_t)(x1 >> 3));
        VDP_setWindowVPos(FALSE, (uint16_t)(y1 >> 3));
    } else {
        VDP_setWindowHPos(FALSE, 0);
        VDP_setWindowVPos(FALSE, 0);
    }
}

static int16_t gen_hscroll_line[224];

void maco_gen_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    static const int8_t wave[8] = {0, 2, 4, 2, 0, -2, -4, -2};
    if (type == 0) {
        VDP_setScrollingMode(HSCROLL_PLANE, VSCROLL_PLANE);
        return;
    }
    VDP_setScrollingMode(HSCROLL_LINE, VSCROLL_PLANE);
    if (type == 1) {
        /* FX_RASTER_WAVE: sine-like per-scanline horizontal scroll */
        int16_t amp = p2 > 0 ? p2 : 1;
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = (int16_t)(-(p1 + (wave[((y >> 3) + (uint16_t)(p1 >> 2)) & 7] * amp) / 4));
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    } else if (type == 4) {
        /* FX_SPLIT_SCROLL: fixed top HUD band, scrolled playfield below */
        uint16_t split = (uint16_t)(p2 > 0 && p2 < 200 ? p2 : 32);
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = y < split ? 0 : (int16_t)(-p1);
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    }
}

int main(bool hardReset) { (void)hardReset; maco_run(); return 0; }
