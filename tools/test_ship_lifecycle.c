/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"
#include "../src/hal/ps1_input.h"
#define START (1u << 3)
static Ps1InputState input = {0xffff, 0xffff};
uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
static MacondoVM vm;
bool hal_key_down(HalKey k) { return ps1_input_down(&input, k == HAL_KEY_ENTER ? START : 0); }
bool hal_key_pressed(HalKey k) { return ps1_input_pressed(&input, k == HAL_KEY_ENTER ? START : 0); }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; (void)y; return false; }
void hal_play_sound(uint16_t n) { (void)n; }
void hal_stop_sound_effects(void) {}
void hal_play_music(uint16_t n) { (void)n; }
void hal_stop_music(void) {}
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
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; } uint8_t hal_render_mode(void) { return 0; } uint16_t hal_max_sprites(void) { return 64; } void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; } void hal_scroll_stop(void) {} void hal_scroll_draw(void) {}
int main(int argc, char** argv) {
    assert(argc == 2);
    FILE* file = fopen(argv[1], "rb"); assert(file);
    vm_init(&vm);
    assert(fread(&vm.header, sizeof(vm.header), 1, file) == 1);
    assert(vm.header.magic == PCODE_MAGIC && vm.header.code_len <= MAX_CODE_SIZE);
    assert(fread(vm.code, sizeof(uint32_t), vm.header.code_len, file) == vm.header.code_len);
    fclose(file);
    VariableEntry* state = NULL;
    for (int i = 0; i < vm.header.variable_count; i++)
        if (!strcmp(vm.header.variables[i].name, "game_state")) state = &vm.header.variables[i];
    assert(state);
    ps1_input_sample(&input, 0xffff); vm_step_frame(&vm);
    Entity* controller = NULL;
    for (int i = 0; i < MAX_ENTITIES; i++) if (vm.pool[i].active) controller = &vm.pool[i];
    assert(controller);
    for (int cycle = 0; cycle < 4; cycle++) {
        ps1_input_sample(&input, (uint16_t)~START); vm_step_frame(&vm);
        assert(state->value.integer == 1);
        int active = 0;
        for (int i = 0; i < MAX_ENTITIES; i++) if (vm.pool[i].active) active++;
        assert(active == 6); /* controller, player, four enemies */
        ps1_input_sample(&input, 0xffff);
        state->value.integer = 2;
        for (int i = 0; i < 70; i++) vm_step_frame(&vm);
        assert(state->value.integer == 2 && controller->active);
        for (int i = 0; i < MAX_ENTITIES; i++)
            assert(!vm.pool[i].active || &vm.pool[i] == controller);
        ps1_input_sample(&input, (uint16_t)~START); vm_step_frame(&vm);
        assert(state->value.integer == 3);
        ps1_input_sample(&input, 0xffff);
        for (int i = 0; i < 35; i++) vm_step_frame(&vm);
        assert(state->value.integer == 0);
    }
    return 0;
}
