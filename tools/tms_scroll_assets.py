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


def generate(grids, meta, maps, nearest, colors):
    # Preserve ASCII slots 1..64. The remaining patterns are deduplicated,
    # including shifted combinations at real map tile boundaries.
    encoded = [encode(g, nearest, colors) for g in grids[:65]]
    lookup = {v: i for i, v in reversed(list(enumerate(encoded)))}
    rows, row_lookup, levels = [], {}, []
    blank = grids[0]
    encoded_grids = {}
    for level in range(2):
        cells = maps[level] if level < len(maps) else (maps[0] if maps else [0]*600)
        level_rows = []
        for wr in range(8, 30):
            source = [grids[meta[cells[(wr >> 1)*40 + (wc >> 1)]*4 + (wr&1)*2 + (wc&1)]] for wc in range(80)] + [blank]
            phases = []
            for phase in range(8):
                line = []
                for wc in range(80):
                    grid = [source[wc][y][phase:] + source[wc+1][y][:phase] for y in range(8)]
                    grid_key = tuple(tuple(row) for row in grid)
                    tile = encoded_grids.get(grid_key)
                    if tile is None:
                        tile = encode(grid, nearest, colors); encoded_grids[grid_key] = tile
                    if tile not in lookup:
                        lookup[tile] = len(encoded); encoded.append(tile)
                    if lookup[tile] >= 256:
                        raise ValueError('TMS9918 smooth scroll needs more than 256 patterns; simplify the tileset')
                    line.append(lookup[tile])
                phases.extend(line)
            key = bytes(phases)
            if key not in row_lookup:
                row_lookup[key] = len(rows); rows.append(key)
            level_rows.append(row_lookup[key])
        levels.append(level_rows)
    return encoded, rows, levels
