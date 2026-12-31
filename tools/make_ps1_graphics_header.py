#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert BMP sprites and simple Tiled maps into PS1 VRAM textures."""
import argparse
import json
import os
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

from make_platform_animations import read_bmp
from pack_rom_resources import find_assets, resolve


def read_png(path):
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'not a PNG: {path}')
    pos, compressed, header = 8, bytearray(), None
    while pos < len(data):
        length = struct.unpack_from('>I', data, pos)[0]
        tag, chunk = data[pos + 4:pos + 8], data[pos + 8:pos + 8 + length]
        pos += length + 12
        if tag == b'IHDR':
            header = struct.unpack('>IIBBBBB', chunk)
        elif tag == b'IDAT':
            compressed.extend(chunk)
        elif tag == b'IEND':
            break
    if not header:
        raise ValueError(f'missing PNG header: {path}')
    width, height, depth, color, compression, filtering, interlace = header
    if depth != 8 or color not in (2, 6) or compression or filtering or interlace:
        raise ValueError(f'PS1 PNG requires noninterlaced 8-bit RGB/RGBA: {path}')
    channels = 4 if color == 6 else 3
    stride = width * channels
    raw = zlib.decompress(compressed)
    if len(raw) != (stride + 1) * height:
        raise ValueError(f'invalid PNG data: {path}')
    rows, prev = [], bytearray(stride)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        row = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = row[x - channels] if x >= channels else 0
            b = prev[x]
            c = prev[x - channels] if x >= channels else 0
            if kind == 1: value = a
            elif kind == 2: value = b
            elif kind == 3: value = (a + b) // 2
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                value = a if pa <= pb and pa <= pc else b if pb <= pc else c
            elif kind == 0: value = 0
            else: raise ValueError(f'unsupported PNG filter: {kind}')
            row[x] = (row[x] + value) & 255
        rows.append([tuple(row[x:x + channels]) for x in range(0, stride, channels)])
        prev = row
    return rows


def raster_font(path, java=None):
    root = Path(__file__).resolve().parent.parent
    java = java or os.environ.get('MACO_JAVA') or shutil.which('java')
    if not java:
        name = 'java.exe' if os.name == 'nt' else 'java'
        bundled = list((root / '.toolchain' / 'java17').glob(f'*/bin/{name}'))
        java = str(bundled[0]) if bundled else None
    if not java:
        raise ValueError('PS1 TTF fonts require Java 11 or later. Set java in maco.config or add it to PATH.')
    result = subprocess.run([java, '-Djava.awt.headless=true', str(root / 'tools' / 'Ps1FontRaster.java'), str(path)],
                            check=True, stdout=subprocess.PIPE).stdout
    if len(result) != 95 + 256 * 96:
        raise ValueError(f'font rasterizer returned invalid data for {path}')
    pixels = result[95:]
    rows = [[(255, 255, 255, 255) if pixels[y * 256 + x] else (0, 0, 0, 0)
             for x in range(256)] for y in range(96)]
    return list(result[:95]), rows


def load_image(path):
    suffix = path.suffix.lower()
    if suffix == '.png':
        return read_png(path)
    if suffix == '.bmp':
        return read_bmp(path)
    raise ValueError(f'Unsupported image format (expected BMP or PNG): {path}')


def color16(pixel):
    r, g, b = pixel[:3]
    if (len(pixel) == 4 and pixel[3] < 128) or (r, g, b) == (255, 0, 255):
        return 0
    return ((r >> 3) | ((g >> 3) << 5) | ((b >> 3) << 10)) or 0x8000


