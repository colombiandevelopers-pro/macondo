/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Shared stdio external asset reader for packaged/directory-based targets
 * (PortMaster, Xbox, Switch, 3DS, PS Vita and Nintendo DS). GPL-2.0. */
#include <stdio.h>
#include <string.h>

#if defined(MACONDO_NATIVE_SWITCH)
#include <switch.h>
#elif defined(MACONDO_NATIVE_3DS)
#include <3ds.h>
#elif defined(MACONDO_NATIVE_NDS)
#include <nds.h>
#include <filesystem.h>
#include <calico/nds/nitrorom.h>
#endif

#ifndef MACONDO_ASSET_PREFIX
#if defined(MACONDO_NATIVE_XBOX)
#define MACONDO_ASSET_PREFIX "D:\\"
#define MACONDO_ASSET_ALT_PREFIX ""
#define MACONDO_ASSET_BACKSLASH 1
#elif defined(MACONDO_NATIVE_SWITCH) || defined(MACONDO_NATIVE_3DS)
#define MACONDO_ASSET_PREFIX "romfs:/"
#elif defined(MACONDO_NATIVE_VITA)
#define MACONDO_ASSET_PREFIX "app0:/"
#elif defined(MACONDO_NATIVE_NDS)
#define MACONDO_ASSET_PREFIX "nitro:/"
#else
#define MACONDO_ASSET_PREFIX ""
#endif
#endif

static FILE *cached_fp;
static char cached_path[256];
static int fs_state; /* 0 = not tried, 1 = stdio NitroFS/romfs, 2 = NDS direct card, -1 = failed */

#if defined(MACONDO_NATIVE_NDS)
#define NDS_CARD_SECTOR 512u
#define NDS_FILE_CACHE 4u
typedef struct {
    char path[64];
    u32 offset;
    u32 size;
} NdsCachedFile;

static NitroRom nds_rom;
static u8 nds_sector[NDS_CARD_SECTOR] __attribute__((aligned(32)));
static u32 nds_sector_offset;
static u8 nds_sector_valid;
static NdsCachedFile nds_files[NDS_FILE_CACHE];
static u8 nds_file_count;
static u8 nds_file_next;

/* NooDS does not implement the ARM9 EXMEMCNT register (reads return zero),
 * which makes calico 1.2.0's ntrcardOpen() return without initialising the
 * card mode; nitroromGetSelf() then fails at the first read.  Many emulators
 * (including NooDS' direct-boot path) also provide no argv[0] and no working
 * DLDI volume, so nitroFSInit() cannot mount nitro:/ there.  Read the ROM's
 * NitroFS table directly with the slot-1 B7 data command, which is the same
 * unencrypted command path emulators use for commercial games. */
static int nds_card_read_sector(u32 offset, void *dest) {
    volatile u16 *auxspicnt = (volatile u16 *)0x040001A0u;
    volatile u32 *romctrl = (volatile u32 *)0x040001A4u;
    volatile u8 *romcmd = (volatile u8 *)0x040001A8u;
    volatile u32 *datain = (volatile u32 *)0x04100010u;
    u32 *out = (u32 *)dest;
    u32 guard;

    guard = 0u;
    while ((*romctrl & 0x80000000u) != 0u) {
        if (++guard > 2000000u) return 0;
    }

    *auxspicnt = 0x8000u; /* slot-1 enabled, polling (no card IRQ) */
    romcmd[0] = 0xB7u;
    romcmd[1] = (u8)(offset >> 24);
    romcmd[2] = (u8)(offset >> 16);
    romcmd[3] = (u8)(offset >> 8);
    romcmd[4] = (u8)offset;
    romcmd[5] = 0u;
    romcmd[6] = 0u;
    romcmd[7] = 0u;

    /* Start, release reset, 512-byte block, card flags from the ROM header. */
    *romctrl = 0xA1586000u;

    guard = 0u;
    for (u32 i = 0u; i < NDS_CARD_SECTOR / 4u; i++) {
        u32 ctrl;
        while (((ctrl = *romctrl) & 0x00800000u) == 0u) {
            if ((ctrl & 0x80000000u) == 0u) return 0;
            if (++guard > 4000000u) return 0;
        }
        *out++ = *datain;
    }

    guard = 0u;
    while ((*romctrl & 0x80000000u) != 0u) {
        if (++guard > 2000000u) return 0;
    }
    return 1;
}

static bool nds_card_read_range(void *user, u32 offset, void *buffer, u32 size) {
    u8 *out = (u8 *)buffer;
    (void)user;

    while (size != 0u) {
        u32 sector = offset & ~(NDS_CARD_SECTOR - 1u);
        u32 within = offset & (NDS_CARD_SECTOR - 1u);
        u32 chunk;
        if (!nds_sector_valid || nds_sector_offset != sector) {
            if (!nds_card_read_sector(sector, nds_sector)) return false;
            nds_sector_offset = sector;
            nds_sector_valid = 1u;
        }
        chunk = NDS_CARD_SECTOR - within;
        if (chunk > size) chunk = size;
        memcpy(out, nds_sector + within, chunk);
        out += chunk;
        offset += chunk;
        size -= chunk;
    }
    return true;
}

static const NitroRomIface nds_card_iface = {
    nds_card_read_range,
    NULL
};

