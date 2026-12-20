#!/usr/bin/env python3
"""Generate upgraded classic-Sokoban pixel-art PNGs, tilesets, Tiled maps, and .m8t audio.

Uses only the Python standard library. Every 8x8 quadrant on GB and NGPC
strictly respects the 2bpp budget of <= 3 opaque colors + transparency.
"""
import json
import struct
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


def draw_ascii(art, palette):
    assert len(art) == 16, f"Expected 16 rows, got {len(art)}"
    rows = []
    for i, row in enumerate(art):
        assert len(row) == 16, f"Row {i} has len {len(row)}: {row!r}"
        rows.append([palette[ch] for ch in row])
    return rows


def check_2bpp_quadrants(name, art, palette):
    """Verify every 8x8 tile has <= 3 distinct opaque colors."""
    for qy in (0, 8):
        for qx in (0, 8):
            colors = set()
            for y in range(qy, qy + 8):
                for x in range(qx, qx + 8):
                    rgba = palette[art[y][x]]
                    if rgba[3] > 0:
                        colors.add(rgba[:3])
            if len(colors) > 3:
                raise ValueError(f"{name} quadrant ({qx},{qy}) exceeds 3 opaque colors: {len(colors)}")


T = (0, 0, 0, 0)

PALETTES = {
    "snes": {
        ".": T,
        "K": (28, 22, 34, 255),     # 1  crisp dark espresso outline
        "W": (252, 248, 236, 255),  # 2  warm cream white
        "L": (248, 178, 92, 255),   # 3  cat light amber / crate wood highlight
        "O": (232, 128, 48, 255),   # 4  cat tabby orange
        "T": (176, 82, 30, 255),    # 5  cat stripe / dark crate wood mid
        "P": (214, 72, 92, 255),    # 6  coral-red paw / cushion
        "R": (214, 72, 92, 255),    #    (shared coral-red)
        "B": (204, 140, 74, 255),   # 7  crate light wood
        "U": (176, 82, 30, 255),    #    (shared warm wood mid)
        "D": (110, 62, 28, 255),    # 8  crate dark bevel / shadow
        "Y": (252, 218, 86, 255),   # 9  gold highlight / star / nail
        "G": (62, 186, 108, 255),   # 10 completed emerald crate
        "H": (144, 234, 162, 255),  # 11 completed light mint highlight
        "A": (34, 120, 68, 255),    # 12 completed deep green shadow
        "S": (124, 134, 164, 255),  # 13 brick wall light face
        "M": (82, 90, 118, 255),    # 14 brick wall mid
        "C": (28, 22, 34, 255),     #    (shared dark mortar)
        "F": (232, 218, 192, 255),  # 15 warm wood floor light
        "E": (204, 140, 74, 255),   #    (shared warm floor seam)
        "N": (28, 22, 34, 255),     #    (shared backdrop)
        "Z": (82, 90, 118, 255),    #    (shared subtle dot)
    },
    # Strictly <= 3 opaque colors per 8x8 quadrant for classic DMG Game Boy
    "gb": {
        ".": T,
        "K": (15, 56, 15, 255),     # DMG darkest green
        "W": (224, 248, 208, 255),  # DMG lightest green
        "L": (136, 192, 112, 255),  # DMG mid-light
        "O": (136, 192, 112, 255),
        "T": (15, 56, 15, 255),
        "P": (224, 248, 208, 255),
        "R": (15, 56, 15, 255),
        "B": (224, 248, 208, 255),
        "U": (136, 192, 112, 255),
        "D": (15, 56, 15, 255),
        "Y": (224, 248, 208, 255),
        "G": (136, 192, 112, 255),
        "H": (224, 248, 208, 255),
        "A": (15, 56, 15, 255),
        "S": (224, 248, 208, 255),
        "M": (136, 192, 112, 255),
        "C": (15, 56, 15, 255),
        "F": (224, 248, 208, 255),
        "E": (136, 192, 112, 255),
        "N": (15, 56, 15, 255),
        "Z": (136, 192, 112, 255),
    },
    # Strictly <= 3 opaque colors per 8x8 quadrant for Neo Geo Pocket Color
    "ngpc": {
        ".": T,
        "K": (28, 22, 42, 255),     # dark navy outline
        "W": (248, 244, 228, 255),  # warm cream
        "L": (240, 144, 60, 255),   # warm orange
        "O": (240, 144, 60, 255),
        "T": (28, 22, 42, 255),
        "P": (248, 244, 228, 255),
        "R": (240, 144, 60, 255),
        "B": (240, 144, 60, 255),
        "U": (240, 144, 60, 255),
        "D": (28, 22, 42, 255),
        "Y": (248, 244, 228, 255),
        "G": (72, 198, 120, 255),   # emerald completed
        "H": (248, 244, 228, 255),
        "A": (28, 22, 42, 255),
        "S": (124, 142, 192, 255),  # slate wall
        "M": (124, 142, 192, 255),
        "C": (28, 22, 42, 255),
        "F": (248, 244, 228, 255),  # warm cream floor
        "E": (124, 142, 192, 255),  # soft tile seam
        "N": (28, 22, 42, 255),     # dark outer border
        "Z": (124, 142, 192, 255),
    },
}

