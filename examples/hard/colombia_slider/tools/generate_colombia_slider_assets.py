#!/usr/bin/env python3
"""Generate all multiplatform anime pixel-art landscapes, tilesets, sprites,
Tiled JSON maps, .m8t chiptune audio, and verified tile tables for
Colombia Slider (examples/hard/colombia_slider).

Uses Pillow (PIL) and NumPy when available, with a seamless pure-stdlib
compatibility fallback so the script runs cleanly in bare Python installs too.

Exports:
  - assets/desktop/: 10 landscapes (192x192, 13 unified anime colors) +
                     desktop_tiles.png (192x1968, 12x123 cells of 16x16) +
                     7 UI sprites (16x16)
  - assets/snes/:    10 landscapes (192x192, 16x16 blocks quantized to <=4
                     colors/block) + 72 shared 16x16 anime sprite tiles
                     (t_00..t_71) + frame_tiles.png + 7 UI sprites
  - assets/ngpc/:    10 landscapes (128x128, 2bpp per 8x8 tile) +
                     colombia_tiles.png (<=60 metatiles, 2bpp per 8x8 tile) +
                     7 UI sprites (<=3 opaque colors per 8x8 quadrant)
  - assets/gb/:      10 landscapes (128x128, 4 DMG shades 2bpp with Bayer 4x4
                     ordered dithering) + colombia_tiles.png (<=162 unique
                     8x8 BG tiles so 65 + 1 + bg + sprites <= 256) +
                     7 UI sprites (<=3 opaque colors per 8x8 quadrant)
  - assets/audio/:   slide.m8t, bump.m8t, win.m8t, bgm_colombia.m8t
  - frame_snes.json, frame_gb.json, frame_ngpc.json (+ .tsj files)
  - data/colombia_destinations.maco (generated tile tables & verified seeds)
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from collections import Counter
from pathlib import Path

try:
    import numpy as np
    HAS_NUMPY = True
except ImportError:
    np = None
    HAS_NUMPY = False

try:
    from PIL import Image, ImageDraw
    HAS_PIL = True
except ImportError:
    Image = None
    ImageDraw = None
    HAS_PIL = False

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
DIR_DESKTOP = ASSETS / "desktop"
DIR_SNES = ASSETS / "snes"
DIR_NGPC = ASSETS / "ngpc"
DIR_GB = ASSETS / "gb"
DIR_AUDIO = ASSETS / "audio"

# =============================================================================
# UNIFIED 13-COLOR COLOMBIAN ANIME MASTER PALETTE
# Every RGB component is a multiple of 17 so NGPC RGB444 keeps exact colors.
# =============================================================================
INK = 0       # #111122 deep anime outline / Tatacoa night
NAVY = 1      # #223366 mountain shadow / deep night
BLUE = 2      # #3377CC Andean sky / Guatape water
CYAN = 3      # #55BBDD upper sky / Caribbean turquoise
CREAM = 4     # #FFFFEE clouds / snow / stone highlight
GOLD = 5      # #FFDD55 sun / dunes / Cano yellow / dawn
ORANGE = 6    # #EE8833 sunset / Tatacoa ochre / clay roofs
MAGENTA = 7   # #DD4488 macarenia river / bougainvillea / rose dusk
RED = 8       # #AA3333 Tatacoa red canyon / deep terracotta
LIME = 9      # #88CC55 sunlit meadow / Cocora palm fronds
GREEN = 10    # #228844 lush jungle / Andean valley
BROWN = 11    # #774433 granite / wood / palm trunks
GRAY = 12     # #AAAABB mist / cobbles / stone terraces

PALETTE_RGB = [
    (17, 17, 34),     # 0 INK
    (34, 51, 102),    # 1 NAVY
    (51, 119, 204),   # 2 BLUE
    (85, 187, 221),   # 3 CYAN
    (255, 255, 238),  # 4 CREAM
    (255, 221, 85),   # 5 GOLD
    (238, 136, 51),   # 6 ORANGE
    (221, 68, 136),   # 7 MAGENTA
    (170, 51, 51),    # 8 RED
    (136, 204, 85),   # 9 LIME
    (34, 136, 68),    # 10 GREEN
    (119, 68, 51),    # 11 BROWN
    (170, 170, 187),  # 12 GRAY
]

TRANS = (0, 0, 0, 0)

# Classic 4-shade Game Boy DMG green palette (darkest to lightest mapped below)
GB_DMG_RGB = [
    (8, 24, 32),      # 0 darkest
    (52, 104, 86),    # 1 dark
    (136, 192, 112),  # 2 light
    (224, 248, 208),  # 3 lightest
]

# 4x4 Bayer ordered dithering threshold matrix normalized to 0..15
BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]

DESTINATIONS = [
    (1, "cano_cristales", "CANO CRISTALES", "META"),
    (2, "piedra_penol", "PIEDRA DEL PENOL", "ANTIOQUIA"),
    (3, "valle_cocora", "VALLE DE COCORA", "QUINDIO"),
    (4, "ciudad_amurallada", "CARTAGENA", "BOLIVAR"),
    (5, "desierto_tatacoa", "TATACOA DESERT", "HUILA"),
    (6, "ciudad_perdida", "CIUDAD PERDIDA", "SIERRA NEVADA"),
    (7, "las_lajas", "LAS LAJAS", "NARINO"),
    (8, "punta_gallinas", "PUNTA GALLINAS", "LA GUAJIRA"),
    (9, "nevado_ruiz", "NEVADO DEL RUIZ", "CALDAS"),
    (10, "barichara", "BARICHARA", "SANTANDER"),
]


# =============================================================================
# PNG I/O (PIL + NumPy primary, stdlib fallback)
# =============================================================================
def save_rgba_png(path: Path, width: int, height: int, rgba_rows):
    """Save RGBA pixel rows [(r,g,b,a), ...] to PNG."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if HAS_PIL and HAS_NUMPY:
        arr = np.asarray(rgba_rows, dtype=np.uint8).reshape((height, width, 4))
        Image.fromarray(arr, mode="RGBA").save(path, format="PNG")
        return
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        row = rgba_rows[y]
        for x in range(width):
            r, g, b, a = row[x]
            raw.extend((r & 255, g & 255, b & 255, a & 255))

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


def grid_to_rgba(idx_grid):
    """Convert 2D palette-index grid to RGBA rows."""
    return [[PALETTE_RGB[c] + (255,) for c in row] for row in idx_grid]


def rgb_grid_to_rgba(rgb_grid):
    return [[c + (255,) for c in row] for row in rgb_grid]


def color_dist2(a, b):
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2


def luma(rgb):
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


# =============================================================================
# PIXEL-ART ANIME DRAWING CANVAS (192x192 integer indexed canvas)
# =============================================================================
class Canvas:
    def __init__(self, w=192, h=192, bg=CYAN):
        self.w = w
        self.h = h
        self.px = [[bg] * w for _ in range(h)]

    def set(self, x, y, c):
        ix = int(x)
        iy = int(y)
        if 0 <= ix < self.w and 0 <= iy < self.h:
            self.px[iy][ix] = c

    def get(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return self.px[y][x]
        return 0

    def rect(self, x0, y0, x1, y1, c):
        for y in range(max(0, int(y0)), min(self.h, int(y1) + 1)):
            row = self.px[y]
            for x in range(max(0, int(x0)), min(self.w, int(x1) + 1)):
                row[x] = c

    def line(self, x0, y0, x1, y1, c, thickness=1):
        dx = x1 - x0
        dy = y1 - y0
        steps = int(max(abs(dx), abs(dy), 1))
        for i in range(steps + 1):
            t = i / steps
            cx = x0 + dx * t
            cy = y0 + dy * t
            if thickness <= 1:
                self.set(round(cx), round(cy), c)
            else:
                r = thickness // 2
                self.circle(cx, cy, r, c)

    def circle(self, cx, cy, r, c):
        r2 = r * r
        for y in range(max(0, int(cy - r)), min(self.h, int(cy + r) + 1)):
            dy = y - cy
            row = self.px[y]
            for x in range(max(0, int(cx - r)), min(self.w, int(cx + r) + 1)):
                if (x - cx) ** 2 + dy * dy <= r2:
                    row[x] = c

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(0, int(cy - ry)), min(self.h, int(cy + ry) + 1)):
            dy = (y - cy) / ry
            row = self.px[y]
            for x in range(max(0, int(cx - rx)), min(self.w, int(cx + rx) + 1)):
                if ((x - cx) / rx) ** 2 + dy * dy <= 1.0:
                    row[x] = c

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        ymin = max(0, int(min(ys)))
        ymax = min(self.h - 1, int(max(ys)))
        n = len(pts)
        for y in range(ymin, ymax + 1):
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            row = self.px[y]
            for i in range(0, len(xs) - 1, 2):
                a = max(0, int(math.ceil(xs[i])))
                b = min(self.w - 1, int(math.floor(xs[i + 1])))
                for x in range(a, b + 1):
                    row[x] = c

    def sky_bands(self, bands, dither=True):
        """Cel-shaded horizontal sky gradient with crisp anime Bayer band transitions."""
        total_h = self.h
        for y in range(total_h):
            t = y / max(1, total_h - 1)
            for idx in range(len(bands)):
                y_start, y_end, col = bands[idx]
                if y_start <= t <= y_end:
                    c = col
                    if dither and idx + 1 < len(bands):
                        span = max(0.01, y_end - y_start)
                        local = (t - y_start) / span
                        if local > 0.72:
                            frac = (local - 0.72) / 0.28
                            next_col = bands[idx + 1][2]
                            for x in range(self.w):
                                bval = BAYER4[y & 3][x & 3] / 16.0
                                self.px[y][x] = next_col if frac > bval else col
                            break
                    for x in range(self.w):
                        self.px[y][x] = c
                    break

    def anime_cloud(self, cx, cy, scale=1.0, body=CREAM, shade=GRAY, outline=None):
        puffs = [
            (-20, 4, 14, 9), (-8, -4, 16, 12), (9, -2, 14, 11),
            (22, 5, 11, 8), (2, 6, 25, 6),
        ]
        # Build flat-bottomed cel-shaded cloud mask without boxy overhang
        base_y = int(cy + 10 * scale)
        def inside_cloud(x, y):
            if y > base_y:
                return False
            for ox, oy, rx, ry in puffs:
                dx = (x - (cx + ox * scale)) / max(1.0, rx * scale)
                dy = (y - (cy + oy * scale)) / max(1.0, ry * scale)
                if dx * dx + dy * dy <= 1.0:
                    return True
            return False

        x0 = max(0, int(cx - 38 * scale))
        x1 = min(self.w - 1, int(cx + 38 * scale))
        y0 = max(0, int(cy - 18 * scale))
        y1 = min(self.h - 1, base_y)
        shade_y = int(cy + 5 * scale)
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if inside_cloud(x, y):
                    wave = int(math.sin(x * 0.25) * 1.5)
                    self.px[y][x] = shade if y >= shade_y + wave else body

    def mountain_ridge(self, base_y, peaks, col, shade_col=None, highlight_col=None):
        """Draw stylized faceted anime mountain ridge with clean valley-clipped shading."""
        pts = [(0, self.h), (0, base_y)] + peaks + [(self.w - 1, base_y), (self.w - 1, self.h)]
        self.poly(pts, col)
        if shade_col is not None or highlight_col is not None:
            for i in range(1, len(peaks) - 1):
                px, py = peaks[i]
                prev_x, prev_y = peaks[i - 1]
                next_x, next_y = peaks[i + 1]
                if py < prev_y and py <= next_y:
                    if shade_col is not None:
                        mid_x = int(px + (next_x - px) * 0.25)
                        self.poly([(px, py), (next_x, next_y), (next_x, self.h), (mid_x, self.h)], shade_col)
                    if highlight_col is not None:
                        self.line(px, py, prev_x, prev_y, highlight_col, 2)

    def palm_wax(self, bx, by, h, lean, scale=1.0, frond_col=LIME, shade_col=GREEN, trunk_col=BROWN):
        """Iconic tall slender Quindio wax palm (Ceroxylon quindiuense)."""
        segs = 18
        tx, ty = bx, by
        for i in range(segs):
            t = i / segs
            nx = bx + lean * (t * t)
            ny = by - h * t
            w = max(1, int(round((3.0 - 1.6 * t) * scale)))
            col = trunk_col if (i % 3 != 0) else INK
            if i == segs - 1:
                col = trunk_col
            self.line(tx, ty, nx, ny, col, w)
            # Subtle pale wax ring mark
            if i % 3 == 1 and w >= 2:
                self.set(nx - 1, ny, CREAM)
            tx, ty = nx, ny
        # Anime sunburst crown fronds
        angles = [-155, -125, -90, -55, -25, 10, 170, 200]
        frond_len = 16 * scale
        for idx, deg in enumerate(angles):
            rad = math.radians(deg)
            fx = tx + math.cos(rad) * frond_len
            fy = ty + math.sin(rad) * frond_len + 4 * scale
            mx = tx + math.cos(rad) * (frond_len * 0.55)
            my = ty + math.sin(rad) * (frond_len * 0.55) - 2 * scale
            c = frond_col if idx < 5 else shade_col
            self.line(tx, ty, mx, my, c, max(2, int(2.5 * scale)))
            self.line(mx, my, fx, fy, shade_col, max(1, int(2 * scale)))
            # Drooping leaflets
            for k in (0.35, 0.65, 0.9):
                lx = tx + (fx - tx) * k
                ly = ty + (fy - ty) * k
                self.line(lx, ly, lx, ly + 4 * scale, c if k < 0.7 else shade_col, 1)

    def soft_stars(self, seed, count, max_y, colors=(CREAM, GOLD)):
        s = seed
        for _ in range(count):
            s = (s * 1103515245 + 12345) & 0x7FFFFFFF
            x = (s >> 16) % self.w
            s = (s * 1103515245 + 12345) & 0x7FFFFFFF
            y = (s >> 16) % max_y
            c = colors[s & 1]
            self.set(x, y, c)
            if (s & 15) == 0:
                self.set(x - 1, y, CREAM)
                self.set(x + 1, y, CREAM)
                self.set(x, y - 1, CREAM)
                self.set(x, y + 1, CREAM)


# =============================================================================
# THE 10 ICONIC COLOMBIAN ANIME PIXEL-ART LANDSCAPES (192x192)
# =============================================================================
def draw_cano_cristales():
    """1. Cano Cristales (Meta): rainbow river of five colors."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.22, BLUE), (0.22, 0.42, CYAN), (0.42, 0.56, CREAM)])
    c.circle(150, 32, 13, GOLD)
    c.circle(147, 30, 10, CREAM)
    c.anime_cloud(48, 30, 0.95, CREAM, GRAY)
    c.anime_cloud(112, 42, 0.65, CREAM, GRAY)
    # Distant Serrania de la Macarena mesa
    c.mountain_ridge(88, [(0, 74), (35, 64), (72, 62), (105, 76), (138, 60), (176, 62), (191, 70)], NAVY, INK, CYAN)
    c.mountain_ridge(98, [(0, 82), (48, 76), (92, 86), (144, 72), (191, 80)], GREEN, NAVY, LIME)
    # Lush jungle riverbanks
    c.rect(0, 84, 191, 191, GREEN)
    for x in range(0, 192, 18):
        c.circle(x + 6, 86 + ((x * 7) % 10), 12, GREEN)
        c.circle(x + 3, 83 + ((x * 7) % 10), 8, LIME)
    # Winding rainbow river body (perspective trapezoid curving left-right-center)
    for y in range(86, 192):
        t = (y - 86) / 106.0
        center = 96 + math.sin(t * 4.2 + 0.5) * (24 + 14 * t)
        half_w = 10 + 70 * (t ** 1.15)
        x0 = max(0, int(center - half_w))
        x1 = min(191, int(center + half_w))
        # Dark rock bank outline
        c.set(x0 - 2, y, BROWN)
        c.set(x0 - 1, y, INK)
        c.set(x1 + 1, y, INK)
        c.set(x1 + 2, y, BROWN)
        for x in range(x0, x1 + 1):
            u = (x - x0) / max(1, x1 - x0)
            wave = math.sin(u * 14.0 + t * 9.0) + math.cos(t * 18.0 - u * 6.0)
            if u < 0.08 or u > 0.92:
                col = BROWN if (x + y) % 5 == 0 else NAVY
            elif wave > 0.95:
                col = MAGENTA
            elif wave > 0.35:
                col = GOLD
            elif wave > -0.15:
                col = ORANGE if (y % 4 != 0) else MAGENTA
            elif wave > -0.65:
                col = CYAN
            else:
                col = LIME if ((x + y) % 3 != 0) else BLUE
            c.px[y][x] = col
        # Crisp anime water sparkle streaks
        if y % 6 == 0:
            sx = int(center + math.sin(y * 0.4) * half_w * 0.55)
            c.line(sx - 5, y, sx + 5, y, CREAM, 1)
    # Foreground faceted river boulders & mossy macarenia tufts (no eyeball circles!)
    boulders = [
        [(0, 148), (10, 124), (26, 120), (40, 134), (36, 148)],
        [(154, 142), (166, 118), (186, 114), (191, 124), (191, 144)],
        [(0, 191), (0, 158), (22, 154), (34, 174), (26, 191)],
        [(160, 191), (154, 168), (174, 154), (191, 160), (191, 191)],
    ]
    for bpts in boulders:
        c.poly(bpts, INK)
        inner = [(p[0] + (1 if p[0] < 96 else -1), p[1] + 2) for p in bpts]
        c.poly(inner, BROWN)
        # Flat sunlit top shelf
        top = [bpts[1], bpts[2], (bpts[2][0] - 2, bpts[2][1] + 7), (bpts[1][0] + 2, bpts[1][1] + 7)]
        c.poly(top, GRAY)
    for tx, ty in [(34, 118), (156, 108), (24, 152), (168, 150), (42, 124), (148, 114)]:
        c.ellipse(tx, ty, 5, 3, MAGENTA)
        c.set(tx - 1, ty - 1, GOLD)
        c.set(tx + 1, ty, CREAM)
    # Subtle stepped cascade lines near top bend
    for sx in range(84, 108, 4):
        c.line(sx, 94, sx + 1, 98, CREAM, 1)
    return c.px


def draw_piedra_penol():
    """2. Piedra del Penol (Antioquia): giant granite monolith with zigzag stairs."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.25, BLUE), (0.25, 0.52, CYAN), (0.52, 0.66, CREAM)])
    c.anime_cloud(36, 36, 0.9, CREAM, GRAY)
    c.anime_cloud(156, 48, 0.85, CREAM, GRAY)
    # Blue Guatape reservoir water
    c.rect(0, 128, 191, 191, BLUE)
    for y in range(128, 192):
        for x in range(192):
            if (y % 5 == 0 and ((x + y * 3) % 23 < 6)):
                c.px[y][x] = CYAN
            elif y > 168 and (y % 6 == 0 and ((x + y) % 19 < 4)):
                c.px[y][x] = NAVY
    # Distant green lakeside islands
    c.mountain_ridge(130, [(0, 122), (24, 114), (48, 124), (144, 122), (166, 112), (191, 122)], NAVY, INK, GREEN)
    c.ellipse(28, 146, 34, 9, GREEN)
    c.ellipse(24, 144, 24, 5, LIME)
    c.ellipse(164, 152, 36, 10, GREEN)
    c.ellipse(168, 150, 22, 5, LIME)
    c.ellipse(84, 168, 28, 7, GREEN)
    c.ellipse(80, 166, 18, 4, LIME)
    # Giant monolith silhouette (Piedra del Penol dome)
    c.poly([
        (58, 134), (56, 102), (62, 68), (74, 42), (90, 28),
        (108, 26), (124, 40), (134, 68), (138, 104), (134, 136),
    ], INK)
    # Sunlit left side / cel-shaded granite body
    c.poly([
        (60, 132), (59, 102), (65, 69), (76, 44), (91, 30),
        (106, 29), (121, 42), (131, 69), (135, 104), (131, 134),
    ], GRAY)
    # Right shadowed granite half
    c.poly([
        (98, 29), (106, 29), (121, 42), (131, 69), (135, 104),
        (131, 134), (102, 134), (106, 98), (99, 62),
    ], BROWN)
    # Vertical granite streak cracks
    for sx in (74, 86, 114, 124):
        c.line(sx, 50, sx + (2 if sx > 96 else -2), 124, NAVY if sx > 96 else INK, 1)
    # Iconic zigzag staircase carved right down the center face!
    zig = [
        (95, 32), (83, 46), (106, 58), (82, 71),
        (108, 84), (84, 97), (109, 110), (88, 124), (102, 134),
    ]
    for i in range(len(zig) - 1):
        c.line(zig[i][0], zig[i][1], zig[i + 1][0], zig[i + 1][1], INK, 4)
        c.line(zig[i][0], zig[i][1], zig[i + 1][0], zig[i + 1][1], CREAM, 2)
    # Bright top sunlit cap + crisp lookout tower sitting cleanly on the summit
    c.ellipse(95, 32, 13, 4, CREAM)
    c.rect(91, 18, 10, 11, INK)
    c.rect(92, 19, 8, 9, CREAM)
    c.rect(90, 15, 12, 4, ORANGE)
    c.rect(94, 21, 4, 4, BLUE)
    # Crisp reflection shimmer drawn behind foreground islands
    for y in range(146, 184, 3):
        hw = max(4, 24 - (y - 146) // 2)
        c.line(96 - hw, y, 96 + hw, y, GRAY if y % 6 == 0 else CREAM, 1)
    # Base lush green apron & foreground island
    c.ellipse(96, 136, 48, 12, GREEN)
    c.ellipse(90, 134, 34, 6, LIME)
    c.ellipse(82, 170, 26, 7, GREEN)
    c.ellipse(78, 168, 16, 4, LIME)
    # Tiny white sailboat on the blue lake
    c.poly([(148, 172), (160, 172), (156, 176), (150, 176)], BROWN)
    c.poly([(154, 158), (154, 171), (162, 171)], CREAM)
    return c.px


def draw_valle_cocora():
    """3. Valle de Cocora (Quindio): towering wax palms in misty green Andes."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.25, BLUE), (0.25, 0.48, CYAN), (0.48, 0.68, CREAM)])
    c.anime_cloud(54, 34, 1.0, CREAM, GRAY)
    c.anime_cloud(142, 48, 0.75, CREAM, GRAY)
    # Misty distant Quindio Andean peaks
    c.mountain_ridge(110, [(0, 82), (38, 60), (74, 86), (118, 52), (158, 78), (191, 66)], GRAY, NAVY, CREAM)
    # Soft white valley mist ribbon
    c.rect(0, 96, 191, 114, CREAM)
    for x in range(0, 192, 14):
        c.ellipse(x, 102 + (x % 9), 18, 7, CREAM)
    # Mid-ground emerald slopes
    c.mountain_ridge(134, [(0, 108), (48, 92), (96, 116), (144, 88), (191, 106)], GREEN, NAVY, LIME)
    # Distant silhouette wax palms
    for px, py, ph, lean, sc in [
        (30, 128, 42, -5, 0.55), (62, 122, 50, 4, 0.6),
        (118, 126, 48, -6, 0.6), (162, 118, 54, 7, 0.62),
    ]:
        c.palm_wax(px, py, ph, lean, sc, GREEN, NAVY, NAVY)
    # Rolling sunlit lime foreground pasture
    c.mountain_ridge(160, [(0, 142), (42, 134), (94, 148), (150, 132), (191, 146)], LIME, GREEN, GOLD)
    c.rect(0, 158, 191, 191, GREEN)
    for y in range(158, 192, 6):
        c.line(0, y, 191, y - 4, LIME if y % 12 == 0 else GREEN, 1)
    # Hero foreground wax palms soaring up into the anime sky!
    c.palm_wax(48, 174, 126, 10, 1.05, LIME, GREEN, BROWN)
    c.palm_wax(98, 182, 112, -12, 0.95, LIME, GREEN, BROWN)
    c.palm_wax(144, 170, 136, -8, 1.15, LIME, GREEN, BROWN)
    c.palm_wax(18, 188, 92, 8, 0.85, LIME, GREEN, BROWN)
    # Cute winding wooden trail fence
    for fx in range(12, 184, 18):
        fy = 172 + int(math.sin(fx * 0.05) * 4)
        c.rect(fx, fy, fx + 2, fy + 10, BROWN)
    c.line(12, 174, 180, 174, ORANGE, 2)
    c.line(12, 179, 180, 179, BROWN, 1)
    return c.px


def draw_ciudad_amurallada():
    """4. Ciudad Amurallada (Cartagena): colonial balconies, bougainvillea, sunset."""
    c = Canvas(192, 192, ORANGE)
    # Dramatic anime Caribbean sunset
    c.sky_bands([
        (0.0, 0.16, NAVY), (0.16, 0.34, MAGENTA),
        (0.34, 0.54, ORANGE), (0.54, 0.70, GOLD),
    ])
    c.circle(136, 86, 19, CREAM)
    c.circle(136, 86, 15, GOLD)
    c.anime_cloud(46, 36, 0.9, GOLD, MAGENTA)
    c.anime_cloud(146, 32, 0.7, CREAM, MAGENTA)
    # Turquoise Caribbean sea horizon with golden sun path (drawn behind murallas)
    c.rect(0, 102, 191, 146, BLUE)
    for y in range(104, 124, 3):
        c.line(0, y, 191, y, CYAN if y % 6 == 0 else BLUE, 1)
        sw = 18 + (y - 102)
        c.line(136 - sw // 2, y, 136 + sw // 2, y, GOLD if y < 118 else ORANGE, 2)
    # Iconic stone fortress sea wall (Las Murallas) with solid merlons & sentry box
    c.rect(0, 126, 191, 191, BROWN)
    c.rect(0, 126, 191, 132, GRAY)
    for x in range(0, 192, 16):
        c.rect(x, 118, x + 9, 126, GRAY)
        c.rect(x + 9, 118, x + 10, 126, INK)
    # Stone mortar courses
    for y in range(134, 192, 10):
        c.line(0, y, 191, y, INK, 1)
        off = 8 if ((y // 10) % 2) else 0
        for x in range(off, 192, 18):
            c.line(x, y, x, y + 10, INK, 1)
    # Garita (iconic corner sentry turret)
    c.rect(146, 94, 174, 130, CREAM)
    c.rect(162, 94, 174, 130, GRAY)
    c.poly([(142, 94), (160, 72), (178, 94)], RED)
    c.rect(155, 102, 163, 116, INK)
    # Warm golden colonial house on the left with terracotta tile roof
    c.rect(0, 56, 96, 152, GOLD)
    c.rect(68, 56, 96, 152, ORANGE)
    c.rect(0, 56, 96, 62, INK)
    c.poly([(0, 42), (104, 42), (108, 58), (0, 58)], RED)
    for rx in range(2, 102, 10):
        c.line(rx, 42, rx + 4, 58, ORANGE, 2)
        c.line(rx + 6, 42, rx + 8, 58, INK, 1)
    # White arched colonial doorway & windows
    c.rect(14, 114, 42, 152, CREAM)
    c.rect(18, 118, 38, 152, BROWN)
    c.ellipse(28, 118, 10, 8, BROWN)
    # Carved wooden colonial balcony overflowing with lush organic bougainvillea!
    c.rect(4, 92, 86, 100, BROWN)
    c.rect(4, 92, 86, 94, INK)
    for bx in range(8, 86, 8):
        c.line(bx, 74, bx, 93, INK, 2)
    c.line(4, 74, 86, 74, BROWN, 3)
    # Balcony shutter doors
    c.rect(16, 62, 34, 91, CYAN)
    c.rect(48, 62, 66, 91, CYAN)
    # Organic bougainvillea vine canopy (green leaves + clustered magenta petals + cream specks)
    for vx, vy, vr in [(16, 82, 11), (32, 78, 9), (56, 80, 12), (74, 85, 11), (82, 101, 8), (18, 96, 7)]:
        c.circle(vx + 1, vy + 2, vr, GREEN)
        c.circle(vx, vy, vr - 2, MAGENTA)
    # Tiny crisp flower highlight clusters
    for fx, fy in [
        (11, 78), (16, 75), (21, 80), (14, 86), (29, 74), (35, 77), (31, 82),
        (50, 76), (57, 73), (62, 79), (54, 85), (70, 81), (77, 83), (73, 89),
        (80, 99), (85, 103), (15, 95), (21, 98),
    ]:
        c.rect(fx, fy, fx + 2, fy + 2, CREAM if (fx + fy) % 3 == 0 else RED)
        c.set(fx, fy, CREAM if (fx % 2 == 0) else MAGENTA)
    # Staggered cobblestone promenade at bottom
    c.rect(0, 156, 191, 191, GRAY)
    for y in range(156, 192, 7):
        c.line(0, y, 191, y, INK, 1)
        off = 9 if ((y // 7) % 2) else 0
        for x in range(off, 192, 18):
            c.line(x, y, x, min(191, y + 7), INK, 1)
    return c.px


def draw_desierto_tatacoa():
    """5. Desierto de la Tatacoa (Huila): red canyon labyrinths under starry anime sky."""
    c = Canvas(192, 192, INK)
    c.sky_bands([
        (0.0, 0.22, INK), (0.22, 0.46, NAVY), (0.46, 0.56, MAGENTA),
    ])
    # Subtle diagonal Milky Way stardust band (confined cleanly to the night sky!)
    for i in range(0, 192, 2):
        wy = int(12 + i * 0.34)
        if wy < 76:
            c.ellipse(i, wy, 10, 5, NAVY)
            if i % 6 == 0:
                c.set(i + ((i * 5) % 9 - 4), wy + ((i * 3) % 7 - 3), CYAN)
    c.soft_stars(1337, 68, 82, (CREAM, GOLD))
    # Glowing crescent moon
    c.circle(148, 34, 14, CREAM)
    c.circle(154, 30, 12, INK)
    # Distant dark mesa silhouettes
    c.mountain_ridge(106, [(0, 96), (26, 84), (66, 84), (82, 102), (124, 90), (168, 88), (191, 100)], RED, INK, ORANGE)
    # Dramatic layered red & ochre canyon labyrinths (El Cusco)
    c.rect(0, 106, 191, 191, RED)
    mesas = [
        [(0, 134), (16, 104), (56, 100), (74, 126), (92, 146), (0, 146)],
        [(112, 146), (124, 108), (160, 102), (186, 114), (191, 146)],
        [(46, 174), (68, 126), (94, 120), (118, 138), (134, 174)],
    ]
    for pts in mesas:
        c.poly(pts, ORANGE)
        cx = (pts[1][0] + pts[2][0]) // 2
        cy = pts[1][1]
        c.poly([(cx, cy), pts[2], pts[3], (cx + 12, pts[3][1])], RED)
        c.poly([(cx + 10, cy + 6), pts[2], pts[3], (cx + 18, pts[3][1])], BROWN)
        # Mesa-clipped short strata highlights
        for k in range(3):
            sy = cy + 9 + k * 9
            sx0 = int(pts[0][0] + (pts[1][0] - pts[0][0]) * 0.65)
            sx1 = int(cx - 2)
            if sx1 > sx0 and sy < pts[3][1]:
                c.line(sx0, sy, sx1, sy, GOLD if k % 2 == 0 else BROWN, 1)
    # Winding pale ochre sandy canyon floor
    c.poly([(78, 191), (92, 138), (108, 138), (126, 191)], GOLD)
    c.poly([(86, 191), (98, 140), (104, 140), (114, 191)], ORANGE)
    # Iconic Tatacoa desert cacti in crisp anime silhouette
    for cx, cy, h in [(30, 168, 34), (162, 166, 38)]:
        c.line(cx, cy, cx, cy - h, INK, 6)
        c.line(cx, cy - h // 2, cx - 10, cy - h // 2 - 4, INK, 5)
        c.line(cx - 10, cy - h // 2 - 4, cx - 10, cy - h // 2 - 15, INK, 5)
        c.line(cx, cy - h * 2 // 3, cx + 10, cy - h * 2 // 3 - 4, INK, 5)
        c.line(cx + 10, cy - h * 2 // 3 - 4, cx + 10, cy - h * 2 // 3 - 14, INK, 5)
        c.line(cx, cy, cx, cy - h, GREEN, 3)
        c.line(cx - 10, cy - h // 2 - 4, cx - 10, cy - h // 2 - 15, LIME, 2)
        c.line(cx + 10, cy - h * 2 // 3 - 4, cx + 10, cy - h * 2 // 3 - 14, LIME, 2)
    return c.px


def draw_ciudad_perdida():
    """6. Ciudad Perdida (Sierra Nevada): ancestral circular terraces & waterfall."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.20, BLUE), (0.20, 0.42, CYAN), (0.42, 0.54, CREAM)])
    c.anime_cloud(134, 30, 0.85, CREAM, GRAY)
    # Steep Sierra Nevada jungle peaks
    c.mountain_ridge(104, [(0, 60), (46, 34), (92, 72), (140, 28), (191, 56)], NAVY, INK, GREEN)
    c.mountain_ridge(126, [(0, 82), (40, 56), (94, 88), (150, 50), (191, 74)], GREEN, NAVY, LIME)
    # Shimmering anime jungle waterfall plunging from cliffside
    c.rect(144, 58, 162, 134, CYAN)
    for x in (146, 152, 158):
        c.line(x, 58, x, 134, CREAM, 2)
    c.ellipse(153, 134, 22, 8, CREAM)
    c.ellipse(153, 136, 14, 5, CYAN)
    # Lush organic Sierra Nevada canopy framing both sides
    c.rect(0, 108, 191, 191, GREEN)
    canopy_clusters = [
        (8, 92, 16), (26, 86, 14), (16, 112, 18), (0, 132, 22), (24, 140, 15),
        (170, 90, 17), (188, 98, 18), (178, 122, 19), (168, 144, 18), (188, 150, 17),
    ]
    for fx, fy, fr in canopy_clusters:
        c.circle(fx + 2, fy + 3, fr, NAVY)
    for fx, fy, fr in canopy_clusters:
        c.circle(fx, fy, fr - 2, GREEN)
    for fx, fy, fr in canopy_clusters:
        c.circle(fx - 3, fy - 4, max(4, fr // 2), LIME)
    # Iconic concentric circular Tayrona stone terraces!
    terraces = [
        (88, 114, 42, 12),
        (84, 134, 58, 15),
        (88, 158, 72, 18),
    ]
    for tx, ty, rx, ry in terraces:
        c.ellipse(tx, ty + 9, rx, ry, INK)
        c.ellipse(tx, ty + 7, rx - 1, ry, BROWN)
        c.ellipse(tx, ty + 6, rx - 3, ry - 2, GRAY)
        c.ellipse(tx, ty, rx, ry, GREEN)
        c.ellipse(tx, ty - 1, rx - 4, ry - 3, LIME)
        for deg in range(180, 360, 4):
            rad = math.radians(deg)
            sx = tx + math.cos(rad) * (rx - 2)
            sy = ty + math.sin(rad) * (ry - 1)
            c.set(sx, sy, CREAM if deg > 210 else GRAY)
    # Central ancient stone stairway climbing straight up the terraces
    c.poly([(82, 188), (85, 110), (96, 110), (104, 188)], INK)
    c.poly([(84, 188), (87, 111), (94, 111), (101, 188)], GRAY)
    for y in range(114, 188, 5):
        t = (y - 110) / 78.0
        sx0 = int(87 - 3 * t)
        sx1 = int(94 + 7 * t)
        c.line(sx0, y, sx1, y, CREAM if (y % 10 == 0) else INK, 1)
    # Foreground tropical ferns
    for fx in range(8, 184, 24):
        if 76 <= fx <= 112:
            continue
        c.line(fx, 191, fx - 10, 174, LIME, 2)
        c.line(fx, 191, fx + 10, 172, GREEN, 2)
    return c.px


def draw_las_lajas():
    """7. Santuario de Las Lajas (Narino): neo-Gothic church over Guaitara gorge."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.25, BLUE), (0.25, 0.56, CYAN), (0.56, 0.72, CREAM)])
    c.anime_cloud(96, 26, 0.85, CREAM, GRAY)
    # Roaring turquoise Guaitara river at bottom of gorge
    c.rect(0, 160, 191, 191, BLUE)
    for y in range(160, 192, 3):
        c.line(48, y, 144, y, CYAN if y % 6 == 0 else CREAM, 2)
    # Craggy vertical canyon cliffs on left & right with layered hanging vines
    c.poly([(0, 0), (54, 0), (62, 48), (66, 92), (58, 140), (56, 191), (0, 191)], NAVY)
    c.poly([(0, 0), (46, 0), (52, 48), (56, 92), (48, 140), (46, 191), (0, 191)], BROWN)
    c.poly([(191, 0), (140, 0), (134, 48), (130, 92), (138, 140), (140, 191), (191, 191)], NAVY)
    c.poly([(191, 0), (148, 0), (142, 48), (140, 92), (148, 140), (150, 191), (191, 191)], BROWN)
    # Vertical rock strata lines
    for rx in (12, 26, 38, 158, 172, 184):
        c.line(rx, 0, rx + (2 if rx < 96 else -2), 191, INK, 1)
    # Organic mossy cliff overhang clusters
    vines = [
        (10, 26, 14), (24, 34, 12), (40, 22, 10), (14, 86, 16), (32, 98, 14),
        (16, 154, 18), (36, 162, 13), (176, 32, 16), (158, 42, 12),
        (168, 104, 16), (182, 118, 14), (166, 158, 18), (182, 170, 13),
    ]
    for vx, vy, vr in vines:
        c.circle(vx + 1, vy + 2, vr, NAVY)
    for vx, vy, vr in vines:
        c.circle(vx, vy, vr - 2, GREEN)
    for vx, vy, vr in vines:
        c.circle(vx - 3, vy - 4, max(4, vr // 2), LIME)
    # Massive stone arched bridge suspended across the canyon abyss
    c.rect(44, 128, 148, 168, GRAY)
    c.rect(44, 128, 148, 132, CREAM)
    # Two dramatic dark bridge arches
    c.ellipse(72, 168, 18, 28, BLUE)
    c.ellipse(120, 168, 18, 28, BLUE)
    c.ellipse(72, 168, 16, 26, CYAN)
    c.ellipse(120, 168, 16, 26, CYAN)
    # Iconic white neo-Gothic basilica rising majestically on the bridge!
    # Main nave
    c.rect(68, 86, 124, 129, CREAM)
    c.rect(108, 86, 124, 129, GRAY)
    # Central tall spire + twin side spires
    spires = [(74, 86, 10, 34), (96, 86, 16, 62), (118, 86, 10, 36)]
    for sx, sy, sw, sh in spires:
        c.poly([(sx - sw // 2, sy), (sx, sy - sh), (sx + sw // 2, sy)], INK)
        c.poly([(sx - sw // 2 + 1, sy), (sx, sy - sh + 2), (sx + sw // 2 - 1, sy)], CREAM)
        c.poly([(sx, sy - sh + 2), (sx + sw // 2 - 1, sy), (sx, sy)], GRAY)
        # Tiny cross finial on top of spire
        c.line(sx, sy - sh - 6, sx, sy - sh, GOLD, 1)
        c.line(sx - 2, sy - sh - 4, sx + 2, sy - sh - 4, GOLD, 1)
    # Gothic pointed windows & rose window
    c.circle(96, 98, 7, BLUE)
    c.circle(96, 98, 4, GOLD)
    for wx in (76, 88, 104, 116):
        c.rect(wx - 2, 108, wx + 2, 124, NAVY)
        c.set(wx, 106, NAVY)
    # Golden glowing portal doorway
    c.rect(91, 114, 101, 128, INK)
    c.rect(93, 116, 99, 128, ORANGE)
    return c.px


def draw_punta_gallinas():
    """8. Punta Gallinas (La Guajira): golden Taroa dunes meeting turquoise sea."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.20, BLUE), (0.20, 0.45, CYAN), (0.45, 0.54, CREAM)])
    # Radiant desert sun
    c.circle(46, 36, 16, GOLD)
    c.circle(46, 36, 11, CREAM)
    c.anime_cloud(136, 32, 0.9, CREAM, GRAY)
    # Endless vivid turquoise Caribbean sea on right & mid horizon
    c.rect(0, 88, 191, 152, BLUE)
    for y in range(90, 150, 3):
        t = (y - 88) / 62.0
        col = CYAN if t < 0.72 else BLUE
        if y % 6 == 0:
            col = CREAM if t > 0.55 else CYAN
        c.line(0, y, 191, y, col, 2)
    # Creamy white diagonal shoreline surf
    c.poly([(0, 160), (96, 130), (191, 112), (191, 124), (104, 146), (0, 182)], CREAM)
    c.poly([(0, 166), (98, 136), (191, 118), (191, 122), (100, 142), (0, 174)], CYAN)
    # Dramatic golden-orange Taroa sand dunes sloping straight into the waves!
    c.poly([(0, 106), (62, 102), (118, 128), (156, 154), (191, 191), (0, 191)], GOLD)
    # Sculpted cel-shaded dune ridge shadows
    c.poly([(62, 102), (82, 132), (118, 164), (138, 191), (0, 191), (0, 142)], ORANGE)
    c.poly([(62, 102), (118, 128), (156, 154), (191, 191), (116, 191), (78, 136)], GOLD)
    # Foreground secondary sunlit dune crest
    c.poly([(0, 152), (48, 142), (98, 166), (132, 191), (0, 191)], GOLD)
    c.poly([(0, 172), (48, 142), (56, 191), (0, 191)], ORANGE)
    # Crisp wind-rippled sand lines clipped inside left shadow dunes
    for idx, y in enumerate(range(118, 188, 10)):
        rx1 = min(66, 30 + idx * 5)
        c.line(6, y, rx1, y + 3, CREAM if idx % 2 == 0 else BROWN, 1)
    # Tiny distant lighthouse & silhouette sailboat for iconic scale
    c.rect(162, 74, 167, 88, CREAM)
    c.rect(162, 78, 167, 82, RED)
    c.circle(164, 72, 3, GOLD)
    c.poly([(114, 106), (126, 106), (122, 110), (116, 110)], BROWN)
    c.poly([(120, 94), (120, 105), (127, 105)], CREAM)
    # Crisp anime wind streaks in sky
    c.line(74, 56, 106, 56, CREAM, 1)
    c.line(82, 62, 122, 62, CREAM, 1)
    return c.px


def draw_nevado_ruiz():
    """9. Nevado del Ruiz (Caldas/Tolima): snowy volcano over frailejones at dawn."""
    c = Canvas(192, 192, BLUE)
    # Magical Andean sunrise gradient
    c.sky_bands([
        (0.0, 0.16, NAVY), (0.16, 0.30, BLUE),
        (0.30, 0.44, MAGENTA), (0.44, 0.56, ORANGE), (0.56, 0.68, GOLD),
    ])
    c.circle(144, 82, 18, CREAM)
    c.circle(144, 82, 14, GOLD)
    # Soft drifting volcanic steam plume rising right into the dawn sky
    for ox, oy, rx, ry in [(96, 48, 12, 7), (108, 40, 18, 9), (126, 34, 22, 10), (146, 28, 18, 7)]:
        c.ellipse(ox, oy + 3, rx, ry, GRAY)
        c.ellipse(ox, oy, rx, ry, CREAM)
    # Towering snow-capped volcanic cone
    c.poly([(0, 134), (48, 98), (80, 56), (112, 56), (146, 98), (191, 130), (191, 191), (0, 191)], NAVY)
    # Sunlit right dawn slope & dark shadowed left slope
    c.poly([(96, 56), (112, 56), (146, 98), (191, 130), (191, 142), (104, 142)], BROWN)
    # Thick gleaming anime snow cap with jagged glacial tongues
    c.poly([
        (80, 56), (112, 56), (138, 90), (122, 86), (112, 102),
        (98, 88), (86, 106), (74, 88), (58, 96),
    ], CREAM)
    c.poly([
        (96, 56), (112, 56), (138, 90), (122, 86), (112, 102), (98, 88),
    ], GOLD)
    c.poly([(80, 56), (92, 56), (82, 88), (66, 92), (58, 96)], GRAY)
    # Foreground paramo rolling hills
    c.mountain_ridge(144, [(0, 126), (52, 118), (96, 136), (148, 120), (191, 134)], GREEN, NAVY, LIME)
    c.rect(0, 148, 191, 191, NAVY)
    c.mountain_ridge(166, [(0, 152), (64, 142), (128, 156), (191, 146)], GREEN, INK, LIME)
    # Iconic Colombian paramo frailejones (Espeletia) rosettes!
    frailejones = [(28, 168, 1.0), (62, 178, 1.2), (122, 172, 1.05), (160, 166, 1.15), (92, 184, 0.85)]
    for fx, fy, sc in frailejones:
        # Fuzzy dark trunk
        c.rect(fx - 3 * sc, fy - 16 * sc, fx + 3 * sc, fy + 16 * sc, BROWN)
        c.rect(fx - 2 * sc, fy - 14 * sc, fx + 2 * sc, fy + 16 * sc, INK)
        # Pale velvety silver-lime leaf rosette
        for deg in range(0, 360, 30):
            rad = math.radians(deg)
            lx = fx + math.cos(rad) * 11 * sc
            ly = fy - 18 * sc + math.sin(rad) * 7 * sc
            c.line(fx, fy - 18 * sc, lx, ly, CREAM if deg % 60 == 0 else LIME, max(2, int(2.5 * sc)))
        c.circle(fx, fy - 18 * sc, 4 * sc, GOLD)
    return c.px


def draw_barichara():
    """10. Barichara (Santander): clay roofs, cobblestone street, Suarez canyon."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.28, BLUE), (0.28, 0.56, CYAN), (0.56, 0.72, CREAM)])
    c.anime_cloud(54, 28, 0.85, CREAM, GRAY)
    c.anime_cloud(150, 40, 0.7, CREAM, GRAY)
    # Distant layered Suarez canyon vista
    c.mountain_ridge(104, [(0, 74), (48, 60), (96, 78), (144, 58), (191, 72)], BLUE, NAVY, CYAN)
    c.mountain_ridge(118, [(0, 92), (56, 80), (108, 96), (160, 76), (191, 88)], ORANGE, BROWN, GOLD)
    c.mountain_ridge(130, [(0, 108), (74, 98), (132, 110), (191, 96)], GREEN, NAVY, LIME)
    # Warm sunlit cobblestone street receding straight toward the canyon lookout!
    c.poly([(0, 191), (84, 108), (112, 108), (191, 191)], GRAY)
    for y in range(110, 192, 6):
        t = (y - 108) / 84.0
        x0 = int(84 - 84 * t)
        x1 = int(112 + 79 * t)
        c.line(x0, y, x1, y, INK, 1)
        step = max(4, int(5 + 11 * t))
        off = step // 2 if ((y // 6) % 2) else 0
        for x in range(x0 + off, x1, step):
            c.line(x, y, x, min(191, y + 6), INK, 1)
    # Left row of whitewashed colonial houses with terracotta clay roofs
    c.poly([(0, 191), (0, 66), (80, 98), (80, 122)], CREAM)
    c.poly([(0, 66), (0, 44), (88, 92), (80, 98)], RED)
    for rx in range(0, 82, 8):
        c.line(rx, 44 + rx * 48 // 88, rx + 2, 66 + rx * 32 // 80, ORANGE, 2)
        c.line(rx + 4, 44 + rx * 48 // 88, rx + 5, 66 + rx * 32 // 80, INK, 1)
    # Colonial dark-brown windows & heavy door on left facade
    c.rect(12, 108, 36, 160, BROWN)
    c.rect(15, 112, 33, 158, INK)
    c.rect(48, 102, 62, 124, GREEN)
    c.rect(50, 104, 60, 122, BROWN)
    # Right row of colonial houses + charming bell tower in distance
    c.poly([(191, 191), (191, 70), (114, 100), (114, 124)], CREAM)
    c.poly([(191, 70), (191, 48), (108, 94), (114, 100)], RED)
    for rx in range(112, 191, 8):
        c.line(rx, 92 - (rx - 108) * 44 // 83, rx - 2, 100 - (rx - 114) * 30 // 77, ORANGE, 2)
    c.rect(144, 104, 170, 156, BROWN)
    c.rect(148, 108, 166, 154, INK)
    c.rect(124, 104, 136, 122, ORANGE)
    # Iconic stone church bell tower rising above the horizon
    c.rect(94, 58, 118, 96, ORANGE)
    c.rect(108, 58, 118, 96, RED)
    c.poly([(92, 58), (106, 40), (120, 58)], BROWN)
    c.rect(102, 64, 110, 76, INK)
    c.line(106, 33, 106, 40, GOLD, 2)
    c.line(103, 36, 109, 36, GOLD, 1)
    # Blooming magenta tree peeking over courtyard wall
    c.circle(78, 84, 12, GREEN)
    c.circle(76, 80, 7, MAGENTA)
    c.circle(74, 78, 3, CREAM)
    # Soft white edge kerbs tucked cleanly beneath doorway bottoms
    c.line(0, 191, 82, 112, CREAM, 2)
    c.line(191, 191, 112, 112, CREAM, 2)
    # Re-draw crisp bottom doorstep base on house facades so kerbs never cross doors
    c.rect(12, 108, 36, 160, BROWN)
    c.rect(15, 112, 33, 158, INK)
    c.rect(144, 104, 170, 156, BROWN)
    c.rect(148, 108, 166, 154, INK)
    return c.px


LANDSCAPE_FUNCS = [
    draw_cano_cristales,
    draw_piedra_penol,
    draw_valle_cocora,
    draw_ciudad_amurallada,
    draw_desierto_tatacoa,
    draw_ciudad_perdida,
    draw_las_lajas,
    draw_punta_gallinas,
    draw_nevado_ruiz,
    draw_barichara,
]


# =============================================================================
# DOWNSCALING, QUANTIZATION & DITHERING PIPELINES
# =============================================================================
def downsample_grid(idx_grid, dst_w, dst_h):
    """Mode-aware majority downsampling that preserves crisp anime silhouettes."""
    src_h = len(idx_grid)
    src_w = len(idx_grid[0])
    out = []
    for dy in range(dst_h):
        y0 = dy * src_h // dst_h
        y1 = max(y0 + 1, (dy + 1) * src_h // dst_h)
        row = []
        for dx in range(dst_w):
            x0 = dx * src_w // dst_w
            x1 = max(x0 + 1, (dx + 1) * src_w // dst_w)
            counts = Counter()
            for sy in range(y0, y1):
                srow = idx_grid[sy]
                for sx in range(x0, x1):
                    counts[srow[sx]] += 1
            row.append(counts.most_common(1)[0][0])
        out.append(row)
    return out


def quantize_block(block_indices, max_colors):
    """Quantize a tile/block of palette indices to at most max_colors."""
    counts = Counter(c for row in block_indices for c in row)
    if len(counts) <= max_colors:
        return [list(row) for row in block_indices]
    keep = [c for c, _ in counts.most_common(max_colors)]
    keep_rgb = [PALETTE_RGB[c] for c in keep]
    cache = {}
    for c in counts:
        rgb = PALETTE_RGB[c]
        best = min(range(len(keep)), key=lambda i: color_dist2(rgb, keep_rgb[i]))
        cache[c] = keep[best]
    return [[cache[c] for c in row] for row in block_indices]


def quantize_by_blocks(idx_grid, block_size, max_colors):
    h = len(idx_grid)
    w = len(idx_grid[0])
    out = [[0] * w for _ in range(h)]
    for by in range(0, h, block_size):
        for bx in range(0, w, block_size):
            blk = [row[bx:bx + block_size] for row in idx_grid[by:by + block_size]]
            q = quantize_block(blk, max_colors)
            for y in range(len(q)):
                for x in range(len(q[y])):
                    out[by + y][bx + x] = q[y][x]
    return out


def dither_to_gb_dmg(idx_grid):
    """Convert palette-index grid to 4-shade Game Boy DMG RGB using 4x4 Bayer ordered dithering."""
    h = len(idx_grid)
    w = len(idx_grid[0])
    shade_grid = [[0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            v = luma(PALETTE_RGB[idx_grid[y][x]]) / 255.0
            # Gentle S-curve contrast boost so anime landmarks stay super crisp on GB
            v = max(0.0, min(1.0, (v - 0.08) * 1.16))
            threshold = (BAYER4[y & 3][x & 3] + 0.5) / 16.0
            scaled = v * 3.0 + (threshold - 0.5) * 0.65
            shade = max(0, min(3, int(round(scaled))))
            shade_grid[y][x] = shade
    return shade_grid


def gb_shades_to_rgb(shade_grid):
    return [[GB_DMG_RGB[s] for s in row] for row in shade_grid]


# =============================================================================
# SHARED TILE DICTIONARY COMPRESSION (SNES sprites, NGPC/GB metatiles)
# =============================================================================
def extract_16x16_tiles(grid):
    """Split a square pixel grid (mult of 16) into row-major list of 16x16 tuples."""
    n = len(grid) // 16
    tiles = []
    for ty in range(n):
        for tx in range(n):
            t = tuple(tuple(grid[ty * 16 + y][tx * 16 + x] for x in range(16)) for y in range(16))
            tiles.append(t)
    return tiles


def tile_quadrants(tile16):
    qs = []
    for qy in (0, 8):
        for qx in (0, 8):
            qs.append(tuple(tuple(tile16[qy + y][qx + x] for x in range(8)) for y in range(8)))
    return qs


def build_shared_tile_dict(all_landscape_tiles, max_tiles, color_dist_fn,
                           reserved_tiles=None, max_unique_8x8=None):
    """Greedy medoid/frequency dictionary builder selecting representative 16x16 tiles.

    For GB, enforces max_unique_8x8 so background tiles + font + sprites <= 256!
    """
    chosen = list(reserved_tiles) if reserved_tiles else []
    qset = set()
    for t in chosen:
        qset.update(tile_quadrants(t))

    # Count unique tiles globally
    counts = Counter()
    for lvl_tiles in all_landscape_tiles:
        for t in lvl_tiles:
            counts[t] += 1

    # Always include exact matches first? Collect candidates sorted by frequency
    candidates = [t for t, _ in counts.most_common()]

    def tile_err(a, b):
        # Sample 8x8 stride (64 pts) for fast accurate visual error
        err = 0
        for y in range(0, 16, 2):
            ar = a[y]
            br = b[y]
            for x in range(0, 16, 2):
                err += color_dist_fn(ar[x], br[x])
        return err

    def new_8x8_count(tile):
        qs = set(tile_quadrants(tile))
        return len(qs - qset)

    # First ensure every landscape gets at least its most distinctive tiles
    chosen_set = set(chosen)
    if max_unique_8x8 is None:
        # Farthest-point greedy selection weighted by frequency (SNES & NGPC)
        # Seed with most frequent distinct tiles across levels
        if not chosen and candidates:
            chosen.append(candidates[0])
            chosen_set.add(candidates[0])
        min_err = {t: tile_err(t, chosen[0]) for t in candidates}
        while len(chosen) < max_tiles:
            best_t = None
            best_score = -1.0
            for t in candidates:
                if t in chosen_set:
                    continue
                score = min_err[t] * (1.0 + math.log(counts[t] + 1))
                if score > best_score:
                    best_score = score
                    best_t = t
            if best_t is None or best_score <= 0:
                break
            chosen.append(best_t)
            chosen_set.add(best_t)
            for t in candidates:
                e = tile_err(t, best_t)
                if e < min_err[t]:
                    min_err[t] = e
    else:
        # GB mode: strict 8x8 deduplication budget!
        # First pass: add any candidate tile that costs 0 new 8x8 tiles (free reuse!)
        # Interleaved with farthest-point selection weighted by error / (1 + cost)
        min_err = {}
        for t in candidates:
            if chosen:
                min_err[t] = min(tile_err(t, c) for c in chosen)
            else:
                min_err[t] = 1e9
        while len(chosen) < max_tiles:
            best_t = None
            best_score = -1.0
            best_cost = 0
            for t in candidates:
                if t in chosen_set:
                    continue
                cost = new_8x8_count(t)
                if len(qset) + cost > max_unique_8x8:
                    continue
                # Strongly reward tiles that share existing 8x8 quadrants
                score = (min_err[t] * (1.0 + 0.5 * math.log(counts[t] + 1))) / (cost + 0.35)
                if score > best_score:
                    best_score = score
                    best_t = t
                    best_cost = cost
            if best_t is None:
                break
            chosen.append(best_t)
            chosen_set.add(best_t)
            qset.update(tile_quadrants(best_t))
            for t in candidates:
                e = tile_err(t, best_t)
                if e < min_err[t]:
                    min_err[t] = e

    # Map every tile of every landscape to its nearest chosen dictionary tile
    # Reserved tiles (index 0..len(reserved)-1) are NOT picked for art unless needed
    art_start = len(reserved_tiles) if reserved_tiles else 0
    art_indices = list(range(art_start, len(chosen)))
    if not art_indices:
        art_indices = [0]
    mapped_levels = []
    cache = {}
    for lvl_tiles in all_landscape_tiles:
        mapped = []
        for t in lvl_tiles:
            if t not in cache:
                cache[t] = min(art_indices, key=lambda idx: tile_err(t, chosen[idx]))
            mapped.append(cache[t])
        mapped_levels.append(mapped)
    return chosen, mapped_levels, len(qset)


# =============================================================================
# UI SPRITES (strict 16x16, <=3 opaque colors per 8x8 quadrant for GB/NGPC)
# =============================================================================
def build_ui_sprites(mode):
    """Build crisp 16x16 cursor corners, slide highlight frame, and 2 sparkle frames."""
    if mode == "gb":
        hi = GB_DMG_RGB[3] + (255,)
        mid = GB_DMG_RGB[2] + (255,)
        dk = GB_DMG_RGB[0] + (255,)
    else:
        hi = PALETTE_RGB[CREAM] + (255,)
        mid = PALETTE_RGB[GOLD] + (255,)
        dk = PALETTE_RGB[INK] + (255,)

    def from_ascii(rows):
        lut = {".": TRANS, "W": hi, "Y": mid, "K": dk}
        return [[lut[ch] for ch in r] for r in rows]

    tl = from_ascii([
        "KKKKKKKKKKKK....",
        "KYYYYYYYYYYK....",
        "KYWWWWWWWWYK....",
        "KYWKKKKKKKYK....",
        "KYWK....KKKK....",
        "KYWK............",
        "KYWK............",
        "KYWK............",
        "KYWK............",
        "KYWK............",
        "KYWK............",
        "KKKK............",
        "................",
        "................",
        "................",
        "................",
    ])
    tr = [list(reversed(r)) for r in tl]
    bl = list(reversed(tl))
    br = [list(reversed(r)) for r in bl]

    slide_frame = from_ascii([
        "KKKKKKKKKKKKKKKK",
        "KYWWWWWWWWWWWWYK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KWK..........KWK",
        "KYWWWWWWWWWWWWYK",
        "KKKKKKKKKKKKKKKK",
    ])

    sparkle0 = from_ascii([
        ".......KK.......",
        "......KWWK......",
        "......KWWK......",
        ".....KWYYWK.....",
        ".....KWYYWK.....",
        "...KKWYWWYWKK...",
        ".KKWWYWWWWYWWKK.",
        "KWWWWWWWWWWWWWWK",
        "KWWWWWWWWWWWWWWK",
        ".KKWWYWWWWYWWKK.",
        "...KKWYWWYWKK...",
        ".....KWYYWK.....",
        ".....KWYYWK.....",
        "......KWWK......",
        "......KWWK......",
        ".......KK.......",
    ])

    sparkle1 = from_ascii([
        "................",
        "................",
        "...KK......KK...",
        "..KWWK....KWWK..",
        "...KK.KYYK.KK...",
        ".....KWWWWK.....",
        "....KYWWWWYK....",
        "....KYWWWWYK....",
        "....KYWWWWYK....",
        "....KYWWWWYK....",
        ".....KWWWWK.....",
        "...KK.KYYK.KK...",
        "..KWWK....KWWK..",
        "...KK......KK...",
        "................",
        "................",
    ])

    return {
        "cursor_tl.png": tl,
        "cursor_tr.png": tr,
        "cursor_bl.png": bl,
        "cursor_br.png": br,
        "slide_frame.png": slide_frame,
        "sparkle_0.png": sparkle0,
        "sparkle_1.png": sparkle1,
    }


def make_reserved_tiles_palette():
    """Return [empty_gap_tile, gallery_border_tile] in palette indices."""
    empty = [[INK for _ in range(16)] for _ in range(16)]
    for y in range(1, 15):
        for x in range(1, 15):
            empty[y][x] = NAVY if ((x + y) % 4 == 0) else INK
    empty = tuple(tuple(r) for r in empty)

    # Calm Andean lattice: deep-brown field with a warm gold/terracotta weave
    # every 4 px and a red rim, matching the GB border's rhythm in colour.
    border = [[BROWN for _ in range(16)] for _ in range(16)]
    for y in range(16):
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                border[y][x] = RED
            elif x in (1, 14) or y in (1, 14):
                border[y][x] = ORANGE
            elif (x % 4 == 2 and y % 2 == 0) or (y % 4 == 2 and x % 2 == 0):
                border[y][x] = GOLD
            elif (x + y) % 8 == 0:
                border[y][x] = ORANGE
    border = tuple(tuple(r) for r in border)
    return [empty, border]


def make_reserved_tiles_gb():
    """Return [empty_gap_tile, gallery_border_tile] in 4-shade GB indices (0..3)."""
    empty = [[0 for _ in range(16)] for _ in range(16)]
    for y in range(1, 15):
        for x in range(1, 15):
            if x in (1, 14) or y in (1, 14):
                empty[y][x] = 1
            elif (x % 4 == 0 and y % 4 == 0):
                empty[y][x] = 1
    empty = tuple(tuple(r) for r in empty)

    # Calm Andean lattice: dark field, a light weave every 4 px and a bright
    # rim, so a full-screen border reads as texture instead of checkerboard.
    border = [[0 for _ in range(16)] for _ in range(16)]
    for y in range(16):
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                border[y][x] = 2
            elif x in (1, 14) or y in (1, 14):
                border[y][x] = 1
            elif (x % 4 == 2 and y % 2 == 0) or (y % 4 == 2 and x % 2 == 0):
                border[y][x] = 1
    border = tuple(tuple(r) for r in border)
    return [empty, border]


def write_tileset_sheet(path, tiles_rgba):
    """Write a horizontal strip PNG (N*16 x 16) for GB/NGPC/SNES BG1."""
    count = len(tiles_rgba)
    w = count * 16
    rows = [[] for _ in range(16)]
    for t in tiles_rgba:
        for y in range(16):
            rows[y].extend(t[y])
    save_rgba_png(path, w, 16, rows)


def write_tiled_json_and_tsj(map_path: Path, tsj_path: Path, tileset_rel: str,
                             tile_count: int, grid_data: list[int], snes_unscaled=False):
    tsj = {
        "columns": tile_count,
        "image": tileset_rel,
        "imageheight": 16,
        "imagewidth": tile_count * 16,
        "margin": 0,
        "name": tsj_path.stem,
        "spacing": 0,
        "tilecount": tile_count,
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tiles": [],
        "tilewidth": 16,
        "type": "tileset",
        "version": "1.10",
    }
    tsj_path.parent.mkdir(parents=True, exist_ok=True)
    tsj_path.write_text(json.dumps(tsj, indent=2) + "\n", encoding="utf-8")

    tmap = {
        "compressionlevel": -1,
        "height": 15,
        "infinite": False,
        "layers": [
            {
                "data": grid_data,
                "height": 15,
                "id": 1,
                "name": "ground",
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
        "tilesets": [{"firstgid": 1, "source": tsj_path.name}],
        "tilewidth": 16,
        "type": "map",
        "version": "1.10",
        "width": 40,
    }
    if snes_unscaled:
        tmap["properties"] = [{"name": "snes_unscaled", "type": "bool", "value": True}]
    map_path.write_text(json.dumps(tmap, indent=2) + "\n", encoding="utf-8")


# =============================================================================
# AUDIO (.m8t) - Andean / Colombian Chiptune Tones
# =============================================================================
def generate_audio():
    DIR_AUDIO.mkdir(parents=True, exist_ok=True)
    # Crisp woody slide click (plays first on GB/NGPC too!)
    (DIR_AUDIO / "slide.m8t").write_text(
        "# Crisp sliding stone/wood tile click\n"
        "523 1\n"
        "659 1\n",
        encoding="ascii",
    )
    # Low blocked bump thud
    (DIR_AUDIO / "bump.m8t").write_text(
        "# Blocked piece thud\n"
        "147 2\n"
        "110 2\n",
        encoding="ascii",
    )
    # Joyful victory fanfare (Cumbia/Bambuco major arpeggio)
    (DIR_AUDIO / "win.m8t").write_text(
        "# Colombian landmark revealed fanfare\n"
        "523 3\n"
        "659 3\n"
        "784 3\n"
        "1047 6\n"
        "784 3\n"
        "1047 10\n",
        encoding="ascii",
    )
    # Compact cheerful Andean/tropical melody (keeps SNES SPC700 BRR small!)
    (DIR_AUDIO / "bgm_colombia.m8t").write_text(
        "# Andean Bambuco / Cumbia chiptune loop\n"
        "392 4\n"
        "494 4\n"
        "587 4\n"
        "523 4\n"
        "494 4\n"
        "392 4\n"
        "330 4\n"
        "392 6\n"
        "0 2\n"
        "440 4\n"
        "523 4\n"
        "659 4\n"
        "587 4\n"
        "523 4\n"
        "440 4\n"
        "392 8\n"
        "0 4\n",
        encoding="ascii",
    )


# =============================================================================
# VERIFIED SOLVABLE PERMUTATIONS (inversion parity guaranteed!)
# =============================================================================
def is_solvable(perm, size):
    """Exact mathematical solvability check for N x N sliding puzzle."""
    blank = size * size - 1
    flat = [v for v in perm if v != blank]
    inversions = 0
    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            if flat[i] > flat[j]:
                inversions += 1
    if size % 2 == 1:
        return (inversions % 2) == 0
    blank_idx = perm.index(blank)
    blank_row_from_bottom = size - (blank_idx // size)
    return ((inversions + blank_row_from_bottom) % 2) == 1


def make_solvable_seed(size, moves_count, seed):
    """Walk backwards from solved board with valid moves — 100% solvable."""
    blank = size * size - 1
    board = list(range(size * size))
    empty = blank
    prev = -1
    s = seed
    for _ in range(moves_count):
        r, c = divmod(empty, size)
        neighbors = []
        if r > 0:
            neighbors.append(empty - size)
        if r < size - 1:
            neighbors.append(empty + size)
        if c > 0:
            neighbors.append(empty - 1)
        if c < size - 1:
            neighbors.append(empty + 1)
        if prev in neighbors and len(neighbors) > 1:
            neighbors.remove(prev)
        s = (s * 1103515245 + 12345) & 0x7FFFFFFF
        nxt = neighbors[(s >> 16) % len(neighbors)]
        board[empty], board[nxt] = board[nxt], board[empty]
        prev = empty
        empty = nxt
    if board == list(range(size * size)):
        # Guarantee at least one move away from solved
        nxt = empty - 1 if (empty % size) > 0 else empty + 1
        board[empty], board[nxt] = board[nxt], board[empty]
    assert is_solvable(board, size), f"Impossible puzzle generated for size={size}, seed={seed}!"
    return board


# =============================================================================
# MAIN PIPELINE
# =============================================================================
def build_desktop_tileset(landscapes_192):
    """Pack all 10 full 192x192 landscapes (12x12 cells each) + 4 utility tiles
    into assets/desktop/desktop_tiles.png (192 x 1936 -> 12 cols x 121 rows)."""
    cols = 12
    util_rows = 1
    total_rows = 10 * 12 + util_rows
    width = cols * 16
    height = total_rows * 16
    rows = [[PALETTE_RGB[INK] + (255,) for _ in range(width)] for _ in range(height)]

    for lvl, grid in enumerate(landscapes_192):
        y_off = lvl * 12 * 16
        for y in range(192):
            src_row = grid[y]
            dst_row = rows[y_off + y]
            for x in range(192):
                dst_row[x] = PALETTE_RGB[src_row[x]] + (255,)

    # Utility row (row 120, GIDs 1441..1444)
    util_y = 10 * 12 * 16
    empty, border = make_reserved_tiles_palette()
    # 1441: empty recessed slot
    for y in range(16):
        for x in range(16):
            rows[util_y + y][x] = PALETTE_RGB[empty[y][x]] + (255,)
    # 1442: gallery border tile
    for y in range(16):
        for x in range(16):
            rows[util_y + y][16 + x] = PALETTE_RGB[border[y][x]] + (255,)
    # 1443: subtle dark woven backdrop tile (Andean background)
    for y in range(16):
        for x in range(16):
            c = INK
            if (x + y) % 8 == 0:
                c = NAVY
            elif x == 8 and y == 8:
                c = BROWN
            rows[util_y + y][32 + x] = PALETTE_RGB[c] + (255,)
    # 1444: bright gold corner frame accent
    for y in range(16):
        for x in range(16):
            c = NAVY
            if x in (0, 15) or y in (0, 15):
                c = GOLD
            elif x in (1, 14) or y in (1, 14):
                c = ORANGE
            rows[util_y + y][48 + x] = PALETTE_RGB[c] + (255,)

    save_rgba_png(DIR_DESKTOP / "desktop_tiles.png", width, height, rows)


def build_snes_frame_map():
    """Build SNES 40x15 unscaled BG1 gallery frame map (visible 16x14 = 256x224)."""
    # Tiles: 1=dark Andean bg, 2=inner frame wood/gold, 3=recessed puzzle slot, 4=gold accent
    tiles = []
    # Tile 1: dark indigo woven backdrop
    t1 = [[PALETTE_RGB[INK if (x + y) % 6 != 0 else NAVY] + (255,) for x in range(16)] for y in range(16)]
    tiles.append(t1)
    # Tile 2: Colombian terracotta/gold gallery border
    _, border = make_reserved_tiles_palette()
    t2 = [[PALETTE_RGB[border[y][x]] + (255,) for x in range(16)] for y in range(16)]
    tiles.append(t2)
    # Tile 3: recessed empty slot inside puzzle area
    empty, _ = make_reserved_tiles_palette()
    t3 = [[PALETTE_RGB[empty[y][x]] + (255,) for x in range(16)] for y in range(16)]
    tiles.append(t3)
    # Tile 4: warm gold corner diamond
    t4 = []
    for y in range(16):
        r = []
        for x in range(16):
            d = abs(x - 7.5) + abs(y - 7.5)
            if d < 3.5:
                c = GOLD
            elif d < 5.5:
                c = ORANGE
            elif x in (0, 15) or y in (0, 15):
                c = INK
            else:
                c = BROWN
            r.append(PALETTE_RGB[c] + (255,))
        t4.append(r)
    tiles.append(t4)

    write_tileset_sheet(DIR_SNES / "frame_tiles.png", tiles)

    data = [1] * (40 * 15)
    # Visible SNES unscaled viewport is cols 0..15, rows 0..13 (256x224)
    # Gallery border around cols 3..12, rows 2..11 (160x160 outer; center 128x128 or 144x144!)
    for r in range(2, 12):
        for c in range(3, 13):
            if r in (2, 11) or c in (3, 12):
                if (r in (2, 11)) and (c in (3, 12)):
                    data[r * 40 + c] = 4
                else:
                    data[r * 40 + c] = 2
            else:
                data[r * 40 + c] = 3
    write_tiled_json_and_tsj(
        ROOT / "assets/maps/frame_snes.json",
        ROOT / "assets/maps/frame_tiles_snes.tsj",
        "../snes/frame_tiles.png",
        len(tiles),
        data,
        snes_unscaled=True,
    )
    # Genesis / PS1 draw the same gallery on a native 320-wide screen:
    # ring at cols 5..14, centred, with the 128x128 board slot inside.
    # Genesis BG_A is scrolled down 16 px (row 3 -> screen y 32); PS1 is not.
    for name, row0 in (("frame_genesis.json", 3), ("frame_ps1.json", 2)):
        native = [1] * (40 * 15)
        for r in range(row0, row0 + 10):
            for c in range(5, 15):
                if r in (row0, row0 + 9) or c in (5, 14):
                    native[r * 40 + c] = 4 if (r in (row0, row0 + 9) and c in (5, 14)) else 2
                else:
                    native[r * 40 + c] = 3
        write_tiled_json_and_tsj(
            ROOT / f"assets/maps/{name}",
            ROOT / "assets/maps/frame_tiles_snes.tsj",
            "../snes/frame_tiles.png",
            len(tiles),
            native,
            snes_unscaled=True,
        )


def build_maco_destinations_file(snes_maps_4, snes_maps_3, gb_maps, ngpc_maps,
                                 seeds_3, seeds_4):
    """Emit complete examples/hard/colombia_slider/data/colombia_destinations.maco."""
    lines = [
        "// Auto-generated by tools/generate_colombia_slider_assets.py.",
        "// 10 iconic Colombian destinations, verified solvable 3x3 & 4x4 permutations",
        "// (exact inversion parity checked), and compact tile lookup tables.",
        "",
        "// Destination labels live in draw_text literals inside TileCursor.ON_UPDATE",
        "// (all 4 targets) and dest_name string on Desktop.",
        "",
    ]

    def emit_seed_chunk(func_name, seeds, dim, level_range):
        lines.append(f"FUNCTION {func_name}() {{")
        for lvl in level_range:
            s = seeds[lvl]
            assert is_solvable(s, dim)
            lines.append(f"    if (current_level == {lvl}) {{")
            for idx, val in enumerate(s):
                lines.append(f"        board[{idx}] = {val};")
            lines.append("    }")
        lines.append("}")
        lines.append("")

    # Split into 4 small helpers so each function fits inside an 8 KiB MMC3
    # PRG code bank on NES.
    emit_seed_chunk("puzzle_load_seed_3a", seeds_3, 3, range(0, 5))
    emit_seed_chunk("puzzle_load_seed_3b", seeds_3, 3, range(5, 10))
    emit_seed_chunk("puzzle_load_seed_4a", seeds_4, 4, range(0, 5))
    emit_seed_chunk("puzzle_load_seed_4b", seeds_4, 4, range(5, 10))
    lines += [
        "FUNCTION puzzle_load_seed() {",
        "    // Populates board[0..N*N-1] with a verified solvable permutation.",
        "    if (grid_mode == 3) {",
        "        if (current_level < 5) {",
        "            call(puzzle_load_seed_3a);",
        "        } else {",
        "            call(puzzle_load_seed_3b);",
        "        }",
        "    } else {",
        "        if (current_level < 5) {",
        "            call(puzzle_load_seed_4a);",
        "        } else {",
        "            call(puzzle_load_seed_4b);",
        "        }",
        "    }",
        "    call(puzzle_find_empty);",
        "}",
        "",
    ]

    # --- SNES packed 16x16 sprite tile lookup arrays (2 tiles per 14-bit int!) ---
    # Guard by capability: Genesis/PS1/32-bit sprite targets share the same
    # packed tables (CS_USE_SNES_ARRAYS), not only the SNES itself.
    lines.append("#if CS_USE_SNES_ARRAYS")
    lines.append("FUNCTION snes_init_maps_a() {")
    for lvl in range(5):
        m = snes_maps_4[lvl]
        assert len(m) == 64
        for p in range(32):
            val = m[p * 2] + m[p * 2 + 1] * 72
            lines.append(f"    snes_lvl4[{lvl * 32 + p}] = {val};")
    lines.append("}")
    lines.append("")
    lines.append("FUNCTION snes_init_maps_b() {")
    for lvl in range(5, 10):
        m = snes_maps_4[lvl]
        assert len(m) == 64
        for p in range(32):
            val = m[p * 2] + m[p * 2 + 1] * 72
            lines.append(f"    snes_lvl4[{lvl * 32 + p}] = {val};")
    lines.append("}")
    lines.append("")
    lines.append("FUNCTION snes_init_maps_3x3() {")
    for lvl in range(10):
        m = snes_maps_3[lvl]
        assert len(m) == 36
        for p in range(18):
            val = m[p * 2] + m[p * 2 + 1] * 72
            lines.append(f"    snes_lvl3[{lvl * 18 + p}] = {val};")
    lines.append("}")
    lines.append("#endif")
    lines.append("")
    # Non-array sprite targets (e.g. PCE) use lookup functions with zero array cells.
    lines.append("#if CS_TIER_SPRITE && !CS_USE_SNES_ARRAYS")
    lines.append("FUNCTION snes_lookup_3x3() {")
    lines.append("    tmp_pair = 0;")
    for lvl in range(10):
        m = snes_maps_3[lvl]
        for p in range(18):
            val = m[p * 2] + m[p * 2 + 1] * 72
            if val:
                lines.append(f"    if (tmp_p == {lvl * 18 + p}) {{")
                lines.append(f"        tmp_pair = {val};")
                lines.append("    }")
    lines.append("}")
    lines.append("")
    lines.append("FUNCTION snes_lookup_4x4() {")
    lines.append("    tmp_pair = 0;")
    for lvl in range(10):
        m = snes_maps_4[lvl]
        for p in range(32):
            val = m[p * 2] + m[p * 2 + 1] * 72
            if val:
                lines.append(f"    if (tmp_p == {lvl * 32 + p}) {{")
                lines.append(f"        tmp_pair = {val};")
                lines.append("    }")
    lines.append("}")
    lines.append("#endif")
    lines.append("")

    # --- GB & NGPC packed 8x8 tile lookup functions (0 array cells used!) ---
    for macro, maps, label in [
        ("MACONDO_GB", gb_maps, "gb"),
        # Every colour map-overlay target (NGPC, GBC, NES, SMS, GG, MSX, ...)
        # shares the NGPC tileset and the get_level_tile() lookup.
        ("CS_TIER_OVERLAY && !MACONDO_GB", ngpc_maps, "ngpc"),
    ]:
        lines.append(f"#if {macro}")
        for lvl in range(10):
            m = maps[lvl]
            assert len(m) == 64
            lines.append(f"FUNCTION {label}_pair_l{lvl}() {{")
            lines.append("    tmp_pair = 0;")
            for p in range(32):
                # 1-based GIDs (1..62) packed as g0 + g1 * 64 (max 62*65=4030 << 32767)
                g0 = m[p * 2] + 1
                g1 = m[p * 2 + 1] + 1
                val = g0 + g1 * 64
                lines.append(f"    if (tmp_p == {p}) {{")
                lines.append(f"        tmp_pair = {val};")
                lines.append("        return;")
                lines.append("    }")
            lines.append("}")
            lines.append("")
        lines.append("FUNCTION get_level_tile() {")
        lines.append("    // Input: current_level (0..9), tmp_idx (0..63) -> Output: tmp_tile (1-based GID)")
        lines.append("    tmp_p = tmp_idx / 2;")
        lines.append("    tmp_pair = 0;")
        for lvl in range(10):
            lines.append(f"    if (current_level == {lvl}) {{")
            lines.append(f"        call({label}_pair_l{lvl});")
            lines.append("    }")
        lines.append("    if ((tmp_idx % 2) == 0) {")
        lines.append("        tmp_tile = tmp_pair % 64;")
        lines.append("    } else {")
        lines.append("        tmp_tile = tmp_pair / 64;")
        lines.append("    }")
        lines.append("}")
        lines.append("#endif")
        lines.append("")

    # Desktop helper to update dest_name string
    lines += [
        "#if MACONDO_DESKTOP",
        "FUNCTION update_dest_name() {",
    ]
    for lvl, (_, _, title, _) in enumerate(DESTINATIONS):
        lines.append(f"    if (current_level == {lvl}) {{")
        lines.append(f'        dest_name = "{title}";')
        lines.append("    }")
    lines += [
        "}",
        "#endif",
        "",
    ]

    dest_file = ROOT / "data" / "colombia_destinations.maco"
    dest_file.parent.mkdir(parents=True, exist_ok=True)
    dest_file.write_text("\n".join(lines), encoding="ascii")
    return dest_file


def main():
    print(f"Generating Colombia Slider assets (PIL={HAS_PIL}, NumPy={HAS_NUMPY})...")
    for d in (DIR_DESKTOP, DIR_SNES, DIR_NGPC, DIR_GB, DIR_AUDIO):
        d.mkdir(parents=True, exist_ok=True)

    # 1. Paint all 10 full 192x192 anime pixel-art Colombian landscapes
    landscapes_192 = []
    for (num, slug, title, region), fn in zip(DESTINATIONS, LANDSCAPE_FUNCS):
        idx_grid = fn()
        landscapes_192.append(idx_grid)
        # Verify exact unified 13-color palette usage
        used_colors = {c for row in idx_grid for c in row}
        assert len(used_colors) <= 13, f"{slug} exceeds 13 colors!"
        save_rgba_png(DIR_DESKTOP / f"lvl_{num:02d}_{slug}.png", 192, 192, grid_to_rgba(idx_grid))
        print(f"  [{num:2d}/10] {title:18s} ({region:13s}) - {len(used_colors):2d} colors")

    # 2. Desktop full-fidelity tileset (192 x 1936 = 12 cols x 121 rows) + UI sprites
    build_desktop_tileset(landscapes_192)
    for name, rgba in build_ui_sprites("color").items():
        save_rgba_png(DIR_DESKTOP / name, 16, 16, rgba)

    # 3. SNES 192x192 block-quantized exports (<=4 colors per 16x16 block)
    for (num, slug, _, _), idx_grid in zip(DESTINATIONS, landscapes_192):
        snes_q = quantize_by_blocks(idx_grid, 16, 4)
        save_rgba_png(DIR_SNES / f"lvl_{num:02d}_{slug}.png", 192, 192, grid_to_rgba(snes_q))

    # Build shared 72-tile 16x16 sprite dictionary for SNES (MAX_ASSETS=96 headroom!)
    snes_128 = [downsample_grid(g, 128, 128) for g in landscapes_192]
    snes_96 = [downsample_grid(g, 96, 96) for g in landscapes_192]
    snes_tiles_all = [extract_16x16_tiles(g) for g in snes_128] + [extract_16x16_tiles(g) for g in snes_96]

    def pal_dist(a, b):
        return color_dist2(PALETTE_RGB[a], PALETTE_RGB[b])

    snes_dict, snes_mapped_all, _ = build_shared_tile_dict(
        snes_tiles_all, max_tiles=72, color_dist_fn=pal_dist
    )
    # The composed art fits the 72-slot SNES sprite dictionary exactly; pad
    # with duplicates so the packed pair encoding (t0 + t1 * 72) keeps its
    # fixed radix while real tile indices stay below the used count.
    assert len(snes_dict) <= 72, f"SNES dictionary overflow: {len(snes_dict)} > 72"
    real_snes_tiles = len(snes_dict)
    while len(snes_dict) < 72:
        snes_dict.append(snes_dict[0])
    snes_maps_4 = snes_mapped_all[:10]
    snes_maps_3 = snes_mapped_all[10:]
    for ti, tile in enumerate(snes_dict):
        save_rgba_png(DIR_SNES / f"t_{ti:02d}.png", 16, 16, grid_to_rgba(tile))
    for name, rgba in build_ui_sprites("color").items():
        save_rgba_png(DIR_SNES / name, 16, 16, rgba)
    build_snes_frame_map()
    print(f"  SNES: 10 x 192x192 (4col/16x16) + {len(snes_dict)} shared 16x16 sprite tiles")

    # 4. NGPC 128x128: strictly mapped onto 11 curated 3-color sub-palettes
    # (+ 1 font palette = <=16 K2GE hardware palettes even under greedy packing!)
    NGPC_SUBPALS = [
        (BLUE, CYAN, CREAM),
        (BLUE, NAVY, CREAM),
        (NAVY, INK, CREAM),
        (NAVY, GREEN, LIME),
        (BROWN, GREEN, LIME),
        (BROWN, GRAY, INK),
        (CREAM, GRAY, INK),
        (MAGENTA, GOLD, ORANGE),
        (RED, ORANGE, BROWN),
        (GOLD, ORANGE, CREAM),
        (CYAN, LIME, BLUE),
    ]

    def quantize_to_ngpc_subpals(grid):
        h = len(grid)
        w = len(grid[0])
        out = [[0] * w for _ in range(h)]
        for by in range(0, h, 8):
            for bx in range(0, w, 8):
                blk = [grid[by + y][bx + x] for y in range(8) for x in range(8)]
                best_pal = None
                best_err = 1e18
                for sp in NGPC_SUBPALS:
                    err = 0
                    for c in blk:
                        err += min(color_dist2(PALETTE_RGB[c], PALETTE_RGB[p]) for p in sp)
                    if err < best_err:
                        best_err = err
                        best_pal = sp
                cache = {c: min(best_pal, key=lambda p: color_dist2(PALETTE_RGB[c], PALETTE_RGB[p])) for c in set(blk)}
                for y in range(8):
                    for x in range(8):
                        out[by + y][bx + x] = cache[grid[by + y][bx + x]]
        return out

    ngpc_128 = [quantize_to_ngpc_subpals(g) for g in snes_128]
    for (num, slug, _, _), g in zip(DESTINATIONS, ngpc_128):
        save_rgba_png(DIR_NGPC / f"lvl_{num:02d}_{slug}.png", 128, 128, grid_to_rgba(g))
    reserved_ngpc = make_reserved_tiles_palette()
    ngpc_tiles_all = [extract_16x16_tiles(g) for g in ngpc_128]
    ngpc_dict, ngpc_maps, ngpc_q8 = build_shared_tile_dict(
        ngpc_tiles_all, max_tiles=62, color_dist_fn=pal_dist,
        reserved_tiles=reserved_ngpc
    )
    ngpc_rgba_tiles = [grid_to_rgba(quantize_to_ngpc_subpals([list(r) for r in t])) for t in ngpc_dict]
    write_tileset_sheet(DIR_NGPC / "colombia_tiles.png", ngpc_rgba_tiles)
    for name, rgba in build_ui_sprites("color").items():
        save_rgba_png(DIR_NGPC / name, 16, 16, rgba)
    # Frame map: col 1..8, row 7..14 filled with tile 1 (empty); rest tile 2 (border)
    ngpc_map = [2] * (40 * 15)
    for r in range(7, 15):
        for c in range(1, 9):
            ngpc_map[r * 40 + c] = 1
    write_tiled_json_and_tsj(
        ROOT / "assets/maps/frame_ngpc.json",
        ROOT / "assets/maps/colombia_tiles_ngpc.tsj",
        "../ngpc/colombia_tiles.png",
        len(ngpc_rgba_tiles),
        ngpc_map,
    )
    print(f"  NGPC: 10 x 128x128 (2bpp) + {len(ngpc_dict)} metatiles ({len({q for t in ngpc_dict for q in tile_quadrants(t)})} unique 8x8 BG tiles)")

    # 5. GB 128x128 (4 DMG shades + Bayer 4x4 ordered dithering, strict <=256 total VRAM tiles!)
    gb_128_shades = [dither_to_gb_dmg(g) for g in snes_128]
    for (num, slug, _, _), sg in zip(DESTINATIONS, gb_128_shades):
        save_rgba_png(DIR_GB / f"lvl_{num:02d}_{slug}.png", 128, 128, rgb_grid_to_rgba(gb_shades_to_rgb(sg)))
    reserved_gb = make_reserved_tiles_gb()
    gb_tiles_all = [extract_16x16_tiles(sg) for sg in gb_128_shades]

    def gb_dist(a, b):
        return (a - b) * (a - b)

    # VRAM budget on GB: 1 blank + 64 font + BG unique 8x8 + 28 sprite tiles (7 x 4) <= 255
    # Cap unique 8x8 BG tiles at 152 (leaves generous safety margin!)
    gb_dict, gb_maps, gb_q8 = build_shared_tile_dict(
        gb_tiles_all, max_tiles=62, color_dist_fn=gb_dist,
        reserved_tiles=reserved_gb, max_unique_8x8=158
    )
    gb_rgba_tiles = [rgb_grid_to_rgba(gb_shades_to_rgb(t)) for t in gb_dict]
    write_tileset_sheet(DIR_GB / "colombia_tiles.png", gb_rgba_tiles)
    for name, rgba in build_ui_sprites("gb").items():
        save_rgba_png(DIR_GB / name, 16, 16, rgba)
    gb_map = [2] * (40 * 15)
    for r in range(7, 15):
        for c in range(1, 9):
            gb_map[r * 40 + c] = 1
    write_tiled_json_and_tsj(
        ROOT / "assets/maps/frame_gb.json",
        ROOT / "assets/maps/colombia_tiles_gb.tsj",
        "../gb/colombia_tiles.png",
        len(gb_rgba_tiles),
        gb_map,
    )
    print(f"  GB:   10 x 128x128 (DMG Bayer) + {len(gb_dict)} metatiles ({gb_q8} unique 8x8 BG tiles)")
    assert gb_q8 + 65 + 1 + 28 <= 256, f"GB VRAM overflow: {gb_q8 + 94} > 256"

    # 6. Verify 10 solvable seeds (progressing gently from level 1 to level 10)
    seeds_3 = [make_solvable_seed(3, 6 + i * 3, 101 + i * 37) for i in range(10)]
    seeds_4 = [make_solvable_seed(4, 8 + i * 4, 211 + i * 53) for i in range(10)]

    # 7. Audio .m8t files
    generate_audio()

    # 8. Emit data/colombia_destinations.maco
    dest_file = build_maco_destinations_file(
        snes_maps_4, snes_maps_3, gb_maps, ngpc_maps, seeds_3, seeds_4
    )
    print(f"  MACO: wrote {dest_file.relative_to(ROOT)}")
    print("Done! All assets generated cleanly.")


# =============================================================================
# COMPOSED TILE ART (tools/colombia_art.py)
# The 8x8-stamp compositions are built FROM the shared tile dictionary, so the
# per-console packing (72 SNES 16x16 sprites, 62 GB/NGPC metatiles) represents
# them exactly instead of approximating hand-drawn paintings with a few tiles.
# =============================================================================
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parent))
from colombia_art import LANDSCAPE_FUNCS as _COMPOSED_LANDSCAPES  # noqa: E402
LANDSCAPE_FUNCS[:] = _COMPOSED_LANDSCAPES

if __name__ == "__main__":
    main()
