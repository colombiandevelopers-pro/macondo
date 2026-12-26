/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Shared MAC1 external archive reader (<port>.mac) for targets that pack
 * assets in a single archive (MS-DOS, WebAssembly, and Xbox 360 inside its
 * XISO disc image). Falls back to loose files when absent. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#if defined(MACONDO_NATIVE_GAMECUBE) || defined(MACONDO_NATIVE_WII)
#include <fat.h>
#endif

#ifndef MACONDO_MAC_FILE
#if defined(MACONDO_NATIVE_GAMECUBE)
#define MACONDO_MAC_FILE "gamecube.mac"
#define MACONDO_MAC_PREFIX "sd:/"
#define MACONDO_MAC_ALT_PREFIX ""
#elif defined(MACONDO_NATIVE_WII)
#define MACONDO_MAC_FILE "wii.mac"
#define MACONDO_MAC_PREFIX "sd:/"
#define MACONDO_MAC_ALT_PREFIX ""
#elif defined(MACONDO_NATIVE_XBOX360)
#define MACONDO_MAC_FILE "xbox360.mac"
#define MACONDO_MAC_PREFIX "game:\\"
#define MACONDO_MAC_ALT_PREFIX ""
#elif defined(MACONDO_NATIVE_MSDOS)
#define MACONDO_MAC_FILE "msdos.mac"
#define MACONDO_MAC_PREFIX ""
#define MACONDO_MAC_ALT_PREFIX ""
#elif defined(MACONDO_NATIVE_WASM)
#define MACONDO_MAC_FILE "wasm.mac"
#define MACONDO_MAC_PREFIX "/"
#define MACONDO_MAC_ALT_PREFIX ""
#else
#define MACONDO_MAC_FILE "assets.mac"
#define MACONDO_MAC_PREFIX ""
#define MACONDO_MAC_ALT_PREFIX ""
#endif
#endif

#ifndef MACONDO_MAC_MAX_ENTRIES
#define MACONDO_MAC_MAX_ENTRIES 64u
#endif

typedef struct {
    char name[24];
    uint32_t offset;
    uint32_t size;
} MacEntry;

static char exe_dir[512];
static FILE *mac_fp;
static MacEntry entries[MACONDO_MAC_MAX_ENTRIES];
static uint32_t entry_count;
static int mac_state; /* 0 = untested, 1 = loaded, -1 = unavailable */
static int fs_state;

