/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 3 (Cell PPU + RSX) backend. GPL-2.0.
 * The game draws into a 320x240 RGBA5551 software canvas. Each present
 * converts it to a 320x240 A8R8G8B8 bitmap in RSX-accessible memory, clears
 * the active 1280x720 double-buffered display target black, scales the canvas
 * 3x with the RSX transfer-scale engine centred on screen and flips through
 * VSYNC. Input uses the standard PS3 pad, audio lives in audio.c. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include <unistd.h>
#include <malloc.h>
#include <ppu-types.h>
#include <sys/process.h>
#include <sysutil/video.h>
#include <io/pad.h>
#include <rsx/gcm_sys.h>
#include <rsx/rsx.h>
#include "maco_config.h"
#include "../common/console_backend.h"
#include "../common/console_assets.h"
#include "../common/raster.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "../../hal/hal_gfx.h"

#define PS3_W 320u
#define PS3_H 240u
#define PS3_PIXELS (PS3_W * PS3_H)
#define PS3_CMD_SIZE 0x100000u
#define PS3_IO_SIZE (32u * 1024u * 1024u)
#define PS3_LABEL_INDEX 255u

static uint16_t canvas[PS3_PIXELS] __attribute__((aligned(64)));
static uint16_t frame_clock;
static bool video_ok;
static gcmContextData *gcm_ctx;
static void *host_memory;
static uint32_t *display_buffer[2];
static uint32_t display_offset[2];
static uint32_t color_pitch;
static uint32_t display_width;
static uint32_t display_height;
static uint32_t depth_offset;
static uint32_t depth_pitch;
static uint32_t source_offset;
static uint32_t *source_pixels;
#ifdef MACONDO_HAS_VIDEO
static uint32_t video_source_offset;
static uint32_t *video_source_pixels;
static uint16_t video_buf_w;
static uint16_t video_buf_h;
static uint16_t prev_video_canvas[PS3_PIXELS] __attribute__((aligned(64)));
static uint32_t last_video_gen;
static uint16_t last_video_w;
static uint16_t last_video_h;
static uint8_t prev_hud_valid;
static uint8_t video_clear_pending;
static uint16_t hud_map_x[PS3_W];
static uint16_t hud_map_y[PS3_H];
static uint16_t hud_map_w;
static uint16_t hud_map_h;
#endif
static uint32_t label_seq = 1;
static int current_buffer;
static bool first_flip;
static bool pad_ready;

static void wait_rsx_idle(void)
{
    uint32_t seq = label_seq++;
    rsxSetWriteBackendLabel(gcm_ctx, PS3_LABEL_INDEX, seq);
    rsxFlushBuffer(gcm_ctx);
    while (*(volatile uint32_t *)gcmGetLabelAddress(PS3_LABEL_INDEX) != seq)
        usleep(30);
}

static void set_render_target(int index)
{
    gcmSurface sf;
    unsigned i;
    memset(&sf, 0, sizeof(sf));
    sf.type = GCM_SURFACE_TYPE_LINEAR;
    sf.antiAlias = GCM_SURFACE_CENTER_1;
    sf.colorFormat = GCM_SURFACE_X8R8G8B8;
    sf.colorTarget = GCM_SURFACE_TARGET_0;
    for (i = 0; i < GCM_MAX_MRT_COUNT; ++i) {
        sf.colorLocation[i] = GCM_LOCATION_RSX;
        sf.colorOffset[i] = 0;
        sf.colorPitch[i] = 64;
    }
    sf.colorLocation[0] = GCM_LOCATION_RSX;
    sf.colorOffset[0] = display_offset[index];
    sf.colorPitch[0] = color_pitch;
    sf.depthFormat = GCM_SURFACE_ZETA_Z16;
    sf.depthLocation = GCM_LOCATION_RSX;
    sf.depthOffset = depth_offset;
    sf.depthPitch = depth_pitch;
    sf.width = (u16)display_width;
    sf.height = (u16)display_height;
    sf.x = 0;
    sf.y = 0;
    rsxSetSurface(gcm_ctx, &sf);
}

