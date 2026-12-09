# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate sprites, a desktop background and chiptune tones for the RPG demo.

The 16x16 BMPs use magenta transparency. A separate four-tone Game Boy set is
written to assets/gb/. M8T scores are used by low-resource ports; tools/
make_port_audio.py renders their PCM WAV companions for desktop/PS1/next-gen.
"""
import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
MAGENTA = (255, 0, 255)

COLORS = {
    ' ': MAGENTA,
    'K': (16, 16, 24), 'W': (245, 245, 255), 'Y': (250, 214, 64),
    'B': (52, 88, 208), 'b': (28, 44, 132), 'S': (248, 196, 152),
    'R': (200, 48, 64), 'G': (72, 192, 96), 'g': (36, 128, 64),
    'P': (132, 56, 176), 'p': (76, 32, 112), 'O': (255, 148, 48),
    'C': (96, 220, 240), 'D': (144, 96, 48), 'd': (88, 56, 32),
}
def reduced_palette(rows, dark, mid, light, dark_chars='K',
                    mid_chars='BbGgPpR', light_chars='SWYOC'):
    """Map a sprite to exactly three opaque colours plus transparency.

    Ports such as GB, GBC and NGPC expose four-colour tile palettes; exceeding
    three opaque colours makes the exporter reject the asset.
    """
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
    if name.startswith('mage'):
        return reduced_palette(rows, (16, 16, 24), (132, 56, 176), (248, 196, 152),
                               mid_chars='Pp', light_chars='SW')
    if name.startswith('slime'):
        return reduced_palette(rows, (16, 16, 24), (72, 192, 96), (245, 245, 255),
                               mid_chars='Gg', light_chars='W')
    return reduced_palette(rows, (16, 16, 24), (250, 214, 64), (245, 245, 255),
                           dark_chars='KC', mid_chars='Y', light_chars='W')

HERO = [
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
MAGE = [
    "      PPPP      ",
    "     PPPPPP     ",
    "    PPPPPPPP    ",
    "   PPPPPPPPPP   ",
    "      SSSS      ",
    "     SKSSKS     ",
    "     SSSSSS     ",
    "    PPPPPPPP    ",
    "   PPPPPPPPPP   ",
    "  PPPPPPPPPPPP  ",
    "  PPWPPPPPPWPP  ",
    "  PPPPPPPPPPPP  ",
    "  PPPPPPPPPPPP  ",
    "   PPPPPPPPPP   ",
    "   pppppppppp   ",
    "   ppp    ppp   ",
]
SLIME = [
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
ORB = [
    "                ",
    "       C        ",
    "      CYC       ",
    "     CYYYC      ",
    "    CYYWYYC     ",
    "    CYYWYYC     ",
    "   CYYWWWYYC    ",
    "   CYYWWWYYC    ",
    "   CYYWWWYYC    ",
    "    CYYYYYC     ",
    "    CYYYYYC     ",
    "     CYYYC      ",
    "      CYC       ",
    "       C        ",
    "                ",
    "                ",
]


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


def write_background(path):
    width, height = 320, 240
    stride = (width * 3 + 3) & ~3
    pixels = bytearray()
    for y in range(height - 1, -1, -1):
        for x in range(width):
            t = y / (height - 1)
            r = int(10 + 28 * t)
            g = int(12 + 20 * t)
            b = int(42 + 54 * t)
            if (x * 7 + y * 13) % 97 == 0:
                r = min(255, r + 120); g = min(255, g + 100); b = min(255, b + 60)
            if (x - 160) ** 2 + (y - 112) ** 2 < 400 and (x + y) % 5 == 0:
                r = min(255, r + 30); g = min(255, g + 40); b = min(255, b + 70)
            pixels.extend((b, g, r))
        pixels.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + pixels)


def tones(path, notes, comment):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{f} {d}' for f, d in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


THEME = [(523, 8), (659, 8), (784, 8), (659, 8), (698, 8), (880, 8), (784, 16),
         (523, 8), (587, 8), (659, 8), (523, 8), (494, 8), (392, 8), (440, 16),
         (523, 8), (659, 8), (784, 8), (1047, 8), (988, 8), (784, 8), (880, 16),
         (698, 8), (659, 8), (587, 8), (494, 8), (523, 24), (0, 8)]
CAST = [(880, 4), (1175, 4), (1568, 8), (0, 2)]
HIT = [(196, 3), (147, 5), (0, 2)]
WIN = [(523, 6), (659, 6), (784, 6), (1047, 14), (0, 4)]


def main():
    ASSETS.mkdir(exist_ok=True)
    mono = ASSETS / 'gb'
    mono.mkdir(exist_ok=True)
    four = ASSETS / '4c'
    four.mkdir(exist_ok=True)
    sprites = {'hero.bmp': HERO, 'mage.bmp': MAGE, 'slime.bmp': SLIME, 'orb.bmp': ORB}
    for name, rows in sprites.items():
        assert len(rows) == 16 and all(len(row) == 16 for row in rows), name
        write_bmp(ASSETS / name, rows, COLORS)
        write_bmp(mono / name, rows, mono_palette(rows))
        write_bmp(four / name, rows, four_color_palette(name, rows))
    write_background(ASSETS / 'background.bmp')
    tones(ASSETS / 'theme.m8t', THEME, 'tower theme')
    tones(ASSETS / 'cast.m8t', CAST, 'arrow cast')
    tones(ASSETS / 'hit.m8t', HIT, 'slime hit')
    tones(ASSETS / 'win.m8t', WIN, 'victory')
    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    for name in ('theme', 'cast', 'hit', 'win'):
        render(ASSETS / f'{name}.m8t')


if __name__ == '__main__':
    main()
