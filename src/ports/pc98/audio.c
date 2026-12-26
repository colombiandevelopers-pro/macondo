/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PC-98 SSG tone driver (PC-9801-26K OPN / PC-9801-86 OPNA at ports
 * 0x188/0x18A). The build keeps each declared .m8t score as frequencies
 * (AmigaTone tables shared with the Amiga port); SSG channel A plays the
 * looping music, channel B the one-shot effects. Tone period =
 * 3.9936 MHz / (64 * Hz). GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;

static inline void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" : : "a"(value), "Nd"(port) : "memory");
}
static inline uint8_t in8(uint16_t port) {
    uint8_t value;
    __asm__ volatile("inb %1,%0" : "=a"(value) : "Nd"(port) : "memory");
    return value;
}

static void opn_write(uint8_t reg, uint8_t value) {
    unsigned timeout = 400;
    while ((in8(0x188) & 0x80u) && --timeout) { }
    out8(0x188, reg);
    timeout = 40;
    while (--timeout) (void)in8(0x188);
    out8(0x18A, value);
}

static void set_period(unsigned channel, uint16_t period) {
    opn_write((uint8_t)(channel * 2u), (uint8_t)(period & 0xFFu));
    opn_write((uint8_t)(channel * 2u + 1u), (uint8_t)((period >> 8) & 0x0Fu));
}

static void set_volume(unsigned channel, uint8_t volume) {
    opn_write((uint8_t)(8u + channel), (uint8_t)(volume & 0x0Fu));
}

static uint16_t period_for_frequency(uint16_t frequency) {
    uint32_t period = (62400UL + frequency / 2u) / frequency;
    if (period < 1u) period = 1u;
    if (period > 4095u) period = 4095u;
    return (uint16_t)period;
}

static void start_note(unsigned channel, const AmigaTone *tone, uint16_t pos, uint8_t volume) {
    uint16_t frequency = tone->freqs[pos];
    if (!frequency) { set_volume(channel, 0); return; }
    set_period(channel, period_for_frequency(frequency));
    set_volume(channel, volume);
}

static void stop_music_channel(void) { music_index = -1; music_handle = 0; set_volume(0, 0); }
static void stop_sfx_channel(void) { sfx_index = -1; sfx_handle = 0; set_volume(1, 0); }

bool console_audio_platform_init(void) {
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    /* Mixer: tone A/B on, tone C and noise off; keep I/O port B as output
     * and port A as input (joystick) like the BIOS leaves them. */
    opn_write(7, 0xBC);
    for (unsigned ch = 0; ch < 3; ch++) { set_period(ch, 1); set_volume(ch, 0); }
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
    for (unsigned ch = 0; ch < 3; ch++) set_volume(ch, 0);
    opn_write(7, 0xBF);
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
        start_note(0, tone, 0, 13);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(1, tone, 0, 12);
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
                start_note(0, tone, music_pos, 13);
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
                start_note(1, tone, sfx_pos, 12);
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
