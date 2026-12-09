/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Based on the supplied 0x88/negamax design. GPL-2.0. */
#include "chess.h"
#include <string.h>
#include <stdlib.h>

static const int knight[8] = {-33,-31,-18,-14,14,18,31,33};
static const int dirs[8] = {-17,-16,-15,-1,1,15,16,17};
static const int value[7] = {0,100,320,330,500,900,0};
static const int8_t pawn_pst[64] = {
 0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50,
 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5,
 0,0,0,20,20,0,0,0, 5,-5,-10,0,0,-10,-5,5,
 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0};
static const int8_t knight_pst[64] = {
 -50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40,
 -30,0,10,15,15,10,0,-30, -30,5,15,20,20,15,5,-30,
 -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30,
 -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50};
static int valid(int s) { return s >= 0 && s < 128 && !(s & 0x88); }
static int type(int p) { return p < 0 ? -p : p; }
static int friendly(int piece, int side) { return piece * side > 0; }

void chess_init(ChessPosition *p) {
    static const int8_t row[8] = {4,2,3,5,6,3,2,4};
    int i; memset(p, 0, sizeof(*p));
    for (i=0;i<8;i++) { p->board[i]=-row[i]; p->board[16+i]=-1; p->board[96+i]=1; p->board[112+i]=row[i]; }
    p->side=1; p->castling=15; p->ep=-1;
}
static int attacked(const ChessPosition *p, int sq, int by) {
    int i, s, q;
    int pawn = by == 1 ? 16 : -16;
    s=sq+pawn-1; if (valid(s) && p->board[s]==by) return 1;
    s=sq+pawn+1; if (valid(s) && p->board[s]==by) return 1;
    for (i=0;i<8;i++) { s=sq+knight[i]; if (valid(s) && p->board[s]==2*by) return 1; }
    for (i=0;i<8;i++) {
        s=sq+dirs[i];
        if (valid(s) && p->board[s]==6*by) return 1;
        while (valid(s)) {
            q=p->board[s];
            if (q) {
                int diag = dirs[i]==-17 || dirs[i]==-15 || dirs[i]==15 || dirs[i]==17;
                if (q*by>0 && (type(q)==5 || (diag && type(q)==3) || (!diag && type(q)==4))) return 1;
                break;
            }
            s+=dirs[i];
        }
    }
    return 0;
}
int chess_in_check(const ChessPosition *p, int side) {
    int s; for (s=0;s<128;s++) if (valid(s) && p->board[s]==6*side) return attacked(p,s,-side);
    return 1; /* malformed position without a king */
}
void chess_make(ChessPosition *p, ChessMove m, ChessUndo *u) {
    int piece=p->board[m.from], captured=p->board[m.to];
    u->move=m; u->captured=(int8_t)captured; u->castling=p->castling; u->ep=p->ep; u->halfmove=p->halfmove;
    p->board[m.from]=0; p->board[m.to]=(int8_t)(m.promotion ? p->side*m.promotion : piece);
    if (m.flags & CHESS_EP) { int c=m.to+(p->side==1?16:-16); u->captured=p->board[c]; p->board[c]=0; }
    if (m.flags & CHESS_CASTLE) {
        int rookfrom=m.to>m.from?m.from+3:m.from-4, rookto=m.to>m.from?m.from+1:m.from-1;
        p->board[rookto]=p->board[rookfrom]; p->board[rookfrom]=0;
    }
    if (type(piece)==6) p->castling &= p->side==1 ? (uint8_t)~3 : (uint8_t)~12;
    if (m.from==112 || m.to==112) p->castling &= (uint8_t)~2;
    if (m.from==119 || m.to==119) p->castling &= (uint8_t)~1;
    if (m.from==0 || m.to==0) p->castling &= (uint8_t)~8;
    if (m.from==7 || m.to==7) p->castling &= (uint8_t)~4;
    p->ep=(type(piece)==1 && abs((int)m.to-(int)m.from)==32) ? (m.from+m.to)/2 : -1;
    p->halfmove=(type(piece)==1 || u->captured) ? 0 : (uint16_t)(p->halfmove+1);
    p->side=(int8_t)-p->side;
}
void chess_unmake(ChessPosition *p, const ChessUndo *u) {
    ChessMove m=u->move; p->side=(int8_t)-p->side;
    p->board[m.from]=m.promotion ? p->side : p->board[m.to];
    p->board[m.to]=(m.flags & CHESS_EP) ? 0 : u->captured;
    if (m.flags & CHESS_EP) p->board[m.to+(p->side==1?16:-16)]=u->captured;
    if (m.flags & CHESS_CASTLE) {
        int rookfrom=m.to>m.from?m.from+3:m.from-4, rookto=m.to>m.from?m.from+1:m.from-1;
        p->board[rookfrom]=p->board[rookto]; p->board[rookto]=0;
    }
    p->castling=u->castling; p->ep=u->ep; p->halfmove=u->halfmove;
}
static void add(ChessPosition *p, ChessMove *out, int *n, int from, int to, int flags) {
    ChessMove m; ChessUndo u; int prom;
    if (!valid(to) || friendly(p->board[to],p->side) || type(p->board[to])==6) return;
    m.from=(uint8_t)from; m.to=(uint8_t)to; m.flags=(uint8_t)flags;
    prom=type(p->board[from])==1 && ((to>>4)==0 || (to>>4)==7);
    m.promotion=(uint8_t)(prom?2:0);
    do {
        chess_make(p,m,&u);
        if (!chess_in_check(p,-p->side) && *n<CHESS_MAX_MOVES) out[(*n)++]=m;
        chess_unmake(p,&u);
        if (!prom) break;
        m.promotion++;
    } while (m.promotion<=5);
}
int chess_moves(ChessPosition *p, ChessMove *out) {
    int s, n=0, i, t, piece, k, f, side=p->side;
    for (s=0;s<128;s++) {
        if (!valid(s) || !friendly(p->board[s],side)) continue;
        piece=type(p->board[s]);
        if (piece==1) {
            f=side==1?-16:16; t=s+f;
            if (valid(t) && !p->board[t]) {
                add(p,out,&n,s,t,0);
                t+=f;
                if ((s>>4)==(side==1?6:1) && valid(t) && !p->board[t]) add(p,out,&n,s,t,0);
            }
            for (i=-1;i<=1;i+=2) {
                t=s+f+i;
                if (valid(t) && (p->board[t]*side<0 || (t==p->ep && p->board[t-f]==-side)))
                    add(p,out,&n,s,t,t==p->ep && !p->board[t]?CHESS_EP:0);
            }
        } else if (piece==2 || piece==6) {
            for (i=0;i<8;i++) { t=s+(piece==2?knight[i]:dirs[i]); add(p,out,&n,s,t,0); }
            if (piece==6 && s==(side==1?116:4) && !attacked(p,s,-side)) {
                int bit=side==1?1:4;
                if ((p->castling&bit) && p->board[s+3]==4*side && !p->board[s+1] && !p->board[s+2] && !attacked(p,s+1,-side) && !attacked(p,s+2,-side)) add(p,out,&n,s,s+2,CHESS_CASTLE);
                if ((p->castling&(bit*2)) && p->board[s-4]==4*side && !p->board[s-1] && !p->board[s-2] && !p->board[s-3] && !attacked(p,s-1,-side) && !attacked(p,s-2,-side)) add(p,out,&n,s,s-2,CHESS_CASTLE);
            }
        } else {
            for (i=0;i<8;i++) {
                k=dirs[i]; f=k==-17 || k==-15 || k==15 || k==17;
                if ((piece==3 && !f) || (piece==4 && f)) continue;
                t=s+k;
                while (valid(t)) { add(p,out,&n,s,t,0); if (p->board[t]) break; t+=k; }
            }
        }
    }
    return n;
}
int chess_insufficient_material(const ChessPosition *p) {
    int s, minors=0, bishops=0, color=-1;
    for (s=0;s<128;s++) if (valid(s) && p->board[s]) {
        int t=type(p->board[s]);
        if (t==1 || t==4 || t==5) return 0;
        if (t==2) minors++;
        if (t==3) { int c=((s>>4)+(s&7))&1; minors++; bishops++; if (color<0) color=c; else if (color!=c) color=2; }
    }
    return minors<=1 || (bishops==minors && color!=2);
}
static int evaluate(const ChessPosition *p) {
    int s, score=0;
    for (s=0;s<128;s++) if (valid(s) && p->board[s]) {
        int q=p->board[s], t=type(q), ix=((s>>4)*8)+(s&7), v=value[t];
        if (q<0) ix^=56;
        if (t==1) v+=pawn_pst[ix]; else if (t==2) v+=knight_pst[ix];
        else if (t==3 || t==4 || t==5) { int x=ix&7, y=ix>>3; v+=14-2*(abs(3-x)+abs(3-y)); }
        score+=q>0?v:-v;
    }
    return score*p->side;
}
static int search(ChessPosition *p, int depth, int alpha, int beta, int ply, int qdepth) {
    ChessMove m[CHESS_MAX_MOVES]; ChessUndo u; int n, i, score, check=chess_in_check(p,p->side);
    if (p->halfmove>=100 || chess_insufficient_material(p)) return 0;
    n=chess_moves(p,m);
    if (!n) return check ? -CHESS_MATE+ply : 0;
    if (depth<=0 && !check) {
        int stand=evaluate(p); if (stand>=beta) return beta; if (stand>alpha) alpha=stand;
        if (qdepth<=0) return alpha;
    }
    /* Hard cap also prevents unbounded check extensions. */
    if (ply>=24) return evaluate(p);
    for (i=0;i<n;i++) {
        if (depth<=0 && !check && !p->board[m[i].to] && !(m[i].flags&CHESS_EP) && !m[i].promotion) continue;
        chess_make(p,m[i],&u);
        score=-search(p,depth-1,-beta,-alpha,ply+1,qdepth-1);
        chess_unmake(p,&u);
        if (score>=beta) return beta;
        if (score>alpha) alpha=score;
    }
    return alpha;
}
int chess_best_move(ChessPosition *p, int depth, ChessMove *best) {
    ChessMove m[CHESS_MAX_MOVES]; ChessUndo u; int n=chess_moves(p,m), i, score, alpha=-32000;
    if (!n) return 0;
    if (depth<1) depth=1;
    if (depth>4) depth=4;
    *best=m[0];
    for (i=0;i<n;i++) {
        chess_make(p,m[i],&u); score=-search(p,depth-1,-32000,-alpha,1,4); chess_unmake(p,&u);
        if (score>alpha) { alpha=score; *best=m[i]; }
    }
    return 1;
}
