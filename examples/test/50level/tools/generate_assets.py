"""Generate the original pixel art, Tiled tileset and .m8t audio for
Sir Whiskers: Paw Quest (an SMB1-style platformer for Macondo).

Outputs under examples/test/50level/assets/:
  tilesets/tileset_master.png   16x16 metatiles (NES/SNES/NGPC colour)
  tilesets/gb/tileset_master.png  same tiles in 4 DMG greys
  tilesets/tileset_master.tsj   Tiled tileset with "solid" properties
  sprites/color/*.bmp           16x16 sprites (magenta = transparent)
  sprites/gb/*.bmp              16x16 sprites in DMG greys
  audio/music_meadow.m8t        original overworld loop
  audio/sfx_paw.m8t             shared jump/coin/stomp effect

Colour budget (checked below so every target accepts the art):
  * each tile uses at most 3 opaque colours from ONE of 4 background sets
    (NES attribute palettes) plus the transparent sky;
  * each sprite uses at most 3 opaque colours from ONE of 4 sprite sets
    (NES sprite palettes) plus transparency.

Run: python examples/test/50level/tools/generate_assets.py
"""
from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TILES_DIR = ASSETS / "tilesets"
SPR_COLOR_DIR = ASSETS / "sprites" / "color"
SPR_GB_DIR = ASSETS / "sprites" / "gb"
AUDIO_DIR = ASSETS / "audio"
MAGENTA = (255, 0, 255)

# ---- palettes ---------------------------------------------------------------
# Background sets (NES attribute palettes): A ground/brick, B green, C ?/lava,
# D clouds.  "." is transparent and shows the sky backdrop.
TILE_RGB = {
    "D": (200, 76, 12),    # brick / ground brown
    "K": (0, 0, 0),        # outline / mortar
    "P": (252, 188, 176),  # highlight peach
    "G": (128, 208, 16),   # light green
    "g": (0, 136, 0),      # dark green
    "Y": (252, 152, 56),   # ? block / lava orange
    "W": (252, 252, 252),  # cloud white
    "L": (60, 188, 252),   # cloud shade
}
TILE_GB = {
    "D": (85, 85, 85), "K": (0, 0, 0), "P": (170, 170, 170),
    "G": (170, 170, 170), "g": (85, 85, 85), "Y": (170, 170, 170),
    "W": (255, 255, 255), "L": (170, 170, 170),
}
BG_SETS = [set("DKP"), set("GgK"), set("YDK"), set("WLK")]

# Sprite sets (NES sprite palettes): A cat, B red/white, C brown, D green.
SPR_RGB = {
    " ": MAGENTA,
    "K": (0, 0, 0),
    "O": (248, 136, 24),   # ginger fur
    "W": (252, 252, 252),
    "R": (216, 40, 0),
    "D": (160, 72, 16),    # mouse brown
    "P": (252, 188, 176),  # peach
    "G": (0, 168, 0),
    "Y": (252, 216, 40),
}
SPR_GB = {
    " ": MAGENTA, "K": (0, 0, 0), "O": (170, 170, 170), "W": (255, 255, 255),
    "R": (85, 85, 85), "D": (85, 85, 85), "P": (170, 170, 170),
    "G": (85, 85, 85), "Y": (255, 255, 255),
}
SPR_SETS = [set("KOW"), set("KRW"), set("KDP"), set("KGY")]


def fill(ch: str) -> list[str]:
    return [ch * 16 for _ in range(16)]


