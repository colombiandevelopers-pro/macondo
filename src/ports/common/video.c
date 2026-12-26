/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Console video playback:
 *  - Streaming MPEG-1 + MP2 (via MIT pl_mpeg) for PS2, Dreamcast, PSP, Xbox,
 *    GameCube, Wii, 3DS, Switch and Android. Streams straight from CD/DVD on
 *    PS2 (libcdvd) and Dreamcast (stdio) using constant RAM (~600 KiB).
 *  - Legacy lite MVID decoder (palette + RLE/XOR-delta) for Saturn, N64 and
 *    any .mvid asset. */
#ifdef MACONDO_HAS_VIDEO

#include "video.h"
#include "game_console_videos.h"
#include <stdlib.h>
#include <string.h>
#if defined(MACONDO_EXTERNAL_ASSET_IO)
extern int macondo_asset_read_file(const char* path, void* buffer, unsigned size);
extern int macondo_asset_read_range(const char* path, unsigned offset, void* buffer, unsigned size);
extern unsigned macondo_asset_file_size(const char* path);
#endif
#if defined(MACONDO_NATIVE_PS2)
#include <malloc.h>
extern int macondo_disc_read_file(const char* path, void* buffer, unsigned size);
extern int macondo_disc_read_range(const char* path, unsigned offset, void* buffer, unsigned size);
extern unsigned macondo_disc_file_size(const char* path);
#endif
#if defined(MACONDO_NATIVE_SATURN)
extern unsigned macondo_saturn_file_size(const char* name);
extern int macondo_saturn_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#endif
#if defined(N64) || MACONDO_TARGET_PORT == 9
extern int macondo_n64_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#define MACONDO_N64_STREAM_VIDEO 1
#endif
#if defined(MACONDO_NATIVE_FMTOWNS)
extern int macondo_fmtowns_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
extern void fmt_audio_tick(void);
#endif
#if defined(MACONDO_NATIVE_PCFX)
extern int macondo_pcfx_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#endif
#if defined(MACONDO_NATIVE_PIPPIN)
extern int macondo_pippin_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#endif
#if defined(MACONDO_NATIVE_3DO)
extern int macondo_3do_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#endif
#if defined(MACONDO_NATIVE_GP32)
extern int macondo_gp32_read_range(const char* name, unsigned offset, void* buffer, unsigned size);
#endif
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
#include <stdio.h>
#endif
#if defined(MACONDO_NATIVE_NDS)
#include <filesystem.h>
#endif

#if !defined(MACONDO_NO_PL_MPEG) && MACONDO_TARGET_PORT != 8 && MACONDO_TARGET_PORT != 9
#define MACONDO_USE_PL_MPEG 1
#endif

#ifdef MACONDO_VIDEO_FREESTANDING
#ifndef VIDEO_STATIC_MAX_W
#define VIDEO_STATIC_MAX_W 256u
#endif
#ifndef VIDEO_STATIC_MAX_H
#define VIDEO_STATIC_MAX_H 192u
#endif
#ifndef VIDEO_STATIC_MAX_FRAMES
#define VIDEO_STATIC_MAX_FRAMES 512u
#endif
#ifndef VIDEO_STATIC_FRAME_CAP
#define VIDEO_STATIC_FRAME_CAP 32768u
#endif
#define VIDEO_MAX_W VIDEO_STATIC_MAX_W
#define VIDEO_MAX_H VIDEO_STATIC_MAX_H
#else
#define VIDEO_MAX_W 1280u
#define VIDEO_MAX_H 1024u
#endif

#ifdef MACONDO_USE_PL_MPEG
#define PLM_NO_STDIO
#define PLM_BUFFER_DEFAULT_SIZE (64 * 1024)
#ifdef __GNUC__
#pragma GCC diagnostic push
#pragma GCC diagnostic ignored "-Wunused-parameter"
#pragma GCC diagnostic ignored "-Wunused-function"
#pragma GCC diagnostic ignored "-Wsign-compare"
#pragma GCC diagnostic ignored "-Wmissing-field-initializers"
#endif
#define PL_MPEG_IMPLEMENTATION
#include "pl_mpeg.h"
#ifdef __GNUC__
#pragma GCC diagnostic pop
#endif
#define MPEG_AUDIO_RING_SIZE 32768u
#define MPEG_AUDIO_RING_MASK (MPEG_AUDIO_RING_SIZE - 1u)
#endif

#if defined(MACONDO_NATIVE_SATURN) || defined(MACONDO_N64_STREAM_VIDEO) || defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_PIPPIN) || defined(MACONDO_NATIVE_3DO) || defined(MACONDO_NATIVE_GP32)
/* Two RAM-resident ADPCM block windows (128 blocks = 32768 samples = ~2.05 s
 * each) refilled strictly on the main thread so audio ISRs never touch CD/ROM DMA. */
#ifdef MACONDO_NATIVE_SATURN
#define ADPCM_WIN_BLOCKS 512u
#else
#define ADPCM_WIN_BLOCKS 128u
#endif
#define ADPCM_WIN_BYTES  (ADPCM_WIN_BLOCKS * 132u)
#define MACONDO_ADPCM_WIN_CACHE 1
#endif

typedef struct {
    uint8_t active;
    uint8_t id;
    uint8_t legacy;
    uint8_t paused;
    uint8_t loop;
    uint8_t is_mpeg;
    uint8_t version;
    uint8_t flags;
    uint8_t owned_blob;
    uint8_t prev_valid;
    const uint8_t* blob;
    uint32_t size;
    uint16_t width, height, fps, palette_count, frame_count;
    uint16_t audio_rate;
    uint8_t audio_bits, audio_channels;
    uint32_t audio_bytes, audio_samples;
    const uint8_t* audio;
    uint32_t audio_offset;
    uint8_t is_adpcm;
    uint8_t mvid_audio_started;
    int32_t adpcm_block_idx;
    int16_t adpcm_pcm[256];
    uint16_t palette[256];
    uint16_t base_palette[256];
    uint16_t base_palette_count;
    uint16_t palette_out[256];
    uint8_t palette_format;
    uint8_t* frame_a;
    uint8_t* frame_b;
    uint8_t* prev;
    uint8_t* scratch;
    uint8_t* stream_table;
    uint8_t* stream_frame_buf;
    uint32_t stream_frame_cap;
    uint8_t stream_adpcm_raw[132];
    int32_t stream_adpcm_raw_idx;
    uint32_t clock_samples;
    uint8_t clock_override;
#ifdef MACONDO_ADPCM_WIN_CACHE
    uint8_t adpcm_win[2][ADPCM_WIN_BYTES];
    volatile int32_t adpcm_win_base[2];
    volatile uint8_t adpcm_win_ready[2];
#endif
    uint8_t is_stream_mvid;
    const char* path;
    int decoded_frame;
    uint32_t mvid_frame_gen;
    uint32_t mvid_pal_gen;
    uint32_t tick;
    uint32_t sample_pos;
    uint32_t sample_fraction;
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
    FILE* stream_fp;
#endif
#ifdef MACONDO_USE_PL_MPEG
    plm_t* plm;
    plm_frame_t* pending_frame;
    unsigned stream_pos;
    unsigned stream_size;
    uint16_t* mpeg_frame;
    uint32_t* mpeg_frame32;
    uint8_t mpeg_format;
    uint8_t mpeg_has_frame;
    uint32_t frame_gen;
    uint8_t mpeg_has_audio;
    volatile uint8_t mpeg_audio_ok;
    uint8_t audio_started;
    int16_t audio_ring[MPEG_AUDIO_RING_SIZE];
    volatile uint32_t ring_read;
    volatile uint32_t ring_write;
    volatile uint32_t consumed_samples;
    uint32_t consumed_fraction;
    uint32_t last_consumed;
    uint8_t audio_stall_frames;
#endif
} VideoState;

static VideoState state;
static uint8_t direct_mode;
static uint8_t forced_mpeg_format = 0xFFu;
#ifdef MACONDO_VIDEO_FREESTANDING
static uint8_t static_frame_a[VIDEO_STATIC_MAX_W * VIDEO_STATIC_MAX_H];
static uint8_t static_frame_b[VIDEO_STATIC_MAX_W * VIDEO_STATIC_MAX_H];
#endif

#if defined(MACONDO_EXTERNAL_ASSET_IO) || defined(MACONDO_NATIVE_PS2) || defined(MACONDO_NATIVE_SATURN) || defined(MACONDO_N64_STREAM_VIDEO) || defined(MACONDO_NATIVE_FMTOWNS) || defined(MACONDO_NATIVE_PCFX) || defined(MACONDO_NATIVE_PIPPIN) || defined(MACONDO_NATIVE_3DO) || defined(MACONDO_NATIVE_GP32) || defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
#define MACONDO_HAS_STREAM_MVID_IO 1
#endif

#if defined(MACONDO_VIDEO_FREESTANDING) && defined(MACONDO_HAS_STREAM_MVID_IO)
static uint8_t static_stream_table[VIDEO_STATIC_MAX_FRAMES * 8u];
static uint8_t static_stream_frame_buf[VIDEO_STATIC_FRAME_CAP];
#endif

