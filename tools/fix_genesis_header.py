#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Set Genesis ROM end address and checksum after the final ROM is padded."""
import struct
import sys
from pathlib import Path


def fix(path):
    data = bytearray(path.read_bytes())
    if len(data) < 0x200 or len(data) % 2 or data[0x100:0x104] != b"SEGA":
        raise ValueError(f"not a padded Genesis ROM: {path}")
    struct.pack_into(">I", data, 0x1A4, len(data) - 1)
    checksum = sum((data[i] << 8) | data[i + 1] for i in range(0x200, len(data), 2)) & 0xFFFF
    struct.pack_into(">H", data, 0x18E, checksum)
    path.write_bytes(data)
    print(f"Genesis header: end=0x{len(data) - 1:08x}, checksum=0x{checksum:04x}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: fix_genesis_header.py rom.bin")
    fix(Path(sys.argv[1]))
