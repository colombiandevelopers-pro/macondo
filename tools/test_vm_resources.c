/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"
uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
static MacondoVM vm;
static int loads[7][256], unloads[7][256], draws, map_draws;
static int fail_sprite;
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    (void)path; loads[type][id]++;
    return !(type == ASSET_SPRITE && id == 2 && fail_sprite);
}
void hal_unload_resource(uint16_t id, uint8_t type) { unloads[type][id]++; }
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; return y >= 208; }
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
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; draws++; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; map_draws++; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; } uint8_t hal_render_mode(void) { return 0; } uint16_t hal_max_sprites(void) { return 64; } void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; } void hal_scroll_stop(void) {} void hal_scroll_draw(void) {}
static void run(uint8_t op, uint8_t a, uint8_t b, uint8_t c) {
    vm.code[0] = ENCODE_ABC(op, a, b, c);
    vm.code[1] = ENCODE_ABC(OP_RET, 0, 0, 0);
    vm_step_frame(&vm);
}
int main(void) {
    vm_init(&vm);
    vm.world_started = true;
    vm.header.code_len = 14;
    vm.header.entry_ip = 0;
    vm.header.asset_count = 4;
    vm.header.assets[0].id = 1; vm.header.assets[0].type = ASSET_SPRITE;
    vm.header.assets[1].id = 2; vm.header.assets[1].type = ASSET_SPRITE;
    vm.header.assets[2].id = 1; vm.header.assets[2].type = ASSET_MUSIC;
    vm.header.assets[3].id = 21; vm.header.assets[3].type = ASSET_TILED;
    vm.code[10] = ENCODE_ABC(OP_LOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    vm.code[11] = ENCODE_ABC(OP_LOAD_RESOURCE, 21, ASSET_TILED, 0);
    vm.header.blueprints[3].defined = 1;
    vm.header.blueprints[3].on_create_ip = 0xffff;
    vm.header.blueprints[3].on_update_ip = 0;
    int slot = vm_spawn(&vm, 3, 10, 10); assert(slot >= 0);
    run(OP_NOP, 0, 0, 0);
    assert(loads[ASSET_SPRITE][1] == 1 && loads[ASSET_MUSIC][1] == 1);
    assert(loads[ASSET_SPRITE][2] == 0 && loads[ASSET_TILED][21] == 0);
    vm.pool[slot].props[PROP_GRAPH] = 2;
    vm_render_frame(&vm);
    assert(draws == 0 && map_draws == 0);
    fail_sprite = 1;
    run(OP_LOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    run(OP_RESOURCE_READY, 0, ASSET_SPRITE, 2);
    assert(vm.shared_regs[0] == 0);
    fail_sprite = 0;
    run(OP_LOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    run(OP_LOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    assert(loads[ASSET_SPRITE][2] == 2); /* failed attempt + one successful load */
    run(OP_RESOURCE_READY, 0, ASSET_SPRITE, 2);
    assert(vm.shared_regs[0] == 1);
    vm_render_frame(&vm); assert(draws == 1);
    run(OP_LOAD_RESOURCE, 21, ASSET_TILED, 0);
    vm_render_frame(&vm); assert(map_draws == 1);
    run(OP_UNLOAD_RESOURCE, 21, ASSET_TILED, 0);
    vm_render_frame(&vm); assert(map_draws == 1);
    run(OP_UNLOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    run(OP_UNLOAD_RESOURCE, 2, ASSET_SPRITE, 0);
    assert(unloads[ASSET_SPRITE][2] == 1 && unloads[ASSET_MUSIC][1] == 0);
    vm_render_frame(&vm); assert(draws == 3); /* only the two map-check frames drew it */
    return 0;
}
