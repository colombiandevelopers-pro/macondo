# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import json
from pathlib import Path

base = Path("examples/platform")
base.mkdir(parents=True, exist_ok=True)

def build(level):
    width, height = 40, 15
    data = [0] * (width * height)
    # Continuous ground.
    for y in range(13, height):
        for x in range(width):
            data[y * width + x] = 1
    platforms = (
        [(5, 10, 4), (15, 9, 5), (27, 10, 5)] if level == 1 else
        [(4, 10, 5), (13, 8, 5), (23, 10, 4), (31, 9, 5)]
    )
    for start, row, length in platforms:
        for x in range(start, start + length):
            data[row * width + x] = 1
    actors = (
        [("Player", 32, 208), ("Enemy", 192, 208), ("Enemy", 400, 208),
         ("Fruit", 112, 208), ("Fruit", 300, 152), ("Fruit", 520, 208)] if level == 1 else
        [("Player", 32, 208), ("Enemy", 160, 208), ("Enemy", 430, 208),
         ("Fruit", 96, 208), ("Fruit", 256, 120), ("Fruit", 500, 144)]
    )
    return {
        "type": "map", "version": "1.10", "tiledversion": "1.10",
        "orientation": "orthogonal", "renderorder": "right-down",
        "width": width, "height": height, "tilewidth": 16, "tileheight": 16,
        "tilesets": [{"firstgid": 1, "source": "platform_tiles.tsj"}],
        "layers": [
            {"type": "tilelayer", "name": "Platforms", "width": width, "height": height, "data": data},
            {"type": "objectgroup", "name": "Actors", "objects": [
                {"name": name, "type": name, "x": x, "y": y, "width": 16, "height": 16}
                for name, x, y in actors
            ]}
        ]
    }

for index in (1, 2):
    (base / f"platform_tiled_{index}.json").write_text(
        json.dumps(build(index), indent=2), encoding="utf-8"
    )
print("Wrote Tiled maps 1 and 2")
