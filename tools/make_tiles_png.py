# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import struct
import zlib
import binascii

width, height = 64, 16
transparent = (0, 0, 0, 0)
green = (70, 180, 70, 255)
brown = (130, 80, 40, 255)
red = (240, 60, 60, 255)
gold = (255, 220, 40, 255)

raw = bytearray()
for y in range(height):
    raw.append(0)
    for x in range(width):
        tile = x // 16
        if tile == 0:
            color = green if y < 6 else brown
        elif tile == 1:
            color = transparent
        elif tile == 2:
            cx, cy = (32 + 8), (8)
            color = red if ((x-cx)**2 + (y-cy)**2) < 36 else transparent
        else:
            cx, cy = 56, 8
            color = gold if ((x-cx)**2 + (y-cy)**2) < 24 else transparent
        raw.extend(color)


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', binascii.crc32(kind + data) & 0xffffffff)

png = b'\x89PNG\r\n\x1a\n'
png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
png += chunk(b'IDAT', zlib.compress(bytes(raw), 9))
png += chunk(b'IEND', b'')

with open('examples/platform_tiles.png', 'wb') as f:
    f.write(png)
print(f'PNG creado: examples/platform_tiles.png ({len(png)} bytes)')
