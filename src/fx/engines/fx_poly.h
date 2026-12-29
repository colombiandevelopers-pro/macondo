/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_poly.h - Flat-shaded / wireframe 3D polygon engine interface.
 *
 * Covers: Elite (8-bit wireframe), Star Fox, Virtua Racing, Hard Drivin'.
 * Uses 2D cross-product backface culling in pure integer C99.
 */

#ifndef MACONDO_FX_ENGINE_POLY_H
#define MACONDO_FX_ENGINE_POLY_H

#include "../fx_hal.h"

typedef struct {
    int16_t x, y, z;
} FxVec3;

typedef struct {
    uint8_t v0, v1, v2;
    uint8_t color;
} FxTri;

/* Returns > 0 if triangle is front-facing in screen space */
FX_INLINE int32_t fx_poly_cross2d(int16_t x0, int16_t y0,
                                  int16_t x1, int16_t y1,
                                  int16_t x2, int16_t y2) {
    return (int32_t)(x1 - x0) * (int32_t)(y2 - y0) -
           (int32_t)(y1 - y0) * (int32_t)(x2 - x0);
}

FX_INLINE void fx_poly_submit_tri(int16_t x0, int16_t y0,
                                  int16_t x1, int16_t y1,
                                  int16_t x2, int16_t y2,
                                  uint8_t color, uint8_t wireframe) {
    if (fx_poly_cross2d(x0, y0, x1, y1, x2, y2) <= 0) {
        return; /* Backface cull */
    }
    if (wireframe) {
        fx_hal_fb_draw_line(x0, y0, x1, y1, color);
        fx_hal_fb_draw_line(x1, y1, x2, y2, color);
        fx_hal_fb_draw_line(x2, y2, x0, y0, color);
    } else {
        fx_hal_fb_draw_triangle(x0, y0, x1, y1, x2, y2, color);
    }
}

#endif /* MACONDO_FX_ENGINE_POLY_H */
