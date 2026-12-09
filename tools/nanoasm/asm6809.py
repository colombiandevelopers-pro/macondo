# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Small, licence-free Motorola 6809 assembler for the Vectrex port.

Only the subset needed by the Macondo Nano kernels is implemented, but the
subset is complete enough to write real 6809 code: all addressing modes,
expressions, labels, local labels and the usual data directives.

Deliberately no macros, no linking and no relocatable objects: the output is
a flat binary at a fixed origin, which is exactly what a cartridge is.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path


class AsmError(Exception):
    pass


# --------------------------------------------------------------------------
# Instruction table
# --------------------------------------------------------------------------
# mode names: imm8 imm16 dir idx ext rel8 rel16 inh
_M8 = ('imm8', 'dir', 'idx', 'ext')
_M16 = ('imm16', 'dir', 'idx', 'ext')
_MEM = ('dir', 'idx', 'ext')

TABLE = {
    # 8-bit memory / accumulator ops
    'LDA': {'imm8': 0x86, 'dir': 0x96, 'idx': 0xA6, 'ext': 0xB6},
    'LDB': {'imm8': 0xC6, 'dir': 0xD6, 'idx': 0xE6, 'ext': 0xF6},
    'STA': {'dir': 0x97, 'idx': 0xA7, 'ext': 0xB7},
    'STB': {'dir': 0xD7, 'idx': 0xE7, 'ext': 0xF7},
    'ADDA': {'imm8': 0x8B, 'dir': 0x9B, 'idx': 0xAB, 'ext': 0xBB},
    'ADDB': {'imm8': 0xCB, 'dir': 0xDB, 'idx': 0xEB, 'ext': 0xFB},
    'SUBA': {'imm8': 0x80, 'dir': 0x90, 'idx': 0xA0, 'ext': 0xB0},
    'SUBB': {'imm8': 0xC0, 'dir': 0xD0, 'idx': 0xE0, 'ext': 0xF0},
    'CMPA': {'imm8': 0x81, 'dir': 0x91, 'idx': 0xA1, 'ext': 0xB1},
    'CMPB': {'imm8': 0xC1, 'dir': 0xD1, 'idx': 0xE1, 'ext': 0xF1},
    'ANDA': {'imm8': 0x84, 'dir': 0x94, 'idx': 0xA4, 'ext': 0xB4},
    'ANDB': {'imm8': 0xC4, 'dir': 0xD4, 'idx': 0xE4, 'ext': 0xF4},
    'ORA': {'imm8': 0x8A, 'dir': 0x9A, 'idx': 0xAA, 'ext': 0xBA},
    'ORB': {'imm8': 0xCA, 'dir': 0xDA, 'idx': 0xEA, 'ext': 0xFA},
    'EORA': {'imm8': 0x88, 'dir': 0x98, 'idx': 0xA8, 'ext': 0xB8},
    'EORB': {'imm8': 0xC8, 'dir': 0xD8, 'idx': 0xE8, 'ext': 0xF8},
    'ADCA': {'imm8': 0x89, 'dir': 0x99, 'idx': 0xA9, 'ext': 0xB9},
    'ADCB': {'imm8': 0xC9, 'dir': 0xD9, 'idx': 0xE9, 'ext': 0xF9},
    'SBCA': {'imm8': 0x82, 'dir': 0x92, 'idx': 0xA2, 'ext': 0xB2},
    'SBCB': {'imm8': 0xC2, 'dir': 0xD2, 'idx': 0xE2, 'ext': 0xF2},
    'BITA': {'imm8': 0x85, 'dir': 0x95, 'idx': 0xA5, 'ext': 0xB5},
    'BITB': {'imm8': 0xC5, 'dir': 0xD5, 'idx': 0xE5, 'ext': 0xF5},
    # 16-bit ops
    'LDD': {'imm16': 0xCC, 'dir': 0xDC, 'idx': 0xEC, 'ext': 0xFC},
    'STD': {'dir': 0xDD, 'idx': 0xED, 'ext': 0xFD},
    'LDX': {'imm16': 0x8E, 'dir': 0x9E, 'idx': 0xAE, 'ext': 0xBE},
    'STX': {'dir': 0x9F, 'idx': 0xAF, 'ext': 0xBF},
    'LDY': {'imm16': (0x10, 0x8E), 'dir': (0x10, 0x9E), 'idx': (0x10, 0xAE), 'ext': (0x10, 0xBE)},
    'STY': {'dir': (0x10, 0x9F), 'idx': (0x10, 0xAF), 'ext': (0x10, 0xBF)},
    'LDU': {'imm16': 0xCE, 'dir': 0xDE, 'idx': 0xEE, 'ext': 0xFE},
    'STU': {'dir': 0xDF, 'idx': 0xEF, 'ext': 0xFF},
    'LDS': {'imm16': (0x10, 0xCE), 'dir': (0x10, 0xDE), 'idx': (0x10, 0xEE), 'ext': (0x10, 0xFE)},
    'STS': {'dir': (0x10, 0xDF), 'idx': (0x10, 0xEF), 'ext': (0x10, 0xFF)},
    'ADDD': {'imm16': 0xC3, 'dir': 0xD3, 'idx': 0xE3, 'ext': 0xF3},
    'SUBD': {'imm16': 0x83, 'dir': 0x93, 'idx': 0xA3, 'ext': 0xB3},
    'CMPX': {'imm16': 0x8C, 'dir': 0x9C, 'idx': 0xAC, 'ext': 0xBC},
    'CMPY': {'imm16': (0x10, 0x8C), 'dir': (0x10, 0x9C), 'idx': (0x10, 0xAC), 'ext': (0x10, 0xBC)},
    'CMPD': {'imm16': (0x10, 0x83), 'dir': (0x10, 0x93), 'idx': (0x10, 0xA3), 'ext': (0x10, 0xB3)},
    'CMPU': {'imm16': (0x11, 0x83), 'dir': (0x11, 0x93), 'idx': (0x11, 0xA3), 'ext': (0x11, 0xB3)},
    'CMPS': {'imm16': (0x11, 0x8C), 'dir': (0x11, 0x9C), 'idx': (0x11, 0xAC), 'ext': (0x11, 0xBC)},
    # memory-only
    'NEG': {'dir': 0x00, 'idx': 0x60, 'ext': 0x70},
    'COM': {'dir': 0x03, 'idx': 0x63, 'ext': 0x73},
    'LSR': {'dir': 0x04, 'idx': 0x64, 'ext': 0x74},
    'ROR': {'dir': 0x06, 'idx': 0x66, 'ext': 0x76},
    'ASR': {'dir': 0x07, 'idx': 0x67, 'ext': 0x77},
    'ASL': {'dir': 0x08, 'idx': 0x68, 'ext': 0x78},
    'LSL': {'dir': 0x08, 'idx': 0x68, 'ext': 0x78},
    'ROL': {'dir': 0x09, 'idx': 0x69, 'ext': 0x79},
    'DEC': {'dir': 0x0A, 'idx': 0x6A, 'ext': 0x7A},
    'INC': {'dir': 0x0C, 'idx': 0x6C, 'ext': 0x7C},
    'TST': {'dir': 0x0D, 'idx': 0x6D, 'ext': 0x7D},
    'JMP': {'dir': 0x0E, 'idx': 0x6E, 'ext': 0x7E},
    'CLR': {'dir': 0x0F, 'idx': 0x6F, 'ext': 0x7F},
    # control flow
    'JSR': {'dir': 0x9D, 'idx': 0xAD, 'ext': 0xBD},
    # LEAx only exists in indexed form; the opcode is the base, not a prefix.
    'LEAX': {'idx': 0x30}, 'LEAY': {'idx': 0x31},
    'LEAS': {'idx': 0x32}, 'LEAU': {'idx': 0x33},
    'BSR': {'rel8': 0x8D},
    'LBRA': {'rel16': 0x16},
    'LBSR': {'rel16': 0x17},
    'BRA': {'rel8': 0x20},
    'BRN': {'rel8': 0x21},
    'BHI': {'rel8': 0x22},
    'BLS': {'rel8': 0x23},
    'BCC': {'rel8': 0x24},
    'BHS': {'rel8': 0x24},
    'BCS': {'rel8': 0x25},
    'BLO': {'rel8': 0x25},
    'BNE': {'rel8': 0x26},
    'BEQ': {'rel8': 0x27},
    'BVC': {'rel8': 0x28},
    'BVS': {'rel8': 0x29},
    'BPL': {'rel8': 0x2A},
    'BMI': {'rel8': 0x2B},
    'BGE': {'rel8': 0x2C},
    'BLT': {'rel8': 0x2D},
    'BGT': {'rel8': 0x2E},
    'BLE': {'rel8': 0x2F},
    'LBRN': {'rel16': (0x10, 0x21)},
    'LBHI': {'rel16': (0x10, 0x22)},
    'LBLS': {'rel16': (0x10, 0x23)},
    'LBCC': {'rel16': (0x10, 0x24)},
    'LBHS': {'rel16': (0x10, 0x24)},
    'LBCS': {'rel16': (0x10, 0x25)},
    'LBLO': {'rel16': (0x10, 0x25)},
    'LBNE': {'rel16': (0x10, 0x26)},
    'LBEQ': {'rel16': (0x10, 0x27)},
    'LBVC': {'rel16': (0x10, 0x28)},
    'LBVS': {'rel16': (0x10, 0x29)},
    'LBPL': {'rel16': (0x10, 0x2A)},
    'LBMI': {'rel16': (0x10, 0x2B)},
    'LBGE': {'rel16': (0x10, 0x2C)},
    'LBLT': {'rel16': (0x10, 0x2D)},
    'LBGT': {'rel16': (0x10, 0x2E)},
    'LBLE': {'rel16': (0x10, 0x2F)},
}

# Inherent instructions: mnemonic -> opcode bytes
INHERENT = {
    'NOP': (0x12,), 'SYNC': (0x13,), 'DAA': (0x19,), 'SEX': (0x1D,),
    'RTS': (0x39,), 'RTI': (0x3B,), 'MUL': (0x3D,), 'SWI': (0x3F,),
    'SWI2': (0x10, 0x3F), 'SWI3': (0x11, 0x3F),
    'ABX': (0x3A,), 'CWAI': (0x3C,), 'ORCC': (0x1A,), 'ANDCC': (0x1C,),
    'PSHS': (0x34,), 'PULS': (0x35,), 'PSHU': (0x36,), 'PULU': (0x37,),
    'TFR': (0x1F,), 'EXG': (0x1E,),
    'NEGA': (0x40,), 'COMA': (0x43,), 'LSRA': (0x44,), 'RORA': (0x46,),
    'ASRA': (0x47,), 'ASLA': (0x48,), 'LSLA': (0x48,), 'ROLA': (0x49,),
    'DECA': (0x4A,), 'INCA': (0x4C,), 'TSTA': (0x4D,), 'CLRA': (0x4F,),
    'NEGB': (0x50,), 'COMB': (0x53,), 'LSRB': (0x54,), 'RORB': (0x56,),
    'ASRB': (0x57,), 'ASLB': (0x58,), 'LSLB': (0x58,), 'ROLB': (0x59,),
    'DECB': (0x5A,), 'INCB': (0x5C,), 'TSTB': (0x5D,), 'CLRB': (0x5F,),
}

