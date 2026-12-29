/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native PC-FX SoundBox PSG tone driver. GPL-2.0.
 * The build converts each declared .m8t score to frequencies; channel 0 plays
 * looping music and channel 1 plays one-shot SFX.  All six channels get the
 * same 5-bit square waveform; the PSG frequency formula is n = 111875 / hz. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
extern void pcfx_kram_write_halfwords(uint32_t kram_hw_addr, const uint16_t *src, unsigned count);
extern void pcfx_king_write16(unsigned reg, uint16_t value);
extern void pcfx_king_write32(unsigned reg, uint32_t value);
extern uint16_t pcfx_king_read16(unsigned reg);
#endif
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#define PSG_CHANNEL (*(volatile uint8_t *)0x80000100u)
#define PSG_MAINVOL (*(volatile uint8_t *)0x80000102u)
#define PSG_FREQL   (*(volatile uint8_t *)0x80000104u)
#define PSG_FREQH   (*(volatile uint8_t *)0x80000106u)
#define PSG_VOLUME  (*(volatile uint8_t *)0x80000108u)
#define PSG_BALANCE (*(volatile uint8_t *)0x8000010Au)
#define PSG_WAVE    (*(volatile uint8_t *)0x8000010Cu)
#ifdef MACONDO_HAS_VIDEO
/* HuC6230 SoundBox ADPCM control/volume registers (stride 2). */
#define SB_ADPCM_CTRL (*(volatile uint8_t *)0x80000114u)
#define SB_ADPCM_CH0L (*(volatile uint8_t *)0x80000116u)
#define SB_ADPCM_CH0R (*(volatile uint8_t *)0x80000118u)
/* KRAM halfword region 0x10000..0x13FFF = 16,384 halfwords (32 KiB = 65,536
 * 4-bit ADPCM samples = ~4.16 s ring @ 15,734 Hz). */
#define FX_ADPCM_KRAM_BASE 0x10000u
#define FX_ADPCM_KRAM_HW   16384u
#define FX_ADPCM_HALF_HW   (FX_ADPCM_KRAM_HW / 2u)
#define FX_ADPCM_RING_SAMP (FX_ADPCM_KRAM_HW * 4u)
#define FX_ADPCM_RATE      15734u
#endif

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
#ifdef MACONDO_HAS_VIDEO
/* Standard 49-step OKI/MSM5205/PC-FX ADPCM step table (12-bit scaled). */
static const int16_t oki_step[49] = {
    16, 17, 19, 21, 23, 25, 28, 31, 34, 37,
    41, 45, 50, 55, 60, 66, 73, 80, 88, 97,
    107, 118, 130, 143, 157, 173, 190, 209, 230, 253,
    279, 307, 337, 371, 408, 449, 494, 544, 598, 658,
    724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552
};
static const int8_t oki_idx[8] = { -1, -1, -1, -1, 2, 4, 6, 8 };

static uint8_t fx_adpcm_on;
static uint8_t fx_hw_status_seen;
static int32_t fx_adpcm_pred;
static int fx_adpcm_si;
static uint32_t fx_wr_hw;
static uint32_t fx_play_hw;
static uint32_t fx_play_frac;
static uint32_t fx_refill_left;
static uint16_t fx_last_vbl;
static uint16_t fx_wait_vbl;
static int16_t fx_mix[512 * 2];
static uint16_t fx_hw_buf[128];

static uint8_t oki_encode_sample(int16_t s16) {
    int32_t target = (int32_t)s16 >> 2; /* boosted 12-bit signed (-2048..2047) */
    if (target > 2047) target = 2047;
    if (target < -2048) target = -2048;
    int32_t step = oki_step[fx_adpcm_si];
    int32_t diff = target - fx_adpcm_pred;
    uint8_t nib = 0u;
    int32_t delta = step >> 3;
    if (diff < 0) { nib |= 8u; diff = -diff; }
    if (diff >= step) { nib |= 4u; diff -= step; delta += step; }
    if (diff >= (step >> 1)) { nib |= 2u; diff -= (step >> 1); delta += (step >> 1); }
    if (diff >= (step >> 2)) { nib |= 1u; delta += (step >> 2); }
    if (nib & 8u) fx_adpcm_pred -= delta;
    else fx_adpcm_pred += delta;
    if (fx_adpcm_pred > 2047) fx_adpcm_pred = 2047;
    if (fx_adpcm_pred < -2048) fx_adpcm_pred = -2048;
    fx_adpcm_si += oki_idx[nib & 7u];
    if (fx_adpcm_si < 0) fx_adpcm_si = 0;
    if (fx_adpcm_si > 48) fx_adpcm_si = 48;
    return nib;
}

