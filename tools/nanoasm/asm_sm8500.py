#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Small assembler for the Sharp SM8500 core (SM8521, Tiger Game.com).

Original code. The opcode map and operand encodings follow the behaviour of
MAME's SM8500 core (devices/cpu/sm8500), which is the reference the Game.com
port is validated against. Only the instruction forms the Macondo Nano kernel
needs are implemented; anything else is reported as an error.

Syntax (case-insensitive mnemonics):
  r0..r15          register (page-0 address 0..15); r0..r7 have short forms
  rr0..rr14        register pair (even)
  #expr            immediate
  expr             page-0 address (byte/word operands) or code label
  @rN (rN)+ d(rN)  8-bit indirect (N = 0..7, page-0 pointers)
  @rrN (rrN)+ d(rrN) @expr   16-bit indirect / indexed / absolute
Directives: .org addr[, file_offset]  .db  .dw (big-endian)  .ds n  .ascii
            .equ NAME, expr  (or NAME = expr)  .include "file"  .align n
Pseudo: j [cc,] label  -> BR cc,rel8 when in range, otherwise JMP cc,ad16.
"""
from __future__ import annotations

import re
from pathlib import Path

CC = {'f': 0, 'lt': 1, 'le': 2, 'ule': 3, 'ov': 4, 'mi': 5, 'z': 6, 'eq': 6, 'c': 7, 'ult': 7,
      't': 8, 'ge': 9, 'gt': 10, 'ugt': 11, 'nov': 12, 'pl': 13, 'nz': 14, 'ne': 14,
      'nc': 15, 'uge': 15}
ALU8 = {'cmp': 0, 'add': 1, 'sub': 2, 'adc': 3, 'sbc': 4, 'and': 5, 'or': 6, 'xor': 7}
ALU16 = {'cmpw': 0, 'addw': 1, 'subw': 2, 'adcw': 3, 'sbcw': 4, 'andw': 5, 'orw': 6, 'xorw': 7}
UNARY = {'clr': 0, 'neg': 1, 'com': 2, 'rr': 3, 'rl': 4, 'rrc': 5, 'rlc': 6, 'srl': 7,
         'inc': 8, 'dec': 9, 'sra': 10, 'sll': 11, 'da': 12, 'swap': 13, 'push': 14, 'pop': 15}
WORD1 = {'incw': 0x18, 'decw': 0x19, 'pushw': 0x1E, 'popw': 0x1F, 'exts': 0x2C}
IMPLIED = {'stop': 0xF0, 'halt': 0xF1, 'ret': 0xF8, 'iret': 0xF9, 'clrc': 0xFA, 'comc': 0xFB,
           'setc': 0xFC, 'ei': 0xFD, 'di': 0xFE, 'nop': 0xFF}


class AsmError(ValueError):
    pass


def pair_code(n: int) -> int:
    """rrN -> 3-bit pair code used by the indirect modes (MAME sm8500_b2w)."""
    if n & 1 or not 0 <= n <= 14:
        raise AsmError(f'rr{n} is not a register pair')
    return (n & 6) | (n >> 3)


class Op:
    """Parsed operand: kind in imm, r, rr, dir, ind8, ind16."""

    def __init__(self, kind, n=None, expr=None, mode=None):
        self.kind, self.n, self.expr, self.mode = kind, n, expr, mode


_RE_REG = re.compile(r'^r(1[0-5]|[0-9])$', re.I)
_RE_PAIR = re.compile(r'^rr(1[0-4]|[0-9])$', re.I)
_RE_POSTINC = re.compile(r'^\((r{1,2})(\d+)\)\+$', re.I)
_RE_PREDEC = re.compile(r'^-\((r{1,2})(\d+)\)$', re.I)
_RE_INDEX = re.compile(r'^(.*)\((r{1,2})(\d+)\)$', re.I)


def parse_operand(text: str) -> Op:
    t = text.strip()
    if t.startswith('#'):
        return Op('imm', expr=t[1:].strip())
    m = _RE_REG.match(t)
    if m:
        return Op('r', n=int(m.group(1)))
    m = _RE_PAIR.match(t)
    if m:
        return Op('rr', n=int(m.group(1)))
    if t.startswith('@'):
        inner = t[1:].strip()
        m = _RE_REG.match(inner)
        if m:
            return Op('ind8', n=int(m.group(1)), mode='@')
        m = _RE_PAIR.match(inner)
        if m:
            return Op('ind16', n=int(m.group(1)), mode='@')
        return Op('ind16', n=0, expr=inner, mode='abs')
    m = _RE_POSTINC.match(t)
    if m:
        return Op('ind8' if len(m.group(1)) == 1 else 'ind16', n=int(m.group(2)), mode='+')
    m = _RE_PREDEC.match(t)
    if m:
        return Op('ind8' if len(m.group(1)) == 1 else 'ind16', n=int(m.group(2)), mode='-')
    m = _RE_INDEX.match(t)
    if m and m.group(1).strip():
        return Op('ind8' if len(m.group(2)) == 1 else 'ind16', n=int(m.group(3)),
                  expr=m.group(1).strip(), mode='d')
    return Op('dir', expr=t)


def split_operands(text: str):
    parts, depth, cur, quote = [], 0, '', None
    for ch in text:
        if quote:
            cur += ch
            if ch == quote:
                quote = None
            continue
        if ch in '"\'':
            quote = ch
        elif ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        elif ch == ',' and depth == 0:
            parts.append(cur.strip())
            cur = ''
            continue
        cur += ch
    if cur.strip():
        parts.append(cur.strip())
    return parts


def strip_comment(line: str) -> str:
    out, quote = '', None
    for ch in line:
        if quote:
            out += ch
            if ch == quote:
                quote = None
            continue
        if ch in '"\'':
            quote = ch
        elif ch == ';':
            break
        out += ch
    return out.rstrip()


class Assembler:
    def __init__(self):
        self.symbols = {}
        self.final = False

    # ------------------------------------------------------------ expressions
    def value(self, expr: str, line) -> int:
        e = expr.strip()
        if not e:
            raise AsmError(f'{line}: empty expression')
        if len(e) == 3 and e[0] == e[2] == "'":
            return ord(e[1])
        e = re.sub(r'\$([0-9A-Fa-f]+)', r'0x\1', e)
        e = re.sub(r'\b([0-9][0-9A-Fa-f]*)[hH]\b', lambda m: str(int(m.group(1), 16)), e)

        def name(m):
            word = m.group(0)
            if re.match(r'^0x[0-9a-f]+$', word, re.I) or word.isdigit():
                return word
            if word in ('hi', 'lo'):
                return word
            key = word.lower()
            if key in self.symbols:
                return str(self.symbols[key])
            if self.final:
                raise AsmError(f'{line}: undefined symbol {word}')
            return '0'
        py = re.sub(r'\b[A-Za-z_][A-Za-z0-9_]*\b|\b0x[0-9A-Fa-f]+\b|\b\d+\b', name, e)
        try:
            return int(eval(py, {'__builtins__': {}},  # noqa: S307 - own sources only
                            {'hi': lambda v: (v >> 8) & 0xFF, 'lo': lambda v: v & 0xFF}))
        except AsmError:
            raise
        except Exception as exc:
            raise AsmError(f'{line}: bad expression "{expr}": {exc}') from None

    # ------------------------------------------------------------ source
    def load(self, path: Path, seen=None):
        seen = seen or set()
        path = Path(path).resolve()
        if path in seen:
            raise AsmError(f'recursive include {path}')
        seen = seen | {path}
        out = []
        for number, raw in enumerate(path.read_text(encoding='ascii').splitlines(), 1):
            where = f'{path.name}:{number}'
            text = strip_comment(raw).strip()
            m = re.match(r'^\.include\s+"([^"]+)"$', text, re.I)
            if m:
                out += self.load(path.parent / m.group(1), seen)
                continue
            out.append((where, text))
        return out

    def parse(self, lines):
        items = []
        for where, text in lines:
            if not text:
                continue
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$', text)
            if m:
                items.append(('label', where, m.group(1).lower()))
                text = m.group(2).strip()
                if not text:
                    continue
            m = re.match(r'^([A-Za-z_][A-Za-z0-9_]*)\s*(?:=|\.equ\s)\s*(.+)$', text, re.I)
            if m:
                items.append(('equ', where, m.group(1).lower(), m.group(2)))
                continue
            m = re.match(r'^\.equ\s+([A-Za-z_][A-Za-z0-9_]*)\s*,\s*(.+)$', text, re.I)
            if m:
                items.append(('equ', where, m.group(1).lower(), m.group(2)))
                continue
            parts = text.split(None, 1)
            mnem = parts[0].lower()
            ops = split_operands(parts[1]) if len(parts) > 1 else []
            items.append(('ins', where, mnem, ops, {'long': False}))
        return items

    # ------------------------------------------------------------ encoding
    def byte_addr(self, op: Op, where) -> int:
        if op.kind in ('r', 'rr'):
            return op.n
        if op.kind != 'dir':
            raise AsmError(f'{where}: expected a page-0 address')
        v = self.value(op.expr, where)
        if self.final and not 0 <= v <= 0xFF:
            raise AsmError(f'{where}: address 0x{v:x} is outside page 0')
        return v & 0xFF

    def imm8(self, op: Op, where) -> int:
        v = self.value(op.expr, where)
        if self.final and not -128 <= v <= 255:
            raise AsmError(f'{where}: immediate {v} does not fit 8 bits')
        return v & 0xFF

    def imm16(self, expr, where):
        v = self.value(expr, where)
        if self.final and not -32768 <= v <= 0xFFFF:
            raise AsmError(f'{where}: value {v} does not fit 16 bits')
        return [(v >> 8) & 0xFF, v & 0xFF]

    def ind8(self, op: Op, reg: int, where):
        if op.n > 7:
            raise AsmError(f'{where}: 8-bit indirect needs r0..r7')
        if op.mode == '@':
            return [(reg << 3) | op.n]
        if op.mode == '+':
            return [0x40 | (reg << 3) | op.n]
        if op.mode == '-':
            return [0xC0 | (reg << 3) | op.n]
        if op.n == 0:
            raise AsmError(f'{where}: r0 cannot be an index register')
        return [0x80 | (reg << 3) | op.n, self.value(op.expr, where) & 0xFF]

    def ind16(self, op: Op, reg: int, where):
        if op.mode == 'abs':
            return [0x80 | (reg << 3)] + self.imm16(op.expr, where)
        code = pair_code(op.n)
        if op.mode == '@':
            return [(reg << 3) | code]
        if op.mode == '+':
            return [0x40 | (reg << 3) | code]
        if op.mode == '-':
            return [0xC0 | (reg << 3) | code]
        if code == 0:
            raise AsmError(f'{where}: rr0 cannot be an index register')
        return [0x80 | (reg << 3) | code] + self.imm16(op.expr, where)

    @staticmethod
    def short(op: Op) -> bool:
        return op.kind == 'r' and op.n < 8

    def rel(self, target, pc_after, where):
        dest = self.value(target, where)
        off = dest - pc_after
        if self.final and not -128 <= off <= 127:
            raise AsmError(f'{where}: branch to {target} out of range ({off})')
        return off & 0xFF

    def encode(self, mnem, ops, pc, where, state):
        o = [parse_operand(x) for x in ops]
        n = len(o)
        if mnem in IMPLIED and n == 0:
            return [IMPLIED[mnem]]
        if mnem in ALU8 and n == 2:
            i = ALU8[mnem]
            d, s = o
            if self.short(d) and self.short(s):
                return [0x10 + i, (d.n << 3) | s.n]
            if self.short(d) and s.kind == 'ind8':
                return [0x20 + i] + self.ind8(s, d.n, where)
            if self.short(d) and s.kind == 'ind16':
                return [0x30 + i] + self.ind16(s, d.n, where)
            if s.kind == 'imm':
                return [0x50 + i, self.imm8(s, where), self.byte_addr(d, where)]
            return [0x40 + i, self.byte_addr(s, where), self.byte_addr(d, where)]
        if mnem == 'mov' and n == 2:
            d, s = o
            if s.kind == 'imm':
                if self.short(d):
                    return [0xC0 + d.n, self.imm8(s, where)]
                return [0x58, self.imm8(s, where), self.byte_addr(d, where)]
            if self.short(d) and s.kind == 'ind8':
                return [0x28] + self.ind8(s, d.n, where)
            if d.kind == 'ind8' and self.short(s):
                return [0x29] + self.ind8(d, s.n, where)
            if self.short(d) and s.kind == 'ind16':
                return [0x38] + self.ind16(s, d.n, where)
            if d.kind == 'ind16' and self.short(s):
                return [0x39] + self.ind16(d, s.n, where)
            if self.short(d):
                return [0xB0 + d.n, self.byte_addr(s, where)]
            if self.short(s):
                return [0xB8 + s.n, self.byte_addr(d, where)]
            return [0x48, self.byte_addr(s, where), self.byte_addr(d, where)]
        if mnem == 'movw' and n == 2:
            d, s = o
            if s.kind == 'imm':
                if d.kind == 'rr':
                    return [0x78 + pair_code(d.n)] + self.imm16(s.expr, where)
                return [0x4B, self.byte_addr(d, where)] + self.imm16(s.expr, where)
            if d.kind == 'rr' and s.kind == 'rr':
                return [0x3C, (pair_code(d.n) << 3) | pair_code(s.n)]
            if d.kind == 'rr' and s.kind == 'ind16':
                return [0x3A] + self.ind16(s, pair_code(d.n), where)
            if d.kind == 'ind16' and s.kind == 'rr':
                return [0x3B] + self.ind16(d, pair_code(s.n), where)
            return [0x4A, self.byte_addr(s, where), self.byte_addr(d, where)]
        if mnem in ALU16 and n == 2:
            i = ALU16[mnem]
            d, s = o
            if s.kind == 'imm':
                return [0x68 + i, self.byte_addr(d, where)] + self.imm16(s.expr, where)
            return [0x60 + i, self.byte_addr(s, where), self.byte_addr(d, where)]
        if mnem in UNARY and n == 1:
            return [UNARY[mnem], self.byte_addr(o[0], where)]
        if mnem in WORD1 and n == 1:
            return [WORD1[mnem], self.byte_addr(o[0], where)]
        if mnem in ('bclr', 'bset') and n == 2:
            bit = self.value(o[1].expr, where) & 7
            return [(0xA0 if mnem == 'bclr' else 0xA8) + bit, self.byte_addr(o[0], where)]
        if mnem in ('bbc', 'bbs') and n == 3:
            bit = self.value(o[1].expr, where) & 7
            return [(0x80 if mnem == 'bbc' else 0x88) + bit, self.byte_addr(o[0], where),
                    self.rel(ops[2], pc + 3, where)]
        if mnem == 'btst' and n == 2:
            return [0x2F, self.byte_addr(o[0], where), self.imm8(o[1], where)]
        if mnem in ('mult', 'div') and n == 2:
            d, s = o
            base = 0x4C if mnem == 'mult' else 0x5C
            if s.kind == 'imm':
                return [base + 1, self.imm8(s, where), self.byte_addr(d, where)]
            return [base, self.byte_addr(s, where), self.byte_addr(d, where)]
        if mnem == 'dbnz' and n == 2:
            if not self.short(o[0]):
                raise AsmError(f'{where}: dbnz needs r0..r7')
            return [0x70 + o[0].n, self.rel(ops[1], pc + 2, where)]
        if mnem in ('br', 'jmp', 'j') and n in (1, 2):
            if n == 1 and o[0].kind == 'rr' and mnem == 'jmp':
                return [0x3E, pair_code(o[0].n)]
            cc, target = (8, ops[0]) if n == 1 else (CC.get(ops[0].lower()), ops[1])
            if cc is None:
                raise AsmError(f'{where}: unknown condition {ops[0]}')
            use_long = mnem == 'jmp' or (mnem == 'j' and state['long'])
            if use_long:
                return [0x90 + cc] + self.imm16(target, where)
            if mnem == 'j':
                off = self.value(target, where) - (pc + 2)
                if not -128 <= off <= 127 and self.value(target, where) != 0:
                    state['long'] = True
                    return [0x90 + cc] + self.imm16(target, where)
            return [0xD0 + cc, self.rel(target, pc + 2, where)]
        if mnem == 'call' and n == 1:
            if o[0].kind == 'rr':
                return [0x3F, pair_code(o[0].n)]
            return [0x49] + self.imm16(ops[0], where)
        raise AsmError(f'{where}: unsupported instruction "{mnem} {", ".join(ops)}"')

    # ------------------------------------------------------------ passes
    def run_pass(self, items, image):
        pc, offset, changed = 0, 0, False
        for item in items:
            kind, where = item[0], item[1]
            if kind == 'label':
                if self.symbols.get(item[2]) != pc:
                    changed = True
                self.symbols[item[2]] = pc
                continue
            if kind == 'equ':
                try:
                    v = self.value(item[3], where)
                except AsmError:
                    if self.final:
                        raise
                    v = 0
                if self.symbols.get(item[2]) != v:
                    changed = True
                self.symbols[item[2]] = v
                continue
            mnem, ops, state = item[2], item[3], item[4]
            data = []
            if mnem == '.org':
                pc = self.value(ops[0], where)
                offset = self.value(ops[1], where) if len(ops) > 1 else None
                if offset is None:
                    raise AsmError(f'{where}: .org needs a file offset (.org addr, offset)')
                continue
            if mnem == '.align':
                step = self.value(ops[0], where)
                data = [0xFF] * ((-pc) % step)
            elif mnem == '.db':
                for x in ops:
                    if x.startswith('"'):
                        data += list(x[1:-1].encode('ascii'))
                    else:
                        data.append(self.value(x, where) & 0xFF)
            elif mnem == '.dw':
                for x in ops:
                    data += self.imm16(x, where)
            elif mnem == '.ds':
                data = [0] * self.value(ops[0], where)
            elif mnem == '.ascii':
                data = list(ops[0].strip()[1:-1].encode('ascii'))
            else:
                was_long = state['long']
                data = self.encode(mnem, ops, pc, where, state)
                if state['long'] != was_long:
                    changed = True
            if image is not None:
                end = offset + len(data)
                if end > len(image):
                    image.extend([0xFF] * (end - len(image)))
                for i, b in enumerate(data):
                    if image[offset + i] != 0xFF and not getattr(self, '_overlap_ok', False):
                        pass
                    image[offset + i] = b
            pc += len(data)
            offset += len(data)
        return changed

    def assemble_file(self, path: Path, size: int = 0) -> bytes:
        items = self.parse(self.load(path))
        for _ in range(50):
            self.final = False
            if not self.run_pass(items, None):
                break
        else:
            raise AsmError('symbols did not converge')
        self.final = True
        image = bytearray([0xFF] * size)
        self.run_pass(items, image)
        return bytes(image)


def assemble(path, size=0):
    asm = Assembler()
    data = asm.assemble_file(Path(path), size)
    return data, asm.symbols


if __name__ == '__main__':
    import sys
    out, syms = assemble(sys.argv[1], int(sys.argv[3], 0) if len(sys.argv) > 3 else 0)
    Path(sys.argv[2]).write_bytes(out)
    print(f'{len(out)} bytes')