# Post-byte register field (bits 6..5)
IDX_REG = {'X': 0x00, 'Y': 0x20, 'U': 0x40, 'S': 0x60}

REG_NAME = {'X': 0, 'Y': 1, 'U': 2, 'S': 3, 'D': 0, 'A': 1, 'B': 2, 'CC': 3,
            'DP': 4, 'PC': 5}
# TFR/EXG register codes
TFR_CODE = {'D': 0x0, 'X': 0x1, 'Y': 0x2, 'U': 0x3, 'S': 0x4, 'PC': 0x5,
            'A': 0x8, 'B': 0x9, 'CC': 0xA, 'DP': 0xB}


@dataclass
class Stmt:
    line: int
    label: str | None
    op: str | None
    args: list[str]
    text: str


@dataclass
class Result:
    data: bytes
    symbols: dict[str, int] = field(default_factory=dict)
    origin: int = 0
    size: int = 0


# --------------------------------------------------------------------------
# Expression evaluation
# --------------------------------------------------------------------------
_TOKEN = re.compile(r"""
    \s*(?:
      (?P<hex>\$[0-9A-Fa-f]+)
    | (?P<bin>%[01]+)
    | (?P<hex0>0[xX][0-9A-Fa-f]+)
    | (?P<chr>\'(?:\\.|[^\\'])\')
    | (?P<num>[0-9]+)
    | (?P<sym>[A-Za-z_.@][A-Za-z0-9_.@]*)
    | (?P<op><<|>>|[-+*/%&|^~()<>,])
    )
""", re.VERBOSE)


def _char_value(text: str) -> int:
    body = text[1:-1]
    if body.startswith('\\'):
        return {'n': 10, 'r': 13, 't': 9, '0': 0, '\\': 92, "'": 39}.get(body[1], ord(body[1]))
    return ord(body[0])


