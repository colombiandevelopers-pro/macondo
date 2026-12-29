/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
#include "superfx.h"

#if MACO_SNES_SUPERFX
#include <snes.h>
#include "game_snes_sfx.h"

/* Nintendo SuperFX 2 (GSU-2) register block ($3000-$303F). */
#define GSU_REG16(addr) (*(volatile u16 *)(addr))
#define GSU_REG8(addr)  (*(volatile u8 *)(addr))

#define GSU_R(n)   GSU_REG16(0x3000 + ((n) << 1))
#define GSU_SFR    GSU_REG16(0x3030)
#define GSU_PBR    GSU_REG8(0x3034)
#define GSU_ROMBR  GSU_REG8(0x3036)
#define GSU_CFGR   GSU_REG8(0x3037)
#define GSU_SCBR   GSU_REG8(0x3038)
#define GSU_CLSR   GSU_REG8(0x3039)
#define GSU_SCMR   GSU_REG8(0x303A)
#define GSU_RAMBR  GSU_REG8(0x303C)

/* SFR bits */
#define GSU_SFR_GO 0x0020

/* SCMR flags: RON/RAN grant GSU access to ROM/RAM buses. */
#define GSU_SCMR_RAN   0x08
#define GSU_SCMR_RON   0x10
#define GSU_SCMR_4BPP  0x01
#define GSU_SCMR_8BPP  0x03
#define GSU_SCMR_H192  0x04

/* GSU RAM base (LoROM bank $70:0000 - $71:FFFF, up to 128 KiB on GSU-2). */
#define GSU_RAM_PTR ((volatile u8 *)0x700000)
#define GSU_CODE_OFFSET 0x0000
#define GSU_FB_SCBR     0x01   /* Framebuffer starts at $70:0400 (1 KiB aligned) */

static u8 gsu_ready;
static volatile u8 gsu_busy;

static void gsu_wait_idle(void) {
    u16 guard = 0xFFFF;
    while ((GSU_SFR & GSU_SFR_GO) && --guard) {
    }
}

void maco_sfx_init(void) {
    u16 i;
    gsu_ready = 0;
    /* Stop any running GSU task and disable IRQ generation from GSU. */
    GSU_SFR = 0;
    GSU_CFGR = 0x80;    /* Mask GSU IRQ */
    GSU_CLSR = 0x01;    /* 21.47 MHz fast mode (SuperFX 2) */
    GSU_RAMBR = 0x00;   /* Bank $70 */
    GSU_SCBR = GSU_FB_SCBR;
    GSU_SCMR = GSU_SCMR_4BPP | GSU_SCMR_H192; /* CPU owns bus during upload */

    /* Copy assembled GSU-2 driver into GSU RAM for full-speed cached execution. */
    for (i = 0; i < (u16)MACO_GSU_CODE_SIZE; ++i) {
        GSU_RAM_PTR[GSU_CODE_OFFSET + i] = macondo_snes_gsu_code[i];
    }
    /* Sanity read-back check to confirm RAM / SuperFX 2 presence. */
    if (GSU_RAM_PTR[GSU_CODE_OFFSET] == macondo_snes_gsu_code[0]) {
        gsu_ready = 1;
    }
}

uint8_t maco_sfx_available(void) {
    return gsu_ready;
}

static void gsu_run(u16 entry_offset) {
    if (!gsu_ready) return;
    gsu_busy = 1;
    gsu_wait_idle();
    /* Hand only the RAM bus to GSU-2 (code & tables live in $70:xxxx).
       Keeping RON=0 lets the 65816 keep executing from ROM and servicing
       NMI/VBlank safely without a ROM-bus collision or hang. */
    GSU_SCMR = GSU_SCMR_4BPP | GSU_SCMR_H192 | GSU_SCMR_RAN;
    GSU_PBR = 0x70;
    GSU_R(15) = (u16)(GSU_CODE_OFFSET + entry_offset);
    gsu_wait_idle();
    /* Return RAM bus ownership to the 65816 CPU for DMA / game logic. */
    GSU_SCMR = GSU_SCMR_4BPP | GSU_SCMR_H192;
    gsu_busy = 0;
}

void maco_sfx_clear(uint16_t fill_word, uint16_t dest_offset, uint16_t word_count) {
    if (!gsu_ready || !word_count) return;
    GSU_R(0) = fill_word;
    GSU_R(3) = dest_offset;
    GSU_R(12) = word_count;
    gsu_run(MACO_GSU_ENTRY_CLEAR);
}

void maco_sfx_draw_vline(int16_t x, int16_t y, uint16_t height, uint8_t color) {
    if (!gsu_ready || !height) return;
    GSU_R(0) = color;
    GSU_R(1) = (u16)x;
    GSU_R(2) = (u16)y;
    GSU_R(12) = height;
    gsu_run(MACO_GSU_ENTRY_VLINE);
}

void maco_sfx_fill_rect(int16_t x, int16_t y, uint16_t w, uint16_t h, uint8_t color) {
    if (!gsu_ready || !w || !h) return;
    GSU_R(0) = color;
    GSU_R(1) = (u16)x;
    GSU_R(2) = (u16)y;
    GSU_R(3) = w;
    GSU_R(4) = h;
    gsu_run(MACO_GSU_ENTRY_RECT);
}

void maco_sfx_present_vram(uint16_t ram_offset, uint16_t vram_word_addr, uint16_t byte_count) {
    if (!gsu_ready || !byte_count) return;
    gsu_wait_idle();
    dmaCopyVram((u8 *)&GSU_RAM_PTR[ram_offset], vram_word_addr, byte_count);
}

/* -------------------------------------------------------------------------
 * Hardware-accelerated 32-column 2.5D raycaster executed on GSU-2 @ 21.47MHz
 * ------------------------------------------------------------------------- */
#define GSU_RC_MAP_ADDR      0x0200u
#define GSU_RC_PX_ADDR       0x0300u
#define GSU_RC_PY_ADDR       0x0302u
#define GSU_RC_ANG_ADDR      0x0304u
#define GSU_RC_TILEMAP_ADDR  0x0400u
#define GSU_RC_ZBUF_ADDR     0x0A00u
#define GSU_RC_SIN_ADDR      0x0B00u
#define GSU_RC_RAY_OFF_ADDR  0x0C00u
#define GSU_RC_RAY_COS_ADDR  0x0C20u
#define GSU_RC_HALFPX_ADDR   0x0D00u
#define GSU_RC_WALLATTR_ADDR 0x0D80u

static const int8_t rc_sin_q[65] = {
    0, 1, 2, 2, 3, 4, 5, 5, 6, 7, 8, 9, 9, 10, 11, 12,
    12, 13, 14, 14, 15, 16, 17, 17, 18, 18, 19, 20, 20, 21, 21, 22,
    23, 23, 24, 24, 25, 25, 26, 26, 26, 27, 27, 28, 28, 28, 29, 29,
    29, 30, 30, 30, 31, 31, 31, 31, 31, 32, 32, 32, 32, 32, 32, 32, 32
};

static const int8_t rc_ray_off[32] = {
    -23, -22, -20, -19, -17, -16, -14, -13, -11, -10, -8, -7, -5, -4, -2, -1,
      1,   2,   4,   5,   7,   8,  10,  11,  13,  14, 16, 17, 19, 20, 22, 23
};

static const uint8_t rc_ray_cos[32] = {
    216, 219, 226, 229, 234, 237, 241, 243, 247, 249, 251, 252, 254, 255, 255, 255,
    255, 255, 255, 254, 252, 251, 249, 247, 243, 241, 237, 234, 229, 226, 219, 216
};

static const uint16_t rc_wall_attr[8] = {
    0x0410, 0x0410, 0x0810, 0x0C10, 0x1010, 0x1410, 0x1018, 0x0410
};

static uint8_t rc_tables_ready;
static uint8_t rc_map_uploaded;

static void gsu_wr16(uint16_t off, uint16_t val) {
    GSU_RAM_PTR[off] = (uint8_t)(val & 0xFF);
    GSU_RAM_PTR[off + 1] = (uint8_t)(val >> 8);
}

void maco_sfx_rc_init(void) {
    uint16_t i;
    if (!gsu_ready) return;
    gsu_wait_idle();
    GSU_SCMR = GSU_SCMR_4BPP | GSU_SCMR_H192;
    for (i = 0; i < 64; i++) {
        GSU_RAM_PTR[GSU_RC_SIN_ADDR + i] = (uint8_t)rc_sin_q[i];
        GSU_RAM_PTR[GSU_RC_SIN_ADDR + 64 + i] = (uint8_t)rc_sin_q[64 - i];
        GSU_RAM_PTR[GSU_RC_SIN_ADDR + 128 + i] = (uint8_t)(-rc_sin_q[i]);
        GSU_RAM_PTR[GSU_RC_SIN_ADDR + 192 + i] = (uint8_t)(-rc_sin_q[64 - i]);
    }
    for (i = 0; i < 32; i++) {
        GSU_RAM_PTR[GSU_RC_RAY_OFF_ADDR + i] = (uint8_t)rc_ray_off[i];
        GSU_RAM_PTR[GSU_RC_RAY_COS_ADDR + i] = rc_ray_cos[i];
    }
    for (i = 0; i < 128; i++) {
        uint16_t h = (i < 4) ? 96u : (uint16_t)(1760u / i);
        if (h > 96u) h = 96u;
        if (h < 6u) h = 6u;
        GSU_RAM_PTR[GSU_RC_HALFPX_ADDR + i] = (uint8_t)h;
    }
    for (i = 0; i < 8; i++) {
        gsu_wr16((uint16_t)(GSU_RC_WALLATTR_ADDR + i * 2u), rc_wall_attr[i]);
    }
    rc_tables_ready = 1;
    rc_map_uploaded = 0;
}

void maco_sfx_rc_render(int16_t px_maco, int16_t py_maco, int16_t ang_deg,
                        const int16_t *map_cells, int16_t *zbuf_out) {
    uint16_t i;
    int16_t a = ang_deg % 360;
    uint16_t ang256, px256, py256;
    if (!gsu_ready) return;
    if (!rc_tables_ready) maco_sfx_rc_init();
    if (a < 0) a += 360;
    ang256 = (uint16_t)(((uint32_t)a * 256u) / 360u) & 255u;
    px256 = (uint16_t)(((int32_t)px_maco * 256L) / 100L);
    py256 = (uint16_t)(((int32_t)py_maco * 256L) / 100L);

    gsu_busy = 1;
    gsu_wait_idle();
    GSU_SCMR = GSU_SCMR_4BPP | GSU_SCMR_H192;
    if (!rc_map_uploaded) {
        for (i = 0; i < 256; i++) {
            GSU_RAM_PTR[GSU_RC_MAP_ADDR + i] = (uint8_t)(map_cells[i] & 0x07);
        }
        rc_map_uploaded = 1;
    } else {
        /* Keep unlocked gold vault door (cell 5*16+10 = 90) synced cheaply */
        GSU_RAM_PTR[GSU_RC_MAP_ADDR + 90] = (uint8_t)(map_cells[90] & 0x07);
    }
    gsu_wr16(GSU_RC_PX_ADDR, px256);
    gsu_wr16(GSU_RC_PY_ADDR, py256);
    gsu_wr16(GSU_RC_ANG_ADDR, ang256);

    gsu_run(MACO_GSU_ENTRY_RAYCAST);

    if (zbuf_out) {
        for (i = 0; i < 32; i++) {
            uint16_t lo = GSU_RAM_PTR[GSU_RC_ZBUF_ADDR + i * 2u];
            uint16_t hi = GSU_RAM_PTR[GSU_RC_ZBUF_ADDR + i * 2u + 1u];
            zbuf_out[i] = (int16_t)(lo | (hi << 8));
        }
    }
}

uint8_t *maco_sfx_rc_tilemap_ptr(void) {
    if (gsu_busy) return 0;
    return (uint8_t *)&GSU_RAM_PTR[GSU_RC_TILEMAP_ADDR];
}

#else

void maco_sfx_init(void) {}
uint8_t maco_sfx_available(void) { return 0; }
void maco_sfx_clear(uint16_t fill_word, uint16_t dest_offset, uint16_t word_count) {
    (void)fill_word; (void)dest_offset; (void)word_count;
}
void maco_sfx_draw_vline(int16_t x, int16_t y, uint16_t height, uint8_t color) {
    (void)x; (void)y; (void)height; (void)color;
}
void maco_sfx_fill_rect(int16_t x, int16_t y, uint16_t w, uint16_t h, uint8_t color) {
    (void)x; (void)y; (void)w; (void)h; (void)color;
}
void maco_sfx_present_vram(uint16_t ram_offset, uint16_t vram_word_addr, uint16_t byte_count) {
    (void)ram_offset; (void)vram_word_addr; (void)byte_count;
}
void maco_sfx_rc_init(void) {}
void maco_sfx_rc_render(int16_t px_maco, int16_t py_maco, int16_t ang_deg,
                        const int16_t *map_cells, int16_t *zbuf_out) {
    (void)px_maco; (void)py_maco; (void)ang_deg; (void)map_cells; (void)zbuf_out;
}
uint8_t *maco_sfx_rc_tilemap_ptr(void) { return 0; }

#endif
