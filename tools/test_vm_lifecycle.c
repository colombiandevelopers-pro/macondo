/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-side lifecycle regression, linked with the real VM. */
#include <assert.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
static MacondoVM vm;
static int map_draws, background_draws, stopped_effects, stopped_music;
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; return y >= 208; }
void hal_play_sound(uint16_t n) { (void)n; }
void hal_stop_sound_effects(void) { stopped_effects++; }
void hal_play_music(uint16_t n) { (void)n; }
void hal_stop_music(void) { stopped_music++; }
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { (void)r; (void)g; (void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; background_draws++; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; map_draws++; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; } uint8_t hal_render_mode(void) { return 0; } uint16_t hal_max_sprites(void) { return 64; } void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; } void hal_scroll_stop(void) {} void hal_scroll_draw(void) {}

static void run_controller(OpCode op, uint8_t argument) {
    vm.code[0] = ENCODE_ABC(op, argument, 0, 0);
    vm.code[1] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm_step_frame(&vm);
}
int main(void) {
    vm_init(&vm);
    vm.world_started = true;
    vm.header.entry_ip = 0;
    vm.header.code_len = 2;
    vm.header.asset_count = 2;
    vm.header.assets[0].type = ASSET_TILED; vm.header.assets[0].id = 21;
    vm.header.assets[1].type = ASSET_TILED; vm.header.assets[1].id = 22;
    for (int i = 0; i < 4; i++) {
        vm.header.blueprints[i].defined = 1;
        vm.header.blueprints[i].on_create_ip = 0xffff;
        vm.header.blueprints[i].on_update_ip = 0xffff;
    }
    vm.header.blueprints[3].on_update_ip = 0;
    int controller_slot = vm_spawn(&vm, 3, 0, 0);
    int one = vm_spawn(&vm, 1, 100, 200);
    int two = vm_spawn(&vm, 1, 200, 200);
    int keep = vm_spawn(&vm, 2, 300, 100);
    assert(controller_slot >= 0 && one >= 0 && two >= 0 && keep >= 0);
    vm.background_id = 25;
    run_controller(OP_DESTROY_ENTITIES, 1);
    assert(!vm.pool[one].active && !vm.pool[two].active && vm.pool[keep].active);
    assert(vm.pool[controller_slot].active && vm.tilemap_enabled);
    assert(vm_spawn(&vm, 1, 20, 200) == one); /* released slots are immediately reused */
    run_controller(OP_SET_TILEMAP, 22);
    assert(vm.tilemap_enabled && vm.platform_level == 1);
    run_controller(OP_CLEAR_TILEMAP, 0);
    assert(!vm.tilemap_enabled && vm.platform_level == 0);
    vm_render_frame(&vm);
    assert(map_draws == 0 && background_draws == 1);
    run_controller(OP_SET_TILEMAP, 21);
    vm_render_frame(&vm);
    assert(map_draws == 1);
    run_controller(OP_CLEAR_BACKGROUND, 0);
    assert(vm.background_id == 0);
    vm.background_id = 25;
    run_controller(OP_STOP_SOUND_EFFECTS, 0);
    run_controller(OP_STOP_MUSIC, 0);
    assert(stopped_effects == 1 && stopped_music == 1);
    run_controller(OP_CLEAR_SCENE, 0);
    assert(stopped_effects == 2 && stopped_music == 1);
    assert(vm.pool[controller_slot].active && !vm.pool[one].active && !vm.pool[keep].active);
    assert(vm.background_id == 0 && !vm.tilemap_enabled && vm.platform_level == 0);
    vm.background_id = 25;
    run_controller(OP_DESTROY_ENTITIES, 3); /* destroys caller and terminates the event */
    assert(!vm.pool[controller_slot].active && vm.background_id == 25);
    int new_controller = vm_spawn(&vm, 3, 0, 0);
    assert(new_controller == controller_slot);
    vm_spawn(&vm, 2, 100, 100);
    run_controller(OP_DESTROY_ALL, 0);
    for (int i = 0; i < MAX_ENTITIES; i++) assert(!vm.pool[i].active);

    /* A child clears its creator and reuses its slot during ON_CREATE. */
    vm_init(&vm);
    vm.header.entry_ip = 0;
    vm.header.code_len = 10;
    for (int i = 0; i < 3; i++) {
        vm.header.blueprints[i].defined = 1;
        vm.header.blueprints[i].on_create_ip = 0xffff;
        vm.header.blueprints[i].on_update_ip = 0xffff;
    }
    vm.header.blueprints[0].on_create_ip = 0;
    vm.header.blueprints[1].on_create_ip = 5;
    vm.code[0] = ENCODE_AI(OP_LOADI, 1, 10);
    vm.code[1] = ENCODE_AI(OP_LOADI, 2, 10);
    vm.code[2] = ENCODE_ABC(OP_SPAWN, 1, 1, 2);
    vm.code[3] = ENCODE_ABC(OP_DRAW_BACKGROUND, 77, 0, 0);
    vm.code[4] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm.code[5] = ENCODE_ABC(OP_CLEAR_SCENE, 0, 0, 0);
    vm.code[6] = ENCODE_AI(OP_LOADI, 1, 20);
    vm.code[7] = ENCODE_AI(OP_LOADI, 2, 20);
    vm.code[8] = ENCODE_ABC(OP_SPAWN, 2, 1, 2);
    vm.code[9] = ENCODE_ABC(OP_RET, 0, 0, 0);
    assert(vm_spawn(&vm, 0, 0, 0) == -1);
    assert(vm.pool[0].active && vm.pool[0].type_id == 2);
    assert(vm.pool[1].active && vm.pool[1].type_id == 1);
    assert(vm.background_id == 0);

    /* Left shifts keep the low 16 bits and reject out-of-range counts. */
    vm_init(&vm);
    vm.header.entry_ip = 0;
    vm.header.code_len = 6;
    vm.code[0] = ENCODE_AI(OP_LOADI, 1, -1);
    vm.code[1] = ENCODE_AI(OP_LOADI, 2, 15);
    vm.code[2] = ENCODE_ABC(OP_SHL, 3, 1, 2);
    vm.code[3] = ENCODE_AI(OP_LOADI, 2, 16);
    vm.code[4] = ENCODE_ABC(OP_SHL, 4, 1, 2);
    vm.code[5] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm_step_frame(&vm);
    assert(vm.shared_regs[3] == -32768 && vm.shared_regs[4] == 0);

    /* Function calls also work with MACONDO_ARRAY_CELLS=0 (Dreamcast).
     * Return resumes the caller rather than ending its WORLD event. */
    vm_init(&vm);
    vm.header.entry_ip = 3;
    vm.header.code_len = 8;
    vm.header.variable_count = 1;
    vm.header.variables[0].id = 0;
    vm.header.variables[0].scope = VAR_GLOBAL;
    vm.header.variables[0].type = VAR_INT;
    vm.code[0] = ENCODE_AI(OP_LOADI, 1, 41);
    vm.code[1] = ENCODE_ABC(OP_STORE_VAR, 0, 1, 0);
    vm.code[2] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm.code[3] = ENCODE_AI(OP_CALL, 0, 0);
    vm.code[4] = ENCODE_ABC(OP_LOAD_VAR, 1, 0, 0);
    vm.code[5] = ENCODE_ABC(OP_ADDI, 1, 1, 1);
    vm.code[6] = ENCODE_ABC(OP_STORE_VAR, 0, 1, 0);
    vm.code[7] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm_step_frame(&vm);
    assert(vm.header.variables[0].value.integer == 42);
    return 0;
}