#ifdef MACONDO_USE_PL_MPEG
static uint8_t is_fmt32(uint8_t format) {
    return (uint8_t)(format == CONSOLE_XRGB8888 || format == CONSOLE_ABGR8888);
}
#endif

void macondo_video_set_direct(uint8_t enable) {
    direct_mode = enable ? 1u : 0u;
}


void macondo_video_set_clock_samples(uint32_t samples) {
    state.clock_samples = samples;
    state.clock_override = 1u;
}

void macondo_video_set_output_format(uint8_t format) {
    forced_mpeg_format = format;
}

uint8_t macondo_video_get_frame(const uint16_t** pixels, uint16_t* width,
                                uint16_t* height, uint8_t* format) {
#ifdef MACONDO_USE_PL_MPEG
    if (!state.active || !state.is_mpeg || !state.mpeg_has_frame || !state.mpeg_frame)
        return 0u;
    if (pixels) *pixels = state.mpeg_frame;
    if (width) *width = state.width;
    if (height) *height = state.height;
    if (format) *format = state.mpeg_format;
    return 1u;
#else
    (void)pixels; (void)width; (void)height; (void)format;
    return 0u;
#endif
}

uint8_t macondo_video_get_frame32(const uint32_t** pixels, uint16_t* width,
                                  uint16_t* height, uint8_t* format) {
#ifdef MACONDO_USE_PL_MPEG
    if (!state.active || !state.is_mpeg || !state.mpeg_has_frame || !state.mpeg_frame32)
        return 0u;
    if (pixels) *pixels = state.mpeg_frame32;
    if (width) *width = state.width;
    if (height) *height = state.height;
    if (format) *format = state.mpeg_format;
    return 1u;
#else
    (void)pixels; (void)width; (void)height; (void)format;
    return 0u;
#endif
}

uint32_t macondo_video_get_frame_gen(void) {
#ifdef MACONDO_USE_PL_MPEG
    if (!state.active || !state.is_mpeg || !state.mpeg_has_frame ||
        (!state.mpeg_frame && !state.mpeg_frame32))
        return 0u;
    return state.frame_gen;
#else
    return 0u;
#endif
}

uint8_t macondo_video_get_indexed_frame(const uint8_t** pixels, uint16_t* width,
                                        uint16_t* height, const uint16_t** palette,
                                        uint16_t* palette_count, uint32_t* frame_gen,
                                        uint32_t* palette_gen) {
    if (!state.active || state.is_mpeg || state.decoded_frame < 0 || !state.prev)
        return 0u;
    if (pixels) *pixels = state.prev;
    if (width) *width = state.width;
    if (height) *height = state.height;
    if (palette) *palette = state.palette;
    if (palette_count) *palette_count = state.palette_count;
    if (frame_gen) *frame_gen = state.mvid_frame_gen;
    if (palette_gen) *palette_gen = state.mvid_pal_gen;
    return 1u;
}

static uint16_t rd16(const uint8_t* p) {
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t rd32(const uint8_t* p) {
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static const ConsoleVideo* find_video(uint8_t id) {
    unsigned i;
    for (i = 0; i < CONSOLE_VIDEO_COUNT; i++)
        if (console_videos[i].id == id) return &console_videos[i];
    return NULL;
}

uint8_t macondo_video_owns(uint8_t id) {
    return find_video(id) != NULL;
}

uint8_t macondo_video_is_active(void) {
    return state.active;
}

static uint16_t encode_color(uint16_t pixel, uint8_t format) {
    unsigned r = pixel >> 11, g = (pixel >> 6) & 31u, b = (pixel >> 1) & 31u;
    if (format == CONSOLE_RGB565) return (uint16_t)((r << 11) | (g << 6) | ((g & 1u) << 5) | b);
    if (format == CONSOLE_BGR555)
        return (uint16_t)(0x8000u | ((pixel >> 11) & 31u) |
                          ((pixel >> 1) & 0x03E0u) | ((pixel << 9) & 0x7C00u));
    if (format == CONSOLE_RBG556) return (uint16_t)((r << 11) | (b << 6) | (g << 1) | (g >> 4));
    if (format == CONSOLE_GRB555)
        return (uint16_t)(0x8000u | (g << 10) | (r << 5) | b);
    if (format == CONSOLE_RGB555)
        return (uint16_t)((r << 10) | (g << 5) | b);
    return pixel;
}

static void free_video(void) {
    state.active = 0;
#if defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
    if (state.stream_fp) fclose(state.stream_fp);
#endif
#ifdef MACONDO_USE_PL_MPEG
    state.mpeg_audio_ok = 0;
    if (state.plm) plm_destroy(state.plm);
    if (state.mpeg_frame) free(state.mpeg_frame);
    if (state.mpeg_frame32) free(state.mpeg_frame32);
#endif
#ifndef MACONDO_VIDEO_FREESTANDING
    if (state.owned_blob && state.blob) free((void*)state.blob);
    if (state.stream_table) free(state.stream_table);
    if (state.stream_frame_buf) free(state.stream_frame_buf);
    if (state.frame_a) free(state.frame_a);
    if (state.frame_b) free(state.frame_b);
#endif
    memset(&state, 0, sizeof(state));
    state.decoded_frame = -1;
    state.adpcm_block_idx = -1;
    state.stream_adpcm_raw_idx = -1;
}

#ifdef MACONDO_USE_PL_MPEG
static uint8_t clamp_u8_lut[768];
static uint8_t clamp_u8_ready;
static void init_clamp_lut(void) {
    int i;
    if (clamp_u8_ready) return;
    for (i = 0; i < 768; i++) {
        int v = i - 256;
        clamp_u8_lut[i] = (uint8_t)(v < 0 ? 0 : (v > 255 ? 255 : v));
    }
    clamp_u8_ready = 1;
}
#endif

static const int8_t ima_index_table[16] = {
    -1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8
};
static const int16_t ima_step_table[89] = {
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
    1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794,
    32767
};

static int mvid_read_bytes(const ConsoleVideo* entry, unsigned offset, void* dst, unsigned size) {
    if (!size) return 0;
#if defined(MACONDO_EXTERNAL_ASSET_IO)
    return entry->path && macondo_asset_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_PS2)
    return entry->path && macondo_disc_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_SATURN)
    return entry->path && macondo_saturn_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_N64_STREAM_VIDEO)
    return entry->path && macondo_n64_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_FMTOWNS)
    return entry->path && macondo_fmtowns_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_PCFX)
    return entry->path && macondo_pcfx_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_PIPPIN)
    return entry->path && macondo_pippin_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_3DO)
    return entry->path && macondo_3do_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_NATIVE_GP32)
    return entry->path && macondo_gp32_read_range(entry->path, offset, dst, size);
#elif defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
    if (!state.stream_fp) return 0;
    if (fseek(state.stream_fp, (long)offset, SEEK_SET) != 0) return 0;
    return fread(dst, 1, size, state.stream_fp) == size;
#else
    (void)entry; (void)offset; (void)dst; return 0;
#endif
}

#ifdef MACONDO_ADPCM_WIN_CACHE
static void saturn_prefetch_adpcm_windows(void) {
    uint32_t total_blocks, cur_blk, w0, w1;
    uint32_t want[2];
    unsigned slot, k, dst_slot;
    if (!state.is_stream_mvid || !state.is_adpcm || !state.audio_bytes) return;
    total_blocks = state.audio_bytes / 132u;
    if (!total_blocks) return;
    cur_blk = state.sample_pos >> 8;
    if (cur_blk >= total_blocks) cur_blk %= total_blocks;
    w0 = (cur_blk / ADPCM_WIN_BLOCKS) * ADPCM_WIN_BLOCKS;
    w1 = w0 + ADPCM_WIN_BLOCKS;
    if (w1 >= total_blocks) w1 = 0;
    want[0] = w0;
    want[1] = w1;
    for (slot = 0; slot < 2u; slot++) {
        uint32_t base = want[slot];
        uint32_t count;
        int match = -1;
        ConsoleVideo tmp;
        for (k = 0; k < 2u; k++) {
            if (state.adpcm_win_ready[k] && state.adpcm_win_base[k] == (int32_t)base) {
                match = (int)k;
                break;
            }
        }
        if (match >= 0) continue;
        /* Pick the slot that does not hold the other wanted window. */
        dst_slot = 0;
        for (k = 0; k < 2u; k++) {
            if (!state.adpcm_win_ready[k] ||
                (state.adpcm_win_base[k] != (int32_t)want[0] &&
                 state.adpcm_win_base[k] != (int32_t)want[1])) {
                dst_slot = k;
                break;
            }
        }
        count = total_blocks - base;
        if (count > ADPCM_WIN_BLOCKS) count = ADPCM_WIN_BLOCKS;
        memset(&tmp, 0, sizeof(tmp));
        tmp.path = state.path;
        state.adpcm_win_ready[dst_slot] = 0;
        if (mvid_read_bytes(&tmp, state.audio_offset + base * 132u,
                            state.adpcm_win[dst_slot], count * 132u)) {
            state.adpcm_win_base[dst_slot] = (int32_t)base;
            state.adpcm_win_ready[dst_slot] = 1;
        }
    }
}
#endif

static int16_t decode_ima_sample(uint32_t pos) {
    int32_t blk = (int32_t)(pos >> 8);
    unsigned idx_in_blk = pos & 255u;
    if (state.adpcm_block_idx != blk) {
        const uint8_t* raw = NULL;
        uint32_t blk_off = (uint32_t)blk * 132u;
        int32_t predictor;
        int step_idx;
        unsigned i;
        if (blk_off + 132u > state.audio_bytes) return 0;
        if (state.is_stream_mvid) {
#ifdef MACONDO_ADPCM_WIN_CACHE
            unsigned slot;
            for (slot = 0; slot < 2u; slot++) {
                if (state.adpcm_win_ready[slot]) {
                    int32_t base = state.adpcm_win_base[slot];
                    if (blk >= base && blk < base + (int32_t)ADPCM_WIN_BLOCKS) {
                        raw = state.adpcm_win[slot] + (uint32_t)(blk - base) * 132u;
                        break;
                    }
                }
            }
            if (!raw) return 0;
#else
            if (state.stream_adpcm_raw_idx != blk) {
                ConsoleVideo tmp;
                memset(&tmp, 0, sizeof(tmp));
                tmp.path = state.path;
                if (!mvid_read_bytes(&tmp, state.audio_offset + blk_off, state.stream_adpcm_raw, 132u))
                    return 0;
                state.stream_adpcm_raw_idx = blk;
            }
            raw = state.stream_adpcm_raw;
#endif
        } else if (state.audio) {
            raw = state.audio + blk_off;
        } else {
            return 0;
        }
        predictor = (int16_t)(raw[0] | ((uint16_t)raw[1] << 8));
        step_idx = raw[2];
        if (step_idx > 88) step_idx = 88;
        for (i = 0; i < 256u; i++) {
            uint8_t byte = raw[4u + (i >> 1)];
            uint8_t code = (i & 1u) ? (uint8_t)(byte >> 4) : (uint8_t)(byte & 0x0Fu);
            int step = ima_step_table[step_idx];
            int delta = step >> 3;
            if (code & 4u) delta += step;
            if (code & 2u) delta += step >> 1;
            if (code & 1u) delta += step >> 2;
            if (code & 8u) predictor -= delta;
            else predictor += delta;
            if (predictor > 32767) predictor = 32767;
            else if (predictor < -32768) predictor = -32768;
            step_idx += ima_index_table[code];
            if (step_idx < 0) step_idx = 0;
            else if (step_idx > 88) step_idx = 88;
            state.adpcm_pcm[i] = (int16_t)predictor;
        }
        state.adpcm_block_idx = blk;
    }
    return state.adpcm_pcm[idx_in_blk];
}

#ifdef MACONDO_USE_PL_MPEG
static uint16_t pack_rgb888(int r, int g, int b, uint8_t format) {
    unsigned ur = clamp_u8_lut[(r < -256 ? -256 : (r > 511 ? 511 : r)) + 256];
    unsigned ug = clamp_u8_lut[(g < -256 ? -256 : (g > 511 ? 511 : g)) + 256];
    unsigned ub = clamp_u8_lut[(b < -256 ? -256 : (b > 511 ? 511 : b)) + 256];
    if (format == CONSOLE_RGB565)
        return (uint16_t)(((ur >> 3) << 11) | ((ug >> 2) << 5) | (ub >> 3));
    if (format == CONSOLE_BGR555)
        return (uint16_t)(0x8000u | ((ub >> 3) << 10) | ((ug >> 3) << 5) | (ur >> 3));
    if (format == CONSOLE_RBG556)
        return (uint16_t)(((ur >> 3) << 11) | ((ub >> 3) << 6) | (ug >> 2));
    if (format == CONSOLE_GRB555)
        return (uint16_t)(0x8000u | ((ug >> 3) << 10) | ((ur >> 3) << 5) | (ub >> 3));
    if (format == CONSOLE_RGB555)
        return (uint16_t)(((ur >> 3) << 10) | ((ug >> 3) << 5) | (ub >> 3));
    return (uint16_t)(((ur >> 3) << 11) | ((ug >> 3) << 6) | ((ub >> 3) << 1) | 1u);
}

static void convert_mpeg_frame(plm_frame_t* frame, uint8_t format) {
    unsigned w = frame->width, h = frame->height;
    unsigned cols = w >> 1, rows = h >> 1;
    unsigned yw = frame->y.width, cw = frame->cb.width;
    unsigned row, col;
    const uint8_t* lut;
    if (!state.mpeg_frame) return;
    init_clamp_lut();
    lut = clamp_u8_lut + 256;
    if (format == CONSOLE_RGB565) {
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint16_t* dst0 = state.mpeg_frame + (row * 2u) * w;
            uint16_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = (uint16_t)(((lut[y0 + rv] >> 3) << 11) | ((lut[y0 - gv] >> 2) << 5) | (lut[y0 + bv] >> 3));
                dst0[col * 2u + 1u] = (uint16_t)(((lut[y1 + rv] >> 3) << 11) | ((lut[y1 - gv] >> 2) << 5) | (lut[y1 + bv] >> 3));
                dst1[col * 2u]      = (uint16_t)(((lut[y2 + rv] >> 3) << 11) | ((lut[y2 - gv] >> 2) << 5) | (lut[y2 + bv] >> 3));
                dst1[col * 2u + 1u] = (uint16_t)(((lut[y3 + rv] >> 3) << 11) | ((lut[y3 - gv] >> 2) << 5) | (lut[y3 + bv] >> 3));
            }
        }
    } else if (format == CONSOLE_BGR555) {
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint16_t* dst0 = state.mpeg_frame + (row * 2u) * w;
            uint16_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = (uint16_t)(0x8000u | ((lut[y0 + bv] >> 3) << 10) | ((lut[y0 - gv] >> 3) << 5) | (lut[y0 + rv] >> 3));
                dst0[col * 2u + 1u] = (uint16_t)(0x8000u | ((lut[y1 + bv] >> 3) << 10) | ((lut[y1 - gv] >> 3) << 5) | (lut[y1 + rv] >> 3));
                dst1[col * 2u]      = (uint16_t)(0x8000u | ((lut[y2 + bv] >> 3) << 10) | ((lut[y2 - gv] >> 3) << 5) | (lut[y2 + rv] >> 3));
                dst1[col * 2u + 1u] = (uint16_t)(0x8000u | ((lut[y3 + bv] >> 3) << 10) | ((lut[y3 - gv] >> 3) << 5) | (lut[y3 + rv] >> 3));
            }
        }
    } else if (format == CONSOLE_RGBA5551) {
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint16_t* dst0 = state.mpeg_frame + (row * 2u) * w;
            uint16_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = (uint16_t)(((lut[y0 + rv] >> 3) << 11) | ((lut[y0 - gv] >> 3) << 6) | ((lut[y0 + bv] >> 3) << 1) | 1u);
                dst0[col * 2u + 1u] = (uint16_t)(((lut[y1 + rv] >> 3) << 11) | ((lut[y1 - gv] >> 3) << 6) | ((lut[y1 + bv] >> 3) << 1) | 1u);
                dst1[col * 2u]      = (uint16_t)(((lut[y2 + rv] >> 3) << 11) | ((lut[y2 - gv] >> 3) << 6) | ((lut[y2 + bv] >> 3) << 1) | 1u);
                dst1[col * 2u + 1u] = (uint16_t)(((lut[y3 + rv] >> 3) << 11) | ((lut[y3 - gv] >> 3) << 6) | ((lut[y3 + bv] >> 3) << 1) | 1u);
            }
        }
    } else {
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint16_t* dst0 = state.mpeg_frame + (row * 2u) * w;
            uint16_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = pack_rgb888(y0 + rv, y0 - gv, y0 + bv, format);
                dst0[col * 2u + 1u] = pack_rgb888(y1 + rv, y1 - gv, y1 + bv, format);
                dst1[col * 2u]      = pack_rgb888(y2 + rv, y2 - gv, y2 + bv, format);
                dst1[col * 2u + 1u] = pack_rgb888(y3 + rv, y3 - gv, y3 + bv, format);
            }
        }
    }
    state.mpeg_format = format;
    state.mpeg_has_frame = 1;
    state.frame_gen++;
    if (!state.frame_gen) state.frame_gen = 1u;
}

static void convert_mpeg_frame32(plm_frame_t* frame, uint8_t format) {
    unsigned w = frame->width, h = frame->height;
    unsigned cols = w >> 1, rows = h >> 1;
    unsigned yw = frame->y.width, cw = frame->cb.width;
    unsigned row, col;
    const uint8_t* lut;
    if (!state.mpeg_frame32) return;
    init_clamp_lut();
    lut = clamp_u8_lut + 256;
    if (format == CONSOLE_XRGB8888) {
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint32_t* dst0 = state.mpeg_frame32 + (row * 2u) * w;
            uint32_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = 0xFF000000u | ((uint32_t)lut[y0 + rv] << 16) | ((uint32_t)lut[y0 - gv] << 8) | lut[y0 + bv];
                dst0[col * 2u + 1u] = 0xFF000000u | ((uint32_t)lut[y1 + rv] << 16) | ((uint32_t)lut[y1 - gv] << 8) | lut[y1 + bv];
                dst1[col * 2u]      = 0xFF000000u | ((uint32_t)lut[y2 + rv] << 16) | ((uint32_t)lut[y2 - gv] << 8) | lut[y2 + bv];
                dst1[col * 2u + 1u] = 0xFF000000u | ((uint32_t)lut[y3 + rv] << 16) | ((uint32_t)lut[y3 - gv] << 8) | lut[y3 + bv];
            }
        }
    } else {
        /* CONSOLE_ABGR8888 (PS Vita SceDisplay A8B8G8R8) */
        for (row = 0; row < rows; row++) {
            const uint8_t* yr0 = frame->y.data + (row * 2u) * yw;
            const uint8_t* yr1 = yr0 + yw;
            const uint8_t* crp = frame->cr.data + row * cw;
            const uint8_t* cbp = frame->cb.data + row * cw;
            uint32_t* dst0 = state.mpeg_frame32 + (row * 2u) * w;
            uint32_t* dst1 = dst0 + w;
            for (col = 0; col < cols; col++) {
                int cr = (int)crp[col] - 128;
                int cb = (int)cbp[col] - 128;
                int rv = (cr * 104597) >> 16;
                int gv = (cb * 25674 + cr * 53278) >> 16;
                int bv = (cb * 132201) >> 16;
                int y0 = (((int)yr0[col * 2u] - 16) * 76309) >> 16;
                int y1 = (((int)yr0[col * 2u + 1u] - 16) * 76309) >> 16;
                int y2 = (((int)yr1[col * 2u] - 16) * 76309) >> 16;
                int y3 = (((int)yr1[col * 2u + 1u] - 16) * 76309) >> 16;
                dst0[col * 2u]      = 0xFF000000u | ((uint32_t)lut[y0 + bv] << 16) | ((uint32_t)lut[y0 - gv] << 8) | lut[y0 + rv];
                dst0[col * 2u + 1u] = 0xFF000000u | ((uint32_t)lut[y1 + bv] << 16) | ((uint32_t)lut[y1 - gv] << 8) | lut[y1 + rv];
                dst1[col * 2u]      = 0xFF000000u | ((uint32_t)lut[y2 + bv] << 16) | ((uint32_t)lut[y2 - gv] << 8) | lut[y2 + rv];
                dst1[col * 2u + 1u] = 0xFF000000u | ((uint32_t)lut[y3 + bv] << 16) | ((uint32_t)lut[y3 - gv] << 8) | lut[y3 + rv];
            }
        }
    }
    state.mpeg_format = format;
    state.mpeg_has_frame = 1;
    state.frame_gen++;
    if (!state.frame_gen) state.frame_gen = 1u;
}

static void on_mpeg_video(plm_t* plm, plm_frame_t* frame, void* user) {
    (void)plm; (void)user;
    if (!frame || !frame->width || !frame->height || (!state.mpeg_frame && !state.mpeg_frame32)) return;
    /* Defer YUV->RGB conversion until plm_decode() returns so multi-frame
     * catch-up bursts convert only the newest visible frame. */
    state.pending_frame = frame;
}

static void on_mpeg_audio(plm_t* plm, plm_samples_t* samples, void* user) {
    unsigned i;
    (void)plm; (void)user;
    if (!samples) return;
    for (i = 0; i < samples->count; i++) {
        uint32_t next = (state.ring_write + 1u) & MPEG_AUDIO_RING_MASK;
        float s;
        int v;
        if (next == state.ring_read) break;
        s = (samples->interleaved[i * 2u] + samples->interleaved[i * 2u + 1u]) * 0.5f;
        v = (int)(s * 32767.0f);
        if (v > 32767) v = 32767;
        else if (v < -32768) v = -32768;
        state.audio_ring[state.ring_write] = (int16_t)v;
        state.ring_write = next;
    }
}

#if defined(MACONDO_EXTERNAL_ASSET_IO)
static void asset_load_cb(plm_buffer_t* self, void* user) {
    size_t avail, chunk;
    (void)user;
    if (self->discard_read_bytes) plm_buffer_discard_read_bytes(self);
    avail = self->capacity - self->length;
    if (!avail || state.stream_pos >= state.stream_size) {
        if (state.stream_pos >= state.stream_size) self->has_ended = TRUE;
        return;
    }
    chunk = avail;
    if (chunk > state.stream_size - state.stream_pos)
        chunk = state.stream_size - state.stream_pos;
    if (!macondo_asset_read_range(state.path, state.stream_pos,
                                  self->bytes + self->length, (unsigned)chunk)) {
        self->has_ended = TRUE;
        return;
    }
    self->length += chunk;
    state.stream_pos += (unsigned)chunk;
}
static void asset_seek_cb(plm_buffer_t* self, size_t offset, void* user) {
    (void)self; (void)user;
    if (offset > state.stream_size) offset = state.stream_size;
    state.stream_pos = (unsigned)offset;
}
static size_t asset_tell_cb(plm_buffer_t* self, void* user) {
    (void)self; (void)user;
    return (size_t)state.stream_pos;
}
#elif defined(MACONDO_NATIVE_PS2)
static void ps2_load_cb(plm_buffer_t* self, void* user) {
    size_t avail, chunk;
    (void)user;
    if (self->discard_read_bytes) plm_buffer_discard_read_bytes(self);
    avail = self->capacity - self->length;
    if (!avail || state.stream_pos >= state.stream_size) {
        if (state.stream_pos >= state.stream_size) self->has_ended = TRUE;
        return;
    }
    chunk = avail;
    if (chunk > state.stream_size - state.stream_pos)
        chunk = state.stream_size - state.stream_pos;
    if (!macondo_disc_read_range(state.path, state.stream_pos,
                                 self->bytes + self->length, (unsigned)chunk)) {
        self->has_ended = TRUE;
        return;
    }
    self->length += chunk;
    state.stream_pos += (unsigned)chunk;
}
static void ps2_seek_cb(plm_buffer_t* self, size_t offset, void* user) {
    (void)self; (void)user;
    if (offset > state.stream_size) offset = state.stream_size;
    state.stream_pos = (unsigned)offset;
}
static size_t ps2_tell_cb(plm_buffer_t* self, void* user) {
    (void)self; (void)user;
    return (size_t)state.stream_pos;
}
#elif defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS)
static void dc_load_cb(plm_buffer_t* self, void* user) {
    size_t avail, got;
    (void)user;
    if (self->discard_read_bytes) plm_buffer_discard_read_bytes(self);
    avail = self->capacity - self->length;
    if (!avail || !state.stream_fp) return;
    got = fread(self->bytes + self->length, 1, avail, state.stream_fp);
    self->length += got;
    if (got == 0) self->has_ended = TRUE;
}
static void dc_seek_cb(plm_buffer_t* self, size_t offset, void* user) {
    (void)self; (void)user;
    if (state.stream_fp) fseek(state.stream_fp, (long)offset, SEEK_SET);
}
static size_t dc_tell_cb(plm_buffer_t* self, void* user) {
    (void)self; (void)user;
    return state.stream_fp ? (size_t)ftell(state.stream_fp) : 0u;
}
#endif

static uint8_t is_mpeg_header(const uint8_t* h) {
    return h && h[0] == 0x00 && h[1] == 0x00 && h[2] == 0x01 && h[3] == 0xBA;
}

static uint8_t init_mpeg_video(const ConsoleVideo* entry) {
    plm_t* plm = NULL;
    plm_buffer_t* buffer = NULL;
    uint8_t magic[4] = {0, 0, 0, 0};
    memset(&state, 0, sizeof(state));
    state.decoded_frame = -1;
    state.mpeg_format = 0xFF;

    if (entry->data && entry->size >= 4 && is_mpeg_header(entry->data)) {
        plm = plm_create_with_memory((uint8_t*)entry->data, entry->size, 0);
    } else if (entry->external && entry->path) {
#if defined(MACONDO_EXTERNAL_ASSET_IO)
        unsigned sz = entry->size ? entry->size : macondo_asset_file_size(entry->path);
        if (sz < 4 || !macondo_asset_read_range(entry->path, 0, magic, 4) || !is_mpeg_header(magic))
            return 0;
        state.path = entry->path;
        state.stream_size = sz;
        state.stream_pos = 0;
        buffer = plm_buffer_create_with_callbacks(asset_load_cb, asset_seek_cb, asset_tell_cb, sz, NULL);
        if (!buffer) return 0;
        plm = plm_create_with_buffer(buffer, TRUE);
#elif defined(MACONDO_NATIVE_PS2)
        unsigned sz = entry->size ? entry->size : macondo_disc_file_size(entry->path);
        if (sz < 4 || !macondo_disc_read_range(entry->path, 0, magic, 4) || !is_mpeg_header(magic))
            return 0;
        state.path = entry->path;
        state.stream_size = sz;
        state.stream_pos = 0;
        buffer = plm_buffer_create_with_callbacks(ps2_load_cb, ps2_seek_cb, ps2_tell_cb, sz, NULL);
        if (!buffer) return 0;
        plm = plm_create_with_buffer(buffer, TRUE);
#elif defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS)
        FILE* fp = fopen(entry->path, "rb");
        if (!fp) return 0;
        if (fread(magic, 1, 4, fp) != 4 || !is_mpeg_header(magic)) {
            fclose(fp);
            return 0;
        }
        fseek(fp, 0, SEEK_END);
        long sz = ftell(fp);
        fseek(fp, 0, SEEK_SET);
        state.stream_fp = fp;
        state.stream_size = sz > 0 ? (unsigned)sz : entry->size;
        buffer = plm_buffer_create_with_callbacks(dc_load_cb, dc_seek_cb, dc_tell_cb, state.stream_size, NULL);
        if (!buffer) { fclose(fp); state.stream_fp = NULL; return 0; }
        plm = plm_create_with_buffer(buffer, TRUE);
#else
        return 0;
#endif
    } else {
        return 0;
    }
    if (!plm) {
        free_video();
        return 0;
    }
    plm_set_loop(plm, TRUE);
    state.plm = plm;
    state.width = (uint16_t)plm_get_width(plm);
    state.height = (uint16_t)plm_get_height(plm);
    if (!state.width || !state.height || state.width > VIDEO_MAX_W || state.height > VIDEO_MAX_H) {
        free_video();
        return 0;
    }
    if (is_fmt32(forced_mpeg_format)) {
        state.mpeg_frame32 = (uint32_t*)malloc((size_t)state.width * state.height * sizeof(uint32_t));
        if (!state.mpeg_frame32) {
            free_video();
            return 0;
        }
        memset(state.mpeg_frame32, 0, (size_t)state.width * state.height * sizeof(uint32_t));
    } else {
        state.mpeg_frame = (uint16_t*)malloc((size_t)state.width * state.height * sizeof(uint16_t));
        if (!state.mpeg_frame) {
            free_video();
            return 0;
        }
        memset(state.mpeg_frame, 0, (size_t)state.width * state.height * sizeof(uint16_t));
    }
    state.audio_rate = (uint16_t)plm_get_samplerate(plm);
    state.mpeg_has_audio = (uint8_t)(state.audio_rate > 0);
    if (state.mpeg_has_audio) {
        plm_set_audio_enabled(plm, TRUE);
        plm_set_audio_lead_time(plm, 0.50);
        plm_set_audio_decode_callback(plm, on_mpeg_audio, NULL);
    } else {
        plm_set_audio_enabled(plm, FALSE);
    }
    plm_set_video_enabled(plm, TRUE);
    plm_set_video_decode_callback(plm, on_mpeg_video, NULL);
    state.is_mpeg = 1;
    state.id = entry->id;
    state.active = 1;
    state.legacy = 0;
    state.paused = 0;
    if (is_fmt32(forced_mpeg_format)) {
        state.mpeg_format = forced_mpeg_format;
    } else {
        state.mpeg_format = CONSOLE_BGR555;
#if MACONDO_TARGET_PORT == 63
        state.mpeg_format = CONSOLE_RGBA5551;
#elif !defined(MACONDO_NATIVE_PS2) && MACONDO_TARGET_PORT != 45
        state.mpeg_format = CONSOLE_RGB565;
#endif
    }
    /* Decode the opening frame immediately so it displays on frame 1. */
    state.pending_frame = NULL;
    plm_decode(plm, 1.0 / 30.0);
    if (state.pending_frame) {
        if (state.mpeg_frame32) convert_mpeg_frame32(state.pending_frame, state.mpeg_format);
        else convert_mpeg_frame(state.pending_frame, state.mpeg_format);
        state.pending_frame = NULL;
    }
    state.mpeg_audio_ok = state.mpeg_has_audio;
    return 1;
}
#endif /* MACONDO_USE_PL_MPEG */

#if !defined(MACONDO_VIDEO_FREESTANDING) && !defined(MACONDO_HAS_STREAM_MVID_IO)
static uint8_t* load_external(const ConsoleVideo* entry) {
#if defined(MACONDO_NATIVE_PS2)
    size_t padded = ((size_t)entry->size + 2047u) & ~2047u;
    uint8_t* buffer = (uint8_t*)memalign(64, padded ? padded : 2048u);
#else
    uint8_t* buffer = (uint8_t*)malloc(entry->size ? entry->size : 1u);
#endif
    if (!buffer) return NULL;
#if defined(MACONDO_EXTERNAL_ASSET_IO)
    if (!entry->path || !macondo_asset_read_file(entry->path, buffer, (unsigned)entry->size)) {
        free(buffer);
        return NULL;
    }
#elif defined(MACONDO_NATIVE_PS2)
    if (!entry->path || !macondo_disc_read_file(entry->path, buffer, (unsigned)entry->size)) {
        free(buffer);
        return NULL;
    }
#elif defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS)
    {
        FILE* file = entry->path ? fopen(entry->path, "rb") : NULL;
        if (!file || fread(buffer, 1, entry->size, file) != entry->size) {
            if (file) fclose(file);
            free(buffer);
            return NULL;
        }
        fclose(file);
    }
#else
    (void)entry;
    free(buffer);
    return NULL;
#endif
    return buffer;
}
#endif

static uint8_t init_video(const ConsoleVideo* entry) {
    const uint8_t* blob;
#ifdef MACONDO_HAS_STREAM_MVID_IO
    uint8_t header[24];
#endif
    uint32_t size;
    unsigned i;
    uint32_t table_offset;
#ifdef MACONDO_USE_PL_MPEG
    if (init_mpeg_video(entry)) return 1;
#endif
    memset(&state, 0, sizeof(state));
    state.decoded_frame = -1;
    state.adpcm_block_idx = -1;
    state.stream_adpcm_raw_idx = -1;
    blob = entry->data;
    size = entry->size;
    if (!blob && entry->external) {
#ifdef MACONDO_HAS_STREAM_MVID_IO
        /* Stream external MVID chunk-by-chunk instead of allocating the whole file. */
        if (!entry->path || size < 24) return 0;
#if defined(MACONDO_EXTERNAL_ASSET_IO)
        /* Handled directly through macondo_asset_read_range(). */
#elif defined(MACONDO_DREAMCAST_EXTERNAL_MAPS) || defined(MACONDO_NATIVE_DREAMCAST) || defined(MACONDO_NATIVE_WASM) || defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_NDS)
#if defined(MACONDO_NATIVE_NDS)
        {
            static uint8_t nitrofs_tried;
            if (!nitrofs_tried) {
                nitrofs_tried = 1u;
                (void)nitroFSInit(NULL);
            }
        }
#endif
        state.stream_fp = fopen(entry->path, "rb");
        if (!state.stream_fp) return 0;
#endif
        state.path = entry->path;
        state.size = size;
        if (!mvid_read_bytes(entry, 0, header, 24) || memcmp(header, "MVID", 4) != 0) goto fail;
        state.is_stream_mvid = 1;
        state.version = header[4];
        state.flags = header[5];
        state.width = rd16(header + 6);
        state.height = rd16(header + 8);
        state.fps = rd16(header + 10);
        state.palette_count = rd16(header + 12);
        state.frame_count = rd16(header + 14);
        state.audio_rate = rd16(header + 16);
        state.audio_bits = header[18];
        state.audio_channels = header[19];
        state.audio_bytes = rd32(header + 20);
        if (!state.width || !state.height || !state.fps || !state.frame_count ||
            state.palette_count > 256 || state.width > VIDEO_MAX_W || state.height > VIDEO_MAX_H)
            goto fail;
        table_offset = 24u + 2u * state.palette_count;
        if (table_offset + 8u * state.frame_count > size ||
            table_offset + 8u * state.frame_count + state.audio_bytes > size)
            goto fail;
        if (state.palette_count) {
            uint8_t pal_raw[512];
            if (!mvid_read_bytes(entry, 24u, pal_raw, 2u * state.palette_count)) goto fail;
            for (i = 0; i < state.palette_count; i++) {
                state.palette[i] = rd16(pal_raw + i * 2u);
                state.base_palette[i] = state.palette[i];
            }
        }
        state.base_palette_count = state.palette_count;
#ifdef MACONDO_VIDEO_FREESTANDING
        if (state.frame_count > VIDEO_STATIC_MAX_FRAMES) goto fail;
        state.stream_table = static_stream_table;
        state.stream_frame_buf = static_stream_frame_buf;
        state.stream_frame_cap = VIDEO_STATIC_FRAME_CAP;
#else
        state.stream_table = (uint8_t*)malloc(8u * state.frame_count);
#endif
        if (!state.stream_table || !mvid_read_bytes(entry, table_offset, state.stream_table, 8u * state.frame_count))
            goto fail;
        state.audio_offset = table_offset + 8u * state.frame_count;
        state.is_adpcm = (uint8_t)((state.version >= 2 && (state.flags & 1u)) || state.audio_bits == 4);
        if (state.audio_rate && state.audio_bytes) {
            if (state.is_adpcm) {
                state.audio_samples = (state.audio_bytes / 132u) * 256u;
            } else {
                unsigned bytes = state.audio_bits == 16 ? 2u : 1u;
                if (state.audio_channels) bytes *= state.audio_channels;
                if (bytes) state.audio_samples = state.audio_bytes / bytes;
            }
        }
#ifdef MACONDO_ADPCM_WIN_CACHE
        saturn_prefetch_adpcm_windows();
#endif
#ifdef MACONDO_VIDEO_FREESTANDING
        state.frame_a = static_frame_a;
        state.frame_b = static_frame_b;
#else
        state.frame_a = (uint8_t*)malloc((size_t)state.width * state.height);
        state.frame_b = (uint8_t*)malloc((size_t)state.width * state.height);
#endif
        if (!state.frame_a || !state.frame_b) goto fail;
        state.id = entry->id;
        state.active = 1;
        state.palette_format = 0xff;
        return 1;
#else
#ifdef MACONDO_VIDEO_FREESTANDING
        return 0;
#else
        blob = load_external(entry);
        if (!blob) return 0;
        state.owned_blob = 1;
#endif
#endif
    }
    if (!blob || size < 24 || memcmp(blob, "MVID", 4) != 0) goto fail;
    state.blob = blob;
    state.size = size;
    state.version = blob[4];
    state.flags = blob[5];
    state.width = rd16(blob + 6);
    state.height = rd16(blob + 8);
    state.fps = rd16(blob + 10);
    state.palette_count = rd16(blob + 12);
    state.frame_count = rd16(blob + 14);
    state.audio_rate = rd16(blob + 16);
    state.audio_bits = blob[18];
    state.audio_channels = blob[19];
    state.audio_bytes = rd32(blob + 20);
    if (!state.width || !state.height || !state.fps || !state.frame_count ||
        state.palette_count > 256 || state.width > VIDEO_MAX_W || state.height > VIDEO_MAX_H)
        goto fail;
    table_offset = 24u + 2u * state.palette_count;
    if (table_offset + 8u * state.frame_count > size ||
        table_offset + 8u * state.frame_count + state.audio_bytes > size)
        goto fail;
    for (i = 0; i < state.palette_count; i++) {
        state.palette[i] = rd16(blob + 24u + i * 2u);
        state.base_palette[i] = state.palette[i];
    }
    state.base_palette_count = state.palette_count;
    state.audio = state.audio_bytes ? blob + table_offset + 8u * state.frame_count : NULL;
    state.is_adpcm = (uint8_t)((state.version >= 2 && (state.flags & 1u)) || state.audio_bits == 4);
    state.audio_samples = 0;
    if (state.audio_rate && state.audio_bytes) {
        if (state.is_adpcm) {
            state.audio_samples = (state.audio_bytes / 132u) * 256u;
        } else {
            unsigned bytes = state.audio_bits == 16 ? 2u : 1u;
            if (state.audio_channels) bytes *= state.audio_channels;
            if (bytes) state.audio_samples = state.audio_bytes / bytes;
        }
    }
#ifdef MACONDO_VIDEO_FREESTANDING
    state.frame_a = static_frame_a;
    state.frame_b = static_frame_b;
#else
    state.frame_a = (uint8_t*)malloc((size_t)state.width * state.height);
    state.frame_b = (uint8_t*)malloc((size_t)state.width * state.height);
#endif
    if (!state.frame_a || !state.frame_b) goto fail;
    state.id = entry->id;
    state.active = 1;
    state.legacy = 0;
    state.paused = 0;
    state.decoded_frame = -1;
    state.prev_valid = 0;
    state.tick = 0;
    state.sample_pos = 0;
    state.sample_fraction = 0;
    state.palette_format = 0xff;
    return 1;
fail:
    free_video();
    return 0;
}

#if defined(MACONDO_NATIVE_3DO)
static void m3do_fill_run(uint8_t* dst, uint8_t value, uint32_t count) {
    uint32_t v = (uint32_t)value * 0x01010101u;
    while (count && (((uintptr_t)dst) & 3u) != 0u) {
        *dst++ = value;
        count--;
    }
    while (count >= 16u) {
        uint32_t* w = (uint32_t*)(void*)dst;
        w[0] = v; w[1] = v; w[2] = v; w[3] = v;
        dst += 16;
        count -= 16u;
    }
    while (count >= 4u) {
        *(uint32_t*)(void*)dst = v;
        dst += 4;
        count -= 4u;
    }
    while (count) {
        *dst++ = value;
        count--;
    }
}

static void m3do_copy_run(uint8_t* dst, const uint8_t* src, uint32_t count) {
    if ((((uintptr_t)dst | (uintptr_t)src) & 3u) == 0u) {
        uint32_t* d = (uint32_t*)(void*)dst;
        const uint32_t* s = (const uint32_t*)(const void*)src;
        while (count >= 16u) {
            d[0] = s[0]; d[1] = s[1]; d[2] = s[2]; d[3] = s[3];
            d += 4; s += 4;
            count -= 16u;
        }
        while (count >= 4u) {
            *d++ = *s++;
            count -= 4u;
        }
        dst = (uint8_t*)d;
        src = (const uint8_t*)s;
    }
    while (count) {
        *dst++ = *src++;
        count--;
    }
}
#endif

static int decode_single(int index, uint8_t* out, const uint8_t* previous) {
    const uint8_t* frame_bytes = NULL;
    uint32_t offset, length;
    uint32_t pixels = (uint32_t)state.width * state.height;
    uint32_t written = 0, input = 0;
    uint8_t flag;
    if (state.is_stream_mvid) {
        offset = rd32(state.stream_table + (uint32_t)index * 8u);
        length = rd32(state.stream_table + (uint32_t)index * 8u + 4u);
        if (!length || offset >= state.size || length > state.size - offset) return 0;
        if (length > state.stream_frame_cap) {
#ifdef MACONDO_VIDEO_FREESTANDING
            return 0;
#else
            uint8_t* grown = (uint8_t*)realloc(state.stream_frame_buf, length);
            if (!grown) return 0;
            state.stream_frame_buf = grown;
            state.stream_frame_cap = length;
#endif
        }
        {
            ConsoleVideo tmp;
            memset(&tmp, 0, sizeof(tmp));
            tmp.path = state.path;
            if (!mvid_read_bytes(&tmp, offset, state.stream_frame_buf, length)) return 0;
        }
        frame_bytes = state.stream_frame_buf;
    } else {
        uint32_t table_offset = 24u + 2u * state.base_palette_count + (uint32_t)index * 8u;
        offset = rd32(state.blob + table_offset);
        length = rd32(state.blob + table_offset + 4u);
        if (!length || offset >= state.size || length > state.size - offset) return 0;
        frame_bytes = state.blob + offset;
    }
    flag = frame_bytes[input++];
    /* MVID v2 repeat-previous-frame (0x02): 1-byte packet. */
    if ((flag & 0x03u) == 0x02u) {
        if (previous) memcpy(out, previous, pixels);
        else memset(out, 0, pixels);
        return 1;
    }
    /* MVID v2 per-keyframe palette update (0x04). */
    if (flag & 0x04u) {
        uint16_t count, i;
        if (input + 2u > length) return 0;
        count = rd16(frame_bytes + input);
        input += 2u;
        if (count > 256u || input + (uint32_t)count * 2u > length) return 0;
        for (i = 0; i < count; i++)
            state.palette[i] = rd16(frame_bytes + input + i * 2u);
        state.palette_count = count;
        state.palette_format = 0xff;
        state.mvid_pal_gen++;
        if (!state.mvid_pal_gen) state.mvid_pal_gen = 1u;
        input += (uint32_t)count * 2u;
    }
    while (written < pixels && input < length) {
        uint8_t control = frame_bytes[input++];
        if (control & 0x80u) {
            uint32_t count = (uint32_t)(control & 0x7Fu) + 1u;
            uint8_t value;
            if (input >= length) return 0;
            value = frame_bytes[input++];
            if (count > pixels - written) count = pixels - written;
#if defined(MACONDO_NATIVE_3DO)
            m3do_fill_run(out + written, value, count);
#else
            memset(out + written, value, count);
#endif
            written += count;
        } else {
            uint32_t count = (uint32_t)control + 1u;
            if (count > length - input) return 0;
            if (count > pixels - written) count = pixels - written;
#if defined(MACONDO_NATIVE_3DO)
            m3do_copy_run(out + written, frame_bytes + input, count);
#else
            memcpy(out + written, frame_bytes + input, count);
#endif
            input += count;
            written += count;
        }
    }
    if (written != pixels) return 0;
    if ((flag & 1u) && previous) {
        uint32_t i = 0;
        if ((((uintptr_t)out | (uintptr_t)previous) & 3u) == 0u) {
            uint32_t* out32 = (uint32_t*)out;
            const uint32_t* prev32 = (const uint32_t*)previous;
            uint32_t words = pixels >> 2;
            for (; i < words; i++) out32[i] ^= prev32[i];
            i <<= 2;
        }
        for (; i < pixels; i++) out[i] ^= previous[i];
    }
    return 1;
}

