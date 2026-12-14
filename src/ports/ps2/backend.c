/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 2 backend: gsKit A1B5G5R5 texture, audsrv PCM and libpad
 * input.  The audsrv IOP module is loaded from host: when available (PCSX2's
 * real-mode IOP only starts host:-loaded modules), with the embedded copy as
 * a fallback for hardware and host-less emulators. GPL-2.0. */
#include <tamtypes.h>
#include <kernel.h>
#include <delaythread.h>
#include <sifrpc.h>
#include <sifdma.h>
#include <iopheap.h>
#include <loadfile.h>
#include <libpad.h>
#include <timer.h>
#include <audsrv.h>
#include <gsKit.h>
#include <dmaKit.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/raster.h"
#include "../common/audio.h"
#include "maco_audsrv_irx.h"

#define PS2_W 320
#define PS2_H 240
#define PS2_AUDIO_RATE 44100
#define PS2_AUDIO_FRAMES 1024
/* audsrv_init() spins forever if the IOP module is not answering, so audio is
 * brought up on a worker thread and the game starts without it if it does not
 * finish in time.  GetTimerSystemTime() is divided by 576 to get milliseconds
 * (see console_clock below). */
#define PS2_AUDIO_INIT_TIMEOUT_TICKS (2u * 1000u * 576u)

static uint16_t frame_pixels[PS2_W * PS2_H] __attribute__((aligned(64)));
static GSGLOBAL *gs;
static GSTEXTURE texture;
static bool video_ready;
static bool audio_ready;
static bool pad_ready;
static bool rpc_ready;
static char pad_buffer[256] __attribute__((aligned(64)));
static int16_t audio_buffer[PS2_AUDIO_FRAMES * 2];
static uint8_t audio_init_stack[0x4000] __attribute__((aligned(16)));
static ee_thread_t audio_init_thread;
static volatile int audio_init_state; /* 0 = pending, 1 = ready, -1 = failed */

extern void *_gp;

static void ps2_rpc_init(void) {
    if (rpc_ready) return;
    sceSifInitRpc(0);
    rpc_ready = true;
}

/* SifExecModuleBuffer() copies the IRX into the IOP heap and then frees that
 * heap block.  Keep a copy allocated for the embedded fallback so the module
 * cannot be overwritten by the next allocation. */
static int ps2_exec_irx_keep(const unsigned char *irx, unsigned size) {
    unsigned aligned = (size + 15u) & ~15u;
    SifDmaTransfer_t dmat;
    void *iop_addr;
    int qid;
    iop_addr = SifAllocIopHeap((int)aligned);
    if (!iop_addr) return -1;
    dmat.src = (void *)irx;
    dmat.dest = iop_addr;
    dmat.size = aligned;
    dmat.attr = 0;
    FlushCache(WRITEBACK_DCACHE);
    qid = sceSifSetDma(&dmat, 1);
    if (!qid) return -1;
    while (sceSifDmaStat(qid) >= 0) {
    }
    return SifLoadModuleBuffer(iop_addr, 0, NULL);
}

static void ps2_audio_init_thread(void *arg) {
    int result;
    struct audsrv_fmt_t format;
    (void)arg;
    ps2_rpc_init();
    /* PCSX2's real-mode IOP does not start/import modules loaded through
     * SifExecModuleBuffer(); loading the module from host: makes its RPC
     * thread register correctly.  Keep the embedded fallback for real
     * hardware and for emulators with the host filesystem enabled. */
    SifLoadModule("rom0:LIBSD", 0, NULL);
    result = SifLoadModule("host:audsrv.irx", 0, NULL);
    if (result < 0) {
        result = ps2_exec_irx_keep((const unsigned char *)macondo_audsrv_irx,
                                   MACONDO_AUDSRV_IRX_SIZE);
    }
    if (result >= 0 && audsrv_init() == 0) {
        format.freq = PS2_AUDIO_RATE;
        format.bits = 16;
        format.channels = 2;
        if (audsrv_set_format(&format) == 0) {
            audsrv_set_volume(MAX_VOLUME);
            memset(audio_buffer, 0, sizeof(audio_buffer));
            audio_ready = true;
            audio_init_state = 1;
            ExitThread();
        }
        audsrv_quit();
    }
    audio_init_state = -1;
    ExitThread();
}

bool console_audio_platform_init(void) {
    u32 start;
    int thread_id;
    audio_init_state = 0;
    memset(&audio_init_thread, 0, sizeof(audio_init_thread));
    audio_init_thread.func = ps2_audio_init_thread;
    audio_init_thread.stack = audio_init_stack;
    audio_init_thread.stack_size = sizeof(audio_init_stack);
    audio_init_thread.gp_reg = &_gp;
    audio_init_thread.initial_priority = 1;
    audio_init_thread.current_priority = 1;
    thread_id = CreateThread(&audio_init_thread);
    if (thread_id < 0) return false;
    if (StartThread(thread_id, 0) < 0) return false;
    /* Wait briefly, then let the game start silently if audsrv is stuck. */
    start = GetTimerSystemTime();
    while (audio_init_state == 0 &&
           (u32)(GetTimerSystemTime() - start) < PS2_AUDIO_INIT_TIMEOUT_TICKS) {
        DelayThread(1000);
    }
    return audio_init_state > 0;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    audsrv_quit();
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    int space;
    if (!audio_ready) return;
    /* Only queue a block when the IOP ring buffer has room for it.  Blocking
     * with audsrv_wait_audio() here would make the 23 ms block the frame
     * period and slow the game down to ~43 fps. */
    /* Top the IOP ring up with as many blocks as fit, so a slow frame does not
     * underrun and crackle. Never block here: that would stall the game. */
    for (int blocks = 0; blocks < 4; blocks++) {
        space = audsrv_available();
        if (space < (int)sizeof(audio_buffer)) break;
        console_audio_mix(audio_buffer, PS2_AUDIO_FRAMES, PS2_AUDIO_RATE);
        audsrv_play_audio((const char *)audio_buffer, sizeof(audio_buffer));
    }
}

