#!/usr/bin/env python3
"""Generate the original BMP assets for the basic Mode 7 technical demo.

Everything is drawn with the Python standard library (no Pillow required):

  floor.bmp      512x512 tileable ground texture for the Mode 7 plane
  sky.bmp        512x84 horizontally tileable sky strip (desktop)
  sky_snes.bmp   256x224 sky strip for the SNES Mode 7 panorama
  spinner.bmp    16x16 rotating compass sprite (3 opaque colours + magenta key)
  gem.bmp        16x16 rotating diamond sprite (3 opaque colours + magenta key)
  shadow.bmp     16x16 ground shadow sprite (1 opaque colour + magenta key)

Run from this folder:  python make_assets.py
"""
import math
import os
import struct

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
MAGENTA = (255, 0, 255)


class Canvas:
    """Tiny 24-bit RGB raster canvas with a few primitive drawing helpers."""

    def __init__(self, w, h, bg=MAGENTA):
        self.w, self.h = w, h
        self.px = bytearray(bytes(bg) * (w * h))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def rect(self, x0, y0, x1, y1, c):
        x0, x1 = max(0, min(x0, x1)), min(self.w - 1, max(x0, x1))
        y0, y1 = max(0, min(y0, y1)), min(self.h - 1, max(y0, y1))
        if x1 < x0 or y1 < y0:
            return
        row = bytes(c) * (x1 - x0 + 1)
        for y in range(y0, y1 + 1):
            i = (y * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def ellipse(self, cx, cy, rx, ry, c):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            dy = (y - cy) / float(ry)
            if abs(dy) > 1.0:
                continue
            span = rx * math.sqrt(max(0.0, 1.0 - dy * dy))
            self.rect(int(round(cx - span)), y, int(round(cx + span)), y, c)

    def poly(self, pts, c):
        """Scanline-filled convex/concave polygon."""
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x0, y0 = pts[i]
                x1, y1 = pts[(i + 1) % n]
                if (y0 <= y < y1) or (y1 <= y < y0):
                    xs.append(x0 + (y - y0) * (x1 - x0) / float(y1 - y0))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.rect(int(round(xs[i])), y, int(round(xs[i + 1])), y, c)


def write_bmp(path, cv):
    """Write a 24-bit uncompressed BMP (bottom-up, 4-byte aligned rows)."""
    w, h = cv.w, cv.h
    stride = w * 3
    pad = (4 - stride % 4) % 4
    body = bytearray()
    for y in range(h - 1, -1, -1):
        row = cv.px[y * stride:(y + 1) * stride]
        for x in range(w):
            r, g, b = row[x * 3], row[x * 3 + 1], row[x * 3 + 2]
            body += bytes((b, g, r))
        body += b"\0" * pad
    hdr = struct.pack("<2sIHHI", b"BM", 54 + len(body), 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(body),
                      2835, 2835, 0, 0)
    with open(path, "wb") as f:
        f.write(hdr + dib + body)


def save(name, cv):
    write_bmp(os.path.join(ASSETS, name + ".bmp"), cv)


def make_floor():
    """Tileable 512x512 checkered ground for the Mode 7 perspective plane.

    A 32 px checker with dark grid lines and small markers makes both the
    rotation and the forward motion of the camera easy to read.  Only four
    opaque colours are used, so the texture also fits the SNES Mode 7 budget.
    """
    W = 512
    cv = Canvas(W, W, (34, 146, 56))
    grass_a = (34, 146, 56)
    grass_b = (48, 172, 68)
    grid = (20, 96, 40)
    marker = (108, 206, 92)
    for y in range(W):
        for x in range(W):
            c = grass_a if ((x // 32) + (y // 32)) % 2 == 0 else grass_b
            if x % 32 < 2 or y % 32 < 2:
                c = grid
            elif 26 <= x % 64 < 32 and 26 <= y % 64 < 32:
                c = marker
            cv.set(x, y, c)
    return cv


def make_sky(w, h):
    """Horizontally tileable sky panorama with clouds and distant hills."""
    cv = Canvas(w, h, (72, 150, 240))
    sky_h = 84 if h > 84 else h
    bands = [(48, 124, 228), (72, 152, 240), (108, 186, 248), (164, 222, 255)]
    for y in range(sky_h):
        cv.rect(0, y, w - 1, y, bands[min(3, y * 4 // sky_h)])

    # Sun and clouds are drawn three times (left, centre, right) so they wrap.
    sun_x, sun_y = w * 3 // 4, 18
    for dx in (-w, 0, w):
        cv.ellipse(sun_x + dx, sun_y, 14, 14, (255, 232, 132))
        cv.ellipse(sun_x + dx, sun_y, 9, 9, (255, 250, 210))

    def cloud(cx, cy, s):
        for dx in (-w, 0, w):
            x = cx + dx
            cv.ellipse(x, cy, 18 * s, 5 * s, (214, 236, 252))
            cv.ellipse(x - 8 * s, cy - 2 * s, 10 * s, 6 * s, (248, 252, 255))
            cv.ellipse(x + 6 * s, cy - 1 * s, 12 * s, 5 * s, (248, 252, 255))

    cloud(w // 6, 24, 1.0)
    cloud(w // 2, 16, 0.8)
    cloud(w * 5 // 6, 30, 0.9)

    # Periodic hills along the horizon (same height at x=0 and x=w).
    for x in range(w):
        a = 2.0 * math.pi * x / w
        hill = int(9 + 5 * math.sin(a * 3 + 0.4) + 3 * math.sin(a * 5 + 1.2))
        top = max(0, sky_h - 8 - hill)
        cv.rect(x, top, x, sky_h - 1, (46, 140, 66))
        cv.rect(x, top, x, top + 1, (76, 182, 84))

    # Extra rows on the SNES 256x224 strip are never visible above the floor.
    if h > sky_h:
        cv.rect(0, sky_h, w - 1, h - 1, (46, 140, 66))
        # SNES BG2 treats palette index 0 as transparent, so reserve that slot
        # with an unused black pixel in the hidden lower band; otherwise the
        # darkest hill colour would map to index 0 and render as black.
        cv.set(0, h - 1, (0, 0, 0))
    return cv


def make_spinner():
    """16x16 asymmetric compass needle; rotation is obvious frame to frame."""
    cv = Canvas(16, 16)
    dark = (28, 28, 48)
    gold = (252, 192, 48)
    white = (255, 250, 230)
    # Long north arm, short south arm, medium horizontal arms.
    cv.poly([(7, 0), (9, 7), (16, 7), (16, 9), (9, 9),
             (9, 12), (7, 12), (7, 9), (0, 9), (0, 7), (7, 7)], dark)
    cv.poly([(8, 1), (9, 7), (14, 8), (9, 9), (8, 11),
             (7, 9), (2, 8), (7, 7)], gold)
    cv.poly([(8, 1), (9, 6), (8, 6)], white)
    return cv


def make_gem():
    """16x16 diamond sprite rotating in the opposite direction."""
    cv = Canvas(16, 16)
    dark = (16, 56, 72)
    cyan = (64, 220, 236)
    white = (238, 255, 255)
    cv.poly([(8, 0), (15, 8), (8, 15), (1, 8)], dark)
    cv.poly([(8, 2), (13, 8), (8, 13), (3, 8)], cyan)
    cv.poly([(8, 2), (10, 7), (8, 7), (5, 7)], white)
    return cv


def make_shadow():
    """16x16 soft-style ground shadow (single opaque colour + magenta key)."""
    cv = Canvas(16, 16)
    cv.ellipse(8, 8, 7, 3, (20, 76, 34))
    return cv


def main():
    os.makedirs(ASSETS, exist_ok=True)
    save("floor", make_floor())
    save("sky", make_sky(512, 84))
    save("sky_snes", make_sky(256, 224))
    save("spinner", make_spinner())
    save("gem", make_gem())
    save("shadow", make_shadow())
    print("Generated 6 Mode 7 demo assets in", ASSETS)


if __name__ == "__main__":
    main()
