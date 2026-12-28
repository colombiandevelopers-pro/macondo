"""Generate every original resource for Nocturne Keep.

All pixel patterns, tile layouts, maps, painted backdrops and tone lists in
this file are original work written for this example.  No third-party art or
audio is used.

Run:
    python examples/medium/nocturne_keep/make_assets.py
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, png, put, render_wav,
                         script_map_calls, tiled_map, tile_sheet, tileset_json,
                         tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'assets' / 'maps'
CONFIG = HERE / 'config'

# ---------------------------------------------------------------------------
# Palettes
# ---------------------------------------------------------------------------
# The art below uses semantic shade letters, but every console export gets one
# shared 15-colour sprite palette and one 15-colour tile palette (GBA/SNES).
SPRITE_COLORS = {
    '.': MAGENTA, ' ': MAGENTA,
    'K': (14, 10, 24), 'W': (246, 226, 202), 'w': (186, 148, 140),
    'R': (198, 42, 64), 'r': (116, 22, 42), 'B': (50, 62, 116),
    'b': (30, 34, 70), 'Y': (250, 206, 74), 'O': (228, 116, 36),
    'G': (92, 172, 96), 'g': (44, 94, 54), 'P': (134, 62, 162),
    'U': (86, 150, 226), 'N': (246, 242, 226),
}
# Semantic letters folded into the 15 shared opaque colours before writing.
SPRITE_REMAP = {'H': 'b', 'L': 'W', 'l': 'w', 'S': 'w', 's': 'b',
                'u': 'W', 'p': 'b'}
# Game Boy / NGPC use three opaque shades plus transparency per 8x8 tile.
MONO_SPRITE_COLORS = {
    '.': MAGENTA, ' ': MAGENTA, 'K': (85, 85, 85), 'W': (255, 255, 255),
    'w': (170, 170, 170), 'R': (170, 170, 170), 'r': (85, 85, 85),
    'B': (170, 170, 170), 'b': (85, 85, 85), 'Y': (255, 255, 255),
    'O': (170, 170, 170), 'G': (170, 170, 170), 'g': (85, 85, 85),
    'P': (170, 170, 170), 'U': (170, 170, 170), 'N': (255, 255, 255),
}
TILE_COLORS = {
    '.': None, 'K': (16, 12, 26), 'B': (82, 76, 112), 'b': (46, 42, 68),
    'L': (156, 150, 186), 'W': (224, 228, 244), 'Y': (250, 206, 74),
    'O': (228, 116, 36), 'R': (178, 42, 62), 'r': (104, 24, 44),
    'G': (86, 158, 98), 'g': (42, 86, 58), 'U': (64, 144, 176),
    'P': (122, 74, 156),
}
TILE_REMAP = {'T': 'U', 't': 'b', 'u': 'W', 's': 'b', 'C': 'b', 'c': 'b',
              'Z': 'P', 'z': 'r', 'M': 'L', 'S': 'L'}
MONO_TILE_COLORS = {
    '.': None, 'K': (85, 85, 85), 'B': (170, 170, 170), 'b': (85, 85, 85),
    'L': (255, 255, 255), 'Y': (255, 255, 255), 'O': (170, 170, 170),
    'R': (170, 170, 170), 'r': (85, 85, 85), 'G': (170, 170, 170),
    'g': (85, 85, 85), 'W': (255, 255, 255), 'U': (170, 170, 170),
    'P': (170, 170, 170),
}


def remap_rows(rows, mapping):
    return [''.join(mapping.get(ch, ch) for ch in row) for row in rows]

# ---------------------------------------------------------------------------
# Sprites (16x16)
# ---------------------------------------------------------------------------
HERO_TOP = [
    ".....KKKKKK.....",
    "....KbbbbbbK....",
    "...KbbRRRbbbK...",
    "...KbWWWWWbbK...",
    "...KbWKWKWbbK...",
    "...KbWWWWWbbK...",
    "....KwwwwwK.....",
    "...KKbRRRbKK....",
    "..KBBbYYYbBBK...",
    ".KBBBBbRbBBBBK..",
    ".KBBbBBRBBbBBK..",
    ".KbKbBRRRBbKbK..",
    "..KKbBYYYBbKK...",
    "...KbbR.RbbK....",
]
HERO_LEGS = {
    'idle': ["...KbbK..KbbK...", "...KKKK..KKKK..."],
    'walk1': [".KbbK.....KbbK..", ".KKKK.....KKKK.."],
    'walk2': ["....KbbKKbbK....", "....KKKKKKKK...."],
    'jump': ["..KbbKKKK..KK...", "..KKK....KbbK..."],
}
HERO_ATTACK = [
    ".....KKKKKK.....",
    "....KbbbbbbK....",
    "...KbbRRRbbbK...",
    "...KbWWWWWbbK...",
    "...KbWKWKWbbK...",
    "...KbWWWWWbbK...",
    "....KwwwwwK.....",
    "...KKbRRRbKK....",
    "..KBBbYYYbBBKK..",
    ".KBBBBbRbBBBRWK.",
    ".KBBbBBRBBBYOYWK",
    ".KbKbBRRRBBKKKK.",
    "..KKbBYYYBbK....",
    "...KbbR.RbbK....",
    "...KbbK..KbbK...",
    "...KKKK..KKKK...",
]
# Straight horizontal lash aligned with the attack pose's hand row (row 10).
# Morning-star tip with bright gold/white glint and metallic chain links.
WHIP_TIP = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "............KK..",
    "...........KYYK.",
    "KKKKKKKKKKKYWWYK",
    "wYKwYKwYKwKYWWOK",
    "KKKKKKKKKKKYOOYK",
    "...........KYYK.",
    "............KK..",
    "................",
]
WHIP_CHAIN = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "KKKKKKKKKKKKKKKK",
    "wYKwYKwYKwYKwYKw",
    "KKKKKKKKKKKKKKKK",
    "................",
    "................",
    "................",
]
BAT1 = [
    ".K............K.",
    "KPK..K....K..KPK",
    "KPPKKPK..KPKKPPK",
    "KPPpPPKKKKPPpPPK",
    ".KPPpPPKRKPPpPK.",
    "..KPPPPWRWPPPPK.",
    "...KPPPKKKPPPK..",
    "....KK..K..KK...",
    "................",
    "................",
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
    ".....K....K.....",
    "....KPK..KPK....",
    "..KKPPKKKKPPKK..",
    ".KPPpPPKRKPPpPK.",
    "KPPpPPPWRWPPPpPK",
    "KPPPPPPKKKPPPPPK",
    ".KPK.KPK.KPK.KPK",
    "..K...K...K...K.",
    "................",
    "................",
    "................",
    "................",
    "................",
]
GHOUL_BODY = [
    "................",
    ".....KKKKK......",
    "....KGGgGGK.....",
    "...KGGGGGGGK....",
    "...KGKGGKGKK....",
    "...KGRGGGRGK....",
    "....KGGKKGK.....",
    "...KKgGGGgKKK...",
    "..KGGgGGgGGGGK..",
    ".KGK.KGGGgKK.K..",
    ".KK..KbBbbK.....",
    ".....KbBBbK.....",
    "....KKbKKbKK....",
]
GHOUL_LEGS = {
    'walk1': ["...KggK..KggK...", "...KGGK..KGGK...", "...KKKK..KKKK..."],
    'walk2': ["..KggK...KggK...", "..KGGK....KGGK..", "..KKKK....KKKK.."],
}
SKELETON = [
    ".....KKKKK......",
    "....KNNNNNK.....",
    "...KNNNNNNNK....",
    "...KNKNNKNKK....",
    "...KNNNNNNNK....",
    "....KNKNNKK.....",
    ".....KKKKK......",
    "...KK.KNN.KK....",
    "..KNKKNNNNKKNK..",
    "..K.KNNKKNNK.K..",
    "....KNKNNKNK....",
    ".....KNNNNK.....",
    "....K.KKKK.K....",
    "....KNK..KNK....",
    "...KNNK..KNNK...",
    "...KKKK..KKKK...",
]
BONE = [
    "................",
    "................",
    "................",
    "..........KKK...",
    ".........KNNNK..",
    "........KNNNNNK.",
    "........KNNNNNK.",
    ".......KNNNNKK..",
    "......KNNNK.....",
    ".....KNNNK......",
    "..KKKNNNK.......",
    ".KNNNNNK........",
    ".KNNNNNK........",
    "..KNNNK.........",
    "...KKK..........",
    "................",
]
CANDLE = [
    "................",
    ".......YY.......",
    "......YWWY......",
    "......YOOY......",
    ".......OO.......",
    ".......KK.......",
    "......KNNK......",
    "......KNNK......",
    ".....KNNNNK.....",
    "....KKYYYYKK....",
    "...KYYOYYOYYK...",
    ".....KYYYYK.....",
    "......KYYK......",
    ".....KYOOYK.....",
    "...KKYYYYYYKK...",
    "...KKKKKKKKKK...",
]
CANDLE_RELIC = [
    "................",
    ".......UU.......",
    "......UWWU......",
    "......UUUU......",
    ".......UU.......",
    ".......KK.......",
    "......KNNK......",
    "......KNNK......",
    ".....KNNNNK.....",
    "....KKYYYYKK....",
    "...KYYUYYUYYK...",
    ".....KYYYYK.....",
    "......KYYK......",
    ".....KYOOYK.....",
    "...KKYYYYYYKK...",
    "...KKKKKKKKKK...",
]
HEART = [
    "................",
    "................",
    "...KKKK..KKKK...",
    "..KRRRRKKRRRRK..",
    ".KRRWWRRRRRRRRK.",
    ".KRRWRRRRRRRrrK.",
    ".KRRRRRRRRRRrrK.",
    ".KRRRRRRRRRrrK..",
    "..KRRRRRRRRrrK..",
    "...KRRRRRRrrK...",
    "....KRRRRrrK....",
    ".....KRRrrK.....",
    "......KrrK......",
    ".......KK.......",
    "................",
    "................",
]
POTION = [
    "................",
    "......KKKK......",
    "......KYYK......",
    "......KOOK......",
    ".....KKNNKK.....",
    "....KNGGGGNK....",
    "...KNGWGGGGNK...",
    "...KNGGGGGGgK...",
    "...KNGGGGGGgK...",
    "...KNGGGGGggK...",
    "....KNGGGggK....",
    ".....KYYYYK.....",
    "......KKKK......",
    "................",
    "................",
    "................",
]
DAGGER = [
    "................",
    "................",
    "................",
    "................",
    ".....KK.........",
    "....KYYK.KKKK...",
    ".KKKKYYKKNNNNKK.",
    "KYYYYYYKWWWWWWWK",
    ".KKKKYYKKNNNNKK.",
    "....KYYK.KKKK...",
    ".....KK.........",
    "................",
    "................",
    "................",
    "................",
    "................",
]
AXE = [
    "................",
    "...KKK.KK.KKK...",
    "..KNNNKKKKNNNK..",
    ".KNWWWKYYKWWWNK.",
    ".KNWWWKYYKWWWNK.",
    ".KNNNNKYYKNNNNK.",
    "..KwwWKYYKWwwK..",
    "...KK.KYYK.KK...",
    "......KOYK......",
    "......KOYK......",
    "......KOYK......",
    "......KOYK......",
    "......KYYK......",
    ".......KK.......",
    "................",
    "................",
]
HOLY = [
    "................",
    "......KKKK......",
    "......KYYK......",
    ".......KK.......",
    ".....KKNNKK.....",
    "....KNUWWUNK....",
    "...KNUUWUUUNK...",
    "...KNUUUUUUNK...",
    "...KNUUbUUUNK...",
    "...KNUUUUUUNK...",
    "....KNUUUUbK....",
    ".....KKKKKK.....",
    "................",
    "................",
    "................",
    "................",
]
FLAME = [
    "................",
    "................",
    ".......K........",
    "......KUK.......",
    ".....KUUUK..K...",
    "....KUWWWU.KUK..",
    "...KUUWWWUKUUUK.",
    "...KUWWWWWUUUUUK",
    "..KUUWWWWWUWWWUK",
    "..KUUWWWWWWWWWUK",
    "..KUUUUWWWWUUUUK",
    "...KUUUUUUUUUUK.",
    "....KbbUUUUbbK..",
    ".....KKKKKKKK...",
    "................",
    "................",
]
ROSARY = [
    "................",
    "......KKKK......",
    "......KYYK......",
    "......KYWK......",
    "...KKKKYYKKKK...",
    "..KYYYYWWYYYYK..",
    "..KYYOYRRYYYYK..",
    "...KKKKYYKKKK...",
    "......KYYK......",
    "......KYOK......",
    "......KYYK......",
    "......KYOK......",
    "......KYYK......",
    "......KKKK......",
    "................",
    "................",
]
CREST = [
    "................",
    "...KKKKKKKKKK...",
    "..KYYYYYYYYYYK..",
    ".KYYOOKWWKOOYYK.",
    ".KYYKUUUUUUKYYK.",
    ".KYYKUUWWUUKYYK.",
    ".KYYKUUWWUUKYYK.",
    ".KYYKUUUUUUKYYK.",
    "..KYYKUUUUKYYK..",
    "...KYYKUUKYYK...",
    "....KYYKKYYK....",
    ".....KYYYYK.....",
    "......KYYK......",
    ".......KK.......",
    "................",
    "................",
]
BOSS = [
    ".KK..........KK.",
    "KYYK..KKKK..KYYK",
    "KYYYKKYYYYKKYYYK",
    ".KYYYRbbbbRYYYK.",
    "..KKKbRRRRbKKK..",
    "...KbKRRRRKbK...",
    "..KbbKRKKRKbbK..",
    ".KBBbbKKKKbbBBK.",
    "KBBbBBYYYYBBbBBK",
    "KBBbBBYWWYBBbBBK",
    "KBBbBBYYYYBBbBBK",
    ".KBBbBBbbBBbBBK.",
    "..KKbBbbbbBbKK..",
    "..KbKbKbbKbKbK..",
    "...K..KYYK..K...",
    ".......KK.......",
]
BOSS2 = [
    ".KK..........KK.",
    "KYYK..KKKK..KYYK",
    "KWRRKKYYYYKKRRWK",
    ".KRRRPRRRRPRRRK.",
    "..KKKPRRRRPXXX..".replace('X', 'K'),
    "...KPKWYYWKPK...",
    "..KPPKRKKRKPPK..",
    ".KPRPPKKKKPPRPK.",
    "KPPpPPRWWRPPpPPK",
    "KPPpPPWWWWPPpPPK",
    "KPPpPPRWWRPPpPPK",
    ".KPPpPPRRPPpPPK.",
    "..KKpPPRRPPpKK..",
    "..KpKpKPPKpKpK..",
    "...K..KYYK..K...",
    ".......KK.......",
]
WRAITH1 = [
    "................",
    ".....KKKKKK.....",
    "....KbbbbbbK....",
    "...KbbPPPPbbK...",
    "...KbKKKKKKbK...",
    "...KbKUUUUKbK...",
    "...KbKUKKUKbK...",
    "...KbbKKKKbbK...",
    "..KbbPPbbPPbbK..",
    ".KbbPPbbbbPPbbK.",
    ".KbbPPPPPPPPbbK.",
    "..KbbPPbbPPbbK..",
    "...KbbPPPPbbK...",
    "...KbKbbbbKbK...",
    "....K..KK..K....",
    "................",
]
WRAITH2 = [
    "................",
    ".....KKKKKK.....",
    "....KbbbbbbK....",
    "...KbbPPPPbbK...",
    "...KbKKKKKKbK...",
    "...KbKWWWWKbK...",
    "...KbKUKKUKbK...",
    "...KbbKKKKbbK...",
    ".KKbbPPbbPPbbKK.",
    "KbbPPbbbbbbPPbbK",
    "KbbPPPPPPPPPPbbK",
    ".KbbPPbbbbPPbbK.",
    "..KbbPPPPPPbbK..",
    "...KbK.KK.KbK...",
    "..K....K.....K..",
    "................",
]
SPRITES = {
    'hero_idle.bmp': HERO_TOP + HERO_LEGS['idle'],
    'hero_walk1.bmp': HERO_TOP + HERO_LEGS['walk1'],
    'hero_walk2.bmp': HERO_TOP + HERO_LEGS['walk2'],
    'hero_jump.bmp': HERO_TOP + HERO_LEGS['jump'],
    'hero_attack.bmp': HERO_ATTACK,
    'whip.bmp': WHIP_TIP,
    'whip_chain.bmp': WHIP_CHAIN,
    'bat1.bmp': BAT1,
    'bat2.bmp': BAT2,
    'ghoul1.bmp': GHOUL_BODY + GHOUL_LEGS['walk1'],
    'ghoul2.bmp': GHOUL_BODY + GHOUL_LEGS['walk2'],
    'skeleton.bmp': SKELETON,
    'bone.bmp': BONE,
    'candle.bmp': CANDLE,
    'candle_relic.bmp': CANDLE_RELIC,
    'heart.bmp': HEART,
    'potion.bmp': POTION,
    'dagger.bmp': DAGGER,
    'axe.bmp': AXE,
    'holy.bmp': HOLY,
    'flame.bmp': FLAME,
    'rosary.bmp': ROSARY,
    'crest.bmp': CREST,
    'boss.bmp': BOSS,
    'boss2.bmp': BOSS2,
    'wraith1.bmp': WRAITH1,
    'wraith2.bmp': WRAITH2,
}
assert all(len(v) == 16 and all(len(r) == 16 for r in v) for v in SPRITES.values())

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


def marble_top():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y == 0:
                ch = 'L'
            elif y == 1:
                ch = 'M' if x % 5 == 1 else 'L'
            elif y == 2:
                ch = 'W'
            elif y == 3:
                ch = 'K'
            elif y in (8, 9):
                ch = 'K' if y == 8 else 'b'
            elif (x + (8 if y >= 9 else 0)) % 16 == 15:
                ch = 'K'
            elif y == 4:
                ch = 'L'
            elif y == 10:
                ch = 'B'
            elif (x * 7 + y * 5) % 23 == 0:
                ch = 's'
            elif (x * 3 + y * 11) % 19 == 0:
                ch = 'L'
            else:
                ch = 'B' if y < 8 else 'b'
            row += ch
        rows.append(row)
    return rows


def dark_wall(base='b', dark='K', light='s'):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y % 8 == 6 or (x + (8 if (y // 8) % 2 else 0)) % 16 == 14:
                ch = dark
            elif (x * 11 + y * 5) % 29 == 0:
                ch = light
            elif (x * 5 + y * 7) % 31 == 0:
                ch = 'G' if (x + y) % 2 else 'g'
            else:
                ch = base
            row += ch
        rows.append(row)
    return rows


def pillar(light='L', base='S', shade='b'):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y in (0, 15):
                ch = 'K'
            elif x in (0, 15):
                ch = 'K'
            elif x in (1, 14):
                ch = light
            elif x in (2, 13):
                ch = base
            elif x in (4, 5, 10, 11):
                ch = shade
            elif x in (7, 8):
                ch = light
            else:
                ch = base if x < 8 else 'B'
            row += ch
        rows.append(row)
    return rows


def gothic_window():
    return [
        "......KKKK......",
        ".....KSSSSK.....",
        "....KSSKKSSK....",
        "...KSSKuuKSSK...",
        "...KSKuMMuKSK...",
        "..KSSKMMMMKSSK..",
        "..KSSKMWMMKSSK..",
        "..KSSKMMMMKSSK..",
        "..KSSKMMMMKSSK..",
        "..KSSKMWMMKSSK..",
        "..KSSKMMMMKSSK..",
        "..KSSKKKKKKSSK..",
        "..KSSSSSSSSSSK..",
        "..KBBBBBBBBBBK..",
        "..KKKKKKKKKKKK..",
        "................",
    ]


def torch():
    return [
        "................",
        ".......YY.......",
        "......YOOY......",
        ".....YOYOOY.....",
        ".....YOYYOY.....",
        "......YOOY......",
        ".......YY.......",
        ".......KK.......",
        "......KSSK......",
        ".....KSSSSK.....",
        "......KSSK......",
        ".......KK.......",
        ".......SS.......",
        "......KSSK......",
        ".....KSSSSK.....",
        ".....KKKKKK.....",
    ]


def platform():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y == 0:
                ch = 'L'
            elif y == 1:
                ch = 'M' if x % 5 == 1 else 'L'
            elif y == 2:
                ch = 'S' if x % 3 else 'B'
            elif y == 3:
                ch = 'Y' if x % 4 < 2 else 'O'
            elif y == 4:
                ch = 'K'
            elif y == 5:
                ch = 'B'
            elif x in (2, 3, 12, 13) and y < 11:
                ch = 'b'
            elif x in (3, 12) and y < 13:
                ch = 'K'
            elif y == 11 and x in (2, 13):
                ch = 'K'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def altar():
    return [
        "................",
        "................",
        ".....K....K.....",
        "....KYK..KYK....",
        "....KYK..KYK....",
        ".....K....K.....",
        ".....KKKKKK.....",
        "....KYYYYYYK....",
        "....KYOYYOYK....",
        ".....KYYYYK.....",
        "......KYYK......",
        ".....KSSSSK.....",
        "....KSSSSSSK....",
        "...KKSSSSSSKK...",
        "..KBBBBBBBBBBK..",
        "..KKKKKKKKKKKK..",
    ]


def banner():
    return [
        "....KKKKKKKK....",
        "....KYYYYYYK....",
        "....KRRRRRRK....",
        "....KRrRRrRK....",
        "....KRRYYRRK....",
        "....KRRYYRRK....",
        "....KRRRRRRK....",
        "....KRrRRrRK....",
        "....KRRRRRRK....",
        "....KRRRRRRK....",
        "....KRYRRYRK....",
        "....KRRRRRRK....",
        "....KRRKKRRK....",
        "....KRK..KRK....",
        "....KK....KK....",
        "................",
    ]


def crypt_top():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y == 0:
                ch = 'u' if (x * 3) % 7 == 0 else 'T'
            elif y == 1:
                ch = 'T' if (x * 5) % 6 else 'u'
            elif y == 2:
                ch = 't'
            elif y == 3:
                ch = 'K'
            elif y in (8, 9):
                ch = 'K' if y == 8 else 'c'
            elif (x + (8 if y >= 9 else 0)) % 16 == 15:
                ch = 'K'
            elif y == 4:
                ch = 'T'
            elif (x * 7 + y * 5) % 23 == 0:
                ch = 'g'
            elif (x * 3 + y * 11) % 19 == 0:
                ch = 't'
            else:
                ch = 'c' if y < 8 else 't'
            row += ch
        rows.append(row)
    return rows


def crypt_fill():
    return brick('t', 'c', 'T', 'K')


def crypt_wall():
    return dark_wall('c', 'K', 't')


def crypt_pillar():
    return pillar('T', 't', 'c')


def crypt_window():
    return [
        "......KKKK......",
        ".....KSSSSK.....",
        "....KSSKKSSK....",
        "...KSSKTTKSSK...",
        "...KSKTuUTKSK...",
        "..KSSKTuUTKSSK..",
        "..KSSKTuUTKSSK..",
        "..KSSKTTTTKSSK..",
        "..KSSKTuuTKSSK..",
        "..KSSKTuuTKSSK..",
        "..KSSKTTTTKSSK..",
        "..KSSKKKKKKSSK..",
        "..KSSSSSSSSSSK..",
        "..KccccccccccK..",
        "..KKKKKKKKKKKK..",
        "................",
    ]


def crypt_banner():
    return [
        "....KKKKKKKK....",
        "....KTTTTTTK....",
        "....KtTTTTtK....",
        "....KTtZZtTK....",
        "....KTTuuTTK....",
        "....KTTuuTTK....",
        "....KTtZZtTK....",
        "....KTtTTtTK....",
        "....KTTTTTTK....",
        "....KtTTTTtK....",
        "....KTtTTtTK....",
        "....KTTttTTK....",
        "....KTTKKTTK....",
        "....KTK..KTK....",
        "....KK....KK....",
        "................",
    ]


def chandelier():
    return [
        ".......KK.......",
        ".......KK.......",
        "..KKKKKKKKKKKK..",
        ".KYYYYYYYYYYYYK.",
        "..KYYOYYYYOYYK..",
        "...Y..Y..Y..Y...",
        "...O..O..O..O...",
        "...Y..Y..Y..Y...",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
    ]


def statue():
    return [
        ".......KK.......",
        "......KSSK......",
        ".....KSSSSK.....",
        "..KK.KSSSSK.KK..",
        ".KSSKKSSSSKKSSK.",
        ".KSSSKSSSSKSSSK.",
        "..KSSKSSSSKSSK..",
        "...KKKSSSSKKK...",
        ".....KSSSSK.....",
        "....KSSSSSSK....",
        "....KSsSSsSK....",
        "....KSSSSSSK....",
        "...KKSSSSSSKK...",
        "..KBBBBBBBBBBK..",
        "..KBBBBBBBBBBK..",
        "..KKKKKKKKKKKK..",
    ]


def chains():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            ch = '.'
            if 4 <= x <= 6:
                m = y % 4
                if m in (0, 1):
                    ch = 'K' if x in (4, 6) else 'S'
                elif m == 2 and x == 5:
                    ch = 'S'
            elif 10 <= x <= 12:
                m = (y + 2) % 4
                if m in (0, 1):
                    ch = 'K' if x in (10, 12) else 'S'
                elif m == 2 and x == 11:
                    ch = 'S'
            row += ch
        rows.append(row)
    return rows


def tomb():
    return [
        "KKKKKKKKKKKKKKKK",
        "KSSSSSSSSSSSSSSK",
        "KSSSSSSYYYYSSSSK",
        "KSSSSSSYSSYSSSSK",
        "KSSSSSSSYYSSSSSK",
        "KSSSSSSSYYSSSSSK",
        "KSSSSSSSYYSSSSSK",
        "KSSSSSSSYYSSSSSK",
        "KSSSSSSSSSSSSSSK",
        "KSsSSSSSSSSSSsSK",
        "KSSSSSSSSSSSSSSK",
        "KsSSSSSSSSSSSSsK",
        "KBBBBBBBBBBBBBBK",
        "KBBBBBBBBBBBBBBK",
        "KbbbbbbbbbbbbbbK",
        "KKKKKKKKKKKKKKKK",
    ]


def rose_window():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            dx, dy = x - 7.5, y - 7.5
            r2 = dx * dx + dy * dy
            if r2 > 62:
                ch = '.'
            elif r2 > 48:
                ch = 'K' if r2 > 56 else 'S'
            elif r2 > 32:
                ch = 'Z' if (x + y) % 4 < 2 else 'U'
            elif r2 > 15:
                ch = 'R' if (x - y) % 3 == 0 else ('Y' if (x + y) % 3 == 0 else 'u')
            elif r2 > 4:
                ch = 'M'
            else:
                ch = 'Y'
            row += ch
        rows.append(row)
    return rows


TILES_RAW = [
    marble_top(), brick(), dark_wall(), pillar(), gothic_window(), torch(),
    platform(), altar(), banner(), crypt_top(), crypt_fill(), crypt_wall(),
    crypt_pillar(), crypt_window(), crypt_banner(), chandelier(), statue(),
    chains(), tomb(), rose_window(),
]
assert all(len(t) == 16 and all(len(r) == 16 for r in t) for t in TILES_RAW)
TILES = [remap_rows(tile, TILE_REMAP) for tile in TILES_RAW]
TILE_NAMES = [
    'MarbleTop', 'MarbleFill', 'StoneWall', 'MarblePillar', 'GothicWindow',
    'Torch', 'Platform', 'Altar', 'Banner', 'CryptTop', 'CryptFill',
    'CryptWall', 'CryptPillar', 'CryptWindow', 'CryptBanner', 'Chandelier',
    'Statue', 'Chains', 'Tomb', 'RoseWindow',
]
SOLID = {0, 1, 2, 3, 6, 9, 10, 11, 12, 18}
# SMS/GG mirror sprites in a shared 256-tile table, leaving room for a compact
# 16-tile keep sheet (same layouts and solids, folded decoration variants).
COMPACT_TILE_MAP = {
    0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7, 8: 8, 9: 9, 10: 10,
    11: 2, 12: 3, 13: 14, 14: 15, 15: 12, 16: 13, 17: 13, 18: 11, 19: 13,
}
COMPACT_TILE_ORDER = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 18, 15, 16, 13, 14)
COMPACT_SOLID = {0, 1, 2, 3, 6, 9, 10, 11}

(T_MARBLE_TOP, T_MARBLE_FILL, T_STONE_WALL, T_PILLAR, T_WINDOW, T_TORCH,
 T_PLATFORM, T_ALTAR, T_BANNER, T_CRYPT_TOP, T_CRYPT_FILL, T_CRYPT_WALL,
 T_CRYPT_PILLAR, T_CRYPT_WINDOW, T_CRYPT_BANNER, T_CHANDELIER, T_STATUE,
 T_CHAINS, T_TOMB, T_ROSE) = range(20)


# ---------------------------------------------------------------------------
# SNES flat-motif tiles (pre-rasterised into 384 8x8 VRAM tiles)
# ---------------------------------------------------------------------------
def flat_tile(fill, accent, motif, extra='.'):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            u, v = x % 8, y % 8
            ch = fill
            if motif == 'floor':
                ch = accent if v in (0, 7) or u == 7 else fill
            elif motif == 'brick':
                ch = accent if (v in (0, 7) or u in (0, 7)) else fill
            elif motif == 'pillar':
                ch = accent if u in (0, 1, 6, 7) else fill
            elif motif == 'window':
                ch = extra if (2 <= u <= 5 and 2 <= v <= 5) else (accent if (u in (0, 7) or v in (0, 7)) else fill)
            elif motif == 'torch':
                ch = accent if (3 <= u <= 4 and 1 <= v <= 4) else (extra if (3 <= u <= 4 and 5 <= v <= 6) else fill)
            elif motif == 'platform':
                ch = accent if v < 3 else (extra if (u < 2 and v < 6) else fill)
            elif motif == 'altar':
                ch = accent if (2 <= u <= 5 and 4 <= v <= 6) else fill
            elif motif == 'banner':
                ch = accent if (2 <= u <= 5 and 1 <= v <= 6) else fill
            elif motif == 'moon':
                ch = accent if (u - 3.5) ** 2 + (v - 3.5) ** 2 < 10 else fill
            elif motif == 'chandelier':
                ch = accent if (v in (2, 3) and 1 <= u <= 6) or (u in (2, 5) and 4 <= v <= 5) else fill
            elif motif == 'statue':
                ch = accent if (3 <= u <= 4 and 1 <= v <= 5) else fill
            elif motif == 'chains':
                ch = accent if (u in (2, 5) and v % 2 == 0) else fill
            elif motif == 'tomb':
                ch = accent if v == 0 or (u in (0, 7)) else fill
            elif motif == 'rose':
                ch = accent if (u - 3.5) ** 2 + (v - 3.5) ** 2 < 9 else fill
            elif motif == 'ground':
                ch = accent if v < 2 else fill
            row += ch
        rows.append(row)
    return rows


SNES_TILES = [remap_rows(tile, TILE_REMAP) for tile in [
    flat_tile('B', 'K', 'floor'), flat_tile('B', 'K', 'brick'),
    flat_tile('b', 'K', 'brick'), flat_tile('S', 'K', 'pillar'),
    flat_tile('b', 'U', 'window', 'K'), flat_tile('.', 'O', 'torch', 'K'),
    flat_tile('B', 'L', 'platform', 'K'), flat_tile('.', 'Y', 'altar'),
    flat_tile('.', 'R', 'banner'), flat_tile('c', 'T', 'floor'),
    flat_tile('t', 'K', 'brick'), flat_tile('c', 'K', 'brick'),
    flat_tile('t', 'K', 'pillar'), flat_tile('.', 'T', 'window', 'K'),
    flat_tile('.', 'Z', 'banner'), flat_tile('.', 'Y', 'chandelier'),
    flat_tile('.', 'S', 'statue'), flat_tile('.', 'S', 'chains'),
    flat_tile('c', 'K', 'tomb'), flat_tile('.', 'z', 'rose'),
]]


def gid(tile_index):
    return tile_index + 1


def compact_map(data):
    return [COMPACT_TILE_MAP[value - 1] + 1 if value else 0 for value in data]


def solids_for(data):
    result = set()
    for y in range(15):
        for x in range(40):
            value = data[y * 40 + x]
            if value and (value - 1) in SOLID:
                result.add((x, y))
    return result


# ---------------------------------------------------------------------------
# Maps (40 x 15 cells; columns 0..19 are the first half, 20..39 the second)
# ---------------------------------------------------------------------------
def level_1_map():
    """Marble Hall: reachable platforms, banners, statues and rose window."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_MARBLE_TOP))
        put(data, x, 14, gid(T_MARBLE_FILL))
    for y in range(3, 13):
        put(data, 0, y, gid(T_PILLAR))
        put(data, 39, y, gid(T_STONE_WALL))

    # Reachable stepping platforms: +/-2 columns and up to 3 rows per jump.
    for row, x0, x1 in ((10, 3, 6), (10, 9, 11), (8, 13, 15), (10, 18, 21),
                        (8, 24, 26), (10, 29, 32), (11, 35, 37)):
        for x in range(x0, x1 + 1):
            put(data, x, row, gid(T_PLATFORM))

    for x, y in ((4, 4), (15, 4), (26, 4), (36, 5)):
        put(data, x, y, gid(T_WINDOW))
    put(data, 20, 4, gid(T_ROSE))
    for x, y in ((11, 4), (23, 4)):
        put(data, x, y, gid(T_CHANDELIER))
    for x, y in ((9, 5), (29, 5), (33, 6)):
        put(data, x, y, gid(T_BANNER))
    for x, y in ((2, 6), (7, 7), (13, 6), (18, 7), (24, 7), (38, 7)):
        put(data, x, y, gid(T_TORCH))
    for x in (8, 17, 27, 38):
        put(data, x, 12, gid(T_STATUE))
    for x in (12, 31):
        put(data, x, 12, gid(T_ALTAR))
    return data


