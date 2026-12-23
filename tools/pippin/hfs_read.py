#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Read-only HFS (Mac OS Standard) volume reader.

Original code following the HFS on-disk format described in Inside
Macintosh: Files. A diagnostic tool: it lists or extracts files from an HFS
image, for example to check a Pippin CD built by make_disc.py. The Pippin
build does not read any disc.

    hfs_read.py IMAGE [--list] [--extract PATH OUTDIR]
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path


def mac_name(raw: bytes) -> str:
    return raw.decode('mac_roman', 'replace')


def apple_partitions(f):
    """[(name, type, start_byte, size_bytes)] from an Apple Partition Map, or []."""
    f.seek(0)
    ddm = f.read(512)
    if ddm[:2] != b'ER':
        return []
    block = struct.unpack_from('>H', ddm, 2)[0] or 512
    parts = []
    f.seek(block)
    first = f.read(512)
    if first[:2] != b'PM':
        return []
    count = struct.unpack_from('>I', first, 4)[0]
    for i in range(count):
        f.seek(block * (1 + i))
        e = f.read(512)
        if e[:2] != b'PM':
            break
        start, size = struct.unpack_from('>II', e, 8)
        name = e[16:48].split(b'\0')[0].decode('mac_roman', 'replace')
        ptype = e[48:80].split(b'\0')[0].decode('mac_roman', 'replace')
        parts.append((name, ptype, start * block, size * block))
    return parts


class HFSVolume:
    def __init__(self, path, offset=None):
        self.f = open(path, 'rb')
        self.partitions = apple_partitions(self.f)
        if offset is None:
            offset = 0
            for _name, ptype, start, _size in self.partitions:
                if ptype == 'Apple_HFS':
                    offset = start
                    break
        self.base = offset
        mdb = self.read(1024, 162)
        if mdb[:2] != b'BD':
            raise ValueError('not an HFS volume (no BD signature at 1024)')
        self.name = mac_name(mdb[37:37 + mdb[36]])
        self.block = struct.unpack_from('>I', mdb, 20)[0]
        self.first = struct.unpack_from('>H', mdb, 28)[0] * 512
        self.cat_size = struct.unpack_from('>I', mdb, 146)[0]
        self.cat_ext = [struct.unpack_from('>HH', mdb, 150 + i * 4) for i in range(3)]
        self.ext_ext = [struct.unpack_from('>HH', mdb, 134 + i * 4) for i in range(3)]
        self.catalog = self.read_fork(self.cat_ext, self.cat_size)
        self.records = list(self._leaf_records(self.catalog))
        self.dirs = {}       # dirID -> (parentID, name)
        self.files = []      # (parentID, name, info)
        for key, data in self.records:
            parent, name = key
            kind = data[0]
            if kind == 1:
                dir_id = struct.unpack_from('>I', data, 6)[0]
                self.dirs[dir_id] = (parent, name)
            elif kind == 2:
                ftype, creator = data[4:8], data[8:12]
                flags = struct.unpack_from('>H', data, 12)[0]
                dlen, = struct.unpack_from('>I', data, 26)
                rlen, = struct.unpack_from('>I', data, 36)
                dext = [struct.unpack_from('>HH', data, 74 + i * 4) for i in range(3)]
                rext = [struct.unpack_from('>HH', data, 86 + i * 4) for i in range(3)]
                fid, = struct.unpack_from('>I', data, 20)
                self.files.append((parent, name, dict(type=ftype, creator=creator, flags=flags,
                                                       dlen=dlen, rlen=rlen, dext=dext, rext=rext,
                                                       id=fid, finfo=data[4:20])))

    def read(self, off, n):
        self.f.seek(self.base + off)
        return self.f.read(n)

    def read_fork(self, extents, length):
        out = bytearray()
        for start, count in extents:
            if not count:
                continue
            out += self.read(self.first + start * self.block, count * self.block)
        if len(out) < length:
            raise ValueError('fork uses the extents-overflow file (not supported)')
        return bytes(out[:length])

    def _leaf_records(self, tree):
        node_size = struct.unpack_from('>H', tree, 32)[0]
        node = struct.unpack_from('>I', tree, 24)[0]     # first leaf
        while node:
            base = node * node_size
            nd = tree[base:base + node_size]
            nxt, = struct.unpack_from('>I', nd, 0)
            count, = struct.unpack_from('>H', nd, 10)
            offs = [struct.unpack_from('>H', nd, node_size - 2 * (i + 1))[0] for i in range(count + 1)]
            for i in range(count):
                rec = nd[offs[i]:offs[i + 1]]
                klen = rec[0]
                parent, = struct.unpack_from('>I', rec, 2)
                name = mac_name(rec[7:7 + rec[6]])
                dstart = 1 + klen
                if dstart & 1:
                    dstart += 1
                yield (parent, name), rec[dstart:]
            node = nxt

    def path_of(self, parent, name):
        parts = [name]
        while parent in self.dirs and parent != 1:
            parent, pname = self.dirs[parent]
            parts.append(pname)
        return '/'.join(reversed(parts))

    def listing(self):
        rows = []
        for dir_id, (parent, name) in sorted(self.dirs.items()):
            rows.append(f'DIR  {self.path_of(parent, name)}/')
        for parent, name, info in self.files:
            rows.append('FILE {} [{}/{}] data {} rsrc {}'.format(
                self.path_of(parent, name), info['type'].decode('mac_roman'),
                info['creator'].decode('mac_roman'), info['dlen'], info['rlen']))
        return sorted(rows, key=lambda r: r[5:])

    def find(self, path):
        for parent, name, info in self.files:
            if self.path_of(parent, name) == path:
                return info
        return None

    def file_forks(self, info):
        return (self.read_fork(info['dext'], info['dlen']),
                self.read_fork(info['rext'], info['rlen']))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('image')
    ap.add_argument('--out')
    args = ap.parse_args(argv)
    vol = HFSVolume(args.image)
    text = [f'volume "{vol.name}" block {vol.block} first {vol.first}'] + vol.listing()
    if args.out:
        Path(args.out).write_text('\n'.join(text) + '\n', encoding='utf-8')
    else:
        print('\n'.join(text))
    return 0


if __name__ == '__main__':
    sys.exit(main())
