#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build Macondo Nano console images (Vectrex, Intellivision, Atari 2600).

The Nano runtime is a small, original P-code interpreter written in the target
CPU's assembly, plus a platform kernel. This module validates the intermediate
P-code against the operations the target implements, emits the game tables and
assembles everything with the in-house assemblers.

Nothing here is derived from GPL console SDKs: the 6809/CP1610 encoders and the
kernels are part of this project.
"""
from __future__ import annotations

import os
import shutil
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

from native_aot import (OP_NAMES, VARIABLE_COUNT_OFFSET, VARIABLE_OFFSET, parse_pcode,
                        _REG_USE)  # noqa: E402

NANO_PORTS = {'vectrex': 33, 'intv': 34, 'atari2600': 35, 'vsmile': 96, 'gamecom': 97}

# Operations the Nano interpreters implement. Anything else is rejected so a
# game can never silently change meaning on a console.
SUPPORTED = {
    'NOP', 'LOADI', 'MOV', 'ADD', 'SUB', 'ADDI', 'SUBI',
    'GET_PROP', 'SET_PROP', 'KEY_DOWN', 'KEY_PRESSED',
    'CMP_LT', 'CMP_GT', 'CMP_EQ', 'CMP_NE', 'CMP_LE', 'CMP_GE',
    'JMP', 'JMP_FALSE', 'SPAWN', 'DESTROY', 'COLLISION',
    'PLAY_SOUND', 'DRAW_TEXT', 'SET_POSITION', 'LOAD_VAR', 'STORE_VAR',
    'DRAW_VAR', 'MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0', 'RET',
    'RANDOM_PROP', 'RANDOM_SEED', 'DESTROY_ENTITIES', 'DESTROY_ALL',
    'CLEAR_SCENE', 'CALL', 'DRAW_SPRITE',
    # Safe to ignore on a vector/console target: text styling, fades, music,
    # tiles and persistence fall back to the RAM value.
    'SET_FONT', 'SET_TEXT_COLOR', 'PLAY_MUSIC', 'SET_FADE_COLOR',
    'FADE_IN', 'FADE_OUT', 'SAVE_VAR', 'RESTORE_VAR',
    'DRAW_BACKGROUND', 'CLEAR_BACKGROUND', 'SET_TILEMAP', 'CLEAR_TILEMAP',
    'STOP_SOUND_EFFECTS', 'STOP_MUSIC', 'LOAD_RESOURCE', 'UNLOAD_RESOURCE',
}

NENT = {'vectrex': 8, 'intv': 4, 'atari2600': 2, 'vsmile': 8, 'gamecom': 8}
REG_LIMIT = {'vectrex': 16, 'intv': 16, 'atari2600': 8, 'vsmile': 16, 'gamecom': 16}
NVAR = 16
NVAR_2600 = 4
NVAR_INTV = 4

# The 2600 has no room for script functions or the larger arithmetic ops.
SUPPORTED_2600 = SUPPORTED - {'CALL'}
SUPPORTED_INTV = SUPPORTED - {'CALL', 'MOVE_LEFT', 'MOVE_RIGHT', 'MOVE_BY_V0', 'DRAW_SPRITE'}


class NanoError(ValueError):
    pass


def _text_for_vectrex(text: str) -> str:
    """Uppercase ASCII, no control characters, terminated by $80."""
    cleaned = []
    for ch in text.upper():
        code = ord(ch)
        if 32 <= code < 127:
            cleaned.append(ch)
        elif ch in '\r\n\t':
            cleaned.append(' ')
    return ''.join(cleaned)[:40]


def _var_value(kind, value):
    if kind in (1, 2, 6):  # int, long, int array
        try:
            return int(value) & 0xFFFF
        except (TypeError, ValueError):
            return 0
    return 0


def validate(program, port):
    count = len(program.words)
    supported = SUPPORTED_2600 if port == 'atari2600' else (
        SUPPORTED_INTV if port == 'intv' else SUPPORTED)
    var_limit = NVAR_2600 if port == 'atari2600' else (
        NVAR_INTV if port == 'intv' else NVAR)
    used = set()
    for ip, word in enumerate(program.words):
        name = OP_NAMES.get(word >> 24)
        if name is None:
            raise NanoError(f'{port}: unknown opcode {word >> 24} at instruction {ip}')
        if name not in supported:
            raise NanoError(f'{port}: {name} at instruction {ip} is not supported by the Nano runtime')
        used.add(name)
        a, b, c = (word >> 16) & 255, (word >> 8) & 255, word & 255
        imm = word & 0xFFFF
        for field in _REG_USE.get(name, ''):
            register = {'a': a, 'b': b, 'c': c}[field]
            if register >= REG_LIMIT[port]:
                raise NanoError(
                    f'{port}: register R{register} at instruction {ip} is outside the runtime register file')
        if name in ('JMP', 'JMP_FALSE') and imm >= count:
            raise NanoError(f'{port}: jump outside the program at instruction {ip}')
        if name in ('LOAD_VAR', 'STORE_VAR'):
            index = b if name == 'LOAD_VAR' else a
            if index >= len(program.variables):
                raise NanoError(f'{port}: invalid variable at instruction {ip}')
        if name == 'SPAWN':
            if a >= NENT[port]:
                raise NanoError(f'{port}: spawn entity type {a} exceeds the Nano runtime limit of '
                                f'{NENT[port]} entities at instruction {ip}')
            if not program.blueprints[a][2]:
                raise NanoError(f'{port}: spawn of an undeclared entity at instruction {ip}')
        if name in ('GET_PROP', 'SET_PROP', 'SET_POSITION', 'RANDOM_PROP'):
            prop = b if name == 'GET_PROP' else a
            if name in ('SET_POSITION', 'RANDOM_PROP'):
                prop = a
            if prop >= 6 and name != 'SET_POSITION':
                raise NanoError(f'{port}: invalid property at instruction {ip}')
        if name == 'CALL' and imm >= count:
            raise NanoError(f'{port}: invalid call target at instruction {ip}')
    for index, (create, update, defined) in enumerate(program.blueprints):
        if defined and index >= NENT[port]:
            raise NanoError(f'{port}: entity type {index} exceeds the runtime limit')
        for target in (create, update):
            if target != 0xFFFF and target >= count:
                raise NanoError(f'{port}: invalid event address')
    if len(program.variables) > var_limit:
        raise NanoError(f'{port}: {len(program.variables)} variables exceed the runtime limit of {var_limit}')
    if len(program.texts) > 64:
        raise NanoError(f'{port}: too many text strings')
    return used


def _emit_vectrex_data(program, output: Path):
    lines = ['; Generated by tools/build_nano.py - do not edit.', '']
    lines.append('nano_prog:')
    row = []
    for word in program.words:
        row.append(f'${(word >> 16) & 0xFFFF:04X}')
        row.append(f'${word & 0xFFFF:04X}')
        if len(row) == 16:
            lines.append('        fdb     ' + ','.join(row))
            row = []
    if row:
        lines.append('        fdb     ' + ','.join(row))
    lines.append('nano_prog_end:')

    for table, index in (('nano_bp_create', 0), ('nano_bp_update', 1)):
        values = []
        for create, update, defined in program.blueprints:
            values.append((create if index == 0 else update) if defined else 0xFFFF)
        lines.append(f'{table}:')
        lines.append('        fcb     ' + ','.join('$FF' if v == 0xFFFF else str(v) for v in values))
    lines.append('nano_entry:')
    lines.append(f'        fdb     ${program.entry:04X}')
    lines.append('nano_var_init:')
    values = []
    for ident, scope, kind, name, value in program.variables:
        values.append(_var_value(kind, value))
    while len(values) < NVAR:
        values.append(0)
    lines.append('        fdb     ' + ','.join(f'${v:04X}' for v in values[:NVAR]))
    lines.append(f'nano_text_count:')
    lines.append(f'        fcb     {len(program.texts)}')
    lines.append('nano_text_tab:')
    if program.texts:
        lines.append('        fdb     ' + ','.join(f'nano_text_{i}' for i in range(len(program.texts))))
    else:
        lines.append('        fdb     0')
    lines.append('nano_texts:')
    for i, (ident, text) in enumerate(program.texts):
        cleaned = _text_for_vectrex(text)
        lines.append(f'nano_text_{i}:')
        lines.append(f'        fcc     "{cleaned}"')
        lines.append('        fcb     $80')
    lines.append(f'nano_hud_count:')
    lines.append(f'        fcb     {len(program.hud)}')
    lines.append('nano_hud:')
    for kind, ident, x, y in program.hud:
        lines.append(f'        fcb     {kind},{ident}')
        lines.append(f'        fdb     {x & 0xFFFF},{y & 0xFFFF}')
    if not program.hud:
        lines.append('        fcb     0,0')
        lines.append('        fdb     0,0')
    output.write_text('\n'.join(lines) + '\n', encoding='ascii')


def build_vectrex(program, output: Path):
    from nanoasm.asm6809 import Assembler

    source_dir = ROOT / 'src' / 'ports' / 'nano' / 'vectrex'
    build = ROOT / 'build' / 'nano' / 'vectrex'
    build.mkdir(parents=True, exist_ok=True)
    for name in ('nano_kernel.s', 'nano_vm.s', 'nano_vm2.s', 'nano_defs.inc', 'vectrex.inc'):
        shutil.copy2(source_dir / name, build / name)
    _emit_vectrex_data(program, build / 'nano_data.s')

    text = (build / 'nano_kernel.s').read_text(encoding='utf-8')
    data = Assembler().assemble(text, 0, build).data
    if len(data) > 0x8000:
        raise NanoError(f'vectrex: ROM is {len(data)} bytes; the cartridge limit is 32768')
    if data[:2] != b'\x67\x20':
        raise NanoError('vectrex: cartridge header was not emitted')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(data)
    print(f'Created Nano Vectrex ROM: {output} ({len(data):,} bytes)')
    return data


def _emit_2600_data(program, output: Path):
    lines = ['; Generated by tools/build_nano.py - do not edit.',
             '        .segment "CODE"', 'nano_prog:']
    for word in program.words:
        lines.append('        .byte   ${:02X},${:02X},${:02X},${:02X}'.format(
            (word >> 24) & 0xFF, (word >> 16) & 0xFF, (word >> 8) & 0xFF, word & 0xFF))
    for table, index in (('nano_bp_create', 0), ('nano_bp_update', 1)):
        values = []
        for create, update, defined in program.blueprints:
            values.append((create if index == 0 else update) if defined else 0xFFFF)
        lines.append(f'{table}:')
        lines.append('        .byte   ' + ','.join(
            '$FF' if v == 0xFFFF else str(v) for v in values))
    lines.append('nano_entry:')
    lines.append(f'        .word   ${program.entry:04X}')
    lines.append('nano_var_init:')
    values = [_var_value(kind, value) for _, _, kind, _, value in program.variables][:NVAR_2600]
    while len(values) < NVAR_2600:
        values.append(0)
    lines.append('        .word   ' + ','.join(f'${v:04X}' for v in values))
    output.write_text('\n'.join(lines) + '\n', encoding='ascii')


def build_atari2600(program, output: Path):
    import subprocess
    source_dir = ROOT / 'src' / 'ports' / 'nano' / 'atari2600'
    build = ROOT / 'build' / 'nano' / '2600'
    build.mkdir(parents=True, exist_ok=True)
    for name in ('nano2600.s', 'nano2600.inc', 'nano2600_kernel.s', 'nano2600_vm.s', 'nano2600.cfg'):
        shutil.copy2(source_dir / name, build / name)
    _emit_2600_data(program, build / 'nano_data.s')
    cc65 = ROOT / '.toolchain' / 'cc65-snapshot' / 'bin'
    ca65 = cc65 / ('ca65.exe' if sys.platform == 'win32' else 'ca65')
    ld65 = cc65 / ('ld65.exe' if sys.platform == 'win32' else 'ld65')
    if not ca65.is_file() or not ld65.is_file():
        raise NanoError('atari2600: cc65 (ca65/ld65) is not installed under .toolchain')
    obj = build / 'nano2600.o'
    subprocess.run([str(ca65), '-o', str(obj), '-I', str(build), str(build / 'nano2600.s')],
                   cwd=ROOT, check=True)
    subprocess.run([str(ld65), '-C', str(build / 'nano2600.cfg'), '-o', str(output), str(obj)],
                   cwd=ROOT, check=True)
    data = output.read_bytes()
    if len(data) != 0x1000:
        raise NanoError(f'atari2600: expected a 4 KiB ROM, got {len(data)} bytes')
    reset = data[0x0FFC] | (data[0x0FFD] << 8)
    if reset == 0xFFFF:
        raise NanoError('atari2600: reset vector was not emitted')
    print(f'Created Nano Atari 2600 ROM: {output} ({len(data):,} bytes)')
    return data


def _emit_intv_data(program, output: Path):
    lines = ['; Generated by tools/build_nano.py - do not edit.', 'nano_prog:']
    for word in program.words:
        op, a = (word >> 24) & 0xFF, (word >> 16) & 0xFF
        b, c = (word >> 8) & 0xFF, word & 0xFF
        lines.append(f'  .dw 0x{(op << 8) | a:04X}, 0x{(b << 8) | c:04X}')
    for table, index in (('nano_bp_create', 0), ('nano_bp_update', 1)):
        values = []
        for create, update, defined in program.blueprints[:NENT['intv']]:
            values.append((create if index == 0 else update) if defined else 0xFFFF)
        lines.append(f'{table}:')
        lines.append('  .dw ' + ','.join('0xFFFF' if v == 0xFFFF else str(v) for v in values))
    lines.append('nano_entry:')
    lines.append(f'  .dw {program.entry if program.entry != 0xFFFF else 0xFFFF}')
    lines.append('nano_var_init:')
    values = [_var_value(kind, value) for _, _, kind, _, value in program.variables][:4]
    while len(values) < 4:
        values.append(0)
    lines.append('  .dw ' + ','.join(f'0x{v:04X}' for v in values))
    # Text strings are stored one ASCII code per 16-bit word, terminated by
    # $0080 so the CP1610 text routine can walk them with MVI@.
    lines.append(f'nano_text_count:')
    lines.append(f'  .dw {len(program.texts)}')
    lines.append('nano_text_tab:')
    if program.texts:
        lines.append('  .dw ' + ','.join(f'nano_text_{i}' for i in range(len(program.texts))))
    else:
        lines.append('  .dw 0')
    for i, (ident, text) in enumerate(program.texts):
        cleaned = _text_for_vectrex(text)
        # IntelliVision text is one char per word and ends with a zero word,
        # which the CP1610 routine tests with ANDR (no 8-bit immediate).
        codes = [str(ord(ch)) for ch in cleaned] + ['0']
        lines.append(f'nano_text_{i}:')
        lines.append('  .dw ' + ','.join(codes))
    output.write_text('\n'.join(lines) + '\n', encoding='ascii')


def build_intv(program, output: Path):
    import subprocess
    source_dir = ROOT / 'src' / 'ports' / 'nano' / 'intv'
    build = ROOT / 'build' / 'nano' / 'intv'
    build.mkdir(parents=True, exist_ok=True)
    for name in ('nano_intv.s', 'nano_intv_ops.s'):
        shutil.copy2(source_dir / name, build / name)
    _emit_intv_data(program, build / 'intv_data.s')
    naken = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if sys.platform == 'win32' else 'naken_asm')
    if not naken.is_file():
        raise NanoError('intv: naken_asm is not installed under .toolchain/naken_asm')
    env = os.environ.copy()
    mingw = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw.is_dir():
        env['PATH'] = str(mingw) + os.pathsep + env.get('PATH', '')
    subprocess.run([str(naken), '-l', '-I', str(build), '-type', 'bin', '-o', str(output),
                    str(build / 'nano_intv.s')],
                   cwd=ROOT, env=env, check=True)
    data = bytearray(output.read_bytes())
    if len(data) != 0x1000:
        raise NanoError(f'intv: expected a 4 KiB ROM, got {len(data)} bytes')

    # naken_asm's first pass resolves forward references inside a macro to the
    # section start, which leaves the EXEC header pointing at $5000.  Read the
    # real label addresses from the listing and rewrite the six BIDECLE
    # pointers (the colour table and title string themselves are fine).
    listing = output.with_suffix('.lst')
    labels = {}
    if listing.is_file():
        import re
        for line in listing.read_text(encoding='utf-8', errors='replace').splitlines():
            match = re.match(r'^\s*(\w+)\s+([0-9A-Fa-f]{8})\s+\d+\s*$', line)
            if match:
                labels[match.group(1)] = int(match.group(2), 16)
    required = ('zero', 'ones', 'title', 'main')
    if all(name in labels for name in required):
        def put_bidecle(word_address, value):
            # BIDECLE: low byte and high byte in two consecutive 16-bit words.
            offset = (word_address - 0x5000) * 2
            data[offset] = 0
            data[offset + 1] = value & 0xFF
            data[offset + 2] = 0
            data[offset + 3] = (value >> 8) & 0xFF
        put_bidecle(0x5000, labels['zero'])   # MOB picture base
        put_bidecle(0x5002, labels['zero'])   # process table
        put_bidecle(0x5004, labels['main'])   # program start
        put_bidecle(0x5006, labels['zero'])   # background picture base
        put_bidecle(0x5008, labels['ones'])   # GRAM pictures
        put_bidecle(0x500A, labels['title'])  # title/date
        off = (0x500C - 0x5000) * 2
        data[off:off + 2] = b'\x03\xc0'
    else:
        raise NanoError('intv: could not read the cartridge header labels from the listing')

    output.write_bytes(data)
    print(f'Created Nano Intellivision ROM: {output} ({len(data):,} bytes)')
    return bytes(data)


# ---------------------------------------------------------------- V.Smile
VSMILE_HANDLERS = {
    'NOP': 'op_nop', 'LOADI': 'op_loadi', 'MOV': 'op_mov', 'ADD': 'op_add', 'SUB': 'op_sub',
    'ADDI': 'op_addi', 'SUBI': 'op_subi', 'GET_PROP': 'op_getprop', 'SET_PROP': 'op_setprop',
    'KEY_DOWN': 'op_keydown', 'KEY_PRESSED': 'op_keypress', 'CMP_LT': 'op_cmplt',
    'CMP_GT': 'op_cmpgt', 'CMP_EQ': 'op_cmpeq', 'CMP_NE': 'op_cmpne', 'CMP_LE': 'op_cmple',
    'CMP_GE': 'op_cmpge', 'JMP': 'op_jmp', 'JMP_FALSE': 'op_jmpfalse', 'SPAWN': 'op_spawn',
    'DESTROY': 'op_destroy', 'COLLISION': 'op_collision', 'PLAY_SOUND': 'op_playsound',
    'DRAW_TEXT': 'op_drawtext', 'SET_POSITION': 'op_setpos', 'LOAD_VAR': 'op_loadvar',
    'STORE_VAR': 'op_storevar', 'DRAW_VAR': 'op_drawvar', 'MOVE_LEFT': 'op_moveleft',
    'MOVE_RIGHT': 'op_moveright', 'MOVE_BY_V0': 'op_movebyv0', 'RET': 'op_ret',
    'RANDOM_PROP': 'op_randomprop', 'RANDOM_SEED': 'op_randomseed',
    'DESTROY_ENTITIES': 'op_destroyent', 'DESTROY_ALL': 'op_destroyall',
    'CLEAR_SCENE': 'op_clearscene', 'CALL': 'op_call', 'DRAW_SPRITE': 'op_drawsprite',
}
# V.Smile and Game.com kernels also implement the music/effect players.
NANO_SOUND_HANDLERS = dict(VSMILE_HANDLERS, PLAY_MUSIC='op_playmusic', STOP_MUSIC='op_stopmusic',
                           STOP_SOUND_EFFECTS='op_stopfx')
VSMILE_FONT = 0xC000          # 128 8x8 4bpp tiles (16 words each), tile index = ASCII
VSMILE_SPRITES = 0xC800       # 16x16 4bpp tiles (64 words each), tile 0 unused
VSMILE_MAX_SPRITES = 15


def _vsmile_pack4(pixels):
    """4bpp pixels -> SPG2xx words (each word is byte-swapped before the
    PPU reads it MSB-first, so the low byte holds the two leftmost pixels)."""
    words = []
    for i in range(0, len(pixels), 4):
        p0, p1, p2, p3 = pixels[i:i + 4]
        words.append((((p2 << 4) | p3) << 8) | ((p0 << 4) | p1))
    return words


def _rgb555(r5, g5, b5):
    return (r5 << 10) | (g5 << 5) | b5


def _vsmile_sprites(program, source):
    """Convert the game's 16x16 sprite assets to SPG2xx tiles and a palette."""
    from make_console_assets import load_image, rgba16
    images = {}
    base = Path(source).parent if source else None
    for ident, kind, path in program.assets:
        if kind != 1 or base is None or not (1 <= ident <= 15):
            continue
        file = Path(path)
        if not file.is_absolute():
            file = base / path
        if not file.is_file():
            continue
        try:
            rows = load_image(file)
        except ValueError:
            continue
        pixels = [rgba16(p) for row in rows for p in row]
        height, width = len(rows), len(rows[0]) if rows else 0
        if width != 16 or height != 16:
            continue
        images[ident] = pixels
    # palette bank 1: index 0 transparent, 1-14 most used colours, 15 white
    from collections import Counter
    counts = Counter(p for px in images.values() for p in px if p & 1)
    colors = [p for p, _ in counts.most_common(14)]
    def channels(p):
        return p >> 11, (p >> 6) & 31, (p >> 1) & 31
    palette = [0x8000] + [_rgb555(*channels(p)) for p in colors]
    palette += [0x8000] * (15 - len(palette)) + [0x7FFF]
    pal_rgb = [channels(p) for p in colors] + [(31, 31, 31)]
    def nearest(p):
        r, g, b = channels(p)
        best = min(range(len(pal_rgb)), key=lambda i: (pal_rgb[i][0] - r) ** 2 +
                   (pal_rgb[i][1] - g) ** 2 + (pal_rgb[i][2] - b) ** 2)
        return 15 if best == len(pal_rgb) - 1 else best + 1
    tiles = []
    # tile 1: built-in ball for graphs without an asset (white, index 15)
    ball = []
    for y in range(16):
        for x in range(16):
            dx, dy = x - 7.5, y - 7.5
            ball.append(15 if dx * dx + dy * dy <= 42 else 0)
    tiles.append(ball)
    spr_map = [1] * 16
    for ident in sorted(images)[:VSMILE_MAX_SPRITES - 1]:
        tiles.append([nearest(p) if p & 1 else 0 for p in images[ident]])
        spr_map[ident] = len(tiles)
    return tiles, spr_map, palette


