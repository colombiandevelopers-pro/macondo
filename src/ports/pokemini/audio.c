/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Pokemon Mini single-channel PWM tone driver. GPL-2.0.
 *
 * Timer 3 / PTM_C runs in 16-bit mode from the 4 MHz OSC3 source with
 * prescaler 2 (125 kHz). Each musical note programs the 16-bit preset
 * (period) and pivot (50% duty compare point) registers computed by
 * tools/make_console_audio.py from the .m8t asset scores. Volume is muted when
 * no music or SFX note is active; SFX takes priority over looping music. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"
#include "registers.h"

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool music_on, sfx_on;
static uint16_t last_preset, last_pivot;
static uint8_t last_volume;

static void write_note(uint16_t preset, uint16_t pivot)
{
    if (preset == 0u) {
        if (last_volume != 0u) {
            PM_AUD_VOL = 0u;
            last_volume = 0u;
        }
        return;
    }
    if (preset != last_preset) {
        PM_TMR3_PRE_L = (uint8_t)(preset & 0xFFu);
        PM_TMR3_PRE_H = (uint8_t)(preset >> 8);
        last_preset = preset;
    }
    if (pivot != last_pivot) {
        PM_TMR3_PVT_L = (uint8_t)(pivot & 0xFFu);
        PM_TMR3_PVT_H = (uint8_t)(pivot >> 8);
        last_pivot = pivot;
    }
    if (last_volume != 3u) {
        PM_AUD_VOL = 3u;
        last_volume = 3u;
    }
}

static void update_tone(void)
{
    uint16_t preset = 0u, pivot = 0u;
    if (sfx_index >= 0 && sfx_on) {
        preset = console_tones[sfx_index].presets[sfx_pos];
        pivot = console_tones[sfx_index].pivots[sfx_pos];
    } else if (music_index >= 0 && music_on) {
        preset = console_tones[music_index].presets[music_pos];
        pivot = console_tones[music_index].pivots[music_pos];
    }
    write_note(preset, pivot);
}

static void start_music_note(void)
{
    const PokeTone *tone;
    if (music_index < 0) { music_on = false; update_tone(); return; }
    tone = &console_tones[music_index];
    music_on = true;
    music_left = tone->frames[music_pos];
    update_tone();
}

static void start_sfx_note(void)
{
    const PokeTone *tone;
    if (sfx_index < 0) { sfx_on = false; update_tone(); return; }
    tone = &console_tones[sfx_index];
    sfx_on = true;
    sfx_left = tone->frames[sfx_pos];
    update_tone();
}

bool console_audio_platform_init(void)
{
    uint16_t i;
    if (ready) return true;
    PM_TMR1_OSC |= 0x20u;              /* enable 4 MHz OSC3 for timer group 3 */
    PM_TMR3_OSC &= (uint8_t)~0x01u;    /* PTM_C clock source = OSC3 */
    PM_TMR3_SCALE = 0x0Au;             /* PRPRT4=1, PST4=2 -> 4 MHz/32 = 125 kHz */
    PM_TMR3_CTRL_H = 0x00u;
    PM_TMR3_CTRL_L = 0x86u;            /* 16-bit mode, run, reset from preset */
    PM_TMR3_PRE_L = 0xFFu;
    PM_TMR3_PRE_H = 0xFFu;
    PM_TMR3_PVT_L = 0x7Fu;
    PM_TMR3_PVT_H = 0x7Fu;
    PM_AUD_CTRL = 0x00u;
    PM_AUD_VOL = 0x00u;
    for (i = 0; i < (uint16_t)sizeof(loaded); i++) loaded[i] = 0u;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0u;
    music_handle = sfx_handle = 0;
    generation = 0u;
    music_on = sfx_on = false;
    last_preset = 0xFFFFu;
    last_pivot = 0xFFFFu;
    last_volume = 0u;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!ready) return;
    PM_AUD_VOL = 0u;
    ready = false;
}

void console_audio_initialize(void)
{
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void)
{
    console_audio_platform_shutdown();
}

static int find_asset(uint16_t id, uint8_t type)
{
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].id == id && console_tones[i].type == type) return i;
    return -1;
}

bool console_audio_load(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    if (index < 0) return false;
    loaded[index] = 1u;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    if (index < 0) return;
    loaded[index] = 0u;
    if (music_index == index) {
        music_index = -1; music_handle = 0; music_left = 0u; music_on = false; update_tone();
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0u; sfx_on = false; update_tone();
    }
}

static int16_t play_asset(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    const PokeTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0u;
        music_handle = (int16_t)generation;
        start_music_note();
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0u;
    sfx_handle = (int16_t)generation;
    start_sfx_note();
    return sfx_handle;
}

void console_audio_platform_pump(void)
{
    const PokeTone *tone;
    if (!ready) return;
    if (music_index >= 0) {
        tone = &console_tones[music_index];
        if (music_left > 0u) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0u;
                else { music_index = -1; music_handle = 0; music_on = false; }
            }
            if (music_index >= 0) start_music_note();
            else update_tone();
        }
    }
    if (sfx_index >= 0) {
        tone = &console_tones[sfx_index];
        if (sfx_left > 0u) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; sfx_on = false;
                update_tone();
            } else {
                start_sfx_note();
            }
        }
    }
}

void console_audio_update(void)
{
    console_audio_platform_pump();
}

bool hal_load_sound(uint16_t id, const char *path)
{
    (void)path;
    return console_audio_load(id, ASSET_SOUND);
}

bool hal_load_music(uint16_t id, const char *path)
{
    (void)path;
    return console_audio_load(id, ASSET_MUSIC);
}

void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }

void hal_stop_sound_effects(void)
{
    if (sfx_index >= 0) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0u; sfx_on = false; update_tone();
    }
}

void hal_stop_music(void)
{
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_left = 0u; music_on = false; update_tone();
    }
}

void hal_unload_all_sounds(void)
{
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void)
{
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle)
{
    if (handle && sfx_handle == handle) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0u; sfx_on = false; update_tone();
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle)
{
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_left = 0u; music_on = false; update_tone();
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
