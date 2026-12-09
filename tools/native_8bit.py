# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Experimental ahead-of-time lowering of the Macondo compiler's disk IR.

This runs on the host. The generated program contains neither IR nor a VM.
Only the deliberately supported WORLD subset is accepted; reject everything
else rather than silently changing the meaning of a game.
"""
import struct
from pathlib import Path

HEADER_SIZE = 14 + 16 * 5 + 96 * 130 + 64 * 130 + 2 + 64 * 164 + 2 + 32 * 6
VARIABLE_COUNT_OFFSET = 14 + 16 * 5 + 96 * 130 + 64 * 130
VARIABLE_OFFSET = VARIABLE_COUNT_OFFSET + 2
HUD_COUNT_OFFSET = VARIABLE_OFFSET + 64 * 164

# Stable opcode numbers, as defined in src/vm/bytecode.h.
NAMES = ('NOP LOADI MOV ADD SUB ADDI SUBI GET_PROP SET_PROP KEY_DOWN KEY_PRESSED '
         'CMP_LT CMP_GT CMP_EQ JMP JMP_FALSE SPAWN DESTROY COLLISION ADD_SCORE '
         'PLAY_SOUND SET_FONT SET_TEXT_COLOR DRAW_TEXT DRAW_SCORE SET_POSITION '
         'INCREMENT_SCORE DRAW_SCORE_TEXT LOAD_VAR STORE_VAR DRAW_VAR MOVE_LEFT '
         'MOVE_RIGHT MOVE_BY_V0 RET').split()


def generate(data: bytes, port: str) -> str:
    if len(data) < HEADER_SIZE:
        raise ValueError('native 8-bit: truncated intermediate header')
    magic, count, target, _, entry, assets, texts = struct.unpack_from('<IHBBHHH', data)
    if magic != 0x4d434d32 or len(data) != HEADER_SIZE + count * 4:
        raise ValueError('native 8-bit: invalid intermediate format or instruction count')
    if target != {'gb': 12, 'nes': 13}[port]:
        raise ValueError('native 8-bit: intermediate target does not match selected port')
    if assets or texts or struct.unpack_from('<H', data, HUD_COUNT_OFFSET)[0]:
        raise ValueError('native 8-bit: assets, text and HUD are not supported yet')
    if any(data[14 + i * 5 + 4] for i in range(16)):
        raise ValueError('native 8-bit: entities are not supported yet')
    if entry == 0xffff or entry >= count:
        raise ValueError('native 8-bit: a WORLD block is required')
    if entry != 0:
        raise ValueError('native 8-bit: only WORLD code is supported')
    var_count = struct.unpack_from('<H', data, VARIABLE_COUNT_OFFSET)[0]
    if var_count > 64:
        raise ValueError('native 8-bit: invalid variable count')
    variables = []
    for i in range(var_count):
        offset = VARIABLE_OFFSET + i * 164
        ident, scope, kind = struct.unpack_from('<HBB', data, offset)
        if ident != i or scope != 1 or kind != 1:
            raise ValueError('native 8-bit: only global int variables are supported')
        value = struct.unpack_from('<i', data, offset + 36)[0]
        variables.append(((value + 32768) % 65536) - 32768)
    words = struct.unpack_from('<' + 'I' * count, data, HEADER_SIZE)
    decoded = []
    targets = set()
    regs = set()
    for ip, word in enumerate(words):
        op, a, b, c = word >> 24, (word >> 16) & 255, (word >> 8) & 255, word & 255
        name = NAMES[op] if op < len(NAMES) else f'opcode {op}'
        imm = word & 65535
        signed = imm if imm < 32768 else imm - 65536
        if name in ('LOADI',): used = (a,)
        elif name in ('MOV',): used = (a, b)
        elif name in ('ADD', 'SUB', 'CMP_LT', 'CMP_GT', 'CMP_EQ'): used = (a, b, c)
        elif name in ('ADDI', 'SUBI'): used = (a, b)
        elif name == 'LOAD_VAR': used = (a,)
        elif name == 'STORE_VAR': used = (b,)
        elif name == 'JMP_FALSE': used = (a,)
        elif name in ('NOP', 'JMP', 'RET'): used = ()
        else:
            raise ValueError(f'native 8-bit: {name} at instruction {ip} is not supported yet')
        if any(r >= 16 for r in used):
            raise ValueError(f'native 8-bit: invalid register at instruction {ip}')
        regs.update(used)
        if name == 'LOAD_VAR' and b >= var_count or name == 'STORE_VAR' and a >= var_count:
            raise ValueError(f'native 8-bit: invalid variable at instruction {ip}')
        if name in ('JMP', 'JMP_FALSE'):
            if imm >= count or imm <= ip:
                raise ValueError(f'native 8-bit: invalid or backward jump at instruction {ip}; loops are not supported yet')
            targets.add(imm)
        decoded.append((name, a, b, c, imm, signed))
    if not decoded or decoded[-1][0] != 'RET':
        raise ValueError('native 8-bit: WORLD must end with RET')
    lines = ['/* Generated ahead of time; no P-code or interpreter is linked. */',
             '#include <stdint.h>',
             '#include <gb/gb.h>' if port == 'gb' else '#include "neslib.h"', '']
    # Globals reflect the VM's shared registers and numeric variables. Using
    # separate scalars permits the target compiler to optimize each operation.
    lines += [f'static int16_t v{i} = {value};' for i, value in enumerate(variables)]
    lines += [f'static int16_t r{i};' for i in sorted(regs)]
    lines += ['', 'static void maco_world(void) {']
    for ip, (name, a, b, c, imm, signed) in enumerate(decoded):
        if ip in targets: lines.append(f'L{ip}:')
        small = c if c < 128 else c - 256
        code = {
            'NOP': ';', 'LOADI': f'r{a} = {signed};', 'MOV': f'r{a} = r{b};',
            'ADD': f'r{a} = (int16_t)((uint16_t)r{b} + (uint16_t)r{c});',
            'SUB': f'r{a} = (int16_t)((uint16_t)r{b} - (uint16_t)r{c});',
            'ADDI': f'r{a} = (int16_t)((uint16_t)r{b} + (uint16_t)({small}));',
            'SUBI': f'r{a} = (int16_t)((uint16_t)r{b} - (uint16_t)({small}));',
            'CMP_LT': f'r{a} = r{b} < r{c};', 'CMP_GT': f'r{a} = r{b} > r{c};',
            'CMP_EQ': f'r{a} = r{b} == r{c};', 'JMP': f'goto L{imm};',
            'JMP_FALSE': f'if (!r{a}) goto L{imm};', 'LOAD_VAR': f'r{a} = v{b};',
            'STORE_VAR': f'v{a} = r{b};', 'RET': 'return;',
        }[name]
        lines.append('    ' + code)
    lines += ['}', '', 'void main(void) {', '    maco_world();',
              '    for (;;) vsync();' if port == 'gb' else '    for (;;) ppu_wait_nmi();', '}', '']
    return '\n'.join(lines)


def write_program(pcode: Path, port: str, output: Path, source: Path = None) -> None:
    data = pcode.read_bytes()
    if source is not None:
        from native_small_console import write_program as write_native
        write_native(data, port, source, output)
        return
    has_game_features = len(data) >= HEADER_SIZE and (struct.unpack_from('<H', data, 10)[0] or
                                                       any(data[14 + i * 5 + 4] for i in range(16)))
    if has_game_features:
        if source is None:
            raise ValueError('native 8-bit: source path required to resolve sprite assets')
        from native_8bit_game import generate as generate_game
        result = generate_game(data, port, source)
    else:
        result = generate(data, port)
    output.write_text(result, encoding='ascii')
