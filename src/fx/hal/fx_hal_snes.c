/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_hal_snes.c - SNES (65c816) / PVSnesLib backend for src/fx/fx_hal.h.
 *
 * Hardware exploitation:
 *   - Scanline effects (OutRun / WorldRunner): HDMA table -> BG1HOFS ($210D)
 *   - Mode 7 / Affine ground: HW M7A..M7D ($211B..$211E) matrix LUT
 *   - Super Scaler / Isometric: OAM entries with LOD tile mapping
 *   - Hardware multiplier math: src/fx/arch/fx_65c816_math.asm ($4202/$4203)
 *   - Optional SuperFX 2 (GSU-2 @ 21.47 MHz) coprocessor via superfx.h
 */

#include "fx_fb_common.h"

#ifdef MACONDO_PVS
#include <snes.h>
#endif

#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
#include "../../ports/snes_native/src/superfx.h"
#endif

#define SNES_FX_MAX_LINES 224

/* HDMA format: [count=1, low_byte, high_byte] per scanline + terminator 0x00 */
static uint8_t  g_hdma_bg1hofs[SNES_FX_MAX_LINES * 3 + 1];
static uint8_t  g_hdma_m7a[SNES_FX_MAX_LINES * 3 + 1];
static uint8_t  g_hdma_m7b[SNES_FX_MAX_LINES * 3 + 1];
static uint8_t  g_hdma_m7c[SNES_FX_MAX_LINES * 3 + 1];
static uint8_t  g_hdma_m7d[SNES_FX_MAX_LINES * 3 + 1];
static uint8_t  g_snes_oam_slot = 0;
static FxVideoMode g_snes_mode = FX_VIDEO_SCANLINE;

#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
static uint8_t g_snes_fb[FX_FB_WIDTH * FX_FB_HEIGHT];
#endif

static void snes_pack_hdma_s16(uint8_t *dst, const int16_t *src, uint16_t count) {
    uint16_t i;
    uint16_t pos = 0;
    if (count > SNES_FX_MAX_LINES) count = SNES_FX_MAX_LINES;
    for (i = 0; i < count; ++i) {
        uint16_t v = (uint16_t)src[i];
        dst[pos++] = 1u;                 /* 1 scanline repeat */
        dst[pos++] = (uint8_t)(v & 0xFFu);
        dst[pos++] = (uint8_t)((v >> 8) & 0xFFu);
    }
    dst[pos] = 0u; /* HDMA end marker */
}

uint16_t fx_hal_caps(void) {
    uint16_t caps = (uint16_t)(FX_CAP_TILE_SPRITE | FX_CAP_SCANLINE_HDMA |
                               FX_CAP_LINE_SCROLL | FX_CAP_AFFINE_HW |
                               FX_CAP_DMA_PRESENT);
#if defined(FX_HAS_ASM_MUL88) || defined(FX_HAS_ASM_PROJECT_Z)
    caps |= FX_CAP_ASM_MATH;
#endif
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    caps |= FX_CAP_FRAMEBUFFER;
#endif
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    caps |= (uint16_t)(FX_CAP_COPROC | FX_CAP_ASM_RASTER);
#endif
    return caps;
}

void fx_hal_init(FxVideoMode mode) {
    g_snes_mode = mode;
    g_snes_oam_slot = 0;
    g_hdma_bg1hofs[0] = 0u;
    g_hdma_m7a[0] = g_hdma_m7b[0] = g_hdma_m7c[0] = g_hdma_m7d[0] = 0u;
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    maco_sfx_init();
#endif
#ifdef MACONDO_PVS
    if (mode == FX_VIDEO_SCANLINE || mode == FX_VIDEO_TILE_SPRITE) {
        setMode(BG_MODE1, 0);
    }
#endif
}

void fx_hal_begin_frame(void) {
    g_snes_oam_slot = 0;
}

void fx_hal_end_frame(void) {
#ifdef MACONDO_PVS
    WaitForVBlank();
#endif
}

void fx_hal_scanline_set_table(const int16_t *scroll_x, const uint8_t *tex_row, uint16_t count) {
    if (!scroll_x || count == 0) return;
    snes_pack_hdma_s16(g_hdma_bg1hofs, scroll_x, count);
#ifdef MACONDO_PVS
    REG_DMAP6 = 0x03;
    REG_BBAD6 = 0x0D;
    REG_A1T6LH = (u16)g_hdma_bg1hofs;
    REG_A1B6  = 0x7E;
    REG_HDMAEN |= (1u << 6);
#endif
    (void)tex_row;
    (void)g_snes_mode;
}

void fx_hal_horizon_set(int16_t horizon_y, int16_t scroll_x) {
#ifdef MACONDO_PVS
    bgSetScroll(1, (u16)scroll_x, (u16)horizon_y);
#else
    (void)horizon_y;
    (void)scroll_x;
#endif
}

void fx_hal_sprite_push_lod(int16_t sx, int16_t sy, uint16_t sprite_id,
                            uint8_t lod_level, uint8_t flags) {
#ifdef MACONDO_PVS
    if (g_snes_oam_slot < 128u) {
        u16 tile = (u16)(sprite_id + (uint16_t)lod_level * 4u);
        u8 hflip = (flags & 4u) ? 1u : 0u;
        oamSet(g_snes_oam_slot << 2, sx, sy, 2, hflip, 0, tile, 0);
        oamSetEx(g_snes_oam_slot << 2, (lod_level >= 2u) ? OBJ_LARGE : OBJ_SMALL, OBJ_SHOW);
        g_snes_oam_slot++;
    }
#else
    (void)sx; (void)sy; (void)sprite_id; (void)lod_level; (void)flags;
    if (g_snes_oam_slot < 128u) g_snes_oam_slot++;
#endif
}

void fx_hal_tilemap_draw_iso(int16_t cam_iso_x, int16_t cam_iso_y) {
#ifdef MACONDO_PVS
    bgSetScroll(0, (u16)cam_iso_x, (u16)cam_iso_y);
#else
    (void)cam_iso_x; (void)cam_iso_y;
#endif
}

void fx_hal_affine_set_lut(const fx16_t *a, const fx16_t *b,
                           const fx16_t *c, const fx16_t *d, uint16_t count) {
    if (!a || !b || !c || !d || count == 0) return;
    snes_pack_hdma_s16(g_hdma_m7a, a, count);
    snes_pack_hdma_s16(g_hdma_m7b, b, count);
    snes_pack_hdma_s16(g_hdma_m7c, c, count);
    snes_pack_hdma_s16(g_hdma_m7d, d, count);
#ifdef MACONDO_PVS
    REG_DMAP2 = 0x03; REG_BBAD2 = 0x1B; REG_A1T2LH = (u16)g_hdma_m7a; REG_A1B2 = 0x7E;
    REG_DMAP3 = 0x03; REG_BBAD3 = 0x1C; REG_A1T3LH = (u16)g_hdma_m7b; REG_A1B3 = 0x7E;
    REG_DMAP4 = 0x03; REG_BBAD4 = 0x1D; REG_A1T4LH = (u16)g_hdma_m7c; REG_A1B4 = 0x7E;
    REG_DMAP5 = 0x03; REG_BBAD5 = 0x1E; REG_A1T5LH = (u16)g_hdma_m7d; REG_A1B5 = 0x7E;
    REG_HDMAEN |= 0x3Cu;
#endif
}

uint8_t *fx_hal_fb_get_buffer(void) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    return g_snes_fb;
#else
    return (uint8_t *)0;
#endif
}

void fx_hal_fb_clear(uint8_t color) {
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    if (maco_sfx_available()) {
        uint16_t word = (uint16_t)(((uint16_t)color << 8) | color);
        maco_sfx_clear(word, 0x0400u, (uint16_t)((FX_FB_WIDTH * FX_FB_HEIGHT) >> 1));
        return;
    }
#endif
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_clear_fast(g_snes_fb, FX_FB_WIDTH, FX_FB_HEIGHT, color);
#else
    (void)color;
#endif
}

void fx_hal_fb_draw_hline_solid(int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_hline_fast(g_snes_fb, FX_FB_WIDTH, FX_FB_HEIGHT, y, x_left, x_right, color);
#else
    (void)y; (void)x_left; (void)x_right; (void)color;
#endif
}

void fx_hal_fb_draw_vline_tex(uint16_t x, int16_t y_top, int16_t y_bot,
                              const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    if (maco_sfx_available() && tex_col && y_bot >= y_top) {
        int16_t y = y_top;
        int16_t run_y;
        uint8_t run_c;
        if (y < 0) {
            v += v_step * (fx32_t)(-y);
            y = 0;
        }
        if (y_bot >= FX_FB_HEIGHT) y_bot = FX_FB_HEIGHT - 1;
        if (y > y_bot) return;
        run_y = y;
        run_c = tex_col[(uint16_t)(FX32_TO_INT(v)) & 63u];
        while (y <= y_bot) {
            uint8_t c = tex_col[(uint16_t)(FX32_TO_INT(v)) & 63u];
            if (c != run_c) {
                maco_sfx_draw_vline((int16_t)x, run_y, (uint16_t)(y - run_y), run_c);
                run_y = y;
                run_c = c;
            }
            v += v_step;
            ++y;
        }
        maco_sfx_draw_vline((int16_t)x, run_y, (uint16_t)(y - run_y), run_c);
        return;
    }
#endif
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_vline_tex_fast(g_snes_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x, y_top, y_bot, tex_col, v, v_step);
#else
    (void)x; (void)y_top; (void)y_bot; (void)tex_col; (void)v; (void)v_step;
#endif
}

void fx_hal_fb_draw_line(int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
#if (FX_FB_WIDTH > 0) && (FX_FB_HEIGHT > 0)
    fx_fb_line_fast(g_snes_fb, FX_FB_WIDTH, FX_FB_HEIGHT, x0, y0, x1, y1, color);
#else
    (void)x0; (void)y0; (void)x1; (void)y1; (void)color;
#endif
}

void fx_hal_fb_draw_triangle(int16_t x0, int16_t y0, int16_t x1, int16_t y1,
                             int16_t x2, int16_t y2, uint8_t color) {
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    if (maco_sfx_available()) {
        fx_fb_tri_fast(FX_FB_HEIGHT, x0, y0, x1, y1, x2, y2, color);
        return;
    }
#endif
    /* On stock SNES without Super FX, wireframe avoids WRAM fill stall */
    fx_hal_fb_draw_line(x0, y0, x1, y1, color);
    fx_hal_fb_draw_line(x1, y1, x2, y2, color);
    fx_hal_fb_draw_line(x2, y2, x0, y0, color);
}

void fx_hal_fb_present(void) {
#if defined(MACO_SNES_SUPERFX) && (MACO_SNES_SUPERFX != 0)
    if (maco_sfx_available()) {
        maco_sfx_present_vram(0x0400u, 0x0000u, (uint16_t)(FX_FB_WIDTH * FX_FB_HEIGHT));
        return;
    }
#endif
#ifdef MACONDO_PVS
    WaitForVBlank();
#endif
}
