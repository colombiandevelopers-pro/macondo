/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Wii SD-card save storage through libfat. GPL-2.0. */
#include <gccore.h>
#include <fat.h>
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define WII_SAVE_PATH "sd:/" MACONDO_SAVE_NAME ".SAV"

static bool fat_ready;
static bool fat_attempted;

static bool fat_ensure(void) {
    if (fat_ready) return true;
    if (fat_attempted) return false;
    fat_attempted = true;
    fat_ready = fatInitDefault() != 0;
    return fat_ready;
}

size_t console_storage_capacity(void) {
    return fat_ensure() ? CONSOLE_SAVE_MAX : 0;
}

bool console_storage_load(uint8_t* data, size_t size) {
    FILE* file;
    size_t read;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !fat_ensure()) return false;
    file = fopen(WII_SAVE_PATH, "rb");
    if (!file) {
        memset(data, 0xFF, size);
        return true;
    }
    read = fread(data, 1, size, file);
    fclose(file);
    if (read != size) {
        memset(data, 0xFF, size);
    }
    return true;
}

bool console_storage_store(const uint8_t* data, size_t size) {
    FILE* file;
    size_t written;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !fat_ensure()) return false;
    file = fopen(WII_SAVE_PATH, "wb");
    if (!file) return false;
    written = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return written == size;
}
