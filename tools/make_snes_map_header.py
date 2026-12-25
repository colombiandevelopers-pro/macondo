#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert the supported single-layer Tiled platform maps to compact SNES data."""

import argparse
import json
from pathlib import Path

TILED_ASSET_TYPE = 4
MAX_MAPS = 100
EXPECTED_WIDTH = 40
MAX_WIDTH = 255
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
            data.get("tileheight") != 16 or not isinstance(width, int) or
            width < 1 or width > MAX_WIDTH or height != EXPECTED_HEIGHT):
        raise ValueError(f"SNES platform map must be orthogonal, 16px tiles, width 1..{MAX_WIDTH}, height {EXPECTED_HEIGHT}: {map_path}")
    layers = [layer for layer in data.get("layers", []) if layer.get("type") == "tilelayer"]
    if len(layers) != 1 or len(layers[0].get("data", [])) != width * height:
        raise ValueError(f"SNES platform map needs one uncompressed tile layer: {map_path}")
    solid_gids = load_solid_gids(map_path, data)
    return width, [1 if gid in solid_gids else 0 for gid in layers[0]["data"]]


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
        raise ValueError(f"SNES port supports at most {MAX_MAPS} Tiled maps, found {len(ordered_maps)}")

    converted = [convert_map(path) for path in ordered_maps] or [(EXPECTED_WIDTH, [0] * (EXPECTED_WIDTH * EXPECTED_HEIGHT))]
    widths = [w for w, _ in converted]
    rows = [cells for _, cells in converted]
    max_width = max(widths)
    all_narrow = all(w == EXPECTED_WIDTH for w in widths)

    # 1-bit-per-cell packed collision bitmaps (8x smaller than uint8_t arrays).
    packed = bytearray()
    row_bytes_list = []
    offsets = []
    for w, cells in converted:
        rb = (w + 7) >> 3
        row_bytes_list.append(rb)
        offsets.append(len(packed))
        buf = bytearray(rb * EXPECTED_HEIGHT)
        for r in range(EXPECTED_HEIGHT):
            base = r * w
            dst_row = r * rb
            for c in range(w):
                if cells[base + c]:
                    buf[dst_row + (c >> 3)] |= 1 << (c & 7)
        packed.extend(buf)

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        f"#define MACONDO_SNES_MAP_WIDTH {max_width}",
        f"#define MACONDO_SNES_MAP_HEIGHT {EXPECTED_HEIGHT}",
        f"#define MACONDO_SNES_MAP_COUNT {len(ordered_maps)}",
        "#define MACONDO_SNES_SOLID_BITS 1",
        f"static const uint8_t macondo_snes_map_widths[{len(widths)}] = {{" + ", ".join(str(w) for w in widths) + "};",
        f"static const uint8_t macondo_snes_map_row_bytes[{len(row_bytes_list)}] = {{" + ", ".join(str(rb) for rb in row_bytes_list) + "};",
        f"static const uint16_t macondo_snes_solid_offsets[{len(offsets)}] = {{" + ", ".join(str(o) for o in offsets) + "};",
        f"static const uint8_t macondo_snes_solid_bits[{max(1, len(packed))}] = {{",
    ]
    data_bytes = packed or b"\x00"
    for offset in range(0, len(data_bytes), 24):
        lines.append("    " + ", ".join(f"0x{b:02X}" for b in data_bytes[offset:offset + 24]) + ",")
    lines.append("};")
    # Keep the legacy unpacked array only when all maps are 40x15 (used by src/hal/hal_snes.c).
    if all_narrow:
        lines.append(
            f"static const uint8_t macondo_snes_solid_maps[{max(1, len(ordered_maps))}][MACONDO_SNES_MAP_WIDTH * MACONDO_SNES_MAP_HEIGHT] = {{"
        )
        for values in rows[:max(1, len(ordered_maps))]:
            lines.append("    {")
            for offset in range(0, len(values), EXPECTED_WIDTH):
                lines.append("        " + ", ".join(str(value) for value in values[offset:offset + EXPECTED_WIDTH]) + ",")
            lines.append("    },")
        lines.append("};")
    lines.append("")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    main()
