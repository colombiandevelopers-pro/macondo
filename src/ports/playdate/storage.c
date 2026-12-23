/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Playdate save storage through the SDK file API. GPL-2.0.
 * The file lives in the game's own Data/<bundle id> folder (kFileReadData
 * reads only from there, kFileWrite always writes there), on both the device
 * and the simulator. The shared save codec (common/save.c) owns the format. */
#include <string.h>
#include "pd_platform.h"
#include "../common/save.h"
#include "game_console_save.h"

#define PD_SAVE_PATH MACONDO_SAVE_NAME ".sav"

static int file_api_ready(void) {
    return maco_pd && maco_pd->file && maco_pd->file->open && maco_pd->file->close &&
           maco_pd->file->read && maco_pd->file->write;
}

size_t console_storage_capacity(void) {
    return file_api_ready() ? CONSOLE_SAVE_MAX : 0;
}

bool console_storage_load(uint8_t *data, size_t size) {
    SDFile *file;
    int got;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !file_api_ready()) return false;
    file = maco_pd->file->open(PD_SAVE_PATH, kFileReadData);
    if (!file) {
        memset(data, 0xFF, size);   /* no file yet: erased device */
        return true;
    }
    got = maco_pd->file->read(file, data, (unsigned int)size);
    maco_pd->file->close(file);
    if (got != (int)size) memset(data, 0xFF, size);
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    SDFile *file;
    int wrote;
    if (!data || !size || size > CONSOLE_SAVE_MAX || !file_api_ready()) return false;
    file = maco_pd->file->open(PD_SAVE_PATH, kFileWrite);
    if (!file) return false;
    wrote = maco_pd->file->write(file, data, (unsigned int)size);
    if (maco_pd->file->close(file) != 0) return false;
    return wrote == (int)size;
}
