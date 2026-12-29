#!/usr/bin/env python3
"""Procedural pixel-art & retro sci-fi audio generator for Mars Lab: Sector 01
(an original 2.5D sci-fi corridor FPS for Macondo Game Engine).

Uses only the Python standard library (struct, math, wave, os).
Transparency color key for sprites: MAGENTA (255, 0, 255).
"""

import math
import os
import random
import struct
import wave

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
MAGENTA = (255, 0, 255)


def ensure_dir():
    os.makedirs(OUT_DIR, exist_ok=True)


def clamp(v, lo=0, hi=255):
    if v < lo:
        return lo
    if v > hi:
        return hi
    return int(v)


def write_bmp(filename, width, height, pixels):
    """Write 24-bit uncompressed bottom-up BMP (pixels is list of rows top-to-bottom)."""
    row_pad = (4 - (width * 3) % 4) % 4
    img_size = (width * 3 + row_pad) * height
    file_size = 54 + img_size
    path = os.path.join(OUT_DIR, filename)
    with open(path, "wb") as f:
        f.write(b"BM")
        f.write(struct.pack("<IHHI", file_size, 0, 0, 54))
        f.write(struct.pack("<IIIHHIIIIII",
                            40, width, height, 1, 24, 0, img_size,
                            2835, 2835, 0, 0))
        pad = b"\x00" * row_pad
        for y in range(height - 1, -1, -1):
            row = pixels[y]
            buf = bytearray()
            for r, g, b in row:
                buf.extend((clamp(b), clamp(g), clamp(r)))
            buf.extend(pad)
            f.write(buf)


def make_canvas(w, h, color=MAGENTA):
    return [[color for _ in range(w)] for _ in range(h)]


def put(px, x, y, col):
    if 0 <= y < len(px) and 0 <= x < len(px[0]):
        px[y][x] = col


def rect(px, x0, y0, x1, y1, col):
    for y in range(int(y0), int(y1) + 1):
        for x in range(int(x0), int(x1) + 1):
            put(px, x, y, col)


def hline(px, x0, x1, y, col):
    for x in range(int(x0), int(x1) + 1):
        put(px, x, y, col)


def vline(px, x, y0, y1, col):
    for y in range(int(y0), int(y1) + 1):
        put(px, x, y, col)


def circle(px, cx, cy, r, col):
    r2 = r * r
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= r2:
                put(px, x, y, col)


def ellipse(px, cx, cy, rx, ry, col):
    for y in range(int(cy - ry), int(cy + ry) + 1):
        for x in range(int(cx - rx), int(cx + rx) + 1):
            nx = (x - cx) / max(rx, 0.001)
            ny = (y - cy) / max(ry, 0.001)
            if nx * nx + ny * ny <= 1.0:
                put(px, x, y, col)


def shade(col, factor):
    if col == MAGENTA:
        return MAGENTA
    return (clamp(col[0] * factor), clamp(col[1] * factor), clamp(col[2] * factor))


def add_noise(px, amt=6, seed=1, skip_magenta=True):
    rng = random.Random(seed)
    for y in range(len(px)):
        for x in range(len(px[0])):
            c = px[y][x]
            if skip_magenta and c == MAGENTA:
                continue
            d = rng.randint(-amt, amt)
            px[y][x] = (clamp(c[0] + d), clamp(c[1] + d), clamp(c[2] + d))


def save_wall_strips(name_prefix, full_px, num_strips=4):
    """Slice a 64x64 wall texture into vertical strips for the raycaster."""
    w = len(full_px[0])
    h = len(full_px)
    sw = w // num_strips
    for i in range(num_strips):
        strip = [row[i * sw:(i + 1) * sw] for row in full_px]
        write_bmp(f"{name_prefix}_{i}.bmp", sw, h, strip)


# ---------------------------------------------------------------------------
# Background: Sci-Fi Corridor Ceiling + Atmosphere + Grated Floor (320x240)
# ---------------------------------------------------------------------------
def gen_background():
    w, h = 320, 240
    view_h = 196  # HUD occupies y=196..240
    horizon = 98
    px = make_canvas(w, h, (8, 12, 20))
    for y in range(view_h):
        if y < horizon:
            # Dark metallic ceiling receding into cool teal-blue haze
            t = y / float(horizon)
            r = clamp(24 + t * -10 + (1 - t) * 14)
            g = clamp(32 + t * -12 + (1 - t) * 16)
            b = clamp(48 + t * -16 + (1 - t) * 20)
            # Overhead recessed fluorescent light bars at perspective rows
            stripe = 0
            if (y % 18 in (2, 3)) and y < horizon - 14:
                stripe = 1
            for x in range(w):
                cr, cg, cb = r, g, b
                if stripe and (100 < x < 220):
                    glow = 1.0 - abs(x - 160) / 60.0
                    cr = clamp(r + 75 * glow)
                    cg = clamp(g + 125 * glow)
                    cb = clamp(b + 145 * glow)
                # Subtle ceiling rib seams
                if (x + int(t * 20)) % 40 == 0 and y < horizon - 8:
                    cr, cg, cb = cr - 6, cg - 6, cb - 6
                px[y][x] = (clamp(cr), clamp(cg), clamp(cb))
        else:
            # Shaded sci-fi steel floor with perspective grid lines
            t = (y - horizon) / float(view_h - horizon)
            base_r = 20 + t * 34
            base_g = 26 + t * 38
            base_b = 34 + t * 44
            # Perspective floor band
            depth_row = int((1.0 / max(t, 0.04)) * 1.4)
            is_seam_h = (depth_row % 3 == 0) and (t > 0.08)
            for x in range(w):
                nx = (x - w / 2.0) / max(t, 0.12)
                is_seam_v = (abs(int(nx)) % 56 < 2) and (t > 0.06)
                cr, cg, cb = base_r, base_g, base_b
                # Subtle checker plating
                if ((int(nx / 56) + (depth_row // 3)) & 1) == 0:
                    cr += 6
                    cg += 7
                    cb += 9
                if is_seam_h or is_seam_v:
                    cr -= 10
                    cg -= 10
                    cb -= 8
                # Subtle teal reflection near corridor center
                center_glow = max(0.0, 1.0 - abs(x - 160) / 140.0) * (1.0 - t * 0.55)
                cg += center_glow * 14
                cb += center_glow * 20
                px[y][x] = (clamp(cr), clamp(cg), clamp(cb))
    # Horizon haze line
    for x in range(w):
        px[horizon - 1][x] = (14, 24, 34)
        px[horizon][x] = (10, 18, 28)
    write_bmp("bg_corridor.bmp", w, h, px)


# ---------------------------------------------------------------------------
# Walls (64x64 crisp Blake Stone-inspired pixel-art panels sliced into strips)
# ---------------------------------------------------------------------------
def gen_walls():
    def line(px, x0, y0, x1, y1, col):
        steps = int(max(abs(x1 - x0), abs(y1 - y0)))
        if steps == 0:
            put(px, x0, y0, col)
            return
        for s in range(steps + 1):
            t = s / float(steps)
            put(px, int(round(x0 + (x1 - x0) * t)), int(round(y0 + (y1 - y0) * t)), col)

    # 1. Planning Office Cool-Silver Panel (Blake Stone crisp white/silver + diamond bezel + emblem)
    w1 = make_canvas(64, 64, (166, 170, 176))
    for y in range(64):
        for x in range(64):
            # Subtle brushed horizontal sheen matching cool office bulkhead
            g = 0.94 + 0.08 * math.sin(y * math.pi / 64.0)
            w1[y][x] = shade((168, 172, 178), g)
    # Crisp dark ceiling lip & beveled top trim
    rect(w1, 0, 0, 63, 2, (82, 86, 94))
    hline(w1, 0, 63, 3, (226, 230, 236))
    hline(w1, 0, 63, 4, (124, 128, 136))
    # Fluted metallic baseboard + warm olive/amber stencil stripe
    hline(w1, 0, 63, 50, (214, 218, 224))
    rect(w1, 0, 51, 63, 58, (142, 146, 152))
    rect(w1, 0, 59, 63, 63, (78, 82, 90))
    hline(w1, 0, 63, 59, (112, 116, 124))
    hline(w1, 0, 63, 63, (46, 50, 58))
    # Corner vertical bevels (no black outlines!)
    vline(w1, 0, 3, 62, (108, 112, 120))
    vline(w1, 1, 3, 58, (220, 224, 230))
    vline(w1, 62, 3, 58, (118, 122, 130))
    vline(w1, 63, 3, 62, (88, 92, 100))
    # Outer recessed light-gray panel frame
    rect(w1, 4, 7, 59, 47, (194, 198, 204))
    hline(w1, 4, 59, 7, (236, 240, 244))
    vline(w1, 4, 7, 47, (230, 234, 240))
    hline(w1, 4, 59, 47, (122, 126, 134))
    vline(w1, 59, 7, 47, (122, 126, 134))
    # Inner chamfered diamond ribs
    rect(w1, 7, 10, 56, 44, (176, 180, 186))
    for off in (0, 1):
        line(w1, 7, 10 + off, 24, 20 + off, (118, 122, 130))
        line(w1, 56, 10 + off, 39, 20 + off, (118, 122, 130))
        line(w1, 7, 44 - off, 24, 34 - off, (234, 238, 242))
        line(w1, 56, 44 - off, 39, 34 - off, (234, 238, 242))
    # Center geometric plate + crisp olive-gold Sector emblem
    rect(w1, 20, 16, 43, 38, (206, 210, 214))
    hline(w1, 20, 43, 16, (126, 130, 138))
    vline(w1, 20, 16, 38, (126, 130, 138))
    hline(w1, 20, 43, 38, (238, 242, 246))
    vline(w1, 43, 16, 38, (238, 242, 246))
    # Diamond/chevron emblem
    for y in range(19, 36):
        hw = max(0, 8 - abs(y - 24) * 0.72)
        for x in range(int(31.5 - hw), int(32.5 + hw)):
            if abs(y - 27) <= 3 and 28 <= x <= 35:
                w1[y][x] = (206, 210, 214)
            else:
                w1[y][x] = (158, 154, 42) if (y + x) & 1 else (136, 132, 30)
    # Subtle olive base stencil dashes
    for sx in (10, 16, 22, 38, 44, 50):
        hline(w1, sx, sx + 3, 54, (132, 128, 36))
    # Corner rivets
    for rx in (6, 57):
        put(w1, rx, 9, (242, 246, 250))
        put(w1, rx, 45, (112, 116, 124))
    add_noise(w1, 3, seed=101, skip_magenta=False)
    save_wall_strips("wall_metal", w1, 4)

    # 2. Star Institute Operations Wall (ribbed silver upper + angled cyan glass lower + amber base)
    w2 = make_canvas(64, 64, (122, 128, 136))
    # Upper ribbed gray bulkhead (y=0..33)
    rect(w2, 0, 0, 63, 4, (74, 78, 86))
    hline(w2, 0, 63, 5, (196, 202, 210))
    for x in range(0, 64, 8):
        rect(w2, x, 6, x + 6, 32, (138, 144, 152))
        vline(w2, x, 6, 32, (82, 88, 96))
        vline(w2, x + 1, 6, 32, (184, 190, 198))
        vline(w2, x + 6, 6, 32, (98, 104, 112))
        hline(w2, x + 1, x + 5, 6, (206, 212, 220))
        hline(w2, x + 1, x + 5, 32, (72, 78, 86))
    # Mid structural steel rail
    rect(w2, 0, 33, 63, 37, (164, 170, 178))
    hline(w2, 0, 63, 33, (224, 230, 236))
    hline(w2, 0, 63, 37, (76, 82, 90))
    # Lower angled glowing cyan glass panels (y=38..56)
    rect(w2, 0, 38, 63, 57, (68, 76, 86))
    for tx0 in (4, 34):
        for y in range(40, 56):
            wave_g = 0.72 + 0.28 * math.sin((y - 40) * 0.28)
            for x in range(tx0, tx0 + 25):
                dx = abs(x - (tx0 + 12)) / 12.5
                glow = max(0.0, 1.0 - dx * 0.55) * wave_g
                w2[y][x] = (clamp(20 + glow * 44), clamp(118 + glow * 116), clamp(134 + glow * 112))
        # Diagonal silver support strut
        line(w2, tx0, 55, tx0 + 8, 40, (176, 184, 192))
        line(w2, tx0 + 1, 55, tx0 + 9, 40, (92, 100, 110))
        line(w2, tx0 + 24, 55, tx0 + 16, 40, (176, 184, 192))
        hline(w2, tx0, tx0 + 24, 40, (44, 56, 68))
        hline(w2, tx0, tx0 + 24, 55, (148, 224, 232))
    # Crisp amber floor trim strip (exact Blake Stone floor/wall contrast!)
    rect(w2, 0, 58, 63, 60, (218, 134, 42))
    hline(w2, 0, 63, 58, (248, 188, 92))
    rect(w2, 0, 61, 63, 63, (56, 52, 48))
    add_noise(w2, 4, seed=102, skip_magenta=False)
    save_wall_strips("wall_hazard", w2, 4)

    # 3. Bio-Lab Containment Masonry / Circuit Glass (crisp gray steel + bright cyan tank bay)
    w3 = make_canvas(64, 64, (92, 102, 114))
    for y in range(64):
        for x in range(64):
            w3[y][x] = shade((96, 106, 118), 0.92 + 0.08 * math.cos(x * 0.2))
    # Top & bottom steel armor frames
    rect(w3, 0, 0, 63, 6, (72, 82, 96))
    hline(w3, 0, 63, 6, (176, 192, 206))
    rect(w3, 0, 55, 63, 63, (56, 64, 76))
    hline(w3, 0, 63, 55, (152, 168, 184))
    hline(w3, 0, 63, 62, (34, 40, 48))
    for x in (0, 1, 30, 31, 32, 62, 63):
        vline(w3, x, 0, 63, (82, 92, 106))
    # Vertical highlight edge
    vline(w3, 2, 7, 54, (156, 174, 190))
    vline(w3, 33, 7, 54, (156, 174, 190))
    # Glowing cyan glass bay (left & right tanks)
    for tx0 in (5, 36):
        rect(w3, tx0, 10, tx0 + 21, 51, (14, 68, 86))
        for y in range(11, 51):
            wave_g = 0.72 + 0.28 * math.sin(y * 0.22 + tx0)
            for x in range(tx0 + 1, tx0 + 21):
                dx = abs(x - (tx0 + 10.5)) / 10.5
                glow = max(0.0, 1.0 - dx * 0.6) * wave_g
                w3[y][x] = (clamp(22 + glow * 44), clamp(128 + glow * 116), clamp(154 + glow * 100))
        circle(w3, tx0 + 7, 23, 2, (206, 252, 255))
        circle(w3, tx0 + 14, 38, 2, (190, 248, 255))
        circle(w3, tx0 + 11, 16, 1, (226, 255, 255))
        vline(w3, tx0 + 3, 12, 49, (186, 242, 252))
        for by in (22, 37):
            hline(w3, tx0, tx0 + 21, by, (52, 64, 78))
            hline(w3, tx0, tx0 + 21, by + 1, (132, 152, 170))
    add_noise(w3, 3, seed=103, skip_magenta=False)
    save_wall_strips("wall_biolab", w3, 4)

    # 4. Alien Gold Vault Wall (brushed warm bronze/slate + sharp gold geometric bevels)
    w4 = make_canvas(64, 64, (108, 88, 52))
    for y in range(64):
        for x in range(64):
            w4[y][x] = shade((118, 96, 56), 0.88 + 0.16 * math.sin(y * math.pi / 64.0))
    # Crisp gold header & baseboard
    rect(w4, 0, 0, 63, 4, (222, 176, 56))
    hline(w4, 0, 63, 1, (252, 228, 126))
    hline(w4, 0, 63, 5, (86, 62, 24))
    rect(w4, 0, 56, 63, 63, (184, 142, 40))
    hline(w4, 0, 63, 56, (248, 218, 108))
    hline(w4, 0, 63, 62, (62, 44, 18))
    # Recessed dark obsidian chamber face
    rect(w4, 6, 9, 57, 52, (48, 38, 28))
    rect(w4, 8, 11, 55, 50, (154, 118, 46))
    hline(w4, 8, 55, 11, (228, 188, 76))
    vline(w4, 8, 11, 50, (216, 176, 68))
    rect(w4, 11, 14, 52, 47, (44, 34, 24))
    # Glowing Alien Gold emblem / circuit glyph
    circle(w4, 31, 31, 11, (228, 182, 48))
    circle(w4, 31, 31, 8, (58, 42, 22))
    circle(w4, 31, 31, 4, (255, 232, 104))
    hline(w4, 14, 49, 31, (248, 204, 68))
    vline(w4, 31, 17, 45, (248, 204, 68))
    add_noise(w4, 3, seed=104, skip_magenta=False)
    save_wall_strips("wall_gold", w4, 4)

    # 5. Exit Elevator Blast Door (full 64x64 sliced into 2x 32x64 strips)
    w5 = make_canvas(64, 64, (84, 94, 106))
    rect(w5, 0, 0, 63, 63, (96, 106, 118))
    rect(w5, 6, 5, 57, 59, (44, 52, 62))
    rect(w5, 10, 14, 53, 58, (112, 128, 136))
    # Door center seam + bevels
    vline(w5, 31, 14, 58, (30, 38, 46))
    vline(w5, 32, 14, 58, (168, 188, 196))
    hline(w5, 10, 53, 14, (176, 194, 204))
    hline(w5, 10, 53, 57, (58, 68, 78))
    # Glowing green EXIT light panel
    rect(w5, 14, 6, 49, 12, (24, 196, 92))
    rect(w5, 18, 7, 45, 11, (148, 255, 178))
    # Chevron arrows pointing up/in
    for cy in (24, 34, 44):
        hline(w5, 22, 41, cy, (108, 240, 144))
        hline(w5, 26, 37, cy - 1, (172, 255, 196))
        hline(w5, 29, 34, cy - 2, (216, 255, 226))
    add_noise(w5, 3, seed=105, skip_magenta=False)
    save_wall_strips("door_exit", w5, 2)

    # 6. Locked Gold Security Door (full 64x64 sliced into 2x 32x64 strips)
    w6 = make_canvas(64, 64, (94, 78, 48))
    rect(w6, 0, 0, 63, 63, (124, 100, 52))
    rect(w6, 6, 5, 57, 59, (48, 38, 24))
    rect(w6, 10, 10, 53, 58, (174, 136, 48))
    vline(w6, 31, 10, 58, (54, 40, 18))
    vline(w6, 32, 10, 58, (238, 202, 88))
    for i in range(6):
        hline(w6, 12, 51, 16 + i * 7, (112, 84, 28))
    # Glowing lock seal
    circle(w6, 32, 32, 10, (255, 214, 68))
    circle(w6, 32, 32, 6, (44, 30, 12))
    rect(w6, 30, 34, 34, 42, (44, 30, 12))
    # Red locked indicator light at top
    rect(w6, 24, 6, 39, 9, (224, 48, 42))
    rect(w6, 27, 7, 36, 8, (255, 164, 148))
    add_noise(w6, 3, seed=106, skip_magenta=False)
    save_wall_strips("door_gold", w6, 2)


# ---------------------------------------------------------------------------
# Enemies (32x48) — 3 distinct original sci-fi archetypes + attack + corpse
# ---------------------------------------------------------------------------
def draw_humanoid_enemy(armor, trim, visor, skin, gun_col, firing=False, mutant=False):
    px = make_canvas(32, 48, MAGENTA)
    # Shadow at feet
    ellipse(px, 16, 45, 10, 2, (20, 16, 24))
    # Boots & legs
    rect(px, 9, 34, 13, 44, shade(armor, 0.72))
    rect(px, 18, 34, 22, 44, shade(armor, 0.72))
    rect(px, 8, 42, 14, 45, (28, 30, 36))
    rect(px, 17, 42, 23, 45, (28, 30, 36))
    # Torso armor
    rect(px, 8, 17, 23, 34, armor)
    rect(px, 10, 19, 21, 28, shade(armor, 1.18))
    # Chest trim / emblem
    hline(px, 10, 21, 22, trim)
    rect(px, 14, 20, 17, 24, visor)
    # Belt
    rect(px, 8, 31, 23, 33, (36, 38, 44))
    rect(px, 14, 31, 17, 33, trim)
    # Shoulder pads
    ellipse(px, 7, 20, 4, 4, shade(armor, 1.12))
    ellipse(px, 24, 20, 4, 4, shade(armor, 1.12))
    # Arms
    rect(px, 4, 22, 7, 31, shade(armor, 0.85))
    if firing:
        # Aimed blaster arm forward
        rect(px, 22, 21, 29, 25, gun_col)
        # Bright plasma muzzle burst
        circle(px, 28, 22, 4, (255, 190, 40))
        circle(px, 28, 22, 2, (255, 255, 210))
    else:
        rect(px, 24, 22, 27, 30, shade(armor, 0.85))
        rect(px, 20, 26, 29, 29, gun_col)
    # Head / Helmet
    if mutant:
        ellipse(px, 16, 11, 7, 8, skin)
        # Glowing alien horns/crest
        rect(px, 11, 2, 13, 6, trim)
        rect(px, 18, 2, 20, 6, trim)
        rect(px, 12, 9, 14, 11, visor)
        rect(px, 17, 9, 19, 11, visor)
        hline(px, 13, 18, 14, (255, 240, 150))
    else:
        ellipse(px, 16, 11, 6, 7, shade(armor, 1.15))
        rect(px, 11, 8, 20, 12, visor)
        hline(px, 12, 18, 9, (220, 255, 255))
        rect(px, 11, 13, 20, 16, skin)
    add_noise(px, 4, seed=201 + (1 if firing else 0) + (10 if mutant else 0))
    return px


def gen_enemies():
    # Bio-Tech Guard (teal/slate uniform + cyan visor)
    write_bmp("enemy_guard.bmp", 32, 48,
              draw_humanoid_enemy((64, 118, 132), (220, 230, 240), (70, 250, 230), (198, 156, 126), (52, 60, 72), False))
    write_bmp("enemy_guard_fire.bmp", 32, 48,
              draw_humanoid_enemy((78, 134, 148), (240, 245, 255), (120, 255, 240), (208, 164, 132), (62, 72, 84), True))

    # Sector Trooper (crimson/charcoal heavy armor + amber visor)
    write_bmp("enemy_trooper.bmp", 32, 48,
              draw_humanoid_enemy((148, 48, 54), (235, 195, 72), (255, 180, 40), (70, 74, 82), (44, 48, 58), False))
    write_bmp("enemy_trooper_fire.bmp", 32, 48,
              draw_humanoid_enemy((176, 62, 66), (250, 215, 92), (255, 225, 80), (80, 84, 92), (56, 62, 74), True))

    # Alien Gold Mutant (obsidian/gold bio-creature + glowing amber eyes)
    write_bmp("enemy_alien.bmp", 32, 48,
              draw_humanoid_enemy((92, 68, 28), (255, 212, 60), (255, 96, 40), (192, 144, 44), (220, 178, 48), False, mutant=True))
    write_bmp("enemy_alien_fire.bmp", 32, 48,
              draw_humanoid_enemy((118, 86, 34), (255, 232, 110), (255, 140, 60), (218, 168, 56), (255, 210, 72), True, mutant=True))

    # Defeated / plasma residue pile (32x24)
    corpse = make_canvas(32, 24, MAGENTA)
    ellipse(corpse, 16, 17, 12, 5, (38, 42, 48))
    ellipse(corpse, 14, 15, 8, 4, (56, 68, 76))
    ellipse(corpse, 18, 16, 5, 3, (124, 154, 148))
    rect(corpse, 8, 13, 14, 15, (218, 184, 62))
    circle(corpse, 20, 14, 2, (90, 230, 190))
    write_bmp("enemy_down.bmp", 32, 24, corpse)


# ---------------------------------------------------------------------------
# Bonuses & Decorations
# ---------------------------------------------------------------------------
def gen_pickups_and_decor():
    # Gold Bars (20x20)
    gold = make_canvas(20, 20, MAGENTA)
    ellipse(gold, 10, 16, 8, 2, (36, 26, 10))
    rect(gold, 3, 10, 11, 15, (212, 158, 24))
    hline(gold, 4, 10, 10, (255, 232, 110))
    rect(gold, 8, 10, 16, 15, (226, 174, 30))
    hline(gold, 9, 15, 10, (255, 238, 130))
    rect(gold, 5, 6, 14, 10, (244, 198, 48))
    hline(gold, 6, 13, 6, (255, 250, 180))
    write_bmp("item_gold.bmp", 20, 20, gold)

    # Energy Cell / Ammo (20x20)
    ammo = make_canvas(20, 20, MAGENTA)
    rect(ammo, 5, 4, 14, 16, (44, 58, 74))
    rect(ammo, 6, 2, 13, 4, (130, 150, 170))
    rect(ammo, 7, 6, 12, 14, (40, 210, 248))
    hline(ammo, 7, 12, 8, (180, 252, 255))
    hline(ammo, 7, 12, 11, (20, 130, 180))
    write_bmp("item_ammo.bmp", 20, 20, ammo)

    # Med-Kit / Bio-Vial (20x20)
    med = make_canvas(20, 20, MAGENTA)
    rect(med, 3, 5, 16, 16, (222, 230, 236))
    rect(med, 3, 5, 16, 6, (250, 252, 255))
    rect(med, 7, 3, 12, 5, (140, 152, 164))
    # Emerald cross
    rect(med, 8, 8, 11, 14, (32, 196, 98))
    rect(med, 6, 10, 13, 12, (32, 196, 98))
    write_bmp("item_med.bmp", 20, 20, med)

    # Gold Keycard (20x20)
    key = make_canvas(20, 20, MAGENTA)
    rect(key, 3, 6, 16, 15, (238, 184, 38))
    rect(key, 4, 7, 15, 10, (255, 236, 128))
    rect(key, 5, 11, 10, 13, (40, 42, 48))
    put(key, 13, 12, (90, 250, 230))
    put(key, 14, 12, (90, 250, 230))
    write_bmp("item_key.bmp", 20, 20, key)

    # Bio-Containment Pillar / Tank Decoration (24x48)
    tank = make_canvas(24, 48, MAGENTA)
    rect(tank, 4, 0, 19, 6, (54, 66, 80))
    rect(tank, 4, 41, 19, 47, (44, 54, 68))
    rect(tank, 6, 6, 17, 41, (18, 96, 112))
    for y in range(7, 41):
        for x in range(7, 17):
            glow = 1.0 - abs(x - 11.5) / 5.5
            tank[y][x] = (clamp(24 + glow * 45), clamp(128 + glow * 112), clamp(148 + glow * 95))
    circle(tank, 10, 18, 2, (200, 255, 255))
    circle(tank, 14, 30, 2, (190, 250, 255))
    vline(tank, 7, 7, 40, (200, 252, 255))
    hline(tank, 5, 18, 23, (56, 70, 84))
    write_bmp("decor_tank.bmp", 24, 48, tank)

    # Floor Warning Beacon / Lamp (20x32)
    lamp = make_canvas(20, 32, MAGENTA)
    ellipse(lamp, 10, 29, 7, 2, (36, 40, 48))
    rect(lamp, 8, 12, 11, 28, (64, 74, 88))
    rect(lamp, 5, 6, 14, 12, (250, 186, 40))
    rect(lamp, 7, 7, 12, 10, (255, 245, 175))
    rect(lamp, 5, 4, 14, 6, (44, 52, 64))
    write_bmp("decor_lamp.bmp", 20, 32, lamp)

    # Gold Plasma Crate (24x24)
    crate = make_canvas(24, 24, MAGENTA)
    rect(crate, 2, 4, 21, 22, (84, 68, 38))
    rect(crate, 3, 5, 20, 21, (124, 98, 46))
    rect(crate, 2, 4, 21, 7, (176, 142, 60))
    hline(crate, 3, 20, 13, (64, 50, 28))
    rect(crate, 9, 10, 14, 16, (255, 208, 60))
    rect(crate, 10, 11, 13, 15, (52, 42, 24))
    write_bmp("decor_crate.bmp", 24, 24, crate)


# ---------------------------------------------------------------------------
# First-person Plasma Blaster (64x64) + Firing Frame
# ---------------------------------------------------------------------------
def gen_weapon():
    for firing in (False, True):
        px = make_canvas(64, 64, MAGENTA)
        recoil = 5 if firing else 0
        # Muzzle flash behind barrel when firing
        if firing:
            circle(px, 32, 16, 13, (255, 140, 24))
            circle(px, 32, 16, 8, (255, 224, 80))
            circle(px, 32, 16, 4, (255, 255, 235))
        # Barrel
        rect(px, 27, 16 + recoil, 36, 38 + recoil, (68, 78, 92))
        rect(px, 29, 16 + recoil, 34, 36 + recoil, (126, 142, 162))
        # Glowing plasma cooling ribs
        for ry in (22, 26, 30):
            hline(px, 28, 35, ry + recoil, (64, 240, 255) if firing else (36, 160, 200))
        # Main receiver body
        rect(px, 20, 36 + recoil, 43, 56 + recoil, (52, 60, 74))
        rect(px, 22, 38 + recoil, 41, 52 + recoil, (92, 106, 124))
        rect(px, 28, 39 + recoil, 35, 44 + recoil, (240, 186, 48))
        # Grip / gloved hand
        rect(px, 23, 52 + recoil, 40, 63, (34, 38, 48))
        rect(px, 26, 54 + recoil, 37, 63, (68, 48, 38))
        write_bmp("weapon_fire.bmp" if firing else "weapon_idle.bmp", 64, 64, px)


# ---------------------------------------------------------------------------
# HUD Bar (320x44), Title Logo (240x68), Pixel Dot (4x4), Red Flash (8x8)
# ---------------------------------------------------------------------------
def gen_ui():
    # Sci-fi metallic HUD bar
    hud = make_canvas(320, 44, (22, 28, 38))
    hline(hud, 0, 319, 0, (124, 148, 174))
    hline(hud, 0, 319, 1, (72, 88, 106))
    hline(hud, 0, 319, 43, (12, 16, 24))
    # Recessed display panels
    for x0, x1 in ((6, 70), (76, 138), (144, 206), (212, 268), (274, 314)):
        rect(hud, x0, 5, x1, 38, (10, 16, 24))
        hline(hud, x0, x1, 5, (48, 60, 74))
        hline(hud, x0, x1, 38, (88, 106, 126))
        vline(hud, x0, 5, 38, (48, 60, 74))
        vline(hud, x1, 5, 38, (88, 106, 126))
    # Gold accent bar under top bevel
    hline(hud, 6, 314, 3, (224, 176, 44))
    write_bmp("hud_bar.bmp", 320, 44, hud)

    # Title banner (240x64)
    logo = make_canvas(240, 64, (14, 20, 30))
    rect(logo, 2, 2, 237, 61, (224, 176, 44))
    rect(logo, 5, 5, 234, 58, (14, 22, 34))
    # Glowing gold bar stripes accent
    for x in range(14, 226):
        t = abs(x - 120) / 106.0
        col = (clamp(240 - t * 140), clamp(190 - t * 110), clamp(48 + t * 20))
        logo[10][x] = col
        logo[53][x] = col
    write_bmp("title_panel.bmp", 240, 64, logo)

    # Tiny solid white dot (used for minimap markers & subtle particles)
    dot = make_canvas(4, 4, (255, 255, 255))
    write_bmp("dot_white.bmp", 4, 4, dot)

    dot_gold = make_canvas(4, 4, (255, 214, 60))
    write_bmp("dot_gold.bmp", 4, 4, dot_gold)

    dot_red = make_canvas(4, 4, (255, 64, 64))
    write_bmp("dot_red.bmp", 4, 4, dot_red)

    dot_green = make_canvas(4, 4, (64, 240, 120))
    write_bmp("dot_green.bmp", 4, 4, dot_green)

    # Subtle red screen flash tile (scaled fullscreen with low alpha when hit)
    red_fx = make_canvas(8, 8, (220, 28, 28))
    write_bmp("fx_red.bmp", 8, 8, red_fx)

    # Cyan plasma flash tile (when firing / picking up bonus)
    cyan_fx = make_canvas(8, 8, (80, 235, 255))
    write_bmp("fx_cyan.bmp", 8, 8, cyan_fx)


# ---------------------------------------------------------------------------
# Retro Sci-Fi Audio (WAV + simple M8T)
# ---------------------------------------------------------------------------
def write_wav(filename, samples, rate=22050):
    path = os.path.join(OUT_DIR, filename)
    with wave.open(path, "w") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        data = bytearray()
        for s in samples:
            val = int(max(-1.0, min(1.0, s)) * 30000)
            data.extend(struct.pack("<h", val))
        w.writeframes(bytes(data))


def synth_sweep(f0, f1, dur, vol=0.5, wave_type="square", rate=22050):
    n = int(dur * rate)
    out = []
    phase = 0.0
    for i in range(n):
        t = i / float(n)
        f = f0 + (f1 - f0) * t
        phase += 2.0 * math.pi * f / rate
        if wave_type == "square":
            s = 1.0 if math.sin(phase) >= 0 else -1.0
        elif wave_type == "saw":
            s = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
        else:
            s = math.sin(phase)
        env = (1.0 - t) ** 1.4
        out.append(s * env * vol)
    return out


def synth_noise_burst(dur, vol=0.45, decay=2.0, rate=22050):
    rng = random.Random(77)
    n = int(dur * rate)
    return [(rng.uniform(-1, 1)) * ((1.0 - i / float(n)) ** decay) * vol for i in range(n)]


def gen_audio():
    rate = 22050
    # 1. Plasma laser shot
    laser = synth_sweep(1150, 190, 0.14, 0.45, "saw", rate)
    noise = synth_noise_burst(0.08, 0.18, 2.5, rate)
    shot = [laser[i] + (noise[i] if i < len(noise) else 0.0) for i in range(len(laser))]
    write_wav("sfx_laser.wav", shot, rate)

    # 2. Enemy hit
    hit = synth_sweep(420, 120, 0.10, 0.5, "square", rate)
    write_wav("sfx_hit.wav", hit, rate)

    # 3. Enemy defeated
    down = synth_sweep(340, 62, 0.28, 0.42, "saw", rate)
    n2 = synth_noise_burst(0.22, 0.28, 1.8, rate)
    down = [down[i] + (n2[i] if i < len(n2) else 0.0) for i in range(len(down))]
    write_wav("sfx_down.wav", down, rate)

    # 4. Gold / bonus pickup (bright sci-fi chime)
    g1 = synth_sweep(784, 1046, 0.08, 0.36, "sine", rate)
    g2 = synth_sweep(1046, 1568, 0.14, 0.36, "sine", rate)
    write_wav("sfx_gold.wav", g1 + g2, rate)

    # 5. Ammo / medkit pickup
    a1 = synth_sweep(440, 660, 0.09, 0.32, "square", rate)
    a2 = synth_sweep(660, 880, 0.12, 0.28, "sine", rate)
    write_wav("sfx_item.wav", a1 + a2, rate)

    # 6. Door unlock / keycard
    d1 = synth_sweep(523, 523, 0.08, 0.32, "square", rate)
    d2 = synth_sweep(659, 659, 0.08, 0.32, "square", rate)
    d3 = synth_sweep(784, 1046, 0.20, 0.38, "sine", rate)
    write_wav("sfx_key.wav", d1 + d2 + d3, rate)

    # 7. Player hurt
    hurt = synth_sweep(210, 75, 0.20, 0.52, "saw", rate)
    write_wav("sfx_hurt.wav", hurt, rate)

    # 8. Sector Clear fanfare
    win = (synth_sweep(523, 523, 0.10, 0.32, "square", rate) +
           synth_sweep(659, 659, 0.10, 0.32, "square", rate) +
           synth_sweep(784, 784, 0.10, 0.32, "square", rate) +
           synth_sweep(1046, 1046, 0.36, 0.40, "sine", rate))
    write_wav("sfx_win.wav", win, rate)

    # 9. Calm, atmospheric, unhurried ("música pausada") sci-fi synth loop (~9.6s)
    # D minor / Dorian ambient pulse at a relaxed ~75 BPM
    dur = 9.6
    total = int(dur * rate)
    mus = [0.0] * total
    bass_notes = [73.42, 73.42, 87.31, 87.31, 65.41, 65.41, 82.41, 73.42]  # D2, F2, C2, E2, D2
    pad_chords = [
        (146.83, 220.00, 261.63),  # Dm7
        (174.61, 220.00, 293.66),  # F6/Dm
        (130.81, 196.00, 246.94),  # Cmaj7
        (164.81, 196.00, 293.66),  # Em7
    ]
    arp_notes = [293.66, 349.23, 440.00, 523.25, 440.00, 349.23, 329.63, 293.66]
    seg_bass = total // len(bass_notes)
    seg_pad = total // len(pad_chords)
    seg_arp = total // 16
    for i in range(total):
        t = i / float(rate)
        # Warm slow bass pulse
        bi = min(len(bass_notes) - 1, i // seg_bass)
        bf = bass_notes[bi]
        bt = (i % seg_bass) / float(seg_bass)
        b_env = math.sin(min(1.0, bt * 6.0) * math.pi * 0.5) * (1.0 - bt * 0.45)
        bass = math.sin(2.0 * math.pi * bf * t) * 0.20 * b_env
        bass += math.sin(2.0 * math.pi * bf * 2.0 * t) * 0.05 * b_env

        # Soft dreamy atmospheric pad
        pi = min(len(pad_chords) - 1, i // seg_pad)
        pt = (i % seg_pad) / float(seg_pad)
        p_env = 0.65 + 0.35 * math.sin(pt * math.pi)
        pad = 0.0
        for pf in pad_chords[pi]:
            pad += math.sin(2.0 * math.pi * pf * t) * 0.055 * p_env

        # Sparse gentle space arpeggio (quiet & relaxed)
        ai = (i // seg_arp) % len(arp_notes)
        at = (i % seg_arp) / float(seg_arp)
        arp = math.sin(2.0 * math.pi * arp_notes[ai] * t) * ((1.0 - at) ** 2.2) * 0.075

        mus[i] = max(-0.85, min(0.85, bass + pad + arp))
    write_wav("music_ambient.wav", mus, rate)

    # 10. Compact SNES/Saturn calm ambient loop (1.6s -> ~7 KB BRR, fits LoROM & High RAM)
    snes_total = int(1.6 * rate)
    snes_mus = [mus[i] * 0.9 for i in range(snes_total)]
    fade = int(0.08 * rate)
    for i in range(fade):
        t = i / float(fade)
        snes_mus[snes_total - fade + i] = snes_mus[snes_total - fade + i] * (1.0 - t) + snes_mus[i] * t
    write_wav("music_ambient_snes.wav", snes_mus, rate)


def gen_snes_corridor_bg():
    """Crisp 12-color 8x8-tile-friendly Mars Lab corridor background (256x224) for SNES.
    Avoids 24-bit gradient quantization blotches and frames the playfield + HUD cleanly."""
    w, h = 256, 224
    # Exact 12-color sci-fi Mars Lab palette
    C_DARK   = (14, 18, 28)
    C_CEIL1  = (26, 36, 52)
    C_CEIL2  = (40, 56, 78)
    C_LIGHT  = (140, 232, 248)
    C_WALL_D = (58, 44, 48)
    C_WALL_M = (98, 68, 62)
    C_WALL_L = (146, 102, 82)
    C_GOLD   = (232, 184, 56)
    C_CYAN   = (42, 184, 212)
    C_FLR1   = (34, 42, 56)
    C_FLR2   = (52, 64, 82)
    C_HUD    = (18, 24, 36)

    px = make_canvas(w, h, C_DARK)
    # Ceiling (y=0..55) with crisp recessed panel stripes & glowing lights
    for y in range(0, 56):
        c = C_CEIL1 if (y // 8) % 2 == 0 else C_CEIL2
        hline(px, 0, 255, y, c)
    for lx in (48, 128, 208):
        rect(px, lx - 24, 12, lx + 24, 20, C_DARK)
        rect(px, lx - 20, 14, lx + 20, 18, C_LIGHT)

    # Mars Lab side corridor walls (left & right perspective frames)
    rect(px, 0, 48, 255, 143, C_WALL_M)
    # Horizontal top/bottom armor rails
    rect(px, 0, 48, 255, 55, C_WALL_D)
    rect(px, 0, 56, 255, 59, C_WALL_L)
    rect(px, 0, 136, 255, 143, C_WALL_D)
    # Caution gold accent strip
    for x in range(0, 256, 16):
        rect(px, x, 128, x + 7, 135, C_GOLD)
        rect(px, x + 8, 128, x + 15, 135, C_DARK)

    # Left & Right glowing cyan bio-lab windows
    for wx in (16, 192):
        rect(px, wx, 68, wx + 47, 119, C_DARK)
        rect(px, wx + 4, 72, wx + 43, 115, C_CYAN)
        rect(px, wx + 8, 76, wx + 15, 111, C_LIGHT)
        hline(px, wx + 4, wx + 43, 92, C_DARK)
        hline(px, wx + 4, wx + 43, 93, C_DARK)

    # Center distant corridor alcove framing the action
    rect(px, 72, 60, 183, 135, C_WALL_D)
    rect(px, 80, 64, 175, 127, C_DARK)
    rect(px, 88, 68, 167, 123, C_CEIL1)
    # Distant blast door frame in center
    rect(px, 112, 76, 143, 123, C_WALL_L)
    rect(px, 116, 80, 139, 123, C_FLR1)
    vline(px, 127, 80, 123, C_DARK)
    rect(px, 120, 72, 135, 75, C_GOLD)

    # Crisp checkered steel floor (y=144..183)
    for ty in range(18, 23):
        for tx in range(0, 32):
            c = C_FLR1 if ((tx + ty) & 1) == 0 else C_FLR2
            rect(px, tx * 8, ty * 8, tx * 8 + 7, ty * 8 + 7, c)
    hline(px, 0, 255, 144, C_WALL_L)

    # Clean bottom HUD bezel (y=184..223)
    rect(px, 0, 184, 255, 223, C_HUD)
    hline(px, 0, 255, 184, C_GOLD)
    hline(px, 0, 255, 185, C_WALL_L)
    hline(px, 0, 255, 223, C_DARK)
    # Panel dividers
    for x in (64, 136, 192):
        vline(px, x, 188, 219, C_DARK)
        vline(px, x + 1, 188, 219, C_FLR2)

    write_bmp("bg_corridor_snes.bmp", w, h, px)


def _read_bmp_rgb(path):
    data = open(path, "rb").read()
    off = struct.unpack_from("<I", data, 10)[0]
    w, h = struct.unpack_from("<ii", data, 18)
    ah = abs(h)
    stride = ((w * 3 + 3) // 4) * 4
    rows = []
    for y in range(ah):
        fy = ah - 1 - y if h > 0 else y
        rs = off + fy * stride
        rows.append([(data[rs + x * 3 + 2], data[rs + x * 3 + 1], data[rs + x * 3]) for x in range(w)])
    return w, ah, rows


def _fit_sprite(src_rows, dst_w, dst_h):
    sh = len(src_rows)
    sw = len(src_rows[0])
    scale = min(dst_w / sw, dst_h / sh)
    nw = max(1, min(dst_w, int(round(sw * scale))))
    nh = max(1, min(dst_h, int(round(sh * scale))))
    ox = (dst_w - nw) // 2
    oy = dst_h - nh  # bottom-align enemies/items/weapon cleanly
    out = make_canvas(dst_w, dst_h, MAGENTA)
    for y in range(nh):
        sy = min(sh - 1, int(y * sh / nh))
        for x in range(nw):
            sx = min(sw - 1, int(x * sw / nw))
            out[oy + y][ox + x] = src_rows[sy][sx]
    return out


def _center_dot(color, size=4):
    out = make_canvas(16, 16, MAGENTA)
    x0 = (16 - size) // 2
    rect(out, x0, x0, x0 + size - 1, x0 + size - 1, color)
    return out


def gen_snes_sprites():
    snes_dir = os.path.join(OUT_DIR, "snes")
    os.makedirs(snes_dir, exist_ok=True)
    # 32x32 OBJ sprites (enemies, tank, weapon)
    fit_32 = [
        "enemy_guard.bmp",
        "enemy_guard_fire.bmp",
        "enemy_trooper.bmp",
        "enemy_trooper_fire.bmp",
        "enemy_alien.bmp",
        "enemy_alien_fire.bmp",
        "enemy_down.bmp",
        "decor_tank.bmp",
        "weapon_idle.bmp",
        "weapon_fire.bmp",
    ]
    # 16x16 OBJ sprites (pickups, small decor)
    fit_16 = [
        "item_gold.bmp",
        "item_ammo.bmp",
        "item_med.bmp",
        "item_key.bmp",
        "decor_lamp.bmp",
        "decor_crate.bmp",
    ]
    for name in fit_32:
        _, _, rows = _read_bmp_rgb(os.path.join(OUT_DIR, name))
        write_bmp(os.path.join("snes", name), 32, 32, _fit_sprite(rows, 32, 32))
    for name in fit_16:
        _, _, rows = _read_bmp_rgb(os.path.join(OUT_DIR, name))
        write_bmp(os.path.join("snes", name), 16, 16, _fit_sprite(rows, 16, 16))
    # Radar dots (crisp 16x16 centered dots)
    write_bmp(os.path.join("snes", "dot_white.bmp"), 16, 16, _center_dot((248, 248, 248), 3))
    write_bmp(os.path.join("snes", "dot_gold.bmp"), 16, 16, _center_dot((248, 200, 48), 4))
    write_bmp(os.path.join("snes", "dot_red.bmp"), 16, 16, _center_dot((248, 64, 64), 3))
    write_bmp(os.path.join("snes", "dot_green.bmp"), 16, 16, _center_dot((64, 248, 128), 4))


def main():
    ensure_dir()
    gen_background()
    gen_snes_corridor_bg()
    gen_walls()
    gen_enemies()
    gen_pickups_and_decor()
    gen_weapon()
    gen_ui()
    gen_snes_sprites()
    gen_audio()
    print(f"Generated Mars Lab assets in {OUT_DIR}")


if __name__ == "__main__":
    main()
