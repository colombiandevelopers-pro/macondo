"""Generate Terraria-lite cavern sprites, biome tilesets, Tiled fallback maps and tones.

The desktop build and script-map consoles (GBA, Genesis, PS1, Dreamcast, N64)
generate procedural biomes at run time using the full 16-tile sheet.
Portable 40x15 Tiled maps (cave_a / cave_b) serve 8/16-bit consoles, with
monochrome Game Boy (assets/gb) and 4-color GBC/NGPC (assets/4c) sets.
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
MAGENTA = (255, 0, 255)

SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (16, 16, 28),
    'W': (248, 248, 255),
    'B': (56, 108, 216),
    'b': (28, 52, 132),
    'C': (96, 224, 244),
    'c': (44, 148, 196),
    'S': (248, 198, 152),
    'G': (76, 200, 96),
    'g': (36, 128, 60),
    'Y': (252, 216, 64),
    'O': (248, 136, 40),
    'R': (216, 52, 64),
    'r': (136, 24, 44),
    'P': (168, 84, 216),
    'p': (96, 40, 140),
    'D': (164, 104, 56),
    'M': (184, 192, 212),
    'm': (112, 120, 144),
}


def reduced_palette(rows, dark, mid, light, dark_chars='Krbmp',
                    mid_chars='BbGgPpRODCcMm', light_chars='SWY'):
    """Return a three-opaque-colour palette for four-colour console sprites."""
    mapping = {' ': MAGENTA}
    for ch in set(''.join(rows)):
        if ch == ' ':
            continue
        if ch in dark_chars:
            mapping[ch] = dark
        elif ch in mid_chars:
            mapping[ch] = mid
        else:
            mapping[ch] = light
    return mapping


def mono_palette(rows):
    return reduced_palette(rows, (0, 0, 0), (170, 170, 170), (255, 255, 255),
                           dark_chars='Krbmp', mid_chars='BbGgPpRODCcMm',
                           light_chars='SWY')


def four_color_palette(name, rows):
    if name.startswith('hero'):
        return reduced_palette(rows, (16, 16, 28), (56, 108, 216), (248, 248, 255),
                               dark_chars='Kb', mid_chars='BD', light_chars='SYWC')
    if name.startswith('slime_fire'):
        return reduced_palette(rows, (16, 16, 28), (216, 52, 64), (252, 216, 64),
                               dark_chars='Kr', mid_chars='RO', light_chars='WY')
    if name.startswith('slime'):
        return reduced_palette(rows, (16, 16, 28), (76, 200, 96), (248, 248, 255),
                               dark_chars='Kg', mid_chars='G', light_chars='W')
    if name.startswith('bat'):
        return reduced_palette(rows, (16, 16, 28), (168, 84, 216), (248, 248, 255),
                               dark_chars='Kp', mid_chars='P', light_chars='WRY')
    if name.startswith('ghost'):
        return reduced_palette(rows, (16, 16, 28), (112, 120, 144), (248, 248, 255),
                               dark_chars='Kp', mid_chars='Mm', light_chars='W')
    if name.startswith('heart'):
        return reduced_palette(rows, (16, 16, 28), (216, 52, 64), (248, 248, 255),
                               dark_chars='Kr', mid_chars='R', light_chars='W')
    if name.startswith('pickaxe'):
        return reduced_palette(rows, (16, 16, 28), (96, 224, 244), (248, 248, 255),
                               dark_chars='KmD', mid_chars='CMc', light_chars='W')
    if name.startswith('cursor'):
        return reduced_palette(rows, (16, 16, 28), (252, 216, 64), (248, 248, 255),
                               dark_chars='K', mid_chars='YO', light_chars='W')
    return reduced_palette(rows, (16, 16, 28), (252, 216, 64), (248, 248, 255),
                           dark_chars='K', mid_chars='YO', light_chars='W')


TILE_COLORS = {
    '.': None,
    'K': (16, 16, 28),
    'W': (248, 248, 255),
    'G': (88, 212, 64),
    'g': (36, 136, 44),
    'L': (52, 168, 56),
    'l': (24, 96, 36),
    'D': (168, 100, 48),
    'd': (108, 60, 28),
    'T': (136, 80, 36),
    't': (92, 48, 20),
    'R': (232, 64, 56),
    'r': (144, 32, 40),
    'h': (248, 156, 112),
    'S': (132, 136, 152),
    's': (84, 88, 104),
    'q': (176, 180, 196),
    'O': (232, 128, 52),
    'o': (168, 76, 24),
    'Y': (252, 216, 56),
    'y': (196, 140, 24),
    'C': (92, 224, 248),
    'c': (36, 144, 196),
    'N': (232, 240, 252),
    'n': (176, 204, 236),
    'E': (236, 204, 124),
    'e': (184, 140, 68),
    'A': (68, 60, 72),
    'a': (40, 32, 48),
    'F': (248, 92, 32),
    'f': (252, 200, 56),
    'P': (168, 84, 228),
    'p': (96, 36, 156),
    'Z': (236, 48, 56),
    'z': (140, 20, 32),
    '1': (240, 80, 80),
    '2': (190, 120, 60),
    '3': (120, 120, 130),
}

MONO_TILE = {
    '.': None,
    'K': (0, 0, 0), 'a': (0, 0, 0), 't': (0, 0, 0), 'r': (0, 0, 0), 'p': (0, 0, 0),
    'z': (0, 0, 0),
    'g': (85, 85, 85), 'l': (85, 85, 85), 'd': (85, 85, 85), 's': (85, 85, 85),
    'o': (85, 85, 85), 'y': (85, 85, 85), 'c': (85, 85, 85), 'e': (85, 85, 85),
    'A': (85, 85, 85),
    'G': (170, 170, 170), 'L': (170, 170, 170), 'D': (170, 170, 170), 'T': (170, 170, 170),
    'R': (170, 170, 170), 'S': (170, 170, 170), 'O': (170, 170, 170), 'C': (170, 170, 170),
    'n': (170, 170, 170), 'E': (170, 170, 170), 'P': (170, 170, 170), 'F': (170, 170, 170),
    'Z': (170, 170, 170),
    '1': (255, 255, 255), '2': (170, 170, 170), '3': (85, 85, 85),
    'W': (255, 255, 255), 'h': (255, 255, 255), 'q': (255, 255, 255),
    'Y': (255, 255, 255), 'N': (255, 255, 255), 'f': (255, 255, 255),
}

# At most three opaque colours per 16x16 tile (for GBC/NGPC 4-colour palettes).
TILE_4C = {
    '.': None,
    'K': (24, 24, 32), 'a': (24, 24, 32), 't': (72, 40, 20), 'r': (96, 36, 24),
    'p': (88, 36, 144),
    'g': (36, 132, 48), 'l': (36, 132, 48), 'd': (108, 60, 28), 's': (84, 88, 104),
    'o': (216, 112, 44), 'y': (248, 208, 56), 'c': (48, 168, 216), 'e': (184, 140, 68),
    'A': (68, 60, 72),
    'G': (96, 216, 72), 'L': (96, 216, 72), 'D': (168, 100, 48), 'T': (168, 100, 48),
    'R': (188, 76, 48), 'S': (136, 140, 156), 'O': (236, 136, 56), 'C': (96, 224, 248),
    'n': (144, 192, 232), 'E': (232, 196, 116), 'P': (176, 92, 236), 'F': (248, 92, 32),
    'W': (248, 248, 255), 'h': (244, 176, 108), 'q': (200, 204, 216),
    'Y': (252, 220, 64), 'N': (240, 248, 255), 'f': (252, 216, 72),
    'Z': (216, 52, 64), 'z': (112, 24, 36),
    '1': (216, 52, 64), '2': (140, 80, 48), '3': (112, 112, 128),
}

# --- 16x16 Sprites ----------------------------------------------------------
HERO_IDLE = [
    "     YYYYYY     ",
    "    YYYWYYYY    ",
    "   KKKKKKKKKK   ",
    "   KSSSSSSSKK   ",
    "   KSKSSKSKCK   ",
    "   KSSSSSSSKK   ",
    "   KRRRRRRRRK   ",
    "  KBBBBBBBBBBK  ",
    "  KBBWBBBBWBBK  ",
    "  KBBBBBBBBBBK  ",
    "   KDDDDDDDDK   ",
    "    KbbKKbbK    ",
    "    Kbb  bbK    ",
    "    KKK  KKK    ",
    "   KDDK  KDDK   ",
    "   KKKK  KKKK   ",
]
HERO_WALK = HERO_IDLE[:12] + [
    "   Kbb    bbK   ",
    "  KKK      KKK  ",
    "  KDDK    KDDK  ",
    "   KK      KK   ",
]
SLIME_IDLE = [
    "                ",
    "     GGGGGG     ",
    "   GGGGGGGGGG   ",
    "  GGGWGGGGGGGG  ",
    " GGGWGGGGGGGGGG ",
    " GGGKGGGGGGKGGG ",
    " GGGGGGGGGGGGGG ",
    " GGGGGGGGGGGGGG ",
    " GGGGGGGGGGGGGG ",
    " gGGGGGGGGGGGGg ",
    " ggGGGGGGGGGGgg ",
    "  gggGGGGGGggg  ",
    "   gggggggggg   ",
    "    gggggggg    ",
    "                ",
    "                ",
]
SLIME_WALK = [
    "                ",
    "                ",
    "                ",
    "    GGGGGGGG    ",
    "  GGGGGGGGGGGG  ",
    " GGWGGGGGGGGGGG ",
    " GGGKGGGGGGKGGG ",
    " GGGGGGGGGGGGGG ",
    " gGGGGGGGGGGGGg ",
    " ggGGGGGGGGGGgg ",
    " gggGGGGGGGGggg ",
    "  gggggggggggg  ",
    "   gggggggggg   ",
    "                ",
    "                ",
    "                ",
]
SLIME_FIRE = [
    "                ",
    "    RRRRRRRR    ",
    "  RROOORROOORR  ",
    " RROWWORROOOWRR ",
    " RRYKRRRRRRKYRR ",
    " RRRRRRRRRRRRRR ",
    " rRRRRRYYRRRRRr ",
    " rRRRYYYYYYRRRr ",
    " rrRRRRRRRRRRrr ",
    "  rrrRRRRRRrrr  ",
    "  rrrOORROOrrr  ",
    "   rrrrrrrrrr   ",
    "    rrrrrrrr    ",
    "                ",
    "                ",
    "                ",
]
COIN = [
    "                ",
    "     YYYYYY     ",
    "    YYYYYYYY    ",
    "   YYYOOOOYYY   ",
    "  YYYOWWWWOYYY  ",
    "  YYOWWWYWOOYY  ",
    "  YYOWWYYWOOYY  ",
    "  YYOWWYYWOOYY  ",
    "  YYOWWWYWOOYY  ",
    "  YYYOWWWWOYYY  ",
    "   YYYOOOOYYY   ",
    "    YYYYYYYY    ",
    "     YYYYYY     ",
    "                ",
    "                ",
    "                ",
]
COIN_SPIN = [
    "                ",
    "       YY       ",
    "      YOOY      ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWYOY     ",
    "     YOWYOY     ",
    "     YOWYOY     ",
    "     YOWYOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "      YOOY      ",
    "       YY       ",
    "                ",
    "                ",
    "                ",
]
BAT_UP = [
    "                ",
    " KK          KK ",
    "KPPK        KPPK",
    "KPPPK  KK  KPPPK",
    "KpPPPKKPPKKPPPpK",
    " KpPPPPPPPPPPpK ",
    "  KppPWPWPPppK  ",
    "   KKpPRRPpKK   ",
    "     KPPPPK     ",
    "      KppK      ",
    "       KK       ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]
BAT_FLAP = [
    "                ",
    "                ",
    "                ",
    "       KK       ",
    "      KPPK      ",
    "   KKKPPPPKKK   ",
    "  KPPPWPWPPPPK  ",
    " KPPppPRRPppPPK ",
    "KpPPPpPPPPpPPPpK",
    "KppPK KppK KppPK",
    " KK    KK    KK ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]
GHOST = [
    "                ",
    "     KKKKKK     ",
    "    KWWWWWWK    ",
    "   KWWWWWWWWK   ",
    "   KWKKWWKKWK   ",
    "   KWKKWWKKWK   ",
    "   KWWWWWWWWK   ",
    "   KWWWKKWWWK   ",
    "   KWWWWWWWWK   ",
    "   KMWWWWWWMK   ",
    "   KMWMWWMWMK   ",
    "   KKMKMMKMKK   ",
    "    K  KK  K    ",
    "                ",
    "                ",
    "                ",
]
GHOST_B = [
    "                ",
    "     KKKKKK     ",
    "    KWWWWWWK    ",
    "   KWWWWWWWWK   ",
    "   KWKKWWKKWK   ",
    "   KWKKWWKKWK   ",
    "   KWWWWWWWWK   ",
    "   KWWWKKWWWK   ",
    "   KWWWWWWWWK   ",
    "   KMWWWWWWMK   ",
    "   KWMWMMWMWK   ",
    "    KMKMMKMK    ",
    "     K KK K     ",
    "                ",
    "                ",
    "                ",
]
CURSOR = [
    "YYYYK      KYYYY",
    "YWWWK      KWWWY",
    "YW            WY",
    "YW            WY",
    "K              K",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "K              K",
    "YW            WY",
    "YW            WY",
    "YWWWK      KWWWY",
    "YYYYK      KYYYY",
]
PICKAXE = [
    "                ",
    "      KKKKKK    ",
    "     KCCCCCCK   ",
    "    KCWWWWWCCK  ",
    "    KCCKKDDCCK  ",
    "     KK KDDKCK  ",
    "       KDDK KK  ",
    "      KDDK      ",
    "     KDDK       ",
    "    KDDK        ",
    "   KDDK         ",
    "  KDDK          ",
    "  KKK           ",
    "                ",
    "                ",
    "                ",
]
HEART = [
    "                ",
    "                ",
    "   KKK    KKK   ",
    "  KRRRK  KRRRK  ",
    " KRWWRRKKRRRRRK ",
    " KRWWRRRRRRRRRK ",
    " KRRRRRRRRRRRRK ",
    " KRRRRRRRRRRRRK ",
    "  KRRRRRRRRRRK  ",
    "   KRRRRRRRRK   ",
    "    KRRRRRRK    ",
    "     KRRRRK     ",
    "      KRRK      ",
    "       KK       ",
    "                ",
    "                ",
]

# --- 16x16 Tiles (16 tiles -> GIDs 1..16) -----------------------------------
GRASS = [
    ".G...G..G...G..G", "GGG.GGGGGG.GGGGG", "GGGGGGGGGGGGGGGG", "GgGGGgGGGgGGGgGG",
    "gDgggDggDgggDggg", "DDDgDDDDDDgDDDDD", "DDDDDDDDDDDDDDDD", "DDDDdDDDDDDDdDDD",
    "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD", "DDDDDDDDDDDDDDDD",
    "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD", "dDDDDdDDDDDDdDDD",
]
DIRT = [
    "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD",
    "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD",
    "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD",
    "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD",
]
BRICK = [
    "hhhhhhhhhhhhhhhh", "hRRRRRRRhRRRRRRR", "hRRRRRRRhRRRRRRR", "rrrrrrrrrrrrrrrr",
    "RRRhRRRRRRRhRRRR", "RRRhRRRRRRRhRRRR", "rrrRRRRRRRRrrrRR", "hhhhhhhhhhhhhhhh",
    "hRRRRRRRhRRRRRRR", "hRRRRRRRhRRRRRRR", "rrrrrrrrrrrrrrrr", "RRRhRRRRRRRhRRRR",
    "RRRhRRRRRRRhRRRR", "rrrRRRRRRRRrrrRR", "hhhhhhhhhhhhhhhh", "rrrrrrrrrrrrrrrr",
]
CRYSTAL = [
    "................", "................", "................", ".......W........",
    "......WWW.......", ".....WWCWW......", "....WWCCCWW.....", "...WWCCCCCWW....",
    "...WCCWWCCCW....", "....WCCCCCW.....", ".....WCCCW......", "......WCW.......",
    ".......c........", "......ccc.......", ".....ccccc......", "................",
]
STONE = [
    "qSSSSSSSSqSSSSSS", "SSSsSSSSSSSSsSSS", "SSSSSSsSSSSSSSSS", "sSSSSSSSSSSsSSSS",
    "SSSSqSSSSSSSSSsS", "SSsSSSSSsSSSSSSS", "SSSSSSSSSSsSSSSS", "qSSSSSsSSSSSSSSq",
    "SSSSsSSSSSSqSSSS", "sSSSSSSSssSSSSSS", "SSSsSSSSSSSSsSSS", "SSSSSSqSSSSSSSSS",
    "SSsSSSSSSSsSSSSs", "SSSSsSSSSSSSSSSS", "qSSSSSSsSSSsSSSS", "sSSsSSSSSSSSSSSs",
]
COPPER = [
    "qSSSSSSSSqSSSSSS", "SSSOOSSSSSSSsSSS", "SSOooOSSSSSSSSSS", "sSSOOSSSSSSsSSSS",
    "SSSSqSSSSSSOOOsS", "SSsSSSSSsSSoooOS", "SSSSSSSSSSSOOSSS", "qSSSOOSSSSSSsSSq",
    "SSSSooSSSSSqSSSS", "sSSSSSSSssOOSSSS", "SSSsSSSSSOooOSSS", "SSSSSSqSSSOOSSSS",
    "SSsSSSSSSSsSSSSs", "SSSSsSSSSSSSSSSS", "qSSSSSSsSSSsSSSS", "sSSsSSSSSSSSSSSs",
]
GOLD = [
    "qSSSSSSSSqSSSSSS", "SSsYYSSSSSSSsSSS", "SSYWWYSSSSSSSSSS", "sSSYYSSSSSSsSSSS",
    "SSSSqSSSSSSYYYSS", "SSsSSSSSsSSYWYSS", "SSSSSSSSSSSyySSS", "qSSSYYSSSSSSsSSq",
    "SSSSyySSSSSqSSSS", "sSSSSSSSssYYSSSS", "SSSsSSSSSYWWYSSS", "SSSSSSqSSSyySSSS",
    "SSsSSSSSSSsSSSSs", "SSSSsSSSSSSSSSSS", "qSSSSSSsSSSsSSSS", "sSSsSSSSSSSSSSSs",
]
SNOW = [
    "WWWWWWWWWWWWWWWW", "WWWWWWWNWWWWWWWN", "WWWNWWWWWWWNWWWW", "NNNNNNNNNNNNNNNN",
    "nNnnNnNNnnNnNNnN", "nDnDDnDDnDDnDDDn", "DDDDDDDDDDDDDDDD", "DDDDdDDDDDDDdDDD",
    "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD", "DDDDDDDDDDDDDDDD",
    "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD", "dDDDDdDDDDDDdDDD",
]
ICE = [
    "WCCCCCCCCCCCCCCc", "CWWCCCCCCCCCCcCC", "CCWWCCCCCCCCcCCC", "CCCWCCCCCCCCCCCC",
    "CCCCCCWCCCCCCCCc", "CCCCCWWCCCCCCCCc", "CCCCWWCCCCCCcCCC", "CCCCWCCCCCCcCCCC",
    "cCCCCCCCCCCCCCCc", "cCCCCCCWCCCCCCCc", "cCCCCCWWCCCCCCCc", "cCCCCWWCCCCcCCCc",
    "cCCCCWCCCCcCCCCc", "cCCCCCCCCcCCCCCc", "cCCCCCCCcCCCCCCc", "cccccccccccccccc",
]
SAND = [
    "EEEEEEEEWEEEEEEE", "EEeEEEEEEEEeEEEE", "EEEEEEeEEEEEEEEE", "eEEEEEEEeEEEEeEE",
    "EEEEEWEEEEEEEeEE", "EEeEEEEEEEeEEEEE", "EEEEEEEeEEEEEEEE", "eEEEEEEEEEEEeEEE",
    "EEEeEEEEEEEEEEEE", "EEEEEEEEeEEEEEEE", "EEEEEeEEEEEEeEEE", "eEEEEEEEEeEEEEEE",
    "EEeEEEEEEEEEEEeE", "EEEEEEEeEEEEEEEE", "EEEeEEEEEEEeEEEE", "eEEEEeEEEEEEEEEe",
]
ASH = [
    "aAAAAAAaAAAAAAAa", "AAaAAAAAAAAaAAAA", "AAAAaAAAAAAAAaAA", "aAAAAAAaAAAAAAAA",
    "AAAaAAAAAAAAaAAA", "AAAAAAAaAAAAAAaA", "AAaAAAAAAAAaAAAA", "aAAAAaAAAAAAAAAa",
    "AAAAAAAAaAAAAAAA", "AAAaAAAAAAAAaAAA", "AAAAAAaAAAaAAAAA", "aAAaAAAAAAAAaAAA",
    "AAAAAAAAaAAAAAAa", "AAaAAAAAAAAaAAAA", "AAAAAaAAAaAAAAAA", "aAAAAAAAAAAAAaAA",
]
HELLSTONE = [
    "aAAFFAAaAAAAAAAa", "AAfFFfAAAAaAAAA", "AAAFFAAAAAAAAaAA", "aAAAAAAaAAFFAAAA",
    "AAAaAAAAAAfFfAAA", "AAAAAAAaAAAFFAaA", "AAFFAAAAAAAaAAAA", "aFfFFaAAAAAAAAAa",
    "AAFFAAAAaAAFFAAA", "AAAaAAAAAAFfFfAA", "AAAAAAaAAAaFFAAA", "aAAaAAAAAAAAaAAA",
    "AAAFFAAAaAAAAAAa", "AAfFFAAAAAAaAAAA", "AAAAAaAAAaAAAAAA", "aAAAAAAAAAAAAaAA",
]
# Fix line 2 width in HELLSTONE above (16 chars)
HELLSTONE[1] = "AAfFFfAAAAAaaAAA"
# Reuse the same saturated red family as bedrock so constrained shared
# palettes (NES/Genesis/PCE) keep a true red slot for both tiles.
HELLSTONE = [row.replace('A', 'z').replace('F', 'Z').replace('f', 'Z') for row in HELLSTONE]
WOOD = [
    "TTTTTTTTTTTTTTTT", "TTTTTTTTTTtTTTTT", "tttttttttttttttt", "TTTTtTTTTTTTTTTT",
    "TTTTTTTTTTTTTtTT", "tttttttttttttttt", "TTTTTTtTTTTTTTTT", "TTtTTTTTTTTTTTTT",
    "tttttttttttttttt", "TTTTTTTTTTTTtTTT", "TTTTtTTTTTTTTTTT", "tttttttttttttttt",
    "TTTTTTtTTTTTTTTT", "TTTTTTTTTTtTTTTT", "TTtTTTTTTTTTTTTT", "tttttttttttttttt",
]
LEAVES = [
    "....LLLLLLLL....", "..LLGLGLGGGLGL..", ".LGLGGGGGGGLGGL.", ".LGGLGGLGGLGLGL.",
    "LGLGGGGGGGLGGGGL", "LLGLGGLGLGGGGLLL", "lLLGLLGGGLGGLGLl", "lLGLGLGLLGGLGLGl",
    ".llLLGLGLGGLLll.", ".lLlLLlLllLLlLl.", "..llLllLllLll...", "...l..l..l..l...",
    "................", "................", "................", "................",
]
TORCH = [
    "................", "................", "................", ".......f........",
    "......fWf.......", "......FFF.......", "......FFF.......", ".......F........",
    ".......K........", "......KTK.......", "......KTK.......", "......KtK.......",
    "......KtK.......", "......KtK.......", "......KtK.......", "......KKK.......",
]
PORTAL = [
    "....PPPPPPPP....", "..PPppCCCCppPP..", ".PpCCWWCCWWCCpP.", ".pCCWWWWWWWWCCp.",
    "PpCWWppppppWWCpP", "PpCWpPPPPPPpWCpP", "PpCWpPCCCCPpWCpP", "PpCWpPCWWCPpWCpP",
    "PpCWpPCWWCPpWCpP", "PpCWpPCCCCPpWCpP", "PpCWpPPPPPPpWCpP", "PpCWWppppppWWCpP",
    ".pCCWWWWWWWWCCp.", ".PpCCWWCCWWCCpP.", "..PPppCCCCppPP..", "....PPPPPPPP....",
]
# Unbreakable underworld bedrock: bright red with dark red cracks/highlights.
_BEDROCK_UNIT = [
    "RRRRhRRRrRRRRhRR", "RRRhRRRrRRRRhRRR",
    "RRhRRRrRRRRhRRRR", "RhRRRrRRRRhRRRRR",
]
BEDROCK = _BEDROCK_UNIT * 4

TILES = [
    ('grass', GRASS, True),
    ('dirt', DIRT, True),
    ('brick', BRICK, True),
    ('crystal', CRYSTAL, False),
    ('stone', STONE, True),
    ('copper', COPPER, True),
    ('gold', GOLD, True),
    ('snow', SNOW, True),
    ('ice', ICE, True),
    ('sand', SAND, True),
    ('ash', ASH, True),
    ('hellstone', HELLSTONE, True),
    ('wood', WOOD, True),
    ('leaves', LEAVES, False),
    ('torch', TORCH, False),
    ('portal', PORTAL, False),
    ('bedrock', BEDROCK, True),
]


def write_bmp(path, rows, colors):
    width, height = len(rows[0]), len(rows)
    stride = (width * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(rows):
        for ch in row:
            r, g, b = colors[ch]
            pixels.extend((b, g, r))
        pixels.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + pixels)


def write_png(path, rows):
    import zlib
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)

    path.write_bytes(
        b'\x89PNG\r\n\x1a\n' +
        chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
        chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
        chunk(b'IEND', b'')
    )


def tileset(path, tsj_path, name, colors, image_path, max_colors=0):
    rows = []
    processed = []
    for tname, tile, _solid in TILES:
        assert len(tile) == 16 and all(len(r) == 16 for r in tile), tname
        if max_colors > 0:
            # Quantize each 16x16 tile to at most max_colors opaque colours by
            # frequency while keeping transparent '.' intact (strict 4-color
            # console tile compliance for GBC / NGPC / Game Boy).
            counts = {}
            for r in tile:
                for ch in r:
                    c = colors[ch]
                    if c is not None:
                        counts[c] = counts.get(c, 0) + 1
            keep = [c for c, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:max_colors]]

            def nearest(c):
                return min(keep, key=lambda k: (k[0] - c[0]) ** 2 + (k[1] - c[1]) ** 2 + (k[2] - c[2]) ** 2)

            trows = []
            for r in tile:
                trow = []
                for ch in r:
                    c = colors[ch]
                    if c is None:
                        trow.append((0, 0, 0, 0))
                    else:
                        trow.append((c if c in keep else nearest(c)) + (255,))
                trows.append(trow)
            processed.append(trows)
        else:
            processed.append([
                [(0, 0, 0, 0) if colors[ch] is None else colors[ch] + (255,) for ch in r]
                for r in tile
            ])
    for y in range(16):
        row = []
        for trows in processed:
            row.extend(trows[y])
        rows.append(row)
    write_png(path, rows)
    tsj_path.write_text(json.dumps({
        'type': 'tileset', 'name': name, 'tilewidth': 16, 'tileheight': 16,
        'columns': len(TILES), 'tilecount': len(TILES),
        'image': image_path,
        'imagewidth': 16 * len(TILES), 'imageheight': 16,
        'tiles': [{'id': i, 'properties': [{'name': 'solid', 'type': 'bool', 'value': solid}]}
                  for i, (_n, _t, solid) in enumerate(TILES)],
    }, indent=2) + '\n', encoding='ascii')


def map_file(path, tsj_name, variant, width=64):
    # GIDs (1-based): 1=grass, 2=dirt, 3=brick, 4=crystal, 5=stone, 6=copper,
    # 7=gold, 8=snow, 9=ice, 10=sand, 11=ash, 12=hellstone, 13=wood, 14=leaves,
    # 15=torch, 16=portal, 17=bedrock (unbreakable bottom row).
    height = 15
    data = [0] * (width * height)
    if variant == 0:
        # Forest Cavern fallback map (warm earthy + bright sky/cave contrast)
        for x in range(width):
            data[12 * width + x] = 1   # grass top
            data[13 * width + x] = 2   # dirt
        platforms = [(9, 5, 9), (8, 15, 19), (10, 26, 31), (7, 36, 40),
                     (9, 45, 49), (8, 54, 58)]
        pits = [(22, 24), (42, 44), (50, 52)]
        crystals = [(6, 8), (28, 9), (47, 8)]
        torches = [(3, 11), (16, 7), (38, 5), (57, 7)]
        trees = [(2, 11), (12, 11), (31, 11), (52, 11)]
        portal = (width - 3, 11)
    else:
        # Underground Brick & Crystal Cavern fallback map
        for x in range(width):
            data[12 * width + x] = 3   # brick floor
            data[13 * width + x] = 2   # dirt/sub
        platforms = [(10, 4, 7), (8, 12, 16), (9, 21, 25), (7, 31, 35),
                     (9, 42, 46), (8, 53, 57)]
        pits = [(8, 10), (27, 29), (38, 40)]
        crystals = [(14, 7), (33, 6), (55, 7)]
        torches = [(3, 11), (22, 8), (44, 8)]
        trees = []
        portal = (width - 3, 11)

    for x in range(width):
        data[14 * width + x] = 17  # red unbreakable bedrock at world bottom
    for row, first, last in platforms:
        for x in range(first, min(last + 1, width)):
            data[row * width + x] = 3
    for first, last in pits:
        for x in range(first, min(last + 1, width)):
            data[12 * width + x] = 0
            data[13 * width + x] = 0
    for x, row in crystals:
        if 0 <= x < width:
            data[row * width + x] = 4
    for x, row in torches:
        if 0 <= x < width:
            data[row * width + x] = 4  # keep 8-bit palette compact with crystal/lantern
    for x, row in trees:
        if 0 <= row - 1 and 0 <= x < width:
            data[row * width + x] = 2
            data[(row - 1) * width + x] = 1
    px, py = portal
    data[py * width + px] = 4
    # Clear the same left-hand spawn alcove as the procedural path so the
    # hero is not embedded in a tree trunk at x=2 and can walk right.
    for sy in range(8, 12):
        for sx in range(1, 5):
            data[sy * width + sx] = 0

    path.write_text(json.dumps({
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10', 'orientation': 'orthogonal',
        'renderorder': 'right-down', 'width': width, 'height': height, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False, 'tilesets': [{'firstgid': 1, 'source': tsj_name}],
        'layers': [{'type': 'tilelayer', 'name': 'Cavern', 'width': width, 'height': height, 'x': 0, 'y': 0,
                    'opacity': 1, 'visible': True, 'data': data}],
    }) + '\n', encoding='ascii')


def tones(path, notes, comment):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{f} {d}' for f, d in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


# Adventurous Terraria-inspired underground/overworld chiptune motif
THEME_NOTES = [
    (392, 6), (523, 6), (659, 6), (784, 10), (659, 6), (587, 6),
    (523, 10), (440, 6), (392, 6), (494, 6), (587, 10), (523, 6),
    (659, 6), (784, 6), (880, 10), (784, 6), (659, 6), (587, 6),
    (523, 12), (440, 6), (392, 14), (0, 6),
]
COIN_NOTES = [(1175, 2), (1568, 3), (2093, 5)]
HIT_NOTES = [(165, 3), (110, 4), (73, 4), (0, 2)]
DIG_NOTES = [(440, 2), (294, 2), (196, 2)]
LEVEL_NOTES = [(523, 4), (659, 4), (784, 4), (1047, 10), (0, 2)]


def main():
    ASSETS.mkdir(exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(exist_ok=True)
    four = ASSETS / '4c'
    four.mkdir(exist_ok=True)

    sprites = {
        'hero.bmp': HERO_IDLE,
        'hero_walk.bmp': HERO_WALK,
        'slime.bmp': SLIME_IDLE,
        'slime_walk.bmp': SLIME_WALK,
        'slime_fire.bmp': SLIME_FIRE,
        'coin.bmp': COIN,
        'coin_spin.bmp': COIN_SPIN,
        'bat.bmp': BAT_UP,
        'bat_flap.bmp': BAT_FLAP,
        'ghost.bmp': GHOST,
        'ghost_b.bmp': GHOST_B,
        'cursor.bmp': CURSOR,
        'pickaxe.bmp': PICKAXE,
        'heart.bmp': HEART,
    }
    for name, rows in sprites.items():
        assert len(rows) == 16 and all(len(row) == 16 for row in rows), (name, [len(r) for r in rows])
        write_bmp(ASSETS / name, rows, SPRITE_COLORS)
        write_bmp(gb / name, rows, mono_palette(rows))
        write_bmp(four / name, rows, four_color_palette(name, rows))

    maps = ASSETS / 'maps'
    maps.mkdir(parents=True, exist_ok=True)
    tileset(ASSETS / 'cave_tiles.png', maps / 'cave_tiles.tsj', 'cave_tiles',
            TILE_COLORS, '../cave_tiles.png')
    tileset(gb / 'cave_tiles.png', maps / 'cave_tiles_gb.tsj', 'cave_tiles_gb',
            MONO_TILE, '../gb/cave_tiles.png', max_colors=3)
    tileset(four / 'cave_tiles.png', maps / 'cave_tiles_4c.tsj', 'cave_tiles_4c',
            TILE_4C, '../4c/cave_tiles.png', max_colors=3)

    for variant, name in enumerate(('cave_a', 'cave_b')):
        map_file(maps / f'{name}.json', 'cave_tiles.tsj', variant)
        map_file(maps / f'{name}_40.json', 'cave_tiles.tsj', variant, width=40)
        map_file(maps / f'{name}_gb.json', 'cave_tiles_gb.tsj', variant, width=40)
        map_file(maps / f'{name}_4c.json', 'cave_tiles_4c.tsj', variant, width=40)

    tones(ASSETS / 'theme.m8t', THEME_NOTES, 'terraria lite cavern theme')
    tones(ASSETS / 'coin.m8t', COIN_NOTES, 'ore and coin pickup')
    tones(ASSETS / 'hit.m8t', HIT_NOTES, 'damage and combat hit')
    tones(ASSETS / 'dig.m8t', DIG_NOTES, 'pickaxe mine block')
    tones(ASSETS / 'level.m8t', LEVEL_NOTES, 'new biome portal')

    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    for name in ('theme', 'coin', 'hit', 'dig', 'level'):
        render(ASSETS / f'{name}.m8t')


if __name__ == '__main__':
    main()
