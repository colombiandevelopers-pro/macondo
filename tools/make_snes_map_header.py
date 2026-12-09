#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert the supported single-layer Tiled platform maps to compact SNES data."""

import argparse
import json
from pathlib import Path

TILED_ASSET_TYPE = 4
MAX_MAPS = 2
EXPECTED_WIDTH = 40
EXPECTED_HEIGHT = 15


def load_solid_gids(map_path: Path, map_data):
    gids = set()
    for tileset in map_data.get("tilesets", []):
        first_gid = tileset.get("firstgid", 1)
        source = tileset.get("source")
        if not source:
            raise ValueError(f"external tileset required by {map_path}")
        tileset_data = json.loads((map_path.parent / source).read_text(encoding="utf-8"))
        for tile in tileset_data.get("tiles", []):
            if any(prop.get("name") == "solid" and prop.get("value") is True
                   for prop in tile.get("properties", [])):
                gids.add(first_gid + tile["id"])
    return gids


def convert_map(map_path: Path):
    data = json.loads(map_path.read_text(encoding="utf-8"))
    width, height = data.get("width"), data.get("height")
    if (data.get("orientation") != "orthogonal" or data.get("tilewidth") != 16 or
            data.get("tileheight") != 16 or width != EXPECTED_WIDTH or height != EXPECTED_HEIGHT):
        raise ValueError(f"SNES platform map must be orthogonal, 16px tiles, and {EXPECTED_WIDTH}x{EXPECTED_HEIGHT}: {map_path}")
    layers = [layer for layer in data.get("layers", []) if layer.get("type") == "tilelayer"]
    if len(layers) != 1 or len(layers[0].get("data", [])) != width * height:
        raise ValueError(f"SNES platform map needs one uncompressed tile layer: {map_path}")
    solid_gids = load_solid_gids(map_path, data)
    return [1 if gid in solid_gids else 0 for gid in layers[0]["data"]]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    maps = {}
    for asset in manifest.get("assets", []):
        if asset.get("type") != TILED_ASSET_TYPE:
            continue
        path = Path(asset["path"])
        if path.suffix.lower() != ".json" or not path.is_file():
            continue
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("type") == "map":
                maps[path.resolve()] = path
        except (OSError, json.JSONDecodeError):
            continue
    ordered_maps = sorted(maps.values(), key=lambda path: path.name)
    if len(ordered_maps) > MAX_MAPS:
        raise ValueError(f"SNES port supports one or two Tiled maps, found {len(ordered_maps)}")

    rows = [convert_map(path) for path in ordered_maps] or [[0] * (EXPECTED_WIDTH * EXPECTED_HEIGHT)]
    while len(rows) < MAX_MAPS:
        rows.append(rows[0][:])

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        f"#define MACONDO_SNES_MAP_WIDTH {EXPECTED_WIDTH}",
        f"#define MACONDO_SNES_MAP_HEIGHT {EXPECTED_HEIGHT}",
        f"#define MACONDO_SNES_MAP_COUNT {len(ordered_maps)}",
        f"static const uint8_t macondo_snes_solid_maps[{max(1, len(ordered_maps))}][MACONDO_SNES_MAP_WIDTH * MACONDO_SNES_MAP_HEIGHT] = {{",
    ]
    for values in rows[:max(1, len(ordered_maps))]:
        lines.append("    {")
        for offset in range(0, len(values), EXPECTED_WIDTH):
            lines.append("        " + ", ".join(str(value) for value in values[offset:offset + EXPECTED_WIDTH]) + ",")
        lines.append("    },")
    lines.extend(["};", ""])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    main()
