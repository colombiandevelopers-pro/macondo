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
ROAD_HALF = 23          # script must use the same value (ROAD_RADIUS)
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
    cv = Canvas(W, H, (34, 156, 54))
    # Precompute distance/along fields
    dist = [[0.0] * W for _ in range(H)]
    along = [[0.0] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            d, a = nearest_track(x + 0.5, y + 0.5, wps)
            dist[y][x] = d
            along[y][x] = a
    grass_a = (26, 142, 48)
    grass_b = (38, 168, 60)
    grass_c = (46, 178, 68)
    road_base = (199, 148, 88)
    road_alt = (188, 136, 78)
    road_mortar = (158, 108, 62)
    road_hi = (222, 176, 112)
    road_edge = (112, 74, 44)
    sand = (226, 196, 128)
    sand_dark = (190, 156, 96)
    kerb_red = (220, 48, 48)
    kerb_white = (246, 244, 236)
    for y in range(H):
        for x in range(W):
            d = dist[y][x]
            # Base grass with 16px checker and fine blades
            ck = ((x >> 4) + (y >> 4)) & 1
            c = grass_b if ck else grass_a
            hsh = (x * 73856093 ^ y * 19349663) & 0xffff
            if hsh < 1200:
                c = grass_c if ck else (32, 152, 55)
            elif hsh < 2200:
                c = (22, 130, 44)
            # small flower patches (deterministic)
            if (hsh % 997) < 26 and d > ROAD_HALF + 12:
                fx, fy = (x // 4) * 4, (y // 4) * 4
                h2 = (fx * 31 + fy * 17) & 0xff
                petal = (250, 226, 70) if h2 < 90 else ((250, 250, 250) if h2 < 150 else (248, 120, 170))
                if (x - fx, y - fy) in ((1, 1), (2, 1), (1, 2), (2, 2)):
                    c = petal
                if (x - fx, y - fy) == (1, 1) and h2 < 40:
                    c = petal
            if d <= ROAD_HALF + KERB + SHOULDER:
                if d <= ROAD_HALF:
                    # cobble road: offset brick tiles
                    tx = x & 15; ty = y & 15
                    row = (y >> 3) & 1
                    bx = (x + row * 8) & 15
                    c = road_base if (((x + row * 8) >> 3) + (y >> 3)) & 1 else road_alt
                    if tx in (0, 15) or ty in (0, 15):
                        c = road_mortar
                    elif (y & 7) == 0 or ((x + row * 8) & 7) == 0:
                        c = road_mortar
                    elif (y & 7) == 1 or ((x + row * 8) & 7) == 1:
                        if ((y & 7) == 1 and tx not in (0, 15)) or (((x + row * 8) & 7) == 1 and ty not in (0, 15)):
                            c = road_hi
                    if d > ROAD_HALF - 2:
                        c = road_edge
                    elif d > ROAD_HALF - 4:
                        c = shade(road_base, 0.82)
                elif d <= ROAD_HALF + KERB:
                    # red / white curb blocks along the track
                    block = int(along[y][x] / 9.0) & 1
                    c = kerb_red if block else kerb_white
                    if d > ROAD_HALF + KERB - 1:
                        c = shade(c, 0.70)
                    elif d < ROAD_HALF + 1:
                        c = shade(c, 1.18)
                else:
                    # sandy run-off shoulder
                    c = sand if ((x + y) & 3) else sand_dark
                    if d > ROAD_HALF + KERB + SHOULDER - 1:
                        c = (40, 102, 48)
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
                # wobbly shore
                wob = 0.08 * math.sin(math.atan2(y - cy, x - cx) * 5.0 + 1.3)
                if q <= 1.0:
                    c = (36, 110, 214)
                    h = (x * 37 + y * 71) & 0xff
                    if h < 20 and ((x + y) & 3) == 0:
                        c = (86, 164, 244)
                    elif h < 9:
                        c = (176, 226, 255)
                    elif q > 0.86:
                        c = (56, 138, 230)
                    cv.set(x, y, c)
                elif q <= 1.0 + wob + 0.10:
                    cv.set(x, y, (234, 208, 144) if ((x + y) & 1) else (206, 174, 112))
                elif q <= 1.0 + wob + 0.14:
                    cv.set(x, y, (24, 128, 46))
    pond(252, 252, 65, 46)
    pond(170, 300, 26, 18)
    # lily pads + sparkles
    for (lx, ly) in ((238, 246), (262, 262), (276, 240), (168, 298)):
        cv.ellipse(lx, ly, 5, 3, (42, 158, 62))
        cv.ellipse(lx - 1, ly - 1, 2, 1, (86, 200, 88))
        cv.rect(lx + 4, ly, lx + 5, ly, (36, 110, 214))

    # ---------------- start / finish checker --------------------------------
    for yy in range(432 - ROAD_HALF, 432 + ROAD_HALF):
        for xx in range(154, 166):
            if dist[yy][xx] <= ROAD_HALF:
                cb = ((xx // 3) + (yy // 3)) & 1
                cv.set(xx, yy, (250, 250, 250) if cb else (18, 18, 24))
    # ---------------- boost pads --------------------------------------------
    for (x0, y0, x1, y1, d) in BOOST_PADS:
        cv.rect(x0, y0, x1, y1, (30, 74, 190))
        cv.frame(x0, y0, x1, y1, (250, 250, 255))
        cv.frame(x0 + 2, y0 + 2, x1 - 2, y1 - 2, (255, 170, 32))
        # chevrons inside
        cx = (x0 + x1) // 2
        for j in range(3):
            if d == 0:
                base = y1 - 4 - j * 11
                for k in range(7):
                    cv.rect(cx - k * 2 - 1, base - k, cx - k * 2, base - k + 1, (255, 226, 74))
                    cv.rect(cx + k * 2, base - k, cx + k * 2 + 1, base - k + 1, (255, 226, 74))
            else:
                base = y0 + 4 + j * 11
                for k in range(7):
                    cv.rect(cx - k * 2 - 1, base + k, cx - k * 2, base + k + 1, (255, 226, 74))
                    cv.rect(cx + k * 2, base + k, cx + k * 2 + 1, base + k + 1, (255, 226, 74))

    # ---------------- decorations -------------------------------------------
    def tree(tx, ty, r):
        if not (r + 4 < tx < W - r - 4 and r + 4 < ty < H - r - 4):
            return
        if dist[ty][tx] < ROAD_HALF + KERB + SHOULDER + r + 2:
            return
        # shadow
        cv.ellipse(tx + 4, ty + 5, r, int(r * 0.75), (18, 96, 38))
        cv.ellipse(tx + 3, ty + 4, r - 1, int(r * 0.68), (12, 74, 30))
        # canopy
        cv.ellipse(tx, ty, r, r, (14, 92, 36))
        cv.ellipse(tx, ty - 1, r - 2, r - 2, (30, 138, 48))
        cv.ellipse(tx - 2, ty - 3, r - 4, r - 4, (58, 174, 66))
        cv.ellipse(tx - 3, ty - 4, max(1, r - 7), max(1, r - 7), (104, 208, 88))
        cv.rect(tx - 1, ty - r - 1, tx + 1, ty - r + 1, (42, 146, 56))

    def mushroom(mx, my):
        if dist[my][mx] < ROAD_HALF + KERB + SHOULDER + 10:
            return
        cv.ellipse(mx + 2, my + 5, 7, 4, (22, 112, 44))  # shadow
        cv.rect(mx - 2, my, mx + 2, my + 6, (244, 232, 206))
        cv.rect(mx - 2, my + 4, mx + 2, my + 6, (212, 196, 168))
        cv.ellipse(mx, my - 2, 8, 5, (34, 24, 32))
        cv.ellipse(mx, my - 3, 7, 4, (224, 46, 46))
        for (sx, sy) in ((-4, -4), (3, -5), (0, -2), (-1, -6)):
            cv.ellipse(mx + sx, my + sy, 1.4, 1.4, (252, 248, 240))
        cv.rect(mx - 5, my - 5, mx - 3, my - 5, (255, 128, 108))

    def bush(bx, by):
        if dist[by][bx] < ROAD_HALF + KERB + SHOULDER + 10:
            return
        cv.ellipse(bx, by + 1, 10, 6, (18, 106, 40))
        cv.ellipse(bx, by, 9, 5, (38, 152, 58))
        cv.ellipse(bx - 3, by - 2, 4, 2, (82, 194, 78))
        cv.ellipse(bx + 3, by - 1, 3, 2, (66, 178, 70))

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
    # side 0 = left, 1 = right
    x0 = 3 if side == 0 else 33
    x1 = x0 + 11
    y0, y1 = 27, 46
    rounded_rect(cv, x0, y0, x1, y1, (20, 20, 28), cut=2)
    cv.frame(x0 + 1, y0 + 1, x1 - 1, y1 - 1, (42, 42, 56))
    # treads
    for yy in range(y0 + 4, y1 - 2, 4):
        cv.rect(x0 + 2, yy, x1 - 2, yy + 1, (54, 54, 72))
        cv.rect(x0 + 2, yy + 2, x1 - 2, yy + 2, (12, 12, 18))
    # side highlight
    if side == 0:
        cv.rect(x0 + 2, y0 + 3, x0 + 3, y1 - 4, (74, 74, 96))
    else:
        cv.rect(x1 - 3, y0 + 3, x1 - 2, y1 - 4, (74, 74, 96))
    # hub
    cv.rect(x0 + 4, y0 + 8, x1 - 4, y0 + 10, (110, 110, 132))


def draw_kart_base(cv, main, dark, light, accent, emblem=None):
    # exhaust pipes
    for ex in (13, 28):
        cv.rect(ex, 39, ex + 6, 46, (28, 28, 36))
        cv.rect(ex + 1, 40, ex + 5, 45, (150, 152, 168))
        cv.rect(ex + 2, 42, ex + 4, 45, (64, 66, 82))
        cv.rect(ex + 1, 40, ex + 5, 40, (222, 224, 236))
    # main bumper / engine block
    rounded_rect(cv, 11, 28, 36, 42, (26, 20, 30), cut=2)
    rounded_rect(cv, 12, 29, 35, 40, main, cut=2)
    cv.rect(13, 29, 34, 31, light)
    cv.rect(12, 38, 35, 40, dark)
    cv.rect(14, 33, 33, 35, accent)
    cv.rect(14, 33, 33, 33, shade(accent, 1.25))
    # license / emblem plate
    cv.rect(20, 34, 27, 38, (246, 246, 250))
    cv.frame(20, 34, 27, 38, (30, 30, 42))
    if emblem:
        cv.rect(23, 35, 24, 37, emblem)
    # tail lights
    cv.rect(13, 36, 15, 37, (255, 226, 80))
    cv.rect(32, 36, 34, 37, (255, 226, 80))
    draw_tire(cv, 0)
    draw_tire(cv, 1)
    # seat back behind driver
    rounded_rect(cv, 16, 19, 31, 30, (32, 26, 44), cut=2)
    cv.rect(18, 20, 29, 21, (62, 52, 82))


def draw_driver_body(cv, shirt, shirt_dark, shirt_light, overall=None):
    # torso seen from behind
    rounded_rect(cv, 16, 17, 31, 27, (24, 18, 28), cut=2)
    rounded_rect(cv, 17, 18, 30, 26, shirt, cut=2)
    cv.rect(18, 18, 29, 19, shirt_light)
    cv.rect(17, 24, 30, 26, shirt_dark)
    if overall:
        cv.rect(20, 21, 27, 26, overall)
        cv.rect(19, 21, 20, 23, overall)
        cv.rect(27, 21, 28, 23, overall)
        cv.rect(21, 22, 22, 22, shirt_light)
        cv.rect(25, 22, 26, 22, shirt_light)


def outline_head_ellipse(cv, cx, cy, rx, ry, fill, outline=(28, 18, 24)):
    cv.ellipse(cx, cy, rx + 1, ry + 1, outline)
    cv.ellipse(cx, cy, rx, ry, fill)
    # highlight at top-left
    cv.ellipse(cx - max(1, rx // 3), cy - max(1, ry // 3), max(1, rx // 3), max(1, ry // 4), shade(fill, 1.3))


def make_kart_fox():
    cv = Canvas(48, 48)
    main, dark, light, accent = (232, 58, 48), (150, 28, 34), (255, 122, 92), (252, 220, 96)
    # big fluffy tail behind the right side
    cv.ellipse(39, 28, 6, 4, (32, 18, 22))
    cv.ellipse(41, 20, 5, 8, (32, 18, 22))
    cv.ellipse(41, 20, 4, 7, (240, 134, 38))
    cv.ellipse(42, 15, 3, 4, (255, 250, 240))
    cv.ellipse(39, 22, 2, 3, (255, 178, 72))
    draw_kart_base(cv, main, dark, light, accent, emblem=(232, 58, 48))
    draw_driver_body(cv, (232, 58, 48), (150, 28, 34), (255, 122, 92), overall=(244, 240, 228))
    # fox head
    orange = (242, 136, 42); odark = (176, 74, 24); cream = (255, 246, 228)
    # ears
    for ex in (15, 33):
        cv.poly([(ex - 4, 10), (ex, -1), (ex + 4, 10)], (28, 18, 24))
        cv.poly([(ex - 2, 9), (ex, 1), (ex + 2, 9)], orange)
        cv.poly([(ex - 1, 8), (ex, 4), (ex + 1, 8)], (56, 30, 28))
        cv.rect(ex - 3, 8, ex + 2, 9, (28, 18, 24))
    outline_head_ellipse(cv, 24, 12, 9, 8, orange)
    # forehead stripe / cheek fluff
    cv.rect(23, 5, 25, 9, odark)
    cv.ellipse(17, 14, 4, 4, (28, 18, 24))
    cv.ellipse(17, 14, 3, 3, cream)
    cv.ellipse(31, 14, 4, 4, (28, 18, 24))
    cv.ellipse(31, 14, 3, 3, cream)
    cv.rect(21, 16, 27, 18, odark)
    cv.rect(22, 16, 26, 17, cream)
    # little tuft
    cv.rect(21, 3, 22, 5, orange)
    cv.rect(26, 3, 27, 5, orange)
    return cv


def make_kart_frog():
    cv = Canvas(48, 48)
    main, dark, light, accent = (46, 120, 226), (26, 70, 156), (112, 176, 255), (250, 226, 74)
    draw_kart_base(cv, main, dark, light, accent, emblem=(46, 120, 226))
    draw_driver_body(cv, (46, 120, 226), (26, 70, 156), (112, 176, 255), overall=(250, 240, 200))
    green = (88, 196, 76); gdark = (38, 122, 58); gbell = (218, 240, 156)
    # wide frog head
    outline_head_ellipse(cv, 24, 13, 11, 7, green, (20, 52, 36))
    cv.ellipse(24, 16, 8, 3, gbell)
    cv.ellipse(19, 12, 2, 1, gdark)
    cv.ellipse(29, 12, 2, 1, gdark)
    # two eye bumps on top with eyes looking forward (peek from behind)
    for ex in (17, 31):
        cv.ellipse(ex, 6, 4, 4, (20, 52, 36))
        cv.ellipse(ex, 6, 3, 3, green)
        cv.ellipse(ex, 6, 2, 2, (255, 252, 240))
        cv.ellipse(ex + (1 if ex > 24 else -1), 6, 1, 1, (24, 24, 30))
        cv.set(ex - 1, 5, (255, 255, 255))
    # nostrils
    cv.set(22, 10, gdark); cv.set(26, 10, gdark)
    return cv


def make_kart_bunny():
    cv = Canvas(48, 48)
    main, dark, light, accent = (236, 104, 172), (158, 46, 108), (255, 170, 212), (255, 240, 248)
    # fluffy tail pom-pom poking out at bottom
    cv.ellipse(39, 41, 5, 5, (30, 20, 32))
    cv.ellipse(39, 41, 4, 4, (250, 246, 242))
    cv.ellipse(38, 40, 2, 2, (255, 255, 255))
    draw_kart_base(cv, main, dark, light, accent, emblem=(236, 104, 172))
    draw_driver_body(cv, (236, 104, 172), (158, 46, 108), (255, 170, 212), overall=(255, 246, 252))
    white = (248, 244, 238); pink = (252, 160, 196); wdark = (196, 184, 192)
    # long upright ears
    for ex, lean in ((18, -1), (30, 1)):
        cv.ellipse(ex, 7, 4, 10, (28, 20, 28))
        cv.ellipse(ex, 7, 3, 9, white)
        cv.ellipse(ex, 8, 1.6, 6, pink)
        cv.ellipse(ex + lean, 4, 1, 2, (255, 255, 255))
    outline_head_ellipse(cv, 24, 15, 8, 7, white, (28, 20, 28))
    cv.ellipse(19, 18, 2, 2, wdark)
    cv.ellipse(29, 18, 2, 2, wdark)
    cv.rect(22, 17, 26, 19, pink)
    cv.set(23, 17, (255, 220, 232)); cv.set(25, 17, (255, 220, 232))
    # bow at the base of one ear
    cv.rect(29, 10, 31, 12, (228, 44, 96))
    cv.rect(32, 9, 34, 11, (228, 44, 96))
    cv.rect(30, 11, 31, 12, (255, 130, 160))
    return cv


def make_kart_penguin():
    cv = Canvas(48, 48)
    main, dark, light, accent = (252, 184, 32), (186, 112, 14), (255, 226, 112), (34, 42, 66)
    draw_kart_base(cv, main, dark, light, accent, emblem=(34, 42, 66))
    draw_driver_body(cv, (46, 58, 92), (24, 30, 52), (92, 112, 160), overall=(246, 248, 252))
    navy = (34, 44, 72); ndark = (16, 20, 36); white = (250, 250, 252); orange = (255, 148, 34)
    # round head with white cheeks
    outline_head_ellipse(cv, 24, 12, 9, 9, navy, (12, 14, 26))
    cv.ellipse(17, 15, 3, 4, white)
    cv.ellipse(31, 15, 3, 4, white)
    cv.ellipse(24, 18, 4, 2, white)
    # cute tuft on top
    cv.rect(23, 1, 24, 4, navy)
    cv.rect(25, 2, 26, 4, navy)
    # little crest highlight
    cv.ellipse(20, 8, 3, 1, (92, 112, 160))
    # wing flippers at the sides
    cv.ellipse(11, 23, 3, 6, (12, 14, 26))
    cv.ellipse(11, 23, 2, 5, navy)
    cv.ellipse(36, 23, 3, 6, (12, 14, 26))
    cv.ellipse(36, 23, 2, 5, navy)
    # turn head a little: orange beak peeking on right
    cv.poly([(32, 13), (39, 15), (32, 17)], (12, 14, 26))
    cv.poly([(33, 14), (37, 15), (33, 16)], orange)
    # one eye on the right side (3/4 view) for charm
    cv.ellipse(29, 10, 2, 2, (12, 14, 26))
    cv.ellipse(29, 10, 1, 1, white)
    cv.set(29, 10, (12, 14, 26))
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
    'a': (44, 168, 58), 'b': (36, 148, 48), 'c': (64, 186, 72),
    'y': (252, 224, 68), 'w': (250, 250, 250), 'p': (248, 120, 170),
    'r': (196, 152, 98), 'o': (184, 140, 88), 'm': (176, 134, 84),
    'l': (210, 166, 112), 'R': (228, 44, 44), 'W': (250, 248, 242),
    'd': (180, 32, 32), 's': (204, 198, 178), 'S': (226, 200, 138),
    't': (208, 176, 114), 'B': (40, 120, 224), 'C': (84, 168, 248),
    'I': (176, 228, 255), 'T': (20, 102, 42), 'G': (38, 152, 54),
    'L': (100, 204, 84), 'k': (104, 64, 30), 'M': (224, 48, 48),
    'n': (250, 246, 238), 'e': (244, 230, 200), 'P': (36, 104, 228),
    'Y': (255, 228, 72), 'X': (248, 252, 255), 'K': (24, 24, 32),
}

SNES_TILES = {
    'G0': ["aabaaaba", "abaaaaba", "aaabaaab", "aabaaaba",
           "abaaaaba", "aaabaaab", "aabaaaba", "abaaabaa"],
    'G1': ["abaaaaba", "aabaaaba", "aaabacaa", "aabaaaba",
           "acaaaaba", "aaabaaab", "aabaaaba", "abaaabaa"],
    'FL': ["aabaaaba", "aayyaaba", "abwywaba", "aabaaaba",
           "abaaaaba", "aaabaaab", "aabapaba", "abaaabaa"],
    'R0': ["rrrlrror", "rrrrrrrr", "orrrlrrr", "rrrrrrrr",
           "rrrorrrr", "lrrrrrrr", "rrrrrrrr", "rrlrrror"],
    'R1': ["rrrrrrrr", "rrrorrrl", "rrrrrrrr", "lrrrrrrr",
           "rrlrrrrr", "rrrrrrrr", "rrrrrorr", "rrmrrrrr"],
    'KR': ["RRRRRRRR", "RRRRRRRR", "RRlRRlRR", "RRRRRRRR",
           "RRRRRRRR", "dRRRRRRd", "RRRRRRRR", "dddddddd"],
    'KW': ["WWWWWWWW", "WWWWWWWW", "WWsWWsWW", "WWWWWWWW",
           "WWWWWWWW", "sWWWWWWs", "WWWWWWWW", "ssssssss"],
    'S0': ["SStSSStS", "SSStSSSS", "StSSSSSt", "SSSStSSS",
           "SStSSSSS", "SSSStSSt", "StSSSSSS", "SSStStSS"],
    'S1': ["SSSStSSS", "StSSStSS", "SSSSStSS", "SSStSSSS",
           "SStSSStS", "SSSSSSSt", "StSSStSS", "SSStSSSS"],
    'W0': ["BBBBBBBB", "BCBBBBBB", "BBBBIBBB", "BBBBBBBB",
           "BBBBBBBC", "IBBBBBBB", "BBBBBBBB", "BBBICBBB"],
    'W1': ["BBBBBBBB", "BBBICBBB", "BBBBBBIB", "CBBBBBBB",
           "BBBBBBBB", "BBIBBBBC", "BBBBBBBB", "BBBBBBIB"],
    'WS': ["SStSStSS", "StSSStSS", "tSSBtStS", "SSBBtSSS",
           "SBBBBCSS", "tBBBBSSt", "SSBBSStS", "StSSStSS"],
    'T0': ["GGTTTTGG", "GTTLLTTG", "TTLLLTTT", "TTLLLLTT",
           "GTTLLTTG", "GGTTTTGG", "GGGkkGGG", "GGGkkGGG"],
    'T1': ["GGGGGGGG", "GGTGTTGG", "GTTLLTTG", "GTTLLTTG",
           "GGTTTTGG", "GGGGGGGG", "GGGGGGGG", "GGGGGGGG"],
    'M0': ["GGGMMMMG", "GGMMWMMG", "GMMMWMMM", "GMMMMWMM",
           "GGMMWMMG", "GGGeMeGG", "GGGeMeGG", "GGGeMeGG"],
    'CF1': ["KKKKKKKK", "KKKKKKKK", "KKKKKKKK", "KKKKKKKK",
            "WWWWWWWW", "WWWWWWWW", "WWWWWWWW", "WWWWWWWW"],
    'CF2': ["WWWWWWWW", "WWWWWWWW", "WWWWWWWW", "WWWWWWWW",
            "KKKKKKKK", "KKKKKKKK", "KKKKKKKK", "KKKKKKKK"],
    'PU': ["PPPPPPPP", "PXXPPXXP", "PPXXPPXX", "PPPXXPPP",
           "PPPXXPPP", "PPXXPPXX", "PXXPPXXP", "PPPPPPPP"],
    'PD': ["PPPPPPPP", "PPXXPPXX", "PXXPPXXP", "XXPPPPXX",
           "XXPPPPXX", "PXXPPXXP", "PPXXPPXX", "PPPPPPPP"],
    'PF': ["YYYYYYYY", "PXXPPXXP", "PPXXPPXX", "PPPXXPPP",
           "PPPXXPPP", "PPXXPPXX", "PXXPPXXP", "YYYYYYYY"],
    'PD2': ["YYYYYYYY", "PPXXPPXX", "PXXPPXXP", "XXPPPPXX",
            "XXPPPPXX", "PXXPPXXP", "PPXXPPXX", "YYYYYYYY"],
}


def make_snes_track(wps):
    """Render a smooth per-pixel 512x512 Mode 7 circuit quantized to <= 256 tiles.

    Pure interior regions (grass, road, sand, water, finish line, boost pads)
    reuse crisp constant tiles; the remaining tile budget goes to smooth
    curved boundary tiles along the curbs, sand shoulders and pond shore so
    Mode 7 curves read like Super Mario Kart instead of 8x8 stair-steps.
    """
    palette = dict(SNES_TILE_COLORS)
    tiles = {}
    for name, rows in SNES_TILES.items():
        tiles[name] = [[palette[ch] for ch in row] for row in rows]

    W = H = 512
    # Clean, smooth surface colors (low-contrast speckle avoids Mode 7 shimmer)
    C_GRASS = palette['a']
    C_GRASS2 = palette['b']
    C_ROAD = palette['r']
    C_ROAD2 = palette['o']
    C_CURB_R = palette['R']
    C_CURB_W = palette['W']
    C_SAND = palette['S']
    C_SAND2 = palette['t']
    C_WATER = palette['B']
    C_WATER2 = palette['C']
    C_WHITE = palette['W']

    # Pre-render a smooth per-pixel 512x512 canvas using exact track distance.
    # For pure interior cells we drop straight into our crisp base tiles.
    raw_tiles = {}
    tile_grid = [[None] * 64 for _ in range(64)]

    def pixel_color(px, py):
        d, along = nearest_track(px, py, wps)
        if d <= ROAD_HALF:
            return C_ROAD
        elif d <= ROAD_HALF + 6.5:
            return C_CURB_R if (int(along / 12.0) & 1) else C_CURB_W
        elif d <= ROAD_HALF + 13.0:
            return C_SAND
        else:
            q = ((px - 252.0) / 65.0) ** 2 + ((py - 252.0) / 46.0) ** 2
            if q <= 0.80:
                return C_WATER
            elif q <= 1.08:
                return C_SAND
            return C_GRASS

    def tile_key(t):
        return tuple(c for row in t for c in row)

    # First pass: classify each 8x8 tile
    freq = {}
    road_cells = 0
    for ty in range(64):
        for tx in range(64):
            cx = tx * 8 + 4.0
            cy = ty * 8 + 4.0
            d, along = nearest_track(cx, cy, wps)
            # Special flat/striped tiles (finish line, boost pads)
            if tx == 20 and d <= ROAD_HALF + 8.0:
                t = tiles['CF1' if (ty & 1) else 'CF2']
            elif 402 <= cx <= 432 and 228 <= cy <= 268:
                t = tiles['PU' if (tx & 1) else 'PF']
            elif 66 <= cx <= 96 and 252 <= cy <= 292:
                t = tiles['PD' if (tx & 1) else 'PD2']
            else:
                q_c = ((cx - 252.0) / 65.0) ** 2 + ((cy - 252.0) / 46.0) ** 2
                # Fast pure-interior check (far from any curve/shore boundary)
                if d <= ROAD_HALF - 6.0:
                    t = tiles['R0' if ((tx + ty) & 1) else 'R1']
                    road_cells += 1
                elif d > ROAD_HALF + 19.0 and q_c > 1.35:
                    t = tiles['G0' if ((tx + ty) & 1) else 'G1']
                elif d > ROAD_HALF + 19.0 and q_c < 0.62:
                    t = tiles['W0' if ((tx + ty) & 1) else 'W1']
                else:
                    # Boundary tile: render per-pixel for silky-smooth curves!
                    # Snap edge coordinates to a 2x2 sub-block? No, full 1px for
                    # maximum smoothness, then merge rare tiles into <= 256.
                    t = [[pixel_color(tx * 8 + x, ty * 8 + y) for x in range(8)]
                         for y in range(8)]
                    if d <= ROAD_HALF:
                        road_cells += 1
            k = tile_key(t)
            tile_grid[ty][tx] = k
            raw_tiles[k] = t
            freq[k] = freq.get(k, 0) + 1

    # Place decorative grass tiles only on pure interior grass cells
    for (tx, ty, n) in [
        (2, 2, 'T0'), (5, 2, 'T0'), (10, 2, 'T0'), (16, 3, 'T1'), (22, 2, 'T0'),
        (30, 2, 'T0'), (40, 2, 'T0'), (48, 3, 'T0'), (58, 4, 'T0'), (60, 12, 'T0'),
        (60, 24, 'T1'), (59, 36, 'T0'), (56, 48, 'T0'), (48, 58, 'T0'),
        (36, 58, 'T1'), (24, 59, 'T0'), (12, 58, 'T0'), (4, 56, 'T0'),
        (2, 46, 'T0'), (2, 34, 'T0'), (3, 20, 'T0'),
        (24, 24, 'M0'), (26, 20, 'M0'), (44, 24, 'FL'), (43, 22, 'FL'),
        (16, 32, 'T0'), (34, 46, 'T1'), (46, 40, 'FL'),
        (28, 42, 'FL'), (14, 50, 'FL'), (38, 50, 'FL'),
    ]:
        cx, cy = tx * 8 + 4.0, ty * 8 + 4.0
        d, _ = nearest_track(cx, cy, wps)
        q_c = ((cx - 252.0) / 65.0) ** 2 + ((cy - 252.0) / 46.0) ** 2
        if d > ROAD_HALF + 20.0 and q_c > 1.4:
            old_k = tile_grid[ty][tx]
            freq[old_k] -= 1
            if freq[old_k] <= 0:
                del freq[old_k]
            t = tiles[n]
            k = tile_key(t)
            tile_grid[ty][tx] = k
            raw_tiles[k] = t
            freq[k] = freq.get(k, 0) + 1

    # Reduce unique tiles to <= 250 (safe under SNES Mode 7's 256-tile cap).
    # Keep the most frequent tiles plus all base/special tiles, and remap rare
    # edge tiles to the closest kept tile using fast 4x4 downsampled RGB error.
    MAX_TILES = 128
    if len(freq) > MAX_TILES:
        # Always preserve the base/special tiles
        protected = set()
        for n in ('G0', 'G1', 'R0', 'R1', 'W0', 'W1', 'CF1', 'CF2',
                  'PU', 'PF', 'PD', 'PD2', 'T0', 'T1', 'M0', 'FL'):
            if n in tiles:
                k = tile_key(tiles[n])
                if k in freq:
                    protected.add(k)
        # Signature: 2x2 averaged RGB (16 * 3 = 48 ints) for fast similarity
        def tile_sig(k):
            sig = []
            for by in range(0, 8, 2):
                for bx in range(0, 8, 2):
                    r = g = b = 0
                    for dy in (0, 1):
                        base = (by + dy) * 8 + bx
                        for dx in (0, 1):
                            c = k[base + dx]
                            r += c[0]; g += c[1]; b += c[2]
                    sig.append(r >> 2); sig.append(g >> 2); sig.append(b >> 2)
            return tuple(sig)

        sigs = {k: tile_sig(k) for k in freq}
        # Greedily select kept tiles: protected first, then highest-error/frequent
        kept = list(protected)
        kept_sigs = [sigs[k] for k in kept]
        candidates = sorted((k for k in freq if k not in protected),
                            key=lambda k: -freq[k])
        # Build a diverse palette of edge tiles using farthest-point + frequency
        while len(kept) < MAX_TILES and candidates:
            # Score a fast window of remaining candidates for diversity
            sample = candidates[:80]
            best_k = None
            best_score = -1
            for k in sample:
                sk = sigs[k]
                # Min distance to already kept tiles (fast Manhattan on 4x4 RGB)
                md = 10 ** 9
                for ks in kept_sigs:
                    dist = sum(abs(a - b) for a, b in zip(sk, ks))
                    if dist < md:
                        md = dist
                        if md == 0:
                            break
                # Favor frequent tiles and visually distinct edge angles
                score = md * (1 + freq[k])
                if score > best_score:
                    best_score = score
                    best_k = k
            if best_k is None:
                best_k = candidates[0]
            candidates.remove(best_k)
            kept.append(best_k)
            kept_sigs.append(sigs[best_k])

        kept_set = set(kept)
        remap = {}
        for k in freq:
            if k in kept_set:
                remap[k] = k
            else:
                sk = sigs[k]
                best_idx = 0
                best_d = 10 ** 9
                for i, ks in enumerate(kept_sigs):
                    dist = sum(abs(a - b) for a, b in zip(sk, ks))
                    if dist < best_d:
                        best_d = dist
                        best_idx = i
                remap[k] = kept[best_idx]
        for ty in range(64):
            for tx in range(64):
                tile_grid[ty][tx] = remap[tile_grid[ty][tx]]

    cv = Canvas(W, H, C_GRASS)
    used = set()
    for ty in range(64):
        for tx in range(64):
            k = tile_grid[ty][tx]
            used.add(k)
            cv.blit_tile(raw_tiles[k], tx * 8, ty * 8)
    print('SNES track: %d road cells, %d unique tiles (smooth Mode 7)' % (road_cells, len(used)))
    return cv


def _blit_tile(self, tile, x0, y0):
    for y in range(8):
        for x in range(8):
            self.set(x0 + x, y0 + y, tile[y][x])


Canvas.blit_tile = _blit_tile


def make_snes_sky():
    W, H = 256, 224
    cols = {
        '1': (48, 120, 232), '2': (72, 152, 244), '3': (108, 180, 248),
        '4': (148, 208, 252), '5': (188, 228, 254), 'w': (248, 250, 255),
        'c': (196, 220, 248), 's': (255, 244, 174), 'S': (255, 252, 226),
        'm': (84, 124, 200), 'n': (116, 156, 220), 'h': (52, 172, 68),
        'H': (32, 132, 52), 't': (20, 96, 40),
    }
    cv = Canvas(W, H, cols['h'])
    for y in range(H):
        for x in range(W):
            c = cols['h']
            if y < 84:
                t = y / 83.0
                if t < 0.24: c = cols['1']
                elif t < 0.46: c = cols['2']
                elif t < 0.66: c = cols['3']
                elif t < 0.84: c = cols['4']
                else: c = cols['5']
            cv.set(x, y, c)
    # clouds (wrapped horizontally so 256px BG2 scrolls seamlessly)
    def cloud(cx, cy, s):
        for ox in (0, -W, W):
            for (dx, dy, rx, ry, col) in ((0, 0, 20, 6, 'c'), (-10, 1, 12, 5, 'w'),
                                          (2, -3, 14, 6, 'w'), (13, 1, 12, 5, 'w'),
                                          (-2, -4, 8, 4, 'w')):
                cv.ellipse(int(cx + ox + dx * s), int(cy + dy * s), max(1, int(rx * s)),
                           max(1, int(ry * s)), cols[col])
    cloud(46, 28, 1.0)
    cloud(128, 20, 0.75)
    cloud(192, 34, 0.85)
    # sun
    cv.ellipse(226, 22, 11, 11, cols['s'])
    cv.ellipse(226, 22, 8, 8, cols['S'])
    # seamless distant mountains & foreground hills
    for x in range(W):
        a = x / 256.0 * math.pi * 2.0
        h1 = 12 + 8 * math.sin(a * 2 + 0.4) + 4 * math.sin(a * 4 + 1.1)
        top1 = int(64 - h1)
        for y in range(top1, 84):
            cv.set(x, y, cols['m'] if y < top1 + 9 else cols['n'])
        h2 = 8 + 5 * math.sin(a * 3 + 2.2) + 3 * math.sin(a * 6 + 0.3)
        top2 = int(75 - h2)
        for y in range(top2, 84):
            cv.set(x, y, cols['H'] if y < top2 + 3 else cols['h'])
    # rounded bush/tree silhouettes along the horizon (seamless)
    for tx, rx, ry in ((14, 10, 7), (30, 8, 5), (72, 11, 7), (108, 9, 6),
                       (146, 12, 8), (186, 10, 7), (218, 9, 6), (246, 10, 7)):
        for ox in (0, -W, W):
            cv.ellipse(tx + ox, 81, rx, ry, cols['t'])
            cv.ellipse(tx + ox, 82, max(1, rx - 2), max(1, ry - 2), cols['H'])
    # grass rows below horizon (not displayed under Mode 7, but keeps VRAM valid)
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
            # area average of opaque pixels keeps the sprite silhouette readable
            rs = gs = bs = n = 0
            for yy in range(sy0, sy1):
                for xx in range(sx0, sx1):
                    c = src.get(xx, yy)
                    if c != MAGENTA:
                        rs += c[0]; gs += c[1]; bs += c[2]; n += 1
            if n == 0:
                continue
            avg = (rs // n, gs // n, bs // n)
            dst.set(x, y, snes_map_color(avg))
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

    fox_cv = make_kart_fox()
    frog_cv = make_kart_frog()
    bunny_cv = make_kart_bunny()
    penguin_cv = make_kart_penguin()
    save_snes_sprite("kart_fox", fox_cv, 32, 32)
    save_snes_sprite("kart_frog", frog_cv, 32, 32)
    save_snes_sprite("kart_bunny", bunny_cv, 32, 32)
    save_snes_sprite("kart_penguin", penguin_cv, 32, 32)
    save_snes_sprite("kart_fox_s", fox_cv, 16, 16)
    save_snes_sprite("kart_frog_s", frog_cv, 16, 16)
    save_snes_sprite("kart_bunny_s", bunny_cv, 16, 16)
    save_snes_sprite("kart_penguin_s", penguin_cv, 16, 16)
    save_snes_sprite("item_box", make_item_box(), 16, 16)
    write_bmp(os.path.join(SNES_DIR, "shadow.bmp"), make_snes_shadow())
    save_snes_sprite("flame", make_flame(), 16, 16)
    save_snes_sprite("coin", make_coin(), 16, 16)
    save_snes_sprite("banana", make_banana(), 16, 16)
    save_snes_sprite("shell", make_shell(), 16, 16)
    save_snes_sprite("shroom", make_shroom(), 16, 16)
    save_snes_sprite("star", make_star(), 16, 16)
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
    print("Assets written to", ASSETS)


if __name__ == "__main__":
    main()
