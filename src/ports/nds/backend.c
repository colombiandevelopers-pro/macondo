/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Nintendo DS backend. The shared rasterizer targets a 320x240 BGR555
 * staging canvas which is uploaded by DMA to a 512x256 mode-5 bitmap
 * background and scaled 4:5 to 256x192 by the 2D engine's affine matrix.
 * GPL-2.0.
 *
 * The calico ds9-legacy runtime places the IRQ and SVC stacks in the top of
 * DTCM, immediately above the main thread stack.  The port moves the main
 * thread stack to main RAM with __stacksize__ (calico's bootstub carves it
 * from the heap), relocates the IRQ/SVC stacks to main RAM and compiles the
 * upstream post-1.2.0 threadStart/threadPause fix into the ROM.
 *
 * calico 1.2.0's IRQ-driven PXI path resets the console in melonDS DS, so the
 * port replaces it with a polled PXI backend (calico_pxi.c).  Audio uses
 * calico's native sound driver directly (calico_sound.c + soundPreparePcm),
 * with four rotating PCM channels pumped from the game loop.  The game loop is
 * paced at 60 Hz by polling REG_VCOUNT in console_video_present() instead of
 * enabling VBlank callbacks.  libnds systemStartup() also enables the VBlank
 * IRQ; calico's IRQ path does not resume the game loop after the first VBlank,
 * so the port disables that IRQ explicitly in maco_nds_early_init().  Save
 * storage (storage.c) mounts libfat lazily and restores REG_IE afterwards for
 * the same reason. */
#include <nds.h>
#include <calico/nds/arm9/sound.h>
#include <nds/dma.h>
#include <calico/nds/irq.h>
#include <calico/arm/cache.h>
#include <stdlib.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif

extern void maco_pxi_poll(void);

/* Read by calico's ARM9 bootstub.  A non-zero value larger than the free DTCM
 * makes the bootstub carve the main thread stack out of the main-RAM heap,
 * moving it away from the IRQ/SVC stacks. */
u32 __stacksize__ = 0x8000;

static uint16_t* staging;
static uint16_t* screen;
static unsigned frame_count;
#define NDS_HW_SPR_CAP 16
static u16* nds_spr_gfx[NDS_HW_SPR_CAP];
static uint8_t nds_hw_spr_count;
static uint8_t nds_oam_ready;

void console_hw_begin_sprites(void) {
    nds_hw_spr_count = 0;
}
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    (void)blend_mode;
    if (!nds_oam_ready || !image || !image->pixels) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 32 || image->height > 32) return 0;
    if (nds_hw_spr_count >= NDS_HW_SPR_CAP) return 0;
    if (!alpha) return 1;
    uint8_t idx = nds_hw_spr_count++;
    u16 *dst = nds_spr_gfx[idx];
    if (!dst) return 0;
    const uint16_t *src = (const uint16_t *)image->pixels;
    /* Copy into 32x32 A1B5G5R5 BMP OAM slot (bit15=1 opaque, 0=transparent). */
    for (unsigned y = 0; y < 32u; y++) {
        u16 *drow = dst + y * 32u;
        if (y < image->height) {
            const uint16_t *srow = src + y * image->width;
            for (unsigned x = 0; x < image->width; x++) {
                uint16_t c = srow[x];
                drow[x] = (c & 1u)
                    ? (u16)(0x8000u | ((c >> 11) & 0x001Fu) |
                            ((c >> 1) & 0x03E0u) | ((c << 9) & 0x7C00u))
                    : 0u;
            }
            for (unsigned x = image->width; x < 32u; x++) drow[x] = 0u;
        } else {
            memset(drow, 0, 32u * sizeof(u16));
        }
    }
    /* Map 320x240 game coords -> 256x192 LCD (4:5 scale matching BG3 matrix). */
    int ox = ((int)cx * 4) / 5 - 16;
    int oy = ((int)cy * 4) / 5 - 16;
    int oam_alpha = ((int)alpha * 15 + 127) / 255;
    if (oam_alpha < 1) oam_alpha = 1;
    if (sx <= 0) sx = 100;
    if (sy <= 0) sy = 100;
    bool use_affine = (angle != 0 || sx != 100 || sy != 100);
    if (use_affine) {
        int brads = (angle * 32768) / 360;
        int inv_sx = (256 * 125) / sx; /* include 1.25x (4:5) display scale */
        int inv_sy = (256 * 125) / sy;
        oamRotateScale(&oamMain, idx, brads, inv_sx, inv_sy);
        oamSet(&oamMain, idx, ox - 16, oy - 16, 0, oam_alpha,
               SpriteSize_32x32, SpriteColorFormat_Bmp, dst,
               idx, true, false, false, false, false);
    } else {
        /* Normal (non-affine) BMP OAM sprite: exact H/V flip in hardware. */
        oamSet(&oamMain, idx, ox, oy, 0, oam_alpha,
               SpriteSize_32x32, SpriteColorFormat_Bmp, dst,
               -1, false, false, (flip & 1u) != 0, (flip & 2u) != 0, false);
    }
    return 1;
}
void console_hw_end_sprites(void) {
    if (!nds_oam_ready) return;
    for (int i = nds_hw_spr_count; i < NDS_HW_SPR_CAP; i++) {
        /* Clear directly so previously affine/RotateScale slots never trip
           libnds' oamSetHidden() sassert(). */
        oamMain.oamMemory[i].isRotateScale = false;
        oamMain.oamMemory[i].isHidden = true;
    }
}

void maco_nds_early_init(void) {
    /* libnds systemStartup() enables the VBlank IRQ, but calico's IRQ vector
     * is not prepared for libnds' handler and the game never uses VBlank
     * callbacks.  With VBlank left enabled, the first vertical blank after a
     * couple of frames hangs the ARM9, freezing the picture.  Disable it
     * explicitly; PXI is serviced by polling (calico_pxi.c). */
    irqDisable(IRQ_VBLANK);
}

#define NDS_AUDIO_RATE (SOUND_MIXER_FREQ_HZ / 2)
#define NDS_AUDIO_RING 4096
#define NDS_AUDIO_CHUNK 512

static int16_t nds_ring[NDS_AUDIO_RING] __attribute__((aligned(32)));
static int16_t nds_stereo[NDS_AUDIO_CHUNK * 2] __attribute__((aligned(32)));
static uint32_t nds_wr_pos;
static uint32_t nds_play_pos;
static uint16_t nds_last_tmr;
static uint8_t nds_tmr_frac;
static bool audio_ready;

#ifdef MACONDO_HAS_VIDEO
static uint16_t nds_vid_pal[256];
static uint32_t nds_last_vid_gen;
static uint32_t nds_last_pal_gen;
static uint16_t nds_last_vid_w;
static uint16_t nds_last_vid_h;
static uint8_t nds_video_mode_active;
static uint16_t nds_prev_hud[256 * 56];
static uint8_t nds_prev_hud_valid;
#endif

static void nds_fill_ring(uint32_t count) {
    while (count > 0u) {
        uint32_t take = count < NDS_AUDIO_CHUNK ? count : NDS_AUDIO_CHUNK;
        uint32_t to_end = NDS_AUDIO_RING - nds_wr_pos;
        if (take > to_end) take = to_end;
        console_audio_mix(nds_stereo, take, NDS_AUDIO_RATE);
        for (uint32_t i = 0; i < take; i++)
            nds_ring[nds_wr_pos + i] = nds_stereo[i * 2u];
        armDCacheFlush(nds_ring + nds_wr_pos, take * sizeof(int16_t));
        nds_wr_pos = (nds_wr_pos + take) & (NDS_AUDIO_RING - 1u);
        count -= take;
    }
}

bool console_audio_platform_init(void) {
    soundInit();
    soundSetMixerVolume(127);
    soundSetMixerConfig(SoundOutSrc_Mixer, SoundOutSrc_Mixer, false, false);
    soundSetAutoUpdate(true);
    soundPowerOn();
    memset(nds_ring, 0, sizeof(nds_ring));
    nds_wr_pos = 0u;
    nds_play_pos = 0u;
    nds_tmr_frac = 0u;
    nds_fill_ring(NDS_AUDIO_RING);
    TIMER_CR(2) = 0;
    TIMER_DATA(2) = 0;
    TIMER_CR(2) = TIMER_ENABLE | TIMER_DIV_1024;
    nds_last_tmr = TIMER_DATA(2);
    /* calico's PCM length is in 32-bit words (bytes / 4). */
    soundPreparePcm(0 | SOUND_START, 2047, 64,
                    soundTimerFromHz(NDS_AUDIO_RATE),
                    SoundMode_Repeat, SoundFmt_Pcm16,
                    nds_ring, 0, NDS_AUDIO_RING / 2u);
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (audio_ready) {
        TIMER_CR(2) = 0;
        soundStop(0xffff);
        soundPowerOff();
        audio_ready = false;
    }
}

void console_audio_platform_pump(void) {
    if (!audio_ready) return;
    uint16_t now = TIMER_DATA(2);
    uint32_t ticks = (uint16_t)(now - nds_last_tmr) + nds_tmr_frac;
    uint32_t consumed = ticks >> 1;
    nds_last_tmr = now;
    nds_tmr_frac = (uint8_t)(ticks & 1u);
    if (!consumed) return;
    if (consumed >= NDS_AUDIO_RING) {
        nds_play_pos = (nds_play_pos + consumed) & (NDS_AUDIO_RING - 1u);
        nds_wr_pos = nds_play_pos;
        nds_fill_ring(NDS_AUDIO_RING);
        return;
    }
    nds_play_pos = (nds_play_pos + consumed) & (NDS_AUDIO_RING - 1u);
    uint32_t behind = (nds_play_pos - nds_wr_pos) & (NDS_AUDIO_RING - 1u);
    if (behind >= 128u) nds_fill_ring(behind);
}

void console_video_init(void) {
    videoSetMode(MODE_5_2D | DISPLAY_SPR_ACTIVE);
    /* The game uses the main (top) screen; keep the sub screen black instead
     * of leaving its default white backdrop visible. */
    videoSetModeSub(MODE_0_2D);
    BG_PALETTE[0] = 0;
    BG_PALETTE_SUB[0] = 0;
    vramSetBankA(VRAM_A_MAIN_BG_0x06000000);
    vramSetBankB(VRAM_B_MAIN_BG_0x06020000);
    /* Keep hardware BMP OAM disabled for now: enabling VRAM_E +
       oamInit(SpriteMapping_Bmp_1D_128) leaves the main BG3 output blank in
       NooDS/test_battery. Software BGR555 rasterization draws every sprite size
       with exact colors, scaling, flipping, and alpha. */
    nds_oam_ready = 0u;
    (void)bgInit(3, BgType_Bmp16, BgSize_B16_512x256, 0, 0);
    /* Hardware scales the 320x240 staging area down to the 256x192 LCD using
     * the BG affine matrix (320/256 = 240/192 = 1.25 = 0x140 in 24.8). */
    bgSetCenter(3, 0, 0);
    bgSetScroll(3, 0, 0);
    bgSetScale(3, 0x140, 0x140);
    bgUpdate();
    /* Ask libnds where BG3's bitmap actually lives instead of assuming the
     * bank A base; this keeps the blit correct if the bank mapping changes. */
    screen = bgGetGfxPtr(3);
    if (!screen) screen = BG_GFX;
    staging = (uint16_t*)malloc(320 * 240 * sizeof(uint16_t));
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
#ifdef MACONDO_HAS_VIDEO
    nds_last_vid_gen = 0u;
    nds_last_pal_gen = 0u;
    nds_last_vid_w = 0u;
    nds_last_vid_h = 0u;
    nds_video_mode_active = 0u;
    nds_prev_hud_valid = 0u;
    macondo_video_set_direct(1);
#endif
}

void console_video_shutdown(void) {
    free(staging);
    staging = NULL;
    screen = NULL;
}

void console_video_begin(void) {
    if (staging) memset(staging, 0, 320 * 240 * sizeof(uint16_t));
}

void console_video_present(void) {
    uint16_t* framebuffer = screen;
#ifdef MACONDO_HAS_VIDEO
    if (framebuffer) {
        const uint8_t* vp = NULL;
        const uint16_t* vpal = NULL;
        uint16_t vw = 0, vh = 0, vpal_count = 0;
        uint32_t vgen = 0, pgen = 0;
        if (macondo_video_get_indexed_frame(&vp, &vw, &vh, &vpal, &vpal_count, &vgen, &pgen) &&
            vw && vh && vw <= 256u && vh <= 192u) {
            bool res_changed = (!nds_video_mode_active || vw != nds_last_vid_w || vh != nds_last_vid_h);
            bool pal_changed = (res_changed || pgen != nds_last_pal_gen);
            bool vid_dirty = (res_changed || pal_changed || vgen != nds_last_vid_gen);
            bool hud_dirty = (!nds_prev_hud_valid || vid_dirty);
            unsigned x0 = (256u - vw) / 2u;
            unsigned y0 = (192u - vh) / 2u;
            if (!nds_video_mode_active) {
                /* Render native 256x192 1:1 with zero affine downscaling overhead. */
                bgSetScale(3, 0x100, 0x100);
                bgUpdate();
                nds_video_mode_active = 1u;
            }
            if (res_changed) {
                for (unsigned y = 0; y < 192u; y++)
                    memset(framebuffer + y * 512u, 0, 256u * sizeof(uint16_t));
                nds_last_vid_w = vw;
                nds_last_vid_h = vh;
            }
            if (pal_changed) {
                for (unsigned i = 0; i < vpal_count && i < 256u; i++) {
                    uint16_t p = vpal[i];
                    nds_vid_pal[i] = (uint16_t)(0x8000u | ((p >> 11) & 31u) |
                                                ((p >> 1) & 0x03E0u) | ((p << 9) & 0x7C00u));
                }
                nds_last_pal_gen = pgen;
            }
            if (staging && !hud_dirty) {
                for (unsigned y = 0; y < 56u; y++) {
                    if (memcmp(staging + y * 320u, nds_prev_hud + y * 256u, 256u * sizeof(uint16_t)) != 0) {
                        hud_dirty = true;
                        break;
                    }
                }
            }
            if (vid_dirty) {
                bool pair_ok = (((x0 | vw) & 1u) == 0u);
                for (unsigned y = 0; y < vh; y++) {
                    const uint8_t* src = vp + (uint32_t)y * vw;
                    uint16_t* dst = framebuffer + (y0 + y) * 512u + x0;
                    if (pair_ok) {
                        uint32_t* dst32 = (uint32_t*)(void*)dst;
                        unsigned pairs = vw >> 1;
                        for (unsigned x = 0; x < pairs; x++) {
                            uint16_t c0 = nds_vid_pal[src[x * 2u]];
                            uint16_t c1 = nds_vid_pal[src[x * 2u + 1u]];
                            dst32[x] = (uint32_t)c0 | ((uint32_t)c1 << 16);
                        }
                    } else {
                        for (unsigned x = 0; x < vw; x++) dst[x] = nds_vid_pal[src[x]];
                    }
                }
                nds_last_vid_gen = vgen;
            } else if (hud_dirty && staging) {
                /* Restore only the top 56 HUD rows from the cached video frame. */
                for (unsigned y = 0; y < 56u; y++) {
                    uint16_t* dst = framebuffer + y * 512u;
                    if (y < y0 || y >= y0 + vh) {
                        memset(dst, 0, 256u * sizeof(uint16_t));
                    } else {
                        const uint8_t* src = vp + (uint32_t)(y - y0) * vw;
                        for (unsigned x = 0; x < vw; x++) dst[x0 + x] = nds_vid_pal[src[x]];
                    }
                }
            }
            if (hud_dirty && staging) {
                for (unsigned y = 0; y < 56u; y++) {
                    const uint16_t* srow = staging + y * 320u;
                    uint16_t* drow = framebuffer + y * 512u;
                    uint16_t* prow = nds_prev_hud + y * 256u;
                    memcpy(prow, srow, 256u * sizeof(uint16_t));
                    for (unsigned x = 0; x < 256u; x++) {
                        uint16_t px = srow[x];
                        if (px) drow[x] = px;
                    }
                }
                nds_prev_hud_valid = 1u;
            }
            while (REG_VCOUNT >= 192) {}
            while (REG_VCOUNT < 192) {}
            frame_count++;
            return;
        }
        if (nds_video_mode_active) {
            bgSetScale(3, 0x140, 0x140);
            bgUpdate();
            nds_video_mode_active = 0u;
            nds_last_vid_gen = 0u;
            nds_last_pal_gen = 0u;
            nds_last_vid_w = 0u;
            nds_last_vid_h = 0u;
            nds_prev_hud_valid = 0u;
        }
    }
#endif
    if (staging && framebuffer) {
        /* Upload the 320x240 canvas into the 512-pixel-stride BG bitmap and
         * let the 2D engine perform the 4:5 hardware scale. */
        armDCacheFlush(staging, 320u * 240u * sizeof(uint16_t));
        for (unsigned y = 0; y < 240; y++) {
            dmaCopyWords(3, staging + y * 320u, framebuffer + y * 512u,
                         320u * sizeof(uint16_t));
        }
    }
    /* Pace the game loop at 60 Hz by polling VCOUNT instead of enabling the
     * VBlank IRQ (see maco_nds_early_init).  Waiting until VBlank ends first
     * avoids running two frames inside one vertical blank. */
    while (REG_VCOUNT >= 192) {}
    while (REG_VCOUNT < 192) {}
    if (nds_oam_ready) oamUpdate(&oamMain);
    frame_count++;
}

