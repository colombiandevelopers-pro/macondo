# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compile BMP/PNG sprites, TrueType fonts and finite orthogonal Tiled maps."""
import json
import os
from pathlib import Path
import struct

from make_ps1_graphics_header import read_png, raster_font
from make_platform_animations import read_bmp
from pack_rom_resources import resolve


def load_image(path):
    if path.suffix.lower() == '.png':
        return read_png(path)
    if path.suffix.lower() == '.bmp':
        return read_bmp(path)
    raise ValueError(f'Unsupported console image format: {path}')


def rgba16(pixel):
    r, g, b = pixel[:3]
    if (len(pixel) > 3 and pixel[3] < 128) or (r, g, b) == (255, 0, 255):
        return 0
    return ((r >> 3) << 11) | ((g >> 3) << 6) | ((b >> 3) << 1) | 1


def _write_atarist_assets(declarations, project, images, assets, maps, native_map_images,
                          script_tiles, source=None, platform='atarist'):
    """Emit compact 4bpp nibble-packed assets for the Atari ST Shifter.

    The ST shows 16 palette indices in 4 bitplanes, so storing 16-bit RGBA
    pixels would waste RAM and floppy bandwidth. All images share one palette
    (index 0 transparent/black, index 15 white for the diagnostic font), and
    each image becomes width*height/2 bytes (low nibble = even x).
    """
    from collections import Counter
    counts = Counter()
    for item in images:
        counts.update(pixel for pixel in item['pixels'] if pixel & 1)

    def channels(pixel):
        return pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31

    def near_white(pixel):
        r, g, b = channels(pixel)
        return r >= 28 and g >= 28 and b >= 28

    colors = []
    for value, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        if len(colors) >= 14:
            break
        if near_white(value):
            continue
        colors.append(value)
    white = 0xFFFF
    palette_rgba = [0] + colors + [0] * (14 - len(colors)) + [white]
    candidates = list(range(1, len(colors) + 1)) + [15]
    palette_rgb = [channels(palette_rgba[i]) for i in range(16)]
    color_map = {}
    for value in counts:
        r, g, b = channels(value)
        best = candidates[0]
        best_distance = None
        for index in candidates:
            pr, pg, pb = palette_rgb[index]
            distance = (pr - r) ** 2 + (pg - g) ** 2 + (pb - b) ** 2
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        color_map[value] = best

    def palette_word(pixel):
        r, g, b = channels(pixel)
        if not (pixel & 1):
            return 0
        if platform == 'amiga':
            r4, g4, b4 = (r * 15 + 15) // 31, (g * 15 + 15) // 31, (b * 15 + 15) // 31
            return (r4 << 8) | (g4 << 4) | b4
        if platform == 'x68000':
            return (g << 11) | (r << 6) | (b << 1)
        if platform == 'cdi':
            return (r << 10) | (g << 5) | b
        r3, g3, b3 = (r * 7 + 15) // 31, (g * 7 + 15) // 31, (b * 7 + 15) // 31
        return (r3 << 8) | (g3 << 4) | b3

    palette_st = [palette_word(p) for p in palette_rgba]
    palette_st[0] = 0
    palette_st[15] = {'amiga': 0x0FFF, 'x68000': 0xFFFE, 'cdi': 0x7FFF}.get(platform, 0x0777)
    palette_name = {'amiga': 'console_amiga_palette', 'x68000': 'console_x68000_palette',
                    'cdi': 'console_cdi_palette'}.get(
        platform, 'console_atarist_palette')
    lines = ['#pragma once', '#include "' + os.path.relpath(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project).replace('\\', '/') + '"']
    lines.append(f'static const uint16_t {palette_name}[16] = {{')
    lines.append('    ' + ','.join(str(value) for value in palette_st) + '};')

    data_arrays = []
    total_bytes = 0
    full_tile = 1
    for index, item in enumerate(images):
        width, height = item['width'], item['height']
        pixels = item['pixels']
        stride = (width + 1) // 2
        packed = bytearray(stride * height)
        for y in range(height):
            row = pixels[y * width:(y + 1) * width]
            base = y * stride
            for x, pixel in enumerate(row):
                color = 0 if not (pixel & 1) else color_map[pixel]
                if x & 1:
                    packed[base + (x >> 1)] |= color << 4
                else:
                    packed[base + (x >> 1)] |= color
        item['native_tile'] = full_tile
        full_tile += ((width + 15) // 16) * ((height + 15) // 16)
        item['native_palette'] = index + 1
        name = f'pixels_{index}'
        attr = '' if platform == 'cdi' else ' __attribute__((aligned(4)))'
        lines.append(f'static const uint8_t {name}[]{attr} = {{')
        for offset in range(0, len(packed), 32):
            lines.append('    ' + ','.join(str(value) for value in packed[offset:offset + 32]) + ',')
        lines.append('};')
        data_arrays.append(name)
        total_bytes += len(packed)

    lines.append('static const uint16_t console_native_map_image[] = {' +
                 ','.join(str(value) for value in (native_map_images or [0])) + '};')
    lines.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('static const uint16_t console_script_tiles[] = {' +
                 ','.join(str(value) for value in (script_tiles or [0])) + '};')
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('static const ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        lines.append(
            f'    {{{item["width"]},{item["height"]},(const uint16_t*)(const void*){data_arrays[index]},'
            f'{item["native_tile"]},{item["native_palette"]},NULL}},')
    lines += ['    {0,0,NULL,0,0,NULL}', '};']
    for index, asset in enumerate(assets):
        if asset['advances']:
            values = asset['advances']
            lines.append(f'static const uint8_t advances_{index}[] = {{')
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                         for i in range(0, len(values), 24))
            lines.append('};')
    lines += [f'#define CONSOLE_ASSET_COUNT {len(assets)}',
              'static const ConsoleAsset console_assets[] = {']
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] else 'NULL'
        lines.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    lines += ['    {0,0,0,NULL}', '};']
    for index, tilemap in enumerate(maps):
        for label, values, ctype in (('cells', tilemap['cells'], 'uint32_t'),
                                     ('solid', tilemap['solid'], 'uint8_t')):
            lines.append(f'static const {ctype} {label}_{index}[] = {{')
            wrap = 24 if ctype == 'uint8_t' else 12
            lines.extend('    ' + ','.join(str(v) for v in values[i:i + wrap]) + ','
                         for i in range(0, len(values), wrap))
            lines.append('};')
    lines += [f'#define CONSOLE_MAP_COUNT {len(maps)}',
              'static const ConsoleMap console_maps[] = {']
    for index, tilemap in enumerate(maps):
        lines.append(
            f'    {{{tilemap["id"]},{tilemap["width"]},{tilemap["height"]},'
            f'{tilemap["tw"]},{tilemap["th"]},{tilemap["layers"]},'
            f'cells_{index},solid_{index}}},')
    lines += ['    {0,0,0,0,0,0,NULL,NULL}', '};', '']
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, platform,
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': images, 'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': f'{platform}-4bpp'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def _write_pc88_assets(declarations, project, images, assets, maps, native_map_images,
                       script_tiles, source=None):
    """Emit 8-colour PC-88 assets as 1:1 planar rows (8 pixels per byte).

    The 640x200 canvas maps the 640x240 world 1:1, so the whole level fits
    the screen without horizontal scrolling. Definitions live in
    game_console_assets.c; every image stores four planes (blue, red, green,
    opacity) and map cells reference 16x16 tile images directly, with
    transparent tile pixels baked to the sky colour.
    """
    palette = ((0, 0, 0), (0, 0, 255), (255, 0, 0), (255, 0, 255),
               (0, 255, 0), (0, 255, 255), (255, 255, 0), (255, 255, 255))
    color_cache = {}

    def channels(pixel):
        return (((pixel >> 11) & 31) * 255 // 31,
                ((pixel >> 6) & 31) * 255 // 31,
                ((pixel >> 1) & 31) * 255 // 31)

    def nearest(rgb):
        best, best_distance = 0, None
        for index, other in enumerate(palette):
            distance = sum((a - b) ** 2 for a, b in zip(rgb, other))
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        return best

    def quantize(pixel):
        if pixel in color_cache:
            return color_cache[pixel]
        index = nearest(channels(pixel))
        color_cache[pixel] = index
        return index

    sky = nearest((88, 176, 248))
    map_cells, tile_refs = [], set()
    for m in maps:
        cells = []
        for cell in m['cells']:
            if cell & 0xE0000000:
                raise ValueError('PC-88 native maps do not support tile flips')
            image = cell & 0x00FFFFFF
            if image:
                if image > len(images) or image > 255:
                    raise ValueError('PC-88 map cell image index out of range')
                cells.append(image)
                tile_refs.add(image - 1)
            else:
                cells.append(0)
        map_cells.append(cells)

    defs = ['/* Generated PC-88 native assets. */', '#include "game_console_assets.h"', '']
    defs.append('const uint8_t pc88_rev8[256] = {')
    rev = [int(f'{v:08b}'[::-1], 2) for v in range(256)]
    for offset in range(0, 256, 32):
        defs.append('    ' + ','.join(str(v) for v in rev[offset:offset + 32]) + ',')
    defs.append('};')
    defs.append(f'#define CONSOLE_PC88_SKY_COLOR {sky}')
    defs.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    data_names = ['NULL'] * len(images)
    total_bytes = 0
    map_image_set = set(native_map_images)
    for index, item in enumerate(images):
        width, height = item['width'], item['height']
        pixels = item['pixels']
        if index in map_image_set or (width == 640 and height == 240):
            continue
        is_tile = index in tile_refs
        if is_tile and (width != 16 or height != 16):
            raise ValueError('PC-88 map tiles must be 16x16 images')
        stride = (width + 7) // 8
        row_bytes = stride * 2
        plane_size = row_bytes * height
        planes = [bytearray(plane_size) for _ in range(3)]
        for y in range(height):
            for bx in range(stride):
                x0 = bx * 8
                opaque_bits = 0
                colors = []
                for k in range(8):
                    x = x0 + k
                    if x >= width:
                        continue
                    pixel = pixels[y * width + x]
                    opaque = bool(pixel & 1)
                    if opaque or is_tile:
                        opaque_bits |= 0x80 >> k
                    if not opaque:
                        color = sky if is_tile else 0
                    else:
                        color = quantize(pixel)
                    colors.append((k, color))
                for plane in range(3):
                    src_bits = 0
                    for k, color in colors:
                        if (color >> plane) & 1:
                            src_bits |= 0x80 >> k
                    base = y * row_bytes + bx * 2
                    planes[plane][base] = opaque_bits
                    planes[plane][base + 1] = src_bits
        raw = b''.join(planes)
        total_bytes += len(raw)
        name = f'pc88_img_{index}'
        data_names[index] = name
        defs.append(f'const uint8_t {name}[] = {{')
        for offset in range(0, len(raw), 24):
            defs.append('    ' + ','.join(str(v) for v in raw[offset:offset + 24]) + ',')
        defs.append('};')

    defs.append('const uint8_t *const pc88_image_data[] = {')
    for name in data_names:
        defs.append(f'    {name},')
    defs.append('};')
    defs.append('const ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        name = data_names[index]
        pointer = 'NULL' if name == 'NULL' else name
        defs.append(f'    {{{item["width"]},{item["height"]},{pointer},0,0,NULL}},')
    defs += ['    {0,0,NULL,0,0,NULL}', '};']
    defs.append('const uint16_t console_script_tiles[] = {' +
                ','.join(str(v) for v in (script_tiles or [0])) + '};')
    for index, asset in enumerate(assets):
        if asset['advances']:
            defs.append(f'const uint8_t advances_{index}[] = {{')
            defs.extend('    ' + ','.join(str(v) for v in asset['advances'][i:i + 24]) + ','
                        for i in range(0, len(asset['advances']), 24))
            defs.append('};')
    defs.append('const ConsoleAsset console_assets[] = {')
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] else 'NULL'
        defs.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    defs += ['    {0,0,0,NULL}', '};']
    for index, m in enumerate(maps):
        cells = map_cells[index] or [0]
        defs.append(f'static const uint8_t pc88_cells_{index}[{len(cells)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in cells[i:i + 24]) + ','
                    for i in range(0, len(cells), 24))
        defs.append('};')
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t solid_{index}[{len(solid)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in solid[i:i + 24]) + ','
                    for i in range(0, len(solid), 24))
        defs.append('};')
    defs.append('const uint8_t *const pc88_map_cells[] = {')
    if maps:
        for index in range(len(maps)):
            defs.append(f'    pc88_cells_{index},')
    else:
        defs.append('    NULL,')
    defs.append('};')
    defs.append('const ConsoleMap console_maps[] = {')
    for index, m in enumerate(maps):
        defs.append(
            f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
            f'{m["layers"]},NULL,solid_{index}}},')
    defs += ['    {0,0,0,0,0,0,NULL,NULL}', '};']
    defs.append('const uint16_t console_native_map_image[] = {' +
                ','.join(str(v) for v in (native_map_images or [0])) + '};')
    defs.append('')
    (project / 'game_console_assets.c').write_text('\n'.join(defs), encoding='utf-8')

    lines = ['#pragma once', '#include "' + os.path.relpath(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project).replace('\\', '/') + '"']
    lines.append(f'#define CONSOLE_PC88_SKY_COLOR {sky}')
    lines.append('extern const uint8_t pc88_rev8[256];')
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('extern const uint8_t *const pc88_image_data[];')
    lines.append('extern const ConsoleImage console_images[];')
    lines.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('extern const uint16_t console_script_tiles[];')
    lines.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    for index, asset in enumerate(assets):
        if asset['advances']:
            lines.append(f'extern const uint8_t advances_{index}[];')
    lines.append('extern const ConsoleAsset console_assets[];')
    lines.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    lines.append('extern const uint8_t *const pc88_map_cells[];')
    lines.append('extern const ConsoleMap console_maps[];')
    lines.append('extern const uint16_t console_native_map_image[];')
    lines.append('')
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'pc88',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': [{'width': item['width'], 'height': item['height']}
                          for item in images],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': 'pc88-3bpp'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def _write_astrocade_assets(declarations, project, images, assets, maps, native_map_images,
                            script_tiles, source=None):
    """Emit 160x102 2bpp Astrocade assets packed in banked 256K cartridge banks.

    The runtime executes from a Blue Ram 32K expansion (0x6000-0xDFFF); code
    and small metadata are copied out of banks 0..7 into RAM, while image
    pixels stay in banks 8..62 and are read through the 0x3000-0x3FBF window.
    Each non-map image stores rows in power-of-two aligned banks so a row never
    crosses a bank boundary.  Maps are cropped to the 102 visible rows and keep
    all four horizontal pixel-shift variants (0..3) packed 25 rows per bank
    (25 * 160 = 4000 <= 4032), five banks per variant.
    """
    asset_start_bank = 8
    max_bank = 63
    cam_y = 138
    view_h = 102
    map_row_bytes = 160
    map_rows_per_bank = 25
    map_variant_banks = 5
    map_variants = 4
    referenced_images = {asset['image'] for asset in assets}
    palette_rgb = ((0, 0, 0), (238, 238, 238), (96, 154, 255), (255, 67, 23))
    color_cache = {}

    def channels(pixel):
        return (((pixel >> 11) & 31) * 255 // 31,
                ((pixel >> 6) & 31) * 255 // 31,
                ((pixel >> 1) & 31) * 255 // 31)

    def quantize(pixel, opaque_image):
        key = (pixel, opaque_image)
        if key in color_cache:
            return color_cache[key]
        if not opaque_image and not (pixel & 1):
            color_cache[key] = 0
            return 0
        rgb = channels(pixel)
        first = 0 if opaque_image else 1
        best, best_distance = first, None
        for index in range(first, 4):
            other = palette_rgb[index]
            distance = sum((a - b) ** 2 for a, b in zip(rgb, other))
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        color_cache[key] = best
        return best

    map_image_set = set(native_map_images)
    tile_refs = set()
    for m in maps:
        for cell in m['cells']:
            ident = cell & 0x00FFFFFF
            if ident and ident <= len(images):
                tile_refs.add(ident - 1)

    bank_data = []

    def alloc_banks(count):
        base = asset_start_bank + len(bank_data)
        bank_data.extend(bytearray(4032) for _ in range(count))
        if asset_start_bank + len(bank_data) > max_bank:
            raise ValueError('Astrocade asset banks exceed the 55 banked windows (banks 8..62)')
        return base

    def store_rows(base_bank, log2, row_bytes, rows):
        rows_per_bank = 1 << log2
        for y, row in enumerate(rows):
            bank = base_bank - asset_start_bank + (y >> log2)
            offset = (y & (rows_per_bank - 1)) * row_bytes
            bank_data[bank][offset:offset + len(row)] = row

    image_meta = []
    total_bytes = 0
    for index, item in enumerate(images):
        width, height = item['width'], item['height']
        pixels = item['pixels']
        if index in map_image_set:
            base = alloc_banks(map_variant_banks * map_variants)
            for y in range(view_h):
                sy = cam_y + y
                if sy >= height:
                    quantized = [0] * width
                else:
                    quantized = [quantize(p, True)
                                 for p in pixels[sy * width:(sy + 1) * width]]
                for r in range(map_variants):
                    row = bytearray(map_row_bytes)
                    for bx in range(map_row_bytes):
                        x0 = bx * 4 + r
                        vals = [quantized[x0 + k] if x0 + k < width else 0
                                for k in range(4)]
                        row[bx] = ((vals[0] << 6) | (vals[1] << 4) |
                                   (vals[2] << 2) | vals[3])
                    bank_index = (base - asset_start_bank +
                                  r * map_variant_banks +
                                  y // map_rows_per_bank)
                    offset = (y % map_rows_per_bank) * map_row_bytes
                    bank_data[bank_index][offset:offset + map_row_bytes] = row
            width, height = 640, view_h
            log2 = 0
            opaque = True
            variant_stride = map_variant_banks
            total_bytes += view_h * map_row_bytes * map_variants
        elif index not in referenced_images:
            image_meta.append((width, height, 0))
            continue
        else:
            opaque = index in tile_refs
            row_bytes = (width + 3) // 4
            if row_bytes <= 0 or row_bytes > 4032:
                raise ValueError(f'Astrocade image has unsupported row width: {width}')
            max_rows = 4032 // row_bytes
            log2 = max_rows.bit_length() - 1
            rows_per_bank = 1 << log2
            banks = (height + rows_per_bank - 1) // rows_per_bank
            base = alloc_banks(banks)
            rows = []
            for y in range(height):
                row = bytearray(row_bytes)
                for bx in range(row_bytes):
                    vals = []
                    for k in range(4):
                        x = bx * 4 + k
                        vals.append(quantize(pixels[y * width + x], opaque)
                                    if x < width else 0)
                    row[bx] = ((vals[0] << 6) | (vals[1] << 4) |
                               (vals[2] << 2) | vals[3])
                rows.append(row)
            store_rows(base, log2, row_bytes, rows)
            variant_stride = 0
            total_bytes += len(rows) * row_bytes
        meta = (base & 0x3F) | ((log2 & 0x0F) << 6) | ((1 if opaque else 0) << 10) | \
               ((variant_stride & 0x0F) << 11)
        image_meta.append((width, height, meta))

    defs = ['/* Generated Astrocade native assets. */', '#include "game_console_assets.h"', '']
    defs.append('static const uint16_t astro_dummy_pixel = 0;')
    defs.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    defs.append('const ConsoleImage console_images[] = {')
    for width, height, meta in image_meta:
        defs.append(f'    {{{width},{height},&astro_dummy_pixel,0,{meta}u,NULL}},')
    defs += ['    {0,0,NULL,0,0,NULL}', '};']
    defs.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    tiles = script_tiles or [0]
    defs.append('const uint16_t console_script_tiles[] = {' +
                ','.join(str(v) for v in tiles) + '};')
    for index, asset in enumerate(assets):
        if asset['advances']:
            defs.append(f'static const uint8_t astro_advances_{index}[] = {{')
            defs.extend('    ' + ','.join(str(v) for v in asset['advances'][i:i + 24]) + ','
                        for i in range(0, len(asset['advances']), 24))
            defs.append('};')
    defs.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    defs.append('const ConsoleAsset console_assets[] = {')
    for index, asset in enumerate(assets):
        advances = f'astro_advances_{index}' if asset['advances'] else 'NULL'
        defs.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    defs += ['    {0,0,0,NULL}', '};']
    for index, m in enumerate(maps):
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t astro_solid_{index}[{len(solid)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in solid[i:i + 24]) + ','
                    for i in range(0, len(solid), 24))
        defs.append('};')
    defs.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    if maps:
        defs.append('const ConsoleMap console_maps[] = {')
        for index, m in enumerate(maps):
            defs.append(
                f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
                f'{m["layers"]},NULL,astro_solid_{index}}},')
        defs.append('    {0,0,0,0,0,0,NULL,NULL}')
        defs.append('};')
    else:
        defs.append('const ConsoleMap console_maps[] = { {0,0,0,0,0,0,NULL,NULL} };')
    defs.append('const uint16_t console_native_map_image[] = {' +
                ','.join(str(v) for v in (native_map_images or [0])) + '};')
    defs.append('')
    (project / 'game_console_assets.c').write_text('\n'.join(defs), encoding='utf-8')

    lines = ['#pragma once', '#include "' + os.path.relpath(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project).replace('\\', '/') + '"']
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('extern const ConsoleImage console_images[];')
    lines.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('extern const uint16_t console_script_tiles[];')
    lines.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    lines.append('extern const ConsoleAsset console_assets[];')
    lines.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    lines.append('extern const ConsoleMap console_maps[];')
    lines.append('extern const uint16_t console_native_map_image[];')
    lines.append('')
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')

    (project / 'astrocade_assets.bin').write_bytes(
        b''.join(bytes(bank) for bank in bank_data))
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'astrocade',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': [{'width': w, 'height': h} for w, h, _ in image_meta],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': 'astrocade-2bpp-banked',
               'asset_banks_start': asset_start_bank,
               'asset_banks': len(bank_data)}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def compile_assets(source, data, project, port, java=None, native_maps=False):
    count = struct.unpack_from('<H', data, 10)[0]
    declarations = []
    for i in range(count):
        offset = 94 + i * 130
        ident, kind = data[offset:offset+2]
        path = data[offset+2:offset+130].split(b'\0')[0].decode('utf-8')
        declarations.append((ident, kind, resolve(source, path)))
    images, assets, maps = [], [], []
    script_tiles = None
    cache = {}

    def image(rows):
        if not rows or not rows[0] or len(rows) > 1024 or len(rows[0]) > 1024:
            raise ValueError('Console images must be nonempty and at most 1024x1024.')
        width, height = len(rows[0]), len(rows)
        if any(len(row) != width for row in rows):
            raise ValueError('Non-rectangular image.')
        pixels = [rgba16(p) for row in rows for p in row]
        key = (width, height, tuple(pixels))
        if key in cache:
            return cache[key]
        index = len(images)
        if index >= 4095:
            raise ValueError('Console asset image table is full (4095 images).')
        images.append({'width': width, 'height': height, 'pixels': pixels})
        cache[key] = index
        return index

    for ident, kind, path in declarations:
        if not path.is_file():
            raise ValueError(f'Missing console asset: {path}')
        if kind in (1, 3):
            rows = load_image(path)
            # Systems with a bitmap/software sprite layer accept full-width
            # background strips; 8/16-bit OAM ports still require 16x16.
            if native_maps and port not in ('dreamcast', 'n64', 'saturn', 'msdos', 'portmaster', 'wasm',
                                           'gamecube', 'wii', 'nds', '3ds', 'switch',
                                           'ps2', 'psp', 'xbox', 'android',
                                           'ngage', 'vita', 'vb', 'playdate', 'gw_stm32',
                                           'neogeocd', 'segacd', 'atarist', 'sega32x', 'fmtowns', 'pc88') and kind == 1 and (len(rows) != 16 or any(len(row) != 16 for row in rows)):
                raise ValueError(f'Native {port} sprites must be 16x16: {path}')
            assets.append({'id': ident, 'type': kind, 'image': image(rows), 'advances': None})
        elif kind == 5:
            widths, rows = raster_font(path, java=java)
            assets.append({'id': ident, 'type': kind, 'image': image(rows), 'advances': widths})
        elif kind in (2, 6):
            continue  # Converted by the dedicated PCM pipeline below.
        elif kind != 4:
            raise ValueError(f'Unknown console asset type {kind}.')

    for ident, kind, path in declarations:
        if kind != 4:
            continue
        if path.suffix.lower() not in ('.json', '.tmj'):
            raise ValueError(f'Console Tiled maps require JSON/TMJ: {path}')
        doc = json.loads(path.read_text(encoding='utf-8-sig'))
        if doc.get('infinite') or doc.get('orientation', 'orthogonal') != 'orthogonal':
            raise ValueError(f'Console maps must be finite and orthogonal: {path}')
        width, height = int(doc['width']), int(doc['height'])
        tw, th = int(doc['tilewidth']), int(doc['tileheight'])
        if not (0 < width <= 512 and 0 < height <= 512 and 0 < tw <= 64 and 0 < th <= 64):
            raise ValueError(f'Console map dimensions exceed limits: {path}')
        gids, solid_gids = {}, set()
        for entry in doc.get('tilesets', []):
            first = int(entry['firstgid'])
            ts_path = resolve(path, entry['source']) if 'source' in entry else path
            ts = json.loads(ts_path.read_text(encoding='utf-8-sig')) if 'source' in entry else entry
            if int(ts['tilewidth']) != tw or int(ts['tileheight']) != th or ts.get('tileoffset', {}).get('x', 0) or ts.get('tileoffset', {}).get('y', 0):
                raise ValueError('Mixed tile sizes and tile offsets are not supported.')
            if any(tile.get('animation') for tile in ts.get('tiles', [])):
                raise ValueError('Animated Tiled tiles require a runtime animation pipeline.')
            sheet = load_image(resolve(ts_path, ts['image']))
            margin, spacing = int(ts.get('margin', 0)), int(ts.get('spacing', 0))
            columns = int(ts.get('columns', (len(sheet[0]) - 2*margin + spacing) // (tw + spacing)))
            count_tiles = int(ts.get('tilecount', columns * ((len(sheet) - 2*margin + spacing) // (th + spacing))))
            explicit_solid = {tile['id']: bool(prop.get('value')) for tile in ts.get('tiles', [])
                              for prop in tile.get('properties', []) if prop.get('name') == 'solid'}
            for tile in range(count_tiles):
                x, y = margin + (tile % columns)*(tw+spacing), margin + (tile // columns)*(th+spacing)
                if y+th > len(sheet) or x+tw > len(sheet[0]):
                    raise ValueError('Tileset rectangle outside its image.')
                gids[first+tile] = image([row[x:x+tw] for row in sheet[y:y+th]]) + 1
                if explicit_solid.get(tile, not bool(explicit_solid)):
                    solid_gids.add(first + tile)
        if script_tiles is None and gids:
            script_tiles = [0] * (max(gids) + 1)
            for gid, image_index in gids.items():
                script_tiles[gid] = image_index - 1
        cells, solid = [], [0] * (width * height)
        layer_count = 0
        for layer in doc.get('layers', []):
            if not layer.get('visible', True) or layer.get('type') == 'objectgroup':
                # Object layers are editor metadata; entities come from P-code.
                continue
            if layer.get('type') != 'tilelayer' or layer.get('encoding') or layer.get('compression') or layer.get('opacity', 1) != 1:
                raise ValueError('Console maps require visible uncompressed tile layers at full opacity.')
            if layer.get('offsetx', 0) or layer.get('offsety', 0) or layer.get('x', 0) or layer.get('y', 0):
                raise ValueError('Map layer offsets are not supported.')
            raw = layer['data']
            if len(raw) != width * height:
                raise ValueError('Map layer dimensions do not match map.')
            converted = []
            for index, gid in enumerate(raw):
                flags, number = gid & 0xe0000000, gid & 0x1fffffff
                if flags & 0x20000000 and tw != th:
                    raise ValueError('Diagonal flips require square tiles.')
                if number and number not in gids:
                    raise ValueError(f'Unknown Tiled gid: {number}')
                native_image = gids.get(number, 0)
                if native_image and flags & 0x20000000:
                    original = images[native_image-1]
                    def color(p):
                        return ((p >> 11) << 3, ((p >> 6) & 31) << 3, ((p >> 1) & 31) << 3, 255 if p & 1 else 0)
                    transposed = [[color(original['pixels'][x*tw+y]) for x in range(tw)] for y in range(th)]
                    native_image = image(transposed) + 1
                    flags &= ~0x20000000
                converted.append(flags | native_image)
                if number in solid_gids:
                    solid[index] = 1
            cells.extend(converted)
            layer_count += 1
        if layer_count == 0 or layer_count > 8:
            raise ValueError('Console maps require 1 to 8 tile layers.')
        maps.append({'id': ident, 'width': width, 'height': height, 'tw': tw, 'th': th,
                     'layers': layer_count, 'cells': cells, 'solid': solid})

    native_map_images = []
    if native_maps:
        if len(maps) > 2:
            raise ValueError('Native platform ports support at most two maps')
        sky = rgba16((88, 176, 248, 255))
        for m in maps:
            if (m['width'], m['height'], m['tw'], m['th'], m['layers']) != (40, 15, 16, 16, 1):
                raise ValueError('Native platform maps must be 40x15 cells of 16px with one layer')
            pixels = [sky] * (640 * 240)
            for cell, value in enumerate(m['cells']):
                ident = value & 0xffffff
                if not ident:
                    continue
                tile = images[ident - 1]; tx, ty = cell % 40 * 16, cell // 40 * 16
                for y in range(16):
                    for x in range(16):
                        sx, sy = (15 - x if value & 0x80000000 else x), (15 - y if value & 0x40000000 else y)
                        color = tile['pixels'][sy * 16 + sx]
                        if color & 1:
                            pixels[(ty + y) * 640 + tx + x] = color
            native_map_images.append(len(images))
            images.append({'width': 640, 'height': 240, 'pixels': pixels})

    if port in ('atarist', 'amiga', 'x68000', 'cdi'):
        return _write_atarist_assets(declarations, project, images, assets, maps,
                                     native_map_images, script_tiles, source, platform=port)
    if port == 'pc88':
        return _write_pc88_assets(declarations, project, images, assets, maps,
                                  native_map_images, script_tiles, source)
    if port == 'astrocade':
        return _write_astrocade_assets(declarations, project, images, assets, maps,
                                       native_map_images, script_tiles, source)

    native_tile = 1
    native_tile_maps = None
    if port in ('neogeo', 'neogeocd'):
        if any(item['height'] > 512 for item in images):
            raise ValueError('Neo Geo images cannot exceed one 32-tile hardware strip vertically (512 pixels).')
        from pack_neogeo import crom_images
        _, _, native_tile_maps = crom_images(images, include_maps=True)
        if len(images) > 254 or max((max(mapping, default=0) for mapping in native_tile_maps), default=0) >= 65536:
            raise ValueError('Neo Geo assets exceed 65536 native tiles or 254 image palettes.')
    for index, item in enumerate(images):
        if port in ('neogeo', 'neogeocd') and item['height'] > 512:
            raise ValueError('Neo Geo images cannot exceed one 32-tile hardware strip vertically (512 pixels).')
        if native_tile_maps is not None:
            item['native_tile_map'] = native_tile_maps[index]
            item['native_tile'] = native_tile_maps[index][0] if native_tile_maps[index] else 1
        else:
            item['native_tile'] = native_tile
            native_tile += ((item['width'] + 15) // 16) * ((item['height'] + 15) // 16)
        item['native_palette'] = index + 1
    memory = (sum(len(item['pixels']) * 2 for item in images) +
              sum(len(mapping) * 2 for mapping in (native_tile_maps or [])) +
              sum(len(m['cells']) * 4 + len(m['solid']) for m in maps))
    limit = 1024*1024 if port in ('jaguar', 'saturn') else 8*1024*1024
    if memory > limit:
        raise ValueError(f'{port} graphics exceed the {limit}-byte asset budget.')
    lines = ['#pragma once', '#include "' + os.path.relpath(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project).replace('\\', '/') + '"']
    disc = port == 'dreamcast'
    blob = bytearray()
    offsets = {}
    if disc:
        lines += ['#include <stdio.h>', '#include <stdlib.h>', 'static unsigned char *console_disc_graphics;']
    def array(name, values, ctype, aligned=False):
        if disc:
            blob.extend(bytes((-len(blob)) % 8))
            offsets[name] = len(blob)
            fmt = {'uint8_t': 'B', 'uint16_t': 'H', 'uint32_t': 'I'}[ctype]
            blob.extend(struct.pack('<' + str(len(values)) + fmt, *values))
            return
        alignment=' __attribute__((aligned(8)))' if aligned and port != '3do' else ''
        lines.append(f'static const {ctype} {name}[]{alignment} = {{')
        lines.extend('    ' + ','.join(str(v) for v in values[i:i+24]) + ',' for i in range(0, len(values), 24))
        lines.append('};')
    for i, item in enumerate(images):
        if disc:
            array(f'pixels_{i}', item['pixels'], 'uint16_t')
            continue
        lines.append('#ifdef MACONDO_JAGUAR')
        # Reserve native green's least significant bit as an opaque marker;
        # zero is the hardware blitter's transparent comparison pattern.
        native=[((p&0xf800)|((p&0x3e)<<5)|((p&0x7c0)>>5)|1) if p&1 else 0 for p in item['pixels']]
        array(f'pixels_{i}', native, 'uint16_t', True)
        lines.append(f'#define PIXELS_{i} pixels_{i}')
        if i in native_map_images:
            lines.append('#elif defined(MACONDO_NATIVE_SATURN)')
            bgr = [0x8000 | ((p >> 11) & 31) | (((p >> 6) & 31) << 5) | (((p >> 1) & 31) << 10) for p in item['pixels']]
            array(f'pixels_{i}', bgr, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
            lines.append('#elif defined(MACONDO_NATIVE_MSDOS) || defined(MACONDO_NATIVE_PORTMASTER) || defined(MACONDO_NATIVE_WASM) || '
                         'defined(MACONDO_NATIVE_GAMECUBE) || defined(MACONDO_NATIVE_WII) || defined(MACONDO_NATIVE_3DS) || '
                         'defined(MACONDO_NATIVE_SWITCH) || defined(MACONDO_NATIVE_XBOX) || defined(MACONDO_NATIVE_ANDROID) || '
                         'defined(MACONDO_NATIVE_NGAGE) || defined(MACONDO_NATIVE_VITA) || defined(MACONDO_NATIVE_PLAYDATE) || '
                         'defined(MACONDO_NATIVE_GW_STM32) || defined(MACONDO_NATIVE_NEOGEOCD) || defined(MACONDO_NATIVE_SEGACD) || '
                         'defined(MACONDO_NATIVE_ATARIST) || defined(MACONDO_NATIVE_SEGA32X)')
            rgb565 = [((p >> 11) << 11) | (((p >> 6) & 31) << 6) | (((p >> 6) & 1) << 5) | ((p >> 1) & 31) for p in item['pixels']]
            array(f'pixels_{i}', rgb565, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
            lines.append('#elif defined(MACONDO_NATIVE_NDS) || defined(MACONDO_NATIVE_PS2) || defined(MACONDO_NATIVE_PSP)')
            bgr555 = [0x8000 | ((p >> 11) & 31) | (((p >> 6) & 31) << 5) | (((p >> 1) & 31) << 10) for p in item['pixels']]
            array(f'pixels_{i}', bgr555, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
        if port == 'fmtowns':
            lines.append('#elif defined(MACONDO_NATIVE_FMTOWNS)')
            grb555 = [((0x8000 | (((p >> 6) & 31) << 10) | ((p >> 11) << 5) | ((p >> 1) & 31))
                       if (p & 1) else 0) for p in item['pixels']]
            array(f'pixels_{i}', grb555, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
        lines.append('#elif !defined(MACONDO_NEOGEO)')
        array(f'pixels_{i}', item['pixels'], 'uint16_t', True)
        lines.append(f'#define PIXELS_{i} pixels_{i}\n#else\n#define PIXELS_{i} NULL\n#endif')
    if native_maps:
        array('console_native_map_image', native_map_images or [0], 'uint16_t')
    if native_tile_maps is not None:
        for i, tile_map in enumerate(native_tile_maps):
            array(f'native_tile_map_{i}', tile_map, 'uint16_t')
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('static ' + ('' if disc else 'const ') + 'ConsoleImage console_images[] = {')
    for i, item in enumerate(images):
        pixels = 'NULL' if disc else f'PIXELS_{i}'
        tile_map = f'native_tile_map_{i}' if native_tile_maps is not None else 'NULL'
        lines.append(f'    {{{item["width"]},{item["height"]},{pixels},'
                     f'{item["native_tile"]},{item["native_palette"]},{tile_map}}},')
    lines += ['    {0,0,NULL,0,0,NULL}', '};']
    from console_colors import quantize
    lines.append('static const uint16_t console_native_palettes[][16] = {')
    lines.append('    {0,65535,0,0,0,0,0,0,0,0,0,0,0,0,0,0},')
    for item in images:
        palette, _ = quantize(item['pixels'])
        lines.append('    {' + ','.join(str(c) for c in palette) + '},')
    lines.append('};')
    lines.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('static const uint16_t console_script_tiles[] = {' +
                 ','.join(str(v) for v in (script_tiles or [0])) + '};')
    for i, asset in enumerate(assets):
        if asset['advances']:
            array(f'advances_{i}', asset['advances'], 'uint8_t')
    lines += [f'#define CONSOLE_ASSET_COUNT {len(assets)}', 'static ' + ('' if disc else 'const ') + 'ConsoleAsset console_assets[] = {']
    lines.extend(f'    {{{a["id"]},{a["type"]},{a["image"]},' + (f'advances_{i}' if a['advances'] and not disc else 'NULL') + '},' for i, a in enumerate(assets))
    lines += ['    {0,0,0,NULL}', '};']
    for i, m in enumerate(maps):
        array(f'cells_{i}', m['cells'], 'uint32_t')
        array(f'solid_{i}', m['solid'], 'uint8_t')
    lines += [f'#define CONSOLE_MAP_COUNT {len(maps)}', 'static ' + ('' if disc else 'const ') + 'ConsoleMap console_maps[] = {']
    lines.extend(f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},{m["layers"]},' + ('NULL,NULL' if disc else f'cells_{i},solid_{i}') + '},' for i, m in enumerate(maps))
    lines += ['    {0,0,0,0,0,0,NULL,NULL}', '};', '']
    if disc:
        resources = project / 'disc/ASSETS'
        resources.mkdir(parents=True, exist_ok=True)
        (resources / 'GRAPHICS.BIN').write_bytes(blob)
        lines += ['static int console_disc_graphics_init(void) {',
                  '    FILE *file = fopen("/cd/ASSETS/GRAPHICS.BIN", "rb");',
                  '    if (!file) return 0;',
                  f'    console_disc_graphics = malloc({max(1, len(blob))}u);',
                  f'    if (!console_disc_graphics || fread(console_disc_graphics, 1, {len(blob)}u, file) != {len(blob)}u) {{ fclose(file); free(console_disc_graphics); console_disc_graphics = NULL; return 0; }}',
                  '    fclose(file);']
        lines += [f'    console_images[{i}].pixels = (const uint16_t *)(console_disc_graphics + {offsets[f"pixels_{i}"]}u);' for i in range(len(images))]
        lines += [f'    console_assets[{i}].advances = console_disc_graphics + {offsets[f"advances_{i}"]}u;' for i, a in enumerate(assets) if a['advances']]
        for i in range(len(maps)):
            lines += [f'    console_maps[{i}].cells = (const uint32_t *)(console_disc_graphics + {offsets[f"cells_{i}"]}u);',
                      f'    console_maps[{i}].solid = console_disc_graphics + {offsets[f"solid_{i}"]}u;']
        lines += ['    return 1;', '}']
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(declarations, project, port,
                                             Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
                                             source)
    payload = {'images': images, 'assets': assets, 'maps': len(maps), 'unsupported_audio': unsupported,
               'graphics_bytes': memory, 'audio_bytes': audio_bytes}
    (project / 'console_assets.json').write_text(json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload
