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
