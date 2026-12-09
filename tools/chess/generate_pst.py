# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate MACO initialization/evaluation for the supplied piece-square tables."""
from pathlib import Path
root = Path(__file__).resolve().parents[2]
tables = [
 [0,0,0,0,0,0,0,0,50,50,50,50,50,50,50,50,10,10,20,30,30,20,10,10,5,5,10,25,25,10,5,5,0,0,0,20,20,0,0,0,5,-5,-10,0,0,-10,-5,5,5,10,10,-20,-20,10,10,5,0,0,0,0,0,0,0,0],
 [-50,-40,-30,-30,-30,-30,-40,-50,-40,-20,0,0,0,0,-20,-40,-30,0,10,15,15,10,0,-30,-30,5,15,20,20,15,5,-30,-30,0,15,20,20,15,0,-30,-30,5,10,15,15,10,5,-30,-40,-20,0,5,5,0,-20,-40,-50,-40,-30,-30,-30,-30,-40,-50],
 [-20,-10,-10,-10,-10,-10,-10,-20,-10,0,0,0,0,0,0,-10,-10,0,5,10,10,5,0,-10,-10,5,5,10,10,5,5,-10,-10,0,10,10,10,10,0,-10,-10,10,10,10,10,10,0,-10,-10,5,0,0,0,0,5,-10,-20,-10,-10,-10,-10,-10,-10,-20],
 [-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-30,-40,-40,-50,-50,-40,-40,-30,-20,-30,-30,-40,-40,-30,-30,-20,-10,-20,-20,-20,-20,-20,-20,-10,20,20,0,0,0,0,20,20,20,30,10,0,0,10,30,20],
]
lines=['// Generated from the provided PST values by tools/chess/generate_pst.py.',
       '// ai_state[224..479] holds four tables. Initialization runs once at boot.', 'FUNCTION init_pst() {']
for j, table in enumerate(tables):
    assert len(table)==64
    for i, value in enumerate(table):
        if value: lines.append(f'    ai_state[{224+j*64+i}] = {value};')
lines += ['}', '', 'FUNCTION evaluate_chess() {', '    chess_score = 0;', '    chess_scan = 0;',
          '    while (chess_scan < 128) {', '        if ((chess_scan & 0x88) == 0) {',
          '            chess_piece = board[chess_scan];', '            if (chess_piece != 0) {',
          '                move_piece = chess_piece;', '                move_target = ((chess_scan >> 4) * 8) + (chess_scan & 7);',
          '                if (chess_piece < 0) {', '                    move_piece = -chess_piece;',
          '                    move_target = move_target ^ 56;', '                }',
          '                move_delta = piece_values[move_piece];',
          '                if (move_piece == 1) {', '                    move_delta = move_delta + ai_state[224 + move_target];', '                }',
          '                if (move_piece == 2) {', '                    move_delta = move_delta + ai_state[288 + move_target];', '                }',
          '                if ((move_piece == 3) | (move_piece == 4) | (move_piece == 5)) {',
          '                    move_delta = move_delta + ai_state[352 + move_target];', '                }',
          '                if (move_piece == 6) {', '                    move_delta = move_delta + ai_state[416 + move_target];', '                }',
          '                if (chess_piece > 0) {', '                    chess_score = chess_score + move_delta;', '                } else {',
          '                    chess_score = chess_score - move_delta;', '                }', '            }', '        }',
          '        chess_scan += 1;', '    }', '    if (chess_side < 0) {', '        chess_score = -chess_score;', '    }', '}']
(root/'examples/chess/modules/pst.maco').write_text('\n'.join(lines)+'\n', encoding='ascii')
print('Generated MACO piece-square tables')
