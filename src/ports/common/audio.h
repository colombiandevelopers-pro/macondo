/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* PCM mixer interface for streaming-capable console backends. GPL-2.0. */
#ifndef MACONDO_CONSOLE_AUDIO_H
#define MACONDO_CONSOLE_AUDIO_H
#include "console_backend.h"
typedef struct {
    uint16_t id;
    uint8_t type;
    uint32_t rate, count;
    const int16_t* samples;
} ConsolePcm;
void console_audio_initialize(void);
void console_audio_shutdown(void);
void console_audio_update(void);
bool console_audio_load(uint16_t id, uint8_t type);
void console_audio_unload(uint16_t id, uint8_t type);
void console_audio_mix(int16_t* stereo, unsigned frames, unsigned rate);
bool console_audio_platform_init(void);
void console_audio_platform_shutdown(void);
void console_audio_platform_pump(void);
void console_audio_set_reverb(uint8_t depth);
void console_audio_set_pan(int16_t handle, int16_t pan);
#endif
