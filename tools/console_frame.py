#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert a console_headless P6 screenshot to PNG using only the stdlib."""
import argparse
import binascii
from pathlib import Path
import struct
import zlib


def convert(source, output):
    magic, dimensions, depth, data = Path(source).read_bytes().split(b'\n', 3)
    width, height = map(int, dimensions.split())
    if magic != b'P6' or depth != b'255' or len(data) != width*height*3:
        raise ValueError('Invalid console P6 frame.')
    def chunk(tag, payload):
        return struct.pack('>I',len(payload))+tag+payload+struct.pack('>I',binascii.crc32(tag+payload)&0xffffffff)
    rows = b''.join(b'\0'+data[y*width*3:(y+1)*width*3] for y in range(height))
    Path(output).write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))+
                             chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    args = parser.parse_args()
    convert(args.source,args.source.with_suffix('.png'))
