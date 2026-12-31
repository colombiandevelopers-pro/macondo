/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PC-FX (NEC V810) backend. GPL-2.0.
 *
 * Software rendering into a 256x240 8-bit palettized framebuffer in main RAM,
 * uploaded each frame into KING BG0's 256-color linear bitmap (KRAM CG area,
 * 256x256 pixels).  The 3-3-2 RGB cube is converted to the Tetsu Y8U4V4
 * palette.  Tetsu is configured for 262 lines, 5 MHz dot clock (256x232/240
 * visible), KING BG0 shown, 7up/RAINBOW hidden.  Input uses the FX-PAD serial
 * latch on ports 0x00/0x40 and audio is handled by the SoundBox PSG driver. */
#include <stdint.h>
#include <stddef.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "../../hal/hal_gfx.h"
#include "maco_rt.h"
#include "game_console_font.h"

#define PCFX_W 256u
#define PCFX_H 240u
#define PCFX_Y_OFFSET 4u
#define PCFX_MAX_ROWS (PCFX_H - PCFX_Y_OFFSET)

#define FB_BYTES (PCFX_W * PCFX_H)
#define FB_HALFWORDS (FB_BYTES / 2u)

/* Port-mapped PC-FX hardware (mapped in the 0x80000000 I/O window). */
#define KING_DATA16 (*(volatile uint16_t *)0x80000604u)
#define KING_DATA16H (*(volatile uint16_t *)0x80000606u)
#define VCE_INDEX   (*(volatile uint16_t *)0x80000300u)
#define VCE_DATA    (*(volatile uint16_t *)0x80000304u)
#define PAD_CONTROL (*(volatile uint16_t *)0x80000000u)
#define PAD_STATUS  (*(volatile uint16_t *)0x80000000u)
#define PAD_DATA    (*(volatile uint16_t *)0x80000040u)

static uint8_t fb[FB_BYTES];
#ifdef MACONDO_HAS_VIDEO
#define PCFX_VID_W 160u
#define PCFX_VID_H 120u
static uint16_t pcfx_vid_buf[PCFX_VID_W * PCFX_VID_H];
#endif
static uint16_t frame_clock;
/* Two 256x256 8-bit bitmaps in KRAM page 0: CG address 0 and 32 (units of
 * 1024 halfwords).  The frame is uploaded into the hidden one and BG0 is
 * switched during VBlank, so the display never scans a half-written frame. */
#define KRAM_BUFFER_CG 32u
static uint8_t shown_buffer;

static inline void king_w16(unsigned reg, uint16_t value) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
    KING_DATA16 = value;
}

static inline void king_w32(unsigned reg, uint32_t value) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
    KING_DATA16 = (uint16_t)(value & 0xFFFFu);
    KING_DATA16H = (uint16_t)(value >> 16);
}

static inline void king_select(unsigned reg) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
}

static inline uint16_t king_r16(unsigned reg) {
    *(volatile uint16_t *)0x80000600u = (uint16_t)reg;
    return KING_DATA16;
}

#ifdef MACONDO_HAS_VIDEO
/* HuC6272 (KING) SCSI CD-ROM PIO streaming reader with dual 16-sector cache. */
#define KING_SCSI_DATA   0x00u
#define KING_SCSI_ICR    0x01u
#define KING_SCSI_MODE   0x02u
#define KING_SCSI_TCR    0x03u
#define KING_SCSI_STATUS 0x04u
#define KING_SCSI_BUSST  0x05u
#define KING_SCSI_INDATA 0x06u
#define KING_SCSI_DMA    0x07u

#define KICR_BUS  0x01u
#define KICR_ATN  0x02u
#define KICR_SEL  0x04u
#define KICR_ACK  0x10u
#define KICR_RST  0x80u

#define KST_SEL   0x02u
#define KST_IO    0x04u
#define KST_CD    0x08u
#define KST_MSG   0x10u
#define KST_REQ   0x20u
#define KST_BSY   0x40u
#define KST_RST   0x80u

#define PCFX_CD_SECTORS 16u
#define PCFX_CD_BYTES   (PCFX_CD_SECTORS * 2048u)

#define PCFX_MPA_MAX 16u
typedef struct {
    char name[16];
    uint32_t lba;
    uint32_t size;
} PcfxAssetEntry;

static uint8_t pcfx_cd_buf[2][PCFX_CD_BYTES];
static uint32_t pcfx_cd_base[2] = { 0xFFFFFFFFu, 0xFFFFFFFFu };
static uint32_t pcfx_cd_valid[2];
static uint8_t pcfx_disc_probed;
static uint32_t pcfx_video_lba;
static uint32_t pcfx_video_size;
static uint32_t pcfx_mpa_count;
static PcfxAssetEntry pcfx_mpa_entries[PCFX_MPA_MAX];
static uint32_t pcfx_active_lba;

static uint32_t pcfx_rd32le(const uint8_t *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) | ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static int pcfx_scsi_wait_req(uint16_t *st_out) {
    for (unsigned guard = 0; guard < 500000u; guard++) {
        uint16_t st = king_r16(KING_SCSI_STATUS);
        if (st & KST_REQ) { *st_out = st; return 1; }
        if (!(st & KST_BSY)) { *st_out = st; return 0; }
    }
    *st_out = king_r16(KING_SCSI_STATUS);
    return -1;
}

static int pcfx_scsi_read_sectors(uint32_t lba, uint32_t count, uint8_t *dst) {
    uint8_t cdb[10];
    uint32_t bytes = count * 2048u;
    uint32_t got = 0;
    unsigned cmd_idx = 0;
    uint8_t scsi_status = 0xFFu;
    uint16_t st;
    if (!count || !dst) return 0;
    cdb[0] = 0x28u; /* READ (10) */
    cdb[1] = 0x00u;
    cdb[2] = (uint8_t)(lba >> 24);
    cdb[3] = (uint8_t)(lba >> 16);
    cdb[4] = (uint8_t)(lba >> 8);
    cdb[5] = (uint8_t)lba;
    cdb[6] = 0x00u;
    cdb[7] = (uint8_t)(count >> 8);
    cdb[8] = (uint8_t)count;
    cdb[9] = 0x00u;

    /* Wait for bus free (or clear stale handshake). */
    king_w16(KING_SCSI_MODE, 0x00u);
    king_w16(KING_SCSI_ICR, 0x00u);
    king_w16(KING_SCSI_TCR, 0x00u);
    for (unsigned guard = 0; guard < 200000u; guard++) {
        if (!(king_r16(KING_SCSI_STATUS) & KST_BSY)) break;
    }

    /* Select target 0 (PC-FX CD-ROM drive). */
    king_w16(KING_SCSI_DATA, 0x01u);
    king_w16(KING_SCSI_ICR, KICR_BUS | KICR_SEL);
    st = 0;
    for (unsigned guard = 0; guard < 200000u; guard++) {
        st = king_r16(KING_SCSI_STATUS);
        if (st & KST_BSY) break;
    }
    king_w16(KING_SCSI_ICR, 0x00u);
    if (!(st & KST_BSY)) return 0;

    for (unsigned steps = 0; steps < bytes + 64u; steps++) {
        int r = pcfx_scsi_wait_req(&st);
        if (r == 0) break; /* bus free -> transaction complete */
        if (r < 0) {
            king_w16(KING_SCSI_ICR, 0x00u);
            return 0;
        }
        unsigned phase = (st >> 2) & 7u; /* bits 4..2 = MSG, C/D, I/O */
        king_w16(KING_SCSI_TCR, (uint16_t)phase);
        if (phase == 2u) { /* COMMAND */
            uint8_t outb = cmd_idx < 10u ? cdb[cmd_idx++] : 0u;
            king_w16(KING_SCSI_DATA, outb);
            king_w16(KING_SCSI_ICR, KICR_BUS);
            king_w16(KING_SCSI_ICR, KICR_BUS | KICR_ACK);
            for (unsigned g = 0; g < 50000u && (king_r16(KING_SCSI_STATUS) & KST_REQ); g++) { }
            king_w16(KING_SCSI_ICR, 0x00u);
        } else if (phase == 1u) { /* DATA IN */
            uint8_t b = (uint8_t)king_r16(KING_SCSI_DATA);
            if (got < bytes) dst[got++] = b;
            king_w16(KING_SCSI_ICR, KICR_ACK);
            for (unsigned g = 0; g < 50000u && (king_r16(KING_SCSI_STATUS) & KST_REQ); g++) { }
            king_w16(KING_SCSI_ICR, 0x00u);
        } else if (phase == 3u) { /* STATUS */
            scsi_status = (uint8_t)king_r16(KING_SCSI_DATA);
            king_w16(KING_SCSI_ICR, KICR_ACK);
            for (unsigned g = 0; g < 50000u && (king_r16(KING_SCSI_STATUS) & KST_REQ); g++) { }
            king_w16(KING_SCSI_ICR, 0x00u);
        } else if (phase == 7u) { /* MESSAGE IN */
            (void)king_r16(KING_SCSI_DATA);
            king_w16(KING_SCSI_ICR, KICR_ACK);
            for (unsigned g = 0; g < 50000u && (king_r16(KING_SCSI_STATUS) & KST_REQ); g++) { }
            king_w16(KING_SCSI_ICR, 0x00u);
        } else {
            king_w16(KING_SCSI_DATA, 0u);
            king_w16(KING_SCSI_ICR, KICR_BUS | KICR_ACK);
            for (unsigned g = 0; g < 50000u && (king_r16(KING_SCSI_STATUS) & KST_REQ); g++) { }
            king_w16(KING_SCSI_ICR, 0x00u);
        }
    }
    return scsi_status == 0u && got == bytes;
}

static void pcfx_probe_video(void) {
    if (pcfx_disc_probed) return;
    pcfx_disc_probed = 1u;
    if (!pcfx_scsi_read_sectors(1u, 1u, pcfx_cd_buf[0])) return;
    if (pcfx_cd_buf[0][0x80] == 'M' && pcfx_cd_buf[0][0x81] == 'V' &&
        pcfx_cd_buf[0][0x82] == 'D' && pcfx_cd_buf[0][0x83] == '1') {
        pcfx_video_lba = pcfx_rd32le(pcfx_cd_buf[0] + 0x84u);
        pcfx_video_size = pcfx_rd32le(pcfx_cd_buf[0] + 0x88u);
    }
    if (pcfx_cd_buf[0][0x90] == 'M' && pcfx_cd_buf[0][0x91] == 'P' &&
        pcfx_cd_buf[0][0x92] == 'A' && pcfx_cd_buf[0][0x93] == '1') {
        uint32_t count = pcfx_rd32le(pcfx_cd_buf[0] + 0x94u);
        if (count > PCFX_MPA_MAX) count = PCFX_MPA_MAX;
        for (uint32_t i = 0; i < count; i++) {
            const uint8_t *e = pcfx_cd_buf[0] + 0x98u + i * 28u;
            for (unsigned j = 0; j < 15u; j++) pcfx_mpa_entries[i].name[j] = (char)e[j];
            pcfx_mpa_entries[i].name[15] = '\0';
            pcfx_mpa_entries[i].lba = pcfx_rd32le(e + 16u);
            pcfx_mpa_entries[i].size = pcfx_rd32le(e + 20u);
        }
        pcfx_mpa_count = count;
    }
    pcfx_cd_base[0] = pcfx_cd_base[1] = 0xFFFFFFFFu;
    pcfx_cd_valid[0] = pcfx_cd_valid[1] = 0u;
}

