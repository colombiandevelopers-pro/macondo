/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Execute the editor's P-code loading path and verify every Star Dodge asset. */
#include <assert.h>
#include <stdio.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_raylib.c"

static MacondoVM vm;

int main(int argc, char** argv) {
    assert(argc == 2);
    vm_init(&vm);
    assert(vm_load_pcode(&vm, argv[1]));
    hal_set_resource_base(argv[1]);
    for (uint16_t i = 0; i < vm.header.asset_count; i++) {
        AssetEntry* asset = &vm.header.assets[i];
        hal_register_asset(asset->id, asset->type, asset->path);
    }
    hal_init(320, 240, "Macondo editor game test");
    vm_step_frame(&vm);
    vm_render_frame(&vm);
    assert(vm.header.asset_count == 6);
    for (unsigned i = 0; i < vm.header.asset_count; i++)
        assert(vm.resource_loaded[i >> 3] & (1u << (i & 7)));
    for (unsigned i = 1; i <= 4; i++) assert(sprite_table[i].loaded);
    assert(music_table[4].loaded && music_table[4].tone_wave);
    assert(sound_table[5].loaded);
    assert(scroll_layer.active && scroll_layer.id == 3);
    assert(vm.pool[0].active && vm.pool[0].props[2] == 1);
    for (unsigned i = 0; i < 2; i++) { vm_step_frame(&vm); vm_render_frame(&vm); }
    hal_shutdown();
    puts("editor P-code loaded and rendered all game assets");
    return 0;
}
