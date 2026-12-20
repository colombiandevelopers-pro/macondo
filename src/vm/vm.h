/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#ifndef VM_H
#define VM_H

#include "bytecode.h"
#ifdef MACONDO_PVS
#include <snes.h>
#elif defined(MACONDO_SGDK)
#include <genesis.h>
#else
#include <stdbool.h>
#endif

#if defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_GBA) || defined(MACONDO_EXPERIMENTAL_CONSOLE) || defined(MACONDO_PS1)
#define MAX_FRAME_DRAWS 64
#else
#define MAX_FRAME_DRAWS 128
#endif
#ifdef MACONDO_NATIVE_PLUGINS
#include "native_plugin.h"
typedef struct {
    void* handle;
    void* state;
    const MacondoPluginV1* api;
} VmNativeLibrary;
typedef struct {
    MacondoNativeFunction call;
    void* state;
} VmNativeSymbol;
#endif

typedef enum {
    PROP_X = 0,
    PROP_Y,
    PROP_GRAPH,
    PROP_FLIP,
    PROP_V0,
    PROP_V1,
    PROP_COUNT
} EntityProp;

typedef struct {
    int16_t props[PROP_COUNT];
    int16_t velocity_y;
    uint16_t generation; /* detects slot reuse while an event is executing */
    uint8_t type_id;
    bool    active;
} Entity;

typedef struct {
    uint8_t kind;
    uint8_t id;
    int16_t x;
    int16_t y;
    int32_t snapshot;
    uint8_t has_snapshot;
} VmFrameDraw;

#define VM_BACKGROUND_LAYERS 4

/* Scripted tilemaps are a desktop feature. Keep the cells out of the small
   console VM images; their compiler rejects the tilemap builtins anyway. */
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_PS1) || defined(MACONDO_GBA)
#define VM_SCRIPT_MAP_W 1
#define VM_SCRIPT_MAP_H 1
#define VM_HAS_SCRIPT_MAPS 0
#else
#define VM_SCRIPT_MAP_W 64
#define VM_SCRIPT_MAP_H 32
#define VM_HAS_SCRIPT_MAPS 1
#endif

typedef struct {
    uint32_t code[MAX_CODE_SIZE];
    PCodeHeader header;
    Entity pool[MAX_ENTITIES];
    uint16_t pool_count;
    int16_t shared_regs[NUM_REGS];
#if MACONDO_ARRAY_CELLS > 0
    int16_t array_cells[MACONDO_ARRAY_CELLS];
#endif
    int16_t score;
    bool world_started;
    uint8_t spawn_depth;
    uint8_t platform_level;
    bool resources_prepared;
    uint8_t resource_loaded[(MAX_ASSETS + 7) / 8];
    bool tilemap_enabled;
    uint16_t background_id;
    uint16_t background_ids[VM_BACKGROUND_LAYERS];
    uint8_t background_count;
    VmFrameDraw frame_draws[MAX_FRAME_DRAWS];
    uint8_t frame_draw_count;
#if MACONDO_ARRAY_CELLS > 0
    VmFrameDraw frame_sprites[MAX_FRAME_DRAWS];
    uint8_t frame_sprite_count;
#endif
    uint32_t random_state;
    uint16_t benchmark_start_tick;
    uint16_t benchmark_frames;
    uint16_t benchmark_fps;
    uint16_t benchmark_draw_calls;
    uint16_t culled_sprites;
    bool benchmark_started;
    bool scroll_active;
    uint8_t scroll_type;
    uint8_t sprite_ready[32]; /* cached bitmask: bit set = sprite id drawable */
    bool sprite_ready_dirty;
    bool has_tiled_cached;
    bool has_tiled_dirty;
    uint16_t map_cells[VM_SCRIPT_MAP_W * VM_SCRIPT_MAP_H];
    uint8_t map_solid[VM_SCRIPT_MAP_W * VM_SCRIPT_MAP_H];
    uint8_t map_events[VM_SCRIPT_MAP_W * VM_SCRIPT_MAP_H];
    uint8_t map_width, map_height;
    bool map_active;
#ifdef MACONDO_NATIVE_PLUGINS
    VmNativeLibrary native_libraries[MAX_NATIVE_LIBRARIES];
    VmNativeSymbol native_symbols[MAX_NATIVE_SYMBOLS];
#endif
} MacondoVM;

void vm_init(MacondoVM* vm);
bool vm_load_pcode(MacondoVM* vm, const char* filename);
int16_t vm_spawn(MacondoVM* vm, uint8_t type_id, int16_t x, int16_t y);
void vm_step_frame(MacondoVM* vm);
void vm_render_frame(MacondoVM* vm);
void vm_set_save_path(const char* path);
#ifdef MACONDO_NATIVE_PLUGINS
bool vm_load_native_libraries(MacondoVM* vm, const char* game_path);
void vm_unload_native_libraries(MacondoVM* vm);
#endif

#endif /* VM_H */
