#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Original pixel-art, tilemap and audio asset generator for aegis_rift_32bit.

Generates:
  - Vibrant 16x16 BMP sprites (high-contrast sci-fi palette readable on RGB565,
    4bpp GBA, 2bpp red/black Virtual Boy, and 1-bit Playdate / PocketStation)
  - 16x16 canyon/sanctum tile sheet (8 tiles; tile 8 = destructible rift crate!)
  - Two 40x15 Tiled maps:
      * sector1.json (Rift Canyon: tiered ledges, pylons, destructible crates)
      * sector2.json (Core Sanctum: armored tunnel + giant AEGIS COLOSSUS in BG)
  - Dual-layer parallax sky strips (sky_far.png 320x240, sky_mid.png 320x240)
    with twin moons, starfield, distant nebula bands and monolith towers
  - Original .m8t tone music + SFX + 16 kHz .wav renders for PCM targets
"""
from __future__ import annotations

import math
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

# Rich sci-fi palette with strong luminance contrast (also reads well in 2bpp/1-bit)
COL_PLAYER = {
    'C': (56, 224, 255),   # electric cyan armor
    'B': (24, 128, 224),   # cobalt armor shadow
    'W': (248, 252, 255),  # visor / highlight
    'O': (255, 138, 32),   # amber thruster
    'Y': (255, 224, 96),   # plasma core
}
COL_ROVER = {
    'R': (236, 56, 92),    # crimson plating
    'D': (96, 24, 56),     # dark chassis
    'Y': (255, 220, 64),   # sensor visor
    'S': (176, 184, 204),  # metallic legs
}
COL_DRONE = {
    'M': (200, 72, 248),   # magenta carapace
    'D': (72, 24, 108),    # deep violet wing
    'C': (96, 248, 255),   # cyan eye
    'W': (255, 255, 255),  # specular glint
}
COL_SHARD = {
    'Y': (255, 228, 64),   # gold crystal
    'O': (248, 128, 32),   # amber facet
    'W': (255, 255, 255),  # bright edge
}
COL_BULLET_P = {
    'W': (255, 255, 255),
    'C': (64, 240, 255),
    'B': (32, 144, 255),
}
COL_BULLET_E = {
    'W': (255, 244, 200),
    'R': (255, 64, 96),
    'O': (255, 144, 32),
}
COL_SPARK = {
    'W': (255, 255, 255),
    'Y': (255, 224, 72),
    'O': (255, 112, 32),
    'C': (80, 240, 255),
}
COL_BOSS_EYE = {
    'R': (248, 48, 88),
    'O': (255, 136, 40),
    'Y': (255, 232, 88),
    'W': (255, 255, 255),
    'D': (80, 16, 48),
}

# 16x16 Sprites (' ' = magenta transparency)
PLAYER_IDLE = [
    '                ',
    '     CCCC       ',
    '    CWWWWCC     ',
    '   CCWWWWBBC    ',
    '   CCCBBBBBC    ',
    '  OCCCCCYCCWW   ',
    ' OOOCCBBBBCCCW  ',
    '  OCBCCCCCCCC   ',
    '   BBBBBBBBB    ',
    '   BCC   CCB    ',
    '   BBO   OBB    ',
    '  CCC     CCC   ',
    '  WW       WW   ',
    '                ',
    '                ',
    '                ',
]
PLAYER_BOOST = [
    '                ',
    '      CCCC      ',
    '     CWWWWCC    ',
    '    CCWWWWBBC   ',
    '  Y CCCBBBBBC   ',
    ' OOOCCCCYCCCWW  ',
    'WOOOCCBBBBCCCWW ',
    ' OOOCCCCCCCC    ',
    '  Y BBBBBBB     ',
    '    BCC  CCB    ',
    '   OOB   BOO    ',
    '   CC     CC    ',
    '                ',
    '                ',
    '                ',
    '                ',
]
PLAYER_JUMP = [
    '     CCCC       ',
    '    CWWWWCC     ',
    '   CCWWWWBBC    ',
    '   CCCBBBBBC    ',
    '  OCCCCCYCCWW   ',
    ' OOOCCBBBBCCCW  ',
    '  OCBCCCCCCCC   ',
    '   BBBBBBBBB    ',
    '   BCC   CCB    ',
    '  OOB     BOO   ',
    '  OYO     OYO   ',
    '  YWY     YWY   ',
    '   O       O    ',
    '                ',
    '                ',
    '                ',
]
ROVER_1 = [
    '                ',
    '                ',
    '    RRRRRRRR    ',
    '   RRYYYYYYRR   ',
    '  RRDYYYYYYDRR  ',
    '  RRDDDDDDDDRR  ',
    '  RRRRRRRRRRRR  ',
    '  DDDDRRRRDDDD  ',
    '  DSDDSSSSDDSS  ',
    '   SS      SS   ',
    '  SSSS    SSSS  ',
    '  SSDS    SDSS  ',
    '   DD      DD   ',
    '                ',
    '                ',
    '                ',
]
ROVER_2 = [
    '                ',
    '                ',
    '    RRRRRRRR    ',
    '   RRDYYYYYRR   ',
    '  RRYYYYYYYDRR  ',
    '  RRDDDDDDDDRR  ',
    '  RRRRRRRRRRRR  ',
    '  DDDDRRRRDDDD  ',
    '   SSDDSSDDSS   ',
    '  SS        SS  ',
    '  SSSS    SSSS  ',
    '  SDSS    SSDS  ',
    '   DD      DD   ',
    '                ',
    '                ',
    '                ',
]
DRONE_1 = [
    '                ',
    '   DD      DD   ',
    '  DMMMD  DMMMD  ',
    '   MMMMMMMMMM   ',
    '  MMCCCCCCCCMM  ',
    ' MMCCWWCCCCWWCM ',
    '  MMCCCCCCCCMM  ',
    '   DMMMMMMMMD   ',
    '    DDM  MDD    ',
    '     D    D     ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
DRONE_2 = [
    '                ',
    '                ',
    '  DD        DD  ',
    ' DMMMDMMMMDMMMD ',
    '   MMCCWWCCMM   ',
    '  MMCCWWWWCCMM  ',
    '   MMCCCCCCMM   ',
    '  DMM DMMD MMD  ',
    '   D   DD   D   ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SHARD_0 = [
    '                ',
    '       WW       ',
    '      WYYW      ',
    '     WYYYYW     ',
    '    WYYWWYYW    ',
    '   OYYWWWWYYO   ',
    '   OYYYYYYYYO   ',
    '    OYYYYYYO    ',
    '     OYYYYO     ',
    '      OYYO      ',
    '       OO       ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SHARD_1 = [
    '                ',
    '                ',
    '       WW       ',
    '      WYYW      ',
    '     OYYYYO     ',
    '    OYYWWYYO    ',
    '    OYYWWYYO    ',
    '     OYYYYO     ',
    '      OYYO      ',
    '       OO       ',
    '                ',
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
    '     BBCCCWW    ',
    '   BBCCCCCCWW   ',
    '  BCCCCCCCCWWW  ',
    '   BBCCCCCCWW   ',
    '     BBCCCWW    ',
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
    '      ORRO      ',
    '     ORRWRRO    ',
    '    ORRWWWRRO   ',
    '    ORRWWWRRO   ',
    '     ORRWRRO    ',
    '      ORRO      ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SPARK_0 = [
    '       W        ',
    '   Y   W   Y    ',
    '    Y  C  Y     ',
    '     OWYWO      ',
    '   Y OWWWO Y    ',
    '  CWWYWWWYWWC   ',
    '   Y OWWWO Y    ',
    '     OWYWO      ',
    '    Y  C  Y     ',
    '   Y   W   Y    ',
    '       W        ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
SPARK_1 = [
    '  C         C   ',
    '       Y        ',
    '    O     O     ',
    '       W        ',
    '  Y         Y   ',
    '      W W       ',
    '  O         O   ',
    '       Y        ',
    '    C     C     ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
    '                ',
]
BOSS_EYE = [
    '      DDDD      ',
    '    DDRRRRDD    ',
    '   DRROOOORRD   ',
    '  DROOYYYYOORD  ',
    '  DROYYWWYYORD  ',
    ' DRROYWDDWYORRD ',
    ' DRROYWDDWYORRD ',
    '  DROYYWWYYORD  ',
    '  DROOYYYYOORD  ',
    '   DRROOOORRD   ',
    '    DDRRRRDD    ',
    '      DDDD      ',
    '                ',
    '                ',
    '                ',
    '                ',
]

# 16x16 tiles ('.' = transparent)
# 1=basalt ground top, 2=deep rock, 3=steel girder, 4=rift conduit pillar,
# 5=boss armor dark, 6=boss armor glow trim, 7=hazard beam, 8=destructible rift crate
TILE_COLORS = {
    'K': (18, 22, 42),     # deep navy shadow
    'D': (38, 48, 78),     # slate armor
    'M': (72, 92, 134),    # steel midtone
    'L': (138, 166, 210),  # bevel highlight
    'C': (56, 224, 248),   # cyan energy conduit
    'B': (28, 120, 200),   # cobalt glow
    'V': (144, 64, 216),   # violet rift core
    'Y': (255, 216, 72),   # warning amber
    'O': (224, 108, 36),   # crate rim
    'R': (220, 52, 88),    # boss armor trim
    'S': (26, 32, 54),     # deep hull
    'W': (236, 248, 255),  # crisp specular
}

TILES = [
    # 1: Ground cap with glowing cyan seam
    [
        'LLLLLLLLLLLLLLLL',
        'LMMMMMMMMMMMMMML',
        'LCCCCCCCCCCCCCCL',
        'DBBBBBBBBBBBBBBD',
        'DDDDDDDDDDDDDDDD',
        'DDKKDDDDKKDDDDDD',
        'DDKKDDDDKKDDKKDD',
        'DDDDDDDDDDDDKKDD',
        'DKDDDDDDDDDDDDDD',
        'DDDDKKDDDDDDKKDD',
        'DDDDKKDDKKDDKKDD',
        'DDDDDDDDKKDDDDDD',
        'DDKKDDDDDDDDDDDD',
        'DDDDDDDDKKDDDDKK',
        'KKKKKKKKKKKKKKKK',
        'KKKKKKKKKKKKKKKK',
    ],
    # 2: Deep canyon rock
    [
        'DDDDDDDDDDDDDDDD',
        'DDMMDDDDDDKKDDDD',
        'DDMMDDDDDDKKDDDD',
        'DDDDDDKKDDDDDDKD',
        'DDDDDDKKDDDDMMMD',
        'KKDDDDDDDDDDMMMD',
        'KKDDMMDDKKDDDDDD',
        'DDDDMMDDKKDDDDDD',
        'DDDDDDDDDDDDKKDD',
        'DDKKDDDDMMDDKKDD',
        'DDKKDDDDMMDDDDDD',
        'DDDDDDDDDDDDDDKD',
        'DDDDKKDDKKDDDDDD',
        'KKKKKKDDKKKKKKDD',
        'KKKKKKKKKKKKKKKK',
        'KKKKKKKKKKKKKKKK',
    ],
    # 3: Floating steel platform girder
    [
        'LLLLLLLLLLLLLLLL',
        'LWWWWWWLLWWWWWWL',
        'LMMMMMMLLMMMMMML',
        'DCCDDCCDDCCDDCCD',
        'DDDDDDDDDDDDDDDD',
        'DMKKDDMKKDDMKKDD',
        'DMMKDDMMKDDMMKDD',
        'KKKKKKKKKKKKKKKK',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
    ],
    # 4: Rift pylon / ceiling pillar
    [
        'KKKKKKKKKKKKKKKK',
        'KDDMMLLLLLLMMDDK',
        'KDDMDDDDDDDDMDDK',
        'KDDMDVVCCVVDMDDK',
        'KDDMDVCCCCVDMDDK',
        'KDDMDVVCCVVDMDDK',
        'KDDMDDDDDDDDMDDK',
        'KDDMMLLLLLLMMDDK',
        'KDDMDDDDDDDDMDDK',
        'KDDMDVVCCVVDMDDK',
        'KDDMDVCCCCVDMDDK',
        'KDDMDVVCCVVDMDDK',
        'KDDMDDDDDDDDMDDK',
        'KDDMMLLLLLLMMDDK',
        'KDDDDDDDDDDDDDDK',
        'KKKKKKKKKKKKKKKK',
    ],
    # 5: Boss hull armor plate
    [
        'SSSSSSSSSSSSSSSS',
        'SDDDDDDDDDDDDDDS',
        'SDMMMDDDDDDMMMDS',
        'SDMLMDDDDDDMLMDS',
        'SDDDDSSSSSSDDDDS',
        'SDDDSSRRRRSSDDDS',
        'SDDDSRMMMMRSDDDS',
        'SDDDSRMMMMRSDDDS',
        'SDDDSSRRRRSSDDDS',
        'SDDDDSSSSSSDDDDS',
        'SDMLMDDDDDDMLMDS',
        'SDMMMDDDDDDMMMDS',
        'SDDDDDDDDDDDDDDS',
        'SKKKKKKKKKKKKKKS',
        'SSSSSSSSSSSSSSSS',
        'SSSSSSSSSSSSSSSS',
    ],
    # 6: Boss conduit / reactor rib
    [
        'KKKKKKKKKKKKKKKK',
        'KRRRRRRRRRRRRRRK',
        'KROOOOOOOOOOOORK',
        'KRYWWWWWWWWWWYRK',
        'KROOOOOOOOOOOORK',
        'KRRRRRRRRRRRRRRK',
        'KDDDDDDDDDDDDDDK',
        'KDDVVVCCCCVVVDDK',
        'KDDVVCCCCVVVVDDK',
        'KDDDDDDDDDDDDDDK',
        'KRRRRRRRRRRRRRRK',
        'KROOOOOOOOOOOORK',
        'KRYWWWWWWWWWWYRK',
        'KROOOOOOOOOOOORK',
        'KRRRRRRRRRRRRRRK',
        'KKKKKKKKKKKKKKKK',
    ],
    # 7: Hazard arch / ceiling trim
    [
        'KKKKKKKKKKKKKKKK',
        'KYYYYKKKYYYYKKKY',
        'KKYYYYKKKYYYYKKK',
        'KKKYYYYKKKYYYYKK',
        'DDDDDDDDDDDDDDDD',
        'MMMMMMMMMMMMMMMM',
        'LLLLLLLLLLLLLLLL',
        'DDDDDDDDDDDDDDDD',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
        '................',
    ],
    # 8: Destructible Rift Energy Crate (removed via map_set on SCRIPT_MAP ports!)
    [
        'OOOOOOOOOOOOOOOO',
        'OYYYYYYYYYYYYYYO',
        'OYDDKKKKKKKKDDYO',
        'OYDKVVVVVVVVKDOO',
        'OYDKVCCCCCCVKDOO',
        'OYDKVCWWWWCVKDOO',
        'OYDKVCWWWWCVKDOO',
        'OYDKVCCCCCCVKDOO',
        'OYDKVVVVVVVVKDOO',
        'OYDDKKKKKKKKDDYO',
        'OYYYYYYYYYYYYYYO',
        'ODDOOOOOOOOOODDO',
        'OYOCCCCCCCCCCOYO',
        'OYYYYYYYYYYYYYYO',
        'OOOOOOOOOOOOOOOO',
        'KKKKKKKKKKKKKKKK',
    ],
]


def make_sky_far(path: Path, width: int = 320, height: int = 240):
    """Seamlessly tiling full-frame sky background (320x240 so plat_console.c
    draws it BEHIND the tilemap on all 32/64-bit consoles with zero occlusion)."""
    rows = []
    tau = 2.0 * math.pi
    for y in range(height):
        t = y / max(1, height - 1)
        # Continuous smooth twilight gradient: deep indigo -> plum -> dusk teal
        r = int(10 + 38 * math.sin(min(1.0, t * 1.1) * math.pi * 0.65))
        g = int(12 + 64 * (t ** 1.5))
        b = int(34 + 98 * (t ** 0.9))
        neb_env = max(0.0, math.sin(max(0.0, min(1.0, (t - 0.05) / 0.85)) * math.pi))
        row = []
        for x in range(width):
            ang = tau * x / width
            n1 = 0.5 + 0.5 * math.sin(ang * 2.0 + y * 0.055)
            n2 = 0.5 + 0.5 * math.cos(ang * 3.0 - y * 0.036 + 1.1)
            glow = (n1 * n2) ** 2.1 * neb_env
            rr = min(255, int(r + 68 * glow))
            gg = min(255, int(g + 24 * glow))
            bb = min(255, int(b + 88 * glow))
            # Crisp deterministic starfield
            h = (x * 73856093 ^ y * 19349663) & 0x3FF
            if t < 0.88 and h == 0:
                rr, gg, bb = 248, 252, 255
            elif t < 0.80 and h == 7:
                rr, gg, bb = 136, 224, 255
            elif t < 0.72 and h == 19:
                rr, gg, bb = 216, 168, 255
            # Large shaded planet (upper right) with subtle atmospheric rim
            dx, dy = x - 262, y - 50
            dist = math.sqrt(dx * dx + dy * dy)
            if dist <= 22.0:
                shade = (dx * -0.52 + dy * -0.36) / 22.0
                if shade > 0.08:
                    band = 14 if ((y + dx // 4) % 7 < 3) else 0
                    rr = min(255, 206 + band)
                    gg = min(255, 222 + band)
                    bb = min(255, 250)
                elif shade > -0.18:
                    rr, gg, bb = 128, 148, 202
                else:
                    rr, gg, bb = 48, 58, 104
            elif 22.0 < dist <= 25.0:
                rim = (25.0 - dist) / 3.0 * 0.35
                rr = min(255, int(rr + 120 * rim))
                gg = min(255, int(gg + 180 * rim))
                bb = min(255, int(bb + 255 * rim))
            # Second crimson moon (upper left, clear of centered title text)
            dx2, dy2 = x - 48, y - 34
            d2 = math.sqrt(dx2 * dx2 + dy2 * dy2)
            if d2 <= 9.0:
                s2 = (dx2 * -0.55 + dy2 * -0.35) / 9.0
                if s2 > 0.05:
                    rr, gg, bb = 244, 118, 128
                else:
                    rr, gg, bb = 112, 38, 66
            row.append((rr, gg, bb, 255))
        rows.append(row)
    png(path, rows)


def make_sky_mid(path: Path, width: int = 320, height: int = 240):
    """Seamlessly tiling mid-ground silhouette (320x240 with transparent upper sky
    so sky_far shows cleanly behind the distant ridges and monolith spires)."""
    rows = [[None] * width for _ in range(height)]
    tau = 2.0 * math.pi
    for x in range(width):
        ang = tau * x / width
        h1 = int(172 + 16 * math.sin(ang * 2.0) + 10 * math.cos(ang * 5.0 + 0.6))
        for y in range(max(0, h1), height):
            if y == h1:
                rows[y][x] = (72, 196, 236, 255)
            elif y < h1 + 2:
                rows[y][x] = (38, 70, 122, 255)
            else:
                rows[y][x] = (20, 28, 60, 255)
    # Distant monolith spire peaks with glowing cyan slit windows
    spires = [(34, 136, 14), (118, 150, 12), (206, 128, 16), (288, 142, 12)]
    for sx, top, sw in spires:
        for y in range(top, height):
            for x in range(sx, min(width, sx + sw)):
                if x == sx or x == sx + sw - 1 or y == top:
                    rows[y][x] = (58, 96, 152, 255)
                else:
                    rows[y][x] = (22, 32, 66, 255)
                if (x == sx + sw // 2) and (y > top + 6) and ((y // 5) % 2 == 0):
                    rows[y][x] = (72, 240, 255, 255)
    png(path, rows)


def build_maps():
    # Sector 1: Rift Canyon (40x15 tiles = 640x240 px)
    s1 = blank_map(40, 15, 0)
    # Solid basalt floor on rows 13..14
    rect(s1, 0, 13, 40, 1, 1)
    rect(s1, 0, 14, 40, 1, 2)
    # Subtle low-height canyon step-ups & steel platforms (clear for Player jump!)
    rect(s1, 5, 11, 4, 1, 3)
    rect(s1, 12, 10, 4, 1, 3)
    rect(s1, 19, 11, 5, 1, 3)
    rect(s1, 27, 9, 4, 1, 3)
    rect(s1, 33, 11, 4, 1, 3)
    # Destructible Rift Energy Crates (tile 8) — shootable on SCRIPT_MAP ports!
    put(s1, 9, 12, 8)
    put(s1, 14, 9, 8)
    put(s1, 22, 12, 8)
    put(s1, 29, 8, 8)
    put(s1, 35, 12, 8)
    # Decorative right-side portal gate pylons framing x>=604 exit
    rect(s1, 39, 8, 1, 5, 4)
    # Ceiling accent markers on left & right edges (stay clear of HUD band y=0..15)
    rect(s1, 0, 2, 1, 11, 4)
    tiled_map(ASSETS / 'sector1.json', s1, 'tiles.tsj')

    # Sector 2: Core Sanctum with giant AEGIS COLOSSUS baked into BG (0 sprites!)
    s2 = blank_map(40, 15, 0)
    rect(s2, 0, 13, 40, 1, 1)
    rect(s2, 0, 14, 40, 1, 2)
    # Hazard ceiling beam across the sanctum (below HUD rows!)
    rect(s2, 0, 2, 40, 1, 7)
    rect(s2, 6, 10, 4, 1, 3)
    rect(s2, 15, 9, 5, 1, 3)
    rect(s2, 24, 10, 4, 1, 3)
    # Destructible crates shielding the approach
    put(s2, 11, 12, 8)
    put(s2, 18, 8, 8)
    put(s2, 26, 12, 8)
    # Giant BG-baked AEGIS COLOSSUS torso on the right (cols 31..39, rows 3..12)
    rect(s2, 32, 3, 7, 10, 5)
    rect(s2, 31, 5, 1, 8, 6)
    rect(s2, 39, 3, 1, 10, 4)
    rect(s2, 33, 4, 5, 1, 6)
    rect(s2, 33, 10, 5, 1, 6)
    # Hollow socket around BossEye weak point at (540, 124) -> tile (33..34, 7..8)
    put(s2, 33, 7, 0)
    put(s2, 34, 7, 0)
    put(s2, 33, 8, 0)
    put(s2, 34, 8, 0)
    tiled_map(ASSETS / 'sector2.json', s2, 'tiles.tsj')


def build_audio():
    # Original upbeat sci-fi synth bass + arpeggio theme (.m8t -> .wav)
    theme = [
        (220, 8), (262, 8), (330, 8), (392, 8),
        (330, 8), (262, 8), (247, 8), (294, 8),
        (349, 8), (440, 8), (392, 8), (330, 8),
        (294, 8), (262, 8), (220, 16),
        (196, 8), (247, 8), (294, 8), (392, 8),
        (440, 8), (392, 8), (330, 8), (262, 8),
        (220, 8), (330, 8), (440, 8), (523, 8),
        (494, 8), (440, 8), (330, 16),
    ]
    fire = [(980, 2), (660, 2), (420, 2)]
    hit = [(320, 2), (210, 3), (120, 4)]
    tones(ASSETS / 'theme.m8t', theme, 'Aegis Rift 32-bit original theme')
    tones(ASSETS / 'fire.m8t', fire, 'Plasma bolt SFX')
    tones(ASSETS / 'hit.m8t', hit, 'Impact SFX')
    render_wav(ASSETS / 'theme.m8t', ASSETS / 'theme.wav')
    render_wav(ASSETS / 'fire.m8t', ASSETS / 'fire.wav')
    render_wav(ASSETS / 'hit.m8t', ASSETS / 'hit.wav')


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    bmp(ASSETS / 'player_idle.bmp', PLAYER_IDLE, COL_PLAYER)
    bmp(ASSETS / 'player_boost.bmp', PLAYER_BOOST, COL_PLAYER)
    bmp(ASSETS / 'player_jump.bmp', PLAYER_JUMP, COL_PLAYER)
    bmp(ASSETS / 'rover1.bmp', ROVER_1, COL_ROVER)
    bmp(ASSETS / 'rover2.bmp', ROVER_2, COL_ROVER)
    bmp(ASSETS / 'drone1.bmp', DRONE_1, COL_DRONE)
    bmp(ASSETS / 'drone2.bmp', DRONE_2, COL_DRONE)
    bmp(ASSETS / 'shard0.bmp', SHARD_0, COL_SHARD)
    bmp(ASSETS / 'shard1.bmp', SHARD_1, COL_SHARD)
    bmp(ASSETS / 'bullet_p.bmp', BULLET_P, COL_BULLET_P)
    bmp(ASSETS / 'bullet_e.bmp', BULLET_E, COL_BULLET_E)
    bmp(ASSETS / 'spark0.bmp', SPARK_0, COL_SPARK)
    bmp(ASSETS / 'spark1.bmp', SPARK_1, COL_SPARK)
    bmp(ASSETS / 'boss_eye.bmp', BOSS_EYE, COL_BOSS_EYE)

    tile_sheet(ASSETS / 'tiles.png', TILES, TILE_COLORS)
    tileset_json(ASSETS / 'tiles.tsj', 'aegis_tiles', 'tiles.png',
                 len(TILES), solid_ids=(0, 1, 2, 3, 4, 5, 6, 7))

    make_sky_far(ASSETS / 'sky_far.png')
    make_sky_mid(ASSETS / 'sky_mid.png')
    build_maps()
    build_audio()
    print(f'Generated all Aegis Rift 32-bit assets in {ASSETS}')


if __name__ == '__main__':
    main()
