/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_v810.c - NEC V810 (32-bit RISC @ 20/21.47 MHz) FX backend:
 *   Nintendo Virtual Boy (VIP stereoscopic FB), NEC PC-FX (HuC6270/HuC6272).
 *
 * Uses single-cycle hardware 32x32->64 MUL in pure C99 (src/fx/arch/fx_v810.h)
 * and shared integer rasterizer helpers from fx_fb_common.h.
 */

#include "fx_fb_common.h"

static uint8_t        g_v810_fb_mem[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN4;
static FxFbSceneState g_v810_state;

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_FRAMEBUFFER |
                               FX_CAP_DMA_PRESENT | FX_CAP_LINE_SCROLL);
#if defined(MACONDO_VB)
    caps |= FX_CAP_SPRITE_SCALE;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    g_v810_state.horizon_y = FX_FB_HEIGHT / 2;
    g_v810_state.horizon_sx = 0;
    fx_fb_state_begin(&g_v810_state);
    fx_hal_fb_clear(0);
}

void fx_hal_begin_frame(void) {
    fx_fb_state_begin(&g_v810_state);
}

void fx_hal_end_frame(void) {
    fx_hal_fb_present();
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    fx_fb_scanline_apply(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, scroll_x, tex_row, count);
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_v810_state.horizon_y = horizon_y;
    g_v810_state.horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    fx_fb_state_push_sprite(&g_v810_state, sx, sy, sprite_id, lod_level, flags);
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    fx_fb_state_set_iso(&g_v810_state, cam_iso_x, cam_iso_y);
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    fx_fb_affine_floor_fast(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_v810_state.horizon_y, g_v810_state.horizon_sx,
                            a, b, c, d, count);
}

uint8_t *fx_hal_fb_get_buffer(void) {
    return g_v810_fb_mem;
}

void fx_hal_fb_clear(uint8_t color) {
    fx_fb_clear_fast(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, color);
}

void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    fx_fb_hline_fast(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
}

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_v810_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

void fx_hal_fb_present(void) {
#if defined(MACONDO_VB)
    /* Virtual Boy VIP framebuffer presentation hook (2bpp L/R buffers at 0x00000000) */
    (void)g_v810_fb_mem;
#elif defined(MACONDO_PCFX)
    /* PC-FX HuC6270/HuC6272 King/BG framebuffer presentation hook */
    (void)g_v810_fb_mem;
#endif
}
