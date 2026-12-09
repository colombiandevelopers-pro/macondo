# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Bridge modern libdragon's two ELF load segments to the flat IPL3 loader."""
import struct
from console_binary import elf32_sections


def install_vectors(data):
    data = bytearray(data)
    machine, entry, sections = elf32_sections(data)
    if machine != 8 or data[5] != 2:
        raise ValueError('Expected big-endian MIPS ELF')
    vectors = sections['.intvectors']
    if vectors['address'] != 0x80000000 or vectors['size'] > 512:
        raise ValueError('Unexpected libdragon interrupt-vector segment')
    symbols, strings = sections['.symtab'], sections['.strtab']
    names = data[strings['offset']:strings['offset'] + strings['size']]
    address = None
    for offset in range(symbols['offset'], symbols['offset'] + symbols['size'], 16):
        name, value, size, info, other, section = struct.unpack_from('>IIIBBH', data, offset)
        if names[name:].split(b'\0', 1)[0] == b'maco_intvectors_copy':
            address = value
            if size != 512:
                raise ValueError('Invalid interrupt-vector copy size')
            break
    if address is None:
        raise ValueError('Compatibility vector buffer not linked')
    section = next(s for s in sections.values() if s['flags'] & 2 and s['type'] != 8 and s['address'] <= address < s['address'] + s['size'])
    offset = section['offset'] + address - section['address']
    data[offset:offset + 512] = data[vectors['offset']:vectors['offset'] + vectors['size']].ljust(512, b'\0')
    return bytes(data)
