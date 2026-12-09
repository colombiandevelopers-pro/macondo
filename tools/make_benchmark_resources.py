# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate the benchmark's small 24-bit BMP tile sprites without dependencies."""
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "examples" / "benchmark" / "assets"


def write_tile(name, alternate):
    width = height = 16
    pixels = bytearray()
    for y in range(height - 1, -1, -1):
        for x in range(width):
            if x in (0, 15) or y in (0, 15):
                rgb = (18, 30, 52)
            elif (x + (4 if alternate and y >= 8 else 0)) % 8 == 0 or y == 8:
                rgb = (40, 73, 100)
            else:
                rgb = (65, 139, 158) if (x + y) % 4 else (99, 180, 184)
            pixels.extend(reversed(rgb))
    header = struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
    header += struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
    (OUT / name).write_bytes(header + pixels)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    write_tile("tile_a.bmp", False)
    write_tile("tile_b.bmp", True)
    print(f"Generated benchmark tiles in {OUT}")
