#!/usr/bin/env python3
"""Generate shared pixel art, Tiled maps, desktop map builders and .m8t audio
for Siege of Avalon (examples/hard/siege_of_avalon).

Pure Python standard library generator.

ALL targets (Desktop, SNES, Game Boy, NGPC, NES, Neo Geo, N64, Dreamcast,
GameCube and Wii) reference the EXACT SAME sprite PNGs, the EXACT SAME tileset
PNG, the EXACT SAME Tiled map JSONs and the EXACT SAME audio scores under
assets/shared and assets/audio. Desktop builds its runtime tilemap from
config/maps_data.maco, which mirrors the shared Tiled map JSONs using the
shared tileset; PCM-only ports read WAV companions rendered from the same
.m8t note sequences.

The single canonical art set is authored to satisfy every target at once:
- 16x16 sprites use at most 3 opaque colours (fits GB/NGPC 2bpp/4-colour
  hardware palettes directly and the SNES 15-colour shared OBJ palette).
- 16x16 background tiles use at most 3 colours per 8x8 quadrant and fit the
  NGPC 16-palette background bank plus the GB 4-shade background palette.
- The whole tileset uses at most 15 opaque colours (exact SNES BG palette).
"""
import json
import math
import struct
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SHARED_DIR = ROOT / "assets" / "shared"

# =============================================================================
# MASTER PALETTE - one shared 15-colour palette for every platform/asset
# All components are multiples of 17 so NGPC RGB444 keeps them exact.
# GB luminance buckets: WHITE->0; GOLD/SILVER/LIME/TEAL->1;
#                       STONE/CRIMSON/ORANGE/PURPLE/GREEN/BROWN/BLUE->2;
#                       INK/NIGHT/DEEP_RED->3.
# =============================================================================
T = (0, 0, 0, 0)
PAL = {
    "K": (16, 16, 16, 255),       # INK (matches engine font black palette)
    "N": (17, 17, 51, 255),       # NIGHT
    "W": (255, 255, 255, 255),    # WHITE
    "Y": (255, 221, 85, 255),     # GOLD
    "S": (187, 204, 221, 255),    # SILVER
    "L": (153, 221, 119, 255),    # LIME
    "T": (136, 153, 153, 255),    # STONE
    "R": (238, 68, 68, 255),      # CRIMSON
    "O": (255, 136, 34, 255),     # ORANGE
    "P": (170, 85, 238, 255),     # PURPLE
    "G": (85, 170, 85, 255),      # GREEN
    "B": (136, 85, 51, 255),      # BROWN
    "C": (68, 136, 238, 255),     # BLUE
    "D": (136, 34, 51, 255),      # DEEP_RED
    "E": (68, 204, 221, 255),     # TEAL
}
SKY_DEFAULT = (88, 176, 248)
BLACK = (16, 16, 16)
WHITE = (255, 255, 255)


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


def art_rows(art, name):
    assert len(art) == 16, f"{name}: expected 16 rows, got {len(art)}"
    for i, row in enumerate(art):
        assert len(row) == 16, f"{name}: row {i} has {len(row)} chars: {row!r}"
    return art


def render_art(art, name):
    art_rows(art, name)
    rows = []
    for row in art:
        out = []
        for ch in row:
            out.append(T if ch == "." else PAL[ch])
        rows.append(out)
    return rows


# =============================================================================
# SPRITES (16x16, <= 3 opaque colours each, <= 15 colours in total)
# =============================================================================
SPR_CURSOR = [
    "YYYYY......YYYYY",
    "YWWWK......KWWWY",
    "YWK..........KWY",
    "YK............KY",
    "Y..............Y",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "Y..............Y",
    "YK............KY",
    "YWK..........KWY",
    "YWWWK......KWWWY",
    "YYYYY......YYYYY",
]

SPR_SQUIRE = [
    ".....KKKKKK.....",
    "....KYYYYYYK....",
    "...KYWWWWWWYK...",
    "...KYWKWWKWYK...",
    "....KWWKKWWK....",
    "...KKYWWWWYKK...",
    "..KYYYYWWYYYYK..",
    "..KYYKYYYYKYYK..",
    "..KYYKYYYYKYYK..",
    "...KKKYYYYKKK...",
    "....KYYYYYYK....",
    "....KYYKKYYK....",
    "....KYYKKYYK.KK.",
    "....KYYKKYYKKYYK",
    "....KKK..KKKKYYK",
    ".............KK.",
]

SPR_CROSSBOW = [
    "....KKKKKK......",
    "...KSSSSSSK.....",
    "..KSSKKKKSSK.KK.",
    "..KSKRRRRKSKKSSK",
    "..KSKRRRRKSKKSSK",
    "...KKRRRRKKKKSK.",
    "..KKSSRRRRSSKKSK",
    "..KSSSRRRRSSSKK.",
    "..KSSSRRRRSSSK..",
    "...KKKRRRRKKK...",
    "....KSSSSSSK....",
    "....KRSSSSRK....",
    "....KRKKKKRK....",
    "....KSSK.KSSK...",
    "....KKK...KKK...",
    "................",
]

SPR_TEMPLAR = [
    "...KKKKKKKK.....",
    "..KSSWWWWSSK....",
    "..KSWKKKKWSK.KK.",
    "..KSWKSSKWSKKSK.",
    "..KSWKSSKWSKKSK.",
    "..KSWKKKKWSKKSK.",
    ".KKSWWWWWWSSKKK.",
    ".KSWWKKKKWWSSK..",
    ".KSWKWWWWKWSSK..",
    ".KSWKWWWWKWSSK..",
    ".KSWKWWWWKWSSK..",
    ".KSWWKKKKWWSSK..",
    "..KKWWWWWWKK....",
    "...KSSKKSSK.....",
    "...KKK..KKK.....",
    "................",
]