# Upgraded 16x16 pixel-art sprites
SPRITES = {
    "cat_down": [
        "...KK......KK...",
        "..KWWK.KK.KWWK..",
        "..KOOOKOOOKOOL..",
        "..KOOTOOOOOOTK..",
        ".KOOOOOOOOOOOOK.",
        ".KOOWKOOOOOKWOK.",
        ".KOOKKOOOOOKKOK.",
        ".KOOOOOWWWOOOOK.",
        "..KOOOWWKWOOOK..",
        "...KKOOOOOOKK...",
        "..KLOOOWWOOOLK..",
        "..KLOOOWWOOOLK..",
        "...KOOOWWOOOK...",
        "...KWWK..KWWK...",
        "....KK....KK....",
        "................",
    ],
    "cat_up": [
        "...KK......KK...",
        "..KOOK.KK.KOOK..",
        "..KOOOOOOOOOOK..",
        "..KOOTOOOOOOTK..",
        ".KOOOOOOOOOOOOK.",
        ".KOOOOOTTOOOOOK.",
        ".KOOOOOOOOOOOOK.",
        ".KOOOTOOOOOOTOK.",
        "..KOOOOOOOOOOK..",
        "...KKOOOOOOKK...",
        "..KLOOO..OOOLK..",
        "..KLOOTKKTOOLK..",
        "...KOOOKKOOOK...",
        "...KWWK..KWWK...",
        "....KK....KK....",
        "................",
    ],
    "cat_left": [
        "...KK..KK.......",
        "..KWWKKOOK......",
        "..KOOOOOOOK.....",
        "..KOOTOOOOOK....",
        ".KOOOOOOOOOOK...",
        ".KOWKOOOOOOOK...",
        ".KOKKOOOOOOOK...",
        ".KOWWOOOOOOK.KK.",
        "..KKOOOOOOK.KOTK",
        "...KKOOOOK.KOOOK",
        "..KLOOWWOKKOOOK.",
        "..KLOOOOKKKKKK..",
        "...KWWKKWWK.....",
        "....KK..KK......",
        "................",
        "................",
    ],
    "cat_right": [
        ".......KK..KK...",
        "......KOOKKWWK..",
        ".....KOOOOOOOK..",
        "....KOOOOOTOOK..",
        "...KOOOOOOOOOOK.",
        "...KOOOOOOOKWOK.",
        "...KOOOOOOOKKOK.",
        ".KK.KOOOOOOWWOK.",
        "KTOK.KOOOOOOKK..",
        "KOOOK.KOOOOKK...",
        ".KOOOKKOWWOOLK..",
        "..KKKKKKOOOOLK..",
        ".....KWWKKWWK...",
        "......KK..KK....",
        "................",
        "................",
    ],
    "cat_push_down": [
        "...KK......KK...",
        "..KWWK.KK.KWWK..",
        "..KOOOKOOOKOOL..",
        "..KOOTOOOOOOTK..",
        ".KOOOOOOOOOOOOK.",
        ".KOOWKOOOOOKWOK.",
        ".KOOKKOOOOOKKOK.",
        ".KOOOOOWWWOOOOK.",
        "KWWKOOOWWKWOKWWK",
        "KWWKKOOOOOOKKWWK",
        ".KKKOOOWWOOOKKK.",
        "...KOOOWWOOOK...",
        "...KKOOOOOOKK...",
        "...KWWK..KWWK...",
        "....KK....KK....",
        "................",
    ],
    "cat_push_up": [
        ".KWWK......KWWK.",
        ".KWWKKKKKKKKWWK.",
        "..KOOKOKKOKOOK..",
        "..KOOTOOOOOOTK..",
        ".KOOOOOOOOOOOOK.",
        ".KOOOOOTTOOOOOK.",
        ".KOOOOOOOOOOOOK.",
        ".KOOOTOOOOOOTOK.",
        "..KOOOOOOOOOOK..",
        "...KKOOOOOOKK...",
        "..KLOOO..OOOLK..",
        "..KLOOTKKTOOLK..",
        "...KOOOKKOOOK...",
        "...KWWK..KWWK...",
        "....KK....KK....",
        "................",
    ],
    "cat_push_side": [
        "...KK..KK.......",
        "..KWWKKOOK......",
        "..KOOOOOOOK.....",
        "..KOOTOOOOOK....",
        ".KOOOOOOOOOOK...",
        ".KOWKOOOOOOOK...",
        "KWWKKOOOOOOOK...",
        "KWWKOOOOOOOK.KK.",
        ".KKKOOOOOOK.KOTK",
        "...KKOOOOK.KOOOK",
        "..KLOOWWOKKOOOK.",
        "...KOOOOKKKKKK..",
        "...KWWK..KWWK...",
        "....KK....KK....",
        "................",
        "................",
    ],
    # Classic 3D beveled wooden Sokoban crate with diagonal cross-bracing & corner nails
    "crate_normal": [
        "KKKKKKKKKKKKKKKK",
        "KBBBBBBBBBBBBBBK",
        "KBYYYDDDDDDYYYBK",
        "KBYDUUUUUUUUDYBK",
        "KBYDUUBUUUUBDYBK",
        "KBDUUBBDUUBBUDDK",
        "KBDUUBUDBUUBUDDK",
        "KBDUUUBDDBUUUDDK",
        "KBDUUUBDDBUUUDDK",
        "KBDUUBUDBUUBUDDK",
        "KBDUUBBDUUBBUDDK",
        "KBYDUUBUUUUBDYBK",
        "KBYDUUUUUUUUDYBK",
        "KBDYYDDDDDDYYDBK",
        "KDDDDDDDDDDDDDDK",
        "KKKKKKKKKKKKKKKK",
    ],
    # Glowing emerald-green & gold completed crate with crisp diamond/star emblem
    "crate_goal": [
        "KKKKKKKKKKKKKKKK",
        "KHHHHHHHHHHHHHHK",
        "KHYYYAAAAAAYYYHK",
        "KHYAGGGGGGGGAYHK",
        "KHYAGGGHHGGGAYHK",
        "KHAGGHYYYYHGGAAK",
        "KHAGHYYWWYYHGAAK",
        "KHAGHYYYYYYHGAAK",
        "KHAGHYYYYYYHGAAK",
        "KHAGHYYWWYYHGAAK",
        "KHAGGHYYYYHGGAAK",
        "KHAGGGHHGGGAGAAK",
        "KHYAGGGGGGGGAYHK",
        "KHAYYAAAAAAYYAHK",
        "KAAAAAAAAAAAAAAK",
        "KKKKKKKKKKKKKKKK",
    ],
    "dust_puff": [
        "................",
        "................",
        "................",
        "......WWWW......",
        "....WWWWWWWW....",
        "...WWFFFFFFWW...",
        "..WWFFFFFFFFWW..",
        "..WWFFFFFFFFWW..",
        "...WWFFFFFFWW...",
        "....WWWWWWWW....",
        "......WWWW......",
        "................",
        "................",
        "................",
        "................",
        "................",
    ],
}

# Tile 0: Cozy deep slate backdrop with subtle weave dot
TILE_VOID = [
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNZNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNZNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNZNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNZNNNNN",
    "NNNNNNNNNNNNNNNN",
]

# Tile 1: Warm wood/tatami parquet floor with crisp beveled seam for easy tile counting
TILE_FLOOR = [
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "EEEEEEEEEEEEEEEE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "EEEEEEEEEEEEEEEE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "FFFFFFFFFFFFFFFE",
    "EEEEEEEEEEEEEEEE",
]

# Tile 2: Classic 3D beveled brick/stone Sokoban wall
TILE_WALL = [
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSCKSSSSSSK",
    "KSMMMMMCKSMMMMMK",
    "KSMMMMMCKSMMMMMK",
    "KCCCCCCCKCCCCCCK",
    "KKKKKKKKKKKKKKKK",
    "KSSCKSSSSSSCKSSK",
    "KMMCKSMMMMMCKMMK",
    "KMMCKSMMMMMCKMMK",
    "KCCCKCCCCCCCKCCK",
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSCKSSSSSSK",
    "KSMMMMMCKSMMMMMK",
    "KSMMMMMCKSMMMMMK",
    "KCCCCCCCKCCCCCCK",
    "KKKKKKKKKKKKKKKK",
]

