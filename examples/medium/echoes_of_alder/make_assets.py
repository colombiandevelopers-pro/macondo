# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate all original resources for Echoes of Alder.

The game is a Zelda-style top-down adventure: a two-screen overworld, a house
interior, and a cave, each drawn as one 16-column play screen under a fixed
HUD band.  Every sprite, tile, map, script map and tone is original.

Run:
    python examples/medium/echoes_of_alder/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, put, rect, render_wav,
                         script_map_calls, tiled_map, tile_sheet, tileset_json,
                         tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'
CONFIG = HERE / 'config'

# Original sprite colours.  Each 8x8 quadrant stays within three visible
# colours, which is what the NES sprite hardware (and the exporter) needs.
SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (24, 24, 32), 'W': (255, 255, 255),
    'G': (72, 200, 88), 'g': (24, 112, 48),
    'S': (248, 184, 136), 'P': (144, 64, 208),
    'B': (56, 104, 224), 'R': (224, 64, 64),
    'C': (64, 220, 240), 'Y': (248, 216, 40), 'D': (168, 104, 48),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (85, 85, 85), 'W': (255, 255, 255),
    'G': (170, 170, 170), 'g': (85, 85, 85), 'S': (170, 170, 170),
    'P': (170, 170, 170), 'B': (170, 170, 170), 'R': (170, 170, 170),
    'C': (170, 170, 170), 'Y': (170, 170, 170), 'D': (170, 170, 170),
}
# Game Boy Color allows three opaque colours plus transparency per 8x8 tile.
# The black outline is the fourth colour, so the GBC set drops it; every
# remaining pixel uses one of the sprite's two/three structural colours.
GBC_SPRITE_COLORS = dict(SPRITE_COLORS)
GBC_SPRITE_COLORS['K'] = MAGENTA

# Three background palettes plus the font palette.  Every tile stays inside
# one of these sets so the NES level exporter never needs a fifth palette.
#   P1 foliage {G,g,K} - P2 earth/house {D,d,Y} - P3 water/stone {B,S,s}
TILE_COLORS = {
    '.': None,
    'K': (24, 24, 32), 'W': (255, 255, 255),
    'G': (88, 200, 72), 'g': (32, 120, 48),
    'D': (216, 168, 96), 'd': (120, 72, 40),
    'Y': (248, 216, 40),
    'S': (176, 176, 192), 's': (88, 88, 104),
    'B': (64, 136, 240),
}
MONO_TILE_COLORS = {
    '.': None, 'K': (0, 0, 0), 'W': (255, 255, 255),
    'G': (170, 170, 170), 'g': (85, 85, 85),
    'D': (170, 170, 170), 'd': (85, 85, 85),
    'Y': (255, 255, 255), 'S': (170, 170, 170),
    's': (85, 85, 85), 'B': (85, 85, 85),
}

# --- Hero -----------------------------------------------------------------
# Four directions plus a compact swing frame for each facing.  Left is the
# side sprite flipped horizontally by the script.
HERO_DOWN = [
    "................",
    ".....KKKKKK.....",
    "....KSSSSSSK....",
    "....KSSSSSSK....",
    "....KSWSSWSK....",
    "....KSSSSSSK....",
    ".....KSSSSK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "....KGG..GGK....",
    "....KGG..GGK....",
    "....KKK..KKK....",
    "................",
]
HERO_DOWN_WALK = [
    "................",
    ".....KKKKKK.....",
    "....KSSSSSSK....",
    "....KSSSSSSK....",
    "....KSWSSWSK....",
    "....KSSSSSSK....",
    ".....KSSSSK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "...KGG....GGK...",
    "...KGG....GGK...",
    "...KKK....KKK...",
    "................",
]
HERO_UP = [
    "................",
    ".....KKKKKK.....",
    "....KggggggK....",
    "....KggggggK....",
    "....KggggggK....",
    "....KggggggK....",
    ".....KggggK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "....KGG..GGK....",
    "....KGG..GGK....",
    "....KKK..KKK....",
    "................",
]
HERO_UP_WALK = [
    "................",
    ".....KKKKKK.....",
    "....KggggggK....",
    "....KggggggK....",
    "....KggggggK....",
    "....KggggggK....",
    ".....KggggK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "...KGG....GGK...",
    "...KGG....GGK...",
    "...KKK....KKK...",
    "................",
]
HERO_SIDE = [
    "................",
    ".....KKKKK......",
    "....KSSSSSK.....",
    "....KSSSSSK.....",
    "....KSSSSWSK....",
    "....KSSSSSK.....",
    ".....KSSSK......",
    "....KGGGGGK.....",
    "...KGGWWWGGK....",
    "...KGGWWWGGK....",
    "...KGGGGGGGK....",
    "....KGGGGGK.....",
    "....KGGGGKK.....",
    "....KGG..GGK....",
    "....KKK..KKK....",
    "................",
]
HERO_SIDE_WALK = [
    "................",
    ".....KKKKK......",
    "....KSSSSSK.....",
    "....KSSSSSK.....",
    "....KSSSSWSK....",
    "....KSSSSSK.....",
    ".....KSSSK......",
    "....KGGGGGK.....",
    "...KGGWWWGGK....",
    "...KGGWWWGGK....",
    "...KGGGGGGGK....",
    "....KGGGGGK.....",
    "...KGG...GGK....",
    "...KGG...GGK....",
    "...KKK...KKK....",
    "................",
]
HERO_ATK_DOWN = [
    ".....KKKKKK.....",
    "....KSSSSSSK....",
    "....KSWSSWSK....",
    ".....KSSSSK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "....KGG..GGK....",
    ".....KWWWWK.....",
    "......KWWK......",
    "......KWWK......",
    ".......KK.......",
    "................",
    "................",
    "................",
]
HERO_ATK_UP = [
    "................",
    "................",
    ".......KK.......",
    "......KWWK......",
    "......KWWK......",
    ".....KWWWWK.....",
    "....KGGGGGGK....",
    "...KGGWWWWGGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
    "....KGG..GGK....",
    "....KGG..GGK....",
    "....KKK..KKK....",
    "................",
    "................",
    "................",
]
HERO_ATK_SIDE = [
    "................",
    ".....KKKKK......",
    "....KSSSSSK.....",
    "....KSSSSWSK....",
    ".....KSSSK......",
    "....KGGGGGK.....",
    "...KGGWWWGGK....",
    "...KGGGGGGGK....",
    "....KGGGGGKWWK..",
    "....KGGGGKKWWK..",
    "....KGG..GGKWK..",
    "....KKK..KKK....",
    "................",
    "................",
    "................",
    "................",
]

