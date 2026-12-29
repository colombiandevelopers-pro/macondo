/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/*
 * fx_fb_common.h - Shared high-speed integer framebuffer rasterizer helpers.
 *
 * Used by Macondo FX backends to avoid duplicating clipping/rasterization
 * logic while preserving per-port ASM overrides for hot primitives.
 *
 * Key optimizations:
 *   - 64-bit / 32-bit word-aligned clear and horizontal span fills.
 *   - Division-free per-scanline flat-shaded triangle rasterizer using
 *     Q16.16 edge slope stepping (1 divide per edge instead of 2 per scanline).
 *   - Scanline affine floor DDA stepping (no per-pixel multiply).
 *   - Clipped textured vertical span with power-of-two 64-texel wrap.
 */

#ifndef MACONDO_FX_FB_COMMON_H
#define MACONDO_FX_FB_COMMON_H

#include "../fx_hal.h"

FX_INLINE void fx_fb_clear_fast(uint8_t *fb, uint16_t w, uint16_t h, uint8_t color) {
    uint32_t total = (uint32_t)w * (uint32_t)h;
    uint32_t i;
#if FX_HAS_INT64
    if (((uintptr_t)fb & 7u) == 0u && (total & 7u) == 0u) {
        uint64_t c8 = (uint64_t)color;
        uint64_t *dst64 = (uint64_t *)(void *)fb;
        uint32_t qwords = total >> 3;
        c8 |= c8 << 8;
        c8 |= c8 << 16;
        c8 |= c8 << 32;
        for (i = 0; i < qwords; ++i) dst64[i] = c8;
        return;
    }
#endif
    if ((total & 3u) == 0u) {
        uint32_t c4 = (uint32_t)color;
        uint32_t *dst32 = (uint32_t *)(void *)fb;
        uint32_t dwords = total >> 2;
        c4 |= c4 << 8;
        c4 |= c4 << 16;
        for (i = 0; i < dwords; ++i) dst32[i] = c4;
        return;
    }
    for (i = 0; i < total; ++i) fb[i] = color;
}

FX_INLINE void fx_fb_hline_fast(uint8_t *fb, uint16_t w, uint16_t h,
                                int16_t y, int16_t x_left, int16_t x_right, uint8_t color) {
    uint8_t *p;
    uint16_t len;
    if (y < 0 || y >= (int16_t)h) return;
    if (x_left > x_right) { int16_t t = x_left; x_left = x_right; x_right = t; }
    if (x_left < 0) x_left = 0;
    if (x_right >= (int16_t)w) x_right = (int16_t)(w - 1);
    if (x_left > x_right) return;

    p = &fb[(uint32_t)y * (uint32_t)w + (uint32_t)x_left];
    len = (uint16_t)(x_right - x_left + 1);

#if (FX_TARGET_TIER <= FX_TIER_1_32BIT)
    if (len >= 8u) {
        uint32_t c4 = (uint32_t)color;
        c4 |= c4 << 8;
        c4 |= c4 << 16;
        while (len > 0u && (((uintptr_t)p & 3u) != 0u)) {
            *p++ = color;
            --len;
        }
        while (len >= 4u) {
            *(uint32_t *)(void *)p = c4;
            p += 4;
            len = (uint16_t)(len - 4u);
        }
    }
#endif
    while (len--) {
        *p++ = color;
    }
}

FX_INLINE void fx_fb_vline_tex_fast(uint8_t *fb, uint16_t w, uint16_t h,
                                    uint16_t x, int16_t y_top, int16_t y_bot,
                                    const uint8_t *tex_col, fx32_t v, fx32_t v_step) {
    int16_t y;
    uint8_t *dst;
    if (x >= w || !tex_col) return;
    if (y_top < 0) {
        v += v_step * (fx32_t)(-y_top);
        y_top = 0;
    }
    if (y_bot >= (int16_t)h) y_bot = (int16_t)(h - 1);
    if (y_top > y_bot) return;
    dst = &fb[(uint32_t)y_top * (uint32_t)w + x];
    for (y = y_top; y <= y_bot; ++y) {
        *dst = tex_col[(uint16_t)(FX32_TO_INT(v)) & 63u];
        dst += w;
        v += v_step;
    }
}

FX_INLINE void fx_fb_line_fast(uint8_t *fb, uint16_t w, uint16_t h,
                               int16_t x0, int16_t y0, int16_t x1, int16_t y1, uint8_t color) {
    int16_t dx, sx, dy, sy, err;
    /* Fast paths for axis-aligned spans */
    if (y0 == y1) {
        fx_fb_hline_fast(fb, w, h, y0, x0, x1, color);
        return;
    }
    if (x0 == x1) {
        int16_t y;
        if (x0 < 0 || x0 >= (int16_t)w) return;
        if (y0 > y1) { int16_t t = y0; y0 = y1; y1 = t; }
        if (y0 < 0) y0 = 0;
        if (y1 >= (int16_t)h) y1 = (int16_t)(h - 1);
        for (y = y0; y <= y1; ++y) {
            fb[(uint32_t)y * (uint32_t)w + (uint32_t)x0] = color;
        }
        return;
    }
    dx = fx_abs16((int16_t)(x1 - x0));
    sx = (x0 < x1) ? 1 : -1;
    dy = (int16_t)(-fx_abs16((int16_t)(y1 - y0)));
    sy = (y0 < y1) ? 1 : -1;
    err = (int16_t)(dx + dy);
    for (;;) {
        if (x0 >= 0 && x0 < (int16_t)w && y0 >= 0 && y0 < (int16_t)h) {
            fb[(uint32_t)y0 * (uint32_t)w + (uint32_t)x0] = color;
        }
        if (x0 == x1 && y0 == y1) break;
        {
            int16_t e2 = (int16_t)(err << 1);
            if (e2 >= dy) { err = (int16_t)(err + dy); x0 = (int16_t)(x0 + sx); }
            if (e2 <= dx) { err = (int16_t)(err + dx); y0 = (int16_t)(y0 + sy); }
        }
    }
}

/*
 * Division-free per-scanline flat-shaded triangle rasterizer.
 * Routes every horizontal span through fx_hal_fb_draw_hline_solid() so
 * per-port ASM span fillers accelerate triangle fills automatically.
 */
FX_INLINE void fx_fb_tri_fast(int16_t h,
                              int16_t x0, int16_t y0,
                              int16_t x1, int16_t y1,
                              int16_t x2, int16_t y2,
                              uint8_t color) {
    int16_t t, y, y_start, y_end;
    int32_t dy02, dy01, dy12;
    fx32_t dx_long, dx_short, x_long, x_short;

    if (y0 > y1) { t = y0; y0 = y1; y1 = t; t = x0; x0 = x1; x1 = t; }
    if (y0 > y2) { t = y0; y0 = y2; y2 = t; t = x0; x0 = x2; x2 = t; }
    if (y1 > y2) { t = y1; y1 = y2; y2 = t; t = x1; x1 = x2; x2 = t; }

    dy02 = (int32_t)(y2 - y0);
    if (dy02 == 0) return;

    dx_long = ((int32_t)(x2 - x0) << 16) / dy02;
    x_long  = ((int32_t)x0 << 16) + 0x8000L;

    /* Upper half: y0 .. y1 - 1 */
    dy01 = (int32_t)(y1 - y0);
    if (dy01 > 0) {
        dx_short = ((int32_t)(x1 - x0) << 16) / dy01;
        x_short  = ((int32_t)x0 << 16) + 0x8000L;
        y_start = y0;
        y_end   = y1;
        if (y_start < 0) {
            int32_t skip = (int32_t)(-y_start);
            x_long  += dx_long  * skip;
            x_short += dx_short * skip;
            y_start = 0;
        }
        if (y_end > h) y_end = h;
        for (y = y_start; y < y_end; ++y) {
            fx_hal_fb_draw_hline_solid(y, (int16_t)(x_long >> 16), (int16_t)(x_short >> 16), color);
            x_long  += dx_long;
            x_short += dx_short;
        }
        /* Re-sync x_long if clipped past y1 */
        if (y1 < 0) {
            x_long = ((int32_t)x0 << 16) + 0x8000L + dx_long * dy01;
        }
    }

    /* Lower half: y1 .. y2 */
    dy12 = (int32_t)(y2 - y1);
    if (dy12 > 0) {
        dx_short = ((int32_t)(x2 - x1) << 16) / dy12;
        x_short  = ((int32_t)x1 << 16) + 0x8000L;
        y_start = y1;
        y_end   = (int16_t)(y2 < h ? y2 : (h - 1));
        if (y_start < 0) {
            int32_t skip = (int32_t)(-y_start);
            x_long  += dx_long  * skip;
            x_short += dx_short * skip;
            y_start = 0;
        }
        for (y = y_start; y <= y_end; ++y) {
            fx_hal_fb_draw_hline_solid(y, (int16_t)(x_long >> 16), (int16_t)(x_short >> 16), color);
            x_long  += dx_long;
            x_short += dx_short;
        }
    }
}

/* Scanline DDA affine checker floor (zero multiplies inside X loop) */
FX_INLINE void fx_fb_affine_floor_fast(uint8_t *fb, uint16_t w, uint16_t h,
                                       int16_t horizon_y, int16_t scroll_x,
                                       const fx16_t *a, const fx16_t *b,
                                       const fx16_t *c, const fx16_t *d,
                                       uint16_t count) {
    uint16_t y, x;
    int16_t half_w = (int16_t)(w >> 1);
    if (!a || !b || !c || !d) return;
    if (horizon_y < 0) horizon_y = 0;
    for (y = 0; y < count; ++y) {
        int16_t sy = (int16_t)(horizon_y + (int16_t)y);
        fx16_t ma, mb;
        int32_t u, v;
        uint8_t *row;
        if (sy >= (int16_t)h) break;
        ma = a[y];
        mb = b[y];
        u = ((int32_t)(-half_w) * (int32_t)ma) + ((int32_t)scroll_x << 8);
        v = ((int32_t)(-half_w) * (int32_t)mb) + ((int32_t)y << 10);
        row = &fb[(uint32_t)sy * (uint32_t)w];
        for (x = 0; x < w; ++x) {
            uint8_t tile = (uint8_t)((((u >> 11) ^ (v >> 11))) & 1);
            row[x] = tile ? 0x24u : 0x12u;
            u += ma;
            v += mb;
        }
    }
}

/* Shared lightweight sprite LOD queue for software / hybrid FB backends */
#ifndef FX_FB_MAX_SPRITES
#  define FX_FB_MAX_SPRITES 128
#endif

typedef struct {
    int16_t  sx, sy;
    uint16_t sprite_id;
    uint8_t  lod;
    uint8_t  flags;
} FxFbSpriteEntry;

typedef struct {
    FxFbSpriteEntry items[FX_FB_MAX_SPRITES];
    uint16_t        count;
    int16_t         iso_cam_x;
    int16_t         iso_cam_y;
    int16_t         horizon_y;
    int16_t         horizon_sx;
} FxFbSceneState;

FX_INLINE void fx_fb_state_begin(FxFbSceneState *st) {
    st->count = 0;
}

FX_INLINE void fx_fb_state_push_sprite(FxFbSceneState *st,
                                       int16_t sx, int16_t sy,
                                       uint16_t sprite_id,
                                       uint8_t lod_level, uint8_t flags) {
    if (st->count < FX_FB_MAX_SPRITES) {
        FxFbSpriteEntry *e = &st->items[st->count++];
        e->sx = sx;
        e->sy = sy;
        e->sprite_id = sprite_id;
        e->lod = lod_level;
        e->flags = flags;
    }
}

FX_INLINE void fx_fb_state_set_iso(FxFbSceneState *st,
                                   int16_t cam_iso_x, int16_t cam_iso_y) {
    st->iso_cam_x = cam_iso_x;
    st->iso_cam_y = cam_iso_y;
}

/* Render per-scanline H-scroll strips (OutRun / WorldRunner SW fallback) */
FX_INLINE void fx_fb_scanline_apply(uint8_t *fb, uint16_t w, uint16_t h,
                                    const int16_t *scroll_x,
                                    const uint8_t *tex_row,
                                    uint16_t count) {
    uint16_t y;
    if (!fb || !scroll_x || count == 0) return;
    if (count > h) count = h;
    for (y = 0; y < count; ++y) {
        int16_t sx = scroll_x[y];
        uint8_t base = tex_row ? tex_row[y] : (uint8_t)(y & 15u);
        uint8_t stripe = (uint8_t)(base ^ (uint8_t)((sx >> 3) & 1));
        int16_t shift = (int16_t)(sx % (int16_t)w);
        int16_t split;
        if (shift < 0) shift = (int16_t)(shift + (int16_t)w);
        split = (int16_t)(w - (uint16_t)shift);
        if (split <= 0 || split >= (int16_t)w) {
            fx_fb_hline_fast(fb, w, h, (int16_t)y, 0, (int16_t)(w - 1), base);
        } else {
            fx_fb_hline_fast(fb, w, h, (int16_t)y, 0, (int16_t)(split - 1), base);
            fx_fb_hline_fast(fb, w, h, (int16_t)y, split, (int16_t)(w - 1), stripe);
        }
    }
}

#endif /* MACONDO_FX_FB_COMMON_H */
