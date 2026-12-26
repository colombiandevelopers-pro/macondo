/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Acorn Archimedes tone driver through the RISC OS sound system
 * (Sound_Control on two WaveSynth channels: 1 = looping music, 2 = effects).
 * The .m8t scores keep their frequencies (AmigaTone tables shared with the
 * Amiga port); each note is converted to the nearest RISC OS (BBC) pitch
 * with the 256-entry table written by the builder (arc_pitch.h). GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"
#include "arc_pitch.h"

extern int arc_sound_enable(int state);
extern void arc_sound_configure(int channels);
extern void arc_sound_attach(int channel, int voice);
extern void arc_sound_control(int channel, int amplitude, int pitch, int duration);

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;

static int pitch_for_frequency(uint16_t frequency) {
    uint32_t f = (uint32_t)frequency * 16u;
    int lo = 0, hi = 255;
    while (lo < hi) {
        int mid = (lo + hi) >> 1;
        if (arc_pitch_freq16[mid] < f) lo = mid + 1; else hi = mid;
    }
    if (lo > 0 && (f - arc_pitch_freq16[lo - 1]) < (arc_pitch_freq16[lo] - f)) lo--;
    return lo;
}

static void silence(int channel) { arc_sound_control(channel, 0, 0, 1); }

static void start_note(int channel, const AmigaTone *tone, uint16_t pos, int amplitude) {
    uint16_t frequency = tone->freqs[pos];
    if (!frequency) { silence(channel); return; }
    arc_sound_control(channel, amplitude, pitch_for_frequency(frequency), 254);
}

static void stop_music_channel(void) { music_index = -1; music_handle = 0; silence(1); }
static void stop_sfx_channel(void) { sfx_index = -1; sfx_handle = 0; silence(2); }

bool console_audio_platform_init(void) {
    unsigned i;
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    arc_sound_enable(2);
    arc_sound_configure(2);
    arc_sound_attach(1, 1);
    arc_sound_attach(2, 1);
    for (i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    silence(1);
    silence(2);
    ready = false;
}

void console_audio_initialize(void) { ready = console_audio_platform_init(); }
void console_audio_shutdown(void) { console_audio_platform_shutdown(); }

static int find_asset(uint16_t id, uint8_t type) {
    unsigned i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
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
    const AmigaTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(1, tone, 0, -12);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(2, tone, 0, -13);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const AmigaTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else stop_music_channel();
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                start_note(1, tone, music_pos, -12);
            }
        }
    }
    if (sfx_index >= 0) {
        const AmigaTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) stop_sfx_channel();
            else {
                sfx_left = tone->frames[sfx_pos];
                start_note(2, tone, sfx_pos, -13);
            }
        }
    }
}

void console_audio_update(void) { console_audio_platform_pump(); }

bool hal_load_sound(uint16_t id, const char *path) { (void)path; return console_audio_load(id, ASSET_SOUND); }
bool hal_load_music(uint16_t id, const char *path) { (void)path; return console_audio_load(id, ASSET_MUSIC); }
void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }
void hal_stop_sound_effects(void) { stop_sfx_channel(); }
void hal_stop_music(void) { stop_music_channel(); }

void hal_unload_all_sounds(void) {
    unsigned i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND) console_audio_unload(console_tones[i].id, ASSET_SOUND);
}
void hal_unload_all_music(void) {
    unsigned i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC) console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}
void hal_stop_sound_handle(int16_t handle) { if (handle && sfx_handle == handle) stop_sfx_channel(); }
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_stop_music_handle(int16_t handle) { if (handle && music_handle == handle) stop_music_channel(); }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
