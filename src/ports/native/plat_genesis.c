/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* SGDK native event backend: selected Maco game, not the fixed platform demo.
 * GPL-2.0. Assets are preconverted; no P-code/VM is linked. */
#include <genesis.h>
#include "maco_rt.h"
#include "maco_assets.h"
#define TILE_BASE 16
#ifdef MACO_GEN_MODE7
#if defined(MACO_SCD_ASIC) && defined(MACO_GEN_SKY_TILE_W) && (MACO_GEN_SKY_TILE_W == 32)
#define MACO_SCD_H32 1
#endif
#if defined(MACO_GEN_SSF_MODE7) || defined(MACO_SCD_H32)
#define M7_TILES_W 32
#define M7_HORIZON_Y 80
#define M7_SKY_ROWS 10u
#define M7_COLS 32u
#else
#define M7_TILES_W 40
#define M7_HORIZON_Y 88
#define M7_SKY_ROWS 11u
#define M7_COLS 40u
#endif
#define M7_FLOOR_H (224 - M7_HORIZON_Y)
#ifndef MACO_GEN_SKY_TILE_W
#define MACO_GEN_SKY_TILE_W 40
#endif
#ifdef MACO_SCD_ASIC
#ifdef MACO_SCD_H32
#define M7_TILES_H 9
#define M7_LINES (M7_TILES_H * 4)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
/* Double-buffered H32 VRAM layout: 2x (144 tiles + 1 guard + 144 tiles) so
 * split 2-phase VBlank DMA (4,608 B + 4,608 B) stays 100% inside VBlank. */
#define SCD_BUF0_BASE (TILE_BASE + 65)
#define SCD_BUF1_BASE (SCD_BUF0_BASE + M7_TILE_COUNT + 2)
#define M7_TILE_BASE  SCD_BUF0_BASE
#define SKY_TILE_BASE (SCD_BUF1_BASE + M7_TILE_COUNT + 1)
#define SCD_PLANE_B_ADDR  0xA000u
#define SCD_PLANE_A0_ADDR 0xC000u
#define SCD_PLANE_A1_ADDR 0xE000u
#define SCD_SAT_ADDR      0xF800u
#define SCD_HSCROLL_ADDR  0xFC00u
#else
#define M7_TILES_H 17
#define M7_LINES (M7_TILES_H * 4)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
/* Leave 1 dummy guard tile before M7_TILE_BASE for Sega CD Word RAM DMA's 1-word pipeline lag. */
#define M7_TILE_BASE (TILE_BASE + 65)
#define SKY_TILE_BASE (M7_TILE_BASE + M7_TILE_COUNT)
#endif
#else
#ifdef MACO_GEN_SSF_MODE7
/* H32 (256x224) SEGA SSF Mode 7: 128x72 unique samples (288 tiles = 9,216 B)
 * rendered by 128 banked precompiled 68000 scanline kernels (Slot 6 @ 0x300000)
 * across 6 resident power-of-2 mipmaps (1024x1024..32x32 in Banks 1..5).
 * Split 2-phase VBlank DMA (R15=0x20): Phase A 4,096 B + Phase B 5,120 B. */
#define M7_TILES_H 9
#define M7_LINES (M7_TILES_H * 8)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
#define M7_FB_SIZE 9216u
#define M7_BUF0_BASE 80
#define M7_BUF1_BASE 368
#define M7_TILE_BASE M7_BUF0_BASE
#define SKY_TILE_BASE 656
#define M7_PHASE_A_LEN_LO 0x9380u
#define M7_PHASE_A_STRIDE 256u
#define M7_PHASE_B_OFF    4096u
#define M7_PHASE_B_TILES  128u
#define M7_PHASE_B_LEN_LO 0x93A0u
#define M7_PHASE_B_STRIDE 320u
#define M7_PLANE_B_ADDR   0xA000u
#define M7_PLANE_A0_ADDR  0xC000u
#define M7_PLANE_A1_ADDR  0xE000u
#define M7_SAT_ADDR       0xF800u
#define M7_HSCROLL_ADDR   0xFC00u
#elif defined(MACO_GEN_FAST_MODE7)
/* Fast compiled Genesis Mode 7: 160x64 unique samples (320 tiles = 10,240 B)
 * rendered by 64 precompiled 68000 scanline kernels across 4 cascading power-of-2
 * mipmaps (512x512..64x64). Double-buffered in BOTH WRAM and VRAM with split 2-phase
 * VBlank DMA (R15 = 0x20, 5,120 B + 5,120 B) + Plane A page flip (0xC000 <-> 0xE000). */
#define M7_TILES_H 8
#define M7_LINES (M7_TILES_H * 8)
#define M7_TILE_COUNT (M7_TILES_W * M7_TILES_H)
#define M7_FB_SIZE 10240u
#define M7_BUF0_BASE 80
#define M7_BUF1_BASE 400
#define M7_TILE_BASE M7_BUF0_BASE
#define SKY_TILE_BASE 720
#define M7_PHASE_A_LEN_LO 0x93A0u
#define M7_PHASE_A_STRIDE 320u
#define M7_PHASE_B_OFF    5120u
#define M7_PHASE_B_TILES  160u
#define M7_PHASE_B_LEN_LO 0x93A0u
#define M7_PHASE_B_STRIDE 320u
#define M7_PLANE_B_ADDR   0xA000u
#define M7_PLANE_A0_ADDR  0xC000u
#define M7_PLANE_A1_ADDR  0xE000u
#define M7_SAT_ADDR       0xF800u
#define M7_HSCROLL_ADDR   0xFC00u
#else
#error "Legacy 32-line Genesis Mode 7 has been removed; enable MACO_GEN_FAST_MODE7 or MACO_SCD_ASIC."
#endif
#endif
#define SPR_BASE (SKY_TILE_BASE + MACO_GEN_SKY_TILE_COUNT)
#ifdef MACO_SCD_ASIC
/* Mega-CD ASIC Word RAM buffers (must match payload_asic.ld & sp_loader_asic.asm). */
#define SCD_ASIC_IMG_BASE   ((const u32 *)0x208400u)
#define SCD_ASIC_TRACE_BASE ((int16_t *)0x20DA00u)
#ifdef MACO_SCD_H32
/* Precomputed round(38400 / (y + 2)) for H32 256x72 line-doubled floor (y=0..71 -> sy=80+2*y).
 * Matches sy = 76 + 4800 / fwd, sx = 128 + (lat * 128) / fwd exactly for any MACO_SCD_WORLD_SHIFT. */
static const uint16_t scd_m7_h32_inv_dy[72] = {
    19200, 12800,  9600,  7680,  6400,  5486,  4800,  4267,  3840,  3491,
     3200,  2954,  2743,  2560,  2400,  2259,  2133,  2021,  1920,  1829,
     1745,  1670,  1600,  1536,  1477,  1422,  1371,  1324,  1280,  1239,
     1200,  1164,  1129,  1097,  1067,  1038,  1011,   985,   960,   937,
      914,   893,   873,   853,   835,   817,   800,   784,   768,   753,
      738,   725,   711,   698,   686,   674,   662,   651,   640,   630,
      619,   610,   600,   591,   582,   573,   565,   557,   549,   541,
      533,   526
};
#else
/* Precomputed round(2100 * 4096 / ((y + 4) * 160)) = round(53760 / (y + 4)). */
static const uint16_t scd_m7_inv_dy[136] = {
    13440, 10752,  8960,  7680,  6720,  5973,  5376,  4887,  4480,  4135,
     3840,  3584,  3360,  3162,  2987,  2829,  2688,  2560,  2444,  2337,
     2240,  2150,  2068,  1991,  1920,  1854,  1792,  1734,  1680,  1629,
     1581,  1536,  1493,  1453,  1415,  1378,  1344,  1311,  1280,  1250,
     1222,  1195,  1169,  1144,  1120,  1097,  1075,  1054,  1034,  1014,
      996,   977,   960,   943,   927,   911,   896,   881,   867,   853,
      840,   827,   815,   802,   791,   779,   768,   757,   747,   736,
      726,   717,   707,   698,   689,   681,   672,   664,   656,   648,
      640,   632,   625,   618,   611,   604,   597,   591,   584,   578,
      572,   566,   560,   554,   549,   543,   538,   532,   527,   522,
      517,   512,   507,   502,   498,   493,   489,   484,   480,   476,
      472,   467,   463,   459,   456,   452,   448,   444,   441,   437,
      434,   430,   427,   423,   420,   417,   414,   410,   407,   404,
      401,   398,   395,   392,   390,   387
};
#endif
/* Tiny trampoline copied to Mega Drive Work RAM (0xFF2000) so Main-CPU can hand
 * Word RAM to Sub-CPU (DMNA=1), wait until Sub-CPU finishes ASIC rendering
 * (COMM_SUB_FLAG=='D' && RET==1), clear COMM_MAIN_FLAG, and return to 0x20E000. */
static const uint16_t scd_asic_stub_code[] = {
    /* 0: */ 0x13FC, 0x0037, 0x00A1, 0x200E, /* move.b #0x37, 0xA1200E (main='7') */
    /* 8: */ 0x0039, 0x0002, 0x00A1, 0x2003, /* ori.b  #0x02, 0xA12003 (DMNA=1)   */
    /* 16: */ 0x0C39, 0x0044, 0x00A1, 0x200F,/* .wait: cmpi.b #'D', 0xA1200F      */
    /* 24: */ 0x66F6,                        /* bne.s  .wait (-10)                */
    /* 26: */ 0x0839, 0x0000, 0x00A1, 0x2003,/* .ret:  btst   #0, 0xA12003 (RET)  */
    /* 34: */ 0x67F6,                        /* beq.s  .ret (-10)                 */
    /* 36: */ 0x4239, 0x00A1, 0x200E,        /* clr.b  0xA1200E (main=0)          */
    /* 42: */ 0x4E75                         /* rts                               */
};
static void scd_asic_kick_and_wait(void) {
    /* Wait for Sub-CPU ready (flag == 0). */
    while (*(volatile uint8_t *)0xA1200Fu != 0) {}
    void (*stub)(void) = (void (*)(void))0xFF2000u;
    stub();
}
#ifdef MACO_SCD_H32
static uint8_t scd_back_buf = 1;
#endif
#else
#ifdef MACO_GEN_FAST_MODE7
#ifdef MACO_GEN_SSF_MODE7
/* Patched post-link by tools/make_genesis_ssf_mode7.py with bank/slot LUTs. */
__attribute__((used, section(".rodata"))) const uint8_t m7_ssf_angle_bank[128] = { 6 };
__attribute__((used, section(".rodata"))) const uint8_t m7_ssf_angle_slot[128] = { 0 };
extern const uint8_t * const g_mip0_ptrs[];
extern const uint8_t * const g_mip1_ptrs[];
extern const uint8_t * const g_mip2_ptrs[];
extern const uint8_t * const g_mip3_ptrs[];
extern const uint8_t * const g_mip4_ptrs[];
extern const uint8_t * const g_mip5_ptrs[];
extern const int16_t m7_ssf_cos_q8[128];
extern const int16_t m7_ssf_sin_q8[128];
extern const int16_t m7_ssf_sy_lut[291];
extern const int16_t m7_ssf_inv_q8[291];
#else
extern const uint8_t mip0_data[];
extern const uint8_t mip1_data[];
extern const uint8_t mip2_data[];
extern const uint8_t mip3_data[];
const uint8_t *g_mip0_ptrs[MACO_M7_MIP0_H];
const uint8_t *g_mip1_ptrs[MACO_M7_MIP1_H];
const uint8_t *g_mip2_ptrs[MACO_M7_MIP2_H];
const uint8_t *g_mip3_ptrs[MACO_M7_MIP3_H];
#endif
extern void m7_render_frame_asm(uint16_t angle, int16_t cam_x, int16_t cam_y, uint8_t *fb);
extern void m7_dma_phase_asm(const uint16_t *jobs16);
extern void m7_hint_asm(void);
static uint8_t gen_m7_fb[2][M7_FB_SIZE] __attribute__((aligned(4)));
static uint16_t gen_m7_dma_jobs[2][2][2][16 * 5];
static uint8_t gen_m7_render_wbuf = 0;
static uint8_t gen_m7_dma_wbuf = 0;
static volatile uint8_t gen_m7_dma_ready = 0;
static volatile uint8_t gen_m7_next_wbuf = 0;
static volatile uint8_t gen_m7_dma_phase = 0;
/* Double-buffered VBlank-staged SAT / sky H-Scroll / dirty HUD buffers indexed
 * by wbuf (0/1). Updated in main loop with interrupts ENABLED and flushed strictly
 * in the exact VBlank that flips Plane A so sprites, sky, HUD and floor never
 * lead/lag each other by 1 VBlank and m7_hint_asm is never masked mid-scanline. */
