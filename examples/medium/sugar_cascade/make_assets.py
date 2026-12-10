# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate every original resource for Sugar Cascade.

Produces colorful 16x16 candy sprites, special power-up indicators, jelly
overlays, 8-bit/16-bit/DMG tile sheets, per-viewport Tiled boards and audio.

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

# 4-palette 8-bit color vocabulary (all tiles share background '.' = (40, 12, 40)).
# Pal 0 (Warm Gold/Wood): Y (248, 216, 88), O (240, 136, 40), W (88, 44, 32), f (160, 96, 48)
# Pal 1 (Berry/Jelly):    R (232, 48, 80),  P (248, 152, 200), H (255, 248, 255)
# Pal 2 (Cool Mint/Sky):  B (56, 152, 248), G (72, 216, 120),  H (255, 248, 255)
# Pal 3 (Grape/Slate):    V (160, 64, 224), L (216, 152, 255), H (255, 248, 255)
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

# Wait: GBC allows 8 BG + 8 OBJ palettes, GB/NGPC allow 4 colors/tile,
# and SMS/GG allow 1x 16-color BG palette & 1x 16-color SPR palette.
# TILE_COLORS uses 14 non-zero colors + '.' background = 15 <= 16.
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

# Sprites: hollow golden corner cursor, selection glow ring, pop starburst,
# striped/wrapped badges, frosted jelly corner frame, and Color Bomb.
CURSOR = [
    "YYYYY      YYYYY",
    "YKKKK      KKKKY",
    "YK            KY",
    "YK            KY",
    "YK            KY",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "YK            KY",
    "YK            KY",
    "YK            KY",
    "YKKKK      KKKKY",
    "YYYYY      YYYYY",
]

SELECT_RING = [
    "                ",
    "  HHHHHHHHHHHH  ",
    " HPPPPPPPPPPPPH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HP          PH ",
    " HPPPPPPPPPPPPH ",
    "  HHHHHHHHHHHH  ",
    "                ",
]

POP_FX = [
    "       HH       ",
    "       YY       ",
    "  H    YY    H  ",
    "   Y   HH   Y   ",
    "    Y      Y    ",
    "     H    H     ",
    "  H          H  ",
    "HYYH        HYYH",
    "HYYH        HYYH",
    "  H          H  ",
    "     H    H     ",
    "    Y      Y    ",
    "   Y   HH   Y   ",
    "  H    YY    H  ",
    "       YY       ",
    "       HH       ",
]

STRIPE_H = [
    "                ",
    "                ",
    "                ",
    "  HHHHHHHHHHHH  ",
    "  YYYYYYYYYYYY  ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "  YYYYYYYYYYYY  ",
    "  HHHHHHHHHHHH  ",
    "                ",
    "                ",
    "                ",
]

STRIPE_V = [
    "                ",
    "                ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "   HY      YH   ",
    "                ",
    "                ",
]

WRAPPED_BADGE = [
    "                ",
    "  HHHH    HHHH  ",
    "  HYYH    HYYH  ",
    "  HH        HH  ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "  HH        HH  ",
    "  HYYH    HYYH  ",
    "  HHHH    HHHH  ",
    "                ",
]

JELLY_SPRITE = [
    "PPPPPPPPPPPPPPPP",
    "PH            HP",
    "P              P",
    "P              P",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "P              P",
    "P              P",
    "PH            HP",
    "PPPPPPPPPPPPPPPP",
]


def _inside_shape(shape: int, x: int, y: int) -> bool:
    cx, cy = x - 7.5, y - 7.5
    if shape == 0:
        # Strawberry Drop (rounded heart/circle)
        return cx * cx + cy * cy <= 33
    if shape == 1:
        # Lemon Cube
        return 3 <= x <= 12 and 3 <= y <= 12
    if shape == 2:
        # Blueberry Gem (diamond)
        return abs(cx) + abs(cy) <= 7.2
    if shape == 3:
        # Mint Clover (cross / four petals)
        return (abs(cx) + abs(cy) <= 8.2) and (abs(cx) <= 2.7 or abs(cy) <= 2.7)
    if shape == 4:
        # Grape Ring (donut)
        d = cx * cx + cy * cy
        return 11 <= d <= 36
    # Tangerine Oval Drop
    return 4 <= x <= 11 and 2 <= y <= 13


