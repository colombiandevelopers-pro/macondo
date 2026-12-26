/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PlayStation 3 external asset reader via lv2 filesystem syscalls. GPL-2.0.
 * Reads from <exe_dir>/<path> (from argv[0]) and falls back to the installed
 * PKG directory /dev_hdd0/game/<TITLE_ID>/USRDIR/<path>. */
#include <string.h>
#include <sys/file.h>
#include "maco_config.h"

#ifndef MACONDO_PS3_TITLE_ID
#define MACONDO_PS3_TITLE_ID "MACO00001"
#endif

static char exe_dir[512];
static s32 cached_fd = -1;
static char cached_path[256];
static u64 cached_size;

void ps3_assets_init(const char *argv0) {
    const char *slash;
    if (cached_fd >= 0) {
        sysLv2FsClose(cached_fd);
        cached_fd = -1;
        cached_path[0] = '\0';
        cached_size = 0;
    }
    exe_dir[0] = '\0';
    if (!argv0 || !*argv0) return;
    slash = strrchr(argv0, '/');
    if (slash) {
        size_t len = (size_t)(slash - argv0 + 1);
        if (len >= sizeof(exe_dir)) len = sizeof(exe_dir) - 1;
        memcpy(exe_dir, argv0, len);
        exe_dir[len] = '\0';
    }
}

static void join_path(char out[768], const char *dir, const char *rel) {
    size_t i = 0;
    size_t j = 0;
    while (dir && dir[i] && i < 767) {
        out[i] = dir[i];
        i++;
    }
    while (rel && rel[j] && i < 767) {
        out[i++] = rel[j++];
    }
    out[i] = '\0';
}

static s32 open_asset(const char *path) {
    char full[768];
    sysFSStat st;
    s32 fd = -1;
    if (!path || !*path) return -1;
    if (cached_fd >= 0 && strcmp(cached_path, path) == 0) return cached_fd;
    if (cached_fd >= 0) {
        sysLv2FsClose(cached_fd);
        cached_fd = -1;
        cached_path[0] = '\0';
        cached_size = 0;
    }
    if (exe_dir[0]) {
        join_path(full, exe_dir, path);
        if (sysLv2FsOpen(full, SYS_O_RDONLY, &fd, 0, NULL, 0) != 0) fd = -1;
    }
    if (fd < 0) {
        join_path(full, "/dev_hdd0/game/" MACONDO_PS3_TITLE_ID "/USRDIR/", path);
        if (sysLv2FsOpen(full, SYS_O_RDONLY, &fd, 0, NULL, 0) != 0) fd = -1;
    }
    if (fd < 0) {
        if (sysLv2FsOpen(path, SYS_O_RDONLY, &fd, 0, NULL, 0) != 0) fd = -1;
    }
    if (fd < 0) return -1;
    memset(&st, 0, sizeof(st));
    if (sysLv2FsFStat(fd, &st) == 0) cached_size = st.st_size;
    else cached_size = 0;
    strncpy(cached_path, path, sizeof(cached_path) - 1);
    cached_path[sizeof(cached_path) - 1] = '\0';
    cached_fd = fd;
    return fd;
}

unsigned macondo_asset_file_size(const char *path) {
    if (open_asset(path) < 0) return 0u;
    return (unsigned)cached_size;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    s32 fd;
    u64 pos = 0;
    u64 done = 0;
    unsigned char *dst = (unsigned char *)buffer;
    if (!dst) return 0;
    if (size == 0u) return 1;
    fd = open_asset(path);
    if (fd < 0) return 0;
    if (sysLv2FsLSeek64(fd, (s64)offset, SEEK_SET, &pos) != 0) return 0;
    while (done < (u64)size) {
        u64 got = 0;
        if (sysLv2FsRead(fd, dst + done, (u64)size - done, &got) != 0 || got == 0)
            return 0;
        done += got;
    }
    return 1;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
