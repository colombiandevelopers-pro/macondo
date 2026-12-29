#!/usr/bin/env python3
"""Generate authentic NES Pinball (1984) inspired assets for Starlight Pinball.

Outputs:
  * assets/snes/  -> used by SNES and Desktop (exact same resources!)
  * assets/gb/    -> Game Boy 2bpp reduced assets
  * assets/ngpc/  -> Neo Geo Pocket Color reduced assets
  * table_{a,b,c}_<port>.json + pinball_tiles_<port>.tsj (40x15 Tiled maps)
  * config/layout.maco -> platform geometry shared by maps and gameplay code
  * assets/audio/*.m8t -> chiptune tones

Pure Python standard library (no PIL needed).
"""
import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
T = (0, 0, 0, 0)

# ---------------------------------------------------------------------------
# Palettes (SNES master palette is shared by tiles + sprites: exactly 15 colors)
# ---------------------------------------------------------------------------
SNES_COLORS = {
    "K": (8, 8, 20),      # deep outline / playfield floor
    "N": (24, 28, 72),    # navy panel / dark wall
    "D": (72, 88, 128),   # dark steel
    "B": (36, 88, 232),   # cabinet blue
    "C": (64, 224, 255),  # neon cyan
    "W": (248, 248, 252), # white
    "S": (152, 168, 200), # steel
    "P": (248, 112, 176), # pink
    "R": (232, 48, 88),   # red
    "r": (136, 24, 48),   # dark red
    "O": (248, 144, 40),  # orange
    "Y": (252, 216, 56),  # gold
    "G": (56, 208, 104),  # green
    "g": (20, 128, 64),   # dark green
    "M": (192, 80, 240),  # magenta
    "H": (24, 28, 72),    # HUD panel (alias of navy on SNES)
}

GB_COLORS = {
    "K": (0, 0, 0),
    "N": (85, 85, 85),
    "D": (85, 85, 85),
    "S": (85, 85, 85),
    "g": (85, 85, 85),
    "B": (170, 170, 170),
    "C": (170, 170, 170),
    "P": (170, 170, 170),
    "R": (170, 170, 170),
    "r": (170, 170, 170),
    "O": (170, 170, 170),
    "Y": (170, 170, 170),
    "G": (170, 170, 170),
    "M": (170, 170, 170),
    "W": (255, 255, 255),
    "H": (255, 255, 255),
}

# NGPC: 4-colour BG palettes (16 hardware palettes). Grouped to stay <=16 palettes.
NGPC_COLORS = {
    "K": (16, 16, 40),
    "H": (16, 16, 40),
    "N": (24, 40, 104),
    "D": (64, 80, 144),
    "S": (136, 168, 208),
    "B": (64, 224, 248),
    "C": (64, 224, 248),
    "W": (248, 248, 248),
    "P": (248, 88, 152),
    "R": (240, 48, 88),
    "r": (248, 88, 152),
    "O": (240, 144, 40),
    "Y": (248, 216, 64),
    "G": (56, 216, 104),
    "g": (24, 128, 64),
    "M": (248, 88, 152),
}

PALETTES = {"snes": SNES_COLORS, "gb": GB_COLORS, "ngpc": NGPC_COLORS}
SKY = {"snes": None, "gb": (255, 255, 255), "ngpc": (88, 176, 248)}

# ---------------------------------------------------------------------------
# Tiny 5x7 pixel font for numbers / letters in tiles and sprites
# ---------------------------------------------------------------------------
FONT = {
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00010", "00100", "01000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
}


def write_png(path: Path, width: int, height: int, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            r, g, b, a = rows[y][x]
            raw.extend((r, g, b, a))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    path.write_bytes(png)


def grid(w=16, h=16, ch="K"):
    return [[ch for _ in range(w)] for _ in range(h)]


def rect(g, x0, y0, x1, y1, ch):
    for y in range(max(0, y0), min(15, y1) + 1):
        for x in range(max(0, x0), min(15, x1) + 1):
            g[y][x] = ch


def circle(g, cx, cy, r, ch, only_if=None):
    for y in range(16):
        for x in range(16):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            if dx * dx + dy * dy <= r * r:
                if only_if is None or g[y][x] in only_if:
                    g[y][x] = ch


def text(g, s, x, y, ch):
    for c in s:
        rows = FONT.get(c)
        if not rows:
            continue
        for ry, row in enumerate(rows):
            for rx, bit in enumerate(row):
                if bit == "1" and 0 <= x + rx < 16 and 0 <= y + ry < 16:
                    g[y + ry][x + rx] = ch
        x += len(rows[0]) + 1


# ---------------------------------------------------------------------------
# Tiles (1-based GIDs, same numbering for every platform)
# ---------------------------------------------------------------------------
def tile_floor():
    return grid()


def tile_wall(variant=0):
    g = grid(16, 16, "B" if variant == 0 else "N")
    highlight = "C"
    for i in range(16):
        g[0][i] = highlight; g[i][0] = highlight
        g[15][i] = "K"; g[i][15] = "K"
        if variant == 0:
            g[1][i] = "B"; g[i][1] = "B"
            g[14][i] = "K"; g[i][14] = "K"
        else:
            g[13][i] = "K"; g[i][13] = "K"
    for x, y in ((4, 4), (11, 4), (4, 11), (11, 11)):
        g[y][x] = highlight
    return g


def tile_wall_dark():
    g = grid()
    rect(g, 0, 0, 15, 15, "N")
    for y in range(16):
        g[y][0] = "K"; g[y][15] = "K"; g[y][7] = "D"; g[y][8] = "D"
    for x in range(16):
        g[0][x] = "D"; g[15][x] = "K"
    return g


def tile_hud_bg():
    return grid(16, 16, "H")


def tile_card(down=True):
    g = grid()
    if down:
        rect(g, 2, 1, 13, 14, "W")
        rect(g, 3, 2, 12, 13, "B")
        for i in range(5):
            g[4 + i][5 + i] = "W"
            g[4 + i][10 - i] = "W"
    else:
        rect(g, 2, 1, 13, 14, "W")
        rect(g, 3, 2, 12, 13, "W")
        for x, y in ((8, 4), (8, 5), (6, 6), (7, 6), (8, 6), (9, 6), (10, 6),
                     (8, 7), (7, 8), (8, 8), (9, 8), (8, 9), (6, 10), (10, 10), (8, 11)):
            g[y][x] = "R"
    return g


def tile_target(up=True):
    g = grid()
    if up:
        rect(g, 2, 1, 13, 14, "G")
        rect(g, 3, 2, 12, 2, "W")
        rect(g, 3, 3, 3, 12, "W")
        rect(g, 5, 5, 10, 10, "W")
        rect(g, 6, 6, 9, 9, "G")
    else:
        rect(g, 2, 3, 13, 14, "D")
        rect(g, 3, 4, 12, 13, "N")
        for y in range(5, 13, 2):
            rect(g, 4, y, 11, y, "K")
    return g


def tile_lamp(on=False):
    g = grid()
    if on:
        circle(g, 8, 8, 6.5, "Y")
        circle(g, 8, 8, 3.0, "W")
    else:
        circle(g, 8, 8, 6.0, "N")
        circle(g, 8, 8, 4.5, "S")
        circle(g, 8, 8, 2.2, "K")
    return g


def tile_slot(kind):
    g = grid()
    rect(g, 1, 1, 14, 14, "B")
    rect(g, 2, 2, 13, 13, "W")
    if kind == "3":
        text(g, "3", 5, 4, "K")
    elif kind == "7":
        text(g, "7", 5, 4, "K")
    else:
        for x, y in ((8, 3), (8, 4), (7, 5), (8, 5), (9, 5), (6, 6), (7, 6), (8, 6), (9, 6), (10, 6),
                     (5, 7), (6, 7), (7, 7), (8, 7), (9, 7), (10, 7), (11, 7),
                     (6, 8), (7, 8), (8, 8), (9, 8), (10, 8),
                     (5, 9), (11, 9), (4, 10), (12, 10)):
            g[y][x] = "K"
    return g


def tile_egg():
    g = grid()
    for y in range(16):
        for x in range(16):
            dx, dy = (x + 0.5 - 8) / 4.5, (y + 0.5 - 8) / 5.6
            if dx * dx + dy * dy <= 1.0:
                g[y][x] = "W"
    g[5][6] = "C"; g[5][7] = "C"; g[6][6] = "C"; g[9][10] = "C"; g[10][10] = "C"
    return g


def tile_chick():
    g = grid()
    circle(g, 8, 10, 4.0, "Y")
    circle(g, 8, 6, 2.8, "Y")
    for x, y in ((8, 7), (7, 8), (8, 8), (9, 8)):  # eye/beak details
        if 0 <= x < 16 and 0 <= y < 16:
            pass
    g[6][8] = "K"
    g[7][9] = "W"; g[7][10] = "W"
    g[14][6] = "W"; g[14][10] = "W"
    return g


def tile_exit(open_=False):
    g = grid()
    if open_:
        rect(g, 2, 2, 13, 13, "G")
        rect(g, 3, 3, 12, 12, "K")
        for x, y in ((5, 8), (6, 8), (7, 8), (8, 8), (9, 8), (10, 8),
                     (8, 5), (8, 6), (8, 7), (8, 9), (8, 10), (8, 11),
                     (9, 6), (10, 5), (9, 10), (10, 11)):
            g[y][x] = "W"
    else:
        rect(g, 2, 2, 13, 13, "S")
        for x in (4, 7, 10, 13):
            rect(g, x, 3, x, 12, "R")
        rect(g, 3, 7, 12, 8, "S")
    return g


def tile_post(up=True):
    g = grid()
    if up:
        rect(g, 6, 1, 9, 14, "S")
        rect(g, 6, 1, 7, 14, "W")
        rect(g, 5, 3, 5, 12, "K"); rect(g, 10, 3, 10, 12, "K")
    else:
        circle(g, 8, 8, 5.0, "N")
        circle(g, 8, 8, 5.0, "D", only_if={"K"})
        for y in range(16):
            for x in range(16):
                dx, dy = x + 0.5 - 8, y + 0.5 - 8
                d = dx * dx + dy * dy
                if 16 <= d <= 30:
                    g[y][x] = "D"
                elif d < 16:
                    g[y][x] = "N"
    return g


def tile_green_lane():
    g = grid(16, 16, "g")
    for y in range(16):
        for x in range(16):
            if (y % 6) in (1, 2) and 2 <= x <= 13:
                g[y][x] = "G"
            if (y % 6) == 3 and 5 <= x <= 10:
                g[y][x] = "W"
    return g


def tile_slot_frame():
    g = grid(16, 16, "N")
    for i in range(16):
        g[0][i] = "P"; g[15][i] = "P"; g[i][0] = "P"; g[i][15] = "P"
    for x, y in ((3, 3), (12, 3), (3, 12), (12, 12)):
        g[y][x] = "P"
        g[y + (1 if y == 3 else -1)][x] = "K"
    return g


def tile_hole():
    g = grid()
    circle(g, 8, 8, 6.5, "D")
    circle(g, 8, 8, 5.0, "O")
    circle(g, 8, 8, 3.5, "K")
    return g


def tile_kicker():
    g = grid()
    circle(g, 8, 8, 6.0, "O")
    circle(g, 8, 8, 3.0, "W")
    circle(g, 8, 8, 1.5, "K")
    return g


def tile_lane(kind):
    g = grid()
    accent = "Y" if kind == "C" else "C"
    for y in range(3, 13, 4):
        for i in range(4):
            g[y + i][8 - i] = accent
            g[y + i][4 + i] = "W"
            g[y + i][11 + i - i - i + i] = "W" if False else accent
    # Draw a clear downward double chevron
    for i in range(4):
        for j in range(2):
            g[4 + i][4 + j + i] = "W"
            g[4 + i][11 - j - i] = "W"
    for i in range(4):
        g[9 + i][8 - i] = accent
        g[9 + i][7 + i] = accent
    return g


def tile_bonus_lamp(num, color):
    g = grid()
    circle(g, 8, 8, 6.3, color)
    text(g, str(num), 5, 4, "W")
    return g


def tile_floor_brick(state):
    g = grid()
    if state == "gone":
        for x, y in ((4, 5), (11, 10), (7, 12)):
            g[y][x] = "N"
        return g
    rect(g, 1, 3, 14, 12, "B")
    rect(g, 2, 3, 13, 4, "W")
    rect(g, 1, 12, 14, 12, "K")
    if state == "crack":
        for x, y in ((5, 5), (6, 6), (7, 6), (8, 7), (9, 8), (10, 8), (10, 9), (7, 9), (6, 10), (5, 10)):
            g[y][x] = "K"
    return g


def tile_exit_arrow(left=True):
    g = grid()
    if left:
        for x, y in ((3, 8), (4, 7), (4, 8), (4, 9), (5, 6), (5, 7), (5, 8), (5, 9), (5, 10),
                     (6, 5), (6, 6), (6, 7), (6, 8), (6, 9), (6, 10), (6, 11),
                     (7, 8), (8, 8), (9, 8), (10, 8), (11, 8), (7, 7), (8, 7), (9, 7), (10, 7), (11, 7)):
            g[y][x] = "R"
        for x in range(7, 12):
            g[8][x] = "W"
    else:
        for x, y in ((12, 8), (11, 7), (11, 8), (11, 9), (10, 6), (10, 7), (10, 8), (10, 9), (10, 10),
                     (9, 5), (9, 6), (9, 7), (9, 8), (9, 9), (9, 10), (9, 11),
                     (8, 8), (7, 8), (6, 8), (5, 8), (4, 8), (8, 7), (7, 7), (6, 7), (5, 7), (4, 7)):
            g[y][x] = "R"
        for x in range(4, 9):
            g[8][x] = "W"
    return g


def tile_cage_bar():
    g = grid()
    for x in (2, 5, 8, 11, 14):
        rect(g, x, 0, x + 1, 15, "P")
    rect(g, 0, 1, 15, 1, "P")
    return g


def tile_cage_wall():
    g = grid(16, 16, "P")
    rect(g, 0, 0, 15, 1, "R")
    rect(g, 0, 14, 15, 15, "R")
    for x in (3, 8, 13):
        g[7][x] = "W"; g[8][x] = "W"
    return g


def tile_lane_gap():
    g = grid()
    rect(g, 0, 0, 2, 15, "B")
    rect(g, 13, 0, 15, 15, "B")
    rect(g, 3, 0, 3, 15, "C")
    rect(g, 12, 0, 12, 15, "C")
    return g


def tile_drain():
    g = grid()
    for x in (2, 6, 10, 14):
        rect(g, x, 0, x + 1, 15, "N")
    rect(g, 0, 0, 15, 2, "D")
    return g


def tile_rail(vertical=True):
    g = grid()
    if vertical:
        rect(g, 7, 0, 7, 15, "S")
        rect(g, 8, 0, 8, 15, "W")
        for y in (3, 8, 13):
            g[y][8] = "S"
    else:
        rect(g, 0, 7, 15, 7, "S")
        rect(g, 0, 8, 15, 8, "W")
        for x in (3, 8, 13):
            g[8][x] = "S"
    return g


def tile_sling(left=True):
    g = grid()
    if left:
        for y in range(2, 15):
            width = (y - 2) * 12 // 12
            for x in range(1, 2 + width + 1):
                g[y][x] = "P"
        for y in range(3, 14):
            x = max(2, (y - 2))
            if x < 14:
                g[y][x] = "W"
        rect(g, 1, 2, 2, 14, "P")
    else:
        for y in range(2, 15):
            width = (y - 2) * 12 // 12
            for x in range(13 - width, 15):
                g[y][x] = "P"
        for y in range(3, 14):
            x = min(13, 15 - max(2, (y - 2)))
            if x > 1:
                g[y][x] = "W"
        rect(g, 13, 2, 14, 14, "P")
    return g


TILE_BUILDERS = [
    ("floor", tile_floor),
    ("wall", lambda: tile_wall(0)),
    ("wall2", lambda: tile_wall(1)),
    ("wall_dark", tile_wall_dark),
    ("hud_bg", tile_hud_bg),
    ("card_down", lambda: tile_card(True)),
    ("card_up", lambda: tile_card(False)),
    ("target_up", lambda: tile_target(True)),
    ("target_down", lambda: tile_target(False)),
    ("lamp_off", lambda: tile_lamp(False)),
    ("lamp_on", lambda: tile_lamp(True)),
    ("slot_3", lambda: tile_slot("3")),
    ("slot_7", lambda: tile_slot("7")),
    ("slot_star", lambda: tile_slot("star")),
    ("egg", tile_egg),
    ("chick", tile_chick),
    ("exit_closed", lambda: tile_exit(False)),
    ("exit_open", lambda: tile_exit(True)),
    ("post_up", lambda: tile_post(True)),
    ("post_down", lambda: tile_post(False)),
    ("green_lane", tile_green_lane),
    ("slot_frame", tile_slot_frame),
    ("hole", tile_hole),
    ("kicker", tile_kicker),
    ("lane_l", lambda: tile_lane("L")),
    ("lane_c", lambda: tile_lane("C")),
    ("lane_r", lambda: tile_lane("R")),
    ("bonus_l1_blue", lambda: tile_bonus_lamp(1, "B")),
    ("bonus_l1_pink", lambda: tile_bonus_lamp(1, "P")),
    ("bonus_l1_gold", lambda: tile_bonus_lamp(1, "O")),
    ("bonus_l2_blue", lambda: tile_bonus_lamp(2, "B")),
    ("bonus_l2_pink", lambda: tile_bonus_lamp(2, "P")),
    ("bonus_l2_gold", lambda: tile_bonus_lamp(2, "O")),
    ("bonus_l3_blue", lambda: tile_bonus_lamp(3, "B")),
    ("bonus_l3_pink", lambda: tile_bonus_lamp(3, "P")),
    ("bonus_l3_gold", lambda: tile_bonus_lamp(3, "O")),
    ("floor_full", lambda: tile_floor_brick("full")),
    ("floor_crack", lambda: tile_floor_brick("crack")),
    ("floor_gone", lambda: tile_floor_brick("gone")),
    ("exit_arrow_l", lambda: tile_exit_arrow(True)),
    ("exit_arrow_r", lambda: tile_exit_arrow(False)),
    ("cage_bar", tile_cage_bar),
    ("cage_wall", tile_cage_wall),
    ("lane_gap", tile_lane_gap),
    ("drain", tile_drain),
    ("rail_v", lambda: tile_rail(True)),
    ("rail_h", lambda: tile_rail(False)),
    ("sling_l", lambda: tile_sling(True)),
    ("sling_r", lambda: tile_sling(False)),
]

GID = {name: i + 1 for i, (name, _) in enumerate(TILE_BUILDERS)}
TILES = {GID[name]: builder() for name, builder in TILE_BUILDERS}

# ---------------------------------------------------------------------------
# Sprites
# ---------------------------------------------------------------------------
def draw_tapered_capsule(g, x0, y0, x1, y1, r0, r1):
    """Flipper paddle: thick round pivot at (x0, y0), narrow rounded tip at (x1, y1)."""
    dx, dy = x1 - x0, y1 - y0
    len2 = dx * dx + dy * dy
    for py in range(16):
        for px in range(16):
            cx, cy = px + 0.5, py + 0.5
            if len2 <= 0.0001:
                t = 0.0
            else:
                t = ((cx - x0) * dx + (cy - y0) * dy) / len2
                t = max(0.0, min(1.0, t))
            qx, qy = x0 + t * dx, y0 + t * dy
            radius = r0 + (r1 - r0) * t
            d = math.hypot(cx - qx, cy - qy)
            if d <= radius + 1.0:
                g[py][px] = "K"
            if d <= radius:
                g[py][px] = "C"
            if d <= max(0.45, radius - 0.95):
                g[py][px] = "W"


def make_ball():
    g = grid(16, 16, ".")
    for y in range(16):
        for x in range(16):
            d = math.hypot(x + 0.5 - 8, y + 0.5 - 8)
            if d <= 6.0:
                g[y][x] = "K"
            if d <= 5.0:
                g[y][x] = "W" if not (x + y > 16) else "S"
            if d <= 4.6 and x + y > 16:
                g[y][x] = "S"
            if d <= 4.0 and x + y <= 12:
                g[y][x] = "W"
    return g


def make_flipper_narrow(side, state):
    # Pivot is the wide end at the outer cabinet edge; the tip points inward.
    dy = NARROW["FL_DOWN_DY"] if state == "down" else NARROW["FL_UP_DY"]
    g = grid(16, 16, ".")
    x0, y0, x1, y1 = 1.5, 8.0 - dy / 2.0, 14.5, 8.0 + dy / 2.0
    draw_tapered_capsule(g, x0, y0, x1, y1, 3.0, 1.35)
    if side == "r":
        g = [list(reversed(row)) for row in g]
    return g


def make_flipper_wide(side, state, part="base"):
    # Two 16x16 pieces form a 28 px flipper: base = wide pivot half, tip = narrow half.
    dy = WIDE["FL_DOWN_DY"] if state == "down" else WIDE["FL_UP_DY"]
    half_dy = dy * 0.25
    g = grid(16, 16, ".")
    x0, y0, x1, y1 = 1.2, 8.0 - half_dy, 14.8, 8.0 + half_dy
    if part == "base":
        draw_tapered_capsule(g, x0, y0, x1, y1, 3.0, 2.15)
    else:
        draw_tapered_capsule(g, x0, y0, x1, y1, 2.15, 1.35)
    if side == "r":
        g = [list(reversed(row)) for row in g]
    return g


def make_plunger(pull=False):
    g = grid(16, 16, ".")
    off = 4 if pull else 0
    rect(g, 4, 1 + off, 11, 4 + off, "W")
    rect(g, 5, 2 + off, 10, 3 + off, "P")
    rect(g, 7, 5 + off, 8, 13, "P")
    for y in range(6 + off, 14, 2):
        g[y][6] = "W"; g[y][9] = "W"
    rect(g, 5, 14, 10, 15, "K")
    return g


def make_bumper(kind, hit=False):
    g = grid(16, 16, ".")
    ring = {"pink": "P", "gold": "Y"}[kind]
    if hit:
        ring = "C"
    circle(g, 8, 8, 7.4, "K")
    circle(g, 8, 8, 6.4, ring)
    circle(g, 8, 8, 4.2, "W")
    # tiny "100" mark using K dots inside white disc
    for x, y in ((5, 7), (5, 8), (6, 8), (9, 7), (10, 7), (9, 8), (10, 8), (9, 9), (10, 9)):
        g[y][x] = "K"
    return g


def make_slot_target():
    g = grid(16, 16, ".")
    rect(g, 2, 6, 13, 9, "K")
    rect(g, 3, 7, 12, 8, "P")
    rect(g, 5, 7, 8, 7, "W")
    return g


def make_bonus_player():
    g = grid(16, 16, ".")
    # carrier platform / rail
    rect(g, 1, 2, 14, 3, "K")
    rect(g, 2, 2, 13, 2, "W")
    # little pilot with cap
    rect(g, 5, 5, 10, 7, "K")
    rect(g, 6, 5, 9, 6, "W")
    rect(g, 6, 7, 9, 10, "K")
    rect(g, 6, 7, 6, 10, "O")
    rect(g, 9, 7, 9, 10, "O")
    rect(g, 7, 8, 8, 9, "W")
    rect(g, 5, 11, 5, 13, "K"); rect(g, 10, 11, 10, 13, "K")
    return g


def make_lady():
    g = grid(16, 16, ".")
    circle(g, 8, 4.5, 3.0, "K")
    circle(g, 8, 4.5, 2.0, "W")
    rect(g, 6, 7, 9, 12, "K")
    rect(g, 7, 7, 8, 11, "P")
    rect(g, 4, 8, 5, 12, "K"); rect(g, 10, 8, 11, 12, "K")
    rect(g, 4, 9, 5, 11, "P"); rect(g, 10, 9, 11, 11, "P")
    rect(g, 6, 13, 7, 14, "K"); rect(g, 8, 13, 9, 14, "K")
    return g


CELL_SPRITE_GIDS = [
    6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
    28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39,
]

SPR = {
    "ball": make_ball,
    "flipper_l_down": lambda: make_flipper_narrow("l", "down"),
    "flipper_l_up": lambda: make_flipper_narrow("l", "up"),
    "flipper_r_down": lambda: make_flipper_narrow("r", "down"),
    "flipper_r_up": lambda: make_flipper_narrow("r", "up"),
    "plunger_idle": lambda: make_plunger(False),
    "plunger_pull": lambda: make_plunger(True),
    "bumper_pink_idle": lambda: make_bumper("pink", False),
    "bumper_pink_hit": lambda: make_bumper("pink", True),
    "bumper_gold_idle": lambda: make_bumper("gold", False),
    "bumper_gold_hit": lambda: make_bumper("gold", True),
    "slot_target": make_slot_target,
    "bonus_player": make_bonus_player,
    "lady": make_lady,
}
WIDE_SPR = dict(SPR)
WIDE_SPR.update({
    "flipper_l_down": lambda: make_flipper_wide("l", "down"),
    "flipper_l_up": lambda: make_flipper_wide("l", "up"),
    "flipper_r_down": lambda: make_flipper_wide("r", "down"),
    "flipper_r_up": lambda: make_flipper_wide("r", "up"),
    "flipper_tip_l_down": lambda: make_flipper_wide("l", "down", "tip"),
    "flipper_tip_l_up": lambda: make_flipper_wide("l", "up", "tip"),
    "flipper_tip_r_down": lambda: make_flipper_wide("r", "down", "tip"),
    "flipper_tip_r_up": lambda: make_flipper_wide("r", "up", "tip"),
})

SPRITE_IDS = {
    "ball": 10,
    "flipper_l_down": 11, "flipper_l_up": 12,
    "flipper_r_down": 13, "flipper_r_up": 14,
    "plunger_idle": 15, "plunger_pull": 16,
    "bumper_pink_idle": 17, "bumper_pink_hit": 18,
    "bumper_gold_idle": 19, "bumper_gold_hit": 20,
    "slot_target": 21, "bonus_player": 22, "lady": 23,
    "flipper_tip_l_down": 24, "flipper_tip_l_up": 25,
    "flipper_tip_r_down": 26, "flipper_tip_r_up": 27,
}
CELL_SPRITE_ID_BY_GID = {}
for i, gid in enumerate(CELL_SPRITE_GIDS):
    CELL_SPRITE_ID_BY_GID[gid] = 30 + i
CELL_SPRITE_NAME_BY_GID = {GID[name]: name for name, _ in TILE_BUILDERS}

# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
def quantize_rgb(port, rgb):
    if port == "gb":
        r, g, b = rgb
        light = (r * 299 + g * 587 + b * 114) // 1000
        shade = 0 if light >= 224 else 1 if light >= 160 else 2 if light >= 80 else 3
        v = (255, 170, 85, 0)[shade]
        return (v, v, v)
    if port == "ngpc":
        r, g, b = rgb
        return tuple(round(c * 15 / 255) * 17 for c in (r, g, b))
    return tuple(rgb)


def validate_tile(port, name, art):
    pal = PALETTES[port]
    colors = set()
    for row in art:
        for ch in row:
            if ch == ".":
                continue
            if ch not in pal:
                raise ValueError(f"{port}:{name}: unknown char {ch!r}")
            colors.add(quantize_rgb(port, pal[ch]))
    if port == "gb":
        zero = quantize_rgb("gb", (255, 255, 255))
        colors.discard(zero)
        if len(colors) > 3:
            raise ValueError(f"gb tile {name} uses {len(colors)} non-sky shades")
    elif port == "ngpc":
        zero = quantize_rgb("ngpc", SKY["ngpc"])
        colors.discard(zero)
        if len(colors) > 3:
            raise ValueError(f"ngpc tile {name} uses {len(colors)} colors: {colors}")
    else:
        if len(colors) > 15:
            raise ValueError(f"snes tile {name} uses {len(colors)} colors")


def validate_sprite(port, name, art):
    pal = PALETTES[port]
    if len(art) != 16 or any(len(r) != 16 for r in art):
        raise ValueError(f"sprite {name} must be 16x16")
    if port in ("gb", "ngpc"):
        colors = set()
        for row in art:
            for ch in row:
                if ch != ".":
                    colors.add(quantize_rgb(port, pal[ch]))
        if len(colors) > 3:
            raise ValueError(f"{port} sprite {name} uses {len(colors)} opaque colors (max 3)")


def to_rgba(port, art, transparent_dot=True):
    pal = PALETTES[port]
    rows = []
    for row in art:
        out = []
        for ch in row:
            if ch == ".":
                out.append(T if transparent_dot else (255, 0, 255, 255))
            else:
                r, g, b = pal[ch]
                out.append((r, g, b, 255))
        rows.append(out)
    return rows


# ---------------------------------------------------------------------------
# Layout (shared with gameplay .maco through config/layout.maco)
# ---------------------------------------------------------------------------
WIDE = {
    "PF_L": 96, "PF_R": 304, "PF_T": 16, "PF_B": 226, "CX": 200,
    "LANE_L_X": 168, "LANE_C_X": 200, "LANE_R_X": 232,
    "LANE_SENSOR_Y": 58, "LANE_LOCK_OFF_Y": 72,
    "A_LIGHTS": 8,
    "A_LIGHT_X": 104, "A_LIGHT_Y0": 56, "A_LIGHT_DY": 16,
    "A_LIGHT_ZL": 112, "A_LIGHT_ZR": 126, "A_LIGHT_ZT": 48, "A_LIGHT_ZB": 168, "A_LIGHT_CD": 14,
    "A_TGT_X": 120, "A_TGT_Y0": 72, "A_TGT_DY": 16, "A_TGT_R": 10,
    "A_CNT_X": 136, "A_CNT_Y": 56, "A_CNT_R": 10,
    "A_GREEN_X0": 248, "A_GREEN_X1": 274, "A_GREEN_Y0": 48, "A_GREEN_Y1": 104, "A_GREEN_CD": 24,
    "A_REEL_X0": 184, "A_REEL_Y": 136, "A_REEL_DX": 16,
    "SLOT_TGT_XMIN": 172, "SLOT_TGT_XMAX": 228, "SLOT_TGT_Y": 122, "SLOT_TGT_R": 10,
    "A_KICK_X": 280, "A_KICK_Y": 62,
    # Flippers: pivot at outer wide end; rest ~27 deg down, active ~23 deg up (arc ~50 deg).
    "FL_PIV_LX": 164, "FL_PIV_LY": 198, "FL_PIV_RX": 236, "FL_PIV_RY": 198,
    "FL_LEN": 28, "FL_DOWN_DY": 14, "FL_UP_DY": -12, "FL_RADIUS": 3,
    "FL_L_BASE_DOWN_X": 171, "FL_L_BASE_DOWN_Y": 202,
    "FL_L_BASE_UP_X": 171, "FL_L_BASE_UP_Y": 195,
    "FL_R_BASE_DOWN_X": 229, "FL_R_BASE_DOWN_Y": 202,
    "FL_R_BASE_UP_X": 229, "FL_R_BASE_UP_Y": 195,
    "FL_L_TIP_DOWN_X": 185, "FL_L_TIP_DOWN_Y": 209,
    "FL_L_TIP_UP_X": 185, "FL_L_TIP_UP_Y": 189,
    "FL_R_TIP_DOWN_X": 215, "FL_R_TIP_DOWN_Y": 209,
    "FL_R_TIP_UP_X": 215, "FL_R_TIP_UP_Y": 189,
    "SLING_L_X": 136, "SLING_L_Y": 184, "SLING_R_X": 248, "SLING_R_Y": 184, "SLING_R": 12,
    "B_CARD_X0": 168, "B_CARD_Y": 24, "B_CARD_DX": 16, "B_CARD_ZONE": 9,
    "B_TGT_X": 104, "B_TGT_Y0": 72, "B_TGT_DY": 16, "B_TGT_R": 10,
    "B_TGT_X2": 104, "B_TGT_Y2": 72,
    "B_CHICK_X0": 168, "B_CHICK_DX": 32, "B_CHICK_Y": 184, "B_CHICK_R": 10,
    "B_POST_CX": 200, "B_POST_Y": 201, "B_POST_HALF": 16, "B_POST_H": 12,
    "B_HOLE_X": 280, "B_HOLE_Y": 56, "B_HOLE_R": 9,
    "B_EXIT_X": 280, "B_EXIT_Y": 104, "B_EXIT_R": 9,
    "B_STOP_L_X": 112, "B_STOP_L_Y": 202, "B_STOP_R_X": 260, "B_STOP_R_Y": 202, "B_STOP_R": 10,
    "DIV_X": 272, "DIV_TOP": 112,
    "LANE_X": 296, "LANE_SPAWN_X": 296, "LANE_SPAWN_Y": 208, "LANE_TOP_Y": 114,
    "PLUNGER_X": 296, "PLUNGER_Y": 219,
    "A_ENTRY_Y": 26, "B_ENTRY_Y": 24, "B_EXIT_UP_Y": 15, "A_FROM_B_Y": 214,
    "C_LAMPS_ROWS": 4,
    "C_LAMP_X0": 168, "C_LAMP_Y0": 88, "C_LAMP_DX": 32, "C_LAMP_DY": 16,
    "C_FLOOR_X0": 168, "C_FLOOR_Y": 56, "C_FLOOR_DX": 32,
    "C_LADY_Y": 42, "C_LADY_XMIN": 156, "C_LADY_XMAX": 244, "C_LADY_SPEED": 1, "C_LADY_FALL_DY": 2,
    "C_PLAYER_Y": 204, "C_PLAYER_XMIN": 108, "C_PLAYER_XMAX": 292, "C_PLAYER_HALF": 12, "C_PLAYER_SPEED": 3,
    "C_DELIVER_L": 116, "C_DELIVER_R": 284,
    "C_EXIT_Y0": 100, "C_EXIT_Y1": 184,
    "C_TOP": 68, "C_BOTTOM": 226,
    "C_BALL_X": 200, "C_BALL_Y": 156, "C_BALL_VX": 32, "C_BALL_VY": 34,
    "C_BMP_L_X": 136, "C_BMP_L_Y": 112, "C_BMP_R_X": 264, "C_BMP_R_Y": 112,
    "A_BMP_X": 200, "A_BMP_Y": 88,
    "B_BMP0_X": 152, "B_BMP0_Y": 84, "B_BMP1_X": 200, "B_BMP1_Y": 100, "B_BMP2_X": 248, "B_BMP2_Y": 84,
    "CELL_B_EXIT_X": 280, "CELL_B_EXIT_Y": 104,
    "CELL_B_POST_X": 200, "CELL_B_POST_Y": 200,
    "CELL_B_HOLE_X": 280, "CELL_B_HOLE_Y": 56,
}

NARROW = {
    "PF_L": 16, "PF_R": 144, "PF_T": 120, "PF_B": 226, "CX": 80,
    "LANE_L_X": 40, "LANE_C_X": 72, "LANE_R_X": 104,
    "LANE_SENSOR_Y": 146, "LANE_LOCK_OFF_Y": 152,
    "A_LIGHTS": 4,
    "A_LIGHT_X": 24, "A_LIGHT_Y0": 136, "A_LIGHT_DY": 16,
    "A_LIGHT_ZL": 16, "A_LIGHT_ZR": 36, "A_LIGHT_ZT": 128, "A_LIGHT_ZB": 192, "A_LIGHT_CD": 14,
    "A_TGT_X": 40, "A_TGT_Y0": 136, "A_TGT_DY": 16, "A_TGT_R": 9,
    "A_CNT_X": 56, "A_CNT_Y": 136, "A_CNT_R": 9,
    "A_GREEN_X0": 124, "A_GREEN_X1": 144, "A_GREEN_Y0": 128, "A_GREEN_Y1": 176, "A_GREEN_CD": 24,
    "A_REEL_X0": 72, "A_REEL_Y": 168, "A_REEL_DX": 16,
    "SLOT_TGT_XMIN": 58, "SLOT_TGT_XMAX": 110, "SLOT_TGT_Y": 157, "SLOT_TGT_R": 9,
    "A_KICK_X": 120, "A_KICK_Y": 140,
    # Flippers: pivot at outer wide end; rest ~27 deg down, active ~23 deg up (arc ~50 deg).
    "FL_PIV_LX": 58, "FL_PIV_LY": 204, "FL_PIV_RX": 102, "FL_PIV_RY": 204,
    "FL_LEN": 14, "FL_DOWN_DY": 7, "FL_UP_DY": -6, "FL_RADIUS": 2,
    "FL_L_BASE_DOWN_X": 65, "FL_L_BASE_DOWN_Y": 208,
    "FL_L_BASE_UP_X": 65, "FL_L_BASE_UP_Y": 201,
    "FL_R_BASE_DOWN_X": 95, "FL_R_BASE_DOWN_Y": 208,
    "FL_R_BASE_UP_X": 95, "FL_R_BASE_UP_Y": 201,
    "FL_L_TIP_DOWN_X": 65, "FL_L_TIP_DOWN_Y": 208,
    "FL_L_TIP_UP_X": 65, "FL_L_TIP_UP_Y": 201,
    "FL_R_TIP_DOWN_X": 95, "FL_R_TIP_DOWN_Y": 208,
    "FL_R_TIP_UP_X": 95, "FL_R_TIP_UP_Y": 201,
    "SLING_L_X": 24, "SLING_L_Y": 200, "SLING_R_X": 104, "SLING_R_Y": 184, "SLING_R": 11,
    "B_CARD_X0": 40, "B_CARD_Y": 120, "B_CARD_DX": 16, "B_CARD_ZONE": 8,
    "B_TGT_X": 24, "B_TGT_Y0": 136, "B_TGT_DY": 16, "B_TGT_R": 9,
    "B_TGT_X2": 40, "B_TGT_Y2": 136,
    "B_CHICK_X0": 56, "B_CHICK_DX": 16, "B_CHICK_Y": 184, "B_CHICK_R": 8,
    "B_POST_CX": 72, "B_POST_Y": 201, "B_POST_HALF": 17, "B_POST_H": 12,
    "B_HOLE_X": 104, "B_HOLE_Y": 136, "B_HOLE_R": 8,
    "B_EXIT_X": 104, "B_EXIT_Y": 168, "B_EXIT_R": 8,
    "B_STOP_L_X": 32, "B_STOP_L_Y": 204, "B_STOP_R_X": 94, "B_STOP_R_Y": 204, "B_STOP_R": 10,
    "DIV_X": 112, "DIV_TOP": 128,
    "LANE_X": 136, "LANE_SPAWN_X": 136, "LANE_SPAWN_Y": 210, "LANE_TOP_Y": 116,
    "PLUNGER_X": 136, "PLUNGER_Y": 218,
    "A_ENTRY_Y": 126, "B_ENTRY_Y": 120, "B_EXIT_UP_Y": 112, "A_FROM_B_Y": 214,
    "C_LAMPS_ROWS": 3,
    "C_LAMP_X0": 40, "C_LAMP_Y0": 152, "C_LAMP_DX": 32, "C_LAMP_DY": 16,
    "C_FLOOR_X0": 40, "C_FLOOR_Y": 136, "C_FLOOR_DX": 32,
    "C_LADY_Y": 124, "C_LADY_XMIN": 28, "C_LADY_XMAX": 116, "C_LADY_SPEED": 1, "C_LADY_FALL_DY": 2,
    "C_PLAYER_Y": 214, "C_PLAYER_XMIN": 38, "C_PLAYER_XMAX": 122, "C_PLAYER_HALF": 12, "C_PLAYER_SPEED": 2,
    "C_DELIVER_L": 42, "C_DELIVER_R": 118,
    "C_EXIT_Y0": 146, "C_EXIT_Y1": 198,
    "C_TOP": 146, "C_BOTTOM": 226,
    "C_BALL_X": 72, "C_BALL_Y": 146, "C_BALL_VX": 28, "C_BALL_VY": 28,
    "C_BMP_L_X": 24, "C_BMP_L_Y": 184, "C_BMP_R_X": 136, "C_BMP_R_Y": 184,
    "A_BMP_X": 80, "A_BMP_Y": 142,
    "B_BMP0_X": 60, "B_BMP0_Y": 146, "B_BMP1_X": 88, "B_BMP1_Y": 148, "B_BMP2_X": 74, "B_BMP2_Y": 164,
    "CELL_B_EXIT_X": 104, "CELL_B_EXIT_Y": 168,
    "CELL_B_POST_X": 72, "CELL_B_POST_Y": 200,
    "CELL_B_HOLE_X": 104, "CELL_B_HOLE_Y": 136,
}

# GBA: the 160 px narrow playfield is shifted three 16 px cells right so it
# sits centred in the 240 px screen (the top HUD background moves with it).
GBA_SHIFT_X = 48
GBA_X_KEYS = (
    "PF_L", "PF_R", "CX", "LANE_L_X", "LANE_C_X", "LANE_R_X",
    "A_LIGHT_X", "A_LIGHT_ZL", "A_LIGHT_ZR", "A_TGT_X", "A_CNT_X",
    "A_GREEN_X0", "A_GREEN_X1", "A_REEL_X0", "SLOT_TGT_XMIN", "SLOT_TGT_XMAX",
    "A_KICK_X", "FL_PIV_LX", "FL_PIV_RX",
    "FL_L_BASE_DOWN_X", "FL_L_BASE_UP_X", "FL_R_BASE_DOWN_X", "FL_R_BASE_UP_X",
    "FL_L_TIP_DOWN_X", "FL_L_TIP_UP_X", "FL_R_TIP_DOWN_X", "FL_R_TIP_UP_X",
    "SLING_L_X", "SLING_R_X", "B_CARD_X0", "B_TGT_X", "B_TGT_X2",
    "B_CHICK_X0", "B_POST_CX", "B_HOLE_X", "B_EXIT_X", "B_STOP_L_X", "B_STOP_R_X",
    "DIV_X", "LANE_X", "LANE_SPAWN_X", "PLUNGER_X",
    "C_LAMP_X0", "C_FLOOR_X0", "C_LADY_XMIN", "C_LADY_XMAX",
    "C_PLAYER_XMIN", "C_PLAYER_XMAX", "C_DELIVER_L", "C_DELIVER_R",
    "C_BALL_X", "C_BMP_L_X", "C_BMP_R_X", "A_BMP_X",
    "B_BMP0_X", "B_BMP1_X", "B_BMP2_X",
    "CELL_B_EXIT_X", "CELL_B_POST_X", "CELL_B_HOLE_X",
)
GBA = dict(NARROW)
for _key in GBA_X_KEYS:
    GBA[_key] += GBA_SHIFT_X

# Verify regular cell grids stay inside narrow/wide maps where expected
LAYOUT_MACO_HEADER = """// Generated by make_assets.py - shared table geometry (do not edit by hand).
#if MACONDO_SNES || MACONDO_DESKTOP || MACONDO_GENESIS || MACONDO_N64
#define WIDE_VIEW 1
"""


def emit_layout():
    lines = [LAYOUT_MACO_HEADER.rstrip("\n")]
    for key, value in WIDE.items():
        lines.append(f"#define {key} {value}")
    lines.append("#elif MACONDO_GBA")
    lines.append("#define WIDE_VIEW 0")
    for key, value in GBA.items():
        lines.append(f"#define {key} {value}")
    lines.append("#else")
    lines.append("#define WIDE_VIEW 0")
    for key, value in NARROW.items():
        lines.append(f"#define {key} {value}")
    lines.append("#endif")
    lines.append("")
    # Cell functions vary slightly for narrow two-column target bank.
    (ROOT / "config").mkdir(parents=True, exist_ok=True)
    (ROOT / "config" / "layout.maco").write_text("\n".join(lines), encoding="ascii")


# ---------------------------------------------------------------------------
# Map builders
# ---------------------------------------------------------------------------
def blank_map(fill=GID["floor"]):
    return [fill] * (40 * 15)


def put(data, x, y, gid):
    if 0 <= x < 40 and 0 <= y < 15:
        if isinstance(gid, str):
            gid = GID[gid]
        data[y * 40 + x] = gid


def dynamic_cell_cells_wide(scene):
    cells = []
    if scene == "a":
        cells += [(6, 3 + i) for i in range(8)]
        cells += [(7, 4 + i) for i in range(4)]
        cells += [(11, 8), (12, 8), (13, 8)]
    elif scene == "b":
        cells += [(10 + i, 1) for i in range(5)]
        cells += [(6, 4 + i) for i in range(7)]
        cells += [(10, 11), (12, 11), (14, 11)]
        cells += [(12, 12), (17, 6)]
    else:
        cells += [(x, 5 + r) for r in range(4) for x in (10, 12, 14)]
        cells += [(10, 3), (12, 3), (14, 3)]
    return cells


def build_widescreen_map(scene, blank_dynamic=False):
    data = blank_map()
    # Hidden off-view columns 20..39
    for y in range(15):
        for x in range(20, 40):
            put(data, x, y, "floor")
    # Sidebar cols 0..3 HUD, col 4 border
    for y in range(15):
        for x in range(4):
            put(data, x, y, "hud_bg")
        put(data, 4, y, "wall_dark")
        put(data, 5, y, "wall")
        put(data, 19, y, "wall")
        for x in range(6, 19):
            put(data, x, y, "floor")
    # Top / bottom borders
    for x in range(5, 20):
        put(data, x, 0, "wall2" if x in (5, 19) else "wall")
        put(data, x, 14, "wall2" if x in (5, 19) else "wall")
    for x in range(6, 19):
        put(data, x, 1, "floor")
        put(data, x, 13, "floor")
    if scene == "a":
        for x in (10, 12, 14):
            put(data, x, 1, {"10": "lane_l", "12": "lane_c", "14": "lane_r"}[str(x)])
        for y in (1, 2):
            put(data, 11, y, "rail_v")
            put(data, 13, y, "rail_v")
        for i in range(8):
            put(data, 6, 3 + i, "lamp_off")
        for i in range(4):
            put(data, 7, 4 + i, "target_up")
        put(data, 8, 3, "target_up")  # counter target
        for y in (3, 4, 5):
            put(data, 16, y, "green_lane")
        put(data, 17, 3, "kicker")
        for i, g in enumerate(("slot_3", "slot_7", "slot_star")):
            put(data, 11 + i, 8, g)
        for x in (10, 12, 13, 14):
            put(data, x, 7, "slot_frame")
        put(data, 10, 8, "slot_frame"); put(data, 14, 8, "slot_frame")
        put(data, 8, 11, "sling_l"); put(data, 15, 11, "sling_r")
        for x in range(10, 15):
            put(data, x, 14, "drain")
    elif scene == "b":
        for x in range(10, 15):
            put(data, x, 0, "lane_gap")
            put(data, x, 1, "card_down")
        put(data, 17, 3, "hole")
        put(data, 17, 6, "exit_closed")
        for i in range(7):
            put(data, 6, 4 + i, "target_up")
        for x in (10, 12, 14):
            put(data, x, 11, "egg")
        put(data, 12, 12, "post_down")
        put(data, 8, 11, "sling_l"); put(data, 15, 11, "sling_r")
        for y in range(7, 14):
            put(data, 17, y, "wall_dark")
            put(data, 18, y, "floor")
        put(data, 18, 7, "lane_gap")
        for x in range(10, 15):
            put(data, x, 14, "drain")
    elif scene == "c":
        for x in range(6, 19):
            put(data, x, 1, "cage_wall")
        put(data, 6, 2, "cage_wall")
        put(data, 18, 2, "cage_wall")
        for x in range(7, 18):
            put(data, x, 2, "cage_bar")
        for x in (10, 12, 14):
            put(data, x, 3, "floor_full")
        for r in range(4):
            for ci, x in enumerate((10, 12, 14)):
                put(data, x, 5 + r, ("bonus_l1_blue", "bonus_l2_blue", "bonus_l3_blue")[ci])
        put(data, 6, 9, "exit_arrow_l")
        put(data, 18, 9, "exit_arrow_r")
        # decorative pillars
        for y in range(4, 14):
            put(data, 7, y, "floor")
    if blank_dynamic:
        for (x, y) in dynamic_cell_cells_wide(scene):
            put(data, x, y, "floor")
    return data


def build_narrow_map(scene):
    data = blank_map()
    for y in range(15):
        for x in range(10, 40):
            put(data, x, y, "floor")
    for y in (5, 6):
        for x in range(10):
            put(data, x, y, "hud_bg")
    for y in range(7, 15):
        put(data, 0, y, "wall")
        put(data, 9, y, "wall")
        for x in range(1, 9):
            put(data, x, y, "floor")
    if scene == "a":
        for x in (1, 3, 5, 7, 8):
            put(data, x, 7, "wall2")
        put(data, 2, 7, "lane_l"); put(data, 4, 7, "lane_c"); put(data, 6, 7, "lane_r")
        for i in range(4):
            put(data, 1, 8 + i, "lamp_off")
            put(data, 2, 8 + i, "target_up")
        put(data, 3, 8, "target_up")  # counter
        for i, g in enumerate(("slot_3", "slot_7", "slot_star")):
            put(data, 4 + i, 10, g)
        for y in (8, 9, 10):
            put(data, 8, y, "green_lane")
        put(data, 7, 8, "kicker")
        put(data, 1, 12, "sling_l"); put(data, 8, 12, "sling_r")
        for x in range(3, 7):
            put(data, x, 14, "drain")
    elif scene == "b":
        put(data, 1, 7, "wall2"); put(data, 7, 7, "wall2")
        for x in range(2, 7):
            put(data, x, 7, "card_down")
        put(data, 8, 7, "lane_gap")
        for i in range(4):
            put(data, 1, 8 + i, "target_up")
        for i in range(3):
            put(data, 2, 8 + i, "target_up")
        put(data, 6, 8, "hole")
        put(data, 6, 10, "exit_closed")
        for x in (3, 4, 5):
            put(data, x, 11, "egg")
        put(data, 4, 12, "post_down")
        put(data, 1, 12, "sling_l"); put(data, 6, 11, "sling_r")
        for y in range(8, 14):
            put(data, 7, y, "wall_dark")
            put(data, 8, y, "floor")
        for x in range(4, 6):
            put(data, x, 14, "drain")
    elif scene == "c":
        for x in range(1, 9):
            put(data, x, 7, "cage_wall")
        for x in (1, 3, 5, 7, 8):
            put(data, x, 8, "cage_bar")
        for x in (2, 4, 6):
            put(data, x, 8, "floor_full")
        for r in range(3):
            for ci, x in enumerate((2, 4, 6)):
                put(data, x, 9 + r, ("bonus_l1_blue", "bonus_l2_blue", "bonus_l3_blue")[ci])
        put(data, 1, 9, "exit_arrow_l")
        put(data, 8, 9, "exit_arrow_r")
        put(data, 8, 14, "wall2")
        # Dynamic bonus cells are patched at runtime (map_set). Leave the base
        # map clean so the same map doubles as the narrow title screen backdrop.
        for x in (2, 4, 6):
            put(data, x, 8, "floor")
            for r in range(3):
                put(data, x, 9 + r, "floor")
    return data


def shift_map_xy(data, dx_cols, dy_rows, clear_hud_rows=False):
    out = blank_map()
    for y in range(15):
        sy = y - dy_rows
        if sy < 0 or sy >= 15:
            continue
        if clear_hud_rows and sy < 7:
            continue
        for x in range(40):
            sx = x - dx_cols
            if 0 <= sx < 40:
                out[y * 40 + x] = data[sy * 40 + sx]
    return out


def shift_map_right(data, columns):
    return shift_map_xy(data, columns, 0)


# NES: 256x240 with cam_y=0. Shift the 160x128 narrow board right 3 tiles
# (+48 px) and up 3 tiles (-48 px) so it sits centered at x=48..208, y=64..192
# below the overscan-safe top HUD (y=8..24).
NES_SHIFT_X = 48
NES_SHIFT_Y = -48
NES_X_KEYS = GBA_X_KEYS
NES_Y_KEYS = (
    "PF_T", "PF_B", "LANE_SENSOR_Y", "LANE_LOCK_OFF_Y",
    "A_LIGHT_Y0", "A_LIGHT_ZT", "A_LIGHT_ZB", "A_TGT_Y0", "A_CNT_Y",
    "A_GREEN_Y0", "A_GREEN_Y1", "A_REEL_Y", "SLOT_TGT_Y", "A_KICK_Y",
    "FL_PIV_LY", "FL_PIV_RY",
    "FL_L_BASE_DOWN_Y", "FL_L_BASE_UP_Y", "FL_R_BASE_DOWN_Y", "FL_R_BASE_UP_Y",
    "FL_L_TIP_DOWN_Y", "FL_L_TIP_UP_Y", "FL_R_TIP_DOWN_Y", "FL_R_TIP_UP_Y",
    "SLING_L_Y", "SLING_R_Y", "B_CARD_Y", "B_TGT_Y0", "B_TGT_Y2",
    "B_CHICK_Y", "B_POST_Y", "B_HOLE_Y", "B_EXIT_Y", "B_STOP_L_Y", "B_STOP_R_Y",
    "DIV_TOP", "LANE_SPAWN_Y", "LANE_TOP_Y", "PLUNGER_Y",
    "A_ENTRY_Y", "B_ENTRY_Y", "B_EXIT_UP_Y", "A_FROM_B_Y",
    "C_LAMP_Y0", "C_FLOOR_Y", "C_LADY_Y", "C_PLAYER_Y",
    "C_EXIT_Y0", "C_EXIT_Y1", "C_TOP", "C_BOTTOM", "C_BALL_Y",
    "C_BMP_L_Y", "C_BMP_R_Y", "A_BMP_Y",
    "B_BMP0_Y", "B_BMP1_Y", "B_BMP2_Y",
    "CELL_B_EXIT_Y", "CELL_B_POST_Y", "CELL_B_HOLE_Y",
)


def write_tiled_files():
    for port in ("snes", "gb", "ngpc", "gba", "nes"):
        img_dir = "ngpc" if port in ("gba", "nes") else port
        tsj = {
            "type": "tileset",
            "name": f"pinball_tiles_{port}",
            "tilewidth": 16,
            "tileheight": 16,
            "columns": len(TILE_BUILDERS),
            "tilecount": len(TILE_BUILDERS),
            "image": f"../{img_dir}/pinball_tiles.png",
            "imagewidth": len(TILE_BUILDERS) * 16,
            "imageheight": 16,
            "tiles": [
                {"id": gid - 1,
                 "properties": [{"name": "solid", "type": "bool",
                                 "value": name in ("wall", "wall2", "wall_dark", "wall", "cage_wall")}]}
                for gid, name in ((gid, name) for name, gid in GID.items())
            ],
        }
        (ROOT / "assets" / "maps").mkdir(parents=True, exist_ok=True)
        (ROOT / "assets" / "maps" / f"pinball_tiles_{port}.tsj").write_text(json.dumps(tsj, indent=2) + "\n", encoding="utf-8")
        for suffix, scene in (("a", "a"), ("b", "b"), ("c", "c")):
            if port == "snes":
                data = build_widescreen_map(scene, blank_dynamic=True)
            elif port == "gba":
                data = shift_map_right(build_narrow_map(scene), GBA_SHIFT_X // 16)
            elif port == "nes":
                data = shift_map_xy(build_narrow_map(scene), NES_SHIFT_X // 16, NES_SHIFT_Y // 16, clear_hud_rows=True)
            else:
                data = build_narrow_map(scene)
            doc = {
                "type": "map", "version": "1.10", "tiledversion": "1.10",
                "orientation": "orthogonal", "renderorder": "right-down",
                "width": 40, "height": 15, "tilewidth": 16, "tileheight": 16,
                "infinite": False,
                "tilesets": [{"firstgid": 1, "source": f"pinball_tiles_{port}.tsj"}],
                "layers": [{
                    "type": "tilelayer", "name": f"Pinball_{suffix.upper()}",
                    "width": 40, "height": 15, "x": 0, "y": 0, "opacity": 1,
                    "visible": True, "data": data,
                }],
            }
            # Compact JSON keeps files small while remaining valid Tiled maps.
            (ROOT / "assets" / "maps" / f"table_{suffix}_{port}.json").write_text(json.dumps(doc), encoding="utf-8")


# ---------------------------------------------------------------------------
# Audio
# ---------------------------------------------------------------------------
AUDIO = {
    "bumper.m8t": ["# Crisp NES pop bumper chime", "988 2", "1319 2", "1760 3"],
    "flipper.m8t": ["# Snappy mechanical flipper click", "240 2", "520 2"],
    "plunger.m8t": ["# Spring plunger launch sweep", "180 2", "260 2", "340 2", "460 3"],
    "plunger2.m8t": ["# Target / card / lamp blip", "660 2", "880 2"],
    "bonus.m8t": ["# Bonus jackpot arpeggio", "523 4", "659 4", "784 4", "1047 8"],
    "stage_clear.m8t": ["# Ball lost / game over cue", "392 5", "330 6", "262 10"],
    "theme.m8t": [
        "# Starlight Pinball upbeat NES arcade theme",
        "330 6", "392 6", "494 6", "659 6", "587 6", "494 6", "440 6", "392 6",
        "330 6", "294 6", "330 6", "440 6", "494 6", "587 6", "659 9", "0 3",
    ],
}


def write_audio():
    audio_dir = ROOT / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for name, lines in AUDIO.items():
        (audio_dir / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        # N64 (and other PCM consoles) need real WAV samples. Synthesize the
        # .m8t tone score as a 32 kHz mono 16-bit square-wave track.
        import wave
        rate = 32000
        pcm = bytearray()
        for line in lines:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            freq, frames = map(int, line.split())
            count = max(1, round(frames * rate / 60.0))
            for i in range(count):
                if freq <= 0:
                    sample = 0
                else:
                    phase = (i * freq) % rate
                    sample = 11000 if phase < rate // 2 else -11000
                pcm += struct.pack("<h", sample)
        wav_path = audio_dir / (Path(name).stem + ".wav")
        with wave.open(str(wav_path), "wb") as wav:
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(rate)
            wav.writeframes(bytes(pcm))


# ---------------------------------------------------------------------------
# Main generation
# ---------------------------------------------------------------------------
def build_tileset_png(port):
    pal = PALETTES[port]
    gids = sorted(TILES)
    image = [[(0, 0, 0, 0)] * (len(gids) * 16) for _ in range(16)]
    for idx, gid in enumerate(gids):
        art = TILES[gid]
        validate_tile(port, f"gid{gid}", art)
        for y in range(16):
            for x in range(16):
                r, g, b = pal[art[y][x]]
                image[y][idx * 16 + x] = (r, g, b, 255)
    write_png(ROOT / f"assets/{port}/pinball_tiles.png", len(gids) * 16, 16, image)


def main():
    for port in ("snes", "gb", "ngpc"):
        pal = PALETTES[port]
        out = ROOT / "assets" / port
        out.mkdir(parents=True, exist_ok=True)
        sprites = dict(WIDE_SPR if port == "snes" else SPR)
        if port == "gb":
            # GB shares the 256-pattern space between BG and sprites; reuse the
            # idle plunger frame while pulling so the two flipper pairs still fit.
            sprites["plunger_pull"] = sprites["plunger_idle"]
        for name, builder in sprites.items():
            art = builder()
            validate_sprite(port, name, art)
            write_png(out / f"{name}.png", 16, 16, to_rgba(port, art))
        if port == "snes":
            for gid in CELL_SPRITE_GIDS:
                name = CELL_SPRITE_NAME_BY_GID[gid]
                art = TILES[gid]
                validate_sprite(port, f"cell_{name}", art)
                write_png(out / f"cell_{name}.png", 16, 16, to_rgba(port, art, transparent_dot=False))
        build_tileset_png(port)
    write_tiled_files()
    write_audio()
    emit_layout()
    print("Generated Starlight Pinball assets (3 scenes) for snes/desktop, gb, ngpc, gba maps and wav audio.")


if __name__ == "__main__":
    main()
