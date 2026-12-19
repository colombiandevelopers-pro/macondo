"""Generate every original resource for Brickbound.

The hardcoded 40x15 level matrix, solid-colour placeholder sprites, Tiled maps,
desktop script map, block table and original chiptune audio are all produced
from this file.  No third-party art or samples are used.

Run:
    python examples/medium/brickbound/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, png, put, render_wav,
                         script_map_calls, tiled_map, tile_sheet, tileset_json,
                         tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'
CONFIG = HERE / 'config'

# ---- compact 14-colour palette shared by every colour target ------------
COLORS = {
    'S': (96, 160, 248),    # sky
    'G': (176, 112, 56),    # ground / brick base
    'D': (120, 72, 40),     # ground border / Goomba / dark accents
    'R': (216, 88, 48),     # brick / mushroom
    'K': (136, 48, 32),     # brick mortar / dark accent
    'Y': (248, 208, 48),    # ? block / coin
    'O': (168, 120, 16),    # ? block border / mark
    'U': (160, 152, 136),   # used block
    'V': (96, 96, 112),     # used block border
    'P': (64, 176, 72),     # pipe / Koopa
    'T': (24, 104, 48),     # pipe dark / Koopa shell
    'W': (248, 248, 248),   # white accents
    'B': (40, 96, 232),     # player small/big
    'F': (248, 136, 32),    # fire player / flower / fireball / flag
    'N': (248, 192, 144),   # skin / cream
}

# Game Boy uses three monochrome tones; each source char maps to a shade.
MONO = {
    'S': (255, 255, 255),
    'G': (170, 170, 170),
    'D': (85, 85, 85),
    'R': (170, 170, 170),
    'K': (85, 85, 85),
    'Y': (255, 255, 255),
    'O': (85, 85, 85),
    'U': (170, 170, 170),
    'V': (85, 85, 85),
    'P': (170, 170, 170),
    'T': (85, 85, 85),
    'W': (255, 255, 255),
    'B': (170, 170, 170),
    'F': (85, 85, 85),
    'N': (255, 255, 255),
}

# ---- 16x16 placeholder tiles --------------------------------------------
T_SKY, T_GROUND, T_BRICK, T_QBLOCK, T_USED, T_PIPE, T_FLAG = range(7)
GID = lambda index: index + 1
SOLID_TILES = {T_GROUND, T_BRICK, T_QBLOCK, T_PIPE}
SOLID_GIDS = {GID(i) for i in SOLID_TILES}
LEGEND_GID = {
    '.': GID(T_SKY),
    '#': GID(T_GROUND),
    'B': GID(T_BRICK),
    'C': GID(T_QBLOCK),
    '!': GID(T_QBLOCK),
    '|': GID(T_PIPE),
    'F': GID(T_FLAG),
}
BLOCK_KIND = {'B': 1, 'C': 2, '!': 3}


def solid_tile(ch):
    return [ch * 16 for _ in range(16)]


def border_tile(fill, edge):
    rows = []
    for y in range(16):
        if y == 0 or y == 15:
            rows.append(edge * 16)
        else:
            rows.append(edge + fill * 14 + edge)
    return rows


def brick_tile():
    rows = []
    for y in range(16):
        line = []
        offset = 0 if (y // 4) % 2 == 0 else 4
        for x in range(16):
            if y % 4 == 0:
                line.append('K')
            elif (x + offset) % 8 == 0:
                line.append('K')
            else:
                line.append('R')
        rows.append(''.join(line))
    return rows


def qblock_tile():
    mark = [
        " OOO ",
        "O   O",
        "    O",
        "   O ",
        "  O  ",
        "     ",
        "  O  ",
    ]
    rows = []
    for y in range(16):
        line = []
        for x in range(16):
            ch = 'Y'
            if y == 0 or y == 15 or x == 0 or x == 15:
                ch = 'O'
            gy, gx = y - 4, x - 5
            if 0 <= gy < len(mark) and 0 <= gx < len(mark[0]) and mark[gy][gx] != ' ':
                ch = 'O'
            line.append(ch)
        rows.append(''.join(line))
    return rows


def pipe_tile():
    rows = []
    for y in range(16):
        line = []
        for x in range(16):
            ch = 'P'
            if x < 2 or x > 13:
                ch = 'T'
            elif y == 0 or y == 15:
                ch = 'T'
            line.append(ch)
        rows.append(''.join(line))
    return rows


def flag_tile():
    rows = []
    for y in range(16):
        line = ['S'] * 16
        for x in (6, 7):
            line[x] = 'W'
        if 2 <= y <= 9:
            width = 6 - abs(y - 5)
            for x in range(8, 8 + max(1, width)):
                line[x] = 'F'
        rows.append(''.join(line))
    return rows


TILES = [
    solid_tile('S'),
    border_tile('G', 'D'),
    brick_tile(),
    qblock_tile(),
    border_tile('U', 'V'),
    pipe_tile(),
    flag_tile(),
]

# ---- 16x16 pixel-art sprites (<=3 opaque colors per sprite for GB/NGPC) ---
def flip_h(rows):
    return [r[::-1] for r in rows]


# Girl hero (facing right): hair bow, ponytail, expressive face, flared dress.
SMALL_PLAYER_SPR = [
    "                ",
    "     RR KKK     ",
    "    RRRRKKKK    ",
    "   RRKKKKKKKN   ",
    "  KKKNNNNKNNN   ",
    "  KKKNNNNKNNN   ",
    "   KKNNNNNNN    ",
    "     RRRRRR     ",
    "    RRRRRRRR    ",
    "   NNRRRRRRNN   ",
    "   NRRRRRRRRN   ",
    "    RRRRRRRR    ",
    "     NN  NN     ",
    "     NN  NN     ",
    "     KK  KK     ",
    "     KKK KKK    ",
]

SMALL_PLAYER_W_SPR = [
    "                ",
    "     RR KKK     ",
    "    RRRRKKKK    ",
    "   RRKKKKKKKN   ",
    "  KKKNNNNKNNN   ",
    "  KKKNNNNKNNN   ",
    "   KKNNNNNNN    ",
    "     RRRRRR     ",
    "    RRRRRRRR    ",
    "  NNRRRRRRRR    ",
    "   NRRRRRRRRNN  ",
    "    RRRRRRRR    ",
    "    NN    NN    ",
    "   NN      NN   ",
    "   KK      KK   ",
    "  KKK      KKK  ",
]


def make_girl_top(accent):
    return [
        "    " + accent * 2 + " KKKK     ",
        "   " + accent * 4 + "KKKKK    ",
        "  " + accent * 2 + "KKKKKKKKKK  ",
        "  KKKKKKKKKKN   ",
        " KKKKNNNNKNNN   ",
        " KKKKNNNNKNNN   ",
        " KKKKNNNNNNN    ",
        " KKK  NNNNN     ",
        "  KK  " + accent * 4 + "      ",
        "     " + accent * 6 + "     ",
        "    " + accent * 8 + "    ",
        "   " + accent * 8 + "N    ",
        "   N" + accent * 6 + "NN    ",
        "   NN" + accent * 5 + "      ",
        "    " + accent * 6 + "      ",
        "    " + accent * 6 + "      ",
    ]


def make_girl_bot(skirt, step):
    if step == 0:
        legs = [
            "     NN  NN     ",
            "     NN  NN     ",
            "     KK  KK     ",
            "     KKK KKK    ",
        ]
    else:
        legs = [
            "    NN    NN    ",
            "   NN      NN   ",
            "   KK      KK   ",
            "  KKK      KKK  ",
        ]
    return [
        "    KKKKKKKK    ",
        "   " + skirt * 10 + "   ",
        "   " + skirt * 10 + "   ",
        "  " + skirt * 12 + "  ",
        "  " + skirt * 12 + "  ",
        "  " + skirt * 12 + "  ",
        " " + skirt * 14 + " ",
        " " + skirt * 14 + " ",
        " " + skirt * 14 + " ",
        "  " + skirt * 12 + "  ",
        "  KKKKKKKKKKKK  ",
        "                ",
    ] + legs


# Hedgehog enemy (replaces Goomba), facing right.
HEDGEHOG_SPR = [
    "                ",
    "     K  K  K    ",
    "    KGKKGKKGK   ",
    "   KGGGGGGGGK   ",
    "  KGGGGGGGGGGK  ",
    " KGGGGGGNNNNNK  ",
    " KGGGGGGNNKNNK  ",
    " KGGGGGGNNNNNNK ",
    "  KGGGGGGGGNNKK ",
    "  KGGGGGGNNNNN  ",
    "   KGGGGNNNNN   ",
    "    KKKKKKKK    ",
    "     NN  NN     ",
    "     NN  NN     ",
    "    KKK  KKK    ",
    "    KK    KK    ",
]

HEDGEHOG_W_SPR = [
    "                ",
    "    K  K  K     ",
    "   KGKKGKKGK    ",
    "  KGGGGGGGGGK   ",
    " KGGGGGGGGGGGK  ",
    " KGGGGGGNNNNNK  ",
    " KGGGGGGNNKNNK  ",
    " KGGGGGGNNNNNNK ",
    "  KGGGGGGGGNNKK ",
    "  KGGGGGGNNNNN  ",
    "   KGGGGNNNNN   ",
    "    KKKKKKKK    ",
    "    NN    NN    ",
    "   NN      NN   ",
    "   KK      KK   ",
    "  KKK      KKK  ",
]

HEDGEHOG_FLAT_SPR = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "   K  K  K  K   ",
    "  KGGGGGGGGGGK  ",
    " KGGGGGGNNKNNK  ",
    " KGGGGGGNNNNNNK ",
    " KGGGGGGGGGGKKK ",
    "  KKKKKKKKKKKK  ",
    "                ",
]

# Snail enemy (replaces Koopa), facing right; retracts into spiral shell.
SNAIL_SPR = [
    "                ",
    "            N N ",
    "            T T ",
    "   TTTTT    N N ",
    "  TPPPPPT   NNN ",
    " TPTPPPTPT NNTN ",
    " TPPTPTPPT NNNN ",
    " TPTPPPTPT NNNN ",
    "  TPPPPPT  NNN  ",
    "  TTTTTTTTNNNN  ",
    "  NNNNNNNNNNNN  ",
    " NNNNNNNNNNNNN  ",
    " NNNNNNNNNNNN   ",
    "  TT  TT  TT    ",
    "  TTTTTTTTTTT   ",
    "                ",
]

SNAIL_W_SPR = [
    "                ",
    "           N N  ",
    "           T T  ",
    "   TTTTT   N N  ",
    "  TPPPPPT  NNN  ",
    " TPTPPPTPT NNTN ",
    " TPPTPTPPT NNNN ",
    " TPTPPPTPT NNNN ",
    "  TPPPPPT  NNN  ",
    "  TTTTTTTTNNNN  ",
    " NNNNNNNNNNNNNN ",
    "NNNNNNNNNNNNNNN ",
    " NNNNNNNNNNNNN  ",
    "   TT  TT  TT   ",
    "  TTTTTTTTTTTT  ",
    "                ",
]

SNAIL_SHELL_SPR = [
    "                ",
    "                ",
    "                ",
    "    TTTTTTTT    ",
    "   TPPPPPPPPT   ",
    "  TPPWPPPPWPPT  ",
    " TPWPTWTTWTPWPT ",
    " TPPTWPPPWTPPPT ",
    " TPPTWPWWPTPPPT ",
    " TPPTTPPPTTPPPT ",
    "  TPPPPPPPPPPT  ",
    "   TPPPPPPPPT   ",
    "    TTTTTTTT    ",
    "                ",
    "                ",
    "                ",
]

# Star bonus (replaces Mushroom).
STAR_SPR = [
    "       OO       ",
    "       YO       ",
    "      OYYO      ",
    "      OYYO      ",
    " OOOOOYWWYOOOOO ",
    " OYYYYYWWYYYYYO ",
    "  OYYYOYYOYYYO  ",
    "   OYYOYYOYYO   ",
    "    OYYYYYYO    ",
    "    OYYYYYYO    ",
    "   OYYYYYYYYO   ",
    "   OYYOOOOYYO   ",
    "  OYYO    OYYO  ",
    "  OYO      OYO  ",
    "  OO        OO  ",
    "                ",
]

FLOWER_SPR = [
    "     FFFFFF     ",
    "   FFFFFFFFWF   ",
    "  FFWWWWWWWWFF  ",
    " FWWFFFFFFFFWWF ",
    " FWFWWWWWWWWFWF ",
    " FWWFFFFFFFFWWF ",
    "  FFWWWWWWWWFF  ",
    "   FFFFFFFFFF   ",
    "     PPPPPP     ",
    "       PP       ",
    "  PPPP PP PPPP  ",
    " PPPPP PP PPPPP ",
    "  PPPPPPPPPPPP  ",
    "   PPPPPPPPPP   ",
    "       PP       ",
    "                ",
]

# Strawberry fruit collectible (replaces Coin).
FRUIT_SPR = [
    "       PP       ",
    "     PPPPPP     ",
    "    PPPPPPRP    ",
    "   PRRRRRRRRP   ",
    "  PRRWRRRRWRRP  ",
    "  PRRRRRRRRRRP  ",
    "  PRRRRRWRRRRP  ",
    "  PRRWRRRRRRRP  ",
    "   PRRRRRWRRP   ",
    "   PRRWRRRRRP   ",
    "    PRRRRRRP    ",
    "     PRWRRP     ",
    "      PRRP      ",
    "       PP       ",
    "                ",
    "                ",
]

FIREBALL_SPR = [
    "                ",
    "                ",
    "                ",
    "                ",
    "      FFFF      ",
    "     FYYYYF     ",
    "    FYWWWWYF    ",
    "    FYWWWWYF    ",
    "    FYWWWWYF    ",
    "    FYWWWWYF    ",
    "     FYYYYF     ",
    "      FFFF      ",
    "                ",
    "                ",
    "                ",
    "                ",
]

DEBRIS_SPR = [
    "                ",
    "                ",
    "                ",
    "                ",
    "     KKKKKK     ",
    "    KRRRRRRK    ",
    "    KRRKKRRK    ",
    "    KRKKKKRK    ",
    "    KRRRRRRK    ",
    "    KRRKKRRK    ",
    "     KKKKKK     ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]


SPRITES = {
    'small_player.bmp': SMALL_PLAYER_SPR,
    'small_player_w.bmp': SMALL_PLAYER_W_SPR,
    'small_player_l.bmp': flip_h(SMALL_PLAYER_SPR),
    'small_player_lw.bmp': flip_h(SMALL_PLAYER_W_SPR),
    'big_top.bmp': make_girl_top('R'),
    'big_top_l.bmp': flip_h(make_girl_top('R')),
    'big_bottom.bmp': make_girl_bot('B', 0),
    'big_bottom_w.bmp': make_girl_bot('B', 1),
    'big_bottom_l.bmp': flip_h(make_girl_bot('B', 0)),
    'big_bottom_lw.bmp': flip_h(make_girl_bot('B', 1)),
    'fire_top.bmp': make_girl_top('W'),
    'fire_top_l.bmp': flip_h(make_girl_top('W')),
    'fire_bottom.bmp': make_girl_bot('F', 0),
    'fire_bottom_w.bmp': make_girl_bot('F', 1),
    'fire_bottom_l.bmp': flip_h(make_girl_bot('F', 0)),
    'fire_bottom_lw.bmp': flip_h(make_girl_bot('F', 1)),
    'goomba.bmp': HEDGEHOG_SPR,
    'goomba_w.bmp': HEDGEHOG_W_SPR,
    'goomba_l.bmp': flip_h(HEDGEHOG_SPR),
    'goomba_lw.bmp': flip_h(HEDGEHOG_W_SPR),
    'goomba_flat.bmp': HEDGEHOG_FLAT_SPR,
    'koopa.bmp': SNAIL_SPR,
    'koopa_w.bmp': SNAIL_W_SPR,
    'koopa_l.bmp': flip_h(SNAIL_SPR),
    'koopa_lw.bmp': flip_h(SNAIL_W_SPR),
    'shell.bmp': SNAIL_SHELL_SPR,
    'mushroom.bmp': STAR_SPR,
    'flower.bmp': FLOWER_SPR,
    'fireball.bmp': FIREBALL_SPR,
    'debris.bmp': DEBRIS_SPR,
    'blank.bmp': solid_tile('S'),
    'brick.bmp': TILES[T_BRICK],
    'qblock.bmp': TILES[T_QBLOCK],
    'used.bmp': TILES[T_USED],
    'coin.bmp': FRUIT_SPR,
}

# ---- hardcoded 40x15 level matrix --------------------------------------
ROWS, COLS = 15, 40


# Hardcoded 40x15 level matrix:
#   '.' sky   '#' ground   'B' brick   'C' ? block (coin)   '!' ? block (power)
#   '|' pipe  'F' goal flag
# Row 9 holds the ? blocks and bricks; rows 11-12 hold the two pipes; rows
# 13-14 are the ground with a two-tile pit at columns 20-21; column 35 is the goal.
MATRIX = [
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    ".....C..B!BB...........!..BBCB.B........",
    "...................................F....",
    "..............||................||.F....",
    "..............||................||.F....",
    "####################..##################",
    "####################..##################",
]
assert len(MATRIX) == ROWS
for _row in MATRIX:
    assert len(_row) == COLS, (len(_row), _row)


def matrix_cells(matrix):
    data = blank_map(COLS, ROWS)
    block_entries = []
    for y, row in enumerate(matrix):
        for x, ch in enumerate(row):
            data[y * COLS + x] = LEGEND_GID[ch]
            if ch in BLOCK_KIND:
                key = (y << 6) | x
                block_entries.append((key | (BLOCK_KIND[ch] << 10), x, y, BLOCK_KIND[ch]))
    return data, block_entries


LEVEL_DATA, BLOCK_ENTRIES = matrix_cells(MATRIX)
assert len(BLOCK_ENTRIES) == 11, BLOCK_ENTRIES
SOLID_CELLS = {
    (x, y) for y in range(ROWS) for x in range(COLS)
    if LEVEL_DATA[y * COLS + x] in SOLID_GIDS
}

# Elaborate Level 2 (40x15): multi-tier platforms, tall pipes, 4 pits,
# high secret ? blocks, stone staircase before the goal flag.
MATRIX_2 = [
    "........................................",
    "........................................",
    "........................................",
    "........................................",
    "............C!C.........................",
    "........................................",
    "......BBB........BBB.......B!B..........",
    "........................................",
    "........................................",
    "..C.B!.............||..........#...F....",
    "............||.....||.........##...F....",
    ".......||...||.....||........###...F....",
    ".......||...||.....||.......####...F....",
    "#########..######..#####..######..######",
    "#########..######..#####..######..######",
]
assert len(MATRIX_2) == ROWS
for _row in MATRIX_2:
    assert len(_row) == COLS, (len(_row), _row)

LEVEL_DATA_2, BLOCK_ENTRIES_2 = matrix_cells(MATRIX_2)
assert len(BLOCK_ENTRIES_2) == 15, BLOCK_ENTRIES_2
SOLID_CELLS_2 = {
    (x, y) for y in range(ROWS) for x in range(COLS)
    if LEVEL_DATA_2[y * COLS + x] in SOLID_GIDS
}

# ---- original chiptune audio -------------------------------------------
THEME = [
    (523, 6), (659, 6), (784, 6), (659, 6), (880, 6), (784, 6), (659, 12),
    (587, 6), (698, 6), (880, 6), (698, 6), (784, 6), (659, 6), (587, 12),
    (523, 6), (587, 6), (659, 6), (784, 6), (880, 6), (784, 6), (659, 6), (523, 6),
    (494, 6), (587, 6), (740, 6), (587, 6), (523, 6), (494, 6), (523, 12),
    (0, 6), (0, 6),
]
SFX = {
    'jump':  [(440, 2), (660, 3), (880, 3)],
    'coin':  [(1319, 3), (1760, 6)],
    'stomp': [(392, 2), (587, 3), (880, 3)],
    'power': [(523, 3), (659, 3), (784, 3), (1047, 6)],
    'hurt':  [(330, 3), (247, 4), (165, 6)],
    'brick': [(196, 2), (147, 3), (110, 3)],
    'fire':  [(880, 2), (1175, 2)],
    'kick':  [(659, 2), (988, 3)],
    'goal':  [(659, 5), (784, 5), (1047, 5), (1319, 10)],
}


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    used_sprite_colors = set()
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        whole = {ch for row in rows for ch in row} - {' '}
        assert len(whole) <= 3, (name, whole)
        used_sprite_colors.update(COLORS[ch] for ch in whole)
        bmp(ASSETS / name, rows, COLORS)
        bmp(gb / name, rows, MONO)
    assert len(used_sprite_colors) <= 15, len(used_sprite_colors)

    tile_sheet(ASSETS / 'tiles.png', TILES, COLORS)
    tile_sheet(gb / 'tiles.png', TILES, MONO)
    tileset_json(MAPS / 'tiles.tsj', 'brickbound_tiles',
                 '../assets/tiles.png', len(TILES), SOLID_TILES)
    tileset_json(MAPS / 'tiles_gb.tsj', 'brickbound_tiles_gb',
                 '../assets/gb/tiles.png', len(TILES), SOLID_TILES)
    tiled_map(MAPS / 'level.json', LEVEL_DATA, 'tiles.tsj', layer_name='Level')
    tiled_map(MAPS / 'level_gb.json', LEVEL_DATA, 'tiles_gb.tsj', layer_name='Level')
    tiled_map(MAPS / 'level2.json', LEVEL_DATA_2, 'tiles.tsj', layer_name='Level')
    tiled_map(MAPS / 'level2_gb.json', LEVEL_DATA_2, 'tiles_gb.tsj', layer_name='Level')

    # Desktop uses script maps for visuals and collision; only this target
    # compiles the generated functions.
    (CONFIG / 'script_maps.maco').write_text(
        '// Generated by make_assets.py. Do not edit by hand.\n' +
        '\n'.join(script_map_calls(LEVEL_DATA, SOLID_CELLS, 'build_map_1')) + '\n\n' +
        '\n'.join(script_map_calls(LEVEL_DATA_2, SOLID_CELLS_2, 'build_map_2')) + '\n',
        encoding='ascii')

    # Generated hardcoded block tables and readable matrix comments.
    lines = [
        '// Generated by make_assets.py. Do not edit by hand.',
        '// Level 1 matrix (40 x 15):',
        '//',
    ]
    for row in MATRIX:
        lines.append('//   ' + row)
    lines += [
        '//',
        '// Level 2 matrix (40 x 15):',
        '//',
    ]
    for row in MATRIX_2:
        lines.append('//   ' + row)
    lines += [
        '//',
        '// Packed block table: low 10 bits = (ty << 6) | tx,',
        '// bits 10..12 = kind (1 brick, 2 ?coin, 3 ?power).',
        'FUNCTION load_blocks() {',
        '    if (current_level == 0) {',
        f'        block_count = {len(BLOCK_ENTRIES)};',
    ]
    for index, (value, x, y, kind) in enumerate(BLOCK_ENTRIES):
        lines.append(f'        blocks[{index}] = {value};')
    lines += [
        '    } else {',
        f'        block_count = {len(BLOCK_ENTRIES_2)};',
    ]
    for index, (value, x, y, kind) in enumerate(BLOCK_ENTRIES_2):
        lines.append(f'        blocks[{index}] = {value};')
    lines.append('    }')
    lines.append('}')
    (CONFIG / 'level_data.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    tones(ASSETS / 'theme.m8t', THEME, 'Brickbound original looping theme')
    render_wav(ASSETS / 'theme.m8t', ASSETS / 'theme.wav')
    for name, notes in SFX.items():
        tones(ASSETS / f'{name}.m8t', notes, f'Brickbound {name} effect')
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    # Low-resource targets share one short tone effect.
    tones(ASSETS / 'sfx.m8t', SFX['coin'], 'Brickbound shared tone effect')
    print(f'Generated Brickbound resources in {HERE}')


if __name__ == '__main__':
    main()
