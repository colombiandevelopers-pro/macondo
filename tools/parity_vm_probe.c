/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Headless desktop-VM probe for tools/test_profile_parity.py.
 * Usage: parity_vm_probe game.pcode "profile-spec" frames trace.txt
 * Runs the real VM (src/vm/vm.c) with the target profile, the scripted input of
 * parity_input.h and a stub HAL, and writes one state line per frame. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"
#include "parity_input.h"

static MacondoVM vm;
int parity_frame;

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
bool hal_key_down(HalKey k) { return parity_down((unsigned)k) != 0; }
bool hal_key_pressed(HalKey k) { return parity_pressed((unsigned)k) != 0; }
/* Same rules as hal_raylib.c: a bound script map wins, otherwise the 640x240
   world bounds of the console plat_solid() and the shared synthetic floor. */
static const uint16_t* bound_cells;
static const uint8_t* bound_solid;
static uint8_t bound_w, bound_h;
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) {
    (void)m;
    if (bound_cells && bound_solid) {
        int cx = x / 16, cy = y / 16;
        if (x < 0 || y < 0 || cx >= bound_w || cy >= bound_h) return true;
        return bound_solid[cy * bound_w + cx] != 0;
    }
    if (x < 0 || x >= 640 || y >= 240) return true;
    if (y < 0) return false;
    return parity_solid(x, y) != 0;
}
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
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) {
    bound_cells = c; bound_solid = s; bound_w = w; bound_h = h;
}
void hal_script_map_clear(void) { bound_cells = NULL; bound_solid = NULL; }
void hal_set_render_mode(uint8_t m) { (void)m; }
uint8_t hal_render_mode(void) { return 0; }
uint16_t hal_max_sprites(void) { return 4096; }
void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; }
void hal_scroll_stop(void) {}
void hal_scroll_draw(void) {}
void hal_set_video_mode(int16_t m) { (void)m; }
void hal_set_layer_scroll(uint8_t l, int16_t x, int16_t y) { (void)l; (void)x; (void)y; }
void hal_set_layer_affine(uint8_t l, int16_t sx, int16_t sy, int16_t a, int16_t px, int16_t py) {
    (void)l; (void)sx; (void)sy; (void)a; (void)px; (void)py;
}
void hal_set_hdma_effect(uint8_t e, int16_t p1, int16_t p2) { (void)e; (void)p1; (void)p2; }
void hal_draw_sprite_ex(uint16_t n, int16_t x, int16_t y, uint8_t f, int16_t sx, int16_t sy,
                        int16_t a, uint8_t alpha) {
    (void)n; (void)x; (void)y; (void)f; (void)sx; (void)sy; (void)a; (void)alpha;
}
void hal_set_blend(uint8_t m, uint8_t a) { (void)m; (void)a; }
void hal_set_mosaic(uint8_t l) { (void)l; }
void hal_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) {
    (void)x1; (void)y1; (void)x2; (void)y2;
}
void hal_set_reverb(uint8_t d) { (void)d; }
void hal_set_audio_pan(int16_t h, int16_t p) { (void)h; (void)p; }

static void dump(FILE* out, int frame) {
    uint16_t i;
    fprintf(out, "F%d", frame);
    for (i = 0; i < vm.pool_count; i++) {
        const Entity* e = &vm.pool[i];
        if (!e->active) continue;
        fprintf(out, " %u:%u,%d,%d,%d,%d,%d,%d", i, e->type_id, e->props[0], e->props[1], e->props[2],
                e->props[3], e->props[4], e->props[5]);
    }
    fprintf(out, " |");
    for (i = 0; i < vm.header.variable_count && i < MAX_VARIABLES; i++) {
        const VariableEntry* v = &vm.header.variables[i];
        if (v->type == VAR_INT || v->type == VAR_LONG)
            fprintf(out, " v%u=%d", v->id, (int16_t)v->value.integer);
    }
    fputc('\n', out);
}

int main(int argc, char** argv) {
    FILE* out;
    int frames, f;
    if (argc != 5) { fprintf(stderr, "usage: %s game.pcode spec frames trace.txt\n", argv[0]); return 2; }
    vm_init(&vm);
    remove("parity.sav");          /* each run starts without saved records */
    vm_set_save_path("parity.sav");
    if (argv[2][0] && !vm_profile_configure(&vm, argv[2])) { fprintf(stderr, "bad profile spec\n"); return 2; }
    if (!vm_load_pcode(&vm, argv[1])) { fprintf(stderr, "cannot load %s\n", argv[1]); return 2; }
    vm_profile_check_program(&vm);
    frames = atoi(argv[3]);
    out = fopen(argv[4], "w");
    if (!out) return 2;
    for (f = 0; f < frames; f++) {
        parity_frame = f;
        vm_step_frame(&vm);
        dump(out, f);
        vm_render_frame(&vm);
    }
    fclose(out);
    vm_profile_report(&vm);
    return 0;
}
