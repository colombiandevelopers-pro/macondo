/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Copyright 2021 Colombian Developers. GPL-2.0. */
#include <libdragon.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"

static surface_t* frame;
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
    display_init(RESOLUTION_320x240, DEPTH_16_BPP, 2, GAMMA_NONE, FILTERS_RESAMPLE);
    joypad_init();
}
void console_video_shutdown(void) { display_close(); }
void console_video_begin(void) {
    frame = display_get();
    graphics_fill_screen(frame, graphics_make_color(0, 0, 0, 255));
}
void console_video_text(const char* s, int16_t x, int16_t y, uint8_t color) {
    (void)color;
    graphics_set_color(graphics_make_color(255, 255, 255, 255), 0);
    graphics_draw_text(frame, x, y, s);
}
void console_video_present(void) { display_show(frame); frame = NULL; }
uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    joypad_poll();
    if (!joypad_is_connected(JOYPAD_PORT_1)) return 0;
    /* HAL computes its own edges: include newly pressed buttons as well. */
    joypad_buttons_t b = joypad_get_buttons(JOYPAD_PORT_1);
    if (b.d_left) keys |= 1u << HAL_KEY_LEFT;
    if (b.d_right) keys |= 1u << HAL_KEY_RIGHT;
    if (b.d_up) keys |= 1u << HAL_KEY_UP;
    if (b.d_down) keys |= 1u << HAL_KEY_DOWN;
    if (b.a || b.z) keys |= 1u << HAL_KEY_FIRE;
    if (b.b) keys |= 1u << HAL_KEY_ESC;
    if (b.start) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}
uint16_t console_clock(void) { return (uint16_t)(TICKS_TO_MS(get_ticks())); }
uint16_t console_clock_hz(void) { return 1000; }
ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {(uint16_t*)frame->buffer, 320, 240, frame->stride/2, CONSOLE_RGBA5551};
    return canvas;
}
