#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Sega Dreamcast VMU (Visual Memory Unit) port: P-code -> LC86K assembly.

There is no maintained C compiler for the Sanyo LC86K, so this backend
translates the intermediate P-code straight to assembly (like the Nano and
direct-ASM ports), links it with the hand-written runtime
``src/ports/vmu/vmu_runtime.s`` and assembles everything with the in-house
assembler ``tools/lc86k_asm.py``.  The output is a ``.vms`` mini-game file
(code at offset 0, VMS header at $200) that MAME's ``svmu`` quickload accepts.

Feature set (anything else fails the build with ``unsupported on vmu: ...``):
  * 48x32 1-bit LCD composed in four 8-line bands (no flicker), 8x8 tiles with
    pixel scrolling from pre-shifted tile planes, masked 16x16 sprites with
    pre-shifted/pre-flipped frames, 3x5 font (constant-position texts are
    pre-rendered stamps), ordered-dither fades;
  * entity pool (8 slots), platform physics of the native runtime, collision,
    spawn/destroy/clear_scene, keys, variables, script functions, deterministic
    xorshift random numbers (same sequence as the desktop VM);
  * one Timer 1 PWM square-wave channel: music loop + effects with priority.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

from native_aot import (ASSET_MUSIC, ASSET_SOUND, ASSET_SPRITE, ASSET_TILE, ASSET_TILED,  # noqa: E402
                        OP_NAMES, PORT_IDS, VAR_DOUBLE, VAR_FLOAT, VAR_INT, VAR_LONG,
                        VAR_STRING, Translator, parse_pcode)
import lc86k_asm  # noqa: E402

VIEW_W, VIEW_H = 48, 32
CAM_Y = 184                       # 32-line window onto the 240-line world (same band as PocketStation)
CYCLES_PER_SECOND = 100000        # RC oscillator 600 kHz / 6 (MAME svmu, nominal hardware value)
TICK_HZ = 10                      # game logic + render rate
NENT = 8
TQ_SIZE = 156                     # work RAM text queue: 26 entries of 6 bytes
SQ_BASE = 0xA0                    # work RAM sprite list: 16 entries
SQ_MAX = 15
FILE_LIMIT = 0x10000              # executable flash window of a mini-game (128 blocks)
BLOCK = 512
HEADER_OFFSET = 0x200
CODE_OFFSET = 0x480
SELF_FIELDS = {0: 'self_x', 1: 'self_y', 4: 'self_v0', 5: 'self_v1'}


class VmuError(ValueError):
    pass


def unsupported(what):
    return VmuError(f'unsupported on vmu: {what}')


def _s8(v):
    return v - 256 if v & 0x80 else v


def _s16(v):
    v &= 0xFFFF
    return v - 65536 if v & 0x8000 else v


# --------------------------------------------------------------------- font
# 3x5 glyphs, rows top to bottom, bit 2 = left pixel.
FONT = {
    '0': (7, 5, 5, 5, 7), '1': (2, 6, 2, 2, 7), '2': (7, 1, 7, 4, 7), '3': (7, 1, 3, 1, 7),
    '4': (5, 5, 7, 1, 1), '5': (7, 4, 7, 1, 7), '6': (7, 4, 7, 5, 7), '7': (7, 1, 1, 2, 2),
    '8': (7, 5, 7, 5, 7), '9': (7, 5, 7, 1, 7), '-': (0, 0, 7, 0, 0), ' ': (0, 0, 0, 0, 0),
    'A': (2, 5, 7, 5, 5), 'B': (6, 5, 6, 5, 6), 'C': (3, 4, 4, 4, 3), 'D': (6, 5, 5, 5, 6),
    'E': (7, 4, 6, 4, 7), 'F': (7, 4, 6, 4, 4), 'G': (3, 4, 5, 5, 3), 'H': (5, 5, 7, 5, 5),
    'I': (7, 2, 2, 2, 7), 'J': (1, 1, 1, 5, 2), 'K': (5, 5, 6, 5, 5), 'L': (4, 4, 4, 4, 7),
    'M': (5, 7, 7, 5, 5), 'N': (6, 5, 5, 5, 5), 'O': (2, 5, 5, 5, 2), 'P': (6, 5, 6, 4, 4),
    'Q': (2, 5, 5, 6, 3), 'R': (6, 5, 6, 5, 5), 'S': (3, 4, 2, 1, 6), 'T': (7, 2, 2, 2, 2),
    'U': (5, 5, 5, 5, 7), 'V': (5, 5, 5, 5, 2), 'W': (5, 5, 7, 7, 5), 'X': (5, 5, 2, 5, 5),
    'Y': (5, 5, 2, 2, 2), 'Z': (7, 1, 2, 4, 7), '.': (0, 0, 0, 0, 2), ':': (0, 2, 0, 2, 0),
    '!': (2, 2, 2, 0, 2), '?': (6, 1, 2, 0, 2), '+': (0, 2, 7, 2, 0), '/': (1, 1, 2, 4, 4),
    '=': (0, 7, 0, 7, 0), '(': (1, 2, 2, 2, 1), ')': (4, 2, 2, 2, 4), ',': (0, 0, 0, 2, 4),
    "'": (2, 2, 0, 0, 0), '*': (5, 2, 7, 2, 5), '%': (5, 1, 2, 4, 5), '#': (5, 7, 5, 7, 5),
}
GLYPH_ORDER = list('0123456789-') + sorted(ch for ch in FONT if ch not in '0123456789-')
GLYPH = {ch: i for i, ch in enumerate(GLYPH_ORDER)}
GLYPH_MINUS = GLYPH['-']


def glyph_code(ch):
    ch = ch.upper()
    return GLYPH.get(ch, GLYPH['?'])


def cell_rows(code):
    """6 rows of 4-pixel cells: (keep mask bits, data bits) with bit 3 = left pixel."""
    rows = FONT[GLYPH_ORDER[code]]
    return [((r << 1) & 0xE) for r in rows] + [0]


def render_cells(codes, x):
    """Rows of (keep, data) bytes for 4x6 cells starting at pixel x. Returns col0, w, rows."""
    n = len(codes)
    left, right = x, x + 4 * n - 1
    col0, col1 = left >> 3, right >> 3
    w = col1 - col0 + 1
    rows = []
    for r in range(6):
        keep = [0xFF] * w
        data = [0] * w
        for i, code in enumerate(codes):
            bits = cell_rows(code)[r]
            for px in range(4):
                gx = x + 4 * i + px - col0 * 8
                byte, bit = gx >> 3, 7 - (gx & 7)
                keep[byte] &= ~(1 << bit) & 0xFF
                if bits & (8 >> px):
                    data[byte] |= 1 << bit
        rows.append((keep, data))
    return col0, w, rows


def text_codes(text, x):
    codes = []
    for ch in text:
        if x + 4 * len(codes) > VIEW_W - 1:
            break
        codes.append(glyph_code(ch if ch.upper() in GLYPH else '?'))
    return codes


# ------------------------------------------------------------------ assets
def _dither(shade, x, y):
    """PocketStation-style 2x2 ordered dither: shade 0 (light) .. 3 (dark)."""
    return 1 if (0, 2, 3, 4)[shade & 3] > ((0, 2), (3, 1))[y & 1][x & 1] else 0


