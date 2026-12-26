/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Eight-voice mono PCM mixer with stereo output. GPL-2.0. */
#include "audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "video.h"
#endif
#define VOICES 8
typedef struct {
    const ConsolePcm* volatile sample;
    volatile uint32_t position, fraction;
    volatile int16_t handle;
    volatile bool active, paused;
} Voice;
static Voice voices[VOICES];
static uint8_t loaded[CONSOLE_PCM_COUNT+1];
static uint16_t generation;
static bool ready;
static int find(uint16_t id, uint8_t type) {
    for (unsigned i = 0; i != CONSOLE_PCM_COUNT; i++)
        if (console_pcm[i].id == id && console_pcm[i].type == type) return (int)i;
    return -1;
}
void console_audio_initialize(void) {
    for (unsigned i = 0; i < VOICES; i++) voices[i].active = false;
    for (unsigned i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    generation = 0;
#if MACONDO_TARGET_PORT == 7 || defined(MACONDO_DISC_EXTERNAL_ASSETS)
#ifdef MACONDO_NATIVE_NGAGE
    if (!console_disc_audio_init()) {
        ready = false;
        return;
    }
#else
    if (!console_disc_audio_init()) {
        fprintf(stderr, "Cannot load external AUDIO.BIN\n");
        exit(1);
    }
#endif
#endif
#ifdef MACONDO_CONSOLE_PCM
    ready = console_audio_platform_init();
#else
    ready = false;
#endif
}
void console_audio_shutdown(void) {
    for (unsigned i = 0; i < VOICES; i++) voices[i].active = false;
#ifdef MACONDO_CONSOLE_PCM
    if (ready) console_audio_platform_shutdown();
#endif
    ready = false;
#if MACONDO_TARGET_PORT == 7 || defined(MACONDO_DISC_EXTERNAL_ASSETS)
#ifdef MACONDO_NATIVE_NGAGE
    console_disc_audio = NULL;
#else
    free(console_disc_audio);
    console_disc_audio = NULL;
#endif
#endif
}
void console_audio_update(void) {
#ifdef MACONDO_CONSOLE_PCM
    if (ready) console_audio_platform_pump();
#endif
}
bool console_audio_load(uint16_t id, uint8_t type) {
    int index = find(id, type);
    if (!ready || index < 0) return false;
    loaded[index] = 1;
    return true;
}
void console_audio_unload(uint16_t id, uint8_t type) {
    int index = find(id, type);
    if (index < 0) return;
    loaded[index] = 0;
    for (unsigned i = 0; i < VOICES; i++)
        if (voices[i].active && voices[i].sample == &console_pcm[index]) voices[i].active = false;
}
static int16_t play(uint16_t id, uint8_t type) {
    int index = find(id, type), free_slot = -1;
    if (!ready || index < 0 || !loaded[index]) return -1;
    for (unsigned i = 0; i < VOICES; i++) {
        if (voices[i].active && (voices[i].sample == &console_pcm[index] ||
            (type == ASSET_MUSIC && voices[i].sample->type == ASSET_MUSIC))) voices[i].active = false;
        if (!voices[i].active && free_slot < 0) free_slot = (int)i;
    }
    if (free_slot < 0) return -1;
    Voice* voice = &voices[free_slot];
    generation = generation >= 32767 ? 1 : generation+1;
    voice->handle = generation;
    voice->sample = &console_pcm[index];
    voice->position = voice->fraction = 0;
    voice->paused = false; voice->active = true;
    return voice->handle;
}
void console_audio_mix(int16_t* stereo, unsigned frames, unsigned rate) {
    uint32_t steps[VOICES];
    uint32_t positions[VOICES], fractions[VOICES], counts[VOICES];
    const int16_t* pcm[VOICES];
    bool loop[VOICES];
    Voice* active[VOICES];
    unsigned count = 0;
    /* Snapshot volatile voice fields once per mixing block so the inner loop
       runs in registers without per-sample volatile reloads or divisions. */
    if (rate) for (unsigned i = 0; i < VOICES; i++) if (voices[i].active && !voices[i].paused) {
        const ConsolePcm* sample = voices[i].sample;
        if (!sample || !sample->count) continue;
        active[count] = &voices[i];
        positions[count] = voices[i].position;
        fractions[count] = voices[i].fraction;
        counts[count] = sample->count;
        pcm[count] = sample->samples;
        loop[count] = (sample->type == ASSET_MUSIC);
        steps[count] = (sample->rate << 16) / rate;
        count++;
    }
    if (!count) {
        for (unsigned frame = 0; frame < frames * 2; frame++) stereo[frame] = 0;
#ifdef MACONDO_HAS_VIDEO
        macondo_video_audio_mix(stereo, frames, rate);
#endif
        return;
    }
    for (unsigned frame = 0; frame < frames; frame++) {
        int32_t mixed = 0;
        for (unsigned i = 0; i < count; i++) {
            uint32_t pos = positions[i];
            if (pos >= counts[i]) {
                if (!loop[i]) continue;
                while (pos >= counts[i]) pos -= counts[i];
            }
            mixed += pcm[i][pos] >> 1;
            uint32_t frac = fractions[i] + steps[i];
            positions[i] = pos + (frac >> 16);
            fractions[i] = frac & 65535u;
        }
        if (mixed > 32767) mixed = 32767;
        if (mixed < -32768) mixed = -32768;
        stereo[frame * 2] = stereo[frame * 2 + 1] = (int16_t)mixed;
    }
#ifdef MACONDO_HAS_VIDEO
    macondo_video_audio_mix(stereo, frames, rate);
#endif
    for (unsigned i = 0; i < count; i++) {
        if (!loop[i] && positions[i] >= counts[i]) {
            active[i]->active = false;
        } else {
            active[i]->position = positions[i];
            active[i]->fraction = fractions[i];
        }
    }
}
static void stop_type(uint8_t type) {
    for (unsigned i = 0; i < VOICES; i++) if (voices[i].active && voices[i].sample->type == type) voices[i].active = false;
}
static void control(int16_t handle, uint8_t type, bool pause) {
    if (handle <= 0) return;
    for (unsigned i = 0; i < VOICES; i++) {
        Voice* v = &voices[i];
        if (v->active && v->handle == handle && v->sample->type == type) {
            if (pause) v->paused = !v->paused;
            else v->active = false;
            return;
        }
    }
}
bool hal_load_sound(uint16_t id, const char* path) { (void)path; return console_audio_load(id, ASSET_SOUND); }
bool hal_load_music(uint16_t id, const char* path) { (void)path; return console_audio_load(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play(id, ASSET_MUSIC); }
void hal_play_sound(uint16_t id) { (void)play(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play(id, ASSET_MUSIC); }
void hal_stop_sound_effects(void) { stop_type(ASSET_SOUND); }
void hal_stop_music(void) { stop_type(ASSET_MUSIC); }
void hal_unload_all_sounds(void) {
    for (unsigned i = 0; i != CONSOLE_PCM_COUNT; i++) if (console_pcm[i].type == ASSET_SOUND) console_audio_unload(console_pcm[i].id, ASSET_SOUND);
}
void hal_unload_all_music(void) {
    for (unsigned i = 0; i != CONSOLE_PCM_COUNT; i++) if (console_pcm[i].type == ASSET_MUSIC) console_audio_unload(console_pcm[i].id, ASSET_MUSIC);
}
void hal_stop_sound_handle(int16_t h) { control(h, ASSET_SOUND, false); }
void hal_pause_sound_handle(int16_t h) { control(h, ASSET_SOUND, true); }
void hal_stop_music_handle(int16_t h) { control(h, ASSET_MUSIC, false); }
void hal_pause_music_handle(int16_t h) { control(h, ASSET_MUSIC, true); }
