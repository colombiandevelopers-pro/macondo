/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Nintendo Switch SD-card save storage through the default libnx filesystem. */
#include <switch.h>
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

/* Relative paths resolve to the directory containing the NRO. */
#define NX_SAVE_PATH MACONDO_SAVE_NAME ".SAV"

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t* data, size_t size) {
    FILE* file;
    size_t read;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    file = fopen(NX_SAVE_PATH, "rb");
    if (!file) {
        memset(data, 0xFF, size);
        return true;
    }
    read = fread(data, 1, size, file);
    fclose(file);
    if (read != size) memset(data, 0xFF, size);
    return true;
}

bool console_storage_store(const uint8_t* data, size_t size) {
    FILE* file;
    size_t written;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    file = fopen(NX_SAVE_PATH, "wb");
    if (!file) return false;
    written = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return written == size;
}
