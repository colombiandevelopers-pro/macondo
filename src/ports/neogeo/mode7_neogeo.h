/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Neo Geo AES/MVS & Neo Geo CD LSPC2 Mode 7 engine. GPL-2.0.
 *
 * Uses zero software framebuffers:
 *   - 80 vertical sprite strips shrunk horizontally to 4 px (SCB2 H-shrink = 0x3,
 *     which samples columns 2, 4, 8, 12 of each 16x16 tile -> exact 2+2 blocks).
 *   - 32 vertical tiles per strip shrunk vertically to fill horizon..224 exactly.
 *   - 2x2 macro-pixel C-ROM / SPR RAM dictionary with K = 12 colors
 *     (12^4 = 20,736 tiles = 2.53 MiB), leaving ~1.47 MiB free even inside
 *     Neo Geo CD's 4 MiB SPR RAM hard limit for sky, karts, palms, and HUD.
 *   - VRAM double-buffered strips: Buffer A = sprites 1..80, Buffer B = 81..160.
 *     Back buffer is written via VRAM_INCREMENT = 64 (32 address writes +
 *     2,560 data writes per frame) while active buffer scans out tear-free;
 *     VBlank flips visibility atomically via SCB3 only (160 word writes).
 *   - Sky strip and perspective-scaled game sprites use normal hardware sprites
 *     (161..380) with native LSPC2 SCB2 shrinking for zero-cost scaling. */
#ifndef MACONDO_NEOGEO_MODE7_H
#define MACONDO_NEOGEO_MODE7_H

#include <stdint.h>

#define NG_M7_STRIPS     80u
#define NG_M7_TILE_ROWS  16u
#define NG_M7_BUF0_SPR   1u
#define NG_M7_BUF1_SPR   (NG_M7_BUF0_SPR + NG_M7_STRIPS)        /* 81 */
#define NG_M7_OBJ_SPR    (NG_M7_BUF1_SPR + NG_M7_STRIPS)        /* 161 */
#define NG_M7_MAX_SPR    381u
#define NG_M7_W          160
#define NG_M7_SCREEN_H   224

#define NG_M7_K          12u

static inline void ng_m7_wait_16(void) {
    __asm__ volatile("nop\nnop\nnop\nnop" : : : "memory");
}

static inline void ng_m7_vram_addr(uint16_t addr) {
    ng_m7_wait_16();
    VRAM_ADDRESS = addr;
    ng_m7_wait_16();
}