SPR_TEMPLAR_DMG = [
    "...KKKKKKKK.....",
    "..KSSSTTTSSK....",
    "..KSTKKKKTSK.KK.",
    "..KSTKSSKTSKKSK.",
    "..KSTKSSKTSKKSK.",
    "..KSTKKKKTSKKSK.",
    ".KKSTTTTTTSSKKK.",
    ".KSTTKKKKTTSSK..",
    ".KSTKTTTTKTSSK..",
    ".KSTKTKKTKTSSK..",
    ".KSTKTTTTKTSSK..",
    ".KSTTKKKKTTSSK..",
    "..KKTTTTTTKK....",
    "...KSSKKSSK.....",
    "...KKK..KKK.....",
    "................",
]

SPR_MAGE = [
    ".......KK.......",
    "......KPPK......",
    ".....KPPPPK.KK..",
    "....KPPKKPPKKOOK",
    "....KPKPPKPKOOK.",
    "....KPPKKPPKKOK.",
    "....KKPPPPPPKK..",
    "...KPPPPPPPPK...",
    "...KPKKPPKKPK...",
    "...KPKPPPPKPK...",
    "...KPPKKKKPPK...",
    "...KPPPPPPPPK.K.",
    "...KPPKKKKPPKKOK",
    "...KKPK..KPKKOK.",
    "....KK....KK.KK.",
    "................",
]

SPR_ELF_SCOUT_0 = [
    ".....KKKKK......",
    "....KGGGGGK.....",
    "...KGGKGGKGK....",
    "...KGKLLKLGK....",
    "....KGGGGGK.....",
    "..KKKGGGGGKK....",
    ".KLLKGKKGGK.....",
    ".KLLKGGGGGK.....",
    "..KK.KGGGGK.....",
    ".....KGGGGK.....",
    "....KGGKKGGK....",
    "....KGK..KGK....",
    "...KKGK..KGKK...",
    "...KKK....KKK...",
    "................",
    "................",
]

SPR_ELF_SCOUT_1 = [
    ".....KKKKK......",
    "....KGGGGGK.....",
    "...KGGKGGKGK....",
    "...KGKLLKLGK....",
    "....KGGGGGK.....",
    "KK..KGGGGGKK....",
    "KLLKKGKKGGK.....",
    ".KLLKGGGGGK.....",
    "..KK.KGGGGK.....",
    ".....KGGGGK.....",
    "...KGGK..KGGK...",
    "..KGK......KGK..",
    "..KKK......KKK..",
    "................",
    "................",
    "................",
]

SPR_ELF_LANCER_0 = [
    "......KKKKK.....",
    ".....KGGGGGK....",
    "....KGKSSKGGK...",
    "....KGKSSKGGK...",
    "KK...KGGGGGK....",
    "KSKKKGGGGGGK....",
    "KSSSSKKGGKKK....",
    ".KKK.KGGGGK.....",
    "....KGGGGGGK....",
    "....KSSSSSK.....",
    "....KGGGGGGK....",
    "....KGK..KGK....",
    "...KKGK..KGKK...",
    "...KKK....KKK...",
    "................",
    "................",
]

SPR_ELF_LANCER_1 = [
    ".....KKKKK......",
    "....KGGGGGK.....",
    "...KGKSSKGGK....",
    "...KGKSSKGGK....",
    "KK..KGGGGGK.....",
    "KSKKGGGGGGGK....",
    "KSSSKKGGKKKK....",
    ".KKK.KGGGGK.....",
    "....KGGGGGGK....",
    "....KSSSSSK.....",
    "....KGGGGGGK....",
    "...KGK....KGK...",
    "..KKGK....KGKK..",
    "..KKK......KKK..",
    "................",
    "................",
]

SPR_WITCH_0 = [
    ".......KK.......",
    "......KPPK......",
    ".....KPPPPK.....",
    "....KPPKKPPK....",
    "...KKKKKKKKKK...",
    ".....KPKKPK..S..",
    "......KSSK..KS..",
    ".....KKPPKKKS...",
    "....KPPPPPPKS...",
    "...KPPPPPPPPK...",
    "..KKKKKPPKKKK...",
    "..KSSSSSSSSSSK..",
    "...KKKKKKKKKK...",
    ".....KPPKPPK....",
    "....KPPK.KPPK...",
    "....KKK...KKK...",
]

SPR_WITCH_1 = [
    ".......KK.......",
    "......KPPK......",
    ".....KPPPPK.....",
    "....KPPKKPPK....",
    "...KKKKKKKKKK...",
    ".....KPKKPK.KS..",
    "......KSSK..S...",
    ".....KKPPKKKS...",
    "....KPPPPPPKS...",
    "...KPPPPPPPPK...",
    "..KKKKKPPKKKK...",
    "..KSSSSSSSSSSK..",
    "...KKKKKKKKKK...",
    "....KPPK.KPPK...",
    "...KPPK...KPPK..",
    "...KKK.....KKK..",
]

SPR_OGRE_0 = [
    "....KKKKKKKK....",
    "...KGGGGGGGGK...",
    "..KGGKGGGGKGGK..",
    "..KGKKGGGGKKGK..",
    "..KGGGGGGGGGGK..",
    ".KKKGGGGGGGGKKK.",
    ".KBBKGGGGGGKBBK.",
    ".KBBKKGGGGKKBBK.",
    ".KBBKGGGGGGKBBK.",
    "..KKKKGGGGKKKK..",
    "...KGGGGGGGGK...",
    "...KGGGKKGGGK...",
    "...KGGK..KGGK...",
    "..KBBBK..KBBBK..",
    "..KBBBK..KBBBK..",
    "..KKKKK..KKKKK..",
]

SPR_OGRE_1 = [
    ".KKK............",
    ".KBBK.KKKKKKKK..",
    ".KBBKKGGGGGGGGK.",
    "..KKKGGKGGGGKGGK",
    "....KGKKGGGGKKGK",
    "....KGGGGGGGGGGK",
    "...KGGGGGGGGGGK.",
    "...KBBKGGGGKBBK.",
    "...KBBKKGGKKBBK.",
    "....KKKGGGGKKK..",
    "....KGGGGGGGGK..",
    "....KGGGKKGGGK..",
    "....KGGK..KGGK..",
    "...KBBBK..KBBBK.",
    "...KBBBK..KBBBK.",
    "...KKKKK..KKKKK.",
]

