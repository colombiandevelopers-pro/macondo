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


def convert_background(path: Path, sky_strip: bool = False):
    width, height, source = read_background_image(path)
    out_h = 88 if sky_strip else OUTPUT_HEIGHT
    sampled = []
    histogram = {}
    for y in range(out_h):
        source_y = min(height - 1, y * height // out_h)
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
    # SNES 4bpp backgrounds treat colour index 0 as transparent (shows backdrop).
    # Reserve index 0 and pack the image's opaque colours into indices 1..15 so
    # sky/top bands never collapse into a black transparent bar.
    for palette_colors in range(15, 0, -1):
        palette = [(0, 0, 0)] + median_cut(histogram, palette_colors)
        quantized = []
        palette_cache = {}
        for row in sampled:
            indexes = []
            for color in row:
                if color not in palette_cache:
                    palette_cache[color] = min(
                        range(1, len(palette)),
                        key=lambda index: sum((palette[index][channel] - color[channel]) ** 2 for channel in range(3)),
                    )
                indexes.append(palette_cache[color])
            quantized.append(indexes)

        tile_data = bytearray()
        tile_lookup = {}
        tilemap = [0] * (32 * 32)
        overflow = False
        for tile_y in range(out_h // 8):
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
                tilemap[tile_y * 32 + tile_x] = tile_index | (7 << 10)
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


MODE7_MAP_SIZE = 128
MODE7_WORLD = 512
MODE7_FIRST_COLOR = 32
MODE7_MAX_COLORS = 96


def convert_mode7_background(path: Path):
    """Convert a 512x512 or 1024x1024 BMP into a full SNES Mode 7 background.

    A 1024x1024 source fills the entire 128x128 tile hardware Mode 7 map
    (matching Super Mario Kart's real world resolution for 4x sharper texels).
    A legacy 512x512 source fills the top-left 64x64 quadrant. The palette lives
    in CGRAM entries 32..127 so the text layer (28..31) and OBJ palette
    (128..143) stay untouched.
    """
    width, height, pixels = read_background_image(path)
    if width >= 1024 and height >= 1024:
        world = 1024
        grid_dim = 128
        m7_scale = 2
    elif width >= MODE7_WORLD and height >= MODE7_WORLD:
        world = MODE7_WORLD
        grid_dim = 64
        m7_scale = 1
    else:
        raise ValueError(f"Mode 7 background must be at least 512x512: {path}")
    src = [[pixels[y][x] for x in range(world)] for y in range(world)]
    colors = {}
    for row in src:
        for color in row:
            colors[color] = colors.get(color, 0) + 1
    if len(colors) > MODE7_MAX_COLORS:
        ranked = sorted(colors, key=lambda c: colors[c], reverse=True)
        chosen = ranked[:MODE7_MAX_COLORS]
        nearest_cache = {}
        def _nearest_color(col):
            hit = nearest_cache.get(col)
            if hit is not None:
                return hit
            cr, cg, cb = col
            best = chosen[0]
            bd = 10**9
            for cand in chosen:
                dr = cr - cand[0]; dg = cg - cand[1]; db = cb - cand[2]
                d = dr * dr + dg * dg + db * db
                if d < bd:
                    bd = d
                    best = cand
            nearest_cache[col] = best
            return best
        ordered = sorted(chosen)
        index_of = {color: MODE7_FIRST_COLOR + i for i, color in enumerate(ordered)}
        for color in colors:
            if color not in index_of:
                index_of[color] = index_of[_nearest_color(color)]
    else:
        ordered = sorted(colors, key=lambda c: colors[c])
        index_of = {color: MODE7_FIRST_COLOR + i for i, color in enumerate(ordered)}
    palette = [0] * 256
    for color, idx in index_of.items():
        red, green, blue = color
        palette[idx] = (red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10)
    # Build raw 8x8 tile list and deduplicate; if > 256 unique tiles, select the
    # 256 most frequent/representative tiles and map remaining tiles by RGB error.
    tile_freq = {}
    raw_tiles = []
    for ty in range(grid_dim):
        y0 = ty * 8
        for tx in range(grid_dim):
            x0 = tx * 8
            pixels8 = bytearray(64)
            pos = 0
            for y in range(8):
                row = src[y0 + y]
                for x in range(8):
                    pixels8[pos] = index_of[row[x0 + x]]
                    pos += 1
            key = bytes(pixels8)
            raw_tiles.append(key)
            tile_freq[key] = tile_freq.get(key, 0) + 1
    unique_tiles = sorted(tile_freq, key=lambda k: tile_freq[k], reverse=True)
    if len(unique_tiles) <= 256:
        rep_tiles = unique_tiles
        tile_lookup = {k: i for i, k in enumerate(rep_tiles)}
    else:
        # Bisecting weighted vector quantization (O(N log K)) using 4x4 grid of
        # 2x2 RGB sub-block means, then per-pixel weighted RGB mean snapped to
        # the quantized Mode 7 palette + exact Voronoi reassignment.
        # Minimizes total screen-area error instead of letting rare high-contrast
        # boost/curb variants starve asphalt, grass, sand, and water.
        import heapq
        def _tile_rgb_m16(tbytes):
            acc = [0] * 48
            oi = 0
            for qy in (0, 2, 4, 6):
                for qx in (0, 2, 4, 6):
                    sr = sg = sb = 0
                    for dy in (0, 1):
                        base = (qy + dy) * 8 + qx
                        c0 = ordered[tbytes[base] - MODE7_FIRST_COLOR]
                        c1 = ordered[tbytes[base + 1] - MODE7_FIRST_COLOR]
                        sr += c0[0] + c1[0]
                        sg += c0[1] + c1[1]
                        sb += c0[2] + c1[2]
                    acc[oi] = sr >> 2
                    acc[oi + 1] = sg >> 2
                    acc[oi + 2] = sb >> 2
                    oi += 3
            return acc
        def _dist48(a, b):
            s = 0
            for idx in range(48):
                d = a[idx] - b[idx]
                s += d * d
            return s
        tile_means = {k: _tile_rgb_m16(k) for k in unique_tiles}
        def _cluster_stats(keys):
            tot_w = 0
            acc = [0] * 48
            for k in keys:
                wk = tile_freq[k]
                tot_w += wk
                v = tile_means[k]
                for idx in range(48):
                    acc[idx] += v[idx] * wk
            mean = [x / tot_w for x in acc]
            sse = 0.0
            vars_d = [0.0] * 48
            for k in keys:
                wk = tile_freq[k]
                v = tile_means[k]
                for idx in range(48):
                    d = v[idx] - mean[idx]
                    dd = wk * d * d
                    sse += dd
                    vars_d[idx] += dd
            max_dim = 0
            max_var = -1.0
            for idx in range(48):
                if vars_d[idx] > max_var:
                    max_var = vars_d[idx]
                    max_dim = idx
            return sse, max_dim, mean[max_dim]
        st0 = _cluster_stats(unique_tiles)
        heap = [(-st0[0], 0, unique_tiles, st0)]
        nid = 1
        while len(heap) < 256:
            nsse, cid, keys, st = heapq.heappop(heap)
            if len(keys) <= 1 or -nsse <= 0.0:
                heapq.heappush(heap, (nsse, cid, keys, st))
                break
            _, dim, thr = st
            left = [k for k in keys if tile_means[k][dim] <= thr]
            right = [k for k in keys if tile_means[k][dim] > thr]
            if not left or not right:
                half = len(keys) // 2
                left = keys[:half]
                right = keys[half:]
            stl = _cluster_stats(left)
            str_ = _cluster_stats(right)
            heapq.heappush(heap, (-stl[0], nid, left, stl)); nid += 1
            heapq.heappush(heap, (-str_[0], nid, right, str_)); nid += 1
        # Synthesize each representative 8x8 tile via weighted per-pixel RGB mean
        # snapped to the closest Mode 7 palette entry (preserves crisp edges & lines!).
        nearest_rgb_cache = {}
        def _snap_rgb(mr, mg, mb):
            key = (int(mr + 0.5), int(mg + 0.5), int(mb + 0.5))
            hit = nearest_rgb_cache.get(key)
            if hit is not None:
                return hit
            kr, kg, kb = key
            best = MODE7_FIRST_COLOR
            bd = 10**9
            for ci, (cr, cg, cb) in enumerate(ordered):
                d = (kr - cr) * (kr - cr) + (kg - cg) * (kg - cg) + (kb - cb) * (kb - cb)
                if d < bd:
                    bd = d
                    best = MODE7_FIRST_COLOR + ci
            nearest_rgb_cache[key] = best
            return best
        rep_tiles = []
        for _, _, keys, _ in heap:
            if len(keys) == 1:
                rep_tiles.append(keys[0])
                continue
            tb = bytearray(64)
            tot = sum(tile_freq[k] for k in keys)
            for p in range(64):
                sr = sg = sb = 0
                for k in keys:
                    wk = tile_freq[k]
                    c = ordered[k[p] - MODE7_FIRST_COLOR]
                    sr += c[0] * wk
                    sg += c[1] * wk
                    sb += c[2] * wk
                tb[p] = _snap_rgb(sr / tot, sg / tot, sb / tot)
            rep_tiles.append(bytes(tb))
        rep_means = [_tile_rgb_m16(t) for t in rep_tiles]
        # Place a clean SOLID green (grass) tile at index 0 so M7SEL=0xC0
        # fills outside the 128x128 Mode 7 map with smooth solid grass (no dots!).
        grass_idx = None
        for i, k in enumerate(rep_tiles):
            if len(set(k)) == 1:
                c0 = ordered[k[0] - MODE7_FIRST_COLOR]
                if c0[1] > c0[0] + 40 and c0[1] > c0[2] + 40:
                    grass_idx = i
                    break
        if grass_idx is None:
            for i, k in enumerate(rep_tiles):
                m = rep_means[i]
                sr = sum(m[j] for j in range(0, 48, 3))
                sg = sum(m[j] for j in range(1, 48, 3))
                sb = sum(m[j] for j in range(2, 48, 3))
                if sg > sr + 640 and sg > sb + 640:
                    grass_idx = i
                    break
        if grass_idx is not None and grass_idx != 0:
            rep_tiles[0], rep_tiles[grass_idx] = rep_tiles[grass_idx], rep_tiles[0]
            rep_means[0], rep_means[grass_idx] = rep_means[grass_idx], rep_means[0]
        tile_lookup = {k: i for i, k in enumerate(rep_tiles)}
        for k in unique_tiles:
            if k in tile_lookup:
                continue
            m = tile_means[k]
            best_i = 0
            best_d = 10**9
            for i, rm in enumerate(rep_means):
                d = _dist48(m, rm)
                if d < best_d:
                    best_d = d
                    best_i = i
            tile_lookup[k] = best_i
    tile_data = bytearray()
    for t in rep_tiles:
        tile_data.extend(t)
    grid = [[0] * grid_dim for _ in range(grid_dim)]
    idx = 0
    for ty in range(grid_dim):
        for tx in range(grid_dim):
            grid[ty][tx] = tile_lookup[raw_tiles[idx]]
            idx += 1
    m7map = bytearray(MODE7_MAP_SIZE * MODE7_MAP_SIZE)
    for y in range(grid_dim):
        m7map[y * MODE7_MAP_SIZE:y * MODE7_MAP_SIZE + grid_dim] = bytes(grid[y])
    meta_tiles = len(rep_tiles) | (0x8000 if m7_scale == 2 else 0)
    return bytes(tile_data), bytes(m7map), palette, meta_tiles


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
        is_full_bg = width >= OUTPUT_WIDTH and height >= OUTPUT_HEIGHT
        is_sky_strip = width >= OUTPUT_WIDTH and 48 <= height <= 128 and width > height * 2
        if is_full_bg or is_sky_strip:
            backgrounds.setdefault(path.resolve(), (asset["id"], path))
    sources = sorted(backgrounds.values(), key=lambda item: item[0])
    if len(sources) > MAX_BACKGROUNDS:
        raise ValueError(f"SNES supports at most {MAX_BACKGROUNDS} BMP/PNG backgrounds; found {len(sources)}")

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "typedef struct { uint16_t id; uint16_t tile_size; const uint8_t* tiles; const uint16_t* map; const uint16_t* palette; const uint8_t* m7map; uint16_t palette_count; uint16_t m7_tiles; } MacondoSnesBackgroundInfo;",
        "",
    ]
    data_lines = []
    entries = []
    for index, (asset_id, path) in enumerate(sources):
        width, height, _ = read_background_image(path)
        is_mode7 = width >= 512 and height >= 512
        if is_mode7:
            tiles, m7map, palette, tile_count = convert_mode7_background(path)
            tile_name = f"macondo_snes_background_{index}_tiles"
            map_name = f"macondo_snes_background_{index}_map"
            m7_name = f"macondo_snes_background_{index}_m7map"
            palette_name = f"macondo_snes_background_{index}_palette"
            write_array(data_lines, "const uint8_t", tile_name, tiles, lambda value: f"0x{value:02X}")
            write_array(data_lines, "const uint8_t", m7_name, m7map, lambda value: f"0x{value:02X}")
            write_array(data_lines, "const uint16_t", palette_name, palette, lambda value: f"0x{value:04X}")
            lines.extend([
                f"extern const uint8_t {tile_name}[{len(tiles)}];",
                f"extern const uint8_t {m7_name}[{len(m7map)}];",
                f"extern const uint16_t {palette_name}[{len(palette)}];",
                "",
            ])
            entries.append((asset_id, len(tiles), tile_name, "0", palette_name, m7_name, 256, tile_count))
        else:
            tiles, tilemap, palette = convert_background(path, sky_strip=(48 <= height <= 128 and width > height * 2))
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
            entries.append((asset_id, len(tiles), tile_name, map_name, palette_name, "0", 16, 0))
    # C has no empty arrays: a game without backgrounds gets one unused entry.
    table_size = max(1, len(entries))
    data_lines.append(f"const MacondoSnesBackgroundInfo macondo_snes_backgrounds[{table_size}] = {{")
    for asset_id, tile_size, tile_name, map_name, palette_name, m7_name, palette_count, tile_count in entries:
        data_lines.append(f"    {{{asset_id}, {tile_size}, {tile_name}, {map_name}, {palette_name}, {m7_name}, {palette_count}, {tile_count}}},")
    if not entries:
        data_lines.append("    {0, 0, 0, 0, 0, 0, 0, 0},")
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
