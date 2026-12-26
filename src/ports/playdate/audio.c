/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Playdate square-wave tone driver. GPL-2.0.
 * The build converts each declared .m8t score to frequency/frame tables
 * (PdTone). A Playdate AudioSource callback mixes the active music and SFX
 * square waves at the device sample rate (44100 Hz). */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"
#include "pd_platform.h"

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static SoundSource *tone_source;

static volatile uint16_t music_hz, sfx_hz;
static uint32_t music_phase, sfx_phase;

static int playdate_audio_callback(void *context, int16_t *left,
                                   int16_t *right, int len) {
    int i;
    uint32_t mhalf = 0, shalf = 0;
    uint32_t mmax = 0, smax = 0;
    uint16_t mh = music_hz;
    uint16_t sh = sfx_hz;
    (void)context;
    if (mh) {
        mhalf = 22050u / (uint32_t)mh;
        if (!mhalf) mhalf = 1u;
        mmax = mhalf * 2u;
    }
    if (sh) {
        shalf = 22050u / (uint32_t)sh;
        if (!shalf) shalf = 1u;
        smax = shalf * 2u;
    }
    for (i = 0; i < len; i++) {
        int v = 0;
        if (mh) {
            v += (music_phase < mhalf) ? 4000 : -4000;
            music_phase++;
            if (music_phase >= mmax) music_phase = 0;
        }
        if (sh) {
            v += (sfx_phase < shalf) ? 6000 : -6000;
            sfx_phase++;
            if (sfx_phase >= smax) sfx_phase = 0;
        }
        if (v > 32767) v = 32767;
        if (v < -32768) v = -32768;
        if (left) left[i] = (int16_t)v;
        if (right) right[i] = (int16_t)v;
    }
    return 1;
}

bool console_audio_platform_init(void) {
    int i;
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    tone_source = NULL;
    music_hz = sfx_hz = 0;
    music_phase = sfx_phase = 0;
    if (!maco_pd || !maco_pd->sound || !maco_pd->sound->addSource) return false;
    tone_source = maco_pd->sound->addSource(playdate_audio_callback, NULL, 1);
    if (!tone_source) return false;
    if (maco_pd->sound->source && maco_pd->sound->source->setVolume)
        maco_pd->sound->source->setVolume(tone_source, 0.5f, 0.5f);
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    music_hz = sfx_hz = 0;
    if (maco_pd && maco_pd->sound && maco_pd->sound->removeSource && tone_source)
        maco_pd->sound->removeSource(tone_source);
    tone_source = NULL;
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
        music_index = -1; music_handle = 0; music_hz = 0;
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0;
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    const PdTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        music_hz = tone->freqs[0];
        music_phase = 0;
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    sfx_hz = tone->freqs[0];
    sfx_phase = 0;
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const PdTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; music_hz = 0; }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                music_hz = tone->freqs[music_pos];
            }
        }
    }
    if (sfx_index >= 0) {
        const PdTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; sfx_hz = 0;
            } else {
                sfx_left = tone->frames[sfx_pos];
                sfx_hz = tone->freqs[sfx_pos];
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
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0;
    }
}

void hal_stop_music(void) {
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_hz = 0;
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
        sfx_index = -1; sfx_handle = 0; sfx_hz = 0;
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_hz = 0;
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
