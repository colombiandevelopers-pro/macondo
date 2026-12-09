/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host test of Dreamcast's actual PCM loader/mixer with generated AUDIO.BIN.
 * Redirect only /cd's fopen to the temporary test file; the mixer is unchanged. */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
static const char* audio_file;
static FILE* test_cd_open(const char* path, const char* mode) {
    (void)path;
    return fopen(audio_file, mode);
}
#define fopen test_cd_open
#include "../src/ports/common/audio.c"
#undef fopen

bool console_audio_platform_init(void) { return true; }
void console_audio_platform_shutdown(void) {}
void console_audio_platform_pump(void) {}

int main(int argc, char** argv) {
    int16_t output[4096 * 2];
    assert(argc == 2);
    audio_file = argv[1];
    console_audio_initialize();
    for (int type = 0; type < 2; type++) {
        for (int id = 1; id <= 2; id++) {
            int nonzero = 0;
            if (type == 0) {
                assert(hal_load_music((uint16_t)id, ""));
                assert(hal_play_music_handle((uint16_t)id) > 0);
            } else {
                assert(hal_load_sound((uint16_t)id, ""));
                assert(hal_play_sound_handle((uint16_t)id) > 0);
            }
            console_audio_mix(output, 4096, 16000);
            for (int i = 0; i < 4096 * 2; i++) if (output[i]) nonzero++;
            assert(nonzero > 100);
            hal_stop_music();
            hal_stop_sound_effects();
        }
    }
    console_audio_shutdown();
    return 0;
}
