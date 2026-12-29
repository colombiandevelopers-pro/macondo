/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Amiga Paula tone driver. GPL-2.0.
 * The build converts each declared tone score (.m8t) to frequencies; each
 * note is played by looping a 16-byte square wave through Paula DMA channel
 * 0 (music) or 1 (SFX). Period = 3546895 / (16 * frequency) on PAL. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define AUD0 ((volatile uint16_t *)0x00DFF0A0u)
#define AUD1 ((volatile uint16_t *)0x00DFF0B0u)
#define DMACON (*(volatile uint16_t *)0x00DFF096u)

/* One 16-sample cycle: eight +96 samples followed by eight -96 samples. */
static const int8_t square_wave[16] __attribute__((aligned(4))) = {
    96, 96, 96, 96, 96, 96, 96, 96,
    -96, -96, -96, -96, -96, -96, -96, -96
};

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static int16_t paula_pan; /* -100 (left/AUD0) .. 0 (center) .. +100 (right/AUD1) */

static uint8_t paula_vol_left(uint8_t base) {
    if (paula_pan <= 0) return base;
    int p = paula_pan > 100 ? 100 : paula_pan;
    return (uint8_t)((base * (100 - p)) / 100);
}
static uint8_t paula_vol_right(uint8_t base) {
    if (paula_pan >= 0) return base;
    int p = -paula_pan > 100 ? 100 : -paula_pan;
    return (uint8_t)((base * (100 - p)) / 100);
}

static void channel_init(volatile uint16_t *aud) {
    uint32_t address = (uint32_t)(uintptr_t)square_wave;
    aud[0] = (uint16_t)(address >> 16);       /* AUDxLCH */
    aud[1] = (uint16_t)(address & 0xFFFEu);   /* AUDxLCL */
    aud[2] = 8;                               /* AUDxLEN: 8 words = 16 bytes */
    aud[3] = 428;                             /* AUDxPER */
    aud[4] = 0;                               /* AUDxVOL */
}

static void set_volume(volatile uint16_t *aud, uint8_t volume) {
    aud[4] = volume > 64u ? 64u : volume;
}

static void silence_channel(volatile uint16_t *aud) {
    aud[4] = 0;
}

static uint16_t period_for_frequency(uint16_t frequency) {
    uint32_t period = (3546895UL + 8UL * frequency) / (16UL * frequency);
    if (period < 124u) period = 124u;
    if (period > 65535u) period = 65535u;
    return (uint16_t)period;
}

static void start_note(volatile uint16_t *aud, const AmigaTone *tone, uint16_t pos, uint8_t volume) {
    uint16_t frequency = tone->freqs[pos];
    if (!frequency) {
        silence_channel(aud);
        return;
    }
    aud[3] = period_for_frequency(frequency);
    set_volume(aud, volume);
}

bool console_audio_platform_init(void) {
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    channel_init(AUD0);
    channel_init(AUD1);
    /* Add audio channel 0 and 1 DMA without touching video bits. */
    DMACON = 0x8003u;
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
    silence_channel(AUD0);
    silence_channel(AUD1);
    DMACON = 0x0003u; /* clear AUD0EN and AUD1EN */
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
    if (music_index == index) {
        music_index = -1; music_handle = 0; silence_channel(AUD0);
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; silence_channel(AUD1);
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (!ready || index < 0) return -1;
    const AmigaTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(AUD0, tone, 0, paula_vol_left(40));
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(AUD1, tone, 0, paula_vol_right(36));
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
                else { music_index = -1; music_handle = 0; silence_channel(AUD0); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                start_note(AUD0, tone, music_pos, paula_vol_left(40));
            }
        }
    }
    if (sfx_index >= 0) {
        const AmigaTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; silence_channel(AUD1);
            } else {
                sfx_left = tone->frames[sfx_pos];
                start_note(AUD1, tone, sfx_pos, paula_vol_right(36));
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
    if (sfx_index >= 0) { sfx_index = -1; sfx_handle = 0; silence_channel(AUD1); }
}
void hal_stop_music(void) {
    if (music_index >= 0) { music_index = -1; music_handle = 0; silence_channel(AUD0); }
}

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
    if (handle && sfx_handle == handle) {
        sfx_index = -1; sfx_handle = 0; silence_channel(AUD1);
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; silence_channel(AUD0);
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }

void console_audio_set_pan(int16_t handle, int16_t pan) {
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    paula_pan = pan;
    if (!ready) return;
    if ((!handle || handle == music_handle) && music_index >= 0)
        set_volume(AUD0, paula_vol_left(40));
    if ((!handle || handle == sfx_handle) && sfx_index >= 0)
        set_volume(AUD1, paula_vol_right(36));
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }
