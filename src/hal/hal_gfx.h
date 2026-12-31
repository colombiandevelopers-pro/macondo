/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#ifndef HAL_GFX_H
#define HAL_GFX_H

#ifdef MACONDO_SGDK
#include "../ports/genesis/sgdk_stdint.h"
#else
#include <stdint.h>
#endif
#ifdef MACONDO_PVS
#include <snes.h>
#elif defined(MACONDO_SGDK)
#include <genesis.h>
#else
#include <stdbool.h>
#endif
#ifndef MACONDO_SGDK
#include <stddef.h>
#endif

#ifndef MAX_TEXTURES
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK)
#define MAX_TEXTURES 16
#else
#define MAX_TEXTURES 64
#endif
#endif
#ifndef MAX_SOUNDS
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK)
#define MAX_SOUNDS 8
#else
#define MAX_SOUNDS 32
#endif
#endif
#define MAX_MUSIC    32
#define MAX_PACKED_RESOURCES 256

/* Cross-platform virtual keys.
   Players 1..4 share the same 12-button layout with stride HAL_KEY_PLAYER_STRIDE:
   P1 = 0..11, P2 = 12..23, P3 = 24..35, P4 = 36..47. */
typedef enum {
    HAL_KEY_LEFT = 0,
    HAL_KEY_RIGHT,
    HAL_KEY_UP,
    HAL_KEY_DOWN,
    HAL_KEY_FIRE,
    HAL_KEY_ESC,
    HAL_KEY_ENTER,
    HAL_KEY_SELECT,
    HAL_KEY_X,
    HAL_KEY_Y,
    HAL_KEY_L,
    HAL_KEY_R,
    HAL_KEY_COUNT
} HalKey;

#define HAL_KEY_PLAYER_STRIDE HAL_KEY_COUNT
#define HAL_KEY_MAX_PLAYERS   4
#define HAL_KEY_TOTAL         (HAL_KEY_PLAYER_STRIDE * HAL_KEY_MAX_PLAYERS)

/* Video and audio initialization and shutdown */
void hal_init(int16_t width, int16_t height, const char* title);
void hal_set_mode(int16_t width, int16_t height);
void hal_shutdown(void);
bool hal_should_close(void);

/* Desktop loose resources may be resolved relative to the P-code file. */
void hal_set_resource_base(const char* pcode_path);

/* Texture and sprite table management */
bool hal_load_sprite(uint16_t sprite_id, const char* filepath);
void hal_unload_all_sprites(void);
bool hal_register_resource(const char* path, unsigned char* data, size_t size);
/* Desktop archive entry: content remains compressed on disk until needed. */
bool hal_register_resource_archive(const char* path, const char* archive, long offset,
                                   size_t stored_size, size_t original_size, bool compressed);
void hal_register_asset(uint16_t id, uint8_t type, const char* path);
/* Idempotent resource lifetime operations; ROM-only ports may keep data resident. */
bool hal_load_resource(uint16_t id, uint8_t type, const char* path);
void hal_unload_resource(uint16_t id, uint8_t type);
/* Background layers: 0 is the classic single background. Ports with a free
   bitmap layer accept up to HAL_BACKGROUND_LAYERS independent parallax strips. */
#define HAL_BACKGROUND_LAYERS 4
void hal_draw_background(uint16_t sprite_id);
void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer);
void hal_clear_background(void);
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b);
void hal_fade_in(uint16_t frames);
void hal_fade_out(uint16_t frames);

/* Rendering */
void hal_begin_frame(void);
void hal_draw_sprite(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip);
void hal_draw_text(const char* text, int16_t x, int16_t y, uint8_t color_id);
void hal_set_font(uint16_t font_id);
void hal_set_text_color(uint8_t color_id);
void hal_draw_tilemap(int16_t scroll_x, uint8_t map_id);
bool hal_platform_solid(uint8_t map_id, int16_t world_x, int16_t world_y);
/* Runtime script map: the VM owns the arrays for the frame. HALs that cannot
   render it simply ignore the binding. Cell 0 is background/air. */
void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height);
void hal_script_map_clear(void);
void hal_end_frame(void);

