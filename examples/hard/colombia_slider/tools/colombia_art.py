"""Composed 8x8-stamp tile art for Colombia Slider.

Each of the ten destinations is an 8x8 grid of 16x16 named tiles; every tile
is assembled from four 8x8 stamps. Because the images are composed FROM the
shared dictionary, the per-console tile packing (72 SNES 16x16 sprites, 62 GB
metatiles, 62 NGPC metatiles) represents them exactly instead of approximating
hand-drawn 192x192 paintings with a handful of unrelated tiles.

The module is imported by tools/generate_colombia_slider_assets.py, which
reassigns LANDSCAPE_FUNCS to these compositions.
"""

# Master palette indices (same order as the generator's 13-colour palette).
INK, NAVY, BLUE, CYAN, CREAM, GOLD, ORANGE, MAGENTA, RED, LIME, GREEN, BROWN, GRAY = range(13)

CH = dict(k=INK, n=NAVY, b=BLUE, c=CYAN, w=CREAM, y=GOLD, o=ORANGE,
          m=MAGENTA, r=RED, l=LIME, g=GREEN, B=BROWN, a=GRAY)


class Canvas:
    """Tiny indexed canvas with the drawing primitives the stamps need."""

    def __init__(self, w, h, bg=0):
        self.w, self.h = w, h
        self.px = [[bg] * w for _ in range(h)]

    def set(self, x, y, c):
        x, y = int(x), int(y)
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def rect(self, x0, y0, x1, y1, c):
        for y in range(max(0, int(y0)), min(self.h - 1, int(y1)) + 1):
            for x in range(max(0, int(x0)), min(self.w - 1, int(x1)) + 1):
                self.px[y][x] = c

    def line(self, x0, y0, x1, y1, c, thickness=1):
        dx, dy = x1 - x0, y1 - y0
        steps = int(max(abs(dx), abs(dy), 1))
        for i in range(steps + 1):
            t = i / steps
            if thickness <= 1:
                self.set(round(x0 + dx * t), round(y0 + dy * t), c)
            else:
                self.circle(x0 + dx * t, y0 + dy * t, thickness // 2, c)

    def circle(self, cx, cy, r, c):
        for y in range(max(0, int(cy - r)), min(self.h - 1, int(cy + r)) + 1):
            for x in range(max(0, int(cx - r)), min(self.w - 1, int(cx + r)) + 1):
                if (x - cx) ** 2 + (y - cy) ** 2 <= r * r:
                    self.px[y][x] = c

    def ellipse(self, cx, cy, rx, ry, c):
        if rx <= 0 or ry <= 0:
            return
        for y in range(max(0, int(cy - ry)), min(self.h - 1, int(cy + ry)) + 1):
            for x in range(max(0, int(cx - rx)), min(self.w - 1, int(cx + rx)) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    self.px[y][x] = c

    def poly(self, pts, c):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h - 1, int(max(ys))) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                for x in range(max(0, int(xs[i] + 0.999)), min(self.w - 1, int(xs[i + 1])) + 1):
                    self.px[y][x] = c


STAMPS = {}


def stamp(name, rows=None, draw=None):
    if rows is not None:
        assert len(rows) == 8 and all(len(r) == 8 for r in rows), (name, rows)
        STAMPS[name] = [[CH[ch] for ch in r] for r in rows]
    else:
        c = Canvas(8, 8, 0)
        draw(c)
        STAMPS[name] = [row[:] for row in c.px]
    return name


def build_stamps():
    # --- sky / atmosphere ---------------------------------------------------
    stamp('sky_top', ['bbbbbbbb', 'bbcbbbbb', 'bbbbbbcb', 'bcbbbbbb', 'bbbbbbbb', 'bbbbbcbb', 'bcbbbbbb', 'bbbbbbbb'])
    stamp('sky_bot', ['cccccccc', 'ccbccccc', 'cccccccc', 'cbcccccb', 'cccccccc', 'ccccbccc', 'cccccccc', 'cbcccccb'])
    stamp('sky_top2', ['bbbcbbbb', 'bbbbbbbb', 'bcbbbbbb', 'bbbbbbcb', 'bbbbbbbb', 'bcbbbbbb', 'bbbbbbbb', 'bbcbbbbb'])
    stamp('sky_bot2', ['cccccccc', 'ccccbccc', 'cbcccccc', 'cccccccc', 'ccccbccc', 'cccccccc', 'cccbcccc', 'cccccccc'])
    stamp('bird', ['bbbbbbbb', 'bbwbbwbb', 'bbbwbwbb', 'bbbbbbbb', 'bbcbbbbb', 'bbbbbbcb', 'bcbbbbbb', 'bbbbbbbb'])
    stamp('nt_top', ['kkkkkkkk', 'kknkkkkk', 'kkkkkkkk', 'kkkknkkk', 'knkkkkkk', 'kkkkkkkk', 'kkkkknkk', 'kkkkkkkk'])
    stamp('nt_bot', ['nknknknk', 'knknknkn', 'nknknknk', 'knknknkn', 'nknknknk', 'knknknkn', 'nknknknk', 'knknknkn'])
    stamp('nt_star', ['kkkkkykk', 'kkkkkkkk', 'kknkkkkk', 'kkkkkkyk', 'kykkkkkk', 'kkkkkkkk', 'kkkknkkk', 'kkkkkkkk'])
    stamp('nt_moon', ['kkkwwwkk', 'kkwwwwkk', 'kkwwkkkk', 'kkwwkkkk', 'kkwwwwkk', 'kkkwwwkk', 'kkkkkkkk', 'kykkkkkk'])
    stamp('su_top', ['oommoomm', 'ommmoomm', 'mmmommmm', 'moommmom', 'ommmommm', 'mmmommoo', 'oommmmom', 'mmmommmo'])
    stamp('su_bot', ['yyoooyyo', 'oyyyooyy', 'yyoyyyyy', 'yoyyyyoy', 'oyyyoyyy', 'yyyoyyoo', 'ooyyyyoy', 'yyyoyyyo'])
    stamp('su_cloud', ['yywwyyyy', 'ywwwwyyy', 'ywwwwwyy', 'yywwwwyy', 'yyyyyyyy', 'yyoyyyyy', 'yyyyoyyy', 'yyyyyyyy'])
    stamp('mist_a', ['aaaaaaaa', 'aaaawaaa', 'aaaaaaaa', 'aawaaaaa', 'aaaaaaaa', 'aaaaaaww', 'aaaaaaaa', 'waaaaaaa'])
    stamp('mist_b', ['cccccccc', 'cccaaccc', 'cccccccc', 'caaccccc', 'cccccccc', 'cccccaac', 'cccccccc', 'ccaccccc'])
    stamp('cloud_l', ['bbbbbbbb', 'bbbbwwbb', 'bbbwwwww', 'bbwwwwww', 'bwwwwwww', 'bwwwwwaa', 'bbwwwwaa', 'bbbwwwww'])
    stamp('cloud_r', ['bbbbbbbb', 'bbwwbbbb', 'wwwwwwbb', 'wwwwwwbb', 'wwwwwwwb', 'aawwwwwb', 'aaawwwwb', 'wwwawbbb'])

    # --- vegetation ----------------------------------------------------------
    stamp('grass_a', ['gggggggg', 'gglggggg', 'ggggglgg', 'gggggggg', 'glgggggg', 'gggggglg', 'gggggggg', 'ggglgggg'])
    stamp('grass_b', ['gglggggg', 'gggggggl', 'glgggggg', 'gggglggg', 'gggggggg', 'lggggglg', 'gggggggg', 'gglggggg'])
    stamp('grass_dark', ['gggggggg', 'gngggggg', 'gggggngg', 'gggggggg', 'nggggggg', 'ggggggng', 'gggggggg', 'gggngggg'])
    stamp('jungle_a', ['ggngnggg', 'nggngngg', 'ggngggng', 'gnggnggg', 'ggnggngg', 'ngggngng', 'ggnggggg', 'gnggngng'])
    stamp('jungle_b', ['gnggnggn', 'ggnggngg', 'ngggnggg', 'ggngnggn', 'gggngggn', 'ngggnggg', 'ggngnggn', 'gggngggn'])
    stamp('flower', ['gggggggg', 'ggmmgggg', 'gmyymggg', 'ggmmgggg', 'gggglggg', 'gggggggg', 'glggggmg', 'gggggmgm'])
    stamp('hill_l', ['gggggggg', 'gggggglg', 'ggllgggg', 'glllgggg', 'llllgggg', 'lgglllgg', 'ggggllgg', 'gggggggg'])
    stamp('hill_r', ['gggggggg', 'glgggggg', 'gggglggg', 'ggggllgg', 'gggllllg', 'ggllggll', 'ggllgggg', 'gggggggg'])
    stamp('hilldark_l', ['nnnnnnnn', 'nnggnnnn', 'ngggnnnn', 'nggggnnn', 'gggggnnn', 'ngggggnn', 'nnggggnn', 'nnngnnnn'])
    stamp('hilldark_r', ['nnnnnnnn', 'nnnnggnn', 'nnnngggn', 'nnnggggn', 'nnnggggg', 'nngggggn', 'nggggggn', 'nnnngnnn'])

    # --- water ---------------------------------------------------------------
    stamp('sea_a', ['bbbbbbbb', 'bcbbbbbb', 'bbbbbcbb', 'bbbbbbbb', 'cbbbbbbb', 'bbbbcbbb', 'bbbbbbbb', 'bbbcbbbb'])
    stamp('sea_b', ['nbbbbbbb', 'bbbbncbb', 'bbbbbbbb', 'bcbbbbbb', 'bbbbbbbn', 'bbbcbbbb', 'bbbbbbbb', 'bbncbbbb'])
    stamp('turq_a', ['cccccccc', 'ccwccccc', 'cccccccc', 'wccccccc', 'cccccccc', 'cccwcccc', 'cccccccc', 'ccccwccc'])
    stamp('turq_b', ['bbcccccc', 'cccbbccc', 'ccccccbb', 'bccccccc', 'ccccbbcc', 'cccccccc', 'ccbbcccc', 'cccccccc'])
    stamp('deep', ['nnbbnnbb', 'bbnnbbnn', 'nnbbnnbb', 'bnnbbnnb', 'bbnnbbnn', 'nnbbnnbb', 'bnnbbnnb', 'nnbbnnbb'])
    stamp('foam', ['cccccccc', 'ccwwcccc', 'cccccccc', 'wccccccc', 'cccccccc', 'cccwwccc', 'cccccccc', 'ccccwccc'])

    # --- desert / rock -------------------------------------------------------
    stamp('sand_a', ['yyyyyyyy', 'yyoyyyyy', 'yyyyyyyy', 'yyyyyyoy', 'yyyyyyyy', 'yoyyyyyy', 'yyyyyyyy', 'yyyyoyyy'])
    stamp('sand_b', ['yyyyoyyy', 'yyyyyyyy', 'yoyyyyyy', 'yyyyyyyy', 'yyyyyoyy', 'yyyyyyyy', 'oyyyyyyy', 'yyyyyyyy'])
    stamp('sand_dark', ['oyoyoyoy', 'yoyoyoyo', 'oyoyoyoy', 'yoyoyoyo', 'oyoyoyoy', 'yoyoyoyo', 'oyoyoyoy', 'yoyoyoyo'])
    stamp('dune_l', ['oooooooo', 'yyoooyyy', 'yyyyyyoo', 'yyyyyyyy', 'yyyyyyyo', 'yyyyyyyy', 'yyyyyyyy', 'yyyyyyyy'])
    stamp('dune_r', ['oooooooo', 'yyyooooy', 'ooyyyyyy', 'yyyyyyyy', 'oyyyyyyy', 'yyyyyyyy', 'yyyyyyyy', 'yyyyyyyy'])
    stamp('des_a', ['rrrrrrrr', 'rorrrrrr', 'rrrrrorr', 'rrrrrrrr', 'rorrrrrr', 'rrrrrroo', 'rrrrrrrr', 'rrrorrrr'])
    stamp('des_b', ['rroorrrr', 'rrrrrrrr', 'orrrrrro', 'rrrrrrrr', 'rrrrroor', 'rrrrrrrr', 'rrorrrrr', 'rrrrrrrr'])
    stamp('desdark_a', ['BBBBBBBB', 'BrBBBBBB', 'BBBBBBrB', 'BBBBBBBB', 'rBBBBBBB', 'BBBBBrBB', 'BBBBBBBB', 'BBrBBBBB'])
    stamp('desdark_b', ['BBBrBBBB', 'BBBBBBBr', 'BrBBBBBB', 'BBBBBrBB', 'BBBBBBBB', 'rBBBBBBB', 'BBBBBBBB', 'BBBrBBBB'])

    # --- architecture --------------------------------------------------------
    stamp('cob_a', ['aaaaaaaa', 'aBaBaBaB', 'aaaaaaaa', 'BaBaBaBa', 'aaaaaaaa', 'aBaBaBaB', 'aaaaaaaa', 'BaBaBaBa'])
    stamp('cob_b', ['BaBaBaBa', 'aaaaaaaa', 'aBaBaBaB', 'aaaaaaaa', 'BaBaBaBa', 'aaaaaaaa', 'aBaBaBaB', 'aaaaaaaa'])
    stamp('brick_a', ['BBBBBBBB', 'BaaBBaaB', 'BBBBBBBB', 'aaBBaaBB', 'BBBBBBBB', 'BaaBBaaB', 'BBBBBBBB', 'aaBBaaBB'])
    stamp('brick_b', ['aaBBaaBB', 'BBBBBBBB', 'BaaBBaaB', 'BBBBBBBB', 'aaBBaaBB', 'BBBBBBBB', 'BaaBBaaB', 'BBBBBBBB'])
    stamp('steps_a', ['aaaaaaaa', 'aaaawaaa', 'aaaaaaaa', 'aaaaaaaw', 'aaaaaaaa', 'aaawaaaa', 'aaaaaaaa', 'aaaaawaa'])
    stamp('steps_b', ['aaaawaaa', 'aaaaaaaa', 'aaawaaaa', 'aaaaaaaa', 'aaaaaaaw', 'aaaaaaaa', 'awaaaaaa', 'aaaaaaaa'])
    stamp('ww_a', ['wwwwwwww', 'wwwwwwww', 'wwaaaaww', 'wwaaaaww', 'wwwwwwww', 'wwwwwwww', 'wwaaaaww', 'wwaaaaww'])
    stamp('ww_b', ['wwwwwaww', 'wwwwwwww', 'waawwwww', 'wwwwwwaa', 'wwwwwwww', 'wwawwwww', 'wwwwwwww', 'wwwwaaww'])
    stamp('roof_a', ['oBooBooB', 'oBooBooB', 'BooBooBo', 'oBooBooB', 'BooBooBo', 'oBooBooB', 'BooBooBo', 'rrrrrrrr'])
    stamp('roof_b', ['BooBooBo', 'oBooBooB', 'BooBooBo', 'oBooBooB', 'BooBooBo', 'oBooBooB', 'rrrrrrrr', 'rrrrrrrr'])
    stamp('window', ['wwwwwwww', 'wwkkkkww', 'wwkbbkww', 'wwkbbkww', 'wwkbbkww', 'wwkkkkww', 'wwwwwwww', 'wBwwwwBw'])
    stamp('balcony', ['wwwwwwww', 'wwwwwwww', 'wwwwwwww', 'BBBBBBBB', 'BwwBwwBw', 'BwwBwwBw', 'BwwBwwBw', 'BBBBBBBB'])
    stamp('boug', ['wwwwwwww', 'wmmwwwww', 'mmymmwww', 'wmmwmmww', 'wwwwmmww', 'wwmmymmw', 'wwwwmmww', 'gggggggg'])
    stamp('door', ['wwwwwwww', 'wwBBBBww', 'wwBkkBww', 'wwBkkBww', 'wwBkkBww', 'wwBkkBww', 'wwBkkBww', 'wwBkkBww'])
    stamp('spire', ['bbbbbbbb', 'bbwwwwbb', 'bbwwwwbb', 'bbwyywbb', 'bbwwwwbb', 'bbbwwbbb', 'bbbbbbbb', 'bbbbbbbb'])
    stamp('cactus', ['rrrrrrrr', 'rrrrrgrr', 'rrrrgggr', 'rrgglggr', 'rorgggrr', 'rrrrgrrr', 'rrrrgrrr', 'rrrrrrrr'])
    stamp('trunk', ['gggggggg', 'gggBBggg', 'gggBBggg', 'ggBBBBgg', 'gggBBggg', 'gggBBggg', 'gggBBggg', 'gggggggg'])
    stamp('frail', ['gggggggg', 'gglllggg', 'gllyllgg', 'gglllggg', 'gggBgggg', 'gggBgggg', 'gggBgggg', 'gggggggg'])
    stamp('smoke', ['bbbbbbbb', 'bbaaabbb', 'bbaawabb', 'bbaaabbb', 'bbbbbbbb', 'bbbbbbbb', 'bbbbbbbb', 'bbbbbbbb'])
    stamp('sun', ['bbbbbbbb', 'bbbyybbb', 'bbyyyybb', 'byyyyyyb', 'byyyyyyb', 'bbyyyybb', 'bbbyybbb', 'bbbbbbbb'])
    stamp('stars_extra', ['kkkkkkkk', 'kkkykkkk', 'kkkkkkkk', 'kkkkkkky', 'kykkkkkk', 'kkkkkkkk', 'kkkknkkk', 'kkkkkkkk'])


# ---------------------------------------------------------------------------
# 16x16 named tiles: four 8x8 stamps (top-left, top-right, bottom-left, bottom-right).
# ---------------------------------------------------------------------------
TILES = {}


def tile16(name, rows):
    assert len(rows) == 16 and all(len(r) == 16 for r in rows), (name, [len(r) for r in rows])
    grid = [[CH[ch] for ch in r] for r in rows]
    _register(name, grid)


def ctile16(name, draw):
    c = Canvas(16, 16, 0)
    draw(c)
    _register(name, c.px)


def _register(name, grid):
    quad = []
    for qy in (0, 8):
        for qx in (0, 8):
            sn = f'{name}_{qx}_{qy}'
            STAMPS[sn] = [row[qx:qx + 8] for row in grid[qy:qy + 8]]
            quad.append(sn)
    TILES[name] = tuple(quad)


def quad(*names):
    return names


def grass_fill(c, base=GREEN, accent=LIME, dark=None):
    for y in range(c.h):
        for x in range(c.w):
            v = (x * 7 + y * 13) % 17
            c.px[y][x] = accent if v in (0, 1) else dark if (dark is not None and v == 5) else base


def build_tiles():
    def T(name, spec):
        if len(spec) == 4:
            TILES[name] = tuple(spec)
        else:
            tile16(name, spec)
    T('SKY_A', ('sky_top', 'sky_top', 'sky_bot', 'sky_bot'))
    T('SKY_B', ('sky_top2', 'sky_top', 'sky_bot', 'sky_bot2'))
    T('SKY_CLOUD', ('cloud_l', 'cloud_r', 'sky_bot', 'sky_bot2'))
    T('SKY_SUN', ('sun', 'sky_top', 'sky_bot', 'sky_bot2'))
    T('SKY_BIRD', ('bird', 'sky_top', 'sky_bot', 'sky_bot'))
    T('SKY_NIGHT', ('nt_top', 'nt_top', 'nt_bot', 'nt_bot'))
    T('SKY_STARS', ('nt_star', 'nt_top', 'nt_bot', 'nt_bot'))
    T('SKY_STARS2', ('nt_top', 'stars_extra', 'nt_bot', 'nt_bot'))
    T('SKY_MOON', ('nt_moon', 'nt_top', 'nt_bot', 'nt_bot'))
    T('SKY_SUNSET', ('su_top', 'su_top', 'su_bot', 'su_bot'))
    T('SKY_SUNSET_CLOUD', ('su_cloud', 'su_top', 'su_bot', 'su_bot'))
    T('MIST', ('mist_a', 'mist_a', 'mist_b', 'mist_b'))
    T('GRASS_A', ('grass_a', 'grass_a', 'grass_b', 'grass_b'))
    T('GRASS_B', ('grass_b', 'grass_a', 'grass_a', 'grass_b'))
    T('GRASS_FLOWER', ('flower', 'grass_a', 'grass_b', 'grass_b'))
    T('GRASS_DARK', ('grass_dark', 'grass_dark', 'jungle_b', 'jungle_b'))
    T('JUNGLE_DARK', ('jungle_a', 'jungle_b', 'jungle_b', 'jungle_a'))
    T('HILL_GREEN', ('hill_l', 'hill_r', 'grass_a', 'grass_b'))
    T('HILL_DARK', ('hilldark_l', 'hilldark_r', 'jungle_a', 'jungle_b'))
    T('WATER_SEA', ('sea_a', 'sea_a', 'sea_b', 'sea_b'))
    T('WATER_TURQ', ('turq_a', 'turq_a', 'turq_b', 'turq_b'))
    T('WATER_DEEP', ('deep', 'deep', 'sea_b', 'sea_b'))
    T('SEA_HORIZON', ('sky_bot', 'sky_bot2', 'sea_a', 'sea_a'))
    T('LAGOON', ('turq_a', 'foam', 'turq_b', 'turq_a'))
    T('SAND_A', ('sand_a', 'sand_a', 'sand_b', 'sand_b'))
    T('SAND_B', ('sand_b', 'sand_a', 'sand_a', 'sand_b'))
    T('DUNE_HORIZON', ('sky_bot', 'sky_bot2', 'dune_l', 'dune_r'))
    T('DUNE_CREST', ('dune_l', 'dune_r', 'sand_a', 'sand_b'))
    T('DESERT_A', ('des_a', 'des_a', 'des_b', 'des_b'))
    T('DESERT_B', ('des_b', 'des_a', 'des_a', 'des_b'))
    T('DESERT_DARK', ('desdark_a', 'desdark_b', 'desdark_b', 'desdark_a'))
    T('CACTUS', ('cactus', 'des_a', 'des_b', 'des_b'))
    T('COBBLE', ('cob_a', 'cob_a', 'cob_b', 'cob_b'))
    T('STONE_WALL', ('brick_a', 'brick_a', 'brick_b', 'brick_b'))
    T('STONE_STEPS', ('steps_a', 'steps_b', 'steps_b', 'steps_a'))
    T('WHITE_WALL', ('ww_a', 'ww_a', 'ww_b', 'ww_b'))
    T('WHITE_WINDOW', ('window', 'ww_a', 'ww_b', 'ww_b'))
    T('ROOF', ('roof_a', 'roof_b', 'roof_b', 'roof_a'))
    T('COLONIAL_HOUSE', ('roof_a', 'roof_b', 'door', 'ww_b'))
    T('BALCONY', ('balcony', 'ww_a', 'ww_b', 'ww_b'))
    T('BOUGAINVILLEA', ('boug', 'ww_a', 'ww_b', 'ww_b'))
    T('CHURCH_SPIRE', ('spire', 'sky_top', 'sky_bot', 'sky_bot2'))

    # --- fully drawn 16x16 motifs -------------------------------------------
    T('CLOUD', [
        'bbbbbbbbbbbbbbbb', 'bbbbbbbwwbbbbbbb', 'bbbbbbwwwwbbbbbb', 'bbbbbwwwwwwbbbbb',
        'bbbbwwwwwwwwbbbb', 'bbbwwwwwwwwwwbbb', 'bbwwwwwwwwwaaabb', 'bwwwwwwwwaaaaabb',
        'bwwwwwwaaawwwwbb', 'bbwwwwaaaaawwbbb', 'bbbwwwwwwaaabbbb', 'bbbbwwwwwwwbbbbb',
        'bbbbbwwwwwwbbbbb', 'bbbbbbwwwbbbbbbb', 'bbbbbbbbbbbbbbbb', 'bbbbbbbbbbbbbbbb'])
    T('HILL_GREEN', [
        'bbbbbbbbbbbbbbbb', 'bbcbbbbbbbbbcbbb', 'bbbbbbbbbbbbbbbb', 'bcbbbbbbbbbbbbbb',
        'bbbbbbbbbcbbbbbb', 'bbbbbbbbbllbbbbb', 'bbbbbbbbllllbbbb', 'bbbbbbblllllggbb',
        'bbbbbbllllllgggb', 'bbbbblllllgggggb', 'bbbbllllgggggggg', 'bbblllgggggggggg',
        'bblllggggggggggg', 'bllggggggggggggg', 'glgggggggggggggg', 'gggggggggggggggg'])
    T('HILL_DARK', [
        'bbbbbbbbbbbbbbbb', 'bbbcbbbbbbbbbbbb', 'bbbbbbbbbcbbbbbb', 'bbbbbbbbbbbbbbbb',
        'bbbbbbnnnnbbbbbb', 'bbbbbnngggnnbbbb', 'bbbbnnggggggnnbb', 'bbbnnggggggggnab',
        'bbnnggggggggggnb', 'bbngggggggggggnb', 'bnggggggggggggnb', 'bnggggggggggggnb',
        'nggggggggggggggb', 'ngggggggggggggnb', 'ngggggggggggggnb', 'ngggggggggggggnb'])
    T('RIVER_A', [
        'ggggggggyooommmm', 'ggggggyyoowwmmmg', 'gggggyyooommwccg', 'ggggyyooommmcccw',
        'gggyyooommmcccll', 'ggyyooommwccclll', 'gyyooommwcccllgg', 'gyooommwcccllggg',
        'yooommwcccllgggg', 'ooommwccclllgggg', 'oommwccclllggggg', 'ommwccclllgggggg',
        'mmwccclllggggggg', 'mwccclllggggggBg', 'wccclllggggBBggg', 'ccclllggggBBgggg'])
    T('RIVER_B', [
        'ggggggccwwmmoooy', 'gggggccwwmmooyyg', 'ggggccwwmmooyygg', 'gggccwwmmooyyggg',
        'ggccwwmmooyygggg', 'gccwwmmooyyggggg', 'ccwwmmooyygggggg', 'cwwmmooyyggggggg',
        'wwmmooyygggggggg', 'wmmooyygggggglgg', 'mmooyygggglgggll', 'mooyygglllgggllg',
        'ooyygglllggggllg', 'oyygglgggggggggg', 'yygggggggggggggg', 'yggggggggggggggg'])
    T('WATERFALL', [
        'ggBBgggccgggBBgg', 'gBBggggccggggBBg', 'gBggggwccwggggBg', 'ggggggwccwgggggg',
        'gBBgggccccgggBBg', 'gBggggwccwggggBg', 'gggggwwccwwggggg', 'ggggggwccwgggggg',
        'ggBBggccccggBBgg', 'gBBgggwccwgggBBg', 'gBggggwccwggggBg', 'gggggwwccwwggggg',
        'gggggggccggggggg', 'ggggwwwccwwwgggg', 'gggwwccccccwwggg', 'ggwcccccccccwwgg'])
    T('MONOLITH_TOP', [
        'bbbbbbbbbbbbbbbb', 'bbcbbbbbbbbbcbbb', 'bbbbbbbbbbbbbbbb', 'bbbbbbbbbbbbbbbb',
        'aaaaaaaaaaaaaaaa', 'aaawaaaaaaaawaaa', 'aaaaaaaaaaaaaaaa', 'aaaakaaaaaaakaaa',
        'aaaaaaaaaaaaaaaa', 'awaaaaaaaaaaawaa', 'aaaaaaaaaaaaaaaa', 'aaaakaaaaaaakaaa',
        'aaaaaaaaaaaaaaaa', 'aaawaaaaaaaawaaa', 'aaaaaaaaaaaaaaaa', 'aaaaaaaaaaaaaaaa'])
    T('MONOLITH_ROCK', [
        'aaaaaaaaaaaaaaaa', 'aakaaaaaaaakaaaa', 'aaaaaaaaaaaaaaaa', 'aaaaaawaaaaaaawa',
        'aaaaaaaaaaaaaaaa', 'aakaaaaaaaakaaaa', 'aaawaaaaaaaaawaa', 'aaaaaaaaaaaaaaaa',
        'aaaaaaaaaaaaaaaa', 'aaaaakaaaaaakaaa', 'aaaaaaaaaaaaaaaa', 'aawaaaaaaaaaawaa',
        'aaaaaaaaaaaaaaaa', 'aaaakaaaaaaakaaa', 'aaaaaaaaaaaaaaaa', 'aaaaaaaaaaaaaaaa'])
    T('MONOLITH_STAIR', [
        'aaaaaaaaaaaaaaaa', 'aaawwaaaaaaaaaaa', 'aaaawwaaaaaaaaaa', 'aaaaawwaaaaaaaaa',
        'aaaaaawwaaaaaaaa', 'aaaaaaawwaaaaaaa', 'aaaaaaaawwaaaaaa', 'aaaaaaaaawwaaaaa',
        'aaaaaaaaaawwaaaa', 'aaaaaaaaaaawwaaa', 'aaaaaaaaaaaawwaa', 'aaaaaaaaaaaaawwa',
        'aaaaaaaaaaaaaawa', 'aaaaaaaaaaaaawwa', 'aaaaaaaaaaaawwaa', 'aaaaaaaaaaawwaaa'])
    T('MONOLITH_BASE', [
        'aaaaaaaaaaaaaaaa', 'aakaaaaaaaakaaaa', 'aaaaaaaaaaaaaaaa', 'aawaaaaaaaawaaaa',
        'aaaaaaaaaaaaaaaa', 'aakaaaaaaaakaaaa', 'aaaaaaaaaaaaaaaa', 'awaaaaaaaaaawaaa',
        'bbbbbbbbbbbbbbbb', 'cccccccccccccccc', 'bbbbbbbbbbbbbbbb', 'ccbbbbbbbbbbbbcc',
        'bbbbbbccbbbbbbbb', 'bbccbbbbbbbbbbbb', 'bbbbbbbbbbccbbbb', 'cccccccccccccccc'])
    T('TERRACE', [
        'gggggggggggggggg', 'ggggaaaaaaaagggg', 'gggaaaBBBBaaaagg', 'ggaaBBaaaaBBaagg',
        'ggaBBaaggggaaBBg', 'ggaBaaggggggaaBg', 'ggaaaggggggggaag', 'ggaggggggggggagg',
        'ggaggggggggggagg', 'ggaaggggggggaagg', 'ggaaaggggggaaagg', 'ggaBaaggggaaBagg',
        'ggaBBaagggaaBBag', 'ggaaBBaaaaBBaagg', 'gggaaaBBBBaaaagg', 'ggggaaaaaaaaaggg'])
    T('CHURCH', [
        'bbbbbbwwwwwwbbbb', 'bbbbbwwwwwwwwbbb', 'bbbbbwwawwawwbbb', 'bbbbwwwawwawwwwb',
        'bbbbwwaawaawaawb', 'bbbbwwwwwwwwwwwb', 'bbbbwwannwwannwb', 'bbbbwwannwwannwb',
        'bbbbwwannwwannwb', 'bbbbwwwwwwwwwwwb', 'bbbbwwawwwwwawwb', 'bbbbbwwwyywwwbbb',
        'bbbbbwwwyywwwbbb', 'bbbbbbwwyywwbbbb', 'bbbbbbbwwwbbbbbb', 'bbbbbbbbbbbbbbbb'])
    T('SNOW_PEAK', [
        'bbbbbbbbbbbbbbbb', 'bbbbbbbbcbbbbbbb', 'bbbbbbbbbbbbbbbb', 'bbbbbwwbbbbbbbbb',
        'bbbbwwwwbbbbbbbb', 'bbbwwaawwbbbbbbb', 'bbwwaaaawwbbbbbb', 'bbwaaaawwwbbbbbb',
        'bwaaaaawwwaaabbb', 'bwaaaawwwaaaabbb', 'waaaawwwaaaaaaab', 'waaawwwaaaaaaaab',
        'aaawwwaaaaaaaaab', 'aawwwaaaaaaaaaab', 'awwwaaaaaaaaaaab', 'wwaaaaaaaaaaaaab'])

    # procedural motifs
    ctile16('BRIDGE', draw_bridge)
    ctile16('TERRACE_STEP', draw_terrace_step)
    ctile16('VOLCANO', draw_volcano)
    ctile16('PALM_CROWN', draw_palm_crown)
    ctile16('PALM_TRUNK', draw_palm_trunk)
    ctile16('GORGE', draw_gorge)


def draw_bridge(c):
    grass_fill(c)
    c.rect(0, 4, 15, 7, GRAY)
    c.rect(0, 4, 15, 4, CREAM)
    c.rect(0, 7, 15, 7, BROWN)
    c.rect(1, 8, 3, 15, GRAY)
    c.rect(12, 8, 14, 15, GRAY)
    c.rect(3, 8, 3, 15, CREAM)
    c.rect(12, 8, 12, 15, CREAM)
    c.rect(4, 9, 11, 15, NAVY)
    c.rect(5, 11, 10, 15, BLUE)
    c.rect(6, 12, 9, 15, CYAN)
    for x in range(1, 15):
        c.set(x, 6, GRAY if x % 2 else CREAM)


def draw_terrace_step(c):
    grass_fill(c)
    c.rect(2, 1, 13, 3, GRAY)
    c.rect(3, 1, 12, 1, CREAM)
    c.rect(1, 4, 14, 6, BROWN)
    c.rect(2, 4, 13, 4, GRAY)
    c.rect(2, 7, 13, 9, GRAY)
    c.rect(3, 7, 12, 7, CREAM)
    c.rect(1, 10, 14, 12, BROWN)
    c.rect(2, 10, 13, 10, GRAY)
    c.rect(3, 13, 12, 14, GRAY)
    c.rect(4, 13, 11, 13, CREAM)


def draw_volcano(c):
    for y in range(16):
        for x in range(16):
            c.px[y][x] = BLUE
            if (x * 3 + y * 5) % 13 == 0:
                c.px[y][x] = CYAN
            if (x + y * 2) % 7 == 0 and y % 3 == 0:
                c.px[y][x] = CYAN
    c.poly([(7, 4), (8, 4), (14, 15), (1, 15)], BROWN)
    c.poly([(8, 4), (11, 9), (15, 15), (8, 15)], RED)
    c.poly([(7, 4), (8, 4), (9, 8), (6, 8)], CREAM)
    c.poly([(7, 4), (8, 4), (8, 8), (7, 8)], GRAY)
    c.line(4, 14, 7, 8, NAVY, 1)
    c.line(9, 9, 12, 14, NAVY, 1)
    c.set(4, 11, GOLD)
    c.set(11, 12, GOLD)
    c.set(6, 14, GOLD)


def draw_palm_crown(c):
    grass_fill(c)
    c.rect(7, 9, 8, 15, BROWN)
    c.rect(6, 10, 6, 15, INK)
    c.set(8, 9, BROWN)
    for angle, tx, ty, col in [
            (200, 0, 6, LIME), (160, 1, 1, LIME), (110, 6, 0, LIME), (70, 10, 1, LIME),
            (20, 15, 6, GREEN), (340, 14, 11, LIME), (250, 2, 11, GREEN), (290, 13, 2, GREEN)]:
        c.line(7.5, 9, tx, ty, col, 2)
        c.line(tx, ty, (tx + 7.5) / 2, (ty + 9) / 2 + 2, LIME if col == GREEN else GREEN, 1)
    c.rect(6, 8, 9, 9, BROWN)


def draw_palm_trunk(c):
    grass_fill(c)
    c.rect(7, 0, 8, 15, BROWN)
    c.rect(6, 0, 6, 15, INK)
    c.set(9, 1, BROWN)
    c.set(9, 6, BROWN)
    c.set(9, 11, BROWN)
    c.rect(7, 3, 8, 3, GOLD)
    c.rect(7, 8, 8, 8, GOLD)
    c.rect(7, 13, 8, 13, GOLD)


def draw_gorge(c):
    for y in range(16):
        for x in range(16):
            v = (x * 5 + y * 11) % 17
            col = BROWN if v % 3 else RED
            if v in (0, 1):
                col = NAVY
            if v == 7:
                col = ORANGE
            c.px[y][x] = col
    for y in range(16):
        off = (0, 1, 1, 0, 0, 1, 1, 0)[y % 8]
        for x in range(6, 10):
            col = BLUE
            if x in (7, 8):
                col = CYAN
            if (x + y) % 5 == 0:
                col = CREAM
            c.px[y][min(15, x + off)] = col
        c.set(min(15, 6 + off), y, BLUE)
        c.set(min(15, 9 + off), y, NAVY)


# ---------------------------------------------------------------------------
# The ten 8x8 destination boards.
# ---------------------------------------------------------------------------
LEVELS = {
    1: [  # Cano Cristales - rainbow river
        ['SKY_A', 'SKY_CLOUD', 'SKY_A', 'SKY_A', 'SKY_B', 'SKY_SUN', 'SKY_A', 'SKY_B'],
        ['SKY_B', 'SKY_A', 'SKY_BIRD', 'SKY_A', 'SKY_CLOUD', 'SKY_A', 'SKY_BIRD', 'SKY_A'],
        ['HILL_GREEN', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN'],
        ['GRASS_A', 'GRASS_B', 'GRASS_A', 'RIVER_A', 'RIVER_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_B'],
        ['GRASS_B', 'GRASS_A', 'RIVER_A', 'RIVER_B', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A'],
        ['GRASS_FLOWER', 'RIVER_A', 'RIVER_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B', 'GRASS_A'],
        ['RIVER_A', 'RIVER_B', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER'],
        ['RIVER_B', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_B'],
    ],
    2: [  # Piedra del Penol - monolith over the reservoir
        ['SKY_A', 'SKY_CLOUD', 'SKY_A', 'SKY_BIRD', 'SKY_A', 'SKY_SUN', 'SKY_CLOUD', 'SKY_A'],
        ['SKY_B', 'SKY_A', 'MONOLITH_TOP', 'MONOLITH_TOP', 'MONOLITH_TOP', 'MONOLITH_TOP', 'SKY_BIRD', 'SKY_B'],
        ['HILL_GREEN', 'HILL_DARK', 'MONOLITH_ROCK', 'MONOLITH_STAIR', 'MONOLITH_ROCK', 'MONOLITH_STAIR', 'SKY_A', 'HILL_DARK'],
        ['WATER_SEA', 'WATER_SEA', 'MONOLITH_STAIR', 'MONOLITH_ROCK', 'MONOLITH_ROCK', 'MONOLITH_ROCK', 'HILL_GREEN', 'WATER_SEA'],
        ['WATER_TURQ', 'WATER_SEA', 'MONOLITH_BASE', 'MONOLITH_BASE', 'MONOLITH_BASE', 'MONOLITH_BASE', 'WATER_SEA', 'WATER_TURQ'],
        ['WATER_SEA', 'WATER_TURQ', 'WATER_SEA', 'WATER_TURQ', 'WATER_SEA', 'WATER_SEA', 'WATER_DEEP', 'WATER_SEA'],
        ['WATER_DEEP', 'WATER_SEA', 'WATER_TURQ', 'WATER_SEA', 'WATER_DEEP', 'LAGOON', 'WATER_SEA', 'WATER_TURQ'],
        ['WATER_SEA', 'LAGOON', 'WATER_DEEP', 'WATER_TURQ', 'WATER_SEA', 'WATER_DEEP', 'LAGOON', 'WATER_SEA'],
    ],
    3: [  # Valle de Cocora - wax palms in the mist
        ['SKY_A', 'SKY_B', 'SKY_CLOUD', 'SKY_A', 'MIST', 'SKY_A', 'SKY_CLOUD', 'SKY_A'],
        ['SKY_B', 'MIST', 'SKY_A', 'MIST', 'SKY_B', 'MIST', 'SKY_A', 'SKY_BIRD'],
        ['HILL_GREEN', 'HILL_DARK', 'MIST', 'HILL_GREEN', 'HILL_DARK', 'MIST', 'HILL_GREEN', 'HILL_DARK'],
        ['GRASS_A', 'GRASS_B', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B', 'GRASS_A', 'GRASS_B', 'GRASS_A'],
        ['GRASS_B', 'PALM_CROWN', 'GRASS_A', 'GRASS_B', 'PALM_CROWN', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B'],
        ['GRASS_FLOWER', 'PALM_TRUNK', 'GRASS_B', 'GRASS_A', 'PALM_TRUNK', 'GRASS_B', 'GRASS_A', 'GRASS_FLOWER'],
        ['GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_B', 'GRASS_A'],
        ['GRASS_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_B', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A'],
    ],
    4: [  # Cartagena - walled city at sunset
        ['SKY_SUNSET', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET', 'SKY_SUNSET', 'SKY_SUNSET'],
        ['SKY_SUNSET', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET', 'SKY_SUNSET', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET_CLOUD', 'SKY_SUNSET'],
        ['SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON', 'SEA_HORIZON'],
        ['BOUGAINVILLEA', 'WHITE_WALL', 'ROOF', 'COLONIAL_HOUSE', 'ROOF', 'BALCONY', 'COLONIAL_HOUSE', 'ROOF'],
        ['BALCONY', 'WHITE_WINDOW', 'COLONIAL_HOUSE', 'WHITE_WALL', 'WHITE_WINDOW', 'BOUGAINVILLEA', 'BALCONY', 'WHITE_WINDOW'],
        ['STONE_WALL', 'STONE_WALL', 'STONE_STEPS', 'STONE_WALL', 'STONE_STEPS', 'STONE_WALL', 'STONE_STEPS', 'STONE_WALL'],
        ['COBBLE', 'STONE_STEPS', 'COBBLE', 'STONE_STEPS', 'STONE_STEPS', 'COBBLE', 'COBBLE', 'COBBLE'],
        ['COBBLE', 'STONE_STEPS', 'STONE_STEPS', 'COBBLE', 'COBBLE', 'STONE_STEPS', 'STONE_STEPS', 'COBBLE'],
    ],
    5: [  # Tatacoa desert at night
        ['SKY_STARS', 'SKY_NIGHT', 'SKY_MOON', 'SKY_STARS', 'SKY_NIGHT', 'SKY_NIGHT', 'SKY_NIGHT', 'SKY_STARS'],
        ['SKY_NIGHT', 'SKY_NIGHT', 'SKY_NIGHT', 'SKY_NIGHT', 'SKY_STARS', 'SKY_STARS', 'SKY_NIGHT', 'SKY_NIGHT'],
        ['SKY_NIGHT', 'SKY_STARS', 'SKY_NIGHT', 'SKY_STARS2', 'SKY_NIGHT', 'SKY_STARS', 'SKY_NIGHT', 'SKY_STARS'],
        ['DESERT_DARK', 'DESERT_A', 'DESERT_B', 'DESERT_DARK', 'DESERT_A', 'DESERT_DARK', 'DESERT_B', 'DESERT_A'],
        ['DESERT_A', 'DESERT_DARK', 'DESERT_B', 'CACTUS', 'DESERT_A', 'DESERT_B', 'DESERT_DARK', 'CACTUS'],
        ['DESERT_B', 'CACTUS', 'DESERT_A', 'DESERT_B', 'DESERT_DARK', 'DESERT_A', 'DESERT_B', 'DESERT_DARK'],
        ['DESERT_A', 'DESERT_B', 'DESERT_DARK', 'DESERT_A', 'CACTUS', 'DESERT_B', 'DESERT_A', 'DESERT_B'],
        ['DESERT_DARK', 'DESERT_B', 'CACTUS', 'DESERT_B', 'DESERT_A', 'DESERT_DARK', 'DESERT_B', 'DESERT_A'],
    ],
    6: [  # Ciudad Perdida - tayrona terraces and waterfall
        ['SKY_A', 'MIST', 'SKY_B', 'HILL_DARK', 'HILL_DARK', 'MIST', 'SKY_A', 'SKY_B'],
        ['MIST', 'HILL_DARK', 'JUNGLE_DARK', 'HILL_DARK', 'JUNGLE_DARK', 'HILL_DARK', 'MIST', 'SKY_A'],
        ['HILL_DARK', 'JUNGLE_DARK', 'TERRACE', 'TERRACE_STEP', 'TERRACE', 'WATERFALL', 'HILL_DARK', 'MIST'],
        ['JUNGLE_DARK', 'TERRACE_STEP', 'TERRACE', 'TERRACE_STEP', 'TERRACE', 'WATERFALL', 'JUNGLE_DARK', 'MIST'],
        ['GRASS_DARK', 'TERRACE', 'TERRACE_STEP', 'TERRACE', 'TERRACE_STEP', 'WATERFALL', 'GRASS_DARK', 'JUNGLE_DARK'],
        ['GRASS_DARK', 'GRASS_A', 'TERRACE_STEP', 'GRASS_B', 'GRASS_DARK', 'WATERFALL', 'GRASS_DARK', 'GRASS_A'],
        ['GRASS_A', 'GRASS_B', 'GRASS_DARK', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_DARK', 'GRASS_B', 'GRASS_A'],
        ['GRASS_B', 'GRASS_DARK', 'GRASS_A', 'GRASS_B', 'GRASS_FLOWER', 'GRASS_A', 'GRASS_DARK', 'GRASS_B'],
    ],
    7: [  # Las Lajas - gothic basilica over the gorge
        ['SKY_A', 'MIST', 'SKY_CLOUD', 'SKY_A', 'SKY_B', 'SKY_CLOUD', 'MIST', 'SKY_A'],
        ['SKY_B', 'MIST', 'SKY_A', 'CHURCH_SPIRE', 'SKY_A', 'MIST', 'SKY_B', 'SKY_BIRD'],
        ['MIST', 'HILL_GREEN', 'CHURCH', 'CHURCH', 'HILL_GREEN', 'MIST', 'HILL_GREEN', 'HILL_DARK'],
        ['HILL_DARK', 'HILL_GREEN', 'WHITE_WALL', 'CHURCH', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN', 'HILL_DARK'],
        ['HILL_GREEN', 'BRIDGE', 'BRIDGE', 'BRIDGE', 'BRIDGE', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN'],
        ['GORGE', 'GORGE', 'GORGE', 'GORGE', 'GORGE', 'GORGE', 'GORGE', 'GORGE'],
        ['GORGE', 'WATERFALL', 'GORGE', 'GORGE', 'WATERFALL', 'GORGE', 'GORGE', 'WATERFALL'],
        ['GORGE', 'GORGE', 'GORGE', 'WATERFALL', 'GORGE', 'GORGE', 'GORGE', 'WATERFALL'],
    ],
    8: [  # Punta Gallinas - dunes meeting the Caribbean
        ['SKY_A', 'SKY_B', 'SKY_SUN', 'SKY_A', 'SKY_CLOUD', 'SKY_A', 'SKY_B', 'SKY_A'],
        ['SKY_B', 'SKY_CLOUD', 'SKY_A', 'SKY_B', 'SKY_A', 'SKY_B', 'SKY_CLOUD', 'SKY_B'],
        ['DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON', 'DUNE_HORIZON'],
        ['DUNE_CREST', 'SAND_A', 'SAND_B', 'DUNE_CREST', 'SAND_A', 'SAND_B', 'DUNE_CREST', 'SAND_B'],
        ['SAND_B', 'DUNE_CREST', 'SAND_A', 'SAND_B', 'SAND_A', 'SAND_A', 'SAND_B', 'SAND_A'],
        ['SEA_HORIZON', 'LAGOON', 'WATER_TURQ', 'WATER_SEA', 'LAGOON', 'WATER_TURQ', 'WATER_SEA', 'WATER_DEEP'],
        ['WATER_TURQ', 'WATER_SEA', 'LAGOON', 'WATER_DEEP', 'WATER_TURQ', 'WATER_SEA', 'WATER_DEEP', 'LAGOON'],
        ['WATER_SEA', 'WATER_DEEP', 'WATER_TURQ', 'LAGOON', 'WATER_SEA', 'WATER_TURQ', 'WATER_TURQ', 'WATER_SEA'],
    ],
    9: [  # Nevado del Ruiz - volcano at dawn
        ['SKY_A', 'VOLCANO_SMOKE', 'SKY_A', 'SKY_B', 'SKY_CLOUD', 'SKY_A', 'VOLCANO_SMOKE', 'SKY_A'],
        ['SKY_B', 'SKY_A', 'SKY_CLOUD', 'SKY_B', 'VOLCANO_SMOKE', 'SKY_A', 'SKY_B', 'SKY_A'],
        ['SNOW_PEAK', 'SNOW_PEAK', 'SNOW_PEAK', 'VOLCANO', 'VOLCANO', 'SNOW_PEAK', 'SNOW_PEAK', 'SNOW_PEAK'],
        ['HILL_DARK', 'MIST', 'HILL_GREEN', 'VOLCANO', 'VOLCANO', 'MIST', 'HILL_DARK', 'HILL_GREEN'],
        ['HILL_GREEN', 'HILL_DARK', 'GRASS_A', 'GRASS_B', 'HILL_GREEN', 'GRASS_A', 'HILL_DARK', 'HILL_GREEN'],
        ['GRASS_A', 'FRAILEJON', 'GRASS_B', 'GRASS_FLOWER', 'FRAILEJON', 'GRASS_A', 'GRASS_B', 'FRAILEJON'],
        ['GRASS_B', 'GRASS_A', 'FRAILEJON', 'GRASS_B', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B', 'GRASS_A'],
        ['GRASS_A', 'GRASS_FLOWER', 'GRASS_B', 'FRAILEJON', 'GRASS_B', 'GRASS_A', 'GRASS_FLOWER', 'GRASS_B'],
    ],
    10: [  # Barichara - colonial streets and cathedral
        ['SKY_A', 'SKY_CLOUD', 'SKY_B', 'SKY_SUN', 'SKY_A', 'SKY_BIRD', 'SKY_B', 'SKY_A'],
        ['SKY_B', 'SKY_A', 'SKY_BIRD', 'SKY_A', 'SKY_CLOUD', 'SKY_A', 'SKY_B', 'SKY_CLOUD'],
        ['HILL_GREEN', 'HILL_DARK', 'HILL_GREEN', 'HILL_DARK', 'HILL_GREEN', 'CHURCH_SPIRE', 'HILL_GREEN', 'HILL_DARK'],
        ['ROOF', 'WHITE_WALL', 'COLONIAL_HOUSE', 'ROOF', 'WHITE_WINDOW', 'ROOF', 'COLONIAL_HOUSE', 'WHITE_WALL'],
        ['WHITE_WINDOW', 'BALCONY', 'ROOF', 'WHITE_WALL', 'BOUGAINVILLEA', 'COLONIAL_HOUSE', 'WHITE_WALL', 'WHITE_WINDOW'],
        ['STONE_WALL', 'STONE_STEPS', 'COBBLE', 'COBBLE', 'COBBLE', 'COBBLE', 'STONE_STEPS', 'STONE_WALL'],
        ['COBBLE', 'COBBLE', 'COBBLE', 'STONE_WALL', 'COBBLE', 'COBBLE', 'COBBLE', 'COBBLE'],
        ['STONE_STEPS', 'COBBLE', 'COBBLE', 'COBBLE', 'STONE_WALL', 'COBBLE', 'COBBLE', 'STONE_STEPS'],
    ],
}

# Extra aliases used only by level data above.
_ALIASES = {
    'VOLCANO_SMOKE': ('smoke', 'sky_top', 'sky_bot', 'sky_bot2'),
    'FRAILEJON': ('grass_a', 'frail', 'grass_b', 'grass_b'),
    'CLOUD': None,
}


def _build_aliases():
    # Tiles declared as (stamp, stamp, stamp, stamp) tuples rather than art.
    for name, quad_ in _ALIASES.items():
        if quad_ is not None and name not in TILES:
            TILES[name] = quad_


def render_level(level):
    """Compose destination ``level`` (1..10) as a 128x128 palette-index grid."""
    grid = [[0] * 128 for _ in range(128)]
    rows = LEVELS[level]
    for ty in range(8):
        for tx in range(8):
            tile = TILES[rows[ty][tx]]
            for q, sn in enumerate(tile):
                qy, qx = (q // 2) * 8, (q % 2) * 8
                for y in range(8):
                    row = grid[ty * 16 + qy + y]
                    src = STAMPS[sn][y]
                    for x in range(8):
                        row[tx * 16 + qx + x] = src[x]
    return grid


def upscale_192(grid):
    """Nearest-neighbour 128 -> 192 (each 16px tile becomes 24px)."""
    return [[grid[y * 2 // 3][x * 2 // 3] for x in range(192)] for y in range(192)]


build_stamps()
build_tiles()
_build_aliases()
LEVEL_GRIDS_128 = [render_level(n) for n in range(1, 11)]
LANDSCAPE_FUNCS = [lambda g=g: upscale_192(g) for g in LEVEL_GRIDS_128]
