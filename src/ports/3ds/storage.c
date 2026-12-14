/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Nintendo 3DS SD-card save storage through libctru's sdmc service. GPL-2.0. */
#include <3ds.h>
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define CTR_SAVE_PATH "sdmc:/" MACONDO_SAVE_NAME ".SAV"

static bool sdmc_ready;
static bool sdmc_attempted;

static bool sdmc_ensure(void) {
    if (sdmc_ready) return true;
    if (sdmc_attempted) return false;
    sdmc_attempted = true;
    if (R_FAILED(fsInit())) return false;
    if (R_FAILED(archiveMountSdmc())) return false;
    sdmc_ready = true;
    return true;
}

size_t console_storage_capacity(void) {
    return sdmc_ensure() ? CONSOLE_SAVE_MAX : 0;
}

bool console_storage_load(uint8_t* data, size_t size) {
    FILE* file;
    size_t read;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !sdmc_ensure()) return false;
    file = fopen(CTR_SAVE_PATH, "rb");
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
    if (!data || !size || size > CONSOLE_SAVE_MAX || !sdmc_ensure()) return false;
    file = fopen(CTR_SAVE_PATH, "wb");
    if (!file) return false;
    written = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return written == size;
}
