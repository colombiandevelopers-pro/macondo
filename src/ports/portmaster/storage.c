/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PortMaster file-backed save storage inside saves/ or working dir. GPL-2.0. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

static void save_filename(char out[256]) {
    const char *dir = getenv("MACONDO_SAVE_DIR");
    if (dir && *dir) {
        snprintf(out, 256, "%s/M%07X.SAV", dir, (unsigned)(MACONDO_SAVE_ID & 0x0FFFFFFFu));
    } else {
        snprintf(out, 256, "saves/M%07X.SAV", (unsigned)(MACONDO_SAVE_ID & 0x0FFFFFFFu));
    }
}

static FILE *open_fallback(const char *mode) {
    char path[256];
    save_filename(path);
    FILE *file = fopen(path, mode);
    if (!file) {
        snprintf(path, sizeof(path), "M%07X.SAV", (unsigned)(MACONDO_SAVE_ID & 0x0FFFFFFFu));
        file = fopen(path, mode);
    }
    return file;
}

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    FILE *file = open_fallback("rb");
    if (!file) {
        memset(data, 0xFF, size);
        return true;
    }
    size_t got = fread(data, 1, size, file);
    fclose(file);
    if (got != size) {
        memset(data, 0xFF, size);
    }
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    FILE *file = open_fallback("wb");
    if (!file) return false;
    size_t wrote = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return wrote == size;
}
