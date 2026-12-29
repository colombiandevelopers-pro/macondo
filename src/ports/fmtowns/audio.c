/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native FM Towns RF5C68 PCM driver. GPL-2.0.
 * The builder packs every PCM asset as 8-bit sign-magnitude samples into one
 * 64 KiB wave RAM image; playback uses channels 0-5 for effects and channel 7
 * for music (looping at the asset start; one-shots park on their end marker). */
#include <string.h>
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#include "../common/console_backend.h"
#endif
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define SFX_CHANNELS 6u
#define MUSIC_CHANNEL 7u
#define VIDEO_CHANNEL 6u
#define VIDEO_RING_BASE 0x8000u
#define VIDEO_RING_LEN  32767u /* 0x8000..0xFFFE, 0xFFFF holds 0xFF loop marker */
#define VIDEO_RATE      11025u
#define VIDEO_STEP      0x043Cu /* (11025 * 2048 * 384 + 4e6) / 8e6 */

static uint8_t loaded[CONSOLE_PCM_COUNT + 1];
static uint8_t playing_mask;
static uint8_t next_sfx;
static int16_t voice_handle[8];
static uint8_t voice_asset[8];
static uint8_t voice_active[8];
static uint8_t voice_pan[8]; /* RF5C68 reg 0x04F1: high nibble R, low nibble L */
static uint16_t generation;
static bool ready;

static uint8_t fmt_pan_reg(int16_t pan) {
    int l = 15, r = 15;
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    if (pan < 0) r = (15 * (100 + pan)) / 100;
    else if (pan > 0) l = (15 * (100 - pan)) / 100;
    return (uint8_t)(((r & 0x0F) << 4) | (l & 0x0F));
}
static inline void out8(uint16_t port, uint8_t value) {
    __asm__ volatile("outb %0,%1" : : "a"(value), "Nd"(port) : "memory");
}

static inline uint16_t in16(uint16_t port) {
    uint16_t value;
    __asm__ volatile("inw %1,%0" : "=a"(value) : "Nd"(port) : "memory");
    return value;
}

#ifdef MACONDO_HAS_VIDEO
static uint8_t vid_stream_on;
static uint16_t vid_last_us;
static uint32_t vid_play_frac;
static uint32_t vid_play_total;
static uint32_t vid_wr_total;
static int16_t vid_mix[512 * 2];

static uint8_t fmt_pcm_to_sm(int16_t s) {
    int v = s >> 6;
    if (v >= 0) return (uint8_t)(0x80u | (unsigned)(v > 126 ? 126 : v));
    v = -v;
    return (uint8_t)(v > 127 ? 127 : v);
}

void fmt_audio_tick(void) {
    uint16_t now_us, du;
    uint32_t adv;
    if (!vid_stream_on) return;
    now_us = in16(0x0026);
    du = (uint16_t)(now_us - vid_last_us);
    vid_last_us = now_us;
    /* FM Towns 0x0026 ticks at 1 MHz (1 us); 11025 / 1000000 = 441 / 40000. */
    vid_play_frac += (uint32_t)du * 441u;
    adv = vid_play_frac / 40000u;
    vid_play_frac %= 40000u;
    vid_play_total += adv;
}

static void fmt_write_ring(uint32_t pos, uint32_t count) {
    volatile uint8_t* window = (volatile uint8_t*)0xC2200000u;
    uint8_t cur_bank = 0xFFu;
    while (count > 0u) {
        uint32_t chunk = count < 512u ? count : 512u;
        uint32_t i = 0u;
        memset(vid_mix, 0, chunk * 2u * sizeof(int16_t));
        macondo_video_audio_mix(vid_mix, chunk, VIDEO_RATE);
        fmt_audio_tick();
        while (i < chunk) {
            uint32_t addr = VIDEO_RING_BASE + pos;
            uint8_t bank = (uint8_t)(addr >> 12);
            uint32_t off = addr & 0x0FFFu;
            uint32_t run = 4096u - off;
            uint32_t left_ring = VIDEO_RING_LEN - pos;
            uint32_t left_chunk = chunk - i;
            uint32_t k;
            if (run > left_ring) run = left_ring;
            if (run > left_chunk) run = left_chunk;
            if (bank != cur_bank) {
                out8(0x04F7, (uint8_t)(0x80u | bank));
                cur_bank = bank;
            }
            for (k = 0u; k < run; k++) {
                window[off + k] = fmt_pcm_to_sm(vid_mix[(i + k) * 2u]);
            }
            i += run;
            pos += run;
            if (pos >= VIDEO_RING_LEN) pos = 0u;
        }
        fmt_audio_tick();
        count -= chunk;
    }
}