SPR_BOLT = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "..........KK....",
    ".KKKKKKKKKKSSK..",
    ".KWWSSSSSSSWWK..",
    ".KKKKKKKKKKSSK..",
    "..........KK....",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
]

SPR_FIREBALL = [
    "................",
    "................",
    "......KKKK......",
    "....KKRRRRKK....",
    "...KRRRRRRRRK...",
    "..KRRROOOORRRK..",
    "..KRROOOOOORRK..",
    ".KRROOORROOORRK.",
    ".KRROOORROOORRK.",
    "..KRROOOOOORRK..",
    "..KRRROOOORRRK..",
    "...KRRRRRRRRK...",
    "....KKRRRRKK....",
    "......KKKK......",
    "................",
    "................",
]

SPR_GOLD = [
    "................",
    ".....KKKKKK.....",
    "...KKYYYYYYKK...",
    "..KYYWWWWWWYYK..",
    ".KYYWWYYYYWWYYK.",
    ".KYYWYKYYKYWYYK.",
    ".KYYWYKYYKYWYYK.",
    ".KYYWYYYYYYWYYK.",
    ".KYYWYKYYKYWYYK.",
    ".KYYWYKYYKYWYYK.",
    ".KYYWWYYYYWWYYK.",
    "..KYYWWWWWWYYK..",
    "...KKYYYYYYKK...",
    ".....KKKKKK.....",
    "................",
    "................",
]

SPR_MOWER = [
    "................",
    "................",
    "................",
    "..KK............",
    "..KSK...........",
    "..KSSK...KKKK...",
    "..KSSKKKKSSSSKK.",
    "..KSSSSSSSSSSSK.",
    "..KSSKKKKKKKSSK.",
    "..KSSKYYYYKSSSK.",
    "..KSSKKKKKKKSSK.",
    "..KSSSSSSSSSSSK.",
    "...KKKKKKKKKKK..",
    "..KSSKK..KKSSK..",
    "..KSSK....KSSK..",
    "...KK......KK...",
]

SPR_SELECT_FRAME = [
    "YYYYYYYYYYYYYYYY",
    "YWWYYYYYYYYYYWWY",
    "YWYYYYYYYYYYYYWY",
    "YYY..........YYY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YY............YY",
    "YYY..........YYY",
    "YWYYYYYYYYYYYYWY",
    "YWWYYYYYYYYYYWWY",
    "YYYYYYYYYYYYYYYY",
]

SPR_CARD_COOL = [
    "KK..KK..KK..KK..",
    "KK..KK..KK..KK..",
    "................",
    "................",
    "..KK..KK..KK..KK",
    "..KK..KK..KK..KK",
    "................",
    "................",
    "KK..KK..KK..KK..",
    "KK..KK..KK..KK..",
    "................",
    "................",
    "..KK..KK..KK..KK",
    "..KK..KK..KK..KK",
    "................",
    "................",
]

SPRITE_DEFS = [
    ("cursor", SPR_CURSOR),
    ("squire", SPR_SQUIRE),
    ("crossbow", SPR_CROSSBOW),
    ("templar", SPR_TEMPLAR),
    ("templar_dmg", SPR_TEMPLAR_DMG),
    ("mage", SPR_MAGE),
    ("elf_scout_0", SPR_ELF_SCOUT_0),
    ("elf_scout_1", SPR_ELF_SCOUT_1),
    ("elf_lancer_0", SPR_ELF_LANCER_0),
    ("elf_lancer_1", SPR_ELF_LANCER_1),
    ("witch_0", SPR_WITCH_0),
    ("witch_1", SPR_WITCH_1),
    ("ogre_0", SPR_OGRE_0),
    ("ogre_1", SPR_OGRE_1),
    ("bolt", SPR_BOLT),
    ("fireball", SPR_FIREBALL),
    ("gold", SPR_GOLD),
    ("mower", SPR_MOWER),
    ("select_frame", SPR_SELECT_FRAME),
    ("card_cool", SPR_CARD_COOL),
]


# =============================================================================
# TILESET (36 shared 16x16 tiles in one 576x16 PNG strip)
# =============================================================================
TILE_GRASS_A = [
    "LLLLLLLLLLLLLLLL",
    "LLLGLLLLLLGLLLLL",
    "LLGGGLLLLGGGLLLL",
    "LLLGLLGLLLGLLLLL",
    "LLLLLLGGLLLLLLLL",
    "LLGLLLLLLLLLGLLL",
    "LGGGLLLGLLLGGGLL",
    "LLGLLLGGGLLLGLLL",
    "LLLLLLLLGLLLLLLL",
    "LLGLLLLLLLLGLLLL",
    "LGGGLLLGLLLGGGLL",
    "LLGLLLGGGLLLGLLL",
    "LLLLLLLLLLLLLLLL",
    "LLLLLGLLLLLLGLLL",
    "LLLLGGGLLLLGGGLL",
    "LLLLLGLLLLLLGLLL",
]

TILE_GRASS_B = [
    "GGGGGGGGGGGGGGGG",
    "GGGLGGGGGGLGGGGG",
    "GGLLLGGGGLLLGGGG",
    "GGGLGGLGGLGGGGGG",
    "GGGGGGLLGGGGGGGG",
    "GGLGGGGGGGGLGGGG",
    "GLLLGGGLGGLLLGGG",
    "GGLLLGLLLGGGLGGG",
    "GGGGGGGGLGGGGGGG",
    "GGLGGGGGGGGLGGGG",
    "GLLLGGGLGGLLLGGG",
    "GGLLLGLLLGGGLGGG",
    "GGGGGGGGGGGGGGGG",
    "GGGGGGLGGGGGGLGG",
    "GGGGLLLGGGGLLLGG",
    "GGGGGGLGGGGGGLGG",
]

TILE_STONE_WALL = [
    "SSSSSSSSSSSSSSSS",
    "STTTTSTTTTTSTTTS",
    "STTTTSTTTTTSTTTS",
    "STTTTSTTTTTSTTTS",
    "SKKKKKSKKKKKSKKS",
    "SSSSSSSSSSSSSSSS",
    "STTTSSTTTTSTTTTS",
    "STTTSSTTTTSTTTTS",
    "STTTSSTTTTSTTTTS",
    "SKKKKKSKKKKKSKKS",
    "SSSSSSSSSSSSSSSS",
    "STTTTSTTTTTSTTTS",
    "STTTTSTTTTTSTTTS",
    "STTTTSTTTTTSTTTS",
    "SKKKKKSKKKKKSKKS",
    "SSSSSSSSSSSSSSSS",
]

TILE_STONE_DARK = [
    "NNNNNNNNNNNNNNNN",
    "NKKKKNNKKKKNNKKN",
    "NKTTKNNKTTKNNKTN",
    "NKKKKNNKKKKNNKKN",
    "NNNNNNNNNNNNNNNN",
    "NNKKKNNNKKKNNNKK",
    "NNKTKNNNKTKNNNKT",
    "NNKKKNNNKKKNNNKK",
    "NNNNNNNNNNNNNNNN",
    "NKKKKNNKKKKNNKKN",
    "NKTTKNNKTTKNNKTN",
    "NKKKKNNKKKKNNKKN",
    "NNNNNNNNNNNNNNNN",
    "NNKKKNNNKKKNNNKK",
    "NNKTKNNNKTKNNNKT",
    "NNKKKNNNKKKNNNKK",
]

TILE_SKY_NIGHT = [
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNSNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NSNNNNNNNNNNNNNN",
    "NNNNNNNNNSNNNNNN",
    "NNNNNNNNNNSNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNSNN",
    "NSNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNNNNNNNNSNNN",
    "NNNNNNNNNNNNNNNN",
    "NNNNNSNNNNNNNNNN",
    "NNNNNNNNNNNNNNNN",
]

TILE_BANNER = [
    "KKKKKKKKKKKKKKKK",
    "KYYYYYYYYYYYYYYK",
    "KYDDDDDDDDDDDDYK",
    "KYDKDDDDDDDDKDYK",
    "KYDKDYYYYYYDKDYK",
    "KYDKDYDDDDYDKDYK",
    "KYDKDYDYYDYDKDYK",
    "KYDKDYDYYDYDKDYK",
    "KYDKDYDDDDYDKDYK",
    "KYDKDYYYYYYDKDYK",
    "KYDKDDDDDDDDKDYK",
    "KYDDDDDDDDDDDDYK",
    "KYYYYYYYYYYYYYYK",
    "KKDDDDDDDDDDDDKK",
    "KKKDDDDDDDDDDKKK",
    "KKKKKKKKKKKKKKKK",
]

TILE_FOREST = [
    "KKKKKKKKKKKKKKKK",
    "KKGGGGKKGGGGGGKK",
    "KGGLLGGKGGLLGGGK",
    "KGLGGGGGKGLGGGGK",
    "KGGGGGGGKGGGGGGK",
    "KKGGGGKKKGGGGGKK",
    "KKKKKKKKKKKKKKKK",
    "KKGGGGGKKKGGGGKK",
    "KGGLLGGGKGGLLGGK",
    "KGLGGGGGKGLGGGGK",
    "KGGGGGGGKGGGGGGK",
    "KKGGGGKKKGGGGGKK",
    "KKKKKKKKKKKKKKKK",
    "KKGGGGKKKGGGGGGK",
    "KGGLLGGKGGLLGGGK",
    "KKKKKKKKKKKKKKKK",
]

TILE_FOREST_DEEP = [
    "NNNNNNNNNNNNNNNN",
    "NKGGGGNNKGGGGGNK",
    "NGGGGGGKNGGGGGGN",
    "NGGKGGGGNGGKGGGN",
    "NKGGGGGNKGGGGGGN",
    "NNKGGGNNNKGGGGNN",
    "NNNNNNNNNNNNNNNN",
    "NKGGGGGNNKGGGGNN",
    "NGGKGGGGNGGKGGGN",
    "NGGGGGGKNGGGGGGN",
    "NKGGGGGNKGGGGKGN",
    "NNKGGGNNNKGGGNNN",
    "NNNNNNNNNNNNNNNN",
    "NKGGGGNNKGGGGGGN",
    "NGGKGGGKNGGKGGGK",
    "NNNNNNNNNNNNNNNN",
]

TILE_MOAT = [
    "CCCCCCCCCCCCCCCC",
    "CEEECCCCCEEECCCC",
    "CEKECCCCCCEKECCC",
    "CCCCCCCCCCCCCCCC",
    "CCCCEEECCCCCEEEC",
    "CCCCCEKECCCCCCEK",
    "CCCCCCCCCCCCCCCC",
    "KCCCCCCCCCCCCCCC",
    "CCCCCCCCEEECCCCC",
    "CCCCCCCCCEKECCCC",
    "CKCCCCCCCCCCCCCC",
    "CCCCCCCCCCCCCCCC",
    "CCCCEEECCCCCEEEC",
    "CCCCCEKECCCCCCEK",
    "CKCCCCCCCCCCCCCC",
    "CCCCCCCCCCCCCCCC",
]

TILE_GATE_PATH = [
    "TTTTTTTTTTTTTTTT",
    "TSSSSSSTTTTTTTTT",
    "TSKKKKSKKKKKKKKT",
    "TSKTTTTSSTTTTTKT",
    "TTKTTTTTSTTTTTKT",
    "TTKTTTTTSTTTTTKT",
    "TTKTTTTTSTTTTTKT",
    "TTKKKKKKSTTTTKKT",
    "TSSSSSSSTTTTTTTT",
    "TTTTTTTTSSSSSSST",
    "TTTTTTTTSKKKKKST",
    "TTKTTTTTSKTTTKSK",
    "TTKTTTTTSKTTTKSK",
    "TTKKKKKKKKKKKKKK",
    "TSSSSSSSTTTTTTTT",
    "TTTTTTTTTTTTTTTT",
]

