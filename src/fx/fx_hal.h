/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal.h - Extended effect HAL contract for Macondo's C99/ASM engines.
 *
 * Game logic and engines in src/fx/engines/ NEVER include SDK headers
 * (<genesis.h>, <snes.h>, <tonc.h>, <nes.h>, <gb/gb.h>).
 * They call only fx_hal_* primitives, which complement src/hal/hal_gfx.h.
 *
 * Each console port hides its raster IRQs, HDMA channels, DMA transfers,
 * Chunky-to-Planar tables, coprocessor dispatch, or hand-written ASM
 * behind this exact C99 interface.
 */

#ifndef MACONDO_FX_HAL_H
#define MACONDO_FX_HAL_H

#include "fx_math.h"

typedef enum {
    FX_VIDEO_TILE_SPRITE = 0, /* Isometric, Sky Destroyer */
    FX_VIDEO_SCANLINE    = 1, /* OutRun, 3-D WorldRunner, Mode 7 */
    FX_VIDEO_FRAMEBUFFER = 2  /* Raycasting (Doom/Wolf3D), Voxels, Polygons */
} FxVideoMode;

/* Lifecycle and capabilities */
uint16_t fx_hal_caps(void);
void fx_hal_init(FxVideoMode mode);
void fx_hal_begin_frame(void);
void fx_hal_end_frame(void);

/* Scanline / raster effects (OutRun, WorldRunner, horizon shifts) */
void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count);
void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x);

/* Super Scaler / Isometric sprite & tile submission */
void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags);
void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y);

/* Affine ground (Mode 7 HW on SNES/GBA, SW raster on Mega Drive/Neo Geo) */
void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count);

/* Linear framebuffer primitives (Tier 1/2/3 software renderers) */
uint8_t *fx_hal_fb_get_buffer(void);
void fx_hal_fb_clear(uint8_t color);
void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step);
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color);
void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color);
void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color);
void fx_hal_fb_present(void);

#endif /* MACONDO_FX_HAL_H */
