/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Xbox 360 (Xenon PowerPC) backend using xsdk. GPL-2.0.
 *
 * The game draws into the shared 320x240 RGB565 software canvas while high-res
 * MPEG-1 video frames are composed 1:1 into a 1280x720 tiled B8G8R8A8 front
 * buffer. On real hardware xsdk_present presents through the display
 * controller; when the display controller is unavailable (Xenia stops at the
 * LUT autofill), the runtime uses the kernel's VdSwap path on a 1280x720
 * CPU-filled tiled front buffer so video remains native HD instead of being
 * downscaled to 320x240. Input uses XamInputGetState and audio lives in audio.c. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "xsdk/display.h"
#include "xsdk/gpu.h"
#include "xsdk/kernel.h"
#include "xsdk/log.h"
#include "xsdk/present.h"
#include "xsdk/texture.h"
#include "xsdk/thread.h"
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "../../hal/hal_gfx.h"

#define X360_CANVAS_W 320u
#define X360_CANVAS_H 240u
#define X360_CANVAS_PIXELS (X360_CANVAS_W * X360_CANVAS_H)
#define X360_DISPLAY_W 1280u
#define X360_DISPLAY_H 720u
#define X360_SCALE 3u
#define X360_XOFF ((X360_DISPLAY_W - X360_CANVAS_W * X360_SCALE) / 2u)
#define X360_FRAME_SLEEP_MS 16u

/* Mirrors xsdk's private GpuSurface (four uint32_t fields). */
typedef struct {
    uint32_t address, width, height, pitch;
} MacoGpuSurface;

/* Provided by libxsdk.a (src/gpu.c); declared here so the portable runtime can
 * present via VdSwap when the display controller is absent. */
extern bool xsdk_gpu_swap(volatile const uint32_t *front_buffer, uint32_t width,
                          uint32_t height, MacoGpuSurface *shown);

static uint16_t canvas[X360_CANVAS_PIXELS];
static uint32_t display_frame[X360_DISPLAY_W * X360_DISPLAY_H];
static volatile uint32_t *fallback_pixels[2];
static XsdkTexture fallback_textures[2];
static uint32_t fallback_index;
static uint16_t frame_clock;
static bool gpu_ready;
static bool video_ok;
static bool display_path;
static bool was_video_frame;
static uint32_t present_width, present_height;

static inline uint32_t rgb565_to_word(uint16_t pixel)
{
    unsigned r = (pixel >> 11) & 31u;
    unsigned g = (pixel >> 5) & 63u;
    unsigned b = pixel & 31u;
    unsigned r8 = (r << 3) | (r >> 2);
    unsigned g8 = (g << 2) | (g >> 4);
    unsigned b8 = (b << 3) | (b >> 2);
    /* Big-endian stores bytes B, G, R, A, the k_8_8_8_8 front buffer layout. */
    return (b8 << 24) | (g8 << 16) | (r8 << 8) | 0xFFu;
}

static void video_shutdown_partial(void)
{
    if (display_path) {
        xsdk_present_close();
        display_path = false;
    } else {
        for (unsigned i = 0; i < 2u; ++i) {
            if (fallback_pixels[i]) {
                xsdk_gpu_free(fallback_pixels[i]);
                fallback_pixels[i] = NULL;
            }
        }
    }
    if (gpu_ready) {
        (void)xsdk_gpu_close();
        gpu_ready = false;
    }
    video_ok = false;
}

void console_video_init(void)
{
    unsigned i;

    memset(canvas, 0, sizeof(canvas));
    frame_clock = 0;
    gpu_ready = false;
    video_ok = false;
    display_path = false;
    fallback_index = 0;
    present_width = 0;
    present_height = 0;
    memset(fallback_pixels, 0, sizeof(fallback_pixels));

    NTSTATUS status = xsdk_gpu_open();
    if (!NT_SUCCESS(status)) {
        xsdk_log_write("macondo: xsdk_gpu_open failed: 0x%08X", (unsigned)status);
        return;
    }
    gpu_ready = true;

    status = xsdk_present_open(XSDK_DISPLAY_720P, 2, 1, &present_width, &present_height);
    if (NT_SUCCESS(status)) {
        display_path = true;
        for (i = 0; i < X360_DISPLAY_W * X360_DISPLAY_H; ++i)
            display_frame[i] = 0x000000FFu;
        was_video_frame = false;
#ifdef MACONDO_HAS_VIDEO
        macondo_video_set_direct(1);
#endif
        video_ok = true;
        return;
    }

    xsdk_log_write("macondo: xsdk_present_open failed: 0x%08X; using 1280x720 VdSwap fallback",
                   (unsigned)status);
    for (i = 0; i < X360_DISPLAY_W * X360_DISPLAY_H; ++i)
        display_frame[i] = 0x000000FFu;
    was_video_frame = false;
    for (i = 0; i < 2u; ++i) {
        status = xsdk_texture_init(&fallback_textures[i], XSDK_FORMAT_B8G8R8A8,
                                   X360_DISPLAY_W, X360_DISPLAY_H, 1, true);
        if (!NT_SUCCESS(status)) {
            xsdk_log_write("macondo: fallback texture_init failed: 0x%08X", (unsigned)status);
            video_shutdown_partial();
            return;
        }
        fallback_pixels[i] = xsdk_gpu_alloc(fallback_textures[i].size_bytes);
        if (!fallback_pixels[i]) {
            xsdk_log_write("macondo: fallback front buffer allocation failed");
            video_shutdown_partial();
            return;
        }
        xsdk_texture_attach(&fallback_textures[i], fallback_pixels[i]);
    }
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
    video_ok = true;
}

void console_video_shutdown(void)
{
    video_shutdown_partial();
}

void console_video_begin(void)
{
    memset(canvas, 0, sizeof(canvas));
}

ConsoleCanvas console_video_canvas(void)
{
    ConsoleCanvas c;
    c.pixels = canvas;
    c.width = X360_CANVAS_W;
    c.height = X360_CANVAS_H;
    c.stride = X360_CANVAS_W;
    c.format = CONSOLE_RGB565;
    return c;
}

static void compose_display_frame(void)
{
    unsigned x, y;
    bool drew_video = false;
#ifdef MACONDO_HAS_VIDEO
    const uint16_t *vp = NULL;
    uint16_t vw = 0, vh = 0;
    uint8_t vfmt = 0;
    if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
        vfmt == CONSOLE_RGB565 && vw && vh) {
        drew_video = true;
        if (vw <= X360_DISPLAY_W && vh <= X360_DISPLAY_H) {
            unsigned vx0 = (X360_DISPLAY_W - vw) / 2u;
            unsigned vy0 = (X360_DISPLAY_H - vh) / 2u;
            for (y = 0; y < X360_DISPLAY_H; ++y) {
                uint32_t *dst = display_frame + (size_t)y * X360_DISPLAY_W;
                if (y < vy0 || y >= vy0 + vh) {
                    for (x = 0; x < X360_DISPLAY_W; ++x) dst[x] = 0x000000FFu;
                } else {
                    const uint16_t *src = vp + (size_t)(y - vy0) * vw;
                    for (x = 0; x < vx0; ++x) dst[x] = 0x000000FFu;
                    for (x = 0; x < vw; ++x) dst[vx0 + x] = rgb565_to_word(src[x]);
                    for (x = vx0 + vw; x < X360_DISPLAY_W; ++x) dst[x] = 0x000000FFu;
                }
            }
        } else {
            unsigned dw = X360_DISPLAY_W;
            unsigned dh = ((unsigned)vh * X360_DISPLAY_W) / vw;
            unsigned vx0, vy0;
            if (dh > X360_DISPLAY_H) {
                dh = X360_DISPLAY_H;
                dw = ((unsigned)vw * X360_DISPLAY_H) / vh;
            }
            if (!dw) dw = 1u;
            if (!dh) dh = 1u;
            vx0 = (X360_DISPLAY_W - dw) / 2u;
            vy0 = (X360_DISPLAY_H - dh) / 2u;
            for (y = 0; y < X360_DISPLAY_H; ++y) {
                uint32_t *dst = display_frame + (size_t)y * X360_DISPLAY_W;
                if (y < vy0 || y >= vy0 + dh) {
                    for (x = 0; x < X360_DISPLAY_W; ++x) dst[x] = 0x000000FFu;
                } else {
                    const uint16_t *src = vp + (size_t)(((y - vy0) * vh) / dh) * vw;
                    for (x = 0; x < vx0; ++x) dst[x] = 0x000000FFu;
                    for (x = 0; x < dw; ++x) dst[vx0 + x] = rgb565_to_word(src[(x * vw) / dw]);
                    for (x = vx0 + dw; x < X360_DISPLAY_W; ++x) dst[x] = 0x000000FFu;
                }
            }
        }
        for (y = 0; y < X360_CANVAS_H; ++y) {
            const uint16_t *srow = canvas + y * X360_CANVAS_W;
            for (x = 0; x < X360_CANVAS_W; ++x) {
                uint16_t p = srow[x];
                uint32_t word;
                uint32_t *out;
                if (!p) continue;
                word = rgb565_to_word(p);
                out = display_frame + (size_t)(y * X360_SCALE) * X360_DISPLAY_W +
                      X360_XOFF + x * X360_SCALE;
                out[0] = word; out[1] = word; out[2] = word;
                out[X360_DISPLAY_W + 0] = word; out[X360_DISPLAY_W + 1] = word; out[X360_DISPLAY_W + 2] = word;
                out[2u * X360_DISPLAY_W + 0] = word; out[2u * X360_DISPLAY_W + 1] = word; out[2u * X360_DISPLAY_W + 2] = word;
            }
        }
        was_video_frame = true;
    }
