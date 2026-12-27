#!/usr/bin/env python3
"""Multiplatform asset generator for Pang Colombia (examples/hard/pang_colombia).

Generates:
  - 10 iconic Colombian landscapes in unified anime pixel-art style:
      * assets/desktop/bg_01..bg_10.png  (320x240, crisp 1:1 256x224 canvas centered
        at (32,8) with colonial/Andean border wings so hal_raylib draws full-frame)
      * assets/snes/bg_01..bg_10.png     (256x224, 192x192 centered anime scene +
        colonial/Andean frame, quantized per 16x16 block to <= 4 colors)
      * assets/snes/bg_reg_*.png         (4 regional SNES-packed 256x224 backgrounds
        with <= 240 unique 8x8 4bpp tiles each for PVSnesLib's MAX_BACKGROUNDS=4)
      * assets/ngpc/bg_01..bg_10.png     (160x152, strict 2bpp <= 3 opaque + 1 bg per 8x8)
      * assets/gb/bg_01..bg_10.png       (160x144, 4-tone monochrome DMG w/ Bayer 4x4 dithering)
  - 16x16 unified-palette sprites for desktop, snes, ngpc, and gb:
      * CatHero (4 walk, shoot, 2 climb, cheer, hurt)
      * Harpoon (tip, vertical rope segment, anchored hook)
      * BounceBall (xl, lg, md, sm, pop starburst)
      * Power-ups (double/rapid, hook, hourglass freeze, sombrero vueltiao shield)
      * SNES/Desktop environment sprites (plat_solid, block_break, ladder, shield_aura)
  - Compact 2bpp tilesets & 40x15 Tiled JSON/TSJ maps for GB and NGPC
  - Chiptune .m8t audio assets (shoot, pop, bounce, powerup, hurt, bgm_pang)

Uses Pillow (PIL) and numpy when available, with a pure-stdlib PNG/array fallback
so it runs reliably on any Python 3.9+ environment.
"""

from __future__ import annotations

import json
import math
import random
import struct
import wave
import zlib
from pathlib import Path

try:
    import numpy as np  # type: ignore
    from PIL import Image  # type: ignore
    HAS_PIL_NUMPY = True
except ImportError:
    np = None
    Image = None
    HAS_PIL_NUMPY = False

REPO_ROOT = Path(__file__).resolve().parent.parent
GAME_ROOT = REPO_ROOT / "examples" / "hard" / "pang_colombia"
ASSETS = GAME_ROOT / "assets"

T = (0, 0, 0, 0)

# ---------------------------------------------------------------------------
# Unified Anime Sprite Palette (exactly 15 opaque colors + transparent for SNES)
# Inspired by Colombian tricolor + emerald Andes + Cano Cristales magenta
# ---------------------------------------------------------------------------
SPR_PAL = {
    ".": T,
    "K": (24, 18, 36, 255),     # deep indigo-ink outline
    "W": (250, 246, 232, 255),  # warm cream/white highlight
    "O": (238, 138, 48, 255),   # tangerine orange cat fur
    "D": (184, 78, 34, 255),    # rust/amber fur shade
    "R": (224, 48, 64, 255),    # crimson red (scarf / ball / tricolor)
    "M": (142, 24, 46, 255),    # ruby shadow
    "Y": (248, 208, 64, 255),   # Colombian gold / sombrero / rope
    "B": (56, 176, 232, 255),   # sky/cyan-blue (crystal / ball)
    "N": (44, 88, 184, 255),    # Andean royal blue
    "G": (52, 188, 104, 255),   # lush emerald green
    "S": (204, 158, 96, 255),   # warm sand / rope tan
    "L": (168, 188, 212, 255),  # steel / silver / ice
    "P": (224, 88, 176, 255),   # Cano Cristales magenta-pink
    "C": (244, 210, 168, 255),  # warm beige skin/cream shade
    "E": (92, 62, 52, 255),     # dark wood/slate shadow
}

# Game Boy classic crisp 4-tone monochrome DMG palette
GB0 = (232, 240, 208, 255)  # lightest
GB1 = (156, 188, 128, 255)  # light mid
GB2 = (76, 114, 72, 255)    # dark mid
GB3 = (22, 42, 30, 255)     # darkest
GB_TONES = [GB0, GB1, GB2, GB3]

# GB sprite mapping (strictly 3 opaque DMG tones + transparent for every 8x8 sprite tile!)
SPR_TO_GB = {
    ".": T,
    "K": GB3, "M": GB3, "E": GB3, "N": GB3,
    "D": GB2, "R": GB2, "G": GB2, "P": GB2, "B": GB2, "O": GB2, "S": GB2, "L": GB2,
    "Y": GB0, "C": GB0, "W": GB0,
}

# NGPC sprite palette reduction: each full 16x16 sprite shares ONE 3-opaque + transparent palette!
SPR_TO_NGPC_CAT = {
    ".": T, "K": (24, 18, 36, 255), "W": (248, 240, 224, 255),
    "O": (240, 144, 48, 255), "D": (240, 144, 48, 255),
    "R": (248, 240, 224, 255), "M": (24, 18, 36, 255),
    "Y": (248, 240, 224, 255), "S": (240, 144, 48, 255),
    "C": (248, 240, 224, 255), "E": (24, 18, 36, 255),
    "L": (248, 240, 224, 255), "B": (56, 176, 232, 255),
    "N": (24, 18, 36, 255), "G": (52, 188, 104, 255), "P": (224, 88, 176, 255),
}

# Unified anime landscape palette (32 vibrant harmonious colors)
ANIME_PAL = [
    (20, 16, 36),    # 0  ink night
    (40, 32, 68),    # 1  deep plum shadow
    (68, 52, 92),    # 2  twilight mauve
    (36, 72, 132),   # 3  deep sky / sea
    (56, 118, 192),  # 4  royal blue sky
    (96, 168, 232),  # 5  cerulean anime sky
    (168, 220, 248), # 6  pale horizon cyan
    (248, 246, 236), # 7  anime cloud white
    (252, 228, 168), # 8  warm sun cream
    (248, 188, 84),  # 9  golden amber
    (238, 132, 56),  # 10 sunset tangerine
    (216, 76, 56),   # 11 coral vermilion
    (168, 38, 52),   # 12 macarenia crimson
    (224, 84, 152),  # 13 bougainvillea / river pink
    (144, 56, 128),  # 14 dusk violet
    (24, 72, 56),    # 15 deep jungle pine
    (42, 116, 72),   # 16 emerald forest
    (80, 164, 88),   # 17 sunlit meadow green
    (144, 204, 104), # 18 fresh lime leaf
    (48, 164, 176),  # 19 caribbean turquoise
    (112, 212, 208), # 20 shallow foam aqua
    (84, 52, 42),    # 21 dark mahogany / rock
    (132, 84, 56),   # 22 canyon terracotta
    (184, 124, 76),  # 23 sandstone ochre
    (224, 180, 120), # 24 desert dune gold
    (104, 100, 112), # 25 granite grey
    (152, 152, 164), # 26 pale limestone
    (208, 204, 196), # 27 cathedral stone / cloud shade
    (112, 72, 36),   # 28 dark colonial wood
    (228, 184, 56),  # 29 Andean gold trim
    (240, 216, 176), # 30 colonial adobe wall
    (176, 68, 44),   # 31 terracotta roof tile
]

BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


# ---------------------------------------------------------------------------
# Image I/O (PIL + numpy preferred, pure-stdlib fallback)
# ---------------------------------------------------------------------------
def write_png_rgba(path: Path, rows, width: int, height: int):
    path.parent.mkdir(parents=True, exist_ok=True)
    if HAS_PIL_NUMPY:
        arr = np.asarray(rows, dtype=np.uint8).reshape((height, width, 4))
        Image.fromarray(arr, mode="RGBA").save(path, format="PNG", optimize=True)
        return
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        row = rows[y]
        for x in range(width):
            raw.extend(row[x])

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def make_canvas(w: int, h: int, fill=(0, 0, 0)):
    return [[fill for _ in range(w)] for _ in range(h)]


def rgb_to_rgba(canvas, alpha=255):
    return [[(c[0], c[1], c[2], alpha) for c in row] for row in canvas]


def color_dist2(a, b):
    dr = a[0] - b[0]
    dg = a[1] - b[1]
    db = a[2] - b[2]
    return dr * dr + dg * dg + db * db


def nearest_color(c, pal):
    return min(pal, key=lambda p: color_dist2(c, p))


def snap_to_anime_palette(canvas):
    cache = {}
    out = []
    for row in canvas:
        nrow = []
        for c in row:
            if c not in cache:
                cache[c] = nearest_color(c, ANIME_PAL)
            nrow.append(cache[c])
        out.append(nrow)
    return out


def clamp_int(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def lerp_col(a, b, t):
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return (
        int(round(a[0] + (b[0] - a[0]) * t)),
        int(round(a[1] + (b[1] - a[1]) * t)),
        int(round(a[2] + (b[2] - a[2]) * t)),
    )


def set_px(canvas, x, y, col):
    h = len(canvas)
    w = len(canvas[0])
    if 0 <= x < w and 0 <= y < h:
        canvas[y][x] = col


def fill_rect(canvas, x0, y0, x1, y1, col):
    h = len(canvas)
    w = len(canvas[0])
    ax = clamp_int(x0, 0, w)
    bx = clamp_int(x1, 0, w)
    ay = clamp_int(y0, 0, h)
    by = clamp_int(y1, 0, h)
    for y in range(ay, by):
        row = canvas[y]
        for x in range(ax, bx):
            row[x] = col


def draw_ellipse(canvas, cx, cy, rx, ry, col):
    h = len(canvas)
    w = len(canvas[0])
    y0 = clamp_int(int(cy - ry) - 1, 0, h)
    y1 = clamp_int(int(cy + ry) + 2, 0, h)
    x0 = clamp_int(int(cx - rx) - 1, 0, w)
    x1 = clamp_int(int(cx + rx) + 2, 0, w)
    irx = max(1.0, rx * rx)
    iry = max(1.0, ry * ry)
    for y in range(y0, y1):
        dy = (y - cy)
        dy2 = dy * dy / iry
        if dy2 > 1.0:
            continue
        row = canvas[y]
        for x in range(x0, x1):
            dx = x - cx
            if (dx * dx) / irx + dy2 <= 1.0:
                row[x] = col


def draw_poly_fill(canvas, pts, col):
    if len(pts) < 3:
        return
    h = len(canvas)
    w = len(canvas[0])
    ys = [p[1] for p in pts]
    ymin = clamp_int(int(math.floor(min(ys))), 0, h - 1)
    ymax = clamp_int(int(math.ceil(max(ys))), 0, h - 1)
    n = len(pts)
    for y in range(ymin, ymax + 1):
        xs = []
        yy = y + 0.5
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yy < y2) or (y2 <= yy < y1):
                t = (yy - y1) / (y2 - y1)
                xs.append(x1 + t * (x2 - x1))
        xs.sort()
        row = canvas[y]
        for i in range(0, len(xs) - 1, 2):
            sx = clamp_int(int(math.ceil(xs[i])), 0, w)
            ex = clamp_int(int(math.floor(xs[i + 1])) + 1, 0, w)
            for x in range(sx, ex):
                row[x] = col


def draw_line(canvas, x0, y0, x1, y1, col, thickness=1):
    steps = max(1, int(max(abs(x1 - x0), abs(y1 - y0))))
    r = max(0, thickness // 2)
    for i in range(steps + 1):
        t = i / steps
        x = int(round(x0 + (x1 - x0) * t))
        y = int(round(y0 + (y1 - y0) * t))
        if r == 0:
            set_px(canvas, x, y, col)
        else:
            fill_rect(canvas, x - r, y - r, x + r + 1, y + r + 1, col)


def draw_anime_sky(canvas, stops, dither=False):
    h = len(canvas)
    w = len(canvas[0])
    bands = len(stops) - 1
    for y in range(h):
        pos = (y / max(1, h - 1)) * bands
        i = min(bands - 1, int(pos))
        f = pos - i
        if dither:
            # Ordered banded anime sky
            for x in range(w):
                th = (BAYER4[y & 3][x & 3] + 0.5) / 16.0
                canvas[y][x] = stops[i + 1] if f > th else stops[i]
        else:
            c = lerp_col(stops[i], stops[i + 1], round(f * 3) / 3)
            row = canvas[y]
            for x in range(w):
                row[x] = c


def draw_anime_cloud(canvas, cx, cy, scale, lit, mid, shade):
    s = scale
    puffs = [
        (cx - 22 * s, cy + 4 * s, 12 * s, 8 * s),
        (cx - 10 * s, cy - 2 * s, 15 * s, 11 * s),
        (cx + 6 * s, cy - 6 * s, 18 * s, 13 * s),
        (cx + 22 * s, cy + 1 * s, 13 * s, 9 * s),
        (cx + 32 * s, cy + 6 * s, 9 * s, 6 * s),
    ]
    for px, py, rx, ry in puffs:
        draw_ellipse(canvas, px, py + 3 * s, rx, ry, shade)
    for px, py, rx, ry in puffs:
        draw_ellipse(canvas, px, py, rx, ry, mid)
    for px, py, rx, ry in puffs:
        draw_ellipse(canvas, px - 2 * s, py - 2 * s, rx * 0.78, ry * 0.68, lit)
    # Flat anime cloud base cut
    base_y = int(cy + 10 * s)
    if 0 <= base_y < len(canvas):
        for px, py, rx, ry in puffs:
            fill_rect(canvas, int(px - rx), base_y - 2, int(px + rx) + 1, base_y + 1, shade)


def draw_sun(canvas, cx, cy, r, core, halo):
    draw_ellipse(canvas, cx, cy, r * 1.45, r * 1.45, halo)
    draw_ellipse(canvas, cx, cy, r, r, core)


def draw_bird(canvas, x, y, col):
    set_px(canvas, x - 2, y - 1, col)
    set_px(canvas, x - 1, y, col)
    set_px(canvas, x, y + 1, col)
    set_px(canvas, x + 1, y, col)
    set_px(canvas, x + 2, y - 1, col)


def resize_nn(canvas, tw: int, th: int):
    sh = len(canvas)
    sw = len(canvas[0])
    out = []
    for y in range(th):
        sy = min(sh - 1, (y * sh) // th)
        src = canvas[sy]
        out.append([src[min(sw - 1, (x * sw) // tw)] for x in range(tw)])
    return out


# ---------------------------------------------------------------------------
# 10 Iconic Colombian Landscapes (rendered cleanly at 192x192 anime resolution)
# ---------------------------------------------------------------------------
INK = ANIME_PAL[0]
PLUM = ANIME_PAL[1]
MAUVE = ANIME_PAL[2]
DEEP_BLUE = ANIME_PAL[3]
ROYAL_BLUE = ANIME_PAL[4]
SKY_BLUE = ANIME_PAL[5]
PALE_CYAN = ANIME_PAL[6]
WHITE = ANIME_PAL[7]
CREAM = ANIME_PAL[8]
AMBER = ANIME_PAL[9]
ORANGE = ANIME_PAL[10]
CORAL = ANIME_PAL[11]
CRIMSON = ANIME_PAL[12]
PINK = ANIME_PAL[13]
VIOLET = ANIME_PAL[14]
DEEP_GREEN = ANIME_PAL[15]
EMERALD = ANIME_PAL[16]
MEADOW = ANIME_PAL[17]
LIME = ANIME_PAL[18]
TURQ = ANIME_PAL[19]
AQUA = ANIME_PAL[20]
DARK_ROCK = ANIME_PAL[21]
TERRACOTTA = ANIME_PAL[22]
OCHRE = ANIME_PAL[23]
DUNE_GOLD = ANIME_PAL[24]
GRANITE = ANIME_PAL[25]
LIMESTONE = ANIME_PAL[26]
STONE = ANIME_PAL[27]
WOOD = ANIME_PAL[28]
GOLD = ANIME_PAL[29]
ADOBE = ANIME_PAL[30]
ROOF = ANIME_PAL[31]


def scene_01_cano_cristales():
    """Caño Cristales (Meta): five-color liquid rainbow river & Macarena cliffs."""
    c = make_canvas(192, 192, SKY_BLUE)
    draw_anime_sky(c, [ROYAL_BLUE, SKY_BLUE, PALE_CYAN, CREAM], dither=True)
    draw_sun(c, 152, 34, 12, WHITE, CREAM)
    draw_anime_cloud(c, 58, 36, 0.9, WHITE, PALE_CYAN, SKY_BLUE)
    draw_anime_cloud(c, 128, 52, 0.65, WHITE, CREAM, PALE_CYAN)
    # Distant Serranía de la Macarena table-top mesas
    draw_poly_fill(c, [(0, 108), (18, 72), (62, 70), (80, 96), (118, 66), (168, 66), (192, 92), (192, 122), (0, 122)], TERRACOTTA)
    draw_poly_fill(c, [(18, 72), (62, 70), (62, 82), (24, 82)], OCHRE)
    draw_poly_fill(c, [(118, 66), (168, 66), (168, 76), (124, 78)], OCHRE)
    # Lush green rainforest canopy rim
    for x in range(0, 192, 10):
        draw_ellipse(c, x + 5, 106 + (x % 3) * 2, 12, 8, DEEP_GREEN)
        draw_ellipse(c, x + 4, 103 + (x % 3) * 2, 9, 6, EMERALD)
        if x % 20 == 0:
            draw_ellipse(c, x + 3, 101, 6, 4, MEADOW)
    # Twin waterfall cascading into river
    fill_rect(c, 84, 94, 108, 128, AQUA)
    for y in range(96, 128, 4):
        fill_rect(c, 88 + (y % 3), y, 93 + (y % 2), y + 2, WHITE)
        fill_rect(c, 100, y + 1, 104, y + 3, WHITE)
    draw_ellipse(c, 96, 126, 20, 5, WHITE)
    # Iconic 5-color river ribbons curving forward!
    river_bands = [
        (124, 192, DEEP_BLUE),
    ]
    for y0, y1, col in river_bands:
        fill_rect(c, 0, y0, 192, y1, col)
    stripes = [
        (CRIMSON, 128, 140, 0.0),
        (PINK, 134, 146, 0.4),
        (GOLD, 144, 155, -0.3),
        (EMERALD, 152, 162, 0.5),
        (TURQ, 160, 170, -0.2),
        (CRIMSON, 166, 178, 0.2),
        (PINK, 174, 185, -0.4),
        (ORANGE, 182, 192, 0.1),
    ]
    for col, y0, y1, ph in stripes:
        for y in range(y0, y1):
            sw = int(16 * math.sin(y * 0.11 + ph) + 18 * (y - 124) / 68)
            x_l = clamp_int(46 - sw + int((y - 124) * 0.25), 0, 192)
            x_r = clamp_int(146 + sw + int((y - 124) * 0.35), 0, 192)
            for x in range(x_l, x_r):
                if ((x + y * 3) % 13) != 0:
                    set_px(c, x, y, col)
    # Specular anime water sparkles
    for sx, sy in [(62, 136), (112, 142), (48, 158), (132, 164), (86, 174), (108, 182)]:
        fill_rect(c, sx, sy, sx + 8, sy + 1, WHITE)
    # Foreground rocky riverbanks
    draw_poly_fill(c, [(0, 124), (36, 132), (16, 168), (28, 192), (0, 192)], DARK_ROCK)
    draw_poly_fill(c, [(0, 124), (24, 130), (10, 150), (0, 148)], MEADOW)
    draw_poly_fill(c, [(192, 124), (154, 134), (174, 168), (164, 192), (192, 192)], DARK_ROCK)
    draw_poly_fill(c, [(192, 124), (164, 132), (182, 152), (192, 150)], EMERALD)
    draw_bird(c, 34, 54, INK)
    draw_bird(c, 44, 48, INK)
    return snap_to_anime_palette(c)


def scene_02_penol():
    """Piedra del Peñol (Antioquia): colossal monolith with zigzag staircase over Guatapé lake."""
    c = make_canvas(192, 192, SKY_BLUE)
    draw_anime_sky(c, [ROYAL_BLUE, SKY_BLUE, PALE_CYAN, WHITE], dither=True)
    draw_anime_cloud(c, 42, 42, 0.85, WHITE, PALE_CYAN, SKY_BLUE)
    draw_anime_cloud(c, 152, 34, 0.75, WHITE, PALE_CYAN, SKY_BLUE)
    # Distant rolling blue-green Antioquian hills
    draw_poly_fill(c, [(0, 126), (34, 102), (82, 114), (130, 98), (192, 118), (192, 142), (0, 142)], DEEP_GREEN)
    # Colossal Piedra del Peñol monolith!
    draw_poly_fill(c, [
        (58, 134), (62, 86), (72, 48), (88, 34), (112, 36), (124, 58), (130, 102), (136, 134)
    ], GRANITE)
    # Anime cel-shading on rock face
    draw_poly_fill(c, [
        (58, 134), (62, 86), (72, 48), (88, 34), (94, 40), (88, 92), (82, 134)
    ], DARK_ROCK)
    draw_poly_fill(c, [
        (102, 38), (112, 36), (124, 58), (130, 102), (136, 134), (114, 134), (108, 76)
    ], LIMESTONE)
    # Tiny lookout turret at the summit!
    fill_rect(c, 92, 26, 104, 35, WHITE)
    fill_rect(c, 90, 24, 106, 27, ROOF)
    fill_rect(c, 96, 29, 100, 33, INK)
    # Iconic zigzag staircase stitched up the front crack!
    pts = [(94, 130), (102, 114), (90, 98), (104, 82), (92, 66), (102, 50), (96, 36)]
    for i in range(len(pts) - 1):
        draw_line(c, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], INK, 3)
        draw_line(c, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], WHITE, 1)
    # Guatapé turquoise reservoir water
    fill_rect(c, 0, 132, 192, 192, ROYAL_BLUE)
    for y in range(132, 192):
        col = TURQ if y < 154 else ROYAL_BLUE if y < 176 else DEEP_BLUE
        for x in range(192):
            if (y % 4 == 0) and ((x + y * 5) % 17 < 4):
                set_px(c, x, y, AQUA)
            else:
                set_px(c, x, y, col)
    # Monolith reflection shimmer
    for y in range(138, 178, 3):
        w = 32 - (y - 138) // 2
        fill_rect(c, 96 - w, y, 96 + w, y + 1, STONE if y % 6 == 0 else GRANITE)
    # Emerald lake islets
    draw_ellipse(c, 28, 146, 30, 10, EMERALD)
    draw_ellipse(c, 24, 144, 22, 6, MEADOW)
    draw_ellipse(c, 166, 152, 32, 12, DEEP_GREEN)
    draw_ellipse(c, 162, 149, 24, 7, EMERALD)
    # Bright painted Guatapé zócalo houses on left islet
    fill_rect(c, 14, 134, 24, 142, WHITE)
    fill_rect(c, 14, 138, 24, 142, PINK)
    fill_rect(c, 12, 132, 26, 135, ROOF)
    fill_rect(c, 26, 135, 36, 142, CREAM)
    fill_rect(c, 26, 139, 36, 142, GOLD)
    fill_rect(c, 25, 133, 37, 136, TURQ)
    draw_bird(c, 148, 56, INK)
    draw_bird(c, 158, 50, INK)
    return snap_to_anime_palette(c)


def scene_03_cocora():
    """Valle de Cocora (Quindío): towering wax palms & misty green Andean mountains."""
    c = make_canvas(192, 192, PALE_CYAN)
    draw_anime_sky(c, [SKY_BLUE, PALE_CYAN, CREAM, AMBER], dither=True)
    draw_sun(c, 96, 62, 18, WHITE, CREAM)
    draw_anime_cloud(c, 36, 48, 0.75, WHITE, CREAM, PALE_CYAN)
    draw_anime_cloud(c, 160, 44, 0.85, WHITE, CREAM, PALE_CYAN)
    # Layered misty Andean peaks
    draw_poly_fill(c, [(0, 124), (28, 72), (66, 98), (112, 64), (156, 94), (192, 74), (192, 192), (0, 192)], ROYAL_BLUE)
    # Soft white valley mist ribbon
    fill_rect(c, 0, 108, 192, 122, PALE_CYAN)
    for x in range(0, 192, 16):
        draw_ellipse(c, x + 8, 109, 14, 6, WHITE)
    # Vibrant rolling emerald hillsides
    draw_poly_fill(c, [(0, 136), (48, 114), (114, 132), (192, 110), (192, 192), (0, 192)], EMERALD)
    draw_poly_fill(c, [(0, 152), (68, 134), (138, 152), (192, 136), (192, 192), (0, 192)], MEADOW)
    draw_poly_fill(c, [(0, 174), (92, 160), (192, 172), (192, 192), (0, 192)], DEEP_GREEN)

    # Iconic tall Quindío wax palms (palmas de cera)!
    def draw_wax_palm(x, base_y, h, sway):
        top_x = x + sway
        top_y = base_y - h
        draw_line(c, x, base_y, top_x, top_y, DARK_ROCK, 3)
        draw_line(c, x + 1, base_y, top_x + 1, top_y, STONE, 1)
        # Crown fronds radiating cleanly
        for dx, dy in [(-18, 4), (-14, -6), (-6, -12), (6, -12), (14, -6), (18, 4), (-10, 10), (10, 10)]:
            draw_line(c, top_x, top_y, top_x + dx, top_y + dy, DEEP_GREEN, 3)
            draw_line(c, top_x, top_y, top_x + dx, top_y + dy - 1, LIME, 1)
        draw_ellipse(c, top_x, top_y, 4, 3, EMERALD)

    draw_wax_palm(24, 172, 112, 8)
    draw_wax_palm(54, 156, 84, -4)
    draw_wax_palm(82, 148, 62, 5)
    draw_wax_palm(134, 158, 92, -6)
    draw_wax_palm(164, 176, 122, -10)
    draw_wax_palm(112, 154, 52, 4)
    # Foreground sunlit grass blades
    for x in range(4, 192, 6):
        draw_line(c, x, 191, x + ((x % 3) - 1), 184 - (x % 5), LIME, 1)
    return snap_to_anime_palette(c)


def scene_04_cartagena():
    """Ciudad Amurallada (Cartagena): warm sunset walls, watchtower, terracotta roofs & bougainvillea."""
    c = make_canvas(192, 192, ORANGE)
    draw_anime_sky(c, [VIOLET, CORAL, ORANGE, AMBER, CREAM], dither=True)
    draw_sun(c, 50, 92, 18, WHITE, CREAM)
    draw_anime_cloud(c, 126, 40, 0.9, CREAM, AMBER, CORAL)
    # Sparkling Caribbean sunset sea
    fill_rect(c, 0, 108, 192, 192, ROYAL_BLUE)
    for y in range(108, 192):
        col = ORANGE if (y < 122 and y % 2 == 0) else DEEP_BLUE if y > 136 else ROYAL_BLUE
        fill_rect(c, 0, y, 192, y + 1, col)
    for y in range(112, 144, 3):
        w = 22 - (y - 112) // 2
        fill_rect(c, 50 - w, y, 50 + w, y + 1, CREAM if y % 6 == 0 else AMBER)
    # Historic golden fortress wall spanning right & center
    fill_rect(c, 84, 108, 192, 192, OCHRE)
    fill_rect(c, 0, 146, 192, 192, DUNE_GOLD)
    fill_rect(c, 84, 104, 192, 110, GOLD)
    # Battlements / merlons
    for x in range(88, 190, 14):
        fill_rect(c, x, 98, x + 8, 108, OCHRE)
        fill_rect(c, x, 98, x + 8, 100, CREAM)
    # Iconic colonial watchtower (Garita)!
    fill_rect(c, 74, 88, 96, 126, ADOBE)
    fill_rect(c, 72, 84, 98, 89, OCHRE)
    draw_poly_fill(c, [(74, 84), (85, 68), (96, 84)], ROOF)
    draw_ellipse(c, 85, 67, 3, 3, GOLD)
    fill_rect(c, 81, 96, 89, 108, INK)
    # Colonial yellow/terracotta town buildings behind wall
    fill_rect(c, 106, 76, 142, 104, GOLD)
    draw_poly_fill(c, [(102, 76), (124, 60), (146, 76)], ROOF)
    fill_rect(c, 142, 66, 184, 104, ADOBE)
    draw_poly_fill(c, [(138, 66), (163, 48), (188, 66)], ROOF)
    # Arched colonial church belfry
    fill_rect(c, 152, 40, 174, 66, CREAM)
    draw_poly_fill(c, [(150, 40), (163, 28), (176, 40)], ROOF)
    draw_ellipse(c, 163, 50, 4, 6, INK)
    # Wooden balconies & arched stone doorway
    fill_rect(c, 114, 84, 134, 94, WOOD)
    fill_rect(c, 118, 128, 144, 154, INK)
    draw_ellipse(c, 131, 128, 13, 12, INK)
    # Lush magenta bougainvillea cascading over the golden wall!
    for bx, by, r in [(108, 78, 8), (118, 82, 7), (128, 76, 9), (138, 86, 6), (104, 88, 6), (178, 102, 8)]:
        draw_ellipse(c, bx, by, r, r - 1, PINK)
        draw_ellipse(c, bx - 2, by - 2, r // 2, r // 2, CRIMSON)
    # Brick courses & sunlit cobblestone ledge
    for y in range(152, 192, 10):
        draw_line(c, 0, y, 192, y, TERRACOTTA, 1)
    return snap_to_anime_palette(c)


def scene_05_tatacoa():
    """Desierto de la Tatacoa (Huila): fiery red-clay eroded canyon spires & candelabra cacti."""
    c = make_canvas(192, 192, ORANGE)
    draw_anime_sky(c, [PLUM, VIOLET, CORAL, ORANGE, AMBER], dither=True)
    # Twinkling early desert stars in upper dusk band
    for sx, sy in [(22, 14), (58, 22), (98, 12), (144, 18), (176, 26), (122, 34)]:
        set_px(c, sx, sy, WHITE)
    draw_sun(c, 100, 106, 22, CREAM, AMBER)
    # Distant mauve ridge
    draw_poly_fill(c, [(0, 118), (44, 100), (88, 112), (138, 96), (192, 114), (192, 140), (0, 140)], MAUVE)
    # Iconic sculpted red-ochre Tatacoa labyrinth mesas & eroded pillars
    draw_poly_fill(c, [(0, 192), (0, 116), (26, 94), (48, 94), (60, 126), (76, 122), (82, 144), (192, 144), (192, 192)], TERRACOTTA)
    draw_poly_fill(c, [(106, 148), (118, 90), (140, 88), (150, 114), (168, 98), (192, 98), (192, 192), (94, 192)], CRIMSON)
    # Sunlit ochre cliff striations
    for y in range(96, 178, 8):
        draw_line(c, 24, y, 48, y + 2, OCHRE, 2)
        draw_line(c, 118, y + 2, 142, y, ORANGE, 2)
    # Golden desert floor with layered shadows
    fill_rect(c, 0, 152, 192, 192, OCHRE)
    draw_poly_fill(c, [(0, 166), (74, 158), (132, 170), (192, 160), (192, 192), (0, 192)], DUNE_GOLD)
    draw_poly_fill(c, [(0, 178), (96, 174), (192, 182), (192, 192), (0, 192)], TERRACOTTA)

    # Candelabra cacti silhouettes
    def draw_cactus(cx, by, h):
        fill_rect(c, cx - 3, by - h, cx + 3, by, DEEP_GREEN)
        draw_line(c, cx - 1, by - h + 2, cx - 1, by, EMERALD, 1)
        arm_y = by - int(h * 0.58)
        fill_rect(c, cx - 12, arm_y, cx - 3, arm_y + 4, DEEP_GREEN)
        fill_rect(c, cx - 12, arm_y - 12, cx - 8, arm_y + 4, DEEP_GREEN)
        fill_rect(c, cx + 3, arm_y - 4, cx + 12, arm_y, DEEP_GREEN)
        fill_rect(c, cx + 8, arm_y - 16, cx + 12, arm_y, DEEP_GREEN)

    draw_cactus(38, 178, 42)
    draw_cactus(158, 182, 36)
    draw_cactus(88, 162, 18)
    return snap_to_anime_palette(c)


def scene_06_ciudad_perdida():
    """Ciudad Perdida (Sierra Nevada): mystical tiered Tayrona stone terraces & jungle mist."""
    c = make_canvas(192, 192, PALE_CYAN)
    draw_anime_sky(c, [DEEP_BLUE, ROYAL_BLUE, SKY_BLUE, PALE_CYAN], dither=True)
    draw_anime_cloud(c, 54, 34, 0.85, WHITE, PALE_CYAN, SKY_BLUE)
    draw_anime_cloud(c, 146, 46, 0.75, WHITE, PALE_CYAN, SKY_BLUE)
    # Towering Sierra Nevada misty blue peaks
    draw_poly_fill(c, [(0, 108), (38, 46), (86, 86), (128, 36), (174, 78), (192, 62), (192, 130), (0, 130)], ROYAL_BLUE)
    draw_poly_fill(c, [(128, 36), (144, 54), (128, 52), (118, 58)], WHITE)
    # Dense layered emerald jungle canopy
    for x in range(0, 192, 14):
        draw_ellipse(c, x + 7, 100 + (x % 3) * 4, 18, 14, DEEP_GREEN)
        draw_ellipse(c, x + 5, 96 + (x % 3) * 4, 12, 9, EMERALD)
    # Mist veil behind main terrace
    for x in range(0, 192, 24):
        draw_ellipse(c, x + 12, 118, 20, 6, PALE_CYAN)
    # Three iconic circular Tayrona stone terraces!
    terraces = [(96, 132, 46, 11), (56, 156, 44, 11), (138, 162, 46, 12), (96, 182, 74, 14)]
    for tx, ty, rx, ry in terraces:
        draw_ellipse(c, tx, ty + 7, rx, ry, DARK_ROCK)
        draw_ellipse(c, tx, ty + 3, rx, ry, GRANITE)
        draw_ellipse(c, tx, ty, rx - 3, ry - 2, STONE)
        draw_ellipse(c, tx, ty, rx - 8, ry - 4, MEADOW)
    # Mossy ancient stone stairway climbing between terraces
    draw_poly_fill(c, [(86, 132), (106, 132), (114, 192), (78, 192)], GRANITE)
    for y in range(136, 192, 6):
        draw_line(c, 82, y, 110, y, DARK_ROCK, 1)
        draw_line(c, 84, y - 1, 108, y - 1, STONE, 1)
    # Jungle vines/leaves framing corners
    for x, y, r in [(10, 126, 14), (24, 142, 12), (182, 126, 14), (170, 140, 12)]:
        draw_ellipse(c, x, y, r, r - 2, DEEP_GREEN)
        draw_ellipse(c, x, y - 2, r - 4, r - 5, LIME)
    return snap_to_anime_palette(c)


def scene_07_las_lajas():
    """Santuario de Las Lajas (Nariño): white Gothic cathedral over the arched canyon bridge."""
    c = make_canvas(192, 192, ROYAL_BLUE)
    draw_anime_sky(c, [PLUM, ROYAL_BLUE, SKY_BLUE, PALE_CYAN], dither=True)
    draw_anime_cloud(c, 96, 30, 0.9, WHITE, PALE_CYAN, SKY_BLUE)
    # Steep canyon rock walls flanking left & right
    draw_poly_fill(c, [(0, 48), (44, 62), (62, 120), (42, 192), (0, 192)], DARK_ROCK)
    draw_poly_fill(c, [(0, 48), (38, 60), (46, 98), (0, 92)], EMERALD)
    draw_poly_fill(c, [(192, 42), (144, 58), (132, 124), (150, 192), (192, 192)], DARK_ROCK)
    draw_poly_fill(c, [(192, 42), (152, 58), (144, 98), (192, 92)], EMERALD)
    # Glowing emerald Guáitara gorge river & waterfall mist below
    fill_rect(c, 42, 144, 150, 192, TURQ)
    for y in range(150, 192, 5):
        fill_rect(c, 50 + (y % 7) * 3, y, 134 - (y % 5) * 4, y + 2, AQUA)
    draw_ellipse(c, 96, 174, 34, 8, WHITE)
    # Iconic arched stone bridge spanning the chasm
    fill_rect(c, 34, 118, 158, 128, STONE)
    draw_poly_fill(c, [(34, 126), (158, 126), (158, 154), (140, 154), (124, 132), (68, 132), (52, 154), (34, 154)], LIMESTONE)
    draw_ellipse(c, 96, 156, 28, 22, DEEP_GREEN)  # river arch hollow
    draw_ellipse(c, 96, 162, 24, 16, TURQ)
    # Iconic Gothic white-and-stone cathedral with pointed spires!
    fill_rect(c, 64, 78, 128, 118, STONE)
    fill_rect(c, 74, 62, 118, 118, WHITE)
    # Main tall spire + side spires
    draw_poly_fill(c, [(86, 62), (96, 26), (106, 62)], WHITE)
    draw_poly_fill(c, [(64, 78), (72, 48), (80, 78)], LIMESTONE)
    draw_poly_fill(c, [(112, 78), (120, 48), (128, 78)], LIMESTONE)
    draw_line(c, 96, 22, 96, 28, GOLD, 1)
    draw_line(c, 94, 24, 98, 24, GOLD, 1)
    # Glowing stained-glass Gothic rose window & arches
    draw_ellipse(c, 96, 78, 8, 8, ROYAL_BLUE)
    draw_ellipse(c, 96, 78, 5, 5, AMBER)
    for wx in [74, 96, 118]:
        fill_rect(c, wx - 3, 96, wx + 3, 114, INK)
        draw_ellipse(c, wx, 96, 3, 3, GOLD)
    # Subtle golden light rays
    draw_line(c, 58, 18, 84, 58, CREAM, 1)
    draw_line(c, 134, 18, 108, 58, CREAM, 1)
    return snap_to_anime_palette(c)


def scene_08_punta_gallinas():
    """Punta Gallinas (La Guajira): sweeping golden dunes meeting turquoise Caribbean sea & lighthouse."""
    c = make_canvas(192, 192, SKY_BLUE)
    draw_anime_sky(c, [ROYAL_BLUE, SKY_BLUE, PALE_CYAN, WHITE], dither=True)
    draw_sun(c, 148, 44, 16, WHITE, CREAM)
    draw_anime_cloud(c, 52, 34, 0.9, WHITE, PALE_CYAN, SKY_BLUE)
    draw_anime_cloud(c, 108, 52, 0.65, WHITE, PALE_CYAN, SKY_BLUE)
    # Brilliant turquoise Caribbean sea horizon
    fill_rect(c, 0, 102, 192, 146, TURQ)
    fill_rect(c, 0, 102, 192, 112, ROYAL_BLUE)
    for y in range(114, 142, 4):
        fill_rect(c, 18 + (y % 5) * 8, y, 168 - (y % 4) * 9, y + 1, AQUA if y % 8 else WHITE)
    # Distant promontory cliff & white/red Punta Gallinas lighthouse!
    draw_poly_fill(c, [(126, 114), (144, 98), (192, 96), (192, 126), (126, 126)], OCHRE)
    fill_rect(c, 162, 74, 170, 99, WHITE)
    fill_rect(c, 162, 80, 170, 86, CRIMSON)
    fill_rect(c, 162, 91, 170, 96, CRIMSON)
    fill_rect(c, 160, 70, 172, 74, INK)
    set_px(c, 166, 68, GOLD)
    # Sweeping golden desert dunes cascading into the sea!
    draw_poly_fill(c, [(0, 134), (48, 112), (96, 126), (138, 148), (192, 136), (192, 192), (0, 192)], DUNE_GOLD)
    draw_poly_fill(c, [(0, 134), (48, 112), (66, 138), (0, 162)], CREAM)
    draw_poly_fill(c, [(48, 112), (96, 126), (124, 192), (56, 192)], ORANGE)
    draw_poly_fill(c, [(0, 166), (82, 148), (142, 176), (192, 162), (192, 192), (0, 192)], OCHRE)
    draw_poly_fill(c, [(0, 180), (112, 170), (192, 182), (192, 192), (0, 192)], TERRACOTTA)
    # Crisp wind ripples & soaring seabirds
    draw_bird(c, 36, 64, INK)
    draw_bird(c, 46, 58, INK)
    draw_bird(c, 118, 30, INK)
    return snap_to_anime_palette(c)


def scene_09_nevado_ruiz():
    """Nevado del Ruiz (Caldas/Tolima): massive glacier dome with pink alpenglow & snowflakes."""
    c = make_canvas(192, 192, DEEP_BLUE)
    draw_anime_sky(c, [PLUM, VIOLET, ROYAL_BLUE, SKY_BLUE, PINK], dither=True)
    # Faint crisp high-altitude stars
    for sx, sy in [(18, 16), (48, 28), (82, 14), (126, 22), (168, 18), (148, 42)]:
        set_px(c, sx, sy, WHITE)
    # Distant misty Andean range
    draw_poly_fill(c, [(0, 128), (32, 92), (72, 112), (124, 88), (192, 118), (192, 160), (0, 160)], MAUVE)
    # Massive Nevado del Ruiz volcanic dome!
    draw_poly_fill(c, [(16, 154), (58, 86), (82, 58), (118, 56), (142, 86), (184, 154)], DARK_ROCK)
    # Snow-capped glacier crown with warm pink alpenglow highlight!
    draw_poly_fill(c, [(46, 108), (64, 78), (82, 58), (118, 56), (138, 84), (148, 110),
                       (128, 98), (110, 114), (92, 96), (72, 112)], STONE)
    draw_poly_fill(c, [(64, 78), (82, 58), (118, 56), (126, 70), (104, 84), (82, 74)], WHITE)
    draw_poly_fill(c, [(106, 57), (118, 56), (138, 84), (128, 90), (112, 74)], CREAM)
    draw_poly_fill(c, [(118, 56), (128, 68), (138, 84), (124, 80)], PINK)
    # Subtle fumarole steam plume from crater
    draw_ellipse(c, 100, 46, 14, 6, PALE_CYAN)
    draw_ellipse(c, 110, 38, 18, 7, WHITE)
    draw_ellipse(c, 124, 30, 12, 5, CREAM)
    # Volcanic páramo foreground with frailejones!
    draw_poly_fill(c, [(0, 148), (64, 134), (128, 148), (192, 136), (192, 192), (0, 192)], DEEP_GREEN)
    draw_poly_fill(c, [(0, 166), (96, 156), (192, 168), (192, 192), (0, 192)], OCHRE)
    for fx, fh in [(26, 20), (48, 16), (144, 22), (168, 18)]:
        fill_rect(c, fx - 2, 178 - fh, fx + 2, 180, WOOD)
        draw_ellipse(c, fx, 178 - fh, 7, 5, STONE)
        draw_ellipse(c, fx, 176 - fh, 4, 3, GOLD)
    # Drifting anime snowflakes
    for sx, sy in [(24, 58), (62, 42), (154, 68), (40, 102), (164, 108), (88, 122), (122, 136), (14, 132), (178, 52)]:
        set_px(c, sx, sy, WHITE)
    return snap_to_anime_palette(c)


def scene_10_barichara():
    """Barichara (Santander): golden adobe colonial street, terracotta roofs & cathedral dome."""
    c = make_canvas(192, 192, AMBER)
    draw_anime_sky(c, [ROYAL_BLUE, SKY_BLUE, CREAM, AMBER], dither=True)
    draw_sun(c, 144, 48, 16, WHITE, CREAM)
    draw_anime_cloud(c, 48, 36, 0.9, WHITE, CREAM, PALE_CYAN)
    # Suárez canyon ridge behind town
    draw_poly_fill(c, [(0, 122), (56, 98), (118, 108), (192, 86), (192, 140), (0, 140)], EMERALD)
    # Warm golden sandstone Cathedral of the Immaculate Conception!
    fill_rect(c, 66, 74, 126, 130, OCHRE)
    fill_rect(c, 82, 60, 110, 130, DUNE_GOLD)
    draw_ellipse(c, 96, 62, 14, 12, ROOF)
    fill_rect(c, 94, 44, 98, 52, GOLD)
    # Twin bell towers
    fill_rect(c, 68, 54, 82, 88, OCHRE)
    fill_rect(c, 110, 54, 124, 88, OCHRE)
    draw_poly_fill(c, [(66, 54), (75, 42), (84, 54)], ROOF)
    draw_poly_fill(c, [(108, 54), (117, 42), (126, 54)], ROOF)
    fill_rect(c, 73, 62, 77, 70, INK)
    fill_rect(c, 115, 62, 119, 70, INK)
    fill_rect(c, 90, 94, 102, 122, INK)
    draw_ellipse(c, 96, 94, 6, 6, INK)
    # Iconic whitewashed colonial houses with terracotta roofs sloping down street
    fill_rect(c, 0, 88, 62, 154, ADOBE)
    draw_poly_fill(c, [(0, 88), (64, 88), (56, 68), (0, 68)], ROOF)
    fill_rect(c, 130, 92, 192, 158, WHITE)
    draw_poly_fill(c, [(128, 92), (192, 92), (192, 72), (136, 72)], ROOF)
    # Wooden shutters & balconies
    for wx in [14, 38, 144, 168]:
        fill_rect(c, wx, 106, wx + 12, 126, WOOD)
        fill_rect(c, wx + 2, 108, wx + 10, 124, DEEP_GREEN)
        fill_rect(c, wx - 2, 126, wx + 14, 130, WOOD)
    # Sloping Barichara sandstone cobblestone street converging toward cathedral
    draw_poly_fill(c, [(0, 154), (62, 130), (130, 130), (192, 158), (192, 192), (0, 192)], DUNE_GOLD)
    for y in range(134, 192, 8):
        draw_line(c, 0, y, 192, y, TERRACOTTA, 1)
    for dx in range(-4, 5):
        draw_line(c, 96 + dx * 6, 130, 96 + dx * 24, 192, OCHRE, 1)
    # Golden bougainvillea / palm accent
    draw_ellipse(c, 58, 122, 8, 6, PINK)
    draw_ellipse(c, 136, 128, 7, 5, CRIMSON)
    return snap_to_anime_palette(c)


SCENES = [
    ("01_cano_cristales", scene_01_cano_cristales),
    ("02_piedra_penol", scene_02_penol),
    ("03_valle_cocora", scene_03_cocora),
    ("04_cartagena", scene_04_cartagena),
    ("05_tatacoa", scene_05_tatacoa),
    ("06_ciudad_perdida", scene_06_ciudad_perdida),
    ("07_las_lajas", scene_07_las_lajas),
    ("08_punta_gallinas", scene_08_punta_gallinas),
    ("09_nevado_ruiz", scene_09_nevado_ruiz),
    ("10_barichara", scene_10_barichara),
]


# ---------------------------------------------------------------------------
# Framing & Platform Quantizers for Colombian Landscapes
# ---------------------------------------------------------------------------
def build_colonial_frame_256x224(scene192):
    """Wrap 192x192 anime scene centered in 256x224 with colonial/Andean frame."""
    c = make_canvas(256, 224, DARK_ROCK)
    # Side carved wooden colonial pillars (0..31 and 224..255)
    for side_x in (0, 224):
        fill_rect(c, side_x, 0, side_x + 32, 224, WOOD)
        fill_rect(c, side_x + 4, 0, side_x + 28, 224, DARK_ROCK)
        # Subtle inner trim pillar
        fill_rect(c, side_x + 14, 0, side_x + 18, 224, GOLD)
        # Wayuu / Andean stepped diamond motifs along pillars
        for y in range(20, 204, 24):
            cx = side_x + 16
            draw_poly_fill(c, [(cx, y - 6), (cx + 7, y), (cx, y + 6), (cx - 7, y)], GOLD)
            draw_poly_fill(c, [(cx, y - 3), (cx + 3, y), (cx, y + 3), (cx - 3, y)], CRIMSON)
    # Top HUD banner strip (0..15)
    fill_rect(c, 0, 0, 256, 16, INK)
    fill_rect(c, 0, 14, 256, 16, GOLD)
    # Bottom cobblestone ground strip (204..223 -> GROUND_Y = 204!)
    fill_rect(c, 0, 204, 256, 224, WOOD)
    fill_rect(c, 0, 204, 256, 206, GOLD)
    for y in range(208, 224, 8):
        for x in range((y // 8 % 2) * 8, 256, 16):
            fill_rect(c, x + 1, y, x + 15, y + 7, TERRACOTTA)
    # Paste centered 192x192 anime Colombian landscape (x=32..223, y=16..203)
    for y in range(188):
        src = scene192[y]
        dst = c[16 + y]
        for x in range(192):
            dst[32 + x] = src[x]
    # Crisp thin inner border
    fill_rect(c, 31, 16, 32, 204, GOLD)
    fill_rect(c, 224, 16, 225, 204, GOLD)
    return c


def quantize_blocks_4colors(canvas, block=16):
    """Quantize each 16x16 block to at most 4 distinct colors (SNES-friendly block quant)."""
    h = len(canvas)
    w = len(canvas[0])
    out = [row[:] for row in canvas]
    for by in range(0, h, block):
        for bx in range(0, w, block):
            counts = {}
            for y in range(by, min(h, by + block)):
                for x in range(bx, min(w, bx + block)):
                    col = canvas[y][x]
                    counts[col] = counts.get(col, 0) + 1
            if len(counts) <= 4:
                continue
            top = [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:4]]
            for y in range(by, min(h, by + block)):
                for x in range(bx, min(w, bx + block)):
                    out[y][x] = nearest_color(canvas[y][x], top)
    return out


def pack_snes_bg_under_240_tiles(canvas, target_tiles=230):
    """Simplify palette/repeated flat patches so make_snes_background_header stays <= 256 8x8 tiles."""
    h = len(canvas)
    w = len(canvas[0])

    def count_unique(img, pal_bits):
        seen = set()
        for ty in range(0, h, 8):
            for tx in range(0, w, 8):
                tile = tuple(
                    tuple(v & pal_bits for v in img[ty + dy][tx + dx])
                    for dy in range(8) for dx in range(8)
                )
                seen.add(tile)
        return len(seen)

    # First try gentle 16-color global reduction from ANIME_PAL, then snap similar 8x8 tiles!
    counts = {}
    for row in canvas:
        for col in row:
            counts[col] = counts.get(col, 0) + 1
    pal16 = [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:16]]
    mapped = [[nearest_color(col, pal16) for col in row] for row in canvas]

    # Greedy tile deduplication by exact frequency until <= target_tiles unique 8x8 tiles
    tiles = []
    tile_counts = {}
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            t = tuple(mapped[ty + dy][tx + dx] for dy in range(8) for dx in range(8))
            tiles.append((tx, ty, t))
            tile_counts[t] = tile_counts.get(t, 0) + 1

    if len(tile_counts) > target_tiles:
        # Keep the top target_tiles most representative tiles (weighted by frequency + variance)
        def score_tile(item):
            t, cnt = item
            uniq = len(set(t))
            return (cnt * 2 + uniq * 18)

        keep = [t for t, _ in sorted(tile_counts.items(), key=score_tile, reverse=True)[:target_tiles]]
        # Always preserve solid INK, GOLD, and WOOD tiles for frame integrity
        remap = {}
        keep_set = set(keep)
        for t in tile_counts:
            if t in keep_set:
                remap[t] = t
            else:
                # Compare full 8x8 tile RGB distance so cloud/waterfall tiles never map to ink!
                best_t = min(
                    keep,
                    key=lambda k: sum(color_dist2(t[i], k[i]) for i in range(64)),
                )
                remap[t] = best_t
        out = [row[:] for row in mapped]
        for tx, ty, t in tiles:
            rt = remap[t]
            for dy in range(8):
                base = dy * 8
                for dx in range(8):
                    out[ty + dy][tx + dx] = rt[base + dx]
        return out
    return mapped


def build_desktop_320x240(framed256):
    """Center crisp 256x224 colonial canvas inside 320x240 with ornate carved wing borders."""
    c = make_canvas(320, 240, INK)
    for x0 in (0, 288):
        fill_rect(c, x0, 0, x0 + 32, 240, WOOD)
        fill_rect(c, x0 + 2, 0, x0 + 30, 240, DARK_ROCK)
        fill_rect(c, x0 + 14, 0, x0 + 18, 240, GOLD)
        for y in range(16, 232, 28):
            cx = x0 + 16
            draw_poly_fill(c, [(cx, y - 8), (cx + 8, y), (cx, y + 8), (cx - 8, y)], GOLD)
            draw_poly_fill(c, [(cx, y - 4), (cx + 4, y), (cx, y + 4), (cx - 4, y)], ROYAL_BLUE if (y // 28) % 2 else CRIMSON)
    # Top and bottom 8px ornate caps
    fill_rect(c, 32, 0, 288, 8, INK)
    fill_rect(c, 32, 6, 288, 8, GOLD)
    fill_rect(c, 32, 232, 288, 240, WOOD)
    fill_rect(c, 32, 232, 288, 234, GOLD)
    # Copy 256x224 at (32, 8)
    for y in range(224):
        src = framed256[y]
        dst = c[8 + y]
        for x in range(256):
            dst[32 + x] = src[x]
    return c


def to_gb_dithered(canvas, tw=160, th=144):
    """Convert canvas to 160x144 4-tone monochrome DMG with ordered Bayer 4x4 dithering."""
    src = resize_nn(canvas, tw, th)
    out = make_canvas(tw, th, GB0[:3])
    for y in range(th):
        for x in range(tw):
            r, g, b = src[y][x]
            lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
            # Ordered dithering spread
            v = lum * 3.0 + ((BAYER4[y & 3][x & 3] + 0.5) / 16.0 - 0.5) * 0.85
            idx = clamp_int(int(round(v)), 0, 3)
            # Invert: idx 0 = darkest GB3, idx 3 = lightest GB0
            out[y][x] = GB_TONES[3 - idx][:3]
    return out


def to_ngpc_2bpp(canvas, tw=160, th=152):
    """Convert canvas to 160x152 strict 2bpp per 8x8 tile (<= 3 opaque + 1 shared bg)."""
    src = resize_nn(canvas, tw, th)
    out = [row[:] for row in src]
    # Pick 1 shared sky/base color + up to 3 foreground colors per 8x8 block
    bg_counts = {}
    for row in src[:40]:
        for col in row:
            bg_counts[col] = bg_counts.get(col, 0) + 1
    shared_bg = max(bg_counts, key=bg_counts.get)
    for ty in range(0, th, 8):
        for tx in range(0, tw, 8):
            counts = {}
            for y in range(ty, min(th, ty + 8)):
                for x in range(tx, min(tw, tx + 8)):
                    col = src[y][x]
                    if col != shared_bg:
                        counts[col] = counts.get(col, 0) + 1
            top = [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:3]] + [shared_bg]
            for y in range(ty, min(th, ty + 8)):
                for x in range(tx, min(tw, tx + 8)):
                    out[y][x] = nearest_color(src[y][x], top)
    return out


# ---------------------------------------------------------------------------
# 16x16 Unified-Palette Pixel Art Sprites
# ---------------------------------------------------------------------------
def ascii_to_rows(art, pal):
    assert len(art) == 16 and all(len(r) == 16 for r in art), f"Sprite must be 16x16, got {len(art)}x{len(art[0])}"
    return [[pal[ch] for ch in row] for row in art]


def check_2bpp_quadrants(name, rows):
    for qy in (0, 8):
        for qx in (0, 8):
            colors = {rows[y][x][:3] for y in range(qy, qy + 8) for x in range(qx, qx + 8) if rows[y][x][3] >= 128}
            if len(colors) > 3:
                raise ValueError(f"2bpp violation in {name} at ({qx},{qy}): {len(colors)} colors {colors}")


def make_sprite_ascii():
    s = {}
    # Adventurer cat with red scarf & golden hat band (facing right, 4 walk frames)
    s["cat_walk_0"] = [
        "....K..K..K.....",
        "...KOKKOYKOK....",
        "...KOWOOOOOK....",
        "...KOOOOOOOK.K..",
        "...KOWKOWKOK.OK.",
        "...KOOOOOWOK.OK.",
        "..KRRRRRRRRK.DK.",
        ".KRKOOOOOOK.KDK.",
        ".K.KOOWWWOOKDK..",
        "...KOOOOOOODK...",
        "...KOODDKOOK....",
        "...KDK...KDK....",
        "..KDK.....KDK...",
        "..KEK.....KEK...",
        "..KKK.....KKK...",
        "................",
    ]
    s["cat_walk_1"] = [
        "................",
        "....K..K..K.....",
        "...KOKKOYKOK....",
        "...KOWOOOOOK....",
        "...KOOOOOOOK..K.",
        "...KOWKOWKOK.OK.",
        "...KOOOOOWOK.OK.",
        "..KRRRRRRRRK.DK.",
        "..KKOOOOOOKKDK..",
        "...KOOWWWOODK...",
        "...KOOOOOOOK....",
        "...KODK.KODK....",
        "...KDK...KDK....",
        "...KEK...KEK...",
        "...KKK...KKK...",
        "................",
    ]
    s["cat_walk_2"] = [
        "....K..K..K.....",
        "...KOKKOYKOK....",
        "...KOWOOOOOK....",
        "...KOOOOOOOK.K..",
        "...KOWKOWKOK.OK.",
        "...KOOOOOWOK.OK.",
        "..KRRRRRRRRK.DK.",
        "...KOOOOOOKKKDK.",
        "..KKOOWWWOOKDK..",
        "...KOOOOOOOK....",
        "....KOODKODK....",
        "....KDK..KDK....",
        "...KEK...KEK....",
        "...KKK...KKK....",
        "................",
        "................",
    ]
    s["cat_walk_3"] = [
        "................",
        "....K..K..K.....",
        "...KOKKOYKOK....",
        "...KOWOOOOOK.K..",
        "...KOOOOOOOKOK..",
        "...KOWKOWKOKDK..",
        "...KOOOOOWOKDK..",
        "..KRRRRRRRRKDK..",
        "...KOOOOOOKDK...",
        "...KOOWWWOOK....",
        "...KOOOOOOOK....",
        "...KDK...KDK....",
        "...KEK...KEK....",
        "...KKK...KKK....",
        "................",
        "................",
    ]
    # Cat looking up firing harpoon!
    s["cat_shoot"] = [
        ".......KYK......",
        "....K..KKK..K...",
        "...KOK.KWK.KOK..",
        "...KOWKOYKWOK...",
        "...KOOOWWOOOK...",
        "...KOOOKWKOOK...",
        "...KOOOOOOOOK...",
        "..KRRRRRRRRRRK..",
        "..KDKOOOOOOKDK..",
        "...KOOWWWOOK....",
        "...KOOOOOOOK....",
        "...KDK...KDK....",
        "...KDK...KDK....",
        "...KEK...KEK....",
        "...KKK...KKK....",
        "................",
    ]
    # Cat climbing ladder (back view, 2 frames)
    s["cat_climb_0"] = [
        "....K......K....",
        "...KOKKYYKKOK...",
        "...KOOOKKOOOK...",
        "..KOOOOOOOOOOK..",
        "..KDKOODDDOOK...",
        "..K.KRRRRRRK....",
        "....KOODDOOK.K..",
        "...KOOODDDOOKDK.",
        "...KDKOODDOO.KK.",
        "...KK.KOOODK....",
        "......KDK.KDK...",
        ".....KEK..KDK...",
        ".....KKK..KEK...",
        "..........KKK...",
        "................",
        "................",
    ]
    s["cat_climb_1"] = [
        "....K......K....",
        "...KOKKYYKKOK...",
        "...KOOOKKOOOK...",
        "..KOOOOOOOOOOK..",
        "...KOODDDDOOKDK.",
        "....KRRRRRRK.K..",
        "..K.KOODDOOK....",
        ".KDKOOODDDOOK...",
        ".KK.OODDOOKDK...",
        "....KDOOOK.KK...",
        "...KDK.KDK......",
        "...KDK..KEK.....",
        "...KEK..KKK.....",
        "...KKK..........",
        "................",
        "................",
    ]
    # Celebration pose!
    s["cat_cheer"] = [
        "..K..K.YY.K..K..",
        ".KDKOKKOYKOKKDK.",
        "..KKOWOOOOOKKK..",
        "...KOOOKOOOK....",
        "...KOOWKOWOK....",
        "...KOOOOWOOK....",
        "..KRRRRRRRRRK...",
        "...KOOWWWOOK.K..",
        "...KOOOOOOOKOK..",
        "...KODK..KODDK..",
        "...KDK....KDK...",
        "..KEK......KEK..",
        "..KKK......KKK..",
        "................",
        "................",
        "................",
    ]
    # Hurt / startled bristled fur!
    s["cat_hurt"] = [
        "..K.K..KK..K.K..",
        ".KOOOKOOOOOKOK..",
        "..KWKOWOWOKWKK..",
        ".KOWOOWKWOOWOK..",
        "..KOOOWWWOOOK...",
        ".KDRRROOORRRDK..",
        ".K.KOWWWWWOK.K..",
        "...KOOOOOOOK....",
        "..KDK.K..K.KDK..",
        "..KK..KDK..KK...",
        ".....KE.EK......",
        ".....KK.KK......",
        "................",
        "................",
        "................",
        "................",
    ]
    # Harpoon tip (silver spearhead + gold collar + rope tail)
    s["harpoon_tip"] = [
        ".......KK.......",
        "......KWWK......",
        ".....KWLWLK.....",
        "....KWLLLLWK....",
        "...KWLLKKLLWK...",
        "..KWLLK..KLLWK..",
        "...KKKYKKYKKK...",
        ".....KYYYYK.....",
        "......KSSK......",
        "......KYSK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
    ]
    # Vertical rope segment (tiling seamlessly!)
    s["harpoon_seg"] = [
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
    ]
    # Anchored ceiling hook claw!
    s["harpoon_hook"] = [
        "..KKK.KWWK.KKK..",
        ".KWLLKKWWKKLLWK.",
        ".KLWK.KLLK.KWLK.",
        "..KK..KLLK..KK..",
        "......KYYK......",
        ".....KYYYYK.....",
        "......KYYK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
        "......KYSK......",
        "......KSYK......",
    ]
    # 4 sizes of BounceBall with unique internal emblems for crisp monochrome GB readability!
    s["ball_xl"] = [
        ".....KKKKKK.....",
        "...KKRRRRRRKK...",
        "..KRWWRRRRRRRK..",
        ".KRRWWWRRRRRRRK.",
        ".KRRRRRRRRRMRRK.",
        "KRRRRRYYYYRRRRRK",
        "KRRRRYYWWYYRRRRK",
        "KRRRRYWWWWYRRMRK",
        "KRRRRYWWWWYRRMRK",
        "KRRRRYYWWYYRMMRK",
        "KRRRRRYYYYRRMMRK",
        ".KRRRRRRRRRMMRK.",
        ".KMRRRRRRRMMMMK.",
        "..KMMRRRRMMMMK..",
        "...KKMMMMMMKK...",
        ".....KKKKKK.....",
    ]
    s["ball_lg"] = [
        "................",
        ".....KKKKKK.....",
        "...KKGGGGGGKK...",
        "..KGWGGGGGGRGK..",
        ".KGWWGGGGGGGGG..",
        ".KGGGGGGYGGGGG..",
        ".KGGGGGYWYGGGG..",
        ".KGGGGYWWWYGGG..",
        ".KGGGGGYWYGGGG..",
        ".KGGGGGGYGGGGG..",
        "..KGGGGGGGGGG...",
        "..KGGGGGGGGGG...",
        "...KKGGGGGGKK...",
        ".....KKKKKK.....",
        "................",
        "................",
    ]
    s["ball_md"] = [
        "................",
        "................",
        "................",
        "......KKKK......",
        "....KKBBBBKK....",
        "...KBWWBBBBBK...",
        "...KBWBBBBBNK...",
        "...KBBBBBBBNK...",
        "...KBBBBNNBNK...",
        "...KBBBNNNNNK...",
        "....KKNNNNKK....",
        "......KKKK......",
        "................",
        "................",
        "................",
        "................",
    ]
    s["ball_sm"] = [
        "................",
        "................",
        "................",
        "................",
        "................",
        "......KKKK......",
        ".....KPWWPK.....",
        ".....KPPPPK.....",
        ".....KPPMPK.....",
        ".....KPMMPK.....",
        "......KKKK......",
        "................",
        "................",
        "................",
        "................",
        "................",
    ]
    s["ball_pop"] = [
        ".......KK.......",
        "..K...KWWK...K..",
        ".KWK..KYYK..KWK.",
        "..KWK.K..K.KWK..",
        "...K..K..K..K...",
        "......K..K......",
        "KKK...K..K...KKK",
        "WYYK........KYYW",
        "KYYK........KYYK",
        "KKK...K..K...KKK",
        "...K..K..K..K...",
        "..KWK.K..K.KWK..",
        ".KWK..KYYK..KWK.",
        "..K...KWWK...K..",
        ".......KK.......",
        "................",
    ]
    # Power-ups
    s["pwr_double"] = [
        "................",
        "...KKK....KKK...",
        "..KYYYK..KYYYK..",
        ".KYWWYYKKYYWWYK.",
        ".KYYYYYYYYYYYYK.",
        ".KYYYYK..KYYYYK.",
        "..KKK.K..K.KKK..",
        "....K.KYYK.K....",
        "....K.KWWK.K....",
        "....K.KYYK.K....",
        "...KWWK..KWWK...",
        "...KLLK..KLLK...",
        "...KLLK..KLLK...",
        "...KYYK..KYYK...",
        "....KK....KK....",
        "................",
    ]
    s["pwr_hook"] = [
        "................",
        "......KKKK......",
        "..KK.KWWWWK.KK..",
        ".KWKKWLLLLWKKWK.",
        ".KWLKLLKKLLKLWK.",
        "..KK.KYYYYK.KK..",
        ".....KYYYYK.....",
        "....KKKYYKKK....",
        "...KRRRRRRRRK...",
        "...KRWWWWWWK....",
        "...KRRRRRRRRK...",
        "....KSS..SSK....",
        "....KYS..SYK....",
        "....KSS..SSK....",
        ".....KK..KK.....",
        "................",
    ]
    s["pwr_clock"] = [
        "................",
        "...KKKKKKKKKK...",
        "..KYYYYYYYYYYK..",
        "..KWWWWWWWWWWK..",
        "...KBBBBBBBBK...",
        "....KBBWWBBK....",
        ".....KBBBBK.....",
        "......KYYK......",
        ".....KYYYYK.....",
        "....KYWWWWYK....",
        "...KYYYYYYYYK...",
        "..KYYWWWWWWYYK..",
        "..KYYYYYYYYYYK..",
        "..KDDDDDDDDDDK..",
        "...KKKKKKKKKK...",
        "................",
    ]
    # Iconic Colombian Sombrero Vueltiao shield power-up!
    s["pwr_shield"] = [
        "................",
        "................",
        "......KKKK......",
        ".....KWWWWK.....",
        "....KWWKKWWK....",
        "....KWWKKWWK....",
        "..KKKKKKKKKKKK..",
        ".KWWKKWWKKWWKKK.",
        "KWWKKWWKKWWKKWWK",
        "KKWWKKWWKKWWKKWK",
        "KWWKKKKKKKKKKWWK",
        ".KWWKKWWKKWWKKK.",
        "..KKKKKKKKKKKK..",
        "................",
        "................",
        "................",
    ]
    # SNES & Desktop environment overlay sprites
    s["plat_solid"] = [
        "KKKKKKKKKKKKKKKK",
        "KYYYYYYYYYYYYYYK",
        "KSSSWSSSWSSSWSSK",
        "KSSSSSSSSSSSSSSK",
        "KEEEEEEEEEEEEEEK",
        "KEESEEESEEESEEEK",
        "KEEEEEEEEEEEEEEK",
        "KDDDDDDDDDDDDDDK",
        "KKKKKKKKKKKKKKKK",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
        "................",
    ]
    s["block_break"] = [
        "KKKKKKKKKKKKKKKK",
        "KWWBBBBBBBBBBBKK",
        "KWBBLLLLLLLLBBEK",
        "KBBLBBWWWWBBLBEK",
        "KBBLBWWBBWBBLBEK",
        "KBBLBWBKBBWBLBEK",
        "KBBLBWBKBBWBLBEK",
        "KBBLBWBKKBWBLBEK",
        "KBBLBBWWWWBBLBEK",
        "KBBLBBBBBKKBLBEK",
        "KBBLBBBBKBBBLBEK",
        "KBBLBBBBBBBBLBEK",
        "KBBLLLLLLLLLLBEK",
        "KBBBBBBBBBBBBBEK",
        "KEEEEEEEEEEEEEEK",
        "KKKKKKKKKKKKKKKK",
    ]
    s["ladder"] = [
        "..KSSK....KSSK..",
        "..KYSK....KYSK..",
        "..KSSK....KSSK..",
        "KKKYYKKKKKKYYKKK",
        "KSSSSYYYYYYSSSSK",
        "KEEEEEEEEEEEEEEK",
        "..KSSK....KSSK..",
        "..KYSK....KYSK..",
        "..KSSK....KSSK..",
        "..KYSK....KYSK..",
        "..KSSK....KSSK..",
        "KKKYYKKKKKKYYKKK",
        "KSSSSYYYYYYSSSSK",
        "KEEEEEEEEEEEEEEK",
        "..KSSK....KSSK..",
        "..KYSK....KYSK..",
    ]
    s["shield_aura"] = [
        "....KYYYYYYK....",
        "..KYW......WYK..",
        ".KY..........YK.",
        ".YW..........WY.",
        "K..............K",
        "Y..............Y",
        "Y..............Y",
        "Y..............Y",
        "Y..............Y",
        "Y..............Y",
        "K..............K",
        ".YW..........WY.",
        ".KY..........YK.",
        "..KYW......WYK..",
        "....KYYYYYYK....",
        "................",
    ]
    # Fix small pixel typos cleanly: make ball_lg symmetric!
    s["ball_lg"] = [
        "................",
        ".....KKKKKK.....",
        "...KKGGGGGGKK...",
        "..KGWGGGGGGGGK..",
        ".KGWWGGGGGGGGGK.",
        ".KGGGGGGYGGGGGK.",
        ".KGGGGGYWYGGGGK.",
        ".KGGGGYWWWYGGGK.",
        ".KGGGGGYWYGGGGK.",
        ".KGGGGGGYGGGGGK.",
        ".KGGGGGGGGGGEGK.",
        "..KGGGGGGGGGEK..",
        "...KKGEEEEGKK...",
        ".....KKKKKK.....",
        "................",
        "................",
    ]
    # Ensure exact 16-char rows
    for k, rows in s.items():
        s[k] = [r.ljust(16, ".")[:16] for r in rows]
    return s


# Clean strict 2bpp NGPC color mapping per sprite group
NGPC_PAL_MAPS = {
    "ball_xl": {".": T, "K": (24, 18, 36, 255), "R": (224, 48, 64, 255), "M": (224, 48, 64, 255), "W": (248, 208, 64, 255), "Y": (248, 208, 64, 255)},
    "ball_lg": {".": T, "K": (24, 18, 36, 255), "G": (52, 188, 104, 255), "E": (52, 188, 104, 255), "W": (248, 240, 224, 255), "Y": (248, 240, 224, 255)},
    "ball_md": {".": T, "K": (24, 18, 36, 255), "B": (56, 176, 232, 255), "N": (56, 176, 232, 255), "W": (248, 240, 224, 255)},
    "ball_sm": {".": T, "K": (24, 18, 36, 255), "P": (224, 88, 176, 255), "M": (224, 88, 176, 255), "W": (248, 240, 224, 255)},
    "ball_pop": {".": T, "K": (24, 18, 36, 255), "Y": (248, 208, 64, 255), "W": (248, 240, 224, 255)},
    "harpoon_tip": {".": T, "K": (24, 18, 36, 255), "W": (248, 240, 224, 255), "L": (168, 188, 212, 255), "Y": (248, 240, 224, 255), "S": (168, 188, 212, 255)},
    "harpoon_seg": {".": T, "K": (24, 18, 36, 255), "Y": (248, 208, 64, 255), "S": (204, 158, 96, 255)},
    "harpoon_hook": {".": T, "K": (24, 18, 36, 255), "W": (248, 240, 224, 255), "L": (168, 188, 212, 255), "Y": (248, 240, 224, 255), "S": (168, 188, 212, 255)},
    "pwr_double": {".": T, "K": (24, 18, 36, 255), "Y": (248, 208, 64, 255), "W": (248, 240, 224, 255), "L": (248, 208, 64, 255)},
    "pwr_hook": {".": T, "K": (24, 18, 36, 255), "W": (248, 240, 224, 255), "L": (248, 240, 224, 255), "Y": (224, 48, 64, 255), "R": (224, 48, 64, 255), "S": (248, 240, 224, 255)},
    "pwr_clock": {".": T, "K": (24, 18, 36, 255), "Y": (248, 208, 64, 255), "D": (248, 208, 64, 255), "W": (56, 176, 232, 255), "B": (56, 176, 232, 255)},
    "pwr_shield": {".": T, "K": (24, 18, 36, 255), "W": (248, 240, 224, 255)},
}


def enforce_sprite_2bpp(rows):
    """Guarantee every 8x8 quadrant has <= 3 opaque colors."""
    out = [r[:] for r in rows]
    for qy in (0, 8):
        for qx in (0, 8):
            counts = {}
            for y in range(qy, qy + 8):
                for x in range(qx, qx + 8):
                    p = out[y][x]
                    if p[3] >= 128:
                        counts[p[:3]] = counts.get(p[:3], 0) + 1
            if len(counts) > 3:
                top = [k for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:3]]
                for y in range(qy, qy + 8):
                    for x in range(qx, qx + 8):
                        p = out[y][x]
                        if p[3] >= 128 and p[:3] not in top:
                            c = nearest_color(p[:3], top)
                            out[y][x] = (c[0], c[1], c[2], 255)
    return out


# ---------------------------------------------------------------------------
# Compact 16x16 Tilesets & Tiled JSON/TSJ Maps for GB & NGPC (<= 14 tiles!)
# ---------------------------------------------------------------------------
def build_tileset(is_gb: bool):
    """14 compact 16x16 tiles with aggressive 8x8 reuse so GB stays well under 256 VRAM tiles.

    Meta IDs (1-based in Tiled & map_set):
      1: plain sky
      2: border wall stone (solid)
      3: cobblestone ground (solid)
      4: elevated solid platform
      5: wooden ladder
      6: breakable crystal block
      7: harpoon rope segment
      8: anchored hook rope segment
      9: mountain / peak accent
      10: rainbow river / sea stripe
      11: colonial arch / stone terrace
      12: desert mesa / cactus accent
      13: wax palm crown accent
      14: anime cloud puff
    """
    if is_gb:
        C0, C1, C2, C3 = GB0, GB1, GB2, GB3
        SKY, WALL, W_HI, GND, G_HI, PLAT, P_HI, LAD, BRK, B_HI, ROPE, HOOK, MTN, WAT, ARCH, MESA, PALM, CLD = (
            C0, C2, C1, C3, C2, C2, C1, C2, C1, C0, C3, C2, C2, C1, C2, C2, C3, C0
        )
        ACC = C1
        INK_C = C3
    else:
        SKY = (88, 176, 248, 255)
        WALL = (132, 84, 56, 255)
        W_HI = (204, 158, 96, 255)
        GND = (120, 72, 44, 255)
        G_HI = (224, 180, 120, 255)
        PLAT = (184, 124, 76, 255)
        P_HI = (248, 208, 64, 255)
        LAD = (156, 100, 52, 255)
        BRK = (56, 176, 232, 255)
        B_HI = (248, 246, 232, 255)
        ROPE = (248, 208, 64, 255)
        HOOK = (224, 48, 64, 255)
        MTN = (52, 136, 96, 255)
        WAT = (224, 88, 176, 255)
        ARCH = (240, 208, 136, 255)
        MESA = (216, 88, 56, 255)
        PALM = (48, 168, 84, 255)
        CLD = (250, 248, 240, 255)
        ACC = (96, 176, 232, 255)
        INK_C = (24, 18, 36, 255)

    def blank():
        return [[SKY for _ in range(16)] for _ in range(16)]

    tiles = []
    # 1: Sky
    tiles.append(blank())

    # 2: Border wall stone (symmetric 8x8 -> fewer VRAM tiles!)
    t = [[WALL for _ in range(16)] for _ in range(16)]
    for y in (0, 8):
        for x in range(16):
            t[y][x] = INK_C
    for y in (1, 9):
        for x in range(16):
            t[y][x] = W_HI
    for x in (0, 8):
        for y in range(16):
            t[y][x] = INK_C
    tiles.append(t)

    # 3: Ground floor cobble
    t = [[GND for _ in range(16)] for _ in range(16)]
    for x in range(16):
        t[0][x] = INK_C
        t[1][x] = G_HI
        t[2][x] = G_HI
        t[8][x] = INK_C
    for y in range(16):
        if y < 8:
            t[y][0] = INK_C
        else:
            t[y][8] = INK_C
    tiles.append(t)

    # 4: Solid elevated platform (top half bar, bottom sky!)
    t = blank()
    for x in range(16):
        t[0][x] = INK_C
        t[1][x] = P_HI
        t[2][x] = P_HI
        t[3][x] = PLAT
        t[4][x] = PLAT
        t[5][x] = PLAT
        t[6][x] = INK_C
        t[7][x] = INK_C
    for x in (0, 8, 15):
        for y in range(1, 7):
            t[y][x] = INK_C
    tiles.append(t)

    # 5: Wooden ladder
    t = blank()
    for y in range(16):
        for x in (3, 12):
            t[y][x] = INK_C
        for x in (4, 11):
            t[y][x] = LAD
    for ry in (3, 11):
        for x in range(3, 13):
            t[ry][x] = INK_C
            t[ry + 1][x] = P_HI
    tiles.append(t)

    # 6: Breakable crystal block
    t = [[BRK for _ in range(16)] for _ in range(16)]
    for i in range(16):
        t[0][i] = t[15][i] = t[i][0] = t[i][15] = INK_C
    for i in range(2, 14):
        t[2][i] = t[i][2] = B_HI
    for d in range(4, 12):
        t[d][d] = INK_C
        t[d][15 - d] = INK_C
    tiles.append(t)

    # 7: Harpoon vertical rope segment
    t = blank()
    for y in range(16):
        t[y][7] = INK_C
        t[y][8] = ROPE if (y & 1) == 0 else INK_C
        t[y][9] = INK_C
    tiles.append(t)

    # 8: Anchored hook rope segment
    t = blank()
    for y in range(16):
        t[y][6] = INK_C
        t[y][7] = HOOK if (y % 3) != 0 else B_HI
        t[y][8] = HOOK if (y % 3) == 0 else B_HI
        t[y][9] = INK_C
    tiles.append(t)

    # 9: Mountain / peak silhouette (uses sky + MTN + ACC)
    t = blank()
    for y in range(16):
        half = (y + 1) // 2
        for x in range(8 - half, 8 + half):
            if 0 <= x < 16:
                t[y][x] = B_HI if y < 4 else MTN
    tiles.append(t)

    # 10: River / sea shimmering stripe
    t = blank()
    for y in range(8, 16):
        for x in range(16):
            if y < 12:
                t[y][x] = WAT if (x % 4 < 3) else B_HI
            else:
                t[y][x] = ACC
    tiles.append(t)

    # 11: Colonial arch / stone terrace
    t = [[ARCH for _ in range(16)] for _ in range(16)]
    for y in range(6, 16):
        for x in range(4, 12):
            if y >= 8 or (x - 7.5) ** 2 + (y - 8) ** 2 <= 16:
                t[y][x] = INK_C if y < 10 else SKY
    for x in range(16):
        t[0][x] = INK_C
    tiles.append(t)

    # 12: Desert mesa / canyon ridge
    t = blank()
    for y in range(6, 16):
        margin = 0 if y >= 10 else 2
        for x in range(margin, 16 - margin):
            t[y][x] = MESA if (y % 3 != 0) else P_HI
    tiles.append(t)

    # 13: Wax palm crown accent
    t = blank()
    for y in range(8, 16):
        t[y][7] = INK_C
        t[y][8] = PLAT
    for dx in range(-6, 7):
        t[5 + abs(dx) // 2][8 + dx] = PALM
        if abs(dx) < 5:
            t[4 + abs(dx) // 2][8 + dx] = PALM
    tiles.append(t)

    # 14: Anime cloud puff
    t = blank()
    for y in range(4, 12):
        for x in range(2, 14):
            if (x - 7.5) ** 2 / 36 + (y - 8) ** 2 / 14 <= 1.0:
                t[y][x] = CLD
    tiles.append(t)

    # Enforce strict 2bpp per 8x8 quadrant on every single tile!
    fixed = []
    for idx, tile in enumerate(tiles):
        f = enforce_sprite_2bpp(tile)
        check_2bpp_quadrants(f"{'gb' if is_gb else 'ngpc'}_tile_{idx+1}", f)
        fixed.append(f)

    # Pack into single-row horizontal PNG (14 * 16 = 224 x 16)
    sheet_w = len(fixed) * 16
    sheet = [[(0, 0, 0, 255) for _ in range(sheet_w)] for _ in range(16)]
    for idx, tile in enumerate(fixed):
        for y in range(16):
            for x in range(16):
                sheet[y][idx * 16 + x] = tile[y][x]
    return sheet, len(fixed)


def write_tiled_map_and_tsj(port: str, tile_count: int):
    maps_dir = ASSETS / "maps"
    maps_dir.mkdir(parents=True, exist_ok=True)
    tsj_name = f"pang_tiles_{port}.tsj"
    map_name = f"arena_{port}.json"
    tsj = {
        "columns": tile_count,
        "image": f"../{port}/pang_tiles.png",
        "imageheight": 16,
        "imagewidth": tile_count * 16,
        "margin": 0,
        "name": f"pang_tiles_{port}",
        "spacing": 0,
        "tilecount": tile_count,
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tilewidth": 16,
        "type": "tileset",
        "version": "1.10",
        "tiles": [
            {"id": 1, "properties": [{"name": "solid", "type": "bool", "value": True}]},
            {"id": 2, "properties": [{"name": "solid", "type": "bool", "value": True}]},
        ],
    }
    (maps_dir / tsj_name).write_text(json.dumps(tsj, indent=2) + "\n", encoding="utf-8")

    # 40x15 base arena map: walls at col 0 & col 9, floor at row 14, HUD header sky at rows 0..6
    data = [1] * (40 * 15)
    for r in range(15):
        data[r * 40 + 0] = 2
        data[r * 40 + 9] = 2
    for c in range(40):
        data[14 * 40 + c] = 3
    # Subtle cloud accents in top background sky row 7 (outside play collision)
    data[7 * 40 + 2] = 14
    data[7 * 40 + 7] = 14

    tmap = {
        "compressionlevel": -1,
        "height": 15,
        "infinite": False,
        "layers": [
            {
                "data": data,
                "height": 15,
                "id": 1,
                "name": "Ground",
                "opacity": 1,
                "type": "tilelayer",
                "visible": True,
                "width": 40,
                "x": 0,
                "y": 0,
            }
        ],
        "nextlayerid": 2,
        "nextobjectid": 1,
        "orientation": "orthogonal",
        "renderorder": "right-down",
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tilesets": [{"firstgid": 1, "source": tsj_name}],
        "tilewidth": 16,
        "type": "map",
        "version": "1.10",
        "width": 40,
    }
    (maps_dir / map_name).write_text(json.dumps(tmap, indent=2) + "\n", encoding="utf-8")

    if port == "ngpc":
        # 256px-wide 8-bit consoles (NES/SMS/PCE/SG-1000/ColecoVision/MSX)
        # centre the same 160px arena at x=48: walls at cols 3 and 12.
        wide_data = [1] * (40 * 15)
        for r in range(15):
            wide_data[r * 40 + 3] = 2
            wide_data[r * 40 + 12] = 2
        for c in range(40):
            wide_data[14 * 40 + c] = 3
        wide_data[7 * 40 + 5] = 14
        wide_data[7 * 40 + 10] = 14
        wide_map = dict(tmap)
        wide_map["layers"] = [dict(tmap["layers"][0], data=wide_data)]
        (maps_dir / "arena_wide.json").write_text(json.dumps(wide_map, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# .m8t Chiptune Audio (64..4000 Hz or 0=rest, duration 1..255 frames @ 60Hz)
# ---------------------------------------------------------------------------
def write_m8t(path: Path, header: str, notes):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"# {header}"]
    for freq, frames in notes:
        f = 0 if freq == 0 else clamp_int(int(freq), 64, 4000)
        d = clamp_int(int(frames), 1, 255)
        lines.append(f"{f} {d}")
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


def _write_pcm_wav(path: Path, float_samples, sample_rate: int = 16000):
    """Write normalized mono float samples (-1..1) as 16-bit PCM WAV with soft fade-out."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(float_samples)
    fade = min(64, n)
    raw = bytearray()
    for i, val in enumerate(float_samples):
        if i >= n - fade and fade > 0:
            val *= (n - 1 - i) / fade
        pcm = max(-32767, min(32767, int(round(val * 28000.0))))
        raw.extend(struct.pack("<h", pcm))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(raw))


def write_pop_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.16):
    """Synthesize a crisp arcade bubble-pop PCM WAV (mono, 16-bit, 16 kHz)."""
    n = int(sample_rate * duration_s)
    rng = random.Random(1990)
    phase_snap = 0.0
    phase_sub = 0.0
    out = []
    for i in range(n):
        t = i / sample_rate
        f_snap = 420.0 + 1060.0 * min(1.0, t / 0.035)
        phase_snap += 2.0 * math.pi * f_snap / sample_rate
        f_sub = 85.0 + 105.0 * math.exp(-t * 40.0)
        phase_sub += 2.0 * math.pi * f_sub / sample_rate
        out.append(
            0.52 * math.sin(phase_snap) * math.exp(-t * 36.0)
            + 0.36 * math.sin(phase_sub) * math.exp(-t * 24.0)
            + 0.42 * rng.uniform(-1.0, 1.0) * math.exp(-t * 68.0)
        )
    _write_pcm_wav(path, out, sample_rate)


def write_shoot_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.14):
    """Synthesize a rising metallic harpoon launch zip."""
    n = int(sample_rate * duration_s)
    rng = random.Random(1991)
    phase = 0.0
    out = []
    for i in range(n):
        t = i / sample_rate
        freq = 360.0 + 1200.0 * (t / duration_s)
        phase += 2.0 * math.pi * freq / sample_rate
        tri = (2.0 / math.pi) * math.asin(math.sin(phase))
        env = min(1.0, t / 0.004) * math.exp(-t * 14.0)
        rattle = 0.18 * rng.uniform(-1.0, 1.0) * (0.5 + 0.5 * math.sin(2.0 * math.pi * 48.0 * t))
        out.append((0.68 * tri + 0.22 * math.sin(phase * 2.0) + rattle) * env)
    _write_pcm_wav(path, out, sample_rate)


def write_bounce_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.11):
    """Synthesize a low rubbery arcade ball bounce thud."""
    n = int(sample_rate * duration_s)
    phase = 0.0
    out = []
    for i in range(n):
        t = i / sample_rate
        freq = 92.0 + 118.0 * math.exp(-t * 28.0)
        phase += 2.0 * math.pi * freq / sample_rate
        env = min(1.0, t / 0.003) * math.exp(-t * 22.0)
        out.append(0.85 * math.sin(phase) * env)
    _write_pcm_wav(path, out, sample_rate)


def write_powerup_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.32):
    """Synthesize a sparkling C-major arcade chime arpeggio."""
    notes = [(523.25, 0.00), (659.25, 0.06), (783.99, 0.12), (1046.50, 0.18)]
    n = int(sample_rate * duration_s)
    out = [0.0] * n
    for freq, start in notes:
        s0 = int(start * sample_rate)
        phase = 0.0
        for i in range(s0, n):
            t = (i - s0) / sample_rate
            phase += 2.0 * math.pi * freq / sample_rate
            env = min(1.0, t / 0.005) * math.exp(-t * 11.0)
            out[i] += (0.38 * math.sin(phase) + 0.16 * math.sin(phase * 2.0)) * env
    _write_pcm_wav(path, out, sample_rate)


def write_hurt_wav(path: Path, sample_rate: int = 16000, duration_s: float = 0.34):
    """Synthesize a startled cat meow downward glide."""
    n = int(sample_rate * duration_s)
    phase = 0.0
    out = []
    for i in range(n):
        t = i / sample_rate
        u = t / duration_s
        if u < 0.2:
            freq = 920.0 + 260.0 * (u / 0.2)
        else:
            freq = 1180.0 - 860.0 * ((u - 0.2) / 0.8)
        # Subtle feline vibrato
        freq += 28.0 * math.sin(2.0 * math.pi * 24.0 * t)
        phase += 2.0 * math.pi * freq / sample_rate
        env = min(1.0, t / 0.015) * math.exp(-t * 4.5)
        body = 0.55 * math.sin(phase) + 0.28 * math.sin(phase * 2.0) + 0.12 * math.sin(phase * 3.0)
        out.append(body * env * 0.9)
    _write_pcm_wav(path, out, sample_rate)


def generate_audio():
    adir = ASSETS / "audio"
    # Harpoon launch zap
    write_m8t(adir / "shoot.m8t", "Harpoon launch", [
        (440, 2), (660, 2), (880, 2), (1180, 3), (0, 1),
    ])
    write_shoot_wav(adir / "shoot.wav")
    # Sphere pop burst
    write_m8t(adir / "pop.m8t", "Ball pop", [
        (988, 1), (1319, 2), (659, 2), (330, 3), (0, 1),
    ])
    write_pop_wav(adir / "pop.wav")
    # Low rubbery bounce thud
    write_m8t(adir / "bounce.m8t", "Ball bounce", [
        (196, 2), (147, 2), (110, 2),
    ])
    write_bounce_wav(adir / "bounce.wav")
    # Sparkling power-up chime
    write_m8t(adir / "powerup.m8t", "Power-up pickup", [
        (523, 3), (659, 3), (784, 3), (1047, 5), (0, 1),
    ])
    write_powerup_wav(adir / "powerup.wav")
    # Cat startled meow / damage
    write_m8t(adir / "hurt.m8t", "Cat hurt meow", [
        (880, 3), (740, 3), (587, 4), (440, 5), (330, 6), (0, 1),
    ])
    write_hurt_wav(adir / "hurt.wav")
    # Upbeat Colombian-flavored arcade chiptune loop (concise so SNES BRR stays way < 63 KiB!)
    write_m8t(adir / "bgm_pang.m8t", "Pang Colombia upbeat arcade theme", [
        # Bar 1 (bright cumbia-arcade syncopated hook in C major / A minor)
        (523, 8), (659, 8), (784, 8), (659, 4), (784, 8), (880, 8), (784, 4),
        (659, 8), (587, 8), (523, 8), (440, 4), (523, 8), (659, 8), (0, 4),
        # Bar 2
        (587, 8), (698, 8), (880, 8), (784, 4), (698, 8), (659, 8), (587, 4),
        (523, 8), (494, 8), (587, 8), (659, 4), (784, 12), (0, 4),
        # Bar 3 (playful descending bounce!)
        (1047, 8), (880, 4), (784, 8), (659, 4), (784, 8), (880, 8), (0, 4),
        (988, 8), (784, 4), (698, 8), (587, 4), (659, 8), (523, 12), (0, 4),
    ])


# ---------------------------------------------------------------------------
# Main generator entry point
# ---------------------------------------------------------------------------
def main():
    print(f"Generating Pang Colombia assets (PIL/numpy mode: {HAS_PIL_NUMPY})...")
    for sub in ("desktop", "snes", "ngpc", "gb", "audio"):
        (ASSETS / sub).mkdir(parents=True, exist_ok=True)

    # 1. Generate all 10 Colombian anime landscapes for every platform!
    framed_all = {}
    for slug, builder in SCENES:
        scene = builder()
        framed = build_colonial_frame_256x224(scene)
        snes_q = quantize_blocks_4colors(framed, block=16)
        desktop = build_desktop_320x240(framed)
        ngpc_bg = to_ngpc_2bpp(scene, 160, 152)
        gb_bg = to_gb_dithered(scene, 160, 144)

        write_png_rgba(ASSETS / "desktop" / f"bg_{slug}.png", rgb_to_rgba(desktop), 320, 240)
        write_png_rgba(ASSETS / "snes" / f"bg_{slug}.png", rgb_to_rgba(snes_q), 256, 224)
        write_png_rgba(ASSETS / "ngpc" / f"bg_{slug}.png", rgb_to_rgba(ngpc_bg), 160, 152)
        write_png_rgba(ASSETS / "gb" / f"bg_{slug}.png", rgb_to_rgba(gb_bg), 160, 144)
        framed_all[slug] = snes_q
        print(f"  [BG] {slug}: desktop(320x240), snes(256x224), ngpc(160x152), gb(160x144)")

    # 4 Regional SNES-packed backgrounds (PVSnesLib MAX_BACKGROUNDS=4, clean bank-0 fit!)
    regional_sources = [
        ("bg_reg_water", scene_01_cano_cristales),
        ("bg_reg_volcano", scene_02_penol),
        ("bg_reg_andes", scene_03_cocora),
        ("bg_reg_caribe", scene_04_cartagena),
    ]
    for reg_name, fn in regional_sources:
        sc_raw = fn()
        # Smooth cel-shaded sky bands (replace Bayer checkerboard with solid sky color
        # in sky rows 0..84 without touching clouds/sun/peaks) for super crisp SNES BG2!
        sc_clean = [row[:] for row in sc_raw]
        for y in range(0, 84):
            band = SKY_BLUE if y < 56 else PALE_CYAN
            if fn is scene_04_cartagena:
                band = VIOLET if y < 28 else CORAL if y < 56 else ORANGE
            for x in range(192):
                if sc_clean[y][x] in (SKY_BLUE, ROYAL_BLUE, DEEP_BLUE, PALE_CYAN, VIOLET, CORAL, ORANGE):
                    sc_clean[y][x] = band
        packed = pack_snes_bg_under_240_tiles(build_colonial_frame_256x224(sc_clean), target_tiles=168)
        write_png_rgba(ASSETS / "snes" / f"{reg_name}.png", rgb_to_rgba(packed), 256, 224)
        seen = {
            tuple(packed[ty + dy][tx + dx] for dy in range(8) for dx in range(8))
            for ty in range(0, 224, 8) for tx in range(0, 256, 8)
        }
        print(f"  [SNES-REG] {reg_name}.png -> {len(seen)} unique 8x8 tiles")

    # 2. Generate all 16x16 unified-palette sprites!
    sprites = make_sprite_ascii()
    env_only_sprites = {"plat_solid", "block_break", "ladder", "shield_aura"}
    for name, art in sprites.items():
        # Desktop & SNES (exact shared 15-color opaque palette!)
        snes_rows = ascii_to_rows(art, SPR_PAL)
        write_png_rgba(ASSETS / "desktop" / f"{name}.png", snes_rows, 16, 16)
        write_png_rgba(ASSETS / "snes" / f"{name}.png", snes_rows, 16, 16)

        if name in env_only_sprites:
            continue

        # GB (strict 2bpp <= 3 opaque colors per 8x8 quadrant)
        gb_rows = ascii_to_rows(art, SPR_TO_GB)
        check_2bpp_quadrants(f"gb/{name}", gb_rows)
        write_png_rgba(ASSETS / "gb" / f"{name}.png", gb_rows, 16, 16)

        # NGPC (strict 2bpp <= 3 opaque colors per 8x8 quadrant)
        ngpc_map = NGPC_PAL_MAPS.get(name, SPR_TO_NGPC_CAT)
        ngpc_rows = enforce_sprite_2bpp(ascii_to_rows(art, ngpc_map))
        check_2bpp_quadrants(f"ngpc/{name}", ngpc_rows)
        write_png_rgba(ASSETS / "ngpc" / f"{name}.png", ngpc_rows, 16, 16)

    # Verify SNES sprite sheet uses <= 15 opaque colors total!
    snes_colors = set()
    for name, art in sprites.items():
        for row in ascii_to_rows(art, SPR_PAL):
            for p in row:
                if p[3] >= 128:
                    snes_colors.add(p[:3])
    print(f"  [SPRITES] {len(sprites)} desktop/snes sprites, {len(snes_colors)}/15 opaque colors shared.")
    if len(snes_colors) > 15:
        raise ValueError(f"SNES sprite palette overflow: {len(snes_colors)} > 15")

    # 3. Generate compact 2bpp tilesets & Tiled JSON/TSJ maps for GB and NGPC
    gb_sheet, gb_count = build_tileset(is_gb=True)
    write_png_rgba(ASSETS / "gb" / "pang_tiles.png", gb_sheet, gb_count * 16, 16)
    write_tiled_map_and_tsj("gb", gb_count)

    ngpc_sheet, ngpc_count = build_tileset(is_gb=False)
    write_png_rgba(ASSETS / "ngpc" / "pang_tiles.png", ngpc_sheet, ngpc_count * 16, 16)
    write_tiled_map_and_tsj("ngpc", ngpc_count)
    print(f"  [TILES] GB & NGPC pang_tiles.png ({gb_count} tiles each, strict 2bpp) + arena JSON/TSJ.")

    # 4. Generate .m8t audio
    generate_audio()
    print("  [AUDIO] shoot, pop, bounce, powerup, hurt (.m8t + .wav), bgm_pang (.m8t)")
    print("Done!")


if __name__ == "__main__":
    main()
