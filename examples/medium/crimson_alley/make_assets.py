"""Generate original pixel art, Tiled maps, and .m8t audio for Crimson Alley.

Run:
    python examples/medium/crimson_alley/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import bmp, png, render_wav, script_map_calls, tile_sheet, tileset_json, tiled_map, tones


# ---------------------------------------------------------------------------
# Palettes (strictly within GB 2bpp, NGPC 2bpp, and SNES 4bpp budgets)
# ---------------------------------------------------------------------------

GB_SPRITE = {
    ' ': None,
    'K': (0, 0, 0, 255),
    'D': (85, 85, 85, 255),
    'L': (170, 170, 170, 255),
    'H': (255, 255, 255, 255),
    # Map all accent letters to 3-tone GB shades (max 3 opaque colors/sprite)
    'B': (85, 85, 85, 255),
    'R': (85, 85, 85, 255),
    'P': (170, 170, 170, 255),
    'O': (85, 85, 85, 255),
    'Y': (255, 255, 255, 255),
    'S': (170, 170, 170, 255),
}

# NGPC: each sprite uses K, H, and 1 accent color -> <= 3 opaque colors per 8x8 tile
NGPC_SPRITE = {
    ' ': None,
    'K': (16, 16, 24, 255),
    'H': (248, 248, 240, 255),
    'B': (48, 128, 248, 255),   # Player blue jacket
    'R': (224, 56, 64, 255),    # Williams red vest / Hit spark
    'P': (208, 72, 224, 255),   # Linda magenta/purple
    'O': (240, 128, 40, 255),   # Abobo orange/skin
    'Y': (248, 216, 72, 255),   # Weapons / gold
    'S': (168, 176, 192, 255),  # Steel
    'D': (48, 128, 248, 255),
    'L': (248, 216, 72, 255),
}

SNES_SPRITE = {
    ' ': None,
    'K': (16, 16, 24, 255),
    'H': (248, 240, 216, 255),
    'B': (48, 120, 232, 255),
    'R': (216, 48, 56, 255),
    'P': (192, 64, 208, 255),
    'O': (232, 128, 48, 255),
    'Y': (248, 208, 64, 255),
    'S': (168, 176, 192, 255),
    'D': (72, 72, 88, 255),
    'L': (200, 200, 212, 255),
}

GB_TILE = {
    'K': (0, 0, 0),
    'D': (85, 85, 85),
    'L': (170, 170, 170),
    'H': (255, 255, 255),
    'R': (85, 85, 85),
    'B': (0, 0, 0),
    'Y': (255, 255, 255),
    'S': (170, 170, 170),
}

NGPC_TILE = {
    'K': (16, 16, 24),
    'D': (56, 56, 72),
    'L': (136, 144, 160),
    'H': (240, 240, 232),
    'R': (160, 48, 48),
    'B': (24, 32, 64),
    'Y': (248, 208, 64),
    'S': (104, 112, 128),
}

SNES_TILE = {
    'K': (16, 16, 24),
    'D': (52, 52, 68),
    'L': (144, 152, 168),
    'H': (240, 240, 232),
    'R': (168, 44, 48),
    'B': (24, 32, 72),
    'Y': (248, 208, 64),
    'S': (96, 104, 120),
}

# Shared 4bpp palette for GBC/GG/NES/SMS/PCE.  Every 8x8 quadrant uses at
# most three opaque colours (K/H/accent), satisfying the NES/GBC per-tile
# colour limits during conversion.
COLOR_SPRITE = NGPC_SPRITE
COLOR_TILE = {
    'K': (16, 16, 24),
    'D': (56, 56, 72),
    'L': (136, 144, 160),
    'H': (240, 240, 232),
    'R': (168, 44, 48),
    'B': (24, 32, 72),
    'Y': (248, 208, 64),
    'S': (104, 112, 128),
}

# Bright sprite palette for TMS9918 (SG-1000/Coleco/MSX): a TMS9918 16x16
# sprite has a single foreground colour, so make the dominant opaque colour a
# bright, visible one instead of the dark outline.
TMS_SPRITE = {
    ' ': None,
    'K': (255, 255, 255, 255),
    'H': (255, 255, 255, 255),
    'B': (66, 235, 245, 255),
    'R': (255, 121, 120, 255),
    'P': (201, 91, 186, 255),
    'O': (230, 206, 128, 255),
    'Y': (230, 206, 128, 255),
    'S': (204, 204, 204, 255),
    'D': (66, 235, 245, 255),
    'L': (230, 206, 128, 255),
}
TMS_TILE = NGPC_TILE

DESKTOP_SPRITE = SNES_SPRITE
DESKTOP_TILE = {
    'K': (14, 14, 22),
    'D': (48, 50, 66),
    'L': (152, 160, 176),
    'H': (244, 244, 236),
    'R': (184, 48, 56),
    'B': (20, 28, 68),
    'Y': (252, 212, 68),
    'S': (104, 112, 128),
}


def sprite_png(path: Path, rows: list[str], colors: dict) -> None:
    assert len(rows) == 16, f'{path}: expected 16 rows, got {len(rows)}'
    grid = []
    for r in rows:
        assert len(r) == 16, f'{path}: expected 16 cols, got {len(r)}'
        grid.append([colors.get(ch) for ch in r])
    png(path, grid)


def sprite_bmp(path: Path, rows: list[str], colors: dict) -> None:
    """SNES native sprite packer reads 24-bit BMP frames with magenta key."""
    assert len(rows) == 16, f'{path}: expected 16 rows, got {len(rows)}'
    for r in rows:
        assert len(r) == 16, f'{path}: expected 16 cols, got {len(r)}'
    rgb = {ch: color[:3] for ch, color in colors.items() if ch != ' '}
    bmp(path, rows, rgb)


# ---------------------------------------------------------------------------
# 16x16 Sprite Patterns (facing RIGHT; engine flips horizontally for LEFT)
# ---------------------------------------------------------------------------

PLAYER_IDLE = [
    "     KKKKKK     ",
    "    KKKKKKKK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KBBBBBBK    ",
    "   KBBBBBBBBK   ",
    "   KBKBBBBKBK   ",
    "   KHKBBBBKHK   ",
    "     KBBBBK     ",
    "    KBBBBBBK    ",
    "    KBBKKBBK    ",
    "    KBBKKBBK    ",
    "    KBB  BBK    ",
    "   KKHK  KHKK   ",
    "   KKKK  KKKK   ",
]

PLAYER_WALK = [
    "     KKKKKK     ",
    "    KKKKKKKK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KBBBBBBK    ",
    "   KBBBBBBBBK   ",
    "   KHKBBBBKHK   ",
    "     KBBBBK     ",
    "    KBBBBBBK    ",
    "    KBBKKBBK    ",
    "   KBBK  KBBK   ",
    "  KBBK    KBBK  ",
    "  KHK      KHK  ",
    "  KKK      KKK  ",
    "                ",
]

PLAYER_PUNCH = [
    "     KKKKKK     ",
    "    KKKKKKKK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KBBBBBBK    ",
    "   KBBBBBBBBKKKK",
    "   KBKBBBBKKHHHK",
    "     KBBBBKKKKKK",
    "    KBBBBBBK    ",
    "    KBBKKBBK    ",
    "    KBBKKBBK    ",
    "   KBBK  KBBK   ",
    "   KHK    KHK   ",
    "   KKK    KKK   ",
    "                ",
]

PLAYER_KICK = [
    "    KKKKKK      ",
    "   KKKKKKKK     ",
    "   KKHHHHKK     ",
    "   KKHKHHKK     ",
    "    KHHHHK      ",
    "   KBBBBBBK     ",
    "  KBBBBBBBBK    ",
    "  KHKBBBBKHK    ",
    "    KBBBBKKKKKK ",
    "   KBBBBBBBBBBHK",
    "   KBBKKKKKKKKKK",
    "   KBBK         ",
    "  KBBK          ",
    "  KHK           ",
    "  KKK           ",
    "                ",
]

PLAYER_UPPERCUT = [
    "          KKKK  ",
    "          KHHK  ",
    "     KKKKKKBBK  ",
    "    KKKKKKKKBK  ",
    "    KKHHHHKKBK  ",
    "    KKHKHHKKBK  ",
    "     KHHHHKKK   ",
    "    KBBBBBBK    ",
    "   KBBBBBBBBK   ",
    "   KHKBBBBK     ",
    "    KBBBBBBK    ",
    "    KBBKKBBK    ",
    "    KBBKKBBK    ",
    "    KHK  KHK    ",
    "    KKK  KKK    ",
    "                ",
]

PLAYER_HURT = [
    "   KKKKKK       ",
    "  KKKKKKKK      ",
    "  KKHHHHKK      ",
    "  KKHKHHKK      ",
    "   KHHHHK       ",
    "  KBBBBBBK      ",
    " KBBBBBBBBK     ",
    " KHKBBBBKHK     ",
    "   KBBBBK       ",
    "  KBBBBBBK      ",
    "  KBBKKBBK      ",
    " KBBK  KBBK     ",
    " KHK    KHK     ",
    " KKK    KKK     ",
    "                ",
    "                ",
]

PLAYER_JUMP = [
    "     KKKKKK     ",
    "    KKKKKKKK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "   KKKKKKKKKK   ",
    "  KHKBBBBBBKHK  ",
    "   KKBBBBBBKK   ",
    "    KBBBBBBK    ",
    "   KBBKKKKBBK   ",
    "  KBBK    KBBK  ",
    "  KHK      KHK  ",
    "  KKK      KKK  ",
    "                ",
    "                ",
    "                ",
]

WILLIAMS_IDLE = [
    "     KKKKKK     ",
    "    KRRRRRRK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KRRRRRRK    ",
    "   KRRRRRRRRK   ",
    "   KRKRRRRKRK   ",
    "   KHKRRRRKHK   ",
    "     KRRRRK     ",
    "    KRRRRRRK    ",
    "    KRRKKRRK    ",
    "    KRRKKRRK    ",
    "    KRR  RRK    ",
    "   KKHK  KHKK   ",
    "   KKKK  KKKK   ",
]

WILLIAMS_WALK = [
    "     KKKKKK     ",
    "    KRRRRRRK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KRRRRRRK    ",
    "   KRRRRRRRRK   ",
    "   KHKRRRRKHK   ",
    "     KRRRRK     ",
    "    KRRRRRRK    ",
    "    KRRKKRRK    ",
    "   KRRK  KRRK   ",
    "  KRRK    KRRK  ",
    "  KHK      KHK  ",
    "  KKK      KKK  ",
    "                ",
]

WILLIAMS_PUNCH = [
    "     KKKKKK     ",
    "    KRRRRRRK    ",
    "    KKHHHHKK    ",
    "    KKHKHHKK    ",
    "     KHHHHK     ",
    "    KRRRRRRK    ",
    "   KRRRRRRRRKKKK",
    "   KRKRRRRKKHHHK",
    "     KRRRRKKKKKK",
    "    KRRRRRRK    ",
    "    KRRKKRRK    ",
    "    KRRKKRRK    ",
    "   KRRK  KRRK   ",
    "   KHK    KHK   ",
    "   KKK    KKK   ",
    "                ",
]

WILLIAMS_HURT = [
    "   KKKKKK       ",
    "  KRRRRRRK      ",
    "  KKHHHHKK      ",
    "  KKHKHHKK      ",
    "   KHHHHK       ",
    "  KRRRRRRK      ",
    " KRRRRRRRRK     ",
    " KHKRRRRKHK     ",
    "   KRRRRK       ",
    "  KRRRRRRK      ",
    "  KRRKKRRK      ",
    " KRRK  KRRK     ",
    " KHK    KHK     ",
    " KKK    KKK     ",
    "                ",
    "                ",
]

LINDA_IDLE = [
    "     KKKKKK     ",
    "    KPPPPPPK    ",
    "   KKHHHHHHKK   ",
    "   KPKHKHHKPK   ",
    "     KHHHHK     ",
    "    KPPPPPPK    ",
    "   KPPPPPPPPK   ",
    "   KPKPPPPKPK   ",
    "   KHKPPPPKHK   ",
    "     KPPPPK     ",
    "    KPPPPPPK    ",
    "    KPPKKPPK    ",
    "    KPPKKPPK    ",
    "    KPP  PPK    ",
    "   KKHK  KHKK   ",
    "   KKKK  KKKK   ",
]

LINDA_WALK = [
    "     KKKKKK     ",
    "    KPPPPPPK    ",
    "   KKHHHHHHKK   ",
    "   KPKHKHHKPK   ",
    "     KHHHHK     ",
    "    KPPPPPPK    ",
    "   KPPPPPPPPK   ",
    "   KHKPPPPKHK   ",
    "     KPPPPK     ",
    "    KPPPPPPK    ",
    "   KPPK  KPPK   ",
    "  KPPK    KPPK  ",
    "  KHK      KHK  ",
    "  KKK      KKK  ",
    "                ",
    "                ",
]

LINDA_WHIP = [
    "     KKKKKK     ",
    "    KPPPPPPK    ",
    "   KKHHHHHHKK   ",
    "   KPKHKHHKPK   ",
    "     KHHHHK     ",
    "    KPPPPPPK    ",
    "   KPPPPPPPPK   ",
    "   KHKPPPPKKKKKK",
    "     KPPPPKHHHHK",
    "    KPPPPPPK    ",
    "    KPPKKPPK    ",
    "   KPPK  KPPK   ",
    "   KHK    KHK   ",
    "   KKK    KKK   ",
    "                ",
    "                ",
]

LINDA_HURT = [
    "   KKKKKK       ",
    "  KPPPPPPK      ",
    " KKHHHHHHKK     ",
    " KPKHKHHKPK     ",
    "   KHHHHK       ",
    "  KPPPPPPK      ",
    " KPPPPPPPPK     ",
    " KHKPPPPKHK     ",
    "   KPPPPK       ",
    "  KPPKKPPK      ",
    " KPPK  KPPK     ",
    " KHK    KHK     ",
    " KKK    KKK     ",
    "                ",
    "                ",
    "                ",
]

ABOBO_IDLE = [
    "    KKKKKKKK    ",
    "   KOOOOOOOOK   ",
    "   KKHHHHHHKK   ",
    "   KKHKHHKHKK   ",
    "   KKHHHHHHKK   ",
    "  KKKKKKKKKKKK  ",
    " KOOOOOOOOOOOOK ",
    " KOKOOOOOOOOKOK ",
    " KHKOOOOOOOOKHK ",
    "  KOOOOOOOOOOK  ",
    "  KOOOOOOOOOOK  ",
    "  KOOOKKKKOOOK  ",
    "  KOOOK  KOOOK  ",
    "  KOOOK  KOOOK  ",
    " KKHHKK  KKHHKK ",
    " KKKKKK  KKKKKK ",
]

ABOBO_WALK = [
    "    KKKKKKKK    ",
    "   KOOOOOOOOK   ",
    "   KKHHHHHHKK   ",
    "   KKHKHHKHKK   ",
    "   KKHHHHHHKK   ",
    "  KKKKKKKKKKKK  ",
    " KOOOOOOOOOOOOK ",
    " KHKOOOOOOOOKHK ",
    "  KOOOOOOOOOOK  ",
    "  KOOOKKKKOOOK  ",
    " KOOOK    KOOOK ",
    "KOOOK      KOOOK",
    "KHHK        KHHK",
    "KKKK        KKKK",
    "                ",
    "                ",
]

ABOBO_CHARGE = [
    "                ",
    "    KKKKKKKK    ",
    "   KOOOOOOOOK   ",
    "   KKHHHHHHKK   ",
    "   KKHKHHKHKK   ",
    "  KKKKKKKKKKKK  ",
    " KOOOOOOOOOOOOKK",
    " KOKOOOOOOOOKHHK",
    " KHKOOOOOOOOOKKK",
    "  KOOOOOOOOOOK  ",
    "  KOOOKKKKOOOK  ",
    " KOOOK    KOOOK ",
    " KHHK      KHHK ",
    " KKKK      KKKK ",
    "                ",
    "                ",
]

ABOBO_HURT = [
    "  KKKKKKKK      ",
    " KOOOOOOOOK     ",
    " KKHHHHHHKK     ",
    " KKHKHHKHKK     ",
    " KKKKKKKKKK     ",
    "KOOOOOOOOOOK    ",
    "KHKOOOOOOKHK    ",
    " KOOOOOOOOK     ",
    " KOOOKKOOOK     ",
    "KOOOK  KOOOK    ",
    "KHHK    KHHK    ",
    "KKKK    KKKK    ",
    "                ",
    "                ",
    "                ",
    "                ",
]

WEAPON_BAT = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "           KKKK ",
    "         KKYYYK ",
    "       KKYYYYK  ",
    "     KKYYYYKK   ",
    "   KKYYYKKK     ",
    "  KYYKKK        ",
    "  KKK           ",
    "                ",
    "                ",
    "                ",
    "                ",
]

WEAPON_KNIFE = [
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "   KKK  KKKKKK  ",
    "  KYYKKKKHHHHHK ",
    "   KKK  KKKKKK  ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

FX_HIT = [
    "       KK       ",
    "   K  KHHK  K   ",
    "  KHK KHHK KHK  ",
    "   KHKRRRRKHK   ",
    "    KRHHHHK     ",
    "  KKRHHHHHHRKK  ",
    " KHHHHRRRRHHHHK ",
    "  KKRHHHHHHRKK  ",
    "    KRHHHHK     ",
    "   KHKRRRRKHK   ",
    "  KHK KHHK KHK  ",
    "   K  KHHK  K   ",
    "       KK       ",
    "                ",
    "                ",
    "                ",
]

ITEM_APPLE = [
    "        KK      ",
    "       KHHK     ",
    "     KKKKKK     ",
    "    KRRRRRRK    ",
    "   KRRHHRRRRK   ",
    "  KRRHHRRRRRRK  ",
    "  KRRRRRRRRRRK  ",
    "  KRRRRRRRRRRK  ",
    "  KRRRRRRRRRRK  ",
    "   KRRRRRRRRK   ",
    "    KRRRRRRK    ",
    "     KKRRKK     ",
    "       KK       ",
    "                ",
    "                ",
    "                ",
]

SPRITES = {
    'player_idle': PLAYER_IDLE,
    'player_walk': PLAYER_WALK,
    'player_punch': PLAYER_PUNCH,
    'player_kick': PLAYER_KICK,
    'player_uppercut': PLAYER_UPPERCUT,
    'player_hurt': PLAYER_HURT,
    'player_jump': PLAYER_JUMP,
    'williams_idle': WILLIAMS_IDLE,
    'williams_walk': WILLIAMS_WALK,
    'williams_punch': WILLIAMS_PUNCH,
    'williams_hurt': WILLIAMS_HURT,
    'linda_idle': LINDA_IDLE,
    'linda_walk': LINDA_WALK,
    'linda_whip': LINDA_WHIP,
    'linda_hurt': LINDA_HURT,
    'abobo_idle': ABOBO_IDLE,
    'abobo_walk': ABOBO_WALK,
    'abobo_charge': ABOBO_CHARGE,
    'abobo_hurt': ABOBO_HURT,
    'weapon_bat': WEAPON_BAT,
    'weapon_knife': WEAPON_KNIFE,
    'fx_hit': FX_HIT,
    'item_apple': ITEM_APPLE,
}

# ---------------------------------------------------------------------------
# 16x16 Background Tiles (max 3 opaque colors per 8x8 quadrant on GB/NGPC)
# ---------------------------------------------------------------------------

TILE_SKY = [
    "BBBBBBBBBBBBBBBB",
    "BBHBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBHBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBHBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBHBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBHBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
]

TILE_ROOF = [
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "BBBBBBBBBBBBBBBB",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRRRRRRRRRR",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRRRRRRRRRR",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
    "RRRKRRRRRRRKRRRR",
    "RRRKRRRRRRRKRRRR",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
]

TILE_BRICK = [
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "RRRRRRRKRRRRRRRK",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
    "RRRKRRRRRRRKRRRR",
    "RRRKRRRRRRRKRRRR",
    "RRRKRRRRRRRKRRRR",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "RRRRRRRKRRRRRRRK",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
    "RRRKRRRRRRRKRRRR",
    "RRRKRRRRRRRKRRRR",
    "RRRKRRRRRRRKRRRR",
]

TILE_WINDOW = [
    "KKKKKKKKKKKKKKKK",
    "KYYYYYYYYYYYYYYK",
    "KYHHHHHHHHHHHHYK",
    "KYHHHHHHHHHHHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHKKKKKKKKHHYK",
    "KYHHHHHHHHHHHHYK",
    "KYHHHHHHHHHHHHYK",
    "KYYYYYYYYYYYYYYK",
    "KKKKKKKKKKKKKKKK",
]

TILE_NEON = [
    "KKKKKKKKKKKKKKKK",
    "KRRRRRRRRRRRRRRK",
    "KRHHHHHHHHHHHHRK",
    "KRHKKKHHKKHKKHRK",
    "KRHKHHHHKKHKHHRK",
    "KRHKKKHHKKHKHHRK",
    "KRHHHHHHHHHHHHRK",
    "KRRRRRRRRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
    "KRRRRRRRRRRRRRRK",
    "KRHHHHHHHHHHHHRK",
    "KRHHKKKKKKKKHHRK",
    "KRHHKKKKKKKKHHRK",
    "KRHHHHHHHHHHHHRK",
    "KRRRRRRRRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
]

TILE_SHUTTER = [
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KSSSSSSSSSSSSSSK",
    "KDDDDDDDDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
]

TILE_FIRE_ESC = [
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKRRRRRRRRK",
    "KLLLLLLKRRRRRRRK",
    "KLKLKLKLKKKKKKKK",
    "KLLLLLLKRRRKRRRR",
    "KKKKKKKRRRRKRRRR",
    "RRRRRRRKRRRRRRRK",
    "KKKKKKKKKKKKKKKK",
    "RRRRRRRKRRRRRRRK",
    "RRRRKKKRRRRRRRRK",
    "RRRRKLLKRRRRRRRK",
    "KKKKKLLKKKKKKKKK",
    "RRRKLLKRRRRKRRRR",
    "RRRKLLKRRRRKRRRR",
    "KKKKKKKKKKKKKKKK",
]

TILE_CURB = [
    "KKKKKKKKKKKKKKKK",
    "LLLLLLLLLLLLLLLL",
    "HHHHHHHHHHHHHHHH",
    "LLLLLLLLLLLLLLLL",
    "LLLLLLLLLLLLLLLL",
    "LLLLLLLLLLLLLLLL",
    "LLLLLLLLLLLLLLLL",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "LLLLLLLLLLLLLLLL",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]

TILE_ASPHALT = [
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDLDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDLDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDLDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDLDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
]

TILE_LANE = [
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDYYYYYYYYYYYYDD",
    "DDYYYYYYYYYYYYDD",
    "DDYYYYYYYYYYYYDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDLDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
]

TILES = [
    TILE_SKY,
    TILE_ROOF,
    TILE_BRICK,
    TILE_WINDOW,
    TILE_NEON,
    TILE_SHUTTER,
    TILE_FIRE_ESC,
    TILE_CURB,
    TILE_ASPHALT,
    TILE_LANE,
]


def build_alley_map(platform: str) -> list[int]:
    """40x15 Tiled map (640x240) tailored to each platform's camera viewport."""
    w, h = 40, 15
    data = []
    # GB/GBC/GG and NGPC keep their original hand-tuned visible row bands;
    # the 256-wide cameras use a shared facade generator matched to CAM_Y.
    if platform in ('gb', 'gbc', 'gg'):
        mode = 'gb'
    elif platform == 'ngpc':
        mode = 'ngpc'
    elif platform in ('sms', 'sg1000', 'coleco', 'msx'):
        mode = 'top3'
    else:
        mode = 'full'
    for y in range(h):
        for x in range(w):
            # GIDs: 1=Sky, 2=Roof, 3=Brick, 4=Window, 5=Neon,
            #       6=Shutter, 7=FireEsc, 8=Curb, 9=Asphalt, 10=Lane
            if y == 10:
                gid = 8  # Sidewalk curb
            elif y >= 11:
                gid = 10 if (y == 13 and (x % 3 != 0)) else 9
            elif mode == 'gb':
                # GB/GBC/GG camera shows rows 6..14 (MACO_CAM_Y = 96)
                if y < 6:
                    gid = 1
                elif y == 6:
                    gid = 1 if (x % 9 in (0, 8)) else 2
                elif y == 7:
                    if x % 10 in (2, 3):
                        gid = 5  # Neon sign
                    elif x % 7 == 4:
                        gid = 7  # Fire escape
                    else:
                        gid = 3
                elif y in (8, 9):
                    if x % 7 == 2:
                        gid = 6  # Shutter door
                    elif y == 8 and (x % 5 in (1, 3)):
                        gid = 4  # Lit window
                    else:
                        gid = 3
                else:
                    gid = 3
            elif mode == 'ngpc':
                # NGPC camera shows rows 5..14 (MACO_CAM_Y = 88)
                if y < 5:
                    gid = 1
                elif y == 5:
                    gid = 1 if (x % 8 in (0, 7)) else 2
                elif y == 6:
                    if x % 10 in (2, 3):
                        gid = 5  # Neon sign
                    elif x % 6 == 4:
                        gid = 7  # Fire escape
                    else:
                        gid = 3
                elif y in (7, 8, 9):
                    if y >= 8 and x % 7 == 2:
                        gid = 6  # Shutter door
                    elif y == 7 and (x % 5 in (1, 3)):
                        gid = 4  # Lit window
                    else:
                        gid = 3
                else:
                    gid = 3
            elif mode == 'top3':
                # SMS/TMS9918 (MACO_CAM_Y = 48): rows 3..14 are the visible
                # playfield window (TMS additionally masks its top HUD band).
                if y < 3:
                    gid = 1
                elif y == 3:
                    gid = 1 if (x % 9 in (0, 8)) else 2
                else:
                    dy = y - 3
                    if dy == 1 and x % 10 in (2, 3):
                        gid = 5  # Neon sign
                    elif x % 7 == 4:
                        gid = 7  # Fire escape
                    elif dy >= 2 and x % 7 == 2:
                        gid = 6  # Shutter door
                    elif x % 5 in (1, 3):
                        gid = 4  # Lit window
                    else:
                        gid = 3
            else:
                # SNES/Desktop/PCE/NES show the full 40x15 (rows 0..14).
                if y < 3:
                    gid = 1  # Starry night sky
                elif y == 3:
                    gid = 1 if (x % 9 in (0, 8)) else 2  # Rooftops
                elif y in (4, 5):
                    if y == 5 and (x % 10 in (2, 3)):
                        gid = 5  # Neon sign
                    elif x % 6 == 4:
                        gid = 7  # Fire escape
                    elif y == 5 and (x % 5 == 1):
                        gid = 4  # Upper window
                    else:
                        gid = 3
                elif y in (6, 7):
                    if x % 5 in (1, 3):
                        gid = 4  # Lit window
                    elif x % 6 == 4:
                        gid = 7  # Fire escape
                    else:
                        gid = 3
                elif y in (8, 9):
                    gid = 6 if (x % 7 == 2) else 3  # Shutter / Brick
                else:
                    gid = 3
            data.append(gid)
    return data

def main() -> None:
    assets_dir = HERE / 'assets'
    maps_dir = HERE / 'assets' / 'maps'
    config_dir = HERE / 'config'

    # Shared source directories: GB keeps monochrome art, NGPC its palette,
    # 8bit serves GBC/GG/NES/SMS/PCE, tms serves SG-1000/Coleco/MSX.  Each
    # converter quantizes the shared art to the real hardware palette/limits.
    asset_sets = [
        ('gb', GB_SPRITE, GB_TILE),
        ('ngpc', NGPC_SPRITE, NGPC_TILE),
        ('8bit', COLOR_SPRITE, COLOR_TILE),
        ('tms', TMS_SPRITE, TMS_TILE),
        ('snes', SNES_SPRITE, SNES_TILE),
        ('desktop', DESKTOP_SPRITE, DESKTOP_TILE),
    ]
    for plat, spr_pal, tile_pal in asset_sets:
        pdir = assets_dir / plat
        for name, rows in SPRITES.items():
            if plat == 'snes':
                # The SNES native sprite packer converts 24-bit BMP frames
                # (the generic sprite sheet path); keep PNG tiles/maps only.
                stale_png = pdir / f'{name}.png'
                if stale_png.exists():
                    stale_png.unlink()
                sprite_bmp(pdir / f'{name}.bmp', rows, spr_pal)
            else:
                sprite_png(pdir / f'{name}.png', rows, spr_pal)
        tile_sheet(pdir / 'tiles.png', TILES, tile_pal)

    map_asset_dir = {
        'gb': 'gb', 'ngpc': 'ngpc', 'snes': 'snes',
        'gbc': '8bit', 'gg': '8bit', 'nes': '8bit', 'sms': '8bit', 'pce': '8bit',
        'sg1000': 'tms', 'coleco': 'tms', 'msx': 'tms',
    }
    for plat, asset_dir in map_asset_dir.items():
        tsj_name = f'tiles_{plat}.tsj'
        tileset_json(
            maps_dir / tsj_name,
            f'crimson_alley_{plat}',
            f'../{asset_dir}/tiles.png',
            len(TILES),
            solid_ids=(),
        )
        tiled_map(
            maps_dir / f'level_1_{plat}.json',
            build_alley_map(plat),
            tsj_name,
        )

    # Desktop script map (map_create + map_set)
    desktop_lines = [
        '// Auto-generated by make_assets.py for Desktop P-code builds.',
    ] + script_map_calls(build_alley_map('desktop'), (), 'build_alley_map')
    (config_dir / 'script_maps.maco').write_text(
        '\n'.join(desktop_lines) + '\n', encoding='ascii'
    )

    # .m8t audio assets (shared across GB, NGPC, SNES)
    sfx_hit = tones(assets_dir / 'sfx_hit.m8t', [
        (220, 2), (140, 2), (90, 3),
    ], 'Crimson Alley punch/hit SFX')

    sfx_kick = tones(assets_dir / 'sfx_kick.m8t', [
        (330, 2), (180, 2), (110, 3),
    ], 'Crimson Alley kick SFX')

    sfx_ko = tones(assets_dir / 'sfx_ko.m8t', [
        (392, 3), (294, 3), (220, 4), (147, 6),
    ], 'Crimson Alley enemy KO SFX')

    sfx_pickup = tones(assets_dir / 'sfx_pickup.m8t', [
        (523, 2), (659, 2), (784, 4),
    ], 'Crimson Alley weapon pickup SFX')

    sfx_go = tones(assets_dir / 'sfx_go.m8t', [
        (523, 3), (659, 3), (784, 3), (1046, 6),
    ], 'Crimson Alley wave clear GO SFX')

    # Driving 80s beat 'em up alley theme
    music_alley = tones(assets_dir / 'music_alley.m8t', [
        (110, 8), (110, 8), (131, 8), (147, 8),
        (165, 8), (147, 8), (131, 8), (98, 8),
        (110, 8), (220, 8), (196, 8), (165, 8),
        (147, 8), (165, 8), (196, 8), (131, 8),
        (110, 8), (110, 8), (131, 8), (147, 8),
        (165, 8), (196, 8), (220, 8), (262, 8),
        (247, 8), (220, 8), (196, 8), (165, 8),
        (147, 8), (131, 8), (110, 16),
    ], 'Crimson Alley main theme')

    # Desktop PCM WAV audio rendered from the .m8t scores
    for m8t_name in ('sfx_hit', 'sfx_kick', 'sfx_ko', 'sfx_pickup', 'sfx_go', 'music_alley'):
        render_wav(assets_dir / f'{m8t_name}.m8t', assets_dir / 'desktop' / f'{m8t_name}.wav')

    print('Generated Crimson Alley assets for gb, ngpc, 8bit, tms, snes and desktop.')


if __name__ == '__main__':
    main()