static bool ps3_video_setup(void)
{
    videoState state;
    videoResolution res;
    videoConfiguration vcfg;
    uint32_t depth_size;
    unsigned i;

    host_memory = memalign(1024u * 1024u, PS3_IO_SIZE);
    if (!host_memory)
        return false;
    if (rsxInit(&gcm_ctx, PS3_CMD_SIZE, PS3_IO_SIZE, host_memory) != 0 || !gcm_ctx)
        return false;
    wait_rsx_idle();

    memset(&state, 0, sizeof(state));
    if (videoGetState(VIDEO_PRIMARY, 0, &state) != 0)
        return false;
    memset(&res, 0, sizeof(res));
    if (videoGetResolution(state.displayMode.resolution, &res) != 0)
        return false;
    memset(&vcfg, 0, sizeof(vcfg));
    vcfg.resolution = state.displayMode.resolution;
    vcfg.format = VIDEO_BUFFER_FORMAT_XRGB;
    vcfg.pitch = (uint32_t)res.width * 4u;
    vcfg.aspect = state.displayMode.aspect;
    if (videoConfigure(VIDEO_PRIMARY, &vcfg, NULL, 0) != 0)
        return false;

    display_width = res.width;
    display_height = res.height;
    color_pitch = display_width * 4u;

    for (i = 0; i < 2u; ++i) {
        display_buffer[i] = (uint32_t *)rsxMemalign(64, display_height * color_pitch);
        if (!display_buffer[i])
            return false;
        if (rsxAddressToOffset(display_buffer[i], &display_offset[i]) != 0)
            return false;
        if (gcmSetDisplayBuffer((u8)i, display_offset[i], color_pitch,
                                display_width, display_height) != 0)
            return false;
    }
    depth_pitch = display_width * 4u;
    depth_size = display_height * depth_pitch * 2u;
    {
        void *depth_ptr = rsxMemalign(64, depth_size);
        if (!depth_ptr || rsxAddressToOffset(depth_ptr, &depth_offset) != 0)
            return false;
    }
    source_pixels = (uint32_t *)rsxMemalign(64, PS3_PIXELS * 4u);
    if (!source_pixels || rsxAddressToOffset(source_pixels, &source_offset) != 0)
        return false;
    memset(source_pixels, 0, PS3_PIXELS * 4u);

    gcmSetFlipMode(GCM_FLIP_VSYNC);
    gcmResetFlipStatus();
    current_buffer = 0;
    first_flip = true;
    video_ok = true;
    return true;
}

void console_video_init(void)
{
    memset(canvas, 0, sizeof(canvas));
    frame_clock = 0;
    video_ok = false;
    pad_ready = false;
    if (ioPadInit(7) == 0)
        pad_ready = true;
    (void)ps3_video_setup();
#ifdef MACONDO_HAS_VIDEO
    if (video_ok) {
        macondo_video_set_direct(1);
        macondo_video_set_output_format(CONSOLE_XRGB8888);
    }
#endif
}

