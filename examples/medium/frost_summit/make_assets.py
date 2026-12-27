"""Generate all original art, Tiled mountain maps, desktop script map, and .m8t
chiptune audio for Frost Summit (Ice Climber tribute).

All assets are 100% original and respect 2bpp (3 opaque colors + transparent per
8x8 tile) budgets on Game Boy and Neo Geo Pocket Color, plus richer 16-bit
palettes for Super Nintendo and Desktop.

Run:
    python examples/medium/frost_summit/make_assets.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import blank_map, png, put, rect, script_map_calls, tile_sheet, tileset_json, tones

ASSETS = HERE / 'assets'
MAPS = HERE / 'assets' / 'maps'
CONFIG = HERE / 'config'

# ---- Palettes (max 3 opaque colors per sprite/tile for 2bpp GB/NGPC safety) -
PAL_GB = {
    'W': (248, 248, 248),  # lightest snow
    'L': (168, 176, 168),  # light ice gray
    'D': (80, 88, 80),     # dark stone gray
    'K': (16, 24, 16),     # darkest outline/cave
}

PAL_NGPC_CLIMBER = {
    'W': (248, 248, 248),  # fur hood trim / eyes
    'B': (48, 136, 248),   # Popo cobalt-blue parka
    'O': (248, 144, 48),   # skin / wooden mallet / boots
}

PAL_NGPC_ICE = {
    'W': (236, 250, 255),  # crisp snow highlight
    'C': (72, 200, 248),   # glacier cyan
    'B': (24, 72, 160),    # deep alpine blue shadow
}

PAL_NGPC_ROCK = {
    'L': (208, 168, 120),  # ochre stone highlight
    'M': (136, 92, 56),    # warm cliff brown
    'D': (56, 36, 36),     # dark rock crevice
}

PAL_NGPC_ENEMY = {
    'W': (248, 248, 248),  # white fur / belly / eyes
    'P': (88, 168, 248),   # icy blue-violet Topi / frost fur
    'R': (232, 64, 72),    # Nitpicker coral-red wings / eyes
}

PAL_NGPC_BEAR = {
    'W': (248, 248, 248),  # white polar bear fur
    'R': (240, 80, 152),   # classic pink shorts
    'K': (24, 24, 40),     # cool dark sunglasses
}

PAL_NGPC_VEGGIE = {
    'G': (64, 208, 72),    # leafy stem green
    'O': (248, 152, 32),   # carrot orange / corn gold
    'P': (168, 56, 216),   # eggplant violet
}

PAL_NGPC_CONDOR = {
    'W': (248, 248, 248),  # white neck ruff / wing tips
    'Y': (248, 208, 48),   # golden beak & talons
    'D': (104, 60, 44),    # dark condor plumage
}

PAL_SNES = {
    'W': (248, 252, 255),  # snow white
    'L': (176, 228, 252),  # pale frost
    'C': (64, 196, 248),   # classic NES cyan ice
    'B': (36, 104, 224),   # cobalt parka / deep ice
    'N': (16, 28, 76),     # midnight sky / cave shadow
    'O': (248, 148, 48),   # mallet wood / carrot / boots
    'Y': (248, 216, 56),   # golden corn / condor talons / conveyor stripe
    'R': (232, 64, 96),    # nitpicker crimson / polar bear pink shorts
    'P': (168, 68, 220),   # eggplant purple
    'G': (64, 204, 76),    # cabbage & veggie green
    'M': (152, 100, 64),   # mountain rock brown
    'D': (80, 48, 40),     # dark stone / condor wing
    'K': (20, 20, 32),     # sunglasses / deep cave black
}


def make_rgba_rows(pattern, pal):
    rows = []
    for line in pattern:
        assert len(line) == 16, f'Expected 16px row, got {len(line)}: {line}'
        row = []
        for ch in line:
            if ch in ('.', ' '):
                row.append(None)
            else:
                rgb = pal.get(ch, (248, 248, 248))
                row.append(rgb + (255,))
        rows.append(row)
    assert len(rows) == 16, f'Expected 16 rows, got {len(rows)}'
    return rows


def map_pattern(pattern, mapping):
    return [''.join(mapping.get(ch, ch) for ch in line) for line in pattern]


# ---- 16x16 Sprite Patterns (Popo, Mallet, Foes, Clouds, Veggies, Condor) ----
CLIMBER_IDLE = [
    "....BBBBBBBB....",
    "...BWWWWWWWWB...",
    "..BWWBBBBBBWWB..",
    "..BWWOOOOOOWWB..",
    "..BWOBOOWOBOWB..",
    "..BWWOOOOOOWWB..",
    "...BWWWWWWWWB...",
    "..BBBBBBBBBBBB..",
    ".OOBBBBBBBBBBOO.",
    ".OOBBWWWWWWBBOO.",
    "...BBBBBBBBBB...",
    "...BBBB..BBBB...",
    "...BBBB..BBBB...",
    "..OOOOB..BOOOO..",
    "..OOOO....OOOO..",
    "................",
]

CLIMBER_WALK = [
    "....BBBBBBBB....",
    "...BWWWWWWWWB...",
    "..BWWBBBBBBWWB..",
    "..BWWOOOOOOWWB..",
    "..BWOBOOWOBOWB..",
    "..BWWOOOOOOWWB..",
    "...BWWWWWWWWB...",
    "..BBBBBBBBBBBB..",
    ".OOBBBBBBBBBBO..",
    "...BBWWWWWWBB...",
    "...BBBBBBBBBB...",
    "..BBBB....BBBB..",
    ".BBBB......BBBB.",
    ".OOOO......OOOO.",
    "................",
    "................",
]

CLIMBER_JUMP = [
    ".OO.BBBBBBBB.OO.",
    ".OOBWWWWWWWWBOO.",
    "..BWWBBBBBBWWB..",
    "..BWWOOOOOOWWB..",
    "..BWOBOOWOBOWB..",
    "..BWWOOOOOOWWB..",
    "...BWWWWWWWWB...",
    "..BBBBBBBBBBBB..",
    "...BBWWWWWWBB...",
    "...BBBBBBBBBB...",
    "..BBBB....BBBB..",
    "..OOOO....OOOO..",
    "................",
    "................",
    "................",
    "................",
]

CLIMBER_SWING = [
    "....BBBBBBBB....",
    "...BWWWWWWWWB...",
    "..BWWBBBBBBWWB..",
    "..BWWOOOOOOWWB..",
    "..BWOBOOWOBOWB..",
    "..BWWOOOOOOWWB..",
    "...BWWWWWWWWBOO.",
    "..BBBBBBBBBBBBOO",
    "...BBWWWWWWBBOO.",
    "...BBBBBBBBBB...",
    "...BBBB..BBBB...",
    "..BBBB....BBBB..",
    "..OOOO....OOOO..",
    "................",
    "................",
    "................",
]

HAMMER_UP = [
    "....OOOOOOOO....",
    "...OWWWWWWWWO...",
    "...OWOOOOOOWO...",
    "...OWWWWWWWWO...",
    "....OOOOOOOO....",
    ".......OO.......",
    "..W....OO....W..",
    "...W...OO...W...",
    ".......BB.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

HAMMER_SIDE = [
    "................",
    ".........OOOOOO.",
    "........OWWWWWWO",
    "........OWOOOOWO",
    "..BBBBBBOWOOOOWO",
    "..BBBBBBOWWWWWWO",
    ".........OOOOOO.",
    "........W......W",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

TOPI = [
    "................",
    ".....WWWWWW.....",
    "...WWPPPPPPWW...",
    "..WPPPPPPPPPPW..",
    "..WPWRRPPWRRPW..",
    "..WPPPPPPPPPPW..",
    "..WWPWWWWWWPWW..",
    "..PPPPWWWWPPPP..",
    ".PPPPWWWWWWPPPP.",
    ".PPPPWWWWWWPPPP.",
    "..PPPPPPPPPPPP..",
    "...PPP....PPP...",
    "..WWWW....WWWW..",
    "................",
    "................",
    "................",
]

TOPI_PUSH = [
    "................",
    "....WWWWWW......",
    "..WWPPPPPPWW....",
    ".WPPPPPPPPPPW...",
    ".WPWRRPPWRRPW...",
    ".WPPPPPPPPPPWWWW",
    ".WWPWWWWWWPWWPPP",
    ".PPPPWWWWPPPPWWP",
    ".PPPPWWWWWWPPWWP",
    "..PPPPPPPPPPPWWP",
    "...PPP...PPP.WWW",
    "..WWWW...WWWW...",
    "................",
    "................",
    "................",
    "................",
]

NITPICKER = [
    "................",
    ".RR..........RR.",
    "RRRR........RRRR",
    ".RRRRR....RRRRR.",
    "..RRRRWWWWRRRR..",
    "...RRWRKRRWRR...",
    "....RWWWWWWR....",
    ".....RRRRRR.....",
    "....RRRRRRRR....",
    ".....RR..RR.....",
    "....WW....WW....",
    "................",
    "................",
    "................",
    "................",
    "................",
]

POLAR_BEAR = [
    "...WW......WW...",
    "..WWWWWWWWWWWW..",
    "..WWWWWWWWWWWW..",
    "..WKKKKKKKKKKW..",
    "..WKKKKWWKKKKW..",
    "..WWWWWWWWWWWW..",
    "...WWWWKKWWWW...",
    "..WWWWWWWWWWWW..",
    ".WWWWWWWWWWWWWW.",
    ".WW.WWWWWWWW.WW.",
    "....RRRRRRRR....",
    "...RRRRRRRRRR...",
    "...RRRR..RRRR...",
    "...WWWW..WWWW...",
    "..WWWW....WWWW..",
    "................",
]

CLOUD = [
    "................",
    "................",
    "...WWWWWWWWWW...",
    ".WWWWWWWWWWWWWW.",
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WCCCCCCCCCCCCCCW",
    "CBBBBBBBBBBBBBBC",
    "..BBBBBBBBBBBB..",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

VEGGIE_EGGPLANT = [
    ".......GG.......",
    "......GGGG......",
    ".....GGGGGG.....",
    "......PPPP......",
    ".....PPPPPP.....",
    "....PPWWWWPP....",
    "....PPWPPPPP....",
    "....PPPPPPPP....",
    "....PPPPPPPP....",
    ".....PPPPPP.....",
    "......PPPP......",
    "................",
    "................",
    "................",
    "................",
    "................",
]

VEGGIE_CARROT = [
    "....G..GG..G....",
    ".....GGGGGG.....",
    "......GGGG......",
    ".....OOOOOO.....",
    "....OOWOOOOO....",
    "....OOOOOOOO....",
    ".....OOOOOO.....",
    ".....OOWOOO.....",
    "......OOOO......",
    "......OOOO......",
    ".......OO.......",
    ".......OO.......",
    "................",
    "................",
    "................",
    "................",
]

VEGGIE_CABBAGE = [
    "................",
    ".....GGGGGG.....",
    "...GGGGGGGGGG...",
    "..GGGWWGGGGGGG..",
    "..GGWGGGGGGWGG..",
    ".GGGGGGGGGGWGGG.",
    ".GGGWWGGGGGGGGG.",
    ".GGGGGGGGGGGGGG.",
    "..GGGGGGGGGGGG..",
    "...GGGGWWWWGG...",
    ".....GGGGGG.....",
    "................",
    "................",
    "................",
    "................",
    "................",
]

VEGGIE_CORN = [
    ".......OO.......",
    "......OOOO......",
    ".....OOWOOO.....",
    ".....OOOOOO.....",
    "....GOOWOOOG....",
    "....GOOOOOOG....",
    "...GGOOOOOOGG...",
    "...GGOOOOOOGG...",
    "....GGGGGGGG....",
    ".....GGGGGG.....",
    "......GGGG......",
    "................",
    "................",
    "................",
    "................",
    "................",
]

CONDOR = [
    "DDD..........DDD",
    "DDDDD......DDDDD",
    "DDDDDD.WW.DDDDDD",
    ".DDDDWWWWWWDDDD.",
    "..DDWWYYYYWWDD..",
    "...DDDDYYDDDD...",
    "....DDDDDDDD....",
    ".....DDDDDD.....",
    "....YY....YY....",
    "...Y.Y....Y.Y...",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

ICICLE_FORM = [
    "..WWWWWWWWWWWW..",
    "...WCCCCCCCCW...",
    "....WCCCCCCW....",
    ".....WCCCCW.....",
    "......WBBW......",
    ".......BB.......",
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
]

ICICLE = [
    "...WWWWWWWWWW...",
    "....WCCCCCCW....",
    "....WCCCCCCW....",
    ".....WCCCCW.....",
    ".....WCCCCW.....",
    "......WCCW......",
    "......WBBW......",
    ".......BB.......",
    ".......BB.......",
    ".......BB.......",
    "........B.......",
    "................",
    "................",
    "................",
    "................",
    "................",
]

ICE_SHARD = [
    "................",
    "................",
    "....WW....WW....",
    "...WCCW..WCCW...",
    "....BB....BB....",
    "................",
    "......WWWW......",
    ".....WCCCCW.....",
    "......BBBB......",
    "................",
    "...WW......WW...",
    "..WCCW....WCCW..",
    "................",
    "................",
    "................",
    "................",
]

# ---- 16x16 Tile Patterns (13 Tiles -> GIDs 1..13) --------------------------
# Every 8x8 quadrant uses <= 3 opaque colors from its platform palette!
TILE_SKY = ["." * 16 for _ in range(16)]

TILE_STARS = [
    "................",
    "..W.............",
    "...........C....",
    "................",
    "................",
    "......B.........",
    ".............W..",
    "................",
    "................",
    "....C...........",
    "................",
    "...........B....",
    "..W.............",
    "................",
    ".........C......",
    "................",
]

TILE_PEAK_L = [
    "...............W",
    "..............WW",
    ".............WWW",
    "............WWWC",
    "...........WWWCC",
    "..........WWWCCB",
    ".........WWWCBBB",
    "........WWCCBBBB",
    ".......WWCCBBBBB",
    "......WWCBBBBBBB",
    ".....WWCBBBBBBBB",
    "....WCBBBBBBBBBB",
    "...WCBBBBBBBBBBB",
    "..WCBBBBBBBBBBBB",
    ".WCBBBBBBBBBBBBB",
    "WCBBBBBBBBBBBBBB",
]

TILE_PEAK_R = [line[::-1] for line in TILE_PEAK_L]

TILE_WALL_L = [
    "BBBBBBBBBBBBBBWW",
    "BCCCCCCCCCCCCWWW",
    "BCWWWWCCCCCCWWCB",
    "BCWCCCCCCCCCCCWB",
    "BBBBBBBBBBBBBBWB",
    "BCCCCCCCWWWWCCWW",
    "BCCCCCCWCCCCWCWW",
    "BCCCCCCCCCCCCCWB",
    "BBBBBBBBBBBBBBWB",
    "BCCWWWWCCCCCCCWW",
    "BCWCCCCWCCCCCCWW",
    "BCCCCCCCCCCCCCWB",
    "BBBBBBBBBBBBBBWB",
    "BCCCCCCCCWWWWCWW",
    "BCCCCCCCCCCCCWWW",
    "BBBBBBBBBBBBBBWW",
]

TILE_WALL_R = [line[::-1] for line in TILE_WALL_L]

TILE_CAVE = [
    "BBBBBBBBBBBBBBBB",
    "BWWWWWWWWWWWWWWB",
    "BWCCCCCCCCCCCCWB",
    "BWC..........CWB",
    "BW............WB",
    "BC............CB",
    "B..............B",
    "B..............B",
    "B..............B",
    "B..............B",
    "B..............B",
    "B..............B",
    "B..............B",
    "B..............B",
    "CCCCCCCCCCCCCCCC",
    "BBBBBBBBBBBBBBBB",
]

TILE_ICE = [
    "WWWWWWWWWWWWWWWW",
    "WCCCCCCCCCCCCCCW",
    "WCCWWWWCCWWWWCCW",
    "WCCCCCCCCCCCCCCW",
    "CCCCCCCCCCCCCCCC",
    "BBBBBBBBBBBBBBBB",
    "CCCCCCCCCCCCCCCC",
    "CCWWCCCCCCCCWWCC",
    "CCCCCCCCCCCCCCCC",
    "BBBBBBBBBBBBBBBB",
    "BCCCCCCCCCCCCCCB",
    "BBBBBBBBBBBBBBBB",
    "................",
    "................",
    "................",
    "................",
]

TILE_HARD_ICE = [
    "WWWWWWWWWWWWWWWW",
    "WBCCCCCCCCCCCCBW",
    "WBCWWCCCCCCWWCBW",
    "WBBCCCCCCCCCCBBW",
    "BBBBBBBBBBBBBBBB",
    "CBBWWWWWWWWWWBBC",
    "CBCWCCCCCCCCWCBC",
    "CBCCCCCCCCCCCCBC",
    "BBBBBBBBBBBBBBBB",
    "WBCCCCCCCCCCCCBW",
    "WBBWWWWWWWWWWBBW",
    "BBBBBBBBBBBBBBBB",
    "................",
    "................",
    "................",
    "................",
]

TILE_ROCK = [
    "LLLLLLLLLLLLLLLL",
    "LMMMMMMDLMMMMMMD",
    "LMLLLLMDLMMMMMMD",
    "LMMMMMMDLMMMMMMD",
    "DDDDDDDDDDDDDDDD",
    "MMMDLMMMMMMMDLMM",
    "MMMDLMLLLLLMDLMM",
    "MMMDLMMMMMMMDLMM",
    "DDDDDDDDDDDDDDDD",
    "LMMMMMMDLMMMMMMD",
    "LMMMMMMDLMMMMMMD",
    "DDDDDDDDDDDDDDDD",
    "................",
    "................",
    "................",
    "................",
]

TILE_CONV_L = [
    "WWWWWWWWWWWWWWWW",
    "BBBBBBBBBBBBBBBB",
    "CCWWCCWWCCWWCCWW",
    "CWWCCWWCCWWCCWWC",
    "WWCCWWCCWWCCWWCC",
    "WCCWWCCWWCCWWCCW",
    "CCWWCCWWCCWWCCWW",
    "CWWCCWWCCWWCCWWC",
    "BBBBBBBBBBBBBBBB",
    "WBBBBBBBBBBBBBBW",
    "BBBBBBBBBBBBBBBB",
    "................",
    "................",
    "................",
    "................",
    "................",
]

TILE_CONV_R = [line[::-1] for line in TILE_CONV_L]

TILE_SLIP = [
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "CCCCCCCCCCCCCCCC",
    "CWWWWWWCCWWWWWWC",
    "CCCCCCCCCCCCCCCC",
    "CCWWWWWWWWWWWWCC",
    "BBBBBBBBBBBBBBBB",
    "CBBBBBBBBBBBBBBC",
    "BBBBBBBBBBBBBBBB",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

TILE_LEDGE = [
    "WWWWWWWWWWWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWCCCCCCCCCCCCWW",
    "WCCCCCCWWCCCCCCW",
    "BBBBBBBBBBBBBBBB",
    ".BBBBCCCCCCCCBB.",
    ".BBBBBBBBBBBBBB.",
    "..BBBBBBBBBBBB..",
    "...BBBB..BBBB...",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]


def build_sprites():
    sprites = {
        'climber_idle.png': (CLIMBER_IDLE, PAL_NGPC_CLIMBER, {'W': 'W', 'B': 'L', 'O': 'K'}),
        'climber_walk.png': (CLIMBER_WALK, PAL_NGPC_CLIMBER, {'W': 'W', 'B': 'L', 'O': 'K'}),
        'climber_jump.png': (CLIMBER_JUMP, PAL_NGPC_CLIMBER, {'W': 'W', 'B': 'L', 'O': 'K'}),
        'climber_swing.png': (CLIMBER_SWING, PAL_NGPC_CLIMBER, {'W': 'W', 'B': 'L', 'O': 'K'}),
        'hammer_up.png': (HAMMER_UP, PAL_NGPC_CLIMBER, {'W': 'W', 'O': 'L', 'B': 'K'}),
        'hammer_side.png': (HAMMER_SIDE, PAL_NGPC_CLIMBER, {'W': 'W', 'O': 'L', 'B': 'K'}),
        'topi.png': (TOPI, PAL_NGPC_ENEMY, {'W': 'W', 'P': 'L', 'R': 'K'}),
        'topi_push.png': (TOPI_PUSH, PAL_NGPC_ENEMY, {'W': 'W', 'P': 'L', 'R': 'K'}),
        'nitpicker.png': (NITPICKER, map_pattern(NITPICKER, {'K': 'P'}), PAL_NGPC_ENEMY, {'W': 'W', 'R': 'L', 'K': 'K', 'P': 'K'}),
        'polar_bear.png': (POLAR_BEAR, PAL_NGPC_BEAR, {'W': 'W', 'R': 'L', 'K': 'K'}),
        'cloud.png': (CLOUD, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'D'}),
        'veggie_eggplant.png': (VEGGIE_EGGPLANT, map_pattern(VEGGIE_EGGPLANT, {'W': 'O'}), PAL_NGPC_VEGGIE, {'W': 'W', 'G': 'L', 'P': 'K', 'O': 'W'}),
        'veggie_carrot.png': (VEGGIE_CARROT, map_pattern(VEGGIE_CARROT, {'W': 'G'}), PAL_NGPC_VEGGIE, {'W': 'W', 'G': 'L', 'O': 'K'}),
        'veggie_cabbage.png': (VEGGIE_CABBAGE, map_pattern(VEGGIE_CABBAGE, {'W': 'O'}), PAL_NGPC_VEGGIE, {'W': 'W', 'G': 'L', 'O': 'W'}),
        'veggie_corn.png': (VEGGIE_CORN, map_pattern(VEGGIE_CORN, {'W': 'G'}), PAL_NGPC_VEGGIE, {'W': 'W', 'O': 'L', 'G': 'K'}),
        'condor.png': (CONDOR, PAL_NGPC_CONDOR, {'W': 'W', 'Y': 'L', 'D': 'K'}),
        'icicle_form.png': (ICICLE_FORM, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'K'}),
        'icicle.png': (ICICLE, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'K'}),
        'ice_shard.png': (ICE_SHARD, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'K'}),
        'block_ice.png': (TILE_ICE, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'D'}),
        'block_hard.png': (TILE_HARD_ICE, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'K'}),
        'block_rock.png': (TILE_ROCK, PAL_NGPC_ROCK, {'L': 'W', 'M': 'L', 'D': 'K'}),
        'block_conv_l.png': (map_pattern(TILE_CONV_L, {'W': 'Y'}), PAL_NGPC_ICE, {'Y': 'W', 'W': 'W', 'C': 'L', 'B': 'K'}),
        'block_conv_r.png': (map_pattern(TILE_CONV_R, {'W': 'Y'}), PAL_NGPC_ICE, {'Y': 'W', 'W': 'W', 'C': 'L', 'B': 'K'}),
        'block_slip.png': (TILE_SLIP, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'D'}),
        'block_ledge.png': (TILE_LEDGE, PAL_NGPC_ICE, {'W': 'W', 'C': 'L', 'B': 'D'}),
    }

    for name, spec in sprites.items():
        if len(spec) == 3:
            snes_pat, ngpc_pal, gb_map = spec
            ngpc_pat = snes_pat
        else:
            snes_pat, ngpc_pat, ngpc_pal, gb_map = spec

        # For NGPC conv blocks, map Y back to W so 3-color 2bpp is strictly respected
        ngpc_clean = map_pattern(ngpc_pat, {'Y': 'W'}) if ngpc_pal is PAL_NGPC_ICE else ngpc_pat
        gb_pat = map_pattern(snes_pat, gb_map)

        png(ASSETS / 'gb' / name, make_rgba_rows(gb_pat, PAL_GB))
        png(ASSETS / 'ngpc' / name, make_rgba_rows(ngpc_clean, ngpc_pal))
        png(ASSETS / 'snes' / name, make_rgba_rows(snes_pat, PAL_SNES))


# Tile GIDs (1-based in Tiled & map_set):
GID_SKY = 1
GID_STARS = 2
GID_PEAK_L = 3
GID_PEAK_R = 4
GID_WALL_L = 5
GID_WALL_R = 6
GID_CAVE = 7
GID_ICE = 8
GID_HARD = 9
GID_ROCK = 10
GID_CONV_L = 11
GID_CONV_R = 12
GID_SLIP = 13
GID_LEDGE = 14


def build_compact_mountain_map():
    """Build 40x15 Tiled backdrop for GB (rows 6..14) & NGPC (rows 5..14), 10 cols wide."""
    data = blank_map(40, 15, fill=GID_SKY)

    # Starry alpine sky & distant snow peak silhouettes inside columns 1..8
    for ry in (6, 7, 9, 10, 12, 13):
        for cx in range(1, 9):
            if (cx + ry) % 3 == 0:
                put(data, cx, ry, GID_STARS)

    # Distant twin mountain peaks on horizon rows
    put(data, 2, 7, GID_PEAK_L)
    put(data, 3, 7, GID_PEAK_R)
    put(data, 6, 7, GID_PEAK_L)
    put(data, 7, 7, GID_PEAK_R)

    # Left & right vertical icy cliff walls (cols 0 and 9)
    for ry in range(5, 15):
        put(data, 0, ry, GID_WALL_L)
        put(data, 9, ry, GID_WALL_R)

    # Side cave portals right above each visible floor row (rows 14, 11, 8 -> caves at 13, 10, 7)
    for cave_y in (7, 10, 13):
        put(data, 0, cave_y, GID_CAVE)
        put(data, 9, cave_y, GID_CAVE)

    return data


def build_wide_mountain_map(rows_visible=15):
    """Build 40x15 Tiled backdrop for Desktop (256x240 = 16x15) & SNES (256x224 = 16x14)."""
    data = blank_map(40, 15, fill=GID_SKY)

    # Starry sky across interior columns 2..13
    for ry in range(1, rows_visible):
        for cx in range(2, 14):
            if (cx * 3 + ry * 5) % 7 == 0:
                put(data, cx, ry, GID_STARS)

    # Distant alpine snow-peak silhouettes in background
    put(data, 4, 3, GID_PEAK_L)
    put(data, 5, 3, GID_PEAK_R)
    put(data, 3, 4, GID_PEAK_L)
    put(data, 6, 4, GID_PEAK_R)

    put(data, 10, 2, GID_PEAK_L)
    put(data, 11, 2, GID_PEAK_R)
    put(data, 9, 3, GID_PEAK_L)
    put(data, 12, 3, GID_PEAK_R)

    # Left mountain cliff wall (cols 0..1) and Right mountain cliff wall (cols 14..15)
    for ry in range(0, rows_visible):
        put(data, 0, ry, GID_WALL_L)
        put(data, 1, ry, GID_WALL_L)
        put(data, 14, ry, GID_WALL_R)
        put(data, 15, ry, GID_WALL_R)

    # Classic Ice Climber side caves on the inner wall columns (cols 1 and 14)
    # aligned with the 5 visible floor tiers!
    cave_rows = (2, 5, 7, 10, 12) if rows_visible == 15 else (2, 4, 7, 9, 11)
    for cy in cave_rows:
        put(data, 1, cy, GID_CAVE)
        put(data, 14, cy, GID_CAVE)

    return data


def build_gba_mountain_map():
    """Build 40x15 Tiled backdrop for GBA (240x160 view, visible rows 5..14)."""
    data = blank_map(40, 15, fill=GID_SKY)

    # Stars and distant peaks inside the 11-column playfield (cols 2..12)
    for ry in range(5, 15):
        for cx in range(2, 13):
            if (cx * 3 + ry * 5) % 6 == 0:
                put(data, cx, ry, GID_STARS)
    put(data, 4, 7, GID_PEAK_L)
    put(data, 5, 7, GID_PEAK_R)
    put(data, 8, 6, GID_PEAK_L)
    put(data, 9, 6, GID_PEAK_R)

    # Two-tile icy cliff walls (cols 0..1 and 13..14) + side cave portals
    for ry in range(5, 15):
        put(data, 0, ry, GID_WALL_L)
        put(data, 1, ry, GID_WALL_L)
        put(data, 13, ry, GID_WALL_R)
        put(data, 14, ry, GID_WALL_R)
    for cy in (6, 8, 11, 13):
        put(data, 1, cy, GID_CAVE)
        put(data, 13, cy, GID_CAVE)
    return data


def build_32bit_mountain_map():
    """Build 40x15 Tiled backdrop for PS1/Saturn/Jaguar (320x240 = cols 0..19, rows 0..14)."""
    data = blank_map(40, 15, fill=GID_SKY)

    # Stars and distant peaks inside the 16-column playfield (cols 2..17)
    for ry in range(15):
        for cx in range(2, 18):
            if (cx * 3 + ry * 5) % 7 == 0:
                put(data, cx, ry, GID_STARS)
    put(data, 3, 8, GID_PEAK_L)
    put(data, 4, 8, GID_PEAK_R)
    put(data, 14, 8, GID_PEAK_L)
    put(data, 15, 8, GID_PEAK_R)

    # Two-tile icy cliff walls (cols 0..1 and 18..19) + side cave portals
    for ry in range(15):
        put(data, 0, ry, GID_WALL_L)
        put(data, 1, ry, GID_WALL_L)
        put(data, 18, ry, GID_WALL_R)
        put(data, 19, ry, GID_WALL_R)
    for cy in (2, 5, 8, 11, 13):
        put(data, 1, cy, GID_CAVE)
        put(data, 18, cy, GID_CAVE)
    return data


def build_genesis_mountain_map():
    """Build 40x15 Tiled backdrop for Genesis (320x224 view = cols 0..19, rows 1..14)."""
    data = blank_map(40, 15, fill=GID_SKY)

    # Stars and distant peaks inside the 16-column playfield (cols 2..17)
    for ry in range(1, 15):
        for cx in range(2, 18):
            if (cx * 3 + ry * 5) % 7 == 0:
                put(data, cx, ry, GID_STARS)
    put(data, 6, 3, GID_PEAK_L)
    put(data, 7, 3, GID_PEAK_R)
    put(data, 11, 2, GID_PEAK_L)
    put(data, 12, 2, GID_PEAK_R)

    # Two-tile icy cliff walls (cols 0..1 and 18..19) + side cave portals
    for ry in range(1, 15):
        put(data, 0, ry, GID_WALL_L)
        put(data, 1, ry, GID_WALL_L)
        put(data, 18, ry, GID_WALL_R)
        put(data, 19, ry, GID_WALL_R)
    for cy in (3, 5, 8, 10, 13):
        put(data, 1, cy, GID_CAVE)
        put(data, 18, cy, GID_CAVE)
    return data


def write_tiled_map(path: Path, data, tsj_name: str, snes_unscaled=False, width=40):
    doc = {
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10',
        'orientation': 'orthogonal', 'renderorder': 'right-down',
        'width': width, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False,
        'tilesets': [{'firstgid': 1, 'source': tsj_name}],
        'layers': [{
            'type': 'tilelayer', 'name': 'Level', 'width': width,
            'height': 15, 'x': 0, 'y': 0, 'opacity': 1, 'visible': True,
            'data': data,
        }],
    }
    if snes_unscaled:
        doc['properties'] = [{'name': 'snes_unscaled', 'type': 'bool', 'value': True}]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')


def build_tiles_and_maps():
    base_tiles = [
        TILE_SKY,
        TILE_STARS,
        TILE_PEAK_L,
        TILE_PEAK_R,
        TILE_WALL_L,
        TILE_WALL_R,
        TILE_CAVE,
        TILE_ICE,
        TILE_HARD_ICE,
        TILE_ROCK,
        TILE_CONV_L,
        TILE_CONV_R,
        TILE_SLIP,
        TILE_LEDGE,
    ]
    tile_count = len(base_tiles)

    gb_tiles = []
    ngpc_tiles = []
    snes_tiles = []
    for pat in base_tiles:
        if pat is TILE_ROCK:
            gb_tiles.append(map_pattern(pat, {'L': 'W', 'M': 'L', 'D': 'K'}))
            ngpc_tiles.append(map_pattern(pat, {'L': 'W', 'M': 'C', 'D': 'B'}))
            snes_tiles.append(pat)
        elif pat in (TILE_CONV_L, TILE_CONV_R):
            gb_tiles.append(map_pattern(pat, {'W': 'W', 'C': 'L', 'B': 'K'}))
            ngpc_tiles.append(pat)
            snes_tiles.append(map_pattern(pat, {'W': 'Y'}))
        elif pat is TILE_CAVE:
            gb_tiles.append(map_pattern(pat, {'W': 'W', 'C': 'L', 'B': 'K', '.': 'K'}))
            ngpc_tiles.append(pat)
            snes_tiles.append(map_pattern(pat, {'.': 'N'}))
        else:
            gb_tiles.append(map_pattern(pat, {'W': 'W', 'C': 'L', 'B': 'D'}))
            ngpc_tiles.append(pat)
            snes_tiles.append(pat)

    tile_sheet(ASSETS / 'gb' / 'tiles.png', gb_tiles, PAL_GB)
    tile_sheet(ASSETS / 'ngpc' / 'tiles.png', ngpc_tiles, PAL_NGPC_ICE)
    tile_sheet(ASSETS / 'snes' / 'tiles.png', snes_tiles, PAL_SNES)

    tileset_json(MAPS / 'tiles_gb.tsj', 'frost_gb', '../gb/tiles.png', tile_count, solid_ids=())
    tileset_json(MAPS / 'tiles_ngpc.tsj', 'frost_ngpc', '../ngpc/tiles.png', tile_count, solid_ids=())
    tileset_json(MAPS / 'tiles_snes.tsj', 'frost_snes', '../snes/tiles.png', tile_count, solid_ids=())

    compact_map = build_compact_mountain_map()
    snes_map = build_wide_mountain_map(rows_visible=14)
    desktop_map = build_wide_mountain_map(rows_visible=15)
    color_8bit_map = build_wide_mountain_map(rows_visible=15)
    gba_map = build_gba_mountain_map()
    genesis_map = build_genesis_mountain_map()
    map_32bit = build_32bit_mountain_map()

    write_tiled_map(MAPS / 'mountain_gb.json', compact_map, 'tiles_gb.tsj')
    write_tiled_map(MAPS / 'mountain_ngpc.json', compact_map, 'tiles_ngpc.tsj')
    write_tiled_map(MAPS / 'mountain_8bit.json', color_8bit_map, 'tiles_ngpc.tsj')
    write_tiled_map(MAPS / 'mountain_snes.json', snes_map, 'tiles_snes.tsj', snes_unscaled=True)
    write_tiled_map(MAPS / 'mountain_gba.json', gba_map, 'tiles_snes.tsj')
    write_tiled_map(MAPS / 'mountain_genesis.json', genesis_map, 'tiles_snes.tsj')
    write_tiled_map(MAPS / 'mountain_320.json', map_32bit, 'tiles_snes.tsj')

    # Desktop script map builder so Desktop renders the full alpine cliff & cave backdrop!
    lines = ['// Generated by make_assets.py. Do not edit by hand.']
    lines += script_map_calls(desktop_map, set(), 'build_mountain_backdrop')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')


def build_audio():
    audio_dir = ASSETS / 'audio'
    # Crisp, upbeat 1985-style climbing & bonus loops sized cleanly for SNES BRR Bank 0 (< 24 KB)
    climb_notes = [
        (330, 6), (392, 6), (494, 6), (659, 9), (587, 6), (523, 6), (494, 6), (392, 9),
        (349, 6), (440, 6), (523, 6), (698, 9), (659, 6), (587, 6), (494, 6), (392, 9),
        (523, 5), (587, 5), (659, 7), (784, 8), (659, 5), (587, 5), (494, 6), (392, 9),
    ]
    bonus_notes = [
        (523, 5), (659, 5), (784, 5), (1047, 8), (988, 5), (880, 5), (784, 7),
        (587, 5), (698, 5), (880, 5), (1175, 8), (1047, 5), (880, 5), (784, 8),
    ]
    tones(audio_dir / 'music_climb.m8t', climb_notes, 'Frost Summit Climb Theme')
    tones(audio_dir / 'music_bonus.m8t', bonus_notes, 'Frost Summit Bonus Stage Theme')
    tones(audio_dir / 'sfx_jump.m8t', [(330, 2), (440, 2), (587, 3), (784, 3)], 'Popo Jump')
    tones(audio_dir / 'sfx_hammer.m8t', [(480, 2), (240, 2), (140, 3)], 'Ice Smash / Mallet Bonk')
    tones(audio_dir / 'sfx_hit.m8t', [(294, 3), (220, 3), (147, 5)], 'Hurt / Polar Bear Stomp')
    tones(audio_dir / 'sfx_bonus.m8t', [(587, 2), (784, 2), (988, 3), (1319, 5)], 'Veggie / Condor Grab')


def main():
    build_sprites()
    build_tiles_and_maps()
    build_audio()
    print('Generated all Frost Summit assets and maps in', HERE)


if __name__ == '__main__':
    main()
