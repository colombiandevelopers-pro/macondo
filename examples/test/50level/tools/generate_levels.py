"""Generate the 50 Tiled maps (5 worlds x 10 stages) for Sir Whiskers.

Two sets are written:

* levels/       40x15 cells (640 px).  Every native 8-bit export limits a map
                to 40x15 cells of 16 px, so each stage is a dense SMB1-style
                course inside that window: start area, obstacles, enemies,
                ? blocks, pits, a final staircase, the flagpole (column 32)
                and the castle door (column 36).
* levels_wide/  180-250 x 15 cells (2880-4000 px, 11-16 screens), as long as
                a Super Mario Bros. stage (see wide_width).
                Only the desktop build (MACONDO_DESKTOP, SW_WIDE in
                config/constants.maco) uses them.  The flagpole is always at
                column W - 8 and the door at column W - 4.

Rows 0..2 hold invisible solid "marker" tiles.  The game script reads them
with map_solid_at() as a 3-bit code per column (row0 = bit0, row1 = bit1,
row2 = bit2), which works the same on NES, SNES, Game Boy and NGPC:
  1 Mouse (goomba)   2 Armadillo (koopa)   3 Beetle (fireproof)
  4 ? blocks in this column give a coin
  5 ? blocks in this column give a power-up (Royal Milk / Solar Gem)
  6 Owl (hopping flier)   7 Mecha-Rat King (boss)
The player can never reach rows 0..2 and the script ignores them for
collisions.

Run: python examples/test/50level/tools/generate_levels.py
"""
from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
H = 15
NARROW_W = 40


def mid_width(level: int) -> int:
    """Columns of a mid-tier console stage (96..120).  Must match set_level_cols."""
    if level == 1:
        return 112
    return 96 + ((level * 5) & 3) * 8


def wide_width(level: int) -> int:
    """Columns of a desktop stage.  Must match set_level_cols (level.maco).

    SMB1 stages are 180-270 columns; the desktop overlay and the 8-bit tile
    keys stop at 255 columns, so the widths go from 180 to 250.  1-1 keeps the
    212 columns of the original."""
    if level == 1:
        return 212
    return 180 + ((level * 7) & 7) * 10

(GROUND, BRICK, QBLOCK, USED, HARD, PIPE_TL, PIPE_TR, PIPE_L, PIPE_R, TREETOP,
 TRUNK, BUSH, CLOUD, POLE, POLE_TOP, CASTLE, CASTLE_TOP, DOOR, DOOR_TOP, LAVA,
 MARKER, HILL) = range(1, 23)
GOOMBA, KOOPA, BEETLE, Q_COIN, Q_POWER, OWL, BOSS = range(1, 8)

# Stage themes 1..10 inside every world.
THEMES = {1: "over", 2: "under", 3: "athletic", 4: "over", 5: "castle",
          6: "over", 7: "under", 8: "athletic", 9: "over", 10: "castle"}
NAMES = {"over": "Campo", "under": "Catacumbas", "athletic": "Copas",
         "castle": "Castillo"}


