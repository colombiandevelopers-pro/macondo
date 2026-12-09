# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate small 24-bit BMP animation frames for the platform sample."""

import struct
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SPRITES = ROOT / "assets" / "sprites"
MAGENTA = (255, 0, 255)


def read_bmp(path):
    data = path.read_bytes()
    if data[:2] != b"BM" or struct.unpack_from("<H", data, 28)[0] != 24:
        raise ValueError(f"Expected a 24-bit BMP: {path}")
    offset = struct.unpack_from("<I", data, 10)[0]
    width = struct.unpack_from("<i", data, 18)[0]
    signed_height = struct.unpack_from("<i", data, 22)[0]
    height = abs(signed_height)
    stride = (width * 3 + 3) & ~3
    rows = []
    for y in range(height):
        source_y = height - 1 - y if signed_height > 0 else y
        row = []
        for x in range(width):
            pos = offset + source_y * stride + x * 3
            b, g, r = data[pos:pos + 3]
            row.append((r, g, b))
        rows.append(row)
    return rows


def write_bmp(path, rows):
    height, width = len(rows), len(rows[0])
    stride = (width * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(rows):
        for r, g, b in row:
            pixels.extend((b, g, r))
        pixels.extend(b"\0" * (stride - width * 3))
    file_size = 54 + len(pixels)
    header = b"BM" + struct.pack("<IHHI", file_size, 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0,
                      len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + dib + pixels)


def transparent_frame(width=16, height=16):
    return [[MAGENTA for _ in range(width)] for _ in range(height)]


def shift_feet(rows, feet, left_shift, right_shift):
    for y in range(13, 15):
        original = rows[y][:]
        for x, color in enumerate(original):
            if color == feet:
                shift = left_shift if x < 8 else right_shift
                if not shift:
                    continue
                target_x = x + shift
                rows[y][x] = MAGENTA
                if 0 <= target_x < 16:
                    rows[y][target_x] = color


def make_player_walk():
    feet = (45, 70, 155)
    rows = read_bmp(SPRITES / "platform_player.bmp")
    shift_feet(rows, feet, -2, 0)
    write_bmp(SPRITES / "platform_player_walk.bmp", rows)
    rows = read_bmp(SPRITES / "platform_player.bmp")
    shift_feet(rows, feet, 0, 2)
    write_bmp(SPRITES / "platform_player_walk2.bmp", rows)


def make_enemy_walk():
    feet = (90, 30, 40)
    rows = read_bmp(SPRITES / "platform_enemy.bmp")
    shift_feet(rows, feet, -1, 0)
    write_bmp(SPRITES / "platform_enemy_walk.bmp", rows)
    rows = read_bmp(SPRITES / "platform_enemy.bmp")
    shift_feet(rows, feet, 0, 1)
    write_bmp(SPRITES / "platform_enemy_walk2.bmp", rows)


def coin_squash(source, target_width, reverse=False):
    out = transparent_frame()
    left = (16 - target_width) // 2
    for y in range(16):
        for x in range(target_width):
            source_x = min(15, x * 16 // target_width)
            if reverse:
                source_x = 15 - source_x
            out[y][left + x] = source[y][source_x]
    return out


def make_coin_spin():
    source = read_bmp(SPRITES / "platform_coin.bmp")
    write_bmp(SPRITES / "platform_coin_spin1.bmp", coin_squash(source, 10))
    write_bmp(SPRITES / "platform_coin_spin2.bmp", coin_squash(source, 4))
    write_bmp(SPRITES / "platform_coin_spin3.bmp", coin_squash(source, 10, True))


if __name__ == "__main__":
    make_player_walk()
    make_enemy_walk()
    make_coin_spin()
    print("Generated platform two-step walk cycles and coin-spin BMP frames.")
