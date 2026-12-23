/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* PlayStation 3 save storage: one file per game on the internal HDD. GPL-2.0.
 * Uses the lv2 file-system syscalls (sys/file.h) directly: PSL1GHT's newlib
 * mkdir does not reach lv2 on this runtime. The file lives in the homebrew
 * data folder /dev_hdd0/game/MACONDO00/USRDIR, created on the first save.
 * /dev_hdd0/tmp is not used: the system (and RPCS3) empties it on boot.
 * The shared save codec (common/save.c) owns the record format and CRC. */
#include <string.h>
#include <sys/file.h>
#include "../common/save.h"
#include "game_console_save.h"

#define PS3_SAVE_GAME "/dev_hdd0/game/MACONDO00"
#define PS3_SAVE_DIR PS3_SAVE_GAME "/USRDIR"
#define PS3_SAVE_PATH PS3_SAVE_DIR "/" MACONDO_SAVE_NAME ".SAV"

size_t console_storage_capacity(void) {
    return CONSOLE_SAVE_MAX;
}

bool console_storage_load(uint8_t *data, size_t size) {
    s32 fd = -1;
    u64 got = 0;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    if (sysLv2FsOpen(PS3_SAVE_PATH, SYS_O_RDONLY, &fd, 0, NULL, 0) != 0 || fd < 0) {
        memset(data, 0xFF, size);   /* no file yet: erased device */
        return true;
    }
    if (sysLv2FsRead(fd, data, size, &got) != 0) got = 0;
    sysLv2FsClose(fd);
    if (got != size) memset(data, 0xFF, size);
    return true;
}

bool console_storage_store(const uint8_t *data, size_t size) {
    s32 fd = -1;
    u64 wrote = 0;
    s32 status;
    if (!data || !size || size > CONSOLE_SAVE_MAX) return false;
    (void)sysLv2FsMkdir(PS3_SAVE_GAME, 0777);  /* already existing is fine */
    (void)sysLv2FsMkdir(PS3_SAVE_DIR, 0777);
    if (sysLv2FsOpen(PS3_SAVE_PATH, SYS_O_WRONLY | SYS_O_CREAT | SYS_O_TRUNC, &fd, 0666, NULL, 0) != 0 ||
        fd < 0)
        return false;
    status = sysLv2FsWrite(fd, data, size, &wrote);
    if (sysLv2FsClose(fd) != 0) return false;
    return status == 0 && wrote == size;
}
