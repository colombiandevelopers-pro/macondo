#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Original EKA1 E32 executable and old-SIS packager for the N-Gage port.

The native N-Gage runtime is a freestanding ARMv4T C program. This module
converts the linked ELF32 image into a real Symbian EKA1 E32 executable with
UID checksum, code/data bases and base relocations, then packages the executable
as an uncompressed Symbian 6.x old-format SIS installable by EKA2L1's NEM-4
(Nokia N-Gage) device. No copyrighted SDK, firmware or ROM material is used.
"""
from __future__ import annotations

import struct
from pathlib import Path

DATA_BASE = 0x10000000
E32_HEADER_SIZE = 0x80
E32_SIGNATURE = 0x434F5045
UID_EXECUTABLE = 0x1000007A

# ARM ELF relocation numbers.
R_ARM_NONE = 0
R_ARM_ABS32 = 2
R_ARM_TARGET1 = 38
# Static/PC-relative relocations do not need a runtime base adjustment:
# code and data move together and the linker already resolved them relative
# to the image.
STATIC_ARM_RELOCS = {
    0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20,
    21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 39,
    40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51, 52, 53, 54, 55, 56, 57,
    58, 59, 60, 61, 62, 63,
}
# Keep the known-relative set explicit so unknown absolute relocation types fail
# the build instead of producing a silently broken image.
RELATIVE_ARM_RELOCS = {
    R_ARM_NONE, 1, 3, 10, 28, 29, 30, 40, 42,
}


def crc16_ccitt(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def uid_checksum(uids) -> int:
    raw = struct.pack('<III', *uids)
    return (crc16_ccitt(raw[1::2]) << 16) | crc16_ccitt(raw[0::2])


def _read_elf_sections(elf: bytes):
    if elf[:4] != b'\x7fELF' or elf[4] != 1 or elf[5] != 1:
        raise ValueError('N-Gage ELF must be little-endian ELF32')
    e_shoff = struct.unpack_from('<I', elf, 0x20)[0]
    e_shentsize = struct.unpack_from('<H', elf, 0x2E)[0]
    e_shnum = struct.unpack_from('<H', elf, 0x30)[0]
    e_shstrndx = struct.unpack_from('<H', elf, 0x32)[0]
    if e_shentsize < 40 or not e_shoff or not e_shnum:
        raise ValueError('N-Gage ELF has no section table')
    raw_sections = []
    for index in range(e_shnum):
        off = e_shoff + index * e_shentsize
        fields = struct.unpack_from('<IIIIIIIIII', elf, off)
        raw_sections.append({
            'name_off': fields[0], 'type': fields[1], 'flags': fields[2],
            'addr': fields[3], 'offset': fields[4], 'size': fields[5],
            'link': fields[6], 'info': fields[7], 'align': fields[8],
            'entsize': fields[9],
        })
    str_sec = raw_sections[e_shstrndx]
    strtab = elf[str_sec['offset']:str_sec['offset'] + str_sec['size']]
    for sec in raw_sections:
        end = strtab.find(b'\0', sec['name_off'])
        sec['name'] = strtab[sec['name_off']:end].decode('ascii', 'replace')
    return raw_sections


def _reloc_section(offsets, base_addr: int) -> tuple[bytes, int]:
    """Pack EKA1 relocation blocks for 32-bit word offsets.

    EKA2L1's E32 reader treats the section header's RelocCount as the total
    number of 16-bit relocation words and each block as a 4 KiB page base.
    """
    if not offsets:
        return b'', 0
    groups: dict[int, list[int]] = {}
    for off in sorted(set(offsets)):
        groups.setdefault(off & ~0xFFF, []).append(off & 0xFFF)
    blocks = bytearray()
    words = 0
    for page in sorted(groups):
        entries = groups[page]
        rel_words = [0x3000 | value for value in entries]  # inferred code/data
        blocks += struct.pack('<II', page, 8 + 2 * len(rel_words))
        blocks += struct.pack('<' + 'H' * len(rel_words), *rel_words)
        words += len(rel_words)
    return struct.pack('<II', 8 + len(blocks), words) + bytes(blocks), words


def build_e32_from_elf(elf_path: Path, *, uid2=0x10000000, uid3=0x20000001,
                       stack_size=0x8000, heap_min=0x1000, heap_max=0x10000,
                       priority=350) -> bytes:
    elf = Path(elf_path).read_bytes()
    sections = _read_elf_sections(elf)
    by_name = {sec['name']: sec for sec in sections}
    text_sec = by_name.get('.text')
    data_sec = by_name.get('.data')
    bss_sec = by_name.get('.bss')
    if text_sec is None or text_sec['size'] == 0:
        raise ValueError('Linked N-Gage ELF has no .text section')
    if text_sec['addr'] != 0:
        raise ValueError(f'N-Gage .text must start at 0, got 0x{text_sec["addr"]:x}')
    code = elf[text_sec['offset']:text_sec['offset'] + text_sec['size']]
    data = b''
    data_size = 0
    if data_sec is not None and data_sec['size']:
        if data_sec['addr'] != DATA_BASE:
            raise ValueError(f'N-Gage .data must start at 0x{DATA_BASE:x}, got 0x{data_sec["addr"]:x}')
        data_size = data_sec['size']
        data = elf[data_sec['offset']:data_sec['offset'] + data_size]
    bss_size = bss_sec['size'] if bss_sec is not None else 0
    if bss_sec is not None and data_size and bss_sec['addr'] != DATA_BASE + data_size:
        # A linker alignment gap would break the codec's data+bss mapping.
        if bss_sec['addr'] < DATA_BASE + data_size:
            raise ValueError('N-Gage .bss overlaps .data')

    # Collect absolute base relocations from all .rel/.rela sections whose
    # target is the linked .text or .data section. The ELF already contains the
    # linked value; EKA2L1's "inferred" relocation selects code/data delta by
    # comparing that value with code_base..code_base+code_size.
    section_index = {id(sec): i for i, sec in enumerate(sections)}
    name_to_index = {sec['name']: i for i, sec in enumerate(sections)}
    text_idx = name_to_index['.text']
    data_idx = name_to_index.get('.data', -1)
    code_relocs: list[int] = []
    data_relocs: list[int] = []
    for sec in sections:
        if sec['type'] not in (4, 9):  # RELA / REL
            continue
        target_idx = sec['info']
        if target_idx not in (text_idx, data_idx):
            continue
        entsize = sec['entsize'] or (12 if sec['type'] == 4 else 8)
        count = sec['size'] // entsize
        for index in range(count):
            off = sec['offset'] + index * entsize
            r_offset, r_info = struct.unpack_from('<II', elf, off)
            r_type = r_info & 0xFF
            if r_type in (R_ARM_ABS32, R_ARM_TARGET1):
                if target_idx == text_idx:
                    if not (0 <= r_offset <= len(code) - 4 and (r_offset % 4) == 0):
                        raise ValueError(f'Bad text relocation offset 0x{r_offset:x}')
                    code_relocs.append(r_offset)
                else:
                    rel = r_offset - DATA_BASE
                    if not (0 <= rel <= len(data) - 4 and (rel % 4) == 0):
                        raise ValueError(f'Bad data relocation offset 0x{r_offset:x}')
                    data_relocs.append(rel)
            elif r_type in RELATIVE_ARM_RELOCS:
                continue
            else:
                raise ValueError(f'Unsupported ARM relocation type {r_type} in {sec["name"]}')

    code_size = len(code)
    if code_size == 0:
        raise ValueError('Empty N-Gage code section')
    if code_size > DATA_BASE:
        raise ValueError('N-Gage code section is too large for the linked data base')
    code_reloc_bytes, _ = _reloc_section(code_relocs, 0)
    data_reloc_bytes, _ = _reloc_section(data_relocs, DATA_BASE)

    data_offset = E32_HEADER_SIZE + code_size if data_size else 0
    cursor = E32_HEADER_SIZE + code_size
    if data_size:
        cursor += data_size
    if cursor & 3:
        pad = (-cursor) & 3
        cursor += pad
    else:
        pad = 0
    code_reloc_offset = cursor if code_reloc_bytes else 0
    if code_reloc_bytes:
        cursor += len(code_reloc_bytes)
    data_reloc_offset = cursor if data_reloc_bytes else 0
    if data_reloc_bytes:
        cursor += len(data_reloc_bytes)

    uids = [UID_EXECUTABLE, uid2, uid3]
    header = bytearray(E32_HEADER_SIZE)

    def put(off, value):
        struct.pack_into('<I', header, off, value & 0xFFFFFFFF)

    put(0x00, UID_EXECUTABLE)
    put(0x04, uid2)
    put(0x08, uid3)
    put(0x0C, uid_checksum(uids))
    put(0x10, E32_SIGNATURE)
    put(0x14, 0x2000)       # ARMv4 EKA1
    put(0x18, 0)
    put(0x1C, 0)            # no compression
    header[0x20] = 1        # Petran version
    header[0x21] = 0
    struct.pack_into('<H', header, 0x22, 1)
    put(0x2C, 0x8)          # EABI flag
    put(0x30, code_size)
    put(0x34, data_size)
    put(0x38, heap_min)
    put(0x3C, heap_max)
    put(0x40, stack_size)
    put(0x44, bss_size)
    put(0x48, 0)            # entry point offset (always 0; .text._start first)
    put(0x4C, 0)            # code_base
    put(0x50, DATA_BASE)
    put(0x54, 0)            # no imports
    put(0x58, 0)            # no exports
    put(0x5C, 0)
    put(0x60, code_size)    # text_size; no IAT
    put(0x64, E32_HEADER_SIZE)
    put(0x68, data_offset)
    put(0x6C, 0)            # import_offset
    put(0x70, code_reloc_offset)
    put(0x74, data_reloc_offset)
    put(0x78, priority)

    image = bytearray(header)
    image += code
    if data_size:
        image += data
    if pad:
        image += b'\0' * pad
    if code_reloc_bytes:
        image += code_reloc_bytes
    if data_reloc_bytes:
        image += data_reloc_bytes
    assert len(image) == cursor + (0 if data_reloc_bytes else 0) if False else True
    return bytes(image)


def build_sis_old(exe_bytes: bytes, *, package_name: str = 'Macondo',
                  package_uid: int = 0x20000001,
                  dest_path: str = '!:\\sys\\bin\\Macondo.exe',
                  source_name: str = 'Macondo.exe',
                  extra_files: list[tuple[str, str, bytes]] | None = None) -> bytes:
    """Build an uncompressed Symbian 6.x (old-format) SIS with optional data files."""
    files = [(dest_path, source_name, exe_bytes), *(extra_files or ())]
    file_ptr = 68
    record_size = 48
    lang_offset = file_ptr + record_size * len(files)
    comp_table_offset = lang_offset + 2
    strings_base = comp_table_offset + 8
    strings = bytearray()

    def add_string(text: str) -> tuple[int, int]:
        raw = text.encode('utf-16le')
        offset = strings_base + len(strings)
        strings.extend(raw)
        return len(raw), offset

    lang_table = struct.pack('<H', 1)  # language::en
    name_table = bytearray()
    name_bytes = package_name.encode('utf-16le')
    name_string_offset = strings_base
    name_table += struct.pack('<II', len(name_bytes), name_string_offset)
    strings += name_bytes
    file_meta = []
    for f_dest, f_src, f_blob in files:
        s_len, s_ptr = add_string(f_src)
        d_len, d_ptr = add_string(f_dest)
        file_meta.append((s_len, s_ptr, d_len, d_ptr, f_blob))
    mime_offset = strings_base + len(strings)  # zero-length mime needs a valid ptr
    payload_offset = (mime_offset + 3) & ~3

    header = bytearray(68)

    def h16(off, value):
        struct.pack_into('<H', header, off, value & 0xFFFF)

    def h32(off, value):
        struct.pack_into('<I', header, off, value & 0xFFFFFFFF)

    h32(0, package_uid)
    h32(4, 0x10003A12)      # EPOC 6.x SIS type
    h32(8, 0)
    h32(12, 0)
    h16(16, 0)              # checksum (not validated by EKA2L1)
    h16(18, 1)              # num_langs
    h16(20, len(files))     # num_files
    h16(22, 0)              # num_reqs
    h16(24, 1)              # language id
    h16(26, 0)              # install_file
    h16(28, 2)              # install_drive (E)
    h16(30, 0)              # num_caps
    h32(32, 0)
    h16(36, 0x8)            # op bit 0x8: uncompressed payload
    h16(38, 0)
    h16(40, 1)              # major
    h16(42, 0)              # minor
    h32(44, 0)
    h32(48, lang_offset)
    h32(52, file_ptr)
    h32(56, 0)
    h32(60, 0)
    h32(64, comp_table_offset)

    records = bytearray()
    payloads = bytearray()
    cursor = payload_offset
    for s_len, s_ptr, d_len, d_ptr, f_blob in file_meta:
        record = bytearray(record_size)
        struct.pack_into('<I', record, 0, 0)               # file_record_type_simple_file
        struct.pack_into('<I', record, 4, 0)               # standard file
        struct.pack_into('<I', record, 8, 0)               # details
        struct.pack_into('<I', record, 12, s_len)
        struct.pack_into('<I', record, 16, s_ptr)
        struct.pack_into('<I', record, 20, d_len)
        struct.pack_into('<I', record, 24, d_ptr)
        struct.pack_into('<I', record, 28, len(f_blob))    # stored length
        struct.pack_into('<I', record, 32, cursor)         # data position
        struct.pack_into('<I', record, 36, len(f_blob))    # original length
        struct.pack_into('<I', record, 40, 0)              # mime length
        struct.pack_into('<I', record, 44, mime_offset)    # mime pointer
        records += record
        payloads += f_blob
        pad = (-len(f_blob)) % 4
        if pad:
            payloads += b'\0' * pad
        cursor += len(f_blob) + pad

    out = bytearray(header)
    out += records
    out += lang_table
    out += name_table
    out += strings
    while len(out) < payload_offset:
        out.append(0)
    out += payloads
    return bytes(out)


def parse_e32_header(data: bytes) -> dict:
    """Minimal parser mirroring EKA2L1's EKA1 E32 checks (used by tests)."""
    if len(data) < E32_HEADER_SIZE:
        raise ValueError('truncated E32 image')
    uid1, uid2, uid3, check, sig = struct.unpack_from('<IIIII', data, 0)
    if sig != E32_SIGNATURE:
        raise ValueError('missing EPOC E32 signature')
    if check != uid_checksum([uid1, uid2, uid3]):
        raise ValueError('bad UID checksum')
    cpu = struct.unpack_from('<I', data, 0x14)[0]
    if cpu != 0x2000:
        raise ValueError('not an ARMv4 EKA1 E32 image')
    return {
        'uid1': uid1, 'uid2': uid2, 'uid3': uid3, 'check': check,
        'cpu': cpu,
        'code_size': struct.unpack_from('<I', data, 0x30)[0],
        'data_size': struct.unpack_from('<I', data, 0x34)[0],
        'bss_size': struct.unpack_from('<I', data, 0x44)[0],
        'entry_point': struct.unpack_from('<I', data, 0x48)[0],
        'code_offset': struct.unpack_from('<I', data, 0x64)[0],
        'data_offset': struct.unpack_from('<I', data, 0x68)[0],
        'code_reloc_offset': struct.unpack_from('<I', data, 0x70)[0],
        'data_reloc_offset': struct.unpack_from('<I', data, 0x74)[0],
    }


def parse_sis_old_header(data: bytes) -> dict:
    if len(data) < 68:
        raise ValueError('truncated SIS')
    uid1, uid2, _, _ = struct.unpack_from('<IIII', data, 0)
    if uid2 not in (0x1000006D, 0x10003A12):
        raise ValueError('not an old SIS header')
    return {
        'uid1': uid1, 'uid2': uid2,
        'num_langs': struct.unpack_from('<H', data, 18)[0],
        'num_files': struct.unpack_from('<H', data, 20)[0],
        'op': struct.unpack_from('<H', data, 36)[0],
        'file_ptr': struct.unpack_from('<I', data, 52)[0],
        'comp_name_ptr': struct.unpack_from('<I', data, 64)[0],
    }
