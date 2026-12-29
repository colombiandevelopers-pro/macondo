/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation Vita (ARMv7-A, SceDisplay/SceCtrl) backend. GPL-2.0.
 * The game draws into a 320x240 RGB565 software canvas (native RGB565 maps,
 * RGBA5551 sprites converted by the shared rasterizer). Each present scales the
 * canvas 2x (640x480) centred on the 960x544 A8B8G8R8 display framebuffer with
 * black pillarbox/letterbox borders and waits for the next vblank.
 * Input uses SceCtrl (D-pad, Cross=FIRE, Start=ENTER, Circle/Square=ESC);
 * audio lives in audio.c. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <psp2/display.h>
#include <psp2/ctrl.h>
#include <psp2/power.h>
#include <psp2/kernel/sysmem.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "../../hal/hal_gfx.h"

#define VITA_CANVAS_W 320u
#define VITA_CANVAS_H 240u
#define VITA_CANVAS_PIXELS (VITA_CANVAS_W * VITA_CANVAS_H)
#define VITA_SCREEN_W 960u
#define VITA_SCREEN_H 544u
#define VITA_SCALE 2u
#define VITA_XOFF ((VITA_SCREEN_W - VITA_CANVAS_W * VITA_SCALE) / 2u)
#define VITA_YOFF ((VITA_SCREEN_H - VITA_CANVAS_H * VITA_SCALE) / 2u)
#define VITA_FB_BYTES (VITA_SCREEN_W * VITA_SCREEN_H * 4u)

static uint16_t canvas[VITA_CANVAS_PIXELS] __attribute__((aligned(64)));
static uint32_t *framebuffer[2];
static uint8_t cur_fb;
static SceUID framebuffer_block = -1;
static uint32_t fallback_framebuffer[VITA_SCREEN_W * VITA_SCREEN_H] __attribute__((aligned(64)));
static uint16_t frame_clock;
static bool video_ok;
static bool was_video_frame;
static bool pad_ready;
static uint32_t scanline[VITA_CANVAS_W * VITA_SCALE];
#ifdef MACONDO_HAS_VIDEO
static uint32_t video_ram_pixels[VITA_SCREEN_W * VITA_SCREEN_H] __attribute__((aligned(64)));
static uint16_t prev_video_canvas[VITA_CANVAS_PIXELS] __attribute__((aligned(64)));
static uint32_t last_video_gen;
static uint16_t last_video_w;
static uint16_t last_video_h;
static uint8_t prev_hud_valid;
static uint8_t video_fb_dirty[2];
static uint16_t video_x_lut[VITA_SCREEN_W];
static uint16_t video_x_lut_dw;
static uint16_t video_x_lut_vw;
#endif

static void vita_video_setup(void)
{
    unsigned i;

    framebuffer_block = sceKernelAllocMemBlock(
        "macondo_fb", SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW, VITA_FB_BYTES * 2u, NULL);
    if (framebuffer_block >= 0) {
        void *base = NULL;
        if (sceKernelGetMemBlockBase(framebuffer_block, &base) >= 0 && base) {
            framebuffer[0] = (uint32_t *)base;
            framebuffer[1] = (uint32_t *)((uint8_t *)base + VITA_FB_BYTES);
        }
    }
    if (!framebuffer[0]) {
        framebuffer[0] = fallback_framebuffer;
        framebuffer[1] = fallback_framebuffer;
    }
    /* Borders are initialized once; presents only rewrite the active viewport. */
    for (i = 0; i < VITA_SCREEN_W * VITA_SCREEN_H; ++i) {
        framebuffer[0][i] = 0xFF000000u;
        framebuffer[1][i] = 0xFF000000u;
    }
    cur_fb = 0;
    video_ok = true;
}

void console_video_init(void)
{
    memset(canvas, 0, sizeof(canvas));
    memset(scanline, 0, sizeof(scanline));
    frame_clock = 0;
    video_ok = false;
    framebuffer[0] = NULL;
    framebuffer[1] = NULL;
    cur_fb = 0;
    pad_ready = (sceCtrlSetSamplingMode(SCE_CTRL_MODE_ANALOG) >= 0);
    was_video_frame = false;
    /* Raise Vita clocks from default 333 MHz for smooth software MPEG-1 decode. */
    (void)scePowerSetArmClockFrequency(444);
    (void)scePowerSetBusClockFrequency(222);
    (void)scePowerSetGpuClockFrequency(222);
    vita_video_setup();
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
    macondo_video_set_output_format(CONSOLE_ABGR8888);
#endif
}

void console_video_shutdown(void)
{
    if (video_ok)
        sceDisplaySetFrameBuf(NULL, SCE_DISPLAY_SETBUF_IMMEDIATE);
    video_ok = false;
    if (framebuffer_block >= 0) {
        sceKernelFreeMemBlock(framebuffer_block);
        framebuffer_block = -1;
        framebuffer[0] = NULL;
        framebuffer[1] = NULL;
    }
}

void console_video_begin(void)
{
    memset(canvas, 0, sizeof(canvas));
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = canvas;
    c.width = VITA_CANVAS_W;
    c.height = VITA_CANVAS_H;
    c.stride = VITA_CANVAS_W;
    c.format = CONSOLE_RGB565;
    return c;
}

static inline uint32_t expand5(unsigned v)
{
    return (v << 3) | (v >> 2);
}

static inline uint32_t expand6(unsigned v)
{
    return (v << 2) | (v >> 4);
}

