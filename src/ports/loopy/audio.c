/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native Casio Loopy (uPD937 synth over SCI1 MIDI) tone driver. GPL-2.0.
 * The console BIOS powers on the sound chip and switches it to 4-channel
 * mode; the SH7021 then clocks MIDI note messages to the synth over SCI1 at
 * 31250 baud. Tone-score (.m8t) assets are precomputed to MIDI notes by the
 * build. MIDI channel 0 plays looping music and channel 1 plays one-shot SFX.
 * MAME 0.289 and earlier do not emulate the Loopy sound chip, so ROMs are
 * silent there; LoopyMSE/CLoopy/Gloopy (with the sound BIOS) and real
 * hardware play the stream. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define SCI_SMR1 (*(volatile uint8_t *)0x05FFFEC8u)
#define SCI_BRR1 (*(volatile uint8_t *)0x05FFFEC9u)
#define SCI_SCR1 (*(volatile uint8_t *)0x05FFFECAu)
#define SCI_TDR1 (*(volatile uint8_t *)0x05FFFECBu)
#define SCI_SSR1 (*(volatile uint8_t *)0x05FFFECCu)
#define SOUND_CTRL (*(volatile uint16_t *)0x0C080000u)

#define LOOPY_MIDI_MUSIC_CHANNEL 0u
#define LOOPY_MIDI_SFX_CHANNEL   1u
/* uPD937/CT-670 preset numbers (see the Loopy MIDI program-change table). */
#define LOOPY_MUSIC_PROGRAM 1u  /* harpsichord */
#define LOOPY_SFX_PROGRAM   4u  /* distortion guitar */

typedef void (*LoopyBiosVoidFn)(void);

/* The console BIOS initialises the sound block by writing this command
 * sequence to SOUND_CTRL (RH-7501), waiting 4 vblanks between commands:
 *   channels: 0, 16, 0, 32, 36, 32
 *   volume group 0 (ch2/3, 0 dB): 0, 0x0800
 *   volume group 1 (ch4,   0 dB): 0, 0x0100
 * Replaying it in the frame pump keeps the BIOS ~47-frame boot handshake
 * without freezing the game or delaying the first frame. */
static const uint16_t boot_values[] = {
    0u, 16u, 0u, 32u, 36u, 32u, 0u, 0x0800u, 0u, 0x0100u
};
static const uint8_t boot_delays[] = { 1u, 4u, 4u, 4u, 4u, 4u, 9u, 4u, 5u, 4u };
#define BOOT_WRITES ((uint8_t)(sizeof(boot_values) / sizeof(boot_values[0])))

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool sound_ready;
static uint8_t boot_step, boot_wait;
static bool music_on, sfx_on;
static uint8_t music_note, sfx_note;

static void midi_tx(uint8_t value)
{
    uint32_t wait = 0;
    while (!(SCI_SSR1 & 0x80u) && wait < 20000u) wait++;
    SCI_TDR1 = value;
    SCI_SSR1 &= 0x7Fu;
}

static void midi_program(uint8_t channel, uint8_t program)
{
    midi_tx((uint8_t)(0xC0u | channel));
    midi_tx(program);
}

static void midi_note(uint8_t channel, uint8_t note, uint8_t on)
{
    midi_tx((uint8_t)(0x90u | channel));
    midi_tx(note);
    midi_tx(on ? 0x40u : 0x00u);
}

static void music_release(void)
{
    if (music_note) {
        midi_note(LOOPY_MIDI_MUSIC_CHANNEL, music_note, 0);
        music_note = 0;
    }
}

static void sfx_release(void)
{
    if (sfx_note) {
        midi_note(LOOPY_MIDI_SFX_CHANNEL, sfx_note, 0);
        sfx_note = 0;
    }
}

