/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* HAL GBA - libtonc */
#include "hal_gfx.h"
#include "hal_audio_fallback.h"

#ifdef MACONDO_LIBTONC
#include <tonc.h>
#endif
#ifdef MACONDO_FX_ENABLE
#include "../fx/fx_hal.h"
#endif

void hal_init(int16_t width, int16_t height, const char* title) {
#ifdef MACONDO_LIBTONC
    irq_init(NULL);
    irq_enable(II_VBLANK);
    REG_DISPCNT = DCNT_MODE0 | DCNT_BG0;
#endif
#ifdef MACONDO_FX_ENABLE
    fx_hal_init(FX_VIDEO_FRAMEBUFFER);
#endif
    (void)width; (void)height; (void)title;
}
void hal_shutdown(void) {}
bool hal_should_close(void) { return false; }
bool hal_load_sprite(uint16_t id, const char* path) { (void)id; (void)path; return true; }
void hal_unload_all_sprites(void) {}
void hal_clear_background(void) {}
void hal_begin_frame(void) {
#ifdef MACONDO_LIBTONC
    VBlankIntrWait();
    key_poll();
#endif
#ifdef MACONDO_FX_ENABLE
    fx_hal_begin_frame();
#endif
}
void hal_draw_sprite(uint16_t id, int16_t x, int16_t y, uint8_t flip) {
#ifdef MACONDO_LIBTONC
    if (x >= 0 && x < 240 && y >= 0 && y < 160) m3_plot(x, y, 0x7FFF);
#endif
    (void)id; (void)flip;
}
void hal_draw_text(const char* text, int16_t x, int16_t y, uint8_t color) {
    (void)text; (void)x; (void)y; (void)color;
}
void hal_set_font(uint16_t font_id) { (void)font_id; }
void hal_set_text_color(uint8_t color_id) { (void)color_id; }
void hal_draw_tilemap(int16_t scroll_x, uint8_t map_id) { (void)scroll_x; (void)map_id; }
void hal_script_map_bind(const uint16_t* cells, const uint8_t* solid, uint8_t width, uint8_t height) {
    (void)cells; (void)solid; (void)width; (void)height;
}
void hal_script_map_clear(void) {}
bool hal_platform_solid(uint8_t map_id, int16_t world_x, int16_t world_y) {
    (void)map_id;
    return world_x < 0 || world_x >= 640 || world_y >= 224;
}
void hal_end_frame(void) {
#ifdef MACONDO_FX_ENABLE
    fx_hal_end_frame();
#endif
}
bool hal_load_sound(uint16_t id, const char* path) { (void)id; (void)path; return true; }
void hal_play_sound(uint16_t id) { (void)id; }
void hal_stop_sound_effects(void) {}
void hal_unload_all_sounds(void) {}
bool hal_load_music(uint16_t id, const char* path) { (void)id; (void)path; return false; }
void hal_play_music(uint16_t id) { (void)id; }
void hal_stop_music(void) {}
void hal_unload_all_music(void) {}
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) { (void)id; (void)type; (void)path; return true; }
void hal_unload_resource(uint16_t id, uint8_t type) { (void)id; (void)type; }
uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
bool hal_key_down(HalKey key) {
#ifdef MACONDO_LIBTONC
    u16 k = key_curr_state();
    switch (key) {
        case HAL_KEY_LEFT: return (k & KEY_LEFT) != 0;
        case HAL_KEY_RIGHT: return (k & KEY_RIGHT) != 0;
        case HAL_KEY_UP: return (k & KEY_UP) != 0;
        case HAL_KEY_DOWN: return (k & KEY_DOWN) != 0;
        case HAL_KEY_FIRE: return (k & KEY_A) != 0;
        case HAL_KEY_ESC: return (k & KEY_B) != 0;
        case HAL_KEY_ENTER: return (k & KEY_START) != 0;
        case HAL_KEY_SELECT: return (k & KEY_SELECT) != 0;
        case HAL_KEY_L: return (k & KEY_L) != 0;
        case HAL_KEY_R: return (k & KEY_R) != 0;
        default: return false;
    }
#else
    (void)key; return false;
#endif
}
bool hal_key_pressed(HalKey key) {
#ifdef MACONDO_LIBTONC
    u16 k = key_hit(KEY_MASK);
    switch (key) {
        case HAL_KEY_LEFT: return (k & KEY_LEFT) != 0;
        case HAL_KEY_RIGHT: return (k & KEY_RIGHT) != 0;
        case HAL_KEY_UP: return (k & KEY_UP) != 0;
        case HAL_KEY_DOWN: return (k & KEY_DOWN) != 0;
        case HAL_KEY_FIRE: return (k & KEY_A) != 0;
        case HAL_KEY_ESC: return (k & KEY_B) != 0;
        case HAL_KEY_ENTER: return (k & KEY_START) != 0;
        case HAL_KEY_SELECT: return (k & KEY_SELECT) != 0;
        case HAL_KEY_L: return (k & KEY_L) != 0;
        case HAL_KEY_R: return (k & KEY_R) != 0;
        default: return false;
    }
#else
    (void)key; return false;
#endif
}
