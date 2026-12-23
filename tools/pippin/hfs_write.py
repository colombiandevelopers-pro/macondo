#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""HFS (Mac OS Standard) volume writer for read-only media (Pippin CDs).

Original code following the on-disk format in Inside Macintosh: Files
(chapter 2, "Data Organization on Volumes"). The writer lays every fork out
contiguously, builds a catalog B-tree (512-byte nodes, leaf records sorted by
parent ID and case-insensitive name, index nodes with maximum-length keys)
and an empty extents-overflow tree. Names must be Mac Roman without the
characters whose HFS collation differs from their code point (quotes and
diacritics); the builder checks this so lookups by name always work.

    from hfs_write import Folder, File, build_volume
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field

NODE = 512
MAC_EPOCH_2026 = 0xE6000000            # fixed timestamp for reproducible images


@dataclass
class File:
    name: str
    data: bytes = b''
    rsrc: bytes = b''
    ftype: bytes = b'????'
    creator: bytes = b'????'
    flags: int = 0
    finfo: bytes | None = None          # 16-byte FInfo copied from a source disc


@dataclass
class Folder:
    name: str
    children: list = field(default_factory=list)
    flags: int = 0

    def add(self, item):
        self.children.append(item)
        return item

    def find(self, name):
        for c in self.children:
            if c.name.lower() == name.lower():
                return c
        return None


def _raw_name(name: str, limit: int = 31) -> bytes:
    raw = name.encode('mac_roman')
    if not 0 < len(raw) <= limit:
        raise ValueError(f'HFS name length out of range: {name!r}')
    if b':' in raw:
        raise ValueError(f'HFS names cannot contain ":": {name!r}')
    for ch in raw:
        if ch >= 0x80 or ch in (0x22, 0x27, 0x60):
            raise ValueError(f'HFS name uses a character with special collation: {name!r}')
    return raw


def _sort_key(parent: int, raw: bytes):
    return parent, raw.upper()


def _cat_key(parent: int, raw: bytes, index: bool = False) -> bytes:
    body = b'\0' + struct.pack('>I', parent) + bytes([len(raw)]) + raw
    if index:
        body = body.ljust(37, b'\0')
        return bytes([37]) + body
    key = bytes([len(body)]) + body
    if len(key) & 1:
        key += b'\0'
    return key


def _node(kind: int, height: int, records, flink=0, blink=0) -> bytes:
    out = bytearray(struct.pack('>IIBBHH', flink, blink, kind, height, len(records), 0))
    offsets = []
    for r in records:
        offsets.append(len(out))
        out += r
    offsets.append(len(out))
    if len(out) + 2 * len(offsets) > NODE:
        raise ValueError('B-tree node overflow')
    out += b'\0' * (NODE - len(out))
    for i, off in enumerate(offsets):
        struct.pack_into('>H', out, NODE - 2 * (i + 1), off)
    return bytes(out)


def _header_node(depth, root, leaf_records, first_leaf, last_leaf, max_key, total, free,
                 used_nodes) -> bytes:
    header = struct.pack('>HIIIIHHII', depth, root, leaf_records, first_leaf, last_leaf,
                         NODE, max_key, total, free) + b'\0' * 76
    user = b'\0' * 128
    bitmap = bytearray(NODE - 14 - len(header) - len(user) - 8)
    if used_nodes > len(bitmap) * 8:
        raise ValueError('catalog too large for a single map record')
    for n in range(used_nodes):
        bitmap[n >> 3] |= 0x80 >> (n & 7)
    return _node(1, 0, [header, user, bytes(bitmap)])


def _btree(leaf_items, max_key):
    """leaf_items: sorted [(sort_key, key_bytes_leaf, index_key_bytes, data)] -> nodes."""
    leaves, cur, size = [], [], 14 + 2
    for item in leaf_items:
        rec = item[1] + item[3]
        if len(rec) & 1:
            rec += b'\0'
        if size + len(rec) + 2 > NODE:
            leaves.append(cur)
            cur, size = [], 14 + 2
        cur.append((item, rec))
        size += len(rec) + 2
    if cur:
        leaves.append(cur)
    nodes = [None]                          # node 0 = header
    level = []
    first = len(nodes)
    for i, recs in enumerate(leaves):
        level.append((first + i, recs[0][0][2]))
    leaf_nums = [n for n, _ in level]
    for i, recs in enumerate(leaves):
        flink = leaf_nums[i + 1] if i + 1 < len(leaf_nums) else 0
        blink = leaf_nums[i - 1] if i else 0
        nodes.append(_node(0xFF, 1, [r for _, r in recs], flink, blink))
    height = 1
    while len(level) > 1:
        height += 1
        per = (NODE - 14 - 2) // (38 + 4 + 2)
        groups = [level[i:i + per] for i in range(0, len(level), per)]
        base = len(nodes)
        nums = [base + i for i in range(len(groups))]
        next_level = []
        for i, g in enumerate(groups):
            recs = [k + struct.pack('>I', child) for child, k in g]
            flink = nums[i + 1] if i + 1 < len(nums) else 0
            blink = nums[i - 1] if i else 0
            nodes.append(_node(0, height, recs, flink, blink))
            next_level.append((nums[i], g[0][1]))
        level = next_level
    root = level[0][0] if level else 0
    return nodes, height if leaves else 0, root, leaf_nums