#define M7_MAX_STAGED_SPR 48u
#define M7_MAX_HUD_QUEUE  64u
static uint16_t gen_m7_sat_buf[2][M7_MAX_STAGED_SPR * 4u];
static volatile uint8_t gen_m7_sat_cnt[2];
static int16_t gen_m7_sky_hs[2][11];
static uint16_t gen_m7_hud_addr[2][M7_MAX_HUD_QUEUE];
static uint16_t gen_m7_hud_val[2][M7_MAX_HUD_QUEUE];
static volatile uint8_t gen_m7_hud_cnt[2];
static volatile uint8_t gen_m7_gfx_dirty[2];
static volatile uint8_t gen_m7_sky_is_m7[2] = { 1, 1 };
static volatile int16_t gen_m7_sky_flat_sx[2];
static uint16_t gen_m7_fade_pal[64];
static volatile uint8_t gen_m7_pal_dirty = 0;
static uint16_t gen_m7_a_idx = 0;
static uint8_t gen_m7_a_idx_init = 0;
static volatile uint8_t gen_m7_vbl_cnt = 0;
static uint8_t gen_m7_prev_vbl = 0;
static int16_t gen_m7_vbl_dt = 2;
static int16_t gen_m7_cam_subx = 0;
static int16_t gen_m7_cam_suby = 0;
__attribute__((used)) volatile int16_t gen_m7_vs_cur;
__attribute__((used)) volatile uint8_t gen_m7_hint_armed;
__attribute__((used)) volatile uint8_t gen_m7_sub;
__attribute__((used)) volatile uint8_t gen_m7_shown_buf;
static uint8_t gen_m7_back_buf = 1;
static void gen_m7_build_dma_jobs(uint16_t *dst, const uint8_t *wram_base, uint16_t vram_base,
                                  uint16_t len_lo, uint16_t stride) {
    for (uint16_t i = 0; i < 16u; ++i) {
        uint32_t src_w = ((uint32_t)(wram_base + i * stride)) >> 1;
        uint16_t vaddr = (uint16_t)(vram_base + i * 2u);
        dst[i * 5 + 0] = len_lo;
        dst[i * 5 + 1] = (uint16_t)(0x9500u | (src_w & 0xFFu));
        dst[i * 5 + 2] = (uint16_t)(0x9600u | ((src_w >> 8) & 0xFFu));
        dst[i * 5 + 3] = (uint16_t)(0x4000u | (vaddr & 0x3FFFu));
        dst[i * 5 + 4] = (uint16_t)(0x0080u | ((vaddr >> 14) & 3u));
    }
}
static inline void gen_m7_write_plane_xy(uint16_t plane_addr, uint16_t x, uint16_t y, uint16_t attr) {
    uint16_t addr = (uint16_t)(plane_addr + ((y * 64u + x) << 1));
    *(volatile uint32_t *)0xC00004u = ((uint32_t)(0x4000u | (addr & 0x3FFFu)) << 16) | (uint32_t)((addr >> 14) & 3u);
    *(volatile uint16_t *)0xC00000u = attr;
}
#endif
#endif
static uint8_t gen_m7_wt[80], gen_m7_ht[80];
static int16_t gen_m7_mode = 7;
static int16_t gen_m7_sky_sx, gen_m7_sky_sy = 84;
static int16_t gen_m7_cam_x = 128, gen_m7_cam_y = 128, gen_m7_cam_a = 0, gen_m7_zoom = 100;
static uint8_t gen_m7_frame;
#ifndef MACO_GEN_SSF_MODE7
static const int16_t gen_sin91[91] = {
       0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
     711,  782,  852,  921,  991, 1060, 1129, 1198, 1266, 1334,
    1401, 1468, 1534, 1600, 1666, 1731, 1796, 1860, 1923, 1986,
    2048, 2110, 2171, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
    2633, 2687, 2741, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
    3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
    3547, 3582, 3617, 3650, 3681, 3712, 3741, 3770, 3797, 3823,
    3848, 3872, 3894, 3916, 3936, 3955, 3973, 3989, 4005, 4019,
    4032, 4044, 4054, 4064, 4072, 4079, 4085, 4090, 4094, 4095,
    4096
};
static int16_t gen_sin_q8(int16_t deg) {
    int d = deg % 360;
    if (d < 0) d += 360;
    if (d <= 90) return (int16_t)(gen_sin91[d] >> 4);
    if (d <= 180) return (int16_t)(gen_sin91[180 - d] >> 4);
    if (d <= 270) return (int16_t)(-(gen_sin91[d - 180] >> 4));
    return (int16_t)(-(gen_sin91[360 - d] >> 4));
}
static int16_t gen_cos_q8(int16_t deg) { return gen_sin_q8((int16_t)(deg + 90)); }
#endif
#ifdef MACO_GEN_FAST_MODE7
static uint16_t gen_m7_compute_a_idx(int16_t cam_a) {
    int32_t deg = cam_a % 360;
    if (deg < 0) deg += 360;
#ifdef MACO_GEN_SSF_MODE7
    /* Hysteresis band (+-1.875 deg instead of +-1.406 deg) stops single-step
     * kernel oscillation when steering nearly straight. */
    if (gen_m7_a_idx_init) {
        int32_t diff = deg * 128 - (int32_t)gen_m7_a_idx * 360;
        while (diff > 23040) diff -= 46080;
        while (diff < -23040) diff += 46080;
        if (diff >= -240 && diff <= 240) return gen_m7_a_idx;
    }
    gen_m7_a_idx_init = 1;
    return (uint16_t)(((deg * 128 + 180) / 360) & 127);
#else
    return (uint16_t)(((deg * 64 + 180) / 360) & 63);
#endif
}
static void gen_m7_stage_sky_parallax(uint8_t wb, uint16_t a_idx, int16_t cam_a) {
#ifdef MACO_GEN_SSF_MODE7
    /* Exact integer-period parallax locked to the 128-step floor kernel so the
     * 256px sky wraps with ZERO jump across heading 0/360:
     *   rows 0..6 (clouds/sun/peaks): 128 * 2 = 256 px/rev (1x period)
     *   rows 7..9 (coastal hills/bay): 128 * 4 = 512 px/rev (2x period) */
    (void)cam_a;
    int16_t far = (int16_t)(-(int16_t)(a_idx << 1));
    int16_t near = (int16_t)(-(int16_t)(a_idx << 2));
    for (uint16_t row = 0; row < M7_SKY_ROWS; ++row) {
        gen_m7_sky_hs[wb][row] = (row < 7u) ? far : near;
    }
#else
    (void)a_idx;
    int16_t base = (int16_t)(-((cam_a * 10) / 7));
    for (uint16_t row = 0; row < 11u; ++row) {
        if (row < 9u)       gen_m7_sky_hs[wb][row] = (int16_t)(base >> 2); /* sky, sun & entire mountain silhouette intact! */
        else if (row == 9u) gen_m7_sky_hs[wb][row] = (int16_t)(base >> 1); /* near green coastal ridge */
        else                gen_m7_sky_hs[wb][row] = base;                 /* ocean shimmer horizon */
    }
#endif
    gen_m7_sky_is_m7[wb] = 1u;
}
static uint16_t gen_m7_read_pad_fast(volatile uint8_t *port, volatile uint8_t *ctrl) {
    *ctrl = 0x40u;
    *port = 0x40u;
    __asm__ volatile("nop\n\tnop\n\tnop\n\tnop");
    uint8_t hi = *port;
    *port = 0x00u;
    __asm__ volatile("nop\n\tnop\n\tnop\n\tnop");
    uint8_t lo = *port;
    uint16_t b = 0;
    if (!(hi & 0x01u)) b |= BUTTON_UP;
    if (!(hi & 0x02u)) b |= BUTTON_DOWN;
    if (!(hi & 0x04u)) b |= BUTTON_LEFT;
    if (!(hi & 0x08u)) b |= BUTTON_RIGHT;
    if (!(hi & 0x10u)) b |= BUTTON_B;
    if (!(hi & 0x20u)) b |= BUTTON_C;
    if (!(lo & 0x10u)) b |= BUTTON_A;
    if (!(lo & 0x20u)) b |= BUTTON_START;
    return b;
}
static inline void gen_m7_push_sat(uint8_t wb, uint8_t s, int16_t x, int16_t y, uint8_t wt, uint8_t ht, uint16_t attr, uint8_t link) {
    uint16_t *p = &gen_m7_sat_buf[wb][(uint16_t)s * 4u];
    p[0] = (uint16_t)(y + 128);
    p[1] = (uint16_t)((((uint16_t)(wt - 1u) << 2) | (uint16_t)(ht - 1u)) << 8) | (uint16_t)link;
    p[2] = attr;
    p[3] = (uint16_t)(x + 128);
}
#ifndef MACO_GEN_SSF_MODE7
/* Scenic roadside palm coordinates matched to the 512x512 circuit geometry (non-SSF only). */
static const int16_t gen_m7_palm_x[16] = {
    125, 222, 315, 425, 468, 456, 405, 305,
    208, 128,  44,  38,  52, 200, 292, 355
};
static const int16_t gen_m7_palm_y[16] = {
    468, 470, 458, 412, 315, 195,  92,  46,
     62,  48, 138, 250, 385, 345, 340, 275
};
static void gen_m7_emit_palms(uint8_t wb, uint8_t *slot_out) {
#if MACO_SPRITE_ID_MAX >= 30
    uint8_t sl_l = maco_sprite_slot[29];
    uint8_t sl_s = maco_sprite_slot[30];
    if (sl_l == 255 || sl_s == 255) return;
    uint16_t base_l = (uint16_t)(SPR_BASE + maco_sprite_base[sl_l]);
    uint16_t base_s = (uint16_t)(SPR_BASE + maco_sprite_base[sl_s]);
    int16_t fx_q8 = gen_cos_q8(gen_m7_cam_a);
    int16_t fy_q8 = gen_sin_q8(gen_m7_cam_a);
    for (uint8_t i = 0; i < 16u && *slot_out < M7_MAX_STAGED_SPR; ++i) {
        int16_t dx = (int16_t)(gen_m7_palm_x[i] - gen_m7_cam_x);
        int16_t dy = (int16_t)(gen_m7_palm_y[i] - gen_m7_cam_y);
        int16_t adx = dx < 0 ? (int16_t)-dx : dx;
        int16_t ady = dy < 0 ? (int16_t)-dy : dy;
        if ((adx + ady) > 290) continue;
        int32_t m1, m2;
        __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fx_q8), "0"((int32_t)dx));
        __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fy_q8), "0"((int32_t)dy));
        int16_t fwd = (int16_t)((m1 + m2) >> 8);
        if (fwd < 30 || fwd > 240) continue;
        __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fy_q8), "0"((int32_t)(-dx)));
        __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fx_q8), "0"((int32_t)dy));
        int16_t lat = (int16_t)((m1 + m2) >> 8);
        int16_t sy = (int16_t)(84 + (4200 / fwd));
        if (sy < 86 || sy > 236) continue;
        int32_t lm;
        __asm__("muls.w %1, %0" : "=d"(lm) : "d"((int16_t)160), "0"((int32_t)lat));
        __asm__("divs.w %1, %0" : "=d"(lm) : "d"(fwd), "0"(lm));
        int16_t sx = (int16_t)(160 + (int16_t)lm);
        if (sx < -28 || sx > 348) continue;
        uint8_t s = (*slot_out)++;
        if (fwd < 105) {
            gen_m7_push_sat(wb, s, (int16_t)(sx - 16), (int16_t)(sy - 30), 4, 4,
                            TILE_ATTR_FULL(PAL1, 0, 0, 0, base_l), (uint8_t)(s + 1u));
        } else {
            gen_m7_push_sat(wb, s, (int16_t)(sx - 8), (int16_t)(sy - 15), 2, 2,
                            TILE_ATTR_FULL(PAL1, 0, 0, 0, base_s), (uint8_t)(s + 1u));
        }
    }
#else
    (void)wb; (void)slot_out;
#endif
}
#endif
#endif
#ifdef MACO_GEN_FAST_MODE7
#ifdef MACO_PICO
/* Sega Pico (PicoDrive) crashes on any Level-4 H-Int, so we stretch the
 * 64-line Mode 7 floor 2x vertically (128px: y=88..215) directly into VRAM
 * tiles 80..719 via VDP R15=0x20 hardware DMA (zero H-Int, zero extra WRAM!). */
static void gen_m7_pico_dma_phase(const uint8_t *fb, uint8_t phase) {
    volatile uint16_t *ctrl = (volatile uint16_t *)0xC00004u;
    volatile uint32_t *ctrl32 = (volatile uint32_t *)0xC00004u;
    const uint8_t *src_base = fb + (uint32_t)phase * 5120u;
    *ctrl = 0x8F20u;                /* R15 = 32-byte column-major auto-inc */
    *ctrl32 = 0x9400977Fu;          /* DMA len_hi=0x00, src_hi=0x7F (WRAM) */
    for (uint16_t ty_l = 0; ty_l < 4u; ++ty_l) {
        uint16_t out_ty_base = (uint16_t)((phase * 4u + ty_l) * 2u);
        for (uint16_t r = 0; r < 8u; ++r) {
            uint16_t out_ty = (uint16_t)(out_ty_base + (r >> 2));
            uint16_t out_r = (uint16_t)((r & 3u) << 1);
            uint16_t vbase = (uint16_t)((M7_BUF0_BASE + out_ty * 40u) * 32u);
            for (uint16_t h = 0; h < 2u; ++h) {
                uint32_t src_w = ((uint32_t)(src_base + (r * 2u + h) * 320u + ty_l * 80u)) >> 1;
                uint16_t r93_hi = 0x9328u; /* 40 words = 80 B = 40 cols x 2 B */
                uint16_t r95 = (uint16_t)(0x9500u | (src_w & 0xFFu));
                uint16_t r96 = (uint16_t)(0x9600u | ((src_w >> 8) & 0xFFu));
                uint16_t va0 = (uint16_t)(vbase + (out_r * 2u + h) * 2u);
                uint16_t va1 = (uint16_t)(va0 + 4u);
                volatile uint16_t t0 = (uint16_t)(0x0080u | ((va0 >> 14) & 3u));
                *ctrl = r93_hi; *ctrl = r95; *ctrl = r96;
                *ctrl = (uint16_t)(0x4000u | (va0 & 0x3FFFu));
                *ctrl = t0;
                volatile uint16_t t1 = (uint16_t)(0x0080u | ((va1 >> 14) & 3u));
                *ctrl = r93_hi; *ctrl = r95; *ctrl = r96;
                *ctrl = (uint16_t)(0x4000u | (va1 & 0x3FFFu));
                *ctrl = t1;
            }
        }
    }
    *ctrl = 0x8F02u;
}
#endif
static void gen_m7_fast_vint(void) {
    volatile uint16_t *ctrl = (volatile uint16_t *)0xC00004u;
    volatile uint32_t *ctrl32 = (volatile uint32_t *)0xC00004u;
    volatile uint16_t *data = (volatile uint16_t *)0xC00000u;
    gen_m7_vbl_cnt++;
    if (gen_m7_mode == 7) {
        uint8_t flipped = 0u;
        uint8_t flip_wb = gen_m7_dma_wbuf;
        gen_m7_hint_armed = 0;
        gen_m7_sub = 0;
        gen_m7_vs_cur = 0;
        *ctrl32 = 0x40000010u; /* VSRAM addr 0 = 0 (HUD/sky) */
        *data = 0;
#ifdef MACO_GEN_SSF_MODE7
        *ctrl = 0x8A26u; /* R10 = 38 (skip H32 sky rows 0..79) */
#else
        *ctrl = 0x8A2Au; /* R10 = 42 (skip sky H-Ints) */
#endif
        if (gen_m7_dma_phase == 1u) {
#ifdef MACO_PICO
            gen_m7_pico_dma_phase(gen_m7_fb[gen_m7_dma_wbuf], 0u);
#else
            m7_dma_phase_asm(gen_m7_dma_jobs[gen_m7_back_buf][gen_m7_dma_wbuf][0]);
#endif
            gen_m7_dma_phase = 2u;
        } else if (gen_m7_dma_phase == 2u) {
#ifdef MACO_PICO
            gen_m7_pico_dma_phase(gen_m7_fb[gen_m7_dma_wbuf], 1u);
#else
            m7_dma_phase_asm(gen_m7_dma_jobs[gen_m7_back_buf][gen_m7_dma_wbuf][1]);
            gen_m7_shown_buf = gen_m7_back_buf;
            gen_m7_back_buf ^= 1u;
            *ctrl = gen_m7_shown_buf ? 0x8238u : 0x8230u; /* Plane A flip 0xC000<->0xE000 */
#endif
            flipped = 1u;
            gen_m7_frame++;
            if (gen_m7_dma_ready) {
                gen_m7_dma_wbuf = gen_m7_next_wbuf;
                gen_m7_dma_ready = 0u;
                gen_m7_dma_phase = 1u;
            } else {
                gen_m7_dma_phase = 0u;
            }
        } else if (gen_m7_dma_ready) {
            gen_m7_dma_wbuf = gen_m7_next_wbuf;
            gen_m7_dma_ready = 0u;
#ifdef MACO_PICO
            gen_m7_pico_dma_phase(gen_m7_fb[gen_m7_dma_wbuf], 0u);
#else
            m7_dma_phase_asm(gen_m7_dma_jobs[gen_m7_back_buf][gen_m7_dma_wbuf][0]);
#endif
            gen_m7_dma_phase = 2u;
        }
        /* Flush staged SAT, parallax sky H-Scroll, and dirty HUD strictly in the
         * SAME VBlank that flips Plane A so sprites/sky/HUD stay locked to the floor. */
        if (flipped && gen_m7_gfx_dirty[flip_wb]) {
            uint16_t nwords = (uint16_t)gen_m7_sat_cnt[flip_wb] * 4u;
            *ctrl = 0x8F02u;
            *ctrl32 = ((uint32_t)(0x4000u | (M7_SAT_ADDR & 0x3FFFu)) << 16) |
                      (uint32_t)((M7_SAT_ADDR >> 14) & 3u);
            if (nwords) {
                const uint16_t *sp = gen_m7_sat_buf[flip_wb];
                for (uint16_t i = 0; i < nwords; ++i) *data = sp[i];
            } else {
                *data = 0; *data = 0; *data = 0; *data = 0;
            }
            /* BG_A H-Scroll = 0 (first word at HSCROLL_ADDR) */
            *ctrl32 = ((uint32_t)(0x4000u | (M7_HSCROLL_ADDR & 0x3FFFu)) << 16) |
                      (uint32_t)((M7_HSCROLL_ADDR >> 14) & 3u);
            *data = 0;
            /* BG_B parallax H-Scroll (M7_SKY_ROWS tile rows, R15 = 0x20) */
            *ctrl = 0x8F20u;
            *ctrl32 = ((uint32_t)(0x4000u | ((M7_HSCROLL_ADDR + 2u) & 0x3FFFu)) << 16) |
                      (uint32_t)(((M7_HSCROLL_ADDR + 2u) >> 14) & 3u);
            if (gen_m7_sky_is_m7[flip_wb]) {
                for (uint16_t row = 0; row < M7_SKY_ROWS; ++row) *data = (uint16_t)gen_m7_sky_hs[flip_wb][row];
            } else {
                int16_t s = gen_m7_sky_flat_sx[flip_wb];
                for (uint16_t row = 0; row < M7_SKY_ROWS; ++row) *data = (uint16_t)s;
            }
            *ctrl = 0x8F02u;
            /* Mirror dirty HUD cells to BOTH Plane A nametables (0xC000 & 0xE000) */
            uint8_t hc = gen_m7_hud_cnt[flip_wb];
            for (uint8_t i = 0; i < hc; ++i) {
                uint16_t off = gen_m7_hud_addr[flip_wb][i];
                uint16_t val = gen_m7_hud_val[flip_wb][i];
                uint16_t a0 = (uint16_t)(M7_PLANE_A0_ADDR + off);
                uint16_t a1 = (uint16_t)(M7_PLANE_A1_ADDR + off);
                *ctrl32 = ((uint32_t)(0x4000u | (a0 & 0x3FFFu)) << 16) | (uint32_t)((a0 >> 14) & 3u);
                *data = val;
                *ctrl32 = ((uint32_t)(0x4000u | (a1 & 0x3FFFu)) << 16) | (uint32_t)((a1 >> 14) & 3u);
                *data = val;
            }
            gen_m7_hud_cnt[flip_wb] = 0;
            gen_m7_gfx_dirty[flip_wb] = 0;
        }
        if (gen_m7_pal_dirty) {
            *ctrl = 0x8F02u;
            *ctrl32 = 0xC0000000u; /* CRAM write address 0 */
            for (uint16_t i = 0; i < 64u; ++i) *data = gen_m7_fade_pal[i];
            gen_m7_pal_dirty = 0;
        }
    } else {
        *ctrl = 0x8AFFu;
        if (gen_m7_gfx_dirty[0]) {
            uint16_t nwords = (uint16_t)gen_m7_sat_cnt[0] * 4u;
            *ctrl = 0x8F02u;
            *ctrl32 = ((uint32_t)(0x4000u | (M7_SAT_ADDR & 0x3FFFu)) << 16) |
                      (uint32_t)((M7_SAT_ADDR >> 14) & 3u);
            if (nwords) {
                for (uint16_t i = 0; i < nwords; ++i) *data = gen_m7_sat_buf[0][i];
            } else {
                *data = 0; *data = 0; *data = 0; *data = 0;
            }
            *ctrl = 0x8F20u;
            *ctrl32 = ((uint32_t)(0x4000u | ((M7_HSCROLL_ADDR + 2u) & 0x3FFFu)) << 16) |
                      (uint32_t)(((M7_HSCROLL_ADDR + 2u) >> 14) & 3u);
            int16_t s = gen_m7_sky_flat_sx[0];
            for (uint16_t row = 0; row < M7_SKY_ROWS; ++row) *data = (uint16_t)s;
            *ctrl = 0x8F02u;
            uint8_t hc = gen_m7_hud_cnt[0];
            for (uint8_t i = 0; i < hc; ++i) {
                uint16_t off = gen_m7_hud_addr[0][i];
                uint16_t val = gen_m7_hud_val[0][i];
                uint16_t a0 = (uint16_t)(M7_PLANE_A0_ADDR + off);
                uint16_t a1 = (uint16_t)(M7_PLANE_A1_ADDR + off);
                *ctrl32 = ((uint32_t)(0x4000u | (a0 & 0x3FFFu)) << 16) | (uint32_t)((a0 >> 14) & 3u);
                *data = val;
                *ctrl32 = ((uint32_t)(0x4000u | (a1 & 0x3FFFu)) << 16) | (uint32_t)((a1 >> 14) & 3u);
                *data = val;
            }
            gen_m7_hud_cnt[0] = 0;
            gen_m7_gfx_dirty[0] = 0;
        }
        if (gen_m7_pal_dirty) {
            *ctrl = 0x8F02u;
            *ctrl32 = 0xC0000000u;
            for (uint16_t i = 0; i < 64u; ++i) *data = gen_m7_fade_pal[i];
            gen_m7_pal_dirty = 0;
        }
    }
}
#endif
#else
#define SPR_BASE (TILE_BASE + MACO_BG_TILE_COUNT)
#endif
#define GENESIS_SPRITE_CAP 80
static uint16_t keys, previous, pressed;
static uint8_t sprite_count, shown_sprites;
#ifndef MACO_PICO
static uint16_t keys_p2, previous_p2, pressed_p2;
#endif
static uint16_t gen_tile[GENESIS_SPRITE_CAP];
static int16_t gen_sx[GENESIS_SPRITE_CAP], gen_sy[GENESIS_SPRITE_CAP];
static uint8_t gen_flip[GENESIS_SPRITE_CAP];
static uint8_t music_on, music_pos, music_left, sfx_on, sfx_pos, sfx_left;
static uint8_t loaded_level = 255;
#ifndef MACO_GEN_MODE7
static uint8_t loaded_tiled;
static int16_t loaded_col = -999;
#endif
#if MACO_SCRIPT_MAP
static uint8_t script_drawn;
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    uint8_t meta, r, c;
    if (!maco_script_map_active || tx >= maco_script_map_w || ty >= maco_script_map_h) return;
    if (loaded_col < -900) return;
    /* Only repaint cells inside the streamed plane window. */
    if (tx * 2 < loaded_col || tx * 2 >= loaded_col + 44) return;
    meta = maco_script_map_cells[ty * maco_script_map_w + tx];
    for (r = 0; r < 2; r++) for (c = 0; c < 2; c++) {
        uint8_t q = (uint8_t)(meta * 4 + r * 2 + c);
        uint16_t pc = (uint16_t)(tx * 2 + c) & 127;
        VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, TILE_BASE + maco_meta_tile[q]),
                         pc, ty * 2 + r);
    }
}
void plat_map_dirty_all(void) { script_drawn = 0; loaded_level = 255; loaded_col = -999; }
#endif
static uint16_t texts[28][40], shown[28][40];
static uint8_t fade_level = 8, fade_target = 8, fade_delay, fade_left, pal_dirty = 1;
#ifndef MACO_PICO
/* Real YM2612 FM lead voice on channel 0 (paired with SN76489 PSG). */
static uint8_t gen_fm_lr = 0xC0; /* YM2612 reg 0xB4: bit7=L, bit6=R */
static void gen_fm_init(void) {
    YM2612_reset();
    YM2612_writeReg(0, 0x22, 0x00); /* LFO off */
    YM2612_writeReg(0, 0x27, 0x00); /* Normal ch3 mode */
    YM2612_writeReg(0, 0xB0, 0x04); /* FB=0, ALG=4 (2-carrier FM) */
    YM2612_writeReg(0, 0xB4, gen_fm_lr); /* L/R stereo output */
    /* Operator 1 (modulator) + 2 (modulator) + 3/4 (carriers) */
    YM2612_writeReg(0, 0x30, 0x01); YM2612_writeReg(0, 0x38, 0x01);
    YM2612_writeReg(0, 0x34, 0x02); YM2612_writeReg(0, 0x3C, 0x01);
    YM2612_writeReg(0, 0x40, 0x28); YM2612_writeReg(0, 0x48, 0x1A);
    YM2612_writeReg(0, 0x44, 0x24); YM2612_writeReg(0, 0x4C, 0x16);
    YM2612_writeReg(0, 0x50, 0x1F); YM2612_writeReg(0, 0x58, 0x1F);
    YM2612_writeReg(0, 0x54, 0x1F); YM2612_writeReg(0, 0x5C, 0x1F);
    YM2612_writeReg(0, 0x60, 0x08); YM2612_writeReg(0, 0x68, 0x05);
    YM2612_writeReg(0, 0x64, 0x08); YM2612_writeReg(0, 0x6C, 0x06);
    YM2612_writeReg(0, 0x70, 0x00); YM2612_writeReg(0, 0x78, 0x00);
    YM2612_writeReg(0, 0x74, 0x00); YM2612_writeReg(0, 0x7C, 0x00);
    YM2612_writeReg(0, 0x80, 0x2F); YM2612_writeReg(0, 0x88, 0x28);
    YM2612_writeReg(0, 0x84, 0x2F); YM2612_writeReg(0, 0x8C, 0x28);
}
static void gen_fm_note(uint16_t psg_period) {
    if (!psg_period) {
        YM2612_writeReg(0, 0x28, 0x00); /* Key off ch0 */
        return;
    }
    uint32_t hz = 111861u / psg_period;
    uint8_t block = 4u;
    uint32_t fnum = (hz * 123u) / 100u;
    while (fnum < 512u && block > 0u) { fnum <<= 1; block--; }
    while (fnum > 1023u && block < 7u) { fnum >>= 1; block++; }
    if (fnum > 2047u) fnum = 2047u;
    YM2612_writeReg(0, 0x28, 0x00);
    YM2612_writeReg(0, 0xA4, (uint8_t)((block << 3) | ((fnum >> 8) & 0x07u)));
    YM2612_writeReg(0, 0xA0, (uint8_t)(fnum & 0xFFu));
    YM2612_writeReg(0, 0x28, 0xF0); /* Key on ch0 all operators */
}
void maco_genesis_set_audio_pan(int16_t handle, int16_t pan) {
    (void)handle;
    if (pan < -33) gen_fm_lr = 0x80;      /* Left only  */
    else if (pan > 33) gen_fm_lr = 0x40;  /* Right only */
    else gen_fm_lr = 0xC0;                /* Center L+R */
    YM2612_writeReg(0, 0xB4, gen_fm_lr);
}
#endif
static void tone(uint8_t ch, uint16_t period) {
    PSG_setEnvelope(ch, period ? (ch ? 0 : 3) : 15);
    if (period) PSG_setTone(ch, period);
#ifndef MACO_PICO
    if (ch == 0) gen_fm_note(period);
#endif
}
void maco_play_music(uint8_t id) { if (!id || id != MACO_MUSIC_ID || music_on) return; music_on = 1; music_pos = 0; music_left = maco_music_frames[0]; tone(0, maco_music_period[0]); }
void maco_stop_music(void) { music_on = 0; tone(0, 0); }
void maco_stop_sound_effects(void) { sfx_on = 0; tone(1, 0); }
void plat_stop_music_if(uint8_t id) { if (id == MACO_MUSIC_ID) maco_stop_music(); }
void maco_play_sound(uint8_t id) { if (!id || id != MACO_SFX_ID) return; sfx_on = 1; sfx_pos = 0; sfx_left = maco_sfx_frames[0]; tone(1, maco_sfx_period[0]); }
static void audio_tick(void) {
    if (music_on && !--music_left) { if (++music_pos >= MACO_MUSIC_LEN) music_pos = 0; music_left = maco_music_frames[music_pos]; tone(0, maco_music_period[music_pos]); }
    if (sfx_on && !--sfx_left) { if (++sfx_pos >= MACO_SFX_LEN) { sfx_on = 0; tone(1, 0); } else { sfx_left = maco_sfx_frames[sfx_pos]; tone(1, maco_sfx_period[sfx_pos]); } }
}
static uint16_t gen_pack_buttons(uint16_t b) {
    uint16_t out = 0;
    if (b & BUTTON_LEFT)  out |= 1u << 0;
    if (b & BUTTON_RIGHT) out |= 1u << 1;
    if (b & BUTTON_UP)    out |= 1u << 2;
    if (b & BUTTON_DOWN)  out |= 1u << 3;
    if (b & BUTTON_A)     out |= 1u << 4;
    if (b & (BUTTON_B | BUTTON_C)) out |= 1u << 5;
    if (b & BUTTON_START) out |= 1u << 6;
    if (b & BUTTON_MODE)  out |= 1u << 7;
    if (b & BUTTON_X)     out |= 1u << 8;
    if (b & BUTTON_Y)     out |= 1u << 9;
    if (b & BUTTON_Z)     out |= 1u << 10;
    if (b & BUTTON_C)     out |= 1u << 11;
    return out;
}
uint8_t maco_key_down(uint8_t k) {
    if (k < 12) return (keys & (1u << k)) != 0;
#ifndef MACO_PICO
    if (k < 24) return (keys_p2 & (1u << (k - 12))) != 0;
#endif
    return 0;
}
uint8_t maco_key_pressed(uint8_t k) {
    if (k < 12) return (pressed & (1u << k)) != 0;
#ifndef MACO_PICO
    if (k < 24) return (pressed_p2 & (1u << (k - 12))) != 0;
#endif
    return 0;
}
void maco_draw_text(const char *text, int16_t x, int16_t y) {
    uint8_t col, row; char ch;
    if (x < 0 || y < 0 || x >= 320 || y >= 240) return;
    col = (uint8_t)(x >> 3); row = (uint8_t)(y >> 3);
    if (row >= 28) row = 27; /* clamp 224..239 script Y to the last row */
    while (*text && col < 40) {
        ch = *text++; if (ch >= 'a' && ch <= 'z') ch -= 32; if (ch < 32 || ch > 95) ch = '?';
#ifdef MACO_GEN_MODE7
        texts[row][col++] = TILE_ATTR_FULL(PAL3, 1, 0, 0, TILE_BASE + MACO_FONT_BASE + ch - 32);
#else
        texts[row][col++] = TILE_ATTR_FULL(PAL0, 1, 0, 0, TILE_BASE + MACO_FONT_BASE + ch - 32);
#endif
    }
}
void maco_draw_int(int16_t value, int16_t x, int16_t y) {
    char buffer[7]; uint8_t n = 6; uint16_t magnitude;
    buffer[n] = 0; magnitude = value < 0 ? (uint16_t)(-(int32_t)value) : (uint16_t)value;
    do { buffer[--n] = '0' + magnitude % 10; magnitude /= 10; } while (magnitude);
    if (value < 0) buffer[--n] = '-';
    maco_draw_text(buffer + n, x, y);
}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
void maco_fade(uint8_t in, uint16_t frames) { fade_target = in ? 8 : 0; if (in) fade_level = 0; fade_delay = frames > 2040 ? 255 : (frames + 7) / 8; fade_left = 1; if (!frames) fade_level = fade_target; pal_dirty = 1; }
/* Standard Mega Drive odd-byte battery SRAM at $200001 (readback-safe).
 * Disabled under SEGA SSF Mode 7 because $200000 hosts resident mip1 (Bank 4). */
