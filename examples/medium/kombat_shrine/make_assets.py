"""Generate original 16x16 pixel art, Tiled shrine maps, and .m8t audio for Kombat Shrine.

Run:
    python examples/medium/kombat_shrine/make_assets.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'common'))

from asset_utils import bmp, png, script_map_calls, tile_sheet, tileset_json, tiled_map, tones


# ---------------------------------------------------------------------------
# Palettes (strictly <= 3 opaque colors + transparent per sprite on GB/NGPC)
# ---------------------------------------------------------------------------

GB_SPRITE = {
    ' ': None,
    'K': (0, 0, 0, 255),
    'D': (85, 85, 85, 255),
    'L': (170, 170, 170, 255),
    'H': (255, 255, 255, 255),
    'B': (85, 85, 85, 255),
    'R': (85, 85, 85, 255),
    'Y': (170, 170, 170, 255),
    'C': (170, 170, 170, 255),
    'G': (85, 85, 85, 255),
}

NGPC_SPRITE = {
    ' ': None,
    'K': (16, 16, 24, 255),
    'H': (248, 240, 224, 255),
    'D': (16, 16, 24, 255),
    'L': (248, 240, 224, 255),
    'R': (216, 48, 56, 255),    # Kaze crimson headband & sash
    'Y': (240, 192, 48, 255),   # Viper gold ninja vest & spear
    'C': (64, 184, 248, 255),   # Frost glacial cyan armor & ice
    'G': (72, 168, 80, 255),    # Gorgon armored green scales
    'B': (48, 120, 232, 255),
}

SNES_SPRITE = {
    ' ': None,
    'K': (16, 16, 24, 255),
    'H': (248, 240, 216, 255),
    'D': (64, 64, 80, 255),
    'L': (200, 204, 216, 255),
    'R': (224, 48, 56, 255),
    'Y': (244, 200, 56, 255),
    'C': (72, 192, 248, 255),
    'G': (72, 176, 80, 255),
    'B': (48, 120, 232, 255),
}

GB_TILE = {
    'K': (0, 0, 0),
    'D': (85, 85, 85),
    'L': (170, 170, 170),
    'H': (255, 255, 255),
    'R': (85, 85, 85),
    'Y': (255, 255, 255),
}

NGPC_TILE = {
    'K': (16, 16, 24),
    'D': (136, 40, 48),
    'L': (136, 128, 152),
    'H': (240, 232, 216),
    'R': (136, 40, 48),
    'Y': (240, 232, 216),
}

SNES_TILE = {
    'K': (16, 16, 28),
    'D': (56, 48, 72),
    'L': (144, 136, 160),
    'H': (240, 232, 216),
    'R': (176, 40, 48),
    'Y': (248, 200, 64),
}


def sprite_png(path: Path, rows: list[str], colors: dict) -> None:
    assert len(rows) == 16, f'{path}: expected 16 rows, got {len(rows)}'
    grid = []
    for r in rows:
        assert len(r) == 16, f'{path}: expected 16 cols, got {len(r)}'
        grid.append([colors.get(ch) for ch in r])
    png(path, grid)


def make_fighter_sprites(accent: str) -> dict[str, list[str]]:
    a = accent
    idle = [
        f"     KKKKKK     ",
        f"    K{a}{a}{a}{a}{a}{a}K    ",
        f"    KKHHHHKK    ",
        f"    KKHKHHKK    ",
        f"     KHHHHK     ",
        f"    K{a}{a}{a}{a}{a}{a}K    ",
        f"   K{a}K{a}{a}{a}{a}K{a}K   ",
        f"   KHK{a}{a}{a}{a}KHK   ",
        f"    KK{a}{a}{a}{a}KK    ",
        f"     K{a}{a}{a}{a}K     ",
        f"    KKK  KKK    ",
        f"    K{a}K  K{a}K    ",
        f"    K{a}K  K{a}K    ",
        f"    KKK  KKK    ",
        f"   KHHK  KHHK   ",
        f"   KKKK  KKKK   ",
    ]
    walk = [
        f"     KKKKKK     ",
        f"    K{a}{a}{a}{a}{a}{a}K    ",
        f"    KKHHHHKK    ",
        f"    KKHKHHKK    ",
        f"     KHHHHK     ",
        f"    K{a}{a}{a}{a}{a}{a}K    ",
        f"   K{a}{a}{a}{a}{a}{a}{a}{a}K   ",
        f"   KHK{a}{a}{a}KHK    ",
        f"    KK{a}{a}{a}{a}KK    ",
        f"     K{a}{a}{a}{a}K     ",
        f"    KKK  KKK    ",
        f"   K{a}K    K{a}K   ",
        f"   K{a}K    K{a}K   ",
        f"   KKK    KKK   ",
        f"  KHHK    KHHK  ",
        f"  KKKK    KKKK  ",
    ]
    atk = [
        f"    KKKKKK      ",
        f"   K{a}{a}{a}{a}{a}{a}K     ",
        f"   KKHHHHKK     ",
        f"   KKHKHHKK     ",
        f"    KHHHHK      ",
        f"   K{a}{a}{a}{a}{a}{a}KKKK  ",
        f"   K{a}{a}{a}{a}{a}{a}HHHHK ",
        f"   K{a}{a}{a}{a}{a}{a}KKKK  ",
        f"    KK{a}{a}{a}{a}KK    ",
        f"    K{a}{a}{a}{a}{a}K     ",
        f"   KKK  KKK     ",
        f"   K{a}K   K{a}K    ",
        f"   K{a}K   K{a}K    ",
        f"   KKK   KKK    ",
        f"  KHHK   KHHK   ",
        f"  KKKK   KKKK   ",
    ]
    hurt = [
        f"      KKKKKK    ",
        f"     K{a}{a}{a}{a}{a}{a}K   ",
        f"     KKHHHHKK   ",
        f"     KKHHHHKK   ",
        f"      KHHHHK    ",
        f"    KK{a}{a}{a}{a}{a}{a}K   ",
        f"   KHK{a}{a}{a}{a}KK    ",
        f"   KKK{a}{a}{a}{a}K     ",
        f"     K{a}{a}{a}{a}K     ",
        f"     K{a}{a}{a}{a}K     ",
        f"    KKK  KKK    ",
        f"    K{a}K  K{a}K    ",
        f"    K{a}K  K{a}K    ",
        f"    KKK  KKK    ",
        f"   KHHK  KHHK   ",
        f"   KKKK  KKKK   ",
    ]
    return {'idle': idle, 'walk': walk, 'atk': atk, 'hurt': hurt}


PROJ_FIRE = [
    "                ",
    "                ",
    "      KKKK      ",
    "    KKRRRRKK    ",
    "   KRRHHHHHRK   ",
    "  KRRHHHHHHHRK  ",
    "  KRHHHHHHHHHK  ",
    "  KRHHHHHHHHHK  ",
    "  KRRHHHHHHHRK  ",
    "   KRRHHHHHRK   ",
    "    KKRRRRKK    ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
]

PROJ_SPEAR = [
    "                ",
    "                ",
    "                ",
    "         KKK    ",
    "        KYYHK   ",
    " KKKKKKKKYYYHK  ",
    " KYYYYYYYYYYHHK ",
    " KYYYYYYYYYYHHK ",
    " KKKKKKKKYYYHK  ",
    "        KYYHK   ",
    "         KKK    ",
    "                ",
    "                ",
    "                ",
    "                ",
    "                ",
]

PROJ_ICE = [
    "                ",
    "                ",
    "      KKKK      ",
    "    KKCCCCKK    ",
    "   KCCHHHHCCK   ",
    "  KCCHHHHHHCCK  ",
    "  KCHHHHHHHHCK  ",
    "  KCHHHHHHHHCK  ",
    "  KCCHHHHHHCCK  ",
    "   KCCHHHHCCK   ",
    "    KKCCCCKK    ",
    "      KKKK      ",
    "                ",
    "                ",
    "                ",
    "                ",
]

FX_SPARK = [
    "  K          K  ",
    "   K   KK   K   ",
    "    K KHHK K    ",
    "     KHHHHK     ",
    "  KK KHHHHK KK  ",
    " KHHKHHHHHHKHHK ",
    "  KKKKKKKKKKKK  ",
    "   KHHHHHHHHK   ",
    "   KHHHHHHHHK   ",
    "  KKKKKKKKKKKK  ",
    " KHHKHHHHHHKHHK ",
    "  KK KHHHHK KK  ",
    "     KHHHHK     ",
    "    K KHHK K    ",
    "   K   KK   K   ",
    "  K          K  ",
]

SPRITES: dict[str, list[str]] = {
    'proj_fire': PROJ_FIRE,
    'proj_spear': PROJ_SPEAR,
    'proj_ice': PROJ_ICE,
    'fx_spark': FX_SPARK,
}
for fname, faccent in [('kaze', 'R'), ('viper', 'Y'), ('frost', 'C'), ('gorgon', 'G')]:
    for anim, rows in make_fighter_sprites(faccent).items():
        SPRITES[f'{fname}_{anim}'] = rows


# ---------------------------------------------------------------------------
# 16x16 Shrine Arena Tiles
# ---------------------------------------------------------------------------

TILE_SKY = [
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKHKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKHKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKHKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]

TILE_PILLAR = [
    "KDDDDDDDDDDDDDDK",
    "KLLLLLLLLLLLLLLK",
    "KDDKKKKKKKKKKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKDRRRRRRDKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKDRRRRRRDKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKDDDDDDDDKDDK",
    "KDDKKKKKKKKKKDDK",
    "KLLLLLLLLLLLLLLK",
    "KDDDDDDDDDDDDDDK",
    "KDDDDDDDDDDDDDDK",
    "KKKKKKKKKKKKKKKK",
]

TILE_BRAZIER = [
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKYYKKKKKKK",
    "KKKKKKYHHYKKKKKK",
    "KKKKKYYHHYYKKKKK",
    "KKKKKRRRRRRKKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKDDDDDDDDKKKK",
    "KKKKDDDDDDDDKKKK",
    "KKKKKDDDDDDKKKKK",
    "KKKKKKDDDDKKKKKK",
    "KKKKKKDDDDKKKKKK",
    "KKKKKKDDDDKKKKKK",
    "KKKKKDDDDDDKKKKK",
    "KKKKDDDDDDDDKKKK",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]

TILE_FLOOR_TOP = [
    "HHHHHHHHHHHHHHHH",
    "HHHHHHHHHHHHHHHH",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "KKKKKKKDDKKKKKKK",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "KKKKKKKDDKKKKKKK",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]

TILE_FLOOR_BASE = [
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDLDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDLDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDLDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDLDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "DDDDDDDDDDDDDDDD",
    "KKKKKKKKKKKKKKKK",
    "KKKKKKKKKKKKKKKK",
]

TILES = [TILE_SKY, TILE_PILLAR, TILE_BRAZIER, TILE_FLOOR_TOP, TILE_FLOOR_BASE]


def build_shrine_map(w: int, h: int, floor_row: int) -> list[int]:
    data = []
    for y in range(h):
        for x in range(w):
            if y < 2:
                gid = 1  # Sky / HUD margin
            elif y < floor_row:
                if x in (1, w - 2) or (w >= 16 and x in (4, w - 5)):
                    gid = 2  # Shrine Pillar
                elif y == floor_row - 1 and x in (2, w - 3):
                    gid = 3  # Torch Brazier
                else:
                    gid = 1  # Night Sky
            elif y == floor_row:
                gid = 4  # Stone Arena Floor Top
            else:
                gid = 5  # Arena Foundation
            data.append(gid)
    return data


def main() -> None:
    assets_dir = HERE / 'assets'
    maps_dir = HERE / 'assets' / 'maps'

    # The SNES exporter consumes 24-bit BMP sprites with magenta transparency.
    snes_bmp_palette = {key: value[:3] for key, value in SNES_SPRITE.items() if key != ' '}

    configs = [
        ('gb', GB_SPRITE, GB_TILE, 40, 15, 13),
        ('ngpc', NGPC_SPRITE, NGPC_TILE, 40, 15, 13),
        ('snes', SNES_SPRITE, SNES_TILE, 40, 15, 12),
    ]

    for plat, spr_pal, tile_pal, mw, mh, floor_row in configs:
        pdir = assets_dir / plat
        for name, rows in SPRITES.items():
            sprite_png(pdir / f'{name}.png', rows, spr_pal)
            if plat == 'snes':
                bmp(pdir / f'{name}.bmp', rows, snes_bmp_palette)
        tile_sheet(pdir / 'tiles.png', TILES, tile_pal)

        tsj_name = f'tiles_{plat}.tsj'
        tileset_json(
            maps_dir / tsj_name,
            f'kombat_shrine_{plat}',
            f'../{plat}/tiles.png',
            len(TILES),
            solid_ids=(),
        )
        tiled_map(
            maps_dir / f'shrine_{plat}.json',
            build_shrine_map(mw, mh, floor_row),
            tsj_name,
            width=mw,
            height=mh,
        )

    # Desktop mirror of the SNES Tiled shrine map (desktop P-code builds use
    # scripted tilemaps and the desktop HAL does not load Tiled JSON).
    desktop_lines = [
        '// Auto-generated by make_assets.py for Desktop P-code builds.',
        '// Mirrors assets/maps/shrine_snes.json so Desktop shares the console background.',
    ] + script_map_calls(build_shrine_map(40, 15, 12), (), 'build_shrine_map')
    (HERE / 'config' / 'script_maps.maco').write_text(
        '\n'.join(desktop_lines) + '\n', encoding='ascii'
    )

    # .m8t audio assets (shared across GB, NGPC, SNES)
    tones(assets_dir / 'sfx_punch.m8t', [(220, 2), (130, 2)], 'Kombat Shrine punch')
    tones(assets_dir / 'sfx_kick.m8t', [(300, 2), (150, 3)], 'Kombat Shrine kick')
    tones(assets_dir / 'sfx_uppercut.m8t', [(180, 2), (320, 2), (480, 3)], 'Kombat Shrine uppercut')
    tones(assets_dir / 'sfx_special.m8t', [(440, 2), (587, 2), (784, 3)], 'Kombat Shrine special')
    tones(assets_dir / 'sfx_freeze.m8t', [(880, 2), (660, 2), (990, 3)], 'Kombat Shrine freeze')
    tones(assets_dir / 'sfx_ko.m8t', [(392, 3), (294, 3), (220, 4), (147, 6)], 'Kombat Shrine KO')
    tones(assets_dir / 'sfx_fight.m8t', [(523, 2), (659, 2), (784, 4)], 'Kombat Shrine FIGHT')
    tones(assets_dir / 'music_shrine.m8t', [
        (110, 8), (131, 8), (147, 8), (131, 8),
        (165, 8), (147, 8), (131, 8), (98, 8),
        (110, 8), (220, 8), (196, 8), (165, 8),
        (147, 8), (165, 8), (131, 8), (110, 8),
    ], 'Kombat Shrine main theme')

    print('Generated Kombat Shrine assets for gb, ngpc, snes.')


if __name__ == '__main__':
    main()
