#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Asset header for the Level 2 Motorola 6809 ports (Dragon 32/64, Thomson MO5).

Both ports draw the playfield from 8x8 cells in a linear bitmap, so they share
the cell/column/sprite pipeline of the Oric port; only the pixel encoding
differs.

dragon   PMODE 4 (256x192, 1 bit per pixel, black + buff).  Colours are
         converted to luminance and ordered-dithered with a 4x4 Bayer matrix
         (gamma 0.6); the sky colour and transparent pixels are black.  Tiles
         are 8 bytes (one byte per row).  Sprites are 16x16, 1 bit per pixel,
         2 bytes per row, stored normal and mirrored (64 bytes per frame); the
         6809 blitter ORs them in (no mask) at any pixel column with MUL shifts.
thomson  MO5 320x200 forme + colour banks (see ``_thomson_*``).

Output names follow ``make_native_8bit_assets.py`` so ``maco_core.c`` and the
generated game code link unchanged.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_native_8bit_assets import (  # noqa: E402
    ASSET_SPRITE, ASSET_SOUND, ASSET_TILE, ASSET_TILED, ASSET_MUSIC,
    FONT_FIRST, FONT_COUNT, glyph, read_pixels, split8, tiled_layer, c_array, resolve)

BAYER4 = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
GAMMA = 0.6
PORTS = ('dragon', 'thomson')
COLUMN_PORT_ROWS = {'dragon': 22, 'thomson': 23}   # playfield rows under the 2-row HUD
CELL_ROWS = {'dragon': 24, 'thomson': 25}
COL_FIRST_ROW = {'dragon': 8, 'thomson': 7}        # world row shown in the first playfield row


def luminance(color):
    r, g, b = color
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def near(color, other, tolerance=10):
    return all(abs(a - b) <= tolerance for a, b in zip(color, other))


def dither_bit(color, sky, x, y, sprite=False):
    """1-bit ordered dither of one pixel; transparent and sky pixels stay off.

    Sprites sit on a black sky, so their opaque pixels are lifted
    (0.45 + 0.55 * level): bodies read as light silhouettes while near-black
    outline pixels (luminance < 0.12) stay off and keep the shape readable."""
    if color is None or (not sprite and near(color, sky)):
        return 0
    lum = luminance(color)
    level = lum ** GAMMA
    if sprite:
        if lum < 0.12:
            return 0
        level = 0.45 + 0.55 * level
    return 1 if level * 16.0 > BAYER4[y & 3][x & 3] + 0.5 else 0


def parse_tones(path, hz_to_period):
    notes = []
    for line in path.read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        freq, duration = map(int, line.split())
        if (freq and not 64 <= freq <= 4000) or not 1 <= duration <= 255:
            raise ValueError(f'invalid tone in {path}')
        notes.append((hz_to_period(freq) if freq else 0, duration))
    if not 1 <= len(notes) <= 255:
        raise ValueError(f'{path} must contain 1..255 tones')
    return notes


# Dragon tone generator (dragon_fast.s drg_wait_vsync): per half period the loop
# toggles the DAC and checks the field tick (EORA, STA, TFR, LDX, CMPX, BEQ:
# 29 cycles) and runs ``period`` iterations of LEAX/BNE (8 cycles each).  The
# program runs from RAM at the normal SAM rate: 14.218 MHz / 16 on a PAL Dragon.
DRAGON_CLOCK = 888625.0
DRAGON_TONE_OVERHEAD = 29
DRAGON_TONE_CALIBRATION = 1.0      # measured/expected frequency ratio (see LEVEL2_PORTS.md)


def dragon_period(freq):
    cycles = DRAGON_CLOCK * DRAGON_TONE_CALIBRATION / (2.0 * freq)
    return max(1, min(65535, round((cycles - DRAGON_TONE_OVERHEAD) / 8.0)))


def reverse16(value):
    return int(f'{value:016b}'[::-1], 2)


def _dragon_tile(grid, sky):
    """8x8 pixel grid -> 8 bytes, one per row, bit 7 = leftmost pixel."""
    out = bytearray()
    for y in range(8):
        byte = 0
        for x in range(8):
            byte |= dither_bit(grid[y][x], sky, x, y) << (7 - x)
        out.append(byte)
    return bytes(out)


def _dragon_sprite(image, sky):
    """16x16 image -> 64 bytes: 16 rows x (d0 d1) normal, then mirrored.

    The Dragon blitter ORs sprites into the bitmap (no mask): the PMODE 4 sky
    is black, so only pixels over dithered map tiles are affected."""
    frames = []
    for mirror in (False, True):
        out = bytearray()
        for y in range(16):
            data = 0
            for x in range(16):
                if dither_bit(image[y][x], sky, x, y, sprite=True):
                    data |= 1 << (15 - x)
            if mirror:
                data = reverse16(data)
            out += bytes((data >> 8, data & 255))
        frames.append(bytes(out))
    return b''.join(frames)


def build(program_assets, source, port, sky, cam_y=64):
    """Return the C header text for ``port`` ('dragon' or 'thomson')."""
    if port not in PORTS:
        raise ValueError(f'make_6809_assets: unsupported port {port}')
    if port == 'thomson':
        import make_thomson_assets
        return make_thomson_assets.build(program_assets, source, sky, cam_y)
    sprites, tile_png, maps, audio = [], None, [], {}
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind not in (ASSET_SPRITE, ASSET_TILE, ASSET_TILED, ASSET_SOUND, ASSET_MUSIC):
            raise ValueError(f'native {port}: unsupported asset type {kind}: {path}')
        if kind == ASSET_SPRITE:
            image = read_pixels(path)
            if len(image) != 16 or any(len(row) != 16 for row in image):
                raise ValueError(f'native {port}: sprites must be 16x16: {path}')
            if ident not in [s[0] for s in sprites]:
                sprites.append((ident, image))
        elif kind == ASSET_TILE and tile_png is None:
            tile_png = path
        elif kind == ASSET_TILED:
            maps.append(path)
        else:
            if path.suffix.lower() != '.m8t':
                raise ValueError(f'native {port}: audio must use .m8t tones: {path}')
            audio.setdefault(kind, (ident, parse_tones(path, dragon_period)))
    if not sprites:
        sprites = [(0, [[None] * 16 for _ in range(16)])]
    if len(maps) > 3:
        raise ValueError(f'native {port}: at most three Tiled maps are supported')

    first_row = cam_y // 8
    col_rows = 30 - first_row
    if col_rows != COLUMN_PORT_ROWS[port]:
        raise ValueError(f'native {port}: MACO_CAM_Y {cam_y} gives {col_rows} playfield rows, expected {COLUMN_PORT_ROWS[port]}')

    # Background tiles: 0 = blank, 1..64 = font, then deduplicated map quarters.
    bg_tiles, bg_lookup = [], {}

    def add_tile(data):
        if data not in bg_lookup:
            bg_lookup[data] = len(bg_tiles)
            bg_tiles.append(data)
        return bg_lookup[data]

    add_tile(bytes(8))
    for code in range(FONT_FIRST, FONT_FIRST + FONT_COUNT):
        rows = glyph(code)
        data = bytes(sum((1 if rows[y][x] == 1 else 0) << (7 - x) for x in range(8)) for y in range(8))
        bg_tiles.append(data)        # one tile per character, indices stay contiguous
        bg_lookup.setdefault(data, len(bg_tiles) - 1)
    font_count = len(bg_tiles)

    metatiles, meta_solid, map_cells = [], [], []
    if maps:
        layers = [tiled_layer(p) for p in maps]
        solid_ids = layers[0][1]
        if any(solid != solid_ids for _, solid in layers):
            raise ValueError('native maps must share solid tile properties')
        map_cells = [cells for cells, _ in layers]
        if tile_png is None:
            raise ValueError(f'native {port}: Tiled maps need a tile PNG asset')
        image = read_pixels(tile_png)
        columns = len(image[0]) // 16
        max_tile = max((c for cells in map_cells for c in cells), default=0)
        for tile_id in range(1, max_tile + 1):
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [r[tx * 16:tx * 16 + 16] for r in image[ty * 16:ty * 16 + 16]]
            quarters = [add_tile(_dragon_tile(split8(source_tile, qx, qy), sky)) for qy in (0, 8) for qx in (0, 8)]
            metatiles.append(quarters)
            meta_solid.append(1 if (tile_id - 1) in solid_ids else 0)
    if len(bg_tiles) > 253:
        raise ValueError(f'native {port}: {len(bg_tiles)} background tiles exceed the 253 the cell shadow can index')
    meta_tile = [0, 0, 0, 0]
    for quarters in metatiles:
        meta_tile += quarters
    meta_solid_values = [0] + meta_solid

    unique_maps, map_image_ids, map_columns = [], [], {}
    for n in range(max(1, len(map_cells))):
        cells = map_cells[n] if n < len(map_cells) else (map_cells[0] if map_cells else [0] * 600)
        image_id = next((i for i, existing in enumerate(unique_maps) if existing == cells), None)
        if image_id is None:
            image_id = len(unique_maps)
            unique_maps.append(cells)
            tiles = []
            for wc in range(80):
                for wr in range(first_row, 30):
                    meta = cells[(wr >> 1) * 40 + (wc >> 1)]
                    tiles.append(meta_tile[meta * 4 + (wr & 1) * 2 + (wc & 1)])
            map_columns[image_id] = tiles
        map_image_ids.append(image_id)

    # Sprite frames, deduplicated.
    sprite_frames, frame_lookup, sprite_info = [], {}, []
    for ident, image in sprites:
        data = _dragon_sprite(image, sky)
        if data not in frame_lookup:
            frame_lookup[data] = len(sprite_frames)
            sprite_frames.append(data)
        sprite_info.append((ident, frame_lookup[data]))
    if len(sprite_frames) > 255:
        raise ValueError(f'native {port}: more than 255 sprite frames')

    lines = ['/* Generated by tools/make_6809_assets.py (Dragon PMODE 4, 1 bit per pixel) */',
             '#ifndef MACO_STDINT', '#include <stdint.h>', '#endif',
             '#define MACO_FONT_BASE 1', f'#define MACO_FONT_FIRST {FONT_FIRST}', f'#define MACO_FONT_COUNT {FONT_COUNT}',
             f'#define MACO_SPRITE_COUNT {len(sprite_info)}',
             f'#define MACO_SPRITE_FRAME_COUNT {len(sprite_frames)}',
             f'#define MACO_BG_TILE_COUNT {len(bg_tiles)}',
             f'#define MACO_META_COUNT {len(metatiles)}',
             f'#ifndef MACO_MAP_COUNT\n#define MACO_MAP_COUNT {len(map_cells)}\n#endif',
             f'#define MACO_COL_ROWS {col_rows}']
    lines += c_array('uint8_t', 'maco_dragon_tiles', [b for tile in bg_tiles for b in tile], '0x{:02x}')
    lines += c_array('uint8_t', 'maco_dragon_sprites', [b for frame in sprite_frames for b in frame], '0x{:02x}')
    top = max(i for i, _ in sprite_info)
    slot = [0xFF] * (top + 1)
    for n, (ident, _) in enumerate(sprite_info):
        slot[ident] = n
    lines += c_array('uint8_t', 'maco_sprite_slot', slot)
    lines += c_array('uint8_t', 'maco_sprite_base', [f for _, f in sprite_info])
    lines.append(f'#define MACO_SPRITE_ID_MAX {top}')
    lines += c_array('uint8_t', 'maco_meta_solid', meta_solid_values)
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
    lines.append('#define maco_unpack_rom()')
    for kind, prefix in ((ASSET_MUSIC, 'music'), (ASSET_SOUND, 'sfx')):
        ident, notes = audio.get(kind, (0, [(0, 1)]))
        lines.append(f'#define MACO_{prefix.upper()}_ID {ident}')
        lines.append(f'#define MACO_{prefix.upper()}_LEN {len(notes)}')
        lines += c_array('uint16_t', f'maco_{prefix}_period', [n[0] for n in notes])
        lines += c_array('uint8_t', f'maco_{prefix}_frames', [n[1] for n in notes])
    return '\n'.join(lines) + '\n'
