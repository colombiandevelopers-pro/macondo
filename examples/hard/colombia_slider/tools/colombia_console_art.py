"""Exact-fit 60-tile console art dictionary for Colombia Slider.

Why this exists:
  Desktop renders the full 192x192 hand-painted anime landscapes (1,440 unique
  16x16 tiles, zero compression).
  Hardware-constrained ports (NES, GB, GBC, NGPC, SMS, GG, MSX, GBA overlay)
  share a single tileset capped at 62 metatiles (2 reserved + 60 art), and
  SNES/Genesis/PS1 share 72 sprite tiles. Compressing 577 unique freeform
  painting tiles into 60 slots causes scrambled cross-level mosaic soup.

  Instead, this module defines EXACTLY 60 handcrafted, seamless 16x16 tiles
  plus ten 8x8 destination layouts built exclusively from those 60 tiles.
  Every console port gets 100% exact tile mapping (0% lossy approximation)
  and cohesive, readable, pretty landscapes!
"""

import math

INK, NAVY, BLUE, CYAN, CREAM, GOLD, ORANGE, MAGENTA, RED, LIME, GREEN, BROWN, GRAY = range(13)

BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


class TCanvas:
    def __init__(self, w=16, h=16, bg=BLUE):
        self.w = w
        self.h = h
        self.px = [[bg] * w for _ in range(h)]

    def set(self, x, y, c):
        ix, iy = int(x), int(y)
        if 0 <= ix < self.w and 0 <= iy < self.h:
            self.px[iy][ix] = c

    def rect(self, x0, y0, x1, y1, c):
        xa, xb = (int(x0), int(x1)) if x0 <= x1 else (int(x1), int(x0))
        ya, yb = (int(y0), int(y1)) if y0 <= y1 else (int(y1), int(y0))
        for y in range(max(0, ya), min(self.h, yb + 1)):
            row = self.px[y]
            for x in range(max(0, xa), min(self.w, xb + 1)):
                row[x] = c

    def line(self, x0, y0, x1, y1, c, thickness=1):
        steps = int(max(abs(x1 - x0), abs(y1 - y0), 1))
        for i in range(steps + 1):
            t = i / steps
            cx = x0 + (x1 - x0) * t
            cy = y0 + (y1 - y0) * t
            if thickness <= 1:
                self.set(round(cx), round(cy), c)
            else:
                self.circle(cx, cy, thickness * 0.5, c)

    def circle(self, cx, cy, r, c):
        r2 = r * r
        for y in range(max(0, int(cy - r - 1)), min(self.h, int(cy + r + 2))):
            for x in range(max(0, int(cx - r - 1)), min(self.w, int(cx + r + 2))):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                    self.px[y][x] = c

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(0, int(cy - ry - 1)), min(self.h, int(cy + ry + 2))):
            dy = (y - cy) / ry
            for x in range(max(0, int(cx - rx - 1)), min(self.w, int(cx + rx + 2))):
                if ((x - cx) / rx) ** 2 + dy * dy <= 1.0:
                    self.px[y][x] = c

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                a = max(0, int(math.ceil(xs[i])))
                b = min(self.w - 1, int(math.floor(xs[i + 1])))
                for x in range(a, b + 1):
                    self.px[y][x] = c

    def grad(self, top_col, bot_col, y0=0, y1=15):
        span = max(1, y1 - y0)
        for y in range(y0, y1 + 1):
            t = (y - y0) / span
            for x in range(self.w):
                b = (BAYER4[y & 3][x & 3] + 0.5) / 16.0
                self.px[y][x] = bot_col if t > b else top_col

    def to_tuple(self):
        return tuple(tuple(row) for row in self.px)


def _make_tile(fn, bg=BLUE):
    c = TCanvas(16, 16, bg)
    fn(c)
    return c.to_tuple()


