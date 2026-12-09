/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#define main array_test_unused_main
#include "test_maco_arrays.c"
#undef main
#include "chess/chess.h"

static void set_int(const char* name, int n) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++) if (!strcmp(vm.header.variables[i].name,name)) {
        vm.header.variables[i].value.integer=n; return;
    }
    assert(!"variable missing");
}
static int array_base(const char* name) {
    unsigned i;
    for (i=0;i<vm.header.variable_count;i++) if (!strcmp(vm.header.variables[i].name,name))
        return vm.header.variables[i].value.integer & 0xffff;
    assert(!"array missing"); return 0;
}
static void check_status(ChessPosition *p, int halfmoves, int expected) {
    int i, base=array_base("status_scan"), frames=0;
    for (i=0;i<128;i++) vm.array_cells[i]=p->board[i];
    set_int("chess_side",p->side); set_int("castle_rights",p->castling); set_int("ep_square",p->ep);
    set_int("screen",3); set_int("start_check",1); vm.array_cells[base+7]=(int16_t)halfmoves;
    vm_step_frame(&vm);
    while (vm.array_cells[base] && frames++ < 2000) vm_step_frame(&vm);
    assert(frames < 2000);
    if (value("game_result")!=expected) {
        fprintf(stderr,"Result %d expected %d after %d frames\n",value("game_result"),expected,frames);
        assert(value("game_result")==expected);
    }
    assert(value("screen")== (expected ? 4 : 3));
}
int main(int argc, char **argv) {
    ChessPosition p;
    assert(argc==2); vm_init(&vm); assert(vm_load_pcode(&vm,argv[1])); vm_step_frame(&vm);
    chess_init(&p); check_status(&p,0,0);
    memset(&p,0,sizeof(p)); p.side=-1; p.ep=-1; p.board[0]=-6; p.board[34]=6; p.board[17]=5;
    check_status(&p,0,1);
    check_status(&p,100,1); /* Mate takes precedence over the 50-move counter. */
    p.board[17]=0; p.board[33]=5; check_status(&p,0,2);
    chess_init(&p); check_status(&p,100,3);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.board[116]=6; p.board[4]=-6;
    check_status(&p,0,5);
    p.board[113]=2; check_status(&p,0,5);
    p.board[113]=0; p.board[114]=3; p.board[3]=-3; check_status(&p,0,5);
    p.board[3]=0; p.board[2]=-3; check_status(&p,0,0);
    puts("OK: checkmate, stalemate, material and 50-move counter"); return 0;
}
