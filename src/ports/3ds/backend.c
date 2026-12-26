/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nintendo 3DS backend. The shared rasterizer targets a 320x240 RGB565
 * staging canvas that is centred in the 400x240 top framebuffer. Audio uses
 * libctru's NDSP stream. GPL-2.0. */
#include <3ds.h>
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
#ifdef MACONDO_HAS_VIDEO
    macondo_video_set_direct(1);
#endif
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
    if (buttons & KEY_A) keys |= 1u << HAL_KEY_FIRE;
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
