/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_scene.h - Shared 3D/pseudo-3D entity model, AABB collision, and O(n) Z-sort.
 *
 * Reused across OutRun, 3-D WorldRunner, Sky Destroyer, Space Harrier,
 * and Isometric games without dynamic allocation or qsort().
 */

#ifndef MACONDO_FX_SCENE_H
#define MACONDO_FX_SCENE_H

#include "fx_math.h"

#define FX_ENT_ACTIVE  (1u << 0)
#define FX_ENT_VISIBLE (1u << 1)
#define FX_ENT_FLIP_X  (1u << 2)
#define FX_ENT_SOLID   (1u << 3)

typedef struct {
    int16_t  x, y, z;       /* World coordinates (engine-defined scale)      */
    int16_t  vx, vy, vz;    /* Velocity per frame                            */
    int16_t  half_w, half_h, half_d; /* AABB extents for 3D collision        */
    uint16_t sprite_id;     /* Logical asset id (mapped to LODs by engine)   */
    uint8_t  flags;         /* FX_ENT_* bitmask                              */
    uint8_t  lod;           /* Computed LOD level (0=far/tiny .. 3=near/big) */
    uint8_t  kind;          /* Game-specific archetype                       */
    uint8_t  next;          /* Intrusive linked-list index for bucket sort   */
} FxEntity3D;

typedef struct {
    int16_t    x, y, z;
    fx_angle_t yaw;
    fx_angle_t pitch;
    int16_t    horizon_y;
    int16_t    center_x;
} FxCamera3D;

typedef struct {
    FxEntity3D entities[FX_MAX_ENTITIES];
    uint8_t    bucket_head[FX_Z_BUCKETS];
    uint8_t    count;
} FxScene;

#define FX_LIST_END 0xFFu

FX_INLINE void fx_scene_clear(FxScene *scene) {
    uint8_t i;
    scene->count = 0;
    for (i = 0; i < FX_Z_BUCKETS; ++i) {
        scene->bucket_head[i] = FX_LIST_END;
    }
}

FX_INLINE uint8_t fx_scene_add(FxScene *scene, int16_t x, int16_t y, int16_t z,
                               uint16_t sprite_id, uint8_t kind, uint8_t flags) {
    uint8_t idx;
    FxEntity3D *e;
    if (scene->count >= FX_MAX_ENTITIES) return FX_LIST_END;
    idx = scene->count++;
    e = &scene->entities[idx];
    e->x = x; e->y = y; e->z = z;
    e->vx = 0; e->vy = 0; e->vz = 0;
    e->half_w = 8; e->half_h = 8; e->half_d = 8;
    e->sprite_id = sprite_id;
    e->flags = flags;
    e->lod = 0;
    e->kind = kind;
    e->next = FX_LIST_END;
    return idx;
}

FX_INLINE int16_t fx_aabb_overlap(const FxEntity3D *a, const FxEntity3D *b) {
    if (fx_abs16((int16_t)(a->x - b->x)) > (int16_t)(a->half_w + b->half_w)) return 0;
    if (fx_abs16((int16_t)(a->y - b->y)) > (int16_t)(a->half_h + b->half_h)) return 0;
    if (fx_abs16((int16_t)(a->z - b->z)) > (int16_t)(a->half_d + b->half_d)) return 0;
    return 1;
}

/* Bucket-sort entities back-to-front (highest Z bucket first) in O(n) */
FX_INLINE void fx_scene_sort_z(FxScene *scene, uint8_t z_shift) {
    uint8_t i;
    for (i = 0; i < FX_Z_BUCKETS; ++i) {
        scene->bucket_head[i] = FX_LIST_END;
    }
    for (i = 0; i < scene->count; ++i) {
        FxEntity3D *e = &scene->entities[i];
        uint8_t b;
        if (!(e->flags & FX_ENT_ACTIVE) || !(e->flags & FX_ENT_VISIBLE)) {
            continue;
        }
        if (e->z < 0) continue;
        b = (uint8_t)(e->z >> z_shift);
        if (b >= FX_Z_BUCKETS) b = FX_Z_BUCKETS - 1;
        e->next = scene->bucket_head[b];
        scene->bucket_head[b] = i;
    }
}

/* Perspective projection shared by OutRun / WorldRunner / Sky Destroyer */
FX_INLINE void fx_project_persp(const FxCamera3D *cam, const FxEntity3D *e,
                                int16_t *out_sx, int16_t *out_sy, uint8_t *out_lod) {
    uint8_t z_idx = fx_clamp_z((int16_t)(e->z - cam->z));
    *out_sx = (int16_t)(cam->center_x + fx_project_z((int16_t)(e->x - cam->x), z_idx));
    *out_sy = (int16_t)(cam->horizon_y - fx_project_z((int16_t)(e->y - cam->y), z_idx));
    if (out_lod) {
        if (z_idx < 24)      *out_lod = 3; /* Near / largest sprite */
        else if (z_idx < 64) *out_lod = 2;
        else if (z_idx < 128)*out_lod = 1;
        else                 *out_lod = 0; /* Far / tiny sprite     */
    }
}

/* Division-free isometric projection */
FX_INLINE void fx_project_iso(int16_t x, int16_t y, int16_t z,
                              int16_t cam_iso_x, int16_t cam_iso_y,
                              int16_t *out_sx, int16_t *out_sy) {
    *out_sx = (int16_t)((x - y) - cam_iso_x);
    *out_sy = (int16_t)((((x + y) >> 1) - z) - cam_iso_y);
}

#endif /* MACONDO_FX_SCENE_H */
