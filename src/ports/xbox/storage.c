/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Xbox E: partition save storage. GPL-2.0. */
#include <stdio.h>
#include <string.h>
#include <windows.h>
#include "../common/save.h"
#include "game_console_save.h"

#define XBOX_SAVE_DIR "E:\\UDATA\\MACONDO"
#define XBOX_SAVE_PATH XBOX_SAVE_DIR "\\MACONDO.SAV"

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    FILE *file;
    size_t got;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    CreateDirectoryA(XBOX_SAVE_DIR, NULL);
    file = fopen(XBOX_SAVE_PATH, "rb");
    if (!file) {
        memset(data, 0xFF, size);
        return true;
    }
    got = fread(data, 1, size, file);
    fclose(file);
    if (got != size) memset(data, 0xFF, size);
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    FILE *file;
    size_t wrote;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    CreateDirectoryA(XBOX_SAVE_DIR, NULL);
    file = fopen(XBOX_SAVE_PATH, "wb");
    if (!file) return false;
    wrote = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return wrote == size;
}
