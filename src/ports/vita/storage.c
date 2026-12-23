/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PlayStation Vita save storage: one file per game in ux0:data. GPL-2.0.
 * VitaSDK's newlib maps stdio onto sceIo, and ux0:data is writable by every
 * homebrew application, so no directory has to be created. The shared save
 * codec (common/save.c) owns the record format and CRC. */
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define VITA_SAVE_PATH "ux0:data/" MACONDO_SAVE_NAME ".SAV"

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    FILE *file;
    size_t got;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    file = fopen(VITA_SAVE_PATH, "rb");
    if (!file) {
        memset(data, 0xFF, size);   /* no file yet: erased device */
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
    file = fopen(VITA_SAVE_PATH, "wb");
    if (!file) return false;
    wrote = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return wrote == size;
}