TILE_MOWER_READY = [
    "TTTTTTTTTTTTTTTT",
    "TTTTTTTTTTTTTTTT",
    "TTTKTTTTTTTTTTTT",
    "TTKSKTTTTTTTTTTT",
    "TTKSKTTTTTSSTTTT",
    "TTKSKTTTTSSKKSTT",
    "TTKSKTTTSSKKSSKT",
    "TTKSKTTSSSSSSSKT",
    "TTKSKTTSSKKKSSKT",
    "TTKSKTTSSKSSKSKT",
    "TTKSKTTSSSSSSSKT",
    "TTKSKTTSSKKKSSKT",
    "TTKSKTTTSSSSSKKT",
    "TTKKTTTTKKKKKKTT",
    "TKKKKTTKKSSKKKKT",
    "TKKKKTTKKSSKKKKT",
]

TILE_MOWER_SPENT = [
    "TTTTTTTTTTTTTTTT",
    "TTTTTTTTTTTTTTTT",
    "TTKTTTTTTTTTTTTT",
    "TTKSKTTTTTTTTTTT",
    "TTKSKTTTTTTTTTTT",
    "TTKSKTTTKKKKKTTT",
    "TTKSKTTKSSSSSKTT",
    "TTKSKTTKSKKKSKTT",
    "TTKSKTTKSKKSKTTT",
    "TTKSKTTKSKKKSKTT",
    "TTKSKTTKSSSSSKTT",
    "TTKSKTTTKKKKKTTT",
    "TTKKTTTTTTTTTTTT",
    "TTKTTTTTTTTTTTTT",
    "TTTTTTTTTTTTTTTT",
    "TTTTTTTTTTTTTTTT",
]

TILE_GOLDBOX = [
    "KKKKKKKKKKKKKKKK",
    "KBBBBBBBBBBBBBBK",
    "KBBBBYYYYYYBBBBK",
    "KBBBYYYKKYYYBBBK",
    "KBBYYYKYYKYYYBBK",
    "KBBYYKYYYYKYYBBK",
    "KBBYYKYYYYKYYBBK",
    "KBBYYYKYYKYYYBBK",
    "KBBBYYYKKYYYBBBK",
    "KBBBBYYYYYYBBBBK",
    "KBBBBBBBBBBBBBBK",
    "KBKBBBBBBBBBBKBK",
    "KBKBBBBBBBBBBKBK",
    "KBBBBBBBBBBBBBBK",
    "KBBBBBBBBBBBBBBK",
    "KKKKKKKKKKKKKKKK",
]

TILE_SEEDBANK = [
    "KKKKKKKKKKKKKKKK",
    "KNNNNNNNNNNNNNNK",
    "KNBBBBNNNNBBBBNK",
    "KNBBBBNNNNBBBBNK",
    "KNBBBBNNNNBBBBNK",
    "KNNNNNNNNNNNNNNK",
    "KNBBBBBBBBBBBNNK",
    "KNBBBBBBBBBBBNNK",
    "KNNNNNNNNNNNNNNK",
    "KNNBBBBBBBBBNNNK",
    "KNNBBBBBBBBBNNNK",
    "KNNNBBBBBBBNNNNK",
    "KNNNNNNNNNNNNNNK",
    "KNBBBBBBBBBBBNNK",
    "KNBBBBBBBBBBBNNK",
    "KKKKKKKKKKKKKKKK",
]

# 14x12 card emblems (rows 2..13, columns 1..14 of the 16x16 card tile)
ICON_SQUIRE = [
    "..............",
    "....IIIIII....",
    "...IIIIIIII...",
    "...II..II.II..",
    "...IIIIIIII...",
    "....IIIIII....",
    "...II.II.II...",
    "..II..II..II..",
    "..IIIIIIIIII..",
    "...II....II...",
    "...II....II...",
    "..............",
]
ICON_CROSSBOW = [
    "..............",
    "......II......",
    "..II..II..II..",
    ".I..I.II.I..I.",
    ".I...IIII...I.",
    ".I...IIII...I.",
    ".I..II..II..I.",
    "..II..II..II..",
    "......II......",
    "....IIIIII....",
    "...II....II...",
    "..............",
]
ICON_TEMPLAR = [
    "..............",
    "..IIIIIIIIII..",
    "..IIII..IIII..",
    "..IIII..IIII..",
    "..IIIIIIIIII..",
    "..IIIIIIIIII..",
    "...IIIIIIII...",
    "...IIIIIIII...",
    "....IIIIII....",
    ".....IIII.....",
    "......II......",
    "..............",
]
ICON_MAGE = [
    ".......II.....",
    "......IIII....",
    ".....IIIIII...",
    "....II.II.II..",
    "....IIIIIIII..",
    "...IIIIIIIIII.",
    "...IIIIIIIIII.",
    "..IIIIIIIIIIII",
    "..IIIIIIIIIIII",
    "..IIIIIIIIIIII",
    "...IIIIIIIIII.",
    "..............",
]
ICON_SHOVEL = [
    "............II",
    "...........II.",
    "..........II..",
    ".........II...",
    "........II....",
    ".......II.....",
    "......II......",
    ".....II.......",
    "....II........",
    "...IIII.......",
    "..IIIIII......",
    "...IIII.......",
]


ICON_COOL = [
    "..............",
    "...IIIIIIII...",
    "...II....II...",
    "...II....II...",
    "....II..II....",
    ".....IIII.....",
    "......II......",
    ".....IIII.....",
    "....II..II....",
    "...II....II...",
    "...IIIIIIII...",
    "..............",
]


def make_card(border, bg, icon, icon_rows):
    rows = []
    rows.append(border * 16)
    for r in icon_rows:
        assert len(r) == 14, f"card icon row length {len(r)}: {r!r}"
        rows.append(border + "".join(bg if ch == "." else icon for ch in r) + border)
    # rows = 1 + 12 = 13, add 2 blank bg rows + bottom border = 16
    rows.append(border + bg * 14 + border)
    rows.append(border + bg * 14 + border)
    rows.append(border * 16)
    return rows


