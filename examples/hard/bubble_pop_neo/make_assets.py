#!/usr/bin/env python3
"""Generate Neo Geo Bust-a-Move inspired pixel-art PNG sprites, tilesets,
Tiled maps, and .m8t audio for Bubble Pop Neo.

Pure Python standard library generator.
- SNES & Desktop: Vibrant 16-color glossy arcade spheres, ornate gold arena
  borders, deep teal diamond playfield, and purple mechanical side panels.
- Game Boy & NGPC: Strict 2bpp validation (<= 3 opaque colors + transparency
  per every 8x8 tile quadrant) with 5 distinct bubble emblems for monochrome
  readability.
"""
import json
import math
import struct
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write_png(path: Path, width: int, height: int, rows):
    """Write an RGBA PNG using only the Python standard library."""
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
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


def check_2bpp_budget(path: Path, rows, width: int, height: int):
    """Verify every 8x8 tile quadrant has <= 3 opaque colors."""
    for ty in range(0, height, 8):
        for tx in range(0, width, 8):
            opaque = set()
            for y in range(ty, ty + 8):
                for x in range(tx, tx + 8):
                    rgba = rows[y][x]
                    if rgba[3] >= 128:
                        opaque.add(rgba[:3])
            if len(opaque) > 3:
                raise ValueError(
                    f"2bpp violation in {path.name} at ({tx},{ty}): "
                    f"{len(opaque)} opaque colors {opaque}"
                )


def draw_ascii(art, palette):
    return [[palette[ch] for ch in row] for row in art]


def composite_on(bg, fg):
    """Composite fg RGBA 16x16 over bg RGBA 16x16."""
    out = []
    for y in range(len(fg)):
        row = []
        for x in range(len(fg[0])):
            p = fg[y][x]
            row.append(bg[y][x] if p[3] < 128 else p)
        out.append(row)
    return out


T = (0, 0, 0, 0)

# Master 15-color SNES 4bpp sprite palette (all sprites share 15 opaque + transparent!)
SNES_MASTER = {
    "K": (24, 16, 36, 255),     # 1  deep outline
    "W": (252, 250, 242, 255),  # 2  specular white
    "R": (236, 48, 68, 255),    # 3  ruby red
    "r": (144, 20, 44, 255),    # 4  red shadow
    "B": (52, 148, 248, 255),   # 5  sapphire blue
    "b": (24, 68, 168, 255),    # 6  blue shadow
    "E": (56, 212, 88, 255),    # 7  emerald green
    "e": (20, 120, 48, 255),    # 8  green shadow
    "Y": (250, 208, 48, 255),   # 9  solar yellow / gold
    "y": (172, 112, 28, 255),   # 10 antique brass / amber shadow
    "U": (196, 84, 248, 255),   # 11 amethyst purple
    "u": (108, 36, 152, 255),   # 12 purple shadow
    "O": (244, 142, 44, 255),   # 13 cat tangerine orange
    "P": (248, 148, 176, 255),  # 14 cat pink ears / blush
    "L": (148, 224, 252, 255),  # 15 bright cyan highlight
}

# Color definitions for glossy Neo Geo spheres (using ONLY the 15 SNES master colors!)
SNES_BUBBLE_COLORS = {
    1: {  # Ruby Red
        "outline": SNES_MASTER["K"],
        "dark": SNES_MASTER["r"],
        "mid": SNES_MASTER["R"],
        "light": SNES_MASTER["P"],
        "shine": SNES_MASTER["W"],
        "emblem": SNES_MASTER["Y"],
    },
    2: {  # Sapphire Blue
        "outline": SNES_MASTER["K"],
        "dark": SNES_MASTER["b"],
        "mid": SNES_MASTER["B"],
        "light": SNES_MASTER["L"],
        "shine": SNES_MASTER["W"],
        "emblem": SNES_MASTER["W"],
    },
    3: {  # Emerald Green
        "outline": SNES_MASTER["K"],
        "dark": SNES_MASTER["e"],
        "mid": SNES_MASTER["E"],
        "light": SNES_MASTER["L"],
        "shine": SNES_MASTER["W"],
        "emblem": SNES_MASTER["Y"],
    },
    4: {  # Solar Yellow
        "outline": SNES_MASTER["K"],
        "dark": SNES_MASTER["y"],
        "mid": SNES_MASTER["Y"],
        "light": SNES_MASTER["W"],
        "shine": SNES_MASTER["W"],
        "emblem": SNES_MASTER["O"],
    },
    5: {  # Amethyst Purple
        "outline": SNES_MASTER["K"],
        "dark": SNES_MASTER["u"],
        "mid": SNES_MASTER["U"],
        "light": SNES_MASTER["P"],
        "shine": SNES_MASTER["W"],
        "emblem": SNES_MASTER["Y"],
    },
}

PALETTES = {
    "snes": {
        ".": T,
        "K": SNES_MASTER["K"],      # crisp dark outline
        "W": SNES_MASTER["W"],      # pure cream white
        "D": SNES_MASTER["u"],      # deep plum shadow
        "M": SNES_MASTER["b"],      # slate blue
        "O": SNES_MASTER["O"],      # cat tangerine orange
        "A": SNES_MASTER["y"],      # cat orange/amber shadow
        "P": SNES_MASTER["P"],      # pink ears / blush
        "G": SNES_MASTER["Y"],      # bright gold
        "B": SNES_MASTER["y"],      # antique brass
        "S": SNES_MASTER["K"],      # deep bronze outline
        "T": (20, 88, 104, 255),    # BG-only teal diamond bright
        "N": (14, 58, 72, 255),     # BG-only teal diamond dark
        "U": (108, 72, 144, 255),   # BG-only panel purple highlight
        "V": (76, 48, 108, 255),    # BG-only panel purple mid
        "Z": (44, 28, 68, 255),     # BG-only panel purple shadow
        "C": (32, 128, 132, 255),   # BG-only recessed teal vent
        "R": SNES_MASTER["R"],      # red accent / bandana
    },
    "gb": {
        ".": T,
        "K": (15, 24, 15, 255),     # darkest
        "M": (136, 160, 120, 255),  # mid shade
        "W": (232, 244, 216, 255),  # lightest
        "D": (15, 24, 15, 255),
        "O": (136, 160, 120, 255),
        "A": (15, 24, 15, 255),
        "P": (232, 244, 216, 255),
        "G": (232, 244, 216, 255),
        "B": (136, 160, 120, 255),
        "S": (15, 24, 15, 255),
        "T": (232, 244, 216, 255),
        "N": (136, 160, 120, 255),
        "U": (232, 244, 216, 255),
        "V": (136, 160, 120, 255),
        "Z": (15, 24, 15, 255),
        "C": (136, 160, 120, 255),
        "R": (15, 24, 15, 255),
    },
    "ngpc": {
        ".": T,
        "K": (20, 20, 44, 255),     # deep navy outline
        "M": (88, 120, 176, 255),   # mid steel
        "W": (248, 248, 232, 255),  # warm white
        "D": (20, 20, 44, 255),
        "O": (240, 144, 56, 255),   # orange
        "A": (20, 20, 44, 255),
        "P": (240, 144, 56, 255),
        "G": (248, 248, 232, 255),  # crisp 3-color NGPC highlight
        "B": (88, 120, 176, 255),
        "S": (20, 20, 44, 255),
        "T": (88, 120, 176, 255),
        "N": (20, 20, 44, 255),
        "U": (88, 120, 176, 255),
        "V": (88, 120, 176, 255),
        "Z": (20, 20, 44, 255),
        "C": (88, 120, 176, 255),
        "R": (20, 20, 44, 255),     # keep NGPC <= 3 opaque colors per 8x8 tile
    },
}
# GBA and Genesis use the colourful 8-colour NGPC-style palette so every
# background tile fits their 16-colour single BG palette and every sprite in
# the single 16-colour OBJ/sprite palette.
PALETTES["gba"] = dict(PALETTES["ngpc"])
PALETTES["genesis"] = dict(PALETTES["ngpc"])

# 2bpp emblem patterns for GB & NGPC (5 distinct shapes!)
EMBLEM_1 = [  # Plain glossy + diagonal highlight
    ".....KKKKKK.....",
    "...KKMMMMMMKK...",
    "..KMMWWMMMMMMK..",
    ".KMMWWWWMMMMMMK.",
    ".KMWWWMMMMMMMMK.",
    "KMWWMMMMMMMMMMMK",
    "KMMMMMMMMMMMMMMK",
    "KMMMMMMMMMMMMMMK",
    "KMMMMMMMMMMMMMMK",
    "KMMMMMMMMMMMMKMK",
    "KMMMMMMMMMMMKKMK",
    ".KMMMMMMMMMKKMK.",
    ".KMMMMMMMMKKKKK.",
    "..KMMMMMMMKKMK..",
    "...KKMMMMMMKK...",
    ".....KKKKKK.....",
]
EMBLEM_2 = [  # Bold horizontal stripes
    ".....KKKKKK.....",
    "...KKMMMMMMKK...",
    "..KMMWWMMMMMMK..",
    ".KMMWWWMMMMMMMK.",
    ".KKKKKKKKKKKKKK.",
    "KMMMMMMMMMMMMMMK",
    "KWWMMWWMMWWMMWWK",
    "KKKKKKKKKKKKKKKK",
    "KMMMMMMMMMMMMMMK",
    "KWWMMWWMMWWMMWWK",
    "KKKKKKKKKKKKKKKK",
    ".KMMMMMMMMMMMMK.",
    ".KMMMMMMMMMMMMK.",
    "..KMMMMMMMMMMK..",
    "...KKMMMMMMKK...",
    ".....KKKKKK.....",
]
EMBLEM_3 = [  # Center jewel dot
    ".....KKKKKK.....",
    "...KKMMMMMMKK...",
    "..KMMWWMMMMMMK..",
    ".KMMWWMMMMMMMMK.",
    ".KMMMMMMMMMMMMK.",
    "KMMMMMKKKKMMMMMK",
    "KMMMMKWWWWKMMMMK",
    "KMMMMKWKKWKMMMMK",
    "KMMMMKWKKWKMMMMK",
    "KMMMMKWWWWKMMMMK",
    "KMMMMMKKKKMMMMMK",
    ".KMMMMMMMMMMMMK.",
    ".KMMMMMMMMMMMMK.",
    "..KMMMMMMMMMMK..",
    "...KKMMMMMMKK...",
    ".....KKKKKK.....",
]
EMBLEM_4 = [  # Concentric ring
    ".....KKKKKK.....",
    "...KKMMMMMMKK...",
    "..KMMKKKKKKMMK..",
    ".KMKKWWWWWWKKMK.",
    ".KKWKKMMMMKKWKK.",
    "KMKMMKMMMMKMMKMK",
    "KMWMMKMMMMKMMWMK",
    "KMWMMKMMMMKMMWMK",
    "KMWMMKMMMMKMMWMK",
    "KMWMMKMMMMKMMWMK",
    "KMKMMKMMMMKMMKMK",
    ".KKWKKMMMMKKWKK.",
    ".KMKKWWWWWWKKMK.",
    "..KMMKKKKKKMMK..",
    "...KKMMMMMMKK...",
    ".....KKKKKK.....",
]
EMBLEM_5 = [  # Bright star
    ".....KKKKKK.....",
    "...KKMMMMMMKK...",
    "..KMMMMKKMMMMK..",
    ".KMMMMKWWKMMMMK.",
    ".KMMMKWWWWKMMMK.",
    "KMMKKWWKKWWKKMMK",
    "KMWWWWKWWKWWWWKM",
    "KMMWWWWWWWWWWMMK",
    "KMMMWWWWWWWWMMMK",
    "KMMKWWKKKKWWKMMK",
    "KMMKWKMMMMKWKMMK",
    ".KMMKKMMMMKKMMK.",
    ".KMMMMMMMMMMMMK.",
    "..KMMMMMMMMMMK..",
    "...KKMMMMMMKK...",
    ".....KKKKKK.....",
]