static int pcfx_name_eq(const char *a, const char *b) {
    unsigned i = 0;
    while (a[i] && b[i]) {
        char ca = a[i], cb = b[i];
        if (ca >= 'a' && ca <= 'z') ca = (char)(ca - 32);
        if (cb >= 'a' && cb <= 'z') cb = (char)(cb - 32);
        if (ca != cb) return 0;
        i++;
    }
    return a[i] == '\0' && b[i] == '\0';
}

int macondo_pcfx_read_range(const char *name, unsigned offset, void *buffer, unsigned size) {
    uint8_t *dst = (uint8_t *)buffer;
    uint32_t file_lba = 0u, file_size = 0u;
    if (!dst) return 0;
    pcfx_probe_video();
    if (name && name[0]) {
        for (uint32_t i = 0; i < pcfx_mpa_count; i++) {
            if (pcfx_name_eq(pcfx_mpa_entries[i].name, name)) {
                file_lba = pcfx_mpa_entries[i].lba;
                file_size = pcfx_mpa_entries[i].size;
                break;
            }
        }
    }
    if (!file_lba && pcfx_video_lba && pcfx_video_size &&
        (!name || name[0] == 'V' || name[0] == 'v')) {
        file_lba = pcfx_video_lba;
        file_size = pcfx_video_size;
    }
    if (!file_lba || !file_size) return 0;
    if (offset > file_size || size > file_size - offset) return 0;
    if (size == 0u) return 1;
    if (pcfx_active_lba != file_lba) {
        pcfx_cd_base[0] = pcfx_cd_base[1] = 0xFFFFFFFFu;
        pcfx_cd_valid[0] = pcfx_cd_valid[1] = 0u;
        pcfx_active_lba = file_lba;
    }
    uint32_t total_lbas = file_lba + ((file_size + 2047u) / 2048u);
    while (size > 0u) {
        uint32_t lba = file_lba + (offset / 2048u);
        int slot = -1;
        for (int k = 0; k < 2; k++) {
            if (pcfx_cd_base[k] != 0xFFFFFFFFu &&
                lba >= pcfx_cd_base[k] &&
                lba < pcfx_cd_base[k] + (pcfx_cd_valid[k] / 2048u)) {
                slot = k;
                break;
            }
        }
        if (slot < 0) {
            uint32_t aligned = lba & ~(PCFX_CD_SECTORS - 1u);
            if (aligned < file_lba) aligned = file_lba;
            uint32_t d0 = (pcfx_cd_base[0] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > pcfx_cd_base[0] ? aligned - pcfx_cd_base[0] : pcfx_cd_base[0] - aligned);
            uint32_t d1 = (pcfx_cd_base[1] == 0xFFFFFFFFu) ? 0xFFFFFFFFu
                : (aligned > pcfx_cd_base[1] ? aligned - pcfx_cd_base[1] : pcfx_cd_base[1] - aligned);
            slot = (d0 >= d1) ? 0 : 1;
            uint32_t rem = total_lbas > aligned ? total_lbas - aligned : 0u;
            uint32_t want = rem < PCFX_CD_SECTORS ? rem : PCFX_CD_SECTORS;
            if (!want || !pcfx_scsi_read_sectors(aligned, want, pcfx_cd_buf[slot])) {
                pcfx_cd_base[slot] = 0xFFFFFFFFu;
                pcfx_cd_valid[slot] = 0u;
                return 0;
            }
            pcfx_cd_base[slot] = aligned;
            pcfx_cd_valid[slot] = want * 2048u;
        }
        uint32_t inner = (file_lba * 2048u + offset) - pcfx_cd_base[slot] * 2048u;
        uint32_t take = pcfx_cd_valid[slot] - inner;
        if (take > size) take = size;
        for (uint32_t i = 0; i < take; i++) dst[i] = pcfx_cd_buf[slot][inner + i];
        dst += take;
        offset += take;
        size -= take;
    }
    return 1;
}

extern uint8_t __bss_end[];
static uintptr_t pcfx_asset_cursor;

void *macondo_asset_alloc(unsigned size) {
    if (!size) return NULL;
    if (!pcfx_asset_cursor)
        pcfx_asset_cursor = ((uintptr_t)__bss_end + 15u) & ~(uintptr_t)15u;
    uintptr_t base = (pcfx_asset_cursor + 15u) & ~(uintptr_t)15u;
    uintptr_t end = base + (uintptr_t)size;
    if (end < base || end > 0x001E8000u) return NULL;
    pcfx_asset_cursor = end;
    return (void *)base;
}

