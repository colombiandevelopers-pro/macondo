/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Native 3DO AudioFolio tone driver. GPL-2.0.
 * The build converts each declared .m8t score to frequencies. Two square.dsp
 * synthesis oscillators (music and SFX) are mixed by mixer2x2.dsp to the DAC;
 * TweakKnob sets the 16.16 Hz frequency and amplitude of each square wave. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <string.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#ifdef MACONDO_HAS_VIDEO
#include "../common/video.h"
#include "mem.h"
#endif
#include "../../vm/bytecode.h"
#include "game_console_audio.h"

#include "audio.h"
#include "types.h"
#include "tags.h"

#ifdef MACONDO_HAS_VIDEO
#define VID_STREAM_FRAMES 8192
#define VID_STREAM_RATE   16000
#define VID_STREAM_BYTES  (VID_STREAM_FRAMES * 2)
/* varmono16.dsp: 0x8000 = 44100 Hz; 16000 Hz = (16000 * 32768) / 44100. */
#define VID_STREAM_DSP_RATE ((VID_STREAM_RATE * 32768) / 44100)
#endif

static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static Item mixer_ins = -1;
static Item music_ins = -1, sfx_ins = -1;
static Item music_freq = -1, music_amp = -1;
static Item sfx_freq = -1, sfx_amp = -1;
#ifdef MACONDO_HAS_VIDEO
static Item vid_ins = -1;
static Item vid_g2l = -1, vid_g2r = -1;
static Item vid_smp[2] = { -1, -1 };
static Item vid_att[2] = { -1, -1 };
static Item vid_cue[2] = { -1, -1 };
static int32 vid_sig[2] = { 0, 0 };
static int16 *vid_buf[2] = { NULL, NULL };
static int16 vid_mix[VID_STREAM_FRAMES * 2];
static uint8_t vid_started = 0;
static uint32_t vid_filled_samples;
static uint8_t vid_active_slot;
static uint8_t vid_clock_enabled;
static uint32_t vid_clock_last;

static void vid_fill_buf(int slot) {
    int i;
    if (!vid_buf[slot]) return;
    memset(vid_mix, 0, sizeof(vid_mix));
    macondo_video_audio_mix(vid_mix, VID_STREAM_FRAMES, VID_STREAM_RATE);
    for (i = 0; i < VID_STREAM_FRAMES; i++) {
        vid_buf[slot][i] = vid_mix[i * 2];
    }
    vid_filled_samples += VID_STREAM_FRAMES;
}

static void vid_stream_stop(void) {
    if (!vid_started) return;
    if (vid_ins >= 0) ReleaseInstrument(vid_ins, NULL);
    vid_started = 0;
    vid_clock_enabled = 0;
    vid_active_slot = 0;
    vid_filled_samples = 0;
    vid_clock_last = 0;
}

void macondo_3do_audio_clock(void) {
    uint32_t base, off, pos;
    int32_t w;
    if (!vid_clock_enabled || !vid_started || vid_att[vid_active_slot] < 0) return;
    base = vid_filled_samples > 2u * VID_STREAM_FRAMES
        ? vid_filled_samples - 2u * VID_STREAM_FRAMES : 0u;
    w = WhereAttachment(vid_att[vid_active_slot]);
    if (w < 0 || (uint32_t)w >= (uint32_t)VID_STREAM_BYTES) off = 0u;
    else off = (uint32_t)w >> 1;
    if (off > VID_STREAM_FRAMES) off = VID_STREAM_FRAMES;
    pos = base + off;
    if (pos < vid_clock_last) pos = vid_clock_last;
    vid_clock_last = pos;
    macondo_video_set_clock_samples(pos);
}
#endif

static void osc_write(Item freq_knob, Item amp_knob, uint16_t hz, uint8_t volume) {
    if (!ready) return;
    if (!hz || !volume) {
        if (amp_knob >= 0) TweakKnob(amp_knob, 0);
        return;
    }
    if (freq_knob >= 0) TweakKnob(freq_knob, (int32)((uint32_t)hz << 16));
    if (amp_knob >= 0) TweakKnob(amp_knob, (int32)((uint32_t)volume << 8));
}

