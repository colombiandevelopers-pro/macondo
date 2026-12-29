/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* GP32 tone driver. PWM timer 0 interrupts at 16 kHz; the handler mixes two
 * square-wave voices (music, effect) with 32-bit phase accumulators and
 * writes the stereo sample pair to the IIS FIFO. The .m8t scores keep their
 * frequencies (Gp32Tone tables) and the game loop advances the notes once
 * per frame. The IRQ vector is provided by the open boot ROM (mailbox
 * 'MACO' at 0x0C7FFF10, trampoline at 0x0C7FFF00); without it (official
 * firmware launch) the game runs silently. GPL-2.0. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#endif
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define SRCPND  REG(0x14400000u)
#define INTMOD  REG(0x14400004u)
#define INTMSK  REG(0x14400008u)
#define INTPND  REG(0x14400010u)
#define TCFG0   REG(0x15100000u)
#define TCFG1   REG(0x15100004u)
#define TCON    REG(0x15100008u)
#define TCNTB0  REG(0x1510000Cu)
#define TCMPB0  REG(0x15100010u)
#define IISCON  REG(0x15508000u)
#define IISFIFO REG(0x15508010u)
#define INT_TIMER0 (1u << 10)
#define SAMPLE_RATE 16000u
#define AMPLITUDE 5000

extern void gp32_irq_entry(void);
extern void gp32_enable_irq(void);

static volatile uint32_t phase[2], step[2];
static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static uint8_t gp_lg[2] = { 255, 255 }, gp_rg[2] = { 255, 255 };
static uint8_t gp_reverb;
static int16_t gp_rev_l[1024], gp_rev_r[1024];
static unsigned gp_rev_pos;

void gp32_irq(void) {
    uint32_t i;
    int32_t sl = 0, sr = 0;
    for (i = 0; i < 2; i++) {
        if (step[i]) {
            phase[i] += step[i];
            int32_t v = (phase[i] & 0x80000000u) ? AMPLITUDE : -AMPLITUDE;
            sl += (v * gp_lg[i]) >> 8;
            sr += (v * gp_rg[i]) >> 8;
        }
    }
#ifdef MACONDO_HAS_VIDEO
    {
        int16_t lr[2] = {0, 0};
        macondo_video_audio_mix(lr, 1u, SAMPLE_RATE);
        sl += lr[0]; sr += lr[1];
    }
#endif
    if (gp_reverb) {
        int32_t dl = gp_rev_l[gp_rev_pos], dr = gp_rev_r[gp_rev_pos];
        sl += (dl * gp_reverb) >> 8;
        sr += (dr * gp_reverb) >> 8;
        if (sl > 32767) sl = 32767; else if (sl < -32768) sl = -32768;
        if (sr > 32767) sr = 32767; else if (sr < -32768) sr = -32768;
        gp_rev_l[gp_rev_pos] = (int16_t)((sl + (dl >> 1)) >> 1);
        gp_rev_r[gp_rev_pos] = (int16_t)((sr + (dr >> 1)) >> 1);
        gp_rev_pos = (gp_rev_pos + 1u) & 1023u;
    } else {
        if (sl > 32767) sl = 32767; else if (sl < -32768) sl = -32768;
        if (sr > 32767) sr = 32767; else if (sr < -32768) sr = -32768;
    }
    IISFIFO = ((uint32_t)(uint16_t)sl << 16) | (uint16_t)sr;
    SRCPND = INT_TIMER0;
    INTPND = INT_TIMER0;
}

static void set_voice(unsigned voice, uint16_t frequency) {
    step[voice] = frequency ? (uint32_t)(((uint64_t)frequency << 32) / SAMPLE_RATE) : 0u;
}

static void start_note(unsigned voice, const Gp32Tone *tone, uint16_t pos) {
    set_voice(voice, tone->freqs[pos]);
}

static void stop_music_channel(void) { music_index = -1; music_handle = 0; set_voice(0, 0); }
static void stop_sfx_channel(void) { sfx_index = -1; sfx_handle = 0; set_voice(1, 0); }

bool console_audio_platform_init(void) {
    unsigned i;
    if (ready) return true;
#ifdef MACONDO_DISC_EXTERNAL_ASSETS
    if (!console_disc_tones_init()) return false;
#endif
    for (i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    step[0] = step[1] = 0;
    if (REG(0x0C7FFF10u) == 0x4F43414Du) {           /* 'MACO': open boot ROM */
        REG(0x0C7FFF00u) = 0xE51FF004u;              /* ldr pc, [pc, #-4] */
        REG(0x0C7FFF04u) = (uint32_t)(uintptr_t)gp32_irq_entry;
        IISCON |= 1u;
        TCFG0 &= ~0xFFu;                             /* prescaler 0 */
        TCFG1 &= ~0x0Fu;                             /* 1/2: PCLK 25 MHz -> 12.5 MHz */
        TCNTB0 = 12500000u / SAMPLE_RATE - 1u;
        TCMPB0 = 0;
        TCON = (TCON & ~0x1Fu) | 0x0Au;              /* manual update + auto reload */
        TCON = (TCON & ~0x1Fu) | 0x09u;              /* start + auto reload */
        INTMOD &= ~INT_TIMER0;
        SRCPND = INT_TIMER0;
        INTPND = INT_TIMER0;
        INTMSK &= ~INT_TIMER0;
        gp32_enable_irq();
    }
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    INTMSK |= INT_TIMER0;
    step[0] = step[1] = 0;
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
    const Gp32Tone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index; music_pos = 0; music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(0, tone, 0);
        return music_handle;
    }
    sfx_index = (int16_t)index; sfx_pos = 0; sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(1, tone, 0);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const Gp32Tone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0; else stop_music_channel();
            }
            if (music_index >= 0) { music_left = tone->frames[music_pos]; start_note(0, tone, music_pos); }
        }
    }
    if (sfx_index >= 0) {
        const Gp32Tone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) stop_sfx_channel();
            else { sfx_left = tone->frames[sfx_pos]; start_note(1, tone, sfx_pos); }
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

void console_audio_set_pan(int16_t handle, int16_t pan) {
    uint8_t lg = 255, rg = 255;
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    if (pan < 0) rg = (uint8_t)((255 * (100 + pan)) / 100);
    else if (pan > 0) lg = (uint8_t)((255 * (100 - pan)) / 100);
    if (!handle || handle == music_handle) { gp_lg[0] = lg; gp_rg[0] = rg; }
    if (!handle || handle == sfx_handle)   { gp_lg[1] = lg; gp_rg[1] = rg; }
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }

void console_audio_set_reverb(uint8_t depth) {
    gp_reverb = depth > 200u ? 200u : depth;
}

void hal_set_reverb(uint8_t depth) { console_audio_set_reverb(depth); }