int macondo_asset_read_file(const char *path, void *buffer, unsigned size) {
    return macondo_pcfx_read_range(path, 0u, buffer, size);
}
#endif

static inline void vce_w16(unsigned reg, uint16_t value) {
    VCE_INDEX = (uint16_t)reg;
    VCE_DATA = value;
}

static inline uint8_t rgb555_to_index(uint16_t p) {
    unsigned r = (p >> 11) & 31u;
    unsigned g = (p >> 6) & 31u;
    unsigned b = (p >> 1) & 31u;
    unsigned r3 = (r * 7u + 15u) / 31u;
    unsigned g3 = (g * 7u + 15u) / 31u;
    unsigned b2 = (b * 3u + 15u) / 31u;
    return (uint8_t)((r3 << 5) | (g3 << 2) | b2);
}

static uint16_t rgb8_to_y8u4v4(int r, int g, int b) {
    int y = (77 * r + 150 * g + 29 * b + 128) >> 8;
    int u = ((-43 * r - 85 * g + 128 * b + 128) >> 8) + 128;
    int v = ((128 * r - 107 * g - 21 * b + 128) >> 8) + 128;
    if (y < 0) y = 0; else if (y > 255) y = 255;
    if (u < 0) u = 0; else if (u > 255) u = 255;
    if (v < 0) v = 0; else if (v > 255) v = 255;
    int u4 = (u + 8) >> 4;
    int v4 = (v + 8) >> 4;
    if (u4 > 15) u4 = 15;
    if (v4 > 15) v4 = 15;
    return (uint16_t)((y << 8) | (u4 << 4) | v4);
}

static void build_palette_range(unsigned start, unsigned count) {
    VCE_INDEX = 1;
    VCE_DATA = (uint16_t)start;
    VCE_INDEX = 2; /* palette data port; auto-advances after each write */
    for (unsigned i = start; i < start + count && i < 256u; i++) {
        unsigned r3 = (i >> 5) & 7u;
        unsigned g3 = (i >> 2) & 7u;
        unsigned b2 = i & 3u;
        int r = (int)((r3 * 255u + 3u) / 7u);
        int g = (int)((g3 * 255u + 3u) / 7u);
        int b = (int)((b2 * 255u + 1u) / 3u);
        VCE_DATA = rgb8_to_y8u4v4(r, g, b);
    }
}

static void build_palette(void) {
    build_palette_range(0u, 256u);
}

#ifdef MACONDO_HAS_VIDEO
#define PCFX_VID_PAL_BASE 128u
#define PCFX_VID_PAL_MAX  127u
static void upload_video_palette(const uint16_t *pal, uint16_t count) {
    if (!pal || !count) return;
    if (count > PCFX_VID_PAL_MAX) count = PCFX_VID_PAL_MAX;
    VCE_INDEX = 1;
    VCE_DATA = (uint16_t)PCFX_VID_PAL_BASE;
    VCE_INDEX = 2;
    for (unsigned i = 0; i < count; i++) {
        uint16_t p = pal[i];
        unsigned r5 = (p >> 11) & 31u;
        unsigned g5 = (p >> 6) & 31u;
        unsigned b5 = (p >> 1) & 31u;
        int r = (int)((r5 << 3) | (r5 >> 2));
        int g = (int)((g5 << 3) | (g5 >> 2));
        int b = (int)((b5 << 3) | (b5 >> 2));
        VCE_DATA = rgb8_to_y8u4v4(r, g, b);
    }
}
#endif

static void upload_framebuffer(uint8_t buffer) {
    uint32_t base = (uint32_t)buffer * KRAM_BUFFER_CG * 1024u;
    king_w32(0x0C, base);                 /* KRAM read address */
    king_w32(0x0D, base | (1u << 18));    /* KRAM write address, increment 1 */
    king_select(0x0E);          /* data port */
    volatile uint16_t *dst = &KING_DATA16;
    for (unsigned i = 0; i < FB_HALFWORDS; i++) {
        unsigned p0 = fb[i * 2u];
        unsigned p1 = fb[i * 2u + 1u];
        *dst = (uint16_t)((p0 << 8) | p1);
    }
}

void pcfx_kram_write_halfwords(uint32_t kram_hw_addr, const uint16_t *src, unsigned count) {
    king_w32(0x0D, kram_hw_addr | (1u << 18));
    king_select(0x0E);
    volatile uint16_t *dst = &KING_DATA16;
    for (unsigned i = 0; i < count; i++) *dst = src[i];
}

void pcfx_king_write16(unsigned reg, uint16_t value) { king_w16(reg, value); }
void pcfx_king_write32(unsigned reg, uint32_t value) { king_w32(reg, value); }
uint16_t pcfx_king_read16(unsigned reg) { return king_r16(reg); }

