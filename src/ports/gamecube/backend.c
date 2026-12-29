/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native GameCube backend. The shared software rasterizer draws into a
 * 320x240 RGB565 staging buffer; the GX hardware scales that texture to the
 * full screen. Audio streams through AESND's callback. GPL-2.0. */
#include <gccore.h>
#include <ogcsys.h>
#include <ogc/lwp_watchdog.h>
#include <aesndlib.h>
#if MACONDO_TARGET_PORT == 40
#include <wiiuse/wpad.h>
#endif
#include <malloc.h>
#include <string.h>
#include <math.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

/* GX tiled textures use a power-of-two tile-grid stride, so the 320x240
 * image occupies the top-left corner of a power-of-two RGB565 texture and
 * the quad samples only that region.  The tiled copy below still moves whole
 * aligned 8-byte source rows (four pixels) at a time.
 *
 * The staging texture is 1024x256 instead of 512x256 for emulator
 * compatibility.  Dolphin decides whether a bound texture changed by hashing
 * only a sparse, evenly spaced subset of its 8-byte words (128 samples by
 * default).  On a 512x256 canvas every sampled word falls inside the visible
 * 320x240 area, so a moving 16x16 sprite that avoids those words leaves the
 * hash unchanged and Dolphin keeps drawing the stale first frame forever.
 * With 1024x256, sampled words at offsets 320..1023 (tile row 0, x>=320)
 * lie in the right-hand padding outside the quad; upload_texture() flips
 * that padding every frame so the sampled hash always changes and Dolphin
 * re-decodes the full image.  The padding is never sampled by the visible
 * quad, so real GX hardware output is identical. */
#define GX_TEX_WIDTH 1024
#define GX_TEX_HEIGHT 256
#define GX_TEX_PAD_BEGIN ((320u / 4u) * 16u)
#define GX_TEX_PAD_END ((GX_TEX_WIDTH / 4u) * 16u)
#define GX_FIFO_SIZE (256 * 1024)

static GXRModeObj* video_mode;
static void* framebuffer[2];
static unsigned framebuffer_index = 1;
static void* fifo;
static GXTexObj texture;
static uint16_t* staging;
static uint16_t* texture_pixels;
typedef struct {
    GXTexObj tex;
    int16_t cx, cy, sx, sy, angle;
    uint16_t w, h;
    uint8_t flip, alpha;
} GxHwSpr;
#define GX_HW_SPR_CAP 32
static GxHwSpr gx_hw_spr[GX_HW_SPR_CAP];
static uint16_t gx_spr_pixels[GX_HW_SPR_CAP][64 * 64] __attribute__((aligned(32)));
static uint8_t gx_hw_spr_count;

