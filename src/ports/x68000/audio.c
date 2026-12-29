/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Sharp X68000 YM2151 (OPM) tone driver. GPL-2.0.
 * .m8t scores are converted to OPM key codes by the asset builder; a single
 * OPM channel with algorithm 7 (four sine carriers) plays music or SFX. */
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
static int16_t active_index = -1;
static uint16_t active_pos;
static uint8_t active_kind;
static uint8_t opm_rl = 0xC0; /* YM2151 reg 0x20 bits 7..6: R=0x80, L=0x40 */

static void opm_write(uint8_t reg, uint8_t value) {
    *(volatile uint8_t *)0x00E90001u = reg;
    *(volatile uint8_t *)0x00E90003u = value;
}

static void opm_key_off(void) {
    opm_write(0x08, 0x00);
}

static void opm_note_on(uint16_t kc) {
    opm_key_off();
    if (!kc) return;
    opm_write(0x28, (uint8_t)(kc & 0x7Fu));
    opm_write(0x30, 0x00);
    opm_write(0x08, 0x78); /* all four operators, channel 0 */
}

static void opm_init(void) {
    opm_write(0x0F, 0x00);
    opm_write(0x18, 0x00);
    opm_write(0x19, 0x80);
    opm_write(0x1B, 0x00);
    opm_write(0x20, (uint8_t)(opm_rl | 0x07u)); /* FB=0, algorithm 7, RL pan */
    for (unsigned slot = 0; slot < 4; slot++) {
        unsigned base = (unsigned)slot * 8u;
        opm_write((uint8_t)(0x40u + base), 0x01); /* DT1=0, MUL=1 */
        opm_write((uint8_t)(0x60u + base), 0x10); /* TL = 0x10 */
        opm_write((uint8_t)(0x80u + base), 0x1F); /* AR = 31 */
        opm_write((uint8_t)(0xA0u + base), 0x00);
        opm_write((uint8_t)(0xC0u + base), 0x00);
        opm_write((uint8_t)(0xE0u + base), 0x0F);
    }
    opm_key_off();
}

bool console_audio_platform_init(void) {
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    opm_init();
    for (unsigned i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    active_index = -1;
    active_pos = 0;
    active_kind = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    opm_key_off();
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
    if (music_index == index) { music_index = -1; music_handle = 0; }
    if (sfx_index == index) { sfx_index = -1; sfx_handle = 0; }
    if (active_index == index) { active_index = -1; opm_key_off(); }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (!ready || index < 0) return -1;
    const X68kTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    return sfx_handle;
}

static void refresh_note(void) {
    const X68kTone *tone = NULL;
    uint16_t pos = 0;
    int16_t index = -1;
    uint8_t kind = 0;
    if (sfx_index >= 0) {
        index = sfx_index; kind = 2; pos = sfx_pos; tone = &console_tones[index];
    } else if (music_index >= 0) {
        index = music_index; kind = 1; pos = music_pos; tone = &console_tones[index];
    }
    if (!tone || !tone->count) {
        if (active_index >= 0) { active_index = -1; opm_key_off(); }
        return;
    }
    if (index == active_index && pos == active_pos && kind == active_kind) return;
    active_index = index; active_pos = pos; active_kind = kind;
    opm_note_on(tone->kcs[pos]);
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const X68kTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; }
            }
            if (music_index >= 0) music_left = tone->frames[music_pos];
        }
    }
    if (sfx_index >= 0) {
        const X68kTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0;
            } else {
                sfx_left = tone->frames[sfx_pos];
            }
        }
    }
    refresh_note();
}

void console_audio_update(void) {
    console_audio_platform_pump();
}

bool hal_load_sound(uint16_t id, const char *path) {
    (void)path; return console_audio_load(id, ASSET_SOUND);
}
bool hal_load_music(uint16_t id, const char *path) {
    (void)path; return console_audio_load(id, ASSET_MUSIC);
}
void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }
void hal_stop_sound_effects(void) { sfx_index = -1; sfx_handle = 0; }
void hal_stop_music(void) { music_index = -1; music_handle = 0; }
void hal_unload_all_sounds(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND) console_audio_unload(console_tones[i].id, ASSET_SOUND);
}
void hal_unload_all_music(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC) console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}
void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) { sfx_index = -1; sfx_handle = 0; }
}
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) { music_index = -1; music_handle = 0; }
}
void hal_pause_music_handle(int16_t handle) { (void)handle; }

void console_audio_set_pan(int16_t handle, int16_t pan) {
    (void)handle;
    /* YM2151 hardware supports discrete L/R output enables in reg 0x20. */
    if (pan < -33) opm_rl = 0x40;      /* Left only  */
    else if (pan > 33) opm_rl = 0x80;  /* Right only */
    else opm_rl = 0xC0;                /* Center L+R */
    if (ready) opm_write(0x20, (uint8_t)(opm_rl | 0x07u));
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }
