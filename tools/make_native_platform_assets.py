# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Assets for the native TMS9918 and Jaguar platform layers (no runtime decoder)."""
from collections import Counter
from pathlib import Path
from make_native_8bit_assets import (read_pixels, tiled_layer, glyph, c_array, parse_tones, SKY_DEFAULT)
from pack_rom_resources import resolve

TMS_COLORS = [(0, 0, 0), (0, 0, 0), (33, 200, 66), (94, 220, 120),
              (84, 85, 237), (125, 118, 252), (212, 82, 77), (66, 235, 245),
              (252, 85, 84), (255, 121, 120), (212, 193, 84), (230, 206, 128),
              (33, 176, 59), (201, 91, 186), (204, 204, 204), (255, 255, 255)]


def nearest(color):
    return min(range(1, 16), key=lambda i: sum((a - b) ** 2 for a, b in zip(color, TMS_COLORS[i])))


def rgb(color):
    if color is None:
        return 0
    r, g, b = color
    return ((r >> 3) << 11) | ((b >> 3) << 6) | (g >> 2) or 1


def encode_rle16(values):
    """Encode RGB565 pixels as little-endian (run length, pixel) pairs."""
    encoded = bytearray()
    offset = 0
    while offset < len(values):
        value = values[offset]
        count = 1
        while offset + count < len(values) and values[offset + count] == value and count < 0xffff:
            count += 1
        encoded.extend((count & 255, count >> 8, value & 255, value >> 8))
        offset += count
    return bytes(encoded)