def _emit_vsmile_data(program, build: Path, source):
    from native_aot import OP_NAMES as names
    from console_font import rows as font_rows
    (build / 'vsmile_defs.s').write_text(
        '; Generated by tools/build_nano.py - do not edit.\n'
        f'.define nano_op_count {len(names)}\n', encoding='ascii')
    lines = ['; Generated by tools/build_nano.py - do not edit.', 'nano_jumptab:']
    handlers = [NANO_SOUND_HANDLERS.get(names[i], 'op_nop') for i in range(len(names))]
    for i in range(0, len(handlers), 8):
        lines.append('  .dw ' + ', '.join(handlers[i:i + 8]))
    lines += _vsmile_sound_tables(program, source)
    lines.append('nano_prog:')
    for word in program.words:
        op, a = (word >> 24) & 0xFF, (word >> 16) & 0xFF
        b, c = (word >> 8) & 0xFF, word & 0xFF
        lines.append(f'  .dw 0x{(op << 8) | a:04x}, 0x{(b << 8) | c:04x}')
    if not program.words:
        lines.append('  .dw 0, 0')
    for table, index in (('nano_bp_create', 0), ('nano_bp_update', 1)):
        values = []
        for create, update, defined in program.blueprints[:NENT['vsmile']]:
            values.append((create if index == 0 else update) if defined else 0xFFFF)
        lines.append(f'{table}:')
        lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in values))
    lines.append('nano_entry:')
    lines.append(f'  .dw 0x{program.entry & 0xFFFF:04x}')
    values = [_var_value(kind, value) for _, _, kind, _, value in program.variables][:NVAR]
    values += [0] * (NVAR - len(values))
    lines.append('nano_var_init:')
    lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in values))
    lines.append('nano_text_tab:')
    lines.append('  .dw ' + (', '.join(f'nano_text_{i}' for i in range(len(program.texts))) or '0'))
    for i, (_, text) in enumerate(program.texts):
        codes = [str(ord(ch)) for ch in _text_for_vectrex(text)] + ['0']
        lines.append(f'nano_text_{i}:')
        lines.append('  .dw ' + ', '.join(codes))
    lines.append('nano_hud_count:')
    lines.append(f'  .dw {len(program.hud)}')
    lines.append('nano_hud:')
    for kind, ident, x, y in program.hud:
        lines.append(f'  .dw {kind}, {ident}, {x & 0xFFFF}, {y & 0xFFFF}')
    lines.append('  .dw 0, 0, 0, 0')
    tiles, spr_map, sprite_palette = _vsmile_sprites(program, source)
    lines.append('nano_spr_map:')
    lines.append('  .dw ' + ', '.join(str(v) for v in spr_map))
    text_palette = [0x8000] + [0x8000] * 14 + [0x7FFF]
    lines.append('nano_palette:')
    lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in text_palette + sprite_palette))
    lines.append('nano_wave:')
    wave = [0xC000] * 16 + [0x4000] * 16
    lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in wave) + ', 0xffff')
    lines.append(f'.org 0x{VSMILE_FONT:04x}')
    lines.append('nano_font:')
    for code in range(128):
        if code < 32:
            words = [0] * 16
        else:
            pixels = []
            for bits in font_rows(code)[:8]:
                pixels += [15 if bits & (0x80 >> x) else 0 for x in range(8)]
            words = _vsmile_pack4(pixels)
        lines.append('  .dw ' + ', '.join(f'0x{w:04x}' for w in words))
    lines.append(f'.org 0x{VSMILE_SPRITES:04x}')
    lines.append('nano_sprgfx:')
    lines.append('  .dw ' + ', '.join(['0'] * 64))        # tile 0 = disabled sprite
    for tile in tiles:
        words = _vsmile_pack4(tile)
        for i in range(0, 64, 16):
            lines.append('  .dw ' + ', '.join(f'0x{w:04x}' for w in words[i:i + 16]))
    (build / 'vsmile_data.s').write_text('\n'.join(lines) + '\n', encoding='ascii')
    return len(tiles)


def build_vsmile(program, output: Path, source=None):
    import subprocess
    source_dir = ROOT / 'src' / 'ports' / 'nano' / 'vsmile'
    build = ROOT / 'build' / 'nano' / 'vsmile'
    build.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_dir / 'nano_vsmile.s', build / 'nano_vsmile.s')
    sprites = _emit_vsmile_data(program, build, source)
    naken = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if sys.platform == 'win32' else 'naken_asm')
    if not naken.is_file():
        raise NanoError('vsmile: naken_asm is not installed under .toolchain/naken_asm')
    raw = build / 'nano_vsmile.bin'
    env = os.environ.copy()
    mingw = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw.is_dir():
        env['PATH'] = str(mingw) + os.pathsep + env.get('PATH', '')
    # u'nSP conditional jumps reach +-63 words. Relax the ones naken rejects
    # into an inverted short jump around a 2-word goto, then assemble again.
    import re
    inverse = {'je': 'jne', 'jne': 'je', 'jz': 'jnz', 'jnz': 'jz', 'jl': 'jge', 'jge': 'jl',
               'jg': 'jle', 'jle': 'jg', 'jb': 'jae', 'jae': 'jb', 'ja': 'jbe', 'jbe': 'ja',
               'jpl': 'jmi', 'jmi': 'jpl', 'jvc': 'jvs', 'jvs': 'jvc', 'jcc': 'jcs', 'jcs': 'jcc'}
    source_file = build / 'nano_vsmile.s'
    for attempt in range(200):
        if raw.is_file():
            raw.unlink()
        result = subprocess.run([str(naken), '-l', '-I', str(build), '-type', 'bin', '-o', str(raw),
                                 str(source_file)], cwd=build, capture_output=True, text=True, env=env)
        if result.returncode == 0 and raw.is_file():
            break
        match = re.search(r'Offset out of range.*?nano_vsmile\.s:(\d+)', result.stdout + result.stderr)
        if not match:
            raise NanoError('vsmile: naken_asm failed:\n' + result.stdout + result.stderr)
        lines = source_file.read_text(encoding='ascii').splitlines()
        index = int(match.group(1)) - 1
        parts = lines[index].split()
        if not parts or parts[0] not in inverse and parts[0] != 'jmp':
            raise NanoError(f'vsmile: cannot relax line {index + 1}: {lines[index]}')
        target = parts[1]
        if parts[0] == 'jmp':
            lines[index] = f'  goto {target}'
        else:
            lines[index:index + 1] = [f'  {inverse[parts[0]]} relax_{attempt}', f'  goto {target}',
                                      f'relax_{attempt}:']
        source_file.write_text('\n'.join(lines) + '\n', encoding='ascii')
    else:
        raise NanoError('vsmile: branch relaxation did not converge')
    data = raw.read_bytes()
    # naken writes from the lowest .org (0x4000); the cartridge image is a
    # word-for-word copy of the CPU space, so pad the start and the end.
    image = bytearray(0x20000)
    image[0x8000:0x8000 + len(data)] = data
    vector = image[0xFFF7 * 2] | (image[0xFFF7 * 2 + 1] << 8)
    if vector != 0x4000:
        raise NanoError(f'vsmile: reset vector is 0x{vector:04x}, expected 0x4000')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(bytes(image))
    print(f'Created Nano V.Smile ROM: {output} ({len(image):,} bytes, '
          f'{len(program.words)} P-code words, {sprites} sprite tiles)')
    return bytes(image)


