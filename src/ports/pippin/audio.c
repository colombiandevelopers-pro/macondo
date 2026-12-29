/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Pippin tone driver on the AWACS codec, driven directly (no Sound
 * Manager). Two square-wave voices (music, effect) are mixed into 16-bit
 * stereo at 22050 Hz and streamed by Grand Central's audio-out DBDMA channel
 * from a ring of SEGMENTS buffers: one OUTPUT_MORE command per segment, the
 * last one branching back to the first, no interrupts. Every frame the pump
 * reads the channel's command pointer and refills the segments that have
 * finished playing. The game loop advances the .m8t notes once per frame,
 * like the GP32 driver whose Gp32Tone tables this port shares.
 * Register layout and the DBDMA command format follow Apple's Grand Central
 * / DBDMA documentation (registers and commands are little-endian).
 * GPL-2.0. */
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
#include "machine.h"

#define SAMPLE_RATE 22050u
#define RATE_ID 2u                  /* AWACS rate table: 44100, 29400, 22050, ... */
#define SEGMENTS 4u
#define SEG_FRAMES 512u             /* 23 ms per segment */
#define PHASE_PER_HZ 194783u        /* 2^32 / 22050 */
#define MUSIC_LEVEL 0x0C00
#define SFX_LEVEL 0x1000

typedef struct {
    uint8_t req_count[2], cmd_bits, cmd_key;
    uint8_t address[4], cmd_arg[4], res_count[2], xfer_status[2];
} DbdmaCmd;

static int16_t ring[SEGMENTS][SEG_FRAMES * 2] __attribute__((aligned(32)));
static DbdmaCmd program[SEGMENTS] __attribute__((aligned(16)));
static uint32_t phase[2], step[2];
static int16_t level[2];
static unsigned next_fill;
static uint8_t loaded[CONSOLE_TONE_COUNT + 1];
static int16_t music_index = -1, sfx_index = -1;
static uint16_t music_pos, music_left, sfx_pos, sfx_left;
static int16_t music_handle, sfx_handle;
static uint16_t generation;
static bool ready;
static uint8_t voice_lg[2] = { 255, 255 }, voice_rg[2] = { 255, 255 };
static uint8_t pip_reverb;
static int16_t pip_rev_l[1024], pip_rev_r[1024];
static unsigned pip_rev_pos;

static void put_le16(uint8_t *p, uint32_t v) { p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); }
static void put_le32(uint8_t *p, uint32_t v) {
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8); p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

static void synth(unsigned seg) {
    int16_t *out = ring[seg];
    for (unsigned i = 0; i < SEG_FRAMES; i++) {
        int32_t sl = 0, sr = 0;
        for (unsigned v = 0; v < 2; v++) {
            if (!step[v]) continue;
            phase[v] += step[v];
            int32_t s = (phase[v] & 0x80000000u) ? -level[v] : level[v];
            sl += (s * voice_lg[v]) >> 8;
            sr += (s * voice_rg[v]) >> 8;
        }
        if (pip_reverb) {
            int32_t dl = pip_rev_l[pip_rev_pos], dr = pip_rev_r[pip_rev_pos];
            sl += (dl * pip_reverb) >> 8;
            sr += (dr * pip_reverb) >> 8;
            if (sl > 32767) sl = 32767; else if (sl < -32768) sl = -32768;
            if (sr > 32767) sr = 32767; else if (sr < -32768) sr = -32768;
            pip_rev_l[pip_rev_pos] = (int16_t)((sl + (dl >> 1)) >> 1);
            pip_rev_r[pip_rev_pos] = (int16_t)((sr + (dr >> 1)) >> 1);
            pip_rev_pos = (pip_rev_pos + 1u) & 1023u;
        }
        out[2 * i] = (int16_t)sl;                 /* big-endian samples, left */
        out[2 * i + 1] = (int16_t)sr;             /* right */
    }
#ifdef MACONDO_HAS_VIDEO
    macondo_video_audio_mix(out, SEG_FRAMES, SAMPLE_RATE);
#endif
    cache_flush_range(out, sizeof(ring[0]));
}

static void set_voice(unsigned voice, uint16_t frequency) {
    step[voice] = frequency && frequency < SAMPLE_RATE / 2 ? (uint32_t)frequency * PHASE_PER_HZ : 0;
}

static void start_note(unsigned voice, const Gp32Tone *tone, uint16_t pos) {
    phase[voice] = 0;
    set_voice(voice, tone->freqs[pos]);
}

