/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_md.c - Motorola 68000 backend (Mega Drive/Genesis, Neo Geo, Neo Geo CD,
 *               Sega CD, Amiga, CD32, Atari ST, Sharp X68000).
 *
 * Hardware exploitation:
 *   - Per-line H-Scroll table packed for VDP VRAM DMA (OutRun / WorldRunner)
 *   - SAT / sprite table submission with LOD mapping (Super Scaler / Iso)
 *   - 68000 ASM math (muls.w, shift-split Q16.16, LUT project_z)
 *   - 68000 ASM 4-pixel longword hline fill (fx_68k_math.s)
 *   - Chunky-to-Tile 4bpp converter (fx_md_c2t_row_asm) for software FB -> VDP DMA
 */

#include "fx_fb_common.h"

#ifdef MACONDO_SGDK_FX
#include <genesis.h>
#endif

#define MD_FX_MAX_LINES 224
#define MD_FX_MAX_SPRITES 80

static uint8_t  g_md_fb_mem[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN4;
uint8_t        *g_fx_68k_fb = g_md_fb_mem;
uint16_t        g_fx_68k_w  = FX_FB_WIDTH;
uint16_t        g_fx_68k_h  = FX_FB_HEIGHT;

/* VDP H-Scroll buffer (224 lines) and Chunky-to-Tile staging buffer */
static int16_t  g_md_hscroll[MD_FX_MAX_LINES];
static uint32_t g_md_tile_buf[(FX_FB_WIDTH * FX_FB_HEIGHT) / 8u];
static uint8_t  g_md_sat_slot = 0;
static int16_t  g_md_horizon_y = FX_FB_HEIGHT / 2;
static int16_t  g_md_horizon_sx = 0;

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_LINE_SCROLL |
                               FX_CAP_FRAMEBUFFER | FX_CAP_DMA_PRESENT |
                               FX_CAP_CHUNK2TILE);
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_MUL1616) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if defined(FX_HAS_ASM_HLINE)
    caps |= FX_CAP_ASM_RASTER;
#endif
#if defined(MACONDO_NEOGEO) || defined(MACONDO_X68000)
    caps |= FX_CAP_SPRITE_SCALE;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    (void)mode;
    g_md_sat_slot = 0;
    fx_hal_fb_clear(0);
}

void fx_hal_begin_frame(void) {
    g_md_sat_slot = 0;
}

void fx_hal_end_frame(void) {
#ifdef MACONDO_SGDK_FX
    SYS_doVBlankProcess();
#endif
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    uint16_t i;
    if (!scroll_x || count == 0) return;
    if (count > MD_FX_MAX_LINES) count = MD_FX_MAX_LINES;
    for (i = 0; i < count; ++i) {
        g_md_hscroll[i] = scroll_x[i];
    }
#ifdef MACONDO_SGDK_FX
    VDP_setHorizontalScrollLine(BG_A, 0, g_md_hscroll, count, DMA);
#endif
    (void)tex_row;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_md_horizon_y = horizon_y;
    g_md_horizon_sx = scroll_x;
#ifdef MACONDO_SGDK_FX
    VDP_setHorizontalScroll(BG_B, scroll_x);
    VDP_setVerticalScroll(BG_B, horizon_y);
#endif
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    if (g_md_sat_slot >= MD_FX_MAX_SPRITES) return;
#ifdef MACONDO_SGDK_FX
    {
        u16 tile = (u16)(sprite_id + ((u16)lod_level << 2));
        u16 attr = TILE_ATTR_FULL(PAL0, 0, 0, (flags & 4u) ? 1 : 0, tile);
        VDP_setSpriteFull(g_md_sat_slot, sx, sy,
                          (lod_level >= 2u) ? SPRITE_SIZE(4, 4) : SPRITE_SIZE(2, 2),
                          attr, g_md_sat_slot + 1u);
    }
#else
    (void)sx; (void)sy; (void)sprite_id; (void)lod_level; (void)flags;
#endif
    g_md_sat_slot++;
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
#ifdef MACONDO_SGDK_FX
    VDP_setHorizontalScroll(BG_A, -cam_iso_x);
    VDP_setVerticalScroll(BG_A, cam_iso_y);
#else
    (void)cam_iso_x; (void)cam_iso_y;
#endif
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    fx_fb_affine_floor_fast(g_md_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_md_horizon_y, g_md_horizon_sx, a, b, c, d, count);
}

uint8_t *fx_hal_fb_get_buffer(void) {
    return g_md_fb_mem;
}

void fx_hal_fb_clear(uint8_t color) {
    fx_fb_clear_fast(g_md_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, color);
}

#ifndef FX_HAS_ASM_HLINE
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    fx_fb_hline_fast(g_md_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
}
#endif

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_md_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_md_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

/* Convert linear 8bpp chunky buffer to 4bpp Mega Drive tile rows (8x8 column-major) */
void fx_hal_fb_present(void) {
    uint16_t tx, ty, r;
    uint16_t tiles_x = (uint16_t)(FX_FB_WIDTH >> 3);
    uint16_t tiles_y = (uint16_t)(FX_FB_HEIGHT >> 3);
    uint32_t *dst = g_md_tile_buf;

    for (tx = 0; tx < tiles_x; ++tx) {
        for (ty = 0; ty < tiles_y; ++ty) {
            for (r = 0; r < 8u; ++r) {
                const uint8_t *src = &g_md_fb_mem[((uint32_t)(ty * 8u + r) * FX_FB_WIDTH) + (tx * 8u)];
#ifdef FX_HAS_ASM_MD_C2T
                fx_md_c2t_row_asm(src, dst++);
#else
                uint32_t p =
                    (((uint32_t)(src[0] & 0x0Fu)) << 28) |
                    (((uint32_t)(src[1] & 0x0Fu)) << 24) |
                    (((uint32_t)(src[2] & 0x0Fu)) << 20) |
                    (((uint32_t)(src[3] & 0x0Fu)) << 16) |
                    (((uint32_t)(src[4] & 0x0Fu)) << 12) |
                    (((uint32_t)(src[5] & 0x0Fu)) << 8)  |
                    (((uint32_t)(src[6] & 0x0Fu)) << 4)  |
                    ((uint32_t)(src[7] & 0x0Fu));
                *dst++ = p;
#endif
            }
        }
    }
#ifdef MACONDO_SGDK_FX
    VDP_loadTileData(g_md_tile_buf, 1, (u16)(tiles_x * tiles_y), DMA);
#endif
}
