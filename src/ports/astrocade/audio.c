/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Bally Astrocade custom I/O chip tone driver. GPL-2.0.
 * The build precomputes tone divisor registers for fixed master divider 16.
 * Channel A plays looping music and channel B plays one-shot SFX. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

__sfr __at 0x10 ASTRO_TONMO;
__sfr __at 0x11 ASTRO_TONEA;
__sfr __at 0x12 ASTRO_TONEB;
__sfr __at 0x13 ASTRO_TONEC;
__sfr __at 0x14 ASTRO_VIBRA;
__sfr __at 0x15 ASTRO_VOLC;
__sfr __at 0x16 ASTRO_VOLAB;
__sfr __at 0x17 ASTRO_VOLN;

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool music_on, sfx_on;

static void update_volumes(void)
{
    uint8_t vol_ab = 0;
    if (music_index >= 0 && music_on) vol_ab |= 8u;
    if (sfx_index >= 0 && sfx_on) vol_ab |= (uint8_t)(10u << 4);
    ASTRO_VOLAB = vol_ab;
}

static void start_music_note(void)
{
    const AstroTone *tone;
    uint16_t reg;
    if (music_index < 0) { music_on = false; update_volumes(); return; }
    tone = &console_tones[music_index];
    reg = tone->regs[music_pos];
    if (reg != 0xFFFFu) {
        ASTRO_TONEA = (uint8_t)reg;
        music_on = true;
    } else {
        music_on = false;
    }
    music_left = tone->frames[music_pos];
    update_volumes();
}

static void start_sfx_note(void)
{
    const AstroTone *tone;
    uint16_t reg;
    if (sfx_index < 0) { sfx_on = false; update_volumes(); return; }
    tone = &console_tones[sfx_index];
    reg = tone->regs[sfx_pos];
    if (reg != 0xFFFFu) {
        ASTRO_TONEB = (uint8_t)reg;
        sfx_on = true;
    } else {
        sfx_on = false;
    }
    sfx_left = tone->frames[sfx_pos];
    update_volumes();
}

bool console_audio_platform_init(void)
{
    int i;
    if (ready) return true;
    ASTRO_TONMO = 0x0F;  /* master divider = reg0 + 1 = 16 */
    ASTRO_TONEA = 0x00;
    ASTRO_TONEB = 0x00;
    ASTRO_TONEC = 0x00;
    ASTRO_VIBRA = 0x00;
    ASTRO_VOLC = 0x00;
    ASTRO_VOLAB = 0x00;
    ASTRO_VOLN = 0x00;
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    music_on = sfx_on = false;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!ready) return;
    ASTRO_VOLAB = 0;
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
    loaded[index] = 1;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    if (index < 0) return;
    loaded[index] = 0;
    if (music_index == index) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_volumes();
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_volumes();
    }
}

static int16_t play_asset(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    const AstroTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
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
    const AstroTone *tone;
    if (!ready) return;
    if (music_index >= 0) {
        tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; music_on = false; update_volumes(); return; }
            }
            start_music_note();
        }
    }
    if (sfx_index >= 0) {
        tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0; sfx_on = false; update_volumes();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_volumes();
    }
}

void hal_stop_music(void)
{
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_volumes();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_volumes();
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle)
{
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_volumes();
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