def build(assets, source, port, map_overlay=False):
    tms = port in ('sg1000', 'coleco', 'msx')
    sprites, sprite_shifts, maps, tileset, audio = [], {}, [], None, {}
    for ident, kind, rel in assets:
        path = resolve(source, rel)
        if kind == 1:
            image = read_pixels(path)
            if port != 'jaguar' and (len(image) != 16 or any(len(r) != 16 for r in image)):
                raise ValueError(f'native {port}: sprites must be 16x16: {path}')
            if port == 'jaguar' and image and image[0]:
                sh, sw = len(image), len(image[0])
                if sw > 512 or sh > 512:
                    if sw >= sh:
                        nw, nh = 512, max(1, (sh * 512) // sw)
                    else:
                        nh, nw = 512, max(1, (sw * 512) // sh)
                    image = [[image[(y * sh) // nh][(x * sw) // nw] for x in range(nw)]
                             for y in range(nh)]
                    ratio = max(1, round(max(sw, sh) / 512))
                    if ratio >= 2:
                        sprite_shifts[ident] = (ratio - 1).bit_length()
            sprites.append((ident, image))
        elif kind == 3:
            if tileset is not None:
                raise ValueError(f'native {port}: only one tile PNG is supported')
            tileset = read_pixels(path)
        elif kind == 4:
            maps.append(tiled_layer(path))
        elif kind in (2, 6):
            if path.suffix.lower() != '.m8t':
                raise ValueError(f'native {port}: audio must be .m8t: {path}')
            if kind in audio:
                # Keep the first sound / music asset on single-channel ports,
                # matching make_native_8bit_assets.py.
                kind_label = 'music' if kind == 6 else 'sound'
                print(f'[{port.upper()}] extra {kind_label} asset #{ident} skipped '
                      f'({path.name}; port keeps first {kind_label})')
                continue
            notes = parse_tones(path, 'sms')
            if not tms:
                notes = [(int(line.split('#')[0].split()[0]), duration)
                         for line, (_, duration) in zip(
                             [s for s in path.read_text().splitlines() if s.split('#')[0].strip()], notes)]
            audio[kind] = (ident, notes)
        else:
            raise ValueError(f'native {port}: unsupported asset type {kind}: {path}')
    if not sprites:
        sprites = [(0, [[None] * 16 for _ in range(16)])]
    if (tms and len(maps) > 100) or (maps and tileset is None):
        raise ValueError(f'native {port}: needs sprites and at most 100 maps with a tileset')
    cells = [m[0] for m in maps]
    map_widths = [len(c) // 15 if c else 40 for c in cells]
    solid = maps[0][1] if maps else set()
    if any(m[1] != solid for m in maps):
        raise ValueError('native maps must share solid tile properties')
    if len(set(map_widths)) > 1:
        raise ValueError('native maps must share the same width')
    count = max((c for m in cells for c in m), default=0)
    if tms and map_overlay and tileset:
        count = max(count, (len(tileset[0]) // 16) * (len(tileset) // 16))
    lines = ['/* Generated native assets. */', '#include <stdint.h>',
             '#ifndef MACO_MAP_COUNT', f'#define MACO_MAP_COUNT {len(maps)}', '#endif',
             f'#define MACO_META_COUNT {count}',
             f'#define MACO_SPRITE_ID_MAX {max(i for i, _ in sprites)}',
             f'#define MACO_SKY_COLOR {nearest(SKY_DEFAULT) if tms else rgb(SKY_DEFAULT)}']
    if tms:
        map_names = []
        unique_maps = []
        for idx, grid in enumerate(cells if cells else [[0] * 600]):
            existing = next((i for i, prev in enumerate(unique_maps) if prev[1] == grid), None)
            if existing is not None:
                name = unique_maps[existing][0]
                if idx == 1:
                    lines.append(f'#define maco_map_1 {name}')
                map_names.append(name)
            else:
                name = f'maco_map_{idx}'
                lines += c_array('uint8_t', name, grid)
                unique_maps.append((name, grid))
                map_names.append(name)
        if len(map_names) == 1:
            lines.append('#define maco_map_1 maco_map_0')
        lines.append(f'static const uint8_t *const maco_maps[{len(map_names)}] = {{ {", ".join(map_names)} }};')
    else:
        map_names = []
        unique_maps = []
        for idx, grid in enumerate(cells if cells else [[0] * 600]):
            existing = next((i for i, prev in enumerate(unique_maps) if prev[1] == grid), None)
            if existing is not None:
                name = unique_maps[existing][0]
                if idx == 1:
                    lines.append(f'#define maco_map_1 {name}')
                map_names.append(name)
            else:
                name = f'maco_map_{idx}'
                lines += c_array('uint8_t', name, grid)
                unique_maps.append((name, grid))
                map_names.append(name)
        if len(map_names) == 1:
            lines.append('#define maco_map_1 maco_map_0')
        lines.append(f'static const uint8_t *const maco_maps[{len(map_names)}] = {{ {", ".join(map_names)} }};')
    lines += c_array('uint8_t', 'maco_meta_solid', [0] + [int(i in solid) for i in range(count)])
    tiles = [[[SKY_DEFAULT] * 16 for _ in range(16)]]
    if tileset:
        cols = len(tileset[0]) // 16
        for i in range(count):
            tx, ty = i % cols * 16, i // cols * 16
            tile = [row[tx:tx + 16] for row in tileset[ty:ty + 16]]
            if len(tile) != 16 or any(len(row) != 16 for row in tile):
                raise ValueError('Tiled map references a tile outside the tileset')
            tiles.append([[c or SKY_DEFAULT for c in row] for row in tile])
    if tms:
        patterns, colors = [], []
        # One blank plus 64 ASCII tiles, then four quarters per metatile.
        grids = [[[SKY_DEFAULT] * 8 for _ in range(8)]]
        for c in range(32, 96):
            grids.append([[(255, 255, 255) if v == 1 else SKY_DEFAULT for v in row] for row in glyph(c)])
        # Deduplicate identical 8x8 quadrants across metatiles so TMS9918
        # ports (MSX, SG-1000, ColecoVision) fit more metatiles in 256 patterns.
        grid_lookup = {tuple(tuple(r) for r in g): idx for idx, g in enumerate(grids)}
        meta = [0] * 4
        for tile in tiles[1:]:
            for y in (0, 8):
                for x in (0, 8):
                    q = [row[x:x + 8] for row in tile[y:y + 8]]
                    key = tuple(tuple(r) for r in q)
                    idx = grid_lookup.get(key)
                    if idx is None:
                        idx = len(grids)
                        grid_lookup[key] = idx
                        grids.append(q)
                    meta.append(idx)
        if len(grids) > 256:
            raise ValueError(
                f'TMS9918 background uses {len(grids)} unique 8x8 patterns '
                f'(exceeds 256; free {len(grids) - 256})')
        from tms_scroll_assets import generate
        encoded, rows, level_rows, meta_patterns = generate(
            grids, meta, cells, nearest, TMS_COLORS, allow_static_fallback=True)
        first_row = min((index // 40 * 2 for level in cells for index, cell in enumerate(level) if cell and index // 40 >= 4), default=29)
        address = 0x1800 + (first_row - 6) * 32
        lines += [f'#define MACO_BG_TILE_COUNT {len(encoded)}', f'#define MACO_SCROLL_ROW_COUNT {len(rows)}',
                  f'#define MACO_SCROLL_FIRST_ROW {first_row}', f'#define MACO_SCROLL_ROWS {30 - first_row}',
                  f'#define MACO_SCROLL_VRAM_LO {address & 255}', f'#define MACO_SCROLL_VRAM_HI {(address >> 8) | 0x40}']
        lines += c_array('uint8_t', 'maco_bg_tiles', b''.join(p for p, _ in encoded))
        lines += c_array('uint8_t', 'maco_bg_colors', b''.join(c for _, c in encoded))
        if map_overlay or len(cells) > 2:
            lines += c_array('uint8_t', 'maco_meta_tile', meta_patterns)
        lines += c_array('uint8_t', 'maco_scroll_data', b''.join(rows))
        for n in range(min(2, len(level_rows))):
            lines.append(f'static const uint8_t *const maco_scroll_rows_{n}[176] = {{')
            for phase in range(8):
                lines.append('    ' + ', '.join(f'maco_scroll_data + {row * 640 + phase * 80}' for row in level_rows[n]) + ',')
            lines.append('};')
        spr_patterns, spr_colors = [], []
        for _, image in sprites:
            opaque = [c for row in image for c in row if c is not None]
            spr_colors.append(nearest(Counter(opaque).most_common(1)[0][0]) if opaque else 15)
            for grid in (image, [list(reversed(row)) for row in image]):
                for x in (0, 8):
                    for row in grid:
                        bits = 0
                        for c in row[x:x + 8]:
                            bits = bits * 2 + int(c is not None)
                        spr_patterns.append(bits)
        if len(spr_patterns) > 2048:
            raise ValueError('TMS9918 sprite patterns exceed VRAM')
        lines += c_array('uint8_t', 'maco_sprite_tiles', spr_patterns)
        lines += c_array('uint8_t', 'maco_sprite_color', spr_colors)
    else:
        lines += ['#include "console_assets.h"']
        # Store 64x64 blocks and decode only the visible/cacheable blocks at
        # runtime. A 20-block cache covers the viewport; maps stay compressed.
        map_w_cells = map_widths[0] if map_widths else 40
        map_w_px = map_w_cells * 16
        block_cols = (map_w_px + 63) // 64
        blocks_per_map = block_cols * 4
        level_images = []
        level_image_ids = []
        for n in range(max(1, len(cells))):
            grid = cells[n] if n < len(cells) else (cells[0] if cells else [0] * 600)
            pixels = [rgb(tiles[grid[(y >> 4) * map_w_cells + (x >> 4)]][y & 15][x & 15])
                      for y in range(240) for x in range(map_w_px)]
            image_id = next((i for i, existing in enumerate(level_images) if existing == pixels), None)
            if image_id is None:
                image_id = len(level_images)
                level_images.append(pixels)
            level_image_ids.append(image_id)

        block_payloads = []
        block_payload_ids = {}
        level_blocks = []
        for pixels in level_images:
            block_ids = []
            for block_y in range(0, 240, 64):
                for block_col in range(block_cols):
                    block_x = block_col * 64
                    values = [pixels[(block_y + y) * map_w_px + block_x + x]
                              if block_y + y < 240 and block_x + x < map_w_px else 0
                              for y in range(64) for x in range(64)]
                    compressed = encode_rle16(values)
                    if len(compressed) < len(values) * 2:
                        payload, is_rle = compressed, 1
                    else:
                        payload = bytearray()
                        for value in values:
                            payload.extend((value & 255, value >> 8))
                        payload, is_rle = bytes(payload), 0
                    key = (is_rle, payload)
                    block_id = block_payload_ids.get(key)
                    if block_id is None:
                        block_id = len(block_payloads)
                        block_payload_ids[key] = block_id
                        block_payloads.append((payload, is_rle))
                    block_ids.append(block_id)
            level_blocks.append(block_ids)

        for block_id, (payload, _is_rle) in enumerate(block_payloads):
            lines += c_array('uint8_t', f'maco_level_block_data_{block_id}', payload, '0x{:02x}')
        stored_level_bytes = sum(len(payload) for payload, _ in block_payloads)
        stored_level_bytes += len(level_images) * (blocks_per_map * 4 + blocks_per_map * 2 + blocks_per_map)
        for image_id, block_ids in enumerate(level_blocks):
            lines.append(f'static const uint8_t *const maco_level_blocks_{image_id}[{blocks_per_map}] = {{')
            lines.extend(f'    maco_level_block_data_{block_id},' for block_id in block_ids)
            lines.append('};')
            lines += c_array('uint16_t', f'maco_level_block_sizes_{image_id}',
                             [len(block_payloads[block_id][0]) for block_id in block_ids])
            lines += c_array('uint8_t', f'maco_level_block_rle_{image_id}',
                             [block_payloads[block_id][1] for block_id in block_ids])
        if len(level_images) == 1:
            lines += ['#define maco_level_blocks_1 maco_level_blocks_0',
                      '#define maco_level_block_sizes_1 maco_level_block_sizes_0',
                      '#define maco_level_block_rle_1 maco_level_block_rle_0']
        first_image = level_image_ids[0]
        second_image = level_image_ids[1] if len(level_image_ids) > 1 else first_image
        lines += [f'#define MACO_LEVEL_MAP_0 {first_image}',
                  f'#define MACO_LEVEL_MAP_1 {second_image}',
                  f'#define MACO_LEVEL_IMAGE_COUNT {len(level_images)}',
                  f'#define MACO_LEVEL_STORAGE_BYTES {stored_level_bytes}u',
                  f'#define MACO_LEVEL_MAP_WIDTH {map_w_cells}',
                  f'#define MACO_LEVEL_BLOCK_COLS {block_cols}',
                  f'#define MACO_LEVEL_BLOCKS_PER_MAP {blocks_per_map}',
                  '#define MACO_LEVEL_BLOCK_PIXELS 4096']
        lines += c_array('uint8_t', 'maco_level_map_ids', level_image_ids)
        lines.append(f'static const uint8_t *const *const maco_level_blocks_table[{len(level_images)}] = {{ ' +
                     ', '.join(f'maco_level_blocks_{i}' for i in range(len(level_images))) + ' };')
        lines.append(f'static const uint16_t *const maco_level_block_sizes_table[{len(level_images)}] = {{ ' +
                     ', '.join(f'maco_level_block_sizes_{i}' for i in range(len(level_images))) + ' };')
        lines.append(f'static const uint8_t *const maco_level_block_rle_table[{len(level_images)}] = {{ ' +
                     ', '.join(f'maco_level_block_rle_{i}' for i in range(len(level_images))) + ' };')
        for n, tile in enumerate(tiles):
            lines += c_array('uint16_t', f'maco_tile_pixels_{n}', [rgb(c) for row in tile for c in row])
        lines += ['static const ConsoleImage maco_tiles[] = {']
        lines += [f'    {{16,16,maco_tile_pixels_{n},0,0,NULL}},' for n in range(len(tiles))]
        lines += ['};']
        # Pre-mirror small sprites so the Jaguar blitter never falls back to a CPU loop.
        # Large Mode 7 textures/skies share slot 0 to avoid doubling RAM usage.
        sprite_entries = []
        for n, (ident, image) in enumerate(sprites):
            sh = len(image)
            sw = len(image[0]) if sh else 0
            shift = sprite_shifts.get(ident, 0)
            lines += c_array('uint16_t', f'maco_sprite_pixels_{n}_0', [rgb(c) for row in image for c in row])
            if sw <= 64 and sh <= 64:
                flipped = [list(reversed(row)) for row in image]
                lines += c_array('uint16_t', f'maco_sprite_pixels_{n}_1', [rgb(c) for row in flipped for c in row])
                slot1 = f'maco_sprite_pixels_{n}_1'
            else:
                slot1 = f'maco_sprite_pixels_{n}_0'
            sprite_entries.append(
                f'    {{{{{sw},{sh},maco_sprite_pixels_{n}_0,{shift},0,NULL}},'
                f'{{{sw},{sh},{slot1},{shift},0,NULL}}}},'
            )
        lines += ['static const ConsoleImage maco_sprites[][2] = {']
        lines += sprite_entries
        lines += ['};']
    top = max(i for i, _ in sprites)
    slot = [255] * (top + 1)
    for n, (ident, _) in enumerate(sprites):
        slot[ident] = n
    lines += c_array('uint8_t', 'maco_sprite_slot', slot)
    for kind, prefix in ((6, 'music'), (2, 'sfx')):
        ident, notes = audio.get(kind, (0, [(0, 1)]))
        lines += [f'#define MACO_{prefix.upper()}_ID {ident}', f'#define MACO_{prefix.upper()}_LEN {len(notes)}']
        lines += c_array('uint16_t', f'maco_{prefix}_period', [p for p, _ in notes])
        lines += c_array('uint8_t', f'maco_{prefix}_frames', [f for _, f in notes])
    text = '\n'.join(lines) + '\n'
    if not tms:
        import re
        text = re.sub(r'(static const uint16_t \w+\[\d+\]) =', r'\1 __attribute__((aligned(8))) =', text)
    return text
