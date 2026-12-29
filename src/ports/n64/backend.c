/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 Colombian Developers. GPL-2.0. */
#include <libdragon.h>
#include <math.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#include "game_console_font.h"

static surface_t* frame;
uint8_t maco_n64_mode7_active;
static uint8_t n64_rdpq_ready;
static uint8_t n64_rdpq_frame_open;
static uint8_t n64_font_ready;
static uint8_t n64_font_texels[128 * 48 / 2] __attribute__((aligned(16)));
static surface_t n64_font_surf;
#define N64_FLUSH_CACHE_MAX 64
static const void* n64_flushed_ptrs[N64_FLUSH_CACHE_MAX];
static uint8_t n64_flushed_count;

static void n64_ensure_rdpq(void) {
    if (!n64_rdpq_ready) {
        rdpq_init();
        n64_rdpq_ready = 1;
    }
    if (!n64_font_ready) {
        /* Pack ASCII 32..127 (16x6 grid of 8x8 glyphs = 128x48 FMT_IA4 = 3072 B, fits TMEM). */
        for (int row = 0; row < 48; row++) {
            int gr = row >> 3;
            int py = row & 7;
            for (int col = 0; col < 128; col += 2) {
                int gc0 = col >> 3;
                int ch0 = 32 + gr * 16 + gc0;
                uint8_t bits0 = (ch0 < 128) ? console_font[ch0][py] : 0;
                uint8_t px0 = (bits0 & (0x80u >> (col & 7))) ? 0xFu : 0x0u;
                uint8_t px1 = (bits0 & (0x80u >> ((col + 1) & 7))) ? 0xFu : 0x0u;
                n64_font_texels[row * 64 + (col >> 1)] = (uint8_t)((px0 << 4) | px1);
            }
        }
        data_cache_hit_writeback(n64_font_texels, sizeof(n64_font_texels));
        n64_font_surf = surface_make(n64_font_texels, FMT_IA4, 128, 48, 64);
        n64_font_ready = 1;
    }
}

static void n64_ensure_flushed(const ConsoleImage* img) {
    if (!img || !img->pixels) return;
    for (uint8_t i = 0; i < n64_flushed_count; i++) {
        if (n64_flushed_ptrs[i] == img->pixels) return;
    }
    data_cache_hit_writeback(img->pixels,
                             (unsigned long)img->width * (unsigned long)img->height * 2ul);
    if (n64_flushed_count < N64_FLUSH_CACHE_MAX) {
        n64_flushed_ptrs[n64_flushed_count++] = img->pixels;
    }
}

/* RDP DMA requires 8-byte-aligned texture base pointers AND 8-byte-aligned row strides.
 * Cache one persistent aligned copy per unaligned sprite (e.g. 9x9 dots, 18x22 boxes)
 * so async RSPQ commands never race on a reused staging buffer. */
typedef struct {
    const void* src_px;
    void* aligned_px;
    uint16_t w, h, stride_px;
} N64AlignedTex;
#define N64_ALIGNED_MAX 32
static N64AlignedTex n64_aligned_cache[N64_ALIGNED_MAX];
static uint8_t n64_aligned_count;

