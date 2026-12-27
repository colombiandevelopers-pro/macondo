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
    gfx4snes = args.gfx4snes.resolve()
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
        if width != 16 or height != 16:
            continue
        sprites.append((asset["id"], path, pixels))
        palette_colors.update(color for row in pixels for color in row)

    if not sprites:
        # Text/audio-only programs still need a transparent fallback OBJ block.
        sprites = [(0, work_dir / 'empty.bmp', [[TRANSPARENT_BGR] * 16 for _ in range(16)])]
        palette_colors.add(TRANSPARENT_BGR)

    nontransparent = sorted(palette_colors - {TRANSPARENT_BGR})
    if len(nontransparent) > 15:
        # SNES 4bpp OBJ tiles share one 16-entry palette (15 opaque colors plus
        # transparency). Merge the least noticeable colors until the set fits,
        # weighted by how many pixels use each color, then remap the sprites.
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

    tile_sources = [
        Path(asset["path"]) for asset in manifest["assets"]
        if asset["type"] in (3, 4) and Path(asset["path"]).suffix.lower() == ".png"
    ]
    tile_sources.sort(key=lambda path: path.name != "platform_tiles.png")
    # No map means no platform tile. Do not require another example's tileset.
    platform_tile = read_platform_tile(tile_sources[0]) if tile_sources else [[TRANSPARENT_BGR] * 16 for _ in range(16)]
    palette_colors = palette[:16]
    indexed_platform_tile = []
    for row in platform_tile:
        indexed_row = []
        for color in row:
            nearest = min(palette_colors, key=lambda candidate: sum((candidate[i] - color[i]) ** 2 for i in range(3)))
            indexed_row.append(nearest)
        indexed_platform_tile.append(indexed_row)

    output_dir.mkdir(parents=True, exist_ok=True)
    # The SNES OBJ name table addresses 512 4bpp tiles (9-bit tile number), and
    # a 16x16 OBJ at base tile n reads n, n+1, n+16 and n+17 from a 16-tile-wide
    # tile grid.  gfx4snes pads each 16x16 BMP to 32 tiles, which wastes 28
    # tiles per frame; appending those full blocks made the 19 chess sprites
    # reach tile 608, wrapping offsets >=512 onto the cursor/arrow/select tiles
    # (and setting bogus palette bits).  Pack only the 2x2 active tiles of each
    # frame into the 16-wide grid, keeping base 0 as a transparent 16x16 OBJ.
    all_tiles = bytearray(32 * 32)
    sprite_entries = []
    frame_offsets = {bytes(128): 0}
    next_frame_slot = 0
    shared_palette = None

    def active_frame_bytes(tile_data):
        if len(tile_data) < 18 * 32:
            raise ValueError("gfx4snes returned an incomplete 16x16 sprite frame")
        return (tile_data[0:32] + tile_data[32:64] +
                tile_data[16 * 32:17 * 32] + tile_data[17 * 32:18 * 32])

    def add_frame(tile_data):
        nonlocal next_frame_slot
        frame = active_frame_bytes(tile_data)
        offset = frame_offsets.get(frame)
        if offset is not None:
            return offset
        slot = next_frame_slot
        next_frame_slot += 1
        if slot < 7:
            # Band 0 keeps tiles 0,1,16,17 free for the transparent fallback.
            offset = 2 + slot * 2
        else:
            slot -= 7
            band = 1 + slot // 8
            offset = band * 32 + (slot % 8) * 2
        if offset + 17 > 511:
            raise ValueError("SNES sprite set exceeds the 512 OBJ tile limit")
        tile_rows = offset // 16 + 2
        needed = tile_rows * 16 * 32
        if len(all_tiles) < needed:
            all_tiles.extend(bytes(needed - len(all_tiles)))
        all_tiles[offset * 32:(offset + 1) * 32] = frame[0:32]
        all_tiles[(offset + 1) * 32:(offset + 2) * 32] = frame[32:64]
        all_tiles[(offset + 16) * 32:(offset + 17) * 32] = frame[64:96]
        all_tiles[(offset + 17) * 32:(offset + 18) * 32] = frame[96:128]
        frame_offsets[frame] = offset
        return offset

    for sprite_id, source_path, pixels in sprites:
        indexed_path = work_dir / f"sprite_{sprite_id}_{source_path.stem}.bmp"
        write_indexed_4bpp_bmp(indexed_path, pixels, palette)
        subprocess.run(
            [str(gfx4snes), "-s", "16", "-o", "16", "-u", "16", "-t", "bmp", "-i", str(indexed_path)],
            check=True,
            cwd=work_dir,
        )
        pic_path = indexed_path.with_suffix(".pic")
        pal_path = indexed_path.with_suffix(".pal")
        tile_data = pic_path.read_bytes()
        palette_data = pal_path.read_bytes()
        if len(tile_data) % 32:
            raise ValueError(f"gfx4snes returned a partial SNES tile for {source_path}")
        if shared_palette is None:
            shared_palette = palette_data
        elif palette_data != shared_palette:
            raise ValueError("gfx4snes produced inconsistent palettes for the sprite set")
        sprite_entries.append((sprite_id, add_frame(tile_data)))

    platform_tile_path = work_dir / "platform_solid_tile.bmp"
    write_indexed_4bpp_bmp(platform_tile_path, indexed_platform_tile, palette)
    subprocess.run(
        [str(gfx4snes), "-s", "16", "-o", "16", "-u", "16", "-t", "bmp", "-i", str(platform_tile_path)],
        check=True,
        cwd=work_dir,
    )
    platform_tile_data = platform_tile_path.with_suffix(".pic").read_bytes()
    platform_palette = platform_tile_path.with_suffix(".pal").read_bytes()
    if not platform_tile_data or len(platform_tile_data) % 32 or platform_palette != shared_palette:
        raise ValueError("gfx4snes returned invalid platform tile graphics or palette")
    platform_tile_offset = add_frame(platform_tile_data)

    # Build a 32x32 OBJ tile using the 16x16 ground tile repeated in all quadrants.
    # Grouping the two solid ground rows into one large OBJ avoids the SNES 32-OBJ
    # per scanline limit that otherwise makes the floor flicker.
    large_tile_offset = ((len(all_tiles) // 32 + 63) // 64) * 64
    if large_tile_offset + 51 > 511:
        raise ValueError("SNES large OBJ tile exceeds the 512 OBJ tile limit")
    all_tiles.extend(bytes((large_tile_offset - len(all_tiles) // 32) * 32))
    large_tile_data = bytearray(64 * 32)
    for tile_y in range(4):
        for tile_x in range(4):
            source_tile = (tile_y & 1) * 16 + (tile_x & 1)
            destination_tile = tile_y * 16 + tile_x
            source_start = source_tile * 32
            destination_start = destination_tile * 32
            large_tile_data[destination_start:destination_start + 32] = platform_tile_data[source_start:source_start + 32]
    all_tiles.extend(large_tile_data)

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "typedef struct { uint16_t id; uint16_t tile_offset; } MacondoSnesSpriteInfo;",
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
        chunk = all_tiles[offset : offset + 16]
        lines.append("    " + ", ".join(f"0x{value:02X}" for value in chunk) + ",")
    lines.extend([
        "};",
        "#endif",
        "",
        "#ifndef MACONDO_SNES_GFX_DATA_ONLY",
        f"static const uint8_t macondo_snes_sprite_palette[{len(shared_palette)}] = {{",
    ])
    for offset in range(0, len(shared_palette), 16):
        chunk = shared_palette[offset : offset + 16]
        lines.append("    " + ", ".join(f"0x{value:02X}" for value in chunk) + ",")
    lines.extend(["};", "", f"static const MacondoSnesSpriteInfo macondo_snes_sprites[{len(sprite_entries)}] = {{"])
    for sprite_id, tile_offset in sprite_entries:
        lines.append(f"    {{{sprite_id}, {tile_offset}}},")
    lines.extend([
        "};",
        "#endif",
        f"#define MACONDO_SNES_PLATFORM_TILE_OFFSET {platform_tile_offset}",
        f"#define MACONDO_SNES_PLATFORM_LARGE_TILE_OFFSET {large_tile_offset}",
        f"#define MACONDO_SNES_SPRITE_COUNT {len(sprite_entries)}",
        "",
    ])
    (output_dir / "game_snes_gfx.h").write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    main()
