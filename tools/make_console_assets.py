# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compile BMP/PNG sprites, TrueType fonts and finite orthogonal Tiled maps."""
import json
import os
from pathlib import Path
import struct

from make_ps1_graphics_header import read_png, raster_font
from make_platform_animations import read_bmp
from pack_rom_resources import resolve
from video_to_macondo import (MACOVIDEO_EXTENSION, MPEG_EXTENSIONS,
                              PROFILES as VIDEO_PROFILES, VIDEO_EXTENSIONS,
                              decode_to_macovideo, encode_mvid_from_macovideo,
                              port_profile, prepare_mpeg1_for_port,
                              read_macovideo)

HOSTED_EXTERNAL_PORTS = (
    'android', 'portmaster', 'xbox', 'psp',
    'switch', '3ds', 'vita', 'nds', 'ps3',
    'gamecube', 'wii', 'xbox360', 'msdos', 'wasm',
)
FREESTANDING_CD_EXTERNAL_PORTS = ('fmtowns', '3do', 'pippin', 'pcfx', 'gp32', 'playdate', 'ngage', 'cdi', 'cd32')
EXTERNAL_ASSET_PORTS = (
    'dreamcast', 'ps2', 'saturn',
    *HOSTED_EXTERNAL_PORTS,
    *FREESTANDING_CD_EXTERNAL_PORTS,
)
BIG_ENDIAN_EXTERNAL_PORTS = ('ps3', '3do', 'pippin', 'gamecube', 'wii', 'xbox360', 'cdi', 'cd32', 'saturn')
_RGB565_MAP_PORTS = (
    'dreamcast', 'android', 'portmaster', 'xbox', 'switch', '3ds', 'vita',
    'gamecube', 'wii', 'xbox360', 'msdos', 'wasm',
)
_BGR555_MAP_PORTS = ('ps2', 'psp', 'nds')

MPEG_VIDEO_PORTS = ('dreamcast', 'ps2', 'psp', 'xbox', 'gamecube', 'wii', '3ds',
                    'switch', 'android', 'xbox360', 'ps3', 'vita',
                    'portmaster', 'wasm', 'msdos')
_INCBIN_VIDEO_PORTS = ()
VIDEO_SUFFIXES = VIDEO_EXTENSIONS | {MACOVIDEO_EXTENSION, '.mvid'}


def _write_video_header(project, entries, port=None):
    lines = ['#pragma once', '#include <stdint.h>',
             '#include "' + _include_path(
                 Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
                 project) + '"', '']
    for entry in entries:
        if entry['external']:
            continue
        data = entry['data']
        if port in (*_INCBIN_VIDEO_PORTS, 'msdos') and len(data) > 131072:
            bin_path = (Path(project) / f'video_{entry["id"]}.bin').resolve()
            bin_path.write_bytes(data)
            inc = bin_path.as_posix().replace('"', '\\"')
            sym = f'_console_video_data_{entry["id"]}' if port == 'msdos' else f'console_video_data_{entry["id"]}'
            sec = '.data' if port == 'msdos' else '.rodata'
            end_sec = '.text' if port == 'msdos' else '.previous'
            lines += [
                f'extern const uint8_t console_video_data_{entry["id"]}[];',
                '__asm__(',
                f'    ".section {sec}\\n"',
                '    ".balign 16\\n"',
                f'    "{sym}:\\n"',
                f'    ".incbin \\"{inc}\\"\\n"',
                f'    "{end_sec}\\n"',
                ');',
                '',
            ]
            continue
        lines.append(f'static const uint8_t console_video_data_{entry["id"]}[] = {{')
        lines.extend('    ' + ','.join(f'0x{value:02x}' for value in data[i:i + 16]) + ','
                     for i in range(0, len(data), 16))
        lines += ['};', '']
    lines.append(f'#define CONSOLE_VIDEO_COUNT {len(entries)}')
    if not entries:
        lines += ['static const ConsoleVideo console_videos[1] = {{0,0,0,0,0,0}};', '']
    else:
        lines.append('static const ConsoleVideo console_videos[] = {')
        for entry in entries:
            data = 'NULL' if entry['external'] else f'console_video_data_{entry["id"]}'
            path = 'NULL' if not entry['path'] else json.dumps(entry['path'])
            lines.append(f'    {{{entry["id"]},{1 if entry["external"] else 0},0,'
                         f'{entry["size"]}u,{data},{path}}},')
        lines += ['};', '']
    (project / 'game_console_videos.h').write_text('\n'.join(lines), encoding='ascii')
    return len(entries)


def _include_path(target, project):
    try:
        return os.path.relpath(target, project).replace('\\', '/')
    except ValueError:
        return Path(target).resolve().as_posix()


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


SUPRACAN_MAX_MAP_TILES = 511      # tiles 0x400-0x5FF (0x600+ hold the hardware sprites), tile 0 empty


def _supracan_map_tiles(images, native_map_images, color_map):
    """Cut each pre-rendered 640x240 map into deduplicated 8x8 4bpp VDP tiles.

    Tiles use the UM6618 layout (32 bytes, 4 bytes per row, leftmost pixel in
    the high nibble). Tile 0 is the empty (transparent) tile. A map whose
    unique tile count does not fit in one bank gets count 0 and the backend
    falls back to the software canvas for it.
    """
    # console_images is static in every translation unit that includes the
    # header, so the backend recognises a map image by size plus an FNV-1a
    # signature of every 16th packed byte instead of by pointer.
    out = ['typedef struct { uint16_t image, tiles, cols, rows; uint32_t signature;'
           ' const uint8_t *pixels; const uint16_t *cells; } SupracanMapTiles;']
    entries = []
    for map_index, image_index in enumerate(native_map_images):
        item = images[image_index]
        width, height, pixels = item['width'], item['height'], item['pixels']
        cols, rows = width // 8, height // 8
        stride = (width + 1) // 2
        packed = bytearray(stride * height)
        for y in range(height):
            for x in range(width):
                pixel = pixels[y * width + x]
                color = color_map[pixel] if pixel & 1 else 0
                packed[y * stride + (x >> 1)] |= color << (0 if x & 1 else 4)
        signature = 2166136261
        for i in range(0, len(packed), 16):
            signature = ((signature ^ packed[i]) * 16777619) & 0xFFFFFFFF
        lookup = {bytes(32): 0}
        tiles = [bytes(32)]
        cells = []
        for ty in range(rows):
            for tx in range(cols):
                data = bytearray(32)
                for py in range(8):
                    row = pixels[(ty * 8 + py) * width + tx * 8:(ty * 8 + py) * width + tx * 8 + 8]
                    for px, pixel in enumerate(row):
                        color = color_map[pixel] if pixel & 1 else 0
                        data[py * 4 + (px >> 1)] |= color << (0 if px & 1 else 4)
                key = bytes(data)
                if key not in lookup:
                    lookup[key] = len(tiles)
                    tiles.append(key)
                cells.append(lookup[key])
        if len(tiles) - 1 > SUPRACAN_MAX_MAP_TILES:
            entries.append(f'    {{{image_index},0,{cols},{rows},0x{signature:08x}u,NULL,NULL}},')
            continue
        blob = b''.join(tiles)
        out.append(f'static const uint8_t supracan_map_pixels_{map_index}[] __attribute__((aligned(4))) = {{')
        out.extend('    ' + ','.join(str(v) for v in blob[i:i + 32]) + ','
                   for i in range(0, len(blob), 32))
        out.append('};')
        out.append(f'static const uint16_t supracan_map_cells_{map_index}[] = {{')
        out.extend('    ' + ','.join(str(v) for v in cells[i:i + 40]) + ','
                   for i in range(0, len(cells), 40))
        out.append('};')
        entries.append(f'    {{{image_index},{len(tiles)},{cols},{rows},0x{signature:08x}u,'
                       f'supracan_map_pixels_{map_index},supracan_map_cells_{map_index}}},')
    out.append(f'#define SUPRACAN_MAP_TILESETS {len(entries)}')
    out.append('static const SupracanMapTiles supracan_map_tiles[] = {')
    out.extend(entries)
    out.append('    {0,0,0,0,0,NULL,NULL}')
    out.append('};')
    return out


