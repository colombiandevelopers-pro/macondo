/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_scanline_scaler.h - Hybrid Scanline + Super Scaler engine interface.
 *
 * Covers:
 *   - OutRun / Rad Racer / Top Gear (curved road segments + scaled props)
 *   - 3-D WorldRunner / Space Harrier (straight/hill ground + jump physics)
 *   - Sky Destroyer / After Burner (horizon shift + scaled planes/ships)
 */

#ifndef MACONDO_FX_ENGINE_SCANLINE_SCALER_H
#define MACONDO_FX_ENGINE_SCANLINE_SCALER_H

#include "../fx_hal.h"
#include "../fx_scene.h"

#ifndef FX_MAX_SCANLINES
#  if FX_TARGET_TIER == FX_TIER_4_8BIT
#    define FX_MAX_SCANLINES 128
#  else
#    define FX_MAX_SCANLINES 224
#  endif
#endif

typedef enum {
    FX_SC_MODE_OUTRUN      = 0, /* Curved road + sprites */
    FX_SC_MODE_WORLDRUNNER = 1, /* Flat/hill grid + jump + sprites */
    FX_SC_MODE_SKY_COMBAT  = 2  /* Moving horizon + pure Super Scaler */
} FxScanlineMode;

typedef struct {
    FxScanlineMode mode;
    FxCamera3D     cam;
    int16_t        road_curve;
    int16_t        road_slope;
    int16_t        scroll_x[FX_MAX_SCANLINES];
    uint8_t        tex_row[FX_MAX_SCANLINES];
    uint16_t       active_lines;
} FxScanlineEngine;

FX_INLINE void fx_scanline_render_frame(FxScanlineEngine *eng, FxScene *scene) {
    uint8_t b, idx;
    int16_t sx, sy;
    uint8_t lod;

    if (eng->mode == FX_SC_MODE_SKY_COMBAT) {
        fx_hal_horizon_set(eng->cam.horizon_y, eng->scroll_x[0]);
    } else {
        fx_hal_scanline_set_table(eng->scroll_x, eng->tex_row, eng->active_lines);
    }

    fx_scene_sort_z(scene, 3);
    for (b = FX_Z_BUCKETS; b > 0; --b) {
        idx = scene->bucket_head[b - 1];
        while (idx != FX_LIST_END) {
            FxEntity3D *e = &scene->entities[idx];
            fx_project_persp(&eng->cam, e, &sx, &sy, &lod);
            e->lod = lod;
            fx_hal_sprite_push_lod(sx, sy, e->sprite_id, lod, e->flags);
            idx = e->next;
        }
    }
}

#endif /* MACONDO_FX_ENGINE_SCANLINE_SCALER_H */
