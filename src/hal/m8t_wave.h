/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-side .m8t tone synthesis for the desktop raylib backend. */
#ifndef MACONDO_M8T_WAVE_H
#define MACONDO_M8T_WAVE_H

#include <ctype.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define M8T_SAMPLE_RATE 22050u
#define M8T_MAX_NOTES 255u
#define M8T_MAX_TEXT (1024u * 1024u)

typedef struct { uint16_t frequency; uint8_t frames; } M8tNote;

static void m8t_u16(unsigned char* p, uint16_t v) {
    p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8);
}
static void m8t_u32(unsigned char* p, uint32_t v) {
    p[0] = (unsigned char)v; p[1] = (unsigned char)(v >> 8);
    p[2] = (unsigned char)(v >> 16); p[3] = (unsigned char)(v >> 24);
}

/* Input is length-delimited; no reliance on a trailing NUL. The returned WAV
   is malloc-owned and must outlive a raylib stream created from it. */
static unsigned char* m8t_make_wave(const unsigned char* data, size_t size, int* wave_size) {
    M8tNote notes[M8T_MAX_NOTES];
    unsigned count = 0;
    uint32_t total_frames = 0;
    size_t pos = 0;
    if (!data || !wave_size || size > M8T_MAX_TEXT) return NULL;
    while (pos < size) {
        unsigned frequency = 0, duration = 0;
        while (pos < size && isspace(data[pos])) pos++;
        if (pos == size) break;
        if (data[pos] == '#') {
            while (pos < size && data[pos] != '\n') pos++;
            continue;
        }
        if (!isdigit(data[pos]) || count == M8T_MAX_NOTES) return NULL;
        while (pos < size && isdigit(data[pos])) {
            if (frequency > 2000) return NULL;
            frequency = frequency * 10u + (unsigned)(data[pos++] - '0');
        }
        if (pos == size || (data[pos] != ' ' && data[pos] != '\t')) return NULL;
        while (pos < size && (data[pos] == ' ' || data[pos] == '\t')) pos++;
        if (pos == size || !isdigit(data[pos])) return NULL;
        while (pos < size && isdigit(data[pos])) {
            if (duration > 255) return NULL;
            duration = duration * 10u + (unsigned)(data[pos++] - '0');
        }
        while (pos < size && (data[pos] == ' ' || data[pos] == '\t' || data[pos] == '\r')) pos++;
        if (pos < size && data[pos] == '#') while (pos < size && data[pos] != '\n') pos++;
        if (pos < size && data[pos] != '\n') return NULL;
        if ((frequency && (frequency < 64 || frequency > 2000)) || duration < 1 || duration > 255) return NULL;
        notes[count].frequency = (uint16_t)frequency;
        notes[count].frames = (uint8_t)duration;
        count++;
        total_frames += duration;
    }
    if (!count) return NULL;
    /* Exactly 1/60 second per frame, with accumulated rounding. */
    uint32_t samples = (uint32_t)(((uint64_t)total_frames * M8T_SAMPLE_RATE) / 60u);
    uint32_t bytes = samples * 2u;
    unsigned char* wave = (unsigned char*)malloc((size_t)bytes + 44u);
    if (!wave) return NULL;
    memcpy(wave, "RIFF", 4); m8t_u32(wave + 4, bytes + 36u);
    memcpy(wave + 8, "WAVEfmt ", 8); m8t_u32(wave + 16, 16);
    m8t_u16(wave + 20, 1); m8t_u16(wave + 22, 1);
    m8t_u32(wave + 24, M8T_SAMPLE_RATE); m8t_u32(wave + 28, M8T_SAMPLE_RATE * 2u);
    m8t_u16(wave + 32, 2); m8t_u16(wave + 34, 16);
    memcpy(wave + 36, "data", 4); m8t_u32(wave + 40, bytes);
    uint32_t sample_pos = 0, elapsed = 0;
    for (unsigned note = 0; note < count; note++) {
        uint32_t phase = 0;
        uint32_t begin = sample_pos;
        elapsed += notes[note].frames;
        uint32_t end = (uint32_t)(((uint64_t)elapsed * M8T_SAMPLE_RATE) / 60u);
        while (sample_pos < end) {
            int32_t value = 0;
            if (notes[note].frequency) {
                /* 25% duty square wave with a short fade to avoid clicks. */
                phase += notes[note].frequency;
                if (phase >= M8T_SAMPLE_RATE) phase -= M8T_SAMPLE_RATE;
                value = phase < M8T_SAMPLE_RATE / 4u ? 6500 : -6500;
                uint32_t edge = sample_pos - begin;
                if (end - sample_pos < edge) edge = end - sample_pos;
                if (edge < 110u) value = value * (int32_t)edge / 110;
            }
            m8t_u16(wave + 44u + sample_pos * 2u, (uint16_t)(int16_t)value);
            sample_pos++;
        }
    }
    *wave_size = (int)(bytes + 44u);
    return wave;
}
#endif
