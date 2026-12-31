/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#if defined(__APPLE__)
#ifndef _DARWIN_C_SOURCE
#define _DARWIN_C_SOURCE
#endif
#elif !defined(_WIN32)
#define _GNU_SOURCE
#endif
#include "hal_gfx.h"
#include "hal_raycast.h"
#include "hal_raylib_profile.h"
#include "../ports/common/mode7.h"
#include "raylib.h"
#include "rlgl.h"
#include "raymath.h"
#include "m8t_wave.h"
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#define NOUSER
#include <windows.h>
#else
#include <dirent.h>
#include <errno.h>
#include <limits.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

#define HAL_RESOURCE_PATH 512
#define MAX_REGISTERED_ASSETS 128
#define HAL_ATLAS_MAX_SIZE 4096
#ifndef HAL_ATLAS_REBUILD_BUDGET
#define HAL_ATLAS_REBUILD_BUDGET (128u * 1024u * 1024u)
#endif
/* Sprites per instanced draw call; the queue flushes when full, so this is
   the batch size rather than a hard cap. */
/* Desktop runtime accepts asset IDs up to 127 while the compact P-code
   header keeps its 64-slot VM texture budget. */
#ifndef HAL_MAX_TEXTURES
#define HAL_MAX_TEXTURES 128
#endif
#define HAL_MAX_INSTANCES 32768
#define HAL_DESKTOP_MAX_SPRITES 32768
#define HAL_MAP_WIDTH 640
#define HAL_MAP_HEIGHT 240

/* Optional VM-owned runtime map (procedural tilemap scripts). */
static const uint16_t* script_map_cells;
static const uint8_t* script_map_solid;
static uint8_t script_map_width, script_map_height;

/* Optional tileset image for script maps.  A script binds it with
   load_resource(tile, ID); cell values are Tiled GIDs (1-based), exactly like
   the Tiled maps used by the native console ports. */
static Texture2D script_tileset_tex;
static bool script_tileset_ready;
static int script_tileset_columns;

/* Static Tiled maps (ASSET tiled) rendered on the desktop with the same
   JSON/TSJ/tileset resources used by the native console exports. */
/* Console exports use 40x15 maps; the desktop also accepts wider Tiled levels
   (up to 255 columns) for desktop-only content. */
#define HAL_MAX_TILED_MAPS 64
#define HAL_TILED_MAX_COLUMNS 255
#define HAL_TILED_MAX_CELLS (HAL_TILED_MAX_COLUMNS * 15)
#define HAL_TILED_MAX_SOLID_IDS 1024
typedef struct {
    bool loaded;
    bool use_script_tileset;
    Texture2D texture;
    uint16_t width, height, columns;
    uint16_t first_gid;
    /* Tile ids (relative to first_gid) whose Tiled property "solid" is true,
       read exactly like tools/make_native_8bit_assets.py so desktop collision
       uses the same solid table as the console exports. */
    uint8_t solid_ids[HAL_TILED_MAX_SOLID_IDS / 8];
    uint16_t cells[HAL_TILED_MAX_CELLS];
} DesktopTiledMap;
static DesktopTiledMap tiled_maps[HAL_MAX_TILED_MAPS];
static int tiled_map_count = 0;

static void release_tiled_map(DesktopTiledMap* map) {
    if (!map) return;
    if (map->texture.id) UnloadTexture(map->texture);
    memset(map, 0, sizeof(*map));
}
static bool draw_loaded_tiled_map(int16_t scroll_x, uint8_t map_id);

void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height) {
    script_map_cells = cells;
    script_map_solid = solid;
    script_map_width = width;
    script_map_height = height;
}

void hal_script_map_clear(void) {
    script_map_cells = NULL;
    script_map_solid = NULL;
    script_map_width = script_map_height = 0;
}

typedef struct {
    Texture2D tex;
    Image image;          /* CPU copy, released while the atlas is valid */
    Rectangle atlas_rect;
    float u0, v0, u1, v1;
    int width, height;
    char path[HAL_RESOURCE_PATH];
    bool loaded;
    bool has_image;
    bool atlas_member;
    bool video;
} SpriteSlot;

typedef struct {
    Sound snd;
    bool loaded;
    int16_t handle;
} SoundSlot;

typedef struct PackedResource PackedResource;
typedef struct {
    Music music;
    bool loaded;
    int16_t handle;
    PackedResource* source; /* only retained when the temp-file route fails */
    unsigned char* tone_wave; /* backing storage for an in-memory .m8t fallback */
    char temp_path[HAL_RESOURCE_PATH];
} MusicSlot;

struct PackedResource {
    char path[HAL_RESOURCE_PATH];
    unsigned char* data;
    size_t size;
    long offset;
    size_t stored_size;
    uint16_t refs;
    bool archived;
    bool compressed;
};

typedef struct {
    uint16_t id;
    uint8_t type;
    char path[HAL_RESOURCE_PATH];
} RegisteredAsset;

static SpriteSlot sprite_table[HAL_MAX_TEXTURES];
static SoundSlot  sound_table[MAX_SOUNDS];
static MusicSlot  music_table[MAX_MUSIC];
static PackedResource packed_resources[MAX_PACKED_RESOURCES];
static uint16_t packed_resource_count = 0;
static char packed_archive_path[HAL_RESOURCE_PATH];
static char resource_base[HAL_RESOURCE_PATH];
static RegisteredAsset registered_assets[MAX_REGISTERED_ASSETS];
static uint16_t registered_asset_count = 0;
static bool audio_ready = false;
typedef struct { Font font; bool loaded; } FontSlot;
static FontSlot font_table[HAL_MAX_TEXTURES];
static uint16_t active_font_id;
static uint8_t hal_text_color = 1;
static Color fade_color = BLACK;
static float fade_alpha = 0.0f;
static float fade_target = 0.0f;
static float fade_step = 0.0f;
static uint16_t fade_frames_left = 0;

static int16_t virtual_width = 320;
static int16_t virtual_height = 240;
/* Target-profile simulation (macorun --profile-spec): vertical crop of the
   640x240 tiled world, the same MACO_CAM_Y used by the native exports. */
static int16_t profile_camera_y = 0;
static RenderTexture2D screen_target;
static bool screen_target_ready = false;

static uint8_t render_mode = HAL_RENDER_ATLAS;
static Texture2D atlas_texture;
static bool atlas_ready = false;
static bool atlas_dirty = false;
static int atlas_width = 0;
static int atlas_height = 0;
static uint64_t atlas_peak_estimate_bytes;

typedef struct { float x, y, w, h, u0, v0, u1, v1; } SpriteInstance;
static SpriteInstance* instances = NULL;
static int instance_count = 0;
static Shader instance_shader;
static int instance_mvp_loc = -1;
static int instance_tex_loc = -1;
static unsigned int instance_vao = 0;
static unsigned int instance_corner_vbo = 0;
static unsigned int instance_vbo = 0;
static bool instancing_ready = false;

static struct {
    bool active;
    uint8_t type;
    uint16_t id;
    int16_t speed_x, speed_y;
    int32_t x, y;
} scroll_layer;

static const char* instance_vs =
    "#version 330\n"
    "layout(location = 0) in vec2 inCorner;\n"
    "layout(location = 1) in vec4 inRect;\n"
    "layout(location = 2) in vec4 inUv;\n"
    "uniform mat4 mvp;\n"
    "out vec2 fragUv;\n"
    "void main() {\n"
    "    fragUv = mix(inUv.xy, inUv.zw, inCorner);\n"
    "    gl_Position = mvp * vec4(inRect.xy + inCorner * inRect.zw, 0.0, 1.0);\n"
    "}\n";
static const char* instance_fs =
    "#version 330\n"
    "in vec2 fragUv;\n"
    "uniform sampler2D atlas;\n"
    "out vec4 finalColor;\n"
    "void main() {\n"
    "    vec4 color = texture(atlas, fragUv);\n"
    "    if (color.a < 0.01) discard;\n"
    "    finalColor = color;\n"
    "}\n";

static PackedResource* find_packed_resource(const char* path) {
    if (!path) return NULL;
    for (uint16_t i = 0; i < packed_resource_count; i++)
        if (strcmp(packed_resources[i].path, path) == 0) return &packed_resources[i];
    return NULL;
}

static PackedResource* acquire_packed_resource(const char* path) {
    PackedResource* resource = find_packed_resource(path);
    if (!resource) return NULL;
    if (!resource->data && resource->archived) {
        FILE* file = fopen(packed_archive_path, "rb");
        if (!file) return NULL;
        unsigned char* stored = (unsigned char*)malloc(resource->stored_size);
        if (!stored) { fclose(file); return NULL; }
        bool ok = fseek(file, resource->offset, SEEK_SET) == 0 &&
                  fread(stored, 1, resource->stored_size, file) == resource->stored_size;
        fclose(file);
        if (!ok) { free(stored); return NULL; }
        unsigned char* decoded = NULL;
        int decoded_size = 0;
        if (resource->compressed) {
            decoded = DecompressData(stored, (int)resource->stored_size, &decoded_size);
        } else if (resource->size <= 0x7fffffffu) {
            decoded = (unsigned char*)MemAlloc((int)resource->size);
            if (decoded) {
                memcpy(decoded, stored, resource->size);
                decoded_size = (int)resource->size;
            }
        }
        free(stored);
        if (!decoded || decoded_size < 0 || (size_t)decoded_size != resource->size) {
            if (decoded) MemFree(decoded);
            return NULL;
        }
        resource->data = decoded;
    }
    if (!resource->data || resource->refs == UINT16_MAX) return NULL;
    resource->refs++;
    return resource;
}

static void release_packed_resource(PackedResource* resource) {
    if (!resource || !resource->refs) return;
    resource->refs--;
    if (!resource->refs && resource->archived) {
        MemFree(resource->data);
        resource->data = NULL;
    }
}

static void remove_music_temp_file(char* path);

static void release_music_slot(MusicSlot* slot) {
    if (!slot) return;
    if (slot->loaded) {
        StopMusicStream(slot->music);
        UnloadMusicStream(slot->music);
        slot->loaded = false;
    }
    release_packed_resource(slot->source);
    slot->source = NULL;
    free(slot->tone_wave);
    slot->tone_wave = NULL;
    remove_music_temp_file(slot->temp_path);
    slot->handle = 0;
}

static const char* file_extension(const char* path) {
    const char* dot = path ? strrchr(path, '.') : NULL;
    return dot ? dot : "";
}

void hal_set_resource_base(const char* pcode_path) {
    resource_base[0] = '\0';
    if (!pcode_path) return;
    const char* slash = strrchr(pcode_path, '/');
    const char* backslash = strrchr(pcode_path, '\\');
    if (!slash || (backslash && backslash > slash)) slash = backslash;
    if (!slash) return;
    size_t length = (size_t)(slash - pcode_path + 1);
    if (length >= sizeof(resource_base)) {
        printf("[HAL] Warning: P-code resource directory is too long.\n");
        return;
    }
    memcpy(resource_base, pcode_path, length);
    resource_base[length] = '\0';
}

/* Packed resources retain their declared names. For loose files prefer the
   P-code's directory, then preserve legacy paths relative to the process cwd. */
static const char* loose_resource_path(const char* path, char* result, size_t capacity) {
    if (!path || !*path || !*resource_base || path[0] == '/' || path[0] == '\\' ||
        (path[0] && path[1] == ':')) return path;
    int length = snprintf(result, capacity, "%s%s", resource_base, path);
    if (length < 0 || (size_t)length >= capacity) return path;
    FILE* file = fopen(result, "rb");
    if (!file) return path;
    fclose(file);
    return result;
}

static bool is_m8t_path(const char* path) {
    const char* ext = file_extension(path);
    return strlen(ext) == 4 && ext[0] == '.' && tolower((unsigned char)ext[1]) == 'm' &&
           ext[2] == '8' && tolower((unsigned char)ext[3]) == 't';
}

static bool safe_music_extension(const char* extension) {
    if (!extension || extension[0] != '.' || !extension[1] || strlen(extension) > 12) return false;
    for (const char* p = extension + 1; *p; p++)
        if (!isalnum((unsigned char)*p)) return false;
    return true;
}

static bool get_music_temp_directory(char* directory, size_t capacity) {
#ifdef _WIN32
    DWORD length = GetTempPathA((DWORD)capacity, directory);
    return length && length < capacity;
#else
    const char* value = getenv("TMPDIR");
    if (!value || !*value) value = "/tmp";
    int length = snprintf(directory, capacity, "%s", value);
    return length >= 0 && (size_t)length < capacity;
#endif
}

static bool parse_music_temp_pid(const char* name, unsigned long* pid) {
    static const char prefix[] = "maco-music-";
    if (strncmp(name, prefix, sizeof(prefix) - 1) != 0) return false;
    errno = 0;
    char* end = NULL;
    unsigned long value = strtoul(name + sizeof(prefix) - 1, &end, 10);
    if (errno || end == name + sizeof(prefix) - 1 || *end != '-') return false;
    *pid = value;
    return true;
}

static void cleanup_orphan_music_temp_files(void) {
    char directory[HAL_RESOURCE_PATH];
    if (!get_music_temp_directory(directory, sizeof(directory))) return;
#ifdef _WIN32
    char pattern[HAL_RESOURCE_PATH];
    size_t length = strlen(directory);
    const char* separator = length && directory[length - 1] != '\\' && directory[length - 1] != '/' ? "\\" : "";
    if (snprintf(pattern, sizeof(pattern), "%s%smaco-music-*-*", directory, separator) >= (int)sizeof(pattern)) return;
    WIN32_FIND_DATAA data;
    HANDLE search = FindFirstFileA(pattern, &data);
    if (search == INVALID_HANDLE_VALUE) return;
    do {
        unsigned long process_id;
        if ((data.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) ||
            !parse_music_temp_pid(data.cFileName, &process_id) || !process_id ||
            process_id == (unsigned long)GetCurrentProcessId()) continue;
        HANDLE process = OpenProcess(SYNCHRONIZE, FALSE, (DWORD)process_id);
        bool dead = false;
        if (process) {
            dead = WaitForSingleObject(process, 0) == WAIT_OBJECT_0;
            CloseHandle(process);
        } else if (GetLastError() == ERROR_INVALID_PARAMETER) dead = true;
        if (dead) {
            char path[HAL_RESOURCE_PATH];
            int path_length = snprintf(path, sizeof(path), "%s%s%s", directory, separator, data.cFileName);
            if (path_length >= 0 && (size_t)path_length < sizeof(path)) DeleteFileA(path);
        }
    } while (FindNextFileA(search, &data));
    FindClose(search);
#else
    DIR* entries = opendir(directory);
    if (!entries) return;
    struct dirent* item;
    while ((item = readdir(entries)) != NULL) {
        unsigned long process_id;
        if (!parse_music_temp_pid(item->d_name, &process_id)) continue;
        if (process_id > (unsigned long)INT_MAX) {
            char path[HAL_RESOURCE_PATH];
            if (snprintf(path, sizeof(path), "%s/%s", directory, item->d_name) < (int)sizeof(path)) unlink(path);
            continue;
        }
        if ((pid_t)process_id == getpid()) continue;
        if (kill((pid_t)process_id, 0) != 0 && errno == ESRCH) {
            char path[HAL_RESOURCE_PATH];
            if (snprintf(path, sizeof(path), "%s/%s", directory, item->d_name) < (int)sizeof(path)) unlink(path);
        }
    }
    closedir(entries);
#endif
}

static bool write_music_temp_file(const char* extension, const unsigned char* data,
                                  size_t size, char* result, size_t capacity) {
    if (!safe_music_extension(extension) || !data || !size || !result || capacity == 0) return false;
    result[0] = '\0';
#ifdef _WIN32
    char directory[MAX_PATH], temporary[MAX_PATH], final_path[MAX_PATH];
    DWORD directory_length = GetTempPathA((DWORD)sizeof(directory), directory);
    if (!directory_length || directory_length >= sizeof(directory) ||
        !GetTempFileNameA(directory, "mco", 0, temporary)) return false;
    char* base = strrchr(temporary, '\\');
    if (!base) base = strrchr(temporary, '/');
    base = base ? base + 1 : temporary;
    char* dot = strrchr(base, '.');
    size_t dir_length = strlen(directory);
    const char* separator = dir_length && directory[dir_length - 1] != '\\' &&
                            directory[dir_length - 1] != '/' ? "\\" : "";
    int final_length = dot ? snprintf(final_path, sizeof(final_path),
                                      "%s%smaco-music-%lu-%.*s%s", directory, separator,
                                      (unsigned long)GetCurrentProcessId(),
                                      (int)(dot - base), base, extension) : -1;
    if (!dot || final_length < 0 || final_length >= (int)sizeof(final_path) ||
        !MoveFileA(temporary, final_path)) {
        DeleteFileA(temporary);
        return false;
    }
    FILE* file = fopen(final_path, "wb");
    if (!file) { DeleteFileA(final_path); return false; }
    size_t written = fwrite(data, 1, size, file);
    int close_result = fclose(file);
    if (written != size || close_result != 0) { DeleteFileA(final_path); return false; }
    if (strlen(final_path) >= capacity) { DeleteFileA(final_path); return false; }
    strcpy(result, final_path);
    return true;
#else
    const char* directory = getenv("TMPDIR");
    if (!directory || !*directory) directory = "/tmp";
    char pattern[HAL_RESOURCE_PATH];
    int length = snprintf(pattern, sizeof(pattern), "%s/maco-music-%lu-XXXXXX%s",
                          directory, (unsigned long)getpid(), extension);
    if (length < 0 || (size_t)length >= sizeof(pattern) || (size_t)length >= capacity) return false;
    int descriptor = mkstemps(pattern, (int)strlen(extension));
    if (descriptor < 0) return false;
    FILE* file = fdopen(descriptor, "wb");
    if (!file) { close(descriptor); unlink(pattern); return false; }
    size_t written = fwrite(data, 1, size, file);
    int close_result = fclose(file);
    if (written != size || close_result != 0) { unlink(pattern); return false; }
    strcpy(result, pattern);
    return true;
#endif
}

static void remove_music_temp_file(char* path) {
    if (path && path[0]) {
        remove(path);
        path[0] = '\0';
    }
}

static unsigned char* load_m8t_wave(const char* path, PackedResource* packed, int* size) {
    if (packed) return m8t_make_wave(packed->data, packed->size, size);
    char resolved[HAL_RESOURCE_PATH];
    int length = 0;
    unsigned char* data = LoadFileData(loose_resource_path(path, resolved, sizeof(resolved)), &length);
    if (!data || length <= 0) {
        if (data) UnloadFileData(data);
        return NULL;
    }
    unsigned char* wave = m8t_make_wave(data, (size_t)length, size);
    UnloadFileData(data);
    return wave;
}

bool hal_register_resource(const char* path, unsigned char* data, size_t size) {
    if (!path || !*path || !data || size == 0 || strlen(path) >= HAL_RESOURCE_PATH)
        return false;
    for (uint16_t i = 0; i < packed_resource_count; i++) {
        if (strcmp(packed_resources[i].path, path) == 0) {
            if (packed_resources[i].refs) return false;
            MemFree(packed_resources[i].data);
            packed_resources[i].data = data;
            packed_resources[i].size = size;
            packed_resources[i].archived = false;
            packed_resources[i].stored_size = 0;
            packed_resources[i].compressed = false;
            return true;
        }
    }
    if (packed_resource_count >= MAX_PACKED_RESOURCES) return false;
    PackedResource* resource = &packed_resources[packed_resource_count++];
    strcpy(resource->path, path);
    resource->data = data;
    resource->size = size;
    return true;
}

bool hal_register_resource_archive(const char* path, const char* archive, long offset,
                                   size_t stored_size, size_t original_size, bool compressed) {
    if (!path || !*path || !archive || !*archive || offset < 0 || !stored_size ||
        stored_size > 0x7fffffffu || !original_size || original_size > 0x7fffffffu ||
        strlen(path) >= HAL_RESOURCE_PATH ||
        strlen(archive) >= HAL_RESOURCE_PATH) return false;
    if (*packed_archive_path && strcmp(packed_archive_path, archive) != 0) return false;
    PackedResource* resource = find_packed_resource(path);
    if (resource && resource->refs) return false;
    if (!resource) {
        if (packed_resource_count >= MAX_PACKED_RESOURCES) return false;
        resource = &packed_resources[packed_resource_count++];
    } else if (resource->data) MemFree(resource->data);
    memset(resource, 0, sizeof(*resource));
    strcpy(resource->path, path);
    strcpy(packed_archive_path, archive);
    resource->size = original_size;
    resource->offset = offset;
    resource->stored_size = stored_size;
    resource->archived = true;
    resource->compressed = compressed;
    return true;
}

void hal_register_asset(uint16_t id, uint8_t type, const char* path) {
    if (!path || strlen(path) >= HAL_RESOURCE_PATH) return;
    for (uint16_t i = 0; i < registered_asset_count; i++) {
        if (registered_assets[i].id == id && registered_assets[i].type == type) {
            strcpy(registered_assets[i].path, path);
            return;
        }
    }
    if (registered_asset_count >= MAX_REGISTERED_ASSETS) return;
    RegisteredAsset* asset = &registered_assets[registered_asset_count++];
    asset->id = id;
    asset->type = type;
    strcpy(asset->path, path);
}

static Color get_retro_color(uint8_t id) {
    switch (id) {
        case 1: return WHITE;
        case 2: return SKYBLUE;
        case 3: return RED;
        case 4: return YELLOW;
        case 5: return GREEN;
        default: return LIGHTGRAY;
    }
}

static void init_instancing(void) {
    /* Same winding as raylib quads (TL, BL, BR / TL, BR, TR) so back-face culling keeps them. */
    static const float corners[12] = {0, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0};
    instancing_ready = false;
    instances = (SpriteInstance*)malloc(sizeof(SpriteInstance) * HAL_MAX_INSTANCES);
    if (!instances) return;
    instance_shader = LoadShaderFromMemory(instance_vs, instance_fs);
    if (!IsShaderValid(instance_shader) || instance_shader.id == rlGetShaderIdDefault()) {
        printf("[HAL] Instanced sprite shader unavailable; using the atlas batch.\n");
        return;
    }
    instance_mvp_loc = GetShaderLocation(instance_shader, "mvp");
    instance_tex_loc = GetShaderLocation(instance_shader, "atlas");
    instance_vao = rlLoadVertexArray();
    if (!instance_vao) return;
    rlEnableVertexArray(instance_vao);
    instance_corner_vbo = rlLoadVertexBuffer(corners, sizeof(corners), false);
    rlSetVertexAttribute(0, 2, RL_FLOAT, false, 0, 0);
    rlEnableVertexAttribute(0);
    instance_vbo = rlLoadVertexBuffer(NULL, (int)(sizeof(SpriteInstance) * HAL_MAX_INSTANCES), true);
    rlSetVertexAttribute(1, 4, RL_FLOAT, false, sizeof(SpriteInstance), 0);
    rlEnableVertexAttribute(1);
    rlSetVertexAttributeDivisor(1, 1);
    rlSetVertexAttribute(2, 4, RL_FLOAT, false, sizeof(SpriteInstance), 4 * sizeof(float));
    rlEnableVertexAttribute(2);
    rlSetVertexAttributeDivisor(2, 1);
    rlDisableVertexArray();
    rlDisableVertexBuffer();
    instancing_ready = true;
}

static void shutdown_instancing(void) {
    if (instance_vbo) rlUnloadVertexBuffer(instance_vbo);
    if (instance_corner_vbo) rlUnloadVertexBuffer(instance_corner_vbo);
    if (instance_vao) rlUnloadVertexArray(instance_vao);
    if (IsShaderValid(instance_shader)) UnloadShader(instance_shader);
    instance_vbo = instance_corner_vbo = instance_vao = 0;
    memset(&instance_shader, 0, sizeof(instance_shader));
    free(instances);
    instances = NULL;
    instance_count = 0;
    instancing_ready = false;
}

