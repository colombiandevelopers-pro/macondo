/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <string.h>
#include "maco_rt.h"
#include "../../hal/hal_gfx.h"
#include "../../hal/ps1_input.h"
#include "../../vm/bytecode.h"

extern void ps1_save_init(void);
extern void ps1_save_variable(const VariableEntry* v);
extern void ps1_restore_variable(VariableEntry* v);

static uint8_t keys, pressed;

#if MACO_SCRIPT_MAP
extern void hal_ps1_set_script_map(uint8_t map_id, const uint8_t* cells,
                                   const uint8_t* solid, uint8_t width, uint8_t height);
extern void hal_ps1_restore_script_map(uint8_t map_id);
void plat_map_dirty(uint8_t tx, uint8_t ty) {
    (void)tx; (void)ty;
    if (maco_script_map_active)
        hal_ps1_set_script_map(maco_platform_level, maco_script_map_cells,
                               maco_script_map_solid, maco_script_map_w, maco_script_map_h);
}
void plat_map_dirty_all(void) {
    if (maco_script_map_active)
        hal_ps1_set_script_map(maco_platform_level, maco_script_map_cells,
                               maco_script_map_solid, maco_script_map_w, maco_script_map_h);
    else
        hal_ps1_restore_script_map(maco_platform_level);
}
#endif

void plat_init(void) {
    ps1_save_init();
    for (uint8_t i = 0; i < maco_asset_count; ++i)
        if (maco_asset_types[i] == 4)
            hal_register_asset(maco_asset_ids[i], maco_asset_types[i], NULL);
}
uint8_t plat_solid(uint8_t level, int16_t x, int16_t y) {
    return hal_platform_solid(level, x, y);
}
void plat_begin_frame(void) { hal_begin_frame(); }
void plat_draw_sprite(uint8_t graph, int16_t x, int16_t y, uint8_t flip) { hal_draw_sprite(graph, x, y, flip); }
void plat_end_frame(uint8_t has_tiled, int16_t scroll_x) {
    if (has_tiled) hal_draw_tilemap(scroll_x, maco_platform_level);
    for (int layer = MACO_BACKGROUND_LAYERS - 1; layer >= 0; --layer) {
        if (maco_background_ready_layer((uint8_t)layer))
            hal_draw_background_layer(maco_background_ids[layer], (uint8_t)layer);
    }
    hal_end_frame();
}
void plat_clear_scene(void) { hal_clear_background(); }
void plat_stop_music_if(uint8_t id) { (void)id; }
void maco_set_fade_color(int16_t r, int16_t g, int16_t b) { hal_set_fade_color((uint8_t)r, (uint8_t)g, (uint8_t)b); }
void maco_set_mode(int16_t width, int16_t height) { (void)width; (void)height; }
void maco_fade(uint8_t fade_in, uint16_t frames) { if (fade_in) hal_fade_in(frames); else hal_fade_out(frames); }
static void ps1_fill_entry(VariableEntry *entry, uint8_t id, int16_t value) {
    memset(entry, 0, sizeof(*entry));
    entry->id = id;
    entry->scope = 1;
    entry->type = VAR_INT;
    entry->name[0] = 'v';
    entry->name[1] = (char)('0' + (id / 10u) % 10u);
    entry->name[2] = (char)('0' + (id % 10u));
    entry->value.integer = value;
}
void maco_save_var(uint8_t id, int16_t *value) {
    VariableEntry entry;
    if (!value) return;
    ps1_fill_entry(&entry, id, *value);
    ps1_save_variable(&entry);
}
void maco_restore_var(uint8_t id, int16_t *value) {
    VariableEntry entry;
    if (!value) return;
    ps1_fill_entry(&entry, id, *value);
    ps1_restore_variable(&entry);
    *value = (int16_t)entry.value.integer;
}
void maco_draw_text(const char *text, int16_t x, int16_t y) { hal_draw_text(text, x, y, 15); }
void maco_draw_int(int16_t value, int16_t x, int16_t y) { char text[8]; char digits[8]; int n = 0; int16_t v = value; if (v < 0) v = -v; do { digits[n++] = '0' + (v % 10); v /= 10; } while (v); int i = 0; if (value < 0) text[i++] = '-'; while (n) text[i++] = digits[--n]; text[i] = 0; hal_draw_text(text, x, y, 15); }
void maco_play_sound(uint8_t id) { hal_play_sound(id); }
void maco_play_music(uint8_t id) { hal_play_music(id); }
void maco_stop_music(void) { hal_stop_music(); }
void maco_stop_sound_effects(void) { hal_stop_sound_effects(); }
uint8_t maco_key_down(uint8_t key) { return key < (HAL_KEY_PLAYER_STRIDE * 2) && hal_key_down((HalKey)key); }
uint8_t maco_key_pressed(uint8_t key) { return key < (HAL_KEY_PLAYER_STRIDE * 2) && hal_key_pressed((HalKey)key); }

void maco_ps1_set_video_mode(int16_t mode) { hal_set_video_mode(mode); }
void maco_ps1_set_layer_scroll(uint8_t layer, int16_t sx, int16_t sy) {
    hal_set_layer_scroll(layer, sx, sy);
}
void maco_ps1_set_layer_affine(uint8_t layer, int16_t sx, int16_t sy,
                               int16_t angle, int16_t px, int16_t py) {
    hal_set_layer_affine(layer, sx, sy, angle, px, py);
}
void maco_ps1_draw_sprite_ex(uint16_t id, int16_t x, int16_t y, uint8_t flip,
                             int16_t sx, int16_t sy, int16_t angle, uint8_t alpha) {
    hal_draw_sprite_ex(id, x, y, flip, sx, sy, angle, alpha);
}
void maco_ps1_set_blend(uint8_t mode, uint8_t alpha) { hal_set_blend(mode, alpha); }
void maco_ps1_set_hdma_effect(uint8_t type, int16_t p1, int16_t p2) { hal_set_hdma_effect(type, p1, p2); }
void maco_ps1_set_window(int16_t x1, int16_t y1, int16_t x2, int16_t y2) { hal_set_window(x1, y1, x2, y2); }
void maco_ps1_set_reverb(uint8_t depth) { hal_set_reverb(depth); }
void maco_ps1_set_audio_pan(int16_t handle, int16_t pan) { hal_set_audio_pan(handle, pan); }
#if defined(MACO_ENABLE_VIDEO) && MACO_ENABLE_VIDEO
extern void hal_ps1_play_video(uint8_t id, uint8_t loop);
extern void hal_ps1_pause_video(uint8_t id);
extern void hal_ps1_stop_video(uint8_t id);
void maco_play_video(uint8_t id, uint8_t loop) { hal_ps1_play_video(id, loop); }
void maco_pause_video(uint8_t id) { hal_ps1_pause_video(id); }
void maco_stop_video(uint8_t id) { hal_ps1_stop_video(id); }
#endif
