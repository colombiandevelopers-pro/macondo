# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate every original resource for Sugar Cascade.

The candy shapes, board frame, maps and tone lists are original work written
for this example.  No third-party art or audio is used.

Run:
    python examples/medium/sugar_cascade/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, put, render_wav, tiled_map,
                         tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'

SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (24, 12, 24), 'F': (248, 216, 96), 'f': (168, 112, 32),
    'W': (255, 240, 200), 'P': (232, 96, 160),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (85, 85, 85), 'F': (255, 255, 255), 'f': (170, 170, 170),
    'W': (255, 255, 255), 'P': (170, 170, 170),
}
TILE_COLORS = {
    '.': (48, 12, 40), 'C': (232, 96, 160), 'H': (255, 216, 240),
    'K': (104, 24, 64), 'S': (80, 60, 96), 's': (40, 28, 52),
    'F': (232, 184, 72), 'f': (136, 96, 32), 'W': (56, 24, 56),
    'w': (40, 16, 40), 'D': (104, 64, 48), 'd': (56, 36, 28),
}
MONO_TILE_COLORS = {
    '.': (85, 85, 85), 'C': (170, 170, 170), 'H': (255, 255, 255),
    'K': (85, 85, 85), 'S': (170, 170, 170), 's': (85, 85, 85),
    'F': (255, 255, 255), 'f': (170, 170, 170), 'W': (85, 85, 85),
    'w': (85, 85, 85), 'D': (170, 170, 170), 'd': (85, 85, 85),
}

CURSOR = [
    "FFFFFFFFFFFFFFFF",
    "FKKKKKKKKKKKKKKF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FK............KF",
    "FKKKKKKKKKKKKKKF",
    "FFFFFFFFFFFFFFFF",
]


def candy(shape):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            cx, cy = x - 7.5, y - 7.5
            if shape == 0:
                inside = cx * cx + cy * cy <= 36
            elif shape == 1:
                inside = 3 <= x <= 12 and 3 <= y <= 12
            elif shape == 2:
                inside = abs(cx) + abs(cy) <= 8
            elif shape == 3:
                inside = (abs(cx) + abs(cy) < 9) and (abs(cx) < 3 or abs(cy) < 3)
            elif shape == 4:
                distance = cx * cx + cy * cy
                inside = 20 <= distance <= 42
            else:
                inside = 5 <= x <= 10 and 2 <= y <= 13
            if not inside:
                row += '.'
                continue
            edge = False
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx - 7.5, y + dy - 7.5
                if shape == 0:
                    neighbour = nx * nx + ny * ny <= 36
                elif shape == 1:
                    neighbour = 3 <= x + dx <= 12 and 3 <= y + dy <= 12
                elif shape == 2:
                    neighbour = abs(nx) + abs(ny) <= 8
                elif shape == 3:
                    neighbour = (abs(nx) + abs(ny) < 9) and (abs(nx) < 3 or abs(ny) < 3)
                elif shape == 4:
                    nd = nx * nx + ny * ny
                    neighbour = 20 <= nd <= 42
                else:
                    neighbour = 5 <= x + dx <= 10 and 2 <= y + dy <= 13
                if not neighbour:
                    edge = True
            if edge:
                row += 'K'
            elif x < 8 and y < 8:
                row += 'H'
            else:
                row += 'C'
        rows.append(row)
    return rows


def slot():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if 1 <= x <= 14 and 1 <= y <= 14:
                if x in (1, 14) or y in (1, 14):
                    row += 's'
                else:
                    row += 'S'
            else:
                row += '.'
        rows.append(row)
    return rows


def frame():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                row += 'f'
            elif x in (2, 13) or y in (2, 13):
                row += 'F'
            elif (x + y) % 7 == 0:
                row += 'F'
            else:
                row += 'W'
        rows.append(row)
    return rows


def wall():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if (x + y) % 8 == 0:
                row += 'w'
            else:
                row += 'W'
        rows.append(row)
    return rows


def floor():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y % 8 == 0:
                row += 'd'
            else:
                row += 'D'
        rows.append(row)
    return rows


CANDIES = [candy(shape) for shape in range(6)]
GB_TILES = CANDIES + [slot(), frame(), wall(), floor()]
TEXT_TILES = [slot(), frame(), wall(), floor()]
SNES_TILES = [
    # Flat slot, frame, wall and floor: each 8x8 quadrant repeats.
    ['s' if (x % 8 in (0, 7) or y % 8 in (0, 7)) else 'S' for x in range(16)] for y in range(16)
] + [
    ['F' if (x % 8 in (0, 3) or y % 8 in (0, 3)) else 'W' for x in range(16)] for y in range(16)
] + [
    ['w' if (x % 8 + y % 8) % 4 == 0 else 'W' for x in range(16)] for y in range(16)
] + [
    ['d' if y % 8 == 0 else 'D' for x in range(16)] for y in range(16)
]


def board_map(variant: int, slot_gid: int, frame_gid: int, wall_gid: int,
              floor_gid: int):
    data = blank_map()
    for y in range(15):
        for x in range(40):
            put(data, x, y, wall_gid)
    for x in range(40):
        put(data, x, 13, floor_gid)
        put(data, x, 14, floor_gid)
    # Slot grid (6x5) with an ornate frame around it.
    for y in range(5):
        for x in range(6):
            put(data, 2 + x, 2 + y, slot_gid)
    for x in range(1, 9):
        put(data, x, 1, frame_gid)
        put(data, x, 7, frame_gid)
    for y in range(1, 8):
        put(data, 1, y, frame_gid)
        put(data, 8, y, frame_gid)
    # Decorative pillars differ between the two levels.
    for y in range(2, 7):
        put(data, 10 + variant, y, frame_gid)
        put(data, 12 + variant, y, frame_gid)
    return data


# Kept short for the SNES BRR line-length limit noted in Nocturne Keep.
MUSIC = [
    (523, 8), (659, 8), (784, 8), (659, 8), (523, 8), (587, 8), (659, 16),
    (440, 8), (523, 8), (659, 8), (523, 8), (440, 8), (494, 8), (523, 16),
    (523, 8), (659, 8), (784, 8), (1047, 8), (784, 8), (659, 8), (523, 16),
]
SFX_SWAP = [(660, 2), (880, 2)]
SFX_MATCH = [(1047, 3), (1319, 3), (1568, 4)]
SFX_INVALID = [(180, 3), (140, 4)]
SFX_CLEAR = [(659, 5), (784, 5), (1047, 5), (1319, 12)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    assert len(CURSOR) == 16 and all(len(r) == 16 for r in CURSOR)
    bmp(ASSETS / 'cursor.bmp', CURSOR, SPRITE_COLORS)
    bmp(gb / 'cursor.bmp', CURSOR, MONO_SPRITE_COLORS)

    tile_sheet(ASSETS / 'sweep.png', TEXT_TILES, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_gb.png', GB_TILES, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_snes.png', SNES_TILES, TILE_COLORS)
    tileset_json(MAPS / 'sweep.tsj', 'sweep', '../assets/sweep.png', len(TEXT_TILES))
    tileset_json(MAPS / 'sweep_gb.tsj', 'sweep_gb', '../assets/sweep_gb.png', len(GB_TILES))
    tileset_json(MAPS / 'sweep_snes.tsj', 'sweep_snes', '../assets/sweep_snes.png', len(SNES_TILES))

    for index, variant in ((1, 0), (2, 1)):
        text_data = board_map(variant, 1, 2, 3, 4)
        gb_data = board_map(variant, 7, 8, 9, 10)
        tiled_map(MAPS / f'board_{index}.json', text_data, 'sweep.tsj', layer_name='Board')
        tiled_map(MAPS / f'board_{index}_gb.json', gb_data, 'sweep_gb.tsj', layer_name='Board')
        tiled_map(MAPS / f'board_{index}_snes.json', text_data, 'sweep_snes.tsj', layer_name='Board')

    tones(ASSETS / 'theme.m8t', MUSIC, 'Sugar Cascade looping theme')
    tones(ASSETS / 'swap.m8t', SFX_SWAP, 'candy swap')
    tones(ASSETS / 'match.m8t', SFX_MATCH, 'triple cleared')
    tones(ASSETS / 'invalid.m8t', SFX_INVALID, 'illegal swap')
    tones(ASSETS / 'clear.m8t', SFX_CLEAR, 'level clear')
    tones(ASSETS / 'sfx.m8t', SFX_MATCH, 'low-resource shared effect')
    for name in ('theme', 'swap', 'match', 'invalid', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    print(f'Generated Sugar Cascade resources in {HERE}')


if __name__ == '__main__':
    main()
