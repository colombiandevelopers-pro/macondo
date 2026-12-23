#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Small two-pass assembler for the Sanyo LC86K series (Sega VMU / Dreamcast).

The instruction set is the one documented by Marcus Comstedt for the VMS
(LC86000-compatible).  Only this assembler and ``build_vmu.py`` know about the
target, so nothing here is derived from third-party SDKs.

Syntax (one statement per line, ``;`` starts a comment)::

    label:  mnemonic operand[,operand...]
            .org  expr          set the location counter
            .db   expr|"str",.. bytes          .dw  expr,..  16-bit little endian
            .dwb  expr,..       16-bit big endian          .ds  count[,fill]
            .equ  name,expr     constant                    .align n[,fill]
            .macro name a,b ... .endm    textual macros (\\a substitution, \\@ unique id)

Operands: ``#imm`` immediate, ``@R0``..``@R3`` indirect, anything else is a
direct 9-bit RAM/SFR address expression.  Branches (``br bz bnz be bne bp bn bpc
dbnz``) that cannot reach their label are relaxed automatically into an inverse
short branch over a ``jmpf``.  Expressions are Python expressions with ``lo()``,
``hi()`` and all symbols; ``$FF`` and ``%1010`` literals are accepted.
"""
from __future__ import annotations

import re


class AsmError(ValueError):
    pass


SFR = {
    'ACC': 0x100, 'PSW': 0x101, 'B': 0x102, 'C': 0x103, 'TRL': 0x104, 'TRH': 0x105,
    'SP': 0x106, 'PCON': 0x107, 'IE': 0x108, 'IP': 0x109, 'EXT': 0x10D, 'OCR': 0x10E,
    'T0CON': 0x110, 'T0PRR': 0x111, 'T0L': 0x112, 'T0LR': 0x113, 'T0H': 0x114,
    'T0HR': 0x115, 'T1CNT': 0x118, 'T1LC': 0x11A, 'T1L': 0x11B, 'T1LR': 0x11B,
    'T1HC': 0x11C, 'T1H': 0x11D, 'T1HR': 0x11D, 'MCR': 0x120, 'STAD': 0x122,
    'CNR': 0x123, 'TDR': 0x124, 'XBNK': 0x125, 'VCCR': 0x127, 'SCON0': 0x130,
    'SBUF0': 0x131, 'SBR': 0x132, 'SCON1': 0x134, 'SBUF1': 0x135, 'P1': 0x144,
    'P1DDR': 0x145, 'P1FCR': 0x146, 'P3': 0x14C, 'P3DDR': 0x14D, 'P3INT': 0x14E,
    'P7': 0x15C, 'I01CR': 0x15D, 'I23CR': 0x15E, 'ISL': 0x15F, 'VSEL': 0x163,
    'VRMAD1': 0x164, 'VRMAD2': 0x165, 'VTRBF': 0x166, 'VLREG': 0x167, 'BTCR': 0x17F,
    'XRAM': 0x180,
}

# Opcode bases ---------------------------------------------------------------
ALU = {'add': 0x80, 'addc': 0x90, 'sub': 0xA0, 'subc': 0xB0, 'or': 0xD0, 'and': 0xE0, 'xor': 0xF0}
IMPLIED = {'nop': 0x00, 'ret': 0xA0, 'reti': 0xB0, 'ror': 0xC0, 'rorc': 0xD0, 'rol': 0xE0,
           'rolc': 0xF0, 'ldc': 0xC1, 'mul': 0x30, 'div': 0x40}
BITOPS = {'set1': 0xE8, 'clr1': 0xC8, 'not1': 0xA8}
BITBR = {'bp': 0x68, 'bpc': 0x48, 'bn': 0x88}
INVERSE = {'bz': 'bnz', 'bnz': 'bz', 'be': 'bne', 'bne': 'be', 'bp': 'bn', 'bn': 'bp'}
BRANCHES = {'br', 'bz', 'bnz', 'be', 'bne', 'bp', 'bn', 'bpc', 'dbnz'}


def _number(token):
    if token.startswith('$'):
        return str(int(token[1:], 16))
    if token.startswith('%'):
        return str(int(token[1:], 2))
    return token


_TOKEN = re.compile(r"'(?:\\.|[^'])'|\$[0-9A-Fa-f]+|%[01]+|0[xX][0-9A-Fa-f]+|\w+|.", re.S)


def _prepare(expr):
    out = []
    for token in _TOKEN.findall(expr):
        if token[0] in '$%' and len(token) > 1:
            out.append(_number(token))
        elif token.startswith("'") and len(token) >= 3:
            out.append(str(ord(token[1:-1].encode().decode('unicode_escape'))))
        else:
            out.append(token)
    return ''.join(out)


def split_operands(text):
    parts, depth, current, quote = [], 0, '', ''
    for ch in text:
        if quote:
            current += ch
            if ch == quote:
                quote = ''
        elif ch in '"\'':
            quote = ch
            current += ch
        elif ch in '([':
            depth += 1
            current += ch
        elif ch in ')]':
            depth -= 1
            current += ch
        elif ch == ',' and depth == 0:
            parts.append(current.strip())
            current = ''
        else:
            current += ch
    if current.strip() or parts:
        parts.append(current.strip())
    return parts


class Assembler:
    def __init__(self):
        self.symbols = {k.lower(): v for k, v in SFR.items()}
        self.symbols.update({'r0': 0, 'r1': 1, 'r2': 2, 'r3': 3})
        self.items = []
        self.macros = {}
        self.macro_counter = 0

    # ---------------------------------------------------------------- parsing
    def _expand(self, text):
        lines = text.splitlines()
        out, i = [], 0
        while i < len(lines):
            raw = self._strip(lines[i])
            i += 1
            m = re.match(r'\s*\.macro\s+(\w+)\s*(.*)$', raw, re.I)
            if m:
                name, params = m.group(1).lower(), [p for p in split_operands(m.group(2)) if p]
                body = []
                while i < len(lines) and not re.match(r'\s*\.endm\b', self._strip(lines[i]), re.I):
                    body.append(lines[i])
                    i += 1
                i += 1
                self.macros[name] = (params, body)
                continue
            out.append(raw)
        # expand invocations (repeat for nested macros)
        for _ in range(8):
            changed, result = False, []
            for raw in out:
                m = re.match(r'^(\s*(?:\w+:\s*)?)(\w+)\s*(.*)$', raw)
                if m and m.group(2).lower() in self.macros:
                    params, body = self.macros[m.group(2).lower()]
                    args = split_operands(m.group(3))
                    if len(args) != len(params):
                        raise AsmError(f'macro {m.group(2)}: expected {len(params)} arguments: {raw.strip()}')
                    self.macro_counter += 1
                    if m.group(1).strip():
                        result.append(m.group(1).rstrip())
                    for line in body:
                        line = self._strip(line).replace('\\@', f'_m{self.macro_counter}')
                        for p, a in zip(params, args):
                            line = re.sub(r'\\' + re.escape(p) + r'(?!\w)', a, line)
                        result.append(line)
                    changed = True
                else:
                    result.append(raw)
            out = result
            if not changed:
                break
        return out

    @staticmethod
    def _strip(line):
        quote = ''
        for i, ch in enumerate(line):
            if quote:
                if ch == quote:
                    quote = ''
            elif ch in '"\'':
                quote = ch
            elif ch == ';':
                return line[:i].rstrip()
        return line.rstrip()

    def parse(self, text, name='<asm>'):
        for number, raw in enumerate(self._expand(text), 1):
            line = raw.strip()
            while True:
                m = re.match(r'^([A-Za-z_.][\w.]*):\s*(.*)$', line)
                if not m:
                    break
                self.items.append(('label', m.group(1).lower(), number))
                line = m.group(2)
            if not line:
                continue
            m = re.match(r'^(\.?\w+)\s*(.*)$', line)
            if not m:
                raise AsmError(f'{name}:{number}: cannot parse "{line}"')
            op, rest = m.group(1).lower(), m.group(2).strip()
            ops = split_operands(rest) if rest else []
            self.items.append(('stmt', op, ops, number, line))

    # ---------------------------------------------------------------- helpers
    def value(self, expr, line=0):
        text = _prepare(expr.strip())
        env = {k: v for k, v in self.symbols.items()}
        env['lo'] = lambda v: v & 0xFF
        env['hi'] = lambda v: (v >> 8) & 0xFF
        text = re.sub(r'[A-Za-z_.][\w.]*', lambda mm: mm.group(0).lower()
                      if mm.group(0).lower() not in ('lo', 'hi') else mm.group(0), text)
        text = text.replace('.', '_dot_')
        env = {k.replace('.', '_dot_'): v for k, v in env.items()}
        try:
            return int(eval(text, {'__builtins__': {}}, env))
        except NameError as error:
            raise AsmError(f'line {line}: undefined symbol in "{expr}" ({error})') from None
        except Exception as error:
            raise AsmError(f'line {line}: bad expression "{expr}": {error}') from None

    @staticmethod
    def _kind(operand):
        if operand.startswith('#'):
            return 'imm'
        if re.match(r'^@r[0-3]$', operand, re.I):
            return 'ind'
        return 'dir'

    # ------------------------------------------------------------------ sizes
    def _size(self, stmt, relaxed):
        op, ops, line = stmt[1], stmt[2], stmt[3]
        if op in IMPLIED:
            return 1
        if op in ('.db',):
            total = 0
            for operand in ops:
                total += len(self._string(operand)) if operand.startswith('"') else 1
            return total
        if op == '.dw' or op == '.dwb':
            return 2 * len(ops)
        if op in ('ld', 'st'):
            return 1 if self._kind(ops[0]) == 'ind' else 2
        if op == 'mov':
            return 2 if self._kind(ops[1]) == 'ind' else 3
        if op in ALU:
            return 1 if self._kind(ops[0]) == 'ind' else 2
        if op in ('inc', 'dec'):
            return 1 if self._kind(ops[0]) == 'ind' else 2
        if op in ('push', 'pop', 'xch'):
            return 1 if self._kind(ops[0]) == 'ind' else 2
        if op in BITOPS:
            return 2
        if op in ('callf', 'jmpf', 'call', 'jmp'):
            return 3 if op in ('callf', 'jmpf') else 2
        if op in ('callr', 'brf'):
            return 3
        if op in BRANCHES:
            return self._branch_size(op, ops, relaxed)
        raise AsmError(f'line {line}: unknown statement "{op}"')

    def _short_size(self, op, ops):
        if op in ('br', 'bz', 'bnz'):
            return 2
        if op == 'be' or op == 'bne':
            return 3
        if op == 'dbnz':
            return 3 if self._kind(ops[0]) == 'dir' else 2
        return 3          # bp, bn, bpc

    def _branch_size(self, op, ops, relaxed):
        short = self._short_size(op, ops)
        if not relaxed:
            return short
        if op == 'br':
            return 3
        if op in INVERSE:
            return short + 3
        return short + 2 + 3        # dbnz / bpc: op, br over, jmpf

    @staticmethod
    def _string(token):
        return token[1:-1].encode('latin-1').decode('unicode_escape').encode('latin-1')

    # ----------------------------------------------------------------- layout
    def assemble(self, text=None, name='<asm>'):
        if text is not None:
            self.parse(text, name)
        relaxed = set()
        for _ in range(64):
            image, grow = self._pass(relaxed)
            if not grow:
                return image
            relaxed |= grow
        raise AsmError('branch relaxation did not converge')

    def _pass(self, relaxed):
        # pass 1: addresses
        address, addrs, labels = 0, {}, {}
        self.symbols = {k: v for k, v in self.symbols.items() if k in {s.lower() for s in SFR} or k in ('r0', 'r1', 'r2', 'r3')
                        or k in self._equs()}
        for index, item in enumerate(self.items):
            if item[0] == 'label':
                self.symbols[item[1]] = address
                labels[item[1]] = address
                continue
            op = item[1]
            addrs[index] = address
            if op == '.org':
                address = self.value(item[2][0], item[3])
            elif op == '.equ':
                self.symbols[item[2][0].lower()] = self.value(item[2][1], item[3])
            elif op == '.ds':
                address += self.value(item[2][0], item[3])
            elif op == '.align':
                n = self.value(item[2][0], item[3])
                address = (address + n - 1) // n * n
            else:
                address += self._size(item, index in relaxed)
        # pass 2: encode
        segments, grow = {}, set()
        for index, item in enumerate(self.items):
            if item[0] == 'label':
                continue
            op, ops, line = item[1], item[2], item[3]
            at = addrs[index]
            if op == '.org' or op == '.equ':
                continue
            if op == '.ds':
                count = self.value(ops[0], line)
                fill = self.value(ops[1], line) if len(ops) > 1 else 0
                self._emit(segments, at, bytes([fill & 0xFF]) * count)
                continue
            if op == '.align':
                n = self.value(ops[0], line)
                fill = self.value(ops[1], line) if len(ops) > 1 else 0
                end = (at + n - 1) // n * n
                self._emit(segments, at, bytes([fill & 0xFF]) * (end - at))
                continue
            try:
                data = self._encode(item, at, index in relaxed, grow, index)
            except AsmError:
                raise
            self._emit(segments, at, data)
        image = bytearray()
        for start in sorted(segments):
            if len(image) < start:
                image.extend(b'\x00' * (start - len(image)))
            elif len(image) > start:
                raise AsmError(f'overlapping output at ${start:04X}')
            image.extend(segments[start])
        self.labels = labels
        return bytes(image), grow

    def _equs(self):
        return {item[2][0].lower() for item in self.items if item[0] == 'stmt' and item[1] == '.equ'}

    @staticmethod
    def _emit(segments, at, data):
        if not data:
            return
        # merge with the previous segment when contiguous
        for start in list(segments):
            if start + len(segments[start]) == at:
                segments[start] += data
                return
        segments[at] = bytearray(data)

    # ----------------------------------------------------------------- encode
    def _d9(self, operand, line):
        value = self.value(operand, line)
        if not 0 <= value <= 0x1FF:
            raise AsmError(f'line {line}: direct address ${value:X} out of range in "{operand}"')
        return value

    def _imm(self, operand, line):
        value = self.value(operand[1:], line)
        if not -128 <= value <= 255:
            raise AsmError(f'line {line}: immediate {value} does not fit 8 bits')
        return value & 0xFF

    def _encode(self, item, at, is_relaxed, grow, index):
        op, ops, line = item[1], item[2], item[3]
        v = lambda text: self.value(text, line)
        if op in IMPLIED:
            return bytes([IMPLIED[op]])
        if op == '.db':
            out = bytearray()
            for operand in ops:
                if operand.startswith('"'):
                    out += self._string(operand)
                else:
                    value = v(operand)
                    if not -128 <= value <= 255:
                        raise AsmError(f'line {line}: byte value {value} out of range')
                    out.append(value & 0xFF)
            return bytes(out)
        if op == '.dw':
            return b''.join((v(o) & 0xFFFF).to_bytes(2, 'little') for o in ops)
        if op == '.dwb':
            return b''.join((v(o) & 0xFFFF).to_bytes(2, 'big') for o in ops)
        if op in ('ld', 'st'):
            base = 0x00 if op == 'ld' else 0x10
            kind = self._kind(ops[0])
            if kind == 'ind':
                return bytes([base | 0x04 | int(ops[0][2])])
            if kind == 'imm':
                raise AsmError(f'line {line}: {op} has no immediate form (use mov)')
            d = self._d9(ops[0], line)
            return bytes([base | 0x02 | (d >> 8), d & 0xFF])
        if op == 'mov':
            if self._kind(ops[0]) != 'imm':
                raise AsmError(f'line {line}: mov needs "#imm,dest"')
            i = self._imm(ops[0], line)
            if self._kind(ops[1]) == 'ind':
                return bytes([0x24 | int(ops[1][2]), i])
            d = self._d9(ops[1], line)
            return bytes([0x22 | (d >> 8), d & 0xFF, i])
        if op in ALU:
            base, kind = ALU[op], self._kind(ops[0])
            if kind == 'imm':
                return bytes([base | 1, self._imm(ops[0], line)])
            if kind == 'ind':
                return bytes([base | 4 | int(ops[0][2])])
            d = self._d9(ops[0], line)
            return bytes([base | 2 | (d >> 8), d & 0xFF])
        if op in ('inc', 'dec', 'push', 'pop', 'xch'):
            base = {'inc': 0x62, 'dec': 0x72, 'push': 0x60, 'pop': 0x70, 'xch': 0xC2}[op]
            kind = self._kind(ops[0])
            if kind == 'ind':
                if op in ('push', 'pop'):
                    raise AsmError(f'line {line}: {op} has no indirect form')
                return bytes([(base & 0xF0) | 4 | int(ops[0][2]) | (base & 0x0F & 0)])
            d = self._d9(ops[0], line)
            return bytes([base | (d >> 8), d & 0xFF])
        if op in BITOPS:
            d, b = self._d9(ops[0], line), v(ops[1])
            if not 0 <= b <= 7:
                raise AsmError(f'line {line}: bit number {b} out of range')
            return bytes([BITOPS[op] | ((d >> 8) << 4) | b, d & 0xFF])
        if op in ('jmpf', 'callf'):
            t = v(ops[0]) & 0xFFFF
            return bytes([0x21 if op == 'jmpf' else 0x20, t >> 8, t & 0xFF])
        if op in ('jmp', 'call'):
            t = v(ops[0]) & 0xFFFF
            if (t >> 12) != ((at + 2) >> 12):
                raise AsmError(f'line {line}: {op} target ${t:04X} is outside the 4K segment of ${at:04X}')
            first = (0x28 if op == 'jmp' else 0x08) | (((t >> 11) & 1) << 4) | ((t >> 8) & 7)
            return bytes([first, t & 0xFF])
        if op in ('callr', 'brf'):
            t = v(ops[0])
            return bytes([0x10 if op == 'callr' else 0x11]) + ((t - at - 2) & 0xFFFF).to_bytes(2, 'little')
        if op in BRANCHES:
            return self._encode_branch(op, ops, at, is_relaxed, grow, index, line)
        raise AsmError(f'line {line}: unknown statement "{op}"')

    def _short(self, op, ops, rel, line):
        """Encode a short branch with a signed 8-bit displacement ``rel``."""
        r = rel & 0xFF
        if op == 'br':
            return bytes([0x01, r])
        if op == 'bz':
            return bytes([0x80, r])
        if op == 'bnz':
            return bytes([0x90, r])
        if op in ('be', 'bne'):
            base = 0x31 if op == 'be' else 0x41
            kind = self._kind(ops[0])
            if kind == 'imm':
                return bytes([base, self._imm(ops[0], line), r])
            if kind == 'ind':
                return bytes([base + 3 + int(ops[0][2]) , self._imm(ops[1], line), r])
            d = self._d9(ops[0], line)
            return bytes([base + 1 | (d >> 8), d & 0xFF, r])
        if op in BITBR:
            d, b = self._d9(ops[0], line), self.value(ops[1], line)
            return bytes([BITBR[op] | ((d >> 8) << 4) | b, d & 0xFF, r])
        if op == 'dbnz':
            kind = self._kind(ops[0])
            if kind == 'ind':
                return bytes([0x54 | int(ops[0][2]), r])
            d = self._d9(ops[0], line)
            return bytes([0x52 | (d >> 8), d & 0xFF, r])
        raise AsmError(f'line {line}: bad branch {op}')

    def _encode_branch(self, op, ops, at, relaxed, grow, index, line):
        target = self.value(ops[-1], line)
        # operands without the label
        args = ops[:-1]
        short = self._short_size(op, args)
        if not relaxed:
            rel = target - (at + short)
            if -128 <= rel <= 127:
                return self._short(op, args, rel, line)
            grow.add(index)
            return b'\x00' * short
        if op == 'br':
            return bytes([0x11]) + ((target - at - 2) & 0xFFFF).to_bytes(2, 'little')
        jump = bytes([0x21, (target >> 8) & 0xFF, target & 0xFF])
        if op in INVERSE:
            return self._short(INVERSE[op], args, 3, line) + jump
        # dbnz / bpc: "op taken ; br skip ; taken: jmpf target ; skip:"
        return self._short(op, args, 2, line) + bytes([0x01, 3]) + jump


def assemble(text, name='<asm>'):
    asm = Assembler()
    image = asm.assemble(text, name)
    return image, asm.labels


if __name__ == '__main__':
    import sys
    src = open(sys.argv[1], encoding='utf-8').read()
    data, labels = assemble(src, sys.argv[1])
    open(sys.argv[2], 'wb').write(data)
    print(f'{len(data)} bytes')