# Two-tone glyphs composited over flat grass for GB/NGPC tile overlays
UNIT_ICON_SQUIRE = [
    "................",
    ".....KKKKKK.....",
    "....KWWWWWWK....",
    "...KWKKWWKKWK...",
    "...KWKWWWWKWK...",
    "....KWWWWWWK....",
    "...KKWWWWWWKK...",
    "..KWWKWWWWKWWK..",
    "..KWWKWWWWKWWK..",
    "...KKKWWWWKKK...",
    "....KWWWWWWK....",
    "....KWKKKKWK....",
    "....KWK..KWK....",
    "...KKWK..KWKK...",
    "...KKK....KKK...",
    "................",
]
UNIT_ICON_CROSSBOW = [
    "................",
    "....KKKKKK......",
    "...KWWWWWWK.....",
    "..KWWKWWKWWK....",
    "..KWKKKKKKWK....",
    "...KWWWWWWK.....",
    "..KKWWWWWWKK....",
    ".KWWKWWWWKWWKK..",
    ".KWKKWWWWKKWWWK.",
    "..KKKWWWWKKWWWK.",
    "....KWWWWK.KWWK.",
    "....KWKKWK..KK..",
    "....KWK.KWK.....",
    "....KWK.KWK.....",
    "...KKK...KKK....",
    "................",
]
UNIT_ICON_TEMPLAR = [
    "....KKKKKKKK....",
    "...KWWWWWWWWK...",
    "..KWWKKWWKKWWK..",
    "..KWKWWWWWWKWK..",
    "..KWKKKKKKKKWK..",
    "..KWWKWWWWKWWK..",
    "..KWWKWKKWKWWK..",
    "..KWWKWWWWKWWK..",
    "..KWWKWWWWKWWK..",
    "..KWWKWKKWKWWK..",
    "..KWWKWWWWKWWK..",
    "...KWWKKKKWWK...",
    "...KWWWWWWWWK...",
    "....KKKKKKKK....",
    "................",
    "................",
]
UNIT_ICON_MAGE = [
    ".......KK.......",
    "......KWWK......",
    ".....KWWWWK.....",
    "....KWWKKWWK....",
    "....KWKKKKWK....",
    "...KKWWWWWWKK...",
    "..KWWKWWWWKWWK..",
    "..KWWKWKKWKWWK..",
    "..KWWKWWWWKWWK..",
    "..KWWKWKKWKWWK..",
    "..KWWKWWWWKWWK..",
    "...KKWWWWWWKK...",
    "...KWWWWWWWWK...",
    "...KKKKKKKKKK...",
    "................",
    "................",
]


def make_composite(grass, icon_rows):
    art_rows(icon_rows, "unit_icon")
    rows = []
    for r in icon_rows:
        rows.append("".join(grass if ch == "." else ch for ch in r))
    return rows


# Tile GID order (1-based) - keep in sync with config/platform_assets.maco
TILE_ORDER = [
    ("grass_a", TILE_GRASS_A),
    ("grass_b", TILE_GRASS_B),
    ("stone_wall", TILE_STONE_WALL),
    ("stone_dark", TILE_STONE_DARK),
    ("sky_night", TILE_SKY_NIGHT),
    ("banner", TILE_BANNER),
    ("forest", TILE_FOREST),
    ("forest_deep", TILE_FOREST_DEEP),
    ("moat", TILE_MOAT),
    ("gate_path", TILE_GATE_PATH),
    ("mower_ready", TILE_MOWER_READY),
    ("mower_spent", TILE_MOWER_SPENT),
    ("goldbox", TILE_GOLDBOX),
    ("seedbank", TILE_SEEDBANK),
    ("card_squire_ready", make_card("K", "W", "Y", ICON_SQUIRE)),
    ("card_xbow_ready", make_card("K", "W", "S", ICON_CROSSBOW)),
    ("card_templar_ready", make_card("K", "W", "S", ICON_TEMPLAR)),
    ("card_mage_ready", make_card("K", "W", "O", ICON_MAGE)),
    ("card_shovel_ready", make_card("K", "W", "Y", ICON_SHOVEL)),
    ("card_cool", make_card("K", "T", "S", ICON_COOL)),
    ("card_squire_sel", make_card("Y", "W", "Y", ICON_SQUIRE)),
    ("card_xbow_sel", make_card("Y", "W", "S", ICON_CROSSBOW)),
    ("card_templar_sel", make_card("Y", "W", "S", ICON_TEMPLAR)),
    ("card_mage_sel", make_card("Y", "W", "O", ICON_MAGE)),
    ("unit_squire", make_composite("G", UNIT_ICON_SQUIRE)),
    ("unit_xbow", make_composite("G", UNIT_ICON_CROSSBOW)),
    ("unit_templar", make_composite("G", UNIT_ICON_TEMPLAR)),
    ("unit_mage", make_composite("G", UNIT_ICON_MAGE)),
]
assert len(TILE_ORDER) == 28, len(TILE_ORDER)

TILE = {name: index + 1 for index, (name, _) in enumerate(TILE_ORDER)}

# =============================================================================
# TARGET VALIDATION (mirrors make_native_8bit_assets.py packing rules)
# =============================================================================
def quantize(color, port):
    r, g, b = color[:3]
    if port == "gb":
        light = (r * 299 + g * 587 + b * 114) // 1000
        shade = 0 if light >= 224 else 1 if light >= 160 else 2 if light >= 80 else 3
        gray = (255, 170, 85, 0)[shade]
        return gray, gray, gray
    if port == "ngpc":
        q = [round(c * 15 / 255) for c in (r, g, b)]
        return tuple(v * 17 for v in q)
    return (r, g, b)


def place_palette(sets, colors, size, limit, zero, port):
    colors = set(colors) - {zero}
    if len(colors) > size - 1:
        raise ValueError(
            f"{port}: tile uses {len(colors) + 1} colours incl. background "
            f"(max {size}): {sorted(colors)}"
        )
    for entries in sets:
        if colors <= set(entries):
            return
    for entries in sets:
        if len(set(entries) | colors) <= size - 1:
            entries.extend(sorted(colors - set(entries)))
            return
    if len(sets) >= limit:
        raise ValueError(f"{port}: more than {limit} palettes needed")
    sets.append(sorted(colors))


