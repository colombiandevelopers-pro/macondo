#!/usr/bin/env python3
"""Procedural asset generator for the Super Maco Kart showcase.

Everything is drawn with the Python standard library (no Pillow needed):
24-bit BMP sprites (magenta = transparent key for Macondo) and 16 kHz mono
WAV sound effects.  Run from this folder:  python make_assets.py
"""
import math
import os
import struct
import wave
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
PREVIEW = None
MAGENTA = (255, 0, 255)

# ---------------------------------------------------------------------------
# Tiny raster canvas
# ---------------------------------------------------------------------------
class Canvas:
    def __init__(self, w, h, bg=MAGENTA):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def get(self, x, y):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return (0, 0, 0)
        i = (y * self.w + x) * 3
        return (self.px[i], self.px[i + 1], self.px[i + 2])

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i] = c[0]
            self.px[i + 1] = c[1]
            self.px[i + 2] = c[2]

    def fill(self, c):
        self.px[:] = bytes(c) * (self.w * self.h)

    def rect(self, x0, y0, x1, y1, c):
        if x0 > x1:
            x0, x1 = x1, x0
        if y0 > y1:
            y0, y1 = y1, y0
        x0 = max(0, x0); y0 = max(0, y0)
        x1 = min(self.w - 1, x1); y1 = min(self.h - 1, y1)
        if x1 < x0 or y1 < y0:
            return
        row = bytes(c) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def frame(self, x0, y0, x1, y1, c):
        self.rect(x0, y0, x1, y0, c)
        self.rect(x0, y1, x1, y1, c)
        self.rect(x0, y0, x0, y1, c)
        self.rect(x1, y0, x1, y1, c)

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / float(ry)
            if abs(dy) > 1.0:
                continue
            span = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.rect(int(round(cx - span)), y, int(round(cx + span)), y, c)

    def ellipse_ring(self, cx, cy, rx, ry, thick, c):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / float(ry)
            if abs(dy) > 1.0:
                continue
            span = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.rect(int(round(cx - span)), y, int(round(cx - span)) + thick - 1, y, c)
            self.rect(int(round(cx + span)) - thick + 1, y, int(round(cx + span)), y, c)

    def line(self, x0, y0, x1, y1, c, thick=1):
        dx = abs(x1 - x0); dy = abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx - dy
        while True:
            if thick <= 1:
                self.set(x0, y0, c)
            else:
                self.rect(x0 - thick // 2, y0 - thick // 2,
                          x0 + thick // 2, y0 + thick // 2, c)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x0 += sx
            if e2 < dx:
                err += dx
                y0 += sy

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]; x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / float(y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.rect(int(round(xs[i])), y, int(round(xs[i + 1])), y, c)

    def blit(self, other, dx=0, dy=0, key=MAGENTA):
        for y in range(other.h):
            for x in range(other.w):
                c = other.get(x, y)
                if c != key:
                    self.set(dx + x, dy + y, c)


def write_bmp(path, cv):
    w, h = cv.w, cv.h
    row = w * 3
    pad = (4 - row % 4) % 4
    data = bytearray()
    for y in range(h - 1, -1, -1):
        i = y * w * 3
        for x in range(w):
            r = cv.px[i + x * 3]; g = cv.px[i + x * 3 + 1]; b = cv.px[i + x * 3 + 2]
            data += bytes((b, g, r))
        data += b"\0" * pad
    hdr = struct.pack("<2sIHHI", b"BM", 54 + len(data), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(data), 2835, 2835, 0, 0)
    with open(path, "wb") as f:
        f.write(hdr + dib + data)


def write_png(path, cv):
    w, h = cv.w, cv.h
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        raw += cv.px[y * w * 3:(y + 1) * w * 3]
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)


def save(name, cv):
    write_bmp(os.path.join(ASSETS, name + ".bmp"), cv)
    if PREVIEW:
        write_png(os.path.join(PREVIEW, name + ".png"), cv)


def lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def shade(c, f):
    if f >= 1:
        return tuple(min(255, int(c[i] + (255 - c[i]) * (f - 1))) for i in range(3))
    return tuple(max(0, int(c[i] * f)) for i in range(3))


# ---------------------------------------------------------------------------
# 5x7 pixel font (for logos, banners and big prompts)
# ---------------------------------------------------------------------------
FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "D": ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "F": ["#####", "#....", "#....", "####.", "#....", "#....", "#...."],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".####"],
    "H": ["#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "J": ["..###", "...#.", "...#.", "...#.", "...#.", "#..#.", ".##.."],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "Q": [".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "U": ["#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "V": ["#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."],
    "W": ["#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"],
    "X": ["#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"],
    "Y": ["#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "0": [".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "2": [".###.", "#...#", "....#", "...#.", "..#..", ".#...", "#####"],
    "3": ["####.", "....#", "....#", ".###.", "....#", "....#", "####."],
    "4": ["...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."],
    "5": ["#####", "#....", "####.", "....#", "....#", "#...#", ".###."],
    "6": [".###.", "#....", "#....", "####.", "#...#", "#...#", ".###."],
    "7": ["#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."],
    "8": [".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."],
    "9": [".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    " ": [".....", ".....", ".....", ".....", ".....", ".....", "....."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    ":": [".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."],
    ".": [".....", ".....", ".....", ".....", ".....", "..#..", "..#.."],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    "/": ["....#", "....#", "...#.", "..#..", ".#...", "#....", "#...."],
    "'": ["..#..", "..#..", ".....", ".....", ".....", ".....", "....."],
}


def text_width(text, scale, gap=1):
    return len(text) * 6 * scale - gap * scale if text else 0


def render_text(cv, text, x, y, scale, fill, outline=None, outline_px=1, shadow=None,
                shadow_off=2, gap=1, bold=False, align="left", extra_dx=0.0):
    pts = set()
    if align == "center":
        x = x - (len(text) * (6 * scale + gap * scale) - gap * scale) // 2
    elif align == "right":
        x = x - (len(text) * (6 * scale + gap * scale) - gap * scale)
    cx = x
    for ch in text.upper():
        g = FONT.get(ch, FONT["?"])
        for gy, row in enumerate(g):
            for gx, p in enumerate(row):
                if p == "#":
                    for sy in range(scale):
                        for sx in range(scale):
                            px = cx + gx * scale + sx
                            py = y + gy * scale + sy
                            pts.add((px, py))
                            if bold and sx == scale - 1:
                                pts.add((px + 1, py))
        cx += (6 * scale + gap * scale)
    minx = min(p[0] for p in pts) if pts else 0
    miny = min(p[1] for p in pts) if pts else 0
    maxx = max(p[0] for p in pts) if pts else 0
    maxy = max(p[1] for p in pts) if pts else 0
    if shadow:
        for (px, py) in pts:
            cv.rect(px + shadow_off, py + shadow_off, px + shadow_off + outline_px - 1,
                    py + shadow_off + outline_px - 1, shadow)
    if outline and outline_px > 0:
        o = outline_px
        for (px, py) in pts:
            cv.rect(px - o, py - o, px + o, py + o, outline)
    for (px, py) in pts:
        gx = (px - minx) / float(max(1, maxx - minx))
        gy = (py - miny) / float(max(1, maxy - miny))
        c = fill(px, py, gx, gy) if callable(fill) else fill
        cv.set(px, py, c)
    return len(pts)


def gradient_fill(top, bottom, mid=None):
    def fn(px, py, gx, gy):
        if mid is not None:
            # horizontal bands: top -> mid -> bottom based on y
            if gy < 0.35:
                return lerp(top, mid, gy / 0.35)
            return lerp(mid, bottom, (gy - 0.35) / 0.65)
        return lerp(top, bottom, gy)
    return fn


# ---------------------------------------------------------------------------
# Track design
# ---------------------------------------------------------------------------
TRACK_W = TRACK_H = 512
ROAD_HALF = 26          # script must use the same value (ROAD_R)
KERB = 5
SHOULDER = 4
NUM_WP = 24

TRACK_CTRL = [
    (160, 432), (216, 435), (270, 429), (324, 414), (371, 382),
    (404, 333), (420, 276), (414, 216), (394, 162), (359, 118),
    (314, 92), (269, 96), (234, 112), (204, 107), (169, 88),
    (129, 100), (98, 136), (82, 186), (76, 242), (81, 298),
    (90, 350), (100, 394), (112, 420), (128, 431),
]


def catmull(p0, p1, p2, p3, t):
    t2 = t * t; t3 = t2 * t
    x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t +
               (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
               (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
    y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t +
               (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
               (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
    return (x, y)


def build_waypoints():
    p = TRACK_CTRL
    n = len(p)
    dense = []
    for i in range(n):
        p0 = p[(i - 1) % n]; p1 = p[i]; p2 = p[(i + 1) % n]; p3 = p[(i + 2) % n]
        for k in range(60):
            dense.append(catmull(p0, p1, p2, p3, k / 60.0))
    dense.append(dense[0])
    lens = [0.0]
    for i in range(len(dense) - 1):
        a = dense[i]; b = dense[i + 1]
        lens.append(lens[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    total = lens[-1]
    wps = []
    for k in range(NUM_WP):
        target = total * k / NUM_WP
        j = 0
        while j < len(lens) - 1 and lens[j + 1] < target:
            j += 1
        seg = lens[j + 1] - lens[j]
        t = 0.0 if seg <= 1e-9 else (target - lens[j]) / seg
        a = dense[j]; b = dense[min(j + 1, len(dense) - 1)]
        wps.append((int(round(a[0] + (b[0] - a[0]) * t)),
                    int(round(a[1] + (b[1] - a[1]) * t))))
    return wps, total


def nearest_track(px, py, wps):
    """Return (distance to centerline, along-track distance)."""
    n = len(wps)
    best_d2 = 1e18
    best_along = 0.0
    cum = 0.0
    for i in range(n):
        ax, ay = wps[i]; bx, by = wps[(i + 1) % n]
        sx = bx - ax; sy = by - ay
        l2 = sx * sx + sy * sy
        l = math.sqrt(l2)
        t = ((px - ax) * sx + (py - ay) * sy) / float(l2) if l2 else 0.0
        t = max(0.0, min(1.0, t))
        qx = ax + sx * t; qy = ay + sy * t
        d2 = (px - qx) ** 2 + (py - qy) ** 2
        if d2 < best_d2:
            best_d2 = d2
            best_along = cum + l * t
        cum += l
    return math.sqrt(best_d2), best_along


BOOST_PADS = [
    # (x0, y0, x1, y1, dir) dir: 0 up, 1 down  (script uses the same rects)
    (402, 228, 432, 268, 0),
    (66, 252, 96, 292, 1),
]


def make_track(wps):
    W = H = 512
    cv = Canvas(W, H, (38, 158, 56))
    # Precompute distance/along fields
    dist = [[0.0] * W for _ in range(H)]
    along = [[0.0] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            d, a = nearest_track(x + 0.5, y + 0.5, wps)
            dist[y][x] = d
            along[y][x] = a
    grass_a = (32, 148, 50)
    grass_b = (44, 172, 62)
    grass_c = (56, 188, 72)
    road_base = (206, 168, 118)
    road_mid = (196, 156, 108)
    road_grain = (182, 142, 96)
    road_hi = (222, 186, 138)
    road_edge = (116, 84, 52)
    road_line = (242, 224, 182)
    sand = (228, 200, 140)
    sand_dark = (204, 172, 112)
    kerb_red = (224, 42, 42)
    kerb_red_d = (176, 28, 32)
    kerb_white = (248, 246, 240)
    kerb_white_d = (212, 206, 194)
    for y in range(H):
        for x in range(W):
            d = dist[y][x]
            # Bright Mario Circuit-style lawn checker (32px subtle bands reduce shimmer)
            ck = ((x >> 4) + (y >> 4)) & 1
            stripe = (y >> 5) & 1
            if ck:
                c = grass_c if stripe else grass_b
            else:
                c = grass_b if stripe else grass_a
            hsh = (x * 73856093 ^ y * 19349663) & 0xffff
            if hsh < 900:
                c = shade(c, 1.07)
            elif hsh < 1500:
                c = shade(c, 0.93)
            # subtle flower clusters away from road
            if (hsh % 1031) < 18 and d > ROAD_HALF + KERB + SHOULDER + 10:
                fx, fy = (x // 4) * 4, (y // 4) * 4
                h2 = (fx * 31 + fy * 17) & 0xff
                petal = (252, 228, 72) if h2 < 95 else ((252, 252, 252) if h2 < 170 else (248, 128, 178))
                if (x - fx, y - fy) in ((1, 1), (2, 1), (1, 2)):
                    c = petal
            if d <= ROAD_HALF + KERB + SHOULDER:
                if d <= ROAD_HALF:
                    # Smooth warm Mario Circuit 1 asphalt/sandstone (no harsh grid lines!)
                    c = road_base
                    if (hsh & 7) == 0:
                        c = road_mid
                    elif (hsh & 31) == 1:
                        c = road_grain
                    elif (hsh & 63) == 2:
                        c = road_hi
                    # Subtle worn racing groove near center of road
                    if d < 10.0:
                        c = shade(c, 0.97)
                    # Crisp faint dashed centerline guide (helps read corners in Mode 7)
                    if d <= 1.1 and (int(along[y][x] / 12.0) & 1) == 0:
                        c = road_line
                    # Crisp outer edge darkening right beside curbs
                    if d > ROAD_HALF - 1.5:
                        c = road_edge
                    elif d > ROAD_HALF - 3.0:
                        c = shade(road_mid, 0.90)
                elif d <= ROAD_HALF + KERB:
                    # Clean alternating red / white racing curbs
                    block = int(along[y][x] / 11.0) & 1
                    outer = d > ROAD_HALF + KERB - 1.2
                    if block:
                        c = kerb_red_d if outer else kerb_red
                    else:
                        c = kerb_white_d if outer else kerb_white
                else:
                    # Clean sandy run-off shoulder
                    c = sand if ((x + y) & 3) else sand_dark
                    if d > ROAD_HALF + KERB + SHOULDER - 1.0:
                        c = (32, 114, 46)
            cv.set(x, y, c)

    # ---------------- water pond in the infield ---------------------------
    def pond(cx, cy, rx, ry):
        for y in range(int(cy - ry - 10), int(cy + ry + 11)):
            for x in range(int(cx - rx - 10), int(cx + rx + 11)):
                if not (0 <= x < W and 0 <= y < H):
                    continue
                if dist[y][x] < ROAD_HALF + KERB + SHOULDER + 10:
                    continue
                q = ((x - cx) / float(rx)) ** 2 + ((y - cy) / float(ry)) ** 2
                wob = 0.06 * math.sin(math.atan2(y - cy, x - cx) * 5.0 + 1.3)
                if q <= 1.0:
                    if q < 0.50:
                        c = (30, 102, 206)
                    elif q < 0.80:
                        c = (46, 128, 228)
                    else:
                        c = (78, 166, 246)
                    if ((x + y * 3) & 31) == 0 and q < 0.88:
                        c = (182, 232, 255)
                    cv.set(x, y, c)
                elif q <= 1.0 + wob + 0.09:
                    cv.set(x, y, (236, 210, 148) if ((x + y) & 1) else (210, 178, 116))
                elif q <= 1.0 + wob + 0.13:
                    cv.set(x, y, (28, 128, 46))
    pond(252, 252, 62, 44)
    pond(170, 300, 24, 17)
    for (lx, ly) in ((238, 246), (262, 262), (276, 240), (168, 298)):
        cv.ellipse(lx, ly, 5, 3, (42, 162, 62))
        cv.ellipse(lx - 1, ly - 1, 2, 1, (94, 210, 92))
        cv.rect(lx + 4, ly, lx + 5, ly, (46, 128, 228))

    # ---------------- start / finish checker (single line at y~432) --------
    for yy in range(432 - ROAD_HALF, 432 + ROAD_HALF + 1):
        for xx in range(154, 167):
            if dist[yy][xx] <= ROAD_HALF:
                cb = ((xx // 4) + (yy // 4)) & 1
                cv.set(xx, yy, (252, 252, 252) if cb else (20, 20, 28))
    # White start-line trim stripes
    for yy in range(432 - ROAD_HALF, 432 + ROAD_HALF + 1):
        if dist[yy][153] <= ROAD_HALF:
            cv.set(153, yy, (252, 252, 252))
        if dist[yy][167] <= ROAD_HALF:
            cv.set(167, yy, (252, 252, 252))

    # ---------------- boost pads (sleek glowing chevrons) ------------------
    for (x0, y0, x1, y1, d) in BOOST_PADS:
        cv.rect(x0, y0, x1, y1, (26, 68, 186))
        cv.frame(x0, y0, x1, y1, (250, 252, 255))
        cv.frame(x0 + 2, y0 + 2, x1 - 2, y1 - 2, (255, 182, 36))
        cx = (x0 + x1) // 2
        for j in range(3):
            if d == 0:
                base = y1 - 5 - j * 11
                for k in range(8):
                    col = (255, 236, 92) if j != 1 else (255, 252, 200)
                    cv.rect(cx - k * 2 + 1, base - k, cx - k * 2 + 2, base - k + 1, col)
                    cv.rect(cx + k * 2 - 2, base - k, cx + k * 2 - 1, base - k + 1, col)
            else:
                base = y0 + 5 + j * 11
                for k in range(8):
                    col = (255, 236, 92) if j != 1 else (255, 252, 200)
                    cv.rect(cx - k * 2 + 1, base + k, cx - k * 2 + 2, base + k + 1, col)
                    cv.rect(cx + k * 2 - 2, base + k, cx + k * 2 - 1, base + k + 1, col)

    # ---------------- decorations -------------------------------------------
    def tree(tx, ty, r):
        if not (r + 4 < tx < W - r - 4 and r + 4 < ty < H - r - 4):
            return
        if dist[ty][tx] < ROAD_HALF + KERB + SHOULDER + r + 2:
            return
        cv.ellipse(tx + 4, ty + 5, r, int(r * 0.72), (18, 96, 38))
        cv.ellipse(tx, ty, r, r, (14, 92, 36))
        cv.ellipse(tx, ty - 1, r - 2, r - 2, (34, 144, 52))
        cv.ellipse(tx - 2, ty - 3, r - 4, r - 4, (64, 182, 70))
        cv.ellipse(tx - 3, ty - 4, max(1, r - 7), max(1, r - 7), (116, 218, 94))

    def mushroom(mx, my):
        if dist[my][mx] < ROAD_HALF + KERB + SHOULDER + 10:
            return
        cv.ellipse(mx + 2, my + 5, 7, 4, (22, 112, 44))
        cv.rect(mx - 2, my, mx + 2, my + 6, (244, 232, 206))
        cv.rect(mx - 2, my + 4, mx + 2, my + 6, (212, 196, 168))
        cv.ellipse(mx, my - 2, 8, 5, (34, 24, 32))
        cv.ellipse(mx, my - 3, 7, 4, (226, 44, 44))
        for (sx, sy) in ((-4, -4), (3, -5), (0, -2), (-1, -6)):
            cv.ellipse(mx + sx, my + sy, 1.4, 1.4, (252, 248, 240))

    def bush(bx, by):
        if dist[by][bx] < ROAD_HALF + KERB + SHOULDER + 10:
            return
        cv.ellipse(bx, by + 1, 10, 6, (18, 106, 40))
        cv.ellipse(bx, by, 9, 5, (40, 158, 60))
        cv.ellipse(bx - 3, by - 2, 4, 2, (88, 202, 82))
        cv.ellipse(bx + 3, by - 1, 3, 2, (72, 184, 72))

    for (tx, ty, r) in [
        (52, 44, 12), (104, 46, 10), (230, 42, 11), (356, 46, 12), (448, 52, 11),
        (474, 132, 12), (474, 250, 10), (470, 356, 12), (438, 446, 11),
        (342, 470, 12), (250, 474, 10), (160, 478, 11), (64, 462, 11),
        (40, 360, 12), (38, 250, 10), (42, 150, 11),
        (180, 198, 11), (330, 186, 12), (352, 300, 11), (192, 352, 10),
        (310, 338, 10), (168, 236, 9),
    ]:
        tree(tx, ty, r)
    for (mx, my) in [(205, 132), (372, 240), (140, 344), (298, 410), (60, 412), (420, 92)]:
        mushroom(mx, my)
    for (bx, by) in [(190, 160), (350, 352), (122, 180), (400, 420), (55, 312)]:
        bush(bx, by)
    return cv


# ---------------------------------------------------------------------------
# Panoramic sky / horizon
# ---------------------------------------------------------------------------
def make_sky():
    W, H = 512, 84
    cv = Canvas(W, H, (72, 150, 240))
    for y in range(H):
        t = y / float(H - 1)
        c = lerp((52, 128, 236), (168, 224, 255), t ** 0.85)
        cv.rect(0, y, W - 1, y, c)
    # sun with dithered halo
    sx, sy = 408, 18
    for r, col in ((18, (150, 196, 246)), (14, (255, 236, 140)), (11, (255, 248, 190)), (8, (255, 252, 236))):
        cv.ellipse(sx, sy, r, r, col)
    # clouds (wrapped)
    def cloud(cx, cy, s, col, shade_col):
        for dx in (-W, 0, W):
            x = cx + dx
            cv.ellipse(x, cy, 22 * s, 6 * s, shade_col)
            cv.ellipse(x - 12 * s, cy + 1 * s, 14 * s, 5 * s, col)
            cv.ellipse(x + 2 * s, cy - 2 * s, 14 * s, 7 * s, col)
            cv.ellipse(x + 14 * s, cy + 1 * s, 12 * s, 5 * s, col)
            cv.ellipse(x - 2 * s, cy - 4 * s, 9 * s, 4 * s, (255, 255, 255))
    cloud(88, 26, 1.0, (244, 250, 255), (196, 224, 248))
    cloud(236, 16, 0.75, (244, 250, 255), (196, 224, 248))
    cloud(330, 32, 0.9, (244, 250, 255), (196, 224, 248))
    cloud(478, 24, 0.65, (244, 250, 255), (196, 224, 248))
    # distant blue mountains (tileable)
    for x in range(W):
        a = x * math.pi * 2.0 / W
        h1 = 12 + 9 * math.sin(a * 2 + 0.4) + 5 * math.sin(a * 5 + 1.1)
        h2 = 8 + 6 * math.sin(a * 3 + 2.2) + 3 * math.sin(a * 7 + 0.3)
        top1 = int(H - 20 - max(0, h1))
        top2 = int(H - 13 - max(0, h2))
        for y in range(max(0, top1), H - 6):
            c = lerp((92, 132, 206), (124, 168, 226), (y - top1) / 26.0)
            if (x + y) % 5 == 0:
                c = shade(c, 1.08)
            cv.set(x, y, c)
        for y in range(max(0, top2), H):
            c = (64, 150, 90) if y < top2 + 2 else (42, 122, 72)
            cv.set(x, y, c)
    # rolling green hills with trees (tileable)
    for x in range(W):
        a = x * math.pi * 2.0 / W
        hill = 12 + 6 * math.sin(a * 1 + 0.2) + 3 * math.sin(a * 2 + 1.7)
        top = int(H - 4 - hill)
        for y in range(max(0, top), H):
            t = (y - top) / float(max(1, H - top))
            c = lerp((52, 162, 66), (26, 118, 44), t)
            if (x * 7 + y * 3) % 11 == 0 and t > 0.25:
                c = (74, 184, 78)
            cv.set(x, y, c)
    # little distant tree dots on hills
    for tx, ty in [(30, 69), (88, 72), (142, 70), (210, 73), (268, 70), (322, 72), (390, 69), (452, 72), (500, 70)]:
        cv.ellipse(tx, ty, 3, 4, (18, 96, 40))
        cv.ellipse(tx - 1, ty - 1, 1.5, 2, (40, 142, 58))
    return cv


# ---------------------------------------------------------------------------
# Karts (48x48 rear view) and animal drivers
# ---------------------------------------------------------------------------
def rounded_rect(cv, x0, y0, x1, y1, c, cut=1):
    cv.rect(x0 + cut, y0, x1 - cut, y1, c)
    cv.rect(x0, y0 + cut, x1, y1 - cut, c)


def draw_tire(cv, side):
    # Rounded, chunky rear slick racing tire (side 0 = left, 1 = right)
    x0 = 4 if side == 0 else 33
    x1 = x0 + 10
    y0, y1 = 29, 45
    OUT = (18, 16, 26)
    RUB = (42, 42, 56)
    HI  = (82, 84, 108)
    SH  = (24, 24, 34)
    # Outer dark rounded silhouette
    rounded_rect(cv, x0, y0, x1, y1, OUT, cut=3)
    # Inner rubber body
    rounded_rect(cv, x0 + 1, y0 + 1, x1 - 1, y1 - 1, RUB, cut=2)
    # Curved top sheen & bottom contact shadow
    cv.rect(x0 + 2, y0 + 1, x1 - 2, y0 + 3, HI)
    cv.rect(x0 + 1, y1 - 3, x1 - 1, y1 - 1, SH)
    # Subtle slick groove bands
    for yy in (y0 + 5, y0 + 9, y0 + 12):
        cv.rect(x0 + 2, yy, x1 - 2, yy, SH)
    # Inner rim highlight facing center of kart
    rx = x1 - 2 if side == 0 else x0 + 2
    cv.rect(rx, y0 + 4, rx, y1 - 4, (108, 112, 136))


def draw_kart_base(cv, main, dark, light, accent, emblem=None):
    # Rear tires first (wider stance, low-slung)
    draw_tire(cv, 0)
    draw_tire(cv, 1)
    # Twin chrome exhaust pipes tucked under rear bumper
    for ex in (14, 29):
        rounded_rect(cv, ex, 39, ex + 5, 46, (20, 20, 30), cut=1)
        cv.rect(ex + 1, 40, ex + 4, 44, (162, 166, 184))
        cv.rect(ex + 1, 40, ex + 4, 41, (232, 236, 248))
        cv.rect(ex + 2, 43, ex + 3, 45, (48, 48, 62))
    # Rear bumper bar
    rounded_rect(cv, 12, 39, 35, 42, (22, 20, 30), cut=1)
    cv.rect(13, 40, 34, 41, (182, 186, 202))
    # Sculpted rounded chassis cowling
    rounded_rect(cv, 11, 28, 36, 40, (24, 18, 28), cut=3)
    rounded_rect(cv, 12, 29, 35, 39, main, cut=2)
    # Top highlight & lower shade
    cv.rect(14, 29, 33, 31, light)
    cv.rect(13, 37, 34, 39, dark)
    # Side racing stripe band
    cv.rect(13, 33, 34, 35, accent)
    cv.rect(14, 33, 33, 33, shade(accent, 1.25))
    # Center emblem / number plate
    rounded_rect(cv, 20, 32, 27, 37, (24, 22, 32), cut=1)
    cv.rect(21, 33, 26, 36, (250, 250, 252))
    if emblem:
        cv.rect(23, 34, 24, 35, emblem)
    # Compact tail lights
    cv.rect(14, 34, 16, 35, (255, 228, 76))
    cv.rect(31, 34, 33, 35, (255, 228, 76))
    # Curved seat backrest
    rounded_rect(cv, 16, 22, 31, 30, (26, 22, 36), cut=2)
    cv.rect(18, 23, 29, 25, (64, 56, 84))


def draw_driver_body(cv, shirt, shirt_dark, shirt_light, overall=None):
    # Compact rounded shoulders & racing jacket seen from behind
    rounded_rect(cv, 15, 19, 32, 28, (24, 18, 28), cut=3)
    rounded_rect(cv, 16, 20, 31, 27, shirt, cut=2)
    cv.rect(18, 20, 29, 21, shirt_light)
    cv.rect(17, 25, 30, 27, shirt_dark)
    if overall:
        cv.rect(21, 21, 26, 26, overall)
        cv.rect(22, 21, 25, 22, (255, 255, 255))


def outline_head_ellipse(cv, cx, cy, rx, ry, fill, outline=(26, 18, 24)):
    cv.ellipse(cx, cy, rx + 1, ry + 1, outline)
    cv.ellipse(cx, cy, rx, ry, fill)
    cv.ellipse(cx, cy + max(1, ry // 2), max(1, rx - 2), max(1, ry // 3), shade(fill, 0.82))
    cv.ellipse(cx - max(1, rx // 3), cy - max(1, ry // 3), max(1, rx // 3), max(1, ry // 4), shade(fill, 1.28))


def make_kart_fox():
    cv = Canvas(48, 48)
    main, dark, light, accent = (230, 54, 44), (146, 24, 30), (255, 118, 86), (252, 222, 92)
    # Tucked fluffy fox tail curving gracefully behind right fender
    cv.ellipse(37, 27, 5, 4, (28, 18, 22))
    cv.ellipse(39, 23, 4, 5, (28, 18, 22))
    cv.ellipse(37, 27, 4, 3, (238, 128, 34))
    cv.ellipse(39, 23, 3, 4, (244, 146, 48))
    cv.ellipse(40, 20, 2, 2, (255, 248, 234))
    draw_kart_base(cv, main, dark, light, accent, emblem=(230, 54, 44))
    draw_driver_body(cv, (230, 54, 44), (146, 24, 30), (255, 118, 86), overall=(250, 244, 224))
    orange = (242, 134, 36); odark = (172, 74, 20); cream = (255, 246, 228); ear_dark = (52, 28, 26)
    # Symmetrical pointed fox ears
    for ex, tilt in ((16, -2), (32, 2)):
        cv.poly([(ex - 4, 13), (ex + tilt, 2), (ex + 4, 13)], (26, 18, 24))
        cv.poly([(ex - 2, 12), (ex + tilt, 4), (ex + 2, 12)], orange)
        cv.poly([(ex - 1, 7), (ex + tilt, 4), (ex + 1, 7)], ear_dark)
    # Rounded back-of-head (warm orange with soft lower cheek fluff so he
    # clearly faces away from the camera, never like backward eyes)
    outline_head_ellipse(cv, 24, 14, 9, 7, orange)
    cv.ellipse(15, 17, 2, 2, (26, 18, 24))
    cv.ellipse(15, 17, 1, 1, cream)
    cv.ellipse(33, 17, 2, 2, (26, 18, 24))
    cv.ellipse(33, 17, 1, 1, cream)
    cv.rect(23, 8, 25, 13, odark)
    cv.rect(20, 18, 28, 20, cream)
    return cv


def make_kart_frog():
    cv = Canvas(48, 48)
    main, dark, light, accent = (44, 118, 228), (24, 68, 154), (108, 174, 255), (252, 226, 74)
    draw_kart_base(cv, main, dark, light, accent, emblem=(44, 118, 228))
    draw_driver_body(cv, (44, 118, 228), (24, 68, 154), (108, 174, 255), overall=(252, 232, 92))
    green = (84, 194, 72); gdark = (36, 116, 52); gbell = (214, 242, 152)
    # Clean round dome eye bumps behind head
    for ex in (18, 30):
        cv.ellipse(ex, 8, 4, 4, (20, 48, 32))
        cv.ellipse(ex, 8, 3, 3, green)
        cv.ellipse(ex, 7, 1, 1, (168, 236, 136))
    # Wide cute frog head
    outline_head_ellipse(cv, 24, 14, 10, 6, green, (20, 48, 32))
    cv.ellipse(24, 17, 7, 2, gbell)
    # Small subtle dorsal spots
    cv.ellipse(20, 12, 1, 1, gdark)
    cv.ellipse(28, 12, 1, 1, gdark)
    # Cute red racing scarf trailing slightly
    cv.rect(20, 19, 28, 21, (224, 52, 48))
    cv.rect(21, 20, 27, 20, (255, 112, 96))
    return cv


def make_kart_bunny():
    cv = Canvas(48, 48)
    main, dark, light, accent = (236, 98, 168), (154, 42, 104), (255, 166, 210), (255, 242, 248)
    draw_kart_base(cv, main, dark, light, accent, emblem=(236, 98, 168))
    draw_driver_body(cv, (236, 98, 168), (154, 42, 104), (255, 166, 210), overall=(255, 248, 252))
    white = (248, 244, 240); pink = (252, 152, 192); wdark = (196, 182, 190)
    # Cute tall rounded bunny ears (stay cleanly inside 48x48!)
    for ex, lean in ((19, -1), (29, 1)):
        cv.ellipse(ex + lean, 8, 4, 7, (28, 20, 28))
        cv.ellipse(ex + lean, 8, 3, 6, white)
        cv.ellipse(ex + lean, 8, 1, 4, pink)
    outline_head_ellipse(cv, 24, 15, 8, 6, white, (28, 20, 28))
    cv.ellipse(24, 18, 5, 2, wdark)
    # Cute pink ribbon bow on back of right ear
    cv.rect(28, 11, 30, 13, (228, 44, 96))
    cv.rect(31, 10, 33, 12, (228, 44, 96))
    cv.set(30, 12, (255, 224, 88))
    # Fluffy cotton tail pom-pom centered at seat base
    cv.ellipse(24, 26, 4, 3, (28, 20, 28))
    cv.ellipse(24, 26, 3, 2, (252, 250, 248))
    return cv


def make_kart_penguin():
    cv = Canvas(48, 48)
    main, dark, light, accent = (250, 186, 32), (182, 112, 12), (255, 228, 112), (34, 42, 68)
    draw_kart_base(cv, main, dark, light, accent, emblem=(34, 42, 68))
    draw_driver_body(cv, (38, 50, 82), (18, 24, 44), (82, 102, 148), overall=(250, 250, 252))
    navy = (34, 44, 74); white = (250, 250, 252); orange = (255, 148, 34)
    # Cute round navy flippers tucked neatly at driver sides
    cv.ellipse(14, 23, 3, 5, (14, 16, 28))
    cv.ellipse(14, 23, 2, 4, navy)
    cv.ellipse(34, 23, 3, 5, (14, 16, 28))
    cv.ellipse(34, 23, 2, 4, navy)
    # Round head with clean white collar wrap
    outline_head_ellipse(cv, 24, 14, 8, 7, navy, (14, 16, 28))
    cv.ellipse(24, 18, 6, 2, white)
    cv.ellipse(20, 11, 3, 1, (92, 114, 164))
    # Cute tiny tuft on top
    cv.rect(23, 5, 24, 7, navy)
    # Small orange beak peeking slightly right (subtle 3/4 charm)
    cv.poly([(31, 14), (36, 15), (31, 16)], (14, 16, 28))
    cv.poly([(32, 14), (35, 15), (32, 16)], orange)
    # Red scarf band across back
    cv.rect(19, 19, 29, 21, (226, 52, 48))
    cv.rect(20, 20, 28, 20, (255, 116, 98))
    return cv


def make_smoke():
    cv = Canvas(24, 18)
    for (cx, cy, rx, ry, col) in (
        (7, 11, 6, 5, (126, 156, 196)), (16, 10, 7, 6, (126, 156, 196)), (12, 7, 6, 5, (126, 156, 196)),
        (7, 10, 5, 4, (228, 238, 250)), (16, 9, 6, 5, (228, 238, 250)), (12, 6, 5, 4, (244, 248, 255)),
        (9, 8, 3, 2, (255, 255, 255)), (15, 7, 3, 2, (255, 255, 255)),
    ):
        cv.ellipse(cx, cy, rx, ry, col)
    return cv


def make_kart_shadow():
    cv = Canvas(48, 14)
    cv.ellipse(24, 7, 19, 5, (8, 20, 16))
    cv.ellipse(24, 7, 16, 4, (10, 28, 20))
    return cv


def make_flame():
    cv = Canvas(20, 22)
    # flame pointing down (exhaust out the back toward the camera)
    cv.poly([(4, 2), (16, 2), (14, 12), (10, 20), (6, 12)], (198, 58, 28))
    cv.poly([(6, 2), (14, 2), (13, 10), (10, 17), (7, 10)], (255, 132, 32))
    cv.poly([(8, 2), (12, 2), (11, 8), (10, 13), (9, 8)], (255, 226, 92))
    cv.rect(9, 2, 11, 6, (255, 252, 228))
    cv.rect(9, 14, 11, 16, (255, 226, 92))
    return cv


# ---------------------------------------------------------------------------
# Pickups and items (24x24)
# ---------------------------------------------------------------------------
def make_coin():
    cv = Canvas(18, 22)
    cv.ellipse(9, 11, 8, 10, (110, 62, 14))
    cv.ellipse(9, 11, 7, 9, (252, 198, 32))
    cv.ellipse(9, 11, 5, 8, (255, 228, 84))
    cv.ellipse(9, 11, 2, 6, (230, 150, 18))
    cv.ellipse(9, 11, 1, 3, (255, 244, 152))
    cv.ellipse(6, 6, 2, 3, (255, 252, 206))
    cv.rect(12, 5, 13, 8, (255, 244, 150))
    cv.set(2, 4, (255, 255, 255)); cv.set(15, 17, (255, 255, 255))
    return cv


def make_item_box():
    cv = Canvas(32, 32)
    # rounded square with rainbow gradient edge
    for y in range(2, 30):
        for x in range(2, 30):
            if (x in (2, 29) and y in (2, 29)):
                continue
            # hue-ish rainbow by x + y
            t = ((x + y) % 30) / 30.0
            r = int(127 + 127 * math.sin(6.283 * (t + 0.0)))
            g = int(127 + 127 * math.sin(6.283 * (t + 0.33)))
            b = int(127 + 127 * math.sin(6.283 * (t + 0.66)))
            # decide border vs panel
            edge = (x < 6 or x > 25 or y < 6 or y > 25)
            if edge:
                cv.set(x, y, (r, g, b))
            else:
                c = (228, 238, 255) if ((y - 6) // 5) & 1 else (244, 248, 255)
                cv.set(x, y, c)
    cv.frame(1, 2, 30, 29, (20, 20, 40))
    cv.frame(2, 1, 29, 30, (20, 20, 40))
    cv.frame(2, 2, 29, 29, (30, 30, 54))
    # ? glyph 4px scale centered
    render_text(cv, "?", 16, 6, 4, gradient_fill((255, 236, 120), (240, 96, 40)),
                outline=(30, 20, 50), outline_px=1, shadow=(12, 12, 30), shadow_off=2, align="center")
    # sparkles
    for (x, y) in ((5, 5), (26, 7), (7, 26)):
        cv.set(x, y, (255, 255, 255))
        cv.set(x - 1, y, (255, 255, 255)); cv.set(x + 1, y, (255, 255, 255))
        cv.set(x, y - 1, (255, 255, 255)); cv.set(x, y + 1, (255, 255, 255))
    return cv


def make_banana():
    cv = Canvas(24, 24)
    # crescent peel
    pts = [(4, 5), (8, 11), (14, 15), (20, 16), (22, 20), (17, 22), (10, 21), (5, 17), (2, 11), (2, 6)]
    cv.poly(pts, (70, 40, 12))
    inner = [(5, 7), (8, 12), (14, 16), (19, 17), (20, 19), (16, 20), (11, 19), (7, 16), (4, 11), (4, 7)]
    cv.poly(inner, (252, 212, 44))
    cv.line(6, 8, 12, 15, (255, 240, 120), 2)
    cv.line(12, 16, 18, 18, (232, 170, 24), 2)
    cv.rect(4, 4, 6, 6, (106, 62, 20))
    cv.rect(20, 19, 22, 21, (106, 62, 20))
    cv.set(6, 8, (255, 252, 190))
    return cv


def make_shell():
    cv = Canvas(24, 24)
    cv.ellipse(12, 13, 10, 8, (16, 46, 24))
    cv.ellipse(12, 13, 9, 7, (60, 184, 72))
    cv.ellipse(12, 11, 7, 6, (96, 218, 92))
    cv.ellipse(9, 9, 3, 2, (176, 246, 152))
    # spots
    for (x, y, r) in ((16, 10, 2), (8, 13, 2), (14, 15, 2)):
        cv.ellipse(x, y, r, r, (36, 142, 60))
    # white rim
    cv.ellipse(12, 18, 10, 3, (22, 54, 30))
    cv.ellipse(12, 18, 9, 2, (244, 240, 210))
    cv.ellipse(12, 18, 6, 1, (206, 196, 150))
    return cv


def make_shroom():
    cv = Canvas(24, 24)
    cv.ellipse(12, 21, 8, 3, (92, 44, 30))
    # stem
    cv.ellipse(12, 17, 6, 5, (40, 24, 26))
    cv.ellipse(12, 17, 5, 4, (252, 238, 206))
    cv.ellipse(10, 17, 2, 2, (255, 252, 232))
    # cap
    cv.ellipse(12, 11, 11, 8, (40, 24, 26))
    cv.ellipse(12, 11, 10, 7, (226, 48, 48))
    cv.ellipse(8, 8, 5, 3, (255, 110, 88))
    for (x, y, rx, ry) in ((7, 10, 2, 2), (15, 8, 2, 2), (16, 13, 2, 2), (10, 14, 1, 1)):
        cv.ellipse(x, y, rx, ry, (252, 248, 240))
    # eyes on stem
    cv.set(10, 17, (40, 24, 26)); cv.set(14, 17, (40, 24, 26))
    return cv


def make_star():
    cv = Canvas(24, 24)
    pts = []
    cx, cy = 12, 12
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        r = 11 if i % 2 == 0 else 5
        pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
    cv.poly([(p[0], p[1] + 1.4) for p in pts], (70, 38, 8))
    cv.poly(pts, (255, 206, 36))
    cv.poly([(cx + (p[0] - cx) * 0.78, cy + (p[1] - cy) * 0.78) for p in pts], (255, 232, 92))
    cv.poly([(cx + (p[0] - cx) * 0.45, cy + (p[1] - cy) * 0.45) for p in pts], (255, 250, 180))
    # eyes
    cv.rect(9, 11, 10, 13, (30, 20, 34))
    cv.rect(14, 11, 15, 13, (30, 20, 34))
    cv.set(9, 11, (255, 255, 255)); cv.set(14, 11, (255, 255, 255))
    return cv


# ---------------------------------------------------------------------------
# HUD, minimap, title, banners
# ---------------------------------------------------------------------------
def make_hud():
    cv = Canvas(320, 28)
    cv.rect(0, 0, 319, 27, (10, 18, 42))
    cv.rect(0, 0, 319, 1, (46, 72, 128))
    cv.rect(0, 25, 319, 25, (238, 190, 56))
    cv.rect(0, 26, 319, 27, (126, 82, 20))
    for x in range(4, 316, 8):
        cv.set(x, 24, (90, 112, 166))
    return cv


def make_item_frame():
    cv = Canvas(48, 42)
    for y in range(42):
        for x in range(48):
            # rounded rect mask
            inside = (2 <= x <= 45 and 2 <= y <= 39)
            if (x < 5 and y < 5) or (x > 42 and y < 5) or (x < 5 and y > 36) or (x > 42 and y > 36):
                inside = (4 <= x <= 43 and 5 <= y <= 36)
            if not inside:
                continue
            c = (18, 26, 58)
            if x in (3, 44) or y in (3, 38):
                c = (238, 190, 56)
            elif x in (4, 43) or y in (4, 37):
                c = (46, 102, 214)
            elif x in (6, 41) or y in (6, 35):
                c = (248, 248, 252)
            elif x in (7, 40) or y in (7, 34):
                c = (128, 176, 250)
            else:
                c = (20, 32, 74)
                if ((x - 8) + (y - 8)) % 8 == 0:
                    c = (28, 44, 96)
            cv.set(x, y, c)
    return cv


def make_minimap(wps):
    cv = Canvas(68, 68)
    # panel rounded
    for y in range(68):
        for x in range(68):
            if x < 2 or y < 2 or x > 65 or y > 65:
                continue
            if (x < 6 and y < 6) or (x > 61 and y < 6) or (x < 6 and y > 61) or (x > 61 and y > 61):
                continue
            cv.set(x, y, (12, 24, 58))
    cv.frame(2, 2, 65, 65, (238, 190, 56))
    cv.frame(3, 3, 64, 64, (72, 110, 190))
    # inner field tint
    cv.rect(5, 5, 62, 62, (18, 38, 70))
    # track line mapped from 512 world to 52 px with 8px margin
    def mp(p):
        return (8 + int(round(p[0] * 52.0 / 512.0)), 8 + int(round(p[1] * 52.0 / 512.0)))
    n = len(wps)
    for i in range(n):
        a = mp(wps[i]); b = mp(wps[(i + 1) % n])
        cv.line(a[0], a[1], b[0], b[1], (80, 56, 38), 6)
        cv.line(a[0], a[1], b[0], b[1], (228, 188, 120), 4)
        cv.line(a[0], a[1], b[0], b[1], (250, 230, 180), 1)
    # start line marker
    sx, sy = mp(wps[0])
    cv.rect(sx - 1, sy - 3, sx + 1, sy + 3, (255, 255, 255))
    cv.set(sx, sy, (20, 20, 30))
    # pond hint
    cv.ellipse(8 + int(252 * 52 / 512), 8 + int(252 * 52 / 512), 6, 4, (44, 126, 214))
    return cv


def make_dot(fill):
    cv = Canvas(9, 9)
    cv.ellipse(4, 4, 4, 4, (14, 14, 22))
    cv.ellipse(4, 4, 3, 3, fill)
    cv.set(3, 2, (255, 255, 255))
    return cv


def make_logo():
    cv = Canvas(288, 98)
    # soft dark backing plate for readability over the live title scene
    for y in range(6, 90):
        for x in range(8, 280):
            if (x < 20 and y < 18) or (x > 267 and y < 18) or (x < 20 and y > 77) or (x > 267 and y > 77):
                continue
            cv.set(x, y, (10, 16, 44))
    cv.frame(10, 8, 277, 87, (238, 190, 56))
    cv.frame(11, 9, 276, 86, (56, 96, 190))
    for x in range(20, 270, 8):
        cv.set(x, 12, (60, 100, 196)); cv.set(x, 83, (60, 100, 196))
    # checkered strips at the corners
    for i in range(6):
        for j in range(2):
            c = (250, 250, 250) if (i + j) & 1 else (20, 20, 30)
            cv.rect(14 + i * 5, 13 + j * 5, 18 + i * 5, 17 + j * 5, c)
            cv.rect(254 + i * 5, 78 + j * 5, 258 + i * 5, 82 + j * 5, c)
    # SUPER
    render_text(cv, "SUPER", 42, 12, 2, gradient_fill((255, 252, 200), (255, 190, 40)),
                outline=(28, 24, 62), outline_px=1, shadow=(8, 8, 24), shadow_off=2)
    # MACO KART
    render_text(cv, "MACO KART", 144, 34, 4,
                gradient_fill((255, 96, 64), (255, 224, 96), mid=(255, 188, 48)),
                outline=(54, 20, 48), outline_px=2, shadow=(10, 8, 24), shadow_off=3,
                align="center", bold=True)
    # tiny star and ears decorations
    for (sx, sy) in ((218, 16), (252, 22), (36, 62), (250, 66)):
        cv.rect(sx, sy - 3, sx, sy + 3, (255, 240, 120))
        cv.rect(sx - 3, sy, sx + 3, sy, (255, 240, 120))
        cv.rect(sx - 1, sy - 1, sx + 1, sy + 1, (255, 255, 230))
    # subtitle
    render_text(cv, "ANIMAL KART GP", 144, 70, 2, (248, 248, 255),
                outline=(20, 24, 62), outline_px=1, align="center")
    return cv


def make_controls_panel():
    cv = Canvas(288, 60)
    for y in range(60):
        for x in range(288):
            if (x < 8 and y < 8) or (x > 279 and y < 8) or (x < 8 and y > 51) or (x > 279 and y > 51):
                continue
            cv.set(x, y, (10, 18, 46))
    cv.frame(4, 4, 283, 55, (238, 190, 56))
    cv.frame(5, 5, 282, 54, (56, 96, 190))
    render_text(cv, "PRESS ENTER TO START", 144, 10, 2,
                gradient_fill((255, 252, 200), (255, 196, 64)),
                outline=(22, 22, 60), outline_px=1, align="center")
    render_text(cv, "ARROWS STEER   UP GAS   DOWN BRAKE", 144, 30, 1, (244, 246, 255), align="center")
    render_text(cv, "SPACE ITEM   Q E DRIFT   ENTER START", 144, 42, 1, (170, 214, 255), align="center")
    return cv


def make_banner(name, text, w, h, scale, top, mid, bottom, outline=(52, 18, 44), deco=True, shadow=True):
    cv = Canvas(w, h)
    ty = (h - 7 * scale) // 2
    render_text(cv, text, w // 2, ty, scale, gradient_fill(top, bottom, mid=mid),
                outline=outline, outline_px=max(2, scale // 3),
                shadow=(10, 8, 24) if shadow else None, shadow_off=max(2, scale // 2),
                align="center", bold=True)
    if deco:
        # checkered flags at both sides (only when there is room beside the text)
        for side in (4, w - 24):
            for i in range(4):
                for j in range(3):
                    c = (250, 250, 250) if (i + j) & 1 else (20, 20, 30)
                    cv.rect(side + i * 5, h // 2 - 8 + j * 5, side + 4 + i * 5, h // 2 - 4 + j * 5, c)
    return cv


def make_panel(w, h, border=(238, 190, 56), inner=(56, 96, 190)):
    cv = Canvas(w, h)
    for y in range(h):
        for x in range(w):
            if (x < 8 and y < 8) or (x > w - 9 and y < 8) or (x < 8 and y > h - 9) or (x > w - 9 and y > h - 9):
                continue
            c = (10, 18, 46)
            if x in (2, w - 3) or y in (2, h - 3):
                c = border
            elif x in (3, w - 4) or y in (3, h - 4):
                c = inner
            cv.set(x, y, c)
    return cv


# ---------------------------------------------------------------------------
# Sound effects (16 kHz mono 16-bit PCM, matching the existing assets)
# ---------------------------------------------------------------------------
RATE = 16000


def write_wav(name, samples):
    path = os.path.join(ASSETS, name + ".wav")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", max(-32767, min(32767, int(s * 32767)))) for s in samples))


def square(freq, dur, vol=0.35, duty=0.5, decay=True):
    out = []
    n = int(RATE * dur)
    phase = 0.0
    for i in range(n):
        t = i / float(n)
        env = (1.0 - t) if decay else 1.0
        if decay:
            env = env * env
        v = vol * env if (phase % 1.0) < duty else -vol * env
        phase += freq / RATE
        out.append(v * 0.6)
    return out


def sweep(f0, f1, dur, vol=0.32, wave_fn="square"):
    out = []
    n = int(RATE * dur)
    phase = 0.0
    for i in range(n):
        t = i / float(n)
        f = f0 + (f1 - f0) * t
        env = (1.0 - t) ** 1.2
        if wave_fn == "square":
            v = vol if (phase % 1.0) < 0.5 else -vol
        else:
            v = (phase % 1.0) * 4 * vol - 2 * vol
        phase += f / RATE
        out.append(v * env * 0.6)
    return out


def silence(dur):
    return [0.0] * int(RATE * dur)


def make_sounds():
    write_wav("sfx_coin", square(988, 0.06, 0.34) + square(1319, 0.16, 0.34))
    write_wav("sfx_boost", sweep(180, 1400, 0.32, 0.3, "saw"))
    write_wav("sfx_hit", sweep(520, 70, 0.38, 0.36) + square(90, 0.12, 0.3))
    write_wav("sfx_item", square(523, 0.05, 0.3) + square(659, 0.05, 0.3) +
              square(784, 0.05, 0.3) + square(1047, 0.12, 0.32))
    write_wav("sfx_beep", square(440, 0.18, 0.34))
    write_wav("sfx_go", square(880, 0.42, 0.4))
    write_wav("sfx_lap", square(784, 0.07, 0.32) + square(1175, 0.2, 0.34))
    write_wav("sfx_finish", square(523, 0.13, 0.34) + square(659, 0.13, 0.34) +
              square(784, 0.13, 0.34) + square(1047, 0.16, 0.36) +
              square(1319, 0.34, 0.38))



# ---------------------------------------------------------------------------
# SNES-specific assets (tile-friendly Mode 7 map, 256x224 sky, 16/32px OBJ)
# ---------------------------------------------------------------------------
SNES_DIR = os.path.join(ASSETS, "snes")

SNES_SPR_PALETTE = [
    (20, 20, 30), (72, 72, 90), (176, 180, 200), (248, 248, 252),
    (140, 24, 32), (232, 56, 48), (248, 136, 36), (252, 216, 64),
    (255, 240, 188), (24, 104, 44), (80, 192, 72), (168, 236, 136),
    (24, 52, 132), (52, 120, 232), (248, 152, 196), (104, 64, 30),
]

SNES_TILE_COLORS = {
    # Vivid Super Mario Kart turf with very low-contrast fine grain (no harsh
    # large checkerboard squares that alias badly in Mode 7 perspective).
    'a': (44, 184, 56), 'b': (38, 170, 50), 'c': (64, 198, 66),
    # Flower accents
    'y': (252, 224, 68), 'w': (250, 250, 250), 'p': (248, 120, 170),
    # Classic SMK grey asphalt with subtle aggregate flecks
    'r': (104, 108, 120), 'o': (88, 92, 106), 'm': (72, 76, 90),
    'l': (128, 132, 146), 'h': (152, 156, 168),
    # Rainbow roadside blocks, white edge lines and red highlights
    'R': (228, 48, 48), 'W': (248, 248, 244), 'd': (172, 28, 36),
    # Warm sandy run-off with fine diagonal rake marks
    's': (216, 188, 132), 't': (200, 174, 120), 'u': (232, 208, 156),
    # Infield pond
    'B': (36, 120, 228), 'C': (72, 164, 248), 'I': (168, 224, 255),
    # Trees, mushrooms and bushes
    'T': (18, 96, 40), 'D': (24, 124, 48), 'G': (44, 164, 56),
    'L': (108, 212, 88), 'k': (96, 60, 32), 'q': (166, 124, 72),
    'M': (224, 48, 48), 'n': (250, 246, 238), 'e': (244, 230, 200),
    # Boost pads and start/finish checker
    'P': (36, 96, 224), 'Y': (255, 224, 72), 'X': (248, 252, 255),
    'O': (240, 164, 36), 'K': (20, 20, 28),
}


def make_snes_track(wps):
    """Render a full-resolution 1024x1024 (128x128 tile) SNES Mode 7 circuit.

    Follows Super Mario Kart's Mario Circuit visual language: smooth grey
    asphalt with fine aggregate grain, crisp white edge lines, broad sandy
    run-off with diagonal rake marks, a narrow rainbow roadside strip, solid
    vivid turf with subtle 1px speckles (no large high-contrast checkers that
    shimmer in perspective), and chunky 32x32 roadside trees.
    """
    palette = dict(SNES_TILE_COLORS)

    W = H = 1024
    G = 128  # 128x128 tiles of 8x8 pixels
    ROAD_H2 = ROAD_HALF * 2.0  # 52 px half-width -> 104 px wide road
    EDGE_W2 = 1.25             # crisp 1px white edge line inside the road
    SAND_W2 = 18.0             # wide sandy run-off (original SMK look)
    BORDER_W2 = 3.0            # thin multicoloured boundary band
    wps2 = [(x * 2.0, y * 2.0) for (x, y) in wps]
    # Precompute segment bounds for fast tile-level distance queries
    segs = []
    n_wp = len(wps2)
    for idx in range(n_wp):
        ax, ay = wps2[idx]
        bx, by = wps2[(idx + 1) % n_wp]
        segs.append((ax, ay, bx, by, min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)))
    cum_len = [0.0]
    for idx in range(n_wp):
        ax, ay, bx, by = segs[idx][:4]
        cum_len.append(cum_len[-1] + math.hypot(bx - ax, by - ay))

    def near_track_fast(px, py):
        best_d2 = 1e18
        best_along = 0.0
        for idx in range(n_wp):
            ax, ay, bx, by, x0, x1, y0, y1 = segs[idx]
            # Fast bounding-box reject against current best distance
            if best_d2 < 1e17:
                dx_b = 0.0 if x0 <= px <= x1 else (x0 - px if px < x0 else px - x1)
                dy_b = 0.0 if y0 <= py <= y1 else (y0 - py if py < y0 else py - y1)
                if dx_b * dx_b + dy_b * dy_b >= best_d2:
                    continue
            sx = bx - ax
            sy = by - ay
            l2 = sx * sx + sy * sy
            t = ((px - ax) * sx + (py - ay) * sy) / l2 if l2 else 0.0
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
            qx = ax + sx * t
            qy = ay + sy * t
            d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 < best_d2:
                best_d2 = d2
                best_along = cum_len[idx] + (cum_len[idx + 1] - cum_len[idx]) * t
        return math.sqrt(best_d2), best_along

    # Classic SMK palette: vivid turf, cool grey asphalt, warm sand.
    C_GRASS = palette['a']
    C_GRASS_DK = palette['b']
    C_GRASS_LT = palette['c']
    C_ROAD = palette['r']
    C_ROAD_DK = palette['o']
    C_ROAD_EDGE = palette['m']
    C_ROAD_LT = palette['l']
    C_ROAD_HI = palette['h']
    C_CURB_R = palette['R']
    C_CURB_W = palette['W']
    C_SAND = palette['s']
    C_SAND2 = palette['t']
    C_SAND_LT = palette['u']
    C_WATER = palette['B']
    C_WATER2 = palette['C']
    C_CYAN = palette['I']
    C_WHITE = palette['W']
    C_BLACK = palette['K']
    C_BLUE = palette['P']
    C_YELLOW = palette['Y']
    C_ORANGE = palette['O']

    def texture_variant(tx, ty, salt=0):
        h = ((tx * 73856093) ^ (ty * 19349663) ^ (salt * 83492791)) & 0xffffffff
        return (h >> 7) & 3

    def make_grain_tiles(base, dark, light, salt, dark_bias=2, light_mod=47):
        """Four seamless 8x8 grain variants; low contrast so Mode 7 stays calm."""
        out = []
        for v in range(4):
            t = []
            for y in range(8):
                row = []
                for x in range(8):
                    h = (x * 73 + y * 151 + x * y * 29 + v * 197 + salt * 89) & 0xff
                    if (h & 15) < dark_bias:
                        row.append(dark)
                    elif (h % light_mod) == 5:
                        row.append(light)
                    else:
                        row.append(base)
                t.append(row)
            out.append(t)
        return out

    grass_tiles = make_grain_tiles(C_GRASS, C_GRASS_DK, C_GRASS_LT, 1, dark_bias=2)
    road_tiles = make_grain_tiles(C_ROAD, C_ROAD_DK, C_ROAD_LT, 2, dark_bias=2, light_mod=59)
    water_tiles = make_grain_tiles(C_WATER, C_WATER2, C_CYAN, 3, dark_bias=2, light_mod=43)

    # Sandy shoulder grain: low-contrast fine sand speckle (no coarse hatch)
    sand_tiles = make_grain_tiles(C_SAND, C_SAND2, C_SAND_LT, 4, dark_bias=4, light_mod=31)

    def make_boost_pad_tiles(direction):
        """Tiled SMK-style boost pad: 1px frame + wide mirrored gold chevrons.

        All interior cells reuse the same two seamless diagonal tiles, so each
        64x80 pad costs only a handful of unique Mode 7 tiles instead of 80
        one-off tiles.  That frees tile budget for scenery and boundary detail.
        """
        rows = []
        for ly in range(10):
            row = []
            for lx in range(8):
                t = [[C_BLUE] * 8 for _ in range(8)]
                # Wide mirrored chevrons spanning the whole 64px pad.  Left
                # cells rise toward the centre, right cells mirror them; all
                # interior cells reuse the same two seamless diagonal tiles.
                for y in range(8):
                    yy = y if direction == 0 else (7 - y)
                    for x in range(8):
                        mx = x if lx < 4 else (7 - x)
                        band = (mx + yy) & 7
                        if band == 0:
                            t[y][x] = C_CURB_W   # bright leading edge
                        elif band == 1:
                            t[y][x] = C_YELLOW
                        elif band == 2:
                            t[y][x] = C_ORANGE   # warm shadow edge
                # Fillet the four corners
                for y in range(8):
                    for x in range(8):
                        gx = lx * 8 + x
                        gy = ly * 8 + y
                        if gx < 2 or gx >= 62 or gy < 2 or gy >= 78:
                            t[y][x] = C_WHITE
                        elif gx < 4 or gx >= 60 or gy < 4 or gy >= 76:
                            t[y][x] = C_YELLOW
                        elif gx < 5 or gx >= 59 or gy < 5 or gy >= 75:
                            t[y][x] = C_ORANGE
                row.append(t)
            rows.append(row)
        return rows

    boost_pad_up = make_boost_pad_tiles(0)
    boost_pad_dn = make_boost_pad_tiles(1)

    # Crisp 8x8 checker tiles for the start/finish line
    chk_a = [[C_BLACK if ((x // 4 + y // 4) & 1) == 0 else C_WHITE for x in range(8)] for y in range(8)]
    chk_b = [[C_WHITE if ((x // 4 + y // 4) & 1) == 0 else C_BLACK for x in range(8)] for y in range(8)]

    # Small flower accent on a matching grain tile (only 1 unique tile)
    flower_8 = [[grass_tiles[0][y][x] for x in range(8)] for y in range(8)]
    for (fx, fy), col in {
        (2, 1): C_WHITE, (1, 2): C_WHITE, (2, 2): C_YELLOW, (3, 2): C_WHITE, (2, 3): C_WHITE,
        (6, 5): palette['p'], (5, 6): palette['p'], (6, 6): C_WHITE,
    }.items():
        flower_8[fy][fx] = col

    def split_canvas(cv, size):
        out = []
        for by in range(0, size, 8):
            for bx in range(0, size, 8):
                out.append([[cv.get(bx + x, by + y) for x in range(8)] for y in range(8)])
        return out

    def make_tree_16():
        c = Canvas(16, 16, C_GRASS)
        c.ellipse(9, 14, 4, 2, palette['T'])
        c.rect(6, 10, 9, 13, palette['k'])
        c.rect(7, 10, 7, 12, palette['q'])
        c.ellipse(8, 6, 7, 5, palette['T'])
        c.ellipse(8, 6, 6, 4, palette['D'])
        c.ellipse(8, 5, 5, 3, palette['G'])
        c.ellipse(6, 4, 2, 2, palette['L'])
        c.set(10, 6, palette['L'])
        return split_canvas(c, 16)

    def make_tree_32():
        c = Canvas(32, 32, C_GRASS)
        # Soft ground shadow
        c.ellipse(18, 28, 11, 4, palette['T'])
        c.ellipse(18, 28, 8, 2, C_GRASS_DK)
        # Trunk with sunlit edge
        c.rect(14, 19, 17, 28, palette['k'])
        c.rect(15, 20, 15, 27, palette['q'])
        c.rect(17, 21, 17, 28, palette['T'])
        # Rounded multi-lobe canopy with dark outline
        c.ellipse(16, 13, 14, 12, palette['T'])
        c.ellipse(9, 15, 8, 8, palette['D'])
        c.ellipse(23, 15, 8, 8, palette['D'])
        c.ellipse(16, 9, 10, 9, palette['D'])
        # Mid green foliage volume
        c.ellipse(16, 13, 11, 9, palette['G'])
        c.ellipse(9, 11, 6, 5, palette['G'])
        c.ellipse(22, 11, 5, 4, palette['G'])
        # Sunlit upper-left clumps
        c.ellipse(11, 9, 5, 4, palette['L'])
        c.ellipse(19, 10, 3, 2, palette['L'])
        c.ellipse(16, 6, 3, 2, palette['L'])
        # Leafy dark notches & glints for pixel-art texture
        for (x, y) in ((14, 12), (19, 16), (7, 16), (23, 13), (12, 18), (17, 8)):
            c.set(x, y, palette['D'])
        for (x, y) in ((8, 10), (13, 7), (20, 9), (25, 13), (10, 15)):
            c.set(x, y, palette['L'])
        return split_canvas(c, 32)

    def make_shroom_16():
        c = Canvas(16, 16, C_GRASS)
        c.ellipse(8, 14, 5, 2, palette['T'])
        c.rect(5, 9, 10, 13, palette['K'])
        c.rect(6, 9, 9, 12, palette['e'])
        c.rect(7, 12, 9, 13, palette['q'])
        c.ellipse(8, 6, 7, 5, palette['K'])
        c.ellipse(8, 6, 6, 4, palette['d'])
        c.ellipse(8, 5, 6, 4, palette['M'])
        for (sx, sy) in ((5, 4), (10, 4), (8, 6), (12, 6)):
            c.rect(sx, sy, sx + 1, sy + 1, palette['n'])
        c.rect(4, 9, 4, 9, palette['n'])
        return split_canvas(c, 16)

    def make_bush_16():
        c = Canvas(16, 16, C_GRASS)
        c.ellipse(8, 12, 7, 3, palette['T'])
        c.ellipse(8, 9, 7, 5, palette['D'])
        c.ellipse(5, 8, 4, 4, palette['G'])
        c.ellipse(10, 7, 4, 4, palette['G'])
        c.ellipse(4, 7, 2, 2, palette['L'])
        c.ellipse(9, 5, 2, 2, palette['L'])
        c.set(12, 9, palette['T'])
        return split_canvas(c, 16)

    tree_16 = make_tree_16()
    tree_32 = make_tree_32()
    shroom_16 = make_shroom_16()
    bush_16 = make_bush_16()

    # Precompute pond ellipse parameters (exact 2x scale of desktop pond)
    PCX, PCY, PRX, PRY = 504.0, 504.0, 124.0, 88.0

    def grass_pixel(px, py):
        ix = int(px); iy = int(py)
        tx = ix >> 3; ty = iy >> 3
        t = grass_tiles[texture_variant(tx, ty, 1)]
        return t[iy & 7][ix & 7]

    def road_pixel(px, py):
        ix = int(px); iy = int(py)
        tx = ix >> 3; ty = iy >> 3
        t = road_tiles[texture_variant(tx, ty, 2)]
        return t[iy & 7][ix & 7]

    def sand_pixel(px, py):
        ix = int(px); iy = int(py)
        tx = ix >> 3; ty = iy >> 3
        t = sand_tiles[texture_variant(tx, ty, 4) & 3]
        return t[iy & 7][ix & 7]

    def water_pixel(px, py):
        ix = int(px); iy = int(py)
        tx = ix >> 3; ty = iy >> 3
        t = water_tiles[texture_variant(tx, ty, 3)]
        return t[iy & 7][ix & 7]

    BORDER_COLS = (C_CURB_R, C_CURB_W)

    def pixel_color(px, py):
        d, along = near_track_fast(px, py)
        if d <= ROAD_H2 - EDGE_W2:
            return C_ROAD
        if d <= ROAD_H2:
            return C_WHITE          # crisp SMK road edge line
        if d <= ROAD_H2 + SAND_W2:
            return C_SAND
        if d <= ROAD_H2 + SAND_W2 + BORDER_W2:
            # Crisp alternating red/white curb matching desktop SMK style
            return BORDER_COLS[int(along / 12.0) & 1]
        q = ((px - PCX) / PRX) ** 2 + ((py - PCY) / PRY) ** 2
        if q <= 0.74:
            return C_WATER
        elif q <= 0.90:
            return C_WATER2 if ((int(px) + int(py)) & 1) == 0 else C_WATER
        elif q <= 1.00:
            return C_CYAN
        elif q <= 1.10:
            return C_SAND
        return C_GRASS

    def tile_key(t):
        return tuple(c for row in t for c in row)

    raw_tiles = {}
    tile_grid = [[None] * G for _ in range(G)]
    freq = {}
    road_cells = 0

    for ty in range(G):
        cy = ty * 8 + 4.0
        for tx in range(G):
            cx = tx * 8 + 4.0
            d, _ = near_track_fast(cx, cy)
            var = texture_variant(tx, ty, 0)
            # Crisp checkered start/finish line on the bottom straight
            if (tx == 39 or tx == 40) and cy > 700 and d <= ROAD_H2 - 2.0:
                t = chk_a if ((tx + ty) & 1) == 0 else chk_b
                road_cells += 1
            elif 100 <= tx <= 107 and 57 <= ty <= 66:
                t = boost_pad_up[ty - 57][tx - 100]
                road_cells += 1
            elif 16 <= tx <= 23 and 63 <= ty <= 72:
                t = boost_pad_dn[ty - 63][tx - 16]
                road_cells += 1
            else:
                q_c = ((cx - PCX) / PRX) ** 2 + ((cy - PCY) / PRY) ** 2
                if d <= ROAD_H2 - 11.0:
                    t = road_tiles[texture_variant(tx, ty, 2)]
                    road_cells += 1
                elif d > ROAD_H2 + SAND_W2 + BORDER_W2 + 9.0 and q_c > 1.28:
                    # Vivid grain turf; no giant checkerboard blocks
                    t = grass_tiles[texture_variant(tx, ty, 1)]
                elif d > ROAD_H2 + SAND_W2 + BORDER_W2 + 9.0 and q_c < 0.58:
                    t = water_tiles[texture_variant(tx, ty, 3)]
                else:
                    # Full 1x1 crisp pixel boundary tile
                    t = [[pixel_color(tx * 8 + x + 0.5, ty * 8 + y + 0.5) for x in range(8)]
                         for y in range(8)]
                    if d <= ROAD_H2:
                        road_cells += 1
            k = tile_key(t)
            tile_grid[ty][tx] = k
            raw_tiles[k] = t
            freq[k] = freq.get(k, 0) + 1

    # Paint crisp starting-grid brackets behind the finish line (matching reset_race!)
    def set_tile_block(tx, ty, t):
        old_k = tile_grid[ty][tx]
        freq[old_k] -= 1
        if freq[old_k] <= 0:
            del freq[old_k]
        k = tile_key(t)
        tile_grid[ty][tx] = k
        raw_tiles[k] = t
        freq[k] = freq.get(k, 0) + 1

    # Grid tile: thin white bracket marking front of each starting slot
    grid_tile = [[road_tiles[0][y][x] for x in range(8)] for y in range(8)]
    for y in range(8):
        grid_tile[y][6] = C_WHITE
        grid_tile[y][7] = C_WHITE
    for x in range(8):
        grid_tile[0][x] = C_WHITE
        grid_tile[7][x] = C_WHITE
    for (gx, gy) in ((37, 104), (37, 109), (32, 104), (32, 109)):
        set_tile_block(gx, gy, grid_tile)

    # Landmarks are protected from the 256-tile budget clusterer.
    protected_landmarks = [
        chk_a, chk_b, grid_tile, flower_8,
    ]
    protected_landmarks.extend(grass_tiles)
    protected_landmarks.extend(road_tiles)
    protected_landmarks.extend(water_tiles)
    for _row in boost_pad_up:
        protected_landmarks.extend(_row)
    for _row in boost_pad_dn:
        protected_landmarks.extend(_row)
    protected_landmarks.extend(tree_16)
    protected_landmarks.extend(tree_32)
    protected_landmarks.extend(shroom_16)
    protected_landmarks.extend(bush_16)

    def spot_clear(cx, cy, radius):
        lim = ROAD_H2 + SAND_W2 + BORDER_W2 + 3.0
        if near_track_fast(cx, cy)[0] <= lim + radius:
            return False
        for (ox, oy) in ((radius, 0), (-radius, 0), (0, radius), (0, -radius)):
            if near_track_fast(cx + ox, cy + oy)[0] <= lim:
                return False
        q_c = ((cx - PCX) / (PRX + radius + 3.0)) ** 2 + ((cy - PCY) / (PRY + radius + 3.0)) ** 2
        return q_c > 1.0

    def place_landmark(tx, ty, parts, size_tiles):
        if tx < 1 or ty < 1 or tx + size_tiles >= G - 1 or ty + size_tiles >= G - 1:
            return False
        cx = tx * 8 + size_tiles * 4.0
        cy = ty * 8 + size_tiles * 4.0
        if not spot_clear(cx, cy, size_tiles * 4.0):
            return False
        for oy in range(size_tiles):
            for ox in range(size_tiles):
                set_tile_block(tx + ox, ty + oy, parts[oy * size_tiles + ox])
        return True

    # Chunky 32x32 trees along the main straight and infield (original SMK scale)
    big_tree_sites = [
        (38, 117), (56, 117), (72, 117), (88, 117),   # below the start straight
        (35, 88), (36, 40), (82, 40), (84, 73),
        (72, 88), (88, 42), (118, 38), (118, 84),
        (8, 108), (8, 16), (50, 8),
    ]
    big_tree_count = 0
    for (tx, ty) in big_tree_sites:
        if place_landmark(tx, ty, tree_32, 4):
            big_tree_count += 1

    small_16_sites = [
        (6, 6), (18, 8), (32, 6), (52, 6), (92, 6), (110, 10),
        (118, 28), (120, 52), (118, 82), (110, 108), (18, 114),
        (4, 68), (6, 38), (62, 16), (100, 38), (102, 88),
        (22, 60), (26, 110), (46, 112), (96, 98),
    ]
    small_tree_count = 0
    for (tx, ty) in small_16_sites:
        if place_landmark(tx, ty, tree_16, 2):
            small_tree_count += 1

    shroom_16_placed = 0
    for (tx, ty) in [(48, 30), (92, 58), (32, 74), (72, 100), (14, 102), (104, 22),
                     (42, 100), (80, 100)]:
        if place_landmark(tx, ty, shroom_16, 2):
            shroom_16_placed += 1
    bush_16_placed = 0
    for (tx, ty) in [(26, 20), (62, 16), (100, 38), (102, 88), (22, 60),
                     (46, 88), (84, 30), (52, 108), (98, 108)]:
        if place_landmark(tx, ty, bush_16, 2):
            bush_16_placed += 1

    flower_count = 0
    for (tx, ty) in [(28, 32), (84, 52), (44, 72), (68, 76), (30, 96), (96, 96),
                     (41, 100), (48, 104), (74, 104), (94, 112), (58, 112)]:
        if 0 <= tx < G and 0 <= ty < G:
            cx, cy = tx * 8 + 4.0, ty * 8 + 4.0
            if spot_clear(cx, cy, 4.0):
                set_tile_block(tx, ty, flower_8)
                flower_count += 1

    # Cluster any excess unique boundary tiles down to 252 (full 16 KiB budget)
    protected_set = set()
    for t in protected_landmarks:
        k = tile_key(t)
        if k in freq:
            protected_set.add(k)
    print('SNES track landmarks: big trees=%d small trees=%d shrooms=%d bushes=%d flowers=%d' %
          (big_tree_count, small_tree_count, shroom_16_placed, bush_16_placed, flower_count))
    print('SNES track tiles before cap: unique=%d protected=%d' % (len(freq), len(protected_set)))

    MAX_TILES = 252
    if len(freq) > MAX_TILES:
        def tile_sig(k):
            """Per-2x2-cell colour mean + spread.  Keeping the spread preserves
            thin 1px details (white edge line, rainbow strip, grid brackets)
            that a plain downsampled average would erase."""
            sig = []
            for by in range(0, 8, 2):
                for bx in range(0, 8, 2):
                    r0 = g0 = b0 = 0
                    rs = []; gs = []; bs = []
                    for dy in (0, 1):
                        base = (by + dy) * 8 + bx
                        for dx in (0, 1):
                            c = k[base + dx]
                            r0 += c[0]; g0 += c[1]; b0 += c[2]
                            rs.append(c[0]); gs.append(c[1]); bs.append(c[2])
                    spread = ((max(rs) - min(rs)) + (max(gs) - min(gs)) +
                              (max(bs) - min(bs))) >> 2
                    sig.append((r0 >> 2) + spread)
                    sig.append((g0 >> 2) + spread)
                    sig.append((b0 >> 2) + spread)
            return tuple(sig)

        sigs = {k: tile_sig(k) for k in freq}
        flats = {k: tuple(ch for p in k for ch in p) for k in freq}

        def sig_dist(a, b):
            return sum((x - y) * (x - y) for x, y in zip(a, b))

        kept = list(protected_set)
        kept_sigs = [sigs[k] for k in kept]
        candidates = [k for k in freq if k not in protected_set]
        # Farthest-first k-centre selection: unbiased, naturally covers every
        # edge orientation / straight-run / colour combination.
        nearest = []
        for k in candidates:
            sk = sigs[k]
            md = 10 ** 12
            for ks in kept_sigs:
                d = sig_dist(sk, ks)
                if d < md:
                    md = d
            nearest.append(md)

        while len(kept) < MAX_TILES and candidates:
            best_i = 0
            best_score = -1
            for i in range(len(candidates)):
                score = nearest[i] * (1.0 + min(freq[candidates[i]] - 1, 3) * 0.35)
                if score > best_score:
                    best_score = score
                    best_i = i
            k = candidates.pop(best_i)
            nearest.pop(best_i)
            kept.append(k)
            sk = sigs[k]
            kept_sigs.append(sk)
            for i in range(len(candidates)):
                d = sig_dist(sigs[candidates[i]], sk)
                if d < nearest[i]:
                    nearest[i] = d

        kept_set = set(kept)
        # Never remap regular curb/road boundary tiles onto landmark sprites
        # (trees, shrooms, bushes, boost pads, flowers, checker) or pond water.
        reserved_colors = (C_BLUE, C_YELLOW, C_CYAN, C_WATER, C_WATER2)
        landmark_keys = set()
        for _t in (chk_a, chk_b, grid_tile, flower_8):
            landmark_keys.add(tile_key(_t))
        for _grp in (tree_16, tree_32, shroom_16, bush_16):
            for _t in _grp:
                landmark_keys.add(tile_key(_t))
        for _row in boost_pad_up:
            for _t in _row:
                landmark_keys.add(tile_key(_t))
        for _row in boost_pad_dn:
            for _t in _row:
                landmark_keys.add(tile_key(_t))
        remap_indices = [
            i for i, k in enumerate(kept)
            if k not in landmark_keys and not any(c in reserved_colors for c in k)
        ]
        if not remap_indices:
            remap_indices = list(range(len(kept)))
        remap = {}
        for k in freq:
            if k in kept_set:
                remap[k] = k
                continue
            sk = sigs[k]
            # Shortlist the closest signatures, then pick the exact per-pixel
            # best match so 1px lines and tiny coloured blocks stay intact.
            shortlist = []
            for i in remap_indices:
                d = sig_dist(sk, kept_sigs[i])
                if len(shortlist) < 6:
                    shortlist.append((d, i))
                    shortlist.sort(key=lambda p: p[0])
                elif d < shortlist[-1][0]:
                    shortlist[-1] = (d, i)
                    shortlist.sort(key=lambda p: p[0])
            fk = flats[k]
            best_k = None
            best_err = 10 ** 12
            for _sd, i in shortlist:
                err = 0
                for a, b in zip(fk, flats[kept[i]]):
                    e = a - b
                    err += e * e
                if err < best_err:
                    best_err = err
                    best_k = kept[i]
            remap[k] = best_k
        for ty in range(G):
            for tx in range(G):
                tile_grid[ty][tx] = remap[tile_grid[ty][tx]]

    cv = Canvas(W, H, C_GRASS)
    used = set()
    for ty in range(G):
        for tx in range(G):
            k = tile_grid[ty][tx]
            used.add(k)
            cv.blit_tile(raw_tiles[k], tx * 8, ty * 8)
    print('SNES track 1024x1024: %d road cells, %d unique tiles (real SMK Mode 7)' % (road_cells, len(used)))
    return cv

def _blit_tile(self, tile, x0, y0):
    for y in range(8):
        for x in range(8):
            self.set(x0 + x, y0 + y, tile[y][x])


Canvas.blit_tile = _blit_tile


def make_snes_sky():
    W, H = 256, 224
    # Keep palette strictly <= 14 opaque colours + 1 reserved transparent key
    # so neither the sky blue band nor the green hills merge into index 0.
    # Matches the desktop sky's smooth blue gradient, clean fluffy clouds,
    # layered mountains and rolling green hills without harsh yellow bands.
    cols = {
        '1': (52, 128, 236), '2': (78, 152, 242), '3': (108, 178, 248),
        '4': (144, 206, 254), '5': (176, 224, 255), 'w': (248, 250, 255),
        'c': (198, 224, 250), 's': (255, 238, 144), 'S': (255, 252, 226),
        'm': (92, 132, 206), 'n': (124, 166, 226), 'h': (52, 166, 66),
        'H': (32, 126, 48), 't': (20, 96, 40),
    }
    cv = Canvas(W, H, cols['h'])
    for y in range(H):
        for x in range(W):
            c = cols['h']
            if y < 84:
                if y < 25:
                    c = cols['1']
                else:
                    t = (y - 25) / 58.0
                    if t < 0.24: c = cols['1']
                    elif t < 0.46: c = cols['2']
                    elif t < 0.66: c = cols['3']
                    elif t < 0.84: c = cols['4']
                    else: c = cols['5']
            cv.set(x, y, c)
    # SMK-style dark HUD strip + soft sky divider
    cv.rect(0, 0, W - 1, 23, (8, 8, 8))
    cv.rect(0, 24, W - 1, 24, cols['2'])
    # Clean fluffy clouds without vertical rounding spikes
    def cloud(cx, cy, rx, ry):
        for ox in (0, -W, W):
            x = cx + ox
            cv.ellipse(x, cy + 1, rx, ry, cols['c'])
            cv.ellipse(x - rx // 2, cy + 1, max(2, rx // 2), max(2, ry - 1), cols['w'])
            cv.ellipse(x + 1, cy - 1, max(2, rx * 2 // 3), ry, cols['w'])
            cv.ellipse(x + rx // 2, cy + 1, max(2, rx // 2), max(2, ry - 1), cols['w'])
            cv.ellipse(x - 1, cy - 2, max(2, rx // 2), max(1, ry - 2), cols['w'])
    cloud(48, 39, 17, 5)
    cloud(134, 33, 13, 4)
    cloud(190, 44, 14, 4)
    # Sun with soft pale halo
    cv.ellipse(226, 36, 12, 12, cols['5'])
    cv.ellipse(226, 36, 9, 9, cols['s'])
    cv.ellipse(226, 36, 6, 6, cols['S'])
    # Seamless distant blue mountains & foreground green hills
    for x in range(W):
        a = x / 256.0 * math.pi * 2.0
        h1 = 12 + 8 * math.sin(a * 2 + 0.4) + 4 * math.sin(a * 4 + 1.1)
        top1 = int(66 - h1)
        for y in range(top1, 84):
            cv.set(x, y, cols['m'] if y < top1 + 3 else cols['n'])
        h2 = 7 + 5 * math.sin(a * 3 + 2.2) + 2 * math.sin(a * 6 + 0.3)
        top2 = int(76 - h2)
        for y in range(top2, 84):
            cv.set(x, y, cols['H'] if y < top2 + 2 else cols['h'])
    # Rounded tree/bush silhouettes along the horizon (seamless)
    for tx, rx, ry in ((14, 9, 6), (34, 7, 4), (72, 10, 6), (108, 8, 5),
                       (146, 10, 6), (186, 8, 5), (218, 8, 5), (246, 9, 5)):
        for ox in (0, -W, W):
            cv.ellipse(tx + ox, 82, rx, ry, cols['t'])
            cv.ellipse(tx + ox, 83, max(1, rx - 2), max(1, ry - 2), cols['H'])
    # Grass rows below horizon (not displayed under Mode 7, but keeps VRAM valid)
    for y in range(84, H):
        for x in range(W):
            cv.set(x, y, cols['h'] if ((x + y) & 1) else cols['H'])
    # Reserve palette index 0 (first pixel read from bottom-up BMP) as transparent
    # so both the top sky blue band and the green foreground hills stay opaque.
    cv.set(0, H - 1, (8, 8, 8))
    return cv


def snes_map_color(c):
    if c == MAGENTA:
        return MAGENTA
    return min(SNES_SPR_PALETTE, key=lambda p: (p[0]-c[0])**2 + (p[1]-c[1])**2 + (p[2]-c[2])**2)


def snes_downscale(src, w, h):
    dst = Canvas(w, h)
    for y in range(h):
        for x in range(w):
            sx0 = x * src.w // w
            sy0 = y * src.h // h
            sx1 = max(sx0 + 1, (x + 1) * src.w // w)
            sy1 = max(sy0 + 1, (y + 1) * src.h // h)
            counts = {}
            total = 0
            dark = 0
            rs = gs = bs = 0
            for yy in range(sy0, sy1):
                for xx in range(sx0, sx1):
                    c = src.get(xx, yy)
                    if c != MAGENTA:
                        mc = snes_map_color(c)
                        counts[mc] = counts.get(mc, 0) + 1
                        total += 1
                        if mc == (20, 20, 30):
                            dark += 1
                        rs += c[0]; gs += c[1]; bs += c[2]
            if total == 0:
                continue
            # Keep crisp outlines instead of blurring them into muddy colors
            if dark * 3 >= total:
                dst.set(x, y, (20, 20, 30))
            else:
                # Pick dominant quantized color in the block for razor-sharp pixel art
                best = max(counts.items(), key=lambda kv: kv[1])[0]
                dst.set(x, y, best)
    return dst


def make_snes_count_digit(text, scale=4):
    cv = Canvas(32, 32)
    # Fit "3"/"2"/"1" at scale 4 (20x28) centred, "GO!" at scale 2 (34x14)
    if len(text) > 1:
        scale = 2
    render_text(cv, text, 16, (32 - 7 * scale) // 2, scale,
                gradient_fill((255, 255, 255), (255, 216, 64), mid=(255, 240, 170)),
                outline=(20, 20, 30), outline_px=1, align="center", bold=True)
    return snes_downscale(cv, 32, 32)


def make_snes_shadow():
    cv = Canvas(32, 16)
    col = (20, 20, 30)
    for y in range(16):
        for x in range(32):
            dx = (x - 15.5) / 13.0
            dy = (y - 7.5) / 4.2
            if dx * dx + dy * dy <= 1.0 and ((x + y) & 1) == 0:
                cv.set(x, y, col)
    dst = Canvas(32, 32)
    dst.blit(cv, 0, 8)
    return dst


# ---------------------------------------------------------------------------
# Hand-pixelled 16x16 SNES item OBJ (crisp 1px outlines, shared 15-colour
# sprite palette, no downscale blur).
# ---------------------------------------------------------------------------
def make_snes_item_box():
    cv = Canvas(16, 16)
    D = (20, 20, 30); W = (248, 248, 252); H = (176, 180, 200)
    R = (232, 56, 48); O = (248, 136, 36); Y = (252, 216, 64)
    G = (80, 192, 72); B = (52, 120, 232); P = (248, 152, 196)
    cv.rect(0, 1, 15, 14, D)
    cv.rect(1, 0, 14, 15, D)
    # rainbow frame
    frame = [R, O, Y, G, B, P, R, O, Y, G, B, P]
    for y in range(2, 14):
        for x in range(2, 14):
            if x in (2, 13) or y in (2, 13):
                cv.set(x, y, frame[(x + y) % len(frame)])
            elif x in (3, 12) or y in (3, 12):
                cv.set(x, y, W if (x + y) & 1 else H)
            else:
                cv.set(x, y, W if ((y - 4) // 3) & 1 else (248, 248, 252))
    # bold '?' with dark outline
    q = [(5, 4), (6, 4), (7, 4), (8, 4), (9, 4), (10, 4),
         (4, 5), (10, 5), (10, 6), (9, 7), (8, 8), (8, 9),
         (8, 11), (7, 11)]
    for (x, y) in q:
        cv.rect(x - 1, y - 1, x + 1, y + 1, D)
    for (x, y) in q:
        cv.set(x, y, Y if y < 8 else O)
    cv.rect(7, 9, 8, 10, Y)
    cv.set(8, 12, W); cv.set(8, 13, W)
    return cv


def make_snes_coin():
    cv = Canvas(16, 16)
    D = (20, 20, 30); O = (248, 136, 36); Y = (252, 216, 64); C = (255, 240, 188)
    cv.ellipse(8, 8, 7, 7, D)
    cv.ellipse(8, 8, 6, 6, O)
    cv.ellipse(8, 8, 5, 5, Y)
    cv.rect(7, 4, 9, 12, O)
    cv.rect(7, 5, 8, 11, Y)
    cv.set(4, 4, C); cv.set(5, 3, C); cv.set(4, 5, C)
    return cv


def make_snes_banana():
    cv = Canvas(16, 16)
    D = (20, 20, 30); K = (104, 64, 30); Y = (252, 216, 64); C = (255, 240, 188)
    cv.poly([(2, 2), (5, 2), (5, 7), (9, 11), (13, 12), (14, 14),
             (11, 15), (6, 14), (2, 10), (1, 5)], D)
    cv.poly([(3, 3), (4, 3), (4, 7), (8, 11), (12, 12), (12, 13),
             (10, 13), (6, 12), (3, 9), (2, 5)], Y)
    cv.line(4, 5, 8, 10, C, 1)
    cv.rect(2, 2, 4, 3, K)
    cv.rect(12, 12, 14, 14, K)
    return cv


def make_snes_shell():
    cv = Canvas(16, 16)
    D = (20, 20, 30); G = (24, 104, 44); g2 = (80, 192, 72)
    g3 = (168, 236, 136); W = (248, 248, 252)
    cv.ellipse(8, 8, 7, 6, D)
    cv.ellipse(8, 8, 6, 5, G)
    cv.ellipse(8, 7, 5, 4, g2)
    cv.ellipse(6, 5, 2, 1, g3)
    cv.ellipse(10, 9, 1, 1, G); cv.ellipse(6, 9, 1, 1, G)
    cv.rect(2, 12, 13, 13, D)
    cv.rect(3, 12, 12, 12, W)
    return cv


def make_snes_shroom():
    cv = Canvas(16, 16)
    D = (20, 20, 30); R = (232, 56, 48); r2 = (140, 24, 32)
    W = (248, 248, 252); C = (255, 240, 188); K = (104, 64, 30)
    cv.rect(4, 11, 11, 14, D)
    cv.rect(5, 10, 10, 13, C)
    cv.set(6, 12, D); cv.set(9, 12, D)
    cv.ellipse(8, 7, 7, 5, D)
    cv.ellipse(8, 7, 6, 4, r2)
    cv.ellipse(8, 6, 6, 4, R)
    cv.ellipse(5, 5, 2, 1, W); cv.ellipse(11, 6, 2, 2, W)
    cv.set(8, 4, W)
    cv.rect(3, 14, 12, 14, K)
    return cv


def make_snes_star():
    cv = Canvas(16, 16)
    D = (20, 20, 30); O = (248, 136, 36); Y = (252, 216, 64)
    C = (255, 240, 188); W = (248, 248, 252)
    cx, cy = 8.0, 8.0
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        r = 7.2 if i % 2 == 0 else 3.4
        pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r))
    cv.poly([(p[0], p[1] + 0.8) for p in pts], D)
    cv.poly(pts, O)
    cv.poly([(cx + (p[0] - cx) * 0.84, cy + (p[1] - cy) * 0.84) for p in pts], Y)
    cv.poly([(cx + (p[0] - cx) * 0.55, cy + (p[1] - cy) * 0.55) for p in pts], C)
    cv.rect(6, 7, 6, 8, D); cv.rect(10, 7, 10, 8, D)
    cv.set(6, 7, W); cv.set(10, 7, W)
    return cv


def make_snes_flame():
    cv = Canvas(16, 16)
    D = (20, 20, 30); R = (140, 24, 32); O = (248, 136, 36)
    Y = (252, 216, 64); C = (255, 240, 188)
    cv.poly([(3, 1), (13, 1), (12, 8), (8, 15), (4, 8)], D)
    cv.poly([(4, 2), (12, 2), (11, 8), (8, 13), (5, 8)], R)
    cv.poly([(5, 2), (11, 2), (10, 8), (8, 12), (6, 8)], O)
    cv.poly([(6, 2), (10, 2), (9, 7), (8, 10), (7, 7)], Y)
    cv.rect(7, 2, 9, 5, C)
    return cv


def make_snes_assets():
    os.makedirs(SNES_DIR, exist_ok=True)
    wps, _ = build_waypoints()
    track = make_snes_track(wps)
    track_snes_palette_check(track)
    write_bmp(os.path.join(SNES_DIR, "track_snes.bmp"), track)
    sky = make_snes_sky()
    write_bmp(os.path.join(SNES_DIR, "sky_snes.bmp"), sky)

    def save_snes_sprite(name, cv, w, h):
        out = snes_downscale(cv, w, h)
        write_bmp(os.path.join(SNES_DIR, name + ".bmp"), out)
        return out

    def write_snes_16(name, cv):
        write_bmp(os.path.join(SNES_DIR, name + ".bmp"), cv)

    fox_cv = make_kart_fox()
    frog_cv = make_kart_frog()
    bunny_cv = make_kart_bunny()
    penguin_cv = make_kart_penguin()
    save_snes_sprite("kart_fox", fox_cv, 32, 32)
    # Full 48x48 player kart metasprite split into four 32x32 quadrants
    # (24x24 pixels anchored to the inner corner) so SNES matches desktop 1:1.
    def write_fox_quad(name, sx0, sy0, dx0, dy0):
        q = Canvas(32, 32)
        for y in range(24):
            for x in range(24):
                c = fox_cv.get(sx0 + x, sy0 + y)
                if c != MAGENTA:
                    q.set(dx0 + x, dy0 + y, snes_map_color(c))
        write_bmp(os.path.join(SNES_DIR, name + ".bmp"), q)
    write_fox_quad("kart_fox_tl", 0, 0, 8, 8)
    write_fox_quad("kart_fox_tr", 24, 0, 0, 8)
    write_fox_quad("kart_fox_bl", 0, 24, 8, 0)
    write_fox_quad("kart_fox_br", 24, 24, 0, 0)
    save_snes_sprite("kart_frog", frog_cv, 32, 32)
    save_snes_sprite("kart_bunny", bunny_cv, 32, 32)
    save_snes_sprite("kart_penguin", penguin_cv, 32, 32)
    save_snes_sprite("kart_fox_s", fox_cv, 16, 16)
    save_snes_sprite("kart_frog_s", frog_cv, 16, 16)
    save_snes_sprite("kart_bunny_s", bunny_cv, 16, 16)
    save_snes_sprite("kart_penguin_s", penguin_cv, 16, 16)
    write_snes_16("item_box", make_snes_item_box())
    write_bmp(os.path.join(SNES_DIR, "shadow.bmp"), make_snes_shadow())
    write_snes_16("flame", make_snes_flame())
    write_snes_16("coin", make_snes_coin())
    write_snes_16("banana", make_snes_banana())
    write_snes_16("shell", make_snes_shell())
    write_snes_16("shroom", make_snes_shroom())
    write_snes_16("star", make_snes_star())
    save_snes_sprite("count_3", make_snes_count_digit("3"), 32, 32)
    save_snes_sprite("count_2", make_snes_count_digit("2"), 32, 32)
    save_snes_sprite("count_1", make_snes_count_digit("1"), 32, 32)
    save_snes_sprite("count_go", make_snes_count_digit("GO!"), 32, 32)
    print("SNES assets written to", SNES_DIR)


def track_snes_palette_check(cv):
    colors = set()
    for y in range(cv.h):
        for x in range(cv.w):
            colors.add(cv.get(x, y))
    print("SNES track unique colours:", len(colors))
    if len(colors) > 96:
        raise ValueError("SNES track palette exceeds 96 colours")


# ---------------------------------------------------------------------------
# Sega Genesis dedicated 1:1 assets (256x256 floor + 512x88 wrapping sky)
# ---------------------------------------------------------------------------
GEN_DIR = os.path.join(ASSETS, "genesis")


def make_genesis_track(wps):
    """Render a crisp 1:1 256x256 Sega Genesis Mode 7 circuit using exact
    9-bit Mega Drive BGR colors (<=15 colors) with zero downscale artifacts."""
    W = H = 256
    GRASS = (0x24, 0x91, 0x24)
    GRASS_HI = (0x24, 0xB6, 0x24)
    TREE_DK = (0x00, 0x6D, 0x00)
    TREE_HI = (0x48, 0xDA, 0x48)
    ROAD = (0x6D, 0x6D, 0x6D)
    ROAD_DK = (0x48, 0x48, 0x48)
    ROAD_HI = (0x91, 0x91, 0x91)
    WHITE = (0xFF, 0xFF, 0xFF)
    RED = (0xDA, 0x24, 0x24)
    SAND = (0xDA, 0xB6, 0x6D)
    SAND_DK = (0xB6, 0x91, 0x48)
    WATER = (0x24, 0x6D, 0xDA)
    WATER_HI = (0x6D, 0xB6, 0xFF)
    YELLOW = (0xFF, 0xDA, 0x24)
    BLACK = (0x00, 0x00, 0x00)

    cv = Canvas(W, H, GRASS)
    wps2 = [(x * 0.5, y * 0.5) for (x, y) in wps]
    ROAD_H2 = ROAD_HALF * 0.5   # 13 px half-width
    KERB_W2 = 2.5
    SAND_W2 = 5.5

    segs = []
    n_wp = len(wps2)
    for idx in range(n_wp):
        ax, ay = wps2[idx]
        bx, by = wps2[(idx + 1) % n_wp]
        segs.append((ax, ay, bx, by, bx - ax, by - ay))
    cum = [0.0]
    for idx in range(n_wp):
        cum.append(cum[-1] + math.hypot(segs[idx][4], segs[idx][5]))

    dist = [[999.0] * W for _ in range(H)]
    for y in range(H):
        py = y + 0.5
        for x in range(W):
            px = x + 0.5
            best_d2 = 1e9
            best_along = 0.0
            for idx, (ax, ay, bx, by, sdx, sdy) in enumerate(segs):
                l2 = sdx * sdx + sdy * sdy
                t = ((px - ax) * sdx + (py - ay) * sdy) / l2 if l2 else 0.0
                if t < 0.0:
                    t = 0.0
                elif t > 1.0:
                    t = 1.0
                qx = ax + sdx * t
                qy = ay + sdy * t
                d2 = (px - qx) ** 2 + (py - qy) ** 2
                if d2 < best_d2:
                    best_d2 = d2
                    best_along = cum[idx] + (cum[idx + 1] - cum[idx]) * t
            d = math.sqrt(best_d2)
            dist[y][x] = d
            h = (x * 73 + y * 139 + (x * y & 31)) & 63
            if d <= ROAD_H2 - 1.1:
                if h < 7:
                    cv.set(x, y, ROAD_DK)
                elif h == 63 or h == 31:
                    cv.set(x, y, ROAD_HI)
                else:
                    cv.set(x, y, ROAD)
            elif d <= ROAD_H2:
                cv.set(x, y, WHITE)
            elif d <= ROAD_H2 + KERB_W2:
                stripe = int(best_along / 5.0) & 1
                cv.set(x, y, RED if stripe else WHITE)
            elif d <= ROAD_H2 + KERB_W2 + SAND_W2:
                rake = ((x + y) % 5 == 0)
                cv.set(x, y, SAND_DK if rake else SAND)
            else:
                # Vivid grass with subtle organic speckles (no checkerboard shimmer)
                if h in (3, 19, 41):
                    cv.set(x, y, GRASS_HI)
                elif h == 11:
                    cv.set(x, y, TREE_DK)

    # Central water pond with sandy shore and lily pads
    for y in range(H):
        for x in range(W):
            ex = (x - 125.0) / 30.0
            ey = (y - 126.0) / 21.0
            r = math.sqrt(ex * ex + ey * ey)
            if r <= 1.0:
                if ((x * 5 + y * 9) % 29 == 0) or (abs(x - 118) < 6 and abs(y - 119) < 3):
                    cv.set(x, y, WATER_HI)
                else:
                    cv.set(x, y, WATER)
            elif r <= 1.14 and dist[y][x] > ROAD_H2 + KERB_W2 + 1.0:
                cv.set(x, y, SAND)
    for (lx, ly) in ((119, 123), (131, 131), (138, 120)):
        cv.ellipse(lx, ly, 2.5, 1.5, GRASS_HI)

    # Start/finish checkerboard & starting grid brackets at x~80, y~216
    for yy in range(int(216 - ROAD_H2), int(216 + ROAD_H2) + 1):
        for xx in range(77, 83):
            if 0 <= yy < H and dist[yy][xx] <= ROAD_H2:
                cb = ((xx // 2) + (yy // 2)) & 1
                cv.set(xx, yy, WHITE if cb else BLACK)
    for (gx, gy) in ((63, 211), (63, 221), (73, 211), (73, 221)):
        cv.rect(gx, gy - 2, gx + 1, gy + 2, WHITE)
        cv.rect(gx - 2, gy - 2, gx, gy - 2, WHITE)
        cv.rect(gx - 2, gy + 2, gx, gy + 2, WHITE)

    # Boost pads with crisp chunky yellow chevrons
    for (x0, y0, x1, y1, d) in BOOST_PADS:
        px0, py0, px1, py1 = x0 // 2, y0 // 2, x1 // 2, y1 // 2
        cv.rect(px0, py0, px1, py1, WATER)
        cv.frame(px0, py0, px1, py1, WHITE)
        cx = (px0 + px1) // 2
        for j in range(3):
            base = (py1 - 2 - j * 6) if d == 0 else (py0 + 2 + j * 6)
            sgn = -1 if d == 0 else 1
            for k in range(5):
                yy = base + sgn * k
                if py0 < yy < py1:
                    cv.rect(max(px0 + 1, cx - k - 1), yy, max(px0 + 1, cx - k), yy, YELLOW)
                    cv.rect(min(px1 - 1, cx + k), yy, min(px1 - 1, cx + k + 1), yy, YELLOW)

    # Trees and red mushrooms
    def tree(tx, ty, r):
        if not (r + 2 < tx < W - r - 2 and r + 2 < ty < H - r - 2):
            return
        if dist[ty][tx] < ROAD_H2 + KERB_W2 + SAND_W2 + r + 1:
            return
        cv.ellipse(tx + 2, ty + 2, r, r * 0.72, TREE_DK)
        cv.ellipse(tx, ty, r, r, TREE_DK)
        cv.ellipse(tx, ty, r - 1, r - 1, GRASS)
        cv.ellipse(tx - 1, ty - 1, max(1, r - 2.5), max(1, r - 2.5), TREE_HI)

    def mush(mx, my):
        if dist[my][mx] < ROAD_H2 + KERB_W2 + SAND_W2 + 5:
            return
        cv.rect(mx - 1, my, mx + 1, my + 2, WHITE)
        cv.ellipse(mx, my - 1, 3.5, 2.2, RED)
        cv.set(mx - 1, my - 2, WHITE)
        cv.set(mx + 2, my - 1, WHITE)

    for (tx, ty, r) in [
        (26, 22, 6), (52, 23, 5), (115, 21, 5.5), (178, 23, 6), (224, 26, 5.5),
        (237, 66, 6), (237, 125, 5), (235, 178, 6), (219, 223, 5.5),
        (171, 235, 6), (125, 237, 5), (80, 239, 5.5), (32, 231, 5.5),
        (20, 180, 6), (19, 125, 5), (21, 75, 5.5),
        (90, 99, 5.5), (165, 93, 6), (176, 150, 5.5), (96, 176, 5), (155, 169, 5),
    ]:
        tree(tx, ty, r)
    for (mx, my) in [(102, 66), (186, 120), (70, 172), (149, 205), (30, 206), (210, 46)]:
        mush(mx, my)
    return cv


def make_genesis_sky():
    """Render a seamless 512x88 (64x11 tiles) Sega Genesis wrapping sky panorama
    in exact 9-bit BGR colors with zero diagonal stripe artifacts."""
    W, H = 512, 88
    SKY1 = (0x24, 0x6D, 0xDA)
    SKY2 = (0x48, 0x91, 0xFF)
    SKY3 = (0x6D, 0xB6, 0xFF)
    SKY4 = (0x91, 0xDA, 0xFF)
    HALO = (0xB6, 0xDA, 0xFF)
    WHITE = (0xFF, 0xFF, 0xFF)
    CSHADE = (0xDA, 0xDA, 0xFF)
    SUN_O = (0xFF, 0xDA, 0x6D)
    SUN_I = (0xFF, 0xFF, 0xB6)
    MTN_D = (0x48, 0x6D, 0xB6)
    MTN_L = (0x6D, 0x91, 0xDA)
    HILL_L = (0x24, 0x91, 0x24)
    HILL_D = (0x00, 0x6D, 0x24)
    BUSH = (0x00, 0x48, 0x00)

    cv = Canvas(W, H, SKY2)
    for y in range(H):
        if y < 22:
            c = SKY1
        elif y < 44:
            c = SKY2
        elif y < 60:
            c = SKY3
        else:
            c = SKY4
        cv.rect(0, y, W - 1, y, c)

    # Round sun with clean halo
    sx, sy = 408, 22
    for r, col in ((17, HALO), (13, SUN_O), (9, SUN_I)):
        cv.ellipse(sx, sy, r, r, col)

    # Fluffy wrapped clouds
    def cloud(cx, cy, s):
        for dx in (-W, 0, W):
            x = cx + dx
            cv.ellipse(x, cy + 2 * s, 21 * s, 5 * s, CSHADE)
            cv.ellipse(x - 11 * s, cy + 1 * s, 13 * s, 5 * s, WHITE)
            cv.ellipse(x + 2 * s, cy - 2 * s, 14 * s, 6.5 * s, WHITE)
            cv.ellipse(x + 13 * s, cy + 1 * s, 11 * s, 5 * s, WHITE)
    cloud(88, 30, 1.0)
    cloud(224, 24, 0.8)
    cloud(328, 36, 0.9)
    cloud(476, 28, 0.65)

    # Smooth tileable mountains (zero diagonal noise)
    for x in range(W):
        a = x * math.pi * 2.0 / W
        h1 = 16 + 10 * math.sin(a * 2 + 0.4) + 5 * math.sin(a * 5 + 1.1)
        top1 = int(H - 18 - max(0, h1))
        for y in range(max(0, top1), H):
            cv.set(x, y, MTN_L if y < top1 + 3 else MTN_D)

    # Smooth rolling green hills
    for x in range(W):
        a = x * math.pi * 2.0 / W
        hill = 12 + 6 * math.sin(a * 3 + 0.2) + 3 * math.sin(a * 2 + 1.7)
        top = int(H - 4 - hill)
        for y in range(max(0, top), H):
            cv.set(x, y, HILL_L if y < top + 6 else HILL_D)

    # Distant rounded bushes along the horizon seam
    for bx in (28, 86, 144, 212, 268, 324, 388, 448, 496):
        cv.ellipse(bx, H - 5, 9, 4, BUSH)
        cv.ellipse(bx - 1, H - 6, 6, 2.5, HILL_D)
    return cv


def make_genesis_assets():
    os.makedirs(GEN_DIR, exist_ok=True)
    wps, _ = build_waypoints()
    write_bmp(os.path.join(GEN_DIR, "track_gen.bmp"), make_genesis_track(wps))
    write_bmp(os.path.join(GEN_DIR, "sky_gen.bmp"), make_genesis_sky())
    print("Genesis assets written to", GEN_DIR)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    global PREVIEW
    import sys
    if len(sys.argv) > 1:
        PREVIEW = sys.argv[1]
        os.makedirs(PREVIEW, exist_ok=True)
    os.makedirs(ASSETS, exist_ok=True)

    wps, total = build_waypoints()
    print("TRACK length=%.1f px" % total)
    print("WAYPOINTS (x, y):")
    for i, p in enumerate(wps):
        print("    wpx[%d] = %d; wpy[%d] = %d;" % (i, p[0], i, p[1]))
    seglens = [math.hypot(wps[(i + 1) % NUM_WP][0] - wps[i][0], wps[(i + 1) % NUM_WP][1] - wps[i][1])
               for i in range(NUM_WP)]
    print("segment lengths min=%.1f max=%.1f" % (min(seglens), max(seglens)))

    save("kart_track_m7", make_track(wps))
    save("kart_sky", make_sky())
    save("kart_fox_back", make_kart_fox())
    save("kart_frog_back", make_kart_frog())
    save("kart_bunny_back", make_kart_bunny())
    save("kart_penguin_back", make_kart_penguin())
    save("kart_shadow", make_kart_shadow())
    save("smoke", make_smoke())
    save("flame", make_flame())
    save("coin", make_coin())
    save("item_box_m7", make_item_box())
    save("banana", make_banana())
    save("shell", make_shell())
    save("icon_shroom", make_shroom())
    save("icon_star", make_star())
    save("hud_bar", make_hud())
    save("hud_item", make_item_frame())
    save("minimap", make_minimap(wps))
    save("dot_fox", make_dot((232, 58, 48)))
    save("dot_frog", make_dot((72, 196, 96)))
    save("dot_bunny", make_dot((252, 150, 200)))
    save("dot_penguin", make_dot((252, 196, 48)))
    save("title_logo", make_logo())
    save("controls_panel", make_controls_panel())
    save("count_ready", make_banner("count_ready", "READY?", 180, 56, 4, (255, 252, 200), (255, 214, 80), (255, 156, 40), deco=False))
    save("count_3", make_banner("count_3", "3", 96, 84, 8, (255, 255, 255), (255, 226, 120), (255, 136, 36), deco=False))
    save("count_2", make_banner("count_2", "2", 96, 84, 8, (255, 255, 255), (255, 226, 120), (255, 136, 36), deco=False))
    save("count_1", make_banner("count_1", "1", 96, 84, 8, (255, 252, 200), (255, 226, 120), (255, 136, 36), deco=False))
    save("count_go", make_banner("count_go", "GO!", 184, 84, 8, (240, 255, 190), (150, 240, 96), (40, 172, 70), deco=False))
    save("finish_banner", make_banner("finish_banner", "FINISH!", 236, 58, 4, (255, 252, 200), (255, 208, 64), (246, 112, 32), deco=True))
    save("panel", make_panel(240, 154))
    make_sounds()
    make_snes_assets()
    make_genesis_assets()
    print("Assets written to", ASSETS)


if __name__ == "__main__":
    main()