class Expr:
    def __init__(self, text: str, symbols: dict[str, int], pc: int, strict: bool):
        self.text = text
        self.symbols = symbols
        self.pc = pc
        self.strict = strict
        self.tokens = self._lex(text)
        self.pos = 0

    def _lex(self, text):
        out, pos = [], 0
        while pos < len(text):
            m = _TOKEN.match(text, pos)
            if not m:
                if text[pos:].strip() == '':
                    break
                raise AsmError(f'bad expression: {text!r}')
            pos = m.end()
            kind = m.lastgroup
            out.append((kind, m.group(kind)))
        return out

    def peek(self):
        return self.tokens[self.pos] if self.pos < len(self.tokens) else (None, None)

    def take(self):
        tok = self.peek()
        self.pos += 1
        return tok

    def evaluate(self) -> int:
        value = self._bit_or()
        if self.pos != len(self.tokens):
            raise AsmError(f'trailing tokens in expression: {self.text!r}')
        return value

    def _bit_or(self):
        value = self._bit_xor()
        while self.peek()[1] == '|':
            self.take()
            value |= self._bit_xor()
        return value

    def _bit_xor(self):
        value = self._bit_and()
        while self.peek()[1] == '^':
            self.take()
            value ^= self._bit_and()
        return value

    def _bit_and(self):
        value = self._shift()
        while self.peek()[1] == '&':
            self.take()
            value &= self._shift()
        return value

    def _shift(self):
        value = self._add()
        while self.peek()[1] in ('<<', '>>'):
            op = self.take()[1]
            amount = self._add()
            value = (value << amount) if op == '<<' else (value >> amount)
        return value

    def _add(self):
        value = self._mul()
        while self.peek()[1] in ('+', '-'):
            op = self.take()[1]
            rhs = self._mul()
            value = value + rhs if op == '+' else value - rhs
        return value

    def _mul(self):
        value = self._unary()
        while self.peek()[1] in ('*', '/', '%'):
            op = self.take()[1]
            rhs = self._unary()
            if op == '/':
                if rhs == 0:
                    raise AsmError('division by zero')
                value //= rhs
            elif op == '%':
                value %= rhs
            else:
                value *= rhs
        return value

    def _unary(self):
        kind, text = self.peek()
        if text == '-':
            self.take()
            return -self._unary()
        if text == '~':
            self.take()
            return ~self._unary()
        if text == '+':
            self.take()
            return self._unary()
        if text == '<':
            self.take()
            return self._unary() & 0xFF
        if text == '>':
            self.take()
            return (self._unary() >> 8) & 0xFF
        return self._atom()

    def _atom(self):
        kind, text = self.take()
        if kind is None:
            raise AsmError(f'truncated expression: {self.text!r}')
        if kind == 'hex':
            return int(text[1:], 16)
        if kind == 'hex0':
            return int(text, 16)
        if kind == 'bin':
            return int(text[1:], 2)
        if kind == 'num':
            return int(text)
        if kind == 'chr':
            return _char_value(text)
        if kind == 'sym':
            if text == '*':
                return self.pc
            if text in self.symbols:
                return self.symbols[text]
            if self.strict:
                raise AsmError(f'undefined symbol: {text}')
            raise _Undefined(text)
        if text == '(':
            value = self._bit_or()
            if self.take()[1] != ')':
                raise AsmError('missing )')
            return value
        raise AsmError(f'unexpected token {text!r}')


class _Undefined(Exception):
    def __init__(self, name):
        self.name = name


# --------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------
def parse(text: str) -> list[Stmt]:
    statements = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split(';', 1)[0]
        if line.strip() == '' or line.lstrip().startswith('*'):
            continue
        original = line.rstrip()
        label = None
        rest = line
        # A label starts in column 0 and is not a known mnemonic/directive.
        if original and not original[0].isspace():
            m = re.match(r'([A-Za-z_.@][A-Za-z0-9_.@]*)\s*:?\s*', line)
            if m:
                candidate = m.group(1)
                after = line[m.end():]
                if not _looks_like_op(candidate, after):
                    label = candidate
                    rest = after
        rest = rest.strip()
        if rest == '':
            statements.append(Stmt(number, label, None, [], original))
            continue
        parts = rest.split(None, 1)
        op = parts[0]
        args_text = parts[1] if len(parts) > 1 else ''
        if op.upper() in ('FCB', 'DB', 'FDB', 'DW', 'FCC', 'FILL'):
            args = _split_args(args_text) if args_text else []
        else:
            args = [args_text] if args_text else []
        statements.append(Stmt(number, label, op, args, original))
    return statements


def _looks_like_op(name: str, after: str) -> bool:
    """Disambiguate a label from an instruction that starts in column 0."""
    upper = name.upper()
    return upper in TABLE or upper in INHERENT or upper in DIRECTIVES


def _literal(text: str) -> int:
    return Expr(text, {}, 0, True).evaluate()