void console_hw_begin_sprites(void) { gx_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!staging || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (gx_hw_spr_count >= GX_HW_SPR_CAP) return 0;
    uint8_t idx = gx_hw_spr_count;
    uint16_t *dst = gx_spr_pixels[idx];
    const uint16_t *src = (const uint16_t *)image->pixels;
    /* Pack RGB565 into 4x4-tiled GX_TF_RGB5A3 (bit15=1 opaque RGB555, 0x0000 transp). */
    for (unsigned ty = 0; ty < 64u; ty += 4u) {
        for (unsigned tx = 0; tx < 64u; tx += 4u) {
            for (unsigned py = 0; py < 4u; py++) {
                for (unsigned px = 0; px < 4u; px++) {
                    unsigned sx_i = tx + px, sy_i = ty + py;
                    uint16_t out = 0u;
                    if (sx_i < image->width && sy_i < image->height) {
                        uint16_t c = src[sy_i * image->width + sx_i];
                        if (c) {
                            out = (uint16_t)(0x8000u |
                                             ((c & 0xF800u) >> 1) |
                                             ((c & 0x07C0u) >> 1) |
                                             (c & 0x001Fu));
                        }
                    }
                    *dst++ = out;
                }
            }
        }
    }
    DCFlushRange(gx_spr_pixels[idx], sizeof(gx_spr_pixels[0]));
    GX_InitTexObj(&gx_hw_spr[idx].tex, gx_spr_pixels[idx], 64, 64,
                  GX_TF_RGB5A3, GX_CLAMP, GX_CLAMP, GX_FALSE);
    GX_InitTexObjLOD(&gx_hw_spr[idx].tex, GX_NEAR, GX_NEAR, 0.0f, 0.0f, 0.0f,
                     GX_FALSE, GX_FALSE, GX_ANISO_1);
    gx_hw_spr[idx].cx = cx;
    gx_hw_spr[idx].cy = cy;
    gx_hw_spr[idx].sx = sx ? sx : 100;
    gx_hw_spr[idx].sy = sy ? sy : 100;
    gx_hw_spr[idx].angle = angle;
    gx_hw_spr[idx].w = image->width;
    gx_hw_spr[idx].h = image->height;
    gx_hw_spr[idx].flip = flip;
    gx_hw_spr[idx].alpha = alpha;
    gx_hw_spr_count++;
    return 1;
}
void console_hw_end_sprites(void) {}
#ifdef MACONDO_HAS_VIDEO
#define GX_VID_TEX_WIDTH 1024u
#define GX_VID_TEX_HEIGHT 512u
#define GX_VID_PAD_BEGIN ((640u / 4u) * 16u)
#define GX_VID_PAD_END ((GX_VID_TEX_WIDTH / 4u) * 16u)
static uint16_t* video_composite;
static uint16_t* video_tex_pixels;
static GXTexObj video_texture;
static bool video_tex_ready;
#endif

static void audio_callback(void* buffer, u32 length) {
    /* AESND reports the stereo PCM16 byte count; the mixer wants frames. */
    console_audio_mix((int16_t*)buffer, length / 4, 48000);
}

bool console_audio_platform_init(void) {
    AESND_Init();
    AESND_RegisterAudioCallback(audio_callback);
    AESND_Pause(false);
    return true;
}

void console_audio_platform_shutdown(void) {
    AESND_RegisterAudioCallback(NULL);
    AESND_Pause(true);
}

void console_audio_platform_pump(void) {
    /* AESND calls the registered callback on its own DSP thread. */
}

static void upload_texture(void) {
    unsigned x, y;
    /* GX_TF_RGB565 stores 4x4 tiles in eight 32-bit words.  A source row of
     * four pixels is therefore one aligned 8-byte block, and the destination
     * stride advances one 32-byte tile. */
    for (y = 0; y < 240; y += 4) {
        const uint16_t* source = staging + y * 320u;
        uint16_t* destination = texture_pixels +
            ((y >> 2) * (GX_TEX_WIDTH >> 2)) * 16;
        for (x = 0; x < 320; x += 4) {
            /* One 4-pixel source row is an aligned 8-byte block, and the
             * compiler expands each constant-size copy to 32-bit moves. */
            memcpy(destination, source + x, 8);
            memcpy(destination + 4, source + 320 + x, 8);
            memcpy(destination + 8, source + 640 + x, 8);
            memcpy(destination + 12, source + 960 + x, 8);
            destination += 16;
        }
    }
    /* Touch the right-hand padding of every tile row (outside the sampled
     * quad) so Dolphin's sampled texture hash changes every frame; flipping
     * only tile row 0 is not enough because the sample stride can skip it. */
    for (y = 0; y < GX_TEX_HEIGHT / 4; y++) {
        uint16_t* pad = texture_pixels + (y * (GX_TEX_WIDTH / 4)) * 16;
        for (x = GX_TEX_PAD_BEGIN; x < GX_TEX_PAD_END; x++)
            pad[x] ^= 1u;
    }
    DCFlushRange(texture_pixels, GX_TEX_WIDTH * GX_TEX_HEIGHT * sizeof(uint16_t));
}

void console_video_init(void) {
    Mtx identity;
    Mtx44 projection;

    VIDEO_Init();
    PAD_Init();
#if MACONDO_TARGET_PORT == 40
    WPAD_Init();
#endif

    video_mode = VIDEO_GetPreferredMode(NULL);
    framebuffer[0] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(video_mode));
    framebuffer[1] = MEM_K0_TO_K1(SYS_AllocateFramebuffer(video_mode));
    VIDEO_Configure(video_mode);
    VIDEO_ClearFrameBuffer(video_mode, framebuffer[0], COLOR_BLACK);
    VIDEO_ClearFrameBuffer(video_mode, framebuffer[1], COLOR_BLACK);
    VIDEO_SetNextFramebuffer(framebuffer[0]);
    VIDEO_SetBlack(FALSE);
    VIDEO_Flush();
    VIDEO_WaitVSync();
    if (video_mode->viTVMode & VI_NON_INTERLACE) VIDEO_WaitVSync();

    fifo = memalign(32, GX_FIFO_SIZE);
    memset(fifo, 0, GX_FIFO_SIZE);
    GX_Init(fifo, GX_FIFO_SIZE);
    GX_SetCopyClear((GXColor){0, 0, 0, 0xff}, 0x00ffffff);
    GX_SetViewport(0, 0, video_mode->fbWidth, video_mode->efbHeight, 0, 1);
    GX_SetScissor(0, 0, video_mode->fbWidth, video_mode->efbHeight);
    GX_SetDispCopySrc(0, 0, video_mode->fbWidth, video_mode->efbHeight);
    GX_SetDispCopyYScale((f32)video_mode->xfbHeight / (f32)video_mode->efbHeight);
    GX_SetDispCopyDst(video_mode->fbWidth, video_mode->xfbHeight);
    GX_SetCopyFilter(video_mode->aa, video_mode->sample_pattern, GX_TRUE, video_mode->vfilter);
    GX_SetFieldMode(video_mode->field_rendering,
                    (video_mode->viHeight == 2 * video_mode->xfbHeight) ? GX_ENABLE : GX_DISABLE);
    GX_SetPixelFmt(GX_PF_RGB8_Z24, GX_ZC_LINEAR);
    GX_SetDispCopyGamma(GX_GM_1_0);
    GX_SetCullMode(GX_CULL_NONE);
    GX_SetZMode(GX_FALSE, GX_LEQUAL, GX_FALSE);
    GX_SetColorUpdate(GX_TRUE);

    GX_ClearVtxDesc();
    GX_SetVtxDesc(GX_VA_POS, GX_DIRECT);
    GX_SetVtxDesc(GX_VA_TEX0, GX_DIRECT);
    GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_POS, GX_POS_XY, GX_F32, 0);
    GX_SetVtxAttrFmt(GX_VTXFMT0, GX_VA_TEX0, GX_TEX_ST, GX_F32, 0);
    GX_SetNumTexGens(1);
    GX_SetTexCoordGen(GX_TEXCOORD0, GX_TG_MTX2x4, GX_TG_TEX0, GX_IDENTITY);
    GX_SetTevOp(GX_TEVSTAGE0, GX_REPLACE);
    GX_SetTevOrder(GX_TEVSTAGE0, GX_TEXCOORD0, GX_TEXMAP0, GX_COLORNULL);
    GX_SetNumChans(0);
    GX_SetNumTevStages(1);

    guMtxIdentity(identity);
    guMtx44Identity(projection);
    GX_LoadPosMtxImm(identity, GX_PNMTX0);
    GX_LoadProjectionMtx(projection, GX_ORTHOGRAPHIC);
    GX_SetCurrentMtx(GX_PNMTX0);

    staging = (uint16_t*)memalign(32, 320 * 240 * sizeof(uint16_t));
    texture_pixels = (uint16_t*)memalign(32, GX_TEX_WIDTH * GX_TEX_HEIGHT * sizeof(uint16_t));
    memset(staging, 0, 320 * 240 * sizeof(uint16_t));
    memset(texture_pixels, 0, GX_TEX_WIDTH * GX_TEX_HEIGHT * sizeof(uint16_t));
    DCFlushRange(texture_pixels, GX_TEX_WIDTH * GX_TEX_HEIGHT * sizeof(uint16_t));
    GX_InitTexObj(&texture, texture_pixels, GX_TEX_WIDTH, GX_TEX_HEIGHT,
                  GX_TF_RGB565, GX_CLAMP, GX_CLAMP, GX_FALSE);
    GX_InitTexObjFilterMode(&texture, GX_NEAR, GX_NEAR);
#ifdef MACONDO_HAS_VIDEO
    video_composite = NULL;
    video_tex_pixels = NULL;
    video_tex_ready = false;
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    free(staging);
    free(texture_pixels);
    staging = NULL;
    texture_pixels = NULL;
#ifdef MACONDO_HAS_VIDEO
    free(video_composite);
    free(video_tex_pixels);
    video_composite = NULL;
    video_tex_pixels = NULL;
    video_tex_ready = false;
#endif
    VIDEO_SetBlack(TRUE);
    VIDEO_Flush();
}

void console_video_begin(void) {
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
    gx_hw_spr_count = 0;
}

void console_video_present(void) {
    const float s_max = 320.0f / (float)GX_TEX_WIDTH;
    const float t_max = 240.0f / (float)GX_TEX_HEIGHT;

    if (!staging || !texture_pixels) return;
#ifdef MACONDO_HAS_VIDEO
    {
        const uint16_t* vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_RGB565 && vw && vh) {
            if (!video_tex_ready) {
                video_composite = (uint16_t*)memalign(32, 640u * 480u * sizeof(uint16_t));
                video_tex_pixels = (uint16_t*)memalign(
                    32, GX_VID_TEX_WIDTH * GX_VID_TEX_HEIGHT * sizeof(uint16_t));
                if (video_composite && video_tex_pixels) {
                    memset(video_composite, 0, 640u * 480u * sizeof(uint16_t));
                    memset(video_tex_pixels, 0,
                           GX_VID_TEX_WIDTH * GX_VID_TEX_HEIGHT * sizeof(uint16_t));
                    DCFlushRange(video_tex_pixels,
                                 GX_VID_TEX_WIDTH * GX_VID_TEX_HEIGHT * sizeof(uint16_t));
                    GX_InitTexObj(&video_texture, video_tex_pixels,
                                  GX_VID_TEX_WIDTH, GX_VID_TEX_HEIGHT,
                                  GX_TF_RGB565, GX_CLAMP, GX_CLAMP, GX_FALSE);
                    GX_InitTexObjFilterMode(&video_texture, GX_NEAR, GX_NEAR);
                    video_tex_ready = true;
                }
            }
            if (video_tex_ready) {
                unsigned x, y;
                const float vs_max = 640.0f / (float)GX_VID_TEX_WIDTH;
                const float vt_max = 480.0f / (float)GX_VID_TEX_HEIGHT;
                if (vw <= 640u && vh <= 480u) {
                    unsigned vx0 = (640u - vw) / 2u;
                    unsigned vy0 = (480u - vh) / 2u;
                    for (y = 0; y < 480u; y++) {
                        uint16_t* dst = video_composite + y * 640u;
                        if (y < vy0 || y >= vy0 + vh) {
                            memset(dst, 0, 640u * sizeof(uint16_t));
                        } else {
                            if (vx0) memset(dst, 0, vx0 * sizeof(uint16_t));
                            memcpy(dst + vx0, vp + (size_t)(y - vy0) * vw, (size_t)vw * sizeof(uint16_t));
                            if (vx0 + vw < 640u)
                                memset(dst + vx0 + vw, 0, (640u - vx0 - vw) * sizeof(uint16_t));
                        }
                    }
                } else {
                    unsigned dw = 640u, dh = ((unsigned)vh * 640u) / vw;
                    unsigned vx0, vy0;
                    if (dh > 480u) { dh = 480u; dw = ((unsigned)vw * 480u) / vh; }
                    if (!dw) dw = 1u;
                    if (!dh) dh = 1u;
                    vx0 = (640u - dw) / 2u;
                    vy0 = (480u - dh) / 2u;
                    for (y = 0; y < 480u; y++) {
                        uint16_t* dst = video_composite + y * 640u;
                        if (y < vy0 || y >= vy0 + dh) {
                            memset(dst, 0, 640u * sizeof(uint16_t));
                        } else {
                            const uint16_t* src = vp + (size_t)(((y - vy0) * vh) / dh) * vw;
                            if (vx0) memset(dst, 0, vx0 * sizeof(uint16_t));
                            for (x = 0; x < dw; x++)
                                dst[vx0 + x] = src[(x * vw) / dw];
                            if (vx0 + dw < 640u)
                                memset(dst + vx0 + dw, 0, (640u - vx0 - dw) * sizeof(uint16_t));
                        }
                    }
                }
                for (y = 0; y < 240u; y++) {
                    const uint16_t* srow = staging + y * 320u;
                    for (x = 0; x < 320u; x++) {
                        uint16_t p = srow[x];
                        uint16_t* drow;
                        if (!p) continue;
                        drow = video_composite + (y * 2u) * 640u + x * 2u;
                        drow[0] = p; drow[1] = p;
                        drow[640u] = p; drow[641u] = p;
                    }
                }
                for (y = 0; y < 480u; y += 4) {
                    const uint16_t* source = video_composite + y * 640u;
                    uint16_t* destination = video_tex_pixels +
                        ((y >> 2) * (GX_VID_TEX_WIDTH >> 2)) * 16u;
                    for (x = 0; x < 640u; x += 4) {
                        memcpy(destination, source + x, 8);
                        memcpy(destination + 4, source + 640u + x, 8);
                        memcpy(destination + 8, source + 1280u + x, 8);
                        memcpy(destination + 12, source + 1920u + x, 8);
                        destination += 16;
                    }
                }
                for (y = 0; y < GX_VID_TEX_HEIGHT / 4u; y++) {
                    uint16_t* pad = video_tex_pixels + (y * (GX_VID_TEX_WIDTH / 4u)) * 16u;
                    for (x = GX_VID_PAD_BEGIN; x < GX_VID_PAD_END; x++)
                        pad[x] ^= 1u;
                }
                DCFlushRange(video_tex_pixels,
                             GX_VID_TEX_WIDTH * GX_VID_TEX_HEIGHT * sizeof(uint16_t));
                GX_InvalidateTexAll();
                GX_LoadTexObj(&video_texture, GX_TEXMAP0);
                GX_SetZMode(GX_FALSE, GX_LEQUAL, GX_FALSE);
                GX_SetColorUpdate(GX_TRUE);
                GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
                GX_Position2f32(-1.0f, -1.0f); GX_TexCoord2f32(0.0f, vt_max);
                GX_Position2f32(1.0f, -1.0f);  GX_TexCoord2f32(vs_max, vt_max);
                GX_Position2f32(1.0f, 1.0f);   GX_TexCoord2f32(vs_max, 0.0f);
                GX_Position2f32(-1.0f, 1.0f);  GX_TexCoord2f32(0.0f, 0.0f);
                GX_End();
                GX_SetZMode(GX_TRUE, GX_LEQUAL, GX_TRUE);
                GX_SetColorUpdate(GX_TRUE);
                GX_DrawDone();
                GX_CopyDisp(framebuffer[framebuffer_index], GX_TRUE);
                GX_Flush();
                VIDEO_SetNextFramebuffer(framebuffer[framebuffer_index]);
                VIDEO_Flush();
                VIDEO_WaitVSync();
                framebuffer_index ^= 1;
                return;
            }
        }
    }
