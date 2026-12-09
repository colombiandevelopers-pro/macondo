# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import json
import struct
import sys
import zlib
import binascii
from pathlib import Path

root = Path(__file__).resolve().parent.parent
project = Path(sys.argv[1]) if len(sys.argv) > 1 else root / ".toolchain/sgdk/SGDK-master/project/genesis_platform"
res = project / "res"
res.mkdir(parents=True, exist_ok=True)


def bmp_pixels(path):
    data = path.read_bytes()
    off = struct.unpack_from("<I", data, 10)[0]
    width = struct.unpack_from("<i", data, 18)[0]
    signed_height = struct.unpack_from("<i", data, 22)[0]
    bpp = struct.unpack_from("<H", data, 28)[0]
    if data[:2] != b"BM" or bpp != 24:
        raise ValueError(f"Unsupported sprite BMP: {path}")
    height = abs(signed_height)
    stride = (width * 3 + 3) & ~3
    rows = []
    for y in range(height):
        sy = height - 1 - y if signed_height > 0 else y
        row = []
        for x in range(width):
            pos = off + sy * stride + x * 3
            b, g, r = data[pos:pos + 3]
            row.append((r, g, b, 0 if (r, g, b) == (255, 0, 255) else 255))
        rows.append(row)
    return rows


def rgba_png(path):
    data = path.read_bytes(); pos = 8; width = height = depth = color = None; idat = bytearray()
    while pos < len(data):
        length = struct.unpack_from(">I", data, pos)[0]
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR": width, height, depth, color, _, _, _ = struct.unpack(">IIBBBBB", payload)
        elif kind == b"IDAT": idat.extend(payload)
    if depth != 8 or color != 6: raise ValueError(f"Expected RGBA8 PNG: {path}")
    raw = zlib.decompress(bytes(idat)); stride = width * 4; rows = []
    for y in range(height):
        start = y * (stride + 1)
        if raw[start] != 0: raise ValueError("Only filter-0 PNG rows supported")
        rows.append([tuple(raw[start + 1 + x * 4:start + 5 + x * 4]) for x in range(width)])
    return rows


def indexed_png(path, pixels, palette):
    height, width = len(pixels), len(pixels[0])
    raw = bytearray()
    for row in pixels:
        raw.append(0)
        for r, g, b, a in row:
            if a == 0 or (r, g, b) == (255, 0, 255):
                raw.append(0)
            else:
                best = min(range(1, len(palette)), key=lambda i:
                    (palette[i][0]-r)**2 + (palette[i][1]-g)**2 + (palette[i][2]-b)**2)
                raw.append(best)

    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", binascii.crc32(tag + payload) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 3, 0, 0, 0))
    png += chunk(b"PLTE", bytes(channel for color in palette for channel in color))
    png += chunk(b"tRNS", bytes([0] + [255] * (len(palette) - 1)))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    path.write_bytes(png)


source = root / "examples/platform"
tile_palette = [(0,0,0),(70,180,70),(130,80,40),(240,60,60),(255,220,40),
                (30,205,105),(35,155,245),(255,220,160),(245,220,55),(45,70,155),
                (205,45,55),(255,245,210),(20,20,30),(90,30,40),(255,190,25),(255,240,110)]
indexed_png(res / "platform_tiles.png", rgba_png(source / "platform_tiles.png"), tile_palette)

animation_frames = (
    "platform_player.bmp", "platform_player_walk.bmp", "platform_player_walk2.bmp",
    "platform_enemy.bmp", "platform_enemy_walk.bmp", "platform_enemy_walk2.bmp",
    "platform_coin.bmp", "platform_coin_spin1.bmp",
    "platform_coin_spin2.bmp", "platform_coin_spin3.bmp",
)
frames = [bmp_pixels(root / "assets/sprites" / name) for name in animation_frames]
actors = [[pixel for frame in frames for pixel in frame[y]] for y in range(16)]
actor_palette = [(0,0,0),(35,155,245),(255,220,160),(30,205,105),(245,220,55),
                 (45,70,155),(245,75,35),(205,45,55),(255,245,210),(20,20,30),
                 (90,30,40),(255,190,25),(255,240,110),(255,255,205),(140,140,140),(255,255,255)]
indexed_png(res / "platform_actors.png", actors, actor_palette)

for level in (1, 2):
    tiled = json.loads((source / f"platform_tiled_{level}.json").read_text(encoding="utf-8"))
    layer = next(item for item in tiled["layers"] if item.get("type") == "tilelayer")
    csv = ",".join(str(value) for value in layer["data"])
    tmx = f'''<?xml version="1.0" encoding="UTF-8"?>
<map version="1.10" tiledversion="1.10" orientation="orthogonal" renderorder="right-down" width="40" height="15" tilewidth="16" tileheight="16" infinite="0" nextlayerid="2" nextobjectid="1">
 <tileset firstgid="1" name="platform_tiles" tilewidth="16" tileheight="16" tilecount="4" columns="4"><image source="platform_tiles.png" width="64" height="16"/></tileset>
 <layer id="1" name="Platforms" width="40" height="15"><data encoding="csv">{csv}</data></layer>
</map>
'''
    (res / f"platform_tiled_{level}.tmx").write_text(tmx, encoding="utf-8")

(res / "resources.res").write_text('''TILESET platform_tiles "platform_tiles.png" FAST ALL
MAP platform_level1 "platform_tiled_1.tmx" Platforms FAST FAST
MAP platform_level2 "platform_tiled_2.tmx" Platforms FAST FAST
PALETTE platform_palette "platform_tiles.png"
SPRITE platform_actors "platform_actors.png" 2 2 FAST
''', encoding="utf-8")
if len(sys.argv) > 2 and sys.argv[2] == "benchmark":
    benchmark_paths = [
        root / "examples/benchmark/assets/tile_a.bmp",
        root / "examples/benchmark/assets/tile_b.bmp",
        root / "assets/sprites/platform_coin.bmp",
        root / "assets/sprites/platform_coin_spin2.bmp",
        root / "assets/sprites/platform_enemy.bmp",
        root / "assets/sprites/platform_enemy_walk.bmp",
    ]
    benchmark_frames = [bmp_pixels(path) for path in benchmark_paths]
    benchmark_pixels = [[pixel for frame in benchmark_frames for pixel in frame[y]] for y in range(16)]
    indexed_png(res / "benchmark_actors.png", benchmark_pixels, actor_palette)
    with (res / "resources.res").open("a", encoding="utf-8") as resource_file:
        resource_file.write('SPRITE benchmark_actors "benchmark_actors.png" 2 2 FAST\n')

print(f"Prepared indexed SGDK tiles, sprites and Tiled maps in {res}")