uint16_t console_input_poll_ex(void) {
    uint16_t keys = 0;
    uint32_t buttons;
    scanKeys();
    buttons = keysHeld();
    if (buttons & KEY_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & KEY_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & KEY_UP) keys |= 1u << HAL_KEY_UP;
    if (buttons & KEY_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & KEY_A) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & KEY_B) keys |= 1u << HAL_KEY_ESC;
    /* A also confirms, so the usual action button starts the game from the
     * "PRESS START" title screen. */
    if (buttons & (KEY_A | KEY_START)) keys |= 1u << HAL_KEY_ENTER;
    if (buttons & KEY_SELECT) keys |= 1u << HAL_KEY_SELECT;
    if (buttons & KEY_X) keys |= 1u << HAL_KEY_X;
    if (buttons & KEY_Y) keys |= 1u << HAL_KEY_Y;
    if (buttons & KEY_L) keys |= 1u << HAL_KEY_L;
    if (buttons & KEY_R) keys |= 1u << HAL_KEY_R;
    if (buttons & KEY_TOUCH) {
        touchPosition touch;
        touchRead(&touch);
        if (touch.px || touch.py) keys |= 1u << HAL_KEY_FIRE;
    }
    return keys;
}

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)frame_count;
}

uint16_t console_clock_hz(void) {
    return 60;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {staging, 320, 240, 320, CONSOLE_BGR555};
    return canvas;
}
