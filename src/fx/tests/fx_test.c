/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_test.c - Portable C99 verification suite for Macondo FX core & engines.
 */

#include <stdio.h>
#include "../fx_all.h"

static int g_failures = 0;

#define CHECK(cond, msg) do { \
    if (!(cond)) { \
        fprintf(stderr, "FAIL: %s (line %d)\n", (msg), __LINE__); \
        ++g_failures; \
    } \
} while (0)

int main(void) {
    FxScene scene;
    FxScanlineEngine sc;
    FxIsoEngine iso;
    FxAffineEngine aff;
    FxWallSpan span;
    FxVoxelEngine vox;
    static uint8_t tex64[64];
    static uint8_t hmap[64 * 64];
    static uint8_t cmap[64 * 64];
    uint16_t i, caps;
    uint8_t *fb;
    int16_t sx, sy;
    uint8_t lod;

    /* 1. Math sanity */
    CHECK(fx_mul88(FX16_FROM_INT(3), FX16_FROM_INT(4)) == FX16_FROM_INT(12), "mul88 3*4");
    CHECK(fx_mul88(FX16_FROM_INT(-3), FX16_FROM_INT(4)) == FX16_FROM_INT(-12), "mul88 -3*4");
    CHECK(fx_mul88(FX16_FROM_INT(-3), FX16_FROM_INT(-5)) == FX16_FROM_INT(15), "mul88 -3*-5");
    CHECK(fx_mul1616(FX32_FROM_INT(10), FX32_FROM_INT(-6)) == FX32_FROM_INT(-60), "mul1616 10*-6");
    CHECK(fx_mul1616(FX32_FROM_INT(25), FX32_FROM_INT(25)) == FX32_FROM_INT(625), "mul1616 25*25");
    CHECK(fx_sin(0) == 0 && fx_cos(0) == 256, "sin/cos at 0");
    CHECK(fx_sin(64) == 256 && fx_cos(64) == 0, "sin/cos at 90deg");
    CHECK(fx_sin(192) == -256, "sin at 270deg");
    CHECK(fx_project_z(16, 16) == 16, "project_z z=16 identity");
    CHECK(fx_project_z(-16, 16) == -16, "project_z negative");
    CHECK(fx_clamp_z(-5) == 1 && fx_clamp_z(500) == 255, "clamp_z bounds");

    /* 2. HAL lifecycle & caps */
    fx_hal_init(FX_VIDEO_FRAMEBUFFER);
    caps = fx_hal_caps();
    CHECK((caps & FX_CAP_TILE_SPRITE) != 0, "caps tile sprite");
    fx_hal_begin_frame();
    fx_hal_fb_clear(0x03u);

    fb = fx_hal_fb_get_buffer();
    if (fb && FX_FB_WIDTH > 0 && FX_FB_HEIGHT > 0) {
        CHECK(fb[0] == 0x03u, "fb clear byte 0");
        CHECK(fb[FX_FB_WIDTH * FX_FB_HEIGHT - 1] == 0x03u, "fb clear last byte");

        /* HLine & clipping */
        fx_hal_fb_draw_hline_solid(10, -5, FX_FB_WIDTH + 5, 0x55u);
        CHECK(fb[10 * FX_FB_WIDTH + 0] == 0x55u, "hline clip left");
        CHECK(fb[10 * FX_FB_WIDTH + (FX_FB_WIDTH - 1)] == 0x55u, "hline clip right");
        CHECK(fb[9 * FX_FB_WIDTH + 0] == 0x03u, "hline no bleed above");

        /* Raycast textured vertical span */
        for (i = 0; i < 64; ++i) tex64[i] = (uint8_t)(0x40u + i);
        span.y_top = 4;
        span.y_bot = 36;
        span.tex_col = tex64;
        span.v_start = 0;
        span.v_step = FX32_ONE;
        fx_raycast_submit_column(12, &span);
        CHECK(fb[4 * FX_FB_WIDTH + 12] == 0x40u, "vline_tex start");
        CHECK(fb[10 * FX_FB_WIDTH + 12] == 0x46u, "vline_tex step");

        /* Polygon backface culling & flat triangle fill (wireframe on stock SNES / 8-bit) */
        CHECK(fx_poly_cross2d(0, 0, 10, 0, 5, 10) > 0, "poly front face");
        CHECK(fx_poly_cross2d(0, 0, 5, 10, 10, 0) < 0, "poly back face");
        fx_poly_submit_tri(20, 20, 60, 20, 40, 50, 0x77u, 0);
        if (FX_TARGET_TIER <= FX_TIER_2_16BIT_FAST || (caps & FX_CAP_COPROC)) {
            CHECK(fb[30 * FX_FB_WIDTH + 40] == 0x77u, "poly tri center filled");
            fx_poly_submit_tri(20, 20, 40, 50, 60, 20, 0x99u, 0);
            CHECK(fb[30 * FX_FB_WIDTH + 40] == 0x77u, "poly culled backface");
        } else {
            CHECK(fb[20 * FX_FB_WIDTH + 40] == 0x77u, "poly tri wireframe edge");
            fx_poly_submit_tri(20, 20, 40, 50, 60, 20, 0x99u, 0);
            CHECK(fb[20 * FX_FB_WIDTH + 40] == 0x77u, "poly culled backface");
        }

        /* Mode 7 affine floor */
        fx_hal_horizon_set(FX_FB_HEIGHT / 2, 0);
        aff.cam_x = 0; aff.cam_y = 0; aff.cam_z = FX16_FROM_INT(1);
        aff.angle = 32;
        aff.line_count = (FX_FB_HEIGHT / 2 < FX_AFFINE_LINES) ? (FX_FB_HEIGHT / 2) : FX_AFFINE_LINES;
        fx_affine_update_lut(&aff);

        /* Voxel terrain */
        for (i = 0; i < 64 * 64; ++i) {
            hmap[i] = (uint8_t)((i & 31u) + ((i >> 6) & 31u));
            cmap[i] = (uint8_t)(0x20u + (hmap[i] & 0x0Fu));
        }
        vox.cam_x = FX16_FROM_INT(16);
        vox.cam_y = FX16_FROM_INT(16);
        vox.cam_height = 80;
        vox.horizon_y = FX_FB_HEIGHT / 2;
        vox.yaw = 0;
        vox.z_near = 2;
        vox.z_far = 64;
        vox.map_mask = 63;
        vox.map_shift = 6;
        vox.heightmap = hmap;
        vox.colormap = cmap;
        fx_voxel_render_frame(&vox);
    }

    /* 3. Scene, AABB, O(n) Z-sort, Scanline Scaler & Isometric */
    fx_scene_clear(&scene);
    CHECK(fx_scene_add(&scene, 0, 0, 20, 1, 0, FX_ENT_ACTIVE | FX_ENT_VISIBLE) == 0, "scene add 0");
    CHECK(fx_scene_add(&scene, 2, 2, 20, 2, 0, FX_ENT_ACTIVE | FX_ENT_VISIBLE) == 1, "scene add 1");
    CHECK(fx_scene_add(&scene, 100, 0, 120, 3, 0, FX_ENT_ACTIVE | FX_ENT_VISIBLE) == 2, "scene add 2");
    CHECK(fx_aabb_overlap(&scene.entities[0], &scene.entities[1]) == 1, "aabb overlap");
    CHECK(fx_aabb_overlap(&scene.entities[0], &scene.entities[2]) == 0, "aabb disjoint");

    sc.mode = FX_SC_MODE_OUTRUN;
    sc.cam.x = 0; sc.cam.y = 0; sc.cam.z = 0;
    sc.cam.horizon_y = FX_FB_HEIGHT / 2;
    sc.cam.center_x = FX_FB_WIDTH / 2;
    sc.active_lines = 16;
    for (i = 0; i < 16; ++i) { sc.scroll_x[i] = (int16_t)i; sc.tex_row[i] = (uint8_t)i; }
    fx_scanline_render_frame(&sc, &scene);
    CHECK(scene.entities[0].lod > scene.entities[2].lod, "LOD near > far");

    iso.cam_iso_x = 0; iso.cam_iso_y = 0;
    fx_iso_render_frame(&iso, &scene);
    fx_project_iso(10, 4, 2, 0, 0, &sx, &sy);
    CHECK(sx == 6 && sy == 5, "iso projection");
    (void)lod;

    fx_hal_end_frame();

    if (g_failures == 0) {
        printf("PASS: Macondo FX test suite (tier=%d, fb=%dx%d, caps=0x%04X)\n",
               FX_TARGET_TIER, FX_FB_WIDTH, FX_FB_HEIGHT, (unsigned)caps);
        return 0;
    }
    fprintf(stderr, "FAILED: %d check(s)\n", g_failures);
    return 1;
}
