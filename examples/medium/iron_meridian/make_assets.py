# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate every original resource for Iron Meridian.

Pixel patterns, tile layouts, maps and tone lists are original work written for
this example.  No third-party art or audio is used.

Run:
    python examples/medium/iron_meridian/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, png, put, render_wav,
                         script_map_calls, tiled_map, tile_sheet, tileset_json,
                         tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'maps'
CONFIG = HERE / 'config'

SPRITE_COLORS = {
    ' ': MAGENTA,
    'K': (10, 14, 10), 'G': (96, 152, 64), 'g': (48, 96, 40),
    'S': (232, 184, 136), 's': (176, 120, 88), 'B': (96, 64, 32),
    'b': (112, 112, 120), 'W': (240, 240, 232), 'Y': (248, 216, 48),
    'O': (232, 120, 24), 'R': (200, 40, 40), 'U': (48, 96, 200),
    'N': (24, 32, 48),
}
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (85, 85, 85), 'G': (170, 170, 170), 'g': (85, 85, 85),
    'S': (255, 255, 255), 's': (170, 170, 170), 'B': (85, 85, 85),
    'b': (170, 170, 170), 'W': (255, 255, 255), 'Y': (255, 255, 255),
    'O': (170, 170, 170), 'R': (170, 170, 170), 'U': (170, 170, 170),
    'N': (85, 85, 85),
}
TILE_COLORS = {
    '.': None, 'G': (88, 160, 64), 'g': (40, 96, 48), 'B': (120, 88, 48),
    'b': (72, 52, 32), 'S': (112, 120, 112), 's': (64, 72, 72),
    'W': (48, 96, 160), 'w': (96, 152, 216), 'M': (120, 120, 136),
    'K': (24, 28, 24), 'Y': (232, 200, 80), 'R': (160, 48, 48),
}
MONO_TILE_COLORS = {
    '.': None, 'G': (170, 170, 170), 'g': (85, 85, 85), 'B': (170, 170, 170),
    'b': (85, 85, 85), 'S': (255, 255, 255), 's': (85, 85, 85),
    'W': (85, 85, 85), 'w': (170, 170, 170), 'M': (255, 255, 255),
    'K': (85, 85, 85), 'Y': (255, 255, 255), 'R': (170, 170, 170),
}

HERO_TOP = [
    "................",
    "......KKKK......",
    ".....KGGGGK.....",
    "....KGGGGGGK....",
    "....KGSSSSGK....",
    "....KGSKKSGK....",
    "....KGSSSSGK....",
    ".....KSSSSK.....",
    "....KGGGGGGK....",
    "...KGGGGGGGGK...",
    "...KGKKGGKKGK...",
    "...KGGGGGGGGK...",
    "....KGGGGGGK....",
]
HERO_LEGS = {
    'idle': [".....KKKKKK.....", "....KBB..BBK....", "....KKK..KKK...."],
    'walk1': [".....KKKKKK.....", "..KBBK....KBBK..", "..KKK......KKK.."],
    'walk2': [".....KKKKKK.....", ".....KBBBBK.....", ".....KKKKKK....."],
    'jump': ["....KKKKKKKK....", "...KBBK..KBBK...", "...KKK....KKK..."],
}
BULLET = [
    "................",
    "................",
    "................",
    "................",
    "................",
    ".......KK.......",
    "......KYYK......",
    ".....KYYYYK.....",
    ".....KYYYYK.....",
    "......KYYK......",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
]
ENEMY_BULLET = [
    "................",
    "................",
    "................",
    "................",
    "................",
    ".......KK.......",
    "......KRRK......",
    ".....KRRRRK.....",
    ".....KRRRRK.....",
    "......KRRK......",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
    "................",
]
SOLDIER_BODY = [
    "................",
    "................",
    ".....KKKKK......",
    "....KRRRRRK.....",
    "....KSSSSSK.....",
    "....KSKKSKK.....",
    "....KSSSSSK.....",
    ".....KSSSK......",
    "....KRRRRRK.....",
    "...KRRRRRRRK....",
    "...KRRKKRRRK....",
    "...KRRRRRRRK....",
    "....KRRRRRK.....",
]
SOLDIER_LEGS = {
    'walk1': [".....KKKKK......", "....KBB..BBK....", "....KKK..KKK...."],
    'walk2': [".....KKKKK......", "...KBBK..KBBK...", "...KKK....KKK..."],
}
DRONE1 = [
    "................",
    "................",
    "....KKKKKKKK....",
    "..KKbbbbbbbbKK..",
    ".KbbbMMMMMMbbbK.",
    "KbbMMWMMMMWMMbbK",
    "KbbMMMMMMMMMMbbK",
    ".KbbbMMMMMMbbbK.",
    "..KKbbbbbbbbKK..",
    "....KKKKKKKK....",
    ".....KRRRRK.....",
    "......KKKK......",
    "................",
    "................",
    "................",
    "................",
]
DRONE2 = [
    "................",
    "................",
    "....KKKKKKKK....",
    "..KKbbbbbbbbKK..",
    ".KbbbMMMMMMbbbK.",
    "KbbMMWMMMMWMMbbK",
    "KbbMMMMMMMMMMbbK",
    ".KbbbMMMMMMbbbK.",
    "..KKbbbbbbbbKK..",
    "....KKKKKKKK....",
    "......KRRK......",
    ".......KK.......",
    "................",
    "................",
    "................",
    "................",
]
TURRET = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "......KKKK......",
    ".....KMMMMK.....",
    "....KMbbbbMK....",
    "....KbbKKbbK....",
    "....KbbKKbbK....",
    "...KKbbbbbbKK...",
    "..KMMMMMMMMMMK..",
    "..KbbbbbbbbbbK..",
    "..KKKKKKKKKKKK..",
    "................",
    "................",
]
PICKUP_SPREAD = [
    "................",
    "................",
    "....KKKKKKKK....",
    "...KYYYYYYYYK...",
    "..KYYKKKKKKYYK..",
    "..KYKKYYYYKKYK..",
    "..KYKYYYYYYKYK..",
    "..KYKYYYYYYKYK..",
    "..KYKKYYYYKKYK..",
    "..KYYKKKKKKYYK..",
    "...KYYYYYYYYK...",
    "....KKKKKKKK....",
    "................",
    "................",
    "................",
    "................",
]
PICKUP_LIFE = [
    "................",
    "................",
    "....KKKKKKKK....",
    "...KGGGGGGGGK...",
    "..KGGKKKKKKGGK..",
    "..KGKKGGGGKKGK..",
    "..KGKGGGGGGKGK..",
    "..KGKGGGGGGKGK..",
    "..KGKKGGGGKKGK..",
    "..KGGKKKKKKGGK..",
    "...KGGGGGGGGK...",
    "....KKKKKKKK....",
    "................",
    "................",
    "................",
    "................",
]
BOSS = [
    "................",
    "...KKKKKKKKKK...",
    "..KbbbbbbbbbbK..",
    ".KbbMMMMMMMMbbK.",
    "KbbMMRRRRRRMMbbK",
    "KbMMRRYYYYRRMMbK",
    "KbMRRYYWWYYRRMbK",
    "KbMRRYWWWWYRRMbK",
    "KbMRRYWWWWYRRMbK",
    "KbMRRYYWWYYRRMbK",
    "KbMMRRYYYYRRMMbK",
    "KbbMMRRRRRRMMbbK",
    ".KbbMMMMMMMMbbK.",
    "..KbbbbbbbbbbK..",
    "...KKKKKKKKKK...",
    "................",
]
EXPLOSION = [
    "................",
    "................",
    "......K..K......",
    ".....KYKKYK.....",
    "....KYYOOYYK....",
    "..KKYOOYYOOYKK..",
    "...KYOYYYYOYK...",
    "..KKYOYWWYOYOK..",
    "..KKYOYWWYOYOK..",
    "...KYOYYYYOYK...",
    "..KKYOOYYOOYKK..",
    "....KYYOOYYK....",
    ".....KYKKYK.....",
    "......K..K......",
    "................",
    "................",
]
SPRITES = {
    'hero_idle.bmp': HERO_TOP + HERO_LEGS['idle'],
    'hero_walk1.bmp': HERO_TOP + HERO_LEGS['walk1'],
    'hero_walk2.bmp': HERO_TOP + HERO_LEGS['walk2'],
    'bullet.bmp': BULLET,
    'enemy_bullet.bmp': ENEMY_BULLET,
    'soldier1.bmp': SOLDIER_BODY + SOLDIER_LEGS['walk1'],
    'soldier2.bmp': SOLDIER_BODY + SOLDIER_LEGS['walk2'],
    'drone1.bmp': DRONE1,
    'turret.bmp': TURRET,
    'pickup_spread.bmp': PICKUP_SPREAD,
    'pickup_life.bmp': PICKUP_LIFE,
    'boss.bmp': BOSS,
}


# ---------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------
def ground_top():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y < 3:
                ch = 'G' if (x + y) % 4 else 'g'
            elif y < 6:
                ch = 'B' if (x * 3 + y) % 5 else 'b'
            elif (x * 5 + y * 3) % 17 == 0:
                ch = 'b'
            else:
                ch = 'B'
            row += ch
        rows.append(row)
    return rows


def ground_fill():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if (x * 7 + y * 11) % 23 == 0:
                ch = 'b'
            elif (x + y) % 7 == 0:
                ch = 'S'
            else:
                ch = 'B'
            row += ch
        rows.append(row)
    return rows


def leaves():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            dx, dy = x - 8, y - 8
            if dx * dx + dy * dy < 52:
                ch = 'G' if (x + y) % 5 else 'g'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def stone_block():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y % 8 == 6 or x % 8 == 6:
                ch = 's'
            elif (x * 3 + y * 5) % 11 == 0:
                ch = 'S'
            else:
                ch = 's'
            row += ch
        rows.append(row)
    return rows


def water():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if (x // 4 + y // 4) % 2:
                ch = 'W'
            else:
                ch = 'w'
            if y % 8 == 3 and x % 8 < 4:
                ch = 'w'
            row += ch
        rows.append(row)
    return rows


def metal():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y in (0, 15) or x in (0, 15):
                ch = 'K'
            elif (x + y) % 9 == 0:
                ch = 'M'
            else:
                ch = 's'
            row += ch
        rows.append(row)
    return rows


def platform():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y < 3:
                ch = 'Y'
            elif y < 6:
                ch = 'B'
            elif y < 8:
                ch = 'b'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


def crate():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                ch = 'b'
            elif x % 7 == 0 or y % 7 == 0:
                ch = 'B'
            else:
                ch = 'B'
            row += ch
        rows.append(row)
    return rows


def spikes():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if y > 10 - (x % 8) // 2 and (x % 8) < 7:
                ch = 'M'
            else:
                ch = 's'
            row += ch
        rows.append(row)
    return rows


def vine():
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            if abs((x % 8) - 4) < 2:
                ch = 'G'
            elif (x + y) % 7 == 0:
                ch = 'g'
            else:
                ch = '.'
            row += ch
        rows.append(row)
    return rows


TILES = [
    ground_top(), ground_fill(), leaves(), stone_block(), water(), metal(),
    platform(), crate(), spikes(), vine(), stone_block(), leaves(),
]
SOLID = {0, 1, 3, 5, 6, 7, 8, 10}
T_GROUND_TOP, T_GROUND_FILL, T_LEAVES, T_STONE, T_WATER, T_METAL, \
    T_PLATFORM, T_CRATE, T_SPIKES, T_VINE, T_STONE2, T_LEAVES2 = range(12)


def flat_tile(fill, accent, motif):
    rows = []
    for y in range(16):
        row = ''
        for x in range(16):
            u, v = x % 8, y % 8
            if motif == 'ground':
                ch = accent if v < 2 else fill
            elif motif == 'leaves':
                ch = accent if (u - 4) * (u - 4) + (v - 4) * (v - 4) < 12 else fill
            elif motif == 'stone':
                ch = accent if (v == 0 or u == 0) else fill
            elif motif == 'water':
                ch = accent if (u + v) % 4 == 0 else fill
            elif motif == 'metal':
                ch = accent if (u in (0, 7) or v in (0, 7)) else fill
            elif motif == 'platform':
                ch = accent if v < 2 else fill
            elif motif == 'crate':
                ch = accent if (u in (0, 7) or v in (0, 7)) else fill
            elif motif == 'spikes':
                ch = accent if v > 5 else fill
            elif motif == 'vine':
                ch = accent if abs(u - 4) < 2 else fill
            else:
                ch = fill
            row += ch
        rows.append(row)
    return rows


SNES_TILES = [
    flat_tile('G', 'g', 'ground'), flat_tile('B', 'b', 'ground'),
    flat_tile('g', 'G', 'leaves'), flat_tile('s', 'S', 'stone'),
    flat_tile('W', 'w', 'water'), flat_tile('s', 'M', 'metal'),
    flat_tile('B', 'Y', 'platform'), flat_tile('B', 'b', 'crate'),
    flat_tile('s', 'M', 'spikes'), flat_tile('g', 'G', 'vine'),
    flat_tile('s', 'S', 'stone'), flat_tile('g', 'G', 'leaves'),
]


def gid(tile_index):
    return tile_index + 1


def solids_for(data):
    result = set()
    for y in range(15):
        for x in range(40):
            value = data[y * 40 + x]
            if value and (value - 1) in SOLID:
                result.add((x, y))
    return result


def level_1_map():
    """Sector 1: Jungle Perimeter — full 40-column map bounded at cols 0 and 39."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GROUND_TOP))
        put(data, x, 14, gid(T_GROUND_FILL))

    for y in range(4, 13):
        put(data, 0, y, gid(T_METAL))
        put(data, 39, y, gid(T_METAL))
    for x in (4, 5, 6):
        put(data, x, 10, gid(T_PLATFORM))
    for x in (10, 11, 12, 13):
        put(data, x, 8, gid(T_PLATFORM))
    for x in (16, 17, 18):
        put(data, x, 11, gid(T_PLATFORM))
    for x in (22, 23, 24, 25):
        put(data, x, 9, gid(T_PLATFORM))
    for x in (28, 29, 30):
        put(data, x, 7, gid(T_PLATFORM))
    for x in (33, 34, 35):
        put(data, x, 10, gid(T_PLATFORM))
    put(data, 2, 12, gid(T_LEAVES))
    put(data, 8, 12, gid(T_CRATE))
    put(data, 15, 12, gid(T_CRATE))
    put(data, 21, 11, gid(T_VINE))
    put(data, 21, 12, gid(T_VINE))
    put(data, 27, 12, gid(T_CRATE))
    put(data, 32, 12, gid(T_LEAVES))
    put(data, 7, 5, gid(T_LEAVES2))
    put(data, 19, 4, gid(T_LEAVES))
    put(data, 31, 5, gid(T_LEAVES2))
    return data


def level_2_map():
    """Sector 2: Foundry Depths — full 40-column map bounded at cols 0 and 39."""
    data = blank_map()
    for x in range(40):
        put(data, x, 13, gid(T_GROUND_TOP))
        put(data, x, 14, gid(T_GROUND_FILL))

    for y in range(4, 13):
        put(data, 0, y, gid(T_METAL))
        put(data, 39, y, gid(T_METAL))
    for x in (4, 5, 6):
        put(data, x, 10, gid(T_METAL))
    for x in (9, 10, 11, 12):
        put(data, x, 8, gid(T_METAL))
    for x in (15, 16, 17):
        put(data, x, 11, gid(T_PLATFORM))
    for x in (20, 21, 22, 23):
        put(data, x, 9, gid(T_METAL))
    for x in (26, 27, 28):
        put(data, x, 7, gid(T_PLATFORM))
    for x in (32, 33, 34, 35):
        put(data, x, 10, gid(T_METAL))
    put(data, 8, 12, gid(T_CRATE))
    put(data, 14, 12, gid(T_SPIKES))
    put(data, 24, 12, gid(T_CRATE))
    put(data, 30, 12, gid(T_SPIKES))
    put(data, 37, 12, gid(T_CRATE))
    put(data, 7, 4, gid(T_METAL))
    put(data, 18, 5, gid(T_METAL))
    put(data, 29, 4, gid(T_METAL))
    return data


# Kept short for the SNES BRR line-length limit noted in Nocturne Keep.
MUSIC = [
    (262, 8), (330, 8), (392, 8), (330, 8), (262, 8), (294, 8), (330, 16),
    (349, 8), (440, 8), (523, 8), (440, 8), (349, 8), (330, 8), (294, 16),
    (262, 8), (330, 8), (392, 8), (523, 8), (440, 8), (392, 8), (330, 16),
]
SFX_SHOT = [(1200, 2), (900, 2)]
SFX_HIT = [(300, 3), (200, 3)]
SFX_HURT = [(180, 5), (120, 6)]
SFX_EXPLODE = [(160, 4), (100, 5), (80, 6)]
SFX_POWER = [(660, 3), (880, 3), (1320, 5)]
SFX_CLEAR = [(523, 5), (659, 5), (784, 5), (1047, 12)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        bmp(ASSETS / name, rows, SPRITE_COLORS)
        bmp(gb / name, rows, MONO_SPRITE_COLORS)

    tile_sheet(ASSETS / 'jungle_tiles.png', TILES, TILE_COLORS)
    tile_sheet(gb / 'jungle_tiles.png', TILES, MONO_TILE_COLORS)
    tile_sheet(ASSETS / 'snes_tiles.png', SNES_TILES, TILE_COLORS)
    tileset_json(MAPS / 'jungle_tiles.tsj', 'jungle_tiles', '../assets/jungle_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'jungle_tiles_gb.tsj', 'jungle_tiles_gb', '../assets/gb/jungle_tiles.png',
                 len(TILES), SOLID)
    tileset_json(MAPS / 'jungle_tiles_snes.tsj', 'jungle_tiles_snes', '../assets/snes_tiles.png',
                 len(TILES), SOLID)

    level1 = level_1_map()
    level2 = level_2_map()
    tiled_map(MAPS / 'level_1.json', level1, 'jungle_tiles.tsj', layer_name='Mission')
    tiled_map(MAPS / 'level_1_gb.json', level1, 'jungle_tiles_gb.tsj', layer_name='Mission')
    tiled_map(MAPS / 'level_1_snes.json', level1, 'jungle_tiles_snes.tsj', layer_name='Mission')
    tiled_map(MAPS / 'level_2.json', level2, 'jungle_tiles.tsj', layer_name='Mission')
    tiled_map(MAPS / 'level_2_gb.json', level2, 'jungle_tiles_gb.tsj', layer_name='Mission')
    tiled_map(MAPS / 'level_2_snes.json', level2, 'jungle_tiles_snes.tsj', layer_name='Mission')

    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(level1, solids_for(level1), 'build_mission_map_1')
    lines += ['']
    lines += script_map_calls(level2, solids_for(level2), 'build_mission_map_2')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    rows = []
    for y in range(240):
        row = []
        for x in range(320):
            shade = 10 + (y * 18) // 240
            colour = (shade, shade + 10, shade + 4, 255)
            if y < 120 and (x * 5 + y * 9) % 173 == 0:
                colour = (200, 220, 160, 255)
            row.append(colour)
        rows.append(row)
    png(ASSETS / 'backdrop.png', rows)

    tones(ASSETS / 'theme.m8t', MUSIC, 'Iron Meridian looping theme')
    tones(ASSETS / 'shot.m8t', SFX_SHOT, 'rifle shot')
    tones(ASSETS / 'hit.m8t', SFX_HIT, 'enemy hit')
    tones(ASSETS / 'hurt.m8t', SFX_HURT, 'commando hit')
    tones(ASSETS / 'explode.m8t', SFX_EXPLODE, 'explosion')
    tones(ASSETS / 'power.m8t', SFX_POWER, 'power-up')
    tones(ASSETS / 'clear.m8t', SFX_CLEAR, 'sector core destroyed')
    tones(ASSETS / 'sfx.m8t', SFX_SHOT, 'low-resource shared effect')
    for name in ('theme', 'shot', 'hit', 'hurt', 'explode', 'power', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')
    print(f'Generated Iron Meridian resources in {HERE}')


if __name__ == '__main__':
    main()
