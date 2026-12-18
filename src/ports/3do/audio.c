/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native 3DO AudioFolio tone driver. GPL-2.0.
 * The build converts each declared .m8t score to frequencies. Two square.dsp
 * synthesis oscillators (music and SFX) are mixed by mixer2x2.dsp to the DAC;
 * TweakKnob sets the 16.16 Hz frequency and amplitude of each square wave. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#include "audio.h"
#include "types.h"
#include "tags.h"

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static Item mixer_ins = -1;
static Item music_ins = -1, sfx_ins = -1;
static Item music_freq = -1, music_amp = -1;
static Item sfx_freq = -1, sfx_amp = -1;

static void osc_write(Item freq_knob, Item amp_knob, uint16_t hz, uint8_t volume) {
    if (!ready) return;
    if (!hz || !volume) {
        if (amp_knob >= 0) TweakKnob(amp_knob, 0);
        return;
    }
    if (freq_knob >= 0) TweakKnob(freq_knob, (int32)((uint32_t)hz << 16));
    if (amp_knob >= 0) TweakKnob(amp_knob, (int32)((uint32_t)volume << 8));
}

bool console_audio_platform_init(void) {
    int i;
    if (ready) return true;
    if (OpenAudioFolio() < 0) return false;
    mixer_ins = LoadInstrument("mixer2x2.dsp", 0, 100);
    music_ins = LoadInstrument("square.dsp", 0, 100);
    sfx_ins = LoadInstrument("square.dsp", 0, 100);
    if (mixer_ins < 0 || music_ins < 0 || sfx_ins < 0) goto fail;
    music_freq = GrabKnob(music_ins, "Frequency");
    music_amp = GrabKnob(music_ins, "Amplitude");
    sfx_freq = GrabKnob(sfx_ins, "Frequency");
    sfx_amp = GrabKnob(sfx_ins, "Amplitude");
    if (music_freq < 0 || music_amp < 0 || sfx_freq < 0 || sfx_amp < 0) goto fail;
    {
        Item g0l = GrabKnob(mixer_ins, "LeftGain0");
        Item g0r = GrabKnob(mixer_ins, "RightGain0");
        Item g1l = GrabKnob(mixer_ins, "LeftGain1");
        Item g1r = GrabKnob(mixer_ins, "RightGain1");
        if (g0l >= 0) TweakKnob(g0l, 0x4000);
        if (g0r >= 0) TweakKnob(g0r, 0x4000);
        if (g1l >= 0) TweakKnob(g1l, 0x5000);
        if (g1r >= 0) TweakKnob(g1r, 0x5000);
    }
    if (ConnectInstruments(music_ins, "Output", mixer_ins, "Input0") < 0) goto fail;
    if (ConnectInstruments(sfx_ins, "Output", mixer_ins, "Input1") < 0) goto fail;
    TweakKnob(music_amp, 0);
    TweakKnob(sfx_amp, 0);
    StartInstrument(mixer_ins, NULL);
    StartInstrument(music_ins, NULL);
    StartInstrument(sfx_ins, NULL);
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
fail:
    if (mixer_ins >= 0) UnloadInstrument(mixer_ins);
    if (music_ins >= 0) UnloadInstrument(music_ins);
    if (sfx_ins >= 0) UnloadInstrument(sfx_ins);
    mixer_ins = music_ins = sfx_ins = -1;
    CloseAudioFolio();
    return false;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    osc_write(music_freq, music_amp, 0, 0);
    osc_write(sfx_freq, sfx_amp, 0, 0);
    StopInstrument(music_ins, NULL);
    StopInstrument(sfx_ins, NULL);
    StopInstrument(mixer_ins, NULL);
    ready = false;
}

void console_audio_initialize(void) {
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    console_audio_platform_shutdown();
}

static int find_asset(uint16_t id, uint8_t type) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].id == id && console_tones[i].type == type) return i;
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
    if (music_index == index) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    const Maco3doTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        osc_write(music_freq, music_amp, tone->freqs[0], 48);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    osc_write(sfx_freq, sfx_amp, tone->freqs[0], 64);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const Maco3doTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; osc_write(music_freq, music_amp, 0, 0); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                osc_write(music_freq, music_amp, tone->freqs[music_pos], 48);
            }
        }
    }
    if (sfx_index >= 0) {
        const Maco3doTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0;
                osc_write(sfx_freq, sfx_amp, 0, 0);
            } else {
                sfx_left = tone->frames[sfx_pos];
                osc_write(sfx_freq, sfx_amp, tone->freqs[sfx_pos], 64);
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

void hal_stop_sound_effects(void) {
    if (sfx_index >= 0) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

void hal_stop_music(void) {
    if (music_index >= 0) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
}

void hal_unload_all_sounds(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
