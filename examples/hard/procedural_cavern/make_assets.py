# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate cavern sprites, tilesets, Tiled fallback maps and tones.

The desktop build generates its map at run time; these 40x15 maps are the
portable fallback used by native 8/16-bit targets (two maps keep the engine's
legacy right-edge level cycle valid). A grayscale Game Boy set is generated too.
"""
import json
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
MAGENTA = (255, 0, 255)

SPRITE_COLORS = {
    ' ': MAGENTA, 'K': (16, 16, 24), 'W': (245, 245, 255),
    'B': (52, 88, 208), 'b': (28, 44, 132), 'S': (248, 196, 152),
    'G': (72, 192, 96), 'g': (36, 128, 64), 'Y': (250, 214, 64),
    'O': (255, 148, 48), 'R': (200, 48, 64),
}
def reduced_palette(rows, dark, mid, light, dark_chars='K',
                    mid_chars='BbGgPpR', light_chars='SWYOC'):
    """Return a three-opaque-colour palette for four-colour console tiles."""
    mapping = {' ': MAGENTA}
    for ch in set(''.join(rows)):
        if ch == ' ':
            continue
        if ch in dark_chars:
            mapping[ch] = dark
        elif ch in mid_chars:
            mapping[ch] = mid
        else:
            mapping[ch] = light
    return mapping


def mono_palette(rows):
    return reduced_palette(rows, (0, 0, 0), (170, 170, 170), (255, 255, 255))


def four_color_palette(name, rows):
    if name.startswith('hero'):
        return reduced_palette(rows, (16, 16, 24), (52, 88, 208), (245, 245, 255),
                               mid_chars='Bb', light_chars='SYW')
    if name.startswith('slime'):
        return reduced_palette(rows, (16, 16, 24), (72, 192, 96), (245, 245, 255),
                               mid_chars='Gg', light_chars='W')
    return reduced_palette(rows, (16, 16, 24), (250, 214, 64), (245, 245, 255),
                           dark_chars='K', mid_chars='YO', light_chars='W')
TILE_COLORS = {
    '.': None, 'G': (96, 224, 64), 'g': (32, 136, 40),
    'D': (176, 104, 48), 'd': (112, 64, 32),
    'R': (200, 72, 40), 'l': (248, 168, 104), 'K': (16, 16, 24),
    'W': (255, 255, 255), 'Y': (96, 220, 240),
}
MONO_TILE = {
    '.': None, 'G': (170, 170, 170), 'g': (85, 85, 85),
    'D': (170, 170, 170), 'd': (85, 85, 85),
    'R': (85, 85, 85), 'l': (255, 255, 255), 'K': (0, 0, 0),
    'W': (255, 255, 255), 'Y': (170, 170, 170),
}
# Three opaque colours per tile for GBC/NGPC-style four-colour palettes.
TILE_4C = {
    '.': None, 'G': (120, 230, 90), 'g': (40, 140, 60),
    'D': (170, 100, 50), 'd': (170, 100, 50),
    'R': (200, 72, 40), 'l': (250, 180, 120), 'K': (30, 30, 30),
    'W': (255, 255, 255), 'Y': (96, 220, 240),
}

HERO_IDLE = [
    "      YYYY      ",
    "     YYYYYY     ",
    "    KKKKKKKK    ",
    "    KSSSSSSK    ",
    "    KSKSSKSK    ",
    "    KSSSSSSK    ",
    "   KBBBBBBBBK   ",
    "  KBBWBBBBWBBK  ",
    "  KBBBBBBBBBBK  ",
    "  KBBBBBBBBBBK  ",
    "   KbbbbbbbbK   ",
    "    KbbKKbbK    ",
    "    KKK  KKK    ",
    "    KKK  KKK    ",
    "   KKKK  KKKK   ",
    "   KKKK  KKKK   ",
]
HERO_WALK = HERO_IDLE[:12] + [
    "   KKK   KKK    ",
    "  KKKK    KKKK  ",
    "  KKK      KKK  ",
    "                ",
]
SLIME_IDLE = [
    "                ",
    "     GGGGGG     ",
    "   GGGGGGGGGG   ",
    "  GGGGGGGGGGGG  ",
    " GGGWGGGGGGWGGG ",
    " GGGKGGGGGGKGGG ",
    " GGGGGGGGGGGGGG ",
    " GGGGGKKKKGGGGG ",
    " GGGGGGGGGGGGGG ",
    " gGGGGGGGGGGGGg ",
    " ggGGGGGGGGGGgg ",
    "  gggGGGGGGggg  ",
    "   gggggggggg   ",
    "    gggggggg    ",
    "                ",
    "                ",
]
SLIME_WALK = SLIME_IDLE[:11] + [
    "  gggGGGGGGggg  ",
    "   gggggggggg   ",
    "  gggg    gggg  ",
    "                ",
    "                ",
]
COIN = [
    "                ",
    "      YYYY      ",
    "    YYYYYYYY    ",
    "   YYYOOOOYYY   ",
    "  YYYOWWWWOYYY  ",
    "  YYOWWWWWWOYY  ",
    "  YYOWWWWWWOYY  ",
    "  YYOWWWWWWOYY  ",
    "  YYOWWWWWWOYY  ",
    "  YYYOWWWWOYYY  ",
    "   YYYOOOOYYY   ",
    "    YYYYYYYY    ",
    "      YYYY      ",
    "                ",
    "                ",
    "                ",
]
COIN_SPIN = [
    "                ",
    "       YY       ",
    "      YOOY      ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "     YOWWOY     ",
    "      YOOY      ",
    "       YY       ",
    "                ",
    "                ",
    "                ",
]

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
BRICK = [
    "llllllllllllllll", "lRRRRRRRlRRRRRRR", "lRRRRRRRlRRRRRRR", "dddddddddddddddd",
    "RRRlRRRRRRRlRRRR", "RRRlRRRRRRRlRRRR", "dddRRRRRRRdddRRR", "llllllllllllllll",
    "lRRRRRRRlRRRRRRR", "lRRRRRRRlRRRRRRR", "dddddddddddddddd", "RRRlRRRRRRRlRRRR",
    "RRRlRRRRRRRlRRRR", "dddRRRRRRRdddRRR", "llllllllllllllll", "RRRRRRRRRRRRRRRR",
]
CRYSTAL = [
    "................", "................", "................", "................",
    ".......W........", "......WWW.......", ".....WWYWW......", "....WWYYYWW.....",
    "...WWYYYYYWW....", "....WYYYYYW.....", ".....WYYYW......", "......WYW.......",
    ".......W........", "................", "................", "................",
]
TILES = [GRASS, DIRT, BRICK, CRYSTAL]


def write_bmp(path, rows, colors):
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
    import zlib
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


def tileset(path, tsj_path, name, colors, image_path):
    rows = []
    for y in range(16):
        row = []
        for tile in TILES:
            for ch in tile[y]:
                color = colors[ch]
                row.append((0, 0, 0, 0) if color is None else color + (255,))
        rows.append(row)
    write_png(path, rows)
    tsj_path.write_text(json.dumps({
        'type': 'tileset', 'name': name, 'tilewidth': 16, 'tileheight': 16,
        'columns': len(TILES), 'tilecount': len(TILES),
        'image': image_path,
        'imagewidth': 16 * len(TILES), 'imageheight': 16,
        'tiles': [{'id': i, 'properties': [{'name': 'solid', 'type': 'bool', 'value': i < 3}]}
                  for i in range(len(TILES))],
    }, indent=2) + '\n', encoding='ascii')


def map_file(path, tsj_name, variant):
    data = [0] * (40 * 15)
    for x in range(40):
        data[12 * 40 + x] = 0
        data[13 * 40 + x] = 1
        data[14 * 40 + x] = 1
    if variant == 0:
        platforms = [(9, 5, 9), (8, 15, 18), (10, 24, 28), (7, 33, 37)]
        pits = [(19, 21), (29, 31)]
        crystals = [(6, 7), (26, 8)]
    else:
        platforms = [(10, 4, 7), (8, 12, 16), (9, 20, 25), (7, 30, 35)]
        pits = [(8, 10), (27, 29)]
        crystals = [(14, 7), (34, 6)]
    for row, first, last in platforms:
        for x in range(first, last + 1):
            data[row * 40 + x] = 2
    for first, last in pits:
        for x in range(first, last + 1):
            data[12 * 40 + x] = 0
            data[13 * 40 + x] = 0
            data[14 * 40 + x] = 0
    for x, row in crystals:
        data[row * 40 + x] = 4
    path.write_text(json.dumps({
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10', 'orientation': 'orthogonal',
        'renderorder': 'right-down', 'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False, 'tilesets': [{'firstgid': 1, 'source': tsj_name}],
        'layers': [{'type': 'tilelayer', 'name': 'Cavern', 'width': 40, 'height': 15, 'x': 0, 'y': 0,
                    'opacity': 1, 'visible': True, 'data': data}],
    }) + '\n', encoding='ascii')


def tones(path, notes, comment):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{f} {d}' for f, d in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


THEME_NOTES = [(392, 6), (523, 6), (659, 6), (784, 12), (698, 6), (659, 6), (587, 6),
               (523, 12), (392, 6), (440, 6), (494, 6), (523, 12), (659, 6), (587, 6),
               (523, 6), (440, 12), (392, 18), (0, 6)]
COIN_NOTES = [(1319, 3), (1760, 6)]
HIT_NOTES = [(147, 4), (110, 6), (0, 2)]
LEVEL_NOTES = [(523, 5), (659, 5), (784, 5), (1047, 12), (0, 3)]


def main():
    ASSETS.mkdir(exist_ok=True)
    gb = ASSETS / 'gb'
    gb.mkdir(exist_ok=True)
    four = ASSETS / '4c'
    four.mkdir(exist_ok=True)
    sprites = {
        'hero.bmp': HERO_IDLE, 'hero_walk.bmp': HERO_WALK,
        'slime.bmp': SLIME_IDLE, 'slime_walk.bmp': SLIME_WALK,
        'coin.bmp': COIN, 'coin_spin.bmp': COIN_SPIN,
    }
    for name, rows in sprites.items():
        assert len(rows) == 16 and all(len(row) == 16 for row in rows), name
        write_bmp(ASSETS / name, rows, SPRITE_COLORS)
        write_bmp(gb / name, rows, mono_palette(rows))
        write_bmp(four / name, rows, four_color_palette(name, rows))
    tileset(ASSETS / 'cave_tiles.png', HERE / 'cave_tiles.tsj', 'cave_tiles',
            TILE_COLORS, 'assets/cave_tiles.png')
    tileset(gb / 'cave_tiles.png', HERE / 'cave_tiles_gb.tsj', 'cave_tiles_gb',
            MONO_TILE, 'assets/gb/cave_tiles.png')
    tileset(four / 'cave_tiles.png', HERE / 'cave_tiles_4c.tsj', 'cave_tiles_4c',
            TILE_4C, 'assets/4c/cave_tiles.png')
    for variant, name in enumerate(('cave_a', 'cave_b')):
        map_file(HERE / f'{name}.json', 'cave_tiles.tsj', variant)
        map_file(HERE / f'{name}_gb.json', 'cave_tiles_gb.tsj', variant)
        map_file(HERE / f'{name}_4c.json', 'cave_tiles_4c.tsj', variant)
    tones(ASSETS / 'theme.m8t', THEME_NOTES, 'cavern theme')
    tones(ASSETS / 'coin.m8t', COIN_NOTES, 'coin pickup')
    tones(ASSETS / 'hit.m8t', HIT_NOTES, 'damage')
    tones(ASSETS / 'level.m8t', LEVEL_NOTES, 'new depth')
    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    for name in ('theme', 'coin', 'hit', 'level'):
        render(ASSETS / f'{name}.m8t')


if __name__ == '__main__':
    main()
