/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PC-8801 YM2203 SSG tone driver. GPL-2.0.
 * The build converts each declared tone score (.m8t) to 12-bit SSG tone
 * periods; channel A plays looping music and channel B plays one-shot SFX. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

__sfr __at 0x44 FM_ADDR;
__sfr __at 0x45 FM_DATA;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
__sfr __at 0x5F PC88_AUDIO_MAINRAM;
#endif

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;

static void ym_write(uint8_t reg, uint8_t value) {
    uint8_t timeout = 200;
    while ((FM_ADDR & 0x80u) && --timeout) { }
    FM_ADDR = reg;
    FM_DATA = value;
}

static void set_period(unsigned channel, uint16_t period) {
    unsigned reg = channel * 2;
    ym_write((uint8_t)reg, (uint8_t)(period & 0xFFu));
    ym_write((uint8_t)(reg + 1), (uint8_t)((period >> 8) & 0x0Fu));
}

static void set_volume(unsigned channel, uint8_t volume) {
    ym_write((uint8_t)(8u + channel), (uint8_t)(volume & 0x0Fu));
}

static void silence_channel(unsigned channel) {
    set_volume(channel, 0);
}

static void start_note(unsigned channel, const AtariTone *tone, uint16_t pos, uint8_t volume) {
    uint16_t period = tone->periods[pos];
    set_period(channel, period);
    set_volume(channel, period ? volume : 0);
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
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    PC88_AUDIO_MAINRAM = 0;
    if (!console_disc_tones_init()) return false;
#endif
    /* Mixer: enable tone A/B, disable tone C and all noise channels. */
    ym_write(7, 0x3C);
    ym_write(6, 0x00);
    set_period(0, 1);
    set_period(1, 1);
    set_period(2, 1);
    silence_channel(0);
    silence_channel(1);
    silence_channel(2);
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
    silence_channel(2);
    ym_write(7, 0x3F);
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
    const AtariTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(0, tone, 0, 15);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(1, tone, 0, 13);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const AtariTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { stop_music_channel(); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                start_note(0, tone, music_pos, 15);
            }
        }
    }
    if (sfx_index >= 0) {
        const AtariTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                stop_sfx_channel();
            } else {
                sfx_left = tone->frames[sfx_pos];
                start_note(1, tone, sfx_pos, 13);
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