bool console_audio_platform_init(void) {
    int i;
    if (ready) return true;
    if (!console_disc_tones_init()) return false;
    if (OpenAudioFolio() < 0) return false;
    mixer_ins = LoadInstrument("mixer4x2.dsp", 0, 100);
    if (mixer_ins < 0) mixer_ins = LoadInstrument("mixer2x2.dsp", 0, 100);
    music_ins = LoadInstrument("square.dsp", 0, 100);
    sfx_ins = LoadInstrument("square.dsp", 0, 100);
    if (mixer_ins < 0 || music_ins < 0 || sfx_ins < 0) goto fail;
    music_freq = GrabKnob(music_ins, "Frequency");
    music_amp = GrabKnob(music_ins, "Amplitude");
    sfx_freq = GrabKnob(sfx_ins, "Frequency");
    sfx_amp = GrabKnob(sfx_ins, "Amplitude");
    if (music_freq < 0 || music_amp < 0 || sfx_freq < 0 || sfx_amp < 0) goto fail;
    {
        Item g0l = GrabKnob(mixer_ins, "LeftGain0");
        Item g0r = GrabKnob(mixer_ins, "RightGain0");
        Item g1l = GrabKnob(mixer_ins, "LeftGain1");
        Item g1r = GrabKnob(mixer_ins, "RightGain1");
        if (g0l >= 0) TweakKnob(g0l, 0x4000);
        if (g0r >= 0) TweakKnob(g0r, 0x4000);
        if (g1l >= 0) TweakKnob(g1l, 0x5000);
        if (g1r >= 0) TweakKnob(g1r, 0x5000);
    }
    if (ConnectInstruments(music_ins, "Output", mixer_ins, "Input0") < 0) goto fail;
    if (ConnectInstruments(sfx_ins, "Output", mixer_ins, "Input1") < 0) goto fail;
#ifdef MACONDO_HAS_VIDEO
    vid_ins = LoadInstrument("varmono16.dsp", 0, 100);
    if (vid_ins >= 0) {
        if (ConnectInstruments(vid_ins, "Output", mixer_ins, "Input2") >= 0) {
            vid_g2l = GrabKnob(mixer_ins, "LeftGain2");
            vid_g2r = GrabKnob(mixer_ins, "RightGain2");
            for (i = 0; i < 2; i++) {
                vid_buf[i] = (int16 *)AllocMem(VID_STREAM_BYTES, MEMTYPE_AUDIO);
                if (!vid_buf[i]) break;
                memset(vid_buf[i], 0, VID_STREAM_BYTES);
                vid_smp[i] = CreateSampleVA(AF_TAG_ADDRESS, vid_buf[i],
                                            AF_TAG_WIDTH, 2,
                                            AF_TAG_CHANNELS, 1,
                                            AF_TAG_FRAMES, VID_STREAM_FRAMES,
                                            TAG_END);
                vid_cue[i] = CreateCue(NULL);
                if (vid_smp[i] >= 0 && vid_cue[i] >= 0) {
                    TagArg att_tags[2];
                    vid_att[i] = AttachSample(vid_ins, vid_smp[i], 0);
                    if (vid_att[i] >= 0) {
                        att_tags[0].ta_Tag = AF_TAG_SET_FLAGS;
                        att_tags[0].ta_Arg = (void *)(uintptr_t)AF_ATTF_NOAUTOSTART;
                        att_tags[1].ta_Tag = TAG_END;
                        att_tags[1].ta_Arg = NULL;
                        SetAudioItemInfo(vid_att[i], att_tags);
                    }
                    vid_sig[i] = GetCueSignal(vid_cue[i]);
                }
            }
            if (vid_att[0] >= 0 && vid_att[1] >= 0) {
                LinkAttachments(vid_att[0], vid_att[1]);
                LinkAttachments(vid_att[1], vid_att[0]);
                MonitorAttachment(vid_att[0], vid_cue[0], CUE_AT_END);
                MonitorAttachment(vid_att[1], vid_cue[1], CUE_AT_END);
            }
        }
    }
#endif
    TweakKnob(music_amp, 0);
    TweakKnob(sfx_amp, 0);
    StartInstrument(mixer_ins, NULL);
    StartInstrument(music_ins, NULL);
    StartInstrument(sfx_ins, NULL);
    for (i = 0; i < (int)sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    ready = true;
    return true;
fail:
    if (mixer_ins >= 0) UnloadInstrument(mixer_ins);
    if (music_ins >= 0) UnloadInstrument(music_ins);
    if (sfx_ins >= 0) UnloadInstrument(sfx_ins);
    mixer_ins = music_ins = sfx_ins = -1;
    CloseAudioFolio();
    return false;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
#ifdef MACONDO_HAS_VIDEO
    vid_stream_stop();
#endif
    osc_write(music_freq, music_amp, 0, 0);
    osc_write(sfx_freq, sfx_amp, 0, 0);
    StopInstrument(music_ins, NULL);
    StopInstrument(sfx_ins, NULL);
    StopInstrument(mixer_ins, NULL);
    ready = false;
}

void console_audio_initialize(void) {
    ready = console_audio_platform_init();
}

void console_audio_shutdown(void) {
    console_audio_platform_shutdown();
}

static int find_asset(uint16_t id, uint8_t type) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].id == id && console_tones[i].type == type) return i;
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
    if (music_index == index) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
    if (sfx_index == index) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

static int16_t play_asset(uint16_t id, uint8_t type) {
    int index = find_asset(id, type);
    const Maco3doTone *tone;
    if (!ready || index < 0) return -1;
    tone = &console_tones[index];
    if (!tone->count) return -1;
    generation = generation >= 32767u ? 1u : (uint16_t)(generation + 1u);
    if (type == ASSET_MUSIC) {
        music_index = (int16_t)index;
        music_pos = 0;
        music_left = tone->frames[0];
        music_handle = (int16_t)generation;
        osc_write(music_freq, music_amp, tone->freqs[0], 48);
        return music_handle;
    }
    sfx_index = (int16_t)index;
    sfx_pos = 0;
    sfx_left = tone->frames[0];
    sfx_handle = (int16_t)generation;
    osc_write(sfx_freq, sfx_amp, tone->freqs[0], 64);
    return sfx_handle;
}

void console_audio_platform_pump(void) {
    if (!ready) return;
    if (music_index >= 0) {
        const Maco3doTone *tone = &console_tones[music_index];
        if (music_left > 0) music_left--;
        if (!music_left) {
            music_pos++;
            if (music_pos >= tone->count) {
                if (tone->loop) music_pos = 0;
                else { music_index = -1; music_handle = 0; osc_write(music_freq, music_amp, 0, 0); }
            }
            if (music_index >= 0) {
                music_left = tone->frames[music_pos];
                osc_write(music_freq, music_amp, tone->freqs[music_pos], 48);
            }
        }
    }
    if (sfx_index >= 0) {
        const Maco3doTone *tone = &console_tones[sfx_index];
        if (sfx_left > 0) sfx_left--;
        if (!sfx_left) {
            sfx_pos++;
            if (sfx_pos >= tone->count) {
                sfx_index = -1; sfx_handle = 0;
                osc_write(sfx_freq, sfx_amp, 0, 0);
            } else {
                sfx_left = tone->frames[sfx_pos];
                osc_write(sfx_freq, sfx_amp, tone->freqs[sfx_pos], 64);
            }
        }
    }
#ifdef MACONDO_HAS_VIDEO
    if (vid_ins >= 0 && vid_att[0] >= 0 && vid_att[1] >= 0) {
        if (!macondo_video_is_active()) {
            vid_stream_stop();
        } else if (!vid_started) {
            TagArg tags[3];
            vid_filled_samples = 0u;
            vid_active_slot = 0u;
            vid_clock_last = 0u;
            vid_fill_buf(0);
            vid_fill_buf(1);
            tags[0].ta_Tag = AF_TAG_AMPLITUDE;
            tags[0].ta_Arg = (void *)0x7FFF;
            tags[1].ta_Tag = AF_TAG_RATE;
            tags[1].ta_Arg = (void *)VID_STREAM_DSP_RATE;
            tags[2].ta_Tag = TAG_END;
            tags[2].ta_Arg = NULL;
            StartInstrument(vid_ins, tags);
            StartAttachment(vid_att[0], NULL);
            if (vid_g2l >= 0) TweakKnob(vid_g2l, 0x7000);
            if (vid_g2r >= 0) TweakKnob(vid_g2r, 0x7000);
            vid_clock_enabled = 1u;
            vid_started = 1;
        } else {
            int32 hit = GetCurrentSignals() & (vid_sig[0] | vid_sig[1]);
            while (hit) {
                int32 got = WaitSignal(hit);
                if (got & vid_sig[0]) {
                    vid_active_slot = 1u;
                    vid_fill_buf(0);
                }
                if (got & vid_sig[1]) {
                    vid_active_slot = 0u;
                    vid_fill_buf(1);
                }
                hit = GetCurrentSignals() & (vid_sig[0] | vid_sig[1]);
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

void hal_stop_sound_effects(void) {
    if (sfx_index >= 0) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

void hal_stop_music(void) {
    if (music_index >= 0) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
}

void hal_unload_all_sounds(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_SOUND)
            console_audio_unload(console_tones[i].id, ASSET_SOUND);
}

void hal_unload_all_music(void) {
    int i;
    for (i = 0; i < CONSOLE_TONE_COUNT; i++)
        if (console_tones[i].type == ASSET_MUSIC)
            console_audio_unload(console_tones[i].id, ASSET_MUSIC);
}

void hal_stop_sound_handle(int16_t handle) {
    if (handle && sfx_handle == handle) {
        sfx_index = -1; sfx_handle = 0;
        osc_write(sfx_freq, sfx_amp, 0, 0);
    }
}

void hal_pause_sound_handle(int16_t handle) { (void)handle; }

void hal_stop_music_handle(int16_t handle) {
    if (handle && music_handle == handle) {
        music_index = -1; music_handle = 0;
        osc_write(music_freq, music_amp, 0, 0);
    }
}

void hal_pause_music_handle(int16_t handle) { (void)handle; }
