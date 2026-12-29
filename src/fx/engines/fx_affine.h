/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_affine.h - Mode 7 / affine ground plane engine interface.
 *
 * HW accelerated on SNES (Mode 7) and GBA (Modes 1/2).
 * Software framebuffer fallback on Mega Drive / Neo Geo / 32X.
 */

#ifndef MACONDO_FX_ENGINE_AFFINE_H
#define MACONDO_FX_ENGINE_AFFINE_H

#include "../fx_hal.h"

#ifndef FX_AFFINE_LINES
#  if FX_TARGET_TIER == FX_TIER_4_8BIT
#    define FX_AFFINE_LINES 64
#  else
#    define FX_AFFINE_LINES 128
#  endif
#endif

typedef struct {
    fx16_t     cam_x, cam_y, cam_z;
    fx_angle_t angle;
    fx16_t     a[FX_AFFINE_LINES];
    fx16_t     b[FX_AFFINE_LINES];
    fx16_t     c[FX_AFFINE_LINES];
    fx16_t     d[FX_AFFINE_LINES];
    uint16_t   line_count;
} FxAffineEngine;

FX_INLINE void fx_affine_update_lut(FxAffineEngine *eng) {
    fx16_t s = fx_sin(eng->angle);
    fx16_t c = fx_cos(eng->angle);
    uint16_t y;
    for (y = 0; y < eng->line_count; ++y) {
        uint8_t z_idx = (uint8_t)((y + 1u) < FX_INV_Z_SIZE ? (y + 1u) : (FX_INV_Z_SIZE - 1u));
        fx16_t scale = (fx16_t)fx_inv_z_lut[z_idx];
        eng->a[y] = fx_mul88(c, scale);
        eng->b[y] = fx_mul88(s, scale);
        eng->c[y] = (fx16_t)(-fx_mul88(s, scale));
        eng->d[y] = fx_mul88(c, scale);
    }
    fx_hal_affine_set_lut(eng->a, eng->b, eng->c, eng->d, eng->line_count);
}

#endif /* MACONDO_FX_ENGINE_AFFINE_H */
