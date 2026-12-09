# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate small original BMP sprites for Chipmunk Lab (no dependencies)."""
from pathlib import Path
import math
import struct

HERE = Path(__file__).resolve().parent
MAGENTA = (255, 0, 255)  # Macondo uses magenta as the transparency key.


def bmp(name, width, height, pixel):
    stride = (width * 3 + 3) & ~3
    data = bytearray()
    for y in range(height - 1, -1, -1):
        row = bytearray()
        for x in range(width):
            r, g, b = pixel(x, y)
            row.extend((b, g, r))
        row.extend(bytes(stride - len(row)))
        data.extend(row)
    header = b'BM' + struct.pack('<IHHI', 54 + len(data), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    (HERE / 'assets' / name).write_bytes(header + data)


def circle(color):
    def pixel(x, y):
        d = (x - 7.5)**2 + (y - 7.5)**2
        if d > 7.5**2: return MAGENTA
        if d > 6**2: return (30, 40, 55)
        return (255, 255, 255) if x in (4, 5) and y in (4, 5) else color
    return pixel


def main():
    (HERE / 'assets').mkdir(exist_ok=True)
    bmp('ball.bmp', 16, 16, circle((255, 177, 42)))
    bmp('player.bmp', 16, 16, circle((60, 211, 255)))
    bmp('box.bmp', 16, 16, lambda x, y: (35, 40, 55) if x in (0, 15) or y in (0, 15) else (219, 108, 91))
    bmp('sensor.bmp', 56, 56, lambda x, y: (128, 241, 130) if 25.5 <= math.hypot(x - 27.5, y - 27.5) <= 27.5 else MAGENTA)
    bmp('dot.bmp', 4, 4, lambda x, y: (238, 237, 205))
    bmp('platform.bmp', 64, 8, lambda x, y: (60, 65, 85) if x in (0, 63) or y in (0, 7) else (110, 224, 138))


if __name__ == '__main__':
    main()
