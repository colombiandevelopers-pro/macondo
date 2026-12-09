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