def level_2_map():
    """Sunken Crypt: wet stone, chains, tombs and crypt windows."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_CRYPT_TOP))
        put(data, x, 14, gid(T_CRYPT_FILL))
    for y in range(3, 13):
        put(data, 0, y, gid(T_CRYPT_WALL))
        put(data, 39, y, gid(T_CRYPT_WALL))

    for row, x0, x1 in ((11, 3, 5), (9, 8, 10), (11, 13, 15), (8, 18, 20),
                        (10, 23, 26), (8, 29, 31), (11, 34, 36)):
        for x in range(x0, x1 + 1):
            put(data, x, row, gid(T_PLATFORM))

    for x, y in ((4, 4), (14, 4), (25, 4), (36, 5)):
        put(data, x, y, gid(T_CRYPT_WINDOW))
    put(data, 20, 4, gid(T_ROSE))
    for x, y in ((12, 4), (33, 4)):
        put(data, x, y, gid(T_CHANDELIER))
    for x, y in ((9, 5), (20, 5), (31, 6)):
        put(data, x, y, gid(T_CRYPT_BANNER))
    for x, y in ((7, 4), (17, 4), (27, 4), (38, 6)):
        put(data, x, y, gid(T_CHAINS))
    for x, y in ((2, 6), (11, 7), (22, 6), (30, 7), (37, 8)):
        put(data, x, y, gid(T_TORCH))
    for x in (2, 16, 29, 38):
        put(data, x, 12, gid(T_STATUE))
    for x in (11, 24):
        put(data, x, 12, gid(T_ALTAR))
    for x in (8, 22):
        put(data, x, 12, gid(T_TOMB))
    return data


# ---------------------------------------------------------------------------
# Framebuffer painting helpers for backdrops
# ---------------------------------------------------------------------------
def _blend(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _put(buf, x, y, colour, alpha=255):
    if 0 <= y < len(buf) and 0 <= x < len(buf[0]):
        old = buf[y][x]
        if old is None:
            # Always keep RGBA 4-tuples for alpha buffers (parallax PNGs)
            buf[y][x] = (colour[0], colour[1], colour[2], alpha)
        elif alpha >= 255:
            if len(old) == 4:
                buf[y][x] = (colour[0], colour[1], colour[2], 255)
            else:
                buf[y][x] = colour[:3]
        else:
            new = _blend(old[:3], colour[:3], alpha / 255.0)
            if len(old) == 4:
                buf[y][x] = new + (max(old[3], alpha),)
            else:
                buf[y][x] = new


def _alpha_buf(w, h):
    return [[None] * w for _ in range(h)]


def _disc(buf, cx, cy, radius, colour, alpha=255):
    r2 = radius * radius
    for y in range(max(0, int(cy - radius)), min(len(buf), int(cy + radius) + 1)):
        for x in range(max(0, int(cx - radius)), min(len(buf[0]), int(cx + radius) + 1)):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                _put(buf, x, y, colour, alpha)


def _ellipse(buf, cx, cy, rx, ry, colour, alpha=255):
    for y in range(max(0, int(cy - ry)), min(len(buf), int(cy + ry) + 1)):
        for x in range(max(0, int(cx - rx)), min(len(buf[0]), int(cx + rx) + 1)):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                _put(buf, x, y, colour, alpha)


def _rect(buf, x0, y0, w, h, colour):
    for y in range(max(0, y0), min(len(buf), y0 + h)):
        for x in range(max(0, x0), min(len(buf[0]), x0 + w)):
            _put(buf, x, y, colour)


def _spire(buf, cx, base_y, half_w, height, colour, edge=None):
    """Draw a pointed gothic spire rising upward from base_y."""
    for i in range(height):
        y = base_y - i
        if y < 0:
            break
        half = max(0, int(round(half_w * (1.0 - i / max(1, height - 1)))))
        for x in range(cx - half, cx + half + 1):
            if edge is not None and x >= cx + half - 1 and half > 0:
                _put(buf, x, y, edge)
            else:
                _put(buf, x, y, colour)
    # Finial needle at the apex
    for k in range(1, 5):
        _put(buf, cx, base_y - height - k, edge if edge is not None else colour)


def _stalactite(buf, cx, top_y, half_w, height, colour, rim=None):
    """Draw a jagged stalactite hanging downward from top_y."""
    for i in range(height):
        y = top_y + i
        if y >= len(buf):
            break
        half = max(0, int(round(half_w * (1.0 - i / max(1, height - 1)))))
        for x in range(cx - half, cx + half + 1):
            if rim is not None and x == cx + half and half > 0:
                _put(buf, x, y, rim)
            else:
                _put(buf, x, y, colour)


def _pointed_arch(buf, cx, spring_y, half_span, arch_h, thick, colour, rim):
    """Draw a soaring gothic pointed arch curving UP from spring_y."""
    for dy in range(arch_h + 1):
        y = spring_y - dy
        if y < 0:
            break
        t = dy / max(1, arch_h)
        outer = int(round(half_span * math.sqrt(max(0.0, 1.0 - t * t))))
        inner = max(0, outer - thick)
        for dx in range(-outer, outer + 1):
            adx = abs(dx)
            if inner <= adx <= outer:
                col = rim if adx >= outer - 2 else colour
                _put(buf, cx + dx, y, col)


def _window_grid(buf, x0, y0, cols, rows, sx, sy, colour, lit=()):
    for row in range(rows):
        for col in range(cols):
            if (col, row) in lit:
                _rect(buf, x0 + col * sx, y0 + row * sy, 2, 3, colour)


def _night_backdrop(w, h):
    buf = []
    top, mid, low = (7, 8, 28), (34, 24, 66), (78, 40, 86)
    for y in range(h):
        if y < 150:
            t = y / 150.0
            col = _blend(top, mid, t * 1.5) if t < 0.66 else _blend(mid, low, (t - 0.66) / 0.34)
        else:
            col = _blend(low, (14, 12, 32), min(1.0, (y - 150) / 40.0))
        buf.append([col] * w)
    # stars
    for y in range(4, 146):
        for x in range(w):
            if (x * 37 + y * 91 + (x * y) % 17) % 173 == 0:
                bright = 170 + ((x + y) % 70)
                _put(buf, x, y, (bright, bright, min(255, bright + 20)))
            elif (x * 53 + y * 29) % 397 == 0 and y < 120:
                _put(buf, x, y, (120, 132, 190))
    # halo + moon
    mx, my, mr = int(w * 0.74), int(h * 0.25), 32
    _disc(buf, mx, my, mr + 16, (44, 54, 112), 90)
    _disc(buf, mx, my, mr + 8, (72, 82, 140), 130)
    _disc(buf, mx, my, mr, (238, 232, 204))
    _disc(buf, mx + 6, my + 4, mr - 3, (226, 220, 192), 90)
    for cx, cy, cr in ((-10, -8, 7), (8, -12, 5), (-4, 10, 9), (14, 8, 6), (-17, 4, 4), (2, -20, 3)):
        _disc(buf, mx + cx, my + cy, cr, (204, 198, 174), 200)
        _disc(buf, mx + cx + 2, my + cy + 1, max(1, cr - 3), (186, 180, 160), 180)
    # soft clouds
    for cx, cy, rx, ry in ((40, 92, 62, 7), (120, 112, 74, 8), (236, 104, 66, 7), (296, 84, 42, 5)):
        _ellipse(buf, cx, cy, rx, ry, (48, 42, 92), 120)
        _ellipse(buf, cx + 10, cy + 2, rx - 18, max(2, ry - 4), (72, 56, 108), 95)
    # far mountains
    for x in range(w):
        hgt = 166 + int(12 * math.sin(x / 29.0) + 7 * math.sin(x / 13.0 + 1.4))
        for y in range(hgt, h):
            buf[y][x] = (22, 22, 48) if y < hgt + 18 else (16, 16, 36)
    # main castle silhouette
    dark, edge, glow = (12, 10, 28), (38, 30, 72), (255, 206, 92)
    far_tower, far_edge = (20, 18, 44), (44, 36, 78)
    _rect(buf, 104, 148, 112, 92, dark)
    _rect(buf, 120, 124, 80, 30, dark)
    _rect(buf, 140, 108, 40, 24, dark)
    for tx, tw, ty, th in ((86, 26, 134, 106), (122, 22, 104, 136), (174, 22, 94, 146),
                           (196, 30, 128, 112), (146, 18, 76, 164)):
        _rect(buf, tx, ty, tw, th, dark)
        _spire(buf, tx + tw // 2, ty + 1, tw // 2 + 4, 38, dark, edge)
        _rect(buf, tx + tw - 4, ty, 4, th, edge)
    # battlements
    for x in range(104, 216, 8):
        if not (118 <= x < 146 or 170 <= x < 198):
            _rect(buf, x, 144, 4, 6, dark)
    # flying buttresses
    for bx in (76, 228):
        for step in range(12):
            _rect(buf, bx + (step if bx < 160 else 10 - step), 156 + step * 2, 4, 3, edge)
    # two tall side spires
    _rect(buf, 52, 172, 24, 68, far_tower)
    _rect(buf, 72, 172, 4, 68, far_edge)
    _spire(buf, 64, 173, 15, 58, far_tower, far_edge)
    _rect(buf, 255, 176, 26, 64, far_tower)
    _rect(buf, 277, 176, 4, 64, far_edge)
    _spire(buf, 268, 177, 16, 56, far_tower, far_edge)
    # warm lit gothic windows
    for wx, wy in ((92, 150), (102, 158), (132, 124), (140, 124), (154, 108), (162, 108),
                   (180, 116), (188, 116), (202, 146), (214, 154), (150, 90), (160, 72),
                   (58, 186), (68, 198), (262, 190), (272, 202)):
        _rect(buf, wx, wy, 3, 5, glow)
        _put(buf, wx + 1, wy - 1, glow)
    # warm central rose window
    _disc(buf, 160, 150, 11, (48, 28, 62))
    _disc(buf, 160, 150, 9, (214, 72, 86))
    _disc(buf, 160, 150, 7, (248, 198, 86))
    _disc(buf, 160, 150, 3, (255, 244, 200))
    # low mist bands
    for i in range(14):
        y = 188 + i * 3
        x = (i * 37) % 120
        _ellipse(buf, x + 40, y, 90, 4, (80, 70, 132), 26)
        _ellipse(buf, w - x - 20, y, 100, 4, (70, 60, 120), 22)
    return buf


def _crypt_backdrop(w, h):
    buf = []
    top, mid, low = (5, 16, 26), (16, 48, 58), (8, 18, 28)
    for y in range(h):
        t = y / float(h)
        col = _blend(top, mid, t * 1.8) if t < 0.55 else _blend(mid, low, (t - 0.55) / 0.45)
        buf.append([col] * w)
    # eerie glow behind the vault
    _disc(buf, int(w * 0.5), 128, 110, (26, 78, 84), 70)
    _disc(buf, int(w * 0.5), 128, 70, (40, 104, 108), 65)
    # distant columns and soaring gothic pointed arches
    stone, rim = (12, 30, 42), (30, 64, 78)
    for cx in (26, 96, 214, 292):
        _rect(buf, cx, 44, 22, 180, stone)
        _rect(buf, cx + 17, 44, 5, 180, rim)
        _rect(buf, cx - 5, 42, 32, 8, stone)
        _rect(buf, cx - 5, 42, 32, 2, rim)
        _rect(buf, cx - 4, 190, 30, 12, stone)
    # Upper pointed arches overhead
    _pointed_arch(buf, 72, 74, 42, 48, 9, stone, rim)
    _pointed_arch(buf, 166, 74, 58, 60, 11, stone, rim)
    _pointed_arch(buf, 264, 74, 42, 48, 9, stone, rim)
    # hanging chains
    for cx in (150, 176, 68, 262):
        for y in range(0, 96, 4):
            _put(buf, cx, y, (24, 42, 54))
            _put(buf, cx, y + 1, (24, 42, 54))
            _put(buf, cx, y + 2, (42, 68, 82))
    # stalactites hanging downward from the ceiling
    for i, (cx, hh) in enumerate(((14, 34), (58, 22), (118, 40), (136, 18), (188, 32),
                                 (240, 44), (280, 24), (310, 38))):
        _stalactite(buf, cx, 0, 8, hh, (8, 22, 32), (22, 46, 58))
    # tomb slabs in the lower corners
    slab = (14, 26, 36)
    _rect(buf, 0, 198, 80, 42, slab)
    _rect(buf, 0, 194, 60, 6, (24, 40, 50))
    _rect(buf, w - 74, 202, 74, 38, slab)
    _rect(buf, w - 58, 196, 58, 8, (24, 40, 50))
    # glowing wisps
    for gx, gy, gr in ((58, 138, 3), (124, 112, 2), (206, 152, 3), (278, 106, 2), (164, 176, 2)):
        _disc(buf, gx, gy, gr + 5, (68, 190, 196), 50)
        _disc(buf, gx, gy, gr + 2, (116, 230, 224), 110)
        _disc(buf, gx, gy, gr, (214, 252, 244))
    # water line and glints
    _rect(buf, 0, 212, w, h - 212, (8, 34, 42))
    for i in range(44):
        gx = (i * 53 + 11) % w
        gy = 214 + (i * 7) % 24
        _rect(buf, gx, gy, 8 + (i % 3) * 4, 1, (34, 104, 108))
    # shallow mist
    for i in range(16):
        y = 182 + i * 4
        x = (i * 71) % w
        _ellipse(buf, x, y, 86, 5, (58, 142, 142), 22)
        _ellipse(buf, (x + 170) % w, y + 1, 74, 4, (90, 170, 164), 18)
    return buf


def _write_bmp_pixels(path: Path, pixels):
    height, width = len(pixels), len(pixels[0])
    stride = (width * 3 + 3) & ~3
    body = bytearray()
    for row in reversed(pixels):
        for px in row:
            r, g, b = px[:3]
            body.extend((b, g, r))
        body.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(body), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0,
                          len(body), 2835, 2835, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + body)


def _snes_backdrop(theme: str):
    """Coarse 256x224 scene with few unique 8x8 tiles (SNES BG2 budget)."""
    w, h = 256, 224
    if theme == 'night':
        bands = [(7, 8, 28), (10, 12, 36), (14, 16, 44), (20, 20, 54),
                 (28, 24, 64), (38, 30, 74), (52, 34, 82), (68, 40, 88)]
    else:
        bands = [(5, 16, 26), (8, 24, 34), (12, 36, 46), (18, 50, 60),
                 (24, 66, 72), (18, 52, 60), (12, 34, 44), (8, 20, 30)]
    buf = []
    for y in range(h):
        band = bands[min(len(bands) - 1, (y * len(bands)) // h)]
        buf.append([band] * w)
    if theme == 'night':
        # pixel moon (aligned blocks still stay well under 256 uniques)
        mx, my, mr = 188, 46, 24
        _disc(buf, mx, my, mr + 8, (64, 58, 108))
        _disc(buf, mx, my, mr, (236, 230, 204))
        for cx, cy, cr in ((-7, -5, 5), (6, 4, 7), (-4, 10, 4), (10, -8, 3)):
            _disc(buf, mx + cx, my + cy, cr, (202, 196, 172))
        for i in range(18):
            sx = (i * 47 + 13) % 240 + 4
            sy = (i * 29 + 7) % 96 + 4
            if (sx - mx) ** 2 + (sy - my) ** 2 > (mr + 10) ** 2:
                _put(buf, sx, sy, (206, 214, 244))
        cloud, dark, edge, glow = (50, 44, 94), (12, 10, 28), (34, 28, 62), (255, 206, 92)
        _ellipse(buf, 52, 88, 46, 6, cloud)
        _ellipse(buf, 200, 112, 42, 5, cloud)
        _ellipse(buf, 118, 104, 32, 4, cloud)
        _rect(buf, 88, 144, 88, 80, dark)
        _rect(buf, 104, 128, 56, 24, dark)
        for tx, tw, ty, th in ((72, 22, 138, 86), (112, 18, 112, 112),
                               (162, 18, 106, 118), (186, 24, 134, 90)):
            _rect(buf, tx, ty, tw, th, dark)
            _spire(buf, tx + tw // 2, ty + 1, tw // 2 + 2, 26, dark, edge)
            _rect(buf, tx + tw - 4, ty, 4, th, edge)
        for wx, wy in ((80, 154), (122, 130), (132, 130), (168, 124), (178, 124), (196, 150)):
            _rect(buf, wx, wy, 3, 5, glow)
        _disc(buf, 132, 156, 8, (248, 198, 86))
        _rect(buf, 28, 178, 20, 46, (18, 16, 40))
        _spire(buf, 38, 179, 12, 42, (18, 16, 40), edge)
        _rect(buf, 212, 182, 20, 42, (18, 16, 40))
        _spire(buf, 222, 183, 12, 40, (18, 16, 40), edge)
    else:
        stone, rim, glow = (12, 30, 42), (26, 56, 68), (130, 236, 226)
        for cx in (16, 80, 168, 232):
            _rect(buf, cx, 42, 16, 182, stone)
            _rect(buf, cx + 12, 42, 4, 182, rim)
        _pointed_arch(buf, 52, 62, 32, 38, 7, stone, rim)
        _pointed_arch(buf, 132, 62, 46, 44, 8, stone, rim)
        _pointed_arch(buf, 208, 62, 32, 38, 7, stone, rim)
        _stalactite(buf, 48, 0, 7, 34, (8, 22, 32), rim)
        _stalactite(buf, 116, 0, 6, 24, (8, 22, 32), rim)
        _stalactite(buf, 150, 0, 7, 38, (8, 22, 32), rim)
        _stalactite(buf, 206, 0, 7, 30, (8, 22, 32), rim)
        _rect(buf, 0, 196, 56, 28, (14, 26, 36))
        _rect(buf, w - 56, 200, 56, 24, (14, 26, 36))
        _rect(buf, 0, 212, w, 12, (8, 34, 42))
        for gx, gy in ((46, 132), (128, 108), (190, 150), (230, 104)):
            _disc(buf, gx, gy, 5, (68, 190, 196))
            _disc(buf, gx, gy, 2, (214, 252, 244))
        _ellipse(buf, 64, 180, 54, 6, (44, 116, 120))
        _ellipse(buf, 196, 190, 50, 6, (44, 116, 120))
    return buf


def _strip_clouds():
    w, h = 320, 56
    buf = _alpha_buf(w, h)
    for cx, cy, rx, ry in ((42, 26, 46, 7), (116, 40, 34, 5), (214, 22, 52, 8),
                           (286, 38, 30, 5)):
        _ellipse(buf, cx, cy, rx, ry, (96, 112, 178), 120)
        _ellipse(buf, cx - 6, cy - 2, rx - 10, max(2, ry - 3), (142, 156, 210), 120)
    return buf


def _strip_spires():
    w, h = 320, 56
    buf = _alpha_buf(w, h)
    col, edge = (15, 12, 34), (32, 26, 64)
    for cx, hw, hh in ((28, 9, 30), (62, 12, 42), (104, 8, 26), (162, 10, 36),
                       (220, 12, 46), (262, 8, 28), (302, 12, 40)):
        _rect(buf, cx - hw, h - 12, hw * 2, 12, col)
        _rect(buf, cx + hw - 3, h - 12, 3, 12, edge)
        _spire(buf, cx, h - 12, hw, hh, col, edge)
    # tiny silhouetted bats
    for bx, by in ((136, 24), (188, 16), (278, 22), (88, 30)):
        _put(buf, bx - 2, by, col)
        _put(buf, bx - 1, by + 1, col)
        _put(buf, bx, by, col)
        _put(buf, bx + 1, by + 1, col)
        _put(buf, bx + 2, by, col)
    return buf


def _strip_mist():
    w, h = 320, 56
    buf = _alpha_buf(w, h)
    for cx, cy, rx, ry, a in ((40, 34, 58, 8, 110), (150, 42, 76, 9, 90),
                              (252, 30, 62, 7, 100), (300, 46, 40, 6, 80)):
        _ellipse(buf, cx, cy, rx, ry, (92, 184, 180), a)
        _ellipse(buf, cx + 8, cy - 2, rx - 16, max(2, ry - 3), (156, 228, 214), a)
    return buf


def _strip_arches():
    w, h = 320, 56
    buf = _alpha_buf(w, h)
    col, rim = (10, 22, 36), (28, 56, 72)
    for cx, hw, hh in ((34, 10, 26), (78, 14, 38), (128, 9, 22), (180, 13, 34),
                       (238, 10, 28), (286, 14, 40)):
        _stalactite(buf, cx, 0, hw, hh, col, rim)
    for cx in (56, 152, 212, 310):
        for y in range(0, 34, 4):
            _put(buf, cx, y, col)
            _put(buf, cx, y + 1, col)
            _put(buf, cx, y + 2, rim)
    return buf


# Audio (original tone lists, 60 Hz frames)
# ---------------------------------------------------------------------------
# Kept under roughly four and a half seconds: the SNES BRR encoder emits one
# long .db line and PVSnesLib's constify wraps it at 100 KiB.
MUSIC = [
    # A - D minor waltz
    (294, 8), (349, 4), (440, 4), (587, 4), (523, 4), (466, 8), (440, 4), (349, 4),
    # B
    (330, 4), (392, 4), (523, 8), (466, 4), (440, 4), (392, 8), (330, 4), (262, 4),
    # A'
    (294, 8), (349, 4), (440, 4), (587, 4), (659, 4), (698, 8), (659, 4), (587, 4),
    # C
    (523, 4), (466, 4), (440, 8), (392, 4), (349, 4), (330, 8), (294, 8),
    # D (rising sequence)
    (440, 4), (440, 4), (587, 4), (698, 4), (659, 4), (587, 4), (523, 4), (466, 4),
    (440, 8), (0, 4),
    # B (return)
    (392, 4), (466, 4), (440, 4), (523, 4), (587, 8), (440, 4), (349, 4), (294, 8),
]
SFX_WHIP = [(1200, 2), (900, 2), (600, 2), (420, 3)]
SFX_HIT = [(260, 2), (180, 3), (120, 3)]
SFX_HEART = [(880, 2), (1175, 2), (1568, 4)]
SFX_HURT = [(330, 3), (247, 4), (165, 6)]
SFX_JUMP = [(392, 2), (523, 2), (659, 3)]
SFX_CLEAR = [(523, 4), (659, 4), (784, 4), (1047, 4), (1319, 6)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        rows = remap_rows(rows, SPRITE_REMAP)
        assert len({ch for row in rows for ch in row if ch != '.'}) <= 15, name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)

    compact_tiles = [TILES[i] for i in COMPACT_TILE_ORDER]
    tile_sheet(ASSETS / 'keep_tiles.png', TILES, TILE_COLORS)
    tile_sheet(gb / 'keep_tiles.png', TILES, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'keep_tiles_compact.png', compact_tiles, TILE_COLORS)
    tile_sheet(ASSETS / 'snes_tiles.png', SNES_TILES, TILE_COLORS)
    tileset_json(MAPS / 'keep_tiles.tsj', 'keep_tiles', '../keep_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'keep_tiles_gb.tsj', 'keep_tiles_gb', '../gb/keep_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'keep_tiles_compact.tsj', 'keep_tiles_compact',
                 '../keep_tiles_compact.png', len(compact_tiles), COMPACT_SOLID)
    tileset_json(MAPS / 'keep_tiles_snes.tsj', 'keep_tiles_snes', '../snes_tiles.png',
                 len(TILES), SOLID)

    level1 = level_1_map()
    level2 = level_2_map()
    level1_compact = compact_map(level1)
    level2_compact = compact_map(level2)
    tiled_map(MAPS / 'level_1.json', level1, 'keep_tiles.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_1_gb.json', level1, 'keep_tiles_gb.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_1_compact.json', level1_compact, 'keep_tiles_compact.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_1_snes.json', level1, 'keep_tiles_snes.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2.json', level2, 'keep_tiles.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2_gb.json', level2, 'keep_tiles_gb.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2_compact.json', level2_compact, 'keep_tiles_compact.tsj', layer_name='Keep')
    tiled_map(MAPS / 'level_2_snes.json', level2, 'keep_tiles_snes.tsj', layer_name='Keep')

    # Desktop platform physics uses the script-map solid table, so mirror both
    # full 40x15 levels exactly.
    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(level1, solids_for(level1), 'build_keep_map_1')
    lines += ['']
    lines += script_map_calls(level2, solids_for(level2), 'build_keep_map_2')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    # Full-frame painted backdrops for targets with a free bitmap layer.
    _write_bmp_pixels(ASSETS / 'backdrop.bmp', _night_backdrop(320, 240))
    _write_bmp_pixels(ASSETS / 'backdrop_crypt.bmp', _crypt_backdrop(320, 240))
    # Low-unique-tile variants for the SNES BG2 VRAM budget.
    _write_bmp_pixels(ASSETS / 'backdrop_snes.bmp', _snes_backdrop('night'))
    _write_bmp_pixels(ASSETS / 'backdrop_crypt_snes.bmp', _snes_backdrop('crypt'))
    # Desktop-only parallax strips (top 56 px; maps keep rows 0-3 clear).
    png(ASSETS / 'bg_clouds.png', _strip_clouds())
    png(ASSETS / 'bg_spires.png', _strip_spires())
    png(ASSETS / 'bg_mist.png', _strip_mist())
    png(ASSETS / 'bg_arches.png', _strip_arches())

    tones(ASSETS / 'theme.m8t', MUSIC, 'Nocturne Keep looping waltz')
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
