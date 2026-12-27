#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pre-render the Tiled platform maps into a SNES BG layer.

The VM works in a 320x240 virtual screen that the SNES port maps to 256x224
(x*4/5, y*14/15). Rendering 16px virtual cells at that scale gives cells of
12.8x14.9 pixels, so the level is rasterized at build time into 8x8 4bpp
tiles (deduplicated) and up to two 64x32 tile maps that the PPU scrolls in hardware.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_snes_map_header import TILED_ASSET_TYPE  # noqa: E402
from make_native_8bit_assets import read_pixels, tiled_layer  # noqa: E402

LEVEL_PALETTE = 2       # BG palette slot (CGRAM 32..47)
MAX_TILES = 384         # VRAM budget between 0x5000 and the text map


def bgr555(color):
    blue, green, red = color
    return (red >> 3) | ((green >> 3) << 5) | ((blue >> 3) << 10)


def encode_tile(pixels):
    data = bytearray(32)
    for y in range(8):
        for x in range(8):
            value = pixels[y][x]
            bit = 0x80 >> x
            if value & 1: data[y * 2] |= bit
            if value & 2: data[y * 2 + 1] |= bit
            if value & 4: data[16 + y * 2] |= bit
            if value & 8: data[16 + y * 2 + 1] |= bit
    return bytes(data)


def load_tiled_sized(path: Path):
    """Read a single-layer uncompressed orthogonal Tiled map of width 1..255 x 15."""
    doc = json.loads(path.read_text(encoding='utf-8'))
    w, h = doc.get('width'), doc.get('height')
    if (not isinstance(w, int) or w < 1 or w > 255 or h != 15 or
            doc.get('tilewidth') != 16 or doc.get('tileheight') != 16):
        raise ValueError(f'SNES native map must be 1..255 x 15 cells of 16px: {path}')
    layers = [layer for layer in doc.get('layers', []) if layer.get('type') == 'tilelayer']
    if len(layers) != 1 or len(layers[0].get('data', [])) != w * h:
        raise ValueError(f'SNES native map needs one uncompressed tile layer of {w * h} cells: {path}')
    first = doc['tilesets'][0].get('firstgid', 1) if doc.get('tilesets') else 1
    cells = [0 if g == 0 else g - first + 1 for g in layers[0]['data']]
    return w, cells


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('manifest', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text(encoding='utf-8'))
    maps = {}
    tile_png = None
    for asset in manifest.get('assets', []):
        path = Path(asset['path'])
        if asset.get('type') == TILED_ASSET_TYPE and path.suffix.lower() == '.json' and path.is_file():
            if json.loads(path.read_text(encoding='utf-8')).get('type') == 'map':
                maps.setdefault(path.resolve(), path)
        if asset.get('type') in (3, 4) and path.suffix.lower() in ('.png', '.bmp') and tile_png is None:
            tile_png = path
    ordered = sorted(maps.values(), key=lambda p: p.name)
    if len(ordered) > 100 or (ordered and tile_png is None):
        raise ValueError('SNES native level needs 1 to 100 Tiled maps and a PNG/BMP tileset')
    # The whole tileset is used: each Tiled cell draws its own tile (gid).
    image = read_pixels(tile_png) if tile_png else [[None] * 16 for _ in range(16)]
    columns = max(1, len(image[0]) // 16)
    counts = {}
    for row in image:
        for c in row:
            if c is not None:
                counts[c] = counts.get(c, 0) + 1
    colors = sorted(sorted(counts, key=lambda c: -counts[c])[:15])
    index_of = {None: 0}
    for c in counts:
        best = min(range(len(colors)), key=lambda i: sum((colors[i][k] - c[k]) ** 2 for k in range(3)))
        index_of[c] = best + 1
    indexed = [[index_of[c] for c in row] for row in image]
    palette = [0] + [bgr555(c[::-1]) for c in colors]
    palette += [0] * (16 - len(palette))

    def tile_pixel(tile_id, px, py):
        tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
        y, x = ty * 16 + py, tx * 16 + px
        return indexed[y][x] if y < len(indexed) else 0

    tiles = [bytes(32)]
    lookup = {tiles[0]: 0}
    level_maps = []

    def is_unscaled(path):
        doc = json.loads(path.read_text(encoding='utf-8'))
        return any(prop.get('name') == 'snes_unscaled' and prop.get('value') is True
                   for prop in doc.get('properties', []))

    # When every map asks for 1:1 rendering, store each map as compact 1-byte
    # 16x16 metatile indices (column-major, width * 15 bytes) referencing a
    # shared table of 4 SNES 8x8 tilemap entries per metatile.  This cuts ROM
    # size by ~7.5x on SMB1-width (180..250 column) levels and supports any
    # width up to 255 tiles with zero runtime decompression overhead.
    full_width = bool(ordered) and all(is_unscaled(p) for p in ordered)
    wide_scaled = False
    if not full_width and ordered:
        for p in ordered:
            if load_tiled_sized(p)[0] != 40:
                wide_scaled = True
                break
    metatile_maps = False
    metatiles = []          # list of (tl, tr, bl, br) uint16 words
    map_cols_8 = []         # number of 8x8 columns per map (= width * 2)
    if full_width:
        metatile_maps = True
        gid_to_mt = {0: 0}
        metatiles.append((0, 0, 0, 0))
        for map_path in ordered:
            w, cells = load_tiled_sized(map_path)
            map_cols_8.append(w * 2)
            # Build metatiles for any new 16x16 GID seen in this map.
            for gid in cells:
                if gid in gid_to_mt:
                    continue
                if len(metatiles) >= 256:
                    raise ValueError(f'SNES metatile maps support at most 256 unique 16x16 tiles')
                quad = []
                for qy in (0, 1):
                    for qx in (0, 1):
                        pixels = [
                            [tile_pixel(gid, qx * 8 + px, qy * 8 + py) for px in range(8)]
                            for py in range(8)
                        ]
                        encoded = encode_tile(pixels)
                        idx = lookup.get(encoded)
                        if idx is None:
                            idx = len(tiles)
                            tiles.append(encoded)
                            lookup[encoded] = idx
                        quad.append(idx | (LEVEL_PALETTE << 10))
                gid_to_mt[gid] = len(metatiles)
                metatiles.append(tuple(quad))
            # Column-major: w columns x 15 rows (1 byte per 16x16 cell).
            entries = []
            for cx in range(w):
                for cy in range(15):
                    entries.append(gid_to_mt[cells[cy * w + cx]])
            level_maps.append(entries)
        ordered_scaled = []
    elif wide_scaled:
        # Scaled 320x240 virtual maps wider than 40 cells: pre-render each
        # 8px screen column (28 rows) so the runtime can stream the visible
        # window from ROM with the existing 64-column ring.
        for map_path in ordered:
            w, cells = load_tiled_sized(map_path)
            out_cols = (w * 8 + 4) // 5
            entries = []
            for tx in range(out_cols):
                for ty in range(28):
                    pixels = []
                    for py in range(8):
                        vy = (ty * 8 + py) * 15 // 14
                        row = []
                        for px in range(8):
                            vx = (tx * 8 + px) * 5 // 4
                            cell_x, cell_y = vx >> 4, vy >> 4
                            value = 0
                            if cell_y < 15 and cell_x < w and cells[cell_y * w + cell_x]:
                                value = tile_pixel(cells[cell_y * w + cell_x], vx & 15, vy & 15)
                            row.append(value)
                        pixels.append(row)
                    encoded = encode_tile(pixels)
                    index = lookup.get(encoded)
                    if index is None:
                        index = len(tiles)
                        tiles.append(encoded)
                        lookup[encoded] = index
                    entries.append(index | (LEVEL_PALETTE << 10))
            level_maps.append(entries)
            map_cols_8.append(out_cols)
        ordered_scaled = []
    else:
        ordered_scaled = ordered
    for map_path in ordered_scaled:
        cells, _ = tiled_layer(map_path)
        doc = json.loads(map_path.read_text(encoding='utf-8'))
        unscaled = any(prop.get('name') == 'snes_unscaled' and
                       prop.get('value') is True
                       for prop in doc.get('properties', []))
        entries = [0] * (64 * 32)
        for ty in range(28):
            for tx in range(64):
                pixels = []
                for py in range(8):
                    sy = ty * 8 + py
                    vy = sy if unscaled else sy * 15 // 14
                    row = []
                    for px in range(8):
                        sx = tx * 8 + px
                        vx = sx if unscaled else sx * 5 // 4
                        cell_x, cell_y = vx >> 4, vy >> 4
                        value = 0
                        if cell_y < 15 and cell_x < 40 and cells[cell_y * 40 + cell_x]:
                            value = tile_pixel(cells[cell_y * 40 + cell_x], vx & 15, vy & 15)
                        row.append(value)
                    pixels.append(row)
                encoded = encode_tile(pixels)
                index = lookup.get(encoded)
                if index is None:
                    index = len(tiles)
                    tiles.append(encoded)
                    lookup[encoded] = index
                screen, column = divmod(tx, 32)
                entries[screen * 1024 + ty * 32 + column] = index | (LEVEL_PALETTE << 10)
        level_maps.append(entries)
    if len(tiles) > MAX_TILES:
        raise ValueError(f'SNES native level needs {len(tiles)} unique tiles; at most {MAX_TILES} fit in VRAM')
    if not level_maps:
        level_maps = [[0] * (64 * 32)]
    tile_bytes = b''.join(tiles)

    data = [f'const uint8_t macondo_snes_level_tiles[{len(tile_bytes)}] = {{']
    for offset in range(0, len(tile_bytes), 16):
        data.append('    ' + ', '.join(f'0x{b:02X}' for b in tile_bytes[offset:offset + 16]) + ',')
    data.append('};')
    if metatile_maps:
        mt_words = [w for quad in metatiles for w in quad]
        data.append(f'const uint16_t macondo_snes_metatiles[{len(mt_words)}] = {{')
        for offset in range(0, len(mt_words), 16):
            data.append('    ' + ', '.join(f'0x{v:04X}' for v in mt_words[offset:offset + 16]) + ',')
        data.append('};')
        data.append(f'const uint16_t macondo_snes_map_cols[{len(map_cols_8)}] = {{' +
                    ', '.join(str(c) for c in map_cols_8) + '};')
        for index, entries in enumerate(level_maps):
            data.append(f'const uint8_t macondo_snes_level_map_{index}[{len(entries)}] = {{')
            for offset in range(0, len(entries), 30):
                data.append('    ' + ', '.join(str(v) for v in entries[offset:offset + 30]) + ',')
            data.append('};')
        data.append(f'const uint8_t *const macondo_snes_level_maps[{len(level_maps)}] = {{')
        data.append('    ' + ', '.join(f'macondo_snes_level_map_{i}' for i in range(len(level_maps))) + ',')
        data.append('};')
    else:
        for index, entries in enumerate(level_maps):
            data.append(f'const uint16_t macondo_snes_level_map_{index}[{len(entries)}] = {{')
            for offset in range(0, len(entries), 16):
                data.append('    ' + ', '.join(f'0x{v:04X}' for v in entries[offset:offset + 16]) + ',')
            data.append('};')
        if wide_scaled:
            data.append(f'const uint16_t macondo_snes_map_cols[{len(map_cols_8)}] = {{' +
                        ', '.join(str(c) for c in map_cols_8) + '};')
        data.append(f'const uint16_t *const macondo_snes_level_maps[{len(level_maps)}] = {{')
        data.append('    ' + ', '.join(f'macondo_snes_level_map_{i}' for i in range(len(level_maps))) + ',')
        data.append('};')
    data.append('const uint16_t macondo_snes_level_palette[16] = {' + ', '.join(f'0x{v:04X}' for v in palette) + '};')
    # Virtual-to-screen coordinate tables avoid software division at runtime.
    if full_width:
        xs = list(range(-32, 353))
        ys = list(range(-32, 273))
    else:
        xs = [int(v * 4 / 5) for v in range(-32, 353)]
        ys = [int(v * 14 / 15) for v in range(-32, 273)]
    for name, values in (('x', xs), ('y', ys)):
        data.append(f'const int16_t macondo_snes_{name}_scale[{len(values)}] = {{')
        for offset in range(0, len(values), 16):
            data.append('    ' + ', '.join(str(v) for v in values[offset:offset + 16]) + ',')
        data.append('};')
    header = ['#pragma once', '#include <stdint.h>',
              f'#define MACONDO_SNES_LEVEL_TILE_BYTES {len(tile_bytes)}',
              f'#define MACONDO_SNES_LEVEL_PALETTE {LEVEL_PALETTE}',
              f'#define MACONDO_SNES_LEVEL_MAP_COUNT {len(level_maps)}',
              f'#define MACONDO_SNES_FULL_WIDTH {1 if (full_width or wide_scaled) else 0}',
              f'#define MACONDO_SNES_METATILE_MAPS {1 if metatile_maps else 0}',
              f'#define MACONDO_SNES_WIDE_SCALED {1 if wide_scaled else 0}',
              f'extern const uint8_t macondo_snes_level_tiles[{len(tile_bytes)}];']
    if metatile_maps:
        header.append(f'extern const uint16_t macondo_snes_metatiles[{len(metatiles) * 4}];')
        header.append(f'extern const uint16_t macondo_snes_map_cols[{len(map_cols_8)}];')
        for index, entries in enumerate(level_maps):
            header.append(f'extern const uint8_t macondo_snes_level_map_{index}[{len(entries)}];')
        header.append(f'extern const uint8_t *const macondo_snes_level_maps[{len(level_maps)}];')
    else:
        for index, entries in enumerate(level_maps):
            header.append(f'extern const uint16_t macondo_snes_level_map_{index}[{len(entries)}];')
        if len(level_maps) == 1:
            header.append('#define macondo_snes_level_map_1 macondo_snes_level_map_0')
        if wide_scaled:
            header.append(f'extern const uint16_t macondo_snes_map_cols[{len(map_cols_8)}];')
        header.append(f'extern const uint16_t *const macondo_snes_level_maps[{len(level_maps)}];')
    header += [
              'extern const uint16_t macondo_snes_level_palette[16];',
              'extern const int16_t macondo_snes_x_scale[385];',
              'extern const int16_t macondo_snes_y_scale[305];', '']
    args.output.write_text('\n'.join(header), encoding='ascii')
    args.output.with_name('game_snes_level_data.inc').write_text('\n'.join(data) + '\n', encoding='ascii')
    print(f'SNES level: {len(tiles)} unique BG tiles, {len(metatiles)} metatiles for {len(ordered)} map(s)')


if __name__ == '__main__':
    main()
