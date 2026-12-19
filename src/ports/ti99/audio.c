/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native TI-99/4A SN94624 (SN76489-compatible) tone driver. GPL-2.0.
 * Channel 0 plays looping music and channel 1 plays one-shot SFX. The build
 * precomputes 10-bit tone dividers for the SN94624 447.443 kHz input clock. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define SN76489_PORT (*(volatile uint8_t *)(uint16_t)0x8400u)

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index, sfx_index;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool music_on, sfx_on;
static uint16_t music_div, sfx_div;

static void sn_write(uint8_t value)
{
    SN76489_PORT = value;
}

static void sn_set_volume(uint8_t channel, uint8_t attenuation)
{
    sn_write((uint8_t)(0x90u | (channel << 5) | (attenuation & 0x0Fu)));
}

static void sn_set_tone(uint8_t channel, uint16_t divider)
{
    sn_write((uint8_t)(0x80u | (channel << 5) | (divider & 0x0Fu)));
    sn_write((uint8_t)((divider >> 4) & 0x3Fu));
}

static void update_tones(void)
{
    uint16_t div;
    if (music_index >= 0 && music_on)
        div = console_tones[music_index].dividers[music_pos];
    else
        div = 0;
    if (div != music_div) {
        music_div = div;
        if (div) {
            sn_set_tone(0u, div);
            sn_set_volume(0u, 3u);
        } else {
            sn_set_volume(0u, 15u);
        }
    }
    if (sfx_index >= 0 && sfx_on)
        div = console_tones[sfx_index].dividers[sfx_pos];
    else
        div = 0;
    if (div != sfx_div) {
        sfx_div = div;
        if (div) {
            sn_set_tone(1u, div);
            sn_set_volume(1u, 2u);
        } else {
            sn_set_volume(1u, 15u);
        }
    }
}

static void start_music_note(void)
{
    if (music_index < 0) {
        music_on = false;
        update_tones();
        return;
    }
    music_on = console_tones[music_index].dividers[music_pos] != 0u;
    music_left = console_tones[music_index].frames[music_pos];
    update_tones();
}

static void start_sfx_note(void)
{
    if (sfx_index < 0) {
        sfx_on = false;
        update_tones();
        return;
    }
    sfx_on = console_tones[sfx_index].dividers[sfx_pos] != 0u;
    sfx_left = console_tones[sfx_index].frames[sfx_pos];
    update_tones();
}

bool console_audio_platform_init(void)
{
    int i;
    if (ready)
        return true;
    /* Silence all three tone channels (volume 15 = off) and noise. */
    sn_set_volume(0u, 15u);
    sn_set_volume(1u, 15u);
    sn_set_volume(2u, 15u);
    sn_write(0xDFu);
    sn_write(0xFFu);
    for (i = 0; i < (int)sizeof(loaded); i++)
        loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    music_on = sfx_on = false;
    music_div = sfx_div = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!ready)
        return;
    sn_set_volume(0u, 15u);
    sn_set_volume(1u, 15u);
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
        if (console_tones[i].id == id && console_tones[i].type == type)
            return i;
    return -1;
}

bool console_audio_load(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    if (index < 0)
        return false;
    loaded[index] = 1;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    if (index < 0)
        return;
    loaded[index] = 0;
    if (music_index == index) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
        update_tones();
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
        update_tones();
    }
}

static int16_t play_asset(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    const Ti99Tone *tone;
    if (!ready || index < 0)
        return -1;
    tone = &console_tones[index];
    if (!tone->count)
        return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_handle = (int16_t)generation;
        start_music_note();
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_handle = (int16_t)generation;
    start_sfx_note();
    return sfx_handle;
}

void console_audio_platform_pump(void)
{
    if (!ready)
        return;
    if (music_index >= 0) {
        const Ti99Tone *tone = &console_tones[music_index];
        if (music_left > 0)
            music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop)
                    music_pos = 0;
                else {
                    music_index = -1; music_handle = 0; music_on = false;
                }
            }
            if (music_index >= 0)
                start_music_note();
            else
                update_tones();
        }
    }
    if (sfx_index >= 0) {
        const Ti99Tone *tone = &console_tones[sfx_index];
        if (sfx_left > 0)
            sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; sfx_on = false;
                update_tones();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
        update_tones();
    }
}

void hal_stop_music(void)
{
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
        update_tones();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
        update_tones();
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle)
{
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
        update_tones();
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