#ifdef MACO_GEN_SSF_MODE7
void maco_save_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
void maco_restore_var(uint8_t id, int16_t *value) { (void)id; (void)value; }
#else
#define GEN_SRAM_ENABLE  (*(volatile uint8_t *)0xA130F1u)
#define GEN_SRAM_BYTE(i) (*(volatile uint8_t *)(0x200001u + ((uint32_t)(i) << 1)))
void maco_save_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    GEN_SRAM_ENABLE = 1;
    if (GEN_SRAM_BYTE(0) != 'M' || GEN_SRAM_BYTE(1) != 'C' ||
        GEN_SRAM_BYTE(2) != 0x68u || GEN_SRAM_BYTE(3) != 0xA5u) {
        uint8_t i;
        GEN_SRAM_BYTE(0) = 'M'; GEN_SRAM_BYTE(1) = 'C';
        GEN_SRAM_BYTE(2) = 0x68u; GEN_SRAM_BYTE(3) = 0xA5u;
        if (GEN_SRAM_BYTE(0) != 'M' || GEN_SRAM_BYTE(3) != 0xA5u) { GEN_SRAM_ENABLE = 0; return; }
        for (i = 0; i < 32u; i++) GEN_SRAM_BYTE(4u + (uint16_t)i * 3u + 2u) = 0;
    }
    off = 4u + (uint16_t)id * 3u;
    GEN_SRAM_BYTE(off) = (uint8_t)((uint16_t)*value & 0xFFu);
    GEN_SRAM_BYTE(off + 1u) = (uint8_t)((uint16_t)*value >> 8);
    GEN_SRAM_BYTE(off + 2u) = 0xA5u;
    GEN_SRAM_ENABLE = 0;
}
void maco_restore_var(uint8_t id, int16_t *value) {
    uint16_t off;
    if (!value || id >= 32u) return;
    GEN_SRAM_ENABLE = 1;
    if (GEN_SRAM_BYTE(0) == 'M' && GEN_SRAM_BYTE(1) == 'C' &&
        GEN_SRAM_BYTE(2) == 0x68u && GEN_SRAM_BYTE(3) == 0xA5u) {
        off = 4u + (uint16_t)id * 3u;
        if (GEN_SRAM_BYTE(off + 2u) == 0xA5u)
            *value = (int16_t)((uint16_t)GEN_SRAM_BYTE(off) | ((uint16_t)GEN_SRAM_BYTE(off + 1u) << 8));
    }
    GEN_SRAM_ENABLE = 0;
}
#endif
static inline uint16_t gen_map_w(uint8_t level) {
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) return maco_script_map_w;
#endif
#ifdef MACO_WIDE_MAPS
    return maco_map_widths[level < MACO_MAP_COUNT ? level : 0];
#else
    (void)level;
    return 40;
#endif
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    const uint8_t *cells;
    uint16_t w;
    if (level >= MACO_MAP_COUNT) level = 0;
    cells = maco_maps[level];
    w = gen_map_w(level);
    if (x < 0 || x >= (int16_t)(w << 4) || y >= 240) return 1;
    if (y < 0) return 0;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active) {
        int cell = ((uint16_t)y >> 4) * (int)maco_script_map_w + ((uint16_t)x >> 4);
        if (maco_script_map_solid[cell] != 0xFF) return maco_script_map_solid[cell];
        return maco_meta_solid[maco_script_map_cells[cell]];
    }
#endif
    return maco_meta_solid[cells[((uint16_t)y >> 4) * w + ((uint16_t)x >> 4)]];
}
void plat_init(void) {
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
#ifdef MACO_GEN_FAST_MODE7
    SYS_disableInts();
#ifdef MACO_GEN_SSF_MODE7
    VDP_setScreenWidth256();
#else
    VDP_setScreenWidth320();
#endif
    VDP_setPlaneSize(64, 32, TRUE);
    VDP_setBGBAddress(M7_PLANE_B_ADDR);
    VDP_setBGAAddress(M7_PLANE_A0_ADDR);
    VDP_setSpriteListAddress(M7_SAT_ADDR);
    VDP_setHScrollTableAddress(M7_HSCROLL_ADDR);
    VDP_setScrollingMode(HSCROLL_TILE, VSCROLL_PLANE);
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_gen_sky_tiles, SKY_TILE_BASE, MACO_GEN_SKY_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_gen_m7_pal, 16, CPU);
    PAL_setColors(16, maco_spr_palette, 16, CPU);
    PAL_setColors(32, maco_gen_sky_pal, 16, CPU);
    PAL_setColors(48, maco_gen_text_pal, 16, CPU);
    for (uint16_t ty = 0; ty < 32u; ty++) {
        for (uint16_t tx = 0; tx < 64u; tx++) {
            gen_m7_write_plane_xy(M7_PLANE_A0_ADDR, tx, ty, 0);
            gen_m7_write_plane_xy(M7_PLANE_A1_ADDR, tx, ty, 0);
            gen_m7_write_plane_xy(M7_PLANE_B_ADDR,  tx, ty, 0);
        }
    }
    for (uint16_t ty = 0; ty < M7_SKY_ROWS; ty++) {
        for (uint16_t tx = 0; tx < 64u; tx++) {
            uint16_t sx = (uint16_t)(tx % MACO_GEN_SKY_TILE_W);
            uint16_t tile = (uint16_t)(SKY_TILE_BASE + maco_gen_sky_map[ty * MACO_GEN_SKY_TILE_W + sx]);
            gen_m7_write_plane_xy(M7_PLANE_B_ADDR, tx, ty, TILE_ATTR_FULL(PAL2, 0, 0, 0, tile));
        }
    }
#ifdef MACO_PICO
    /* Single 40x16 doubled floor (tiles 80..719 = 128px, y=88..215) plus
     * V-flipped bottom row 15 at y=216..223 for a seamless 136px floor. */
    for (uint16_t ty = 0; ty < 16u; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            uint16_t off = (uint16_t)(ty * M7_TILES_W + tx);
            gen_m7_write_plane_xy(M7_PLANE_A0_ADDR, tx, (uint16_t)(ty + M7_SKY_ROWS),
                                  TILE_ATTR_FULL(PAL0, 0, 0, 0, M7_BUF0_BASE + off));
        }
    }
    for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
        uint16_t off = (uint16_t)(15u * M7_TILES_W + tx);
        gen_m7_write_plane_xy(M7_PLANE_A0_ADDR, tx, (uint16_t)(16u + M7_SKY_ROWS),
                              TILE_ATTR_FULL(PAL0, 0, 1, 0, M7_BUF0_BASE + off));
    }
#else
    for (uint16_t ty = 0; ty < M7_TILES_H; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            uint16_t off = (uint16_t)(ty * M7_TILES_W + tx);
            gen_m7_write_plane_xy(M7_PLANE_A0_ADDR, tx, (uint16_t)(ty + M7_SKY_ROWS), TILE_ATTR_FULL(PAL0, 0, 0, 0, M7_BUF0_BASE + off));
            gen_m7_write_plane_xy(M7_PLANE_A1_ADDR, tx, (uint16_t)(ty + M7_SKY_ROWS), TILE_ATTR_FULL(PAL0, 0, 0, 0, M7_BUF1_BASE + off));
        }
    }
#endif
    memset(gen_m7_fb, 0, sizeof(gen_m7_fb));
#ifndef MACO_GEN_SSF_MODE7
    for (uint16_t y = 0; y < MACO_M7_MIP0_H; ++y) g_mip0_ptrs[y] = mip0_data + maco_m7_mip0_lut[y];
    for (uint16_t y = 0; y < MACO_M7_MIP1_H; ++y) g_mip1_ptrs[y] = mip1_data + maco_m7_mip1_lut[y];
    for (uint16_t y = 0; y < MACO_M7_MIP2_H; ++y) g_mip2_ptrs[y] = mip2_data + maco_m7_mip2_lut[y];
    for (uint16_t y = 0; y < MACO_M7_MIP3_H; ++y) g_mip3_ptrs[y] = mip3_data + maco_m7_mip3_lut[y];
#endif
    for (uint8_t vb = 0; vb < 2u; ++vb) {
        uint16_t vbase = vb ? M7_BUF1_BASE : M7_BUF0_BASE;
        for (uint8_t wb = 0; wb < 2u; ++wb) {
            gen_m7_build_dma_jobs(gen_m7_dma_jobs[vb][wb][0], gen_m7_fb[wb],
                                  (uint16_t)(vbase * 32u), M7_PHASE_A_LEN_LO, M7_PHASE_A_STRIDE);
            gen_m7_build_dma_jobs(gen_m7_dma_jobs[vb][wb][1], gen_m7_fb[wb] + M7_PHASE_B_OFF,
                                  (uint16_t)((vbase + M7_PHASE_B_TILES) * 32u), M7_PHASE_B_LEN_LO, M7_PHASE_B_STRIDE);
        }
    }
    gen_m7_shown_buf = 0;
    gen_m7_back_buf = 1;
    gen_m7_render_wbuf = 0;
    gen_m7_dma_wbuf = 0;
    gen_m7_dma_ready = 0;
    gen_m7_dma_phase = 0;
    gen_m7_gfx_dirty[0] = 0;
    gen_m7_gfx_dirty[1] = 0;
    gen_m7_sat_cnt[0] = 0;
    gen_m7_sat_cnt[1] = 0;
    gen_m7_hud_cnt[0] = 0;
    gen_m7_hud_cnt[1] = 0;
    gen_m7_pal_dirty = 0;
    gen_m7_a_idx = 0;
    gen_m7_a_idx_init = 0;
    gen_m7_vbl_cnt = 0;
    gen_m7_prev_vbl = 0;
    gen_m7_vbl_dt = 2;
    gen_m7_cam_subx = 0;
    gen_m7_cam_suby = 0;
    gen_m7_hint_armed = 0;
    gen_m7_sub = 0;
    gen_m7_vs_cur = 0;
#ifdef MACO_GEN_SSF_MODE7
    /* Anchor fixed mip0..5 pointer tables, trig/proj LUTs & bank/slot LUTs against --gc-sections. */
    static const void * const ssf_keep[12] __attribute__((used)) = {
        g_mip0_ptrs, g_mip1_ptrs, g_mip2_ptrs, g_mip3_ptrs,
        g_mip4_ptrs, g_mip5_ptrs, m7_ssf_angle_bank, m7_ssf_angle_slot,
        m7_ssf_cos_q8, m7_ssf_sin_q8, m7_ssf_sy_lut, m7_ssf_inv_q8
    };
    (void)ssf_keep;
    gen_m7_cam_x = 288;
    gen_m7_cam_y = 845;
    m7_render_frame_asm(0, (int16_t)((gen_m7_cam_x & 1023) << 4),
                        (int16_t)((gen_m7_cam_y & 1023) << 4), gen_m7_fb[0]);
#else
    /* Pre-render initial Mode 7 frame into BOTH VRAM buffers (zero startup gap!) */
    m7_render_frame_asm(0, (int16_t)(gen_m7_cam_x & 511), (int16_t)(gen_m7_cam_y & 511), gen_m7_fb[0]);
#endif
#ifdef MACO_PICO
    gen_m7_pico_dma_phase(gen_m7_fb[0], 0u);
    gen_m7_pico_dma_phase(gen_m7_fb[0], 1u);
#else
    m7_dma_phase_asm(gen_m7_dma_jobs[0][0][0]);
    m7_dma_phase_asm(gen_m7_dma_jobs[0][0][1]);
    m7_dma_phase_asm(gen_m7_dma_jobs[1][0][0]);
    m7_dma_phase_asm(gen_m7_dma_jobs[1][0][1]);
#endif
    SYS_setVIntCallback(gen_m7_fast_vint);
#ifndef MACO_PICO
    SYS_setHIntCallback(m7_hint_asm);
#ifdef MACO_GEN_SSF_MODE7
    VDP_setHIntCounter(38);
#else
    VDP_setHIntCounter(42);
#endif
    VDP_setHInterrupt(TRUE);
#endif
    SYS_enableInts();
    memset(shown, 0, sizeof(shown));
    keys = previous = pressed = sprite_count = shown_sprites = 0;
    music_on = sfx_on = 0; PSG_reset();
#ifndef MACO_PICO
    JOY_init();
    gen_fm_init();
#endif
#elif defined(MACO_GEN_MODE7)
#ifdef MACO_SCD_H32
    VDP_setScreenWidth256();
    VDP_setPlaneSize(64, 32, TRUE);
    segacd_set_vram_layout(SCD_PLANE_A0_ADDR, SCD_PLANE_B_ADDR, SCD_SAT_ADDR, SCD_HSCROLL_ADDR);
    VDP_clearPlane(BG_A, TRUE);
    segacd_set_plane_a(SCD_PLANE_A1_ADDR);
    VDP_clearPlane(BG_A, TRUE);
    segacd_set_plane_a(SCD_PLANE_A0_ADDR);
    VDP_clearPlane(BG_B, TRUE);
#else
    VDP_setScreenWidth320();
    VDP_setPlaneSize(64, 32, TRUE);
    VDP_clearPlane(BG_A, TRUE);
    VDP_clearPlane(BG_B, TRUE);
#endif
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_gen_sky_tiles, SKY_TILE_BASE, MACO_GEN_SKY_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_gen_m7_pal, 16, CPU);
    PAL_setColors(16, maco_spr_palette, 16, CPU);
    PAL_setColors(32, maco_gen_sky_pal, 16, CPU);
    PAL_setColors(48, maco_gen_text_pal, 16, CPU);
    /* Paint wrapping sky across all 64 columns of BG_B and Mode 7 grid on BG_A. */
    for (uint16_t ty = 0; ty < M7_SKY_ROWS; ty++) {
        for (uint16_t tx = 0; tx < 64; tx++) {
            uint16_t sx = (uint16_t)(tx % MACO_GEN_SKY_TILE_W);
            uint16_t tile = (uint16_t)(SKY_TILE_BASE + maco_gen_sky_map[ty * MACO_GEN_SKY_TILE_W + sx]);
            VDP_setTileMapXY(BG_B, TILE_ATTR_FULL(PAL2, 0, 0, 0, tile), tx, ty);
        }
    }
#ifdef MACO_SCD_ASIC
#ifdef MACO_SCD_H32
    for (uint16_t ty = 0; ty < M7_TILES_H; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            /* Split 144+144 with 1 guard tile between column halves for Word RAM DMA lag. */
            uint16_t idx = (uint16_t)(tx * M7_TILES_H + ty);
            uint16_t off = (uint16_t)(idx >= 144u ? idx + 1u : idx);
            segacd_set_plane_a(SCD_PLANE_A0_ADDR);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, SCD_BUF0_BASE + off), tx, (uint16_t)(ty + M7_SKY_ROWS));
            segacd_set_plane_a(SCD_PLANE_A1_ADDR);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, SCD_BUF1_BASE + off), tx, (uint16_t)(ty + M7_SKY_ROWS));
        }
    }
    segacd_set_plane_a(SCD_PLANE_A0_ADDR);
    scd_back_buf = 1;
#else
    for (uint16_t ty = 0; ty < M7_TILES_H; ty++) {
        for (uint16_t tx = 0; tx < M7_TILES_W; tx++) {
            /* Mega-CD ASIC image buffer stores tiles in column-major order. */
            uint16_t tile = (uint16_t)(M7_TILE_BASE + tx * M7_TILES_H + ty);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0, 0, 0, 0, tile), tx, (uint16_t)(ty + M7_SKY_ROWS));
        }
    }
#endif
    {
        uint16_t *dst = (uint16_t *)0xFF2000u;
        for (uint16_t i = 0; i < (uint16_t)(sizeof(scd_asic_stub_code) / 2u); i++)
            dst[i] = scd_asic_stub_code[i];
#ifdef MACO_SCD_H32
        extern const uint8_t scd_hint_code_start[];
        extern const uint8_t scd_hint_code_end[];
        extern const uint8_t scd_vint_code_start[];
        extern const uint8_t scd_vint_code_end[];
        uint8_t *hdst = (uint8_t *)0xFF2040u;
        uint32_t hlen = (uint32_t)(scd_hint_code_end - scd_hint_code_start);
        for (uint32_t i = 0; i < hlen; i++) hdst[i] = scd_hint_code_start[i];
        uint8_t *vdst = (uint8_t *)0xFF20E0u;
        uint32_t vlen = (uint32_t)(scd_vint_code_end - scd_vint_code_start);
        for (uint32_t i = 0; i < vlen; i++) vdst[i] = scd_vint_code_start[i];
        /* Hook Sega CD BIOS Level-4 H-Int (0xFFFD0C) and Level-6 V-Int (0xFFFD06)
         * RAM jump vectors to Work RAM (never touch Word RAM!). */
        *(volatile uint16_t *)0xFFFD0Cu = 0x4EF9u;
        *(volatile uint32_t *)0xFFFD0Eu = 0x00FF2040u;
        *(volatile uint16_t *)0xFFFD06u = 0x4EF9u;
        *(volatile uint32_t *)0xFFFD08u = 0x00FF20E0u;
        *(volatile uint16_t *)0xFF2038u = 0u;
        *(volatile uint8_t *)0xFF203Au = 0u;
        /* Enable both V-Int (IE0=1, R1=0x74) and H-Int (IE1=1, R0=0x14). */
        *(volatile uint16_t *)0xC00004u = 0x8174u;
        *(volatile uint16_t *)0xC00004u = 0x8014u;
        *(volatile uint16_t *)0xC00004u = 0x8A26u; /* R10=38 (skip sky rows) */
        __asm__ volatile("move.w #0x2300, %%sr" ::: "memory");
#endif
        *(volatile uint8_t *)0xA1200Eu = 0; /* acknowledge boot 'M' so Sub-CPU clears flag */
    }
#endif
    memset(shown, 0, sizeof(shown));
    keys = previous = pressed = sprite_count = shown_sprites = 0;
    music_on = sfx_on = 0; PSG_reset();
#ifndef MACO_PICO
    JOY_init();
    gen_fm_init();
#endif
#else
    VDP_setScreenWidth320(); VDP_setPlaneSize(128, 32, TRUE);
    VDP_clearPlane(BG_A, TRUE); VDP_clearPlane(BG_B, TRUE);
    VDP_loadTileData((const u32 *)maco_bg_tiles, TILE_BASE, MACO_BG_TILE_COUNT, CPU);
    VDP_loadTileData((const u32 *)maco_sprite_tiles, SPR_BASE, MACO_SPRITE_TILE_COUNT, CPU);
    PAL_setColors(0, maco_bg_palette, 16, CPU); PAL_setColors(16, maco_spr_palette, 16, CPU);
    memset(shown, 0, sizeof(shown)); keys = previous = pressed = sprite_count = shown_sprites = 0;
#ifdef MACO_PICO
    music_on = sfx_on = 0; PSG_reset();
