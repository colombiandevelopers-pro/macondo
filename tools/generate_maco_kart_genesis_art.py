# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate crisp, 16-color Genesis-native Mode 7 game art for Super Maco Kart:
  - examples/hard/maco_kart/assets/genesis/track_gen.bmp (512x512)
  - examples/hard/maco_kart/assets/genesis/sky_gen.bmp   (512x88)
  - examples/hard/maco_kart/assets/genesis/palm_l.bmp    (32x32)
  - examples/hard/maco_kart/assets/genesis/palm_s.bmp    (16x16)

Reads exact waypoints from examples/hard/maco_kart/data/track_data.maco and
boost pad rectangles from config/constants.maco so visual artwork matches
gameplay physics 1:1. Pure Python stdlib (no PIL/numpy required).
"""
import math
import os
import re
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MK = ROOT / "examples/hard/maco_kart"
OUT = MK / "assets/genesis"
OUT.mkdir(parents=True, exist_ok=True)


def md_rgb(r7, g7, b7):
    """Exact 8-bit RGB matching Genesis 9-bit BGR quantization (>> 5)."""
    return ((r7 << 5) | 16, (g7 << 5) | 16, (b7 << 5) | 16)


def write_bmp24(path, rgb_rows):
    h = len(rgb_rows)
    w = len(rgb_rows[0])
    pad = (4 - (w * 3) % 4) % 4
    data_sz = (w * 3 + pad) * h
    with open(path, "wb") as f:
        f.write(b"BM")
        f.write(struct.pack("<IHHI", 54 + data_sz, 0, 0, 54))
        f.write(struct.pack("<IIIHHIIIIII", 40, w, (-h) & 0xFFFFFFFF, 1, 24, 0, data_sz, 2835, 2835, 0, 0))
        zpad = b"\x00" * pad
        for row in rgb_rows:
            buf = bytearray()
            for (r, g, b) in row:
                buf.extend((b, g, r))
            buf.extend(zpad)
            f.write(buf)


def write_png(path, rgb_rows):
    h = len(rgb_rows)
    w = len(rgb_rows[0])
    raw = bytearray()
    for row in rgb_rows:
        raw.append(0)
        for (r, g, b) in row:
            raw.extend((r, g, b))
    def chunk(t, b):
        return struct.pack(">I", len(b)) + t + b + struct.pack(">I", zlib.crc32(t + b) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b""))


def load_waypoints():
    txt = (MK / "data/track_data.maco").read_text(encoding="utf-8")
    vals = {}
    for m in re.finditer(r"wdata\[(\d+)\]\s*=\s*(\d+);", txt):
        vals[int(m.group(1))] = int(m.group(2))
    return [(vals[i * 2], vals[i * 2 + 1]) for i in range(24)]


def catmull_rom(pts, samples_per_seg=16):
    n = len(pts)
    out = []
    for i in range(n):
        p0, p1, p2, p3 = pts[(i - 1) % n], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2, t3 = t * t, t * t * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


def hash2(x, y):
    n = (x * 374761393 + y * 668265263) ^ ((x * y) * 1274126177)
    n = (n ^ (n >> 13)) * 1274126177
    return (n ^ (n >> 16)) & 255


# Exact 16-color Genesis ground palette (real crisp grays, vivid curbs, tropical bays!)
PAL_FLOOR = [
    md_rgb(1, 4, 1),  # 0  deep grass
    md_rgb(2, 5, 1),  # 1  lush grass mid
    md_rgb(3, 6, 1),  # 2  bright sunlit grass stripe
    md_rgb(1, 3, 1),  # 3  bush shadow
    md_rgb(6, 5, 3),  # 4  warm beach sand
    md_rgb(7, 6, 4),  # 5  bright sand highlight
    md_rgb(1, 3, 6),  # 6  deep ocean bay
    md_rgb(2, 5, 7),  # 7  turquoise shallow water
    md_rgb(7, 7, 7),  # 8  crisp white
    md_rgb(6, 1, 1),  # 9  crimson red curb
    md_rgb(7, 5, 0),  # 10 golden yellow
    md_rgb(2, 2, 2),  # 11 dark asphalt (rubber groove)
    md_rgb(3, 3, 3),  # 12 mid asphalt
    md_rgb(4, 4, 4),  # 13 light asphalt highlight
    md_rgb(0, 6, 7),  # 14 glowing cyan boost pad
    md_rgb(4, 2, 1),  # 15 terracotta / wood border
]

# Exact 15 opaque sky colors (slot 0 kept as magenta/transparent key for Plane B)
PAL_SKY = [
    md_rgb(1, 3, 6),  # 0 zenith backdrop
    md_rgb(2, 4, 7),  # 1 sky band 1
    md_rgb(3, 5, 7),  # 2 sky band 2
    md_rgb(4, 6, 7),  # 3 sky band 3
    md_rgb(6, 7, 7),  # 4 horizon haze
    md_rgb(7, 7, 5),  # 5 sun halo
    md_rgb(7, 6, 1),  # 6 golden sun
    md_rgb(7, 7, 7),  # 7 cloud white
    md_rgb(5, 6, 7),  # 8 cloud shade
    md_rgb(2, 3, 5),  # 9 far mountain
    md_rgb(3, 4, 6),  # 10 far mountain lit
    md_rgb(1, 4, 4),  # 11 mid coastal hills
    md_rgb(2, 5, 3),  # 12 near green ridge
    md_rgb(1, 3, 2),  # 13 near ridge shadow
    md_rgb(2, 5, 7),  # 14 distant ocean shimmer
    md_rgb(0, 2, 1),  # 15 reserved dark accent
]

# Exact sprite palette matching existing Super Maco Kart sprites + palm greens/browns!
PAL_SPR = {
    0: (255, 0, 255),     # transparent key (magenta, read_pixels treats 255,0,255 as None!)
    1: md_rgb(0, 0, 0),   # crisp black outline
    2: md_rgb(1, 6, 2),   # bright palm frond
    3: md_rgb(0, 4, 1),   # shaded palm frond
    4: md_rgb(5, 3, 1),   # palm trunk light
    5: md_rgb(3, 2, 1),   # palm trunk dark
}


def build_track():
    W, H = 512, 512
    wps = load_waypoints()
    spline = catmull_rom(wps, 16)  # 384 smooth points
    s_arc = [0.0]
    for i in range(1, len(spline)):
        s_arc.append(s_arc[-1] + math.hypot(spline[i][0] - spline[i - 1][0], spline[i][1] - spline[i - 1][1]))

    CELL = 16
    GW, GH = W // CELL, H // CELL
    grid = [[[] for _ in range(GW)] for _ in range(GH)]
    for i, (sx, sy) in enumerate(spline):
        cx, cy = int(sx) // CELL, int(sy) // CELL
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                gx, gy = cx + dx, cy + dy
                if 0 <= gx < GW and 0 <= gy < GH:
                    grid[gy][gx].append(i)

    ROAD_HALF = 26.0
    CURB_W = 5.5
    DIRT_W = 9.0

    # Boost pad rectangles from config/constants.maco
    pads = [
        (402, 228, 432, 268, -1),  # PAD1 (going UP along east straight)
        (66,  252, 96,  292,  1),  # PAD2 (going DOWN along west straight)
    ]

    sf_along = s_arc[0]  # wp0 = (160, 432) finish line!
    img = [[0] * W for _ in range(H)]
    for y in range(H):
        gy = y // CELL
        row = img[y]
        for x in range(W):
            gx = x // CELL
            best_d2 = 1e12
            best_i = 0
            for i in grid[gy][gx]:
                sx, sy = spline[i]
                d2 = (x - sx) * (x - sx) + (y - sy) * (y - sy)
                if d2 < best_d2:
                    best_d2 = d2
                    best_i = i
            d = math.sqrt(best_d2)
            h = hash2(x, y)

            pp = spline[(best_i - 1) % len(spline)]
            pn = spline[(best_i + 1) % len(spline)]
            tx, ty = pn[0] - pp[0], pn[1] - pp[1]
            tlen = math.hypot(tx, ty) or 1.0
            tx /= tlen; ty /= tlen
            nx, ny = -ty, tx
            px, py = spline[best_i]
            signed_d = (x - px) * nx + (y - py) * ny
            along = s_arc[best_i] + ((x - px) * tx + (y - py) * ty)
            # Wrap ds nicely around wp0
            ds = along - sf_along
            if ds > s_arc[-1] * 0.5:
                ds -= s_arc[-1]

            if d < ROAD_HALF:
                # Start/Finish checkered line at wp0 (160, 432)
                if -7.0 <= ds <= 7.0:
                    cx_c = int((signed_d + ROAD_HALF) // 4.5)
                    cy_c = int((ds + 7.0) // 3.5)
                    row[x] = 8 if ((cx_c + cy_c) & 1) == 0 else 11
                    continue
                # Starting grid boxes behind finish line
                grid_hit = False
                if -44.0 <= ds < -10.0:
                    for gs, gl in ((-16, -9), (-24, 9), (-32, -9), (-40, 9)):
                        if abs(ds - gs) < 1.3 and abs(signed_d - gl) < 6.0:
                            grid_hit = True
                            break
                        if (gs - 5.0) < ds < gs and abs(abs(signed_d - gl) - 6.0) < 1.0:
                            grid_hit = True
                            break
                if grid_hit:
                    row[x] = 8
                    continue
                # Boost pads aligned 1:1 to PAD1 / PAD2 gameplay boxes!
                pad_hit = False
                for (x0, y0, x1, y1, pdir) in pads:
                    if x0 <= x <= x1 and y0 <= y <= y1:
                        cx_p = (x0 + x1) * 0.5
                        v = (y - y0) * pdir
                        chev = (v + abs(x - cx_p) * 0.9) % 8.0
                        if chev < 3.0:
                            row[x] = 14 if (int(v // 8) & 1) == 0 else 10
                        else:
                            row[x] = 11
                        pad_hit = True
                        break
                if pad_hit:
                    continue
                # Crisp white lane borders + golden dashed center line + textured asphalt
                if abs(d - (ROAD_HALF - 2.6)) < 1.1:
                    row[x] = 8
                elif abs(signed_d) < 0.95 and (int(along) % 20) < 9:
                    row[x] = 10
                elif abs(signed_d) < 9.0:
                    row[x] = 11 if (h & 3) == 0 else 12
                elif d > ROAD_HALF - 7.5:
                    row[x] = 13 if (h & 3) == 0 else 12
                else:
                    row[x] = 11 if h < 20 else (13 if h > 232 else 12)
            elif d < ROAD_HALF + CURB_W:
                stripe = int(along // 7.5) % 3
                if stripe == 0:
                    row[x] = 9
                elif stripe == 1:
                    row[x] = 8
                else:
                    row[x] = 10 if d > ROAD_HALF + 2.2 else 9
                if d > ROAD_HALF + CURB_W - 1.1:
                    row[x] = 15
            elif d < ROAD_HALF + CURB_W + DIRT_W:
                t = (d - (ROAD_HALF + CURB_W)) / DIRT_W
                row[x] = (4 if h > 60 else 15) if t < 0.35 else (4 if h > 40 else (5 if h > 16 else 1))
            else:
                # Tropical coastal scenery: lakes, beaches, grandstand, striped grass
                bay1 = ((x - 455) / 88.0) ** 2 + ((y - 455) / 68.0) ** 2
                bay2 = ((x - 52) / 76.0) ** 2 + ((y - 52) / 64.0) ** 2
                bay3 = ((x - 245) / 66.0) ** 2 + ((y - 268) / 56.0) ** 2
                bay4 = ((x - 465) / 62.0) ** 2 + ((y - 58) / 54.0) ** 2
                coast = min(bay1, bay2, bay3, bay4)
                wave = math.sin(x * 0.16 + y * 0.11) * 0.06
                if coast + wave < 0.68:
                    row[x] = 6 if (h & 7) != 0 else 7
                elif coast + wave < 0.85:
                    row[x] = 7 if ((x + y) & 3) != 0 else 8
                elif coast + wave < 0.96:
                    row[x] = 8 if h > 175 else 7
                elif coast + wave < 1.24:
                    row[x] = 5 if h > 195 else 4
                # Grandstand terrace along start/finish straight
                elif 145 <= x <= 265 and 474 <= y <= 496:
                    if (y // 5) % 2 == 0:
                        row[x] = 9 if ((x // 4) & 1) == 0 else 8
                    else:
                        row[x] = 15 if (x & 3) == 0 else 10
                else:
                    stripe = ((x + y) // 20) & 1
                    row[x] = (2 if h > 55 else 1) if stripe else (1 if h > 50 else 0)
                    if h == 250:
                        row[x] = 10
                    elif h == 251:
                        row[x] = 8
                    elif h < 4:
                        row[x] = 3

    rgb_rows = [[PAL_FLOOR[v] for v in row] for row in img]
    write_bmp24(OUT / "track_gen.bmp", rgb_rows)
    write_png(OUT / "track_gen_preview.png", rgb_rows)
    print(f"Wrote track_gen.bmp (512x512, 16 exact Genesis colors)")


def build_sky():
    W, H = 512, 88
    img = [[1] * W for _ in range(H)]
    for y in range(H):
        for x in range(W):
            if y < 12:
                c = 1
            elif y < 24:
                c = 2 if (y > 18 or ((x + y) & 1)) else 1
            elif y < 40:
                c = 3 if (y > 31 or ((x + y) & 1)) else 2
            elif y < 56:
                c = 4 if (y > 46 or ((x + y) & 1)) else 3
            else:
                c = 14
            # Sun positioned cleanly in upper band (y=24) so parallax NEVER splits it!
            sd = math.hypot(x - 390, y - 24)
            if sd < 12:
                c = 6 if sd < 9 else 5
            elif sd < 19 and ((x + y) & 1) == 0:
                c = 5
            img[y][x] = c

    clouds = [(64, 19, 34, 9), (195, 14, 42, 10), (310, 24, 30, 8), (455, 17, 34, 9)]
    for cx, cy, rx, ry in clouds:
        for y in range(max(0, cy - ry - 2), min(H, cy + ry + 3)):
            for x in range(W):
                dx = ((x - cx + W // 2) % W) - W // 2
                d1 = (dx / rx) ** 2 + ((y - cy) / ry) ** 2
                d2 = ((dx - rx * 0.45) / (rx * 0.58)) ** 2 + ((y - cy + 2) / (ry * 0.8)) ** 2
                d3 = ((dx + rx * 0.45) / (rx * 0.55)) ** 2 + ((y - cy + 3) / (ry * 0.72)) ** 2
                if min(d1, d2, d3) < 1.0:
                    img[y][x] = 8 if y > cy + ry * 0.35 else 7

    for x in range(W):
        t = x * 2.0 * math.pi / W
        m1 = int(58 - 17 * abs(math.sin(t * 2.0 + 0.4)) - 8 * abs(math.sin(t * 5.0 - 0.8)))
        for y in range(max(0, m1), H):
            img[y][x] = 10 if (y < m1 + 3 and math.cos(t * 2.0 + 0.4) > 0) else 9
        m2 = int(68 - 10 * math.sin(t * 3.0 + 1.1) - 5 * math.cos(t * 7.0))
        for y in range(max(0, m2), H):
            img[y][x] = 11
        m3 = int(78 - 6 * math.sin(t * 4.0 + 2.2) - 4 * math.sin(t * 9.0 + 0.5))
        for y in range(max(0, m3), H):
            img[y][x] = 12 if y < m3 + 3 else 13
        for y in range(82, 88):
            img[y][x] = 14 if ((x + y * 5) % 13) != 0 else 4

    rgb_rows = [[PAL_SKY[v] for v in row] for row in img]
    write_bmp24(OUT / "sky_gen.bmp", rgb_rows)
    write_png(OUT / "sky_gen_preview.png", rgb_rows)
    print("Wrote sky_gen.bmp (512x88, 15 exact Genesis colors)")


def build_palm(size, filename):
    w = h = size
    img = [[0] * w for _ in range(h)]
    cx = w // 2
    for y in range(h // 3, h):
        t = (y - h // 3) / max(1, h - h // 3)
        tx = int(cx + math.sin(t * 1.4) * (w * 0.08))
        rw = max(1, int(w * (0.07 + 0.05 * t)))
        for x in range(tx - rw, tx + rw + 1):
            if 0 <= x < w:
                if x == tx - rw or x == tx + rw:
                    img[y][x] = 1
                else:
                    img[y][x] = 4 if ((y // max(1, h // 10)) & 1) else 5
    cy = h // 3
    for ang in (-2.7, -2.1, -1.5, -0.9, -0.35, 0.25, 2.95):
        length = w * 0.46
        for s in range(int(length)):
            t = s / length
            fx = int(cx + math.cos(ang) * s)
            fy = int(cy + math.sin(ang) * s * 0.55 + t * t * (h * 0.28))
            thick = max(1, int((1.0 - t * 0.65) * (w * 0.08)))
            for dy in range(-thick, thick + 1):
                if 0 <= fx < w and 0 <= fy + dy < h:
                    img[fy + dy][fx] = 1 if abs(dy) == thick else (2 if dy < 0 else 3)
    rgb_rows = [[PAL_SPR[v] for v in row] for row in img]
    write_bmp24(OUT / filename, rgb_rows)
    print(f"Wrote {filename} ({w}x{h})")


if __name__ == "__main__":
    build_track()
    build_sky()
    build_palm(32, "palm_l.bmp")
    build_palm(16, "palm_s.bmp")
