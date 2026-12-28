#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert platform BMP sprites to SNES 4bpp tiles and emit a C header."""

import argparse
import json
import struct
import subprocess
import zlib
from pathlib import Path

from make_ps1_graphics_header import read_png


TRANSPARENT_BGR = (255, 0, 255)
SPRITE_ASSET_TYPE = 1


def read_bmp(path: Path):
    data = path.read_bytes()
    if data[:2] != b"BM":
        raise ValueError(f"not a BMP image: {path}")
    pixel_offset = struct.unpack_from("<I", data, 10)[0]
    width, signed_height = struct.unpack_from("<ii", data, 18)
    bits_per_pixel = struct.unpack_from("<H", data, 28)[0]
    compression = struct.unpack_from("<I", data, 30)[0]
    if bits_per_pixel != 24 or compression != 0:
        raise ValueError(f"SNES sprite source must be an uncompressed 24-bit BMP: {path}")
    if width <= 0 or signed_height == 0:
        raise ValueError(f"invalid BMP dimensions: {path}")
    height = abs(signed_height)
    row_stride = ((width * 3 + 3) // 4) * 4
    pixels = []
    for y in range(height):
        file_y = height - 1 - y if signed_height > 0 else y
        row_start = pixel_offset + file_y * row_stride
        row = []
        for x in range(width):
            at = row_start + x * 3
            row.append(tuple(data[at : at + 3]))
        pixels.append(row)
    return width, height, pixels


def read_sprite_image(path: Path):
    if path.suffix.lower() == ".png":
        rows = read_png(path)
        pixels = []
        for row in rows:
            converted = []
            for pixel in row:
                red, green, blue = pixel[:3]
                if (len(pixel) > 3 and pixel[3] < 128) or (red, green, blue) == (255, 0, 255):
                    converted.append(TRANSPARENT_BGR)
                else:
                    converted.append((blue, green, red))
            pixels.append(converted)
        return len(pixels[0]), len(pixels), pixels
    return read_bmp(path)


def read_platform_tile(path: Path):
    data = path.read_bytes()
    if data[:8] != bytes((137, 80, 78, 71, 13, 10, 26, 10)):
        raise ValueError(f"platform tile source must be a PNG image: {path}")
    offset = 8
    compressed = bytearray()
    width = height = bit_depth = color_type = interlace = None
    while offset < len(data):
        length = struct.unpack_from(">I", data, offset)[0]
        kind = data[offset + 4:offset + 8]
        chunk = data[offset + 8:offset + 8 + length]
        offset += length + 12
        if kind == b"IHDR":
            width, height, bit_depth, color_type, compression, filtering, interlace = struct.unpack(">IIBBBBB", chunk)
            if compression != 0 or filtering != 0:
                raise ValueError(f"unsupported PNG encoding: {path}")
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"IEND":
            break
    # Only the leading 16x16 platform cell is consumed here. Accept wider
    # tilesets so examples can append decorative tiles for their level maps.
    if width < 64 or width % 16 or height != 16 or bit_depth != 8 or color_type not in (2, 6) or interlace:
        raise ValueError("SNES platform tileset must be at least 64x16 and a multiple of 16 px wide, non-interlaced RGB/RGBA PNG")

    channels = 4 if color_type == 6 else 3
    stride = width * channels
    raw = zlib.decompress(compressed)
    rows = []
    previous = bytearray(stride)
    source_offset = 0
    for _ in range(height):
        filter_type = raw[source_offset]
        source_offset += 1
        row = bytearray(raw[source_offset:source_offset + stride])
        source_offset += stride
        for index in range(stride):
            left = row[index - channels] if index >= channels else 0
            above = previous[index]
            upper_left = previous[index - channels] if index >= channels else 0
            if filter_type == 1:
                row[index] = (row[index] + left) & 0xFF
            elif filter_type == 2:
                row[index] = (row[index] + above) & 0xFF
            elif filter_type == 3:
                row[index] = (row[index] + ((left + above) // 2)) & 0xFF
            elif filter_type == 4:
                estimate = left + above - upper_left
                distances = (abs(estimate - left), abs(estimate - above), abs(estimate - upper_left))
                predictor = left if distances[0] <= distances[1] and distances[0] <= distances[2] else (
                    above if distances[1] <= distances[2] else upper_left
                )
                row[index] = (row[index] + predictor) & 0xFF
            elif filter_type != 0:
                raise ValueError(f"unsupported PNG filter {filter_type}: {path}")
        rows.append(row)
        previous = row

    tile = []
    for y in range(16):
        row = []
        for x in range(16):
            index = x * channels
            red, green, blue = rows[y][index:index + 3]
            alpha = rows[y][index + 3] if channels == 4 else 255
            row.append((blue, green, red) if alpha else TRANSPARENT_BGR)
        tile.append(row)
    return tile


def write_indexed_4bpp_bmp(path: Path, pixels, palette):
    height = len(pixels)
    width = len(pixels[0])
    palette_indices = {color: index for index, color in enumerate(palette)}
    row_stride = ((width + 1) // 2 + 3) & ~3
    image = bytearray()
    for row in reversed(pixels):
        packed = bytearray()
        for x in range(0, width, 2):
            left = palette_indices[row[x]]
            right = palette_indices[row[x + 1]] if x + 1 < width else 0
            packed.append((left << 4) | right)
        packed.extend(b"\0" * (row_stride - len(packed)))
        image.extend(packed)

    color_table = bytearray()
    for blue, green, red in palette:
        color_table.extend((blue, green, red, 0))
    dib = struct.pack(
        "<IiiHHIIiiII",
        40,
        width,
        height,
        1,
        4,
        0,
        len(image),
        2835,
        2835,
        16,
        16,
    )
    pixel_offset = 14 + len(dib) + len(color_table)
    header = struct.pack("<2sIHHI", b"BM", pixel_offset + len(image), 0, 0, pixel_offset)
    path.write_bytes(header + dib + color_table + image)


def encode_tile_4bpp(tile):
    """Encode an 8x8 list of palette indices (0..15) as a 32-byte SNES tile."""
    data = bytearray(32)
    for y in range(8):
        planes = [0, 0, 0, 0]
        for x in range(8):
            value = tile[y][x] & 15
            mask = 0x80 >> x
            for bit in range(4):
                if value & (1 << bit):
                    planes[bit] |= mask
        data[y * 2] = planes[0]
        data[y * 2 + 1] = planes[1]
        data[16 + y * 2] = planes[2]
        data[16 + y * 2 + 1] = planes[3]
    return bytes(data)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("gfx4snes", type=Path)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    output_dir = args.output.resolve()
    work_dir = output_dir / "snes_sprite_gfx"
    work_dir.mkdir(parents=True, exist_ok=True)
    sprites = []
    palette_colors = set()
    seen_paths = set()
    for asset in manifest["assets"]:
        path = Path(asset["path"])
        if (asset["type"] != SPRITE_ASSET_TYPE or
                path.suffix.lower() not in (".bmp", ".png") or
                path in seen_paths):
            continue
        seen_paths.add(path)
        width, height, pixels = read_sprite_image(path)
        if (width, height) not in ((16, 16), (32, 32)):
            continue
        sprites.append((asset["id"], path, pixels))
        palette_colors.update(color for row in pixels for color in row)

    if not sprites:
        # Text/audio-only programs still need a transparent fallback OBJ block.
        sprites = [(0, work_dir / 'empty.bmp', [[TRANSPARENT_BGR] * 16 for _ in range(16)])]
        palette_colors.add(TRANSPARENT_BGR)

    nontransparent = sorted(palette_colors - {TRANSPARENT_BGR})
    if len(nontransparent) > 15:
        # SNES 4bpp OBJ tiles share one 16-entry palette (15 opaque colours plus
        # transparency). Merge the least noticeable colours until the set fits,
        # weighted by how many pixels use each colour, then remap the sprites.
        counts = {}
        for _sprite_id, _path, pixels in sprites:
            for row in pixels:
                for color in row:
                    if color != TRANSPARENT_BGR:
                        counts[color] = counts.get(color, 0) + 1

        def distance(a, b):
            return sum((a[i] - b[i]) ** 2 for i in range(3))

        kept = set(counts)
        while len(kept) > 15:
            drop = min(
                kept,
                key=lambda color: counts[color] * min(
                    distance(color, other) for other in kept if other != color
                ),
            )
            kept.remove(drop)
        palette_colors = sorted(kept)
        remapped = []
        for sprite_id, path, pixels in sprites:
            mapped_rows = []
            for row in pixels:
                mapped_rows.append([
                    TRANSPARENT_BGR if color == TRANSPARENT_BGR else
                    min(palette_colors, key=lambda candidate: distance(color, candidate))
                    for color in row
                ])
            remapped.append((sprite_id, path, mapped_rows))
        sprites = remapped
        nontransparent = palette_colors
    palette = [TRANSPARENT_BGR] + nontransparent
    palette.extend([(0, 0, 0)] * (16 - len(palette)))
    palette_index = {color: index for index, color in enumerate(palette)}
    palette_data = bytearray()
    for blue, green, red in palette:
        # SNES CGRAM little-endian BGR555
        value = ((red >> 3) & 31) | (((green >> 3) & 31) << 5) | (((blue >> 3) & 31) << 10)
        palette_data.extend((value & 0xFF, value >> 8))

    def indexed_sprite(pixels):
        indexed = []
        for row in pixels:
            indexed.append([0 if color == TRANSPARENT_BGR else palette_index[color] for color in row])
        return indexed

    # Platform solid tile support for tilemap examples (optional).
    tile_sources = [
        Path(asset["path"]) for asset in manifest["assets"]
        if asset["type"] in (3, 4) and Path(asset["path"]).suffix.lower() == ".png"
    ]
    tile_sources.sort(key=lambda path: path.name != "platform_tiles.png")
    platform_tile = None
    if tile_sources:
        raw_tile = read_platform_tile(tile_sources[0])
        platform_tile = [[palette_index[min(palette, key=lambda candidate: sum((candidate[i] - color[i]) ** 2 for i in range(3)))]
                          for color in row] for row in raw_tile]

    # Split sprites into 32x32 and 16x16 groups so each can be packed compactly.
    big = [(sid, indexed_sprite(px)) for sid, _p, px in sprites if len(px) == 32]
    small = [(sid, indexed_sprite(px)) for sid, _p, px in sprites if len(px) == 16]

    all_tiles = bytearray(32 * 32)  # tile 0..31 reserved (fallback transparent OBJ)
    next_tile = 32
    if platform_tile is not None:
        # Reserve one 32x32 block for the repeated solid ground tile.
        big.insert(0, (0xFFFF, [[platform_tile[y & 15][x & 15] for x in range(32)] for y in range(32)]))
    base_32_region = 0 if big else next_tile
    big_bases = []
    for index, (_sid, _px) in enumerate(big):
        base = base_32_region + (index // 4) * 64 + (index % 4) * 4
        big_bases.append(base)
    next_tile = base_32_region + ((len(big) + 3) // 4) * 64
    if next_tile % 32:
        next_tile += 32 - (next_tile % 32)
    small_bases = []
    for index, (_sid, _px) in enumerate(small):
        base = next_tile + (index // 8) * 32 + (index % 8) * 2
        small_bases.append(base)
    total_tiles = next_tile + ((len(small) + 7) // 8) * 32
    total_tiles = max(total_tiles, 64)
    if total_tiles > 512:
        raise ValueError("SNES sprite set exceeds the 512 OBJ tile limit")
    all_tiles.extend(bytes((total_tiles - len(all_tiles) // 32) * 32))

    def write_block(base, pixels):
        size = len(pixels)
        stride = 16
        for ty in range(size // 8):
            for tx in range(size // 8):
                tile = [[pixels[ty * 8 + y][tx * 8 + x] for x in range(8)] for y in range(8)]
                tile_index = base + ty * stride + tx
                start = tile_index * 32
                all_tiles[start:start + 32] = encode_tile_4bpp(tile)

    platform_tile_offset = 0
    large_tile_offset = 0
    entries = []
    for index, (sid, pixels) in enumerate(big):
        base = big_bases[index]
        write_block(base, pixels)
        if sid == 0xFFFF:
            large_tile_offset = base
        else:
            entries.append((sid, base, 1))
    for index, (sid, pixels) in enumerate(small):
        base = small_bases[index]
        write_block(base, pixels)
        if sid == 0xFFFF:
            platform_tile_offset = base
        else:
            entries.append((sid, base, 0))
    if platform_tile is not None and platform_tile_offset == 0:
        # Allocate a small 16x16 OBJ for the solid platform tile.
        base = total_tiles
        total_tiles += 32
        if total_tiles > 512:
            raise ValueError("SNES sprite set exceeds the 512 OBJ tile limit")
        all_tiles.extend(bytes(32 * 32))
        write_block(base, platform_tile)
        platform_tile_offset = base
        if large_tile_offset == 0:
            large_tile_offset = base  # tilemap examples only use small solid OBJ

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "typedef struct { uint16_t id; uint16_t tile_offset; uint16_t flags; } MacondoSnesSpriteInfo;",
        "",
        "#ifdef MACONDO_SNES_GFX_EXTERN",
        f"extern const uint8_t macondo_snes_sprite_tiles[{len(all_tiles)}];",
        "#else",
        "#ifdef MACONDO_SNES_GFX_DATA_ONLY",
        f"const uint8_t macondo_snes_sprite_tiles[{len(all_tiles)}] = {{",
        "#else",
        f"static const uint8_t macondo_snes_sprite_tiles[{len(all_tiles)}] = {{",
        "#endif",
    ]
    for offset in range(0, len(all_tiles), 16):
        chunk = all_tiles[offset:offset + 16]
        lines.append("    " + ", ".join(f"0x{value:02X}" for value in chunk) + ",")
    lines.extend([
        "};",
        "#endif",
        "",
        "#ifndef MACONDO_SNES_GFX_DATA_ONLY",
        f"static const uint8_t macondo_snes_sprite_palette[{len(palette_data)}] = {{",
    ])
    for offset in range(0, len(palette_data), 16):
        chunk = palette_data[offset:offset + 16]
        lines.append("    " + ", ".join(f"0x{value:02X}" for value in chunk) + ",")
    lines.extend(["};", "", f"static const MacondoSnesSpriteInfo macondo_snes_sprites[{len(entries)}] = {{"])
    for sprite_id, tile_offset, flags in entries:
        lines.append(f"    {{{sprite_id}, {tile_offset}, {flags}}},")
    lines.extend([
        "};",
        "#endif",
        f"#define MACONDO_SNES_PLATFORM_TILE_OFFSET {platform_tile_offset}",
        f"#define MACONDO_SNES_PLATFORM_LARGE_TILE_OFFSET {large_tile_offset}",
        f"#define MACONDO_SNES_SPRITE_COUNT {len(entries)}",
        "",
    ])
    (output_dir / "game_snes_gfx.h").write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    main()
