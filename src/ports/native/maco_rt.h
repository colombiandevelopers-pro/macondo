/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Runtime interface shared by the generated native game code and the
 * console-specific platform layers. See tools/native_aot.py.
 *
 * Entities are stored as parallel arrays indexed by an 8-bit slot: on 8/16-bit
 * CPUs indexed absolute addressing is far cheaper than struct pointers. */
#ifndef MACO_RT_H
#define MACO_RT_H

#ifndef MACO_STDINT
#include <stdint.h>
#endif
#include "maco_config.h"

#ifndef MACONDO_ARRAY_CELLS
#ifdef MACONDO_LOW_RESOURCE
#define MACONDO_ARRAY_CELLS 64
#else
#define MACONDO_ARRAY_CELLS 4096
#endif
#endif

#ifndef MACO_MAX_ENTITIES
#define MACO_MAX_ENTITIES 24
#endif
#ifndef MACO_PLAYER_SPEED
#define MACO_PLAYER_SPEED 2
#endif
#ifndef MACO_ENEMY_SPEED
#define MACO_ENEMY_SPEED 1
#endif
/* Visible part of the 640x240 world. The default matches the VM's 320x240
   virtual screen; consoles that show the world 1:1 set their own view. */
#ifndef MACO_VIEW_W
#define MACO_VIEW_W 320
#endif
#ifndef MACO_VIEW_H
#define MACO_VIEW_H 240
#endif
#ifndef MACO_CAM_Y
#define MACO_CAM_Y 0
#endif
#define MACO_NONE 0xFF

/* Writable string support is opt-in per port. The generated game code declares
   one buffer per string variable that receives a string operation. */
#ifndef MACO_USE_STRINGS
#define MACO_USE_STRINGS 0
#endif
#ifndef MACO_STRING_MAX
#define MACO_STRING_MAX 128
#endif
#ifndef MACO_ENABLE_MATH
#define MACO_ENABLE_MATH 1
#endif
/* Per-helper code-size flags: older generated configs only define
   MACO_ENABLE_MATH, so each helper falls back to the coarse feature flag. */
#ifndef MACO_ENABLE_MATH_MIN
#define MACO_ENABLE_MATH_MIN MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_MAX
#define MACO_ENABLE_MATH_MAX MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_CLAMP
#define MACO_ENABLE_MATH_CLAMP MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_FLOOR
#define MACO_ENABLE_MATH_FLOOR MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_CEIL
#define MACO_ENABLE_MATH_CEIL MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_ABS
#define MACO_ENABLE_MATH_ABS MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_MATH_LERP
#define MACO_ENABLE_MATH_LERP MACO_ENABLE_MATH
#endif
#ifndef MACO_ENABLE_DESTROY
#define MACO_ENABLE_DESTROY 1
#endif
#ifndef MACO_ENABLE_COLLISION
#define MACO_ENABLE_COLLISION 1
#endif
#ifndef MACO_ENABLE_RANDOM
#define MACO_ENABLE_RANDOM 1
#endif
#ifndef MACO_ENABLE_BACKGROUND
#define MACO_ENABLE_BACKGROUND 1
#endif
#ifndef MACO_ENABLE_RESOURCES
#define MACO_ENABLE_RESOURCES 1
#endif
#ifndef MACO_ENABLE_WORLD_SPRITES
#define MACO_ENABLE_WORLD_SPRITES 0
#endif

/* Scripted tilemaps. Full mode keeps a writable 40x15 RAM grid; overlay mode
   edits a preloaded Tiled map through a small sparse patch table. */
#ifndef MACO_SCRIPT_MAP
#define MACO_SCRIPT_MAP 0
#endif
#ifndef MACO_MAP_OVERLAY
#define MACO_MAP_OVERLAY 0
#endif
#if MACO_SCRIPT_MAP
#ifndef MACO_SCRIPT_MAP_W
#define MACO_SCRIPT_MAP_W 40
#endif
#ifndef MACO_SCRIPT_MAP_H
#define MACO_SCRIPT_MAP_H 15
#endif
extern uint8_t maco_script_map_active;
extern uint8_t maco_script_map_cells[MACO_SCRIPT_MAP_W * MACO_SCRIPT_MAP_H];
extern uint8_t maco_script_map_solid[MACO_SCRIPT_MAP_W * MACO_SCRIPT_MAP_H];
extern uint8_t maco_script_map_events[MACO_SCRIPT_MAP_W * MACO_SCRIPT_MAP_H];
extern uint8_t maco_script_map_w, maco_script_map_h;
void maco_map_create(int16_t width, int16_t height, int16_t fill);
void maco_map_generate(int16_t width, int16_t height, int16_t seed,
                       int16_t floor_tile, int16_t wall_tile);
void maco_map_fill(int16_t tile);
#endif
#if MACO_SCRIPT_MAP || MACO_MAP_OVERLAY
void maco_map_set(int16_t x, int16_t y, int16_t tile);
void maco_map_set_solid(int16_t x, int16_t y, int16_t solid);
int16_t maco_map_get(int16_t x, int16_t y);
int16_t maco_map_info(int16_t kind);
void maco_map_event_set(int16_t x, int16_t y, int16_t event);
int16_t maco_map_event_get(int16_t x, int16_t y);
int16_t maco_map_event_at(int16_t px, int16_t py);
int16_t maco_map_solid_at(int16_t px, int16_t py);
void maco_map_enable(void);
void maco_map_disable(void);
void maco_map_clear_events(void);
void plat_map_dirty(uint8_t tx, uint8_t ty);
void plat_map_dirty_all(void);
#endif
#if !MACO_SCRIPT_MAP && !MACO_MAP_OVERLAY
/* Read-only Tiled solid query available on ports without a writable map. */
int16_t maco_map_solid_at(int16_t px, int16_t py);
#endif
#if MACO_MAP_OVERLAY
#ifndef MACO_MAP_PATCHES
#define MACO_MAP_PATCHES 32
#endif
#ifndef MACO_ENABLE_MAP_SOLID_EDIT
#define MACO_ENABLE_MAP_SOLID_EDIT 1
#endif
#ifndef MACO_ENABLE_MAP_EVENTS
#define MACO_ENABLE_MAP_EVENTS 1
#endif
extern uint8_t maco_overlay_active;
int16_t maco_overlay_solid(int16_t tx, int16_t ty);
void maco_overlay_apply_all(void);
void maco_overlay_apply_column(int16_t wc);
uint8_t plat_map_base_tile(uint8_t tx, uint8_t ty);
/* Patch inspection used by platform layers that need to repaint all patched
   cells after a base-map redraw without growing their own dirty queues. */
uint8_t maco_overlay_patch_count(void);
/* Packed cell descriptor: bits 0-5 x, 6-9 y, 10-15 tile (63 = unset when
   MACO_MAP_COMPACT_PATCHES=1). Use maco_overlay_patch_has_tile() to check
   whether a patch entry holds a tile id without sentinel collision. */
uint16_t maco_overlay_patch_word(uint8_t index);
uint8_t maco_overlay_patch_has_tile(uint8_t index);
#endif

#ifdef __WONDERFUL_WSWAN__
#define MACO_TEXT const char __far *
#else
#define MACO_TEXT const char *
#endif

/* Properties: x, y, graph, flip, v0, v1. */
extern int16_t maco_p0[MACO_MAX_ENTITIES], maco_p1[MACO_MAX_ENTITIES], maco_p2[MACO_MAX_ENTITIES];
extern int16_t maco_p3[MACO_MAX_ENTITIES], maco_p4[MACO_MAX_ENTITIES], maco_p5[MACO_MAX_ENTITIES];
extern int16_t maco_vy[MACO_MAX_ENTITIES];
extern uint8_t maco_active[MACO_MAX_ENTITIES], maco_type[MACO_MAX_ENTITIES], maco_gen[MACO_MAX_ENTITIES];
extern uint8_t maco_pool_count;
extern uint8_t maco_drawn_sprites, maco_culled_sprites;
extern uint8_t maco_tilemap_enabled;
extern uint8_t maco_platform_level;
extern uint8_t maco_background_id;
/* Up to four independent parallax strips. Layer 0 is the classic background. */
#ifndef MACO_BACKGROUND_LAYERS
#define MACO_BACKGROUND_LAYERS 4
#endif
extern uint8_t maco_background_ids[MACO_BACKGROUND_LAYERS];
extern uint8_t maco_background_count;

/* Generated tables and events. */
/* Ports whose flash cannot be read in 8-bit units (PocketStation) define
   MACO_TBL_CONST as nothing so these small byte tables live in RAM. */
#ifndef MACO_TBL_CONST
#define MACO_TBL_CONST const
#endif
extern uint8_t maco_res[];
extern MACO_TBL_CONST uint8_t maco_asset_count, maco_asset_ids[], maco_asset_types[];
extern MACO_TBL_CONST uint8_t maco_sprite_res[];
extern MACO_TBL_CONST uint8_t maco_sprite_max;
extern MACO_TBL_CONST uint8_t maco_map_res[];
void maco_init_vars(void);
void maco_event_world(void);
void maco_event_create(uint8_t s);
void maco_event_update(uint8_t s);
void maco_draw_hud(void);

/* Script services implemented by maco_core.c. sin/cos/atan2 are emitted by
   tools/native_aot.py only for games that use trigonometry. */
int16_t maco_min(int16_t a, int16_t b);
int16_t maco_max(int16_t a, int16_t b);
int16_t maco_clamp(int16_t value, int16_t low, int16_t high);
int16_t maco_floor(int16_t value);
int16_t maco_ceil(int16_t value);
int16_t maco_abs(int16_t value);
int16_t maco_lerp(int16_t a, int16_t b, int16_t percent);
#if MACO_USE_STRINGS
void maco_str_copy(char* destination, const char* source);
int16_t maco_str_len(const char* text);
int16_t maco_str_find(const char* text, const char* needle);
int16_t maco_str_tonum(const char* text);
void maco_str_tostr(char* destination, int16_t value);
void maco_str_sub(char* destination, const char* source, int16_t start, int16_t count);
void maco_str_split(char* destination, const char* source, const char* separator, int16_t index);
void maco_str_format(char* destination, const char* format, int16_t first, int16_t second, uint8_t two_values);
#endif
int16_t maco_clamp_x(int16_t x);
int16_t maco_clamp_y(int16_t y);
void maco_spawn(uint8_t type, int16_t x, int16_t y);
uint8_t maco_collision(uint8_t s, uint8_t type);
uint8_t maco_destroy_type(uint8_t type, uint8_t s);
void maco_destroy_all(void);
void maco_clear_scene(uint8_t s);
void maco_set_tilemap(uint8_t index);
void maco_load_resource(uint8_t index);
void maco_unload_resource(uint8_t index);
void maco_resource_unloaded(uint8_t id, uint8_t type);
int16_t maco_random_range(int16_t low, int16_t high);
int16_t maco_array_load(uint16_t base, uint16_t length, int16_t offset);
void maco_array_store(uint16_t base, uint16_t length, int16_t offset, int16_t value);
void maco_random_seed(int16_t value);
void maco_run(void);
uint8_t maco_active_count(void);
uint16_t maco_sprite_limit(void);
void maco_benchmark_tick(void);
int16_t maco_benchmark_fps(void);
void maco_set_render_mode(int16_t mode);
int16_t maco_render_mode(void);
void maco_start_scroll(uint8_t type, uint8_t id, int16_t speed_x, int16_t speed_y);
void maco_stop_scroll(void);
void maco_set_font(uint8_t id);
int16_t maco_play_sound_handle(uint8_t id);
int16_t maco_play_music_handle(uint8_t id);
void maco_stop_sound_handle(int16_t handle);
void maco_pause_sound_handle(int16_t handle);
void maco_stop_music_handle(int16_t handle);
void maco_pause_music_handle(int16_t handle);
#if MACO_USE_STRINGS
void maco_save_string(uint8_t id, char* value);
void maco_restore_string(uint8_t id, char* value);
#endif
uint8_t maco_background_ready(void);
uint8_t maco_background_ready_layer(uint8_t layer);
void maco_draw_background(uint8_t id, uint8_t layer);
void maco_clear_background(void);

