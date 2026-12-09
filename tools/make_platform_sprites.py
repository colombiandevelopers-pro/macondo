# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

from pathlib import Path
import struct

OUT = Path("assets/sprites")
OUT.mkdir(parents=True, exist_ok=True)


def write_bmp(name, pixels):
    width = height = 16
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
    dib = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    (OUT / name).write_bytes(header + dib + data)


def blank(color=(255, 0, 255)):
    return [[color for _ in range(16)] for _ in range(16)]


# Player: blue-haired, green-torso platform character with distinct boots.
p = blank()
for y in range(2, 6):
    for x in range(5, 11): p[y][x] = (35, 155, 245)
for y in range(3, 5):
    for x in range(11, 13): p[y][x] = (255, 220, 160)
for y in range(6, 12):
    for x in range(4, 12): p[y][x] = (30, 205, 105)
for y in range(7, 11):
    for x in range(6, 10): p[y][x] = (245, 220, 55)
for y in range(12, 15):
    for x in range(4, 7): p[y][x] = (45, 70, 155)
    for x in range(10, 13): p[y][x] = (45, 70, 155)
write_bmp("platform_player.bmp", p)

# Enemy: red shell with horns and bright eyes.
e = blank()
for x in range(4, 7): e[3][x] = (245, 75, 35)
for x in range(9, 12): e[3][x] = (245, 75, 35)
for y in range(4, 13):
    for x in range(3, 13): e[y][x] = (205, 45, 55)
for y in range(6, 9):
    for x in (5, 9): e[y][x] = (255, 245, 210)
for y in range(7, 9):
    for x in (6, 10): e[y][x] = (20, 20, 30)
for x in range(4, 7): e[13][x] = (90, 30, 40)
for x in range(9, 12): e[13][x] = (90, 30, 40)
write_bmp("platform_enemy.bmp", e)

# Coin: gold ring with a bright center.
c = blank()
for y in range(2, 14):
    for x in range(3, 13):
        if (x - 8) ** 2 + (y - 8) ** 2 <= 35:
            c[y][x] = (255, 190, 25)
for y in range(4, 12):
    for x in range(5, 11):
        if (x - 8) ** 2 + (y - 8) ** 2 <= 10:
            c[y][x] = (255, 240, 110)
for y in range(5, 8): c[y][6] = (255, 255, 205)
write_bmp("platform_coin.bmp", c)

print("Created three 16x16 platform sprites")
