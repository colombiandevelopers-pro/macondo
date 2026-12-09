# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate color/DMG artwork, Tiled maps and tones for platform8bitcolor.

Color artwork fits the GBC, Master System, Game Gear, PC Engine and SNES
palettes. Separate grayscale artwork preserves four clear tones on original GB.
"""
import json
import struct
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'

MAGENTA = (255, 0, 255)
SPRITE_COLORS = {
    ' ': MAGENTA,
    'R': (224, 40, 40), 'S': (248, 184, 136), 'B': (24, 40, 128),      # hero
    'P': (144, 48, 192), 'W': (255, 255, 255), 'K': (16, 16, 16),      # enemy
    'Y': (248, 216, 32), 'O': (216, 120, 0),                            # coin
}
TILE_COLORS = {
    '.': None,                                   # transparent: sky backdrop
    'G': (96, 224, 64), 'g': (32, 136, 40),      # grass
    'D': (176, 104, 48), 'd': (112, 64, 32),     # dirt
    'r': (200, 72, 40), 'l': (248, 168, 104),    # brick
    'W': (255, 255, 255), 'w': (196, 220, 244),  # parallax clouds
    'K': (16, 16, 16),
}

# Explicit four-tone artwork for original Game Boy (white, light gray, dark
# gray, black). Color assets remain unchanged for GBC and other ports.
MONO_SPRITE_COLORS = {
    ' ': MAGENTA, 'R': (85, 85, 85), 'S': (170, 170, 170), 'B': (85, 85, 85),
    'P': (170, 170, 170), 'W': (255, 255, 255), 'K': (0, 0, 0),
    'Y': (255, 255, 255), 'O': (85, 85, 85),
}
MONO_TILE_COLORS = {
    '.': None, 'G': (170, 170, 170), 'g': (85, 85, 85),
    'D': (170, 170, 170), 'd': (85, 85, 85),
    'r': (85, 85, 85), 'l': (255, 255, 255),
    'W': (255, 255, 255), 'w': (170, 170, 170), 'K': (0, 0, 0),
}

# Penguin: black silhouette, white belly, orange beak/feet. Exactly three
# opaque colours so the original 16x16 art also fits a GBC sprite palette.
HERO_TOP = [
    "                ",
    "      KKKK      ",
    "     KKKKKK     ",
    "    KKKKWKW     ",
    "    KKKKWKWW    ",
    "    KKKKWWOOO   ",
    "    KKKKWWOO    ",
    "   KKKWWWWK     ",
    "  KKKWWWWWKK    ",
    "  KKWWWWWWKKK   ",
    "  KKWWWWWWKKK   ",
    "   KWWWWWWKK    ",
]
HERO_LEGS = {
    'idle': ["   KKWWWWKK     ", "    KKKKKK      ", "   OOO  OOO     ", "  OOOO  OOOO    "],
    'walk1': ["   KKWWWWKK     ", "    KKKKKK      ", "  OOO    OO     ", " OOOO     OOO   "],
    'walk2': ["   KKWWWWKK     ", "    KKKKKK      ", "    OO  OOO     ", "     OOOOOO     "],
}
ENEMY_BODY = [
    "                ",
    "     PPPPPP     ",
    "   PPPPPPPPPP   ",
    "  PPPPPPPPPPPP  ",
    "  PPWWPPPPWWPP  ",
    " PPPWKWPPWKWPPP ",
    " PPPWKWPPWKWPPP ",
    " PPPPWPPPPWPPPP ",
    " PPPPPPPPPPPPPP ",
    " PPPPKKKKKKPPPP ",
    "  PPPPPPPPPPPP  ",
    "   PPPPPPPPPP   ",
]
ENEMY_FEET = {
    'walk1': ["    PPP  PPP    ", "   KKKK  KKKK   ", "  KKKKK  KKKKK  ", "                "],
    'walk2': ["   PPP    PPP   ", "  KKKK    KKKK  ", " KKKKK    KKKKK ", "                "],
}


def coin(half_width):
    rows = []
    for y in range(16):
        dy = (y - 7.5) / 6.5
        row = ''
        for x in range(16):
            dx = (x - 7.5) / max(half_width, 0.6)
            inside = dx * dx + dy * dy <= 1.0 and 1 <= y <= 14
            edge = inside and (dx * dx + dy * dy > 0.55 or y in (1, 14))
            if not inside:
                row += ' '
            elif edge:
                row += 'O'
            elif half_width > 2 and x == 6 and 4 <= y <= 7:
                row += 'W'
            else:
                row += 'Y'
        rows.append(row)
    return rows


SPRITES = {
    'hero_idle.bmp': HERO_TOP + HERO_LEGS['idle'],
    'hero_walk1.bmp': HERO_TOP + HERO_LEGS['walk1'],
    'hero_walk2.bmp': HERO_TOP + HERO_LEGS['walk2'],
    'blob_walk1.bmp': ENEMY_BODY + ENEMY_FEET['walk1'],
    'blob_walk2.bmp': ENEMY_BODY + ENEMY_FEET['walk2'],
    'gem0.bmp': coin(6.5), 'gem1.bmp': coin(4.5), 'gem2.bmp': coin(2.5), 'gem3.bmp': coin(1),
}

GRASS = [
    ".G...G..G...G..G", "GGG.GGGGGG.GGGGG", "GGGGGGGGGGGGGGGG", "GgGGGgGGGgGGGgGG",
    "gDgggDggDgggDggg", "DDDgDDDDDDgDDDDD", "DDDDDDDDDDDDDDDD", "DDDDDDDDDDDDDDDD",
    "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD",
    "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD",
]
DIRT = [
    "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD",
    "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD",
    "DDDDdDDDDDDDdDDD", "DDDDDDDDdDDDDDDD", "DDdDDDDDDDDDDDdD", "DDDDDDdDDDDdDDDD",
    "DDDDDDDDDDDDDDDD", "dDDDdDDDDDdDDDDD", "DDDDDDDDdDDDDDDD", "DDDdDDDDDDDDDdDD",
]
BRICK_A = "lrrrrrrdlrrrrrrd"
BRICK_B = "rrrdlrrrrrrdlrrr"
BRICK = ["llllllllllllllll", BRICK_A, BRICK_A, "dddddddddddddddd",
         "rrrdlrrrrrrdlrrr", BRICK_B, BRICK_B, "dddddddddddddddd",
         "llllllllllllllll", BRICK_A, BRICK_A, "dddddddddddddddd",
         "rrrdlrrrrrrdlrrr", BRICK_B, BRICK_B, "dddddddddddddddd"]
BUSH = [
    "................", "................", "................", "................",
    "......KKKK......", "....KKGGGGKK....", "...KGGGgGGGGK...", "..KGGgGGGGgGGK..",
    ".KGGGGGGgGGGGGK.", ".KGgGGGGGGGgGGK.", "KGGGGgGGGGGGGGGK", "KGgGGGGGgGGGgGGK",
    "KGGGGGGGGGGGGGGK", "KgGGgGGGGgGGGgGK", "KggggggggggggggK", "KKKKKKKKKKKKKKKK",
]
# Two cloud tiles. High-end ports draw the generated sky strip as a separate
# half-speed layer; 8/16-bit ports bake these same cells into their level map.
CLOUD_A = [
    "................", "................", "................", "................",
    "......WWWW......", "....WWWWWWWW....", "...WWWWWWWWWW...", "..WWWWWWWWWWWW..",
    ".WWWWWWWWWWWWWW.", ".WWWWWWWWWWWWWW.", "..WWWWWWWWWWWW..", "...wwwwwwwwww...",
    "....wwwwwwww....", "................", "................", "................",
]
CLOUD_B = [
    "................", "................", "................", "................",
    "................", ".....WWWWW......", "...WWWWWWWWW....", "..WWWWWWWWWWW...",
    ".WWWWWWWWWWWWW..", ".WWWWWWWWWWWWW..", "..wwwwwwwwwww...", "...wwwwwwwww....",
    "................", "................", "................", "................",
]
TILES = [GRASS, DIRT, BRICK, BUSH, CLOUD_A, CLOUD_B]


def write_bmp(path, rows, colors=SPRITE_COLORS):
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
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))


def tileset(path=ASSETS / 'tiles8.png', colors=TILE_COLORS):
    rows = []
    for y in range(16):
        row = []
        for tile in TILES:
            for ch in tile[y]:
                color = colors[ch]
                row.append((0, 0, 0, 0) if color is None else color + (255,))
        rows.append(row)
    write_png(path, rows)
    if path == ASSETS / 'tiles8.png':
        (HERE / 'tiles8.tsj').write_text(json.dumps({
            'type': 'tileset', 'name': 'tiles8', 'tilewidth': 16, 'tileheight': 16, 'columns': len(TILES),
            'tilecount': len(TILES), 'image': 'assets/tiles8.png',
            'imagewidth': 16 * len(TILES), 'imageheight': 16,
            'tiles': [{'id': i, 'properties': [{'name': 'solid', 'type': 'bool', 'value': i < 3}]}
                      for i in range(len(TILES))],
        }, indent=2) + '\n', encoding='ascii')


# Solid platforms match the engine's built-in platform levels (see
# src/hal/hal_raylib.c hal_platform_solid) so every target shares one layout.
LEVELS = [
    {'platforms': [(10, 5, 8), (10, 27, 31), (9, 15, 19)], 'bushes': [2, 11, 23, 35]},
    {'platforms': [(10, 4, 8), (10, 23, 26), (8, 13, 17), (9, 31, 35)], 'bushes': [1, 10, 20, 29, 38]},
]


# Cloud cells shared by both level variants. Column, row and cloud variant.
# Rows 0..8 are sky in both levels; rows 6..8 are inside the small GBC view.
CLOUD_CELLS = [
    (3, 1, 0), (12, 1, 1), (22, 1, 0), (32, 1, 1),
    (7, 2, 1), (17, 2, 0), (27, 2, 1), (37, 2, 0),
    (1, 4, 0), (20, 4, 1), (35, 4, 0),
    (5, 6, 1), (15, 6, 0), (25, 6, 1), (35, 6, 0),
    (2, 7, 0), (11, 7, 1), (21, 7, 0), (31, 7, 1),
    (8, 8, 1), (18, 8, 0), (28, 8, 1), (38, 8, 0),
]
# Three independent parallax bands. Higher layers are farther away and scroll
# slower (see the layer index passed to draw_background in main.maco).
SKY_FAR_CLOUDS = [(16, 8, 0), (96, 4, 1), (176, 10, 0), (256, 6, 1)]
SKY_MID_CLOUDS = [(8, 8, 0), (80, 24, 1), (152, 4, 0), (224, 32, 1), (288, 16, 1)]
SKY_NEAR_CLOUDS = [(4, 26, 1), (84, 18, 0), (164, 28, 1), (244, 20, 0)]
SKY_WIDTH, SKY_HEIGHT = 320, 56


def level(index, baked=False):
    spec = LEVELS[index]
    data = [0] * (40 * 15)
    for x in range(40):
        data[13 * 40 + x] = 1
        data[14 * 40 + x] = 2
    for row, first, last in spec['platforms']:
        for x in range(first, last + 1):
            data[row * 40 + x] = 3
    for x in spec['bushes']:
        data[12 * 40 + x] = 4
    if baked:
        # Hardware without a second scroll layer gets the parallax art baked
        # into its single tilemap so the composition still matches.
        for column, row, variant in CLOUD_CELLS:
            cell = row * 40 + column
            if data[cell] == 0:
                data[cell] = 5 + variant
    name = f'level{index + 1}{"_baked" if baked else ""}.json'
    path = HERE / name
    path.write_text(json.dumps({
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10', 'orientation': 'orthogonal',
        'renderorder': 'right-down', 'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False, 'tilesets': [{'firstgid': 1, 'source': 'tiles8.tsj'}],
        'layers': [{'type': 'tilelayer', 'name': 'Level', 'width': 40, 'height': 15, 'x': 0, 'y': 0,
                    'opacity': 1, 'visible': True, 'data': data}],
    }) + '\n', encoding='ascii')


def sky_strip():
    """Generate three depth bands used by scroll-capable targets.

    Far clouds are pale and small; the near band duplicates each source pixel
    so its clouds read as closer while the hardware scrolls them faster.
    """
    specs = (('sky_far.png', SKY_FAR_CLOUDS, (222, 236, 255), 1),
             ('sky.png', SKY_MID_CLOUDS, None, 1),
             ('sky_near.png', SKY_NEAR_CLOUDS, (255, 255, 255), 2))
    for name, clouds, tint, scale in specs:
        rows = [[(0, 0, 0, 0)] * SKY_WIDTH for _ in range(SKY_HEIGHT)]
        for column, row, variant in clouds:
            tile = TILES[4 + variant]
            for y, pattern in enumerate(tile):
                for x, ch in enumerate(pattern):
                    if ch == '.':
                        continue
                    color = tint or TILE_COLORS[ch]
                    if color is None:
                        continue
                    for sy in range(scale):
                        py = row + y * scale + sy
                        if py >= SKY_HEIGHT:
                            continue
                        for sx in range(scale):
                            px = column + x * scale + sx
                            if px < SKY_WIDTH:
                                rows[py][px] = color + (255,)
        write_png(ASSETS / name, rows)


MUSIC = [(523, 8), (659, 8), (784, 8), (659, 8), (698, 8), (880, 8), (784, 16),
         (523, 8), (587, 8), (659, 8), (523, 8), (494, 8), (392, 8), (440, 16),
         (523, 8), (659, 8), (784, 8), (1047, 8), (988, 8), (784, 8), (880, 16),
         (698, 8), (659, 8), (587, 8), (494, 8), (523, 24), (0, 8)]
COIN = [(1319, 3), (1760, 6)]


def tones(path, notes, comment):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{f} {d}' for f, d in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


def main():
    ASSETS.mkdir(exist_ok=True)
    gb_assets = ASSETS / 'gb'
    gb_assets.mkdir(exist_ok=True)
    for name, rows in SPRITES.items():
        assert len(rows) == 16 and all(len(r) == 16 for r in rows), name
        write_bmp(ASSETS / name, rows)
        write_bmp(gb_assets / name, rows, MONO_SPRITE_COLORS)
    tileset()
    tileset(gb_assets / 'tiles8.png', MONO_TILE_COLORS)
    level(0)
    level(1)
    level(0, baked=True)
    level(1, baked=True)
    sky_strip()
    tones(ASSETS / 'theme.m8t', MUSIC, 'looping theme')
    tones(ASSETS / 'gem.m8t', COIN, 'gem pickup')
    import sys
    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    render(ASSETS / 'theme.m8t')
    render(ASSETS / 'gem.m8t')


if __name__ == '__main__':
    main()
