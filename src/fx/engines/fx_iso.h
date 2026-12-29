/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_iso.h - Isometric / oblique projection engine interface.
 *
 * Covers: Landstalker, Equinox, Sonic 3D Blast, tactical RPG grids.
 * Uses pure integer shifts (no divisions) and standard tile/sprite hardware.
 */

#ifndef MACONDO_FX_ENGINE_ISO_H
#define MACONDO_FX_ENGINE_ISO_H

#include "../fx_hal.h"
#include "../fx_scene.h"

typedef struct {
    int16_t cam_iso_x;
    int16_t cam_iso_y;
} FxIsoEngine;

FX_INLINE void fx_iso_render_frame(const FxIsoEngine *eng, FxScene *scene) {
    uint8_t b, idx;
    int16_t sx, sy;

    fx_hal_tilemap_draw_iso(eng->cam_iso_x, eng->cam_iso_y);
    fx_scene_sort_z(scene, 4);
    for (b = 0; b < FX_Z_BUCKETS; ++b) {
        idx = scene->bucket_head[b];
        while (idx != FX_LIST_END) {
            const FxEntity3D *e = &scene->entities[idx];
            fx_project_iso(e->x, e->y, e->z, eng->cam_iso_x, eng->cam_iso_y, &sx, &sy);
            fx_hal_sprite_push_lod(sx, sy, e->sprite_id, 0, e->flags);
            idx = e->next;
        }
    }
}

#endif /* MACONDO_FX_ENGINE_ISO_H */
