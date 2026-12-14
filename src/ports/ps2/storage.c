/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PlayStation 2 memory-card save storage. GPL-2.0. */
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define PS2_SAVE_PATH "mc0:/MACONDO/MACONDO.SAV"
#define PS2_SAVE_FALLBACK "mc0:/MACONDO.SAV"

static FILE *open_save(const char *mode) {
    FILE *file = fopen(PS2_SAVE_PATH, mode);
    if (!file) file = fopen(PS2_SAVE_FALLBACK, mode);
    return file;
}

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    FILE *file;
    size_t got;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    file = open_save("rb");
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
    file = open_save("wb");
    if (!file) return false;
    wrote = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return wrote == size;
}