static surface_t n64_get_aligned_surface(const ConsoleImage* img) {
    int w = (int)img->width;
    int h = (int)img->height;
    int raw_stride = w * 2;
    if ((((uintptr_t)img->pixels) & 7u) == 0 && (raw_stride & 7) == 0) {
        n64_ensure_flushed(img);
        return surface_make((void*)img->pixels, FMT_RGBA16, w, h, raw_stride);
    }
    for (uint8_t i = 0; i < n64_aligned_count; i++) {
        if (n64_aligned_cache[i].src_px == img->pixels) {
            return surface_make(n64_aligned_cache[i].aligned_px, FMT_RGBA16,
                                w, h, (int)n64_aligned_cache[i].stride_px * 2);
        }
    }
    int aligned_stride = (raw_stride + 7) & ~7;
    size_t bytes = (size_t)aligned_stride * (size_t)h;
    uint8_t* buf = (uint8_t*)malloc_uncached_aligned(8, bytes);
    if (!buf) {
        n64_ensure_flushed(img);
        return surface_make((void*)img->pixels, FMT_RGBA16, w, h, raw_stride);
    }
    memset(buf, 0, bytes);
    const uint8_t* sp = (const uint8_t*)img->pixels;
    for (int y = 0; y < h; y++) {
        memcpy(buf + (size_t)y * (size_t)aligned_stride,
               sp + (size_t)y * (size_t)raw_stride, (size_t)raw_stride);
    }
    if (n64_aligned_count < N64_ALIGNED_MAX) {
        n64_aligned_cache[n64_aligned_count].src_px = img->pixels;
        n64_aligned_cache[n64_aligned_count].aligned_px = buf;
        n64_aligned_cache[n64_aligned_count].w = (uint16_t)w;
        n64_aligned_cache[n64_aligned_count].h = (uint16_t)h;
        n64_aligned_cache[n64_aligned_count].stride_px = (uint16_t)(aligned_stride >> 1);
        n64_aligned_count++;
    }
    return surface_make(buf, FMT_RGBA16, w, h, aligned_stride);
}

static void n64_draw_sky_rdpq(const ConsoleImage* sky_img, int horizon, int sky_scroll) {
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int sw = (int)sky_img->width;
        int sh = (int)sky_img->height;
        int base_tx = sky_scroll % sw;
        if (base_tx < 0) base_tx += sw;
        surface_t sky_surf = n64_get_aligned_surface(sky_img);
        rdpq_set_scissor(0, 0, 320, horizon);
        rdpq_set_mode_standard();
        rdpq_mode_combiner(RDPQ_COMBINER_TEX);
        rdpq_mode_persp(false);
        rdpq_mode_filter(FILTER_POINT);
        /* Upload 64x32-aligned chunks from sky_surf and blit via TRIFMT_TEX quads. */
        int dst_x = 0;
        while (dst_x < 320) {
            int sx0 = (base_tx + dst_x) % sw;
            int tx0 = sx0 & ~63;
            int tx1 = tx0 + 64;
            if (tx1 > sw) tx1 = sw;
            int chunk_w = tx1 - sx0;
            if (dst_x + chunk_w > 320) chunk_w = 320 - dst_x;
            for (int sy0 = 0; sy0 < sh; sy0 += 32) {
                int s_h = (sy0 + 32 <= sh) ? 32 : (sh - sy0);
                int dy0 = (sy0 * horizon) / sh;
                int dy1 = ((sy0 + s_h) * horizon) / sh;
                if (dy1 <= dy0) dy1 = dy0 + 1;
                rdpq_tex_upload_sub(TILE0, &sky_surf, NULL, tx0, sy0, tx1, sy0 + s_h);
                float v[4][5] = {
                    { (float)dst_x,           (float)dy0, (float)sx0,             (float)sy0,          1.0f },
                    { (float)(dst_x+chunk_w), (float)dy0, (float)(sx0 + chunk_w), (float)sy0,          1.0f },
                    { (float)(dst_x+chunk_w), (float)dy1, (float)(sx0 + chunk_w), (float)(sy0 + s_h),  1.0f },
                    { (float)dst_x,           (float)dy1, (float)sx0,             (float)(sy0 + s_h),  1.0f },
                };
                rdpq_triangle(&TRIFMT_TEX, v[0], v[1], v[2]);
                rdpq_triangle(&TRIFMT_TEX, v[0], v[2], v[3]);
            }
            dst_x += chunk_w;
        }
    } else {
        rdpq_set_scissor(0, 0, 320, horizon);
        rdpq_set_mode_fill(RGBA32(132, 196, 255, 255));
        rdpq_fill_rectangle(0, 0, 320, horizon);
    }
}

/* Begin a fully hardware-accelerated N64 RDP Mode 7 frame.
 * Keeps RDP attached across floor, sprites, and HUD text so the CPU never
 * stalls on rdpq_detach_wait() and never invalidates/writes back framebuffer cache. */
void n64_mode7_rdpq_begin(const ConsoleImage* floor_img, const ConsoleImage* sky_img,
                          int16_t cam_x, int16_t cam_y, int16_t cam_a,
                          int16_t zoom, int16_t sky_scroll, int16_t horizon_y) {
    if (!frame || !frame->buffer || !floor_img || !floor_img->pixels) return;
    n64_ensure_rdpq();

    int horizon = horizon_y > 0 ? (int)horizon_y : 84;
    if (horizon < 16) horizon = 16;
    if (horizon > 224) horizon = 224;

    n64_ensure_flushed(floor_img);

    rdpq_attach(frame, NULL);
    n64_rdpq_frame_open = 1;

    /* 1. Sky rendered by RDP (zero CPU writeback). */
    n64_draw_sky_rdpq(sky_img, horizon, (int)sky_scroll);

    /* 2. Ground grass backdrop via fast RDP fill mode. */
    rdpq_set_scissor(0, horizon, 320, 240);
    rdpq_set_mode_fill(RGBA32(30, 152, 52, 255));
    rdpq_fill_rectangle(0, horizon, 320, 240);

    /* 3. Perspective-corrected Mode 7 floor in 64x32 RGBA16 tiles (full 4 KiB TMEM). */
    rdpq_set_mode_standard();
    rdpq_mode_combiner(RDPQ_COMBINER_TEX);
    rdpq_mode_persp(true);
    rdpq_mode_filter(FILTER_POINT);

    surface_t floor_surf = n64_get_aligned_surface(floor_img);

    float rad = (float)cam_a * 0.0174532925f;
    float fx = cosf(rad);
    float fy = sinf(rad);
    float rx = -fy;
    float ry = fx;
    float scale_pct = zoom > 0 ? (float)zoom : 100.0f;
    if (scale_pct < 30.0f) scale_pct = 30.0f;
    if (scale_pct > 400.0f) scale_pct = 400.0f;
    float proj = 4200.0f * (100.0f / scale_pct);
    float near_d = proj / (240.0f - (float)horizon + 2.0f);
    if (near_d < 4.0f) near_d = 4.0f;
    float far_d = proj * 1.4f;
    if (far_d > 1600.0f) far_d = 1600.0f;
    float fcx = (float)cam_x;
    float fcy = (float)cam_y;
    float h_base = (float)(horizon - 1);

    const int fw = (int)floor_img->width;
    const int fh = (int)floor_img->height;
    /* Use 64x32 RGBA16 tiles (exact 4 KiB TMEM) for 2x fewer uploads & triangles. */
    const int tile_w = 64;
    const int tile_h = 32;

    for (int ty = 0; ty < fh; ty += tile_h) {
        int th = (ty + tile_h <= fh) ? tile_h : (fh - ty);
        float wy0 = (float)ty;
        float wy1 = (float)(ty + th);
        for (int tx = 0; tx < fw; tx += tile_w) {
            int tw = (tx + tile_w <= fw) ? tile_w : (fw - tx);
            float wx0 = (float)tx;
            float wx1 = (float)(tx + tw);

            /* Corner vectors in camera space: (depth, side, s, t). */
            float in_v[4][4];
            float wxs[4] = { wx0, wx1, wx1, wx0 };
            float wys[4] = { wy0, wy0, wy1, wy1 };
            int any_front = 0, any_near_far = 0, all_left = 1, all_right = 1;
            for (int k = 0; k < 4; k++) {
                float dx = wxs[k] - fcx;
                float dy = wys[k] - fcy;
                float d = dx * fx + dy * fy;
                float s = dx * rx + dy * ry;
                in_v[k][0] = d;
                in_v[k][1] = s;
                in_v[k][2] = wxs[k];
                in_v[k][3] = wys[k];
                if (d >= near_d) any_front = 1;
                if (d <= far_d) any_near_far = 1;
                float bound = (d > 0.0f ? d : 0.0f) * 1.15f + 16.0f;
                if (s >= -bound) all_left = 0;
                if (s <= bound) all_right = 0;
            }
            if (!any_front || !any_near_far || all_left || all_right) continue;

            /* Sutherland-Hodgman clip against near plane depth >= near_d. */
            float clipped[6][4];
            int n = 0;
            for (int k = 0; k < 4; k++) {
                const float* a = in_v[k];
                const float* b = in_v[(k + 1) & 3];
                int a_in = (a[0] >= near_d);
                int b_in = (b[0] >= near_d);
                if (a_in) {
                    clipped[n][0] = a[0]; clipped[n][1] = a[1];
                    clipped[n][2] = a[2]; clipped[n][3] = a[3];
                    n++;
                }
                if (a_in != b_in) {
                    float t = (near_d - a[0]) / (b[0] - a[0]);
                    clipped[n][0] = near_d;
                    clipped[n][1] = a[1] + (b[1] - a[1]) * t;
                    clipped[n][2] = a[2] + (b[2] - a[2]) * t;
                    clipped[n][3] = a[3] + (b[3] - a[3]) * t;
                    n++;
                }
            }
            if (n < 3) continue;

            /* Upload 64x32 RGBA16 chunk (4 KiB = full TMEM) and draw hardware tris. */
            rdpq_tex_upload_sub(TILE0, &floor_surf, NULL, tx, ty, tx + tw, ty + th);
            float verts[6][5];
            for (int k = 0; k < n; k++) {
                float d = clipped[k][0];
                float inv_d = 1.0f / d;
                verts[k][0] = 160.0f + clipped[k][1] * 160.0f * inv_d;
                verts[k][1] = h_base + proj * inv_d;
                verts[k][2] = clipped[k][2];
                verts[k][3] = clipped[k][3];
                verts[k][4] = near_d * inv_d; /* normalized INV_W in (0, 1] */
            }
            for (int k = 1; k + 1 < n; k++) {
                rdpq_triangle(&TRIFMT_TEX, verts[0], verts[k], verts[k + 1]);
            }
        }
    }

    /* Restore full-screen scissor for subsequent sprites and HUD text. */
    rdpq_set_scissor(0, 0, 320, 240);
    rdpq_mode_persp(false);
}

