"""Generate World 1 (1-1 to 1-10) Tiled JSON maps for Sir Whiskers: Paw Quest.

Every map uses the single reusable master tileset (assets/tilesets/tileset_master.tsj)
and includes `"snes_unscaled": true` for crisp pixel-sharp rendering on SNES.

Macondo native exporter format: 40x15 metatiles of 16x16 px (640x240 px).
Playable action sits strictly in rows 6..14 for exact parity across:
  - GB   (160x144, cam_y=96)
  - NGPC (160x152, cam_y=88)
  - SNES (256x224)
  - NES  (256x240)
The full 12-16 screen expanded architectural sheets live in levels/WORLD1_DESIGN.md.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
W, H = 40, 15

# Tile GIDs (1-based against tileset_master.tsj)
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
    for x in range(W):
        if x in gap_set:
            if hazard:
                set_tile(g, x, 14, HAZARD)
        else:
            set_tile(g, x, 13, top)
            set_tile(g, x, 14, fill)


def add_tunnel(g: list[int], x: int, height: int = 2) -> None:
    top_y = 13 - height
    set_tile(g, x, top_y, TUNNEL_TL)
    set_tile(g, x + 1, top_y, TUNNEL_TR)
    for y in range(top_y + 1, 13):
        set_tile(g, x, y, TUNNEL_BL)
        set_tile(g, x + 1, y, TUNNEL_BR)


def add_stair(g: list[int], start_x: int, height: int, ascending: bool = True, gid: int = SOLID) -> None:
    for step in range(height):
        h = (step + 1) if ascending else (height - step)
        for y in range(13 - h, 13):
            set_tile(g, start_x + step, y, gid)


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


def add_shrubs(g: list[int], cols: list[int]) -> None:
    for x in cols:
        if g[13 * W + x] != AIR and g[12 * W + x] == AIR:
            set_tile(g, x, 12, SHRUB)


def build_w1(stage: int) -> tuple[str, list[int]]:
    g = new_grid()
    if stage == 1:
        # 1-1: Sendero del Cascabel
        fill_ground(g)
        add_clouds(g, [(3, 2), (14, 1), (25, 2), (34, 1)])
        add_shrubs(g, [2, 11, 24, 33])
        set_tile(g, 8, 10, SURPRISE)
        add_row(g, 10, 12, [BRICK, SURPRISE, BRICK, SURPRISE, BRICK])
        set_tile(g, 14, 7, SURPRISE)
        add_tunnel(g, 20, 2)
        add_tunnel(g, 27, 3)
        add_stair(g, 32, 3, True)
        add_banner(g, 37)
        return "Sendero del Cascabel", g
    if stage == 2:
        # 1-2: Túneles de la Campana
        fill_ground(g, gaps=[(17, 18)])
        add_clouds(g, [(4, 2), (15, 1), (26, 2), (34, 1)])
        add_shrubs(g, [3, 14, 24])
        add_tunnel(g, 7, 2)
        add_row(g, 9, 10, [BRICK, SURPRISE, BRICK])
        add_tunnel(g, 13, 3)
        add_row(g, 10, 17, [BRICK, BRICK])
        add_tunnel(g, 21, 2)
        add_row(g, 9, 25, [SURPRISE, BRICK, SURPRISE])
        add_stair(g, 31, 4, True)
        add_banner(g, 37)
        return "Tuneles de la Campana", g
    if stage == 3:
        # 1-3: Colinas de Bigote Real
        fill_ground(g, gaps=[(12, 13), (23, 25)])
        add_clouds(g, [(2, 2), (13, 1), (24, 2), (33, 1)])
        add_shrubs(g, [2, 17, 30])
        add_row(g, 11, 6, [BRICK, BRICK, BRICK, BRICK])
        add_row(g, 8, 9, [SURPRISE, BRICK, SURPRISE])
        add_row(g, 10, 12, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 11, 18, [BRICK, SURPRISE, BRICK])
        add_row(g, 9, 23, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_tunnel(g, 28, 2)
        add_stair(g, 32, 3, True)
        add_banner(g, 37)
        return "Colinas de Bigote Real", g
    if stage == 4:
        # 1-4: Arroyo del Pez Dorado
        fill_ground(g, gaps=[(9, 12), (20, 23)], hazard=True)
        add_clouds(g, [(3, 1), (15, 2), (26, 1), (35, 2)])
        add_shrubs(g, [2, 16, 28])
        set_tile(g, 6, 10, SURPRISE)
        add_row(g, 11, 9, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 14, [BRICK, SURPRISE, BRICK])
        add_row(g, 11, 20, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_tunnel(g, 26, 2)
        add_stair(g, 32, 3, True)
        add_banner(g, 37)
        return "Arroyo del Pez Dorado", g
    if stage == 5:
        # 1-5: Bodega de la Leche Real
        fill_ground(g, gaps=[(21, 22)])
        add_clouds(g, [(5, 1), (16, 2), (28, 1)])
        add_shrubs(g, [2, 33])
        add_stair(g, 6, 3, True, BRICK)
        add_row(g, 9, 10, [BRICK, SURPRISE, BRICK, BRICK, SURPRISE])
        add_row(g, 11, 16, [SOLID, SOLID])
        add_tunnel(g, 18, 2)
        add_row(g, 10, 24, [BRICK, SURPRISE, BRICK, BRICK])
        add_tunnel(g, 29, 3)
        add_stair(g, 32, 3, True)
        add_banner(g, 37)
        return "Bodega de la Leche Real", g
    if stage == 6:
        # 1-6: Puente de los Buhos
        fill_ground(g, gaps=[(8, 13), (19, 25)], hazard=True)
        add_clouds(g, [(2, 1), (11, 2), (21, 1), (31, 2)])
        add_shrubs(g, [3, 16, 31])
        add_row(g, 11, 8, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 12, [CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 10, 15, [SURPRISE, BRICK, SURPRISE])
        add_row(g, 11, 19, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_row(g, 9, 23, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_stair(g, 31, 3, True)
        add_banner(g, 37)
        return "Puente de los Buhos", g
    if stage == 7:
        # 1-7: Muralla de las Corazas
        fill_ground(g, gaps=[(14, 15), (27, 28)])
        add_clouds(g, [(3, 2), (14, 1), (24, 2), (34, 1)])
        add_shrubs(g, [2, 19, 34])
        add_stair(g, 6, 3, True)
        add_stair(g, 10, 3, False)
        add_row(g, 9, 14, [SURPRISE, BRICK])
        add_tunnel(g, 18, 2)
        add_row(g, 10, 21, [BRICK, SURPRISE, BRICK])
        add_stair(g, 24, 3, True)
        add_stair(g, 29, 3, False)
        add_banner(g, 37)
        return "Muralla de las Corazas", g
    if stage == 8:
        # 1-8: Torre de los Cuervos
        fill_ground(g, gaps=[(11, 13), (22, 24)])
        add_clouds(g, [(2, 1), (12, 2), (23, 1), (33, 2)])
        add_shrubs(g, [1, 17, 32])
        add_tunnel(g, 6, 2)
        add_row(g, 11, 11, [BRICK, SURPRISE, BRICK])
        add_row(g, 9, 15, [BRICK, BRICK, SURPRISE, BRICK])
        add_tunnel(g, 19, 3)
        add_row(g, 10, 22, [CLOUD_LEDGE, CLOUD_LEDGE, CLOUD_LEDGE])
        add_stair(g, 32, 3, True)
        add_banner(g, 37)
        return "Torre de los Cuervos", g
    if stage == 9:
        # 1-9: Bastion de los Tuneles
        fill_ground(g, gaps=[(15, 16), (28, 29)])
        add_clouds(g, [(4, 1), (13, 2), (22, 1), (32, 2)])
        add_shrubs(g, [2, 21, 33])
        add_tunnel(g, 6, 2)
        add_tunnel(g, 10, 3)
        set_tile(g, 13, 9, SURPRISE)
        add_row(g, 11, 15, [BRICK, BRICK])
        add_tunnel(g, 19, 2)
        add_row(g, 9, 22, [SURPRISE, BRICK, SURPRISE])
        add_tunnel(g, 25, 3)
        add_stair(g, 31, 4, True)
        add_banner(g, 37)
        return "Bastion de los Tuneles", g
    # 1-10: Castillo del Rey Rata Mecanico
    fill_ground(g, gaps=[(11, 13), (20, 23)], top=CATACOMB, fill=CATACOMB, hazard=True)
    for x in range(W):
        set_tile(g, x, 0, CATACOMB)
        set_tile(g, x, 1, CATACOMB)
        if x % 5 == 0:
            set_tile(g, x, 2, CATACOMB)
    add_row(g, 10, 6, [CATACOMB, SURPRISE, CATACOMB, SURPRISE])
    add_row(g, 11, 11, [SOLID, SOLID])
    add_row(g, 10, 15, [BRICK, SURPRISE, BRICK])
    add_row(g, 11, 20, [SOLID, SOLID, SOLID])
    add_stair(g, 29, 4, True, CATACOMB)
    add_banner(g, 37)
    return "Castillo del Rey Rata", g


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
    out_dir = ROOT / "levels" / "world1"
    tileset_rel = "../../assets/tilesets/tileset_master.tsj"
    for stage in range(1, 11):
        title, grid = build_w1(stage)
        out = out_dir / f"level_{stage:02d}.json"
        write_tiled_map(out, grid, tileset_rel)
        print(f"1-{stage}: {title} -> {out.name}")


if __name__ == "__main__":
    main()
