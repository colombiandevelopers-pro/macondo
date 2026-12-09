/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Desktop shared-library loader. Native plugins are trusted executable code. */
#if !defined(_WIN32)
#define _XOPEN_SOURCE 700
#endif
#include "vm.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <dlfcn.h>
#endif

#define PLUGIN_PATH_CAP 8192

static void close_library(void* handle) {
#ifdef _WIN32
    FreeLibrary((HMODULE)handle);
#else
    dlclose(handle);
#endif
}

void vm_unload_native_libraries(MacondoVM* vm) {
    int i;
    memset(vm->native_symbols, 0, sizeof(vm->native_symbols));
    for (i = MAX_NATIVE_LIBRARIES - 1; i >= 0; --i) {
        VmNativeLibrary* lib = &vm->native_libraries[i];
        if (lib->api && lib->api->destroy) lib->api->destroy(lib->state);
        if (lib->handle) close_library(lib->handle);
        memset(lib, 0, sizeof(*lib));
    }
}

bool vm_load_native_libraries(MacondoVM* vm, const char* game_path) {
    char base[PLUGIN_PATH_CAP], path[PLUGIN_PATH_CAP], full[PLUGIN_PATH_CAP];
    char *slash, *back;
    uint16_t i;
    if (!game_path || strlen(game_path) >= sizeof(base)) return false;
    strcpy(base, game_path);
    slash = strrchr(base, '/'); back = strrchr(base, '\\');
    if (!slash || (back && back > slash)) slash = back;
    if (slash) slash[1] = '\0'; else strcpy(base, "./");
    if (vm->header.asset_count > MAX_ASSETS) return false;
    for (i = 0; i < vm->header.asset_count; i++) {
        const AssetEntry* asset = &vm->header.assets[i];
        VmNativeLibrary* lib;
        MacondoPluginEntry entry;
        if (asset->type != ASSET_NATIVE_LIBRARY) continue;
        if (asset->id >= MAX_NATIVE_LIBRARIES || !memchr(asset->path, 0, sizeof(asset->path)) ||
            !asset->path[0] || vm->native_libraries[asset->id].handle) goto failure;
        lib = &vm->native_libraries[asset->id];
        if (asset->path[0] == '/' || asset->path[0] == '\\' ||
            (asset->path[0] && asset->path[1] == ':')) {
            if (snprintf(path, sizeof(path), "%s", asset->path) >= (int)sizeof(path)) goto failure;
        } else if (snprintf(path, sizeof(path), "%s%s", base, asset->path) >= (int)sizeof(path)) goto failure;
#ifdef _WIN32
        DWORD path_length = GetFullPathNameA(path, (DWORD)sizeof(full), full, NULL);
        if (!path_length || path_length >= sizeof(full)) goto failure;
        lib->handle = (void*)LoadLibraryExA(full, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
        if (!lib->handle) { fprintf(stderr, "[VM] Cannot load native library %s (Windows error %lu)\n", path, (unsigned long)GetLastError()); goto failure; }
        FARPROC symbol = GetProcAddress((HMODULE)lib->handle, "macondo_plugin_v1");
        memcpy(&entry, &symbol, sizeof(entry));
#else
        if (!realpath(path, full)) { fprintf(stderr, "[VM] Cannot resolve native library %s\n", path); goto failure; }
        lib->handle = dlopen(full, RTLD_NOW | RTLD_LOCAL);
        if (!lib->handle) { fprintf(stderr, "[VM] Cannot load native library %s: %s\n", path, dlerror()); goto failure; }
        entry = (MacondoPluginEntry)dlsym(lib->handle, "macondo_plugin_v1");
#endif
        if (!entry) { fprintf(stderr, "[VM] Missing macondo_plugin_v1 in %s\n", path); goto failure; }
        lib->api = entry();
        if (!lib->api || lib->api->abi_version != MACONDO_PLUGIN_ABI_VERSION ||
            lib->api->struct_size < sizeof(MacondoPluginV1) || !lib->api->call) {
            lib->api = NULL;
            fprintf(stderr, "[VM] Incompatible native library %s\n", path); goto failure;
        }
        if (lib->api->create && !(lib->state = lib->api->create())) {
            lib->api = NULL;
            fprintf(stderr, "[VM] Native library initialization failed: %s\n", path); goto failure;
        }
    }
    /* Resolve named functions only after all libraries have initialized. The
       bytecode contains a compact slot, so frames never perform symbol lookup. */
    for (i = 0; i < vm->header.asset_count; i++) {
        const AssetEntry* asset = &vm->header.assets[i];
        char* end;
        unsigned long library;
        VmNativeSymbol* binding;
        if (asset->type != ASSET_NATIVE_SYMBOL) continue;
        if (asset->id >= MAX_NATIVE_SYMBOLS || !memchr(asset->path, 0, sizeof(asset->path)) ||
            !asset->path[0] || vm->native_symbols[asset->id].call) goto failure;
        library = strtoul(asset->path, &end, 10);
        if (end == asset->path || *end != ':' || !end[1] || library >= MAX_NATIVE_LIBRARIES ||
            !vm->native_libraries[library].api) goto failure;
        binding = &vm->native_symbols[asset->id];
        binding->state = vm->native_libraries[library].state;
#ifdef _WIN32
        FARPROC symbol = GetProcAddress((HMODULE)vm->native_libraries[library].handle, end + 1);
        memcpy(&binding->call, &symbol, sizeof(binding->call));
#else
        binding->call = (MacondoNativeFunction)dlsym(vm->native_libraries[library].handle, end + 1);
#endif
        if (!binding->call) {
            fprintf(stderr, "[VM] Missing native symbol '%s' in library %lu\n", end + 1, library);
            goto failure;
        }
    }
    return true;
failure:
    vm_unload_native_libraries(vm);
    return false;
}
