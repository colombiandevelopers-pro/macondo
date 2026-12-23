#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Asset header for the Uzebox port (``src/ports/native/plat_uzebox.c``).

The Uzebox DAC shows one byte per pixel, BBGGGRRR (3 bits red, 3 green, 2
blue). Every asset is converted to that format and kept in flash (``__flash``):

  * background tiles: 8x8, 64 bytes, deduplicated (blank sky tile, 64 font
    glyphs on the sky colour, then the 8x8 quarters of the Tiled metatiles);
    VRAM index = ``UZE_NRAM`` + tile number, because the indices below
    ``UZE_NRAM`` select the RAM tiles used for sprite overlays;
  * map columns ``maco_col_N``: for every 8-pixel world column, the VRAM
    index of the 26 visible rows (world rows 4..29), shared between identical
    maps;
  * sprites: 16x16, 256 bytes per frame (deduplicated), ``MACO_UZE_KEY``
    marks transparent pixels;
  * tones: per-line phase steps for the kernel's square-wave channels
    (step = Hz * 65536 / 15734.26, the NTSC line rate).

Output names follow ``make_native_8bit_assets.py`` where the platform layer
shares code with the other ports (``maco_meta_solid``, ``maco_map_N``,
``maco_sprite_slot`` ...).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_native_8bit_assets import (  # noqa: E402
    ASSET_SPRITE, ASSET_SOUND, ASSET_TILE, ASSET_TILED, ASSET_MUSIC,
    FONT_FIRST, FONT_COUNT, glyph, read_pixels, split8, tiled_layer, c_array, resolve)

LINE_RATE = 28636360 / 1820.0
KEY = 0xC7                       # transparent sprite pixel (full red + full blue, no green)
COLS, ROWS = 28, 26
WHITE = 0xFF
SHADOW = 0x00


def rgb332(color):
    """(r, g, b) -> BBGGGRRR, rounded to the DAC levels uzem displays."""
    r, g, b = color
    return (round(b * 3 / 255) << 6) | (round(g * 7 / 255) << 3) | round(r * 7 / 255)


