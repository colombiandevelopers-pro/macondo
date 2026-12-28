/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Check chess assets through the editor's actual P-code/runtime workflow. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "../src/vm/vm.h"
#include "../src/hal/hal_raylib.c"

static MacondoVM vm;

static void set_global(const char* name, int value) {
    for (unsigned i = 0; i < vm.header.variable_count; i++) {
        if (strcmp(vm.header.variables[i].name, name) == 0) {
            vm.header.variables[i].value.integer = value;
            return;
        }
    }
    assert(!"variable missing");
}

int main(int argc, char** argv) {
    assert(argc == 2);
    vm_init(&vm);
    assert(vm_load_pcode(&vm, argv[1]));
    hal_set_resource_base(argv[1]);
    for (uint16_t i = 0; i < vm.header.asset_count; i++) {
        AssetEntry* asset = &vm.header.assets[i];
        hal_register_asset(asset->id, asset->type, asset->path);
    }
    hal_init(320, 240, "Macondo chess resource test");
    for (unsigned i = 0; i < 2; i++) { vm_step_frame(&vm); vm_render_frame(&vm); }
    assert(vm.header.asset_count == 65);
    assert(sprite_table[1].loaded); /* on-demand menu background */
    for (unsigned id = 40; id <= 54; id++) assert(sprite_table[id].loaded);
    assert(sprite_table[63].loaded);
    assert(!sprite_table[62].loaded && !sprite_table[64].loaded && !sprite_table[65].loaded);
    assert(vm.background_id == 1);
    /* Enter gameplay: both portraits, including the player's neutral/happy/sad
       set above the compact 64-slot VM budget, must be loadable and drawable. */
    set_global("screen", 3);
    for (unsigned i = 0; i < 2; i++) { vm_step_frame(&vm); vm_render_frame(&vm); }
    assert(sprite_table[10].loaded && sprite_table[11].loaded && sprite_table[12].loaded);
    assert(sprite_table[62].loaded && sprite_table[64].loaded && sprite_table[65].loaded);
    hal_shutdown();
    puts("editor P-code loaded and rendered chess resources");
    return 0;
}