def _shade(color):
    r, g, b = color
    light = (r * 299 + g * 587 + b * 114) // 1000
    return max(0, min(3, (255 - light + 42) // 85))


def _sprite_bits(path):
    from make_native_8bit_assets import read_pixels
    image = read_pixels(path)
    if len(image) != 16 or any(len(row) != 16 for row in image):
        raise VmuError(f'vmu: sprites must be 16x16 pixels: {path}')
    rows = []
    for y, row in enumerate(image):
        data = mask = 0
        for x, c in enumerate(row):
            if c is None:
                continue
            mask |= 1 << (15 - x)
            if _dither(_shade(c), x, y):
                data |= 1 << (15 - x)
        rows.append((data, mask))
    return rows


def sprite_block(rows):
    """16 variants (flip, shift) x 16 rows x (keep[3], data[3])."""
    out = bytearray()
    for flip in (0, 1):
        for shift in range(8):
            for data, mask in rows:
                if flip:
                    data = int(f'{data:016b}'[::-1], 2)
                    mask = int(f'{mask:016b}'[::-1], 2)
                d = (data << 8) >> shift
                m = (mask << 8) >> shift
                keep = ~m & 0xFFFFFF
                out += bytes(((keep >> 16) & 0xFF, (keep >> 8) & 0xFF, keep & 0xFF,
                              (d >> 16) & 0xFF, (d >> 8) & 0xFF, d & 0xFF))
    return bytes(out)


def glyph_block(code):
    """8 shifts x 6 rows x (keep[2], data[2]) for one character cell."""
    out = bytearray()
    for shift in range(8):
        for keep4, data4 in [(0xF, d) for d in cell_rows(code)]:
            keep = ~((keep4 << 12) >> shift) & 0xFFFF
            data = (data4 << 12) >> shift
            out += bytes(((keep >> 8) & 0xFF, keep & 0xFF, (data >> 8) & 0xFF, data & 0xFF))
    return bytes(out)


def build_level_data(map_paths, tile_png):
    """Visible tile rows (CAM_Y..CAM_Y+31) of every map -> (tiles, maps, solids)."""
    from make_native_8bit_assets import read_pixels, tiled_layer
    image = read_pixels(tile_png)
    columns = len(image[0]) // 16
    tiles = [bytes(8)]                  # tile 0 = empty sky
    lookup = {bytes(8): 0}
    maps, solids = [], []
    for path in map_paths:
        cells, solid_ids = tiled_layer(path)
        rows = []
        for band in range(4):
            ty = CAM_Y // 8 + band             # 8-pixel tile row of the world
            row = []
            for tx in range(80):
                cell = cells[(ty >> 1) * 40 + (tx >> 1)]
                data = bytearray(8)
                if cell:
                    sx = ((cell - 1) % columns) * 16 + (tx & 1) * 8
                    sy = ((cell - 1) // columns) * 16 + (ty & 1) * 8
                    for y in range(8):
                        value = 0
                        for x in range(8):
                            c = image[sy + y][sx + x] if sy + y < len(image) else None
                            if c is not None and _dither(_shade(c), x, y):
                                value |= 0x80 >> x
                        data[y] = value
                key = bytes(data)
                if key not in lookup:
                    lookup[key] = len(tiles)
                    tiles.append(key)
                row.append(lookup[key])
            rows.append(row)
        maps.append(rows)
        bits = bytearray(75)
        for row in range(15):
            for col in range(40):
                cell = cells[row * 40 + col]
                if cell and (cell - 1) in solid_ids:
                    bits[row * 5 + (col >> 3)] |= 0x80 >> (col & 7)
        solids.append(bytes(bits))
    if len(tiles) > 128:
        raise VmuError(f'vmu: the visible map rows need {len(tiles)} unique 8x8 tiles (limit 128)')
    return tiles, maps, solids


def tile_planes(tiles):
    """For shift s and row r: (L, R) byte pairs per tile, L = row << s, R = row >> (8 - s)."""
    out = bytearray()
    for s in range(8):
        for r in range(8):
            for t in tiles:
                v = t[r]
                out.append((v << s) & 0xFF)
                out.append((v >> (8 - s)) & 0xFF if s else 0)
    return bytes(out)


def tone_table(path, tick_hz=TICK_HZ):
    """m8t (frequency, 60 Hz frames) -> (T1 reload, ticks) pairs, end marker (0, 0)."""
    out = bytearray()
    for line in Path(path).read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        freq, frames = map(int, line.split())
        ticks = max(1, round(frames * tick_hz / 60))
        if freq <= 0:
            reload = 0
        else:
            period = CYCLES_PER_SECOND / freq
            while period > 255:                 # below ~392 Hz: one octave up
                period /= 2
            reload = 256 - max(2, round(period))
        while ticks > 255:
            out += bytes((reload, 255))
            ticks -= 255
        out += bytes((reload, ticks))
    if not out:
        raise VmuError(f'vmu: empty tone file {path}')
    return bytes(out) + b'\x00\x00'


def fade_table():
    bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    out = bytearray()
    for level in range(9):
        for y in range(4):
            bits = 0
            for x in range(8):
                if bayer[y][x & 3] < level * 2:
                    bits |= 0x80 >> x
            out.append(bits)
    return bytes(out)


def key_table():
    """~P3 & $3F (Up Down Left Right A B) -> Macondo key bits."""
    out = bytearray()
    for v in range(64):
        k = 0
        if v & 1: k |= 4        # up
        if v & 2: k |= 8        # down
        if v & 4: k |= 1        # left
        if v & 8: k |= 2        # right
        if v & 16: k |= 16 | 64  # A: fire + enter
        if v & 32: k |= 32 | 64  # B: B + enter
        out.append(k)
    return bytes(out)


def icon_data():
    """16-colour 32x32 VMS icon (an "M" on a frame) and its palette."""
    glyph = ('10001', '11011', '10101', '10001', '10001')
    pixels = bytearray(512)
    for y in range(32):
        for x in range(32):
            gx, gy = (x - 4) // 5, (y - 4) // 5
            on = 0 <= gx < 5 and 0 <= gy < 5 and glyph[gy][gx] == '1'
            border = x in (0, 31) or y in (0, 31)
            color = 1 if on else (2 if border else 3)
            if x & 1:
                pixels[y * 16 + x // 2] |= color
            else:
                pixels[y * 16 + x // 2] |= color << 4
    palette = [0x0000, 0xFFFF, 0xF00F, 0xF8AF] + [0] * 12        # ARGB4444
    return bytes(pixels), b''.join(c.to_bytes(2, 'little') for c in palette)


def vms_header(title='MACONDO', long_title='Macondo Game Engine (VMU)'):
    pixels, palette = icon_data()
    head = bytearray(0x80)
    head[0:16] = title.encode('ascii')[:16].ljust(16, b' ')
    head[16:48] = long_title.encode('ascii')[:32].ljust(32, b' ')
    head[48:64] = b'MACONDO'.ljust(16, b'\0')
    head[0x40:0x42] = (1).to_bytes(2, 'little')        # icons
    head[0x42:0x44] = (10).to_bytes(2, 'little')       # animation speed
    head[0x60:0x80] = palette
    return bytes(head) + pixels


def validate_vms(data, error=VmuError):
    """Check size, vectors and the game header of a VMS mini-game file."""
    if len(data) % BLOCK or not CODE_OFFSET < len(data) <= FILE_LIMIT:
        raise error(f'VMU game must be 1..128 whole 512-byte blocks above $480, got {len(data):,} bytes')
    if data[0] != 0x21:
        raise error('VMU game: reset vector at $000 must be a JMPF')
    entry = (data[1] << 8) | data[2]
    if not CODE_OFFSET <= entry < len(data):
        raise error(f'VMU game: entry point ${entry:04X} is outside the code area')
    if data[0x130:0x134] != bytes((0x61, 0x08, 0xDF, 0x08)):          # push ie / clr1 ie,7
        raise error('VMU game: missing the base-timer interrupt handler at $130')
    head = data[HEADER_OFFSET:HEADER_OFFSET + 0x80]
    if not all(32 <= b < 127 for b in head[:48]):
        raise error('VMU game: header descriptions must be printable ASCII')
    if int.from_bytes(head[0x40:0x42], 'little') not in (1, 2, 3):
        raise error('VMU game: header must declare 1..3 icons')
    return len(data) // BLOCK


# ------------------------------------------------------------- compiler
PRODUCERS = {'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE',
             'KEY_DOWN', 'KEY_PRESSED', 'COLLISION', 'RESOURCE_READY'}
IGNORED = {'NOP', 'SET_FONT', 'SET_TEXT_COLOR', 'SAVE_VAR', 'RESTORE_VAR', 'SET_FADE_COLOR'}


def reads_writes(name, a, b, c):
    """(read registers, written registers) of one P-code instruction."""
    if name == 'LOADI': return (), (a,)
    if name == 'MOV': return (b,), (a,)
    if name in ('ADD', 'SUB', 'MUL', 'DIV', 'MOD', 'BIT_AND', 'BIT_OR', 'BIT_XOR', 'SHL', 'SHR',
                'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE'):
        return (b, c), (a,)
    if name in ('ADDI', 'SUBI'): return (b,), (a,)
    if name in ('GET_PROP', 'KEY_DOWN', 'KEY_PRESSED', 'COLLISION', 'LOAD_VAR', 'RESOURCE_READY'):
        return (), (a,)
    if name in ('SET_PROP', 'STORE_VAR'): return (b,), ()
    if name == 'JMP_FALSE': return (a,), ()
    if name in ('SPAWN', 'DRAW_TEXT', 'DRAW_VAR', 'SET_POSITION', 'RANDOM_PROP', 'DRAW_STRING'):
        return (b, c), ()
    if name in ('SET_FADE_COLOR', 'DRAW_SPRITE', 'DRAW_SPRITE_WORLD'): return (a, b, c), ()
    if name == 'RANDOM_SEED': return (a,), ()
    if name == 'MATH':
        arity = 1 if b in (0, 1, 6, 7, 8) else 2 if b in (2, 3, 4) else 3
        return tuple(c + i for i in range(arity)), (a,)
    return (), ()


SIN = (0, 17, 35, 52, 70, 87, 105, 122, 139, 156, 174, 191, 208, 225, 242, 259,
       276, 292, 309, 326, 342, 358, 375, 391, 407, 423, 438, 454, 469, 485, 500,
       515, 530, 545, 559, 574, 588, 602, 616, 629, 643, 656, 669, 682, 695, 707,
       719, 731, 743, 755, 766, 777, 788, 799, 809, 819, 829, 839, 848, 857, 866,
       875, 883, 891, 899, 906, 914, 921, 927, 934, 940, 946, 951, 956, 961, 966,
       970, 974, 978, 982, 985, 988, 990, 993, 995, 996, 998, 999, 999, 1000, 1000)


def fold(name, x, y):
    if name == 'ADD': v = x + y
    elif name == 'SUB': v = x - y
    elif name == 'MUL': v = x * y
    elif name in ('DIV', 'MOD'):
        if y == 0:
            return 0
        q = abs(x) // abs(y)
        q = -q if (x < 0) != (y < 0) else q
        v = q if name == 'DIV' else x - q * y
    elif name == 'BIT_AND': v = (x & 0xFFFF) & (y & 0xFFFF)
    elif name == 'BIT_OR': v = (x & 0xFFFF) | (y & 0xFFFF)
    elif name == 'BIT_XOR': v = (x & 0xFFFF) ^ (y & 0xFFFF)
    elif name == 'SHL': v = 0 if (y & 0xFFFF) >= 16 else (x & 0xFFFF) << (y & 0xFFFF)
    elif name == 'SHR': v = 0 if (y & 0xFFFF) >= 16 else (x & 0xFFFF) >> (y & 0xFFFF)
    elif name == 'CMP_LT': v = int(x < y)
    elif name == 'CMP_GT': v = int(x > y)
    elif name == 'CMP_EQ': v = int(x == y)
    elif name == 'CMP_NE': v = int(x != y)
    elif name == 'CMP_LE': v = int(x <= y)
    elif name == 'CMP_GE': v = int(x >= y)
    else: raise unsupported(name)
    return _s16(v)


def fold_math(fn, args):
    if fn in (0, 1):
        d = (args[0] + (90 if fn == 1 else 0)) % 360
        if d <= 90: return SIN[d]
        if d <= 180: return SIN[180 - d]
        if d <= 270: return -SIN[d - 180]
        return -SIN[360 - d]
    if fn == 3: return min(args[0], args[1])
    if fn == 4: return max(args[0], args[1])
    if fn == 5: return min(max(args[0], args[1]), args[2])
    if fn == 6: return math.floor(args[0] / 100) * 100
    if fn == 7: return math.ceil(args[0] / 100) * 100
    if fn == 8: return abs(args[0])
    if fn == 9: return args[0] + (args[1] - args[0]) * args[2] // 100
    raise unsupported(f'math function {fn} with variable arguments')


class Compiler:
    def __init__(self, program):
        self.p = program
        self.tr = Translator(program, {'text', 'tilemap', 'audio', 'fade'}, NENT)
        self.events = self.tr.split_events()
        self.functions = self.tr.functions
        self.invalidating = self.tr.invalidating_functions
        self.out = []
        self.used_regs = set()
        self.stamps = []           # (label, sy, col0, w, rows)
        self.stamp_lookup = {}
        self.dynamic_text = False
        self.uses_int = False
        self.label_id = 0
        self.managed = sorted(self.tr.managed())
        self.res_bit = {index: n for n, index in enumerate(self.managed)}
        for index in self.managed:
            if self.p.assets[index][1] == ASSET_SPRITE:
                raise unsupported('load_resource/unload_resource of sprite assets')
        self.maps = [i for i, (_, kind, _) in enumerate(self.p.assets) if kind == ASSET_TILED]
        self.map_ids = [self.p.assets[i][0] for i in self.maps]
        self.sounds = {}            # asset id -> label
        self.musics = {}
        for ident, kind, path in self.p.assets:
            if kind == ASSET_SOUND:
                self.sounds.setdefault(ident, f'snd_{ident}')
            elif kind == ASSET_MUSIC:
                self.musics.setdefault(ident, f'mus_{ident}')
        for ident, scope, kind, name, _ in self.p.variables:
            if scope != 1:
                raise unsupported(f'local variable {name}')
            if kind not in (VAR_INT, VAR_LONG, VAR_FLOAT, VAR_DOUBLE, VAR_STRING):
                raise unsupported(f'variable type of {name} (arrays)')

    # ----------------------------------------------------------- helpers
    def emit(self, text):
        self.out.append('        ' + text if not text.endswith(':') else text)

    def label(self):
        self.label_id += 1
        return f'_v{self.label_id}'

    def home(self, r):
        self.used_regs.add(r)
        return f'r{r}l', f'r{r}h'

    def res_ready(self, ident, kind):
        index = self.tr.res_index(ident, kind)
        if index is None or index not in self.res_bit:
            return None
        n = self.res_bit[index]
        return f'res{n >> 3}', n & 7

    # liveness over the event CFG
    def liveness(self, begin, end, decoded):
        succ = {}
        for ip, name, a, b, c, imm in decoded:
            if name == 'JMP': succ[ip] = [imm]
            elif name == 'JMP_FALSE': succ[ip] = [imm] + ([ip + 1] if ip + 1 < end else [])
            elif name in ('RET', 'DESTROY'): succ[ip] = []
            else: succ[ip] = [ip + 1] if ip + 1 < end else []
        live_in = {ip: set() for ip, *_ in decoded}
        rw = {ip: reads_writes(name, a, b, c) for ip, name, a, b, c, imm in decoded}
        changed = True
        while changed:
            changed = False
            for ip, *_ in reversed(decoded):
                out = set()
                for s in succ[ip]:
                    out |= live_in.get(s, set())
                reads, writes = rw[ip]
                new = (out - set(writes)) | set(reads)
                if new != live_in[ip]:
                    live_in[ip] = new
                    changed = True
        live_out = {}
        for ip, *_ in decoded:
            out = set()
            for s in succ[ip]:
                out |= live_in.get(s, set())
            live_out[ip] = out
        return live_in, live_out

    # ----------------------------------------------------- value access
    def lo(self, r):
        v = self.env.get(r)
        if v is None:
            return self.home(r)[0]
        if v[0] == 'c':
            return f'#{v[1] & 0xFF}'
        return v[1]

    def hi(self, r):
        v = self.env.get(r)
        if v is None:
            return self.home(r)[1]
        if v[0] == 'c':
            return f'#{(v[1] >> 8) & 0xFF}'
        return f'{v[1]}+1'

    def load(self, operand):
        if operand.startswith('#'):
            self.emit(f'mov     {operand},acc')
        else:
            self.emit(f'ld      {operand}')

    def const(self, r):
        v = self.env.get(r)
        return v[1] if v and v[0] == 'c' else None

    def store_home(self, r):
        """Materialise register r into its RAM home."""
        v = self.env.get(r)
        if v is None or r in self.stored:
            self.stored.add(r)
            return
        hl, hh = self.home(r)
        if v[0] == 'c':
            self.emit(f'mov     #{v[1] & 0xFF},{hl}')
            self.emit(f'mov     #{(v[1] >> 8) & 0xFF},{hh}')
        else:
            self.emit(f'ld      {v[1]}')
            self.emit(f'st      {hl}')
            self.emit(f'ld      {v[1]}+1')
            self.emit(f'st      {hh}')
            self.env.pop(r)
        self.stored.add(r)

    def flush(self, regs):
        for r in sorted(regs):
            if r in self.env:
                self.store_home(r)

    def kill_alias(self, sym, live):
        for r, v in list(self.env.items()):
            if v[0] == 'm' and v[1] == sym:
                if r in live:
                    self.store_home(r)
                else:
                    self.env.pop(r)

    def write_reg(self, r):
        """r receives a value computed into its home."""
        self.env.pop(r, None)
        self.stored.add(r)
        return self.home(r)

    def to_pair(self, r, lo, hi):
        """Copy register r into the 16-bit memory pair (lo, hi)."""
        self.load(self.lo(r))
        self.emit(f'st      {lo}')
        self.load(self.hi(r))
        self.emit(f'st      {hi}')

    # --------------------------------------------------------- compares
    def signed_less(self, x_lo, x_hi, y_lo, y_hi):
        """CY = (x < y) signed. Operands: '#k' or addresses."""
        if y_hi.startswith('#'):
            yh = f'#{(int(y_hi[1:]) ^ 0x80) & 0xFF}'
        else:
            self.emit(f'ld      {y_hi}')
            self.emit('xor     #$80')
            self.emit('st      t7')
            yh = 't7'
        self.load(x_lo)
        self.emit(f'sub     {y_lo}')
        self.load(x_hi)
        self.emit('xor     #$80')
        self.emit(f'subc    {yh}')

    def branch_false(self, name, a, b, c, target):
        """Branch to target when the condition of a producer is false."""
        if name in ('CMP_EQ', 'CMP_NE'):
            skip = self.label()
            if name == 'CMP_EQ':
                self.load(self.lo(b))
                self.emit(f'bne     {self.lo(c)},{target}')
                self.load(self.hi(b))
                self.emit(f'bne     {self.hi(c)},{target}')
            else:
                self.load(self.lo(b))
                self.emit(f'bne     {self.lo(c)},{skip}')
                self.load(self.hi(b))
                self.emit(f'be      {self.hi(c)},{target}')
                self.emit(f'{skip}:')
            return
        if name in ('CMP_LT', 'CMP_GE'):
            self.signed_less(self.lo(b), self.hi(b), self.lo(c), self.hi(c))
        else:   # GT, LE: c < b
            self.signed_less(self.lo(c), self.hi(c), self.lo(b), self.hi(b))
        if name in ('CMP_LT', 'CMP_GT'):
            self.emit(f'bn      psw,7,{target}')
        else:
            self.emit(f'bp      psw,7,{target}')

    def producer_false(self, name, a, b, c, imm, target):
        """Emit a branch to target when the producer's result would be 0."""
        if name.startswith('CMP_'):
            cb, cc = self.const(b), self.const(c)
            if cb is not None and cc is not None:
                if not fold(name, cb, cc):
                    self.emit(f'br      {target}')
                return
            self.branch_false(name, a, b, c, target)
        elif name in ('KEY_DOWN', 'KEY_PRESSED'):
            if b >= 8:
                self.emit(f'br      {target}')
                return
            self.emit(f'bn      {"keys" if name == "KEY_DOWN" else "pressed"},{b},{target}')
        elif name == 'COLLISION':
            self.emit(f'mov     #{b},acc')
            self.emit('callf   collide')
            self.emit(f'bz      {target}')
        elif name == 'RESOURCE_READY':
            ready = self.res_ready(c, b)
            if ready is not None:
                self.emit(f'bn      {ready[0]},{ready[1]},{target}')

    def materialize_producer(self, ip, name, a, b, c, imm):
        if name.startswith('CMP_'):
            cb, cc = self.const(b), self.const(c)
            if cb is not None and cc is not None:
                self.env[a] = ('c', fold(name, cb, cc))
                self.stored.discard(a)
                return
        if name == 'RESOURCE_READY' and self.res_ready(c, b) is None:
            self.env[a] = ('c', 1)
            self.stored.discard(a)
            return
        if name in ('KEY_DOWN', 'KEY_PRESSED') and b >= 8:
            self.env[a] = ('c', 0)
            self.stored.discard(a)
            return
        false = self.label()
        done = self.label()
        self.producer_false(name, a, b, c, imm, false)
        hl, hh = self.write_reg(a)
        self.emit(f'mov     #1,{hl}')
        self.emit(f'br      {done}')
        self.emit(f'{false}:')
        self.emit(f'mov     #0,{hl}')
        self.emit(f'{done}:')
        self.emit(f'mov     #0,{hh}')

    # ---------------------------------------------------------- calls
    def around_call(self, live_after, inner):
        """Run inner() (which calls code that may run events) preserving live registers."""
        saved = []
        for r in sorted(live_after):
            v = self.env.get(r)
            if v and v[0] == 'c':
                self.stored.discard(r)
                continue
            if v and v[0] == 'm':
                self.store_home(r)
            hl, hh = self.home(r)
            saved.append((hl, hh))
        for hl, hh in saved:
            self.emit(f'push    {hl}')
            self.emit(f'push    {hh}')
        inner()
        for hl, hh in reversed(saved):
            self.emit(f'pop     {hh}')
            self.emit(f'pop     {hl}')
        # memory aliases may have changed (variables, self fields)
        for r, v in list(self.env.items()):
            if v[0] == 'm':
                self.env.pop(r)

    def self_guard(self):
        ok = self.label()
        self.emit('callf   self_alive')
        self.emit(f'bnz     {ok}')
        self.emit('ret')
        self.emit(f'{ok}:')

    # ------------------------------------------------------------ events
    def compile(self):
        for event, begin, end in self.events:
            self.compile_event(event, begin, end)
        return self.out

    def compile_event(self, event, begin, end):
        p = self.p
        decoded = []
        targets = set()
        for ip in range(begin, end):
            w = p.words[ip]
            op, a, b, c = w >> 24, (w >> 16) & 255, (w >> 8) & 255, w & 255
            name = OP_NAMES.get(op, f'opcode {op}')
            decoded.append((ip, name, a, b, c, w & 0xFFFF))
            if name in ('JMP', 'JMP_FALSE'):
                if not begin <= (w & 0xFFFF) < end:
                    raise VmuError(f'vmu: cross-event jump at instruction {ip}')
                targets.add(w & 0xFFFF)
        if not decoded or decoded[-1][1] != 'RET':
            raise VmuError(f'vmu: event {event} must end in RET')
        self.ctx = 'world' if event == 'world' else ('function' if event.startswith('function_') else 'entity')
        live_in, live_out = self.liveness(begin, end, decoded)
        self.env, self.stored = {}, set()
        name_label = 'ev_world_entry' if event == 'world' else f'ev_{event}'
        self.out.append(f'; ---- {event} ({begin}..{end - 1})')
        self.out.append(f'{name_label}:')
        dead = False
        skip_next = False
        for index, (ip, name, a, b, c, imm) in enumerate(decoded):
            if ip in targets:
                if not dead:
                    self.flush(live_in[ip] & set(self.env))
                self.out.append(f'L{ip}:')
                self.env, self.stored = {}, set()
                dead = False
            if dead:
                continue
            if skip_next:
                skip_next = False
                continue
            nxt = decoded[index + 1] if index + 1 < len(decoded) else None
            if (name in PRODUCERS and nxt and nxt[1] == 'JMP_FALSE' and nxt[2] == a
                    and nxt[0] not in targets and a not in live_out[nxt[0]]):
                target = nxt[5]
                self.flush(live_in[target] & set(self.env))
                self.producer_false(name, a, b, c, imm, f'L{target}')
                skip_next = True
                continue
            dead = self.instruction(ip, name, a, b, c, imm, live_in, live_out)

    def need_self(self, name, ip):
        if self.ctx == 'world':
            raise VmuError(f'vmu: {name} requires an entity at instruction {ip}')

    def instruction(self, ip, name, a, b, c, imm, live_in, live_out):
        """Emit one instruction; returns True when control never falls through."""
        simm = _s16(imm)
        live = live_out[ip]
        if name in IGNORED:
            return False
        if name == 'LOADI':
            self.env[a] = ('c', simm)
            self.stored.discard(a)
            return False
        if name == 'MOV':
            if a == b:
                return False
            v = self.env.get(b)
            if v is not None:
                self.env[a] = v
                self.stored.discard(a)
            else:
                bl, bh = self.home(b)
                hl, hh = self.write_reg(a)
                self.emit(f'ld      {bl}')
                self.emit(f'st      {hl}')
                self.emit(f'ld      {bh}')
                self.emit(f'st      {hh}')
            return False
        if name in ('ADD', 'SUB', 'BIT_AND', 'BIT_OR', 'BIT_XOR', 'ADDI', 'SUBI', 'MUL',
                    'DIV', 'MOD', 'SHL', 'SHR'):
            return self.arith(ip, name, a, b, c, live)
        if name in PRODUCERS:
            self.materialize_producer(ip, name, a, b, c, imm)
            return False
        if name == 'JMP':
            self.flush(live_in[imm] & set(self.env))
            self.emit(f'br      L{imm}')
            return True
        if name == 'JMP_FALSE':
            k = self.const(a)
            self.flush(live_in[imm] & set(self.env))
            if k is not None:
                if k == 0:
                    self.emit(f'br      L{imm}')
                    return True
                return False
            self.load(self.lo(a))
            self.emit(f'or      {self.hi(a)}')
            self.emit(f'bz      L{imm}')
            return False
        if name == 'RET':
            self.emit('ret')
            return True
        if name == 'GET_PROP':
            self.need_self(name, ip)
            if b in SELF_FIELDS:
                self.env[a] = ('m', SELF_FIELDS[b])
                self.stored.discard(a)
                return False
            if b in (2, 3):
                hl, hh = self.write_reg(a)
                self.emit('ld      self_g')
                if b == 2:
                    self.emit('and     #$7f')
                else:
                    self.emit('rol')
                    self.emit('and     #1')
                self.emit(f'st      {hl}')
                self.emit(f'mov     #0,{hh}')
                return False
            raise VmuError(f'vmu: invalid property at instruction {ip}')
        if name in ('SET_PROP', 'SET_POSITION'):
            self.need_self(name, ip)
            if name == 'SET_POSITION':
                self.set_prop(0, b, live)
                self.set_prop(1, c, live)
            else:
                if a >= 6:
                    raise VmuError(f'vmu: invalid property at instruction {ip}')
                self.set_prop(a, b, live)
            return False
        if name in ('MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0'):
            self.need_self(name, ip)
            skip = self.label()
            self.kill_alias('self_x', live)
            if name == 'MOVE_BY_V0':
                self.emit('ld      self_x')
                self.emit('add     self_v0')
                self.emit('st      ta_lo')
                self.emit('ld      self_x+1')
                self.emit('addc    self_v0+1')
                self.emit('st      ta_hi')
            else:
                if b >= 7:
                    return False
                d = _s8(c)
                d = -d if name == 'MOVE_LEFT' else d
                self.emit(f'bn      keys,{b},{skip}')
                self.emit('ld      self_x')
                self.emit(f'add     #{d & 0xFF}')
                self.emit('st      ta_lo')
                self.emit('ld      self_x+1')
                self.emit(f'addc    #{(d >> 8) & 0xFF}')
                self.emit('st      ta_hi')
            self.emit('callf   clamp_x')
            self.emit('ld      ta_lo')
            self.emit('st      self_x')
            self.emit('ld      ta_hi')
            self.emit('st      self_x+1')
            self.emit(f'{skip}:')
            return False
        if name == 'LOAD_VAR':
            kind = self.var_kind(b, ip)
            self.env[a] = ('c', 0) if kind == VAR_STRING else ('m', f'v{b}')
            self.stored.discard(a)
            return False
        if name == 'STORE_VAR':
            if self.var_kind(a, ip) == VAR_STRING:
                return False
            self.kill_alias(f'v{a}', live)
            self.to_pair(b, f'v{a}', f'v{a}+1')
            return False
        if name == 'COPY_VAR':
            ka, kb = self.var_kind(a, ip), self.var_kind(b, ip)
            if ka != kb or ka == VAR_STRING:
                if ka == VAR_STRING:
                    raise unsupported('string variables')
                return False
            self.kill_alias(f'v{a}', live)
            for k in ('', '+1'):
                self.emit(f'ld      v{b}{k}')
                self.emit(f'st      v{a}{k}')
            return False
        if name == 'SPAWN':
            if a >= 16 or not self.p.blueprints[a][2]:
                raise VmuError(f'vmu: spawn of an undeclared entity at instruction {ip}')
            with_self = self.ctx != 'world'

            def inner():
                if with_self:
                    self.emit('callf   self_store_checked')
                    self.emit('push    self_slot')
                    self.emit('push    self_gen')
                self.to_pair(b, 'ta_lo', 'ta_hi')
                self.to_pair(c, 'tb_lo', 'tb_hi')
                self.emit(f'mov     #{a},acc')
                self.emit('callf   ent_spawn')
                if with_self:
                    self.emit('pop     self_gen')
                    self.emit('pop     self_slot')
            self.around_call(live, inner)
            if with_self:
                ok = self.label()
                self.emit('callf   self_reload')
                self.emit(f'bnz     {ok}')
                self.emit('ret')
                self.emit(f'{ok}:')
            return False
        if name == 'CALL':
            if imm not in self.functions:
                raise VmuError(f'vmu: invalid function call at instruction {ip}')
            self.around_call(live, lambda: self.emit(f'callf   ev_function_{imm}'))
            if self.ctx != 'world' and imm in self.invalidating:
                self.self_guard()
            return False
        if name == 'DESTROY':
            self.need_self(name, ip)
            self.emit('jmpf    self_destroy')
            return True
        if name == 'DESTROY_ENTITIES':
            self.emit(f'mov     #{a},acc')
            self.emit('callf   destroy_type')
            if self.ctx != 'world':
                self.self_guard()
            return False
        if name == 'DESTROY_ALL':
            self.emit('callf   destroy_all')
            if self.ctx != 'world':
                self.self_guard()
            return False
        if name == 'CLEAR_SCENE':
            self.emit('callf   clear_scene')
            return False
        if name == 'DRAW_TEXT':
            if a >= len(self.p.texts):
                raise VmuError(f'vmu: invalid text at instruction {ip}')
            x, y = self.const(b), self.const(c)
            if x is not None and y is not None:
                label = self.stamp(self.p.texts[a][1], x, y)
                if label:
                    self.emit(f'mov     #lo({label}),trl')
                    self.emit(f'mov     #hi({label}),trh')
                    self.emit('callf   tq_rom')
                return False
            self.dynamic_text = True
            self.to_pair(b, 'tb_lo', 'tb_hi')
            self.to_pair(c, 't0', 't1')
            self.emit(f'mov     #{a},acc')
            self.emit('callf   draw_str')
            return False
        if name == 'DRAW_VAR':
            if self.var_kind(a, ip) == VAR_STRING:
                raise unsupported('draw_var of a string variable')
            self.uses_int = True
            self.to_pair(b, 'tb_lo', 'tb_hi')
            self.to_pair(c, 't0', 't1')
            self.emit(f'ld      v{a}')
            self.emit('st      ta_lo')
            self.emit(f'ld      v{a}+1')
            self.emit('st      ta_hi')
            self.emit('callf   draw_int')
            return False
        if name in ('PLAY_SOUND', 'PLAY_MUSIC'):
            table = (self.sounds if name == 'PLAY_SOUND' else self.musics).get(a)
            if table is None:
                return False
            skip = self.label()
            ready = self.res_ready(a, ASSET_SOUND if name == 'PLAY_SOUND' else ASSET_MUSIC)
            if ready:
                self.emit(f'bn      {ready[0]},{ready[1]},{skip}')
            self.emit(f'mov     #lo({table}),trl')
            self.emit(f'mov     #hi({table}),trh')
            if name == 'PLAY_SOUND':
                self.emit('callf   play_sfx')
            else:
                self.emit(f'mov     #{a},acc')
                self.emit('callf   play_music')
            self.emit(f'{skip}:')
            return False
        if name == 'STOP_MUSIC':
            self.emit('callf   stop_music')
            return False
        if name == 'STOP_SOUND_EFFECTS':
            self.emit('callf   stop_sfx')
            return False
        if name == 'SET_TILEMAP':
            if a not in self.map_ids:
                raise VmuError(f'vmu: undeclared tilemap at instruction {ip}')
            skip = self.label()
            ready = self.res_ready(a, ASSET_TILED)
            if ready:
                self.emit(f'bn      {ready[0]},{ready[1]},{skip}')
            self.emit(f'mov     #{self.map_ids.index(a)},level')
            self.emit('mov     #1,tm_on')
            self.emit('callf   update_tiled')
            self.emit(f'{skip}:')
            return False
        if name == 'CLEAR_TILEMAP':
            self.emit('mov     #0,tm_on')
            self.emit('mov     #0,level')
            self.emit('callf   update_tiled')
            return False
        if name in ('LOAD_RESOURCE', 'UNLOAD_RESOURCE'):
            index = self.tr.res_index(a, b)
            if index is None or index not in self.res_bit:
                return False
            n = self.res_bit[index]
            if name == 'LOAD_RESOURCE':
                self.emit(f'set1    res{n >> 3},{n & 7}')
            else:
                self.emit(f'clr1    res{n >> 3},{n & 7}')
                if b == ASSET_MUSIC:
                    skip = self.label()
                    self.emit('ld      mus_id')
                    self.emit(f'bne     #{a},{skip}')
                    self.emit('callf   stop_music')
                    self.emit(f'{skip}:')
            if b == ASSET_TILED:
                self.emit('callf   update_tiled')
            return False
        if name in ('FADE_IN', 'FADE_OUT'):
            delay = min(255, (imm + 7) >> 3)
            target = 8 if name == 'FADE_IN' else 0
            self.emit(f'mov     #{target},fade_tgt')
            if imm == 0:
                self.emit(f'mov     #{target},fade_lvl')
                self.emit('mov     #0,fade_cnt')
                return False
            if name == 'FADE_IN':
                self.emit('mov     #0,fade_lvl')
            self.emit(f'mov     #{max(1, delay)},fade_dly')
            self.emit('mov     #1,fade_cnt')
            return False
        if name == 'MATH':
            functions = {0: 1, 1: 1, 2: 2, 3: 2, 4: 2, 5: 3, 6: 1, 7: 1, 8: 1, 9: 3}
            if b not in functions:
                raise VmuError(f'vmu: invalid math function at instruction {ip}')
            args = [self.const(c + i) for i in range(functions[b])]
            if any(v is None for v in args) or b == 2:
                raise unsupported(f'math function {b} with variable arguments (instruction {ip})')
            self.env[a] = ('c', _s16(fold_math(b, args)))
            self.stored.discard(a)
            return False
        if name in ('DRAW_BACKGROUND', 'DRAW_BACKGROUND_LAYER'):
            raise unsupported('draw_background (no bitmap background layer on the 48x32 LCD)')
        if name == 'CLEAR_BACKGROUND':
            return False
        if name == 'RANDOM_PROP':
            self.need_self(name, ip)
            if a >= 6:
                raise VmuError(f'vmu: invalid property at instruction {ip}')
            self.to_pair(b, 'ta_lo', 'ta_hi')
            self.to_pair(c, 'tb_lo', 'tb_hi')
            self.emit('callf   random_range')
            self.store_random_prop(a, live)
            return False
        if name == 'RANDOM_SEED':
            self.to_pair(a, 'ta_lo', 'ta_hi')
            self.emit('callf   random_seed')
            return False
        raise unsupported(f'{name} (instruction {ip})')

    def var_kind(self, index, ip):
        if index >= len(self.p.variables):
            raise VmuError(f'vmu: invalid variable at instruction {ip}')
        return self.p.variables[index][2]

    def set_prop(self, prop, r, live):
        k = self.const(r)
        if prop in (0, 1):
            sym = SELF_FIELDS[prop]
            self.kill_alias(sym, live)
            if k is not None and 0 <= k <= (320 if prop == 0 else 240):
                self.emit(f'mov     #{k & 0xFF},{sym}')
                self.emit(f'mov     #{(k >> 8) & 0xFF},{sym}+1')
                return
            self.to_pair(r, 'ta_lo', 'ta_hi')
            self.emit('callf   clamp_x' if prop == 0 else 'callf   clamp_y')
            self.emit('ld      ta_lo')
            self.emit(f'st      {sym}')
            self.emit('ld      ta_hi')
            self.emit(f'st      {sym}+1')
            return
        if prop in (4, 5):
            sym = SELF_FIELDS[prop]
            self.kill_alias(sym, live)
            if k is not None:
                self.emit(f'mov     #{k & 0xFF},{sym}')
                self.emit(f'mov     #{(k >> 8) & 0xFF},{sym}+1')
            else:
                self.to_pair(r, sym, f'{sym}+1')
            return
        if prop == 2:
            if k is not None:
                if not 0 <= k <= 127:
                    raise unsupported(f'graph value {k} (VMU graphs are 0..127)')
                self.emit('ld      self_g')
                self.emit('and     #$80')
                if k:
                    self.emit(f'or      #{k}')
                self.emit('st      self_g')
            else:
                self.load(self.lo(r))
                self.emit('and     #$7f')
                self.emit('st      t7')
                self.emit('ld      self_g')
                self.emit('and     #$80')
                self.emit('or      t7')
                self.emit('st      self_g')
            return
        if prop == 3:
            if k is not None:
                self.emit(f'{"set1" if k & 1 else "clr1"}    self_g,7')
            else:
                skip = self.label()
                self.emit('clr1    self_g,7')
                self.load(self.lo(r))
                self.emit('and     #1')
                self.emit(f'bz      {skip}')
                self.emit('set1    self_g,7')
                self.emit(f'{skip}:')

    def store_random_prop(self, prop, live):
        """Store the random result in ta to property ``prop``."""
        if prop in (0, 1, 4, 5):
            sym = SELF_FIELDS[prop]
            self.kill_alias(sym, live)
            self.emit('ld      ta_lo')
            self.emit(f'st      {sym}')
            self.emit('ld      ta_hi')
            self.emit(f'st      {sym}+1')
            return
        if prop == 2:
            self.emit('ld      ta_lo')
            self.emit('and     #$7f')
            self.emit('st      t7')
            self.emit('ld      self_g')
            self.emit('and     #$80')
            self.emit('or      t7')
            self.emit('st      self_g')
            return
        skip = self.label()
        self.emit('clr1    self_g,7')
        self.emit('ld      ta_lo')
        self.emit('and     #1')
        self.emit(f'bz      {skip}')
        self.emit('set1    self_g,7')
        self.emit(f'{skip}:')

    def arith(self, ip, name, a, b, c, live):
        if name in ('ADDI', 'SUBI'):
            delta = _s8(c)
            if name == 'SUBI':
                delta = -delta
            kb = self.const(b)
            if kb is not None:
                self.env[a] = ('c', _s16(kb + delta))
                self.stored.discard(a)
                return False
            op = 'ADD'
            cl, ch = f'#{delta & 0xFF}', f'#{(delta >> 8) & 0xFF}'
            bl, bh = self.lo(b), self.hi(b)
        else:
            kb, kc = self.const(b), self.const(c)
            if kb is not None and kc is not None:
                self.env[a] = ('c', fold(name, kb, kc))
                self.stored.discard(a)
                return False
            op = name
            bl, bh, cl, ch = self.lo(b), self.hi(b), self.lo(c), self.hi(c)
        if op == 'MUL':
            self.to_pair(b, 'ta_lo', 'ta_hi')
            self.to_pair(c, 'tb_lo', 'tb_hi')
            self.emit('callf   mul16')
            hl, hh = self.write_reg(a)
            self.emit('ld      ta_lo')
            self.emit(f'st      {hl}')
            self.emit('ld      ta_hi')
            self.emit(f'st      {hh}')
            return False
        if op in ('DIV', 'MOD', 'SHL', 'SHR'):
            raise unsupported(f'{name} with a variable operand (instruction {ip})')
        first, second = {'ADD': ('add', 'addc'), 'SUB': ('sub', 'subc'), 'BIT_AND': ('and', 'and'),
                         'BIT_OR': ('or', 'or'), 'BIT_XOR': ('xor', 'xor')}[op]
        # the destination home may be an operand: compute into ta first
        self.load(bl)
        self.emit(f'{first:7s} {cl}')
        self.emit('st      ta_lo')
        self.load(bh)
        self.emit(f'{second:7s} {ch}')
        hl, hh = self.write_reg(a)
        self.emit(f'st      {hh}')
        self.emit('ld      ta_lo')
        self.emit(f'st      {hl}')
        return False

    def stamp(self, text, x, y):
        if x < 0 or x > VIEW_W - 1 or y < 0 or y > VIEW_H - 1:
            return None
        codes = text_codes(text, x)
        if not codes:
            return None
        key = (tuple(codes), x, y)
        if key in self.stamp_lookup:
            return self.stamp_lookup[key]
        label = f'stamp_{len(self.stamps)}'
        col0, w, rows = render_cells(codes, x)
        self.stamps.append((label, y, col0, w, rows))
        self.stamp_lookup[key] = label
        return label


# ---------------------------------------------------------------- linking
def db_lines(label, data, per=16):
    lines = [f'{label}:'] if label else []
    data = bytes(data)
    for i in range(0, len(data), per):
        lines.append('        .db     ' + ','.join(str(v) for v in data[i:i + per]))
    if not data:
        lines.append('        .db     0')
    return lines


def ptr_lines(label, targets):
    lines = [f'{label}:']
    for t in targets:
        lines.append(f'        .db     lo({t}),hi({t})' if t else '        .db     0,0')
    return lines


def generate(program, source, tick_hz=TICK_HZ):
    """Return (assembly text, info dict)."""
    if program.port != PORT_IDS['vmu']:
        raise VmuError('vmu: P-code target does not match (compile with --port vmu)')
    comp = Compiler(program)
    events = comp.compile()
    p = program
    base = Path(source).resolve().parent

    def asset_path(rel):
        path = Path(rel)
        return path if path.is_absolute() else base / rel

    # sprites
    sprite_assets = {}
    for ident, kind, rel in p.assets:
        if kind == ASSET_SPRITE and ident not in sprite_assets:
            sprite_assets[ident] = asset_path(rel)
    spr_max = max(sprite_assets, default=0)
    if spr_max > 63:
        raise unsupported('sprite ids above 63')
    blocks, block_lookup, spr_entries = [], {}, []
    for g in range(spr_max + 1):
        if g in sprite_assets:
            rows = tuple(_sprite_bits(sprite_assets[g]))
            if rows not in block_lookup:      # identical frames share one pre-shifted block
                block_lookup[rows] = f'spr_block_{len(blocks)}'
                blocks.append((block_lookup[rows], sprite_block(rows)))
            opaque = [i for i, (_, mask) in enumerate(rows) if mask] or [0]
            top, count = opaque[0], opaque[-1] - opaque[0] + 1
            spr_entries.append(f'        .db     lo({block_lookup[rows]}+{top * 6}),'
                               f'hi({block_lookup[rows]}+{top * 6}),{top},{count}')
        else:
            spr_entries.append('        .db     0,0,0,0')
    # maps
    tile_png = next((asset_path(rel) for _, kind, rel in p.assets if kind == ASSET_TILE), None)
    map_paths = [asset_path(p.assets[i][2]) for i in comp.maps]
    if map_paths and tile_png is None:
        raise VmuError('vmu: tilemaps need an ASSET tile sheet')
    if map_paths:
        tiles, maps, solids = build_level_data(map_paths, tile_png)
    else:
        tiles, maps, solids = [bytes(8)], [[[0] * 80 for _ in range(4)]], [bytes(75)]
    nt = len(tiles)
    # RAM layout
    ram = [('r0p', 1), ('r1p', 1), ('r2p', 1), ('r3p', 1),
           ('ta_lo', 1), ('ta_hi', 1), ('tb_lo', 1), ('tb_hi', 1)]
    ram += [(f't{i}', 1) for i in range(8)]
    ram += [('keys', 1), ('pressed', 1), ('late_lo', 1), ('late_hi', 1), ('frames_lo', 1),
            ('frames_hi', 1), ('level', 1), ('tm_on', 1), ('tiled', 1), ('pool', 1),
            ('player', 1), ('depth', 1), ('pvy', 1), ('tq_pos', 1), ('sq_end', 1),
            ('mus_on', 1), ('mus_lo', 1), ('mus_hi', 1), ('mus_s_lo', 1), ('mus_s_hi', 1),
            ('mus_left', 1), ('mus_per', 1), ('mus_id', 1), ('sfx_on', 1), ('sfx_lo', 1),
            ('sfx_hi', 1), ('sfx_left', 1), ('sfx_per', 1), ('fade_lvl', 1), ('fade_tgt', 1),
            ('fade_dly', 1), ('fade_cnt', 1), ('self_slot', 1), ('self_gen', 1),
            ('rnd_lo', 1), ('rnd_hi', 1)]
    ram += [(f'res{i}', 1) for i in range((len(comp.managed) + 7) // 8)]
    # union: render-only bytes overlay the step-only loop counters
    union = ['scroll_lo', 'scroll_hi', 'fm0', 'fm1', 'fm2', 'fm3', 'band_y0', 'bg_col', 'bg_shift',
             'bg_pl_lo', 'bg_pl_hi', 'bs_i', 'bl_end', 'bl_sy', 'bl_col', 'bl_w', 'bl_h', 'bl_cnt',
             'bl_ix', 'bl_k']
    step_union = ['st_i', 'ph_i']
    ram += [('self_x', 2), ('self_y', 2), ('self_v0', 2), ('self_v1', 2), ('self_g', 1)]
    for ident, _, kind, name, _ in p.variables:
        ram.append((f'v{ident}', 2))
    for r in sorted(comp.used_regs):
        ram += [(f'r{r}l', 1), (f'r{r}h', 1)]
    ram += [('ent_type', NENT), ('ent_gen', NENT), ('ent_base', 9 * NENT), ('band', 66)]
    equ, cursor = [], 0
    for name, size in ram:
        equ.append(f'        .equ    {name},{cursor}')
        cursor += size
    union_base = cursor
    for i, name in enumerate(union):
        equ.append(f'        .equ    {name},{union_base + i}')
    for i, name in enumerate(step_union):
        equ.append(f'        .equ    {name},{union_base + i}')
    # bg_band finishes before blit_list starts: its right-tile indices reuse the blit bytes
    for i, name in enumerate(('bl_sy', 'bl_col', 'bl_w', 'bl_h', 'bl_cnt', 'bl_ix')):
        equ.append(f'        .equ    bgu{i + 1},{name}')
    cursor += len(union)
    if cursor > 256:
        raise VmuError(f'vmu: RAM layout needs {cursor} bytes, the application bank has 256 '
                       f'({len(p.variables)} variables, {len(comp.used_regs)} registers, {NENT} entities)')
    ram_used = cursor
    period = CYCLES_PER_SECOND / tick_hz
    best = min(((abs(pre * cnt - period), pre, cnt) for pre in range(1, 257) for cnt in range(1, 257)))
    _, pre, cnt = best
    equ += [f'        .equ    NENT,{NENT}', f'        .equ    CAM_Y,{CAM_Y}',
            f'        .equ    TQ_SIZE,{TQ_SIZE}', f'        .equ    SQ_BASE,{SQ_BASE}',
            f'        .equ    SQ_END,{SQ_BASE + 6 * SQ_MAX}', f'        .equ    SPR_MAX,{spr_max}',
            f'        .equ    MAP_COUNT,{max(1, len(comp.maps))}',
            f'        .equ    GLYPH_MINUS,{GLYPH_MINUS}',
            f'        .equ    T0PRR_V,{256 - pre}', f'        .equ    T0LR_V,{256 - cnt}']
    gen = []
    # game_init: variable initialisers
    gen.append('game_init:')
    for ident, _, kind, name, value in p.variables:
        if kind in (VAR_INT, VAR_LONG):
            v = _s16(int(value))
        elif kind in (VAR_FLOAT, VAR_DOUBLE):
            v = _s16(int(round(value * 100)))
        else:
            continue
        gen.append(f'        mov     #{v & 0xFF},v{ident}')
        gen.append(f'        mov     #{(v >> 8) & 0xFF},v{ident}+1')
    gen.append('        mov     #$f5,rnd_lo')
    gen.append('        mov     #$79,rnd_hi')
    gen.append('        ret')
    # dispatchers
    names = {name for name, _, _ in comp.events}
    for kind in ('create', 'update'):
        gen.append(f'dispatch_{kind}:')
        for t in range(16):
            if f'{kind}_{t}' in names:
                nxt = f'_d{kind}{t}'
                gen.append(f'        bne     #{t},{nxt}')
                gen.append(f'        jmpf    ev_{kind}_{t}')
                gen.append(f'{nxt}:')
        gen.append('        ret')
    if 'world' not in names:
        gen += ['ev_world_entry:', '        ret']
    # update_tiled
    gen.append('update_tiled:')
    gen.append('        mov     #0,tiled')
    gen.append('        ld      tm_on')
    gen.append('        bz      _ut_ret')
    for n, index in enumerate(comp.maps):
        nxt = f'_ut{n}'
        gen.append('        ld      level')
        gen.append(f'        bne     #{n},{nxt}')
        if index in comp.res_bit:
            bit = comp.res_bit[index]
            gen.append(f'        bn      res{bit >> 3},{bit & 7},_ut_ret')
        gen.append('        mov     #1,tiled')
        gen.append('        ret')
        gen.append(f'{nxt}:')
    gen.append('_ut_ret:')
    gen.append('        ret')
    # bg_band: tiles or clear
    gen.append('bg_band:')
    gen.append('        ld      tiled')
    gen.append('        bnz     _bg_tiled')
    gen.append('        mov     #0,acc')
    for r in range(8):
        for k in range(6):
            gen.append(f'        st      band+{2 + r * 8 + k}')
    gen.append('        ret')
    gen.append('_bg_tiled:')
    gen.append('        callf   bg_fetch')
    gen.append('        ld      bg_shift')
    gen.append('        bz      _bg_s0')
    step = 2 * nt
    for r in range(8):
        for k in range(6):
            gen.append(f'        ld      t{k}')
            gen.append('        ldc')
            gen.append(f'        st      band+{2 + r * 8 + k}')
        for k in range(6):
            gen.append(f'        ld      bgu{k + 1}')
            gen.append('        ldc')
            gen.append(f'        or      band+{2 + r * 8 + k}')
            gen.append(f'        st      band+{2 + r * 8 + k}')
        if r < 7:
            gen += ['        ld      trl', f'        add     #{step & 0xFF}', '        st      trl',
                    '        ld      trh', f'        addc    #{step >> 8}', '        st      trh']
    gen.append('        ret')
    gen.append('_bg_s0:')
    for r in range(8):
        for k in range(6):
            gen.append(f'        ld      t{k}')
            gen.append('        ldc')
            gen.append(f'        st      band+{2 + r * 8 + k}')
        if r < 7:
            gen += ['        ld      trl', f'        add     #{step & 0xFF}', '        st      trl',
                    '        ld      trh', f'        addc    #{step >> 8}', '        st      trh']
    gen.append('        ret')
    # band_copy: band rows -> XRAM, optional fade mask
    gen.append('band_copy:')
    gen.append('        ld      band_y0')
    gen.append('        ror')
    gen.append('        ror')
    gen.append('        ror')
    gen.append('        ror')
    gen.append('        and     #1')
    gen.append('        st      xbnk')
    gen.append('        ld      band_y0')
    gen.append('        and     #8')
    gen.append('        bnz     _bc_hi')
    for half, label in ((0, '_bc_lo'), (1, '_bc_hi')):
        if half:
            gen.append(f'{label}:')
        gen.append('        ld      fade_lvl')
        gen.append(f'        be      #8,{label}_plain')
        for plain in (False, True):
            if plain:
                gen.append(f'{label}_plain:')
            for r in range(8):
                pair = half * 4 + (r >> 1)
                for k in range(6):
                    gen.append(f'        ld      band+{2 + r * 8 + k}')
                    if not plain:
                        gen.append(f'        and     fm{r & 3}')
                    gen.append(f'        st      ${0x180 + pair * 16 + (r & 1) * 6 + k:03X}')
            gen.append('        ret')
    # ROM tables
    data = []
    data += db_lines('key_tab', key_table())
    data += db_lines('bit_tab', bytes(0x80 >> i for i in range(8)))
    data += db_lines('fade_tab', fade_table())
    for n, bits in enumerate(solids):
        data += db_lines(f'solid_{n}', bits)
    data += ptr_lines('solid_ptrs', [f'solid_{n}' for n in range(len(solids))])
    for n, rows in enumerate(maps):
        for band, row in enumerate(rows):
            data += db_lines(f'map_{n}_{band}', bytes(2 * t for t in row))
    data += ptr_lines('map_ptrs', [f'map_{n}_{band}' for n in range(len(maps)) for band in range(4)])
    planes = tile_planes(tiles)
    data += ptr_lines('plane_ptrs', [f'planes+{s * 16 * nt}' for s in range(8)])
    data += db_lines('planes', planes)
    data += ['spr_tab:'] + spr_entries
    for label, blob in blocks:
        data += db_lines(label, blob)
    glyphs = len(GLYPH_ORDER) if comp.dynamic_text else (GLYPH_MINUS + 1 if comp.uses_int else 1)
    data += db_lines('glyph_blocks', b''.join(glyph_block(g) for g in range(glyphs)))
    texts = []
    for i, (_, text) in enumerate(p.texts):
        codes = [glyph_code(ch) for ch in text] if comp.dynamic_text else []
        texts.append(f'text_{i}')
        data += db_lines(f'text_{i}', bytes(codes) + b'\xff')
    data += ptr_lines('text_ptrs', texts or [None])
    for label, y, col0, w, rows in comp.stamps:
        blob = bytearray()
        for keep, dat in rows:
            blob += bytes(keep) + bytes(dat)
        data += [f'{label}:', f'        .db     {y},{col0},{w},6,lo({label}_d),hi({label}_d)']
        data += db_lines(f'{label}_d', blob)
    sound_bytes = 0
    for table, kind in ((comp.sounds, ASSET_SOUND), (comp.musics, ASSET_MUSIC)):
        for ident, label in table.items():
            rel = next(r for i, k, r in p.assets if i == ident and k == kind)
            path = asset_path(rel)
            if path.suffix.lower() != '.m8t':
                raise unsupported(f'audio format {path.suffix} (use .m8t tone files)')
            blob = tone_table(path, tick_hz)
            sound_bytes += len(blob)
            data += db_lines(label, blob)
    runtime = (ROOT / 'src/ports/vmu/vmu_runtime.s').read_text(encoding='utf-8')
    header = vms_header()
    runtime = runtime.replace('        .include_header', '\n'.join(db_lines('', header)))
    text = '\n'.join(['; Generated by tools/build_vmu.py - do not edit.'] + equ + [runtime] +
                     gen + events + data) + '\n'
    info = {'ram': ram_used, 'tiles': nt, 'sprites': len(blocks), 'stamps': len(comp.stamps),
            'tick_hz': tick_hz, 'timer': (256 - pre, 256 - cnt, pre * cnt), 'regs': sorted(comp.used_regs),
            'sound_bytes': sound_bytes, 'maps': len(comp.maps)}
    return text, info


def assemble(text):
    asm = lc86k_asm.Assembler()
    image = asm.assemble(text, 'vmu')
    return image, dict(asm.symbols)


def build(pcode: bytes, source, output: Path, tick_hz=TICK_HZ, listing=None):
    program = parse_pcode(pcode)
    text, info = generate(program, source, tick_hz)
    if listing:
        Path(listing).write_text(text, encoding='ascii')
    image, labels = assemble(text)
    if len(image) > FILE_LIMIT:
        raise VmuError(f'vmu: game is {len(image):,} bytes; a VMU mini-game is limited to {FILE_LIMIT:,}')
    size = -(-len(image) // BLOCK) * BLOCK
    data = image + bytes(size - len(image))
    blocks = validate_vms(data)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    info.update(bytes=len(data), code=len(image), blocks=blocks, labels=labels)
    return data, info


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('pcode', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--listing', type=Path)
    args = parser.parse_args(argv)
    data, info = build(args.pcode.read_bytes(), args.source, args.output, listing=args.listing)
    print(f'VMU: {info["bytes"]:,} bytes ({info["blocks"]} blocks), RAM {info["ram"]}/256')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
