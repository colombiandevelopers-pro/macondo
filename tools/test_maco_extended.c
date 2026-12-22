/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* End-to-end test: run P-code generated from test_maco_extended.maco. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
bool hal_platform_solid(uint8_t m,int16_t x,int16_t y) { (void)m;(void)x;(void)y; return false; }
void hal_play_sound(uint16_t n) { (void)n; }
void hal_stop_sound_effects(void) {}
void hal_play_music(uint16_t n) { (void)n; }
void hal_stop_music(void) {}
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r,uint8_t g,uint8_t b) { (void)r;(void)g;(void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; }
void hal_draw_background_layer(uint16_t n,uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id,uint8_t type,const char* path) { (void)id;(void)type;(void)path;return true; }
void hal_unload_resource(uint16_t id,uint8_t type) { (void)id;(void)type; }
void hal_draw_sprite(uint16_t n,int16_t x,int16_t y,uint8_t f) { (void)n;(void)x;(void)y;(void)f; }
static int text_draws;
void hal_draw_text(const char* t,int16_t x,int16_t y,uint8_t c) {
    (void)t;(void)x;(void)y;(void)c; text_draws++;
}
void hal_draw_tilemap(int16_t x,uint8_t n) { (void)x;(void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; }
uint8_t hal_render_mode(void) { return 0; }
uint16_t hal_max_sprites(void) { return 64; }
void hal_scroll_start(uint8_t t,uint16_t i,int16_t x,int16_t y) { (void)t;(void)i;(void)x;(void)y; }
void hal_scroll_stop(void) {}
void hal_scroll_draw(void) {}
void hal_set_mode(int16_t w,int16_t h) { (void)w;(void)h; }
int16_t hal_play_sound_handle(uint16_t id) { (void)id; return -1; }
int16_t hal_play_music_handle(uint16_t id) { (void)id; return -1; }
void hal_stop_sound_handle(int16_t h) { (void)h; }
void hal_pause_sound_handle(int16_t h) { (void)h; }
void hal_stop_music_handle(int16_t h) { (void)h; }
void hal_pause_music_handle(int16_t h) { (void)h; }

static MacondoVM vm;
static int value(const char* name) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++)
        if (!strcmp(vm.header.variables[i].name,name)) return vm.header.variables[i].value.integer;
    assert(!"variable missing"); return 0;
}
static const char* text_value(const char* name) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++)
        if (!strcmp(vm.header.variables[i].name,name)) return vm.header.variables[i].value.string;
    assert(!"variable missing"); return "";
}
int main(int argc,char** argv) {
    assert(argc==2);
    vm_init(&vm);
    assert(vm_load_pcode(&vm,argv[1]));
    vm_step_frame(&vm);
    assert(value("length")==19);
    assert(value("position")==6);
    assert(value("number")==-123);
    assert(!strcmp(text_value("visible"),"HELLO"));
    assert(!strcmp(text_value("part"),"WORLD"));
    assert(!strcmp(text_value("number_text"),"77"));
    assert(!strcmp(text_value("formatted"),"HP 3/9"));
    assert(value("width")==16 && value("height")==12);
    assert(value("tile")==5 && value("solid")==1 && value("event")==7);
    assert(value("math1")==2005);
    assert(value("math2")==16);
    assert(value("math3")==50);
    assert(value("result")==-98);
    vm_render_frame(&vm);
    assert(text_draws > 0);
    puts("OK: extended math, strings and scripted tilemaps");
    return 0;
}
