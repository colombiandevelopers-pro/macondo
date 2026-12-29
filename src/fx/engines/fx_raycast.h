/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_raycast.h - 2.5D column raycasting / portal engine interface.
 *
 * Covers: Wolfenstein 3D, Doom-style corridors, real-time dungeon crawlers.
 * Submits textured vertical spans to fx_hal_fb_draw_vline_tex().
 */

#ifndef MACONDO_FX_ENGINE_RAYCAST_H
#define MACONDO_FX_ENGINE_RAYCAST_H

#include "../fx_hal.h"

typedef struct {
    fx32_t     pos_x, pos_y;
    fx_angle_t dir;
    uint16_t   view_w;
    uint16_t   view_h;
    uint8_t    sky_color;
    uint8_t    floor_color;
} FxRaycastEngine;

typedef struct {
    int16_t        y_top;
    int16_t        y_bot;
    const uint8_t *tex_col;
    fx32_t         v_start;
    fx32_t         v_step;
} FxWallSpan;

FX_INLINE void fx_raycast_submit_column(uint16_t x, const FxWallSpan *span) {
    fx_hal_fb_draw_vline_tex(x, span->y_top, span->y_bot,
                             span->tex_col, span->v_start, span->v_step);
}

#endif /* MACONDO_FX_ENGINE_RAYCAST_H */
