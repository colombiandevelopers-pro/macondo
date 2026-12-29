/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_saturn.c - Sega Saturn (Dual Hitachi SH-2 / VDP1+VDP2) FX backend.
 *
 * Hardware exploitation:
 *   - Hardware math: muls.w & dmuls.l + xtrct via src/fx/arch/fx_sh2_math.s
 *   - Fast 32-bit word span fill: fx_hal_fb_draw_hline_solid in SH-2 ASM
 *   - Division-free flat triangle fill & DDA affine floor (fx_fb_common.h)
 *   - Framebuffer presentation: VDP2 double-buffered bitmap VRAM
 *     (Bank A: 0x25E00000, Bank B: 0x25E40000), matching src/ports/saturn/backend.c
 */

#include "fx_fb_common.h"

#ifdef MACONDO_YAUL_FX
#include <yaul.h>
#endif

static uint8_t  g_saturn_fb_mem[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN4;
uint8_t        *g_saturn_fx_fb = g_saturn_fb_mem;
uint16_t        g_saturn_fx_w  = FX_FB_WIDTH;
uint16_t        g_saturn_fx_h  = FX_FB_HEIGHT;

static uint16_t g_saturn_pal1555[256];
static uint8_t  g_saturn_buf_idx = 0;
static FxFbSceneState g_saturn_state;

#define SATURN_VDP2_BUF0 ((volatile uint16_t *)0x25E00000u)
#define SATURN_VDP2_BUF1 ((volatile uint16_t *)0x25E40000u)

static void saturn_init_palette(void) {
    uint16_t i;
    for (i = 0; i < 256; ++i) {
        uint16_t r = (uint16_t)(((i & 0x07u) * 31u) / 7u);
        uint16_t g = (uint16_t)((((i >> 3) & 0x07u) * 31u) / 7u);
        uint16_t b = (uint16_t)((((i >> 6) & 0x03u) * 31u) / 3u);
        g_saturn_pal1555[i] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
    }
}

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_FRAMEBUFFER |
                               FX_CAP_DMA_PRESENT | FX_CAP_COPROC |
                               FX_CAP_HW_POLY | FX_CAP_SPRITE_SCALE);
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_MUL1616) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if defined(FX_HAS_ASM_HLINE)
    caps |= FX_CAP_ASM_RASTER;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    saturn_init_palette();
    g_saturn_buf_idx = 0;
    g_saturn_state.horizon_y = FX_FB_HEIGHT / 2;
    g_saturn_state.horizon_sx = 0;
    fx_fb_state_begin(&g_saturn_state);
    fx_hal_fb_clear(0);
}

void fx_hal_begin_frame(void) {
    fx_fb_state_begin(&g_saturn_state);
}

void fx_hal_end_frame(void) {
    fx_hal_fb_present();
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    fx_fb_scanline_apply(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, scroll_x, tex_row, count);
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_saturn_state.horizon_y = horizon_y;
    g_saturn_state.horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    fx_fb_state_push_sprite(&g_saturn_state, sx, sy, sprite_id, lod_level, flags);
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    fx_fb_state_set_iso(&g_saturn_state, cam_iso_x, cam_iso_y);
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    fx_fb_affine_floor_fast(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_saturn_state.horizon_y, g_saturn_state.horizon_sx,
                            a, b, c, d, count);
}

uint8_t *fx_hal_fb_get_buffer(void) {
    return g_saturn_fb_mem;
}

void fx_hal_fb_clear(uint8_t color) {
    fx_fb_clear_fast(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, color);
}

#ifndef FX_HAS_ASM_HLINE
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    fx_fb_hline_fast(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
}
#endif

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_saturn_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

void fx_hal_fb_present(void) {
#ifdef MACONDO_YAUL_FX
    volatile uint16_t *vram = g_saturn_buf_idx ? SATURN_VDP2_BUF1 : SATURN_VDP2_BUF0;
    uint16_t y, x;
    for (y = 0; y < FX_FB_HEIGHT; ++y) {
        volatile uint16_t *dst = vram + (uint32_t)y * 512u;
        const uint8_t *src = &g_saturn_fb_mem[(uint32_t)y * FX_FB_WIDTH];
        for (x = 0; x < FX_FB_WIDTH; ++x) {
            dst[x] = g_saturn_pal1555[src[x]];
        }
    }
    g_saturn_buf_idx ^= 1u;
#else
    (void)g_saturn_pal1555;
    (void)g_saturn_buf_idx;
#endif
}
