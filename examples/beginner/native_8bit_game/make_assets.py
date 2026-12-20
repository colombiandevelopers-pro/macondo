"""Create the 8x8, 2-bit-friendly artwork for the native scrolling demo."""
import struct
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSETS = HERE / 'assets'
# Mid-gray silhouettes remain visible on desktop's dark background while
# mapping to a contrasting hardware palette entry on GB and NES.
COLORS = {' ': (255, 0, 255), '.': (230, 230, 230), '+': (150, 150, 150), '#': (160, 160, 160)}
ART = {
    'player.bmp': ['   #    ', '   ##   ', '####### ', '########', '####### ', '   ##   ', '   #    ', '        '],
    'enemy.bmp':  ['  #  #  ', '   ##   ', '  ####  ', ' ##..## ', ' ###### ', '  #  #  ', ' #    # ', '        '],
    'stars.bmp':  ['        ', '  .     ', '        ', '      + ', '        ', ' .      ', '    .   ', '        '],
    'life.bmp':   ['        ', ' ## ##  ', '####### ', '####### ', ' #####  ', '  ###   ', '   #    ', '        '],
}


def main():
    for name, image in ART.items():
        rows = [[COLORS[p] for p in row] for row in image]
        width, height = len(rows[0]), len(rows)
        stride = (width * 3 + 3) & ~3
        pixels = bytearray()
        for row in reversed(rows):
            for r, g, b in row:
                pixels.extend((b, g, r))
            pixels.extend(b'\0' * (stride - width * 3))
        size = 54 + len(pixels)
        header = b'BM' + struct.pack('<IHHI', size, 0, 0, 54)
        header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
        ASSETS.mkdir(parents=True, exist_ok=True)
        (ASSETS / name).write_bytes(header + pixels)
    import sys
    sys.path.insert(0, str(HERE.parents[2] / 'tools'))
    from make_port_audio import render
    render(ASSETS / 'music.m8t')
    render(ASSETS / 'hit.m8t')


if __name__ == '__main__':
    main()
