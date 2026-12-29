/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Virtual Boy (NEC V810) native backend. GPL-2.0.
 *
 * Software rendering into a 320x224 8-bit shade buffer placed in the unused
 * upper VIP memory area (0x00020000..0x000317FF), converted each frame to
 * 384x224 2bpp column-major frame buffers (left/right, buffers 0/1) centered
 * horizontally.  Four brightness levels map to BRTA/BRTB/BRTC.
 * Input uses the hardware gamepad serial read (SCR/SDLR/SDHR) and sound is
 * handled by the VSU tone driver in audio.c. */
#include <stdint.h>
#include <stddef.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#include "../../hal/hal_gfx.h"
#include "maco_rt.h"
#include "game_console_font.h"

#define VB_SCREEN_W 384u
#define VB_SCREEN_H 224u
#define VB_VIEW_W   320u
#define VB_VIEW_H   224u
#define VB_VIEW_X   32u
#define VB_VIEW_Y   0u

/* Scratch space in VIP memory (normally background-map RAM). */
#define VB_CHUNKY_ADDR 0x00020000u
#define VB_LUT_ADDR    0x00032000u

/* VIP I/O registers (halfword access required). */
#define VIP_REGS ((volatile uint16_t *)0x0005F800u)
#define VIP_INTPND  (0x00u / 2u)
#define VIP_INTENB  (0x02u / 2u)
#define VIP_INTCLR  (0x04u / 2u)
#define VIP_DPSTTS  (0x20u / 2u)
#define VIP_DPCTRL  (0x22u / 2u)
#define VIP_BRTA    (0x24u / 2u)
#define VIP_BRTB    (0x26u / 2u)
#define VIP_BRTC    (0x28u / 2u)
#define VIP_REST    (0x2Au / 2u)
#define VIP_FRMCYC  (0x2Eu / 2u)
#define VIP_XPSTTS  (0x40u / 2u)
#define VIP_XPCTRL  (0x42u / 2u)
#define VIP_GPLT0   (0x60u / 2u)
#define VIP_BKCOL   (0x70u / 2u)

#define VIP_DPCTRL_LOCK  0x0400u
#define VIP_DPCTRL_SYNCE 0x0200u
#define VIP_DPCTRL_RE    0x0100u
#define VIP_DPCTRL_DISP  0x0002u

/* General hardware registers at 0x02000000 (bytes spaced 4 bytes apart). */
#define HW_SDLR (*(volatile uint8_t *)0x02000010u)
#define HW_SDHR (*(volatile uint8_t *)0x02000014u)
#define HW_SCR  (*(volatile uint8_t *)0x02000028u)
#define SCR_INTDIS 0x80u
#define SCR_HW     0x04u
#define SCR_STAT   0x02u

#define PAD_LU 0x0800u
#define PAD_LD 0x0400u
#define PAD_LL 0x0200u
#define PAD_LR 0x0100u
#define PAD_RU 0x0040u
#define PAD_RR 0x0080u
#define PAD_RL 0x4000u
#define PAD_RD 0x8000u
#define PAD_A  0x0004u
#define PAD_B  0x0008u
#define PAD_LT 0x0020u
#define PAD_RT 0x0010u
#define PAD_STA 0x1000u
#define PAD_SEL 0x2000u

static uint8_t *const chunky = (uint8_t *)VB_CHUNKY_ADDR;
static const uint8_t *const shade_lut = (const uint8_t *)VB_LUT_ADDR;
static uint16_t frame_clock;
static uint8_t brightness_keep = 255;

static const uint8_t vb_col_table[128] = {
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE,
    0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xFE, 0xE0, 0xBC,
    0xA6, 0x96, 0x8A, 0x82, 0x7A, 0x74, 0x6E, 0x6A,
    0x66, 0x62, 0x60, 0x5C, 0x5A, 0x58, 0x56, 0x54,
    0x52, 0x50, 0x50, 0x4E, 0x4C, 0x4C, 0x4A, 0x4A,
    0x48, 0x48, 0x46, 0x46, 0x46, 0x44, 0x44, 0x44,
    0x42, 0x42, 0x42, 0x40, 0x40, 0x40, 0x40, 0x40,
    0x3E, 0x3E, 0x3E, 0x3E, 0x3E, 0x3E, 0x3E, 0x3C,
    0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C,
    0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C
};

static void set_brightness(uint8_t keep) {
    brightness_keep = keep;
    uint16_t a = (uint16_t)((32u * keep + 127u) / 255u);
    uint16_t b = (uint16_t)((64u * keep + 127u) / 255u);
    uint16_t c = (uint16_t)((96u * keep + 127u) / 255u);
    VIP_REGS[VIP_BRTA] = a;
    VIP_REGS[VIP_BRTB] = b;
    VIP_REGS[VIP_BRTC] = c;
}

static void clear_frame_buffers(void) {
    volatile uint16_t *fb = (volatile uint16_t *)0x00000000u;
    for (unsigned i = 0; i < 0x18000u / 4u; i++) ((volatile uint32_t *)fb)[i] = 0;
}

static void build_lut(void) {
    uint8_t *lut = (uint8_t *)VB_LUT_ADDR;
    for (unsigned i = 0; i < 32768u; i++) {
        unsigned r = (i >> 10) & 31u;
        unsigned g = (i >> 5) & 31u;
        unsigned b = i & 31u;
        unsigned lum = r * 3u + g * 6u + b;
        uint8_t shade;
        if (lum < 15u) shade = 0;
        else if (lum >= 245u) shade = 3;
        else if (b > r + 6u && lum > 160u) shade = 1;
        else if (lum >= 90u) shade = 2;
        else shade = 1;
        lut[i] = shade;
    }
}

void console_video_init(void) {
    VIP_REGS[VIP_INTENB] = 0;
    VIP_REGS[VIP_INTCLR] = 0xE01Fu;
    VIP_REGS[VIP_XPCTRL] = 0x0001u; /* keep VIP drawing disabled (XPRST) */
    VIP_REGS[VIP_DPCTRL] = 0x0101u;
    VIP_REGS[VIP_REST] = 0;
    VIP_REGS[VIP_FRMCYC] = 0;
    VIP_REGS[VIP_BKCOL] = 0;

    /* Install the default 256-entry column table for both eyes. */
    volatile uint16_t *ct = (volatile uint16_t *)0x0003DC00u;
    for (unsigned i = 0; i < 128u; i++) {
        uint16_t v = vb_col_table[i];
        ct[i] = v;
        ct[i + 256u] = v;
        uint16_t rv = vb_col_table[127u - i];
        ct[i + 128u] = rv;
        ct[i + 384u] = rv;
    }

    build_lut();
    for (unsigned i = 0; i < (VB_VIEW_W * VB_VIEW_H) / 4u; i++)
        ((uint32_t *)chunky)[i] = 0;
    clear_frame_buffers();

    VIP_REGS[VIP_DPCTRL] = VIP_DPCTRL_SYNCE | VIP_DPCTRL_RE | VIP_DPCTRL_DISP;
    VIP_REGS[VIP_DPCTRL] = 0x0702u;
    set_brightness(255);
}

void console_video_shutdown(void) {
    VIP_REGS[VIP_DPCTRL] = 0;
    VIP_REGS[VIP_XPCTRL] = 0x0001u;
}

void console_video_begin(void) {
    uint32_t *p = (uint32_t *)chunky;
    for (unsigned i = 0; i < (VB_VIEW_W * VB_VIEW_H) / 4u; i++) p[i] = 0;
}

void console_video_map(const ConsoleImage *image, int16_t scroll) {
    if (!image || !image->pixels || image->width < VB_VIEW_W) return;
    int s = scroll;
    int max_scroll = (int)image->width - (int)VB_VIEW_W;
    if (s < 0) s = 0;
    if (s > max_scroll) s = max_scroll;
    const uint16_t *src = image->pixels + s;
    unsigned stride = image->width;
    for (unsigned row = 0; row < VB_VIEW_H; row++) {
        int sy = (int)MACO_CAM_Y + (int)row;
        uint8_t *dst = chunky + row * VB_VIEW_W;
        if (sy < 0 || sy >= (int)image->height) {
            for (unsigned x = 0; x < VB_VIEW_W; x++) dst[x] = 0;
        } else {
            const uint16_t *sp = src + (unsigned)sy * stride;
            for (unsigned x = 0; x < VB_VIEW_W; x++)
                dst[x] = shade_lut[sp[x] >> 1];
        }
    }
}

void console_video_image(const ConsoleImage *image, uint16_t sx, uint16_t sy,
                         uint16_t width, uint16_t height, int16_t x, int16_t y,
                         uint8_t flip) {
    if (!image || !image->pixels || !width || !height) return;
    if ((uint32_t)sx + width > image->width || (uint32_t)sy + height > image->height) return;
    int left = x < 0 ? -x : 0;
    int top = y < 0 ? -y : 0;
    int right = (int)x + (int)width > (int)VB_VIEW_W ? (int)VB_VIEW_W - x : (int)width;
    int bottom = (int)y + (int)height > (int)VB_VIEW_H ? (int)VB_VIEW_H - y : (int)height;
    if (left >= right || top >= bottom) return;
    unsigned stride = image->width;
    const uint16_t *src = image->pixels;
    for (int dy = top; dy < bottom; dy++) {
        unsigned py = (flip & 2u) ? (unsigned)(height - 1 - dy) : (unsigned)dy;
        const uint16_t *srow = src + (uint32_t)(sy + py) * stride;
        uint8_t *drow = chunky + (uint32_t)(y + dy) * VB_VIEW_W;
        if (flip == 0) {
            for (int dx = left; dx < right; dx++) {
                uint16_t p = srow[sx + (unsigned)dx];
                if (p != 0) drow[x + dx] = shade_lut[p >> 1];
            }
        } else {
            for (int dx = left; dx < right; dx++) {
                unsigned px = (flip & 1u) ? (unsigned)(width - 1 - dx) : (unsigned)dx;
                uint16_t p = srow[sx + px];
                if (p != 0) drow[x + dx] = shade_lut[p >> 1];
            }
        }
    }
}

