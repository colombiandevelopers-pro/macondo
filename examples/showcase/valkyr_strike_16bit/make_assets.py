#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Original pixel-art, tilemap and audio asset generator for valkyr_strike_16bit.

Generates:
  - Crisp 16x16 BMP sprites (sky-fortress Valkyrie palette, strong contrast for
    Genesis/SNES/Neo Geo/WonderSwan/TI-99/Atari ST/X68000/PC-98/Super A'Can/CD-i)
  - 16x16 sky-bastion tile sheet (9 tiles; tile 8 = destructible power pylon!)
  - Two 40x15 Tiled maps marked snes_unscaled=True:
      * sector1.json (Sky Bastion: cloud ramparts, golden spires, destructible pylons)
      * sector2.json (Citadela Core: armored foundry + giant VALKYR DREADNOUGHT in BG)
  - Compact sector1_ti99.json respecting TI-99/4A Graphics II (<=15 unique 8x8 tiles/third)
  - Compact parallax sky strips (sky_far.png, sky_mid.png, 320x240, <=256 8x8 tiles for SNES!)
  - Original .m8t tone music + SFX + compact .wav renders (fits SPC700 63 KiB BRR!)
"""
from __future__ import annotations

import json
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

# --- Sprite palettes (high-contrast 16-bit sky-fortress motif) --------------
COL_PLAYER = {
    'G': (248, 204, 64),   # valkyr gold crest / pauldrons
    'W': (248, 248, 255),  # ivory plate / lance tip
    'C': (72, 216, 255),   # azure visor / cape glow
    'B': (32, 92, 184),    # royal cobalt tunic
    'R': (224, 56, 72),    # crimson plume
}
COL_KNIGHT = {
    'S': (184, 196, 216),  # steel armor
    'D': (72, 76, 104),    # dark iron
    'R': (236, 48, 72),    # glowing eye / crest
    'O': (248, 136, 40),   # brass trim
}
COL_WYVERN = {
    'P': (168, 56, 216),   # amethyst scales
    'D': (68, 24, 100),    # shadow wing
    'G': (248, 212, 64),   # fiery eye / horn
    'R': (232, 64, 88),    # wing membrane
}
COL_GEM = {
    'C': (72, 244, 232),   # rune cyan
    'G': (248, 224, 80),   # gold bezel
    'W': (255, 255, 255),  # glint
}
COL_BULLET_P = {
    'W': (255, 255, 255),
    'G': (255, 216, 72),
    'C': (72, 232, 255),
}
COL_BULLET_E = {
    'W': (255, 240, 200),
    'R': (248, 48, 84),
    'P': (168, 24, 56),
}
COL_SPARK = {
    'W': (255, 255, 255),
    'G': (255, 224, 80),
    'O': (255, 112, 32),
    'R': (236, 48, 72),
}
COL_CORE_EYE = {
    'R': (248, 40, 72),
    'O': (255, 136, 32),
    'G': (255, 232, 96),
    'W': (255, 255, 255),
    'D': (72, 16, 40),
}

# --- 16x16 Pixel Art Sprites (' ' = magenta transparency) -------------------
PLAYER_IDLE = [
    '     RRR        ',
    '    RRGGGG      ',
    '   GGWWWWGG     ',
    '   GWWCCWWG     ',
    '   GGGGGGGG     ',
    '  CCBBBBBBGGWW  ',
    ' CBBGWWWWGGWWWC ',
    '  CBGGGGGGGBB   ',
    '   BBBBBBBB     ',
    '   BBG  GBB     ',
    '   BBG  GBB     ',
    '  GGGG  GGGG    ',
    '  WWWW  WWWW    ',
    '                ',
    '                ',
    '                ',
]
PLAYER_BOOST = [
    '      RRR       ',
    '     RRGGGG     ',
    '    GGWWWWGG    ',
    '  W GWWCCWWG    ',
    ' CC GGGGGGGG    ',
    'CCCBBBBBBBGGWWW ',
    ' WCBBGWWWWGWWWWC',
    '  CCGGGGGGGBB   ',
    '   BBBBBBB      ',
    '    BBG GBB     ',
    '   GGB   BGG    ',
    '   WW     WW    ',
    '                ',
    '                ',
    '                ',
    '                ',
]
PLAYER_JUMP = [
    '     RRR        ',
    '    RRGGGG      ',
    '   GGWWWWGG     ',
    '   GWWCCWWG     ',
    '   GGGGGGGG     ',
    '  CCBBBBBBGGWW  ',
    ' CBBGWWWWGGWWWC ',
    '  CBGGGGGGGBB   ',
    '   BBBBBBBB     ',
    '  CBG    GBC    ',
    '  GWG    GWG    ',
    '  WWW    WWW    ',
    '   C      C     ',
    '                ',
    '                ',
    '                ',
]
KNIGHT_1 = [
    '      RR        ',
    '     SSSS       ',
    '    SDDDDS      ',
    '   SSDRRDSS     ',
    '   SSDDDDSS     ',
    '  OOSSSSSSOO    ',
    ' OSSSDDDDSSSO   ',
    ' DDSSOOOSSDD    ',
    '  DDSSSSSSDD    ',
    '   SS    SS     ',
    '  SSSS  SSSS    ',
    '  SDDS  SDDS    ',
    '   DD    DD     ',
    '                ',
    '                ',
    '                ',
]
KNIGHT_2 = [
    '      RR        ',
    '     SSSS       ',
    '    SDDDDS      ',
    '   SSDRRDSS     ',
    '   SSDDDDSS     ',
    '  OOSSSSSSOO    ',
    ' OSSSDDDDSSSO   ',
    '  DSSOOOSSDD    ',
    '  DDSSSSSSDD    ',
    '    SS  SS      ',
    '   SSS  SSS     ',
    '   SDD  DDS     ',
    '    DD  DD      ',
    '                ',
    '                ',
    '                ',
]
WYVERN_1 = [
    ' DD          DD ',
    'DRRD  PPPP  DRRD',
    'DRRRDPGGGGPDRRRD',
    ' DRRPPPGWPPPRRD ',
    '  DPPPDDDDPPPD  ',
    '   PPPPPPPPPP   ',
    '    DPDDDDPD    ',
    '     G    G     ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
WYVERN_2 = [
    '                ',
    '                ',
    '      PPPP      ',
    '    PPGGGGPP    ',
    '  DDPPPGWPPPDD  ',
    ' DRRPPPDDPPPRRD ',
    'DRRRDPPPPPPRRRRD',
    ' DRR  DPPD  RRD ',
    ' DD   G  G   DD ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
GEM_0 = [
    '                ',
    '       GG       ',
    '      GCCG      ',
    '     GCWWCG     ',
    '    GCWCCWCG    ',
    '   GCWCCCCWCG   ',
    '   GCCCCCCCCG   ',
    '    GCCCCCCCG   ',
    '     GCCCCCG    ',
    '      GCCCG     ',
    '       GCG      ',
    '        G       ',
    '                ',
    '                ',
    '                ',
    '                ',
]
GEM_1 = [
    '       W        ',
    '       GG       ',
    '      GWWG      ',
    '     GCWWCG     ',
    '    GCCCCCCCG   ',
    '   WCCCCCCCCW   ',
    '    GCCCCCCCG   ',
    '     GCWWCCG    ',
    '      GWWG      ',
    '       GG       ',
    '       W        ',
    '                ',
    '                ',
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
    '      GGGGWW    ',
    '  CCCCWWWWWWWW  ',
    '  CCCCWWWWWWWW  ',
    '      GGGGWW    ',
    '                ',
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
    '      PPPP      ',
    '    PPRRRRPP    ',
    '    PRRWWWRP    ',
    '    PRRWWWRP    ',
    '    PPRRRRPP    ',
    '      PPPP      ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SPARK_0 = [
    '       W        ',
    '   G   G   G    ',
    '    G  O  G     ',
    '     OOWOO      ',
    '  GOOWWWWWOG    ',
    ' WOOOWWWWWOOOW  ',
    '  GOOWWWWWOG    ',
    '     OOWOO      ',
    '    G  O  G     ',
    '   G   G   G    ',
    '       W        ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SPARK_1 = [
    '                ',
    '  R    W    R   ',
    '   O       O    ',
    '    G     G     ',
    '      O O       ',
    ' W    W W    W  ',
    '      O O       ',
    '    G     G     ',
    '   O       O    ',
    '  R    W    R   ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
CORE_EYE = [
    '    DDDDDDDD    ',
    '  DDRRRRRRRRDD  ',
    ' DRROOOOOOOORRD ',
    'DROOGGGGGGGGOORD',
    'DROGGWWWWWWGGORD',
    'DROGWWWWWWWWGORD',
    'DROGWWWWWWWWGORD',
    'DROGGWWWWWWGGORD',
    'DROOGGGGGGGGOORD',
    ' DRROOOOOOOORRD ',
    '  DDRRRRRRRRDD  ',
    '    DDDDDDDD    ',
    '                ',
    '                ',
    '                ',
    '                ',
]

# --- 16x16 Tileset (9 tiles; tile 8 = destructible energy pylon!) -------------
TILE_COLORS = {
    '.': None,
    's': (184, 196, 216),  # limestone / sky stone
    'S': (112, 128, 160),  # stone shadow
    'D': (48, 56, 84),     # deep slate
    'g': (248, 208, 72),   # golden trim
    'G': (176, 124, 32),   # bronze trim
    'c': (64, 224, 248),   # rune cyan
    'w': (248, 248, 255),  # cloud / highlight
    'r': (224, 48, 76),    # citadel crimson
    'R': (120, 20, 44),    # dark crimson steel
    'o': (248, 144, 40),   # reactor orange
}


def make_tiles():
    # Tile 1: Sky bastion deck (solid)
    t1 = [
        'gggggggggggggggg',
        'ssssssssssssssss',
        'sSSSSSSssSSSSSSs',
        'sSSSSSSssSSSSSSs',
        'SSSSSSSSSSSSSSSS',
        'DDssDDDDDDDDssDD',
        'DDssDDDDDDDDssDD',
        'DDDDDDDDDDDDDDDD',
        'ssDDDDDDDDssDDDD',
        'ssDDDDDDDDssDDDD',
        'DDDDDDDDDDDDDDDD',
        'GGGGGGGGGGGGGGGG',
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
        'DDDDDDDDDDDDDDDD',
    ]
    # Tile 2: Marble rampart ledge (solid)
    t2 = [
        'wwwwwwwwwwwwwwww',
        'ssssssssssssssss',
        'gGGGGGGGGGGGGGGg',
        'SSssssssssssssSS',
        'DDSSssssssssSSDD',
        'DDDDSSssssSSDDDD',
        'DDDDDDssssDDDDDD',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
    ]
    # Tile 3: Background colonnade pillar (non-solid)
    t3 = [
        '....gssssssg....',
        '....SSSSSSSS....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....SSSSSSSS....',
        '....gGGGGGGg....',
    ]
    # Tile 4: Golden spire / arch (non-solid)
    t4 = [
        '.......ww.......',
        '......gGGg......',
        '......gGGg......',
        '.....gGGGGg.....',
        '.....gsSSsg.....',
        '....gsSSSSsg....',
        '....gsSwwSsg....',
        '...gSSswwsSSg...',
        '...gSSssssSSg...',
        '..gGSSSSSSSSGg..',
        '..gGGGGGGGGGGg..',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....sDDssDDs....',
        '....SSSSSSSS....',
        '....gGGGGGGg....',
    ]
    # Tile 5: Armored foundry wall (solid, Sector 2)
    t5 = [
        'RRRRRRRRRRRRRRRR',
        'RrrSSSSSSSSSSrrR',
        'RSsDDDDDDDDDDsSR',
        'RSDDDDDDDDDDDDSR',
        'RSDDrrDDDDrrDDSR',
        'RSDDrrDDDDrrDDSR',
        'RSDDDDDDDDDDDDSR',
        'RSsDDDDDDDDDDsSR',
        'RrrSSSSSSSSSSrrR',
        'RRRRRRRRRRRRRRRR',
        'RDDDDDDDDDDDDDDR',
        'RDrrDDDDDDDDrrDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RRRRRRRRRRRRRRRR',
    ]
    # Tile 6: Boss hull armor plate (BG-baked giant Valkyr Dreadnought, non-solid)
    t6 = [
        'RRRRRRRRRRRRRRRR',
        'RrrDDDDDDDDDDrrR',
        'RrDDDDggggDDDDRR',
        'RDGGGGGGGGGGGGDR',
        'RDDDDDDDDDDDDDDR',
        'RDsssDDDDDDsssDR',
        'RDsSsDDDDDDsSsDR',
        'RDsssDDDDDDsssDR',
        'RDDDDDDDDDDDDDDR',
        'RrDDDDDDDDDDDDRR',
        'RrrDDDDDDDDDDrrR',
        'RRRRRRRRRRRRRRRR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RRRRRRRRRRRRRRRR',
    ]
    # Tile 7: Boss glowing vent / core frame (non-solid)
    t7 = [
        'RRRRRRRRRRRRRRRR',
        'RooooooooooooooR',
        'RoGGGGGGGGGGGGor',
        'RoGwwwwwwwwwwGoR',
        'RoGooooooooooGoR',
        'RoGGGGGGGGGGGGor',
        'RooooooooooooooR',
        'RRRRRRRRRRRRRRRR',
        'RooooooooooooooR',
        'RoGGGGGGGGGGGGor',
        'RoGwwwwwwwwwwGoR',
        'RoGooooooooooGoR',
        'RoGGGGGGGGGGGGor',
        'RooooooooooooooR',
        'RRRRRRRRRRRRRRRR',
        'RRRRRRRRRRRRRRRR',
    ]
    # Tile 8: DESTRUCTIBLE RUNE PYLON (solid! Destroyed by Lance Bolts on script_map/map_overlay)
    t8 = [
        'GGGGGGGGGGGGGGGG',
        'GggccccccccccggG',
        'GgcwwwwwwwwwwcgG',
        'GgcwccccccccwcgG',
        'GgcwccWWWWccwcgG'.replace('W', 'w'),
        'GgcwccwGGwccwcgG',
        'GgcwccwGGwccwcgG',
        'GgcwccwGGwccwcgG',
        'GgcwccwGGwccwcgG',
        'GgcwccwwwwccwcgG',
        'GgcwccccccccwcgG',
        'GgcwwwwwwwwwwcgG',
        'GggccccccccccggG',
        'GGGGGGGGGGGGGGGG',
        'GDDggggggggggDDG',
        'GGGGGGGGGGGGGGGG',
    ]
    # Tile 9: Citadel floor deck (solid, Sector 2)
    t9 = [
        'oooooooooooooooG',
        'RRRRRRRRRRRRRRRR',
        'RrrSSSSSSSSSSrrR',
        'RDDDDDDDDDDDDDDR',
        'RDggDDDDDDDDggDR',
        'RDDDDDDDDDDDDDDR',
        'RRRRRRRRRRRRRRRR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RDDDDDDDDDDDDDDR',
        'RRRRRRRRRRRRRRRR',
    ]
    return [t1, t2, t3, t4, t5, t6, t7, t8, t9]


def build_sector1():
    """40x15 Sky Bastion: unobstructed run-and-gun flow, clear landmarks & exit portal."""
    m = blank_map(40, 15)
    # Continuous ground deck with alternating stone/brass landmark markers every 4 cols
    # so horizontal scroll speed is unmistakably clear on every frame!
    rect(m, 0, 13, 40, 2, 1)
    for mx in range(3, 39, 4):
        put(m, mx, 14, 9)
    # Varied background colonnade & spire landmarks (non-solid, clear sense of progression)
    for cx in (4, 10, 18, 24, 31):
        put(m, cx, 10, 4)
        put(m, cx, 11, 3)
        put(m, cx, 12, 3)
    # Tall twin-pillar gate at mid-stage (col 19-21)
    for ty in (8, 9, 10, 11, 12):
        put(m, 20, ty, 3)
    put(m, 20, 7, 4)
    # Stepped elevated ledges for vertical platforming & bonus targets
    rect(m, 6, 10, 4, 1, 2)
    rect(m, 12, 8, 5, 1, 2)
    rect(m, 22, 10, 5, 1, 2)
    rect(m, 29, 9, 5, 1, 2)
    # Optional destructible bonus rune pylons (tile_id == 8) on LEDGES —
    # NEVER blocking the main running path on consoles without script_map/map_overlay!
    for px, py in ((8, 9), (14, 7), (24, 9), (31, 8)):
        put(m, px, py, 8)
    # Glowing OPEN Sector 2 Portal Archway on far right (cols 36-38, non-solid beacon!)
    for py in (9, 10, 11, 12):
        put(m, 37, py, 7)
        put(m, 38, py, 7)
    put(m, 37, 8, 4)
    put(m, 38, 8, 4)
    return m


def build_sector2():
    """40x15 Citadela Core: clear open boss arena + giant Valkyr Dreadnought in BG."""
    m = blank_map(40, 15)
    # Ceiling & floor (alternating landmarks)
    rect(m, 0, 0, 40, 2, 5)
    rect(m, 0, 13, 40, 2, 9)
    for mx in range(4, 38, 4):
        put(m, mx, 14, 1)
    # Left wall only so the giant boss fills the right cleanly
    rect(m, 0, 2, 1, 11, 5)
    # Low tactical jump ledges for dodging CoreEye plasma bursts
    rect(m, 5, 10, 4, 1, 2)
    rect(m, 12, 9, 4, 1, 2)
    # Giant Valkyr Dreadnought baked directly into BG tiles (0 sprites spent on hull!)
    rect(m, 24, 4, 14, 9, 6)
    rect(m, 26, 2, 10, 2, 6)
    # Reactor vents framing the live CoreEye entity at (x=464, y=128)
    rect(m, 25, 6, 1, 5, 7)
    rect(m, 31, 6, 2, 5, 7)
    rect(m, 35, 5, 2, 6, 7)
    # Optional bonus destructible rune shields (placed on upper left platform, never blocking boss)
    put(m, 14, 8, 8)
    return m


def make_sky_strip(path: Path, w: int, h: int, kind: int) -> int:
    """Create a 320x240 parallax strip engineered to stay WELL under 256 unique 8x8 tiles on SNES."""
    # Quantize strictly into horizontal bands + simple repeating 8px-aligned silhouettes
    # so tile deduplication compresses 1200 cells down to ~40-90 unique 8x8 tiles!
    px = bytearray(w * h * 4)

    def set_px(x, y, r, g, b, a=255):
        if 0 <= x < w and 0 <= y < h:
            i = (y * w + x) * 4
            px[i] = r
            px[i + 1] = g
            px[i + 2] = b
            px[i + 3] = a

    if kind == 0:
        # Far sky: clean 8-pixel stepped sunset-to-indigo gradient + crisp moon disc + star dots
        bands = [
            (18, 22, 60),
            (24, 28, 76),
            (32, 34, 92),
            (44, 40, 108),
            (60, 46, 118),
            (84, 54, 120),
            (116, 64, 116),
            (152, 80, 104),
            (188, 104, 88),
            (216, 136, 80),
            (180, 112, 72),
            (120, 72, 68),
            (64, 44, 64),
            (36, 28, 52),
            (24, 20, 40),
        ]
        for y in range(h):
            band = min(len(bands) - 1, y // 16)
            r, g, b = bands[band]
            for x in range(w):
                set_px(x, y, r, g, b, 255)
        # Golden moon snapped to 8x8 grid (placed below/right of title text!)
        cx, cy, rad = 272, 92, 18
        for y in range(cy - rad, cy + rad):
            for x in range(cx - rad, cx + rad):
                if (x - cx) ** 2 + (y - cy) ** 2 <= rad ** 2:
                    set_px(x, y, 248, 220, 120, 255)
        # Subtle repeating distant citadel silhouette (64px period -> tiny unique tile count,
        # gives dramatic unmistakable parallax when BG2 scrolls on SNES!)
        for x in range(w):
            p = x % 64
            if 16 <= p < 24:
                sil_top = 152
            elif 8 <= p < 32:
                sil_top = 168
            elif 44 <= p < 52:
                sil_top = 160
            else:
                sil_top = 184
            for y in range(sil_top, 208):
                set_px(x, y, 42, 30, 64, 255)
        # Minimal repeating stars (8x8 aligned)
        for sx, sy in ((24, 16), (88, 24), (144, 16), (184, 32), (304, 24),
                       (48, 40), (112, 48), (168, 40), (208, 16), (288, 48)):
            set_px(sx, sy, 255, 255, 240, 255)
            set_px(sx + 1, sy, 255, 255, 240, 255)
    else:
        # Mid parallax: repeating distant fortress towers & cloud deck (transparent upper sky)
        for x in range(w):
            # Repeating 64-px fortress silhouette period -> super low unique tile count!
            p = x % 64
            if 12 <= p < 20:
                top = 120
            elif 8 <= p < 24:
                top = 136
            elif 40 <= p < 48:
                top = 144
            else:
                top = 168
            for y in range(top, h):
                if y < 176:
                    # Tower wall with subtle window slits
                    if (p in (13, 18) and (y % 16) in (4, 5, 6)):
                        set_px(x, y, 248, 204, 88, 255)
                    else:
                        set_px(x, y, 48, 36, 76, 255)
                elif y < 192:
                    set_px(x, y, 76, 52, 96, 255)
                else:
                    set_px(x, y, 36, 24, 56, 255)

    # Count unique 8x8 tiles (sanity check for SNES 256-tile cap)
    seen = set()
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            blk = bytearray()
            for dy in range(8):
                for dx in range(8):
                    i = ((ty + dy) * w + (tx + dx)) * 4
                    blk.extend(px[i:i + 4])
            seen.add(bytes(blk))
    if len(seen) > 200:
        raise ValueError(f'{path.name} uses {len(seen)} unique 8x8 tiles (SNES cap is 256)!')
    rows = []
    for y in range(h):
        row = []
        base = y * w * 4
        for x in range(w):
            i = base + x * 4
            row.append((px[i], px[i + 1], px[i + 2], px[i + 3]))
        rows.append(row)
    png(path, rows)
    return len(seen)


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    sprites = {
        'player_idle': (PLAYER_IDLE, COL_PLAYER),
        'player_boost': (PLAYER_BOOST, COL_PLAYER),
        'player_jump': (PLAYER_JUMP, COL_PLAYER),
        'knight1': (KNIGHT_1, COL_KNIGHT),
        'knight2': (KNIGHT_2, COL_KNIGHT),
        'wyvern1': (WYVERN_1, COL_WYVERN),
        'wyvern2': (WYVERN_2, COL_WYVERN),
        'gem0': (GEM_0, COL_GEM),
        'gem1': (GEM_1, COL_GEM),
        'bullet_p': (BULLET_P, COL_BULLET_P),
        'bullet_e': (BULLET_E, COL_BULLET_E),
        'spark0': (SPARK_0, COL_SPARK),
        'spark1': (SPARK_1, COL_SPARK),
        'core_eye': (CORE_EYE, COL_CORE_EYE),
    }
    for name, (art, pal) in sprites.items():
        bmp(ASSETS / f'{name}.bmp', art, pal)

    tiles = make_tiles()
    # Tiled .tsj tile IDs are 0-based (gid = id + 1):
    #   gid 1 (ground deck) = id 0, gid 2 (ledge) = id 1, gid 5 (wall) = id 4,
    #   gid 8 (destructible pylon) = id 7, gid 9 (citadel floor) = id 8.
    solid_ids = (0, 1, 4, 7, 8)
    tile_sheet(ASSETS / 'tiles.png', tiles, TILE_COLORS)
    tileset_json(ASSETS / 'tiles.tsj', 'valkyr_tiles', 'tiles.png', len(tiles), solid_ids=solid_ids)

    s1 = build_sector1()
    s2 = build_sector2()
    tiled_map(ASSETS / 'sector1.json', s1, 'tiles.tsj')
    tiled_map(ASSETS / 'sector2.json', s2, 'tiles.tsj')

    # Mark SNES maps unscaled so repeating 16x16 tiles keep exact 8x8 deduplication!
    for mp in (ASSETS / 'sector1.json', ASSETS / 'sector2.json'):
        doc = json.loads(mp.read_text(encoding='utf-8'))
        doc['properties'] = [{'name': 'snes_unscaled', 'type': 'bool', 'value': True}]
        mp.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')

    # TI-99/4A Graphics II map (<=15 unique 8x8 tiles per screen third)
    ti1 = blank_map(40, 15)
    rect(ti1, 0, 13, 40, 2, 1)
    rect(ti1, 7, 10, 4, 1, 2)
    rect(ti1, 22, 10, 4, 1, 2)
    tiled_map(ASSETS / 'sector1_ti99.json', ti1, 'tiles.tsj')

    t_far = make_sky_strip(ASSETS / 'sky_far.png', 320, 240, 0)
    t_mid = make_sky_strip(ASSETS / 'sky_mid.png', 320, 240, 1)

    # Original heroic 16-bit sky-fortress motif (compact -> fits SNES 63 KiB SPC700 BRR!)
    music = [
        (330, 5), (0, 1), (392, 5), (0, 1), (494, 5), (0, 1), (659, 6), (0, 2),
        (587, 5), (0, 1), (494, 5), (0, 1), (440, 6), (0, 2),
        (392, 5), (0, 1), (494, 5), (0, 1), (587, 5), (0, 1), (784, 6), (0, 2),
        (659, 5), (0, 1), (587, 5), (0, 1), (494, 6), (0, 2),
    ]
    sfx_fire = [(980, 1), (660, 1), (420, 2)]
    sfx_hit = [(520, 1), (330, 1), (780, 2), (1040, 2)]
    tones(ASSETS / 'theme.m8t', music, 'Valkyr Strike 16-bit theme')
    tones(ASSETS / 'fire.m8t', sfx_fire, 'Valkyr Strike lance SFX')
    tones(ASSETS / 'hit.m8t', sfx_hit, 'Valkyr Strike hit/pickup SFX')
    render_wav(ASSETS / 'theme.m8t', ASSETS / 'theme.wav')
    render_wav(ASSETS / 'fire.m8t', ASSETS / 'fire.wav')
    render_wav(ASSETS / 'hit.m8t', ASSETS / 'hit.wav')
    wav_total = sum((ASSETS / f).stat().st_size for f in ('theme.wav', 'fire.wav', 'hit.wav'))
    print(f'Generated valkyr_strike_16bit assets: sky_far={t_far} tiles, sky_mid={t_mid} tiles, wav_total={wav_total:,} B')


if __name__ == '__main__':
    main()