static void release_sprite_texture(SpriteSlot* slot);
static Image load_sprite_image(const char* filepath);

/* Shelf-pack every loaded sprite into a candidate rectangle array. */
static bool pack_atlas(int width, int height, Rectangle* rectangles) {
    int x = 1, y = 1, row_height = 0;
    memset(rectangles, 0, sizeof(Rectangle) * HAL_MAX_TEXTURES);
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        int w = slot->width, h = slot->height;
        if (w + 2 > width || h + 2 > height) return false;
        if (x + w + 1 > width) { x = 1; y += row_height + 1; row_height = 0; }
        if (y + h + 1 > height) return false;
        rectangles[i] = (Rectangle){(float)x, (float)y, (float)w, (float)h};
        x += w + 1;
        if (h > row_height) row_height = h;
    }
    return true;
}

typedef struct { int width, height; } AtlasCandidate;

static int compare_atlas_candidates(const void* left, const void* right) {
    const AtlasCandidate* a = (const AtlasCandidate*)left;
    const AtlasCandidate* b = (const AtlasCandidate*)right;
    int area_a = a->width * a->height, area_b = b->width * b->height;
    if (area_a != area_b) return area_a < area_b ? -1 : 1;
    int shape_a = abs(a->width - a->height), shape_b = abs(b->width - b->height);
    return (shape_a > shape_b) - (shape_a < shape_b);
}

static void rebuild_atlas(void) {
    atlas_dirty = false;
    Rectangle* rectangles = (Rectangle*)calloc(HAL_MAX_TEXTURES, sizeof(*rectangles));
    if (!rectangles) return;
    AtlasCandidate candidates[25];
    size_t candidate_count = 0;
    for (int width = 256; width <= HAL_ATLAS_MAX_SIZE; width *= 2)
        for (int height = 256; height <= HAL_ATLAS_MAX_SIZE; height *= 2)
            candidates[candidate_count++] = (AtlasCandidate){width, height};
    qsort(candidates, candidate_count, sizeof(candidates[0]), compare_atlas_candidates);

    AtlasCandidate selected = {0, 0};
    for (size_t i = 0; i < candidate_count; i++) {
        if (pack_atlas(candidates[i].width, candidates[i].height, rectangles)) {
            selected = candidates[i];
            break;
        }
    }
    if (!selected.width) {
        free(rectangles);
        printf("[HAL] Warning: sprites exceed a %dx%d atlas; using per-texture draws.\n",
               HAL_ATLAS_MAX_SIZE, HAL_ATLAS_MAX_SIZE);
        return;
    }

    bool can_update_in_place = atlas_ready && selected.width == atlas_width && selected.height == atlas_height;
    for (int i = 0; i < HAL_MAX_TEXTURES && can_update_in_place; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        Rectangle next = rectangles[i];
        if ((slot->atlas_member &&
             (slot->atlas_rect.x != next.x || slot->atlas_rect.y != next.y ||
              slot->atlas_rect.width != next.width || slot->atlas_rect.height != next.height)) ||
            (!slot->atlas_member && !slot->has_image))
            can_update_in_place = false;
    }
    if (can_update_in_place) {
        uint64_t in_place_bytes = (uint64_t)atlas_width * atlas_height * 4;
        for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
            SpriteSlot* slot = &sprite_table[i];
            if (!slot->loaded) continue;
            uint64_t bytes = (uint64_t)slot->width * slot->height * 4;
            if (slot->has_image) in_place_bytes += bytes;
            if (slot->tex.id) in_place_bytes += bytes;
        }
        atlas_peak_estimate_bytes = in_place_bytes;
        if (in_place_bytes > HAL_ATLAS_REBUILD_BUDGET) {
            free(rectangles);
            printf("[HAL] Deferring atlas update: estimated peak %llu bytes exceeds %llu-byte budget.\n",
                   (unsigned long long)in_place_bytes, (unsigned long long)HAL_ATLAS_REBUILD_BUDGET);
            return;
        }
        rlDrawRenderBatchActive();
        printf("[HAL] Atlas update in place; estimated peak %llu MiB.\n",
               (unsigned long long)((in_place_bytes + 1024 * 1024 - 1) / (1024 * 1024)));
        for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
            SpriteSlot* slot = &sprite_table[i];
            if (!slot->loaded) continue;
            if (slot->has_image)
                UpdateTextureRec(atlas_texture, rectangles[i], slot->image.data);
            slot->atlas_rect = rectangles[i];
            {
                float inv_x = 1.0f / (float)atlas_width;
                float inv_y = 1.0f / (float)atlas_height;
                slot->u0 = rectangles[i].x * inv_x;
                slot->v0 = rectangles[i].y * inv_y;
                slot->u1 = (rectangles[i].x + rectangles[i].width) * inv_x;
                slot->v1 = (rectangles[i].y + rectangles[i].height) * inv_y;
            }
            slot->atlas_member = true;
            if (slot->has_image) {
                UnloadImage(slot->image);
                slot->image = (Image){0};
                slot->has_image = false;
            }
            if (!(scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id == i))
                release_sprite_texture(slot);
        }
        free(rectangles);
        return;
    }

    bool needs_old_image = false;
    uint64_t source_image_bytes = 0, temp_image_bytes = 0, individual_texture_bytes = 0;
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        if (slot->has_image) source_image_bytes += (uint64_t)slot->width * slot->height * 4;
        else if (slot->atlas_member && atlas_ready) needs_old_image = true;
        else if (slot->path[0]) {
            uint64_t bytes = (uint64_t)slot->width * slot->height * 4;
            if (bytes > temp_image_bytes) temp_image_bytes = bytes;
        } else {
            free(rectangles);
            printf("[HAL] Deferring atlas rebuild: a loaded sprite has no recoverable source.\n");
            return;
        }
        if (slot->tex.id) individual_texture_bytes += (uint64_t)slot->width * slot->height * 4;
    }
    uint64_t retained_image_bytes = source_image_bytes;
    for (uint16_t i = 0; i < packed_resource_count; i++)
        if (packed_resources[i].data) retained_image_bytes += packed_resources[i].size;
    /* ImageDraw may allocate a temporary crop/format conversion. Budget one
       additional atlas-sized copy and the largest per-sprite source. */
    uint64_t max_sprite_bytes = 0;
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        uint64_t bytes = (uint64_t)slot->width * slot->height * 4;
        if (bytes > max_sprite_bytes) max_sprite_bytes = bytes;
    }
    if (max_sprite_bytes > temp_image_bytes) temp_image_bytes = max_sprite_bytes;
    uint64_t old_area = atlas_ready ? (uint64_t)atlas_width * atlas_height : 0;
    uint64_t new_area = (uint64_t)selected.width * selected.height;
    uint64_t peak_bytes = retained_image_bytes + temp_image_bytes * 2 + individual_texture_bytes +
                          new_area * 8 + old_area * 4 + (needs_old_image ? old_area * 8 : 0);
    atlas_peak_estimate_bytes = peak_bytes;
    if (peak_bytes > HAL_ATLAS_REBUILD_BUDGET) {
        free(rectangles);
        printf("[HAL] Deferring atlas rebuild: estimated peak %llu bytes exceeds %llu-byte budget.\n",
               (unsigned long long)peak_bytes, (unsigned long long)HAL_ATLAS_REBUILD_BUDGET);
        return;
    }

    Image old_atlas = {0};
    if (needs_old_image) {
        old_atlas = LoadImageFromTexture(atlas_texture);
        if (!old_atlas.data) { free(rectangles); return; }
    }
    Image next_atlas = GenImageColor(selected.width, selected.height, BLANK);
    if (!next_atlas.data) {
        if (old_atlas.data) UnloadImage(old_atlas);
        free(rectangles);
        return;
    }
    bool complete = true;
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        if (slot->has_image) {
            ImageDraw(&next_atlas, slot->image,
                      (Rectangle){0, 0, (float)slot->width, (float)slot->height},
                      rectangles[i], WHITE);
        } else if (old_atlas.data && slot->atlas_member) {
            ImageDraw(&next_atlas, old_atlas, slot->atlas_rect, rectangles[i], WHITE);
        } else if (slot->path[0]) {
            Image image = load_sprite_image(slot->path);
            if (!image.data) {
                complete = false;
                break;
            }
            ImageDraw(&next_atlas, image,
                      (Rectangle){0, 0, (float)slot->width, (float)slot->height},
                      rectangles[i], WHITE);
            UnloadImage(image);
        } else {
            complete = false;
            break;
        }
    }
    if (!complete) {
        UnloadImage(next_atlas);
        if (old_atlas.data) UnloadImage(old_atlas);
        free(rectangles);
        return;
    }

    rlDrawRenderBatchActive();
    Texture2D next_texture = LoadTextureFromImage(next_atlas);
    UnloadImage(next_atlas);
    if (!next_texture.id) {
        if (old_atlas.data) UnloadImage(old_atlas);
        free(rectangles);
        printf("[HAL] Atlas texture creation failed; keeping the previous atlas.\n");
        return;
    }
    SetTextureFilter(next_texture, TEXTURE_FILTER_POINT);
    printf("[HAL] Atlas rebuild %dx%d; estimated peak %llu MiB.\n",
           selected.width, selected.height,
           (unsigned long long)((atlas_peak_estimate_bytes + 1024 * 1024 - 1) / (1024 * 1024)));
    if (old_atlas.data) UnloadImage(old_atlas);
    if (atlas_ready) UnloadTexture(atlas_texture);
    atlas_texture = next_texture;
    atlas_width = selected.width;
    atlas_height = selected.height;
    atlas_ready = true;

    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        SpriteSlot* slot = &sprite_table[i];
        if (!slot->loaded) continue;
        slot->atlas_rect = rectangles[i];
        {
            float inv_x = 1.0f / (float)atlas_width;
            float inv_y = 1.0f / (float)atlas_height;
            slot->u0 = rectangles[i].x * inv_x;
            slot->v0 = rectangles[i].y * inv_y;
            slot->u1 = (rectangles[i].x + rectangles[i].width) * inv_x;
            slot->v1 = (rectangles[i].y + rectangles[i].height) * inv_y;
        }
        slot->atlas_member = true;
        if (slot->has_image) {
            UnloadImage(slot->image);
            slot->image = (Image){0};
            slot->has_image = false;
        }
        if (!(scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id == i))
            release_sprite_texture(slot);
    }
    free(rectangles);
}

static void flush_instances(void) {
    if (!instance_count) return;
    if (!instancing_ready || !atlas_ready) { instance_count = 0; return; }
    rlDrawRenderBatchActive();
    rlEnableShader(instance_shader.id);
    rlSetUniformMatrix(instance_mvp_loc, MatrixMultiply(rlGetMatrixModelview(), rlGetMatrixProjection()));
    int unit = 0;
    rlSetUniform(instance_tex_loc, &unit, RL_SHADER_UNIFORM_SAMPLER2D, 1);
    rlActiveTextureSlot(0);
    rlEnableTexture(atlas_texture.id);
    rlEnableVertexArray(instance_vao);
    rlUpdateVertexBuffer(instance_vbo, instances, (int)(sizeof(SpriteInstance) * instance_count), 0);
    rlDrawVertexArrayInstanced(0, 6, instance_count);
    rlDisableVertexArray();
    rlDisableTexture();
    rlDisableShader();
    instance_count = 0;
}

void hal_set_render_mode(uint8_t mode) {
    if (mode > HAL_RENDER_INSTANCED) return;
    flush_instances();
    rlDrawRenderBatchActive();
    render_mode = mode;
    if (render_mode == HAL_RENDER_INSTANCED && !instancing_ready) render_mode = HAL_RENDER_ATLAS;
    if (render_mode == HAL_RENDER_IMMEDIATE) {
        if (atlas_ready) {
            UnloadTexture(atlas_texture);
            atlas_texture = (Texture2D){0};
            atlas_ready = false;
            atlas_width = atlas_height = 0;
            for (int i = 0; i < HAL_MAX_TEXTURES; i++) sprite_table[i].atlas_member = false;
        }
    } else {
        for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
            if (scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id == i) continue;
            release_sprite_texture(&sprite_table[i]);
        }
        if (!atlas_ready) atlas_dirty = true;
    }
}

uint8_t hal_render_mode(void) { return render_mode; }
uint16_t hal_max_sprites(void) { return HAL_DESKTOP_MAX_SPRITES; }

static Image load_sprite_image(const char* filepath) {
    PackedResource* entry = find_packed_resource(filepath);
    PackedResource* packed = entry ? acquire_packed_resource(filepath) : NULL;
    if (entry && !packed) return (Image){0};
    char resolved[HAL_RESOURCE_PATH];
    Image image = packed
        ? LoadImageFromMemory(file_extension(filepath), packed->data, (int)packed->size)
        : LoadImage(loose_resource_path(filepath, resolved, sizeof(resolved)));
    release_packed_resource(packed);
    if (!image.data) return (Image){0};
    ImageFormat(&image, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    ImageColorReplace(&image, (Color){255, 0, 255, 255}, BLANK);
    return image;
}

static void release_sprite_texture(SpriteSlot* slot) {
    if (slot->tex.id) {
        UnloadTexture(slot->tex);
        slot->tex = (Texture2D){0};
    }
}

static bool ensure_sprite_texture(SpriteSlot* slot) {
    if (!slot || !slot->loaded) return false;
    if (!slot->tex.id && slot->has_image) {
        slot->tex = LoadTextureFromImage(slot->image);
    } else if (!slot->tex.id && atlas_ready && slot->atlas_member) {
        Image atlas = LoadImageFromTexture(atlas_texture);
        if (!atlas.data) return false;
        Image sprite = ImageFromImage(atlas, slot->atlas_rect);
        UnloadImage(atlas);
        if (!sprite.data) return false;
        slot->tex = LoadTextureFromImage(sprite);
        UnloadImage(sprite);
    } else if (!slot->tex.id && slot->path[0]) {
        Image sprite = load_sprite_image(slot->path);
        if (!sprite.data) return false;
        slot->tex = LoadTextureFromImage(sprite);
        UnloadImage(sprite);
    }
    if (slot->tex.id) SetTextureFilter(slot->tex, TEXTURE_FILTER_POINT);
    return slot->tex.id != 0;
}

static void release_video_slot(int id);

static void release_sprite(int id) {
    SpriteSlot* slot = &sprite_table[id];
    bool was_present = slot->loaded || slot->atlas_member;
    if (slot->video) release_video_slot(id);
    release_sprite_texture(slot);
    if (slot->has_image) UnloadImage(slot->image);
    if (was_present) atlas_dirty = true;
    slot->image = (Image){0};
    slot->width = slot->height = 0;
    slot->path[0] = '\0';
    slot->loaded = false;
    slot->has_image = false;
    slot->atlas_member = false;
    slot->video = false;
    if (scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id == id) scroll_layer.active = false;
}

/* ---- Desktop video decoder (streaming MPEG-1/MP2 via pl_mpeg + MVID) --- */
#define PLM_BUFFER_DEFAULT_SIZE (64 * 1024)
#ifdef __GNUC__
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wsign-compare"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
#define PL_MPEG_IMPLEMENTATION
#include "../ports/common/pl_mpeg.h"
#ifdef __GNUC__
#pragma GCC diagnostic pop
#endif

#define DESKTOP_AUDIO_RING_SIZE 32768u
#define DESKTOP_AUDIO_RING_MASK (DESKTOP_AUDIO_RING_SIZE - 1u)
#define DESKTOP_STREAM_CHUNK 2048u

typedef struct {
    bool loaded;
    bool is_mpeg;
    plm_t* plm;
    uint8_t* mpeg_mem;
    AudioStream audio_stream;
    bool has_stream;
    int16_t audio_ring[DESKTOP_AUDIO_RING_SIZE];
    uint32_t ring_read, ring_write;
    int16_t stream_scratch[DESKTOP_STREAM_CHUNK];
    uint8_t* blob;
    uint32_t size;
    uint16_t width, height, fps, palette_count, base_palette_count, frame_count, audio_rate;
    uint8_t audio_bits;
    uint32_t audio_bytes;
    const uint8_t* audio;
    uint16_t palette[256];
    uint16_t base_palette[256];
    uint8_t* frame_a;
    uint8_t* frame_b;
    uint8_t* prev;
    uint8_t* scratch;
    int decoded_frame;
    int displayed_frame;
    unsigned char* rgba;
    Texture2D texture;
    Music music;
    unsigned char* music_wav;
    bool has_music;
    bool playing;
    bool paused;
    bool loop;
    double elapsed;
} DesktopVideo;
static DesktopVideo video_table[HAL_MAX_TEXTURES];
static int active_video_id;

static bool video_path_suffix(const char* path, const char* suffix) {
    size_t a = strlen(path), b = strlen(suffix);
    if (a < b) return false;
    for (size_t i = 0; i < b; i++)
        if (tolower((unsigned char)path[a - b + i]) != tolower((unsigned char)suffix[i])) return false;
    return true;
}
static bool is_video_path(const char* path) {
    return video_path_suffix(path, ".mvid") || video_path_suffix(path, ".macovideo") ||
           video_path_suffix(path, ".mp4") || video_path_suffix(path, ".m4v") ||
           video_path_suffix(path, ".mov") || video_path_suffix(path, ".mpg") ||
           video_path_suffix(path, ".mpeg") || video_path_suffix(path, ".avi") ||
           video_path_suffix(path, ".mkv") || video_path_suffix(path, ".webm") ||
           video_path_suffix(path, ".ogv");
}
static uint16_t video_rd16(const uint8_t* p) { return (uint16_t)(p[0] | ((uint16_t)p[1] << 8)); }
static uint32_t video_rd32(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static bool video_file_stat(const char* path, uint64_t* out_size, uint64_t* out_mtime) {
    if (!path || !*path) return false;
#ifdef _WIN32
    WIN32_FILE_ATTRIBUTE_DATA info;
    if (!GetFileAttributesExA(path, GetFileExInfoStandard, &info)) return false;
    if (info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) return false;
    if (out_size) *out_size = ((uint64_t)info.nFileSizeHigh << 32) | info.nFileSizeLow;
    if (out_mtime) *out_mtime = ((uint64_t)info.ftLastWriteTime.dwHighDateTime << 32) |
                                info.ftLastWriteTime.dwLowDateTime;
    return true;
#else
    struct stat st;
    if (stat(path, &st) != 0 || S_ISDIR(st.st_mode)) return false;
    if (out_size) *out_size = (uint64_t)st.st_size;
    if (out_mtime) *out_mtime = (uint64_t)st.st_mtime;
    return true;
#endif
}

static bool video_file_is_mpeg_ps(const char* path) {
    uint8_t magic[4] = {0, 0, 0, 0};
    FILE* f = fopen(path, "rb");
    if (!f) return false;
    size_t got = fread(magic, 1, 4, f);
    fclose(f);
    return got == 4 && magic[0] == 0x00 && magic[1] == 0x00 && magic[2] == 0x01 && magic[3] == 0xBA;
}

static uint64_t video_hash_key(const char* path, uint64_t size, uint64_t mtime) {
    uint64_t h = 14695981039346656037ULL;
    for (const unsigned char* p = (const unsigned char*)path; *p; p++) {
        h ^= (uint64_t)*p;
        h *= 1099511628211ULL;
    }
    for (int i = 0; i < 8; i++) {
        h ^= (size >> (i * 8)) & 0xFFu;
        h *= 1099511628211ULL;
    }
    for (int i = 0; i < 8; i++) {
        h ^= (mtime >> (i * 8)) & 0xFFu;
        h *= 1099511628211ULL;
    }
    return h;
}

static bool video_resolve_and_transcode(const char* src_path, char* out_path, size_t out_cap) {
    uint64_t size = 0, mtime = 0;
    if (!video_file_stat(src_path, &size, &mtime) || size == 0) return false;
    uint64_t hash = video_hash_key(src_path, size, mtime);
    char cache_dir[HAL_RESOURCE_PATH + 32];
    char tmp_path[HAL_RESOURCE_PATH + 40];
#ifdef _WIN32
    char temp_root[HAL_RESOURCE_PATH];
    DWORD tlen = GetTempPathA((DWORD)sizeof(temp_root), temp_root);
    if (tlen == 0 || tlen >= sizeof(temp_root)) return false;
    snprintf(cache_dir, sizeof(cache_dir), "%smacondo_video_cache", temp_root);
    CreateDirectoryA(cache_dir, NULL);
    int plen = snprintf(out_path, out_cap, "%s\\%016llx.mpg", cache_dir, (unsigned long long)hash);
#else
    const char* temp_root = getenv("TMPDIR");
    if (!temp_root || !*temp_root) temp_root = "/tmp";
    snprintf(cache_dir, sizeof(cache_dir), "%s/macondo_video_cache", temp_root);
    mkdir(cache_dir, 0755);
    int plen = snprintf(out_path, out_cap, "%s/%016llx.mpg", cache_dir, (unsigned long long)hash);
#endif
    if (plen < 0 || (size_t)plen >= out_cap) return false;
    uint64_t cached_size = 0;
    if (video_file_stat(out_path, &cached_size, NULL) && cached_size > 0) return true;
    snprintf(tmp_path, sizeof(tmp_path), "%s.tmp", out_path);

    const char* vf =
        "scale='min(1920,iw)':'min(1080,ih)':force_original_aspect_ratio=decrease,"
        "pad='ceil(iw/16)*16':'ceil(ih/16)*16':(ow-iw)/2:(oh-ih)/2:black,fps=24";
    printf("[HAL] Converting video to MPEG-1 cache: %s\n", src_path);
    fflush(stdout);
#ifdef _WIN32
    char ffmpeg_path[HAL_RESOURCE_PATH] = "";
    const char* env_ff = getenv("MACONDO_FFMPEG");
    if (env_ff && *env_ff && video_file_stat(env_ff, NULL, NULL)) {
        snprintf(ffmpeg_path, sizeof(ffmpeg_path), "%s", env_ff);
    } else {
        /* Read ffmpeg path from maco.config ([windows] then [common]) next to cwd or exe. */
        const char* cfg_candidates[2] = { "maco.config", NULL };
        char exe_cfg[HAL_RESOURCE_PATH] = "";
        char exe_dir[HAL_RESOURCE_PATH] = "";
        DWORD elen = GetModuleFileNameA(NULL, exe_dir, (DWORD)sizeof(exe_dir));
        if (elen > 0 && elen < sizeof(exe_dir)) {
            char* slash = strrchr(exe_dir, '\\');
            if (slash) *slash = '\0';
            int n = snprintf(exe_cfg, sizeof(exe_cfg), "%s\\maco.config", exe_dir);
            if (n > 0 && (size_t)n < sizeof(exe_cfg)) cfg_candidates[1] = exe_cfg;
        }
        const char* want_sections[2] = { "windows", "common" };
        for (int si = 0; si < 2 && !*ffmpeg_path; si++) {
            for (int ci = 0; ci < 2 && !*ffmpeg_path; ci++) {
                if (!cfg_candidates[ci]) continue;
                FILE* cf = fopen(cfg_candidates[ci], "r");
                if (!cf) continue;
                char line[HAL_RESOURCE_PATH + 64];
                int in_sec = 0;
                while (fgets(line, sizeof(line), cf)) {
                    char* p = line;
                    while (*p == ' ' || *p == '\t') p++;
                    if (*p == '#' || *p == ';' || *p == '\r' || *p == '\n' || *p == '\0') continue;
                    if (*p == '[') {
                        char* end = strchr(p, ']');
                        if (end) {
                            *end = '\0';
                            in_sec = (strcmp(p + 1, want_sections[si]) == 0);
                        }
                        continue;
                    }
                    if (!in_sec) continue;
                    if (strncmp(p, "ffmpeg", 6) == 0 && (p[6] == ' ' || p[6] == '\t' || p[6] == '=')) {
                        char* eq = strchr(p + 6, '=');
                        if (!eq) continue;
                        char* val = eq + 1;
                        while (*val == ' ' || *val == '\t') val++;
                        size_t vl = strlen(val);
                        while (vl > 0 && (val[vl - 1] == '\r' || val[vl - 1] == '\n' || val[vl - 1] == ' ' || val[vl - 1] == '\t'))
                            val[--vl] = '\0';
                        if (vl > 0) {
                            char probe[HAL_RESOURCE_PATH];
                            if (val[1] == ':' || (val[0] == '\\' && val[1] == '\\')) {
                                snprintf(probe, sizeof(probe), "%s", val);
                            } else if (ci == 1 && *exe_dir) {
                                snprintf(probe, sizeof(probe), "%s\\%s", exe_dir, val);
                            } else {
                                snprintf(probe, sizeof(probe), "%s", val);
                            }
                            if (video_file_stat(probe, NULL, NULL)) {
                                snprintf(ffmpeg_path, sizeof(ffmpeg_path), "%s", probe);
                                break;
                            }
                        }
                    }
                }
                fclose(cf);
            }
        }
    }
    if (!*ffmpeg_path) snprintf(ffmpeg_path, sizeof(ffmpeg_path), "ffmpeg.exe");

    char cmd[2048];
    int clen = snprintf(
        cmd, sizeof(cmd),
        "\"%s\" -nostdin -hide_banner -loglevel error -y -i \"%s\" -vf \"%s\" "
        "-c:v mpeg1video -b:v 2000k -maxrate 2800k -bufsize 4000k -g 24 -bf 0 "
        "-pix_fmt yuv420p -c:a mp2 -ac 1 -ar 48000 -b:a 128k -f mpeg \"%s\"",
        ffmpeg_path, src_path, vf, tmp_path);
    if (clen < 0 || (size_t)clen >= sizeof(cmd)) return false;

    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof(si));
    memset(&pi, 0, sizeof(pi));
    si.cb = sizeof(si);
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
        printf("[HAL] Warning: FFmpeg not found (%s); cannot decode %s\n", ffmpeg_path, src_path);
        return false;
    }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD exit_code = 1;
    GetExitCodeProcess(pi.hProcess, &exit_code);
    CloseHandle(pi.hProcess);
    CloseHandle(pi.hThread);
    if (exit_code != 0 || !video_file_stat(tmp_path, &cached_size, NULL) || cached_size == 0) {
        DeleteFileA(tmp_path);
        printf("[HAL] Warning: FFmpeg failed (exit %lu) converting %s\n",
               (unsigned long)exit_code, src_path);
        return false;
    }
    if (!MoveFileExA(tmp_path, out_path, MOVEFILE_REPLACE_EXISTING)) {
        DeleteFileA(tmp_path);
        return false;
    }
    return true;
#else
    const char* env_ff = getenv("MACONDO_FFMPEG");
    const char* ff = (env_ff && *env_ff) ? env_ff : "ffmpeg";
    pid_t pid = fork();
    if (pid < 0) return false;
    if (pid == 0) {
        char* const argv[] = {
            (char*)ff, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
            "-i", (char*)src_path, "-vf", (char*)vf,
            "-c:v", "mpeg1video", "-b:v", "2000k", "-maxrate", "2800k", "-bufsize", "4000k",
            "-g", "24", "-bf", "0", "-pix_fmt", "yuv420p",
            "-c:a", "mp2", "-ac", "1", "-ar", "48000", "-b:a", "128k",
            "-f", "mpeg", tmp_path, NULL
        };
        execvp(ff, argv);
        _exit(127);
    }
    int status = 0;
    while (waitpid(pid, &status, 0) < 0 && errno == EINTR) {}
    if (!WIFEXITED(status) || WEXITSTATUS(status) != 0 ||
        !video_file_stat(tmp_path, &cached_size, NULL) || cached_size == 0) {
        unlink(tmp_path);
        printf("[HAL] Warning: FFmpeg failed converting %s\n", src_path);
        return false;
    }
    if (rename(tmp_path, out_path) != 0) {
        unlink(tmp_path);
        return false;
    }
    return true;
#endif
}

static void release_video_slot(int id) {
    DesktopVideo* video = &video_table[id];
    if (active_video_id == id) active_video_id = 0;
    if (video->has_stream) { StopAudioStream(video->audio_stream); UnloadAudioStream(video->audio_stream); }
    if (video->plm) plm_destroy(video->plm);
    free(video->mpeg_mem);
    if (video->has_music) { StopMusicStream(video->music); UnloadMusicStream(video->music); }
    free(video->music_wav);
    if (video->texture.id) UnloadTexture(video->texture);
    free(video->blob); free(video->frame_a); free(video->frame_b); free(video->rgba);
    memset(video, 0, sizeof(*video));
    video->decoded_frame = -1;
    video->displayed_frame = -1;
}

static void desktop_mpeg_video_cb(plm_t* plm, plm_frame_t* frame, void* user) {
    DesktopVideo* video = (DesktopVideo*)user;
    (void)plm;
    if (!video || !frame || !video->rgba || !video->texture.id) return;
    /* Use RGB24 (opaque): plm_frame_to_rgba() leaves the alpha byte untouched,
       which left desktop frames fully transparent (black) over the clear color. */
    plm_frame_to_rgb(frame, video->rgba, (int)video->width * 3);
    UpdateTexture(video->texture, video->rgba);
}

static void desktop_mpeg_audio_cb(plm_t* plm, plm_samples_t* samples, void* user) {
    DesktopVideo* video = (DesktopVideo*)user;
    (void)plm;
    if (!video || !samples) return;
    for (unsigned i = 0; i < samples->count; i++) {
        uint32_t next = (video->ring_write + 1u) & DESKTOP_AUDIO_RING_MASK;
        if (next == video->ring_read) break;
        float s = (samples->interleaved[i * 2u] + samples->interleaved[i * 2u + 1u]) * 0.5f;
        int v = (int)(s * 32767.0f);
        if (v > 32767) v = 32767;
        else if (v < -32768) v = -32768;
        video->audio_ring[video->ring_write] = (int16_t)v;
        video->ring_write = next;
    }
}

static bool init_desktop_mpeg(int id, plm_t* plm, uint8_t* mem_owner) {
    DesktopVideo* video = &video_table[id];
    int w = plm_get_width(plm);
    int h = plm_get_height(plm);
    if (w <= 0 || h <= 0 || w > 1920 || h > 1080) {
        plm_destroy(plm);
        free(mem_owner);
        return false;
    }
    video->rgba = (unsigned char*)malloc((size_t)w * h * 3u);
    if (!video->rgba) { plm_destroy(plm); free(mem_owner); return false; }
    memset(video->rgba, 0, (size_t)w * h * 3u);
    Image image;
    memset(&image, 0, sizeof(image));
    image.data = video->rgba;
    image.width = w; image.height = h;
    image.mipmaps = 1; image.format = PIXELFORMAT_UNCOMPRESSED_R8G8B8;
    video->texture = LoadTextureFromImage(image);
    SetTextureFilter(video->texture, TEXTURE_FILTER_BILINEAR);
    if (!video->texture.id) { free(video->rgba); video->rgba = NULL; plm_destroy(plm); free(mem_owner); return false; }
    video->plm = plm;
    video->mpeg_mem = mem_owner;
    video->is_mpeg = true;
    video->width = (uint16_t)w;
    video->height = (uint16_t)h;
    video->fps = (uint16_t)(plm_get_framerate(plm) + 0.5);
    video->audio_rate = (uint16_t)plm_get_samplerate(plm);
    video->loop = false;
    plm_set_loop(plm, FALSE);
    plm_set_video_enabled(plm, TRUE);
    plm_set_video_decode_callback(plm, desktop_mpeg_video_cb, video);
    if (audio_ready && video->audio_rate > 0) {
        SetAudioStreamBufferSizeDefault(DESKTOP_STREAM_CHUNK);
        video->audio_stream = LoadAudioStream(video->audio_rate, 16, 1);
        if (IsAudioStreamValid(video->audio_stream)) {
            video->has_stream = true;
            plm_set_audio_enabled(plm, TRUE);
            plm_set_audio_lead_time(plm, 0.25);
            plm_set_audio_decode_callback(plm, desktop_mpeg_audio_cb, video);
        } else {
            plm_set_audio_enabled(plm, FALSE);
        }
    } else {
        plm_set_audio_enabled(plm, FALSE);
    }
    video->loaded = true;
    video->decoded_frame = -1;
    video->displayed_frame = -1;
    video->playing = false;
    video->paused = false;
    video->elapsed = 0.0;
    return true;
}

static void pump_desktop_mpeg_audio(DesktopVideo* video) {
    if (!video->has_stream || !audio_ready || video->paused) return;
    while (IsAudioStreamProcessed(video->audio_stream)) {
        for (uint32_t i = 0; i < DESKTOP_STREAM_CHUNK; i++) {
            if (video->ring_read != video->ring_write) {
                video->stream_scratch[i] = video->audio_ring[video->ring_read];
                video->ring_read = (video->ring_read + 1u) & DESKTOP_AUDIO_RING_MASK;
            } else {
                video->stream_scratch[i] = 0;
            }
        }
        UpdateAudioStream(video->audio_stream, video->stream_scratch, (int)DESKTOP_STREAM_CHUNK);
    }
}

static const int8_t desktop_ima_index_table[16] = {
    -1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8
};
static const int16_t desktop_ima_step_table[89] = {
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
    1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794,
    32767
};

static int video_decode_single(DesktopVideo* video, int index, uint8_t* out, const uint8_t* previous) {
    uint32_t table_offset = 24u + 2u * video->base_palette_count + (uint32_t)index * 8u;
    uint32_t offset = video_rd32(video->blob + table_offset);
    uint32_t length = video_rd32(video->blob + table_offset + 4u);
    uint32_t pixels = (uint32_t)video->width * video->height, written = 0, input;
    uint8_t flag;
    if (!length || offset >= video->size || length > video->size - offset) return 0;
    flag = video->blob[offset++]; length--; input = offset;
    /* MVID v2 repeat-previous-frame (0x02). */
    if ((flag & 0x03u) == 0x02u) {
        if (previous) memcpy(out, previous, pixels);
        else memset(out, 0, pixels);
        return 1;
    }
    /* MVID v2 per-keyframe palette update (0x04). */
    if (flag & 0x04u) {
        uint16_t count;
        if (length < 2u) return 0;
        count = video_rd16(video->blob + input);
        input += 2u; length -= 2u;
        if (count > 256u || (uint32_t)count * 2u > length) return 0;
        for (uint16_t i = 0; i < count; i++)
            video->palette[i] = video_rd16(video->blob + input + i * 2u);
        video->palette_count = count;
        input += (uint32_t)count * 2u;
        length -= (uint32_t)count * 2u;
    }
    while (written < pixels && input < offset + length) {
        uint8_t control = video->blob[input++];
        if (control & 0x80u) {
            uint32_t count = (control & 0x7Fu) + 1u; uint8_t value;
            if (input >= offset + length) return 0;
            value = video->blob[input++];
            if (count > pixels - written) count = pixels - written;
            memset(out + written, value, count); written += count;
        } else {
            uint32_t count = (uint32_t)control + 1u;
            if (count > offset + length - input) return 0;
            if (count > pixels - written) count = pixels - written;
            memcpy(out + written, video->blob + input, count); input += count; written += count;
        }
    }
    if (written != pixels) return 0;
    if ((flag & 1u) && previous)
        for (uint32_t i = 0; i < pixels; i++) out[i] ^= previous[i];
    return 1;
}

static void video_decode_until(DesktopVideo* video, int target) {
    if (video->decoded_frame < 0 || target < video->decoded_frame) {
        video->decoded_frame = -1;
        memcpy(video->palette, video->base_palette, sizeof(video->palette));
        video->palette_count = video->base_palette_count;
        if (!video_decode_single(video, 0, video->frame_a, NULL)) return;
        video->decoded_frame = 0; video->prev = video->frame_a; video->scratch = video->frame_b;
    }
    while (video->decoded_frame < target) {
        uint8_t* temporary;
        if (!video_decode_single(video, video->decoded_frame + 1, video->scratch, video->prev)) return;
        temporary = video->prev; video->prev = video->scratch; video->scratch = temporary;
        video->decoded_frame++;
    }
}

static bool load_video_slot(int id, const char* declared_path) {
    DesktopVideo* video = &video_table[id];
    PackedResource* entry;
    if (video->loaded) release_video_slot(id);
    entry = find_packed_resource(declared_path);
    unsigned char* data = NULL;
    uint32_t size = 0;
    if (entry) {
        PackedResource* packed = acquire_packed_resource(declared_path);
        if (!packed) return false;
        if (packed->size >= 4 && packed->data[0] == 0x00 && packed->data[1] == 0x00 &&
            packed->data[2] == 0x01 && packed->data[3] == 0xBA) {
            uint8_t* copy = (uint8_t*)malloc(packed->size);
            size_t len = packed->size;
            if (copy) memcpy(copy, packed->data, len);
            release_packed_resource(packed);
            if (!copy) return false;
            plm_t* plm = plm_create_with_memory(copy, len, 0);
            if (!plm) { free(copy); return false; }
            return init_desktop_mpeg(id, plm, copy);
        }
        video->blob = (uint8_t*)malloc(packed->size ? packed->size : 1);
        if (video->blob) memcpy(video->blob, packed->data, packed->size);
        size = (uint32_t)packed->size;
        release_packed_resource(packed);
    } else {
        char resolved[HAL_RESOURCE_PATH], sibling[HAL_RESOURCE_PATH];
        if (video_path_suffix(declared_path, ".mpg") || video_path_suffix(declared_path, ".mpeg")) {
            const char* file = loose_resource_path(declared_path, resolved, sizeof(resolved));
            plm_t* plm = plm_create_with_filename(file);
            if (plm) return init_desktop_mpeg(id, plm, NULL);
        } else {
            const char* dot = strrchr(declared_path, '.');
            size_t stem = dot ? (size_t)(dot - declared_path) : strlen(declared_path);
            if (stem + 5 < sizeof(sibling)) {
                memcpy(sibling, declared_path, stem);
                strcpy(sibling + stem, ".mpg");
                plm_t* plm = plm_create_with_filename(loose_resource_path(sibling, resolved, sizeof(resolved)));
                if (plm) return init_desktop_mpeg(id, plm, NULL);
            }
            const char* src_file = loose_resource_path(declared_path, resolved, sizeof(resolved));
            if (video_file_stat(src_file, NULL, NULL) && !video_path_suffix(declared_path, ".mvid")) {
                if (video_file_is_mpeg_ps(src_file)) {
                    plm_t* plm = plm_create_with_filename(src_file);
                    if (plm) return init_desktop_mpeg(id, plm, NULL);
                } else {
                    char cached_mpg[HAL_RESOURCE_PATH];
                    if (video_resolve_and_transcode(src_file, cached_mpg, sizeof(cached_mpg))) {
                        plm_t* plm = plm_create_with_filename(cached_mpg);
                        if (plm) return init_desktop_mpeg(id, plm, NULL);
                    }
                }
            }
        }
        if (video_path_suffix(declared_path, ".mvid")) {
            snprintf(sibling, sizeof(sibling), "%s", declared_path);
        } else {
            const char* dot = strrchr(declared_path, '.');
            size_t stem = dot ? (size_t)(dot - declared_path) : strlen(declared_path);
            if (stem + 6 >= sizeof(sibling)) return false;
            memcpy(sibling, declared_path, stem);
            strcpy(sibling + stem, ".mvid");
        }
        int length = 0;
        data = LoadFileData(loose_resource_path(sibling, resolved, sizeof(resolved)), &length);
        if (!data || length <= 0) { if (data) UnloadFileData(data); return false; }
        video->blob = (uint8_t*)malloc((size_t)length);
        if (video->blob) memcpy(video->blob, data, (size_t)length);
        size = (uint32_t)length;
        UnloadFileData(data);
    }
    if (!video->blob || size < 24 || memcmp(video->blob, "MVID", 4) != 0) { release_video_slot(id); return false; }
    video->size = size;
    uint8_t mvid_ver = video->blob[4];
    uint8_t mvid_flags = video->blob[5];
    video->width = video_rd16(video->blob + 6);
    video->height = video_rd16(video->blob + 8);
    video->fps = video_rd16(video->blob + 10);
    video->palette_count = video_rd16(video->blob + 12);
    video->base_palette_count = video->palette_count;
    video->frame_count = video_rd16(video->blob + 14);
    video->audio_rate = video_rd16(video->blob + 16);
    video->audio_bits = video->blob[18];
    video->audio_bytes = video_rd32(video->blob + 20);
    bool is_adpcm = (mvid_ver >= 2 && (mvid_flags & 1u)) || video->audio_bits == 4;
    if (!video->width || !video->height || !video->fps || !video->frame_count ||
        video->palette_count > 256 || video->width > 1920 || video->height > 1080) {
        release_video_slot(id); return false;
    }
    uint32_t table_offset = 24u + 2u * video->palette_count;
    if (table_offset + 8u * video->frame_count + video->audio_bytes > size) {
        release_video_slot(id); return false;
    }
    for (unsigned i = 0; i < video->base_palette_count; i++) {
        video->palette[i] = video_rd16(video->blob + 24u + i * 2u);
        video->base_palette[i] = video->palette[i];
    }
    video->audio = video->audio_bytes ? video->blob + table_offset + 8u * video->frame_count : NULL;
    video->frame_a = (uint8_t*)malloc((size_t)video->width * video->height);
    video->frame_b = (uint8_t*)malloc((size_t)video->width * video->height);
    video->rgba = (unsigned char*)malloc((size_t)video->width * video->height * 4u);
    if (!video->frame_a || !video->frame_b || !video->rgba) { release_video_slot(id); return false; }
    Image image;
    memset(&image, 0, sizeof(image));
    image.data = video->rgba;
    image.width = video->width; image.height = video->height;
    image.mipmaps = 1; image.format = PIXELFORMAT_UNCOMPRESSED_R8G8B8A8;
    video->texture = LoadTextureFromImage(image);
    SetTextureFilter(video->texture, TEXTURE_FILTER_POINT);
    if (!video->texture.id) { release_video_slot(id); return false; }
    if (video->audio_bytes && video->audio_rate) {
        uint32_t samples = is_adpcm
            ? (video->audio_bytes / 132u) * 256u
            : video->audio_bytes / (video->audio_bits == 16 ? 2u : 1u);
        uint32_t wav_len = 44u + samples * 2u;
        unsigned char* wav = (unsigned char*)malloc(wav_len);
        if (wav) {
            memcpy(wav, "RIFF", 4); uint32_t riff_len = wav_len - 8u; memcpy(wav + 4, &riff_len, 4);
            memcpy(wav + 8, "WAVEfmt ", 8);
            uint32_t fmt_size = 16u; memcpy(wav + 16, &fmt_size, 4);
            uint16_t audio_fmt = 1, channels = 1; uint32_t rate = video->audio_rate;
            uint16_t block_align = 2, bits = 16; uint32_t byte_rate = rate * 2u;
            memcpy(wav + 20, &audio_fmt, 2); memcpy(wav + 22, &channels, 2);
            memcpy(wav + 24, &rate, 4); memcpy(wav + 28, &byte_rate, 4);
            memcpy(wav + 32, &block_align, 2); memcpy(wav + 34, &bits, 2);
            memcpy(wav + 36, "data", 4); uint32_t data_len = samples * 2u; memcpy(wav + 40, &data_len, 4);
            if (is_adpcm) {
                uint32_t blocks = video->audio_bytes / 132u;
                for (uint32_t b = 0; b < blocks; b++) {
                    const uint8_t* raw = video->audio + b * 132u;
                    int32_t predictor = (int16_t)(raw[0] | ((uint16_t)raw[1] << 8));
                    int step_idx = raw[2] > 88 ? 88 : raw[2];
                    for (uint32_t i = 0; i < 256u; i++) {
                        uint8_t byte = raw[4u + (i >> 1)];
                        uint8_t code = (i & 1u) ? (uint8_t)(byte >> 4) : (uint8_t)(byte & 0x0Fu);
                        int step = desktop_ima_step_table[step_idx];
                        int delta = step >> 3;
                        if (code & 4u) delta += step;
                        if (code & 2u) delta += step >> 1;
                        if (code & 1u) delta += step >> 2;
                        predictor += (code & 8u) ? -delta : delta;
                        if (predictor > 32767) predictor = 32767;
                        else if (predictor < -32768) predictor = -32768;
                        step_idx += desktop_ima_index_table[code];
                        if (step_idx < 0) step_idx = 0;
                        else if (step_idx > 88) step_idx = 88;
                        int16_t s = (int16_t)predictor;
                        memcpy(wav + 44 + (b * 256u + i) * 2u, &s, 2);
                    }
                }
            } else {
                for (uint32_t i = 0; i < samples; i++) {
                    int16_t sample = video->audio_bits == 16
                        ? (int16_t)(video->audio[i * 2] | ((uint16_t)video->audio[i * 2 + 1] << 8))
                        : (int16_t)((int8_t)video->audio[i] << 8);
                    memcpy(wav + 44 + i * 2, &sample, 2);
                }
            }
            video->music = LoadMusicStreamFromMemory(".wav", wav, (int)wav_len);
            if (video->music.ctxData) {
                /* Raylib's dr_wav memory reader retains this pointer until UnloadMusicStream. */
                video->music_wav = wav;
                video->music.looping = true;
                video->has_music = true;
            } else {
                free(wav);
            }
        }
    }
    video->loaded = true;
    video->decoded_frame = -1;
    video->displayed_frame = -1;
    video->playing = false;
    video->paused = false;
    video->elapsed = 0.0;
    return true;
}

static void stop_video_playback(DesktopVideo* video) {
    if (!video->loaded) return;
    if (video->is_mpeg && video->plm) {
        if (video->has_stream) StopAudioStream(video->audio_stream);
        plm_rewind(video->plm);
        video->ring_read = video->ring_write = 0;
    }
    if (video->has_music) StopMusicStream(video->music);
    video->playing = false;
    video->paused = false;
    video->elapsed = 0.0;
    video->decoded_frame = -1;
    video->displayed_frame = -1;
}

static void start_video_playback(int id, uint8_t loop) {
    DesktopVideo* video = &video_table[id];
    if (!video->loaded) return;
    video->loop = loop != 0;
    if (video->is_mpeg && video->plm) {
        plm_set_loop(video->plm, video->loop ? TRUE : FALSE);
        plm_rewind(video->plm);
        video->ring_read = video->ring_write = 0;
        if (video->has_stream) PlayAudioStream(video->audio_stream);
        plm_decode(video->plm, 1.0 / 30.0);
        pump_desktop_mpeg_audio(video);
    }
    if (video->has_music) {
        video->music.looping = video->loop;
        SeekMusicStream(video->music, 0.0f);
        PlayMusicStream(video->music);
    }
    video->playing = true;
    video->paused = false;
    video->elapsed = 0.0;
    video->decoded_frame = -1;
    video->displayed_frame = -1;
}

static bool update_video_texture(DesktopVideo* video, int id) {
    unsigned frame;
    if (!video->loaded || !video->playing) return false;
    if (video->is_mpeg) return true;
    frame = (unsigned)((long long)(video->elapsed * video->fps));
    if (video->loop) {
        frame %= video->frame_count;
    } else if (frame >= video->frame_count) {
        stop_video_playback(video);
        if (active_video_id == id) active_video_id = 0;
        return false;
    }
    if (video->displayed_frame != (int)frame) {
        video_decode_until(video, (int)frame);
        if (video->decoded_frame < 0) return false;
        for (uint32_t i = 0; i < (uint32_t)video->width * video->height; i++) {
            uint16_t p = video->palette[video->prev[i] % video->palette_count];
            unsigned r = (p >> 11) & 31u, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
            video->rgba[i * 4] = (unsigned char)((r << 3) | (r >> 2));
            video->rgba[i * 4 + 1] = (unsigned char)((g << 3) | (g >> 2));
            video->rgba[i * 4 + 2] = (unsigned char)((b << 3) | (b >> 2));
            video->rgba[i * 4 + 3] = 255;
        }
        UpdateTexture(video->texture, video->rgba);
        video->displayed_frame = (int)frame;
    }
    return true;
}

static bool has_active_video(void) {
    return active_video_id > 0 && active_video_id < HAL_MAX_TEXTURES &&
           video_table[active_video_id].loaded && video_table[active_video_id].playing;
}

static void draw_video_layer(int id) {
    DesktopVideo* video = &video_table[id];
    if (!update_video_texture(video, id)) return;
    DrawTexturePro(video->texture,
                   (Rectangle){0, 0, (float)video->width, (float)video->height},
                   (Rectangle){0, 0, (float)virtual_width, (float)virtual_height},
                   (Vector2){0, 0}, 0.0f, WHITE);
}

static void draw_video_fitted(int id, float dst_w, float dst_h) {
    DesktopVideo* video = &video_table[id];
    if (!update_video_texture(video, id)) return;
    if (!video->width || !video->height || dst_w <= 0.0f || dst_h <= 0.0f) return;
    float vw = (float)video->width, vh = (float)video->height;
    float scale = dst_w / vw < dst_h / vh ? dst_w / vw : dst_h / vh;
    float rw = vw * scale, rh = vh * scale;
    DrawTexturePro(video->texture,
                   (Rectangle){0, 0, vw, vh},
                   (Rectangle){(dst_w - rw) * 0.5f, (dst_h - rh) * 0.5f, rw, rh},
                   (Vector2){0, 0}, 0.0f, WHITE);
}

void hal_play_video(uint16_t video_id, uint8_t loop) {
    if (video_id == 0 || video_id >= HAL_MAX_TEXTURES || !video_table[video_id].loaded) {
        printf("[HAL] Warning: video %u is not loaded\n", (unsigned)video_id);
        return;
    }
    if (active_video_id == (int)video_id) {
        DesktopVideo* cur = &video_table[video_id];
        cur->loop = loop != 0;
        if (cur->is_mpeg && cur->plm) plm_set_loop(cur->plm, cur->loop ? TRUE : FALSE);
        if (cur->has_music) cur->music.looping = cur->loop;
        return; /* play_video may run every frame */
    }
    if (active_video_id > 0 && active_video_id < HAL_MAX_TEXTURES &&
        video_table[active_video_id].loaded)
        stop_video_playback(&video_table[active_video_id]);
    active_video_id = (int)video_id;
    start_video_playback((int)video_id, loop);
}

void hal_pause_video(uint16_t video_id) {
    DesktopVideo* video;
    int target = video_id ? (int)video_id : active_video_id;
    if (target <= 0 || target >= HAL_MAX_TEXTURES || target != active_video_id) return;
    video = &video_table[target];
    if (!video->loaded || !video->playing) return;
    video->paused = !video->paused;
    if (video->has_stream) {
        if (video->paused) PauseAudioStream(video->audio_stream);
        else ResumeAudioStream(video->audio_stream);
    }
    if (video->has_music) {
        if (video->paused) PauseMusicStream(video->music);
        else ResumeMusicStream(video->music);
    }
}

void hal_stop_video(uint16_t video_id) {
    if (active_video_id <= 0 || active_video_id >= HAL_MAX_TEXTURES) return;
    if (video_id && (int)video_id != active_video_id) return;
    stop_video_playback(&video_table[active_video_id]);
    active_video_id = 0;
}

static void load_controls_from_config(void);

void hal_init(int16_t width, int16_t height, const char* title) {
    cleanup_orphan_music_temp_files();
    SetConfigFlags(FLAG_WINDOW_RESIZABLE);
    InitWindow(width, height, title);
    SetTargetFPS(60);
    virtual_width = width;
    virtual_height = height;
    /* The game renders at its virtual resolution and is scaled to the window,
       so fullscreen (Alt+Enter) keeps the aspect ratio and pixel layout. */
    screen_target = LoadRenderTexture(width, height);
    screen_target_ready = screen_target.id != 0;
    if (screen_target_ready) SetTextureFilter(screen_target.texture, TEXTURE_FILTER_POINT);

    InitAudioDevice();
    audio_ready = IsAudioDeviceReady();

    memset(sprite_table, 0, sizeof(sprite_table));
    for (int i = 0; i < MAX_SOUNDS; i++)   sound_table[i].loaded = false;
    for (int i = 0; i < MAX_MUSIC; i++)    music_table[i].loaded = false;
    memset(font_table, 0, sizeof(font_table));
    memset(&scroll_layer, 0, sizeof(scroll_layer));
    active_font_id = 0;
    init_instancing();
    render_mode = HAL_RENDER_ATLAS;
    load_controls_from_config();
}

void hal_raylib_profile(int16_t camera_y, int fps, int window_scale) {
    profile_camera_y = camera_y;
    if (fps >= 24 && fps <= 120) SetTargetFPS(fps);
    if (window_scale > 1 && IsWindowReady())
        SetWindowSize(virtual_width * window_scale, virtual_height * window_scale);
}

void hal_set_mode(int16_t width, int16_t height) {
    if (width < 160 || height < 120 || !IsWindowReady()) return;
    if (width == virtual_width && height == virtual_height) return;
    virtual_width = width;
    virtual_height = height;
    if (screen_target_ready) UnloadRenderTexture(screen_target);
    screen_target = LoadRenderTexture(width, height);
    screen_target_ready = screen_target.id != 0;
    if (screen_target_ready) SetTextureFilter(screen_target.texture, TEXTURE_FILTER_POINT);
    SetWindowSize(width, height);
}

static void mode7_release_cache(void);
static void rc_release_cache(void);

static bool reverb_attached;
static void raylib_reverb_processor(void* buffer, unsigned int frames);

void hal_shutdown(void) {
    if (reverb_attached) {
        DetachAudioMixedProcessor(raylib_reverb_processor);
        reverb_attached = false;
    }
    mode7_release_cache();
    rc_release_cache();
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) if (video_table[i].loaded) release_video_slot(i);
    active_video_id = 0;
    hal_unload_all_sprites();
    hal_unload_all_sounds();
    hal_unload_all_music();
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) {
        if (font_table[i].loaded) UnloadFont(font_table[i].font);
        font_table[i].loaded = false;
    }
    active_font_id = 0;
    for (int i = 0; i < HAL_MAX_TILED_MAPS; i++) release_tiled_map(&tiled_maps[i]);
    tiled_map_count = 0;
    if (script_tileset_ready) {
        UnloadTexture(script_tileset_tex);
        script_tileset_tex = (Texture2D){0};
        script_tileset_ready = false;
        script_tileset_columns = 0;
    }
    if (atlas_ready) UnloadTexture(atlas_texture);
    atlas_ready = false;
    shutdown_instancing();
    if (screen_target_ready) UnloadRenderTexture(screen_target);
    screen_target_ready = false;
    if (audio_ready) {
        CloseAudioDevice();
    }
    for (uint16_t i = 0; i < packed_resource_count; i++) MemFree(packed_resources[i].data);
    memset(packed_resources, 0, sizeof(packed_resources));
    packed_resource_count = 0;
    packed_archive_path[0] = '\0';
    memset(registered_assets, 0, sizeof(registered_assets));
    registered_asset_count = 0;
    CloseWindow();
}

bool hal_should_close(void) {
    /* Escape remains the desktop quit shortcut; it is not delivered as the
       game's ESC action (that action is the X key on desktop). */
    return WindowShouldClose() || IsKeyPressed(KEY_ESCAPE);
}

bool hal_load_sprite(uint16_t sprite_id, const char* filepath) {
    if (sprite_id == 0 || sprite_id >= HAL_MAX_TEXTURES || !filepath ||
        strlen(filepath) >= HAL_RESOURCE_PATH) return false;

    release_sprite(sprite_id);
    if (is_video_path(filepath)) {
        if (!load_video_slot(sprite_id, filepath)) {
            printf("[HAL] Warning: Could not load video '%s'\n", filepath);
            return false;
        }
        sprite_table[sprite_id].tex = (Texture2D){0};
        strcpy(sprite_table[sprite_id].path, filepath);
        sprite_table[sprite_id].loaded = true;
        sprite_table[sprite_id].video = true;
        sprite_table[sprite_id].width = video_table[sprite_id].width;
        sprite_table[sprite_id].height = video_table[sprite_id].height;
        return true;
    }
    Image img = load_sprite_image(filepath);
    if (img.data == NULL) {
        printf("[HAL] Warning: Could not load sprite '%s'\n", filepath);
        return false;
    }

    sprite_table[sprite_id].tex = (Texture2D){0};
    strcpy(sprite_table[sprite_id].path, filepath);
    sprite_table[sprite_id].loaded = true;
    sprite_table[sprite_id].width = img.width;
    sprite_table[sprite_id].height = img.height;
    sprite_table[sprite_id].atlas_member = false;
    sprite_table[sprite_id].image = img;
    sprite_table[sprite_id].has_image = true;
    atlas_dirty = true;
    return true;
}

void hal_unload_all_sprites(void) {
    rc_release_cache();
    for (int i = 0; i < HAL_MAX_TEXTURES; i++) release_sprite(i);
}

bool hal_load_sound(uint16_t sound_id, const char* filepath) {
    if (!audio_ready || sound_id == 0 || sound_id >= MAX_SOUNDS) return false;

    if (sound_table[sound_id].loaded) {
        UnloadSound(sound_table[sound_id].snd);
        sound_table[sound_id].loaded = false;
        sound_table[sound_id].handle = 0;
    }

    PackedResource* entry = find_packed_resource(filepath);
    PackedResource* packed = entry ? acquire_packed_resource(filepath) : NULL;
    if (entry && !packed) return false;
    Sound s;
    if (is_m8t_path(filepath)) {
        int size = 0;
        unsigned char* generated = load_m8t_wave(filepath, packed, &size);
        release_packed_resource(packed);
        if (!generated) {
            printf("[HAL] Warning: Could not parse tone sound '%s'\n", filepath);
            return false;
        }
        Wave wave = LoadWaveFromMemory(".wav", generated, size);
        free(generated);
        if (!wave.data) return false;
        s = LoadSoundFromWave(wave);
        UnloadWave(wave);
    } else if (packed) {
        Wave wave = LoadWaveFromMemory(file_extension(filepath), packed->data, (int)packed->size);
        release_packed_resource(packed);
        if (wave.data == NULL) {
            printf("[HAL] Warning: Could not decode packed sound '%s'\n", filepath);
            return false;
        }
        s = LoadSoundFromWave(wave);
        UnloadWave(wave);
    } else {
        char resolved[HAL_RESOURCE_PATH];
        s = LoadSound(loose_resource_path(filepath, resolved, sizeof(resolved)));
    }
    if (s.frameCount == 0) {
        printf("[HAL] Warning: Could not load sound '%s'\n", filepath);
        return false;
    }

    sound_table[sound_id].snd = s;
    sound_table[sound_id].loaded = true;
    return true;
}

/* Handles identify the current playback of a resource, not the asset ID. */
static int16_t next_audio_handle(void) {
    static uint16_t next = 0;
    bool used;
    do {
        next = next == 32767 ? 1 : (uint16_t)(next + 1);
        used = false;
        for (int i = 0; i < MAX_SOUNDS; i++) if (sound_table[i].handle == next) used = true;
        for (int i = 0; i < MAX_MUSIC; i++) if (music_table[i].handle == next) used = true;
    } while (used);
    return (int16_t)next;
}

int16_t hal_play_sound_handle(uint16_t sound_id) {
    if (!audio_ready || sound_id == 0 || sound_id >= MAX_SOUNDS || !sound_table[sound_id].loaded) return -1;
    PlaySound(sound_table[sound_id].snd);
    sound_table[sound_id].handle = next_audio_handle();
    return sound_table[sound_id].handle;
}

void hal_play_sound(uint16_t sound_id) { (void)hal_play_sound_handle(sound_id); }

void hal_stop_sound_handle(int16_t handle) {
    if (!audio_ready || handle <= 0) return;
    for (int i = 0; i < MAX_SOUNDS; i++) if (sound_table[i].loaded && sound_table[i].handle == handle) {
        StopSound(sound_table[i].snd); sound_table[i].handle = 0; return;
    }
}
void hal_pause_sound_handle(int16_t handle) {
    if (!audio_ready || handle <= 0) return;
    for (int i = 0; i < MAX_SOUNDS; i++) if (sound_table[i].loaded && sound_table[i].handle == handle) {
        PauseSound(sound_table[i].snd); return;
    }
}

void hal_stop_sound_effects(void) {
    if (!audio_ready) return;
    for (int i = 0; i < MAX_SOUNDS; i++) {
        if (sound_table[i].loaded) StopSound(sound_table[i].snd);
        sound_table[i].handle = 0;
    }
}

void hal_unload_all_sounds(void) {
    if (!audio_ready) return;
    for (int i = 0; i < MAX_SOUNDS; i++) {
        if (sound_table[i].loaded) {
            UnloadSound(sound_table[i].snd);
            sound_table[i].loaded = false;
            sound_table[i].handle = 0;
        }
    }
}

bool hal_load_music(uint16_t music_id, const char* filepath) {
    if (!audio_ready || music_id == 0 || music_id >= MAX_MUSIC) return false;
    if (music_table[music_id].loaded) release_music_slot(&music_table[music_id]);

    PackedResource* entry = find_packed_resource(filepath);
    PackedResource* packed = entry ? acquire_packed_resource(filepath) : NULL;
    if (entry && !packed) return false;
    Music music = {0};
    unsigned char* generated = NULL;
    char temp_path[HAL_RESOURCE_PATH] = {0};
    if (is_m8t_path(filepath)) {
        int size = 0;
        generated = load_m8t_wave(filepath, packed, &size);
        release_packed_resource(packed);
        packed = NULL;
        if (!generated) {
            printf("[HAL] Warning: Could not parse tone music '%s'\n", filepath);
            return false;
        }
        if (write_music_temp_file(".wav", generated, (size_t)size,
                                  temp_path, sizeof(temp_path))) {
            music = LoadMusicStream(temp_path);
            if (IsMusicValid(music)) {
                free(generated);
                generated = NULL;
            } else {
                remove_music_temp_file(temp_path);
                music = LoadMusicStreamFromMemory(".wav", generated, size);
            }
        } else {
            music = LoadMusicStreamFromMemory(".wav", generated, size);
        }
    } else if (packed) {
        if (write_music_temp_file(file_extension(filepath), packed->data, packed->size,
                                  temp_path, sizeof(temp_path))) {
            music = LoadMusicStream(temp_path);
            if (IsMusicValid(music)) {
                release_packed_resource(packed);
                packed = NULL;
            } else {
                remove_music_temp_file(temp_path);
                music = LoadMusicStreamFromMemory(file_extension(filepath), packed->data,
                                                  (int)packed->size);
            }
        } else {
            music = LoadMusicStreamFromMemory(file_extension(filepath), packed->data,
                                              (int)packed->size);
        }
    } else {
        char resolved[HAL_RESOURCE_PATH];
        music = LoadMusicStream(loose_resource_path(filepath, resolved, sizeof(resolved)));
    }
    if (!IsMusicValid(music)) {
        release_packed_resource(packed);
        free(generated);
        remove_music_temp_file(temp_path);
        printf("[HAL] Warning: Could not load music '%s'\n", filepath);
        return false;
    }
    music.looping = true;
    SetMusicVolume(music, 1.0f);
    music_table[music_id].music = music;
    music_table[music_id].tone_wave = generated;
    music_table[music_id].source = packed;
    strcpy(music_table[music_id].temp_path, temp_path);
    music_table[music_id].loaded = true;
    return true;
}

int16_t hal_play_music_handle(uint16_t music_id) {
    if (!audio_ready || music_id == 0 || music_id >= MAX_MUSIC || !music_table[music_id].loaded) return -1;
    if (!IsMusicStreamPlaying(music_table[music_id].music)) PlayMusicStream(music_table[music_id].music);
    music_table[music_id].handle = next_audio_handle();
    return music_table[music_id].handle;
}
void hal_play_music(uint16_t music_id) {
    if (!audio_ready || music_id == 0 || music_id >= MAX_MUSIC || !music_table[music_id].loaded) return;
    if (!IsMusicStreamPlaying(music_table[music_id].music)) (void)hal_play_music_handle(music_id);
}
void hal_stop_music_handle(int16_t handle) {
    if (!audio_ready || handle <= 0) return;
    for (int i = 0; i < MAX_MUSIC; i++) if (music_table[i].loaded && music_table[i].handle == handle) {
        StopMusicStream(music_table[i].music); music_table[i].handle = 0; return;
    }
}
void hal_pause_music_handle(int16_t handle) {
    if (!audio_ready || handle <= 0) return;
    for (int i = 0; i < MAX_MUSIC; i++) if (music_table[i].loaded && music_table[i].handle == handle) {
        PauseMusicStream(music_table[i].music); return;
    }
}

void hal_stop_music(void) {
    if (!audio_ready) return;
    for (int i = 0; i < MAX_MUSIC; i++) {
        if (music_table[i].loaded) StopMusicStream(music_table[i].music);
        music_table[i].handle = 0;
    }
}

void hal_unload_all_music(void) {
    if (!audio_ready) return;
    for (int i = 0; i < MAX_MUSIC; i++)
        if (music_table[i].loaded || music_table[i].source || music_table[i].tone_wave ||
            music_table[i].temp_path[0])
            release_music_slot(&music_table[i]);
}

static uint16_t background_sprite_id;
static uint16_t background_layer_ids[HAL_BACKGROUND_LAYERS];

/* Optional hardware-capability state for desktop preview. */
static int16_t hw_video_mode;
static int16_t hw_layer_sx[4], hw_layer_sy[4];
static int16_t hw_affine_sx[4] = {100, 100, 100, 100};
static int16_t hw_affine_sy[4] = {100, 100, 100, 100};
static int16_t hw_affine_angle[4], hw_affine_px[4], hw_affine_py[4];
static uint8_t hw_hdma_type;
static int16_t hw_hdma_p1, hw_hdma_p2;
static uint8_t hw_blend_mode, hw_blend_alpha = 255;
static uint8_t hw_mosaic_level;
static int16_t hw_win_x1, hw_win_y1, hw_win_x2, hw_win_y2;
static uint8_t hw_reverb_depth;

/* Desktop Mode 7 perspective renderer (VIDEO_MODE_MODE7 == 7).
 * Uses shared specification from src/ports/common/mode7.h:
 *   - Primary path: GLSL 330 GPU fragment shader (any resolution, zero per-frame
 *     framebuffer upload, analytic derivative trilinear mipmaps, horizon haze)
 *   - Fallback path: CPU fixed-point 16.16 mipmapped scanline rasterizer
 *     (auto-used if shader compilation fails or MACONDO_MODE7_CPU=1 is set)
 *   - Automatic 6-level power-of-2 box-filtered mipmap pyramid + seam-free
 *     multi-band parallax skyline + matching checkerboard polarity
 * Uses hw_affine_px[0]/py[0] as camera world position, hw_affine_angle[0] as
 * heading in degrees (0=+X), hw_affine_sx[0] as projection scale (100=default),
 * hw_layer_sx[1] as horizon parallax scroll, and hw_layer_sy[1] as horizon Y
 * (defaults to 35% of height). Layer 1 background sprite provides the sky/hills. */
#define MODE7_MAX_W     640
#define MODE7_MAX_H     480
#define MODE7_MAX_MIPS  6

typedef struct {
    Color* px;
    int w;
    int h;
} Mode7MipLevel;

static uint8_t mode7_opt_oob = M7_OOB_CHECKER;
static uint8_t mode7_opt_fog_strength = M7_DEFAULT_FOG_STRENGTH;
static uint8_t mode7_opt_fog_rows = M7_DEFAULT_FOG_ROWS;

static Texture2D mode7_tex;
static bool mode7_tex_ready = false;
static int mode7_tex_w = 0, mode7_tex_h = 0;
static Color mode7_fb[MODE7_MAX_W * MODE7_MAX_H];
static uint16_t mode7_src_id = 0;
static Mode7MipLevel mode7_mips[MODE7_MAX_MIPS];
static int mode7_mip_count = 0;
static int mode7_src_w = 0, mode7_src_h = 0;
static uint16_t mode7_sky_id = 0;
static Color* mode7_sky_px = NULL;
static int mode7_sky_w = 0, mode7_sky_h = 0;
static int mode7_sky_cut1 = -1;
static int mode7_sky_ocean = -1;
static Color mode7_sky_fog = {176, 212, 248, 255};

/* GPU shader state */
static bool mode7_gpu_tried = false;
static bool mode7_gpu_ready = false;
static Shader mode7_shader;
static Texture2D mode7_quad_tex;
static Texture2D mode7_gpu_floor_tex;
static uint16_t mode7_gpu_floor_id = 0;
static uint8_t mode7_gpu_floor_oob = 255;
static Texture2D mode7_gpu_sky_tex;
static uint16_t mode7_gpu_sky_id = 0;
static int m7_loc_res = -1, m7_loc_horizon = -1, m7_loc_cam = -1, m7_loc_fwd = -1;
static int m7_loc_proj = -1, m7_loc_fsize = -1, m7_loc_sscroll = -1, m7_loc_ssize = -1;
static int m7_loc_sbands = -1, m7_loc_hassky = -1, m7_loc_oob = -1;
static int m7_loc_fogp = -1, m7_loc_fogc = -1, m7_loc_ftex = -1, m7_loc_stex = -1;

static const char* mode7_vs =
    "#version 330\n"
    "in vec3 vertexPosition;\n"
    "in vec2 vertexTexCoord;\n"
    "uniform mat4 mvp;\n"
    "out vec2 fragTexCoord;\n"
    "void main() {\n"
    "    fragTexCoord = vertexTexCoord;\n"
    "    gl_Position = mvp * vec4(vertexPosition, 1.0);\n"
    "}\n";

static const char* mode7_fs =
    "#version 330\n"
    "in vec2 fragTexCoord;\n"
    "uniform sampler2D uFloorTex;\n"
    "uniform sampler2D uSkyTex;\n"
    "uniform vec2 uRes;\n"
    "uniform float uHorizon;\n"
    "uniform vec2 uCamPos;\n"
    "uniform vec2 uFwd;\n"
    "uniform float uProj;\n"
    "uniform vec2 uFloorSize;\n"
    "uniform float uSkyScroll;\n"
    "uniform vec2 uSkySize;\n"
    "uniform vec2 uSkyBands;\n"
    "uniform int uHasSky;\n"
    "uniform int uOobMode;\n"
    "uniform vec2 uFogParams;\n"
    "uniform vec3 uFogColor;\n"
    "out vec4 finalColor;\n"
    "void main() {\n"
    "    float sx = floor(fragTexCoord.x * uRes.x);\n"
    "    float sy = floor(fragTexCoord.y * uRes.y);\n"
    "    float halfW = uRes.x * 0.5;\n"
    "    if (sy < uHorizon) {\n"
    "        if (uHasSky != 0 && uSkySize.x > 0.0 && uSkySize.y > 0.0) {\n"
    "            float rowY = min(floor(sy * uSkySize.y / uHorizon), uSkySize.y - 1.0);\n"
    "            float bandScroll = uSkyScroll * 0.5;\n"
    "            if (uSkyBands.y >= 0.0 && rowY >= uSkyBands.y) bandScroll = uSkyScroll;\n"
    "            else if (uSkyBands.x >= 0.0) bandScroll = (rowY < uSkyBands.x) ? floor(uSkyScroll / 8.0) : floor(uSkyScroll / 4.0);\n"
    "            float tx = mod(bandScroll + sx, uSkySize.x);\n"
    "            if (tx < 0.0) tx += uSkySize.x;\n"
    "            vec2 suv = vec2((tx + 0.5) / uSkySize.x, (rowY + 0.5) / uSkySize.y);\n"
    "            finalColor = texture(uSkyTex, suv);\n"
    "        } else {\n"
    "            float t = (sy * 60.0) / uHorizon;\n"
    "            finalColor = vec4((128.0 + t * 0.5) / 255.0, (184.0 + t * 0.3333) / 255.0, 1.0, 1.0);\n"
    "        }\n"
    "        return;\n"
    "    }\n"
    "    float dz = sy - uHorizon + 1.0;\n"
    "    float dist = uProj / dz;\n"
    "    float dxNorm = (sx - halfW) / halfW;\n"
    "    float side = dist * dxNorm;\n"
    "    vec2 right = vec2(-uFwd.y, uFwd.x);\n"
    "    vec2 world = uCamPos + uFwd * dist + right * side;\n"
    "    vec2 uv = world / uFloorSize;\n"
    "    float dDistDy = uProj / (dz * dz);\n"
    "    vec2 duDx = right * (dist / halfW) / uFloorSize;\n"
    "    vec2 duDy = -(uFwd + right * dxNorm) * dDistDy / uFloorSize;\n"
    "    float hLen = length(duDx);\n"
    "    float vLen = length(duDy);\n"
    "    if (vLen > hLen * 3.0 && vLen > 0.0) duDy *= (hLen * 3.0) / vLen;\n"
    "    vec3 col;\n"
    "    if (uOobMode == 1) {\n"
    "        col = textureGrad(uFloorTex, uv, duDx, duDy).rgb;\n"
    "    } else if (world.x >= 0.0 && world.x < uFloorSize.x && world.y >= 0.0 && world.y < uFloorSize.y) {\n"
    "        col = textureGrad(uFloorTex, uv, duDx, duDy).rgb;\n"
    "    } else if (uOobMode == 2) {\n"
    "        col = vec3(26.0/255.0, 142.0/255.0, 48.0/255.0);\n"
    "    } else {\n"
    "        int cx = int(floor(world.x / 16.0));\n"
    "        int cy = int(floor(world.y / 16.0));\n"
    "        bool isB = (((cx + cy) & 1) != 0);\n"
    "        col = isB ? vec3(38.0/255.0, 168.0/255.0, 60.0/255.0) : vec3(26.0/255.0, 142.0/255.0, 48.0/255.0);\n"
    "    }\n"
    "    if (uFogParams.x > 0.0 && dz <= uFogParams.y) {\n"
    "        float rem = (uFogParams.y - dz + 1.0) / uFogParams.y;\n"
    "        float fa = clamp(rem * rem * uFogParams.x, 0.0, 1.0);\n"
    "        col = mix(col, uFogColor, fa);\n"
    "    }\n"
    "    finalColor = vec4(col, 1.0);\n"
    "}\n";

void hal_mode7_set_options(uint8_t oob_mode, uint8_t fog_strength, uint8_t fog_rows) {
    mode7_opt_oob = (oob_mode <= M7_OOB_COLOR) ? oob_mode : M7_OOB_CHECKER;
    mode7_opt_fog_strength = (fog_strength > 100u) ? 100u : fog_strength;
    mode7_opt_fog_rows = (fog_rows > 120u) ? 120u : fog_rows;
}

static void mode7_init_gpu(void) {
    if (mode7_gpu_tried) return;
    mode7_gpu_tried = true;
    const char* cpu_env = getenv("MACONDO_MODE7_CPU");
    if (cpu_env && cpu_env[0] && cpu_env[0] != '0') return;
    mode7_shader = LoadShaderFromMemory(mode7_vs, mode7_fs);
    if (!IsShaderValid(mode7_shader) || mode7_shader.id == rlGetShaderIdDefault()) {
        printf("[HAL] Mode 7 GPU shader unavailable; using CPU fallback.\n");
        return;
    }
    Image white = GenImageColor(1, 1, WHITE);
    mode7_quad_tex = LoadTextureFromImage(white);
    UnloadImage(white);
    if (!mode7_quad_tex.id) {
        UnloadShader(mode7_shader);
        mode7_shader = (Shader){0};
        return;
    }
    m7_loc_ftex = GetShaderLocation(mode7_shader, "uFloorTex");
    m7_loc_stex = GetShaderLocation(mode7_shader, "uSkyTex");
    m7_loc_res = GetShaderLocation(mode7_shader, "uRes");
    m7_loc_horizon = GetShaderLocation(mode7_shader, "uHorizon");
    m7_loc_cam = GetShaderLocation(mode7_shader, "uCamPos");
    m7_loc_fwd = GetShaderLocation(mode7_shader, "uFwd");
    m7_loc_proj = GetShaderLocation(mode7_shader, "uProj");
    m7_loc_fsize = GetShaderLocation(mode7_shader, "uFloorSize");
    m7_loc_sscroll = GetShaderLocation(mode7_shader, "uSkyScroll");
    m7_loc_ssize = GetShaderLocation(mode7_shader, "uSkySize");
    m7_loc_sbands = GetShaderLocation(mode7_shader, "uSkyBands");
    m7_loc_hassky = GetShaderLocation(mode7_shader, "uHasSky");
    m7_loc_oob = GetShaderLocation(mode7_shader, "uOobMode");
    m7_loc_fogp = GetShaderLocation(mode7_shader, "uFogParams");
    m7_loc_fogc = GetShaderLocation(mode7_shader, "uFogColor");
    mode7_gpu_ready = true;
}

static void mode7_free_mips(void) {
    for (int i = 0; i < MODE7_MAX_MIPS; i++) {
        if (mode7_mips[i].px) {
            free(mode7_mips[i].px);
            mode7_mips[i].px = NULL;
        }
        mode7_mips[i].w = 0;
        mode7_mips[i].h = 0;
    }
    mode7_mip_count = 0;
}

static void mode7_release_cache(void) {
    mode7_free_mips();
    if (mode7_sky_px) { free(mode7_sky_px); mode7_sky_px = NULL; }
    mode7_src_id = mode7_sky_id = 0;
    mode7_src_w = mode7_src_h = mode7_sky_w = mode7_sky_h = 0;
    mode7_sky_cut1 = mode7_sky_ocean = -1;
    mode7_sky_fog = (Color){176, 212, 248, 255};
    if (mode7_tex_ready) {
        UnloadTexture(mode7_tex);
        mode7_tex_ready = false;
        mode7_tex_w = mode7_tex_h = 0;
    }
    if (mode7_gpu_floor_tex.id) {
        UnloadTexture(mode7_gpu_floor_tex);
        mode7_gpu_floor_tex = (Texture2D){0};
        mode7_gpu_floor_id = 0;
        mode7_gpu_floor_oob = 255;
    }
    if (mode7_gpu_sky_tex.id) {
        UnloadTexture(mode7_gpu_sky_tex);
        mode7_gpu_sky_tex = (Texture2D){0};
        mode7_gpu_sky_id = 0;
    }
    if (mode7_quad_tex.id) {
        UnloadTexture(mode7_quad_tex);
        mode7_quad_tex = (Texture2D){0};
    }
    if (mode7_gpu_ready && mode7_shader.id) {
        UnloadShader(mode7_shader);
        mode7_shader = (Shader){0};
    }
    mode7_gpu_ready = false;
    mode7_gpu_tried = false;
}

static void mode7_build_mips(void) {
    if (!mode7_mips[0].px || mode7_mips[0].w <= 0 || mode7_mips[0].h <= 0) return;
    mode7_mip_count = 1;
    for (int lvl = 1; lvl < MODE7_MAX_MIPS; lvl++) {
        const Mode7MipLevel* prev = &mode7_mips[lvl - 1];
        if (prev->w < 2 || prev->h < 2) break;
        int nw = prev->w >> 1;
        int nh = prev->h >> 1;
        if (nw < 8 || nh < 8) break;
        Color* dst = (Color*)malloc((size_t)nw * (size_t)nh * sizeof(Color));
        if (!dst) break;
        for (int y = 0; y < nh; y++) {
            const Color* r0 = &prev->px[(y * 2) * prev->w];
            const Color* r1 = &prev->px[(y * 2 + 1) * prev->w];
            Color* out = &dst[y * nw];
            for (int x = 0; x < nw; x++) {
                int sx = x * 2;
                Color a = r0[sx], b = r0[sx + 1], c = r1[sx], d = r1[sx + 1];
                out[x].r = (uint8_t)((a.r + b.r + c.r + d.r + 2) >> 2);
                out[x].g = (uint8_t)((a.g + b.g + c.g + d.g + 2) >> 2);
                out[x].b = (uint8_t)((a.b + b.b + c.b + d.b + 2) >> 2);
                out[x].a = 255;
            }
        }
        mode7_mips[lvl].px = dst;
        mode7_mips[lvl].w = nw;
        mode7_mips[lvl].h = nh;
        mode7_mip_count = lvl + 1;
    }
}

static void mode7_analyze_sky_bands(void) {
    mode7_sky_cut1 = -1;
    mode7_sky_ocean = -1;
    if (!mode7_sky_px || mode7_sky_w < 16 || mode7_sky_h < 24) return;
    /* Find a clean flat sky row (between 25% and 55% height) so clouds/sun
     * parallax independently without slicing mountain peaks. */
    int y0 = mode7_sky_h / 4;
    int y1 = (mode7_sky_h * 55) / 100;
    for (int y = y0; y <= y1; y++) {
        const Color* row = &mode7_sky_px[y * mode7_sky_w];
        Color ref = row[0];
        bool flat = true;
        for (int x = 1; x < mode7_sky_w; x++) {
            int dr = (int)row[x].r - (int)ref.r;
            int dg = (int)row[x].g - (int)ref.g;
            int db = (int)row[x].b - (int)ref.b;
            if (dr < -M7_SKY_FLAT_TOL_8 || dr > M7_SKY_FLAT_TOL_8 ||
                dg < -M7_SKY_FLAT_TOL_8 || dg > M7_SKY_FLAT_TOL_8 ||
                db < -M7_SKY_FLAT_TOL_8 || db > M7_SKY_FLAT_TOL_8) {
                flat = false;
                break;
            }
        }
        if (flat) {
            mode7_sky_cut1 = y;
            break;
        }
    }
    /* Detect a sharp horizon water strip near the bottom (75%..94% height). */
    int oy0 = (mode7_sky_h * 3) / 4;
    int oy1 = (mode7_sky_h * 94) / 100;
    int best_diff = 0;
    int best_y = -1;
    for (int y = oy0; y <= oy1; y++) {
        const Color* prev = &mode7_sky_px[(y - 1) * mode7_sky_w];
        const Color* curr = &mode7_sky_px[y * mode7_sky_w];
        int diff = 0;
        for (int x = 0; x < mode7_sky_w; x += 4) {
            int dr = (int)curr[x].r - (int)prev[x].r;
            int dg = (int)curr[x].g - (int)prev[x].g;
            int db = (int)curr[x].b - (int)prev[x].b;
            if (dr < 0) dr = -dr;
            if (dg < 0) dg = -dg;
            if (db < 0) db = -db;
            diff += dr + dg + db;
        }
        if (diff > best_diff) {
            best_diff = diff;
            best_y = y;
        }
    }
    int samples = (mode7_sky_w + 3) / 4;
    if (best_y > 0 && best_diff > samples * M7_SKY_OCEAN_MIN_DIFF_8) {
        mode7_sky_ocean = best_y;
    }
    /* Compute atmospheric horizon haze tint from the flat sky band above the hills
     * (or upper-third sky row when no flat band is detected). */
    {
        int fog_y = (mode7_sky_cut1 >= 0) ? mode7_sky_cut1 : (mode7_sky_h / 3);
        const Color* frow = &mode7_sky_px[fog_y * mode7_sky_w];
        uint32_t sr = 0, sg = 0, sb = 0, cnt = 0;
        for (int x = 0; x < mode7_sky_w; x += 2) {
            sr += frow[x].r; sg += frow[x].g; sb += frow[x].b; cnt++;
        }
        if (cnt > 0) {
            mode7_sky_fog.r = (uint8_t)(sr / cnt);
            mode7_sky_fog.g = (uint8_t)(sg / cnt);
            mode7_sky_fog.b = (uint8_t)(sb / cnt);
            mode7_sky_fog.a = 255;
        }
    }
}

static bool mode7_cache_sprite(uint16_t sprite_id, uint16_t* cached_id,
                               Color** cached_px, int* cached_w, int* cached_h) {
    if (sprite_id == 0 || sprite_id >= HAL_MAX_TEXTURES || !sprite_table[sprite_id].loaded)
        return false;
    if (*cached_id == sprite_id && *cached_px && *cached_w > 0 && *cached_h > 0)
        return true;
    SpriteSlot* slot = &sprite_table[sprite_id];
    Image img = {0};
    bool own_img = false;
    if (slot->has_image && slot->image.data) {
        img = ImageCopy(slot->image);
        own_img = true;
    } else if (ensure_sprite_texture(slot) && slot->tex.id) {
        img = LoadImageFromTexture(slot->tex);
        own_img = true;
    } else {
        return false;
    }
    if (!img.data || img.width <= 0 || img.height <= 0) {
        if (own_img && img.data) UnloadImage(img);
        return false;
    }
    ImageFormat(&img, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
    Color* loaded = LoadImageColors(img);
    size_t count = (size_t)img.width * (size_t)img.height;
    Color* copy = (Color*)malloc(count * sizeof(Color));
    if (!loaded || !copy) {
        if (loaded) UnloadImageColors(loaded);
        if (copy) free(copy);
        UnloadImage(img);
        return false;
    }
    memcpy(copy, loaded, count * sizeof(Color));
    UnloadImageColors(loaded);
    if (*cached_px) free(*cached_px);
    *cached_px = copy;
    *cached_w = img.width;
    *cached_h = img.height;
    *cached_id = sprite_id;
    UnloadImage(img);
    return true;
}

static void render_mode7_background(uint16_t ground_id) {
    uint16_t prev_src_id = mode7_src_id;
    if (!mode7_cache_sprite(ground_id, &mode7_src_id, &mode7_mips[0].px,
                            &mode7_src_w, &mode7_src_h))
        return;
    if (prev_src_id != mode7_src_id || mode7_mip_count == 0) {
        Color* base = mode7_mips[0].px;
        mode7_mips[0].px = NULL;
        mode7_free_mips();
        mode7_mips[0].px = base;
        mode7_mips[0].w = mode7_src_w;
        mode7_mips[0].h = mode7_src_h;
        mode7_build_mips();
    }

    int vw = virtual_width > 0 ? virtual_width : 320;
    int vh = virtual_height > 0 ? virtual_height : 240;
    int horizon = (int)m7_clamp_horizon((int32_t)hw_layer_sy[1], vh);

    bool has_sky = false;
    if (background_layer_ids[1] != 0) {
        uint16_t prev_sky_id = mode7_sky_id;
        has_sky = mode7_cache_sprite(background_layer_ids[1], &mode7_sky_id,
                                     &mode7_sky_px, &mode7_sky_w, &mode7_sky_h);
        if (has_sky && prev_sky_id != mode7_sky_id) {
            mode7_analyze_sky_bands();
        }
    }

    int32_t clamped_zoom = m7_clamp_zoom((int32_t)hw_affine_sx[0]);
    float rad = (float)hw_affine_angle[0] * 0.0174532925f;
    float fx = cosf(rad);
    float fy = sinf(rad);
    float proj = (float)M7_PROJ_BASE * (100.0f / (float)clamped_zoom);
    int sky_scroll = (int)hw_layer_sx[1];

    /* Primary path: GPU GLSL 330 shader (any resolution, zero per-frame upload,
     * analytic derivative trilinear mipmaps, matching checkerboard & haze). */
    mode7_init_gpu();
    if (mode7_gpu_ready) {
        if (mode7_gpu_floor_id != mode7_src_id || !mode7_gpu_floor_tex.id) {
            if (mode7_gpu_floor_tex.id) UnloadTexture(mode7_gpu_floor_tex);
            Image fimg = {mode7_mips[0].px, mode7_src_w, mode7_src_h, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
            mode7_gpu_floor_tex = LoadTextureFromImage(fimg);
            if (mode7_gpu_floor_tex.id) {
                GenTextureMipmaps(&mode7_gpu_floor_tex);
                SetTextureFilter(mode7_gpu_floor_tex, TEXTURE_FILTER_TRILINEAR);
                mode7_gpu_floor_id = mode7_src_id;
                mode7_gpu_floor_oob = 255;
            }
        }
        if (mode7_gpu_floor_tex.id && mode7_gpu_floor_oob != mode7_opt_oob) {
            SetTextureWrap(mode7_gpu_floor_tex,
                           mode7_opt_oob == M7_OOB_WRAP ? TEXTURE_WRAP_REPEAT : TEXTURE_WRAP_CLAMP);
            mode7_gpu_floor_oob = mode7_opt_oob;
        }
        if (has_sky && (mode7_gpu_sky_id != mode7_sky_id || !mode7_gpu_sky_tex.id)) {
            if (mode7_gpu_sky_tex.id) UnloadTexture(mode7_gpu_sky_tex);
            Image simg = {mode7_sky_px, mode7_sky_w, mode7_sky_h, 1, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8};
            mode7_gpu_sky_tex = LoadTextureFromImage(simg);
            if (mode7_gpu_sky_tex.id) {
                SetTextureFilter(mode7_gpu_sky_tex, TEXTURE_FILTER_POINT);
                SetTextureWrap(mode7_gpu_sky_tex, TEXTURE_WRAP_CLAMP);
                mode7_gpu_sky_id = mode7_sky_id;
            }
        }
        if (mode7_gpu_floor_tex.id) {
            float res[2] = {(float)vw, (float)vh};
            float fhoriz = (float)horizon;
            float cam[2] = {(float)hw_affine_px[0], (float)hw_affine_py[0]};
            float fwd[2] = {fx, fy};
            float fsize[2] = {(float)mode7_src_w, (float)mode7_src_h};
            float fscroll = (float)sky_scroll;
            float ssize[2] = {(float)mode7_sky_w, (float)mode7_sky_h};
            float sbands[2] = {(float)mode7_sky_cut1, (float)mode7_sky_ocean};
            int i_hassky = (has_sky && mode7_gpu_sky_tex.id) ? 1 : 0;
            int i_oob = (int)mode7_opt_oob;
            float fogp[2] = {(float)mode7_opt_fog_strength * 0.01f, (float)mode7_opt_fog_rows};
            float fogc[3] = {
                (float)mode7_sky_fog.r / 255.0f,
                (float)mode7_sky_fog.g / 255.0f,
                (float)mode7_sky_fog.b / 255.0f
            };
            SetShaderValue(mode7_shader, m7_loc_res, res, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_horizon, &fhoriz, SHADER_UNIFORM_FLOAT);
            SetShaderValue(mode7_shader, m7_loc_cam, cam, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_fwd, fwd, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_proj, &proj, SHADER_UNIFORM_FLOAT);
            SetShaderValue(mode7_shader, m7_loc_fsize, fsize, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_sscroll, &fscroll, SHADER_UNIFORM_FLOAT);
            SetShaderValue(mode7_shader, m7_loc_ssize, ssize, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_sbands, sbands, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_hassky, &i_hassky, SHADER_UNIFORM_INT);
            SetShaderValue(mode7_shader, m7_loc_oob, &i_oob, SHADER_UNIFORM_INT);
            SetShaderValue(mode7_shader, m7_loc_fogp, fogp, SHADER_UNIFORM_VEC2);
            SetShaderValue(mode7_shader, m7_loc_fogc, fogc, SHADER_UNIFORM_VEC3);
            BeginShaderMode(mode7_shader);
            SetShaderValueTexture(mode7_shader, m7_loc_ftex, mode7_gpu_floor_tex);
            if (i_hassky) SetShaderValueTexture(mode7_shader, m7_loc_stex, mode7_gpu_sky_tex);
            DrawTexturePro(mode7_quad_tex, (Rectangle){0, 0, 1, 1},
                           (Rectangle){0, 0, (float)vw, (float)vh},
                           (Vector2){0, 0}, 0.0f, WHITE);
            EndShaderMode();
            return;
        }
    }

    /* Fallback path: CPU fixed-point 16.16 mipmapped rasterizer. */
    if (vw > MODE7_MAX_W) vw = MODE7_MAX_W;
    if (vh > MODE7_MAX_H) vh = MODE7_MAX_H;
    horizon = (int)m7_clamp_horizon((int32_t)hw_layer_sy[1], vh);

    if (!mode7_tex_ready || mode7_tex_w != vw || mode7_tex_h != vh) {
        if (mode7_tex_ready) UnloadTexture(mode7_tex);
        Image blank = GenImageColor(vw, vh, (Color){120, 180, 255, 255});
        mode7_tex = LoadTextureFromImage(blank);
        UnloadImage(blank);
        SetTextureFilter(mode7_tex, TEXTURE_FILTER_POINT);
        mode7_tex_ready = (mode7_tex.id != 0);
        mode7_tex_w = vw;
        mode7_tex_h = vh;
        if (!mode7_tex_ready) return;
    }

    /* Multi-band seam-free parallax skyline above the horizon */
    if (has_sky && mode7_sky_w > 0 && mode7_sky_h > 0) {
        for (int sy = 0; sy < horizon; sy++) {
            int row_y = sy * mode7_sky_h / horizon;
            if (row_y >= mode7_sky_h) row_y = mode7_sky_h - 1;
            int band_scroll;
            if (mode7_sky_ocean >= 0 && row_y >= mode7_sky_ocean) {
                band_scroll = sky_scroll;           /* ocean shimmer horizon (1x) */
            } else if (mode7_sky_cut1 >= 0) {
                band_scroll = (row_y < mode7_sky_cut1)
                    ? (sky_scroll >> 3)             /* sky, clouds & sun (0.125x) */
                    : (sky_scroll >> 2);            /* mountains & hills (0.25x)  */
            } else {
                band_scroll = sky_scroll >> 1;      /* unified silhouette (0.5x)  */
            }
            const Color* srow = &mode7_sky_px[row_y * mode7_sky_w];
            Color* drow = &mode7_fb[sy * vw];
            int tx = band_scroll % mode7_sky_w;
            if (tx < 0) tx += mode7_sky_w;
            for (int sx = 0; sx < vw; sx++) {
                drow[sx] = srow[tx];
                if (++tx >= mode7_sky_w) tx = 0;
            }
        }
    } else {
        for (int sy = 0; sy < horizon; sy++) {
            uint8_t t = (uint8_t)(sy * 60 / horizon);
            Color sky_c = {(uint8_t)(128 + t / 2), (uint8_t)(184 + t / 3), 255, 255};
            Color* drow = &mode7_fb[sy * vw];
            for (int sx = 0; sx < vw; sx++) drow[sx] = sky_c;
        }
    }

    /* Fixed-point 16.16 mipmapped Mode 7 perspective floor */
    float cam_x = (float)hw_affine_px[0];
    float cam_y = (float)hw_affine_py[0];
    float rx = -fy;
    float ry = fx;
    float half_w = (float)vw * 0.5f;
    float inv_half_w = 1.0f / half_w;
    float prev_dist = 0.0f;

    const Color grass_a = {M7_GRASS_A_R, M7_GRASS_A_G, M7_GRASS_A_B, 255};
    const Color grass_b = {M7_GRASS_B_R, M7_GRASS_B_G, M7_GRASS_B_B, 255};

    for (int sy = horizon; sy < vh; sy++) {
        int dz_i = sy - horizon + 1;
        float dz = (float)dz_i;
        float dist = proj / dz;
        float step = dist * inv_half_w;
        float step_v = (prev_dist > dist) ? (prev_dist - dist) : dist;
        prev_dist = dist;
        int32_t step_h_q16 = (int32_t)(step * 65536.0f);
        int32_t step_v_q16 = (step_v < 32767.0f) ? (int32_t)(step_v * 65536.0f) : 0x7FFFFFFF;
        int lvl = m7_select_mip_aniso(step_h_q16, step_v_q16, mode7_mip_count);
        const Mode7MipLevel* m = &mode7_mips[lvl];
        const Color* mip_px = m->px;
        int mw = m->w;
        int mh = m->h;
        float inv_scale = 1.0f / (float)(1 << lvl);

        float step_x = rx * step;
        float step_y = ry * step;
        float wx0 = cam_x + fx * dist - step_x * half_w;
        float wy0 = cam_y + fy * dist - step_y * half_w;

        int64_t wx_fp = (int64_t)(wx0 * inv_scale * 65536.0f);
        int64_t wy_fp = (int64_t)(wy0 * inv_scale * 65536.0f);
        int64_t dx_fp = (int64_t)(step_x * inv_scale * 65536.0f);
        int64_t dy_fp = (int64_t)(step_y * inv_scale * 65536.0f);
        int chk_shift = (lvl < 4) ? (4 - lvl) : 0;
        uint8_t fog_a = m7_fog_alpha_q8(dz_i, (int32_t)mode7_opt_fog_rows,
                                        (int32_t)mode7_opt_fog_strength);
        unsigned inv_fog = 255u - (unsigned)fog_a;

        Color* drow = &mode7_fb[sy * vw];
        for (int sx = 0; sx < vw; sx++) {
            int ix = (int)(wx_fp >> 16);
            int iy = (int)(wy_fp >> 16);
            Color c;
            if (mode7_opt_oob == M7_OOB_WRAP) {
                ix %= mw; if (ix < 0) ix += mw;
                iy %= mh; if (iy < 0) iy += mh;
                c = mip_px[iy * mw + ix];
            } else if ((unsigned)ix < (unsigned)mw && (unsigned)iy < (unsigned)mh) {
                c = mip_px[iy * mw + ix];
            } else if (mode7_opt_oob == M7_OOB_COLOR) {
                c = grass_a;
            } else {
                c = m7_checker_is_b(ix, iy, chk_shift) ? grass_b : grass_a;
            }
            if (fog_a > 0u) {
                c.r = (uint8_t)(((unsigned)c.r * inv_fog + (unsigned)mode7_sky_fog.r * (unsigned)fog_a) >> 8);
                c.g = (uint8_t)(((unsigned)c.g * inv_fog + (unsigned)mode7_sky_fog.g * (unsigned)fog_a) >> 8);
                c.b = (uint8_t)(((unsigned)c.b * inv_fog + (unsigned)mode7_sky_fog.b * (unsigned)fog_a) >> 8);
            }
            drow[sx] = c;
            wx_fp += dx_fp;
            wy_fp += dy_fp;
        }
    }

    UpdateTexture(mode7_tex, mode7_fb);
    DrawTexture(mode7_tex, 0, 0, WHITE);
}

void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer) {
    if (layer >= HAL_BACKGROUND_LAYERS) return;
    if (sprite_id == 0 || sprite_id >= HAL_MAX_TEXTURES || !sprite_table[sprite_id].loaded) {
        background_layer_ids[layer] = 0;
        if (!layer) background_sprite_id = 0;
        return;
    }
    background_layer_ids[layer] = sprite_id;
    if (layer) return;  /* Extra layers are always parallax strips / sky. */
    background_sprite_id = sprite_id;
    SpriteSlot* slot = &sprite_table[sprite_id];
    if (slot->video) {
        if (active_video_id != sprite_id) {
            if (active_video_id > 0 && active_video_id < HAL_MAX_TEXTURES &&
                video_table[active_video_id].loaded)
                stop_video_playback(&video_table[active_video_id]);
            active_video_id = sprite_id;
            start_video_playback((int)sprite_id, 1);
        }
        draw_video_layer((int)sprite_id);
        return;
    }
    /* Software Mode 7 perspective plane when VIDEO_MODE_MODE7 is active. */
    if (hw_video_mode == 7) {
        flush_instances();
        render_mode7_background(sprite_id);
        return;
    }
    /* Short strips are parallax bands: hal_draw_tilemap places them at a
     * distance-dependent speed. Stretching one over the whole frame would
     * duplicate it. */
    if (slot->height < 240) return;
    if (render_mode != HAL_RENDER_IMMEDIATE && atlas_ready && slot->atlas_member) {
        DrawTexturePro(atlas_texture, slot->atlas_rect,
                       (Rectangle){0, 0, 320, 240}, (Vector2){0, 0}, 0.0f, WHITE);
        return;
    }
    if (!ensure_sprite_texture(slot)) return;
    /* Apply VIDEO_MODE_AFFINE (2) rotation/scale/pivot or layer 0 scroll offset. */
    if (hw_video_mode == 2) {
        float sx = (hw_affine_sx[0] ? hw_affine_sx[0] : 100.0f) / 100.0f;
        float sy = (hw_affine_sy[0] ? hw_affine_sy[0] : 100.0f) / 100.0f;
        float px = hw_affine_px[0] ? (float)hw_affine_px[0] : 160.0f;
        float py = hw_affine_py[0] ? (float)hw_affine_py[0] : 120.0f;
        float dw = 320.0f * sx, dh = 240.0f * sy;
        DrawTexturePro(slot->tex,
                       (Rectangle){(float)hw_layer_sx[0], (float)hw_layer_sy[0],
                                   (float)slot->tex.width, (float)slot->tex.height},
                       (Rectangle){px, py, dw, dh},
                       (Vector2){dw * 0.5f, dh * 0.5f},
                       (float)hw_affine_angle[0], WHITE);
        return;
    }
    DrawTexturePro(slot->tex,
                   (Rectangle){(float)hw_layer_sx[0], (float)hw_layer_sy[0],
                               (float)slot->tex.width, (float)slot->tex.height},
                   (Rectangle){0, 0, 320, 240}, (Vector2){0, 0}, 0.0f, WHITE);
}

void hal_draw_background(uint16_t sprite_id) { hal_draw_background_layer(sprite_id, 0); }

void hal_clear_background(void) {
    background_sprite_id = 0;
    for (int layer = 0; layer < HAL_BACKGROUND_LAYERS; layer++) background_layer_ids[layer] = 0;
}

void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) {
    fade_color = (Color){r, g, b, 255};
}

static void fade_to(float target, uint16_t frames) {
    fade_target = target;
    fade_frames_left = frames;
    if (frames == 0) {
        fade_alpha = target;
        fade_step = 0.0f;
    } else {
        fade_step = (target - fade_alpha) / frames;
    }
}

void hal_fade_in(uint16_t frames) {
    fade_alpha = 255.0f;
    fade_to(0.0f, frames);
}

void hal_fade_out(uint16_t frames) {
    fade_to(255.0f, frames);
}

static void handle_fullscreen_toggle(void) {
    bool alt = IsKeyDown(KEY_LEFT_ALT) || IsKeyDown(KEY_RIGHT_ALT);
    /* Borderless fullscreen keeps the desktop resolution (exclusive fullscreen
       would switch the monitor to 320x240); the same keys restore the window. */
    if (alt && (IsKeyPressed(KEY_ENTER) || IsKeyPressed(KEY_KP_ENTER))) ToggleBorderlessWindowed();
}

void hal_begin_frame(void) {
    handle_fullscreen_toggle();
    if (fade_frames_left) {
        fade_alpha += fade_step;
        if (--fade_frames_left == 0) fade_alpha = fade_target;
    }
    if (audio_ready) {
        for (int i = 0; i < MAX_MUSIC; i++) {
            if (music_table[i].loaded && IsMusicStreamPlaying(music_table[i].music))
                UpdateMusicStream(music_table[i].music);
        }
    }
    if (active_video_id > 0 && active_video_id < HAL_MAX_TEXTURES) {
        DesktopVideo* video = &video_table[active_video_id];
        if (video->loaded && video->playing) {
            if (!video->paused) {
                double dt = (double)GetFrameTime();
                if (dt > 0.1) dt = 0.1;
                video->elapsed += dt;
                if (video->is_mpeg && video->plm) {
                    plm_decode(video->plm, dt);
                    pump_desktop_mpeg_audio(video);
                    if (!video->loop && plm_has_ended(video->plm)) {
                        stop_video_playback(video);
                        active_video_id = 0;
                    }
                }
                if (audio_ready && video->has_music) UpdateMusicStream(video->music);
            }
        }
    }
    if (atlas_dirty && render_mode != HAL_RENDER_IMMEDIATE) rebuild_atlas();
    instance_count = 0;
    if (screen_target_ready) {
        BeginTextureMode(screen_target);
        /* Keep the virtual HUD/sprite layer transparent while a video is active
           so the video renders directly at full window/fullscreen resolution. */
        ClearBackground(has_active_video() ? BLANK : (Color){12, 14, 24, 255});
    } else {
        BeginDrawing();
        ClearBackground(has_active_video() ? BLACK : (Color){12, 14, 24, 255});
        if (has_active_video())
            draw_video_fitted(active_video_id, (float)GetScreenWidth(), (float)GetScreenHeight());
    }
}

void hal_draw_sprite(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_id == 0 || sprite_id >= HAL_MAX_TEXTURES) return;
    SpriteSlot* slot = &sprite_table[sprite_id];

    if (!slot->loaded) {
        /* Geometric fallback if no image is loaded */
        flush_instances();
        DrawRectangle(x - 6, y - 6, 12, 12, get_retro_color(sprite_id));
        return;
    }
    float w = (float)slot->width, h = (float)slot->height;
    /* Centered using Macondo Game Engine style */
    float left = (float)(x - slot->width / 2), top = (float)(y - slot->height / 2);
    bool use_atlas = render_mode != HAL_RENDER_IMMEDIATE && atlas_ready && slot->atlas_member;

    if (use_atlas && render_mode == HAL_RENDER_INSTANCED && instancing_ready) {
        if (instance_count >= HAL_MAX_INSTANCES) flush_instances();
        float u0 = slot->u0, v0 = slot->v0, u1 = slot->u1, v1 = slot->v1;
        SpriteInstance* instance = &instances[instance_count++];
        instance->x = left; instance->y = top; instance->w = w; instance->h = h;
        instance->u0 = (flip & 1) ? u1 : u0; instance->u1 = (flip & 1) ? u0 : u1;
        instance->v0 = (flip & 2) ? v1 : v0; instance->v1 = (flip & 2) ? v0 : v1;
    } else if (use_atlas) {
        /* Every sprite samples the same texture, so rlgl batches them into one draw call. */
        Rectangle src = slot->atlas_rect;
        if (flip & 1) src.width = -src.width;
        if (flip & 2) src.height = -src.height;
        DrawTexturePro(atlas_texture, src, (Rectangle){left, top, w, h}, (Vector2){0, 0}, 0.0f, WHITE);
    } else {
        if (!ensure_sprite_texture(slot)) return;
        Rectangle src = {0.0f, 0.0f, (flip & 1) ? -w : w, (flip & 2) ? -h : h};
        DrawTextureRec(slot->tex, src, (Vector2){left, top}, WHITE);
    }
}

void hal_draw_text(const char* text, int16_t x, int16_t y, uint8_t color_id) {
    flush_instances();
    Color color = get_retro_color(color_id ? color_id : hal_text_color);
    Color shadow = {10, 14, 28, 220};
    if (active_font_id < HAL_MAX_TEXTURES && font_table[active_font_id].loaded) {
        if (hw_video_mode == 7)
            DrawTextEx(font_table[active_font_id].font, text, (Vector2){(float)(x + 1), (float)(y + 1)}, 10.0f, 1.0f, shadow);
        DrawTextEx(font_table[active_font_id].font, text, (Vector2){(float)x, (float)y}, 10.0f, 1.0f, color);
    } else {
        if (hw_video_mode == 7)
            DrawText(text, x + 1, y + 1, 10, shadow);
        DrawText(text, x, y, 10, color);
    }
}

void hal_set_video_mode(int16_t mode) { hw_video_mode = mode; }
void hal_set_layer_scroll(uint8_t layer, int16_t scroll_x, int16_t scroll_y) {
    if (layer < 4) { hw_layer_sx[layer] = scroll_x; hw_layer_sy[layer] = scroll_y; }
}
void hal_set_layer_affine(uint8_t layer, int16_t scale_x, int16_t scale_y,
                          int16_t angle, int16_t pivot_x, int16_t pivot_y) {
    if (layer < 4) {
        hw_affine_sx[layer] = scale_x ? scale_x : 100;
        hw_affine_sy[layer] = scale_y ? scale_y : 100;
        hw_affine_angle[layer] = angle;
        hw_affine_px[layer] = pivot_x;
        hw_affine_py[layer] = pivot_y;
    }
}
int16_t hal_mode7_horizon(void) {
    int32_t vh = virtual_height > 0 ? virtual_height : 240;
    return (int16_t)m7_clamp_horizon((int32_t)hw_layer_sy[1], vh);
}
void hal_mode7_project(int16_t wx, int16_t wy, int16_t* sx, int16_t* sy,
                       int16_t* depth, int16_t* vis) {
    int32_t vw = virtual_width > 0 ? virtual_width : 320;
    int32_t vh = virtual_height > 0 ? virtual_height : 240;
    int32_t osx = 0, osy = 0, odepth = 0, ovis = 0;
    m7_project_point((int32_t)hw_affine_px[0], (int32_t)hw_affine_py[0],
                     (int32_t)hw_affine_angle[0], (int32_t)hw_affine_sx[0],
                     (int32_t)hw_layer_sy[1], vw, vh,
                     (int32_t)wx, (int32_t)wy,
                     &osx, &osy, &odepth, &ovis);
    if (sx) *sx = (int16_t)osx;
    if (sy) *sy = (int16_t)osy;
    if (depth) *depth = (int16_t)(odepth > 32767 ? 32767 : (odepth < -32768 ? -32768 : odepth));
    if (vis) *vis = (int16_t)ovis;
}
int16_t hal_mode7_unproject(int16_t sx, int16_t sy, int16_t* wx, int16_t* wy) {
    int32_t vw = virtual_width > 0 ? virtual_width : 320;
    int32_t vh = virtual_height > 0 ? virtual_height : 240;
    int32_t owx = 0, owy = 0;
    int ok = m7_unproject_point((int32_t)hw_affine_px[0], (int32_t)hw_affine_py[0],
                                (int32_t)hw_affine_angle[0], (int32_t)hw_affine_sx[0],
                                (int32_t)hw_layer_sy[1], vw, vh,
                                (int32_t)sx, (int32_t)sy,
                                &owx, &owy);
    if (wx) *wx = (int16_t)(owx > 32767 ? 32767 : (owx < -32768 ? -32768 : owx));
    if (wy) *wy = (int16_t)(owy > 32767 ? 32767 : (owy < -32768 ? -32768 : owy));
    return (int16_t)ok;
}
static RcState rc_state;
static Texture2D rc_tex;
static bool rc_tex_ready = false;

static void rc_release_cache(void) {
    if (rc_tex_ready) {
        UnloadTexture(rc_tex);
        rc_tex = (Texture2D){0};
        rc_tex_ready = false;
    }
    rc_state.active = 0;
    rc_state.textures_ready = 0;
    memset(rc_state.tex_loaded, 0, sizeof(rc_state.tex_loaded));
}

static bool rc_fetch_sprite_rgba(uint16_t id, Image* out_img, bool* out_own) {
    *out_own = false;
    if (id == 0 || id >= HAL_MAX_TEXTURES || !sprite_table[id].loaded) return false;
    SpriteSlot* slot = &sprite_table[id];
    if (slot->has_image && slot->image.data) {
        *out_img = slot->image;
        return true;
    }
    if (slot->path[0]) {
        Image img = load_sprite_image(slot->path);
        if (img.data) {
            *out_img = img;
            *out_own = true;
            return true;
        }
    }
    if (ensure_sprite_texture(slot) && slot->tex.id) {
        Image img = LoadImageFromTexture(slot->tex);
        if (img.data) {
            ImageFormat(&img, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
            *out_img = img;
            *out_own = true;
            return true;
        }
    }
    return false;
}

static void rc_load_wall_group(int wall_idx, const uint16_t* ids, int count) {
    Image imgs[4];
    bool owns[4];
    const uint8_t* ptrs[4];
    int ws[4], hs[4];
    int i;
    bool ok = true;
    memset(imgs, 0, sizeof(imgs));
    memset(owns, 0, sizeof(owns));
    for (i = 0; i < count; i++) {
        if (!rc_fetch_sprite_rgba(ids[i], &imgs[i], &owns[i])) {
            ok = false;
            break;
        }
        ptrs[i] = (const uint8_t*)imgs[i].data;
        ws[i] = imgs[i].width;
        hs[i] = imgs[i].height;
    }
    if (ok) {
        rc_set_wall_from_strips(&rc_state, wall_idx, ptrs, ws, hs, count);
    }
    for (i = 0; i < count; i++) {
        if (owns[i] && imgs[i].data) UnloadImage(imgs[i]);
    }
}

static void rc_ensure_textures(void) {
    static const uint16_t w1[4] = {2, 3, 4, 5};
    static const uint16_t w2[4] = {6, 7, 8, 9};
    static const uint16_t w3[4] = {10, 11, 12, 13};
    static const uint16_t w4[4] = {14, 15, 16, 17};
    static const uint16_t d5[2] = {18, 19};
    static const uint16_t d6[2] = {20, 21};
    if (rc_state.textures_ready) return;
    rc_load_wall_group(0, w1, 4);
    rc_load_wall_group(1, w2, 4);
    rc_load_wall_group(2, w3, 4);
    rc_load_wall_group(3, w4, 4);
    rc_load_wall_group(4, d5, 2);
    rc_load_wall_group(5, d6, 2);
    rc_state.textures_ready = 1;
}

void hal_raycast_event(uint8_t effect_type, int16_t p1, int16_t p2,
                       int16_t* array_cells, int32_t max_cells) {
    rc_init(&rc_state);
    if (effect_type == 5) {
        rc_state.map_base = p1;
        rc_state.zbuf_base = p2;
        rc_state.active = 1;
        rc_state.textures_ready = 0;
        memset(rc_state.tex_loaded, 0, sizeof(rc_state.tex_loaded));
        return;
    }
    if (effect_type == 6) {
        rc_state.px_maco = p1;
        rc_state.py_maco = p2;
        return;
    }
    if (effect_type == 7) {
        if (!rc_state.active) return;
        rc_state.ang_deg = p1;
        rc_state.bob_y = p2;
        rc_ensure_textures();
        if (array_cells && max_cells > 0) {
            rc_sync_map(&rc_state, array_cells, rc_state.map_base, max_cells);
        }
        rc_render(&rc_state, array_cells, rc_state.zbuf_base, max_cells);
        return;
    }
}

void hal_raycast_present(void) {
    if (!rc_state.active || !rc_state.initialized) return;
    flush_instances();
    if (!rc_tex_ready) {
        Image blank = GenImageColor(RC_W, RC_H, (Color){10, 14, 22, 255});
        ImageFormat(&blank, PIXELFORMAT_UNCOMPRESSED_R8G8B8A8);
        rc_tex = LoadTextureFromImage(blank);
        UnloadImage(blank);
        if (rc_tex.id) {
            SetTextureFilter(rc_tex, TEXTURE_FILTER_POINT);
            rc_tex_ready = true;
        }
    }
    if (rc_tex_ready) {
        UpdateTexture(rc_tex, rc_state.fb);
        DrawTexture(rc_tex, 0, 0, WHITE);
    }
}

void hal_set_hdma_effect(uint8_t effect_type, int16_t param1, int16_t param2) {
    hw_hdma_type = effect_type;
    hw_hdma_p1 = param1;
    hw_hdma_p2 = param2;
}
void hal_set_blend(uint8_t mode, uint8_t alpha) {
    hw_blend_mode = mode;
    hw_blend_alpha = alpha;
}
void hal_set_mosaic(uint8_t level) {
    hw_mosaic_level = level > 15 ? 15 : level;
}
void hal_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    hw_win_x1 = x1; hw_win_y1 = y1; hw_win_x2 = x2; hw_win_y2 = y2;
}
#define HAL_REVERB_FRAMES 4410
static float reverb_ring[HAL_REVERB_FRAMES * 2];
static unsigned reverb_pos;

static void raylib_reverb_processor(void* buffer, unsigned int frames) {
    if (!hw_reverb_depth || !buffer) return;
    float* samples = (float*)buffer;
    float wet = (float)hw_reverb_depth / 255.0f * 0.45f;
    float fb = 0.25f + (float)hw_reverb_depth / 255.0f * 0.35f;
    for (unsigned int i = 0; i < frames; i++) {
        unsigned idx = reverb_pos * 2;
        float dl = reverb_ring[idx];
        float dr = reverb_ring[idx + 1];
        float il = samples[i * 2];
        float ir = samples[i * 2 + 1];
        reverb_ring[idx]     = il + dl * fb;
        reverb_ring[idx + 1] = ir + dr * fb;
        samples[i * 2]     = il + dl * wet;
        samples[i * 2 + 1] = ir + dr * wet;
        if (++reverb_pos >= HAL_REVERB_FRAMES) reverb_pos = 0;
    }
}

void hal_set_reverb(uint8_t depth) {
    hw_reverb_depth = depth;
    if (depth && audio_ready && !reverb_attached) {
        memset(reverb_ring, 0, sizeof(reverb_ring));
        reverb_pos = 0;
        AttachAudioMixedProcessor(raylib_reverb_processor);
        reverb_attached = true;
    } else if (!depth && reverb_attached) {
        DetachAudioMixedProcessor(raylib_reverb_processor);
        reverb_attached = false;
    }
}

void hal_set_audio_pan(int16_t handle, int16_t pan) {
    if (!audio_ready || handle <= 0) return;
    if (pan < -100) pan = -100;
    if (pan > 100) pan = 100;
    /* Raylib pan: 0.0 = right, 0.5 = center, 1.0 = left. */
    float rpan = (100.0f - (float)pan) / 200.0f;
    for (int i = 1; i < MAX_SOUNDS; i++) {
        if (sound_table[i].loaded && sound_table[i].handle == handle) {
            SetSoundPan(sound_table[i].snd, rpan);
            return;
        }
    }
    for (int i = 1; i < MAX_MUSIC; i++) {
        if (music_table[i].loaded && music_table[i].handle == handle) {
            SetMusicPan(music_table[i].music, rpan);
            return;
        }
    }
}

void hal_draw_sprite_ex(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip,
                        int16_t scale_x, int16_t scale_y, int16_t angle, uint8_t alpha) {
    flush_instances();
    float sx = (scale_x == 0 ? 100 : scale_x) / 100.0f;
    float sy = (scale_y == 0 ? 100 : scale_y) / 100.0f;
    Color tint = {255, 255, 255, alpha};
    if (hw_blend_mode == 1 && hw_blend_alpha < alpha) tint.a = hw_blend_alpha;
    if (hw_blend_mode == 4) { tint.r = 128; tint.g = 128; tint.b = 128; }

    bool custom_blend = (hw_blend_mode == 2 || hw_blend_mode == 3);
    if (hw_blend_mode == 2) BeginBlendMode(BLEND_ADDITIVE);
    else if (hw_blend_mode == 3) BeginBlendMode(BLEND_SUBTRACT_COLORS);

    if (sprite_id == 0 || sprite_id >= HAL_MAX_TEXTURES || !sprite_table[sprite_id].loaded) {
        Color c = get_retro_color(sprite_id);
        c.a = tint.a;
        float w = 16.0f * (sx < 0 ? -sx : sx);
        float h = 16.0f * (sy < 0 ? -sy : sy);
        DrawRectanglePro((Rectangle){(float)x, (float)y, w, h},
                         (Vector2){w * 0.5f, h * 0.5f}, (float)angle, c);
    } else {
        SpriteSlot* slot = &sprite_table[sprite_id];
        if (ensure_sprite_texture(slot)) {
            float w = (float)slot->width;
            float h = (float)slot->height;
            float dw = w * (sx < 0 ? -sx : sx);
            float dh = h * (sy < 0 ? -sy : sy);
            Rectangle src = {0.0f, 0.0f, (flip & 1) ? -w : w, (flip & 2) ? -h : h};
            Rectangle dst = {(float)x, (float)y, dw, dh};
            DrawTexturePro(slot->tex, src, dst, (Vector2){dw * 0.5f, dh * 0.5f},
                           (float)angle, tint);
        }
    }
    if (custom_blend) EndBlendMode();
}

void hal_end_frame(void) {
    flush_instances();
    /* Preview HDMA sky gradient overlay when active (FX_SKY_GRADIENT = 3). */
    if (hw_hdma_type == 3) {
        int band_h = hw_hdma_p1 > 0 ? hw_hdma_p1 : virtual_height / 2;
        if (band_h > virtual_height) band_h = virtual_height;
        uint8_t alpha = (uint8_t)(hw_hdma_p2 > 0 ? (hw_hdma_p2 > 160 ? 160 : hw_hdma_p2) : 64);
        for (int y = 0; y < band_h; y += 2) {
            float t = (float)y / (float)band_h;
            Color grad = {(uint8_t)(40 + t * 120), (uint8_t)(100 + t * 110), 255, (uint8_t)(alpha * (1.0f - t))};
            DrawRectangle(0, y, virtual_width, 2, grad);
        }
    }
    /* Preview hardware window mask when enabled (non-empty rect). */
    if (hw_win_x2 > hw_win_x1 && hw_win_y2 > hw_win_y1) {
        Color mask = {0, 0, 0, 210};
        if (hw_win_y1 > 0) DrawRectangle(0, 0, virtual_width, hw_win_y1, mask);
        if (hw_win_y2 < virtual_height) DrawRectangle(0, hw_win_y2, virtual_width, virtual_height - hw_win_y2, mask);
        if (hw_win_x1 > 0) DrawRectangle(0, hw_win_y1, hw_win_x1, hw_win_y2 - hw_win_y1, mask);
        if (hw_win_x2 < virtual_width) DrawRectangle(hw_win_x2, hw_win_y1, virtual_width - hw_win_x2, hw_win_y2 - hw_win_y1, mask);
    }
    bool video_active = has_active_video();
    if (fade_alpha > 0.0f && !video_active) {
        Color overlay = fade_color;
        overlay.a = (unsigned char)(fade_alpha < 255.0f ? fade_alpha : 255.0f);
        DrawRectangle(0, 0, virtual_width, virtual_height, overlay);
    }
    if (!screen_target_ready) {
        if (fade_alpha > 0.0f && video_active) {
            Color overlay = fade_color;
            overlay.a = (unsigned char)(fade_alpha < 255.0f ? fade_alpha : 255.0f);
            DrawRectangle(0, 0, GetScreenWidth(), GetScreenHeight(), overlay);
        }
        EndDrawing();
        return;
    }
    EndTextureMode();

    BeginDrawing();
    ClearBackground(BLACK);
    float sw = (float)GetScreenWidth(), sh = (float)GetScreenHeight();
    if (video_active)
        draw_video_fitted(active_video_id, sw, sh);
    float scale = sw / virtual_width < sh / virtual_height ? sw / virtual_width : sh / virtual_height;
    /* Prefer integer scaling for crisp pixels when the window is big enough. */
    if (scale >= 1.0f) scale = (float)(int)scale;
    float dw = virtual_width * scale, dh = virtual_height * scale;
    if (hw_mosaic_level > 0) {
        float block = (float)(hw_mosaic_level + 1);
        float mw = virtual_width / block, mh = virtual_height / block;
        if (mw < 1.0f) mw = 1.0f;
        if (mh < 1.0f) mh = 1.0f;
        for (int y = 0; y < (int)mh; y++) {
            for (int x = 0; x < (int)mw; x++) {
                float sx0 = x * block, sy0 = y * block;
                DrawTexturePro(screen_target.texture,
                               (Rectangle){sx0, (float)virtual_height - sy0 - block, 1.0f, -1.0f},
                               (Rectangle){(sw - dw) * 0.5f + sx0 * scale, (sh - dh) * 0.5f + sy0 * scale,
                                           block * scale, block * scale},
                               (Vector2){0, 0}, 0.0f, WHITE);
            }
        }
        if (fade_alpha > 0.0f && video_active) {
            Color overlay = fade_color;
            overlay.a = (unsigned char)(fade_alpha < 255.0f ? fade_alpha : 255.0f);
            DrawRectangle(0, 0, (int)sw, (int)sh, overlay);
        }
        EndDrawing();
        return;
    }
    if (hw_hdma_type == 1 || hw_hdma_type == 4) {
        float amp = hw_hdma_p1 ? (float)hw_hdma_p1 : 4.0f;
        float split_y = hw_hdma_p1 > 0 && hw_hdma_p1 < virtual_height ? (float)hw_hdma_p1 : (float)(virtual_height / 2);
        float shift = (float)hw_hdma_p2;
        float phase = (float)GetTime() * (hw_hdma_p2 ? (float)hw_hdma_p2 * 0.2f : 4.0f);
        float ox = (sw - dw) * 0.5f, oy = (sh - dh) * 0.5f;
        for (int y = 0; y < virtual_height; y++) {
            float dx = 0.0f;
            if (hw_hdma_type == 1) dx = sinf((float)y * 0.12f + phase) * amp;
            else if ((float)y >= split_y) dx = shift;
            DrawTexturePro(screen_target.texture,
                           (Rectangle){0, (float)(virtual_height - 1 - y), (float)virtual_width, -1.0f},
                           (Rectangle){ox + dx * scale, oy + (float)y * scale, dw, scale},
                           (Vector2){0, 0}, 0.0f, WHITE);
        }
    } else {
        DrawTexturePro(screen_target.texture,
                       (Rectangle){0, 0, (float)virtual_width, -(float)virtual_height},
                       (Rectangle){(sw - dw) * 0.5f, (sh - dh) * 0.5f, dw, dh},
                       (Vector2){0, 0}, 0.0f, WHITE);
    }
    if (fade_alpha > 0.0f && video_active) {
        Color overlay = fade_color;
        overlay.a = (unsigned char)(fade_alpha < 255.0f ? fade_alpha : 255.0f);
        DrawRectangle(0, 0, (int)sw, (int)sh, overlay);
    }
    EndDrawing();
}

bool hal_platform_solid(uint8_t map_id, int16_t world_x, int16_t world_y) {
    if (script_map_cells && script_map_solid) {
        int cell_x = world_x / 16, cell_y = world_y / 16;
        if (world_x < 0 || world_y < 0 || cell_x >= script_map_width || cell_y >= script_map_height)
            return true;
        return script_map_solid[cell_y * script_map_width + cell_x] != 0;
    }
    /* A loaded Tiled map uses the console rule (plat_solid in the native
       ports): the world is 640x240 (or as wide as a wider desktop map),
       outside it is solid except above the top. */
    if (map_id < HAL_MAX_TILED_MAPS && map_id < tiled_map_count && tiled_maps[map_id].loaded) {
        const DesktopTiledMap* map = &tiled_maps[map_id];
        int cell_x, cell_y;
        uint16_t gid, id;
        int width_px = map->width > 40 ? map->width * 16 : 640;
        if (world_x < 0 || world_x >= width_px || world_y >= 240) return true;
        if (world_y < 0) return false;
        cell_x = world_x >> 4;
        cell_y = world_y >> 4;
        if (cell_x >= map->width || cell_y >= map->height) return false;
        gid = map->cells[cell_y * map->width + cell_x];
        if (!gid || gid < map->first_gid) return false;
        id = (uint16_t)(gid - map->first_gid);
        return id < HAL_TILED_MAX_SOLID_IDS && (map->solid_ids[id >> 3] & (1u << (id & 7))) != 0;
    }
    /* Match the example Tiled maps used by the console targets. */
    if (world_x < 0 || world_x >= 640 || world_y >= 208) return true;
    if (world_y < 0) return false;
    if (map_id == 0) {
        return (world_y >= 160 && world_y < 176 &&
                ((world_x >= 80 && world_x < 144) || (world_x >= 432 && world_x < 512))) ||
               (world_y >= 144 && world_y < 160 && world_x >= 240 && world_x < 320);
    }
    return (world_y >= 160 && world_y < 176 &&
            ((world_x >= 64 && world_x < 144) || (world_x >= 368 && world_x < 432))) ||
           (world_y >= 128 && world_y < 144 && world_x >= 208 && world_x < 288) ||
           (world_y >= 144 && world_y < 160 && world_x >= 496 && world_x < 576);
}

static void draw_map_cell(int sx, int sy) {
    DrawRectangle(sx, sy, 16, 16, (Color){92, 63, 38, 255});
    DrawRectangle(sx, sy, 16, 3, (Color){100, 195, 65, 255});
}

static Color script_tile_color(uint16_t tile) {
    static const Color palette[] = {
        {0, 0, 0, 0}, {58, 44, 38, 255}, {44, 160, 92, 255}, {120, 72, 40, 255},
        {72, 112, 200, 255}, {208, 168, 56, 255}, {170, 64, 170, 255}, {220, 220, 232, 255}
    };
    return palette[tile % (sizeof(palette) / sizeof(palette[0]))];
}

static void draw_background_bands(int16_t scroll_x) {
    for (int layer = HAL_BACKGROUND_LAYERS - 1; layer >= 0; layer--) {
        uint16_t id = background_layer_ids[layer];
        if (!id || id >= HAL_MAX_TEXTURES || !sprite_table[id].loaded ||
            sprite_table[id].height >= 240) continue;
        if (!ensure_sprite_texture(&sprite_table[id])) continue;
        Texture2D tex = sprite_table[id].tex;
        if (!tex.id || tex.width <= 0) continue;
        float width = (float)tex.width, height = (float)tex.height;
        float offset = fmodf((float)scroll_x / (float)(2 << layer), width);
        Rectangle source = {0, 0, width, height};
        DrawTexturePro(tex, source, (Rectangle){-offset, 0, width, height},
                       (Vector2){0, 0}, 0.0f, WHITE);
        if (offset > 0.01f)
            DrawTexturePro(tex, source, (Rectangle){width - offset, 0, width, height},
                           (Vector2){0, 0}, 0.0f, WHITE);
    }
}

void hal_draw_tilemap(int16_t scroll_x, uint8_t map_id) {
    flush_instances();
    if (!script_map_cells && draw_loaded_tiled_map(scroll_x, map_id)) {
        draw_background_bands(scroll_x);
        return;
    }
    if (script_map_cells) {
        bool has_full_background = false;
        bool has_bands = false;
        for (int layer = 0; layer < HAL_BACKGROUND_LAYERS; layer++) {
            uint16_t id = background_layer_ids[layer];
            if (!id || id >= HAL_MAX_TEXTURES || !sprite_table[id].loaded) continue;
            if (sprite_table[id].height >= 240) has_full_background = true;
            else has_bands = true;
        }
        if (!has_full_background)
            DrawRectangle(0, 0, virtual_width, virtual_height,
                          has_bands ? (Color){88, 176, 248, 255}
                                    : (Color){18, 20, 34, 255});
        int first = scroll_x > 0 ? scroll_x / 16 : 0;
        int last = (scroll_x + virtual_width + 15) / 16;
        if (last > script_map_width) last = script_map_width;
        for (int row = 0; row < script_map_height; row++) {
            int sy = row * 16 - profile_camera_y;
            if (sy <= -16) continue;
            if (sy >= virtual_height) break;
            for (int column = first; column < last; column++) {
                uint16_t tile = script_map_cells[row * script_map_width + column];
                if (!tile) continue;
                if (script_tileset_ready && script_tileset_columns > 0) {
                    int index = tile - 1;
                    int tile_column = index % script_tileset_columns;
                    int tile_row = index / script_tileset_columns;
                    Rectangle source = {(float)(tile_column * 16), (float)(tile_row * 16), 16, 16};
                    Rectangle dest = {(float)(column * 16 - scroll_x), (float)sy, 16, 16};
                    DrawTexturePro(script_tileset_tex, source, dest, (Vector2){0, 0}, 0.0f, WHITE);
                    continue;
                }
                DrawRectangle(column * 16 - scroll_x, sy, 16, 16, script_tile_color(tile));
                if (script_map_solid && script_map_solid[row * script_map_width + column])
                    DrawRectangle(column * 16 - scroll_x, sy, 16, 2, (Color){110, 220, 120, 255});
            }
        }
        draw_background_bands(scroll_x);
        return;
    }
    bool parallax = false;
    for (int layer = 0; layer < HAL_BACKGROUND_LAYERS; layer++) {
        uint16_t id = background_layer_ids[layer];
        if (id && id < HAL_MAX_TEXTURES && sprite_table[id].loaded &&
            sprite_table[id].height < 240) parallax = true;
    }
    /* A short strip implies the console-style blue sky behind the procedural
     * desktop level. Full-frame backgrounds keep their historical order. */
    if (parallax)
        DrawRectangle(0, 0, virtual_width, virtual_height, (Color){88, 176, 248, 255});
    /* Camera culling: only the 21 columns that intersect the viewport. */
    int first = scroll_x > 0 ? scroll_x / 16 : 0;
    int last = (scroll_x + virtual_width + 15) / 16;
    if (last > HAL_MAP_WIDTH / 16) last = HAL_MAP_WIDTH / 16;
    for (int column = first; column < last; column++) {
        int world_x = column * 16;
        for (int world_y = 0; world_y < HAL_MAP_HEIGHT && world_y - profile_camera_y < virtual_height; world_y += 16) {
            if (world_y - profile_camera_y <= -16) continue;
            if (hal_platform_solid(map_id, (int16_t)(world_x + 2), (int16_t)(world_y + 2)))
                draw_map_cell(world_x - scroll_x, world_y - profile_camera_y);
        }
    }
    draw_background_bands(scroll_x);
}

static int32_t wrap_coordinate(int32_t value, int32_t size) {
    if (size <= 0) return 0;
    value %= size;
    return value < 0 ? value + size : value;
}

void hal_scroll_start(uint8_t type, uint16_t id, int16_t speed_x, int16_t speed_y) {
    hal_scroll_stop();
    if (type == 1 && (id >= HAL_MAX_TEXTURES || !ensure_sprite_texture(&sprite_table[id]))) return;
    scroll_layer.active = true;
    scroll_layer.type = type;
    scroll_layer.id = id;
    scroll_layer.speed_x = speed_x;
    scroll_layer.speed_y = speed_y;
    scroll_layer.x = scroll_layer.y = 0;
    /* GPU sampler wrap: one quad covers the screen regardless of the offset. */
    if (type == 1 && ensure_sprite_texture(&sprite_table[id]))
        SetTextureWrap(sprite_table[id].tex, TEXTURE_WRAP_REPEAT);
}

void hal_scroll_stop(void) {
    if (scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id < HAL_MAX_TEXTURES &&
        sprite_table[scroll_layer.id].loaded) {
        SpriteSlot* slot = &sprite_table[scroll_layer.id];
        if (slot->tex.id) SetTextureWrap(slot->tex, TEXTURE_WRAP_CLAMP);
        if (render_mode != HAL_RENDER_IMMEDIATE) release_sprite_texture(slot);
    }
    scroll_layer.active = false;
}

void hal_scroll_draw(void) {
    if (!scroll_layer.active) return;
    flush_instances();
    if (scroll_layer.type == 1) {
        if (scroll_layer.id >= HAL_MAX_TEXTURES || !sprite_table[scroll_layer.id].loaded) return;
        Texture2D tex = sprite_table[scroll_layer.id].tex;
        scroll_layer.x = wrap_coordinate(scroll_layer.x + scroll_layer.speed_x, tex.width);
        scroll_layer.y = wrap_coordinate(scroll_layer.y + scroll_layer.speed_y, tex.height);
        DrawTexturePro(tex, (Rectangle){(float)scroll_layer.x, (float)scroll_layer.y,
                                        (float)virtual_width, (float)virtual_height},
                       (Rectangle){0, 0, (float)virtual_width, (float)virtual_height},
                       (Vector2){0, 0}, 0.0f, WHITE);
        return;
    }
    /* Tiled layer: draw the visible window only, indexing the map modulo its size. */
    scroll_layer.x = wrap_coordinate(scroll_layer.x + scroll_layer.speed_x, HAL_MAP_WIDTH);
    scroll_layer.y = wrap_coordinate(scroll_layer.y + scroll_layer.speed_y, HAL_MAP_HEIGHT);
    int first_column = scroll_layer.x / 16, first_row = scroll_layer.y / 16;
    int columns = virtual_width / 16 + 2, rows = virtual_height / 16 + 2;
    for (int row = 0; row < rows; row++) {
        int world_y = ((first_row + row) * 16) % HAL_MAP_HEIGHT;
        int sy = (first_row + row) * 16 - scroll_layer.y;
        for (int column = 0; column < columns; column++) {
            int world_x = ((first_column + column) * 16) % HAL_MAP_WIDTH;
            if (hal_platform_solid((uint8_t)scroll_layer.id, (int16_t)(world_x + 2), (int16_t)(world_y + 2)))
                draw_map_cell((first_column + column) * 16 - scroll_layer.x, sy);
        }
    }
}

static const char* json_skip_ws(const char* p) {
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n') p++;
    return p;
}

static const char* json_find_key(const char* json, const char* key) {
    char pattern[80];
    size_t key_len = strlen(key);
    if (!json || key_len + 3 >= sizeof(pattern)) return NULL;
    pattern[0] = '"';
    memcpy(pattern + 1, key, key_len);
    pattern[key_len + 1] = '"';
    pattern[key_len + 2] = '\0';
    const char* p = json;
    while ((p = strstr(p, pattern)) != NULL) {
        const char* q = json_skip_ws(p + key_len + 2);
        if (*q == ':') return q + 1;
        p += key_len + 2;
    }
    return NULL;
}

static bool json_read_int(const char* json, const char* key, int* out) {
    const char* p = json_find_key(json, key);
    if (!p) return false;
    p = json_skip_ws(p);
    char* end = NULL;
    long value = strtol(p, &end, 10);
    if (end == p) return false;
    *out = (int)value;
    return true;
}

static bool json_read_string(const char* json, const char* key, char* out, size_t capacity) {
    const char* p = json_find_key(json, key);
    if (!p || capacity == 0) return false;
    p = json_skip_ws(p);
    if (*p != '"') return false;
    p++;
    size_t n = 0;
    while (*p && *p != '"' && n + 1 < capacity) {
        if (*p == '\\' && p[1]) p++;
        out[n++] = *p++;
    }
    out[n] = '\0';
    return *p == '"';
}

static unsigned char* read_text_resource(const char* path, int* out_size) {
    if (out_size) *out_size = 0;
    if (!path || !*path) return NULL;
    PackedResource* entry = find_packed_resource(path);
    if (entry) {
        PackedResource* packed = acquire_packed_resource(path);
        if (!packed) return NULL;
        unsigned char* copy = (unsigned char*)malloc(packed->size + 1);
        if (copy) {
            memcpy(copy, packed->data, packed->size);
            copy[packed->size] = '\0';
            if (out_size) *out_size = (int)packed->size;
        }
        release_packed_resource(packed);
        return copy;
    }
    char resolved[HAL_RESOURCE_PATH];
    int length = 0;
    unsigned char* data = LoadFileData(loose_resource_path(path, resolved, sizeof(resolved)), &length);
    if (!data || length <= 0) {
        if (data) UnloadFileData(data);
        return NULL;
    }
    unsigned char* copy = (unsigned char*)malloc((size_t)length + 1);
    if (copy) {
        memcpy(copy, data, (size_t)length);
        copy[length] = '\0';
        if (out_size) *out_size = length;
    }
    UnloadFileData(data);
    return copy;
}

static void join_relative_path(char* out, size_t capacity, const char* base_file, const char* relative) {
    if (!relative || !*relative) {
        if (capacity) out[0] = '\0';
        return;
    }
    if (relative[0] == '/' || relative[0] == '\\' || (relative[0] && relative[1] == ':')) {
        snprintf(out, capacity, "%s", relative);
        return;
    }
    const char* slash = base_file ? strrchr(base_file, '/') : NULL;
    const char* back = base_file ? strrchr(base_file, '\\') : NULL;
    if (!slash || (back && back > slash)) slash = back;
    if (!slash) {
        snprintf(out, capacity, "%s", relative);
        return;
    }
    size_t length = (size_t)(slash - base_file + 1);
    if (length >= capacity) length = capacity - 1;
    memcpy(out, base_file, length);
    out[length] = '\0';
    if (length + strlen(relative) + 1 < capacity) strcat(out, relative);
}

/* Mark the "tiles" entries of an external tileset whose properties contain
   {"name": "solid", ..., "value": true}. Each array element is scanned as one
   brace-balanced object, so property objects never look like tiles. */
static void read_tileset_solid_ids(const char* tsj, uint8_t* solid_ids) {
    const char* p = json_find_key(tsj, "tiles");
    if (!p) return;
    while (*p && *p != '[') p++;
    if (*p != '[') return;
    p++;
    for (;;) {
        while (*p && *p != '{' && *p != ']') p++;
        if (*p != '{') return;
        const char* start = p;
        int depth = 0;
        bool in_string = false;
        for (; *p; p++) {
            if (in_string) {
                if (*p == '\\' && p[1]) p++;
                else if (*p == '"') in_string = false;
            } else if (*p == '"') in_string = true;
            else if (*p == '{') depth++;
            else if (*p == '}' && --depth == 0) { p++; break; }
        }
        size_t length = (size_t)(p - start);
        char* object = (char*)malloc(length + 1);
        if (!object) return;
        memcpy(object, start, length);
        object[length] = '\0';
        int id = -1;
        const char* solid = strstr(object, "\"solid\"");
        if (solid && json_read_int(object, "id", &id) && id >= 0 && id < HAL_TILED_MAX_SOLID_IDS) {
            const char* value = strstr(solid, "\"value\"");
            if (value) {
                value += 7;
                while (*value == ' ' || *value == ':' || *value == '\t' || *value == '\r' || *value == '\n') value++;
                if (!strncmp(value, "true", 4)) solid_ids[id >> 3] |= (uint8_t)(1u << (id & 7));
            }
        }
        free(object);
        if (!*p) return;
    }
}

static void load_tiled_map(int slot, const char* path) {
    if (slot < 0 || slot >= HAL_MAX_TILED_MAPS) return;
    DesktopTiledMap* map = &tiled_maps[slot];
    release_tiled_map(map);
    int map_size = 0;
    unsigned char* json = read_text_resource(path, &map_size);
    if (!json) return;
    int width = 0, height = 0;
    if (!json_read_int((const char*)json, "width", &width) ||
        !json_read_int((const char*)json, "height", &height) ||
        width < 1 || height < 1 || width * height > HAL_TILED_MAX_CELLS) {
        free(json);
        return;
    }
    const char* data_key = json_find_key((const char*)json, "data");
    if (!data_key) { free(json); return; }
    const char* p = data_key;
    while (*p && *p != '[') p++;
    if (*p != '[') { free(json); return; }
    p++;
    int count = 0;
    while (*p && *p != ']') {
        while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n' || *p == ',') p++;
        if (*p == ']') break;
        char* end = NULL;
        long value = strtol(p, &end, 10);
        if (end == p) break;
        if (count < HAL_TILED_MAX_CELLS) map->cells[count] = (uint16_t)(value & 0xFFFF);
        count++;
        p = end;
    }
    if (count != width * height) { free(json); return; }
    map->width = (uint16_t)width;
    map->height = (uint16_t)height;
    map->columns = 0;
    {
        int first_gid = 1;
        map->first_gid = (json_read_int((const char*)json, "firstgid", &first_gid) &&
                          first_gid > 0 && first_gid < 65536) ? (uint16_t)first_gid : 1u;
    }
    memset(map->solid_ids, 0, sizeof(map->solid_ids));
    char tsj_rel[HAL_RESOURCE_PATH];
    char tsj_path[HAL_RESOURCE_PATH];
    char image_rel[HAL_RESOURCE_PATH];
    char image_path[HAL_RESOURCE_PATH];
    bool have_tsj = false;
    if (json_read_string((const char*)json, "source", tsj_rel, sizeof(tsj_rel))) {
        join_relative_path(tsj_path, sizeof(tsj_path), path, tsj_rel);
        int tsj_size = 0;
        unsigned char* tsj = read_text_resource(tsj_path, &tsj_size);
        if (tsj) {
            int columns = 0;
            if (json_read_int((const char*)tsj, "columns", &columns) && columns > 0)
                map->columns = (uint16_t)columns;
            read_tileset_solid_ids((const char*)tsj, map->solid_ids);
            if (json_read_string((const char*)tsj, "image", image_rel, sizeof(image_rel))) {
                join_relative_path(image_path, sizeof(image_path), tsj_path, image_rel);
                Image img = load_sprite_image(image_path);
                if (img.data) {
                    map->texture = LoadTextureFromImage(img);
                    UnloadImage(img);
                    if (map->texture.id) {
                        SetTextureFilter(map->texture, TEXTURE_FILTER_POINT);
                        if (!map->columns) map->columns = (uint16_t)(map->texture.width / 16);
                        have_tsj = true;
                    }
                }
            }
            free(tsj);
        }
    } else {
        if (json_read_string((const char*)json, "image", image_rel, sizeof(image_rel))) {
            join_relative_path(image_path, sizeof(image_path), path, image_rel);
            Image img = load_sprite_image(image_path);
            if (img.data) {
                map->texture = LoadTextureFromImage(img);
                UnloadImage(img);
                if (map->texture.id) {
                    SetTextureFilter(map->texture, TEXTURE_FILTER_POINT);
                    if (!map->columns) map->columns = (uint16_t)(map->texture.width / 16);
                    have_tsj = true;
                }
            }
        }
    }
    free(json);
    if (!have_tsj) map->use_script_tileset = true;
    if (have_tsj && map->columns == 0) { release_tiled_map(map); return; }
    map->loaded = true;
}

/* Overlay patches drawn over the active Tiled level (-1 = not patched). */
#define HAL_OVERLAY_W HAL_TILED_MAX_COLUMNS
#define HAL_OVERLAY_H 15
static int16_t overlay_cells[HAL_OVERLAY_W * HAL_OVERLAY_H];
static bool overlay_any = false;

int16_t hal_raylib_tiled_width(uint8_t level) {
    if (level >= HAL_MAX_TILED_MAPS || level >= tiled_map_count || !tiled_maps[level].loaded) return 0;
    return (int16_t)(tiled_maps[level].width * 16);
}

int16_t hal_raylib_tiled_cell(uint8_t level, int16_t tx, int16_t ty) {
    const DesktopTiledMap* map;
    uint16_t gid;
    if (level >= HAL_MAX_TILED_MAPS || level >= tiled_map_count || !tiled_maps[level].loaded) return 0;
    map = &tiled_maps[level];
    if (tx < 0 || ty < 0 || tx >= map->width || ty >= map->height) return 0;
    gid = map->cells[ty * map->width + tx];
    return (int16_t)(gid < map->first_gid ? 0 : gid - map->first_gid + 1);
}

void hal_raylib_overlay_tile(int16_t tx, int16_t ty, int16_t tile) {
    if (tile < 0) {
        for (int i = 0; i < HAL_OVERLAY_W * HAL_OVERLAY_H; i++) overlay_cells[i] = -1;
        overlay_any = false;
        return;
    }
    if (tx < 0 || ty < 0 || tx >= HAL_OVERLAY_W || ty >= HAL_OVERLAY_H) return;
    if (!overlay_any) {
        for (int i = 0; i < HAL_OVERLAY_W * HAL_OVERLAY_H; i++) overlay_cells[i] = -1;
        overlay_any = true;
    }
    overlay_cells[ty * HAL_OVERLAY_W + tx] = tile;
}

static bool draw_loaded_tiled_map(int16_t scroll_x, uint8_t map_id) {
    if (map_id >= HAL_MAX_TILED_MAPS || map_id >= tiled_map_count) return false;
    DesktopTiledMap* map = &tiled_maps[map_id];
    if (!map->loaded) return false;
    Texture2D tex = map->use_script_tileset ? script_tileset_tex : map->texture;
    int cols = map->use_script_tileset ? script_tileset_columns : (int)map->columns;
    if (!tex.id || cols <= 0) return false;
    int first = scroll_x > 0 ? scroll_x / 16 : 0;
    int last = (scroll_x + virtual_width + 15) / 16;
    for (int row = 0; row < map->height; row++) {
        int sy = row * 16 - profile_camera_y;
        if (sy <= -16) continue;
        if (sy >= virtual_height) break;
        for (int col = first; col < last; col++) {
            if (col < 0 || col >= map->width) continue;
            uint16_t gid = map->cells[row * map->width + col];
            if (overlay_any && col < HAL_OVERLAY_W && row < HAL_OVERLAY_H &&
                overlay_cells[row * HAL_OVERLAY_W + col] >= 0) {
                int16_t tile = overlay_cells[row * HAL_OVERLAY_W + col];
                gid = tile ? (uint16_t)(tile + map->first_gid - 1) : 0;
            }
            if (!gid) continue;
            int index = (int)gid - 1;
            int tx = index % cols, ty = index / cols;
            if (tx * 16 + 16 > tex.width || ty * 16 + 16 > tex.height) continue;
            Rectangle source = {(float)(tx * 16), (float)(ty * 16), 16.0f, 16.0f};
            Rectangle dest = {(float)(col * 16 - scroll_x), (float)sy, 16.0f, 16.0f};
            DrawTexturePro(tex, source, dest, (Vector2){0, 0}, 0.0f, WHITE);
        }
    }
    return true;
}

static bool load_font_resource(uint16_t id, const char* path) {
    if (!id || id >= HAL_MAX_TEXTURES || !path) return false;
    if (font_table[id].loaded) return true;
    PackedResource* entry = find_packed_resource(path);
    PackedResource* packed = entry ? acquire_packed_resource(path) : NULL;
    if (entry && !packed) return false;
    char resolved[HAL_RESOURCE_PATH];
    Font font = packed ? LoadFontFromMemory(file_extension(path), packed->data,
                                             (int)packed->size, 32, NULL, 0)
                       : LoadFont(loose_resource_path(path, resolved, sizeof(resolved)));
    release_packed_resource(packed);
    if (!IsFontValid(font)) return false;
    font_table[id].font = font;
    font_table[id].loaded = true;
    return true;
}

void hal_set_font(uint16_t font_id) {
    active_font_id = font_id < HAL_MAX_TEXTURES && font_table[font_id].loaded ? font_id : 0;
}

bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    switch (type) {
        case 1: return id < HAL_MAX_TEXTURES && (sprite_table[id].loaded || hal_load_sprite(id, path));
        case 2: return id < MAX_SOUNDS && (sound_table[id].loaded || hal_load_sound(id, path));
        case 5: return load_font_resource(id, path);
        case 6: return id < MAX_MUSIC && (music_table[id].loaded || hal_load_music(id, path));
        case 9:
            if (id == 0 || id >= HAL_MAX_TEXTURES || !path) return false;
            return video_table[id].loaded || load_video_slot(id, path);
        case 3: {
            if (script_tileset_ready) return true;
            Image image = load_sprite_image(path);
            if (!image.data) return false;
            script_tileset_tex = LoadTextureFromImage(image);
            UnloadImage(image);
            if (!script_tileset_tex.id) return false;
            SetTextureFilter(script_tileset_tex, TEXTURE_FILTER_POINT);
            script_tileset_columns = script_tileset_tex.width / 16;
            if (script_tileset_columns < 1) {
                UnloadTexture(script_tileset_tex);
                script_tileset_tex = (Texture2D){0};
                return false;
            }
            script_tileset_ready = true;
            return true;
        }
        case 4: {
            int slot = tiled_map_count;
            if (slot >= HAL_MAX_TILED_MAPS) return false;
            load_tiled_map(slot, path);
            tiled_map_count++;
            return tiled_maps[slot].loaded;
        }
        default: return false;
    }
}
void hal_unload_resource(uint16_t id, uint8_t type) {
    if (type == 1 && id < HAL_MAX_TEXTURES && sprite_table[id].loaded) {
        release_sprite(id);
    } else if (type == 2 && id < MAX_SOUNDS && sound_table[id].loaded) {
        StopSound(sound_table[id].snd); UnloadSound(sound_table[id].snd); sound_table[id].loaded = false;
        sound_table[id].handle = 0;
    } else if (type == 6 && id < MAX_MUSIC && music_table[id].loaded) {
        release_music_slot(&music_table[id]);
    } else if (type == 9 && id < HAL_MAX_TEXTURES && video_table[id].loaded) {
        release_video_slot(id);
    } else if (type == 5 && id < HAL_MAX_TEXTURES && font_table[id].loaded) {
        UnloadFont(font_table[id].font); font_table[id].loaded = false;
        if (active_font_id == id) active_font_id = 0;
    } else if (type == 3 && script_tileset_ready) {
        UnloadTexture(script_tileset_tex);
        script_tileset_tex = (Texture2D){0};
        script_tileset_ready = false;
        script_tileset_columns = 0;
    }
}

uint16_t hal_benchmark_clock(void) { return (uint16_t)((uint64_t)(GetTime() * 1000.0) & 0xFFFFu); }
uint16_t hal_benchmark_clock_hz(void) { return 1000; }

void hal_set_text_color(uint8_t color_id) {
    hal_text_color = color_id;
}

/* Customizable desktop keyboard bindings (loaded from [controls] in maco.config).
   P1..P4 share stride HAL_KEY_PLAYER_STRIDE (12). Gamepads 0..3 map automatically. */
#define HAL_MAX_KEY_BINDINGS 4
static int button_keys[HAL_KEY_TOTAL][HAL_MAX_KEY_BINDINGS];
static int button_key_count[HAL_KEY_TOTAL];
static bool button_keys_initialized = false;

static void reset_default_controls(void) {
    memset(button_keys, 0, sizeof(button_keys));
    memset(button_key_count, 0, sizeof(button_key_count));
    button_keys[HAL_KEY_LEFT][0]   = KEY_LEFT;         button_keys[HAL_KEY_LEFT][1]   = KEY_A;        button_key_count[HAL_KEY_LEFT]   = 2;
    button_keys[HAL_KEY_RIGHT][0]  = KEY_RIGHT;        button_keys[HAL_KEY_RIGHT][1]  = KEY_D;        button_key_count[HAL_KEY_RIGHT]  = 2;
    button_keys[HAL_KEY_UP][0]     = KEY_UP;           button_keys[HAL_KEY_UP][1]     = KEY_W;        button_key_count[HAL_KEY_UP]     = 2;
    button_keys[HAL_KEY_DOWN][0]   = KEY_DOWN;         button_keys[HAL_KEY_DOWN][1]   = KEY_S;        button_key_count[HAL_KEY_DOWN]   = 2;
    button_keys[HAL_KEY_FIRE][0]   = KEY_SPACE;        button_keys[HAL_KEY_FIRE][1]   = KEY_Z;        button_key_count[HAL_KEY_FIRE]   = 2;
    button_keys[HAL_KEY_ESC][0]    = KEY_X;                                                           button_key_count[HAL_KEY_ESC]    = 1;
    button_keys[HAL_KEY_ENTER][0]  = KEY_ENTER;        button_keys[HAL_KEY_ENTER][1]  = KEY_KP_ENTER; button_key_count[HAL_KEY_ENTER]  = 2;
    button_keys[HAL_KEY_SELECT][0] = KEY_RIGHT_SHIFT;  button_keys[HAL_KEY_SELECT][1] = KEY_TAB;      button_key_count[HAL_KEY_SELECT] = 2;
    button_keys[HAL_KEY_X][0]      = KEY_C;                                                           button_key_count[HAL_KEY_X]      = 1;
    button_keys[HAL_KEY_Y][0]      = KEY_V;                                                           button_key_count[HAL_KEY_Y]      = 1;
    button_keys[HAL_KEY_L][0]      = KEY_Q;                                                           button_key_count[HAL_KEY_L]      = 1;
    button_keys[HAL_KEY_R][0]      = KEY_E;                                                           button_key_count[HAL_KEY_R]      = 1;
    button_keys_initialized = true;
}

static bool str_eq_ci(const char* a, const char* b) {
    while (*a && *b) {
        if (tolower((unsigned char)*a) != tolower((unsigned char)*b)) return false;
        a++; b++;
    }
    return *a == '\0' && *b == '\0';
}

static char* trim_ws(char* s) {
    while (*s && isspace((unsigned char)*s)) s++;
    size_t len = strlen(s);
    while (len > 0 && isspace((unsigned char)s[len - 1])) s[--len] = '\0';
    return s;
}

static int parse_raylib_key_name(const char* raw) {
    if (!raw || !*raw) return 0;
    if (raw[1] == '\0') {
        unsigned char c = (unsigned char)tolower((unsigned char)raw[0]);
        if (c >= 'a' && c <= 'z') return KEY_A + (int)(c - 'a');
        if (c >= '0' && c <= '9') return KEY_ZERO + (int)(c - '0');
    }
    if (str_eq_ci(raw, "left")) return KEY_LEFT;
    if (str_eq_ci(raw, "right")) return KEY_RIGHT;
    if (str_eq_ci(raw, "up")) return KEY_UP;
    if (str_eq_ci(raw, "down")) return KEY_DOWN;
    if (str_eq_ci(raw, "space")) return KEY_SPACE;
    if (str_eq_ci(raw, "enter") || str_eq_ci(raw, "return")) return KEY_ENTER;
    if (str_eq_ci(raw, "kp_enter") || str_eq_ci(raw, "numpad_enter")) return KEY_KP_ENTER;
    if (str_eq_ci(raw, "esc") || str_eq_ci(raw, "escape")) return KEY_ESCAPE;
    if (str_eq_ci(raw, "tab")) return KEY_TAB;
    if (str_eq_ci(raw, "backspace")) return KEY_BACKSPACE;
    if (str_eq_ci(raw, "shift") || str_eq_ci(raw, "lshift") || str_eq_ci(raw, "left_shift")) return KEY_LEFT_SHIFT;
    if (str_eq_ci(raw, "rshift") || str_eq_ci(raw, "right_shift")) return KEY_RIGHT_SHIFT;
    if (str_eq_ci(raw, "ctrl") || str_eq_ci(raw, "lctrl") || str_eq_ci(raw, "left_ctrl")) return KEY_LEFT_CONTROL;
    if (str_eq_ci(raw, "rctrl") || str_eq_ci(raw, "right_ctrl")) return KEY_RIGHT_CONTROL;
    if (str_eq_ci(raw, "alt") || str_eq_ci(raw, "lalt") || str_eq_ci(raw, "left_alt")) return KEY_LEFT_ALT;
    if (str_eq_ci(raw, "ralt") || str_eq_ci(raw, "right_alt")) return KEY_RIGHT_ALT;
    if ((raw[0] == 'f' || raw[0] == 'F') && isdigit((unsigned char)raw[1])) {
        int n = atoi(raw + 1);
        if (n >= 1 && n <= 12) return KEY_F1 + (n - 1);
    }
    char* end = NULL;
    long code = strtol(raw, &end, 10);
    if (end && end != raw && *end == '\0' && code > 0 && code < 400) return (int)code;
    return 0;
}

static int parse_control_button(const char* name) {
    char buf[48];
    size_t len = strlen(name);
    if (len >= sizeof(buf)) return -1;
    memcpy(buf, name, len + 1);
    int player = 0;
    if (len > 3 && buf[len - 3] == '_' && (buf[len - 2] == 'p' || buf[len - 2] == 'P') &&
        buf[len - 1] >= '2' && buf[len - 1] <= '4') {
        player = buf[len - 1] - '1';
        buf[len - 3] = '\0';
    }
    int base = -1;
    if (str_eq_ci(buf, "BUTTON_LEFT")   || str_eq_ci(buf, "LEFT"))   base = HAL_KEY_LEFT;
    else if (str_eq_ci(buf, "BUTTON_RIGHT")  || str_eq_ci(buf, "RIGHT"))  base = HAL_KEY_RIGHT;
    else if (str_eq_ci(buf, "BUTTON_UP")     || str_eq_ci(buf, "UP"))     base = HAL_KEY_UP;
    else if (str_eq_ci(buf, "BUTTON_DOWN")   || str_eq_ci(buf, "DOWN"))   base = HAL_KEY_DOWN;
    else if (str_eq_ci(buf, "BUTTON_A")      || str_eq_ci(buf, "BUTTON_FIRE")  || str_eq_ci(buf, "FIRE"))  base = HAL_KEY_FIRE;
    else if (str_eq_ci(buf, "BUTTON_B")      || str_eq_ci(buf, "BUTTON_ESC")   || str_eq_ci(buf, "ESC"))   base = HAL_KEY_ESC;
    else if (str_eq_ci(buf, "BUTTON_START")  || str_eq_ci(buf, "BUTTON_ENTER") || str_eq_ci(buf, "ENTER")) base = HAL_KEY_ENTER;
    else if (str_eq_ci(buf, "BUTTON_SELECT") || str_eq_ci(buf, "SELECT")) base = HAL_KEY_SELECT;
    else if (str_eq_ci(buf, "BUTTON_X")) base = HAL_KEY_X;
    else if (str_eq_ci(buf, "BUTTON_Y")) base = HAL_KEY_Y;
    else if (str_eq_ci(buf, "BUTTON_L")) base = HAL_KEY_L;
    else if (str_eq_ci(buf, "BUTTON_R")) base = HAL_KEY_R;
    if (base < 0) return -1;
    return base + player * HAL_KEY_PLAYER_STRIDE;
}

static FILE* open_controls_config(void) {
    FILE* f = fopen("maco.config", "rb");
    if (f) return f;
    char candidate[HAL_RESOURCE_PATH];
    if (resource_base[0]) {
        if (snprintf(candidate, sizeof(candidate), "%smaco.config", resource_base) < (int)sizeof(candidate)) {
            f = fopen(candidate, "rb");
            if (f) return f;
        }
    }
#ifdef _WIN32
    char exe[MAX_PATH];
    DWORD len = GetModuleFileNameA(NULL, exe, MAX_PATH);
    if (len > 0 && len < MAX_PATH) {
        char* slash = strrchr(exe, '\\');
        if (!slash) slash = strrchr(exe, '/');
        if (slash) {
            slash[1] = '\0';
            if (snprintf(candidate, sizeof(candidate), "%smaco.config", exe) < (int)sizeof(candidate)) {
                f = fopen(candidate, "rb");
                if (f) return f;
            }
        }
    }
#else
    char exe[HAL_RESOURCE_PATH];
    ssize_t len = readlink("/proc/self/exe", exe, sizeof(exe) - 1);
    if (len > 0) {
        exe[len] = '\0';
        char* slash = strrchr(exe, '/');
        if (slash) {
            slash[1] = '\0';
            if (snprintf(candidate, sizeof(candidate), "%smaco.config", exe) < (int)sizeof(candidate)) {
                f = fopen(candidate, "rb");
                if (f) return f;
            }
        }
    }
#endif
    return NULL;
}

static void load_controls_from_config(void) {
    reset_default_controls();
    FILE* f = open_controls_config();
    if (!f) return;
    char line[512];
    bool in_controls = false;
    while (fgets(line, sizeof(line), f)) {
        char* s = trim_ws(line);
        if (!*s || *s == '#' || *s == ';') continue;
        if (*s == '[') {
            char* end = strchr(s, ']');
            if (!end) continue;
            *end = '\0';
            in_controls = str_eq_ci(trim_ws(s + 1), "controls");
            continue;
        }
        if (!in_controls) continue;
        char* eq = strchr(s, '=');
        if (!eq) continue;
        *eq = '\0';
        int btn = parse_control_button(trim_ws(s));
        if (btn < 0 || btn >= HAL_KEY_TOTAL) continue;
        int parsed[HAL_MAX_KEY_BINDINGS];
        int count = 0;
        char* val = trim_ws(eq + 1);
        while (*val && count < HAL_MAX_KEY_BINDINGS) {
            char* comma = strchr(val, ',');
            if (comma) *comma = '\0';
            int code = parse_raylib_key_name(trim_ws(val));
            if (code > 0) parsed[count++] = code;
            if (!comma) break;
            val = comma + 1;
        }
        if (count > 0) {
            for (int i = 0; i < count; i++) button_keys[btn][i] = parsed[i];
            button_key_count[btn] = count;
        }
    }
    fclose(f);
}

/* Alt+Enter toggles fullscreen and must not reach the game as ENTER. */
static bool alt_held(void) { return IsKeyDown(KEY_LEFT_ALT) || IsKeyDown(KEY_RIGHT_ALT); }

static int raylib_gamepad_button(int btn) {
    switch (btn) {
        case HAL_KEY_LEFT:   return GAMEPAD_BUTTON_LEFT_FACE_LEFT;
        case HAL_KEY_RIGHT:  return GAMEPAD_BUTTON_LEFT_FACE_RIGHT;
        case HAL_KEY_UP:     return GAMEPAD_BUTTON_LEFT_FACE_UP;
        case HAL_KEY_DOWN:   return GAMEPAD_BUTTON_LEFT_FACE_DOWN;
        case HAL_KEY_FIRE:   return GAMEPAD_BUTTON_RIGHT_FACE_DOWN;
        case HAL_KEY_ESC:    return GAMEPAD_BUTTON_RIGHT_FACE_RIGHT;
        case HAL_KEY_ENTER:  return GAMEPAD_BUTTON_MIDDLE_RIGHT;
        case HAL_KEY_SELECT: return GAMEPAD_BUTTON_MIDDLE_LEFT;
        case HAL_KEY_X:      return GAMEPAD_BUTTON_RIGHT_FACE_UP;
        case HAL_KEY_Y:      return GAMEPAD_BUTTON_RIGHT_FACE_LEFT;
        case HAL_KEY_L:      return GAMEPAD_BUTTON_LEFT_TRIGGER_1;
        case HAL_KEY_R:      return GAMEPAD_BUTTON_RIGHT_TRIGGER_1;
        default:             return -1;
    }
}

bool hal_key_down(HalKey key) {
    if (key < 0 || key >= HAL_KEY_TOTAL) return false;
    if (!button_keys_initialized) load_controls_from_config();
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    int btn = (int)key % HAL_KEY_PLAYER_STRIDE;
    if (key == HAL_KEY_ENTER && alt_held()) return false;
    for (int i = 0; i < button_key_count[key]; i++) {
        if (IsKeyDown(button_keys[key][i])) return true;
    }
    if (IsGamepadAvailable(player)) {
        int gbtn = raylib_gamepad_button(btn);
        if (gbtn >= 0 && IsGamepadButtonDown(player, gbtn)) return true;
    }
    return false;
}

bool hal_key_pressed(HalKey key) {
    if (key < 0 || key >= HAL_KEY_TOTAL) return false;
    if (!button_keys_initialized) load_controls_from_config();
    int player = (int)key / HAL_KEY_PLAYER_STRIDE;
    int btn = (int)key % HAL_KEY_PLAYER_STRIDE;
    if (key == HAL_KEY_ENTER && alt_held()) return false;
    for (int i = 0; i < button_key_count[key]; i++) {
        if (IsKeyPressed(button_keys[key][i])) return true;
    }
    if (IsGamepadAvailable(player)) {
        int gbtn = raylib_gamepad_button(btn);
        if (gbtn >= 0 && IsGamepadButtonPressed(player, gbtn)) return true;
    }
    return false;
}