def validate_sprites(rendered):
    ngpc_sets, gb_sets = [], []
    all_colors = set()
    for name, rows in rendered:
        colors = {rows[y][x][:3] for y in range(16) for x in range(16) if rows[y][x][3]}
        assert len(colors) <= 3, f"sprite {name} has {len(colors)} opaque colours: {colors}"
        all_colors.update(colors)
        place_palette(ngpc_sets, {quantize(c, "ngpc") for c in colors}, 4, 16, None, "ngpc")
        place_palette(gb_sets, {quantize(c, "gb") for c in colors}, 4, 2, None, "gb")
    print(f"sprites: {len(all_colors)} colours, NGPC palettes={len(ngpc_sets)}, GB palettes={len(gb_sets)}")
    assert len(all_colors) <= 15, f"SNES sprite palette limit exceeded: {len(all_colors)}"


def validate_tileset(tile_rows):
    all_colors = set()
    for rows in tile_rows:
        for row in rows:
            for r, g, b, a in row:
                assert a == 255, "background tiles must be opaque"
                all_colors.add((r, g, b))
    assert len(all_colors) <= 15, f"tileset uses {len(all_colors)} colours (SNES max 15)"
    sky_ngpc = quantize(SKY_DEFAULT, "ngpc")
    sky_gb = quantize(SKY_DEFAULT, "gb")
    ngpc_bg, gb_bg = [], []
    place_palette(ngpc_bg, {quantize(WHITE, "ngpc"), quantize(BLACK, "ngpc")}, 4, 16, sky_ngpc, "ngpc")
    place_palette(gb_bg, {quantize(WHITE, "gb"), quantize(BLACK, "gb")}, 4, 1, sky_gb, "gb")
    for tile_index, rows in enumerate(tile_rows):
        for qy in (0, 8):
            for qx in (0, 8):
                quarter = [row[qx:qx + 8] for row in rows[qy:qy + 8]]
                colors = {tuple(c[:3]) for row in quarter for c in row}
                place_palette(ngpc_bg, {quantize(c, "ngpc") for c in colors}, 4, 16, sky_ngpc, "ngpc")
                place_palette(gb_bg, {quantize(c, "gb") for c in colors}, 4, 1, sky_gb, "gb")
    print(f"tileset: {len(all_colors)} colours, NGPC BG palettes={len(ngpc_bg)}, GB BG palettes={len(gb_bg)}")


# =============================================================================
# MAPS (one shared 40x15 Tiled JSON per stage + desktop script mirror)
# =============================================================================
MAP_W, MAP_H = 40, 15
BOARD_COL0, BOARD_ROW0 = 1, 8
CARD_COL0, SHOVEL_COL, SEED_ROW, GATE_COL = 1, 5, 7, 0


def build_stage_map(stage: str):
    """Return list of 600 1-based GIDs using the shared tile GIDs."""
    fill = TILE["forest"] if stage == "a" else TILE["forest_deep"]
    data = [fill] * (MAP_W * MAP_H)

    def put(x, y, tile):
        if 0 <= x < MAP_W and 0 <= y < MAP_H:
            data[y * MAP_W + x] = tile

    # Top HUD/backdrop rows 0..6
    for c in range(MAP_W):
        put(c, 0, TILE["stone_wall"])
        for r in range(1, 5):
            put(c, r, TILE["sky_night"])
        put(c, 5, TILE["stone_dark"])
        put(c, 6, TILE["stone_dark"])
    if stage == "a":
        for r in range(1, 5):
            put(18, r, TILE["banner"])
            put(19, r, TILE["banner"])
    else:
        for r in range(1, 5):
            put(0, r, TILE["banner"])
            put(1, r, TILE["banner"])
            put(18, r, TILE["stone_dark"])
            put(19, r, TILE["stone_dark"])

    # Seed bank row 7: gold box, 4 cards, shovel, wooden slots, forest edge
    put(0, SEED_ROW, TILE["goldbox"])
    put(CARD_COL0 + 0, SEED_ROW, TILE["card_squire_ready"])
    put(CARD_COL0 + 1, SEED_ROW, TILE["card_xbow_ready"])
    put(CARD_COL0 + 2, SEED_ROW, TILE["card_templar_ready"])
    put(CARD_COL0 + 3, SEED_ROW, TILE["card_mage_ready"])
    put(SHOVEL_COL, SEED_ROW, TILE["card_shovel_ready"])
    for c in (6, 7, 8):
        put(c, SEED_ROW, TILE["seedbank"])
    for c in range(9, MAP_W):
        put(c, SEED_ROW, TILE["forest"] if stage == "a" else TILE["forest_deep"])

    # Lawn rows 8..12: col0 gate path, cols1..8 checker lawn, cols9+ forest
    for lr in range(5):
        r = BOARD_ROW0 + lr
        put(GATE_COL, r, TILE["gate_path"])
        for cc in range(8):
            c = BOARD_COL0 + cc
            tile = TILE["grass_a"] if ((cc + lr) % 2 == 0) else TILE["grass_b"]
            put(c, r, tile)
        for c in range(9, MAP_W):
            if stage == "a":
                put(c, r, TILE["forest"] if ((c + r) % 2 == 0) else TILE["forest_deep"])
            else:
                put(c, r, TILE["forest_deep"])

    # Bottom battlements and moat
    for c in range(MAP_W):
        put(c, 13, TILE["stone_wall"])
        put(c, 14, TILE["moat"])
    return data


