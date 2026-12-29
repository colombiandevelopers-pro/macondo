/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nokia N-Gage (Symbian 6.1/EKA1) external asset reader. GPL-2.0.
 * Opens files installed by the multi-file SIS package via raw EKA1 FileServer
 * IPC ("FileServer"), trying E:\macondo\<SAVE>\ then C:\macondo\<SAVE>\. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include "ngage_platform.h"
#include "game_console_save.h"

#define NG_FS_SUBCLOSE 26
#define NG_FS_OPEN     27
#define NG_FS_READ     31
#define NG_FS_SIZE     37

#define NG_ASSET_ARENA_BYTES (1536u * 1024u)

typedef struct {
    uint32_t info;
    uint16_t *ptr;
} ng_tptrc16;

typedef struct {
    uint32_t info;
    uint32_t max_length;
    uint8_t *ptr;
} ng_tptr8;

typedef struct {
    uint32_t info;
    uint16_t data[16];
} ng_tbufc16;

typedef struct {
    uint32_t info;
    uint8_t data[4];
} ng_tbufc8_4;

static uint32_t fs_session;
static int fs_state;
static uint8_t ng_asset_arena[NG_ASSET_ARENA_BYTES] __attribute__((aligned(8)));
static uint32_t ng_asset_cursor;

static int fs_ensure(void) {
    ng_tptr8 handle_desc;
    ng_tbufc16 server_name;
    ng_tbufc8_4 version_desc;
    uint32_t handle_slot = 0;
    uint32_t exec_info[4];
    uint32_t args[4];
    uint32_t status[2];
    if (fs_state) return fs_state > 0;
    fs_state = -1;
    handle_desc.info = (2u << 28) | 4u;
    handle_desc.max_length = 4u;
    handle_desc.ptr = (uint8_t *)&handle_slot;
    server_name.info = 10u;
    server_name.data[0] = 'F'; server_name.data[1] = 'i';
    server_name.data[2] = 'l'; server_name.data[3] = 'e';
    server_name.data[4] = 'S'; server_name.data[5] = 'e';
    server_name.data[6] = 'r'; server_name.data[7] = 'v';
    server_name.data[8] = 'e'; server_name.data[9] = 'r';
    server_name.data[10] = 0;
    exec_info[0] = (uint32_t)(uintptr_t)&handle_desc;
    exec_info[1] = (uint32_t)(uintptr_t)&server_name;
    exec_info[2] = 0;
    exec_info[3] = 0;
    status[0] = 0; status[1] = 0;
    ng_eka1_executor(0x16u, exec_info, status);
    if (!handle_slot) return 0;
    fs_session = handle_slot;
    version_desc.info = 4u;
    version_desc.data[0] = 0; version_desc.data[1] = 0;
    version_desc.data[2] = 0; version_desc.data[3] = 0;
    args[0] = 0;
    args[1] = (uint32_t)(uintptr_t)&version_desc;
    args[2] = 0; args[3] = 0;
    status[0] = 0; status[1] = 0;
    ng_session_send(fs_session, -1, args, status);
    fs_state = 1;
    return 1;
}

static uint32_t build_path_u16(uint16_t *out, uint32_t cap, char drive, const char *rel) {
    const char *dir = "\\macondo\\" MACONDO_SAVE_NAME "\\";
    uint32_t n = 0;
    const char *p;
    if (cap < 4u) return 0;
    out[n++] = (uint16_t)(uint8_t)drive;
    out[n++] = ':';
    for (p = dir; *p && n + 1u < cap; p++) out[n++] = (uint16_t)(uint8_t)*p;
    for (p = rel; p && *p && n + 1u < cap; p++) {
        char c = *p;
        if (c == '/') c = '\\';
        out[n++] = (uint16_t)(uint8_t)c;
    }
    out[n] = 0;
    return n;
}

static int32_t ng_file_open(const char *path) {
    static const char drives[2] = { 'E', 'C' };
    uint16_t buf[128];
    unsigned d;
    if (!path || !*path || !fs_ensure()) return -1;
    for (d = 0; d < 2u; d++) {
        uint32_t len = build_path_u16(buf, 128u, drives[d], path);
        ng_tptrc16 pdesc;
        ng_tptr8 hdesc;
        int32_t handle = 0;
        uint32_t args[4];
        uint32_t status[2];
        if (!len) continue;
        pdesc.info = (1u << 28) | (len & 0x0FFFFFFFu);
        pdesc.ptr = buf;
        hdesc.info = (2u << 28) | 4u;
        hdesc.max_length = 4u;
        hdesc.ptr = (uint8_t *)&handle;
        args[0] = (uint32_t)(uintptr_t)&pdesc;
        args[1] = 0u; /* EFileRead | EFileShareAny */
        args[2] = 0u;
        args[3] = (uint32_t)(uintptr_t)&hdesc;
        status[0] = 0; status[1] = 0;
        ng_session_send(fs_session, NG_FS_OPEN, args, status);
        if ((int32_t)status[0] == 0 && handle > 0) return handle;
    }
    return -1;
}

static void ng_file_close(int32_t handle) {
    uint32_t args[4] = { 0, 0, 0, (uint32_t)handle };
    uint32_t status[2] = { 0, 0 };
    if (handle > 0 && fs_session)
        ng_session_send(fs_session, NG_FS_SUBCLOSE, args, status);
}

void *macondo_asset_alloc(unsigned size) {
    uint32_t base, end;
    if (!size) return NULL;
    base = (ng_asset_cursor + 7u) & ~7u;
    end = base + (uint32_t)size;
    if (end < base || end > NG_ASSET_ARENA_BYTES) return NULL;
    ng_asset_cursor = end;
    return (void *)(ng_asset_arena + base);
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    int32_t handle;
    uint8_t *dst = (uint8_t *)buffer;
    uint32_t done = 0u;
    if (!dst) return 0;
    if (size == 0u) return 1;
    handle = ng_file_open(path);
    if (handle <= 0) return 0;
    while (done < size) {
        uint32_t chunk = size - done;
        ng_tptr8 rdesc;
        uint32_t args[4];
        uint32_t status[2];
        if (chunk > 32768u) chunk = 32768u;
        rdesc.info = (2u << 28) | 0u;
        rdesc.max_length = chunk;
        rdesc.ptr = dst + done;
        args[0] = (uint32_t)(uintptr_t)&rdesc;
        args[1] = chunk;
        args[2] = offset + done;
        args[3] = (uint32_t)handle;
        status[0] = 0; status[1] = 0;
        ng_session_send(fs_session, NG_FS_READ, args, status);
        if ((int32_t)status[0] != 0 || (rdesc.info & 0x0FFFFFFFu) == 0u) {
            ng_file_close(handle);
            return 0;
        }
        done += (rdesc.info & 0x0FFFFFFFu);
    }
    ng_file_close(handle);
    return 1;
}

unsigned macondo_asset_file_size(const char *path) {
    int32_t handle = ng_file_open(path);
    uint32_t fsize = 0u;
    ng_tptr8 sdesc;
    uint32_t args[4];
    uint32_t status[2];
    if (handle <= 0) return 0u;
    sdesc.info = (2u << 28) | 4u;
    sdesc.max_length = 4u;
    sdesc.ptr = (uint8_t *)&fsize;
    args[0] = (uint32_t)(uintptr_t)&sdesc;
    args[1] = 0u;
    args[2] = 0u;
    args[3] = (uint32_t)handle;
    status[0] = 0; status[1] = 0;
    ng_session_send(fs_session, NG_FS_SIZE, args, status);
    ng_file_close(handle);
    return (int32_t)status[0] == 0 ? fsize : 0u;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
