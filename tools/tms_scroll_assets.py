# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pre-shift TMS9918 background patterns for pixel-exact horizontal scrolling.
Deduplicated 8-phase name-table rows fit an unbanked ROM; no pixel shifting on Z80.
"""
from collections import Counter


def encode(grid, nearest, colors):
    pattern, attributes = [], []
    for row in grid:
        chosen = [c for c, _ in Counter(nearest(c) for c in row).most_common(2)]
        bg, fg = chosen[0], chosen[-1]
        bits = 0
        for c in row:
            bits = bits * 2 + int(sum((a-b)**2 for a,b in zip(c, colors[fg])) < sum((a-b)**2 for a,b in zip(c, colors[bg])))
        pattern.append(bits); attributes.append((fg << 4) | bg)
    return bytes(pattern), bytes(attributes)


def generate(grids, meta, maps, nearest, colors, allow_static_fallback=False):
    # Preserve ASCII slots 1..64. The remaining patterns are deduplicated,
    # including shifted combinations at real map tile boundaries.
    # Slots 0..64 are reserved: 0 is blank and 1..64 are the fixed ASCII
    # glyph order used by maco_draw_text().  Keep duplicate glyph patterns in
    # those slots (the lookup still points shared patterns at their first
    # slot).
    encoded = [encode(g, nearest, colors) for g in grids[:65]]
    lookup = {v: i for i, v in reversed(list(enumerate(encoded)))}

    def add_tile(tile):
        existing = lookup.get(tile)
        if existing is not None:
            return existing
        index = len(encoded)
        if index >= 256:
            raise ValueError('TMS9918 background needs more than 256 patterns; simplify the tileset')
        encoded.append(tile)
        lookup[tile] = index
        return index
    # Encode every metatile quarter up front so map-overlay targets can patch
    # cells with any tile from the sheet, including tiles absent from the base
    # Tiled map.
    meta_patterns = [add_tile(encode(grids[g], nearest, colors)) for g in meta]
    base_encoded = list(encoded)
    base_lookup = dict(lookup)
    rows, row_lookup, levels = [], {}, []
    blank = grids[0]
    encoded_grids = {}

    def build_rows(include_shifts):
        encoded[:] = base_encoded
        lookup.clear()
        lookup.update(base_lookup)
        rows.clear()
        row_lookup.clear()
        levels.clear()
        for level in range(2):
            cells = maps[level] if level < len(maps) else (maps[0] if maps else [0]*600)
            level_rows = []
            for wr in range(8, 30):
                source = [grids[meta[cells[(wr >> 1)*40 + (wc >> 1)]*4 + (wr&1)*2 + (wc&1)]] for wc in range(80)] + [blank]
                phase0 = []
                for wc in range(80):
                    grid = source[wc]
                    grid_key = tuple(tuple(row) for row in grid)
                    tile = encoded_grids.get(grid_key)
                    if tile is None:
                        tile = encode(grid, nearest, colors); encoded_grids[grid_key] = tile
                    phase0.append(add_tile(tile))
                if include_shifts:
                    phases = list(phase0)
                    for phase in range(1, 8):
                        for wc in range(80):
                            grid = [source[wc][y][phase:] + source[wc+1][y][:phase] for y in range(8)]
                            grid_key = tuple(tuple(row) for row in grid)
                            tile = encoded_grids.get(grid_key)
                            if tile is None:
                                tile = encode(grid, nearest, colors); encoded_grids[grid_key] = tile
                            phases.append(add_tile(tile))
                else:
                    phases = phase0 * 8
                key = bytes(phases)
                if key not in row_lookup:
                    row_lookup[key] = len(rows); rows.append(key)
                level_rows.append(row_lookup[key])
            levels.append(level_rows)

    try:
        build_rows(True)
    except ValueError:
        if not allow_static_fallback:
            raise
        build_rows(False)
    return encoded, rows, levels, meta_patterns