def write_tileset_and_maps():
    SHARED_DIR.mkdir(parents=True, exist_ok=True)

    # Sprites (same PNGs used by all four platforms)
    rendered_sprites = []
    for name, art in SPRITE_DEFS:
        rows = render_art(art, f"sprite_{name}")
        rendered_sprites.append((name, rows))
        write_png(SHARED_DIR / f"{name}.png", 16, 16, rows)
    validate_sprites(rendered_sprites)

    # Tileset strip (576x16 = 36 tiles, 16px tall as required by SNES exporter)
    tile_rows_rendered = []
    tile_art_rendered = []
    for name, art in TILE_ORDER:
        rows = render_art(art, f"tile_{name}")
        tile_art_rendered.append(rows)
    strip = [[None] * (len(TILE_ORDER) * 16) for _ in range(16)]
    for ti, rows in enumerate(tile_art_rendered):
        for y in range(16):
            for x in range(16):
                strip[y][ti * 16 + x] = rows[y][x]
    validate_tileset(tile_art_rendered)
    write_png(SHARED_DIR / "stage_tiles.png", len(TILE_ORDER) * 16, 16, strip)

    # Tiled tileset descriptor
    tsj = {
        "columns": len(TILE_ORDER),
        "image": "../shared/stage_tiles.png",
        "imageheight": 16,
        "imagewidth": len(TILE_ORDER) * 16,
        "margin": 0,
        "name": "stage_tiles",
        "spacing": 0,
        "tilecount": len(TILE_ORDER),
        "tiledversion": "1.10.2",
        "tileheight": 16,
        "tiles": [],
        "tilewidth": 16,
        "type": "tileset",
        "version": "1.10",
    }
    (ROOT / "assets" / "maps").mkdir(parents=True, exist_ok=True)
    (ROOT / "assets" / "maps" / "stage_tiles.tsj").write_text(json.dumps(tsj, indent=2), encoding="utf-8")

    # Shared Tiled maps + desktop scripted mirror in config/maps_data.maco
    script_lines = [
        "// Auto-generated by make_assets.py. Desktop builds the exact shared",
        "// Tiled maps at runtime with the shared stage_tiles.png tileset.",
    ]
    for stage in ("a", "b"):
        data = build_stage_map(stage)
        doc = {
            "compressionlevel": -1,
            "height": MAP_H,
            "infinite": False,
            "layers": [
                {
                    "data": data,
                    "height": MAP_H,
                    "id": 1,
                    "name": "ground",
                    "opacity": 1,
                    "type": "tilelayer",
                    "visible": True,
                    "width": MAP_W,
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
            "tilesets": [{"firstgid": 1, "source": "stage_tiles.tsj"}],
            "tilewidth": 16,
            "type": "map",
            "version": "1.10",
            "width": MAP_W,
            "properties": [{"name": "snes_unscaled", "type": "bool", "value": True}],
        }
        (ROOT / "assets" / "maps" / f"map_stage_{stage}.json").write_text(
            json.dumps(doc, indent=2), encoding="utf-8"
        )
        # Most frequent tile becomes map_create fill; emit only differences.
        counts = {}
        for gid in data:
            counts[gid] = counts.get(gid, 0) + 1
        fill_gid = max(counts, key=lambda g: (counts[g], -g))
        script_lines.append("")
        script_lines.append(f"FUNCTION build_stage_map_{stage}() {{")
        script_lines.append(f"    map_create({MAP_W}, {MAP_H}, {fill_gid});")
        for y in range(MAP_H):
            for x in range(MAP_W):
                gid = data[y * MAP_W + x]
                if gid != fill_gid:
                    script_lines.append(f"    map_set({x}, {y}, {gid});")
        script_lines.append("    map_enable();")
        script_lines.append("}")
    (ROOT / "config").mkdir(exist_ok=True)
    (ROOT / "config" / "maps_data.maco").write_text(
        "\n".join(script_lines) + "\n", encoding="ascii"
    )


# =============================================================================
# AUDIO (.m8t chiptune tones shared by every platform; PCM WAV companions
# rendered from the same note sequences for PCM-only ports)
# =============================================================================
def generate_audio():
    audio_dir = ROOT / "assets" / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    tracks = {
        "summon.m8t": "# Knight deploy horn + armor clink\n294 2\n440 2\n587 3\n",
        "bolt.m8t": "# Crossbow twang / fireball whoosh\n523 1\n392 2\n",
        "hit.m8t": "# Blade / bite impact\n196 2\n131 2\n",
        "curse.m8t": "# Dark witch hex chime\n622 2\n554 2\n415 3\n311 4\n",
        "gold.m8t": "# Gold coin chime\n587 2\n880 2\n1175 3\n",
        "select.m8t": "# Seed packet tap\n660 1\n880 1\n",
        "mower.m8t": "# Castle lawnmower charge\n147 2\n196 2\n262 2\n98 4\n",
        "clear.m8t": "# Castle victory fanfare\n294 4\n392 4\n440 4\n587 7\n0 2\n440 3\n587 10\n",
        "gameover.m8t": "# Castle fallen horn\n294 5\n262 5\n220 6\n147 12\n",
        "siege_theme.m8t": (
            "# Medieval D Dorian march\n"
            "294 6\n294 3\n330 3\n349 6\n440 6\n"
            "392 6\n349 6\n330 6\n294 6\n"
            "349 6\n392 6\n440 6\n523 6\n"
            "440 6\n392 6\n349 6\n330 12\n"
            "294 6\n440 6\n392 6\n349 6\n"
            "330 6\n262 6\n294 10\n0 4\n"
        ),
    }
    wav_dir = audio_dir / "wav"
    wav_dir.mkdir(parents=True, exist_ok=True)
    for name, content in tracks.items():
        m8t_path = audio_dir / name
        m8t_path.write_text(content, encoding="ascii")
        render_wav(m8t_path, wav_dir / (m8t_path.stem + ".wav"))


def render_wav(source, output, rate=16000):
    """Render the same .m8t tone score to mono 16-bit PCM WAV (16 kHz) for
    PCM-only ports (N64, Dreamcast, Neo Geo, Saturn, GameCube, Wii, etc.). Same melody, same notes."""
    samples = []
    phase = 0.0
    for line in Path(source).read_text(encoding="ascii").splitlines():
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
    output.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output), "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(struct.pack("<" + "h" * len(samples), *samples))


def main():
    write_tileset_and_maps()
    generate_audio()
    print("Siege of Avalon shared sprites, tileset, maps, desktop map script and .m8t audio generated!")


if __name__ == "__main__":
    main()