void console_video_text(const char *text, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    if (!text) return;
    while (*text && x < (int)VB_VIEW_W) {
        const unsigned char *glyph = console_font[(unsigned char)*text++ & 127u];
        for (unsigned row = 0; row < 8u; row++) {
            int py = y + (int)row;
            if (py < 0 || py >= (int)VB_VIEW_H) continue;
            unsigned bits = glyph[row];
            if (!bits) continue;
            uint8_t *drow = chunky + (unsigned)py * VB_VIEW_W;
            for (unsigned col = 0; col < 8u; col++) {
                int px = x + (int)col;
                if (px < 0 || px >= (int)VB_VIEW_W) continue;
                if (bits & (0x80u >> col)) drow[px] = 3;
            }
        }
        x = (int16_t)(x + 8);
    }
}

void console_video_overlay(uint8_t red, uint8_t green, uint8_t blue, uint8_t alpha) {
    (void)red; (void)green; (void)blue;
    uint8_t keep = (uint8_t)(255u - alpha);
    if (keep != brightness_keep) set_brightness(keep);
}

void console_video_present(void) {
    volatile uint16_t *fb0 = (volatile uint16_t *)0x00000000u;
    volatile uint16_t *fb1 = (volatile uint16_t *)0x00008000u;
    volatile uint16_t *fb2 = (volatile uint16_t *)0x00010000u;
    volatile uint16_t *fb3 = (volatile uint16_t *)0x00018000u;

    /* Only the centered 320 columns are modified; the 32-pixel borders were
     * cleared at init and stay black. */
    for (unsigned x = 0; x < VB_VIEW_W; x++) {
        const uint8_t *col = chunky + x;
        unsigned dst_x = VB_VIEW_X + x;
        volatile uint16_t *d0 = fb0 + dst_x * 32u;
        volatile uint16_t *d1 = fb1 + dst_x * 32u;
        volatile uint16_t *d2 = fb2 + dst_x * 32u;
        volatile uint16_t *d3 = fb3 + dst_x * 32u;
        for (unsigned band = 0; band < 28u; band++) {
            const uint8_t *c = col + band * 8u * VB_VIEW_W;
            uint16_t v = (uint16_t)c[0 * VB_VIEW_W];
            v |= (uint16_t)c[1 * VB_VIEW_W] << 2;
            v |= (uint16_t)c[2 * VB_VIEW_W] << 4;
            v |= (uint16_t)c[3 * VB_VIEW_W] << 6;
            v |= (uint16_t)c[4 * VB_VIEW_W] << 8;
            v |= (uint16_t)c[5 * VB_VIEW_W] << 10;
            v |= (uint16_t)c[6 * VB_VIEW_W] << 12;
            v |= (uint16_t)c[7 * VB_VIEW_W] << 14;
            d0[band] = v;
            d1[band] = v;
            d2[band] = v;
            d3[band] = v;
        }
    }
    frame_clock++;
}

uint16_t console_input_poll_ex(void) {
    /* Hardware button read: set K-Int-Inh, trigger HW-SI, wait for SI-Stat
     * to clear, then combine SDHR:SDLR. */
    HW_SCR = (uint8_t)(SCR_INTDIS | SCR_HW);
    unsigned timeout = 20000u;
    while ((HW_SCR & SCR_STAT) && --timeout) { }
    uint16_t pad = (uint16_t)(HW_SDLR | ((uint16_t)HW_SDHR << 8));
    uint16_t keys = 0;
    if (pad & (PAD_LU | PAD_RU)) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad & (PAD_LD | PAD_RD)) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad & (PAD_LL | PAD_RL)) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad & (PAD_LR | PAD_RR)) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad & (PAD_A | PAD_B | PAD_LT | PAD_RT)) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (pad & PAD_STA) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (pad & PAD_SEL) keys |= (uint16_t)(1u << HAL_KEY_ESC | 1u << HAL_KEY_SELECT);
    if (pad & PAD_RU)  keys |= (uint16_t)(1u << HAL_KEY_X);
    if (pad & PAD_RL)  keys |= (uint16_t)(1u << HAL_KEY_Y);
    if (pad & PAD_LT)  keys |= (uint16_t)(1u << HAL_KEY_L);
    if (pad & PAD_RT)  keys |= (uint16_t)(1u << HAL_KEY_R);
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) { return frame_clock; }
uint16_t console_clock_hz(void) { return 50u; }

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {0, 0, 0, 0, 0};
    return canvas;
}

int main(void) {
    maco_run();
    return 0;
}
