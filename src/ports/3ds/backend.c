/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nintendo 3DS backend. The shared rasterizer targets a 320x240 RGB565
 * staging canvas that is centred in the 400x240 top framebuffer. Audio uses
 * libctru's NDSP stream. GPL-2.0. */
#include <3ds.h>
#include <citro2d.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

#define CTR_AUDIO_RATE 48000
#define CTR_AUDIO_FRAMES 2048
#define CTR_AUDIO_BUFFERS 4
#define CTR_CSND_RATE 32000
#define CTR_CSND_FRAMES 8192
#define CTR_CSND_CHUNK 1024
#define CTR_TOP_WIDTH 400
#define CTR_TOP_HEIGHT 240
#define CTR_LEFT ((CTR_TOP_WIDTH - 320) / 2)

static uint16_t* staging;
static ndspWaveBuf wave_buffers[CTR_AUDIO_BUFFERS];
static int16_t* wave_data[CTR_AUDIO_BUFFERS];
static bool audio_ready;
static bool using_csnd;
static int csnd_chn = -1;
static int16_t* csnd_buf;
static int16_t csnd_mix[CTR_CSND_CHUNK * 2];
static uint32_t csnd_write_pos;
static uint64_t csnd_start_ms;
static uint64_t csnd_total_fed;
static uint8_t bottom_cleared;
static C3D_RenderTarget* ctr_top_target;
static C3D_Tex ctr_bg_tex;
static Tex3DS_SubTexture ctr_bg_sub;
static C2D_Image ctr_bg_img;
static bool ctr_gpu_ready;

typedef struct {
    const void* src;
    C3D_Tex tex;
    Tex3DS_SubTexture sub;
    C2D_Image img;
    uint16_t w, h;
    bool used;
} CtrTexCache;
typedef struct {
    C2D_Image img;
    int16_t cx, cy, sx, sy, angle;
    uint8_t flip, alpha;
} CtrHwSpr;
#define CTR_HW_SPR_CAP 32
static CtrTexCache ctr_tex_cache[CTR_HW_SPR_CAP];
static CtrHwSpr ctr_hw_spr[CTR_HW_SPR_CAP];
static uint8_t ctr_hw_spr_count;

static inline u32 ctr_morton_idx(u32 x, u32 y, u32 tiles_w) {
    u32 bx = x >> 3, by = y >> 3;
    u32 tx = x & 7u, ty = y & 7u;
    u32 p = (tx & 1u) | ((ty & 1u) << 1) |
            ((tx & 2u) << 1) | ((ty & 2u) << 2) |
            ((tx & 4u) << 2) | ((ty & 4u) << 3);
    return (bx + by * tiles_w) * 64u + p;
}

static void ctr_upload_rgb565(C3D_Tex* tex, const uint16_t* src, u32 w, u32 h) {
    u16* dst = (u16*)tex->data;
    u32 tw = (u32)tex->width >> 3;
    u32 th = (u32)tex->height;
    for (u32 y = 0; y < h; y++) {
        u32 dy = th - 1u - y;
        const uint16_t* srow = src + y * w;
        for (u32 x = 0; x < w; x++) {
            dst[ctr_morton_idx(x, dy, tw)] = srow[x];
        }
    }
    GSPGPU_FlushDataCache(dst, (u32)tex->width * (u32)tex->height * 2u);
}

static void ctr_upload_spr_rgba5551(C3D_Tex* tex, const uint16_t* src, u32 w, u32 h) {
    u16* dst = (u16*)tex->data;
    u32 tw = (u32)tex->width >> 3;
    u32 th = (u32)tex->height;
    memset(dst, 0, (u32)tex->width * (u32)tex->height * 2u);
    for (u32 y = 0; y < h; y++) {
        u32 dy = th - 1u - y;
        const uint16_t* srow = src + y * w;
        for (u32 x = 0; x < w; x++) {
            uint16_t c = srow[x];
            if (!c) continue;
            /* RGB565 -> GPU_RGBA5551 (R5 G5 B5 A1). */
            dst[ctr_morton_idx(x, dy, tw)] =
                (u16)((c & 0xF800u) | (c & 0x07C0u) | ((c & 0x001Fu) << 1) | 1u);
        }
    }
    GSPGPU_FlushDataCache(dst, (u32)tex->width * (u32)tex->height * 2u);
}

void console_hw_begin_sprites(void) { ctr_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage* image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!ctr_gpu_ready || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (ctr_hw_spr_count >= CTR_HW_SPR_CAP) return 0;
    int slot = -1;
    for (int k = 0; k < CTR_HW_SPR_CAP; k++) {
        if (ctr_tex_cache[k].used &&
            ctr_tex_cache[k].src == image->pixels &&
            ctr_tex_cache[k].w == image->width &&
            ctr_tex_cache[k].h == image->height) {
            slot = k;
            break;
        }
    }
    if (slot < 0) {
        for (int k = 0; k < CTR_HW_SPR_CAP; k++) {
            if (!ctr_tex_cache[k].used) { slot = k; break; }
        }
        if (slot < 0) return 0;
        if (!C3D_TexInit(&ctr_tex_cache[slot].tex, 64, 64, GPU_RGBA5551)) return 0;
        C3D_TexSetFilter(&ctr_tex_cache[slot].tex, GPU_NEAREST, GPU_NEAREST);
        ctr_upload_spr_rgba5551(&ctr_tex_cache[slot].tex,
                                (const uint16_t*)image->pixels,
                                image->width, image->height);
        ctr_tex_cache[slot].sub.width = image->width;
        ctr_tex_cache[slot].sub.height = image->height;
        ctr_tex_cache[slot].sub.left = 0.0f;
        ctr_tex_cache[slot].sub.right = (float)image->width / 64.0f;
        ctr_tex_cache[slot].sub.top = 1.0f;
        ctr_tex_cache[slot].sub.bottom = 1.0f - ((float)image->height / 64.0f);
        ctr_tex_cache[slot].img.tex = &ctr_tex_cache[slot].tex;
        ctr_tex_cache[slot].img.subtex = &ctr_tex_cache[slot].sub;
        ctr_tex_cache[slot].src = image->pixels;
        ctr_tex_cache[slot].w = image->width;
        ctr_tex_cache[slot].h = image->height;
        ctr_tex_cache[slot].used = true;
    }
    CtrHwSpr* sp = &ctr_hw_spr[ctr_hw_spr_count++];
    sp->img = ctr_tex_cache[slot].img;
    sp->cx = cx; sp->cy = cy;
    sp->sx = sx ? sx : 100; sp->sy = sy ? sy : 100;
    sp->angle = angle; sp->flip = flip; sp->alpha = alpha;
    return 1;
}
void console_hw_end_sprites(void) {}
#ifdef MACONDO_HAS_VIDEO
static u8 top_video_cache[CTR_TOP_WIDTH * CTR_TOP_HEIGHT * 3];
static u8 top_cache_clean[CTR_TOP_WIDTH * CTR_TOP_HEIGHT * 3];
static uint16_t prev_staging[320 * 240] __attribute__((aligned(8)));
static uint32_t last_video_gen;
static uint16_t last_video_w;
static uint16_t last_video_h;
static uint8_t prev_hud_valid;
static uint16_t video_x_lut[CTR_TOP_WIDTH];
static uint16_t video_y_lut[CTR_TOP_HEIGHT];
#endif

static void audio_fill(ndspWaveBuf* buffer) {
    console_audio_mix(buffer->data_pcm16, buffer->nsamples, CTR_AUDIO_RATE);
    DSP_FlushDataCache(buffer->data_pcm16, buffer->nsamples * 4);
    ndspChnWaveBufAdd(0, buffer);
}

