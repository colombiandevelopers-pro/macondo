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
#include "hal_raylib_profile.h"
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
#include <sys/types.h>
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
#define HAL_MAX_INSTANCES 16384
#define HAL_DESKTOP_MAX_SPRITES 16384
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

static SpriteSlot sprite_table[MAX_TEXTURES];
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
static FontSlot font_table[MAX_TEXTURES];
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
    memset(rectangles, 0, sizeof(Rectangle) * MAX_TEXTURES);
    for (int i = 0; i < MAX_TEXTURES; i++) {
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
    Rectangle* rectangles = (Rectangle*)calloc(MAX_TEXTURES, sizeof(*rectangles));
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
    for (int i = 0; i < MAX_TEXTURES && can_update_in_place; i++) {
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
        for (int i = 0; i < MAX_TEXTURES; i++) {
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
        for (int i = 0; i < MAX_TEXTURES; i++) {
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
    for (int i = 0; i < MAX_TEXTURES; i++) {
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
    for (int i = 0; i < MAX_TEXTURES; i++) {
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
    for (int i = 0; i < MAX_TEXTURES; i++) {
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

    for (int i = 0; i < MAX_TEXTURES; i++) {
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
            for (int i = 0; i < MAX_TEXTURES; i++) sprite_table[i].atlas_member = false;
        }
    } else {
        for (int i = 0; i < MAX_TEXTURES; i++) {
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

static void release_sprite(int id) {
    SpriteSlot* slot = &sprite_table[id];
    bool was_present = slot->loaded || slot->atlas_member;
    release_sprite_texture(slot);
    if (slot->has_image) UnloadImage(slot->image);
    if (was_present) atlas_dirty = true;
    slot->image = (Image){0};
    slot->width = slot->height = 0;
    slot->path[0] = '\0';
    slot->loaded = false;
    slot->has_image = false;
    slot->atlas_member = false;
    if (scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id == id) scroll_layer.active = false;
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

void hal_shutdown(void) {
    hal_unload_all_sprites();
    hal_unload_all_sounds();
    hal_unload_all_music();
    for (int i = 0; i < MAX_TEXTURES; i++) {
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
    if (sprite_id == 0 || sprite_id >= MAX_TEXTURES || !filepath ||
        strlen(filepath) >= HAL_RESOURCE_PATH) return false;

    release_sprite(sprite_id);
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
    for (int i = 0; i < MAX_TEXTURES; i++) release_sprite(i);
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

void hal_draw_background_layer(uint16_t sprite_id, uint8_t layer) {
    if (layer >= HAL_BACKGROUND_LAYERS) return;
    if (sprite_id == 0 || sprite_id >= MAX_TEXTURES || !sprite_table[sprite_id].loaded) {
        background_layer_ids[layer] = 0;
        if (!layer) background_sprite_id = 0;
        return;
    }
    background_layer_ids[layer] = sprite_id;
    if (layer) return;  /* Extra layers are always parallax strips. */
    background_sprite_id = sprite_id;
    SpriteSlot* slot = &sprite_table[sprite_id];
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
    DrawTexturePro(slot->tex, (Rectangle){0, 0, (float)slot->tex.width, (float)slot->tex.height},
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
    if (atlas_dirty && render_mode != HAL_RENDER_IMMEDIATE) rebuild_atlas();
    instance_count = 0;
    if (screen_target_ready) BeginTextureMode(screen_target);
    else BeginDrawing();
    ClearBackground((Color){12, 14, 24, 255});
}

void hal_draw_sprite(uint16_t sprite_id, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_id == 0 || sprite_id >= MAX_TEXTURES) return;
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
    if (active_font_id < MAX_TEXTURES && font_table[active_font_id].loaded) {
        DrawTextEx(font_table[active_font_id].font, text, (Vector2){(float)x, (float)y}, 10.0f, 1.0f, color);
    } else {
        DrawText(text, x, y, 10, color);
    }
}

void hal_end_frame(void) {
    flush_instances();
    if (fade_alpha > 0.0f) {
        Color overlay = fade_color;
        overlay.a = (unsigned char)(fade_alpha < 255.0f ? fade_alpha : 255.0f);
        DrawRectangle(0, 0, virtual_width, virtual_height, overlay);
    }
    if (!screen_target_ready) { EndDrawing(); return; }
    EndTextureMode();

    BeginDrawing();
    ClearBackground(BLACK);
    float sw = (float)GetScreenWidth(), sh = (float)GetScreenHeight();
    float scale = sw / virtual_width < sh / virtual_height ? sw / virtual_width : sh / virtual_height;
    /* Prefer integer scaling for crisp pixels when the window is big enough. */
    if (scale >= 1.0f) scale = (float)(int)scale;
    float dw = virtual_width * scale, dh = virtual_height * scale;
    DrawTexturePro(screen_target.texture,
                   (Rectangle){0, 0, (float)virtual_width, -(float)virtual_height},
                   (Rectangle){(sw - dw) * 0.5f, (sh - dh) * 0.5f, dw, dh},
                   (Vector2){0, 0}, 0.0f, WHITE);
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
        if (!id || id >= MAX_TEXTURES || !sprite_table[id].loaded ||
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
    if (!script_map_cells && draw_loaded_tiled_map(scroll_x, map_id)) return;
    if (script_map_cells) {
        bool has_full_background = false;
        bool has_bands = false;
        for (int layer = 0; layer < HAL_BACKGROUND_LAYERS; layer++) {
            uint16_t id = background_layer_ids[layer];
            if (!id || id >= MAX_TEXTURES || !sprite_table[id].loaded) continue;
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
        if (id && id < MAX_TEXTURES && sprite_table[id].loaded &&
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
    if (type == 1 && (id >= MAX_TEXTURES || !ensure_sprite_texture(&sprite_table[id]))) return;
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
    if (scroll_layer.active && scroll_layer.type == 1 && scroll_layer.id < MAX_TEXTURES &&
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
        if (scroll_layer.id >= MAX_TEXTURES || !sprite_table[scroll_layer.id].loaded) return;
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
    if (!id || id >= MAX_TEXTURES || !path) return false;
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
    active_font_id = font_id < MAX_TEXTURES && font_table[font_id].loaded ? font_id : 0;
}

bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    switch (type) {
        case 1: return id < MAX_TEXTURES && (sprite_table[id].loaded || hal_load_sprite(id, path));
        case 2: return id < MAX_SOUNDS && (sound_table[id].loaded || hal_load_sound(id, path));
        case 5: return load_font_resource(id, path);
        case 6: return id < MAX_MUSIC && (music_table[id].loaded || hal_load_music(id, path));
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
    if (type == 1 && id < MAX_TEXTURES && sprite_table[id].loaded) {
        release_sprite(id);
    } else if (type == 2 && id < MAX_SOUNDS && sound_table[id].loaded) {
        StopSound(sound_table[id].snd); UnloadSound(sound_table[id].snd); sound_table[id].loaded = false;
        sound_table[id].handle = 0;
    } else if (type == 6 && id < MAX_MUSIC && music_table[id].loaded) {
        release_music_slot(&music_table[id]);
    } else if (type == 5 && id < MAX_TEXTURES && font_table[id].loaded) {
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

/* Customizable desktop keyboard bindings (loaded from [controls] in maco.config). */
#define HAL_MAX_KEY_BINDINGS 4
static int button_keys[HAL_KEY_COUNT][HAL_MAX_KEY_BINDINGS];
static int button_key_count[HAL_KEY_COUNT];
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
    if (str_eq_ci(name, "BUTTON_LEFT")   || str_eq_ci(name, "LEFT"))   return HAL_KEY_LEFT;
    if (str_eq_ci(name, "BUTTON_RIGHT")  || str_eq_ci(name, "RIGHT"))  return HAL_KEY_RIGHT;
    if (str_eq_ci(name, "BUTTON_UP")     || str_eq_ci(name, "UP"))     return HAL_KEY_UP;
    if (str_eq_ci(name, "BUTTON_DOWN")   || str_eq_ci(name, "DOWN"))   return HAL_KEY_DOWN;
    if (str_eq_ci(name, "BUTTON_A")      || str_eq_ci(name, "BUTTON_FIRE")  || str_eq_ci(name, "FIRE"))  return HAL_KEY_FIRE;
    if (str_eq_ci(name, "BUTTON_B")      || str_eq_ci(name, "BUTTON_ESC")   || str_eq_ci(name, "ESC"))   return HAL_KEY_ESC;
    if (str_eq_ci(name, "BUTTON_START")  || str_eq_ci(name, "BUTTON_ENTER") || str_eq_ci(name, "ENTER")) return HAL_KEY_ENTER;
    if (str_eq_ci(name, "BUTTON_SELECT") || str_eq_ci(name, "SELECT")) return HAL_KEY_SELECT;
    if (str_eq_ci(name, "BUTTON_X")) return HAL_KEY_X;
    if (str_eq_ci(name, "BUTTON_Y")) return HAL_KEY_Y;
    if (str_eq_ci(name, "BUTTON_L")) return HAL_KEY_L;
    if (str_eq_ci(name, "BUTTON_R")) return HAL_KEY_R;
    return -1;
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
        if (btn < 0 || btn >= HAL_KEY_COUNT) continue;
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

bool hal_key_down(HalKey key) {
    if (key < 0 || key >= HAL_KEY_COUNT) return false;
    if (!button_keys_initialized) load_controls_from_config();
    if (key == HAL_KEY_ENTER && alt_held()) return false;
    for (int i = 0; i < button_key_count[key]; i++) {
        if (IsKeyDown(button_keys[key][i])) return true;
    }
    return false;
}

bool hal_key_pressed(HalKey key) {
    if (key < 0 || key >= HAL_KEY_COUNT) return false;
    if (!button_keys_initialized) load_controls_from_config();
    if (key == HAL_KEY_ENTER && alt_held()) return false;
    for (int i = 0; i < button_key_count[key]; i++) {
        if (IsKeyPressed(button_keys[key][i])) return true;
    }
    return false;
}
