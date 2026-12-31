# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate original high-resolution Grand Prix artwork for examples/hard/solaris_gp:
  - assets/track_solaris.bmp  (1024x1024, exact 16 Genesis colors, WIDE 132px road!)
  - assets/sky_solaris.bmp    (512x80, exact 15 opaque colors, clean parallax bands!)
  - assets/kart_*.bmp         (32x32 crisp GP karts + 16x16 distant rivals)
  - assets/palm_l.bmp         (32x32 lush tropical palm tree)
  - assets/palm_s.bmp         (16x16 distant palm tree)
  - assets/sign_turn.bmp      (16x16 red/white chevron curve marker)
  - assets/flame.bmp          (16x16 turbo exhaust flame)
  - assets/track_meta.json    (exact aligned waypoints, boost pads, palm & sign coords)

Pure Python standard library (zero external dependencies).
"""
import json
import math
import random
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples" / "hard" / "solaris_gp" / "assets"
OUT.mkdir(parents=True, exist_ok=True)


def md_rgb(r3, g3, b3):
    """Exact Sega Genesis 9-bit DAC levels mapped to 0..255."""
    lut = (0, 36, 73, 109, 146, 182, 219, 255)
    return (lut[r3], lut[g3], lut[b3])


# 16-color Genesis track palette (PAL0). Index 0 = lush sunlit turf fallback.
PAL_TRACK = [
    md_rgb(1, 4, 1),  # 0  deep mowed grass stripe
    md_rgb(2, 5, 1),  # 1  bright sunlit grass stripe
    md_rgb(0, 3, 1),  # 2  foliage / cast shadow dark green
    md_rgb(3, 6, 2),  # 3  meadow highlight / bushes
    md_rgb(6, 5, 2),  # 4  warm golden coastal sand
    md_rgb(7, 6, 4),  # 5  sunlit sand crest / concrete apron
    md_rgb(0, 2, 5),  # 6  deep ocean bay
    md_rgb(1, 5, 7),  # 7  vibrant turquoise shallow water
    md_rgb(3, 3, 3),  # 8  mid gray asphalt base
    md_rgb(2, 2, 2),  # 9  dark rubber racing groove / deep shadow
    md_rgb(4, 4, 4),  # 10 sunlit asphalt / stone / concrete
    md_rgb(7, 7, 7),  # 11 crisp white lines / foam / sails / crowd
    md_rgb(6, 1, 1),  # 12 FIA crimson curb / awning / roof / crowd
    md_rgb(7, 5, 0),  # 13 golden curb / apex / sand-dune warm / crowd
    md_rgb(0, 7, 7),  # 14 glowing cyan boost pad core / umbrella
    md_rgb(4, 2, 1),  # 15 wet sand / timber pier / rock / bark
]

# 15-color opaque sky palette (PAL2). Index 0 = unused (transparent sentinel).
PAL_SKY = [
    md_rgb(0, 0, 0),  # 0  reserved transparent
    md_rgb(1, 4, 7),  # 1  deep zenith sky blue
    md_rgb(2, 5, 7),  # 2  mid tropical sky blue
    md_rgb(4, 6, 7),  # 3  horizon atmospheric haze
    md_rgb(6, 7, 7),  # 4  lower bright horizon mist
    md_rgb(7, 7, 5),  # 5  sun outer halo
    md_rgb(7, 6, 1),  # 6  golden sun disk
    md_rgb(7, 7, 7),  # 7  cumulus cloud top white
    md_rgb(5, 6, 7),  # 8  cloud underside shade
    md_rgb(2, 3, 5),  # 9  distant alpine mountain shadow
    md_rgb(3, 4, 6),  # 10 distant alpine mountain lit
    md_rgb(4, 6, 6),  # 11 sunlit peak snow/rim accent
    md_rgb(1, 4, 3),  # 12 rolling emerald coastal hills
    md_rgb(2, 5, 2),  # 13 sunlit coastal hillside
    md_rgb(0, 3, 6),  # 14 deep turquoise ocean shimmer
    md_rgb(5, 3, 2),  # 15 coastal resort / lighthouse accent
]

# Unified 16-color sprite palette (PAL1). Index 0 = magenta transparent key.
PAL_SPR = [
    (255, 0, 255),    # 0  transparent
    md_rgb(0, 0, 0),  # 1  crisp outline / tire rubber
    md_rgb(2, 2, 2),  # 2  dark metallic / tire tread
    md_rgb(5, 5, 5),  # 3  alloy rim / exhaust / highlight
    md_rgb(7, 7, 7),  # 4  pure white visor/wing/stripes
    md_rgb(6, 1, 1),  # 5  crimson GP body (Player)
    md_rgb(7, 3, 1),  # 6  bright scarlet/orange flame
    md_rgb(7, 6, 0),  # 7  gold stripe / trophy / flame core
    md_rgb(1, 3, 7),  # 8  cobalt GP body (Rival 1)
    md_rgb(2, 6, 7),  # 9  cyan visor / trim
    md_rgb(1, 5, 2),  # 10 emerald GP body (Rival 2) / palm shade
    md_rgb(3, 7, 2),  # 11 sunlit lime palm frond
    md_rgb(6, 2, 5),  # 12 magenta GP body (Rival 3)
    md_rgb(4, 2, 1),  # 13 palm trunk dark bark
    md_rgb(6, 4, 2),  # 14 palm trunk warm highlight
    md_rgb(0, 2, 1),  # 15 deep palm frond outline
]


def write_bmp24(path, rows):
    h = len(rows)
    w = len(rows[0])
    stride = (w * 3 + 3) & ~3
    pad = b"\x00" * (stride - w * 3)
    img = bytearray()
    for y in range(h - 1, -1, -1):
        row = rows[y]
        for r, g, b in row:
            img.extend((b, g, r))
        img.extend(pad)
    file_size = 54 + len(img)
    hdr = struct.pack("<2sIHHI", b"BM", file_size, 0, 0, 54)
    dib = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 24, 0, len(img), 2835, 2835, 0, 0)
    Path(path).write_bytes(hdr + dib + bytes(img))


def write_png(path, rows):
    h = len(rows)
    w = len(rows[0])
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for r, g, b in row:
            raw.extend((r, g, b))

    def chunk(tag, data):
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), 6)
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    )


def catmull_rom(pts, samples_per_seg=24):
    n = len(pts)
    out = []
    for i in range(n):
        p0 = pts[(i - 1) % n]
        p1 = pts[i]
        p2 = pts[(i + 1) % n]
        p3 = pts[(i + 2) % n]
        for s in range(samples_per_seg):
            t = s / samples_per_seg
            t2 = t * t
            t3 = t2 * t
            x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                       (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2 +
                       (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                       (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2 +
                       (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    return out


# Grand wide 1024x1024 island circuit (counter-clockwise from bottom straight)
# Control points chosen for massive sweeping curves, fast beachfront straight,
# wide technical infield S-bend, and generous coastal scenery margins.
CTRL_PTS = [
    (250, 845),  # 0  Start/finish straight entry (heading EAST = 0 deg)
    (520, 845),  # 1  Start straight mid
    (770, 825),  # 2  Fast sweeping Turn 1 approach
    (890, 680),  # 3  Turn 1 outer apex (near ocean bay)
    (865, 455),  # 4  Coastal backstretch
    (785, 240),  # 5  North headland sweeper
    (610, 145),  # 6  Northern crest straight
    (430, 195),  # 7  Chicane entry
    (360, 355),  # 8  Infield S-bend right
    (235, 305),  # 9  Hairpin exit (west cliff)
    (135, 440),  # 10 West lagoon straight
    (140, 690),  # 11 Final sweeper into start straight
]

ROAD_HALF_W = 66.0   # 132px wide asphalt! (>2.5x wider than maco_kart's 52px!)
CURB_W = 14.0
GRAVEL_W = 24.0


def build_track():
    W, H = 1024, 1024
    rng = random.Random(2026)

    # Dense smooth centerline polyline with tangent & cumulative arc-length
    spline = catmull_rom(CTRL_PTS, samples_per_seg=28)
    ns = len(spline)
    # Build 32 evenly-spaced gameplay/AI waypoints
    arc = [0.0]
    for i in range(ns):
        x0, y0 = spline[i]
        x1, y1 = spline[(i + 1) % ns]
        arc.append(arc[-1] + math.hypot(x1 - x0, y1 - y0))
    total_len = arc[-1]
    waypoints = []
    for k in range(32):
        target = total_len * (k / 32.0)
        idx = 0
        while idx + 1 < ns and arc[idx + 1] < target:
            idx += 1
        x, y = spline[idx]
        x2, y2 = spline[(idx + 1) % ns]
        ang = math.degrees(math.atan2(y2 - y, x2 - x)) % 360.0
        waypoints.append([round(x, 1), round(y, 1), round(ang, 1)])

    # Precompute spatial grid (32x32 cells of 32x32 px) for fast nearest-spline lookup
    # over 1,048,576 pixels (~2-3 seconds in pure Python!)
    GRID = 32
    CELL = W // GRID
    buckets = [[[] for _ in range(GRID)] for _ in range(GRID)]
    tangents = []
    for i in range(ns):
        x0, y0 = spline[(i - 1) % ns]
        x1, y1 = spline[(i + 1) % ns]
        tl = max(1e-6, math.hypot(x1 - x0, y1 - y0))
        tangents.append(((x1 - x0) / tl, (y1 - y0) / tl))
        cx, cy = int(spline[i][0]) // CELL, int(spline[i][1]) // CELL
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                gx = cx + dx
                gy = cy + dy
                if 0 <= gx < GRID and 0 <= gy < GRID:
                    buckets[gy][gx].append(i)

    # Boost pad indices along the spline (aligned 1:1 with gameplay!)
    pad_indices = [
        (int(ns * 0.14), 0.0),    # Start straightaway power pad
        (int(ns * 0.42), -14.0),  # Coastal backstretch pad
        (int(ns * 0.72), 10.0),   # West lagoon straight pad
    ]
    pads_meta = []
    for pi, lat in pad_indices:
        px, py = spline[pi]
        tx, ty = tangents[pi]
        nx, ny = -ty, tx
        pads_meta.append([round(px + nx * lat, 1), round(py + ny * lat, 1), pi, round(lat, 1)])

    # Turquoise lagoons & outer coastal ocean corners
    lagoons = [
        (600, 560, 145, 92),   # Large central tropical lagoon!
        (955, 160, 130, 120),  # NE ocean cove
        (85, 150, 135, 125),   # NW ocean bay
        (960, 930, 120, 110),  # SE harbor cove
        (70, 920, 115, 100),   # SW bay
    ]

    # Allocate 1024x1024 indexed image
    img = bytearray(W * H)

    def hash2(x, y):
        n = (x * 374761393 + y * 668265263) & 0xFFFFFFFF
        n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
        return (n ^ (n >> 16)) & 255

    # Ordered 4x4 Bayer matrix for authentic hand-crafted 16-bit shading!
    BAYER4 = (
        ( 0,  8,  2, 10),
        (12,  4, 14,  6),
        ( 3, 11,  1,  9),
        (15,  7, 13,  5),
    )

    # Pre-stamp clean hand-crafted bush clusters & coastal boulders list (after road pass)
    # Paint pixel by pixel with crisp hand-illustrated 16-bit fills & Bayer shading
    # (ZERO noisy speckle -> dramatically richer visuals AND faster 68k RLE kernels!)
    for y in range(H):
        gy = y // CELL
        row_off = y * W
        by4 = BAYER4[y & 3]
        for x in range(W):
            bval = by4[x & 3]
            # 1) Crisp diagonal mowed grass stripes (tile-friendly, zero speckle aliasing)
            phase = (x + y) & 63
            c = 1 if phase < 32 else 0

            # Subtle organic rolling meadow bands (clean solid patches, no noisy dither)
            mw = (math.sin(x * 0.023 + y * 0.011) +
                  0.6 * math.cos(x * 0.013 - y * 0.029))
            if mw > 1.28:
                c = 3

            # 2) Lagoons & coastal bays with wet sand, rippled sand dunes,
            #    layered turquoise water, crescent wave crests & crisp foam!
            for lx, ly, rx, ry in lagoons:
                dx = (x - lx) / rx
                dy = (y - ly) / ry
                wob = 0.055 * math.sin((x + y) * 0.048) + 0.03 * math.cos((x - y) * 0.082)
                d = math.hypot(dx, dy) + wob
                if d < 0.68:
                    # Deep cobalt water with crisp horizontal wave glints
                    wv = ((y + int(2.5 * math.sin(x * 0.09))) & 15)
                    c = 7 if (wv == 0 and ((x + y * 3) & 31) < 9) else 6
                elif d < 0.75:
                    # Smooth Bayer deep->shallow coastal shelf transition
                    t = int(((d - 0.68) / 0.07) * 16)
                    c = 7 if bval < t else 6
                elif d < 0.90:
                    # Vibrant turquoise shallows with gentle whitecap ripples
                    wv = ((y + int(2.0 * math.cos(x * 0.11))) & 15)
                    c = 11 if (wv == 2 and ((x + y) & 15) < 4) else 7
                elif d < 0.955:
                    # Crisp undulating white surf foam edge
                    c = 11
                elif d < 1.005:
                    # Wet dark sand shoreline right beside foam
                    c = 15 if bval < 11 else 4
                    break
                elif d < 1.16:
                    # Hand-shaded golden beach sand with gentle wind-blown dune bands
                    dune = math.sin((x * 0.065) - (y * 0.045) + d * 4.0)
                    c = 5 if (dune > 0.45 and bval < 12) else 4
                    break
                elif d < 1.21:
                    # Soft grass-to-sand beach lip
                    t = int(((1.21 - d) / 0.05) * 16)
                    if bval < t:
                        c = 4
                        break

            # 3) Nearest spline point -> wide road, bevelled curbs, grooves, gantry shadow
            cand = buckets[gy][x // CELL]
            if cand:
                best_d2 = 1e9
                best_i = -1
                for idx in cand:
                    sx, sy = spline[idx]
                    dd = (x - sx) * (x - sx) + (y - sy) * (y - sy)
                    if dd < best_d2:
                        best_d2 = dd
                        best_i = idx
                dist = math.sqrt(best_d2)
                if dist <= ROAD_HALF_W + CURB_W + GRAVEL_W:
                    sx, sy = spline[best_i]
                    tx, ty = tangents[best_i]
                    lat = (x - sx) * (-ty) + (y - sy) * tx
                    along = arc[best_i]
                    on_start_straight = (best_i <= 40 or best_i >= ns - 18) and y > 730
                    is_start_line = on_start_straight and 330 <= x <= 362

                    if dist <= ROAD_HALF_W:
                        if is_start_line:
                            cx_b = int(x - 330) // 8
                            cy_b = int(lat + ROAD_HALF_W) // 8
                            c = 11 if ((cx_b + cy_b) & 1) == 0 else 9
                        elif dist > ROAD_HALF_W - 5.0:
                            # Crisp white track edge line with subtle curb bevel inner edge
                            c = 11
                        elif dist > ROAD_HALF_W - 8.0:
                            # Painted light concrete shoulder beside white line
                            c = 10
                        else:
                            # Clean smooth asphalt with crisp dark rubber racing grooves
                            if abs(abs(lat) - 22.0) < 8.0:
                                c = 9
                            else:
                                c = 8
                            # Overhead gantry cast shadow across start line!
                            if on_start_straight and 362 < x <= 386:
                                c = 9 if c == 8 else c
                            # Bold golden dashed racing centerline
                            if abs(lat) < 3.5 and (int(along) % 48) < 22:
                                c = 13
                            # Crisp starting grid boxes ONLY on the bottom start straight!
                            if on_start_straight:
                                for gbox in range(4):
                                    gx_c = 304 - gbox * 32
                                    glat = -26.0 if (gbox & 1) == 0 else 26.0
                                    if gx_c - 12 <= x <= gx_c + 12 and abs(lat - glat) <= 13:
                                        if abs(x - (gx_c + 12)) <= 3 or (abs(lat - glat) >= 10 and x >= gx_c - 12):
                                            c = 11

                        # Clean forward-pointing glowing cyan/gold boost chevron pads
                        for _, _, pi, plat in pads_meta:
                            ds = min(abs(best_i - pi), ns - abs(best_i - pi))
                            if ds <= 4 and abs(lat - plat) <= 22:
                                if abs(lat - plat) >= 19:
                                    c = 13  # crisp gold side rail border
                                else:
                                    # 3 wide bold chevrons pointing forward along arc length
                                    chev = int(along - abs(lat - plat) * 0.9) % 28
                                    if chev < 10:
                                        c = 14  # bright cyan chevron body
                                    elif chev < 14:
                                        c = 11  # crisp white arrow tip
                                    else:
                                        c = 6   # deep blue recessed pad background
                    elif dist <= ROAD_HALF_W + CURB_W:
                        # 3D bevelled FIA rumble curbs (crimson / white / gold + outer shadow lip!)
                        seg = int(along / 20.0) % 3
                        if dist > ROAD_HALF_W + CURB_W - 2.5:
                            c = 9
                        elif dist > ROAD_HALF_W + CURB_W - 4.5 and seg == 1:
                            c = 10
                        else:
                            c = (12, 11, 13)[seg]
                    else:
                        # Smooth sculpted sand/gravel runoff apron with raked concentric lines!
                        rake = int(dist - (ROAD_HALF_W + CURB_W))
                        if rake < 3:
                            c = 15  # crisp drop shadow beneath outer curb
                        elif (rake % 7) == 0:
                            c = 5
                        elif (rake % 7) == 3:
                            c = 15 if bval < 5 else 4
                        else:
                            c = 4

            img[row_off + x] = c

    # Paint a detailed Grandstand & Pit Apron beside Start/Finish straight!
    def rect(x0, y0, x1, y1, col):
        for yy in range(max(0, y0), min(H, y1)):
            ro = yy * W
            for xx in range(max(0, x0), min(W, x1)):
                img[ro + xx] = col

    # Hand-crafted concrete pit lane apron, garages, grandstand & crowd!
    rect(200, 944, 535, 970, 10)
    rect(200, 944, 535, 948, 11)
    # Pit bay markings & tire stacks
    for bx in range(214, 520, 34):
        rect(bx, 948, bx + 2, 970, 11)
        rect(bx + 12, 950, bx + 24, 962, 9)
        rect(bx + 14, 952, bx + 22, 960, 12)
    # Main Grandstand roof with alternating red/white canopy stripes + drop shadow
    rect(225, 1008, 512, 1018, 2)
    rect(220, 970, 510, 1010, 15)
    for xx in range(220, 510):
        col = 12 if ((xx // 16) & 1) == 0 else 11
        for yy in range(970, 1000):
            img[yy * W + xx] = col
    rect(220, 968, 510, 972, 10)
    rect(220, 1000, 510, 1008, 9)
    # Colorful spectator crowd dots along front terrace
    for xx in range(224, 506, 5):
        img[965 * W + xx] = (11, 12, 13, 14)[(xx * 7) & 3]
        img[966 * W + xx + 1] = 15

    # Secondary coastal bleachers + colorful beach umbrellas on the bay shore!
    rect(966, 370, 1014, 565, 10)
    rect(966, 370, 970, 565, 11)
    for yy in range(376, 558):
        col = 13 if ((yy // 16) & 1) == 0 else 11
        for xx in range(978, 1010):
            img[yy * W + xx] = col
    rect(1010, 374, 1016, 565, 2)

    # Detailed wooden boardwalk pier over the central lagoon with bollards & sailboat!
    rect(468, 535, 566, 588, 6)  # water cast shadow
    for yy in range(533, 583):
        for xx in range(466, 562):
            img[yy * W + xx] = 15 if (xx % 7) != 0 else 9
    rect(466, 533, 562, 537, 11)
    rect(466, 579, 562, 583, 11)
    for bx in range(474, 560, 22):
        rect(bx, 531, bx + 4, 539, 5)
        rect(bx, 577, bx + 4, 585, 5)
    # Cute top-down white sailboat moored in central lagoon!
    for dy in range(-12, 13):
        hw = max(0, int(6 * (1.0 - (dy / 13.0) ** 2)))
        for dx in range(-hw, hw + 1):
            img[(562 + dy) * W + (628 + dx)] = 15 if abs(dx) == hw else 11
    rect(622, 557, 636, 560, 12)  # crimson sail boom

    # Coastal beach umbrellas cleanly positioned on dry golden sand!
    for ux, uy, uc in [(500, 480, 12), (534, 466, 14), (692, 628, 13), (176, 260, 12), (210, 224, 14)]:
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                if dx * dx + dy * dy <= 64 and 0 <= ux + dx < W and 0 <= uy + dy < H:
                    ang_s = int((math.atan2(dy, dx) + math.pi) / (math.pi / 4))
                    img[(uy + dy) * W + (ux + dx)] = uc if (ang_s & 1) == 0 else 11

    # Hand-sculpted shaded bush clusters & wildflowers across the infield meadow
    def draw_bush(cx, cy, r):
        for dy in range(-r, r + 2):
            for dx in range(-r, r + 2):
                d = math.hypot(dx, dy)
                if 0 <= cx + dx < W and 0 <= cy + dy < H:
                    if d <= r and img[(cy + dy) * W + (cx + dx)] in (0, 1, 3):
                        if dy > r * 0.35 or dx > r * 0.35:
                            img[(cy + dy) * W + (cx + dx)] = 2
                        elif dy < -r * 0.25 and dx < -r * 0.25:
                            img[(cy + dy) * W + (cx + dx)] = 3
                        else:
                            img[(cy + dy) * W + (cx + dx)] = 0
                    elif math.hypot(dx - 2, dy - 3) <= r and img[(cy + dy) * W + (cx + dx)] in (0, 1):
                        img[(cy + dy) * W + (cx + dx)] = 2

    for _ in range(95):
        bx = rng.randint(28, W - 29)
        by = rng.randint(28, H - 29)
        if img[by * W + bx] in (0, 1):
            draw_bush(bx, by, rng.randint(6, 11))

    # Crisp dark-green oval cast shadows beneath every roadside palm spot (computed before saving!)
    # (Done after palm list generation below so shadows align 100% with the 3D palm trunks!)

    # Generate lush roadside palms & curve chevron markers outside the road!
    # Check clearance against the ENTIRE spline (not just sample k) so concave
    # bends like the S-chicane never place a tree or sign across another segment.
    def min_spline_dist(px, py):
        return min(math.hypot(px - qx, py - qy) for qx, qy in spline)

    def valid_palm_pos(px, py):
        if not (30 <= px < W - 30 and 30 <= py < H - 30):
            return False
        # Strictly outside asphalt (66) + curb (14) + gravel apron (24) = 104
        if min_spline_dist(px, py) < ROAD_HALF_W + CURB_W + GRAVEL_W + 4.0:
            return False
        # Avoid pit lane apron / main grandstand & east coastal bleachers
        if 190 <= px <= 545 and 936 <= py <= 1020:
            return False
        if 956 <= px <= 1020 and 360 <= py <= 575:
            return False
        for lx, ly, rx, ry in lagoons:
            if math.hypot((px - lx) / rx, (py - ly) / ry) < 0.90:
                return False
        return True

    palms = []
    signs = []
    palm_offset = ROAD_HALF_W + CURB_W + 32.0
    for k in range(0, ns, max(1, ns // 26)):
        sx, sy = spline[k]
        tx, ty = tangents[k]
        nx, ny = -ty, tx
        side = 1.0 if ((k // max(1, ns // 26)) & 1) == 0 else -1.0
        for s_try in (side, -side):
            px = sx + nx * s_try * palm_offset
            py = sy + ny * s_try * palm_offset
            if valid_palm_pos(px, py):
                palms.append([int(px), int(py)])
                break
    # Add curve chevron signs at sharpest bends (always strictly outside curb)
    for k in range(0, ns, max(1, ns // 18)):
        t0 = tangents[(k - 3) % ns]
        t1 = tangents[(k + 3) % ns]
        turn = t0[0] * t1[1] - t0[1] * t1[0]
        if abs(turn) > 0.24:
            sx, sy = spline[k]
            nx, ny = -t0[1], t0[0]
            out_side = -1.0 if turn > 0 else 1.0
            px = sx + nx * out_side * (ROAD_HALF_W + CURB_W + 10.0)
            py = sy + ny * out_side * (ROAD_HALF_W + CURB_W + 10.0)
            if 20 <= px < W - 20 and 20 <= py < H - 20:
                if min_spline_dist(px, py) >= ROAD_HALF_W + CURB_W + 6.0:
                    in_water = any(
                        math.hypot((px - lx) / rx, (py - ly) / ry) < 0.90
                        for lx, ly, rx, ry in lagoons
                    )
                    if not in_water:
                        signs.append([int(px), int(py)])

    # Safety assertions so no prop can ever be generated on the track again
    for ppx, ppy in palms:
        assert min_spline_dist(ppx, ppy) >= ROAD_HALF_W + CURB_W + GRAVEL_W + 2.0, (
            f"Palm too close to track: {(ppx, ppy)}"
        )
    for spx, spy in signs:
        assert min_spline_dist(spx, spy) >= ROAD_HALF_W + CURB_W + 4.0, (
            f"Sign too close to track: {(spx, spy)}"
        )

    # Stamp crisp palm drop shadows onto the grass/sand right beneath each 3D palm!
    for ppx, ppy in palms[:28]:
        for dy in range(-5, 9):
            for dx in range(-5, 14):
                if ((dx - 4) / 8.0) ** 2 + ((dy - 2) / 4.5) ** 2 <= 1.0:
                    xx, yy = ppx + dx, ppy + dy
                    if 0 <= xx < W and 0 <= yy < H:
                        cur = img[yy * W + xx]
                        if cur in (0, 1, 3):
                            img[yy * W + xx] = 2
                        elif cur in (4, 5):
                            img[yy * W + xx] = 15

    # Save exact 1024x1024 24-bit BMP + downscaled 512x512 PNG preview
    rgb_rows = []
    for y in range(H):
        ro = y * W
        rgb_rows.append([PAL_TRACK[img[ro + x]] for x in range(W)])
    write_bmp24(OUT / "track_solaris.bmp", rgb_rows)
    preview = [[rgb_rows[y][x] for x in range(0, W, 2)] for y in range(0, H, 2)]
    write_png(OUT / "track_solaris_preview.png", preview)

    meta = {
        "width": W,
        "height": H,
        "road_half_w": ROAD_HALF_W,
        "waypoints": waypoints,
        "boost_pads": pads_meta,
        "palms": palms[:28],
        "signs": signs[:16],
        "start_x": 288,
        "start_y": 845,
        "start_angle_deg": 0,
    }
    (OUT / "track_meta.json").write_text(json.dumps(meta, indent=2), encoding="ascii")
    print(f"Wrote track_solaris.bmp (1024x1024, 16 exact colors, road_w={int(ROAD_HALF_W*2)}px, "
          f"wp={len(waypoints)}, palms={len(meta['palms'])}, signs={len(meta['signs'])}, pads={len(pads_meta)})")


def build_sky():
    """Hand-illustrated 16-bit panoramic sky (256x80) with 1:1 aspect ratio on
    Genesis SSF H32, SNES Mode 7, AND Desktop — round golden sun, fluffy clouds,
    clean alpine mountains, villas, lighthouse, and shimmer-free ocean horizon.
    Strictly non-overlapping horizontal parallax bands:
      rows 0..3 (y= 0..31): clean sky bands + sculpted clouds + round golden sun (below HUD!)
      rows 4..6 (y=32..55): layered rocky coastal mountains with sunlit facets & snowcaps
      rows 7..8 (y=56..71): emerald hills, tiny palm silhouettes, villas & lighthouse
      row  9    (y=72..79): smooth turquoise ocean horizon with gentle sun reflection
    """
    W, H = 256, 80
    img = [[1] * W for _ in range(H)]
    SUN_X = 204
    SUN_Y = 23

    for y in range(H):
        for x in range(W):
            if y < 14:
                c = 1
            elif y < 25:
                c = 2
            elif y < 32:
                c = 3
            else:
                c = 4

            # Perfectly round golden sun tucked cleanly below top HUD row (y=15..31)
            if y < 32:
                dx_s = ((x - SUN_X + W // 2) % W) - W // 2
                sd = math.hypot(dx_s, y - SUN_Y)
                if sd < 5.5:
                    c = 6
                elif sd < 7.8:
                    c = 5
            img[y][x] = c

    # Sculpted multi-puff cumulus clouds strictly inside y=4..30 (clear of row 0-1 HUD)
    def paint_cloud(cx, cy, puffs):
        for px_o, py_o, rx, ry in puffs:
            for y in range(max(0, cy + py_o - ry - 1), min(31, cy + py_o + ry + 2)):
                for x in range(W):
                    dx = ((x - (cx + px_o) + W // 2) % W) - W // 2
                    if abs(dx) > rx + 1:
                        continue
                    d = (dx / rx) ** 2 + ((y - (cy + py_o)) / ry) ** 2
                    if d <= 1.0:
                        if y > cy + py_o + ry * 0.25:
                            img[y][x] = 8
                        else:
                            img[y][x] = 7

    paint_cloud(36, 22, [(-13, 2, 9, 4), (-3, -2, 11, 5), (8, -1, 10, 4), (16, 2, 8, 3)])
    paint_cloud(112, 20, [(-15, 2, 10, 4), (-4, -2, 12, 5), (7, -2, 11, 5), (17, 2, 9, 4)])
    paint_cloud(168, 25, [(-10, 2, 7, 3), (0, -1, 9, 4), (9, 2, 7, 3)])

    # Band 2 (y=32..55): Hand-illustrated jagged alpine coastal range with sunlit ridges!
    peaks = [0] * W
    ridge_off = [0] * W
    for x in range(W):
        t = x * 2.0 * math.pi / W
        p1 = 1.0 - abs(math.sin(t * 1.5 + 0.2))
        p2 = 1.0 - abs(math.sin(t * 3.5 - 0.7))
        p3 = 1.0 - abs(math.sin(t * 6.0 + 1.1))
        h_m = 13.0 * p1 + 6.5 * p2 + 2.5 * p3
        peaks[x] = max(32, min(52, int(54 - h_m)))
        ridge_off[x] = int(math.sin(t * 3.5 - 0.7) * 3.0)
    for x in range(W):
        peak = peaks[x]
        slope_r = peaks[(x + 2) % W] - peaks[(x - 2) % W]
        lit_side = slope_r < 0
        for y in range(peak, 56):
            dy_p = y - peak
            if dy_p < 3 and peak < 39:
                img[y][x] = 11
            elif dy_p < 5 and peak < 41 and lit_side:
                img[y][x] = 11
            elif lit_side and (x + dy_p + ridge_off[x]) % 11 < 6:
                img[y][x] = 10
            elif not lit_side and dy_p < 4 and peaks[(x + 1) % W] > peak:
                img[y][x] = 10
            else:
                img[y][x] = 9

    # Band 3 (y=56..71): Seamless hills + palm grove silhouettes + villas + lighthouse
    for x in range(W):
        t = x * 2.0 * math.pi / W
        for y in range(56, 72):
            img[y][x] = 9
        hill = int(66 - 6 * math.sin(t * 2.0 + 1.1) - 3 * math.cos(t * 5.0 + 0.4))
        hill = max(57, min(70, hill))
        for y in range(hill, 72):
            img[y][x] = 13 if y < hill + 3 else 12
        if x % 36 == 14 and hill <= 64:
            for py in range(hill - 4, hill):
                img[py][x] = 12
            for dx in (-2, -1, 1, 2):
                img[hill - 4][(x + dx) % W] = 13

    # Charming Mediterranean coastal villas (white walls + terracotta pitched roofs + lit windows)
    for vx, vw, vh in [(44, 10, 8), (56, 8, 11), (66, 11, 7), (174, 10, 9), (186, 9, 11)]:
        top = 72 - vh
        for y in range(top, 72):
            for x in range(vx, vx + vw):
                xx = x % W
                if y < top + 2:
                    img[y][xx] = 15
                elif x == vx or x == vx + vw - 1:
                    img[y][xx] = 8
                else:
                    img[y][xx] = 7
                if top + 3 <= y < 71 and ((x - vx) % 3 == 1) and ((y - top) % 3 == 0):
                    img[y][xx] = 6

    # Classic red/white striped lighthouse with glowing lantern!
    for y in range(58, 72):
        hw = 2 if y < 64 else 3
        for x in range(128 - hw, 128 + hw + 1):
            img[y][x] = 15 if (y in (58, 62, 66, 70)) else 7
    img[57][128] = 6
    img[57][127] = 5
    img[57][129] = 5
    img[56][128] = 5

    # Band 4 (y=72..79): Clean calm turquoise ocean horizon with soft sun reflection
    for y in range(72, 80):
        for x in range(W):
            dx_sun = abs(((x - SUN_X + W // 2) % W) - W // 2)
            if y == 72:
                img[y][x] = 4 if dx_sun < 12 else 2
            elif dx_sun < (10 + (y - 72)) and ((y & 1) == 0) and (dx_sun % 3) != 1:
                img[y][x] = 5
            elif (y == 75 or y == 78) and ((x + y * 9) % 24) < 5:
                img[y][x] = 7
            else:
                img[y][x] = 14 if (y & 1) == 0 else 9

    rgb_rows = [[PAL_SKY[v] for v in row] for row in img]
    write_bmp24(OUT / "sky_solaris.bmp", rgb_rows)
    write_png(OUT / "sky_solaris_preview.png", rgb_rows)
    print("Wrote sky_solaris.bmp (256x80, 15 exact colors, 1:1 H32/SNES/Desktop parallax bands)")


def build_kart(size, body_col, trim_col, visor_col, filename):
    """Draw sleek low-slung rear-view Grand Prix kart/F1 racer with wide curved
    slick tires, diffuser, glowing brake lights, sidepods, wing & round helmet."""
    w = h = size
    img = [[0] * w for _ in range(h)]

    def px(x, y, c):
        if 0 <= x < w and 0 <= y < h:
            img[y][x] = c

    def rbox(x0, y0, x1, y1, c):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                px(x, y, c)

    def ellipse(cx, cy, rx, ry, c):
        for y in range(int(cy - ry - 1), int(cy + ry + 2)):
            for x in range(int(cx - rx - 1), int(cx + rx + 2)):
                if ((x - cx) / max(0.5, rx)) ** 2 + ((y - cy) / max(0.5, ry)) ** 2 <= 1.0:
                    px(x, y, c)

    s = size / 32.0
    def S(v): return int(round(v * s))

    # Wide rounded rear slick tires with rubber tread sheen
    for x0, x1 in ((S(1), S(8)), (S(23), S(30))):
        rbox(x0, S(18), x1, S(28), 1)
        rbox(x0 + 1, S(19), x1 - 1, S(27), 2)
        if size >= 24:
            rbox(x0 + 2, S(20), x1 - 2, S(22), 3)
            px(x0 + 2, S(24), 1)
            px(x1 - 2, S(24), 1)
        else:
            px(x0 + 1, S(20), 3)

    # Low sculpted rear axle + twin metallic exhausts + central LED rain light
    rbox(S(7), S(23), S(24), S(27), 1)
    rbox(S(8), S(24), S(23), S(26), 2)
    rbox(S(10), S(24), S(12), S(26), 3)
    rbox(S(19), S(24), S(21), S(26), 3)
    px(S(11), S(25), 1)
    px(S(20), S(25), 1)
    rbox(S(15), S(24), S(16), S(25), 6)  # bright brake/rain light!

    # Sculpted curved sidepods & engine cover
    ellipse(15.5 * s, 21.0 * s, 8.5 * s, 4.0 * s, 1)
    ellipse(15.5 * s, 20.5 * s, 7.6 * s, 3.3 * s, body_col)
    rbox(S(13), S(18), S(18), S(22), trim_col)
    rbox(S(15), S(17), S(16), S(22), 4)

    # Wide aerodynamic rear wing with vertical endplates
    rbox(S(4), S(14), S(27), S(17), 1)
    rbox(S(5), S(15), S(26), S(16), body_col)
    rbox(S(6), S(15), S(25), S(15), 4)
    rbox(S(4), S(13), S(6), S(19), 1)
    rbox(S(5), S(14), S(5), S(18), trim_col)
    rbox(S(25), S(13), S(27), S(19), 1)
    rbox(S(26), S(14), S(26), S(18), trim_col)

    # Driver shoulders inside cockpit
    ellipse(15.5 * s, 13.5 * s, 5.2 * s, 2.6 * s, 1)
    ellipse(15.5 * s, 13.2 * s, 4.2 * s, 1.9 * s, body_col)

    # Sleek rounded racing helmet (no boxy stack!)
    ellipse(15.5 * s, 9.5 * s, 4.6 * s, 4.4 * s, 1)
    ellipse(15.5 * s, 9.2 * s, 3.7 * s, 3.5 * s, visor_col)
    ellipse(15.0 * s, 7.6 * s, 2.2 * s, 1.1 * s, 4)  # top specular sheen
    if size >= 24:
        rbox(S(15), S(6), S(16), S(12), trim_col)
        rbox(S(13), S(11), S(18), S(11), 2)  # rear helmet neck collar

    # Grounded tire contact shadow right beneath rear wheels (y_img = 29..30)
    if size >= 24:
        for sx_p in range(S(2), S(30)):
            if (sx_p & 1) == 0:
                px(sx_p, S(29), 1)
            if S(4) <= sx_p <= S(27) and (sx_p & 1) == 1:
                px(sx_p, S(30), 1)
    else:
        for sx_p in range(S(2), S(30), 2):
            px(sx_p, S(29), 1)

    rgb_rows = [[PAL_SPR[v] for v in row] for row in img]
    write_bmp24(OUT / filename, rgb_rows)


def build_palm(size, filename):
    w = h = size
    img = [[0] * w for _ in range(h)]
    cx = w // 2
    for y in range(h // 3, h):
        t = (y - h // 3) / max(1, h - h // 3)
        tx = int(cx + math.sin(t * 1.35) * (w * 0.08))
        rw = max(1, int(w * (0.07 + 0.05 * t)))
        for x in range(tx - rw, tx + rw + 1):
            if 0 <= x < w:
                img[y][x] = 1 if (x == tx - rw or x == tx + rw) else (13 if ((y // max(1, h // 10)) & 1) else 14)
    cy = h // 3
    for ang in (-2.75, -2.15, -1.5, -0.9, -0.35, 0.25, 2.95):
        length = w * 0.46
        for s in range(int(length)):
            t = s / length
            fx = int(cx + math.cos(ang) * s)
            fy = int(cy + math.sin(ang) * s * 0.55 + t * t * (h * 0.28))
            for dy in range(-1, 2):
                if 0 <= fx < w and 0 <= fy + dy < h:
                    img[fy + dy][fx] = 11 if dy < 0 else (10 if dy == 0 else 15)
    # Coconuts
    if size >= 24:
        for dx, dy in [(-2, 1), (1, 1), (0, 2)]:
            img[cy + dy][cx + dx] = 13
    write_bmp24(OUT / filename, [[PAL_SPR[v] for v in row] for row in img])


def build_sign(filename):
    w = h = 16
    img = [[0] * w for _ in range(h)]
    for y in range(9, 16):
        img[y][7] = 1
        img[y][8] = 3
    for y in range(1, 10):
        for x in range(1, 15):
            if y in (1, 9) or x in (1, 14):
                img[y][x] = 1
            else:
                img[y][x] = 5 if ((x + abs(y - 5)) // 3) & 1 else 4
    write_bmp24(OUT / filename, [[PAL_SPR[v] for v in row] for row in img])


def build_flame(filename):
    w = h = 16
    img = [[0] * w for _ in range(h)]
    for y in range(h):
        for x in range(w):
            d = math.hypot((x - 7.5) / 5.5, (y - 7.5) / 6.5)
            if d < 0.45:
                img[y][x] = 4
            elif d < 0.72:
                img[y][x] = 7
            elif d < 0.95:
                img[y][x] = 6
    write_bmp24(OUT / filename, [[PAL_SPR[v] for v in row] for row in img])


def main():
    build_track()
    build_sky()
    build_kart(32, 5, 7, 4, "kart_player.bmp")
    build_kart(32, 8, 9, 4, "kart_ai1.bmp")
    build_kart(32, 10, 11, 7, "kart_ai2.bmp")
    build_kart(32, 12, 4, 7, "kart_ai3.bmp")
    build_kart(16, 8, 9, 4, "kart_ai1_s.bmp")
    build_kart(16, 10, 11, 7, "kart_ai2_s.bmp")
    build_kart(16, 12, 4, 7, "kart_ai3_s.bmp")
    build_palm(32, "palm_l.bmp")
    build_palm(16, "palm_s.bmp")
    build_sign("sign_turn.bmp")
    build_flame("flame.bmp")
    print("All Solaris GP assets generated cleanly in", OUT)


if __name__ == "__main__":
    main()
