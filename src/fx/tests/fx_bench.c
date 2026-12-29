/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_bench.c - Portable benchmark for Macondo FX core math & software engines.
 */

#include <stdio.h>
#include <time.h>
#include "../fx_all.h"

static double now_ms(void) {
    return ((double)clock() * 1000.0) / (double)CLOCKS_PER_SEC;
}

int main(void) {
    volatile int32_t sink = 0;
    double t0, dt;
    uint32_t i, iters;
    FxAffineEngine aff;
    FxVoxelEngine vox;
    FxWallSpan span;
    static uint8_t tex64[64];
    static uint8_t hmap[64 * 64];
    static uint8_t cmap[64 * 64];

    fx_hal_init(FX_VIDEO_FRAMEBUFFER);
    for (i = 0; i < 64; ++i) tex64[i] = (uint8_t)(0x40u + i);
    for (i = 0; i < 64 * 64; ++i) {
        hmap[i] = (uint8_t)((i & 31u) + ((i >> 6) & 31u));
        cmap[i] = (uint8_t)(0x20u + (hmap[i] & 0x0Fu));
    }

    printf("Macondo FX Benchmark (tier=%d, fb=%dx%d, caps=0x%04X)\n",
           FX_TARGET_TIER, FX_FB_WIDTH, FX_FB_HEIGHT, (unsigned)fx_hal_caps());

    /* 1. Math kernel */
    iters = 2000000u;
    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        sink += fx_mul88((fx16_t)(i & 1023u), fx_sin((fx_angle_t)i));
    }
    dt = now_ms() - t0;
    printf("  fx_mul88+sin  : %lu ops in %.2f ms (%.1f Mops/s)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt * 1000.0)) : 0.0);

    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        sink += fx_mul1616(FX32_FROM_INT((int32_t)(i & 255u)), (fx32_t)0x00018000L);
    }
    dt = now_ms() - t0;
    printf("  fx_mul1616    : %lu ops in %.2f ms (%.1f Mops/s)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt * 1000.0)) : 0.0);

    /* 2. Flat-shaded triangles (division-free Q16.16 edge stepping) */
    iters = 2000u;
    fx_hal_fb_clear(0);
    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        int16_t ox = (int16_t)(i & 63u);
        fx_hal_fb_draw_triangle((int16_t)(10 + ox), 20, (int16_t)(180 + ox), 30,
                                (int16_t)(90 + ox), 180, (uint8_t)(i & 255u));
    }
    dt = now_ms() - t0;
    printf("  flat_triangle : %lu tris in %.2f ms (%.0f tris/s)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt / 1000.0)) : 0.0);

    /* 3. Raycast textured vertical columns */
    iters = 200u;
    span.y_top = 10; span.y_bot = (int16_t)(FX_FB_HEIGHT - 10);
    span.tex_col = tex64; span.v_start = 0; span.v_step = FX32_ONE / 2;
    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        uint16_t x;
        for (x = 0; x < FX_FB_WIDTH; ++x) fx_raycast_submit_column(x, &span);
    }
    dt = now_ms() - t0;
    printf("  raycast_frame : %lu frames in %.2f ms (%.0f FPS)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt / 1000.0)) : 0.0);

    /* 4. Mode 7 affine DDA floor */
    aff.cam_x = 0; aff.cam_y = 0; aff.cam_z = FX16_FROM_INT(1);
    aff.line_count = (FX_FB_HEIGHT / 2 < FX_AFFINE_LINES) ? (FX_FB_HEIGHT / 2) : FX_AFFINE_LINES;
    fx_hal_horizon_set(FX_FB_HEIGHT / 2, 0);
    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        aff.angle = (fx_angle_t)i;
        fx_affine_update_lut(&aff);
    }
    dt = now_ms() - t0;
    printf("  affine_mode7  : %lu frames in %.2f ms (%.0f FPS)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt / 1000.0)) : 0.0);

    /* 5. Voxel heightmap terrain */
    iters = 100u;
    vox.cam_x = FX16_FROM_INT(16); vox.cam_y = FX16_FROM_INT(16);
    vox.cam_height = 80; vox.horizon_y = FX_FB_HEIGHT / 2;
    vox.z_near = 2; vox.z_far = 64; vox.map_mask = 63; vox.map_shift = 6;
    vox.heightmap = hmap; vox.colormap = cmap;
    t0 = now_ms();
    for (i = 0; i < iters; ++i) {
        vox.yaw = (fx_angle_t)i;
        fx_voxel_render_frame(&vox);
    }
    dt = now_ms() - t0;
    printf("  voxel_terrain : %lu frames in %.2f ms (%.0f FPS)\n", (unsigned long)iters, dt, dt > 0 ? (iters / (dt / 1000.0)) : 0.0);

    (void)sink;
    return 0;
}
