/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Cleanroom GameCube / Wii GCM FST optical-disc asset reader.
 *
 * Reads ASSETS files directly from the mounted GCM/ISO disc using libogc's
 * DVD_ReadPrio() (GameCube) or DI_Read() (Wii) and the Nintendo FST placed
 * in MEM1 at 0x80000038 by src/ports/gamecube/apploader.c.
 *
 * Zero copyrighted code, zero external .mac archive needed. GPL-2.0. */
#include <gccore.h>
#include <malloc.h>
#include <stdint.h>
#include <string.h>
#if MACONDO_TARGET_PORT == 40
#include <di/di.h>
#endif

#define FST_PTR_ADDR  0x80000038u
#define FST_LEN_ADDR  0x8000003Cu
#define DVD_CHUNK_SZ  4096u

typedef struct {
    uint64_t disc_offset;
    uint32_t size;
    int valid;
} DiscAsset;

static int dvd_state; /* 0 = untested, 1 = ready, -1 = unavailable */
static uint8_t dvd_bounce[DVD_CHUNK_SZ] ATTRIBUTE_ALIGN(32);
#if MACONDO_TARGET_PORT != 40
static dvdcmdblk dvd_block;
#endif

static uint32_t rd_be32(const uint8_t *p) {
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static int ci_eq(const char *a, const char *b, size_t b_len) {
    size_t i;
    for (i = 0; i < b_len; i++) {
        unsigned char ca = (unsigned char)a[i];
        unsigned char cb = (unsigned char)b[i];
        if (!ca) return 0;
        if (ca >= 'A' && ca <= 'Z') ca = (unsigned char)(ca - 'A' + 'a');
        if (cb >= 'A' && cb <= 'Z') cb = (unsigned char)(cb - 'A' + 'a');
        if (ca != cb) return 0;
    }
    return a[b_len] == '\0';
}

static int ensure_dvd(void) {
    if (dvd_state) return dvd_state > 0;
    dvd_state = -1;
    if (!(*(volatile uint32_t *)FST_PTR_ADDR) || !(*(volatile uint32_t *)FST_LEN_ADDR))
        return 0;
#if MACONDO_TARGET_PORT == 40
    if (DI_Init() < 0) return 0;
    dvd_state = 1;
#else
    DVD_Init();
    if (DVD_Mount() < 0) return 0;
    dvd_state = 1;
#endif
    return 1;
}

static int dvd_read_raw(void *dst, uint32_t len, uint64_t off) {
#if MACONDO_TARGET_PORT == 40
    /* Unencrypted Wii disc: DI_Read uses byte length and word offset (off >> 2). */
    return DI_Read(dst, len, (uint32_t)(off >> 2)) >= 0;
#else
    return DVD_ReadPrio(&dvd_block, dst, len, (s64)off, 2) >= 0;
#endif
}

static DiscAsset find_fst_entry(const char *path) {
    DiscAsset out = {0u, 0u, 0};
    const uint8_t *fst;
    uint32_t fst_len, total, strings_off, idx = 1u;
    const char *cur = path;

    if (!path || !*path || !ensure_dvd()) return out;
    fst = (const uint8_t *)(uintptr_t)(*(volatile uint32_t *)FST_PTR_ADDR);
    fst_len = *(volatile uint32_t *)FST_LEN_ADDR;
    if (!fst || fst_len < 12u) return out;
    total = rd_be32(fst + 8u);
    if (total == 0u || total > fst_len / 12u) return out;
    strings_off = total * 12u;

    /* Skip optional leading slashes. */
    while (*cur == '/' || *cur == '\\') cur++;

    while (*cur) {
        const char *sep = cur;
        size_t seg_len;
        int want_dir;
        uint32_t end_idx;

        while (*sep && *sep != '/' && *sep != '\\') sep++;
        seg_len = (size_t)(sep - cur);
        while (*sep == '/' || *sep == '\\') sep++;
        want_dir = (*sep != '\0');

        if (!seg_len) break;
        /* Limit search to the current directory subtree. */
        end_idx = (idx == 1u) ? total : rd_be32(fst + (idx - 1u) * 12u + 8u);
        if (end_idx > total) end_idx = total;

        int found = 0;
        while (idx < end_idx) {
            const uint8_t *e = fst + idx * 12u;
            uint32_t flags_name = rd_be32(e);
            int is_dir = (flags_name >> 24) != 0u;
            uint32_t name_off = flags_name & 0x00FFFFFFu;
            uint32_t next_or_size = rd_be32(e + 8u);
            if (strings_off + name_off < fst_len) {
                const char *ename = (const char *)(fst + strings_off + name_off);
                if (is_dir == want_dir && ci_eq(ename, cur, seg_len)) {
                    if (!want_dir) {
                        uint32_t raw_off = rd_be32(e + 4u);
#if MACONDO_TARGET_PORT == 40
                        out.disc_offset = (uint64_t)raw_off << 2;
#else
                        out.disc_offset = (uint64_t)raw_off;
#endif
                        out.size = next_or_size;
                        out.valid = 1;
                        return out;
                    }
                    idx++;
                    cur = sep;
                    found = 1;
                    break;
                }
            }
            idx = (is_dir && next_or_size > idx) ? next_or_size : (idx + 1u);
        }
        if (!found) return out;
    }
    return out;
}

unsigned macondo_asset_file_size(const char *path) {
    DiscAsset a = find_fst_entry(path);
    return a.valid ? a.size : 0u;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    DiscAsset a;
    uint8_t *dst = (uint8_t *)buffer;
    uint64_t pos;
    uint32_t remaining;

    if (!buffer) return 0;
    if (size == 0u) return 1;
    a = find_fst_entry(path);
    if (!a.valid || offset > a.size || size > a.size - offset) return 0;

    pos = a.disc_offset + (uint64_t)offset;
    remaining = size;

    while (remaining > 0u) {
        uint64_t aligned_pos = pos & ~((uint64_t)31u);
        uint32_t lead = (uint32_t)(pos - aligned_pos);
        uint32_t copy_len = remaining;
        uint32_t read_len;

        if (lead == 0u && (((uintptr_t)dst & 31u) == 0u) && remaining >= 32u) {
            read_len = remaining & ~31u;
            if (!dvd_read_raw(dst, read_len, aligned_pos)) return 0;
            dst += read_len;
            pos += read_len;
            remaining -= read_len;
            continue;
        }
        if (copy_len > DVD_CHUNK_SZ - lead) copy_len = DVD_CHUNK_SZ - lead;
        read_len = (lead + copy_len + 31u) & ~31u;
        if (!dvd_read_raw(dvd_bounce, read_len, aligned_pos)) return 0;
        memcpy(dst, dvd_bounce + lead, copy_len);
        dst += copy_len;
        pos += copy_len;
        remaining -= copy_len;
    }
    return 1;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
