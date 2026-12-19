/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Game & Watch STM32H7B0 audio platform adapter. GPL-2.0.
 * The shared PCM mixer is compiled without MACONDO_CONSOLE_PCM=1 until the
 * SAI1/DAC + DMA playback path is wired up; video and input remain fully
 * functional and the mixer reports no platform output. */
#include <stdint.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"

bool console_audio_platform_init(void) { return false; }
void console_audio_platform_shutdown(void) {}
void console_audio_platform_pump(void) {}
