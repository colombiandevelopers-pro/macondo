#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Shared MAC1 external resource archive (<port>.mac).

Format (all header integers little-endian):
  0x00: magic "MAC1" (4 bytes)
  0x04: entry count u32
  0x08: count * 32-byte entries:
          char name[24]   (ASCII, NUL-padded, e.g. "ASSETS/GRAPHICS.BIN")
          u32  offset     (byte offset from archive start, 16-byte aligned)
          u32  size       (byte length)
  ... : 16-byte-aligned payload blobs
"""
from __future__ import annotations

import struct
from pathlib import Path
from typing import Iterable

MAC_MAGIC = b'MAC1'
MAC_ENTRY_SIZE = 32
MAC_NAME_LIMIT = 24


def write_mac_archive(items: Iterable[tuple[str, bytes]], output_path: Path) -> int:
    """Write ``(relative_name, data)`` pairs into a MAC1 archive file."""
    entries = list(items)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    header_size = 8 + MAC_ENTRY_SIZE * len(entries)
    data_start = (header_size + 15) & ~15
    table = bytearray(struct.pack('<4sI', MAC_MAGIC, len(entries)))
    body = bytearray(data_start - header_size)
    cursor = data_start
    for rel_name, blob in entries:
        norm = rel_name.replace('\\', '/').lstrip('/')
        encoded = norm.encode('ascii')
        if not encoded or len(encoded) >= MAC_NAME_LIMIT:
            raise ValueError(f'MAC1 asset path invalid or too long (>= {MAC_NAME_LIMIT}): {rel_name!r}')
        table.extend(struct.pack('<24sII', encoded.ljust(MAC_NAME_LIMIT, b'\x00'), cursor, len(blob)))
        body.extend(blob)
        pad = (-len(blob)) % 16
        if pad:
            body.extend(b'\x00' * pad)
        cursor += len(blob) + pad
    output_path.write_bytes(bytes(table) + bytes(body))
    return len(entries)


def pack_dir_to_mac(assets_dir: Path, output_path: Path, prefix: str = 'ASSETS/') -> int:
    """Pack all regular files inside ``assets_dir`` into a MAC1 archive."""
    assets_dir = Path(assets_dir)
    if not assets_dir.is_dir():
        return write_mac_archive((), output_path)
    items = []
    for path in sorted(p for p in assets_dir.iterdir() if p.is_file()):
        items.append((f'{prefix}{path.name}', path.read_bytes()))
    return write_mac_archive(items, output_path)


def list_mac_archive(archive_path: Path) -> list[tuple[str, int, int]]:
    """Return ``[(name, offset, size), ...]`` from a MAC1 archive."""
    data = Path(archive_path).read_bytes()
    if len(data) < 8 or data[:4] != MAC_MAGIC:
        raise ValueError(f'Not a valid MAC1 archive: {archive_path}')
    count, = struct.unpack_from('<I', data, 4)
    entries = []
    for i in range(count):
        raw_name, off, size = struct.unpack_from('<24sII', data, 8 + i * MAC_ENTRY_SIZE)
        name = raw_name.split(b'\x00', 1)[0].decode('ascii', 'replace')
        entries.append((name, off, size))
    return entries


def read_mac_entry(archive_path: Path, entry_name: str) -> bytes:
    """Read one named payload from a MAC1 archive."""
    data = Path(archive_path).read_bytes()
    for name, off, size in list_mac_archive(archive_path):
        if name == entry_name:
            return data[off:off + size]
    raise KeyError(f'Entry {entry_name!r} not found in {archive_path}')
