#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Build a bootable Pippin CD image (plain HFS, 2048-byte multiple) for a
Macondo PowerPC game image. No Apple software is involved.

The disc holds only two things of ours:
  - the boot blocks assembled from tools/pippin/boot.S, which the Pippin ROM
    runs directly; their parameter block (offset 992) tells them where the
    game file lies on the CD, its sizes and its relocation table;
  - the file "Macondo": the PowerPC image (code, data, header with the
    transition vector) followed by its relocation table (big-endian 32-bit
    image offsets). HFS keeps the data fork contiguous, so the boot code reads
    it with one driver call.

    make_disc.py --boot boot.bin --image game.img --relocs game.rel \
        --memsize N out.iso
"""
from __future__ import annotations

import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hfs_write import File, Folder, build_volume  # noqa: E402

PARAMS = 976
PARAM_MAGIC = b'MBT1'
GAME_FILE = 'Macondo'


class DiscError(ValueError):
    pass


def build_disc(boot_blocks: bytes, image: bytes, relocs, mem_size: int,
               volume_name: str = 'Macondo', extra_files=None) -> bytes:
    """image: the initialised part of the game image (linked at 0);
    relocs: offsets of the words that hold image addresses;
    mem_size: image size including bss."""
    if len(boot_blocks) != 1024 or boot_blocks[:2] != b'LK':
        raise DiscError('boot blocks must be 1024 bytes starting with LK')
    if any(boot_blocks[PARAMS:]):
        raise DiscError('the boot blocks parameter area is not empty')
    init = bytes(image) + b'\0' * (-len(image) % 4)
    if mem_size < len(init) or mem_size % 4:
        raise DiscError('bad image memory size')
    relocs = sorted(relocs)
    if any(r % 4 or r + 4 > len(init) for r in relocs):
        raise DiscError('relocation outside the initialised image')
    payload = init + struct.pack(f'>{len(relocs)}I', *relocs)
    root = Folder(volume_name)
    game = root.add(File(GAME_FILE, payload, b'', b'MACG', b'MACO'))
    extra_nodes = []
    video_node = None
    for fname, fdata in (extra_files or ()):
        node = root.add(File(fname, fdata, b'', b'MVID', b'MACO'))
        extra_nodes.append((fname, node))
        if video_node is None and fname.upper().startswith('V') and fname.upper().endswith('.BIN'):
            video_node = node
    dir_node = None
    if extra_nodes:
        # Reserve an exact-size placeholder so HFS lays out all offsets once.
        placeholder = b'\0' * (8 + 28 * len(extra_nodes))
        dir_node = root.add(File('ASSETS.DIR', placeholder, b'', b'MPAR', b'MACO'))
    layout = {}
    disc = bytearray(build_volume(volume_name, root, bytes(boot_blocks), layout=layout))
    offset, length, _rsrc, _rsrc_len = layout[id(game)]
    if offset % 512:
        raise DiscError('game file is not 512-byte aligned on the CD')
    read = (length + 511) & ~511
    if offset + read > len(disc):
        raise DiscError('game file read would run past the end of the CD')
    voff, vlen = 0, 0
    if video_node is not None:
        voff, vlen, _vr, _vrl = layout[id(video_node)]
    aoff, alen = 0, 0
    if dir_node is not None:
        aoff, alen, _ar, _arl = layout[id(dir_node)]
        table = bytearray(struct.pack('>4sI', b'MPA1', len(extra_nodes)))
        for fname, node in extra_nodes:
            noff, nlen, _nr, _nrl = layout[id(node)]
            enc = fname.upper().encode('ascii')[:15].ljust(16, b'\0')
            table.extend(struct.pack('>16sIII', enc, noff, nlen, 0))
        disc[aoff:aoff + len(table)] = table
    struct.pack_into('>4sIIIIIIIIII', disc, PARAMS, PARAM_MAGIC, offset, read, len(init),
                     mem_size, len(init), len(relocs), voff, vlen, aoff, alen)
    return bytes(disc)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('output', type=Path)
    ap.add_argument('--boot', type=Path, required=True, help='assembled boot blocks (1024 bytes)')
    ap.add_argument('--image', type=Path, required=True, help='initialised image bytes')
    ap.add_argument('--relocs', type=Path, required=True, help='big-endian 32-bit offsets')
    ap.add_argument('--memsize', type=int, required=True)
    args = ap.parse_args(argv)
    rel = args.relocs.read_bytes()
    relocs = struct.unpack(f'>{len(rel) // 4}I', rel)
    disc = build_disc(args.boot.read_bytes(), args.image.read_bytes(), relocs, args.memsize)
    args.output.write_bytes(disc)
    print(f'{args.output}: {len(disc):,} bytes')
    return 0


if __name__ == '__main__':
    sys.exit(main())
