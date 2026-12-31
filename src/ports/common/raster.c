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
    if (format == CONSOLE_RGB555)
        return (uint16_t)(pixel >> 1);
    return pixel;
}
static uint16_t decode(uint16_t p, uint8_t format) {
    if (format == CONSOLE_RGB565) return (p & 0xffc0) | ((p & 31) << 1) | 1;
    if (format == CONSOLE_BGR555) return ((p & 31) << 11) | ((p & 0x3e0) << 1) | ((p & 0x7c00) >> 9) | 1;
    if (format == CONSOLE_RBG556) return (p & 0xf800) | ((p & 0x3e) << 5) | ((p & 0x7c0) >> 5) | 1;
    if (format == CONSOLE_GRB555)
        return (uint16_t)((((p >> 5) & 31u) << 11) | (((p >> 10) & 31u) << 6) |
                          ((p & 31u) << 1) | 1u);
    if (format == CONSOLE_RGB555)
        return (uint16_t)((p << 1) | 1u);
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
                    if (pixel & 1u) out[n] = encode(pixel, fmt);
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
                if (pixel & 1u) *out = encode(pixel, c.format);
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

/* Fixed-point Q16.16 fast Mode 7 perspective floor + multi-band parallax sky.
 * Matches src/hal/hal_raylib.c projection via shared common/mode7.h:
 *   proj = 4200 * 100 / clamp(zoom, 30, 400)
 *   dist = proj / (sy - horizon + 1)
 * Features:
 *   - Lazy 6-level power-of-2 box-filtered mipmap pyramid (mip0..mip5),
 *     safe malloc fallback so low-RAM targets still render cleanly from mip0
 *   - Anisotropy-aware mip selection (horizontal + vertical footprint)
 *   - Analytic horizontal span clipping so partially-visible rows stay fast
 *   - Branchless WRAP mode, CHECKER mode, and solid COLOR out-of-bounds modes
 *   - Optional quadratic atmospheric horizon haze band
 *   - 32-bit paired pixel writes for RGBA5551, RGB565 and BGR555
 *   - Automatic seam-free multi-band parallax skyline
 * Zero floats, zero per-pixel division, write-only output streaming. */
#include "mode7.h"

static uint8_t m7_opt_oob = M7_OOB_CHECKER;
static uint8_t m7_opt_fog_strength = M7_DEFAULT_FOG_STRENGTH;
static uint8_t m7_opt_fog_rows = M7_DEFAULT_FOG_ROWS;

void console_raster_mode7_set_options(uint8_t oob_mode, uint8_t fog_strength, uint8_t fog_rows) {
    m7_opt_oob = (oob_mode <= M7_OOB_COLOR) ? oob_mode : M7_OOB_CHECKER;
    m7_opt_fog_strength = (fog_strength > 100u) ? 100u : fog_strength;
    m7_opt_fog_rows = (fog_rows > 120u) ? 120u : fog_rows;
}

void console_raster_mode7_get_options(uint8_t* oob_mode, uint8_t* fog_strength, uint8_t* fog_rows) {
    if (oob_mode) *oob_mode = m7_opt_oob;
    if (fog_strength) *fog_strength = m7_opt_fog_strength;
    if (fog_rows) *fog_rows = m7_opt_fog_rows;
}

static inline uint16_t m7_blend_rgb5551(uint16_t p, unsigned fr, unsigned fg, unsigned fb,
                                        unsigned alpha, unsigned inv_alpha) {
    unsigned r = ((p >> 11) * inv_alpha + fr * alpha) >> 8;
    unsigned g = (((p >> 6) & 31u) * inv_alpha + fg * alpha) >> 8;
    unsigned b = (((p >> 1) & 31u) * inv_alpha + fb * alpha) >> 8;
    return (uint16_t)((r << 11) | (g << 6) | (b << 1) | 1u);
}

#ifndef MACONDO_NO_MODE7_MIPS
#include <stdlib.h>
#define M7_MAX_MIPS 6

typedef struct {
    const uint16_t* px;
    uint16_t* owned;
    uint32_t w, h;
    uint8_t shift_w;
} ConsoleM7Mip;

static const uint16_t* m7_cached_src = NULL;
static uint32_t m7_cached_w = 0, m7_cached_h = 0;
static int m7_mip_count = 0;
static ConsoleM7Mip m7_mips[M7_MAX_MIPS];

static const uint16_t* m7_cached_sky = NULL;
static uint32_t m7_cached_sky_w = 0, m7_cached_sky_h = 0;
static int32_t m7_sky_cut1 = -1;
static int32_t m7_sky_ocean = -1;
static unsigned m7_sky_fog_r5 = 22u, m7_sky_fog_g5 = 26u, m7_sky_fog_b5 = 31u;

static uint8_t m7_log2_u32(uint32_t v) {
    uint8_t s = 0;
    while (v > 1u) { v >>= 1; s++; }
    return s;
}

static void m7_ensure_mips(const ConsoleImage* floor_img) {
    if (m7_cached_src == floor_img->pixels &&
        m7_cached_w == floor_img->width &&
        m7_cached_h == floor_img->height &&
        m7_mip_count > 0) {
        return;
    }
    for (int i = 1; i < M7_MAX_MIPS; i++) {
        if (m7_mips[i].owned) { free(m7_mips[i].owned); m7_mips[i].owned = NULL; }
        m7_mips[i].px = NULL;
        m7_mips[i].w = m7_mips[i].h = 0;
        m7_mips[i].shift_w = 0;
    }
    m7_cached_src = floor_img->pixels;
    m7_cached_w = floor_img->width;
    m7_cached_h = floor_img->height;
    m7_mips[0].px = floor_img->pixels;
    m7_mips[0].owned = NULL;
    m7_mips[0].w = floor_img->width;
    m7_mips[0].h = floor_img->height;
    m7_mips[0].shift_w = ((floor_img->width & (floor_img->width - 1u)) == 0u)
        ? m7_log2_u32(floor_img->width) : 0u;
    m7_mip_count = 1;

    if (!m7_mips[0].shift_w || (floor_img->height & (floor_img->height - 1u)) != 0u)
        return;

    for (int lvl = 1; lvl < M7_MAX_MIPS; lvl++) {
        uint32_t pw = m7_mips[lvl - 1].w;
        uint32_t ph = m7_mips[lvl - 1].h;
        uint32_t nw = pw >> 1;
        uint32_t nh = ph >> 1;
        if (nw < 8u || nh < 8u) break;
        uint16_t* dst = (uint16_t*)malloc((size_t)nw * (size_t)nh * sizeof(uint16_t));
        if (!dst) break;
        const uint16_t* prev = m7_mips[lvl - 1].px;
        for (uint32_t y = 0; y < nh; y++) {
            const uint16_t* r0 = prev + (y * 2u) * pw;
            const uint16_t* r1 = r0 + pw;
            uint16_t* out = dst + y * nw;
            for (uint32_t x = 0; x < nw; x++) {
                uint32_t sx = x * 2u;
                uint16_t a = r0[sx], b = r0[sx + 1u], c0 = r1[sx], d = r1[sx + 1u];
                unsigned rr = ((a >> 11) + (b >> 11) + (c0 >> 11) + (d >> 11) + 2u) >> 2;
                unsigned gg = (((a >> 6) & 31u) + ((b >> 6) & 31u) + ((c0 >> 6) & 31u) + ((d >> 6) & 31u) + 2u) >> 2;
                unsigned bb = (((a >> 1) & 31u) + ((b >> 1) & 31u) + ((c0 >> 1) & 31u) + ((d >> 1) & 31u) + 2u) >> 2;
                out[x] = (uint16_t)((rr << 11) | (gg << 6) | (bb << 1) | 1u);
            }
        }
        m7_mips[lvl].px = dst;
        m7_mips[lvl].owned = dst;
        m7_mips[lvl].w = nw;
        m7_mips[lvl].h = nh;
        m7_mips[lvl].shift_w = (uint8_t)(m7_mips[lvl - 1].shift_w - 1u);
        m7_mip_count = lvl + 1;
    }
}

static void m7_ensure_sky_bands(const ConsoleImage* sky_img) {
    if (m7_cached_sky == sky_img->pixels &&
        m7_cached_sky_w == sky_img->width &&
        m7_cached_sky_h == sky_img->height) {
        return;
    }
    m7_cached_sky = sky_img->pixels;
    m7_cached_sky_w = sky_img->width;
    m7_cached_sky_h = sky_img->height;
    m7_sky_cut1 = -1;
    m7_sky_ocean = -1;
    if (sky_img->width < 16u || sky_img->height < 24u) return;

    int32_t sw = (int32_t)sky_img->width;
    int32_t sh = (int32_t)sky_img->height;
    int32_t y0 = sh >> 2;
    int32_t y1 = (sh * 55) / 100;
    for (int32_t y = y0; y <= y1; y++) {
        const uint16_t* row = sky_img->pixels + (uint32_t)y * (uint32_t)sw;
        uint16_t ref = row[0];
        int rr = (int)(ref >> 11), rg = (int)((ref >> 6) & 31u), rb = (int)((ref >> 1) & 31u);
        uint8_t flat = 1;
        for (int32_t x = 1; x < sw; x++) {
            uint16_t p = row[x];
            int dr = (int)(p >> 11) - rr;
            int dg = (int)((p >> 6) & 31u) - rg;
            int db = (int)((p >> 1) & 31u) - rb;
            if (dr < -1 || dr > 1 || dg < -1 || dg > 1 || db < -1 || db > 1) {
                flat = 0;
                break;
            }
        }
        if (flat) { m7_sky_cut1 = y; break; }
    }
    int32_t oy0 = (sh * 3) / 4;
    int32_t oy1 = (sh * 94) / 100;
    int32_t best_diff = 0, best_y = -1;
    for (int32_t y = oy0; y <= oy1; y++) {
        const uint16_t* prev = sky_img->pixels + (uint32_t)(y - 1) * (uint32_t)sw;
        const uint16_t* curr = sky_img->pixels + (uint32_t)y * (uint32_t)sw;
        int32_t diff = 0;
        for (int32_t x = 0; x < sw; x += 4) {
            uint16_t a = prev[x], b = curr[x];
            int dr = (int)(b >> 11) - (int)(a >> 11);
            int dg = (int)((b >> 6) & 31u) - (int)((a >> 6) & 31u);
            int db = (int)((b >> 1) & 31u) - (int)((a >> 1) & 31u);
            if (dr < 0) dr = -dr;
            if (dg < 0) dg = -dg;
            if (db < 0) db = -db;
            diff += dr + dg + db;
        }
        if (diff > best_diff) { best_diff = diff; best_y = y; }
    }
    int32_t samples = (sw + 3) / 4;
    if (best_y > 0 && best_diff > samples * 10) {
        m7_sky_ocean = best_y;
    }
    /* Compute atmospheric horizon haze tint from the flat sky band above the hills
     * (or bottom row blended toward pale sky blue when no flat band is detected). */
    {
        int32_t fog_y = (m7_sky_cut1 >= 0) ? m7_sky_cut1 : (sh / 3);
        const uint16_t* frow = sky_img->pixels + (uint32_t)fog_y * (uint32_t)sw;
        uint32_t sum_r = 0, sum_g = 0, sum_b = 0, cnt = 0;
        for (int32_t x = 0; x < sw; x += 2) {
            uint16_t p = frow[x];
            sum_r += (unsigned)(p >> 11);
            sum_g += (unsigned)((p >> 6) & 31u);
            sum_b += (unsigned)((p >> 1) & 31u);
            cnt++;
        }
        if (cnt > 0) {
            m7_sky_fog_r5 = sum_r / cnt;
            m7_sky_fog_g5 = sum_g / cnt;
            m7_sky_fog_b5 = sum_b / cnt;
        }
    }
}
#endif

static uint16_t m7_inv_dz_q16[256];
static uint8_t m7_inv_dz_ready = 0;

static void m7_ensure_inv_dz(void) {
    if (m7_inv_dz_ready) return;
    m7_inv_dz_q16[0] = 0;
    for (uint32_t k = 1; k < 256u; k++) {
        m7_inv_dz_q16[k] = (uint16_t)((65536u + (k >> 1)) / k);
    }
    m7_inv_dz_ready = 1u;
}

static inline uint16_t m7_pack_rgb565(uint16_t p) {
    unsigned r = p >> 11, g = (p >> 6) & 31u, b = (p >> 1) & 31u;
    return (uint16_t)((r << 11) | (g << 6) | ((g << 1) & 32u) | b);
}

static inline uint16_t m7_pack_bgr555(uint16_t p) {
    return (uint16_t)(0x8000u | ((p >> 11) & 31u) |
                      ((p >> 1) & 0x03E0u) | ((p << 9) & 0x7C00u));
}

void console_raster_mode7(ConsoleCanvas c, const ConsoleImage* floor_img,
                          const ConsoleImage* sky_img, int16_t cam_x, int16_t cam_y,
                          int16_t cam_a, int16_t zoom, int16_t sky_scroll,
                          int16_t horizon_y) {
    if (!c.pixels || !floor_img || !floor_img->pixels || !floor_img->width || !floor_img->height)
        return;

    int32_t w = (int32_t)c.width;
    int32_t h = (int32_t)c.height;
    int32_t half_w = w >> 1;
    if (half_w <= 0) return;
    int32_t horizon = m7_clamp_horizon((int32_t)horizon_y, h);
    uint8_t fmt = c.format;
    unsigned fog_r5 = 22u, fog_g5 = 26u, fog_b5 = 31u;

    /* --- Multi-band seam-free parallax sky above the horizon --- */
    if (sky_img && sky_img->pixels && sky_img->width > 0 && sky_img->height > 0) {
        int32_t sky_w = (int32_t)sky_img->width;
        int32_t sky_h = (int32_t)sky_img->height;
        const uint16_t* sky_px = sky_img->pixels;
#ifndef MACONDO_NO_MODE7_MIPS
        m7_ensure_sky_bands(sky_img);
        fog_r5 = m7_sky_fog_r5;
        fog_g5 = m7_sky_fog_g5;
        fog_b5 = m7_sky_fog_b5;
#else
        {
            uint16_t p = sky_px[(uint32_t)(sky_h - 1) * (uint32_t)sky_w];
            fog_r5 = p >> 11;
            fog_g5 = (p >> 6) & 31u;
            fog_b5 = (p >> 1) & 31u;
        }
#endif
        for (int32_t sy = 0; sy < horizon; sy++) {
            RASTER_AUDIO_PUMP(sy);
            int32_t row_y = (sy * sky_h) / horizon;
            if (row_y >= sky_h) row_y = sky_h - 1;
            int32_t band_scroll = sky_scroll;
#ifndef MACONDO_NO_MODE7_MIPS
            if (m7_sky_ocean >= 0 && row_y >= m7_sky_ocean) {
                band_scroll = sky_scroll;
            } else if (m7_sky_cut1 >= 0) {
                band_scroll = (row_y < m7_sky_cut1) ? (sky_scroll >> 3) : (sky_scroll >> 2);
            } else {
                band_scroll = sky_scroll >> 1;
            }
#endif
            int32_t base_tx = band_scroll % sky_w;
            if (base_tx < 0) base_tx += sky_w;
            const uint16_t* srow = sky_px + (uint32_t)row_y * (uint32_t)sky_w;
            uint16_t* drow = c.pixels + (uint32_t)sy * c.stride;
            int32_t tx = base_tx;
            if (fmt == CONSOLE_RGB565) {
                for (int32_t sx = 0; sx < w; sx++) {
                    drow[sx] = m7_pack_rgb565(srow[tx]);
                    if (++tx >= sky_w) tx = 0;
                }
            } else if (fmt == CONSOLE_BGR555) {
                for (int32_t sx = 0; sx < w; sx++) {
                    drow[sx] = m7_pack_bgr555(srow[tx]);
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

    /* --- Mipmapped Q16.16 perspective Mode 7 ground plane --- */
#ifndef MACONDO_NO_MODE7_MIPS
    m7_ensure_mips(floor_img);
#endif
    m7_ensure_inv_dz();
    int32_t s12, c12;
#if defined(__SH4__) && defined(__SH4_SINGLE_ONLY__)
    {
        uint32_t uangle = (uint32_t)((int32_t)cam_a * 65536 / 360) & 0xFFFFu;
        register float fsin __asm__("fr0");
        register float fcos __asm__("fr1");
        __asm__ volatile("lds %2, fpul; fsca fpul, dr0"
                         : "=f"(fsin), "=f"(fcos) : "r"(uangle) : "fpul");
        s12 = (int32_t)(fsin * 4096.0f);
        c12 = (int32_t)(fcos * 4096.0f);
    }
#else
    s12 = m7_sin_q12((int32_t)cam_a);
    c12 = m7_cos_q12((int32_t)cam_a);
#endif

    int32_t fx = c12;
    int32_t fy = s12;
    int32_t rx = -fy;
    int32_t ry = fx;

#if defined(MACONDO_NATIVE_GW_STM32) || defined(MACONDO_NATIVE_NGAGE) || defined(MACONDO_NATIVE_FMTOWNS)
    uint8_t world_shift = (floor_img->native_tile <= 3u) ? (uint8_t)floor_img->native_tile : 0u;
#else
    uint8_t world_shift = 0u;
#endif
    int32_t proj = m7_proj_for_zoom((int32_t)zoom) >> world_shift;

    uint16_t grass_a_canon = (uint16_t)(((M7_GRASS_A_R >> 3) << 11) |
                                        ((M7_GRASS_A_G >> 3) << 6) |
                                        ((M7_GRASS_A_B >> 3) << 1) | 1u);
    uint16_t grass_b_canon = (uint16_t)(((M7_GRASS_B_R >> 3) << 11) |
                                        ((M7_GRASS_B_G >> 3) << 6) |
                                        ((M7_GRASS_B_B >> 3) << 1) | 1u);
    uint16_t grass_a = encode(grass_a_canon, fmt);
    uint16_t grass_b = encode(grass_b_canon, fmt);
    uint8_t oob_mode = m7_opt_oob;
    int32_t fog_strength = (int32_t)m7_opt_fog_strength;
    int32_t fog_rows = (int32_t)m7_opt_fog_rows;
    int64_t cx_q16 = ((int64_t)cam_x << 16) >> world_shift;
    int64_t cy_q16 = ((int64_t)cam_y << 16) >> world_shift;
    int32_t prev_dist_q4 = 0;

#if defined(__BYTE_ORDER__) && (__BYTE_ORDER__ == __ORDER_BIG_ENDIAN__)
#define MACO_PACK_U16_PAIR(p0, p1) (((uint32_t)(uint16_t)(p0) << 16) | (uint32_t)(uint16_t)(p1))
#else
#define MACO_PACK_U16_PAIR(p0, p1) ((uint32_t)(uint16_t)(p0) | ((uint32_t)(uint16_t)(p1) << 16))
#endif

    for (int32_t sy = horizon; sy < h; sy++) {
        RASTER_AUDIO_PUMP(sy);
#ifdef MACONDO_NATIVE_NDS
        /* Uniform 2x2 Mode 7 ground (160x82 -> 320x164, still sharper than
           Genesis H32's 128x72) cuts ARM9 software raster cost by ~4x while
           keeping sky, sprites, and shadowed HUD text at full native resolution. */
        if (((sy - horizon) & 1) && sy > horizon) {
            const uint32_t* pr32 = (const uint32_t*)(const void*)(c.pixels + (uint32_t)(sy - 1) * c.stride);
            uint32_t* dr32 = (uint32_t*)(void*)(c.pixels + (uint32_t)sy * c.stride);
            for (int32_t sx = 0; sx < half_w; sx++) dr32[sx] = pr32[sx];
            continue;
        }
#endif
        int32_t dz = sy - horizon + 1;
        int32_t dist_q4;
        if (dz > 0 && dz < 256 && proj <= 16383) {
            dist_q4 = (int32_t)(((int64_t)(proj << 4) * (int64_t)m7_inv_dz_q16[dz]) >> 16);
        } else {
            dist_q4 = (proj << 4) / dz;
        }
        int32_t step_v_q4 = (prev_dist_q4 > dist_q4) ? (prev_dist_q4 - dist_q4) : dist_q4;
        prev_dist_q4 = dist_q4;
        int32_t step_q16 = (dist_q4 << 12) / half_w;
        int32_t step_v_q16 = (step_v_q4 < 524287) ? (step_v_q4 << 12) : 0x7FFFFFFF;
        int32_t step_x = (int32_t)(((int64_t)rx * (int64_t)dist_q4) / (int64_t)half_w);
        int32_t step_y = (int32_t)(((int64_t)ry * (int64_t)dist_q4) / (int64_t)half_w);
        int64_t wx64 = cx_q16 + (int64_t)fx * (int64_t)dist_q4 - (int64_t)step_x * (int64_t)half_w;
        int64_t wy64 = cy_q16 + (int64_t)fy * (int64_t)dist_q4 - (int64_t)step_y * (int64_t)half_w;

        const uint16_t* floor_px = floor_img->pixels;
        uint32_t fw = floor_img->width;
        uint32_t fh = floor_img->height;
        uint8_t shift_w = 0;
        int chk_shift = 4;
#ifndef MACONDO_NO_MODE7_MIPS
        int lvl = m7_select_mip_aniso(step_q16, step_v_q16, m7_mip_count);
        floor_px = m7_mips[lvl].px;
        fw = m7_mips[lvl].w;
        fh = m7_mips[lvl].h;
        shift_w = m7_mips[lvl].shift_w;
        if (lvl > 0) {
            wx64 >>= lvl;
            wy64 >>= lvl;
            step_x >>= lvl;
            step_y >>= lvl;
            chk_shift = (lvl < 4) ? (4 - lvl) : 0;
        }
#else
        if ((fw & (fw - 1u)) == 0u) {
            uint32_t tmp_w = fw;
            while (tmp_w > 1u) { tmp_w >>= 1; shift_w++; }
        }
#endif
        int32_t wx = (int32_t)wx64;
        int32_t wy = (int32_t)wy64;
        uint8_t is_pow2_wh = (shift_w > 0u) && ((fh & (fh - 1u)) == 0u);
        uint32_t mask_x = fw - 1u;
        uint32_t mask_y = fh - 1u;
        uint16_t* drow = c.pixels + (uint32_t)sy * c.stride;

        if (oob_mode == M7_OOB_WRAP && is_pow2_wh) {
            /* Branchless infinite repeating floor for power-of-2 textures. */
            uint8_t aligned32 = (!(((uintptr_t)drow) & 3u) && !(w & 1));
            if (fmt == CONSOLE_RGBA5551 && aligned32) {
                uint32_t* d32 = (uint32_t*)(void*)drow;
                for (int32_t sx = 0; sx < half_w; sx++) {
                    uint16_t p0 = floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)];
                    wx += step_x; wy += step_y;
                    uint16_t p1 = floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)];
                    wx += step_x; wy += step_y;
                    d32[sx] = MACO_PACK_U16_PAIR(p0, p1);
                }
            } else if (fmt == CONSOLE_RGB565 && aligned32) {
                uint32_t* d32 = (uint32_t*)(void*)drow;
                for (int32_t sx = 0; sx < half_w; sx++) {
                    uint16_t p0 = m7_pack_rgb565(floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)]);
                    wx += step_x; wy += step_y;
                    uint16_t p1 = m7_pack_rgb565(floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)]);
                    wx += step_x; wy += step_y;
                    d32[sx] = MACO_PACK_U16_PAIR(p0, p1);
                }
            } else if (fmt == CONSOLE_BGR555 && aligned32) {
                uint32_t* d32 = (uint32_t*)(void*)drow;
                for (int32_t sx = 0; sx < half_w; sx++) {
                    uint16_t p0 = m7_pack_bgr555(floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)]);
                    wx += step_x; wy += step_y;
                    uint16_t p1 = m7_pack_bgr555(floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)]);
                    wx += step_x; wy += step_y;
                    d32[sx] = MACO_PACK_U16_PAIR(p0, p1);
                }
            } else {
                for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                    uint16_t p = floor_px[((((uint32_t)wy >> 16) & mask_y) << shift_w) + (((uint32_t)wx >> 16) & mask_x)];
                    drow[sx] = encode(p, fmt);
                }
            }
        } else if (shift_w > 0u) {
            /* Analytic horizontal span clipping splits each row into:
             *   [0, xin0) out-of-bounds | [xin0, xin1) branchless fast loop | [xin1, w) OOB */
            int32_t xin0 = 0, xin1 = w;
            int has_in = m7_clip_axis_q16(wx64, (int64_t)step_x, (int64_t)fw << 16, &xin0, &xin1) &&
                         m7_clip_axis_q16(wy64, (int64_t)step_y, (int64_t)fh << 16, &xin0, &xin1);
            if (!has_in) { xin0 = w; xin1 = w; }
            int64_t oob_wx = wx64, oob_wy = wy64;

#define M7_OOB_PIXEL(ix_v, iy_v) \
    ((oob_mode == M7_OOB_COLOR) ? grass_a : (m7_checker_is_b((ix_v), (iy_v), chk_shift) ? grass_b : grass_a))

            if (fmt == CONSOLE_RGBA5551) {
                int32_t sx = 0;
                for (; sx < xin0; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
                wx = (int32_t)oob_wx; wy = (int32_t)oob_wy;
                if ((sx & 1) && sx < xin1) {
                    drow[sx] = floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)];
                    wx += step_x; wy += step_y; sx++;
                }
                if (!(((uintptr_t)drow) & 3u)) {
                    uint32_t* d32 = (uint32_t*)(void*)(drow + sx);
                    int32_t pairs = (xin1 - sx) >> 1;
                    for (int32_t p = 0; p < pairs; p++) {
                        uint16_t p0 = floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)];
                        wx += step_x; wy += step_y;
                        uint16_t p1 = floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)];
                        wx += step_x; wy += step_y;
                        d32[p] = MACO_PACK_U16_PAIR(p0, p1);
                    }
                    sx += pairs << 1;
                }
                for (; sx < xin1; sx++, wx += step_x, wy += step_y) {
                    drow[sx] = floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)];
                }
                oob_wx = wx64 + (int64_t)sx * (int64_t)step_x;
                oob_wy = wy64 + (int64_t)sx * (int64_t)step_y;
                for (; sx < w; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
            } else if (fmt == CONSOLE_RGB565) {
                int32_t sx = 0;
                for (; sx < xin0; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
                wx = (int32_t)oob_wx; wy = (int32_t)oob_wy;
                if ((sx & 1) && sx < xin1) {
                    drow[sx] = m7_pack_rgb565(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                    wx += step_x; wy += step_y; sx++;
                }
                if (!(((uintptr_t)drow) & 3u)) {
                    uint32_t* d32 = (uint32_t*)(void*)(drow + sx);
                    int32_t pairs = (xin1 - sx) >> 1;
                    for (int32_t p = 0; p < pairs; p++) {
                        uint16_t o0 = m7_pack_rgb565(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                        wx += step_x; wy += step_y;
                        uint16_t o1 = m7_pack_rgb565(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                        wx += step_x; wy += step_y;
                        d32[p] = MACO_PACK_U16_PAIR(o0, o1);
                    }
                    sx += pairs << 1;
                }
                for (; sx < xin1; sx++, wx += step_x, wy += step_y) {
                    drow[sx] = m7_pack_rgb565(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                }
                oob_wx = wx64 + (int64_t)sx * (int64_t)step_x;
                oob_wy = wy64 + (int64_t)sx * (int64_t)step_y;
                for (; sx < w; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
            } else if (fmt == CONSOLE_BGR555) {
#ifdef MACONDO_NATIVE_NDS
                if (!(((uintptr_t)drow) & 3u) && !(w & 1)) {
                    uint32_t* d32 = (uint32_t*)(void*)drow;
                    int32_t step_x2 = step_x << 1;
                    int32_t step_y2 = step_y << 1;
                    if (xin0 == 0 && xin1 == w) {
                        for (int32_t sx = 0; sx < half_w; sx++) {
                            uint16_t o0 = m7_pack_bgr555(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                            d32[sx] = MACO_PACK_U16_PAIR(o0, o0);
                            wx += step_x2; wy += step_y2;
                        }
                    } else {
                        for (int32_t sx = 0; sx < half_w; sx++) {
                            int32_t ix = (int32_t)(oob_wx >> 16), iy = (int32_t)(oob_wy >> 16);
                            uint16_t o0 = (((uint32_t)ix < fw) && ((uint32_t)iy < fh))
                                ? m7_pack_bgr555(floor_px[((uint32_t)iy << shift_w) + (uint32_t)ix])
                                : M7_OOB_PIXEL(ix, iy);
                            d32[sx] = MACO_PACK_U16_PAIR(o0, o0);
                            oob_wx += step_x2; oob_wy += step_y2;
                        }
                    }
                } else
#endif
                {
                    int32_t sx = 0;
                    for (; sx < xin0; sx++, oob_wx += step_x, oob_wy += step_y) {
                        drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                    }
                    wx = (int32_t)oob_wx; wy = (int32_t)oob_wy;
                    if ((sx & 1) && sx < xin1) {
                        drow[sx] = m7_pack_bgr555(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                        wx += step_x; wy += step_y; sx++;
                    }
                    if (!(((uintptr_t)drow) & 3u)) {
                        uint32_t* d32 = (uint32_t*)(void*)(drow + sx);
                        int32_t pairs = (xin1 - sx) >> 1;
                        for (int32_t p = 0; p < pairs; p++) {
                            uint16_t o0 = m7_pack_bgr555(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                            wx += step_x; wy += step_y;
                            uint16_t o1 = m7_pack_bgr555(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                            wx += step_x; wy += step_y;
                            d32[p] = MACO_PACK_U16_PAIR(o0, o1);
                        }
                        sx += pairs << 1;
                    }
                    for (; sx < xin1; sx++, wx += step_x, wy += step_y) {
                        drow[sx] = m7_pack_bgr555(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)]);
                    }
                    oob_wx = wx64 + (int64_t)sx * (int64_t)step_x;
                    oob_wy = wy64 + (int64_t)sx * (int64_t)step_y;
                    for (; sx < w; sx++, oob_wx += step_x, oob_wy += step_y) {
                        drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                    }
                }
            } else {
                int32_t sx = 0;
                for (; sx < xin0; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
                wx = (int32_t)oob_wx; wy = (int32_t)oob_wy;
                for (; sx < xin1; sx++, wx += step_x, wy += step_y) {
                    drow[sx] = encode(floor_px[(((uint32_t)wy >> 16) << shift_w) + ((uint32_t)wx >> 16)], fmt);
                }
                oob_wx = wx64 + (int64_t)sx * (int64_t)step_x;
                oob_wy = wy64 + (int64_t)sx * (int64_t)step_y;
                for (; sx < w; sx++, oob_wx += step_x, oob_wy += step_y) {
                    drow[sx] = M7_OOB_PIXEL((int32_t)(oob_wx >> 16), (int32_t)(oob_wy >> 16));
                }
            }
#undef M7_OOB_PIXEL
        } else {
            for (int32_t sx = 0; sx < w; sx++, wx += step_x, wy += step_y) {
                int32_t ix = wx >> 16, iy = wy >> 16;
                if (oob_mode == M7_OOB_WRAP) {
                    ix %= (int32_t)fw; if (ix < 0) ix += (int32_t)fw;
                    iy %= (int32_t)fh; if (iy < 0) iy += (int32_t)fh;
                    drow[sx] = encode(floor_px[(uint32_t)iy * fw + (uint32_t)ix], fmt);
                } else if (((uint32_t)ix < fw) && ((uint32_t)iy < fh)) {
                    drow[sx] = encode(floor_px[(uint32_t)iy * fw + (uint32_t)ix], fmt);
                } else {
                    drow[sx] = (oob_mode == M7_OOB_COLOR)
                        ? grass_a
                        : (m7_checker_is_b(ix, iy, chk_shift) ? grass_b : grass_a);
                }
            }
        }

        /* Subtle atmospheric horizon fog band (only touches first fog_rows scanlines). */
        if (fog_strength > 0 && dz <= fog_rows) {
            unsigned fa = (unsigned)m7_fog_alpha_q8(dz, fog_rows, fog_strength);
            if (fa > 0u) {
                unsigned ia = 255u - fa;
                if (fmt == CONSOLE_RGBA5551) {
                    for (int32_t sx = 0; sx < w; sx++) {
                        drow[sx] = m7_blend_rgb5551(drow[sx], fog_r5, fog_g5, fog_b5, fa, ia);
                    }
                } else {
                    for (int32_t sx = 0; sx < w; sx++) {
                        uint16_t dp = decode(drow[sx], fmt);
                        drow[sx] = encode(m7_blend_rgb5551(dp, fog_r5, fog_g5, fog_b5, fa, ia), fmt);
                    }
                }
            }
        }
    }
}

void console_raster_clear(ConsoleCanvas c, uint8_t red, uint8_t green, uint8_t blue) {
    if (!c.pixels) return;
    if (c.format != CONSOLE_RGBA5551 && c.format != CONSOLE_RGB565 &&
        c.format != CONSOLE_BGR555 && c.format != CONSOLE_RBG556 &&
        c.format != CONSOLE_GRB555 && c.format != CONSOLE_RGB555) return;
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