static void video_hw_init(void) {
    /* Stop display while setting up and clear leftover BIOS VCE state. */
    vce_w16(0, 0);
    for (unsigned reg = 4; reg <= 0x15u; reg++) vce_w16(reg, 0);
    vce_w16(0xA, 0x00FF);
    vce_w16(0xB, 0x00FF);
    vce_w16(0xC, 0x00FF);
    vce_w16(4, 0); /* 7up BG palette offset */
    vce_w16(5, 0); /* KING palettes */
    vce_w16(6, 0);
    vce_w16(7, 0); /* RAINBOW palette */
    vce_w16(8, 0);
    vce_w16(9, 1); /* Tetsu priority: KING BG0 visible */
    build_palette();

    king_w32(0x0F, 0);          /* PageSetting: KING BG page 0 */
    king_w16(0x10, 0x0003);     /* BG0 = 256-color mode, BG1-3 disabled */
    king_w16(0x12, 0x0004);     /* KING BG0 priority = foremost */
    king_w16(0x20, 0);          /* BAT address 0 (unused in linear mode) */
    king_w16(0x21, 0);          /* CG address 0 (linear bitmap base) */
    king_w16(0x2C, 0x8888);     /* BG0 256x256 main and sub size */
    king_w16(0x30, 0);          /* X scroll */
    king_w16(0x31, 0);          /* Y scroll */

    /* Microprogram: 4 CG fetch entries for BG0 (bytes 0-3 of each 4-halfword
     * group), followed by NOPs. */
    king_w16(0x13, 0);
    king_w16(0x14, 0x0000);
    king_w16(0x14, 0x0001);
    king_w16(0x14, 0x0002);
    king_w16(0x14, 0x0003);
    for (unsigned i = 4; i < 16u; i++) king_w16(0x14, 0x0100);
    king_w16(0x15, 1);          /* enable microprogram */

    /* 262 lines, 5 MHz dot clock (256 pixels), 256-color BG depth, BG0 on. */
    vce_w16(0, 0x0441);
}

static void show_buffer(uint8_t buffer) {
    uint16_t cg = (uint16_t)(buffer * KRAM_BUFFER_CG);
    king_w16(0x21, cg);         /* BG0 main CG address */
    king_w16(0x23, cg);         /* BG0 sub CG address */
    shown_buffer = buffer;
}

/* VCE status (0x80000300): bits 13-5 are the raster counter; lines 22-261
 * are the active display, 262 and 0-21 are vertical blanking. */
static void wait_vblank(void) {
    unsigned timeout = 200000u;
    while (--timeout) {
        unsigned line = (VCE_INDEX >> 5) & 0x1FFu;
        if (line < 22u || line >= 262u) break;
    }
}

void console_video_init(void) {
    for (unsigned i = 0; i < FB_BYTES; i++) fb[i] = 0;
    video_hw_init();
    upload_framebuffer(0);
    upload_framebuffer(1);
    show_buffer(0);
    frame_clock = 0;
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    vce_w16(0, 0);
}