def candy_sprite(shape: int):
    # Each sprite uses at most 3 opaque colors (K outline, body, H highlight)
    # so 8x16 hardware strips stay <= 4 colors including transparency on GB/GBC/NGPC.
    body = ['R', 'Y', 'B', 'G', 'V', 'O'][shape]
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if not _inside_shape(shape, x, y):
                row += ' '
                continue
            edge = any(
                not _inside_shape(shape, x + dx, y + dy)
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
            )
            if edge:
                row += 'K'
            elif 4 <= x <= 6 and 4 <= y <= 6:
                row += 'H'
            else:
                row += body
        rows.append(row)
    return rows


def bomb_sprite():
    # Shares 1 GBC OBJ palette (K, r, H) across all quadrants (<= 8 total).
    sprinkle_pos = {
        (5, 5): 'H', (4, 6): 'H',
        (10, 5): 'H', (11, 6): 'H',
        (5, 10): 'H', (4, 11): 'H',
        (10, 10): 'H', (11, 11): 'H',
        (7, 4): 'H', (8, 11): 'H',
    }
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            cx, cy = x - 7.5, y - 7.5
            if cx * cx + cy * cy > 34:
                row += ' '
                continue
            if cx * cx + cy * cy > 25:
                row += 'K'
            elif (x, y) in sprinkle_pos:
                row += sprinkle_pos[(x, y)]
            else:
                row += 'r'
        rows.append(row)
    return rows


def candy_tile(shape: int, jelly: bool = False, mono: bool = False):
    # Each tile uses '.' (background zero) plus at most 3 non-zero colors.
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
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if jelly and (x in (0, 15) or y in (0, 15)):
                row += 'H' if (x + y) % 4 == 0 else (accent if not mono else 'H')
                continue
            if not _inside_shape(shape, x, y):
                row += '.'
                continue
            edge = any(
                not _inside_shape(shape, x + dx, y + dy)
                for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
            )
            if edge:
                row += '.'
            elif 4 <= x <= 6 and 4 <= y <= 6:
                row += hi
            elif x + y > 18:
                row += accent
            else:
                row += body
        rows.append(row)
    return rows


def bomb_tile(mono: bool = False):
    dots = {(5, 5): 'G', (10, 5): 'H', (5, 10): 'B', (10, 10): 'G', (8, 4): 'H'}
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            cx, cy = x - 7.5, y - 7.5
            if cx * cx + cy * cy > 34:
                row += '.'
            elif cx * cx + cy * cy > 26:
                row += 'H' if mono else 'B'
            elif (x, y) in dots:
                row += 'H' if mono else dots[(x, y)]
            else:
                row += '.' if mono else 'G' if (x + y) % 4 == 0 else '.'
        rows.append(row)
    return rows


def empty_slot(jelly: bool = False):
    # Repeating 8x8 quadrant keeps GB DMG tile usage tiny!
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            qx, qy = x % 8, y % 8
            if jelly:
                if qx in (0, 7) or qy in (0, 7):
                    row += 'H' if (qx + qy) % 2 == 0 else 'P'
                else:
                    row += 'P' if (qx + qy) % 3 == 0 else 'R'
            else:
                if qx == 0 or qy == 0:
                    row += '.'
                else:
                    row += 'S'
        rows.append(row)
    return rows


def frame_tile():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            qx, qy = x % 8, y % 8
            if qx in (0, 7) or qy in (0, 7):
                row += '.'
            elif qx in (1, 6) or qy in (1, 6):
                row += 'F'
            else:
                row += 'f' if (qx + qy) % 3 == 0 else '.'
        rows.append(row)
    return rows


def wall_tile():
    # Periodic 8x8 -> 1 unique tile!
    return [
        ''.join('w' if (x + y) % 4 == 0 else 'W' for x in range(16))
        for y in range(16)
    ]


def floor_tile():
    # Periodic 8x8 -> 1 unique tile!
    return [
        ''.join('d' if y % 4 == 0 else 'D' for x in range(16))
        for y in range(16)
    ]


def make_gb_dmg_tiles():
    # Keep DMG GB unique 8x8 BG tiles <= 60 (128 total with 65 font tiles):
    # candies use 1x 16x16 per shape (0..5) + jelly empty slot (8) + jelly overlay
    # uses symmetric corner frame so left/right halves repeat cleanly where possible.
    candies = [candy_tile(s, jelly=False, mono=True) for s in range(6)]
    jelly_candies = [candy_tile(s, jelly=True, mono=True) for s in range(6)]
    # Notice index mapping matches 8-bit color table identically:
    # 0: slot, 1..6: candy 1..6, 7: bomb, 8: jelly slot, 9..14: jelly+candy 1..6,
    # 15: frame, 16: wall, 17: floor
    return (
        [empty_slot(False)] + candies + [bomb_tile(True), empty_slot(True)] +
        jelly_candies + [frame_tile(), wall_tile(), floor_tile()]
    )