static uint32_t rd_le32(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int ensure_fs(void) {
    if (fs_state) return fs_state > 0;
#if defined(MACONDO_NATIVE_GAMECUBE) || defined(MACONDO_NATIVE_WII)
    fs_state = fatInitDefault() ? 1 : -1;
#else
    fs_state = 1;
#endif
    return fs_state > 0;
}

static void normalize_path(char *out, size_t cap, const char *dir, const char *rel) {
    size_t i = 0;
    size_t j = 0;
    while (dir && dir[i] && i + 1 < cap) {
        out[i] = dir[i];
        i++;
    }
    while (rel && rel[j] && i + 1 < cap) {
        char c = rel[j++];
#if defined(MACONDO_NATIVE_XBOX360) || defined(MACONDO_NATIVE_MSDOS)
        if (c == '/') c = '\\';
#endif
        out[i++] = c;
    }
    out[i] = '\0';
}

void macondo_mac_init(const char *argv0) {
    const char *s1, *s2, *slash;
    if (mac_fp) {
        fclose(mac_fp);
        mac_fp = NULL;
    }
    mac_state = 0;
    entry_count = 0;
    exe_dir[0] = '\0';
    if (!argv0 || !*argv0) return;
    s1 = strrchr(argv0, '/');
    s2 = strrchr(argv0, '\\');
    slash = s1;
    if (s2 && (!slash || s2 > slash)) slash = s2;
    if (slash) {
        size_t len = (size_t)(slash - argv0 + 1);
        if (len >= sizeof(exe_dir)) len = sizeof(exe_dir) - 1;
        memcpy(exe_dir, argv0, len);
        exe_dir[len] = '\0';
    }
}

static FILE *try_open_mac(void) {
    char path[600];
    FILE *fp = NULL;
    if (exe_dir[0]) {
        normalize_path(path, sizeof(path), exe_dir, MACONDO_MAC_FILE);
        fp = fopen(path, "rb");
    }
    if (!fp && MACONDO_MAC_PREFIX[0]) {
        normalize_path(path, sizeof(path), MACONDO_MAC_PREFIX, MACONDO_MAC_FILE);
        fp = fopen(path, "rb");
    }
    if (!fp && MACONDO_MAC_ALT_PREFIX[0]) {
        normalize_path(path, sizeof(path), MACONDO_MAC_ALT_PREFIX, MACONDO_MAC_FILE);
        fp = fopen(path, "rb");
    }
    if (!fp) fp = fopen(MACONDO_MAC_FILE, "rb");
    return fp;
}

static int ensure_mac(void) {
    unsigned char hdr[8];
    uint32_t count, i;
    if (mac_state) return mac_state > 0;
    mac_state = -1;
    if (!ensure_fs()) return 0;
    mac_fp = try_open_mac();
    if (!mac_fp) return 0;
    if (fread(hdr, 1, sizeof(hdr), mac_fp) != sizeof(hdr) ||
        memcmp(hdr, "MAC1", 4) != 0) {
        fclose(mac_fp);
        mac_fp = NULL;
        return 0;
    }
    count = rd_le32(hdr + 4u);
    if (count > MACONDO_MAC_MAX_ENTRIES) count = MACONDO_MAC_MAX_ENTRIES;
    for (i = 0; i < count; i++) {
        unsigned char raw[32];
        if (fread(raw, 1, sizeof(raw), mac_fp) != sizeof(raw)) {
            fclose(mac_fp);
            mac_fp = NULL;
            return 0;
        }
        memcpy(entries[i].name, raw, 24);
        entries[i].name[23] = '\0';
        entries[i].offset = rd_le32(raw + 24u);
        entries[i].size = rd_le32(raw + 28u);
    }
    entry_count = count;
    mac_state = 1;
    return 1;
}

static const MacEntry *find_entry(const char *path) {
    uint32_t i;
    if (!path || !ensure_mac()) return NULL;
    for (i = 0; i < entry_count; i++) {
        if (strcmp(entries[i].name, path) == 0) return &entries[i];
    }
    return NULL;
}

static FILE *open_loose(const char *path) {
    char full[600];
    FILE *fp = NULL;
    if (!path || !ensure_fs()) return NULL;
    if (exe_dir[0]) {
        normalize_path(full, sizeof(full), exe_dir, path);
        fp = fopen(full, "rb");
    }
    if (!fp && MACONDO_MAC_PREFIX[0]) {
        normalize_path(full, sizeof(full), MACONDO_MAC_PREFIX, path);
        fp = fopen(full, "rb");
    }
    if (!fp) fp = fopen(path, "rb");
    return fp;
}

unsigned macondo_asset_file_size(const char *path) {
    const MacEntry *entry = find_entry(path);
    FILE *fp;
    long pos;
    if (entry) return entry->size;
    fp = open_loose(path);
    if (!fp) return 0u;
    if (fseek(fp, 0, SEEK_END) != 0) {
        fclose(fp);
        return 0u;
    }
    pos = ftell(fp);
    fclose(fp);
    return pos > 0 ? (unsigned)pos : 0u;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    const MacEntry *entry;
    FILE *fp;
    int ok;
    if (!buffer) return 0;
    if (size == 0u) return 1;
    entry = find_entry(path);
    if (entry) {
        if (offset > entry->size || size > entry->size - offset) return 0;
        if (fseek(mac_fp, (long)(entry->offset + offset), SEEK_SET) != 0) return 0;
        return fread(buffer, 1, size, mac_fp) == size;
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
