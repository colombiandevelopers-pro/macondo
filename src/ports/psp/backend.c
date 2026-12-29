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
#ifdef MACONDO_HAS_VIDEO
#include <malloc.h>
#include <stdlib.h>
#include "../common/video.h"
#endif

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
typedef struct {
    const ConsoleImage *img;
    int16_t cx, cy, sx, sy;
    uint8_t flip, alpha, blend;
} PspHwSpr;
#define PSP_HW_SPR_CAP 64
static PspHwSpr psp_hw_spr[PSP_HW_SPR_CAP];
static uint8_t psp_hw_spr_count;
/* Scratch texture buffer for non-POT sprite uploads (up to 64x64). */
static uint16_t psp_spr_tex[PSP_HW_SPR_CAP][64 * 64] __attribute__((aligned(64)));
#ifdef MACONDO_HAS_VIDEO
static uint16_t *video_tex;
#endif
static unsigned int __attribute__((aligned(16))) gu_list[262144];
static bool video_ready;

void console_hw_begin_sprites(void) { psp_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    if (!video_ready || !image || !image->pixels || angle != 0) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (psp_hw_spr_count >= PSP_HW_SPR_CAP) return 0;
    uint8_t idx = psp_hw_spr_count++;
    uint16_t *dst = psp_spr_tex[idx];
    const uint16_t *src = (const uint16_t *)image->pixels;
    /* Sprite images are canonical RGBA5551 (R11..15, G6..10, B1..5, A0).
     * Convert to PSP GU_PSM_5551 (A15, B10..14, G5..9, R0..4). */
    for (uint16_t y = 0; y < image->height; y++) {
        uint16_t *row = dst + y * 64u;
        const uint16_t *srow = src + y * image->width;
        for (uint16_t x = 0; x < image->width; x++) {
            uint16_t p = srow[x];
            if (p & 1u) {
                uint16_t r = (p >> 11) & 31u;
                uint16_t g = (p >> 6) & 31u;
                uint16_t b = (p >> 1) & 31u;
                row[x] = (uint16_t)(0x8000u | (b << 10) | (g << 5) | r);
            } else {
                row[x] = 0u;
            }
        }
    }
    sceKernelDcacheWritebackRange(dst, 64u * image->height * 2u);
    psp_hw_spr[idx].img = image;
    psp_hw_spr[idx].cx = cx;
    psp_hw_spr[idx].cy = cy;
    psp_hw_spr[idx].sx = sx ? sx : 100;
    psp_hw_spr[idx].sy = sy ? sy : 100;
    psp_hw_spr[idx].flip = flip;
    psp_hw_spr[idx].alpha = alpha;
    psp_hw_spr[idx].blend = blend_mode;
    return 1;
}
void console_hw_end_sprites(void) {}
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
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    if (!video_ready) return;
    sceGuDisplay(GU_FALSE);
    sceGuTerm();
#ifdef MACONDO_HAS_VIDEO
    free(video_tex);
    video_tex = NULL;
#endif
    video_ready = false;
}

void console_video_begin(void) {
    /* Clear the full staging texture in one call.  A per-row memset loop makes
     * GCC reuse the imported memset() return value as the row pointer, which
     * hangs if the host/HLE stub returns 0; the padding rows are unused. */
    memset(frame_pixels, 0, sizeof(frame_pixels));
    psp_hw_spr_count = 0;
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
    sceGuTexFunc(GU_TFX_REPLACE, GU_TCC_RGBA);
    bool hud_overlay = false;
#ifdef MACONDO_HAS_VIDEO
    {
        const uint16_t *vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_BGR555 && vw && vh) {
            if (!video_tex)
                video_tex = (uint16_t *)memalign(64, 512u * 512u * sizeof(uint16_t));
            if (video_tex) {
                uint16_t cw = vw <= 512u ? vw : 512u;
                uint16_t ch = vh <= 512u ? vh : 512u;
                unsigned y;
                for (y = 0; y < ch; y++)
                    memcpy(video_tex + y * 512u, vp + (size_t)y * vw, (size_t)cw * sizeof(uint16_t));
                sceKernelDcacheWritebackRange(video_tex, 512u * ch * sizeof(uint16_t));
                int dx, dy, dw, dh;
                if (cw <= PSP_SCREEN_W && ch <= PSP_SCREEN_H) {
                    dw = cw; dh = ch;
                    dx = (PSP_SCREEN_W - dw) / 2;
                    dy = (PSP_SCREEN_H - dh) / 2;
                    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
                } else {
                    dw = PSP_SCREEN_W;
                    dh = (int)(((unsigned)ch * PSP_SCREEN_W) / cw);
                    if (dh > PSP_SCREEN_H) {
                        dh = PSP_SCREEN_H;
                        dw = (int)(((unsigned)cw * PSP_SCREEN_H) / ch);
                    }
                    dx = (PSP_SCREEN_W - dw) / 2;
                    dy = (PSP_SCREEN_H - dh) / 2;
                    sceGuTexFilter(GU_LINEAR, GU_LINEAR);
                }
                PspVertex *vtx = (PspVertex *)sceGuGetMemory(2 * sizeof(PspVertex));
                sceGuTexImage(0, 512, 512, 512, video_tex);
                sceGuTexFlush();
                vtx[0].u = 0; vtx[0].v = 0; vtx[0].color = 0xffffffffu;
                vtx[0].x = (short)dx; vtx[0].y = (short)dy; vtx[0].z = 0;
                vtx[1].u = cw; vtx[1].v = ch; vtx[1].color = 0xffffffffu;
                vtx[1].x = (short)(dx + dw); vtx[1].y = (short)(dy + dh); vtx[1].z = 0;
                sceGuDrawArray(GU_SPRITES,
                               GU_TEXTURE_16BIT | GU_COLOR_8888 | GU_VERTEX_16BIT | GU_TRANSFORM_2D,
                               2, NULL, vtx);
                hud_overlay = true;
            }
        }
    }
#endif
    sceGuTexImage(0, PSP_TEX_W, PSP_TEX_H, PSP_TEX_W, frame_pixels);
    /* The canvas is rewritten every frame, so invalidate the GE texture cache
     * after rebinding the buffer.  Without this the following draw can sample
     * the first uploaded frame forever. */
    sceGuTexFlush();
    sceGuTexFilter(GU_NEAREST, GU_NEAREST);
    if (hud_overlay) {
        sceGuEnable(GU_ALPHA_TEST);
        sceGuAlphaFunc(GU_GREATER, 0, 0xff);
    }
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
    if (hud_overlay) sceGuDisable(GU_ALPHA_TEST);
    /* Hardware GE sprite quads (scaled, flipped, alpha-blended on GPU). */
    if (psp_hw_spr_count) {
        int ox = (PSP_SCREEN_W - PSP_W) / 2;
        int oy = (PSP_SCREEN_H - PSP_H) / 2;
        sceGuEnable(GU_ALPHA_TEST);
        sceGuAlphaFunc(GU_GREATER, 0, 0xff);
        sceGuEnable(GU_BLEND);
        sceGuBlendFunc(GU_ADD, GU_SRC_ALPHA, GU_ONE_MINUS_SRC_ALPHA, 0, 0);
        sceGuTexFunc(GU_TFX_MODULATE, GU_TCC_RGBA);
        sceGuTexFilter(GU_NEAREST, GU_NEAREST);
        for (uint8_t i = 0; i < psp_hw_spr_count; i++) {
            const PspHwSpr *sp = &psp_hw_spr[i];
            int dw = ((int)sp->img->width * (sp->sx < 0 ? -sp->sx : sp->sx)) / 100;
            int dh = ((int)sp->img->height * (sp->sy < 0 ? -sp->sy : sp->sy)) / 100;
            if (dw < 1) dw = 1;
            if (dh < 1) dh = 1;
            int x0 = ox + sp->cx - (dw / 2);
            int y0 = oy + sp->cy - (dh / 2);
            uint16_t u0 = (sp->flip & 1u) ? sp->img->width : 0u;
            uint16_t u1 = (sp->flip & 1u) ? 0u : sp->img->width;
            uint16_t v0 = (sp->flip & 2u) ? sp->img->height : 0u;
            uint16_t v1 = (sp->flip & 2u) ? 0u : sp->img->height;
            uint32_t col = ((uint32_t)sp->alpha << 24) | 0x00FFFFFFu;
            PspVertex *sv = (PspVertex *)sceGuGetMemory(2 * sizeof(PspVertex));
            sceGuTexImage(0, 64, 64, 64, psp_spr_tex[i]);
            sceGuTexFlush();
            sv[0].u = u0; sv[0].v = v0; sv[0].color = col;
            sv[0].x = (short)x0; sv[0].y = (short)y0; sv[0].z = 0;
            sv[1].u = u1; sv[1].v = v1; sv[1].color = col;
            sv[1].x = (short)(x0 + dw); sv[1].y = (short)(y0 + dh); sv[1].z = 0;
            sceGuDrawArray(GU_SPRITES,
                           GU_TEXTURE_16BIT | GU_COLOR_8888 | GU_VERTEX_16BIT | GU_TRANSFORM_2D,
                           2, NULL, sv);
        }
        sceGuDisable(GU_BLEND);
        sceGuDisable(GU_ALPHA_TEST);
        sceGuTexFunc(GU_TFX_REPLACE, GU_TCC_RGBA);
    }
    sceGuFinish();
    sceGuSync(0, 0);
    sceDisplayWaitVblankStart();
    sceGuSwapBuffers();
}

uint16_t console_input_poll_ex(void) {
    static uint16_t keys;
    static bool analog_init;
    SceCtrlData pad;
    uint16_t next = 0;
    if (!analog_init) {
        sceCtrlSetSamplingCycle(0);
        sceCtrlSetSamplingMode(PSP_CTRL_MODE_ANALOG);
        analog_init = true;
    }
    if (sceCtrlPeekBufferPositive(&pad, 1) > 0) {
        if (pad.Buttons & PSP_CTRL_LEFT) next |= 1u << HAL_KEY_LEFT;
        if (pad.Buttons & PSP_CTRL_RIGHT) next |= 1u << HAL_KEY_RIGHT;
        if (pad.Buttons & PSP_CTRL_UP) next |= 1u << HAL_KEY_UP;
        if (pad.Buttons & PSP_CTRL_DOWN) next |= 1u << HAL_KEY_DOWN;
        if (pad.Lx < 64u) next |= 1u << HAL_KEY_LEFT;
        else if (pad.Lx > 192u) next |= 1u << HAL_KEY_RIGHT;
        if (pad.Ly < 64u) next |= 1u << HAL_KEY_UP;
        else if (pad.Ly > 192u) next |= 1u << HAL_KEY_DOWN;
        if (pad.Buttons & PSP_CTRL_CROSS) next |= 1u << HAL_KEY_FIRE;
        if (pad.Buttons & (PSP_CTRL_CIRCLE | PSP_CTRL_SQUARE)) next |= 1u << HAL_KEY_ESC;
        if (pad.Buttons & PSP_CTRL_START) next |= 1u << HAL_KEY_ENTER;
        if (pad.Buttons & PSP_CTRL_SELECT) next |= 1u << HAL_KEY_SELECT;
        if (pad.Buttons & PSP_CTRL_TRIANGLE) next |= 1u << HAL_KEY_X;
        if (pad.Buttons & PSP_CTRL_SQUARE) next |= 1u << HAL_KEY_Y;
        if (pad.Buttons & PSP_CTRL_LTRIGGER) next |= 1u << HAL_KEY_L;
        if (pad.Buttons & PSP_CTRL_RTRIGGER) next |= 1u << HAL_KEY_R;
    }
    keys = next;
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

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
