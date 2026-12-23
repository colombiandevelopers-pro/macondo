#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Turn a statically linked PowerPC ELF (devkitPPC, -fPIC, linked at 0 with
--emit-relocs) into a flat Pippin game image plus its relocation table.

The image is every allocated section laid out at its link address; the bss
follows the initialised part and is cleared by the boot code. The relocation
table lists the image offsets of the 32-bit words that hold image addresses
(every R_PPC_ADDR32 against a section symbol); the boot code adds the load
address to each of them. Code must be position-independent: absolute ADDR16
relocations are an error.

    elfimage.py game.elf game.img game.rel
"""
from __future__ import annotations

import struct
import sys
from pathlib import Path

R_PPC_ADDR32 = 1
R_PPC_ADDR16_LO, R_PPC_ADDR16_HI, R_PPC_ADDR16_HA = 4, 5, 6
SHT_SYMTAB, SHT_RELA, SHT_NOBITS = 2, 4, 8
SHF_ALLOC = 2


class ImageError(ValueError):
    pass


class Elf:
    def __init__(self, data: bytes):
        if data[:4] != b'\x7fELF' or data[4] != 1 or data[5] != 2:
            raise ImageError('expected a 32-bit big-endian ELF')
        self.data = data
        (self.type, self.machine, _v, self.entry, _ph, shoff, _f, _eh, _phes, _phn,
         shentsize, shnum, shstrndx) = struct.unpack_from('>HHIIIIIHHHHHH', data, 16)
        if self.machine != 20:
            raise ImageError('ELF machine is not PowerPC')
        self.sections = []
        for i in range(shnum):
            f = struct.unpack_from('>IIIIIIIIII', data, shoff + i * shentsize)
            self.sections.append(dict(name_off=f[0], type=f[1], flags=f[2], addr=f[3], offset=f[4],
                                      size=f[5], link=f[6], info=f[7], align=f[8], entsize=f[9]))
        strtab = self.sections[shstrndx]
        for s in self.sections:
            s['name'] = self.cstr(strtab['offset'] + s['name_off'])
        self.symbols = []
        for s in self.sections:
            if s['type'] == SHT_SYMTAB:
                names = self.sections[s['link']]
                for off in range(s['offset'], s['offset'] + s['size'], 16):
                    nm, value, size, info, _other, shndx = struct.unpack_from('>IIIBBH', data, off)
                    self.symbols.append(dict(name=self.cstr(names['offset'] + nm), value=value,
                                             size=size, info=info, shndx=shndx))

    def cstr(self, off):
        end = self.data.index(b'\0', off)
        return self.data[off:end].decode('latin-1')

    def symbol(self, name):
        for s in self.symbols:
            if s['name'] == name:
                return s
        return None


def _alloc_sections(elf: Elf):
    alloc = [s for s in elf.sections if s['flags'] & SHF_ALLOC and s['size']]
    if not alloc:
        raise ImageError('no allocated sections')
    if min(s['addr'] for s in alloc) != 0:
        raise ImageError('the image must be linked at address 0')
    return alloc


def build_image(elf: Elf):
    """(initialised image bytes, total size with bss)."""
    alloc = _alloc_sections(elf)
    init_end = max((s['addr'] + s['size'] for s in alloc if s['type'] != SHT_NOBITS), default=0)
    total = max(s['addr'] + s['size'] for s in alloc)
    image = bytearray(init_end)
    for s in alloc:
        if s['type'] != SHT_NOBITS:
            image[s['addr']:s['addr'] + s['size']] = elf.data[s['offset']:s['offset'] + s['size']]
        elif s['addr'] < init_end:
            raise ImageError(f'bss section {s["name"]} lies inside initialised data')
    return bytes(image), total


def collect_relocs(elf: Elf):
    """Offsets of the 32-bit words in the image that hold image addresses."""
    alloc_ids = {id(s) for s in _alloc_sections(elf)}
    words = set()
    for rs in elf.sections:
        if rs['type'] != SHT_RELA:
            continue
        target = elf.sections[rs['info']]
        if id(target) not in alloc_ids:
            continue
        symtab = elf.sections[rs['link']]
        for off in range(rs['offset'], rs['offset'] + rs['size'], 12):
            r_off, r_info, _addend = struct.unpack_from('>IIi', elf.data, off)
            rtype, symi = r_info & 0xFF, r_info >> 8
            sym_off = symtab['offset'] + symi * 16
            shndx = struct.unpack_from('>H', elf.data, sym_off + 14)[0]
            absolute = shndx == 0xFFF1
            where = target['addr'] + r_off if elf.type == 1 else r_off
            if rtype == R_PPC_ADDR32:
                if not absolute and shndx != 0:
                    if where % 4:
                        raise ImageError(f'unaligned relocation at 0x{where:x}')
                    words.add(where)
            elif rtype in (R_PPC_ADDR16_LO, R_PPC_ADDR16_HI, R_PPC_ADDR16_HA) and not absolute:
                raise ImageError(f'absolute ADDR16 relocation at 0x{where:x} ({target["name"]}); '
                                 'compile with -fPIC')
    return sorted(words)


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument('elf', type=Path)
    ap.add_argument('image', type=Path)
    ap.add_argument('relocs', type=Path)
    args = ap.parse_args(argv)
    elf = Elf(args.elf.read_bytes())
    image, total = build_image(elf)
    relocs = collect_relocs(elf)
    args.image.write_bytes(image)
    args.relocs.write_bytes(struct.pack(f'>{len(relocs)}I', *relocs))
    print(f'{args.image}: {len(image)} bytes ({total} with bss), {len(relocs)} relocations')
    return 0


if __name__ == '__main__':
    sys.exit(main())
