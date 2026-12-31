/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/*
 * hal_raycast.h - Exact 16.16 fixed-point 2.5D raycaster (320x196)
 *
 * Implements:
 *   - Sub-pixel DDA wall casting (camera-plane projection, zero fisheye)
 *   - Exact 16.16 wallX hit coordinate & south/west texture mirroring
 *   - Unclipped centered vertical texture sampling (zero vertical drift)
 *   - Scanline floorcasting & ceilingcasting clipped against wall bounds
 *   - Directional face shading (X vs Y ~76%) + distance depth-cueing LUT
 *   - Pure nearest-neighbor power-of-2 bitmask sampling (& 63)
 *   - 64-bit intermediate math for overflow-free 16.16 fixed-point arithmetic
 */

#ifndef HAL_RAYCAST_H
#define HAL_RAYCAST_H

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifndef MACONDO_NATIVE_PIPPIN
#include <math.h>
#endif

#define RC_W          320
#define RC_H          196
#define RC_HALF_H     98
#define RC_MAP_W      16
#define RC_MAP_H      16
#define RC_TEX_SZ     64
#define RC_TEX_MASK   63
#define RC_NUM_WALLS  6      /* wall types 1..6 */
#define RC_FP_SHIFT   16
#define RC_FP_ONE     (1 << RC_FP_SHIFT)
#define RC_FOV_PLANE  43254  /* 0.66 * 65536 (~66.8 deg horizontal FOV) */

typedef struct {
    uint8_t r, g, b, a;
} RcPixel;

typedef struct {
    uint8_t initialized;
    uint8_t active;
    uint8_t textures_ready;
    uint8_t tex_loaded[RC_NUM_WALLS];
    int16_t map_base;
    int16_t zbuf_base;
    int16_t px_maco;
    int16_t py_maco;
    int16_t ang_deg;
    int16_t bob_y;
    int16_t flash_red;
    int16_t flash_cyan;
    uint8_t map[RC_MAP_W * RC_MAP_H];
    int32_t zbuf320[RC_W];
    int16_t wall_top[RC_W];
    int16_t wall_bot[RC_W];
    int32_t cos_lut[360];
    int32_t sin_lut[360];
    uint16_t shade_lut[64]; /* 0..256 brightness factor by distance */
    RcPixel wall_tex[RC_NUM_WALLS][RC_TEX_SZ * RC_TEX_SZ];
    RcPixel floor_tex[RC_TEX_SZ * RC_TEX_SZ];
    RcPixel ceil_tex[RC_TEX_SZ * RC_TEX_SZ];
    RcPixel fb[RC_W * RC_H];
} RcState;

/* Golden rule: 64-bit intermediates for 16.16 fixed-point ops */
static inline int32_t rc_fx_mul(int32_t a, int32_t b) {
    return (int32_t)(((int64_t)a * (int64_t)b) >> RC_FP_SHIFT);
}

static inline int32_t rc_fx_div(int32_t a, int32_t b) {
    int64_t r;
    if (b == 0) return (a >= 0) ? 0x3FFFFFFF : -0x3FFFFFFF;
    r = ((int64_t)a << RC_FP_SHIFT) / (int64_t)b;
    if (r > 0x3FFFFFFF) return 0x3FFFFFFF;
    if (r < -0x3FFFFFFF) return -0x3FFFFFFF;
    return (int32_t)r;
}

static inline uint8_t rc_clamp_u8(int v) {
    if (v < 0) return 0;
    if (v > 255) return 255;
    return (uint8_t)v;
}

static inline RcPixel rc_shade_fog(RcPixel p, uint16_t shade,
                                   uint8_t fog_r, uint8_t fog_g, uint8_t fog_b) {
    RcPixel out;
    uint16_t inv;
    if (shade >= 256) {
        out = p;
        out.a = 255;
        return out;
    }
    inv = (uint16_t)(256 - shade);
    out.r = (uint8_t)((p.r * shade + fog_r * inv) >> 8);
    out.g = (uint8_t)((p.g * shade + fog_g * inv) >> 8);
    out.b = (uint8_t)((p.b * shade + fog_b * inv) >> 8);
    out.a = 255;
    return out;
}

