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

NANO_PORTS = {'vectrex': 33, 'intv': 34, 'atari2600': 35}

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

NENT = {'vectrex': 8, 'intv': 4, 'atari2600': 2}
REG_LIMIT = {'vectrex': 16, 'intv': 16, 'atari2600': 8}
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
        for create, update, defined in program.blueprints:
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


def build(data: bytes, port: str, output: Path):
    if port not in NANO_PORTS:
        raise NanoError(f'unknown Nano port: {port}')
    program = parse_pcode(data)
    validate(program, port)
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