static bool csnd_fallback_init(void) {
    if (R_FAILED(csndInit())) return false;
    int chn = -1;
    for (int c = 8; c < 32; c++) {
        if (csndChannels & (1u << c)) {
            chn = c;
            break;
        }
    }
    if (chn < 0) {
        csndExit();
        return false;
    }
    csnd_buf = (int16_t*)linearAlloc(CTR_CSND_FRAMES * sizeof(int16_t));
    if (!csnd_buf) {
        csndExit();
        return false;
    }
    memset(csnd_buf, 0, CTR_CSND_FRAMES * sizeof(int16_t));
    csnd_chn = chn;
    csnd_write_pos = 0;
    csnd_total_fed = 0;
    for (unsigned filled = 0; filled < CTR_CSND_FRAMES; filled += CTR_CSND_CHUNK) {
        console_audio_mix(csnd_mix, CTR_CSND_CHUNK, CTR_CSND_RATE);
        for (unsigned i = 0; i < CTR_CSND_CHUNK; i++)
            csnd_buf[filled + i] = csnd_mix[i * 2];
    }
    GSPGPU_FlushDataCache(csnd_buf, CTR_CSND_FRAMES * sizeof(int16_t));
    Result rc = csndPlaySound(chn, SOUND_REPEAT | SOUND_FORMAT_16BIT | SOUND_LINEAR_INTERP,
                              CTR_CSND_RATE, 1.0f, 0.0f,
                              csnd_buf, csnd_buf, CTR_CSND_FRAMES * sizeof(int16_t));
    if (R_FAILED(rc)) {
        linearFree(csnd_buf);
        csnd_buf = NULL;
        csnd_chn = -1;
        csndExit();
        return false;
    }
    /* CSND_VOL(1.0f, 0.0f) halves each speaker to 0x4000; match NDSP stereo 1.0/1.0 gain. */
    CSND_SetVol(chn, 0x80008000u, 0);
    csndExecCmds(true);
    csnd_start_ms = osGetTime();
    csnd_total_fed = CTR_CSND_FRAMES;
    using_csnd = true;
    audio_ready = true;
    return true;
}

static void csnd_fallback_pump(void) {
    if (!using_csnd || !csnd_buf) return;
    uint64_t elapsed_ms = osGetTime() - csnd_start_ms;
    uint64_t played = (elapsed_ms * CTR_CSND_RATE) / 1000u;
    uint64_t target = played + CTR_CSND_FRAMES;
    /* Keep the write cursor within one ring distance if a frame stalled long. */
    if (csnd_total_fed + CTR_CSND_FRAMES < target) {
        csnd_total_fed = target - CTR_CSND_FRAMES;
        csnd_write_pos = (uint32_t)(csnd_total_fed % CTR_CSND_FRAMES);
    }
    while (csnd_total_fed + CTR_CSND_CHUNK <= target) {
        uint32_t pos = csnd_write_pos;
        uint32_t part1 = CTR_CSND_FRAMES - pos;
        console_audio_mix(csnd_mix, CTR_CSND_CHUNK, CTR_CSND_RATE);
        if (part1 >= CTR_CSND_CHUNK) {
            for (unsigned i = 0; i < CTR_CSND_CHUNK; i++)
                csnd_buf[pos + i] = csnd_mix[i * 2];
            GSPGPU_FlushDataCache(csnd_buf + pos, CTR_CSND_CHUNK * sizeof(int16_t));
        } else {
            for (unsigned i = 0; i < part1; i++)
                csnd_buf[pos + i] = csnd_mix[i * 2];
            for (unsigned i = part1; i < CTR_CSND_CHUNK; i++)
                csnd_buf[i - part1] = csnd_mix[i * 2];
            GSPGPU_FlushDataCache(csnd_buf + pos, part1 * sizeof(int16_t));
            GSPGPU_FlushDataCache(csnd_buf, (CTR_CSND_CHUNK - part1) * sizeof(int16_t));
        }
        csnd_write_pos = (pos + CTR_CSND_CHUNK) % CTR_CSND_FRAMES;
        csnd_total_fed += CTR_CSND_CHUNK;
    }
}

bool console_audio_platform_init(void) {
    float mix[12];
    using_csnd = false;
    if (R_FAILED(ndspInit())) {
        /* Fallback to CSND when DSP firmware (sdmc:/3ds/dspfirm.cdc) is absent. */
        return csnd_fallback_init();
    }
    ndspSetMasterVol(1.0f);
    ndspChnReset(0);
    ndspChnInitParams(0);
    ndspSetOutputMode(NDSP_OUTPUT_STEREO);
    ndspChnSetInterp(0, NDSP_INTERP_LINEAR);
    ndspChnSetRate(0, CTR_AUDIO_RATE);
    ndspChnSetFormat(0, NDSP_FORMAT_STEREO_PCM16);
    memset(mix, 0, sizeof(mix));
    mix[0] = 1.0f;
    mix[1] = 1.0f;
    ndspChnSetMix(0, mix);
    ndspChnSetPaused(0, false);
    memset(wave_buffers, 0, sizeof(wave_buffers));
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++) {
        wave_data[i] = (int16_t*)linearAlloc(CTR_AUDIO_FRAMES * 4);
        if (!wave_data[i]) {
            for (unsigned j = 0; j < i; j++) {
                linearFree(wave_data[j]);
                wave_data[j] = NULL;
            }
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
    if (using_csnd) {
        if (csnd_chn >= 0) {
            CSND_SetPlayState(csnd_chn, 0);
            csndExecCmds(true);
            csnd_chn = -1;
        }
        if (csnd_buf) {
            linearFree(csnd_buf);
            csnd_buf = NULL;
        }
        csndExit();
        using_csnd = false;
        audio_ready = false;
        return;
    }
    ndspExit();
    for (unsigned i = 0; i < CTR_AUDIO_BUFFERS; i++) {
        if (wave_data[i]) linearFree(wave_data[i]);
        wave_data[i] = NULL;
    }
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    if (!audio_ready) return;
    if (using_csnd) {
        csnd_fallback_pump();
        return;
    }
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
    bottom_cleared = 0;
#ifdef MACONDO_HAS_VIDEO
    last_video_gen = 0;
    last_video_w = 0;
    last_video_h = 0;
    prev_hud_valid = 0;
#endif
    staging = (uint16_t*)linearAlloc(320 * 240 * sizeof(uint16_t));
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
    if (C3D_Init(C3D_DEFAULT_CMDBUF_SIZE) && C2D_Init(C2D_DEFAULT_MAX_OBJECTS)) {
        C2D_Prepare();
        ctr_top_target = C2D_CreateScreenTarget(GFX_TOP, GFX_LEFT);
        if (ctr_top_target && C3D_TexInit(&ctr_bg_tex, 512, 256, GPU_RGB565)) {
            C3D_TexSetFilter(&ctr_bg_tex, GPU_NEAREST, GPU_NEAREST);
            ctr_bg_sub.width = 320;
            ctr_bg_sub.height = 240;
            ctr_bg_sub.left = 0.0f;
            ctr_bg_sub.right = 320.0f / 512.0f;
            ctr_bg_sub.top = 1.0f;
            ctr_bg_sub.bottom = 1.0f - (240.0f / 256.0f);
            ctr_bg_img.tex = &ctr_bg_tex;
            ctr_bg_img.subtex = &ctr_bg_sub;
            ctr_gpu_ready = true;
        }
    }
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    if (ctr_gpu_ready) {
        for (int k = 0; k < CTR_HW_SPR_CAP; k++) {
            if (ctr_tex_cache[k].used) {
                C3D_TexDelete(&ctr_tex_cache[k].tex);
                ctr_tex_cache[k].used = false;
            }
        }
        C3D_TexDelete(&ctr_bg_tex);
        C2D_Fini();
        C3D_Fini();
        ctr_gpu_ready = false;
    }
    if (staging) linearFree(staging);
    staging = NULL;
    gfxExit();
}

void console_video_begin(void) {
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
    ctr_hw_spr_count = 0;
}

void console_video_present(void) {
    u8* framebuffer = gfxGetFramebuffer(GFX_TOP, GFX_LEFT, NULL, NULL);
    u8* bottom = gfxGetFramebuffer(GFX_BOTTOM, GFX_LEFT, NULL, NULL);
    if (staging && framebuffer) {
#ifdef MACONDO_HAS_VIDEO
        const uint16_t* vp = NULL;
        uint16_t vw = 0, vh = 0;
        uint8_t vfmt = 0;
        if (macondo_video_get_frame(&vp, &vw, &vh, &vfmt) &&
            vfmt == CONSOLE_RGB565 && vw && vh) {
            uint32_t gen = macondo_video_get_frame_gen();
            bool res_changed = (vw != last_video_w || vh != last_video_h);
            bool video_dirty = (gen != last_video_gen || res_changed);
            bool hud_changed = (!prev_hud_valid ||
                                memcmp(staging, prev_staging, sizeof(prev_staging)) != 0);
            unsigned dw, dh, vx0, vy0;
            bool fit_1to1 = (vw <= CTR_TOP_WIDTH && vh <= CTR_TOP_HEIGHT);
            if (fit_1to1) {
                dw = vw;
                dh = vh;
            } else {
                dw = CTR_TOP_WIDTH;
                dh = ((unsigned)vh * CTR_TOP_WIDTH) / vw;
                if (dh > CTR_TOP_HEIGHT) {
                    dh = CTR_TOP_HEIGHT;
                    dw = ((unsigned)vw * CTR_TOP_HEIGHT) / vh;
                }
                if (!dw) dw = 1u;
                if (!dh) dh = 1u;
            }
            vx0 = (CTR_TOP_WIDTH - dw) / 2u;
            vy0 = (CTR_TOP_HEIGHT - dh) / 2u;
            if (video_dirty) {
                if (res_changed) {
                    memset(top_cache_clean, 0, sizeof(top_cache_clean));
                    memset(top_video_cache, 0, sizeof(top_video_cache));
                    if (!fit_1to1) {
                        for (unsigned x = 0; x < dw; x++)
                            video_x_lut[x] = (uint16_t)((x * vw) / dw);
                        for (unsigned y = 0; y < dh; y++)
                            video_y_lut[y] = (uint16_t)((y * vh) / dh);
                    }
                }
                /* Transpose row-major RGB565 into column-major BGR8 in 16x16 tiles
                 * so both source rows and destination columns remain hot in L1 cache. */
                for (unsigned ty = 0; ty < dh; ty += 16u) {
                    unsigned yend = ty + 16u;
                    if (yend > dh) yend = dh;
                    for (unsigned tx = 0; tx < dw; tx += 16u) {
                        unsigned xend = tx + 16u;
                        if (xend > dw) xend = dw;
                        for (unsigned y = ty; y < yend; y++) {
                            unsigned sy = fit_1to1 ? y : video_y_lut[y];
                            const uint16_t* srow = vp + (size_t)sy * vw;
                            unsigned dst_y = (CTR_TOP_HEIGHT - 1u - (vy0 + y)) * 3u;
                            for (unsigned x = tx; x < xend; x++) {
                                unsigned sx = fit_1to1 ? x : video_x_lut[x];
                                uint16_t pixel = srow[sx];
                                u8* out = top_cache_clean + (size_t)(vx0 + x) * CTR_TOP_HEIGHT * 3u + dst_y;
                                out[0] = (u8)((pixel & 0x1f) << 3);
                                out[1] = (u8)(((pixel >> 5) & 0x3f) << 2);
                                out[2] = (u8)(((pixel >> 11) & 0x1f) << 3);
                            }
                        }
                    }
                }
                memcpy(top_video_cache, top_cache_clean, sizeof(top_video_cache));
                last_video_gen = gen;
                last_video_w = vw;
                last_video_h = vh;
            }
            if (video_dirty || hud_changed) {
                if (!video_dirty && prev_hud_valid) {
                    for (unsigned y = 0; y < CTR_TOP_HEIGHT; y++) {
                        unsigned dst_y = (CTR_TOP_HEIGHT - 1u - y) * 3u;
                        const uint64_t* prow = (const uint64_t*)(prev_staging + y * 320u);
                        for (unsigned x = 0; x < 320u; x += 4u) {
                            if (!prow[x >> 2]) continue;
                            for (unsigned k = 0; k < 4u; k++) {
                                if (!prev_staging[y * 320u + x + k]) continue;
                                size_t off = (size_t)(CTR_LEFT + x + k) * CTR_TOP_HEIGHT * 3u + dst_y;
                                top_video_cache[off + 0] = top_cache_clean[off + 0];
                                top_video_cache[off + 1] = top_cache_clean[off + 1];
                                top_video_cache[off + 2] = top_cache_clean[off + 2];
                            }
                        }
                    }
                }
                for (unsigned y = 0; y < CTR_TOP_HEIGHT; y++) {
                    unsigned dst_y = (CTR_TOP_HEIGHT - 1u - y) * 3u;
                    const uint64_t* crow = (const uint64_t*)(staging + y * 320u);
                    for (unsigned x = 0; x < 320u; x += 4u) {
                        if (!crow[x >> 2]) continue;
                        for (unsigned k = 0; k < 4u; k++) {
                            uint16_t pixel = staging[y * 320u + x + k];
                            if (!pixel) continue;
                            u8* out = top_video_cache + (size_t)(CTR_LEFT + x + k) * CTR_TOP_HEIGHT * 3u + dst_y;
                            out[0] = (u8)((pixel & 0x1f) << 3);
                            out[1] = (u8)(((pixel >> 5) & 0x3f) << 2);
                            out[2] = (u8)(((pixel >> 11) & 0x1f) << 3);
                        }
                    }
                }
                memcpy(prev_staging, staging, sizeof(prev_staging));
                prev_hud_valid = 1;
            }
            memcpy(framebuffer, top_video_cache, sizeof(top_video_cache));
            if (bottom && bottom_cleared < 2u) {
                memset(bottom, 0, 320 * 240 * 3);
                bottom_cleared++;
            }
            gfxFlushBuffers();
            gfxSwapBuffers();
            gspWaitForVBlank();
            return;
        } else {
            last_video_gen = 0;
            last_video_w = 0;
            last_video_h = 0;
            prev_hud_valid = 0;
        }
#endif
        /* Hardware PICA200 (citro2d/citro3d) presentation + GPU sprites. */
        if (ctr_gpu_ready) {
            ctr_upload_rgb565(&ctr_bg_tex, staging, 320, 240);
            C3D_FrameBegin(C3D_FRAME_SYNCDRAW);
            C2D_TargetClear(ctr_top_target, C2D_Color32(0, 0, 0, 255));
            C2D_SceneBegin(ctr_top_target);
            C2D_DrawImageAt(ctr_bg_img, (float)CTR_LEFT, 0.0f, 0.0f, NULL, 1.0f, 1.0f);
            for (uint8_t i = 0; i < ctr_hw_spr_count; i++) {
                const CtrHwSpr* sp = &ctr_hw_spr[i];
                float sx_f = (float)sp->sx * 0.01f;
                float sy_f = (float)sp->sy * 0.01f;
                if (sp->flip & 1u) sx_f = -sx_f;
                if (sp->flip & 2u) sy_f = -sy_f;
                float rad = (float)sp->angle * 0.0174532925f;
                if (sp->alpha < 255u) {
                    C2D_ImageTint tint;
                    C2D_AlphaImageTint(&tint, (float)sp->alpha / 255.0f);
                    C2D_DrawImageAtRotated(sp->img, (float)(CTR_LEFT + sp->cx),
                                           (float)sp->cy, 0.5f, rad, &tint, sx_f, sy_f);
                } else {
                    C2D_DrawImageAtRotated(sp->img, (float)(CTR_LEFT + sp->cx),
                                           (float)sp->cy, 0.5f, rad, NULL, sx_f, sy_f);
                }
            }
            C3D_FrameEnd(0);
            return;
        }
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
    /* Both 3DS screens are double buffered; clear each buffer once instead of
     * wiping 230 KiB on every single frame. */
    if (bottom && bottom_cleared < 2u) {
        memset(bottom, 0, 320 * 240 * 3);
        bottom_cleared++;
    }
    /* Flush the buffer we just wrote before it becomes the displayed one. */
    gfxFlushBuffers();
    gfxSwapBuffers();
    gspWaitForVBlank();
}

uint16_t console_input_poll_ex(void) {
    uint16_t keys = 0;
    u32 buttons;
    if (!aptMainLoop()) keys |= 1u << HAL_KEY_ESC;
    hidScanInput();
    buttons = hidKeysHeld();
    if (buttons & KEY_DLEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & KEY_DRIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & KEY_DUP) keys |= 1u << HAL_KEY_UP;
    if (buttons & KEY_DDOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & KEY_A) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & KEY_B) keys |= 1u << HAL_KEY_ESC;
    if (buttons & KEY_START) keys |= 1u << HAL_KEY_ENTER;
    if (buttons & KEY_SELECT) keys |= 1u << HAL_KEY_SELECT;
    if (buttons & KEY_X) keys |= 1u << HAL_KEY_X;
    if (buttons & KEY_Y) keys |= 1u << HAL_KEY_Y;
    if (buttons & KEY_L) keys |= 1u << HAL_KEY_L;
    if (buttons & KEY_R) keys |= 1u << HAL_KEY_R;
    {
        circlePosition cp;
        hidCircleRead(&cp);
        if (cp.dx < -48) keys |= 1u << HAL_KEY_LEFT;
        else if (cp.dx > 48) keys |= 1u << HAL_KEY_RIGHT;
        if (cp.dy > 48) keys |= 1u << HAL_KEY_UP;
        else if (cp.dy < -48) keys |= 1u << HAL_KEY_DOWN;
    }
    if (buttons & KEY_TOUCH) {
        touchPosition tp;
        hidTouchRead(&tp);
        if (tp.px || tp.py) keys |= 1u << HAL_KEY_FIRE;
    }
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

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
