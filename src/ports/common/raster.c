/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GPL-2.0. Canonical texture format is RGBA5551, target framebuffer is native. */
#include "raster.h"
#include <stdint.h>
#ifdef MACONDO_JAGUAR
#include "audio.h"
#define RASTER_AUDIO_PUMP(row) do { if (!((row)&7)) console_audio_update(); } while (0)
#else
#define RASTER_AUDIO_PUMP(row) ((void)0)
#endif
static uint16_t encode(uint16_t pixel, uint8_t format) {
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
    if (format == CONSOLE_RGB565) return (r << 11) | (g << 6) | (g << 1 & 32) | b;
    if (format == CONSOLE_BGR555)
        return (uint16_t)(0x8000u | ((pixel >> 11) & 31u) |
                          ((pixel >> 1) & 0x03E0u) | ((pixel << 9) & 0x7C00u));
    if (format == CONSOLE_RBG556) return (r << 11) | (b << 6) | (g << 1) | (g >> 4);
    if (format == CONSOLE_GRB555)
        return (uint16_t)((pixel & 1u) ? (0x8000u | (g << 10) | (r << 5) | b) : 0u);
    return pixel;
}
static uint16_t decode(uint16_t p, uint8_t format) {
    if (format == CONSOLE_RGB565) return (p & 0xffc0) | ((p & 31) << 1) | 1;
    if (format == CONSOLE_BGR555) return ((p & 31) << 11) | ((p & 0x3e0) << 1) | ((p & 0x7c00) >> 9) | 1;
    if (format == CONSOLE_RBG556) return (p & 0xf800) | ((p & 0x3e) << 5) | ((p & 0x7c0) >> 5) | 1;
    if (format == CONSOLE_GRB555)
        return (uint16_t)((((p >> 5) & 31u) << 11) | (((p >> 10) & 31u) << 6) |
                          ((p & 31u) << 1) | 1u);
    return p;
}
void console_raster_image(ConsoleCanvas c, const ConsoleImage* image, uint16_t sx, uint16_t sy,
                          uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    if (!c.pixels || !image || !image->pixels || !width || !height ||
        (uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    if ((flip & 4) && width != height) return;
    if (x >= c.width || y >= c.height || (int32_t)x+width <= 0 || (int32_t)y+height <= 0) return;
    int left = x < 0 ? -x : 0, top = y < 0 ? -y : 0;
    int right = x + width > c.width ? c.width - x : width;
    int bottom = y + height > c.height ? c.height - y : height;
    int span = right - left;
    if (flip == 0) {
        const uint16_t* src_row = image->pixels + (uint32_t)(sy + top) * image->width + sx + left;
        uint16_t* dst_row = c.pixels + (uint32_t)(y + top) * c.stride + x + left;
        uint8_t fmt = c.format;
        for (int dy = top; dy < bottom; dy++) {
            RASTER_AUDIO_PUMP(dy);
            const uint16_t* s = src_row;
            uint16_t* out = dst_row;
#ifdef MACONDO_JAGUAR
            if (fmt == CONSOLE_RBG556) {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = pixel;
                }
            } else {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = encode(decode(pixel, CONSOLE_RBG556), fmt);
                }
            }
#else
            if (fmt == CONSOLE_RGBA5551) {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = pixel;
                }
            } else if (fmt == CONSOLE_GRB555) {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 0x8000u) out[n] = pixel;
                }
            } else if (fmt == CONSOLE_RGB565) {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) {
                        unsigned r = pixel >> 11, g = (pixel >> 6) & 31, b = (pixel >> 1) & 31;
                        out[n] = (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32) | b);
                    }
                }
            } else if (fmt == CONSOLE_BGR555) {
                /* Sky strips are mostly transparent. Scan aligned 32-bit pairs
                 * (and 8-pixel groups) so runs of transparent pixels are
                 * skipped without a per-pixel branch/encode. */
                int n = 0;
                while (n < span && (((uintptr_t)(s + n)) & 3u)) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = encode(pixel, fmt);
                    n++;
                }
                while (n + 8 <= span) {
                    const uint32_t* w = (const uint32_t*)(const void*)(s + n);
                    uint32_t w0 = w[0], w1 = w[1], w2 = w[2], w3 = w[3];
                    if (((w0 | w1 | w2 | w3) & 0x00010001u) == 0u) { n += 8; continue; }
                    if (w0 & 0x00010001u) {
                        if (w0 & 1u) out[n] = encode((uint16_t)w0, fmt);
                        if (w0 & 0x00010000u) out[n + 1] = encode((uint16_t)(w0 >> 16), fmt);
                    }
                    if (w1 & 0x00010001u) {
                        if (w1 & 1u) out[n + 2] = encode((uint16_t)w1, fmt);
                        if (w1 & 0x00010000u) out[n + 3] = encode((uint16_t)(w1 >> 16), fmt);
                    }
                    if (w2 & 0x00010001u) {
                        if (w2 & 1u) out[n + 4] = encode((uint16_t)w2, fmt);
                        if (w2 & 0x00010000u) out[n + 5] = encode((uint16_t)(w2 >> 16), fmt);
                    }
                    if (w3 & 0x00010001u) {
                        if (w3 & 1u) out[n + 6] = encode((uint16_t)w3, fmt);
                        if (w3 & 0x00010000u) out[n + 7] = encode((uint16_t)(w3 >> 16), fmt);
                    }
                    n += 8;
                }
                while (n + 2 <= span) {
                    const uint32_t* w = (const uint32_t*)(const void*)(s + n);
                    uint32_t v = *w;
                    if (v & 0x00010001u) {
                        if (v & 1u) out[n] = encode((uint16_t)v, fmt);
                        if (v & 0x00010000u) out[n + 1] = encode((uint16_t)(v >> 16), fmt);
                    }
                    n += 2;
                }
                for (; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = encode(pixel, fmt);
                }
            } else {
                for (int n = 0; n < span; n++) {
                    uint16_t pixel = s[n];
                    if (pixel & 1) out[n] = encode(pixel, fmt);
                }
            }
