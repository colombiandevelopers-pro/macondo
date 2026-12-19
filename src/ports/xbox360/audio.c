/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Xbox 360 xsdk audio output at 48 kHz (6-channel render-driver frame
 * layout, stereo front channels filled from the shared 8-voice mixer). GPL-2.0. */
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include <string.h>
#include "xsdk/audio.h"
#include "xsdk/kernel.h"
#include "xsdk/log.h"
#include "xsdk/thread.h"
#include "../common/console_backend.h"
#include "../common/audio.h"

#define X360_AUDIO_SAMPLES XSDK_AUDIO_FRAME_SAMPLES
#define X360_AUDIO_RATE XSDK_AUDIO_RATE_HZ
#define X360_AUDIO_STACK 0x10000u

static HANDLE audio_thread;
static bool audio_ready;

static uint32_t audio_feeder(void *context)
{
    int16_t stereo[X360_AUDIO_SAMPLES * 2u];
    (void)context;
    for (;;) {
        float *frame = NULL;
        const NTSTATUS status = xsdk_audio_next_frame(100u, &frame);
        if (status == STATUS_IO_TIMEOUT)
            continue;
        if (status != STATUS_SUCCESS)
            return 0;
        console_audio_mix(stereo, X360_AUDIO_SAMPLES, X360_AUDIO_RATE);
        volatile float *const out = frame;
        for (unsigned sample = 0; sample < X360_AUDIO_SAMPLES; ++sample) {
            out[0u * X360_AUDIO_SAMPLES + sample] =
                (float)stereo[sample * 2u] * (1.0f / 32768.0f);
            out[1u * X360_AUDIO_SAMPLES + sample] =
                (float)stereo[sample * 2u + 1u] * (1.0f / 32768.0f);
            out[2u * X360_AUDIO_SAMPLES + sample] = 0.0f;
            out[3u * X360_AUDIO_SAMPLES + sample] = 0.0f;
            out[4u * X360_AUDIO_SAMPLES + sample] = 0.0f;
            out[5u * X360_AUDIO_SAMPLES + sample] = 0.0f;
        }
        xsdk_audio_queue_frame();
    }
}

bool console_audio_platform_init(void)
{
    NTSTATUS status;
    if (audio_ready)
        return true;
    status = xsdk_audio_open(0);
    if (!NT_SUCCESS(status)) {
        xsdk_log_write("macondo: xsdk_audio_open failed: 0x%08X", (unsigned)status);
        return false;
    }
    audio_thread = 0;
    status = xsdk_thread_create(&audio_thread, X360_AUDIO_STACK, audio_feeder, NULL);
    if (!NT_SUCCESS(status) || !audio_thread) {
        xsdk_log_write("macondo: audio thread creation failed: 0x%08X", (unsigned)status);
        (void)xsdk_audio_close();
        audio_thread = 0;
        return false;
    }
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!audio_ready)
        return;
    (void)xsdk_audio_close();
    if (audio_thread) {
        const int64_t timeout = -50000000;
        (void)NtWaitForSingleObjectEx(audio_thread, USER_MODE, 0, &timeout);
        (void)NtClose(audio_thread);
        audio_thread = 0;
    }
    audio_ready = false;
}

void console_audio_platform_pump(void)
{
    /* The dedicated xsdk feeder thread mixes and queues each frame. */
}