void console_video_present(void)
{
    SceDisplayFrameBuf param;
    uint32_t *fb;
    unsigned x, y;

    if (!video_ok || !framebuffer[0]) {
        frame_clock++;
        return;
    }
    fb = framebuffer[cur_fb];
#ifdef MACONDO_HAS_VIDEO
    {
        const uint32_t *vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame32(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_ABGR8888 && vw && vh) {
            uint32_t gen = macondo_video_get_frame_gen();
            bool res_changed = (!was_video_frame || vw != last_video_w || vh != last_video_h);
            bool video_dirty = (gen != last_video_gen || res_changed);
            bool hud_changed = (!prev_hud_valid ||
                                memcmp(canvas, prev_video_canvas, sizeof(canvas)) != 0);
            unsigned dw, dh, vx0, vy0;
            bool fit_2x = (vw * 2u <= VITA_SCREEN_W && vh * 2u <= VITA_SCREEN_H);
            bool fit_1to1 = (!fit_2x && vw <= VITA_SCREEN_W && vh <= VITA_SCREEN_H);
            if (fit_2x) {
                dw = vw * 2u;
                dh = vh * 2u;
            } else if (fit_1to1) {
                dw = vw;
                dh = vh;
            } else {
                dw = VITA_SCREEN_W;
                dh = ((unsigned)vh * VITA_SCREEN_W) / vw;
                if (dh > VITA_SCREEN_H) {
                    dh = VITA_SCREEN_H;
                    dw = ((unsigned)vw * VITA_SCREEN_H) / vh;
                }
                if (!dw) dw = 1u;
                if (!dh) dh = 1u;
            }
            vx0 = (VITA_SCREEN_W - dw) / 2u;
            vy0 = (VITA_SCREEN_H - dh) / 2u;
            if (video_dirty) {
                if (res_changed) {
                    unsigned i;
                    for (i = 0; i < VITA_SCREEN_W * VITA_SCREEN_H; ++i) {
                        video_ram_pixels[i] = 0xFF000000u;
                        framebuffer[0][i] = 0xFF000000u;
                        framebuffer[1][i] = 0xFF000000u;
                    }
                    if (!fit_2x && !fit_1to1 && (video_x_lut_dw != dw || video_x_lut_vw != vw)) {
                        for (x = 0; x < dw; ++x)
                            video_x_lut[x] = (uint16_t)((x * vw) / dw);
                        video_x_lut_dw = (uint16_t)dw;
                        video_x_lut_vw = vw;
                    }
                }
                if (fit_2x) {
                    /* Exact integer 2x upscale from direct 32-bit ABGR8888 output. */
                    for (y = 0; y < vh; ++y) {
                        const uint32_t *src = vp + (size_t)y * vw;
                        uint32_t *ram0 = video_ram_pixels + (size_t)(vy0 + y * 2u) * VITA_SCREEN_W + vx0;
                        uint32_t *ram1 = ram0 + VITA_SCREEN_W;
                        for (x = 0; x < vw; ++x) {
                            uint32_t px = src[x];
                            ram0[x * 2u] = px;
                            ram0[x * 2u + 1u] = px;
                        }
                        memcpy(ram1, ram0, (size_t)dw * 4u);
                    }
                } else if (fit_1to1) {
                    for (y = 0; y < dh; ++y) {
                        const uint32_t *src = vp + (size_t)y * vw;
                        uint32_t *ram = video_ram_pixels + (size_t)(vy0 + y) * VITA_SCREEN_W + vx0;
                        memcpy(ram, src, (size_t)dw * 4u);
                    }
                } else {
                    for (y = 0; y < dh; ++y) {
                        const uint32_t *src = vp + (size_t)((y * vh) / dh) * vw;
                        uint32_t *ram = video_ram_pixels + (size_t)(vy0 + y) * VITA_SCREEN_W + vx0;
                        for (x = 0; x < dw; ++x)
                            ram[x] = src[video_x_lut[x]];
                    }
                }
                last_video_gen = gen;
                last_video_w = vw;
                last_video_h = vh;
                video_fb_dirty[0] = 1;
                video_fb_dirty[1] = 1;
            }
            if (video_dirty || hud_changed) {
                video_fb_dirty[0] = 1;
                video_fb_dirty[1] = 1;
                memcpy(prev_video_canvas, canvas, sizeof(canvas));
                prev_hud_valid = 1;
            }
            if (video_fb_dirty[cur_fb]) {
                for (y = 0; y < dh; ++y) {
                    size_t off = (size_t)(vy0 + y) * VITA_SCREEN_W + vx0;
                    memcpy(fb + off, video_ram_pixels + off, (size_t)dw * 4u);
                }
                for (y = 0; y < VITA_CANVAS_H; ++y) {
                    const uint64_t *crow = (const uint64_t *)(canvas + y * VITA_CANVAS_W);
                    for (x = 0; x < VITA_CANVAS_W; x += 4u) {
                        unsigned k;
                        if (!crow[x >> 2]) continue;
                        for (k = 0; k < 4u; ++k) {
                            uint16_t p = canvas[y * VITA_CANVAS_W + x + k];
                            uint32_t r, g, b, argb;
                            uint32_t *row;
                            if (!p) continue;
                            r = expand5((p >> 11) & 31u);
                            g = expand6((p >> 5) & 63u);
                            b = expand5(p & 31u);
                            argb = 0xFF000000u | (b << 16) | (g << 8) | r;
                            row = fb + (size_t)(VITA_YOFF + y * VITA_SCALE) * VITA_SCREEN_W +
                                  VITA_XOFF + (x + k) * VITA_SCALE;
                            row[0] = argb;
                            row[1] = argb;
                            row[VITA_SCREEN_W] = argb;
                            row[VITA_SCREEN_W + 1] = argb;
                        }
                    }
                }
                video_fb_dirty[cur_fb] = 0;
            }
            was_video_frame = true;
            memset(&param, 0, sizeof(param));
            param.size = sizeof(param);
            param.base = fb;
            param.pitch = VITA_SCREEN_W;
            param.pixelformat = SCE_DISPLAY_PIXELFORMAT_A8B8G8R8;
            param.width = VITA_SCREEN_W;
            param.height = VITA_SCREEN_H;
            sceDisplaySetFrameBuf(&param, SCE_DISPLAY_SETBUF_NEXTFRAME);
            cur_fb ^= 1u;
            frame_clock++;
            return;
        }
    }
    if (was_video_frame) {
        unsigned i;
        for (i = 0; i < VITA_SCREEN_W * VITA_SCREEN_H; ++i) {
            framebuffer[0][i] = 0xFF000000u;
            framebuffer[1][i] = 0xFF000000u;
        }
        was_video_frame = false;
        last_video_gen = 0;
        last_video_w = 0;
        last_video_h = 0;
        prev_hud_valid = 0;
        video_fb_dirty[0] = video_fb_dirty[1] = 0;
    }
#endif
    /* Convert one source row and duplicate it horizontally/vertically for the
       nearest-neighbour 640x480 centred viewport on the 960x544 screen. */
    for (y = 0; y < VITA_CANVAS_H; ++y) {
        const uint16_t *src = canvas + y * VITA_CANVAS_W;
        uint32_t *dst = scanline;
        uint32_t *row = fb + (VITA_YOFF + y * VITA_SCALE) * VITA_SCREEN_W + VITA_XOFF;
        for (x = 0; x < VITA_CANVAS_W; ++x) {
            uint16_t p = src[x];
            uint32_t r = expand5((p >> 11) & 31u);
            uint32_t g = expand6((p >> 5) & 63u);
            uint32_t b = expand5(p & 31u);
            uint32_t argb = 0xFF000000u | (b << 16) | (g << 8) | r;
            dst[x * 2] = argb;
            dst[x * 2 + 1] = argb;
        }
        memcpy(row, scanline, sizeof(scanline));
        memcpy(row + VITA_SCREEN_W, scanline, sizeof(scanline));
    }
    memset(&param, 0, sizeof(param));
    param.size = sizeof(param);
    param.base = fb;
    param.pitch = VITA_SCREEN_W;
    param.pixelformat = SCE_DISPLAY_PIXELFORMAT_A8B8G8R8;
    param.width = VITA_SCREEN_W;
    param.height = VITA_SCREEN_H;
    sceDisplaySetFrameBuf(&param, SCE_DISPLAY_SETBUF_NEXTFRAME);
    sceDisplayWaitVblankStart();
    cur_fb ^= 1u;
    frame_clock++;
}