#else
    music_on = sfx_on = 0; PSG_reset(); JOY_init(); gen_fm_init();
#endif
#endif
}
void plat_begin_frame(void) {
#ifdef MACO_PICO
    /* Sega Pico: no MD I/O ports. $800003 holds the pad, active low:
       bit0 up, bit1 down, bit2 left, bit3 right, bit4 red button,
       bit7 pen button. The red button acts as A, the pen as B and Start. */
    uint8_t p = (uint8_t)~*(volatile uint8_t *)0x800003;
    uint16_t b = 0;
    if (p & 0x01) b |= BUTTON_UP;
    if (p & 0x02) b |= BUTTON_DOWN;
    if (p & 0x04) b |= BUTTON_LEFT;
    if (p & 0x08) b |= BUTTON_RIGHT;
    if (p & 0x10) b |= BUTTON_A;
    if (p & 0x80) b |= BUTTON_B | BUTTON_START;
#else
#ifdef MACO_GEN_FAST_MODE7
    /* Lock-free direct 3-button Mega Drive pad read: zero sr=0x2700 masking
     * so m7_hint_asm is never delayed or skipped during active scanlines! */
    uint16_t b = gen_m7_read_pad_fast((volatile uint8_t *)0xA10003u, (volatile uint8_t *)0xA10009u);
    uint16_t b2 = gen_m7_read_pad_fast((volatile uint8_t *)0xA10005u, (volatile uint8_t *)0xA1000Bu);
#else
    uint16_t b = JOY_readJoypad(JOY_1);
    uint16_t b2 = JOY_readJoypad(JOY_2);
#endif
#endif
    previous = keys; keys = gen_pack_buttons(b);
    pressed = (uint16_t)(keys & (uint16_t)~previous);
#ifndef MACO_PICO
    previous_p2 = keys_p2; keys_p2 = gen_pack_buttons(b2);
    pressed_p2 = (uint16_t)(keys_p2 & (uint16_t)~previous_p2);
#endif
    sprite_count = 0;
#ifdef MACO_GEN_MODE7
    memset(texts, 0, sizeof(texts[0]) * M7_SKY_ROWS);
#else
    memset(texts, 0, sizeof(texts));
#endif
}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    uint8_t slot;
    if (sprite_count >= GENESIS_SPRITE_CAP || graph > MACO_SPRITE_ID_MAX || (slot = maco_sprite_slot[graph]) == 255) return;
#ifdef MACO_GEN_MODE7
    uint8_t wt = maco_sprite_wt[slot];
    uint8_t ht = maco_sprite_ht[slot];
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + maco_sprite_base[slot]);
    gen_sx[sprite_count] = (int16_t)(x - (int16_t)(wt << 2));
    gen_sy[sprite_count] = (int16_t)(y - (int16_t)(ht << 2));
    gen_flip[sprite_count] = flip;
    gen_m7_wt[sprite_count] = wt;
    gen_m7_ht[sprite_count] = ht;
    ++sprite_count;
#else
    /* Syntax/data are queued and emitted in reverse SAT order at end of frame:
       on Mega Drive the lower sprite index wins, while Macondo callers draw
       back-to-front (later sprites, such as the cursor, must stay on top). */
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + maco_sprite_base[slot]);
    gen_sx[sprite_count] = (int16_t)(x - 8);
    gen_sy[sprite_count] = (int16_t)(y - 8);
    gen_flip[sprite_count] = flip;
    ++sprite_count;
#endif
}
void plat_clear_scene(void) {
    loaded_level = 255;
#if MACO_SCRIPT_MAP
    script_drawn = 0;
#endif
}
void plat_end_frame(uint8_t tiled, int16_t sx) {
#ifdef MACO_GEN_FAST_MODE7
    (void)tiled; (void)sx;
    if (gen_m7_mode == 7) {
        /* Exact locked angle index (shared with sky parallax & mode7_project!) */
        uint16_t a_idx = gen_m7_a_idx;
#ifdef MACO_GEN_SSF_MODE7
        int16_t cx = (int16_t)(((gen_m7_cam_x & 1023) << 4) + (gen_m7_cam_subx & 15));
        int16_t cy = (int16_t)(((gen_m7_cam_y & 1023) << 4) + (gen_m7_cam_suby & 15));
#else
        int16_t cx = (int16_t)(gen_m7_cam_x & 511);
        int16_t cy = (int16_t)(gen_m7_cam_y & 511);
#endif

        /* Overlap CPU rendering of frame N+1 with VBlank 2-phase DMA of frame N */
        while (gen_m7_dma_ready != 0u) {
            SYS_doVBlankProcess();
        }
        uint8_t wb = gen_m7_render_wbuf;
        m7_render_frame_asm(a_idx, cx, cy, gen_m7_fb[wb]);

        /* Kick Phase A DMA immediately so any VBlank during SAT/sky/HUD staging
         * starts transferring the floor right away instead of idling a VBlank.
         * Phase B (>= 16.7 ms later) is the only stage reading SAT/sky/HUD. */
        SYS_disableInts();
        gen_m7_gfx_dirty[wb] = 0u;
        gen_m7_next_wbuf = wb;
        gen_m7_dma_ready = 1u;
        if (gen_m7_dma_phase == 0u) {
            gen_m7_dma_wbuf = gen_m7_next_wbuf;
            gen_m7_dma_ready = 0u;
            gen_m7_dma_phase = 1u;
        }
        gen_m7_render_wbuf ^= 1u;
        SYS_enableInts();

        /* Stage SAT, sky parallax H-Scroll, and dirty HUD into slot `wb` with ints
         * ENABLED so they flush atomically inside the EXACT VBlank that flips `wb`! */
        uint8_t total_spr = sprite_count;
        if (total_spr > M7_MAX_STAGED_SPR) total_spr = M7_MAX_STAGED_SPR;
#ifdef MACO_GEN_SSF_MODE7
        /* True painter's Z-sort by bottom screen edge (sy + height):
         * on Genesis VDP, SAT index 0 draws on TOP (nearest wins!). */
        uint8_t order[M7_MAX_STAGED_SPR];
        int16_t bot_y[M7_MAX_STAGED_SPR];
        for (uint8_t i = 0; i < total_spr; ++i) {
            order[i] = i;
            bot_y[i] = (int16_t)(gen_sy[i] + (int16_t)(gen_m7_ht[i] << 3));
        }
        for (uint8_t i = 1; i < total_spr; ++i) {
            uint8_t key_o = order[i];
            int16_t key_y = bot_y[i];
            int16_t j = (int16_t)(i - 1);
            while (j >= 0 && bot_y[j] < key_y) {
                order[j + 1] = order[j];
                bot_y[j + 1] = bot_y[j];
                j--;
            }
            order[j + 1] = key_o;
            bot_y[j + 1] = key_y;
        }
        for (uint8_t i = 0; i < total_spr; ++i) {
            uint8_t s = order[i];
            gen_m7_push_sat(wb, i, gen_sx[s], gen_sy[s], gen_m7_wt[s], gen_m7_ht[s],
                            TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                            (uint8_t)(i + 1u));
        }
#else
        for (uint8_t i = 0; i < total_spr; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1u - i);
            gen_m7_push_sat(wb, i, gen_sx[s], gen_sy[s], gen_m7_wt[s], gen_m7_ht[s],
                            TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                            (uint8_t)(i + 1u));
        }
        gen_m7_emit_palms(wb, &total_spr);
#endif
        if (total_spr) {
            gen_m7_sat_buf[wb][(uint16_t)(total_spr - 1u) * 4u + 1u] &= 0xFF00u;
        }
        gen_m7_sat_cnt[wb] = total_spr;
        shown_sprites = total_spr;
        gen_m7_stage_sky_parallax(wb, a_idx, gen_m7_cam_a);
        uint8_t hc = 0;
        for (uint8_t row = 0; row < M7_SKY_ROWS && hc < M7_MAX_HUD_QUEUE; ++row) {
            for (uint8_t col = 0; col < M7_COLS && hc < M7_MAX_HUD_QUEUE; ++col) {
                if (shown[row][col] != texts[row][col]) {
                    shown[row][col] = texts[row][col];
                    gen_m7_hud_addr[wb][hc] = (uint16_t)(((uint16_t)row * 64u + (uint16_t)col) << 1);
                    gen_m7_hud_val[wb][hc] = shown[row][col];
                    hc++;
                }
            }
        }
        gen_m7_hud_cnt[wb] = hc;
        gen_m7_gfx_dirty[wb] = 1u;

        /* Capture real elapsed VBlanks for framerate-independent physics (clamped 1..4). */
        uint8_t cur_vbl = gen_m7_vbl_cnt;
        uint8_t dt = (uint8_t)(cur_vbl - gen_m7_prev_vbl);
        gen_m7_prev_vbl = cur_vbl;
        if (dt < 1u) dt = 1u;
        if (dt > 4u) dt = 4u;
        gen_m7_vbl_dt = (int16_t)dt;
    } else if (!gen_m7_gfx_dirty[0]) {
        uint8_t total_spr = sprite_count;
        if (total_spr > M7_MAX_STAGED_SPR) total_spr = M7_MAX_STAGED_SPR;
        for (uint8_t i = 0; i < total_spr; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1u - i);
            gen_m7_push_sat(0, i, gen_sx[s], gen_sy[s], gen_m7_wt[s], gen_m7_ht[s],
                            TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                            (uint8_t)(i + 1u));
        }
        if (total_spr) {
            gen_m7_sat_buf[0][(uint16_t)(total_spr - 1u) * 4u + 1u] &= 0xFF00u;
        }
        gen_m7_sat_cnt[0] = total_spr;
        shown_sprites = total_spr;
        gen_m7_sky_is_m7[0] = 0u;
        gen_m7_sky_flat_sx[0] = (int16_t)(-gen_m7_sky_sx);
        uint8_t hc = 0;
        for (uint8_t row = 0; row < M7_SKY_ROWS && hc < M7_MAX_HUD_QUEUE; ++row) {
            for (uint8_t col = 0; col < M7_COLS && hc < M7_MAX_HUD_QUEUE; ++col) {
                if (shown[row][col] != texts[row][col]) {
                    shown[row][col] = texts[row][col];
                    gen_m7_hud_addr[0][hc] = (uint16_t)(((uint16_t)row * 64u + (uint16_t)col) << 1);
                    gen_m7_hud_val[0][hc] = shown[row][col];
                    hc++;
                }
            }
        }
        gen_m7_hud_cnt[0] = hc;
        gen_m7_gfx_dirty[0] = 1u;
    }
    /* Tick maco_fade and precompute CRAM palette in WRAM (flushed safely in VBlank). */
    if (fade_level != fade_target && (!fade_left || !--fade_left)) {
        fade_left = fade_delay;
        fade_level += fade_level < fade_target ? 1 : -1;
        pal_dirty = 1;
    }
    if (pal_dirty && !gen_m7_pal_dirty) {
        static const uint16_t * const src_pals[4] = {
            maco_gen_m7_pal, maco_spr_palette, maco_gen_sky_pal, maco_gen_text_pal
        };
        uint8_t fl = fade_level;
        for (uint16_t p = 0; p < 4u; ++p) {
            const uint16_t *sp = src_pals[p];
            uint16_t *dp = &gen_m7_fade_pal[p * 16u];
            for (uint16_t i = 0; i < 16u; ++i) {
                uint16_t c = sp[i];
                if (fl >= 8u) {
                    dp[i] = c;
                } else if (fl == 0u) {
                    dp[i] = 0u;
                } else {
                    uint16_t r = (uint16_t)((((c >> 1) & 7u) * fl) >> 3);
                    uint16_t g = (uint16_t)((((c >> 5) & 7u) * fl) >> 3);
                    uint16_t b = (uint16_t)((((c >> 9) & 7u) * fl) >> 3);
                    dp[i] = (uint16_t)((b << 9) | (g << 5) | (r << 1));
                }
            }
        }
        pal_dirty = 0;
        gen_m7_pal_dirty = 1u;
    }
    audio_tick();
    return;