static void start_music_note(void)
{
    const LoopyTone *tone;
    uint8_t note;
    music_release();
    if (music_index < 0) {
        music_on = false;
        return;
    }
    tone = &console_tones[music_index];
    note = tone->notes[music_pos];
    music_left = tone->frames[music_pos];
    if (note) {
        midi_note(LOOPY_MIDI_MUSIC_CHANNEL, note, 1);
        music_note = note;
        music_on = true;
    } else {
        music_on = false;
    }
}

static void start_sfx_note(void)
{
    const LoopyTone *tone;
    uint8_t note;
    sfx_release();
    if (sfx_index < 0) {
        sfx_on = false;
        return;
    }
    tone = &console_tones[sfx_index];
    note = tone->notes[sfx_pos];
    sfx_left = tone->frames[sfx_pos];
    if (note) {
        midi_note(LOOPY_MIDI_SFX_CHANNEL, note, 1);
        sfx_note = note;
        sfx_on = true;
    } else {
        sfx_on = false;
    }
}

bool console_audio_platform_init(void)
{
    int i;
    if (ready) return true;
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    music_on = sfx_on = false;
    music_note = sfx_note = 0;
    boot_step = 0;
    boot_wait = boot_delays[0];
    sound_ready = (CONSOLE_TONE_COUNT == 0);

    /* BIOS 0x613C: initialise the sound transmission timer/serial block;
     * it does not wait on vblank. Then take over SCI1 at 31250 baud. */
    ((LoopyBiosVoidFn)(uintptr_t)0x613Cu)();
    SCI_SMR1 = 0x00;   /* async 8N1, phi clock */
    SCI_BRR1 = 15u;    /* 31250 baud at 16 MHz */
    SCI_SCR1 = 0x20u;  /* transmit enable */
    (void)SCI_SSR1;
    SCI_SSR1 = 0x80u;
    if (sound_ready) {
        midi_program(LOOPY_MIDI_MUSIC_CHANNEL, LOOPY_MUSIC_PROGRAM);
        midi_program(LOOPY_MIDI_SFX_CHANNEL, LOOPY_SFX_PROGRAM);
    }
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!ready) return;
    music_release();
    sfx_release();
    SCI_SCR1 = 0x00u;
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
        music_release();
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
    }
    if (sfx_index == index) {
        sfx_release();
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
    }
}

static int16_t play_asset(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    const LoopyTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = 0;
        music_handle = (int16_t)generation;
        if (sound_ready) start_music_note();
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = 0;
    sfx_handle = (int16_t)generation;
    if (sound_ready) start_sfx_note();
    return sfx_handle;
}

static void start_sound_boot(void)
{
    if (sound_ready) return;
    if (boot_wait > 1u) {
        boot_wait--;
        return;
    }
    if (boot_step < BOOT_WRITES) {
        SOUND_CTRL = boot_values[boot_step];
        boot_step++;
        boot_wait = boot_step < BOOT_WRITES ? boot_delays[boot_step] : 4u;
        return;
    }
    sound_ready = true;
    midi_program(LOOPY_MIDI_MUSIC_CHANNEL, LOOPY_MUSIC_PROGRAM);
    midi_program(LOOPY_MIDI_SFX_CHANNEL, LOOPY_SFX_PROGRAM);
    if (music_index >= 0) start_music_note();
    if (sfx_index >= 0) start_sfx_note();
}

void console_audio_platform_pump(void)
{
    if (!ready) return;
    if (!sound_ready) {
        start_sound_boot();
        return;
    }
    if (music_index >= 0) {
        const LoopyTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) {
                    music_pos = 0;
                } else {
                    music_release();
                    music_index = -1; music_handle = 0; music_on = false;
                }
            }
            if (music_index >= 0) start_music_note();
        }
    }
    if (sfx_index >= 0) {
        const LoopyTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_release();
                sfx_index = -1; sfx_handle = 0; sfx_on = false;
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
        sfx_release();
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
    }
}

void hal_stop_music(void)
{
    if (music_index >= 0) {
        music_release();
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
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
        sfx_release();
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false;
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle)
{
    if (handle && music_handle == handle) {
        music_release();
        music_index = -1; music_handle = 0; music_left = 0; music_on = false;
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
