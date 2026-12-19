/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native TRS-80 Color Computer 3 6-bit DAC tone driver. GPL-2.0.
 * PIA1 PA2-PA7 drive the CoCo 6-bit binary-weighted DAC; PIA1 CB2 must be
 * high (sound mux enable). The build precomputes square-wave half-period
 * delay counts from the asset .m8t scores. Channel A (music) and channel B
 * (one-shot SFX) share the DAC; SFX takes priority while active. The actual
 * waveform is clocked out by coco_helpers.s during the vertical-blank wait,
 * using the otherwise idle time between frames. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define COCO_PIA1_PA   (*(uint8_t *)(uint16_t)0xFF20u)
#define COCO_PIA1_CRA  (*(uint8_t *)(uint16_t)0xFF21u)
#define COCO_PIA1_CRB  (*(uint8_t *)(uint16_t)0xFF23u)

/* Shared with coco_helpers.s: 0 = silent, otherwise half-period delay count. */
uint16_t coco_audio_period;

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static bool music_on, sfx_on;

static void update_tone(void)
{
    uint16_t period = 0;
    if (sfx_index >= 0 && sfx_on) {
        period = console_tones[sfx_index].periods[sfx_pos];
    } else if (music_index >= 0 && music_on) {
        period = console_tones[music_index].periods[music_pos];
    }
    coco_audio_period = period;
    if (!period) COCO_PIA1_PA = 0x00u;
}

static void start_music_note(void)
{
    const CocoTone *tone;
    if (music_index < 0) { music_on = false; update_tone(); return; }
    tone = &console_tones[music_index];
    music_on = true;
    music_left = tone->frames[music_pos];
    update_tone();
}

static void start_sfx_note(void)
{
    const CocoTone *tone;
    if (sfx_index < 0) { sfx_on = false; update_tone(); return; }
    tone = &console_tones[sfx_index];
    sfx_on = true;
    sfx_left = tone->frames[sfx_pos];
    update_tone();
}

bool console_audio_platform_init(void)
{
    int i;
    if (ready) return true;
    /* PIA1 DDRA bits 7..2 are DAC outputs; bits 1..0 stay inputs. */
    COCO_PIA1_CRA = 0x30u;   /* select DDRA, CA2 reset low */
    COCO_PIA1_PA = 0xFCu;
    COCO_PIA1_CRA = 0x34u;   /* select PA data register */
    COCO_PIA1_PA = 0x00u;    /* DAC = 0 */
    /* CB2 high enables the sound mux (SNDEN): set/reset mode bits 5/4=11,
     * bit 3=1 sets the output high, bit 2=1 selects the data register. */
    COCO_PIA1_CRB = 0x3Cu;
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    music_on = sfx_on = false;
    coco_audio_period = 0;
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void)
{
    if (!ready) return;
    coco_audio_period = 0;
    COCO_PIA1_PA = 0x00u;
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
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_tone();
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_tone();
    }
}

static int16_t play_asset(uint16_t id, uint8_t type)
{
    int index = find_asset(id, type);
    const CocoTone *tone;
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
    const CocoTone *tone;
    if (!ready) return;
    if (music_index >= 0) {
        tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; music_on = false; }
            }
            if (music_index >= 0) start_music_note();
            else update_tone();
        }
    }
    if (sfx_index >= 0) {
        tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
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
    if (coco_audio_period == 0) update_tone();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_tone();
    }
}

void hal_stop_music(void)
{
    if (music_index >= 0) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_tone();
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
        sfx_index = -1; sfx_handle = 0; sfx_left = 0; sfx_on = false; update_tone();
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle)
{
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0; music_left = 0; music_on = false; update_tone();
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
