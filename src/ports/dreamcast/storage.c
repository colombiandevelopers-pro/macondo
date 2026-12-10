/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* VMU files have a native package/CRC and a per-game filename. GPL-2.0. */
#include <kos.h>
#include <kos/mutex.h>
#include <kos/sem.h>
#include <kos/thread.h>
#include <dc/vmu_pkg.h>
#include <dc/vmufs.h>
#include <stdlib.h>
#include <string.h>
#include "../common/save.h"
#include "game_console_save.h"

static uint8_t vmu_cache[2048];
static uint8_t vmu_pending[2048];
static bool vmu_cached;
static bool vmu_dirty;
static bool writer_started;
static mutex_t vmu_mutex = MUTEX_INITIALIZER;
static semaphore_t vmu_sem = SEM_INITIALIZER(0);

static maple_device_t* device(void) { return maple_enum_type(0, MAPLE_FUNC_MEMCARD); }

static bool write_vmu_snapshot(const uint8_t* data, size_t size) {
    maple_device_t* dev = device();
    if (!dev || size != 2048) return false;
    vmu_pkg_t package;
    memset(&package, 0, sizeof(package));
    strcpy(package.desc_short, "Macondo save");
    strcpy(package.desc_long, "Macondo typed game variables");
    strcpy(package.app_id, "MACONDO");
    package.data = data;
    package.data_len = (int)size;
    uint8_t* file = NULL;
    int length = 0;
    if (vmu_pkg_build(&package, &file, &length) < 0) return false;
    int result = vmufs_write(dev, MACONDO_SAVE_NAME, file, length, VMUFS_OVERWRITE);
    free(file);
    return result == 0;
}

static void* vmu_writer_thread(void* param) {
    (void)param;
    uint8_t snap[2048];
    for (;;) {
        sem_wait(&vmu_sem);
        for (;;) {
            mutex_lock(&vmu_mutex);
            if (!vmu_dirty) {
                mutex_unlock(&vmu_mutex);
                break;
            }
            memcpy(snap, vmu_pending, sizeof(snap));
            vmu_dirty = false;
            mutex_unlock(&vmu_mutex);
            write_vmu_snapshot(snap, sizeof(snap));
        }
    }
    return NULL;
}

size_t console_storage_capacity(void) { return device() ? 2048 : 0; }

bool console_storage_load(uint8_t* data, size_t size) {
    if (!data || size != 2048) return false;
    mutex_lock(&vmu_mutex);
    if (vmu_cached) {
        memcpy(data, vmu_cache, size);
        mutex_unlock(&vmu_mutex);
        return true;
    }
    mutex_unlock(&vmu_mutex);

    maple_device_t* dev = device();
    if (!dev) return false;
    void* file = NULL;
    int length = 0;
    bool ok = false;
    if (vmufs_read(dev, MACONDO_SAVE_NAME, &file, &length) < 0) {
        /* Distinguish a missing own file from an unreadable/corrupt filesystem. */
        vmu_dir_t* entries = NULL;
        int count = 0;
        if (vmufs_readdir(dev, &entries, &count) < 0) return false;
        bool exists = false;
        for (int i = 0; i < count; i++) {
            if (!memcmp(entries[i].filename, MACONDO_SAVE_NAME, sizeof(MACONDO_SAVE_NAME) - 1)) exists = true;
        }
        free(entries);
        if (exists) return false;
        memset(data, 255, size);
        ok = true;
    } else {
        vmu_pkg_t package;
        ok = vmu_pkg_parse(file, (size_t)length, &package) == 0 && package.data_len == (int)size;
        if (ok) memcpy(data, package.data, size);
        free(file);
    }
    if (ok) {
        mutex_lock(&vmu_mutex);
        if (!vmu_cached) {
            memcpy(vmu_cache, data, size);
            vmu_cached = true;
        }
        mutex_unlock(&vmu_mutex);
    }
    return ok;
}

bool console_storage_store(const uint8_t* data, size_t size) {
    if (!data || size != 2048 || !device()) return false;
    mutex_lock(&vmu_mutex);
    memcpy(vmu_cache, data, size);
    vmu_cached = true;
    memcpy(vmu_pending, data, size);
    vmu_dirty = true;
    if (!writer_started) {
        writer_started = (thd_create(true, vmu_writer_thread, NULL) != NULL);
        if (!writer_started) {
            vmu_dirty = false;
            mutex_unlock(&vmu_mutex);
            return write_vmu_snapshot(data, size);
        }
    }
    mutex_unlock(&vmu_mutex);
    sem_signal(&vmu_sem);
    return true;
}
