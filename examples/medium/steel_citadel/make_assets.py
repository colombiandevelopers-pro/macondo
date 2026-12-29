"""Generate every original resource for Steel Citadel.

All pixel patterns, tile motifs, map layouts and tone scores are original work
written for this example.  No third-party art or audio is used.

Run:
    python examples/medium/steel_citadel/make_assets.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, render_wav, script_map_calls,
                         tiled_map, tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'assets' / 'maps'
CONFIG = HERE / 'config'


# ---------------------------------------------------------------------------
# Colour palettes (strictly within each target's hardware budget)
# ---------------------------------------------------------------------------

GB_SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (0, 0, 0),
    'H': (255, 255, 255),
    'G': (170, 170, 170),
    'S': (170, 170, 170),
    'C': (170, 170, 170),
    'O': (170, 170, 170),
    'R': (170, 170, 170),
    'Y': (170, 170, 170),
}

NGPC_SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (16, 16, 24),
    'H': (248, 248, 240),
    'G': (56, 192, 88),
    'S': (176, 184, 200),
    'C': (56, 176, 248),
    'O': (248, 136, 40),
    'R': (224, 56, 64),
    'Y': (248, 216, 72),
}

# Shared 13-colour SNES OBJ palette (the exporter allows at most 15 opaque
# colours across the complete sprite set, including the terrain sprites).
SNES_SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (16, 16, 20),
    'H': (248, 248, 240),
    'G': (64, 200, 96),
    'S': (160, 168, 184),
    'C': (64, 176, 248),
    'O': (248, 136, 40),
    'R': (224, 56, 56),
    'Y': (248, 216, 64),
    'D': (72, 72, 84),
    'B': (28, 44, 104),
    'b': (88, 160, 232),
    'g': (32, 104, 56),
    'W': (184, 248, 200),
}

GB_TILE_COLORS = {
    'K': (0, 0, 0),
    'D': (85, 85, 85),
    'L': (170, 170, 170),
    'H': (255, 255, 255),
}

# NES: four 3-colour sprite palettes (plus transparency): K/H + one of
# yellow, silver, cyan or red.  Orange maps to the red palette and green to
# the cyan palette so every sprite fits the 4-palette hardware budget.
NES_SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (16, 16, 16),
    'H': (248, 248, 248),
    'Y': (248, 216, 72),
    'S': (168, 176, 192),
    'C': (72, 176, 248),
    'O': (224, 56, 56),
    'R': (224, 56, 56),
    'G': (72, 176, 248),
}

# NES background tiles: four 3-colour palettes sharing the black background
# tile: brick, steel/panel/labels, water/ice and forest.
NES_TILE_COLORS = {
    'K': (16, 16, 16),
    'R': (216, 40, 40),
    'O': (248, 144, 56),
    'S': (152, 160, 168),
    'H': (248, 248, 248),
    'B': (32, 72, 200),
    'b': (96, 176, 248),
    'g': (16, 120, 48),
    'G': (112, 216, 112),
}

PLATFORM_SPRITE_COLORS = {
    'gb': GB_SPRITE_COLORS,
    'ngpc': NGPC_SPRITE_COLORS,
    'snes': SNES_SPRITE_COLORS,
    'nes': NES_SPRITE_COLORS,
}


def assert_pattern(rows, name):
    assert len(rows) == 16, f'{name}: {len(rows)} rows'
    for row in rows:
        assert len(row) == 16, f'{name}: row length {len(row)}: {row!r}'


# ---------------------------------------------------------------------------
# Original 16x16 vehicle, emblem and power-up patterns.
# Shapes are drawn as masks and automatically outlined in K (dark) with an
# optional H (highlight) and solid body colour.  Every 8x8 quadrant therefore
# uses at most three opaque colours: K, H and the body colour.
# ---------------------------------------------------------------------------

def outline_pattern(inside, body='*', highlight=None, marks=None):
    grid = [[' '] * 16 for _ in range(16)]

    def contains(x, y):
        return 0 <= x < 16 and 0 <= y < 16 and inside(x, y)

    for y in range(16):
        for x in range(16):
            if not contains(x, y):
                continue
            edge = (not contains(x - 1, y) or not contains(x + 1, y) or
                    not contains(x, y - 1) or not contains(x, y + 1))
            if edge:
                grid[y][x] = 'K'
            elif highlight is not None and highlight(x, y):
                grid[y][x] = 'H'
            else:
                grid[y][x] = body
    if marks is not None:
        marks(grid)
    rows = [''.join(row) for row in grid]
    assert_pattern(rows, 'outlined pattern')
    return rows


def tank_pattern(kind):
    if kind == 'player':
        treads = lambda x, y: (1 <= x <= 3 or 12 <= x <= 14) and 6 <= y <= 14
        hull = lambda x, y: 4 <= x <= 11 and 6 <= y <= 13
        turret = lambda x, y: ((x - 7.5) ** 2 / 10.0 +
                                (y - 6.5) ** 2 / 7.0) <= 1.0 and 4 <= y <= 9
        barrel = lambda x, y: 6 <= x <= 9 and 0 <= y <= 5

        def inside(x, y):
            return treads(x, y) or hull(x, y) or turret(x, y) or barrel(x, y)

        def highlight(x, y):
            return ((6 <= x <= 8 and 5 <= y <= 6) or
                    (x == 7 and 1 <= y <= 4) or
                    (4 <= x <= 5 and y == 7))

        def marks(g):
            for y in (8, 11, 14):
                for x in (1, 2, 12, 13):
                    g[y][x] = 'K'
            for y in range(6, 14):
                g[y][4] = 'K'
                g[y][11] = 'K'

    elif kind == 'basic':
        treads = lambda x, y: (2 <= x <= 3 or 12 <= x <= 13) and 6 <= y <= 13
        hull = lambda x, y: 4 <= x <= 11 and 6 <= y <= 12
        turret = lambda x, y: 5 <= x <= 10 and 4 <= y <= 8
        barrel = lambda x, y: 6 <= x <= 9 and 2 <= y <= 5

        def inside(x, y):
            return treads(x, y) or hull(x, y) or turret(x, y) or barrel(x, y)

        def highlight(x, y):
            return ((6 <= x <= 8 and 4 <= y <= 5) or
                    (x == 7 and 3 <= y <= 4) or
                    (4 <= x <= 5 and y == 7))

        def marks(g):
            for y in (8, 11):
                for x in (2, 3, 12, 13):
                    g[y][x] = 'K'
            for y in range(6, 13):
                g[y][4] = 'K'
                g[y][11] = 'K'

    elif kind == 'fast':
        treads = lambda x, y: (2 <= x <= 4 or 11 <= x <= 13) and 7 <= y <= 14
        hull = lambda x, y: ((5 <= x <= 10 and 7 <= y <= 13) or
                             (x in (4, 11) and 8 <= y <= 12))
        turret = lambda x, y: 6 <= x <= 9 and 4 <= y <= 8
        barrel = lambda x, y: 6 <= x <= 9 and 1 <= y <= 4
        fins = lambda x, y: x in (1, 14) and 8 <= y <= 11

        def inside(x, y):
            return (treads(x, y) or hull(x, y) or turret(x, y) or
                    barrel(x, y) or fins(x, y))

        def highlight(x, y):
            return ((6 <= x <= 8 and 5 <= y <= 6) or
                    (x == 7 and 2 <= y <= 3) or
                    (5 <= x <= 6 and y == 8))

        def marks(g):
            for y in (9, 12):
                for x in (2, 3, 4, 11, 12, 13):
                    g[y][x] = 'K'
            for y in range(7, 14):
                g[y][4] = 'K'
                g[y][11] = 'K'
            g[8][1] = 'K'
            g[9][1] = 'K'
            g[8][14] = 'K'
            g[9][14] = 'K'

    elif kind == 'power':
        treads = lambda x, y: (0 <= x <= 2 or 13 <= x <= 15) and 5 <= y <= 14
        hull = lambda x, y: 3 <= x <= 12 and 5 <= y <= 13
        turret = lambda x, y: 4 <= x <= 11 and 3 <= y <= 9
        barrel = lambda x, y: 6 <= x <= 9 and 0 <= y <= 4

        def inside(x, y):
            return treads(x, y) or hull(x, y) or turret(x, y) or barrel(x, y)

        def highlight(x, y):
            return ((5 <= x <= 9 and 4 <= y <= 5) or
                    (x == 7 and 1 <= y <= 3) or
                    (4 <= x <= 5 and 7 <= y <= 8))

        def marks(g):
            for y in (7, 10, 13):
                for x in (0, 1, 2, 13, 14, 15):
                    g[y][x] = 'K'
            for y in range(5, 14):
                g[y][3] = 'K'
                g[y][12] = 'K'

    else:  # armoured heavy tank
        treads = lambda x, y: (0 <= x <= 3 or 12 <= x <= 15) and 4 <= y <= 14
        hull = lambda x, y: 4 <= x <= 11 and 3 <= y <= 14
        turret = lambda x, y: 4 <= x <= 11 and 1 <= y <= 8
        barrel = lambda x, y: 5 <= x <= 10 and 0 <= y <= 3

        def inside(x, y):
            return treads(x, y) or hull(x, y) or turret(x, y) or barrel(x, y)

        def highlight(x, y):
            return ((5 <= x <= 7 and 2 <= y <= 4) or
                    (x == 7 and y == 1) or
                    (4 <= x <= 5 and 6 <= y <= 7) or
                    (5 <= x <= 8 and 10 <= y <= 11))

        def marks(g):
            for y in (6, 9, 12):
                for x in (0, 1, 2, 3, 12, 13, 14, 15):
                    g[y][x] = 'K'
            for y in range(4, 15):
                g[y][4] = 'K'
                g[y][11] = 'K'
            for x in range(4, 12):
                g[8][x] = 'K'

    return outline_pattern(inside, highlight=highlight, marks=marks)


def rotate_cw(rows):
    return [''.join(rows[15 - x][y] for x in range(16)) for y in range(16)]


def rotate_ccw(rows):
    return [''.join(rows[x][15 - y] for x in range(16)) for y in range(16)]


def tank_directions(body, kind):
    up = [row.replace('*', body) for row in tank_pattern(kind)]
    down = list(reversed(up))
    left = rotate_ccw(up)
    right = rotate_cw(up)
    for rows in (up, down, left, right):
        assert_pattern(rows, f'tank_{kind}_{body}')
    # Order matches DIR_UP, DIR_DOWN, DIR_LEFT, DIR_RIGHT in the script.
    return [up, down, left, right]


BULLET_PATTERN = [
    "................",
    "................",
    "................",
    "................",
    "......KKKK......",
    "......KHHK......",
    ".....KK**KK.....",
    ".....KH**HK.....",
    ".....KH**HK.....",
    ".....KK**KK.....",
    "......KHHK......",
    "......KKKK......",
    "................",
    "................",
    "................",
    "................",
]


def eagle_pattern():
    def inside_full(x, y):
        u = x if x <= 7 else 15 - x
        head = (y == 1 and u == 7) or (y in (2, 3) and u >= 6)
        wing = ((y == 2 and 3 <= u <= 5) or
                (y == 3 and 1 <= u <= 5) or
                (y == 4 and 0 <= u <= 5) or
                (y == 5 and 0 <= u <= 4) or
                (y == 6 and 1 <= u <= 3) or
                (y == 7 and 2 <= u <= 3))
        body = (4 <= y <= 10 and u >= 6) or (y in (11, 12) and u >= 5)
        tail = (y in (13, 14) and u >= 4)
        return head or wing or body or tail

    def highlight(x, y):
        u = x if x <= 7 else 15 - x
        return ((y == 3 and u in (1, 2)) or
                (y == 4 and u in (0, 1)) or
                (y == 2 and u == 6) or
                (y in (6, 7) and u == 6) or
                (y == 13 and u == 6))

    def marks(g):
        # Eye, feather notches and a small chest plate.
        g[2][7] = 'K'
        g[2][8] = 'K'
        for x, y in ((2, 5), (3, 5), (4, 5), (11, 5), (12, 5), (13, 5),
                     (3, 6), (4, 6), (11, 6), (12, 6),
                     (6, 8), (9, 8), (6, 9), (9, 9),
                     (5, 11), (10, 11), (5, 12), (10, 12),
                     (7, 13), (8, 13)):
            if g[y][x] != ' ':
                g[y][x] = 'K'

    return outline_pattern(inside_full, body='S', highlight=highlight,
                           marks=marks)


# ---------------------------------------------------------------------------
# Power-up icons
# ---------------------------------------------------------------------------

def draw_icon(inside, highlight=None, extra=None):
    grid = [[' '] * 16 for _ in range(16)]

    def contains(x, y):
        return 0 <= x < 16 and 0 <= y < 16 and inside(x, y)

    for y in range(16):
        for x in range(16):
            if not contains(x, y):
                continue
            edge = (not contains(x - 1, y) or not contains(x + 1, y) or
                    not contains(x, y - 1) or not contains(x, y + 1))
            if edge:
                grid[y][x] = 'K'
            elif highlight is not None and highlight(x, y):
                grid[y][x] = 'H'
            else:
                grid[y][x] = '*'
    if extra is not None:
        extra(grid)
    rows = [''.join(row) for row in grid]
    assert_pattern(rows, 'icon')
    return rows


def star_inside(x, y):
    cx, cy = 7.5, 8.2
    dx, dy = x - cx, y - cy
    radius = math.hypot(dx, dy)
    if radius > 7.2:
        return False
    angle = math.atan2(dy, dx) + math.pi / 2.0
    sector = (angle % (2.0 * math.pi / 5.0)) - math.pi / 5.0
    limit = 3.05 + (7.2 - 3.05) * max(0.0, math.cos(sector * 2.5))
    return radius <= limit


def star_highlight(x, y):
    return y < 8 and x < 9


def grenade_inside(x, y):
    cx, cy = x - 7.5, y - 9.5
    body = cx * cx + cy * cy <= 5.4 * 5.4
    neck = 6 <= x <= 9 and 3 <= y <= 5
    lever = 9 <= x <= 12 and 2 <= y <= 3
    cap = 7 <= x <= 8 and 1 <= y <= 2
    return body or neck or lever or cap


def grenade_highlight(x, y):
    return x <= 6 and 6 <= y <= 9


def clock_inside(x, y):
    cx, cy = x - 7.5, y - 8.0
    face = cx * cx + cy * cy <= 6.2 * 6.2
    button = 7 <= x <= 8 and 1 <= y <= 1
    bell_left = 4 <= x <= 5 and 1 <= y <= 2
    bell_right = 10 <= x <= 11 and 1 <= y <= 2
    return face or button or bell_left or bell_right


def clock_highlight(x, y):
    cx, cy = x - 7.5, y - 8.0
    return cx * cx + cy * cy <= 4.7 * 4.7 and x <= 7 and y <= 8


def clock_hands(grid):
    for y in range(5, 9):
        grid[y][7] = 'K'
        grid[y][8] = 'K'
    for x in range(8, 12):
        grid[8][x] = 'K'
        grid[7][x] = 'K'


def shovel_inside(x, y):
    grip = y == 1 and 4 <= x <= 11
    shaft = 7 <= x <= 8 and 2 <= y <= 9
    blade = (9 <= y <= 11 and 5 <= x <= 10) or (12 <= y <= 13 and 6 <= x <= 9)
    return grip or shaft or blade


def shovel_highlight(x, y):
    return (y == 1 and x <= 7) or (x == 7 and 2 <= y <= 9) or (y == 9 and x <= 7)


def shield_inside(x, y):
    if y < 1 or y > 14:
        return False
    if y <= 8:
        half = 6.5
    else:
        half = max(0.0, 6.5 * (14.0 - y) / 6.0 + 0.5)
    return abs(x - 7.5) <= half


def shield_highlight(x, y):
    return x <= 7 and y <= 9


def shield_mark(grid):
    # Classic diagonal band across the face of the shield.
    for y in range(3, 12):
        for x in range(4, 13):
            if y - x == -3 and grid[y][x] != 'K':
                grid[y][x] = 'H'
            elif y - x == -2 and grid[y][x] != 'K':
                grid[y][x] = 'H'


def tank_icon_inside(x, y):
    treads = (2 <= x <= 3 or 12 <= x <= 13) and 6 <= y <= 13
    hull = 4 <= x <= 11 and 5 <= y <= 12
    turret = 5 <= x <= 10 and 3 <= y <= 7
    barrel = 6 <= x <= 9 and 1 <= y <= 3
    return treads or hull or turret or barrel


def tank_icon_highlight(x, y):
    return (6 <= x <= 8 and 3 <= y <= 4) or (4 <= x <= 5 and y == 6)


def tank_icon_marks(grid):
    for y in (9, 12):
        for x in (2, 3, 12, 13):
            grid[y][x] = 'K'
    for y in range(5, 13):
        grid[y][4] = 'K'
        grid[y][11] = 'K'


POWERUP_PATTERNS = {
    'pu_star': (draw_icon(star_inside, star_highlight), 'Y'),
    'pu_grenade': (draw_icon(grenade_inside, grenade_highlight), 'O'),
    'pu_clock': (draw_icon(clock_inside, clock_highlight, clock_hands), 'C'),
    'pu_shovel': (draw_icon(shovel_inside, shovel_highlight), 'S'),
    'pu_shield': (draw_icon(shield_inside, shield_highlight, shield_mark), 'G'),
    'pu_life': (draw_icon(tank_icon_inside, tank_icon_highlight,
                          tank_icon_marks), 'R'),
}


# ---------------------------------------------------------------------------
# Terrain motifs (role characters: k=shadow, m=main, l=highlight, .=floor)
# ---------------------------------------------------------------------------

def brick_motif():
    rows = []
    for y in range(16):
        course = y // 4
        local_y = y % 4
        offset = 4 if course % 2 else 0
        line = ''
        for x in range(16):
            if local_y == 3:
                line += 'k'
            elif (x + offset) % 8 == 0:
                line += 'k'
            elif local_y == 0:
                line += 'l'
            else:
                line += 'm'
        rows.append(line)
    return rows


def steel_motif():
    rows = []
    for y in range(16):
        line = ''
        for x in range(16):
            lx, ly = x % 8, y % 8
            if lx == 0 or ly == 0:
                line += 'k'
            elif lx == 1 or ly == 1:
                line += 'l'
            elif lx == 7 or ly == 7:
                line += 'm'
            elif 3 <= lx <= 4 and 3 <= ly <= 4:
                line += 'l'
            else:
                line += 'm'
        rows.append(line)
    return rows


def water_motif():
    rows = []
    for y in range(16):
        line = ''
        for x in range(16):
            value = math.sin(2.0 * math.pi * (x / 16.0 + y / 8.0))
            value += 0.6 * math.sin(2.0 * math.pi * (x / 8.0 - y / 16.0))
            if value > 0.55:
                line += 'l'
            elif value < -0.65:
                line += 'k'
            else:
                line += 'm'
        rows.append(line)
    return rows


def forest_motif():
    clusters = ((4.0, 4.0, 4.2), (11.5, 5.0, 4.0),
                (5.5, 11.5, 4.1), (12.0, 12.0, 4.3),
                (8.0, 8.0, 3.0))
    rows = []
    for y in range(16):
        line = ''
        for x in range(16):
            best = None
            for cx, cy, radius in clusters:
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy)
                if d <= radius:
                    best = (d / radius, x + 0.5 - cx, y + 0.5 - cy)
                    break
            if best is None:
                line += 'k'
            else:
                _, dx, dy = best
                if dx <= -0.5 and dy <= -0.5:
                    line += 'l'
                else:
                    line += 'm'
        rows.append(line)
    return rows


def ice_motif():
    rows = []
    for y in range(16):
        line = ''
        for x in range(16):
            diagonal = (x + 2 + y) % 16
            if diagonal in (3, 4):
                line += 'l'
            elif diagonal in (11, 12):
                line += 'k'
            elif (x * 3 + y * 5) % 29 == 0:
                line += 'l'
            else:
                line += 'm'
        rows.append(line)
    return rows


TERRAIN_MOTIFS = {
    'floor': ['.' * 16 for _ in range(16)],
    'brick': brick_motif(),
    'steel': steel_motif(),
    'water': water_motif(),
    'forest': forest_motif(),
    'ice': ice_motif(),
}

for _terrain_name, _terrain_rows in TERRAIN_MOTIFS.items():
    assert_pattern(_terrain_rows, f'terrain_{_terrain_name}')

TERRAIN_ORDER = ['floor', 'brick', 'steel', 'water', 'forest', 'ice']
TERRAIN_NAMES_BMP = ['floor', 'brick', 'steel', 'water', 'forest', 'ice']

# 5x7 compact glyphs for the static SNES side-panel labels.
LABEL_GLYPHS = {
    'S': ["11111", "10000", "10000", "11111", "00001", "00001", "11111"],
    'T': ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    'C': ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    'H': ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    'I': ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    'L': ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    'V': ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    'E': ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    'N': ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
}
LABEL_WORDS = ["ST", "SC", "HI", "LV", "EN", "TI"]

# Compact 8x8 layouts used by the 8-bit Game Boy / NGPC builds (one array
# cell per grid cell, as required by their 64-cell array budget).
LEVEL_ROWS_8 = {
    1: [
        [0,0,0,0,0,0,0,0],
        [0,1,1,0,0,1,1,0],
        [0,1,1,0,0,1,1,0],
        [0,0,0,2,2,0,0,0],
        [0,4,0,0,0,0,4,0],
        [0,1,1,0,0,1,1,0],
        [0,0,1,1,1,1,0,0],
        [0,0,1,6,6,1,0,0],
    ],
    2: [
        [0,0,0,0,0,0,0,0],
        [0,2,0,1,1,0,2,0],
        [0,0,0,1,1,0,0,0],
        [0,3,3,0,0,3,3,0],
        [0,1,0,5,5,0,1,0],
        [0,4,0,0,0,0,4,0],
        [0,0,1,1,1,1,0,0],
        [0,0,1,6,6,1,0,0],
    ],
}

# NES-sized 13x13 layouts (208x208 pixels at 16 px per cell) used by the
# SNES, NES and desktop builds.  They keep row 0 and the outer columns clear for
# the five spawn lanes and the sixteen power-up positions, and use a single
# eagle cell at row 12, column 6 surrounded by five bricks.  Each layout has
# at most 20 destructible brick/steel cells so SNES overlays fit the entity
# budget (12 gameplay + 20 terrain overlays = 32).
LEVEL_ROWS_13 = {
    1: [
        [0,0,0,0,0,0,0,0,0,0,0,0,0],
        [0,1,1,0,0,4,4,4,0,0,1,1,0],
        [0,1,1,0,0,0,0,0,0,0,1,1,0],
        [0,0,0,0,2,0,0,0,2,0,0,0,0],
        [0,0,3,3,0,0,5,0,0,3,3,0,0],
        [0,0,3,3,0,0,5,0,0,3,3,0,0],
        [0,1,0,0,0,4,4,4,0,0,0,1,0],
        [0,0,0,0,0,0,0,0,0,0,0,0,0],
        [0,0,0,5,0,0,0,0,0,5,0,0,0],
        [0,0,1,0,0,0,0,0,0,0,1,0,0],
        [0,0,0,0,0,0,0,0,0,0,0,0,0],
        [0,0,0,4,4,1,1,1,0,0,0,0,0],
        [0,0,0,0,0,1,6,1,0,0,0,0,0],
    ],
    2: [
        [0,0,0,0,0,0,0,0,0,0,0,0,0],
        [0,1,0,0,0,0,0,0,0,0,0,1,0],
        [0,1,0,5,5,0,4,0,5,5,0,1,0],
        [0,0,0,5,5,0,4,0,5,5,0,0,0],
        [0,3,3,0,0,0,0,0,0,0,3,3,0],
        [0,3,3,0,2,0,0,0,2,0,3,3,0],
        [0,0,0,0,0,4,4,4,0,0,0,0,0],
        [0,1,1,0,0,0,0,0,0,0,1,1,0],
        [0,0,0,0,5,0,0,0,5,0,0,0,0],
        [0,1,0,0,0,0,0,0,0,0,0,1,0],
        [0,0,0,0,0,0,0,0,0,0,0,0,0],
        [0,0,0,0,0,1,1,1,0,0,0,0,0],
        [0,0,0,0,0,1,6,1,0,0,0,0,0],
    ],
}

for _level, _rows in LEVEL_ROWS_13.items():
    assert len(_rows) == 13 and all(len(row) == 13 for row in _rows)
    assert all(cell == 0 for cell in _rows[0])
    assert all(row[0] == 0 and row[12] == 0 for row in _rows)
    assert _rows[12][6] == 6
    _bricks = [(11, 5), (11, 6), (11, 7), (12, 5), (12, 7)]
    assert all(_rows[r][c] == 1 for r, c in _bricks)
    _destructible = sum(1 for row in _rows for cell in row if cell in (1, 2))
    assert _destructible <= 20, (_level, _destructible)


def panel_tile():
    """Static SNES HUD panel background (tile 7)."""
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y == 0 or x == 0:
                row += 'D'
            elif (x == 15 and y < 13) or (y == 15 and x > 2):
                row += 'D'
            else:
                row += 'B'
        rows.append(row)
    return rows


def label_tile(text):
    grid = [['B'] * 16 for _ in range(16)]
    for x in range(16):
        if x == 0:
            grid[0][x] = 'D'
    for index, ch in enumerate(text):
        glyph = LABEL_GLYPHS[ch]
        x0 = 2 + index * 7
        for gy, line in enumerate(glyph):
            for gx, bit in enumerate(line):
                if bit == '1':
                    grid[gy + 3][x0 + gx] = 'H'
    return [''.join(row) for row in grid]


def snes_tiled_map(path, data, tsj_name):
    """SNES-only map with the unscaled 1:1 tile renderer property."""
    assert len(data) == 40 * 15
    doc = {
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10',
        'orientation': 'orthogonal', 'renderorder': 'right-down',
        'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False,
        'properties': [
            {'name': 'snes_unscaled', 'type': 'bool', 'value': True},
        ],
        'tilesets': [{'firstgid': 1, 'source': tsj_name}],
        'layers': [{
            'type': 'tilelayer', 'name': 'Field', 'width': 40,
            'height': 15, 'x': 0, 'y': 0, 'opacity': 1, 'visible': True,
            'data': data,
        }],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')


def snes_level_map(level):
    data = blank_map(40, 15, 1)  # tile 1 = floor
    # 13x13 NES-sized playfield occupies map columns/rows 0..12 (208x208 px).
    # Static HUD panel: map columns 13..15 (48 px wide, screen x 208..255).
    for y in range(14):
        for x in range(13, 16):
            data[y * 40 + x] = 7  # tile 7 = panel background
    for index in range(6):
        # Labels ST/SC/HI/LV/EN/TI on even rows; values are drawn beneath.
        data[(index * 2) * 40 + 13] = 8 + index
    for r in range(13):
        for c in range(13):
            terrain = LEVEL_ROWS_13[level][r][c]
            if 1 <= terrain <= 5:
                data[r * 40 + c] = terrain + 1
    return data


TILE_ROLE_MAP = {
    'gb': {
        'floor': {'.': '.', 'k': 'K', 'm': 'D', 'l': 'L'},
        'brick': {'k': 'K', 'm': 'D', 'l': 'H', '.': 'K'},
        'steel': {'k': 'K', 'm': 'L', 'l': 'H', '.': 'K'},
        'water': {'k': 'K', 'm': 'D', 'l': 'L', '.': 'K'},
        'forest': {'k': 'K', 'm': 'D', 'l': 'L', '.': 'K'},
        'ice': {'k': 'D', 'm': 'L', 'l': 'H', '.': 'H'},
    },
    'nes': {
        'floor': {'.': 'K', 'k': 'K', 'm': 'K', 'l': 'K'},
        'brick': {'k': 'K', 'm': 'R', 'l': 'O', '.': 'K'},
        'steel': {'k': 'K', 'm': 'S', 'l': 'H', '.': 'K'},
        'water': {'k': 'K', 'm': 'B', 'l': 'b', '.': 'K'},
        'forest': {'k': 'K', 'm': 'g', 'l': 'G', '.': 'K'},
        'ice': {'k': 'K', 'm': 'B', 'l': 'b', '.': 'K'},
    },
    'snes': {
        'floor': {'.': 'K', 'k': 'K', 'm': 'K', 'l': 'K'},
        'brick': {'k': 'K', 'm': 'R', 'l': 'O', '.': 'K'},
        'steel': {'k': 'K', 'm': 'S', 'l': 'H', '.': 'K'},
        'water': {'k': 'B', 'm': 'b', 'l': 'W', '.': 'B'},
        'forest': {'k': 'g', 'm': 'G', 'l': 'W', '.': 'g'},
        'ice': {'k': 'B', 'm': 'b', 'l': 'H', '.': 'H'},
    },
}

SNES_TERRAIN_SPRITE_MAP = {
    'floor': {'.': 'K', 'k': 'K', 'm': 'K', 'l': 'K'},
    'brick': {'k': 'K', 'm': 'R', 'l': 'O', '.': ' '},
    'steel': {'k': 'K', 'm': 'S', 'l': 'H', '.': ' '},
    'water': {'k': 'B', 'm': 'b', 'l': 'W', '.': ' '},
    'forest': {'k': 'g', 'm': 'G', 'l': 'W', '.': ' '},
    'ice': {'k': 'B', 'm': 'b', 'l': 'H', '.': ' '},
}

NGPC_TILE_PALETTES = {
    'floor': ((8, 8, 16), (8, 8, 16), (8, 8, 16)),
    'brick': ((36, 12, 12), (200, 64, 40), (248, 160, 72)),
    'steel': ((32, 36, 56), (168, 176, 192), (248, 248, 248)),
    'water': ((16, 40, 120), (48, 120, 224), (176, 232, 255)),
    'forest': ((16, 64, 32), (48, 152, 64), (160, 232, 120)),
    'ice': ((24, 72, 136), (144, 208, 240), (248, 252, 255)),
}


def make_tile_sheet(platform):
    patterns = []
    colors = {}
    if platform == 'gb':
        for name in TERRAIN_ORDER:
            motif = TERRAIN_MOTIFS[name]
            mapping = TILE_ROLE_MAP['gb'][name]
            patterns.append([''.join(mapping[ch] for ch in row)
                             for row in motif])
        colors = dict(GB_TILE_COLORS)
        colors[' '] = MAGENTA
    elif platform == 'snes':
        for name in TERRAIN_ORDER:
            motif = TERRAIN_MOTIFS[name]
            mapping = TILE_ROLE_MAP['snes'][name]
            patterns.append([''.join(mapping[ch] for ch in row)
                             for row in motif])
        # Static HUD panel background (tile 7) and six 2-letter label tiles.
        patterns.append(panel_tile())
        for word in LABEL_WORDS:
            patterns.append(label_tile(word))
        colors = SNES_SPRITE_COLORS
    elif platform == 'nes':
        for name in TERRAIN_ORDER:
            motif = TERRAIN_MOTIFS[name]
            mapping = TILE_ROLE_MAP['nes'][name]
            patterns.append([''.join(mapping[ch] for ch in row)
                             for row in motif])

        def nes_panel(rows):
            # Transparent panel fill becomes the NES shared sky colour, which
            # is also the background of the font tiles drawn over the panel.
            remap = {'B': ' ', 'D': 'K', 'H': 'H'}
            return [''.join(remap.get(ch, ch) for ch in row) for row in rows]

        patterns.append(nes_panel(panel_tile()))
        for word in LABEL_WORDS:
            patterns.append(nes_panel(label_tile(word)))
        colors = dict(NES_TILE_COLORS)
        colors[' '] = MAGENTA
    elif platform in ('sms', 'gg'):
        # SMS/GG share the 16-colour SNES palette but have a 256-tile pattern
        # table budget; only the six terrain metatiles are needed because the
        # compact board is painted with map_set and the HUD uses text.
        for name in TERRAIN_ORDER:
            motif = TERRAIN_MOTIFS[name]
            mapping = TILE_ROLE_MAP['snes'][name]
            patterns.append([''.join(mapping[ch] for ch in row)
                             for row in motif])
        colors = dict(SNES_SPRITE_COLORS)
        colors[' '] = MAGENTA
    else:
        # Each NGPC tile uses three opaque colours (the 8x8 quadrants repeat
        # the same motif, so every quadrant uses the same 3-colour palette).
        letters = 'abcdefghijklmnopqr'
        for index, name in enumerate(TERRAIN_ORDER):
            dark, main, light = NGPC_TILE_PALETTES[name]
            chars = letters[index * 3:index * 3 + 3]
            colors[chars[0]] = dark
            colors[chars[1]] = main
            colors[chars[2]] = light
            role = {'k': chars[0], 'm': chars[1], 'l': chars[2], '.': chars[0]}
            motif = TERRAIN_MOTIFS[name]
            patterns.append([''.join(role[ch] for ch in row)
                             for row in motif])
        colors[' '] = MAGENTA
    for name, pattern in zip(TERRAIN_ORDER, patterns):
        assert_pattern(pattern, f'{platform}_tile_{name}')
    tile_sheet(ASSETS / platform / 'tiles.png', patterns, colors)


# ---------------------------------------------------------------------------
# Map files and audio
# ---------------------------------------------------------------------------

def genesis_level_map(level):
    """Genesis static layout: the SNES 13x13 board shifted down one tile row.

    The native Genesis runtime crops 16 pixels at the top (MACO_CAM_Y = 16),
    so shifting the board and side panel down by 16 world pixels keeps the
    whole 208x208 playfield visible without changing the script coordinates.
    """
    snes = snes_level_map(level)
    data = blank_map(40, 15, 1)
    for y in range(14):
        for x in range(40):
            data[(y + 1) * 40 + x] = snes[y * 40 + x]
    return data


def build_script_maps():
    """Desktop script-map mirror of the SNES static layout (tile IDs 1..13)."""
    lines = []
    for level in (1, 2):
        lines += script_map_calls(snes_level_map(level), (),
                                  f'build_level_{level}_map')
        lines.append('')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n',
                                              encoding='ascii')


def build_maps():
    build_script_maps()
    for platform in ('gb', 'ngpc', 'snes', 'nes', 'sms', 'gg'):
        full_sheet = platform in ('snes', 'nes', 'sms', 'gg')
        tile_count = len(TERRAIN_ORDER) + (1 + len(LABEL_WORDS) if full_sheet else 0)
        # Master System and Game Gear use a six-tile terrain sheet so the
        # 256-tile BG+OBJ pattern table budget also fits their sprite set.
        tile_count = (len(TERRAIN_ORDER) if platform in ('sms', 'gg')
                      else tile_count)
        tileset_json(MAPS / f'tiles_{platform}.tsj', f'tiles_{platform}',
                     f'../{platform}/tiles.png', tile_count, solid_ids=())
        for level in (1, 2):
            if platform == 'snes':
                snes_tiled_map(MAPS / f'level_{level}_snes.json',
                               snes_level_map(level), 'tiles_snes.tsj')
            elif platform == 'nes':
                tiled_map(MAPS / f'level_{level}_nes.json',
                          snes_level_map(level), 'tiles_nes.tsj',
                          layer_name='Field')
            else:
                data = blank_map(40, 15, 1)  # gid 1 = floor/background tile
                tiled_map(MAPS / f'level_{level}_{platform}.json', data,
                          f'tiles_{platform}.tsj', layer_name='Field')
    # Genesis reuses the SNES 13-tile sheet with the board shifted down 16 px.
    tileset_json(MAPS / 'tiles_genesis.tsj', 'tiles_genesis',
                 '../snes/tiles.png', 13, solid_ids=())
    for level in (1, 2):
        tiled_map(MAPS / f'level_{level}_genesis.json',
                  genesis_level_map(level), 'tiles_genesis.tsj',
                  layer_name='Field')


MUSIC_THEME = [
    (262, 8), (330, 8), (392, 8), (523, 8), (392, 8), (330, 8), (294, 16),
    (262, 8), (330, 8), (392, 8), (440, 8), (392, 8), (330, 8), (262, 16),
    (294, 8), (349, 8), (440, 8), (523, 8), (440, 8), (349, 8), (330, 16),
    (262, 8), (330, 8), (392, 8), (330, 8), (294, 8), (262, 16), (0, 8),
]

SFX_SHOOT = [(1400, 2), (1000, 2)]
SFX_HIT = [(320, 2), (240, 2)]
SFX_EXPLODE = [(180, 3), (120, 4), (90, 5)]
SFX_POWER = [(660, 2), (880, 2), (1320, 4)]
SFX_START = [(523, 4), (659, 4), (784, 4), (1046, 6)]
SFX_CLEAR = [(523, 4), (659, 4), (784, 4), (1046, 4), (1318, 8)]
SFX_SHARED = [(1400, 2), (1000, 2), (320, 2), (880, 2), (1320, 4)]


def build_audio():
    tones(ASSETS / 'gb' / 'theme.m8t', MUSIC_THEME, 'Steel Citadel GB theme')
    tones(ASSETS / 'gb' / 'sfx.m8t', SFX_SHARED, 'Steel Citadel GB shared SFX')
    tones(ASSETS / 'ngpc' / 'theme.m8t', MUSIC_THEME, 'Steel Citadel NGPC theme')
    tones(ASSETS / 'ngpc' / 'sfx.m8t', SFX_SHARED, 'Steel Citadel NGPC shared SFX')
    tones(ASSETS / 'snes' / 'theme.m8t', MUSIC_THEME, 'Steel Citadel SNES theme')
    tones(ASSETS / 'snes' / 'shot.m8t', SFX_SHOOT, 'cannon shot')
    tones(ASSETS / 'snes' / 'hit.m8t', SFX_HIT, 'armour hit')
    tones(ASSETS / 'snes' / 'explode.m8t', SFX_EXPLODE, 'tank explosion')
    tones(ASSETS / 'snes' / 'power.m8t', SFX_POWER, 'power-up pickup')
    tones(ASSETS / 'snes' / 'start.m8t', SFX_START, 'menu confirm')
    tones(ASSETS / 'snes' / 'clear.m8t', SFX_CLEAR, 'stage clear')
    tones(ASSETS / 'nes' / 'theme.m8t', MUSIC_THEME, 'Steel Citadel NES theme')
    tones(ASSETS / 'nes' / 'sfx.m8t', SFX_SHARED, 'Steel Citadel NES shared SFX')
    for name in ('theme', 'shot', 'hit', 'explode', 'power', 'start', 'clear'):
        render_wav(ASSETS / 'snes' / f'{name}.m8t', ASSETS / f'{name}.wav')


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    for platform in ('gb', 'ngpc', 'snes', 'nes', 'sms', 'gg'):
        (ASSETS / platform).mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)

    actor_patterns = {}
    for body, prefix, kind in (('Y', 'player', 'player'),
                               ('S', 'enemy_basic', 'basic'),
                               ('C', 'enemy_fast', 'fast'),
                               ('O', 'enemy_power', 'power'),
                               ('R', 'enemy_armor', 'armor')):
        dirs = tank_directions(body, kind)
        for suffix, rows in zip(('up', 'down', 'left', 'right'), dirs):
            actor_patterns[f'{prefix}_{suffix}'] = rows

    actor_patterns['bullet_player'] = [
        row.replace('*', 'Y') for row in BULLET_PATTERN]
    actor_patterns['bullet_enemy'] = [
        row.replace('*', 'R') for row in BULLET_PATTERN]
    actor_patterns['base_eagle'] = eagle_pattern()
    for name, (rows, body) in POWERUP_PATTERNS.items():
        actor_patterns[name] = [row.replace('*', body) for row in rows]

    for name, rows in actor_patterns.items():
        assert_pattern(rows, name)

    for platform, colors in PLATFORM_SPRITE_COLORS.items():
        folder = ASSETS / platform
        for name, rows in actor_patterns.items():
            bmp(folder / f'{name}.bmp', rows, colors)
        if platform == 'snes':
            for name in TERRAIN_NAMES_BMP:
                motif = TERRAIN_MOTIFS[name]
                mapping = SNES_TERRAIN_SPRITE_MAP[name]
                rows = [''.join(mapping[ch] for ch in row) for row in motif]
                assert_pattern(rows, f'terrain_{name}')
                bmp(folder / f'terrain_{name}.bmp', rows, SNES_SPRITE_COLORS)
        make_tile_sheet(platform)
    for platform in ('sms', 'gg'):
        make_tile_sheet(platform)

    build_maps()
    build_audio()
    print(f'Generated Steel Citadel resources in {HERE}')


if __name__ == '__main__':
    main()
