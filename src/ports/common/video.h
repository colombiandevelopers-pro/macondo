/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
#ifndef MACONDO_COMMON_VIDEO_H
#define MACONDO_COMMON_VIDEO_H
#include <stdint.h>
#include "raster.h"

/* Lite MVID playback on framebuffer ports. Only compiled with MACONDO_HAS_VIDEO. */
uint8_t macondo_video_owns(uint8_t id);
uint8_t macondo_video_is_active(void);
void macondo_video_play(uint8_t id, uint8_t loop);
void macondo_video_pause(uint8_t id);
void macondo_video_stop(uint8_t id);
void macondo_video_update(ConsoleCanvas canvas, uint8_t id);
void macondo_video_set_direct(uint8_t enable);
void macondo_video_set_clock_samples(uint32_t samples);
void macondo_video_set_output_format(uint8_t format);
uint8_t macondo_video_get_frame(const uint16_t** pixels, uint16_t* width,
                                uint16_t* height, uint8_t* format);
uint8_t macondo_video_get_frame32(const uint32_t** pixels, uint16_t* width,
                                  uint16_t* height, uint8_t* format);
uint32_t macondo_video_get_frame_gen(void);
uint8_t macondo_video_get_indexed_frame(const uint8_t** pixels, uint16_t* width,
                                        uint16_t* height, const uint16_t** palette,
                                        uint16_t* palette_count, uint32_t* frame_gen,
                                        uint32_t* palette_gen);
void macondo_video_audio_mix(int16_t* stereo, unsigned frames, unsigned rate);
void macondo_video_shutdown(void);
#endif