def build_console_tiles():
    """Return ordered dict-like list of (name, 16x16_tuple) with EXACTLY 60 tiles."""
    tiles = []

    def add(name, bg, fn):
        tiles.append((name, _make_tile(fn, bg)))

    # --- 1..10: Sky & Sunset (10 tiles) ---
    add("SKY_TOP", BLUE, lambda c: None)
    add("SKY_MID", BLUE, lambda c: c.grad(BLUE, CYAN, 4, 15))
    add("SKY_BOT", CYAN, lambda c: None)

    def _sky_sun(c):
        c.circle(8, 8, 5.2, GOLD)
        c.circle(7.5, 7.5, 3.6, CREAM)
    add("SKY_SUN", BLUE, _sky_sun)

    def _cloud_l(c):
        c.ellipse(12, 9, 6, 4, CREAM)
        c.ellipse(7, 11, 5, 3, CREAM)
        c.rect(5, 11, 15, 13, CREAM)
        c.rect(6, 13, 15, 14, GRAY)
    add("CLOUD_L", BLUE, _cloud_l)

    def _cloud_r(c):
        c.ellipse(4, 8, 6, 4.5, CREAM)
        c.ellipse(10, 11, 5, 3, CREAM)
        c.rect(0, 11, 11, 13, CREAM)
        c.rect(0, 13, 10, 14, GRAY)
    add("CLOUD_R", BLUE, _cloud_r)

    add("SUNSET_TOP", NAVY, lambda c: c.grad(NAVY, MAGENTA, 6, 15))
    add("SUNSET_MID", MAGENTA, lambda c: c.grad(MAGENTA, ORANGE, 5, 15))
    add("SUNSET_BOT", ORANGE, lambda c: c.grad(ORANGE, GOLD, 6, 15))

    def _sunset_sun(c):
        c.grad(ORANGE, GOLD, 4, 15)
        c.circle(8, 11, 5.5, CREAM)
        c.circle(8, 11, 4.2, GOLD)
    add("SUNSET_SUN", ORANGE, _sunset_sun)

    # --- 11..14: Night & Mist (4 tiles) ---
    def _night_sky(c):
        for x, y, col in [(2, 3, CREAM), (12, 2, GOLD), (7, 9, CREAM), (14, 13, CREAM)]:
            c.set(x, y, col)
    add("NIGHT_SKY", INK, _night_sky)

    def _night_moon(c):
        c.set(2, 12, CREAM)
        c.set(13, 3, GOLD)
        c.circle(8, 8, 5, CREAM)
        c.circle(10, 6, 4.2, INK)
    add("NIGHT_MOON", INK, _night_moon)

    add("NIGHT_HORIZ", NAVY, lambda c: c.grad(NAVY, MAGENTA, 7, 15))

    def _mist_band(c):
        c.rect(0, 0, 15, 5, CYAN)
        c.ellipse(5, 7, 6, 3, CREAM)
        c.ellipse(12, 8, 6, 3, CREAM)
        c.rect(0, 8, 15, 15, CREAM)
    add("MIST_BAND", CYAN, _mist_band)

    # --- 15..22: Mountains & Foliage (8 tiles) ---
    def _mtn_l(c):
        c.poly([(0, 15), (15, 2), (15, 15)], NAVY)
        c.line(0, 14, 15, 1, CYAN, 1)
    add("MTN_L", CYAN, _mtn_l)

    def _mtn_r(c):
        c.poly([(0, 2), (15, 15), (0, 15)], INK)
        c.poly([(0, 2), (5, 15), (0, 15)], NAVY)
    add("MTN_R", CYAN, _mtn_r)

    add("MTN_BODY", NAVY, lambda c: c.rect(10, 0, 15, 15, INK))

    def _ghill_l(c):
        c.poly([(0, 15), (15, 3), (15, 15)], GREEN)
        c.line(0, 14, 15, 2, LIME, 1)
        c.line(0, 15, 15, 3, LIME, 1)
    add("GREEN_HILL_L", CYAN, _ghill_l)

    def _ghill_r(c):
        c.poly([(0, 3), (15, 15), (0, 15)], GREEN)
        c.poly([(8, 9), (15, 15), (15, 15), (4, 15)], NAVY)
    add("GREEN_HILL_R", CYAN, _ghill_r)

    def _grass_plain(c):
        c.set(3, 5, LIME)
        c.set(4, 4, LIME)
        c.set(11, 12, LIME)
        c.set(12, 11, LIME)
        c.set(7, 9, NAVY)
    add("GRASS_PLAIN", GREEN, _grass_plain)

    def _grass_lime(c):
        c.rect(0, 13, 15, 15, GREEN)
        c.set(3, 4, GOLD)
        c.set(12, 8, CREAM)
    add("GRASS_LIME", LIME, _grass_lime)

    def _jungle(c):
        c.circle(4, 10, 5, NAVY)
        c.circle(11, 10, 5, NAVY)
        c.circle(8, 7, 6, GREEN)
        c.circle(4, 9, 4.5, GREEN)
        c.circle(11, 9, 4.5, GREEN)
        c.circle(7, 5, 3.8, LIME)
        c.circle(3, 7, 2.5, LIME)
    add("JUNGLE_CANOPY", GREEN, _jungle)

    # --- 23..27: Water & Sea (5 tiles) ---
    def _w_blue(c):
        c.line(2, 4, 6, 4, CYAN, 1)
        c.line(9, 10, 14, 10, CYAN, 1)
        c.line(3, 14, 7, 14, NAVY, 1)
    add("WATER_BLUE", BLUE, _w_blue)

    def _w_cyan(c):
        c.line(2, 5, 6, 5, CREAM, 1)
        c.line(9, 11, 13, 11, BLUE, 1)
        c.set(12, 3, CREAM)
    add("WATER_CYAN", CYAN, _w_cyan)

    def _w_horiz(c):
        c.rect(0, 0, 15, 6, CYAN)
        c.rect(0, 7, 15, 15, BLUE)
        c.line(2, 9, 6, 9, CYAN, 1)
        c.line(10, 12, 14, 12, CYAN, 1)
    add("WATER_HORIZ", BLUE, _w_horiz)

    def _w_foam(c):
        c.poly([(0, 15), (15, 4), (15, 15)], GOLD)
        c.poly([(0, 12), (15, 1), (15, 5), (0, 15)], CREAM)
        c.line(1, 10, 14, 0, CYAN, 1)
    add("WATER_FOAM", CYAN, _w_foam)

    def _waterfall(c):
        c.rect(0, 0, 3, 15, BROWN)
        c.rect(12, 0, 15, 15, BROWN)
        c.rect(4, 0, 11, 15, CYAN)
        for x in (5, 8, 10):
            c.line(x, 0, x, 15, CREAM, 1)
        c.ellipse(8, 14, 5, 2, CREAM)
    add("WATERFALL", BROWN, _waterfall)

    # --- 28..32: Cano Cristales Rainbow River (5 tiles) ---
    def _riv_top_l(c):
        c.poly([(15, 0), (15, 15), (3, 15), (9, 0)], MAGENTA)
        c.poly([(12, 0), (15, 0), (10, 15), (6, 15)], GOLD)
        c.line(9, 0, 3, 15, INK, 1)
        c.set(13, 6, CREAM)
    add("RIVER_TOP_L", GREEN, _riv_top_l)

    def _riv_top_r(c):
        c.poly([(0, 0), (7, 0), (13, 15), (0, 15)], MAGENTA)
        c.poly([(0, 0), (4, 0), (8, 15), (0, 15)], ORANGE)
        c.line(7, 0, 13, 15, INK, 1)
        c.set(4, 9, CYAN)
    add("RIVER_TOP_R", GREEN, _riv_top_r)

    def _riv_mid(c):
        c.rect(0, 0, 15, 15, MAGENTA)
        c.poly([(0, 0), (6, 0), (11, 15), (3, 15)], GOLD)
        c.poly([(9, 0), (15, 0), (15, 15), (12, 15)], CYAN)
        c.line(2, 0, 6, 15, ORANGE, 1)
        c.line(12, 0, 14, 15, LIME, 1)
        c.line(4, 5, 8, 5, CREAM, 1)
        c.line(9, 12, 12, 12, CREAM, 1)
    add("RIVER_MID", MAGENTA, _riv_mid)

    def _riv_bank_l(c):
        c.poly([(10, 0), (15, 0), (15, 15), (8, 15)], MAGENTA)
        c.line(10, 0, 8, 15, GOLD, 1)
        c.ellipse(5, 10, 5, 4, INK)
        c.ellipse(5, 9, 4, 3, BROWN)
        c.rect(3, 6, 7, 7, GRAY)
    add("RIVER_BANK_L", GREEN, _riv_bank_l)

    def _riv_bank_r(c):
        c.poly([(0, 0), (6, 0), (8, 15), (0, 15)], CYAN)
        c.line(5, 0, 7, 15, GOLD, 1)
        c.ellipse(11, 10, 5, 4, INK)
        c.ellipse(11, 9, 4, 3, BROWN)
        c.rect(9, 6, 13, 7, GRAY)
    add("RIVER_BANK_R", GREEN, _riv_bank_r)

    # --- 33..37: Piedra del Penol (5 tiles) ---
    def _penol_tower(c):
        c.ellipse(8, 14, 7, 2.5, CREAM)
        c.rect(5, 7, 11, 13, INK)
        c.rect(6, 8, 10, 12, CREAM)
        c.rect(9, 8, 10, 12, GRAY)
        c.poly([(4, 7), (8, 2), (12, 7)], RED)
        c.rect(7, 9, 8, 10, BLUE)
    add("PENOL_TOWER", BLUE, _penol_tower)

    def _penol_l(c):
        c.poly([(15, 0), (15, 15), (3, 15), (8, 0)], INK)
        c.poly([(15, 0), (15, 15), (5, 15), (10, 0)], GRAY)
        c.line(10, 0, 5, 15, CREAM, 1)
    add("PENOL_EDGE_L", CYAN, _penol_l)

    def _penol_r(c):
        c.poly([(0, 0), (8, 0), (13, 15), (0, 15)], INK)
        c.poly([(0, 0), (6, 0), (11, 15), (0, 15)], BROWN)
    add("PENOL_EDGE_R", CYAN, _penol_r)

    def _penol_zig_l(c):
        c.rect(12, 0, 15, 15, BROWN)
        c.line(15, 0, 0, 15, INK, 3.8)
        c.line(15, 0, 0, 15, CREAM, 1.8)
    add("PENOL_ZIG_L", GRAY, _penol_zig_l)

    def _penol_zig_r(c):
        c.rect(0, 0, 15, 15, BROWN)
        c.line(0, 0, 15, 15, INK, 3.8)
        c.line(0, 0, 15, 15, CREAM, 1.8)
    add("PENOL_ZIG_R", BROWN, _penol_zig_r)

    # --- 38..42: Valle de Cocora & Nevado del Ruiz (5 tiles) ---
    def _palm_crown(c):
        c.rect(7, 8, 8, 15, INK)
        c.set(8, 10, BROWN)
        for dx, dy, col in [(-7, -2, LIME), (-5, -6, LIME), (0, -7, LIME), (5, -6, LIME), (7, -2, GREEN), (-6, 3, GREEN), (6, 3, GREEN)]:
            c.line(8, 8, 8 + dx, 8 + dy, col, 2)
        c.circle(8, 8, 1.8, BROWN)
    add("PALM_CROWN", CYAN, _palm_crown)

    def _palm_trunk(c):
        c.rect(7, 0, 8, 15, BROWN)
        c.rect(6, 0, 6, 15, INK)
        for y in (2, 7, 12):
            c.set(7, y, CREAM)
            c.set(8, y, CREAM)
    add("PALM_TRUNK", GREEN, _palm_trunk)

    def _snow_l(c):
        c.poly([(15, 0), (15, 15), (0, 15), (10, 4)], NAVY)
        c.poly([(15, 0), (15, 10), (11, 12), (8, 8), (11, 3)], CREAM)
        c.poly([(10, 4), (12, 9), (8, 8)], GRAY)
    add("SNOW_CAP_L", ORANGE, _snow_l)

    def _snow_r(c):
        c.poly([(0, 0), (6, 4), (15, 15), (0, 15)], BROWN)
        c.poly([(0, 0), (6, 4), (9, 10), (4, 12), (0, 9)], GOLD)
        c.poly([(0, 0), (4, 3), (3, 9), (0, 9)], CREAM)
    add("SNOW_CAP_R", ORANGE, _snow_r)

    def _frailejon(c):
        c.rect(7, 8, 9, 15, INK)
        c.rect(8, 9, 8, 15, BROWN)
        for deg in range(0, 360, 45):
            r = math.radians(deg)
            c.line(8, 7, 8 + math.cos(r) * 5, 7 + math.sin(r) * 3.5, CREAM if deg % 90 == 0 else LIME, 1.5)
        c.circle(8, 7, 1.8, GOLD)
    add("FRAILEJON", GREEN, _frailejon)

    # --- 43..49: Cartagena & Barichara Architecture (7 tiles) ---
    def _roof(c):
        for x in range(0, 16, 4):
            c.rect(x, 0, x + 2, 14, RED)
            c.rect(x + 1, 0, x + 1, 14, ORANGE)
            c.line(x + 3, 0, x + 3, 14, INK, 1)
        c.rect(0, 14, 15, 15, INK)
    add("ROOF_TILE", RED, _roof)

    def _wall_cream(c):
        c.rect(14, 0, 15, 15, GRAY)
        c.rect(0, 15, 15, 15, GRAY)
    add("WALL_CREAM", CREAM, _wall_cream)

    def _wall_win(c):
        c.rect(4, 3, 11, 12, INK)
        c.rect(5, 4, 10, 11, BLUE)
        c.rect(6, 5, 9, 10, CYAN)
        c.line(7.5, 4, 7.5, 11, INK, 1)
        c.rect(3, 12, 12, 13, BROWN)
    add("WALL_WINDOW", CREAM, _wall_win)

    def _wall_door(c):
        c.rect(3, 4, 12, 15, CREAM)
        c.rect(4, 6, 11, 15, INK)
        c.rect(5, 7, 10, 15, BROWN)
        c.ellipse(7.5, 7, 3, 2.5, BROWN)
        c.set(9, 11, GOLD)
    add("WALL_DOOR", GOLD, _wall_door)

    def _balcony(c):
        c.rect(1, 9, 14, 11, BROWN)
        c.rect(1, 11, 14, 11, INK)
        for x in range(2, 15, 3):
            c.line(x, 4, x, 9, INK, 1)
        c.circle(4, 6, 3.2, GREEN)
        c.circle(11, 6, 3.2, GREEN)
        c.circle(7.5, 5, 3, GREEN)
        for fx, fy in [(3, 5), (7, 4), (11, 5), (5, 7), (12, 7)]:
            c.circle(fx, fy, 1.4, MAGENTA)
            c.set(fx, fy - 1, CREAM)
    add("BALCONY_FLOWERS", GOLD, _balcony)

    def _muralla(c):
        c.rect(0, 0, 15, 2, CYAN)
        c.rect(0, 1, 5, 5, GRAY)
        c.rect(9, 1, 14, 5, GRAY)
        c.rect(0, 5, 15, 6, CREAM)
        c.rect(0, 7, 15, 15, BROWN)
        c.line(0, 11, 15, 11, INK, 1)
        c.line(7, 7, 7, 11, INK, 1)
        c.line(3, 11, 3, 15, INK, 1)
        c.line(12, 11, 12, 15, INK, 1)
    add("MURALLA_WALL", BROWN, _muralla)

    def _cobble(c):
        c.line(0, 5, 15, 5, INK, 1)
        c.line(0, 10, 15, 10, INK, 1)
        c.line(0, 15, 15, 15, INK, 1)
        c.line(7, 0, 7, 5, INK, 1)
        c.line(3, 5, 3, 10, INK, 1)
        c.line(11, 5, 11, 10, INK, 1)
        c.line(8, 10, 8, 15, INK, 1)
    add("COBBLE_STREET", GRAY, _cobble)

    # --- 50..55: Tatacoa Desert & Punta Gallinas (6 tiles) ---
    def _desert_red(c):
        c.line(0, 4, 15, 4, ORANGE, 1)
        c.line(0, 9, 15, 9, BROWN, 1)
        c.line(0, 13, 15, 13, ORANGE, 1)
    add("DESERT_RED", RED, _desert_red)

    def _mesa_l(c):
        c.poly([(0, 15), (5, 4), (15, 4), (15, 15)], ORANGE)
        c.poly([(11, 4), (15, 4), (15, 15), (9, 15)], RED)
        c.line(5, 4, 15, 4, GOLD, 1)
    add("MESA_L", MAGENTA, _mesa_l)

    def _mesa_r(c):
        c.poly([(0, 4), (10, 4), (15, 15), (0, 15)], RED)
        c.poly([(7, 4), (10, 4), (15, 15), (10, 15)], BROWN)
        c.line(0, 4, 10, 4, ORANGE, 1)
    add("MESA_R", MAGENTA, _mesa_r)

    def _cactus(c):
        c.line(8, 15, 8, 4, INK, 4)
        c.line(8, 10, 4, 9, INK, 3)
        c.line(4, 9, 4, 6, INK, 3)
        c.line(8, 9, 12, 8, INK, 3)
        c.line(12, 8, 12, 5, INK, 3)
        c.line(8, 15, 8, 4, GREEN, 2)
        c.line(4, 9, 4, 6, LIME, 1.5)
        c.line(12, 8, 12, 5, LIME, 1.5)
    add("CACTUS_DESERT", ORANGE, _cactus)

    def _sand_gold(c):
        c.line(0, 2, 15, 5, CREAM, 1)
        c.line(2, 10, 12, 12, ORANGE, 1)
    add("SAND_GOLD", GOLD, _sand_gold)

    def _sand_shade(c):
        c.poly([(0, 0), (15, 4), (15, 15), (0, 15)], ORANGE)
        c.poly([(0, 0), (15, 4), (15, 0)], GOLD)
        c.line(1, 9, 11, 11, BROWN, 1)
    add("SAND_SHADE", GOLD, _sand_shade)

    # --- 56..60: Ciudad Perdida & Las Lajas (5 tiles) ---
    def _terrace_edge(c):
        c.rect(0, 0, 15, 7, LIME)
        c.rect(0, 7, 15, 8, CREAM)
        c.rect(0, 9, 15, 13, GRAY)
        c.rect(0, 14, 15, 15, INK)
    add("TERRACE_EDGE", GREEN, _terrace_edge)

    def _terrace_stair(c):
        c.rect(3, 0, 12, 15, INK)
        c.rect(4, 0, 11, 15, GRAY)
        for y in (2, 6, 10, 14):
            c.line(4, y, 11, y, CREAM, 1)
            c.line(4, y + 1, 11, y + 1, INK, 1)
    add("TERRACE_STAIR", GREEN, _terrace_stair)

    def _lajas_spire(c):
        c.poly([(4, 15), (8, 3), (12, 15)], INK)
        c.poly([(5, 15), (8, 5), (11, 15)], CREAM)
        c.poly([(8, 5), (11, 15), (8, 15)], GRAY)
        c.line(8, 0, 8, 4, GOLD, 1)
        c.line(6, 2, 10, 2, GOLD, 1)
    add("LAJAS_SPIRE", CYAN, _lajas_spire)

    def _lajas_nave(c):
        c.rect(1, 0, 14, 15, CREAM)
        c.rect(11, 0, 14, 15, GRAY)
        c.circle(7.5, 5, 3, BLUE)
        c.circle(7.5, 5, 1.5, GOLD)
        c.rect(6, 10, 9, 15, INK)
        c.rect(7, 11, 8, 15, ORANGE)
    add("LAJAS_NAVE", CYAN, _lajas_nave)

    def _bridge_arch(c):
        c.rect(0, 0, 15, 15, GRAY)
        c.rect(0, 0, 15, 1, CREAM)
        c.ellipse(7.5, 15, 5.5, 9, INK)
        c.ellipse(7.5, 15, 4.5, 8, BLUE)
        c.ellipse(7.5, 16, 3.5, 5, CYAN)
    add("BRIDGE_ARCH", GRAY, _bridge_arch)

    assert len(tiles) == 60, f"Expected exactly 60 art tiles, got {len(tiles)}"
    return tiles


CONSOLE_TILE_LIST = build_console_tiles()
CONSOLE_TILE_MAP = {name: idx for idx, (name, _) in enumerate(CONSOLE_TILE_LIST)}
CONSOLE_TILE_GRIDS = [grid for _, grid in CONSOLE_TILE_LIST]

# Ten 8x8 clean, exact-fit destination compositions using ONLY the 60 tiles above!
CONSOLE_LEVELS = [
    # 1. Cano Cristales (Meta)
    [
        ["SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP", "SKY_TOP", "SKY_SUN", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID"],
        ["MTN_L", "MTN_R", "SKY_BOT", "MTN_L", "MTN_R", "SKY_BOT", "MTN_L", "MTN_R"],
        ["JUNGLE_CANOPY", "JUNGLE_CANOPY", "GREEN_HILL_L", "RIVER_TOP_L", "RIVER_TOP_R", "GREEN_HILL_R", "JUNGLE_CANOPY", "JUNGLE_CANOPY"],
        ["GRASS_PLAIN", "JUNGLE_CANOPY", "RIVER_TOP_L", "RIVER_MID", "RIVER_TOP_R", "JUNGLE_CANOPY", "GRASS_PLAIN", "GRASS_PLAIN"],
        ["RIVER_BANK_L", "GRASS_PLAIN", "RIVER_MID", "RIVER_MID", "RIVER_BANK_R", "GRASS_PLAIN", "JUNGLE_CANOPY", "GRASS_PLAIN"],
        ["GRASS_PLAIN", "RIVER_BANK_L", "RIVER_MID", "RIVER_MID", "RIVER_MID", "RIVER_BANK_R", "GRASS_PLAIN", "GRASS_PLAIN"],
        ["GRASS_PLAIN", "RIVER_MID", "RIVER_MID", "RIVER_MID", "RIVER_MID", "RIVER_BANK_R", "GRASS_PLAIN", "GRASS_PLAIN"],
    ],
    # 2. Piedra del Penol (Antioquia)
    [
        ["SKY_TOP", "CLOUD_L", "CLOUD_R", "PENOL_TOWER", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "PENOL_EDGE_L", "PENOL_ZIG_L", "PENOL_ZIG_R", "PENOL_EDGE_R", "SKY_MID", "SKY_MID"],
        ["SKY_BOT", "SKY_BOT", "PENOL_EDGE_L", "PENOL_ZIG_R", "PENOL_ZIG_L", "PENOL_EDGE_R", "SKY_BOT", "SKY_BOT"],
        ["MTN_L", "MTN_R", "PENOL_EDGE_L", "PENOL_ZIG_L", "PENOL_ZIG_R", "PENOL_EDGE_R", "MTN_L", "MTN_R"],
        ["WATER_HORIZ", "WATER_HORIZ", "JUNGLE_CANOPY", "JUNGLE_CANOPY", "JUNGLE_CANOPY", "JUNGLE_CANOPY", "WATER_HORIZ", "WATER_HORIZ"],
        ["WATER_BLUE", "JUNGLE_CANOPY", "WATER_CYAN", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE", "JUNGLE_CANOPY", "WATER_BLUE"],
        ["WATER_BLUE", "WATER_BLUE", "WATER_BLUE", "WATER_CYAN", "WATER_BLUE", "WATER_BLUE", "WATER_BLUE", "WATER_CYAN"],
        ["WATER_CYAN", "WATER_BLUE", "JUNGLE_CANOPY", "WATER_BLUE", "WATER_CYAN", "WATER_BLUE", "WATER_BLUE", "WATER_BLUE"],
    ],
    # 3. Valle de Cocora (Quindio)
    [
        ["SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID"],
        ["MTN_L", "MTN_R", "MTN_L", "MTN_R", "MTN_L", "MTN_R", "MTN_L", "MTN_R"],
        ["MIST_BAND", "PALM_CROWN", "MIST_BAND", "MIST_BAND", "PALM_CROWN", "MIST_BAND", "PALM_CROWN", "MIST_BAND"],
        ["GREEN_HILL_L", "PALM_TRUNK", "GREEN_HILL_R", "GREEN_HILL_L", "PALM_TRUNK", "GREEN_HILL_R", "PALM_TRUNK", "GREEN_HILL_L"],
        ["GRASS_PLAIN", "PALM_TRUNK", "GRASS_PLAIN", "GRASS_LIME", "PALM_TRUNK", "GRASS_PLAIN", "PALM_TRUNK", "GRASS_PLAIN"],
        ["GRASS_LIME", "GRASS_PLAIN", "GRASS_LIME", "GRASS_PLAIN", "GRASS_LIME", "GRASS_LIME", "GRASS_PLAIN", "GRASS_LIME"],
        ["GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN"],
    ],
    # 4. Cartagena - Ciudad Amurallada (Bolivar)
    [
        ["SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP"],
        ["SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID"],
        ["ROOF_TILE", "ROOF_TILE", "ROOF_TILE", "ROOF_TILE", "SUNSET_BOT", "SUNSET_SUN", "SUNSET_BOT", "SUNSET_BOT"],
        ["BALCONY_FLOWERS", "BALCONY_FLOWERS", "WALL_WINDOW", "WALL_CREAM", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ"],
        ["WALL_CREAM", "WALL_DOOR", "WALL_CREAM", "WALL_CREAM", "MURALLA_WALL", "MURALLA_WALL", "MURALLA_WALL", "MURALLA_WALL"],
        ["WALL_CREAM", "WALL_DOOR", "WALL_WINDOW", "WALL_CREAM", "MURALLA_WALL", "MURALLA_WALL", "MURALLA_WALL", "MURALLA_WALL"],
        ["COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET"],
        ["COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET"],
    ],
    # 5. Desierto de la Tatacoa (Huila)
    [
        ["NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_MOON", "NIGHT_SKY", "NIGHT_SKY"],
        ["NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY", "NIGHT_SKY"],
        ["NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ", "NIGHT_HORIZ"],
        ["MESA_L", "MESA_R", "NIGHT_HORIZ", "MESA_L", "MESA_R", "MESA_L", "MESA_R", "NIGHT_HORIZ"],
        ["DESERT_RED", "MESA_L", "MESA_R", "DESERT_RED", "DESERT_RED", "MESA_L", "MESA_R", "DESERT_RED"],
        ["DESERT_RED", "CACTUS_DESERT", "DESERT_RED", "SAND_GOLD", "SAND_GOLD", "DESERT_RED", "CACTUS_DESERT", "DESERT_RED"],
        ["DESERT_RED", "DESERT_RED", "DESERT_RED", "SAND_GOLD", "SAND_SHADE", "DESERT_RED", "DESERT_RED", "DESERT_RED"],
        ["DESERT_RED", "DESERT_RED", "SAND_GOLD", "SAND_GOLD", "SAND_GOLD", "SAND_SHADE", "DESERT_RED", "DESERT_RED"],
    ],
    # 6. Ciudad Perdida (Sierra Nevada)
    [
        ["SKY_TOP", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP", "SKY_TOP", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID"],
        ["MTN_L", "MTN_R", "GREEN_HILL_L", "GREEN_HILL_R", "MTN_L", "MTN_R", "WATERFALL", "MTN_R"],
        ["JUNGLE_CANOPY", "JUNGLE_CANOPY", "TERRACE_EDGE", "TERRACE_STAIR", "TERRACE_EDGE", "JUNGLE_CANOPY", "WATERFALL", "JUNGLE_CANOPY"],
        ["JUNGLE_CANOPY", "TERRACE_EDGE", "TERRACE_EDGE", "TERRACE_STAIR", "TERRACE_EDGE", "TERRACE_EDGE", "WATERFALL", "JUNGLE_CANOPY"],
        ["GRASS_PLAIN", "TERRACE_EDGE", "GRASS_LIME", "TERRACE_STAIR", "GRASS_LIME", "TERRACE_EDGE", "WATER_CYAN", "JUNGLE_CANOPY"],
        ["JUNGLE_CANOPY", "GRASS_LIME", "TERRACE_EDGE", "TERRACE_STAIR", "TERRACE_EDGE", "GRASS_LIME", "JUNGLE_CANOPY", "GRASS_PLAIN"],
        ["GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "TERRACE_STAIR", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN"],
    ],
    # 7. Santuario de Las Lajas (Narino)
    [
        ["MTN_BODY", "SKY_TOP", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP", "MTN_BODY"],
        ["MTN_BODY", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "MTN_BODY"],
        ["JUNGLE_CANOPY", "SKY_BOT", "LAJAS_SPIRE", "LAJAS_SPIRE", "LAJAS_SPIRE", "SKY_BOT", "SKY_BOT", "JUNGLE_CANOPY"],
        ["MTN_BODY", "SKY_BOT", "LAJAS_NAVE", "LAJAS_NAVE", "LAJAS_NAVE", "SKY_BOT", "SKY_BOT", "MTN_BODY"],
        ["JUNGLE_CANOPY", "BRIDGE_ARCH", "BRIDGE_ARCH", "BRIDGE_ARCH", "BRIDGE_ARCH", "BRIDGE_ARCH", "BRIDGE_ARCH", "JUNGLE_CANOPY"],
        ["MTN_BODY", "WATER_BLUE", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE", "WATER_CYAN", "WATER_BLUE", "MTN_BODY"],
        ["JUNGLE_CANOPY", "WATER_BLUE", "WATER_BLUE", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE", "WATER_BLUE", "JUNGLE_CANOPY"],
        ["MTN_BODY", "WATER_CYAN", "WATER_BLUE", "WATER_BLUE", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE", "MTN_BODY"],
    ],
    # 8. Punta Gallinas (La Guajira)
    [
        ["SKY_TOP", "SKY_SUN", "SKY_TOP", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID"],
        ["SKY_BOT", "SKY_BOT", "SKY_BOT", "SKY_BOT", "SKY_BOT", "SKY_BOT", "SKY_BOT", "SKY_BOT"],
        ["WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ", "WATER_HORIZ"],
        ["SAND_GOLD", "SAND_GOLD", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE", "WATER_BLUE", "WATER_CYAN", "WATER_BLUE"],
        ["SAND_SHADE", "SAND_GOLD", "SAND_GOLD", "WATER_FOAM", "WATER_CYAN", "WATER_BLUE", "WATER_CYAN", "WATER_BLUE"],
        ["SAND_SHADE", "SAND_SHADE", "SAND_GOLD", "SAND_GOLD", "WATER_FOAM", "WATER_CYAN", "WATER_CYAN", "WATER_BLUE"],
        ["SAND_GOLD", "SAND_SHADE", "SAND_SHADE", "SAND_GOLD", "SAND_GOLD", "WATER_FOAM", "WATER_CYAN", "WATER_CYAN"],
    ],
    # 9. Nevado del Ruiz (Caldas / Tolima)
    [
        ["SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP", "SUNSET_TOP"],
        ["SUNSET_MID", "SUNSET_MID", "SUNSET_MID", "CLOUD_L", "CLOUD_R", "SUNSET_MID", "SUNSET_MID", "SUNSET_MID"],
        ["SUNSET_BOT", "SUNSET_BOT", "SUNSET_BOT", "SNOW_CAP_L", "SNOW_CAP_R", "SUNSET_SUN", "SUNSET_BOT", "SUNSET_BOT"],
        ["SUNSET_BOT", "SUNSET_BOT", "SNOW_CAP_L", "MTN_BODY", "MTN_BODY", "SNOW_CAP_R", "SUNSET_BOT", "SUNSET_BOT"],
        ["GREEN_HILL_L", "GREEN_HILL_R", "GREEN_HILL_L", "GREEN_HILL_R", "GREEN_HILL_L", "GREEN_HILL_R", "GREEN_HILL_L", "GREEN_HILL_R"],
        ["GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN", "GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN"],
        ["FRAILEJON", "GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN", "GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN", "GRASS_PLAIN"],
        ["GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "FRAILEJON", "GRASS_PLAIN", "GRASS_PLAIN", "GRASS_PLAIN", "FRAILEJON"],
    ],
    # 10. Barichara (Santander)
    [
        ["SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP", "SKY_TOP", "CLOUD_L", "CLOUD_R", "SKY_TOP"],
        ["SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID", "SKY_MID"],
        ["MTN_L", "MTN_R", "SKY_BOT", "LAJAS_SPIRE", "SKY_BOT", "MTN_L", "MTN_R", "SKY_BOT"],
        ["ROOF_TILE", "ROOF_TILE", "JUNGLE_CANOPY", "LAJAS_NAVE", "ROOF_TILE", "ROOF_TILE", "ROOF_TILE", "ROOF_TILE"],
        ["WALL_CREAM", "WALL_WINDOW", "WALL_CREAM", "COBBLE_STREET", "COBBLE_STREET", "WALL_CREAM", "WALL_WINDOW", "WALL_CREAM"],
        ["WALL_DOOR", "WALL_CREAM", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "WALL_CREAM", "WALL_DOOR"],
        ["WALL_CREAM", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "WALL_CREAM"],
        ["COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET", "COBBLE_STREET"],
    ],
]


def render_console_level_128(level_idx):
    """Render destination (0..9) as a 128x128 palette-index grid from the 60 tiles."""
    grid = [[0] * 128 for _ in range(128)]
    rows = CONSOLE_LEVELS[level_idx]
    for ty in range(8):
        for tx in range(8):
            tile = CONSOLE_TILE_MAP[rows[ty][tx]]
            tgrid = CONSOLE_TILE_GRIDS[tile]
            for y in range(16):
                dst = grid[ty * 16 + y]
                src = tgrid[y]
                for x in range(16):
                    dst[tx * 16 + x] = src[x]
    return grid


def get_console_level_maps():
    """Return list of 10 length-64 lists of art tile indices (0..59)."""
    maps = []
    for lvl in CONSOLE_LEVELS:
        m = [CONSOLE_TILE_MAP[name] for row in lvl for name in row]
        assert len(m) == 64
        maps.append(m)
    return maps
