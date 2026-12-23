/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* 3DO save storage: one small file per game in the console NVRAM. GPL-2.0.
 *
 * Portfolio exposes the 32 KiB battery-backed NVRAM as the "/NVRAM" file
 * system. The file is opened with the File folio (OpenDiskFile/CreateFile)
 * and written through an IOReq: FILECMD_ALLOCBLOCKS grows it, CMD_WRITE
 * stores whole blocks and FILECMD_SETEOF sets the logical size.
 *
 * Norcroft compiles C89, so the C99 MCS3 codec (common/save.c) is not linked.
 * The file uses the compact format also used by the Virtual Boy port:
 *   bytes 0..3 "MCV1", bytes 4..7 MACONDO_SAVE_ID (little endian), then
 *   62 records of 8 bytes: name hash (FNV-1a, as save.c), s32 value.
 * Only this game's file is touched; string variables are not persisted. */
#include <stddef.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "types.h"
#include "io.h"
#include "filefunctions.h"
#include "filesystem.h"
#include "../common/save.h"
#include "game_console_save.h"

#define NV_PATH "/NVRAM/" MACONDO_SAVE_NAME
#define NV_RECORDS 62
#define NV_HEADER 8
#define NV_SIZE (NV_HEADER + NV_RECORDS * 8)
#define NV_BUFFER 2048

static uint8_t nv[NV_BUFFER];
static bool nv_loaded;

static uint32_t get32(const uint8_t *p) {
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
static void put32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

static uint32_t name_hash(const char *name) {
    uint32_t hash = 2166136261u;
    unsigned i;
    for (i = 0; i < 32 && name[i]; i++) hash = (hash ^ (uint8_t)name[i]) * 16777619u;
    if (!hash || hash == 0xFFFFFFFFu) hash ^= 1u;
    return hash;
}

static Err file_cmd(Item req, uint8_t cmd, s32 offset, void *send, s32 send_len,
                    void *recv, s32 recv_len) {
    IOInfo info;
    memset(&info, 0, sizeof(info));
    info.ioi_Command = cmd;
    info.ioi_Offset = offset;
    info.ioi_Send.iob_Buffer = send;
    info.ioi_Send.iob_Len = send_len;
    info.ioi_Recv.iob_Buffer = recv;
    info.ioi_Recv.iob_Len = recv_len;
    return DoIO(req, &info);
}

static void nv_reset(void) {
    memset(nv, 0, sizeof(nv));
    nv[0] = 'M'; nv[1] = 'C'; nv[2] = 'V'; nv[3] = '1';
    put32(nv + 4, MACONDO_SAVE_ID);
}

static void nv_load(void) {
    Item file, req;
    FileStatus status;
    if (nv_loaded) return;
    nv_loaded = true;
    nv_reset();
    file = OpenDiskFile(NV_PATH);
    if (file < 0) return;
    req = CreateIOReq(NULL, 0, file, 0);
    if (req >= 0) {
        memset(&status, 0, sizeof(status));
        if (file_cmd(req, CMD_STATUS, 0, NULL, 0, &status, sizeof(status)) >= 0 &&
            status.fs_ByteCount >= NV_SIZE && status.fs.ds_DeviceBlockSize &&
            status.fs.ds_DeviceBlockSize <= NV_BUFFER) {
            uint32_t bs = status.fs.ds_DeviceBlockSize;
            s32 len = (s32)(((NV_SIZE + bs - 1) / bs) * bs);
            if (file_cmd(req, CMD_READ, 0, NULL, 0, nv, len) < 0 ||
                memcmp(nv, "MCV1", 4) || get32(nv + 4) != MACONDO_SAVE_ID)
                nv_reset();
        }
        DeleteIOReq(req);
    }
    CloseDiskFile(file);
}

static bool nv_store(void) {
    Item file, req;
    FileStatus status;
    bool ok = false;
    file = OpenDiskFile(NV_PATH);
    if (file < 0) {
        if (CreateFile(NV_PATH) < 0) return false;
        file = OpenDiskFile(NV_PATH);
        if (file < 0) return false;
    }
    req = CreateIOReq(NULL, 0, file, 0);
    if (req >= 0) {
        memset(&status, 0, sizeof(status));
        if (file_cmd(req, CMD_STATUS, 0, NULL, 0, &status, sizeof(status)) >= 0 &&
            status.fs.ds_DeviceBlockSize && status.fs.ds_DeviceBlockSize <= NV_BUFFER) {
            uint32_t bs = status.fs.ds_DeviceBlockSize;
            uint32_t need = (NV_SIZE + bs - 1) / bs;
            uint32_t have = status.fs.ds_DeviceBlockCount;
            if (have >= need ||
                file_cmd(req, FILECMD_ALLOCBLOCKS, (s32)(need - have), NULL, 0, NULL, 0) >= 0) {
                ok = file_cmd(req, CMD_WRITE, 0, nv, (s32)(need * bs), NULL, 0) >= 0 &&
                     file_cmd(req, FILECMD_SETEOF, NV_SIZE, NULL, 0, NULL, 0) >= 0;
            }
        }
        DeleteIOReq(req);
    }
    CloseDiskFile(file);
    return ok;
}

static unsigned find_record(uint32_t key) {
    unsigned r;
    for (r = 0; r < NV_RECORDS; r++)
        if (get32(nv + NV_HEADER + r * 8) == key) return r;
    return NV_RECORDS;
}

/* The generic device interface is unused: this port has its own record store. */
size_t console_storage_capacity(void) { return 0; }
bool console_storage_load(uint8_t *data, size_t size) { (void)data; (void)size; return false; }
bool console_storage_store(const uint8_t *data, size_t size) { (void)data; (void)size; return false; }

bool console_save_variable(const VariableEntry *variable) {
    uint32_t key;
    unsigned r;
    if (!variable || !variable->name[0]) return false;
    if (variable->type != VAR_INT && variable->type != VAR_LONG) return false;
    nv_load();
    key = name_hash(variable->name);
    r = find_record(key);
    if (r < NV_RECORDS && get32(nv + NV_HEADER + r * 8 + 4) == (uint32_t)variable->value.integer)
        return true;                                  /* unchanged: no NVRAM write */
    if (r == NV_RECORDS) r = find_record(0);
    if (r == NV_RECORDS) return false;
    put32(nv + NV_HEADER + r * 8, key);
    put32(nv + NV_HEADER + r * 8 + 4, (uint32_t)variable->value.integer);
    return nv_store();
}

bool console_restore_variable(VariableEntry *variable) {
    unsigned r;
    if (!variable || !variable->name[0]) return false;
    if (variable->type != VAR_INT && variable->type != VAR_LONG) return false;
    nv_load();
    r = find_record(name_hash(variable->name));
    if (r == NV_RECORDS) return false;
    variable->value.integer = (int32_t)get32(nv + NV_HEADER + r * 8 + 4);
    return true;
}
