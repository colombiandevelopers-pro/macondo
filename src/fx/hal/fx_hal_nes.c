/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_nes.c - 6502/65C02 backend (NES MMC3/NROM, C64, VIC-20, Plus/4,
 *                Apple II, Atari 8b/5200/7800, BBC Micro, Oric, X16, Lynx).
 *
 * Zero-framebuffer tile/sprite design:
 *   - Compact scanline H-scroll table (up to 64 bands) for MMC3 / raster IRQ
 *   - OAM sprite LOD queue (64 hardware sprites)
 *   - Horizon scroll & isometric tilemap scroll
 *   - Optional 6502 ASM math via src/fx/arch/fx_6502_math.s
 */

#include "../fx_hal.h"
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
#include "fx_fb_common.h"
static uint8_t g_nes_wire_fb[FX_FB_WIDTH * FX_FB_HEIGHT];
#endif

#define NES_FX_MAX_BANDS  64
#define NES_FX_MAX_SPRITES 64

/* Exported scroll band table (low bytes) for fx_nes_mmc3_irq.s */
uint8_t g_nes_fx_scroll_lo[NES_FX_MAX_BANDS];
uint8_t g_nes_fx_band_count = 0;
uint8_t g_nes_fx_band_idx   = 0;

static int16_t g_nes_scroll_x[NES_FX_MAX_BANDS];
static uint8_t g_nes_oam_slot = 0;
static int16_t g_nes_horizon_y = 96;
static int16_t g_nes_horizon_sx = 0;

/* Exported OAM shadow metadata for NES MMC3 / NMI flush routine */
uint8_t g_nes_fx_oam_x[NES_FX_MAX_SPRITES];
uint8_t g_nes_fx_oam_y[NES_FX_MAX_SPRITES];
uint8_t g_nes_fx_oam_tile[NES_FX_MAX_SPRITES];
uint8_t g_nes_fx_oam_attr[NES_FX_MAX_SPRITES];

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_SCANLINE_IRQ);
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    caps |= FX_CAP_FRAMEBUFFER;
#endif
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    g_nes_fx_band_count = 0;
    g_nes_fx_band_idx = 0;
    g_nes_oam_slot = 0;
}

void fx_hal_begin_frame(void) {
    g_nes_oam_slot = 0;
    g_nes_fx_band_idx = 0;
}

void fx_hal_end_frame(void) {
    /* Hide unused trailing sprites below screen */
    while (g_nes_oam_slot < NES_FX_MAX_SPRITES) {
        g_nes_fx_oam_y[g_nes_oam_slot++] = 0xF8u;
    }
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    uint8_t i;
    if (!scroll_x) return;
    if (count > NES_FX_MAX_BANDS) count = NES_FX_MAX_BANDS;
    for (i = 0; i < (uint8_t)count; ++i) {
        g_nes_scroll_x[i] = scroll_x[i];
        g_nes_fx_scroll_lo[i] = (uint8_t)(scroll_x[i] & 0xFF);
    }
    g_nes_fx_band_count = (uint8_t)count;
    (void)tex_row;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_nes_horizon_y = horizon_y;
    g_nes_horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    if (g_nes_oam_slot >= NES_FX_MAX_SPRITES) return;
    if (sx < -16 || sx > 256 || sy < -16 || sy > 240) return;
    g_nes_fx_oam_x[g_nes_oam_slot]    = (uint8_t)sx;
    g_nes_fx_oam_y[g_nes_oam_slot]    = (uint8_t)sy;
    g_nes_fx_oam_tile[g_nes_oam_slot] = (uint8_t)(sprite_id + (uint16_t)(lod_level << 2));
    g_nes_fx_oam_attr[g_nes_oam_slot] = (uint8_t)((flags & 4u) ? 0x40u : 0x00u);
    g_nes_oam_slot++;
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
    g_nes_horizon_sx = cam_iso_x;
    g_nes_horizon_y  = cam_iso_y;
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    (void)a; (void)b; (void)c; (void)d; (void)count;
}

uint8_t *fx_hal_fb_get_buffer(void) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    return g_nes_wire_fb;
#else
    return (uint8_t *)0;
#endif
}
void fx_hal_fb_clear(uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_clear_fast(g_nes_wire_fb, FX_FB_WIDTH, FX_FB_HEIGHT, color);
#else
    (void)color;
#endif
}
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t xl, int16_t xr, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_hline_fast(g_nes_wire_fb, FX_FB_WIDTH, FX_FB_HEIGHT, y, xl, xr, color);
#else
    (void)y; (void)xl; (void)xr; (void)color;
#endif
}
void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_vline_tex_fast(g_nes_wire_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
#else
    (void)x; (void)y_top; (void)y_bot; (void)tex_col; (void)v; (void)v_step;
#endif
}
void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_line_fast(g_nes_wire_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)color;
#endif
}
void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_hal_fb_draw_line(x0, y0, x1, y1, color);
    fx_hal_fb_draw_line(x1, y1, x2, y2, color);
    fx_hal_fb_draw_line(x2, y2, x0, y0, color);
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)x2; (void)y2; (void)color;
#endif
}
void fx_hal_fb_present(void) {
    (void)g_nes_scroll_x;
    (void)g_nes_horizon_y;
    (void)g_nes_horizon_sx;
}