uint16_t vita_input_poll_ex(void)
{
    SceCtrlData pad;
    uint16_t keys = 0;
    if (!pad_ready)
        return 0;
    memset(&pad, 0, sizeof(pad));
    if (sceCtrlPeekBufferPositive(0, &pad, 1) <= 0)
        return 0;
    if (pad.buttons & SCE_CTRL_LEFT) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (pad.buttons & SCE_CTRL_RIGHT) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad.buttons & SCE_CTRL_UP) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (pad.buttons & SCE_CTRL_DOWN) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (pad.buttons & SCE_CTRL_CROSS) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (pad.buttons & (SCE_CTRL_CIRCLE | SCE_CTRL_SQUARE))
        keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (pad.buttons & SCE_CTRL_START) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (pad.buttons & SCE_CTRL_SELECT) keys |= (uint16_t)(1u << HAL_KEY_SELECT);
    if (pad.buttons & SCE_CTRL_TRIANGLE) keys |= (uint16_t)(1u << HAL_KEY_X);
    if (pad.buttons & SCE_CTRL_SQUARE) keys |= (uint16_t)(1u << HAL_KEY_Y);
    if (pad.buttons & SCE_CTRL_LTRIGGER) keys |= (uint16_t)(1u << HAL_KEY_L);
    if (pad.buttons & SCE_CTRL_RTRIGGER) keys |= (uint16_t)(1u << HAL_KEY_R);
    if (pad.lx < 64u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    else if (pad.lx > 192u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (pad.ly < 64u) keys |= (uint16_t)(1u << HAL_KEY_UP);
    else if (pad.ly > 192u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    return keys;
}

uint16_t console_input_poll_ex(void) { return vita_input_poll_ex(); }

uint8_t console_input_poll(void)
{
    return (uint8_t)vita_input_poll_ex();
}

void console_hal_poll(void)
{
    (void)console_input_poll();
}

uint16_t console_clock(void)
{
    return frame_clock;
}

uint16_t console_clock_hz(void)
{
    return 60u;
}
