"""Generate original graphics and audio for the hardware tech examples.

Run from the repository root:

    python examples/tech/make_assets.py

Everything is original and generated locally with the Python standard library:
16x16 24-bit BMP sprites (three opaque colours + magenta transparency, valid on
every 8-bit sprite path), 320x240 24-bit BMP backdrops for the targets whose
``MACONDO_HAS_BACKGROUND`` capability includes a bitmap layer, and tone scores
(``.m8t``) with 16 kHz mono PCM companions (``.wav``) for the sound demos.
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGENTA = (255, 0, 255)


# ---------------------------------------------------------------------------
# BMP / sprite helpers
# ---------------------------------------------------------------------------

def write_bmp(path: Path, pixels, transparent=None):
    """Write a 24-bit uncompressed BMP from rows of (r, g, b) tuples.

    ``None`` pixels map to ``transparent`` when supplied (sprites use magenta);
    backgrounds pass no transparency and must never contain pure magenta.
    """
    height, width = len(pixels), len(pixels[0])
    stride = (width * 3 + 3) & ~3
    body = bytearray()
    for row in reversed(pixels):
        assert len(row) == width, (path, len(row), width)
        for pixel in row:
            if pixel is None:
                if transparent is None:
                    raise ValueError(f'{path}: None pixel in an opaque image')
                pixel = transparent
            r, g, b = pixel
            body.extend((b, g, r))
        body.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(body), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0,
                          len(body), 2835, 2835, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + body)


def sprite_pixels(art, colors):
    """Turn 16x16 ASCII art into an RGB pixel grid (spaces are transparent)."""
    assert len(art) == 16, f'sprite must have 16 rows, got {len(art)}'
    for y, row in enumerate(art):
        assert len(row) == 16, f'sprite row {y} has {len(row)} columns: {row!r}'
    used = {ch for row in art for ch in row if ch not in ' .'}
    assert len(used) <= 3, f'sprite uses {len(used)} opaque colours: {sorted(used)}'
    assert all(ch in colors for ch in used), f'missing colour(s) {used - set(colors)}'
    return [[None if ch in ' .' else colors[ch] for ch in row] for row in art]


def write_sprite(path: Path, art, colors):
    write_bmp(path, sprite_pixels(art, colors), transparent=MAGENTA)


# ---------------------------------------------------------------------------
# 16x16 sprites (at most three opaque colours each)
# ---------------------------------------------------------------------------

ORBITER_ART = [
    "................",
    ".......W........",
    "......WWW.......",
    "......WCW.......",
    ".....WWCWW......",
    ".....WCCCCW.....",
    "....WWCCCCW.....",
    "....WCCCOOW.....",
    "...WWCCCOOWW....",
    "...WCCCCCCCCW...",
    "..WWCCCCOOCCWW..",
    "..WCCCCCOOCCCCW.",
    ".WWCCCCCCCCCCWW.",
    ".WWCCWWWWWWCCWW.",
    "..WW........WW..",
    "................",
]
ORBITER_COLORS = {'W': (244, 248, 255), 'C': (72, 216, 240), 'O': (248, 144, 48)}

SPINNER_ART = [
    ".......YY.......",
    ".......YY.......",
    "......YYYY......",
    "......YOOY......",
    ".....YYOOYY.....",
    "..YYYYOOOOYYYY..",
    "..YOOOOOOOOOOY..",
    "YYYOOOWWWWOOOYYY",
    "YYYOOOWWWWOOOYYY",
    "..YOOOOOOOOOOY..",
    "..YYYYOOOOYYYY..",
    ".....YYOOYY.....",
    "......YOOY......",
    "......YYYY......",
    ".......YY.......",
    ".......YY.......",
]
SPINNER_COLORS = {'Y': (255, 224, 72), 'O': (255, 128, 32), 'W': (255, 255, 255)}

ORB_ART = [
    "................",
    ".......C........",
    "......CBC.......",
    ".....CBBBC......",
    "....CBBWBBC.....",
    "....CBBWBBC.....",
    "...CBBWWWBBC....",
    "...CBBWWWBBC....",
    "...CBBWWWBBC....",
    "....CBBBBBC.....",
    "....CBBBBBC.....",
    ".....CBBBC......",
    "......CBC.......",
    ".......C........",
    "................",
    "................",
]
ORB_COLORS = {'C': (96, 224, 240), 'B': (56, 112, 216), 'W': (244, 248, 255)}

GEM_ART = [
    "................",
    ".......WW.......",
    "......WRRW......",
    ".....WRRRRW.....",
    "....WRRRRRRW....",
    "...WRRRRRRRRW...",
    "..WRRRRRRRRRRW..",
    ".WRRRRRRRRRRRRW.",
    ".WWRRRRRrrrrRRW.",
    "..WRRRRrrrrrrW..",
    "...WRRrrrrrrW...",
    "....WRrrrrRW....",
    ".....WRrrRW.....",
    "......WRRW......",
    ".......WW.......",
    "................",
]
GEM_COLORS = {'W': (255, 240, 240), 'R': (232, 64, 96), 'r': (148, 32, 72)}

FLAME_ART = [
    "................",
    ".......Y........",
    "......YY........",
    "......YYY.......",
    ".....YYYYY......",
    "....YYYWYYY.....",
    "...YYYWWWYYY....",
    "...YYWWWWWYY....",
    "..YYWWWWWWWYY...",
    "..YYWWWWWWWYY...",
    "..YYWWWWWWRRR...",
    "...YYWWWWRRRR...",
    "...YYWWRRRRRR...",
    "....YYRRRRRR....",
    ".....RRRRRR.....",
    "......RRRR......",
]
FLAME_COLORS = {'Y': (255, 228, 96), 'W': (255, 250, 208), 'R': (248, 96, 48)}

BUBBLE_ART = [
    "................",
    "......CCCC......",
    ".....CWWCCC.....",
    "....CWWCCCCC....",
    "...CWWCCCCCCC...",
    "...CWCCCCCCBC...",
    "..CCCCCCCCCBBC..",
    "..CCCCCCCCCBBC..",
    "..CCCCCCCCCBBC..",
    "..CCCCCCCCCBBC..",
    "...CCCCCCCBBBC..",
    "...CCCCCCBBBB...",
    "....CCCCBBBB....",
    ".....CCBBBB.....",
    "......CCCC......",
    "................",
]
BUBBLE_COLORS = {'C': (96, 224, 240), 'W': (244, 250, 255), 'B': (48, 112, 216)}

CRYSTAL_ART = [
    "................",
    ".......W........",
    "......WWV.......",
    ".....WWVVV......",
    "....WWVVVVV.....",
    "...WWVVVVVVV....",
    "..WWVVVVVVVVV...",
    ".WWVVVVVVVVVVV..",
    ".WWVVVVVVVVVvv..",
    "..WVVVVVVVVvv...",
    "...WVVVVVVvv....",
    "....WVVVVvv.....",
    ".....WVVvv......",
    "......WVv.......",
    ".......W........",
    "................",
]
CRYSTAL_COLORS = {'W': (244, 240, 255), 'V': (168, 104, 232), 'v': (92, 56, 152)}

SHIP_ART = [
    "................",
    ".......WW.......",
    "......WCCW......",
    "......WCCW......",
    ".....WWCCWW.....",
    ".....WCCCCW.....",
    "....WCCCCCCW....",
    "....WCCCCCCW....",
    "...WWCCCCCCWW...",
    "..WWCCCCCCCCWW..",
    "..WCCCCCCCCCCW..",
    ".WWCWCCCCCCWCWW.",
    ".WWRWWCCCCWWRWW.",
    "..RRW.WCCW.WRR..",
    "..RR...WW...RR..",
    "................",
]
SHIP_COLORS = {'W': (244, 248, 255), 'C': (72, 208, 240), 'R': (248, 88, 72)}

DRONE_ART = [
    "................",
    "......CCCC......",
    "....CCWCCC......",
    "...CWWCCCCC.....",
    "..CWWCCCCCCC....",
    "..CWCCCCCBBC....",
    ".CCCCCCCCBBBC...",
    ".CCCCCCCBBBBC...",
    ".CCCCCCCBBBBC...",
    "..CCCCBBBBBBC...",
    "..CCCBBBBBBCC...",
    "...CBBBBBBBC....",
    "....CBBBBCC.....",
    "......CCCC......",
    "................",
    "................",
]
DRONE_COLORS = {'C': (88, 224, 240), 'W': (244, 250, 255), 'B': (52, 112, 216)}

STAR_ART = [
    "................",
    ".......YY.......",
    ".......YY.......",
    "......YOOY......",
    "......YOOY......",
    ".....YYOOYY.....",
    "....YYYOOYYY....",
    "YYYYYYOWWOYYYYYY",
    "YYYYYYOWWOYYYYYY",
    "....YYYOOYYY....",
    ".....YYOOYY.....",
    "......YOOY......",
    "......YOOY......",
    ".......YY.......",
    ".......YY.......",
    "................",
]
STAR_COLORS = {'Y': (255, 224, 88), 'O': (255, 144, 48), 'W': (255, 252, 232)}

SPEAKER_ART = [
    "................",
    ".....KK.........",
    "....KKK...C.....",
    "...KKKK....C....",
    "..KKKKK..C..C...",
    ".KKWWKK...C.C...",
    ".KKWWKK....C....",
    ".KKWWKK....C....",
    ".KKWWKK....C....",
    ".KKWWKK...C.C...",
    "..KKKKK..C..C...",
    "...KKKK....C....",
    "....KKK...C.....",
    ".....KK.........",
    "................",
    "................",
]
SPEAKER_COLORS = {'K': (40, 44, 72), 'W': (232, 240, 252), 'C': (72, 216, 240)}


# ---------------------------------------------------------------------------
# 320x240 backdrops (used only on targets with MACONDO_HAS_BACKGROUND)
# ---------------------------------------------------------------------------

def mode7_world():
    """Synthwave sunset grid designed to show affine zoom and rotation."""
    W, H = 320, 240
    horizon = 124
    NAVY = (10, 8, 36)
    INDIGO = (24, 14, 72)
    PURPLE = (48, 18, 108)
    VIOLET = (88, 26, 126)
    PINK = (164, 42, 116)
    CORAL = (236, 76, 100)
    ORANGE = (255, 148, 76)
    YELLOW = (255, 224, 120)
    PALE = (255, 250, 216)
    HOTPINK = (255, 72, 180)
    CYAN = (40, 238, 246)
    GROUND = (12, 8, 42)
    GROUND_GLOW = (30, 16, 78)
    GROUND_FAR = (56, 26, 110)
    WHITE = (248, 248, 255)

    bands = [
        (0, NAVY), (22, INDIGO), (46, PURPLE), (68, VIOLET),
        (88, PINK), (103, CORAL), (114, ORANGE), (horizon, GROUND_FAR),
    ]
    grid = [[GROUND] * W for _ in range(H)]
    for y in range(horizon):
        color = NAVY
        for start, band_color in bands:
            if y >= start:
                color = band_color
        grid[y] = [color] * W

    # Stars in the upper sky.
    seed = 0x51A7
    for _ in range(90):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = (seed >> 8) % W
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = (seed >> 8) % 84
        if 82 <= y <= 121 and abs(x - 160) < 66:
            continue
        color = PALE if ((seed >> 4) % 5) else WHITE
        grid[y][x] = color
        if ((seed >> 7) % 11) == 0:
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < 84:
                    grid[ny][nx] = color

    # Striped synthwave sun.
    cx, cy, radius = 160, 92, 50
    for y in range(cy - radius, horizon):
        dy = y - cy
        half = int(math.sqrt(max(0, radius * radius - dy * dy)))
        if y < cy - 16:
            color = YELLOW
        elif y < cy + 4:
            color = ORANGE
        elif y < cy + 22:
            color = CORAL
        elif y < cy + 38:
            color = PINK
        else:
            color = HOTPINK
        if dy > 4 and ((dy - 4) % 9) < 3:
            continue
        for x in range(cx - half, cx + half + 1):
            if 0 <= x < W:
                grid[y][x] = color

    # Distant mountain silhouettes along the horizon.
    def ridge(peaks):
        heights = []
        for x in range(W):
            height = 0
            for px, ph, pw in peaks:
                d = abs(x - px)
                if d < pw:
                    height = max(height, int(ph * (1.0 - d / pw)))
            heights.append(height)
        return heights

    left = ridge([(34, 34, 58), (90, 24, 44), (132, 16, 34)])
    right = ridge([(188, 18, 30), (236, 32, 48), (290, 22, 52)])
    for x in range(W):
        h = max(left[x], right[x])
        for y in range(horizon - h, horizon):
            grid[y][x] = GROUND_GLOW if y > horizon - max(4, h // 3) else PURPLE

    # Horizon glow.
    grid[horizon - 1] = [PALE if (x % 4 == 0) else HOTPINK for x in range(W)]
    grid[horizon] = [CORAL if (x % 8 < 5) else GROUND_FAR for x in range(W)]

    # Perspective ground plane.
    for y in range(horizon + 1, H):
        depth = (y - horizon) / (H - 1 - horizon)
        if depth < 0.10:
            color = GROUND_FAR
        elif depth < 0.22:
            color = GROUND_GLOW
        else:
            color = GROUND
        grid[y] = [color] * W

    # Horizontal perspective grid lines (closer together near the horizon).
    for index, y in enumerate((126, 129, 133, 139, 147, 158, 172, 190, 213, 239)):
        color = CYAN if index % 2 == 0 else HOTPINK
        if y < H:
            grid[y] = [color] * W

    # Radiating grid lines converging on the vanishing point.
    vx, vy = 160, horizon
    for step, bx in enumerate(range(-224, 545, 24)):
        color = CYAN if step % 2 == 0 else HOTPINK
        for y in range(horizon + 1, H):
            x = int(round(vx + (bx - vx) * (y - vy) / (H - 1 - vy)))
            if 0 <= x < W:
                grid[y][x] = color
    return grid


def mode7_world_snes():
    """SNES-sized (256x224) variant built to stay inside the BG2 tile budget.

    Horizontal bands and stepped mountains align to 8-pixel tile rows, the sun
    is a simple pixel disc and the ground grid uses stepped vertical lines, so
    the background converter reuses most 8x8 tiles.
    """
    W, H = 256, 224
    horizon = 112
    NAVY = (10, 8, 36)
    INDIGO = (24, 14, 72)
    PURPLE = (48, 18, 108)
    VIOLET = (88, 26, 126)
    PINK = (164, 42, 116)
    CORAL = (236, 76, 100)
    ORANGE = (255, 148, 76)
    YELLOW = (255, 224, 120)
    PALE = (255, 250, 216)
    HOTPINK = (255, 72, 180)
    CYAN = (40, 238, 246)
    GROUND = (12, 8, 42)
    GROUND_GLOW = (30, 16, 78)
    GROUND_FAR = (56, 26, 110)
    WHITE = (248, 248, 255)

    bands = [
        (0, NAVY), (24, INDIGO), (48, PURPLE), (72, VIOLET),
        (88, PINK), (104, CORAL), (horizon, GROUND_FAR),
    ]
    grid = [[GROUND] * W for _ in range(H)]
    for y in range(horizon):
        color = NAVY
        for start, band_color in bands:
            if y >= start:
                color = band_color
        grid[y] = [color] * W

    seed = 0x51A7
    for _ in range(18):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = (seed >> 8) % W
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = (seed >> 9) % 88
        if abs(x - 128) < 50 and y > 32:
            continue
        grid[y][x] = PALE if ((seed >> 4) % 3) else WHITE

    # Striped pixel sun centered on a tile-friendly position.
    cx, cy, radius = 128, 78, 40
    for y in range(cy - radius, horizon):
        dy = y - cy
        half = int(math.sqrt(max(0, radius * radius - dy * dy)))
        if y < cy - 16:
            color = YELLOW
        elif y < cy:
            color = ORANGE
        elif y < cy + 16:
            color = CORAL
        else:
            color = PINK
        if dy > 4 and ((dy - 4) % 9) < 3:
            continue
        for x in range(cx - half, cx + half + 1):
            if 0 <= x < W:
                grid[y][x] = color

    # Stepped mountain silhouettes aligned to the 8-pixel tile grid.
    def step_mountain(base_col, peak_row, base_row, top_width=8):
        rows = base_row - peak_row
        for step in range(rows):
            half = top_width // 2 + step * 4
            x0 = (base_col - half) // 8 * 8
            x1 = ((base_col + half + 7) // 8) * 8
            y = (peak_row + step) * 8
            for yy in range(y, min(y + 8, horizon)):
                for x in range(max(0, x0), min(W, x1)):
                    grid[yy][x] = PURPLE if step < 2 else GROUND_GLOW

    step_mountain(40, 9, 14)
    step_mountain(88, 11, 14, top_width=16)
    step_mountain(216, 10, 14)
    step_mountain(176, 12, 14, top_width=16)
    grid[horizon - 1] = [HOTPINK if (x // 8) % 2 else PALE for x in range(W)]
    grid[horizon] = [CORAL if (x // 16) % 2 else GROUND_FAR for x in range(W)]

    # Tile-height ground bands.
    for y in range(horizon + 1, H):
        depth = (y - horizon) / (H - 1 - horizon)
        if depth < 0.12:
            color = GROUND_FAR
        elif depth < 0.26:
            color = GROUND_GLOW
        else:
            color = GROUND
        grid[y] = [color] * W

    # Stepped perspective grid: vertical lines are constant inside each 8px band
    # and their spacing widens towards the bottom, keeping tile reuse high.
    for band in range(0, (H - horizon) // 8):
        y0 = horizon + 1 + band * 8
        y1 = min(H - 1, y0 + 7)
        if y0 >= H:
            break
        band_color = CYAN if band % 2 == 0 else HOTPINK
        # Top edge of each band is a horizontal grid line.
        for x in range(W):
            grid[y0][x] = band_color
        y_mid = (y0 + y1) / 2.0
        spacing = 34
        for step in range(-10, 11):
            bx = 128 + step * spacing
            x = int(round(128 + (bx - 128) * (y_mid - horizon) / (H - 1 - horizon)))
            if 0 <= x < W:
                line_color = CYAN if step % 2 == 0 else HOTPINK
                for y in range(y0 + 1, y1 + 1):
                    grid[y][x] = line_color
    return grid


TILE = 8


def _tile(pattern):
    """Return 8x8 pixels from ASCII art; each char maps through TILE_COLORS."""
    assert len(pattern) == 8
    return [[TILE_COLORS[ch] for ch in row] for row in pattern]


TILE_COLORS = {
    'o': (12, 48, 126), 'm': (22, 84, 176), 'l': (58, 146, 224), 'f': (212, 242, 255),
    's': (244, 214, 140), 'd': (198, 154, 94),
    'g': (34, 130, 74), 'h': (66, 178, 92),
    'a': (44, 46, 68), 'b': (92, 98, 124),
    'w': (246, 248, 252), 'r': (232, 64, 72), 'y': (252, 224, 84),
    'k': (22, 22, 38), 'v': (88, 52, 110), 'u': (132, 84, 156),
}


def _gen_tiles():
    """Small original 8x8 tile set for the Mode 7 tile circuit."""
    T = {}
    T['o'] = _tile(['oooooooo'] * 8)
    T['O'] = _tile([
        'oooooooo', 'oooooooo', 'oooooooo', 'oooommmo', 'oommmmoo',
        'oooooooo', 'oooooooo', 'oooooooo'])
    T['p'] = _tile([
        'oooooooo', 'oooooooo', 'oooloooo', 'oooooooo',
        'oooooooo', 'ommmoooo', 'oooooooo', 'oooooooo'])
    T['q'] = _tile([
        'oooooooo', 'oommoooo', 'oooooooo', 'oooooooo',
        'oooolooo', 'oooooooo', 'oooooooo', 'oooooooo'])
    T['s'] = _tile(['ssssssss'] * 8)
    T['S'] = _tile([
        'ssssssss', 'sssssdss', 'ssssssss', 'ssdsssss',
        'ssssssss', 'sssssdss', 'ssssssss', 'sdssssss'])
    T['d'] = _tile(['dddddddd'] * 8)
    T['g'] = _tile([
        'gggggggg', 'gggggggg', 'ggghgggg', 'gggggggg',
        'gggggggg', 'ggggghgg', 'gggggggg', 'gggggggg'])
    T['h'] = _tile([
        'hhhhhhhh', 'hhghhhhh', 'hhhhhhhh', 'hhhhhghh',
        'hhhhhhhh', 'hhhhhhhh', 'hghhhhhh', 'hhhhhhhh'])
    T['a'] = _tile([
        'aaaaaaaa', 'aaaaaaaa', 'aaabaaaa', 'aaaaaaaa',
        'aaaaaaaa', 'aaaaaaaa', 'aaaaabaa', 'aaaaaaaa'])
    T['b'] = _tile([
        'aaaaaaaa', 'abaaaaaa', 'aaaaaaaa', 'aaaaabaa',
        'aaaaaaaa', 'aaaaaaaa', 'aaaaaaaa', 'aaaaaaaa'])
    T['w'] = _tile(['wwwwwwww'] * 8)
    T['r'] = _tile(['rrrrrrrr'] * 8)
    T['u'] = _tile(['uuuuuuuu'] * 8)
    T['B'] = _tile(['wwwwwwww', 'wwwwwwww'] + ['aaaaaaaa'] * 6)
    T['D'] = _tile(['aaaaaaaa'] * 6 + ['wwwwwwww', 'wwwwwwww'])
    T['L'] = _tile([('wwaaaaaa')] * 8)
    T['R'] = _tile([('aaaaaaww')] * 8)
    T['y'] = _tile(['aaaaaaaa', 'aaaaaaaa', 'aaaaaaaa', 'ayyyyyya',
                    'ayyyyyya', 'aaaaaaaa', 'aaaaaaaa', 'aaaaaaaa'])
    T['Y'] = _tile(['aaayaaaa', 'aaayaaaa', 'aaayaaaa', 'aaayaaaa',
                    'aaayaaaa', 'aaayaaaa', 'aaayaaaa', 'aaayaaaa'])
    T['k'] = _tile(['kkkkkkkk', 'kkkkkkkk', 'kkkkkkkk', 'kkkkkkkk',
                    'kkkkwwww', 'kkkkwwww', 'kkkkwwww', 'kkkkwwww'])
    T['K'] = _tile(['kkkkkkkk', 'kkkkkkkk', 'kkkkkkkk', 'kkkkkkkk',
                    'wwwwkkkk', 'wwwwkkkk', 'wwwwkkkk', 'wwwwkkkk'])
    T['f'] = _tile(['ffffffff', 'ffffffff', 'ffllffff', 'ffllffff',
                    'ffffffff', 'ffffffff', 'ffffllff', 'ffffllff'])
    T['~'] = _tile(['llllllll', 'llllllll', 'llffllll', 'llffllll',
                    'llllllll', 'llllllll', 'llllffll', 'llllffll'])
    T['c'] = _tile(['llllllll', 'llllllll', 'llllllll', 'llllllll',
                    'llllllll', 'llllllll', 'llllllll', 'llllllll'])
    T['C'] = _tile(['llllllll', 'lffffffl', 'lffffffl', 'lffffffl',
                    'lffffffl', 'lffffffl', 'lffffffl', 'llllllll'])
    return T


def tile_circuit(cols=40, rows=30):
    """Tile-based Mode 7 circuit (8px tiles) scaled to the requested grid."""
    W, H = cols * TILE, rows * TILE
    map_rows = [[' '] * cols for _ in range(rows)]

    outer_x0 = int(round(cols * 0.22))
    outer_x1 = cols - 1 - outer_x0
    outer_y0 = int(round(rows * 0.25))
    outer_y1 = rows - 1 - outer_y0
    lane = 4
    inner_x0, inner_x1 = outer_x0 + lane, outer_x1 - lane
    inner_y0, inner_y1 = outer_y0 + lane, outer_y1 - lane

    # Island silhouette with clipped corners, sand rim and checkered grass.
    island = set()
    for ty in range(1, rows - 1):
        for tx in range(2, cols - 2):
            if (tx in (2, cols - 3)) and (ty in (1, rows - 2)):
                continue
            island.add((tx, ty))
    for ty in range(rows):
        for tx in range(cols):
            if (tx, ty) not in island:
                map_rows[ty][tx] = ('o', 'O', 'p', 'q')[(tx + ty * 3) % 4]
                continue
            edge = any((tx + dx, ty + dy) not in island
                       for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)))
            if edge:
                map_rows[ty][tx] = 'S' if (tx * 5 + ty * 3) % 7 == 0 else 's'
            else:
                map_rows[ty][tx] = 'g' if (tx + ty) % 2 == 0 else 'h'

    def in_track(tx, ty):
        return (outer_x0 <= tx <= outer_x1 and outer_y0 <= ty <= outer_y1 and
                not (inner_x0 <= tx <= inner_x1 and inner_y0 <= ty <= inner_y1))

    # Curb ring immediately outside the track.
    for ty in range(outer_y0 - 1, outer_y1 + 2):
        for tx in range(outer_x0 - 1, outer_x1 + 2):
            if not (0 <= tx < cols and 0 <= ty < rows) or in_track(tx, ty):
                continue
            if inner_x0 <= tx <= inner_x1 and inner_y0 <= ty <= inner_y1:
                continue
            along = tx if ty in (outer_y0 - 1, outer_y1 + 1) else ty
            map_rows[ty][tx] = 'r' if (along // 2) % 2 == 0 else 'w'

    # Asphalt, lane lines, dashed centers and the start/finish checker.
    for ty in range(outer_y0, outer_y1 + 1):
        for tx in range(outer_x0, outer_x1 + 1):
            if inner_x0 <= tx <= inner_x1 and inner_y0 <= ty <= inner_y1:
                continue
            ch = 'a' if (tx + ty) % 2 == 0 else 'b'
            if ty == outer_y0:
                ch = 'B'
            elif ty == outer_y1:
                ch = 'D'
            elif tx == outer_x0:
                ch = 'L'
            elif tx == outer_x1:
                ch = 'R'
            if ch in 'ab':
                # Inner white line facing the infield hole.
                if ty == inner_y0 - 1 or ty == inner_y1 + 1:
                    ch = 'D' if ty == inner_y0 - 1 else 'B'
                elif tx == inner_x0 - 1 or tx == inner_x1 + 1:
                    ch = 'R' if tx == inner_x0 - 1 else 'L'
            if ch in 'ab':
                top_mid = (outer_y0 + inner_y0) // 2
                bottom_mid = (inner_y1 + outer_y1) // 2
                left_mid = (outer_x0 + inner_x0) // 2
                right_mid = (inner_x1 + outer_x1) // 2
                if ty == top_mid and tx < inner_x0 and tx % 2 == 0:
                    ch = 'y'
                elif ty == bottom_mid and tx > inner_x1 and tx % 2 == 0:
                    ch = 'y'
                elif tx == left_mid and ty < inner_y0 and ty % 2 == 0:
                    ch = 'Y'
                elif tx == right_mid and ty > inner_y1 and ty % 2 == 0:
                    ch = 'Y'
            # Start/finish gate across the right straight.
            if (inner_x1 + 2 <= tx <= inner_x1 + 3 and inner_y0 <= ty <= inner_y1):
                ch = 'k' if (tx + ty) % 2 == 0 else 'K'
            map_rows[ty][tx] = ch

    # Small infield pond with a foam rim in the middle of the island.
    pond_x0, pond_x1 = inner_x0 + 3, inner_x1 - 3
    pond_y0, pond_y1 = inner_y0 + 1, inner_y1 - 1
    for ty in range(pond_y0 - 1, pond_y1 + 2):
        for tx in range(pond_x0 - 1, pond_x1 + 2):
            if not (0 <= tx < cols and 0 <= ty < rows):
                continue
            if pond_x0 <= tx <= pond_x1 and pond_y0 <= ty <= pond_y1:
                map_rows[ty][tx] = '~' if (tx + ty) % 2 else 'c'
            elif map_rows[ty][tx] in 'gh':
                map_rows[ty][tx] = 'd'

    tiles = _gen_tiles()
    pixels = [[None] * W for _ in range(H)]
    used = set()
    for ty in range(rows):
        for tx in range(cols):
            ch = map_rows[ty][tx]
            if ch == ' ':
                ch = ('o', 'O', 'p', 'q')[(tx + ty * 3) % 4]
            used.add(ch)
            tile = tiles[ch]
            for py in range(TILE):
                row = pixels[ty * TILE + py]
                src = tile[py]
                for px in range(TILE):
                    row[tx * TILE + px] = src[px]
    assert len(used) <= 64, f'tile circuit uses {len(used)} tile patterns'
    return pixels


def transform_backdrop():
    """Dark orbital range with dashed rings so transforms are easy to read."""
    W, H = 320, 240
    SPACE0 = (6, 6, 22)
    SPACE1 = (12, 12, 44)
    SPACE2 = (22, 22, 76)
    BLUE = (34, 44, 120)
    TEAL = (30, 96, 140)
    CYAN = (80, 200, 240)
    STARBLUE = (160, 210, 255)
    WHITE = (244, 248, 255)
    YELLOW = (255, 220, 120)
    PURPLE = (96, 56, 160)
    VIOLET = (48, 28, 104)

    stops = [(0, SPACE0), (36, SPACE1), (96, SPACE2), (156, BLUE), (240, VIOLET)]
    grid = []
    for y in range(H):
        color = SPACE0
        for start, stop_color in stops:
            if y >= start:
                color = stop_color
        grid.append([color] * W)

    seed = 0xC0DE
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        x = (seed >> 9) % W
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        y = (seed >> 9) % H
        pick = (seed >> 5) % 12
        color = YELLOW if pick == 0 else WHITE if pick < 4 else STARBLUE
        grid[y][x] = color
        if pick == 0:
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H:
                    grid[ny][nx] = color

    cx, cy = 160, 128
    ring_specs = [
        (34, TEAL), (58, CYAN), (84, PURPLE),
        (112, TEAL), (138, BLUE), (162, VIOLET),
    ]
    for radius, color in ring_specs:
        for degree in range(0, 360, 2):
            if ((degree // 6) % 2) == 0:
                continue
            rad = math.radians(degree)
            x = int(round(cx + math.cos(rad) * radius))
            y = int(round(cy + math.sin(rad) * radius))
            if 0 <= x < W and 0 <= y < H:
                grid[y][x] = color

    # Dashed crosshair axes and bright cardinal ticks mark rotation.
    for offset in range(20, 172, 8):
        for sign in (-1, 1):
            for x, y in ((cx + sign * offset, cy), (cx, cy + sign * offset)):
                if 0 <= x < W and 0 <= y < H and ((offset // 8) % 2) == 0:
                    grid[y][x] = TEAL
    for radius in (70, 71, 106, 107):
        for degree in (0, 90, 180, 270):
            rad = math.radians(degree)
            for step in range(-4, 5):
                if degree in (0, 180):
                    x = int(round(cx + math.cos(rad) * radius))
                    y = int(round(cy + math.sin(rad) * radius + step))
                else:
                    x = int(round(cx + math.cos(rad) * radius + step))
                    y = int(round(cy + math.sin(rad) * radius))
                if 0 <= x < W and 0 <= y < H:
                    grid[y][x] = YELLOW if radius < 100 else WHITE
    return grid


def effects_testcard():
    """Dark header for legible HUD text plus a vivid checkerboard field."""
    W, H = 320, 240
    HDR0 = (10, 10, 26)
    HDR1 = (16, 18, 44)
    HDR2 = (26, 28, 72)
    HDR3 = (40, 44, 104)
    CYAN = (96, 224, 240)
    WHITE = (244, 248, 255)
    vivid = [
        (232, 64, 72), (248, 136, 48), (250, 216, 72), (120, 220, 96),
        (72, 208, 224), (64, 112, 220), (144, 84, 208), (248, 96, 160),
    ]
    grid = []
    for y in range(H):
        row = []
        for x in range(W):
            if y < 104:
                if (y // 8) % 2 == 0:
                    color = HDR0 if (x // 32) % 2 == 0 else HDR1
                else:
                    color = HDR1 if (x // 32) % 2 == 0 else HDR0
                if y % 16 == 0 or x % 32 == 0:
                    color = HDR2
                if x < 4 or x >= W - 4:
                    color = HDR3
            elif y < 112:
                color = CYAN if (x // 8) % 2 == 0 else HDR3
                if y in (104, 111):
                    color = WHITE
            else:
                bx = x // 16
                by = (y - 112) // 16
                color = vivid[(bx + by * 3) % len(vivid)]
            row.append(color)
        grid.append(row)
    return grid


def audio_studio():
    """Dark oscilloscope / equalizer backdrop for the audio controls demo."""
    W, H = 320, 240
    BG0 = (8, 8, 26)
    BG1 = (14, 16, 44)
    BG2 = (22, 26, 68)
    GRID = (34, 42, 96)
    CYAN = (64, 224, 240)
    BLUE = (48, 120, 224)
    MAGENTA = (248, 88, 168)
    PINK = (255, 160, 208)
    YELLOW = (252, 224, 96)
    ORANGE = (248, 144, 64)
    GREEN = (88, 224, 144)
    WHITE = (240, 246, 255)
    PURPLE = (96, 64, 160)

    grid = []
    for y in range(H):
        color = BG0
        if 40 <= y < 100:
            color = BG1
        elif 100 <= y < 176:
            color = BG2
        elif y >= 176:
            color = BG1
        row = [color] * W
        if y % 32 == 0:
            row = [GRID] * W
        for x in range(0, W, 32):
            row[x] = GRID
        grid.append(row)

    # Faint concentric sound arcs in the top-right corner.
    for radius, color in ((14, MAGENTA), (24, PURPLE), (34, BLUE), (44, PURPLE)):
        for degree in range(-88, 89, 2):
            rad = math.radians(degree)
            x = int(round(296 + math.cos(rad) * radius))
            y = int(round(54 + math.sin(rad) * radius))
            if 0 <= x < W and 0 <= y < H:
                grid[y][x] = color

    # Dual oscilloscope waveform.
    for x in range(W):
        v1 = 24.0 * math.sin(x * 0.052) + 8.0 * math.sin(x * 0.16 + 1.1)
        y1 = int(round(134 + v1))
        v2 = 14.0 * math.sin(x * 0.037 + 2.0)
        y2 = int(round(134 + v2))
        if 0 <= y2 < H:
            grid[y2][x] = PURPLE
        for dy, color in ((-1, CYAN), (0, WHITE), (1, CYAN)):
            yy = y1 + dy
            if 0 <= yy < H:
                grid[yy][x] = color

    # 20-bar equalizer along the bottom edge.
    for index in range(20):
        x0 = index * 16 + 2
        wave = abs(math.sin(index * 0.9 + 0.3)) * 0.65 + abs(math.sin(index * 0.33 + 1.2)) * 0.35
        height = 16 + int(round(48 * wave))
        top = 238 - height
        for y in range(top, 239):
            depth = 238 - y
            if depth < 10:
                color = MAGENTA
            elif depth < 22:
                color = ORANGE
            elif depth < 36:
                color = YELLOW
            else:
                color = GREEN
            for x in range(x0, x0 + 12):
                if 0 <= x < W:
                    grid[y][x] = color
        for x in range(x0, x0 + 12):
            grid[top][x] = WHITE
        for x in range(x0, x0 + 12):
            grid[239][x] = BG0
    return grid


# ---------------------------------------------------------------------------
# Audio tones
# ---------------------------------------------------------------------------

def tones(path: Path, notes, comment: str):
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{freq} {frames}' for freq, frames in notes]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


PING = [(880, 2), (1320, 2), (1760, 3), (0, 1)]
CHIME = [(659, 4), (784, 4), (988, 4), (1319, 8), (0, 2)]
ECHO_THEME = [
    (392, 8), (523, 8), (659, 8), (784, 16),
    (659, 8), (523, 8), (440, 8), (523, 16),
    (349, 8), (440, 8), (587, 8), (698, 16),
    (587, 8), (494, 8), (440, 8), (392, 16),
    (0, 8),
]
SHOWCASE_THEME = [
    (523, 8), (659, 8), (784, 8), (1047, 16),
    (988, 8), (880, 8), (784, 8), (659, 16),
    (587, 8), (698, 8), (880, 8), (1175, 16),
    (1047, 8), (988, 8), (880, 8), (784, 16),
    (659, 8), (784, 8), (988, 8), (523, 16),
    (0, 8),
]


def write_audio(folder: Path, path_stem: str, notes, comment: str, render):
    score = folder / f'{path_stem}.m8t'
    tones(score, notes, comment)
    render(score)


# ---------------------------------------------------------------------------
# Video + sound example (macovideo intermediate -> automatic per-port MVID)
# ---------------------------------------------------------------------------

VIDEO_SCORE = [
    (523, 10), (659, 10), (784, 10), (659, 10), (880, 10), (1047, 10),
]

VIDEO_SOURCE = 'OVERGROWN - Blender Feature Film (Teaser).mp4'
VIDEO_SECONDS = 10


def write_video_fallback(folder: Path):
    """Six transparent 16x16 sprite frames for ports without the lite decoder."""
    colors = [(244, 248, 252), (72, 216, 240), (248, 144, 48)]
    for frame in range(6):
        pixels = [[None] * 16 for _ in range(16)]
        for index, color in enumerate(colors):
            angle = math.radians(frame * 60 + index * 120)
            px = int(round(7.5 + math.cos(angle) * 5.0))
            py = int(round(7.5 + math.sin(angle) * 5.0))
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if 0 <= px + dx < 16 and 0 <= py + dy < 16:
                        pixels[py + dy][px + dx] = color
        for y in range(6, 10):
            for x in range(6, 10):
                if pixels[y][x] is None:
                    pixels[y][x] = colors[(frame + x + y) % 3]
        write_bmp(folder / f'fallback_{frame:02d}.bmp', pixels, transparent=MAGENTA)


def write_video_example(folder: Path, render):
    """Encode the provided MP4 once to full-length streaming MPEG-1/MP2 (.mpg).

    Using MPEG-1 + MP2 keeps the entire 1:21 teaser around ~5 MB with true
    color, preserved aspect ratio and constant-memory streaming on desktop,
    PS2, Dreamcast and modern consoles. Fallback BMPs + tone score serve
    8/16-bit targets without MPEG or hardware MDEC support.
    """
    from video_to_macondo import encode_mpeg1

    assets = folder / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    write_audio(assets, 'theme', VIDEO_SCORE, 'video soundtrack loop', render)
    write_video_fallback(assets)
    source_video = folder / VIDEO_SOURCE
    if not source_video.is_file():
        raise FileNotFoundError(f'Missing example video source: {source_video}')
    encode_mpeg1(source_video, assets / 'video.mpg', width=320, height=240,
                 fps=24, video_bitrate='450k', maxrate='650k', bufsize='1000k',
                 audio_rate=32000, audio_bitrate='64k', max_seconds=None)


# ---------------------------------------------------------------------------
# Generation entry point
# ---------------------------------------------------------------------------

def main():
    sys.path.insert(0, str(HERE.parents[1] / 'tools'))
    from make_port_audio import render

    # layers_and_modes: Mode 7 / affine backdrop + orbiting probe.
    layers = HERE / 'layers_and_modes' / 'assets'
    write_bmp(layers / 'mode7_world.bmp', mode7_world())
    write_bmp(layers / 'mode7_world_snes.bmp', mode7_world_snes())
    write_sprite(layers / 'orbiter.bmp', ORBITER_ART, ORBITER_COLORS)

    # transforms: orbital range backdrop + three transformed sprites.
    transforms = HERE / 'transforms' / 'assets'
    write_bmp(transforms / 'ring_field.bmp', transform_backdrop())
    write_sprite(transforms / 'spinner.bmp', SPINNER_ART, SPINNER_COLORS)
    write_sprite(transforms / 'orb.bmp', ORB_ART, ORB_COLORS)
    write_sprite(transforms / 'gem.bmp', GEM_ART, GEM_COLORS)

    # blend_and_effects: calibration test card + three bright sprites.
    blend = HERE / 'blend_and_effects' / 'assets'
    write_bmp(blend / 'test_card.bmp', effects_testcard())
    write_sprite(blend / 'flame.bmp', FLAME_ART, FLAME_COLORS)
    write_sprite(blend / 'bubble.bmp', BUBBLE_ART, BUBBLE_COLORS)
    write_sprite(blend / 'crystal.bmp', CRYSTAL_ART, CRYSTAL_COLORS)

    # combined_showcase: tile-based Mode 7 circuit, ship + drones + star + audio.
    combined = HERE / 'combined_showcase' / 'assets'
    write_bmp(combined / 'circuit.bmp', tile_circuit(40, 30))
    write_bmp(combined / 'circuit_snes.bmp', tile_circuit(32, 28))
    write_sprite(combined / 'ship.bmp', SHIP_ART, SHIP_COLORS)
    write_sprite(combined / 'drone.bmp', DRONE_ART, DRONE_COLORS)
    write_sprite(combined / 'star.bmp', STAR_ART, STAR_COLORS)
    write_audio(combined, 'chime', CHIME, 'showcase chime', render)
    write_audio(combined, 'theme', SHOWCASE_THEME, 'showcase theme loop', render)

    # audio_advanced: scope/equalizer backdrop, moving speaker + tones + loop.
    audio = HERE / 'audio_advanced' / 'assets'
    write_bmp(audio / 'studio.bmp', audio_studio())
    write_sprite(audio / 'speaker.bmp', SPEAKER_ART, SPEAKER_COLORS)
    write_audio(audio, 'ping', PING, 'audio ping', render)
    write_audio(audio, 'chime', CHIME, 'audio chime', render)
    write_audio(audio, 'echo_theme', ECHO_THEME, 'echo chamber loop', render)

    # video_with_sound: real source clip -> macovideo intermediate + fallback sprites.
    write_video_example(HERE / 'video_with_sound', render)

    print('Generated original tech-example assets:')
    for folder in (HERE / 'layers_and_modes', HERE / 'transforms', HERE / 'blend_and_effects',
                   HERE / 'combined_showcase', HERE / 'audio_advanced',
                   HERE / 'video_with_sound'):
        files = sorted((folder / 'assets').iterdir())
        print(f'  {folder.name}/assets: ' + ', '.join(p.name for p in files))


if __name__ == '__main__':
    main()
