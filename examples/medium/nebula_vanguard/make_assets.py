"""Generate all original resources for Nebula Vanguard (Galaga-style).

Run from anywhere:
    python examples/medium/nebula_vanguard/make_assets.py

The script creates colour and Game Boy four-tone animated sprites (each
verified to use at most 3 opaque colours per 8x8 quadrant for NES/GBC/NGPC
hardware compatibility), space tilesets, Tiled stages, 320x240 layered
starfields for desktop, and original .m8t/.wav music and sound effects.
"""
from __future__ import annotations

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
    'W': (248, 248, 255), 'B': (32, 88, 232), 'C': (64, 224, 248),
    'G': (48, 216, 80), 'P': (168, 64, 224), 'R': (240, 48, 56),
    'Y': (252, 220, 48), 'O': (240, 128, 32), 'L': (144, 196, 255),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'W': (255, 255, 255), 'B': (85, 85, 85), 'C': (170, 170, 170),
    'G': (170, 170, 170), 'P': (85, 85, 85), 'R': (85, 85, 85),
    'Y': (255, 255, 255), 'O': (170, 170, 170), 'L': (170, 170, 170),
}

# Pure black deep space background with crisp retro star accents.
TILE_COLORS = {
    '.': None, 'K': (0, 0, 0), 'B': (48, 88, 200),
    'L': (220, 64, 88), 'W': (240, 240, 255),
}
MONO_TILE_COLORS = {
    '.': None, 'K': (0, 0, 0), 'B': (85, 85, 85),
    'L': (170, 170, 170), 'W': (255, 255, 255),
}
GBC_TILE_COLORS = {
    '.': None, 'K': (0, 0, 0), 'B': (0, 0, 0),
    'L': (90, 140, 220), 'W': (240, 240, 255),
}

# --- Player Fighter (Galaga-inspired white/red/blue delta fighter) ---
SHIP_TOP = [
    ".......WW.......",
    ".......WW.......",
    ".......WW.......",
    "......WWWW......",
    "......WWWW......",
    "....R.WCCW.R....",
    "....R.WCCW.R....",
    "...WWCWCCWCWW...",
]
SHIP = SHIP_TOP + [
    ".R.WWWWWWWWWW.R.",
    ".R.WWWRWWRWWW.R.",
    ".WWWWWRWWRWWWWW.",
    "WWWWWWRWWRWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWW..WWWWWW..WWW",
    "WW....WWWW....WW",
    ".......WW.......",
]
SHIP2 = SHIP_TOP + [
    ".R.WWWWWWWWWW.R.",
    ".R.WWWRWWRWWW.R.",
    ".WWWWWRWWRWWWWW.",
    "WWWWWWRWWRWWWWWW",
    "WWWWWWWWWWWWWWWW",
    "WWW..WWWWWW..WWW",
    "WW....WYYW....WW",
    ".......YY.......",
]

# --- Captured Fighter (Red/Pink hue when held by Boss) ---
CAPTURED_SHIP = [
    ".......RR.......",
    ".......RR.......",
    ".......RR.......",
    "......RRRR......",
    "......RRRR......",
    "....W.RCCR.W....",
    "....W.RCCR.W....",
    "...RRWRCCRWRR...",
    ".W.RRRRRRRRRR.W.",
    ".W.RRRWRRWRRR.W.",
    ".RRRRRWRRWRRRRR.",
    "RRRRRRWRRWRRRRRR",
    "RRRRRRRRRRRRRRRR",
    "RRR..RRRRRR..RRR",
    "RR....RRRR....RR",
    ".......RR.......",
]

# --- Bee / Zako (Yellow body, Blue markings, White wings, Red eyes) ---
GRUNT = [
    "................",
    ".....Y....Y.....",
    "......Y..Y......",
    "....YYYYYYYY....",
    "...YYRRRRRRYY...",
    ".WW..YYYYYY..WW.",
    "WWWW.YYRRYY.WWWW",
    "WWWW.YYYYYY.WWWW",
    ".WW..YYBBYY..WW.",
    ".....YYYYYY.....",
    "....B.YYYY.B....",
    "...BB..YY..BB...",
    ".......YY.......",
    "................",
    "................",
    "................",
]
GRUNT2 = [
    "................",
    ".....Y....Y.....",
    "......Y..Y......",
    "....YYYYYYYY....",
    "...YYRRRRRRYY...",
    ".....YYYYYY.....",
    "..WW.YYRRYY.WW..",
    ".WWWWYYYYYYWWWW.",
    "..WW.YYBBYY.WW..",
    ".....YYYYYY.....",
    "....B.YYYY.B....",
    "...BB..YY..BB...",
    ".......YY.......",
    "................",
    "................",
    "................",
]

