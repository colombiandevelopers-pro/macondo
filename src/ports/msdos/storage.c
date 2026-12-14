/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* MS-DOS 8.3 file-backed save storage. GPL-2.0. */
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

static void save_filename(char out[16]) {
    snprintf(out, 16, "M%07X.SAV", (unsigned)(MACONDO_SAVE_ID & 0x0FFFFFFFu));
}

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    char path[16];
    FILE *file;
    size_t got;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    save_filename(path);
    file = fopen(path, "rb");
    if (!file) {
        memset(data, 0xFF, size);
        return true;
    }
    got = fread(data, 1, size, file);
    fclose(file);
    if (got != size) {
        memset(data, 0xFF, size);
    }
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    char path[16];
    FILE *file;
    size_t wrote;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    save_filename(path);
    file = fopen(path, "wb");
    if (!file) return false;
    wrote = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return wrote == size;
}