static inline int32_t ng_m7_sin_q12(int32_t deg) {
    static const int16_t tbl[91] = {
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
    int32_t a = deg % 360;
    if (a < 0) a += 360;
    if (a <= 90)  return (int32_t)tbl[a];
    if (a <= 180) return (int32_t)tbl[180 - a];
    if (a <= 270) return -(int32_t)tbl[a - 180];
    return -(int32_t)tbl[360 - a];
}

/* Zero-multiply 2x2 dictionary tile ID offsets (K = 12 opaque colors: 1..12). */
static const uint16_t ng_m7_t0[16] = { 0,0,1,2,3,4,5,6,7,8,9,10,11,11,11,11 };
static const uint16_t ng_m7_t1[16] = { 0,0,12,24,36,48,60,72,84,96,108,120,132,132,132,132 };
static const uint16_t ng_m7_t2[16] = { 0,0,144,288,432,576,720,864,1008,1152,1296,1440,1584,1584,1584,1584 };
static const uint16_t ng_m7_t3[16] = { 0,0,1728,3456,5184,6912,8640,10368,12096,13824,15552,17280,19008,19008,19008,19008 };

static uint16_t ng_m7_inv_dz[256];
static uint8_t  ng_m7_inv_ready;
static uint8_t  ng_m7_active;
static uint8_t  ng_m7_back_buf;
static uint8_t  ng_m7_scb_ready;
static uint8_t  ng_m7_row0[NG_M7_W];
static uint8_t  ng_m7_row1[NG_M7_W];
static uint16_t ng_m7_horizon_y = 84;
static uint8_t  ng_m7_vshrink = 0x46;

/* Initialize SCB1 palette attr, SCB2 shrink, SCB3 hidden Y, and SCB4 X for
 * both VRAM strip pools (1..80 and 81..160). Called once when Mode 7 activates. */
static void ng_m7_setup_buffers(uint16_t dict_base, uint16_t dict_pal, uint16_t horizon_y) {
    unsigned buf, s, r;
    uint16_t target_h;
    uint16_t vsh;
    uint16_t scb2;

    if (!ng_m7_inv_ready) {
        unsigned k;
        ng_m7_inv_dz[0] = 4096u;
        for (k = 1; k < 256u; k++) ng_m7_inv_dz[k] = (uint16_t)(4096u / k);
        ng_m7_inv_ready = 1u;
    }
    if (horizon_y < 16u) horizon_y = 16u;
    if (horizon_y > 160u) horizon_y = 160u;
    target_h = (uint16_t)(NG_M7_SCREEN_H - horizon_y);
    /* 16 tiles = 256 px native (never wraps LSPC2 bottom-half mirror!).
     * Scale proportionally via SCB2 V-shrink so floor fills horizon..224. */
    vsh = (uint16_t)((target_h * 255u) / 256u);
    if (vsh < 0x20u) vsh = 0x20u;
    if (vsh > 0xFFu) vsh = 0xFFu;
    ng_m7_horizon_y = horizon_y;
    ng_m7_vshrink = (uint8_t)vsh;
    scb2 = (uint16_t)(0x0300u | vsh); /* H-shrink=3 (4 px wide), V-shrink=vsh */

    {
        uint16_t sr;
        __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(sr) : : "memory");
        for (buf = 0; buf < 2u; buf++) {
            uint16_t base = buf ? NG_M7_BUF1_SPR : NG_M7_BUF0_SPR;
            ng_m7_vram_addr((uint16_t)(0x8000u + base));
            VRAM_INCREMENT = 1;
            for (s = 0; s < NG_M7_STRIPS; s++) {
                VRAM_DATA = scb2;
                __asm__ volatile("nop" : : : "memory");
            }
            ng_m7_vram_addr((uint16_t)(0x8200u + base));
            VRAM_INCREMENT = 1;
            for (s = 0; s < NG_M7_STRIPS; s++) {
                VRAM_DATA = 1u; /* hidden until flipped visible */
                __asm__ volatile("nop" : : : "memory");
            }
            ng_m7_vram_addr((uint16_t)(0x8400u + base));
            VRAM_INCREMENT = 1;
            for (s = 0; s < NG_M7_STRIPS; s++) {
                VRAM_DATA = (uint16_t)(((s * 4u) & 511u) << 7);
                __asm__ volatile("nop" : : : "memory");
            }
            /* Pre-fill SCB1 attribute words (palette bank) and base tile. */
            VRAM_INCREMENT = 1;
            for (s = 0; s < NG_M7_STRIPS; s++) {
                ng_m7_vram_addr((uint16_t)((base + s) * 64u));
                for (r = 0; r < NG_M7_TILE_ROWS; r++) {
                    VRAM_DATA = dict_base;
                    __asm__ volatile("nop" : : : "memory");
                    VRAM_DATA = (uint16_t)(dict_pal << 8);
                    __asm__ volatile("nop" : : : "memory");
                }
            }
        }
        __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "memory");
    }
    ng_m7_scb_ready = 1u;
}

/* Sample one 160-pixel Mode 7 scanline from the packed 4bpp floor texture. */
static void ng_m7_sample_row(uint8_t *out, const uint8_t *floor_px, int fw, int fh,
                             int fstride, int is_512, int is_256, int y_shift,
                             int x_mask, int y_mask, uint8_t grass_c,
                             int32_t cx_q16, int32_t cy_q16,
                             int32_t fx, int32_t fy, int32_t rx, int32_t ry,
                             int32_t proj, int32_t dz) {
    int32_t dist_q4, step_x, step_y, wx, wy;
    int i;
    if (dz < 1) dz = 1;
    if (dz > 255) dz = 255;
    dist_q4 = (proj * (int32_t)ng_m7_inv_dz[dz]) >> 8;
    step_x = (rx * dist_q4) / 80; /* 160 samples across viewport -> half_w = 80 */
    step_y = (ry * dist_q4) / 80;
    wx = cx_q16 + fx * dist_q4 - step_x * 80;
    wy = cy_q16 + fy * dist_q4 - step_y * 80;

    if (is_512 || is_256) {
        int32_t wx_end = wx + step_x * (NG_M7_W - 1);
        int32_t wy_end = wy + step_y * (NG_M7_W - 1);
        int32_t tx0 = wx >> 16, ty0 = wy >> 16;
        int32_t tx1 = wx_end >> 16, ty1 = wy_end >> 16;
        if ((uint32_t)tx0 < (uint32_t)fw && (uint32_t)tx1 < (uint32_t)fw &&
            (uint32_t)ty0 < (uint32_t)fh && (uint32_t)ty1 < (uint32_t)fh) {
            for (i = 0; i < NG_M7_W; i++) {
                uint32_t ux = (uint32_t)wx >> 16;
                uint32_t uy = (uint32_t)wy >> 16;
                uint8_t b = floor_px[(uy << y_shift) + (ux >> 1)];
                out[i] = (ux & 1u) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
                wx += step_x;
                wy += step_y;
            }
            return;
        }
    }
    for (i = 0; i < NG_M7_W; i++) {
        int32_t ix = wx >> 16;
        int32_t iy = wy >> 16;
        if (ix >= 0 && ix < fw && iy >= 0 && iy < fh) {
            uint8_t b = floor_px[iy * fstride + (ix >> 1)];
            out[i] = (ix & 1) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
        } else if (is_512 || is_256) {
            int wxm = ix & x_mask;
            int wym = iy & y_mask;
            uint8_t b = floor_px[(wym << y_shift) + (wxm >> 1)];
            out[i] = (wxm & 1) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
        } else {
            out[i] = grass_c;
        }
        wx += step_x;
        wy += step_y;
    }
}

/* Render the full Mode 7 floor into the hidden VRAM sprite buffer (80 strips).
 * Also draws the scrolling sky strip into sprites 161.. first. */
static void ng_m7_render(const uint8_t *floor_px, uint16_t fw, uint16_t fh,
                         uint8_t world_shift, uint16_t dict_base, uint16_t dict_pal,
                         const ConsoleImage *sky_img,
                         int16_t cam_x, int16_t cam_y, int16_t cam_a,
                         int16_t zoom, int16_t sky_scroll, int16_t sky_sy,
                         uint16_t *next_spr) {
    uint16_t horizon = (sky_sy > 0 && sky_sy < 160) ? (uint16_t)sky_sy : 84u;
    uint16_t base_spr = ng_m7_back_buf ? NG_M7_BUF1_SPR : NG_M7_BUF0_SPR;
    int32_t fx, fy, rx, ry, cx_q16, cy_q16, proj, scale_pct;
    int fstride, is_512, is_256, y_shift, x_mask, y_mask;
    uint8_t grass_c;
    unsigned r, s;
    uint16_t target_h;

    if (!floor_px || !fw || !fh || !dict_base) return;
    if (!ng_m7_scb_ready || ng_m7_horizon_y != horizon) {
        ng_m7_setup_buffers(dict_base, dict_pal, horizon);
    }
    ng_m7_active = 1u;

    /* 1. Draw scrolling sky strip using hardware sprites starting at 161. */
    *next_spr = NG_M7_OBJ_SPR;
    {
        uint16_t sr;
        __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(sr) : : "memory");
        if (sky_img && sky_img->width && sky_img->height) {
            int sw = (int)sky_img->width;
            int sh = (int)sky_img->height;
            int rows = (sh + 15) / 16;
            int cols_img = (sw + 15) / 16;
            int scroll_x = (int)sky_scroll % sw;
            int start_tile_col, sub_x, draw_x, col;
            if (scroll_x < 0) scroll_x += sw;
            start_tile_col = scroll_x >> 4;
            sub_x = scroll_x & 15;
            draw_x = -sub_x;
            if (rows > 32) rows = 32;
            for (col = 0; draw_x < 320 && *next_spr < NG_M7_MAX_SPR; col++, draw_x += 16) {
                int scol = (start_tile_col + col) % cols_img;
                uint16_t sprite = (*next_spr)++;
                unsigned tr;
                uint16_t sky_y = 16u; /* top of visible 224-line screen */
                ng_m7_vram_addr((uint16_t)(sprite * 64u));
                VRAM_INCREMENT = 1;
                for (tr = 0; tr < (unsigned)rows; tr++) {
                    VRAM_DATA = console_image_tile(sky_img, (uint16_t)(scol * rows + (int)tr));
                    __asm__ volatile("nop" : : : "memory");
                    VRAM_DATA = (uint16_t)(sky_img->native_palette << 8);
                    __asm__ volatile("nop" : : : "memory");
                }
                ng_m7_vram_addr((uint16_t)(0x8000u + sprite));
                VRAM_DATA = 0x0FFFu;
                ng_m7_vram_addr((uint16_t)(0x8200u + sprite));
                VRAM_DATA = (uint16_t)((((512u - sky_y) & 511u) << 7) | (unsigned)rows);
                ng_m7_vram_addr((uint16_t)(0x8400u + sprite));
                VRAM_DATA = (uint16_t)((draw_x & 511) << 7);
            }
        }
        __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "memory");
    }

    /* 2. Compute affine floor strips directly into the hidden VRAM pool. */
    fx = ng_m7_sin_q12((int32_t)cam_a + 90);
    fy = ng_m7_sin_q12((int32_t)cam_a);
    rx = -fy;
    ry = fx;
    scale_pct = zoom > 0 ? (int32_t)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    proj = ((4200 * 100) / scale_pct) >> world_shift;
    cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
    cy_q16 = ((int32_t)cam_y << 16) >> world_shift;

    fstride = ((int)fw + 1) >> 1;
    is_512 = (fw == 512u && fh == 512u);
    is_256 = (fw == 256u && fh == 256u);
    y_shift = is_512 ? 8 : (is_256 ? 7 : 0);
    x_mask = (int)fw - 1;
    y_mask = (int)fh - 1;
    grass_c = (uint8_t)(floor_px[0] & 0x0Fu);
    if (grass_c < 1u || grass_c > NG_M7_K) grass_c = 1u;

    target_h = (uint16_t)(NG_M7_SCREEN_H - horizon);
    for (r = 0; r < NG_M7_TILE_ROWS; r++) {
        int32_t dz0 = (int32_t)((r * 2u) * target_h) / (int32_t)(NG_M7_TILE_ROWS * 2u) + 1;
        int32_t dz1 = (int32_t)((r * 2u + 1u) * target_h) / (int32_t)(NG_M7_TILE_ROWS * 2u) + 1;
        ng_m7_sample_row(ng_m7_row0, floor_px, (int)fw, (int)fh, fstride,
                         is_512, is_256, y_shift, x_mask, y_mask, grass_c,
                         cx_q16, cy_q16, fx, fy, rx, ry, proj, dz0);
        ng_m7_sample_row(ng_m7_row1, floor_px, (int)fw, (int)fh, fstride,
                         is_512, is_256, y_shift, x_mask, y_mask, grass_c,
                         cx_q16, cy_q16, fx, fy, rx, ry, proj, dz1);

        /* Step across all 80 strips in a single VRAM_INCREMENT = 64 burst! */
        {
            uint16_t sr;
            __asm__ volatile("move.w %%sr,%0\nori.w #0x700,%%sr" : "=d"(sr) : : "memory");
            ng_m7_vram_addr((uint16_t)(base_spr * 64u + r * 2u));
            VRAM_INCREMENT = 64;
            for (s = 0; s < NG_M7_STRIPS; s++) {
                unsigned x = s << 1;
                uint16_t tile_id = (uint16_t)(dict_base +
                    ng_m7_t0[ng_m7_row0[x]] +
                    ng_m7_t1[ng_m7_row0[x + 1u]] +
                    ng_m7_t2[ng_m7_row1[x]] +
                    ng_m7_t3[ng_m7_row1[x + 1u]]);
                VRAM_DATA = tile_id;
                __asm__ volatile("nop" : : : "memory");
            }
            VRAM_INCREMENT = 1;
            __asm__ volatile("move.w %0,%%sr" : : "d"(sr) : "memory");
        }
    }
}