void console_video_begin(void) {
    /* Sky blue 3-3-2 index matching rgba(88, 176, 248): (2<<5)|(5<<2)|3 = 0x57. */
    for (unsigned i = 0; i < FB_BYTES / 4u; i++) ((uint32_t *)fb)[i] = 0x57575757u;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < PCFX_W) return;
    int s = scroll;
    int max_scroll = (int)image->width - (int)PCFX_W;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    unsigned stride = image->width;
    const uint16_t *src = image->pixels + s;
    unsigned rows = image->height < MACO_VIEW_H ? image->height : MACO_VIEW_H;
    for (unsigned row = 0; row < rows; row++) {
        unsigned fy = row + PCFX_Y_OFFSET;
        if (fy >= PCFX_H) break;
        const uint16_t *sp = src + (unsigned)((int)MACO_CAM_Y + (int)row) * stride;
        uint8_t *dst = fb + fy * PCFX_W;
        for (unsigned x = 0; x < PCFX_W; x++) {
            uint16_t p = sp[x];
            dst[x] = p ? rgb555_to_index(p) : 0;
        }
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int right = (int)x + (int)width > (int)PCFX_W ? (int)PCFX_W - x : (int)width;
    int top = y < 0 ? -y : 0;
    int bottom = (int)y + (int)height > (int)PCFX_H ? (int)PCFX_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    unsigned stride = image->width;
    const uint16_t *src = image->pixels;
    for (int dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1u - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        int fy = (int)y + dy + (int)PCFX_Y_OFFSET;
        if (fy < 0 || fy >= (int)PCFX_H) continue;
        uint8_t *drow = fb + (unsigned)fy * PCFX_W;
        if (flip == 0) {
            for (int dx = left; dx < right; dx++) {
                uint16_t p = srow[sx + (unsigned)dx];
                if (p) drow[x + dx] = rgb555_to_index(p);
            }
        } else {
            for (int dx = left; dx < right; dx++) {
                unsigned px = (flip & 1u) ? (unsigned)(width - 1u - dx) : (unsigned)dx;
                uint16_t p = srow[sx + px];
                if (p) drow[x + dx] = rgb555_to_index(p);
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < (int)PCFX_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        for (unsigned row = 0; row < 8u; row++) {
            int py = (int)y + (int)row + (int)PCFX_Y_OFFSET;
            if (py < 0 || py >= (int)PCFX_H) continue;
            unsigned bits = glyph[row];
            if (!bits) continue;
            uint8_t *drow = fb + (unsigned)py * PCFX_W;
            for (unsigned col = 0; col < 8u; col++) {
                int px = (int)x + (int)col;
                if (px < 0 || px >= (int)PCFX_W) continue;
                if (bits & (0x80u >> col)) drow[px] = 0xFFu; /* white */
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    (void)red; (void)green; (void)blue; (void)alpha;
}

static const int16_t pcfx_m7_sin_q12[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
    2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
    3849, 3873, 3896, 3917, 3937, 3956, 3974, 3989, 4005, 4019,
    4032, 4044, 4054, 4064, 4072, 4079, 4085, 4090, 4094, 4095,
    4096
};

static int32_t pcfx_m7_sin12(int32_t deg) {
    deg %= 360;
    if (deg < 0) deg += 360;
    if (deg <= 90)  return pcfx_m7_sin_q12[deg];
    if (deg <= 180) return pcfx_m7_sin_q12[180 - deg];
    if (deg <= 270) return -pcfx_m7_sin_q12[deg - 180];
    return -pcfx_m7_sin_q12[360 - deg];
}

static const ConsoleImage *m7_cached_floor;
static uint8_t m7_floor8[512u * 512u];
static uint16_t m7_inv_dz_q12[PCFX_H];
static uint8_t m7_inv_dz_ready;

static void m7_ensure_floor8(const ConsoleImage *floor_img) {
    if (m7_cached_floor == floor_img) return;
    m7_cached_floor = floor_img;
    uint32_t count = (uint32_t)floor_img->width * (uint32_t)floor_img->height;
    if (count > 512u * 512u) count = 512u * 512u;
    const uint16_t *src = floor_img->pixels;
    for (uint32_t i = 0; i < count; i++)
        m7_floor8[i] = rgb555_to_index(src[i]);
}

void console_video_mode7(const ConsoleImage *floor_img, const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    if (!floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height) return;
    int32_t fw = (int32_t)floor_img->width;
    int32_t fh = (int32_t)floor_img->height;
    int32_t horizon = (sky_sy > 0 && sky_sy < (int16_t)(PCFX_MAX_ROWS - 16u))
        ? (int32_t)sky_sy : (int32_t)(PCFX_MAX_ROWS * 7u / 20u);
    if (horizon < 16) horizon = 16;
    if (horizon > (int32_t)PCFX_MAX_ROWS - 16) horizon = (int32_t)PCFX_MAX_ROWS - 16;

    /* Fill top border rows with sky base color for clean alignment with sprites. */
    uint8_t top_sky = 0x57u;
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int32_t sw = (int32_t)sky_img->width;
        int32_t sh = (int32_t)sky_img->height;
        const uint16_t *sky_px = sky_img->pixels;
        top_sky = rgb555_to_index(sky_px[0]);
        for (uint32_t i = 0; i < (PCFX_Y_OFFSET * PCFX_W); i++) fb[i] = top_sky;
        int32_t base_tx = (int32_t)sky_scroll % sw;
        if (base_tx < 0) base_tx += sw;
        for (int32_t y = 0; y < horizon; y++) {
            int32_t row_y = (y * sh) / horizon;
            if (row_y >= sh) row_y = sh - 1;
            const uint16_t *srow = sky_px + (uint32_t)row_y * (uint32_t)sw;
            uint8_t *drow = fb + (uint32_t)(y + (int32_t)PCFX_Y_OFFSET) * PCFX_W;
            int32_t tx = base_tx;
            for (int32_t x = 0; x < (int32_t)PCFX_W; x++) {
                drow[x] = rgb555_to_index(srow[tx]);
                if (++tx >= sw) tx = 0;
            }
        }
    } else {
        uint32_t sky32 = (uint32_t)top_sky * 0x01010101u;
        uint32_t *d32 = (uint32_t *)(void *)fb;
        uint32_t rows = (uint32_t)(horizon + (int32_t)PCFX_Y_OFFSET);
        for (uint32_t i = 0; i < (rows * PCFX_W) / 4u; i++) d32[i] = sky32;
    }

    /* Fast 2x2 chunky Mode 7 perspective floor using cached 8-bit 3-3-2 texture. */
    m7_ensure_floor8(floor_img);
    if (!m7_inv_dz_ready) {
        for (uint32_t k = 1; k < PCFX_H; k++)
            m7_inv_dz_q12[k] = (uint16_t)(4096u / k);
        m7_inv_dz_ready = 1u;
    }
    uint8_t world_shift = (floor_img->native_tile <= 3u)
        ? (uint8_t)floor_img->native_tile : 0u;
    int32_t fx = pcfx_m7_sin12((int32_t)cam_a + 90); /* cos */
    int32_t fy = pcfx_m7_sin12((int32_t)cam_a);      /* sin */
    int32_t rx = -fy;
    int32_t ry = fx;
    int32_t scale_pct = zoom > 0 ? (int32_t)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    int32_t proj = ((4200 * 100) / scale_pct) >> world_shift;
    int32_t cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
    int32_t cy_q16 = ((int32_t)cam_y << 16) >> world_shift;
    uint8_t grass_px = m7_floor8[0] ? m7_floor8[0] : m7_floor8[((uint32_t)fw * (uint32_t)fh) >> 1];
    uint32_t grass32 = (uint32_t)grass_px * 0x01010101u;
    int is_512 = (fw == 512 && fh == 512);
    int32_t fy_start = horizon;
    int32_t fy_end = (int32_t)PCFX_MAX_ROWS;
    for (int32_t y = fy_start; y < fy_end; y += 2) {
        int32_t dz = (y - horizon) + 1;
        int32_t dist_q4 = (proj * (int32_t)m7_inv_dz_q12[dz]) >> 8;
        int32_t step_x = (rx * dist_q4) >> 7;
        int32_t step_y = (ry * dist_q4) >> 7;
        int32_t step_x2 = step_x << 1;
        int32_t step_y2 = step_y << 1;
        int32_t wx = cx_q16 + fx * dist_q4 - (step_x << 7);
        int32_t wy = cy_q16 + fy * dist_q4 - (step_y << 7);
        uint8_t *drow = fb + (uint32_t)(y + (int32_t)PCFX_Y_OFFSET) * PCFX_W;
        uint16_t *drow16 = (uint16_t *)(void *)drow;
        if (is_512) {
            int32_t wx_end = wx + step_x * (int32_t)(PCFX_W - 2u);
            int32_t wy_end = wy + step_y * (int32_t)(PCFX_W - 2u);
            int32_t tx0 = wx >> 16, ty0 = wy >> 16;
            int32_t tx1 = wx_end >> 16, ty1 = wy_end >> 16;
            if ((uint32_t)tx0 < 512u && (uint32_t)tx1 < 512u &&
                (uint32_t)ty0 < 512u && (uint32_t)ty1 < 512u) {
                for (uint32_t x = 0; x < (PCFX_W >> 1); x++) {
                    uint8_t px = m7_floor8[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                    drow16[x] = (uint16_t)(((uint16_t)px << 8) | px);
                    wx += step_x2;
                    wy += step_y2;
                }
            } else if ((tx0 < 0 && tx1 < 0) || (tx0 >= 512 && tx1 >= 512) ||
                       (ty0 < 0 && ty1 < 0) || (ty0 >= 512 && ty1 >= 512)) {
                uint32_t *d32 = (uint32_t *)(void *)drow;
                for (uint32_t x = 0; x < (PCFX_W >> 2); x++) d32[x] = grass32;
            } else {
                for (uint32_t x = 0; x < (PCFX_W >> 1); x++) {
                    int32_t tx = wx >> 16;
                    int32_t ty = wy >> 16;
                    uint8_t px = ((uint32_t)tx < 512u && (uint32_t)ty < 512u)
                        ? m7_floor8[((uint32_t)ty << 9) + (uint32_t)tx]
                        : grass_px;
                    drow16[x] = (uint16_t)(((uint16_t)px << 8) | px);
                    wx += step_x2;
                    wy += step_y2;
                }
            }
        } else {
            for (uint32_t x = 0; x < (PCFX_W >> 1); x++) {
                int32_t tx = wx >> 16;
                int32_t ty = wy >> 16;
                uint8_t px = ((uint32_t)tx < (uint32_t)fw && (uint32_t)ty < (uint32_t)fh)
                    ? m7_floor8[(uint32_t)ty * (uint32_t)fw + (uint32_t)tx]
                    : grass_px;
                drow16[x] = (uint16_t)(((uint16_t)px << 8) | px);
                wx += step_x2;
                wy += step_y2;
            }
        }
        if (y + 1 < fy_end) {
            const uint32_t *s32 = (const uint32_t *)(const void *)drow;
            uint32_t *n32 = (uint32_t *)(void *)(drow + PCFX_W);
            for (uint32_t x = 0; x < (PCFX_W >> 2); x++) n32[x] = s32[x];
        }
    }
}

static uint8_t vid_hud_uploaded;
#ifdef MACONDO_HAS_VIDEO
static uint32_t vid_last_frame_gen;
static uint32_t vid_last_pal_gen;
static uint8_t vid_pal_active;
#endif

void console_video_present(void) {
#ifdef MACONDO_HAS_VIDEO
    if (macondo_video_is_active()) {
        const uint8_t *vp = NULL;
        const uint16_t *vpal = NULL;
        uint16_t vw = 0, vh = 0, vpal_count = 0;
        uint32_t vgen = 0, pgen = 0;
        uint8_t hidden = (uint8_t)(shown_buffer ^ 1u);
        uint8_t indexed_ok = macondo_video_get_indexed_frame(
            &vp, &vw, &vh, &vpal, &vpal_count, &vgen, &pgen);
        if (indexed_ok && vw && vh && vw <= PCFX_W && vh <= PCFX_H &&
            vpal_count <= PCFX_VID_PAL_MAX) {
            unsigned x0 = (PCFX_W - vw) / 2u;
            unsigned y0 = (PCFX_H - vh) / 2u;
            if (vgen != vid_last_frame_gen || vid_hud_uploaded < 2u) {
                for (unsigned y = 0; y < vh; y++) {
                    const uint8_t *src = vp + (uint32_t)y * vw;
                    uint8_t *dst = fb + (y0 + y) * PCFX_W + x0;
                    for (unsigned x = 0; x < vw; x++)
                        dst[x] = (uint8_t)(PCFX_VID_PAL_BASE + src[x]);
                }
                if (vid_hud_uploaded < 2u) {
                    upload_framebuffer(hidden);
                    vid_hud_uploaded++;
                } else {
                    uint32_t base = (uint32_t)hidden * KRAM_BUFFER_CG * 1024u + (y0 * (PCFX_W / 2u));
                    king_w32(0x0D, base | (1u << 18));
                    king_select(0x0E);
                    volatile uint16_t *dst = &KING_DATA16;
                    const uint8_t *rowp = fb + y0 * PCFX_W;
                    for (unsigned i = 0; i < (vh * PCFX_W) / 2u; i++) {
                        unsigned p0 = rowp[i * 2u];
                        unsigned p1 = rowp[i * 2u + 1u];
                        *dst = (uint16_t)((p0 << 8) | p1);
                    }
                }
                vid_last_frame_gen = vgen;
                wait_vblank();
                if (!vid_pal_active || pgen != vid_last_pal_gen) {
                    upload_video_palette(vpal, vpal_count);
                    vid_last_pal_gen = pgen;
                    vid_pal_active = 1u;
                }
                show_buffer(hidden);
                frame_clock++;
                return;
            }
            wait_vblank();
            if (!vid_pal_active || pgen != vid_last_pal_gen) {
                upload_video_palette(vpal, vpal_count);
                vid_last_pal_gen = pgen;
                vid_pal_active = 1u;
            }
            frame_clock++;
            return;
        }
        unsigned x0 = (PCFX_W - PCFX_VID_W) / 2u;
        unsigned y0 = (PCFX_H - PCFX_VID_H) / 2u;
        for (unsigned y = 0; y < PCFX_VID_H; y++) {
            const uint16_t *src = pcfx_vid_buf + y * PCFX_VID_W;
            uint8_t *dst = fb + (y0 + y) * PCFX_W + x0;
            for (unsigned x = 0; x < PCFX_VID_W; x++) {
                uint16_t p = src[x];
                dst[x] = p ? rgb555_to_index(p) : 0;
            }
        }
        /* Upload full frame only twice to seed both KRAM buffers with HUD,
         * then upload only the 120 video rows for ~2x faster streaming. */
        if (vid_hud_uploaded < 2u) {
            upload_framebuffer(hidden);
            vid_hud_uploaded++;
        } else {
            uint32_t base = (uint32_t)hidden * KRAM_BUFFER_CG * 1024u + (y0 * (PCFX_W / 2u));
            king_w32(0x0D, base | (1u << 18));
            king_select(0x0E);
            volatile uint16_t *dst = &KING_DATA16;
            const uint8_t *rowp = fb + y0 * PCFX_W;
            for (unsigned i = 0; i < (PCFX_VID_H * PCFX_W) / 2u; i++) {
                unsigned p0 = rowp[i * 2u];
                unsigned p1 = rowp[i * 2u + 1u];
                *dst = (uint16_t)((p0 << 8) | p1);
            }
        }
        wait_vblank();
        show_buffer(hidden);
        frame_clock++;
        return;
    }
    if (vid_pal_active) {
        wait_vblank();
        build_palette_range(PCFX_VID_PAL_BASE, PCFX_VID_PAL_MAX);
        vid_pal_active = 0u;
    }
    vid_last_frame_gen = 0u;
    vid_last_pal_gen = 0u;
    vid_hud_uploaded = 0u;
#endif
    uint8_t hidden = (uint8_t)(shown_buffer ^ 1u);
    upload_framebuffer(hidden);
    wait_vblank();
    show_buffer(hidden);
    frame_clock++;
}

uint16_t console_input_poll_ex(void) {
    uint16_t pad = 0;
    /* Clear the trigger bit before setting it so the latch edge fires even if
     * the BIOS left the pad control register armed. */
    PAD_CONTROL = 0;
    PAD_CONTROL = 7;
    unsigned timeout = 20000u;
    while (!(PAD_STATUS & 0x8u) && --timeout) { }
    pad = PAD_DATA;
    PAD_CONTROL = 0;
    /* FX-PAD serial word (Mednafen/Beetle pcfx/input/gamepad.cpp; bits 28-31
     * hold the device ID 0xF):
     *   0=I, 1=II, 2=III, 3=IV, 4=V, 5=VI, 6=SELECT, 7=RUN,
     *   8=UP, 9=RIGHT, 10=DOWN, 11=LEFT, 12=MODE1, 14=MODE2.
     * Beetle maps RetroPad A->I, B->II, X->III, Y->IV, L->V, R->VI. */
    uint16_t keys = 0;
    if (pad & (1u << 8))  keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad & (1u << 10)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad & (1u << 11)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad & (1u << 9))  keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad & (1u << 0))  keys |= (uint16_t)(1u << HAL_KEY_FIRE);   /* I: jump */
    if (pad & (1u << 1))  keys |= (uint16_t)(1u << HAL_KEY_ESC);    /* II: run/fire */
    if (pad & (1u << 7))  keys |= (uint16_t)(1u << HAL_KEY_ENTER);  /* RUN */
    if (pad & (1u << 6))  keys |= (uint16_t)(1u << HAL_KEY_SELECT); /* SELECT */
    if (pad & (1u << 2))  keys |= (uint16_t)(1u << HAL_KEY_X);      /* III */
    if (pad & (1u << 3))  keys |= (uint16_t)(1u << HAL_KEY_Y);      /* IV */
    if (pad & (1u << 4))  keys |= (uint16_t)(1u << HAL_KEY_L);      /* V */
    if (pad & (1u << 5))  keys |= (uint16_t)(1u << HAL_KEY_R);      /* VI */
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 60u; }

ConsoleCanvas console_video_canvas(void) {
#ifdef MACONDO_HAS_VIDEO
    ConsoleCanvas canvas = {pcfx_vid_buf, PCFX_VID_W, PCFX_VID_H, PCFX_VID_W, CONSOLE_RGBA5551};
    return canvas;
#else
    ConsoleCanvas canvas = {0, 0, 0, 0, 0};
    return canvas;
#endif
}

int main(void) {
    maco_run();
    return 0;
}
