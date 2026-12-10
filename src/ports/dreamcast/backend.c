/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 Colombian Developers. GPL-2.0. */
#include <kos.h>
#include <dc/minifont.h>
#include <dc/pvr.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#include <dc/sound/stream.h>

/* Boot diagnostics must never draw through KOS's framebuffer console. Its
 * boot-time 640x480 stride is incompatible with our 320x240 game buffers. */
KOS_INIT_FLAGS(INIT_DEFAULT | INIT_QUIET);
#define PCM_BYTES 16384
static snd_stream_hnd_t stream;
static int16_t pcm_buffer[PCM_BYTES/2] __attribute__((aligned(32)));
/* The PVR exposes two field-address registers. KOS only programs the second
 * one in interlaced modes, leaving it at 0 (or at a stale buffer) for 320x240
 * output. Hardware and some emulators still sample it for even fields, which
 * shows alternating buffers as a one-frame flash when the camera scrolls.
 * Keep both fields pointing at the buffer being presented. */
static void dreamcast_present_buffer(uint16_t framebuffer) {
    if (!(vid_mode->flags & VID_INTERLACE))
        PVR_SET(PVR_FB_IL_ADDR, vid_get_start(framebuffer));
}
static void* audio_fill(snd_stream_hnd_t handle, int bytes, int* received) {
    (void)handle;
    if (bytes > PCM_BYTES) bytes = PCM_BYTES;
    if (bytes < 0) bytes = 0;
    unsigned frames = (unsigned)bytes/4;
    console_audio_mix(pcm_buffer, frames, 32000);
    *received = frames*4;
    return pcm_buffer;
}
bool console_audio_platform_init(void) {
    if (snd_stream_init_ex(2, PCM_BYTES) < 0) return false;
    stream = snd_stream_alloc(audio_fill, PCM_BYTES);
    if (stream == SND_STREAM_INVALID) { snd_stream_shutdown(); return false; }
    snd_stream_start(stream, 32000, 1);
    return true;
}
void console_audio_platform_shutdown(void) { snd_stream_stop(stream); snd_stream_destroy(stream); snd_stream_shutdown(); }
void console_audio_platform_pump(void) { snd_stream_poll(stream); }
void console_video_init(void) {
    /* Keep diagnostics on serial (nullDC's console), never in game VRAM. */
    if (dbgio_dev_select("scif") < 0) dbgio_dev_select("null");
    dbgio_enable();
    vid_set_mode(DM_320x240, PM_RGB565);
    /* DM_MULTIBUFFER fills all 8 MiB of VRAM with 54 framebuffers at this
     * resolution. Only change the SDK's software ring size: reapplying the
     * current mode would apply VGA's line-doubling timing adjustment twice. */
    vid_mode->fb_count = 2;
    vid_flip(0);
    dreamcast_present_buffer(vid_mode->fb_curr);
    vid_set_enabled(false);
    vid_clear(0, 0, 0);  /* back buffer 1 */
    vid_flip(1);
    dreamcast_present_buffer(vid_mode->fb_curr);
    vid_clear(0, 0, 0);  /* back buffer 0 */
    vid_flip(0);        /* display 0, draw 1 */
    dreamcast_present_buffer(vid_mode->fb_curr);
    vid_set_enabled(true);
}
void console_video_shutdown(void) {}
void console_video_begin(void) { vid_clear(0, 0, 0); }
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    minifont_set_color(255, 255, 255);
    minifont_draw_str(vram_s + y * 320 + x, 320, s);
}
void console_video_present(void) {
    vid_waitvbl();
    dreamcast_present_buffer((uint16_t)((vid_mode->fb_curr + 1) % vid_mode->fb_count));
    vid_flip(-1);
}
uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    maple_device_t* device = maple_enum_type(0, MAPLE_FUNC_CONTROLLER);
    cont_state_t* state = device ? (cont_state_t*)maple_dev_status(device) : NULL;
    if (!state) return 0;
    if (state->buttons & CONT_DPAD_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (state->buttons & CONT_DPAD_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (state->buttons & CONT_DPAD_UP) keys |= 1u << HAL_KEY_UP;
    if (state->buttons & CONT_DPAD_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (state->buttons & CONT_A) keys |= 1u << HAL_KEY_FIRE;
    if (state->buttons & CONT_B) keys |= 1u << HAL_KEY_ESC;
    if (state->buttons & CONT_START) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}
void console_hal_poll(void) { (void)console_input_poll(); }
uint16_t console_clock(void) { return (uint16_t)timer_ms_gettime64(); }
uint16_t console_clock_hz(void) { return 1000; }
ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {vram_s, 320, 240, 320, CONSOLE_RGB565};
    return canvas;
}