# ---- background metatiles -----------------------------------------------------
GROUND = [
    "DPPPPPPPPKDPPPPD",
    "PDDDDDDDDKPDDDDK",
    "PDDDDDDDDKPDDDDK",
    "PDDDDDDDDKPDDDDK",
    "PDDDDDDDDKPDDDDK",
    "PDDDDDDDDKKDDDDK",
    "PDDDDDDDDKPKKDDK",
    "PDDDDDDDDKPDDKKK",
    "PDDDDDDDDKPDDDDK",
    "KKDDDDDDKPDDDDDK",
    "PPKKDDDDKPDDDDDK",
    "PDDPKKKKPDDDDDDK",
    "PDDDPPPKPDDDDDDK",
    "PDDDDDDKPDDDDDDK",
    "PDDDDDDKPDDDDDKK",
    "DKKKKKKDKKKKKKKD",
]
BRICK = [
    "PPPPPPPPPPPPPPPP",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
]
QBLOCK = [
    "DYYYYYYYYYYYYYYD",
    "YKYYYYYYYYYYYYKY",
    "YYYYYDDDDDYYYYYY",
    "YYYYDDKKKDDKYYYY",
    "YYYYDDKYYDDKYYYY",
    "YYYYYKKYYDDKYYYY",
    "YYYYYYYYDDKKYYYY",
    "YYYYYYYDDKKYYYYY",
    "YYYYYYYDDKYYYYYY",
    "YYYYYYYYKKYYYYYY",
    "YYYYYYYDDYYYYYYY",
    "YYYYYYYDDKYYYYYY",
    "YYYYYYYYKKYYYYYY",
    "YKYYYYYYYYYYYYKY",
    "YYYYYYYYYYYYYYYD",
    "DDDDDDDDDDDDDDDD",
]
USED = [
    "KDDDDDDDDDDDDDDK",
    "DKDDDDDDDDDDDDKD",
    "DDPDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDPDDDDDDDDDDPDD",
    "DKDDDDDDDDDDDDKD",
    "KDDDDDDDDDDDDDDK",
]
HARD = [
    "PDDDDDDDDDDDDDDK",
    "PPDDDDDDDDDDDDKK",
    "PPPDDDDDDDDDDKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPDDDDDDDDKKKK",
    "PPPPKKKKKKKKKKKK",
    "PPPKKKKKKKKKKKKK",
    "PPKKKKKKKKKKKKKK",
    "PKKKKKKKKKKKKKKK",
]
PIPE_TL = [
    "KKKKKKKKKKKKKKKK",
    "KGGgGGGGGGGGGGGG",
    "KGGgGGGGGGGGGGGG",
    "KGGgGGGGGGGGGGGG",
    "KGGgGGGGGGGGGGGG",
    "KGGgGGGGGGGGGGGG",
    "KGGgGGGGGGGGGGGG",
    "KKKKKKKKKKKKKKKK",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
    "..KGGgGGGGGGGGGG",
]
PIPE_TR = [
    "KKKKKKKKKKKKKKKK",
    "GGGGGGGgGgggggGK",
    "GGGGGGGgGgggggGK",
    "GGGGGGGgGgggggGK",
    "GGGGGGGgGgggggGK",
    "GGGGGGGgGgggggGK",
    "GGGGGGGgGgggggGK",
    "KKKKKKKKKKKKKKKK",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
    "GGGGGGgGggggGK..",
]
PIPE_L = ["..KGGgGGGGGGGGGG"] * 16
PIPE_R = ["GGGGGGgGggggGK.."] * 16
TREETOP = [
    "....KKKKKKKK....",
    "..KKGGGGGGGGKK..",
    ".KGGGGGGGGGGGGK.",
    "KGGgGGGGGGGgGGGK",
    "KGgggGGGGGgggGGK",
    "KGGgGGGGGGGgGGGK",
    "KGGGGGGGGGGGGGGK",
    "KKKKKKKKKKKKKKKK",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
TRUNK = [
    "....KDDPPDDK....",
    "....KDDPPDDK....",
    "....KDPPDDDK....",
    "....KDDPPDDK....",
] * 4
BUSH = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "......KKKK......",
    "....KKGGGGKK....",
    "...KGGGGGGGGK...",
    "..KGGgGGGGGGGK..",
    ".KGGGGGGGgGGGGK.",
    ".KGGGGGGGGGGGGK.",
    "KGGGgGGGGGGGGGGK",
    "KGGGGGGGGgGGGGGK",
    "KGGGGGGGGGGGGGGK",
    "KGGGGGGGGGGGGGGK",
    "KKKKKKKKKKKKKKKK",
]
CLOUD = [
    "................",
    "................",
    "......KKKK......",
    "....KKWWWWKK....",
    "...KWWWWWWWWK...",
    "..KWWWWWWWWWWK..",
    ".KWWWWWWWWWWWWK.",
    "KWWWWWWWWWWWWWWK",
    "KWWWWWWWWWWWWWWK",
    "KWWLWWWWWWWLWWWK",
    ".KWLLWWWWWLLWWK.",
    "..KKLLLLLLLLKK..",
    "....KKKKKKKK....",
    "................",
    "................",
    "................",
]
POLE = [".......gG......."] * 16
POLE_TOP = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "......KKKK......",
    ".....KgggGK.....",
    "....KgggggGK....",
    "....KgggggGK....",
    "....KggggggK....",
    ".....KggggK.....",
    "......KKKK......",
    ".......gG.......",
    ".......gG.......",
    ".......gG.......",
    ".......gG.......",
]
CASTLE = [
    "KKKKKKKKKKKKKKKK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
]
CASTLE_TOP = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "KKKKK......KKKKK",
    "DDDDK......DDDDK",
    "DDDDK......DDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
]
DOOR = [
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
] + ["KKKKKKKKKKKKKKKK"] * 14
DOOR_TOP = [
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
    "DDDDDKKKKKKDDDDK",
    "DDDDKKKKKKKKDDDK",
    "DDDKKKKKKKKKKDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKKKKKKKKKKDDD",
    "DDKKKKKKKKKKKKDD",
    "DDKKKKKKKKKKKKDD",
    "KKKKKKKKKKKKKKKK",
    "DKKKKKKKKKKKKKKD",
    "DKKKKKKKKKKKKKKD",
    "DKKKKKKKKKKKKKKD",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]
