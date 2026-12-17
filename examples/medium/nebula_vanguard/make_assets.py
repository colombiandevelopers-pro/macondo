"""Generate all original resources for Nebula Vanguard.

Run from anywhere:
    python examples/medium/nebula_vanguard/make_assets.py

The script creates colour and Game Boy four-tone animated sprites, a repeating
space tileset, two 40x15 Tiled stages, two 320x240 layered nebula starfields
for desktop, and the original .m8t/.wav music and effects.  All artwork and
audio is generated here and is original work released for use with this example.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, png, put, render_wav,
                         tiled_map, tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'

# Three opaque colours per 8x8 quadrant keep the same art usable on NES/GBC/NGPC.
SPRITE_COLORS = {
    ' ': MAGENTA,
    'W': (244, 244, 255), 'B': (32, 64, 200), 'C': (64, 220, 240),
    'G': (64, 208, 96), 'P': (144, 64, 208), 'R': (232, 56, 64),
    'Y': (248, 216, 48), 'O': (232, 128, 32), 'L': (144, 196, 255),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'W': (255, 255, 255), 'B': (85, 85, 85), 'C': (170, 170, 170),
    'G': (170, 170, 170), 'P': (85, 85, 85), 'R': (85, 85, 85),
    'Y': (255, 255, 255), 'O': (170, 170, 170), 'L': (170, 170, 170),
}

# Four-colour background palette.  K=space, B=deep blue, L=light, W=white.
TILE_COLORS = {
    '.': None, 'K': (4, 4, 20), 'B': (20, 32, 80),
    'L': (90, 140, 220), 'W': (240, 240, 255),
}
MONO_TILE_COLORS = {
    '.': None, 'K': (0, 0, 0), 'B': (85, 85, 85),
    'L': (170, 170, 170), 'W': (255, 255, 255),
}
# Three-colour background palette for GBC/NGPC (3 opaque + 1 transparent slot).
GBC_TILE_COLORS = {
    '.': None, 'K': (4, 4, 20), 'B': (4, 4, 20),
    'L': (90, 140, 220), 'W': (240, 240, 255),
}

SHIP_TOP = [
    "................",
    ".......WW.......",
    "......WCCW......",
    "......WCCW......",
    ".....WWCCWW.....",
    ".....WBBBBW.....",
    "....WBBCCBBW....",
    "...WBBCCCCBBW...",
]
SHIP = SHIP_TOP + [
    "..WBBBBBBBBBBW..",
    "..WBBBBBBBBBBW..",
    "..WWBBBBBBBBWW..",
    "...WBBBBBBBBW...",
    "....WWBBBBWW....",
    ".....WBYYBW.....",
    "......WYYW......",
    ".......YY.......",
]
SHIP2 = SHIP_TOP + [
    "..WBBBBBBBBBBW..",
    "..WBBBBBBBBBBW..",
    "..WWBBBBBBBBWW..",
    "...WBBBBBBBBW...",
    "....WWBBBBWW....",
    ".....WBBBBW.....",
    ".....WYWWYW.....",
    "......YYYY......",
]
GRUNT = [
    "................",
    ".....G....G.....",
    "....GGG..GGG....",
    "...GGGGGGGGGG...",
    "..GGWWGGGGWWGG..",
    ".GGGWWGGGGWWGGG.",
    ".GGGWWGGGGWWGGG.",
    ".GGPPPPPPPPPPGG.",
    ".GGPPGPPPPGPPGG.",
    "..GGPPPPPPPPGG..",
    "...GGPPPPPPGG...",
    "....GG.GG.GG....",
    "...GGG.GG.GGG...",
    "..GGG.....GGG...",
    "................",
    "................",
]
GRUNT2 = [
    "................",
    "....G......G....",
    "...GGG....GGG...",
    "..GGGGGGGGGGGG..",
    "..GGWWGGGGWWGG..",
    ".GGGWWGGGGWWGGG.",
    ".GGPPPPPPPPPPGG.",
    ".GGPPGPPPPGPPGG.",
    "..GGPPPPPPPPGG..",
    "...GGPPPPPPGG...",
    "....GGGGGGGG....",
    "...GGG.GG.GGG...",
    "....G..GG..G....",
    "................",
    "................",
    "................",
]
DIVER = [
    "................",
    "......R..R......",
    ".....RRRRRR.....",
    "....RRWWWWRR....",
    "...RRWWWWWWRR...",
    "..RRRWWWWWWRRR..",
    "..RRRWWWWWWRRR..",
    "..RRRRRRRRRRRR..",
    "...RRRRRRRRRR...",
    "....RRRRRRRR....",
    ".....RRRRRR.....",
    "....YY.RR.YY....",
    "...YYY....YYY...",
    "..YYY......YYY..",
    "................",
    "................",
]
DIVER2 = [
    "................",
    ".....R....R.....",
    "....RRRRRRRR....",
    "...RRRWWWWRRR...",
    "..RRRWWWWWWRRR..",
    ".RRRRWWWWWWRRRR.",
    ".RRRRRRRRRRRRRR.",
    "..RRRRRRRRRRRR..",
    "...RRRRRRRRRR...",
    "....RRRRRRRR....",
    "...YY.RRRR.YY...",
    "..YYY..RR..YYY..",
    "..YY........YY..",
    "................",
    "................",
    "................",
]
COMMANDER1 = [
    "......PPPP......",
    "....PPYYYYPP....",
    "...PPYWWWWYPP...",
    "..PPYYWWWWYYPP..",
    ".PPPYYYYYYYYPPP.",
    ".PPWWPPPPPPWWPP.",
    "PPPWWPPPPPPWWPPP",
    "PPPPPPPPPPPPPPPP",
    "PPYYPPPPPPPPYYPP",
    ".PPYPPPPPPPPYPP.",
    "..PPPP.PP.PPPP..",
    "...PPP.PP.PPP...",
    "...YY..PP..YY...",
    "..YY........YY..",
    "................",
    "................",
]
COMMANDER2 = [
    "......PPPP......",
    "....PPWWWWPP....",
    "...PPWYYYYWPP...",
    "..PPWWYYYYWWPP..",
    ".PPPWWWWWWWWPPP.",
    ".PPYYPPPPPPYYPP.",
    "PPPYYPPPPPPYYPPP",
    "PPPPPPPPPPPPPPPP",
    "PPWWPPPPPPPPWWPP",
    ".PPWPPPPPPPPWPP.",
    "..PPPP.PP.PPPP..",
    "...PPP.PP.PPP...",
    "....YY.PP.YY....",
    "...YY......YY...",
    "................",
    "................",
]
PLAYER_SHOT = [
    "................",
    "................",
    "................",
    ".......WW.......",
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
TWIN_SHOT = [
    "................",
    "................",
    "....WW....WW....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....CC....CC....",
    "....WW....WW....",
    "................",
    "................",
    "................",
    "................",
]
POWER_POD = [
    "................",
    ".....YYYYYY.....",
    "...YYCCCCCCYY...",
    "..YCCWWWWWWCCY..",
    ".YCCWWYYYYWWCCY.",
    ".YCWYYCCCCYYWCY.",
    ".YCWYCCWWCCYWCY.",
    ".YCWYCCWWCCYWCY.",
    ".YCWYYCCCCYYWCY.",
    ".YCCWWYYYYWWCCY.",
    "..YCCWWWWWWCCY..",
    "...YYCCCCCCYY...",
    ".....YYYYYY.....",
    "................",
    "................",
    "................",
]
ENEMY_SHOT = [
    "................",
    "................",
    "................",
    ".......RR.......",
    "......ROOR......",
    ".......RR.......",
    ".......RR.......",
    ".......RR.......",
    ".......RR.......",
    ".......RR.......",
    ".......RR.......",
    "................",
    "................",
    "................",
    "................",
    "................",
]
EXPLOSION = [
    "................",
    "................",
    "......Y..Y......",
    ".....YY.OYY.....",
    "....YOOOOOOY....",
    "...YYOOWWOOYY...",
    "..YOOOWWWWOOOY..",
    "..YOOOWWWWOOOY..",
    "..YOOOWWWWOOOY..",
    "...YYOOWWOOYY...",
    "....YOOOOOOY....",
    ".....YY.OYY.....",
    "......Y..Y......",
    "................",
    "................",
    "................",
]
EXPLOSION2 = [
    "....Y......Y....",
    "..Y..........Y..",
    "......O..O......",
    "...O........O...",
    ".....Y....Y.....",
    "..O...W..W...O..",
    ".....W....W.....",
    ".Y............Y.",
    ".Y............Y.",
    ".....W....W.....",
    "..O...W..W...O..",
    ".....Y....Y.....",
    "...O........O...",
    "......O..O......",
    "..Y..........Y..",
    "....Y......Y....",
]
STAR_FAR = [
    "................",
    "..W.........W...",
    "................",
    "........L.......",
    "................",
    "...L........W...",
    "................",
    ".......W........",
    "................",
    "....W.......L...",
    "................",
    "..L........W....",
    "................",
    "........L.......",
    "................",
    "................",
]
STAR_NEAR = [
    "................",
    "....W......W....",
    "...WWW....WWW...",
    "....W......W....",
    "................",
    "..........Y.....",
    ".........YYY....",
    "..........Y.....",
    "................",
    "..Y.......W.....",
    ".YYY.....WWW....",
    "..Y.......W.....",
    "................",
    "....W......Y....",
    "...WWW....YYY...",
    "....W......Y....",
]

SPRITES = {
    'ship.bmp': SHIP,
    'ship2.bmp': SHIP2,
    'grunt.bmp': GRUNT,
    'grunt2.bmp': GRUNT2,
    'diver.bmp': DIVER,
    'diver2.bmp': DIVER2,
    'commander1.bmp': COMMANDER1,
    'commander2.bmp': COMMANDER2,
    'player_shot.bmp': PLAYER_SHOT,
    'twin_shot.bmp': TWIN_SHOT,
    'power_pod.bmp': POWER_POD,
    'enemy_shot.bmp': ENEMY_SHOT,
    'explosion.bmp': EXPLOSION,
    'explosion2.bmp': EXPLOSION2,
    'star_far.bmp': STAR_FAR,
    'star_near.bmp': STAR_NEAR,
}


def repeat_8x8(rows8):
    """Tile an 8x8 motif into a 16x16 cell so SNES conversion reuses tiles."""
    assert len(rows8) == 8 and all(len(r) == 8 for r in rows8)
    return [r + r for r in rows8] * 2


SPACE = ["K" * 16] * 16
STARS_A = repeat_8x8([
    "KKKKKKKK",
    "KLKKKKKK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKKKWKK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKBKKKKK",
])
STARS_B = repeat_8x8([
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKWKKKK",
    "KKKKKKKK",
    "KKKKKKLK",
    "KBKKKKKK",
    "KKKKKKKK",
    "KKKKKWKK",
])
NEBULA_A = repeat_8x8([
    "KKKKKKKK",
    "KBBKKBBK",
    "BBLBBBLK",
    "KBBKKBBK",
    "KKKKKKKK",
    "KKKBBKKK",
    "KKBBLBKK",
    "KKKBBKKK",
])
NEBULA_B = repeat_8x8([
    "BBKKKKBB",
    "BLLKKLLB",
    "KKBKKBKK",
    "KKKKKKKK",
    "KKKKBBKK",
    "KKKBLLBK",
    "KKKKBBKK",
    "KKKKKKKK",
])
PLANET = repeat_8x8([
    "KKKKKKKK",
    "KKLLLLKK",
    "KLWWWWLK",
    "KLLWWLLK",
    "KBBLLBBK",
    "KKBBBBKK",
    "KKKKKKKK",
    "KKKKKKKK",
])
TILES = [SPACE, STARS_A, STARS_B, NEBULA_A, NEBULA_B, PLANET]
# SNES pre-rasterises 16x16 virtual cells at 12.8x14.9 pixels into 384 VRAM
# tiles, so it uses uniform colour fields while streaming stars add detail.
SNES_TILES = [
    SPACE,
    ["B" * 16] * 16,
    ["L" * 16] * 16,
    ["W" * 16] * 16,
    ["B" * 16] * 16,
    ["L" * 16] * 16,
]


def starfield(path: Path, seed: int, palette):
    """A 320x240 repeating strip for desktop start_scroll parallax."""
    rng = random.Random(seed)
    base, glow_c, accent_c, star_c = palette
    rows = [[base] * 320 for _ in range(240)]
    for y in range(240):
        wave_y = math.sin(y * 2 * math.pi / 240.0)
        for x in range(320):
            wave_x = math.cos(x * 2 * math.pi / 320.0)
            band = 0.5 + 0.5 * math.sin((x / 320.0 + y / 240.0) * 2 * math.pi + wave_x * 0.6 + wave_y * 0.4)
            if band > 0.52:
                t = (band - 0.52) / 0.48
                r, g, b, _ = rows[y][x]
                rows[y][x] = (
                    min(255, r + int(glow_c[0] * t)),
                    min(255, g + int(glow_c[1] * t)),
                    min(255, b + int(glow_c[2] * t)),
                    255,
                )
    # Distant ringed planetoid (tiling-safe inside the middle of the strip).
    px_c, py_c, rad = (240 if seed < 20 else 86), (76 if seed < 20 else 156), 14
    for y in range(py_c - rad - 4, py_c + rad + 5):
        for x in range(px_c - rad - 10, px_c + rad + 11):
            if 0 <= x < 320 and 0 <= y < 240:
                dx, dy = x - px_c, y - py_c
                if dx * dx + dy * dy <= rad * rad:
                    shade = 0.6 + 0.4 * ((-dx - dy) / (rad * 1.4))
                    shade = max(0.25, min(1.0, shade))
                    rows[y][x] = (
                        int(accent_c[0] * shade),
                        int(accent_c[1] * shade),
                        int(accent_c[2] * shade),
                        255,
                    )
                elif abs(dy - dx // 4) <= 1 and rad - 2 <= abs(dx) <= rad + 8:
                    rows[y][x] = star_c
    # Layered stars (faint dust + bright cross stars).
    for _ in range(220):
        x, y = rng.randrange(320), rng.randrange(240)
        roll = rng.random()
        if roll < 0.14:
            c = star_c
            for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)):
                rows[(y + dy) % 240][(x + dx) % 320] = c
        elif roll < 0.42:
            rows[y][x] = accent_c
        else:
            rows[y][x] = (170, 185, 235, 255)
    png(path, rows)


def stage_snes(seed: int, dense: bool):
    data = blank_map()
    band = 6 if dense else 7
    for y in range(15):
        for x in range(40):
            block = ((x // band) + (y // 5) + seed) % 6
            put(data, x, y, block + 1)
    return data


def stage(seed: int, dense: bool):
    """Deep-space starfield with spaced nebula accents, low unique tile count."""
    data = blank_map(40, 15, 1)
    for y in range(15):
        for x in range(40):
            h = (x * 13 + y * 29 + seed * 7) % 31
            if h < (5 if dense else 3):
                put(data, x, y, 2)  # STARS_A
            elif h < (8 if dense else 5):
                put(data, x, y, 3)  # STARS_B
            elif ((x // 3 + y // 3 + seed) % 11) == 0:
                put(data, x, y, 4 if (x + y) % 2 == 0 else 5)  # NEBULA_A/B
    put(data, 6 if not dense else 31, 4, 6)  # PLANET landmark
    if dense:
        put(data, 12, 9, 6)
    return data


MUSIC = [
    (523, 6), (659, 6), (784, 6), (1047, 6), (784, 6), (659, 6), (523, 6), (659, 6),
    (587, 6), (698, 6), (880, 6), (698, 6), (587, 6), (494, 6), (392, 12),
    (440, 6), (523, 6), (659, 6), (880, 6), (784, 6), (659, 6), (523, 6), (494, 6),
    (440, 6), (523, 6), (587, 6), (659, 6), (784, 12), (523, 12),
    (392, 6), (494, 6), (587, 6), (784, 6), (659, 6), (587, 6), (523, 12),
    (0, 6), (0, 6),
]
SHOT = [(1680, 2), (1240, 2)]
HIT = [(880, 2), (660, 2), (440, 4)]
BOOM = [(240, 3), (175, 4), (120, 5), (85, 6)]
POWER_SFX = [(523, 3), (659, 3), (784, 3), (1047, 5)]
CLEAR_SFX = [(523, 5), (659, 5), (784, 5), (1047, 10)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)

    gbc = ASSETS / 'gbc'
    gbc.mkdir(parents=True, exist_ok=True)
    tile_sheet(ASSETS / 'space_tiles.png', TILES, TILE_COLORS)
    tile_sheet(ASSETS / 'space_tiles_snes.png', SNES_TILES, TILE_COLORS)
    tile_sheet(gb / 'space_tiles.png', TILES, MONO_TILE_COLORS)
    tile_sheet(gbc / 'space_tiles.png', TILES, GBC_TILE_COLORS)
    tileset_json(MAPS / 'space_tiles.tsj', 'space_tiles', '../assets/space_tiles.png', len(TILES))
    tileset_json(MAPS / 'space_tiles_snes.tsj', 'space_tiles_snes', '../assets/space_tiles_snes.png', len(SNES_TILES))
    tileset_json(MAPS / 'space_tiles_gb.tsj', 'space_tiles_gb', '../assets/gb/space_tiles.png', len(TILES))
    tileset_json(MAPS / 'space_tiles_gbc.tsj', 'space_tiles_gbc', '../assets/gbc/space_tiles.png', len(TILES))

    tiled_map(MAPS / 'stage_1.json', stage(11, False), 'space_tiles.tsj', layer_name='Stage 1')
    tiled_map(MAPS / 'stage_2.json', stage(29, True), 'space_tiles.tsj', layer_name='Stage 2')
    tiled_map(MAPS / 'stage_1_snes.json', stage_snes(11, False), 'space_tiles_snes.tsj', layer_name='Stage 1')
    tiled_map(MAPS / 'stage_2_snes.json', stage_snes(29, True), 'space_tiles_snes.tsj', layer_name='Stage 2')
    tiled_map(MAPS / 'stage_1_gb.json', stage(11, False), 'space_tiles_gb.tsj', layer_name='Stage 1')
    tiled_map(MAPS / 'stage_2_gb.json', stage(29, True), 'space_tiles_gb.tsj', layer_name='Stage 2')
    tiled_map(MAPS / 'stage_1_gbc.json', stage(11, False), 'space_tiles_gbc.tsj', layer_name='Stage 1')
    tiled_map(MAPS / 'stage_2_gbc.json', stage(29, True), 'space_tiles_gbc.tsj', layer_name='Stage 2')

    starfield(ASSETS / 'starfield_1.png', 7,
              ((4, 6, 22, 255), (28, 36, 72), (240, 156, 88, 255), (160, 212, 255, 255)))
    starfield(ASSETS / 'starfield_2.png', 31,
              ((10, 4, 26, 255), (48, 16, 78), (96, 224, 248, 255), (255, 176, 136, 255)))

    tones(ASSETS / 'theme.m8t', MUSIC, 'Nebula Vanguard looping theme')
    tones(ASSETS / 'shot.m8t', SHOT, 'player cannon')
    tones(ASSETS / 'hit.m8t', HIT, 'enemy impact')
    tones(ASSETS / 'boom.m8t', BOOM, 'ship explosion')
    tones(ASSETS / 'power.m8t', POWER_SFX, 'twin laser pickup')
    tones(ASSETS / 'clear.m8t', CLEAR_SFX, 'sector clear fanfare')
    tones(ASSETS / 'sfx.m8t', BOOM, 'low-resource shared effect')
    for name in ('theme', 'shot', 'hit', 'boom', 'power', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')

    print(f'Generated Nebula Vanguard resources in {HERE}')


if __name__ == '__main__':
    main()
