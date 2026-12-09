/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "../src/vm/pcode_memory.h"
static MacondoVM vm;
void vm_init(MacondoVM* target) { memset(target, 0, sizeof(*target)); target->tilemap_enabled = true; }
int main(int argc, char** argv) {
    assert(argc == 2);
    FILE* f = fopen(argv[1], "rb"); assert(f);
    assert(fseek(f, 0, SEEK_END) == 0);
    long length = ftell(f); assert(length > 0);
    rewind(f);
    unsigned char* data = malloc((size_t)length); assert(data);
    assert(fread(data, 1, (size_t)length, f) == (size_t)length); fclose(f);
    assert(!vm_load_pcode_memory(&vm, data, (uint32_t)length - 1));
    assert(vm_load_pcode_memory(&vm, data, (uint32_t)length));
    assert(vm.header.magic == PCODE_MAGIC && vm.header.entry_ip < vm.header.code_len);
    assert(vm.header.port == PCODE_PORT_GENESIS && vm.header.variable_count == 5);
    assert(!strcmp(vm.header.variables[0].name, "game_state") && vm.header.variables[0].value.integer == 1);
    assert(vm.header.asset_count == 12 && vm.header.text_count == 3 && vm.header.hud_count == 7);
    assert(DEC_OP(vm.code[vm.header.entry_ip]) == OP_CLEAR_TILEMAP);
    data[0] = 0; assert(!vm_load_pcode_memory(&vm, data, (uint32_t)length));
    free(data); puts("pcode memory loader tests passed"); return 0;
}
