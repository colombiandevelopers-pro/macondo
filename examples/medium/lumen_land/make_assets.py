"""Generate every original resource for Lumen Land.

The game has a world map plus one combined 40x15 level map containing two
halves (1-1 and 1-2).  Two map variants are emitted:

* plain   - transparent sky, used by ports with a free background layer.
* baked   - cloud cells baked into the single Tiled layer for 8/16-bit ports.

Run:
    python examples/medium/lumen_land/make_assets.py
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

SPRITE_COLORS = {
    ' ': MAGENTA,
    'R': (224, 48, 48), 'W': (255, 248, 224), 'B': (32, 72, 208),
    'G': (64, 200, 96), 'D': (24, 112, 48), 'Y': (248, 216, 40),
    'O': (224, 128, 24), 'N': (248, 248, 248), 'K': (24, 24, 32),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'R': (170, 170, 170), 'W': (255, 255, 255), 'B': (170, 170, 170),
    'G': (170, 170, 170), 'D': (0, 0, 0), 'Y': (255, 255, 255),
    'O': (170, 170, 170), 'N': (255, 255, 255), 'K': (0, 0, 0),
}

# Small background palette: fits 16-bit ports in one palette and GBC in 6.
TILE_COLORS = {
    '.': None,
    'D': (168, 104, 48), 'd': (96, 56, 32), 'T': (232, 200, 136),
    'G': (88, 208, 72), 'g': (32, 136, 48),
    'W': (255, 255, 255), 'w': (180, 216, 240),
    'Y': (248, 216, 40), 'U': (64, 136, 240),
    'b': (32, 88, 176), 'K': (24, 28, 40),
}
MONO_TILE_COLORS = {
    '.': None, 'D': (170, 170, 170), 'd': (85, 85, 85), 'T': (170, 170, 170),
    'G': (170, 170, 170), 'g': (85, 85, 85), 'W': (255, 255, 255),
    'w': (170, 170, 170), 'Y': (255, 255, 255), 'U': (85, 85, 85),
    'b': (0, 0, 0), 'K': (0, 0, 0),
}

HERO_TOP = [
    ".....KKKKKK.....",
    "....KRRRRRRK....",
    "...KRRRRRRRRKK..",
    "...KWWWWWWWWWK..",
    "...KWKWKWKWWK...",
    "...KWWWWWWWWK...",
    "....KWWWRRWK....",
    "....KKRRRRKK....",
    "..KRRRRWWRRRRK..",
    "..KRRWWWWWWRRK..",
    "..KRRRRRRRRRRK..",
    "...KKRRRRRRKK...",
]
HERO_LEGS = {
    'idle': ["....KRR..RRK....", "....KRR..RRK....", "...KWWK..KWWK...", "....KK....KK...."],
    'walk1': ["....KRR..RRK....", "...KRRK..KRRK...", "..KWWK....KWWK..", "...KK......KK..."],
    'walk2': ["....KRR..RRK....", ".....KRRRRK.....", "....KWWWWWWK....", ".....KKKKKK....."],
    'jump': ["...KRRRRRRRRK...", "..KRRK....KRRK..", "..KWWK....KWWK..", "...KK......KK..."],
}
BLOB_BODY = [
    "................",
    ".....KKKKKK.....",
    "...KKGGGGGGKK...",
    "..KGGWWGGGGGGK..",
    ".KGGWGGKKGGKKGK.",
    ".KGGGGKWKGGKWKG.",
    ".KGGGGGGGGGGGGK.",
    ".KGGGGGGGGGGGGK.",
    ".KGGKKKKKKKKGGK.",
    "..KGGGGGGGGGGK..",
    "...KGGKKKKGGK...",
    "....KKGGGGKK....",
]
BLOB_FEET = {
    'walk1': ["...KGGK..KGGK...", "..KGGGK..KGGGK..", ".KGGGGK..KGGGGK.", "..KKKK....KKKK.."],
    'walk2': ["....KGGGGGGK....", "...KGGGGGGGGK...", "..KGGGGGGGGGGK..", "...KKKKKKKKKK..."],
}
HOPPER1 = [
    "......KKKK......",
    ".....KWWWWK.....",
    "....KRRRRRRK....",
    "...KRRRWWWRRK...",
    "..KRRWWWWWWWRK..",
    "..KRKWWRRKWWWRK."[:16],
    ".KRRRRRRRRRRRRK.",
    ".KRRRRRRRRRRRRK.",
    "..KRRWWWWWWRRK..",
    "...KKRRRRRRKK...",
    "....KRR..RRK....",
    "...KWWK..KWWK...",
    "..KWWK....KWWK..",
    "...KK......KK...",
    "................",
    "................",
]
HOPPER2 = [
    "......KKKK......",
    ".....KWWWWK.....",
    "....KRRRRRRK....",
    "...KRRRWWWRRK...",
    "..KRRWWWWWWWRK..",
    "..KRKWWRRKWWRK..",
    ".KRRRRRRRRRRRRK.",
    ".KRRRRRRRRRRRRK.",
    "..KRRWWWWWWRRK..",
    "...KKRRRRRRKK...",
    "....KRR..RRK....",
    "....KWW..WWK....",
    "....KWW..WWK....",
    ".....KK..KK.....",
    "................",
    "................",
]

COIN = [
    ".....KKKKKK.....",
    "....KYYYYYYK....",
    "...KYWWWWWWYK...",
    "..KYWWYYYYWWYK..",
    "..KYWYYWWYYWYK..",
    "..KYWYYWWYYWYK..",
    "..KYWYYWWYYWYK..",
    "..KYWYYWWYYWYK..",
    "..KYWYYWWYYWYK..",
    "..KYWWYYYYWWYK..",
    "...KYWWWWWWYK...",
    "....KYYYYYYK....",
    ".....KKKKKK.....",
    "................",
    "................",
    "................",
]
COIN_NARROW = [
    "......KKKK......",
    ".....KYYYYK.....",
    "....KYWWWWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWYYWYK....",
    "....KYWWWWYK....",
    ".....KYYYYK.....",
    "......KKKK......",
    "................",
    "................",
    "................",
]
COIN_TINY = [
    ".......KK.......",
    "......KYYK......",
    "......KWWK......",
    "......KYYK......",
    "......KYYK......",
    "......KWWK......",
    "......KYYK......",
    "......KYYK......",
    "......KWWK......",
    "......KYYK......",
    "......KYYK......",
    "......KYYK......",
    ".......KK.......",
    "................",
    "................",
    "................",
]
STAR_GEM = [
    ".......KK.......",
    "......KYYK......",
    ".....KYWWYK.....",
    ".KKKKYWWWWYKKKK.",
    "KYYYYWWWWWWYYYYK",
    ".KYYWWWWWWWWYYK.",
    "..KYYWWWWWWYYK..",
    "...KYWWWWWWYK...",
    "..KYYWWKKWWYYK..",
    ".KYYYK....KYYYK.",
    ".KYYK......KYYK.",
    "..KK........KK..",
    "................",
    "................",
    "................",
    "................",
]
GOAL = [
    "....KKKKKKKK....",
    "...KWWWWWWWWK...",
    "..KWYYYYYYYYWK..",
    "..KWYWWWWWWYWK..",
    "..KWYWYYYYWYWK..",
    "..KWYWYWWYWYWK..",
    "..KWYWYYYYWYWK..",
    "..KWYWWWWWWYWK..",
    "..KWYYYYYYYYWK..",
    "...KWWWWWWWWK...",
    "....KKWWWWKK....",
    "......KWWK......",
    "......KWWK......",
    ".....KWWWWK.....",
    "....KKKKKKKK....",
    "................",
]
NODE = [
    ".....KKKKKK.....",
    "...KKRRRRRRKK...",
    "..KRRWWWWWWRRK..",
    ".KRWWWWWWWWWWK..",
    ".KRWWRRRRRRWWK..",
    ".KRWWRWWWWRWWK..",
    ".KRWWRWWWWRWWK..",
    ".KRWWRRRRRRWWK..",
    ".KRWWWWWWWWWWK..",
    "..KRRWWWWWWRRK..",
    "...KKRRRRRRKK...",
    ".....KKKKKK.....",
    "................",
    "................",
    "................",
    "................",
]
NODE_DONE = [
    ".....KKKKKK.....",
    "...KKGGGGGGKK...",
    "..KGGWWWWWWGGK..",
    ".KGWWWWWWWWWWK..",
    ".KGWGGGGGGGGWK..",
    ".KGWGGWWWWGGWK..",
    ".KGWGGWWWWGGWK..",
    ".KGWGGGGGGGGWK..",
    ".KGWWWWWWWWWWK..",
    "..KGGWWWWWWGGK..",
    "...KKGGGGGGKK...",
    ".....KKKKKK.....",
    "................",
    "................",
    "................",
    "................",
]

SPRITES = {
    'hero_idle.bmp': HERO_TOP + HERO_LEGS['idle'],
    'hero_walk1.bmp': HERO_TOP + HERO_LEGS['walk1'],
    'hero_walk2.bmp': HERO_TOP + HERO_LEGS['walk2'],
    'hero_jump.bmp': HERO_TOP + HERO_LEGS['jump'],
    'blob1.bmp': BLOB_BODY + BLOB_FEET['walk1'],
    'blob2.bmp': BLOB_BODY + BLOB_FEET['walk2'],
    'hopper1.bmp': HOPPER1,
    'hopper2.bmp': HOPPER2,
    'coin1.bmp': COIN,
    'coin2.bmp': COIN_NARROW,
    'coin3.bmp': COIN_TINY,
    'coin4.bmp': COIN_NARROW,
    'star_gem.bmp': STAR_GEM,
    'goal.bmp': GOAL,
    'node.bmp': NODE,
    'node_done.bmp': NODE_DONE,
}

GRASS = [
    "GGGGGGGG" * 2, "GgGGGGgG" * 2,
    "GGGGGGGG" * 2, "GGgGGGGG" * 2,
    "gGGGGgGG" * 2, "gggggggg" * 2,
    "gDDDDgDD" * 2, "DDDDgDDD" * 2,
    "DDDDDDDD" * 2, "DDdDDDDD" * 2,
    "DDDDDDdD" * 2, "DDDDDDDD" * 2,
    "dDDDdDDD" * 2, "DDDDDDDD" * 2,
    "DDDDDdDD" * 2, "dddddddd" * 2,
]
DIRT = [
    "DDDDDDDD" * 2, "DDDDdDDT" * 2, "DDDDDDDD" * 2,
    "DDdDDDDD" * 2, "DDDDDDdD" * 2, "DDTDDDDD" * 2,
    "dDDDdDDD" * 2, "DDDDDDDD" * 2,
] * 2
BRICK = [
    "TTTTTTTT" * 2, "TDDDDDDd" * 2, "TDDDDDDd" * 2,
    "dddddddd" * 2, "TTTTTTTT" * 2, "DDdTDDDD" * 2,
    "DDdTDDDD" * 2, "dddddddd" * 2,
] * 2
BUSH = ["................", "................", "................", "................",
        "......gGGg......", "....gGGGGGGg....", "...gGGGGGGGGg...",
        "..gGGGGGGGGGGg..", ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.",
        "gGGGGGGGGGGGGGGg", "gGGGGggggggGGGGg", "gggggggggggggggg",
        "................", "................", "................"]
CLOUD = ["................", "................", "................", "................",
         "......WWWW......", "....WWWWWWWW....", "...WWWWWWWWWW...",
         "..WWWWWWWWWWWW..", ".WWWWWWWWWWWWWW.", ".WWWWWWWWWWWWWW.",
         "..wwwwwwwwwwww..", "...wwwwwwwwww...", "................",
         "................", "................", "................"]
BLOCK = ["dddddddddddddddd", "dYYYYYYYYYYYYYYd", "dYYYYYYYYYYYYYYd",
         "dYYDDDDDDDDDDYYd", "dYYDDYYYYYYDDYYd", "dYYDYDDDDDDYDYYd",
         "dYYDYDDDDDDYDYYd", "dYYDDDDYYDDDDYYd", "dYYDDDDYYDDDDYYd",
         "dYYDDDDDDDDDDYYd", "dYYDDDDYYDDDDYYd", "dYYDDDDYYDDDDYYd",
         "dYYDDDDDDDDDDYYd", "dYYDDDDDDDDDDYYd", "dDDDDDDDDDDDDDDd",
         "dddddddddddddddd"]
PIPE = ["gggggggggggggggg", "gGGGGGGGGGGGGGGg", "gGGGGGGGGGGGGGGg",
        "gGGGGGGGGGGGGGGg", "gggggggggggggggg", "gggggggggggggggg",
        ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.",
        ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.",
        ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.", ".gGGGGGGGGGGGGg.",
        ".gggggggggggggg."]
WATER = ["wwwwwwww" * 2, "UUwwUUUU" * 2, "UUUUwwww" * 2,
         "UUwwUUUU" * 2] * 4
GOAL = ["................", "......YYYY......", ".....YWWWWY.....",
        "....YYWWWWYY....", "...YYWWWWWWYY...", "..YYWWWWWWWWYY..",
        "..YWWWYYYYWWWY..", "..YWWWYYYYWWWY..", "..YWWWYYYYWWWY..",
        "..YYWWWWWWWWYY..", "...YYWWWWWWYY...", "....YYWWWWYY....",
        ".....YWWWWY.....", "......YYYY......", "................",
        "................"]
PATH = ["TTTTTTTTTTTTTTTT", "TDDDDDDTDDDDDDDT", "TTTTTDDTTTTTTDDT",
        "TTDDTTTTTTTTTTTT"] * 4
HILL = ["......gGGg......", "....gGGGGGGg....", "...gGGGGGGGGg...",
        "..gGGGGGGGGGGg..", ".gGGGGgGGgGGGGg.", ".gGGgGGGGGGgGGg.",
        "gGGGGGGGGGGGGGGg", "gggggggggggggggg", "DDDDDDDDDDDDDDDD",
        "DDDDDDDDDDDDDDDD", "DDDDDDDDDDDDDDDD", "DDDDDDDDDDDDDDDD",
        "DDDDDDDDDDDDDDDD", "DDDDDDDDDDDDDDDD", "DDDDDDDDDDDDDDDD",
        "DDDDDDDDDDDDDDDD"]
FLOWER = ["................", "................", ".......YY.......", "......YWWY......",
          ".....YWYYWY.....", "......YWWY......", ".......YY.......", ".......Y........",
          ".......G........", "......GGG.......", ".......G........", "......GGG.......",
          "................", "................", "................", "................"]
TILES = [GRASS, DIRT, BRICK, BUSH, CLOUD, BLOCK, PIPE, WATER, GOAL, PATH, HILL, FLOWER]
# Water (7) is intentionally non-solid so falling into a water gap hurts/respawns.
SOLID = {0, 1, 2, 5, 6, 10}

T_GRASS, T_DIRT, T_BRICK, T_BUSH, T_CLOUD, T_BLOCK, T_PIPE, T_WATER, T_GOAL, T_PATH, T_HILL, T_FLOWER = range(12)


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


def world_map(baked: bool):
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GRASS))
        put(data, x, 14, gid(T_DIRT))
        put(data, x, 12, gid(T_PATH))
    # Visible stone/pipe borders at the extreme left and right edges.
    for y in range(9, 13):
        put(data, 0, y, gid(T_BRICK))
        put(data, 39, y, gid(T_BRICK))
    # Lagoon bridge in the eastern half so the full 40-column path is walkable.
    for x in range(22, 27):
        put(data, x, 13, gid(T_BRICK))
        put(data, x, 14, gid(T_WATER))
    # Two level nodes sit at cols 10 (x=160) and 30 (x=480).
    for x in (10, 30):
        put(data, x, 12, gid(T_GOAL))
    # Pipes, hills, bushes and flowers frame the world map route.
    put(data, 15, 12, gid(T_PIPE))
    put(data, 20, 12, gid(T_PIPE))
    for x in (3, 4, 17, 18, 33, 34):
        put(data, x, 12, gid(T_BUSH))
    for x in (6, 12, 28, 36):
        put(data, x, 12, gid(T_FLOWER))
    for x in (1, 13, 21, 35, 37):
        put(data, x, 11, gid(T_HILL))
        put(data, x, 12, gid(T_HILL))
    if baked:
        for x in (1, 5, 11, 16, 21, 27, 33, 38):
            put(data, x, 7, gid(T_CLOUD))
            put(data, x + 1, 7, gid(T_CLOUD))
            put(data, x, 8, gid(T_CLOUD))
    return data


def level_map(baked: bool):
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GRASS))
        put(data, x, 14, gid(T_DIRT))

    # Visible brick walls mark the edges of Stage 1-1 (cols 0..19) and 1-2 (cols 20..39).
    for y in range(6, 13):
        put(data, 0, y, gid(T_BRICK))
        put(data, 19, y, gid(T_BRICK))
        put(data, 20, y, gid(T_BRICK))
        put(data, 39, y, gid(T_BRICK))

    # ---- Level 1-1 (columns 1..18) ----
    for x in range(3, 7):
        put(data, x, 10, gid(T_BRICK))
    put(data, 5, 7, gid(T_BLOCK))
    put(data, 8, 12, gid(T_PIPE))
    for x in range(10, 15):
        put(data, x, 10, gid(T_BRICK))
    put(data, 12, 7, gid(T_BLOCK))
    # Jumpable water gap under the mid brick bridge.
    for x in (12, 13):
        put(data, x, 13, gid(T_WATER))
        put(data, x, 14, gid(T_WATER))
    for x in range(15, 18):
        put(data, x, 11, gid(T_BRICK))
    put(data, 18, 12, gid(T_GOAL))

    # ---- Level 1-2 (columns 21..38) ----
    for x in range(21, 25):
        put(data, x, 11, gid(T_BRICK))
    put(data, 23, 8, gid(T_BLOCK))
    put(data, 26, 12, gid(T_PIPE))
    for x in range(27, 31):
        put(data, x, 9, gid(T_BRICK))
    for x in (28, 29):
        put(data, x, 13, gid(T_WATER))
        put(data, x, 14, gid(T_WATER))
    put(data, 32, 12, gid(T_PIPE))
    for x in range(33, 37):
        put(data, x, 10, gid(T_BRICK))
    put(data, 35, 7, gid(T_BLOCK))
    for x in (35, 36):
        put(data, x, 13, gid(T_WATER))
        put(data, x, 14, gid(T_WATER))
    put(data, 38, 12, gid(T_GOAL))

    # Decorative bushes and flowers at ground level.
    for x in (4, 10, 16, 22, 31):
        put(data, x, 12, gid(T_BUSH))
    for x in (2, 6, 15, 24, 34):
        put(data, x, 12, gid(T_FLOWER))
    if baked:
        for x in (2, 8, 14, 21, 27, 33, 39):
            put(data, x, 7, gid(T_CLOUD))
            put(data, x + 1, 7, gid(T_CLOUD))
            put(data, x, 8, gid(T_CLOUD))
    return data


def sky_strip(path: Path, tint, kind: str):
    """Distinct transparent parallax strip for far peaks, mid clouds, near clouds."""
    width, height = 320, 56
    rows = [[None] * width for _ in range(height)]
    if kind == 'far':
        # Soft distant rolling mountains along the bottom of the band.
        peaks = ((40, 26), (115, 18), (195, 24), (275, 16))
        for x in range(width):
            h = 8
            for px, ph in peaks:
                dist = abs(x - px)
                if dist < 48:
                    h = max(h, ph - (dist * ph) // 48)
            for y in range(height - h, height):
                rows[y][x] = tint + (255,)
    else:
        if kind == 'mid':
            specs = ((24, 14, 18, 6), (112, 22, 22, 7), (206, 12, 16, 6), (288, 24, 20, 7))
        else:
            specs = ((58, 32, 24, 9), (160, 26, 26, 9), (264, 34, 22, 8))
        for cx, cy, rx, ry in specs:
            for y in range(-ry, ry + 1):
                for x in range(-rx, rx + 1):
                    if (x * x) / (rx * rx) + (y * y) / (ry * ry) <= 1.0:
                        py, px = cy + y, (cx + x) % width
                        if 0 <= py < height:
                            c = tint + (255,)
                            if y > ry // 3 and ((x + y) & 1):
                                c = (max(0, tint[0] - 48), max(0, tint[1] - 32), tint[2], 255)
                            rows[py][px] = c
    png(path, rows)


MUSIC = [
    (523, 6), (659, 6), (784, 6), (659, 6), (523, 6), (587, 6), (659, 12),
    (784, 6), (880, 6), (1047, 6), (880, 6), (784, 6), (659, 6), (587, 12),
    (659, 6), (784, 6), (880, 6), (1047, 6), (880, 6), (784, 6), (659, 12),
    (587, 6), (659, 6), (784, 6), (659, 6), (587, 6), (494, 6), (523, 12),
    (0, 6),
]
COIN = [(1319, 2), (1760, 5)]
JUMP = [(392, 2), (587, 2), (880, 3)]
HIT = [(240, 3), (175, 4), (130, 5)]
STOMP = [(330, 2), (523, 2), (784, 3)]
GOAL_SFX = [(523, 4), (659, 4), (784, 4), (1047, 6), (1319, 12)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)

    tile_sheet(ASSETS / 'land_tiles.png', TILES, TILE_COLORS)
    tile_sheet(gb / 'land_tiles.png', TILES, MONO_TILE_COLORS)
    tileset_json(MAPS / 'land_tiles.tsj', 'land_tiles', '../assets/land_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'land_tiles_gb.tsj', 'land_tiles_gb', '../assets/gb/land_tiles.png',
                 len(TILES), SOLID)

    tiled_map(MAPS / 'world.json', world_map(False), 'land_tiles.tsj', layer_name='World')
    tiled_map(MAPS / 'world_baked.json', world_map(True), 'land_tiles.tsj', layer_name='World')
    tiled_map(MAPS / 'world_gb.json', world_map(True), 'land_tiles_gb.tsj', layer_name='World')
    tiled_map(MAPS / 'level_plain.json', level_map(False), 'land_tiles.tsj', layer_name='Levels')
    tiled_map(MAPS / 'level_baked.json', level_map(True), 'land_tiles.tsj', layer_name='Levels')
    tiled_map(MAPS / 'level_gb.json', level_map(True), 'land_tiles_gb.tsj', layer_name='Levels')

    CONFIG.mkdir(parents=True, exist_ok=True)
    world = world_map(False)
    level = level_map(False)
    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(world, solids_for(world), 'build_world_map')
    lines += ['']
    lines += script_map_calls(level, solids_for(level), 'build_level_map')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    sky_strip(ASSETS / 'sky_far.png', (136, 196, 244), 'far')
    sky_strip(ASSETS / 'sky_mid.png', (232, 244, 255), 'mid')
    sky_strip(ASSETS / 'sky_near.png', (255, 255, 255), 'near')
    sky_rows = []
    for y in range(240):
        r = 36 + (y * 64) // 240
        g = 86 + (y * 102) // 240
        b = 176 + (y * 74) // 240
        row = []
        for x in range(320):
            dx, dy = x - 268, y - 42
            dist2 = dx * dx + dy * dy
            if dist2 <= 169:
                # Moon disc with soft crater shading.
                if (dx - 4) * (dx - 4) + (dy + 3) * (dy + 3) <= 100:
                    row.append((252, 248, 224, 255))
                else:
                    row.append((224, 228, 210, 255))
            elif dist2 <= 360:
                row.append((min(255, r + 28), min(255, g + 28), min(255, b + 24), 255))
            elif y < 110 and (x * 17 + y * 31) % 211 == 0:
                row.append((236, 244, 255, 255))
            else:
                row.append((r, g, b, 255))
        sky_rows.append(row)
    png(ASSETS / 'sky_blue.png', sky_rows)

    tones(ASSETS / 'theme.m8t', MUSIC, 'Lumen Land looping theme')
    tones(ASSETS / 'coin.m8t', COIN, 'coin pickup')
    tones(ASSETS / 'jump.m8t', JUMP, 'jump')
    tones(ASSETS / 'hit.m8t', HIT, 'enemy bump')
    tones(ASSETS / 'stomp.m8t', STOMP, 'enemy stomp')
    tones(ASSETS / 'goal.m8t', GOAL_SFX, 'level clear')
    tones(ASSETS / 'sfx.m8t', COIN, 'low-resource shared effect')
    for name in ('theme', 'coin', 'jump', 'hit', 'stomp', 'goal'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    print(f'Generated Lumen Land resources in {HERE}')


if __name__ == '__main__':
    main()
