# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate the engine-validation battery assets.

The battery proves render, animation, collision, HUD text, and audio output on
every port. Assets are original and synthesized locally without external
dependencies:

* ``player.bmp`` / ``player2.bmp`` -- 2-frame animated 16x16 24-bit sprites
  with three opaque colours + magenta transparency (valid for GB/GBC/NGPC/7800).
* ``orb.bmp``                      -- 16x16 bright diamond target sprite.
* ``background.bmp``               -- 320x240 four-band test card with subtle
  grid markers, used on targets with a free bitmap background layer.
* ``ping.m8t`` / ``loop.m8t``      -- tone scores for low-resource ports.
* ``ping.wav`` / ``loop.wav``      -- 16 kHz mono PCM companions.
"""
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
MAGENTA = (255, 0, 255)


def write_bmp(path, pixels):
    """Write a 24-bit BMP from a list of rows of (r, g, b) tuples."""
    height, width = len(pixels), len(pixels[0])
    stride = (width * 3 + 3) & ~3
    body = bytearray()
    for row in reversed(pixels):
        for r, g, b in row:
            body.extend((b, g, r))
        body.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(body), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0,
                          len(body), 2835, 2835, 0, 0)
    path.write_bytes(header + body)


def player_sprite(pulse=False):
    """A 16x16 bright disc/badge with optional pulse highlight (3 colors + magenta)."""
    fill = (224, 40, 40)
    core = (248, 216, 32)
    rim = (255, 255, 255)
    pixels = []
    for y in range(16):
        row = []
        for x in range(16):
            d2 = (x - 7.5) ** 2 + (y - 7.5) ** 2
            if d2 <= 49.0 and d2 > 25.0:
                row.append(rim)
            elif pulse and d2 <= 9.0:
                row.append(core)
            elif not pulse and abs(x - 7.5) <= 1.5 and abs(y - 7.5) <= 4.5:
                row.append(core)
            elif d2 <= 25.0:
                row.append(fill)
            else:
                row.append(MAGENTA)
        pixels.append(row)
    return pixels


def diamond(fill, rim):
    """A filled 16x16 diamond, transparent magenta outside the rim."""
    pixels = []
    for y in range(16):
        row = []
        for x in range(16):
            manhattan = abs(x - 7.5) + abs(y - 7.5)
            if manhattan <= 9.5 and manhattan > 7.5:
                row.append(rim)
            elif manhattan <= 7.5:
                row.append(fill)
            else:
                row.append(MAGENTA)
        pixels.append(row)
    return pixels


def background(width=320, height=240):
    """Four bright horizontal test bands with a subtle 32px border/divider."""
    bands = [(224, 40, 40), (248, 216, 32), (96, 224, 64), (72, 128, 248)]
    band_h = height // len(bands)
    rows = []
    for y in range(height):
        band = bands[min(len(bands) - 1, y // band_h)]
        is_divider = (y == 0 or y == height - 1 or (y % band_h == 0))
        if is_divider:
            rows.append([(248, 248, 248)] * width)
        else:
            row = [band] * width
            row[0] = (248, 248, 248)
            row[width - 1] = (248, 248, 248)
            rows.append(row)
    return rows


def tones(path, notes, comment):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{f} {d}' for f, d in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


MUSIC = [(440, 16), (494, 16), (554, 16), (659, 16), (880, 16), (659, 16),
         (554, 16), (494, 16)]
PING = [(880, 6), (660, 6), (440, 6)]


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_bmp(ASSETS / 'player.bmp', player_sprite(pulse=False))
    write_bmp(ASSETS / 'player2.bmp', player_sprite(pulse=True))
    write_bmp(ASSETS / 'orb.bmp', diamond((96, 224, 64), (255, 255, 255)))
    write_bmp(ASSETS / 'background.bmp', background())
    tones(ASSETS / 'loop.m8t', MUSIC, 'looping theme')
    tones(ASSETS / 'ping.m8t', PING, 'validation ping')
    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    render(ASSETS / 'loop.m8t')
    render(ASSETS / 'ping.m8t')
    print(f'Generated battery assets in {ASSETS}')


if __name__ == '__main__':
    main()
