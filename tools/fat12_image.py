# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Minimal FAT12 720 KiB (3.5" DD, 9 sectors x 80 tracks x 2 sides) image
writer used by the Acorn Archimedes port (RISC OS DOSFS reads PC discs)."""
from __future__ import annotations

import struct
from pathlib import Path

SECTOR = 512
TOTAL = 1440
SPC = 2            # sectors per cluster
FAT_SECTORS = 3
ROOT_ENTRIES = 112


def _name83(name: str) -> bytes:
    base, _, ext = name.upper().partition('.')
    return base[:8].ljust(8).encode('ascii') + ext[:3].ljust(3).encode('ascii')


def write_fat12_720k(path: Path, files: dict[str, bytes], label: str = 'MACONDO') -> None:
    image = bytearray(TOTAL * SECTOR)
    boot = bytearray(SECTOR)
    boot[0:3] = b'\xEB\x3C\x90'
    boot[3:11] = b'MACONDO '
    struct.pack_into('<HBHBHHBHHHI', boot, 11, SECTOR, SPC, 1, 2, ROOT_ENTRIES,
                     TOTAL, 0xF9, FAT_SECTORS, 9, 2, 0)
    boot[36] = 0
    boot[38] = 0x29
    struct.pack_into('<I', boot, 39, 0x4D41434F)
    boot[43:54] = label.upper()[:11].ljust(11).encode('ascii')
    boot[54:62] = b'FAT12   '
    boot[510:512] = b'\x55\xAA'
    image[:SECTOR] = boot
    root_start = 1 + 2 * FAT_SECTORS
    data_start = root_start + ROOT_ENTRIES * 32 // SECTOR
    clusters = (TOTAL - data_start) // SPC
    fat = [0xFF9, 0xFFF] + [0] * clusters
    root = bytearray(ROOT_ENTRIES * 32)
    vol = _name83(label)
    root[0:11] = vol
    root[11] = 0x08
    next_cluster = 2
    for index, (name, data) in enumerate(files.items(), start=1):
        count = max(1, (len(data) + SPC * SECTOR - 1) // (SPC * SECTOR))
        if next_cluster + count - 2 > clusters:
            raise ValueError('FAT12 720K image is full')
        first = next_cluster
        for k in range(count):
            cluster = first + k
            fat[cluster] = cluster + 1 if k < count - 1 else 0xFFF
            offset = (data_start + (cluster - 2) * SPC) * SECTOR
            chunk = data[k * SPC * SECTOR:(k + 1) * SPC * SECTOR]
            image[offset:offset + len(chunk)] = chunk
        next_cluster += count
        entry = bytearray(32)
        entry[0:11] = _name83(name)
        entry[11] = 0x20
        struct.pack_into('<HHHI', entry, 22, 0, 0x5C21, first, len(data))   # 2026-01-01
        root[index * 32:(index + 1) * 32] = entry
    packed = bytearray(FAT_SECTORS * SECTOR)
    for i in range(0, len(fat) - 1, 2):
        a, b = fat[i], fat[i + 1] if i + 1 < len(fat) else 0
        o = i * 3 // 2
        if o + 2 < len(packed):
            packed[o] = a & 0xFF
            packed[o + 1] = ((a >> 8) & 0x0F) | ((b & 0x0F) << 4)
            packed[o + 2] = (b >> 4) & 0xFF
    for copy in range(2):
        start = (1 + copy * FAT_SECTORS) * SECTOR
        image[start:start + len(packed)] = packed
    image[root_start * SECTOR:root_start * SECTOR + len(root)] = root
    Path(path).write_bytes(bytes(image))
