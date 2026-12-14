/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PSP backend: GU 320x240 RGBA5551 texture, hardware PCM output and
 * controller input. GPL-2.0. */
#include <pspkernel.h>
#include <pspdisplay.h>
#include <pspctrl.h>
#include <pspaudio.h>
#include <pspgu.h>
#include <psprtc.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"

PSP_MODULE_INFO("Macondo", 0, 1, 0);
PSP_MAIN_THREAD_ATTR(THREAD_ATTR_USER | THREAD_ATTR_VFPU);

#define PSP_W 320
#define PSP_H 240
#define PSP_SCREEN_W 480
#define PSP_SCREEN_H 272
#define PSP_BUF_W 512
#define PSP_FRAME_SIZE (PSP_BUF_W * PSP_SCREEN_H * 2)
#define PSP_TEX_W 512
#define PSP_TEX_H 256
#define PSP_AUDIO_RATE 44100
#define PSP_AUDIO_FRAMES 1024
#define PSP_AUDIO_CHANNEL 0

typedef struct {
    unsigned short u, v;
    unsigned int color;
    short x, y, z;
} PspVertex;

static uint16_t frame_pixels[PSP_TEX_W * PSP_TEX_H] __attribute__((aligned(64)));
static unsigned int __attribute__((aligned(16))) gu_list[262144];
static bool video_ready;
static bool audio_ready;
static volatile bool audio_stop;
static SceUID audio_thread = -1;
static int16_t audio_buffer[2][PSP_AUDIO_FRAMES * 2] __attribute__((aligned(64)));

/* One hardware channel fed by its own thread. The blocking output call paces
 * the mixer at exactly the playback rate and never stalls the game loop. (The
 * old three-channel rotation played its channels simultaneously, so blocks
 * overlapped and the sound came out garbled.) */
static int audio_thread_main(SceSize args, void *argp) {
    unsigned index = 0;
    (void)args; (void)argp;
    while (!audio_stop) {
        console_audio_mix(audio_buffer[index], PSP_AUDIO_FRAMES, PSP_AUDIO_RATE);
        sceKernelDcacheWritebackRange(audio_buffer[index], sizeof(audio_buffer[index]));
        sceAudioOutputPannedBlocking(PSP_AUDIO_CHANNEL, PSP_AUDIO_VOLUME_MAX,
                                     PSP_AUDIO_VOLUME_MAX, audio_buffer[index]);
        index ^= 1u;
    }
    return 0;
}

bool console_audio_platform_init(void) {
    memset(audio_buffer, 0, sizeof(audio_buffer));
    if (sceAudioChReserve(PSP_AUDIO_CHANNEL, PSP_AUDIO_FRAMES, PSP_AUDIO_FORMAT_STEREO) < 0)
        return false;
    audio_stop = false;
    audio_thread = sceKernelCreateThread("macondo_audio", audio_thread_main, 0x12, 0x10000, 0, NULL);
    if (audio_thread < 0) {
        sceAudioChRelease(PSP_AUDIO_CHANNEL);
        return false;
    }
    audio_ready = true;
    sceKernelStartThread(audio_thread, 0, NULL);
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    audio_stop = true;
    sceKernelWaitThreadEnd(audio_thread, NULL);
    sceKernelDeleteThread(audio_thread);
    sceAudioChRelease(PSP_AUDIO_CHANNEL);
    audio_thread = -1;
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    /* Mixing runs on the audio thread. */
}
void console_video_init(void) {
    sceGuInit();
    sceGuStart(GU_DIRECT, gu_list);
    sceGuDrawBuffer(GU_PSM_5650, (void *)0, PSP_BUF_W);
    sceGuDispBuffer(PSP_SCREEN_W, PSP_SCREEN_H, (void *)PSP_FRAME_SIZE, PSP_BUF_W);
    sceGuDepthBuffer((void *)(PSP_FRAME_SIZE * 2), PSP_BUF_W);
    sceGuOffset(2048 - (PSP_SCREEN_W / 2), 2048 - (PSP_SCREEN_H / 2));
    sceGuViewport(2048, 2048, PSP_SCREEN_W, PSP_SCREEN_H);
    sceGuScissor(0, 0, PSP_SCREEN_W, PSP_SCREEN_H);
    sceGuEnable(GU_SCISSOR_TEST);
    /* Texture mapping is disabled by default in the GU; without this the
     * 320x240 quad is drawn as an untextured white rectangle. */
    sceGuEnable(GU_TEXTURE_2D);
    /* PSP 16-bit formats keep red in the low bits (BGR order), so GU_PSM_5551
     * matches the A1B5G5R5 pixels produced for CONSOLE_BGR555. */
    sceGuTexMode(GU_PSM_5551, 0, 0, 0);
    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
    sceGuTexWrap(GU_CLAMP, GU_CLAMP);
    sceGuFinish();
    sceGuSync(0, 0);
    sceDisplayWaitVblankStart();
    sceGuDisplay(GU_TRUE);
    sceCtrlSetSamplingCycle(0);
    sceCtrlSetSamplingMode(PSP_CTRL_MODE_ANALOG);
    memset(frame_pixels, 0, sizeof(frame_pixels));
    video_ready = true;
}

void console_video_shutdown(void) {
    if (!video_ready) return;
    sceGuDisplay(GU_FALSE);
    sceGuTerm();
    video_ready = false;
}

void console_video_begin(void) {
    /* Clear the full staging texture in one call.  A per-row memset loop makes
     * GCC reuse the imported memset() return value as the row pointer, which
     * hangs if the host/HLE stub returns 0; the padding rows are unused. */
    memset(frame_pixels, 0, sizeof(frame_pixels));
}

void console_video_present(void) {
    PspVertex *vertices;
    if (!video_ready) return;
    sceKernelDcacheWritebackRange(frame_pixels, PSP_TEX_W * PSP_H * sizeof(uint16_t));
    sceGuStart(GU_DIRECT, gu_list);
    vertices = (PspVertex *)sceGuGetMemory(2 * sizeof(PspVertex));
    sceGuClearColor(0xff000000);
    sceGuClear(GU_COLOR_BUFFER_BIT);
    /* PSP 16-bit formats keep red in the low bits (BGR order), so GU_PSM_5551
     * matches the A1B5G5R5 pixels produced for CONSOLE_BGR555. */
    sceGuTexMode(GU_PSM_5551, 0, 0, 0);
    sceGuTexImage(0, PSP_TEX_W, PSP_TEX_H, PSP_TEX_W, frame_pixels);
    /* The canvas is rewritten every frame, so invalidate the GE texture cache
     * after rebinding the buffer.  Without this the following draw can sample
     * the first uploaded frame forever. */
    sceGuTexFlush();
    sceGuTexFunc(GU_TFX_REPLACE, GU_TCC_RGBA);
    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
    vertices[0].u = 0;
    vertices[0].v = 0;
    vertices[0].color = 0xffffffffu;
    vertices[0].x = (PSP_SCREEN_W - PSP_W) / 2;
    vertices[0].y = (PSP_SCREEN_H - PSP_H) / 2;
    vertices[0].z = 0;
    vertices[1].u = PSP_W;
    vertices[1].v = PSP_H;
    vertices[1].color = 0xffffffffu;
    vertices[1].x = vertices[0].x + PSP_W;
    vertices[1].y = vertices[0].y + PSP_H;
    vertices[1].z = 0;
    sceGuDrawArray(GU_SPRITES,
                   GU_TEXTURE_16BIT | GU_COLOR_8888 | GU_VERTEX_16BIT | GU_TRANSFORM_2D,
                   2, NULL, vertices);
    sceGuFinish();
    sceGuSync(0, 0);
    sceDisplayWaitVblankStart();
    sceGuSwapBuffers();
}

uint8_t console_input_poll(void) {
    static uint8_t keys;
    SceCtrlData pad;
    uint8_t next = 0;
    if (sceCtrlPeekBufferPositive(&pad, 1) > 0) {
        if (pad.Buttons & PSP_CTRL_LEFT) next |= 1u << HAL_KEY_LEFT;
        if (pad.Buttons & PSP_CTRL_RIGHT) next |= 1u << HAL_KEY_RIGHT;
        if (pad.Buttons & PSP_CTRL_UP) next |= 1u << HAL_KEY_UP;
        if (pad.Buttons & PSP_CTRL_DOWN) next |= 1u << HAL_KEY_DOWN;
        if (pad.Buttons & (PSP_CTRL_CROSS | PSP_CTRL_SQUARE)) next |= 1u << HAL_KEY_FIRE;
        if (pad.Buttons & (PSP_CTRL_CIRCLE | PSP_CTRL_SELECT)) next |= 1u << HAL_KEY_ESC;
        if (pad.Buttons & (PSP_CTRL_START | PSP_CTRL_TRIANGLE)) next |= 1u << HAL_KEY_ENTER;
    }
    keys = next;
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)(sceKernelGetSystemTimeWide() / 1000);
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {frame_pixels, PSP_W, PSP_H, PSP_TEX_W, CONSOLE_BGR555};
    return canvas;
}