def build_volume(name: str, root: Folder, boot_blocks: bytes = b'', blessed: Folder | None = None,
                 timestamp: int = MAC_EPOCH_2026, pad_to: int = 2048,
                 layout: dict | None = None) -> bytes:
    """Return the volume image. When `layout` is a dict it receives, keyed by
    id(file) for every File, (data fork byte offset, data length, resource
    fork byte offset, resource length) within the image (offset 0 for an
    empty fork)."""
    vol_raw = _raw_name(name, 27)
    # ---- ids and catalog records
    next_id = [16]
    items = []                              # (sort_key, leaf_key, index_key, data)
    files_out = []                          # (File, record placeholder index)
    blessed_id = 0
    counts = dict(files=0, dirs=0)

    def add_record(parent, raw, data):
        items.append([_sort_key(parent, raw), _cat_key(parent, raw), _cat_key(parent, raw, True), data])
        return items[-1]

    def walk(folder: Folder, parent: int, dir_id: int):
        nonlocal blessed_id
        raw = vol_raw if dir_id == 2 else _raw_name(folder.name)
        if folder is blessed:
            blessed_id = dir_id
        valence = len(folder.children)
        dinfo = struct.pack('>hhhhH', 0, 0, 0, 0, folder.flags) + b'\0' * 6   # frRect, frFlags
        rec = struct.pack('>BBHHI', 1, 0, 0, valence, dir_id) + struct.pack('>III', timestamp, timestamp, 0)
        rec += dinfo[:16] + b'\0' * 16 + b'\0' * 16
        add_record(parent, raw, rec)
        thread = struct.pack('>BB', 3, 0) + b'\0' * 8 + struct.pack('>I', parent) + \
            (bytes([len(raw)]) + raw).ljust(32, b'\0')
        add_record(dir_id, b'', thread)
        names = set()
        for child in folder.children:
            craw = _raw_name(child.name)
            if craw.upper() in names:
                raise ValueError(f'duplicate name in {folder.name!r}: {child.name!r}')
            names.add(craw.upper())
            if isinstance(child, Folder):
                counts['dirs'] += 1
                cid = next_id[0]
                next_id[0] += 1
                walk(child, dir_id, cid)
            else:
                counts['files'] += 1
                fid = next_id[0]
                next_id[0] += 1
                entry = add_record(dir_id, craw, None)
                files_out.append((child, fid, entry))
    walk(root, 1, 2)
    root_files = sum(1 for c in root.children if isinstance(c, File))
    root_dirs = sum(1 for c in root.children if isinstance(c, Folder))
    items.sort(key=lambda it: it[0])

    # ---- allocation geometry
    fork_bytes = sum(len(f.data) + len(f.rsrc) for f, _i, _e in files_out)
    block = 512
    while (fork_bytes + 4 * 1024 * 1024) // block > 60000:
        block *= 2
    def blocks_for(n):
        return (n + block - 1) // block
    # catalog size: estimate nodes from record bytes (leaf + index + header + slack)
    leaf_bytes = sum(len(it[1]) + 102 + 4 for it in items)
    est_nodes = leaf_bytes // (NODE - 64) + 8
    est_nodes += est_nodes // 8 + 4
    cat_blocks = blocks_for(est_nodes * NODE)
    ext_blocks = blocks_for(NODE * 4)
    data_blocks = sum(blocks_for(len(f.data)) + blocks_for(len(f.rsrc)) for f, _i, _e in files_out)
    total_alloc = ext_blocks + cat_blocks + data_blocks + 4
    bitmap_sectors = (total_alloc + 4095) // 4096
    al_bl_st = 3 + bitmap_sectors
    # ---- assign extents
    cursor = 0
    ext_start = cursor; cursor += ext_blocks
    cat_start = cursor; cursor += cat_blocks
    placements = []
    for f, fid, entry in files_out:
        d0 = cursor if f.data else 0
        db = blocks_for(len(f.data)); cursor += db
        r0 = cursor if f.rsrc else 0
        rb = blocks_for(len(f.rsrc)); cursor += rb
        placements.append((f, d0, db, r0, rb))
        if f.finfo:
            finfo = bytearray(f.finfo[:16])
            finfo[10:14] = b'\0\0\0\0'           # location: let the Finder place it
        else:
            finfo = bytearray(struct.pack('>4s4sH', f.ftype, f.creator, f.flags) + b'\0' * 6)
        rec = struct.pack('>BBBB', 2, 0, 0, 0) + bytes(finfo)
        rec += struct.pack('>IHII', fid, 0, len(f.data), db * block)
        rec += struct.pack('>HII', 0, len(f.rsrc), rb * block)
        rec += struct.pack('>III', timestamp, timestamp, 0) + b'\0' * 16 + struct.pack('>H', 0)
        rec += struct.pack('>HHHHHH', d0 if db else 0, db, 0, 0, 0, 0)
        rec += struct.pack('>HHHHHH', r0 if rb else 0, rb, 0, 0, 0, 0)
        rec += b'\0' * 4
        assert len(rec) == 102, len(rec)
        entry[3] = rec
    used_alloc = cursor
    if used_alloc > 65535:
        raise ValueError('volume needs more than 65535 allocation blocks')

    # ---- catalog tree
    nodes, depth, root_node, leaf_nums = _btree(items, 37)
    cat_total = cat_blocks * block // NODE
    if len(nodes) > cat_total:
        raise ValueError(f'catalog estimate too small ({len(nodes)} > {cat_total} nodes)')
    nodes[0] = _header_node(depth, root_node, len(items), leaf_nums[0] if leaf_nums else 0,
                            leaf_nums[-1] if leaf_nums else 0, 37, cat_total,
                            cat_total - len(nodes), len(nodes))
    catalog = b''.join(nodes).ljust(cat_blocks * block, b'\0')
    ext_total = ext_blocks * block // NODE
    extents = _header_node(0, 0, 0, 0, 0, 7, ext_total, ext_total - 1, 1).ljust(ext_blocks * block, b'\0')

    # ---- image
    total_alloc = used_alloc
    vol_bytes = al_bl_st * 512 + total_alloc * block + 1024
    vol_bytes += (-vol_bytes) % pad_to
    img = bytearray(vol_bytes)
    if boot_blocks:
        if len(boot_blocks) != 1024 or boot_blocks[:2] != b'LK':
            raise ValueError('boot blocks must be 1024 bytes starting with LK')
        img[0:1024] = boot_blocks
    def put(alloc, payload):
        off = al_bl_st * 512 + alloc * block
        img[off:off + len(payload)] = payload
    put(ext_start, extents)
    put(cat_start, catalog)
    for f, d0, db, r0, rb in placements:
        if db:
            put(d0, f.data)
        if rb:
            put(r0, f.rsrc)
        if layout is not None:
            layout[id(f)] = (al_bl_st * 512 + d0 * block if db else 0, len(f.data),
                             al_bl_st * 512 + r0 * block if rb else 0, len(f.rsrc))
    bitmap = bytearray(bitmap_sectors * 512)
    for b in range(used_alloc):
        bitmap[b >> 3] |= 0x80 >> (b & 7)
    img[3 * 512:3 * 512 + len(bitmap)] = bitmap
    mdb = bytearray(512)
    struct.pack_into('>2sIIHHHHHIIHIH', mdb, 0, b'BD', timestamp, timestamp, 0x8100,
                     root_files, 3, 0, total_alloc, block, block * 4, al_bl_st, next_id[0], 0)
    mdb[36] = len(vol_raw)
    mdb[37:37 + len(vol_raw)] = vol_raw
    struct.pack_into('>IHIIIHII', mdb, 64, 0, 0, 0, block * 4, block * 4, root_dirs,
                     counts['files'], counts['dirs'])
    struct.pack_into('>I', mdb, 92, blessed_id)
    struct.pack_into('>HHH', mdb, 124, 0, 0, 0)
    struct.pack_into('>I', mdb, 130, len(extents))
    struct.pack_into('>HH', mdb, 134, ext_start, ext_blocks)
    struct.pack_into('>I', mdb, 146, len(catalog))
    struct.pack_into('>HH', mdb, 150, cat_start, cat_blocks)
    img[1024:1536] = mdb
    alt = al_bl_st * 512 + total_alloc * block
    img[alt:alt + 512] = mdb
    return bytes(img)
