#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert a binary PPM (P6) frame to PNG, optionally scaled, for visual checks.

Usage: python tools/ppm_to_png.py frame.ppm [out.png] [--scale N]
"""
import argparse
import struct
import zlib
from pathlib import Path


def read_ppm(path):
    data = Path(path).read_bytes()
    parts, pos = [], 0
    while len(parts) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b'#':
            while data[pos:pos + 1] != b'\n':
                pos += 1
            continue
        start = pos
        while not data[pos:pos + 1].isspace():
            pos += 1
        parts.append(data[start:pos])
    pos += 1
    if parts[0] != b'P6':
        raise ValueError('not a binary PPM')
    width, height = int(parts[1]), int(parts[2])
    return width, height, data[pos:pos + width * height * 3]


def write_png(path, width, height, rgb, scale=1):
    rows = []
    for y in range(height):
        line = rgb[y * width * 3:(y + 1) * width * 3]
        if scale > 1:
            line = b''.join(line[x * 3:x * 3 + 3] * scale for x in range(width))
        rows.extend([b'\x00' + line] * scale)
    raw = b''.join(rows)

    def chunk(tag, body):
        return (struct.pack('>I', len(body)) + tag + body +
                struct.pack('>I', zlib.crc32(tag + body) & 0xFFFFFFFF))

    png = (b'\x89PNG\r\n\x1a\n' +
           chunk(b'IHDR', struct.pack('>IIBBBBB', width * scale, height * scale, 8, 2, 0, 0, 0)) +
           chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
    Path(path).write_bytes(png)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ppm', type=Path)
    parser.add_argument('png', type=Path, nargs='?')
    parser.add_argument('--scale', type=int, default=3)
    args = parser.parse_args()
    width, height, rgb = read_ppm(args.ppm)
    output = args.png or args.ppm.with_suffix('.png')
    write_png(output, width, height, rgb, args.scale)
    print(f'{output}: {width}x{height} x{args.scale}')


if __name__ == '__main__':
    main()
