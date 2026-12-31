#!/usr/bin/env python3
"""Generate crisp pixel-art sprites, dual 320x88 parallax strips, Tiled levels,
and stereo WAV PCM audio for HYPERION CORE 64-BIT (all 8 64-bit Macondo ports).
"""
from __future__ import annotations

import json
import math
import random
import struct
import wave
import zlib
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / 'assets'
ASSETS.mkdir(parents=True, exist_ok=True)


# --- Minimal pure-Python PNG / BMP writers (no external deps required) -------
def write_bmp_24(path: Path, pixels: list[list[tuple[int, int, int]]]) -> None:
    """Write a 24-bit uncompressed BMP (RGB(0,0,0) = transparent colorkey)."""
    h = len(pixels)
    w = len(pixels[0])
    row_pad = (4 - (w * 3) % 4) % 4
    img_size = (w * 3 + row_pad) * h
    header = struct.pack('<2sIHHI', b'BM', 54 + img_size, 0, 0, 54)
    dib = struct.pack('<IIIHHIIIIII', 40, w, h, 1, 24, 0, img_size, 2835, 2835, 0, 0)
    body = bytearray()
    for y in range(h - 1, -1, -1):
        for x in range(w):
            r, g, b = pixels[y][x]
            body.extend((b, g, r))
        body.extend(b'\x00' * row_pad)
    path.write_bytes(header + dib + bytes(body))


def write_png_rgba(path: Path, pixels: list[list[tuple[int, int, int, int]]]) -> None:
    """Write a 32-bit RGBA PNG."""
    h = len(pixels)
    w = len(pixels[0])
    raw = bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            r, g, b, a = pixels[y][x]
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', crc)

    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    data = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    path.write_bytes(data)


def blank_rgb(w: int, h: int) -> list[list[tuple[int, int, int, int]]]:
    return [[(0, 0, 0, 0) for _ in range(w)] for _ in range(h)]


def write_sprite_png(path: Path, grid) -> None:
    rgba = [
        [(c[0], c[1], c[2], 255) if (len(c) == 3 and c != (0, 0, 0))
         else ((0, 0, 0, 0) if len(c) == 3 else c) for c in row]
        for row in grid
    ]
    write_png_rgba(path.with_suffix('.png'), rgba)


def blank_rgba(w: int, h: int, fill=(0, 0, 0, 0)) -> list[list[tuple[int, int, int, int]]]:
    return [[fill for _ in range(w)] for _ in range(h)]


def plot_rect(grid, x0: int, y0: int, w: int, h: int, color) -> None:
    gh = len(grid)
    gw = len(grid[0])
    for y in range(max(0, y0), min(gh, y0 + h)):
        for x in range(max(0, x0), min(gw, x0 + w)):
            grid[y][x] = color


def plot_disc(grid, cx: float, cy: float, r: float, color) -> None:
    gh = len(grid)
    gw = len(grid[0])
    r2 = r * r
    for y in range(max(0, int(cy - r - 1)), min(gh, int(cy + r + 2))):
        for x in range(max(0, int(cx - r - 1)), min(gw, int(cx + r + 2))):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                grid[y][x] = color


def sprite_from_ascii(path: Path, rows: list[str], palette: dict[str, tuple[int, int, int]]) -> None:
    """Write a 16x16 RGBA PNG sprite where '.' is fully transparent (alpha=0)."""
    grid = [
        [(0, 0, 0, 0) if ch == '.' else (*palette[ch], 255) for ch in row]
        for row in rows
    ]
    assert len(grid) == 16 and len(grid[0]) == 16, f'{path.name} must be 16x16'
    write_png_rgba(path.with_suffix('.png'), grid)


# --- Sprites (16x16 BMP, pure black = transparent) ---------------------------
def make_sprites() -> None:
    # Hyperion Pilot (armored cobalt/white suit, bright cyan visor, gold jet)
    p_pal = {
        '.': (0, 0, 0),
        'W': (236, 244, 255),
        'S': (146, 176, 212),
        'B': (56, 102, 184),
        'D': (28, 48, 96),
        'C': (48, 240, 255),
        'K': (18, 178, 212),
        'G': (255, 214, 68),
        'O': (255, 118, 32),
        'R': (255, 58, 72),
    }
    sprite_from_ascii(ASSETS / 'player_idle.bmp', [
        '.....BBBBBB.....',
        '....BWWWWWWB....',
        '....BWCCCCCCB...',
        '....BWKKKKKKB...',
        '.....BWWWWWB....',
        '....DSSWWWWSD...',
        '...G.SSBBBBSS...',
        '..OG.WWBBBBWW...',
        '...G.DWBBBBWD...',
        '.....DWSSSWWD...',
        '.....DWW..WWD...',
        '.....DWW..WWD...',
        '.....DSS..SSD...',
        '....DBBB..BBBD..',
        '....DDDD..DDDD..',
        '................',
    ], p_pal)

    sprite_from_ascii(ASSETS / 'player_boost.bmp', [
        '.....BBBBBB.....',
        '....BWWWWWWB....',
        '....BWCCCCCCB...',
        '....BWKKKKKKB...',
        '.....BWWWWWB....',
        '...DDSSWWWWSD...',
        '..OGGSSBBBBSSC..',
        '.OOGGWWBBBBWWC..',
        '..OGGDWBBBBWD...',
        '.....DWSSSWWD...',
        '....DWW....WWD..',
        '...DWW......WWD.',
        '...DSS......SSD.',
        '..DBBB......BBBD',
        '..DDDD......DDDD',
        '................',
    ], p_pal)

    sprite_from_ascii(ASSETS / 'player_jump.bmp', [
        '.....BBBBBB.....',
        '....BWWWWWWB....',
        '....BWCCCCCCB...',
        '....BWKKKKKKB...',
        '.....BWWWWWB....',
        '....DSSWWWWSD...',
        '...DDSSBBBBSS...',
        '....GWWBBBBWW...',
        '...OGDWBBBBWD...',
        '..OOGDWSSSWWD...',
        '...OG.DWW.WWD...',
        '......DSS..SSD..',
        '.....DBBB..BBBD.',
        '.....O.DD...DD..',
        '....G...........',
        '................',
    ], p_pal)

    # Armored Walker mech (titanium/crimson)
    w_pal = {
        '.': (0, 0, 0),
        'M': (182, 192, 210),
        'D': (78, 86, 108),
        'K': (38, 44, 60),
        'R': (255, 62, 82),
        'O': (255, 168, 52),
        'W': (242, 246, 255),
    }
    sprite_from_ascii(ASSETS / 'walker1.bmp', [
        '................',
        '....KKKKKKKK....',
        '...KMMMMMMMMK...',
        '..KMMRRRRRMMMK..',
        '..KMRRWWORRMKK..',
        '..KMMMMMMMMMMK..',
        '..KDDDDDDDDDDK..',
        '.KDDMMDDDDMMDDK.',
        '.KK.KDD..DDK.KK.',
        '....KDD..DDK....',
        '....KMM..MMK....',
        '...KDDK..KDDK...',
        '...KDDK..KDDK...',
        '..KMMMK..KMMMK..',
        '..KKKKK..KKKKK..',
        '................',
    ], w_pal)

    sprite_from_ascii(ASSETS / 'walker2.bmp', [
        '................',
        '....KKKKKKKK....',
        '...KMMMMMMMMK...',
        '..KMMRRRRRMMMK..',
        '..KMRROWWRRMKK..',
        '..KMMMMMMMMMMK..',
        '..KDDDDDDDDDDK..',
        '.KDDMMDDDDMMDDK.',
        '.KK..KDD.DDK.KK.',
        '.....KDD.DDK....',
        '....KMM...MMK...',
        '...KDDK...KDDK..',
        '..KDDK.....KDDK.',
        '..KMMMK...KMMMK.',
        '..KKKKK...KKKKK.',
        '................',
    ], w_pal)

    # Aerial Interceptor drone (crimson/violet wings + plasma eye)
    d_pal = {
        '.': (0, 0, 0),
        'R': (238, 48, 92),
        'D': (120, 22, 56),
        'V': (176, 84, 244),
        'M': (194, 208, 228),
        'C': (72, 244, 255),
        'W': (255, 248, 232),
        'K': (34, 18, 46),
    }
    sprite_from_ascii(ASSETS / 'interceptor1.bmp', [
        '................',
        '.....KK..KK.....',
        '...KKRRKKRRKK...',
        '..KRRRRRRRRRRK..',
        '.KRRDDDDDDDDRRK.',
        'KRRDMVCCCCVMDRRK',
        'KRRDMCWWWWCMDRRK',
        '.KRRDMVCCCCVMDR.',
        '..KRRDDDDDDDDRK.',
        '...KKVVKKVVKK...',
        '....KVV..VVK....',
        '.....KK..KK.....',
        '................',
        '................',
        '................',
        '................',
    ], d_pal)

    sprite_from_ascii(ASSETS / 'interceptor2.bmp', [
        '................',
        '................',
        '.....KK..KK.....',
        '..KKKRRKKRRKKK..',
        '.KRRRRDDDDDRRRK.',
        'KRRDMVCCCCVMDRRK',
        'KRRDMCWWWWCMDRRK',
        '.KRRDMVCCCCVMDR.',
        '..KKRDDVVDDDRKK.',
        '....KVV..VVK....',
        '...KVK....KVK...',
        '...KK......KK...',
        '................',
        '................',
        '................',
        '................',
    ], d_pal)

    # Hyperion Energy Cell pickup (emerald + gold rotating core)
    c_pal = {
        '.': (0, 0, 0),
        'G': (48, 236, 152),
        'D': (18, 128, 86),
        'Y': (255, 228, 84),
        'W': (248, 255, 246),
        'C': (84, 246, 255),
    }
    sprite_from_ascii(ASSETS / 'cell0.bmp', [
        '................',
        '......YYYY......',
        '.....YGGGGY.....',
        '....YGWWWWGY....',
        '...YGWCCCCWGY...',
        '..YGGCWGGWCGGY..',
        '..YGGCWGGWCGGY..',
        '...YGWCCCCWGY...',
        '....YGWWWWGY....',
        '.....YGGGGY.....',
        '......YDDY......',
        '.......YY.......',
        '................',
        '................',
        '................',
        '................',
    ], c_pal)

    sprite_from_ascii(ASSETS / 'cell1.bmp', [
        '................',
        '.......YY.......',
        '......YGGY......',
        '.....YGWGGY.....',
        '....YGWCWGGY....',
        '....YGCWWCGY....',
        '....YGWCWGGY....',
        '.....YGWGGY.....',
        '......YGGY......',
        '.......DD.......',
        '.......YY.......',
        '................',
        '................',
        '................',
        '................',
        '................',
    ], c_pal)

    # Player twin plasma bolt
    bp = blank_rgb(16, 16)
    plot_rect(bp, 2, 5, 11, 2, (42, 236, 255))
    plot_rect(bp, 4, 5, 8, 2, (238, 255, 255))
    plot_rect(bp, 2, 9, 11, 2, (42, 236, 255))
    plot_rect(bp, 4, 9, 8, 2, (238, 255, 255))
    plot_rect(bp, 10, 6, 4, 4, (132, 252, 255))
    plot_rect(bp, 12, 7, 2, 2, (255, 255, 255))
    write_sprite_png(ASSETS / 'bullet_p.png', bp)

    # Enemy plasma orb
    be = blank_rgb(16, 16)
    plot_disc(be, 7.5, 7.5, 5.2, (196, 26, 98))
    plot_disc(be, 7.5, 7.5, 3.8, (255, 72, 164))
    plot_disc(be, 7.5, 7.5, 2.0, (255, 244, 212))
    write_sprite_png(ASSETS / 'bullet_e.png', be)

    # Spark / burst & ambient ember
    s0 = blank_rgb(16, 16)
    plot_disc(s0, 7.5, 7.5, 6.0, (255, 118, 24))
    plot_disc(s0, 7.5, 7.5, 4.0, (255, 224, 72))
    plot_disc(s0, 7.5, 7.5, 2.0, (255, 255, 246))
    for ox, oy in ((1, 1), (14, 2), (2, 14), (13, 13)):
        plot_rect(s0, ox, oy, 2, 2, (255, 210, 96))
    write_sprite_png(ASSETS / 'spark0.png', s0)

    s1 = blank_rgb(16, 16)
    plot_disc(s1, 7.5, 7.5, 2.5, (255, 180, 62))
    plot_rect(s1, 7, 7, 2, 2, (255, 248, 210))
    write_sprite_png(ASSETS / 'spark1.png', s1)

    # Boss Core weak point (mounted on BG-baked HYPERION COLOSSUS)
    bc = blank_rgb(16, 16)
    plot_disc(bc, 7.5, 7.5, 7.4, (72, 18, 86))
    plot_disc(bc, 7.5, 7.5, 6.2, (230, 36, 92))
    plot_disc(bc, 7.5, 7.5, 4.2, (255, 146, 52))
    plot_disc(bc, 7.5, 7.5, 2.3, (255, 250, 226))
    plot_rect(bc, 7, 3, 2, 10, (124, 16, 48))
    plot_rect(bc, 7, 6, 2, 4, (255, 255, 255))
    write_sprite_png(ASSETS / 'boss_core.png', bc)


