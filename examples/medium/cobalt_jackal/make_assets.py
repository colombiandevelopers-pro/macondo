"""Generate every original resource for Cobalt Jackal.

Original Contra-inspired 16x16 pixel-art sprites, detailed bunker/jungle tiles,
full 40x15 vertical-slice map with background scenery and extraction gate,
generated script maps/tables, and original .m8t / WAV chiptune audio.
No third-party art or samples are used.

Outputs:
  assets/*.bmp            colour sprites (SNES / desktop / fallback)
  assets/gb/*.bmp         three-tone sprites (GB / GBC / NGPC)
  assets/tiles.png        colour tile sheet (desktop script map / fallback)
  assets/gb/tiles.png     three-tone tile sheet (GB / NGPC)
  assets/snes_tiles.png   colour tile sheet (SNES)
  assets/maps/level*.json        Tiled 40x15 level for console targets
  assets/maps/level_tiles*.tsj   Tilesets (solid property on floor and wall only)
  config/script_maps.maco desktop script map (VM does not read Tiled JSON)
  config/level_data.maco  one-way + hazard tables shared with the map
  assets/theme.*, shot.*, hit.*, hurt.*, power.*, clear.*, sfx.m8t

Run:
    python examples/medium/cobalt_jackal/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import (bmp, blank_map, put, render_wav, script_map_calls,
                         tiled_map, tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'assets' / 'maps'
CONFIG = HERE / 'config'

# ---------------------------------------------------------------------------
# Palettes.  Colour targets use a rich 16-bit-style palette; GB / GBC / NGPC
# map every shade cleanly to three opaque tones + transparency.
# ---------------------------------------------------------------------------
COLOR = {
    'K': (16, 20, 40),      # deep navy-black outline
    'B': (40, 104, 232),    # cobalt jackal armor / bandana
    'H': (128, 192, 255),   # bright cobalt highlight
    'S': (240, 184, 136),   # skin tone
    's': (176, 112, 72),    # shaded skin / leather
    'W': (248, 248, 248),   # crisp white
    'Y': (248, 208, 56),    # amber / gold
    'O': (248, 120, 32),    # fiery orange
    'C': (64, 224, 248),    # electric cyan
    'R': (224, 48, 48),     # crimson red
    'r': (144, 24, 32),     # dark red
    'M': (152, 164, 184),   # gunmetal steel
    'D': (72, 84, 108),     # dark gunmetal / boots
}
MONO = {
    'K': (0, 0, 0),
    'B': (170, 170, 170),
    'H': (255, 255, 255),
    'S': (255, 255, 255),
    's': (170, 170, 170),
    'W': (255, 255, 255),
    'Y': (255, 255, 255),
    'O': (170, 170, 170),
    'C': (255, 255, 255),
    'R': (170, 170, 170),
    'r': (0, 0, 0),
    'M': (170, 170, 170),
    'D': (170, 170, 170),
}
RUNNER_COLOR = dict(COLOR, B=(216, 48, 48), H=(255, 136, 112))
RUNNER_MONO = dict(MONO, B=(170, 170, 170), H=(255, 255, 255))

TILE_COLOR = {
    'K': (18, 22, 42),
    'D': (44, 54, 80),
    'B': (68, 92, 136),
    'M': (128, 148, 180),
    'H': (184, 212, 244),
    'G': (56, 152, 72),
    'g': (32, 96, 48),
    'Y': (240, 192, 48),
    'O': (216, 104, 32),
    'C': (64, 224, 248),
    'R': (216, 56, 56),
    'W': (244, 248, 252),
}
MONO_TILE = {
    'K': (0, 0, 0),
    'D': (170, 170, 170),
    'B': (170, 170, 170),
    'M': (170, 170, 170),
    'H': (255, 255, 255),
    'G': (170, 170, 170),
    'g': (0, 0, 0),
    'Y': (255, 255, 255),
    'O': (170, 170, 170),
    'C': (255, 255, 255),
    'R': (170, 170, 170),
    'W': (255, 255, 255),
}


def blank_rows():
    return [[' '] * 16 for _ in range(16)]


def rows_of(grid):
    return [''.join(row) for row in grid]


# ---------------------------------------------------------------------------
# Player pixel art (16x16): Cobalt Jackal commando
# ---------------------------------------------------------------------------
PLAYER_IDLE = [
    "     KKKKK      ",
    "    KHHHHBK     ",
    "  KKBBBBBBK     ",
    " KHKBSSSSSK     ",
    "    KSKSWSK     ",
    "    KSSSSsK     ",
    "    KBBBBBK     ",
    "   KHBBDDBBK    ",
    "   KBSDDDDMMMK  ",
    "   KBBDDDDDDK   ",
    "    KBBBBBBK    ",
    "    KDDKKDDK    ",
    "    KDDKKDDK    ",
    "    KDDKKDDK    ",
    "   KDDK  KDDK   ",
    "   KKKK  KKKK   ",
]

PLAYER_RUN1 = [
    "     KKKKK      ",
    "  KKKHHHHBK     ",
    " KHKBBBBBBK     ",
    "    KBSSSSK     ",
    "    KSKSWSK     ",
    "    KSSSSsK     ",
    "   KBBBBBBK     ",
    "   KHBDDDDMMMK  ",
    "   KBSDDDDDDK   ",
    "    KBBBBBBK    ",
    "   KDDK  KDDK   ",
    "  KDDK    KDDK  ",
    " KDDK      KDDK ",
    " KDK        KDK ",
    " KKK        KKK ",
    "                ",
]

PLAYER_RUN2 = [
    "                ",
    "     KKKKK      ",
    "   KKHHHHBK     ",
    "  KHKBBBBBK     ",
    "    KBSSSSK     ",
    "    KSKSWSK     ",
    "    KSSSSsK     ",
    "   KBBBBBBK     ",
    "   KHBDDDDMMMK  ",
    "   KBSDDDDDDK   ",
    "    KBBBBBBK    ",
    "     KDDDDK     ",
    "     KDDDK      ",
    "    KDDKDK      ",
    "    KDDKKDK     ",
    "    KKKKKKK     ",
]

PLAYER_CROUCH = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "    KKKKK       ",
    "  KKHHHHBK      ",
    " KHKBSSSSK      ",
    "   KKSKSWSK     ",
    "  KBBBBDDDDMMMK ",
    "  KHBDDDDDDDDK  ",
    "  KDDDDKKKKDDK  ",
    "  KKKKK    KKKK ",
]

PLAYER_BALL = [
    "                ",
    "                ",
    "                ",
    "     KKKKKK     ",
    "    KHHHHBBK    ",
    "   KHHBBBBBBK   ",
    "   KHBBDDDBBK   ",
    "   KBBDDDDDBK   ",
    "   KBBDDDDHBK   ",
    "   KBBBBBBHHK   ",
    "    KBBHHHHK    ",
    "     KKKKKK     ",
    "                ",
    "                ",
    "                ",
    "                ",
]

AIM_MARKER = [
    "                ",
    "                ",
    "                ",
    "    KK    KK    ",
    "   KYYK  KYYK   ",
    "   KYK    KYK   ",
    "                ",
    "       WW       ",
    "       WW       ",
    "                ",
    "   KYK    KYK   ",
    "   KYYK  KYYK   ",
    "    KK    KK    ",
    "                ",
    "                ",
    "                ",
]

# ---------------------------------------------------------------------------
# Projectiles & FX
# ---------------------------------------------------------------------------
BULLET_RIFLE = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "     KKKKK      ",
    "    KYYYYWK     ",
    "    KYYYYWK     ",
    "     KKKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

BULLET_SPREAD = [
    "                ",
    "                ",
    "                ",
    "                ",
    "      KKKK      ",
    "     KROORK     ",
    "    KROWWYOK    ",
    "    KROWWYOK    ",
    "     KROORK     ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

BULLET_LASER_H = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    " KKKKKKKKKKKKKK ",
    "KCHWWWWWWWWWWWHK",
    "KCHWWWWWWWWWWWHK",
    " KKKKKKKKKKKKKK ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

BULLET_LASER_V = [
    "       KK       ",
    "      KCHK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCWK      ",
    "      KCHK      ",
    "       KK       ",
]

BULLET_ENEMY = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "      KKKK      ",
    "     KRRRRK     ",
    "    KRRWWRRK    ",
    "    KRRWWRRK    ",
    "     KRRRRK     ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

EXPLOSION_1 = [
    "   K        K   ",
    "  KYK  KK  KYK  ",
    "   KYKKOOKKYK   ",
    "    KOWWWOK     ",
    "  KKOWWWWWOKK   ",
    " KOYWWWWWWWOK   ",
    "  KOWWWWWWWOK   ",
    "  KOWWWWWWWOK   ",
    " KOYWWWWWWWOK   ",
    "  KKOWWWWWOKK   ",
    "    KOWWWOK     ",
    "   KYKKOOKKYK   ",
    "  KYK  KK  KYK  ",
    "   K        K   ",
    "                ",
    "                ",
]

EXPLOSION_2 = [
    " K            K ",
    "KYK          KYK",
    " K   KK  KK   K ",
    "    KORKKROK    ",
    "   KORYWWYROK   ",
    "  KORYWWWWYROK  ",
    "  KOYWWWWWWYOK  ",
    "  KOYWWWWWWYOK  ",
    "  KORYWWWWYROK  ",
    "   KORYWWYROK   ",
    "    KORKKROK    ",
    " K   KK  KK   K ",
    "KYK          KYK",
    " K            K ",
    "                ",
    "                ",
]

MUZZLE_FLASH = [
    "                ",
    "                ",
    "                ",
    "                ",
    "      K         ",
    "     KYK  K     ",
    "    KYWYKKYK    ",
    "   KYWWWWWWYK   ",
    "   KYWWWWWWYK   ",
    "    KYWYKKYK    ",
    "     KYK  K     ",
    "      K         ",
    "                ",
    "                ",
    "                ",
    "                ",
]

# ---------------------------------------------------------------------------
# Enemy Runner (red cyber-trooper)
# ---------------------------------------------------------------------------
RUNNER_1 = [
    "     KKKKK      ",
    "    KRRRRRK     ",
    "   KRRYYYRRK    ",
    "   KRKKKKKRK    ",
    "    KrrrrrK     ",
    "    KBBBBBK     ",
    "   KHRBBDDBK    ",
    "   KRBDDDDMMMK  ",
    "   KRRDDDDDDK   ",
    "    KBBBBBBK    ",
    "   KDDK  KDDK   ",
    "  KDDK    KDDK  ",
    " KDDK      KDDK ",
    " KDK        KDK ",
    " KKK        KKK ",
    "                ",
]

RUNNER_2 = [
    "                ",
    "     KKKKK      ",
    "    KRRRRRK     ",
    "   KRRYYYRRK    ",
    "   KRKKKKKRK    ",
    "    KrrrrrK     ",
    "    KBBBBBK     ",
    "   KHRBBDDBK    ",
    "   KRBDDDDMMMK  ",
    "   KRRDDDDDDK   ",
    "    KBBBBBBK    ",
    "     KDDDDK     ",
    "     KDDDK      ",
    "    KDDKDK      ",
    "    KDDKKDK     ",
    "    KKKKKKK     ",
]

# ---------------------------------------------------------------------------
# Turret: armored domed gun-pod + directional barrel in each of the 8 octants.
# Aim order: 0 right, 1 down-right, 2 down, 3 down-left, 4 left, 5 up-left,
# 6 up, 7 up-right.
# ---------------------------------------------------------------------------
AIM_DX = (1, 1, 0, -1, -1, -1, 0, 1)
AIM_DY = (0, 1, 1, 1, 0, -1, -1, -1)


def sprite_turret(aim):
    g = blank_rows()
    # Armored pod base
    pod = [
        "                ",
        "                ",
        "                ",
        "     KKKKKK     ",
        "    KMMMMMMK    ",
        "   KMHHHHMMMK   ",
        "  KMMRRRRRRMMK  ",
        "  KMDRRWWWRDMK  ",
        "  KMDRRRRRRDMK  ",
        "  KMMDDDDDDMMK  ",
        "  KMMMMMMMMMMK  ",
        " KDDDDDDDDDDDDK ",
        " KKKKKKKKKKKKKK ",
        "                ",
        "                ",
        "                ",
    ]
    for y in range(16):
        for x in range(16):
            g[y][x] = pod[y][x]
    dx, dy = AIM_DX[aim], AIM_DY[aim]
    # Draw armored barrel along aim vector from center (8, 8)
    for step in range(3, 7):
        bx = 7 + dx * step
        by = 7 + dy * step
        for oy in (0, 1):
            for ox in (0, 1):
                px, py = bx + ox, by + oy
                if 0 <= px < 16 and 0 <= py < 16:
                    if step == 6:
                        g[py][px] = 'Y' if (ox == 0 and oy == 0) else 'K'
                    else:
                        g[py][px] = 'D' if (ox == 1 or oy == 1) else 'M'
    return rows_of(g)


# ---------------------------------------------------------------------------
# Pickups: Winged Contra-style Weapon Capsule (S / L)
# ---------------------------------------------------------------------------
LETTER_S = (
    "11110",
    "10000",
    "10000",
    "01110",
    "00001",
    "00001",
    "11110",
)
LETTER_L = (
    "10000",
    "10000",
    "10000",
    "10000",
    "10000",
    "10000",
    "11111",
)


def sprite_pickup(letter, fill):
    capsule = [
        "   KKKKKKKKKK   ",
        "  KMMMMMMMMMMK  ",
        " KHM        MHK ",
        "KM            MK",
        "KM            MK",
        "KD            DK",
        "KD            DK",
        "KD            DK",
        "KD            DK",
        "KD            DK",
        "KM            MK",
        "KM            MK",
        " KDM        MDK ",
        "  KDDDDDDDDDDK  ",
        "   KKKKKKKKKK   ",
        "                ",
    ]
    g = [list(row) for row in capsule]
    for yy in range(2, 13):
        for xx in range(2, 14):
            if g[yy][xx] == ' ':
                g[yy][xx] = fill
    for yy, row in enumerate(letter):
        for xx, bit in enumerate(row):
            if bit == '1':
                g[4 + yy][5 + xx] = 'W'
    return rows_of(g)


SPRITE_SPECS = {
    'player_idle': (PLAYER_IDLE, COLOR, MONO),
    'player_run1': (PLAYER_RUN1, COLOR, MONO),
    'player_run2': (PLAYER_RUN2, COLOR, MONO),
    'player_ball': (PLAYER_BALL, COLOR, MONO),
    'player_crouch': (PLAYER_CROUCH, COLOR, MONO),
    'aim_marker': (AIM_MARKER, COLOR, MONO),
    'bullet_rifle': (BULLET_RIFLE, COLOR, MONO),
    'bullet_spread': (BULLET_SPREAD, COLOR, MONO),
    'bullet_laser_h': (BULLET_LASER_H, COLOR, MONO),
    'bullet_laser_v': (BULLET_LASER_V, COLOR, MONO),
    'bullet_enemy': (BULLET_ENEMY, COLOR, MONO),
    'runner1': (RUNNER_1, RUNNER_COLOR, RUNNER_MONO),
    'runner2': (RUNNER_2, RUNNER_COLOR, RUNNER_MONO),
    'pickup_s': (sprite_pickup(LETTER_S, 'O'), COLOR, MONO),
    'pickup_l': (sprite_pickup(LETTER_L, 'C'), COLOR, MONO),
    'explosion1': (EXPLOSION_1, COLOR, MONO),
    'explosion2': (EXPLOSION_2, COLOR, MONO),
    'muzzle': (MUZZLE_FLASH, COLOR, MONO),
}

for _aim in range(8):
    SPRITE_SPECS[f'turret_{_aim}'] = (sprite_turret(_aim), COLOR, MONO)


# ---------------------------------------------------------------------------
# Tiles (8 x 16x16 = 128x16 PNG):
#   0 floor    (solid)      1 one-way platform (non-solid)
#   2 wall     (solid)      3 spikes           (non-solid, hazard table)
#   4 pillar   (non-solid)  5 bunker window    (non-solid)
#   6 gate_top (non-solid)  7 gate_base        (non-solid)
# ---------------------------------------------------------------------------
def tile_floor():
    return [
        "KKKKKKKKKKKKKKKK",
        "GGGGGGGGGGGGGGGG",
        "GggggGGggggGGggG",
        "HHHHHHHHHHHHHHHH",
        "KBBBBBBBBBBBBBBK",
        "KBMDDDDDDDDDDBMK",
        "KBDKKKKKKKKKKDBK",
        "KBDKBBBBBBBBKDBK",
        "KBDKBMMBBMMBKDBK",
        "KBDKBBBBBBBBKDBK",
        "KBDKKKKKKKKKKDBK",
        "KBMDDDDDDDDDDBMK",
        "KBBBBBBBBBBBBBBK",
        "KDDDDDDDDDDDDDDK",
        "KDDDDDDDDDDDDDDK",
        "KKKKKKKKKKKKKKKK",
    ]


def tile_platform():
    return [
        "KKKKKKKKKKKKKKKK",
        "YYYYYYYYYYYYYYYY",
        "YOKKYYOKKYYOKKYK",
        "KKKKKKKKKKKKKKKK",
        "..KMMK....KMMK..",
        "..KDDK....KDDK..",
        "...KDDK..KDDK...",
        "....KKKKKKKK....",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
    ]


def tile_wall():
    return [
        "KKKKKKKKKKKKKKKK",
        "KHHHHHHHHHHHHHHK",
        "KHMDDDDDDDDDDMHK",
        "KHDMMMMMMMMMMDMK",
        "KHDMHHHHHHHHMDMK",
        "KHDMHBBBBBBHMDMK",
        "KHDMHBKKKKBHMDMK",
        "KHDMHBKDDKBHMDMK",
        "KHDMHBKDDKBHMDMK",
        "KHDMHBKKKKBHMDMK",
        "KHDMHBBBBBBHMDMK",
        "KHDMHHHHHHHHMDMK",
        "KHDMMMMMMMMMMDMK",
        "KHMDDDDDDDDDDDMK",
        "KDDDDDDDDDDDDDDK",
        "KKKKKKKKKKKKKKKK",
    ]


def tile_spikes():
    return [
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "...KK......KK...",
        "..KWRK....KWRK..",
        "..KWMK....KWMK..",
        ".KWHMK....KWHMK.",
        ".KWBMK....KWBMK.",
        "KWHBMKK..KWHBMKK",
        "KDBBMKK..KDBBMKK",
        "KRRRRRRRRRRRRRRK",
        "KKKKKKKKKKKKKKKK",
    ]


def tile_pillar():
    return [
        "....KKKKKKKK....",
        "....KDBBBBDK....",
        "....KDBMMBDK....",
        "....KDBBBBDK....",
        "....KDBKKBDK....",
        "....KDBBBBDK....",
        "....KDBMMBDK....",
        "....KDBBBBDK....",
        "....KDBKKBDK....",
        "....KDBBBBDK....",
        "....KDBMMBDK....",
        "....KDBBBBDK....",
        "....KDBKKBDK....",
        "....KDBBBBDK....",
        "....KDBMMBDK....",
        "....KKKKKKKK....",
    ]


def tile_bunker_window():
    return [
        "................",
        "..KKKKKKKKKKKK..",
        ".KDDDDDDDDDDDDK.",
        ".KDKCCCCCCCCKDK.",
        ".KDKCHHHHHHCKDK.",
        ".KDKCHWWWWICKDK.".replace('I', 'H'),
        ".KDKCHHHHHHCKDK.",
        ".KDKCCCCCCCCKDK.",
        ".KDDDDDDDDDDDDK.",
        "..KKKKKKKKKKKK..",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
    ]


def tile_gate_top():
    return [
        "..KKKKKKKKKKKK..",
        ".KYYYYYYYYYYYYK.",
        ".KYKKRRRRRRKKYK.",
        "KMMKKRWWWWWRKKMK",
        "KDMKCCCCCCCCKMDK",
        "KDMKCHHHHHHCKMDK",
        "KDMKCWWWWWWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWWWWWWCKMDK",
        "KDMKCHHHHHHCKMDK",
        "KDMKCCCCCCCCKMDK",
        "KDMKKKKKKKKKKMDK",
        "KDMKDDDDDDDDKMDK",
        "KDMKDDDDDDDDKMDK",
        "KDMKDDDDDDDDKMDK",
    ]


def tile_gate_base():
    return [
        "KDMKCCCCCCCCKMDK",
        "KDMKCCHHHHCCKMDK",
        "KDMKCHWWWWICKMDK".replace('I', 'H'),
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCWCCCCWCKMDK",
        "KDMKCHWWWWICKMDK".replace('I', 'H'),
        "KDMKCCHHHHCCKMDK",
        "KDMKCCCCCCCCKMDK",
        "KMMKKKKKKKKKKMMK",
        "KDDDDDDDDDDDDDDK",
        "KKKKKKKKKKKKKKKK",
    ]


TILES = [
    tile_floor(),
    tile_platform(),
    tile_wall(),
    tile_spikes(),
    tile_pillar(),
    tile_bunker_window(),
    tile_gate_top(),
    tile_gate_base(),
]
T_FLOOR, T_PLATFORM, T_WALL, T_SPIKES, T_PILLAR, T_WINDOW, T_GATE_TOP, T_GATE_BASE = range(8)
SOLID_IDS = {T_FLOOR, T_WALL}
GID = {i: i + 1 for i in range(len(TILES))}

# ---------------------------------------------------------------------------
# Level geometry (40x15 tiles = 640x240 px).  Gameplay lives in rows 6..14 so
# it stays inside the 160x144 Game Boy viewport (camera y = 96 there).
# ---------------------------------------------------------------------------
PITS = {13, 14, 25, 26}            # floor gaps (cols), 32 px wide
ONEWAY_PLATFORMS = [
    (2, 11, 4),     # A  x 32..96   top 176
    (6, 9, 4),      # B  x 96..160  top 144
    (3, 7, 4),      # C  x 48..112  top 112
    (6, 11, 4),     # D  x 96..160  top 176
    (12, 11, 4),    # E  bridge over pit 1, x 192..256 top 176
    (18, 9, 4),     # F  above spikes H0, x 288..352 top 144
]
HAZARDS = [
    (20, 12, 1),    # spikes H0: x 320..336, y 192..208
    (30, 12, 1),    # spikes H1: x 480..496, y 192..208
]
SOLID_BLOCKS = [
    (16, 12, 2, 1),  # crate block x 256..288, top 192
]


def build_level():
    data = blank_map(40, 15, 0)
    for x in range(40):
        if x not in PITS:
            put(data, x, 13, GID[T_FLOOR])
            put(data, x, 14, GID[T_FLOOR])
    for y in range(6, 13):
        put(data, 0, y, GID[T_WALL])
    for y in range(0, 13):
        put(data, 39, y, GID[T_WALL])

    # Decorative background pillars & bunker windows (non-solid)
    for col in (2, 9, 12, 15, 22, 28, 34):
        for y in range(12, 13):
            if col not in (16, 17, 20, 30):
                put(data, col, y, GID[T_PILLAR])
    for col in (4, 8, 24, 32):
        put(data, col, 10, GID[T_WINDOW])

    # Extraction gate at GOAL_X = 600 (col 37)
    put(data, 37, 11, GID[T_GATE_TOP])
    put(data, 37, 12, GID[T_GATE_BASE])

    for col, row, width in ONEWAY_PLATFORMS:
        for i in range(width):
            put(data, col + i, row, GID[T_PLATFORM])
    for col, row, width in HAZARDS:
        for i in range(width):
            put(data, col + i, row, GID[T_SPIKES])
    for col, row, width, height in SOLID_BLOCKS:
        for yy in range(row, row + height):
            for xx in range(col, col + width):
                put(data, xx, yy, GID[T_WALL])
    return data


def solid_cells(data):
    solids = set()
    for y in range(15):
        for x in range(40):
            tile = data[y * 40 + x]
            if tile and (tile - 1) in SOLID_IDS:
                solids.add((x, y))
    return solids


# ---------------------------------------------------------------------------
# Original Contra-style driving chiptune music + punchy SFX
# ---------------------------------------------------------------------------
MUSIC = [
    # Tight, driving Contra-style minor-key action loop (~216 frames)
    (330, 6), (330, 6), (392, 6), (440, 6), (494, 6), (440, 6), (392, 6), (330, 6),
    (294, 6), (294, 6), (349, 6), (440, 6), (392, 12), (330, 12),
    (523, 6), (587, 6), (659, 12), (587, 6), (523, 6), (494, 12),
    (440, 6), (392, 6), (330, 6), (294, 6), (330, 16), (0, 8),
]
SFX_SHOT = [(1100, 1), (780, 1), (480, 2)]
SFX_HIT = [(360, 2), (240, 2), (140, 3)]
SFX_HURT = [(280, 3), (180, 4), (110, 5)]
SFX_POWER = [(523, 2), (659, 2), (784, 2), (1047, 4), (1319, 5)]
SFX_CLEAR = [(523, 4), (659, 4), (784, 4), (1047, 6), (784, 4), (1047, 14)]
SFX_SHARED = [(980, 2), (520, 2)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    CONFIG.mkdir(parents=True, exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(parents=True, exist_ok=True)

    for name, (rows, colors, mono_colors) in SPRITE_SPECS.items():
        assert len(rows) == 16 and all(len(row) == 16 for row in rows), name
        bmp(ASSETS / f'{name}.bmp', rows, colors)
        bmp(gb / f'{name}.bmp', rows, mono_colors)

    tile_sheet(ASSETS / 'tiles.png', TILES, TILE_COLOR)
    tile_sheet(gb / 'tiles.png', TILES, MONO_TILE)
    tile_sheet(ASSETS / 'snes_tiles.png', TILES, TILE_COLOR)

    tileset_json(MAPS / 'level_tiles.tsj', 'level_tiles', '../tiles.png',
                 len(TILES), SOLID_IDS)
    tileset_json(MAPS / 'level_tiles_gb.tsj', 'level_tiles_gb', '../gb/tiles.png',
                 len(TILES), SOLID_IDS)
    tileset_json(MAPS / 'level_tiles_snes.tsj', 'level_tiles_snes', '../snes_tiles.png',
                 len(TILES), SOLID_IDS)

    level = build_level()
    tiled_map(MAPS / 'level.json', level, 'level_tiles.tsj', layer_name='Level')
    tiled_map(MAPS / 'level_gb.json', level, 'level_tiles_gb.tsj', layer_name='Level')
    tiled_map(MAPS / 'level_snes.json', level, 'level_tiles_snes.tsj', layer_name='Level')

    lines = ['// Generated by make_assets.py. Do not edit by hand.', '']
    lines += script_map_calls(level, solid_cells(level), 'build_level_map')
    (CONFIG / 'script_maps.maco').write_text('\n'.join(lines) + '\n', encoding='ascii')

    ldata = ['// Generated by make_assets.py. Do not edit by hand.',
             '// oneway[i] / hazard[i] = col | (width_tiles << 6) | (row << 12)', '',
             'FUNCTION init_level_data() {']
    for i, (col, row, width) in enumerate(ONEWAY_PLATFORMS):
        ldata.append(f'    oneway[{i}] = {col} | ({width} << 6) | ({row} << 12);')
    for i, (col, row, width) in enumerate(HAZARDS):
        ldata.append(f'    hazard[{i}] = {col} | ({width} << 6) | ({row} << 12);')
    ldata.append('}')
    (CONFIG / 'level_data.maco').write_text('\n'.join(ldata) + '\n', encoding='ascii')

    # Audio: tone files for low-resource consoles, rendered WAV for desktop/PCM.
    tones(ASSETS / 'theme.m8t', MUSIC, 'Cobalt Jackal looping theme')
    tones(ASSETS / 'shot.m8t', SFX_SHOT, 'rifle/spread/laser shot')
    tones(ASSETS / 'hit.m8t', SFX_HIT, 'enemy hit')
    tones(ASSETS / 'hurt.m8t', SFX_HURT, 'player hit')
    tones(ASSETS / 'power.m8t', SFX_POWER, 'weapon pickup')
    tones(ASSETS / 'clear.m8t', SFX_CLEAR, 'mission clear')
    tones(ASSETS / 'sfx.m8t', SFX_SHARED, 'shared low-resource effect')
    for name in ('theme', 'shot', 'hit', 'hurt', 'power', 'clear'):
        render_wav(ASSETS / f'{name}.m8t', ASSETS / f'{name}.wav')

    print(f'Generated Cobalt Jackal resources in {HERE}')


if __name__ == '__main__':
    main()