def _write_atarist_assets(declarations, project, images, assets, maps, native_map_images,
                          script_tiles, source=None, platform='atarist', external_assets=False,
                          endian='>'):
    """Emit compact 4bpp nibble-packed assets for the Atari ST Shifter.

    The ST shows 16 palette indices in 4 bitplanes, so storing 16-bit RGBA
    pixels would waste RAM and floppy bandwidth. All images share one palette
    (index 0 transparent/black, index 15 white for the diagnostic font), and
    each image becomes width*height/2 bytes (low nibble = even x).
    """
    from collections import Counter
    counts = Counter()
    # Area-aware weighting (tot**0.45) balances large backgrounds (sky, Mode 7
    # floor) with small sprites (karts, gem, spinner) so tiny highlights cannot
    # crowd out sky gradients while hero sprite colors stay represented.
    weighted = Counter()
    for item in images:
        ic = Counter(pixel for pixel in item['pixels'] if pixel & 1)
        total = sum(ic.values())
        if not total:
            continue
        counts.update(ic)
        img_w = total ** 0.45
        for px_val, cnt in ic.items():
            weighted[px_val] += img_w * (cnt / total)

    def channels(pixel):
        return pixel >> 11, (pixel >> 6) & 31, (pixel >> 1) & 31

    def pdist2(a, b):
        # Redmean perceptual distance in 5-bit RGB space so cyan/blue sky bands
        # do not collapse onto neutral gray.
        r1, g1, b1 = a
        r2, g2, b2 = b
        rm = (r1 + r2) * 0.5
        return (2.0 + rm / 32.0) * (r1 - r2) ** 2 + 4.0 * (g1 - g2) ** 2 + (2.0 + (31.0 - rm) / 32.0) * (b1 - b2) ** 2

    items = [(channels(v), w) for v, w in sorted(weighted.items())]
    white_rgb = (31.0, 31.0, 31.0)
    # Seed 14 entries by maximum weighted perceptual error reduction, keeping
    # index 15 anchored to white for the diagnostic font, then refine with Lloyd.
    centers = [white_rgb]
    while len(centers) < 15 and items:
        best_c, best_gain = None, -1.0
        for rgb, w in items:
            d = min(pdist2(rgb, c) for c in centers)
            gain = w * d
            if gain > best_gain:
                best_gain = gain
                best_c = rgb
        if best_c is None or best_gain <= 0.0:
            break
        centers.append(best_c)
    if len(centers) > 1:
        for _ in range(8):
            sums = [[0.0, 0.0, 0.0, 0.0] for _ in range(len(centers))]
            for rgb, w in items:
                bi = min(range(len(centers)), key=lambda i: pdist2(rgb, centers[i]))
                s = sums[bi]
                s[0] += rgb[0] * w
                s[1] += rgb[1] * w
                s[2] += rgb[2] * w
                s[3] += w
            for i in range(1, len(centers)):
                if sums[i][3] > 0.0:
                    centers[i] = (sums[i][0] / sums[i][3],
                                  sums[i][1] / sums[i][3],
                                  sums[i][2] / sums[i][3])
    colors = []
    for c in centers[1:]:
        r = max(0, min(31, int(round(c[0]))))
        g = max(0, min(31, int(round(c[1]))))
        b = max(0, min(31, int(round(c[2]))))
        colors.append((r << 11) | (g << 6) | (b << 1) | 1)
    white = 0xFFFF
    palette_rgba = [0] + colors + [0] * (14 - len(colors)) + [white]
    candidates = list(range(1, len(colors) + 1)) + [15]
    palette_rgb = [channels(palette_rgba[i]) for i in range(16)]
    color_map = {}
    for value in counts:
        rgb = channels(value)
        best = candidates[0]
        best_distance = None
        for index in candidates:
            distance = pdist2(rgb, palette_rgb[index])
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        color_map[value] = best

    def palette_word(pixel):
        r, g, b = channels(pixel)
        if not (pixel & 1):
            return 0
        if platform in ('amiga', 'cd32'):
            r4, g4, b4 = (r * 15 + 15) // 31, (g * 15 + 15) // 31, (b * 15 + 15) // 31
            return (r4 << 8) | (g4 << 4) | b4
        if platform == 'x68000':
            return (g << 11) | (r << 6) | (b << 1)
        if platform == 'cdi':
            return (r << 10) | (g << 5) | b
        if platform == 'supracan':
            return (b << 10) | (g << 5) | r          # UM6618 palette RAM: xBGR555
        r3, g3, b3 = (r * 7 + 15) // 31, (g * 7 + 15) // 31, (b * 7 + 15) // 31
        return (r3 << 8) | (g3 << 4) | b3

    palette_st = [palette_word(p) for p in palette_rgba]
    palette_st[0] = 0
    palette_st[15] = {'amiga': 0x0FFF, 'cd32': 0x0FFF, 'x68000': 0xFFFE, 'cdi': 0x7FFF,
                      'supracan': 0x7FFF}.get(platform, 0x0777)
    palette_name = {'amiga': 'console_amiga_palette', 'cd32': 'console_amiga_palette',
                    'x68000': 'console_x68000_palette',
                    'cdi': 'console_cdi_palette', 'supracan': 'console_supracan_palette'}.get(
        platform, 'console_atarist_palette')
    # The Super A'Can VDP stores 4bpp tiles with the leftmost pixel in the
    # high nibble; every other 4bpp port keeps it in the low nibble.
    high_first = platform == 'supracan'
    disc = platform in ('cdi', 'cd32') or bool(external_assets)
    blob = bytearray()
    offsets = {}
    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
    if disc:
        lines += ['extern void *macondo_asset_alloc(unsigned size);',
                  'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                  'static unsigned char *console_disc_graphics;']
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
                if bool(x & 1) != high_first:
                    packed[base + (x >> 1)] |= color << 4
                else:
                    packed[base + (x >> 1)] |= color
        item['native_tile'] = item.get('world_shift', 0) if item.get('world_shift') else full_tile
        full_tile += ((width + 15) // 16) * ((height + 15) // 16)
        item['native_palette'] = index + 1
        name = f'pixels_{index}'
        if disc:
            blob.extend(bytes((-len(blob)) % 4))
            offsets[name] = len(blob)
            blob.extend(packed)
        else:
            attr = '' if platform == 'cdi' else ' __attribute__((aligned(4)))'
            lines.append(f'static const uint8_t {name}[]{attr} = {{')
            for offset in range(0, len(packed), 32):
                lines.append('    ' + ','.join(str(value) for value in packed[offset:offset + 32]) + ',')
            lines.append('};')
        data_arrays.append(name)
        total_bytes += len(packed)

    lines.append('static const uint16_t console_native_map_image[] = {' +
                 ','.join(str(value) for value in (native_map_images or [0])) + '};')
    if platform == 'supracan':
        lines.extend(_supracan_map_tiles(images, native_map_images or [], color_map))
    lines.append(f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}')
    lines.append('static const uint16_t console_script_tiles[] = {' +
                 ','.join(str(value) for value in (script_tiles or [0])) + '};')
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('static ' + ('' if disc else 'const ') + 'ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        px = 'NULL' if disc else f'(const uint16_t*)(const void*){data_arrays[index]}'
        lines.append(
            f'    {{{item["width"]},{item["height"]},{px},'
            f'{item["native_tile"]},{item["native_palette"]},NULL}},')
    lines += ['    {0,0,NULL,0,0,NULL}', '};']
    for index, asset in enumerate(assets):
        if asset['advances']:
            values = asset['advances']
            if disc:
                blob.extend(bytes((-len(blob)) % 4))
                offsets[f'advances_{index}'] = len(blob)
                blob.extend(struct.pack('>' + str(len(values)) + 'B', *values))
            else:
                lines.append(f'static const uint8_t advances_{index}[] = {{')
                lines.extend('    ' + ','.join(str(v) for v in values[i:i + 24]) + ','
                             for i in range(0, len(values), 24))
                lines.append('};')
    lines += [f'#define CONSOLE_ASSET_COUNT {len(assets)}',
              'static ' + ('' if disc else 'const ') + 'ConsoleAsset console_assets[] = {']
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] and not disc else 'NULL'
        lines.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    lines += ['    {0,0,0,NULL}', '};']
    for index, tilemap in enumerate(maps):
        for label, values, ctype in (('cells', tilemap['cells'], 'uint32_t'),
                                     ('solid', tilemap['solid'], 'uint8_t')):
            if disc:
                blob.extend(bytes((-len(blob)) % 4))
                offsets[f'{label}_{index}'] = len(blob)
                fmt = 'I' if ctype == 'uint32_t' else 'B'
                blob.extend(struct.pack(endian + str(len(values)) + fmt, *values))
            else:
                lines.append(f'static const {ctype} {label}_{index}[] = {{')
                wrap = 24 if ctype == 'uint8_t' else 12
                lines.extend('    ' + ','.join(str(v) for v in values[i:i + wrap]) + ','
                             for i in range(0, len(values), wrap))
                lines.append('};')
    lines += [f'#define CONSOLE_MAP_COUNT {len(maps)}',
              'static ' + ('' if disc else 'const ') + 'ConsoleMap console_maps[] = {']
    for index, tilemap in enumerate(maps):
        c_ptr = 'NULL,NULL' if disc else f'cells_{index},solid_{index}'
        lines.append(
            f'    {{{tilemap["id"]},{tilemap["width"]},{tilemap["height"]},'
            f'{tilemap["tw"]},{tilemap["th"]},{tilemap["layers"]},{c_ptr}}},')
    lines += ['    {0,0,0,0,0,0,NULL,NULL}', '};', '']
    if disc:
        cd_dir = project / 'cd'
        cd_dir.mkdir(parents=True, exist_ok=True)
        (cd_dir / 'GRAPHICS.BIN').write_bytes(blob)
        lines += ['static int console_disc_graphics_init(void) {',
                  f'    unsigned size = {len(blob)}u;',
                  '    if (size == 0u) return 1;',
                  '    console_disc_graphics = (unsigned char *)macondo_asset_alloc(size);',
                  '    if (!console_disc_graphics) return 0;',
                  '    if (!macondo_asset_read_file("GRAPHICS.BIN", console_disc_graphics, size)) { console_disc_graphics = NULL; return 0; }']
        for index in range(len(images)):
            lines.append(f'    console_images[{index}].pixels = (const uint16_t *)(const void *)(console_disc_graphics + {offsets[f"pixels_{index}"]}u);')
        for index, asset in enumerate(assets):
            if asset['advances']:
                lines.append(f'    console_assets[{index}].advances = console_disc_graphics + {offsets[f"advances_{index}"]}u;')
        for index in range(len(maps)):
            lines.append(f'    console_maps[{index}].cells = (const uint32_t *)(const void *)(console_disc_graphics + {offsets[f"cells_{index}"]}u);')
            lines.append(f'    console_maps[{index}].solid = console_disc_graphics + {offsets[f"solid_{index}"]}u;')
        lines += ['    return 1;', '}', '']
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'amiga' if platform == 'supracan' else platform,
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source, disc=disc, endian=endian)
    payload = {'images': images, 'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': f'{platform}-4bpp',
               'asset_storage': 'disc' if disc else 'rom'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def _write_pc88_assets(declarations, project, images, assets, maps, native_map_images,
                       script_tiles, source=None, external_assets=False):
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
    img_offsets = [0xFFFFFFFF] * len(images)
    gfx_blob = bytearray()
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
        if external_assets:
            img_offsets[index] = len(gfx_blob)
            gfx_blob.extend(raw)
            data_names[index] = '(const uint8_t *)1'
        else:
            name = f'pc88_img_{index}'
            data_names[index] = name
            defs.append(f'const uint8_t {name}[] = {{')
            for offset in range(0, len(raw), 24):
                defs.append('    ' + ','.join(str(v) for v in raw[offset:offset + 24]) + ',')
            defs.append('};')

    if external_assets:
        defs.append('const uint32_t pc88_image_off[] = {')
        for off in (img_offsets or [0xFFFFFFFF]):
            defs.append(f'    0x{off:08x}u,')
        defs.append('};')
    else:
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
    map_offsets = []
    map_lens = []
    for index, m in enumerate(maps):
        cells = map_cells[index] or [0]
        if external_assets:
            map_offsets.append(len(gfx_blob))
            map_lens.append(len(cells))
            gfx_blob.extend(bytes(cells))
        else:
            defs.append(f'static const uint8_t pc88_cells_{index}[{len(cells)}] = {{')
            defs.extend('    ' + ','.join(str(v) for v in cells[i:i + 24]) + ','
                        for i in range(0, len(cells), 24))
            defs.append('};')
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t solid_{index}[{len(solid)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in solid[i:i + 24]) + ','
                    for i in range(0, len(solid), 24))
        defs.append('};')
    if external_assets:
        defs.append('const uint32_t pc88_map_off[] = {')
        for off in (map_offsets or [0]):
            defs.append(f'    0x{off:08x}u,')
        defs.append('};')
        defs.append('const uint16_t pc88_map_len[] = {')
        for ln in (map_lens or [0]):
            defs.append(f'    {ln}u,')
        defs.append('};')
        cd_dir = project / 'cd'
        cd_dir.mkdir(parents=True, exist_ok=True)
        (cd_dir / 'GRAPHICS.BIN').write_bytes(bytes(gfx_blob))
    else:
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

    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
    lines.append(f'#define CONSOLE_PC88_SKY_COLOR {sky}')
    lines.append('extern const uint8_t pc88_rev8[256];')
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    if external_assets:
        lines.append('extern const uint32_t pc88_image_off[];')
    else:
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
    if external_assets:
        lines.append('extern const uint32_t pc88_map_off[];')
        lines.append('extern const uint16_t pc88_map_len[];')
        lines.append('static int console_disc_graphics_init(void) { return 1; }')
    else:
        lines.append('extern const uint8_t *const pc88_map_cells[];')
    lines.append('extern const ConsoleMap console_maps[];')
    lines.append('extern const uint16_t console_native_map_image[];')
    lines.append('')
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'pc88',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source, disc=external_assets)
    payload = {'images': [{'width': item['width'], 'height': item['height']}
                          for item in images],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported,
               'graphics_bytes': len(gfx_blob) if external_assets else total_bytes,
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

    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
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


def _write_loopy_assets(declarations, project, images, assets, maps, native_map_images,
                        script_tiles, source=None):
    """Emit 8bpp paletted assets for the Casio Loopy 256x224 bitmap layer.

    Index 0 is transparent/backdrop, index 1 is the diagnostic white used by
    text and the remaining entries are the project's opaque RGB555 colours.
    All pixels are stored as flat uint8_t rows in cartridge ROM; sprites and
    fonts are copied by the backend into a RAM canvas before DMA blitting it
    into a VDP bitmap page.
    """
    from collections import Counter
    counts = Counter()
    for item in images:
        counts.update(pixel for pixel in item['pixels'] if pixel & 1)

    def channels(pixel):
        return (pixel >> 11) & 31, (pixel >> 6) & 31, (pixel >> 1) & 31

    white = 0xFFFF
    colors = []
    for value, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if value == white:
            continue
        if len(colors) >= 254:
            break
        colors.append(value)
    color_map = {white: 1}
    exact = {value: index + 2 for index, value in enumerate(colors)}
    palette_rgb = [channels(value) for value in [white] + colors]
    for value in counts:
        if value in exact:
            color_map[value] = exact[value]
            continue
        rgb = channels(value)
        best, best_distance = 1, None
        for index, other in enumerate(palette_rgb, 1):
            distance = sum((a - b) ** 2 for a, b in zip(rgb, other))
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        color_map[value] = best

    palette_words = [0] * 256
    palette_words[1] = 0x7FFF
    for index, value in enumerate(colors):
        r, g, b = channels(value)
        palette_words[index + 2] = (r << 10) | (g << 5) | b

    defs = ['/* Generated Casio Loopy native assets. */',
            '#include "game_console_assets.h"', '',
            'const uint16_t console_loopy_palette[256] = {']
    for offset in range(0, 256, 16):
        defs.append('    ' + ','.join(str(value) for value in palette_words[offset:offset + 16]) + ',')
    defs += ['};', '']
    image_names = []
    total_bytes = 0
    for index, item in enumerate(images):
        width, height = item['width'], item['height']
        packed = bytearray(width * height)
        for pos, pixel in enumerate(item['pixels']):
            packed[pos] = 0 if not (pixel & 1) else color_map[pixel]
        name = f'loopy_img_{index}'
        image_names.append(name)
        defs.append(f'static const uint8_t {name}[] = {{')
        for offset in range(0, len(packed), 32):
            defs.append('    ' + ','.join(str(value) for value in packed[offset:offset + 32]) + ',')
        defs.append('};')
        total_bytes += len(packed)
    defs.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    defs.append('const ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        defs.append(f'    {{{item["width"]},{item["height"]},{image_names[index]},{item.get("world_shift", 0)},0,NULL}},')
    defs += ['    {0,0,NULL,0,0,NULL}', '};']
    defs.append('const uint16_t console_script_tiles[] = {' +
                ','.join(str(value) for value in (script_tiles or [0])) + '};')
    for index, asset in enumerate(assets):
        if asset['advances']:
            defs.append(f'static const uint8_t advances_{index}[] = {{')
            defs.extend('    ' + ','.join(str(v) for v in asset['advances'][i:i + 24]) + ','
                        for i in range(0, len(asset['advances']), 24))
            defs.append('};')
    defs.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    defs.append('const ConsoleAsset console_assets[] = {')
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] else 'NULL'
        defs.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    defs += ['    {0,0,0,NULL}', '};']
    for index, m in enumerate(maps):
        cells = m['cells'] or [0]
        defs.append(f'static const uint32_t cells_{index}[{len(cells)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in cells[i:i + 12]) + ','
                    for i in range(0, len(cells), 12))
        defs.append('};')
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t solid_{index}[{len(solid)}] = {{')
        defs.extend('    ' + ','.join(str(v) for v in solid[i:i + 24]) + ','
                    for i in range(0, len(solid), 24))
        defs.append('};')
    defs.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    if maps:
        defs.append('const ConsoleMap console_maps[] = {')
        for index, m in enumerate(maps):
            defs.append(
                f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
                f'{m["layers"]},cells_{index},solid_{index}}},')
        defs.append('    {0,0,0,0,0,0,NULL,NULL}')
        defs.append('};')
    else:
        defs.append('const ConsoleMap console_maps[] = { {0,0,0,0,0,0,NULL,NULL} };')
    defs.append('const uint16_t console_native_map_image[] = {' +
                ','.join(str(v) for v in (native_map_images or [0])) + '};')
    defs.append('')
    (project / 'game_console_assets.c').write_text('\n'.join(defs), encoding='utf-8')

    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
    lines.append('extern const uint16_t console_loopy_palette[256];')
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

    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'loopy',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': [{'width': item['width'], 'height': item['height']}
                          for item in images],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': 'loopy-8bpp'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def _write_coco_assets(declarations, project, images, assets, maps, native_map_images,
                       script_tiles, source=None):
    """Emit CoCo 3 160x192 4-colour GIME native assets.

    The runtime renders into a 2bpp framebuffer (four pixels per byte, most
    significant field = leftmost pixel, 40 bytes per row, 7,680 bytes total).
    Index 0 is the transparent/backdrop colour, index 1 is white and indices
    2/3 are the two highest-frequency opaque project colours (when maps are
    present, index 2 keeps the native sky colour).  Native 640x240 maps are
    not stored as bitmaps: only compact 1-byte tile cells (image index + H/V
    flip bits), their collision bytes and 16x16 tile images are emitted, so
    the runtime expands the 640x192 map into CoCo 3 RAM once per level.
    """
    from collections import Counter

    counts = Counter()
    for item in images:
        counts.update(pixel for pixel in item['pixels'] if pixel & 1)

    def channels(pixel):
        return (pixel >> 11) & 31, (pixel >> 6) & 31, (pixel >> 1) & 31

    def gime_color(pixel):
        r, g, b = channels(pixel)
        r2, g2, b2 = r >> 3, g >> 3, b >> 3
        return (((r2 & 2) << 4) | ((g2 & 2) << 3) | ((b2 & 2) << 2) |
                ((r2 & 1) << 2) | ((g2 & 1) << 1) | (b2 & 1))

    white = 0xFFFF
    sky = (11 << 11) | (22 << 6) | (31 << 1) | 1
    colors = []
    if native_map_images and sky in counts:
        colors.append(sky)
    for value, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if value == white or value in colors:
            continue
        if len(colors) >= 2:
            break
        colors.append(value)
    while len(colors) < 2:
        colors.append(0x0001)  # opaque black fallback, usually unused
    exact = {white: 1, colors[0]: 2, colors[1]: 3}
    palette_rgb = [(1, channels(white)), (2, channels(colors[0])), (3, channels(colors[1]))]

    def quantized(value):
        if value in exact:
            return exact[value]
        rgb = channels(value)
        best, best_distance = 1, None
        for index, other in palette_rgb:
            distance = sum((a - b) ** 2 for a, b in zip(rgb, other))
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        exact[value] = best
        return best

    color_map = {value: quantized(value) for value in counts}
    palette_codes = [0] * 16
    palette_codes[1] = gime_color(white)
    palette_codes[2] = gime_color(colors[0])
    palette_codes[3] = gime_color(colors[1])
    bg_index = color_map.get(sky, 2) if native_map_images else 0

    used_map_images = set()
    for m in maps:
        for cell in (m['cells'] or []):
            ident = cell & 0xffffff
            if ident:
                used_map_images.add(ident - 1)

    def pack_image(item, image_index):
        width, height = item['width'], item['height']
        if width & 3:
            raise ValueError('CoCo asset images require a width divisible by 4')
        packed = bytearray()
        pixels = item['pixels']
        transparent_index = bg_index if image_index in used_map_images else 0
        for y in range(height):
            base = y * width
            for x in range(0, width, 4):
                value = 0
                for px in range(4):
                    pixel = pixels[base + x + px]
                    index = transparent_index if not (pixel & 1) else color_map[pixel]
                    value = (value << 2) | (index & 3)
                packed.append(value)
        return bytes(packed)

    defs = ['/* Generated CoCo 3 native assets (160x192, 4-colour GIME). */',
            '#include "game_console_assets.h"', '',
            'const uint8_t console_coco_palette[16] = {']
    defs.append('    ' + ','.join(str(value) for value in palette_codes) + ',')
    defs += ['};', '']

    map_levels = {image_index: level for level, image_index in enumerate(native_map_images)}
    image_names = []
    total_bytes = len(palette_codes)
    for index, item in enumerate(images):
        if index in map_levels:
            level = map_levels[index]
            cells = maps[level]['cells'] or [0]
            packed = bytearray()
            for value in cells:
                ident = value & 0xffffff
                flags = ((0x80 if value & 0x80000000 else 0) |
                         (0x40 if value & 0x40000000 else 0))
                if ident:
                    if ident > 63:
                        raise ValueError('CoCo map tile image index exceeds 63')
                    packed.append(flags | ident)
                else:
                    packed.append(0)
            name = f'coco_cells_{level}'
            defs.append(f'static const uint8_t {name}[] = {{')
            for offset in range(0, len(packed), 32):
                defs.append('    ' + ','.join(str(value) for value in packed[offset:offset + 32]) + ',')
            defs.append('};')
            image_names.append(name)
            total_bytes += len(packed)
        else:
            packed = pack_image(item, index)
            name = f'coco_img_{index}'
            defs.append(f'static const uint8_t {name}[] = {{')
            for offset in range(0, len(packed), 32):
                defs.append('    ' + ','.join(str(value) for value in packed[offset:offset + 32]) + ',')
            defs.append('};')
            image_names.append(name)
            total_bytes += len(packed)

    defs.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    defs.append('const ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        if index in map_levels:
            defs.append(f'    {{{item["width"]},{item["height"]},{image_names[index]},0,{bg_index},0}},')
        else:
            defs.append(f'    {{{item["width"]},{item["height"]},{image_names[index]},0,0,0}},')
    defs += ['    {0,0,0,0,0,0}', '};']
    defs.append('const uint16_t console_script_tiles[] = {' +
                ','.join(str(value) for value in (script_tiles or [0])) + '};')
    for index, asset in enumerate(assets):
        if asset['advances']:
            defs.append(f'static const uint8_t advances_{index}[] = {{')
            defs.extend('    ' + ','.join(str(v) for v in asset['advances'][i:i + 24]) + ','
                        for i in range(0, len(asset['advances']), 24))
            defs.append('};')
    defs.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    defs.append('const ConsoleAsset console_assets[] = {')
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] else '0'
        defs.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    defs += ['    {0,0,0,0}', '};']
    for index, m in enumerate(maps):
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t solid_{index}[{len(solid)}] = {{')
        for offset in range(0, len(solid), 24):
            defs.append('    ' + ','.join(str(value) for value in solid[offset:offset + 24]) + ',')
        defs.append('};')
    defs.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    if maps:
        defs.append('const ConsoleMap console_maps[] = {')
        for index, m in enumerate(maps):
            defs.append(
                f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
                f'{m["layers"]},0,solid_{index}}},')
        defs.append('    {0,0,0,0,0,0,0,0}')
        defs.append('};')
    else:
        defs.append('const ConsoleMap console_maps[] = { {0,0,0,0,0,0,0,0} };')
    defs.append('const uint16_t console_native_map_image[] = {' +
                ','.join(str(value) for value in (native_map_images or [0])) + '};')
    defs.append('')
    (project / 'game_console_assets.c').write_text('\n'.join(defs), encoding='utf-8')

    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
    lines.append('extern const uint8_t console_coco_palette[16];')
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

    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'coco',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': [{'width': item['width'], 'height': item['height']}
                          for item in images],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': 'coco-2bpp-4color'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def _write_pokemini_assets(declarations, project, images, assets, maps, native_map_images,
                           script_tiles, source=None, cam_y=0):
    """Emit Pokemon Mini 96x64 1bpp native assets.

    16x16 sprites are stored as eight pre-shifted vertical phases of three
    16-byte band strips in PRC frame-buffer bit order. Native 640x240 maps are
    emitted as eight 640-byte horizontal bands for the fixed MACO_CAM_Y crop,
    so the runtime map blitter copies 96 contiguous bytes per visible band.
    """
    from collections import Counter

    counts = Counter()
    for item in images:
        counts.update(pixel for pixel in item['pixels'] if pixel & 1)

    def channels(pixel):
        return (pixel >> 11) & 31, (pixel >> 6) & 31, (pixel >> 1) & 31

    white = 0xFFFF
    sky = (11 << 11) | (22 << 6) | (31 << 1) | 1
    colors = []
    if native_map_images and sky in counts:
        colors.append(sky)
    for value, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])):
        if value == white or value in colors:
            continue
        if len(colors) >= 2:
            break
        colors.append(value)
    while len(colors) < 2:
        colors.append(0x0001)
    exact = {white: 1, colors[0]: 2, colors[1]: 3}
    palette_rgb = [(1, channels(white)), (2, channels(colors[0])), (3, channels(colors[1]))]

    def quantized(value):
        if value in exact:
            return exact[value]
        rgb = channels(value)
        best, best_distance = 1, None
        for index, other in palette_rgb:
            distance = sum((a - b) ** 2 for a, b in zip(rgb, other))
            if best_distance is None or distance < best_distance:
                best, best_distance = index, distance
        exact[value] = best
        return best

    color_map = {value: quantized(value) for value in counts}
    bg_index = color_map.get(sky, 2) if native_map_images else 0
    map_levels = {image_index: level for level, image_index in enumerate(native_map_images)}

    def pack_image_bits(item):
        width, height = item['width'], item['height']
        stride = (width + 7) // 8
        packed = bytearray(stride * height)
        pixels = item['pixels']
        for y in range(height):
            base = y * width
            out = y * stride
            for x in range(width):
                if pixels[base + x] & 1:
                    packed[out + (x >> 3)] |= 0x80 >> (x & 7)
        return bytes(packed)

    def pack_sprite_phases(item):
        """Pre-shift a 16x16 sprite for all eight vertical alignments.

        Each phase block is three 16-byte row-band strips (48 bytes): band 0
        is the target frame-buffer row containing the sprite's top row, band 1
        the next 8-pixel band and band 2 the third band.  Bit 0 of each byte is
        the top pixel of the band, matching the PRC frame-buffer layout.
        """
        width, height = item['width'], item['height']
        pixels = item['pixels']
        packed = bytearray(8 * 48)
        for phase in range(8):
            phase_base = phase * 48
            for band in range(3):
                out = phase_base + band * 16
                for x in range(16):
                    bits = 0
                    for k in range(8):
                        sy = band * 8 + k - phase
                        if 0 <= sy < height and (pixels[sy * width + x] & 1):
                            bits |= 1 << k
                    packed[out + x] = bits
        return bytes(packed)

    map_blobs = {}
    if native_map_images and (cam_y < 0 or cam_y + 64 > 240 or (cam_y & 7)):
        raise ValueError('Pokemon Mini map crop must be 8-pixel aligned within 240 rows')
    for level, image_index in enumerate(native_map_images):
        item = images[image_index]
        if item['width'] != 640 or item['height'] != 240:
            raise ValueError('Pokemon Mini native maps must be 640x240')
        pixels = item['pixels']
        blob = bytearray(8 * 640)
        for row in range(64):
            wy = cam_y + row
            dst = (row >> 3) * 640
            src = wy * 640
            bit = 1 << (row & 7)
            for x in range(640):
                pixel = pixels[src + x]
                if (pixel & 1) and color_map.get(pixel, bg_index) != bg_index:
                    blob[dst + x] |= bit
        map_blobs[image_index] = bytes(blob)

    defs = ['/* Generated Pokemon Mini native assets (96x64, 1bpp PRC tiles). */',
            '#include "game_console_assets.h"', '#include <stdint.h>', '',
            'const uint8_t console_pokemini_blocks[] = { 0 };', '']

    image_names = []
    total_bytes = 0
    for index, item in enumerate(images):
        if index in map_levels:
            packed = map_blobs[index]
            name = f'pokemini_map_{map_levels[index]}'
        elif item['width'] == 16 and item['height'] == 16:
            packed = pack_sprite_phases(item)
            name = f'pokemini_img_{index}'
        else:
            packed = pack_image_bits(item)
            name = f'pokemini_img_{index}'
        defs.append(f'static const uint8_t {name}[] = {{')
        for offset in range(0, len(packed), 16):
            defs.append('    ' + ','.join(str(v) for v in packed[offset:offset + 16]) + ',')
        defs.append('};')
        image_names.append(name)
        total_bytes += len(packed)

    defs.append('const ConsoleImage console_images[] = {')
    for index, item in enumerate(images):
        defs.append(
            f'    {{{item["width"]},{item["height"]},{image_names[index]},0,0,0}},')
    defs += ['    {0,0,0,0,0,0}', '};']
    defs.append('const uint16_t console_script_tiles[] = {' +
                ','.join(str(value) for value in (script_tiles or [0])) + '};')
    for index, asset in enumerate(assets):
        if asset['advances']:
            defs.append(f'static const uint8_t advances_{index}[] = {{')
            defs.extend('    ' + ','.join(str(v) for v in asset['advances'][i:i + 16]) + ','
                        for i in range(0, len(asset['advances']), 16))
            defs.append('};')
    defs.append('const ConsoleAsset console_assets[] = {')
    for index, asset in enumerate(assets):
        advances = f'advances_{index}' if asset['advances'] else '0'
        defs.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},{advances}}},')
    defs += ['    {0,0,0,0}', '};']
    for index, m in enumerate(maps):
        solid = m['solid'] or [0]
        defs.append(f'static const uint8_t solid_{index}[{len(solid)}] = {{')
        for offset in range(0, len(solid), 16):
            defs.append('    ' + ','.join(str(v) for v in solid[offset:offset + 16]) + ',')
        defs.append('};')
    if maps:
        defs.append('const ConsoleMap console_maps[] = {')
        for index, m in enumerate(maps):
            defs.append(
                f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
                f'{m["layers"]},0,solid_{index}}},')
        defs.append('    {0,0,0,0,0,0,0,0}')
        defs.append('};')
    else:
        defs.append('const ConsoleMap console_maps[] = { {0,0,0,0,0,0,0,0} };')
    defs.append('const uint16_t console_native_map_image[] = {' +
                ','.join(str(value) for value in (native_map_images or [0])) + '};')
    defs.append('')
    (project / 'game_console_assets.c').write_text('\n'.join(defs), encoding='utf-8')

    header = ['/* Generated Pokemon Mini native asset declarations. */',
              '#ifndef MACO_POKEMINI_ASSETS_H',
              '#define MACO_POKEMINI_ASSETS_H',
              '#include "' + _include_path(
                  Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
                  project) + '"',
              '#include <stdint.h>',
              'extern const uint8_t console_pokemini_blocks[];',
              '#define POKEMINI_BLOCK_COUNT 1',
              f'#define CONSOLE_IMAGE_COUNT {len(images)}',
              'extern const ConsoleImage console_images[];',
              f'#define CONSOLE_SCRIPT_TILE_COUNT {len(script_tiles or [0])}',
              'extern const uint16_t console_script_tiles[];',
              f'#define CONSOLE_ASSET_COUNT {len(assets)}',
              'extern const ConsoleAsset console_assets[];',
              f'#define CONSOLE_MAP_COUNT {len(maps)}',
              'extern const ConsoleMap console_maps[];',
              'extern const uint16_t console_native_map_image[];',
              '#endif', '']
    (project / 'game_console_assets.h').write_text('\n'.join(header), encoding='utf-8')

    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(
        declarations, project, 'pokemini',
        Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
        source=source)
    payload = {'images': [{'width': item['width'], 'height': item['height']}
                          for item in images],
               'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported, 'graphics_bytes': total_bytes,
               'audio_bytes': audio_bytes, 'format': 'pokemini-1bpp'}
    (project / 'console_assets.json').write_text(
        json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload


def compile_assets(source, data, project, port, java=None, native_maps=False, cam_y=0,
                   external_assets=False, endian='>'):
    count = struct.unpack_from('<H', data, 10)[0]
    declarations = []
    for i in range(count):
        offset = 94 + i * 130
        ident, kind = data[offset:offset+2]
        path = data[offset+2:offset+130].split(b'\0')[0].decode('utf-8')
        declarations.append((ident, kind, resolve(source, path)))
    images, assets, maps = [], [], []
    video_declarations = []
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
        if kind == 9 or (kind == 1 and path.suffix.lower() in VIDEO_SUFFIXES):
            if port not in VIDEO_PROFILES:
                raise ValueError(f'{port} does not support video assets: {path}')
            if kind == 9:
                video_declarations.append((ident, path))
                continue
            # Legacy ASSET sprite pointing to a video keeps a transparent
            # placeholder for normal sprite-table lookup; ASSET video does not
            # reserve an image slot at all.
            assets.append({'id': ident, 'type': kind, 'image': image([[(0, 0, 0, 0)]]),
                           'advances': None})
            video_declarations.append((ident, path))
            continue
        if kind in (1, 3):
            rows = load_image(path)
            # Saturn VDP2 RBG0 Mode 7 bitmap is 512x512 and graphics must fit
            # within the 1 MiB asset budget; Casio Loopy's SH-1 ASM Mode 7 fast
            # path targets 512x512 (4x smaller ROM & much faster frames); 3DO
            # only has 2 MiB main RAM so a 1024x1024 16-bit floor won't fit;
            # Game & Watch (STM32H7B0) has 256 KiB internal FLASH so square
            # Mode 7 floors scale to 256x256 (128 KiB) and wide skies to 256px.
            # Record power-of-2 downscale shift in world_shift/native_tile so
            # cameras and projection stay aligned with the original map coords.
            orig_shift = 0
            if port in ('saturn', 'loopy', '3do', 'ngage', 'pcfx', 'vb', 'jaguar',
                        'neogeo', 'neogeocd', 'cdi', 'pc98', 'x68000',
                        'supracan', 'archimedes', 'amiga', 'cd32', 'fmtowns') and kind == 1 and rows and rows[0]:
                sh, sw = len(rows), len(rows[0])
                if sw > 512 or sh > 512:
                    if sw >= sh:
                        nw, nh = 512, max(1, (sh * 512) // sw)
                    else:
                        nh, nw = 512, max(1, (sw * 512) // sh)
                    rows = [[rows[(y * sh) // nh][(x * sw) // nw] for x in range(nw)]
                            for y in range(nh)]
                    ratio = max(1, round(max(sw, sh) / 512))
                    if ratio >= 2:
                        orig_shift = (ratio - 1).bit_length()
            elif port == 'gw_stm32' and kind == 1 and rows and rows[0]:
                sh, sw = len(rows), len(rows[0])
                if sw == sh and sw > 256:
                    nw = nh = 256
                    rows = [[rows[(y * sh) // nh][(x * sw) // nw] for x in range(nw)]
                            for y in range(nh)]
                    ratio = max(1, round(sw / 256))
                    if ratio >= 2:
                        orig_shift = (ratio - 1).bit_length()
                elif sw > 256 and sh <= 128 and sw > sh * 2:
                    nw = 256
                    nh = min(sh, 76)
                    rows = [[rows[(y * sh) // nh][(x * sw) // nw] for x in range(nw)]
                            for y in range(nh)]
            # Systems with a bitmap/software sprite layer accept full-width
            # background strips; 8/16-bit OAM ports still require 16x16.
            if native_maps and port not in ('dreamcast', 'n64', 'saturn', 'msdos', 'portmaster', 'wasm',
                                           'gamecube', 'wii', 'nds', '3ds', 'switch',
                                           'ps2', 'psp', 'xbox', 'android', 'ps3',
                                           'ngage', 'vita', 'vb', 'playdate', 'gw_stm32', 'xbox360',
                                           'neogeo', 'neogeocd', 'segacd', 'atarist', 'sega32x', 'fmtowns', 'pippin', 'pc88', 'loopy', 'coco', 'amiga', 'cd32', 'cdi', 'pc98', 'x68000', 'supracan', 'archimedes', 'gp32', '3do', 'pcfx') and kind == 1 and (len(rows) != 16 or any(len(row) != 16 for row in rows)):
                raise ValueError(f'Native {port} sprites must be 16x16: {path}')
            img_idx = image(rows)
            if orig_shift:
                images[img_idx]['world_shift'] = orig_shift
            assets.append({'id': ident, 'type': kind, 'image': img_idx, 'advances': None})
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
        # Support up to 100 maps reusing the shared tileset graphics.
        max_native_maps = 100
        if len(maps) > max_native_maps:
            raise ValueError(f'Native {port} ports support at most {max_native_maps} maps')
        sky = rgba16((88, 176, 248, 255))
        rendered_map_lookup = {}
        for m in maps:
            WIDE_CONSOLE_PORTS = (
                'pcfx', '3do', 'gamecube', 'wii', '3ds', 'switch',
                'ps2', 'psp', 'xbox', 'nds', 'n64', 'saturn', 'dreamcast',
            )
            if port in WIDE_CONSOLE_PORTS:
                if not (1 <= m['width'] <= 255 and m['height'] == 15 and m['tw'] == 16 and m['th'] == 16 and m['layers'] == 1):
                    raise ValueError(f'{port} platform maps must be 1..255 x 15 cells of 16px with one layer')
                if m['width'] > 40 or port in ('gw_stm32', 'saturn', 'fmtowns', 'amiga', 'atarist', 'cd32', 'pcfx', 'ngage', 'playdate'):
                    continue
            elif (m['width'], m['height'], m['tw'], m['th'], m['layers']) != (40, 15, 16, 16, 1):
                raise ValueError('Native platform maps must be 40x15 cells of 16px with one layer')
            if port in ('gw_stm32', 'saturn', 'fmtowns', 'amiga', 'atarist', 'cd32', 'pcfx', 'ngage', 'playdate'):
                # Keep tiles and cell maps compact and assemble the visible
                # tiles / bitmap at runtime instead of prerendering 640x240
                # bitmaps into ROM/RAM.
                continue
            cell_key = tuple(m['cells'])
            cached_index = rendered_map_lookup.get(cell_key)
            if cached_index is not None:
                native_map_images.append(cached_index)
                continue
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
            new_index = len(images)
            rendered_map_lookup[cell_key] = new_index
            native_map_images.append(new_index)
            images.append({'width': 640, 'height': 240, 'pixels': pixels})

    if port in ('atarist', 'amiga', 'x68000', 'cdi', 'cd32', 'supracan'):
        return _write_atarist_assets(declarations, project, images, assets, maps,
                                     native_map_images, script_tiles, source, platform=port,
                                     external_assets=external_assets, endian=endian)
    if port == 'pc88':
        return _write_pc88_assets(declarations, project, images, assets, maps,
                                  native_map_images, script_tiles, source,
                                  external_assets=external_assets)
    if port == 'astrocade':
        return _write_astrocade_assets(declarations, project, images, assets, maps,
                                       native_map_images, script_tiles, source)
    if port == 'loopy':
        return _write_loopy_assets(declarations, project, images, assets, maps,
                                   native_map_images, script_tiles, source)
    if port == 'coco':
        return _write_coco_assets(declarations, project, images, assets, maps,
                                  native_map_images, script_tiles, source)
    if port == 'pokemini':
        return _write_pokemini_assets(declarations, project, images, assets, maps,
                                      native_map_images, script_tiles, source,
                                      cam_y=cam_y)
    if port == 'ti99':
        return _write_ti99_assets(declarations, project, images, assets, maps,
                                  native_map_images, script_tiles, source)

    native_tile = 1
    native_tile_maps = None
    ng_m7_info = None
    if port in ('neogeo', 'neogeocd'):
        for item in images:
            if item['width'] >= 128 and item['height'] >= 128 and item['width'] == item['height']:
                item['m7_floor_only'] = True
        if any(item['height'] > 512 and not item.get('m7_floor_only') for item in images):
            raise ValueError('Neo Geo images cannot exceed one 32-tile hardware strip vertically (512 pixels).')
        from pack_neogeo import crom_images, quantize_m7_floor
        has_m7 = any(item.get('m7_floor_only') for item in images)
        if has_m7:
            _, _, native_tile_maps, dict_base = crom_images(images, include_maps=True, include_m7_dict=True)
            m7_item = next(item for item in images if item.get('m7_floor_only'))
            m7_pal, m7_idx = quantize_m7_floor(m7_item['pixels'])
            m7_packed = bytearray((len(m7_idx) + 1) // 2)
            for pi in range(0, len(m7_idx), 2):
                lo = m7_idx[pi]
                hi = m7_idx[pi + 1] if pi + 1 < len(m7_idx) else 0
                m7_packed[pi >> 1] = lo | (hi << 4)
            ng_m7_info = {
                'w': m7_item['width'],
                'h': m7_item['height'],
                'shift': m7_item.get('world_shift', 0),
                'dict_base': dict_base,
                'dict_pal': len(images) + 1,
                'palette': m7_pal,
                'packed': bytes(m7_packed),
            }
        else:
            _, _, native_tile_maps = crom_images(images, include_maps=True)
        if len(images) > 253 or max((max(mapping, default=0) for mapping in native_tile_maps), default=0) >= 65536:
            raise ValueError('Neo Geo assets exceed 65536 native tiles or 253 image palettes.')
    for index, item in enumerate(images):
        if port in ('neogeo', 'neogeocd') and item['height'] > 512 and not item.get('m7_floor_only'):
            raise ValueError('Neo Geo images cannot exceed one 32-tile hardware strip vertically (512 pixels).')
        if native_tile_maps is not None:
            item['native_tile_map'] = native_tile_maps[index]
            item['native_tile'] = native_tile_maps[index][0] if native_tile_maps[index] else 1
        elif port in ('saturn', '3do', 'gw_stm32', 'ngage'):
            item['native_tile'] = item.get('world_shift', 0)
        else:
            item['native_tile'] = native_tile
            native_tile += ((item['width'] + 15) // 16) * ((item['height'] + 15) // 16)
        item['native_palette'] = index + 1
    memory = (sum(len(item['pixels']) * 2 for item in images) +
              sum(len(mapping) * 2 for mapping in (native_tile_maps or [])) +
              sum(len(m['cells']) * 4 + len(m['solid']) for m in maps))
    large_storage_ports = (
        'n64', 'dreamcast', 'saturn', 'gamecube', 'wii', 'nds', '3ds', 'switch',
        'ps2', 'ps3', 'psp', 'vita', 'xbox', 'xbox360', 'android', 'msdos',
        'portmaster', 'wasm', 'fmtowns', 'pippin', 'gp32', 'pcfx', '3do',
        'cd32', 'cdi', 'segacd', 'neogeocd',
    )
    limit = (1024*1024 if port in ('jaguar', 'saturn')
             else 64*1024*1024 if (port in large_storage_ports and len(maps) > 16)
             else 8*1024*1024)
    if memory > limit:
        raise ValueError(f'{port} graphics exceed the {limit}-byte asset budget.')
    # Externalize graphics, audio and video assets into the target's disc or
    # package container instead of linking them into the executable.
    # Saturn and freestanding CD ports use project/cd; NDS uses
    # project/nitrofiles; all other externalized ports use project/disc.
    disc = port in EXTERNAL_ASSET_PORTS
    if port == 'saturn':
        disc_root = project / 'cd'
        disc_assets = disc_root / 'ASSETS'
    elif port in FREESTANDING_CD_EXTERNAL_PORTS:
        disc_root = project / 'cd'
        disc_assets = disc_root
    elif port == 'nds':
        disc_root = project / 'nitrofiles'
        disc_assets = disc_root / 'ASSETS'
    else:
        disc_root = project / 'disc'
        disc_assets = disc_root / 'ASSETS'
    if disc:
        import shutil
        if port in FREESTANDING_CD_EXTERNAL_PORTS:
            disc_assets.mkdir(parents=True, exist_ok=True)
            for stale_name in ('GRAPHICS.BIN', 'AUDIO.BIN', 'TONES.BIN'):
                (disc_assets / stale_name).unlink(missing_ok=True)
        else:
            if disc_assets.exists():
                shutil.rmtree(disc_assets)
            disc_assets.mkdir(parents=True, exist_ok=True)
    video_entries = []
    video_bytes = 0
    if port in ('saturn', 'pippin', 'fmtowns', 'pcfx', '3do', 'gp32'):
        sat_cd = project / 'cd'
        sat_cd.mkdir(parents=True, exist_ok=True)
        for stale in sat_cd.glob('V*.BIN'):
            stale.unlink()
    if port in ('n64', 'wasm', 'msdos', 'nds'):
        for stale in project.glob('video_*.bin'):
            stale.unlink()
    if port == 'nds':
        nitro = project / 'nitrofiles'
        if nitro.is_dir():
            for stale in nitro.iterdir():
                if stale.is_file():
                    stale.unlink()
    for ident, path in video_declarations:
        suffix = path.suffix.lower()
        if port in MPEG_VIDEO_PORTS:
            if suffix == '.mvid':
                blob_bytes = path.read_bytes()
                meta = {'format': 'mvid', 'port': port, 'bytes': len(blob_bytes)}
            elif suffix == MACOVIDEO_EXTENSION:
                intermediate = read_macovideo(path)
                blob_bytes, meta = encode_mvid_from_macovideo(intermediate, port)
            else:
                # Passes compatible MPEG-PS <= console max resolution straight through;
                # preserves source resolution on non-MPEG sources when it fits.
                blob_bytes, meta = prepare_mpeg1_for_port(path, port)
        else:
            if suffix == '.mvid':
                blob_bytes = path.read_bytes()
                meta = {'format': 'mvid', 'port': port, 'bytes': len(blob_bytes)}
            elif suffix == MACOVIDEO_EXTENSION:
                intermediate = read_macovideo(path)
                blob_bytes, meta = encode_mvid_from_macovideo(intermediate, port)
            else:
                prof = port_profile(port)
                intermediate = decode_to_macovideo(
                    path,
                    width=int(prof['width']),
                    height=int(prof['height']),
                    fps=int(prof['fps']),
                    audio_rate=int(prof.get('audio_rate') or 16000),
                    max_seconds=prof.get('max_seconds'),
                )
                blob_bytes, meta = encode_mvid_from_macovideo(intermediate, port, prof)
        video_bytes += len(blob_bytes)
        if disc and port not in ('saturn', *FREESTANDING_CD_EXTERNAL_PORTS):
            resources = disc_assets
            resources.mkdir(parents=True, exist_ok=True)
            filename = f'VIDEO_{ident}.BIN'
            (resources / filename).write_bytes(blob_bytes)
            if port == 'dreamcast':
                video_path = f'/cd/ASSETS/{filename}'
            elif port == 'ps2':
                video_path = '\\ASSETS\\' + filename + ';1'
            else:
                video_path = f'ASSETS/{filename}'
            video_entries.append({'id': ident, 'external': 1, 'path': video_path,
                                  'size': len(blob_bytes), 'data': None, 'meta': meta})
        elif port in ('saturn', 'pippin', 'fmtowns', 'pcfx', '3do', 'gp32'):
            sat_cd = project / 'cd'
            sat_cd.mkdir(parents=True, exist_ok=True)
            filename = f'V{ident}.BIN'
            (sat_cd / filename).write_bytes(blob_bytes)
            video_entries.append({'id': ident, 'external': 1, 'path': filename,
                                  'size': len(blob_bytes), 'data': None, 'meta': meta})
        elif port == 'nds':
            nitro = project / 'nitrofiles'
            nitro.mkdir(parents=True, exist_ok=True)
            filename = f'video_{ident}.bin'
            (nitro / filename).write_bytes(blob_bytes)
            video_entries.append({'id': ident, 'external': 1,
                                  'path': f'nitro:/{filename}',
                                  'size': len(blob_bytes), 'data': None, 'meta': meta})
        elif port == 'n64':
            # Store large MVID v2 streams in cartridge ROM (appended by build_n64)
            # instead of .rodata so they never overflow N64 RDRAM.
            filename = f'video_{ident}.bin'
            (project / filename).write_bytes(blob_bytes)
            video_entries.append({'id': ident, 'external': 1, 'path': f'V{ident}.BIN',
                                  'size': len(blob_bytes), 'data': None, 'meta': meta})
        else:
            video_entries.append({'id': ident, 'external': 0, 'path': None,
                                  'size': len(blob_bytes), 'data': blob_bytes, 'meta': meta})
    lines = ['#pragma once', '#include "' + _include_path(
        Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
        project) + '"']
    blob = bytearray()
    offsets = {}
    endian = '>' if port in BIG_ENDIAN_EXTERNAL_PORTS else '<'
    if disc:
        if port in FREESTANDING_CD_EXTERNAL_PORTS:
            lines += ['extern void *macondo_asset_alloc(unsigned size);',
                      'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                      'static unsigned char *console_disc_graphics;']
        elif port in HOSTED_EXTERNAL_PORTS:
            lines += ['#include <stdlib.h>',
                      'extern int macondo_asset_read_file(const char *path, void *buffer, unsigned size);',
                      'static unsigned char *console_disc_graphics;']
        else:
            lines += ['#include <stdio.h>', '#include <stdlib.h>',
                      '#ifdef MACONDO_NATIVE_PS2',
                      '#include <malloc.h>',
                      'extern int macondo_disc_read_file(const char *path, void *buffer, unsigned size);',
                      '#endif',
                      'static unsigned char *console_disc_graphics;']
    def array(name, values, ctype, aligned=False):
        # This tiny metadata table is read directly by plat_console.c even on
        # external-resource ports; keep it as a normal C array.
        if disc and name != 'console_native_map_image':
            blob.extend(bytes((-len(blob)) % 8))
            offsets[name] = len(blob)
            fmt = {'uint8_t': 'B', 'uint16_t': 'H', 'uint32_t': 'I'}[ctype]
            blob.extend(struct.pack(endian + str(len(values)) + fmt, *values))
            return
        alignment=' __attribute__((aligned(8)))' if aligned and port != '3do' else ''
        lines.append(f'static const {ctype} {name}[]{alignment} = {{')
        lines.extend('    ' + ','.join(str(v) for v in values[i:i+24]) + ',' for i in range(0, len(values), 24))
        lines.append('};')
    for i, item in enumerate(images):
        if disc:
            # Regular sprites/backgrounds go through console_raster_image(), which
            # expects canonical RGBA5551 (alpha in bit 0). Pre-rendered
            # native_map_images are copied straight into each port's native canvas.
            if port in _BGR555_MAP_PORTS and i in native_map_images:
                values = [0x8000 | ((p >> 11) & 31) | (((p >> 6) & 31) << 5) |
                          (((p >> 1) & 31) << 10) for p in item['pixels']]
                array(f'pixels_{i}', values, 'uint16_t')
            elif port in _RGB565_MAP_PORTS and i in native_map_images:
                values = [((p >> 11) << 11) | (((p >> 6) & 31) << 6) |
                          (((p >> 6) & 1) << 5) | ((p >> 1) & 31) for p in item['pixels']]
                array(f'pixels_{i}', values, 'uint16_t')
            else:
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
                         'defined(MACONDO_NATIVE_NGAGE) || defined(MACONDO_NATIVE_VITA) || defined(MACONDO_NATIVE_XBOX360) || defined(MACONDO_NATIVE_PLAYDATE) || '
                         'defined(MACONDO_NATIVE_GW_STM32) || defined(MACONDO_NATIVE_NEOGEOCD) || defined(MACONDO_NATIVE_SEGACD) || '
                         'defined(MACONDO_NATIVE_ATARIST) || defined(MACONDO_NATIVE_SEGA32X)')
            rgb565 = [((p >> 11) << 11) | (((p >> 6) & 31) << 6) | (((p >> 6) & 1) << 5) | ((p >> 1) & 31) for p in item['pixels']]
            array(f'pixels_{i}', rgb565, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
            lines.append('#elif defined(MACONDO_NATIVE_NDS) || defined(MACONDO_NATIVE_PS2) || defined(MACONDO_NATIVE_PSP)')
            bgr555 = [0x8000 | ((p >> 11) & 31) | (((p >> 6) & 31) << 5) | (((p >> 1) & 31) << 10) for p in item['pixels']]
            array(f'pixels_{i}', bgr555, 'uint16_t', True)
            lines.append(f'#define PIXELS_{i} pixels_{i}')
        if port == 'fmtowns' and False:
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
    if ng_m7_info is not None:
        lines.append('    {' + ','.join(str(c) for c in ng_m7_info['palette']) + '},')
    lines.append('};')
    if ng_m7_info is not None:
        lines.append(f'#define MACONDO_NEOGEO_M7_W {ng_m7_info["w"]}u')
        lines.append(f'#define MACONDO_NEOGEO_M7_H {ng_m7_info["h"]}u')
        lines.append(f'#define MACONDO_NEOGEO_M7_SHIFT {ng_m7_info["shift"]}u')
        lines.append(f'#define MACONDO_NEOGEO_M7_DICT_BASE {ng_m7_info["dict_base"]}u')
        lines.append(f'#define MACONDO_NEOGEO_M7_DICT_PAL {ng_m7_info["dict_pal"]}u')
        array('console_m7_floor', list(ng_m7_info['packed']), 'uint8_t')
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
        disc_assets.mkdir(parents=True, exist_ok=True)
        (disc_assets / 'GRAPHICS.BIN').write_bytes(blob)
        def graphics_bindings():
            out = [f'    console_images[{i}].pixels = (const uint16_t *)(console_disc_graphics + {offsets[f"pixels_{i}"]}u);' for i in range(len(images))]
            out += [f'    console_assets[{i}].advances = console_disc_graphics + {offsets[f"advances_{i}"]}u;' for i, a in enumerate(assets) if a['advances']]
            for i in range(len(maps)):
                out += [f'    console_maps[{i}].cells = (const uint32_t *)(console_disc_graphics + {offsets[f"cells_{i}"]}u);',
                        f'    console_maps[{i}].solid = console_disc_graphics + {offsets[f"solid_{i}"]}u;']
            return out
        if port in FREESTANDING_CD_EXTERNAL_PORTS:
            lines += ['static int console_disc_graphics_init(void) {',
                      f'    unsigned size = {len(blob)}u;',
                      '    if (size == 0u) return 1;',
                      '    console_disc_graphics = (unsigned char *)macondo_asset_alloc(size);',
                      '    if (!console_disc_graphics) return 0;',
                      '    if (!macondo_asset_read_file("GRAPHICS.BIN", console_disc_graphics, size)) { console_disc_graphics = NULL; return 0; }']
            lines += graphics_bindings()
            lines += ['    return 1;', '}']
        elif port in HOSTED_EXTERNAL_PORTS:
            lines += ['static int console_disc_graphics_init(void) {',
                      f'    size_t size = {len(blob)}u;',
                      '    if (size == 0u) return 1;',
                      '    console_disc_graphics = (unsigned char *)malloc(size);',
                      '    if (!console_disc_graphics) return 0;',
                      '    if (!macondo_asset_read_file("ASSETS/GRAPHICS.BIN", console_disc_graphics, (unsigned)size)) { free(console_disc_graphics); console_disc_graphics = NULL; return 0; }']
            lines += graphics_bindings()
            lines += ['    return 1;', '}']
        else:
            lines += ['#ifdef MACONDO_NATIVE_PS2',
                      'static int console_disc_graphics_init(void) {',
                      f'    size_t size = {len(blob)}u;',
                      '    if (size == 0) return 1;',
                      '    size_t padded = (size + 2047u) & ~2047u;',
                      '    console_disc_graphics = (unsigned char *)memalign(64, padded ? padded : 2048u);',
                      '    if (!console_disc_graphics) return 0;',
                      '    if (!macondo_disc_read_file("\\\\ASSETS\\\\GRAPHICS.BIN;1", console_disc_graphics, (unsigned)size)) { free(console_disc_graphics); console_disc_graphics = NULL; return 0; }']
            lines += graphics_bindings()
            lines += ['    return 1;', '}',
                      '#elif defined(MACONDO_NATIVE_SATURN) || MACONDO_TARGET_PORT == 8',
                      'extern unsigned macondo_saturn_file_size(const char *name);',
                      'extern int macondo_saturn_read_range(const char *name, unsigned offset, void *buffer, unsigned size);',
                      'static int console_disc_graphics_init(void) {',
                      f'    size_t size = {len(blob)}u;',
                      '    if (size == 0) return 1;',
                      f'    console_disc_graphics = (unsigned char *)malloc({max(1, len(blob))}u);',
                      '    /* Large Mode 7 packs (e.g. 512x512 floor + sprites > 700 KiB) do not fit in',
                      '     * Saturn High Work RAM alongside code/BSS; fall back to cached Low Work RAM. */',
                      '    unsigned char sat_lram = 0;',
                      '    if (!console_disc_graphics && size <= 0x000F8000u) {',
                      '        console_disc_graphics = (unsigned char *)0x00200000u;',
                      '        sat_lram = 1;',
                      '    }',
                      '    if (!console_disc_graphics) return 0;',
                      f'    if (macondo_saturn_file_size("ASSETS/GRAPHICS.BIN") < size || !macondo_saturn_read_range("ASSETS/GRAPHICS.BIN", 0, console_disc_graphics, (unsigned)size)) {{ if (!sat_lram) free(console_disc_graphics); console_disc_graphics = NULL; return 0; }}']
            lines += graphics_bindings()
            lines += ['    return 1;', '}',
                      '#else',
                      'static int console_disc_graphics_init(void) {',
                      '    FILE *file = fopen("/cd/ASSETS/GRAPHICS.BIN", "rb");',
                      '    if (!file) return 0;',
                      f'    console_disc_graphics = malloc({max(1, len(blob))}u);',
                      f'    if (!console_disc_graphics || fread(console_disc_graphics, 1, {len(blob)}u, file) != {len(blob)}u) {{ fclose(file); free(console_disc_graphics); console_disc_graphics = NULL; return 0; }}',
                      '    fclose(file);']
            lines += graphics_bindings()
            lines += ['    return 1;', '}', '#endif']
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')
    _write_video_header(project, video_entries, port=port)
    from make_console_audio import compile_audio
    unsupported, audio_bytes = compile_audio(declarations, project, port,
                                             Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h',
                                             source, disc=disc)
    payload = {'images': images, 'assets': assets, 'maps': len(maps), 'unsupported_audio': unsupported,
               'graphics_bytes': memory, 'audio_bytes': audio_bytes,
               'video_bytes': video_bytes, 'video_count': len(video_entries),
               'asset_storage': 'disc' if disc else 'rom'}
    (project / 'console_assets.json').write_text(json.dumps(payload, separators=(',', ':')), encoding='utf-8')
    return payload

def _write_ti99_assets(declarations, project, images, assets, maps,
                        native_map_images, script_tiles, source):
    """Write compact TI-99/4A VDP assets: metadata + Graphics II tiles/sprites.

    The generic 16-bit RGBA5551 pixel arrays are far too large for an 8 KiB
    cartridge, so the TI-99 build emits 8x8 VDP Graphics II pattern/color
    blocks for both pre-rendered maps (nibble-packed coarse 8-pixel scroll
    lookup), 16x16 hardware sprite masks, bit-packed collision tables and a
    compact metadata header for plat_console.
    """
    import json
    from collections import Counter
    from make_console_audio import compile_audio

    # MAME/TI TMS9918A palette (R. Nabet); index 0 is transparent/backdrop.
    palette = [
        (0, 0, 0), (0, 0, 0), (33, 200, 66), (94, 220, 120),
        (84, 85, 237), (125, 118, 252), (212, 82, 77), (66, 235, 245),
        (252, 85, 84), (255, 121, 120), (212, 193, 84), (230, 206, 128),
        (33, 176, 59), (201, 91, 186), (204, 204, 204), (255, 255, 255),
    ]

    def rgb8(pixel):
        return (((pixel >> 11) & 31) * 255 // 31,
                ((pixel >> 6) & 31) * 255 // 31,
                ((pixel >> 1) & 31) * 255 // 31)

    def color_index(pixel):
        if not (pixel & 1):
            return 0
        r, g, b = rgb8(pixel)
        best, distance = 1, 1 << 30
        for idx in range(1, 16):
            pr, pg, pb = palette[idx]
            d = (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2
            if d < distance:
                best, distance = idx, d
        return best

    sky_pixel = (11 << 11) | (22 << 6) | (31 << 1) | 1
    sky_color = color_index(sky_pixel)

    def block_descriptor(pixels, width, x0, y0):
        patterns, colors = [], []
        for dy in range(8):
            row = []
            for dx in range(8):
                idx = color_index(pixels[(y0 + dy) * width + x0 + dx])
                if idx == 0:
                    idx = sky_color
                row.append(idx)
            counts = Counter(row)
            if len(counts) == 1:
                c = next(iter(counts))
                patterns.append(0)
                colors.append((c << 4) | c)
                continue
            ordered = counts.most_common()
            fg, bg = ordered[0][0], ordered[1][0]
            pr, pg, pb = palette[fg]
            br, bgc, bb = palette[bg]
            pat = 0
            for dx, idx in enumerate(row):
                r, g, b = palette[idx]
                if idx == fg or (idx != bg and
                                 (r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2 <=
                                 (r - br) ** 2 + (g - bgc) ** 2 + (b - bb) ** 2):
                    pat |= 0x80 >> dx
            patterns.append(pat)
            colors.append((fg << 4) | bg)
        return tuple(patterns + colors)

    blank = (0,) * 8 + (0x11,) * 8
    block_lookup = [{blank: 0} for _ in range(3)]
    block_data = [[blank] for _ in range(3)]
    map_slots = []
    for map_idx in range(len(maps)):
        image = images[native_map_images[map_idx]]
        pixels, width, height = image['pixels'], image['width'], image['height']
        if width != 640 or height != 240:
            raise ValueError('TI-99 native maps must be 640x240 RGBA5551 images')
        rows = []
        for cy in range(24):
            y = 24 + cy * 8
            third = cy >> 3
            row = []
            for bx in range(80):
                desc = block_descriptor(pixels, width, bx * 8, y)
                slot = block_lookup[third].get(desc)
                if slot is None:
                    slot = len(block_data[third])
                    if slot >= 16:
                        raise ValueError('TI-99 Graphics II tile slots overflow (max 15)')
                    block_lookup[third][desc] = slot
                    block_data[third].append(desc)
                row.append(slot)
            rows.append(row)
        map_slots.append(rows)

    # 16x16 hardware sprites: one opaque silhouette mask and one colour per
    # sprite asset image. The TMS9918A has one colour per sprite; the backend
    # expands each mask into normal and horizontally-flipped pattern codes.
    sprite_lookup = [0xFF] * len(images)
    sprite_colors = []
    sprite_masks = []
    sprite_owners = {}
    for asset in assets:
        if asset['type'] != 1:
            continue
        idx = asset['image']
        if idx >= len(images):
            continue
        if idx in sprite_owners:
            continue
        image = images[idx]
        if image.get('width') != 16 or image.get('height') != 16:
            continue
        pixels = image['pixels']
        rows = []
        counts = Counter()
        for y in range(16):
            bits = 0
            for x in range(16):
                p = pixels[y * 16 + x]
                if p & 1:
                    bits |= 1 << (15 - x)
                    counts[color_index(p)] += 1
            rows.append(bits)
        visible = {c: n for c, n in counts.items() if c not in (0, 1)}
        color = max(visible, key=visible.get) if visible else 15
        sprite_owners[idx] = len(sprite_masks)
        sprite_lookup[idx] = len(sprite_masks)
        sprite_colors.append(color)
        sprite_masks.append(rows)
    if len(sprite_masks) > 32:
        raise ValueError('TI-99 sprite pattern table supports at most 32 sprites (256 patterns)')

    audio_header = Path(__file__).resolve().parent.parent / 'src/ports/common/audio.h'
    unsupported_audio, audio_bytes = compile_audio(declarations, project, 'ti99',
                                                    audio_header, source)

    try:
        assets_include = os.path.relpath(
            Path(__file__).resolve().parent.parent / 'src/ports/common/console_assets.h',
            project).replace('\\', '/')
    except ValueError:
        assets_include = 'console_assets.h'

    def emit_array(lines, ctype, name, values, per_line=24):
        lines.append(f'static const {ctype} {name}[] = {{')
        lines.extend('    ' + ','.join(str(v) for v in values[i:i + per_line]) + ','
                     for i in range(0, len(values), per_line))
        lines.append('};')

    def bitpack_solid(solid):
        packed = bytearray((len(solid) + 7) // 8)
        for i, value in enumerate(solid):
            if value:
                packed[i >> 3] |= 1 << (i & 7)
        return list(packed)

    # Root metadata header consumed by plat_console.c.
    lines = ['#pragma once', '#include "' + assets_include + '"']
    emit_array(lines, 'uint16_t', 'console_native_map_image',
               native_map_images or [0])
    lines.append(f'#define CONSOLE_IMAGE_COUNT {len(images)}')
    lines.append('static const ConsoleImage console_images[] = {')
    for image in images:
        lines.append(f'    {{{image["width"]},{image["height"]},NULL,0,0,NULL}},')
    lines += ['    {0,0,NULL,0,0,NULL},', '};']
    lines.append(f'#define CONSOLE_ASSET_COUNT {len(assets)}')
    lines.append('static const ConsoleAsset console_assets[] = {')
    for asset in assets:
        lines.append(f'    {{{asset["id"]},{asset["type"]},{asset["image"]},NULL}},')
    lines += ['    {0,0,0,NULL},', '};']
    lines.append(f'#define CONSOLE_MAP_COUNT {len(maps)}')
    if maps:
        for i, m in enumerate(maps):
            emit_array(lines, 'uint8_t', f'ti99_solid_{i}', bitpack_solid(m['solid']))
        lines.append('static const ConsoleMap console_maps[] = {')
        for i, m in enumerate(maps):
            lines.append(f'    {{{m["id"]},{m["width"]},{m["height"]},{m["tw"]},{m["th"]},'
                         f'{m["layers"]},NULL,ti99_solid_{i}}},')
        lines += ['    {0,0,0,0,0,0,NULL,NULL},', '};']
    else:
        lines += ['static const ConsoleMap console_maps[] = {',
                  '    {0,0,0,0,0,0,NULL,NULL},', '};']
    lines += ['#define CONSOLE_SCRIPT_TILE_COUNT 0',
              'static const uint16_t console_script_tiles[] = {0};', '']
    (project / 'game_console_assets.h').write_text('\n'.join(lines), encoding='utf-8')

    # VDP-specific compact tables consumed by the TI-99 backend.
    vdp = ['#pragma once', '#include <stdint.h>',
           f'#define TI99_MAP_COUNT {len(maps)}',
           f'#define TI99_IMAGE_COUNT {len(images)}',
           f'#define TI99_SKY_COLOR {sky_color}',
           f'#define TI99_SPRITE_COUNT {len(sprite_masks)}']
    for third in range(3):
        descs = block_data[third]
        vdp.append(f'#define TI99_BLOCK_COUNT_{third} {len(descs)}')
        pats, cols = [], []
        for desc in descs:
            pats.extend(desc[:8])
            cols.extend(desc[8:])
        emit_array(vdp, 'uint8_t', f'ti99_block_patterns_{third}', pats)
        emit_array(vdp, 'uint8_t', f'ti99_block_colors_{third}', cols)
    # Nibble-pack each 80-column map row (2 source blocks per byte).
    packed_slots = []
    for map_idx in range(len(maps)):
        for row in map_slots[map_idx]:
            for bx in range(0, 80, 2):
                packed_slots.append((row[bx] & 0x0F) | ((row[bx + 1] & 0x0F) << 4))
    emit_array(vdp, 'uint8_t', 'ti99_map_slots', packed_slots or [0])
    emit_array(vdp, 'uint8_t', 'ti99_sprite_lookup', sprite_lookup)
    emit_array(vdp, 'uint8_t', 'ti99_sprite_colors', sprite_colors or [0])
    mask_values = []
    for mask in sprite_masks:
        mask_values.extend(mask)
    emit_array(vdp, 'uint16_t', 'ti99_sprite_masks', mask_values or [0], per_line=8)
    vdp.append('')
    (project / 'game_ti99_vdp.h').write_text('\n'.join(vdp), encoding='ascii')

    graphics_bytes = sum(len(item['pixels']) * 2 for item in images)
    payload = {'images': images, 'assets': assets, 'maps': len(maps),
               'unsupported_audio': unsupported_audio,
               'graphics_bytes': graphics_bytes, 'audio_bytes': audio_bytes,
               'ti99_blocks': [len(block_data[i]) for i in range(3)],
               'ti99_sprites': len(sprite_masks)}
    (project / 'console_assets.json').write_text(json.dumps(payload, separators=(',', ':')),
                                                 encoding='utf-8')
    return payload

