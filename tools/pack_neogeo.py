# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Package the local freestanding Neo Geo program and diagnostic ROM chips."""
import binascii
import hashlib
from pathlib import Path
import struct
import xml.etree.ElementTree as ET
import zipfile

from console_font import rows


def srom_font():
    data = bytearray(128 * 1024)
    for code in range(32, 127):
        glyph = rows(code)
        offset = code * 32
        for pair, (a, b) in enumerate(((4, 5), (6, 7), (0, 1), (2, 3))):
            for y in range(8):
                low = (glyph[y] >> (7 - a)) & 1
                high = (glyph[y] >> (7 - b)) & 1
                data[offset + pair * 8 + y] = low | (high << 4)
    return bytes(data)


def null_sound_driver():
    # Original tiny Z80 no-audio driver. It enables NMI and acknowledges BIOS
    # commands. No game audio or multi-slot hot-switch service is claimed.
    data = bytearray(128 * 1024)
    data[:14] = bytes.fromhex('f3 31 fc ff af d3 08 3e 01 d3 0c 76 18 fd')
    data[0x38:0x3a] = bytes.fromhex('ed 4d')
    data[0x66:0x71] = bytes.fromhex('f5 db 00 d3 0c af d3 00 f1 ed 45')
    return bytes(data)


def crom_images(images, include_maps=False):
    """Encode images, deduplicating identical 16x16 hardware tiles globally.

    The optional mapping result is in each image's native tile order and must
    be used by the renderer because shared C-ROM tiles are no longer contiguous.
    """
    from console_colors import quantize
    planes = [bytearray(64), bytearray(64)]  # tile zero is transparent
    tile_ids = {}
    image_maps = []
    for image in images:
        _, pixels = quantize(image['pixels'])
        width, height = image['width'], image['height']
        rows = (height + 15) // 16
        image_map = []
        for tx in range((width + 15) // 16):
            for ty in range(rows):
                tile_planes = (bytearray(), bytearray())
                for bx, by in ((8, 0), (8, 8), (0, 0), (0, 8)):
                    for row in range(8):
                        bits = [0, 0, 0, 0]
                        for col in range(8):
                            x, y = tx * 16 + bx + col, ty * 16 + by + row
                            value = pixels[y * width + x] if x < width and y < height else 0
                            for bit in range(4):
                                bits[bit] |= ((value >> bit) & 1) << col
                        tile_planes[0].extend(bits[:2])
                        tile_planes[1].extend(bits[2:])
                signature = bytes(tile_planes[0]) + bytes(tile_planes[1])
                tile_id = tile_ids.get(signature)
                if tile_id is None:
                    if len(planes[0]) + 64 > 4 * 1024 * 1024:
                        raise ValueError('Neo Geo C-ROMs exceed the non-banked tile address range.')
                    tile_id = len(planes[0]) // 64
                    tile_ids[signature] = tile_id
                    planes[0].extend(tile_planes[0])
                    planes[1].extend(tile_planes[1])
                image_map.append(tile_id)
        image_maps.append(image_map)

    size = 128 * 1024
    while size < len(planes[0]):
        size *= 2
    if size > 4 * 1024 * 1024:
        raise ValueError('Neo Geo C-ROMs exceed the non-banked tile address range.')
    result = [bytes(data).ljust(size, b'\0') for data in planes]
    return (*result, image_maps) if include_maps else result


def pack(program, output, name='macondo', images=(), m1=None, v1=None):
    if len(program) > 1024 * 1024 or program[0x100:0x108] != b'NEO-GEO\0':
        raise ValueError('Invalid or oversized Neo Geo program ROM.')
    chip_size = max(64 * 1024, 1 << (len(program) - 1).bit_length())
    if chip_size > 1024 * 1024:
        raise ValueError('Neo Geo P1 program exceeds the 1 MiB chip size.')
    program = bytearray(program.ljust(chip_size, b'\xff'))
    # The cartridge header advertises the P1 device size to the BIOS. The
    # startup template used a fixed 1 MiB value, which did not match smaller
    # homebrew chips and made the stock BIOS fall back to its test menu.
    program[0x10A:0x10E] = chip_size.to_bytes(4, 'big')
    swapped = bytearray(len(program))
    swapped[0::2], swapped[1::2] = program[1::2], program[0::2]
    c1, c2, tile_maps = crom_images(images, include_maps=True)
    for image, tile_map in zip(images, tile_maps):
        expected = image.get('native_tile_map')
        if expected is not None and expected != tile_map:
            raise ValueError('Neo Geo asset tile remap differs from the packed C-ROM order.')
    chips = {'1337-p1.p1': bytes(swapped), '1337-s1.s1': srom_font(),
             '1337-m1.m1': null_sound_driver() if m1 is None else m1,
             '1337-v1.v1': bytes(128 * 1024) if v1 is None else v1,
             '1337-c1.c1': c1, '1337-c2.c2': c2}
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
        for filename, data in chips.items():
            info = zipfile.ZipInfo(filename, (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, data)
    root = ET.Element('softwarelist', name='neogeo', description='Macondo local homebrew builds')
    software = ET.SubElement(root, 'software', name=name, supported='partial')
    for key, text in [('description', 'Macondo Game'), ('year', '2026'), ('publisher', 'Colombian Developers')]:
        ET.SubElement(software, key).text = text
    part = ET.SubElement(software, 'part', name='cart', interface='neo_cart')
    ET.SubElement(part, 'feature', name='slot', value='rom')
    # Sprite C-ROMs are byte-oriented, despite their interleaved load16_byte
    # layout. Declaring a 16-bit big-endian region makes MAME byte-swap them.
    for region, filenames, width in [('maincpu', ['1337-p1.p1'], 16), ('fixed', ['1337-s1.s1'], 8),
                                     ('audiocpu', ['1337-m1.m1'], 8), ('ymsnd:adpcma', ['1337-v1.v1'], 8),
                                     ('sprites', ['1337-c1.c1', '1337-c2.c2'], 8)]:
        area = ET.SubElement(part, 'dataarea', name=region, size=str(sum(len(chips[x]) for x in filenames)))
        if width == 16:
            area.set('width', '16')
            area.set('endianness', 'big')
        for index, filename in enumerate(filenames):
            data = chips[filename]
            rom = ET.SubElement(area, 'rom', name=filename, size=str(len(data)), offset=str(index),
                                crc=f'{binascii.crc32(data) & 0xffffffff:08x}', sha1=hashlib.sha1(data).hexdigest())
            if region == 'maincpu':
                rom.set('loadflag', 'load16_word_swap')
            elif region == 'sprites':
                rom.set('loadflag', 'load16_byte')
    ET.indent(root)
    xml = ET.tostring(root, encoding='utf-8', xml_declaration=True)
    Path(output).with_suffix('.xml').write_bytes(xml)
    # Also emit a NeoSD / Geolith .neo image so RetroArch's geolith_libretro
    # core can boot the homebrew cartridge directly without a MAME XML set.
    c_interleaved = bytearray(len(c1) + len(c2))
    c_interleaved[0::2] = c1
    c_interleaved[1::2] = c2
    neo_header = bytearray(4096)
    neo_header[0:4] = b'NEO\x01'
    struct.pack_into(
        '<IIIIIIIIII', neo_header, 4,
        len(chips['1337-p1.p1']), len(chips['1337-s1.s1']),
        len(chips['1337-m1.m1']), len(chips['1337-v1.v1']),
        0, len(c_interleaved), 2026, 0, 0, 0x1337,
    )
    title = (name or 'Macondo Game').encode('ascii', 'ignore')[:32]
    neo_header[0x2C:0x2C + len(title)] = title
    maker = b'Macondo Engine'
    neo_header[0x4D:0x4D + len(maker)] = maker
    Path(output).with_suffix('.neo').write_bytes(
        bytes(neo_header) + chips['1337-p1.p1'] + chips['1337-s1.s1']
        + chips['1337-m1.m1'] + chips['1337-v1.v1'] + bytes(c_interleaved)
    )
    return chips
