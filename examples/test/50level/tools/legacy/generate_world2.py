"""Generate World 2 (2-1 to 2-10): Catacumbas y Acueductos de Cristal.

Uses the exact same single reusable master tileset (assets/tilesets/tileset_master.tsj)
with `"snes_unscaled": true` and safe solid ground guaranteed at col 19 (checkpoint x=312).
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


def fill_ground(g: list[int], gaps=None, top=CATACOMB, fill=EARTH, hazard=False) -> None:
    gap_set = {x for a, b in (gaps or []) for x in range(a, b + 1)}
    # Guarantee safe checkpoint ground at col 18..20 (x=288..320)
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


def build_w2(stage: int) -> tuple[str, list[int]]:
    g = new_grid()
    if stage == 1:
        fill_ground(g, gaps=[(11, 12), (24, 25)], top=CATACOMB, fill=EARTH)
        add_ceiling(g, 2, 8)
        add_row(g, 10, 6, [BRICK, SURPRISE, BRICK, BRICK])
        add_tunnel(g, 14, 2)
        add_row(g, 9, 21, [CATACOMB, SURPRISE, CATACOMB, BRICK])
        add_stair(g, 31, 3, True, CATACOMB)
        add_banner(g)
        return "Entrada a las Catacumbas", g
    if stage == 2:
        fill_ground(g, gaps=[(14, 15)], top=CATACOMB, fill=EARTH)
        add_ceiling(g, 2, 6)
        add_row(g, 10, 6, [CATACOMB, BRICK, SURPRISE, BRICK])
        add_row(g, 11, 14, [SOLID, SOLID])
        add_tunnel(g, 22, 2)
        add_row(g, 9, 26, [SURPRISE, BRICK, SURPRISE])
        add_stair(g, 31, 4, True, SOLID)
        add_banner(g)
        return "Galeria de los Ecos", g
    if stage == 3:
        fill_ground(g, gaps=[(8, 12), (22, 26)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 1, 7)
        add_row(g, 11, 8, [SOLID, CLOUD_LEDGE, CLOUD_LEDGE, SOLID])
        add_tunnel(g, 15, 2)
        add_row(g, 10, 22, [CLOUD_LEDGE, SURPRISE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_stair(g, 31, 3, True, CATACOMB)
        add_banner(g)
        return "Acueducto Sumergido I", g
    if stage == 4:
        fill_ground(g, gaps=[(10, 12), (25, 27)], top=CATACOMB, fill=EARTH)
        add_ceiling(g, 2, 5)
        add_row(g, 9, 6, [BRICK, SURPRISE, BRICK, BRICK])
        add_row(g, 11, 14, [BRICK, BRICK, SURPRISE])
        add_row(g, 9, 21, [SURPRISE, BRICK, SURPRISE, BRICK])
        add_stair(g, 31, 3, True, SOLID)
        add_banner(g)
        return "Boveda del Ovillo Verde", g
    if stage == 5:
        fill_ground(g, gaps=[(7, 11), (21, 25)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 1, 6)
        add_row(g, 11, 7, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 13, [BRICK, SURPRISE, BRICK])
        add_row(g, 11, 21, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_tunnel(g, 27, 2)
        add_stair(g, 31, 4, True, CATACOMB)
        add_banner(g)
        return "Pasaje de las Medusas", g
    if stage == 6:
        fill_ground(g, gaps=[(13, 15), (26, 28)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 2, 7)
        add_stair(g, 6, 3, True, CATACOMB)
        add_row(g, 9, 11, [CATACOMB, SURPRISE, CATACOMB])
        add_tunnel(g, 22, 2)
        add_stair(g, 30, 4, True, CATACOMB)
        add_banner(g)
        return "Pozo de Obsidiana", g
    if stage == 7:
        fill_ground(g, gaps=[(8, 13), (22, 27)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 1, 8)
        add_row(g, 11, 8, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 11, [CLOUD_LEDGE, SURPRISE, CLOUD_LEDGE])
        add_row(g, 11, 22, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 25, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_stair(g, 31, 3, True, SOLID)
        add_banner(g)
        return "Puentes del Eco", g
    if stage == 8:
        fill_ground(g, gaps=[(11, 13), (24, 26)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 2, 6)
        add_tunnel(g, 6, 2)
        add_row(g, 10, 10, [SOLID, SURPRISE, SOLID])
        add_tunnel(g, 15, 3)
        add_tunnel(g, 21, 2)
        add_stair(g, 30, 4, True, CATACOMB)
        add_banner(g)
        return "Cisterna Real", g
    if stage == 9:
        fill_ground(g, gaps=[(9, 11), (15, 16), (25, 27)], top=CATACOMB, fill=CATACOMB, hazard=True)
        add_ceiling(g, 2, 5)
        add_row(g, 10, 6, [CATACOMB, BRICK, SURPRISE])
        add_row(g, 11, 13, [SOLID, SOLID])
        add_row(g, 9, 21, [SURPRISE, BRICK, SURPRISE, BRICK])
        add_stair(g, 30, 4, True, SOLID)
        add_banner(g)
        return "Laberinto de Piedra Gris", g
    # 2-10: Trono del Acueducto
    fill_ground(g, gaps=[(9, 12), (22, 25)], top=CATACOMB, fill=CATACOMB, hazard=True)
    add_ceiling(g, 2, 5)
    add_row(g, 11, 9, [SOLID, SOLID])
    add_row(g, 9, 14, [CATACOMB, SURPRISE, CATACOMB, SURPRISE])
    add_row(g, 11, 22, [SOLID, SOLID])
    add_stair(g, 29, 5, True, CATACOMB)
    add_banner(g)
    return "Trono del Acueducto", g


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
    out_dir = ROOT / "levels" / "world2"
    tileset_rel = "../../assets/tilesets/tileset_master.tsj"
    for stage in range(1, 11):
        title, grid = build_w2(stage)
        out = out_dir / f"level_{10 + stage:02d}.json"
        write_tiled_map(out, grid, tileset_rel)
        print(f"2-{stage}: {title} -> {out.name}")


if __name__ == "__main__":
    main()