bool n64_mode7_rdpq_is_open(void) { return n64_rdpq_frame_open != 0; }

/* Draw a sprite/image (scaled, flipped, rotated, and/or translucent) via RDP. */
void n64_mode7_rdpq_sprite(const ConsoleImage* img, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx_pct, int16_t sy_pct,
                           int16_t angle_deg, uint8_t alpha) {
    if (!n64_rdpq_frame_open || !img || !img->pixels || !img->width || !img->height || alpha == 0)
        return;
    /* Diagnostic check: validate RDP tile & rect bounds */
    int w = (int)img->width;
    int h = (int)img->height;
    int sxp = sx_pct ? (int)sx_pct : 100;
    int syp = sy_pct ? (int)sy_pct : 100;
    if (sxp < 0) { flip ^= 1u; sxp = -sxp; }
    if (syp < 0) { flip ^= 2u; syp = -syp; }

    float fw = (float)w * (float)sxp * 0.01f;
    float fh = (float)h * (float)syp * 0.01f;
    if (fw < 1.0f || fh < 1.0f) return;

    rdpq_set_mode_standard();
    rdpq_mode_combiner(RDPQ_COMBINER_TEX);
    rdpq_mode_persp(false);
    rdpq_mode_filter(FILTER_POINT);
    rdpq_mode_alphacompare(1);
    if (alpha < 255) {
        rdpq_set_fog_color(RGBA32(0, 0, 0, alpha));
        rdpq_mode_blender(RDPQ_BLENDER_MULTIPLY_CONST);
    }

    surface_t surf = n64_get_aligned_surface(img);

    /* Fast path: unrotated rectangle (handles HUD, minimap, title, karts, flip, scale). */
    if (angle_deg == 0) {
        float x0 = (float)cx - fw * 0.5f;
        float y0 = (float)cy - fh * 0.5f;
        float scale_x = fw / (float)w;
        float scale_y = fh / (float)h;
        for (int ty = 0; ty < h; ty += 32) {
            int th = (ty + 32 <= h) ? 32 : (h - ty);
            int sy_top = (flip & 2u) ? (h - ty - th) : ty;
            int dy0 = (int)(y0 + (float)sy_top * scale_y + 0.5f);
            int dy1 = (int)(y0 + (float)(sy_top + th) * scale_y + 0.5f);
            if (dy1 <= 0 || dy0 >= 240) continue;
            if (dy1 <= dy0) dy1 = dy0 + 1;
            for (int tx = 0; tx < w; tx += 64) {
                int tw = (tx + 64 <= w) ? 64 : (w - tx);
                /* TMEM row stride is rounded up to 8 bytes (4 RGBA16 pixels). */
                int row_bytes = (tw * 2 + 7) & ~7;
                int max_h = 4096 / row_bytes;
                int st = th > max_h ? max_h : th;
                int sx_left = (flip & 1u) ? (w - tx - tw) : tx;
                int dx0 = (int)(x0 + (float)sx_left * scale_x + 0.5f);
                int dx1 = (int)(x0 + (float)(sx_left + tw) * scale_x + 0.5f);
                if (dx1 <= 0 || dx0 >= 320) continue;
                if (dx1 <= dx0) dx1 = dx0 + 1;
                if (st < th) {
                    /* Extremely unlikely (tw<=64 guarantees row_bytes<=128 -> max_h>=32). */
                    for (int sub = 0; sub < th; sub += max_h) {
                        int sh = (sub + max_h <= th) ? max_h : (th - sub);
                        int sy2 = (flip & 2u) ? (h - (ty + sub) - sh) : (ty + sub);
                        int sdy0 = (int)(y0 + (float)sy2 * scale_y + 0.5f);
                        int sdy1 = (int)(y0 + (float)(sy2 + sh) * scale_y + 0.5f);
                        if (sdy1 <= sdy0) sdy1 = sdy0 + 1;
                        rdpq_tex_upload_sub(TILE0, &surf, NULL, tx, ty + sub, tx + tw, ty + sub + sh);
                        rdpq_texture_rectangle_scaled(TILE0, dx0, sdy0, dx1, sdy1,
                                                      (flip & 1u) ? (tx + tw) : tx,
                                                      (flip & 2u) ? (ty + sub + sh) : (ty + sub),
                                                      (flip & 1u) ? tx : (tx + tw),
                                                      (flip & 2u) ? (ty + sub) : (ty + sub + sh));
                    }
                } else {
                    rdpq_tex_upload_sub(TILE0, &surf, NULL, tx, ty, tx + tw, ty + th);
                    rdpq_texture_rectangle_scaled(TILE0, dx0, dy0, dx1, dy1,
                                                  (flip & 1u) ? (tx + tw) : tx,
                                                  (flip & 2u) ? (ty + th) : ty,
                                                  (flip & 1u) ? tx : (tx + tw),
                                                  (flip & 2u) ? ty : (ty + th));
                }
            }
        }
        return;
    }

    /* Rotated/scaled/flipped path using 2 RDP triangles per TMEM chunk. */
    float rad = (float)angle_deg * 0.0174532925f;
    float cs = cosf(rad);
    float sn = sinf(rad);
    float scale_x = fw / (float)w;
    float scale_y = fh / (float)h;
    float half_w = (float)w * 0.5f;
    float half_h = (float)h * 0.5f;
    float fcx = (float)cx;
    float fcy = (float)cy;

    for (int ty = 0; ty < h; ty += 32) {
        int th = (ty + 32 <= h) ? 32 : (h - ty);
        for (int tx = 0; tx < w; tx += 64) {
            int tw = (tx + 64 <= w) ? 64 : (w - tx);
            rdpq_tex_upload_sub(TILE0, &surf, NULL, tx, ty, tx + tw, ty + th);
            float lx0 = ((float)tx - half_w) * scale_x;
            float lx1 = ((float)(tx + tw) - half_w) * scale_x;
            float ly0 = ((float)ty - half_h) * scale_y;
            float ly1 = ((float)(ty + th) - half_h) * scale_y;
            float u0 = (flip & 1u) ? (float)(tx + tw) : (float)tx;
            float u1 = (flip & 1u) ? (float)tx : (float)(tx + tw);
            float v0 = (flip & 2u) ? (float)(ty + th) : (float)ty;
            float v1 = (flip & 2u) ? (float)ty : (float)(ty + th);
            float v[4][5] = {
                { fcx + lx0 * cs - ly0 * sn, fcy + lx0 * sn + ly0 * cs, u0, v0, 1.0f },
                { fcx + lx1 * cs - ly0 * sn, fcy + lx1 * sn + ly0 * cs, u1, v0, 1.0f },
                { fcx + lx1 * cs - ly1 * sn, fcy + lx1 * sn + ly1 * cs, u1, v1, 1.0f },
                { fcx + lx0 * cs - ly1 * sn, fcy + lx0 * sn + ly1 * cs, u0, v1, 1.0f },
            };
            rdpq_triangle(&TRIFMT_TEX, v[0], v[1], v[2]);
            rdpq_triangle(&TRIFMT_TEX, v[0], v[2], v[3]);
        }
    }
}