# ---------------------------------------------------------------- Game.com
GAMECOM_SHEET_OFFSET = 0x7400    # cartridge offset of the DMA sheet (bank 17, line 208)
GAMECOM_SHEET_LINES = 48         # 32 font lines + 16 sprite lines, 64 bytes each
GAMECOM_MAX_SPRITES = 16         # sheet slots; slot 0 is the built-in ball


GAMECOM_HANDLERS = NANO_SOUND_HANDLERS
GAMECOM_SG_CLOCK = 2764800       # SG sample clock; a 32-sample wave cycle plays at clock / 32 / period


def _nano_scores(program, source, port):
    """{(kind, id): [(Hz, frames)]} for the .m8t sound (kind 2) and music
    (kind 6) assets with ids 1-15. Notes longer than 255 frames are split.
    Other ids, or sounds that are not .m8t scores, fall back to the beep."""
    from m8t.m8t_core import parse_m8t_file
    base = Path(source).parent if source else None
    scores = {}
    for ident, kind, path in program.assets:
        if kind not in (2, 6) or base is None or not (1 <= ident <= 15) or (kind, ident) in scores:
            continue
        file = Path(path)
        if not file.is_absolute():
            file = base / path
        if file.suffix.lower() != '.m8t' or not file.is_file():
            continue
        try:
            raw = parse_m8t_file(file)
        except ValueError as error:
            raise NanoError(f'{port}: {file.name}: {error}') from error
        notes = []
        for freq, frames in raw:
            while frames > 0:
                step = min(frames, 255)
                notes.append((freq, step))
                frames -= step
        scores[(kind, ident)] = notes
    return scores


