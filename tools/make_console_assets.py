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
                                           'ps2', 'psp', 'xbox', 'android') and kind == 1 and (len(rows) != 16 or any(len(row) != 16 for row in rows)):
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

    native_tile = 1
    native_tile_maps = None
    if port == 'neogeo':
        if any(item['height'] > 512 for item in images):
            raise ValueError('Neo Geo images cannot exceed one 32-tile hardware strip vertically (512 pixels).')
        from pack_neogeo import crom_images
        _, _, native_tile_maps = crom_images(images, include_maps=True)
        if len(images) > 254 or max((max(mapping, default=0) for mapping in native_tile_maps), default=0) >= 65536:
            raise ValueError('Neo Geo assets exceed 65536 native tiles or 254 image palettes.')
    for index, item in enumerate(images):
        if port == 'neogeo' and item['height'] > 512:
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
        alignment=' __attribute__((aligned(8)))' if aligned else ''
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
                         'defined(MACONDO_NATIVE_SWITCH) || defined(MACONDO_NATIVE_XBOX) || defined(MACONDO_NATIVE_ANDROID)')
            rgb565 = [((p >> 11) << 11) | (((p >> 6) & 31) << 6) | (((p >> 6) & 1) << 5) | ((p >> 1) & 31) for p in item['pixels']]
            array(f'pixels_{i}', rgb565, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
            lines.append('#elif defined(MACONDO_NATIVE_NDS) || defined(MACONDO_NATIVE_PS2) || defined(MACONDO_NATIVE_PSP)')
            bgr555 = [0x8000 | ((p >> 11) & 31) | (((p >> 6) & 31) << 5) | (((p >> 1) & 31) << 10) for p in item['pixels']]
            array(f'pixels_{i}', bgr555, 'uint16_t', True)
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
    unsupported, audio_bytes = compile_audio(declarations, project, port, Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h')
    payload = {'images': images, 'assets': assets, 'maps': len(maps), 'unsupported_audio': unsupported,
               'graphics_bytes': memory, 'audio_bytes': audio_bytes}
    (project / 'console_assets.json').write_text(json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload
