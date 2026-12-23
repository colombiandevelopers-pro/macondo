#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Nearest-neighbour upscale of a PNG (8-bit gray/RGB/RGBA, no interlace) without Pillow.

  png_scale.py in.png out.png [factor]    also prints the number of black pixels
"""
import struct
import sys
import zlib


def read_png(path):
    data = open(path, 'rb').read()
    pos, idat, header = 8, b'', None
    while pos < len(data):
        length, kind = struct.unpack('>I4s', data[pos:pos + 8])
        chunk = data[pos + 8:pos + 8 + length]
        if kind == b'IHDR':
            header = struct.unpack('>IIBBBBB', chunk)
        elif kind == b'IDAT':
            idat += chunk
        pos += 12 + length
    width, height, depth, ctype = header[:4]
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[ctype]
    assert depth == 8, 'only 8-bit PNG supported'
    raw = zlib.decompress(idat)
    stride = width * channels
    rows, prev = [], bytearray(stride)
    for y in range(height):
        base = y * (stride + 1)
        ft, line = raw[base], bytearray(raw[base + 1:base + 1 + stride])
        for i in range(stride):
            a = line[i - channels] if i >= channels else 0
            b, c = prev[i], (prev[i - channels] if i >= channels else 0)
            if ft == 1: line[i] = (line[i] + a) & 255
            elif ft == 2: line[i] = (line[i] + b) & 255
            elif ft == 3: line[i] = (line[i] + (a + b) // 2) & 255
            elif ft == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        rows.append(line)
        prev = line
    pixels = [[tuple(r[x * channels:x * channels + min(channels, 3)]) for x in range(width)] for r in rows]
    return width, height, pixels


def write_png(path, pixels):
    height, width = len(pixels), len(pixels[0])
    raw = b''.join(b'\x00' + b''.join(bytes(px[:3] if len(px) >= 3 else px * 3) for px in row) for row in pixels)

    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                           + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))


def black_pixels(pixels):
    return sum(1 for row in pixels for px in row if sum(px) < 384)


if __name__ == '__main__':
    w, h, px = read_png(sys.argv[1])
    k = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    big = [[p for p in row for _ in range(k)] for row in px for _ in range(k)]
    write_png(sys.argv[2], big)
    print(f'{w}x{h} dark pixels {black_pixels(px)}')
