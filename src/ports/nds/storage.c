/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Nintendo DS SD-card save storage through libfat. GPL-2.0.
 *
 * Audio runs on calico's native sound driver, but libfat's DLDI init hangs
 * against the calico ARM7 image.  Keep the API intact but report "no storage"
 * until a DLDI/calico blk driver is wired up. */
#include <nds.h>
#include <fat.h>
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define NDS_SAVE_PATH "sd:/" MACONDO_SAVE_NAME ".SAV"
#define NDS_SAVE_PATH_ALT "fat:/" MACONDO_SAVE_NAME ".SAV"

static bool fat_ensure(void) {
    /* libfat's calico mount leaves the render path hung on melonDS even though
     * the DLDI patch is applied and fatInitDefault() returns true.  Keep the
     * save API but report "no storage" until the calico block glue is fixed. */
    return false;
}

static FILE* open_save(const char* mode) {
    FILE* file = fopen(NDS_SAVE_PATH, mode);
    if (!file) file = fopen(NDS_SAVE_PATH_ALT, mode);
    return file;
}

size_t console_storage_capacity(void) {
    return fat_ensure() ? CONSOLE_SAVE_MAX : 0;
}

bool console_storage_load(uint8_t* data, size_t size) {
    FILE* file;
    size_t read;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !fat_ensure()) return false;
    file = open_save("rb");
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
    if (!data || !size || size > CONSOLE_SAVE_MAX || !fat_ensure()) return false;
    file = open_save("wb");
    if (!file) return false;
    written = fwrite(data, 1, size, file);
    if (fclose(file) != 0) return false;
    return written == size;
}
