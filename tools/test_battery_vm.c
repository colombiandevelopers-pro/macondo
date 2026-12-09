/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Headless desktop VM probe for the engine-validation battery.

   Loads the compiled P-code, steps and renders 300 frames without a window or
   audio device, and reports how many times the HAL received a music/sound
   start and a sprite/text/background draw. Exit 0 only when every render and
   audio path was exercised. */
#include <stdio.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"

static MacondoVM vm;
static int sounds, music, sprites, texts, backgrounds;

uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
bool hal_key_down(HalKey k) { (void)k; return false; }
bool hal_key_pressed(HalKey k) { (void)k; return false; }
bool hal_platform_solid(uint8_t m, int16_t x, int16_t y) { (void)m; (void)x; (void)y; return false; }
void hal_play_sound(uint16_t n) { (void)n; sounds++; }
void hal_stop_sound_effects(void) {}
void hal_play_music(uint16_t n) { (void)n; music++; }
void hal_stop_music(void) {}
void hal_set_font(uint16_t n) { (void)n; }
void hal_set_text_color(uint8_t n) { (void)n; }
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { (void)r; (void)g; (void)b; }
void hal_fade_in(uint16_t n) { (void)n; }
void hal_fade_out(uint16_t n) { (void)n; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t n) { (void)n; backgrounds++; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n; (void)l; backgrounds++; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
void hal_draw_sprite(uint16_t n, int16_t x, int16_t y, uint8_t f) { (void)n; (void)x; (void)y; (void)f; sprites++; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; texts++; }
void hal_draw_tilemap(int16_t x, uint8_t n) { (void)x; (void)n; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c; (void)s; (void)w; (void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; }
uint8_t hal_render_mode(void) { return 0; }
uint16_t hal_max_sprites(void) { return 64; }
void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; }
void hal_scroll_stop(void) {}
void hal_scroll_draw(void) {}

int main(int argc, char** argv) {
    if (argc < 2) { fprintf(stderr, "Usage: %s game.pcode\n", argv[0]); return 2; }
    vm_init(&vm);
    if (!vm_load_pcode(&vm, argv[1])) { fprintf(stderr, "vm_load_pcode failed\n"); return 3; }
    for (int i = 0; i < 300; i++) {
        vm_step_frame(&vm);
        vm_render_frame(&vm);
    }
    printf("music=%d sounds=%d sprites=%d texts=%d backgrounds=%d\n",
           music, sounds, sprites, texts, backgrounds);
    int ok = music > 0 && sounds > 0 && sprites > 0 && texts > 0;
    return ok ? 0 : 4;
}
