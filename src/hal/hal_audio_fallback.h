/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Include in HAL implementations that cannot control individual playbacks. */
#ifndef HAL_AUDIO_FALLBACK_H
#define HAL_AUDIO_FALLBACK_H
#include "hal_gfx.h"
int16_t hal_play_sound_handle(uint16_t id) { hal_play_sound(id); return -1; }
int16_t hal_play_music_handle(uint16_t id) { hal_play_music(id); return -1; }
void hal_stop_sound_handle(int16_t handle) { (void)handle; }
void hal_pause_sound_handle(int16_t handle) { (void)handle; }
void hal_stop_music_handle(int16_t handle) { (void)handle; }
void hal_pause_music_handle(int16_t handle) { (void)handle; }
void hal_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
#endif
