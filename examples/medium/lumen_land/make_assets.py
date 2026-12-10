# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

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
    ' ': MAGENTA, 'R': (85, 85, 85), 'W': (255, 255, 255), 'B': (85, 85, 85),
    'G': (170, 170, 170), 'D': (85, 85, 85), 'Y': (255, 255, 255),
    'O': (170, 170, 170), 'N': (255, 255, 255), 'K': (0, 0, 0),
}

# Small background palette: fits 16-bit ports in one palette and GBC in 6.
TILE_COLORS = {
    '.': None,
    'D': (168, 104, 48), 'd': (96, 56, 32), 'T': (232, 200, 136),
    'G': (88, 208, 72), 'g': (32, 136, 48),
    'W': (255, 255, 255), 'w': (180, 216, 240),
    'Y': (248, 216, 40), 'U': (64, 136, 240),
}
MONO_TILE_COLORS = {
    '.': None, 'D': (170, 170, 170), 'd': (85, 85, 85), 'T': (170, 170, 170),
    'G': (170, 170, 170), 'g': (85, 85, 85), 'W': (255, 255, 255),
    'w': (170, 170, 170), 'Y': (255, 255, 255), 'U': (85, 85, 85),
}

HERO_TOP = [
    "................",
    "....RRRRRR......",
    "...RRRRRRRR.....",
    "...RWWWWWWRR....",
    "...RWWBWWBWR....",
    "...RWWWWWWWR....",
    "....WWWWWW......",
    "...BBBBBBBB.....",
    "..BBBBBBBBBB....",
    "..BBWWBBWWBB....",
    "..BBBBBBBBBB....",
    "...BBBBBBBB.....",
]
HERO_LEGS = {
    'idle': ["....BB..BB......", "....BB..BB......", "...WWW..WWW.....", "................"],
    'walk1': ["....BB..BB......", "...BB....BB.....", "..WWW....WWW....", "................"],
    'walk2': ["....BB..BB......", ".....BBBB.......", "....WWWWWW......", "................"],
    'jump': ["....BBBBBB......", "...BB....BB.....", "..WWW....WWW....", "................"],
}
BLOB_BODY = [
    "................",
    "................",
    ".....GGGGGG.....",
    "...GGGGGGGGGG...",
    "..GGWWGGGGWWGG..",
    ".GGGWGGGGGGWGGG.",
    ".GGGGGGGGGGGGGG.",
    ".GGDDDDDDDDDDGG.",
    ".GGDDDDDDDDDDGG.",
    "..GGGGGGGGGGGG..",
    "...GG.GGGG.GG...",
    "....D..DD..D....",
]
BLOB_FEET = {
    'walk1': ["...DD..DD..DD...", "..DDD..DD..DDD..", ".DDDD..DD..DDDD.", "................"],
    'walk2': ["..DD..DD..DD....", ".DDD..DD..DDD...", "DDDD..DD..DDDD..", "................"],
}
HOPPER1 = [
    "................",
    ".......WW.......",
    ".....RRRRRR.....",
    "...RRRRWWWRRR...",
    "..RRRWWWWWWWRR..",
    "..RRWWWRRRWWWR..",
    ".RRRRRRRRRRRRRR.",
    ".RRYYRRRRRRYYRR.",
    "..RRRRRRRRRRRR..",
    "...RRRRRRRRRR...",
    "....RR....RR....",
    "...YYY....YYY...",
    "..YYY......YYY..",
    "................",
    "................",
    "................",
]
HOPPER2 = [
    "................",
    "................",
    ".......WW.......",
    ".....RRRRRR.....",
    "...RRRRWWWRRR...",
    "..RRRWWWWWWWRR..",
    "..RRWWWRRRWWWR..",
    ".RRRRRRRRRRRRRR.",
    ".RRYYRRRRRRYYRR.",
    "..RRRRRRRRRRRR..",
    "...RRRRRRRRRR...",
    "....RR....RR....",
    "....YYY..YYY....",
    "....YYY..YYY....",
    "................",
    "................",
]

COIN = [
    "................",
    "......YYYY......",
    "....YYWWWWYY....",
    "...YYWWYYWWYY...",
    "...YWWYYYYWWY...",
    "...YWWYYYYWWY...",
    "...YWWYYYYWWY...",
    "...YWWYYYYWWY...",
    "...YWWYYYYWWY...",
    "...YWWYYYYWWY...",
    "...YYWWYYWWYY...",
    "....YYWWWWYY....",
    "......YYYY......",
    "................",
    "................",
    "................",
]
COIN_NARROW = [
    "................",
    ".......YY.......",
    "......YWWY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWYY......",
    "......YWWY......",
    ".......YY.......",
    "................",
    "................",
    "................",
]
COIN_TINY = [
    "................",
    "................",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    ".......YY.......",
    "................",
    "................",
    "................",
]
STAR_GEM = [
    "................",
    ".......YY.......",
    "......YWWY......",
    ".....YWWWWY.....",
    ".YYYYWWWWWWYYYY.",
    "..YYWWWWWWWWYY..",
    "...YYWWWWWWYY...",
    "....YWWWWWWY....",
    "...YYWWYYWWYY...",
    "..YYY..YY..YYY..",
    ".YY..........YY.",
    "................",
    "................",
    "................",
    "................",
    "................",
]
GOAL = [
    "................",
    "....WWWWWWWW....",
    "...WWYYYYYYWW...",
    "..WWYYWWWWYYWW..",
    "..WYYWWWWWWYYW..",
    "..WYYWWWWWWYYW..",
    "..WYYWWWWWWYYW..",
    "..WYYWWWWWWYYW..",
    "..WYYWWWWWWYYW..",
    "..WWYYWWWWYYWW..",
    "...WWYYYYYYWW...",
    "....WWWWWWWW....",
    "......WWWW......",
    "......WWWW......",
    ".....WWWWWW.....",
    "................",
]
NODE = [
    "................",
    "......RRRR......",
    "....RRWWWWRR....",
    "...RWWWWWWWWR...",
    "..RRWWWWWWWWRR..",
    "..RWWWBBBBWWWR..",
    "..RWWWBBBBWWWR..",
    "..RWWWBBBBWWWR..",
    "..RRWWWWWWWWRR..",
    "...RWWWWWWWWR...",
    "....RRWWWWRR....",
    "......RRRR......",
    "................",
    "................",
    "................",
    "................",
]
NODE_DONE = [
    "................",
    "......YYYY......",
    "....YYWWWWYY....",
    "...YWWWWWWWWY...",
    "..YYWWGGGGWWYY..",
    "..YWWGGGGGGWWY..",
    "..YWWGGGGGGWWY..",
    "..YWWGGGGGGWWY..",
    "..YYWWGGGGWWYY..",
    "...YWWWWWWWWY...",
    "....YYWWWWYY....",
    "......YYYY......",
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

GRASS = ["GGGGGGGGGGGGGGGG", "GgGGGgGGGGgGGGgG", "GGGGGGGGGGGGGGGG",
         "GGgGGGGGgGGGGGgG", "GGGGGGGGGGGGGGGG", "GgGGGGgGGGGgGGGG",
         "GGGGGGGGGGGGGGGG", "GGGGGGGGGGGGGGGG"] + ["DDDDDDDDDDDDDDDD"] * 8
DIRT = ["DDDDDDDDDDDDDDDD", "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD",
        "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD", "DDDDDDDDDDDDDDDD",
        "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD"] * 2
BRICK = ["YYYYYYYYYYYYYYYY", "YDDDDDDYDDDDDDDY", "YDDDDDDYDDDDDDDY",
         "dddddddddddddddd"] * 4
BUSH = ["................", "................", "................", "................",
        "......WWWW......", "....WWGGGGWW....", "...WGGGWWGGGW...",
        "..WGGWWWWWWGGW..", ".WGWWWWWWWWWWGW.", ".WGWWWWWWWWWWGW.",
        "WWGWWWWWWWWWWGWW", "WWWWWWWWWWWWWWWW", "gggggggggggggggg",
        "................", "................", "................"]
CLOUD = ["................", "................", "................", "................",
         "......WWWW......", "....WWWWWWWW....", "...WWWWWWWWWW...",
         "..WWWWWWWWWWWW..", ".WWWWWWWWWWWWWW.", ".WWWWWWWWWWWWWW.",
         "..wwwwwwwwwwww..", "...wwwwwwwwww...", "................",
         "................", "................", "................"]
BLOCK = ["YYYYYYYYYYYYYYYY", "YDDDDDDDDDDDDDDY", "YDYYYYYYYYYYYYDY",
         "YDYDDDDDDDDDDYDY", "YDYDDYYYYYYDDYDY", "YDYDYDDDDDDYDYDY",
         "YDYDYDDDDDDYDYDY", "YDYDDDDDDDDDDYDY", "YDYDDDDYYDDDDYDY",
         "YDYDDDDYYDDDDYDY", "YDYDDDDDDDDDDYDY", "YDYDDDDYYDDDDYDY",
         "YDYDDDDDDDDDDYDY", "YDYYYYYYYYYYYYDY", "YDDDDDDDDDDDDDDY",
         "YYYYYYYYYYYYYYYY"]
PIPE = ["GGGGGGGGGGGGGGGG", "GggggggggggggggG", "GgGGGGGGGGGGGGgG",
        "GgGGGGGGGGGGGGgG", "GgGGGGGGGGGGGGgG", "GGGGGGGGGGGGGGGG",
        ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.",
        ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.",
        ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.", ".GgGGGGGGGGGGgG.",
        ".GGGGGGGGGGGGGG."]
WATER = ["UUUUUUUUUUUUUUUU", "UwwUUUUUUUUUwwUU", "UUUUUUwwUUUUUUUU",
         "UUwwUUUUUUUwwUUU"] * 4
GOAL = ["................", "................", "......YYYY......",
        "....YYWWWWYY....", "...YYWWWWWWYY...", "..YYWWWWWWWWYY..",
        "..YWWWWWWWWWWY..", "..YWWWWWWWWWWY..", "..YWWWWWWWWWWY..",
        "..YWWWWWWWWWWY..", "..YYWWWWWWWWYY..", "...YYWWWWWWYY...",
        "....YYWWWWYY....", "......YYYY......", "................",
        "................"]
PATH = ["TTTTTTTTTTTTTTTT", "TDDDDDDTDDDDDDDT", "TTTTTDDTTTTTTDDT",
        "TTDDTTTTTTTTTTTT"] * 4
HILL = ["......GGGG......", "....GGGGGGGG....", "...GGGgGGgGGG...",
        "..GGgGGGGGGgGG..", ".GGGGGGgGGGGGGG.", ".GgGGGGGGGGGgGG.",
        "GGGGGGgGGGGGGGGG", "GGgGGGGGGGGGgGGG", "DDDDDDDDDDDDDDDD",
        "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD",
        "DDDDDDdDDDDdDDDD", "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD",
        "DDDDDDDDdDDDDDDD"]
FLOWER = ["................", "................", "................", "......YY........",
          ".....YWYY.......", "......YY........", ".......G........", ".......G........",
          ".......G........", "......GGG.......", ".......G........", "................",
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
    (523, 6), (587, 6), (659, 6), (784, 6), (880, 6), (784, 6), (659, 6), (523, 6),
    (587, 6), (659, 6), (784, 6), (659, 6), (587, 6), (494, 6), (523, 12),
    (0, 6), (0, 6),
]
COIN = [(1319, 3), (1760, 6)]
JUMP = [(440, 2), (659, 3), (880, 3)]
HIT = [(220, 4), (165, 5)]
STOMP = [(392, 2), (587, 3), (880, 3)]
GOAL_SFX = [(659, 5), (784, 5), (1047, 5), (1319, 10)]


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
    png(ASSETS / 'sky_blue.png',
        [[(88, 176, 248, 255)] * 320 for _ in range(240)])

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
