/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-side check for OP_DRAW_SPRITE_WORLD in the desktop VM with a Loopy
 * profile (256x224, cam_y=16).  Both world and screen draw queues must keep
 * their order and world sprites subtract scroll X and cam_y. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"

static int16_t sprite_x[8], sprite_y[8];
static uint8_t sprite_graph[8], sprite_count;

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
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
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n; (void)l; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    (void)id; (void)type; (void)path; return true;
}
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_draw_sprite(uint16_t id, int16_t x, int16_t y, uint8_t flip) {
    (void)flip;
    if (sprite_count < 8) {
        sprite_graph[sprite_count] = (uint8_t)id;
        sprite_x[sprite_count] = x;
        sprite_y[sprite_count] = y;
        sprite_count++;
    }
}
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) {
    (void)t; (void)x; (void)y; (void)c;
}
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) {
    (void)c; (void)s; (void)w; (void)h;
}
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; }
uint8_t hal_render_mode(void) { return 0; }
uint16_t hal_max_sprites(void) { return 64; }
void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) {
    (void)t; (void)i; (void)x; (void)y;
}
void hal_scroll_stop(void) {}
void hal_scroll_draw(void) {}
void hal_set_mode(int16_t w, int16_t h) { (void)w; (void)h; }
int16_t hal_play_sound_handle(uint16_t id) { (void)id; return -1; }
int16_t hal_play_music_handle(uint16_t id) { (void)id; return -1; }
void hal_stop_sound_handle(int16_t h) { (void)h; }
void hal_pause_sound_handle(int16_t h) { (void)h; }
void hal_stop_music_handle(int16_t h) { (void)h; }
void hal_pause_music_handle(int16_t h) { (void)h; }
void hal_set_video_mode(int16_t mode) { (void)mode; }
void hal_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) { (void)layer; (void)sx; (void)sy; }
void hal_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy, int16_t angle,
                          int16_t px, int16_t py) {
    (void)layer; (void)sx; (void)sy; (void)angle; (void)px; (void)py;
}
void hal_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) { (void)type; (void)p1; (void)p2; }
void hal_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                        int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    (void)id; (void)x; (void)y; (void)flip; (void)sx; (void)sy; (void)angle; (void)alpha;
}
void hal_set_blend(uint8_t mode, uint8_t alpha) { (void)mode; (void)alpha; }
void hal_set_mosaic(uint8_t level) { (void)level; }
void hal_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)x1; (void)y1; (void)x2; (void)y2;
}
void hal_set_reverb(uint8_t depth) { (void)depth; }
void hal_set_audio_pan(int16_t handle, int16_t pan) { (void)handle; (void)pan; }

int main(int argc, char** argv) {
    static MacondoVM vm;
    assert(argc == 2);
    vm_init(&vm);
    assert(vm_profile_configure(&vm,
        "name=loopy;entities=32;arrays=1024;view=256x224;cam_y=16;hz=60;"
        "features=text,tilemap,audio,fade,save,random,strings,mode"));
    assert(vm_load_pcode(&vm, argv[1]));
    vm_step_frame(&vm);
    vm_render_frame(&vm);
    assert(sprite_count == 2);
    assert(sprite_graph[0] == 5 && sprite_x[0] == 12 && sprite_y[0] == 104);
    assert(sprite_graph[1] == 5 && sprite_x[1] == 50 && sprite_y[1] == 60);
    puts("OK: VM world sprite camera");
    return 0;
}