static void decode_until(int target) {
    int index;
    int steps = 0;
    if (state.decoded_frame < 0) {
        if (!decode_single(0, state.frame_a, NULL)) return;
        state.decoded_frame = 0;
        state.prev = state.frame_a;
        state.scratch = state.frame_b;
        state.mvid_frame_gen++;
        if (!state.mvid_frame_gen) state.mvid_frame_gen = 1u;
        state.mvid_pal_gen++;
        if (!state.mvid_pal_gen) state.mvid_pal_gen = 1u;
    }
    if (target < state.decoded_frame) {
        state.decoded_frame = -1;
        memcpy(state.palette, state.base_palette, sizeof(state.palette));
        state.palette_count = state.base_palette_count;
        state.palette_format = 0xff;
        state.mvid_pal_gen++;
        if (!state.mvid_pal_gen) state.mvid_pal_gen = 1u;
        if (!decode_single(0, state.frame_a, NULL)) return;
        state.decoded_frame = 0;
        state.prev = state.frame_a;
        state.scratch = state.frame_b;
        state.mvid_frame_gen++;
        if (!state.mvid_frame_gen) state.mvid_frame_gen = 1u;
    }
    /* On streaming MVID targets (Saturn/N64), avoid multi-second catch-up
     * decode bursts that freeze video while the audio ISR keeps advancing:
     * jump forward to a recent keyframe when far behind, and cap decode work
     * per present so frames keep updating smoothly. */
#if !defined(MACONDO_NATIVE_3DO)
    if (state.is_stream_mvid && target > state.decoded_frame + 12) {
        int probe;
        int low = state.decoded_frame + 1;
        int chosen = -1;
        int zero_candidate = -1;
        if (target - 24 > low) low = target - 24;
        for (probe = target; probe >= low; probe--) {
            uint32_t off = rd32(state.stream_table + (uint32_t)probe * 8u);
            uint32_t len = rd32(state.stream_table + (uint32_t)probe * 8u + 4u);
            uint8_t fl = 0;
            if (!len || off >= state.size) continue;
            {
                ConsoleVideo tmp;
                memset(&tmp, 0, sizeof(tmp));
                tmp.path = state.path;
                if (!mvid_read_bytes(&tmp, off, &fl, 1)) continue;
            }
            if ((fl & 0x03u) != 0u) continue;
            if (fl & 0x04u) {
                /* Per-keyframe palette update: full frame + palette, safe to
                 * decode standalone with the palette carried in the packet. */
                chosen = probe;
                break;
            }
            /* A plain full-frame keyframe is only safe when no palette update
             * keyframe intervenes between the decoded frame and this probe.
             * Keep scanning down to the decoded frame to verify that. */
            if (zero_candidate < 0) zero_candidate = probe;
        }
        if (chosen < 0 && zero_candidate >= 0) {
            int p2;
            int verify_low = state.decoded_frame + 1;
            int verified;
            if (zero_candidate - 64 > verify_low) verify_low = zero_candidate - 64;
            verified = (verify_low == state.decoded_frame + 1);
            for (p2 = zero_candidate - 1; p2 >= verify_low; p2--) {
                uint32_t off = rd32(state.stream_table + (uint32_t)p2 * 8u);
                uint32_t len = rd32(state.stream_table + (uint32_t)p2 * 8u + 4u);
                uint8_t fl = 0;
                if (!len || off >= state.size) continue;
                {
                    ConsoleVideo tmp;
                    memset(&tmp, 0, sizeof(tmp));
                    tmp.path = state.path;
                    if (!mvid_read_bytes(&tmp, off, &fl, 1)) continue;
                }
                if (fl & 0x04u) {
                    /* Palette-change keyframe below the plain keyframe: use it
                     * directly so its palette update is applied. */
                    chosen = p2;
                    verified = 0;
                    break;
                }
            }
            if (verified) chosen = zero_candidate;
        }
        /* Do not re-jump to a keyframe we have already reached: after a jump
         * only one follow-up frame may be decoded because of the per-present
         * cap, and re-selecting the same keyframe each present would pin
         * playback near the keyframe instead of catching up to target. */
        if (chosen > state.decoded_frame) {
            if (decode_single(chosen, state.scratch, state.prev)) {
                uint8_t* temporary = state.prev;
                state.prev = state.scratch;
                state.scratch = temporary;
                state.decoded_frame = chosen;
                state.mvid_frame_gen++;
                if (!state.mvid_frame_gen) state.mvid_frame_gen = 1u;
                steps++;
            }
        }
    }
#endif
    for (index = state.decoded_frame + 1; index <= target; index++) {
        uint8_t* temporary;
        if (state.is_stream_mvid && steps >= 2) break;
#ifdef MACONDO_ADPCM_WIN_CACHE
        saturn_prefetch_adpcm_windows();
#endif
        if (!decode_single(index, state.scratch, state.prev)) return;
#ifdef MACONDO_NATIVE_FMTOWNS
        fmt_audio_tick();
#endif
        temporary = state.prev;
        state.prev = state.scratch;
        state.scratch = temporary;
        state.decoded_frame = index;
        state.mvid_frame_gen++;
        if (!state.mvid_frame_gen) state.mvid_frame_gen = 1u;
        steps++;
    }
}

void macondo_video_play(uint8_t id, uint8_t loop) {
    const ConsoleVideo* entry;
    if (!id) return;
    entry = find_video(id);
    if (!entry) return;
    if (state.active && state.id == id) {
        state.loop = loop ? 1 : 0;
#ifdef MACONDO_USE_PL_MPEG
        if (state.is_mpeg && state.plm) plm_set_loop(state.plm, state.loop ? TRUE : FALSE);
#endif
        return;
    }
    if (state.active) free_video();
    if (init_video(entry)) {
        state.legacy = 0;
        state.paused = 0;
        state.clock_override = 0;
        state.clock_samples = 0;
        state.loop = loop ? 1 : 0;
#ifdef MACONDO_USE_PL_MPEG
        if (state.is_mpeg && state.plm) plm_set_loop(state.plm, state.loop ? TRUE : FALSE);
#endif
    }
}

void macondo_video_pause(uint8_t id) {
    if (!state.active) return;
    if (id && state.id != id) return;
    state.paused = (uint8_t)(state.paused ? 0 : 1);
}

void macondo_video_stop(uint8_t id) {
    if (!state.active) return;
    if (id && state.id != id) return;
    free_video();
}

#ifdef MACONDO_USE_PL_MPEG
static void blit_rgb16(ConsoleCanvas canvas, const uint16_t* src_img, uint16_t sw, uint16_t sh) {
    uint16_t y;
    if (!sw || !sh || !canvas.width || !canvas.height) return;
    if (sw <= canvas.width && sh <= canvas.height) {
        uint16_t x0 = (uint16_t)((canvas.width - sw) / 2u);
        uint16_t y0 = (uint16_t)((canvas.height - sh) / 2u);
        for (y = 0; y < sh; y++) {
            const uint16_t* src = src_img + (uint32_t)y * sw;
            uint16_t* dst = canvas.pixels + (uint32_t)(y0 + y) * canvas.stride + x0;
            memcpy(dst, src, (size_t)sw * sizeof(uint16_t));
        }
        return;
    }
    /* Scale down preserving aspect ratio when video exceeds canvas size. */
    uint32_t dw = canvas.width;
    uint32_t dh = ((uint32_t)sh * canvas.width) / sw;
    if (dh > canvas.height) {
        dh = canvas.height;
        dw = ((uint32_t)sw * canvas.height) / sh;
    }
    if (!dw) dw = 1;
    if (!dh) dh = 1;
    uint16_t x0 = (uint16_t)((canvas.width - dw) / 2u);
    uint16_t y0 = (uint16_t)((canvas.height - dh) / 2u);
    for (y = 0; y < dh; y++) {
        uint32_t sy = ((uint32_t)y * sh) / dh;
        const uint16_t* src = src_img + sy * sw;
        uint16_t* dst = canvas.pixels + (uint32_t)(y0 + y) * canvas.stride + x0;
        uint32_t x;
        for (x = 0; x < dw; x++) dst[x] = src[((uint32_t)x * sw) / dw];
    }
}
#endif

void macondo_video_update(ConsoleCanvas canvas, uint8_t id) {
    const ConsoleVideo* entry;
    unsigned frame;
    uint16_t y, x;
    uint8_t format = canvas.format;
    if (state.active && state.legacy) {
        if (!id || id != state.id) {
            free_video();
            if (!id) return;
        }
    }
    if (!state.active) {
        if (!id) return;
        entry = find_video(id);
        if (!entry) return;
        if (!init_video(entry)) return;
        state.legacy = 1;
    }
    if (!canvas.pixels) return;
#ifdef MACONDO_USE_PL_MPEG
    if (state.is_mpeg && state.plm) {
        if (!state.mpeg_frame32 && state.mpeg_format != format) state.mpeg_format = format;
        if (!state.paused) {
            double dt;
            if (state.mpeg_has_audio && state.audio_started && state.audio_rate) {
                uint32_t cur = state.consumed_samples;
                uint32_t delta = cur - state.last_consumed;
                uint32_t avail = (state.ring_write - state.ring_read) & MPEG_AUDIO_RING_MASK;
                state.last_consumed = cur;
                dt = (double)delta / (double)state.audio_rate;
                if (delta > 0u) {
                    state.audio_stall_frames = 0u;
                } else if (state.audio_stall_frames < 255u) {
                    state.audio_stall_frames++;
                }
                /* Recover cleanly if a slow CPU starves the audio ring buffer
                 * or if the platform audio voice stalls (e.g. xemu AC97/dsound). */
                if (dt <= 0.0 && (avail < (state.audio_rate / 20u) || state.audio_stall_frames >= 6u))
                    dt = 1.0 / 60.0;
                /* Cap catch-up bursts (~3 frames @ 24 fps) to prevent decode spirals. */
                if (dt > 0.125) dt = 0.125;
            } else {
                dt = 1.0 / 60.0;
            }
            if (dt > 0.0) {
                state.pending_frame = NULL;
                plm_decode(state.plm, dt);
                if (state.pending_frame) {
                    if (state.mpeg_frame32) convert_mpeg_frame32(state.pending_frame, state.mpeg_format);
                    else convert_mpeg_frame(state.pending_frame, state.mpeg_format);
                    state.pending_frame = NULL;
                }
            }
            if (!state.loop && plm_has_ended(state.plm)) {
                free_video();
                return;
            }
        }
        if (!direct_mode && state.mpeg_has_frame && state.mpeg_frame)
            blit_rgb16(canvas, state.mpeg_frame, state.width, state.height);
        return;
    }
#endif
#ifdef MACONDO_ADPCM_WIN_CACHE
    saturn_prefetch_adpcm_windows();
#endif
    if (state.paused) {
        if (state.decoded_frame < 0) decode_until(0);
        frame = state.decoded_frame < 0 ? 0u : (unsigned)state.decoded_frame;
    } else if (state.audio_samples && state.audio_rate && state.mvid_audio_started) {
        uint32_t clock_pos = state.clock_override ? state.clock_samples : state.sample_pos;
        frame = (unsigned)((clock_pos / state.audio_rate) * state.fps +
                           ((clock_pos % state.audio_rate) * state.fps) / state.audio_rate);
        if (state.loop) frame %= state.frame_count;
        else if (frame >= state.frame_count) { free_video(); return; }
    } else {
        state.tick++;
        frame = (unsigned)((state.tick / 60u) * state.fps +
                           ((state.tick % 60u) * state.fps) / 60u);
        if (state.loop) frame %= state.frame_count;
        else if (frame >= state.frame_count) { free_video(); return; }
    }
    decode_until((int)frame);
    if (state.decoded_frame < 0) return;
    if (direct_mode) return;
    if (state.palette_format != format) {
        unsigned i;
        for (i = 0; i < state.palette_count; i++)
            state.palette_out[i] = encode_color(state.palette[i], format);
        state.palette_format = format;
    }
    {
        if (state.width <= canvas.width && state.height <= canvas.height) {
            uint16_t x0 = (uint16_t)((canvas.width - state.width) / 2u);
            uint16_t y0 = (uint16_t)((canvas.height - state.height) / 2u);
            const uint16_t* pal = state.palette_out;
            uint8_t pair_ok = (uint8_t)(((x0 | state.width | canvas.stride) & 1u) == 0u &&
                                        (((uintptr_t)canvas.pixels) & 3u) == 0u);
            for (y = 0; y < state.height; y++) {
                const uint8_t* src = state.prev + (uint32_t)y * state.width;
                uint16_t* dst = canvas.pixels + (uint32_t)(y0 + y) * canvas.stride + x0;
#ifdef MACONDO_NATIVE_FMTOWNS
                if ((y & 15u) == 0u) fmt_audio_tick();
#endif
                if (pair_ok) {
                    uint32_t* dst32 = (uint32_t*)dst;
                    uint16_t pairs = (uint16_t)(state.width >> 1);
                    for (x = 0; x < pairs; x++) {
                        uint16_t c0 = pal[src[x * 2u]];
                        uint16_t c1 = pal[src[x * 2u + 1u]];
#if (defined(__BYTE_ORDER__) && __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__) || defined(__BIG_ENDIAN) || defined(__BIG_ENDIAN__) || defined(__ARMEB__)
                        dst32[x] = ((uint32_t)c0 << 16) | c1;
#else
                        dst32[x] = (uint32_t)c0 | ((uint32_t)c1 << 16);
#endif
                    }
                } else {
                    for (x = 0; x < state.width; x++) dst[x] = pal[src[x]];
                }
            }
        } else {
            uint32_t dw = canvas.width;
            uint32_t dh = ((uint32_t)state.height * canvas.width) / state.width;
            uint16_t x0, y0;
            if (dh > canvas.height) {
                dh = canvas.height;
                dw = ((uint32_t)state.width * canvas.height) / state.height;
            }
            x0 = (uint16_t)((canvas.width - dw) / 2u);
            y0 = (uint16_t)((canvas.height - dh) / 2u);
            for (y = 0; y < dh; y++) {
                const uint8_t* src = state.prev + (((uint32_t)y * state.height) / dh) * state.width;
                uint16_t* dst = canvas.pixels + (uint32_t)(y0 + y) * canvas.stride + x0;
                for (x = 0; x < dw; x++) dst[x] = state.palette_out[src[((uint32_t)x * state.width) / dw]];
            }
        }
    }
}

void macondo_video_audio_mix(int16_t* stereo, unsigned frames, unsigned rate) {
    uint32_t step, total;
    unsigned i;
    if (!state.active || state.paused || !rate) return;
#ifdef MACONDO_USE_PL_MPEG
    if (state.is_mpeg) {
        uint32_t avail;
        if (!state.mpeg_audio_ok || !state.mpeg_has_audio || !state.audio_rate) return;
        state.audio_started = 1;
        step = ((uint32_t)state.audio_rate << 16) / rate;
        for (i = 0; i < frames; i++) {
            avail = (state.ring_write - state.ring_read) & MPEG_AUDIO_RING_MASK;
            if (!avail) break;
            int16_t value = state.audio_ring[state.ring_read];
            int32_t left = (int32_t)stereo[i * 2] + value;
            int32_t right = (int32_t)stereo[i * 2 + 1] + value;
            if (left > 32767) left = 32767; else if (left < -32768) left = -32768;
            if (right > 32767) right = 32767; else if (right < -32768) right = -32768;
            stereo[i * 2] = (int16_t)left;
            stereo[i * 2 + 1] = (int16_t)right;
            state.consumed_fraction += step & 0xffffu;
            {
                uint32_t adv = step >> 16;
                if (state.consumed_fraction >= 0x10000u) {
                    state.consumed_fraction -= 0x10000u;
                    adv++;
                }
                while (adv > 0u) {
                    if (((state.ring_write - state.ring_read) & MPEG_AUDIO_RING_MASK) == 0u) break;
                    state.ring_read = (state.ring_read + 1u) & MPEG_AUDIO_RING_MASK;
                    state.consumed_samples++;
                    adv--;
                }
            }
        }
        return;
    }
#endif
    if ((!state.audio && !state.is_stream_mvid) || !state.audio_rate || !state.audio_samples) return;
    state.mvid_audio_started = 1;
    total = state.audio_samples;
    if (state.sample_pos >= total) state.sample_pos %= total;
    if (state.is_adpcm && state.audio_rate == rate) {
        i = 0u;
        while (i < frames) {
            uint32_t pos = state.sample_pos;
            unsigned in_blk = pos & 255u;
            unsigned avail_blk = 256u - in_blk;
            unsigned avail_tot = total - pos;
            unsigned take = frames - i;
            unsigned k;
            if (take > avail_blk) take = avail_blk;
            if (take > avail_tot) take = avail_tot;
            (void)decode_ima_sample(pos);
            for (k = 0u; k < take; k++) {
                int16_t value = state.adpcm_pcm[in_blk + k] >> 1;
                int32_t left = (int32_t)stereo[(i + k) * 2u] + value;
                int32_t right = (int32_t)stereo[(i + k) * 2u + 1u] + value;
                if (left > 32767) left = 32767;
                else if (left < -32768) left = -32768;
                if (right > 32767) right = 32767;
                else if (right < -32768) right = -32768;
                stereo[(i + k) * 2u] = (int16_t)left;
                stereo[(i + k) * 2u + 1u] = (int16_t)right;
            }
            i += take;
            state.sample_pos += take;
            if (state.sample_pos >= total) state.sample_pos -= total;
        }
        return;
    }
    step = ((uint32_t)state.audio_rate << 16) / rate;
    for (i = 0; i < frames; i++) {
        int16_t value;
        int32_t left, right;
        uint32_t pos = state.sample_pos;
        if (state.is_adpcm) {
            value = decode_ima_sample(pos);
        } else if (state.audio_bits == 16) {
            uint32_t offset = (pos * 2u * (state.audio_channels ? state.audio_channels : 1u));
            value = (int16_t)(state.audio[offset] | ((uint16_t)state.audio[offset + 1] << 8));
        } else {
            value = (int16_t)((int8_t)state.audio[pos * (state.audio_channels ? state.audio_channels : 1u)] << 8);
        }
        left = (int32_t)stereo[i * 2] + (value >> 1);
        right = (int32_t)stereo[i * 2 + 1] + (value >> 1);
        if (left > 32767) left = 32767;
        if (left < -32768) left = -32768;
        if (right > 32767) right = 32767;
        if (right < -32768) right = -32768;
        stereo[i * 2] = (int16_t)left;
        stereo[i * 2 + 1] = (int16_t)right;
        state.sample_fraction += step & 0xffffu;
        state.sample_pos += step >> 16;
        if (state.sample_fraction >= 0x10000u) {
            state.sample_fraction -= 0x10000u;
            state.sample_pos++;
        }
        while (state.sample_pos >= total) state.sample_pos -= total;
    }
}

void macondo_video_shutdown(void) {
    if (state.active) free_video();
}

#endif /* MACONDO_HAS_VIDEO */