/* Generate crisp Blake Stone-inspired 64x64 hex steel floor & ribbed saucer ceiling */
static void rc_gen_floor_ceil(RcState* rc) {
    int x, y;
    /* Floor: dark neutral charcoal steel plating with crisp hexagonal seams */
    for (y = 0; y < RC_TEX_SZ; y++) {
        for (x = 0; x < RC_TEX_SZ; x++) {
            int gx = x & 31;
            int gy = y & 31;
            int base = 52;
            /* Pseudo-hex / beveled diamond grid tile pattern */
            int half_shift = ((y >> 5) & 1) ? 16 : 0;
            int hx = (x + half_shift) & 31;
            int hy = gy;
            int edge_h = (hy == 0 || hy == 31);
            int edge_v = (hx == 0 || hx == 31);
            int bevel_diag = 0;
            if ((hx < 6 && hy < 6 && hx + hy == 6) ||
                (hx > 25 && hy < 6 && (31 - hx) + hy == 6) ||
                (hx < 6 && hy > 25 && hx + (31 - hy) == 6) ||
                (hx > 25 && hy > 25 && (31 - hx) + (31 - hy) == 6)) {
                bevel_diag = 1;
            }
            /* Inner hex plate tone modulation */
            if (hy < 2 || hx < 2) base += 6;
            if (hy > 29 || hx > 29) base -= 6;
            /* Subtle riveted steel micro-texture */
            int grain = (((x * 13 + y * 29) ^ (x * 7 - y * 11)) & 7) - 3;
            base += grain;
            /* Slight checkered variation between adjacent plates */
            if (((x >> 5) ^ (y >> 5)) & 1) base += 4;
            if (edge_h || edge_v || bevel_diag) {
                base = 26;
            } else if ((gx == 3 || gx == 28) && (gy == 3 || gy == 28)) {
                base += 10; /* corner bolt */
            }
            /* Subtle cool slate tint (desaturated so colorful walls pop) */
            RcPixel p;
            p.r = rc_clamp_u8(base - 2);
            p.g = rc_clamp_u8(base);
            p.b = rc_clamp_u8(base + 5);
            p.a = 255;
            rc->floor_tex[y * RC_TEX_SZ + x] = p;
        }
    }

    /* Ceiling: neutral medium-dark ribbed grid panels with glowing saucer fixture */
    for (y = 0; y < RC_TEX_SZ; y++) {
        for (x = 0; x < RC_TEX_SZ; x++) {
            int dx = x - 32;
            int dy = y - 32;
            int d2 = dx * dx + dy * dy;
            int base = 70;
            int seam = ((x & 15) == 0 || (y & 15) == 0);
            int hi   = ((x & 15) == 1 || (y & 15) == 1);
            int grain = (((x * 17 + y * 23) ^ (x * 3)) & 7) - 3;
            base += grain;
            if (seam) base = 36;
            else if (hi) base += 8;
            /* Subtle light bounce halo around saucer fixture */
            if (d2 < 260 && !seam) {
                base += (260 - d2) / 14;
            }
            RcPixel p;
            p.r = rc_clamp_u8(base - 1);
            p.g = rc_clamp_u8(base + 1);
            p.b = rc_clamp_u8(base + 4);
            p.a = 255;
            /* Center overhead saucer light fixture */
            if (d2 <= 64) {
                if (d2 <= 25) {
                    p.r = 228; p.g = 244; p.b = 252;
                } else if (d2 <= 49) {
                    p.r = 160; p.g = 198; p.b = 212;
                } else {
                    p.r = 52; p.g = 62; p.b = 74;
                }
            }
            rc->ceil_tex[y * RC_TEX_SZ + x] = p;
        }
    }
}

