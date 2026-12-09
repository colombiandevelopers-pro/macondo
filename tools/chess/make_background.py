# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate the prototype menu background without external dependencies."""
from pathlib import Path
import struct

w, h = 320, 240
stride = (w * 3 + 3) & ~3
pixels = bytearray()
for y in range(h - 1, -1, -1):
    row = bytearray()
    for x in range(w):
        # Dark walnut/checkerboard with a subdued central panel for legibility.
        check = ((x // 40) + (y // 40)) & 1
        r, g, b = ((48, 34, 29) if check else (34, 27, 27))
        if 12 <= x < 308 and 12 <= y < 228:
            r, g, b = (r // 2, g // 2, b // 2)
        row.extend((b, g, r))
    row.extend(b'\0' * (stride - w * 3))
    pixels.extend(row)
header = struct.pack('<2sIHHI', b'BM', 54 + len(pixels), 0, 0, 54)
header += struct.pack('<IiiHHIIiiII', 40, w, h, 1, 24, 0, len(pixels), 2835, 2835, 0, 0)
(Path(__file__).resolve().parents[2] / 'examples/chess/menu.bmp').write_bytes(header + pixels)
