/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host harness for tools/test_maco_script_map_aot.maco. */
#include <assert.h>
#include <stdio.h>
#include "maco_rt.h"

extern int16_t maco_v0, maco_v1, maco_v2, maco_v3, maco_v4, maco_v5;

void plat_map_dirty(uint8_t tx, uint8_t ty) { (void)tx; (void)ty; }
void plat_map_dirty_all(void) {}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    int cell;
    (void)level;
    if (x < 0 || x >= 640 || y >= 240) return 1;
    if (y < 0) return 0;
    cell = (y >> 4) * 40 + (x >> 4);
    return maco_script_map_solid[cell] == 0xFF ? 0 : maco_script_map_solid[cell];
}
uint8_t maco_key_down(uint8_t key) { (void)key; return 0; }
uint8_t maco_key_pressed(uint8_t key) { (void)key; return 0; }
void maco_draw_text(const char *t, int16_t x, int16_t y) { (void)t; (void)x; (void)y; }
void maco_draw_int(int16_t v, int16_t x, int16_t y) { (void)v; (void)x; (void)y; }
void maco_play_sound(uint8_t id) { (void)id; }
void maco_play_music(uint8_t id) { (void)id; }
void maco_stop_music(void) {}
void maco_stop_sound_effects(void) {}
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { (void)r; (void)g; (void)b; }
void maco_fade(uint8_t in, uint16_t frames) { (void)in; (void)frames; }
void maco_save_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
void maco_restore_var(uint8_t id, int16_t *v) { (void)id; (void)v; }
void plat_init(void) {}
void plat_begin_frame(void) {}
void plat_draw_sprite(uint8_t g, int16_t x, int16_t y, uint8_t f) { (void)g; (void)x; (void)y; (void)f; }
void plat_end_frame(uint8_t t, int16_t x) { (void)t; (void)x; }
void plat_clear_scene(void) {}
void plat_stop_music_if(uint8_t id) { (void)id; }

int main(void) {
    maco_init_vars();
    maco_event_world();
    assert(maco_v3 == 40);
    assert(maco_v4 == 15);
    /* (4,9) is air above the forced height-10 ground row. */
    assert(maco_v5 == 0);
    assert(maco_v1 == 7);
    assert(maco_v0 == 3);
    assert(maco_v2 == 1);
    assert(maco_script_map_active);
    assert(maco_map_get(4, 10) == 2 || maco_map_get(4, 10) == 1);
    puts("OK: AOT scripted tilemap");
    return 0;
}