static void rc_init(RcState* rc) {
    int i;
    if (rc->initialized) return;
    memset(rc, 0, sizeof(*rc));
#ifdef MACONDO_NATIVE_PIPPIN
    /* Quarter-wave sine table in 16.16 fixed-point (avoids libm in freestanding builds). */
    static const uint16_t sin_q[91] = {
        0, 1144, 2287, 3430, 4572, 5712, 6850, 7987, 9121, 10252,
        11380, 12505, 13626, 14742, 15855, 16962, 18064, 19161, 20252, 21336,
        22415, 23486, 24550, 25607, 26656, 27697, 28729, 29753, 30767, 31772,
        32768, 33754, 34729, 35693, 36647, 37590, 38521, 39441, 40348, 41243,
        42126, 42995, 43852, 44695, 45525, 46341, 47143, 47930, 48703, 49461,
        50203, 50931, 51643, 52339, 53020, 53684, 54332, 54963, 55578, 56175,
        56756, 57319, 57865, 58393, 58903, 59396, 59870, 60326, 60764, 61183,
        61584, 61966, 62328, 62672, 62997, 63303, 63589, 63856, 64104, 64332,
        64540, 64729, 64898, 65048, 65177, 65287, 65376, 65446, 65496, 65526,
        65535
    };
    for (i = 0; i < 360; i++) {
        int s, c;
        if (i <= 90)       { s =  sin_q[i];        c =  sin_q[90 - i]; }
        else if (i <= 180) { s =  sin_q[180 - i];  c = -sin_q[i - 90]; }
        else if (i <= 270) { s = -sin_q[i - 180];  c = -sin_q[270 - i]; }
        else               { s = -sin_q[360 - i];  c =  sin_q[i - 270]; }
        rc->sin_lut[i] = (int32_t)(i == 90 ? RC_FP_ONE : (i == 270 ? -RC_FP_ONE : s));
        rc->cos_lut[i] = (int32_t)(i == 0 ? RC_FP_ONE : (i == 180 ? -RC_FP_ONE : c));
    }
    /* Smooth distance depth-cueing LUT (integer equivalent of 1/(1+0.16*d+0.018*d^2)). */
    for (i = 0; i < 64; i++) {
        uint32_t num = 256u * 1000u;
        uint32_t den = 1000u + (uint32_t)(i * 40) + (uint32_t)((i * i * 9) / 8);
        int s = (int)((num + den / 2u) / den);
        if (s > 256) s = 256;
        if (s < 28) s = 28;
        rc->shade_lut[i] = (uint16_t)s;
    }
#else
    for (i = 0; i < 360; i++) {
        double rad = (double)i * 3.14159265358979323846 / 180.0;
        rc->cos_lut[i] = (int32_t)llround(cos(rad) * (double)RC_FP_ONE);
        rc->sin_lut[i] = (int32_t)llround(sin(rad) * (double)RC_FP_ONE);
    }
    /* Smooth distance depth-cueing LUT (0..63 maps ~0..16 tiles) */
    for (i = 0; i < 64; i++) {
        double d = (double)i * 0.25; /* tiles */
        double att = 1.0 / (1.0 + d * 0.16 + d * d * 0.018);
        int s = (int)(att * 256.0 + 0.5);
        if (s > 256) s = 256;
        if (s < 28) s = 28;
        rc->shade_lut[i] = (uint16_t)s;
    }
#endif
    rc_gen_floor_ceil(rc);
    rc->initialized = 1;
}

static void rc_sync_map(RcState* rc, const int16_t* cells, int32_t map_base, int32_t max_cells) {
    int i;
    if (!cells || map_base < 0) return;
    for (i = 0; i < RC_MAP_W * RC_MAP_H; i++) {
        if (map_base + i < max_cells) {
            int16_t v = cells[map_base + i];
            rc->map[i] = (v > 0 && v <= RC_NUM_WALLS) ? (uint8_t)v : 0;
        } else {
            rc->map[i] = 0;
        }
    }
}

