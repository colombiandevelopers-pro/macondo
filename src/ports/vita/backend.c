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
#include <psp2/kernel/sysmem.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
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
static uint32_t *framebuffer;
static SceUID framebuffer_block = -1;
static uint32_t fallback_framebuffer[VITA_SCREEN_W * VITA_SCREEN_H] __attribute__((aligned(64)));
static uint16_t frame_clock;
static bool video_ok;
static bool pad_ready;
static uint32_t scanline[VITA_CANVAS_W * VITA_SCALE];

static void vita_video_setup(void)
{
    unsigned i;

    framebuffer_block = sceKernelAllocMemBlock(
        "macondo_fb", SCE_KERNEL_MEMBLOCK_TYPE_USER_CDRAM_RW, VITA_FB_BYTES, NULL);
    if (framebuffer_block >= 0) {
        void *base = NULL;
        if (sceKernelGetMemBlockBase(framebuffer_block, &base) >= 0 && base)
            framebuffer = (uint32_t *)base;
    }
    if (!framebuffer)
        framebuffer = fallback_framebuffer;
    /* Borders are initialized once; presents only rewrite the 2x viewport. */
    for (i = 0; i < VITA_SCREEN_W * VITA_SCREEN_H; ++i)
        framebuffer[i] = 0xFF000000u;
    video_ok = true;
}

void console_video_init(void)
{
    memset(canvas, 0, sizeof(canvas));
    memset(scanline, 0, sizeof(scanline));
    frame_clock = 0;
    video_ok = false;
    framebuffer = NULL;
    pad_ready = (sceCtrlSetSamplingMode(SCE_CTRL_MODE_DIGITAL) >= 0);
    vita_video_setup();
}

void console_video_shutdown(void)
{
    if (video_ok)
        sceDisplaySetFrameBuf(NULL, SCE_DISPLAY_SETBUF_IMMEDIATE);
    video_ok = false;
    if (framebuffer_block >= 0) {
        sceKernelFreeMemBlock(framebuffer_block);
        framebuffer_block = -1;
        framebuffer = NULL;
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
    unsigned x, y;

    if (!video_ok || !framebuffer) {
        frame_clock++;
        return;
    }
    /* Convert one source row and duplicate it horizontally/vertically for the
       nearest-neighbour 640x480 centred viewport on the 960x544 screen. */
    for (y = 0; y < VITA_CANVAS_H; ++y) {
        const uint16_t *src = canvas + y * VITA_CANVAS_W;
        uint32_t *dst = scanline;
        uint32_t *row = framebuffer + (VITA_YOFF + y * VITA_SCALE) * VITA_SCREEN_W + VITA_XOFF;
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
    param.base = framebuffer;
    param.pitch = VITA_SCREEN_W;
    param.pixelformat = SCE_DISPLAY_PIXELFORMAT_A8B8G8R8;
    param.width = VITA_SCREEN_W;
    param.height = VITA_SCREEN_H;
    sceDisplaySetFrameBuf(&param, SCE_DISPLAY_SETBUF_NEXTFRAME);
    sceDisplayWaitVblankStart();
    frame_clock++;
}

uint8_t console_input_poll(void)
{
    SceCtrlData pad;
    uint8_t keys = 0;
    if (!pad_ready)
        return 0;
    memset(&pad, 0, sizeof(pad));
    if (sceCtrlPeekBufferPositive(0, &pad, 1) <= 0)
        return 0;
    if (pad.buttons & SCE_CTRL_LEFT) keys |= (uint8_t)(1u << HAL_KEY_LEFT);
    if (pad.buttons & SCE_CTRL_RIGHT) keys |= (uint8_t)(1u << HAL_KEY_RIGHT);
    if (pad.buttons & SCE_CTRL_UP) keys |= (uint8_t)(1u << HAL_KEY_UP);
    if (pad.buttons & SCE_CTRL_DOWN) keys |= (uint8_t)(1u << HAL_KEY_DOWN);
    if (pad.buttons & SCE_CTRL_CROSS) keys |= (uint8_t)(1u << HAL_KEY_FIRE);
    if (pad.buttons & (SCE_CTRL_CIRCLE | SCE_CTRL_SQUARE))
        keys |= (uint8_t)(1u << HAL_KEY_ESC);
    if (pad.buttons & SCE_CTRL_START) keys |= (uint8_t)(1u << HAL_KEY_ENTER);
    return keys;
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
