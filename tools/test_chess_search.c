/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#define main array_test_unused_main
#include "test_maco_arrays.c"
#undef main
#include "chess/chess.h"

static ChessMove search(ChessPosition *p, int depth) {
    ChessMove legal[CHESS_MAX_MOVES], found; int n, i, frames=0, ai=test_array_base("ai_state");
    n=chess_moves(p,legal);
    for (i=0;i<128;i++) vm.array_cells[i]=p->board[i];
    set_value("chess_side",p->side); set_value("castle_rights",p->castling); set_value("ep_square",p->ep);
    set_value("depth",depth); set_value("start_search",1); vm_step_frame(&vm);
    while (vm.array_cells[ai]==1 && frames++ < 200000) vm_step_frame(&vm);
    assert(vm.array_cells[ai]==2 && frames<200000);
    assert(value("chess_side")==p->side && value("castle_rights")==p->castling && value("ep_square")==p->ep);
    for (i=0;i<128;i++) assert(vm.array_cells[i]==p->board[i]);
    assert(vm.array_cells[ai+4]);
    for (i=0;i<n;i++) if (legal[i].from==vm.array_cells[ai+2] && legal[i].to==vm.array_cells[ai+3] &&
                          (legal[i].promotion==0 || legal[i].promotion==5)) break;
    if (i==n) fprintf(stderr,"Illegal result %d -> %d\n",vm.array_cells[ai+2],vm.array_cells[ai+3]);
    assert(i<n); found=legal[i];
    printf("depth %d: %02x -> %02x, %d frames, peak %u\n",depth,found.from,found.to,frames,test_vm_event_peak);
    return found;
}
int main(int argc, char **argv) {
    ChessPosition p; ChessMove m;
    assert(argc==2); vm_init(&vm); assert(vm_load_pcode(&vm,argv[1])); vm_step_frame(&vm);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.board[112]=6; p.board[113]=4; p.board[7]=-6; p.board[1]=-5;
    m=search(&p,1); assert(m.from==113 && m.to==1);
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.board[112]=6; p.board[115]=5; p.board[7]=-6; p.board[3]=-4; p.board[19]=-1;
    m=search(&p,1); assert(!(m.from==115 && m.to==19));
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.board[0]=-6; p.board[34]=6; p.board[18]=5;
    m=search(&p,1); {
        ChessUndo u; ChessMove moves[CHESS_MAX_MOVES];
        chess_make(&p,m,&u);
        assert(chess_in_check(&p,-1) && chess_moves(&p,moves)==0);
    }
    memset(&p,0,sizeof(p)); p.side=1; p.ep=35; p.castling=3;
    p.board[116]=6; p.board[112]=4; p.board[119]=4; p.board[4]=-6; p.board[52]=1; p.board[51]=-1;
    search(&p,2);
    {
        ChessUndo u; ChessMove moves[CHESS_MAX_MOVES]; int n, i;
        chess_init(&p);
        for (i=0;i<8;i++) {
            n=chess_moves(&p,moves); assert(n>0);
            chess_make(&p,moves[(i*19+5)%n],&u);
            search(&p,1);
        }
    }
    assert(test_vm_event_peak < 40000);
    puts("OK: tactical quiescence and reversible special moves"); return 0;
}
