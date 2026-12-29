/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_dos.c - x86-32 / x86-16 backend (MS-DOS DJGPP Mode 13h, FM Towns,
 *                WonderSwan / Color V30MZ, PC-98).
 *
 * Uses fx_x86_32_math.s on DJGPP or fx_ia16_math.s on IA-16.
 * When MACONDO_DOS_VGA is defined, presents directly to Mode 13h 0xA0000.
 */

#include "fx_fb_common.h"

#ifdef MACONDO_DOS_VGA
#include <sys/nearptr.h>
#include <string.h>
#endif

static uint8_t g_dos_fb_mem[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN4;
static FxFbSceneState g_dos_state;

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_FRAMEBUFFER);
#if defined(__DJGPP__) || defined(__i386__)
    caps |= FX_CAP_DMA_PRESENT;
#endif
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_MUL1616)
    caps |= FX_CAP_ASM_MATH;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    g_dos_state.horizon_y = FX_FB_HEIGHT / 2;
    g_dos_state.horizon_sx = 0;
    fx_fb_state_begin(&g_dos_state);
    fx_hal_fb_clear(0);
}
void fx_hal_begin_frame(void) { fx_fb_state_begin(&g_dos_state); }
void fx_hal_end_frame(void) { fx_hal_fb_present(); }

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    fx_fb_scanline_apply(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, scroll_x, tex_row, count);
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_dos_state.horizon_y = horizon_y;
    g_dos_state.horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    fx_fb_state_push_sprite(&g_dos_state, sx, sy, sprite_id, lod_level, flags);
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    fx_fb_state_set_iso(&g_dos_state, cam_iso_x, cam_iso_y);
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    fx_fb_affine_floor_fast(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_dos_state.horizon_y, g_dos_state.horizon_sx, a, b, c, d, count);
}

uint8_t *fx_hal_fb_get_buffer(void) { return g_dos_fb_mem; }
void fx_hal_fb_clear(uint8_t color) { fx_fb_clear_fast(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, color); }

void fx_hal_fb_draw_hline_solid(int16_t y, int16_t xl, int16_t xr, uint8_t color) {
    fx_fb_hline_fast(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, y, xl, xr, color);
}

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_dos_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

void fx_hal_fb_present(void) {
#ifdef MACONDO_DOS_VGA
    uint8_t *vga = (uint8_t *)(0xA0000u + __djgpp_conventional_base);
    uint16_t y;
    for (y = 0; y < FX_FB_HEIGHT && y < 200u; ++y) {
        memcpy(vga + (uint32_t)y * 320u,
               g_dos_fb_mem + (uint32_t)y * FX_FB_WIDTH,
               (FX_FB_WIDTH < 320u) ? FX_FB_WIDTH : 320u);
    }
#endif
}