class Level:
    def __init__(self, level: int, width: int = NARROW_W):
        self.level = level
        self.W = width
        self.pole_col = width - 8
        self.door_col = width - 4
        self.world = (level - 1) // 10 + 1
        self.stage = (level - 1) % 10 + 1
        self.theme = THEMES[self.stage]
        self.rng = random.Random(1985 + level * 7919)
        self.g = [0] * (self.W * H)
        self.codes = [0] * self.W
        self.stair_h = min(4, 2 + (self.world + self.stage) % 3)
        self.limit = self.pole_col - 3 - self.stair_h

    # -- primitives ----------------------------------------------------------
    def set(self, x: int, y: int, gid: int) -> None:
        if 0 <= x < self.W and 0 <= y < H:
            self.g[y * self.W + x] = gid

    def get(self, x: int, y: int) -> int:
        return self.g[y * self.W + x] if 0 <= x < self.W and 0 <= y < H else 0

    def ground(self, x0: int, x1: int, gid: int = GROUND) -> None:
        for x in range(x0, x1 + 1):
            self.set(x, 13, gid)
            self.set(x, 14, gid)

    def pit(self, x0: int, x1: int) -> None:
        for x in range(x0, x1 + 1):
            self.set(x, 13, 0)
            self.set(x, 14, LAVA if self.theme == "castle" else 0)

    def pipe(self, x: int, h: int) -> None:
        top = 13 - h
        self.set(x, top, PIPE_TL)
        self.set(x + 1, top, PIPE_TR)
        for y in range(top + 1, 13):
            self.set(x, y, PIPE_L)
            self.set(x + 1, y, PIPE_R)

    def stairs(self, x: int, h: int, up: bool = True) -> None:
        for i in range(h):
            height = i + 1 if up else h - i
            for y in range(13 - height, 13):
                self.set(x + i, y, HARD)

    def row(self, x: int, y: int, pattern: str) -> None:
        for i, ch in enumerate(pattern):
            if ch == "B":
                self.set(x + i, y, BRICK)
            elif ch in "?!":
                self.set(x + i, y, QBLOCK)
                self.code(x + i, Q_POWER if ch == "!" else Q_COIN)
            elif ch == "H":
                self.set(x + i, y, HARD)

    def code(self, x: int, value: int) -> None:
        if 0 <= x < self.W:
            self.codes[x] = value

    def enemy(self, x: int, kind: int) -> None:
        """Place an enemy marker on the nearest free column."""
        for dx in (0, 1, -1, 2, -2, 3):
            c = x + dx
            if 5 <= c < self.pole_col - 1 and self.codes[c] == 0:
                self.codes[c] = kind
                return

    def treetop(self, x: int, w: int, y: int) -> None:
        for i in range(w):
            self.set(x + i, y, TREETOP)
        mid = x + w // 2
        for yy in range(y + 1, 15):
            if self.get(mid, yy) == 0:
                self.set(mid, yy, TRUNK)

    def walker(self) -> int:
        """Ground enemy for this world (later worlds swap in beetles)."""
        r = self.rng.random()
        if self.world >= 3 and r < 0.25:
            return BEETLE
        if r < 0.35 + 0.05 * self.world:
            return KOOPA
        return GOOMBA

    # -- course pieces -------------------------------------------------------
    def decor(self) -> None:
        for x in range(0, self.W, 7 + self.rng.randrange(3)):
            y = 3 + self.rng.randrange(3)
            if self.theme in ("over", "athletic"):
                self.set(x, y, CLOUD)
        if self.theme == "over":
            for x in range(1, self.pole_col - 2, 9):
                if self.get(x, 13) == GROUND and self.get(x, 12) == 0:
                    self.set(x, 12, HILL if (x // 9) % 2 else BUSH)

    def finale(self) -> None:
        """Staircase, flagpole, castle with door (shared by every stage)."""
        castle = self.theme == "castle"
        self.ground(self.limit, self.W - 1, HARD if castle else GROUND)
        if not castle:
            h = self.stair_h
            self.stairs(self.pole_col - 1 - h, h, True)
            self.set(self.pole_col, 3, POLE_TOP)
            for y in range(4, 12):
                self.set(self.pole_col, y, POLE)
            self.set(self.pole_col, 12, HARD)
        for x in range(self.W - 6, self.W - 1):
            self.set(x, 9, CASTLE_TOP)
            for y in range(10, 13):
                self.set(x, y, CASTLE)
        self.set(self.door_col, 11, DOOR_TOP)
        self.set(self.door_col, 12, DOOR)

    def build_1_1(self) -> None:
        self.ground(0, 39)
        self.row(6, 9, "?")
        self.row(9, 9, "B!B?B")
        self.row(11, 6, "?")
        self.enemy(12, GOOMBA)
        self.pipe(15, 2)
        self.pipe(19, 3)
        self.enemy(21, GOOMBA)
        self.enemy(22, GOOMBA)
        self.finale()
        self.pit(23, 24)
        self.enemy(26, KOOPA)

    def build_1_1_wide(self) -> None:
        """Long 1-1 with the rhythm of the SMB1 original (212 columns there)."""
        self.ground(0, self.W - 1)
        # First blocks, the first mouse and the four pipes.
        self.row(16, 9, "?")
        self.row(20, 9, "B!B?B")
        self.row(22, 6, "?")
        self.enemy(22, GOOMBA)
        self.pipe(28, 2)
        self.pipe(38, 3)
        self.enemy(41, GOOMBA)
        self.pipe(46, 4)
        self.enemy(51, GOOMBA)
        self.enemy(53, GOOMBA)
        self.pipe(57, 4)
        # First pit, then the long brick bridge overhead.
        self.pit(69, 70)
        self.row(77, 9, "B!B")
        self.row(80, 6, "BBBBBBBB")
        self.enemy(81, GOOMBA)
        self.enemy(83, GOOMBA)
        self.pit(86, 88)
        self.row(91, 6, "BBB?")
        self.row(94, 9, "B")
        self.enemy(97, GOOMBA)
        self.enemy(99, GOOMBA)
        self.row(100, 9, "BB")
        self.row(106, 9, "?")
        self.row(109, 9, "?")
        self.row(109, 6, "!")
        self.row(112, 9, "?")
        self.enemy(108, KOOPA)
        self.row(118, 9, "B")
        self.row(121, 6, "BBB")
        self.enemy(114, GOOMBA)
        self.enemy(116, GOOMBA)
        self.row(128, 6, "B??B")
        self.row(129, 9, "BB")
        self.enemy(124, GOOMBA)
        self.enemy(126, GOOMBA)
        # Twin staircases with a pit between the second pair.
        self.stairs(134, 4, True)
        self.stairs(140, 4, False)
        self.enemy(131, GOOMBA)
        self.stairs(148, 4, True)
        self.ground(152, 152, GROUND)
        for y in range(9, 13):
            self.set(152, y, HARD)
        self.pit(153, 154)
        self.stairs(155, 4, False)
        self.pipe(163, 2)
        self.row(168, 9, "BB?B")
        self.enemy(172, GOOMBA)
        self.enemy(174, GOOMBA)
        self.pipe(179, 2)
        self.finale()

    def build_over(self) -> None:
        self.ground(0, self.W - 1)
        x = 5
        while x < self.limit - 2:
            piece = self.rng.choice(["blocks", "pipe", "pit", "blocks", "stairs", "flat"])
            if piece == "blocks":
                n = self.rng.randrange(3, 6)
                pat = "".join(self.rng.choice("BB?") for _ in range(n))
                if "!" not in pat and self.rng.random() < 0.6:
                    i = self.rng.randrange(n)
                    pat = pat[:i] + "!" + pat[i + 1:]
                self.row(x, 9, pat)
                if self.rng.random() < 0.4:
                    self.row(x + 1, 6, "?" if self.rng.random() < 0.5 else "B?B"[:max(1, n - 2)])
                self.enemy(x + n // 2, self.walker())
                x += n + 1
            elif piece == "pipe":
                h = self.rng.randrange(2, 4 + (1 if self.world >= 2 else 0))
                self.pipe(x, h)
                self.enemy(x + 3, self.walker())
                x += 5
            elif piece == "pit":
                w = 2 + (1 if self.world >= 3 and self.rng.random() < 0.5 else 0)
                self.pit(x, x + w - 1)
                x += w + 2
                if self.rng.random() < 0.3 + 0.1 * self.world:
                    self.enemy(x - 1, self.walker())
            elif piece == "stairs":
                h = self.rng.randrange(2, 4)
                self.stairs(x, h, True)
                self.stairs(x + h + 1, h, False)
                x += 2 * h + 2
                self.enemy(x - 1, self.walker())
            else:
                self.enemy(x + 1, self.walker())
                if self.world >= 2:
                    self.enemy(x + 2, OWL if self.rng.random() < 0.4 else self.walker())
                x += 4
        self.finale()

    def build_under(self) -> None:
        self.ground(0, self.W - 1)
        for x in range(4, self.pole_col - 1):
            self.set(x, 6, BRICK)
        x = 6
        while x < self.limit - 2:
            piece = self.rng.choice(["column", "blocks", "pipe", "pit", "blocks"])
            if piece == "column":
                h = self.rng.randrange(2, 4)
                for y in range(13 - h, 13):
                    self.set(x, y, BRICK)
                    self.set(x + 1, y, BRICK)
                self.enemy(x + 3, self.walker())
                x += 5
            elif piece == "blocks":
                n = self.rng.randrange(3, 6)
                pat = "".join(self.rng.choice("BBB?") for _ in range(n))
                if self.rng.random() < 0.5:
                    pat = pat[:1] + "!" + pat[2:]
                self.row(x, 9, pat)
                self.enemy(x + 1, self.walker())
                x += n + 1
            elif piece == "pipe":
                self.pipe(x, self.rng.randrange(2, 4))
                x += 4
            else:
                self.pit(x, x + 1)
                x += 5
        self.finale()
        for x in range(self.pole_col - 8, self.pole_col - 1):
            self.set(x, 6, BRICK)

    def build_athletic(self) -> None:
        self.ground(0, 5)
        self.pit(6, self.limit - 1)
        x = 7
        heights = [11, 10, 8, 10, 11, 8, 10]
        i = self.rng.randrange(len(heights))
        while x < self.limit - 2:
            w = self.rng.randrange(3, 6)
            y = heights[i % len(heights)]
            i += 1
            if x + w > self.limit - 1:
                w = self.limit - 1 - x
            if w >= 2:
                self.treetop(x, w, y)
                if w >= 3 and self.rng.random() < 0.6:
                    self.enemy(x + w // 2, OWL if self.world >= 2 and self.rng.random() < 0.5 else self.walker())
                if self.rng.random() < 0.3 and y >= 10:
                    self.row(x + 1, 6, "?")
            x += w + 1 + (1 if self.world >= 3 else 0)
        self.finale()

    def build_castle(self) -> None:
        self.ground(0, self.W - 1, HARD)
        for x in range(0, self.pole_col - 1):
            self.set(x, 6, HARD)
        x = 6
        boss = self.stage == 10
        arena = self.pole_col - 14       # 18 on the 40-column maps
        while x < (arena if boss else self.limit - 2):
            piece = self.rng.choice(["lava", "pillar", "blocks", "lava"])
            if piece == "lava":
                w = 2 + (1 if self.world >= 2 else 0)
                self.pit(x, x + w - 1)
                x += w + 2
            elif piece == "pillar":
                h = self.rng.randrange(2, 4)
                for y in range(13 - h, 13):
                    self.set(x, y, HARD)
                self.enemy(x + 2, BEETLE if self.world >= 2 else self.walker())
                x += 4
            else:
                self.row(x, 9, "?" if self.rng.random() < 0.5 else "!")
                self.enemy(x + 2, self.walker())
                x += 4
        self.finale()
        if boss:
            for c in range(arena + 1, arena + 5):
                self.set(c, 13, HARD)
            self.code(arena + 4, BOSS)

    def build(self) -> None:
        if self.level == 1:
            if self.W == NARROW_W:
                self.build_1_1()
            else:
                self.build_1_1_wide()
        else:
            getattr(self, "build_" + self.theme)()
        # keep the spawn area and the area after the pole clean
        for c in range(0, 5):
            if self.codes[c] not in (Q_COIN, Q_POWER):
                self.codes[c] = 0
        if self.theme != "castle":
            self.decor()
        for c, value in enumerate(self.codes):
            for bit in range(3):
                if value & (1 << bit):
                    self.set(c, bit, MARKER)
        self.check()

    def check(self) -> None:
        for x in range(0, 4):
            assert self.get(x, 13) in (GROUND, HARD), f"L{self.level}: start must be solid"
        run = 0
        for x in range(self.W if self.theme != "athletic" else 0):
            run = run + 1 if self.get(x, 13) == 0 else 0
            assert run <= 4, f"L{self.level}: pit too wide at {x}"
        for x in range(self.W):
            for y in (6, 9):
                if self.get(x, y) == TREETOP:
                    raise AssertionError(f"L{self.level}: treetop on block row {y}")

    def tiled(self) -> dict:
        return {
            "type": "map", "version": "1.10", "tiledversion": "1.10",
            "orientation": "orthogonal", "renderorder": "right-down",
            "width": self.W, "height": H, "tilewidth": 16, "tileheight": 16,
            "infinite": False,
            "properties": [
                {"name": "snes_unscaled", "type": "bool", "value": True},
                {"name": "stage", "type": "string",
                 "value": f"{self.world}-{self.stage} {NAMES[self.theme]}"},
            ],
            "tilesets": [{"firstgid": 1, "source": "../../assets/tilesets/tileset_master.tsj"}],
            "layers": [{"type": "tilelayer", "name": "Level", "width": self.W, "height": H,
                        "x": 0, "y": 0, "opacity": 1, "visible": True, "data": self.g}],
            "nextlayerid": 2, "nextobjectid": 1,
        }


def write_set(folder: str, mode: str) -> None:
    for old in (ROOT / folder).rglob("level_*.json"):
        old.unlink()
    for n in range(1, 51):
        if mode == "wide":
            w = wide_width(n)
        elif mode == "mid":
            w = mid_width(n)
        else:
            w = NARROW_W
        lv = Level(n, w)
        lv.build()
        out = ROOT / folder / f"world{lv.world}" / f"level_{n:02d}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(lv.tiled(), separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{folder}: 50 maps written")


def main() -> None:
    write_set("levels", "narrow")
    write_set("levels_mid", "mid")
    write_set("levels_wide", "wide")


if __name__ == "__main__":
    main()
