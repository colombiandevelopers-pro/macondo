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
    uint8_t world;
#if !defined(MACONDO_PS1) && !defined(MACONDO_PVS) && !defined(MACONDO_SGDK) && !defined(MACONDO_GBA) && !defined(MACONDO_EXPERIMENTAL_CONSOLE)
    char text_snapshot[64];
#endif
} VmFrameDraw;

/* Deferred extended sprite draw (draw_sprite_ex): script events run before
   hal_begin_frame, so the call is replayed when the frame is rendered. */
typedef struct {
    uint16_t id;
    int16_t x;
    int16_t y;
    uint8_t flip;
    int16_t sx;
    int16_t sy;
    int16_t angle;
    uint8_t alpha;
} VmFrameSpriteEx;

#define VM_BACKGROUND_LAYERS 4

/* Scripted tilemaps are a desktop feature. Keep the cells out of the small
   console VM images; their compiler rejects the tilemap builtins anyway. */
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_PS1) || defined(MACONDO_GBA)
#define VM_SCRIPT_MAP_W 1
#define VM_SCRIPT_MAP_H 1
#define VM_HAS_SCRIPT_MAPS 0
#else
#define VM_SCRIPT_MAP_W 192
#define VM_SCRIPT_MAP_H 32
#define VM_HAS_SCRIPT_MAPS 1
#endif

/* Target profile simulation (desktop only). macorun --profile-spec makes the
   desktop VM apply the budget of a native export (tools/target_profiles.py):
   entity slots, array cells, logical view/camera and missing features, and
   reports every place where the console would behave differently. */
#if defined(MACONDO_PVS) || defined(MACONDO_SGDK) || defined(MACONDO_PS1) || \
    defined(MACONDO_GBA) || defined(MACONDO_EXPERIMENTAL_CONSOLE)
#define VM_HAS_PROFILE 0
#else
#define VM_HAS_PROFILE 1
#endif

#if VM_HAS_PROFILE
#define VM_FEATURE_STRINGS     0x0001u
#define VM_FEATURE_BACKGROUND  0x0002u
#define VM_FEATURE_SCROLL      0x0004u
#define VM_FEATURE_SCRIPT_MAP  0x0008u
#define VM_FEATURE_MAP_OVERLAY 0x0010u
#define VM_FEATURE_SAVE        0x0020u
#define VM_FEATURE_MODE        0x0040u
#define VM_FEATURE_ALL         0x007Fu

/* One-shot warning identifiers (bit index in VmProfile.warned). */
enum {
    VM_WARN_SPAWN_FULL = 0,
    VM_WARN_ARRAY_BUDGET,
    VM_WARN_ARRAY_RANGE,
    VM_WARN_OFFSCREEN,
    VM_WARN_SPRITES_LINE,
    VM_WARN_SPRITES_FRAME,
    VM_WARN_STRINGS,
    VM_WARN_BACKGROUND,
    VM_WARN_SCROLL,
    VM_WARN_SCRIPT_MAP,
    VM_WARN_SAVE,
    VM_WARN_MODE,
    VM_WARN_EVENT_CUT,
    VM_WARN_CPU,
    VM_WARN_COUNT
};

typedef struct {
    bool enabled;
    char name[16];
    uint16_t max_entities;      /* usable pool slots (MACO_MAX_ENTITIES) */
    uint16_t array_cells;       /* array cell budget of the export */
    int16_t view_w, view_h;     /* MACO_VIEW_W/H */
    int16_t cam_y;              /* MACO_CAM_Y, applied in tiled mode */
    uint8_t hz;
    uint8_t sprites_per_line;   /* 0 = no limit */
    uint16_t sprites_per_frame; /* 0 = no limit */
    uint16_t features;          /* VM_FEATURE_* */
    uint32_t warned;
    uint32_t frame;
    uint16_t peak_entities;
    uint32_t rejected_spawns;
    uint32_t array_faults;
    uint16_t peak_line_sprites;
    uint16_t peak_frame_sprites;
    /* Script cost estimate: P-code instructions executed per frame. The AOT
       code is faster than the VM, but the count still ranks the heavy frames;
       ops_budget is the rough per-frame figure of the target (0 = none). */
    uint32_t frame_ops;
    uint32_t peak_frame_ops;
    uint32_t ops_budget;
    uint32_t warning_count[VM_WARN_COUNT];
} VmProfile;

/* Map edits on a preloaded Tiled level without map_create(): the same sparse
   patch table as the native overlay runtime (maco_core.c, MACO_MAP_OVERLAY),
   40x15 cells, at most 64 patched cells. Tiles 0xFF/solid 0xFF mean "unset".
   Without a target profile the desktop accepts wider Tiled levels (up to 255
   columns) and up to VM_OVERLAY_CAPACITY patches. */
#define VM_OVERLAY_PATCHES 64
#define VM_OVERLAY_CAPACITY 255
typedef struct {
    uint8_t x[VM_OVERLAY_CAPACITY], y[VM_OVERLAY_CAPACITY];
    uint8_t tile[VM_OVERLAY_CAPACITY], solid[VM_OVERLAY_CAPACITY], event[VM_OVERLAY_CAPACITY];
    uint8_t count;
    bool active;
} VmMapOverlay;

/* Optional desktop HAL services (NULL in headless tests). */
typedef struct {
    int16_t (*base_tile)(uint8_t level, int16_t tx, int16_t ty); /* Tiled cell, 0 = empty */
    void (*overlay_tile)(int16_t tx, int16_t ty, int16_t tile);  /* tile < 0: clear all patches */
    int16_t (*map_width_px)(uint8_t level);                      /* Tiled level width, 0 = unknown */
} VmDesktopHooks;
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
    bool platform_native_physics; /* platform_physics(1): match maco_core.c */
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
    VmFrameSpriteEx frame_sprites_ex[MAX_FRAME_DRAWS];
    uint8_t frame_sprite_ex_count;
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
#if VM_HAS_PROFILE
    VmProfile profile;
    VmMapOverlay overlay;
    VmDesktopHooks hooks;
#endif
} MacondoVM;

void vm_init(MacondoVM* vm);
bool vm_load_pcode(MacondoVM* vm, const char* filename);
int16_t vm_spawn(MacondoVM* vm, uint8_t type_id, int16_t x, int16_t y);
void vm_step_frame(MacondoVM* vm);
void vm_render_frame(MacondoVM* vm);
void vm_set_save_path(const char* path);
#if VM_HAS_PROFILE
/* Parse "name=gb;entities=8;arrays=64;view=160x144;cam_y=96;hz=60;spl=10;
   sprites=40;features=text,tilemap,..." and enable the simulation. */
bool vm_profile_configure(MacondoVM* vm, const char* spec);
/* Static checks after vm_load_pcode (array budget). */
void vm_profile_check_program(MacondoVM* vm);
/* Print the session summary (peaks, rejected spawns, warnings). */
void vm_profile_report(const MacondoVM* vm);
#endif
#ifdef MACONDO_NATIVE_PLUGINS
bool vm_load_native_libraries(MacondoVM* vm, const char* game_path);
void vm_unload_native_libraries(MacondoVM* vm);
#endif

#endif /* VM_H */
