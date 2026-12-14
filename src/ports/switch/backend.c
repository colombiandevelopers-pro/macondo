/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nintendo Switch backend. The shared rasterizer targets a 320x240
 * RGB565 staging canvas which is nearest-neighbour scaled to the 1280x720
 * linear framebuffer. Audio streams through audout. GPL-2.0. */
#include <switch.h>
#include <malloc.h>
#include <stdlib.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"

#define NX_AUDIO_RATE 48000
#define NX_AUDIO_FRAMES 1024
#define NX_AUDIO_BUFFERS 3

typedef struct {
    AudioOutBuffer header;
    int16_t* data;
} SwitchAudioBuffer;

static Framebuffer framebuffer;
static bool framebuffer_ready;
static uint16_t* staging;
static PadState pad;
static SwitchAudioBuffer audio_buffers[NX_AUDIO_BUFFERS];
static bool audio_ready;

static void audio_fill(SwitchAudioBuffer* buffer) {
    console_audio_mix(buffer->data, NX_AUDIO_FRAMES, NX_AUDIO_RATE);
    buffer->header.next = NULL;
    buffer->header.buffer = buffer->data;
    buffer->header.buffer_size = NX_AUDIO_FRAMES * 4;
    buffer->header.data_size = NX_AUDIO_FRAMES * 4;
    buffer->header.data_offset = 0;
    audoutAppendAudioOutBuffer(&buffer->header);
}

bool console_audio_platform_init(void) {
    if (R_FAILED(audoutInitialize())) return false;
    if (R_FAILED(audoutStartAudioOut())) {
        audoutExit();
        return false;
    }
    memset(audio_buffers, 0, sizeof(audio_buffers));
    for (unsigned i = 0; i < NX_AUDIO_BUFFERS; i++) {
        audio_buffers[i].data = (int16_t*)memalign(0x1000, NX_AUDIO_FRAMES * 4);
        if (!audio_buffers[i].data) {
            audoutStopAudioOut();
            audoutExit();
            return false;
        }
        memset(audio_buffers[i].data, 0, NX_AUDIO_FRAMES * 4);
    }
    for (unsigned i = 0; i < NX_AUDIO_BUFFERS; i++) audio_fill(&audio_buffers[i]);
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    audoutStopAudioOut();
    audoutExit();
    for (unsigned i = 0; i < NX_AUDIO_BUFFERS; i++) {
        free(audio_buffers[i].data);
        audio_buffers[i].data = NULL;
    }
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    AudioOutBuffer* released = NULL;
    u32 count = 0;
    if (!audio_ready) return;
    if (R_FAILED(audoutGetReleasedAudioOutBuffer(&released, &count))) return;
    (void)count;
    while (released) {
        AudioOutBuffer* next = released->next;
        SwitchAudioBuffer* buffer = (SwitchAudioBuffer*)released;
        buffer->header.next = NULL;
        audio_fill(buffer);
        released = next;
    }
}

void console_video_init(void) {
    framebuffer_ready = R_SUCCEEDED(framebufferCreate(
        &framebuffer, nwindowGetDefault(), 1280, 720, PIXEL_FORMAT_RGB_565, 2));
    if (framebuffer_ready && R_FAILED(framebufferMakeLinear(&framebuffer)))
        framebuffer_ready = false;
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    padInitializeDefault(&pad);
    staging = (uint16_t*)memalign(0x1000, 320 * 240 * sizeof(uint16_t));
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
}

void console_video_shutdown(void) {
    if (framebuffer_ready) framebufferClose(&framebuffer);
    framebuffer_ready = false;
    free(staging);
    staging = NULL;
}

void console_video_begin(void) {
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
}

void console_video_present(void) {
    if (framebuffer_ready && staging) {
        u32 stride = 0;
        void* base = framebufferBegin(&framebuffer, &stride);
        if (base) {
            /* 320x240 is 4:3, so it scales to 960x720 and is pillarboxed
             * inside the 1280x720 window instead of being stretched. */
            const unsigned content_width = 320u * 3u;
            const unsigned left = (1280u - content_width) / 2u;
            for (unsigned y = 0; y < 720; y++) {
                uint16_t* destination = (uint16_t*)((u8*)base + y * stride);
                const uint16_t* source = staging + (y / 3u) * 320u;
                for (unsigned x = 0; x < left; x++) destination[x] = 0;
                for (unsigned x = 0; x < content_width; x++)
                    destination[left + x] = source[x / 3u];
                for (unsigned x = left + content_width; x < 1280; x++)
                    destination[x] = 0;
            }
            framebufferEnd(&framebuffer);
        }
    }
}

uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    u64 buttons;
    if (!appletMainLoop()) {
        /* appletMainLoop() returns false when the OS wants the applet to
         * terminate (HOME menu close, power, etc.).  The shared event loop
         * has no exit condition, so shut down here instead of spinning in
         * framebufferBegin() after the compositor stops serving buffers. */
        console_audio_shutdown();
        console_video_shutdown();
        exit(0);
    }
    padUpdate(&pad);
    buttons = padGetButtons(&pad);
    if (buttons & HidNpadButton_Left) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & HidNpadButton_Right) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & HidNpadButton_Up) keys |= 1u << HAL_KEY_UP;
    if (buttons & HidNpadButton_Down) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & (HidNpadButton_A | HidNpadButton_X)) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & HidNpadButton_B) keys |= 1u << HAL_KEY_ESC;
    if (buttons & HidNpadButton_Plus) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    u64 frequency = armGetSystemTickFreq();
    if (!frequency) return 0;
    return (uint16_t)(armGetSystemTick() / (frequency / 1000u));
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {staging, 320, 240, 320, CONSOLE_RGB565};
    return canvas;
}