# --- Butterfly / Goei (Red wings, White/Blue body, Yellow eyes) ---
DIVER = [
    "................",
    "....R......R....",
    "...RRR....RRR...",
    "..RRRRWWWWWRRR..",
    ".RRRRRWWWWWRRRR.",
    ".RRRRWYYYYWRRRR.",
    ".RRRRWWYYWWRRRR.",
    "..RRRWWYYWWRRR..",
    "...RR.WWWW.RR...",
    "..RRR.WBBW.RRR..",
    ".RRRR..WW..RRRR.",
    ".RRR...BB...RRR.",
    "..R..........R..",
    "................",
    "................",
    "................",
]
DIVER2 = [
    "................",
    "................",
    "....R......R....",
    "...RRRWWWWWRRR..",
    "..RRRRWWWWWRRRR.",
    "..RRRWYYYYWRRRR.",
    "..RRRWWYYWWRRR..",
    "...RRWWYYWWRR...",
    "....R.WWWW.R....",
    "...RR.WBBW.RR...",
    "..RRR..WW..RRR..",
    "...R...BB...R...",
    "................",
    "................",
    "................",
    "................",
]

# --- Boss Galaga (Healthy: Green & Yellow with Red eyes) ---
COMMANDER1 = [
    "......GGGG......",
    "....GGYYYYGG....",
    "...GGYRRRRYYG...",
    "..GGGYRRRRYYGG..",
    "..GGGGYYYYGGGG..",
    ".GGGGGYYYYGGGGG.",
    "GGGG.GGGGGG.GGGG",
    "GGG..GGYYGG..GGG",
    "GG...GGGGGG...GG",
    "G...GGGYYGGG...G",
    "....GG.GG.GG....",
    "...GG..GG..GG...",
    "...G...GG...G...",
    "................",
    "................",
    "................",
]
COMMANDER2 = [
    "......GGGG......",
    "....GGYYYYGG....",
    "...GGYRRRRYYG...",
    "..GGGYRRRRYYGG..",
    "..GGGGYYYYGGGG..",
    ".GGGGGYYYYGGGGG.",
    ".GGGGGGGGGGGGGG.",
    "..GG.GGYYGG.GG..",
    "..GG.GGGGGG.GG..",
    "...GGGGYYGGGG...",
    "....GG.GG.GG....",
    "....GG.GG.GG....",
    ".....G.GG.G.....",
    "................",
    "................",
    "................",
]

# --- Boss Galaga (Damaged 1-hit: Blue & Cyan with White eyes) ---
BOSS_HIT1 = [r.replace('G', 'B').replace('Y', 'C').replace('R', 'W') for r in COMMANDER1]
BOSS_HIT2 = [r.replace('G', 'B').replace('Y', 'C').replace('R', 'W') for r in COMMANDER2]

# --- Tractor Beam (Animated cyan/blue/white wave) ---
TRACTOR1 = [
    ".....CCCCCC.....",
    "....CCWWWWCC....",
    "...BB......BB...",
    "................",
    "...CCCCCCCCCC...",
    "..CCWWWWWWWWCC..",
    ".BB..........BB.",
    "................",
    ".CCCCCCCCCCCCCC.",
    "CCWWWWWWWWWWWWCC",
    "BB............BB",
    "................",
    "CCCCCCCCCCCCCCCC",
    "BWWWWWWWWWWWWWWB",
    "................",
    "................",
]
TRACTOR2 = [
    "....BBBBBBBB....",
    "...BBCCCCCCBB...",
    "................",
    "..CCCCCCCCCCCC..",
    ".CCWWWWWWWWWWCC.",
    ".BB..........BB.",
    "................",
    "CCCCCCCCCCCCCCCC",
    "CWWWWWWWWWWWWWWC",
    "BB............BB",
    "................",
    "CCCCCCCCCCCCCCCC",
    "WWWWWWWWWWWWWWWW",
    "BBBBBBBBBBBBBBBB",
    "................",
    "................",
]

# --- Projectiles & FX ---
PLAYER_SHOT = [
    "................",
    "................",
    ".......RR.......",
    ".......RR.......",
    ".......WW.......",
    ".......WW.......",
    ".......WW.......",
    ".......WW.......",
    ".......BB.......",
    ".......BB.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
TWIN_SHOT = [
    "................",
    "....RR....RR....",
    "....RR....RR....",
    "....WW....WW....",
    "....WW....WW....",
    "....WW....WW....",
    "....WW....WW....",
    "....BB....BB....",
    "....BB....BB....",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
POWER_POD = CAPTURED_SHIP
ENEMY_SHOT = [
    "................",
    "................",
    "................",
    ".......RR.......",
    "......RYYR......",
    ".....RYWWYR.....",
    "......RYYR......",
    ".......RR.......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]
EXPLOSION = [
    "................",
    ".....Y....Y.....",
    "...Y..O..O..Y...",
    "....OOOWWOOO....",
    "..Y.OOWWWWO.Y...",
    "...OOWWWWWWO....",
    "..OOWWWWWWWWOO..",
    "..OOWWWWWWWWOO..",
    "...OOWWWWWWO....",
    "..Y.OOWWWWO.Y...",
    "....OOOWWOOO....",
    "...Y..O..O..Y...",
    ".....Y....Y.....",
    "................",
    "................",
    "................",
]
EXPLOSION2 = [
    "..Y..........Y..",
    "......O..O......",
    "...O........O...",
    ".Y...W....W...Y.",
    "....W......W....",
    "..O..........O..",
    "....O......O....",
    "....O......O....",
    "..O..........O..",
    "....W......W....",
    ".Y...W....W...Y.",
    "...O........O...",
    "......O..O......",
    "..Y..........Y..",
    "................",
    "................",
]
FLAG_1 = [
    "................",
    "....W...........",
    "....WRRRR.......",
    "....WRRRRRR.....",
    "....WRRYYRRR....",
    "....WRRRRRR.....",
    "....WRRRR.......",
    "....W...........",
    "....W...........",
    "....W...........",
    "....W...........",
    "...WWW..........",
    "................",
    "................",
    "................",
    "................",
]
FLAG_5 = [
    "................",
    "...W............",
    "...WRRRRRRRR....",
    "...WRRYYYYRRR...",
    "...WRRYWWYRRRR..",
    "...WRRYYYYRRR...",
    "...WRRRRRRRR....",
    "...W............",
    "...W............",
    "...W............",
    "...W............",
    "..WWW...........",
    "................",
    "................",
    "................",
    "................",
]
STAR_FAR = [
    "................",
    "..W.........B...",
    "................",
    "........L.......",
    "................",
    "...B........W...",
    "................",
    ".......W........",
    "................",
    "....W.......L...",
    "................",
    "..B........W....",
    "................",
    "........B.......",
    "................",
    "................",
]
STAR_NEAR = [
    "................",
    "....W......C....",
    "................",
    "................",
    "..........Y.....",
    "................",
    "................",
    "..Y.......W.....",
    "................",
    "................",
    "....C......Y....",
    "................",
    "................",
    "................",
    "................",
    "................",
]

SPRITES = {
    'ship.bmp': SHIP,
    'ship2.bmp': SHIP2,
    'captured_ship.bmp': CAPTURED_SHIP,
    'grunt.bmp': GRUNT,
    'grunt2.bmp': GRUNT2,
    'diver.bmp': DIVER,
    'diver2.bmp': DIVER2,
    'commander1.bmp': COMMANDER1,
    'commander2.bmp': COMMANDER2,
    'boss_hit1.bmp': BOSS_HIT1,
    'boss_hit2.bmp': BOSS_HIT2,
    'tractor1.bmp': TRACTOR1,
    'tractor2.bmp': TRACTOR2,
    'player_shot.bmp': PLAYER_SHOT,
    'twin_shot.bmp': TWIN_SHOT,
    'power_pod.bmp': POWER_POD,
    'enemy_shot.bmp': ENEMY_SHOT,
    'explosion.bmp': EXPLOSION,
    'explosion2.bmp': EXPLOSION2,
    'flag_1.bmp': FLAG_1,
    'flag_5.bmp': FLAG_5,
    'star_far.bmp': STAR_FAR,
    'star_near.bmp': STAR_NEAR,
}


def verify_quadrant_colors(name: str, rows: list[str]):
    """NES/GBC/NGPC allow at most 3 opaque colours per 8x8 quadrant."""
    for qy in (0, 8):
        for qx in (0, 8):
            cols = set()
            for r in range(qy, qy + 8):
                for c in range(qx, qx + 8):
                    ch = rows[r][c]
                    if ch not in ('.', ' '):
                        cols.add(ch)
            assert len(cols) <= 3, (
                f"{name} quadrant ({qx},{qy}) has {len(cols)} opaque colours: {cols}"
            )


def repeat_8x8(rows8):
    assert len(rows8) == 8 and all(len(r) == 8 for r in rows8)
    return [r + r for r in rows8] * 2


SPACE = ["K" * 16] * 16
STARS_A = repeat_8x8([
    "KKKKKKKK",
    "KBKKKKKK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKKKWKK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKKKKKK",
])
STARS_B = repeat_8x8([
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKLKKKK",
    "KKKKKKKK",
    "KKKKKKBK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKKKWKK",
])
STARS_C = repeat_8x8([
    "KKKKKKKK",
    "KKKKKKKK",
    "KKKKKKKK",
    "KKWKKKKK",
    "KKKKKKKK",
    "KKKKKKLK",
    "KKKKKKKK",
    "KKKKKKKK",
])
TILES = [SPACE, STARS_A, STARS_B, STARS_C, STARS_A, STARS_B]
SNES_TILES = [SPACE] * 6


def starfield(path: Path, seed: int, palette_stars):
    """Crisp Galaga-style pure-black starfield strip for desktop start_scroll."""
    rng = random.Random(seed)
    rows = [[(0, 0, 0, 255)] * 320 for _ in range(240)]
    for _ in range(130):
        x, y = rng.randrange(320), rng.randrange(240)
        c = rng.choice(palette_stars)
        rows[y][x] = c
        if rng.random() < 0.15:
            rows[y][(x + 1) % 320] = c
    png(path, rows)


def stage_snes(seed: int, dense: bool):
    return blank_map()


def stage(seed: int, dense: bool):
    """Pure black space with subtle, sparse retro pixel stars."""
    data = blank_map(40, 15, 1)
    for y in range(15):
        for x in range(40):
            h = (x * 13 + y * 29 + seed * 7) % 37
            if h < (3 if dense else 2):
                put(data, x, y, 2)
            elif h == (4 if dense else 3):
                put(data, x, y, 3)
            elif h == 5 and dense:
                put(data, x, y, 4)
    return data


# Galaga-inspired arcade fanfare & distinct SFX
MUSIC = [
    (523, 4), (659, 4), (784, 4), (1047, 8),
    (784, 4), (659, 4), (587, 4), (740, 4), (880, 8),
    (784, 4), (659, 4), (523, 4), (659, 4), (784, 4), (1047, 8),
    (880, 4), (784, 4), (659, 4), (587, 4), (523, 12),
    (0, 8),
]
SHOT = [(1760, 1), (1320, 1), (980, 2)]
HIT = [(880, 2), (1175, 2), (660, 3)]
BOSS_HIT = [(440, 2), (880, 2), (1320, 2)]
BOOM = [(220, 3), (165, 4), (110, 5), (75, 7)]
TRACTOR_SFX = [(523, 2), (659, 2), (784, 2), (659, 2), (523, 2), (440, 2)]
POWER_SFX = [(523, 3), (659, 3), (784, 3), (1047, 4), (1318, 6)]
CLEAR_SFX = [(523, 4), (659, 4), (784, 4), (1047, 4), (1318, 8)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        verify_quadrant_colors(name, rows)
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

    star_palette_1 = [
        (240, 240, 255, 255), (80, 140, 255, 255), (240, 72, 88, 255),
        (252, 220, 64, 255), (64, 220, 248, 255), (140, 140, 180, 255),
    ]
    star_palette_2 = [
        (255, 255, 255, 255), (100, 180, 255, 255), (255, 96, 144, 255),
        (252, 220, 64, 255), (80, 240, 200, 255),
    ]
    starfield(ASSETS / 'starfield_1.png', 7, star_palette_1)
    starfield(ASSETS / 'starfield_2.png', 31, star_palette_2)

    tones(ASSETS / 'theme.m8t', MUSIC, 'Nebula Vanguard arcade fanfare')
    tones(ASSETS / 'shot.m8t', SHOT, 'player cannon')
    tones(ASSETS / 'hit.m8t', HIT, 'enemy pop')
    tones(ASSETS / 'boss_hit.m8t', BOSS_HIT, 'boss armor hit')
    tones(ASSETS / 'boom.m8t', BOOM, 'ship explosion')
    tones(ASSETS / 'tractor.m8t', TRACTOR_SFX, 'tractor beam pulse')
    tones(ASSETS / 'power.m8t', POWER_SFX, 'dual fighter rescue')
    tones(ASSETS / 'clear.m8t', CLEAR_SFX, 'stage clear fanfare')
    tones(ASSETS / 'sfx.m8t', BOOM, 'low-resource shared effect')
    for name in ('theme', 'shot', 'hit', 'boss_hit', 'boom', 'tractor', 'power', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')

    print(f'Generated Nebula Vanguard resources in {HERE}')


if __name__ == '__main__':
    main()
