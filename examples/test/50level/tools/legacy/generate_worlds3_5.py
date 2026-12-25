"""Generate Worlds 3, 4, and 5 (levels 21-50) for Sir Whiskers: Paw Quest.

Single reusable tileset: assets/tilesets/tileset_master.tsj (16 metatiles of 16x16 px).
Every map:
  - Uses `"snes_unscaled": true` for crisp pixel-sharp SNES tiles.
  - Guarantees safe solid checkpoint ground at cols 18..20 (x=288..320).
  - Places all playable terrain & flagpole/banner in rows 6..14 (GB/NGPC/SNES/NES parity).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 40, 15

AIR = 0
MEADOW = 1
EARTH = 2
BRICK = 3
SURPRISE = 4
SOLID = 5
TUNNEL_TL = 6
TUNNEL_TR = 7
TUNNEL_BL = 8
TUNNEL_BR = 9
CATACOMB = 10
CLOUD_LEDGE = 11
HAZARD = 12
SHRUB = 13
CLOUD = 14
BANNER_POLE = 15
BANNER_TOP = 16


def new_grid() -> list[int]:
    return [AIR] * (W * H)


def set_tile(g: list[int], x: int, y: int, gid: int) -> None:
    if 0 <= x < W and 0 <= y < H:
        g[y * W + x] = gid


def fill_ground(g: list[int], gaps=None, top=MEADOW, fill=EARTH, hazard=False) -> None:
    gap_set = {x for a, b in (gaps or []) for x in range(a, b + 1)}
    # Safe checkpoint deck at cols 18..20 (x=288..320)
    gap_set.discard(18)
    gap_set.discard(19)
    gap_set.discard(20)
    for x in range(W):
        if x in gap_set:
            if hazard:
                set_tile(g, x, 14, HAZARD)
        else:
            set_tile(g, x, 13, top)
            set_tile(g, x, 14, fill)


def add_ceiling(g: list[int], rows: int = 2, arch_every: int = 6) -> None:
    for y in range(rows):
        for x in range(W):
            set_tile(g, x, y, CATACOMB)
    for x in range(0, W, arch_every):
        if rows < 5:
            set_tile(g, x, rows, CATACOMB)


def add_tunnel(g: list[int], x: int, height: int = 2) -> None:
    top_y = 13 - height
    set_tile(g, x, top_y, TUNNEL_TL)
    set_tile(g, x + 1, top_y, TUNNEL_TR)
    for y in range(top_y + 1, 13):
        set_tile(g, x, y, TUNNEL_BL)
        set_tile(g, x + 1, y, TUNNEL_BR)


def add_stair(g: list[int], sx: int, height: int, ascending: bool = True, gid: int = SOLID) -> None:
    for step in range(height):
        h = (step + 1) if ascending else (height - step)
        for y in range(13 - h, 13):
            set_tile(g, sx + step, y, gid)


def add_banner(g: list[int], x: int = 37) -> None:
    set_tile(g, x, 7, BANNER_TOP)
    for y in range(8, 12):
        set_tile(g, x, y, BANNER_POLE)
    set_tile(g, x, 12, SOLID)


def add_row(g: list[int], y: int, sx: int, pattern: list[int]) -> None:
    for i, gid in enumerate(pattern):
        set_tile(g, sx + i, y, gid)


def add_clouds(g: list[int], coords: list[tuple[int, int]]) -> None:
    for x, y in coords:
        set_tile(g, x, y, CLOUD)


def build_w3(stage: int) -> list[int]:
    """Mundo 3: Murallas Nocturnas y Cumbres del Viento (3-1..3-10)."""
    g = new_grid()
    fill_ground(g, gaps=[(7, 12), (22, 27)], top=CLOUD_LEDGE, fill=AIR, hazard=False)
    add_clouds(g, [(2, 1), (9, 2), (17, 1), (25, 2), (33, 1)])
    alt = stage % 2
    add_row(g, 11 - alt, 7, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
    add_row(g, 9 + alt, 11, [CLOUD_LEDGE, SURPRISE, CLOUD_LEDGE])
    add_row(g, 10, 14, [SOLID, BRICK, SOLID])
    add_row(g, 11 - alt, 22, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
    add_row(g, 9, 26, [SURPRISE, CLOUD_LEDGE, SURPRISE])
    if stage == 10:
        add_stair(g, 29, 4, True, CATACOMB)
    else:
        add_stair(g, 31, 3 + (stage % 2), True, SOLID)
    add_banner(g)
    return g


def build_w4(stage: int) -> list[int]:
    """Mundo 4: Ruinas del Relojero (4-1..4-10)."""
    g = new_grid()
    g1 = 8 + (stage % 3)
    g2 = 22 + (stage % 3)
    fill_ground(g, gaps=[(g1, g1 + 2), (g2, g2 + 2)], top=CATACOMB, fill=EARTH, hazard=(stage >= 5))
    add_ceiling(g, 1 + (stage % 2), 5 + (stage % 3))
    add_row(g, 10, 6, [SOLID, SURPRISE, SOLID])
    add_row(g, 11, g1, [SOLID, SOLID])
    if stage % 2 == 0:
        add_tunnel(g, 13, 2)
    else:
        add_row(g, 9, 13, [BRICK, SURPRISE, BRICK, SURPRISE])
    add_row(g, 11, g2, [CLOUD_LEDGE, CLOUD_LEDGE])
    add_row(g, 9, 26, [CATACOMB, SURPRISE, CATACOMB])
    add_stair(g, 30, min(5, 3 + (stage // 4)), True, CATACOMB if stage >= 8 else SOLID)
    add_banner(g)
    return g


def build_w5(stage: int) -> list[int]:
    """Mundo 5: Ciudadela Volcánica de Hierro (5-1..5-10)."""
    g = new_grid()
    fill_ground(g, gaps=[(8, 11), (14, 16), (22, 26)], top=CATACOMB, fill=CATACOMB, hazard=True)
    add_ceiling(g, 2 if stage < 7 else 3, 5)
    add_row(g, 11, 8, [SOLID, SOLID])
    add_row(g, 9, 11, [CATACOMB, SURPRISE, CATACOMB])
    add_row(g, 11, 14, [BRICK, BRICK])
    add_row(g, 9, 18, [SURPRISE, SOLID, SURPRISE])
    add_row(g, 11, 22, [SOLID, SOLID, SOLID])
    if stage >= 5:
        add_row(g, 9, 26, [CATACOMB, SURPRISE, CATACOMB])
    add_stair(g, 29, 5 if stage == 10 else 4, True, CATACOMB)
    add_banner(g)
    return g


def write_tiled_map(path: Path, data: list[int], tileset_rel: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "type": "map",
        "version": "1.10",
        "tiledversion": "1.10",
        "orientation": "orthogonal",
        "renderorder": "right-down",
        "width": W,
        "height": H,
        "tilewidth": 16,
        "tileheight": 16,
        "infinite": False,
        "properties": [{"name": "snes_unscaled", "type": "bool", "value": True}],
        "tilesets": [{"firstgid": 1, "source": tileset_rel}],
        "layers": [
            {
                "type": "tilelayer",
                "name": "Level",
                "width": W,
                "height": H,
                "x": 0,
                "y": 0,
                "opacity": 1,
                "visible": True,
                "data": data,
            }
        ],
    }
    path.write_text(json.dumps(payload, separators=(",", ":")) + "\n", encoding="utf-8")


def main() -> None:
    tileset_rel = "../../assets/tilesets/tileset_master.tsj"
    worlds = [
        (3, "world3", build_w3),
        (4, "world4", build_w4),
        (5, "world5", build_w5),
    ]
    total = 0
    for wnum, folder, fn in worlds:
        out_dir = ROOT / "levels" / folder
        for stage in range(1, 11):
            lvl = (wnum - 1) * 10 + stage
            write_tiled_map(out_dir / f"level_{lvl:02d}.json", fn(stage), tileset_rel)
            total += 1
    print(f"Generated {total} maps for Worlds 3, 4, and 5 (levels 21..50).")


if __name__ == "__main__":
    main()