#endif
    if (!drew_video) {
        if (was_video_frame) {
            for (unsigned i = 0; i < X360_DISPLAY_W * X360_DISPLAY_H; ++i)
                display_frame[i] = 0x000000FFu;
            was_video_frame = false;
        }
        for (y = 0; y < X360_CANVAS_H; ++y) {
            const uint16_t *src = canvas + y * X360_CANVAS_W;
            uint32_t *out = display_frame + (size_t)(y * X360_SCALE) * X360_DISPLAY_W + X360_XOFF;
            for (x = 0; x < X360_CANVAS_W; ++x) {
                uint32_t word = rgb565_to_word(src[x]);
                out[x * X360_SCALE + 0] = word;
                out[x * X360_SCALE + 1] = word;
                out[x * X360_SCALE + 2] = word;
            }
            memcpy(out + X360_DISPLAY_W, out, X360_CANVAS_W * X360_SCALE * 4u);
            memcpy(out + 2u * X360_DISPLAY_W, out, X360_CANVAS_W * X360_SCALE * 4u);
        }
    }
}

static void present_native_fallback(void)
{
    compose_display_frame();
    const uint32_t index = fallback_index & 1u;
    fallback_index++;
    xsdk_texture_upload(&fallback_textures[index], 0, display_frame, X360_DISPLAY_W * 4u);
    MacoGpuSurface shown;
    memset(&shown, 0, sizeof(shown));
    (void)xsdk_gpu_swap(fallback_pixels[index], X360_DISPLAY_W, X360_DISPLAY_H, &shown);
    const uint32_t fence = xsdk_gpu_fence();
    (void)xsdk_gpu_wait(fence, 1000u);
}

static void present_display_frame(uint32_t address)
{
    compose_display_frame();
    XsdkTexture frame;
    NTSTATUS status = xsdk_texture_init(&frame, XSDK_FORMAT_B8G8R8A8,
                                        X360_DISPLAY_W, X360_DISPLAY_H, 1, true);
    if (NT_SUCCESS(status)) {
        xsdk_texture_attach(&frame, xsdk_present_pixels(address));
        xsdk_texture_upload(&frame, 0, display_frame, X360_DISPLAY_W * 4u);
    }
}

void console_video_present(void)
{
    if (!video_ok) {
        frame_clock++;
        return;
    }
    if (display_path) {
        uint32_t address = 0;
        NTSTATUS status = xsdk_present_begin(&address, 5000u);
        if (NT_SUCCESS(status)) {
            present_display_frame(address);
            xsdk_present_end();
        } else {
            xsdk_log_write("macondo: xsdk_present_begin failed: 0x%08X", (unsigned)status);
        }
    } else {
        present_native_fallback();
        (void)xsdk_thread_sleep(X360_FRAME_SLEEP_MS);
    }
    frame_clock++;
}

uint16_t console_input_poll_player(uint8_t player)
{
    INPUT_STATE input;
    uint16_t keys = 0;
    uint16_t buttons;
    if (player >= 4u)
        return 0;
    memset(&input, 0, sizeof(input));
    if (XamInputGetState(player, 0, &input) != ERROR_SUCCESS)
        return 0;
    buttons = input.gamepad.buttons;
    if (buttons & INPUT_GAMEPAD_DPAD_LEFT) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (buttons & INPUT_GAMEPAD_DPAD_RIGHT) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (buttons & INPUT_GAMEPAD_DPAD_UP) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (buttons & INPUT_GAMEPAD_DPAD_DOWN) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (input.gamepad.thumb_lx < -0x4000) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (input.gamepad.thumb_lx > 0x4000) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (input.gamepad.thumb_ly > 0x4000) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (input.gamepad.thumb_ly < -0x4000) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (buttons & (INPUT_GAMEPAD_A | INPUT_GAMEPAD_Y))
        keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (buttons & (INPUT_GAMEPAD_B | INPUT_GAMEPAD_LEFT_SHOULDER))
        keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (buttons & (INPUT_GAMEPAD_X | INPUT_GAMEPAD_BACK))
        keys |= (uint16_t)(1u << HAL_KEY_SELECT);
    if (buttons & INPUT_GAMEPAD_START) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (buttons & INPUT_GAMEPAD_X) keys |= (uint16_t)(1u << HAL_KEY_X);
    if (buttons & INPUT_GAMEPAD_Y) keys |= (uint16_t)(1u << HAL_KEY_Y);
    if (buttons & INPUT_GAMEPAD_LEFT_SHOULDER) keys |= (uint16_t)(1u << HAL_KEY_L);
    if (buttons & INPUT_GAMEPAD_RIGHT_SHOULDER) keys |= (uint16_t)(1u << HAL_KEY_R);
    return keys;
}

uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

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