#endif
    upload_texture();
    GX_InvalidateTexAll();
    GX_LoadTexObj(&texture, GX_TEXMAP0);
    GX_SetZMode(GX_FALSE, GX_LEQUAL, GX_FALSE);
    GX_SetColorUpdate(GX_TRUE);

    GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
    GX_Position2f32(-1.0f, -1.0f); GX_TexCoord2f32(0.0f, t_max);
    GX_Position2f32(1.0f, -1.0f);  GX_TexCoord2f32(s_max, t_max);
    GX_Position2f32(1.0f, 1.0f);   GX_TexCoord2f32(s_max, 0.0f);
    GX_Position2f32(-1.0f, 1.0f);  GX_TexCoord2f32(0.0f, 0.0f);
    GX_End();

    /* Hardware GX textured sprite quads (scale, flip, alpha, 360-deg rot). */
    if (gx_hw_spr_count) {
        GX_SetBlendMode(GX_BM_BLEND, GX_BL_SRCALPHA, GX_BL_INVSRCALPHA, GX_LO_CLEAR);
        GX_SetAlphaCompare(GX_GREATER, 0, GX_AOP_AND, GX_ALWAYS, 0);
        for (uint8_t i = 0; i < gx_hw_spr_count; i++) {
            const GxHwSpr *sp = &gx_hw_spr[i];
            float hw = ((float)sp->w * (float)(sp->sx < 0 ? -sp->sx : sp->sx)) * (0.01f / 320.0f);
            float hh = ((float)sp->h * (float)(sp->sy < 0 ? -sp->sy : sp->sy)) * (0.01f / 240.0f);
            float px = ((float)sp->cx / 160.0f) - 1.0f;
            float py = 1.0f - ((float)sp->cy / 120.0f);
            float rad = (float)sp->angle * 0.0174532925f;
            float cs = cosf(rad), sn = sinf(rad);
            float u0 = (sp->flip & 1u) ? ((float)sp->w / 64.0f) : 0.0f;
            float u1 = (sp->flip & 1u) ? 0.0f : ((float)sp->w / 64.0f);
            float v0 = (sp->flip & 2u) ? ((float)sp->h / 64.0f) : 0.0f;
            float v1 = (sp->flip & 2u) ? 0.0f : ((float)sp->h / 64.0f);
            GX_LoadTexObj((GXTexObj *)&sp->tex, GX_TEXMAP0);
            GX_Begin(GX_QUADS, GX_VTXFMT0, 4);
            GX_Position2f32(px + (-hw * cs -   hh  * sn), py + (-hw * sn +   hh  * cs)); GX_TexCoord2f32(u0, v0);
            GX_Position2f32(px + ( hw * cs -   hh  * sn), py + ( hw * sn +   hh  * cs)); GX_TexCoord2f32(u1, v0);
            GX_Position2f32(px + ( hw * cs - (-hh) * sn), py + ( hw * sn + (-hh) * cs)); GX_TexCoord2f32(u1, v1);
            GX_Position2f32(px + (-hw * cs - (-hh) * sn), py + (-hw * sn + (-hh) * cs)); GX_TexCoord2f32(u0, v1);
            GX_End();
        }
        GX_SetBlendMode(GX_BM_NONE, GX_BL_ONE, GX_BL_ZERO, GX_LO_CLEAR);
        GX_SetAlphaCompare(GX_ALWAYS, 0, GX_AOP_AND, GX_ALWAYS, 0);
    }

    GX_SetZMode(GX_TRUE, GX_LEQUAL, GX_TRUE);
    GX_SetColorUpdate(GX_TRUE);
    /* Finish the EFB draw before asking the copy engine to read it, and make
     * sure the copy command has been submitted before the VI flips. */
    GX_DrawDone();
    GX_CopyDisp(framebuffer[framebuffer_index], GX_TRUE);
    GX_Flush();
    VIDEO_SetNextFramebuffer(framebuffer[framebuffer_index]);
    VIDEO_Flush();
    VIDEO_WaitVSync();
    framebuffer_index ^= 1;
}

