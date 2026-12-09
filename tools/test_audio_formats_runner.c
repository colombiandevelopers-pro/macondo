/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Execute the audio-format example without an audio device; record VM calls. */
#define main lifecycle_regression_main
#define hal_play_sound lifecycle_hal_play_sound
#define hal_play_music lifecycle_hal_play_music
#define hal_stop_music lifecycle_hal_stop_music
#include "test_vm_lifecycle.c"
#undef main
#undef hal_play_sound
#undef hal_play_music
#undef hal_stop_music

static int sounds[3], music[3], stopped;
void hal_play_sound(uint16_t id) { if (id < 3) sounds[id]++; }
void hal_play_music(uint16_t id) { if (id < 3) music[id]++; }
void hal_stop_music(void) { stopped++; }

int main(int argc, char** argv) {
    assert(argc == 3);
    bool compressed = !strcmp(argv[2], "compressed");
    vm_init(&vm);
    assert(vm_load_pcode(&vm, argv[1]));
    vm_step_frame(&vm);
    assert(music[1] == 1 && sounds[1] == 1);
    for (int i = 1; i < 120; i++) vm_step_frame(&vm);
    if (compressed) assert(music[2] == 1 && sounds[2] == 1 && stopped == 1);
    else assert(music[2] == 0 && sounds[1] == 2);
    for (int i = 0; i < 120; i++) vm_step_frame(&vm);
    if (compressed) assert(music[1] == 2 && sounds[1] == 2 && stopped == 2);
    else assert(sounds[1] == 3);
    return 0;
}