def _gamecom_sound_tables(program, source):
    """Note lists (frames byte, SG period word; period 0 = rest)."""
    def period(freq):
        return 0 if freq <= 0 else max(1, min(0xFFFF, round(GAMECOM_SG_CLOCK / 32 / freq)))
    tables = {2: [0] * 16, 6: [0] * 16}
    lines = []
    for (kind, ident), notes in sorted(_nano_scores(program, source, 'gamecom').items()):
        label = f'nano_snd_{kind}_{ident}'
        tables[kind][ident] = label
        lines.append(f'{label}:')
        for freq, frames in notes:
            lines.append(f'  .db {frames}')
            lines.append(f'  .dw {period(freq)}')
        lines.append('  .db 0')
    lines.append('nano_beep:')
    lines += ['  .db 10', f'  .dw {period(880)}', '  .db 0']
    for name, kind in (('nano_sfx_tab', 2), ('nano_mus_tab', 6)):
        lines.append(f'{name}:')
        lines.append('  .dw ' + ', '.join(str(v) for v in tables[kind]))
    return lines


VSMILE_SPU_RATE = 281250         # SPU sample rate = phase * 281250 / 2^19


def _vsmile_sound_tables(program, source):
    """Note lists in words: frames, phase low, phase high (phase 0 = rest)."""
    def phase(freq):
        return 0 if freq <= 0 else min(0x7FFFF, round(freq * 32 * (1 << 19) / VSMILE_SPU_RATE))
    tables = {2: ['0'] * 16, 6: ['0'] * 16}
    lines = []
    for (kind, ident), notes in sorted(_nano_scores(program, source, 'vsmile').items()):
        label = f'nano_snd_{kind}_{ident}'
        tables[kind][ident] = label
        lines.append(f'{label}:')
        for freq, frames in notes:
            p = phase(freq)
            lines.append(f'  .dw {frames}, 0x{p & 0xFFFF:04x}, 0x{p >> 16:04x}')
        lines.append('  .dw 0')
    p = phase(880)
    lines.append('nano_beep:')
    lines.append(f'  .dw 10, 0x{p & 0xFFFF:04x}, 0x{p >> 16:04x}, 0')
    for name, kind in (('nano_sfx_tab', 2), ('nano_mus_tab', 6)):
        lines.append(f'{name}:')
        lines.append('  .dw ' + ', '.join(tables[kind]))
    return lines


