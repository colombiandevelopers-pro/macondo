/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Read external resource files (full or streamed byte ranges) from PS2 CD/DVD (ISO9660). */
#include <kernel.h>
#include <sifrpc.h>
#include <libcdvd.h>
#include <stddef.h>
#include <string.h>

#define PS2_DISC_CACHE_SECTORS 16u
#define PS2_DISC_CACHE_BYTES (PS2_DISC_CACHE_SECTORS * 2048u)

static unsigned char sector_bounce[2048] __attribute__((aligned(64)));
static unsigned char stream_cache[PS2_DISC_CACHE_BYTES] __attribute__((aligned(64)));
static int cdvd_ready;
static char cached_path[128];
static sceCdlFILE cached_file;
static int cached_file_valid;
static unsigned cache_base_lsn;
static unsigned cache_valid_bytes;

static int ensure_cdvd_file(const char *path, sceCdlFILE *out) {
    if (!path || !*path) return 0;
    if (!cdvd_ready) {
        sceSifInitRpc(0);
        sceCdInit(SCECdINoD);
        sceCdDiskReady(0);
        cdvd_ready = 1;
    }
    if (!cached_file_valid || strcmp(cached_path, path) != 0) {
        sceCdlFILE file;
        if (!sceCdSearchFile(&file, path)) return 0;
        strncpy(cached_path, path, sizeof(cached_path) - 1);
        cached_path[sizeof(cached_path) - 1] = '\0';
        cached_file = file;
        cached_file_valid = 1;
        cache_valid_bytes = 0;
    }
    if (out) *out = cached_file;
    return 1;
}

unsigned macondo_disc_file_size(const char *path) {
    sceCdlFILE file;
    if (!ensure_cdvd_file(path, &file)) return 0u;
    return (unsigned)file.size;
}

int macondo_disc_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    sceCdlFILE file;
    sceCdRMode mode;
    unsigned done = 0;
    if (!path || !buffer || !size) return 0;
    if (!ensure_cdvd_file(path, &file)) return 0;
    if (offset >= file.size) return 0;
    if (size > file.size - offset) size = file.size - offset;
    mode.trycount = 0;
    mode.spindlctrl = SCECdSpinMax;
    mode.datapattern = SCECdSecS2048;
    mode.pad = 0;
    while (done < size) {
        unsigned pos = offset + done;
        unsigned abs_sector = file.lsn + pos / 2048u;
        unsigned in_sector = pos % 2048u;
        if (cache_valid_bytes > 0u && abs_sector >= cache_base_lsn &&
            (abs_sector - cache_base_lsn) * 2048u + in_sector < cache_valid_bytes) {
            unsigned cache_off = (abs_sector - cache_base_lsn) * 2048u + in_sector;
            unsigned avail = cache_valid_bytes - cache_off;
            unsigned copy = size - done;
            if (copy > avail) copy = avail;
            memcpy((unsigned char *)buffer + done, stream_cache + cache_off, copy);
            done += copy;
            continue;
        }
        unsigned file_sectors = (file.size + 2047u) / 2048u;
        unsigned rel_sector = pos / 2048u;
        unsigned sectors = file_sectors - rel_sector;
        if (sectors > PS2_DISC_CACHE_SECTORS) sectors = PS2_DISC_CACHE_SECTORS;
        FlushCache(0);
        if (!sceCdRead(abs_sector, sectors, stream_cache, &mode)) return 0;
        if (sceCdSync(0) != 0) return 0;
        cache_base_lsn = abs_sector;
        cache_valid_bytes = sectors * 2048u;
    }
    return 1;
}

int macondo_disc_read_file(const char *path, void *buffer, unsigned size) {
    sceCdlFILE file;
    sceCdRMode mode;
    unsigned done;
    if (!path || !buffer || !size) return 0;
    if (!ensure_cdvd_file(path, &file) || file.size < size) return 0;
    mode.trycount = 0;
    mode.spindlctrl = SCECdSpinMax;
    mode.datapattern = SCECdSecS2048;
    mode.pad = 0;
    FlushCache(0);
    for (done = 0; done < size; ) {
        unsigned chunk = size - done;
        unsigned full_sectors;
        if (chunk > 32768u) chunk = 32768u;
        full_sectors = chunk / 2048u;
        if (full_sectors > 0u) {
            if (!sceCdRead(file.lsn + done / 2048u, full_sectors,
                           (unsigned char *)buffer + done, &mode)) return 0;
            if (sceCdSync(0) != 0) return 0;
            done += full_sectors * 2048u;
        }
        if (done < size && (size - done) < 2048u) {
            unsigned rem = size - done;
            if (!sceCdRead(file.lsn + done / 2048u, 1u, sector_bounce, &mode)) return 0;
            if (sceCdSync(0) != 0) return 0;
            memcpy((unsigned char *)buffer + done, sector_bounce, rem);
            done += rem;
        }
    }
    return 1;
}