# Tile 3: Warm floor with unmistakable coral-red/cream paw-print target cushion
TILE_TARGET = [
    "FFFFFFFFFFFFFFFE",
    "FKKFFFFFFFFFFKKE",
    "FKFFFFFFFFFFFFKE",
    "FFFFKKFFFFKKFFFE",
    "FFFKRRKFFKRRKFFE",
    "FFFKRRKFFKRRKFFE",
    "FFFFKKFFFFKKFFFE",
    "FFKKFFKKKKFFKKFE",
    "FKRRKRRRRRRKRRKE",
    "FKRRKRRRRRRKRRKE",
    "FFKKKRRRRRRKKKFE",
    "FFFFKRRRRRRKFFFE",
    "FFFFFKKKKKKFFFFE",
    "FKFFFFFFFFFFFFKE",
    "FKKFFFFFFFFFFKKE",
    "EEEEEEEEEEEEEEEE",
]

# GB/NGPC-safe 2bpp variants of target & wall (<=3 opaque colors per 8x8 quadrant)
TILE_TARGET_2BPP = [
    "FFFFFFFFFFFFFFFE",
    "FKKFFFFFFFFFFKKE",
    "FKFFFFFFFFFFFFKE",
    "FFFFKKFFFFKKFFFE",
    "FFFKEEKFFKEEKFFE",
    "FFFKEEKFFKEEKFFE",
    "FFFFKKFFFFKKFFFE",
    "FFKKFFKKKKFFKKFE",
    "FKEEKEEEEEEKEEKE",
    "FKEEKEEEEEEKEEKE",
    "FFKKKEEEEEEKKKFE",
    "FFFFKEEEEEEKFFFE",
    "FFFFFKKKKKKFFFFE",
    "FKFFFFFFFFFFFFKE",
    "FKKFFFFFFFFFFKKE",
    "EEEEEEEEEEEEEEEE",
]

TILE_WALL_2BPP = [
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSCKSSSSSSK",
    "KSSSSSSCKSSSSSSK",
    "KSSSSSSCKSSSSSSK",
    "KCCCCCCCKCCCCCCK",
    "KKKKKKKKKKKKKKKK",
    "KSSCKSSSSSSCKSSK",
    "KSSCKSSSSSSCKSSK",
    "KSSCKSSSSSSCKSSK",
    "KCCCKCCCCCCCKCCK",
    "KKKKKKKKKKKKKKKK",
    "KSSSSSSCKSSSSSSK",
    "KSSSSSSCKSSSSSSK",
    "KSSSSSSCKSSSSSSK",
    "KCCCCCCCKCCCCCCK",
    "KKKKKKKKKKKKKKKK",
]

AUDIO_FILES = {
    "step.m8t": """# Cat soft step
294 2
0 1
""",
    "push.m8t": """# Crate wood slide
147 3
110 3
""",
    "goal.m8t": """# Crate locked on target cushion
523 3
659 3
784 5
""",
    "undo.m8t": """# Undo step cue
392 2
294 3
""",
    "reset.m8t": """# Restart level cue
440 2
330 2
220 3
""",
    "clear.m8t": """# Level clear fanfare
523 4
659 4
784 4
1046 8
""",
    "theme.m8t": """# Cozy puzzle loop
262 12
330 12
392 12
330 12
294 12
349 12
440 12
349 12
330 12
392 12
523 12
392 12
294 12
247 12
196 24
0 8
""",
}


