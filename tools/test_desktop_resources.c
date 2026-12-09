/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Real raylib regression for loose and packed resources; run from repo root. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/hal/hal_raylib.c"

int main(int argc, char** argv) {
    assert(argc == 3); /* absolute P-code path and absolute .m8t path */
    hal_set_resource_base(argv[1]);
    char path[HAL_RESOURCE_PATH];
    const char* local = loose_resource_path("player.bmp", path, sizeof(path));
    assert(local == path && strstr(local, "native_8bit_game") && strstr(local, "player.bmp"));
    const char* fallback = loose_resource_path("examples/chess/assets/menu.bmp", path, sizeof(path));
    assert(fallback != path && strcmp(fallback, "examples/chess/assets/menu.bmp") == 0);
    assert(loose_resource_path(argv[2], path, sizeof(path)) == argv[2]);

    hal_init(320, 240, "Macondo resource test");
    assert(audio_ready);
    assert(hal_load_sprite(1, "player.bmp"));
    assert(hal_load_sprite(2, "examples/chess/assets/menu.bmp"));
    assert(hal_load_music(4, "music.m8t"));
    assert(music_table[4].tone_wave && !music_table[4].source);
    assert(hal_load_sound(5, "hit.m8t"));
    assert(hal_play_music_handle(4) > 0);
    assert(hal_play_sound_handle(5) > 0);

    int length = 0;
    unsigned char* content = LoadFileData(argv[2], &length);
    assert(content && length > 0);
    assert(hal_register_resource("packed.m8t", content, (size_t)length));
    assert(hal_load_music(6, "packed.m8t"));
    assert(music_table[6].tone_wave && !music_table[6].source);
    assert(hal_load_sound(7, "packed.m8t"));
    assert(hal_play_music_handle(6) > 0 && hal_play_sound_handle(7) > 0);
    unsigned char* invalid = MemAlloc(6);
    assert(invalid);
    memcpy(invalid, "440 0\n", 6);
    assert(hal_register_resource("bad.m8t", invalid, 6));
    assert(!hal_load_music(8, "bad.m8t") && !hal_load_sound(8, "bad.m8t"));
    assert(find_packed_resource("bad.m8t")->refs == 0);
    hal_unload_resource(6, 6);
    assert(!music_table[6].loaded && !music_table[6].tone_wave);
    /* Reload exercises cleanup of the prior generated stream backing buffer. */
    assert(hal_load_music(4, "music.m8t"));
    assert(music_table[4].tone_wave);
    hal_shutdown();
    puts("desktop resource and .m8t tests passed");
    return 0;
}