uint16_t console_input_poll_player(uint8_t player) {
    uint16_t keys = 0;
    u32 buttons;
    if (player >= 4u) return 0;
    if (player == 0u) PAD_ScanPads();
    buttons = PAD_ButtonsHeld(player);
    if (buttons & PAD_BUTTON_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & PAD_BUTTON_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & PAD_BUTTON_UP) keys |= 1u << HAL_KEY_UP;
    if (buttons & PAD_BUTTON_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & (PAD_BUTTON_A | PAD_TRIGGER_Z)) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & PAD_BUTTON_B) keys |= 1u << HAL_KEY_ESC;
    /* A also confirms, so the usual action button starts the game from the
     * "PRESS START" title screen. */
    if (buttons & (PAD_BUTTON_A | PAD_BUTTON_START)) keys |= 1u << HAL_KEY_ENTER;
    if (buttons & PAD_TRIGGER_Z) keys |= 1u << HAL_KEY_SELECT;
    if (buttons & PAD_BUTTON_X) keys |= 1u << HAL_KEY_X;
    if (buttons & PAD_BUTTON_Y) keys |= 1u << HAL_KEY_Y;
    if (buttons & PAD_TRIGGER_L) keys |= 1u << HAL_KEY_L;
    if (buttons & PAD_TRIGGER_R) keys |= 1u << HAL_KEY_R;
    {
        s8 sx = PAD_StickX(player);
        s8 sy = PAD_StickY(player);
        if (sx < -32) keys |= 1u << HAL_KEY_LEFT;
        else if (sx > 32) keys |= 1u << HAL_KEY_RIGHT;
        if (sy > 32) keys |= 1u << HAL_KEY_UP;
        else if (sy < -32) keys |= 1u << HAL_KEY_DOWN;
    }

