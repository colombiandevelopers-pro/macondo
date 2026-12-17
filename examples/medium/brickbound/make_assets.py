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

# ---- 16x16 placeholder sprites -----------------------------------------
def centered_square(ch, size=8):
    rows = []
    start = (16 - size) // 2
    for y in range(16):
        if start <= y < start + size:
            rows.append(' ' * start + ch * size + ' ' * (16 - start - size))
        else:
            rows.append(' ' * 16)
    return rows


def flat_goomba():
    rows = [' ' * 16 for _ in range(10)] + ['D' * 16 for _ in range(6)]
    return rows


SPRITES = {
    'small_player.bmp': solid_tile('B'),
    'big_top.bmp': solid_tile('B'),
    'big_bottom.bmp': solid_tile('B'),
    'fire_top.bmp': solid_tile('F'),
    'fire_bottom.bmp': solid_tile('F'),
    'goomba.bmp': solid_tile('D'),
    'goomba_flat.bmp': flat_goomba(),
    'koopa.bmp': solid_tile('P'),
    'shell.bmp': solid_tile('T'),
    'mushroom.bmp': solid_tile('R'),
    'flower.bmp': solid_tile('F'),
    'fireball.bmp': centered_square('F', 8),
    'debris.bmp': centered_square('R', 8),
    'blank.bmp': solid_tile('S'),
    'brick.bmp': TILES[T_BRICK],
    'qblock.bmp': TILES[T_QBLOCK],
    'used.bmp': TILES[T_USED],
    'coin.bmp': solid_tile('Y'),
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

    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, COLORS)
        bmp(gb / name, rows, MONO)

    tile_sheet(ASSETS / 'tiles.png', TILES, COLORS)
    tile_sheet(gb / 'tiles.png', TILES, MONO)
    tileset_json(MAPS / 'tiles.tsj', 'brickbound_tiles',
                 '../assets/tiles.png', len(TILES), SOLID_TILES)
    tileset_json(MAPS / 'tiles_gb.tsj', 'brickbound_tiles_gb',
                 '../assets/gb/tiles.png', len(TILES), SOLID_TILES)
    tiled_map(MAPS / 'level.json', LEVEL_DATA, 'tiles.tsj', layer_name='Level')
    tiled_map(MAPS / 'level_gb.json', LEVEL_DATA, 'tiles_gb.tsj', layer_name='Level')

    # Desktop uses a script map for visuals and collision; only this target
    # compiles the generated function.
    (CONFIG / 'script_maps.maco').write_text(
        '// Generated by make_assets.py. Do not edit by hand.\n' +
        '\n'.join(script_map_calls(LEVEL_DATA, SOLID_CELLS, 'build_map')) + '\n',
        encoding='ascii')

    # Generated hardcoded block table and readable matrix comment.
    lines = [
        '// Generated by make_assets.py. Do not edit by hand.',
        '// Hardcoded level matrix (40 x 15):',
        '//',
    ]
    for row in MATRIX:
        lines.append('//   ' + row)
    lines += [
        '//',
        '// Packed block table: low 10 bits = (ty << 6) | tx,',
        '// bits 10..12 = kind (1 brick, 2 ?coin, 3 ?power).',
        'FUNCTION load_blocks() {',
    ]
    for index, (value, x, y, kind) in enumerate(BLOCK_ENTRIES):
        lines.append(f'    blocks[{index}] = {value};')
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
