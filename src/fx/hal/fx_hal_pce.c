/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_pce.c - PC Engine / TurboGrafx-16 (HuC6280 @ 7.16 MHz) FX backend.
 *
 * Uses HuC6270 VDC raster counter (RCR) interrupts for per-scanline H-scroll
 * (aligned with src/ports/pce/pce_irq.s) and SAT sprite LOD submission.
 * Optional low-res software framebuffer window (128x112).
 */

#include "fx_fb_common.h"

#define PCE_FX_MAX_LINES 224
#define PCE_FX_MAX_SPRITES 64

static int16_t  g_pce_scroll_x[PCE_FX_MAX_LINES];
static uint16_t g_pce_line_count = 0;
static uint8_t  g_pce_sat_slot = 0;
static int16_t  g_pce_horizon_y = 64;
static int16_t  g_pce_horizon_sx = 0;
static int16_t  g_pce_iso_x = 0;
static int16_t  g_pce_iso_y = 0;

/* SAT shadow entries for HuC6270 VDC DMA transfer */
static int16_t  g_pce_sat_x[PCE_FX_MAX_SPRITES];
static int16_t  g_pce_sat_y[PCE_FX_MAX_SPRITES];
static uint16_t g_pce_sat_tile[PCE_FX_MAX_SPRITES];
static uint8_t  g_pce_sat_attr[PCE_FX_MAX_SPRITES];

#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
static uint8_t g_pce_fb[FX_FB_WIDTH * FX_FB_HEIGHT];
#endif

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_SCANLINE_IRQ |
                               FX_CAP_LINE_SCROLL | FX_CAP_DMA_PRESENT);
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    caps |= FX_CAP_FRAMEBUFFER;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    g_pce_line_count = 0;
    g_pce_sat_slot = 0;
}

void fx_hal_begin_frame(void) {
    g_pce_sat_slot = 0;
}

void fx_hal_end_frame(void) {
    while (g_pce_sat_slot < PCE_FX_MAX_SPRITES) {
        g_pce_sat_y[g_pce_sat_slot++] = 240;
    }
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    uint16_t i;
    if (!scroll_x) return;
    if (count > PCE_FX_MAX_LINES) count = PCE_FX_MAX_LINES;
    for (i = 0; i < count; ++i) g_pce_scroll_x[i] = scroll_x[i];
    g_pce_line_count = count;
    (void)tex_row;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_pce_horizon_y = horizon_y;
    g_pce_horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    if (g_pce_sat_slot >= PCE_FX_MAX_SPRITES) return;
    g_pce_sat_x[g_pce_sat_slot]    = sx;
    g_pce_sat_y[g_pce_sat_slot]    = sy;
    g_pce_sat_tile[g_pce_sat_slot] = (uint16_t)(sprite_id + ((uint16_t)lod_level << 2));
    g_pce_sat_attr[g_pce_sat_slot] = (uint8_t)((flags & 4u) ? 0x08u : 0x00u);
    g_pce_sat_slot++;
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    g_pce_iso_x = cam_iso_x;
    g_pce_iso_y = cam_iso_y;
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_affine_floor_fast(g_pce_fb, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_pce_horizon_y, g_pce_horizon_sx, a, b, c, d, count);
#else
    (void)a; (void)b; (void)c; (void)d; (void)count;
#endif
}

uint8_t *fx_hal_fb_get_buffer(void) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    return g_pce_fb;
#else
    return (uint8_t *)0;
#endif
}

void fx_hal_fb_clear(uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_clear_fast(g_pce_fb, FX_FB_WIDTH, FX_FB_HEIGHT, color);
#else
    (void)color;
#endif
}

void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_hline_fast(g_pce_fb, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
#else
    (void)y; (void)x_left; (void)x_right; (void)color;
#endif
}

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_vline_tex_fast(g_pce_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
#else
    (void)x; (void)y_top; (void)y_bot; (void)tex_col; (void)v; (void)v_step;
#endif
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_line_fast(g_pce_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)color;
#endif
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)x2; (void)y2; (void)color;
#endif
}

void fx_hal_fb_present(void) {
    (void)g_pce_line_count;
    (void)g_pce_iso_x;
    (void)g_pce_iso_y;
    (void)g_pce_sat_x;
    (void)g_pce_sat_y;
    (void)g_pce_sat_tile;
    (void)g_pce_sat_attr;
}
