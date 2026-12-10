# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate every original resource for Nocturne Keep.

All pixel patterns, tile layouts, maps and tone lists in this file are original
work written for this example.  No third-party art or audio is used.

Run:
    python examples/medium/nocturne_keep/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, png, put, rect, render_wav,
                         script_map_calls, tiled_map, tile_sheet, tileset_json,
                         tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'
CONFIG = HERE / 'config'

# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------
SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (14, 10, 22), 'W': (244, 232, 216), 'w': (196, 168, 152),
    'R': (192, 40, 56), 'r': (112, 20, 36), 'B': (36, 32, 64),
    'b': (96, 104, 120), 'P': (128, 56, 152), 'G': (96, 176, 88),
    'g': (48, 104, 48), 'Y': (248, 208, 72), 'O': (224, 112, 32),
    'N': (248, 248, 240), 'U': (64, 120, 216),
}
# Game Boy / NGPC use three opaque shades plus transparency per 8x8 tile.
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (85, 85, 85), 'W': (255, 255, 255), 'w': (170, 170, 170),
    'R': (170, 170, 170), 'r': (85, 85, 85), 'B': (85, 85, 85),
    'b': (170, 170, 170), 'P': (170, 170, 170), 'G': (170, 170, 170),
    'g': (85, 85, 85), 'Y': (255, 255, 255), 'O': (170, 170, 170),
    'N': (255, 255, 255), 'U': (170, 170, 170),
}
TILE_COLORS = {
    '.': None, 'B': (88, 80, 112), 'b': (52, 46, 72), 'L': (136, 128, 160),
    'K': (20, 16, 28), 'M': (232, 232, 248), 'Y': (248, 208, 72),
    'O': (224, 112, 32), 'R': (160, 36, 52), 'r': (92, 20, 36),
    'G': (72, 128, 72), 'g': (40, 80, 40), 'W': (208, 216, 232),
    'U': (64, 80, 160), 'S': (168, 160, 184),
}
MONO_TILE_COLORS = {
    '.': None, 'B': (170, 170, 170), 'b': (85, 85, 85), 'L': (255, 255, 255),
    'K': (85, 85, 85), 'M': (255, 255, 255), 'Y': (255, 255, 255),
    'O': (170, 170, 170), 'R': (170, 170, 170), 'r': (85, 85, 85),
    'G': (170, 170, 170), 'g': (85, 85, 85), 'W': (255, 255, 255),
    'U': (170, 170, 170), 'S': (255, 255, 255),
}