def _gamecom_shade(p):
    """RGBA16 pixel -> 2bpp DMA colour (0 transparent, 1 light, 2 dark, 3 black)."""
    if not p & 1:
        return 0
    r, g, b = p >> 11, (p >> 6) & 31, (p >> 1) & 31
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    return 1 if lum > 21 else (2 if lum > 10 else 3)


def _gamecom_sprites(program, source):
    from make_console_assets import load_image, rgba16
    images = {}
    base = Path(source).parent if source else None
    for ident, kind, path in program.assets:
        if kind != 1 or base is None or not (1 <= ident <= 15):
            continue
        file = Path(path)
        if not file.is_absolute():
            file = base / path
        if not file.is_file():
            continue
        try:
            rows = load_image(file)
        except ValueError:
            continue
        if len(rows) != 16 or len(rows[0]) != 16:
            continue
        images[ident] = [[_gamecom_shade(rgba16(p)) for p in row] for row in rows]
    ball = [[3 if (x - 7.5) ** 2 + (y - 7.5) ** 2 <= 42 else 0 for x in range(16)] for y in range(16)]
    tiles = [ball]
    spr_map = [0] * 16
    for ident in sorted(images)[:GAMECOM_MAX_SPRITES - 1]:
        tiles.append(images[ident])
        spr_map[ident] = len(tiles) - 1
    return tiles, spr_map


def _gamecom_sheet(tiles):
    """Font and sprites in DMA layout: a sheet line is one screen column
    (64 bytes = 256 pixels down the screen, 2bpp, leftmost pixel in bits 7-6)."""
    from console_font import rows as font_rows
    sheet = [[0] * 256 for _ in range(GAMECOM_SHEET_LINES)]
    for code in range(33, 128):
        px0, line0 = (code & 31) * 8, (code >> 5) * 8
        for gy, bits in enumerate(font_rows(code)[:8]):
            for gx in range(8):
                if bits & (0x80 >> gx):
                    sheet[line0 + gx][px0 + gy] = 3
    for slot, tile in enumerate(tiles):
        for gy in range(16):
            for gx in range(16):
                sheet[32 + gx][slot * 16 + gy] = tile[gy][gx]
    data = bytearray()
    for line in sheet:
        for i in range(0, 256, 4):
            a, b, c, d = line[i:i + 4]
            data.append((a << 6) | (b << 4) | (c << 2) | d)
    return bytes(data)


def _emit_gamecom_data(program, build: Path, source):
    from native_aot import OP_NAMES as names
    (build / 'gamecom_defs.s').write_text(
        '; Generated by tools/build_nano.py - do not edit.\n'
        f'NANO_OPS = {len(names)}\n', encoding='ascii')
    lines = ['; Generated by tools/build_nano.py - do not edit.', 'nano_jumptab:']
    handlers = [GAMECOM_HANDLERS.get(names[i], 'op_nop') for i in range(len(names))]
    for i in range(0, len(handlers), 8):
        lines.append('  .dw ' + ', '.join(handlers[i:i + 8]))
    lines += _gamecom_sound_tables(program, source)
    lines.append('nano_prog:')
    for word in program.words:
        lines.append('  .db {}, {}, {}, {}'.format((word >> 24) & 0xFF, (word >> 16) & 0xFF,
                                                  (word >> 8) & 0xFF, word & 0xFF))
    if not program.words:
        lines.append('  .db 0, 0, 0, 0')
    for table, index in (('nano_bp_create', 0), ('nano_bp_update', 1)):
        values = []
        for create, update, defined in program.blueprints[:NENT['gamecom']]:
            values.append((create if index == 0 else update) if defined else 0xFFFF)
        values += [0xFFFF] * (NENT['gamecom'] - len(values))
        lines.append(f'{table}:')
        lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in values))
    lines.append('nano_entry:')
    lines.append(f'  .dw 0x{program.entry & 0xFFFF:04x}')
    values = [_var_value(kind, value) for _, _, kind, _, value in program.variables][:NVAR]
    values += [0] * (NVAR - len(values))
    lines.append('nano_var_init:')
    lines.append('  .dw ' + ', '.join(f'0x{v:04x}' for v in values))
    lines.append('nano_text_tab:')
    lines.append('  .dw ' + (', '.join(f'nano_text_{i}' for i in range(len(program.texts))) or '0'))
    for i, (_, text) in enumerate(program.texts):
        codes = [str(ord(ch)) for ch in _text_for_vectrex(text)] + ['0']
        lines.append(f'nano_text_{i}:')
        lines.append('  .db ' + ', '.join(codes))
    lines.append('nano_hud_count:')
    lines.append(f'  .db {min(len(program.hud), 255)}')
    lines.append('nano_hud:')
    for kind, ident, x, y in program.hud:
        lines.append(f'  .db {kind & 0xFF}, {ident & 0xFF}')
        lines.append(f'  .dw {x & 0xFFFF}, {y & 0xFFFF}')
    tiles, spr_map = _gamecom_sprites(program, source)
    lines.append('nano_spr_map:')
    lines.append('  .db ' + ', '.join(str(v) for v in spr_map))
    lines.append('data_end:')
    sheet = _gamecom_sheet(tiles)
    lines.append(f'.org 0x{0x2000 + GAMECOM_SHEET_OFFSET - 0x6000:04x}, 0x{GAMECOM_SHEET_OFFSET:04x}')
    lines.append('nano_sheet:')
    for i in range(0, len(sheet), 32):
        lines.append('  .db ' + ', '.join(str(b) for b in sheet[i:i + 32]))
    (build / 'gamecom_data.s').write_text('\n'.join(lines) + '\n', encoding='ascii')
    return len(tiles)


# Cartridge check performed by the Game.com kernel before it lists a cartridge
# (observed in MAME): header[0x1C] must equal (header[0x1A] + header[0x1B]) ^ 0xA5,
# and its low nibble selects three probe locations (8 KiB bank, address in the
# 0x6000 window) whose bytes must add up to 0x5A. Only the probe locations are
# listed here; they are facts about the check, not kernel code.
GAMECOM_PROBES = (
    ((1, 0x73E4), (2, 0x7757), (3, 0x6666)), ((0, 0x7245), (1, 0x7505), (2, 0x6707)),
    ((1, 0x6267), (3, 0x635A), (3, 0x7ABC)), ((0, 0x7AC2), (1, 0x76BB), (4, 0x64E3)),
    ((2, 0x6F27), (2, 0x76E1), (3, 0x7FDB)), ((0, 0x68A7), (3, 0x6B41), (2, 0x7673)),
    ((0, 0x6245), (1, 0x73BE), (4, 0x6B6F)), ((0, 0x7743), (2, 0x7F7E), (3, 0x6376)),
    ((1, 0x6875), (1, 0x7764), (2, 0x6FD0)), ((1, 0x630F), (2, 0x64E7), (3, 0x67B1)),
    ((1, 0x6209), (1, 0x74F1), (1, 0x7AA8)), ((1, 0x600D), (1, 0x73C9), (3, 0x63EC)),
    ((1, 0x79A7), (2, 0x7F4B), (3, 0x6078)), ((0, 0x7327), (1, 0x624C), (3, 0x7086)),
    ((1, 0x6903), (2, 0x6F72), (3, 0x6600)), ((0, 0x7108), (1, 0x7ABB), (2, 0x790A)),
)


def _gamecom_sign(image: bytearray, used: int) -> bytes:
    """Make the kernel accept the cartridge: pick a probe set that lands in
    free padding (after the code/tables, before the DMA sheet), write bytes
    that add up to 0x5A there, then set the game id and security byte."""
    for index, probes in enumerate(GAMECOM_PROBES):
        offsets = [(bank * 0x2000 + addr - 0x6000) % len(image) for bank, addr in probes]
        if len(set(offsets)) == 3 and all(used <= o < GAMECOM_SHEET_OFFSET for o in offsets):
            break
    else:
        raise NanoError('gamecom: no free space for the cartridge check bytes')
    image[offsets[0]], image[offsets[1]], image[offsets[2]] = 0x00, 0x00, 0x5A
    security = 0x30 | index
    id0 = 0x4D
    id1 = ((security ^ 0xA5) - id0) & 0xFF
    image[0x1A], image[0x1B], image[0x1C] = id0, id1, security
    return bytes(image)


def build_gamecom(program, output: Path, source=None):
    from nanoasm.asm_sm8500 import assemble
    source_dir = ROOT / 'src' / 'ports' / 'nano' / 'gamecom'
    build = ROOT / 'build' / 'nano' / 'gamecom'
    build.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source_dir / 'nano_gamecom.s', build / 'nano_gamecom.s')
    sprites = _emit_gamecom_data(program, build, source)
    image, symbols = assemble(build / 'nano_gamecom.s', 0x8000)
    if len(image) != 0x8000:
        raise NanoError(f'gamecom: cartridge image is {len(image)} bytes, expected 32768')
    end = symbols['data_end']
    if end > 0xA000 or end - 0x4000 > GAMECOM_SHEET_OFFSET:
        raise NanoError(f'gamecom: code and tables end at 0x{end:04x}; they must fit 0x4000-0x9FFF')
    if image[5:14] != b'TigerDMGC':
        raise NanoError('gamecom: cartridge header was not emitted')
    image = _gamecom_sign(bytearray(image), end - 0x4000)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(image)
    (build / 'symbols.txt').write_text(
        '\n'.join(f'{k} 0x{v:04x}' for k, v in sorted(symbols.items(), key=lambda kv: kv[1])) + '\n',
        encoding='ascii')
    print(f'Created Nano Game.com ROM: {output} ({len(image):,} bytes, '
          f'{len(program.words)} P-code words, {sprites} sprite slots, '
          f'code+tables {end - 0x4000:,} of 24,576 bytes)')
    return image


def build(data: bytes, port: str, output: Path, source=None):
    if port not in NANO_PORTS:
        raise NanoError(f'unknown Nano port: {port}')
    program = parse_pcode(data)
    validate(program, port)
    if port == 'gamecom':
        return build_gamecom(program, output, source)
    if port == 'vsmile':
        return build_vsmile(program, output, source)
    if port == 'vectrex':
        return build_vectrex(program, output)
    if port == 'atari2600':
        return build_atari2600(program, output)
    if port == 'intv':
        return build_intv(program, output)
    raise NanoError(f'{port}: the Nano kernel for this console is not implemented yet')


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', choices=sorted(NANO_PORTS))
    parser.add_argument('pcode', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    build(args.pcode.read_bytes(), args.port, args.output)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
