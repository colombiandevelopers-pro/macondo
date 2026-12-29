/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_voxel.h - Heightmap voxel terrain engine (Comanche-style).
 *
 * Pure integer C99 column raymarching over a power-of-two heightmap + colormap
 * with front-to-back Y-buffer occlusion. No divisions in inner pixel loops.
 *
 * Viable on: Tier 0 (64-bit), Tier 1 (32-bit: GBA/32X/Saturn/PS1/DC/DOS),
 *            and Tier 2 (16-bit fast: Mega Drive/Neo Geo in small window).
 */

#ifndef MACONDO_FX_ENGINE_VOXEL_H
#define MACONDO_FX_ENGINE_VOXEL_H

#include "../fx_hal.h"

typedef struct {
    fx16_t         cam_x, cam_y;     /* Q8.8 position on heightmap           */
    int16_t        cam_height;       /* Altitude above heightmap units       */
    int16_t        horizon_y;        /* Screen Y horizon                     */
    fx_angle_t     yaw;              /* Facing angle (0..255)                */
    uint8_t        z_near;           /* Start depth (>= 1)                   */
    uint8_t        z_far;            /* Draw distance (<= FX_INV_Z_SIZE-1)   */
    uint8_t        map_mask;         /* (map_size - 1), e.g. 63 or 127       */
    uint8_t        map_shift;        /* log2(map_size), e.g. 6 or 7          */
    const uint8_t *heightmap;        /* map_size * map_size heights          */
    const uint8_t *colormap;         /* map_size * map_size color indices    */
} FxVoxelEngine;

FX_INLINE void fx_voxel_render_frame(const FxVoxelEngine *eng) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    uint8_t *fb = fx_hal_fb_get_buffer();
    int16_t y_buf[FX_FB_WIDTH];
    uint16_t x;
    uint16_t z;
    fx16_t cos_a, sin_a;
    uint16_t z_start, z_end;

    if (!fb || !eng || !eng->heightmap || !eng->colormap) return;

    for (x = 0; x < FX_FB_WIDTH; ++x) {
        y_buf[x] = FX_FB_HEIGHT;
    }

    cos_a = fx_cos(eng->yaw);
    sin_a = fx_sin(eng->yaw);
    z_start = eng->z_near ? eng->z_near : 1u;
    z_end   = (uint16_t)eng->z_far;
    if (z_end >= FX_INV_Z_SIZE) z_end = FX_INV_Z_SIZE - 1u;

    for (z = z_start; z <= z_end; z = (uint16_t)(z + (z < 32u ? 1u : 2u))) {
        uint16_t inv_z = fx_inv_z_lut[z];
        int16_t plx = (int16_t)(eng->cam_x + fx_mul88((fx16_t)(-z << 4), (fx16_t)(cos_a + sin_a)));
        int16_t ply = (int16_t)(eng->cam_y + fx_mul88((fx16_t)(-z << 4), (fx16_t)(sin_a - cos_a)));
        int16_t prx = (int16_t)(eng->cam_x + fx_mul88((fx16_t)( z << 4), (fx16_t)(cos_a - sin_a)));
        int16_t pry = (int16_t)(eng->cam_y + fx_mul88((fx16_t)( z << 4), (fx16_t)(sin_a + cos_a)));
        fx32_t dx = (fx32_t)(((int32_t)(prx - plx) << 8) / (int32_t)FX_FB_WIDTH);
        fx32_t dy = (fx32_t)(((int32_t)(pry - ply) << 8) / (int32_t)FX_FB_WIDTH);
        fx32_t sx = (fx32_t)plx << 8;
        fx32_t sy = (fx32_t)ply << 8;

        for (x = 0; x < FX_FB_WIDTH; ++x) {
            uint16_t mx = (uint16_t)(FX16_TO_INT((fx16_t)(sx >> 8))) & eng->map_mask;
            uint16_t my = (uint16_t)(FX16_TO_INT((fx16_t)(sy >> 8))) & eng->map_mask;
            uint32_t midx = ((uint32_t)my << eng->map_shift) | mx;
            int16_t h = (int16_t)eng->heightmap[midx];
            int16_t scr_y = (int16_t)(eng->horizon_y +
                (int16_t)(((int32_t)(eng->cam_height - h) * (int32_t)inv_z) >> 10));
            if (scr_y < 0) scr_y = 0;
            if (scr_y < y_buf[x]) {
                uint8_t col = eng->colormap[midx];
                int16_t y;
                uint8_t *dst = &fb[(uint32_t)scr_y * FX_FB_WIDTH + x];
                for (y = scr_y; y < y_buf[x]; ++y) {
                    *dst = col;
                    dst += FX_FB_WIDTH;
                }
                y_buf[x] = scr_y;
            }
            sx += dx;
            sy += dy;
        }
    }
#else
    (void)eng;
#endif
}

#endif /* MACONDO_FX_ENGINE_VOXEL_H */