void console_video_init(void) {
    ps2_rpc_init();
    gs = gsKit_init_global();
    dmaKit_init(D_CTRL_RELE_OFF, D_CTRL_MFD_OFF, D_CTRL_STS_UNSPEC,
                D_CTRL_STD_OFF, D_CTRL_RCYC_8, 1 << DMA_CHANNEL_GIF);
    dmaKit_chan_init(DMA_CHANNEL_GIF);
    gsKit_init_screen(gs);
    gsKit_mode_switch(gs, GS_ONESHOT);
    memset(&texture, 0, sizeof(texture));
    texture.Width = PS2_W;
    texture.Height = PS2_H;
    /* GS CT16 is A1B5G5R5, which is exactly what CONSOLE_BGR555 writes. */
    texture.PSM = GS_PSM_CT16;
    /* gsKit's gsKit_setup_tbw() uses the same 64-pixel alignment, so this is
     * the value gsKit_texture_upload() will store for TEX0.TBW. */
    texture.TBW = (PS2_W + 63) / 64;
    texture.Clut = GS_CLUT_NONE;
    texture.Filter = GS_FILTER_NEAREST;
    texture.Mem = (u32 *)frame_pixels;
    /* The texture has to live in GS VRAM; without this the upload would go to
     * address 0 and overwrite the framebuffer. */
    texture.Vram = gsKit_vram_alloc(gs, gsKit_texture_size(PS2_W, PS2_H, texture.PSM),
                                    GSKIT_ALLOC_USERBUFFER);
    gsKit_texture_upload(gs, &texture);
    memset(frame_pixels, 0, sizeof(frame_pixels));
    video_ready = true;
}

void console_video_shutdown(void) {
    if (!video_ready) return;
    gsKit_deinit_global(gs);
    video_ready = false;
}

void console_video_begin(void) {
    memset(frame_pixels, 0, sizeof(frame_pixels));
}

void console_video_present(void) {
    int x, y;
    if (!video_ready) return;
    /* The inline transfer DMAs straight from main RAM, so write back the
     * software canvas first. */
    FlushCache(0);
    gsKit_texture_send_inline(gs, (u32 *)frame_pixels, PS2_W, PS2_H,
                              texture.Vram, texture.PSM, texture.TBW, GS_CLUT_NONE);
    x = (gs->Width - PS2_W) / 2;
    y = (gs->Height - PS2_H) / 2;
    gsKit_clear(gs, GS_SETREG_RGBAQ(0, 0, 0, 0x80, 0));
    gsKit_prim_sprite_texture(gs, &texture,
                              x, y, 0, 0,
                              x + PS2_W, y + PS2_H, PS2_W, PS2_H,
                              1, GS_SETREG_RGBAQ(0x80, 0x80, 0x80, 0x80, 0));
    gsKit_queue_exec(gs);
    gsKit_sync_flip(gs);
}

static void ps2_pad_init(void) {
    if (pad_ready) return;
    ps2_rpc_init();
    SifLoadModule("rom0:SIO2MAN", 0, NULL);
    SifLoadModule("rom0:PADMAN", 0, NULL);
    padInit(0);
    padPortOpen(0, 0, pad_buffer);
    pad_ready = true;
}

uint8_t console_input_poll(void) {
    struct padButtonStatus buttons;
    uint16_t pressed;
    uint8_t keys = 0;
    ps2_pad_init();
    if (padGetState(0, 0) != PAD_STATE_STABLE) return 0;
    if (!padRead(0, 0, &buttons) || !buttons.ok) return 0;
    pressed = (uint16_t)~buttons.btns;
    if (pressed & PAD_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (pressed & PAD_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (pressed & PAD_UP) keys |= 1u << HAL_KEY_UP;
    if (pressed & PAD_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (pressed & (PAD_CROSS | PAD_SQUARE)) keys |= 1u << HAL_KEY_FIRE;
    if (pressed & (PAD_CIRCLE | PAD_SELECT)) keys |= 1u << HAL_KEY_ESC;
    if (pressed & (PAD_START | PAD_TRIANGLE)) keys |= 1u << HAL_KEY_ENTER;
    return keys;
}

void console_hal_poll(void) {
    (void)console_input_poll();
}

uint16_t console_clock(void) {
    return (uint16_t)(GetTimerSystemTime() / 576u);
}

uint16_t console_clock_hz(void) {
    return 1000;
}

ConsoleCanvas console_video_canvas(void) {
    ConsoleCanvas canvas = {frame_pixels, PS2_W, PS2_H, PS2_W, CONSOLE_BGR555};
    return canvas;
}
