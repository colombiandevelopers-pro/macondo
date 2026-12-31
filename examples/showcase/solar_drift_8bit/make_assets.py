#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Original pixel-art, tilemap and audio asset generator for solar_drift_8bit.

Generates:
  - Color 16x16 BMP sprites (3 opaque colors + magenta transparency per tile)
  - Grayscale 4-shade GB/DMG/Mega Duck 16x16 BMP variants
  - 16x16 tile sheets (color + GB) with aligned 8x8 quadrants (no palette clash)
  - Two 40x15 Tiled maps:
      * sector1.json  (Dawn Canyon: ruins, hills, destructible energy blocks)
      * sector2.json  (Solar Core: tunnel ceiling + giant Boss baked into BG!)
  - Multi-layer parallax sky strips for high-resource / desktop targets
  - Original .m8t tone music + SFX (plus 16 kHz .wav renders for PCM targets)
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'examples' / 'medium' / 'common'))

from asset_utils import (  # noqa: E402
    bmp,
    blank_map,
    png,
    put,
    rect,
    render_wav,
    tile_sheet,
    tiled_map,
    tileset_json,
    tones,
)

ASSETS = HERE / 'assets'
GB_ASSETS = ASSETS / 'gb'

# Color palettes (kept strictly to 3 opaque colors + transparent per 8x8 cell!)
COL_PLAYER = {
    'C': (56, 224, 248),   # cyan hull
    'W': (248, 248, 240),  # cockpit highlight
    'O': (248, 128, 32),   # thruster / accent
}
COL_ENEMY = {
    'R': (232, 64, 80),    # crimson shell
    'Y': (248, 216, 64),   # core eye
    'D': (96, 32, 64),     # dark shadow
}
COL_ITEM = {
    'Y': (252, 236, 80),   # solar gold
    'W': (255, 255, 255),  # glint
    'O': (240, 128, 24),   # rim
}
COL_BULLET = {
    'W': (255, 255, 255),
    'C': (80, 236, 255),
    'Y': (255, 216, 64),
}

# DMG / Game Boy 4-shade palette (white background = sky)
GB_MAP = {
    'C': (88, 88, 88),
    'W': (24, 24, 24),
    'O': (168, 168, 168),
    'R': (24, 24, 24),
    'Y': (168, 168, 168),
    'D': (88, 88, 88),
}

# 16x16 sprite art (' ' = transparent magenta)
PLAYER_IDLE = [
    '                ',
    '                ',
    '    CCC         ',
    '   CWWCC        ',
    '   CWWWCCC      ',
    '  CCCCCCCCC     ',
    ' OOCCCCCCCCCW   ',
    'OOOCWWWWCCCCWW  ',
    ' OOOCCCCCCCCC   ',
    '  CCCCCCCCCC    ',
    '   CCC  CCC     ',
    '   CO    OC     ',
    '   WW    WW     ',
    '                ',
    '                ',
    '                ',
]
PLAYER_BOOST = [
    '                ',
    '                ',
    '     CCC        ',
    '    CWWCC       ',
    '    CWWWCCC     ',
    '   CCCCCCCCC    ',
    'OOOCCCCCCCCCW   ',
    'OOWCWWWWCCCCWW  ',
    'OOOCCCCCCCCCW   ',
    '   CCCCCCCCC    ',
    '    CCC  CCC    ',
    '   CO    OC     ',
    '   WW    WW     ',
    '                ',
    '                ',
    '                ',
]
PLAYER_JUMP = [
    '                ',
    '     CCC        ',
    '    CWWCC       ',
    '    CWWWCCC     ',
    '   CCCCCCCCC    ',
    '  OOCCCCCCCCW   ',
    ' OOWCWWWWCCCWW  ',
    '  OOCCCCCCCC    ',
    '   CCCCCCCC     ',
    '   CC    CC     ',
    '  O  O  O  O    ',
    '  W  W  W  W    ',
    '                ',
    '                ',
    '                ',
    '                ',
]
ROVER_1 = [
    '                ',
    '                ',
    '     RRRRRR     ',
    '    RYYYYYYR    ',
    '   RRYYYYYYRR   ',
    '   RRDYYYYDRR   ',
    '  RRRRRRRRRRRR  ',
    '  RRRDDDDDDRRR  ',
    '  RRRRRRRRRRRR  ',
    '   DDD    DDD   ',
    '  DYDYD  DYDYD  ',
    '  DYYDD  DYYDD  ',
    '   DDD    DDD   ',
    '                ',
    '                ',
    '                ',
]
ROVER_2 = [
    '                ',
    '                ',
    '     RRRRRR     ',
    '    RYYYYYYR    ',
    '   RRDYYYYDRR   ',
    '   RRYYYYYYRR   ',
    '  RRRRRRRRRRRR  ',
    '  RRRDDDDDDRRR  ',
    '  RRRRRRRRRRRR  ',
    '   DDD    DDD   ',
    '  DDYYD  DDYYD  ',
    '  DYDYD  DYDYD  ',
    '   DDD    DDD   ',
    '                ',
    '                ',
    '                ',
]
DRONE_1 = [
    '                ',
    '      RRRR      ',
    '    RRYYYYRR    ',
    '   RYYWWWWYYR   ',
    '  RRDYYYYYYDRR  ',
    '  RDDDDDDDDDDR  ',
    ' RRRDDDDDDDDRRR ',
    ' RYYDRYYYYRDYYR ',
    ' RRRDDDDDDDDRRR ',
    '  RDDDDDDDDDDR  ',
    '  RRDYYYYYYDRR  ',
    '   RYYWWWWYYR   ',
    '    RRYYYYRR    ',
    '      RRRR      ',
    '                ',
    '                ',
]
DRONE_2 = [
    '                ',
    '    RR    RR    ',
    '   RYYRRRRYYR   ',
    '  RYYDYYYYDYYR  ',
    '  RRDDDDDDDDRR  ',
    ' RRRDYYYYYYDRRR ',
    '  RRYDYYYYDYRR  ',
    '  RRYDWWWWYYRR  ',
    '  RRYDYYYYDYRR  ',
    ' RRRDYYYYYYDRRR ',
    '  RRDDDDDDDDRR  ',
    '  RYYDYYYYDYYR  ',
    '   RYYRRRRYYR   ',
    '    RR    RR    ',
    '                ',
    '                ',
]
CORE_0 = [
    '                ',
    '       YY       ',
    '      YWWY      ',
    '     YWWWWY     ',
    '    YWWYYWWY    ',
    '   YWWYYYYWWY   ',
    '   YWYYOOYYWY   ',
    '   YWYYOOYYWY   ',
    '   YWWYYYYWWY   ',
    '    YWWYYWWY    ',
    '     YWWWWY     ',
    '      YWWY      ',
    '       YY       ',
    '                ',
    '                ',
    '                ',
]
CORE_1 = [
    '                ',
    '       OO       ',
    '      OYYO      ',
    '     OYWWYO     ',
    '    OYYWWYYO    ',
    '    OYWWWWYO    ',
    '    OYWWWWYO    ',
    '    OYWWWWYO    ',
    '    OYWWWWYO    ',
    '    OYYWWYYO    ',
    '     OYWWYO     ',
    '      OYYO      ',
    '       OO       ',
    '                ',
    '                ',
    '                ',
]
BULLET_P = [
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '     CCCCCC     ',
    '   CCWWWWWWCC   ',
    '  CWWWWWWWWWWC  ',
    '   CCWWWWWWCC   ',
    '     CCCCCC     ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
BULLET_E = [
    '                ',
    '                ',
    '                ',
    '                ',
    '      RRRR      ',
    '     RYYYYR     ',
    '    RYWWWWYR    ',
    '    RYWWWWYR    ',
    '     RYYYYR     ',
    '      RRRR      ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SPARK_0 = [
    '                ',
    '                ',
    '       WW       ',
    '       YY       ',
    '   W   YY   W   ',
    '    Y  YY  Y    ',
    '     Y WW Y     ',
    '  WYYWWWWWWYYW  ',
    '     Y WW Y     ',
    '    Y  YY  Y    ',
    '   W   YY   W   ',
    '       YY       ',
    '       WW       ',
    '                ',
    '                ',
    '                ',
]
SPARK_1 = [
    '                ',
    '  W          W  ',
    '   O        O   ',
    '                ',
    '       O        ',
    '     O   O      ',
    '       W        ',
    ' O   W   W   O  ',
    '       W        ',
    '     O   O      ',
    '       O        ',
    '                ',
    '   O        O   ',
    '  W          W  ',
    '                ',
    '                ',
]

# Tiles (16x16, '.' = transparent/sky)
# 0: empty sky
# 1: canyon ground top (solid)
# 2: canyon rock body (solid)
# 3: distant mountain ridge (BG decor)
# 4: high starfield / horizon cloud (BG decor)
# 5: metal deck / boss floor (solid)
# 6: boss armor plating (BG decor - draws giant boss with 0 sprites!)
# 7: boss glowing conduit (BG decor)
# 8: destructible solar crate (solid + breakable via MAP_OVERLAY)
# 9: hazard pillar / ceiling stalactite (solid)
# 10: ruined arch pillar (BG decor)
# 11: boss visor / eye panel (BG decor)

TILE_COLORS = {
    'S': (24, 24, 56),     # deep twilight rock shadow
    'M': (72, 64, 120),    # mountain / rock mid
    'H': (144, 112, 184),  # highlight ridge
    'G': (88, 176, 128),   # canyon rim accent
    'T': (176, 224, 160),  # rim top highlight
    'B': (192, 96, 64),    # boss/crate terracotta
    'O': (248, 168, 64),   # solar amber
    'W': (240, 240, 224),  # star/glint
    'C': (56, 192, 224),   # conduit cyan
    'D': (40, 48, 88),     # dark steel
    'L': (112, 128, 168),  # light steel
}

GB_TILE_COLORS = {
    'S': (24, 24, 24),
    'M': (88, 88, 88),
    'H': (168, 168, 168),
    'G': (88, 88, 88),
    'T': (168, 168, 168),
    'B': (24, 24, 24),
    'O': (168, 168, 168),
    'W': (24, 24, 24),
    'C': (168, 168, 168),
    'D': (24, 24, 24),
    'L': (168, 168, 168),
}


def make_tiles():
    t0 = ['.' * 16 for _ in range(16)]
    t1 = [
        'TTTTTTTTTTTTTTTT',
        'GGGGGGGGGGGGGGGG',
        'GSGGGSGGGGSGGGSG',
        'GGGGGGGGGGGGGGGG',
        'GSSGGGSSGGGSGGGS',
        'GGGGGGGGGGGGGGGG',
        'GGSSGGGGSSGGGGSS',
        'GGGGGGGGGGGGGGGG',
        'SMMMSSMMMMSSMMMS',
        'MMMMMMMMMMMMMMMM',
        'SSMMMMMMSSMMMMSS',
        'MMMMMMMMMMMMMMMM',
        'MMSSMMMMMMMMSSMM',
        'SSSSSSSSSSSSSSSS',
        'SMMMMSMMMMMSMMMS',
        'SSSSSSSSSSSSSSSS',
    ]
    t2 = [
        'SMMMMSMMMMMSMMMS',
        'MMMMMMMMMMMMMMMM',
        'MMSSMMMMSSMMMMSS',
        'SSSSSSSSSSSSSSSS',
        'SMMMSSMMMMSSMMMS',
        'MMMMMMMMMMMMMMMM',
        'MMMMMMSSMMMMMMMM',
        'MMSSMMMMMMMMSSMM',
        'SSSSSSSSSSSSSSSS',
        'SMMMMSMMMMMSMMMS',
        'MMMMMMMMMMMMMMMM',
        'SSMMMMSSMMMMMMSS',
        'MMMMMMMMMMMMMMMM',
        'SMMMSSMMMMSSMMMS',
        'SSSSSSSSSSSSSSSS',
        'SMMMMSMMMMMSMMMS',
    ]
    t3 = [
        '................',
        '................',
        '................',
        '.......HH.......',
        '......HHHH......',
        '.....HHMMHH.....',
        '....HHMMMMHH....',
        '...HHMMMMMMHH...',
        '..HHMMMMMMMMHH..',
        '.HHMMMMMMMMMMHH.',
        'HHMMMMMMMMMMMMHH',
        'HMMMMMMMMMMMMMMH',
        'MMMMMMSSSSMMMMMM',
        'MMMMSSSSSSSSMMMM',
        'MMSSSSSSSSSSSSMM',
        'SSSSSSSSSSSSSSSS',
    ]
    t4 = [
        '................',
        '..W.............',
        '................',
        '..........W.....',
        '................',
        '................',
        '....HH..HH......',
        '...HHHHHHHH.....',
        '..HHHHHHHHHH....',
        '................',
        '.............W..',
        '................',
        '.......W........',
        '................',
        '................',
        '................',
    ]
    t5 = [
        'LLLLLLLLLLLLLLLL',
        'LDDDDLDDDDLDDDDL',
        'LLLLLLLLLLLLLLLL',
        'DDDDDDDDDDDDDDDD',
        'DLDLDLDLDLDLDLDL',
        'DDDDDDDDDDDDDDDD',
        'DLLLLDDLLLLDDLLL',
        'DDDDDDDDDDDDDDDD',
        'LLLLLLLLLLLLLLLL',
        'DLDLDLDLDLDLDLDL',
        'DDDDDDDDDDDDDDDD',
        'DDCCDDCCDDCCDDCC',
        'DDDDDDDDDDDDDDDD',
        'LLLLLLLLLLLLLLLL',
        'DDDDDDDDDDDDDDDD',
        'LLLLLLLLLLLLLLLL',
    ]
    t6 = [
        'DDDDDDDDDDDDDDDD',
        'DLLLLLLLLLLLLLLD',
        'DLDDDDDDDDDDDDLD',
        'DLDLLLLLLLLLLDLD',
        'DLDDDDDDDDDDDDLD',
        'DLLLLLLLLLLLLLLD',
        'DDDDDDDDDDDDDDDD',
        'DLDDLDLLLLDLDDLD',
        'DLDDLDLLLLDLDDLD',
        'DDDDDDDDDDDDDDDD',
        'DLLLLLLLLLLLLLLD',
        'DLDDDDDDDDDDDDLD',
        'DLDLLLLLLLLLLDLD',
        'DLDDDDDDDDDDDDLD',
        'DLLLLLLLLLLLLLLD',
        'DDDDDDDDDDDDDDDD',
    ]
    t7 = [
        'DDDDDDDDDDDDDDDD',
        'DDDDDDCCCCDDDDDD',
        'DDDDDDCCCCDDDDDD',
        'DDCCCCCCCCCCCCDD',
        'DDCCWWWWWWWWCCDD',
        'DDDDDDCCCCDDDDDD',
        'CCCCCCCCCCCCCCCC',
        'DDCCWWWWWWWWCCDD',
        'DDCCWWWWWWWWCCDD',
        'CCCCCCCCCCCCCCCC',
        'DDDDDDCCCCDDDDDD',
        'DDCCWWWWWWWWCCDD',
        'DDCCCCCCCCCCCCDD',
        'DDDDDDCCCCDDDDDD',
        'DDDDDDCCCCDDDDDD',
        'DDDDDDDDDDDDDDDD',
    ]
    t8 = [
        'OOOOOOOOOOOOOOOO',
        'OBBBBBBBBBBBBBBO',
        'OBOOOOOOOOOOOOBO',
        'OBOBBWWWWWWBBOBO',
        'OBOBWOOOOOOWBOBO',
        'OBOBWOOBBOOWBOBO',
        'OBOBWOBOOBOWBOBO',
        'OBOBWOBOOBOWBOBO',
        'OBOBWOOBBOOWBOBO',
        'OBOBWOOOOOOWBOBO',
        'OBOBBWWWWWWBBOBO',
        'OBOOOOOOOOOOOOBO',
        'OBBBBBBBBBBBBBBO',
        'OOOOOOOOOOOOOOOO',
        'OBBBBBBBBBBBBBBO',
        'OOOOOOOOOOOOOOOO',
    ]
    t9 = [
        'SSSSSSSSSSSSSSSS',
        'SBBBBBBBBBBBBBBS',
        'SBOOOOOOOOOOOOBS',
        'SSSSSSSSSSSSSSSS',
        '.SBBBBBBBBBBBBS.',
        '.SBOOOOOOOOOOBS.',
        '.SSSSSSSSSSSSSS.',
        '..SBBBBBBBBBBS..',
        '..SBOOOOOOOOBS..',
        '..SSSSSSSSSSSS..',
        '...SBBBBBBBBS...',
        '...SBOOOOOOBS...',
        '....SSSSSSSS....',
        '.....SBBBBS.....',
        '......SOOS......',
        '.......SS.......',
    ]
    t10 = [
        '....SSSSSSSS....',
        '...SMMMMMMMMS...',
        '...SMHHHHHHMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMMSSSSMMS...',
        '...SMHHHHHHMS...',
        '...SMMMMMMMMS...',
        '....SSSSSSSS....',
    ]
    t11 = [
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
        'DDOOOOOOOOOOOODD',
        'DDOOOOOOOOOOOODD',
        'DDOOOWWWWWWOOODD',
        'DDOOWWWWWWWWOODD',
        'DDOOWWWWWWWWOODD',
        'DDOOOWWWWWWOOODD',
        'DDOOOOOOOOOOOODD',
        'DDOOOOOOOOOOOODD',
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
        'DDCCDDCCCCDDCCDD',
        'DDCCDDCCCCDDCCDD',
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
    ]
    return [t0, t1, t2, t3, t4, t5, t6, t7, t8, t9, t10, t11]


def make_sky_strip(path: Path, w: int, h: int, color_a, color_b, dot_color, seed: int):
    rows = []
    for y in range(h):
        t = y / max(1, h - 1)
        r = int(color_a[0] * (1 - t) + color_b[0] * t)
        g = int(color_a[1] * (1 - t) + color_b[1] * t)
        b = int(color_a[2] * (1 - t) + color_b[2] * t)
        if seed == 1:
            # Transparent upper sky so sky_far shows cleanly behind the distant ridges
            row = [None for _ in range(w)]
            for x in range(w):
                ridge = h - 52 + ((x * 5) % 21) - 10
                if y == ridge:
                    row[x] = (128, 84, 152, 255)
                elif y > ridge:
                    row[x] = (48, 36, 84, 255)
        else:
            row = [(r, g, b, 255) for _ in range(w)]
            # Crisp horizon glow and star dots
            for x in range(w):
                if ((x * 37 + y * 17 + seed * 13) % 197) == 0 and y < h // 2:
                    row[x] = dot_color + (255,)
        rows.append(row)
    png(path, rows)


def build_sector1():
    # Tiled GIDs are 1-based (tile index + 1; 0 = empty).
    m = blank_map(40, 15, 0)
    # Distant star/cloud band (keeps top 2 rows clear for fixed HUD split!)
    for x in range(0, 40, 4):
        put(m, x + 1, 3, 5)  # tile 4 (stars/cloud)
    # Mountain silhouette band
    for x in range(0, 40, 3):
        put(m, x, 11, 4)     # tile 3 (ridge)
    # Ruined arches
    for x in (6, 15, 24, 33):
        put(m, x, 10, 11)    # tile 10
        put(m, x, 11, 11)
        put(m, x, 12, 11)
    # Continuous canyon floor (rows 13..14)
    rect(m, 0, 13, 40, 1, 2)  # tile 1 (top)
    rect(m, 0, 14, 40, 1, 3)  # tile 2 (body)
    # Elevated stepping platforms
    rect(m, 9, 10, 4, 1, 6)   # metal deck
    rect(m, 18, 9, 5, 1, 6)
    rect(m, 27, 10, 4, 1, 6)
    # Destructible solar crates (tile 8 -> gid 9)
    for cx, cy in ((10, 12), (11, 12), (19, 12), (20, 8), (28, 12), (34, 12)):
        put(m, cx, cy, 9)
    # Exit gate marker on far right (non-solid conduit column above floor)
    put(m, 38, 11, 8)
    put(m, 38, 12, 8)
    return m


def build_sector2():
    m = blank_map(40, 15, 0)
    # Tunnel ceiling (rows 2..3) leaving rows 0..1 crisp for fixed HUD
    rect(m, 0, 2, 40, 1, 6)
    for x in range(4, 32, 6):
        put(m, x, 3, 10)  # stalactite hazard (tile 9)
    # Industrial floor (rows 13..14)
    rect(m, 0, 13, 40, 1, 6)
    rect(m, 0, 14, 40, 1, 3)
    # Platforms to reach the giant BG boss eye
    rect(m, 8, 10, 4, 1, 6)
    rect(m, 16, 9, 5, 1, 6)
    rect(m, 25, 10, 4, 1, 6)
    # Destructible shield crates (tile 8 -> gid 9)
    for cx, cy in ((12, 12), (22, 12), (31, 11), (31, 12)):
        put(m, cx, cy, 9)
    # GIANT BOSS silhouette baked directly into BG tiles (0 sprites spent!)
    rect(m, 33, 5, 6, 8, 7)     # armor plating (tile 6)
    put(m, 33, 7, 12)           # glowing visor/eye (tile 11)
    put(m, 34, 7, 12)
    put(m, 33, 10, 8)           # conduit vent (tile 7)
    put(m, 35, 6, 8)
    put(m, 35, 9, 8)
    put(m, 35, 11, 8)
    return m


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    GB_ASSETS.mkdir(parents=True, exist_ok=True)

    sprites = {
        'player_idle': (PLAYER_IDLE, COL_PLAYER),
        'player_boost': (PLAYER_BOOST, COL_PLAYER),
        'player_jump': (PLAYER_JUMP, COL_PLAYER),
        'rover1': (ROVER_1, COL_ENEMY),
        'rover2': (ROVER_2, COL_ENEMY),
        'drone1': (DRONE_1, COL_ENEMY),
        'drone2': (DRONE_2, COL_ENEMY),
        'core0': (CORE_0, COL_ITEM),
        'core1': (CORE_1, COL_ITEM),
        'bullet_p': (BULLET_P, COL_BULLET),
        'bullet_e': (BULLET_E, COL_ENEMY),
        'spark0': (SPARK_0, COL_ITEM),
        'spark1': (SPARK_1, COL_ITEM),
    }
    for name, (art, pal) in sprites.items():
        bmp(ASSETS / f'{name}.bmp', art, pal)
        gb_pal = {k: GB_MAP.get(k, (24, 24, 24)) for k in pal}
        bmp(GB_ASSETS / f'{name}.bmp', art, gb_pal)

    tiles = make_tiles()
    solid_ids = (1, 2, 5, 8, 9)
    tile_sheet(ASSETS / 'tiles.png', tiles, TILE_COLORS)
    tileset_json(ASSETS / 'tiles.tsj', 'solar_tiles', 'tiles.png', len(tiles), solid_ids=solid_ids)
    tile_sheet(GB_ASSETS / 'tiles.png', tiles, GB_TILE_COLORS)
    tileset_json(GB_ASSETS / 'tiles.tsj', 'solar_tiles_gb', 'tiles.png', len(tiles), solid_ids=solid_ids)

    s1 = build_sector1()
    s2 = build_sector2()
    tiled_map(ASSETS / 'sector1.json', s1, 'tiles.tsj')
    tiled_map(ASSETS / 'sector2.json', s2, 'tiles.tsj')
    tiled_map(GB_ASSETS / 'sector1.json', s1, 'tiles.tsj')
    tiled_map(GB_ASSETS / 'sector2.json', s2, 'tiles.tsj')

    # Mark SNES maps unscaled so repeating 16x16 tiles keep exact 8x8 deduplication
    # (prevents nearest-neighbor scaling from exploding 48 tiles into 449!).
    import json
    for mp in (ASSETS / 'sector1.json', ASSETS / 'sector2.json'):
        doc = json.loads(mp.read_text(encoding='utf-8'))
        doc['properties'] = [{'name': 'snes_unscaled', 'type': 'bool', 'value': True}]
        mp.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')

    # TI-99/4A Graphics II allows at most 15 unique 8x8 tiles per screen third.
    ti1 = blank_map(40, 15, 0)
    rect(ti1, 0, 13, 40, 1, 2)
    rect(ti1, 0, 14, 40, 1, 3)
    rect(ti1, 10, 10, 4, 1, 2)
    rect(ti1, 22, 10, 4, 1, 2)
    tiled_map(ASSETS / 'sector1_ti99.json', ti1, 'tiles.tsj')

    # Desktop / high-resource parallax sky strips
    make_sky_strip(ASSETS / 'sky_far.png', 320, 240, (12, 16, 48), (48, 28, 76), (240, 240, 255), 0)
    make_sky_strip(ASSETS / 'sky_mid.png', 320, 240, (24, 20, 64), (88, 40, 88), (255, 220, 128), 1)

    # Original upbeat chiptune loop (syncopated gaps let SFX cut through cleanly)
    music = [
        (220, 8), (0, 2), (262, 6), (330, 8), (0, 2), (392, 6),
        (330, 8), (294, 4), (262, 4), (220, 8), (0, 4),
        (247, 8), (0, 2), (294, 6), (370, 8), (0, 2), (440, 6),
        (392, 8), (330, 4), (294, 4), (262, 8), (0, 4),
        (294, 6), (330, 6), (392, 6), (440, 6), (523, 8), (0, 4),
        (440, 6), (392, 6), (330, 6), (294, 6), (262, 8), (0, 4),
    ]
    sfx_fire = [(980, 2), (660, 2), (420, 2)]
    sfx_hit = [(520, 2), (330, 2), (780, 3), (1040, 3)]
    tones(ASSETS / 'theme.m8t', music, 'Solar Drift 8-bit theme')
    tones(ASSETS / 'fire.m8t', sfx_fire, 'Solar Drift laser SFX')
    tones(ASSETS / 'hit.m8t', sfx_hit, 'Solar Drift hit/pickup SFX')
    render_wav(ASSETS / 'theme.m8t', ASSETS / 'theme.wav')
    render_wav(ASSETS / 'fire.m8t', ASSETS / 'fire.wav')
    render_wav(ASSETS / 'hit.m8t', ASSETS / 'hit.wav')
    print(f'Generated solar_drift_8bit assets in {ASSETS}')


if __name__ == '__main__':
    main()
