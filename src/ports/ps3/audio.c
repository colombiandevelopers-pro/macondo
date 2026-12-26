/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PlayStation 3 CellAudio 48 kHz stereo PCM output. GPL-2.0.
 * The common 8-voice mixer renders 256-frame stereo blocks into the CellAudio
 * port ring; the live read index tells which slots are free to refill. */
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <ppu-types.h>
#include <audio/audio.h>
#include "../common/console_backend.h"
#include "../common/audio.h"

#define PS3_AUDIO_RATE 48000u
#define PS3_AUDIO_BLOCKS 32u

static bool audio_ready;
static u32 audio_port;
static audioPortConfig port_config;
static u32 write_block;
static int16_t temp[2][AUDIO_BLOCK_SAMPLES * 2];

static u32 current_read_block(void)
{
    u64 address = (u64)port_config.readIndex;
    if (!address)
        return 0;
    return (u32)(*(volatile u64 *)(uintptr_t)address) % PS3_AUDIO_BLOCKS;
}

static void fill_block(u32 block)
{
    f32 *dst;
    unsigned frames = AUDIO_BLOCK_SAMPLES;
    u64 channels = port_config.channelCount;
    unsigned frame, ch;
    console_audio_mix(temp[block & 1u], frames, PS3_AUDIO_RATE);
    dst = (f32 *)(uintptr_t)(u64)port_config.audioDataStart +
          (u64)channels * AUDIO_BLOCK_SAMPLES * block;
    for (frame = 0; frame < frames; ++frame) {
        for (ch = 0; ch < channels && ch < 2u; ++ch) {
            dst[frame * (unsigned)channels + ch] =
                (f32)temp[block & 1u][frame * 2u + ch] / 32768.0f;
        }
        for (; ch < (unsigned)channels; ++ch)
            dst[frame * (unsigned)channels + ch] = 0.0f;
    }
}

bool console_audio_platform_init(void)
{
    audioPortParam params;
    u32 read_block;
    unsigned i;
    if (audio_ready)
        return true;
    if (audioInit() != 0)
        return false;
    memset(&params, 0, sizeof(params));
    params.numChannels = AUDIO_PORT_2CH;
    params.numBlocks = AUDIO_BLOCK_32;
    params.attr = AUDIO_PORT_INITLEVEL;
    params.level = 1.0f;
    if (audioPortOpen(&params, &audio_port) != 0) {
        audioQuit();
        return false;
    }
    memset(&port_config, 0, sizeof(port_config));
    if (audioGetPortConfig(audio_port, &port_config) != 0 || !port_config.audioDataStart) {
        audioPortClose(audio_port);
        audioQuit();
        return false;
    }
    read_block = current_read_block();
    write_block = (read_block + 1u) % PS3_AUDIO_BLOCKS;
    for (i = 0; i + 1u < PS3_AUDIO_BLOCKS; ++i) {
        fill_block(write_block);
        write_block = (write_block + 1u) % PS3_AUDIO_BLOCKS;
    }
    if (audioPortStart(audio_port) != 0) {
        audioPortClose(audio_port);
        audioQuit();
        return false;
    }
    audio_ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!audio_ready)
        return;
    audioPortStop(audio_port);
    audioPortClose(audio_port);
    audioQuit();
    audio_ready = false;
}

void console_audio_platform_pump(void)
{
    unsigned guard;
    u32 read_block;
    if (!audio_ready)
        return;
    read_block = current_read_block();
    for (guard = 0; guard < PS3_AUDIO_BLOCKS && write_block != read_block; ++guard) {
        fill_block(write_block);
        write_block = (write_block + 1u) % PS3_AUDIO_BLOCKS;
    }
}