void console_video_shutdown(void)
{
    if (video_ok && gcm_ctx) {
        rsxFinish(gcm_ctx, 1);
        video_ok = false;
    }
    if (pad_ready) {
        ioPadEnd();
        pad_ready = false;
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
    c.width = PS3_W;
    c.height = PS3_H;
    c.stride = PS3_W;
    c.format = CONSOLE_RGBA5551;
    return c;
}

static inline uint32_t expand5(unsigned v)
{
    return (v << 3) | (v >> 2);
}

void console_video_present(void)
{
    gcmTransferScale scale;
    gcmTransferSurface surface;
    unsigned i;
    unsigned factor, out_w, out_h;
    int out_x, out_y;

    if (!video_ok || !gcm_ctx) {
        frame_clock++;
        return;
    }
    factor = display_height / PS3_H;
    if (factor < 1u)
        factor = 1u;
    out_w = PS3_W * factor;
    out_h = PS3_H * factor;
    if (out_w > display_width || out_h > display_height) {
        factor = 1u;
        out_w = PS3_W;
        out_h = PS3_H;
    }
    out_x = (int)(display_width - out_w) / 2;
    out_y = (int)(display_height - out_h) / 2;
#ifdef MACONDO_HAS_VIDEO
    {
        const uint32_t *vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame32(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_XRGB8888 && vw && vh &&
            display_width && display_height) {
            uint32_t gen = macondo_video_get_frame_gen();
            bool res_changed = (vw != last_video_w || vh != last_video_h);
            bool video_dirty = (gen != last_video_gen || res_changed);
            bool hud_changed = (!prev_hud_valid ||
                                memcmp(canvas, prev_video_canvas, sizeof(canvas)) != 0);
            /* Size RSX staging buffers to actual video dimensions (vw x vh)
             * instead of full 1280x720 and let RSX hardware scale to display. */
            if (!video_source_pixels || vw > video_buf_w || vh > video_buf_h) {
                uint32_t *buf = (uint32_t *)rsxMemalign(64, (size_t)vw * vh * 4u);
                uint32_t off = 0;
                if (buf && rsxAddressToOffset(buf, &off) == 0) {
                    video_source_pixels = buf;
                    video_source_offset = off;
                    video_buf_w = vw;
                    video_buf_h = vh;
                    res_changed = true;
                    video_dirty = true;
                }
            }
            if (video_source_pixels) {
                unsigned x, y;
                unsigned dw, dh, vx0, vy0;
                if (res_changed) {
                    video_clear_pending = 2u;
                    if (hud_map_w != vw || hud_map_h != vh) {
                        for (x = 0; x < PS3_W; ++x)
                            hud_map_x[x] = (uint16_t)((x * vw) / PS3_W);
                        for (y = 0; y < PS3_H; ++y)
                            hud_map_y[y] = (uint16_t)((y * vh) / PS3_H);
                        hud_map_w = vw;
                        hud_map_h = vh;
                    }
                }
                dw = display_width;
                dh = ((unsigned)vh * display_width) / vw;
                if (dh > display_height) {
                    dh = display_height;
                    dw = ((unsigned)vw * display_height) / vh;
                }
                if (!dw) dw = 1u;
                if (!dh) dh = 1u;
                vx0 = (display_width - dw) / 2u;
                vy0 = (display_height - dh) / 2u;
                if (first_flip) {
                    gcmResetFlipStatus();
                } else {
                    while (gcmGetFlipStatus() != 0)
                        usleep(200);
                    gcmResetFlipStatus();
                }
                if (video_dirty) {
                    /* Direct 32-bit YUV->XRGB8888 output from video.c: copy
                     * once straight into the RSX staging buffer. */
                    size_t bytes = (size_t)vw * vh * 4u;
                    memcpy(video_source_pixels, vp, bytes);
                    last_video_gen = gen;
                    last_video_w = vw;
                    last_video_h = vh;
                }
                if (video_dirty || hud_changed) {
                    if (!video_dirty && prev_hud_valid) {
                        for (y = 0; y < PS3_H; ++y) {
                            const uint64_t *prow = (const uint64_t *)(prev_video_canvas + y * PS3_W);
                            unsigned dy = hud_map_y[y];
                            uint32_t *drow = video_source_pixels + (size_t)dy * vw;
                            const uint32_t *clean = vp + (size_t)dy * vw;
                            for (x = 0; x < PS3_W; x += 4u) {
                                unsigned k;
                                if (!prow[x >> 2]) continue;
                                for (k = 0; k < 4u; ++k) {
                                    if (!(prev_video_canvas[y * PS3_W + x + k] & 1u)) continue;
                                    unsigned dx = hud_map_x[x + k];
                                    drow[dx] = clean[dx];
                                }
                            }
                        }
                    }
                    for (y = 0; y < PS3_H; ++y) {
                        const uint64_t *crow = (const uint64_t *)(canvas + y * PS3_W);
                        unsigned dy = hud_map_y[y];
                        uint32_t *drow = video_source_pixels + (size_t)dy * vw;
                        for (x = 0; x < PS3_W; x += 4u) {
                            unsigned k;
                            if (!crow[x >> 2]) continue;
                            for (k = 0; k < 4u; ++k) {
                                uint16_t p = canvas[y * PS3_W + x + k];
                                uint32_t r, g, b;
                                if (!(p & 1u)) continue;
                                r = expand5((p >> 11) & 31u);
                                g = expand5((p >> 6) & 31u);
                                b = expand5((p >> 1) & 31u);
                                drow[hud_map_x[x + k]] = 0xff000000u | (r << 16) | (g << 8) | b;
                            }
                        }
                    }
                    if (hud_changed) {
                        memcpy(prev_video_canvas, canvas, sizeof(canvas));
                        prev_hud_valid = 1;
                    }
                }
                set_render_target(current_buffer);
                if (video_clear_pending) {
                    rsxSetClearColor(gcm_ctx, 0x00000000u);
                    rsxSetClearDepthStencil(gcm_ctx, 0xffffu);
                    rsxClearSurface(gcm_ctx, GCM_CLEAR_R | GCM_CLEAR_G | GCM_CLEAR_B | GCM_CLEAR_A);
                    video_clear_pending--;
                }
                memset(&scale, 0, sizeof(scale));
                scale.conversion = GCM_TRANSFER_CONVERSION_TRUNCATE;
                scale.format = GCM_TRANSFER_SCALE_FORMAT_A8R8G8B8;
                scale.operation = GCM_TRANSFER_OPERATION_SRCCOPY;
                scale.clipX = 0;
                scale.clipY = 0;
                scale.clipW = (u16)display_width;
                scale.clipH = (u16)display_height;
                scale.outX = (s16)vx0;
                scale.outY = (s16)vy0;
                scale.outW = (u16)dw;
                scale.outH = (u16)dh;
                scale.ratioX = rsxGetFixedSint32((float)vw / (float)dw);
                scale.ratioY = rsxGetFixedSint32((float)vh / (float)dh);
                scale.inW = (u16)vw;
                scale.inH = (u16)vh;
                scale.pitch = (u16)(vw * 4u);
                scale.origin = GCM_TRANSFER_ORIGIN_CORNER;
                scale.interp = GCM_TRANSFER_INTERPOLATOR_LINEAR;
                scale.offset = video_source_offset;
                scale.inX = 0;
                scale.inY = 0;
                memset(&surface, 0, sizeof(surface));
                surface.format = GCM_TRANSFER_SURFACE_FORMAT_A8R8G8B8;
                surface.pitch = (u16)color_pitch;
                surface.offset = display_offset[current_buffer];
                rsxSetTransferScaleMode(gcm_ctx, GCM_TRANSFER_LOCAL_TO_LOCAL, GCM_TRANSFER_SURFACE);
                rsxSetTransferScaleSurface(gcm_ctx, &scale, &surface);
                (void)gcmSetFlip(gcm_ctx, (u8)current_buffer);
                rsxFlushBuffer(gcm_ctx);
                current_buffer ^= 1;
                first_flip = false;
                frame_clock++;
                return;
            }
        } else {
            last_video_gen = 0;
            last_video_w = 0;
            last_video_h = 0;
            prev_hud_valid = 0;
            video_clear_pending = 0;
        }
    }
#endif
    for (i = 0; i < PS3_PIXELS; ++i) {
        uint16_t p = canvas[i];
        if (p & 1u) {
            uint32_t r = expand5((p >> 11) & 31u);
            uint32_t g = expand5((p >> 6) & 31u);
            uint32_t b = expand5((p >> 1) & 31u);
            source_pixels[i] = 0xff000000u | (r << 16) | (g << 8) | b;
        } else {
            source_pixels[i] = 0xff000000u;
        }
    }

    if (first_flip) {
        gcmResetFlipStatus();
    } else {
        while (gcmGetFlipStatus() != 0)
            usleep(200);
        gcmResetFlipStatus();
    }

    set_render_target(current_buffer);
    rsxSetClearColor(gcm_ctx, 0x00000000u);
    rsxSetClearDepthStencil(gcm_ctx, 0xffffu);
    rsxClearSurface(gcm_ctx, GCM_CLEAR_R | GCM_CLEAR_G | GCM_CLEAR_B | GCM_CLEAR_A);

    memset(&scale, 0, sizeof(scale));
    scale.conversion = GCM_TRANSFER_CONVERSION_TRUNCATE;
    scale.format = GCM_TRANSFER_SCALE_FORMAT_A8R8G8B8;
    scale.operation = GCM_TRANSFER_OPERATION_SRCCOPY;
    scale.clipX = 0;
    scale.clipY = 0;
    scale.clipW = (u16)display_width;
    scale.clipH = (u16)display_height;
    scale.outX = (s16)out_x;
    scale.outY = (s16)out_y;
    scale.outW = (u16)out_w;
    scale.outH = (u16)out_h;
    scale.ratioX = rsxGetFixedSint32(1.0f / (float)factor);
    scale.ratioY = rsxGetFixedSint32(1.0f / (float)factor);
    scale.inW = (u16)PS3_W;
    scale.inH = (u16)PS3_H;
    scale.pitch = (u16)(PS3_W * 4u);
    scale.origin = GCM_TRANSFER_ORIGIN_CORNER;
    scale.interp = GCM_TRANSFER_INTERPOLATOR_NEAREST;
    scale.offset = source_offset;
    scale.inX = 0;
    scale.inY = 0;
    memset(&surface, 0, sizeof(surface));
    surface.format = GCM_TRANSFER_SURFACE_FORMAT_A8R8G8B8;
    surface.pitch = (u16)color_pitch;
    surface.offset = display_offset[current_buffer];
    rsxSetTransferScaleMode(gcm_ctx, GCM_TRANSFER_LOCAL_TO_LOCAL, GCM_TRANSFER_SURFACE);
    rsxSetTransferScaleSurface(gcm_ctx, &scale, &surface);

    if (gcmSetFlip(gcm_ctx, (u8)current_buffer) == 0) {
        rsxFlushBuffer(gcm_ctx);
        gcmSetWaitFlip(gcm_ctx);
    } else {
        rsxFlushBuffer(gcm_ctx);
    }
    current_buffer ^= 1;
    first_flip = false;
    frame_clock++;
}

uint16_t console_input_poll_player(uint8_t player)
{
    static padData held[4];
    padData fresh;
    uint16_t keys = 0;
    if (!pad_ready || player >= 4u)
        return 0;
    memset(&fresh, 0, sizeof(fresh));
    if (ioPadGetData(player, &fresh) == 0) {
        /* PS3 ioPadGetData only fills padData when an input changed
           (len != 0); otherwise it zero-fills the structure. Keep the
           last changed state so held buttons stay down. */
        if (fresh.len != 0)
            held[player] = fresh;
    } else {
        memset(&held[player], 0, sizeof(held[player]));
    }
    const padData *h = &held[player];
    if (h->BTN_LEFT) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
    if (h->BTN_RIGHT) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
    if (h->BTN_UP) keys |= (uint16_t)(1u << HAL_KEY_UP);
    if (h->BTN_DOWN) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    if (h->BTN_CROSS) keys |= (uint16_t)(1u << HAL_KEY_FIRE);
    if (h->BTN_CIRCLE || h->BTN_SQUARE) keys |= (uint16_t)(1u << HAL_KEY_ESC);
    if (h->BTN_START) keys |= (uint16_t)(1u << HAL_KEY_ENTER);
    if (h->BTN_SELECT || h->BTN_TRIANGLE) keys |= (uint16_t)(1u << HAL_KEY_SELECT);
    if (h->BTN_TRIANGLE) keys |= (uint16_t)(1u << HAL_KEY_X);
    if (h->BTN_SQUARE) keys |= (uint16_t)(1u << HAL_KEY_Y);
    if (h->BTN_L1) keys |= (uint16_t)(1u << HAL_KEY_L);
    if (h->BTN_R1) keys |= (uint16_t)(1u << HAL_KEY_R);
    if (h->len != 0) {
        if (h->ANA_L_H < 64u) keys |= (uint16_t)(1u << HAL_KEY_LEFT);
        else if (h->ANA_L_H > 192u) keys |= (uint16_t)(1u << HAL_KEY_RIGHT);
        if (h->ANA_L_V < 64u) keys |= (uint16_t)(1u << HAL_KEY_UP);
        else if (h->ANA_L_V > 192u) keys |= (uint16_t)(1u << HAL_KEY_DOWN);
    }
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