def dac_rgb(value):
    """BBGGGRRR -> (r, g, b) as the emulator palette shows it."""
    return ((value & 7) * 255 // 7, ((value >> 3) & 7) * 255 // 7, ((value >> 6) & 3) * 255 // 3)


def tone_step(freq):
    return min(65535, round(freq * 65536 / LINE_RATE)) if freq else 0


def parse_tones(path):
    notes = []
    for line in path.read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        freq, duration = map(int, line.split())
        if (freq and not 32 <= freq <= 7000) or not 1 <= duration <= 255:
            raise ValueError(f'invalid tone in {path}')
        notes.append((tone_step(freq), duration))
    if not 1 <= len(notes) <= 255:
        raise ValueError(f'{path} must contain 1..255 tones')
    return notes


def encode_tile(grid, sky):
    sky_value = rgb332(sky)
    return bytes(sky_value if c is None else rgb332(c) for row in grid for c in row)


def encode_sprite(image):
    out = bytearray()
    for row in image:
        for c in row:
            if c is None:
                out.append(KEY)
            else:
                v = rgb332(c)
                out.append(v - 1 if v == KEY else v)
    return bytes(out)


def font_tile(code, sky):
    sky_value = rgb332(sky)
    rows = glyph(code)
    return bytes(WHITE if v == 1 else SHADOW if v == 2 else sky_value for row in rows for v in row)


def build(program_assets, source, sky, cam_y=32, nram=32):
    """Return (header text, info dict)."""
    sprites, tile_png, maps, audio = [], None, [], {}
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind not in (ASSET_SPRITE, ASSET_TILE, ASSET_TILED, ASSET_SOUND, ASSET_MUSIC):
            raise ValueError(f'native uzebox: unsupported asset type {kind}: {path}')
        if kind == ASSET_SPRITE:
            image = read_pixels(path)
            if len(image) != 16 or any(len(row) != 16 for row in image):
                raise ValueError(f'native uzebox: sprites must be 16x16: {path}')
            if ident not in [s[0] for s in sprites]:
                sprites.append((ident, image))
        elif kind == ASSET_TILE and tile_png is None:
            tile_png = path
        elif kind == ASSET_TILED:
            maps.append(path)
        else:
            if path.suffix.lower() != '.m8t':
                raise ValueError(f'native uzebox: audio must use .m8t tones: {path}')
            audio.setdefault(kind, (ident, parse_tones(path)))
    if not sprites:
        sprites = [(0, [[None] * 16 for _ in range(16)])]
    if len(maps) > 3:
        raise ValueError('native uzebox: at most three Tiled maps are supported')
    first_row = cam_y // 8
    col_rows = 30 - first_row
    if col_rows != ROWS:
        raise ValueError(f'native uzebox: MACO_CAM_Y {cam_y} gives {col_rows} rows, expected {ROWS}')

    tiles, lookup = [], {}

    def add_tile(data):
        if data not in lookup:
            lookup[data] = len(tiles)
            tiles.append(data)
        return lookup[data]

    add_tile(encode_tile([[None] * 8 for _ in range(8)], sky))
    for code in range(FONT_FIRST, FONT_FIRST + FONT_COUNT):
        data = font_tile(code, sky)
        tiles.append(data)            # one tile per character, contiguous indices
        lookup.setdefault(data, len(tiles) - 1)

    metatiles, meta_solid, map_cells = [], [], []
    if maps:
        layers = [tiled_layer(p) for p in maps]
        solid_ids = layers[0][1]
        if any(solid != solid_ids for _, solid in layers):
            raise ValueError('native maps must share solid tile properties')
        map_cells = [cells for cells, _ in layers]
        if tile_png is None:
            raise ValueError('native uzebox: Tiled maps need a tile PNG asset')
        image = read_pixels(tile_png)
        columns = len(image[0]) // 16
        max_tile = max((c for cells in map_cells for c in cells), default=0)
        for tile_id in range(1, max_tile + 1):
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [r[tx * 16:tx * 16 + 16] for r in image[ty * 16:ty * 16 + 16]]
            metatiles.append([add_tile(encode_tile(split8(source_tile, qx, qy), sky))
                              for qy in (0, 8) for qx in (0, 8)])
            meta_solid.append(1 if (tile_id - 1) in solid_ids else 0)
    limit = 256 - nram
    if len(tiles) > limit:
        raise ValueError(f'native uzebox: {len(tiles)} background tiles exceed the {limit} flash tiles '
                         f'the 8-bit VRAM can index (256 minus {nram} RAM tiles)')
    meta_tile = [0, 0, 0, 0]
    for quarters in metatiles:
        meta_tile += quarters

    unique_maps, map_image_ids, map_columns = [], [], {}
    for n in range(max(1, len(map_cells))):
        cells = map_cells[n] if n < len(map_cells) else (map_cells[0] if map_cells else [0] * 600)
        image_id = next((i for i, existing in enumerate(unique_maps) if existing == cells), None)
        if image_id is None:
            image_id = len(unique_maps)
            unique_maps.append(cells)
            column = []
            for wc in range(80):
                for wr in range(first_row, 30):
                    meta = cells[(wr >> 1) * 40 + (wc >> 1)]
                    column.append(nram + meta_tile[meta * 4 + (wr & 1) * 2 + (wc & 1)])
            map_columns[image_id] = column
        map_image_ids.append(image_id)

    frames, frame_lookup, sprite_info = [], {}, []
    for ident, image in sprites:
        data = encode_sprite(image)
        if data not in frame_lookup:
            frame_lookup[data] = len(frames)
            frames.append(data)
        sprite_info.append((ident, frame_lookup[data]))
    if len(frames) > 255:
        raise ValueError('native uzebox: more than 255 sprite frames')

    lines = ['/* Generated by tools/make_uzebox_assets.py (Uzebox, BBGGGRRR, 1 byte per pixel) */',
             '#ifndef MACO_STDINT', '#include <stdint.h>', '#endif',
             f'#define MACO_UZE_NRAM {nram}',
             f'#define MACO_UZE_KEY 0x{KEY:02x}',
             f'#define MACO_UZE_SKY_TILE {nram}',
             '#define MACO_FONT_BASE 1', f'#define MACO_FONT_FIRST {FONT_FIRST}', f'#define MACO_FONT_COUNT {FONT_COUNT}',
             f'#define MACO_SPRITE_COUNT {len(sprite_info)}',
             f'#define MACO_SPRITE_FRAME_COUNT {len(frames)}',
             f'#define MACO_BG_TILE_COUNT {len(tiles)}',
             f'#define MACO_META_COUNT {len(metatiles)}',
             f'#ifndef MACO_MAP_COUNT\n#define MACO_MAP_COUNT {len(map_cells)}\n#endif',
             f'#define MACO_COL_ROWS {col_rows}']
    lines += c_array('uint8_t', 'maco_uze_tiles', [b for t in tiles for b in t], '0x{:02x}')
    lines += c_array('uint8_t', 'maco_uze_sprites', [b for f in frames for b in f], '0x{:02x}')
    top = max(i for i, _ in sprite_info)
    slot = [0xFF] * (top + 1)
    for n, (ident, _) in enumerate(sprite_info):
        slot[ident] = n
    lines += c_array('uint8_t', 'maco_sprite_slot', slot)
    lines += c_array('uint8_t', 'maco_sprite_base', [f for _, f in sprite_info])
    lines.append(f'#define MACO_SPRITE_ID_MAX {top}')
    lines += c_array('uint8_t', 'maco_meta_solid', [0] + meta_solid)
    for image_id, cells in enumerate(unique_maps):
        lines += c_array('uint8_t', f'maco_map_{image_id}', cells)
        lines += c_array('uint8_t', f'maco_col_{image_id}', map_columns[image_id])
    for dst in (1, 2):
        if dst >= len(map_image_ids) or map_image_ids[dst] == map_image_ids[0]:
            src = 0
        elif map_image_ids[dst] == map_image_ids[1]:
            src = 1
        else:
            continue
        if dst != src:
            lines.append(f'#define maco_map_{dst} maco_map_{src}')
            lines.append(f'#define maco_col_{dst} maco_col_{src}')
    for kind, prefix in ((ASSET_MUSIC, 'music'), (ASSET_SOUND, 'sfx')):
        ident, notes = audio.get(kind, (0, [(0, 1)]))
        lines.append(f'#define MACO_{prefix.upper()}_ID {ident}')
        lines.append(f'#define MACO_{prefix.upper()}_LEN {len(notes)}')
        lines += c_array('uint16_t', f'maco_{prefix}_step', [n[0] for n in notes])
        lines += c_array('uint8_t', f'maco_{prefix}_frames', [n[1] for n in notes])
    text = '\n'.join(lines) + '\n'
    import re
    text = re.sub(r'static const (uint8_t|uint16_t) (\w+)\[', r'static const __flash \1 \2[', text)
    info = {'flash_tiles': len(tiles), 'sprite_frames': len(frames), 'maps': len(unique_maps),
            'tile_bytes': 64 * len(tiles), 'sprite_bytes': 256 * len(frames)}
    return text, info
