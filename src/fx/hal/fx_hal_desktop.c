/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_desktop.c - Full Desktop (64-bit / 32-bit MinGW-w64 / GCC / Clang) FX backend.
 *
 * Implements every primitive in src/fx/fx_hal.h over an indexed 8-bit software
 * framebuffer (FX_FB_WIDTH x FX_FB_HEIGHT), backed by fx_fb_common.h:
 *   - 64-bit / 32-bit word-aligned clear & horizontal spans
 *   - Scanline DDA Mode 7 affine ground LUT rasterizer
 *   - Textured vertical wall spans (raycasting)
 *   - Division-free flat-shaded filled triangles
 *   - Bresenham lines & H/V fast paths
 *   - Optional Raylib presentation when compiled with -DMACONDO_RAYLIB_FX
 */

#include "fx_fb_common.h"

#ifdef MACONDO_RAYLIB_FX
#include "raylib.h"
#endif

static uint8_t  g_fb[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN8;
static uint32_t g_palette[256];
static FxVideoMode g_mode = FX_VIDEO_FRAMEBUFFER;

static FxFbSceneState g_desktop_state;
static const int16_t *g_scan_scroll = (const int16_t *)0;
static const uint8_t *g_scan_tex    = (const uint8_t *)0;
static uint16_t       g_scan_count  = 0;

#ifdef MACONDO_RAYLIB_FX
static uint32_t  g_rgba[FX_FB_WIDTH * FX_FB_HEIGHT];
static Texture2D g_tex;
static uint8_t   g_tex_ready = 0;
#endif

static void fx_desktop_init_palette(void) {
    uint16_t i;
    for (i = 0; i < 256; ++i) {
        uint8_t r = (uint8_t)((i & 0x07u) * 36u);
        uint8_t g = (uint8_t)(((i >> 3) & 0x07u) * 36u);
        uint8_t b = (uint8_t)(((i >> 6) & 0x03u) * 85u);
        g_palette[i] = 0xFF000000u | ((uint32_t)b << 16) | ((uint32_t)g << 8) | (uint32_t)r;
    }
}

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_SCANLINE_IRQ |
                               FX_CAP_LINE_SCROLL | FX_CAP_AFFINE_HW |
                               FX_CAP_FRAMEBUFFER | FX_CAP_DMA_PRESENT |
                               FX_CAP_FPU | FX_CAP_SIMD | FX_CAP_SPRITE_SCALE);
#if FX_HAS_INT64
    caps |= FX_CAP_64BIT;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    g_mode = mode;
    g_desktop_state.horizon_y = FX_FB_HEIGHT / 2;
    g_desktop_state.horizon_sx = 0;
    fx_fb_state_begin(&g_desktop_state);
    fx_desktop_init_palette();
    fx_hal_fb_clear(0);
#ifdef MACONDO_RAYLIB_FX
    if (!g_tex_ready) {
        Image img = GenImageColor(FX_FB_WIDTH, FX_FB_HEIGHT, BLACK);
        g_tex = LoadTextureFromImage(img);
        UnloadImage(img);
        g_tex_ready = 1;
    }
#endif
}

void fx_hal_begin_frame(void) {
    fx_fb_state_begin(&g_desktop_state);
}

void fx_hal_end_frame(void) {
    fx_hal_fb_present();
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    g_scan_scroll = scroll_x;
    g_scan_tex    = tex_row;
    g_scan_count  = count;
    fx_fb_scanline_apply(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT, scroll_x, tex_row, count);
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_desktop_state.horizon_y  = horizon_y;
    g_desktop_state.horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    fx_fb_state_push_sprite(&g_desktop_state, sx, sy, sprite_id, lod_level, flags);
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    fx_fb_state_set_iso(&g_desktop_state, cam_iso_x, cam_iso_y);
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    fx_fb_affine_floor_fast(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_desktop_state.horizon_y, g_desktop_state.horizon_sx,
                            a, b, c, d, count);
}

uint8_t *fx_hal_fb_get_buffer(void) {
    return g_fb;
}

void fx_hal_fb_clear(uint8_t color) {
    fx_fb_clear_fast(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT, color);
}

void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    fx_fb_hline_fast(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
}

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

void fx_hal_fb_present(void) {
    (void)g_mode;
    (void)g_scan_scroll;
    (void)g_scan_tex;
    (void)g_scan_count;
#ifdef MACONDO_RAYLIB_FX
    if (g_tex_ready) {
        uint32_t i;
        uint32_t total = (uint32_t)FX_FB_WIDTH * (uint32_t)FX_FB_HEIGHT;
        for (i = 0; i < total; ++i) {
            g_rgba[i] = g_palette[g_fb[i]];
        }
        UpdateTexture(g_tex, g_rgba);
    }
#endif
}