static void fmt_video_audio_stop(void) {
    if (!vid_stream_on) return;
    vid_stream_on = 0u;
    playing_mask = (uint8_t)(playing_mask & ~(1u << VIDEO_CHANNEL));
    out8(0x04F8, (uint8_t)~playing_mask);
}
#endif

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

static uint8_t fmt_wave_buf[4096];
extern int macondo_fmtowns_read_range(const char* name, unsigned offset, void* buffer, unsigned size);

bool console_audio_platform_init(void) {
    volatile uint8_t* window = (volatile uint8_t*)0xC2200000u;
    unsigned bank, i, ch;
    if (ready) return true;
    out8(0x04F8, 0xFF);
    out8(0x04EA, 0x00);
    out8(0x04F7, 0x00); /* stop chip and select wave bank 0 */
    for (bank = 0; bank < 16; bank++) {
        if (!macondo_fmtowns_read_range("AUDIO.BIN", bank * 4096u, fmt_wave_buf, 4096u))
            memset(fmt_wave_buf, 0xFF, sizeof(fmt_wave_buf));
        out8(0x04F7, (uint8_t)bank);
        for (i = 0; i < 4096; i++) window[i] = fmt_wave_buf[i];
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
        voice_pan[ch] = 0xFF;
    }
    ready = true;
    return true;
}

void console_audio_platform_shutdown(void) {
#ifdef MACONDO_HAS_VIDEO
    fmt_video_audio_stop();
#endif
    out8(0x04F8, 0xFF);
    out8(0x04F7, 0x00);
    out8(0x04D5, 0x00);
    out8(0x04EC, 0x00);
    ready = false;
}

void console_audio_platform_pump(void) {
#ifdef MACONDO_HAS_VIDEO
    volatile uint8_t* window = (volatile uint8_t*)0xC2200000u;
    uint32_t behind;
    if (!ready) return;
    if (!macondo_video_is_active()) {
        fmt_video_audio_stop();
        return;
    }
    if (!vid_stream_on) {
        /* Place 0xFF loop marker at 0xFFFF and prefill the 32 KiB ring. */
        out8(0x04F7, 0x8Fu);
        window[0x0FFFu] = 0xFFu;
        fmt_write_ring(0u, VIDEO_RING_LEN);
        vid_wr_total = 0u;
        vid_play_total = 0u;
        vid_play_frac = 0u;
        vid_last_us = in16(0x0026);
        playing_mask = (uint8_t)(playing_mask & ~(1u << VIDEO_CHANNEL));
        out8(0x04F8, (uint8_t)~playing_mask);
        out8(0x04F7, (uint8_t)(0xC0u | VIDEO_CHANNEL));
        out8(0x04F0, 0xFFu);
        out8(0x04F1, 0xFFu);
        out8(0x04F2, (uint8_t)(VIDEO_STEP & 0xFFu));
        out8(0x04F3, (uint8_t)(VIDEO_STEP >> 8));
        out8(0x04F4, (uint8_t)(VIDEO_RING_BASE & 0xFFu));
        out8(0x04F5, (uint8_t)(VIDEO_RING_BASE >> 8));
        out8(0x04F6, (uint8_t)(VIDEO_RING_BASE >> 8));
        playing_mask = (uint8_t)(playing_mask | (1u << VIDEO_CHANNEL));
        out8(0x04F8, (uint8_t)~playing_mask);
        vid_stream_on = 1u;
        return;
    }
    fmt_audio_tick();
    /* Refill samples already played (monotonic diff prevents modulo-ring wrap loss). */
    behind = vid_play_total - vid_wr_total;
    if (behind >= 256u) {
        if (behind > VIDEO_RING_LEN) {
            /* Fell more than one full ring behind: re-sync cleanly without stalling. */
            vid_wr_total = vid_play_total - VIDEO_RING_LEN;
            behind = VIDEO_RING_LEN;
        }
        if (behind > 8192u) behind = 8192u;
        fmt_write_ring(vid_wr_total % VIDEO_RING_LEN, behind);
        vid_wr_total += behind;
    }
    fmt_audio_tick();
#endif
}

void console_audio_initialize(void) {
    unsigned i;
    for (i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    if (ready) console_audio_platform_shutdown();
}

void console_audio_update(void) { console_audio_platform_pump(); }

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
    out8(0x04F1, voice_pan[ch]);          /* pan left/right */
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

void console_audio_set_pan(int16_t handle, int16_t pan) {
    uint8_t reg = fmt_pan_reg(pan);
    unsigned ch;
    for (ch = 0; ch < 8; ch++) {
        if (!handle || (voice_active[ch] && voice_handle[ch] == handle)) {
            voice_pan[ch] = reg;
            if (ready && voice_active[ch]) {
                out8(0x04F7, (uint8_t)(0xC0u | ch));
                out8(0x04F1, reg);
            }
        }
    }
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }
