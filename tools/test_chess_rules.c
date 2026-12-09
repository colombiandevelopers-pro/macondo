/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Compare MACO move validation against the separately tested C rules. */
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
static void compare(ChessPosition *p) {
    ChessMove moves[CHESS_MAX_MOVES];
    int n=chess_moves(p,moves), from,to,i, expected, actual;
    for (i=0;i<128;i++) vm.array_cells[i]=p->board[i];
    set_int("chess_side",p->side); set_int("castle_rights",p->castling); set_int("ep_square",p->ep);
    for (from=0;from<128;from++) if (!(from&0x88)) {
        for (to=0;to<128;to++) if (!(to&0x88)) {
            expected=0;
            for (i=0;i<n;i++) if (moves[i].from==from && moves[i].to==to) expected=1;
            set_int("move_from",from); set_int("move_to",to);
            vm_step_frame(&vm); actual=value("move_ok");
            if (expected!=actual) {
                fprintf(stderr,"Mismatch %02x -> %02x side=%d expected %d got %d\n",from,to,p->side,expected,actual);
                assert(expected==actual);
            }
            for (i=0;i<128;i++) assert(vm.array_cells[i]==p->board[i]);
            if (expected) {
                ChessPosition next=*p; ChessUndo undo; int selected=-1;
                for (i=0;i<n;i++) if (moves[i].from==from && moves[i].to==to &&
                    (moves[i].promotion==0 || moves[i].promotion==5)) { selected=i; break; }
                assert(selected>=0); chess_make(&next,moves[selected],&undo);
                set_int("apply_requested",1); vm_step_frame(&vm); set_int("apply_requested",0);
                for (i=0;i<128;i++) if (vm.array_cells[i]!=next.board[i]) {
                    fprintf(stderr,"Apply mismatch %02x -> %02x at %02x: %d != %d\n",from,to,i,vm.array_cells[i],next.board[i]);
                    assert(vm.array_cells[i]==next.board[i]);
                }
                assert(value("chess_side")==next.side);
                assert(value("castle_rights")==next.castling);
                assert(value("ep_square")==next.ep);
                for (i=0;i<128;i++) vm.array_cells[i]=p->board[i];
                set_int("chess_side",p->side); set_int("castle_rights",p->castling); set_int("ep_square",p->ep);
            }
        }
    }
}
int main(int argc, char **argv) {
    ChessPosition p; ChessMove moves[CHESS_MAX_MOVES]; ChessUndo u; int i,n;
    assert(argc==2); vm_init(&vm); assert(vm_load_pcode(&vm,argv[1])); vm_step_frame(&vm);
    chess_init(&p); compare(&p);
    for (i=0;i<5;i++) {
        n=chess_moves(&p,moves); assert(n>0);
        chess_make(&p,moves[(i*17+7)%n],&u); compare(&p);
    }
    /* Both castling possibilities, and an en-passant discovered-check pin. */
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.castling=3;
    p.board[116]=6; p.board[112]=4; p.board[119]=4; p.board[4]=-6; compare(&p);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=38;
    p.board[52]=6; p.board[53]=1; p.board[54]=-1; p.board[55]=-4; p.board[0]=-6; compare(&p);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1;
    p.board[116]=6; p.board[4]=-6; p.board[16]=1; compare(&p);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=35;
    p.board[116]=6; p.board[4]=-6; p.board[52]=1; p.board[51]=-1; compare(&p);
    memset(&p,0,sizeof(p)); p.side=-1; p.ep=-1; p.castling=12;
    p.board[116]=6; p.board[4]=-6; p.board[0]=-4; p.board[7]=-4; compare(&p);
    puts("OK: MACO legality and application match C in eleven positions"); return 0;
}
