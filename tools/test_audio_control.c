/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"

bool compile_preprocessed(FILE* in, const char* out, uint8_t port);
bool preprocess_file(const char* path, FILE* out, int depth);
uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
static MacondoVM vm;
static int sound_calls, music_calls, sound_paused, sound_stopped, music_paused, music_stopped, unloaded;
static int unavailable;
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { if (id == 3 && type == ASSET_MUSIC) unloaded++; }
void hal_play_sound(uint16_t id) { (void)id; }
void hal_play_music(uint16_t id) { (void)id; }
int16_t hal_play_sound_handle(uint16_t id) { assert(id == 4); sound_calls++; return unavailable ? -1 : 100; }
int16_t hal_play_music_handle(uint16_t id) { assert(id == 3); music_calls++; return unavailable ? -1 : 101; }
void hal_stop_sound_handle(int16_t h) { assert(h == 100); sound_stopped++; }
void hal_pause_sound_handle(int16_t h) { assert(h == 100); sound_paused++; }
void hal_stop_music_handle(int16_t h) { assert(h == 101); music_stopped++; }
void hal_pause_music_handle(int16_t h) { assert(h == 101); music_paused++; }
void hal_stop_sound_effects(void) {}
void hal_stop_music(void) {}
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; (void)y; return false; }
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { (void)r; (void)g; (void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; } uint8_t hal_render_mode(void) { return 0; } uint16_t hal_max_sprites(void) { return 64; } void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; } void hal_scroll_stop(void) {} void hal_scroll_draw(void) {}

static bool compile_text(const char* text, const char* source, const char* output) {
    FILE* f = fopen(source, "w");
    assert(f); fputs(text, f); fclose(f);
    FILE* pre = tmpfile(); assert(pre);
    assert(preprocess_file(source, pre, 0));
    rewind(pre);
    bool result = compile_preprocessed(pre, output, PCODE_PORT_WINDOWS);
    fclose(pre);
    return result;
}
int main(int argc, char** argv) {
    assert(argc == 3);
    const char* source = argv[1]; const char* output = argv[2];
    const char* script =
        "#define SFX_EXPLOSION 4\n#define MUSIC_THEME 3\n"
        "ASSET sound SFX_EXPLOSION \"sound.wav\";\nASSET music MUSIC_THEME \"music.wav\";\n"
        "int idsonido = 0;\nlong idmusica = 0;\nWORLD {\n"
        "idsonido=play_sound(SFX_EXPLOSION);\n"
        "idmusica = play_music(MUSIC_THEME);\n"
        "pause_sound(idsonido);\npause_music(idmusica);\n"
        "stop_sound(idsonido);\nstop_music(idmusica);\n"
        "unload_resource(music, MUSIC_THEME);\n"
        "idmusica = play_music(MUSIC_THEME);\nstop_music(idmusica);\n}\n";
    assert(compile_text(script, source, output));
    vm_init(&vm); assert(vm_load_pcode(&vm, output)); vm_step_frame(&vm);
    assert(sound_calls == 1 && music_calls == 1 && unloaded == 1);
    assert(sound_paused == 1 && sound_stopped == 1 && music_paused == 1 && music_stopped == 1);
    assert(vm.header.variables[0].value.integer == 100);
    assert(vm.header.variables[1].value.long_integer == -1);
    unavailable = 1;
    vm_init(&vm); assert(vm_load_pcode(&vm, output)); vm_step_frame(&vm);
    assert(sound_calls == 2 && music_calls == 2 && unloaded == 2);
    assert(sound_paused == 1 && sound_stopped == 1 && music_paused == 1 && music_stopped == 1);
    assert(vm.header.variables[0].value.integer == -1);
    assert(!compile_text("WORLD {\nmissing = play_sound(1);\n}\n", source, output));
    assert(!compile_text("float id;\nWORLD {\nid = play_music(3);\n}\n", source, output));
    assert(!compile_text("int id;\nWORLD {\nstop_sound(missing);\n}\n", source, output));
    assert(!compile_text("int id;\nWORLD {\nid = play_sound(999);\n}\n", source, output));
    assert(!compile_text("int id;\nWORLD {\nbenchmark_metrics(id, id, id);\n}\n", source, output));
    assert(!compile_text("int id;\nWORLD {\nbenchmark_metrics(id, missing, id);\n}\n", source, output));
    assert(compile_text("ASSET music 3 \"music.wav\";\nWORLD {\nint id = play_music(3);\nstop_music(id);\n}\n", source, output));
    vm_init(&vm); assert(vm_load_pcode(&vm, output)); unavailable = 0; vm_step_frame(&vm);
    assert(vm.header.variables[0].value.integer == 101 && music_stopped == 2);
    remove(source); remove(output);
    puts("audio control tests passed");
    return 0;
}
