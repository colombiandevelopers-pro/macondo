/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host harness for tools/test_maco_strings_aot.maco compiled with native_aot. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "maco_rt.h"

extern int16_t maco_v6, maco_v7, maco_v8, maco_v9, maco_v10;
extern const char *maco_s0;
extern char *maco_s1, *maco_s2, *maco_s3, *maco_s4, *maco_s5;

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
uint8_t plat_solid(uint8_t l, int16_t x, int16_t y) { (void)l; (void)x; (void)y; return 0; }
void plat_begin_frame(void) {}
void plat_draw_sprite(uint8_t g, int16_t x, int16_t y, uint8_t f) { (void)g; (void)x; (void)y; (void)f; }
void plat_end_frame(uint8_t t, int16_t x) { (void)t; (void)x; }
void plat_clear_scene(void) {}
void plat_stop_music_if(uint8_t id) { (void)id; }

int main(void) {
    maco_init_vars();
    maco_event_world();
    assert(maco_v6 == 19);
    assert(maco_v7 == 6);
    assert(maco_v8 == -123);
    assert(maco_v9 == -98);
    assert(maco_v10 == 2000);
    assert(strcmp(maco_s0, "HELLO|WORLD|MACONDO") == 0);
    assert(strcmp(maco_s1, "HELLO") == 0);
    assert(strcmp(maco_s2, "WORLD") == 0);
    assert(strcmp(maco_s3, "77") == 0);
    assert(strcmp(maco_s4, "HP 3/9") == 0);
    assert(strcmp(maco_s5, "SCORE 500") == 0);
    puts("OK: AOT string services");
    return 0;
}