def box_downsample_rgba(rows, out_w, out_h):
    ih, iw = len(rows), len(rows[0])
    out = []
    for y in range(out_h):
        y0 = (y * ih) // out_h
        y1 = max(y0 + 1, ((y + 1) * ih) // out_h)
        row = []
        for x in range(out_w):
            x0 = (x * iw) // out_w
            x1 = max(x0 + 1, ((x + 1) * iw) // out_w)
            sr = sg = sb = sa = n = 0
            for sy in range(y0, y1):
                srow = rows[sy]
                for sx in range(x0, x1):
                    p = srow[sx]
                    sr += p[0]; sg += p[1]; sb += p[2]
                    sa += p[3] if len(p) == 4 else 255
                    n += 1
            row.append((sr // n, sg // n, sb // n, sa // n))
        out.append(row)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    declarations = find_assets(args.source, 'ps1')
    textures, sprites, maps, fonts = [], [], [], []
    sprite_textures, texture_lookup = [], {}
    script_tiles = None

    def add_image(rows, asset_id, is_tile=False):
        orig_h, orig_w = len(rows), len(rows[0])
        height, width = orig_h, orig_w
        if width <= 0 or height <= 0:
            raise ValueError('unsupported image size')
        if width > 1024 or height > 512:
            if width == height and width >= 512:
                rows = box_downsample_rgba(rows, 512, 512)
                height, width = 512, 512
            else:
                raise ValueError('unsupported image size')
        first = len(sprite_textures)
        for sy in range(0, height, 256):
            for sx in range(0, width, 256):
                w, h = min(256, width - sx), min(256, height - sy)
                # LoadImage requires an even number of 16-bit pixels per row.
                upload_w = (w + 1) & ~1
                # Placement is assigned at runtime, so unloaded assets can share VRAM.
                pixels = []
                for row in rows[sy:sy + h]:
                    pixels.extend(color16(pixel) for pixel in row[sx:sx + w])
                    if upload_w != w: pixels.append(0)
                # Identical blocks share one texture and one disc payload. Source
                # offsets stay in the key: two different regions of a large image
                # can contain the same pixels but still need different UV origins.
                key = (width, height, w, h, upload_w, sx, sy,
                       bytes(struct.pack('<' + 'H' * len(pixels), *pixels)))
                index = texture_lookup.get(key)
                if index is None:
                    index = len(textures)
                    texture_lookup[key] = index
                    textures.append((w, h, upload_w, sx, sy, pixels))
                sprite_textures.append(index)
        sprites.append((asset_id, width, height, first, len(sprite_textures) - first, is_tile, orig_w, orig_h))
        return len(sprites) - 1

    for kind, asset_id, rel in declarations:
        if kind != 'sprite': continue
        path = resolve(args.source, rel)
        if path.suffix.lower() not in ('.bmp', '.png') or not path.is_file():
            raise ValueError(f'PS1 sprites require an existing BMP or PNG: {path}')
        if any(s[0] == asset_id and not s[5] for s in sprites):
            raise ValueError(f'duplicate PS1 sprite ID {asset_id}')
        add_image(load_image(path), asset_id)

    for kind, asset_id, rel in declarations:
        if kind != 'font': continue
        path = resolve(args.source, rel)
        if path.suffix.lower() not in ('.ttf', '.otf') or not path.is_file():
            raise ValueError(f'PS1 font must be an existing TTF/OTF file: {path}')
        if any(font[0] == asset_id for font in fonts):
            raise ValueError(f'duplicate PS1 font ID {asset_id}')
        widths, rows = raster_font(path)
        sprite_index = add_image(rows, asset_id, 2)
        fonts.append((asset_id, sprite_index, widths))

    tileset_cache = {}
    for kind, asset_id, rel in declarations:
        if kind != 'tiled': continue
        path = resolve(args.source, rel)
        doc = json.loads(path.read_text(encoding='utf-8'))
        width, height = doc.get('width'), doc.get('height')
        layers = [layer for layer in doc.get('layers', []) if layer.get('type') == 'tilelayer']
        sets = doc.get('tilesets', [])
        if (doc.get('orientation') != 'orthogonal' or doc.get('tilewidth') != 16 or doc.get('tileheight') != 16
                or not isinstance(width, int) or not isinstance(height, int) or not 1 <= width <= 2047
                or not 1 <= height <= 2047 or not 1 <= len(layers) <= 6 or not sets):
            raise ValueError(f'PS1 maps require finite orthogonal 16px tiles, 1-6 layers and tilesets: {path}')
        tile_sets = []
        for ref in sets:
            if ref.get('source'):
                ts_path = (path.parent / ref['source']).resolve()
                ts = json.loads(ts_path.read_text(encoding='utf-8'))
                image_dir = ts_path.parent
            else:
                ts, image_dir = ref, path.parent
            columns, count = ts.get('columns'), ts.get('tilecount')
            if ts.get('tilewidth') != 16 or ts.get('tileheight') != 16 or not columns or not count or not ts.get('image'):
                raise ValueError(f'unsupported PS1 tileset in {path}')
            image_path = (image_dir / ts['image']).resolve()
            key = (image_path, columns, count, ts.get('margin', 0), ts.get('spacing', 0))
            if key not in tileset_cache:
                rows = load_image(image_path)
                first_tile = len(sprites)
                for tile in range(count):
                    tx = ts.get('margin', 0) + (tile % columns) * (16 + ts.get('spacing', 0))
                    ty = ts.get('margin', 0) + (tile // columns) * (16 + ts.get('spacing', 0))
                    tile_rows = [row[tx:tx + 16] for row in rows[ty:ty + 16]]
                    if len(tile_rows) != 16 or any(len(row) != 16 for row in tile_rows):
                        raise ValueError(f'tileset image too small: {image_path}')
                    add_image(tile_rows, tile, True)
                tileset_cache[key] = first_tile
            firstgid = ref.get('firstgid', 1)
            solid = {tile['id'] for tile in ts.get('tiles', [])
                     if any(prop.get('name') == 'solid' and prop.get('value') is True for prop in tile.get('properties', []))}
            tile_sets.append((firstgid, count, tileset_cache[key], solid))
        tile_sets.sort(reverse=True)
        if script_tiles is None:
            # Script maps store Tiled GID values in their editable cell grid.
            # Translate those GIDs to the 1-based PS1 sprite slots used by
            # Tiled map cells (tileset tiles are appended after normal sprites).
            entries = {}
            max_gid = 0
            for firstgid, count, first_tile, _ in tile_sets:
                for tile in range(count):
                    gid = firstgid + tile
                    if gid < 256:
                        entries[gid] = first_tile + tile + 1
                        if gid > max_gid:
                            max_gid = gid
            script_tiles = [0] * (max(1, max_gid + 1))
            for gid, index in entries.items():
                script_tiles[gid] = index
        cells, visibility = [], []
        for layer in layers:
            if (layer.get('width', width) != width or layer.get('height', height) != height or
                    len(layer.get('data', [])) != width * height or layer.get('offsetx', 0) or
                    layer.get('offsety', 0) or layer.get('opacity', 1) != 1):
                raise ValueError(f'PS1 tile layers must be uncompressed, full-size, opaque and unshifted: {path}')
            visibility.append(1 if layer.get('visible', True) else 0)
            for raw_gid in layer['data']:
                if not isinstance(raw_gid, int) or raw_gid < 0 or raw_gid & 0x10000000:
                    raise ValueError(f'unsupported tile GID in {path}: {raw_gid}')
                gid, flags = raw_gid & 0x0fffffff, raw_gid & 0xe0000000
                if not gid:
                    cells.append(0)
                    continue
                selected = next((entry for entry in tile_sets if entry[0] <= gid < entry[0] + entry[1]), None)
                if selected is None:
                    raise ValueError(f'unknown tile GID in {path}: {gid}')
                firstgid, _, first_tile, solid = selected
                tile = gid - firstgid
                index = first_tile + tile + 1
                if index > 0xffff: raise ValueError('too many PS1 tiles')
                cells.append(index | (0x10000 if tile in solid else 0) | flags)
        maps.append((width, height, visibility, cells))

    if len(textures) > 0xffff or len(sprite_textures) > 0xffff:
        raise ValueError('PS1 texture table exceeds the 16-bit sprite index range')
    lines = ['#pragma once', '#include <stdint.h>', '',
             'typedef struct { uint16_t width, height, upload_width, src_x, src_y; uint32_t offset; } Ps1Texture;',
             'typedef struct { uint16_t id, width, height, first, count; uint8_t tile; uint16_t orig_w, orig_h; } Ps1Sprite;',
             'typedef struct { uint16_t width, height; uint8_t layers; uint8_t visible[6]; uint32_t offset; } Ps1Map;',
             'typedef struct { uint16_t id, sprite; uint8_t widths[95]; } Ps1Font;', '']
    def append_blob(archive, data):
        offset = len(archive)
        archive.extend(data)
        archive.extend(bytes((-len(archive)) % 2048))
        return offset

    texture_archive, map_archive = bytearray(), bytearray()
    texture_offsets = [append_blob(texture_archive, struct.pack('<' + 'H' * len(t[-1]), *t[-1])) for t in textures]
    map_offsets = [append_blob(map_archive, struct.pack('<' + 'I' * len(cells), *cells)) for _, _, _, cells in maps]
    lines.append(f'static const Ps1Texture ps1_textures[{max(1, len(textures))}] = {{')
    for i, texture in enumerate(textures):
        lines.append('    {' + ', '.join(map(str, texture[:-1])) + f', {texture_offsets[i]}' + '},')
    if not textures: lines.append('    {0},')
    lines.extend(['};', f'#define PS1_TEXTURE_COUNT {len(textures)}'])
    lines.append(f'static const uint16_t ps1_sprite_textures[{max(1, len(sprite_textures))}] = {{')
    for i in range(0, max(1, len(sprite_textures)), 16):
        chunk = sprite_textures[i:i + 16] or [0]
        lines.append('    ' + ', '.join(str(v) for v in chunk) + ',')
    lines.extend(['};', f'#define PS1_SPRITE_TEXTURE_COUNT {len(sprite_textures)}'])
    lines.append(f'static const Ps1Sprite ps1_sprites[{max(1, len(sprites))}] = {{')
    for sprite in sprites:
        lines.append('    {' + ', '.join(str(int(v)) for v in sprite) + '},')
    if not sprites: lines.append('    {0},')
    lines.extend(['};', f'#define PS1_SPRITE_COUNT {len(sprites)}'])
    lines.append(f'#define PS1_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('static const uint16_t ps1_script_tiles[] = {' +
                 ','.join(str(v) for v in (script_tiles or [0])) + '};')
    lines.append(f'static const Ps1Map ps1_maps[{max(1, len(maps))}] = {{')
    for i, (w, h, visible, _) in enumerate(maps):
        lines.append(f'    {{{w}, {h}, {len(visible)}, {{' + ', '.join(map(str, visible)) + f'}}, {map_offsets[i]}' + '},')
    if not maps: lines.append('    {0},')
    lines.extend(['};', f'#define PS1_MAP_COUNT {len(maps)}'])
    lines.append(f'static const Ps1Font ps1_fonts[{max(1, len(fonts))}] = {{')
    for font_id, sprite_index, widths in fonts:
        lines.append(f'    {{{font_id}, {sprite_index}, {{' + ', '.join(map(str, widths)) + '}},')
    if not fonts: lines.append('    {0},')
    lines.extend(['};', f'#define PS1_FONT_COUNT {len(fonts)}', ''])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # Even games without assets get a valid nonempty CD file.
    (args.output.parent / 'ps1_textures.dat').write_bytes(texture_archive or bytes(2048))
    (args.output.parent / 'ps1_maps.dat').write_bytes(map_archive or bytes(2048))
    args.output.write_text('\n'.join(lines), encoding='ascii')
    print(f'Converted {len(sprites)} PS1 images and {len(maps)} maps into {len(textures)} VRAM textures')


if __name__ == '__main__':
    main()
