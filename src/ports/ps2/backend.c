/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 2 backend: gsKit A1B5G5R5 texture, audsrv PCM and libpad
 * input.  The audsrv IOP module is embedded in the ELF and loaded with
 * SifExecModuleBuffer() after patching rom0:LOADFILE with sbv_patch_enable_lmb(),
 * so audio works without host: files or HostFs. GPL-2.0. */
#include <tamtypes.h>
#include <kernel.h>
#include <delaythread.h>
#include <sifrpc.h>
#include <loadfile.h>
#include <sbv_patches.h>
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
 * finish in time.  GetTimerSystemTime() counts EE bus clocks (147.456 MHz), so
 * use the SDK helper instead of assuming a tick rate. */
#define PS2_AUDIO_INIT_TIMEOUT_TICKS ((u32)MSec2TimerBusClock(2000))

static uint16_t frame_pixels[PS2_W * PS2_H] __attribute__((aligned(64)));
static GSGLOBAL *gs;
static GSTEXTURE texture;
static bool video_ready;
typedef struct {
    const ConsoleImage *img;
    int16_t cx, cy, sx, sy;
    uint8_t flip, alpha, blend;
} Ps2HwSpr;
#define PS2_HW_SPR_CAP 16
static Ps2HwSpr ps2_hw_spr[PS2_HW_SPR_CAP];
static GSTEXTURE ps2_spr_tex[PS2_HW_SPR_CAP];
static uint8_t ps2_hw_spr_count;
static uint32_t ps2_spr_vram_base;
static uint32_t ps2_spr_slot_bytes;

void console_hw_begin_sprites(void) { ps2_hw_spr_count = 0; }
int console_hw_draw_sprite(const ConsoleImage *image, int16_t cx, int16_t cy,
                           uint8_t flip, int16_t sx, int16_t sy, int16_t angle,
                           uint8_t alpha, uint8_t blend_mode) {
    if (!video_ready || !ps2_spr_vram_base || !image || !image->pixels || angle != 0) return 0;
    if (image->width == 0 || image->height == 0 ||
        image->width > 64 || image->height > 64) return 0;
    if (ps2_hw_spr_count >= PS2_HW_SPR_CAP) return 0;
    uint8_t idx = ps2_hw_spr_count++;
    ps2_hw_spr[idx].img = image;
    ps2_hw_spr[idx].cx = cx;
    ps2_hw_spr[idx].cy = cy;
    ps2_hw_spr[idx].sx = sx ? sx : 100;
    ps2_hw_spr[idx].sy = sy ? sy : 100;
    ps2_hw_spr[idx].flip = flip;
    ps2_hw_spr[idx].alpha = alpha;
    ps2_hw_spr[idx].blend = blend_mode;
    return 1;
}
void console_hw_end_sprites(void) {}
static bool audio_ready;
static bool pad_ready;
static bool rpc_ready;
static char pad_buffer[2][256] __attribute__((aligned(64)));
static int16_t audio_buffer[PS2_AUDIO_FRAMES * 2];
static uint8_t audio_init_stack[0x4000] __attribute__((aligned(16)));
static ee_thread_t audio_init_thread;
static volatile int audio_init_state; /* 0 = pending, 1 = ready, -1 = failed */

extern void *_gp;

static void ps2_rpc_init(void) {
    if (rpc_ready) return;
    sceSifInitRpc(0);
    /* rom0:LOADFILE predates LOADFILE_F_MOD_BUF_LOAD and silently fails for
     * SifExecModuleBuffer() unless this SBV patch is applied to IOP RAM. */
    sbv_patch_enable_lmb();
    rpc_ready = true;
}

