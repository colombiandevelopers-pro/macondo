/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#include "chess.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned long perft(ChessPosition *p, int depth) {
    ChessMove m[CHESS_MAX_MOVES]; ChessUndo u; unsigned long count=0; int i, n;
    if (!depth) return 1;
    n=chess_moves(p,m);
    for (i=0;i<n;i++) { chess_make(p,m[i],&u); count+=perft(p,depth-1); chess_unmake(p,&u); }
    return count;
}
static int find(ChessPosition *p, int from, int to, int promotion, ChessMove *out) {
    ChessMove m[CHESS_MAX_MOVES]; int n=chess_moves(p,m), i;
    for (i=0;i<n;i++) if (m[i].from==from && m[i].to==to && m[i].promotion==promotion) { *out=m[i]; return 1; }
    return 0;
}
static void kiwipete(ChessPosition *p) {
    const char *fen="r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R";
    int sq=0;
    memset(p,0,sizeof(*p)); p->side=1; p->castling=15; p->ep=-1;
    while (*fen) {
        char c=*fen++; int piece=0, sign=1;
        if (c=='/') { sq=(sq+15)&~15; continue; }
        if (c>='1' && c<='8') { sq+=c-'0'; continue; }
        if (c>='a' && c<='z') { c=(char)(c-'a'+'A'); sign=-1; }
        if (c=='P') piece=1; else if (c=='N') piece=2; else if (c=='B') piece=3;
        else if (c=='R') piece=4; else if (c=='Q') piece=5; else if (c=='K') piece=6;
        assert(piece); p->board[sq++]=(int8_t)(piece*sign);
    }
}
int main(void) {
    ChessPosition p, before; ChessMove m; ChessUndo u;
    chess_init(&p); before=p;
    assert(perft(&p,1)==20); assert(perft(&p,2)==400); assert(perft(&p,3)==8902); assert(perft(&p,4)==197281);
    assert(!memcmp(&p,&before,sizeof(p)));
    assert(find(&p,100,68,0,&m)); chess_make(&p,m,&u); assert(p.ep==84); chess_unmake(&p,&u);
    assert(!memcmp(&p,&before,sizeof(p)));
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.castling=3; p.board[116]=6; p.board[112]=4; p.board[119]=4; p.board[4]=-6;
    assert(find(&p,116,118,0,&m) && (m.flags&CHESS_CASTLE)); before=p; chess_make(&p,m,&u);
    assert(p.board[117]==4 && p.board[118]==6 && !p.board[119]); chess_unmake(&p,&u); assert(!memcmp(&p,&before,sizeof(p)));
    p.board[5]=-4; assert(!find(&p,116,118,0,&m));
    memset(&p,0,sizeof(p)); p.side=1; p.ep=35; p.board[116]=6; p.board[4]=-6; p.board[52]=1; p.board[51]=-1;
    assert(find(&p,52,35,0,&m) && (m.flags&CHESS_EP)); before=p; chess_make(&p,m,&u); assert(!p.board[51]); chess_unmake(&p,&u); assert(!memcmp(&p,&before,sizeof(p)));
    memset(&p,0,sizeof(p)); p.side=1; p.ep=-1; p.board[116]=6; p.board[4]=-6; p.board[16]=1;
    assert(find(&p,16,0,2,&m)); assert(find(&p,16,0,3,&m)); assert(find(&p,16,0,4,&m)); assert(find(&p,16,0,5,&m));
    before=p; chess_make(&p,m,&u); assert(p.board[0]==5); chess_unmake(&p,&u); assert(!memcmp(&p,&before,sizeof(p)));
    /* En passant is illegal when it exposes the king to a rook. */
    memset(&p,0,sizeof(p)); p.side=1; p.ep=38; p.board[52]=6; p.board[53]=1; p.board[54]=-1; p.board[55]=-4; p.board[0]=-6;
    assert(!find(&p,53,38,0,&m));
    /* Checkmate and stalemate have no legal moves, but differ in check. */
    memset(&p,0,sizeof(p)); p.side=-1; p.ep=-1; p.board[0]=-6; p.board[34]=6; p.board[17]=5;
    { ChessMove moves[CHESS_MAX_MOVES]; assert(chess_moves(&p,moves)==0); assert(chess_in_check(&p,-1)); }
    p.board[17]=0; p.board[33]=5;
    { ChessMove moves[CHESS_MAX_MOVES]; assert(chess_moves(&p,moves)==0); assert(!chess_in_check(&p,-1)); }
    chess_init(&p); before=p; assert(chess_best_move(&p,2,&m)); assert(find(&p,m.from,m.to,m.promotion,&m)); assert(!memcmp(&p,&before,sizeof(p)));
    kiwipete(&p); before=p;
    assert(perft(&p,1)==48); assert(perft(&p,2)==2039); assert(perft(&p,3)==97862);
    assert(!memcmp(&p,&before,sizeof(p)));
    puts("OK: initial perft 1-4, Kiwipete 1-3, castling, en passant, promotions, undo and search");
    return 0;
}
