/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_gba.c - Game Boy Advance (ARM7TDMI @ 16.78 MHz) FX backend.
 *
 * Hardware exploitation:
 *   - ARMv4T ASM math (mul, smull, LUT project_z) + 32-bit hline in .iwram
 *   - Mode 2 hardware affine matrix registers (REG_BG2PA..REG_BG2PD)
 *   - DMA3 burst framebuffer presentation (Mode 4 8bpp paletted VRAM 0x06000000)
 *   - Hardware OAM sprites with LOD tile selection
 */

#include "fx_fb_common.h"

#ifdef MACONDO_LIBTONC
#include <tonc.h>
#endif

#if defined(__GBA__) || defined(MACONDO_LIBTONC)
#  define FX_GBA_EWRAM __attribute__((section(".ewram")))
#else
#  define FX_GBA_EWRAM
#endif

static uint8_t  g_gba_fb_mem[FX_FB_WIDTH * FX_FB_HEIGHT] FX_ALIGN4 FX_GBA_EWRAM;
uint8_t        *g_fx_arm_fb = g_gba_fb_mem;
uint16_t        g_fx_arm_w  = FX_FB_WIDTH;
uint16_t        g_fx_arm_h  = FX_FB_HEIGHT;

#define GBA_FX_MAX_LINES 160
static int16_t  g_gba_hscroll[GBA_FX_MAX_LINES];
static uint16_t g_gba_hscroll_count = 0;
static uint8_t  g_gba_oam_slot = 0;
static int16_t  g_gba_horizon_y = FX_FB_HEIGHT / 2;
static int16_t  g_gba_horizon_sx = 0;

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_SCANLINE_IRQ |
                               FX_CAP_AFFINE_HW | FX_CAP_FRAMEBUFFER |
                               FX_CAP_DMA_PRESENT | FX_CAP_SPRITE_SCALE);
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_MUL1616) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if defined(FX_HAS_ASM_HLINE)
    caps |= FX_CAP_ASM_RASTER;
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    g_gba_oam_slot = 0;
    fx_hal_fb_clear(0);
#ifdef MACONDO_LIBTONC
    if (mode == FX_VIDEO_FRAMEBUFFER) {
        REG_DISPCNT = DCNT_MODE4 | DCNT_BG2; /* 240x160 8bpp paletted */
    } else if (mode == FX_VIDEO_SCANLINE) {
        REG_DISPCNT = DCNT_MODE2 | DCNT_BG2 | DCNT_OBJ | DCNT_OBJ_1D;
    } else {
        REG_DISPCNT = DCNT_MODE0 | DCNT_BG0 | DCNT_OBJ | DCNT_OBJ_1D;
    }
#else
    (void)mode;
#endif
}

void fx_hal_begin_frame(void) {
    g_gba_oam_slot = 0;
}

void fx_hal_end_frame(void) {
    fx_hal_fb_present();
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    uint16_t i;
    if (!scroll_x || count == 0) return;
    if (count > GBA_FX_MAX_LINES) count = GBA_FX_MAX_LINES;
    for (i = 0; i < count; ++i) {
        g_gba_hscroll[i] = scroll_x[i];
    }
    g_gba_hscroll_count = count;
#ifdef MACONDO_LIBTONC
    /* Seed line 0 offset; HBlank ISR / DMA0 streams g_gba_hscroll[1..count-1] */
    REG_BG2HOFS = (u16)g_gba_hscroll[0];
#else
    fx_fb_scanline_apply(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, scroll_x, tex_row, count);
#endif
    (void)tex_row;
    (void)g_gba_hscroll_count;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
    g_gba_horizon_y = horizon_y;
    g_gba_horizon_sx = scroll_x;
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
    if (g_gba_oam_slot >= 128u) return;
#ifdef MACONDO_LIBTONC
    {
        OBJ_ATTR *obj = &oam_mem[g_gba_oam_slot];
        u16 tile = (u16)(sprite_id + ((u16)lod_level << 2));
        u16 attr1_hflip = (flags & 4u) ? ATTR1_HFLIP : 0;
        u16 sz = (lod_level >= 2u) ? ATTR1_SIZE_32 : ATTR1_SIZE_16;
        obj_set_attr(obj, ATTR0_SQUARE, sz | attr1_hflip, ATTR2_ID(tile));
        obj_set_pos(obj, sx, sy);
    }
#else
    (void)sx; (void)sy; (void)sprite_id; (void)lod_level; (void)flags;
#endif
    g_gba_oam_slot++;
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
#ifdef MACONDO_LIBTONC
    REG_BG0HOFS = (u16)cam_iso_x;
    REG_BG0VOFS = (u16)cam_iso_y;
#else
    (void)cam_iso_x; (void)cam_iso_y;
#endif
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    if (!a || !b || !c || !d || count == 0) return;
#ifdef MACONDO_LIBTONC
    /* Load center-row affine matrix into BG2 PA..PD (Mode 2 HW transform) */
    {
        uint16_t mid = count >> 1;
        REG_BG2PA = (s16)a[mid];
        REG_BG2PB = (s16)b[mid];
        REG_BG2PC = (s16)c[mid];
        REG_BG2PD = (s16)d[mid];
    }
#else
    fx_fb_affine_floor_fast(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT,
                            g_gba_horizon_y, g_gba_horizon_sx, a, b, c, d, count);
#endif
}

uint8_t *fx_hal_fb_get_buffer(void) {
    return g_gba_fb_mem;
}

void fx_hal_fb_clear(uint8_t color) {
    fx_fb_clear_fast(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, color);
}

#ifndef FX_HAS_ASM_HLINE
void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    fx_fb_hline_fast(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
}
#endif

FX_IWRAM_CODE void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                                            const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    fx_fb_vline_tex_fast(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    fx_fb_line_fast(g_gba_fb_mem, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
    fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
}

void fx_hal_fb_present(void) {
#ifdef MACONDO_LIBTONC
    /* 32-bit DMA3 burst copy into Mode 4 VRAM (0x06000000) */
    dma3_cpy(vid_mem_front, g_gba_fb_mem, (FX_FB_WIDTH * FX_FB_HEIGHT));
    VBlankIntrWait();
#endif
}
