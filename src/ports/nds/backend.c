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
 * storage is disabled: melonDS applies the DLDI patch and fatInitDefault()
 * returns true, but libfat's calico mount then leaves the render path hung. */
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

extern void maco_pxi_poll(void);

/* Read by calico's ARM9 bootstub.  A non-zero value larger than the free DTCM
 * makes the bootstub carve the main thread stack out of the main-RAM heap,
 * moving it away from the IRQ/SVC stacks. */
u32 __stacksize__ = 0x8000;

static uint16_t* staging;
static uint16_t* screen;
static unsigned frame_count;

void maco_nds_early_init(void) {
    /* libnds systemStartup() enables the VBlank IRQ, but calico's IRQ vector
     * is not prepared for libnds' handler and the game never uses VBlank
     * callbacks.  With VBlank left enabled, the first vertical blank after a
     * couple of frames hangs the ARM9, freezing the picture.  Disable it
     * explicitly; PXI is serviced by polling (calico_pxi.c). */
    irqDisable(IRQ_VBLANK);
}

#define NDS_AUDIO_RATE SOUND_MIXER_FREQ_HZ
#define NDS_AUDIO_FRAMES 512
#define NDS_AUDIO_CHANNELS 4

static int16_t nds_mono[NDS_AUDIO_CHANNELS][NDS_AUDIO_FRAMES] __attribute__((aligned(32)));
static int16_t nds_stereo[NDS_AUDIO_FRAMES * 2] __attribute__((aligned(32)));
static unsigned nds_next_channel;
static bool audio_ready;

bool console_audio_platform_init(void) {
    soundInit();
    soundSetMixerVolume(127);
    soundSetMixerConfig(SoundOutSrc_Mixer, SoundOutSrc_Mixer, false, false);
    soundSetAutoUpdate(true);
    soundPowerOn();
    memset(nds_mono, 0, sizeof(nds_mono));
    nds_next_channel = 0;
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (audio_ready) {
        soundStop(0xffff);
        soundPowerOff();
        audio_ready = false;
    }
}

void console_audio_platform_pump(void) {
    unsigned active, ch, tries;
    if (!audio_ready) return;
    active = soundGetActiveChannels();
    for (tries = 0; tries < NDS_AUDIO_CHANNELS; tries++) {
        ch = (nds_next_channel + tries) % NDS_AUDIO_CHANNELS;
        if (!(active & (1u << ch))) break;
    }
    if (tries == NDS_AUDIO_CHANNELS) return;
    nds_next_channel = (ch + 1) % NDS_AUDIO_CHANNELS;
    console_audio_mix(nds_stereo, NDS_AUDIO_FRAMES, NDS_AUDIO_RATE);
    for (unsigned i = 0; i < NDS_AUDIO_FRAMES; i++) nds_mono[ch][i] = nds_stereo[i * 2];
    armDCacheFlush(nds_mono[ch], sizeof(nds_mono[ch]));
    /* calico's PCM length is in 16-bit words: all mono samples must be queued. */
    soundPreparePcm(ch | SOUND_START, 2047, 64,
                    soundTimerFromHz(NDS_AUDIO_RATE),
                    SoundMode_OneShot, SoundFmt_Pcm16,
                    nds_mono[ch], 0, NDS_AUDIO_FRAMES);
}

void console_video_init(void) {
    videoSetMode(MODE_5_2D);
    /* The game uses the main (top) screen; keep the sub screen black instead
     * of leaving its default white backdrop visible. */
    videoSetModeSub(MODE_0_2D);
    BG_PALETTE[0] = 0;
    BG_PALETTE_SUB[0] = 0;
    vramSetBankA(VRAM_A_MAIN_BG_0x06000000);
    vramSetBankB(VRAM_B_MAIN_BG_0x06020000);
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
    if (staging && framebuffer) {
        /* Upload the 320x240 canvas into the 512-pixel-stride BG bitmap and
         * let the 2D engine perform the 4:5 hardware scale. */
        armDCacheFlushAll();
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
    frame_count++;
}

uint8_t console_input_poll(void) {
    uint8_t keys = 0;
    uint32_t buttons;
    scanKeys();
    buttons = keysHeld();
    if (buttons & KEY_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (buttons & KEY_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (buttons & KEY_UP) keys |= 1u << HAL_KEY_UP;
    if (buttons & KEY_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (buttons & (KEY_A | KEY_X)) keys |= 1u << HAL_KEY_FIRE;
    if (buttons & KEY_B) keys |= 1u << HAL_KEY_ESC;
    /* A also confirms, so the usual action button starts the game from the
     * "PRESS START" title screen. */
    if (buttons & (KEY_A | KEY_START)) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}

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
