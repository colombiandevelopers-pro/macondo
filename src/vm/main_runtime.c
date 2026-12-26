/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * Copyright 2021 (c) Colombian Developers
 * Licensed under the GNU General Public License v2 (GPL-2.0)
 */

#include "vm.h"
#include "../hal/hal_gfx.h"
#include "../hal/hal_raylib_profile.h"
#include "raylib.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOGDI
#define NOUSER
#include <windows.h>
#endif

static long resources_offset = -1;
static long resources_size = 0;

static uint16_t read_u16_le(const unsigned char* bytes) {
    return (uint16_t)(bytes[0] | ((uint16_t)bytes[1] << 8));
}

static uint32_t read_u32_le(const unsigned char* bytes) {
    return (uint32_t)bytes[0] | ((uint32_t)bytes[1] << 8) |
           ((uint32_t)bytes[2] << 16) | ((uint32_t)bytes[3] << 24);
}

static uint64_t read_u64_le(const unsigned char* bytes) {
    uint64_t value = 0;
    for (int i = 7; i >= 0; i--) value = (value << 8) | bytes[i];
    return value;
}

#ifdef _WIN32
static void set_working_directory_to_executable(void) {
    char executable[MAX_PATH];
    DWORD length = GetModuleFileNameA(NULL, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) return;
    char* slash = strrchr(executable, '\\');
    if (slash) {
        *slash = '\0';
        SetCurrentDirectoryA(executable);
    }
}
#endif

static bool seek_to_embedded_resources(FILE* file, long file_size,
                                       long* archive_start, long* archive_size) {
    const unsigned char footer_magic[] = {'M','C','R','E','N','D','0','1'};
    const unsigned char archive_magic_v2[] = {'M','C','R','E','S','0','0','2'};
    const unsigned char archive_magic_v3[] = {'M','C','R','E','S','0','0','3'};
    unsigned char footer[16];
    if (file_size < (long)sizeof(footer) ||
        fseek(file, file_size - (long)sizeof(footer), SEEK_SET) != 0 ||
        fread(footer, 1, sizeof(footer), file) != sizeof(footer) ||
        memcmp(footer + 8, footer_magic, sizeof(footer_magic)) != 0)
        return false;

    uint64_t size = read_u64_le(footer);
    long footer_start = file_size - (long)sizeof(footer);
    if (size > (uint64_t)footer_start || size > 0x7FFFFFFFu) return false;
    *archive_size = (long)size;
    *archive_start = footer_start - *archive_size;
    if (fseek(file, *archive_start, SEEK_SET) != 0) return false;
    unsigned char magic[sizeof(archive_magic_v2)];
    if (fread(magic, 1, sizeof(magic), file) != sizeof(magic)) return false;
    return memcmp(magic, archive_magic_v2, sizeof(archive_magic_v2)) == 0 ||
           memcmp(magic, archive_magic_v3, sizeof(archive_magic_v3)) == 0;
}

#if 0 /* Legacy extraction implementation; current desktop resources stay in memory. */
#ifdef _WIN32
static void set_working_directory_to_executable(void) {
    char executable[MAX_PATH];
    DWORD length = GetModuleFileNameA(NULL, executable, MAX_PATH);
    if (length == 0 || length >= MAX_PATH) return;

    char* separator = strrchr(executable, '\\');
    if (!separator) separator = strrchr(executable, '/');
    if (!separator) return;

    *separator = '\0';
    SetCurrentDirectoryA(executable);
}
#endif

static bool make_runtime_directory(void) {
    char base[RUNTIME_PATH_MAX];
#ifdef _WIN32
    DWORD length = GetTempPathA((DWORD)sizeof(base), base);
    if (length == 0 || length >= sizeof(base) || length + 48 >= sizeof(resources_directory)) return false;
    memcpy(resources_directory, base, length);
    int suffix = snprintf(resources_directory + length, sizeof(resources_directory) - length,
                          "Macondo-%lu-%lu", (unsigned long)GetCurrentProcessId(),
                          (unsigned long)GetTickCount());
    if (suffix < 0 || (size_t)suffix >= sizeof(resources_directory) - length) return false;
    if (!CreateDirectoryA(resources_directory, NULL)) return false;
    return GetCurrentDirectoryA((DWORD)sizeof(previous_directory), previous_directory) != 0;
#else
    const char* temp = getenv("TMPDIR");
    if (!temp || !*temp) temp = "/tmp";
    if (snprintf(resources_directory, sizeof(resources_directory),
                 "%s/macondo-resources-XXXXXX", temp) >= (int)sizeof(resources_directory))
        return false;
    if (!mkdtemp(resources_directory)) return false;
    return getcwd(previous_directory, sizeof(previous_directory)) != NULL;
#endif
}

