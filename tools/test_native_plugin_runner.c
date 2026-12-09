/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Reuse the headless HAL stubs from the VM lifecycle regression, replacing
 * input so the Chipmunk example can navigate all five actual Maco scenes. */
#include <stdio.h>
#define main lifecycle_regression_main
#define hal_key_down lifecycle_hal_key_down
#define hal_key_pressed lifecycle_hal_key_pressed
#define hal_draw_sprite lifecycle_hal_draw_sprite
#include "test_vm_lifecycle.c"
#undef main
#undef hal_key_down
#undef hal_key_pressed
#undef hal_draw_sprite

static HalKey pressed_key = HAL_KEY_COUNT;
static int rendered_sprites;
bool hal_key_down(HalKey key) { (void)key; return false; }
bool hal_key_pressed(HalKey key) { return key == pressed_key; }
void hal_draw_sprite(uint16_t id, int16_t x, int16_t y, uint8_t flip) {
    (void)id; (void)x; (void)y; (void)flip;
    rendered_sprites++;
}

static int variable(const char* name) {
    for (unsigned i = 0; i < vm.header.variable_count; i++)
        if (!strcmp(vm.header.variables[i].name, name)) return (int)vm.header.variables[i].value.integer;
    assert(!"variable missing");
    return 0;
}
static void press(HalKey key) {
    pressed_key = key;
    vm_step_frame(&vm);
    pressed_key = HAL_KEY_COUNT;
}

static VmNativeSymbol* physics_symbol(const char* name) {
    char path[128];
    snprintf(path, sizeof(path), "0:%s", name);
    for (unsigned i = 0; i < vm.header.asset_count; i++) {
        AssetEntry* asset = &vm.header.assets[i];
        if (asset->type == ASSET_NATIVE_SYMBOL && !strcmp(asset->path, path))
            return &vm.native_symbols[asset->id];
    }
    assert(!"native symbol missing");
    return NULL;
}

static int16_t physics_value(const char* name, int16_t a, int16_t b) {
    VmNativeSymbol* symbol = physics_symbol(name);
    return symbol->call(symbol->state, a, b);
}

/* Check the actual entity pool, per-instance indices, native positions and
 * ordinary entity rendering rather than the old draw_sprite frame queue. */
static void check_scene_entities(int scene) {
    int body_type = -1, body_count = 0, dots = 0, sensors = 0;
    unsigned seen = 0;
    for (int i = 0; i < MAX_ENTITIES; i++)
        if (vm.pool[i].active && vm.pool[i].props[PROP_GRAPH] == 3) body_type = vm.pool[i].type_id;
    assert(body_type >= 0);
    for (int i = 0; i < MAX_ENTITIES; i++) {
        Entity* e = &vm.pool[i];
        int index, part, graph;
        if (!e->active) continue;
        graph = e->props[PROP_GRAPH];
        index = e->props[PROP_V0];
        part = e->props[PROP_V1];
        if (e->type_id == body_type) {
            assert(index >= 0 && index < variable("bodies") && index < 32);
            assert(!(seen & (1u << index)));
            seen |= 1u << index;
            assert(graph == physics_value("lab_sprite", index, 0));
            assert(e->props[PROP_X] == physics_value("lab_x", index, 0));
            assert(e->props[PROP_Y] == physics_value("lab_y", index, 0));
            body_count++;
        } else if (graph == 5) {
            assert(scene == 3 && index >= 0 && index < variable("links") && part >= 0 && part < 5);
            assert(e->props[PROP_X] == physics_value("lab_link_x", index, part));
            assert(e->props[PROP_Y] == physics_value("lab_link_y", index, part));
            dots++;
        } else if (graph == 4) {
            assert(scene == 4 && e->props[PROP_X] == 132 && e->props[PROP_Y] == 117);
            sensors++;
        } else assert(graph == 0); /* the invisible controller */
    }
    assert(body_count == variable("bodies"));
    assert(dots == (scene == 3 ? 5 * variable("links") : 0));
    assert(sensors == (scene == 4 ? 1 : 0));
    assert(vm.frame_sprite_count == 0); /* no draw_sprite instructions */
    rendered_sprites = 0;
    vm_render_frame(&vm);
    assert(rendered_sprites == body_count + dots + sensors);
}

int main(int argc, char** argv) {
    assert(argc == 3);
    vm_init(&vm);
    assert(vm_load_pcode(&vm, argv[1]));
    if (strcmp(argv[2], "missing") == 0) {
        assert(!vm_load_native_libraries(&vm, argv[1]));
        for (int i = 0; i < MAX_NATIVE_LIBRARIES; i++) assert(!vm.native_libraries[i].handle);
        for (int i = 0; i < MAX_NATIVE_SYMBOLS; i++) assert(!vm.native_symbols[i].call);
        return 0;
    }
    assert(vm_load_native_libraries(&vm, argv[1]));
    vm_step_frame(&vm);
    if (strcmp(argv[2], "chipmunk") == 0) {
        assert(variable("screen") == 0 && variable("selection") == 1);
        for (int scene = 1; scene <= 5; scene++) {
            if (scene > 1) press(HAL_KEY_RIGHT);
            assert(variable("selection") == scene);
            press(HAL_KEY_ENTER);
            assert(variable("screen") == scene && variable("bodies") >= 4);
            check_scene_entities(scene);
            for (int i = 0; i < 180; i++) vm_step_frame(&vm);
            check_scene_entities(scene);
            if (scene != 3) assert(variable("contacts") > 0);
            if (scene == 3) assert(variable("links") == 5);
            if (scene == 4) assert(variable("sensors") > 0);
            if (scene == 5) assert(variable("filtered") == 0);
            for (int reset = 0; reset < 3; reset++) {
                press(HAL_KEY_DOWN); /* rebuild without stale handles or extra entities */
                assert(variable("screen") == scene && variable("bodies") >= 4);
                check_scene_entities(scene);
            }
            press(HAL_KEY_FIRE);
            assert(variable("screen") == 0);
            rendered_sprites = 0;
            vm_render_frame(&vm);
            assert(rendered_sprites == 0);
        }
        press(HAL_KEY_RIGHT); /* selection wraps from 5 back to 1 via DLL 1 */
        assert(variable("selection") == 1);
    } else assert(vm.header.variables[0].value.integer == 30);
    vm_unload_native_libraries(&vm);
    return 0;
}
