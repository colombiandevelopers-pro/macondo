/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Shared C90-safe 4bpp chunky Mode 7 scanline rasterizer and scaled sprite
 * renderer for 16-color consoles and retro computers:
 *   - Row-major low-nibble-first (cdi, pc98, x68000, amiga, cd32, archimedes)
 *   - Column-major 8x8 tile high-nibble-first (supracan)
 *
 * Pure integer Q12/Q16 math, zero malloc, zero 64-bit arithmetic, C90 clean
 * (compatible with CD-i XCC and Archimedes Norcroft C90). */
#ifndef MACONDO_COMMON_MODE7_4BPP_H
#define MACONDO_COMMON_MODE7_4BPP_H

#include <stdint.h>
#include "console_assets.h"

static int32_t m7_4bpp_sin_q12(int32_t deg) {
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

static uint16_t m7_4bpp_inv_dz[256];
static uint8_t m7_4bpp_inv_ready;

static void m7_4bpp_init_inv(void) {
    unsigned k;
    if (m7_4bpp_inv_ready) return;
    m7_4bpp_inv_dz[0] = 4096u;
    for (k = 1; k < 256u; k++) {
        m7_4bpp_inv_dz[k] = (uint16_t)(4096u / k);
    }
    m7_4bpp_inv_ready = 1u;
}

/* Read one 4-bit pixel index from a packed 4bpp ConsoleImage row. */
static uint8_t m7_4bpp_get_px(const uint8_t *row, int x, int high_first) {
    uint8_t b = row[x >> 1];
    if (high_first) {
        return (x & 1) ? (uint8_t)(b & 0x0Fu) : (uint8_t)(b >> 4);
    }
    return (x & 1) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
}

/* Write one 4-bit pixel to a row-major linear chunky buffer (low nibble = left). */
static void m7_4bpp_put_linear(uint8_t *dst_row, int x, uint8_t c) {
    uint8_t *p = dst_row + (x >> 1);
    if (x & 1) {
        *p = (uint8_t)((*p & 0x0Fu) | (uint8_t)(c << 4));
    } else {
        *p = (uint8_t)((*p & 0xF0u) | (c & 0x0Fu));
    }
}

/* Fast 2x2 chunky Mode 7 renderer for row-major 4bpp linear canvases
 * (low nibble = leftmost pixel, width even, row_bytes = dst_w / 2). */
static void m7_4bpp_render_linear(uint8_t *dst, int dst_w, int dst_h,
                                  const ConsoleImage *floor_img,
                                  const ConsoleImage *sky_img,
                                  int16_t cam_x, int16_t cam_y, int16_t cam_a,
                                  int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    int fw, fh, fstride, half_w, horizon, scale_pct, proj, y, x;
    int32_t fx, fy, rx, ry, cx_q16, cy_q16;
    uint8_t world_shift, grass_px, grass_byte;
    const uint8_t *floor_px;
    int row_bytes = dst_w >> 1;
    int is_512, is_256, x_mask, y_mask, y_shift;
    int16_t f_max_x, f_max_y;

    if (!dst || !floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height) {
        return;
    }
    m7_4bpp_init_inv();
    fw = (int)floor_img->width;
    fh = (int)floor_img->height;
    fstride = (fw + 1) >> 1;
    floor_px = (const uint8_t *)(const void *)floor_img->pixels;
    half_w = dst_w >> 1;
    horizon = ((int)sky_sy > 0 && (int)sky_sy < dst_h - 16)
              ? (int)sky_sy : ((dst_h * 7) / 20);
    if (horizon < 16) horizon = 16;
    if (horizon > dst_h - 16) horizon = dst_h - 16;

    /* 1. Scrolling parallax sky band above horizon. */
    if (sky_img && sky_img->pixels && sky_img->width && sky_img->height) {
        int sw = (int)sky_img->width;
        int sh = (int)sky_img->height;
        int sstride = (sw + 1) >> 1;
        const uint8_t *sky_px = (const uint8_t *)(const void *)sky_img->pixels;
        int base_sx = (int)sky_scroll % sw;
        if (base_sx < 0) base_sx += sw;
        for (y = 0; y < horizon; y++) {
            int sy = (y * sh) / horizon;
            const uint8_t *srow;
            uint8_t *drow = dst + y * row_bytes;
            int sx = base_sx;
            if (sy >= sh) sy = sh - 1;
            srow = sky_px + sy * sstride;
            if ((base_sx & 1) == 0 && (sw & 1) == 0) {
                /* Byte-aligned fast memcpy for even sky scroll. */
                int sbytes = sw >> 1;
                int off = base_sx >> 1;
                int done = 0;
                while (done < row_bytes) {
                    int chunk = sbytes - off;
                    int i;
                    if (chunk > row_bytes - done) chunk = row_bytes - done;
                    for (i = 0; i < chunk; i++) drow[done + i] = srow[off + i];
                    done += chunk;
                    off = 0;
                }
            } else {
                for (x = 0; x < dst_w; x += 2) {
                    uint8_t p0, p1;
                    p0 = m7_4bpp_get_px(srow, sx, 0);
                    if (++sx >= sw) sx = 0;
                    p1 = m7_4bpp_get_px(srow, sx, 0);
                    if (++sx >= sw) sx = 0;
                    drow[x >> 1] = (uint8_t)(p0 | (uint8_t)(p1 << 4));
                }
            }
        }
    } else {
        uint8_t *p = dst;
        int count = horizon * row_bytes;
        int i;
        for (i = 0; i < count; i++) p[i] = 0u;
    }

    /* 2. Fast 2x2 chunky Mode 7 perspective floor. */
    world_shift = (floor_img->native_tile <= 3u) ? (uint8_t)floor_img->native_tile : 0u;
    fx = m7_4bpp_sin_q12((int32_t)cam_a + 90); /* cos */
    fy = m7_4bpp_sin_q12((int32_t)cam_a);      /* sin */
    rx = -fy;
    ry = fx;
    scale_pct = zoom > 0 ? (int)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    proj = ((4200 * 100) / scale_pct) >> world_shift;
    cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
    cy_q16 = ((int32_t)cam_y << 16) >> world_shift;

    grass_px = m7_4bpp_get_px(floor_px, 0, 0);
    if (!grass_px) grass_px = m7_4bpp_get_px(floor_px + (fh >> 1) * fstride, fw >> 1, 0);
    grass_byte = (uint8_t)(grass_px | (uint8_t)(grass_px << 4));

    is_512 = (fw == 512 && fh == 512);
    is_256 = (fw == 256 && fh == 256);
    x_mask = fw - 1;
    y_mask = fh - 1;
    y_shift = is_512 ? 8 : (is_256 ? 7 : 0);
    f_max_x = (int16_t)fw;
    f_max_y = (int16_t)fh;

    for (y = horizon; y < dst_h; y += 2) {
        int32_t dz = (int32_t)(y - horizon) + 1;
        int32_t dist_q4;
        int32_t step_x, step_y, step_x2, step_y2;
        int32_t wx, wy, wx_end, wy_end;
        int32_t tx0, ty0, tx1, ty1;
        uint8_t *drow = dst + y * row_bytes;
        uint8_t *drow2 = (y + 1 < dst_h) ? (drow + row_bytes) : (uint8_t *)0;
        int pairs = dst_w >> 1;

        if (dz > 255) dz = 255;
        dist_q4 = ((int32_t)proj * (int32_t)m7_4bpp_inv_dz[dz]) >> 8;
        /* Match common/mode7.h: side_step = dist / half_w.
         * dist_q4 * rx is Q16; divide by half_w (160) -> approximate with (val * 410) >> 16. */
        step_x = ((rx * dist_q4) / (half_w > 0 ? half_w : 160));
        step_y = ((ry * dist_q4) / (half_w > 0 ? half_w : 160));
        step_x2 = step_x << 1;
        step_y2 = step_y << 1;
        wx = cx_q16 + fx * dist_q4 - step_x * half_w;
        wy = cy_q16 + fy * dist_q4 - step_y * half_w;

        wx_end = wx + step_x * (dst_w - 2);
        wy_end = wy + step_y * (dst_w - 2);
        tx0 = wx >> 16;
        ty0 = wy >> 16;
        tx1 = wx_end >> 16;
        ty1 = wy_end >> 16;

        if ((is_512 || is_256) &&
            (uint32_t)tx0 < (uint32_t)f_max_x && (uint32_t)tx1 < (uint32_t)f_max_x &&
            (uint32_t)ty0 < (uint32_t)f_max_y && (uint32_t)ty1 < (uint32_t)f_max_y) {
            /* Fast branchless span completely inside floor texture. */
            for (x = 0; x < pairs; x++) {
                uint32_t ux = (uint32_t)wx >> 16;
                uint32_t uy = (uint32_t)wy >> 16;
                uint8_t b = floor_px[(uy << y_shift) + (ux >> 1)];
                uint8_t c = (ux & 1u) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
                drow[x] = (uint8_t)(c | (uint8_t)(c << 4));
                wx += step_x2;
                wy += step_y2;
            }
        } else if (!(is_512 || is_256) &&
                   ((tx0 < 0 && tx1 < 0) || (tx0 >= fw && tx1 >= fw) ||
                    (ty0 < 0 && ty1 < 0) || (ty0 >= fh && ty1 >= fh))) {
            /* Entire scanline outside non-pow2 map: fill with OOB grass color. */
            for (x = 0; x < pairs; x++) {
                drow[x] = grass_byte;
            }
        } else {
            /* Mixed in-bounds / OOB scanline with power-of-2 wrap fallback. */
            for (x = 0; x < pairs; x++) {
                int32_t ix = wx >> 16;
                int32_t iy = wy >> 16;
                uint8_t c;
                if (ix >= 0 && ix < fw && iy >= 0 && iy < fh) {
                    const uint8_t *srow = floor_px + iy * fstride;
                    uint8_t b = srow[ix >> 1];
                    c = (ix & 1) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
                } else if (is_512 || is_256) {
                    int wxm = ix & x_mask;
                    int wym = iy & y_mask;
                    uint8_t b = floor_px[(wym << y_shift) + (wxm >> 1)];
                    c = (wxm & 1) ? (uint8_t)(b >> 4) : (uint8_t)(b & 0x0Fu);
                } else {
                    c = grass_px;
                }
                drow[x] = (uint8_t)(c | (uint8_t)(c << 4));
                wx += step_x2;
                wy += step_y2;
            }
        }

        if (drow2) {
            int i;
            for (i = 0; i < pairs; i++) drow2[i] = drow[i];
        }
    }
}

/* Scaled/rotated 4bpp sprite blitter for row-major low-nibble-first canvases.
 * Supports arbitrary scale (sx_pct, sy_pct) and rotation (angle_deg). */
static void m7_4bpp_sprite_ex_linear(uint8_t *dst, int dst_w, int dst_h,
                                     const ConsoleImage *image,
                                     int16_t cx, int16_t cy, uint8_t flip,
                                     int16_t sx_pct, int16_t sy_pct,
                                     int16_t angle_deg, uint8_t alpha) {
    int iw, ih, istride, row_bytes, dw, dh, x0, y0, x1, y1, dy, dx;
    int32_t ca, sa, inv_sx, inv_sy;
    const uint8_t *src_px;

    if (!dst || !image || !image->pixels || !image->width || !image->height || alpha < 16u) {
        return;
    }
    if (sx_pct <= 0) sx_pct = 100;
    if (sy_pct <= 0) sy_pct = 100;
    iw = (int)image->width;
    ih = (int)image->height;
    istride = (iw + 1) >> 1;
    row_bytes = dst_w >> 1;
    src_px = (const uint8_t *)(const void *)image->pixels;

    if (angle_deg == 0) {
        /* Fast axis-aligned scaled sprite path (karts, palms, signs, shadows). */
        dw = (iw * (int)sx_pct + 50) / 100;
        dh = (ih * (int)sy_pct + 50) / 100;
        if (dw < 1) dw = 1;
        if (dh < 1) dh = 1;
        if (dw > dst_w * 2) dw = dst_w * 2;
        if (dh > dst_h * 2) dh = dst_h * 2;
        x0 = (int)cx - (dw >> 1);
        y0 = (int)cy - (dh >> 1);
        x1 = x0 + dw;
        y1 = y0 + dh;
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 > dst_w) x1 = dst_w;
        if (y1 > dst_h) y1 = dst_h;
        inv_sx = ((int32_t)iw << 12) / dw;
        inv_sy = ((int32_t)ih << 12) / dh;
        for (dy = y0; dy < y1; dy++) {
            int sy = (int)(((int32_t)(dy - ((int)cy - (dh >> 1))) * inv_sy) >> 12);
            const uint8_t *srow;
            uint8_t *drow;
            if (sy < 0) sy = 0;
            if (sy >= ih) sy = ih - 1;
            if (flip & 2u) sy = ih - 1 - sy;
            srow = src_px + sy * istride;
            drow = dst + dy * row_bytes;
            for (dx = x0; dx < x1; dx++) {
                int sx = (int)(((int32_t)(dx - ((int)cx - (dw >> 1))) * inv_sx) >> 12);
                uint8_t c;
                if (sx < 0) sx = 0;
                if (sx >= iw) sx = iw - 1;
                if (flip & 1u) sx = iw - 1 - sx;
                c = m7_4bpp_get_px(srow, sx, 0);
                if (c) m7_4bpp_put_linear(drow, dx, c);
            }
        }
        return;
    }

    /* Rotated + scaled sprite path (spinning orbs, banking items). */
    dw = (iw * (int)sx_pct + 50) / 100;
    dh = (ih * (int)sy_pct + 50) / 100;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    {
        int rad = (dw > dh ? dw : dh);
        rad = (rad * 3) >> 2;
        if (rad < 2) rad = 2;
        x0 = (int)cx - rad;
        y0 = (int)cy - rad;
        x1 = (int)cx + rad;
        y1 = (int)cy + rad;
    }
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > dst_w) x1 = dst_w;
    if (y1 > dst_h) y1 = dst_h;
    ca = m7_4bpp_sin_q12((int32_t)angle_deg + 90);
    sa = m7_4bpp_sin_q12((int32_t)angle_deg);
    inv_sx = (100 * 256) / (int32_t)sx_pct;
    inv_sy = (100 * 256) / (int32_t)sy_pct;
    for (dy = y0; dy < y1; dy++) {
        int32_t ry = (int32_t)(dy - (int)cy);
        uint8_t *drow = dst + dy * row_bytes;
        for (dx = x0; dx < x1; dx++) {
            int32_t rx = (int32_t)(dx - (int)cx);
            int32_t ux = ((rx * ca + ry * sa) >> 12);
            int32_t uy = ((-rx * sa + ry * ca) >> 12);
            int sx = (int)((ux * inv_sx) >> 8) + (iw >> 1);
            int sy = (int)((uy * inv_sy) >> 8) + (ih >> 1);
            if (sx >= 0 && sx < iw && sy >= 0 && sy < ih) {
                uint8_t c;
                if (flip & 1u) sx = iw - 1 - sx;
                if (flip & 2u) sy = ih - 1 - sy;
                c = m7_4bpp_get_px(src_px + sy * istride, sx, 0);
                if (c) m7_4bpp_put_linear(drow, dx, c);
            }
        }
    }
}

/* Fast 2x2 chunky Mode 7 renderer for Super A'Can column-major 8x8 tile
 * canvas (high nibble = leftmost pixel, col_bytes = dst_h * 4). */
static void m7_4bpp_render_supracan(uint8_t *canvas, int dst_w, int dst_h,
                                    const ConsoleImage *floor_img,
                                    const ConsoleImage *sky_img,
                                    int16_t cam_x, int16_t cam_y, int16_t cam_a,
                                    int16_t zoom, int16_t sky_scroll, int16_t sky_sy) {
    int fw, fh, fstride, half_w, horizon, scale_pct, proj, y, x;
    int col_bytes = dst_h * 4;
    int32_t fx, fy, rx, ry, cx_q16, cy_q16;
    uint8_t world_shift, grass_px, grass_byte;
    const uint8_t *floor_px;
    int is_512, is_256, x_mask, y_mask, y_shift;
    int pairs = dst_w >> 1;

    if (!canvas || !floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height) {
        return;
    }
    m7_4bpp_init_inv();
    fw = (int)floor_img->width;
    fh = (int)floor_img->height;
    fstride = (fw + 1) >> 1;
    floor_px = (const uint8_t *)(const void *)floor_img->pixels;
    half_w = dst_w >> 1;
    horizon = ((int)sky_sy > 0 && (int)sky_sy < dst_h - 16)
              ? (int)sky_sy : ((dst_h * 7) / 20);
    if (horizon < 16) horizon = 16;
    if (horizon > dst_h - 16) horizon = dst_h - 16;

    /* 1. Sky band above horizon into column-major 8x8 tile bytes. */
    if (sky_img && sky_img->pixels && sky_img->width && sky_img->height) {
        int sw = (int)sky_img->width;
        int sh = (int)sky_img->height;
        int sstride = (sw + 1) >> 1;
        const uint8_t *sky_px = (const uint8_t *)(const void *)sky_img->pixels;
        int base_sx = (int)sky_scroll % sw;
        if (base_sx < 0) base_sx += sw;
        for (y = 0; y < horizon; y++) {
            int sy = (y * sh) / horizon;
            const uint8_t *srow;
            int sx = base_sx;
            if (sy >= sh) sy = sh - 1;
            srow = sky_px + sy * sstride;
            for (x = 0; x < pairs; x++) {
                int px = x << 1;
                uint8_t p0 = m7_4bpp_get_px(srow, sx, 1);
                uint8_t p1;
                if (++sx >= sw) sx = 0;
                p1 = m7_4bpp_get_px(srow, sx, 1);
                if (++sx >= sw) sx = 0;
                canvas[(px >> 3) * col_bytes + y * 4 + ((px >> 1) & 3)] =
                    (uint8_t)((uint8_t)(p0 << 4) | p1);
            }
        }
    } else {
        for (y = 0; y < horizon; y++) {
            for (x = 0; x < pairs; x++) {
                int px = x << 1;
                canvas[(px >> 3) * col_bytes + y * 4 + ((px >> 1) & 3)] = 0u;
            }
        }
    }

    /* 2. Perspective floor in 2x2 chunky blocks directly into tile memory. */
    world_shift = (floor_img->native_tile <= 3u) ? (uint8_t)floor_img->native_tile : 0u;
    fx = m7_4bpp_sin_q12((int32_t)cam_a + 90);
    fy = m7_4bpp_sin_q12((int32_t)cam_a);
    rx = -fy;
    ry = fx;
    scale_pct = zoom > 0 ? (int)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    proj = ((4200 * 100) / scale_pct) >> world_shift;
    cx_q16 = ((int32_t)cam_x << 16) >> world_shift;
    cy_q16 = ((int32_t)cam_y << 16) >> world_shift;

    grass_px = m7_4bpp_get_px(floor_px, 0, 1);
    if (!grass_px) grass_px = m7_4bpp_get_px(floor_px + (fh >> 1) * fstride, fw >> 1, 1);
    grass_byte = (uint8_t)((uint8_t)(grass_px << 4) | grass_px);

    is_512 = (fw == 512 && fh == 512);
    is_256 = (fw == 256 && fh == 256);
    x_mask = fw - 1;
    y_mask = fh - 1;
    y_shift = is_512 ? 8 : (is_256 ? 7 : 0);

    for (y = horizon; y < dst_h; y += 2) {
        int32_t dz = (int32_t)(y - horizon) + 1;
        int32_t dist_q4;
        int32_t step_x, step_y, step_x2, step_y2;
        int32_t wx, wy;
        int has_y2 = (y + 1 < dst_h);

        if (dz > 255) dz = 255;
        dist_q4 = ((int32_t)proj * (int32_t)m7_4bpp_inv_dz[dz]) >> 8;
        step_x = (rx * dist_q4) / (half_w > 0 ? half_w : 160);
        step_y = (ry * dist_q4) / (half_w > 0 ? half_w : 160);
        step_x2 = step_x << 1;
        step_y2 = step_y << 1;
        wx = cx_q16 + fx * dist_q4 - step_x * half_w;
        wy = cy_q16 + fy * dist_q4 - step_y * half_w;

        for (x = 0; x < pairs; x++) {
            int32_t ix = wx >> 16;
            int32_t iy = wy >> 16;
            int px = x << 1;
            int off = (px >> 3) * col_bytes + y * 4 + ((px >> 1) & 3);
            uint8_t c, outb;
            if (ix >= 0 && ix < fw && iy >= 0 && iy < fh) {
                const uint8_t *srow = floor_px + iy * fstride;
                uint8_t b = srow[ix >> 1];
                c = (ix & 1) ? (uint8_t)(b & 0x0Fu) : (uint8_t)(b >> 4);
            } else if (is_512 || is_256) {
                int wxm = ix & x_mask;
                int wym = iy & y_mask;
                uint8_t b = floor_px[(wym << y_shift) + (wxm >> 1)];
                c = (wxm & 1) ? (uint8_t)(b & 0x0Fu) : (uint8_t)(b >> 4);
            } else {
                c = grass_px;
            }
            outb = (uint8_t)((uint8_t)(c << 4) | c);
            canvas[off] = outb;
            if (has_y2) canvas[off + 4] = outb;
            wx += step_x2;
            wy += step_y2;
        }
    }
    (void)grass_byte;
}

static void m7_4bpp_sprite_ex_supracan(uint8_t *canvas, int dst_w, int dst_h,
                                       const ConsoleImage *image,
                                       int16_t cx, int16_t cy, uint8_t flip,
                                       int16_t sx_pct, int16_t sy_pct,
                                       int16_t angle_deg, uint8_t alpha) {
    int iw, ih, istride, col_bytes, dw, dh, x0, y0, x1, y1, dy, dx;
    int32_t ca, sa, inv_sx, inv_sy;
    const uint8_t *src_px;

    if (!canvas || !image || !image->pixels || !image->width || !image->height || alpha < 16u) {
        return;
    }
    if (sx_pct <= 0) sx_pct = 100;
    if (sy_pct <= 0) sy_pct = 100;
    iw = (int)image->width;
    ih = (int)image->height;
    istride = (iw + 1) >> 1;
    col_bytes = dst_h * 4;
    src_px = (const uint8_t *)(const void *)image->pixels;

    dw = (iw * (int)sx_pct + 50) / 100;
    dh = (ih * (int)sy_pct + 50) / 100;
    if (dw < 1) dw = 1;
    if (dh < 1) dh = 1;
    if (angle_deg == 0) {
        x0 = (int)cx - (dw >> 1);
        y0 = (int)cy - (dh >> 1);
        x1 = x0 + dw;
        y1 = y0 + dh;
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 > dst_w) x1 = dst_w;
        if (y1 > dst_h) y1 = dst_h;
        inv_sx = ((int32_t)iw << 12) / dw;
        inv_sy = ((int32_t)ih << 12) / dh;
        for (dy = y0; dy < y1; dy++) {
            int sy = (int)(((int32_t)(dy - ((int)cy - (dh >> 1))) * inv_sy) >> 12);
            const uint8_t *srow;
            if (sy < 0) sy = 0;
            if (sy >= ih) sy = ih - 1;
            if (flip & 2u) sy = ih - 1 - sy;
            srow = src_px + sy * istride;
            for (dx = x0; dx < x1; dx++) {
                int sx = (int)(((int32_t)(dx - ((int)cx - (dw >> 1))) * inv_sx) >> 12);
                uint8_t c;
                if (sx < 0) sx = 0;
                if (sx >= iw) sx = iw - 1;
                if (flip & 1u) sx = iw - 1 - sx;
                c = m7_4bpp_get_px(srow, sx, 1);
                if (c) {
                    uint8_t *p = canvas + (dx >> 3) * col_bytes + dy * 4 + ((dx >> 1) & 3);
                    if (dx & 1) *p = (uint8_t)((*p & 0xF0u) | c);
                    else *p = (uint8_t)((*p & 0x0Fu) | (uint8_t)(c << 4));
                }
            }
        }
        return;
    }

    {
        int rad = (dw > dh ? dw : dh);
        rad = (rad * 3) >> 2;
        if (rad < 2) rad = 2;
        x0 = (int)cx - rad;
        y0 = (int)cy - rad;
        x1 = (int)cx + rad;
        y1 = (int)cy + rad;
    }
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > dst_w) x1 = dst_w;
    if (y1 > dst_h) y1 = dst_h;
    ca = m7_4bpp_sin_q12((int32_t)angle_deg + 90);
    sa = m7_4bpp_sin_q12((int32_t)angle_deg);
    inv_sx = (100 * 256) / (int32_t)sx_pct;
    inv_sy = (100 * 256) / (int32_t)sy_pct;
    for (dy = y0; dy < y1; dy++) {
        int32_t ry = (int32_t)(dy - (int)cy);
        for (dx = x0; dx < x1; dx++) {
            int32_t rx = (int32_t)(dx - (int)cx);
            int32_t ux = ((rx * ca + ry * sa) >> 12);
            int32_t uy = ((-rx * sa + ry * ca) >> 12);
            int sx = (int)((ux * inv_sx) >> 8) + (iw >> 1);
            int sy = (int)((uy * inv_sy) >> 8) + (ih >> 1);
            if (sx >= 0 && sx < iw && sy >= 0 && sy < ih) {
                uint8_t c;
                if (flip & 1u) sx = iw - 1 - sx;
                if (flip & 2u) sy = ih - 1 - sy;
                c = m7_4bpp_get_px(src_px + sy * istride, sx, 1);
                if (c) {
                    uint8_t *p = canvas + (dx >> 3) * col_bytes + dy * 4 + ((dx >> 1) & 3);
                    if (dx & 1) *p = (uint8_t)((*p & 0xF0u) | c);
                    else *p = (uint8_t)((*p & 0x0Fu) | (uint8_t)(c << 4));
                }
            }
        }
    }
}

#endif /* MACONDO_COMMON_MODE7_4BPP_H */
