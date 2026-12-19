/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Casio Loopy audio backend stub. GPL-2.0.
 * MAME 0.280's casloopy driver declares MACHINE_NO_SOUND (the NEC CDT109 /
 * RH-7501 sound subsystem is unemulated), so the engine compiles without
 * audio hardware writes and the emulator exposes no audio stream. The engine
 * callbacks remain safe no-ops. */
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"
#include "../../vm/bytecode.h"

bool console_audio_platform_init(void) { return false; }
void console_audio_platform_shutdown(void) {}
void console_audio_platform_pump(void) {}
void console_audio_initialize(void) {}
void console_audio_shutdown(void) {}
void console_audio_update(void) {}
bool console_audio_load(uint16_t id, uint8_t type) { (void)id; (void)type; return false; }
void console_audio_unload(uint16_t id, uint8_t type) { (void)id; (void)type; }
void console_audio_mix(int16_t *stereo, unsigned frames, unsigned rate) {
    (void)stereo; (void)frames; (void)rate;
}

bool hal_load_sound(uint16_t id, const char *path) { (void)id; (void)path; return false; }
bool hal_load_music(uint16_t id, const char *path) { (void)id; (void)path; return false; }
void hal_play_sound(uint16_t id) { (void)id; }
void hal_play_music(uint16_t id) { (void)id; }
int16_t hal_play_sound_handle(uint16_t id) { (void)id; return -1; }
int16_t hal_play_music_handle(uint16_t id) { (void)id; return -1; }
void hal_stop_sound_effects(void) {}
void hal_stop_music(void) {}
void hal_unload_all_sounds(void) {}
void hal_unload_all_music(void) {}
void hal_stop_sound_handle(int16_t handle) { (void)handle; }
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_stop_music_handle(int16_t handle) { (void)handle; }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
