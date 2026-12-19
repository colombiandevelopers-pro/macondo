/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation Vita SceAudioOut 48 kHz stereo PCM output. GPL-2.0.
 * A dedicated VITA audio thread mixes 512-frame stereo blocks from the shared
 * eight-voice mixer and submits them to the main audio port; the blocking
 * SceAudioOutOutput call paces the thread at real hardware rate. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <psp2/audioout.h>
#include <psp2/kernel/threadmgr.h>
#include "../common/console_backend.h"
#include "../common/audio.h"

#define VITA_AUDIO_RATE 48000u
#define VITA_AUDIO_SAMPLES 512u
#define VITA_AUDIO_STACK 0x4000u

static SceUID audio_port = -1;
static SceUID audio_thread = -1;
static volatile bool audio_running;
static int16_t mix_buffer[VITA_AUDIO_SAMPLES * 2u];

static int vita_audio_entry(SceSize args, void *argp)
{
    (void)args;
    (void)argp;
    while (audio_running) {
        console_audio_mix(mix_buffer, VITA_AUDIO_SAMPLES, VITA_AUDIO_RATE);
        if (sceAudioOutOutput((int)audio_port, mix_buffer) < 0)
            break;
    }
    return 0;
}

bool console_audio_platform_init(void)
{
    int vol[2];
    if (audio_port >= 0 && audio_thread >= 0)
        return true;
    audio_port = sceAudioOutOpenPort(SCE_AUDIO_OUT_PORT_TYPE_MAIN,
                                     VITA_AUDIO_SAMPLES, VITA_AUDIO_RATE,
                                     SCE_AUDIO_OUT_MODE_STEREO);
    if (audio_port < 0) {
        audio_port = -1;
        return false;
    }
    vol[0] = SCE_AUDIO_OUT_MAX_VOL;
    vol[1] = SCE_AUDIO_OUT_MAX_VOL;
    (void)sceAudioOutSetVolume((int)audio_port,
                               SCE_AUDIO_VOLUME_FLAG_L_CH | SCE_AUDIO_VOLUME_FLAG_R_CH,
                               vol);
    memset(mix_buffer, 0, sizeof(mix_buffer));
    audio_running = true;
    audio_thread = sceKernelCreateThread("macondo_audio", vita_audio_entry,
                                         0x10000100, VITA_AUDIO_STACK, 0, 0, NULL);
    if (audio_thread < 0) {
        audio_running = false;
        sceAudioOutReleasePort((int)audio_port);
        audio_port = -1;
        audio_thread = -1;
        return false;
    }
    if (sceKernelStartThread(audio_thread, 0, NULL) < 0) {
        audio_running = false;
        sceKernelDeleteThread(audio_thread);
        sceAudioOutReleasePort((int)audio_port);
        audio_port = -1;
        audio_thread = -1;
        return false;
    }
    return true;
}

void console_audio_platform_shutdown(void)
{
    audio_running = false;
    if (audio_thread >= 0) {
        sceKernelWaitThreadEnd(audio_thread, NULL, NULL);
        sceKernelDeleteThread(audio_thread);
        audio_thread = -1;
    }
    if (audio_port >= 0) {
        sceAudioOutReleasePort((int)audio_port);
        audio_port = -1;
    }
}

void console_audio_platform_pump(void)
{
    /* The dedicated audio thread paces and submits the blocks. */
}