#if MACONDO_TARGET_PORT == 40
    if (player == 0u) WPAD_ScanPads();
    buttons = WPAD_ButtonsHeld(player);
    if (buttons & WPAD_BUTTON_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & WPAD_BUTTON_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & WPAD_BUTTON_UP) keys |= 1u << HAL_KEY_UP;
    if (buttons & WPAD_BUTTON_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & (WPAD_BUTTON_A | WPAD_BUTTON_2)) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & WPAD_BUTTON_B) keys |= 1u << HAL_KEY_ESC;
    if (buttons & (WPAD_BUTTON_A | WPAD_BUTTON_PLUS)) keys |= 1u << HAL_KEY_ENTER;
    if (buttons & WPAD_BUTTON_MINUS) keys |= 1u << HAL_KEY_SELECT;
    if (buttons & WPAD_BUTTON_1) keys |= 1u << HAL_KEY_X;
    if (buttons & WPAD_BUTTON_2) keys |= 1u << HAL_KEY_Y;
    /* Nunchuk C/Z and Classic Controller buttons */
    if (buttons & WPAD_NUNCHUK_BUTTON_Z) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & WPAD_NUNCHUK_BUTTON_C) keys |= 1u << HAL_KEY_L;
    if (buttons & WPAD_CLASSIC_BUTTON_UP) keys |= 1u << HAL_KEY_UP;
    if (buttons & WPAD_CLASSIC_BUTTON_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & WPAD_CLASSIC_BUTTON_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & WPAD_CLASSIC_BUTTON_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & WPAD_CLASSIC_BUTTON_A) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & WPAD_CLASSIC_BUTTON_B) keys |= 1u << HAL_KEY_ESC;
    if (buttons & WPAD_CLASSIC_BUTTON_X) keys |= 1u << HAL_KEY_X;
    if (buttons & WPAD_CLASSIC_BUTTON_Y) keys |= 1u << HAL_KEY_Y;
    if (buttons & (WPAD_CLASSIC_BUTTON_ZL | WPAD_CLASSIC_BUTTON_FULL_L)) keys |= 1u << HAL_KEY_L;
    if (buttons & (WPAD_CLASSIC_BUTTON_ZR | WPAD_CLASSIC_BUTTON_FULL_R)) keys |= 1u << HAL_KEY_R;
    if (buttons & WPAD_CLASSIC_BUTTON_PLUS) keys |= 1u << HAL_KEY_ENTER;
    if (buttons & WPAD_CLASSIC_BUTTON_MINUS) keys |= 1u << HAL_KEY_SELECT;
#endif
    return keys;
}

uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)ticks_to_millisecs(gettime());
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {staging, 320, 240, 320, CONSOLE_RGB565};
    return canvas;
}
