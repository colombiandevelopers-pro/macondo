/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Nokia N-Gage audio platform adapter. GPL-2.0.
 *
 * Symbian 6.1 EKA1 exposes audio through the ROM AudioServer/audio.ldd
 * stack, which is not implemented by the EKA2L1 NEM-4 emulator used to
 * validate this port.  EKA2L1 provides its host audio DSP output stream
 * through the HLE dispatch bridge (SVC 0xC10000, stream entry points used
 * by its MediaClientAudioStream patch); this adapter feeds that 16 kHz
 * stereo PCM stream directly from the shared mixer. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "ngage_platform.h"

#define NGAGE_AUDIO_RATE 16000u
#define NGAGE_TICK_HZ 64u
#define NGAGE_FRAMES_PER_TICK (NGAGE_AUDIO_RATE / NGAGE_TICK_HZ)
#define NGAGE_AUDIO_MAX_FRAMES 2048u

#define NG_DISPATCH_OUT_CREATE   0x40u
#define NG_DISPATCH_OUT_WRITE    0x41u
#define NG_DISPATCH_STREAM_PROPS 0x42u
#define NG_DISPATCH_STREAM_START 0x43u
#define NG_DISPATCH_STREAM_STOP  0x44u
#define NG_DISPATCH_STREAM_DESTR 0x4Bu

static uint32_t stream_handle;
static uint32_t last_tick;
static int16_t mix[NGAGE_AUDIO_MAX_FRAMES * 2];
static bool audio_ready;

bool console_audio_platform_init(void) {
    uint32_t handle, r;
    if (audio_ready) return true;
    handle = ng_hle_dispatch(NG_DISPATCH_OUT_CREATE, 0u, 0u, 0u);
    if (!handle) return false;
    r = ng_hle_dispatch(NG_DISPATCH_STREAM_PROPS, handle,
                        NGAGE_AUDIO_RATE, 2u);
    if (r != 0u) {
        (void)ng_hle_dispatch(NG_DISPATCH_STREAM_DESTR, handle, 0u, 0u);
        return false;
    }
    r = ng_hle_dispatch(NG_DISPATCH_STREAM_START, handle, 0u, 0u);
    if (r != 0u) {
        (void)ng_hle_dispatch(NG_DISPATCH_STREAM_DESTR, handle, 0u, 0u);
        return false;
    }
    stream_handle = handle;
    last_tick = ng_tick_count();
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!audio_ready) return;
    (void)ng_hle_dispatch(NG_DISPATCH_STREAM_STOP, stream_handle, 0u, 0u);
    (void)ng_hle_dispatch(NG_DISPATCH_STREAM_DESTR, stream_handle, 0u, 0u);
    stream_handle = 0u;
    audio_ready = false;
}

void console_audio_platform_pump(void) {
    uint32_t now, ticks, frames;
    if (!audio_ready || !stream_handle) return;
    now = ng_tick_count();
    ticks = (uint32_t)(uint16_t)(now - last_tick);
    if (!ticks) return;
    if (ticks > 8u) ticks = 8u;
    last_tick = now;
    frames = ticks * NGAGE_FRAMES_PER_TICK;
    if (frames > NGAGE_AUDIO_MAX_FRAMES) frames = NGAGE_AUDIO_MAX_FRAMES;
    console_audio_mix(mix, frames, NGAGE_AUDIO_RATE);
    (void)ng_hle_dispatch(NG_DISPATCH_OUT_WRITE, stream_handle,
                          (uint32_t)(uintptr_t)mix,
                          frames * 2u * sizeof(int16_t));
}
