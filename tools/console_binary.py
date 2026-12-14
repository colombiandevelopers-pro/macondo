# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Console binary validation and Jaguar COFF packaging (no external modules)."""
import struct


def elf32_sections(data):
    if len(data) < 52 or data[:4] != b'\x7fELF' or data[4] != 1 or data[5] not in (1, 2):
        raise ValueError('Expected a 32-bit ELF executable.')
    endian = '<' if data[5] == 1 else '>'
    machine = struct.unpack_from(endian + 'H', data, 18)[0]
    entry = struct.unpack_from(endian + 'I', data, 24)[0]
    offset = struct.unpack_from(endian + 'I', data, 32)[0]
    size, count, strings_index = struct.unpack_from(endian + 'HHH', data, 46)
    if size != 40 or strings_index >= count or offset + size * count > len(data):
        raise ValueError('Invalid ELF section table.')
    headers = [struct.unpack_from(endian + '10I', data, offset + i * size) for i in range(count)]
    names = headers[strings_index]
    strings = data[names[4]:names[4] + names[5]]
    sections = {}
    for h in headers:
        if h[0] >= len(strings):
            raise ValueError('Invalid ELF section name.')
        end = strings.find(b'\0', h[0])
        if end < 0:
            raise ValueError('Unterminated ELF section name.')
        name = strings[h[0]:end].decode('ascii')
        if h[1] != 8 and h[4] + h[5] > len(data):
            raise ValueError('ELF section extends beyond end of file.')
        sections[name] = {'type': h[1], 'flags': h[2], 'address': h[3], 'offset': h[4], 'size': h[5]}
    return machine, entry, sections


def validate_native_console_artifact(data, port, elf_data=None):
    """Reject real VM/P-code links from normal console-ROM exports.

    This checks symbol names and marker strings in ELF/COFF/ROM data. It complements
    (rather than replaces) the build routing: native builders must also omit vm.c,
    pcode_memory.c and embedded P-code headers from their source/object lists.
    """
    forbidden = (
        b'PCodeHeader', b'MACONDO_PCODE', b'MACONDO_PCODE_SIZE', b'vm_load_pcode',
        b'vm_step_frame', b'vm_render_frame', b'vm_execute_event', b'vm_run',
        b'pcode_memory', b'maco_vm', b'MacondoVM', b'MACONDO_PCODE',
    )
    blob = data if elf_data is None else elf_data
    found = [marker.decode('ascii') for marker in forbidden if marker.lower() in blob.lower()]
    if found:
        raise ValueError(f'{port} native artifact contains VM/P-code marker(s): {", ".join(sorted(set(found)))}')
    return True


def validate_native_elf(data, port):
    machine, entry, sections = elf32_sections(data)
    expected = {'dreamcast': (42, 1), 'saturn': (42, 2), 'n64': (8, 2), 'jaguar': (4, 2), 'neogeo': (4, 2)}
    if (machine, data[5]) != expected[port]:
        raise ValueError(f'Wrong CPU or byte order for {port} ELF.')
    ranges = {'dreamcast': [(0x8c010000, 0x8cf00000)], 'saturn': [(0x06004000, 0x06100000)],
              'n64': [(0x80000000, 0x80400000)], 'jaguar': [(0x4000, 0x1fc000)],
              'neogeo': [(0, 0x100000), (0x100000, 0x10e300)]}[port]
    for name, section in sections.items():
        if not section['flags'] & 2 or not section['size']:
            continue
        start = section['address']
        if port == 'saturn':
            start &= 0x1fffffff  # cache-through work-RAM alias
        if not any(low <= start and start+section['size'] <= high for low, high in ranges):
            raise ValueError(f'{port} section {name} is outside its safe memory budget.')
    return entry


def jaguar_coff(elf, image):
    machine, entry, sections = elf32_sections(elf)
    if machine != 4 or elf[5] != 2 or '.text' not in sections:
        raise ValueError('Jaguar requires a big-endian m68k ELF.')
    base = sections['.text']['address']
    bss = sections.get('.bss', {'address': base + len(image), 'size': 0})
    if base != 0x4000 or not base <= entry < base + len(image) or bss['address'] + bss['size'] > 0x1fc000:
        raise ValueError('Jaguar ELF entry or memory budget is invalid.')
    header = struct.pack('>HHIIIHH', 0x150, 3, 0, 0, 0, 28, 0x207)
    optional = struct.pack('>HH6I', 0x107, 0, len(image), 0, bss['size'], entry, base, base + len(image))
    def section(name, address, length, offset, flags):
        return struct.pack('>8s6I2HI', name, address, address, length, offset, 0, 0, 0, 0, flags)
    result = header + optional + section(b'.text', base, len(image), 0xa8, 0x20)
    result += section(b'.data', base + len(image), 0, 0, 0x40)
    result += section(b'.bss', bss['address'], bss['size'], 0, 0x80)
    return result + image