static void stop_music_channel(void) { music_index = -1; music_handle = 0; set_voice(0, 0); }
static void stop_sfx_channel(void) { sfx_index = -1; sfx_handle = 0; set_voice(1, 0); }

static unsigned playing_segment(void) {
    uint32_t ptr = mmio_read_le32(GC_AUDIO_OUT_DMA + DBDMA_CMDPTR_LO);
    uint32_t first = (uint32_t)(uintptr_t)&program[0];
    unsigned seg = (ptr - first) / sizeof(DbdmaCmd);
    return seg < SEGMENTS ? seg : 0;
}

bool console_audio_platform_init(void) {
    unsigned i;
    if (ready) return true;
    if (!console_disc_tones_init()) return false;
    for (i = 0; i < sizeof(loaded); i++) loaded[i] = 0;
    music_index = sfx_index = -1;
    music_pos = music_left = sfx_pos = sfx_left = 0;
    music_handle = sfx_handle = 0;
    generation = 0;
    phase[0] = phase[1] = step[0] = step[1] = 0;
    level[0] = MUSIC_LEVEL;
    level[1] = SFX_LEVEL;
    /* the DMA engine reads physical memory: the buffers must be in the
       1:1 mapped first bank */
    if ((uintptr_t)&ring[SEGMENTS] > PIPPIN_DMA_LIMIT || (uintptr_t)&program[SEGMENTS] > PIPPIN_DMA_LIMIT)
        return false;
    mmio_write_le32(GC_AUDIO_OUT_DMA + DBDMA_CONTROL,
                    (uint32_t)(DBDMA_RUN | DBDMA_PAUSE | DBDMA_FLUSH | DBDMA_WAKE) << 16);
    for (i = 0; i < SEGMENTS; i++) {
        DbdmaCmd *c = &program[i];
        put_le16(c->req_count, SEG_FRAMES * 4u);
        c->cmd_bits = i + 1 == SEGMENTS ? 0x0C : 0x00;    /* last: branch always */
        c->cmd_key = 0x00;                                 /* OUTPUT_MORE, key 0 */
        put_le32(c->address, (uint32_t)(uintptr_t)ring[i]);
        put_le32(c->cmd_arg, i + 1 == SEGMENTS ? (uint32_t)(uintptr_t)&program[0] : 0);
        put_le16(c->res_count, 0);
        put_le16(c->xfer_status, 0);
        synth(i);
    }
    cache_flush_range(program, sizeof(program));
    next_fill = 0;
    /* sample rate in bits 8-10; 0x11 selects the input and output subframes
       the way Mac OS and Linux program the AWACS */
    mmio_write_le32(GC_AWACS + AWACS_SOUND_CTRL, (RATE_ID << 8) | 0x11u);
    mmio_write_le32(GC_AUDIO_OUT_DMA + DBDMA_CMDPTR_HI, 0);
    mmio_write_le32(GC_AUDIO_OUT_DMA + DBDMA_CMDPTR_LO, (uint32_t)(uintptr_t)&program[0]);
    mmio_write_le32(GC_AUDIO_OUT_DMA + DBDMA_CONTROL,
                    ((uint32_t)(DBDMA_RUN | DBDMA_WAKE) << 16) | DBDMA_RUN | DBDMA_WAKE);
    ready = true;
    return ready;
}

void console_audio_platform_shutdown(void) {
    if (!ready) return;
    mmio_write_le32(GC_AUDIO_OUT_DMA + DBDMA_CONTROL,
                    (uint32_t)(DBDMA_RUN | DBDMA_PAUSE | DBDMA_FLUSH | DBDMA_WAKE) << 16);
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
    /* refill every segment the DMA has finished with */
    unsigned playing = playing_segment();
    while (next_fill != playing) {
        synth(next_fill);
        next_fill = (next_fill + 1u) % SEGMENTS;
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
    if (!handle || handle == music_handle) { voice_lg[0] = lg; voice_rg[0] = rg; }
    if (!handle || handle == sfx_handle)   { voice_lg[1] = lg; voice_rg[1] = rg; }
}

void hal_set_audio_pan(int16_t handle, int16_t pan) { console_audio_set_pan(handle, pan); }

void console_audio_set_reverb(uint8_t depth) {
    pip_reverb = depth > 200u ? 200u : depth;
}

void hal_set_reverb(uint8_t depth) { console_audio_set_reverb(depth); }