void n64_mode7_rdpq_text(const char* s, int16_t x, int16_t y) {
    if (!n64_rdpq_frame_open || !s || !*s || y <= -8 || y >= 240) return;
    rdpq_set_mode_standard();
    rdpq_mode_combiner(RDPQ_COMBINER_TEX);
    rdpq_mode_persp(false);
    rdpq_mode_filter(FILTER_POINT);
    rdpq_mode_alphacompare(1);
    rdpq_tex_upload(TILE0, &n64_font_surf, NULL);
    while (*s && x < 320) {
        unsigned ch = (unsigned char)*s++;
        if (ch >= 32 && ch < 128 && x > -8) {
            int idx = (int)(ch - 32);
            int s0 = (idx & 15) << 3;
            int t0 = (idx >> 4) << 3;
            rdpq_texture_rectangle(TILE0, x, y, x + 8, y + 8, s0, t0);
        }
        x = (int16_t)(x + 8);
    }
}
static void audio_fill(short* buffer, size_t frames) { console_audio_mix(buffer, frames, 32000); }
bool console_audio_platform_init(void) {
    audio_init(32000, 4);
    audio_set_buffer_callback(audio_fill);
    audio_write_silence(); /* kick the initial AI DMA; callbacks need that first IRQ */
    return true;
}
void console_audio_platform_shutdown(void) { audio_set_buffer_callback(NULL); audio_close(); }
void console_audio_platform_pump(void) {} /* AI interrupt fills buffers, even during slow frames. */
void console_video_init(void) {
    /* Triple buffering prevents dropping from 60 to 30/20 FPS on slight frame spikes. */
    display_init(RESOLUTION_320x240, DEPTH_16_BPP, 3, GAMMA_NONE, FILTERS_RESAMPLE);
    joypad_init();
}
void console_video_shutdown(void) { display_close(); }
void console_video_begin(void) {
    frame = display_get();
    /* Mode 7 overwrites every pixel of the 320x240 canvas, so skip clearing. */
    if (!maco_n64_mode7_active)
        graphics_fill_screen(frame, graphics_make_color(0, 0, 0, 255));
}
typedef struct {
    const ConsoleImage* img;
    int16_t cx, cy, sx, sy, angle;
    uint8_t flip, alpha;
} N64HwSpr;
#define N64_HW_SPR_CAP 32
static N64HwSpr n64_hw_spr[N64_HW_SPR_CAP];
static uint8_t n64_hw_spr_count;

