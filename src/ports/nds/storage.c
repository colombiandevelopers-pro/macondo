/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Nintendo DS SD-card save storage through libfat. GPL-2.0.
 *
 * The card is mounted lazily on the first save/restore, and the interrupt
 * mask is restored afterwards: mounting at boot with the mask left as libfat
 * set it hung the render loop on calico's IRQ vector (the same stall as the
 * VBlank IRQ described in backend.c). Verified in melonDS DS with its DLDI
 * SD image (tools/test_console_save_persistence.py). */
#include <nds.h>
#include <fat.h>
#include <stdio.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define NDS_SAVE_PATH "sd:/" MACONDO_SAVE_NAME ".SAV"
#define NDS_SAVE_PATH_ALT "fat:/" MACONDO_SAVE_NAME ".SAV"

static int fat_state; /* 0 = not tried, 1 = mounted, -1 = unavailable */

static bool fat_ensure(void) {
    if (!fat_state) {
        /* Mount lazily, on the first save/restore.  The block-device
         * initialisation may enable interrupts (REG_IE) that calico's IRQ
         * vector does not resume from on this port (see backend.c: the
         * VBlank stall); PXI is polled, so restore the previous mask. */
        u32 enabled = REG_IE;
        fat_state = fatInitDefault() ? 1 : -1;
        REG_IE = enabled;
    }
    return fat_state > 0;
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