def make_8bit_color_tiles():
    candies = [candy_tile(s, jelly=False, mono=False) for s in range(6)]
    jelly_candies = [candy_tile(s, jelly=True, mono=False) for s in range(6)]
    return (
        [empty_slot(False)] + candies + [bomb_tile(False), empty_slot(True)] +
        jelly_candies + [frame_tile(), wall_tile(), floor_tile()]
    )


TEXT_TILES = [empty_slot(False), frame_tile(), wall_tile(), floor_tile()]
SNES_TILES = [
    ['s' if (x % 8 in (0, 7) or y % 8 in (0, 7)) else 'S' for x in range(16)] for y in range(16)
] + [
    ['F' if (x % 8 in (0, 3) or y % 8 in (0, 3)) else 'W' for x in range(16)] for y in range(16)
] + [
    ['w' if (x % 8 + y % 8) % 4 == 0 else 'W' for x in range(16)] for y in range(16)
] + [
    ['d' if y % 8 == 0 else 'D' for x in range(16)] for y in range(16)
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
    # Subtle side pillar accents that fit wide maps without entering the frame.
    if variant == 1 and bx + bw + 2 < 16:
        for y in range(by, min(13, by + bh)):
            put(data, bx + bw + 2, y, frame_gid)
    return data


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

    sprites = {
        'cursor': CURSOR,
        'select': SELECT_RING,
        'pop': POP_FX,
        'stripe_h': STRIPE_H,
        'stripe_v': STRIPE_V,
        'wrapped': WRAPPED_BADGE,
        'jelly': JELLY_SPRITE,
        'bomb': bomb_sprite(),
    }
    for i in range(6):
        sprites[f'candy{i + 1}'] = candy_sprite(i)

    for name, rows in sprites.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / f'{name}.bmp', rows, SPRITE_COLORS)
        bmp(gb / f'{name}.bmp', rows, MONO_SPRITE_COLORS)

    gb_tiles = make_gb_dmg_tiles()
    c8_tiles = make_8bit_color_tiles()
    tile_sheet(ASSETS / 'sweep.png', TEXT_TILES, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_gb.png', gb_tiles, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_8bit.png', c8_tiles, TILE_COLORS)
    tile_sheet(ASSETS / 'sweep_snes.png', SNES_TILES, TILE_COLORS)

    tileset_json(MAPS / 'sweep.tsj', 'sweep', '../assets/sweep.png', len(TEXT_TILES))
    tileset_json(MAPS / 'sweep_gb.tsj', 'sweep_gb', '../assets/sweep_gb.png', len(gb_tiles))
    tileset_json(MAPS / 'sweep_8bit.tsj', 'sweep_8bit', '../assets/sweep_8bit.png', len(c8_tiles))
    tileset_json(MAPS / 'sweep_snes.tsj', 'sweep_snes', '../assets/sweep_snes.png', len(SNES_TILES))

    # GID 1=slot, 16=frame, 17=wall, 18=floor on 18-tile 8-bit/DMG sheets;
    # GID 1=slot, 2=frame, 3=wall, 4=floor on 4-tile sprite-mode sheets.
    viewports = {
        '':       (7, 4, 6, 5),   # Desktop / Genesis (320px)
        '_pce':   (5, 4, 6, 5),   # PCE / NES (256px)
        '_gba':   (4, 7, 6, 5),   # GBA (240x160, CAM_BASE=80)
        '_ngpc':  (3, 9, 3, 2),   # NGPC 3x2 zoomed candy window (160x152, CAM_BASE=88)
    }
    overlay_viewports = {
        '_gb':    (2, 8, 6, 5, 'sweep_gb.tsj'),    # DMG GB (160x144, CAM_BASE=96)
        '_c8':    (2, 8, 6, 5, 'sweep_8bit.tsj'),  # GBC / GG (160x144, CAM_BASE=96)
        '_sms':   (5, 6, 6, 5, 'sweep_8bit.tsj'),  # SMS (256x192, CAM_BASE=48)
        '_nes':   (5, 4, 6, 5, 'sweep_8bit.tsj'),  # NES (256x240, CAM_BASE=0)
    }

    for index, variant in ((1, 0), (2, 1)):
        for suffix, (bx, by, bw, bh) in viewports.items():
            data = board_map(bx, by, bw, bh, variant, 1, 2, 3, 4)
            tiled_map(MAPS / f'board_{index}{suffix}.json', data, 'sweep.tsj', layer_name='Board')
        snes_data = board_map(5, 3, 6, 5, variant, 1, 2, 3, 4)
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