# ---------------------------------------------------------------------------
# Sprites (16x16)
# ---------------------------------------------------------------------------
HERO_TOP = [
    "................",
    "......KKKK......",
    ".....KRRRRK.....",
    "....KRWWWWRK....",
    "....KWWWWWWK....",
    "....KWKWWKWK....",
    "....KWWWWWWK....",
    ".....KWWWWK.....",
    "....KRRRRRRK....",
    "...KRRRRRRRRK...",
    "...KRWWRRWWRK...",
    "...KRRRRRRRRK...",
    "....KRRRRRRK....",
]
HERO_LEGS = {
    'idle': [".....KKKKKK.....", "....KWW..WWK....", "....KKK..KKK...."],
    'walk1': [".....KKKKKK.....", "...KWWK..KWWK...", "...KKK....KKK..."],
    'walk2': [".....KKKKKK.....", ".....KWWWWK.....", ".....KKKKKK....."],
    'jump': ["....KKKKKKKK....", "...KWWK..KWWK...", "...KKK....KKK..."],
}
HERO_ATTACK = [
    "................",
    "......KKKK......",
    ".....KRRRRK.....",
    "....KRWWWWRK....",
    "....KWWWWWWK....",
    "....KWKWWKWK....",
    "....KWWWWWWK....",
    ".....KWWWWK.....",
    "....KRRRRRRK....",
    "...KRRRRRRRRK...",
    "...KRWWRRWWRKKK.",
    "...KRRRRRRRRKYYK",
    "....KRRRRRRK....",
    ".....KKKKKK.....",
    "....KWW..WWK....",
    "....KKK..KKK....",
]
WHIP = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "..KK............",
    ".KYYK...KK......",
    ".KYYK..KYYK.....",
    "..KK..KYYK......",
    "......KYYK..KK..",
    ".....KYYK..KYYK.",
    ".....KYYK..KYYK.",
    "......KK....KK..",
    "................",
    "................",
    "................",
]
BAT1 = [
    "................",
    "..KK........KK..",
    ".KPPK......KPPK.",
    "KPPPPK....KPPPPK",
    "KPPPPPKKKKPPPPPK",
    ".KPPPPPPPPPPPPK.",
    "..KPPKPPPPKPPK..",
    "...KKK.KK.KKK...",
    "......KRRK......",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
BAT2 = [
    "................",
    "................",
    "................",
    "..KK........KK..",
    ".KPPK......KPPK.",
    "KPPPPKKKKKKPPPPK",
    "KPPPPPPPPPPPPPPK",
    ".KPPKPPPPPPKPPK.",
    "..KKK.KRRK.KKK..",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
GHOUL_BODY = [
    "................",
    "......KKKK......",
    ".....KGGGGK.....",
    "....KGGGGGGK....",
    "....KGKGGKGK....",
    "....KGGGGGGK....",
    ".....KGGGGK.....",
    "....KGGGGGGK....",
    "...KGGGGGGGGK...",
    "..KGGGGGGGGGGK..",
    "..KGGKGGGGKGGK..",
    "..KGGKGGGGKGGK..",
    "...KGGGGGGGGK...",
]
GHOUL_LEGS = {
    'walk1': ["....KGG..GGK....", "....KGK..KGK....", "....KKK..KKK...."],
    'walk2': ["...KGGK..KGGK...", "...KGK....KGK...", "...KKK....KKK..."],
}
SKELETON = [
    "................",
    "......KKKK......",
    ".....KWWWWK.....",
    "....KWWWWWWK....",
    "....KWKWWKWK....",
    "....KWWWWWWK....",
    ".....KWKKWK.....",
    "......KWWK......",
    ".....KWWWWK.....",
    "....KWWWWWWK....",
    "....KWKWWKWK....",
    "....KWWWWWWK....",
    ".....KWWWWK.....",
    ".....KWWWWK.....",
    "....KWW..WWK....",
    "....KKK..KKK....",
]
BONE = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "..........KKK...",
    ".........KWWWK..",
    "........KWWWWK..",
    ".......KWWWWK...",
    "......KWWWWK....",
    ".....KWWWK......",
    "....KWWK........",
    "...KWWK.........",
    "..KKK...........",
    "................",
    "................",
]
CANDLE = [
    "................",
    "................",
    ".......YY.......",
    "......YOOY......",
    "......YOOY......",
    ".......YY.......",
    ".......KK.......",
    "......KNNK......",
    "......KNNK......",
    "......KNNK......",
    ".....KNNNNK.....",
    ".....KYYYYK.....",
    ".....KYYYYK.....",
    "......KYYK......",
    "......KKKK......",
    "................",
]
HEART = [
    "................",
    "................",
    "....KKK..KKK....",
    "...KRRRKKRRRK...",
    "..KRRRRRRRRRRK..",
    "..KRRRRRRRRRRK..",
    "..KRRRRRRRRRRK..",
    "...KRRRRRRRRK...",
    "....KRRRRRRK....",
    ".....KRRRRK.....",
    "......KRRK......",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
]
POTION = [
    "................",
    "................",
    "......KKKK......",
    "......KWWK......",
    ".......KK.......",
    "......KNNK......",
    ".....KUUUUK.....",
    "....KUUBBUUK....",
    "....KUBBBUUK....",
    "....KUBBBUUK....",
    "....KUUBBUUK....",
    ".....KUUUUK.....",
    "......KUUUK.....",
    "......KKKKK.....",
    "................",
    "................",
]
BOSS = [
    "................",
    "....KK....KK....",
    "...KYYK..KYYK...",
    "...KYYKKKKYYK...",
    "....KYYYYYYK....",
    "....KYYYYYYK....",
    "...KKbbbbbbKK...",
    "..KbbbbbbbbbbK..",
    "..KbbKbbbbKbbK..",
    "..KbbKbbbbKbbK..",
    "..KbbbbbbbbbbK..",
    "...KbbbbbbbbK...",
    "....KbbbbbbK....",
    "....KYYKKYYK....",
    "....KKK..KKK....",
    "................",
]
SPRITES = {
    'hero_idle.bmp': HERO_TOP + HERO_LEGS['idle'],
    'hero_walk1.bmp': HERO_TOP + HERO_LEGS['walk1'],
    'hero_walk2.bmp': HERO_TOP + HERO_LEGS['walk2'],
    'hero_jump.bmp': HERO_TOP + HERO_LEGS['jump'],
    'hero_attack.bmp': HERO_ATTACK,
    'whip.bmp': WHIP,
    'bat1.bmp': BAT1,
    'bat2.bmp': BAT2,
    'ghoul1.bmp': GHOUL_BODY + GHOUL_LEGS['walk1'],
    'ghoul2.bmp': GHOUL_BODY + GHOUL_LEGS['walk2'],
    'skeleton.bmp': SKELETON,
    'bone.bmp': BONE,
    'candle.bmp': CANDLE,
    'heart.bmp': HEART,
    'boss.bmp': BOSS,
}

# ---------------------------------------------------------------------------
# Tiles (16x16)
# ---------------------------------------------------------------------------
def brick(base='B', dark='b', light='L', mortar='K'):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            offset = 8 if (y // 8) % 2 else 0
            if y % 8 == 7 or (x + offset) % 16 == 15:
                ch = mortar
            elif (x * 7 + y * 3) % 17 == 0:
                ch = light
            elif (x * 3 + y * 5) % 19 == 0:
                ch = dark
            else:
                ch = base
            row += ch
        rows.append(row)
    return rows


def stone_floor():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y in (0, 1):
                ch = 'G' if (x + y) % 5 else 'g'
            elif y < 4:
                ch = 'L' if (x * 5 + y) % 7 == 0 else 'B'
            elif (x * 3 + y * 7) % 23 == 0:
                ch = 'K'
            elif (x + y) % 9 == 0:
                ch = 'L'
            else:
                ch = 'B'
            row += ch
        rows.append(row)
    return rows


def wall():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y % 8 == 6 or (x + (8 if (y // 8) % 2 else 0)) % 16 == 14:
                ch = 'K'
            elif (x * 11 + y * 5) % 29 == 0:
                ch = 'L'
            else:
                ch = 'b'
            row += ch
        rows.append(row)
    return rows


def pillar():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x < 3 or x > 12:
                ch = 'K'
            elif x < 5 or x > 10:
                ch = 'L'
            elif (y * 7 + x) % 13 == 0:
                ch = 'b'
            else:
                ch = 'S'
            row += ch
        rows.append(row)
    return rows


def window():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                ch = 'K'
            elif x < 4 or x > 11:
                ch = 'b'
            elif y < 6 and (x - 8) * (x - 8) + (y - 11) * (y - 11) < 20:
                ch = 'M'
            else:
                ch = 'U'
            row += ch
        rows.append(row)
    return rows


def torch():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y > 10 and 6 <= x <= 9:
                ch = 'b'
            elif 5 <= x <= 10 and 2 <= y <= 8:
                dx, dy = x - 8, y - 5
                if dx * dx + dy * dy < 9:
                    ch = 'Y' if dy > 0 else 'O'
                else:
                    ch = '.'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def platform():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y < 3:
                ch = 'L'
            elif y < 6:
                ch = 'B'
            elif y in (6, 7):
                ch = 'K'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def altar():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y > 12:
                ch = 'B'
            elif 3 <= x <= 12 and 8 <= y <= 12:
                ch = 'S'
            elif x in (7, 8) and 4 <= y <= 8:
                ch = 'Y'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def banner():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y < 2 and 2 <= x <= 13:
                ch = 'Y'
            elif 3 <= x <= 12 and y < 13:
                ch = 'R'
                if x in (3, 12):
                    ch = 'r'
                if (x + y) % 5 == 0:
                    ch = 'r'
            elif y >= 13 and 3 <= x <= 12:
                ch = 'r'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def flat_tile(fill, accent, motif):
    """A deliberately flat 16x16 tile built from repeated 8x8 motifs.

    The SNES pre-rasterises the whole level into VRAM (384 tiles), so a tileset
    with few unique 8x8 quadrants is what makes a detailed 40x15 map fit.
    """
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            u, v = x % 8, y % 8
            if motif == 'brick':
                ch = accent if (v in (0, 7) or u in (0, 7)) else fill
            elif motif == 'window':
                ch = accent if (u in (0, 7) or v in (0, 7) or (3 <= u <= 4 and 2 <= v <= 5)) else fill
            elif motif == 'torch':
                ch = accent if (3 <= u <= 4 and 2 <= v <= 5) else fill
            elif motif == 'platform':
                ch = accent if v < 3 else fill
            elif motif == 'pillar':
                ch = accent if u in (0, 1, 6, 7) else fill
            elif motif == 'altar':
                ch = accent if (2 <= u <= 5 and 4 <= v <= 6) else fill
            elif motif == 'banner':
                ch = accent if (2 <= u <= 5 and v < 6) else fill
            elif motif == 'ground':
                ch = accent if v < 2 else fill
            elif motif == 'moon':
                ch = accent if (u - 4) * (u - 4) + (v - 4) * (v - 4) < 10 else fill
            else:
                ch = fill
            row += ch
        rows.append(row)
    return rows


TILES = [
    stone_floor(), brick(), wall(), pillar(), window(), torch(),
    platform(), altar(), banner(), stone_floor(), wall(), window(),
]
SNES_TILES = [
    flat_tile('B', 'K', 'floor'), flat_tile('B', 'K', 'brick'),
    flat_tile('b', 'K', 'brick'), flat_tile('S', 'K', 'pillar'),
    flat_tile('b', 'U', 'window'), flat_tile('b', 'O', 'torch'),
    flat_tile('B', 'L', 'platform'), flat_tile('B', 'Y', 'altar'),
    flat_tile('b', 'R', 'banner'), flat_tile('B', 'G', 'ground'),
    flat_tile('b', 'K', 'brick'), flat_tile('b', 'M', 'moon'),
]
TILE_NAMES = ['Floor', 'Brick', 'Wall', 'Pillar', 'Window', 'Torch',
              'Platform', 'Altar', 'Banner', 'GroundTop', 'GroundFill', 'Moon']
SOLID = {0, 1, 2, 3, 6, 7, 9, 10}

# Tile indexes used by the map builder.
T_FLOOR, T_BRICK, T_WALL, T_PILLAR, T_WINDOW, T_TORCH, T_PLATFORM, T_ALTAR, \
    T_BANNER, T_GROUND_TOP, T_GROUND_FILL, T_MOON = range(12)


def gid(tile_index):
    return tile_index + 1


def solids_for(data):
    result = set()
    for y in range(15):
        for x in range(40):
            value = data[y * 40 + x]
            if value and (value - 1) in SOLID:
                result.add((x, y))
    return result


# ---------------------------------------------------------------------------
# Maps
# ---------------------------------------------------------------------------
def level_1_map():
    """Marble Hall: full 40-column keep traversal bounded by walls at cols 0 and 39."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GROUND_TOP))
        put(data, x, 14, gid(T_GROUND_FILL))

    for y in range(3, 13):
        put(data, 0, y, gid(T_PILLAR))
        put(data, 39, y, gid(T_WALL))
    for x in (3, 4, 5, 6):
        put(data, x, 10, gid(T_PLATFORM))
    for x in (10, 11, 12, 13):
        put(data, x, 8, gid(T_PLATFORM))
    for x in (16, 17, 18):
        put(data, x, 11, gid(T_PLATFORM))
    for x in (22, 23, 24, 25):
        put(data, x, 9, gid(T_PLATFORM))
    for x in (28, 29, 30):
        put(data, x, 7, gid(T_PLATFORM))
    for x in (33, 34, 35):
        put(data, x, 10, gid(T_PLATFORM))
    for y in (5, 9):
        put(data, 2, y, gid(T_TORCH))
        put(data, 38, y, gid(T_TORCH))
    for x in (7, 14, 21, 31):
        put(data, x, 4, gid(T_WINDOW))
    put(data, 18, 6, gid(T_BANNER))
    put(data, 27, 6, gid(T_BANNER))
    put(data, 9, 12, gid(T_ALTAR))
    put(data, 26, 12, gid(T_ALTAR))
    return data


def level_2_map():
    """Sunken Crypt: full 40-column keep traversal bounded by walls at cols 0 and 39."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GROUND_TOP))
        put(data, x, 14, gid(T_GROUND_FILL))

    for y in range(3, 13):
        put(data, 0, y, gid(T_WALL))
        put(data, 39, y, gid(T_WALL))
    for x in (4, 5, 6):
        put(data, x, 11, gid(T_PLATFORM))
    for x in (9, 10, 11, 12):
        put(data, x, 9, gid(T_PLATFORM))
    for x in (15, 16, 17):
        put(data, x, 7, gid(T_PLATFORM))
    for x in (20, 21, 22, 23):
        put(data, x, 10, gid(T_PLATFORM))
    for x in (26, 27, 28):
        put(data, x, 8, gid(T_PLATFORM))
    for x in (32, 33, 34, 35):
        put(data, x, 10, gid(T_PLATFORM))
    for y in (5, 10):
        put(data, 2, y, gid(T_TORCH))
        put(data, 38, y, gid(T_TORCH))
    for x in (8, 24):
        put(data, x, 4, gid(T_WINDOW))
    for x in (14, 30):
        put(data, x, 4, gid(T_BANNER))
    put(data, 13, 12, gid(T_ALTAR))
    put(data, 29, 12, gid(T_ALTAR))
    return data


# ---------------------------------------------------------------------------
# Audio (original tone lists, 60 Hz frames)
# ---------------------------------------------------------------------------
# Kept under roughly four seconds: the SNES BRR encoder emits one long .db
# line and PVSnesLib's constify wraps it at 100 KiB, which wla cannot assemble.
MUSIC = [
    (220, 12), (262, 12), (330, 12), (262, 12), (220, 12), (196, 12), (220, 24),
    (294, 12), (349, 12), (440, 12), (349, 12), (294, 12), (262, 12), (294, 24),
    (220, 12), (262, 12), (330, 12), (392, 24),
]
SFX_WHIP = [(880, 2), (660, 2), (440, 3)]
SFX_HIT = [(220, 3), (165, 4)]
SFX_HEART = [(1047, 3), (1319, 4)]
SFX_HURT = [(196, 5), (147, 6)]
SFX_JUMP = [(330, 3), (494, 4)]
SFX_CLEAR = [(523, 5), (659, 5), (784, 5), (1047, 12)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)

    tile_sheet(ASSETS / 'keep_tiles.png', TILES, TILE_COLORS)
    tile_sheet(gb / 'keep_tiles.png', TILES, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'snes_tiles.png', SNES_TILES, TILE_COLORS)
    tileset_json(MAPS / 'keep_tiles.tsj', 'keep_tiles', '../assets/keep_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'keep_tiles_gb.tsj', 'keep_tiles_gb', '../assets/gb/keep_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'keep_tiles_snes.tsj', 'keep_tiles_snes', '../assets/snes_tiles.png',
                 len(TILES), SOLID)

    level1 = level_1_map()
    level2 = level_2_map()
    tiled_map(MAPS / 'level_1.json', level1, 'keep_tiles.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_1_gb.json', level1, 'keep_tiles_gb.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_1_snes.json', level1, 'keep_tiles_snes.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2.json', level2, 'keep_tiles.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2_gb.json', level2, 'keep_tiles_gb.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2_snes.json', level2, 'keep_tiles_snes.tsj', layer_name='Keep')

    # Desktop platform physics uses the script-map solid table, so mirror both
    # full 40x15 levels exactly.
    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(level1, solids_for(level1), 'build_keep_map_1')
    lines += ['']
    lines += script_map_calls(level2, solids_for(level2), 'build_keep_map_2')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    # Night backdrop for ports with a free background layer.
    rows = []
    for y in range(240):
        row = []
        for x in range(320):
            shade = 18 + (y * 24) // 240
            colour = (shade, shade + 2, shade + 16, 255)
            if y < 96 and (x * 7 + y * 13) % 211 == 0:
                colour = (220, 220, 240, 255)
            row.append(colour)
        rows.append(row)
    png(ASSETS / 'backdrop.png', rows)

    tones(ASSETS / 'theme.m8t', MUSIC, 'Nocturne Keep looping theme')
    tones(ASSETS / 'whip.m8t', SFX_WHIP, 'whip crack')
    tones(ASSETS / 'hit.m8t', SFX_HIT, 'enemy hit')
    tones(ASSETS / 'heart.m8t', SFX_HEART, 'heart pickup')
    tones(ASSETS / 'hurt.m8t', SFX_HURT, 'hero hurt')
    tones(ASSETS / 'jump.m8t', SFX_JUMP, 'jump')
    tones(ASSETS / 'clear.m8t', SFX_CLEAR, 'boss defeated')
    tones(ASSETS / 'sfx.m8t', SFX_WHIP, 'low-resource shared effect')
    for name in ('theme', 'whip', 'hit', 'heart', 'hurt', 'jump', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    print(f'Generated Nocturne Keep resources in {HERE}')


if __name__ == '__main__':
    main()