/* Atomically flip double-buffered Mode 7 strip visibility inside VBlank. */
static void ng_m7_flip_buffers(void) {
    uint16_t show_base = ng_m7_back_buf ? NG_M7_BUF1_SPR : NG_M7_BUF0_SPR;
    uint16_t hide_base = ng_m7_back_buf ? NG_M7_BUF0_SPR : NG_M7_BUF1_SPR;
    uint16_t screen_y = (uint16_t)(16u + ng_m7_horizon_y);
    uint16_t scb3_show = (uint16_t)((((512u - screen_y) & 511u) << 7) | NG_M7_TILE_ROWS);
    unsigned s;

    ng_m7_vram_addr((uint16_t)(0x8200u + hide_base));
    VRAM_INCREMENT = 1;
    for (s = 0; s < NG_M7_STRIPS; s++) {
        VRAM_DATA = 1u;
        __asm__ volatile("nop" : : : "memory");
    }
    ng_m7_vram_addr((uint16_t)(0x8200u + show_base));
    VRAM_INCREMENT = 1;
    for (s = 0; s < NG_M7_STRIPS; s++) {
        VRAM_DATA = scb3_show;
        __asm__ volatile("nop" : : : "memory");
    }
    ng_m7_back_buf ^= 1u;
}

#endif /* MACONDO_NEOGEO_MODE7_H */
