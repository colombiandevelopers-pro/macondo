/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_stub.c - Portable C99 reference / fallback implementation of fx_hal.h.
 *
 * Demonstrates how every framebuffer primitive works in pure C99 when a port
 * does not supply an ASM-accelerated override (FX_HAS_ASM_*).
 */

#include "fx_hal.h"

#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
static uint8_t g_fx_fb[FX_FB_WIDTH * FX_FB_HEIGHT];
#endif

uint16_t fx_hal_caps(void) {
    uint16_t caps = FX_CAP_TILE_SPRITE;
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    caps |= FX_CAP_FRAMEBUFFER;
#endif
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_MUL1616) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if defined(FX_HAS_ASM_HLINE) || defined(FX_HAS_ASM_VLINE_TEX)
    caps |= FX_CAP_ASM_RASTER;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) { (void)mode; }
void fx_hal_begin_frame(void) {}
void fx_hal_end_frame(void) {}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    (void)scroll_x; (void)tex_row; (void)count;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    (void)horizon_y; (void)scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    (void)sx; (void)sy; (void)sprite_id; (void)lod_level; (void)flags;
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    (void)cam_iso_x; (void)cam_iso_y;
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    (void)a; (void)b; (void)c; (void)d; (void)count;
}

uint8_t *fx_hal_fb_get_buffer(void) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    return g_fx_fb;
#else
    return (uint8_t *)0;
#endif
}

void fx_hal_fb_clear(uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    uint32_t i;
    uint32_t total = (uint32_t)FX_FB_WIDTH * (uint32_t)FX_FB_HEIGHT;
    for (i = 0; i < total; ++i) {
        g_fx_fb[i] = color;
    }
#else
    (void)color;
#endif
}

#ifndef FX_HAS_ASM_HLINE
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    int16_t x;
    uint8_t *row;
    if (y < 0 || y >= FX_FB_HEIGHT) return;
    if (x_left > x_right) { int16_t tmp = x_left; x_left = x_right; x_right = tmp; }
    if (x_left < 0) x_left = 0;
    if (x_right >= FX_FB_WIDTH) x_right = FX_FB_WIDTH - 1;
    row = &g_fx_fb[(uint32_t)y * FX_FB_WIDTH];
    for (x = x_left; x <= x_right; ++x) {
        row[x] = color;
    }
#else
    (void)y; (void)x_left; (void)x_right; (void)color;
#endif
}
#endif

#ifndef FX_HAS_ASM_VLINE_TEX
void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    int16_t y;
    uint8_t *dst;
    if (x >= FX_FB_WIDTH || !tex_col) return;
    if (y_top < 0) {
        v += v_step * (fx32_t)(-y_top);
        y_top = 0;
    }
    if (y_bot >= FX_FB_HEIGHT) y_bot = FX_FB_HEIGHT - 1;
    dst = &g_fx_fb[(uint32_t)y_top * FX_FB_WIDTH + x];
    for (y = y_top; y <= y_bot; ++y) {
        *dst = tex_col[(uint16_t)(FX32_TO_INT(v)) & 63u];
        dst += FX_FB_WIDTH;
        v += v_step;
    }
#else
    (void)x; (void)y_top; (void)y_bot; (void)tex_col; (void)v; (void)v_step;
#endif
}
#endif

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    int16_t dx = fx_abs16((int16_t)(x1 - x0));
    int16_t sx = (x0 < x1) ? 1 : -1;
    int16_t dy = (int16_t)(-fx_abs16((int16_t)(y1 - y0)));
    int16_t sy = (y0 < y1) ? 1 : -1;
    int16_t err = (int16_t)(dx + dy);
    for (;;) {
        if (x0 >= 0 && x0 < FX_FB_WIDTH && y0 >= 0 && y0 < FX_FB_HEIGHT) {
            g_fx_fb[(uint32_t)y0 * FX_FB_WIDTH + (uint32_t)x0] = color;
        }
        if (x0 == x1 && y0 == y1) break;
        {
            int16_t e2 = (int16_t)(err << 1);
            if (e2 >= dy) { err = (int16_t)(err + dy); x0 = (int16_t)(x0 + sx); }
            if (e2 <= dx) { err = (int16_t)(err + dx); y0 = (int16_t)(y0 + sy); }
        }
    }
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)color;
#endif
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    /* Flat-shaded triangle outline fallback; real rasterizer splits at y1 */
    fx_hal_fb_draw_line(x0, y0, x1, y1, color);
    fx_hal_fb_draw_line(x1, y1, x2, y2, color);
    fx_hal_fb_draw_line(x2, y2, x0, y0, color);
}

void fx_hal_fb_present(void) {}
