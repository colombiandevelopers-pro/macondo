# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate small, deterministic pixel-art backgrounds for the examples."""

import math
import random
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "assets" / "backgrounds"
WIDTH, HEIGHT = 320, 240


def blend(a, b, amount):
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def draw_bmp(path, pixels):
    stride = (WIDTH * 3 + 3) & ~3
    raw = bytearray()
    for row in reversed(pixels):
        for r, g, b in row:
            raw.extend((b, g, r))
        raw.extend(b"\0" * (stride - WIDTH * 3))
    size = 54 + len(raw)
    header = b"BM" + struct.pack("<IHHI", size, 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, WIDTH, HEIGHT, 1, 24, 0,
                      len(raw), 2835, 2835, 0, 0)
    path.write_bytes(header + dib + raw)


def make_space():
    rng = random.Random(4217)
    rows = []
    top, bottom = (5, 10, 32), (23, 18, 54)
    for y in range(HEIGHT):
        row = []
        for x in range(WIDTH):
            glow = max(0.0, 1.0 - math.hypot((x - 224) / 180, (y - 100) / 150))
            color = blend(top, bottom, y / (HEIGHT - 1))
            color = blend(color, (46, 34, 96), glow * 0.34)
            row.append(color)
        rows.append(row)
    for _ in range(170):
        x, y = rng.randrange(WIDTH), rng.randrange(HEIGHT)
        bright = rng.choice((True, False, False, False))
        color = rng.choice(((91, 126, 188), (143, 166, 214), (205, 215, 241))) if bright else (50, 67, 110)
        rows[y][x] = color
        if bright and x + 1 < WIDTH:
            rows[y][x + 1] = blend(color, rows[y][x + 1], 0.3)
    return rows


def make_platform():
    rng = random.Random(904)
    rows = []
    for y in range(HEIGHT):
        t = min(1.0, y / 205.0)
        color = blend((32, 54, 105), (126, 153, 183), t)
        rows.append([color for _ in range(WIDTH)])
    # Soft blocky clouds in the upper sky.
    for cx, cy, width in ((52, 48, 48), (211, 37, 58), (282, 78, 42)):
        for y in range(cy, cy + 10):
            for x in range(max(0, cx - width // 2), min(WIDTH, cx + width // 2)):
                if abs(y - (cy + 5)) + abs(x - cx) // 3 < 13:
                    rows[y][x] = (151, 174, 197)
    # Distant mountains and two muted hill layers; leave the foreground clear.
    for x in range(WIDTH):
        ridge1 = 144 + int(13 * math.sin(x * 0.027) + 8 * math.sin(x * 0.071 + 1.2))
        ridge2 = 175 + int(12 * math.sin(x * 0.021 + 0.8) + 7 * math.sin(x * 0.053))
        for y in range(ridge1, HEIGHT):
            rows[y][x] = (59, 91, 117) if y < ridge2 else (39, 78, 78)
        for y in range(ridge2, HEIGHT):
            rows[y][x] = (47, 105, 78)
    # Pixel tufts provide texture while keeping gameplay platforms readable.
    for _ in range(420):
        x, y = rng.randrange(WIDTH), rng.randrange(176, HEIGHT)
        if rows[y][x][1] > rows[y][x][0]:
            rows[y][x] = rng.choice(((53, 116, 79), (44, 96, 72), (66, 126, 83)))
    return rows


def main():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    draw_bmp(OUTPUT / "space.bmp", make_space())
    draw_bmp(OUTPUT / "platform.bmp", make_platform())
    print(f"Generated example backgrounds in {OUTPUT}")


if __name__ == "__main__":
    main()
