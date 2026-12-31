/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Shared Mode 7 specification and integer math helpers.
 * Single source of truth for desktop (hal_raylib.c), shared software
 * rasterizer (raster.c), and native console ports. Pure C99, no malloc. */
#ifndef MACONDO_COMMON_MODE7_H
#define MACONDO_COMMON_MODE7_H

#include <stdint.h>

#define M7_ZOOM_MIN        30
#define M7_ZOOM_MAX        400
#define M7_ZOOM_DEFAULT    100
#define M7_PROJ_BASE       4200
#define M7_HORIZON_MIN     16
#define M7_MIP_THRESH_Q16  88473 /* ~1.35 texels/pixel */

/* Canonical out-of-bounds ground colors (matching grass checkerboard). */
#define M7_GRASS_A_R       26u
#define M7_GRASS_A_G       142u
#define M7_GRASS_A_B       48u
#define M7_GRASS_B_R       38u
#define M7_GRASS_B_G       168u
#define M7_GRASS_B_B       60u

/* Out-of-bounds floor sampling modes. */
#define M7_OOB_CHECKER     0
#define M7_OOB_WRAP        1
#define M7_OOB_COLOR       2

/* Default atmospheric horizon haze parameters (subtle, hides horizon aliasing). */
#define M7_DEFAULT_FOG_STRENGTH  36 /* 0..100 percent blend toward horizon color */
#define M7_DEFAULT_FOG_ROWS      18 /* scanlines below horizon */

/* Sky band auto-detection thresholds (in 0..255 channel units). */
#define M7_SKY_FLAT_TOL_8        4
#define M7_SKY_OCEAN_MIN_DIFF_8  75

static inline int32_t m7_clamp_zoom(int32_t zoom) {
    if (zoom == 0) return M7_ZOOM_DEFAULT;
    if (zoom < M7_ZOOM_MIN) return M7_ZOOM_MIN;
    if (zoom > M7_ZOOM_MAX) return M7_ZOOM_MAX;
    return zoom;
}

static inline int32_t m7_clamp_horizon(int32_t horizon_y, int32_t vh) {
    int32_t h = (horizon_y > 0) ? horizon_y : ((vh * 7) / 20);
    if (h < M7_HORIZON_MIN) h = M7_HORIZON_MIN;
    if (vh > M7_HORIZON_MIN * 2 && h > vh - M7_HORIZON_MIN) h = vh - M7_HORIZON_MIN;
    return h;
}

static inline int32_t m7_proj_for_zoom(int32_t zoom) {
    return (M7_PROJ_BASE * 100) / m7_clamp_zoom(zoom);
}

/* Canonical checkerboard polarity: returns 1 for grass_b, 0 for grass_a. */
static inline int m7_checker_is_b(int32_t ix, int32_t iy, int chk_shift) {
    return (((ix >> chk_shift) + (iy >> chk_shift)) & 1);
}

/* Anisotropy-aware mip selector using both horizontal and vertical footprint.
 * Prevents distant-row shimmer without over-blurring foreground detail. */
static inline int m7_select_mip_aniso(int32_t step_h_q16, int32_t step_v_q16, int mip_count) {
    int32_t sv = step_v_q16 < 0 ? -step_v_q16 : step_v_q16;
    int32_t sh = step_h_q16 < 0 ? -step_h_q16 : step_h_q16;
    int32_t cap = sh * 3;
    int32_t eff;
    int lvl = 0;
    if (sv > cap) sv = cap;
    eff = (sv > sh) ? ((sh + sv) >> 1) : sh;
    while (lvl + 1 < mip_count && eff > M7_MIP_THRESH_Q16) {
        lvl++;
        eff >>= 1;
    }
    return lvl;
}

/* Smooth quadratic atmospheric fog alpha in 0..255 for scanline dz >= 1. */
static inline uint8_t m7_fog_alpha_q8(int32_t dz, int32_t fog_rows, int32_t fog_strength_pct) {
    int32_t rem, num, denom;
    if (fog_strength_pct <= 0 || fog_rows <= 0 || dz > fog_rows || dz <= 0) return 0u;
    rem = fog_rows - dz + 1;
    denom = fog_rows * fog_rows;
    if (fog_strength_pct > 100) fog_strength_pct = 100;
    num = rem * rem * fog_strength_pct * 255;
    num = (num / denom) / 100;
    if (num < 0) num = 0;
    if (num > 255) num = 255;
    return (uint8_t)num;
}

/* Shared Q12 (4096 = 1.0) sine lookup table for integer-only platforms. */
static inline int32_t m7_sin_q12(int32_t deg) {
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
    if (a < 90)  return tbl[a];
    if (a < 180) return tbl[180 - a];
    if (a < 270) return -tbl[a - 180];
    return -tbl[360 - a];
}

static inline int32_t m7_cos_q12(int32_t deg) {
    return m7_sin_q12(deg + 90);
}

/* Clip a 1D Q16.16 ray p(x) = p0 + x*dp (x in [0, w)) to [0, limit_q16).
 * Narrows [*x0, *x1). Returns 0 if the clipped interval is empty. */
static inline int m7_clip_axis_q16(int64_t p0, int64_t dp, int64_t limit_q16,
                                   int32_t *x0, int32_t *x1) {
    int64_t a, b;
    if (dp == 0) {
        return (p0 >= 0 && p0 < limit_q16) ? 1 : 0;
    }
    if (dp > 0) {
        /* Need p0 + x*dp >= 0  =>  x >= ceil(-p0 / dp) */
        if (p0 < 0) {
            a = (-p0 + dp - 1) / dp;
            if (a > (int64_t)*x0) *x0 = (int32_t)(a > 2147483647LL ? 2147483647LL : a);
        }
        /* Need p0 + x*dp < limit  =>  x <= floor((limit - 1 - p0) / dp) */
        if (p0 >= limit_q16) return 0;
        b = (limit_q16 - 1 - p0) / dp + 1; /* exclusive */
        if (b < (int64_t)*x1) *x1 = (int32_t)(b < 0 ? 0 : b);
    } else {
        int64_t ndp = -dp;
        /* Need p0 - x*ndp < limit  =>  x >= ceil((p0 - (limit - 1)) / ndp) */
        if (p0 >= limit_q16) {
            a = (p0 - (limit_q16 - 1) + ndp - 1) / ndp;
            if (a > (int64_t)*x0) *x0 = (int32_t)(a > 2147483647LL ? 2147483647LL : a);
        }
        /* Need p0 - x*ndp >= 0  =>  x <= floor(p0 / ndp) */
        if (p0 < 0) return 0;
        b = p0 / ndp + 1; /* exclusive */
        if (b < (int64_t)*x1) *x1 = (int32_t)(b < 0 ? 0 : b);
    }
    return (*x0 < *x1) ? 1 : 0;
}

/* Exact Mode 7 world-to-screen projection matching raster.c and hal_raylib.c.
 * Outputs: sx, sy (screen pixels), depth (forward texels), vis (0 or 1). */
static inline void m7_project_point(int32_t cam_x, int32_t cam_y, int32_t cam_a,
                                    int32_t zoom, int32_t horizon_y,
                                    int32_t vw, int32_t vh,
                                    int32_t wx, int32_t wy,
                                    int32_t *out_sx, int32_t *out_sy,
                                    int32_t *out_depth, int32_t *out_vis) {
    int32_t half_w = vw >> 1;
    int32_t horizon = m7_clamp_horizon(horizon_y, vh);
    int32_t proj = m7_proj_for_zoom(zoom);
    int32_t fx = m7_cos_q12(cam_a);
    int32_t fy = m7_sin_q12(cam_a);
    int32_t rx = -fy;
    int32_t ry = fx;
    int32_t dx = wx - cam_x;
    int32_t dy = wy - cam_y;
    int64_t depth_q12 = (int64_t)dx * (int64_t)fx + (int64_t)dy * (int64_t)fy;
    int32_t depth = (int32_t)((depth_q12 + (depth_q12 >= 0 ? 2048 : -2048)) >> 12);
    int64_t side_q12 = (int64_t)dx * (int64_t)rx + (int64_t)dy * (int64_t)ry;
    int32_t side = (int32_t)((side_q12 + (side_q12 >= 0 ? 2048 : -2048)) >> 12);
    int32_t sx, sy;

    if (out_depth) *out_depth = depth;
    if (depth < 8 || half_w <= 0) {
        if (out_sx) *out_sx = half_w;
        if (out_sy) *out_sy = vh + 64;
        if (out_vis) *out_vis = 0;
        return;
    }
    sy = (horizon - 1) + (proj / depth);
    sx = half_w + (int32_t)(((int64_t)side * (int64_t)half_w) / (int64_t)depth);
    if (out_sx) *out_sx = sx;
    if (out_sy) *out_sy = sy;
    if (out_vis) {
        *out_vis = (sy >= horizon && sy <= vh + 48 && sx >= -48 && sx <= vw + 48) ? 1 : 0;
    }
}

/* Exact Mode 7 screen-to-world inverse projection for a screen pixel (sx, sy).
 * Returns 1 if sy is on or below the horizon, 0 if above the horizon. */
static inline int m7_unproject_point(int32_t cam_x, int32_t cam_y, int32_t cam_a,
                                     int32_t zoom, int32_t horizon_y,
                                     int32_t vw, int32_t vh,
                                     int32_t sx, int32_t sy,
                                     int32_t *out_wx, int32_t *out_wy) {
    int32_t half_w = vw >> 1;
    int32_t horizon = m7_clamp_horizon(horizon_y, vh);
    int32_t proj, dz, fx, fy, rx, ry;
    int64_t dist_q12, side_q12, wx_q24, wy_q24;
    if (sy < horizon || half_w <= 0) {
        if (out_wx) *out_wx = cam_x;
        if (out_wy) *out_wy = cam_y;
        return 0;
    }
    proj = m7_proj_for_zoom(zoom);
    dz = sy - horizon + 1;
    fx = m7_cos_q12(cam_a);
    fy = m7_sin_q12(cam_a);
    rx = -fy;
    ry = fx;
    dist_q12 = ((int64_t)proj << 12) / (int64_t)dz;
    side_q12 = (dist_q12 * (int64_t)(sx - half_w)) / (int64_t)half_w;
    wx_q24 = ((int64_t)cam_x << 24) + dist_q12 * (int64_t)fx + side_q12 * (int64_t)rx;
    wy_q24 = ((int64_t)cam_y << 24) + dist_q12 * (int64_t)fy + side_q12 * (int64_t)ry;
    if (out_wx) *out_wx = (int32_t)((wx_q24 + (wx_q24 >= 0 ? (1LL << 23) : -(1LL << 23))) >> 24);
    if (out_wy) *out_wy = (int32_t)((wy_q24 + (wy_q24 >= 0 ? (1LL << 23) : -(1LL << 23))) >> 24);
    return 1;
}

#endif /* MACONDO_COMMON_MODE7_H */
