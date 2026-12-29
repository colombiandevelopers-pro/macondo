/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Super A'Can tone driver for the UM6619 16-voice PCM chip. The 68000
 * writes a 64-byte square wave into sound RAM (0xE81000) once and programs
 * voices through the sound I/O page (address 0xE80420, data 0xE80422):
 * voice 0 plays the looping music score, voice 1 the one-shot effects. The
 * .m8t scores keep their frequencies (AmigaTone tables shared with the
 * Amiga port); pitch = Hz * 65536 / 44744 (output rate 3.579545 MHz / 80,
 * one 64-sample period per wave cycle). GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define SNDIO8(off) (*(volatile uint8_t *)(0x00E80000u + (off)))
#define SNDRAM16(off) (*(volatile uint16_t *)(0x00E80000u + (off)))
#define WAVE_ADDR 0x1000u
#define MUSIC_VOICE 0u
#define SFX_VOICE 1u

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static int16_t voice_pan[2]; /* -100 (left) .. 0 (center) .. +100 (right) */
static bool ready;

static void chip_write(uint8_t reg, uint8_t value) {
    SNDIO8(0x420) = reg;
    SNDIO8(0x422) = value;
}

static uint8_t pan_to_lr(int16_t pan, uint8_t base_vol) {
    uint32_t l = base_vol, r = base_vol;
    if (pan < 0) {
        int32_t p = -pan > 100 ? 100 : -pan;
        r = ((uint32_t)base_vol * (uint32_t)(100 - p)) / 100u;
    } else if (pan > 0) {
        int32_t p = pan > 100 ? 100 : pan;
        l = ((uint32_t)base_vol * (uint32_t)(100 - p)) / 100u;
    }
    return (uint8_t)(((l & 0x0Fu) << 4) | (r & 0x0Fu));
}

void console_audio_set_pan(int16_t handle, int16_t pan) {
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    if (!handle || handle == music_handle) {
        voice_pan[MUSIC_VOICE] = pan;
        if (ready) chip_write((uint8_t)(0xE0u + MUSIC_VOICE), pan_to_lr(pan, 0x0Bu));
    }
    if (!handle || handle == sfx_handle) {
        voice_pan[SFX_VOICE] = pan;
        if (ready) chip_write((uint8_t)(0xE0u + SFX_VOICE), pan_to_lr(pan, 0x0Eu));
    }
}

static void voice_off(unsigned voice) { chip_write(0x17, (uint8_t)voice); }

static void start_note(unsigned voice, const AmigaTone *tone, uint16_t pos) {
    uint16_t frequency = tone->freqs[pos];
    if (!frequency) { voice_off(voice); return; }
    uint32_t pitch = ((uint32_t)frequency * 65536u + 22372u) / 44744u;
    if (pitch > 0xFFFFu) pitch = 0xFFFFu;
    chip_write((uint8_t)(0x20u + voice), (uint8_t)(pitch & 0xFFu));
    chip_write((uint8_t)(0x30u + voice), (uint8_t)(pitch >> 8));
    chip_write(0x17, (uint8_t)(0x10u | voice));
}

static void stop_music_channel(void) { music_index = -1; music_handle = 0; voice_off(MUSIC_VOICE); }
static void stop_sfx_channel(void) { sfx_index = -1; sfx_handle = 0; voice_off(SFX_VOICE); }

bool console_audio_platform_init(void) {
    if (ready) return true;
    for (unsigned i = 0; i < 32; i++)               /* 64 unsigned 8-bit samples */
        SNDRAM16(WAVE_ADDR + i * 2u) = i < 16u ? 0xE0E0u : 0x2020u;
    for (unsigned voice = 0; voice < 16; voice++) voice_off(voice);
    for (unsigned voice = MUSIC_VOICE; voice <= SFX_VOICE; voice++) {
        chip_write((uint8_t)(0x50u + voice), 0x00);                 /* 64 bytes, looping */
        chip_write((uint8_t)(0x60u + voice), (uint8_t)((WAVE_ADDR >> 6) >> 8));
        chip_write((uint8_t)(0x70u + voice), (uint8_t)((WAVE_ADDR >> 6) & 0xFFu));
        chip_write((uint8_t)(0x90u + voice), 0x00);
        chip_write((uint8_t)(0xE0u + voice), pan_to_lr(voice_pan[voice], voice == MUSIC_VOICE ? 0x0Bu : 0x0Eu));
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
    for (unsigned voice = 0; voice < 16; voice++) voice_off(voice);
    ready = false;
}

void console_audio_initialize(void) { ready = console_audio_platform_init(); }
void console_audio_shutdown(void) { console_audio_platform_shutdown(); }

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
    const AmigaTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(MUSIC_VOICE, tone, 0);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(SFX_VOICE, tone, 0);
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
                start_note(MUSIC_VOICE, tone, music_pos);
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
                start_note(SFX_VOICE, tone, sfx_pos);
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
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND) console_audio_unload(console_tones[i].id, ASSET_SOUND);
}
void hal_unload_all_music(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC) console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}
void hal_stop_sound_handle(int16_t handle) { if (handle && sfx_handle == handle) stop_sfx_channel(); }
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_stop_music_handle(int16_t handle) { if (handle && music_handle == handle) stop_music_channel(); }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
