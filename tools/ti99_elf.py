#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""ELF32 big-endian helpers for the banked TI-99/4A TMS9900 build.

The old TMS9900 binutils shipped with TI99-GCC 1.10 ignores ``--gc-sections``.
These helpers compute section reachability from relocations and use objcopy to
remove unreachable function/data sections before final linking.  The TI-99
runtime and game code are built with ``-ffunction-sections -fdata-sections`` so
unused feature code does not consume the cartridge ROM.
"""
from __future__ import annotations

import shutil
import struct
import subprocess
from collections import defaultdict
from pathlib import Path


def parse_elf32_be(path: Path) -> dict:
    """Parse an ELF32 big-endian relocatable object or executable."""
    path = Path(path)
    data = path.read_bytes()
    if len(data) < 52 or data[:4] != b'\x7fELF' or data[4] != 1 or data[5] != 2:
        raise ValueError(f'{path.name}: expected a big-endian ELF32 file')
    shoff = struct.unpack_from('>I', data, 32)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('>HHH', data, 46)
    if shentsize < 40 or shoff + shentsize * shnum > len(data):
        raise ValueError(f'{path.name}: corrupt ELF section header table')
    sections = []
    fields = ('name', 'type', 'flags', 'addr', 'offset', 'size',
              'link', 'info', 'addralign', 'entsize')
    for index in range(shnum):
        values = struct.unpack_from('>10I', data, shoff + index * shentsize)
        sec = dict(zip(fields, values))
        sections.append(sec)
    if shstrndx >= len(sections):
        raise ValueError(f'{path.name}: invalid section-name table index')
    strtab = sections[shstrndx]

    def read_name(base: int) -> str:
        if base >= len(data):
            return ''
        end = data.find(b'\0', base)
        if end < 0:
            end = len(data)
        return data[base:end].decode('latin1')

    for sec in sections:
        sec['name_str'] = read_name(strtab['offset'] + sec['name'])

    symbols = []
    for sec in sections:
        if sec['type'] != 2:  # SHT_SYMTAB
            continue
        if sec['entsize'] < 16 or sec['link'] >= len(sections):
            continue
        names = sections[sec['link']]
        for off in range(sec['offset'], sec['offset'] + sec['size'], sec['entsize']):
            name, value, size, info, other, shndx = struct.unpack_from('>IIIBBH', data, off)
            text = read_name(names['offset'] + name)
            symbols.append({
                'name': text, 'value': value, 'size': size,
                'info': info, 'bind': info >> 4, 'type': info & 15,
                'other': other, 'shndx': shndx,
            })

    relocs = []
    for sec in sections:
        if sec['type'] not in (4, 9):  # SHT_RELA / SHT_REL
            continue
        target = sec['info']
        if target >= len(sections):
            continue
        step = 12 if sec['type'] == 4 else 8
        if step and sec['entsize'] and sec['entsize'] != step:
            step = sec['entsize']
        for off in range(sec['offset'], sec['offset'] + sec['size'], step):
            if sec['type'] == 4:
                r_offset, r_info, addend = struct.unpack_from('>IIi', data, off)
            else:
                r_offset, r_info = struct.unpack_from('>II', data, off)
                addend = 0
            relocs.append({
                'target': target, 'symidx': r_info >> 8,
                'rtype': r_info & 0xff, 'offset': r_offset, 'addend': addend,
            })
    return {'path': path, 'data': data, 'sections': sections,
            'symbols': symbols, 'relocs': relocs}


def global_definitions(parsed_objects: list[dict]) -> dict[str, tuple[int, int, dict]]:
    """Map global symbol name -> (object index, section index, symbol dict)."""
    result = {}
    for oi, obj in enumerate(parsed_objects):
        shnum = len(obj['sections'])
        for sym in obj['symbols']:
            if sym['bind'] not in (1, 2) or not sym['name']:
                continue
            if 0 < sym['shndx'] < shnum:
                result.setdefault(sym['name'], (oi, sym['shndx'], sym))
    return result


def reachable_sections(parsed_objects: list[dict], root_names: set[str]
                       ) -> tuple[set[tuple[int, int]], set[str]]:
    """Return reachable (object index, section index) pairs and unresolved names."""
    defs = global_definitions(parsed_objects)
    reloc_targets: dict[tuple[int, int], list[int]] = defaultdict(list)
    for oi, obj in enumerate(parsed_objects):
        for rel in obj['relocs']:
            reloc_targets[(oi, rel['target'])].append(rel['symidx'])

    reach: set[tuple[int, int]] = set()
    work: list[tuple[int, int]] = []
    unresolved: set[str] = set()
    for oi, obj in enumerate(parsed_objects):
        shnum = len(obj['sections'])
        for sym in obj['symbols']:
            if sym['name'] not in root_names:
                continue
            if 0 < sym['shndx'] < shnum:
                sid = (oi, sym['shndx'])
                if sid not in reach:
                    reach.add(sid)
                    work.append(sid)

    while work:
        oi, shndx = work.pop()
        obj = parsed_objects[oi]
        symbols = obj['symbols']
        shnum = len(obj['sections'])
        for symidx in reloc_targets.get((oi, shndx), ()):
            if symidx >= len(symbols):
                continue
            sym = symbols[symidx]
            dest = None
            if sym['bind'] == 0:  # local symbol
                if 0 < sym['shndx'] < shnum:
                    dest = (oi, sym['shndx'])
            else:
                dest = defs.get(sym['name'])
                if dest is not None:
                    dest = (dest[0], dest[1])
                elif 0 < sym['shndx'] < shnum:
                    dest = (oi, sym['shndx'])
                elif sym['name']:
                    unresolved.add(sym['name'])
            if dest is not None and dest not in reach:
                reach.add(dest)
                work.append(dest)
    return reach, unresolved


def prune_object(objcopy: Path, parsed: dict, keep_sections: set[int],
                 output: Path) -> None:
    """Copy an object removing unreachable allocated sections via objcopy."""
    sections = parsed['sections']
    remove_indices = set()
    for idx, sec in enumerate(sections):
        if idx in keep_sections:
            continue
        if sec['flags'] & 0x2:  # SHF_ALLOC
            # Keep empty placeholder sections; they are harmless and some
            # legacy linker scripts expect them to exist.
            if sec['size'] > 0:
                remove_indices.add(idx)
    # Remove relocation sections attached to removed target sections too.
    for idx, sec in enumerate(sections):
        if sec['type'] in (4, 9) and sec['info'] in remove_indices:
            remove_indices.add(idx)

    remove_names = []
    seen = set()
    for idx in sorted(remove_indices):
        name = sections[idx]['name_str']
        if name and name not in seen:
            seen.add(name)
            remove_names.append(name)
    if not remove_names:
        shutil.copyfile(parsed['path'], output)
        return
    command = [str(objcopy)]
    for name in remove_names:
        command.append(f'--remove-section={name}')
    command.extend([str(parsed['path']), str(output)])
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not Path(output).is_file():
        raise ValueError(
            f'TI-99 section pruning failed for {parsed["path"].name}:\n'
            + result.stderr.decode('utf-8', 'replace')[-3000:]
            + result.stdout.decode('utf-8', 'replace')[-1000:])


def linked_symbol_values(parsed: dict) -> dict[str, int]:
    """Return global symbol values from a linked ELF executable."""
    result = {}
    shnum = len(parsed['sections'])
    for sym in parsed['symbols']:
        if sym['bind'] not in (1, 2) or not sym['name']:
            continue
        if 0 < sym['shndx'] < shnum:
            result.setdefault(sym['name'], sym['value'])
    return result