def make_glossy_snes_bubble(color_id: int):
    """Procedural shaded 16x16 glossy arcade glass sphere inspired by Neo Geo Bust-a-Move."""
    c = SNES_BUBBLE_COLORS[color_id]
    cx, cy = 7.5, 7.5
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            dx = x - cx
            dy = y - cy
            d = math.sqrt(dx * dx + dy * dy)
            if d > 7.7:
                row.append(T)
            elif d > 6.6:
                row.append(c["outline"])
            else:
                # 3D sphere lighting from top-left
                lx = (x - 5.0) / 5.5
                ly = (y - 4.8) / 5.5
                ld = math.sqrt(lx * lx + ly * ly)
                if (x in (4, 5) and y in (3, 4)) or (x == 6 and y == 3):
                    px = c["shine"]
                elif ld < 0.55:
                    px = c["light"]
                elif d > 5.3 and (dx + dy) > 1.2:
                    px = c["dark"]
                elif (x in (10, 11) and y in (11, 12)) and d < 6.4:
                    px = c["light"]  # subtle bottom-right caustic bounce!
                else:
                    px = c["mid"]
                row.append(px)
        rows.append(row)

    # Stamp crisp Neo Geo inner emblem per color so each bubble pops instantly!
    if color_id == 1:  # Red: tiny bright spark crest
        for (x, y) in [(7, 7), (8, 7), (7, 8), (8, 8)]:
            rows[y][x] = c["emblem"]
        for (x, y) in [(6, 7), (9, 7), (7, 6), (8, 6)]:
            rows[y][x] = c["light"]
    elif color_id == 2:  # Blue: wave stripes
        for x in range(4, 12):
            if rows[6][x] != c["outline"]:
                rows[6][x] = c["light"]
            if rows[9][x] != c["outline"]:
                rows[9][x] = c["dark"]
            if rows[10][x] != c["outline"]:
                rows[10][x] = c["emblem"]
    elif color_id == 3:  # Green: cute diamond gem
        for (x, y) in [(7, 5), (8, 5), (6, 6), (9, 6), (6, 9), (9, 9), (7, 10), (8, 10)]:
            rows[y][x] = c["dark"]
        for (x, y) in [(7, 6), (8, 6), (7, 7), (8, 7), (7, 8), (8, 8), (7, 9), (8, 9)]:
            rows[y][x] = c["emblem"]
    elif color_id == 4:  # Yellow: warm inner ring
        for (x, y) in [(6, 5), (7, 5), (8, 5), (9, 5), (5, 6), (10, 6), (5, 7), (10, 7),
                       (5, 8), (10, 8), (5, 9), (10, 9), (6, 10), (7, 10), (8, 10), (9, 10)]:
            rows[y][x] = c["emblem"]
    elif color_id == 5:  # Purple: golden star
        for (x, y) in [(7, 4), (8, 4), (7, 5), (8, 5), (5, 7), (6, 7), (7, 7), (8, 7),
                       (9, 7), (10, 7), (7, 8), (8, 8), (6, 9), (9, 9), (5, 10), (10, 10)]:
            rows[y][x] = c["emblem"]
    return rows


def make_bubble_for_platform(color_id: int, platform: str):
    if platform == "snes":
        return make_glossy_snes_bubble(color_id)
    emblems = {1: EMBLEM_1, 2: EMBLEM_2, 3: EMBLEM_3, 4: EMBLEM_4, 5: EMBLEM_5}
    pal = dict(PALETTES[platform])
    if platform in ("ngpc", "gba", "genesis"):
        color_map = {
            1: (232, 64, 80, 255),
            2: (64, 152, 240, 255),
            3: (64, 208, 104, 255),
            4: (248, 208, 48, 255),
            5: (196, 88, 244, 255),
        }
        pal["M"] = color_map[color_id]
    return draw_ascii(emblems[color_id], pal)


# Pop burst star FX (16x16)
BUBBLE_POP = [
    "G..W...KK...W..G",
    ".W....KWWK....W.",
    "...K...WW...K...",
    "..W.K..GG..K.W..",
    ".....K.GG.K.....",
    ".K..K..WW..K..K.",
    "KK.W.GW..WG.W.KK",
    "WW...W.WW.W...WW",
    "WW...W.WW.W...WW",
    "KK.W.GW..WG.W.KK",
    ".K..K..WW..K..K.",
    ".....K.GG.K.....",
    "..W.K..GG..K.W..",
    "...K...WW...K...",
    ".W....KWWK....W.",
    "G..W...KK...W..G",
]

# Aim dot guide sprite (16x16 centered glowing reticle)
AIM_DOT = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "......KGGK......",
    "......GWWG......",
    "......GWWG......",
    "......KGGK......",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

