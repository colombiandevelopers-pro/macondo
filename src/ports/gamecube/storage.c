/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GameCube memory-card save storage. Files live in the game's own card
 * directory, so the card sector (8 KiB) is written atomically from the
 * engine's point of view: the magic and checksum are validated on load. */
#include <gccore.h>
#include <ogcsys.h>
#include <malloc.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

#define CARD_SAVE_NAME "MACONDO.SAV"

static u8 workarea[CARD_WORKAREA_SIZE] ATTRIBUTE_ALIGN(32);
static u8* sector_buffer;
static u32 sector_size = CARD_READSIZE;
static bool card_ready;
static bool card_initialized;
/* A missing card makes CARD_Probe()/CARD_Mount() block for a long time.
 * Remember the failure after the first attempt so gameplay is not frozen
 * again on every high-score save. */
static bool card_failed;

static void card_removed(s32 channel, s32 result) {
    (void)channel;
    (void)result;
    card_ready = false;
    card_failed = true;
}

static void game_code(char code[5]) {
    /* Deterministic 4-character directory per Macondo save namespace. */
    static const char alphabet[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    uint32_t value = MACONDO_SAVE_ID;
    for (unsigned i = 0; i < 4; i++) {
        code[i] = alphabet[value % 36u];
        value /= 36u;
    }
    code[4] = 0;
}

static bool card_ensure(void) {
    char code[5];
    if (card_ready) return true;
    if (card_failed) return false;
    if (!card_initialized) {
        game_code(code);
        CARD_Init(code, "01");
        card_initialized = true;
    }
    if (CARD_Probe(CARD_SLOTA) < 0) {
        card_failed = true;
        return false;
    }
    if (CARD_Mount(CARD_SLOTA, workarea, card_removed) < 0) {
        card_failed = true;
        return false;
    }
    if (CARD_GetSectorSize(CARD_SLOTA, &sector_size) < 0 || sector_size < CARD_READSIZE)
        sector_size = CARD_READSIZE;
    if (!sector_buffer) {
        sector_buffer = (u8*)memalign(32, sector_size);
        if (!sector_buffer) {
            CARD_Unmount(CARD_SLOTA);
            card_failed = true;
            return false;
        }
    }
    card_ready = true;
    return true;
}

size_t console_storage_capacity(void) {
    return card_ensure() ? CONSOLE_SAVE_MAX : 0;
}

bool console_storage_load(uint8_t* data, size_t size) {
    card_file file;
    s32 result;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !card_ensure()) return false;
    if (CARD_Open(CARD_SLOTA, CARD_SAVE_NAME, &file) < 0) {
        memset(data, 0xFF, size);
        return true;
    }
    if ((u32)file.len < sector_size) {
        CARD_Close(&file);
        memset(data, 0xFF, size);
        return true;
    }
    result = CARD_Read(&file, sector_buffer, sector_size, 0);
    CARD_Close(&file);
    if (result < 0) return false;
    memcpy(data, sector_buffer, size);
    return true;
}

bool console_storage_store(const uint8_t* data, size_t size) {
    card_file file;
    s32 result;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !card_ensure()) return false;
    memset(sector_buffer, 0xFF, sector_size);
    memcpy(sector_buffer, data, size);
    if (CARD_Open(CARD_SLOTA, CARD_SAVE_NAME, &file) < 0) {
        if (CARD_Create(CARD_SLOTA, CARD_SAVE_NAME, sector_size, &file) < 0) return false;
    } else if ((u32)file.len != sector_size) {
        CARD_Close(&file);
        CARD_Delete(CARD_SLOTA, CARD_SAVE_NAME);
        if (CARD_Create(CARD_SLOTA, CARD_SAVE_NAME, sector_size, &file) < 0) return false;
    }
    result = CARD_Write(&file, sector_buffer, sector_size, 0);
    if (result < 0 || CARD_Close(&file) < 0) return false;
    return true;
}
