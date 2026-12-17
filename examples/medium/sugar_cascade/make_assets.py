"""Generate every original resource for Sugar Cascade.

Produces glossy 16x16 candy sprites (plus a richer desktop HD set), special
power-up indicators, frosted jelly overlays, 8-bit/16-bit/DMG tile sheets,
per-viewport Tiled boards, a desktop HD backdrop tilesheet and audio.

Run:
    python examples/medium/sugar_cascade/make_assets.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, put, render_wav, tiled_map,
                         tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'

# Console sprite palette.  Every 8x8 quadrant of a sprite stays within three
# opaque colours (plus transparency) so GB/GBC/NGPC and NES keep their tile and
# palette budgets.  Six shared candy palettes (K + H + body) plus the bomb and
# the pink UI palette fit exactly into GBC's eight OBJ palettes.
SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (24, 8, 28),
    'H': (255, 248, 255),
    'R': (232, 48, 80),   'r': (152, 24, 48),
    'Y': (248, 216, 72),  'y': (184, 136, 32),
    'B': (56, 152, 248),  'b': (32, 88, 176),
    'G': (72, 216, 120),  'g': (36, 136, 68),
    'V': (168, 72, 232),  'v': (104, 32, 152),
    'O': (248, 136, 48),  'o': (176, 72, 24),
    'P': (248, 160, 208),
}

MONO_SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (0, 0, 0),
    'H': (255, 255, 255),
    'R': (170, 170, 170), 'r': (85, 85, 85),
    'Y': (255, 255, 255), 'y': (85, 85, 85),
    'B': (170, 170, 170), 'b': (85, 85, 85),
    'G': (255, 255, 255), 'g': (85, 85, 85),
    'V': (170, 170, 170), 'v': (85, 85, 85),
    'O': (170, 170, 170), 'o': (85, 85, 85),
    'P': (255, 255, 255),
}

# Shared colour vocabulary for the 16x16 console tiles.  The per-tile colour
# sets are unchanged from the original resource so NES's four BG palettes and
# GBC's eight BG palettes stay within budget.
TILE_COLORS = {
    '.': (40, 12, 40),
    'H': (255, 248, 255),
    'R': (232, 48, 80),
    'P': (248, 152, 200),
    'Y': (248, 216, 88),
    'O': (240, 136, 40),
    'B': (56, 152, 248),
    'G': (72, 216, 120),
    'V': (160, 64, 224),
    'L': (216, 152, 255),
    'S': (64, 36, 72),
    's': (48, 24, 56),
    'F': (248, 216, 88),
    'f': (160, 96, 48),
    'W': (64, 28, 64),
    'w': (48, 16, 48),
    'D': (160, 96, 48),
    'd': (64, 28, 64),
}

MONO_TILE_COLORS = {
    '.': (0, 0, 0),
    'H': (255, 255, 255),
    'R': (170, 170, 170),
    'P': (255, 255, 255),
    'Y': (255, 255, 255),
    'O': (170, 170, 170),
    'B': (170, 170, 170),
    'G': (255, 255, 255),
    'V': (170, 170, 170),
    'L': (255, 255, 255),
    'S': (85, 85, 85),
    's': (0, 0, 0),
    'F': (255, 255, 255),
    'f': (170, 170, 170),
    'W': (85, 85, 85),
    'w': (0, 0, 0),
    'D': (170, 170, 170),
    'd': (85, 85, 85),
}

# Desktop-only HD palette (the console asset sheets keep their hardware-safe
# palettes).  Used by the glossy sprites, ornate frame and candy-shop backdrop.
HD_TILE_COLORS = {
    'a': (32, 10, 42),   'b': (44, 16, 54),   'c': (60, 24, 72),
    'd': (80, 36, 94),   'e': (108, 52, 120), 'f': (255, 206, 226),
    'g': (255, 146, 192), 'h': (255, 248, 252), 'i': (236, 60, 100),
    'j': (172, 28, 78),  'k': (255, 214, 72), 'l': (204, 140, 28),
    'm': (255, 166, 66), 'n': (206, 90, 26),  'o': (74, 162, 248),
    'p': (32, 84, 180),  'q': (72, 210, 126), 'r': (26, 128, 72),
    's': (166, 94, 234), 't': (102, 46, 164), 'u': (250, 238, 255),
    'v': (200, 182, 232), 'W': (178, 112, 70), 'w': (136, 80, 52),
    'x': (84, 44, 40),
}

# ZX Spectrum attribute palette: black paper plus seven bright ink colours
# (white is shared with the font), keeping the background within 8 palettes.
ZX_TILE_COLORS = {
    '.': (0, 0, 0),
    'H': (255, 255, 255), 'P': (255, 255, 255), 'L': (255, 255, 255),
    'R': (255, 0, 0), 'D': (255, 0, 0),
    'Y': (255, 255, 0), 'F': (255, 255, 0),
    'O': (0, 255, 255),
    'B': (0, 0, 255), 'w': (0, 0, 255),
    'G': (0, 255, 0),
    'V': (255, 0, 254),
    'f': (0, 0, 0), 'W': (0, 0, 0), 'd': (0, 0, 0), 'S': (0, 0, 0),
    's': (0, 0, 0),
}

# ---------------------------------------------------------------------------
# Candy sprites: shared procedural shapes with a 3-colour console reduction
# and a 5-tone glossy desktop reduction.
# ---------------------------------------------------------------------------

CANDY_BODY_CHARS = ['R', 'Y', 'B', 'G', 'V', 'O']
HD_CANDY_COLORS = [
    # outline, shadow, body, light, shine
    ((88, 12, 36), (168, 24, 56), (238, 58, 90), (255, 116, 142), (255, 246, 250)),
    ((122, 68, 12), (204, 136, 24), (250, 212, 66), (255, 240, 138), (255, 252, 230)),
    ((16, 42, 108), (30, 98, 200), (70, 160, 248), (132, 210, 255), (246, 252, 255)),
    ((14, 84, 48), (28, 154, 78), (76, 214, 122), (148, 244, 170), (246, 255, 246)),
    ((58, 18, 106), (114, 40, 178), (170, 76, 232), (216, 154, 255), (252, 244, 255)),
    ((122, 44, 10), (200, 84, 22), (248, 138, 48), (255, 192, 104), (255, 250, 232)),
]


def _inside_shape(shape: int, x: int, y: int) -> bool:
    cx, cy = x - 7.5, y - 7.5
    if shape == 0:
        # Berry heart: two rounded lobes and a softly tapering point.
        if y < 2 or y > 14:
            return False
        if y <= 7:
            d1 = math.hypot(x - 4.7, y - 5.3)
            d2 = math.hypot(x - 10.3, y - 5.3)
            return min(d1, d2) <= 3.55
        t = (y - 6.5) / 7.0
        if t > 1:
            return False
        half = 5.7 * max(0.0, 1.0 - t) ** 0.72
        return abs(cx) <= half
    if shape == 1:
        # Sunny lemon square with rounded corners.
        ax, ay = abs(cx), abs(cy)
        if max(ax, ay) > 6.2:
            return False
        if ax > 3.5 and ay > 3.5:
            return (ax - 3.5) ** 2 + (ay - 3.5) ** 2 <= 3.5 ** 2
        return True
    if shape == 2:
        # Blueberry gem diamond.
        return abs(cx) + abs(cy) <= 7.3
    if shape == 3:
        # Mint four-leaf clover.
        leaves = [
            math.hypot(x - 4.3, y - 4.3), math.hypot(x - 11.7, y - 4.3),
            math.hypot(x - 4.3, y - 11.7), math.hypot(x - 11.7, y - 11.7),
        ]
        if min(leaves) <= 3.3:
            return True
        return abs(cx) <= 2.3 and abs(cy) <= 2.3
    if shape == 4:
        # Grape frosted donut ring.
        d = math.hypot(cx, cy)
        return 2.3 <= d <= 6.6
    # Tangerine capsule drop.
    ax, ay = abs(cx), abs(cy)
    if ax > 5.2 or ay > 6.5:
        return False
    if ax > 3.0 and ay > 4.3:
        return (ax - 3.0) ** 2 + (ay - 4.3) ** 2 <= 2.7 ** 2
    return True


def candy_roles(shape: int):
    def inside(x: int, y: int) -> bool:
        if x < 0 or y < 0 or x >= 16 or y >= 16:
            return False
        return _inside_shape(shape, x, y)

    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if not inside(x, y):
                row += ' '
                continue
            edge = any(not inside(x + dx, y + dy)
                       for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
            if edge:
                row += 'o'
                continue
            cx, cy = x - 7.5, y - 7.5
            ch = 'b'
            if shape == 0:
                if (x, y) in [(4, 5), (5, 4), (6, 4), (4, 6), (5, 5)]:
                    ch = 'h'
                elif (x, y) in [(6, 9), (9, 6), (8, 11), (10, 10), (11, 7)]:
                    ch = 'd'
                elif x + y >= 19:
                    ch = 'd'
                elif x + y <= 11 and x <= 7 and y <= 7:
                    ch = 'l'
            elif shape == 1:
                if (x, y) in [(4, 4), (5, 4), (4, 5), (6, 4)]:
                    ch = 'h'
                elif (x, y) in [(6, 9), (9, 9), (10, 8), (8, 6), (11, 6), (7, 11)]:
                    ch = 'd'
                elif x + y >= 20:
                    ch = 'd'
                elif x + y <= 11:
                    ch = 'l'
            elif shape == 2:
                if (x, y) in [(5, 4), (4, 5), (5, 5), (3, 6)]:
                    ch = 'h'
                elif abs(cx) <= 0.6 or abs(cy) <= 0.6:
                    if x + y > 16:
                        ch = 'd'
                elif x + y >= 20:
                    ch = 'd'
                elif x + y <= 10 and y <= 7:
                    ch = 'l'
            elif shape == 3:
                if (x, y) in [(3, 3), (4, 3), (3, 4), (2, 5)]:
                    ch = 'h'
                elif (x, y) in [(5, 5), (6, 6), (7, 7), (8, 8), (9, 9), (10, 10)]:
                    ch = 'd'
                elif x + y >= 20:
                    ch = 'd'
                elif x + y <= 9 and x <= 7 and y <= 7:
                    ch = 'l'
            elif shape == 4:
                if (x, y) in [(5, 3), (6, 3), (4, 5), (10, 4), (11, 5),
                              (6, 12), (7, 12), (10, 11)]:
                    ch = 'h'
                elif x + y >= 20 or (x >= 9 and y >= 9):
                    ch = 'd'
                elif x + y <= 10 and x <= 7 and y <= 7:
                    ch = 'l'
            else:
                if (x, y) in [(5, 4), (6, 4), (5, 5), (4, 6)]:
                    ch = 'h'
                elif (x, y) in [(6, 9), (9, 6), (10, 9), (7, 11), (11, 8)]:
                    ch = 'd'
                elif x + y >= 20:
                    ch = 'd'
                elif x + y <= 11 and x <= 7:
                    ch = 'l'
            row += ch
        rows.append(row)
    return rows


def candy_console_sprite(shape: int):
    body = CANDY_BODY_CHARS[shape]
    role_map = {'o': 'K', 'd': 'K', 'b': body, 'l': body, 'h': 'H'}
    return [''.join(' ' if ch == ' ' else role_map[ch] for ch in row)
            for row in candy_roles(shape)]


def candy_hd_palette(shape: int):
    outline, shadow, body, light, shine = HD_CANDY_COLORS[shape]
    return {'o': outline, 'd': shadow, 'b': body, 'l': light, 'h': shine}


def bomb_roles():
    # Dark berry sugar bomb with rainbow sprinkles and a bright sugar swirl.
    sprinkles = {
        (5, 5): '1', (6, 4): '2', (9, 4): '3', (10, 5): '1',
        (4, 7): '3', (11, 7): '2', (5, 11): '1', (6, 12): '3',
        (9, 12): '2', (10, 11): '1', (7, 8): 'h', (8, 8): 'h',
        (7, 9): 'h', (8, 7): 'h',
    }
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            cx, cy = x - 7.5, y - 8.0
            d = math.hypot(cx, cy)
            if d > 6.45:
                row += ' '
                continue
            if d > 5.45:
                row += 'o'
                continue
            if (x, y) in sprinkles:
                row += sprinkles[(x, y)]
                continue
            if cx + cy > 3.2:
                row += 'd'
            elif cx + cy < -4.6:
                row += 'l'
            else:
                row += 'b'
        rows.append(row)
    return rows


def bomb_console_sprite():
    role_map = {'o': 'K', 'd': 'K', 'b': 'r', 'l': 'r', 'h': 'H',
                '1': 'H', '2': 'H', '3': 'H', '4': 'H'}
    return [''.join(' ' if ch == ' ' else role_map[ch] for ch in row)
            for row in bomb_roles()]


BOMB_HD_PALETTE = {
    'o': (48, 10, 40), 'd': (108, 24, 72), 'b': (176, 48, 112),
    'l': (224, 88, 144), 'h': (255, 248, 252),
    '1': (255, 214, 72), '2': (74, 162, 248), '3': (72, 210, 126),
    '4': (255, 150, 196),
}

# ---------------------------------------------------------------------------
# UI / effect sprites (shared rows for console + HD palettes where possible).
# ---------------------------------------------------------------------------

CURSOR = [
    "HHHHH      HHHHH",
    "HYYYY      YYYYH",
    "HYYYK      KYYYH",
    "HYYK        KYYH",
    "HYY          YYH",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "HYY          YYH",
    "HYYK        KYYH",
    "HYYYK      KYYYH",
    "HYYYY      YYYYH",
    "HHHHH      HHHHH",
]

SELECT_RING = [
    "                ",
    "  HHHHHHHHHHHH  ",
    " HPPPPPPPPPPPPH ",
    " HPP        PPH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HPP        PPH ",
    " HPPPPPPPPPPPPH ",
    "  HHHHHHHHHHHH  ",
    "                ",
]

POP_FX = [
    "       HH       ",
    "       YY       ",
    "  H    YY    H  ",
    "  YY   HH   YY  ",
    "   YY  HH  YY   ",
    "    YY HH YY    ",
    "     YYHHYY     ",
    "HHHHHHYYYYHHHHHH",
    "HHHHHHYYYYHHHHHH",
    "     YYHHYY     ",
    "    YY HH YY    ",
    "   YY  HH  YY   ",
    "  YY   HH   YY  ",
    "  H    YY    H  ",
    "       YY       ",
    "       HH       ",
]

STRIPE_H = [
    "                ",
    "                ",
    "  H          H  ",
    "  YYYYYYYYYYYY  ",
    "  HHHHHHHHHHHH  ",
    "  YYYYYYYYYYYY  ",
    "  H          H  ",
    "                ",
    "                ",
    "  H          H  ",
    "  YYYYYYYYYYYY  ",
    "  HHHHHHHHHHHH  ",
    "  YYYYYYYYYYYY  ",
    "  H          H  ",
    "                ",
    "                ",
]

def _rotate_cw(rows):
    return [''.join(rows[15 - y][x] for y in range(16)) for x in range(16)]

STRIPE_V = _rotate_cw(STRIPE_H)

WRAPPED_BADGE = [
    "HHHHHH    HHHHHH",
    "HYYYYH    HYYYYH",
    "HHYYYH    HYYYHH",
    " HYYYH    HYYYH ",
    "  HHHH    HHHH  ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "  HHHH    HHHH  ",
    " HYYYH    HYYYH ",
    "HHYYYH    HYYYHH",
    "HYYYYH    HYYYYH",
    "HHHHHH    HHHHHH",
]

JELLY_SPRITE = [
    "HHPPPPPPPPPPPPHH",
    "HPPH        HPPH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HP            PH",
    "HPPH        HPPH",
    "HHPPPPPPPPPPPPHH",
]

HD_UI_PALETTES = {
    'cursor': {'K': (118, 62, 14), 'Y': (255, 210, 64), 'H': (255, 252, 230)},
    'select': {'H': (255, 248, 253), 'P': (255, 104, 184)},
    'pop': {'H': (255, 252, 236), 'Y': (255, 208, 68)},
    'stripe_h': {'H': (255, 252, 236), 'Y': (255, 198, 62)},
    'stripe_v': {'H': (255, 252, 236), 'Y': (255, 198, 62)},
    'wrapped': {'H': (255, 250, 238), 'Y': (255, 194, 58)},
    'jelly': {'H': (255, 250, 254), 'P': (255, 136, 196)},
}

# ---------------------------------------------------------------------------
# Console tile patterns.
# ---------------------------------------------------------------------------

def empty_slot(jelly: bool = False):
    if not jelly:
        return [
            "................",
            "...SSSSSSSSSS...",
            "..SSSSSSSSSSSS..",
            ".SSSSSSSSSSSSSS.",
            ".SSS..SSSS..SSS.",
            ".SS....SS....SS.",
            ".SSS..SSSS..SSS.",
            ".SSSSSSSSSSSSSS.",
            ".SSSSSSSSSSSSSS.",
            ".SSS..SSSS..SSS.",
            ".SS....SS....SS.",
            ".SSS..SSSS..SSS.",
            ".SSSSSSSSSSSSSS.",
            "..SSSSSSSSSSSS..",
            "...SSSSSSSSSS...",
            "................",
        ]
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x == 0 or y == 0 or x == 15 or y == 15:
                row += 'H' if (x + y) % 4 == 0 else 'P'
            elif x == 1 or y == 1 or x == 14 or y == 14:
                row += 'P'
            else:
                row += 'R' if ((x // 2) + (y // 2)) % 2 == 0 else 'P'
        rows.append(row)
    return rows


def empty_slot_gb(jelly: bool = False):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            qx, qy = x % 8, y % 8
            if jelly:
                if qx in (0, 7) or qy in (0, 7):
                    row += 'H' if (qx + qy) % 4 == 0 else 'P'
                else:
                    row += 'R' if ((qx // 2) + (qy // 2)) % 2 == 0 else 'P'
            else:
                if qx in (0, 7) or qy in (0, 7):
                    row += '.'
                elif qx in (1, 6) or qy in (1, 6):
                    row += 'S'
                else:
                    row += 'S' if (qx + qy) % 2 == 0 else '.'
        rows.append(row)
    return rows


def frame_tile_color():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                row += 'F'
            elif x in (1, 14) or y in (1, 14):
                row += '.'
            else:
                row += 'F' if (((x - 2) // 2) + ((y - 2) // 2)) % 2 == 0 else 'f'
        rows.append(row)
    return rows


def frame_tile_gb():
    motif = [
        "FFFFFFFF",
        "F......F",
        "F.FFFF.F",
        "F.FffF.F",
        "F.FffF.F",
        "F.FFFF.F",
        "F......F",
        "FFFFFFFF",
    ]
    return [''.join(motif[y % 8][x % 8] for x in range(16)) for y in range(16)]


def wall_tile():
    motif = [
        "WWWWWWWW",
        "WWwWWwWW",
        "WWWwwWWW",
        "WWwwwwWW",
        "WWwwwwWW",
        "WWWwwWWW",
        "WWwWWwWW",
        "WWWWWWWW",
    ]
    return [''.join(motif[y % 8][x % 8] for x in range(16)) for y in range(16)]


def floor_tile():
    motif = [
        "dddddddd",
        "DDDdDDDD",
        "DDDdDDDD",
        "DDDdDDDD",
        "dddddddd",
        "DDDDDDDd",
        "DDDDDDDd",
        "DDDDDDDd",
    ]
    return [''.join(motif[y % 8][x % 8] for x in range(16)) for y in range(16)]


def candy_tile(shape: int, jelly: bool = False, mono: bool = False):
    if mono:
        body, accent, hi = ('R', 'H', 'H') if shape % 2 == 0 else ('S', 'R', 'H')
        if shape == 1:
            body, accent, hi = 'H', 'R', 'H'
    else:
        body, accent, hi = [
            ('R', 'P', 'H'),
            ('Y', 'O', 'H'),
            ('B', 'L', 'H'),
            ('G', 'B', 'H'),
            ('V', 'P', 'H'),
            ('O', 'Y', 'H'),
        ][shape]
    role_map = {'o': '.', 'd': accent, 'b': body, 'l': body, 'h': hi}
    roles = candy_roles(shape)
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if jelly and (x in (0, 15) or y in (0, 15)):
                row += hi if (x + y) % 4 == 0 else accent
                continue
            ch = roles[y][x]
            row += '.' if ch == ' ' else role_map[ch]
        rows.append(row)
    return rows


def bomb_tile(mono: bool = False):
    roles = bomb_roles()
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            ch = roles[y][x]
            if ch == ' ':
                row += '.'
            elif mono:
                if ch == 'o':
                    row += 'H'
                elif ch in ('h', '1', '2', '3', '4'):
                    row += 'H'
                else:
                    row += 'R'
            else:
                if ch in ('o', 'd'):
                    row += 'B'
                elif ch in ('b', 'l'):
                    row += 'G'
                else:
                    row += 'H'
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Desktop HD backdrop tiles (16 types, mapped by setup_desktop_tilemap).
# ---------------------------------------------------------------------------

_EDGE = ['a', 'l', 'k', 'h', 'k', 'l', 'a', 'f', 'g', 'f', 'a', 'l', 'k', 'l', 'a', 'a']


def _hd_slot():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                ch = 'a'
            elif (x in (1, 14) and y in (1, 14)):
                ch = 'a'
            elif x == 1 or y == 1:
                ch = 'b'
            elif x == 14 or y == 14:
                ch = 'd'
            else:
                ch = 'd' if ((x + y) % 4 == 0 or (x - y) % 4 == 0) else 'c'
            row += ch
        rows.append(row)
    return rows


def _hd_wall(light: bool):
    base = 'b' if light else 'a'
    line = 'c' if light else 'b'
    dot = 'd' if light else 'c'
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            xx, yy = x % 8, y % 8
            if (xx - yy) % 4 == 0 or (xx + yy) % 4 == 0:
                ch = line
            elif xx == 4 and yy == 4:
                ch = dot
            elif (xx == 2 and yy == 6) or (xx == 6 and yy == 2):
                ch = dot
            else:
                ch = base
            row += ch
        rows.append(row)
    return rows


def _hd_floor(light: bool):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                ch = 'x'
            elif x == 1 or y == 1:
                ch = 'W'
            elif x == 14 or y == 14:
                ch = 'x' if light else 'w'
            else:
                base = 'W' if light else 'w'
                grain = 'w' if light else 'x'
                if y % 4 == 0 or (x * 3 + y * 5) % 11 == 0:
                    ch = grain
                else:
                    ch = base
            row += ch
        rows.append(row)
    return rows


def _hd_top_edge():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            ch = _EDGE[y]
            if y == 8 and x % 4 == 2:
                ch = 'h'
            row += ch
        rows.append(row)
    return rows


def _mirror_h(rows):
    return [row[::-1] for row in rows]


def _mirror_v(rows):
    return list(reversed(rows))


def _transpose(rows):
    return [''.join(rows[y][x] for y in range(16)) for x in range(16)]


def _hd_corner_tl():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            dout = min(x, y)
            din = min(15 - x, 15 - y)
            if dout <= din:
                idx = dout
            else:
                idx = 15 - din
            ch = _EDGE[idx]
            if idx == 8 and (x + y) % 4 == 0:
                ch = 'h'
            row += ch
        rows.append(row)
    return rows


def _hd_wall_sparkle():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            xx, yy = x % 8, y % 8
            if (xx - yy) % 4 == 0 or (xx + yy) % 4 == 0:
                ch = 'c'
            elif xx == 4 and yy == 4:
                ch = 'd'
            else:
                ch = 'b'
            if (x in (7, 8) and 4 <= y <= 11) or (y in (7, 8) and 4 <= x <= 11):
                ch = 'g'
            if (x in (7, 8) and 5 <= y <= 10) or (y in (7, 8) and 5 <= x <= 10):
                ch = 'f'
            if 6 <= x <= 9 and 6 <= y <= 9:
                ch = 'h'
            if (x, y) in ((7, 3), (8, 3), (7, 12), (8, 12),
                          (3, 7), (3, 8), (12, 7), (12, 8)):
                ch = 'k'
            row += ch
        rows.append(row)
    return rows


def _hd_wall_heart():
    rows = []
    heart = [
        " ii ii ",
        "iiiiiii",
        "ihiiiii",
        "iiiiiii",
        " iiiii ",
        "  iii  ",
        "   i   ",
    ]
    for y in range(16):
        row = ''
        for x in range(16):
            xx, yy = x % 8, y % 8
            if (xx - yy) % 4 == 0 or (xx + yy) % 4 == 0:
                ch = 'b'
            elif xx == 4 and yy == 4:
                ch = 'c'
            else:
                ch = 'a'
            hx, hy = x - 4, y - 4
            if 0 <= hy < len(heart) and 0 <= hx < 7 and heart[hy][hx] != ' ':
                ch = heart[hy][hx]
            row += ch
        rows.append(row)
    return rows


def hd_tiles():
    top = _hd_top_edge()
    left = _transpose(top)
    right = _mirror_h(left)
    bottom = _mirror_v(top)
    tl = _hd_corner_tl()
    tr = _mirror_h(tl)
    bl = _mirror_v(tl)
    br = _mirror_v(tr)
    return [
        _hd_slot(),          # 1 slot
        left,                # 2 vertical pillar / generic frame
        _hd_wall(False),     # 3 wall A
        _hd_floor(True),     # 4 floor A
        tl,                  # 5 frame top-left
        top,                 # 6 frame top
        tr,                  # 7 frame top-right
        left,                # 8 frame left
        right,               # 9 frame right
        bl,                  # 10 frame bottom-left
        bottom,              # 11 frame bottom
        br,                  # 12 frame bottom-right
        _hd_wall(True),      # 13 wall B
        _hd_floor(False),    # 14 floor B
        _hd_wall_sparkle(),  # 15 wallpaper sparkle accent
        _hd_wall_heart(),    # 16 wallpaper heart accent
    ]


def make_gb_dmg_tiles():
    candies = [candy_tile(s, jelly=False, mono=True) for s in range(6)]
    jelly_candies = [candy_tile(s, jelly=True, mono=True) for s in range(6)]
    return (
        [empty_slot_gb(False)] + candies +
        [bomb_tile(True), empty_slot_gb(True)] +
        jelly_candies + [frame_tile_gb(), wall_tile(), floor_tile()]
    )


def make_8bit_color_tiles():
    candies = [candy_tile(s, jelly=False, mono=False) for s in range(6)]
    jelly_candies = [candy_tile(s, jelly=True, mono=False) for s in range(6)]
    return (
        [empty_slot(False)] + candies +
        [bomb_tile(False), empty_slot(True)] +
        jelly_candies + [frame_tile_color(), wall_tile(), floor_tile()]
    )


def _tms_fill(rows, fill='s'):
    return [row.replace('.', fill) for row in rows]


def tms_slot_tile():
    # Blue grout around a black cushion with blue pin-holes.
    return [''.join('B' if ch == '.' else 's' if ch == 'S' else ch for ch in row)
            for row in empty_slot(False)]


def tms_wall_tile():
    motif = [
        "ssssssss",
        "ssssBsss",
        "ssssssss",
        "ssBsssss",
        "ssssssss",
        "ssssBsss",
        "ssssssss",
        "ssBsssss",
    ]
    return [''.join(motif[y % 8][x % 8] for x in range(16)) for y in range(16)]


def make_tms_tiles():
    # TMS9918 has a 256-pattern budget and no transparency: keep the
    # background/frame tiles periodic and fill candy corners with the dark
    # slot colour so the whole board stays on the TMS palette.
    candies = [_tms_fill(candy_tile(s, jelly=False, mono=False)) for s in range(6)]
    jelly_candies = [_tms_fill(candy_tile(s, jelly=True, mono=False)) for s in range(6)]
    return (
        [tms_slot_tile()] + candies +
        [_tms_fill(bomb_tile(False)), empty_slot_gb(True)] +
        jelly_candies + [_tms_fill(frame_tile_gb()), tms_wall_tile(), floor_tile()]
    )


def _solid_slot(jelly=False):
    if not jelly:
        return [row.replace('.', 's') for row in empty_slot(False)]
    # White/dark frame and red/dark checker keep the 3-colour palette budget
    # while staying clearly distinct from the dark empty slot.
    return [row.replace('P', 's') for row in empty_slot(True)]


def _solid_candy(shape, jelly=False):
    body = CANDY_BODY_CHARS[shape]
    roles = candy_roles(shape)
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if jelly and (x in (0, 15) or y in (0, 15)):
                row += 'H' if (x + y) % 4 == 0 else 'S'
                continue
            ch = roles[y][x]
            if ch == ' ' or ch == 'o':
                row += 'S'
            elif ch in 'bdl':
                row += body
            else:
                row += 'H'
        rows.append(row)
    return rows


def _solid_bomb():
    roles = bomb_roles()
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            ch = roles[y][x]
            if ch == ' ' or ch == 'o':
                row += 'S'
            elif ch in 'bdl':
                row += 'B'
            else:
                row += 'H'
        rows.append(row)
    return rows


def make_overlay_tiles():
    # Opaque-background overlay sheet for colour tilemap targets (NGPC and
    # WonderSwan): avoids transparent pixels turning into the sky colour and
    # keeps each 8x8 quadrant within three opaque colours.
    candies = [_solid_candy(s, jelly=False) for s in range(6)]
    jelly_candies = [_solid_candy(s, jelly=True) for s in range(6)]
    return (
        [_solid_slot(False)] + candies +
        [_solid_bomb(), _solid_slot(True)] +
        jelly_candies + [_tms_fill(frame_tile_color()), wall_tile(), floor_tile()]
    )


def _zx_candy(shape, jelly=False):
    body = CANDY_BODY_CHARS[shape]
    roles = candy_roles(shape)
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if jelly and (x in (0, 15) or y in (0, 15)):
                row += body if (x + y) % 4 == 0 else '.'
                continue
            ch = roles[y][x]
            if ch == ' ' or ch == 'o':
                row += '.'
            else:
                row += body
        rows.append(row)
    return rows


def _zx_bomb():
    roles = bomb_roles()
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            ch = roles[y][x]
            if ch == ' ' or ch == 'o':
                row += '.'
            elif ch in 'bdl':
                row += 'H'
            else:
                row += '.'
        rows.append(row)
    return rows


def _zx_slot():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            row += 'w' if (x, y) in ((1, 1), (14, 1), (1, 14), (14, 14)) else '.'
        rows.append(row)
    return rows


def _zx_jelly_slot():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                row += 'H' if (x + y) % 2 == 0 else '.'
            elif (x % 4 == 2) and (y % 4 == 2):
                row += 'H'
            else:
                row += '.'
        rows.append(row)
    return rows


def _zx_special_candy(shape, kind):
    base = _zx_candy(shape, jelly=False)
    rows = []
    for y, row in enumerate(base):
        out = ''
        for x, ch in enumerate(row):
            if ch == '.':
                out += '.'
            elif kind == 1 and y % 4 == 2:
                out += '.'
            elif kind == 2 and x % 4 == 2:
                out += '.'
            elif kind == 3 and ((x + y) % 4 == 0 or (x - y) % 4 == 0):
                out += '.'
            else:
                out += ch
        rows.append(out)
    return rows


def make_zx_tiles():
    # ZX cell attributes allow one ink plus the shared paper colour per 8x8
    # cell. With black paper, a single silhouette ink per candy keeps six
    # distinct bright colours; jelly borders use dotted ink instead of a
    # second colour. The last 18 tiles are striped/wrapped variants in the
    # same candy ink so special candies keep their colour.
    candies = [_zx_candy(s, jelly=False) for s in range(6)]
    jelly_candies = [_zx_candy(s, jelly=True) for s in range(6)]
    specials = [_zx_special_candy(s, kind) for kind in (1, 2, 3) for s in range(6)]
    return (
        [_zx_slot()] + candies +
        [_zx_bomb(), _zx_jelly_slot()] +
        jelly_candies + [frame_tile_color(), tms_wall_tile(), floor_tile()] +
        specials
    )


TEXT_TILES = [empty_slot(False), frame_tile_color(), wall_tile(), floor_tile()]


def _opaque_snes(rows, fill_char):
    return [row.replace('.', fill_char) for row in rows]


SNES_TILES = [
    _opaque_snes(empty_slot(False), 's'),
    _opaque_snes(frame_tile_color(), 'W'),
    wall_tile(),
    floor_tile(),
]


def board_map(bx: int, by: int, bw: int, bh: int, variant: int,
              slot_gid: int, frame_gid: int, wall_gid: int, floor_gid: int):
    data = blank_map()
    for y in range(15):
        for x in range(40):
            put(data, x, y, wall_gid)
    for x in range(40):
        put(data, x, 13, floor_gid)
        put(data, x, 14, floor_gid)
    for y in range(bh):
        for x in range(bw):
            put(data, bx + x, by + y, slot_gid)
    for x in range(bx - 1, bx + bw + 1):
        if by - 1 >= 0:
            put(data, x, by - 1, frame_gid)
        if by + bh < 15:
            put(data, x, by + bh, frame_gid)
    for y in range(max(0, by - 1), min(15, by + bh + 1)):
        if bx - 1 >= 0:
            put(data, bx - 1, y, frame_gid)
        if bx + bw < 40:
            put(data, bx + bw, y, frame_gid)
    if variant == 1 and bx + bw + 2 < 16:
        for y in range(by, min(13, by + bh)):
            put(data, bx + bw + 2, y, frame_gid)
    return data


# A brighter, looping original sweetshop melody plus punchier effects.
MUSIC = [
    (523, 6), (659, 6), (784, 6), (659, 6),
    (587, 6), (698, 6), (880, 6), (698, 6),
    (523, 6), (659, 6), (784, 6), (1047, 10),
    (784, 6), (659, 6), (587, 6), (523, 10),
    (440, 6), (523, 6), (659, 6), (523, 6),
    (494, 6), (587, 6), (740, 6), (587, 6),
    (523, 6), (659, 6), (784, 6), (880, 10),
    (784, 6), (698, 6), (659, 6), (587, 6),
    (523, 6), (587, 6), (659, 6), (698, 6),
    (784, 6), (880, 6), (1047, 8), (1319, 6),
    (1047, 6), (784, 6), (659, 6), (523, 10),
]
SFX_SWAP = [(880, 2), (1175, 2)]
SFX_MATCH = [(1047, 2), (1319, 2), (1568, 3)]
SFX_INVALID = [(196, 3), (147, 4)]
SFX_CLEAR = [(523, 4), (659, 4), (784, 4), (1047, 4), (1319, 10)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)
    hd = ASSETS / 'hd'
    hd.mkdir(parents=True, exist_ok=True)
    tms = ASSETS / 'tms'
    tms.mkdir(parents=True, exist_ok=True)
    zx = ASSETS / 'zx'
    zx.mkdir(parents=True, exist_ok=True)

    def write_tms_sprite(path, rows, color):
        # TMS9918 sprites are single-colour 1bpp silhouettes.  Give every
        # pixel the intended bright colour so the exporter's dominant-colour
        # pass picks it instead of the dark anti-aliasing outline.
        mono = [''.join(' ' if ch == ' ' else 'X' for ch in row) for row in rows]
        bmp(path, mono, {'X': color})

    def write_zx_sprite(path, rows, color):
        # ZX Spectrum ULA attributes allow one ink per 8x8 cell; keep each
        # ZX sprite silhouette in a single bright pen so it keeps its colour.
        mono = [''.join(' ' if ch == ' ' else 'X' for ch in row) for row in rows]
        bmp(path, mono, {'X': color})

    # Console + GB sprites, and the richer desktop HD variants.
    ui_rows = {
        'cursor': CURSOR,
        'select': SELECT_RING,
        'pop': POP_FX,
        'stripe_h': STRIPE_H,
        'stripe_v': STRIPE_V,
        'wrapped': WRAPPED_BADGE,
        'jelly': JELLY_SPRITE,
    }
    # Exact TMS9918 palette colours keep these monochrome sprites bright and
    # distinct (yellow cursor/stripes, magenta selection/jelly, white effects).
    tms_ui_colors = {
        'cursor': (212, 193, 84),
        'select': (201, 91, 186),
        'pop': (255, 255, 255),
        'stripe_h': (212, 193, 84),
        'stripe_v': (212, 193, 84),
        'wrapped': (255, 255, 255),
        'jelly': (201, 91, 186),
    }
    tms_candy_colors = [
        (252, 85, 84), (212, 193, 84), (84, 85, 237),
        (94, 220, 120), (201, 91, 186), (255, 121, 120),
    ]
    zx_ui_colors = {
        'cursor': (255, 255, 0),
        'select': (255, 0, 254),
        'pop': (255, 255, 255),
        'stripe_h': (255, 255, 255),
        'stripe_v': (255, 255, 255),
        'wrapped': (255, 255, 255),
        'jelly': (255, 0, 254),
    }
    zx_candy_colors = [
        (255, 0, 0), (255, 255, 0), (0, 0, 255),
        (0, 255, 0), (255, 0, 254), (0, 255, 255),
    ]
    for name, rows in ui_rows.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / f'{name}.bmp', rows, SPRITE_COLORS)
        bmp(gb / f'{name}.bmp', rows, MONO_SPRITE_COLORS)
        bmp(hd / f'{name}.bmp', rows, HD_UI_PALETTES[name])
        write_tms_sprite(tms / f'{name}.bmp', rows, tms_ui_colors[name])
        if name in ('cursor', 'select'):
            # Solid ZX masks trigger the platform's inverse-video highlight:
            # the cell becomes a bright block with the candy as a black
            # silhouette, keeping its ink colour and shape under the marker.
            write_zx_sprite(zx / f'{name}.bmp', ['X' * 16] * 16, zx_ui_colors[name])
        else:
            write_zx_sprite(zx / f'{name}.bmp', rows, zx_ui_colors[name])

    for i in range(6):
        roles = candy_roles(i)
        console_rows = candy_console_sprite(i)
        assert len(roles) == 16 and all(len(r) == 16 for r in roles), i
        bmp(ASSETS / f'candy{i + 1}.bmp', console_rows, SPRITE_COLORS)
        bmp(gb / f'candy{i + 1}.bmp', console_rows, MONO_SPRITE_COLORS)
        bmp(hd / f'candy{i + 1}.bmp', roles, candy_hd_palette(i))
        write_tms_sprite(tms / f'candy{i + 1}.bmp', console_rows,
                         tms_candy_colors[i])
        write_zx_sprite(zx / f'candy{i + 1}.bmp', console_rows,
                        zx_candy_colors[i])

    bomb_console = bomb_console_sprite()
    bmp(ASSETS / 'bomb.bmp', bomb_console, SPRITE_COLORS)
    bmp(gb / 'bomb.bmp', bomb_console, MONO_SPRITE_COLORS)
    bmp(hd / 'bomb.bmp', bomb_roles(), BOMB_HD_PALETTE)
    write_tms_sprite(tms / 'bomb.bmp', bomb_console, (255, 255, 255))
    write_zx_sprite(zx / 'bomb.bmp', _zx_bomb(), (255, 255, 255))

    gb_tiles = make_gb_dmg_tiles()
    c8_tiles = make_8bit_color_tiles()
    tms_tiles = make_tms_tiles()
    overlay_tiles = make_overlay_tiles()
    zx_tiles = make_zx_tiles()
    tile_sheet(ASSETS / 'sweep.png', TEXT_TILES, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_gb.png', gb_tiles, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_8bit.png', c8_tiles, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_color.png', overlay_tiles, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_snes.png', SNES_TILES, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_tms.png', tms_tiles, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_zx.png', zx_tiles, ZX_TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_hd.png', hd_tiles(), HD_TILE_COLORS)

    tileset_json(MAPS / 'sweep.tsj', 'sweep', '../assets/sweep.png', len(TEXT_TILES))
    tileset_json(MAPS / 'sweep_gb.tsj', 'sweep_gb', '../assets/sweep_gb.png', len(gb_tiles))
    tileset_json(MAPS / 'sweep_8bit.tsj', 'sweep_8bit', '../assets/sweep_8bit.png', len(c8_tiles))
    tileset_json(MAPS / 'sweep_color.tsj', 'sweep_color', '../assets/sweep_color.png', len(overlay_tiles))
    tileset_json(MAPS / 'sweep_snes.tsj', 'sweep_snes', '../assets/sweep_snes.png', len(SNES_TILES))
    tileset_json(MAPS / 'sweep_tms.tsj', 'sweep_tms', '../assets/sweep_tms.png', len(tms_tiles))
    tileset_json(MAPS / 'sweep_zx.tsj', 'sweep_zx', '../assets/sweep_zx.png', len(zx_tiles))

    # GID 1=slot, 16=frame, 17=wall, 18=floor on the 18-tile 8-bit/DMG sheets;
    # GID 1=slot, 2=frame, 3=wall, 4=floor on the 4-tile sprite-mode sheet.
    viewports = {
        '':       (7, 4, 6, 5),   # Desktop / Genesis (320px)
        '_pce':   (5, 4, 6, 5),   # PCE / NES (256px)
        '_gba':   (4, 7, 6, 5),   # GBA (240x160, CAM_BASE=80)
    }
    overlay_viewports = {
        '_gb':    (2, 8, 6, 5, 'sweep_gb.tsj'),    # DMG GB (160x144, CAM_BASE=96)
        '_c8':    (2, 8, 6, 5, 'sweep_8bit.tsj'),  # GBC / GG (160x144, CAM_BASE=96)
        '_sms':   (5, 6, 6, 5, 'sweep_8bit.tsj'),  # SMS (256x192, CAM_BASE=48)
        '_nes':   (5, 4, 6, 5, 'sweep_8bit.tsj'),  # NES (256x240, CAM_BASE=0)
        '_ngpc':  (2, 8, 6, 5, 'sweep_color.tsj'),  # NGPC full board (160x152, CAM_BASE=88)
        '_wswan': (4, 8, 6, 5, 'sweep_color.tsj'),  # WonderSwan full board (224x144, CAM_BASE=96)
        '_tms':   (5, 8, 6, 5, 'sweep_tms.tsj'),    # Coleco/SG-1000/MSX TMS9918 (HUD rows 0-7)
        '_zx':    (5, 8, 6, 5, 'sweep_zx.tsj'),     # ZX Spectrum (256x192, CAM_BASE=48)
    }

    for index, variant in ((1, 0), (2, 1)):
        for suffix, (bx, by, bw, bh) in viewports.items():
            data = board_map(bx, by, bw, bh, variant, 1, 2, 3, 4)
            tiled_map(MAPS / f'board_{index}{suffix}.json', data, 'sweep.tsj', layer_name='Board')
        snes_data = board_map(4, 3, 6, 5, variant, 1, 2, 3, 4)
        tiled_map(MAPS / f'board_{index}_snes.json', snes_data, 'sweep_snes.tsj', layer_name='Board')
        for suffix, (bx, by, bw, bh, tsj) in overlay_viewports.items():
            data = board_map(bx, by, bw, bh, variant, 1, 16, 17, 18)
            tiled_map(MAPS / f'board_{index}{suffix}.json', data, tsj, layer_name='Board')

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