def _split_args(text: str) -> list[str]:
    out, depth, current, quote = [], 0, [], False
    for ch in text:
        if quote:
            current.append(ch)
            if ch == "'":
                quote = False
            continue
        if ch == "'":
            quote = True
            current.append(ch)
        elif ch == '(':
            depth += 1
            current.append(ch)
        elif ch == ')':
            depth -= 1
            current.append(ch)
        elif ch == ',' and depth == 0:
            out.append(''.join(current).strip())
            current = []
        else:
            current.append(ch)
    if current or out:
        out.append(''.join(current).strip())
    return out


DIRECTIVES = {'ORG', 'EQU', '=', 'SET', 'FCB', 'FDB', 'FCC', 'RMB', 'DS',
              'FILL', 'ALIGN', 'INCLUDE', 'END', 'DB', 'DW', 'ZMB'}


# --------------------------------------------------------------------------
# Assembly
# --------------------------------------------------------------------------
class Assembler:
    def __init__(self):
        self.symbols: dict[str, int] = {}
        self.origin = 0
        self.scope: str | None = None

    def assemble(self, text: str, origin: int = 0, include_dir: Path | None = None) -> Result:
        self.symbols = {}
        self.origin = origin
        self.include_dir = include_dir
        statements = parse(self._include_substitute(text, include_dir, 0))
        pc, sizes = self._pass1(statements, origin)
        data, end = self._pass2(statements, origin, sizes)
        return Result(bytes(data), dict(self.symbols), origin, end - origin)

    # -- includes -------------------------------------------------------
    def _expand_includes(self, text: str, base: Path | None) -> list[Stmt]:
        out: list[Stmt] = []
        for line in text.splitlines():
            stripped = line.split(';', 1)[0].strip()
            m = re.match(r'(?i)^(?:\.?include)\s+"([^"]+)"', stripped)
            if not m:
                out.append(line)
                continue  # keep numbering simple; parse() re-reads text
        # Simpler: handle includes by substitution before parse.
        return self._include_substitute(text, base, 0)

    def _include_substitute(self, text: str, base: Path | None, depth: int) -> str:
        if depth > 8:
            raise AsmError('include nesting too deep')
        lines = []
        for line in text.splitlines():
            m = re.match(r'(?i)^\s*(?:\.?include)\s+"([^"]+)"\s*;?.*$', line)
            if not m:
                lines.append(line)
                continue
            if base is None:
                raise AsmError('include without a base directory')
            path = (base / m.group(1)).resolve()
            if not path.is_file():
                raise AsmError(f'include not found: {path}')
            lines.append(self._include_substitute(path.read_text(encoding='utf-8'), path.parent, depth + 1))
        return '\n'.join(lines)

    # -- passes ---------------------------------------------------------
    def _local(self, label: str, scope: str | None) -> str:
        if label.startswith('@') or label.startswith('.'):
            return f'{scope or ""}{label}'
        return label

    def _pass1(self, statements, origin):
        pc = origin
        sizes = []
        self.scope = None
        for st in statements:
            label = self._local(st.label, self.scope) if st.label else None
            if st.label and not st.label.startswith(('@', '.')):
                self.scope = st.label
            if label:
                if label in self.symbols:
                    raise AsmError(f'line {st.line}: duplicate label {label}')
                self.symbols[label] = pc
            if st.op is None:
                sizes.append(0)
                continue
            op = st.op.upper()
            if op in ('EQU', '='):
                if not label:
                    raise AsmError(f'line {st.line}: EQU needs a label')
                try:
                    self.symbols[label] = self._eval(st.args[0], pc, strict=True)
                except _Undefined:
                    raise AsmError(f'line {st.line}: EQU needs a defined value')
                sizes.append(0)
                continue
            if op == 'ORG':
                pc = self._eval(st.args[0], pc, strict=True)
                sizes.append(0)
                continue
            size = self._size(st, pc)
            sizes.append(size)
            pc += size
        return pc, sizes

    def _size(self, st: Stmt, pc: int) -> int:
        op = st.op.upper()
        if op == 'ORG':
            raise AsmError(f'line {st.line}: ORG is only allowed before code')
        if op == 'END':
            return 0
        if op in ('FCB', 'DB'):
            return len(st.args)
        if op in ('FDB', 'DW'):
            return 2 * len(st.args)
        if op == 'FCC':
            return len(_string_bytes(st.args))
        if op in ('RMB', 'DS', 'ZMB'):
            try:
                return self._eval(st.args[0], pc, strict=True)
            except _Undefined:
                raise AsmError(f'line {st.line}: RMB needs a constant size')
        if op == 'FILL':
            count = self._eval(st.args[0], pc, strict=True)
            return count
        if op == 'ALIGN':
            n = self._eval(st.args[0], pc, strict=True)
            return (-pc) % n
        if op in INHERENT:
            if op in ('TFR', 'EXG'):
                return 2
            if op in ('PSHS', 'PULS', 'PSHU', 'PULU'):
                return 2
            if op in ('ORCC', 'ANDCC', 'CWAI'):
                return 2
            return len(INHERENT[op])
        if op not in TABLE:
            raise AsmError(f'line {st.line}: unknown instruction {st.op}')
        mode, payload = self._mode(op, st.args, pc)
        return self._mode_size(mode, op, payload)

    def _mode_size(self, mode, op, payload=None):
        if mode == 'inh':
            return len(INHERENT[op])
        entry = TABLE[op].get(mode)
        if entry is None:
            raise AsmError(f'{op} does not support {mode}')
        prefix = len(entry) if isinstance(entry, tuple) else 1
        if mode in ('imm8', 'dir', 'rel8'):
            return prefix + 1
        if mode in ('imm16', 'ext', 'rel16'):
            return prefix + 2
        if mode == 'idx':
            return prefix + 1 + self._idx_width(payload)
        raise AsmError(f'unsupported mode {mode}')

    def _idx_width(self, text: str) -> int:
        """Bytes of displacement: 0 for ,X / A,X style, 1 for an 8-bit
        offset and 2 for a 16-bit offset. Must be identical in both passes."""
        text = (text or '').strip()
        indirect = text.startswith('[') and text.endswith(']')
        if indirect:
            text = text[1:-1].strip()
        parts = _split_args(text)
        if len(parts) == 1:
            return 2  # [expr] extended indirect
        offset = parts[0].strip()
        reg = parts[1].strip().upper()
        if indirect:
            # [n,R] uses an 8-bit displacement when it fits, [ext] always 16.
            if _is_literal(offset):
                value = _literal(offset)
                return 1 if -128 <= value <= 127 else 2
            return 2
        offset_upper = offset.upper()
        if offset == '' or offset_upper in ('A', 'B', 'D') or reg in ('', 'PCR', 'PC'):
            if offset_upper in ('A', 'B', 'D'):
                return 0
        if offset == '':
            return 0
        if reg in ('PCR', 'PC'):
            return 2
        if not _is_literal(offset):
            return 2
        value = _literal(offset)
        if -16 <= value <= 15:
            return 0
        if -128 <= value <= 127:
            return 1
        return 2

    def _mode(self, op: str, args: list[str], pc: int):
        if op in INHERENT:
            if op in ('TFR', 'EXG', 'PSHS', 'PULS', 'PSHU', 'PULU'):
                return 'inh', args
            if op in ('ORCC', 'ANDCC', 'CWAI'):
                return 'imm8', args
            return 'inh', []
        if not args:
            raise AsmError(f'{op} needs an operand')
        arg = args[0]
        if arg.startswith('#'):
            table = TABLE[op]
            if 'imm8' in table:
                return 'imm8', arg[1:].strip()
            if 'imm16' in table:
                return 'imm16', arg[1:].strip()
            raise AsmError(f'{op} has no immediate form')
        if 'rel8' in TABLE[op] or 'rel16' in TABLE[op]:
            return ('rel8' if 'rel8' in TABLE[op] else 'rel16'), arg
        if len(args) > 1 or _is_indexed(arg):
            return 'idx', arg
        if arg.startswith('>'):
            return 'ext', arg[1:].strip()
        if arg.startswith('<'):
            return 'dir', arg[1:].strip()
        return 'ext', arg

    def _pass2(self, statements, origin, sizes):
        pc = origin
        out = bytearray()
        self.scope = None
        for st, size in zip(statements, sizes):
            label = self._local(st.label, self.scope) if st.label else None
            if st.label and not st.label.startswith(('@', '.')) and (st.op or '').upper() not in ('EQU', '='):
                expected = self.symbols.get(st.label)
                if expected is not None and expected != pc:
                    print(f'nanoasm: label {st.label}: pass1 {expected:04x}, pass2 {pc:04x}',
                          file=sys.stderr)
                self.scope = st.label
            if st.op is None:
                continue
            op = st.op.upper()
            if op in ('EQU', '=', 'END'):
                continue
            if op == 'ORG':
                target = self._eval(st.args[0], pc, strict=True)
                if target < pc:
                    raise AsmError('ORG cannot move backwards')
                out.extend(b'\x00' * (target - pc))
                pc = target
                continue
            if op in ('FCB', 'DB'):
                for arg in st.args:
                    out.append(self._eval(arg, pc, strict=True) & 0xFF)
                pc += len(st.args)
                continue
            if op in ('FDB', 'DW'):
                for arg in st.args:
                    value = self._eval(arg, pc, strict=True)
                    out.extend(((value >> 8) & 0xFF, value & 0xFF))
                pc += 2 * len(st.args)
                continue
            if op == 'FCC':
                blob = _string_bytes(st.args)
                out.extend(blob)
                pc += len(blob)
                continue
            if op in ('RMB', 'DS', 'ZMB'):
                count = self._eval(st.args[0], pc, strict=True)
                out.extend(b'\x00' * count)
                pc += count
                continue
            if op == 'FILL':
                count = self._eval(st.args[0], pc, strict=True)
                value = self._eval(st.args[1], pc, strict=True) & 0xFF if len(st.args) > 1 else 0
                out.extend(bytes([value]) * count)
                pc += count
                continue
            if op == 'ALIGN':
                n = self._eval(st.args[0], pc, strict=True)
                pad = (-pc) % n
                out.extend(b'\x00' * pad)
                pc += pad
                continue
            blob = self._encode(st, pc)
            if size != len(blob):
                print(f'nanoasm: line {st.line}: pass1 size {size}, pass2 {len(blob)}: {st.text.strip()!r}', file=sys.stderr)
            out.extend(blob)
            pc += len(blob)
        return out, pc

    def _encode(self, st: Stmt, pc: int) -> bytes:
        op = st.op.upper()
        if op in INHERENT:
            if op in ('TFR', 'EXG'):
                if len(st.args) != 1:
                    raise AsmError(f'line {st.line}: {op} needs two registers')
                pair = _split_args(st.args[0])
                if len(pair) != 2:
                    raise AsmError(f'line {st.line}: {op} needs two registers')
                src, dst = pair[0].strip().upper(), pair[1].strip().upper()
                if src not in TFR_CODE or dst not in TFR_CODE:
                    raise AsmError(f'line {st.line}: bad register in {op}')
                return bytes([INHERENT[op][0], (TFR_CODE[src] << 4) | TFR_CODE[dst]])
            if op in ('PSHS', 'PULS', 'PSHU', 'PULU'):
                return bytes([INHERENT[op][0], _stack_mask(st.args, st.line)])
            if op in ('ORCC', 'ANDCC', 'CWAI'):
                value = self._eval(st.args[0].lstrip('#'), pc, strict=True) & 0xFF
                return bytes([INHERENT[op][0], value])
            return bytes(INHERENT[op])

        mode, payload = self._mode(op, st.args, pc)
        entry = TABLE[op][mode]
        prefix = entry if isinstance(entry, tuple) else (entry,)
        if mode in ('imm8', 'imm16'):
            value = self._eval(payload, pc, strict=True)
            if mode == 'imm8':
                return bytes(prefix) + bytes([value & 0xFF])
            return bytes(prefix) + bytes([(value >> 8) & 0xFF, value & 0xFF])
        if mode == 'dir':
            value = self._eval(payload, pc, strict=True)
            return bytes(prefix) + bytes([value & 0xFF])
        if mode == 'ext':
            value = self._eval(payload, pc, strict=True)
            return bytes(prefix) + bytes([(value >> 8) & 0xFF, value & 0xFF])
        if mode == 'rel8':
            target = self._eval(payload, pc, strict=True)
            delta = target - (pc + 2)
            if not -128 <= delta <= 127:
                raise AsmError(f'line {st.line}: branch out of range ({delta}); use L{op}')
            return bytes(prefix) + bytes([delta & 0xFF])
        if mode == 'rel16':
            target = self._eval(payload, pc, strict=True)
            delta = target - (pc + len(prefix) + 2)
            return bytes(prefix) + bytes([(delta >> 8) & 0xFF, delta & 0xFF])
        if mode == 'idx':
            return bytes(prefix) + self._indexed(payload, st.line)
        raise AsmError(f'line {st.line}: unsupported mode')

    def _indexed(self, arg: str, line: int) -> bytes:
        indirect = False
        text = arg.strip()
        if text.startswith('[') and text.endswith(']'):
            indirect = True
            text = text[1:-1].strip()
        parts = _split_args(text)
        if len(parts) == 1:
            if not indirect:
                raise AsmError(f'line {line}: indexed operand needs ,X/,Y/,U/,S')
            value = self._eval(parts[0], 0, strict=True)
            return bytes([0x9F, (value >> 8) & 0xFF, value & 0xFF])
        if len(parts) != 2:
            raise AsmError(f'line {line}: bad indexed operand {arg!r}')
        offset_text, reg = parts[0].strip(), parts[1].strip().upper()
        auto = reg
        if auto.endswith('++'):
            reg = auto[:-2]
            if reg not in IDX_REG:
                raise AsmError(f'line {line}: bad index register {reg}')
            return bytes([0x81 | IDX_REG[reg]])
        if auto.endswith('+'):
            reg = auto[:-1]
            if reg not in IDX_REG:
                raise AsmError(f'line {line}: bad index register {reg}')
            return bytes([0x80 | IDX_REG[reg]])
        if auto.startswith('--'):
            reg = auto[2:]
            if reg not in IDX_REG:
                raise AsmError(f'line {line}: bad index register {reg}')
            return bytes([0x83 | IDX_REG[reg]])
        if auto.startswith('-'):
            reg = auto[1:]
            if reg not in IDX_REG:
                raise AsmError(f'line {line}: bad index register {reg}')
            return bytes([0x82 | IDX_REG[reg]])
        if reg not in IDX_REG:
            raise AsmError(f'line {line}: bad index register {reg}')
        base = IDX_REG[reg]
        if offset_text.upper() in ('A', 'B', 'D'):
            return bytes([{'A': 0x86, 'B': 0x85, 'D': 0x8B}[offset_text.upper()] | base])
        if offset_text == '':
            return bytes([0x84 | base])
        width = self._idx_width(text)
        value = self._eval(offset_text, 0, strict=True)
        if indirect:
            if width <= 1:
                return bytes([0x94 | base, value & 0xFF])
            return bytes([0x95 | base, (value >> 8) & 0xFF, value & 0xFF])
        if width == 0:
            if value == 0:
                return bytes([0x84 | base])
            return bytes([(value & 0x1F) | base])
        if width == 1:
            return bytes([0x88 | base, value & 0xFF])
        return bytes([0x89 | base, (value >> 8) & 0xFF, value & 0xFF])

    def _eval(self, text: str, pc: int, strict: bool) -> int:
        return Expr(self._scoped(text), self.symbols, pc, strict).evaluate()

    def _scoped(self, text: str) -> str:
        if not self.scope:
            return text
        return re.sub(r'(?<![\w.@])([@.][A-Za-z_][A-Za-z0-9_]*)',
                      lambda m: self.scope + m.group(1), text)