#endif
            src_row += image->width;
            dst_row += c.stride;
        }
        return;
    }
    for (int dy = top; dy < bottom; dy++) {
        RASTER_AUDIO_PUMP(dy);
        uint16_t* out = c.pixels + (y + dy) * c.stride + x + left;
        for (int dx = left; dx < right; dx++) {
            unsigned px = (flip & 1) ? width - 1 - dx : dx;
            unsigned py = (flip & 2) ? height - 1 - dy : dy;
            if (flip & 4) { unsigned temp = px; px = py; py = temp; }
            uint16_t pixel = image->pixels[(sy + py) * image->width + sx + px];
#ifdef MACONDO_JAGUAR
            if (pixel & 1) *out = c.format==CONSOLE_RBG556?pixel:encode(decode(pixel,CONSOLE_RBG556),c.format);
#else
            if (c.format == CONSOLE_GRB555) {
                if (pixel & 0x8000u) *out = pixel;
            } else if (pixel & 1) *out = encode(pixel, c.format);
#endif
            out++;
        }
    }
}
void console_raster_image_ex(ConsoleCanvas c, const ConsoleImage* image, int16_t cx, int16_t cy,
                             uint8_t flip, int16_t scale_x, int16_t scale_y, uint8_t alpha) {
    if (!c.pixels || !image || !image->pixels || !image->width || !image->height || alpha == 0) return;
    int32_t sx_pct = scale_x == 0 ? 100 : (scale_x < 0 ? -scale_x : scale_x);
    int32_t sy_pct = scale_y == 0 ? 100 : (scale_y < 0 ? -scale_y : scale_y);
    int32_t dw = ((int32_t)image->width * sx_pct + 50) / 100;
    int32_t dh = ((int32_t)image->height * sy_pct + 50) / 100;
    if (dw <= 0 || dh <= 0) return;
    int32_t x0 = (int32_t)cx - (dw >> 1);
    int32_t y0 = (int32_t)cy - (dh >> 1);
    int32_t x1 = x0 + dw;
    int32_t y1 = y0 + dh;
    if (x1 <= 0 || y1 <= 0 || x0 >= c.width || y0 >= c.height) return;

    int32_t cx0 = x0 < 0 ? 0 : x0;
    int32_t cy0 = y0 < 0 ? 0 : y0;
    int32_t cx1 = x1 > c.width ? c.width : x1;
    int32_t cy1 = y1 > c.height ? c.height : y1;

    uint32_t du = ((uint32_t)image->width << 16) / (uint32_t)dw;
    uint32_t dv = ((uint32_t)image->height << 16) / (uint32_t)dh;
    uint32_t u_start = (uint32_t)(cx0 - x0) * du;
    uint32_t v_cur = (uint32_t)(cy0 - y0) * dv;
    uint8_t fmt = c.format;
    unsigned a = alpha;
    uint8_t opaque = (alpha >= 245u);
    uint8_t fog_only = 0;

    /* Precompute screen-space X source index lookup once per sprite (huge SH-2 speedup) */
    int32_t span = cx1 - cx0;
    uint16_t src_x_lut[320];
    if (span > 320) span = 320;
    {
        uint32_t u_cur = u_start;
        for (int32_t k = 0; k < span; k++, u_cur += du) {
            uint32_t sx = u_cur >> 16;
            if (sx >= image->width) sx = image->width - 1;
            if (flip & 1) sx = (uint32_t)(image->width - 1) - sx;
            src_x_lut[k] = (uint16_t)sx;
        }
    }

    for (int32_t dy = cy0; dy < cy1; dy++, v_cur += dv) {
        RASTER_AUDIO_PUMP(dy);
        uint32_t src_y = v_cur >> 16;
        if (src_y >= image->height) src_y = image->height - 1;
        if (flip & 2) src_y = (uint32_t)(image->height - 1) - src_y;
        const uint16_t* src_row = image->pixels + src_y * image->width;
        uint16_t* out = c.pixels + (uint32_t)dy * c.stride + cx0;
        if (opaque) {
            for (int32_t k = 0; k < span; k++) {
                uint16_t sp = src_row[src_x_lut[k]];
                if (sp & 1u) out[k] = encode(sp, fmt);
            }
        } else if (fog_only) {
            /* Pure WRITE-ONLY distance darkening towards dark slate (0,0,1) —
             * ZERO reads from slow Saturn VDP2 VRAM! */
            unsigned mul = a;
            for (int32_t k = 0; k < span; k++) {
                uint16_t sp = src_row[src_x_lut[k]];
                if (!(sp & 1u)) continue;
                unsigned r = ((sp >> 11) * mul) >> 8;
                unsigned g = (((sp >> 6) & 31u) * mul) >> 8;
                unsigned b = (((sp >> 1) & 31u) * mul) >> 8;
                out[k] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            }
        } else if (fmt == CONSOLE_BGR555) {
            /* Full-screen flash tint (hurt / pickup) */
            unsigned ia = 255u - a;
            uint16_t sp = src_row[0];
            if (!(sp & 1u)) continue;
            unsigned sr = (sp >> 11) * a;
            unsigned sg = ((sp >> 6) & 31u) * a;
            unsigned sb = ((sp >> 1) & 31u) * a;
            for (int32_t k = 0; k < span; k++) {
                uint16_t dp = out[k];
                unsigned r = (sr + (dp & 31u) * ia) >> 8;
                unsigned g = (sg + ((dp >> 5) & 31u) * ia) >> 8;
                unsigned b = (sb + ((dp >> 10) & 31u) * ia) >> 8;
                out[k] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            }
        } else {
            unsigned ia = 255u - a;
            for (int32_t k = 0; k < span; k++) {
                uint16_t sp = src_row[src_x_lut[k]];
                if (!(sp & 1u)) continue;
                uint16_t dp = decode(out[k], fmt);
                unsigned r = ((sp >> 11) * a + (dp >> 11) * ia) >> 8;
                unsigned g = (((sp >> 6) & 31u) * a + ((dp >> 6) & 31u) * ia) >> 8;
                unsigned b = (((sp >> 1) & 31u) * a + ((dp >> 1) & 31u) * ia) >> 8;
                out[k] = encode((uint16_t)((r << 11) | (g << 6) | (b << 1) | 1u), fmt);
            }
        }
    }
}
void console_raster_image_rotscale(ConsoleCanvas c, const ConsoleImage* image,
                                   int16_t cx, int16_t cy, uint8_t flip,
                                   int16_t scale_x, int16_t scale_y,
                                   int16_t angle, uint8_t alpha) {
    static const int16_t sin_q12[91] = {
           0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
         711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
        1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
        2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
        2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
        3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
        3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
        3849, 3873, 3896, 3917, 3937, 3956, 3974, 3991, 4006, 4021,
        4034, 4046, 4056, 4065, 4074, 4080, 4086, 4090, 4094, 4095,
        4096
    };
    if (!c.pixels || !image || !image->pixels || !image->width || !image->height || alpha == 0)
        return;
    int32_t a = angle % 360;
    if (a < 0) a += 360;
    if (a == 0) {
        if (scale_x == 100 && scale_y == 100 && alpha >= 245u) {
            console_raster_image(c, image, 0, 0, image->width, image->height,
                                 (int16_t)(cx - (int16_t)(image->width >> 1)),
                                 (int16_t)(cy - (int16_t)(image->height >> 1)), flip);
        } else {
            console_raster_image_ex(c, image, cx, cy, flip, scale_x, scale_y, alpha);
        }
        return;
    }
    int32_t sx_pct = scale_x == 0 ? 100 : (scale_x < 0 ? -scale_x : scale_x);
    int32_t sy_pct = scale_y == 0 ? 100 : (scale_y < 0 ? -scale_y : scale_y);
    if (sx_pct < 8) sx_pct = 8;
    if (sy_pct < 8) sy_pct = 8;

    int32_t s12, c12;
    if (a < 90) { s12 = sin_q12[a]; c12 = sin_q12[90 - a]; }
    else if (a < 180) { s12 = sin_q12[180 - a]; c12 = -sin_q12[a - 90]; }
    else if (a < 270) { s12 = -sin_q12[a - 180]; c12 = -sin_q12[270 - a]; }
    else { s12 = -sin_q12[360 - a]; c12 = sin_q12[a - 270]; }

    int32_t abs_c = c12 < 0 ? -c12 : c12;
    int32_t abs_s = s12 < 0 ? -s12 : s12;
    int32_t dw_half = ((int32_t)image->width * sx_pct + 100) / 200;
    int32_t dh_half = ((int32_t)image->height * sy_pct + 100) / 200;
    int32_t bw = ((dw_half * abs_c + dh_half * abs_s) >> 12) + 2;
    int32_t bh = ((dw_half * abs_s + dh_half * abs_c) >> 12) + 2;

    int32_t x0 = (int32_t)cx - bw;
    int32_t y0 = (int32_t)cy - bh;
    int32_t x1 = (int32_t)cx + bw;
    int32_t y1 = (int32_t)cy + bh;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > c.width) x1 = c.width;
    if (y1 > c.height) y1 = c.height;
    if (x0 >= x1 || y0 >= y1) return;

    int32_t inv_sx_q8 = 25600 / sx_pct;
    int32_t inv_sy_q8 = 25600 / sy_pct;
    int32_t c8 = c12 >> 4;
    int32_t s8 = s12 >> 4;
    int32_t dux = c8 * inv_sx_q8;
    int32_t duy = s8 * inv_sx_q8;
    int32_t dvx = -s8 * inv_sy_q8;
    int32_t dvy = c8 * inv_sy_q8;
    if (flip & 1) { dux = -dux; duy = -duy; }
    if (flip & 2) { dvx = -dvx; dvy = -dvy; }

    int32_t dx0 = x0 - (int32_t)cx;
    int32_t dy0 = y0 - (int32_t)cy;
    int32_t src_cx = ((int32_t)image->width << 15);
    int32_t src_cy = ((int32_t)image->height << 15);
    int32_t u_row = src_cx + dx0 * dux + dy0 * duy;
    int32_t v_row = src_cy + dx0 * dvx + dy0 * dvy;

    uint32_t iw = image->width;
    uint32_t ih = image->height;
    const uint16_t* spx = image->pixels;
    uint8_t fmt = c.format;
    unsigned al = alpha;
    unsigned ia = 255u - al;
    uint8_t opaque = (alpha >= 245u);
    uint8_t fog_only = 0;

    for (int32_t y = y0; y < y1; y++, u_row += duy, v_row += dvy) {
        RASTER_AUDIO_PUMP(y);
        int32_t u = u_row;
        int32_t v = v_row;
        uint16_t* out = c.pixels + (uint32_t)y * c.stride + x0;
        if (opaque) {
            if (fmt == CONSOLE_RGB565) {
                for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                    uint32_t sx = (uint32_t)(u >> 16);
                    uint32_t sy = (uint32_t)(v >> 16);
                    if (sx < iw && sy < ih) {
                        uint16_t sp = spx[sy * iw + sx];
                        if (sp & 1u) {
                            unsigned r = sp >> 11, g = (sp >> 6) & 31u, b = (sp >> 1) & 31u;
                            *out = (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32u) | b);
                        }
                    }
                }
            } else if (fmt == CONSOLE_BGR555) {
                for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                    uint32_t sx = (uint32_t)(u >> 16);
                    uint32_t sy = (uint32_t)(v >> 16);
                    if (sx < iw && sy < ih) {
                        uint16_t sp = spx[sy * iw + sx];
                        if (sp & 1u) {
                            *out = (uint16_t)(0x8000u | ((sp >> 11) & 31u) |
                                              ((sp >> 1) & 0x03E0u) | ((sp << 9) & 0x7C00u));
                        }
                    }
                }
            } else if (fmt == CONSOLE_RGBA5551) {
                for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                    uint32_t sx = (uint32_t)(u >> 16);
                    uint32_t sy = (uint32_t)(v >> 16);
                    if (sx < iw && sy < ih) {
                        uint16_t sp = spx[sy * iw + sx];
                        if (sp & 1u) *out = sp;
                    }
                }
            } else {
                for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                    uint32_t sx = (uint32_t)(u >> 16);
                    uint32_t sy = (uint32_t)(v >> 16);
                    if (sx < iw && sy < ih) {
                        uint16_t sp = spx[sy * iw + sx];
                        if (sp & 1u) *out = encode(sp, fmt);
                    }
                }
            }
        } else if (fog_only) {
            for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                uint32_t sx = (uint32_t)(u >> 16);
                uint32_t sy = (uint32_t)(v >> 16);
                if (sx < iw && sy < ih) {
                    uint16_t sp = spx[sy * iw + sx];
                    if (sp & 1u) {
                        unsigned r = ((sp >> 11) * al) >> 8;
                        unsigned g = (((sp >> 6) & 31u) * al) >> 8;
                        unsigned b = (((sp >> 1) & 31u) * al) >> 8;
                        *out = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
                    }
                }
            }
        } else if (fmt == CONSOLE_RGBA5551) {
            for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                uint32_t sx = (uint32_t)(u >> 16);
                uint32_t sy = (uint32_t)(v >> 16);
                if (sx < iw && sy < ih) {
                    uint16_t sp = spx[sy * iw + sx];
                    if (sp & 1u) {
                        uint16_t dp = *out;
                        unsigned r = ((sp >> 11) * al + (dp >> 11) * ia) >> 8;
                        unsigned g = (((sp >> 6) & 31u) * al + ((dp >> 6) & 31u) * ia) >> 8;
                        unsigned b = (((sp >> 1) & 31u) * al + ((dp >> 1) & 31u) * ia) >> 8;
                        *out = (uint16_t)((r << 11) | (g << 6) | (b << 1) | 1u);
                    }
                }
            }
        } else {
            for (int32_t x = x0; x < x1; x++, u += dux, v += dvx, out++) {
                uint32_t sx = (uint32_t)(u >> 16);
                uint32_t sy = (uint32_t)(v >> 16);
                if (sx < iw && sy < ih) {
                    uint16_t sp = spx[sy * iw + sx];
                    if (sp & 1u) {
                        uint16_t dp = decode(*out, fmt);
                        unsigned r = ((sp >> 11) * al + (dp >> 11) * ia) >> 8;
                        unsigned g = (((sp >> 6) & 31u) * al + ((dp >> 6) & 31u) * ia) >> 8;
                        unsigned b = (((sp >> 1) & 31u) * al + ((dp >> 1) & 31u) * ia) >> 8;
                        *out = encode((uint16_t)((r << 11) | (g << 6) | (b << 1) | 1u), fmt);
                    }
                }
            }
        }
    }
}

/* Fixed-point Q16.16 Mode 7 perspective floor + parallax sky renderer.
 * Matches src/hal/hal_raylib.c projection:
 *   proj = 4200 * 100 / zoom
 *   dist = proj / (sy - horizon + 1)
 * Zero floats, zero per-pixel division, write-only output streaming. */
void console_raster_mode7(ConsoleCanvas c, const ConsoleImage* floor_img,
                          const ConsoleImage* sky_img, int16_t cam_x, int16_t cam_y,
                          int16_t cam_a, int16_t zoom, int16_t sky_scroll,
                          int16_t horizon_y) {
    static const int16_t sin_q12[91] = {
           0,   71,  143,  214,  286,  357,  428,  499,  570,  641,
         711,  782,  852,  921,  991, 1060, 1129, 1197, 1266, 1334,
        1401, 1468, 1534, 1600, 1666, 1731, 1796, 1859, 1923, 1986,
        2048, 2109, 2170, 2231, 2290, 2349, 2408, 2465, 2522, 2578,
        2633, 2687, 2740, 2793, 2845, 2896, 2946, 2996, 3044, 3091,
        3138, 3183, 3228, 3271, 3314, 3355, 3396, 3435, 3474, 3511,
        3547, 3582, 3617, 3650, 3681, 3712, 3742, 3770, 3798, 3824,
        3849, 3873, 3896, 3917, 3937, 3956, 3974, 3991, 4006, 4021,
        4034, 4046, 4056, 4065, 4074, 4080, 4086, 4090, 4094, 4095,
        4096
    };
    if (!c.pixels || !floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height)
        return;

    int32_t w = (int32_t)c.width;
    int32_t h = (int32_t)c.height;
    int32_t half_w = w >> 1;
    if (half_w <= 0) return;
    int32_t horizon = horizon_y > 0 ? (int32_t)horizon_y : (h * 7 / 20);
    if (horizon < 16) horizon = 16;
    if (horizon > h - 16) horizon = h - 16;
    uint8_t fmt = c.format;

    /* --- Sky strip above the horizon --- */
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int32_t sky_w = (int32_t)sky_img->width;
        int32_t sky_h = (int32_t)sky_img->height;
        int32_t base_tx = (int32_t)sky_scroll % sky_w;
        if (base_tx < 0) base_tx += sky_w;
        const uint16_t* sky_px = sky_img->pixels;
        for (int32_t sy = 0; sy < horizon; sy++) {
            RASTER_AUDIO_PUMP(sy);
            int32_t row_y = (sy * sky_h) / horizon;
            if (row_y >= sky_h) row_y = sky_h - 1;
            const uint16_t* srow = sky_px + (uint32_t)row_y * (uint32_t)sky_w;
            uint16_t* drow = c.pixels + (uint32_t)sy * c.stride;
            int32_t tx = base_tx;
            if (fmt == CONSOLE_RGB565) {
                for (int32_t sx = 0; sx < w; sx++) {
                    uint16_t p = srow[tx];
                    unsigned r = p >> 11, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
                    drow[sx] = (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32u) | b);
                    if (++tx >= sky_w) tx = 0;
                }
            } else if (fmt == CONSOLE_BGR555) {
                for (int32_t sx = 0; sx < w; sx++) {
                    uint16_t p = srow[tx];
                    drow[sx] = (uint16_t)(0x8000u | ((p >> 11) & 31u) |
                                          ((p >> 1) & 0x03E0u) | ((p << 9) & 0x7C00u));
                    if (++tx >= sky_w) tx = 0;
                }
            } else if (fmt == CONSOLE_RGBA5551) {
                int32_t first = sky_w - base_tx;
                if (first > w) first = w;
                for (int32_t sx = 0; sx < first; sx++) drow[sx] = srow[base_tx + sx];
                int32_t rem = w - first;
                if (rem > 0) {
                    int32_t t = 0;
                    for (int32_t sx = first; sx < w; sx++) {
                        drow[sx] = srow[t];
                        if (++t >= sky_w) t = 0;
                    }
                }
            } else {
                for (int32_t sx = 0; sx < w; sx++) {
                    drow[sx] = encode(srow[tx], fmt);
                    if (++tx >= sky_w) tx = 0;
                }
            }
        }
    } else {
        for (int32_t sy = 0; sy < horizon; sy++) {
            RASTER_AUDIO_PUMP(sy);
            uint8_t t = (uint8_t)((sy * 60) / horizon);
            uint8_t sr = (uint8_t)(128 + t / 2);
            uint8_t sg = (uint8_t)(184 + t / 3);
            uint16_t canonical = (uint16_t)(((sr >> 3) << 11) | ((sg >> 3) << 6) | (31u << 1) | 1u);
            uint16_t sky_c = encode(canonical, fmt);
            uint16_t* drow = c.pixels + (uint32_t)sy * c.stride;
            if (!(((uintptr_t)drow) & 3u)) {
                uint32_t pair = (uint32_t)sky_c | ((uint32_t)sky_c << 16);
                uint32_t* d32 = (uint32_t*)(void*)drow;
                for (int32_t sx = 0; sx < half_w; sx++) d32[sx] = pair;
            } else {
                for (int32_t sx = 0; sx < w; sx++) drow[sx] = sky_c;
            }
        }
    }

    /* --- Perspective Mode 7 ground plane below the horizon --- */
    int32_t s12, c12;
#if defined(__SH4__) && defined(__SH4_SINGLE_ONLY__)
    {
        /* Dreamcast SH-4 hardware fsca: angle in 16-bit full-circle units. */
        uint32_t uangle = (uint32_t)((int32_t)cam_a * 65536 / 360) & 0xFFFFu;
        register float fsin __asm__("fr0");
        register float fcos __asm__("fr1");
        __asm__ volatile("lds %2, fpul; fsca fpul, dr0"
                         : "=f"(fsin), "=f"(fcos) : "r"(uangle) : "fpul");
        s12 = (int32_t)(fsin * 4096.0f);
        c12 = (int32_t)(fcos * 4096.0f);
    }
#else
    int32_t a = cam_a % 360;
    if (a < 0) a += 360;
    if (a < 90) { s12 = sin_q12[a]; c12 = sin_q12[90 - a]; }
    else if (a < 180) { s12 = sin_q12[180 - a]; c12 = -sin_q12[a - 90]; }
    else if (a < 270) { s12 = -sin_q12[a - 180]; c12 = -sin_q12[270 - a]; }
    else { s12 = -sin_q12[360 - a]; c12 = sin_q12[a - 270]; }
#endif

    int32_t fx = c12;
    int32_t fy = s12;
    int32_t rx = -fy;
    int32_t ry = fx;

    int32_t scale_pct = zoom > 0 ? (int32_t)zoom : 100;
    if (scale_pct < 30) scale_pct = 30;
    if (scale_pct > 400) scale_pct = 400;
    int32_t proj = (4200 * 100) / scale_pct;

    const uint16_t* floor_px = floor_img->pixels;
    uint32_t fw = floor_img->width;
    uint32_t fh = floor_img->height;
    uint8_t is_512 = (fw == 512u && fh == 512u);

    uint16_t grass_a = encode((uint16_t)(((26u >> 3) << 11) | ((142u >> 3) << 6) | ((48u >> 3) << 1) | 1u), fmt);
    uint16_t grass_b = encode((uint16_t)(((38u >> 3) << 11) | ((168u >> 3) << 6) | ((60u >> 3) << 1) | 1u), fmt);
    int32_t cx_q16 = (int32_t)cam_x << 16;
    int32_t cy_q16 = (int32_t)cam_y << 16;

    for (int32_t sy = horizon; sy < h; sy++) {
        RASTER_AUDIO_PUMP(sy);
        int32_t dz = sy - horizon + 1;
        /* Q4 distance * Q12 trig => Q16 world coordinates (fits in int32_t). */
        int32_t dist_q4 = (proj << 4) / dz;
        int32_t step_x = (rx * dist_q4) / half_w;
        int32_t step_y = (ry * dist_q4) / half_w;
        int32_t wx = cx_q16 + fx * dist_q4 - step_x * half_w;
        int32_t wy = cy_q16 + fy * dist_q4 - step_y * half_w;
        uint16_t* drow = c.pixels + (uint32_t)sy * c.stride;

#if defined(__BYTE_ORDER__) && (__BYTE_ORDER__ == __ORDER_BIG_ENDIAN__)
#define MACO_PACK_U16_PAIR(p0, p1) (((uint32_t)(uint16_t)(p0) << 16) | (uint32_t)(uint16_t)(p1))
#else
#define MACO_PACK_U16_PAIR(p0, p1) ((uint32_t)(uint16_t)(p0) | ((uint32_t)(uint16_t)(p1) << 16))
#endif

        if (is_512) {
            int32_t wx_end = wx + step_x * (w - 1);
            int32_t wy_end = wy + step_y * (w - 1);
            uint8_t all_in = ((uint32_t)(wx >> 16) < 512u) && ((uint32_t)(wx_end >> 16) < 512u) &&
                             ((uint32_t)(wy >> 16) < 512u) && ((uint32_t)(wy_end >> 16) < 512u);
            uint8_t aligned32 = (!(((uintptr_t)drow) & 3u) && !(w & 1));
            if (fmt == CONSOLE_RGBA5551) {
                if (all_in && aligned32) {
                    uint32_t* d32 = (uint32_t*)(void*)drow;
                    for (int32_t sx = 0; sx < half_w; sx++) {
                        uint16_t p0 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        wx += step_x; wy += step_y;
                        uint16_t p1 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        wx += step_x; wy += step_y;
                        d32[sx] = MACO_PACK_U16_PAIR(p0, p1);
                    }
                } else if (aligned32) {
                    uint32_t* d32 = (uint32_t*)(void*)drow;
                    for (int32_t sx = 0; sx < half_w; sx++) {
                        int32_t ix0 = wx >> 16, iy0 = wy >> 16;
                        uint16_t p0 = (((uint32_t)ix0 < 512u) && ((uint32_t)iy0 < 512u))
                            ? floor_px[((uint32_t)iy0 << 9) + (uint32_t)ix0]
                            : ((((ix0 >> 4) + (iy0 >> 4)) & 1) ? grass_b : grass_a);
                        wx += step_x; wy += step_y;
                        int32_t ix1 = wx >> 16, iy1 = wy >> 16;
                        uint16_t p1 = (((uint32_t)ix1 < 512u) && ((uint32_t)iy1 < 512u))
                            ? floor_px[((uint32_t)iy1 << 9) + (uint32_t)ix1]
                            : ((((ix1 >> 4) + (iy1 >> 4)) & 1) ? grass_b : grass_a);
                        wx += step_x; wy += step_y;
                        d32[sx] = MACO_PACK_U16_PAIR(p0, p1);
                    }
                } else {
                    for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                        int32_t ix = wx >> 16;
                        int32_t iy = wy >> 16;
                        if (((uint32_t)ix < 512u) && ((uint32_t)iy < 512u)) {
                            drow[sx] = floor_px[((uint32_t)iy << 9) + (uint32_t)ix];
                        } else {
                            drow[sx] = (((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a;
                        }
                    }
                }
            } else if (fmt == CONSOLE_RGB565) {
                if (all_in && aligned32) {
                    uint32_t* d32 = (uint32_t*)(void*)drow;
                    for (int32_t sx = 0; sx < half_w; sx++) {
                        uint16_t p0 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        unsigned r0 = p0 >> 11, g0 = (p0 >> 6) & 31u, b0 = (p0 >> 1) & 31u;
                        uint16_t o0 = (uint16_t)((r0 << 11) | (g0 << 6) | ((g0 << 1) & 32u) | b0);
                        wx += step_x; wy += step_y;
                        uint16_t p1 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        unsigned r1 = p1 >> 11, g1 = (p1 >> 6) & 31u, b1 = (p1 >> 1) & 31u;
                        uint16_t o1 = (uint16_t)((r1 << 11) | (g1 << 6) | ((g1 << 1) & 32u) | b1);
                        wx += step_x; wy += step_y;
                        d32[sx] = MACO_PACK_U16_PAIR(o0, o1);
                    }
                } else {
                    for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                        int32_t ix = wx >> 16;
                        int32_t iy = wy >> 16;
                        if (((uint32_t)ix < 512u) && ((uint32_t)iy < 512u)) {
                            uint16_t p = floor_px[((uint32_t)iy << 9) + (uint32_t)ix];
                            unsigned r = p >> 11, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
                            drow[sx] = (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32u) | b);
                        } else {
                            drow[sx] = (((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a;
                        }
                    }
                }
            } else if (fmt == CONSOLE_BGR555) {
                if (all_in && aligned32) {
                    uint32_t* d32 = (uint32_t*)(void*)drow;
                    for (int32_t sx = 0; sx < half_w; sx++) {
                        uint16_t p0 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        uint16_t o0 = (uint16_t)(0x8000u | ((p0 >> 11) & 31u) |
                                                 ((p0 >> 1) & 0x03E0u) | ((p0 << 9) & 0x7C00u));
                        wx += step_x; wy += step_y;
                        uint16_t p1 = floor_px[(((uint32_t)wy >> 16) << 9) + ((uint32_t)wx >> 16)];
                        uint16_t o1 = (uint16_t)(0x8000u | ((p1 >> 11) & 31u) |
                                                 ((p1 >> 1) & 0x03E0u) | ((p1 << 9) & 0x7C00u));
                        wx += step_x; wy += step_y;
                        d32[sx] = MACO_PACK_U16_PAIR(o0, o1);
                    }
                } else {
                    for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                        int32_t ix = wx >> 16;
                        int32_t iy = wy >> 16;
                        if (((uint32_t)ix < 512u) && ((uint32_t)iy < 512u)) {
                            uint16_t p = floor_px[((uint32_t)iy << 9) + (uint32_t)ix];
                            drow[sx] = (uint16_t)(0x8000u | ((p >> 11) & 31u) |
                                                  ((p >> 1) & 0x03E0u) | ((p << 9) & 0x7C00u));
                        } else {
                            drow[sx] = (((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a;
                        }
                    }
                }
            } else {
                for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                    int32_t ix = wx >> 16;
                    int32_t iy = wy >> 16;
                    if (((uint32_t)ix < 512u) && ((uint32_t)iy < 512u)) {
                        drow[sx] = encode(floor_px[((uint32_t)iy << 9) + (uint32_t)ix], fmt);
                    } else {
                        drow[sx] = (((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a;
                    }
                }
            }
        } else {
            for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                int32_t ix = wx >> 16;
                int32_t iy = wy >> 16;
                if (((uint32_t)ix < fw) && ((uint32_t)iy < fh)) {
                    drow[sx] = encode(floor_px[(uint32_t)iy * fw + (uint32_t)ix], fmt);
                } else {
                    drow[sx] = (((ix >> 4) + (iy >> 4)) & 1) ? grass_b : grass_a;
                }
            }
        }
    }
}

void console_raster_clear(ConsoleCanvas c, uint8_t red, uint8_t green, uint8_t blue) {
    if (!c.pixels) return;
    if (c.format != CONSOLE_RGBA5551 && c.format != CONSOLE_RGB565 &&
        c.format != CONSOLE_BGR555 && c.format != CONSOLE_RBG556 &&
        c.format != CONSOLE_GRB555) return;
    uint16_t canonical = (uint16_t)(((red >> 3) << 11) | ((green >> 3) << 6) |
                                    ((blue >> 3) << 1) | 1u);
    uint16_t color = encode(canonical, c.format);
    uint32_t pair = color ? ((uint32_t)color | ((uint32_t)color << 16)) : 0u;
    for (unsigned y = 0; y < c.height; y++) {
        RASTER_AUDIO_PUMP(y);
        uint16_t *row = c.pixels + y * c.stride;
        unsigned x = 0;
        if (!(((uintptr_t)row) & 3u)) {
            uint32_t *row32 = (uint32_t *)(void *)row;
            for (; x + 2 <= c.width; x += 2) *row32++ = pair;
        }
        for (; x < c.width; x++) row[x] = color;
    }
}
void console_raster_overlay(ConsoleCanvas c, uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    if (!alpha || !c.pixels) return;
    /* Division per pixel makes the 68000 unusably slow. Build 96 entries once
     * per fade frame, then use only shifts/lookups in the inner loop. */
    uint16_t reds[32], greens[32], blues[32];
    for (unsigned value = 0; value < 32; value++) {
        unsigned base = value * (255-alpha);
        reds[value] = (base + (red >> 3)*alpha)/255 << 11;
        greens[value] = (base + (green >> 3)*alpha)/255 << 6;
        blues[value] = (base + (blue >> 3)*alpha)/255 << 1;
    }
    for (unsigned y = 0; y < c.height; y++) {
        RASTER_AUDIO_PUMP(y);
        for (unsigned x = 0; x < c.width; x++) {
            uint16_t* out = c.pixels + y * c.stride + x;
            uint16_t p = decode(*out, c.format);
            *out = encode(reds[p >> 11] | greens[(p >> 6)&31] | blues[(p >> 1)&31] | 1, c.format);
        }
    }
}
#ifndef MACONDO_NEOGEO
#ifndef MACONDO_JAGUAR
#ifndef MACONDO_NATIVE_SATURN
#if !defined(MACONDO_NATIVE_FMTOWNS) && !defined(MACONDO_NATIVE_GP32) && !defined(MACONDO_NATIVE_PIPPIN)
void console_video_image(const ConsoleImage* image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y, uint8_t flip) {
    console_raster_image(console_video_canvas(), image, sx, sy, width, height, x, y, flip);
}
#endif
void console_video_overlay(uint8_t r, uint8_t g, uint8_t b, uint8_t alpha) {
    console_raster_overlay(console_video_canvas(), r, g, b, alpha);
}
#endif
#endif
#endif