static void fx_adpcm_fill(uint32_t hw_count) {
    while (hw_count > 0u) {
        uint32_t chunk = hw_count < 128u ? hw_count : 128u;
        uint32_t avail_end = FX_ADPCM_KRAM_HW - fx_wr_hw;
        if (chunk > avail_end) chunk = avail_end;
        memset(fx_mix, 0, chunk * 4u * 2u * sizeof(int16_t));
        macondo_video_audio_mix(fx_mix, chunk * 4u, FX_ADPCM_RATE);
        for (uint32_t i = 0u; i < chunk; i++) {
            uint8_t n0 = oki_encode_sample(fx_mix[(i * 4u + 0u) * 2u]);
            uint8_t n1 = oki_encode_sample(fx_mix[(i * 4u + 1u) * 2u]);
            uint8_t n2 = oki_encode_sample(fx_mix[(i * 4u + 2u) * 2u]);
            uint8_t n3 = oki_encode_sample(fx_mix[(i * 4u + 3u) * 2u]);
            fx_hw_buf[i] = (uint16_t)(n0 | (n1 << 4) | (n2 << 8) | (n3 << 12));
        }
        pcfx_kram_write_halfwords(FX_ADPCM_KRAM_BASE + fx_wr_hw, fx_hw_buf, chunk);
        fx_wr_hw += chunk;
        if (fx_wr_hw >= FX_ADPCM_KRAM_HW) fx_wr_hw = 0u;
        hw_count -= chunk;
    }
}

static void fx_adpcm_stop(void) {
    if (!fx_adpcm_on) return;
    fx_adpcm_on = 0u;
    pcfx_king_write16(0x50u, 0x00u);
    SB_ADPCM_CH0L = 0u;
    SB_ADPCM_CH0R = 0u;
}
#endif

static void psg_select(unsigned channel) {
    PSG_CHANNEL = (uint8_t)(channel & 7u);
}

static void psg_volume(uint8_t volume, uint8_t on) {
    PSG_VOLUME = (uint8_t)((volume & 31u) | (on ? 0x80u : 0u));
}

static void silence_channel(unsigned channel) {
    psg_select(channel);
    psg_volume(0, 0);
}

static void start_note(unsigned channel, const PcfxTone *tone, uint16_t pos, uint8_t volume) {
    uint16_t hz = tone->freqs[pos];
    psg_select(channel);
    if (!hz) {
        psg_volume(0, 0);
        return;
    }
    /* Channel base clock 3.58 MHz / 32 = 111,875 Hz per waveform step. */
    uint32_t div = (111875u + hz / 2u) / hz;
    if (div < 1u) div = 1u;
    if (div > 4095u) div = 4095u;
    PSG_FREQL = (uint8_t)(div & 0xFFu);
    PSG_FREQH = (uint8_t)((div >> 8) & 0x0Fu);
    PSG_BALANCE = 0xFFu; /* full left and right */
    psg_volume(volume, 1);
}

static void stop_music_channel(void) {
    music_index = -1;
    music_handle = 0;
    silence_channel(0);
}

static void stop_sfx_channel(void) {
    sfx_index = -1;
    sfx_handle = 0;
    silence_channel(1);
}

bool console_audio_platform_init(void) {
    if (ready) return true;
    if (!console_disc_tones_init()) return false;
    PSG_MAINVOL = 0xCCu; /* left 12, right 12 */
    for (unsigned ch = 0; ch < 6u; ch++) {
        psg_select(ch);
        PSG_BALANCE = 0xFFu;
        psg_volume(0, 0);
        for (unsigned i = 0; i < 32u; i++)
            PSG_WAVE = (uint8_t)(i < 16u ? 31u : 0u);
    }
    psg_volume(0, 0);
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
#ifdef MACONDO_HAS_VIDEO
    fx_adpcm_stop();
#endif
    silence_channel(0);
    silence_channel(1);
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
    if (music_index == index) stop_music_channel();
    if (sfx_index == index) stop_sfx_channel();
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    if (!ready || index < 0) return -1;
    const PcfxTone *tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        start_note(0, tone, 0, 26);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    start_note(1, tone, 0, 28);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const PcfxTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { stop_music_channel(); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                start_note(0, tone, music_pos, 26);
            }
        }
    }
    if (sfx_index >= 0) {
        const PcfxTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                stop_sfx_channel();
            } else {
                sfx_left = tone->frames[sfx_pos];
                start_note(1, tone, sfx_pos, 28);
            }
        }
    }