def build_tileset_png(port: str):
    pal = PALETTES[port]
    if port == "snes":
        tiles = [TILE_VOID, TILE_FLOOR, TILE_WALL, TILE_TARGET]
    else:
        tiles = [TILE_VOID, TILE_FLOOR, TILE_WALL_2BPP, TILE_TARGET_2BPP]
        for idx, t in enumerate(tiles):
            check_2bpp_quadrants(f"{port}:tile_{idx}", t, pal)
    rows = []
    for y in range(16):
        row = []
        for t in tiles:
            row.extend(pal[ch] for ch in t[y])
        rows.append(row)
    write_png(ROOT / f"assets/{port}/sokoban_tiles.png", 64, 16, rows)


def build_tiled_files(port: str):
    tsj = {
        "columns": 4,
        "image": f"../{port}/sokoban_tiles.png",
        "imageheight": 16,
        "imagewidth": 64,
        "margin": 0,
        "name": f"sokoban_tiles_{port}",
        "spacing": 0,
        "tilecount": 4,
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tiles": [
            {
                "id": 2,
                "properties": [{"name": "solid", "type": "bool", "value": True}],
            }
        ],
        "tilewidth": 16,
        "type": "tileset",
        "version": "1.10",
    }
    (ROOT / "assets" / "maps").mkdir(parents=True, exist_ok=True)
    (ROOT / "assets" / "maps" / f"sokoban_tiles_{port}.tsj").write_text(json.dumps(tsj, indent=2) + "\n", encoding="utf-8")

    # Base 40x15 Tiled map filled with void (GID 1).
    # GB/NGPC draw all 8x8 tiles via map_set overlay; SNES & Desktop pre-bake
    # the 8x8 perimeter walls + 6x6 floor room at (col=2, row=3).
    data = [1] * (40 * 15)
    if port == "snes":
        for gy in range(8):
            for gx in range(8):
                is_border = gy == 0 or gy == 7 or gx == 0 or gx == 7
                gid = 3 if is_border else 2  # 1-based GIDs: 3=wall, 2=floor
                data[(3 + gy) * 40 + (2 + gx)] = gid
    tmx = {
        "compressionlevel": -1,
        "height": 15,
        "infinite": False,
        "layers": [
            {
                "data": data,
                "height": 15,
                "id": 1,
                "name": "ground",
                "opacity": 1,
                "type": "tilelayer",
                "visible": True,
                "width": 40,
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
        "tilesets": [{"firstgid": 1, "source": f"sokoban_tiles_{port}.tsj"}],
        "tilewidth": 16,
        "type": "map",
        "version": "1.10",
        "width": 40,
    }
    (ROOT / "assets" / "maps" / f"board_{port}.json").write_text(json.dumps(tmx, indent=2) + "\n", encoding="utf-8")


def main():
    for port in ("snes", "gb", "ngpc"):
        pal = PALETTES[port]
        for name, art in SPRITES.items():
            if name == "dust_puff" and port != "snes":
                continue
            if port in ("gb", "ngpc"):
                check_2bpp_quadrants(f"{port}:{name}", art, pal)
            write_png(ROOT / f"assets/{port}/{name}.png", 16, 16, draw_ascii(art, pal))
        if port == "snes":
            write_png(ROOT / "assets/snes/target_marker.png", 16, 16, draw_ascii(TILE_TARGET, pal))
            write_png(ROOT / "assets/snes/inner_wall.png", 16, 16, draw_ascii(TILE_WALL, pal))
        build_tileset_png(port)
        build_tiled_files(port)

    audio_dir = ROOT / "assets/audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    for fname, content in AUDIO_FILES.items():
        (audio_dir / fname).write_text(content, encoding="utf-8")

    print("Regenerated upgraded Paw Sokoban assets for snes, gb, ngpc, and audio.")


if __name__ == "__main__":
    main()
