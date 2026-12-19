# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Small original 5x7 ASCII diagnostic font, in 8x8 cells. GPL-2.0."""
PATTERNS = {
    ' ': '00 00 00 00 00 00 00', '!': '04 04 04 04 04 00 04',
    '"': '0a 0a 0a 00 00 00 00', '#': '0a 1f 0a 0a 1f 0a 00',
    '$': '04 0f 14 0e 05 1e 04', '%': '19 19 02 04 08 13 13',
    '&': '0c 12 14 08 15 12 0d', "'": '04 04 08 00 00 00 00',
    '(': '02 04 08 08 08 04 02', ')': '08 04 02 02 02 04 08',
    '*': '00 15 0e 1f 0e 15 00', '+': '00 04 04 1f 04 04 00',
    ',': '00 00 00 00 00 04 08', '-': '00 00 00 1f 00 00 00',
    '.': '00 00 00 00 00 00 04', '/': '01 02 02 04 08 08 10',
    '0': '0e 11 13 15 19 11 0e', '1': '04 0c 04 04 04 04 0e',
    '2': '0e 11 01 02 04 08 1f', '3': '1e 01 01 0e 01 01 1e',
    '4': '02 06 0a 12 1f 02 02', '5': '1f 10 10 1e 01 01 1e',
    '6': '0e 10 10 1e 11 11 0e', '7': '1f 01 02 04 08 08 08',
    '8': '0e 11 11 0e 11 11 0e', '9': '0e 11 11 0f 01 01 0e',
    ':': '00 04 00 00 04 00 00', ';': '00 04 00 00 04 04 08',
    '<': '02 04 08 10 08 04 02', '=': '00 00 1f 00 1f 00 00',
    '>': '08 04 02 01 02 04 08', '?': '0e 11 01 02 04 00 04',
    '@': '0e 11 17 15 17 10 0e',
    'A': '0e 11 11 1f 11 11 11', 'B': '1e 11 11 1e 11 11 1e',
    'C': '0e 11 10 10 10 11 0e', 'D': '1e 11 11 11 11 11 1e',
    'E': '1f 10 10 1e 10 10 1f', 'F': '1f 10 10 1e 10 10 10',
    'G': '0e 11 10 17 11 11 0f', 'H': '11 11 11 1f 11 11 11',
    'I': '0e 04 04 04 04 04 0e', 'J': '07 02 02 02 12 12 0c',
    'K': '11 12 14 18 14 12 11', 'L': '10 10 10 10 10 10 1f',
    'M': '11 1b 15 15 11 11 11', 'N': '11 19 19 15 13 13 11',
    'O': '0e 11 11 11 11 11 0e', 'P': '1e 11 11 1e 10 10 10',
    'Q': '0e 11 11 11 15 12 0d', 'R': '1e 11 11 1e 14 12 11',
    'S': '0f 10 10 0e 01 01 1e', 'T': '1f 04 04 04 04 04 04',
    'U': '11 11 11 11 11 11 0e', 'V': '11 11 11 11 11 0a 04',
    'W': '11 11 11 15 15 1b 11', 'X': '11 11 0a 04 0a 11 11',
    'Y': '11 11 0a 04 04 04 04', 'Z': '1f 01 02 04 08 10 1f',
    '[': '0e 08 08 08 08 08 0e', '\\': '10 08 08 04 02 02 01',
    ']': '0e 02 02 02 02 02 0e', '^': '04 0a 11 00 00 00 00',
    '_': '00 00 00 00 00 00 1f', '`': '08 04 00 00 00 00 00',
    '{': '02 04 04 08 04 04 02', '|': '04 04 04 04 04 04 04',
    '}': '08 04 04 02 04 04 08', '~': '00 00 09 16 00 00 00',
}


def rows(code):
    pattern = PATTERNS.get(chr(code).upper(), PATTERNS['?'])
    return bytes([int(value, 16) << 2 for value in pattern.split()] + [0])


def write_header(path):
    lines = ['/* Generated diagnostic font. GPL-2.0. */', '#pragma once',
             'static const unsigned char console_font[128][8] = {']
    lines += ['    {' + ','.join(str(value) for value in rows(code)) + '},' for code in range(128)]
    path.write_text('\n'.join(lines + ['};', '']), encoding='ascii')


def _coco_font_tables():
    rows_out = []
    for code in range(32, 128):
        bits_rows = rows(code)
        for bits in bits_rows:
            val_hi = val_lo = 0
            mask_hi = mask_lo = 0xFF
            for col in range(8):
                if bits & (0x80 >> col):
                    shift = (3 - (col & 3)) * 2
                    bit = 1 << shift
                    if col < 4:
                        val_hi |= bit
                        mask_hi &= (~(3 << shift)) & 0xFF
                    else:
                        val_lo |= bit
                        mask_lo &= (~(3 << shift)) & 0xFF
            rows_out.extend((val_hi, val_lo, mask_hi, mask_lo))
    mask_lut = []
    for value in range(256):
        mask = 0xFF
        for col in range(4):
            shift = (3 - col) * 2
            if (value >> shift) & 3:
                mask &= (~(3 << shift)) & 0xFF
        mask_lut.append(mask)
    hflip_lut = []
    for value in range(256):
        out = 0
        for i in range(4):
            out |= ((value >> (i * 2)) & 3) << ((3 - i) * 2)
        hflip_lut.append(out)
    return rows_out, mask_lut, hflip_lut


def _pokemini_font_rows():
    """Emit 5x7 glyphs as five vertical 8-bit columns per character.

    Each of the five bytes holds the eight glyph rows with bit 0 at the top,
    matching the PRC frame-buffer vertical bit order.  Three padding bytes keep
    each glyph at an 8-byte stride.
    """
    out = []
    for code in range(32, 128):
        pattern = PATTERNS.get(chr(code).upper(), PATTERNS['?'])
        rows = [int(value, 16) for value in pattern.split()]
        for col in range(5):
            bits = 0
            for row_index, row_bits in enumerate(rows[:8]):
                if row_bits & (0x10 >> col):
                    bits |= 1 << row_index
            out.append(bits)
        out.extend((0, 0, 0))
    return out


def write_pokemini_header(path):
    """Emit an 8-column 1bpp font for the Pokemon Mini backend."""
    values = _pokemini_font_rows()
    lines = ['/* Generated Pokemon Mini 1bpp diagnostic font. GPL-2.0. */',
             '#ifndef MACO_POKEMINI_FONT_H',
             '#define MACO_POKEMINI_FONT_H',
             'const uint8_t console_pokemini_font[768] = {']
    lines.extend('    ' + ','.join(str(v) for v in values[i:i + 16]) + ','
                 for i in range(0, len(values), 16))
    lines += ['};', '#endif', '']
    path.write_text('\n'.join(lines), encoding='ascii')


def write_coco_header(path):
    """Emit CoCo 3 2bpp font/mask LUTs consumed by the assembly blitters."""
    rows_out, mask_lut, hflip_lut = _coco_font_tables()
    lines = ['/* Generated CoCo 3 2bpp font and blitter lookup tables. GPL-2.0. */',
             '#pragma once',
             'const uint8_t coco_font_lut[3072] = {']
    lines.extend('    ' + ','.join(str(v) for v in rows_out[i:i + 24]) + ','
                 for i in range(0, len(rows_out), 24))
    lines += ['};', 'const uint8_t coco_mask_lut[256] = {']
    lines.extend('    ' + ','.join(str(v) for v in mask_lut[i:i + 24]) + ','
                 for i in range(0, len(mask_lut), 24))
    lines += ['};', 'const uint8_t coco_hflip_lut[256] = {']
    lines.extend('    ' + ','.join(str(v) for v in hflip_lut[i:i + 24]) + ','
                 for i in range(0, len(hflip_lut), 24))
    lines += ['};', '']
    path.write_text('\n'.join(lines), encoding='ascii')