#ifdef MACONDO_HAS_VIDEO
    if (!macondo_video_is_active()) {
        fx_adpcm_stop();
        return;
    }
    if (!fx_adpcm_on) {
        fx_adpcm_pred = 0;
        fx_adpcm_si = 0;
        fx_wr_hw = 0u;
        fx_play_hw = 0u;
        fx_play_frac = 0u;
        fx_refill_left = 0u;
        fx_hw_status_seen = 0u;
        fx_wait_vbl = 0u;
        fx_last_vbl = console_clock();
        fx_adpcm_fill(FX_ADPCM_KRAM_HW);
        SB_ADPCM_CTRL = 0x01u; /* 15.73 kHz */
        SB_ADPCM_CH0L = 63u;
        SB_ADPCM_CH0R = 63u;
        (void)pcfx_king_read16(0x53u); /* clear stale ADPCM status flags */
        pcfx_king_write16(0x58u, (uint16_t)(FX_ADPCM_KRAM_BASE >> 8));
        pcfx_king_write32(0x59u, FX_ADPCM_KRAM_BASE + FX_ADPCM_KRAM_HW - 1u);
        pcfx_king_write16(0x5Au, (uint16_t)((FX_ADPCM_KRAM_BASE + FX_ADPCM_HALF_HW) >> 6));
        pcfx_king_write16(0x51u, 0x01u); /* Ch0 ring buffer / loop */
        pcfx_king_write16(0x50u, 0x05u); /* Ch0 play + 15.73 kHz */
        fx_adpcm_on = 1u;
        return;
    }
    {
        uint16_t st = pcfx_king_read16(0x53u);
        if (st & 0x03u) {
            fx_hw_status_seen = 1u;
            /* Bit 1 (intermediate) means playback reached half 1 -> refill half 0.
             * Bit 0 (end) means playback wrapped to half 0 -> refill half 1. */
            if (st & 0x02u) {
                fx_wr_hw = 0u;
                fx_refill_left = FX_ADPCM_HALF_HW;
            }
            if (st & 0x01u) {
                fx_wr_hw = FX_ADPCM_HALF_HW;
                fx_refill_left = FX_ADPCM_HALF_HW;
            }
        }
        if (fx_hw_status_seen) {
            if (fx_refill_left > 0u) {
                uint32_t step = fx_refill_left < 1024u ? fx_refill_left : 1024u;
                fx_adpcm_fill(step);
                fx_refill_left -= step;
            }
        } else {
            uint16_t now_vbl = console_clock();
            uint16_t dv = (uint16_t)(now_vbl - fx_last_vbl);
            fx_last_vbl = now_vbl;
            if (dv > 60u) dv = 60u;
            if (fx_wait_vbl < 150u) fx_wait_vbl = (uint16_t)(fx_wait_vbl + dv);
            fx_play_frac += (uint32_t)dv * FX_ADPCM_RATE;
            uint32_t adv = fx_play_frac / (60u * 4u);
            fx_play_frac %= (60u * 4u);
            fx_play_hw = (fx_play_hw + adv) % FX_ADPCM_KRAM_HW;
            if (fx_wait_vbl >= 150u) {
                uint32_t behind = (fx_play_hw + FX_ADPCM_KRAM_HW - fx_wr_hw) % FX_ADPCM_KRAM_HW;
                if (behind >= 256u) {
                    if (behind > 4096u) behind = 4096u;
                    fx_adpcm_fill(behind);
                }
            }
        }
    }
#endif
}

void console_audio_update(void) {
    console_audio_platform_pump();
}

bool hal_load_sound(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_SOUND);
}

bool hal_load_music(uint16_t id, const char *path) {
    (void)path;
    return console_audio_load(id, ASSET_MUSIC);
}

void hal_play_sound(uint16_t id) { (void)play_asset(id, ASSET_SOUND); }
void hal_play_music(uint16_t id) { (void)play_asset(id, ASSET_MUSIC); }
int16_t hal_play_sound_handle(uint16_t id) { return play_asset(id, ASSET_SOUND); }
int16_t hal_play_music_handle(uint16_t id) { return play_asset(id, ASSET_MUSIC); }

void hal_stop_sound_effects(void) { stop_sfx_channel(); }
void hal_stop_music(void) { stop_music_channel(); }

void hal_unload_all_sounds(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void) {
    for (unsigned i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) stop_sfx_channel();
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) stop_music_channel();
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }

void console_audio_set_pan(int16_t handle, int16_t pan) {
    int l = 15, r = 15;
    uint8_t bal;
    if (pan < -100) pan = -100;
    else if (pan > 100) pan = 100;
    if (pan < 0) r = (15 * (100 + pan)) / 100;
    else if (pan > 0) l = (15 * (100 - pan)) / 100;
    bal = (uint8_t)(((l & 0x0F) << 4) | (r & 0x0F));
    if (!ready) return;
    if (!handle || handle == music_handle) {
        psg_select(0);
        PSG_BALANCE = bal;
    }
    if (!handle || handle == sfx_handle) {
        psg_select(1);
        PSG_BALANCE = bal;
    }
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }
