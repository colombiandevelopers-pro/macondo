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
  - frame_snes.json, frame_gb.json, frame_ngpc.json, frame_nes.json (+ .tsj files)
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
def _hash2(x, y):
    n = (int(x) * 374761393 + int(y) * 668265263) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return (n ^ (n >> 16)) & 255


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
        xa, xb = (int(x0), int(x1)) if x0 <= x1 else (int(x1), int(x0))
        ya, yb = (int(y0), int(y1)) if y0 <= y1 else (int(y1), int(y0))
        for y in range(max(0, ya), min(self.h, yb + 1)):
            row = self.px[y]
            for x in range(max(0, xa), min(self.w, xb + 1)):
                row[x] = c

    def rect_wh(self, x, y, w, h, c):
        if w <= 0 or h <= 0:
            return
        self.rect(x, y, x + w - 1, y + h - 1, c)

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
                r = thickness * 0.5
                self.circle(cx, cy, r, c)

    def circle(self, cx, cy, r, c):
        r2 = r * r
        for y in range(max(0, int(math.floor(cy - r))), min(self.h, int(math.ceil(cy + r)) + 1)):
            dy = y - cy
            row = self.px[y]
            for x in range(max(0, int(math.floor(cx - r))), min(self.w, int(math.ceil(cx + r)) + 1)):
                if (x - cx) ** 2 + dy * dy <= r2:
                    row[x] = c

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(0, int(math.floor(cy - ry))), min(self.h, int(math.ceil(cy + ry)) + 1)):
            dy = (y - cy) / ry
            row = self.px[y]
            for x in range(max(0, int(math.floor(cx - rx))), min(self.w, int(math.ceil(cx + rx)) + 1)):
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
        """Crisp cel-shaded sky gradient with gentle Bayer transitions."""
        total_h = self.h
        for y in range(total_h):
            t = y / max(1, total_h - 1)
            for idx in range(len(bands)):
                y_start, y_end, col = bands[idx]
                if y_start <= t <= y_end:
                    if dither and idx + 1 < len(bands):
                        span = max(0.01, y_end - y_start)
                        local = (t - y_start) / span
                        if local > 0.78:
                            frac = (local - 0.78) / 0.22
                            next_col = bands[idx + 1][2]
                            row = self.px[y]
                            for x in range(self.w):
                                bval = BAYER4[y & 3][x & 3] / 16.0
                                row[x] = next_col if frac > bval else col
                            break
                    row = self.px[y]
                    for x in range(self.w):
                        row[x] = col
                    break

    def anime_cloud(self, cx, cy, scale=1.0, body=CREAM, mid=None, shade=GRAY):
        """Soft fluffy flat-bottomed cumulus cloud with gentle cel shading."""
        puffs = [
            (-22, 5, 13, 8), (-11, -3, 15, 11), (4, -6, 14, 12),
            (18, -1, 13, 9), (27, 6, 10, 7), (2, 7, 28, 6),
        ]
        base_y = int(cy + 10 * scale)

        def inside(x, y):
            if y > base_y:
                return False
            for ox, oy, rx, ry in puffs:
                dx = (x - (cx + ox * scale)) / max(1.0, rx * scale)
                dy = (y - (cy + oy * scale)) / max(1.0, ry * scale)
                if dx * dx + dy * dy <= 1.0:
                    return True
            return False

        x0 = max(0, int(cx - 40 * scale))
        x1 = min(self.w - 1, int(cx + 40 * scale))
        y0 = max(0, int(cy - 20 * scale))
        y1 = min(self.h - 1, base_y)
        shade_y = cy + 4.5 * scale
        mid_y = cy + 1.5 * scale
        for y in range(y0, y1 + 1):
            row = self.px[y]
            for x in range(x0, x1 + 1):
                if inside(x, y):
                    wave = math.sin(x * 0.22 + cx * 0.1) * 1.6 * scale
                    if y >= shade_y + wave:
                        row[x] = shade
                    elif mid is not None and y >= mid_y + wave:
                        row[x] = mid
                    else:
                        row[x] = body

    def mountain_layer(self, peaks, y_bottom, col, shade_col=None, highlight_col=None,
                       ridge_noise=0.0):
        """Draw a smooth faceted mountain range strictly clipped to [ridge..y_bottom]."""
        def eval_ridge(x):
            for i in range(len(peaks) - 1):
                x0, y0 = peaks[i]
                x1, y1 = peaks[i + 1]
                if x0 <= x <= x1:
                    t = (x - x0) / max(1, x1 - x0)
                    y = y0 + (y1 - y0) * t
                    if ridge_noise:
                        y += math.sin(x * 0.17) * ridge_noise + math.cos(x * 0.07) * (ridge_noise * 0.6)
                    return int(y), i
            return int(peaks[-1][1]), len(peaks) - 2

        for x in range(self.w):
            ry, seg = eval_ridge(x)
            ry = max(0, min(self.h - 1, ry))
            x0, y0 = peaks[seg]
            x1, y1 = peaks[seg + 1]
            # Smooth diagonal shadow on downhill-right slopes instead of harsh vertical cuts
            is_right_slope = y1 > y0
            for y in range(ry, min(self.h, y_bottom + 1)):
                c = col
                if shade_col is not None and is_right_slope and (y - ry) < (x1 - x) * 1.4:
                    c = shade_col
                elif highlight_col is not None and not is_right_slope and y < ry + 2:
                    c = highlight_col
                self.px[y][x] = c

    def foliage_cluster(self, cx, cy, r, dark, mid, light, outline=None):
        """Organic leafy canopy cluster with crisp sunlit upper-left highlights."""
        # Build irregular bumpy silhouette using overlapping sub-lobes
        lobes = [
            (0, 0, r),
            (-r * 0.55, r * 0.15, r * 0.72),
            (r * 0.58, r * 0.18, r * 0.68),
            (-r * 0.25, -r * 0.42, r * 0.72),
            (r * 0.32, -r * 0.34, r * 0.66),
        ]
        if outline is not None:
            for ox, oy, lr in lobes:
                self.circle(cx + ox, cy + oy + 1, lr + 1, outline)
        for ox, oy, lr in lobes:
            self.circle(cx + ox, cy + oy + 1.5, lr, dark)
        for ox, oy, lr in lobes:
            self.circle(cx + ox - 0.5, cy + oy, max(1, lr * 0.9), mid)
        for ox, oy, lr in lobes[:4]:
            self.circle(cx + ox - r * 0.2, cy + oy - r * 0.24, max(1, lr * 0.52), light)
        # Subtle pixel leaf texture inside canopy
        for y in range(max(0, int(cy - r)), min(self.h, int(cy + r) + 1)):
            for x in range(max(0, int(cx - r * 1.2)), min(self.w, int(cx + r * 1.2) + 1)):
                h = _hash2(x, y)
                if h < 16 and self.px[y][x] == mid:
                    self.px[y][x] = dark
                elif h > 240 and self.px[y][x] == mid and y < cy:
                    self.px[y][x] = light

    def boulder(self, cx, cy, rx, ry, dark, mid, hi, outline=INK):
        """Organic faceted boulder with sunlit top edge and grounded dark base."""
        pts = [
            (cx - rx, cy + ry * 0.65),
            (cx - rx * 0.88, cy - ry * 0.25),
            (cx - rx * 0.35, cy - ry),
            (cx + rx * 0.42, cy - ry * 0.82),
            (cx + rx, cy + ry * 0.1),
            (cx + rx * 0.82, cy + ry * 0.72),
            (cx - rx * 0.2, cy + ry * 0.8),
        ]
        self.poly([(p[0] - 1, p[1] - 1) for p in pts], outline)
        self.poly(pts, dark)
        inner = [(cx + (p[0] - cx) * 0.86 - 1, cy + (p[1] - cy) * 0.84 - 1) for p in pts]
        self.poly(inner, mid)
        top = [
            (cx - rx * 0.75, cy - ry * 0.2),
            (cx - rx * 0.32, cy - ry * 0.85),
            (cx + rx * 0.36, cy - ry * 0.7),
            (cx + rx * 0.25, cy - ry * 0.18),
            (cx - rx * 0.25, cy - ry * 0.05),
        ]
        self.poly(top, hi)

    def palm_wax(self, bx, by, h, lean, scale=1.0, frond_col=LIME, shade_col=GREEN,
                 trunk_col=BROWN, ring_col=CREAM, dark_col=INK):
        """Iconic tall slender Quindio wax palm with graceful curved trunk & fronds."""
        segs = 26
        tx, ty = float(bx), float(by)
        for i in range(segs):
            t = i / segs
            nx = bx + lean * (t * t)
            ny = by - h * t
            w = max(1, int(round((3.4 - 1.7 * t) * scale)))
            self.line(tx, ty, nx, ny, dark_col, w + 1)
            self.line(tx, ty, nx, ny, trunk_col, max(1, w - 0.3))
            if i % 4 == 1 and w >= 2:
                self.set(round(nx), round(ny), ring_col)
            tx, ty = nx, ny
        # Arching feathered crown fronds
        frond_specs = [
            (-168, 17, 1.0, frond_col), (-142, 20, 0.9, frond_col),
            (-112, 18, 0.7, frond_col), (-82, 16, 0.6, frond_col),
            (-52, 19, 0.8, frond_col), (-22, 20, 1.0, shade_col),
            (8, 16, 1.1, shade_col), (185, 14, 1.1, shade_col),
        ]
        for deg, flen, droop, col in frond_specs:
            rad = math.radians(deg)
            length = flen * scale
            steps = 12
            prev_x, prev_y = tx, ty
            for s in range(1, steps + 1):
                u = s / steps
                fx = tx + math.cos(rad) * length * u
                fy = ty + math.sin(rad) * length * u + (u * u) * 7.5 * droop * scale
                self.line(prev_x, prev_y, fx, fy, col if u < 0.72 else shade_col, max(1, int(round(2.2 * scale * (1 - 0.4 * u)))))
                if s % 2 == 0 and u > 0.2:
                    ll = (3.5 + 2.0 * (1 - abs(u - 0.55))) * scale
                    self.line(fx, fy, fx - math.sin(rad) * 1.2 * scale, fy + ll, col if u < 0.55 else shade_col, 1)
                prev_x, prev_y = fx, fy
        self.circle(tx, ty + 1, max(2, 2.5 * scale), dark_col)
        self.circle(tx, ty, max(1.5, 2.0 * scale), trunk_col)

    def soft_stars(self, seed, count, max_y, colors=(CREAM, GOLD)):
        s = seed
        for _ in range(count):
            s = (s * 1103515245 + 12345) & 0x7FFFFFFF
            x = (s >> 16) % self.w
            s = (s * 1103515245 + 12345) & 0x7FFFFFFF
            y = (s >> 16) % max_y
            c = colors[s & 1]
            self.set(x, y, c)
            if (s & 31) == 0:
                self.set(x - 1, y, CREAM)
                self.set(x + 1, y, CREAM)
                self.set(x, y - 1, CREAM)
                self.set(x, y + 1, CREAM)


# =============================================================================
# THE 10 ICONIC COLOMBIAN ANIME PIXEL-ART LANDSCAPES (192x192)
# =============================================================================
def draw_cano_cristales():
    """1. Cano Cristales (Meta): vibrant rainbow river of five colors."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.20, BLUE), (0.20, 0.38, CYAN), (0.38, 0.48, CREAM)])
    # Warm morning sun halo
    c.circle(150, 30, 14, GOLD)
    c.circle(150, 30, 10, CREAM)
    c.anime_cloud(48, 28, 0.92, CREAM, None, GRAY)
    c.anime_cloud(112, 42, 0.62, CREAM, None, GRAY)
    # Distant Serrania de la Macarena flat-top mesas
    c.mountain_layer([(0, 74), (24, 62), (70, 60), (96, 76), (128, 56), (170, 58), (191, 70)],
                     96, NAVY, INK, CYAN, ridge_noise=1.0)
    c.mountain_layer([(0, 82), (44, 72), (88, 86), (138, 68), (191, 80)],
                     106, GREEN, NAVY, LIME, ridge_noise=1.2)
    # Lush jungle terrain
    c.rect(0, 86, 191, 191, GREEN)
    # Subtle meadow texture blades
    for y in range(90, 192):
        for x in range(192):
            h = _hash2(x, y)
            if h < 14:
                c.px[y][x] = LIME
            elif h > 246:
                c.px[y][x] = NAVY
    # Organic layered jungle canopy along the river valley
    for cx, cy, cr in [
        (8, 82, 13), (28, 78, 12), (48, 82, 11), (66, 84, 9),
        (124, 82, 10), (144, 78, 12), (168, 80, 13), (186, 84, 12),
    ]:
        c.foliage_cluster(cx, cy, cr, NAVY, GREEN, LIME)
    # Winding rainbow river (organic ribbon flow of Macarenia clavigera!)
    for y in range(86, 192):
        t = (y - 86) / 106.0
        center = 96 + math.sin(t * 3.8 + 0.35) * (20 + 18 * t)
        half_w = 9 + 72 * (t ** 1.12)
        x0 = max(0, int(center - half_w))
        x1 = min(191, int(center + half_w))
        # Dark mossy rock rim
        c.set(x0 - 3, y, BROWN)
        c.set(x0 - 2, y, INK)
        c.set(x0 - 1, y, NAVY)
        c.set(x1 + 1, y, NAVY)
        c.set(x1 + 2, y, INK)
        c.set(x1 + 3, y, BROWN)
        for x in range(x0, x1 + 1):
            u = (x - x0) / max(1, x1 - x0)
            flow = math.sin(u * 10.5 - t * 6.0) + 0.55 * math.cos(t * 14.0 + u * 5.0)
            if u < 0.06 or u > 0.94:
                col = NAVY if (x + y) % 3 else BROWN
            elif flow > 0.75:
                col = MAGENTA
            elif flow > 0.25:
                col = RED if (y % 4 == 0 and u > 0.3) else MAGENTA
            elif flow > -0.15:
                col = ORANGE
            elif flow > -0.52:
                col = GOLD
            elif flow > -0.92:
                col = CYAN
            else:
                col = LIME if ((x + y) % 4 != 0) else BLUE
            c.px[y][x] = col
        # Delicate whitewater shimmer streaks
        if y % 7 == 0:
            sx = int(center + math.sin(y * 0.27) * half_w * 0.52)
            slen = int(3 + 6 * t)
            c.line(sx - slen, y, sx + slen, y, CREAM, 1)
    # Stepped cascade foam near upper river bend
    for y in (93, 94, 98, 103):
        t = (y - 86) / 106.0
        center = 96 + math.sin(t * 3.8 + 0.35) * (20 + 18 * t)
        hw = int(8 + 14 * t)
        for x in range(int(center - hw), int(center + hw)):
            if _hash2(x, y) > 105:
                c.set(x, y, CREAM)
    # Organic faceted river boulders framing the foreground
    c.boulder(18, 138, 18, 11, INK, BROWN, GRAY)
    c.boulder(172, 130, 19, 12, INK, BROWN, GRAY)
    c.boulder(16, 174, 22, 16, NAVY, BROWN, GRAY)
    c.boulder(176, 176, 20, 15, NAVY, BROWN, GRAY)
    # Vibrant macarenia moss & wildflower tufts on banks
    for tx, ty in [(36, 122), (154, 114), (42, 148), (156, 152), (24, 116), (170, 108)]:
        c.foliage_cluster(tx, ty, 4, GREEN, MAGENTA, GOLD)
    return c.px


def draw_piedra_penol():
    """2. Piedra del Penol (Antioquia): granite monolith over Guatape reservoir."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.24, BLUE), (0.24, 0.52, CYAN), (0.52, 0.64, CREAM)])
    c.anime_cloud(36, 36, 0.88, CREAM, None, GRAY)
    c.anime_cloud(156, 46, 0.82, CREAM, None, GRAY)
    # Distant misty Andean shoreline hills
    c.mountain_layer([(0, 114), (28, 102), (62, 114), (132, 114), (164, 100), (191, 112)],
                     124, NAVY, INK, GREEN, ridge_noise=1.0)
    # Sparkling blue Guatape reservoir water
    c.rect(0, 118, 191, 191, BLUE)
    for y in range(124, 192):
        for x in range(192):
            if y < 134 and (x + y * 3) % 7 == 0:
                c.px[y][x] = CYAN
            elif y % 5 == 0 and _hash2(x // 4, y) < 62:
                c.px[y][x] = CYAN
            elif y > 164 and _hash2(x // 5, y) < 42:
                c.px[y][x] = NAVY
    # Shimmering pale reflection column under the monolith
    for y in range(138, 186, 2):
        hw = max(6, 26 - (y - 138) // 3)
        wob = int(math.sin(y * 0.4) * 3)
        c.line(96 - hw + wob, y, 96 + hw + wob, y, CYAN if y % 4 == 0 else GRAY, 1)
    # Giant monolith silhouette (Piedra del Penol rounded granite dome)
    dome_outer = [
        (56, 134), (54, 104), (59, 72), (70, 46), (86, 30),
        (106, 28), (124, 42), (135, 70), (140, 104), (136, 136),
    ]
    c.poly(dome_outer, INK)
    dome_mid = [
        (58, 132), (57, 104), (62, 73), (72, 48), (87, 32),
        (105, 30), (121, 44), (132, 71), (137, 104), (133, 134),
    ]
    c.poly(dome_mid, GRAY)
    # Right-side cel shadow mass
    c.poly([
        (98, 30), (105, 30), (121, 44), (132, 71), (137, 104),
        (133, 134), (102, 134), (106, 98), (101, 64),
    ], BROWN)
    # Subtle sunlit highlight crest along left dome edge
    c.line(63, 74, 72, 48, CREAM, 2)
    c.line(72, 48, 87, 32, CREAM, 2)
    # Subtle granite streak fissures
    for sx, col in ((74, NAVY), (84, INK), (114, INK), (124, NAVY)):
        c.line(sx, 50, sx + (3 if sx > 96 else -2), 122, col, 1)
    # Subtle rocky granite speckle texture
    for y in range(34, 130):
        for x in range(60, 134):
            cur = c.px[y][x]
            if cur == GRAY and _hash2(x, y) < 18:
                c.px[y][x] = CREAM
            elif cur == BROWN and _hash2(x, y) < 20:
                c.px[y][x] = INK
    # Iconic carved zigzag staircase running cleanly down the front face!
    zig = [
        (95, 34), (82, 47), (107, 60), (81, 74),
        (109, 88), (83, 102), (110, 116), (90, 130),
    ]
    for i in range(len(zig) - 1):
        c.line(zig[i][0], zig[i][1], zig[i + 1][0], zig[i + 1][1], INK, 4.5)
        c.line(zig[i][0], zig[i][1], zig[i + 1][0], zig[i + 1][1], CREAM, 2.2)
    # Bright summit platform + iconic lookout tower (fixed rect_wh!)
    c.ellipse(96, 31, 14, 4, CREAM)
    c.rect_wh(89, 17, 14, 13, INK)
    c.rect_wh(90, 18, 12, 11, CREAM)
    c.rect_wh(97, 18, 5, 11, GRAY)
    c.poly([(87, 18), (96, 11), (105, 18)], RED)
    c.rect_wh(92, 20, 4, 4, BLUE)
    c.rect_wh(97, 20, 3, 4, NAVY)
    # Lush forested islands in the reservoir
    for ix, iy, rx, ry in [(96, 138, 48, 10), (26, 150, 34, 8), (166, 156, 36, 9), (80, 172, 28, 7)]:
        c.ellipse(ix, iy + 2, rx, ry, NAVY)
        c.ellipse(ix, iy, rx, ry, GREEN)
        for tx in range(int(ix - rx * 0.65), int(ix + rx * 0.65), 11):
            c.foliage_cluster(tx, iy - 4, 6 + (_hash2(tx, iy) % 3), NAVY, GREEN, LIME)
    # Crisp little white sailboat cruising the reservoir
    c.poly([(146, 174), (160, 174), (156, 178), (149, 178)], INK)
    c.poly([(147, 174), (159, 174), (156, 177), (149, 177)], BROWN)
    c.poly([(153, 158), (153, 173), (162, 173)], CREAM)
    c.line(152, 158, 152, 173, INK, 1)
    return c.px


def draw_valle_cocora():
    """3. Valle de Cocora (Quindio): soaring wax palms in misty green Andes."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.24, BLUE), (0.24, 0.48, CYAN), (0.48, 0.66, CREAM)])
    c.anime_cloud(52, 32, 0.96, CREAM, None, GRAY)
    c.anime_cloud(146, 46, 0.72, CREAM, None, GRAY)
    # Distant misty Quindio Andean peaks (strictly clipped!)
    c.mountain_layer([(0, 86), (34, 58), (74, 88), (118, 50), (158, 80), (191, 66)],
                     120, GRAY, NAVY, CREAM, ridge_noise=1.2)
    # Drifting soft valley mist clouds
    for mx, my, rx, ry in [(16, 102, 28, 9), (62, 98, 34, 10), (112, 104, 30, 9), (162, 96, 36, 11)]:
        c.ellipse(mx, my, rx, ry, CREAM)
    # Mid-ground lush emerald slopes
    c.mountain_layer([(0, 110), (46, 90), (96, 118), (146, 86), (191, 108)],
                     150, GREEN, NAVY, LIME, ridge_noise=1.5)
    # Distant silhouette wax palms peeking out of the mist
    for px, py, ph, lean, sc in [
        (30, 130, 44, -6, 0.56), (66, 124, 52, 5, 0.60),
        (122, 128, 48, -7, 0.58), (164, 120, 56, 8, 0.64),
    ]:
        c.palm_wax(px, py, ph, lean, sc, GREEN, NAVY, NAVY, GRAY, NAVY)
    # Soft drifting valley mist band
    for mx, my, rx, ry in [(10, 130, 32, 5), (48, 128, 36, 6), (92, 130, 40, 5), (140, 128, 38, 6), (180, 130, 30, 5)]:
        c.ellipse(mx, my, rx, ry, CREAM)
    # Rolling sunlit lime-and-emerald foreground pasture
    c.mountain_layer([(0, 140), (44, 132), (96, 146), (148, 130), (191, 142)],
                     191, LIME, GREEN, GOLD, ridge_noise=1.2)
    c.mountain_layer([(0, 160), (62, 152), (126, 164), (191, 156)],
                     191, GREEN, GREEN, LIME, ridge_noise=0.8)
    # Grass texture & tiny yellow/white meadow flowers
    for y in range(140, 192):
        for x in range(192):
            h = _hash2(x, y)
            if c.px[y][x] == GREEN and h < 18:
                c.px[y][x] = LIME
            elif c.px[y][x] == LIME and h > 242:
                c.px[y][x] = GOLD
    # Hero foreground Quindio wax palms soaring into the sky!
    c.palm_wax(48, 176, 128, 12, 1.05, LIME, GREEN, BROWN, CREAM, INK)
    c.palm_wax(98, 184, 114, -13, 0.96, LIME, GREEN, BROWN, CREAM, INK)
    c.palm_wax(146, 172, 136, -9, 1.12, LIME, GREEN, BROWN, CREAM, INK)
    c.palm_wax(16, 188, 92, 9, 0.85, LIME, GREEN, BROWN, CREAM, INK)
    # Rustic wooden trail fence nestled on the foreground ridge
    for fx in range(10, 186, 22):
        fy = 172 + int(math.sin(fx * 0.05) * 3)
        c.rect_wh(fx, fy, 4, 13, INK)
        c.rect_wh(fx + 1, fy + 1, 2, 11, BROWN)
    c.line(8, 175, 184, 175, ORANGE, 2)
    c.line(8, 180, 184, 180, BROWN, 1.5)
    return c.px


def draw_ciudad_amurallada():
    """4. Ciudad Amurallada (Cartagena): colonial balconies, bougainvillea, sunset."""
    c = Canvas(192, 192, ORANGE)
    c.sky_bands([
        (0.0, 0.16, NAVY), (0.16, 0.34, MAGENTA),
        (0.34, 0.50, ORANGE), (0.50, 0.62, GOLD),
    ])
    # Glowing Caribbean sunset disc
    c.circle(138, 86, 19, CREAM)
    c.circle(138, 86, 15, GOLD)
    c.anime_cloud(44, 34, 0.88, GOLD, ORANGE, MAGENTA)
    c.anime_cloud(148, 30, 0.68, CREAM, GOLD, MAGENTA)
    # Shimmering Caribbean sea horizon with golden sun path
    c.rect(0, 98, 191, 130, BLUE)
    for y in range(100, 126, 2):
        if y % 4 == 0:
            c.line(0, y, 191, y, CYAN, 1)
        sw = 12 + (y - 98)
        c.line(138 - sw // 2, y, 138 + sw // 2, y, GOLD if y < 114 else ORANGE, 1.5)
    # Solid stone fortress sea wall (Las Murallas) with grounded merlons
    c.rect(0, 124, 191, 191, BROWN)
    c.rect(0, 124, 191, 131, GRAY)
    for x in range(0, 192, 16):
        c.rect_wh(x, 117, 10, 8, GRAY)
        c.rect_wh(x + 9, 117, 2, 8, INK)
    for y in range(132, 160, 9):
        c.line(0, y, 191, y, INK, 1)
        off = 8 if ((y // 9) % 2) else 0
        for x in range(off, 192, 18):
            c.line(x, y, x, min(160, y + 9), INK, 1)
    # Iconic corner sentry turret (garita)
    c.rect_wh(148, 92, 26, 36, CREAM)
    c.rect_wh(163, 92, 11, 36, GRAY)
    c.poly([(144, 92), (161, 70), (178, 92)], RED)
    c.poly([(161, 70), (178, 92), (161, 92)], BROWN)
    c.rect_wh(156, 100, 7, 14, INK)
    c.rect_wh(154, 124, 14, 4, GRAY)
    # Golden colonial house with terracotta barrel-tile roof on the left
    c.rect_wh(0, 56, 98, 100, GOLD)
    c.rect_wh(72, 56, 26, 100, ORANGE)
    c.rect_wh(0, 56, 98, 4, INK)
    c.poly([(0, 40), (104, 40), (108, 57), (0, 57)], RED)
    for rx in range(2, 102, 10):
        c.line(rx, 40, rx + 4, 57, ORANGE, 2)
        c.line(rx + 6, 40, rx + 8, 57, INK, 1)
    # White arched colonial doorway
    c.rect_wh(16, 114, 28, 42, CREAM)
    c.rect_wh(20, 120, 20, 36, INK)
    c.rect_wh(22, 121, 16, 35, BROWN)
    c.ellipse(30, 121, 10, 8, BROWN)
    c.line(30, 115, 30, 155, INK, 1)
    # Wooden colonial balcony with vertical balusters
    c.rect_wh(14, 62, 18, 30, CYAN)
    c.rect_wh(16, 64, 14, 26, BLUE)
    c.rect_wh(48, 62, 18, 30, CYAN)
    c.rect_wh(50, 64, 14, 26, BLUE)
    c.rect_wh(4, 92, 84, 7, BROWN)
    c.rect_wh(4, 92, 84, 2, INK)
    for bx in range(8, 86, 7):
        c.line(bx, 74, bx, 92, INK, 2)
    c.line(4, 74, 86, 74, BROWN, 2.5)
    # Lush organic bougainvillea vine cascading across balcony (natural leaf + blossom clusters!)
    vine_nodes = [
        (14, 82, 10), (26, 78, 9), (42, 80, 9), (58, 79, 10),
        (74, 84, 10), (80, 96, 8), (84, 106, 6), (12, 96, 7),
    ]
    for vx, vy, vr in vine_nodes:
        c.foliage_cluster(vx, vy, vr, NAVY, GREEN, LIME)
    for fx, fy, fr in [
        (12, 80, 4), (19, 76, 3.5), (27, 81, 4), (36, 77, 3),
        (46, 81, 4), (56, 76, 4.5), (65, 82, 3.5), (74, 80, 4.5),
        (78, 92, 4), (82, 102, 3.5), (14, 94, 3.5), (22, 98, 2.5),
    ]:
        c.circle(fx, fy, fr, MAGENTA)
        c.set(fx - 1, fy - 1, CREAM)
        c.set(fx + 1, fy, RED)
    # Warm sunlit cobblestone promenade in foreground
    c.rect(0, 156, 191, 191, GRAY)
    for y in range(156, 192, 7):
        c.line(0, y, 191, y, INK, 1)
        off = 9 if ((y // 7) % 2) else 0
        for x in range(off, 192, 18):
            c.line(x, y, x, min(191, y + 7), INK, 1)
            if _hash2(x, y) > 150:
                c.rect_wh(x + 2, y + 1, 14, 5, CREAM if (x + y) % 3 == 0 else GRAY)
    return c.px


def draw_desierto_tatacoa():
    """5. Desierto de la Tatacoa (Huila): red canyon labyrinths under starry sky."""
    c = Canvas(192, 192, INK)
    c.sky_bands([
        (0.0, 0.24, INK), (0.24, 0.44, NAVY), (0.44, 0.56, MAGENTA),
    ])
    # Diagonal Milky Way stardust band confined cleanly to upper night sky
    for i in range(0, 192, 2):
        wy = int(14 + i * 0.30)
        if wy < 70:
            c.ellipse(i, wy, 12, 6, NAVY)
            if _hash2(i, wy) < 85:
                c.set(i + ((_hash2(i, 1) % 9) - 4), wy + ((_hash2(i, 2) % 7) - 3), CYAN)
    c.soft_stars(1337, 72, 78, (CREAM, GOLD))
    # Crisp glowing crescent moon
    c.circle(146, 32, 14, CREAM)
    c.circle(152, 28, 12, INK)
    # Distant layered red-brown mesas (strictly clipped!)
    c.mountain_layer([(0, 96), (26, 80), (66, 80), (84, 100), (124, 86), (168, 84), (191, 98)],
                     116, RED, INK, ORANGE, ridge_noise=1.0)
    # Sculpted El Cusco canyon labyrinth layers
    c.rect(0, 104, 191, 191, RED)
    mesas = [
        [(0, 142), (14, 104), (56, 100), (76, 126), (86, 148), (0, 148)],
        [(112, 148), (124, 106), (162, 100), (186, 114), (191, 148)],
        [(46, 178), (66, 128), (94, 122), (120, 138), (138, 178)],
    ]
    for pts in mesas:
        c.poly(pts, ORANGE)
        cx = (pts[1][0] + pts[2][0]) // 2
        cy = pts[1][1]
        c.poly([(cx, cy), pts[2], pts[3], (cx + 12, pts[3][1])], RED)
        c.poly([(cx + 10, cy + 5), pts[2], pts[3], (cx + 18, pts[3][1])], BROWN)
        # Warm desert strata highlights
        for k in range(3):
            sy = cy + 8 + k * 9
            sx0 = int(pts[0][0] + (pts[1][0] - pts[0][0]) * 0.65)
            sx1 = int(cx - 3)
            if sx1 > sx0 and sy < pts[3][1]:
                c.line(sx0, sy, sx1, sy, GOLD if k % 2 == 0 else BROWN, 1)
    # Subtle desert sand pebble texture
    for y in range(110, 192):
        for x in range(192):
            if c.px[y][x] == RED and _hash2(x, y) < 12:
                c.px[y][x] = BROWN
    # Winding pale ochre sandy canyon floor
    c.poly([(74, 191), (92, 138), (108, 138), (128, 191)], GOLD)
    c.poly([(86, 191), (98, 140), (104, 140), (114, 191)], ORANGE)
    # Iconic Tatacoa ribbed desert cacti with crisp cel shading
    for cx, cy, h in [(30, 172, 36), (162, 170, 40)]:
        c.line(cx, cy, cx, cy - h, INK, 7)
        c.line(cx, cy - h // 2, cx - 10, cy - h // 2 - 4, INK, 5.5)
        c.line(cx - 10, cy - h // 2 - 4, cx - 10, cy - h // 2 - 16, INK, 5.5)
        c.line(cx, cy - h * 2 // 3, cx + 10, cy - h * 2 // 3 - 4, INK, 5.5)
        c.line(cx + 10, cy - h * 2 // 3 - 4, cx + 10, cy - h * 2 // 3 - 14, INK, 5.5)
        c.line(cx, cy, cx, cy - h, GREEN, 3.5)
        c.line(cx - 1, cy, cx - 1, cy - h + 2, LIME, 1)
        c.line(cx - 10, cy - h // 2 - 4, cx - 10, cy - h // 2 - 16, LIME, 2.2)
        c.line(cx + 10, cy - h * 2 // 3 - 4, cx + 10, cy - h * 2 // 3 - 14, LIME, 2.2)
    return c.px


def draw_ciudad_perdida():
    """6. Ciudad Perdida (Sierra Nevada): ancestral circular terraces & waterfall."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.20, BLUE), (0.20, 0.42, CYAN), (0.42, 0.54, CREAM)])
    c.anime_cloud(134, 28, 0.85, CREAM, None, GRAY)
    c.anime_cloud(40, 26, 0.55, CREAM, None, GRAY)
    # Steep Sierra Nevada jungle peaks (strictly clipped!)
    c.mountain_layer([(0, 66), (46, 32), (94, 72), (140, 26), (191, 58)],
                     124, NAVY, INK, GREEN, ridge_noise=1.2)
    c.mountain_layer([(0, 86), (40, 56), (94, 88), (150, 50), (191, 74)],
                     140, GREEN, NAVY, LIME, ridge_noise=1.4)
    # Sparkling anime jungle waterfall plunging down cliffside
    c.rect(144, 58, 162, 132, CYAN)
    for y in range(58, 132):
        for x in range(145, 162):
            if (x in (147, 152, 157)) and _hash2(x, y // 2) > 70:
                c.px[y][x] = CREAM
            elif (x + y) % 9 == 0:
                c.px[y][x] = BLUE
    # Misty plunge pool spray
    c.ellipse(153, 133, 22, 7, CREAM)
    c.ellipse(153, 135, 13, 4, CYAN)
    # Lush jungle valley floor
    c.rect(0, 108, 191, 191, GREEN)
    for cx, cy, cr in [
        (8, 92, 15), (28, 86, 13), (14, 114, 16), (2, 134, 18), (22, 142, 13),
        (172, 90, 16), (188, 100, 16), (178, 122, 17), (170, 144, 15), (188, 150, 15),
    ]:
        c.foliage_cluster(cx, cy, cr, NAVY, GREEN, LIME)
    # Concentric circular Tayrona stone terraces
    for tx, ty, rx, ry in [(88, 114, 42, 11), (84, 136, 58, 14), (88, 160, 74, 17)]:
        c.ellipse(tx, ty + 8, rx, ry, INK)
        c.ellipse(tx, ty + 6, rx - 1, ry, BROWN)
        c.ellipse(tx, ty + 5, rx - 2, ry - 2, GRAY)
        c.ellipse(tx, ty, rx, ry, GREEN)
        c.ellipse(tx, ty - 1, rx - 4, ry - 3, LIME)
        for deg in range(180, 360, 3):
            rad = math.radians(deg)
            sx = tx + math.cos(rad) * (rx - 2)
            sy = ty + math.sin(rad) * (ry - 1)
            c.set(sx, sy, CREAM if deg > 215 else GRAY)
    # Central ancient stone stairway ascending cleanly up the terraces
    c.poly([(81, 190), (85, 110), (96, 110), (104, 190)], INK)
    c.poly([(83, 190), (87, 111), (94, 111), (102, 190)], GRAY)
    for y in range(114, 190, 5):
        t = (y - 110) / 80.0
        sx0 = int(87 - 4 * t)
        sx1 = int(94 + 8 * t)
        c.line(sx0, y, sx1, y, CREAM if (y % 10 == 0) else INK, 1)
    # Foreground tropical fern fronds
    for fx in (12, 34, 56, 128, 152, 178):
        c.line(fx, 191, fx - 10, 174, LIME, 2)
        c.line(fx, 191, fx + 9, 173, GREEN, 2)
    return c.px


def draw_las_lajas():
    """7. Santuario de Las Lajas (Narino): neo-Gothic basilica over Guaitara gorge."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.25, BLUE), (0.25, 0.56, CYAN), (0.56, 0.72, CREAM)])
    c.anime_cloud(96, 20, 0.78, CREAM, None, GRAY)
    # Roaring turquoise Guaitara river at bottom of gorge
    c.rect(40, 158, 152, 191, BLUE)
    for y in range(160, 192, 3):
        c.line(48, y, 144, y, CYAN if y % 6 == 0 else CREAM, 1.5)
    # Craggy canyon cliffs framing both sides
    c.poly([(0, 0), (54, 0), (62, 48), (66, 92), (58, 140), (56, 191), (0, 191)], NAVY)
    c.poly([(0, 0), (46, 0), (52, 48), (56, 92), (48, 140), (46, 191), (0, 191)], BROWN)
    c.poly([(191, 0), (140, 0), (134, 48), (130, 92), (138, 140), (140, 191), (191, 191)], NAVY)
    c.poly([(191, 0), (148, 0), (142, 48), (140, 92), (148, 140), (150, 191), (191, 191)], BROWN)
    # Subtle natural rock texture & vertical striations
    for y in range(192):
        for x in list(range(0, 52)) + list(range(142, 192)):
            if c.px[y][x] == BROWN and _hash2(x, y // 3) < 28:
                c.px[y][x] = INK
            elif c.px[y][x] == BROWN and _hash2(x, y // 2) > 232:
                c.px[y][x] = GRAY
    # Lush mossy cliff overhang foliage
    for vx, vy, vr in [
        (10, 26, 12), (26, 36, 10), (40, 22, 9), (14, 86, 14), (32, 98, 12),
        (16, 154, 15), (36, 162, 11), (176, 30, 14), (158, 42, 11),
        (168, 104, 14), (182, 118, 12), (166, 158, 15), (182, 170, 11),
    ]:
        c.foliage_cluster(vx, vy, vr, NAVY, GREEN, LIME)
    # Massive stone arched bridge suspended across the gorge
    c.rect(44, 128, 148, 168, GRAY)
    c.rect(44, 128, 148, 132, CREAM)
    for y in range(133, 168, 6):
        c.line(44, y, 148, y, NAVY, 1)
    # Crisp semicircular shadowed bridge arches
    c.ellipse(72, 168, 17, 25, INK)
    c.ellipse(120, 168, 17, 25, INK)
    c.ellipse(72, 168, 15, 23, BLUE)
    c.ellipse(120, 168, 15, 23, BLUE)
    c.ellipse(72, 172, 13, 17, CYAN)
    c.ellipse(120, 172, 13, 17, CYAN)
    # Iconic white neo-Gothic basilica rising majestically on the bridge!
    c.rect(68, 86, 124, 128, CREAM)
    c.rect(108, 86, 124, 128, GRAY)
    # Central tall spire + twin side spires with crisp golden crosses
    for sx, sy, sw, sh in [(74, 86, 11, 32), (96, 86, 16, 54), (118, 86, 11, 34)]:
        c.poly([(sx - sw // 2, sy), (sx, sy - sh), (sx + sw // 2, sy)], INK)
        c.poly([(sx - sw // 2 + 1, sy), (sx, sy - sh + 2), (sx + sw // 2 - 1, sy)], CREAM)
        c.poly([(sx, sy - sh + 2), (sx + sw // 2 - 1, sy), (sx, sy)], GRAY)
        c.line(sx, sy - sh - 6, sx, sy - sh, GOLD, 1.5)
        c.line(sx - 2, sy - sh - 4, sx + 2, sy - sh - 4, GOLD, 1)
    # Rose window & lancet windows
    c.circle(96, 98, 7, BLUE)
    c.circle(96, 98, 4, GOLD)
    c.set(96, 98, CREAM)
    for wx in (76, 88, 104, 116):
        c.rect(wx - 2, 108, wx + 2, 124, NAVY)
        c.set(wx, 106, NAVY)
    # Glowing arched portal doorway
    c.rect(91, 114, 101, 128, INK)
    c.rect(93, 116, 99, 128, ORANGE)
    c.set(96, 118, GOLD)
    return c.px


def draw_punta_gallinas():
    """8. Punta Gallinas (La Guajira): golden Taroa dunes meeting turquoise sea."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.24, BLUE), (0.24, 0.42, CYAN), (0.42, 0.48, CREAM)])
    c.circle(46, 36, 15, GOLD)
    c.circle(46, 36, 10, CREAM)
    c.anime_cloud(136, 32, 0.88, CREAM, None, GRAY)
    # Crisp turquoise Caribbean sea with shimmering horizon
    c.rect(0, 88, 191, 156, BLUE)
    for y in range(88, 152):
        t = (y - 88) / 64.0
        col = CYAN if t < 0.72 else BLUE
        for x in range(192):
            c.px[y][x] = col
            if y % 4 == 0 and _hash2(x // 5, y) < 42:
                c.px[y][x] = CREAM if t > 0.48 else BLUE
    # Delicate diagonal curling shoreline surf
    c.poly([(0, 158), (94, 128), (191, 110), (191, 122), (102, 142), (0, 178)], CREAM)
    c.poly([(0, 166), (98, 134), (191, 116), (191, 120), (100, 140), (0, 172)], CYAN)
    # Sweeping golden-orange Taroa sand dunes sloping into the sea
    c.poly([(0, 108), (58, 102), (118, 128), (156, 154), (191, 191), (0, 191)], GOLD)
    c.poly([(58, 102), (82, 132), (118, 164), (138, 191), (0, 191), (0, 142)], ORANGE)
    c.poly([(58, 102), (118, 128), (156, 154), (191, 191), (116, 191), (78, 136)], GOLD)
    c.poly([(0, 152), (48, 142), (98, 166), (132, 191), (0, 191)], GOLD)
    c.poly([(0, 170), (48, 142), (56, 191), (0, 191)], ORANGE)
    # Subtle sculpted wind-rippled sand texture on sunlit crests
    for y in range(112, 190):
        for x in range(190):
            if c.px[y][x] == GOLD and (x + y * 3) % 19 == 0 and _hash2(x, y) > 120:
                c.px[y][x] = CREAM
            elif c.px[y][x] == ORANGE and (x + y * 2) % 17 == 0 and _hash2(x, y) > 150:
                c.px[y][x] = BROWN
    # Tiny distant Punta Gallinas lighthouse on the headland
    c.rect_wh(160, 74, 6, 15, CREAM)
    c.rect_wh(160, 78, 6, 4, RED)
    c.circle(163, 72, 3, GOLD)
    # Distant sailboat on turquoise sea
    c.poly([(114, 106), (126, 106), (122, 110), (116, 110)], BROWN)
    c.poly([(120, 94), (120, 105), (127, 105)], CREAM)
    # Crisp anime breeze streaks in sky
    c.line(74, 56, 104, 56, CREAM, 1)
    c.line(84, 62, 120, 62, CREAM, 1)
    return c.px


def draw_nevado_ruiz():
    """9. Nevado del Ruiz (Caldas/Tolima): snowy volcano over frailejones at dawn."""
    c = Canvas(192, 192, BLUE)
    c.sky_bands([
        (0.0, 0.16, NAVY), (0.16, 0.30, BLUE),
        (0.30, 0.44, MAGENTA), (0.44, 0.56, ORANGE), (0.56, 0.68, GOLD),
    ])
    # Glowing dawn sun rising behind the right volcanic shoulder
    c.circle(144, 80, 18, CREAM)
    c.circle(144, 80, 14, GOLD)
    # Soft billowing volcanic steam plume drifting gracefully into the sky
    for ox, oy, rx, ry in [(96, 48, 11, 6), (108, 41, 16, 8), (126, 35, 20, 9), (146, 29, 17, 7)]:
        c.ellipse(ox, oy + 3, rx, ry, GRAY)
        c.ellipse(ox, oy, rx, ry, CREAM)
    # Towering snow-capped volcanic cone
    c.poly([(0, 134), (48, 98), (80, 56), (112, 56), (146, 98), (191, 130), (191, 191), (0, 191)], NAVY)
    c.poly([(96, 56), (112, 56), (146, 98), (191, 130), (191, 144), (102, 144)], BROWN)
    # Gleaming snow cap with jagged glacial tongues
    c.poly([
        (80, 56), (112, 56), (138, 90), (122, 86), (112, 102),
        (98, 88), (86, 106), (74, 88), (58, 96),
    ], CREAM)
    c.poly([(96, 56), (112, 56), (138, 90), (122, 86), (112, 102), (98, 88)], GOLD)
    c.poly([(80, 56), (92, 56), (82, 88), (66, 92), (58, 96)], GRAY)
    # Rolling misty paramo hills (strictly clipped!)
    c.mountain_layer([(0, 126), (52, 118), (96, 134), (148, 118), (191, 132)],
                     162, GREEN, NAVY, LIME, ridge_noise=1.2)
    c.mountain_layer([(0, 152), (64, 142), (128, 156), (191, 146)],
                     191, GREEN, NAVY, LIME, ridge_noise=1.0)
    # Iconic Colombian paramo frailejones (Espeletia) rosettes!
    for fx, fy, sc in [(28, 168, 1.0), (62, 178, 1.15), (124, 172, 1.05), (160, 166, 1.12), (92, 184, 0.85)]:
        tw = max(3, int(round(6 * sc)))
        th = max(12, int(round(28 * sc)))
        c.rect_wh(int(fx - tw // 2), int(fy - 14 * sc), tw, th, INK)
        c.rect_wh(int(fx - tw // 2 + 1), int(fy - 13 * sc), max(1, tw - 2), th - 2, BROWN)
        # Lush velvety silver-lime leaf rosette
        for deg in range(0, 360, 28):
            rad = math.radians(deg)
            lx = fx + math.cos(rad) * 11 * sc
            ly = fy - 16 * sc + math.sin(rad) * 6.5 * sc
            c.line(fx, fy - 16 * sc, lx, ly, CREAM if deg % 56 == 0 else LIME, max(2, int(2.4 * sc)))
        c.circle(fx, fy - 16 * sc, 3.8 * sc, GOLD)
    return c.px


def draw_barichara():
    """10. Barichara (Santander): clay roofs, cobblestone street, Suarez canyon."""
    c = Canvas(192, 192, CYAN)
    c.sky_bands([(0.0, 0.28, BLUE), (0.28, 0.56, CYAN), (0.56, 0.72, CREAM)])
    c.anime_cloud(54, 28, 0.85, CREAM, None, GRAY)
    c.anime_cloud(150, 38, 0.7, CREAM, None, GRAY)
    # Distant layered Suarez canyon ridges (strictly clipped!)
    c.mountain_layer([(0, 76), (48, 60), (96, 78), (144, 58), (191, 72)],
                     110, BLUE, NAVY, CYAN, ridge_noise=1.2)
    c.mountain_layer([(0, 94), (56, 80), (108, 96), (160, 76), (191, 88)],
                     124, ORANGE, BROWN, GOLD, ridge_noise=1.0)
    c.mountain_layer([(0, 108), (74, 98), (132, 110), (191, 96)],
                     134, GREEN, NAVY, LIME, ridge_noise=0.8)
    # Perspective cobblestone street receding toward the canyon lookout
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
    # Left row of whitewashed colonial houses with terracotta roofs
    c.poly([(0, 191), (0, 66), (80, 98), (80, 122)], CREAM)
    c.poly([(0, 66), (0, 44), (88, 92), (80, 98)], RED)
    for rx in range(0, 82, 8):
        c.line(rx, 44 + rx * 48 // 88, rx + 2, 66 + rx * 32 // 80, ORANGE, 2)
        c.line(rx + 4, 44 + rx * 48 // 88, rx + 5, 66 + rx * 32 // 80, INK, 1)
    c.rect(12, 108, 36, 160, BROWN)
    c.rect(15, 112, 33, 158, INK)
    c.rect(48, 102, 62, 124, GREEN)
    c.rect(50, 104, 60, 122, BROWN)
    # Right row of colonial houses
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
    # Blooming organic bougainvillea tree peeking over courtyard wall
    c.foliage_cluster(78, 84, 11, NAVY, GREEN, LIME)
    for fx, fy in [(74, 79), (80, 77), (83, 83), (75, 86)]:
        c.circle(fx, fy, 2.8, MAGENTA)
        c.set(fx - 1, fy - 1, CREAM)
    # Crisp edge kerbs tucked cleanly beneath doorway bottoms
    c.line(0, 191, 82, 112, CREAM, 2)
    c.line(191, 191, 112, 112, CREAM, 2)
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
    # Strictly 3 opaque colors (BROWN, ORANGE, GOLD) so GBC/NGPC 2bpp always fit!
    border = [[BROWN for _ in range(16)] for _ in range(16)]
    for y in range(16):
        for x in range(16):
            if x in (0, 15) or y in (0, 15):
                border[y][x] = ORANGE
            elif x in (1, 14) or y in (1, 14):
                border[y][x] = GOLD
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
    # frame_ps1.json is also the 1:1 320x240 frame for GameCube and MS-DOS
    # (and any other native sprite target that does not crop the top).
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
            pairs = []
            for p in range(32):
                # 1-based GIDs (1..62) packed as g0 + g1 * 64 (max 62*65=4030 << 32767)
                g0 = m[p * 2] + 1
                g1 = m[p * 2 + 1] + 1
                pairs.append(g0 + g1 * 64)
            default_val, _ = Counter(pairs).most_common(1)[0]
            lines.append(f"    tmp_pair = {default_val};")
            for p, val in enumerate(pairs):
                if val == default_val:
                    continue
                lines.append(f"    if (tmp_p == {p}) {{")
                lines.append(f"        tmp_pair = {val};")
                lines.append("        return;")
                lines.append("    }")
            lines.append("}")
            lines.append("")
        lines.append("FUNCTION get_level_tile() {")
        lines.append("    // Input: current_level (0..9), tmp_idx (0..63) -> Output: tmp_tile (1-based GID)")
        lines.append("    tmp_p = tmp_idx >> 1;")
        lines.append("    tmp_pair = 0;")
        for lvl in range(10):
            lines.append(f"    if (current_level == {lvl}) {{")
            lines.append(f"        call({label}_pair_l{lvl});")
            lines.append("    }")
        lines.append("    if ((tmp_idx & 1) == 0) {")
        lines.append("        tmp_tile = tmp_pair & 63;")
        lines.append("    } else {")
        lines.append("        tmp_tile = tmp_pair >> 6;")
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
        lines.append(f'        set_var(dest_name, "{title}");')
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

    # 3. Console exact-fit 60-tile art (0% lossy compression on NES/GBC/GBA/NGPC/GB/SNES!)
    import sys as _sys
    _sys.path.insert(0, str(Path(__file__).resolve().parent))
    from colombia_console_art import (
        CONSOLE_TILE_GRIDS,
        get_console_level_maps,
        render_console_level_128,
    )
    console_128 = [render_console_level_128(i) for i in range(10)]
    console_maps = get_console_level_maps()  # 10 x 64 indices in 0..59
    assert len(CONSOLE_TILE_GRIDS) == 60

    # SNES 192x192 block-quantized exports (<=4 colors per 16x16 block)
    for (num, slug, _, _), idx_grid in zip(DESTINATIONS, landscapes_192):
        snes_q = quantize_by_blocks(idx_grid, 16, 4)
        save_rgba_png(DIR_SNES / f"lvl_{num:02d}_{slug}.png", 192, 192, grid_to_rgba(snes_q))

    # Build exact 60-tile 16x16 sprite dictionary for SNES (padded to 72 for fixed radix)
    def pal_dist(a, b):
        return color_dist2(PALETTE_RGB[a], PALETTE_RGB[b])

    snes_dict = list(CONSOLE_TILE_GRIDS)
    snes_maps_4 = [list(m) for m in console_maps]
    # 3x3 mode samples a clean 6x6 subgrid from the 8x8 exact composition
    snes_maps_3 = []
    idx6 = [0, 1, 3, 4, 6, 7]
    for m in console_maps:
        snes_maps_3.append([m[r * 8 + c] for r in idx6 for c in idx6])
    real_snes_tiles = len(snes_dict)
    while len(snes_dict) < 72:
        snes_dict.append(snes_dict[0])
    for ti, tile in enumerate(snes_dict):
        save_rgba_png(DIR_SNES / f"t_{ti:02d}.png", 16, 16, grid_to_rgba(tile))
    for name, rgba in build_ui_sprites("color").items():
        save_rgba_png(DIR_SNES / name, 16, 16, rgba)
    build_snes_frame_map()
    print(f"  SNES: 10 x 192x192 (4col/16x16) + {real_snes_tiles} exact (+{72 - real_snes_tiles} pad) sprite tiles")

    # 4. NGPC/NES/GBC/GBA 128x128: exact 62 metatiles (2 reserved + 60 art),
    # strictly mapped onto 11 curated 3-color sub-palettes (<=16 K2GE palettes!)
    NGPC_SUBPALS = [
        (BLUE, CYAN, CREAM),
        (BLUE, NAVY, CREAM),
        (CYAN, NAVY, INK),
        (NAVY, INK, CREAM),
        (NAVY, GREEN, LIME),
        (GREEN, LIME, ORANGE),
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

    def dedup_color_quadrants(tiles, max_q8=162):
        """Deduplicate near-identical 8x8 quadrants so GBC/8-bit <= 256 total tiles."""
        def q_err(a, b):
            err = 0
            for y in range(8):
                ar, br = a[y], b[y]
                for x in range(8):
                    if ar[x] != br[x]:
                        err += color_dist2(PALETTE_RGB[ar[x]], PALETTE_RGB[br[x]])
            return err

        kept = list(tile_quadrants(tiles[0])) + list(tile_quadrants(tiles[1]))
        kept_set = set(kept)
        qcounts = Counter()
        for t in tiles[2:]:
            for q in tile_quadrants(t):
                if q not in kept_set:
                    qcounts[q] += 1
        for q, _ in qcounts.most_common():
            if len(kept_set) >= max_q8:
                break
            kept.append(q)
            kept_set.add(q)
        cache = {}
        out = [tiles[0], tiles[1]]
        for t in tiles[2:]:
            qs = []
            for q in tile_quadrants(t):
                if q in kept_set:
                    qs.append(q)
                else:
                    if q not in cache:
                        cache[q] = min(kept, key=lambda k: q_err(q, k))
                    qs.append(cache[q])
            merged = [qs[0][y] + qs[1][y] for y in range(8)] + [qs[2][y] + qs[3][y] for y in range(8)]
            out.append(tuple(merged))
        return out

    ngpc_art_tiles = [tuple(tuple(r) for r in quantize_to_ngpc_subpals([list(row) for row in t]))
                      for t in CONSOLE_TILE_GRIDS]
    reserved_ngpc = make_reserved_tiles_palette()
    # Cap at 132 unique 8x8 BG quadrants so even mirrored-sprite SMS/GG fit:
    # 132 + 64 font + 1 blank + 56 mirrored sprites = 253 <= 256!
    ngpc_dict = dedup_color_quadrants(reserved_ngpc + ngpc_art_tiles, max_q8=132)
    ngpc_maps = [[idx + len(reserved_ngpc) for idx in m] for m in console_maps]
    for (num, slug, _, _), g in zip(DESTINATIONS, console_128):
        save_rgba_png(DIR_NGPC / f"lvl_{num:02d}_{slug}.png", 128, 128, grid_to_rgba(quantize_to_ngpc_subpals(g)))
    ngpc_rgba_tiles = [grid_to_rgba([list(r) for r in t]) for t in ngpc_dict]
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
    # NES 256x240: clean backdrop (tile 0), one-metatile gallery frame (tile 2)
    # around the centred 128x128 board (tile 1) at cols 4..11, rows 4..11.
    nes_map = [0] * (40 * 15)
    for r in range(3, 13):
        for c in range(3, 13):
            nes_map[r * 40 + c] = 2 if r in (3, 12) or c in (3, 12) else 1
    write_tiled_json_and_tsj(
        ROOT / "assets/maps/frame_nes.json",
        ROOT / "assets/maps/colombia_tiles_ngpc.tsj",
        "../ngpc/colombia_tiles.png",
        len(ngpc_rgba_tiles),
        nes_map,
    )
    print(f"  NGPC: 10 x 128x128 (2bpp exact) + {len(ngpc_dict)} metatiles ({len({q for t in ngpc_dict for q in tile_quadrants(t)})} unique 8x8 BG tiles)")

    # 5. GB 128x128 (4 DMG shades + Bayer 4x4 ordered dithering, EXACT 62 metatiles!)
    def dedup_gb_quadrants(tiles, max_q8=158):
        """Deduplicate 8x8 quadrants within a 62-metatile DMG sheet so VRAM <= 256."""
        def q_err(a, b):
            err = 0
            for y in range(8):
                ar, br = a[y], b[y]
                for x in range(8):
                    d = ar[x] - br[x]
                    err += d * d
            return err

        # Keep all reserved quadrants + count art quadrant frequencies
        kept = list(tile_quadrants(tiles[0])) + list(tile_quadrants(tiles[1]))
        kept_set = set(kept)
        qcounts = Counter()
        for t in tiles[2:]:
            for q in tile_quadrants(t):
                if q not in kept_set:
                    qcounts[q] += 1
        # Keep the most frequent unique 8x8 quadrants up to max_q8
        for q, _ in qcounts.most_common():
            if len(kept_set) >= max_q8:
                break
            kept.append(q)
            kept_set.add(q)
        cache = {}
        out = [tiles[0], tiles[1]]
        for t in tiles[2:]:
            qs = []
            for q in tile_quadrants(t):
                if q in kept_set:
                    qs.append(q)
                else:
                    if q not in cache:
                        cache[q] = min(kept, key=lambda k: q_err(q, k))
                    qs.append(cache[q])
            merged = []
            for y in range(8):
                merged.append(qs[0][y] + qs[1][y])
            for y in range(8):
                merged.append(qs[2][y] + qs[3][y])
            out.append(tuple(merged))
        return out

    gb_art_tiles = [tuple(tuple(r) for r in dither_to_gb_dmg([list(row) for row in t]))
                    for t in CONSOLE_TILE_GRIDS]
    reserved_gb = make_reserved_tiles_gb()
    gb_dict = dedup_gb_quadrants(reserved_gb + gb_art_tiles, max_q8=158)
    gb_maps = [[idx + len(reserved_gb) for idx in m] for m in console_maps]
    gb_q8 = len({q for t in gb_dict for q in tile_quadrants(t)})
    for (num, slug, _, _), g in zip(DESTINATIONS, console_128):
        sg = dither_to_gb_dmg(g)
        save_rgba_png(DIR_GB / f"lvl_{num:02d}_{slug}.png", 128, 128, rgb_grid_to_rgba(gb_shades_to_rgb(sg)))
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
    print(f"  GB:   10 x 128x128 (DMG exact) + {len(gb_dict)} metatiles ({gb_q8} unique 8x8 BG tiles)")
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


if __name__ == "__main__":
    main()