void console_hw_begin_sprites(void) { n64_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage* image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!image || !image->pixels || !image->width || !image->height) return 0;
    if (n64_rdpq_frame_open) {
        n64_mode7_rdpq_sprite(image, cx, cy, flip, sx, sy, angle, alpha);
        return 1;
    }
    if (n64_hw_spr_count >= N64_HW_SPR_CAP) return 0;
    N64HwSpr* sp = &n64_hw_spr[n64_hw_spr_count++];
    sp->img = image; sp->cx = cx; sp->cy = cy;
    sp->sx = sx ? sx : 100; sp->sy = sy ? sy : 100;
    sp->angle = angle; sp->flip = flip; sp->alpha = alpha;
    return 1;
}
void console_hw_end_sprites(void) {}

void console_video_present(void) {
    if (n64_rdpq_frame_open) {
        rdpq_detach_show();
        n64_rdpq_frame_open = 0;
        n64_hw_spr_count = 0;
        frame = NULL;
        return;
    }
    if (frame && frame->buffer) {
        void* cached = CachedAddr(frame->buffer);
        data_cache_hit_writeback(cached, (unsigned long)frame->stride * (unsigned long)frame->height);
    }
    if (n64_hw_spr_count && frame && frame->buffer) {
        n64_ensure_rdpq();
        rdpq_attach(frame, NULL);
        n64_rdpq_frame_open = 1;
        for (uint8_t i = 0; i < n64_hw_spr_count; i++) {
            const N64HwSpr* sp = &n64_hw_spr[i];
            n64_mode7_rdpq_sprite(sp->img, sp->cx, sp->cy, sp->flip,
                                  sp->sx, sp->sy, sp->angle, sp->alpha);
        }
        rdpq_detach_show();
        n64_rdpq_frame_open = 0;
        n64_hw_spr_count = 0;
        frame = NULL;
        return;
    }
    n64_hw_spr_count = 0;
    display_show(frame);
    frame = NULL;
}
uint16_t console_input_poll_player(uint8_t player) {
    uint16_t keys = 0;
    joypad_port_t port = (joypad_port_t)player;
    if (player >= 4u) return 0;
    if (player == 0u) joypad_poll();
    if (!joypad_is_connected(port)) return 0;
    /* HAL computes its own edges: include newly pressed buttons as well. */
    joypad_buttons_t b = joypad_get_buttons(port);
    if (b.d_left) keys |= 1u << HAL_KEY_LEFT;
    if (b.d_right) keys |= 1u << HAL_KEY_RIGHT;
    if (b.d_up) keys |= 1u << HAL_KEY_UP;
    if (b.d_down) keys |= 1u << HAL_KEY_DOWN;
    if (b.a || b.z) keys |= 1u << HAL_KEY_FIRE;
    if (b.b) keys |= 1u << HAL_KEY_ESC;
    if (b.start) keys |= 1u << HAL_KEY_ENTER;
    if (b.z) keys |= 1u << HAL_KEY_SELECT;
    if (b.c_up) keys |= 1u << HAL_KEY_X;
    if (b.c_left) keys |= 1u << HAL_KEY_Y;
    if (b.l) keys |= 1u << HAL_KEY_L;
    if (b.r) keys |= 1u << HAL_KEY_R;
    return keys;
}
uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }
uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }
uint16_t console_clock(void) { return (uint16_t)(TICKS_TO_MS(get_ticks())); }
uint16_t console_clock_hz(void) { return 1000; }
ConsoleCanvas console_video_canvas(void) {
    uint16_t* pixels = (frame && frame->buffer) ? (uint16_t*)CachedAddr(frame->buffer) : NULL;
    ConsoleCanvas canvas = {pixels, 320, 240, frame ? (uint16_t)(frame->stride / 2) : 320, CONSOLE_RGBA5551};
    return canvas;
}

/* Cartridge ROM streaming reader for large MVID v2 videos appended after
 * the flat ELF payload (see tools/build_console_ports.py build_n64).
 * Called strictly from the main thread (never from the AI audio ISR). */
#include <stdlib.h>
#include <string.h>
static uint8_t n64_vid_buf[512] __attribute__((aligned(16)));
static int n64_vid_ready;
static char n64_vid_name[16];
static uint32_t n64_vid_base;
static uint32_t n64_vid_size;

static void n64_dma_copy_aligned(void* dst, uint32_t rom_off, uint32_t len) {
    uint8_t* out = (uint8_t*)dst;
    while (len > 0) {
        uint32_t aligned_off = rom_off & ~1u;
        uint32_t skip = rom_off & 1u;
        uint32_t chunk = len + skip;
        if (chunk > sizeof(n64_vid_buf)) chunk = sizeof(n64_vid_buf);
        uint32_t dma_len = (chunk + 1u) & ~1u;
        dma_read(n64_vid_buf, 0x10000000u + aligned_off, dma_len);
        uint32_t take = chunk - skip;
        if (take > len) take = len;
        memcpy(out, n64_vid_buf + skip, take);
        out += take;
        rom_off += take;
        len -= take;
    }
}

static int n64_vid_open(const char* name) {
    uint32_t raw_size, table_off, magic, count, i, want_id;
    uint8_t hdr[8] __attribute__((aligned(8)));
    uint8_t ent[16] __attribute__((aligned(8)));
    if (!name || !*name) return 0;
    if (n64_vid_ready && strcmp(n64_vid_name, name) == 0) return 1;
    want_id = (name[0] == 'V' || name[0] == 'v') ? (uint32_t)strtoul(name + 1, NULL, 10) : 0u;
    if (!want_id) return 0;
    dma_read(hdr, 0x10000010u, 8);
    raw_size = ((uint32_t)hdr[0] << 24) | ((uint32_t)hdr[1] << 16) |
               ((uint32_t)hdr[2] << 8) | (uint32_t)hdr[3];
    table_off = (0x1000u + raw_size + 255u) & ~255u;
    /* n64tool may pad the base ROM past raw_size; scan forward on 256-byte
     * boundaries for the MVAR archive magic. */
    magic = 0;
    count = 0;
    for (uint32_t off = table_off; off < table_off + 0x40000u; off += 256u) {
        n64_dma_copy_aligned(hdr, off, 8);
        magic = ((uint32_t)hdr[0] << 24) | ((uint32_t)hdr[1] << 16) |
                ((uint32_t)hdr[2] << 8) | (uint32_t)hdr[3];
        if (magic == 0x4D564152u) { /* "MVAR" */
            table_off = off;
            count = ((uint32_t)hdr[4] << 24) | ((uint32_t)hdr[5] << 16) |
                    ((uint32_t)hdr[6] << 8) | (uint32_t)hdr[7];
            break;
        }
    }
    if (magic != 0x4D564152u || count > 32u) return 0;
    n64_vid_ready = 0;
    for (i = 0; i < count; i++) {
        uint32_t id, abs_off, sz;
        n64_dma_copy_aligned(ent, table_off + 8u + i * 16u, 16);
        id = ((uint32_t)ent[0] << 24) | ((uint32_t)ent[1] << 16) |
             ((uint32_t)ent[2] << 8) | (uint32_t)ent[3];
        abs_off = ((uint32_t)ent[4] << 24) | ((uint32_t)ent[5] << 16) |
                  ((uint32_t)ent[6] << 8) | (uint32_t)ent[7];
        sz = ((uint32_t)ent[8] << 24) | ((uint32_t)ent[9] << 16) |
             ((uint32_t)ent[10] << 8) | (uint32_t)ent[11];
        if (id == want_id) {
            size_t len = strlen(name);
            if (len >= sizeof(n64_vid_name)) len = sizeof(n64_vid_name) - 1;
            memcpy(n64_vid_name, name, len);
            n64_vid_name[len] = '\0';
            n64_vid_base = abs_off;
            n64_vid_size = sz;
            n64_vid_ready = 1;
            return 1;
        }
    }
    return 0;
}

int macondo_n64_read_range(const char* name, unsigned offset, void* buffer, unsigned size) {
    if (!buffer || !n64_vid_open(name)) return 0;
    if (offset > n64_vid_size || size > n64_vid_size - offset) return 0;
    n64_dma_copy_aligned(buffer, n64_vid_base + offset, size);
    return 1;
}
