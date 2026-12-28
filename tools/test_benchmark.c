/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"
static MacondoVM vm;
static uint32_t clock_ms;
static uint16_t clock_hz = 1000;
static int pressed = -1, sprite_calls, scroll_starts, scroll_stops, scroll_draws, render_mode_value = 1;
uint16_t hal_benchmark_clock(void) { return (uint16_t)clock_ms; }
uint16_t hal_benchmark_clock_hz(void) { return clock_hz; }
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_play_sound(uint16_t id) { (void)id; }
void hal_play_music(uint16_t id) { (void)id; }
void hal_stop_sound_effects(void) {}
void hal_stop_music(void) {}
bool hal_key_down(HalKey k) { return (int)k == pressed; }
bool hal_key_pressed(HalKey k) { return (int)k == pressed; }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; (void)y; return false; }
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { (void)r; (void)g; (void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) { sprite_calls = 0; }
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; sprite_calls++; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { render_mode_value = m; }
uint8_t hal_render_mode(void) { return (uint8_t)render_mode_value; }
uint16_t hal_max_sprites(void) { return 64; }
void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; scroll_starts++; }
void hal_scroll_stop(void) { scroll_stops++; }
void hal_scroll_draw(void) { scroll_draws++; }
void hal_set_video_mode(int16_t mode) { (void)mode; }
void hal_set_layer_scroll(uint8_t layer, int16_t x, int16_t y) { (void)layer; (void)x; (void)y; }
void hal_set_layer_affine(uint8_t l, int16_t a, int16_t b, int16_t c, int16_t d, int16_t e) { (void)l;(void)a;(void)b;(void)c;(void)d;(void)e; }
void hal_set_hdma_effect(uint8_t t, int16_t a, int16_t b) { (void)t;(void)a;(void)b; }
void hal_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t f, int16_t sx, int16_t sy, int16_t a, uint8_t al) { (void)id;(void)x;(void)y;(void)f;(void)sx;(void)sy;(void)a;(void)al; }
void hal_set_blend(uint8_t m, uint8_t a) { (void)m;(void)a; }
void hal_set_mosaic(uint8_t l) { (void)l; }
void hal_set_window(int16_t a, int16_t b, int16_t c, int16_t d) { (void)a;(void)b;(void)c;(void)d; }
void hal_set_reverb(uint8_t d) { (void)d; }
void hal_set_audio_pan(int16_t h, int16_t p) { (void)h;(void)p; }
static int value(const char* name) {
    for (int i = 0; i < vm.header.variable_count; i++)
        if (!strcmp(vm.header.variables[i].name, name)) return (int)vm.header.variables[i].value.integer;
    assert(0); return -1;
}
static int active(void) {
    int count = 0;
    for (int i = 0; i < MAX_ENTITIES; i++) if (vm.pool[i].active) count++;
    return count;
}
static void frame(int key) {
    pressed = key; vm_step_frame(&vm); vm_render_frame(&vm); clock_ms += 20;
}
int main(int argc, char** argv) {
    assert(argc == 2);
    vm_init(&vm); assert(vm_load_pcode(&vm, argv[1]));
    frame(-1); assert(active() == 29 && sprite_calls == 28);
    for (int i = 0; i < 51; i++) frame(-1);
    assert(value("fps") == 50 && value("entities") == 29 && value("sprites") == 28);
    assert(value("limit") == 64);
    /* Desktop spawns 32 waves (256 actors) per held-FIRE frame; the host
       hal_max_sprites()=64 submits 64 and counts the rest as culled. */
    frame(HAL_KEY_FIRE);
    frame(-1);
    assert(value("level") == 1 && active() == 285);
    assert(value("entities") == 285 && value("sprites") == 64 && value("culled") == 220);
    frame(HAL_KEY_FIRE);
    frame(-1);
    assert(value("level") == 1 && active() == 285);
    frame(HAL_KEY_UP); assert(vm.tilemap_enabled && active() == 285 && value("layer") == 1);
    frame(HAL_KEY_UP); assert(!vm.tilemap_enabled && vm.scroll_active && scroll_starts == 1);
    frame(-1); assert(scroll_draws >= 2);
    frame(HAL_KEY_UP); assert(vm.scroll_active && vm.scroll_type == ASSET_SPRITE && scroll_starts == 2);
    frame(HAL_KEY_DOWN); assert(!vm.tilemap_enabled && !vm.scroll_active && value("layer") == 0);
    frame(HAL_KEY_LEFT); assert(render_mode_value == 2 && value("mode") == 2);
    frame(HAL_KEY_LEFT); assert(render_mode_value == 0);
    frame(HAL_KEY_ENTER); frame(-1);
    assert(value("level") == 0 && active() == 29 && value("sprites") == 28);
    vm.benchmark_started = false; clock_ms = 65500;
    for (int i = 0; i < 52; i++) frame(-1);
    assert(value("fps") == 50); /* 16-bit clock wrapped */
    clock_hz = 0; frame(-1); assert(value("fps") == -1);
    puts("benchmark tests passed");
    return 0;
}
