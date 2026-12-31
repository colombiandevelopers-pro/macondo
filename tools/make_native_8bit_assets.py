#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert Macondo assets into native data for the GBC, SMS, GG and PCE ports.

Output: a C header with background tiles (font + level), metatiles, level
maps, sprite tiles, palettes and tone tables in each console's native format.

Colour model
  nes            four 4-colour BG palettes with a shared sky colour, plus four
                 sprite palettes; 16x16 map cells share one BG palette.
  gbc            per-8x8 palettes: up to 8 BG palettes of 4 colours (colour 0
                 is the sky) and 8 sprite palettes of 3 colours + transparent.
  sms, gg, pce   one 16-colour BG palette and one 16-colour sprite palette.
"""
import itertools
import json
import math
import re
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_console_assets import load_image  # noqa: E402
from pack_rom_resources import resolve  # noqa: E402
from rom_compress import compress_chunks, worth_compressing  # noqa: E402

ASSET_SPRITE, ASSET_SOUND, ASSET_TILE, ASSET_TILED, ASSET_MUSIC = 1, 2, 3, 4, 6
LAST_PALETTE_CONVERSIONS = []
TRANSPARENT = None
MAX_NES_LEVELS = 200


class NesCodeBankingRequired(ValueError):
    """Raised when a NES project needs the banked level/tileset profile.

    NROM and the data-only MMC3 profile keep one 8 KiB background tileset and
    at most two maps. Projects that exceed either limit are still valid; the
    exporter retries them with the code-banked profile, which stores a
    separate tileset and map bundle per level.
    """

WHITE, BLACK = (255, 255, 255), (16, 16, 16)
SKY_DEFAULT = (88, 176, 248)
# Watara Supervision LCD shades, indexed by the 2-bit value stored in VRAM.
SVISION_GRAYS = (255, 170, 85, 0)
# Ports whose "palette" is a fixed set of shades (no palette RAM): the pixel
# value written to video memory is the quantised shade itself.
SHADE_PORTS = ('svision', 'arduboy', 'pockstat')
FONT_FIRST, FONT_COUNT = 32, 64            # ASCII 32..95; lower case folds to upper

FONT = {
    'A': (14, 17, 17, 31, 17, 17, 17), 'B': (30, 17, 17, 30, 17, 17, 30), 'C': (14, 17, 16, 16, 16, 17, 14),
    'D': (30, 17, 17, 17, 17, 17, 30), 'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16),
    'G': (14, 17, 16, 23, 17, 17, 15), 'H': (17, 17, 17, 31, 17, 17, 17), 'I': (14, 4, 4, 4, 4, 4, 14),
    'J': (7, 2, 2, 2, 18, 18, 12), 'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31),
    'M': (17, 27, 21, 21, 17, 17, 17), 'N': (17, 25, 21, 19, 17, 17, 17), 'O': (14, 17, 17, 17, 17, 17, 14),
    'P': (30, 17, 17, 30, 16, 16, 16), 'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17),
    'S': (15, 16, 16, 14, 1, 1, 30), 'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14),
    'V': (17, 17, 17, 17, 17, 10, 4), 'W': (17, 17, 17, 21, 21, 21, 10), 'X': (17, 17, 10, 4, 10, 17, 17),
    'Y': (17, 17, 10, 4, 4, 4, 4), 'Z': (31, 1, 2, 4, 8, 16, 31),
    '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14), '2': (14, 17, 1, 2, 4, 8, 31),
    '3': (30, 1, 1, 14, 1, 1, 30), '4': (2, 6, 10, 18, 31, 2, 2), '5': (31, 16, 16, 30, 1, 1, 30),
    '6': (14, 16, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8), '8': (14, 17, 17, 14, 17, 17, 14),
    '9': (14, 17, 17, 15, 1, 1, 14), ':': (0, 4, 4, 0, 4, 4, 0), '-': (0, 0, 0, 31, 0, 0, 0),
    '.': (0, 0, 0, 0, 0, 12, 12), '!': (4, 4, 4, 4, 4, 0, 4), '?': (14, 17, 1, 2, 4, 0, 4),
    '+': (0, 4, 4, 31, 4, 4, 0), '/': (1, 2, 2, 4, 8, 8, 16), '=': (0, 31, 0, 31, 0, 0, 0),
    "'": (4, 4, 8, 0, 0, 0, 0), ',': (0, 0, 0, 0, 12, 4, 8), '(': (2, 4, 8, 8, 8, 4, 2), ')': (8, 4, 2, 2, 2, 4, 8),
}


def glyph(code):
    """8x8 glyph as rows of 0 (sky), 1 (white) and 2 (shadow)."""
    rows = FONT.get(chr(code), (0,) * 7)
    grid = [[0] * 8 for _ in range(8)]
    for y, bits in enumerate(rows):
        for x in range(5):
            if bits & (16 >> x):
                grid[y][x + 1] = 1
    for y in range(7, -1, -1):
        for x in range(7, -1, -1):
            if grid[y][x] == 0 and y and x and grid[y - 1][x - 1] == 1:
                grid[y][x] = 2
    return grid


NES_PALETTE = (
    (124, 124, 124), (0, 0, 252), (0, 0, 188), (68, 40, 188),
    (148, 0, 132), (168, 0, 32), (168, 16, 0), (136, 20, 0),
    (80, 48, 0), (0, 120, 0), (0, 104, 0), (0, 88, 0),
    (0, 64, 88), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (188, 188, 188), (0, 120, 248), (0, 88, 248), (104, 68, 252),
    (216, 0, 204), (228, 0, 88), (248, 56, 0), (228, 92, 16),
    (172, 124, 0), (0, 184, 0), (0, 168, 0), (0, 168, 68),
    (0, 136, 136), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (248, 248, 248), (60, 188, 252), (104, 136, 252), (152, 120, 248),
    (248, 120, 248), (248, 88, 152), (248, 120, 88), (252, 160, 68),
    (248, 184, 0), (184, 248, 24), (88, 216, 84), (88, 248, 152),
    (0, 232, 216), (120, 120, 120), (0, 0, 0), (0, 0, 0),
    (252, 252, 252), (164, 228, 252), (184, 184, 248), (216, 184, 248),
    (248, 184, 248), (248, 164, 192), (240, 208, 176), (252, 224, 168),
    (248, 216, 120), (216, 248, 120), (184, 248, 184), (184, 248, 216),
    (0, 252, 252), (248, 216, 248), (0, 0, 0), (0, 0, 0),
)

# Fixed hardware palettes for the Wave-1 character/bitmap ports. Keeping the
# native index and its RGB approximation together lets the same pre-faded
# palette tables work on every machine without runtime colour maths.
C64_PALETTE = (
    (0, 0, 0), (255, 255, 255), (104, 55, 43), (112, 164, 178),
    (111, 61, 134), (88, 141, 67), (53, 40, 121), (184, 199, 111),
    (111, 79, 37), (67, 57, 0), (154, 103, 89), (68, 68, 68),
    (108, 108, 108), (154, 210, 132), (108, 94, 181), (149, 149, 149),
)
VIC20_PALETTE = (
    (0, 0, 0), (255, 255, 255), (255, 0, 0), (0, 255, 255),
    (255, 0, 255), (0, 255, 0), (0, 0, 255), (255, 255, 0),
)
# ZX Spectrum ULA: eight normal pens followed by their bright variants.
ZX_PALETTE = (
    (0, 0, 0), (0, 0, 0xD7), (0xD7, 0, 0), (0xD7, 0, 0xD7),
    (0, 0xD7, 0), (0, 0xD7, 0xD7), (0xD7, 0xD7, 0), (0xD7, 0xD7, 0xD7),
    (0, 0, 0), (0, 0, 0xFF), (0xFF, 0, 0), (0xFF, 0, 0xFF),
    (0, 0xFF, 0), (0, 0xFF, 0xFF), (0xFF, 0xFF, 0), (0xFF, 0xFF, 0xFF),
)
# Wave-2 bitmap ports expose four fixed pens in their playfield.
CPC_PALETTE = ((0, 0, 0), (0, 0, 255), (0, 255, 0), (255, 255, 255))
APPLE2_PALETTE = ((0, 0, 0), (255, 255, 255))
BBC_PALETTE = ((0, 0, 0), (0, 0, 255), (0, 255, 255), (255, 255, 255))
ATARI7800_PALETTE = ((0, 0, 0), (0, 0, 255), (0, 255, 0), (255, 255, 255))
# Oric ULA serial attributes: ink 0..7 / paper 16..23, fixed RGB primaries.
ORIC_PALETTE = ((0, 0, 0), (255, 0, 0), (0, 255, 0), (255, 255, 0),
                (0, 0, 255), (255, 0, 255), (0, 255, 255), (255, 255, 255))
# Oric HIRES cells are 6 pixels wide: an 8-pixel source cell keeps these
# columns (nearest sampling, columns 2 and 6 are dropped).
ORIC_COLUMNS = (0, 1, 3, 4, 5, 7)


def _atari_palette():
    """Approximate the GTIA 16-hue x 16-luma palette used by ANTIC modes."""
    colors = []
    for hue in range(16):
        angle = hue * 22.5
        # Six-sector HSV wheel at full saturation; luma scales the components.
        sector, fraction = int(angle // 60) % 6, (angle % 60) / 60
        if sector == 0:
            base = (1.0, fraction, 0.0)
        elif sector == 1:
            base = (1.0 - fraction, 1.0, 0.0)
        elif sector == 2:
            base = (0.0, 1.0, fraction)
        elif sector == 3:
            base = (0.0, 1.0 - fraction, 1.0)
        elif sector == 4:
            base = (fraction, 0.0, 1.0)
        else:
            base = (1.0, 0.0, 1.0 - fraction)
        for luma in range(16):
            scale = luma / 15.0
            colors.append(tuple(round(255 * c * scale) for c in base))
    return tuple(colors)


ATARI_PALETTE = _atari_palette()


def _ted_palette():
    """Approximate the 121-colour palette of the Plus/4 / C16 TED chip.

    The native colour byte is ``luminance << 4 | hue`` (16 hues x 8
    luminances; hue 0 is black at every luminance, so 121 colours are
    distinct). Luminance steps follow the TED's eight voltage levels; the hue
    phases use the VIC-II phase wheel for the colours both chips share and
    the in-between phases for the TED-only hues. YUV is converted to RGB with
    the PAL matrix.
    """
    luma = (0.10, 0.17, 0.22, 0.28, 0.38, 0.54, 0.68, 0.92)
    # hue: (phase in degrees, saturation); None = grey ramp (hue 1).
    hues = {1: None, 2: (112.5, 0.16), 3: (292.5, 0.16), 4: (45.0, 0.16), 5: (225.0, 0.16),
            6: (0.0, 0.16), 7: (180.0, 0.16), 8: (135.0, 0.16), 9: (157.5, 0.14),
            10: (202.5, 0.16), 11: (78.75, 0.16), 12: (258.75, 0.16), 13: (326.25, 0.16),
            14: (22.5, 0.16), 15: (236.0, 0.16)}
    colors = []
    for lum in range(8):
        for hue in range(16):
            if hue == 0:
                colors.append((0, 0, 0))
                continue
            y = luma[lum]
            u = v = 0.0
            if hues[hue] is not None:
                angle, sat = hues[hue]
                u = sat * math.cos(math.radians(angle))
                v = sat * math.sin(math.radians(angle))
            rgb = (y + 1.140 * v, y - 0.395 * u - 0.581 * v, y + 2.032 * u)
            color = [max(0, min(255, round(255 * c))) for c in rgb]
            # Clipping can map two bright hues to the same RGB; keep all 121
            # entries distinct so every TED colour stays reachable.
            while tuple(color) in colors:
                color = [c - 1 if c > 0 else c for c in color] if any(color) else [1, 1, 1]
            colors.append(tuple(color))
    return tuple(colors)


TED_PALETTE = _ted_palette()


def palette_rgb(port, color):
    """Return the approximate RGB value for a native palette index."""
    if port == 'c64':
        return C64_PALETTE[color & 15]
    if port == 'vic20':
        return VIC20_PALETTE[color & 7]
    if port == 'plus4':
        return TED_PALETTE[color & 0x7F]
    if port == 'zx':
        return ZX_PALETTE[color & 15]
    if port == 'cpc':
        return CPC_PALETTE[color & 3]
    if port == 'apple2':
        return APPLE2_PALETTE[color & 1]
    if port == 'bbc':
        return BBC_PALETTE[color & 3]
    if port == 'atari7800':
        return ATARI7800_PALETTE[color & 3]
    if port == 'oric':
        return ORIC_PALETTE[color & 7]
    if port in ('atari8', 'atari5200'):
        return ATARI_PALETTE[color & 255]
    if port in ('lynx', 'wswan', 'x16'):
        # 0x0RGB; VERA stores the same value as a little-endian word (GB, 0R).
        return (((color >> 8) & 15) * 17, ((color >> 4) & 15) * 17, (color & 15) * 17)
    if port in ('ngpc', 'ngp'):
        # Neo Geo Pocket Color: 0x0BGR, red in the low nibble.
        return ((color & 15) * 17, ((color >> 4) & 15) * 17, ((color >> 8) & 15) * 17)
    return None


@lru_cache(maxsize=8192)
def _nearest_palette(color, palette):
    return min(range(len(palette)), key=lambda i: sum((a - b) ** 2 for a, b in zip(color, palette[i])))



@lru_cache(maxsize=4096)
def _quantize_nes(color):
    index = min(range(64), key=lambda i: sum((a - b) ** 2 for a, b in zip(color, NES_PALETTE[i])))
    return index, NES_PALETTE[index]


@lru_cache(maxsize=4096)
def _quantize_nes_avoid_sky(color, sky):
    index, rgb = _quantize_nes(color)
    if rgb != sky:
        return index, rgb
    # Avoid making sprite pixels disappear into the universal sky background.
    skip = {0x0E, 0x0F, 0x1D, 0x1E, 0x1F, 0x2D, 0x2E, 0x2F, 0x3E, 0x3F}
    best = min(
        (i for i in range(64) if i not in skip and NES_PALETTE[i] != sky),
        key=lambda i: sum((a - b) ** 2 for a, b in zip(color, NES_PALETTE[i])),
    )
    return best, NES_PALETTE[best]


def _limit_nes_colors(grid, zero, limit=3):
    """Reduce a hardware tile to three visible colors plus its shared zero."""
    from collections import Counter
    counts = Counter(color for row in grid for color in row if color is not None and color != zero)
    if len(counts) <= limit:
        return grid
    selected = [max(counts, key=counts.get)]
    while len(selected) < limit:
        candidate = max(
            (color for color in counts if color not in selected),
            key=lambda color: counts[color] * min(
                sum((a - b) ** 2 for a, b in zip(color, chosen)) for chosen in selected),
        )
        selected.append(candidate)
    return [[None if color is None else zero if color == zero else min(
        selected, key=lambda chosen: sum((a - b) ** 2 for a, b in zip(color, chosen)))
        for color in row] for row in grid]


def _nes_rgb_distance_sq(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b))


def _nes_rgb_distance_l1(a, b):
    return sum(abs(x - y) for x, y in zip(a, b))


def _nes_palette_mapping(counts, palettes, distance=_nes_rgb_distance_sq):
    """Choose the closest NES palette and map its source colours injectively.

    Every distinct source colour in a tile must occupy a distinct palette slot;
    otherwise an icon colour can collapse into the tile background (for example
    silver and white both becoming white), making the sprite/tile invisible.
    """
    items = sorted(counts.items())
    best = None
    for index, entries in enumerate(palettes):
        if len(items) > len(entries) or not entries:
            continue
        for assignment in itertools.permutations(entries, len(items)):
            cost = sum(
                distance(color, entry) * count
                for (color, count), entry in zip(items, assignment)
            )
            candidate = (cost, index, assignment)
            if best is None or candidate < best:
                best = candidate
    if best is None:
        raise ValueError('native nes: cannot assign a color palette to this tile')
    _cost, index, assignment = best
    mapping = {color: entry for (color, _count), entry in zip(items, assignment)}
    return index, mapping, _cost


def _plan_nes_palettes(groups, required=(), limit=4, residual_distance=None):
    """Choose NES palettes by greedy exact colour-set coverage.

    Each group is a Counter of quantized colours (pixel weights) for one
    distinct tile/sprite colour set. Any palette whose three entries contain
    a group's full colour set draws that group without approximation, so the
    planner selects palettes that keep complete colour sets intact (the
    weighted pixel count of exactly covered groups) before falling back to the
    nearest palette for the remaining sets. ``required`` colours (the black
    and white of the NES font palette) are pinned to slot 0. When
    ``residual_distance`` is given, the last palette is chosen from the
    exact-coverage candidates by minimising the residual approximation error
    across all groups instead of only coverage weight; sprites pass Manhattan
    RGB distance so distinctive saturated accents survive instead of being
    dominated by large dark areas. Returns a list of exactly ``limit`` sorted
    tuples of palette colours.
    """
    merged = {}
    for counts in groups:
        if counts:
            merged.setdefault(frozenset(counts), Counter()).update(counts)
    colors = sorted({color for counts in merged for color in counts} | set(required))
    if not colors:
        return [tuple(sorted(required))] + [()] * (limit - 1)

    items = list(merged.items())
    frequency = {color: sum(counts.get(color, 0) for counts in merged.values())
                 for color in colors}
    size = min(3, len(colors))
    candidates = [tuple(sorted(choice)) for choice in itertools.combinations(colors, size)]
    pinned = tuple(sorted(required))
    pinned_candidates = [palette for palette in candidates
                         if all(color in palette for color in pinned)]

    palettes = []

    def gain(palette):
        return sum(sum(counts.values()) for colorset, counts in items
                   if colorset.issubset(palette)
                   and not any(colorset.issubset(chosen) for chosen in palettes))

    def choose(options):
        return max(options, key=lambda palette: (
            gain(palette),
            sum(frequency[color] for color in palette),
            palette,
        ))

    if required:
        palettes.append(choose(pinned_candidates or [tuple(pinned)]))
    while len(palettes) < limit:
        remaining = [palette for palette in candidates if palette not in palettes]
        if not remaining:
            break
        if residual_distance is not None and len(palettes) == limit - 1:
            pool = [palette for palette in remaining if gain(palette) > 0] or remaining

            def residual_cost(palette):
                return sum(
                    _nes_palette_mapping(counts, palettes + [palette], residual_distance)[2]
                    for counts in merged.values()
                )

            best = min(pool, key=lambda palette: (
                residual_cost(palette), gain(palette), palette))
        else:
            best = choose(remaining)
        if gain(best) <= 0:
            # No remaining group can be drawn exactly: keep the most frequent
            # unused colours together for the best remaining approximation.
            pool = sorted(colors, key=lambda color: (-frequency[color], color))
            best = tuple(sorted(pool[:size]))
            if best in palettes:
                break
        palettes.append(best)
    while len(palettes) < limit:
        palettes.append(())
    return palettes


def _place_nes_palette(palettes, grid, zero):
    """Use a free NES palette or fit this tile to the closest existing one."""
    colors = {color for row in grid for color in row if color is not None and color != zero}
    try:
        return grid, palettes.place(colors)
    except ValueError as error:
        if len(palettes.sets) < palettes.limit:
            raise error
    counts = Counter(color for row in grid for color in row if color is not None and color != zero)
    try:
        index, mapping, _cost = _nes_palette_mapping(counts, palettes.sets)
    except ValueError:
        # Legacy bitmap ports can present more colours than a NES-style
        # palette holds. Keep the closest palette and approximate each colour
        # with its nearest entry instead of rejecting the whole tile.
        index, entries = min(
            ((i, entries) for i, entries in enumerate(palettes.sets) if entries),
            key=lambda item: sum(count * min(_nes_rgb_distance_sq(color, entry)
                                            for entry in item[1])
                                 for color, count in counts.items()))
        mapping = {color: min(entries, key=lambda entry: _nes_rgb_distance_sq(color, entry))
                   for color in counts}
    mapped = [[None if color is None else zero if color == zero else mapping[color]
               for color in row] for row in grid]
    return mapped, index


def _limit_colors(grid, zero, limit):
    """Reduce a cell to ``limit`` foreground colours on its shared background.

    VIC-II and VIC-20 hires characters can only show one foreground colour, and
    their cell colour table has no room for per-pixel anti-aliasing. Pixels that
    match the shared background stay background; the remaining colours are
    reduced to the most frequent ones so silhouettes are preserved instead of
    turning every 8x8 cell into a solid block.
    """
    from collections import Counter
    normalized = [[None if (color is None or color == zero) else color for color in row]
                  for row in grid]
    counts = Counter(color for row in normalized for color in row if color is not None)
    if len(counts) <= limit:
        return normalized
    selected = [max(counts, key=counts.get)]
    while len(selected) < limit:
        candidate = max((color for color in counts if color not in selected),
                        key=lambda color: counts[color] * min(
                            sum((a - b) ** 2 for a, b in zip(color, chosen)) for chosen in selected))
        selected.append(candidate)
    return [[None if color is None else min(
        selected, key=lambda chosen: sum((a - b) ** 2 for a, b in zip(color, chosen)))
        for color in row] for row in normalized]


def quantize(color, port):
    """Round an RGB colour to the console's precision; returns (native, rgb)."""
    r, g, b = color
    if port == 'gb':
        light = (r * 299 + g * 587 + b * 114) // 1000
        shade = 0 if light >= 224 else 1 if light >= 160 else 2 if light >= 80 else 3
        gray = (255, 170, 85, 0)[shade]
        return shade, (gray, gray, gray)
    if port == 'nes':
        return _quantize_nes((r, g, b))
    if port in ('gbc', 'gba'):
        q = [round(c * 31 / 255) for c in (r, g, b)]
        return q[0] | (q[1] << 5) | (q[2] << 10), tuple(v * 255 // 31 for v in q)
    if port == 'genesis':
        q = [round(c * 7 / 255) for c in (r, g, b)]
        return (q[0] << 1) | (q[1] << 5) | (q[2] << 9), tuple(v * 255 // 7 for v in q)
    if port == 'sms':
        q = [round(c * 3 / 255) for c in (r, g, b)]
        return q[0] | (q[1] << 2) | (q[2] << 4), tuple(v * 85 for v in q)
    if port == 'gg':
        q = [round(c * 15 / 255) for c in (r, g, b)]
        return q[0] | (q[1] << 4) | (q[2] << 8), tuple(v * 17 for v in q)
    if port == 'c64':
        index = _nearest_palette((r, g, b), C64_PALETTE)
        return index, C64_PALETTE[index]
    if port == 'vic20':
        index = _nearest_palette((r, g, b), VIC20_PALETTE)
        return index, VIC20_PALETTE[index]
    if port == 'plus4':
        # Nearest of the 121 TED colours; the index is the TED colour byte.
        index = _nearest_palette((r, g, b), TED_PALETTE)
        return index, TED_PALETTE[index]
    if port == 'zx':
        index = _nearest_palette((r, g, b), ZX_PALETTE)
        return index, ZX_PALETTE[index]
    if port == 'cpc':
        index = _nearest_palette((r, g, b), CPC_PALETTE)
        return index, CPC_PALETTE[index]
    if port == 'apple2':
        index = _nearest_palette((r, g, b), APPLE2_PALETTE)
        return index, APPLE2_PALETTE[index]
    if port == 'bbc':
        index = _nearest_palette((r, g, b), BBC_PALETTE)
        return index, BBC_PALETTE[index]
    if port == 'atari7800':
        index = _nearest_palette((r, g, b), ATARI7800_PALETTE)
        return index, ATARI7800_PALETTE[index]
    if port == 'oric':
        index = _nearest_palette((r, g, b), ORIC_PALETTE)
        return index, ORIC_PALETTE[index]
    if port in ('atari8', 'atari5200'):
        index = _nearest_palette((r, g, b), ATARI_PALETTE)
        return index, ATARI_PALETTE[index]
    if port in ('lynx', 'wswan', 'x16'):
        q = [round(c * 15 / 255) for c in (r, g, b)]
        return (q[0] << 8) | (q[1] << 4) | q[2], tuple(v * 17 for v in q)
    if port in ('ngpc', 'ngp'):
        q = [round(c * 15 / 255) for c in (r, g, b)]
        return q[0] | (q[1] << 4) | (q[2] << 8), tuple(v * 17 for v in q)
    if port in SHADE_PORTS:
        # Watara Supervision LCD: four fixed shades, 0 = lightest .. 3 = darkest.
        light = (r * 299 + g * 587 + b * 114) // 1000
        shade = max(0, min(3, (255 - light + 42) // 85))
        gray = SVISION_GRAYS[shade]
        return shade, (gray, gray, gray)
    q = [round(c * 7 / 255) for c in (r, g, b)]             # pce: GRB 3-3-3
    return (q[1] << 6) | (q[0] << 3) | q[2], tuple(v * 255 // 7 for v in q)


def _fade_color(port, color, level):
    """Return ``color`` attenuated by ``level`` in the target format."""
    if port == 'nes':
        rgb = NES_PALETTE[color & 0x3f]
        return _quantize_nes(tuple((component * level + 2) // 4 for component in rgb))[0]
    if port == 'genesis':
        return sum(((((color >> shift) & 7) * level) >> 3) << shift for shift in (1, 5, 9))
    if port == 'plus4':
        # TED colours fade along their own luminance ramp (same hue, lower
        # luminance) instead of jumping to the nearest RGB colour.
        hue, lum = color & 15, (color >> 4) & 7
        if level >= 8 or hue == 0:
            return color if level else 0
        if level == 0:
            return 0
        scaled = (lum + 1) * level // 8 - 1
        return 0 if scaled < 0 else (scaled << 4) | hue
    if port in ('c64', 'vic20', 'atari8', 'atari5200', 'atari7800',
                'zx', 'cpc', 'apple2', 'bbc', 'oric'):
        rgb = palette_rgb(port, color)
        faded = tuple((component * level) // 8 for component in rgb)
        return quantize(faded, port)[0]
    if port in SHADE_PORTS:
        # Shades fade towards the darkest value (the LCD has no palette RAM,
        # so the runtime applies this mapping to the bytes it draws).
        return 3 - (((3 - (color & 3)) * level + 4) >> 3)
    if port in ('lynx', 'wswan', 'ngpc', 'ngp', 'x16'):
        return sum(((((color >> shift) & 15) * level) >> 3) << shift for shift in (0, 4, 8))
    if port in ('gbc', 'gba'):
        parts, shift, mask = 3, 5, 31
    elif port == 'sms':
        parts, shift, mask = 3, 2, 3
    elif port == 'gg':
        parts, shift, mask = 3, 4, 15
    else:
        parts, shift, mask = 3, 3, 7
    value = 0
    for i in range(parts):
        component = (color >> (i * shift)) & mask
        value |= ((component * level) >> 3) << (i * shift)
    return value


def read_pixels(path):
    rows = load_image(path)
    out = []
    for row in rows:
        line = []
        for pixel in row:
            r, g, b = pixel[:3]
            transparent = (len(pixel) == 4 and pixel[3] < 128) or (r, g, b) == (255, 0, 255)
            line.append(TRANSPARENT if transparent else (r, g, b))
        out.append(line)
    return out


def split8(image, x0, y0):
    return [row[x0:x0 + 8] for row in image[y0:y0 + 8]]


class Palettes:
    """Assign colour sets to palettes. ``size`` includes the shared colour 0.

    When exact placement is impossible and ``limit`` is already reached, the
    tile is mapped onto the closest existing palette and missing colours fall
    back to the nearest slot (matching ``maco_asset_pipeline.BundleBuilder``).
    Every approximation is recorded in ``self.conversions``.
    """

    def __init__(self, size, limit, zero, port=None):
        self.size, self.limit, self.zero = size, limit, zero
        self.port = port
        self.sets = []
        self.conversions = []

    def place(self, colors):
        colors = set(colors) - {self.zero}
        if len(colors) > self.size - 1:
            target = f'native {self.port}: ' if self.port else ''
            raise ValueError(
                f'{target}a tile uses {len(colors) + 1} colours '
                f'(including transparency); this console allows {self.size}. '
                f'Use a reduced asset set such as assets/gb or assets/4c')
        for index, entries in enumerate(self.sets):
            if colors <= set(entries):
                return index
        for index, entries in enumerate(self.sets):
            if len(set(entries) | colors) <= self.size - 1:
                entries.extend(sorted(colors - set(entries)))
                return index
        if len(self.sets) >= self.limit:
            if not self.sets:
                raise ValueError(f'more than {self.limit} palettes are needed')
            best = min(
                range(len(self.sets)),
                key=lambda i: sum(
                    min(_nes_rgb_distance_sq(c, e) for e in self.sets[i])
                    if self.sets[i] else 0
                    for c in colors
                ),
            )
            self.conversions.append(f'palette merged into #{best} (limit {self.limit})')
            return best
        self.sets.append(sorted(colors))
        return len(self.sets) - 1

    def index(self, palette, color):
        if color == self.zero or color is None:
            return 0
        entries = self.sets[palette]
        try:
            return entries.index(color) + 1
        except ValueError:
            if not entries:
                return 0
            best = min(range(len(entries)),
                       key=lambda i: _nes_rgb_distance_sq(entries[i], color))
            self.conversions.append(f'colour {color} -> {entries[best]} (nearest)')
            return best + 1


class ShadePalettes(Palettes):
    """Fixed-shade "palette" for LCDs without palette RAM (Supervision).

    The pixel value written to VRAM is the shade itself, so tiles are encoded
    straight from the quantised grey and no colour table is ever uploaded.
    Colour 0 / transparency maps to the (quantised) sky shade.
    """

    def __init__(self, port, sky):
        super().__init__(4, 1, sky, port)
        self.sky_shade = quantize(sky, port)[0] if sky else 0
        self.sets = [[(g, g, g) for i, g in enumerate(SVISION_GRAYS)
                      if i != self.sky_shade]]

    def place(self, colors):
        return 0

    def index(self, palette, color):
        if self.port in ('arduboy', 'pockstat'):
            # 4 = background: the OLED stays dark behind sprites and text.
            if color is None or color == self.zero:
                return 4
            return SVISION_GRAYS.index(color[0])
        if color is None:
            return self.sky_shade
        return SVISION_GRAYS.index(color[0])


class OricPalettes(Palettes):
    """Oric HIRES: one bit per pixel, the colour is a scanline attribute.

    Every opaque / non-sky pixel is ink (index 1); colours never merge into
    palettes, so no conversion is reported for them.
    """

    def __init__(self, sky, port='oric'):
        super().__init__(2, 1, sky, port)
        self.sets = [[WHITE]]

    def place(self, colors):
        return 0

    def index(self, palette, color):
        return 0 if color is None or color == self.zero else 1


def encode_tile(port, grid, sprite=False):
    """Encode an 8x8 grid of colour indices in the console's tile format."""
    data = bytearray()
    if port in ('gb', 'gbc', 'nes'):
        low, high = [], []
        for row in grid:
            lo = hi = 0
            for value in row:
                lo = (lo << 1) | (value & 1)
                hi = (hi << 1) | ((value >> 1) & 1)
            low.append(lo); high.append(hi)
            data += bytes((lo, hi))
        return bytes(low + high) if port == 'nes' else bytes(data)
    if port == 'gba':
        return bytes(row[x] | (row[x + 1] << 4) for row in grid for x in range(0, 8, 2))
    if port in ('oric', 'oric_font'):
        # Oric HIRES pixel byte: bit 6 set (pixel data, not an attribute),
        # bits 5..0 = six pixels with bit 5 leftmost. Map cells keep
        # ORIC_COLUMNS of the 8-pixel source; font glyphs (5 pixels in
        # columns 1..5) keep columns 0..5 unchanged.
        columns = ORIC_COLUMNS if port == 'oric' else range(6)
        return bytes(0x40 | sum((1 if row[x] else 0) << (5 - i) for i, x in enumerate(columns))
                     for row in grid)
    if port == 'x16':
        # VERA 4bpp tile: two pixels per byte, the left pixel in the high nibble.
        return bytes(((row[x] & 15) << 4) | (row[x + 1] & 15) for row in grid for x in range(0, 8, 2))
    if port in ('lynx',):
        # 4bpp, two pixels per byte, high nibble is the left pixel.
        return bytes((row[x] << 4) | row[x + 1] for row in grid for x in range(0, 8, 2))
    if port == 'arduboy':
        # SSD1306 page format: one byte per pixel column, bit 0 = top row. The
        # four shades (4 = background/sky) become 1-bit ordered-dither densities
        # 0/25/50/100 %, so a tile is eight bytes. Sprites interleave
        # (pixels, opaque-mask) per column: sixteen bytes.
        def lit(value, x, y):
            if value is None or value == 4:
                return 0
            light = 3 - (value & 3)
            return 1 if light >= 3 or light > ((0, 2), (3, 1))[y & 1][x & 1] else 0
        out = bytearray()
        for x in range(8):
            pixels = mask = 0
            for y in range(8):
                value = grid[y][x]
                if lit(value, x, y):
                    pixels |= 1 << y
                if sprite and value is not None:
                    mask |= 1 << y
            out.append(pixels)
            if sprite:
                out.append(mask)
        return bytes(out)
    if port == 'pockstat':
        # PocketStation LCD_VRAM: one 32-bit word per scanline, bit 0 = leftmost
        # pixel, 1 = black. A tile is eight bytes (one byte per scanline) that
        # the runtime ORs into the row word with a single shift. The four shades
        # (4 = background/sky = paper white) become 2x2 ordered-dither densities
        # of black: 0 / 50 / 75 / 100 %. Sprites interleave (pixels, opaque-mask)
        # per scanline so one halfword read fetches both.
        def black(value, x, y):
            if value is None or value == 4:
                return 0
            return 1 if (0, 2, 3, 4)[value & 3] > ((0, 2), (3, 1))[y & 1][x & 1] else 0
        out = bytearray()
        for y in range(8):
            pixels = mask = 0
            for x in range(8):
                value = grid[y][x]
                if black(value, x, y):
                    pixels |= 1 << x
                if sprite and value is not None:
                    mask |= 1 << x
            out.append(pixels)
            if sprite:
                out.append(mask)
        return bytes(out)
    if port == 'svision':
        # LCD 2bpp, four pixels per byte, the LEFT pixel in the LOW bit pair.
        if sprite:
            # 16 bytes of shades followed by 16 bytes of "keep" masks: a set
            # bit pair keeps the background (transparent), a clear pair
            # replaces it, so drawing is ``dst = (dst & keep) | shade``.
            shade, keep = bytearray(), bytearray()
            for row in grid:
                for x in range(0, 8, 4):
                    s = k = 0
                    for i in range(4):
                        value = row[x + i]
                        if value is None:
                            k |= 3 << (i * 2)
                        else:
                            s |= (value & 3) << (i * 2)
                    shade.append(s)
                    keep.append(k)
            # Interleave per row (shade0, shade1, keep0, keep1) so the 6502 blitter
            # walks a single pointer four bytes per scanline.
            rows = bytearray()
            for r in range(8):
                rows += bytes((shade[2 * r], shade[2 * r + 1], keep[2 * r], keep[2 * r + 1]))
            return bytes(rows)
        return bytes(sum((row[x + i] & 3) << (i * 2) for i in range(4))
                     for row in grid for x in range(0, 8, 4))
    if port == 'wswan':
        # WonderSwan 4bpp: eight rows of four bitplanes, MSB leftmost.
        for row in grid:
            planes = [0, 0, 0, 0]
            for value in row:
                for p in range(4):
                    planes[p] = (planes[p] << 1) | ((value >> p) & 1)
            data += bytes(planes)
        return bytes(data)
    if port in ('ngpc', 'ngp'):
        # Neo Geo Pocket: eight little-endian u16 row words, 2bpp, left pixel
        # in bits 15-14. Character RAM stores the same byte stream.
        for row in grid:
            word = 0
            for x, value in enumerate(row):
                word |= (value & 3) << (14 - x * 2)
            data += bytes((word & 0xFF, word >> 8))
        return bytes(data)
    if port in ('c64', 'vic20', 'plus4', 'zx', 'apple2'):
        # One-bit-per-pixel characters; bit 7 is the leftmost pixel.
        return bytes(sum((1 if value else 0) << (7 - x) for x, value in enumerate(row))
                     for row in grid)
    if port in ('bbc', 'cpc'):
        # Mode 5 / CPC Mode 1 interleave the two bitplanes as low/high nibbles,
        # with the leftmost pixel in bits 7 and 3.
        data = bytearray()
        for row in grid:
            for x in range(0, 8, 4):
                data.append(((row[x] & 1) << 3) | ((row[x + 1] & 1) << 2) |
                            ((row[x + 2] & 1) << 1) | (row[x + 3] & 1) |
                            (((row[x] >> 1) & 1) << 7) | (((row[x + 1] >> 1) & 1) << 6) |
                            (((row[x + 2] >> 1) & 1) << 5) | (((row[x + 3] >> 1) & 1) << 4))
        return bytes(data)
    if port in ('atari8', 'atari5200', 'atari7800'):
        # Two-bit-per-pixel characters: four pixels per byte, high pair leftmost.
        return bytes((row[x] << 6) | (row[x + 1] << 4) | (row[x + 2] << 2) | row[x + 3]
                     for row in grid for x in range(0, 8, 4))
    if port == 'genesis':
        return bytes((row[x] << 4) | row[x + 1] for row in grid for x in range(0, 8, 2))
    if port in ('sms', 'gg'):
        for row in grid:
            planes = [0, 0, 0, 0]
            for value in row:
                for p in range(4):
                    planes[p] = (planes[p] << 1) | ((value >> p) & 1)
            data += bytes(planes)
        return bytes(data)
    # PCE background character: rows of (plane0, plane1) then (plane2, plane3).
    low, high = bytearray(), bytearray()
    for row in grid:
        planes = [0, 0, 0, 0]
        for value in row:
            for p in range(4):
                planes[p] = (planes[p] << 1) | ((value >> p) & 1)
        low += bytes((planes[0], planes[1]))
        high += bytes((planes[2], planes[3]))
    return bytes(low + high)


def flip_nes_tile(data, flip_x=False, flip_y=False):
    """Mirror an encoded NES 2bpp tile: 8 low-plane rows, then 8 high."""
    if len(data) != 16:
        raise ValueError('native nes: tile data must be 16 bytes')

    def reverse_bits(value):
        value = ((value & 0xF0) >> 4) | ((value & 0x0F) << 4)
        value = ((value & 0xCC) >> 2) | ((value & 0x33) << 2)
        return ((value & 0xAA) >> 1) | ((value & 0x55) << 1)

    planes = [list(data[:8]), list(data[8:])]
    if flip_x:
        planes = [[reverse_bits(v) for v in plane] for plane in planes]
    if flip_y:
        planes = [plane[::-1] for plane in planes]
    return bytes(planes[0] + planes[1])


def encode_pce_sprite(grid16):
    """16x16 PCE sprite pattern: four planes of sixteen little-endian words."""
    data = bytearray()
    for p in range(4):
        for row in grid16:
            word = 0
            for value in row:
                word = (word << 1) | ((value >> p) & 1)
            data += bytes((word & 255, word >> 8))
    return bytes(data)


def parse_tones(path, port):
    notes = []
    for line in path.read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        freq, duration = map(int, line.split())
        if (freq and not 64 <= freq <= 4000) or not 1 <= duration <= 255:
            raise ValueError(f'invalid tone in {path}')
        if not freq:
            period = 0
        elif port in ('gb', 'gbc', 'gba'):
            period = max(1, min(2047, 2048 - round(131072 / freq)))
        elif port == 'nes':
            period = max(1, min(2047, round(1789773 / (16 * freq)) - 1))
        elif port == 'c64':
            period = max(1, min(65535, round(985248 / freq)))
        elif port == 'vic20':
            # VIC-I voice 2 (alto, divider 64): f = 1022727 / (64 * (127 - n)).
            # Stored as 1..127; plat_vic20.c sets bit 7 (0x80) to enable voice.
            period = max(1, min(126, 127 - round(15980 / freq)))
        elif port == 'plus4':
            # TED tone register (10 bits): f = 110840 / (1024 - reg) on PAL
            # (clock 1,773,447 Hz / 16). 0 stays reserved for silence.
            period = max(1, min(1022, round(1024 - 110840 / freq)))
        elif port == 'zx':
            # 48K beeper: the platform toggles every ``period`` T-states.
            period = max(1, min(65535, round(3500000 / (2 * freq))))
        elif port in ('cpc', 'oric'):
            # AY-3-8912 on the CPC and the Oric runs from a 1 MHz clock.
            period = max(1, min(4095, round(1000000 / (16 * freq))))
        elif port == 'x16':
            # VERA PSG: f = 48828.125 Hz * word / 2^17 (16-bit frequency word).
            period = max(1, min(65535, round(freq * 131072 / 48828.125)))
        elif port == 'apple2':
            period = max(1, min(65535, round(1000000 / (2 * freq))))
        elif port == 'bbc':
            # SN76489: 4 MHz / 32 / period.
            period = max(1, min(1023, round(4000000 / (32 * freq))))
        elif port == 'atari7800':
            # TIA AUDC=0x04 (div-2 pure square): f = 31440 / (2 * (AUDF + 1)).
            period = max(1, min(31, round(31440 / (2 * freq)) - 1))
        elif port in ('atari8', 'atari5200'):
            period = max(1, min(255, round(1789773 / (2 * freq)) - 1))
        elif port == 'lynx':
            # MIKEY audio: 8-bit counter, prescaler in the channel control
            # register (see plat_lynx.c). 16 us prescaler -> counter = 1 MHz / (16*freq).
            period = max(1, min(255, round(1000000 / (16 * freq))))
        elif port == 'arduboy':
            # Timer3 CTC toggling OC3A with the /8 prescaler:
            # f = 16 MHz / (2 * 8 * period), see plat_arduboy.c.
            period = max(1, min(65535, round(1000000 / freq)))
        elif port == 'pockstat':
            # Timer 1 at CPU/4 = 1,998,848 Hz (CLK_MODE 7, divider 2) toggles the
            # DAC every ``period`` ticks: f = 1998848 / (2 * period), see
            # plat_pockstat.c.
            period = max(1, min(65535, round(999424 / freq)))
        elif port == 'svision':
            # Square channel: f = 125000 / counter; the hardware register
            # holds counter - 1 (11 bits), see plat_svision.c.
            period = max(1, min(2048, round(125000 / freq)))
        elif port == 'wswan':
            # The WonderSwan platform converts the stored Hz value with
            # WS_SOUND_WAVE_HZ_TO_FREQ at setup time.
            period = max(1, min(65535, freq))
        elif port in ('ngpc', 'ngp'):
            # T6W28 tone divider: F = 3072000 / (32 * period).
            period = max(1, min(1023, round(3072000 / (32 * freq))))
        elif port == 'msx':
            period = max(1, min(4095, round(3579545 / (16 * freq))))
        else:
            limit = 1023 if port in ('sms', 'gg') else 4095
            period = max(1, min(limit, round(3579545 / (32 * freq))))
        notes.append((period, duration))
    if not 1 <= len(notes) <= 255:
        raise ValueError(f'{path} must contain 1..255 tones')
    return notes


def c_array(ctype, name, values, fmt='{}', per_line=16):
    lines = [f'static const {ctype} {name}[{max(len(values), 1)}] = {{']
    values = list(values) or [0]
    for i in range(0, len(values), per_line):
        lines.append('    ' + ', '.join(fmt.format(v) for v in values[i:i + per_line]) + ',')
    lines.append('};')
    return lines


def rom_chunks(name, blob, chunks):
    """Emit one independent-block LZ resource and its chunk table."""
    lines = c_array('uint8_t', f'{name}_lz', blob, '0x{:02x}')
    lines.append(f'static const MacoRomChunk {name}_chunks[{max(1, len(chunks))}] = {{')
    for offset, packed, out in chunks or [(0, 0, 0)]:
        lines.append(f'    {{{offset}, {packed}, {out}}},')
    lines.append('};')
    lines.append(f'#define {name.upper()}_CHUNKS {len(chunks)}')
    lines.append(f'#define {name.upper()}_COMPRESSED 1')
    return lines


def emit_tiles(name, tiles, port, compress):
    """Emit tile bytes, optionally behind the portable LZ block format."""
    raw = b''.join(tiles)
    if compress:
        chunk_size = 128 if port == 'nes' else 256
        blob, chunks = compress_chunks(raw, chunk_size)
        if worth_compressing(len(raw), blob, chunks):
            return rom_chunks(name, blob, chunks), True
    return c_array('uint8_t', name, raw, '0x{:02x}'), False


class PceBankPacker:
    """Place PCE assets in 8 KiB HuCard banks mapped at $6000-$7FFF.

    Banks 0..3 are the fixed 32 KiB code/rodata image; packed assets start at
    bank 4. Graphics may be split between banks, while maps/columns stay
    contiguous so the runtime can seek with one bank switch.
    """
    BANK = 8192

    def __init__(self, first_bank=5):
        self.first_bank = first_bank
        self.banks = []

    def _new_bank(self):
        self.banks.append(bytearray())
        return len(self.banks) - 1

    def add(self, data, contiguous=False):
        data = bytes(data)
        if contiguous and len(data) > self.BANK:
            raise ValueError(f'PCE banked resource uses {len(data)} bytes; the window is 8 KiB')
        descriptors = []
        position = 0
        while position < len(data):
            if not self.banks or len(self.banks[-1]) == self.BANK:
                self._new_bank()
            bank = len(self.banks) - 1
            free = self.BANK - len(self.banks[bank])
            take = min(free, len(data) - position)
            descriptors.append((self.first_bank + bank, len(self.banks[bank]), take))
            self.banks[bank].extend(data[position:position + take])
            position += take
            if contiguous:
                break
        return descriptors

    def blob(self):
        return b''.join(bytes(bank) + bytes(self.BANK - len(bank)) for bank in self.banks) if self.banks else b''




def nes_boot_nametables(cells, meta_tile, meta_pal):
    """Two adjacent 32x30 nametables and attributes for a camera at x=0."""
    result = []
    width = len(cells) // 15 if cells else 40
    cols = width * 2
    for table in range(2):
        for row in range(30):
            for col in range(32):
                wc = table * 32 + col
                meta = cells[(row >> 1) * width + (wc >> 1)] if wc < cols else 0
                result.append(meta_tile[meta * 4 + (row & 1) * 2 + (wc & 1)])
        for ar in range(8):
            for ac in range(8):
                value = 0
                for dy in range(2):
                    for dx in range(2):
                        row, wc = ar * 4 + dy * 2, table * 32 + ac * 4 + dx * 2
                        meta = cells[(row >> 1) * width + (wc >> 1)] if row < 30 and wc < cols else 0
                        value |= meta_pal[meta * 4] << (dy * 4 + dx * 2)
                result.append(value)
    return result


def flip_grid(grid, flip_x=False, flip_y=False):
    """Mirror a 2D grid without changing its dimensions."""
    if flip_y:
        grid = grid[::-1]
    if flip_x:
        grid = [row[::-1] for row in grid]
    return grid


def tiled_layer_wide(path):
    """Read a single-layer uncompressed orthogonal Tiled map (width 1..255 x 15)."""
    doc = json.loads(path.read_text(encoding='utf-8'))
    w, h = doc.get('width'), doc.get('height')
    if (not isinstance(w, int) or w < 1 or w > 255 or h != 15 or
            doc.get('tilewidth') != 16 or doc.get('tileheight') != 16):
        raise ValueError(f'wide native map must be 1..255 x 15 cells of 16px: {path}')
    layers = [layer for layer in doc.get('layers', []) if layer.get('type') == 'tilelayer']
    if len(layers) != 1 or len(doc.get('tilesets', [])) != 1 or len(layers[0].get('data', [])) != w * h:
        raise ValueError(f'wide native map needs one tileset and {w * h} uncompressed cells: {path}')
    tileset = doc['tilesets'][0]
    first = tileset.get('firstgid', 1)
    solid = set()
    if 'source' in tileset:
        ts = json.loads((path.parent / tileset['source']).read_text(encoding='utf-8'))
        for tile in ts.get('tiles', []):
            if any(p.get('name') == 'solid' and p.get('value') is True for p in tile.get('properties', [])):
                solid.add(tile['id'])
    cells = []
    for gid in layers[0]['data']:
        if not isinstance(gid, int) or gid < 0:
            raise ValueError(f'wide native map needs positive integer tile cells: {path}')
        cells.append(0 if gid == 0 else gid - first + 1)
    return cells, solid, w


def tiled_layer(path, allow_flip=False):
    doc = json.loads(path.read_text(encoding='utf-8'))
    width = doc.get('width')
    if (not isinstance(width, int) or width < 1 or width > 255 or doc.get('height') != 15
            or doc.get('tilewidth') != 16 or doc.get('tileheight') != 16):
        raise ValueError(f'native 8-bit maps must be 1..255 x 15 cells of 16px: {path}')
    layers = [layer for layer in doc.get('layers', []) if layer.get('type') == 'tilelayer']
    if len(layers) != 1:
        raise ValueError(f'native 8-bit maps need exactly one tile layer: {path}')
    if len(doc.get('tilesets', [])) != 1 or len(layers[0].get('data', [])) != width * 15:
        raise ValueError(f'native maps need one tileset and {width * 15} uncompressed tile cells: {path}')
    tileset = doc['tilesets'][0]
    first = tileset.get('firstgid', 1)
    solid = set()
    if 'source' in tileset:
        ts = json.loads((path.parent / tileset['source']).read_text(encoding='utf-8'))
        for tile in ts.get('tiles', []):
            if any(p.get('name') == 'solid' and p.get('value') is True for p in tile.get('properties', [])):
                solid.add(tile['id'])
    cells = []
    pack = None
    if allow_flip:
        # The map-cell layout lives in the standalone packer; import lazily
        # because that module imports this one for its colour tables.
        from maco_asset_pipeline import pack_gid
        pack = pack_gid
    for gid in layers[0]['data']:
        if not isinstance(gid, int) or gid < 0:
            raise ValueError(f'native maps need positive integer tile cells: {path}')
        flip_x = flip_y = False
        if gid & 0xF0000000:
            if not allow_flip:
                raise ValueError(f'native maps do not support flipped/rotated tile cells: {path}')
            if gid & 0x20000000:
                raise ValueError(f'native maps do not support diagonal tile flips: {path}')
            flip_x = bool(gid & 0x80000000)
            flip_y = bool(gid & 0x40000000)
            gid &= 0x0FFFFFFF
        cell = 0 if gid < first else gid - first + 1
        if cell > 255:
            raise ValueError(f'native maps support at most 255 metatile IDs: {path}')
        cells.append(pack(cell, flip_x, flip_y) if cell and pack else cell)
    return cells, solid


OVERLAY_LIMIT_COMPACT = 62
OVERLAY_LIMIT_UINT8 = 254
LEVEL_TILESET_PORTS = ('nes', 'gba', 'gb', 'gbc')


def overlay_metatile_limit(port, map_overlay=False):
    """Return the maximum metatile count allowed for ``port`` in overlay mode.

    Compact 6-bit patch tables (GB/GBC/NES/NGPC/SMS/GG and 8-bit overlay
    targets) reserve 63 as "unset", allowing 1..62 metatiles. Non-compact
    uint8_t patch tables (e.g. GBA) reserve 255, allowing 1..254 metatiles.
    Returns ``None`` when ``port`` is not subject to an overlay patch limit.
    """
    if port in ('gb', 'gbc', 'nes', 'ngpc', 'ngp', 'sms', 'gg'):
        return OVERLAY_LIMIT_COMPACT
    if port in ('c64', 'wswan', 'zx') and map_overlay:
        return OVERLAY_LIMIT_COMPACT
    if port == 'gba' and map_overlay:
        return OVERLAY_LIMIT_UINT8
    return None


def _validate_bg_tile_2bpp(tile_png, tile_id, qx, qy, grid, port):
    """Fail with exact file/tile/quadrant coordinates when an 8x8 BG tile overflows 2bpp."""
    colors = {c for row in grid for c in row}
    if len(colors) > 4:
        sample = ', '.join(str(c) for c in sorted(colors, key=lambda v: (v is not None, v or (0, 0, 0))))
        raise ValueError(
            f'native {port}: background tile #{tile_id} in {tile_png.name} '
            f'(8x8 quadrant at {qx},{qy}) uses {len(colors)} colours ({sample}); '
            f'this console allows 4 per 8x8 tile. Quantize the tile or reduce palette colours.')


def _gb_level_data(layers, tile_png, sky, font_palette_colors, font_tiles, font_lookup,
                   font_palette, solid_ids, port):
    """Build one independent 2bpp background tileset and map bundle per GB/GBC level.

    Uses the existing MBC5 assets bank (MACO_GB_ASSETS_BANK) so each level gets
    the shared font tiles first, then only the unique 8x8 quadrants its own map
    uses, plus its own CGB 8-palette set when ``port == 'gbc'``.
    """
    if tile_png is None:
        raise ValueError(f'native {port}: Tiled maps need a tile PNG asset')
    image = read_pixels(tile_png)
    if not image or not image[0]:
        raise ValueError(f'native {port}: tile sheet is empty')
    columns = len(image[0]) // 16
    if columns < 1:
        raise ValueError(f'native {port}: tile sheet must be at least 16 pixels wide')

    monochrome = port == 'gb'
    pal_limit = 1 if monochrome else 8
    levels = []
    for number, (cells, _solid) in enumerate(layers):
        level_pal = Palettes(pal_limit, 4, sky)
        if level_pal.place(set(font_palette_colors)) != font_palette:
            raise ValueError(f'native {port}: the font palette must be palette 0 of every level')
        local_ids = {0: 0}
        for cell in cells:
            if cell not in local_ids:
                local_ids[cell] = len(local_ids)
        if len(local_ids) > 256:
            raise ValueError(f'native {port}: level {number + 1} uses more than 256 metatiles')

        tiles = list(font_tiles)
        lookup = dict(font_lookup)
        metas = [None] * len(local_ids)
        metas[0] = [(0, font_palette) for _ in range(4)]

        for cell, local_id in local_ids.items():
            tile_id = cell & 0xFF
            if tile_id == 0:
                continue
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [row[tx * 16:tx * 16 + 16]
                               for row in image[ty * 16:ty * 16 + 16]]
            quarters = []
            for qy in (0, 8):
                for qx in (0, 8):
                    q = split8(source_tile, qx, qy)
                    q = [[sky if c is None else quantize(c, port)[1] for c in row] for row in q]
                    if not monochrome:
                        _validate_bg_tile_2bpp(tile_png, tile_id, qx, qy, q, port)
                    palette = level_pal.place({c for row in q for c in row})
                    grid = [[level_pal.index(palette, c) for c in row] for row in q]
                    data = encode_tile(port, grid)
                    key = (data, palette if not monochrome else 0)
                    if key not in lookup:
                        lookup[key] = len(tiles)
                        tiles.append(data)
                    quarters.append((lookup[key], palette))
            metas[local_id] = quarters

        if len(tiles) > 256:
            raise ValueError(
                f'native {port}: level {number + 1} needs {len(tiles)} background tiles; '
                'pattern table holds 256 (65 are reserved for the font)')

        meta_tile = []
        meta_pal = []
        for quarters in metas:
            for tile_index, palette in quarters:
                meta_tile.append(tile_index)
                meta_pal.append(palette)
        levels.append({
            'tiles': tiles,
            'tile_count': len(tiles),
            'meta_tile': meta_tile,
            'meta_pal': meta_pal,
            'meta_solid': [1 if ((cell & 0xFF) - 1) in solid_ids else 0 for cell in local_ids],
            'cells': [local_ids[cell] for cell in cells],
            'palettes': [list(entries) for entries in level_pal.sets],
        })
    return levels


def _gba_level_data(layers, tile_png, sky, font_palette_colors, font_tiles, font_lookup,
                    font_palette, solid_ids):
    """Build one independent 4bpp background tileset and map bundle per GBA level.

    Each level gets the shared font tiles first, then only the 16x16 metatiles
    its own map uses, plus an independent 16-palette GBA background set.
    """
    if tile_png is None:
        raise ValueError('native gba: Tiled maps need a tile PNG asset')
    image = read_pixels(tile_png)
    if not image or not image[0]:
        raise ValueError('native gba: tile sheet is empty')
    columns = len(image[0]) // 16
    if columns < 1:
        raise ValueError('native gba: tile sheet must be at least 16 pixels wide')

    levels = []
    for number, (cells, _solid) in enumerate(layers):
        level_pal = Palettes(16, 16, sky)
        if level_pal.place(set(font_palette_colors)) != font_palette:
            raise ValueError('native gba: the font palette must be palette 0 of every level')
        local_ids = {0: 0}
        for cell in cells:
            if cell not in local_ids:
                local_ids[cell] = len(local_ids)
        if len(local_ids) > 256:
            raise ValueError(f'native gba: level {number + 1} uses more than 256 metatiles')

        tiles = list(font_tiles)
        lookup = dict(font_lookup)
        metas = [None] * len(local_ids)
        metas[0] = [(0, font_palette) for _ in range(4)]

        for cell, local_id in local_ids.items():
            tile_id = cell & 0xFF
            if tile_id == 0:
                continue
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [row[tx * 16:tx * 16 + 16]
                               for row in image[ty * 16:ty * 16 + 16]]
            full = [[sky if c is None else quantize(c, 'gba')[1] for c in row]
                    for row in source_tile]
            quarters = []
            for qy in (0, 8):
                for qx in (0, 8):
                    q = [row[qx:qx + 8] for row in full[qy:qy + 8]]
                    palette = level_pal.place({c for row in q for c in row})
                    grid = [[level_pal.index(palette, c) for c in row] for row in q]
                    data = encode_tile('gba', grid)
                    key = (data, palette)
                    if key not in lookup:
                        lookup[key] = len(tiles)
                        tiles.append(data)
                    quarters.append((lookup[key], palette))
            metas[local_id] = quarters

        if len(tiles) > 1024:
            raise ValueError(
                f'native gba: level {number + 1} needs {len(tiles)} background tiles; '
                'GBA BG charblock holds 1024 4bpp tiles')

        meta_tile = []
        meta_pal = []
        for quarters in metas:
            for tile_index, palette in quarters:
                meta_tile.append((palette << 12) | tile_index)
                meta_pal.append(palette)
        levels.append({
            'tiles': tiles,
            'tile_count': len(tiles),
            'tile_bytes': len(tiles) * 32,
            'meta_tile': meta_tile,
            'meta_pal': meta_pal,
            'meta_solid': [1 if ((cell & 0xFF) - 1) in solid_ids else 0 for cell in local_ids],
            'cells': [local_ids[cell] for cell in cells],
            'palettes': [list(entries) for entries in level_pal.sets],
        })
    return levels


def _nes_level_data(layers, tile_png, sky, font_palette_colors, font_tiles, font_lookup,
                    font_palette, solid_ids):
    """Build one independent background tileset and map bundle per level.

    Each level gets the shared 65-tile font first, then only the 16x16
    metatiles its map actually uses. The map is remapped to local metatile
    IDs, so the runtime never needs a global 256-entry metatile table per
    level. The result fits one 8 KiB MMC3 bank for every legal 40x15 map.

    Each level also gets an independent four-palette background set (palette 0
    is always the shared font palette), so levels are no longer forced to share
    one global set of four palettes.
    """
    if tile_png is None:
        raise ValueError('native nes: Tiled maps need a tile PNG asset')
    image = read_pixels(tile_png)
    if not image or not image[0]:
        raise ValueError('native nes: tile sheet is empty')
    columns = len(image[0]) // 16
    if columns < 1:
        raise ValueError('native nes: tile sheet must be at least 16 pixels wide')

    levels = []
    for number, (cells, _solid) in enumerate(layers):
        level_pal = Palettes(4, 4, sky)
        if level_pal.place(set(font_palette_colors)) != font_palette:
            raise ValueError('native nes: the font palette must be palette 0 of every level')
        local_ids = {0: 0}
        for cell in cells:
            if cell not in local_ids:
                local_ids[cell] = len(local_ids)
        if len(local_ids) > 256:
            raise ValueError(f'native nes: level {number + 1} uses more than 256 metatiles')

        tiles = list(font_tiles)
        lookup = dict(font_lookup)
        metas = [None] * len(local_ids)
        metas[0] = [(0, font_palette) for _ in range(4)]

        for cell, local_id in local_ids.items():
            tile_id = cell & 0xFF
            if tile_id == 0:
                continue
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [row[tx * 16:tx * 16 + 16]
                               for row in image[ty * 16:ty * 16 + 16]]
            # A flipped map cell is a different metatile; materialise it by
            # mirroring the source tile before splitting into quarters.
            source_tile = flip_grid(source_tile, bool(cell & 0x100), bool(cell & 0x200))
            full = [[sky if c is None else quantize(c, 'nes')[1] for c in row]
                    for row in source_tile]
            full = _limit_nes_colors(full, sky)
            full, palette = _place_nes_palette(level_pal, full, sky)
            quarters = []
            for qy in (0, 8):
                for qx in (0, 8):
                    q = [row[qx:qx + 8] for row in full[qy:qy + 8]]
                    grid = [[level_pal.index(palette, c) for c in row] for row in q]
                    data = encode_tile('nes', grid)
                    key = (data, palette)
                    if key not in lookup:
                        lookup[key] = len(tiles)
                        tiles.append(data)
                    quarters.append((lookup[key], palette))
            metas[local_id] = quarters

        if len(tiles) > 256:
            raise ValueError(
                f'native nes: level {number + 1} needs {len(tiles)} background tiles; '
                'the NES background pattern table holds 256 (65 are reserved for the font)')

        meta_tile, meta_pal = [], []
        for quarters in metas:
            meta_tile += [tile for tile, _palette in quarters]
            meta_pal += [palette for _tile, palette in quarters]
        meta_solid = [0] * len(local_ids)
        for cell, local_id in local_ids.items():
            tile_id = cell & 0xFF
            if tile_id:
                meta_solid[local_id] = 1 if (tile_id - 1) in solid_ids else 0
        levels.append({
            'tiles': tiles,
            'tile_count': len(tiles),
            'meta_tile': meta_tile,
            'meta_pal': meta_pal,
            'meta_solid': meta_solid,
            'meta_count': len(local_ids),
            'cells': [local_ids[cell] for cell in cells],
            'palettes': [list(entries) for entries in level_pal.sets],
        })
    return levels


def _oric_tables(bg_tiles, unique_maps, map_image_ids, tile_png, sky, cam_y, sprites):
    """Oric colour plan and plane-major tile data (plat_oric.c / oric_fast.s).

    Colour clash plan: HIRES attributes are serial and per scanline, so every
    screen line starts with two attribute bytes: column 0 = paper (the sky
    colour), column 1 = ink. All pixels of a line share that ink. For each
    playfield line the ink is the most frequent non-paper Oric colour of the
    map pixels on that world line (counted over all 640 world pixels); lines
    without map pixels use the most frequent sprite colour, the HUD lines use
    white (black on a white paper).
    """
    paper = quantize(sky, 'oric')[0]
    text_ink = 0 if paper == 7 else 7
    sprite_counts = Counter(quantize(c, 'oric')[0] for _ident, image in sprites
                            for row in image for c in row if c is not None)
    free = [c for c, _n in sprite_counts.most_common() if c != paper]
    free_ink = free[0] if free else text_ink
    image = read_pixels(tile_png) if tile_png else None
    columns = len(image[0]) // 16 if image else 1
    lines = [f'#define MACO_ORIC_PAPER {paper}', f'#define MACO_ORIC_TEXT_INK {text_ink}',
             f'#define MACO_ORIC_FREE_INK {free_ink}', f'#define MACO_ORIC_INK_LINES {240 - cam_y}']
    for image_id, cells in enumerate(unique_maps):
        inks = []
        for wy in range(cam_y, 240):
            counts = Counter()
            for mx in range(40):
                cell = cells[(wy >> 4) * 40 + mx] if (wy >> 4) * 40 + mx < len(cells) else 0
                tile_id = cell & 0xFF
                if not tile_id or image is None:
                    continue
                tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
                ry = 15 - (wy & 15) if cell & 0x200 else wy & 15
                if ty * 16 + 16 > len(image):
                    continue
                for c in image[ty * 16 + ry][tx * 16:tx * 16 + 16]:
                    if c is not None:
                        q = quantize(c, 'oric')[0]
                        if q != paper:
                            counts[q] += 1
            inks.append(counts.most_common(1)[0][0] if counts else free_ink)
        lines += c_array('uint8_t', f'maco_oric_ink_{image_id}', inks, per_line=24)
    for dst in (1, 2):
        if dst >= len(map_image_ids) or map_image_ids[dst] == map_image_ids[0]:
            lines.append(f'#define maco_oric_ink_{dst} maco_oric_ink_0')
        elif map_image_ids[dst] == map_image_ids[1]:
            lines.append(f'#define maco_oric_ink_{dst} maco_oric_ink_1')
    lines += c_array('uint8_t', 'maco_oric_fade', [_fade_color('oric', c, level) for level in range(9) for c in range(8)])
    # Plane-major tiles: byte k of tile t at k * 256 + t, so the 6502 reads
    # each tile line with one absolute,X load (oric_fast.s).
    planes = bytearray(b'\x40' * 2048)
    for t, data in enumerate(bg_tiles):
        for k in range(8):
            planes[k * 256 + t] = data[k]
    planes_lines = c_array('uint8_t', 'maco_oric_planes', planes, '0x{:02x}')
    planes_lines[0] = 'const uint8_t maco_oric_planes[2048] = {   /* not static: used by oric_fast.s */'
    return lines + planes_lines


def build(program_assets, source, port, sky, cam_y=96, level_tilesets=False, bank_output=None,
          map_overlay=False):
    """Return the C header text for ``port``.

    ``bank_output`` enables the banked PC Engine layout: large resources move
    to 8 KiB HuCard banks and the file is written next to the fixed image.
    ``map_overlay`` makes the legacy tileset include every tile in the PNG
    sheet so runtime map_set() can select tiles not used by the base map.
    """
    sprites, tile_png, maps, audio = [], None, [], {}
    asset_conversions = []
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind not in (ASSET_SPRITE, ASSET_TILE, ASSET_TILED, ASSET_SOUND, ASSET_MUSIC):
            raise ValueError(f'native {port}: unsupported asset type {kind}: {path}')
        if kind == ASSET_SPRITE:
            image = read_pixels(path)
            if len(image) != 16 or any(len(row) != 16 for row in image):
                raise ValueError(f'native {port}: sprites must be 16x16: {path}')
            if port in ('gb', 'gbc', 'ngpc', 'ngp'):
                # Fail early with the offending file and quadrant instead of a
                # generic palette message during tile packing.
                for qy in (0, 8):
                    for qx in (0, 8):
                        colors = {quantize(c, port)[1]
                                  for row in image[qy:qy + 8] for c in row[qx:qx + 8]
                                  if c is not None}
                        if len(colors) > 3:
                            raise ValueError(
                                f'native {port}: sprite {path} uses {len(colors)} opaque '
                                f'colours in the 8x8 tile at ({qx},{qy}); this console '
                                f'allows 3 plus transparency. Use assets/4c or assets/gb')
            if ident not in [s[0] for s in sprites]:
                sprites.append((ident, image))
        elif kind == ASSET_TILE and tile_png is None:
            tile_png = path
        elif kind == ASSET_TILED:
            maps.append(path)
        elif kind in (ASSET_SOUND, ASSET_MUSIC):
            if path.suffix.lower() != '.m8t':
                raise ValueError(f'native {port}: audio must use .m8t tones: {path}')
            if port == 'gba' and kind in audio:
                kind_label = 'music' if kind == ASSET_MUSIC else 'sound'
                asset_conversions.append(
                    f'extra {kind_label} asset #{ident} skipped ({path.name}; port keeps first {kind_label})')
                continue
            audio.setdefault(kind, (ident, parse_tones(path, port)))
    if not sprites:
        sprites = [(0, [[None] * 16 for _ in range(16)])]
    if level_tilesets:
        if port not in LEVEL_TILESET_PORTS:
            supported = ', '.join(p.upper() for p in LEVEL_TILESET_PORTS)
            raise ValueError(f'native level tilesets are only available on {supported}')
        if len(maps) > MAX_NES_LEVELS:
            raise ValueError(f'native nes: {len(maps)} maps exceed the {MAX_NES_LEVELS}-level guard; the 512 KiB MMC3 PRG budget is checked by the bank packer')
    elif len(maps) > 3:
        if port == 'nes':
            raise NesCodeBankingRequired(
                f'{len(maps)} Tiled maps need the banked level profile')
        if len(maps) <= 100:
            pass
        else:
            raise ValueError(f'native {port}: at most 100 Tiled maps are supported')

    monochrome = port in ('gb', 'apple2')
    # Oric: one-bit cells like the other hires ports; the ink comes from a
    # per-scanline attribute instead of a per-cell colour (see the Oric block).
    cell_hires = port in ('c64', 'vic20', 'plus4', 'zx', 'apple2', 'oric')
    cell_four = port in ('atari8', 'atari5200')
    cell_flat = port in ('cpc', 'bbc', 'atari7800')
    if port not in ('apple2', 'oric') and maps and tile_png and sky in (SKY_DEFAULT, (255, 255, 255)):
        _first_cells, _ = tiled_layer(maps[0], allow_flip=True)
        _sheet = read_pixels(tile_png)
        _sh, _sw = len(_sheet), len(_sheet[0]) if _sheet else 0
        _cols = max(1, _sw // 16)
        _counts = Counter()
        _none_count = 0
        for _cell in _first_cells[:160]:
            _idx = (_cell & 0xFF) - 1
            if _idx < 0:
                _none_count += 64
                continue
            _tx, _ty = (_idx % _cols) * 16, (_idx // _cols) * 16
            if _ty + 16 <= _sh and _tx + 16 <= _sw:
                for _y in range(_ty, _ty + 16, 2):
                    for _x in range(_tx, _tx + 16, 2):
                        _px = _sheet[_y][_x]
                        if _px is not None:
                            _counts[quantize(_px, port)[1]] += 1
                        else:
                            _none_count += 1
        if _counts:
            _top_col, _top_cnt = _counts.most_common(1)[0]
            if _top_cnt > _none_count:
                sky = _top_col
    if port in ('gb', 'nes'):
        sky = quantize(sky, port)[1]
    if port == 'apple2':
        sky = quantize(BLACK, port)[1]
    if port in ('c64', 'cpc', 'bbc', 'atari7800', 'zx', 'vic20', 'plus4', 'ngpc', 'ngp', 'svision', 'arduboy', 'pockstat',
                'oric', 'x16'):
        sky = quantize(sky, port)[1]
    per_tile = port in ('gb', 'gbc', 'nes', 'c64', 'plus4', 'zx', 'ngpc', 'ngp', 'x16')
    # The new char-cell ports dedicate the first two rows to a static HUD, so
    # their camera already starts on a cell boundary.
    first_row = cam_y // 8 + (0 if port in ('c64', 'vic20', 'plus4', 'atari8', 'atari5200', 'lynx', 'wswan',
                                            'zx', 'cpc', 'apple2', 'bbc', 'atari7800', 'ngpc', 'ngp', 'svision', 'arduboy', 'pockstat',
                                            'oric', 'x16') else 2)
    # Plus/4: every hires cell picks its ink from the 121 TED colours, so the
    # one-colour "palettes" are only limited by the size of the fade tables.
    bg_limit = (64 if port == 'plus4' else 16 if port in ('c64', 'vic20', 'ngpc', 'ngp') else 8 if port == 'zx' else
                1 if port in ('gb', 'apple2', 'cpc', 'bbc', 'atari7800') else
                4 if port == 'nes' else 8 if per_tile else 1)
    spr_limit = (64 if port == 'plus4' else 16 if port in ('c64', 'vic20', 'ngpc', 'ngp') else 8 if port == 'zx' else
                 2 if port == 'gb' else 1 if port in ('apple2', 'cpc', 'bbc', 'atari7800') else
                 4 if port == 'nes' else 8 if per_tile else 1)
    # X16: VERA 4bpp tiles pick one of 16 palette offsets (15 colours + 0).
    palette_size = (2 if port in ('c64', 'vic20', 'plus4', 'zx', 'apple2', 'oric') else
                    16 if port == 'x16' else
                    4 if (cell_four or cell_flat or per_tile) else 16)
    bg_pal = (ShadePalettes(port, sky) if port in SHADE_PORTS
              else OricPalettes(sky, port) if port == 'oric'
              else Palettes(palette_size, bg_limit, sky, port))
    if port in SHADE_PORTS:
        spr_pal = ShadePalettes(port, None)
    elif port == 'oric':
        spr_pal = OricPalettes(None, port)
    elif cell_four or cell_flat:
        # These bitmap modes expose one four-colour global palette. Sharing it
        # between the playfield and sprites avoids a mid-frame palette change.
        spr_pal = bg_pal
    else:
        spr_pal = Palettes(palette_size, spr_limit, None, port)
    white, black = quantize(WHITE, port)[1], quantize(BLACK, port)[1]
    font_palette = bg_pal.place({white} if cell_hires else {white, black})

    # Background tiles: 0 = sky, 1..64 = font, then level quarters.
    bg_tiles, bg_lookup = [], {}

    def add_bg(grid_colors, palette):
        grid = [[bg_pal.index(palette, c) for c in row] for row in grid_colors]
        data = encode_tile(port, grid)
        key = (data, palette if per_tile else 0)
        if key not in bg_lookup:
            bg_lookup[key] = len(bg_tiles)
            bg_tiles.append(data)
        return bg_lookup[key]

    blank = [[None] * 8 for _ in range(8)]
    add_bg(blank, font_palette)
    font_colors = ({0: None, 1: white, 2: None} if port == 'oric'      # 6-pixel cells: no shadow
                   else {0: None, 1: white, 2: white} if cell_hires
                   else {0: None, 1: white, 2: black})
    font_tile_map = []
    dedup_font = port == 'bbc'
    for code in range(FONT_FIRST, FONT_FIRST + FONT_COUNT):
        grid = [[font_colors[v] for v in row] for row in glyph(code)]
        data = encode_tile('oric_font' if port == 'oric' else port,
                           [[bg_pal.index(font_palette, c) for c in row] for row in grid])
        key = (data, font_palette if per_tile else 0)
        if dedup_font:
            index = bg_lookup.get(key)
            if index is None:
                index = len(bg_tiles)
                bg_lookup[key] = index
                bg_tiles.append(data)
            font_tile_map.append(index)
        else:
            bg_lookup.setdefault(key, len(bg_tiles))
            bg_tiles.append(data)                   # keep one tile per character

    metatiles, meta_solid = [], []
    solid_ids = set()
    map_cells = []
    map_widths = []
    wide_maps = False
    level_data = None
    if level_tilesets:
        if not maps:
            level_data = [{
                'tiles': list(bg_tiles), 'tile_count': len(bg_tiles),
                'meta_tile': [0, 0, 0, 0], 'meta_pal': [font_palette] * 4,
                'meta_solid': [0], 'meta_count': 1, 'cells': [0] * 600,
            }]
            map_cells = [[0] * 600]
        else:
            layers = [tiled_layer(p, allow_flip=(port == 'nes')) for p in maps]
            map_widths = [len(cells) // 15 for cells, _ in layers]
            wide_maps = any(w != 40 for w in map_widths)
            solid_ids = layers[0][1]
            if any(solid != solid_ids for _, solid in layers):
                raise ValueError('native maps must share solid tile properties')
            if port == 'gba':
                level_data = _gba_level_data(layers, tile_png, sky, bg_pal.sets[font_palette],
                                             bg_tiles, bg_lookup, font_palette, solid_ids)
            elif port in ('gb', 'gbc'):
                level_data = _gb_level_data(layers, tile_png, sky, bg_pal.sets[font_palette],
                                            bg_tiles, bg_lookup, font_palette, solid_ids, port)
            else:
                level_data = _nes_level_data(layers, tile_png, sky, bg_pal.sets[font_palette],
                                             bg_tiles, bg_lookup, font_palette, solid_ids)
            map_cells = [level['cells'] for level in level_data]
    elif maps:
        if port in ('gba', 'genesis', 'ngpc', 'ngp', 'gb', 'gbc', 'megaduck', 'sms', 'gg', 'wswan'):
            wlayers = [tiled_layer_wide(p) for p in maps]
            layers = [(cells, solid) for cells, solid, _ in wlayers]
            map_widths = [w for _, _, w in wlayers]
            wide_maps = any(w != 40 for w in map_widths)
        else:
            layers = [tiled_layer(p, allow_flip=(port == 'nes')) for p in maps]
            map_widths = [len(cells) // 15 for cells, _ in layers]
            wide_maps = any(w != 40 for w in map_widths)
        solid_ids = layers[0][1]
        if any(solid != solid_ids for _, solid in layers):
            raise ValueError('native maps must share solid tile properties')
        map_cells = [cells for cells, _ in layers]
        if tile_png is None:
            raise ValueError(f'native {port}: Tiled maps need a tile PNG asset')
        image = read_pixels(tile_png)
        columns = len(image[0]) // 16
        used = sorted({c & 0xFF for cells in map_cells for c in cells if c})
        max_tile = max(used, default=0)
        if (port in ('gb', 'gbc', 'nes', 'ngpc', 'ngp', 'sms', 'gg')
                or (port in ('c64', 'wswan', 'zx', 'gba', 'genesis') and map_overlay)):
            # Map-overlay targets and script maps can address any tile in the
            # sheet, even tiles that do not appear in the base Tiled map.
            sheet_tiles = columns * (len(image) // 16)
            if sheet_tiles > max_tile:
                max_tile = sheet_tiles
        nes_tile_plans = None
        if port == 'nes':
            tile_grids = {}
            groups = {}
            for tile_id in range(1, max_tile + 1):
                tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
                if ty * 16 + 16 > len(image):
                    source_tile = [[None] * 16 for _ in range(16)]
                else:
                    source_tile = [r[tx * 16:tx * 16 + 16] for r in image[ty * 16:ty * 16 + 16]]
                full = [[sky if c is None else quantize(c, port)[1] for c in row] for row in source_tile]
                full = _limit_nes_colors(full, sky)
                tile_grids[tile_id] = full
                counts = Counter(color for row in full for color in row
                                 if color is not None and color != sky)
                if counts:
                    groups.setdefault(frozenset(counts), Counter()).update(counts)
            planned = _plan_nes_palettes(list(groups.values()), required=(black, white), limit=4)
            # Palette 0 is the fixed font palette; keep black at index 1 and
            # white at index 2 so the glyph tiles already encoded keep working.
            ordered = []
            for index, palette in enumerate(planned):
                if index == 0:
                    if sky == black:
                        ordered.append([white] + [c for c in palette if c not in (black, white)])
                    else:
                        ordered.append([black, white] + [c for c in palette if c not in (black, white)])
                else:
                    ordered.append(list(palette))
            bg_pal.sets[:] = ordered
            group_mapping = {}
            for key, counts in groups.items():
                palette, mapping, _cost = _nes_palette_mapping(counts, ordered)
                group_mapping[key] = (palette, mapping)
            nes_tile_plans = {}
            for tile_id, full in tile_grids.items():
                counts = Counter(color for row in full for color in row
                                 if color is not None and color != sky)
                if not counts:
                    nes_tile_plans[tile_id] = (full, font_palette)
                else:
                    palette, mapping = group_mapping[frozenset(counts)]
                    mapped = [[None if color is None else
                               sky if color == sky else mapping[color] for color in row]
                              for row in full]
                    nes_tile_plans[tile_id] = (mapped, palette)
        # Flipped placements become extra metatiles after the base table, so
        # existing map IDs (and map-overlay patches) keep their meaning.
        variant_cells = list(range(max_tile + 1))
        if port == 'nes':
            for cell in sorted({c for cells in map_cells for c in cells if c > max_tile}):
                variant_cells.append(cell)
            cell_meta = {cell: index for index, cell in enumerate(variant_cells)}
            map_cells = [[cell_meta[c] for c in cells] for cells in map_cells]
        for meta_id, cell in enumerate(variant_cells[1:], 1):
            tile_id = cell & 0xFF
            flip_x, flip_y = bool(cell & 0x100), bool(cell & 0x200)
            if nes_tile_plans is not None:
                full, palette = nes_tile_plans[tile_id]
                full = flip_grid(full, flip_x, flip_y)
                quarters = []
                for qy in (0, 8):
                    for qx in (0, 8):
                        q = [row[qx:qx + 8] for row in full[qy:qy + 8]]
                        quarters.append((add_bg(q, palette), palette))
                metatiles.append(quarters)
                meta_solid.append(1 if (tile_id - 1) in solid_ids else 0)
                continue
            tx, ty = (tile_id - 1) % columns, (tile_id - 1) // columns
            if ty * 16 + 16 > len(image):
                source_tile = [[None] * 16 for _ in range(16)]
            else:
                source_tile = [r[tx * 16:tx * 16 + 16] for r in image[ty * 16:ty * 16 + 16]]
            if cell_four or port in ('lynx', 'svision', 'arduboy', 'pockstat'):
                full = [[sky if c is None else quantize(c, port)[1] for c in row] for row in source_tile]
                full, palette = _place_nes_palette(bg_pal, full, sky)
                quarters = []
                for qy in (0, 8):
                    for qx in (0, 8):
                        q = [row[qx:qx + 8] for row in full[qy:qy + 8]]
                        quarters.append((add_bg(q, palette), palette))
            elif cell_hires:
                quarters = []
                for qy in (0, 8):
                    for qx in (0, 8):
                        q = split8(source_tile, qx, qy)
                        q = [[sky if c is None else quantize(c, port)[1] for c in row] for row in q]
                        q = _limit_colors(q, sky, 1)
                        palette = bg_pal.place({c for row in q for c in row if c not in (None, sky)})
                        quarters.append((add_bg(q, palette), palette))
            elif cell_flat:
                quarters = []
                for qy in (0, 8):
                    for qx in (0, 8):
                        q = split8(source_tile, qx, qy)
                        q = [[sky if c is None else quantize(c, port)[1] for c in row] for row in q]
                        q = _limit_colors(q, sky, 3)
                        palette = bg_pal.place({c for row in q for c in row if c not in (None, sky)})
                        quarters.append((add_bg(q, palette), palette))
            else:
                quarters = []
                for qy in (0, 8):
                    for qx in (0, 8):
                        q = split8(source_tile, qx, qy)
                        q = [[sky if c is None else quantize(c, port)[1] for c in row] for row in q]
                        if port in ('gbc', 'ngpc', 'ngp'):
                            _validate_bg_tile_2bpp(tile_png, tile_id, qx, qy, q, port)
                        palette = bg_pal.place({c for row in q for c in row})
                        quarters.append((add_bg(q, palette), palette))
            metatiles.append(quarters)
            meta_solid.append(1 if (tile_id - 1) in solid_ids else 0)

    overlay_limit = overlay_metatile_limit(port, map_overlay=map_overlay) if maps else None
    if overlay_limit is not None and len(metatiles) > overlay_limit:
        kind = 'compact ' if overlay_limit == OVERLAY_LIMIT_COMPACT else ''
        raise ValueError(
            f'native {port}: {len(metatiles)} Tiled tiles exceed the {overlay_limit}-tile '
            f'limit of the {kind}map-overlay patch table')

    # Sprites: 4 tiles each (8x16 order TL, BL, TR, BR); SMS/GG add mirrored copies.
    # Identical frames share one tile block. NES sprites are four independent
    # 8x8 OAM patterns, so those patterns are deduplicated individually and a
    # per-quadrant index table is emitted (the hardware allows non-contiguous
    # patterns there). The other ports need a contiguous 2x2/8x16 block, so
    # only complete frames can be shared on those machines.
    sprite_tiles, sprite_info = [], []
    frame_lookup = {}
    pattern_lookup = {}
    sprite_quadrant_tile, sprite_quadrant_pal = [], []
    sprite_quarter_pal = []
    c64_flip_base, c64_color = [], []
    nes_frames = []

    def add_pattern(data):
        found = pattern_lookup.get(data)
        if found is not None:
            return found
        index = len(sprite_tiles)
        sprite_tiles.append(data)
        pattern_lookup[data] = (index, False, False)
        if port == 'nes':
            # OAM flips in hardware, so one canonical pattern serves every
            # mirrored orientation; the cell records which flip to apply.
            for flip_x, flip_y in ((True, False), (False, True), (True, True)):
                pattern_lookup.setdefault(flip_nes_tile(data, flip_x, flip_y),
                                          (index, flip_x, flip_y))
        return index, False, False

    nes_sprite_plan = None
    if port == 'nes':
        sky_avoid_logged = set()
        groups = {}
        for _ident, image in sprites:
            q = []
            for row in image:
                qrow = []
                for c in row:
                    if c is None:
                        qrow.append(None)
                    else:
                        _ni, rgb = _quantize_nes_avoid_sky(c, sky)
                        _, raw_rgb = _quantize_nes(c)
                        if rgb != raw_rgb and (c, rgb) not in sky_avoid_logged:
                            sky_avoid_logged.add((c, rgb))
                            spr_pal.conversions.append(
                                f'sprite colour {c} shifted from sky {raw_rgb} -> {rgb}')
                        qrow.append(rgb)
                q.append(qrow)
            for qx in (0, 8):
                for qy in (0, 8):
                    colors = [row[qx:qx + 8] for row in q[qy:qy + 8]]
                    colors = _limit_nes_colors(colors, None)
                    counts = Counter(color for row in colors for color in row if color is not None)
                    if counts:
                        groups.setdefault(frozenset(counts), Counter()).update(counts)
        planned = [list(palette) for palette in _plan_nes_palettes(
            list(groups.values()), limit=4,
            residual_distance=_nes_rgb_distance_l1)]
        spr_pal.sets[:] = planned
        nes_sprite_plan = {}
        for key, counts in groups.items():
            palette, mapping, _cost = _nes_palette_mapping(counts, planned)
            nes_sprite_plan[key] = (palette, mapping)

    for ident, image in sprites:
        q = ([[None if c is None else _quantize_nes_avoid_sky(c, sky)[1] for c in row] for row in image]
             if port == 'nes' else
             [[None if c is None else quantize(c, port)[1] for c in row] for row in image])
        if port == 'c64':
            # VIC-II hardware sprites are 24x21, one colour per sprite, and
            # cannot be mirrored by the chip. Emit 16x16 masks centred in the
            # hardware cell, plus a pre-mirrored copy; identical masks share
            # one 64-byte pattern even when their colour differs.
            opaque = [c for row in q for c in row if c is not None]
            color = quantize(Counter(opaque).most_common(1)[0][0], 'c64')[0] if opaque else 0
            bases = []
            for mirror in (0, 1):
                data = bytearray(64)
                for y in range(16):
                    for x in range(16):
                        if image[y][x] is None:
                            continue
                        px = 4 + (15 - x if mirror else x)
                        py = 2 + y
                        data[py * 3 + (px >> 3)] |= 1 << (7 - (px & 7))
                bases.append(add_pattern(bytes(data))[0])
            base, palette = bases[0], color
            c64_flip_base.append(bases[1])
            c64_color.append(color)
        elif port == 'oric':
            # Oric HIRES software sprite: 16x16 resampled to 12x16 (two 6-pixel
            # bytes per line, ORIC_COLUMNS per 8-pixel half), then the same 16
            # lines mirrored: 64 bytes per frame. The platform ORs them into the
            # bitmap, so only opaque pixels matter (the line ink colours them).
            columns = [c for half in (0, 8) for c in (half + x for x in ORIC_COLUMNS)]
            normal, mirrored = bytearray(), bytearray()
            for row in image:
                bits = [0 if row[x] is None else 1 for x in columns]
                for source, out in ((bits, normal), (bits[::-1], mirrored)):
                    out.append(0x40 | sum(b << (5 - i) for i, b in enumerate(source[:6])))
                    out.append(0x40 | sum(b << (5 - i) for i, b in enumerate(source[6:])))
            data = bytes(normal + mirrored)
            shared = frame_lookup.get(data)
            if shared is None:
                base = len(sprite_tiles)
                sprite_tiles.append(data)
                frame_lookup[data] = (base, 0)
            else:
                base = shared[0]
            palette = 0
        elif port in ('vic20', 'plus4'):
            # VIC-20 and TED have no hardware sprites; four hires characters are the
            # smallest unit that still lets each 8x8 quadrant keep its own
            # foreground colour from the cell colour table.
            tiles, palettes = [], []
            for qx in (0, 8):
                for qy in (0, 8):
                    colors = [row[qx:qx + 8] for row in q[qy:qy + 8]]
                    colors = _limit_colors(colors, None, 1)
                    pal = spr_pal.place({c for row in colors for c in row if c is not None})
                    grid = [[spr_pal.index(pal, c) for c in row] for row in colors]
                    tiles.append(encode_tile(port, grid))
                    palettes.append(pal)
            key = (tuple(tiles), tuple(palettes))
            shared = frame_lookup.get(key)
            if shared is None:
                base = len(sprite_tiles)
                sprite_tiles.extend(tiles)
                frame_lookup[key] = (base, tuple(palettes))
            else:
                base, palettes = shared
            sprite_quarter_pal.extend(palettes)
            palette = 0
        elif port == 'nes':
            from maco_asset_pipeline import pack_gid, unpack_gid
            tiles, palettes, attrs, tile_data = [], [], [], []
            for qx in (0, 8):
                for qy in (0, 8):
                    colors = [row[qx:qx + 8] for row in q[qy:qy + 8]]
                    colors = _limit_nes_colors(colors, None)
                    counts = Counter(color for row in colors for color in row if color is not None)
                    if counts:
                        palette, mapping = nes_sprite_plan[frozenset(counts)]
                        colors = [[None if color is None else mapping[color] for color in row]
                                  for row in colors]
                        grid = [[spr_pal.index(palette, c) for c in row] for row in colors]
                    else:
                        palette = 0
                        grid = [[0] * 8 for _ in range(8)]
                    data = encode_tile(port, grid)
                    # One cell per quadrant: canonical pattern index plus the
                    # hardware flip OAM will apply.
                    cell = pack_gid(*add_pattern(data))
                    index, flip_x, flip_y = unpack_gid(cell)
                    attr = palette
                    if flip_x:
                        attr |= 0x40                       # OAM_FLIP_H
                    if flip_y:
                        attr |= 0x80                       # OAM_FLIP_V
                    tile_data.append(data)
                    tiles.append(index)
                    palettes.append(palette)
                    attrs.append(attr)
            palette = tuple(palettes)
            base = min(tiles)
            sprite_quadrant_tile.extend(tiles)
            sprite_quadrant_pal.extend(attrs)
            nes_frames.append((ident, tile_data, palettes))
        else:
            if port in SHADE_PORTS:
                # Hardware shades plus a per-pixel keep mask; no palette slot.
                palette = 0
                grid = [[None if c is None else SVISION_GRAYS.index(c[0]) for c in row]
                        for row in q]
            elif port in ('atari8', 'atari5200', 'atari7800', 'lynx'):
                colors, palette = _place_nes_palette(
                    spr_pal, q, sky if port in ('atari8', 'atari5200', 'atari7800') else None)
                grid = [[spr_pal.index(palette, c) for c in row] for row in colors]
            elif port == 'apple2':
                # HGR is monochrome here: every opaque sprite pixel is white.
                palette = 0
                grid = [[0 if c is None else 1 for c in row] for row in q]
            elif port == 'zx':
                colors = _limit_colors(q, None, 1)
                palette = spr_pal.place({c for row in colors for c in row if c is not None})
                grid = [[spr_pal.index(palette, c) for c in row] for row in colors]
            elif port in ('cpc', 'bbc', 'atari7800'):
                colors = _limit_colors(q, None, 3)
                palette = spr_pal.place({c for row in colors for c in row if c is not None})
                grid = [[spr_pal.index(palette, c) for c in row] for row in colors]
            else:
                palette = spr_pal.place({c for row in q for c in row if c is not None})
                grid = [[spr_pal.index(palette, c) for c in row] for row in q]
            if port == 'gba':
                tiles = [encode_tile(port, [row[qx:qx + 8] for row in grid[qy:qy + 8]])
                         for qy in (0, 8) for qx in (0, 8)]
            elif port == 'pce':
                tiles = [encode_pce_sprite(grid)]
            elif port == 'x16':
                # VERA 16x16 4bpp sprite: 16 lines of 8 bytes, left pixel in the
                # high nibble (one 128-byte frame; flips are done by VERA).
                tiles = [bytes(((grid[y][x] & 15) << 4) | (grid[y][x + 1] & 15)
                               for y in range(16) for x in range(0, 16, 2))]
            else:
                variants = [grid]
                if port in ('sms', 'gg', 'pockstat'):
                    variants.append([list(reversed(row)) for row in grid])
                tiles = [encode_tile(port, [row[qx:qx + 8] for row in g[qy:qy + 8]],
                                     sprite=(port in SHADE_PORTS))
                         for g in variants for qx in (0, 8) for qy in (0, 8)]
            key = (port, palette, tuple(tiles))
            shared = frame_lookup.get(key)
            if shared is None:
                base = len(sprite_tiles)
                sprite_tiles.extend(tiles)
                frame_lookup[key] = (base, palette)
            else:
                base, palette = shared
        sprite_info.append((ident, base, palette))

    use_quadrant_tiles = False
    if port == 'nes':
        saved_patterns = 4 * len(nes_frames) - len(sprite_tiles)
        use_quadrant_tiles = saved_patterns >= 8
        if not use_quadrant_tiles:
            # The per-quadrant index table costs more NES code than a handful
            # of shared patterns save. Fall back to contiguous 4-tile frames,
            # still sharing complete identical frames.
            sprite_tiles.clear()
            sprite_quadrant_tile.clear()
            sprite_quadrant_pal.clear()
            frame_map, rebuilt = {}, []
            for ident, tile_data, palettes in nes_frames:
                key = (tuple(tile_data), tuple(palettes))
                shared = frame_map.get(key)
                if shared is None:
                    base = len(sprite_tiles)
                    sprite_tiles.extend(tile_data)
                    frame_map[key] = (base, tuple(palettes))
                else:
                    base, palettes = shared
                sprite_quadrant_pal.extend(palettes)
                rebuilt.append((ident, base, tuple(palettes)))
            sprite_info = rebuilt

    # Palettes in native colour format.
    def native_palette(entries, zero):
        colors = [quantize(zero, port)[0] if zero else 0] + [quantize(c, port)[0] for c in entries]
        return colors + [0] * ((4 if per_tile and port != 'x16' else 16) - len(colors))

    bg_palettes = [native_palette(s, sky) for s in bg_pal.sets]
    if port == 'nes':
        # The NES background palette is always four 4-colour sets; pad unused
        # slots so MACO_BG_FADE_STRIDE stays 16 for both profiles.
        while len(bg_palettes) < 4:
            bg_palettes.append(native_palette([], sky))
    spr_palettes = [native_palette(s, None) for s in spr_pal.sets] or [[0] * (4 if per_tile else 16)]
    if port == 'gb' and len(spr_palettes) < 2:
        spr_palettes.append([0] * 4)
    # Metatile quarters and shared map payloads are computed before emitting
    # so the same byte streams can be either written raw or packed as LZ blocks.
    meta_tile = [0, 0, 0, 0]
    meta_pal = [font_palette] * 4
    for quarters in metatiles:
        meta_tile += [t for t, _ in quarters]
        meta_pal += [p for _, p in quarters]
    meta_solid_values = [0] + meta_solid

    # X16 uploads the whole map into a VERA tile layer from the metatile tables.
    no_columns = port in ('vic20', 'apple2', 'bbc', 'atari8', 'c64', 'x16') or (port == 'zx' and map_overlay)
    unique_maps, map_image_ids = [], []
    map_columns, map_attrs = {}, {}
    if level_data is None:
        for n in range(max(1, len(map_cells))):
            cells = map_cells[n] if n < len(map_cells) else (map_cells[0] if map_cells else [0] * 600)
            image_id = next((i for i, existing in enumerate(unique_maps) if existing == cells), None)
            if image_id is None:
                image_id = len(unique_maps)
                unique_maps.append(cells)
                if port != 'nes' and not no_columns:
                    tiles, attrs = [], []
                    mw = len(cells) // 15 if cells else 40
                    for wc in range(mw * 2):
                        for wr in range(first_row, 30):
                            meta = cells[(wr >> 1) * mw + (wc >> 1)]
                            q = meta * 4 + (wr & 1) * 2 + (wc & 1)
                            tiles.append(meta_tile[q])
                            attrs.append(meta_pal[q])
                    map_columns[image_id] = tiles
                    if per_tile:
                        map_attrs[image_id] = attrs
            map_image_ids.append(image_id)

    compress_ports = port in ('nes', 'gbc', 'sms', 'gg', 'c64',
                              'zx', 'cpc')
    pce_banked = port == 'pce' and bank_output is not None
    compress_bg = compress_ports and level_data is None
    compress_sprites = compress_ports
    if port in ('sms', 'gg') and len(sprite_tiles) > 255:
        # GBDK's set_sprite_4bpp_data() takes an 8-bit start; one raw call is
        # the only safe way to upload more than 255 sprite patterns.
        compress_sprites = False
    if port == 'nes':
        # NROM is the tight profile. The shared decoder costs roughly 1 KiB of
        # 6502 code, so only spend it when the two graphics blocks save more
        # than that. Banked NES profiles have plenty of PRG; leave them raw.
        compress_sprites = level_data is None
        if level_data is None:
            bg_raw = b''.join(bg_tiles)
            sprite_raw = b''.join(sprite_tiles)
            bg_blob, bg_chunks = compress_chunks(bg_raw, 128)
            sprite_blob, sprite_chunks = compress_chunks(sprite_raw, 128)
            savings = (len(bg_raw) + len(sprite_raw) -
                       (len(bg_blob) + len(sprite_blob) + 6 * (len(bg_chunks) + len(sprite_chunks)) + 12))
            if savings < 1536:
                compress_bg = compress_sprites = False
    compress_maps = compress_ports and port != 'nes' and level_data is None
    if len(map_image_ids) > 3:
        # Multi-level builds read maps straight from ROM (compact maps /
        # banked GB maps); unpacking every level into its own 600-byte RAM
        # buffer would not fit, and the per-level columns are not emitted.
        compress_maps = False
    compress_cols = compress_maps
    compress_attrs = compress_maps and per_tile
    map_lz, col_lz, attr_lz = {}, {}, {}
    if compress_maps:
        def packed_payloads(payloads):
            packed, total = {}, 6
            for key, values in payloads.items():
                raw = bytes(values)
                blob, chunks = compress_chunks(raw, 256)
                packed[key] = (blob, chunks)
                total += len(blob) + 6 * len(chunks) + 6
            return packed, total
        map_lz, map_packed = packed_payloads({i: values for i, values in enumerate(unique_maps)})
        if map_packed >= sum(len(values) for values in unique_maps) + 6:
            compress_maps = False
            map_lz = {}
    if compress_cols:
        col_lz, col_packed = ({}, 6)
        for key, values in map_columns.items():
            blob, chunks = compress_chunks(bytes(values), 256)
            col_lz[key] = (blob, chunks)
            col_packed += len(blob) + 6 * len(chunks) + 6
        if col_packed >= sum(len(values) for values in map_columns.values()) + 6:
            compress_cols = False
            col_lz = {}
    if compress_attrs:
        attr_lz, attr_packed = ({}, 6)
        for key, values in map_attrs.items():
            blob, chunks = compress_chunks(bytes(values), 256)
            attr_lz[key] = (blob, chunks)
            attr_packed += len(blob) + 6 * len(chunks) + 6
        if attr_packed >= sum(len(values) for values in map_attrs.values()) + 6:
            compress_attrs = False
            attr_lz = {}
    compress_maps = compress_maps and bool(unique_maps)
    compress_cols = compress_cols and bool(map_columns)
    compress_attrs = compress_attrs and bool(map_attrs)
    use_compression = compress_bg or compress_sprites or compress_maps or compress_cols or compress_attrs

    lines = ['/* Generated by tools/make_native_8bit_assets.py */',
             '#ifndef MACO_STDINT', '#include <stdint.h>', '#endif',
             f'#define MACO_FONT_BASE 1', f'#define MACO_FONT_FIRST {FONT_FIRST}', f'#define MACO_FONT_COUNT {FONT_COUNT}',
             f'#define MACO_SPRITE_COUNT {len(sprite_info)}', f'#define MACO_SPRITE_TILE_BYTES {len(sprite_tiles[0])}',
             f'#define MACO_SPRITE_TILE_COUNT {len(sprite_tiles)}',
             f'#define MACO_BG_PALETTES {len(bg_palettes)}', f'#define MACO_SPR_PALETTES {len(spr_palettes)}',
             f'#define MACO_FONT_PALETTE {font_palette}']
    if level_data is None:
        lines += [f'#define MACO_BG_TILE_COUNT {len(bg_tiles)}',
                  f'#define MACO_BG_TILE_BYTES {len(bg_tiles[0])}',
                  f'#define MACO_META_COUNT {len(metatiles)}']
    else:
        lines += ['#define MACO_BG_TILE_BYTES 16',
                  f'#define MACO_NES_LEVEL_COUNT {len(level_data)}']
    lines.append(f'#ifndef MACO_MAP_COUNT\n#define MACO_MAP_COUNT {len(map_cells)}\n#endif')
    if map_widths:
        if wide_maps:
            lines.append('#define MACO_WIDE_MAPS 1')
        if all(w == map_widths[0] for w in map_widths):
            lines.append(f'#define MACO_MAP_WIDTH {map_widths[0]}')
        lines.append(f'static const uint8_t maco_map_widths[{len(map_widths)}] = {{'
                     + ', '.join(str(w) for w in map_widths) + '};')
    if level_data is None and len(bg_tiles) > (256 if port in ('gbc', 'nes', 'c64', 'vic20', 'plus4', 'oric', 'atari8', 'atari5200', 'lynx',
                                                               'zx', 'cpc', 'apple2', 'bbc', 'atari7800', 'svision', 'arduboy', 'pockstat') else 448):
        if port == 'nes':
            raise NesCodeBankingRequired(
                f'{len(bg_tiles)} background tiles exceed one NROM pattern table')
        raise ValueError(f'native {port}: {len(bg_tiles)} background tiles exceed VRAM')
    if port == 'nes' and len(sprite_tiles) > 256:
        raise ValueError('native nes: sprite patterns exceed the 256-tile sprite pattern table')
    if port == 'c64' and len(sprite_tiles) > 32:
        raise ValueError('native c64: more than 32 24x21 sprite patterns; '
                         'only $D000-$D7FF is available below colour RAM')
    if port == 'plus4' and len(bg_tiles) + 32 > 256:
        # plat_plus4.c composites sprites into 32 RAM characters after the
        # background set; the sprite patterns themselves stay in main RAM.
        raise ValueError(
            f'native plus4: {len(bg_tiles)} background characters + 32 sprite characters '
            f'exceed the 256-character set (free {len(bg_tiles) + 32 - 256})')
    if port == 'vic20' and len(bg_tiles) + len(sprite_tiles) > 256:
        total = len(bg_tiles) + len(sprite_tiles)
        raise ValueError(
            f'native {port}: {len(bg_tiles)} background + {len(sprite_tiles)} sprite = '
            f'{total} characters exceed the 256-character set (free {total - 256})')
    if port == 'wswan' and (len(bg_tiles) > 512 or len(sprite_tiles) > 512):
        raise ValueError(
            f'native wswan: {len(bg_tiles)} background / {len(sprite_tiles)} sprite tiles '
            'exceed their 512-tile banks')
    if port in ('ngpc', 'ngp') and len(bg_tiles) + len(sprite_tiles) > 512:
        total = len(bg_tiles) + len(sprite_tiles)
        raise ValueError(
            f'native ngpc: {len(bg_tiles)} background + {len(sprite_tiles)} sprite = '
            f'{total} tiles exceed the 512-tile Character RAM (free {total - 512})')
    if port in ('gb', 'gbc', 'sms', 'gg') and (len(bg_tiles) + 1) + len(sprite_tiles) > 256:
        total = (len(bg_tiles) + 1) + len(sprite_tiles)
        raise ValueError(
            f'native {port}: {len(bg_tiles)} background + 1 blank + {len(sprite_tiles)} sprite = '
            f'{total} tiles exceed the 256-tile 8-bit pattern index space (free {total - 256})')
    if use_compression:
        # Defined before the header so the shared decoder is only compiled for
        # ports that actually reference it (uncompressed bitmap builds such as
        # BBC/Apple II/VIC-20 cannot afford the extra bytes).
        lines[1:1] = ['#define MACO_LZ_NEEDED 1', '#include "maco_compress.h"', '']
    if level_data is None:
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKGFX")', '#endif']
        if not pce_banked:
            bg_lines, _ = emit_tiles('maco_bg_tiles', bg_tiles, port, compress_bg)
            sprite_lines, _ = emit_tiles('maco_sprite_tiles', sprite_tiles, port, compress_sprites)
            if port != 'oric':              # Oric: plane-major copy below (maco_oric_planes)
                lines += bg_lines
            lines += sprite_lines
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
        if port in ('ngpc', 'ngp', 'gb', 'gbc', 'sms', 'gg'):
            sprite_base = len(bg_tiles)
            if port in ('gb', 'gbc', 'sms', 'gg', 'megaduck', 'duck') and (sprite_base & 1):
                sprite_base += 1  # 8x16 OAM/SAT tiles are fetched in aligned pairs
            lines.append(f'#define MACO_SPRITE_TILE_BASE {sprite_base}')
    else:
        if port in ('gb', 'gbc'):
            sprite_lines, _ = emit_tiles('maco_sprite_tiles', sprite_tiles, port, compress_sprites)
            lines += sprite_lines
            lines += ['#define MACO_GB_LEVEL_TILESETS 1',
                      f'#define MACO_GB_LEVEL_COUNT {len(level_data)}']
            for number, level in enumerate(level_data):
                lines += c_array('uint8_t', f'maco_l{number}_tiles',
                                 b''.join(level['tiles']), '0x{:02x}')
                lines += c_array('uint8_t', f'maco_l{number}_meta_tile', level['meta_tile'])
                lines += c_array('uint8_t', f'maco_l{number}_meta_pal', level['meta_pal'])
                lines += c_array('uint8_t', f'maco_l{number}_meta_solid', level['meta_solid'])
                lines += c_array('uint8_t', f'maco_l{number}_cells', level['cells'], per_line=40)
                if port == 'gbc':
                    level_pals = [native_palette(entries, sky) for entries in level['palettes']]
                    while len(level_pals) < len(bg_palettes):
                        level_pals.append(native_palette([], sky))
                    flat_pal = [c for p in level_pals[:len(bg_palettes)] for c in p]
                    lines += c_array('uint16_t', f'maco_l{number}_bg_fade',
                                     [_fade_color('gbc', c, fade) for fade in range(9) for c in flat_pal],
                                     '0x{:04x}')
            lines.append('static const uint8_t *const maco_level_tiles[] = {'
                         + ', '.join(f'maco_l{n}_tiles' for n in range(len(level_data))) + '};')
            lines.append('static const uint16_t maco_level_tile_count[] = {'
                         + ', '.join(str(lvl['tile_count']) for lvl in level_data) + '};')
            lines.append('static const uint8_t *const maco_level_meta_tile[] = {'
                         + ', '.join(f'maco_l{n}_meta_tile' for n in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_meta_pal[] = {'
                         + ', '.join(f'maco_l{n}_meta_pal' for n in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_meta_solid[] = {'
                         + ', '.join(f'maco_l{n}_meta_solid' for n in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_cells[] = {'
                         + ', '.join(f'maco_l{n}_cells' for n in range(len(level_data))) + '};')
            if port == 'gbc':
                lines.append('static const uint16_t *const maco_level_bg_fade[] = {'
                             + ', '.join(f'maco_l{n}_bg_fade' for n in range(len(level_data))) + '};')
        elif port == 'gba':
            sprite_lines, _ = emit_tiles('maco_sprite_tiles', sprite_tiles, port, compress_sprites)
            lines += sprite_lines
            lines += ['#define MACO_GBA_LEVEL_TILESETS 1',
                      f'#define MACO_GBA_LEVEL_COUNT {len(level_data)}']
            for number, level in enumerate(level_data):
                lines += c_array('uint8_t', f'maco_l{number}_tiles',
                                 b''.join(level['tiles']), '0x{:02x}')
                lines += c_array('uint16_t', f'maco_l{number}_meta_tile', level['meta_tile'], '0x{:04x}')
                lines += c_array('uint8_t', f'maco_l{number}_meta_solid', level['meta_solid'])
                lines += c_array('uint8_t', f'maco_l{number}_cells', level['cells'], per_line=40)
                level_pals = [native_palette(entries, sky) for entries in level['palettes']]
                while len(level_pals) < len(bg_palettes):
                    level_pals.append(native_palette([], sky))
                flat_pal = [c for p in level_pals[:len(bg_palettes)] for c in p]
                lines += c_array('uint16_t', f'maco_l{number}_bg_fade',
                                 [_fade_color('gba', c, fade) for fade in range(9) for c in flat_pal],
                                 '0x{:04x}')
            lines.append('static const uint8_t *const maco_level_tiles[] = {'
                         + ', '.join(f'maco_l{n}_tiles' for n in range(len(level_data))) + '};')
            lines.append('static const uint16_t maco_level_tile_bytes[] = {'
                         + ', '.join(str(lvl.get('tile_bytes', lvl['tile_count'] * 32)) for lvl in level_data) + '};')
            lines.append('static const uint16_t *const maco_level_meta_tile[] = {'
                         + ', '.join(f'maco_l{n}_meta_tile' for n in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_meta_solid[] = {'
                         + ', '.join(f'maco_l{n}_meta_solid' for n in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_cells[] = {'
                         + ', '.join(f'maco_l{n}_cells' for n in range(len(level_data))) + '};')
            lines.append('static const uint16_t *const maco_level_bg_fade[] = {'
                         + ', '.join(f'maco_l{n}_bg_fade' for n in range(len(level_data))) + '};')
        else:
            lines += ['extern const uint8_t maco_nes_level_bank[];',
                      'extern const uint8_t maco_nes_level_count;',
                      'extern const uint8_t maco_nes_sprite_bank;',
                      '#pragma rodata-name(push, "NESSPR")']
            sprite_lines, _ = emit_tiles('maco_sprite_tiles', sprite_tiles, port, compress_sprites)
            lines += sprite_lines
            lines += ['#pragma rodata-name(pop)']
            for number, level in enumerate(level_data):
                lines += [f'#pragma rodata-name(push, "NESLVL_{number}")']
                lines += c_array('uint8_t', f'maco_l{number}_tiles',
                                 b''.join(level['tiles']), '0x{:02x}')
                lines += c_array('uint8_t', f'maco_l{number}_meta_tile', level['meta_tile'])
                lines += c_array('uint8_t', f'maco_l{number}_meta_pal', level['meta_pal'])
                lines += c_array('uint8_t', f'maco_l{number}_meta_solid', level['meta_solid'])
                lines += c_array('uint8_t', f'maco_l{number}_cells', level['cells'], per_line=40)
                level_pals = [native_palette(entries, sky) for entries in level['palettes']]
                while len(level_pals) < 4:
                    level_pals.append(native_palette([], sky))
                flat_pal = [c for p in level_pals for c in p]
                lines += c_array('uint8_t', f'maco_l{number}_bg_fade',
                                 [_fade_color('nes', c, fade) for fade in range(5) for c in flat_pal],
                                 '0x{:02x}')
                lines += ['#pragma rodata-name(pop)']
            indexes = ', '.join(f'maco_l{number}' for number in range(len(level_data)))
            # Per-level pointer tables cost 14 bytes per level.  With many
            # levels they overflow the 16 KiB fixed window, so code-banked
            # builds keep them in the always-mapped GAMEDATA window ($8000).
            lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(push, "GAMEDATA")', '#endif']
            lines.append('static const uint8_t *const maco_level_tiles[] = {'
                         + ', '.join(f'maco_l{number}_tiles' for number in range(len(level_data))) + '};')
            lines.append('static const uint16_t maco_level_tile_count[] = {'
                         + ', '.join(str(level['tile_count']) for level in level_data) + '};')
            lines.append('static const uint8_t *const maco_level_meta_tile[] = {'
                         + ', '.join(f'maco_l{number}_meta_tile' for number in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_meta_pal[] = {'
                         + ', '.join(f'maco_l{number}_meta_pal' for number in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_meta_solid[] = {'
                         + ', '.join(f'maco_l{number}_meta_solid' for number in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_cells[] = {'
                         + ', '.join(f'maco_l{number}_cells' for number in range(len(level_data))) + '};')
            lines.append('static const uint8_t *const maco_level_bg_fade[] = {'
                         + ', '.join(f'maco_l{number}_bg_fade' for number in range(len(level_data))) + '};')
            lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(pop)', '#endif']
    ctype = 'uint8_t' if port in ('sms', 'c64', 'vic20', 'plus4', 'atari8', 'atari5200',
                                  'zx', 'cpc', 'apple2', 'bbc', 'atari7800', 'oric') else 'uint16_t'
    # Oric: per-scanline ink/paper attributes come from the Oric block below.
    no_runtime_palette = port in ('apple2', 'cpc', 'bbc', 'atari7800', 'oric')
    if port == 'bbc':
        lines += c_array('uint8_t', 'maco_font_tile', font_tile_map)
    if port not in ('nes', 'plus4', 'x16', 'pce') and not no_runtime_palette:
        # plus4, x16 and pce read only the pre-faded tables below.
        lines += c_array(ctype, 'maco_bg_palette', [c for p in bg_palettes for c in p], '0x{:04x}')
        lines += c_array(ctype, 'maco_spr_palette', [c for p in spr_palettes for c in p], '0x{:04x}')
    # Pre-faded palettes (levels 0..8) avoid multiplications at run time.
    if not no_runtime_palette:
        if port == 'nes' and level_data is None:
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKGFX")', '#endif']
        for name, palettes in (('bg', bg_palettes), ('spr', spr_palettes)):
            flat = [c for p in palettes for c in p]
            levels = range(5) if port == 'nes' else range(9)
            # NES colours are single bytes; uint8_t halves the table size.
            lines += c_array('uint8_t' if port == 'nes' else ctype, f'maco_{name}_fade',
                             [_fade_color(port, c, level) for level in levels for c in flat],
                             '0x{:04x}')
            lines.append(f'#define MACO_{name.upper()}_FADE_STRIDE {len(flat)}')
        if port == 'nes' and level_data is None:
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
    sky_native = quantize(sky, port)[0]
    lines.append(f'#define MACO_SKY_COLOR 0x{sky_native:04x}')
    top = max(i for i, _, _ in sprite_info)
    slot = [0xFF] * (top + 1)
    for n, (ident, _, _) in enumerate(sprite_info):
        slot[ident] = n
    if port == 'nes':
        lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(push, "GAMEDATA")', '#endif']
    lines += c_array('uint8_t', 'maco_sprite_slot', slot)
    # Genesis sprite tiles start after a 256-tile background bank, so frame
    # offsets routinely exceed 255; a uint8_t table truncated them and drew
    # wrong sprites (the broken selection box). Keep 8-bit targets narrow.
    lines += c_array('uint16_t' if port in ('ngpc', 'ngp', 'genesis') else 'uint8_t',
                     'maco_sprite_base', [b for _, b, _ in sprite_info])
    if port == 'nes':
        lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(pop)', '#endif']
    if port == 'c64':
        lines += c_array('uint8_t', 'maco_sprite_flip_base', c64_flip_base)
    if port in ('vic20', 'plus4'):
        lines.append('#define MACO_SPRITE_QUARTER_PALETTES 1')
        lines += c_array('uint8_t', 'maco_sprite_qpal', sprite_quarter_pal)
    if port == 'nes':
        if use_quadrant_tiles:
            lines.append('#define MACO_SPRITE_QUADRANT_TILES 1')
            # Code-banked NES builds keep these 4-bytes-per-sprite tables in the
        # always-mapped GAMEDATA window to leave the fixed bank to code.
        lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(push, "GAMEDATA")', '#endif']
        lines += c_array('uint8_t', 'maco_sprite_quadrant_tile', sprite_quadrant_tile)
        lines += c_array('uint8_t', 'maco_sprite_quadrant_pal', sprite_quadrant_pal)
        lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(pop)', '#endif']
    elif port not in ('apple2', 'cpc', 'bbc', 'atari7800', 'plus4', 'oric'):
        lines += c_array('uint8_t', 'maco_sprite_pal', [p for _, _, p in sprite_info])
    lines.append(f'#define MACO_SPRITE_ID_MAX {top}')
    if level_data is None:
        # Metatile quarters: TL, TR, BL, BR tile numbers and palettes; index 0 = sky.
        # The precomputed-column ports do not need these at run time.
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKMAP")', '#endif']
        # Compact multi-map builds (every port except NES/NGPC/PCE-banked/GB
        # family) draw from maco_level_maps + metatile quarters instead of
        # precomputed columns, so the quarter tables are always needed there.
        compact_meta = port not in ('nes', 'ngpc', 'gb', 'gbc', 'megaduck', 'sms', 'gg') and not pce_banked
        if port == 'zx' and (map_overlay or compact_meta):
            # Pack tile and palette per metatile quadrant so the ZX runtime
            # needs one lookup (and avoids SDCC CSE merging two array loads).
            lines += c_array('uint16_t', 'maco_meta_tile_pal',
                             [tile | (pal << 8) for tile, pal in zip(meta_tile, meta_pal)],
                             '0x{:04x}')
        elif compact_meta and port in ('cpc', 'atari7800', 'plus4', 'oric'):
            lines += c_array('uint8_t' if max(meta_tile, default=0) < 256 else 'uint16_t',
                             'maco_meta_tile', meta_tile)
        else:
            # plus4, oric and banked PCE draw only from the precomputed columns
            # (maco_col_*/maco_colattr_*); PCE never uses metatile palettes.
            if port not in ('cpc', 'atari7800', 'plus4', 'oric') and not (port == 'zx' and not map_overlay) and not pce_banked:
                lines += c_array('uint8_t' if port in ('gbc', 'c64', 'vic20', 'atari8', 'atari5200', 'bbc', 'zx') else 'uint16_t',
                                 'maco_meta_tile', meta_tile)
            if port not in ('cpc', 'apple2', 'bbc', 'atari7800', 'vic20', 'plus4', 'oric', 'pce') and not (port == 'zx' and not map_overlay):
                lines += c_array('uint8_t', 'maco_meta_pal', meta_pal)
        lines += c_array('uint8_t', 'maco_meta_solid', meta_solid_values)
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
        if port == 'nes' and map_cells:
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKMAP")', '#endif']
            boot_modes = []
            for n, cells in enumerate(map_cells):
                if n and cells == map_cells[0]:
                    boot_modes.append(('alias', 0))
                    continue
                boot = nes_boot_nametables(cells, meta_tile, meta_pal)
                # The boot nametable is uploaded during a level change while the
                # PPU is off; a C LZ pass there would leave the screen blank for
                # too many frames on a 1.79 MHz NES. Keep this table raw and
                # compress only tiles/sprites, which are expanded once at boot.
                lines += [f'#define MACO_NES_BOOT_MAP_{n}_COMPRESSED 0']
                lines += c_array('uint8_t', f'maco_nes_boot_map_{n}', boot, '0x{:02x}')
                boot_modes.append(('unique', n, False))
            if len(map_cells) == 1:
                boot_modes.append(('alias', 0))
            while len(boot_modes) < 2:
                boot_modes.append(('alias', 0))
            for n, mode in enumerate(boot_modes):
                if mode[0] != 'alias':
                    continue
                source = mode[1]
                compressed = boot_modes[source][2]
                if compressed:
                    lines += [f'#define MACO_NES_BOOT_MAP_{n}_COMPRESSED 1',
                              f'#define maco_nes_boot_map_{n}_lz maco_nes_boot_map_{source}_lz',
                              f'#define maco_nes_boot_map_{n}_chunks maco_nes_boot_map_{source}_chunks',
                              f'#define MACO_NES_BOOT_MAP_{n}_CHUNKS MACO_NES_BOOT_MAP_{source}_CHUNKS']
                else:
                    lines += [f'#define MACO_NES_BOOT_MAP_{n}_COMPRESSED 0',
                              f'#define maco_nes_boot_map_{n} maco_nes_boot_map_{source}']
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
        map_count = len(map_cells)
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKMAP")', '#endif']
        for image_id, cells in enumerate(unique_maps):
            if pce_banked:
                continue
            if port != 'nes' and compress_maps and image_id in map_lz:
                blob, chunks = map_lz[image_id]
                lines += rom_chunks(f'maco_map_{image_id}', blob, chunks)
                lines += [f'static uint8_t maco_map_{image_id}[{len(cells)}];']
            elif port == 'bbc':
                packed = [cells[i] | ((cells[i + 1] if i + 1 < len(cells) else 0) << 4)
                          for i in range(0, len(cells), 2)]
                lines += c_array('uint8_t', f'maco_map_{image_id}', packed, per_line=40)
            else:
                lines += c_array('uint8_t', f'maco_map_{image_id}', cells, per_line=40)
        if port == 'nes':
            lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
            # Fixed-window solid bitmap for code-banked MMC3 builds: 40x15
            # cells packed as 5 bytes per row (75 bytes per map). Keeping this
            # in the fixed RODATA window lets plat_solid answer collision
            # queries without switching the banked map window every probe.
            if level_data is None and map_cells and 1 <= len(unique_maps) <= 2:
                lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(push, "GAMEDATA")', '#endif']
                lines.append('#define MACO_NES_SOLID_BITS 1')
                for image_id, cells in enumerate(unique_maps):
                    mw = len(cells) // 15 if cells else 40
                    rows = 15
                    bits = [0] * (rows * 8)
                    for index, cell in enumerate(cells):
                        if meta_solid_values[cell]:
                            row, col = divmod(index, mw)
                            bits[row * 8 + (col >> 3)] |= 1 << (col & 7)
                    lines += c_array('uint8_t', f'maco_solid_bits_{image_id}', bits, per_line=16)
                if len(unique_maps) == 1:
                    lines.append('#define maco_solid_bits_1 maco_solid_bits_0')
                lines += ['#ifdef MACO_NES_CODE_BANKING', '#pragma rodata-name(pop)', '#endif']
        gb_compact = port in ('gb', 'gbc', 'megaduck', 'sms', 'gg')
        compact_maps = (port not in ('nes', 'ngpc') and not pce_banked and not gb_compact)
        if gb_compact:
            lines.append('#define MACO_GB_COMPACT_MAPS 1')
            lines.append(f'// MACO_GB_MAP_LIST: {",".join(str(i) for i in map_image_ids)}')
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            unpack_lines = []
            for image_id in range(len(unique_maps)):
                if compress_maps and image_id in map_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_map_{image_id}_lz, maco_map_{image_id}_chunks, '
                        f'MACO_MAP_{image_id}_CHUNKS, maco_map_{image_id});')
            if unpack_lines:
                lines += ['static void maco_unpack_rom(void) {', *unpack_lines, '}']
            else:
                lines.append('#define maco_unpack_rom()')
        if compact_maps:
            lines.append('#define MACO_COMPACT_MAPS 1')
            ids = map_image_ids or [0]
            ptr_qual = 'static const uint8_t __far *const' if port == 'wswan' else (
                       'static const __flash uint8_t *const __flash' if port == 'arduboy' else
                       'static const uint8_t *const')
            lines.append(f'{ptr_qual} maco_level_maps[{len(ids)}] = {{'
                         + ', '.join(f'maco_map_{mid}' for mid in ids) + '};')
            # GBA/Genesis platform layers index the same table as maco_maps.
            lines.append('#ifndef maco_maps')
            lines.append('#define maco_maps maco_level_maps')
            lines.append('#endif')
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            unpack_lines = []
            for image_id in range(len(unique_maps)):
                if compress_maps and image_id in map_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_map_{image_id}_lz, maco_map_{image_id}_chunks, '
                        f'MACO_MAP_{image_id}_CHUNKS, maco_map_{image_id});')
            if unpack_lines:
                lines += ['static void maco_unpack_rom(void) {', *unpack_lines, '}']
            else:
                lines.append('#define maco_unpack_rom()')
        if port == 'ngpc':
            def _emit_ngpc_switch(fname, ret_type, prefix):
                lines.append(f'static {ret_type} {fname}(uint8_t level) {{')
                lines.append('    switch (level) {')
                for idx, img_id in enumerate(map_image_ids):
                    lines.append(f'        case {idx}: return {prefix}{img_id};')
                lines.append(f'        default: return {prefix}{map_image_ids[0]};')
                lines.append('    }')
                lines.append('}')
            _emit_ngpc_switch('maco_ngpc_map', 'const uint8_t *', 'maco_map_')
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            lines.append('#define maco_unpack_rom()')
        if port not in ('nes', 'ngpc') and not pce_banked and not no_columns and not gb_compact and not compact_maps:
            for image_id in range(len(unique_maps)):
                values = map_columns[image_id]
                if compress_cols and image_id in col_lz:
                    blob, chunks = col_lz[image_id]
                    lines += rom_chunks(f'maco_col_{image_id}', blob, chunks)
                    lines += [f'static uint8_t maco_col_{image_id}[{len(values)}];']
                else:
                    lines += c_array('uint16_t' if port in ('ngpc', 'ngp') else 'uint8_t',
                                     f'maco_col_{image_id}', values, per_line=30 - first_row)
                if per_tile:
                    attrs = map_attrs[image_id]
                    if compress_attrs and image_id in attr_lz:
                        blob, chunks = attr_lz[image_id]
                        lines += rom_chunks(f'maco_colattr_{image_id}', blob, chunks)
                        lines += [f'static uint8_t maco_colattr_{image_id}[{len(attrs)}];']
                    else:
                        lines += c_array('uint8_t', f'maco_colattr_{image_id}', attrs, per_line=30 - first_row)
            def alias_map_image(dst, src):
                if dst == src:
                    # The image already has its own tables; a self-alias
                    # (#define MACO_COL_1_CHUNKS MACO_COL_1_CHUNKS) would
                    # redefine the macro and z88dk's zcpp rejects that.
                    return
                lines.append(f'#define maco_map_{dst} maco_map_{src}')
                if port == 'ngpc' or gb_compact or compact_maps:
                    return
                lines.append(f'#define maco_col_{dst} maco_col_{src}')
                if compress_cols:
                    lines.append(f'#define maco_col_{dst}_lz maco_col_{src}_lz')
                    lines.append(f'#define maco_col_{dst}_chunks maco_col_{src}_chunks')
                    lines.append(f'#define MACO_COL_{dst}_CHUNKS MACO_COL_{src}_CHUNKS')
                    lines.append(f'#define MACO_COL_{dst}_COMPRESSED 1')
                if per_tile:
                    lines.append(f'#define maco_colattr_{dst} maco_colattr_{src}')
                    if compress_attrs:
                        lines.append(f'#define maco_colattr_{dst}_lz maco_colattr_{src}_lz')
                        lines.append(f'#define maco_colattr_{dst}_chunks maco_colattr_{src}_chunks')
                        lines.append(f'#define MACO_COLATTR_{dst}_CHUNKS MACO_COLATTR_{src}_CHUNKS')
                        lines.append(f'#define MACO_COLATTR_{dst}_COMPRESSED 1')
            for dst in (1, 2):
                if dst >= len(map_image_ids):
                    alias_map_image(dst, 0)
                elif map_image_ids[dst] == map_image_ids[0]:
                    alias_map_image(dst, 0)
                elif map_image_ids[dst] == map_image_ids[1]:
                    alias_map_image(dst, 1)
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            unpack_lines = []
            for image_id in range(len(unique_maps)):
                if compress_maps and image_id in map_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_map_{image_id}_lz, maco_map_{image_id}_chunks, '
                        f'MACO_MAP_{image_id}_CHUNKS, maco_map_{image_id});')
                if compress_cols and image_id in col_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_col_{image_id}_lz, maco_col_{image_id}_chunks, '
                        f'MACO_COL_{image_id}_CHUNKS, maco_col_{image_id});')
                if per_tile and compress_attrs and image_id in attr_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_colattr_{image_id}_lz, maco_colattr_{image_id}_chunks, '
                        f'MACO_COLATTR_{image_id}_CHUNKS, maco_colattr_{image_id});')
            if unpack_lines:
                lines += ['static void maco_unpack_rom(void) {', *unpack_lines, '}']
            else:
                lines.append('#define maco_unpack_rom()')
        elif port != 'nes' and no_columns and not compact_maps:
            for dst in (1, 2):
                if dst >= len(map_image_ids) or map_image_ids[dst] == map_image_ids[0]:
                    lines.append(f'#define maco_map_{dst} maco_map_0')
                elif map_image_ids[dst] == map_image_ids[1]:
                    lines.append(f'#define maco_map_{dst} maco_map_1')
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            unpack_lines = []
            for image_id in range(len(unique_maps)):
                if compress_maps and image_id in map_lz:
                    unpack_lines.append(
                        f'    maco_lz_expand(maco_map_{image_id}_lz, maco_map_{image_id}_chunks, '
                        f'MACO_MAP_{image_id}_CHUNKS, maco_map_{image_id});')
            if unpack_lines:
                lines += ['static void maco_unpack_rom(void) {', *unpack_lines, '}']
            else:
                lines.append('#define maco_unpack_rom()')
        if pce_banked:
            lines.append(f'#define MACO_COL_ROWS {30 - first_row}')
            lines.append('#define maco_unpack_rom()')
    else:
        lines.append('#define maco_unpack_rom()')
    if port == 'nes' and level_data is None:
        lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(push, "BANKGFX")', '#endif']
    for kind, prefix in ((ASSET_MUSIC, 'music'), (ASSET_SOUND, 'sfx')):
        ident, notes = audio.get(kind, (0, [(0, 1)]))
        lines.append(f'#define MACO_{prefix.upper()}_ID {ident}')
        lines.append(f'#define MACO_{prefix.upper()}_LEN {len(notes)}')
        lines += c_array('uint16_t', f'maco_{prefix}_period', [n[0] for n in notes])
        lines += c_array('uint8_t', f'maco_{prefix}_frames', [n[1] for n in notes])
    if port == 'nes' and level_data is None:
        lines += ['#ifdef MACO_NES_MMC3', '#pragma rodata-name(pop)', '#endif']
    if pce_banked:
        packer = PceBankPacker()
        bg_desc = packer.add(b''.join(bg_tiles)) or [(0, 0, 0)]
        sprite_desc = packer.add(b''.join(sprite_tiles)) or [(0, 0, 0)]
        map_desc, col_desc = {}, {}
        for image_id, cells in enumerate(unique_maps):
            map_desc[image_id] = packer.add(bytes(cells), contiguous=True)
        for image_id, values in map_columns.items():
            col_desc[image_id] = packer.add(bytes(values), contiguous=True)
        if len(packer.banks) > 123:
            raise ValueError(f'PCE banked assets need {len(packer.banks) + 5} HuCard banks; maximum is 128')
        bank_file = Path(bank_output)
        bank_file.parent.mkdir(parents=True, exist_ok=True)
        bank_file.write_bytes(packer.blob())
        lines += ['#define MACO_PCE_BANKED 1',
                  'typedef struct { uint8_t bank; uint16_t offset, length; } PceBlob;']

        def pce_blob_array(name, descriptors):
            lines.append(f'static const PceBlob {name}[{max(1, len(descriptors))}] = {{')
            for bank, offset, length in descriptors or [(0, 0, 0)]:
                lines.append(f'    {{{bank}, {offset}, {length}}},')
            lines.append('};')

        pce_blob_array('maco_pce_bg_chunks', bg_desc)
        lines.append(f'#define MACO_PCE_BG_CHUNK_COUNT {len(bg_desc)}')
        pce_blob_array('maco_pce_sprite_chunks', sprite_desc)
        lines.append(f'#define MACO_PCE_SPRITE_CHUNK_COUNT {len(sprite_desc)}')
        actual_maps = list(map_image_ids) or [0]
        while len(actual_maps) < 2:
            actual_maps.append(actual_maps[0])
        pce_blob_array('maco_pce_map', [map_desc[image][0] for image in actual_maps])
        pce_blob_array('maco_pce_col', [col_desc[image][0] for image in actual_maps])
        lines.append(f'#define MACO_PCE_MAP_COUNT {len(actual_maps)}')
    if port == 'oric':
        lines += _oric_tables(bg_tiles, unique_maps, map_image_ids, tile_png, sky, cam_y, sprites)
    text = '\n'.join(lines) + '\n'
    if port == 'wswan':
        # The segmented V30 memory model keeps const objects in near .rodata by
        # default. Move the bulk asset arrays to the far ROM segment; the
        # platform layer uses far pointers for the same tables.
        text = re.sub(r'static const (uint8_t|uint16_t) (\w+)\[',
                      r'static const \1 __far \2[', text)
    if port == 'pockstat':
        # Flash/BIOS cannot be read in 8-bit units on the PocketStation (LDRB
        # returns a garbage byte), so the platform layer reads these tables
        # with aligned 16/32-bit loads; keep every table word aligned.
        text = re.sub(r'(static const (?:uint8_t|uint16_t) \w+\[[^\]]*\])( = \{)',
                      r'\1 MACO_ALIGN4\2', text)
        text = text.replace('#define MACO_FONT_BASE 1',
                            '#define MACO_ALIGN4 __attribute__((aligned(4)))\n#define MACO_FONT_BASE 1', 1)
    if port == 'arduboy':
        # ATmega32u4 has 2.5 KB of RAM: keep every asset table in flash
        # (GCC named address space __flash, read with LPM by the compiler).
        text = re.sub(r'static const (uint8_t|uint16_t) (\w+)\[',
                      r'static const __flash \1 \2[', text)
    global LAST_PALETTE_CONVERSIONS
    LAST_PALETTE_CONVERSIONS = (
        list(asset_conversions)
        + list(bg_pal.conversions)
        + (list(spr_pal.conversions) if spr_pal is not bg_pal else [])
    )
    if LAST_PALETTE_CONVERSIONS:
        unique = list(dict.fromkeys(LAST_PALETTE_CONVERSIONS))
        print(f'[{port.upper()}] palette conversions ({len(LAST_PALETTE_CONVERSIONS)} ops, {len(unique)} kinds): '
              + '; '.join(unique[:4]) + (' ...' if len(unique) > 4 else ''))
    return text

def main():
    import argparse
    from native_aot import parse_pcode
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', choices=('gbc', 'sms', 'gg', 'pce', 'ngpc', 'ngp'))
    parser.add_argument('source', type=Path)
    parser.add_argument('pcode', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    program = parse_pcode(args.pcode.read_bytes())
    cam_y = {'gbc': 96, 'sms': 48, 'gg': 96, 'pce': 16, 'ngpc': 88, 'ngp': 88}[args.port]
    args.output.write_text(build(program.assets, args.source, args.port, SKY_DEFAULT, cam_y), encoding='ascii')


if __name__ == '__main__':
    main()

