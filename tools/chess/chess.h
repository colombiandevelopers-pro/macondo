/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Chess rules and search for the Macondo chess example. GPL-2.0. */
#ifndef MACONDO_CHESS_H
#define MACONDO_CHESS_H
#include <stdint.h>

/* 0x88 board: row 0 is rank 8, positive pieces are white. */
typedef struct {
    int8_t board[128];
    int8_t side;
    uint8_t castling; /* white king/queen, black king/queen: 1,2,4,8 */
    int16_t ep;       /* en passant target, or -1 */
    uint16_t halfmove;
} ChessPosition;
typedef struct { uint8_t from, to, promotion, flags; } ChessMove;
typedef struct { ChessMove move; int8_t captured; uint8_t castling; int16_t ep; uint16_t halfmove; } ChessUndo;
#define CHESS_MAX_MOVES 256
#define CHESS_EP 1
#define CHESS_CASTLE 2
#define CHESS_MATE 30000

void chess_init(ChessPosition *p);
int chess_in_check(const ChessPosition *p, int side);
int chess_moves(ChessPosition *p, ChessMove *moves);
void chess_make(ChessPosition *p, ChessMove m, ChessUndo *undo);
void chess_unmake(ChessPosition *p, const ChessUndo *undo);
int chess_best_move(ChessPosition *p, int depth, ChessMove *best);
int chess_insufficient_material(const ChessPosition *p);
#endif