/* Sprite submission strategy. Desktop implements all three; consoles always use
   their native path (PS1 GPU SPRT packets, SNES OAM, Genesis SAT) and ignore it. */
#define HAL_RENDER_IMMEDIATE 0 /* one texture per sprite (legacy) */
#define HAL_RENDER_ATLAS     1 /* every sprite packed in one texture atlas, batched */
#define HAL_RENDER_INSTANCED 2 /* atlas + GPU instancing with a custom shader */
void hal_set_render_mode(uint8_t mode);
uint8_t hal_render_mode(void);
/* Maximum sprites the platform can submit per frame. */
uint16_t hal_max_sprites(void);

/* Infinite wrapping layer, scrolled natively by each port. type is ASSET_SPRITE
   (id = sprite/bitmap id) or ASSET_TILED (id = map index). Speeds in px/frame. */
void hal_scroll_start(uint8_t type, uint16_t id, int16_t speed_x, int16_t speed_y);
void hal_scroll_stop(void);
void hal_scroll_draw(void);

/* Audio and effects management (SFX) */
bool hal_load_sound(uint16_t sound_id, const char* filepath);
void hal_play_sound(uint16_t sound_id);
/* Stop transient effects without unloading shared samples or stopping music. */
void hal_stop_sound_effects(void);
void hal_unload_all_sounds(void);
bool hal_load_music(uint16_t music_id, const char* filepath);
void hal_play_music(uint16_t music_id);
void hal_stop_music(void);
void hal_unload_all_music(void);

/* Playback handles are positive; -1 means unavailable or unsupported.
 * Ports without per-playback control still play audio but return -1. */
int16_t hal_play_sound_handle(uint16_t sound_id);
int16_t hal_play_music_handle(uint16_t music_id);
void hal_stop_sound_handle(int16_t handle);
void hal_pause_sound_handle(int16_t handle);
void hal_stop_music_handle(int16_t handle);
void hal_pause_music_handle(int16_t handle);

/* Monotonic benchmark clock, wrapping at 65536 ticks. A zero frequency means unsupported. */
uint16_t hal_benchmark_clock(void);
uint16_t hal_benchmark_clock_hz(void);

/* Optional hardware-capability graphics and audio controls.
 * Ports that do not implement a feature provide safe no-op fallbacks. */
void hal_set_video_mode(int16_t mode);
void hal_set_layer_scroll(uint8_t layer, int16_t scroll_x, int16_t scroll_y);
void hal_set_layer_affine(uint8_t layer, int16_t scale_x, int16_t scale_y,
                          int16_t angle, int16_t pivot_x, int16_t pivot_y);
void hal_set_hdma_effect(uint8_t effect_type, int16_t param1, int16_t param2);
void hal_draw_sprite_ex(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip,
                        int16_t scale_x, int16_t scale_y, int16_t angle, uint8_t alpha);
void hal_set_blend(uint8_t mode, uint8_t alpha);
void hal_set_mosaic(uint8_t level);
void hal_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2);
void hal_set_reverb(uint8_t depth);
void hal_set_audio_pan(int16_t handle, int16_t pan);
/* Mode 7 helpers (shared spec in src/ports/common/mode7.h). */
void hal_mode7_set_options(uint8_t oob_mode, uint8_t fog_strength, uint8_t fog_rows);
int16_t hal_mode7_horizon(void);
void hal_mode7_project(int16_t wx, int16_t wy, int16_t* sx, int16_t* sy,
                       int16_t* depth, int16_t* vis);
int16_t hal_mode7_unproject(int16_t sx, int16_t sy, int16_t* wx, int16_t* wy);
/* Video asset playback (ASSET video): the active clip is drawn automatically
   each frame by hal_begin_frame(); hal_play_video() is a no-op while the same
   video is already active, hal_pause_video() toggles pause/resume.
   loop=1 repeats continuously, loop=0 plays once and stops at the end. */
void hal_play_video(uint16_t video_id, uint8_t loop);
void hal_pause_video(uint16_t video_id);
void hal_stop_video(uint16_t video_id);

/* Input */
bool hal_key_down(HalKey key);
bool hal_key_pressed(HalKey key);

#endif /* HAL_GFX_H */