def _is_indexed(arg: str) -> bool:
    text = arg.strip()
    if text.startswith('[') and text.endswith(']'):
        return True
    if ',' not in text:
        return False
    return True


def _is_literal(text: str) -> bool:
    return bool(re.fullmatch(r'\s*[-+~<>]?\s*(?:\$[0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|%[01]+|[0-9]+)\s*', text))


def _string_bytes(args: list[str]) -> bytes:
    if not args:
        return b''
    text = ','.join(args)
    out = bytearray()
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == '"':
            i += 1
            while i < len(text) and text[i] != '"':
                if text[i] == '\\' and i + 1 < len(text):
                    i += 1
                    out.append({'n': 10, 'r': 13, 't': 9, '0': 0, '\\': 92, '"': 34}.get(text[i], ord(text[i])))
                else:
                    out.append(ord(text[i]))
                i += 1
            i += 1
        elif ch in ' \t\r\n':
            i += 1
        elif ch == ',':
            i += 1
        else:
            raise AsmError(f'bad FCC text near {text[i:]!r}')
    return bytes(out)


def _stack_mask(args: list[str], line: int) -> int:
    if not args:
        return 0
    text = ','.join(args).strip()
    if text == '':
        return 0
    if text.startswith('#'):
        return int(text[1:], 0) & 0xFF
    # PSHS order: CC A B DP X Y U PC.  D is the pseudo-register A+B.
    names = {'CC': 0x01, 'A': 0x02, 'B': 0x04, 'D': 0x06, 'DP': 0x08,
             'X': 0x10, 'Y': 0x20, 'U': 0x40, 'S': 0x40, 'PC': 0x80}
    bits = 0
    for token in text.split(','):
        name = token.strip().upper()
        if not name:
            continue
        if name not in names:
            raise AsmError(f'line {line}: bad register {name} in stack list')
        bits |= names[name]
    return bits


def assemble_file(path: Path, origin: int = 0) -> Result:
    asm = Assembler()
    return asm.assemble(path.read_text(encoding='utf-8'), origin, path.parent)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--origin', type=lambda v: int(v, 0), default=0)
    parser.add_argument('--fill', type=lambda v: int(v, 0), default=None,
                        help='pad the output to this many bytes')
    args = parser.parse_args(argv)
    try:
        result = assemble_file(args.source, args.origin)
    except AsmError as error:
        print(f'asm6809: {error}', file=sys.stderr)
        return 1
    data = result.data
    if args.fill and len(data) < args.fill:
        data = data + b'\x00' * (args.fill - len(data))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f'{args.source.name}: {len(data)} bytes, origin ${result.origin:04X}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