static bool create_parent_directories(const char* path) {
    char parent[RUNTIME_PATH_MAX];
    size_t length = strlen(path);
    if (length >= sizeof(parent)) return false;
    memcpy(parent, path, length + 1);
    for (size_t i = 0; i < length; i++) {
        if (parent[i] != '/' && parent[i] != '\\') continue;
        if (i == 0 || (i == 2 && parent[1] == ':')) continue;
        char saved = parent[i];
        parent[i] = '\0';
#ifdef _WIN32
        if (!CreateDirectoryA(parent, NULL) && GetLastError() != ERROR_ALREADY_EXISTS) {
#else
        if (mkdir(parent, 0700) != 0 && errno != EEXIST) {
#endif
            parent[i] = saved;
            return false;
        }
        parent[i] = saved;
    }
    return true;
}

static bool safe_bundle_path(char* path) {
    if (!path || !*path || path[0] == '/' || path[0] == '\\' || strchr(path, ':'))
        return false;
    for (char* p = path; *p; p++) if (*p == '\\') *p = '/';
    const char* part = path;
    while (*part) {
        const char* end = strchr(part, '/');
        size_t length = end ? (size_t)(end - part) : strlen(part);
        if (length == 2 && part[0] == '.' && part[1] == '.') return false;
        if (length == 0 || (length == 1 && part[0] == '.')) return false;
        if (!end) break;
        part = end + 1;
    }
    return true;
}

static bool extract_embedded_resources(MacondoVM* vm, const char* executable) {
    if (resources_offset < 0 || resources_size <= 12 || !make_runtime_directory())
        return false;
    FILE* file = fopen(executable, "rb");
    if (!file) return false;
    bool ok = false;
    if (fseek(file, resources_offset, SEEK_SET) != 0) goto cleanup;
    unsigned char header[12];
    if (fread(header, 1, sizeof(header), file) != sizeof(header) ||
        memcmp(header, "MCRES001", 8) != 0)
        goto cleanup;
    uint32_t count = (uint32_t)header[8] | ((uint32_t)header[9] << 8) |
                     ((uint32_t)header[10] << 16) | ((uint32_t)header[11] << 24);
    if (count > 4096) goto cleanup;

    for (uint32_t entry = 0; entry < count; entry++) {
        unsigned char record[12];
        if (fread(record, 1, sizeof(record), file) != sizeof(record)) goto cleanup;
        uint16_t source_length = read_u16_le(record);
        uint16_t path_length = read_u16_le(record + 2);
        uint64_t data_length = read_u64_le(record + 4);
        if (path_length == 0 || data_length > (uint64_t)resources_size ||
            source_length > 32768 || path_length > 32768) goto cleanup;

        char* source = (char*)malloc((size_t)source_length + 1);
        char* relative = (char*)malloc((size_t)path_length + 1);
        if (!source || !relative) { free(source); free(relative); goto cleanup; }
        if (fread(source, 1, source_length, file) != source_length ||
            fread(relative, 1, path_length, file) != path_length) {
            free(source); free(relative); goto cleanup;
        }
        source[source_length] = '\0';
        relative[path_length] = '\0';
        if (!safe_bundle_path(relative)) { free(source); free(relative); goto cleanup; }

        char output_path[RUNTIME_PATH_MAX];
        if (snprintf(output_path, sizeof(output_path), "%s/%s", resources_directory,
                     relative) >= (int)sizeof(output_path) ||
            !create_parent_directories(output_path)) {
            free(source); free(relative); goto cleanup;
        }
        for (char* p = output_path; *p; p++) if (*p == '/') *p = '\\';
        FILE* output = fopen(output_path, "wb");
        if (!output) { free(source); free(relative); goto cleanup; }
        unsigned char buffer[8192];
        uint64_t remaining = data_length;
        while (remaining) {
            size_t chunk = remaining > sizeof(buffer) ? sizeof(buffer) : (size_t)remaining;
            if (fread(buffer, 1, chunk, file) != chunk ||
                fwrite(buffer, 1, chunk, output) != chunk) {
                fclose(output); free(source); free(relative); goto cleanup;
            }
            remaining -= chunk;
        }
        if (fclose(output) != 0) { free(source); free(relative); goto cleanup; }

        if (source_length) {
            for (uint16_t i = 0; i < vm->header.asset_count; i++) {
                AssetEntry* asset = &vm->header.assets[i];
                if (strcmp(asset->path, source) == 0) {
                    if (path_length >= sizeof(asset->path)) {
                        free(source); free(relative); goto cleanup;
                    }
                    memcpy(asset->path, relative, path_length + 1);
                }
            }
        }
        free(source);
        free(relative);
    }

#ifdef _WIN32
    if (!SetCurrentDirectoryA(resources_directory)) goto cleanup;
#else
    if (chdir(resources_directory) != 0) goto cleanup;
#endif
    ok = true;

cleanup:
    fclose(file);
    return ok;
}

static void remove_runtime_directory(const char* directory) {
#ifdef _WIN32
    char pattern[RUNTIME_PATH_MAX];
    WIN32_FIND_DATAA item;
    snprintf(pattern, sizeof(pattern), "%s\\*", directory);
    HANDLE search = FindFirstFileA(pattern, &item);
    if (search != INVALID_HANDLE_VALUE) {
        do {
            if (strcmp(item.cFileName, ".") == 0 || strcmp(item.cFileName, "..") == 0) continue;
            char child[RUNTIME_PATH_MAX];
            if (snprintf(child, sizeof(child), "%s\\%s", directory, item.cFileName) >=
                (int)sizeof(child)) continue;
            if (item.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)
                remove_runtime_directory(child);
            else
                DeleteFileA(child);
        } while (FindNextFileA(search, &item));
        FindClose(search);
    }
    RemoveDirectoryA(directory);
#else
    DIR* dir = opendir(directory);
    if (dir) {
        struct dirent* item;
        while ((item = readdir(dir)) != NULL) {
            if (strcmp(item->d_name, ".") == 0 || strcmp(item->d_name, "..") == 0) continue;
            char child[RUNTIME_PATH_MAX];
            if (snprintf(child, sizeof(child), "%s/%s", directory, item->d_name) >= (int)sizeof(child)) continue;
            struct stat st;
            if (lstat(child, &st) == 0 && S_ISDIR(st.st_mode)) remove_runtime_directory(child);
            else unlink(child);
        }
        closedir(dir);
    }
    rmdir(directory);
#endif
}

static void cleanup_embedded_resources(void) {
    if (!resources_directory[0]) return;
#ifdef _WIN32
    if (previous_directory[0]) SetCurrentDirectoryA(previous_directory);
#else
    if (previous_directory[0]) chdir(previous_directory);
#endif
    remove_runtime_directory(resources_directory);
    resources_directory[0] = '\0';
}
#endif

static bool load_embedded_resources(MacondoVM* vm, const char* executable) {
    if (resources_offset < 0 || resources_size < 12) return false;
    FILE* file = fopen(executable, "rb");
    if (!file) return false;
    bool ok = false;
    if (fseek(file, resources_offset, SEEK_SET) != 0) goto cleanup;

    unsigned char header[12];
    if (fread(header, 1, sizeof(header), file) != sizeof(header)) goto cleanup;
    bool version3 = memcmp(header, "MCRES003", 8) == 0;
    if (!version3 && memcmp(header, "MCRES002", 8) != 0) goto cleanup;
    uint32_t count = read_u32_le(header + 8);
    if (count > 4096) goto cleanup;

    for (uint32_t i = 0; i < count; i++) {
        uint16_t source_length, path_length;
        uint64_t stored_size, original_size;
        uint64_t payload_offset = 0;
        bool compressed = true, reference = false;
        if (version3) {
            unsigned char record[32];
            if (fread(record, 1, sizeof(record), file) != sizeof(record)) goto cleanup;
            source_length = read_u16_le(record);
            path_length = read_u16_le(record + 2);
            uint32_t flags = read_u32_le(record + 4);
            payload_offset = read_u64_le(record + 8);
            stored_size = read_u64_le(record + 16);
            original_size = read_u64_le(record + 24);
            if (flags & ~3u) goto cleanup;
            compressed = (flags & 1u) != 0;
            reference = (flags & 2u) != 0;
        } else {
            unsigned char record[20];
            if (fread(record, 1, sizeof(record), file) != sizeof(record)) goto cleanup;
            source_length = read_u16_le(record);
            path_length = read_u16_le(record + 2);
            stored_size = read_u64_le(record + 4);
            original_size = read_u64_le(record + 12);
        }
        if (path_length == 0 || stored_size == 0 ||
            stored_size > (uint64_t)resources_size ||
            original_size == 0 || original_size > 128u * 1024u * 1024u ||
            stored_size > 0x7FFFFFFFu || source_length > 32768 || path_length > 32768 ||
            (!compressed && stored_size != original_size))
            goto cleanup;

        char* source = (char*)malloc((size_t)source_length + 1);
        char* bundle_path = (char*)malloc((size_t)path_length + 1);
        if (!source || !bundle_path) {
            free(source); free(bundle_path); goto cleanup;
        }
        if (fread(source, 1, source_length, file) != source_length ||
            fread(bundle_path, 1, path_length, file) != path_length) {
            free(source); free(bundle_path); goto cleanup;
        }
        source[source_length] = '\0';
        bundle_path[path_length] = '\0';
        long data_offset;
        if (version3) {
            long cursor = ftell(file);
            if (cursor < resources_offset) {
                free(source); free(bundle_path); goto cleanup;
            }
            uint64_t cursor_relative = (uint64_t)(cursor - resources_offset);
            if (cursor_relative > (uint64_t)resources_size ||
                payload_offset > (uint64_t)resources_size ||
                stored_size > (uint64_t)resources_size - payload_offset ||
                (reference ? payload_offset >= cursor_relative : payload_offset != cursor_relative)) {
                free(source); free(bundle_path); goto cleanup;
            }
            data_offset = resources_offset + (long)payload_offset;
        } else {
            data_offset = ftell(file);
            if (data_offset < resources_offset ||
                data_offset - resources_offset > resources_size ||
                stored_size > (uint64_t)(resources_size - (data_offset - resources_offset))) {
                free(source); free(bundle_path); goto cleanup;
            }
        }
        const char* key = source_length ? source : bundle_path;
        if (!hal_register_resource_archive(key, executable, data_offset,
                                           (size_t)stored_size, (size_t)original_size, compressed)) {
            free(source); free(bundle_path); goto cleanup;
        }
        if (version3) {
            if (!reference && fseek(file, data_offset + (long)stored_size, SEEK_SET) != 0) {
                free(source); free(bundle_path); goto cleanup;
            }
        } else if (fseek(file, (long)stored_size, SEEK_CUR) != 0) {
            free(source); free(bundle_path); goto cleanup;
        }
        free(source);
        free(bundle_path);
    }

    for (uint16_t i = 0; i < vm->header.asset_count; i++) {
        AssetEntry* asset = &vm->header.assets[i];
        if (asset->type != ASSET_NATIVE_LIBRARY && asset->type != ASSET_NATIVE_SYMBOL)
            hal_register_asset(asset->id, asset->type, asset->path);
    }
    ok = true;

cleanup:
    fclose(file);
    return ok;
}

static void configure_save_path(const char* game_path, bool embedded_game) {
    char path[512];
#ifdef _WIN32
    DWORD exe_length = 0;
    if (embedded_game) exe_length = GetModuleFileNameA(NULL, path, (DWORD)sizeof(path));
    if (embedded_game && (exe_length == 0 || exe_length >= sizeof(path))) return;
    if (!embedded_game) snprintf(path, sizeof(path), "%s", game_path ? game_path : "game");
#else
    snprintf(path, sizeof(path), "%s", game_path ? game_path : "game");
#endif
    char* slash1 = strrchr(path, '/');
    char* slash2 = strrchr(path, '\\');
    char* slash = slash1;
    if (slash2 && (!slash || slash2 > slash)) slash = slash2;
    char* dot = strrchr(path, '.');
    if (dot && (!slash || dot > slash)) *dot = '\0';
    size_t length = strlen(path);
    if (length + 5 >= sizeof(path)) return;
    memcpy(path + length, ".sav", 5);
    vm_set_save_path(path);
}

#if defined(_WIN32)
#define MACONDO_EXTERNAL_MAC_NAME "windows.mac"
#elif defined(__APPLE__)
#define MACONDO_EXTERNAL_MAC_NAME "macos.mac"
#else
#define MACONDO_EXTERNAL_MAC_NAME "linux.mac"
#endif

#define MACONDO_SIDE_PATH_MAX 512
#ifdef __GNUC__
__attribute__((used))
#endif
const char macondo_external_mac_marker[] = "MACONDO_EXTERNAL_MAC";
static char active_resource_file[MACONDO_SIDE_PATH_MAX];

static bool build_sidecar_mac_path(const char* executable, char out[MACONDO_SIDE_PATH_MAX]) {
    char base[MACONDO_SIDE_PATH_MAX];
    base[0] = '\0';
#ifdef _WIN32
    DWORD len = GetModuleFileNameA(NULL, base, (DWORD)sizeof(base));
    if (len == 0 || len >= sizeof(base))
#endif
    snprintf(base, sizeof(base), "%s", executable ? executable : "");
    char* s1 = strrchr(base, '/');
    char* s2 = strrchr(base, '\\');
    char* slash = s1;
    if (s2 && (!slash || s2 > slash)) slash = s2;
    if (slash) slash[1] = '\0';
    else base[0] = '\0';
    return snprintf(out, MACONDO_SIDE_PATH_MAX, "%s%s", base, MACONDO_EXTERNAL_MAC_NAME) < MACONDO_SIDE_PATH_MAX;
}

static FILE* open_embedded_pcode(const char* executable) {
    (void)macondo_external_mac_marker;
    FILE* f = fopen(executable, "rb");
    if (!f) return NULL;

    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    const unsigned char marker[] = {'M','C','M','2','E','M','B','E','D'};

    if (size < (long)(sizeof(PCodeHeader) + sizeof(marker))) {
        fclose(f); return NULL;
    }

    long marker_offset = size - (long)sizeof(marker);
    long archive_offset = 0, archive_size = 0;
    if (seek_to_embedded_resources(f, size, &archive_offset, &archive_size)) {
        if (archive_offset < (long)sizeof(marker)) { fclose(f); return NULL; }
        resources_offset = archive_offset;
        resources_size = archive_size;
        marker_offset = archive_offset - (long)sizeof(marker);
    }

    fseek(f, marker_offset, SEEK_SET);
    unsigned char tail[sizeof(marker)];
    if (fread(tail, 1, sizeof(tail), f) != sizeof(tail) ||
        memcmp(tail, marker, sizeof(marker)) != 0) {
        fclose(f); return NULL;
    }

    long scan = marker_offset;
    while (scan > 0) {
        scan--;
        fseek(f, scan, SEEK_SET);
        PCodeHeader candidate;
        if (fread(&candidate, sizeof(candidate), 1, f) == 1 &&
            candidate.magic == PCODE_MAGIC &&
            candidate.code_len <= MAX_CODE_SIZE) {
            long pcode_end = scan + (long)sizeof(PCodeHeader) +
                             (long)candidate.code_len * (long)sizeof(uint32_t);
            if (pcode_end == marker_offset) {
                fseek(f, scan, SEEK_SET);
                return f;
            }
        }
    }

    fclose(f);
    return NULL;
}

static void print_runtime_usage(const char* program) {
    printf("Usage: %s [--profile-spec SPEC] [--profile-scale N] [--frames N] [game.pcode]\n"
           "  --profile-spec  simulate a native export, e.g. \"name=gb;entities=8;arrays=64;"
           "view=160x144;cam_y=96;hz=60;spl=10;sprites=40;features=text,tilemap\"\n"
           "                  (python tools/target_profiles.py --spec gb prints the spec of a port)\n"
           "  --profile-scale integer window zoom of the simulated screen (default 3)\n"
           "  --frames        quit after N frames (automated runs)\n", program);
}

int main(int argc, char** argv) {
    const char* pcode_file = NULL;
    const char* profile_spec = NULL;
    int profile_scale = 3;
    long frame_limit = 0;
    static MacondoVM vm; /* ~MBs on desktop: keep it off the stack */
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--profile-spec") && i + 1 < argc) profile_spec = argv[++i];
        else if (!strcmp(argv[i], "--profile-scale") && i + 1 < argc) profile_scale = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--frames") && i + 1 < argc) frame_limit = atol(argv[++i]);
        else if (!strcmp(argv[i], "--help") || !strcmp(argv[i], "-h")) { print_runtime_usage(argv[0]); return 0; }
        else if (argv[i][0] == '-' && argv[i][1] == '-') {
            fprintf(stderr, "[Runtime] Unknown option: %s\n", argv[i]);
            print_runtime_usage(argv[0]);
            return 2;
        } else if (!pcode_file) pcode_file = argv[i];
    }
    if (profile_scale < 1) profile_scale = 1;
    if (profile_scale > 6) profile_scale = 6;
    vm_init(&vm);
    if (profile_spec && !vm_profile_configure(&vm, profile_spec)) {
        fprintf(stderr, "[Runtime] Invalid --profile-spec: %s\n", profile_spec);
        return 2;
    }
    /* Map edits on a Tiled level without map_create() (8-bit overlay ports). */
    vm.hooks.base_tile = hal_raylib_tiled_cell;
    vm.hooks.overlay_tile = hal_raylib_overlay_tile;
    vm.hooks.map_width_px = hal_raylib_tiled_width;

    bool loaded = false;
    bool embedded_game = false;
    if (pcode_file) {
        loaded = vm_load_pcode(&vm, pcode_file);
    } else {
        char sidecar[MACONDO_SIDE_PATH_MAX];
        FILE* embedded = open_embedded_pcode(argv[0]);
        const char* source_archive = argv[0];
        if (!embedded && build_sidecar_mac_path(argv[0], sidecar)) {
            resources_offset = -1;
            resources_size = 0;
            embedded = open_embedded_pcode(sidecar);
            if (embedded) source_archive = sidecar;
        }
        if (embedded) {
            if (fread(&vm.header, sizeof(PCodeHeader), 1, embedded) == 1 &&
                vm.header.magic == PCODE_MAGIC &&
                vm.header.code_len <= MAX_CODE_SIZE &&
                fread(vm.code, sizeof(uint32_t), vm.header.code_len, embedded) == vm.header.code_len) {
                loaded = true;
                embedded_game = true;
                snprintf(active_resource_file, sizeof(active_resource_file), "%s", source_archive);
            }
            fclose(embedded);
        }
    }

    if (!loaded) {
        loaded = vm_load_pcode(&vm, "game.pcode");
        if (loaded) pcode_file = "game.pcode";
    }
    if (!loaded) return 1;

#ifdef MACONDO_NATIVE_PLUGINS
    if (!vm_load_native_libraries(&vm, embedded_game ? (active_resource_file[0] ? active_resource_file : argv[0]) : pcode_file)) return 1;
#else
    for (uint16_t i = 0; i < vm.header.asset_count && i < MAX_ASSETS; i++) {
        if (vm.header.assets[i].type == ASSET_NATIVE_LIBRARY || vm.header.assets[i].type == ASSET_NATIVE_SYMBOL) {
            fprintf(stderr, "[Runtime] This runtime was built without native plugin support.\n");
            return 1;
        }
    }
#endif
    hal_set_resource_base(embedded_game ? NULL : pcode_file);
    configure_save_path(embedded_game ? argv[0] : pcode_file, embedded_game);

    if (embedded_game && resources_offset >= 0 &&
        !load_embedded_resources(&vm, active_resource_file[0] ? active_resource_file : argv[0]))
        printf("[Runtime] Warning: failed to load the embedded resource archive.\n");
#ifdef _WIN32
    if (embedded_game && resources_offset < 0) set_working_directory_to_executable();
#endif
    for (uint16_t i = 0; i < vm.header.asset_count; i++) {
        AssetEntry* asset = &vm.header.assets[i];
        if (asset->type != ASSET_NATIVE_LIBRARY && asset->type != ASSET_NATIVE_SYMBOL)
            hal_register_asset(asset->id, asset->type, asset->path);
    }

    if (vm.profile.enabled) {
        char title[96];
        snprintf(title, sizeof(title), "Macondo - perfil %s (%dx%d, %u entidades)",
                 vm.profile.name, vm.profile.view_w, vm.profile.view_h, vm.profile.max_entities);
        vm_profile_check_program(&vm);
        hal_init(vm.profile.view_w, vm.profile.view_h, title);
        hal_raylib_profile(vm.profile.cam_y, vm.profile.hz, profile_scale);
    } else {
        if (vm.header.port > PCODE_PORT_MACOS)
            printf("[Runtime] Nota: este P-code se compilo para una consola (puerto %u). Para probarlo con "
                   "sus limites usa --profile-spec (el IDE lo hace al elegir un perfil).\n", vm.header.port);
        hal_init(320, 240, "Macondo Game Engine - Portable Executable");
    }

    /* The game owns the ESC action key (X on desktop fire layouts).  Window
       close and the desktop's Escape quit shortcut are handled by
       hal_should_close() instead of consuming HAL_KEY_ESC here. */
    long frames = 0;
    while (!hal_should_close()) {
        vm_step_frame(&vm);
        vm_render_frame(&vm);
        if (frame_limit > 0 && ++frames >= frame_limit) break;
    }
    vm_profile_report(&vm);

    hal_shutdown();
#ifdef MACONDO_NATIVE_PLUGINS
    vm_unload_native_libraries(&vm);
#endif
    return 0;
}
