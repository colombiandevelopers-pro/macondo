/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PSP external asset reader: reads an "MPAR" archive stored in the DATA.PSAR
 * slot of EBOOT.PBP (keeping assets outside the macondo.elf executable).
 * Falls back to loose files relative to the PBP directory if needed. GPL-2.0. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define MPAR_MAX_ENTRIES 32u

typedef struct {
    char name[24];
    uint32_t offset;
    uint32_t size;
} MparEntry;

static char pbp_path[512] = "EBOOT.PBP";
static char pbp_dir[512];
static FILE *psar_fp;
static uint32_t psar_base;
static uint32_t entry_count;
static MparEntry entries[MPAR_MAX_ENTRIES];
static int psar_state; /* 0 = not tried, 1 = ok, -1 = unavailable */

static uint32_t rd_le32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

void psp_assets_init(const char *argv0) {
    const char *slash;
    if (psar_fp) {
        fclose(psar_fp);
        psar_fp = NULL;
    }
    psar_state = 0;
    entry_count = 0;
    psar_base = 0;
    pbp_dir[0] = '\0';
    if (!argv0 || !*argv0) return;
    strncpy(pbp_path, argv0, sizeof(pbp_path) - 1);
    pbp_path[sizeof(pbp_path) - 1] = '\0';
    slash = strrchr(pbp_path, '/');
    if (slash) {
        size_t len = (size_t)(slash - pbp_path + 1);
        if (len >= sizeof(pbp_dir)) len = sizeof(pbp_dir) - 1;
        memcpy(pbp_dir, pbp_path, len);
        pbp_dir[len] = '\0';
    }
}

static int ensure_psar(void) {
    unsigned char hdr[40];
    unsigned char mpar[8];
    uint32_t count, i;
    if (psar_state) return psar_state > 0;
    psar_state = -1;
    psar_fp = fopen(pbp_path, "rb");
    if (!psar_fp) psar_fp = fopen("EBOOT.PBP", "rb");
    if (!psar_fp) return 0;
    if (fread(hdr, 1, sizeof(hdr), psar_fp) != sizeof(hdr) ||
        hdr[0] != 0x00 || hdr[1] != 'P' || hdr[2] != 'B' || hdr[3] != 'P') {
        fclose(psar_fp);
        psar_fp = NULL;
        return 0;
    }
    psar_base = rd_le32(hdr + 0x24u);
    if (!psar_base || fseek(psar_fp, (long)psar_base, SEEK_SET) != 0 ||
        fread(mpar, 1, sizeof(mpar), psar_fp) != sizeof(mpar) ||
        memcmp(mpar, "MPAR", 4) != 0) {
        fclose(psar_fp);
        psar_fp = NULL;
        return 0;
    }
    count = rd_le32(mpar + 4u);
    if (count > MPAR_MAX_ENTRIES) count = MPAR_MAX_ENTRIES;
    for (i = 0; i < count; i++) {
        unsigned char raw[32];
        if (fread(raw, 1, sizeof(raw), psar_fp) != sizeof(raw)) {
            fclose(psar_fp);
            psar_fp = NULL;
            return 0;
        }
        memcpy(entries[i].name, raw, 24);
        entries[i].name[23] = '\0';
        entries[i].offset = rd_le32(raw + 24u);
        entries[i].size = rd_le32(raw + 28u);
    }
    entry_count = count;
    psar_state = 1;
    return 1;
}

static const MparEntry *find_entry(const char *path) {
    uint32_t i;
    if (!path || !ensure_psar()) return NULL;
    for (i = 0; i < entry_count; i++) {
        if (strcmp(entries[i].name, path) == 0) return &entries[i];
    }
    return NULL;
}

static FILE *open_loose(const char *path) {
    char full[600];
    FILE *fp = NULL;
    if (!path) return NULL;
    if (pbp_dir[0]) {
        snprintf(full, sizeof(full), "%s%s", pbp_dir, path);
        fp = fopen(full, "rb");
    }
    if (!fp) fp = fopen(path, "rb");
    return fp;
}

unsigned macondo_asset_file_size(const char *path) {
    const MparEntry *entry = find_entry(path);
    FILE *fp;
    long pos;
    if (entry) return entry->size;
    fp = open_loose(path);
    if (!fp) return 0u;
    if (fseek(fp, 0, SEEK_END) != 0) { fclose(fp); return 0u; }
    pos = ftell(fp);
    fclose(fp);
    return pos > 0 ? (unsigned)pos : 0u;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    const MparEntry *entry;
    FILE *fp;
    int ok;
    if (!buffer) return 0;
    if (size == 0u) return 1;
    entry = find_entry(path);
    if (entry) {
        if (offset > entry->size || size > entry->size - offset) return 0;
        if (fseek(psar_fp, (long)(psar_base + entry->offset + offset), SEEK_SET) != 0) return 0;
        return fread(buffer, 1, size, psar_fp) == size;
    }
    fp = open_loose(path);
    if (!fp) return 0;
    ok = (fseek(fp, (long)offset, SEEK_SET) == 0 && fread(buffer, 1, size, fp) == size);
    fclose(fp);
    return ok;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