# --- Dual Parallax Background Strips (320x96 RGBA PNG) -----------------------
# Deliberately 96 px tall (= 6 tile rows) so draw_parallax(scroll_x) meets
# row 6 (y=96) seamlessly with ZERO gap and never overlaps foreground tiles!
def make_parallax() -> None:
    w, h = 320, 96
    rng = random.Random(6464)

    # Layer 1 (far, 1/4x scroll): cosmic indigo gradient + nebula + ringed planet
    far = blank_rgba(w, h, (10, 14, 34, 255))
    for y in range(h):
        t = y / (h - 1)
        r = int(8 + 30 * (t ** 1.6))
        g = int(12 + 20 * (t ** 1.4))
        b = int(32 + 56 * t)
        for x in range(w):
            # Subtle horizontal nebula wave
            wave_v = math.sin(x * 2 * math.pi / w + y * 0.09) * 0.5 + 0.5
            glow = max(0.0, 1.0 - abs(y - 54) / 28.0) * wave_v
            nr = min(255, int(r + glow * 44))
            ng = min(255, int(g + glow * 18))
            nb = min(255, int(b + glow * 58))
            far[y][x] = (nr, ng, nb, 255)

    # Crisp starfield
    for _ in range(72):
        sx = rng.randrange(w)
        sy = rng.randrange(h - 12)
        br = rng.choice([(190, 224, 255, 255), (255, 240, 200, 255), (120, 198, 255, 255), (255, 255, 255, 255)])
        far[sy][sx] = br
        if rng.random() < 0.18 and sx + 1 < w:
            far[sy][sx + 1] = (140, 178, 220, 255)

    # Twin ringed Hyperion exoplanet (seamless away from x=0/319)
    px, py, pr = 228.0, 42.0, 21.0
    for y in range(h):
        for x in range(w):
            dx = x - px
            dy = y - py
            dist = math.hypot(dx, dy)
            # Back ring band
            rx = dx * math.cos(0.28) + dy * math.sin(0.28)
            ry = -dx * math.sin(0.28) + dy * math.cos(0.28)
            ring_d = math.hypot(rx * 0.52, ry * 2.4)
            if 18.0 <= ring_d <= 24.0 and dy < 2:
                far[y][x] = (118, 176, 228, 255) if ring_d < 21.0 else (186, 148, 232, 255)
            # Planet body (lit from upper-left)
            if dist <= pr:
                nx = dx / pr
                ny = dy / pr
                nz = math.sqrt(max(0.0, 1.0 - nx * nx - ny * ny))
                shade = max(0.18, min(1.0, nx * -0.55 + ny * -0.45 + nz * 0.72))
                band = 0.85 + 0.15 * math.sin(ny * 10.0)
                cr = min(255, int((52 + 120 * shade) * band))
                cg = min(255, int((112 + 118 * shade) * band))
                cb = min(255, int((176 + 74 * shade) * band))
                far[y][x] = (cr, cg, cb, 255)
            # Front ring arc
            if 18.0 <= ring_d <= 24.0 and dy >= 2:
                far[y][x] = (146, 218, 255, 255) if ring_d < 21.0 else (238, 176, 255, 255)

    # Small moon
    plot_disc(far, 78, 30, 6.5, (148, 162, 198, 255))
    plot_disc(far, 76, 28, 4.2, (214, 224, 248, 255))
    write_png_rgba(ASSETS / 'sky_far.png', far)

    # Layer 0 (mid, 1/2x scroll): transparent sky with orbital spires & towers
    mid = blank_rgba(w, h, (0, 0, 0, 0))
    # Distant silhouette ridge (y=68..87)
    for x in range(w):
        ridge_y = int(71 - 7 * math.sin(x * 2 * math.pi / 160.0) - 4 * math.cos(x * 2 * math.pi / 64.0))
        for y in range(ridge_y, h):
            c = (24, 30, 62, 255) if y < ridge_y + 2 else (14, 18, 42, 255)
            mid[y][x] = c

    # Orbital spire towers (tileable across 320px)
    spires = [
        (16, 24, 30),
        (56, 18, 44),
        (98, 28, 26),
        (146, 20, 38),
        (192, 32, 34),
        (244, 18, 48),
        (280, 26, 36),
    ]
    for sx, sw, top_y in spires:
        plot_rect(mid, sx, top_y, sw, h - top_y, (24, 34, 68, 255))
        plot_rect(mid, sx + 1, top_y + 1, sw - 2, h - top_y - 1, (34, 48, 88, 255))
        # Highlight edge
        plot_rect(mid, sx + 1, top_y + 1, 2, h - top_y - 1, (58, 86, 138, 255))
        # Antenna mast & beacon
        mx = sx + sw // 2
        plot_rect(mid, mx, max(6, top_y - 10), 2, 10, (74, 98, 148, 255))
        beacon = (255, 194, 72, 255) if (sx % 4 == 0) else (62, 232, 255, 255)
        plot_rect(mid, mx, max(5, top_y - 11), 2, 2, beacon)
        # Lit window rows
        for wy in range(top_y + 5, h - 8, 6):
            for wx in range(sx + 4, sx + sw - 4, 5):
                if ((wx + wy) % 3) != 0:
                    mid[wy][wx] = (84, 212, 244, 255) if (wx % 2 == 0) else (255, 198, 92, 255)
                    mid[wy + 1][wx] = (46, 136, 184, 255) if (wx % 2 == 0) else (196, 128, 48, 255)

    # Bottom glowing conduit horizon line
    for x in range(w):
        mid[h - 2][x] = (42, 182, 224, 255)
        mid[h - 1][x] = (18, 64, 112, 255)
    write_png_rgba(ASSETS / 'sky_mid.png', mid)


# --- Tileset (16 tiles x 16x16 = 256x16 RGBA PNG) + Tiled Maps --------------
def make_tiles_and_maps() -> None:
    tile_count = 16
    tw, th = 16, 16
    sheet = blank_rgba(tile_count * tw, th, (0, 0, 0, 0))

    def put_tile(gid_0based: int, fn):
        ox = gid_0based * tw
        for y in range(th):
            for x in range(tw):
                sheet[y][ox + x] = fn(x, y)

    # Tile 1 (idx 0): Main Orbital Deck floor (brushed steel + cyan top rail)
    def t_deck(x, y):
        if y == 0:
            return (112, 244, 255, 255)
        if y == 1:
            return (46, 166, 212, 255)
        if y == 2:
            return (174, 188, 212, 255)
        if y == 15 or x == 0:
            return (36, 44, 68, 255)
        if y % 4 == 0:
            return (64, 78, 108, 255)
        return (96, 110, 142, 255) if ((x + y) % 7) else (120, 134, 166, 255)

    # Tile 2 (idx 1): Deep hull girder block
    def t_hull(x, y):
        if x in (0, 15) or y in (0, 15):
            return (26, 32, 52, 255)
        if (x in (2, 13) and y in (2, 13)):
            return (132, 148, 178, 255)
        if x == y or x + y == 15:
            return (48, 60, 88, 255)
        return (62, 74, 104, 255)

    # Tile 3 (idx 2): Hazard chevron platform (elevated ledges)
    def t_hazard(x, y):
        if y == 0:
            return (255, 234, 118, 255)
        if y < 4:
            return (248, 188, 44, 255) if ((x + y) // 4) % 2 == 0 else (34, 38, 52, 255)
        if y == 15:
            return (22, 28, 42, 255)
        return (84, 96, 126, 255) if y < 12 else (48, 58, 82, 255)

    # Tile 4 (idx 3): Cyan conduit pipe (decorative/solid column)
    def t_conduit(x, y):
        if x in (0, 15):
            return (24, 34, 58, 255)
        if 6 <= x <= 9:
            return (138, 248, 255, 255) if (y % 4 != 0) else (48, 176, 218, 255)
        return (56, 72, 106, 255)

    # Tile 5 (idx 4): Sanctum crimson bulkhead (Sector 2 armor)
    def t_sanctum(x, y):
        if x in (0, 15) or y in (0, 15):
            return (36, 16, 32, 255)
        if y == 1:
            return (164, 56, 92, 255)
        if y == 8:
            return (92, 26, 52, 255)
        return (76, 34, 58, 255) if ((x // 4 + y // 4) % 2 == 0) else (62, 26, 48, 255)

    # Tile 6 (idx 5): Colossus hull plating (bright metallic armor)
    def t_boss_armor(x, y):
        if x in (0, 15) or y in (0, 15):
            return (28, 18, 38, 255)
        if y in (2, 13):
            return (214, 194, 224, 255)
        return (126, 86, 138, 255) if ((x + y) % 5 != 0) else (164, 118, 176, 255)

    # Tile 7 (idx 6): Colossus energy vent (glowing magenta/gold)
    def t_boss_vent(x, y):
        if x in (0, 15) or y in (0, 15):
            return (42, 14, 48, 255)
        if y % 3 == 0:
            return (255, 192, 72, 255)
        if y % 3 == 1:
            return (255, 68, 128, 255)
        return (94, 22, 58, 255)

    # Tile 8 (idx 7): DESTRUCTIBLE Hyperion Energy Cell block (tile_id == 8!)
    def t_breakable(x, y):
        if x in (0, 15) or y in (0, 15):
            return (24, 118, 96, 255)
        if x in (1, 14) or y in (1, 14):
            return (82, 252, 186, 255)
        if 5 <= x <= 10 and 5 <= y <= 10:
            return (255, 246, 142, 255) if (x in (7, 8) or y in (7, 8)) else (42, 232, 255, 255)
        if (x + y) % 4 == 0:
            return (54, 214, 168, 255)
        return (26, 154, 134, 255)

    # Tile 9 (idx 8): Colossus claw / visor frame (decorative red trim)
    def t_boss_trim(x, y):
        if x in (0, 15) or y in (0, 15):
            return (20, 10, 26, 255)
        return (222, 52, 92, 255) if (x + y) < 16 else (126, 22, 54, 255)

    # Tile 10 (idx 9): Cosmic orbital deck backdrop wall (non-solid dark indigo)
    # Fills empty rows 6..12 so consoles never expose default daytime sky blue!
    def t_bg_s1(x, y):
        if x == 0 or y == 0:
            return (16, 22, 46, 255)
        if x == 8 and (y % 4 == 0):
            return (24, 34, 68, 255)
        if ((x * 7 + y * 13) % 59) == 0:
            return (46, 62, 108, 255)
        return (10, 14, 32, 255)

    # Tile 11 (idx 10): Sanctum dark crimson bulkhead backdrop wall (non-solid)
    def t_bg_s2(x, y):
        if x == 0 or y == 0:
            return (28, 12, 26, 255)
        if y == 8:
            return (36, 16, 34, 255)
        if ((x * 11 + y * 17) % 67) == 0:
            return (68, 24, 52, 255)
        return (14, 8, 22, 255)

    put_tile(0, t_deck)
    put_tile(1, t_hull)
    put_tile(2, t_hazard)
    put_tile(3, t_conduit)
    put_tile(4, t_sanctum)
    put_tile(5, t_boss_armor)
    put_tile(6, t_boss_vent)
    put_tile(7, t_breakable)
    put_tile(8, t_boss_trim)
    put_tile(9, t_bg_s1)
    put_tile(10, t_bg_s2)
    write_png_rgba(ASSETS / 'tiles.png', sheet)

    # Tileset descriptor (tiles.tsj)
    tsj = {
        'columns': tile_count,
        'image': 'tiles.png',
        'imageheight': th,
        'imagewidth': tile_count * tw,
        'margin': 0,
        'name': 'hyperion_tiles',
        'spacing': 0,
        'tilecount': tile_count,
        'tileheight': th,
        'tilewidth': tw,
        'type': 'tileset',
        'version': '1.10',
        'tiles': [
            {'id': 0, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 1, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 2, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 3, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 4, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 5, 'properties': [{'name': 'solid', 'type': 'bool', 'value': False}]},
            {'id': 6, 'properties': [{'name': 'solid', 'type': 'bool', 'value': False}]},
            {'id': 7, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]},
            {'id': 8, 'properties': [{'name': 'solid', 'type': 'bool', 'value': False}]},
            {'id': 9, 'properties': [{'name': 'solid', 'type': 'bool', 'value': False}]},
            {'id': 10, 'properties': [{'name': 'solid', 'type': 'bool', 'value': False}]},
        ],
    }
    (ASSETS / 'tiles.tsj').write_text(json.dumps(tsj, indent=2) + '\n', encoding='utf-8')

    def write_map(filename: str, grid: list[list[int]]) -> None:
        h = len(grid)
        w = len(grid[0])
        flat = [cell for row in grid for cell in row]
        data = {
            'compressionlevel': -1,
            'height': h,
            'infinite': False,
            'layers': [{
                'data': flat,
                'height': h,
                'id': 1,
                'name': 'Ground',
                'opacity': 1,
                'type': 'tilelayer',
                'visible': True,
                'width': w,
                'x': 0,
                'y': 0,
            }],
            'nextlayerid': 2,
            'nextobjectid': 1,
            'orientation': 'orthogonal',
            'renderorder': 'right-down',
            'tiledversion': '1.10.2',
            'tileheight': 16,
            'tilesets': [{'firstgid': 1, 'source': 'tiles.tsj'}],
            'tilewidth': 16,
            'type': 'map',
            'version': '1.10',
            'width': w,
        }
        (ASSETS / filename).write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')

    # Sector 1: Orbital Deck (40x15 = 640x240)
    # Rows 0..5 (y=0..95) intentionally empty so dual parallax (88px) never overlaps tiles!
    # Rows 6..12 filled with non-solid dark cosmic wall tile 10 (no daytime sky blue!).
    s1 = [[(10 if 6 <= y <= 12 else 0) for _ in range(40)] for y in range(15)]
    for x in range(40):
        s1[13][x] = 1
        s1[14][x] = 2
    # Elevated hazard platforms
    for x in range(6, 11):
        s1[10][x] = 3
    for x in range(14, 19):
        s1[9][x] = 3
    for x in range(23, 28):
        s1[10][x] = 3
    for x in range(31, 35):
        s1[9][x] = 3
    # Destructible Hyperion Energy Cell blocks (tile 8 -> destroyed via map_set!)
    for (bx, by) in ((10, 12), (10, 11), (17, 12), (22, 12), (22, 11), (27, 9), (30, 12), (34, 12)):
        s1[by][bx] = 8
    # Decorative exit conduit gate at x=39
    s1[10][39] = 4
    s1[11][39] = 4
    s1[12][39] = 4
    write_map('sector1.json', s1)

    # Sector 2: Core Sanctum with BG-baked HYPERION COLOSSUS (0 sprite slots for hull!)
    s2 = [[(11 if 6 <= y <= 12 else 0) for _ in range(40)] for y in range(15)]
    for x in range(40):
        s2[13][x] = 5
        s2[14][x] = 2
    # Side battle ledges (all at y >= 96)
    for x in range(5, 9):
        s2[10][x] = 3
    for x in range(13, 18):
        s2[9][x] = 3
    for x in range(22, 26):
        s2[10][x] = 3
    # Cover energy blocks (destructible!)
    for (bx, by) in ((11, 12), (19, 12), (21, 12)):
        s2[by][bx] = 8
    # Monumental Hyperion Colossus baked into tiles (cols 30..38, rows 6..12)
    # Non-solid decorative hull tiles (6, 7, 9) so player can fire at BossCore!
    for x in range(31, 39):
        s2[6][x] = 6
        s2[12][x] = 6
    for y in range(7, 12):
        s2[y][31] = 9 if y in (7, 11) else 6
        s2[y][38] = 6
        for x in range(32, 38):
            s2[y][x] = 6
    # Glowing plasma vents around the core cavity (center around col 34, row 8 => x=544, y=128)
    s2[7][33] = 7
    s2[7][35] = 7
    s2[9][33] = 7
    s2[9][35] = 7
    s2[8][36] = 7
    s2[10][32] = 7
    s2[10][36] = 7
    write_map('sector2.json', s2)


# --- Stereo WAV PCM Audio (supported by ALL 8 64-bit ports!) ------------------
def write_wav_mono_16(path: Path, samples: list[float], rate: int = 22050) -> None:
    pcm = bytearray()
    for s in samples:
        v = max(-1.0, min(1.0, s))
        pcm.extend(struct.pack('<h', int(v * 32000)))
    with wave.open(str(path), 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(bytes(pcm))


def make_audio() -> None:
    rate = 22050

    # fire.wav: crisp downward plasma zap
    fire_n = int(rate * 0.09)
    fire_s = []
    phase = 0.0
    for i in range(fire_n):
        t = i / fire_n
        freq = 1240.0 * (1.0 - t) ** 1.6 + 220.0
        phase += 2.0 * math.pi * freq / rate
        env = (1.0 - t) ** 1.4
        fire_s.append((0.65 * math.sin(phase) + 0.35 * (1.0 if math.sin(phase * 1.5) > 0 else -1.0)) * env * 0.55)
    write_wav_mono_16(ASSETS / 'fire.wav', fire_s, rate)

    # hit.wav: punchy retro impact crunch
    hit_n = int(rate * 0.14)
    rng = random.Random(42)
    hit_s = []
    phase = 0.0
    for i in range(hit_n):
        t = i / hit_n
        freq = 280.0 * (1.0 - t) + 55.0
        phase += 2.0 * math.pi * freq / rate
        env = (1.0 - t) ** 1.8
        noise = rng.uniform(-1.0, 1.0)
        hit_s.append((0.6 * math.sin(phase) + 0.4 * noise) * env * 0.65)
    write_wav_mono_16(ASSETS / 'hit.wav', hit_s, rate)

    # theme.wav: energetic 4-bar orbital synthwave loop (~6.4s)
    bpm = 150.0
    step_s = 60.0 / bpm / 4.0  # 16th note = 0.1s
    bass_seq = [110.0, 110.0, 110.0, 110.0, 87.31, 87.31, 87.31, 87.31,
                130.81, 130.81, 130.81, 130.81, 98.0, 98.0, 110.0, 123.47] * 2
    arp_seq = [440, 523.25, 659.25, 523.25, 349.23, 440, 523.25, 440,
               523.25, 659.25, 783.99, 659.25, 392, 493.88, 587.33, 493.88] * 2
    total_n = int(rate * step_s * len(bass_seq) * 2)
    theme_s = []
    bp = 0.0
    ap = 0.0
    for i in range(total_n):
        t_sec = i / rate
        step = int(t_sec / step_s)
        local_t = (t_sec - step * step_s) / step_s
        bf = bass_seq[step % len(bass_seq)]
        af = arp_seq[step % len(arp_seq)]
        bp += 2.0 * math.pi * bf / rate
        ap += 2.0 * math.pi * af / rate
        # Saw-ish bass + pulse arp + subtle kick on every 4th 16th
        bass = ((bp / math.pi) % 2.0 - 1.0) * (1.0 - 0.55 * local_t) * 0.24
        arp = (1.0 if math.sin(ap) > 0.15 else -1.0) * (1.0 - 0.8 * local_t) * 0.11
        kick = 0.0
        if step % 4 == 0 and local_t < 0.55:
            kick = math.sin(2.0 * math.pi * (140.0 * (1.0 - local_t) + 42.0) * (local_t * step_s)) * (1.0 - local_t / 0.55) * 0.22
        theme_s.append(bass + arp + kick)
    write_wav_mono_16(ASSETS / 'theme.wav', theme_s, rate)


def main() -> None:
    make_sprites()
    make_parallax()
    make_tiles_and_maps()
    make_audio()
    total = sum(p.stat().st_size for p in ASSETS.iterdir() if p.is_file())
    print(f'Generated {len(list(ASSETS.iterdir()))} assets in {ASSETS} ({total:,} bytes)')


if __name__ == '__main__':
    main()