/* Stitch vertical strip RGBA images into a crisp 64x64 wall texture */
static void rc_set_wall_from_strips(RcState* rc, int wall_idx,
                                    const uint8_t* const* strip_rgba,
                                    const int* strip_w,
                                    const int* strip_h,
                                    int num_strips) {
    int tx, ty;
    if (wall_idx < 0 || wall_idx >= RC_NUM_WALLS || num_strips <= 0) return;
    int total_w = 0;
    for (int s = 0; s < num_strips; s++) {
        if (!strip_rgba[s] || strip_w[s] <= 0 || strip_h[s] <= 0) return;
        total_w += strip_w[s];
    }
    if (total_w <= 0) return;

    for (tx = 0; tx < RC_TEX_SZ; tx++) {
        int gx = (tx * total_w) / RC_TEX_SZ;
        int s = 0;
        while (s < num_strips - 1 && gx >= strip_w[s]) {
            gx -= strip_w[s];
            s++;
        }
        int sw = strip_w[s];
        int sh = strip_h[s];
        const uint8_t* src = strip_rgba[s];
        if (gx >= sw) gx = sw - 1;
        for (ty = 0; ty < RC_TEX_SZ; ty++) {
            int gy = (ty * sh) / RC_TEX_SZ;
            const uint8_t* sp = src + (gy * sw + gx) * 4;
            /* Store column-major [tx * 64 + ty] for ultra-fast cache-friendly vertical sampling! */
            RcPixel p;
            p.r = sp[0];
            p.g = sp[1];
            p.b = sp[2];
            p.a = 255;
            rc->wall_tex[wall_idx][tx * RC_TEX_SZ + ty] = p;
        }
    }
    rc->tex_loaded[wall_idx] = 1;
}

static void rc_render(RcState* rc, int16_t* zbuf_out, int32_t zbuf_base, int32_t max_cells) {
    int32_t pos_x, pos_y;
    int32_t dir_x, dir_y, plane_x, plane_y;
    int32_t ray_dir_x0, ray_dir_y0, ray_dir_x1, ray_dir_y1;
    int64_t pos_z;
    int ang, horizon;
    int x, y;
    const uint8_t fog_r = 10, fog_g = 14, fog_b = 22;

    if (!rc->initialized) rc_init(rc);

    /* Exact 16.16 sub-pixel player position (100 Macondo units = 1.0 tile) */
    pos_x = (int32_t)(((int64_t)rc->px_maco * RC_FP_ONE) / 100);
    pos_y = (int32_t)(((int64_t)rc->py_maco * RC_FP_ONE) / 100);

    ang = rc->ang_deg % 360;
    if (ang < 0) ang += 360;

    dir_x = rc->cos_lut[ang];
    dir_y = rc->sin_lut[ang];
    /* Screen right = (-dirY, +dirX) matching main.maco turning & L/R strafe */
    plane_x = -rc_fx_mul(dir_y, RC_FOV_PLANE);
    plane_y =  rc_fx_mul(dir_x, RC_FOV_PLANE);

    horizon = RC_HALF_H + rc->bob_y;
    if (horizon < 16) horizon = 16;
    if (horizon > RC_H - 16) horizon = RC_H - 16;

    /* ------------------------------------------------------------------
     * 1. Sub-pixel DDA Wall Casting (320 columns, exact 16.16 fixed point)
     * ------------------------------------------------------------------ */
    for (x = 0; x < RC_W; x++) {
        /* cameraX in [-1, +1] in 16.16 fixed point */
        int32_t camera_x = (int32_t)(((int64_t)(2 * x - RC_W) << RC_FP_SHIFT) / RC_W);
        int32_t ray_dir_x = dir_x + rc_fx_mul(plane_x, camera_x);
        int32_t ray_dir_y = dir_y + rc_fx_mul(plane_y, camera_x);

        int map_x = pos_x >> RC_FP_SHIFT;
        int map_y = pos_y >> RC_FP_SHIFT;

        /* Delta distance to next grid line in each axis (overflow-safe) */
        int32_t abs_rx = ray_dir_x < 0 ? -ray_dir_x : ray_dir_x;
        int32_t abs_ry = ray_dir_y < 0 ? -ray_dir_y : ray_dir_y;
        int32_t delta_x = (abs_rx < 2) ? 0x3FFFFFFF : rc_fx_div(RC_FP_ONE, abs_rx);
        int32_t delta_y = (abs_ry < 2) ? 0x3FFFFFFF : rc_fx_div(RC_FP_ONE, abs_ry);

        int step_x, step_y;
        int32_t side_x, side_y;
        int32_t frac_x = pos_x & (RC_FP_ONE - 1);
        int32_t frac_y = pos_y & (RC_FP_ONE - 1);

        /* Sub-pixel initial sideDist from exact fractional player position */
        if (ray_dir_x < 0) {
            step_x = -1;
            side_x = rc_fx_mul(frac_x, delta_x);
        } else {
            step_x = 1;
            side_x = rc_fx_mul(RC_FP_ONE - frac_x, delta_x);
        }
        if (ray_dir_y < 0) {
            step_y = -1;
            side_y = rc_fx_mul(frac_y, delta_y);
        } else {
            step_y = 1;
            side_y = rc_fx_mul(RC_FP_ONE - frac_y, delta_y);
        }

        int hit = 0;
        int side = 0;
        int wall_type = 1;
        int guard = 0;
        while (!hit && guard < 48) {
            if (side_x < side_y) {
                side_x += delta_x;
                map_x += step_x;
                side = 0;
            } else {
                side_y += delta_y;
                map_y += step_y;
                side = 1;
            }
            guard++;
            if (map_x < 0 || map_x >= RC_MAP_W || map_y < 0 || map_y >= RC_MAP_H) {
                hit = 1;
                wall_type = 1;
            } else {
                uint8_t cell = rc->map[map_y * RC_MAP_W + map_x];
                if (cell > 0) {
                    hit = 1;
                    wall_type = cell;
                }
            }
        }

        /* Exact perpendicular wall distance (zero fisheye, zero trig error) */
        int32_t perp_dist = (side == 0) ? (side_x - delta_x) : (side_y - delta_y);
        if (perp_dist < 4096) perp_dist = 4096; /* clamp >= 0.0625 tile to prevent huge overflow */

        rc->zbuf320[x] = perp_dist;

        /* Unclipped wall line height in pixels */
        int32_t line_h = (int32_t)(((int64_t)RC_H << RC_FP_SHIFT) / (int64_t)perp_dist);
        if (line_h < 1) line_h = 1;
        if (line_h > RC_H * 24) line_h = RC_H * 24;

        int draw_start = horizon - (line_h >> 1);
        int draw_end   = horizon + (line_h >> 1);
        int clamp_start = draw_start < 0 ? 0 : draw_start;
        int clamp_end   = draw_end >= RC_H ? (RC_H - 1) : draw_end;

        rc->wall_top[x] = (int16_t)clamp_start;
        rc->wall_bot[x] = (int16_t)clamp_end;

        /* Exact fractional hit coordinate wallX (16.16) */
        int32_t wall_x;
        if (side == 0) {
            wall_x = pos_y + rc_fx_mul(perp_dist, ray_dir_y);
        } else {
            wall_x = pos_x + rc_fx_mul(perp_dist, ray_dir_x);
        }
        wall_x &= (RC_FP_ONE - 1);

        int tex_x = (int)(((int64_t)wall_x * RC_TEX_SZ) >> RC_FP_SHIFT) & RC_TEX_MASK;
        /* Mirroring symmetry fix so panels/text read cleanly from all 4 sides */
        if ((side == 0 && ray_dir_x < 0) || (side == 1 && ray_dir_y > 0)) {
            tex_x = RC_TEX_MASK - tex_x;
        }

        /* Vertical sampling step & centered texPos (zero drift when wall overflows screen) */
        int64_t tex_step = ((int64_t)RC_TEX_SZ << RC_FP_SHIFT) / (int64_t)line_h;
        int64_t tex_pos  = ((int64_t)(clamp_start - horizon) + ((int64_t)line_h >> 1)) * tex_step;
        if (tex_pos < 0) tex_pos = 0;

        /* Depth cueing + directional face shading (X vs Y ~76.5%) */
        int dist_idx = perp_dist >> 14;
        if (dist_idx < 0) dist_idx = 0;
        if (dist_idx > 63) dist_idx = 63;
        uint16_t shade = rc->shade_lut[dist_idx];
        if (side == 1) {
            shade = (uint16_t)((shade * 196) >> 8);
        }

        int widx = wall_type - 1;
        if (widx < 0 || widx >= RC_NUM_WALLS) widx = 0;
        const RcPixel* tex_col = &rc->wall_tex[widx][tex_x * RC_TEX_SZ];
        int has_tex = rc->tex_loaded[widx];

        /* Fallback solid color if texture not loaded yet */
        RcPixel fallback = {160, 172, 188, 255};
        if (widx == 1) { fallback.r = 180; fallback.g = 148; fallback.b = 64; }
        else if (widx == 2) { fallback.r = 48; fallback.g = 160; fallback.b = 184; }
        else if (widx == 3) { fallback.r = 186; fallback.g = 152; fallback.b = 60; }
        else if (widx == 4) { fallback.r = 56; fallback.g = 184; fallback.b = 104; }
        else if (widx == 5) { fallback.r = 212; fallback.g = 172; fallback.b = 58; }

        for (y = clamp_start; y <= clamp_end; y++) {
            int tex_y = (int)(tex_pos >> RC_FP_SHIFT) & RC_TEX_MASK;
            tex_pos += tex_step;
            RcPixel sp = has_tex ? tex_col[tex_y] : fallback;
            /* Subtle contact darkening at very top (ceiling joint) and base (floor joint) */
            uint16_t p_shade = shade;
            if (tex_y <= 1 || tex_y >= RC_TEX_MASK - 1) {
                p_shade = (uint16_t)((p_shade * 212) >> 8);
            }
            rc->fb[y * RC_W + x] = rc_shade_fog(sp, p_shade, fog_r, fog_g, fog_b);
        }
    }

    /* ------------------------------------------------------------------
     * 2. Scanline Floorcasting & Ceilingcasting (linear perspective, exact)
     * ------------------------------------------------------------------ */
    ray_dir_x0 = dir_x - plane_x;
    ray_dir_y0 = dir_y - plane_y;
    ray_dir_x1 = dir_x + plane_x;
    ray_dir_y1 = dir_y + plane_y;
    pos_z = (int64_t)RC_HALF_H << RC_FP_SHIFT;

    /* Floor pass (horizon + 1 .. RC_H - 1), clipped against wall_bot[x] */
    for (y = horizon; y < RC_H; y++) {
        int p = y - horizon;
        if (p <= 0) {
            /* Exact horizon line */
            RcPixel hz = {fog_r, fog_g, fog_b, 255};
            for (x = 0; x < RC_W; x++) {
                if (y > rc->wall_bot[x] || y < rc->wall_top[x]) {
                    rc->fb[y * RC_W + x] = hz;
                }
            }
            continue;
        }
        int32_t row_dist = (int32_t)(pos_z / (int64_t)p);
        /* Keep exact 16.32 accumulator across scanline for zero horizontal drift */
        int64_t step_x = ((int64_t)row_dist * (int64_t)(ray_dir_x1 - ray_dir_x0)) / RC_W;
        int64_t step_y = ((int64_t)row_dist * (int64_t)(ray_dir_y1 - ray_dir_y0)) / RC_W;
        int64_t floor_x = ((int64_t)pos_x << RC_FP_SHIFT) + (int64_t)row_dist * (int64_t)ray_dir_x0;
        int64_t floor_y = ((int64_t)pos_y << RC_FP_SHIFT) + (int64_t)row_dist * (int64_t)ray_dir_y0;

        int dist_idx = row_dist >> 14;
        if (dist_idx < 0) dist_idx = 0;
        if (dist_idx > 63) dist_idx = 63;
        /* Floor dims slightly faster into horizon to suppress shimmering/aliasing */
        uint16_t shade = (uint16_t)((rc->shade_lut[dist_idx] * 224) >> 8);
        RcPixel* row_out = &rc->fb[y * RC_W];

        for (x = 0; x < RC_W; x++) {
            if (y > rc->wall_bot[x]) {
                int tx = (int)(floor_x >> (RC_FP_SHIFT + RC_FP_SHIFT - 6)) & RC_TEX_MASK;
                int ty = (int)(floor_y >> (RC_FP_SHIFT + RC_FP_SHIFT - 6)) & RC_TEX_MASK;
                row_out[x] = rc_shade_fog(rc->floor_tex[ty * RC_TEX_SZ + tx], shade, fog_r, fog_g, fog_b);
            }
            floor_x += step_x;
            floor_y += step_y;
        }
    }

    /* Ceiling pass (0 .. horizon - 1), clipped against wall_top[x] */
    for (y = 0; y < horizon; y++) {
        int p = horizon - y;
        int32_t row_dist = (int32_t)(pos_z / (int64_t)p);
        int64_t step_x = ((int64_t)row_dist * (int64_t)(ray_dir_x1 - ray_dir_x0)) / RC_W;
        int64_t step_y = ((int64_t)row_dist * (int64_t)(ray_dir_y1 - ray_dir_y0)) / RC_W;
        int64_t ceil_x = ((int64_t)pos_x << RC_FP_SHIFT) + (int64_t)row_dist * (int64_t)ray_dir_x0;
        int64_t ceil_y = ((int64_t)pos_y << RC_FP_SHIFT) + (int64_t)row_dist * (int64_t)ray_dir_y0;

        int dist_idx = row_dist >> 14;
        if (dist_idx < 0) dist_idx = 0;
        if (dist_idx > 63) dist_idx = 63;
        uint16_t shade = (uint16_t)((rc->shade_lut[dist_idx] * 212) >> 8);
        RcPixel* row_out = &rc->fb[y * RC_W];

        for (x = 0; x < RC_W; x++) {
            if (y < rc->wall_top[x]) {
                int tx = (int)(ceil_x >> (RC_FP_SHIFT + RC_FP_SHIFT - 6)) & RC_TEX_MASK;
                int ty = (int)(ceil_y >> (RC_FP_SHIFT + RC_FP_SHIFT - 6)) & RC_TEX_MASK;
                RcPixel cp = rc->ceil_tex[ty * RC_TEX_SZ + tx];
                /* Self-illuminated saucer lamp center stays brighter at mid-distance */
                uint16_t c_shade = shade;
                if (cp.r > 200 && cp.g > 220) {
                    c_shade = (uint16_t)(shade + ((256 - shade) >> 1));
                }
                row_out[x] = rc_shade_fog(cp, c_shade, fog_r, fog_g, fog_b);
            }
            ceil_x += step_x;
            ceil_y += step_y;
        }
    }

    /* Update script zbuf[0..31] (~100 units per tile) for billboard occlusion */
    if (zbuf_out && zbuf_base >= 0) {
        for (int c = 0; c < 32; c++) {
            if (zbuf_base + c < max_cells) {
                /* Take minimum of center 4 columns so sprites don't bleed past wall edges */
                int base_x = c * 10;
                int32_t dmin = rc->zbuf320[base_x + 5];
                int32_t d2   = rc->zbuf320[base_x + 2];
                int32_t d3   = rc->zbuf320[base_x + 7];
                if (d2 < dmin) dmin = d2;
                if (d3 < dmin) dmin = d3;
                int32_t dm = (int32_t)(((int64_t)dmin * 100) >> RC_FP_SHIFT);
                if (dm < 12) dm = 12;
                if (dm > 1600) dm = 1600;
                zbuf_out[zbuf_base + c] = (int16_t)dm;
            }
        }
    }
}

#endif /* HAL_RAYCAST_H */