LAVA = [
    "................",
    "................",
    "................",
    "...YY......YY...",
    "..YYYY....YYYY..",
    "YYYYYYYYYYYYYYYY",
    "YYDYYYYYYDYYYYYY",
    "YDDDYYYYDDDYYYYD",
    "DDDDDDDDDDDDDDDD",
    "DDKDDDDDDDKDDDDD",
    "DDDDDDKDDDDDDDKD",
    "DDDDDDDDDDDDDDDD",
    "DKDDDDDDDKDDDDDD",
    "DDDDDDKDDDDDDDDD",
    "DDDDDDDDDDDDKDDD",
    "DDDDDDDDDDDDDDDD",
]
MARKER = fill(".")
HILL = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "......KKKK......",
    "....KKGGGGKK....",
    "...KGGGGGGGGK...",
    "..KGGGKGGKGGGK..",
    ".KGGGGKGGKGGGGK.",
    ".KGGGGGGGGGGGGK.",
    "KGGGGGGGGGGGGGGK",
    "KGGGGGGGGGGGGGGK",
    "KGGGGGGGGGGGGGGK",
]

# (name, solid, rows) -- the order defines the Tiled GIDs (index + 1).
MASTER_TILES = [
    ("ground", True, GROUND),          # 1
    ("brick", True, BRICK),            # 2
    ("qblock", True, QBLOCK),          # 3
    ("used", True, USED),              # 4
    ("hard", True, HARD),              # 5
    ("pipe_tl", True, PIPE_TL),        # 6
    ("pipe_tr", True, PIPE_TR),        # 7
    ("pipe_l", True, PIPE_L),          # 8
    ("pipe_r", True, PIPE_R),          # 9
    ("treetop", True, TREETOP),        # 10
    ("trunk", False, TRUNK),           # 11
    ("bush", False, BUSH),             # 12
    ("cloud", False, CLOUD),           # 13
    ("pole", False, POLE),             # 14
    ("pole_top", False, POLE_TOP),     # 15
    ("castle", False, CASTLE),         # 16
    ("castle_top", False, CASTLE_TOP), # 17
    ("door", False, DOOR),             # 18
    ("door_top", False, DOOR_TOP),     # 19
    ("lava", False, LAVA),             # 20
    ("marker", True, MARKER),          # 21 invisible spawn/content marker
    ("hill", False, HILL),             # 22
]


