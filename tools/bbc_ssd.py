#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Create a minimal 40-track Acorn DFS SSD image with a bootable game file.

The image contains ``GAME`` (the exported binary) and ``!BOOT`` (``*RUN GAME``),
with DFS boot option 3 so a BBC Micro executes !BOOT automatically.
"""
import math
from pathlib import Path


def _entry(name, directory, load, exec_addr, length, start):
    name = name[:7].ljust(7)
    directory = directory[:1] if directory else '$'
    high = ((start >> 8) & 3) | (((load >> 16) & 3) << 2) | \
           (((length >> 16) & 3) << 4) | (((exec_addr >> 16) & 3) << 6)
    return name.encode('ascii'), directory.encode('ascii'), bytes((
        load & 0xFF, (load >> 8) & 0xFF,
        exec_addr & 0xFF, (exec_addr >> 8) & 0xFF,
        length & 0xFF, (length >> 8) & 0xFF,
        high, start & 0xFF,
    ))


def make_ssd(path, binary, load=0x1900, exec_addr=None, extra_files=()):
    """Write a 100 KiB single-sided DFS image containing GAME, !BOOT, and optional extra files.

    Each item in ``extra_files`` is ``(name, payload, load_addr, exec_addr)``.
    """
    path = Path(path)
    exec_addr = load if exec_addr is None else exec_addr
    sectors = 400
    image = bytearray(sectors * 256)
    title = b'MACONDO GAME'
    boot = b'*RUN GAME\r'

    entries = [('GAME', binary, load, exec_addr), ('!BOOT', boot, 0, 0), *extra_files]
    if len(entries) > 31:
        raise ValueError('DFS SSD supports at most 31 catalog entries')
    files = []
    sector = 2
    for name, payload, start_load, start_exec in entries:
        count = max(1, math.ceil(len(payload) / 256))
        if sector + count > sectors:
            raise ValueError('SSD image is too small for the game binary')
        files.append((name, payload, start_load, start_exec, len(payload), sector))
        image[sector * 256:(sector + count) * 256] = payload.ljust(count * 256, b'\0')
        sector += count

    # Sector 0: title and file names.
    image[0:8] = title[:8].ljust(8, b'\0')
    for index, (name, _payload, _load, _exec, _length, _start) in enumerate(files):
        offset = 8 + index * 8
        image[offset:offset + 8] = _entry(name, '$', 0, 0, 0, 0)[0] + b'$'
    # Sector 1: title tail and file pointers.
    image[256:260] = title[8:12].ljust(4, b'\0')
    image[260] = 0
    image[261] = len(files) * 8
    image[262] = 0x30 | (((sectors >> 8) & 3))  # boot option 3, high size bits
    image[263] = sectors & 0xFF
    for index, (name, _payload, start_load, start_exec, length, start) in enumerate(files):
        offset = 264 + index * 8
        _name, _dir, pointers = _entry(name, '$', start_load, start_exec, length, start)
        image[offset:offset + 8] = pointers
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(image))
    return path


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--load', type=lambda value: int(value, 0), default=0x1900)
    args = parser.parse_args()
    make_ssd(args.output, args.binary.read_bytes(), args.load, args.load)
