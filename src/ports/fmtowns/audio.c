/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native FM Towns RF5C68 PCM driver. GPL-2.0.
 * The builder packs every PCM asset as 8-bit sign-magnitude samples into one
 * 64 KiB wave RAM image; playback uses channels 0-5 for effects and channel 7
 * for music (looping at the asset start; one-shots park on their end marker). */
#include "../common/audio.h"
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define SFX_CHANNELS 6u
#define MUSIC_CHANNEL 7u

static uint8_t loaded[CONSOLE_PCM_COUNT + 1];
static uint8_t playing_mask;
static uint8_t next_sfx;
static int16_t voice_handle[8];
static uint8_t voice_asset[8];
static uint8_t voice_active[8];
static uint16_t generation;
static bool ready;

static inline void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" : : "a"(value), "Nd"(port) : "memory");
}

static int find_asset(uint16_t id, uint8_t type) {
    unsigned i;
    for (i = 0; i < CONSOLE_PCM_COUNT; i++) {
        if (fmtowns_pcm[i].id == id && fmtowns_pcm[i].type == type) return (int)i;
    }
    return -1;
}

static void stop_channel(unsigned ch) {
    playing_mask = (uint8_t)(playing_mask & ~(1u << ch));
    out8(0x04F8, (uint8_t)~playing_mask);
    voice_active[ch] = 0;
    voice_handle[ch] = 0;
    voice_asset[ch] = 0xFF;
}

static void stop_type(uint8_t type) {
    unsigned ch;
    for (ch = 0; ch < 8; ch++) {
        if (voice_active[ch] && voice_asset[ch] < CONSOLE_PCM_COUNT &&
            fmtowns_pcm[voice_asset[ch]].type == type) {
            stop_channel(ch);
        }
    }
}

bool console_audio_platform_init(void) {
    volatile uint8_t* window = (volatile uint8_t*)0xC2200000u;
    unsigned bank, i, ch;
    if (ready) return true;
    out8(0x04F8, 0xFF);
    out8(0x04EA, 0x00);
    out8(0x04F7, 0x00); /* stop chip and select wave bank 0 */
    for (bank = 0; bank < 16; bank++) {
        out8(0x04F7, (uint8_t)bank);
        for (i = 0; i < 4096; i++) window[i] = fmtowns_wave_ram[bank * 4096u + i];
    }
    out8(0x04F7, 0x80); /* enable RF5C68 with wave bank 0 */
    out8(0x04F8, 0xFF); /* all channels stopped */
    out8(0x04EC, 0x40); /* master output enable */
    out8(0x04D5, 0x03); /* FM + PCM gates enabled */
    playing_mask = 0;
    next_sfx = 0;
    generation = 0;
    for (ch = 0; ch < 8; ch++) {
        voice_active[ch] = 0;
        voice_handle[ch] = 0;
        voice_asset[ch] = 0xFF;
    }
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
    out8(0x04F8, 0xFF);
    out8(0x04F7, 0x00);
    out8(0x04D5, 0x00);
    out8(0x04EC, 0x00);
    ready = false;
}

void console_audio_platform_pump(void) { }

void console_audio_initialize(void) {
    unsigned i;
    for (i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    if (ready) console_audio_platform_shutdown();
}

void console_audio_update(void) { }

bool console_audio_load(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (index < 0) return false;
    loaded[index] = 1;
    return true;
}

void console_audio_unload(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    unsigned ch;
    if (index < 0) return;
    loaded[index] = 0;
    for (ch = 0; ch < 8; ch++) {
        if (voice_active[ch] && voice_asset[ch] == (uint8_t)index) stop_channel(ch);
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    unsigned ch;
    const FmtPcm* p;
    if (!ready || index < 0) return -1;
    p = &fmtowns_pcm[index];
    if (type == ASSET_MUSIC) {
        ch = MUSIC_CHANNEL;
    } else {
        ch = next_sfx;
        next_sfx = (uint8_t)((next_sfx + 1u) % SFX_CHANNELS);
    }
    /* Stop the selected voice before reprogramming its registers. */
    playing_mask = (uint8_t)(playing_mask & ~(1u << ch));
    out8(0x04F8, (uint8_t)~playing_mask);

    out8(0x04F7, (uint8_t)(0xC0u | ch)); /* select channel, sound enabled */
    out8(0x04F0, 0xFF);                   /* envelope */
    out8(0x04F1, 0xFF);                   /* pan left/right */
    out8(0x04F2, (uint8_t)(p->step & 0xFF));
    out8(0x04F3, (uint8_t)(p->step >> 8));
    out8(0x04F4, (uint8_t)(p->loop_start & 0xFF));
    out8(0x04F5, (uint8_t)(p->loop_start >> 8));
    out8(0x04F6, (uint8_t)p->start_page);

    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    voice_handle[ch] = (int16_t)generation;
    voice_asset[ch] = (uint8_t)index;
    voice_active[ch] = 1;

    playing_mask = (uint8_t)(playing_mask | (1u << ch));
    out8(0x04F8, (uint8_t)~playing_mask);
    return voice_handle[ch];
}

bool hal_load_sound(uint16_t id, const char* path) {
    (void)path; return console_audio_load(id, ASSET_SOUND);
}
bool hal_load_music(uint16_t id, const char* path) {
    (void)path; return console_audio_load(id, ASSET_MUSIC);
}
void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }
void hal_stop_sound_effects(void) { stop_type(ASSET_SOUND); }
void hal_stop_music(void) { stop_type(ASSET_MUSIC); }
void hal_unload_all_sounds(void) {
    unsigned i;
    for (i = 0; i < CONSOLE_PCM_COUNT; i++)
        if (fmtowns_pcm[i].type == ASSET_SOUND) console_audio_unload(fmtowns_pcm[i].id, ASSET_SOUND);
}
void hal_unload_all_music(void) {
    unsigned i;
    for (i = 0; i < CONSOLE_PCM_COUNT; i++)
        if (fmtowns_pcm[i].type == ASSET_MUSIC) console_audio_unload(fmtowns_pcm[i].id, ASSET_MUSIC);
}
void hal_stop_sound_handle(int16_t h) {
    unsigned ch;
    for (ch = 0; ch < 8; ch++)
        if (voice_active[ch] && voice_handle[ch] == h) stop_channel(ch);
}
void hal_pause_sound_handle(int16_t h) { (void)h; }
void hal_stop_music_handle(int16_t h) { hal_stop_sound_handle(h); }
void hal_pause_music_handle(int16_t h) { (void)h; }
