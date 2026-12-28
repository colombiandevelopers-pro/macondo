# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Deterministic pixel-art assets for the chess prototype; no dependencies."""
from pathlib import Path
import math
import random
import struct

OUT = Path(__file__).resolve().parents[2] / 'examples/hard/chess/assets'
OUT.mkdir(exist_ok=True)
MAGENTA = (255, 0, 255)

class Image:
    def __init__(self, w, h, color):
        self.w, self.h = w, h
        self.data = [[color for _ in range(w)] for _ in range(h)]
    def rect(self, x, y, w, h, color):
        for yy in range(max(y, 0), min(y + h, self.h)):
            for xx in range(max(x, 0), min(x + w, self.w)):
                self.data[yy][xx] = color
    def ellipse(self, cx, cy, rx, ry, color):
        for y in range(max(0, cy - ry), min(self.h, cy + ry + 1)):
            for x in range(max(0, cx - rx), min(self.w, cx + rx + 1)):
                if ((x-cx)/rx)**2 + ((y-cy)/ry)**2 <= 1:
                    self.data[y][x] = color
    def save(self, name, size=None):
        rows, w, h = self.data, self.w, self.h
        if size is not None:
            nw, nh = size
            rows = [[self.data[min(h - 1, (y * h) // nh)][min(w - 1, (x * w) // nw)]
                     for x in range(nw)] for y in range(nh)]
            w, h = nw, nh
        stride = (w * 3 + 3) & ~3
        pixels = bytearray()
        for row in reversed(rows):
            for r, g, b in row:
                pixels.extend((b, g, r))
            pixels.extend(b'\0' * (stride - w * 3))
        header = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
        header += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
        (OUT / name).write_bytes(header + pixels)

# Backgrounds reserve a dark central panel for the VM's white text.
for name, base, trim in [
    ('menu', (24, 30, 42), (166, 127, 68)),
    ('profiles', (31, 26, 44), (125, 109, 172)),
    ('board', (28, 37, 34), (132, 108, 76)),
    ('victory', (47, 39, 21), (210, 178, 75)),
    ('gameover', (39, 23, 28), (143, 72, 81)),
    ('final', (29, 34, 50), (198, 161, 83)),
    ('standings', (25, 38, 41), (96, 155, 141)),
]:
    im = Image(320, 240, base)
    for y in range(0, 240, 32):
        for x in range(0, 320, 32):
            if (x // 32 + y // 32) & 1:
                im.rect(x, y, 32, 32, tuple(min(255, v + 7) for v in base))
    im.rect(8, 8, 304, 224, trim)
    im.rect(10, 10, 300, 220, (12, 15, 22))
    im.rect(12, 12, 296, 216, tuple(max(0, v - 5) for v in base))
    if name == 'board':
        # Full-frame 320x240 gameplay centres the 192px board between the two
        # 64px portrait columns (x=64..256, y=24..216).
        im.rect(61, 21, 198, 198, (183, 142, 86))
        for rank in range(8):
            for file in range(8):
                color = (212, 188, 143) if (rank + file) % 2 == 0 else (105, 78, 64)
                im.rect(64 + file * 24, 24 + rank * 24, 24, 24, color)
    im.save(name + '.bmp')

# Generated with a fixed seed so rebuilding never changes the ten identities.
rng = random.Random(20261202)
skins = [(239,188,151), (192,128,96), (143,91,67), (227,165,126), (168,111,78)]
hairs = [(33,26,27), (70,43,33), (123,76,45), (34,30,39), (168,155,135)]
jackets = [(50,70,99), (98,54,67), (47,91,81), (89,77,112), (116,83,47)]
for person in range(11):
    skin, hair, jacket = rng.choice(skins), rng.choice(hairs), rng.choice(jackets)
    long_hair = person % 2 == 0
    for emotion in ('neutral', 'happy', 'sad'):
        im = Image(64, 80, (18, 19, 28))
        im.rect(1, 1, 62, 78, (95, 78, 70))
        im.rect(3, 3, 58, 74, (42, 48, 62))
        if long_hair:
            im.ellipse(32, 32, 20, 27, hair)
            im.rect(12, 29, 40, 26, hair)
        im.ellipse(32, 79, 27, 24, jacket)
        im.rect(27, 50, 10, 10, skin)
        im.ellipse(32, 31, 17, 22, skin)
        im.ellipse(32, 17, 18, 12, hair)
        im.rect(15, 18, 5, 12, hair)
        im.rect(44, 18, 5, 12, hair)
        im.rect(22, 30, 4, 3, (20, 22, 27))
        im.rect(38, 30, 4, 3, (20, 22, 27))
        if emotion == 'happy':
            im.rect(26, 41, 12, 2, (117, 56, 55))
            im.rect(28, 43, 8, 2, (117, 56, 55))
        elif emotion == 'sad':
            im.rect(28, 41, 8, 2, (117, 56, 55))
            im.rect(26, 43, 3, 2, (117, 56, 55))
            im.rect(35, 43, 3, 2, (117, 56, 55))
        else:
            im.rect(27, 42, 10, 2, (117, 56, 55))
        # 40% smaller on screen than the original 64x80 portraits.
        im.save('portrait_%02d_%s.bmp' % (person + 1, emotion), size=(38, 48))

# Transparent selection markers and simple chess-piece silhouettes for future board UI.
for name, color in [('cursor', (255, 214, 75)), ('valid', (65, 230, 120)), ('invalid', (242, 68, 68))]:
    im = Image(24, 24, MAGENTA)
    for x, y, w, h in [(0,0,24,2),(0,22,24,2),(0,0,2,24),(22,0,2,24)]:
        im.rect(x, y, w, h, color)
    im.save(name + '.bmp')
for side, fill, shade in [('white',(240,226,194),(125,106,82)), ('black',(68,74,85),(25,28,37))]:
    for piece in range(1, 7):
        im = Image(24,24,MAGENTA)
        im.rect(4,20,16,3,shade); im.rect(6,17,12,3,fill)
        im.rect(8,9,8,8,fill); im.ellipse(12,8,4,4,fill)
        if piece == 2: im.rect(14,5,4,7,shade)
        if piece == 3: im.rect(11,2,2,5,shade)
        if piece == 4: im.rect(7,4,10,3,fill); im.rect(9,2,2,4,fill); im.rect(14,2,2,4,fill)
        if piece == 5: im.rect(6,4,12,3,fill); im.rect(5,2,3,4,fill); im.rect(11,1,3,4,fill); im.rect(17,2,3,4,fill)
        if piece == 6: im.rect(11,0,3,7,fill); im.rect(9,2,7,2,fill)
        im.save('%s_%d.bmp' % (side,piece))
# Compact 5x7 uppercase type for the ten victory quotes, transparent around ink.
glyphs = {
 'A':['01110','10001','10001','11111','10001','10001','10001'],
 'B':['11110','10001','10001','11110','10001','10001','11110'],
 'C':['01111','10000','10000','10000','10000','10000','01111'],
 'D':['11110','10001','10001','10001','10001','10001','11110'],
 'E':['11111','10000','10000','11110','10000','10000','11111'],
 'F':['11111','10000','10000','11110','10000','10000','10000'],
 'G':['01111','10000','10000','10111','10001','10001','01111'],
 'H':['10001','10001','10001','11111','10001','10001','10001'],
 'I':['11111','00100','00100','00100','00100','00100','11111'],
 'J':['00111','00010','00010','00010','10010','10010','01100'],
 'K':['10001','10010','10100','11000','10100','10010','10001'],
 'L':['10000','10000','10000','10000','10000','10000','11111'],
 'M':['10001','11011','10101','10101','10001','10001','10001'],
 'N':['10001','11001','10101','10011','10001','10001','10001'],
 'O':['01110','10001','10001','10001','10001','10001','01110'],
 'P':['11110','10001','10001','11110','10000','10000','10000'],
 'Q':['01110','10001','10001','10001','10101','10010','01101'],
 'R':['11110','10001','10001','11110','10100','10010','10001'],
 'S':['01111','10000','10000','01110','00001','00001','11110'],
 'T':['11111','00100','00100','00100','00100','00100','00100'],
 'U':['10001','10001','10001','10001','10001','10001','01110'],
 'V':['10001','10001','10001','10001','10001','01010','00100'],
 'W':['10001','10001','10001','10101','10101','10101','01010'],
 'X':['10001','10001','01010','00100','01010','10001','10001'],
 'Y':['10001','10001','01010','00100','00100','00100','00100'],
 'Z':['11111','00001','00010','00100','01000','10000','11111'],
 '.':['00000','00000','00000','00000','00000','00110','00110'],
 ' ':['00000']*7,
}
quotes = ['EVERY PAWN COUNTS.', 'THE BOARD SPOKE.', 'PATIENCE AND PRECISION.',
          'THERE IS ALWAYS A PLAN.', 'ONE IDEA CHANGES ALL.', 'THE CENTER IS MINE.',
          'TODAY CALM WINS.', 'A FINISH TO REMEMBER.', 'EVERY SQUARE MATTERS.',
          'THE KING STILL STANDS.', 'WINNING IS ONLY THE START.']
for i, quote in enumerate(quotes):
    im = Image(224, 18, MAGENTA)
    im.rect(0, 0, 224, 18, (45, 37, 37))
    im.rect(1, 1, 222, 16, (191, 157, 89))
    im.rect(2, 2, 220, 14, (31, 30, 39))
    x0 = (224 - len(quote)*6)//2
    for n, char in enumerate(quote):
        for y, row in enumerate(glyphs[char]):
            for x, bit in enumerate(row):
                if bit == '1': im.rect(x0+n*6+x, y+5, 1, 1, (246, 232, 202))
    im.save('quote_%02d.bmp' % (i+1))

# ---------------------------------------------------------------------------
# Responsive extra assets: compact 16x16 pieces/markers, board square sprites
# and seamless 64x64 background tiles used outside the baked 320x240 view.
# ---------------------------------------------------------------------------
def _load_bmp(path):
    data = Path(path).read_bytes()
    off = struct.unpack_from('<I', data, 10)[0]
    w, h = struct.unpack_from('<ii', data, 18)
    stride = (w * 3 + 3) & ~3
    rows = []
    for y in range(h):
        base = off + (h - 1 - y) * stride
        rows.append([(data[base + x * 3 + 2], data[base + x * 3 + 1], data[base + x * 3])
                     for x in range(w)])
    return w, h, rows


def _save_rows(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    h, w = len(rows), len(rows[0])
    stride = (w * 3 + 3) & ~3
    pixels = bytearray()
    for y in range(h - 1, -1, -1):
        for r, g, b in rows[y]:
            pixels.extend((b, g, r))
        pixels.extend(b'\0' * (stride - w * 3))
    header = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    path.write_bytes(header + pixels)


def _scale_nearest(rows, nw, nh):
    h, w = len(rows), len(rows[0])
    return [[rows[min(h - 1, (y * h) // nh)][min(w - 1, (x * w) // nw)]
             for x in range(nw)] for y in range(nh)]


for size in (24, 16):
    _save_rows(OUT / 'squares' / ('light_%d.bmp' % size), [[(212, 188, 143)] * size for _ in range(size)])
    _save_rows(OUT / 'squares' / ('dark_%d.bmp' % size), [[(105, 78, 64)] * size for _ in range(size)])
for side in ('white', 'black'):
    for piece in range(1, 7):
        _, _, rows = _load_bmp(OUT / ('%s_%d.bmp' % (side, piece)))
        _save_rows(OUT / 'compact' / ('%s_%d.bmp' % (side, piece)), _scale_nearest(rows, 16, 16))
for name, color in [('cursor', (255, 214, 75)), ('valid', (65, 230, 120)), ('invalid', (242, 68, 68))]:
    rows = [[color if (x < 2 or x >= 14 or y < 2 or y >= 14) else MAGENTA
             for x in range(16)] for y in range(16)]
    _save_rows(OUT / 'compact' / (name + '.bmp'), rows)
tile_palettes = {
    'menu': ((24, 30, 42), (166, 127, 68)),
    'profiles': ((31, 26, 44), (125, 109, 172)),
    'board': ((28, 37, 34), (132, 108, 76)),
    'victory': ((47, 39, 21), (210, 178, 75)),
    'gameover': ((39, 23, 28), (143, 72, 81)),
    'standings': ((25, 38, 41), (96, 155, 141)),
}
for name, (base, trim) in tile_palettes.items():
    rows = []
    for y in range(64):
        row = []
        for x in range(64):
            check = ((x // 32) + (y // 32)) & 1
            color = tuple(min(255, v + 7) for v in base) if check else base
            if x == 0 or y == 0:
                color = tuple((color[i] * 3 + trim[i]) // 4 for i in range(3))
            elif x == 63 or y == 63:
                color = tuple(max(0, v - 8) for v in color)
            row.append(color)
        rows.append(row)
    _save_rows(OUT / 'tiles' / (name + '.bmp'), rows)
print('Generated chess prototype art in', OUT)
