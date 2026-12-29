/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Virtual Boy VSU tone driver. GPL-2.0.
 * The build converts each declared tone score (.m8t) into frequency values;
 * channel 1 plays looping music and channel 2 plays one-shot SFX.  The VSU
 * has 6-bit unsigned 32-sample waveforms; a square waveform is loaded into
 * waveform RAM 1 and shared by both channels. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define VSU_WAVE1 ((volatile uint8_t *)0x01000000u)
#define VSU_REGS  ((volatile uint8_t *)0x01000400u)
#define VSU_SSTOP (*(volatile uint8_t *)0x01000580u)

#define VSU_INT  0x00u
#define VSU_LRV  0x04u
#define VSU_FQL  0x08u
#define VSU_FQH  0x0Cu
#define VSU_EV0  0x10u
#define VSU_EV1  0x14u
#define VSU_RAM  0x18u

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static int16_t vsu_pan; /* -100 (left) .. 0 (center) .. +100 (right) */

static uint8_t vsu_apply_pan(uint8_t base_lvl) {
    int l = base_lvl, r = base_lvl;
    if (vsu_pan < 0) {
        int p = -vsu_pan;
        if (p > 100) p = 100;
        r = (base_lvl * (100 - p)) / 100;
    } else if (vsu_pan > 0) {
        int p = vsu_pan;
        if (p > 100) p = 100;
        l = (base_lvl * (100 - p)) / 100;
    }
    return (uint8_t)(((l & 0x0Fu) << 4) | (r & 0x0Fu));
}

static void vsu_write(unsigned channel, unsigned offset, uint8_t value) {
    VSU_REGS[channel * 0x40u + offset] = value;
}

static void load_waveform(void) {
    /* Wave RAM is sampled at word boundaries and accepts 8-bit stores only.
     * Samples are 6-bit unsigned values. */
    for (unsigned i = 0; i < 32u; i++) {
        uint8_t sample = (i < 16u) ? 63u : 0u;
        VSU_WAVE1[i * 4u] = sample;
    }
}

static void silence_channel(unsigned channel) {
    vsu_write(channel, VSU_INT, 0);
}

static void start_note(unsigned channel, const VbTone *tone, uint16_t pos, uint8_t level) {
    uint16_t hz = tone->freqs[pos];
    if (!hz) {
        silence_channel(channel);
        return;
    }
    /* Channels 1-5 use a 5 MHz base clock.  A 32-sample waveform at sample
     * rate 5 MHz / (2048 - fq) produces hz = 5 MHz / (32 * (2048 - fq)). */
    uint32_t denom = 32u * (uint32_t)hz;
    uint32_t delay = (5000000u + denom / 2u) / denom;
    uint16_t fq;
    if (delay >= 2047u) fq = 1u;
    else fq = (uint16_t)(2048u - delay);
    if (!fq) fq = 1u;
    if (fq > 2047u) fq = 2047u;
    vsu_write(channel, VSU_FQL, (uint8_t)(fq & 0xFFu));
    vsu_write(channel, VSU_FQH, (uint8_t)((fq >> 8) & 0x07u));
    vsu_write(channel, VSU_LRV, vsu_apply_pan(level));
    vsu_write(channel, VSU_EV0, 0xF0u); /* envelope value 15, no modulation */
    vsu_write(channel, VSU_EV1, 0);
    vsu_write(channel, VSU_RAM, 0);     /* waveform RAM 1 */
    vsu_write(channel, VSU_INT, 0x80u); /* enable, no auto-off */
}

static void stop_music_channel(void) {
    music_index = -1;
    music_handle = 0;
    silence_channel(0);
}

static void stop_sfx_channel(void) {
    sfx_index = -1;
    sfx_handle = 0;
    silence_channel(1);
}

bool console_audio_platform_init(void) {
    if (ready) return true;
    VSU_SSTOP = 1;
    silence_channel(0);
    silence_channel(1);
    load_waveform();
    for (unsigned channel = 0; channel < 2u; channel++) {
        vsu_write(channel, VSU_LRV, 0);
        vsu_write(channel, VSU_FQL, 1);
        vsu_write(channel, VSU_FQH, 0);
        vsu_write(channel, VSU_EV0, 0xF0u);
        vsu_write(channel, VSU_EV1, 0);
        vsu_write(channel, VSU_RAM, 0);
        vsu_write(channel, VSU_INT, 0);
    }
    for (unsigned i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    silence_channel(0);
    silence_channel(1);
    ready = false;
}

void console_audio_initialize(void) {
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    console_audio_platform_shutdown();
}

static int find_asset(uint16_t id, uint8_t type) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].id == id && console_tones[i].type == type) return (int)i;
    return -1;
}

bool console_audio_load(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (index < 0) return false;
    loaded[index] = 1;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (index < 0) return;
    loaded[index] = 0;
    if (music_index == index) stop_music_channel();
    if (sfx_index == index) stop_sfx_channel();
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (!ready || index < 0) return -1;
    const VbTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(0, tone, 0, 0x0Au);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(1, tone, 0, 0x0Cu);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const VbTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { stop_music_channel(); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                start_note(0, tone, music_pos, 0x0Au);
            }
        }
    }
    if (sfx_index >= 0) {
        const VbTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                stop_sfx_channel();
            } else {
                sfx_left = tone->frames[sfx_pos];
                start_note(1, tone, sfx_pos, 0x0Cu);
            }
        }
    }
}

void console_audio_update(void) {
    console_audio_platform_pump();
}

bool hal_load_sound(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_SOUND);
}

bool hal_load_music(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_MUSIC);
}

void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }

void hal_stop_sound_effects(void) { stop_sfx_channel(); }
void hal_stop_music(void) { stop_music_channel(); }

void hal_unload_all_sounds(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) stop_sfx_channel();
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) stop_music_channel();
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }

void console_audio_set_pan(int16_t handle, int16_t pan) {
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    vsu_pan = pan;
    if (!ready) return;
    if ((!handle || handle == music_handle) && music_index >= 0)
        vsu_write(0, VSU_LRV, vsu_apply_pan(0x0Au));
    if ((!handle || handle == sfx_handle) && sfx_index >= 0)
        vsu_write(1, VSU_LRV, vsu_apply_pan(0x0Cu));
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }
