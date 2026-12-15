#include <stdint.h>

/* ============================================================================
 * MOTOR DE AJEDREZ ITERATIVO PARA NES (6502) - NIVEL ~1400 ELO 
 * Colombian Developers - MIT license
 * Caracteristicas:
 *  - Cero llamadas recursivas (pila manual estatica de 80 bytes)
 *  - Uso total de RAM < 450 bytes (compatible con los 2KB internos de NES)
 *  - Tablero 0x88 (128 bytes)
 *  - Negamax + Poda Alfa-Beta + Quiescence Search (busqueda de capturas)
 *  - Evaluacion incremental con tablas Piece-Square (PST) en ROM
 *  - Compatible con llvm-mos y cc65
 * ============================================================================ */

#define MAX_PLY      8      /* 3 niveles normales + 5 niveles de Quiescence Search */
#define SEARCH_DEPTH 3      /* Profundidad base (3 ply + Quiescence ~ 1400 Elo) */
#define INF          30000
#define MATE_SCORE   29000

/* Piezas: Blancas > 0, Negras < 0, Vacio = 0 */
enum {
    EMPTY  = 0,
    PAWN   = 1,
    KNIGHT = 2,
    BISHOP = 3,
    ROOK   = 4,
    QUEEN  = 5,
    KING   = 6
};

/* Estructura de nodo para la pila iterativa (10 bytes por nivel = 80 bytes total) */
typedef struct {
    int16_t alpha;
    int16_t beta;
    int16_t best_score;
    uint8_t sq;          /* Casilla actual escaneada (0..127) */
    uint8_t dir_idx;     /* Indice en tabla de direcciones */
    uint8_t target_sq;   /* Casilla destino actual (para piezas deslizantes) */
    uint8_t phase;       /* 1: capturas, 2: movimientos normales, 3: fin */
} IterNode;

/* Historial para deshacer jugadas sin copiar el tablero (4 bytes por nivel = 32 bytes) */
typedef struct {
    uint8_t from;
    uint8_t to;
    int8_t  captured;
    int8_t  moved_piece;
} UndoInfo;

/* ============================================================================
 * MEMORIA RAM ESTATICA GLOBAL (EVITA EL USO DE LA PILA DEL 6502)
 * ============================================================================ */

int8_t   board[128];          /* Tablero 0x88 (128 bytes) */
IterNode stack[MAX_PLY];      /* Pila de busqueda manual (80 bytes) */
UndoInfo history[MAX_PLY];    /* Pila de deshacer jugadas (32 bytes) */

uint8_t  best_move_from;
uint8_t  best_move_to;
int16_t  current_eval;        /* Evaluacion incremental del tablero */

/* ============================================================================
 * TABLAS EN ROM (CONSTANTES PARA NO GASTAR RAM)
 * ============================================================================ */

const int16_t PIECE_VAL[7] = { 0, 100, 320, 330, 500, 900, 20000 };

/* Direcciones de movimiento en formato 0x88 */
const int8_t DIR_KNIGHT[8] = { -33, -31, -18, -14, 14, 18, 31, 33 };
const int8_t DIR_BISHOP[4] = { -17, -15, 15, 17 };
const int8_t DIR_ROOK[4]   = { -16, -1, 1, 16 };
const int8_t DIR_KING[8]   = { -17, -16, -15, -1, 1, 15, 16, 17 };

/* Tabla Piece-Square (PST) en ROM para control posicional y central (64 bytes) */
const int8_t PST_BONUS[64] = {
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10,-20,-20, 10, 10,  5,
     5, -5,-10,  0,  0,-10, -5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5,  5, 10, 25, 25, 10,  5,  5,
    10, 10, 20, 30, 30, 20, 10, 10,
    50, 50, 50, 50, 50, 50, 50, 50,
     0,  0,  0,  0,  0,  0,  0,  0
};

/* ============================================================================
 * FUNCIONES AUXILIARES DE TABLERO Y EVALUACION INCREMENTAL
 * ============================================================================ */

static int16_t get_pst(int8_t piece, uint8_t sq) {
    uint8_t sq64 = ((sq & 0x70) >> 1) | (sq & 0x07);
    if (piece > 0) {
        return PST_BONUS[sq64 ^ 56]; /* Invertir filas para piezas blancas */
    }
    return -PST_BONUS[sq64];
}

void init_board(void) {
    const int8_t setup[8] = { ROOK, KNIGHT, BISHOP, QUEEN, KING, BISHOP, KNIGHT, ROOK };
    uint8_t i;

    for (i = 0; i < 128; i++) {
        board[i] = EMPTY;
    }
    current_eval = 0;

    for (i = 0; i < 8; i++) {
        /* Negras (Fila 0 y 1 en 0x88) */
        board[i]       = -setup[i];
        board[i + 16]  = -PAWN;

        /* Blancas (Fila 6 y 7 en 0x88) */
        board[i + 96]  = PAWN;
        board[i + 112] = setup[i];

        /* Sumar bonificaciones posicionales iniciales */
        current_eval += get_pst(-setup[i], i);
        current_eval += get_pst(-PAWN, i + 16);
        current_eval += get_pst(PAWN, i + 96);
        current_eval += get_pst(setup[i], i + 112);
    }
}

void make_move(uint8_t ply, uint8_t from, uint8_t to) {
    int8_t piece = board[from];
    int8_t cap   = board[to];

    history[ply].from        = from;
    history[ply].to          = to;
    history[ply].captured    = cap;
    history[ply].moved_piece = piece;

    /* Restar posicion origen y sumar material/posicion capturada */
    current_eval -= get_pst(piece, from);

    if (cap < 0) {
        current_eval += PIECE_VAL[-cap] - get_pst(cap, to);
    } else if (cap > 0) {
        current_eval -= PIECE_VAL[cap] + get_pst(cap, to);
    }

    /* Promocion automatica a Dama */
    if (piece == PAWN && (to & 0x70) == 0x00) {
        piece = QUEEN;
        current_eval += (PIECE_VAL[QUEEN] - PIECE_VAL[PAWN]);
    } else if (piece == -PAWN && (to & 0x70) == 0x70) {
        piece = -QUEEN;
        current_eval -= (PIECE_VAL[QUEEN] - PIECE_VAL[PAWN]);
    }

    board[to]   = piece;
    board[from] = EMPTY;

    current_eval += get_pst(piece, to);
}

void unmake_move(uint8_t ply) {
    uint8_t from  = history[ply].from;
    uint8_t to    = history[ply].to;
    int8_t  cap   = history[ply].captured;
    int8_t  piece = history[ply].moved_piece;
    int8_t  curr  = board[to];

    current_eval -= get_pst(curr, to);

    /* Revertir material de promocion si ocurrio */
    if (piece == PAWN && curr == QUEEN) {
        current_eval -= (PIECE_VAL[QUEEN] - PIECE_VAL[PAWN]);
    } else if (piece == -PAWN && curr == -QUEEN) {
        current_eval += (PIECE_VAL[QUEEN] - PIECE_VAL[PAWN]);
    }

    board[from] = piece;
    board[to]   = cap;

    current_eval += get_pst(piece, from);

    if (cap > 0) {
        current_eval += PIECE_VAL[cap] + get_pst(cap, to);
    } else if (cap < 0) {
        current_eval -= PIECE_VAL[-cap] - get_pst(cap, to);
    }
}

/* ============================================================================
 * GENERADOR DE MOVIMIENTOS CON ESTADO (SIN ARRAYS DINAMICOS EN RAM)
 * Devuelve 1 si encontro un movimiento valido en el nodo actual, 0 si termino
 * ============================================================================ */

uint8_t next_move(IterNode *node, int8_t side, uint8_t captures_only, uint8_t *out_from, uint8_t *out_to) {
    while (node->sq < 128) {
        if (node->sq & 0x88) { /* Saltar mitad invalida del tablero 0x88 */
            node->sq = (node->sq + 8) & 0xF0;
            continue;
        }

        int8_t p = board[node->sq];
        if ((side > 0 && p <= 0) || (side < 0 && p >= 0)) {
            node->sq++;
            node->dir_idx   = 0;
            node->target_sq = 0xFF;
            continue;
        }

        uint8_t abs_p = (p > 0) ? (uint8_t)p : (uint8_t)(-p);

        /* --- PEONES --- */
        if (abs_p == PAWN) {
            int8_t  fwd       = (side > 0) ? -16 : 16;
            uint8_t start_row = (side > 0) ? 0x60 : 0x10;

            while (node->dir_idx < 4) {
                uint8_t d  = node->dir_idx++;
                uint8_t to = 0xFF;

                if (d == 0) {
                    to = (uint8_t)(node->sq + fwd - 1); /* Captura izquierda */
                } else if (d == 1) {
                    to = (uint8_t)(node->sq + fwd + 1); /* Captura derecha */
                } else if (d == 2 && !captures_only) {
                    to = (uint8_t)(node->sq + fwd);     /* Avance 1 casilla */
                } else if (d == 3 && !captures_only && (node->sq & 0x70) == start_row) {
                    if (board[node->sq + fwd] == EMPTY) {
                        to = (uint8_t)(node->sq + fwd + fwd); /* Avance 2 casillas */
                    }
                }

                if (!(to & 0x88)) {
                    int8_t target = board[to];
                    if (d < 2) {
                        if ((side > 0 && target < 0) || (side < 0 && target > 0)) {
                            *out_from = node->sq;
                            *out_to   = to;
                            return 1;
                        }
                    } else if (target == EMPTY) {
                        *out_from = node->sq;
                        *out_to   = to;
                        return 1;
                    }
                }
            }
        }
        /* --- CABALLOS Y REYES (NO DESLIZANTES) --- */
        else if (abs_p == KNIGHT || abs_p == KING) {
            const int8_t *dirs = (abs_p == KNIGHT) ? DIR_KNIGHT : DIR_KING;
            while (node->dir_idx < 8) {
                uint8_t to = (uint8_t)(node->sq + dirs[node->dir_idx++]);
                if (!(to & 0x88)) {
                    int8_t target = board[to];
                    if (target == EMPTY && !captures_only) {
                        *out_from = node->sq;
                        *out_to   = to;
                        return 1;
                    }
                    if ((side > 0 && target < 0) || (side < 0 && target > 0)) {
                        *out_from = node->sq;
                        *out_to   = to;
                        return 1;
                    }
                }
            }
        }
        /* --- ALFILES, TORRES Y DAMAS (DESLIZANTES) --- */
        else {
            uint8_t max_dirs = (abs_p == QUEEN) ? 8 : 4;
            const int8_t *dirs = (abs_p == BISHOP) ? DIR_BISHOP :
                                 (abs_p == ROOK)   ? DIR_ROOK   : DIR_KING;

            while (node->dir_idx < max_dirs) {
                if (node->target_sq == 0xFF) {
                    node->target_sq = (uint8_t)(node->sq + dirs[node->dir_idx]);
                } else {
                    node->target_sq = (uint8_t)(node->target_sq + dirs[node->dir_idx]);
                }

                if (node->target_sq & 0x88) {
                    node->dir_idx++;
                    node->target_sq = 0xFF;
                    continue;
                }

                int8_t target = board[node->target_sq];
                if (target == EMPTY) {
                    if (!captures_only) {
                        *out_from = node->sq;
                        *out_to   = node->target_sq;
                        return 1;
                    }
                } else {
                    uint8_t is_enemy = (uint8_t)((side > 0 && target < 0) || (side < 0 && target > 0));
                    uint8_t dest     = node->target_sq;
                    node->dir_idx++;
                    node->target_sq = 0xFF;
                    if (is_enemy) {
                        *out_from = node->sq;
                        *out_to   = dest;
                        return 1;
                    }
                }
            }
        }

        /* Pasar a la siguiente casilla del tablero */
        node->sq++;
        node->dir_idx   = 0;
        node->target_sq = 0xFF;
    }
    return 0;
}

/* ============================================================================
 * BUSQUEDA ITERATIVA NEGAMAX + ALFA-BETA + QUIESCENCE (ZERO RECURSION)
 * ============================================================================ */

int16_t search_best_move(int8_t root_side) {
    int8_t  ply  = 0;
    int8_t  side = root_side;
    uint8_t from, to;

    stack[0].alpha      = -INF;
    stack[0].beta       = INF;
    stack[0].best_score = -INF;
    stack[0].sq         = 0;
    stack[0].dir_idx    = 0;
    stack[0].target_sq  = 0xFF;
    stack[0].phase      = 1; /* Fase 1: capturas primero */

    while (ply >= 0) {
        IterNode *node = &stack[ply];
        uint8_t is_quiescence = (uint8_t)(ply >= SEARCH_DEPTH);

        /* En Quiescence Search, evaluar posicion estatica ("Stand Pat") */
        if (is_quiescence && node->phase == 1 && node->sq == 0 && node->dir_idx == 0) {
            int16_t stand_pat = (side > 0) ? current_eval : (int16_t)(-current_eval);
            if (stand_pat >= node->beta) {
                int16_t score = stand_pat;
                ply--;
                side = (int8_t)(-side);
                if (ply >= 0) {
                    unmake_move((uint8_t)ply);
                    score = (int16_t)(-score);
                    if (score > stack[ply].best_score) stack[ply].best_score = score;
                    if (score > stack[ply].alpha)      stack[ply].alpha      = score;
                }
                continue;
            }
            if (stand_pat > node->alpha) {
                node->alpha = stand_pat;
            }
            node->best_score = stand_pat;
        }

        /* Fase 1: Capturas | Fase 2: Jugadas tranquilas */
        uint8_t found = 0;
        if (node->phase == 1) {
            found = next_move(node, side, 1, &from, &to);
            if (!found) {
                if (is_quiescence || ply == MAX_PLY - 1) {
                    node->phase = 3;
                } else {
                    node->phase     = 2;
                    node->sq        = 0;
                    node->dir_idx   = 0;
                    node->target_sq = 0xFF;
                }
            }
        }
        if (node->phase == 2) {
            found = next_move(node, side, 0, &from, &to);
            if (!found) {
                node->phase = 3;
            }
        }

        /* Si encontramos movimiento y no hay corte Alfa-Beta */
        if (found && node->alpha < node->beta) {
            int8_t target_piece = board[to];
            if (target_piece == KING || target_piece == -KING) {
                node->best_score = (int16_t)(MATE_SCORE - ply);
                node->alpha      = node->best_score;
                node->phase      = 3;
                if (ply == 0) {
                    best_move_from = from;
                    best_move_to   = to;
                }
                continue;
            }

            make_move((uint8_t)ply, from, to);

            /* Bajar un nivel (equivale a llamada recursiva) */
            ply++;
            side = (int8_t)(-side);
            stack[ply].alpha      = (int16_t)(-node->beta);
            stack[ply].beta       = (int16_t)(-node->alpha);
            stack[ply].best_score = -INF;
            stack[ply].sq         = 0;
            stack[ply].dir_idx    = 0;
            stack[ply].target_sq  = 0xFF;
            stack[ply].phase      = 1;
            continue;
        }

        /* Subir un nivel (equivale a return) */
        int16_t final_score = node->best_score;
        ply--;
        side = (int8_t)(-side);

        if (ply >= 0) {
            uint8_t moved_from = history[ply].from;
            uint8_t moved_to   = history[ply].to;
            unmake_move((uint8_t)ply);

            int16_t score = (int16_t)(-final_score);
            if (score > stack[ply].best_score) {
                stack[ply].best_score = score;
                if (ply == 0) {
                    best_move_from = moved_from;
                    best_move_to   = moved_to;
                }
            }
            if (score > stack[ply].alpha) {
                stack[ply].alpha = score;
            }
        } else {
            return final_score;
        }
    }
    return 0;
}
