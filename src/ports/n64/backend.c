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

/* Cartridge ROM streaming reader for large MVID v2 videos appended after
 * the flat ELF payload (see tools/build_console_ports.py build_n64).
 * Called strictly from the main thread (never from the AI audio ISR). */
#include <stdlib.h>
#include <string.h>
static uint8_t n64_vid_buf[512] __attribute__((aligned(16)));
static int n64_vid_ready;
static char n64_vid_name[16];
static uint32_t n64_vid_base;
static uint32_t n64_vid_size;

static void n64_dma_copy_aligned(void* dst, uint32_t rom_off, uint32_t len) {
    uint8_t* out = (uint8_t*)dst;
    while (len > 0) {
        uint32_t aligned_off = rom_off & ~1u;
        uint32_t skip = rom_off & 1u;
        uint32_t chunk = len + skip;
        if (chunk > sizeof(n64_vid_buf)) chunk = sizeof(n64_vid_buf);
        uint32_t dma_len = (chunk + 1u) & ~1u;
        dma_read(n64_vid_buf, 0x10000000u + aligned_off, dma_len);
        uint32_t take = chunk - skip;
        if (take > len) take = len;
        memcpy(out, n64_vid_buf + skip, take);
        out += take;
        rom_off += take;
        len -= take;
    }
}

static int n64_vid_open(const char* name) {
    uint32_t raw_size, table_off, magic, count, i, want_id;
    uint8_t hdr[8] __attribute__((aligned(8)));
    uint8_t ent[16] __attribute__((aligned(8)));
    if (!name || !*name) return 0;
    if (n64_vid_ready && strcmp(n64_vid_name, name) == 0) return 1;
    want_id = (name[0] == 'V' || name[0] == 'v') ? (uint32_t)strtoul(name + 1, NULL, 10) : 0u;
    if (!want_id) return 0;
    dma_read(hdr, 0x10000010u, 8);
    raw_size = ((uint32_t)hdr[0] << 24) | ((uint32_t)hdr[1] << 16) |
               ((uint32_t)hdr[2] << 8) | (uint32_t)hdr[3];
    table_off = (0x1000u + raw_size + 255u) & ~255u;
    /* n64tool may pad the base ROM past raw_size; scan forward on 256-byte
     * boundaries for the MVAR archive magic. */
    magic = 0;
    count = 0;
    for (uint32_t off = table_off; off < table_off + 0x40000u; off += 256u) {
        n64_dma_copy_aligned(hdr, off, 8);
        magic = ((uint32_t)hdr[0] << 24) | ((uint32_t)hdr[1] << 16) |
                ((uint32_t)hdr[2] << 8) | (uint32_t)hdr[3];
        if (magic == 0x4D564152u) { /* "MVAR" */
            table_off = off;
            count = ((uint32_t)hdr[4] << 24) | ((uint32_t)hdr[5] << 16) |
                    ((uint32_t)hdr[6] << 8) | (uint32_t)hdr[7];
            break;
        }
    }
    if (magic != 0x4D564152u || count > 32u) return 0;
    n64_vid_ready = 0;
    for (i = 0; i < count; i++) {
        uint32_t id, abs_off, sz;
        n64_dma_copy_aligned(ent, table_off + 8u + i * 16u, 16);
        id = ((uint32_t)ent[0] << 24) | ((uint32_t)ent[1] << 16) |
             ((uint32_t)ent[2] << 8) | (uint32_t)ent[3];
        abs_off = ((uint32_t)ent[4] << 24) | ((uint32_t)ent[5] << 16) |
                  ((uint32_t)ent[6] << 8) | (uint32_t)ent[7];
        sz = ((uint32_t)ent[8] << 24) | ((uint32_t)ent[9] << 16) |
             ((uint32_t)ent[10] << 8) | (uint32_t)ent[11];
        if (id == want_id) {
            size_t len = strlen(name);
            if (len >= sizeof(n64_vid_name)) len = sizeof(n64_vid_name) - 1;
            memcpy(n64_vid_name, name, len);
            n64_vid_name[len] = '\0';
            n64_vid_base = abs_off;
            n64_vid_size = sz;
            n64_vid_ready = 1;
            return 1;
        }
    }
    return 0;
}

int macondo_n64_read_range(const char* name, unsigned offset, void* buffer, unsigned size) {
    if (!buffer || !n64_vid_open(name)) return 0;
    if (offset > n64_vid_size || size > n64_vid_size - offset) return 0;
    n64_dma_copy_aligned(buffer, n64_vid_base + offset, size);
    return 1;
}