# Upgraded cute gunner cat sprites (16x16) with expressive eyes, red bandana, & tail
CAT_IDLE_0 = [
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    ".KOPOAAAAOPOK...",
    ".KOOOOOOOOOOK...",
    "KOOKWOOOOKWOOK..",
    "KOOKKOOOOKKOOK..",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKK.K.",
    "..KRRRRRRRRK.KOK",
    "..KOOOWWOOOKKOK.",
    ".KAOWWWWWWOAKK..",
    ".KAOWWWWWWOAK...",
    "..KAAOWWOAAK....",
    "..KKOOKKOOKK....",
    "..KOOK..KOOK....",
    "..KKKK..KKKK....",
]
CAT_IDLE_1 = [
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    ".KOPOAAAAOPOK...",
    ".KOOOOOOOOOOK...",
    "KOOOOOOOOOOOOK..",
    "KOOOKKOOOKKOOK..",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKK...",
    ".KKRRRRRRRRK....",
    "KOKOOOWWOOOK....",
    "KKAAOWWWWWOAK...",
    ".KAOWWWWWWOAK...",
    "..KAAOWWOAAK....",
    "..KKOOKKOOKK....",
    "..KOOK..KOOK....",
    "..KKKK..KKKK....",
]
CAT_CRANK_0 = [
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    ".KOPOAAAAOPOK...",
    ".KOOOOOOOOOOK...",
    "KOOKWOOOOKWOOK..",
    "KOOKKOOOOKKOOK..",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKKK..",
    "..KRRRRRRRRKWOK.",
    ".KAOOWWOOOOKKK..",
    "KAAOWWWWWWOOOK..",
    "KKKKWWWWWWOKK...",
    "..KAAOWWOAAK....",
    "..KKOOKKOOKK....",
    "..KOOK..KOOK....",
    "..KKKK..KKKK....",
]
CAT_CRANK_1 = [
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    ".KOPOAAAAOPOK...",
    ".KOOOOOOOOOOK...",
    "KOOKWOOOOKWOOK..",
    "KOOKKOOOOKKOOK..",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKK...",
    "..KRRRRRRRRK....",
    ".KAOOWWOOOKK....",
    "KAOWWWWWWWOOOK..",
    ".KKWWWWWWOKWOK..",
    "..KAAOWWOAAKKK..",
    "..KKOOKKOOKK....",
    "..KOOK..KOOK....",
    "..KKKK..KKKK....",
]
CAT_SHOOT = [
    "...KK......KK...",
    "..KOPKKKKKKPOK..",
    "..KOPOAAAAOPOK..",
    "..KOOOOOOOOOOK..",
    ".KOOOWOOOWOOOK..",
    ".KOOKKOOOKKOOK..",
    ".KOOOPOWWOPOOKK.",
    "..KKKRRRRRRKKWOK",
    "...KRRRRRRRRKKK.",
    "..KAOWWWWWWOOK..",
    ".KAOWWWWWWWOK...",
    ".KKOOWWWWWOKK...",
    "..KAAOWWOAAK....",
    "..KOOK..KOOK....",
    ".KOOK....KOOK...",
    ".KKKK....KKKK...",
]
CAT_CHEER_0 = [
    "KK.KK....KK.KK..",
    "KOOOKKKKKKOOOK..",
    "KOPOAAAAAOOPOK..",
    ".KOOOOOOOOOOK...",
    "KOOKKOOOOKKOOK..",
    "KOOOKOOOOKOOOK..",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKK...",
    "..KRRRRRRRRK....",
    "..KOWWWWWWOOK...",
    "..KOWWWWWWOOK...",
    "...KAAOWOAAK....",
    "...KOOK.KOOK....",
    "..KOOK...KOOK...",
    "..KKKK...KKKK...",
    "................",
]
CAT_CHEER_1 = [
    "................",
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    "KKOOWOOOOOWOOKK.",
    "KOOKOOOOOOOKOOK.",
    "KOOOWKOOOKWOOK..",
    ".KOOOPWWWWPOOK..",
    "..KKKRRRRRRKK...",
    "..KRRRRRRRRK....",
    "..KOWWWWWWOOK...",
    "..KOWWWWWWOOK...",
    "...KAAOWOAAK....",
    "...KKOOKKOOKK...",
    "...KOOK..KOOK...",
    "...KKKK..KKKK...",
    "................",
]
CAT_PANIC_0 = [
    "W.KK.G..G.KK.W..",
    ".KOPKKKKKKPOK...",
    "KKOOWOOOOOWOOKK.",
    "KOOOKKOOOKKOOOK.",
    "KOOKWWOOOKWWOOK.",
    "KOOOKKOOOKKOOOK.",
    "KOOOOOOKKOOOOOK.",
    ".KKKRRRRRRKKK...",
    "..KRRRRRRRRK....",
    ".KAOWWWWWWWOOOK.",
    "KAOWWWWWWWWOOOK.",
    ".KKOOWWWWWOKKK..",
    "..KAAOWWOAAK....",
    "..KKOOKKOOKK....",
    "..KOOK..KOOK....",
    "..KKKK..KKKK....",
]
CAT_PANIC_1 = [
    ".W.KK....KK.W...",
    "..KOPKKKKKKPOK..",
    ".KOOWOOOOOWOOK..",
    "KOOOKKOOOKKOOOK.",
    "KOOKWWOOOKWWOOK.",
    "KOOOKKOOOKKOOOK.",
    "KOOOOOOKKOOOOOK.",
    ".KKKRRRRRRKKK...",
    "KK.KRRRRRRRK.KK.",
    "KOOKWWWWWWWOOKOK",
    ".KKKWWWWWWWOKKK.",
    "...KOWWWWWOKK...",
    "..KAAOWWOAAK....",
    "..KOOK..KOOK....",
    ".KOOK....KOOK...",
    ".KKKK....KKKK...",
]
CAT_DEFEAT = [
    "................",
    "..KK......KK....",
    ".KOPKKKKKKPOK...",
    "KOOWOOOOOOWOOK..",
    "KOOOKKOOOKKOOOK.",
    "KOOOWKOOOKWOOOK.",
    "KOOOOOOOOOOOOOK.",
    ".KKKRRRRRRKKK...",
    "..KRRRRRRRRK....",
    ".KAOWWWWWWWOOOK.",
    ".KAOWWWWWWWOOOK.",
    "..KAAOWWOAAKK...",
    "..KKOOKKOOKK....",
    ".KOOK....KOOK...",
    ".KKKK....KKKK...",
    "................",
]
CAT_VICTORY = [
    "G..KK....KK..G..",
    ".WKOPKKKKKKPOKW.",
    "..KOPOAAAAOPOK..",
    ".KOOOOOOOOOOOK..",
    "KKOOKKOOOKKOOKK.",
    "KOOKOOOOOOOKOOK.",
    "KOOOPOWWOPOOOK..",
    ".KKKRRRRRRKKK...",
    "..KRRRRRRRRK....",
    "..KOWWWWWWOOK...",
    "..KOWWWWWWOOK...",
    "...KAAOWOAAK....",
    "..KOOK..KOOK....",
    ".KOOK....KOOK...",
    ".KKKK....KKKK...",
    "G..............G",
]

# Ornate Neo Geo gold gear launcher arrows (5 crisp angles!)
def make_launcher_arrow(angle_deg: float, pal):
    rows = [[T for _ in range(16)] for _ in range(16)]
    cx, cy = 7.5, 11.5
    rad = math.radians(angle_deg)
    dx = math.sin(rad)
    dy = -math.cos(rad)
    px = -dy
    py = dx

    # Draw gold semicircular protractor base
    for y in range(8, 16):
        for x in range(16):
            rx = x - cx
            ry = y - cy
            d = math.sqrt(rx * rx + ry * ry)
            if 5.6 <= d <= 7.0:
                rows[y][x] = pal["K"]
            elif 4.2 <= d < 5.6:
                rows[y][x] = pal["G"] if y < 12 else pal["B"]
            elif d < 4.2 and y >= 11:
                rows[y][x] = pal["S"]

    # Draw pointed arrow shaft + sharp tip
    for t in range(1, 13):
        fx = cx + dx * t
        fy = cy + dy * t
        hw = 2.6 if t >= 8 and t <= 10 else (1.5 if t >= 10 else 1.2)
        if t >= 11:
            hw = 0.8
        for w in (-2, -1, 0, 1, 2):
            if abs(w) <= hw:
                ix = int(round(fx + px * w))
                iy = int(round(fy + py * w))
                if 0 <= ix < 16 and 0 <= iy < 16:
                    if abs(w) > hw - 0.85 or t == 12:
                        rows[iy][ix] = pal["K"]
                    elif w == 0 and t >= 5:
                        rows[iy][ix] = pal["W"]
                    else:
                        rows[iy][ix] = pal["G"]
    return rows


# Neo Geo arcade background tiles (16x16 each)
# Tile 0: Rich deep-teal diamond-lattice playfield (matches uploaded Neo Geo screenshot!)
TILE_FLOOR = [
    "TTTTNNTTTTNNTTTT",
    "TTTNNNNTTNNNNTTT",
    "TTNNTTNNNNTTNNTT",
    "TNNTTTTNNTTTTNNT",
    "NNTTTTNNNNTTTTNN",
    "TNNTTTTNNTTTTNNT",
    "TTNNTTNNNNTTNNTT",
    "TTTNNNNTTNNNNTTT",
    "TTTTNNTTTTNNTTTT",
    "TTTNNNNTTNNNNTTT",
    "TTNNTTNNNNTTNNTT",
    "TNNTTTTNNTTTTNNT",
    "NNTTTTNNNNTTTTNN",
    "TNNTTTTNNTTTTNNT",
    "TTNNTTNNNNTTNNTT",
    "TTTNNNNTTNNNNTTT",
]

# Tile 1: Ornate gold/bronze vertical pillar wall
TILE_WALL = [
    "KKSSBBBBGGGGBBKK",
    "KSSBBGGWWWWGGBSK",
    "KSSBBGGWWWWGGBSK",
    "KSSBBGGGGGGGGBSK",
    "KSSBBBBGGGGBBBSK",
    "KKSSBBBBGGGGBBKK",
    "KSSBBGGWWWWGGBSK",
    "KSSBBGGWWWWGGBSK",
    "KSSBBGGGGGGGGBSK",
    "KSSBBBBGGGGBBBSK",
    "KSSSSSSSSSSSSSSK",
    "KSSBBGGWWWWGGBSK",
    "KSSBBGGGGGGGGBSK",
    "KSSBBBBGGGGBBBSK",
    "KSSBBGGGGGGGGBSK",
    "KKSSBBBBGGGGBBKK",
]

# Tile 2: Heavy metallic gold ceiling crusher beam
TILE_CEIL = [
    "KKKKKKKKKKKKKKKK",
    "KGGGGGGGGGGGGGGK",
    "KWWWWWWWWWWWWWWK",
    "KBBBBBBBBBBBBBBK",
    "KSGSGSGSGSGSGSGK",
    "KGSGSGSGSGSGSGSK",
    "KBBBBBBBBBBBBBBK",
    "KKKKKKKKKKKKKKKK",
    "KSSBBBBGGGGBBBSK",
    "KSGBBGGWWWWGGBSK",
    "KSGBBGGGGGGGGBSK",
    "KSSBBBBGGGGBBBSK",
    "KSSSSSSSSSSSSSSK",
    "KGGGGGGGGGGGGGGK",
    "KBBBBBBBBBBBBBBK",
    "KKKKKKKKKKKKKKKK",
]

# Tile 8: Glowing gold caution/deadline horizontal rod
TILE_DEADLINE = [
    "TTTTNNTTTTNNTTTT",
    "TTTNNNNTTNNNNTTT",
    "TTNNTTNNNNTTNNTT",
    "TNNTTTTNNTTTTNNT",
    "NNTTTTNNNNTTTTNN",
    "KKKKKKKKKKKKKKKK",
    "GWWGGWWGGWWGGWWG",
    "GBBGGBBGGBBGGBBG",
    "KKKKKKKKKKKKKKKK",
    "TTTNNNNTTNNNNTTT",
    "TTNNTTNNNNTTNNTT",
    "TNNTTTTNNTTTTNNT",
    "NNTTTTNNNNTTTTNN",
    "TNNTTTTNNTTTTNNT",
    "TTNNTTNNNNTTNNTT",
    "TTTNNNNTTNNNNTTT",
]

# Tile 9: Decorative Neo Geo purple mechanical side panel (for SNES & Desktop!)
TILE_PANEL = [
    "ZZUUUUUUUUUUUUZZ",
    "ZUVVVVVVVVVVVVUZ",
    "ZUVZZCCCCCCZZVUZ",
    "ZUVZCWWCCWWCZVUZ",
    "ZUVZCCCCCCCCZVUZ",
    "ZUVZCCCCCCCCZVUZ",
    "ZUVZZCCCCCCZZVUZ",
    "ZUVVVVVVVVVVVVUZ",
    "ZUVVZZUUUUZZVVUZ",
    "ZUVZUVVVVVVUZVUZ",
    "ZUVZUVGGGGVUZVUZ",
    "ZUVZUVGWWGVUZVUZ",
    "ZUVZUVGGGGVUZVUZ",
    "ZUVZUVVVVVVUZVUZ",
    "ZUVVZZZZZZZZVVUZ",
    "ZZUUUUUUUUUUUUZZ",
]


def make_combo_tile(left_rows, right_rows, bg_rows):
    """Cell tile for an odd hex row: columns 0..7 hold the right half of the
    left bubble, columns 8..15 hold the left half of the right bubble.
    bg_rows is the 16x16 background pattern at cell-local coordinates."""
    out = [[None] * 16 for _ in range(16)]
    for y in range(16):
        for x in range(16):
            px = bg_rows[y][x]
            if x < 8:
                if left_rows is not None:
                    bp = left_rows[y][x + 8]
                    if bp[3] >= 128:
                        px = bp
            else:
                if right_rows is not None:
                    bp = right_rows[y][x - 8]
                    if bp[3] >= 128:
                        px = bp
            out[y][x] = px
    return out


def make_platform_map(platform: str):
    w, h = 40, 15
    if platform == "snes":
        # Rich Neo Geo purple side panels everywhere outside the arena!
        data = [10] * (w * h)  # gid 10 = purple mechanical panel
        for r in range(h):
            for c in range(4, 12):
                data[r * w + c] = 1   # gid 1 = teal diamond floor
            data[r * w + 3] = 2       # gid 2 = ornate gold pillar wall
            data[r * w + 12] = 2
        for c in range(4, 12):
            data[0 * w + c] = 3       # gid 3 = gold ceiling beam
            data[11 * w + c] = 9      # gid 9 = glowing gold deadline bar (Y=176)
        # Also fill cols 13..19 with panels for Desktop 320x240 width!
        for r in range(h):
            for c in range(13, 20):
                data[r * w + c] = 10
    elif platform == "gba":
        # GBA shows metatile rows 6..14 at screen y 16..159 (top 16 px is the
        # BG1 text HUD). Visible columns 0..14 = 240 px: 2 panel cols, wall,
        # 8 arena cols (x 48..175), wall, 3 panel cols. Hidden rows 0..5 are
        # filled with panel tiles so every generated map column is defined.
        data = [10] * (w * h)
        for r in range(6, h):
            data[r * w + 2] = 2       # left gold wall (x 32..47)
            data[r * w + 11] = 2      # right gold wall (x 176..191)
            for c in range(3, 11):
                data[r * w + c] = 1   # arena floor (x 48..175)
        for c in range(3, 11):
            data[6 * w + c] = 3       # ceiling top bar at screen y 16..31
            data[13 * w + c] = 9      # deadline bar at screen y 128..143
    elif platform == "genesis":
        # Genesis scrolls BG_A down by MACO_CAM_Y = 16 px, so map rows 1..14
        # appear at screen y 0..223. Row 0 is hidden filler; row 1 is the
        # ceiling bar, rows 2..11 the arena, row 12 the deadline bar (screen
        # y 176) and rows 13..14 the bottom launcher panel.
        data = [10] * (w * h)
        for r in range(1, h):
            for c in range(4, 12):
                data[r * w + c] = 1
            data[r * w + 3] = 2
            data[r * w + 12] = 2
        for c in range(4, 12):
            data[1 * w + c] = 3       # ceiling beam at screen y 0..15
            data[12 * w + c] = 9      # deadline bar at screen y 176..191
    else:
        data = [1] * (w * h)
        for r in range(h):
            data[r * w + 0] = 2
            data[r * w + 9] = 2
        for c in range(1, 9):
            data[6 * w + c] = 3       # ceiling top bar at row 6 (Y=96)
            data[13 * w + c] = 9      # deadline bar at row 13 (Y=208)
    return w, h, data



# 5x7 pixel font used to bake static HUD labels into the SNES arena tiles
# (keeps the SNES per-frame text draw count tiny while Desktop shares the art).
FONT_5X7 = {
    "A": [14, 17, 17, 31, 17, 17, 17], "B": [30, 17, 17, 30, 17, 17, 30],
    "C": [14, 17, 16, 16, 16, 17, 14], "D": [30, 17, 17, 17, 17, 17, 30],
    "E": [31, 16, 16, 30, 16, 16, 31], "F": [31, 16, 16, 30, 16, 16, 16],
    "G": [14, 17, 16, 23, 17, 17, 15], "H": [17, 17, 17, 31, 17, 17, 17],
    "I": [14, 4, 4, 4, 4, 4, 14], "J": [7, 2, 2, 2, 18, 18, 12],
    "K": [17, 18, 20, 24, 20, 18, 17], "L": [16, 16, 16, 16, 16, 16, 31],
    "M": [17, 27, 21, 21, 17, 17, 17], "N": [17, 25, 21, 19, 17, 17, 17],
    "O": [14, 17, 17, 17, 17, 17, 14], "P": [30, 17, 17, 30, 16, 16, 16],
    "Q": [14, 17, 17, 17, 21, 18, 13], "R": [30, 17, 17, 30, 20, 18, 17],
    "S": [15, 16, 16, 14, 1, 1, 30], "T": [31, 4, 4, 4, 4, 4, 4],
    "U": [17, 17, 17, 17, 17, 17, 14], "V": [17, 17, 17, 17, 17, 10, 4],
    "W": [17, 17, 17, 21, 21, 21, 10], "X": [17, 17, 10, 4, 10, 17, 17],
    "Y": [17, 17, 10, 4, 4, 4, 4], "Z": [31, 1, 2, 4, 8, 16, 31],
    "0": [14, 17, 19, 21, 25, 17, 14], "1": [4, 12, 4, 4, 4, 4, 14],
    "2": [14, 17, 1, 2, 4, 8, 31], "3": [30, 1, 1, 14, 1, 1, 30],
    "4": [2, 6, 10, 18, 31, 2, 2], "5": [31, 16, 16, 30, 1, 1, 30],
    "6": [14, 16, 16, 30, 17, 17, 14], "7": [31, 1, 2, 4, 8, 8, 8],
    "8": [14, 17, 17, 14, 17, 17, 14], "9": [14, 17, 17, 15, 1, 1, 14],
    "/": [1, 1, 2, 4, 8, 16, 16], "!": [4, 4, 4, 4, 4, 0, 4],
    ":": [0, 4, 4, 0, 4, 4, 0], "-": [0, 0, 0, 31, 0, 0, 0],
    ".": [0, 0, 0, 0, 0, 12, 12], " ": [0, 0, 0, 0, 0, 0, 0],
}


