/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Host-side regression: the real VM must start the platform game on a Start edge. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_gfx.h"
#include "../src/hal/hal_audio_fallback.h"
#include "../src/hal/ps1_input.h"

#define START (1u << 3)
static Ps1InputState input = {0xffff, 0xffff};
uint16_t hal_benchmark_clock(void) { return 0; }
uint16_t hal_benchmark_clock_hz(void) { return 0; }
static MacondoVM vm;
static int fade_out_calls;
static int sound_calls;
static int coin_resource_loads, coin_resource_unloads, map2_loads, map2_unloads;

bool hal_key_down(HalKey key) { return ps1_input_down(&input, key == HAL_KEY_ENTER ? START : 0); }
bool hal_key_pressed(HalKey key) { return ps1_input_pressed(&input, key == HAL_KEY_ENTER ? START : 0); }
bool hal_platform_solid(uint8_t map, int16_t x, int16_t y) {
    if (x < 0 || x >= 640 || y >= 208) return true;
    if (y < 0) return false;
    if (map == 0)
        return (y >= 160 && y < 176 && ((x >= 80 && x < 144) || (x >= 432 && x < 512))) ||
               (y >= 144 && y < 160 && x >= 240 && x < 320);
    return (y >= 160 && y < 176 && ((x >= 64 && x < 144) || (x >= 368 && x < 432))) ||
           (y >= 128 && y < 144 && x >= 208 && x < 288) ||
           (y >= 144 && y < 160 && x >= 496 && x < 576);
}
void hal_play_sound(uint16_t id) { (void)id; sound_calls++; }
void hal_stop_sound_effects(void) {}
void hal_play_music(uint16_t id) { (void)id; }
void hal_stop_music(void) {}
void hal_set_font(uint16_t id) { (void)id; }
void hal_set_text_color(uint8_t id) { (void)id; }
void hal_set_fade_color(uint8_t r, uint8_t g, uint8_t b) { (void)r; (void)g; (void)b; }
void hal_fade_in(uint16_t frames) { (void)frames; }
void hal_fade_out(uint16_t frames) { (void)frames; fade_out_calls++; }
void hal_begin_frame(void) {}
void hal_end_frame(void) {}
void hal_draw_background(uint16_t id) { (void)id; }
void hal_draw_background_layer(uint16_t n, uint8_t l) { (void)n;(void)l; }
void hal_clear_background(void) {}
bool hal_load_resource(uint16_t id, uint8_t type, const char* path) {
    (void)path;
    if (type == ASSET_SOUND && id == 11) coin_resource_loads++;
    if (type == ASSET_TILED && id == 22) map2_loads++;
    return true;
}
void hal_unload_resource(uint16_t id, uint8_t type) {
    if (type == ASSET_SOUND && id == 11) coin_resource_unloads++;
    if (type == ASSET_TILED && id == 22) map2_unloads++;
}
void hal_draw_sprite(uint16_t id, int16_t x, int16_t y, uint8_t f) { (void)id; (void)x; (void)y; (void)f; }
void hal_draw_text(const char* t, int16_t x, int16_t y, uint8_t c) { (void)t; (void)x; (void)y; (void)c; }
void hal_draw_tilemap(int16_t x, uint8_t id) { (void)x; (void)id; }
void hal_script_map_bind(const uint16_t* c, const uint8_t* s, uint8_t w, uint8_t h) { (void)c;(void)s;(void)w;(void)h; }
void hal_script_map_clear(void) {}
void hal_set_render_mode(uint8_t m) { (void)m; } uint8_t hal_render_mode(void) { return 0; } uint16_t hal_max_sprites(void) { return 64; } void hal_scroll_start(uint8_t t, uint16_t i, int16_t x, int16_t y) { (void)t; (void)i; (void)x; (void)y; } void hal_scroll_stop(void) {} void hal_scroll_draw(void) {}

int main(int argc, char** argv) {
    assert(argc == 2);
    FILE* file = fopen(argv[1], "rb");
    assert(file);
    vm_init(&vm);
    assert(fread(&vm.header, sizeof(vm.header), 1, file) == 1);
    assert(vm.header.magic == PCODE_MAGIC && vm.header.code_len <= MAX_CODE_SIZE);
    assert(fread(vm.code, sizeof(uint32_t), vm.header.code_len, file) == vm.header.code_len);
    fclose(file);
    VariableEntry* state = NULL;
    for (int i = 0; i < vm.header.variable_count; i++)
        if (!strcmp(vm.header.variables[i].name, "game_state")) state = &vm.header.variables[i];
    assert(state && state->value.integer == 0);
    ps1_input_sample(&input, 0xffff);
    vm_step_frame(&vm);
    assert(state->value.integer == 0);
    assert(coin_resource_loads == 0 && map2_loads == 0);
    Entity* demo = NULL;
    Entity* controller = NULL;
    for (int i = 0; i < MAX_ENTITIES; i++) {
        Entity* e = &vm.pool[i];
        if (e->active && e->type_id == 5 && e->props[PROP_X] > 320) demo = e;
        if (e->active && e->type_id == 3) controller = e;
    }
    assert(demo && controller);
    for (int frame = 0; frame < 60; frame++) vm_step_frame(&vm);
    assert(demo->props[PROP_X] > 320 && demo->props[PROP_V0] < 0);
    ps1_input_sample(&input, (uint16_t)~START);
    vm_step_frame(&vm);
    assert(state->value.integer == 1);
    assert(coin_resource_loads == 1 && map2_loads == 1);
    for (int frame = 0; frame < 120; frame++) {
        ps1_input_sample(&input, 0xffff);
        vm_step_frame(&vm);
    }
    for (int i = 0; i < vm.header.variable_count; i++)
        if (!strcmp(vm.header.variables[i].name, "score"))
            assert(vm.header.variables[i].value.integer == 0);
    for (int i = 0; i < MAX_ENTITIES; i++) {
        Entity* e = &vm.pool[i];
        if (e->active && (e->type_id == 4 || e->type_id == 5))
            assert(e->props[PROP_GRAPH] == 0);
    }
    Entity* player = NULL;
    Entity* coin = NULL;
    for (int i = 0; i < MAX_ENTITIES; i++) {
        if (vm.pool[i].active && vm.pool[i].type_id == 0) player = &vm.pool[i];
        if (vm.pool[i].active && vm.pool[i].type_id == 2 && !coin) coin = &vm.pool[i];
    }
    assert(player && coin);
    for (int i = 0; i < MAX_ENTITIES; i++) {
        Entity* e = &vm.pool[i];
        if (!e->active || (e->type_id != 1 && e->type_id != 2)) continue;
        assert(!hal_platform_solid(vm.platform_level, e->props[PROP_X], e->props[PROP_Y]));
        assert(hal_platform_solid(vm.platform_level, e->props[PROP_X], e->props[PROP_Y] + 8));
    }
    player->props[PROP_X] = coin->props[PROP_X];
    player->props[PROP_Y] = coin->props[PROP_Y];
    vm_step_frame(&vm);
    assert(sound_calls == 1 && !coin->active);
    for (int frame = 0; frame < 20; frame++) vm_step_frame(&vm);
    assert(sound_calls == 1);
    player->props[PROP_X] = 632;
    vm_step_frame(&vm);
    assert(vm.platform_level == 1);
    int level_coins = 0;
    for (int i = 0; i < MAX_ENTITIES; i++)
        if (vm.pool[i].active && vm.pool[i].type_id == 2) level_coins++;
    assert(level_coins == 3);
    Entity* enemy = NULL;
    for (int i = 0; i < MAX_ENTITIES; i++)
        if (vm.pool[i].active && vm.pool[i].type_id == 1) { enemy = &vm.pool[i]; break; }
    assert(enemy);
    player->props[PROP_X] = enemy->props[PROP_X];
    player->props[PROP_Y] = enemy->props[PROP_Y];
    vm_step_frame(&vm);
    assert(state->value.integer == 2 && !player->active);
    int previous_fades = fade_out_calls;
    for (int frame = 0; frame < 120; frame++) {
        ps1_input_sample(&input, 0xffff);
        vm_step_frame(&vm);
    }
    assert(state->value.integer == 2 && controller->props[PROP_V1] == 0);
    assert(coin_resource_unloads == 1 && map2_unloads == 1);
    assert(fade_out_calls == previous_fades + 1);
    ps1_input_sample(&input, (uint16_t)~START);
    vm_step_frame(&vm);
    assert(state->value.integer == 3);
    for (int frame = 0; frame < 35; frame++) {
        ps1_input_sample(&input, 0xffff);
        vm_step_frame(&vm);
    }
    assert(state->value.integer == 0);
    for (int i = 0; i < MAX_ENTITIES; i++)
        assert(!vm.pool[i].active || (vm.pool[i].type_id != 1 && vm.pool[i].type_id != 2));
    ps1_input_sample(&input, (uint16_t)~START);
    vm_step_frame(&vm);
    assert(state->value.integer == 1);
    int enemies = 0, coins = 0;
    for (int i = 0; i < MAX_ENTITIES; i++) {
        if (vm.pool[i].active && vm.pool[i].type_id == 1) enemies++;
        if (vm.pool[i].active && vm.pool[i].type_id == 2) coins++;
    }
    assert(enemies == 2 && coins == 3);
    for (int cycle = 0; cycle < 4; cycle++) {
        player = enemy = NULL;
        for (int i = 0; i < MAX_ENTITIES; i++) {
            if (vm.pool[i].active && vm.pool[i].type_id == 0) player = &vm.pool[i];
            if (vm.pool[i].active && vm.pool[i].type_id == 1) enemy = &vm.pool[i];
        }
        assert(player && enemy);
        ps1_input_sample(&input, 0xffff);
        player->props[PROP_X] = enemy->props[PROP_X];
        player->props[PROP_Y] = enemy->props[PROP_Y];
        vm_step_frame(&vm);
        assert(state->value.integer == 2);
        for (int frame = 0; frame < 70; frame++) vm_step_frame(&vm);
        assert(controller->active && !vm.tilemap_enabled);
        for (int i = 0; i < MAX_ENTITIES; i++)
            assert(!vm.pool[i].active || &vm.pool[i] == controller);
        ps1_input_sample(&input, (uint16_t)~START);
        vm_step_frame(&vm);
        assert(state->value.integer == 3);
        ps1_input_sample(&input, 0xffff);
        for (int frame = 0; frame < 35; frame++) vm_step_frame(&vm);
        assert(state->value.integer == 0 && vm.tilemap_enabled);
        ps1_input_sample(&input, (uint16_t)~START);
        vm_step_frame(&vm);
        assert(state->value.integer == 1 && vm.platform_level == 0);
        enemies = coins = 0;
        for (int i = 0; i < MAX_ENTITIES; i++) {
            if (vm.pool[i].active && vm.pool[i].type_id == 1) enemies++;
            if (vm.pool[i].active && vm.pool[i].type_id == 2) coins++;
        }
        assert(enemies == 2 && coins == 3);
    }
    return 0;
}
