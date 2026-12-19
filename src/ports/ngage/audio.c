/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */
/* Native Nokia N-Gage audio platform adapter. GPL-2.0.
 * The shared PCM mixer is compiled without MACONDO_CONSOLE_PCM=1 until an
 * EKA1 sound driver path is wired up; the visual/input runtime remains
 * fully functional and the mixer reports no platform output. */
#include <stdint.h>
#include <stdbool.h>
#include "../common/console_backend.h"
#include "../common/audio.h"

bool console_audio_platform_init(void) { return false; }
void console_audio_platform_shutdown(void) {}
void console_audio_platform_pump(void) {}
