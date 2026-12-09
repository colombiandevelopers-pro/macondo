/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#define main array_test_unused_main
#include "test_maco_arrays.c"
#undef main

static void move(int from, int to) {
    int frames=0, status=test_array_base("status_scan");
    set_value("move_from",from); set_value("move_to",to); set_value("action",1);
    vm_step_frame(&vm);
    while (vm.array_cells[status] && frames++ < 2000) vm_step_frame(&vm);
    assert(frames<2000);
}
static void position_ep(int pinned, int expected) {
    int i, ai=test_array_base("ai_state");
    for (i=0;i<128;i++) vm.array_cells[i]=0;
    set_value("screen",3); set_value("chess_side",1); set_value("ep_square",38); set_value("castle_rights",0);
    vm.array_cells[52]=6; vm.array_cells[53]=1; vm.array_cells[54]=-1; vm.array_cells[0]=-6;
    if (pinned) vm.array_cells[55]=-4;
    set_value("action",2); vm_step_frame(&vm);
    assert(vm.array_cells[ai+193]==expected);
}
int main(int argc,char **argv) {
    int cycle;
    assert(argc==2); vm_init(&vm); assert(vm_load_pcode(&vm,argv[1])); vm_step_frame(&vm);
    for (cycle=0;cycle<2;cycle++) {
        move(118,85); move(6,37); move(85,118); move(37,6);
        if (!cycle) assert(value("screen")==3 && value("game_result")==0);
    }
    assert(value("screen")==4 && value("game_result")==4);
    position_ep(0,38); position_ep(1,-1);
    {
        int i, ai=test_array_base("ai_state"), status=test_array_base("status_scan"), repeat;
        for (i=0;i<128;i++) vm.array_cells[i]=0;
        vm.array_cells[116]=6; vm.array_cells[112]=4; vm.array_cells[4]=-6;
        set_value("screen",3); set_value("chess_side",1); set_value("ep_square",-1); set_value("castle_rights",3);
        vm.array_cells[status]=0; set_value("action",2); vm_step_frame(&vm);
        set_value("castle_rights",0); vm.array_cells[status+7]=1;
        for (repeat=0;repeat<3;repeat++) {
            set_value("action",3); vm_step_frame(&vm);
            while (vm.array_cells[ai+153]) vm_step_frame(&vm);
            assert(vm.array_cells[ai+154] == (repeat==2));
        }
    }
    assert(test_vm_event_peak < 40000);
    puts("OK: repetition, castling rights and legal en-passant identity"); return 0;
}