/* Console services implemented by each platform layer. */
#ifdef MACO_DIRECT_KEYS
extern uint8_t maco_keys, maco_pressed;
#define maco_key_down(key) ((maco_keys & (1u << (key))) != 0)
#define maco_key_pressed(key) ((maco_pressed & (1u << (key))) != 0)
#else
uint8_t maco_key_down(uint8_t key);
uint8_t maco_key_pressed(uint8_t key);
#endif
void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y);
void maco_draw_int(int16_t value, int16_t x, int16_t y);
void maco_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip);
void maco_draw_sprite_world(uint8_t graph, int16_t x, int16_t y, uint8_t flip);
void maco_play_sound(uint8_t id);
void maco_play_music(uint8_t id);
void maco_stop_music(void);
void maco_stop_sound_effects(void);
#if defined(MACO_ENABLE_VIDEO) && MACO_ENABLE_VIDEO
void maco_play_video(uint8_t id, uint8_t loop);
void maco_pause_video(uint8_t id);
void maco_stop_video(uint8_t id);
#else
#define maco_play_video(id, loop) ((void)(id), (void)(loop))
#define maco_pause_video(id) ((void)(id))
#define maco_stop_video(id) ((void)(id))
#endif
void maco_set_fade_color(int16_t r, int16_t g, int16_t b);
void maco_set_mode(int16_t width, int16_t height);
void maco_fade(uint8_t fade_in, uint16_t frames);
void maco_save_var(uint8_t id, int16_t *value);
void maco_restore_var(uint8_t id, int16_t *value);

/* Platform hooks called by maco_core.c. */
void plat_init(void);
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y);
#ifdef MACO_PLAT_WORLD_WIDTH
/* Pixel width of a Tiled level, for ports whose maps may exceed the default
   40-column (640 px) world. */
int16_t plat_world_width(uint8_t level);
#else
/* Pixel width of the active wide Tiled map (0 = 640 px), set by ports with
   MACO_WIDE_MAPS from plat_end_frame(). */
extern int16_t maco_world_width;
#endif
void plat_begin_frame(void);
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip);
void plat_end_frame(uint8_t has_tiled, int16_t scroll_x);
void plat_clear_scene(void);
void plat_stop_music_if(uint8_t id);
void maco_native_start(void);
void maco_native_frame(void);

/* Inline array-cell access. MACONDO_ARRAY_CELLS is the highest base+length
   allocated by the AOT translator, so any offset below its array length is
   already inside maco_array_cells and needs only the unsigned bound check.
   The runtime keeps the callable functions for other translation units. */
extern uint8_t maco_script_sprites;
#if defined(MACO_DIRECT_SPRITE) && !MACO_ENABLE_WORLD_SPRITES
#define maco_draw_sprite(graph, x, y, flip) do { \
    if (maco_script_sprites < 255) maco_script_sprites++; \
    plat_draw_sprite((uint8_t)(graph), (x), (y), (uint8_t)(flip)); \
} while (0)
#endif
extern int16_t maco_array_cells[MACONDO_ARRAY_CELLS];
#ifndef MACO_NO_INLINE_ARRAYS
#define maco_array_load(base, length, offset) \
    (((uint16_t)(offset) < (uint16_t)(length)) ? \
     maco_array_cells[(uint16_t)(base) + (uint16_t)(offset)] : (int16_t)0)
#define maco_array_store(base, length, offset, value) \
    do { if ((uint16_t)(offset) < (uint16_t)(length)) \
        maco_array_cells[(uint16_t)(base) + (uint16_t)(offset)] = (int16_t)(value); } while (0)
#endif

/* Optional hardware-capability graphics and audio controls.
 * Ports that implement a feature define MACO_HAS_HW_<NAME> before including
 * this header and get the matching extern prototype. All other ports collapse
 * these calls to safe no-ops with zero ROM/RAM overhead. */
#ifndef MACO_HAS_HW_VIDEO_MODE
#define maco_set_video_mode(mode) ((void)(mode))
#else
void maco_set_video_mode(int16_t mode);
#endif
#ifndef MACO_HAS_HW_LAYER_SCROLL
#define maco_set_layer_scroll(layer, sx, sy) ((void)(layer), (void)(sx), (void)(sy))
#else
void maco_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy);
#endif
#ifndef MACO_HAS_HW_LAYER_AFFINE
#define maco_set_layer_affine(layer, sx, sy, angle, px, py) \
    ((void)(layer), (void)(sx), (void)(sy), (void)(angle), (void)(px), (void)(py))
#else
void maco_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                           int16_t angle, int16_t px, int16_t py);
#endif
#ifndef MACO_HAS_HW_HDMA_EFFECT
#define maco_set_hdma_effect(type, p1, p2) ((void)(type), (void)(p1), (void)(p2))
#else
void maco_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2);
#endif
#ifndef MACO_HAS_HW_MODE7_API
#define maco_mode7_set_options(oob, fog_str, fog_rows) \
    ((void)(oob), (void)(fog_str), (void)(fog_rows))
#define maco_mode7_horizon() ((int16_t)84)
#define maco_mode7_project(wx, wy, sx, sy, depth, vis) \
    do { (void)(wx); (void)(wy); *(sx) = 0; *(sy) = 0; *(depth) = 0; *(vis) = 0; } while (0)
#define maco_mode7_unproject(sx, sy, wx, wy) \
    do { (void)(sx); (void)(sy); *(wx) = 0; *(wy) = 0; } while (0)
#else
void maco_mode7_set_options(uint8_t oob, uint8_t fog_str, uint8_t fog_rows);
int16_t maco_mode7_horizon(void);
void maco_mode7_project(int16_t wx, int16_t wy, int16_t* sx, int16_t* sy,
                        int16_t* depth, int16_t* vis);
int16_t maco_mode7_unproject(int16_t sx, int16_t sy, int16_t* wx, int16_t* wy);
#endif
#ifndef MACO_HAS_HW_FRAME_DELTA
#define maco_frame_delta() ((int16_t)1)
#else
int16_t maco_frame_delta(void);
#endif
#ifndef MACO_HAS_HW_MODE7_SUBPX
#define maco_mode7_subpx(fx_q4, fy_q4) ((void)(fx_q4), (void)(fy_q4))
#else
void maco_mode7_subpx(int16_t fx_q4, int16_t fy_q4);
#endif
#ifndef MACO_HAS_HW_SPRITE_EX
#define maco_draw_sprite_ex(id, x, y, flip, sx, sy, angle, alpha) \
    do { (void)(sx); (void)(sy); (void)(angle); (void)(alpha); \
         maco_draw_sprite((uint8_t)(id), (x), (y), (uint8_t)(flip)); } while (0)
#else
void maco_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                         int16_t sx, int16_t sy, int16_t angle, uint8_t alpha);
#endif
#ifndef MACO_HAS_HW_BLEND
#define maco_set_blend(mode, alpha) ((void)(mode), (void)(alpha))
#else
void maco_set_blend(uint8_t mode, uint8_t alpha);
#endif
#ifndef MACO_HAS_HW_MOSAIC
#define maco_set_mosaic(level) ((void)(level))
#else
void maco_set_mosaic(uint8_t level);
#endif
#ifndef MACO_HAS_HW_WINDOW
#define maco_set_window(x1, y1, x2, y2) ((void)(x1), (void)(y1), (void)(x2), (void)(y2))
#else
void maco_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2);
#endif
#ifndef MACO_HAS_HW_REVERB
#define maco_set_reverb(depth) ((void)(depth))
#else
void maco_set_reverb(uint8_t depth);
#endif
#ifndef MACO_HAS_HW_AUDIO_PAN
#define maco_set_audio_pan(handle, pan) ((void)(handle), (void)(pan))
#else
void maco_set_audio_pan(int16_t handle, int16_t pan);
#endif

#endif