static void ps2_audio_init_thread(void *arg) {
    int result;
    struct audsrv_fmt_t format;
    (void)arg;
    ps2_rpc_init();
    SifLoadModule("rom0:LIBSD", 0, NULL);
    result = SifExecModuleBuffer((void *)macondo_audsrv_irx,
                                 MACONDO_AUDSRV_IRX_SIZE, 0, NULL, NULL);
    if (result < 0) {
        /* Fallback for setups where the SBV patch cannot be applied. */
        result = SifLoadModule("host:audsrv.irx", 0, NULL);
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
    /* Hardware GS bilinear filtering smooths the 320x240 canvas across 640x512. */
    texture.Filter = GS_FILTER_LINEAR;
    texture.Mem = (u32 *)frame_pixels;
    /* The texture has to live in GS VRAM; without this the upload would go to
     * address 0 and overwrite the framebuffer. */
    texture.Vram = gsKit_vram_alloc(gs, gsKit_texture_size(PS2_W, PS2_H, texture.PSM),
                                    GSKIT_ALLOC_USERBUFFER);
    gsKit_texture_upload(gs, &texture);
    /* Reserve 16 dedicated GS VRAM sprite slots (16 x 8 KiB = 128 KiB of 4 MiB). */
    ps2_spr_slot_bytes = gsKit_texture_size(64, 64, GS_PSM_CT16);
    ps2_spr_vram_base = gsKit_vram_alloc(gs, ps2_spr_slot_bytes * PS2_HW_SPR_CAP, GSKIT_ALLOC_USERBUFFER);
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
    ps2_hw_spr_count = 0;
}

void console_video_present(void) {
    if (!video_ready) return;
    /* The inline transfer DMAs straight from main RAM, so write back the
     * software canvas first. */
    FlushCache(0);
    gsKit_texture_send_inline(gs, (u32 *)frame_pixels, PS2_W, PS2_H,
                              texture.Vram, texture.PSM, texture.TBW, GS_CLUT_NONE);
    gsKit_clear(gs, GS_SETREG_RGBAQ(0, 0, 0, 0x80, 0));
    /* Scale the 320x240 canvas across the full GS display (matches Dreamcast). */
    gsKit_prim_sprite_texture(gs, &texture,
                              0, 0, 0, 0,
                              gs->Width, gs->Height, PS2_W, PS2_H,
                              1, GS_SETREG_RGBAQ(0x80, 0x80, 0x80, 0x80, 0));
    /* Hardware GS sprite quads (scaled, flipped, alpha-tinted via GS VRAM slots). */
    if (ps2_hw_spr_count && ps2_spr_vram_base) {
        float sx_disp = (float)gs->Width / (float)PS2_W;
        float sy_disp = (float)gs->Height / (float)PS2_H;
        for (uint8_t i = 0; i < ps2_hw_spr_count; i++) {
            const Ps2HwSpr *sp = &ps2_hw_spr[i];
            GSTEXTURE *st = &ps2_spr_tex[i];
            uint32_t vram_slot = ps2_spr_vram_base + (uint32_t)i * ps2_spr_slot_bytes;
            memset(st, 0, sizeof(*st));
            st->Width = sp->img->width;
            st->Height = sp->img->height;
            st->PSM = GS_PSM_CT16;
            st->TBW = (sp->img->width + 63) / 64;
            if (st->TBW < 1) st->TBW = 1;
            st->Clut = GS_CLUT_NONE;
            st->Filter = GS_FILTER_NEAREST;
            st->Vram = vram_slot;
            gsKit_texture_send_inline(gs, (u32 *)sp->img->pixels,
                                      st->Width, st->Height, vram_slot,
                                      GS_PSM_CT16, st->TBW, GS_CLUT_NONE);
            float dw = ((float)sp->img->width * (float)(sp->sx < 0 ? -sp->sx : sp->sx)) / 100.0f;
            float dh = ((float)sp->img->height * (float)(sp->sy < 0 ? -sp->sy : sp->sy)) / 100.0f;
            if (dw < 1.0f) dw = 1.0f;
            if (dh < 1.0f) dh = 1.0f;
            float x1 = ((float)sp->cx - dw * 0.5f) * sx_disp;
            float y1 = ((float)sp->cy - dh * 0.5f) * sy_disp;
            float x2 = x1 + dw * sx_disp;
            float y2 = y1 + dh * sy_disp;
            float u1 = (sp->flip & 1u) ? (float)st->Width : 0.0f;
            float u2 = (sp->flip & 1u) ? 0.0f : (float)st->Width;
            float v1 = (sp->flip & 2u) ? (float)st->Height : 0.0f;
            float v2 = (sp->flip & 2u) ? 0.0f : (float)st->Height;
            u8 ga = (u8)((sp->alpha * 0x80u) / 255u);
            gsKit_prim_sprite_texture(gs, st, x1, y1, u1, v1, x2, y2, u2, v2,
                                      1, GS_SETREG_RGBAQ(0x80, 0x80, 0x80, ga, 0));
        }
    }
    gsKit_queue_exec(gs);
    gsKit_sync_flip(gs);
}

static void ps2_pad_init(void) {
    if (pad_ready) return;
    ps2_rpc_init();
    SifLoadModule("rom0:SIO2MAN", 0, NULL);
    SifLoadModule("rom0:PADMAN", 0, NULL);
    padInit(0);
    padPortOpen(0, 0, pad_buffer[0]);
    padPortOpen(1, 0, pad_buffer[1]);
    pad_ready = true;
}

uint16_t console_input_poll_player(uint8_t player) {
    struct padButtonStatus buttons;
    uint16_t pressed;
    uint16_t keys = 0;
    if (player >= 2u) return 0;
    ps2_pad_init();
    if (padGetState(player, 0) != PAD_STATE_STABLE) return 0;
    memset(&buttons, 0, sizeof(buttons));
    /* padRead()'s return value is the success flag (as in the PS2SDK pad
     * sample); padman can leave buttons.ok at zero even while filling btns,
     * which previously discarded every input and made static title screens
     * look frozen. */
    if (!padRead(player, 0, &buttons)) return 0;
    pressed = (uint16_t)~buttons.btns;
    if (pressed & PAD_LEFT) keys |= 1u << HAL_KEY_LEFT;
    if (pressed & PAD_RIGHT) keys |= 1u << HAL_KEY_RIGHT;
    if (pressed & PAD_UP) keys |= 1u << HAL_KEY_UP;
    if (pressed & PAD_DOWN) keys |= 1u << HAL_KEY_DOWN;
    if (pressed & PAD_CROSS) keys |= 1u << HAL_KEY_FIRE;
    if (pressed & (PAD_CIRCLE | PAD_SQUARE)) keys |= 1u << HAL_KEY_ESC;
    if (pressed & PAD_START) keys |= 1u << HAL_KEY_ENTER;
    if (pressed & PAD_SELECT) keys |= 1u << HAL_KEY_SELECT;
    if (pressed & PAD_TRIANGLE) keys |= 1u << HAL_KEY_X;
    if (pressed & PAD_SQUARE) keys |= 1u << HAL_KEY_Y;
    if (pressed & PAD_L1) keys |= 1u << HAL_KEY_L;
    if (pressed & PAD_R1) keys |= 1u << HAL_KEY_R;
    /* DualShock 2 left analog stick (only valid in analog mode 0x7x; digital
     * pads leave ljoy_h/ljoy_v at 0, which previously held LEFT/UP forever). */
    if ((buttons.mode & 0xF0u) == 0x70u) {
        if (buttons.ljoy_h < 64u) keys |= 1u << HAL_KEY_LEFT;
        else if (buttons.ljoy_h > 192u) keys |= 1u << HAL_KEY_RIGHT;
        if (buttons.ljoy_v < 64u) keys |= 1u << HAL_KEY_UP;
        else if (buttons.ljoy_v > 192u) keys |= 1u << HAL_KEY_DOWN;
    }
    return keys;
}

uint16_t console_input_poll_ex(void) { return console_input_poll_player(0); }

uint8_t console_input_poll(void) { return (uint8_t)console_input_poll_ex(); }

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