#elif defined(MACO_GEN_MODE7)
    (void)tiled; (void)sx;
    gen_m7_frame++;
    /* Render high-definition Mode 7 perspective ground (160x68 unique samples -> 2x2
     * chunky 4bpp tiles = 320x136, 4x more detail than 4x4) in hand-written 68000 ASM
     * with muls.w scanline setup, zero shifts, zero branches, zero per-scanline divs,
     * pre-doubled 0xCC texels, and signed (floor+32768, d5.w) wraparound indexing. */
    if (gen_m7_mode == 7) {
#ifdef MACO_SCD_ASIC
        /* Fill hardware ASIC trace vectors (Q13.3 signed start, Q5.11 delta/px),
         * hand Word RAM to Sub-CPU so the Mega-CD ASIC renders Mode 7 in hardware,
         * then sync to VBlank and DMA the column-major 4bpp tiles to VRAM. */
        int16_t fx_q8 = gen_cos_q8(gen_m7_cam_a);
        int16_t fy_q8 = gen_sin_q8(gen_m7_cam_a);
        int16_t rx_q8 = (int16_t)(-fy_q8);
        int16_t ry_q8 = fx_q8;
        int16_t zoom = gen_m7_zoom > 0 ? gen_m7_zoom : 100;
        if (zoom < 30) zoom = 30;
        if (zoom > 400) zoom = 400;
        uint16_t inv_zoom_q8 = (uint16_t)(25600u / (uint16_t)zoom);
#ifndef MACO_SCD_WORLD_SHIFT
#define MACO_SCD_WORLD_SHIFT 1
#endif
        int32_t cx_q11 = (int32_t)gen_m7_cam_x << (11 - MACO_SCD_WORLD_SHIFT);
        int32_t cy_q11 = (int32_t)gen_m7_cam_y << (11 - MACO_SCD_WORLD_SHIFT);
        const uint16_t d_shift = (uint16_t)(8 + MACO_SCD_WORLD_SHIFT);
        int16_t *tv = SCD_ASIC_TRACE_BASE;
#ifdef MACO_SCD_H32
        for (uint16_t y = 0; y < 72u; y++) {
            uint32_t dp;
            __asm__("mulu.w %1, %0" : "=d"(dp) : "d"(inv_zoom_q8), "0"((uint32_t)scd_m7_h32_inv_dy[y]));
            int16_t d11 = (int16_t)(dp >> d_shift);
            int32_t fx_step, fy_step, dx_q11, dy_q11;
            __asm__("muls.w %1, %0" : "=d"(fx_step) : "d"(d11), "0"((int32_t)fx_q8));
            __asm__("muls.w %1, %0" : "=d"(fy_step) : "d"(d11), "0"((int32_t)fy_q8));
            __asm__("muls.w %1, %0" : "=d"(dx_q11)  : "d"(d11), "0"((int32_t)rx_q8));
            __asm__("muls.w %1, %0" : "=d"(dy_q11)  : "d"(d11), "0"((int32_t)ry_q8));
            fx_step >>= 8;
            fy_step >>= 8;
            dx_q11  >>= 8;
            dy_q11  >>= 8;
            int32_t sx_d = fx_step - dx_q11;
            int32_t sy_d = fy_step - dy_q11;
            int32_t x0_q11 = cx_q11 + (sx_d << 7); /* * 128 (H32 half-width) */
            int32_t y0_q11 = cy_q11 + (sy_d << 7);
            /* Keep full signed Q13.3 so negative off-map edges render Stamp 0 (grass) with RPT=0. */
            tv[0] = (int16_t)(x0_q11 >> 8);
            tv[1] = (int16_t)(y0_q11 >> 8);
            tv[2] = (int16_t)dx_q11;
            tv[3] = (int16_t)dy_q11;
            tv += 4;
        }
#else
        for (uint16_t y = 0; y < 136u; y++) {
            /* Use 16x16->32 hardware mulu.w/muls.w (zero __mulsi3 software libcalls). */
            uint32_t dp;
            __asm__("mulu.w %1, %0" : "=d"(dp) : "d"(inv_zoom_q8), "0"((uint32_t)scd_m7_inv_dy[y]));
            int16_t d11 = (int16_t)(dp >> d_shift);
            int32_t fx_step, fy_step, dx_q11, dy_q11;
            __asm__("muls.w %1, %0" : "=d"(fx_step) : "d"(d11), "0"((int32_t)fx_q8));
            __asm__("muls.w %1, %0" : "=d"(fy_step) : "d"(d11), "0"((int32_t)fy_q8));
            __asm__("muls.w %1, %0" : "=d"(dx_q11)  : "d"(d11), "0"((int32_t)rx_q8));
            __asm__("muls.w %1, %0" : "=d"(dy_q11)  : "d"(d11), "0"((int32_t)ry_q8));
            fx_step >>= 8;
            fy_step >>= 8;
            dx_q11  >>= 8;
            dy_q11  >>= 8;
            int32_t sx_d = fx_step - dx_q11;
            int32_t sy_d = fy_step - dy_q11;
            int32_t x0_q11 = cx_q11 + ((sx_d << 7) + (sx_d << 5)); /* * 160 */
            int32_t y0_q11 = cy_q11 + ((sy_d << 7) + (sy_d << 5));
            tv[0] = (int16_t)(x0_q11 >> 8);
            tv[1] = (int16_t)(y0_q11 >> 8);
            tv[2] = (int16_t)dx_q11;
            tv[3] = (int16_t)dy_q11;
            tv += 4;
        }
#endif
        scd_asic_kick_and_wait();
#endif
    }
    if (sprite_count) {
#ifdef MACO_SCD_ASIC
        /* Painter's Z-sort by bottom screen edge (SAT index 0 renders on top). */
        uint8_t order[GENESIS_SPRITE_CAP];
        int16_t bot_y[GENESIS_SPRITE_CAP];
        for (uint8_t i = 0; i < sprite_count; ++i) {
            order[i] = i;
            bot_y[i] = (int16_t)(gen_sy[i] + (int16_t)(gen_m7_ht[i] << 3));
        }
        for (uint8_t i = 1; i < sprite_count; ++i) {
            uint8_t key_o = order[i];
            int16_t key_y = bot_y[i];
            int16_t j = (int16_t)(i - 1);
            while (j >= 0 && bot_y[j] < key_y) {
                order[j + 1] = order[j];
                bot_y[j + 1] = bot_y[j];
                j--;
            }
            order[j + 1] = key_o;
            bot_y[j + 1] = key_y;
        }
        for (uint8_t i = 0; i < sprite_count; ++i) {
            uint8_t s = order[i];
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s],
                              SPRITE_SIZE(gen_m7_wt[s], gen_m7_ht[s]),
                              TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
#else
        for (uint8_t i = 0; i < sprite_count; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1 - i);
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s],
                              SPRITE_SIZE(gen_m7_wt[s], gen_m7_ht[s]),
                              TILE_ATTR_FULL(PAL1, 1, (gen_flip[s] >> 1) & 1, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
#endif
        VDP_setSpriteLink((uint8_t)(sprite_count - 1), 0);
    } else {
        VDP_setSpriteFull(0, 0, 0, SPRITE_SIZE(1, 1), 0, 0);
    }
    for (uint8_t i = sprite_count; i < shown_sprites; ++i) VDP_setSpritePosition(i, -64, -64);
    shown_sprites = sprite_count;
#ifdef MACO_SCD_ASIC
    /* Split 2-phase VBlank DMA on H32: each 4,608 B half completes strictly inside
     * VBlank with zero active-display stall, zero tearing, and rock-solid H-Int! */
    audio_tick();
#ifdef MACO_SCD_H32
    {
        uint16_t buf_base = scd_back_buf ? SCD_BUF1_BASE : SCD_BUF0_BASE;
        /* Phase A: columns 0..15 (144 tiles = 4,608 B) */
        SYS_doVBlankProcess();
        __asm__ volatile("move.w #0x2700, %%sr" ::: "memory");
        *(volatile uint16_t *)0xFF2038u = 0u;
        *(volatile uint8_t *)0xFF203Au = 0u;
        *(volatile uint16_t *)0xC00004u = 0x8A26u;
        VDP_setVerticalScroll(BG_A, 0);
        VDP_setVerticalScroll(BG_B, 0);
        if (gen_m7_mode == 7) {
            VDP_loadTileData(SCD_ASIC_IMG_BASE, buf_base, 144u, DMA);
        }
        __asm__ volatile("move.w #0x2300, %%sr" ::: "memory");

        /* Phase B: columns 16..31 (144 tiles = 4,608 B) + atomic page flip + SAT/sky/HUD */
        SYS_doVBlankProcess();
        __asm__ volatile("move.w #0x2700, %%sr" ::: "memory");
        *(volatile uint16_t *)0xFF2038u = 0u;
        *(volatile uint8_t *)0xFF203Au = 0u;
        *(volatile uint16_t *)0xC00004u = 0x8A26u;
        VDP_setVerticalScroll(BG_A, 0);
        VDP_setVerticalScroll(BG_B, 0);
        if (gen_m7_mode == 7) {
            VDP_loadTileData((const u32 *)((const uint8_t *)SCD_ASIC_IMG_BASE + 4608u),
                             (uint16_t)(buf_base + 145u), 144u, DMA);
        }
        extern void segacd_set_sky_hscroll(s16 base_sx);
        segacd_set_sky_hscroll((s16)(gen_m7_sky_sx ? -gen_m7_sky_sx : -((gen_m7_cam_a * 10) / 7)));
        VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
        for (uint8_t row = 0; row < M7_SKY_ROWS; ++row) {
            for (uint8_t col = 0; col < M7_COLS; ++col) {
                if (shown[row][col] != texts[row][col]) {
                    shown[row][col] = texts[row][col];
                    segacd_set_plane_a(SCD_PLANE_A0_ADDR);
                    VDP_setTileMapXY(BG_A, shown[row][col], col, row);
                    segacd_set_plane_a(SCD_PLANE_A1_ADDR);
                    VDP_setTileMapXY(BG_A, shown[row][col], col, row);
                }
            }
        }
        segacd_set_plane_a(scd_back_buf ? SCD_PLANE_A1_ADDR : SCD_PLANE_A0_ADDR);
        scd_back_buf ^= 1u;
        __asm__ volatile("move.w #0x2300, %%sr" ::: "memory");
    }
#else
    SYS_doVBlankProcess();
    VDP_setVerticalScroll(BG_A, 0);
    VDP_setVerticalScroll(BG_B, 0);
    extern void segacd_set_sky_hscroll(s16 base_sx);
    segacd_set_sky_hscroll((s16)(gen_m7_sky_sx ? -gen_m7_sky_sx : -((gen_m7_cam_a * 10) / 7)));
    VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
    for (uint8_t row = 0; row < M7_SKY_ROWS; ++row) {
        for (uint8_t col = 0; col < M7_COLS; ++col) {
            if (shown[row][col] != texts[row][col]) {
                shown[row][col] = texts[row][col];
                VDP_setTileMapXY(BG_A, shown[row][col], col, row);
            }
        }
    }
    if (gen_m7_mode == 7) {
        VDP_loadTileData(SCD_ASIC_IMG_BASE, M7_TILE_BASE, M7_TILE_COUNT, DMA);
    }
#endif
#endif
    return;
#else
    uint8_t row, col, meta, q, i;
    const uint8_t *cells = maco_maps[maco_platform_level < MACO_MAP_COUNT ? maco_platform_level : 0];
    int16_t first = sx >> 3;
#if MACO_SCRIPT_MAP
    if (maco_script_map_active && tiled) {
        uint16_t w = maco_script_map_w;
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (!script_drawn || tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            script_drawn = 1;
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = maco_script_map_cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else
#endif
#ifdef MACO_WIDE_MAPS
    if (tiled) {
        uint16_t w = gen_map_w(maco_platform_level);
        int16_t max_wc = (int16_t)(w << 1);
        maco_world_width = (int16_t)(w << 4);
        if (tiled != loaded_tiled || loaded_level != maco_platform_level ||
            first > loaded_col + 2 || first < loaded_col - 2) {
            VDP_clearPlane(BG_A, TRUE);
            for (int16_t c = first; c < first + 44 && c < max_wc; ++c) {
                if (c < 0) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = first;
        } else if (first != loaded_col) {
            int16_t c_start = first > loaded_col ? loaded_col + 44 : first;
            int16_t c_end = first > loaded_col ? first + 44 : loaded_col;
            for (int16_t c = c_start; c < c_end; ++c) {
                if (c < 0 || c >= max_wc) continue;
                uint16_t pc = (uint16_t)c & 127;
                for (row = 0; row < 30; ++row) {
                    meta = cells[(uint16_t)(row / 2) * w + (uint16_t)(c / 2)];
                    q = (uint8_t)(meta * 4 + (row & 1) * 2 + (c & 1));
                    VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), pc, row);
                }
            }
            loaded_col = first;
        }
    } else if (tiled != loaded_tiled) {
        VDP_clearPlane(BG_A, TRUE);
        loaded_level = maco_platform_level; loaded_tiled = tiled; loaded_col = -999;
    }
#else
    if (tiled != loaded_tiled || loaded_level != maco_platform_level) {
        VDP_clearPlane(BG_A, TRUE);
        if (tiled) for (row = 0; row < 30; ++row) for (col = 0; col < 80; ++col) {
            meta = cells[(uint16_t)(row / 2) * 40 + col / 2]; q = meta * 4 + (row & 1) * 2 + (col & 1);
            VDP_setTileMapXY(BG_A, TILE_ATTR_FULL(PAL0,0,0,0,TILE_BASE + maco_meta_tile[q]), col, row);
        }
        loaded_level = maco_platform_level; loaded_tiled = tiled;
    }
#endif
    VDP_setHorizontalScroll(BG_A, tiled ? -sx : 0); VDP_setVerticalScroll(BG_A, tiled ? MACO_CAM_Y : 0);
    for (row = 0; row < 28; ++row) for (col = 0; col < 40; ++col) if (shown[row][col] != texts[row][col]) {
        shown[row][col] = texts[row][col]; VDP_setTileMapXY(BG_B, shown[row][col], col, row);
    }
    if (sprite_count) {
        for (i = 0; i < sprite_count; ++i) {
            uint8_t s = (uint8_t)(sprite_count - 1 - i);
            VDP_setSpriteFull(i, gen_sx[s], gen_sy[s], SPRITE_SIZE(2,2),
                              TILE_ATTR_FULL(PAL1, 1, 0, gen_flip[s] & 1, gen_tile[s]),
                              (uint8_t)(i + 1));
        }
        VDP_setSpriteLink(sprite_count - 1, 0);
    } else VDP_setSpriteFull(0, 0, 0, SPRITE_SIZE(1,1), 0, 0);
    for (i = sprite_count; i < shown_sprites; ++i) VDP_setSpritePosition(i, 0, 0);
    shown_sprites = sprite_count; VDP_updateSprites(sprite_count ? sprite_count : 1, CPU);
    if (fade_level != fade_target && (!fade_left || !--fade_left)) {
        fade_left = fade_delay;
        fade_level += fade_level < fade_target ? 1 : -1;
        pal_dirty = 1;
    }
    if (pal_dirty) {
        PAL_setColors(0, maco_bg_fade + fade_level * MACO_BG_FADE_STRIDE, 16, CPU);
        PAL_setColors(16, maco_spr_fade + fade_level * MACO_SPR_FADE_STRIDE, 16, CPU);
        pal_dirty = 0;
    }
    audio_tick(); SYS_doVBlankProcess();
#endif
}
/* Hardware capability hooks (Genesis VDP: scroll, window, shadow/highlight) */
void maco_gen_set_video_mode(int16_t mode) {
#ifdef MACO_GEN_MODE7
    gen_m7_mode = mode;
#endif
#if defined(MACO_GEN_SSF_MODE7) || defined(MACO_SCD_H32)
    VDP_setScreenWidth256();
#else
    if (mode == 3) VDP_setScreenWidth320();
    else VDP_setScreenWidth320();
#endif
}
void maco_gen_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
#ifdef MACO_GEN_MODE7
    if (layer == 1) {
        gen_m7_sky_sx = sx;
        gen_m7_sky_sy = sy;
        return;
    }