# ---- sprites ----------------------------------------------------------------
def mirror(rows: list[str]) -> list[str]:
    return [r[::-1] for r in rows]


def recolor(rows: list[str], mapping: dict[str, str]) -> list[str]:
    return ["".join(mapping.get(c, c) for c in r) for r in rows]


CAT_IDLE = [
    "                ",
    "  KK      KK    ",
    "  KOK    KOK    ",
    "  KOOKKKKOOK    ",
    " KOOOOOOOOOOK   ",
    " KOOOOOOKOOWK   ",
    " KOOOOOOKOOWWK  ",
    " KOOOOOOOWWKKK  ",
    "  KOOOOOOOWWK   ",
    "   KKOOOOOKK    ",
    "  KOOWWWWOOK  K ",
    " KOOOWWWWOOOK KK",
    " KOK WWWW KOKKOK",
    "  K KOOOOK KKOK ",
    "   KOOK KOOKKK  ",
    "   KKKK KKKK    ",
]
CAT_WALK = [
    "                ",
    "  KK      KK    ",
    "  KOK    KOK    ",
    "  KOOKKKKOOK    ",
    " KOOOOOOOOOOK   ",
    " KOOOOOOKOOWK   ",
    " KOOOOOOKOOWWK  ",
    " KOOOOOOOWWKKK  ",
    "  KOOOOOOOWWK   ",
    "   KKOOOOOKK  K ",
    "  KOOWWWWOOK KK ",
    "  KOOWWWWOOKKOK ",
    "   KOWWWWOK KK  ",
    "  KOOOOOOOOK    ",
    " KOOK    KOOK   ",
    " KKK      KKK   ",
]
CAT_JUMP = [
    "  KK      KK  K ",
    "  KOK    KOK KOK",
    "  KOOKKKKOOK KOK",
    " KOOOOOOOOOOKOK ",
    " KOOOOOOKOOWKK  ",
    " KOOOOOOKOOWWK  ",
    " KOOOOOOOWWKKK  ",
    "  KOOOOOOOWWK   ",
    "   KKOOOOOKK    ",
    "  KOOWWWWOOK    ",
    " KOOOWWWWOOOK   ",
    " KOK WWWWOOOOK  ",
    "  K KOOOOKKOOK  ",
    "   KOOK   KOOK  ",
    "  KOOK     KK   ",
    "  KKK           ",
]
CAT_DEAD = [
    "  KK      KK    ",
    "  KOK    KOK    ",
    "  KOOKKKKOOK    ",
    " KOOOOOOOOOOK   ",
    " KOKOOOOOOKOK   ",
    " KOOKOOOOKOOK   ",
    " KOOOOWWOOOOK   ",
    "  KOOWKKWOOK    ",
    "K  KKOOOOKK  K  ",
    "KK KOWWWWOK KK  ",
    "KOKOWWWWWWOKOK  ",
    " KKOWWWWWWOKK   ",
    "   KOOOOOOK     ",
    "  KOOK  KOOK    ",
    "  KKK    KKK    ",
    "                ",
]
# Big Sir Whiskers: 16x32 split into top/bottom 16x16 halves.
BIG_TOP = [
    "                ",
    "  KK      KK    ",
    "  KOK    KOK    ",
    "  KOOK  KOOK    ",
    "  KOOOKKOOOK    ",
    " KOOOOOOOOOOK   ",
    " KOOOOOOOOOOK   ",
    " KOOOOOOKOOWK   ",
    " KOOOOOOKOOWWK  ",
    " KOOOOOOOOWWWK  ",
    " KOOOOOOOWWKKK  ",
    "  KOOOOOOOWWK   ",
    "   KKOOOOOKK    ",
    "  KOOWWWWWOK    ",
    " KOOOWWWWWOOK   ",
    "KOOOOWWWWWOOOK  ",
]
BIG_BOT = [
    "KOOKOWWWWWOKOK  ",
    "KOK KWWWWWK KOK ",
    " K  KWWWWWK  K  ",
    "    KWWWWWK   K ",
    "    KOOOOOOK KOK",
    "   KOOOOOOOKKOK ",
    "   KOOOOOOOOOK  ",
    "   KOOOKKOOOK   ",
    "   KOOK  KOOK   ",
    "   KOOK  KOOK   ",
    "   KOOK  KOOK   ",
    "   KOOK  KOOK   ",
    "  KOOOK  KOOOK  ",
    "  KOOOK  KOOOK  ",
    "  KKKKK  KKKKK  ",
    "                ",
]
BIG_BOT_W = [
    "KOOKOWWWWWOKOK  ",
    "KOK KWWWWWK KOK ",
    " K  KWWWWWK  K  ",
    "    KWWWWWK  K  ",
    "    KOOOOOOKKOK ",
    "   KOOOOOOOOOK  ",
    "   KOOOOOOOOK   ",
    "  KOOOKKKOOOK   ",
    "  KOOK   KOOK   ",
    " KOOK     KOOK  ",
    " KOOK     KOOK  ",
    "KOOK       KOOK ",
    "KOOK       KOOK ",
    "KOOOK      KOOOK",
    "KKKKK      KKKKK",
    "                ",
]
FIRE_MAP = {"O": "W", "W": "R"}

MOUSE_A = [
    "                ",
    "                ",
    "   KK      KK   ",
    "  KDDK    KDDK  ",
    "  KDPDKKKKDPDK  ",
    "   KDDDDDDDDK   ",
    "  KDDDDDDDDDDK  ",
    " KDDKPDDDDPKDDK ",
    " KDDKKDDDDKKDDK ",
    " KDDDDDKKDDDDDK ",
    "  KDDDPPPPDDDK  ",
    "   KKPPPPPPKK   ",
    "    KPPPPPPK    ",
    "   KKKK  KKKKK  ",
    "  KKKKK   KKKK  ",
    "                ",
]
MOUSE_B = [
    "                ",
    "                ",
    "   KK      KK   ",
    "  KDDK    KDDK  ",
    "  KDPDKKKKDPDK  ",
    "   KDDDDDDDDK   ",
    "  KDDDDDDDDDDK  ",
    " KDDKPDDDDPKDDK ",
    " KDDKKDDDDKKDDK ",
    " KDDDDDKKDDDDDK ",
    "  KDDDPPPPDDDK  ",
    "   KKPPPPPPKK   ",
    "    KPPPPPPK    ",
    "  KKKKK  KKKK   ",
    "  KKKK   KKKKK  ",
    "                ",
]
MOUSE_FLAT = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "   KK      KK   ",
    "  KDDKKKKKKDDK  ",
    " KDDKKDDDDKKDDK ",
    " KDDDDDDDDDDDDK ",
    "  KKPPPPPPPPKK  ",
    " KKKKK    KKKKK ",
    "                ",
]
ARMADILLO = [
    "                ",
    "     KKKKK      ",
    "    KYGGGYK     ",
    "   KGGYGGGYK    ",
    "  KGYGGGYGGGK   ",
    "  KGGGYGGGYGK   ",
    " KYGGGGYGGGGYK  ",
    " KGGYGGGGYGGGK  ",
    " KKKKKKKKKKKKK  ",
    "KYYKYYKYYKYYKK  ",
    "KYYYYYYYYYYYYK K",
    " KYYYYYYYYYYYKKY",
    "  KYYKKKKKYYKYYK",
    "  KYYK   KYYKKK ",
    "  KKKK   KKKK   ",
    "                ",
]
SHELL = [
    "                ",
    "                ",
    "                ",
    "     KKKKKK     ",
    "   KKGGYYGGKK   ",
    "  KGGYGGGGYGGK  ",
    " KGYGGGYYGGGYGK ",
    " KGGGGYGGYGGGGK ",
    " KGGGYGGGGYGGGK ",
    " KKKKKKKKKKKKKK ",
    " KYYKYYYYYYKYYK ",
    " KYYYYYYYYYYYYK ",
    "  KKYYYYYYYYKK  ",
    "    KKKKKKKK    ",
    "                ",
    "                ",
]
BEETLE = [
    "                ",
    "                ",
    "                ",
    "     KKKKKK     ",
    "   KKGGGGGGKK   ",
    "  KGGGGGGGGGGK  ",
    " KGGGGGGGGGGGGK ",
    " KGGGGGGGGGGGGK ",
    "KGGGGGGGGGGGGGGK",
    "KKKKKKKKKKKKKKKK",
    "KYKKKYYYYKKKYKKK",
    " KKKYYYYYYKKKKK ",
    "  KYYYKKYYYK    ",
    "  KKKK  KKKK    ",
    "                ",
    "                ",
]
OWL = [
    "                ",
    " KK          KK ",
    "KPPK  KKKK  KPPK",
    "KPPPKKDDDDKKPPPK",
    " KPPKDDDDDDKPPK ",
    "  KKDPKDDPKDKK  ",
    "   KDPKDDPKDK   ",
    "   KDDDPPDDDK   ",
    "   KDDDKKDDDK   ",
    "    KDDDDDDK    ",
    "    KDPPPPDK    ",
    "    KDPPPPDK    ",
    "     KDDDDK     ",
    "     KK  KK     ",
    "    KKK  KKK    ",
    "                ",
]
BOSS_TOP = [
    "   K  K   K  K  ",
    "  KYK KYK KYKKYK",
    "  KYYKKYYKKYYK  ",
    " KGGGGGGGGGGGK  ",
    "KGGGGGGGGGGGGGK ",
    "KGGYYKGGGGGGGGK ",
    "KGGYKKGGGGGGGGK ",
    "KGGGGGGGGGKGGGK ",
    "KYYYYYYGGGKKKK  ",
    "KYKYKYKGGGGK    ",
    " KYYYYYGGGGGK   ",
    "  KKKKGGGGGGGK  ",
    "   KYYYYGGGGGGK ",
    "  KYYKYYKGGGGGGK",
    " KYYKYYKYYGGGGGK",
    " KYKYYKYYKGGGGGK",
]
BOSS_BOT = [
    " KYYKYYKYYGGGGK ",
    "  KYYYYYYGGGGGK ",
    "   KKYYYYGGGGK  ",
    "    KYYYYGGGGK  ",
    "   KGGGGGGGGGGK ",
    "  KGGGKKGGGGGGK ",
    "  KGGK  KGGGGK  ",
    "  KGGK  KGGGGK  ",
    " KGGGK  KGGGGGK ",
    " KYYYK  KYYYYYK ",
    "KYKYK   KYKYKYK ",
    "KKKKK   KKKKKKK ",
    "                ",
    "                ",
    "                ",
    "                ",
]
COIN = [
    "                ",
    "      KKKK      ",
    "     KYYYYK     ",
    "    KYYGGYYK    ",
    "    KYGYYYYK    ",
    "    KYGYYYYK    ",
    "    KYGYYYYK    ",
    "    KYGYYYYK    ",
    "    KYGYYYYK    ",
    "    KYGYYYYK    ",
    "    KYYGGYYK    ",
    "     KYYYYK     ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
]
MILK = [
    "                ",
    "     KKKKKK     ",
    "     KRRRRK     ",
    "     KKKKKK     ",
    "      KWWK      ",
    "     KWWWWK     ",
    "    KWWWWWWK    ",
    "   KWWWWWWWWK   ",
    "   KRRRRRRRRK   ",
    "   KRWRRRRWRK   ",
    "   KRRRRRRRRK   ",
    "   KWWWWWWWWK   ",
    "   KWWWWWWWWK   ",
    "   KWWWWWWWWK   ",
    "    KKKKKKKK    ",
    "                ",
]
GEM = [
    "                ",
    "     KKKKKK     ",
    "   KKYYYYYYKK   ",
    "  KYYGGGGGGYYK  ",
    "  KYGGYYYYGGYK  ",
    "  KYYGGGGGGYYK  ",
    "   KKYYYYYYKK   ",
    "     KKKKKK     ",
    "       KK       ",
    "  KKK  KG  KKK  ",
    " KGGGK KG KGGGK ",
    "  KGGGKKGKGGGK  ",
    "   KKGGGGGGKK   ",
    "     KKGGKK     ",
    "       KK       ",
    "                ",
]
ORB = [
    "                ",
    "                ",
    "                ",
    "                ",
    "      KKKK      ",
    "     KRRRWK     ",
    "    KRRWWWRK    ",
    "    KRWWWRRK    ",
    "    KRRWRRRK    ",
    "     KRRRRK     ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]
BRICK_SPR = [
    "PPPPPPPPPPPPPPPP",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "DDDDDDDKDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "DDDKDDDDDDDKDDDD",
    "KKKKKKKKKKKKKKKK",
]
USED_SPR = USED
DEBRIS = [
    "                ",
    "                ",
    "                ",
    "                ",
    "     KKKK       ",
    "    KDDDDK      ",
    "   KDDPDDDK     ",
    "   KDPDDDDDK    ",
    "   KDDDDDDDK    ",
    "    KDDDDDK     ",
    "     KKKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]
FLAG = [
    "KKKKKKKKKKKKKKK ",
    "KWWWWWWWWWWWWK  ",
    " KWWWWRRWWWWK   ",
    "  KWWRWWRWWK    ",
    "   KWRWWRWK     ",
    "    KWRRWK      ",
    "     KWWK       ",
    "      KK        ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]
BLANK = ["SSSSSSSSSSSSSSSS"] * 16  # sky cover, SNES only (see main.maco)

SPRITES: dict[str, list[str]] = {
    "cat_idle_r": CAT_IDLE, "cat_idle_l": mirror(CAT_IDLE),
    "cat_walk_r": CAT_WALK, "cat_walk_l": mirror(CAT_WALK),
    "cat_jump_r": CAT_JUMP, "cat_jump_l": mirror(CAT_JUMP),
    "cat_dead": CAT_DEAD,
    "big_top_r": BIG_TOP, "big_top_l": mirror(BIG_TOP),
    "big_bot_r": BIG_BOT, "big_bot_l": mirror(BIG_BOT),
    "big_botw_r": BIG_BOT_W, "big_botw_l": mirror(BIG_BOT_W),
    "fire_top_r": recolor(BIG_TOP, FIRE_MAP), "fire_top_l": mirror(recolor(BIG_TOP, FIRE_MAP)),
    "fire_bot_r": recolor(BIG_BOT, FIRE_MAP), "fire_bot_l": mirror(recolor(BIG_BOT, FIRE_MAP)),
    "fire_botw_r": recolor(BIG_BOT_W, FIRE_MAP), "fire_botw_l": mirror(recolor(BIG_BOT_W, FIRE_MAP)),
    "mouse_a": MOUSE_A, "mouse_b": MOUSE_B, "mouse_flat": MOUSE_FLAT,
    "armadillo_l": ARMADILLO, "armadillo_r": mirror(ARMADILLO), "shell": SHELL,
    "beetle_l": BEETLE, "beetle_r": mirror(BEETLE),
    "owl_a": OWL, "owl_b": mirror(OWL),
    "boss_top": BOSS_TOP, "boss_bot": BOSS_BOT,
    "coin": COIN, "milk": MILK, "gem": GEM, "orb": ORB,
    "brick": BRICK_SPR, "used": USED_SPR, "debris": DEBRIS, "flag": FLAG,
    "blank": BLANK,
}


# ---- validation & writers -----------------------------------------------------
def check_set(name: str, rows: list[str], sets: list[set[str]], transparent: str) -> None:
    if len(rows) != 16 or any(len(r) != 16 for r in rows):
        raise ValueError(f"{name}: must be 16x16")
    used = {c for r in rows for c in r} - {transparent}
    if not any(used <= s for s in sets):
        raise ValueError(f"{name}: colours {sorted(used)} do not fit one palette set")


def write_bmp(path: Path, rows: list[str], palette: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    stride = (16 * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(rows):
        for ch in row:
            r, g, b = palette[ch]
            pixels.extend((b, g, r))
        pixels.extend(b"\0" * (stride - 48))
    header = b"BM" + struct.pack("<IHHI", 54 + len(pixels), 0, 0, 54)
    header += struct.pack("<IiiHHIIiiII", 40, 16, 16, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + pixels)


def write_png(path: Path, palette: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    w = 16 * len(MASTER_TILES)
    raw = bytearray()
    for y in range(16):
        raw.append(0)
        for _name, _solid, tile in MASTER_TILES:
            for ch in tile[y]:
                if ch == ".":
                    raw.extend((0, 0, 0, 0))
                else:
                    raw.extend((*palette[ch], 255))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, 16, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
                     + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def write_tsj() -> None:
    n = len(MASTER_TILES)
    tsj = {
        "type": "tileset", "name": "tileset_master", "tilewidth": 16, "tileheight": 16,
        "columns": n, "tilecount": n, "image": "tileset_master.png",
        "imagewidth": 16 * n, "imageheight": 16,
        "tiles": [{"id": i, "type": name,
                   "properties": [{"name": "solid", "type": "bool", "value": solid}]}
                  for i, (name, solid, _rows) in enumerate(MASTER_TILES)],
    }
    (TILES_DIR / "tileset_master.tsj").write_text(json.dumps(tsj, indent=2) + "\n", encoding="utf-8")


def write_audio() -> None:
    AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    # Original bouncy overworld loop (not a transcription of any Nintendo tune).
    notes = [
        (523, 6), (659, 6), (784, 6), (659, 6), (698, 6), (880, 6), (784, 12),
        (0, 6), (659, 6), (587, 6), (523, 6), (587, 6), (659, 12), (0, 6),
        (440, 6), (523, 6), (587, 6), (523, 6), (494, 6), (587, 6), (523, 12),
        (0, 6),
    ]  # kept short: the SNES port renders the loop to one BRR sample
    lines = ["# Sir Whiskers: Paw Quest - overworld loop (original)"]
    lines += [f"{f} {d}" for f, d in notes]
    (AUDIO_DIR / "music_meadow.m8t").write_text("\n".join(lines) + "\n", encoding="ascii")
    sfx = ["# jump / coin / stomp blip", "988 2", "1319 3", "1760 3"]
    (AUDIO_DIR / "sfx_paw.m8t").write_text("\n".join(sfx) + "\n", encoding="ascii")
    # PCM copies of the same tones for ports without a tone driver
    # (desktop, PS1, Dreamcast, N64, ...).
    write_wav(AUDIO_DIR / "music_meadow.wav", notes)
    write_wav(AUDIO_DIR / "sfx_paw.wav", [(988, 2), (1319, 3), (1760, 3)])


def write_wav(path: Path, notes: list[tuple[int, int]], rate: int = 22050) -> None:
    import wave
    data = bytearray()
    for freq, frames in notes:
        count = rate * frames // 60
        for i in range(count):
            if freq == 0:
                data.append(128)
            else:
                data.append(128 + 40 if (i * freq * 2 // rate) % 2 == 0 else 128 - 40)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(rate)
        w.writeframes(bytes(data))


def main() -> None:
    for name, _solid, rows in MASTER_TILES:
        check_set(f"tile {name}", rows, BG_SETS, ".")
    spr_rgb = dict(SPR_RGB, S=(92, 148, 252))
    spr_gb = dict(SPR_GB, S=(255, 255, 255))
    for name, rows in SPRITES.items():
        if name != "blank":
            check_set(f"sprite {name}", rows, SPR_SETS, " ")
        write_bmp(SPR_COLOR_DIR / f"{name}.bmp", rows, spr_rgb)
        write_bmp(SPR_GB_DIR / f"{name}.bmp", rows, spr_gb)
    write_png(TILES_DIR / "tileset_master.png", TILE_RGB)
    write_png(TILES_DIR / "gb" / "tileset_master.png", TILE_GB)
    write_tsj()
    write_audio()
    print(f"assets: {len(MASTER_TILES)} tiles, {len(SPRITES)} sprites, 2 audio files")


if __name__ == "__main__":
    main()