# --- Villagers and enemies ------------------------------------------------
ELDER = [
    "................",
    "......SSSS......",
    ".....SSSSSS.....",
    "......SSSS......",
    ".....WWWWWW.....",
    "....WWWWWWWW....",
    "...WWWWWWWWWW...",
    "...WWWSSSSWWW...",
    "...WWWSSSSWWW...",
    "...WWWWWWWWWW...",
    "....WWWWWWWW....",
    ".....WWWWWW.....",
    "....WWWWWWWW....",
    "....WW....WW....",
    "....WW....WW....",
    "................",
]
HEALER = [
    "................",
    "......SSSS......",
    ".....SSSSSS.....",
    "......SSSS......",
    ".....BBBBBB.....",
    "....BBBBBBBB....",
    "...BBBWWWWBBB...",
    "...BBWWWWWWBB...",
    "...BBWWWWWWBB...",
    "...BBBBBBBBBB...",
    "....BBBBBBBB....",
    ".....BBBBBB.....",
    "....BBBBBBBB....",
    "....BB....BB....",
    "....BB....BB....",
    "................",
]
VILLAGER = [
    "................",
    "......SSSS......",
    ".....SSSSSS.....",
    "......SSSS......",
    ".....GGGGGG.....",
    "....GGGGGGGG....",
    "...GGGWWWWGGG...",
    "...GGWWWWWWGG...",
    "...GGWWWWWWGG...",
    "...GGGGGGGGGG...",
    "....GGGGGGGG....",
    ".....GGGGGG.....",
    "....GGGGGGGG....",
    "....GG....GG....",
    "....GG....GG....",
    "................",
]
SLIME = [
    "................",
    "................",
    ".....KKKKKK.....",
    "...KKGGGGGGKK...",
    "..KGGWWGGWWGGK..",
    ".KGGGWGGGGWGGGK.",
    ".KGGGGGGGGGGGGK.",
    ".KGGgggggggggGK.",
    ".KGGgggggggggGK.",
    "..KGGGGGGGGGGK..",
    "...KKGGGGGGKK...",
    "....KKK..KKK....",
    "................",
    "................",
    "................",
    "................",
]
SLIME_HOP = [
    "................",
    "................",
    "................",
    "................",
    ".....KKKKKK.....",
    "...KKGGGGGGKK...",
    "..KGGWWGGWWGGK..",
    ".KGGGWGGGGWGGGK.",
    ".KGGGGGGGGGGGGK.",
    ".KGGgggggggggGK.",
    "..KGGGGGGGGGGK..",
    "...KKK....KKK...",
    "................",
    "................",
    "................",
    "................",
]
BAT = [
    "................",
    "................",
    "..KK........KK..",
    ".KPPK......KPPK.",
    "KPPPPP.KK.PPPPPK",
    "KPPPPP.KK.PPPPPK",
    "..KPPP.KK.PPPK..",
    "....KKKKKKKK....",
    ".....KWWWWK.....",
    ".....KWPPWK.....",
    "......KKKK......",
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
    "................",
    "....KKKKKKKK....",
    "..KKPPPPPPPPKK..",
    ".KPPPWWWWWWPPPK.",
    "KPPPPKWPPWKPPPPK",
    "KPPPK.KKKK.KPPPK",
    ".KKK........KKK.",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
GUARDIAN = [
    "................",
    "....KKKKKKKK....",
    "...KRRRRRRRRK...",
    "..KRRYYYYYYRRK..",
    "..KRYRRRRRRYRK..",
    "..KRRYWWWWYRRK..",
    "..KRRYRRRRRYRK..",
    "..KRRRRRRRRRRK..",
    ".KRRRRYYYYRRRRK.",
    ".KRRYYYYYYYYRRK.",
    ".KRRRRRRRRRRRRK.",
    "..KRRRRRRRRRRK..",
    "...KRRKKKKRRK...",
    "...KKK....KKK...",
    "................",
    "................",
]
GEM = [
    "................",
    "................",
    "......KKKK......",
    "....KKCCCCKK....",
    "...KCCWWWWCCK...",
    "..KCCWWCCWWCCK..",
    "..KCCWCCCCWCCK..",
    "..KCCCCCCCCCCK..",
    "...KCCCCCCCCK...",
    "....KCCCCCCK....",
    ".....KCCCCK.....",
    "......KCCK......",
    ".......KK.......",
    "................",
    "................",
    "................",
]

# --- Items and HUD -------------------------------------------------------
HEART = [
    "................",
    "................",
    "...KK....KK.....",
    "..KRRK..KRRK....",
    ".KRRRRKKRRRRK...",
    ".KRRRRRRRRRRK...",
    ".KRRRRRRRRRRK...",
    "..KRRRRRRRRK....",
    "...KRRRRRRK.....",
    "....KRRRRK......",
    ".....KRRK.......",
    "......KK........",
    "................",
    "................",
    "................",
    "................",
]
HEART_EMPTY = [
    "................",
    "................",
    "...KK....KK.....",
    "..KsSK..KSsK....",
    ".KsSSSKKSSSsK...",
    ".KsSSSSSSSSsK...",
    ".KsSSSSSSSSsK...",
    "..KsSSSSSSsK....",
    "...KsSSSSsK.....",
    "....KsSSsK......",
    ".....KsSK.......",
    "......KK........",
    "................",
    "................",
    "................",
    "................",
]
KEY = [
    "................",
    "................",
    ".....KKKK.......",
    "....KYYYYK......",
    "....KYKKYK......",
    "....KYYYYK......",
    ".....KYYK.......",
    "......YY........",
    "......YYYY......",
    "......YY........",
    "......YYYY......",
    "......YY........",
    "......YY........",
    "................",
    "................",
    "................",
]
SWORD = [
    "................",
    ".........KK.....",
    "........KWWK....",
    ".......KWWK.....",
    "......KWWK......",
    ".....KWWK.......",
    "....KWWK........",
    "...KWWK.........",
    "..KWWK..........",
    ".KSSK...........",
    "KSSK............",
    ".KSK............",
    "..KK............",
    "................",
    "................",
    "................",
]
RELIC_A = [
    "................",
    "......KKKK......",
    "....KKCCCCKK....",
    "...KCCWWWWCCK...",
    "..KCWWCCCCWWCK..",
    "..KCWCCWWCCWCK..",
    "..KCWCCWWCCWCK..",
    "..KCWWCCCCWWCK..",
    "...KCCWWWWCCK...",
    "....KKCCCCKK....",
    "......KKKK......",
    "................",
    "................",
    "................",
    "................",
    "................",
]
RELIC_B = [
    "................",
    "......KKKK......",
    "....KKRRRRKK....",
    "...KRRWWWWRRK...",
    "..KRWWRRRRWRRK..",
    "..KRWRWWWWRWRK..",
    "..KRWRWWWWRWRK..",
    "..KRWWRRRRWRRK..",
    "...KRRWWWWRRK...",
    "....KKRRRRKK....",
    "......KKKK......",
    "................",
    "................",
    "................",
    "................",
    "................",
]
CHEST = [
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    ".KYDDDDDDDDDDYK.",
    ".KYDYYYYYYYYDYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYYYYYYYYYYYYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYDYYYYYYYYDYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYYYYYYYYYYYYK.",
    "..KKKKKKKKKKKK..",
    "................",
    "................",
    "................",
    "................",
]
HUD_MAP = [
    "SSSSSSSSSSSSSSSS",
    "SKKKKKKKKKKKKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKGGGKKKGGGKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKKKKKKKKKKKKKS",
    "SSSSSSSSSSSSSSSS",
    "................",
    "................",
    "................",
]
HUD_MAP_CAVE = [
    "SSSSSSSSSSSSSSSS",
    "SKKKKKKKKKKKKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKBBBKKKBBBKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKKKKKKKKKKKKKS",
    "SKKKKKKKKKKKKKKS",
    "SSSSSSSSSSSSSSSS",
    "................",
    "................",
    "................",
]
HUD_DOT = [
    "................",
    "................",
    "................",
    "................",
    "................",
    ".....KKKK.......",
    ".....KWWK.......",
    ".....KWWK.......",
    ".....KKKK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

SPRITES = {
    'hero_down.bmp': HERO_DOWN,
    'hero_up.bmp': HERO_UP,
    'hero_side.bmp': HERO_SIDE,
    'hero_down_walk.bmp': HERO_DOWN_WALK,
    'hero_up_walk.bmp': HERO_UP_WALK,
    'hero_side_walk.bmp': HERO_SIDE_WALK,
    'hero_atk_down.bmp': HERO_ATK_DOWN,
    'hero_atk_up.bmp': HERO_ATK_UP,
    'hero_atk_side.bmp': HERO_ATK_SIDE,
    'elder.bmp': ELDER,
    'healer.bmp': HEALER,
    'villager.bmp': VILLAGER,
    'slime.bmp': SLIME,
    'slime_hop.bmp': SLIME_HOP,
    'bat.bmp': BAT,
    'bat2.bmp': BAT2,
    'guardian.bmp': GUARDIAN,
    'gem.bmp': GEM,
    'heart.bmp': HEART,
    'heart_empty.bmp': HEART_EMPTY,
    'key.bmp': KEY,
    'sword.bmp': SWORD,
    'relic_a.bmp': RELIC_A,
    'relic_b.bmp': RELIC_B,
    'chest.bmp': CHEST,
    'hud_map.bmp': HUD_MAP,
    'hud_map_cave.bmp': HUD_MAP_CAVE,
    'hud_dot.bmp': HUD_DOT,
}

# --- Background tiles -----------------------------------------------------
GRASS = [
    "GGGGGGGGGGGGGGGG",
    "GGgGGGGGGGGGGGGG",
    "GGgGGGGGGGGGgGGG",
    "GGGGGGGGGGGGgGGG",
    "GGGGGGGGGGGGGGGG",
    "GGGGgGGGGGGGGGGG",
    "GGGGgGGGGgGGGGGG",
    "GGGGGGGGGGgGGGGG",
    "GGGGGGGGGGGGGGGG",
    "GGgGGGGGGGGGGGGG",
    "GGgGGGGGGGGGGgGG",
    "GGGGGGGGGGGGGgGG",
    "GGGGGGGGGGGGGGGG",
    "GGGGGGGgGGGGGGGG",
    "GGGGGGGgGGGGGGGG",
    "GGGGGGGGGGGGGGGG",
]
GRASS_DARK = [
    "gggggggggggggggg",
    "ggGggggggggggggg",
    "ggGgggggggggGggg",
    "ggggggggggggGggg",
    "gggggggggggggggg",
    "ggggGggggggggggg",
    "ggggGggggGgggggg",
    "ggggggggggGggggg",
    "gggggggggggggggg",
    "ggGggggggggggggg",
    "ggGggggggggggGgg",
    "ggggggggggggGggg",
    "gggggggggggggggg",
    "gggggggGgggggggg",
    "gggggggGgggggggg",
    "gggggggggggggggg",
]
DIRT = [
    "DDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDdDDD",
    "DDdDDDDdDDDDdDDD",
    "DDDDDDDdDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDdDDDDDDDdDDD",
    "DDDDdDDDDDDDdDDD",
    "DDDDDDDDDDDDDDDD",
    "DDdDDDDDDDDDdDDD",
    "DDdDDDDdDDDDDDDD",
    "DDDDDDDdDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDdDDDDDDDdDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDdDDDDDDD",
    "DDDDDDDDDDDDDDDD",
]
WATER = [
    "BBBBBBBBBBBBBBBB",
    "BBBBSSBBBBBBBBBB",
    "BBBSSSSBBBBBSSBB",
    "BBBBSSBBBBBBSSBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBSSBBBB",
    "BBBBBSSBBSSSSBBB",
    "BBBBBBBBBBSSBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBSSBBBBBBBBBBB",
    "BBSSSSBBBBBBSSBB",
    "BBBSSBBBBBBBSSBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
]
TREE = [
    "..KKKKKKKKKKKK..",
    ".KGGGGGGGGGGGGK.",
    "KGGgGGGGGGGgGGGK",
    "KGGgGGGGGGGgGGGK",
    "KGGGGGGGGGGGGGGK",
    "KGGGGgGGGGGgGGGK",
    "KGGGGgGGGGGgGGGK",
    "KGGGGGGGGGGGGGGK",
    ".KGGGGGGGGGGGGK.",
    "..KKKGGGGGGKKK..",
    "....KKKggKKK....",
    "......KggK......",
    "......KggK......",
    "......KggK......",
    "......KKKK......",
    "................",
]
WALL = [
    "DDDDDDDDDDDDDDDD",
    "DddDDDDDddDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDdddDDDDDddd",
    "DDDDDDDDDDDDDDDD",
    "DDddDDDDDDDDddDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDddDDDDDDD",
    "DDddDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDdddDD",
    "DDddDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDdddDDDDDddd",
    "DDDDDDDDDDDDDDDD",
]
ROOF = [
    "dddddddddddddddd",
    "dDDDDDDdDDDDDDDd",
    "dDDDDDDdDDDDDDDd",
    "dddddddddddddddd",
    "DDDdDDDDDDDdDDDD",
    "DDDdDDDDDDDdDDDD",
    "dddddddddddddddd",
    "dDDDDDDdDDDDDDDd",
    "dDDDDDDdDDDDDDDd",
    "dddddddddddddddd",
    "DDDdDDDDDDDdDDDD",
    "DDDdDDDDDDDdDDDD",
    "dddddddddddddddd",
    "dDDDDDDdDDDDDDDd",
    "dDDDDDDdDDDDDDDd",
    "dddddddddddddddd",
]
DOOR = [
    "dddddddddddddddd",
    "dYYYYYYYYYYYYYYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddYYYYddddYd",
    "dYddddYYYYddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYddddddddddddYd",
    "dYYYYYYYYYYYYYYd",
    "dddddddddddddddd",
    "dddddddddddddddd",
]
ROCK = [
    "SSSSSSSSSSSSSSSS",
    "SssSSSSSSssSSSSS",
    "SssSSSSSSssSSSSS",
    "SSSSSSSSSSSSSSSS",
    "SSSSSSssSSSSSSSS",
    "SSSSSSssSSSSSSSS",
    "SSSSSSSSSSSSSSSS",
    "SSSSSSSSSSssSSSS",
    "SSSSSSSSSSssSSSS",
    "SSSSSSSSSSSSSSSS",
    "SSSSssSSSSSSSSSS",
    "SSSSssSSSSSSSSSS",
    "SSSSSSSSSSSSSSSS",
    "SSSSSSSSSSssSSSS",
    "SSSSSSSSSSssSSSS",
    "SSSSSSSSSSSSSSSS",
]
FLOOR = [
    "ssssssssssssssss",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "ssssssssssssssss",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "ssssssssssssssss",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "ssssssssssssssss",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
    "sSSSSSSSSSSSSSSs",
]
CAVE_WALL = [
    "ssssssssssssssss",
    "ssSSssssssSSssss",
    "ssSSssssssSSssss",
    "ssssssssssssssss",
    "ssssssssssssSSss",
    "ssssssssssssSSss",
    "ssssssssssssssss",
    "ssSSssssssssssss",
    "ssSSssssssssssss",
    "ssssssssssssssss",
    "ssssssSSssssssss",
    "ssssssSSssssssss",
    "ssssssssssssssss",
    "ssssssssssssSSss",
    "ssssssssssssSSss",
    "ssssssssssssssss",
]
CHEST_TILE = [
    "................",
    "................",
    "..KKKKKKKKKKKK..",
    ".KYDDDDDDDDDDYK.",
    ".KYDYYYYYYYYDYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYYYYYYYYYYYYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYDYYYYYYYYDYK.",
    ".KYDDDDDDDDDDYK.",
    ".KYYYYYYYYYYYYK.",
    "..KKKKKKKKKKKK..",
    "................",
    "................",
    "................",
    "................",
]
FLOWER = [
    "................",
    "................",
    "......YY........",
    ".....YYYY.......",
    "......YY........",
    "......dd........",
    "......dd........",
    ".....dddd.......",
    "......dd........",
    "......dd........",
    "......dd........",
    "................",
    "................",
    "................",
    "................",
    "................",
]
SIGN = [
    "................",
    "..dddddddddddd..",
    "..dYYYYYYYYYYd..",
    "..dYddddddddYd..",
    "..dYdYYYYYYdYd..",
    "..dYddddddddYd..",
    "..dYYYYYYYYYYd..",
    "..dddddddddddd..",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "................",
    "................",
    "................",
    "................",
]
BRIDGE = [
    "DDDDDDDDDDDDDDDD",
    "dddddddddddddddd",
    "DdDdDdDdDdDdDdDd",
    "dddddddddddddddd",
    "DDDDDDDDDDDDDDDD",
    "dddddddddddddddd",
    "DdDdDdDdDdDdDdDd",
    "dddddddddddddddd",
] * 2
STAIRS = [
    "SSSSSSSSSSSSSSSS",
    "ssssssssssssssss",
    "SSSSSSSSSSSSSSSS",
    "ssssssssssssssss",
    "SSSSSSSSSSSSSSSS",
    "ssssssssssssssss",
    "SSSSSSSSSSSSSSSS",
    "ssssssssssssssss",
] * 2
FENCE = [
    "................",
    "..dd........dd..",
    "..dd........dd..",
    "..dddddddddddd..",
    "..dd........dd..",
    "..dd........dd..",
    "..dddddddddddd..",
    "..dd........dd..",
    "..dd........dd..",
    "..dddddddddddd..",
    "..dd........dd..",
    "..dd........dd..",
    "..dddddddddddd..",
    "..dd........dd..",
    "..dd........dd..",
    "................",
]
TORCH = [
    "................",
    "......YY........",
    ".....YYYY.......",
    "......YY........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "......dd........",
    "................",
]
RUG = [
    "dddddddddddddddd",
    "dDddddddddddddDd",
    "ddYddddddddddYdd",
    "dddddddddddddddd",
    "ddddddYddYdddddd",
    "dddddddddddddddd",
    "dDddddddddddddDd",
    "dddddddddddddddd",
    "ddYddddddddddYdd",
    "ddddddYddYdddddd",
    "dddddddddddddddd",
    "dDddddddddddddDd",
    "dddddddddddddddd",
    "dddddddddddddddd",
    "dddddddddddddddd",
    "dddddddddddddddd",
]
TABLE = [
    "................",
    "................",
    "..dddddddddddd..",
    "..dDDDDDDDDDDd..",
    "..dDDDDDDDDDDd..",
    "..dDDDDDDDDDDd..",
    "..dDDDDDDDDDDd..",
    "..dDDDDDDDDDDd..",
    "..dddddddddddd..",
    "....dd....dd....",
    "....dd....dd....",
    "....dd....dd....",
    "................",
    "................",
    "................",
    "................",
]
PILLAR = [
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSSSSSSSSSK",
    "KSSssSSSSssSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KSSssSSSSssSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSSSSSSSSSK",
    "KSSssSSSSssSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KSSssSSSSssSSSSK",
    "KSSSSSSSSSSSSSSK",
    "KKKKKKKKKKKKKKKK",
]
ROCK_FLOOR = [
    "ssssssssssssssss",
    "ssSSssssssSSssss",
    "ssssssssssssssss",
    "ssssssSSssssssSS",
    "ssssssssssssssss",
    "ssSSssssssSSssss",
    "ssssssssssssssss",
    "ssssssSSssssssSS",
    "ssssssssssssssss",
    "ssSSssssssSSssss",
    "ssssssssssssssss",
    "ssssssSSssssssSS",
    "ssssssssssssssss",
    "ssSSssssssSSssss",
    "ssssssssssssssss",
    "ssssssSSssssssSS",
]
VOID = ["KKKKKKKKKKKKKKKK"] * 16
WELL = [
    "................",
    "....SSSSSSSS....",
    "..SSssssssssSS..",
    "..SsBBBBBBBBsS..",
    "..SsBBBBBBBBsS..",
    "..SSssssssssSS..",
    "....SSSSSSSS....",
    "......SSSS......",
    "......SsSS......",
    "......SsSS......",
    "......SsSS......",
    "......SsSS......",
    "......SsSS......",
    "......SsSS......",
    "......SSSS......",
    "................",
]

TILES = [GRASS, DIRT, WATER, TREE, WALL, ROOF, DOOR, ROCK, FLOOR, CAVE_WALL,
         CHEST_TILE, FLOWER, SIGN, BRIDGE, STAIRS, FENCE, TORCH, RUG, TABLE,
         PILLAR, GRASS_DARK, ROCK_FLOOR, VOID, WELL]


def _flat(top, bottom):
    return [top * 16] * 8 + [bottom * 16] * 8


# The SNES rasterises 16x16 cells at 12.8x14.9 pixels, so detailed 8x8 art
# explodes into hundreds of unique VRAM tiles.  The SNES build uses this
# low-frequency variant; every other target keeps the detailed art above.
SNES_TILES = [
    _flat('G', 'g'), _flat('D', 'd'), _flat('B', 'S'), _flat('G', 'K'),
    _flat('D', 'd'), _flat('d', 'D'), _flat('d', 'Y'), _flat('S', 's'),
    _flat('s', 'S'), _flat('s', 'K'), _flat('D', 'Y'), _flat('G', 'Y'),
    _flat('D', 'd'), _flat('D', 'd'), _flat('S', 's'), _flat('G', 'K'),
    _flat('d', 'Y'), _flat('d', 'D'), _flat('D', 'd'), _flat('S', 's'),
    _flat('g', 'G'), _flat('s', 'S'), _flat('K', 'K'), _flat('S', 'B'),
]

# Tile indexes (0-based).
(T_GRASS, T_DIRT, T_WATER, T_TREE, T_WALL, T_ROOF, T_DOOR, T_ROCK, T_FLOOR,
 T_CAVE_WALL, T_CHEST, T_FLOWER, T_SIGN, T_BRIDGE, T_STAIRS, T_FENCE,
 T_TORCH, T_RUG, T_TABLE, T_PILLAR, T_GRASS_DARK, T_ROCK_FLOOR, T_VOID,
 T_WELL) = range(24)
T_PATH = T_DIRT
SOLID = {T_WATER, T_TREE, T_WALL, T_ROOF, T_ROCK, T_CAVE_WALL, T_CHEST,
         T_SIGN, T_FENCE, T_TABLE, T_PILLAR, T_VOID, T_WELL, T_TORCH}


def gid(tile):
    return tile + 1


def place_house(data, x, y):
    # 5x4 footprint: two roof rows, two wall rows, centre door in the lower row.
    rect(data, x, y, 5, 2, gid(T_ROOF))
    rect(data, x, y + 2, 5, 2, gid(T_WALL))
    put(data, x + 2, y + 3, gid(T_DOOR))


def place_cave(data, x, y):
    # 5x3 rock face with a door in the bottom centre.
    rect(data, x, y, 5, 3, gid(T_ROCK))
    put(data, x + 2, y + 2, gid(T_DOOR))


def village_map():
    """Full 40-column scrolling village & east woodland bounded by trees at cols 0 and 39."""
    data = blank_map(40, 15, gid(T_GRASS))
    # HUD band at the top of the map.
    rect(data, 0, 0, 40, 3, gid(T_VOID))
    # Bottom fence border.
    for x in range(40):
        put(data, x, 14, gid(T_FENCE))

    # Upper tree canopy across the whole strip.
    for x in range(40):
        put(data, x, 3, gid(T_TREE))
    place_house(data, 2, 4)      # elder house, door (4, 7)
    place_cave(data, 28, 4)      # cave mouth in east woodland, door (30, 6)

    # Outer tree borders at the real map edges (cols 0 and 39).
    for y in range(4, 14):
        put(data, 0, y, gid(T_TREE))
        put(data, 39, y, gid(T_TREE))

    # Main road from col 1 to col 38 and up to the house and cave doors.
    for x in range(1, 39):
        put(data, x, 12, gid(T_PATH))
    for y in range(8, 12):
        put(data, 4, y, gid(T_PATH))
    for y in range(7, 12):
        put(data, 30, y, gid(T_PATH))

    # Pond and scenery across west village and east woodland.
    rect(data, 7, 9, 2, 2, gid(T_WATER))
    put(data, 1, 13, gid(T_SIGN))
    put(data, 3, 8, gid(T_FLOWER))
    put(data, 6, 8, gid(T_FLOWER))
    put(data, 9, 8, gid(T_FLOWER))
    put(data, 14, 9, gid(T_FLOWER))
    put(data, 6, 13, gid(T_FLOWER))
    put(data, 10, 13, gid(T_FLOWER))
    put(data, 17, 9, gid(T_WELL))
    put(data, 15, 7, gid(T_TREE))
    put(data, 20, 6, gid(T_TREE))
    put(data, 23, 8, gid(T_TREE))
    put(data, 21, 13, gid(T_FLOWER))
    put(data, 26, 10, gid(T_FLOWER))
    put(data, 34, 9, gid(T_WELL))
    put(data, 36, 13, gid(T_FLOWER))
    return data


def interior_map():
    """Two full 20-column screens: the house (cols 0..19) and the relic cave (cols 20..39)."""
    data = blank_map(40, 15, gid(T_VOID))

    # --- House screen (cols 0..19) --------------------------------------
    rect(data, 0, 3, 20, 12, gid(T_WALL))
    rect(data, 1, 4, 18, 10, gid(T_RUG))
    put(data, 0, 12, gid(T_DOOR))
    put(data, 3, 5, gid(T_TORCH))
    put(data, 15, 5, gid(T_TORCH))
    put(data, 13, 8, gid(T_TABLE))
    put(data, 14, 8, gid(T_CHEST))
    put(data, 2, 9, gid(T_TABLE))

    # --- Cave screen (cols 20..39) --------------------------------------
    rect(data, 20, 3, 20, 12, gid(T_CAVE_WALL))
    rect(data, 21, 4, 18, 10, gid(T_ROCK_FLOOR))
    put(data, 20, 12, gid(T_DOOR))
    put(data, 31, 8, gid(T_PILLAR))
    put(data, 31, 9, gid(T_PILLAR))
    put(data, 25, 5, gid(T_TORCH))
    put(data, 35, 5, gid(T_TORCH))
    put(data, 22, 10, gid(T_ROCK))
    put(data, 36, 9, gid(T_ROCK))
    return data


def title_map():
    """Black title backdrop for the NES banked-level profile."""
    return blank_map(40, 15, gid(T_VOID))


# NES keeps map metatiles in its 8 KiB R6 window.  Decorative variants reuse
# the structural tiles so each level needs only a small local set.
DECOR_REMAP = {
    T_FLOWER: T_GRASS, T_SIGN: T_TREE, T_BRIDGE: T_DIRT, T_STAIRS: T_FLOOR,
    T_FENCE: T_TREE, T_TORCH: T_WALL, T_TABLE: T_WALL,
    T_PILLAR: T_CAVE_WALL, T_GRASS_DARK: T_GRASS, T_ROCK_FLOOR: T_FLOOR,
    T_WELL: T_ROCK, T_CHEST: T_DIRT,
}


def remap_decor(data):
    result = []
    for value in data:
        if not value:
            result.append(0)
        else:
            tile = value - 1
            result.append(DECOR_REMAP.get(tile, tile) + 1)
    return result


def solids_for(data):
    result = set()
    for y in range(15):
        for x in range(40):
            cell = data[y * 40 + x]
            if cell and (cell - 1) in SOLID:
                result.add((x, y))
    return result


MUSIC = [
    (392, 6), (440, 6), (494, 6), (523, 12), (494, 6), (440, 6), (392, 12),
    (330, 6), (349, 6), (392, 6), (440, 6), (494, 6), (523, 6), (587, 12),
    (659, 6), (587, 6), (523, 6), (494, 6), (440, 6), (392, 6), (349, 12),
    (330, 6), (349, 6), (392, 6), (440, 6), (494, 6), (523, 6), (494, 6), (440, 6),
    (392, 12), (294, 6), (392, 12), (0, 6),
]
TALK = [(660, 2), (550, 3), (440, 4)]
ITEM = [(880, 3), (1175, 4), (1568, 6)]
SWORD = [(1319, 2), (990, 2), (660, 3)]
HURT = [(220, 4), (165, 6), (110, 8)]
HIT = [(330, 2), (220, 3)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)
    gbc = ASSETS / 'gbc'
    gbc.mkdir(parents=True, exist_ok=True)
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)
        bmp(gbc / name, rows, GBC_SPRITE_COLORS)

    for name in ('GRASS', 'GRASS_DARK', 'DIRT', 'WATER', 'TREE', 'WALL', 'ROOF',
                 'DOOR', 'ROCK', 'FLOOR', 'CAVE_WALL', 'CHEST_TILE', 'FLOWER',
                 'SIGN', 'BRIDGE', 'STAIRS', 'FENCE', 'TORCH', 'RUG', 'TABLE',
                 'PILLAR', 'ROCK_FLOOR', 'VOID', 'WELL'):
        tile = globals()[name]
        assert len(tile) == 16 and all(len(r) == 16 for r in tile), name

    tile_sheet(ASSETS / 'alder_tiles.png', TILES, TILE_COLORS)
    tile_sheet(gb / 'alder_tiles.png', TILES, MONO_TILE_COLORS)
    # The SNES rasterises 16x16 cells into 8x8 VRAM tiles; the detailed art
    # needs more unique tiles than its 384-tile window holds, so this target
    # gets the flat two-tone variant defined above.
    tile_sheet(ASSETS / 'snes_tiles.png', SNES_TILES, TILE_COLORS)
    tileset_json(MAPS / 'alder_tiles.tsj', 'alder_tiles', '../assets/alder_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'alder_tiles_gb.tsj', 'alder_tiles_gb',
                 '../assets/gb/alder_tiles.png', len(TILES), SOLID)
    tileset_json(MAPS / 'alder_tiles_snes.tsj', 'alder_tiles_snes',
                 '../assets/snes_tiles.png', len(SNES_TILES), SOLID)

    village_full = village_map()
    interior_full = interior_map()
    village_nes = remap_decor(village_full)
    interior_nes = remap_decor(interior_full)
    tiled_map(MAPS / 'village.json', village_full, 'alder_tiles.tsj', layer_name='Village')
    tiled_map(MAPS / 'village_gb.json', village_full, 'alder_tiles_gb.tsj', layer_name='Village')
    tiled_map(MAPS / 'village_snes.json', village_full, 'alder_tiles_snes.tsj', layer_name='Village')
    tiled_map(MAPS / 'village_nes.json', village_nes, 'alder_tiles.tsj', layer_name='Village')
    tiled_map(MAPS / 'interior.json', interior_full, 'alder_tiles.tsj', layer_name='Interior')
    tiled_map(MAPS / 'interior_gb.json', interior_full, 'alder_tiles_gb.tsj', layer_name='Interior')
    tiled_map(MAPS / 'interior_snes.json', interior_full, 'alder_tiles_snes.tsj', layer_name='Interior')
    tiled_map(MAPS / 'interior_nes.json', interior_nes, 'alder_tiles.tsj', layer_name='Interior')
    # NES-specific title backdrop (also selects the MMC3 banked-level profile).
    tiled_map(MAPS / 'title.json', title_map(), 'alder_tiles.tsj', layer_name='Title')

    # Desktop does not interpret Tiled JSON for collision.  Emit two script-map
    # builders from the full village and interior cell data.
    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(village_full, set(), 'build_village_map')
    lines += ['']
    lines += script_map_calls(interior_full, set(), 'build_room_map')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    tones(ASSETS / 'theme.m8t', MUSIC, 'Echoes of Alder looping theme')
    tones(ASSETS / 'talk.m8t', TALK, 'dialogue blip')
    tones(ASSETS / 'item.m8t', ITEM, 'item pickup')
    tones(ASSETS / 'sword.m8t', SWORD, 'sword swing')
    tones(ASSETS / 'hurt.m8t', HURT, 'player hurt')
    tones(ASSETS / 'hit.m8t', HIT, 'enemy hit')
    tones(ASSETS / 'sfx.m8t', ITEM, 'low-resource shared effect')
    for name in ('theme', 'talk', 'item', 'sword', 'hurt', 'hit'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    print(f'Generated Echoes of Alder resources in {HERE}')


if __name__ == '__main__':
    main()