def validate_portmaster_elf(data, max_glibc=(2, 31)):
    """Verify a PortMaster binary is 64-bit little-endian aarch64 ELF with glibc <= 2.31."""
    if len(data) < 64 or data[:4] != b'\x7fELF' or data[4] != 2 or data[5] != 1:
        raise ValueError('PortMaster requires a 64-bit little-endian ELF executable.')
    machine = struct.unpack_from('<H', data, 18)[0]
    if machine != 183:  # EM_AARCH64
        raise ValueError(f'PortMaster requires EM_AARCH64 (183), got machine {machine}.')
    shoff = struct.unpack_from('<Q', data, 40)[0]
    shentsize, shnum, shstrndx = struct.unpack_from('<HHH', data, 58)
    if shentsize != 64 or shnum == 0 or shoff + shentsize * shnum > len(data):
        raise ValueError('Invalid ELF64 section header table.')
    headers = [struct.unpack_from('<IIQQQQIIQQ', data, shoff + i * shentsize) for i in range(shnum)]
    for h in headers:
        if h[1] != 0x6ffffffe:  # SHT_GNU_verneed
            continue
        link = h[6]
        if link >= shnum:
            raise ValueError('Invalid .gnu.version_r string table link.')
        str_hdr = headers[link]
        strings = data[str_hdr[4]:str_hdr[4] + str_hdr[5]]
        off = h[4]
        end = off + h[5]
        for _ in range(h[7]):  # sh_info = number of Verneed entries
            if off + 16 > end:
                break
            vn_version, vn_cnt, vn_file, vn_aux, vn_next = struct.unpack_from('<HHIII', data, off)
            aux = off + vn_aux
            for _ in range(vn_cnt):
                if aux + 16 > end:
                    break
                _, _, _, vna_name, vna_next = struct.unpack_from('<IHHII', data, aux)
                z = strings.find(b'\0', vna_name)
                ver = strings[vna_name:(z if z >= 0 else len(strings))].decode('ascii', 'replace')
                if ver.startswith('GLIBC_'):
                    parts = []
                    for part in ver[6:].split('.'):
                        if part.isdigit():
                            parts.append(int(part))
                    if tuple(parts[:2]) > max_glibc:
                        raise ValueError(f'PortMaster binary requires {ver}, exceeding glibc {max_glibc[0]}.{max_glibc[1]}.')
                if not vna_next:
                    break
                aux += vna_next
            if not vn_next:
                break
            off += vn_next
    return True


def validate_dol(data, port='gamecube'):
    """Validate a GameCube/Wii DOL executable header."""
    if len(data) < 0x100:
        raise ValueError(f'{port} DOL is truncated.')
    text_offsets = struct.unpack_from('>7I', data, 0x00)
    data_offsets = struct.unpack_from('>11I', data, 0x1C)
    sizes = struct.unpack_from('>18I', data, 0x90)
    entry = struct.unpack_from('>I', data, 0xE0)[0]
    offsets = [offset for offset in (*text_offsets, *data_offsets) if offset]
    if not offsets:
        raise ValueError(f'{port} DOL has no loadable sections.')
    for offset, size in zip((*text_offsets, *data_offsets), sizes):
        if not offset:
            continue
        if offset < 0x100 or size == 0 or offset + size > len(data):
            raise ValueError(f'{port} DOL section at {offset:#x} is outside the file.')
    if entry in (0, 0xFFFFFFFF):
        raise ValueError(f'{port} DOL entry point is invalid.')
    return True


def validate_nds(data, port='nds'):
    """Validate a Nintendo DS ROM header and its ARM9/ARM7 file ranges."""
    if len(data) < 0x200:
        raise ValueError(f'{port} ROM is truncated.')
    arm9_offset, arm9_entry, _arm9_ram, arm9_size = struct.unpack_from('<4I', data, 0x20)
    arm7_offset, _arm7_entry, _arm7_ram, arm7_size = struct.unpack_from('<4I', data, 0x30)
    if arm9_size == 0 or arm9_offset < 0x200 or arm9_offset + arm9_size > len(data):
        raise ValueError(f'{port} ARM9 image is outside the ROM.')
    if arm7_size and (arm7_offset < 0x200 or arm7_offset + arm7_size > len(data)):
        raise ValueError(f'{port} ARM7 image is outside the ROM.')
    if arm9_entry == 0:
        raise ValueError(f'{port} ARM9 entry point is invalid.')
    return True


def validate_3dsx(data, port='3ds'):
    """Validate a 3DSX homebrew executable header and code segment."""
    if len(data) < 0x20 or data[:4] != b'3DSX':
        raise ValueError(f'{port} file is not a 3DSX executable.')
    header_size, _reloc_size = struct.unpack_from('<HH', data, 4)
    if header_size < 0x20 or header_size > len(data):
        raise ValueError(f'{port} 3DSX header size is invalid.')
    code_offset, code_size = struct.unpack_from('<II', data, 0x10)
    if code_size == 0 or code_offset < header_size or code_offset + code_size > len(data):
        raise ValueError(f'{port} 3DSX code segment is outside the file.')
    return True


def validate_nro(data, port='switch'):
    """Validate a Nintendo Switch NRO executable header and text segment."""
    if len(data) < 0x40 or data[0x10:0x14] != b'NRO0':
        raise ValueError(f'{port} file is not an NRO executable.')
    image_size = struct.unpack_from('<I', data, 0x18)[0]
    text_offset, text_size = struct.unpack_from('<II', data, 0x20)
    if image_size and image_size > len(data):
        raise ValueError(f'{port} NRO image size exceeds the file.')
    if text_size == 0 or text_offset + text_size > len(data):
        raise ValueError(f'{port} NRO text segment is outside the file.')
    return True
