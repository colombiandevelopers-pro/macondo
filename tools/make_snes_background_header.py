#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Quantize BMP/PNG backgrounds to SNES mode-1 4bpp tiles and emit C data."""

import argparse
import json
import struct
from pathlib import Path

from make_ps1_graphics_header import read_png

SPRITE_ASSET_TYPE = 1
OUTPUT_WIDTH = 256
OUTPUT_HEIGHT = 224
MAX_BACKGROUNDS = 4
MAX_TILES = 256  # BG2 tile area: 8 KiB of 4bpp tiles


def read_bmp(path: Path):
    data = path.read_bytes()
    if data[:2] != b"BM":
        raise ValueError(f"not a BMP image: {path}")
    pixel_offset = struct.unpack_from("<I", data, 10)[0]
    width, signed_height = struct.unpack_from("<ii", data, 18)
    bits_per_pixel = struct.unpack_from("<H", data, 28)[0]
    compression = struct.unpack_from("<I", data, 30)[0]
    if bits_per_pixel != 24 or compression != 0 or width <= 0 or signed_height == 0:
        raise ValueError(f"SNES backgrounds must be uncompressed 24-bit BMPs: {path}")
    height = abs(signed_height)
    stride = ((width * 3 + 3) // 4) * 4
    pixels = []
    for y in range(height):
        source_y = height - 1 - y if signed_height > 0 else y
        start = pixel_offset + source_y * stride
        pixels.append([
            (data[start + x * 3 + 2], data[start + x * 3 + 1], data[start + x * 3])
            for x in range(width)
        ])
    return width, height, pixels


def read_background_image(path: Path):
    if path.suffix.lower() == ".png":
        rows = read_png(path)
        pixels = [[tuple(pixel[:3]) for pixel in row] for row in rows]
        return len(pixels[0]), len(pixels), pixels
    return read_bmp(path)


def median_cut(histogram, colors=16):
    buckets = [list(histogram.items())]
    while len(buckets) < colors:
        candidates = []
        for index, bucket in enumerate(buckets):
            if len(bucket) < 2:
                continue
            ranges = [max(color[channel] for color, _ in bucket) - min(color[channel] for color, _ in bucket)
                      for channel in range(3)]
            channel = max(range(3), key=lambda item: ranges[item])
            candidates.append((ranges[channel] * sum(count for _, count in bucket), index, channel))
        if not candidates:
            break
        _, index, channel = max(candidates)
        bucket = sorted(buckets.pop(index), key=lambda item: item[0][channel])
        half = (sum(count for _, count in bucket) + 1) // 2
        cumulative = 0
        split = 1
        for split, (_, count) in enumerate(bucket, start=1):
            cumulative += count
            if cumulative >= half:
                break
        split = max(1, min(len(bucket) - 1, split))
        buckets.extend((bucket[:split], bucket[split:]))

    palette = []
    for bucket in buckets:
        total = sum(count for _, count in bucket)
        palette.append(tuple(
            (sum(color[channel] * count for color, count in bucket) + total // 2) // total
            for channel in range(3)
        ))
    return palette


def encode_tile(indices):
    tile = bytearray(32)
    for y in range(8):
        plane_bytes = [0, 0, 0, 0]
        for x in range(8):
            value = indices[y * 8 + x]
            mask = 0x80 >> x
            for plane in range(4):
                if value & (1 << plane):
                    plane_bytes[plane] |= mask
        tile[y * 2] = plane_bytes[0]
        tile[y * 2 + 1] = plane_bytes[1]
        tile[16 + y * 2] = plane_bytes[2]
        tile[17 + y * 2] = plane_bytes[3]
    return bytes(tile)


def convert_background(path: Path):
    width, height, source = read_background_image(path)
    sampled = []
    histogram = {}
    for y in range(OUTPUT_HEIGHT):
        source_y = min(height - 1, y * height // OUTPUT_HEIGHT)
        row = []
        for x in range(OUTPUT_WIDTH):
            source_x = min(width - 1, x * width // OUTPUT_WIDTH)
            color = source[source_y][source_x]
            row.append(color)
            histogram[color] = histogram.get(color, 0) + 1
        sampled.append(row)

    # Painted PNG backgrounds can need more than 256 unique 8x8 tiles at full
    # 16-colour quantisation. Reduce palette depth until the BG2 tile budget
    # is met instead of rejecting or silently dropping the image.
    for palette_colors in range(16, 1, -1):
        palette = median_cut(histogram, palette_colors)
        quantized = []
        palette_cache = {}
        for row in sampled:
            indexes = []
            for color in row:
                if color not in palette_cache:
                    palette_cache[color] = min(
                        range(len(palette)),
                        key=lambda index: sum((palette[index][channel] - color[channel]) ** 2 for channel in range(3)),
                    )
                indexes.append(palette_cache[color])
            quantized.append(indexes)

        tile_data = bytearray()
        tile_lookup = {}
        tilemap = [0] * (32 * 32)
        overflow = False
        for tile_y in range(OUTPUT_HEIGHT // 8):
            for tile_x in range(OUTPUT_WIDTH // 8):
                indices = [
                    quantized[tile_y * 8 + y][tile_x * 8 + x]
                    for y in range(8) for x in range(8)
                ]
                encoded = encode_tile(indices)
                tile_index = tile_lookup.get(encoded)
                if tile_index is None:
                    tile_index = len(tile_lookup)
                    if tile_index >= MAX_TILES:
                        overflow = True
                        break
                    tile_lookup[encoded] = tile_index
                    tile_data.extend(encoded)
                tilemap[tile_y * 32 + tile_x] = tile_index | (1 << 10)
            if overflow:
                break
        if not overflow:
            break
    if overflow:
        raise ValueError(f"background has more than {MAX_TILES} unique tiles: {path}")

    while len(palette) < 16:
        palette.append((0, 0, 0))
    snes_palette = []
    for red, green, blue in palette:
        snes_palette.append((red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10))
    return bytes(tile_data), tilemap, snes_palette


def write_array(lines, c_type, name, values, formatter, width=16):
    lines.append(f"{c_type} {name}[{len(values)}] = {{")
    for offset in range(0, len(values), width):
        lines.append("    " + ", ".join(formatter(value) for value in values[offset:offset + width]) + ",")
    lines.append("};")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    backgrounds = {}
    for asset in manifest.get("assets", []):
        if asset.get("type") != SPRITE_ASSET_TYPE:
            continue
        path = Path(asset["path"])
        if path.suffix.lower() not in (".bmp", ".png") or not path.is_file():
            continue
        try:
            width, height, _ = read_background_image(path)
        except (OSError, ValueError):
            continue
        if width >= OUTPUT_WIDTH and height >= OUTPUT_HEIGHT:
            backgrounds.setdefault(path.resolve(), (asset["id"], path))
    sources = sorted(backgrounds.values(), key=lambda item: item[0])
    if len(sources) > MAX_BACKGROUNDS:
        raise ValueError(f"SNES supports at most {MAX_BACKGROUNDS} BMP/PNG backgrounds; found {len(sources)}")

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "typedef struct { uint16_t id; uint16_t tile_size; const uint8_t* tiles; const uint16_t* map; const uint16_t* palette; } MacondoSnesBackgroundInfo;",
        "",
    ]
    data_lines = []
    entries = []
    for index, (asset_id, path) in enumerate(sources):
        tiles, tilemap, palette = convert_background(path)
        tile_name = f"macondo_snes_background_{index}_tiles"
        map_name = f"macondo_snes_background_{index}_map"
        palette_name = f"macondo_snes_background_{index}_palette"
        write_array(data_lines, "const uint8_t", tile_name, tiles, lambda value: f"0x{value:02X}")
        write_array(data_lines, "const uint16_t", map_name, tilemap, lambda value: f"0x{value:04X}", 12)
        write_array(data_lines, "const uint16_t", palette_name, palette, lambda value: f"0x{value:04X}")
        lines.extend([
            f"extern const uint8_t {tile_name}[{len(tiles)}];",
            f"extern const uint16_t {map_name}[{len(tilemap)}];",
            f"extern const uint16_t {palette_name}[{len(palette)}];",
            "",
        ])
        entries.append((asset_id, len(tiles), tile_name, map_name, palette_name))
    # C has no empty arrays: a game without backgrounds gets one unused entry.
    table_size = max(1, len(entries))
    data_lines.append(f"const MacondoSnesBackgroundInfo macondo_snes_backgrounds[{table_size}] = {{")
    for asset_id, tile_size, tile_name, map_name, palette_name in entries:
        data_lines.append(f"    {{{asset_id}, {tile_size}, {tile_name}, {map_name}, {palette_name}}},")
    if not entries:
        data_lines.append("    {0, 0, 0, 0, 0},")
    data_lines.extend(["};", ""])
    lines.extend([
        f"extern const MacondoSnesBackgroundInfo macondo_snes_backgrounds[{table_size}];",
        f"#define MACONDO_SNES_BACKGROUND_COUNT {len(entries)}",
        "",
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="ascii")
    data_path = args.output.with_name("game_snes_bg_data.inc")
    data_path.write_text("\n".join(data_lines), encoding="ascii")


if __name__ == "__main__":
    main()