static int nds_direct_init(void) {
    NitroRomParams params;
    /* Shared application ROM-header mirror: FNT/FAT offsets and sizes. */
    params.fat_offset = *(volatile u32 *)0x02fffe48u;
    params.fat_sz = *(volatile u32 *)0x02fffe4cu;
    params.fnt_offset = *(volatile u32 *)0x02fffe40u;
    params.fnt_sz = *(volatile u32 *)0x02fffe44u;
    params.img_offset = 0u;
    if (params.fat_sz < 8u || params.fnt_sz < 8u) return 0;
    if (!nitroromOpen(&nds_rom, &params, &nds_card_iface, NULL)) return 0;
    nds_sector_valid = 0u;
    nds_file_count = 0u;
    nds_file_next = 0u;
    return 1;
}

static int nds_direct_lookup(const char *path, u32 *offset, u32 *size) {
    u8 i;
    int id;
    u32 file_off, file_size;

    if (!path || !*path) return 0;
    for (i = 0u; i < nds_file_count; i++) {
        if (strcmp(nds_files[i].path, path) == 0) {
            if (offset) *offset = nds_files[i].offset;
            if (size) *size = nds_files[i].size;
            return 1;
        }
    }

    id = nitroromResolvePath(&nds_rom, NITROROM_ROOT_DIR, path);
    if (id < 0 || (u32)id >= (u32)nds_rom.num_files) return 0;
    file_off = nitroromGetFileOffset(&nds_rom, (u16)id);
    file_size = nitroromGetFileSize(&nds_rom, (u16)id);

    if (nds_file_count < NDS_FILE_CACHE) {
        i = nds_file_count++;
    } else {
        i = nds_file_next;
        nds_file_next = (u8)((nds_file_next + 1u) % NDS_FILE_CACHE);
    }
    strncpy(nds_files[i].path, path, sizeof(nds_files[i].path) - 1u);
    nds_files[i].path[sizeof(nds_files[i].path) - 1u] = '\0';
    nds_files[i].offset = file_off;
    nds_files[i].size = file_size;

    if (offset) *offset = file_off;
    if (size) *size = file_size;
    return 1;
}
#endif

static int ensure_asset_fs(void) {
    if (fs_state) return fs_state > 0;
#if defined(MACONDO_NATIVE_SWITCH) || defined(MACONDO_NATIVE_3DS)
    fs_state = R_SUCCEEDED(romfsInit()) ? 1 : -1;
#elif defined(MACONDO_NATIVE_NDS)
    {
        /* Preserve REG_IE: calico's IRQ vector stalls if filesystem init
         * leaves unexpected interrupts enabled (see nds/storage.c). */
        u32 enabled = REG_IE;
        fs_state = nitroFSInit(NULL) ? 1 : -1;
        if (fs_state < 0 && nds_direct_init())
            fs_state = 2;
        REG_IE = enabled;
    }
#else
    fs_state = 1;
#endif
    return fs_state > 0;
}

static void build_path(char out[256], const char *prefix, const char *rel) {
    size_t i = 0;
    size_t j = 0;
    while (prefix && prefix[i] && i < 255) {
        out[i] = prefix[i];
        i++;
    }
    while (rel && rel[j] && i < 255) {
        char c = rel[j++];
#ifdef MACONDO_ASSET_BACKSLASH
        if (c == '/') c = '\\';
#endif
        out[i++] = c;
    }
    out[i] = '\0';
}

static FILE *open_asset(const char *path) {
    char full[256];
    FILE *fp;
    if (!path || !*path) return NULL;
    if (cached_fp && strcmp(cached_path, path) == 0) return cached_fp;
    if (cached_fp) {
        fclose(cached_fp);
        cached_fp = NULL;
        cached_path[0] = '\0';
    }
    build_path(full, MACONDO_ASSET_PREFIX, path);
    fp = fopen(full, "rb");
#ifdef MACONDO_ASSET_ALT_PREFIX
    if (!fp) {
        build_path(full, MACONDO_ASSET_ALT_PREFIX, path);
        fp = fopen(full, "rb");
    }
#endif
    if (!fp) return NULL;
    strncpy(cached_path, path, sizeof(cached_path) - 1);
    cached_path[sizeof(cached_path) - 1] = '\0';
    cached_fp = fp;
    return fp;
}

unsigned macondo_asset_file_size(const char *path) {
    FILE *fp;
    long pos;
    if (!ensure_asset_fs()) return 0u;
#if defined(MACONDO_NATIVE_NDS)
    if (fs_state == 2) {
        u32 size = 0u;
        return nds_direct_lookup(path, NULL, &size) ? size : 0u;
    }
#endif
    fp = open_asset(path);
    if (!fp) return 0u;
    if (fseek(fp, 0, SEEK_END) != 0) return 0u;
    pos = ftell(fp);
    return pos > 0 ? (unsigned)pos : 0u;
}

int macondo_asset_read_range(const char *path, unsigned offset, void *buffer, unsigned size) {
    FILE *fp;
    if (!buffer) return 0;
    if (size == 0u) return 1;
    if (!ensure_asset_fs()) return 0;
#if defined(MACONDO_NATIVE_NDS)
    if (fs_state == 2) {
        u32 file_off, file_size;
        if (!nds_direct_lookup(path, &file_off, &file_size)) return 0;
        if (offset > file_size || size > file_size - offset) return 0;
        return nds_card_read_range(NULL, file_off + offset, buffer, size);
    }
#endif
    fp = open_asset(path);
    if (!fp) return 0;
    if (fseek(fp, (long)offset, SEEK_SET) != 0) return 0;
    return fread(buffer, 1, size, fp) == size;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_asset_read_range(path, 0u, buffer, size);
}
