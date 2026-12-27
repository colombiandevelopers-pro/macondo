/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-side check for draw_sprite_world() in the shared native AOT core.
 * The generated game is combined with this main, so the Tiled camera applies
 * scroll X (player x 156 -> 28) and MACO_CAM_Y (16) before plat_draw_sprite. */
#include <assert.h>
#include <stdio.h>
#include "maco_rt.h"

static int16_t sprite_x[8], sprite_y[8];
static uint8_t sprite_graph[8], sprite_flip[8], sprite_count;

uint8_t maco_key_down(uint8_t key) { (void)key; return 0; }
uint8_t maco_key_pressed(uint8_t key) { (void)key; return 0; }
void maco_draw_text(MACO_TEXT text, int16_t x, int16_t y) { (void)text; (void)x; (void)y; }
void maco_draw_int(int16_t value, int16_t x, int16_t y) { (void)value; (void)x; (void)y; }
void maco_play_sound(uint8_t id) { (void)id; }
void maco_play_music(uint8_t id) { (void)id; }
void maco_stop_music(void) {}
void maco_stop_sound_effects(void) {}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_fade(uint8_t in, uint16_t frames) { (void)in; (void)frames; }
void maco_save_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
void maco_restore_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
void plat_init(void) {}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) { (void)level; (void)x; (void)y; return 0; }
void plat_begin_frame(void) {}
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) {
    if (sprite_count < 8) {
        sprite_graph[sprite_count] = graph;
        sprite_x[sprite_count] = x;
        sprite_y[sprite_count] = y;
        sprite_flip[sprite_count] = flip;
        sprite_count++;
    }
}
void plat_end_frame(uint8_t tiled, int16_t scroll_x) { (void)tiled; (void)scroll_x; }
void plat_clear_scene(void) {}
void plat_stop_music_if(uint8_t id) { (void)id; }

int main(void) {
    maco_native_start();
    maco_native_frame();
    assert(sprite_count == 2);
    assert(sprite_graph[0] == 5 && sprite_x[0] == 12 && sprite_y[0] == 104);
    assert(sprite_flip[0] == 0);
    assert(sprite_graph[1] == 5 && sprite_x[1] == 50 && sprite_y[1] == 60);
    assert(sprite_flip[1] == 0);
    puts("OK: AOT world sprite camera");
    return 0;
}
