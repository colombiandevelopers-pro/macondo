/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nintendo 3DS backend. The shared rasterizer targets a 320x240 RGB565
 * staging canvas that is centred in the 400x240 top framebuffer. Audio uses
 * libctru's NDSP stream. GPL-2.0. */
#include <3ds.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"

#define CTR_AUDIO_RATE 48000
#define CTR_AUDIO_FRAMES 1024
#define CTR_AUDIO_BUFFERS 2
#define CTR_TOP_WIDTH 400
#define CTR_TOP_HEIGHT 240
#define CTR_LEFT ((CTR_TOP_WIDTH - 320) / 2)

static uint16_t* staging;
static ndspWaveBuf wave_buffers[CTR_AUDIO_BUFFERS];
static int16_t* wave_data[CTR_AUDIO_BUFFERS];
static bool audio_ready;

static void audio_fill(ndspWaveBuf* buffer) {
    console_audio_mix(buffer->data_pcm16, buffer->nsamples, CTR_AUDIO_RATE);
    DSP_FlushDataCache(buffer->data_pcm16, buffer->nsamples * 4);
    ndspChnWaveBufAdd(0, buffer);
}

bool console_audio_platform_init(void) {
    float mix[12];
    if (R_FAILED(ndspInit())) return false;
    ndspSetOutputMode(NDSP_OUTPUT_STEREO);
    ndspChnSetInterp(0, NDSP_INTERP_LINEAR);
    ndspChnSetRate(0, CTR_AUDIO_RATE);
    ndspChnSetFormat(0, NDSP_FORMAT_STEREO_PCM16);
    memset(mix, 0, sizeof(mix));
    mix[0] = 1.0f;
    mix[1] = 1.0f;
    ndspChnSetMix(0, mix);
    memset(wave_buffers, 0, sizeof(wave_buffers));
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++) {
        wave_data[i] = (int16_t*)linearAlloc(CTR_AUDIO_FRAMES * 4);
        if (!wave_data[i]) {
            ndspExit();
            return false;
        }
        memset(wave_data[i], 0, CTR_AUDIO_FRAMES * 4);
        wave_buffers[i].data_vaddr = wave_data[i];
        wave_buffers[i].nsamples = CTR_AUDIO_FRAMES;
    }
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++) audio_fill(&wave_buffers[i]);
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    ndspExit();
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++) {
        if (wave_data[i]) linearFree(wave_data[i]);
        wave_data[i] = NULL;
    }
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    if (!audio_ready) return;
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++)
        if (wave_buffers[i].status == NDSP_WBUF_DONE) audio_fill(&wave_buffers[i]);
}

void console_video_init(void) {
    u8* bottom;
    gfxInitDefault();
    gfxSet3D(false);
    /* The game renders on the top screen; keep the touch screen black. */
    bottom = gfxGetFramebuffer(GFX_BOTTOM, GFX_LEFT, NULL, NULL);
    if (bottom) memset(bottom, 0, 320 * 240 * 3);
    staging = (uint16_t*)linearAlloc(320 * 240 * sizeof(uint16_t));
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
}

void console_video_shutdown(void) {
    if (staging) linearFree(staging);
    staging = NULL;
    gfxExit();
}

void console_video_begin(void) {
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
}

void console_video_present(void) {
    u8* framebuffer = gfxGetFramebuffer(GFX_TOP, GFX_LEFT, NULL, NULL);
    u8* bottom = gfxGetFramebuffer(GFX_BOTTOM, GFX_LEFT, NULL, NULL);
    if (staging && framebuffer) {
        /* The 3DS framebuffer is stored column-major as BGR8 and bottom-up:
         * row 0 of the screen lives at the end of each column. */
        for (unsigned x = 0; x < CTR_TOP_WIDTH; x++) {
            u8* column = framebuffer + x * CTR_TOP_HEIGHT * 3u;
            if (x < CTR_LEFT || x >= CTR_LEFT + 320u) {
                memset(column, 0, CTR_TOP_HEIGHT * 3u);
                continue;
            }
            {
                unsigned sx = x - CTR_LEFT;
                for (unsigned y = 0; y < CTR_TOP_HEIGHT; y++) {
                    uint16_t pixel = staging[y * 320u + sx];
                    u8* out = column + (CTR_TOP_HEIGHT - 1u - y) * 3u;
                    out[0] = (u8)((pixel & 0x1f) << 3);
                    out[1] = (u8)(((pixel >> 5) & 0x3f) << 2);
                    out[2] = (u8)(((pixel >> 11) & 0x1f) << 3);
                }
            }
        }
    }
    /* Both 3DS screens are double buffered, so keep the touch screen black on
     * every frame instead of only clearing the initial back buffer. */
    if (bottom) memset(bottom, 0, 320 * 240 * 3);
    /* Flush the buffer we just wrote before it becomes the displayed one. */
    gfxFlushBuffers();
    gfxSwapBuffers();
    gspWaitForVBlank();
}

uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    u32 buttons;
    if (!aptMainLoop()) keys |= 1u << HAL_KEY_ESC;
    hidScanInput();
    buttons = hidKeysHeld();
    if (buttons & KEY_DLEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & KEY_DRIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & KEY_DUP) keys |= 1u << HAL_KEY_UP;
    if (buttons & KEY_DDOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & (KEY_A | KEY_X)) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & KEY_B) keys |= 1u << HAL_KEY_ESC;
    if (buttons & KEY_START) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)osGetTime();
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {staging, 320, 240, 320, CONSOLE_RGB565};
    return canvas;
}
