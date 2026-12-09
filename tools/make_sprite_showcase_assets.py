# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate the tiny 24-bit BMP sprites used by the sprite showcase example.

The engine's BMP loader treats pure magenta (255, 0, 255) as transparent, so
every sprite is drawn on a magenta background.  No third-party modules are
required.
"""
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples" / "sprite_showcase" / "assets"
MAGENTA = (255, 0, 255)


def write_bmp(name, width, height, pixels):
    stride = (width * 3 + 3) & ~3
    data = bytearray()
    for y in range(height - 1, -1, -1):
        row = bytearray()
        for x in range(width):
            r, g, b = pixels[y][x]
            row.extend((b, g, r))
        row.extend(b"\0" * (stride - width * 3))
        data.extend(row)
    header = b"BM" + struct.pack("<IHHI", 54 + len(data), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0,
                      len(data), 2835, 2835, 0, 0)
    (OUT / name).write_bytes(header + dib + data)


def blank(width, height):
    return [[MAGENTA for _ in range(width)] for _ in range(height)]


def arrow():
    """Asymmetric 16x16 arrow: the four flip bits are easy to distinguish."""
    w = h = 16
    p = blank(w, h)
    # Shaft.
    for y in range(6, 13):
        for x in range(6, 10):
            p[y][x] = (45, 105, 235)
    # Arrow head: left half red, right half orange.
    for y in range(1, 7):
        for x in range(16):
            if abs(x - 7.5) <= y + 1:
                p[y][x] = (235, 55, 55) if x < 8 else (255, 165, 35)
    # Tail bar.
    for y in range(13, 15):
        for x in range(3, 13):
            p[y][x] = (35, 205, 110)
    # Markers make horizontal/vertical flips obvious.
    p[1][1] = (255, 255, 255)
    p[14][14] = (20, 20, 35)
    p[14][1] = (250, 250, 80)
    p[1][14] = (80, 240, 250)
    write_bmp("flip_arrow.bmp", w, h, p)


def spark():
    w = h = 8
    p = blank(w, h)
    for y in range(h):
        for x in range(w):
            d = abs(x - 3.5) + abs(y - 3.5)
            if d <= 1.5:
                p[y][x] = (255, 255, 255)
            elif d <= 3.0:
                p[y][x] = (255, 220, 70)
            elif d <= 4.0:
                p[y][x] = (255, 120, 30)
    write_bmp("spark.bmp", w, h, p)


def star():
    w = h = 16
    p = blank(w, h)
    for y in range(h):
        for x in range(w):
            dx = abs(x - 7.5)
            dy = abs(y - 7.5)
            if dx + dy <= 2.0:
                p[y][x] = (255, 255, 255)
            elif dx + dy <= 5.0:
                p[y][x] = (255, 230, 80)
            elif dx <= 1.5 and dy <= 7.0 or dy <= 1.5 and dx <= 7.0:
                p[y][x] = (255, 170, 40)
            elif dx + dy <= 7.0 and dx + dy >= 5.5:
                p[y][x] = (220, 90, 30)
    write_bmp("star.bmp", w, h, p)


def gem():
    w = h = 16
    p = blank(w, h)
    for y in range(3, 14):
        for x in range(2, 14):
            if abs(x - 7.5) / 6.0 + abs(y - 7.5) / 7.0 <= 1.0:
                p[y][x] = (70, 225, 230)
    for y in range(5, 12):
        for x in range(5, 11):
            if abs(x - 7.5) / 3.0 + abs(y - 7.5) / 4.0 <= 1.0:
                p[y][x] = (240, 255, 255)
    for y in range(6, 10):
        for x in range(7, 10):
            p[y][x] = (60, 120, 220)
    write_bmp("gem.bmp", w, h, p)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    arrow()
    spark()
    star()
    gem()
    print(f"Generated sprite showcase assets in {OUT}")