#endif
    if (layer == 0) {
        VDP_setHorizontalScroll(BG_A, -sx);
        VDP_setVerticalScroll(BG_A, sy);
    } else if (layer == 1) {
        VDP_setHorizontalScroll(BG_B, -sx);
        VDP_setVerticalScroll(BG_B, sy);
    }
}
#ifdef MACO_GEN_MODE7
void maco_gen_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                               int16_t angle, int16_t px, int16_t py) {
    (void)sy;
    if (layer == 0) {
        gen_m7_zoom = sx ? sx : 100;
        gen_m7_cam_a = angle;
        gen_m7_cam_x = px;
        gen_m7_cam_y = py;
#ifdef MACO_GEN_FAST_MODE7
        gen_m7_a_idx = gen_m7_compute_a_idx(angle);
#endif
    }
}
void maco_gen_mode7_set_options(uint8_t oob, uint8_t fog_str, uint8_t fog_rows) {
    (void)oob; (void)fog_str; (void)fog_rows;
}
int16_t maco_gen_mode7_horizon(void) {
    return (int16_t)M7_HORIZON_Y;
}
void maco_gen_mode7_project(int16_t wx, int16_t wy, int16_t *sx, int16_t *sy,
                            int16_t *depth, int16_t *vis) {
    *vis = 0;
    *depth = 0;
    *sx = 0;
    *sy = 0;
    int16_t dx = (int16_t)(wx - gen_m7_cam_x);
    int16_t dy = (int16_t)(wy - gen_m7_cam_y);
    int16_t adx = dx < 0 ? (int16_t)-dx : dx;
    int16_t ady = dy < 0 ? (int16_t)-dy : dy;
    if ((adx + ady) > 290) return;
#ifdef MACO_GEN_SSF_MODE7
    /* Exact 128-angle kernel trig + zero-division reciprocal LUT projection. */
    uint16_t a_idx = gen_m7_a_idx;
    int16_t fx_q8 = m7_ssf_cos_q8[a_idx];
    int16_t fy_q8 = m7_ssf_sin_q8[a_idx];
    int32_t m1, m2;
    __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fx_q8), "0"((int32_t)dx));
    __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fy_q8), "0"((int32_t)dy));
    int16_t fwd = (int16_t)((m1 + m2 + 128) >> 8);
    if (fwd < 12 || fwd > 290) return;
    __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fy_q8), "0"((int32_t)(-dx)));
    __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fx_q8), "0"((int32_t)dy));
    int16_t lat = (int16_t)((m1 + m2 + 128) >> 8);
    int16_t alat = lat < 0 ? (int16_t)-lat : lat;
    if (alat > (int16_t)(fwd + 48)) return;
    int16_t out_y = m7_ssf_sy_lut[fwd];
    int16_t inv = m7_ssf_inv_q8[fwd];
    int32_t lm;
    __asm__("muls.w %1, %0" : "=d"(lm) : "d"(inv), "0"((int32_t)lat));
    int16_t out_x = (int16_t)(128 + (int16_t)((lm + 128) >> 8));
    if (out_x < -32 || out_x > 288) return;
    *sx = out_x;
    *sy = out_y;
    *depth = fwd;
    *vis = 1;
#else
    int16_t fx_q8 = gen_cos_q8(gen_m7_cam_a);
    int16_t fy_q8 = gen_sin_q8(gen_m7_cam_a);
    int32_t m1, m2;
    __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fx_q8), "0"((int32_t)dx));
    __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fy_q8), "0"((int32_t)dy));
    int16_t fwd = (int16_t)((m1 + m2 + 128) >> 8);
    if (fwd < 16 || fwd > 290) return;
    __asm__("muls.w %1, %0" : "=d"(m1) : "d"(fy_q8), "0"((int32_t)(-dx)));
    __asm__("muls.w %1, %0" : "=d"(m2) : "d"(fx_q8), "0"((int32_t)dy));
    int16_t lat = (int16_t)((m1 + m2 + 128) >> 8);
    int16_t half_w = (int16_t)(M7_COLS * 4);
    int16_t out_y = (int16_t)((M7_HORIZON_Y - 4) + (4200 / fwd));
    int32_t lm;
    __asm__("muls.w %1, %0" : "=d"(lm) : "d"(half_w), "0"((int32_t)lat));
    __asm__("divs.w %1, %0" : "=d"(lm) : "d"(fwd), "0"(lm));
    int16_t out_x = (int16_t)(half_w + (int16_t)lm);
    if (out_x < -32 || out_x > (half_w * 2 + 32)) return;
    *sx = out_x;
    *sy = out_y;
    *depth = fwd;
    *vis = 1;
#endif
}
int16_t maco_gen_mode7_unproject(int16_t sx, int16_t sy, int16_t *wx, int16_t *wy) {
    (void)sx; (void)sy; *wx = 0; *wy = 0;
    return 0;
}
int16_t maco_gen_frame_delta(void) {
#ifdef MACO_GEN_FAST_MODE7
    return gen_m7_vbl_dt;
#else
    return 1;
#endif
}
void maco_gen_mode7_subpx(int16_t fx_q4, int16_t fy_q4) {
#ifdef MACO_GEN_FAST_MODE7
    gen_m7_cam_subx = (int16_t)(fx_q4 & 15);
    gen_m7_cam_suby = (int16_t)(fy_q4 & 15);
#else
    (void)fx_q4; (void)fy_q4;
#endif
}
void maco_gen_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)sy; (void)angle;
    if (alpha < 180) return; /* Skip translucent blobs (no alpha blending on VDP). */
    if (sprite_count >= GENESIS_SPRITE_CAP || id > MACO_SPRITE_ID_MAX) return;
    uint8_t slot = maco_sprite_slot[id];
    if (slot == 255) return;
#ifdef MACO_GEN_HAS_LODS
    /* Automatic hardware LOD selection (32/24/16/8 px) preserving the exact
     * bottom-center ground anchor across all distance transitions. */
    uint8_t base_wt = maco_sprite_wt[slot];
    uint8_t base_ht = maco_sprite_ht[slot];
    uint16_t base_tile = maco_sprite_base[slot];
    uint8_t use_wt = base_wt;
    uint8_t use_ht = base_ht;
    uint16_t use_tile = base_tile;
    int16_t scl = (sx > 0) ? sx : 100;
    int16_t eff_scl = (scl > 100) ? 100 : scl;
    int16_t ground_y = (int16_t)(y + (int16_t)(((int32_t)base_ht * 4 * eff_scl) / 100));
    if (scl < 100) {
        if (base_wt == 4 && base_ht == 4) {
            if (scl < 34 && maco_sprite_lod8_base[slot] != 0xFFFFu) {
                use_wt = 1; use_ht = 1; use_tile = maco_sprite_lod8_base[slot];
            } else if (scl < 58 && maco_sprite_lod16_base[slot] != 0xFFFFu) {
                use_wt = 2; use_ht = 2; use_tile = maco_sprite_lod16_base[slot];
            } else if (scl < 82 && maco_sprite_lod24_base[slot] != 0xFFFFu) {
                use_wt = 3; use_ht = 3; use_tile = maco_sprite_lod24_base[slot];
            }
        } else if (base_wt == 2 && base_ht == 2) {
            if (scl < 58 && maco_sprite_lod8_base[slot] != 0xFFFFu) {
                use_wt = 1; use_ht = 1; use_tile = maco_sprite_lod8_base[slot];
            }
        }
    }
    gen_tile[sprite_count] = (uint16_t)(SPR_BASE + use_tile);
    gen_sx[sprite_count] = (int16_t)(x - (int16_t)(use_wt << 2));
    gen_sy[sprite_count] = (int16_t)(ground_y - (int16_t)(use_ht << 3));
    gen_flip[sprite_count] = flip;
    gen_m7_wt[sprite_count] = use_wt;
    gen_m7_ht[sprite_count] = use_ht;
    ++sprite_count;
#else
    /* Cull tiny distant large sprites (wt >= 4) when a game doesn't supply 16x16 LODs. */
    if (y >= M7_HORIZON_Y && sx > 0 && sx < 55 && maco_sprite_wt[slot] >= 4) return;
    plat_draw_sprite((uint8_t)id, x, y, flip);
#endif
}
#endif
void maco_gen_set_blend(uint8_t mode, uint8_t alpha) {
    (void)alpha;
    VDP_setHilightShadow(mode == 4 ? TRUE : FALSE);
}
void maco_gen_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    if (x2 > x1 && y2 > y1) {
        VDP_setWindowHPos(FALSE, (uint16_t)(x1 >> 3));
        VDP_setWindowVPos(FALSE, (uint16_t)(y1 >> 3));
    } else {
        VDP_setWindowHPos(FALSE, 0);
        VDP_setWindowVPos(FALSE, 0);
    }
}

static int16_t gen_hscroll_line[224];

void maco_gen_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) {
    static const int8_t wave[8] = {0, 2, 4, 2, 0, -2, -4, -2};
#ifdef MACO_GEN_MODE7
    if (gen_m7_mode == 7) return;
#endif
    if (type == 0) {
        VDP_setScrollingMode(HSCROLL_PLANE, VSCROLL_PLANE);
        return;
    }
    VDP_setScrollingMode(HSCROLL_LINE, VSCROLL_PLANE);
    if (type == 1) {
        /* FX_RASTER_WAVE: sine-like per-scanline horizontal scroll */
        int16_t amp = p2 > 0 ? p2 : 1;
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = (int16_t)(-(p1 + (wave[((y >> 3) + (uint16_t)(p1 >> 2)) & 7] * amp) / 4));
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    } else if (type == 2) {
        /* FX_MODE7_ROAD: perspective-weighted per-scanline H-scroll table (OutRun style).
         * Keeps the sky/HUD band fixed above the horizon and scales horizontal shift
         * toward the bottom of the screen for a pseudo-3D road feel on stock VDP. */
        uint16_t horizon = (uint16_t)(p2 > 32 && p2 < 180 ? p2 : 84);
        int16_t span = (int16_t)(224 - horizon);
        for (uint16_t y = 0; y < horizon; y++) {
            gen_hscroll_line[y] = 0;
        }
        for (uint16_t y = horizon; y < 224; y++) {
            int32_t d = (int32_t)(y - horizon + 1);
            int32_t persp = (d * d) / (int32_t)span;
            gen_hscroll_line[y] = (int16_t)(-((int32_t)p1 * persp) / (int32_t)span);
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    } else if (type == 4) {
        /* FX_SPLIT_SCROLL: fixed top HUD band, scrolled playfield below */
        uint16_t split = (uint16_t)(p2 > 0 && p2 < 200 ? p2 : 32);
        for (uint16_t y = 0; y < 224; y++) {
            gen_hscroll_line[y] = y < split ? 0 : (int16_t)(-p1);
        }
        VDP_setHorizontalScrollLine(BG_A, 0, gen_hscroll_line, 224, CPU);
    }
}

int main(bool hardReset) { (void)hardReset; maco_run(); return 0; }
