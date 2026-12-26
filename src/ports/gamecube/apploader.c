/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Minimal cleanroom GameCube/Wii GCM apploader.
 *
 * Linked flat at 0x81200000 with maco_apploader_entry at offset 0.
 * tools/gcm_iso.py patches the trailing MacoAppCfg block (found via magic
 * 'MCAP') with the DOL section table, entry point, and FST disc location.
 *
 * No Nintendo code, no copyrighted bytes, no external library calls. */

typedef unsigned int u32;
typedef void (*os_report_fn)(const char *fmt, ...);
typedef void (*app_init_fn)(os_report_fn report);
typedef int (*app_main_fn)(void **dst, u32 *size, u32 *offset);
typedef void *(*app_close_fn)(void);

typedef struct {
    u32 off;
    u32 addr;
    u32 size;
} AppSection;

typedef struct {
    u32 magic;       /* 0x4D434150 'MCAP' */
    u32 is_wii;      /* 0 = GameCube byte offsets, 1 = Wii >>2 offsets */
    u32 entry;       /* DOL entry point */
    u32 fst_off;     /* disc byte offset (GC) or partition-relative byte offset (Wii) */
    u32 fst_size;    /* FST byte size */
    u32 sect_count;  /* number of entries in sects[] */
    AppSection sects[18];
} MacoAppCfg;

static volatile MacoAppCfg __attribute__((used, section(".cfg"))) app_cfg = {
    0x4D434150u, 0u, 0u, 0u, 0u, 0u, {{0u, 0u, 0u}}
};

/* Kept in .data and explicitly reset inside app_init() because IPL does not
 * guarantee zeroed BSS for an apploader. */
static u32 load_step = 0u;

static u32 align32(u32 v) {
    return (v + 31u) & ~31u;
}

static void app_init(os_report_fn report) {
    (void)report;
    load_step = 0u;
}

static int app_main(void **dst, u32 *size, u32 *offset) {
    u32 idx = load_step;
    u32 shift = app_cfg.is_wii ? 2u : 0u;

    if (idx < app_cfg.sect_count) {
        u32 off = app_cfg.sects[idx].off;
        u32 addr = app_cfg.sects[idx].addr;
        u32 sz = align32(app_cfg.sects[idx].size);
        *dst = (void *)addr;
        *size = sz;
        *offset = off >> shift;
        load_step = idx + 1u;
        return 1;
    }

    if (idx == app_cfg.sect_count && app_cfg.fst_size != 0u) {
        u32 sz = align32(app_cfg.fst_size);
        /* Top of 24 MiB MEM1 (0x81800000), leaving 64 KiB headroom. */
        u32 fst_addr = (0x817F0000u - sz) & ~31u;
        *(volatile u32 *)0x80000034u = fst_addr; /* ArenaHi */
        *(volatile u32 *)0x80000038u = fst_addr; /* FSTLocation */
        *(volatile u32 *)0x8000003Cu = app_cfg.fst_size; /* FSTMaxLength */
        *dst = (void *)fst_addr;
        *size = sz;
        *offset = app_cfg.fst_off >> shift;
        load_step = idx + 1u;
        return 1;
    }

    return 0;
}

static void *app_close(void) {
    return (void *)app_cfg.entry;
}

void __attribute__((section(".text.entry")))
maco_apploader_entry(app_init_fn *init_out, app_main_fn *main_out, app_close_fn *close_out) {
    *init_out = app_init;
    *main_out = app_main;
    *close_out = app_close;
}
