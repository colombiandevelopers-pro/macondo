#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Convert a single-track MODE1/2352 (or MODE1/2048) .cue/.bin CD image to a
2048-byte-per-sector .iso, the format DingusPPC reads with --cdr_img.

    cue2iso.py DISC.cue OUT.iso
"""
import re
import sys
from pathlib import Path


def convert(cue: Path, out: Path) -> int:
    text = cue.read_text(encoding='latin-1')
    m = re.search(r'FILE\s+"([^"]+)"', text)
    mode = re.search(r'TRACK\s+01\s+MODE1/(\d+)', text)
    if not m or not mode:
        raise SystemExit('cue2iso: expected FILE and TRACK 01 MODE1/xxxx')
    if len(re.findall(r'TRACK', text)) != 1:
        raise SystemExit('cue2iso: only single-track discs are supported')
    size = int(mode.group(1))
    src = cue.parent / m.group(1)
    sectors = 0
    with open(src, 'rb') as f, open(out, 'wb') as o:
        while True:
            block = f.read(size * 512)
            if not block:
                break
            if size == 2048:
                o.write(block)
                sectors += len(block) // 2048
                continue
            for i in range(0, len(block), size):
                o.write(block[i + 16:i + 16 + 2048])
                sectors += 1
    return sectors


if __name__ == '__main__':
    n = convert(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f'{n} sectors')
