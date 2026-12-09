/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Validate a desktop export with its compressed embedded .m8t resources. */
#include <assert.h>
#include <stdio.h>
#define main macondo_runtime_main
#include "../src/vm/main_runtime.c"
#undef main

static MacondoVM vm;

int main(int argc, char** argv) {
    assert(argc == 2);
    vm_init(&vm);
    FILE* file = open_embedded_pcode(argv[1]);
    assert(file);
    assert(fread(&vm.header, sizeof(vm.header), 1, file) == 1);
    assert(vm.header.magic == PCODE_MAGIC && vm.header.code_len <= MAX_CODE_SIZE);
    assert(fread(vm.code, sizeof(uint32_t), vm.header.code_len, file) == vm.header.code_len);
    fclose(file);
    hal_set_resource_base(NULL);
    assert(load_embedded_resources(&vm, argv[1]));
    hal_init(320, 240, "Macondo bundled resource test");
    vm_step_frame(&vm);
    vm_render_frame(&vm);
    hal_set_render_mode(HAL_RENDER_IMMEDIATE);
    vm_render_frame(&vm);
    hal_set_render_mode(HAL_RENDER_ATLAS);
    vm_render_frame(&vm);
    assert(vm.header.asset_count == 7);
    unsigned loaded = 0;
    for (unsigned i = 0; i < vm.header.asset_count; i++) {
        bool ready = (vm.resource_loaded[i >> 3] & (1u << (i & 7))) != 0;
        if (vm.header.assets[i].id == 99 && vm.header.assets[i].type == ASSET_SOUND)
            assert(!ready);
        else {
            assert(ready);
            loaded++;
        }
    }
    assert(loaded == 6);
    assert(vm.scroll_active);
    /* Exercise an atlas update, then immediate fallback and atlas reconstruction. */
    assert(hal_load_sprite(7, "player.bmp"));
    hal_begin_frame(); hal_draw_sprite(7, 24, 24, 0); hal_end_frame();
    hal_set_render_mode(HAL_RENDER_IMMEDIATE);
    hal_begin_frame(); hal_draw_sprite(7, 24, 24, 0); hal_end_frame();
    hal_set_render_mode(HAL_RENDER_ATLAS);
    hal_begin_frame(); hal_draw_sprite(7, 24, 24, 0); hal_end_frame();
    hal_shutdown();
    puts("bundled game loaded and rendered all assets");
    return 0;
}