def bake_snes_labels(tiles, data):
    """Overlay static HUD labels onto the SNES panel tiles and repoint the map
    cells so SNES and the Desktop backdrop share identical baked labels."""
    panel = draw_ascii(TILE_PANEL, PALETTES["snes"])
    white = SNES_MASTER["W"]
    dark = SNES_MASTER["K"]
    labels = [
        ("ROUND", 8, 16), ("/5", 16, 32), ("HIGH", 8, 56),
        ("SCORE", 208, 16), ("DROP", 208, 56), ("/", 224, 72),
    ]
    overlays = {}
    for text, lx, ly in labels:
        for i, ch in enumerate(text):
            rows = FONT_5X7[ch]
            for gy in range(7):
                bits = rows[gy]
                for gx in range(5):
                    if bits & (16 >> gx):
                        px = lx + i * 8 + gx
                        py = ly + gy
                        key = (px // 16, py // 16)
                        if key not in overlays:
                            overlays[key] = [r[:] for r in panel]
                        overlays[key][py % 16][px % 16] = white
                        sx, sy = px + 1, py + 1
                        key2 = (sx // 16, sy // 16)
                        if key2 not in overlays:
                            overlays[key2] = [r[:] for r in panel]
                        if overlays[key2][sy % 16][sx % 16] != white:
                            overlays[key2][sy % 16][sx % 16] = dark
    for (cx, cy), img in overlays.items():
        idx = None
        for j, t in enumerate(tiles):
            if t == img:
                idx = j
                break
        if idx is None:
            tiles.append(img)
            idx = len(tiles) - 1
        if 0 <= cy < 15 and 0 <= cx < 40:
            data[cy * 40 + cx] = idx + 1
    return tiles, data

def generate_platform_assets(platform: str):
    pal = PALETTES[platform]
    out_dir = ROOT / "assets" / platform
    out_dir.mkdir(parents=True, exist_ok=True)

    bubble_rows = {cid: make_bubble_for_platform(cid, platform) for cid in range(1, 6)}

    # 5 glossy Neo Geo bubbles
    for cid in range(1, 6):
        rows = bubble_rows[cid]
        if platform in ("gb", "ngpc"):
            check_2bpp_budget(out_dir / f"bubble_{cid}.png", rows, 16, 16)
        write_png(out_dir / f"bubble_{cid}.png", 16, 16, rows)

    sprites = {
        "bubble_pop.png": draw_ascii(BUBBLE_POP, pal),
        "aim_dot.png": draw_ascii(AIM_DOT, pal),
        "cat_idle_0.png": draw_ascii(CAT_IDLE_0, pal),
        "cat_idle_1.png": draw_ascii(CAT_IDLE_1, pal),
        "cat_crank_0.png": draw_ascii(CAT_CRANK_0, pal),
        "cat_crank_1.png": draw_ascii(CAT_CRANK_1, pal),
        "cat_shoot.png": draw_ascii(CAT_SHOOT, pal),
        "cat_cheer_0.png": draw_ascii(CAT_CHEER_0, pal),
        "cat_cheer_1.png": draw_ascii(CAT_CHEER_1, pal),
        "cat_panic_0.png": draw_ascii(CAT_PANIC_0, pal),
        "cat_panic_1.png": draw_ascii(CAT_PANIC_1, pal),
        "cat_defeat.png": draw_ascii(CAT_DEFEAT, pal),
        "cat_victory.png": draw_ascii(CAT_VICTORY, pal),
        "launcher_l2.png": make_launcher_arrow(-58, pal),
        "launcher_l1.png": make_launcher_arrow(-28, pal),
        "launcher_center.png": make_launcher_arrow(0, pal),
        "launcher_r1.png": make_launcher_arrow(28, pal),
        "launcher_r2.png": make_launcher_arrow(58, pal),
    }
    for fname, rows in sprites.items():
        if platform in ("gb", "ngpc"):
            check_2bpp_budget(out_dir / fname, rows, 16, 16)
        write_png(out_dir / fname, 16, 16, rows)

    floor_rows = draw_ascii(TILE_FLOOR, pal)
    bubble_bg = ([[pal["K"] for _ in range(16)] for _ in range(16)]
                 if platform in ("ngpc", "gba", "genesis") else floor_rows)
    w, h, data = make_platform_map(platform)
    if platform in ("gb", "ngpc"):
        tiles = [
            floor_rows,                                                  # 0: floor
            draw_ascii(TILE_WALL, pal),                                  # 1: wall
            draw_ascii(TILE_CEIL, pal),                                  # 2: ceiling
            composite_on(bubble_bg, bubble_rows[1]),                     # 3: bub1
            composite_on(bubble_bg, bubble_rows[2]),                     # 4: bub2
            composite_on(bubble_bg, bubble_rows[3]),                     # 5: bub3
            composite_on(bubble_bg, bubble_rows[4]),                     # 6: bub4
            composite_on(bubble_bg, bubble_rows[5]),                     # 7: bub5
            draw_ascii(TILE_DEADLINE, pal),                              # 8: deadline
            draw_ascii(TILE_PANEL, pal),                                 # 9: side panel
        ]
        # 36 combo tiles (gid 11..46) for true half-tile shifted odd hex rows.
        for left in range(6):
            for right in range(6):
                tiles.append(make_combo_tile(
                    bubble_rows[left] if left else None,
                    bubble_rows[right] if right else None,
                    bubble_bg))
        assert len(tiles) == 46
        sheet = []
        for y in range(16):
            row = []
            for t in tiles:
                row.extend(t[y])
            sheet.append(row)
        check_2bpp_budget(out_dir / "bubble_tiles.png", sheet, len(tiles) * 16, 16)
        write_png(out_dir / "bubble_tiles.png", len(tiles) * 16, 16, sheet)
    else:
        tiles = [
            floor_rows,                                                  # 0: floor
            draw_ascii(TILE_WALL, pal),                                  # 1: wall
            draw_ascii(TILE_CEIL, pal),                                  # 2: ceiling
            composite_on(bubble_bg, bubble_rows[1]),                     # 3: bub1
            composite_on(bubble_bg, bubble_rows[2]),                     # 4: bub2
            composite_on(bubble_bg, bubble_rows[3]),                     # 5: bub3
            composite_on(bubble_bg, bubble_rows[4]),                     # 6: bub4
            composite_on(bubble_bg, bubble_rows[5]),                     # 7: bub5
            draw_ascii(TILE_DEADLINE, pal),                              # 8: deadline
            draw_ascii(TILE_PANEL, pal),                                 # 9: side panel
        ]
        if platform == "snes":
            tiles, data = bake_snes_labels(tiles, data)
        sheet = []
        for y in range(16):
            row = []
            for t in tiles:
                row.extend(t[y])
            sheet.append(row)
        write_png(out_dir / "bubble_tiles.png", len(tiles) * 16, 16, sheet)
        # Sprite used by SNES/Desktop/PS1/GBA/Genesis to draw the descending ceiling beam.
        write_png(out_dir / "ceiling_tile.png", 16, 16, draw_ascii(TILE_CEIL, pal))

    tsj = {
        "columns": len(tiles),
        "image": f"../{platform}/bubble_tiles.png",
        "imageheight": 16,
        "imagewidth": len(tiles) * 16,
        "margin": 0,
        "name": f"bubble_tiles_{platform}",
        "spacing": 0,
        "tilecount": len(tiles),
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tiles": [
            {"id": 1, "properties": [{"name": "solid", "type": "bool", "value": True}]},
            {"id": 2, "properties": [{"name": "solid", "type": "bool", "value": True}]},
        ],
        "tilewidth": 16,
        "type": "tileset",
        "version": "1.10",
    }
    (ROOT / "assets" / "maps").mkdir(parents=True, exist_ok=True)
    (ROOT / "assets" / "maps" / f"bubble_tiles_{platform}.tsj").write_text(json.dumps(tsj, indent=2), encoding="utf-8")

    if platform == "snes":
        # Pre-rendered 320x240 Desktop backdrop composed from the exact SNES
        # arena tiles/map, since the desktop runtime does not render Tiled maps.
        bg = []
        for y in range(240):
            row = []
            r = y // 16
            for x in range(320):
                c = x // 16
                gid = data[r * w + c]
                tile = tiles[gid - 1]
                row.append(tile[y % 16][x % 16])
            bg.append(row)
        write_png(out_dir / "arena_bg.png", 320, 240, bg)

    tmx = {
        "compressionlevel": -1,
        "height": h,
        "infinite": False,
        "layers": [
            {
                "data": data,
                "height": h,
                "id": 1,
                "name": "ground",
                "opacity": 1,
                "type": "tilelayer",
                "visible": True,
                "width": w,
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
        "tilesets": [{"firstgid": 1, "source": f"bubble_tiles_{platform}.tsj"}],
        "tilewidth": 16,
        "type": "map",
        "version": "1.10",
        "width": w,
    }
    if platform == "snes":
        tmx["properties"] = [{"name": "snes_unscaled", "type": "bool", "value": True}]
    (ROOT / "assets" / "maps" / f"arena_{platform}.json").write_text(json.dumps(tmx, indent=2), encoding="utf-8")


def generate_audio():
    audio_dir = ROOT / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    tracks = {
        "shoot.m8t": "# Bubble launch\n392 2\n523 2\n698 2\n",
        "bounce.m8t": "# Elastic wall bounce\n659 1\n494 2\n",
        "pop.m8t": "# Match-3 pop\n523 2\n659 2\n784 2\n1046 3\n",
        "avalanche.m8t": "# Avalanche cascade\n392 2\n523 2\n659 2\n784 2\n988 3\n1175 4\n",
        "cat_cheer.m8t": "# Cat cheer chime\n659 2\n784 2\n988 2\n1046 4\n",
        "ceiling.m8t": "# Ceiling drop thud\n147 3\n110 4\n82 4\n",
        "clear.m8t": "# Level clear fanfare\n523 4\n659 4\n784 4\n1046 7\n0 2\n784 3\n1046 10\n",
        "gameover.m8t": "# Game over\n392 4\n349 4\n330 5\n262 12\n",
        "theme.m8t": (
            "# Upbeat Neo Geo puzzle theme\n"
            "330 6\n392 6\n523 6\n392 6\n"
            "349 6\n440 6\n523 6\n440 6\n"
            "392 6\n494 6\n587 6\n494 6\n"
            "523 6\n392 6\n330 6\n262 6\n"
            "294 6\n349 6\n440 6\n349 6\n"
            "330 6\n392 6\n523 10\n0 4\n"
        ),
    }
    for name, content in tracks.items():
        path = audio_dir / name
        path.write_text(content, encoding="ascii")
        render_wav(path, path.with_suffix(".wav"))


def render_wav(source: Path, output: Path, rate: int = 16000):
    """Render a .m8t tone score into PCM WAV for PS1/Disc-based ports."""
    samples = []
    phase = 0.0
    for line in source.read_text(encoding="ascii").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        frequency, frames = map(int, line.split())
        count = round(frames * rate / 60)
        attack = min(count // 2, max(1, rate // 200))
        for n in range(count):
            envelope = min(1.0, n / attack, (count - 1 - n) / attack)
            value = (math.sin(phase) + math.sin(phase * 3) / 5) if frequency else 0
            samples.append(round(value * 5500 * envelope))
            phase = (phase + frequency * 2 * math.pi / rate) % (2 * math.pi)
    with wave.open(str(output), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(struct.pack("<" + "h" * len(samples), *samples))


def main():
    for plat in ("snes", "gb", "ngpc", "gba", "genesis"):
        generate_platform_assets(plat)
    generate_audio()
    print("Neo Geo arcade assets generated for snes, gb, ngpc, gba, genesis, ps1 and desktop!")


if __name__ == "__main__":
    main()
