#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Asset header for the Thomson MO5 port (plat_thomson.c).

MO5 video: 320x200, 40 bytes per line. Every 8x1 pixel run has a "forme"
byte (one bit per pixel, bit 7 leftmost) and a "couleur" byte at the same
address in the other bank ($A7C0 bit 0): high nybble = colour of the set
bits, low nybble = colour of the clear bits, both indices into the fixed
16-colour palette below (Theodore/DCMO5 RGB levels through the EF9369 gamma
table).

Colour-clash plan (two colours per 8x1 run):
  * map tiles: every pixel is quantised to the nearest palette colour
    (transparent = sky); per 8-pixel row the two most frequent colours are
    kept (the sky becomes the background colour when it is one of them) and
    every pixel takes the nearer of the two.
  * font: white ink on the sky colour.
  * sprites: one ink colour per sprite row (the most frequent opaque,
    non-black colour of that row); opaque non-black pixels are set bits and
    are ORed into the forme bytes (no mask). Drawn into the bitmap, the
    sprite row's ink replaces the foreground colour of the 1..3 bytes it covers and the
    background colour of the tile stays (so black outline pixels show the
    tile background). Tile foreground pixels next to a sprite inside the
    same byte take the sprite ink (documented clash).
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_native_8bit_assets import (  # noqa: E402
    ASSET_SPRITE, ASSET_SOUND, ASSET_TILE, ASSET_TILED, ASSET_MUSIC,
    FONT_FIRST, FONT_COUNT, glyph, read_pixels, split8, tiled_layer, c_array, resolve)

_LEVELS = (0, 100, 127, 147, 163, 179, 191, 203, 215, 223, 231, 239, 243, 247, 251, 255)
_R = (0, 15, 0, 15, 0, 15, 0, 15, 7, 10, 3, 10, 3, 10, 7, 11)
_G = (0, 0, 15, 15, 0, 0, 15, 15, 7, 3, 10, 10, 3, 3, 14, 3)
_B = (0, 0, 0, 0, 15, 15, 15, 15, 7, 3, 3, 3, 10, 10, 14, 0)
MO5_PALETTE = tuple((_LEVELS[r], _LEVELS[g], _LEVELS[b]) for r, g, b in zip(_R, _G, _B))
BLACK, WHITE = 0, 7
CAM_Y = 56                      # 23 playfield rows (world rows 7..29) under a 2-row HUD
COL_ROWS = 23


def nearest(color, exclude=None):
    r, g, b = color
    return min((i for i in range(16) if i != exclude), key=lambda i: (MO5_PALETTE[i][0] - r) ** 2 * 3
               + (MO5_PALETTE[i][1] - g) ** 2 * 4 + (MO5_PALETTE[i][2] - b) ** 2 * 2)


def _dist(a, b):
    pa, pb = MO5_PALETTE[a], MO5_PALETTE[b]
    return (pa[0] - pb[0]) ** 2 * 3 + (pa[1] - pb[1]) ** 2 * 4 + (pa[2] - pb[2]) ** 2 * 2


def encode_row(indices, sky):
    """8 palette indices -> (forme, couleur, lost pixels)."""
    counts = Counter(indices).most_common()
    if len(counts) == 1:
        c = counts[0][0]
        return 0, (c << 4) | c, 0
    a, b = counts[0][0], counts[1][0]
    bg, fg = (a, b) if a == sky or b != sky else (b, a)
    forme, lost = 0, 0
    for x, c in enumerate(indices):
        if c not in (bg, fg):
            lost += 1
        if c == fg or (c != bg and _dist(c, fg) < _dist(c, bg)):
            forme |= 0x80 >> x
    return forme, (fg << 4) | bg, lost


def encode_tile(grid, sky):
    formes, colours, lost = [], [], 0
    for row in grid:
        f, c, n = encode_row([sky if p is None else nearest(p) for p in row], sky)
        formes.append(f)
        colours.append(c)
        lost += n
    return bytes(formes + colours), lost


def encode_sprite(image, sky):
    """16 rows x (d0, d1, ink << 4), then the mirrored frame: 96 bytes.

    ink = the most frequent opaque colour of the row (black included); an
    opaque pixel is set when it is nearer to the ink than to the sky, so a
    light detail inside a dark row (eyes, highlights) shows the background.
    The sprite is ORed in (no mask), like the Dragon port."""
    rows = []
    for y in range(16):
        # Sprite pixels never take the sky colour (it would make them vanish).
        q = [None if p is None else nearest(p, exclude=sky) for p in image[y]]
        opaque = [c for c in q if c is not None]
        ink = Counter(opaque).most_common(1)[0][0] if opaque else WHITE
        data = 0
        for x, c in enumerate(q):
            if c is not None and (c == ink or _dist(c, ink) <= _dist(c, sky)):
                data |= 0x8000 >> x
        rows.append((data, ink))
    out = bytearray()
    for mirror in (False, True):
        for data, ink in rows:
            if mirror:
                data = int(f'{data:016b}'[::-1], 2)
            out += bytes((data >> 8, data & 255, ink << 4))
    return bytes(out)


def thomson_period(freq):
    """Buzzer half-period loop count for plat_thomson.c / thomson_fast.s.

    Per half period the wait loop spends THOMSON_TONE_OVERHEAD cycles (toggle
    $A7C1 bit 0, test the frame-sync bit) plus 8 cycles per LEAX/BNE
    iteration; the MO5 6809 runs at 1 MHz."""
    cycles = 1000000.0 / (2.0 * freq)
    return max(1, min(65535, round((cycles - THOMSON_TONE_OVERHEAD) / 8.0)))


THOMSON_TONE_OVERHEAD = 32


def build(program_assets, source, sky_rgb, cam_y=CAM_Y):
    from make_6809_assets import parse_tones
    port = 'thomson'
    if cam_y != CAM_Y:
        raise ValueError(f'native thomson: MACO_CAM_Y must be {CAM_Y}')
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
            audio.setdefault(kind, (ident, parse_tones(path, thomson_period)))
    if not sprites:
        sprites = [(0, [[None] * 16 for _ in range(16)])]
    if len(maps) > 100:
        raise ValueError(f'native {port}: at most 100 Tiled maps are supported')
    sky = nearest(sky_rgb)
    first_row = cam_y // 8

    bg_tiles, bg_lookup = [], {}
    lost_pixels = 0

    def add_tile(data):
        if data not in bg_lookup:
            bg_lookup[data] = len(bg_tiles)
            bg_tiles.append(data)
        return bg_lookup[data]

    add_tile(bytes(8) + bytes([(sky << 4) | sky] * 8))
    for code in range(FONT_FIRST, FONT_FIRST + FONT_COUNT):
        rows = glyph(code)
        formes = [sum((1 if rows[y][x] == 1 else 0) << (7 - x) for x in range(8)) for y in range(8)]
        bg_tiles.append(bytes(formes + [(WHITE << 4) | sky] * 8))
        bg_lookup.setdefault(bg_tiles[-1], len(bg_tiles) - 1)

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
            quarters = []
            for qy in (0, 8):
                for qx in (0, 8):
                    data, lost = encode_tile(split8(source_tile, qx, qy), sky)
                    lost_pixels += lost
                    quarters.append(add_tile(data))
            metatiles.append(quarters)
            meta_solid.append(1 if (tile_id - 1) in solid_ids else 0)
    if len(bg_tiles) > 253:
        raise ValueError(f'native {port}: {len(bg_tiles)} background tiles exceed the 253 the cell shadow can index')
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
            tiles = []
            for wc in range(80):
                for wr in range(first_row, 30):
                    meta = cells[(wr >> 1) * 40 + (wc >> 1)]
                    tiles.append(meta_tile[meta * 4 + (wr & 1) * 2 + (wc & 1)])
            map_columns[image_id] = tiles
        map_image_ids.append(image_id)

    frames, frame_lookup, sprite_info = [], {}, []
    for ident, image in sprites:
        # encode_sprite() still returns the full 96-byte normal+mirrored
        # frame (part of the asset helper's public contract); the asset file
        # stores only the 48 normal bytes and derives mirrors at run time.
        data = encode_sprite(image, sky)[:48]
        if data not in frame_lookup:
            frame_lookup[data] = len(frames)
            frames.append(data)
        sprite_info.append((ident, frame_lookup[data]))
    if len(frames) > 255:
        raise ValueError(f'native {port}: more than 255 sprite frames')
    # Deduplicate the 16-byte rows (each row is 3 bytes: hi, lo, ink) and
    # build a reverse-row table so mirrored frames need no second copy.
    row_ids = {}
    normal_rows = []
    for frame in frames:
        for y in range(16):
            row = frame[y * 3:y * 3 + 3]
            if row not in row_ids:
                row_ids[row] = len(normal_rows)
                normal_rows.append(row)
    all_rows = list(normal_rows)
    reverse_rows = []
    for row in normal_rows:
        value = (row[0] << 8) | row[1]
        mirrored = int(f'{value:016b}'[::-1], 2)
        mirror_row = bytes((mirrored >> 8, mirrored & 255, row[2]))
        index = row_ids.get(mirror_row)
        if index is None:
            index = len(all_rows)
            row_ids[mirror_row] = index
            all_rows.append(mirror_row)
        reverse_rows.append(index)
    if len(all_rows) > 255:
        raise ValueError(f'native {port}: more than 255 unique/derived sprite rows')
    sprite_index = []
    for frame in frames:
        for y in range(16):
            sprite_index.append(row_ids[frame[y * 3:y * 3 + 3]])
    uniform_map = None
    if unique_maps and all(all(cell == unique_maps[0][0] for cell in cells) for cells in unique_maps):
        uniform_map = unique_maps[0][0]

    count = len(bg_tiles)
    forme_blocks, forme_lookup = [], {}
    colour_blocks, colour_lookup = [], {}
    tile_table = []
    for tile in bg_tiles:
        forme, colour = tile[:8], tile[8:16]
        if forme not in forme_lookup:
            forme_lookup[forme] = len(forme_blocks)
            forme_blocks.append(forme)
        if colour not in colour_lookup:
            colour_lookup[colour] = len(colour_blocks)
            colour_blocks.append(colour)
        tile_table += [forme_lookup[forme], colour_lookup[colour]]
    lines = ['/* Generated by tools/make_thomson_assets.py (MO5 forme/couleur, 2 colours per 8x1) */',
             '#ifndef MACO_STDINT', '#include <stdint.h>', '#endif',
             '#define MACO_FONT_BASE 1', f'#define MACO_FONT_FIRST {FONT_FIRST}', f'#define MACO_FONT_COUNT {FONT_COUNT}',
             f'#define MACO_SPRITE_COUNT {len(sprite_info)}',
             f'#define MACO_SPRITE_FRAME_COUNT {len(frames)}',
             f'#define MACO_BG_TILE_COUNT {count}',
             f'#define MACO_META_COUNT {len(metatiles)}',
             f'#define MACO_SKY_INDEX {sky}',
             f'#define MACO_CLASH_LOST_PIXELS {lost_pixels}',
             f'#ifndef MACO_MAP_COUNT\n#define MACO_MAP_COUNT {len(map_cells)}\n#endif',
             f'#define MACO_COL_ROWS {30 - first_row}']
    if uniform_map is not None:
        lines.append(f'#define MACO_MAP_UNIFORM {uniform_map}')
    lines += c_array('uint8_t', 'maco_mo5_tiles', tile_table, '0x{:02x}')
    lines += c_array('uint8_t', 'maco_mo5_formes', [b for block in forme_blocks for b in block], '0x{:02x}')
    lines += c_array('uint8_t', 'maco_mo5_colours', [b for block in colour_blocks for b in block], '0x{:02x}')
    lines += c_array('uint8_t', 'maco_mo5_sprite_rows', [b for row in all_rows for b in row], '0x{:02x}')
    lines += c_array('uint8_t', 'maco_mo5_sprite_index', sprite_index, '0x{:02x}')
    lines += c_array('uint8_t', 'maco_mo5_sprite_rev', reverse_rows, '0x{:02x}')
    top = max(i for i, _ in sprite_info)
    slot = [0xFF] * (top + 1)
    for n, (ident, _) in enumerate(sprite_info):
        slot[ident] = n
    lines += c_array('uint8_t', 'maco_sprite_slot', slot)
    lines += c_array('uint8_t', 'maco_sprite_base', [f for _, f in sprite_info])
    lines.append(f'#define MACO_SPRITE_ID_MAX {top}')
    lines += c_array('uint8_t', 'maco_meta_solid', [0] + meta_solid)
    lines.append('#define MACO_COMPACT_MAPS 1')
    lines += c_array('uint8_t', 'maco_meta_tile', meta_tile)
    if uniform_map is None:
        for image_id, cells in enumerate(unique_maps):
            lines += c_array('uint8_t', f'maco_map_{image_id}', cells)
        ids = map_image_ids or [0]
        lines.append(f'static const uint8_t *const maco_level_maps[{len(ids)}] = {{'
                     + ', '.join(f'maco_map_{mid}' for mid in ids) + '};')
    lines.append('#define maco_unpack_rom()')
    for kind, prefix in ((ASSET_MUSIC, 'music'), (ASSET_SOUND, 'sfx')):
        ident, notes = audio.get(kind, (0, [(0, 1)]))
        lines.append(f'#define MACO_{prefix.upper()}_ID {ident}')
        lines.append(f'#define MACO_{prefix.upper()}_LEN {len(notes)}')
        lines += c_array('uint16_t', f'maco_{prefix}_period', [n[0] for n in notes])
        lines += c_array('uint8_t', f'maco_{prefix}_frames', [n[1] for n in notes])
    return '\n'.join(lines) + '\n'
