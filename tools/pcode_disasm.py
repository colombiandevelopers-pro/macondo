#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Print a readable listing of a Macondo console P-code file (diagnostics only)."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from native_aot import parse_pcode, OP_NAMES  # noqa: E402


def main():
    program = parse_pcode(Path(sys.argv[1]).read_bytes())
    print('entry', program.entry, 'blueprints', [(i, b) for i, b in enumerate(program.blueprints) if b[2]])
    for asset in program.assets:
        print('asset', asset)
    for text in program.texts:
        print('text', text)
    for var in program.variables:
        print('var', var)
    print('hud', program.hud)
    for ip, word in enumerate(program.words):
        op, a, b, c = word >> 24, (word >> 16) & 255, (word >> 8) & 255, word & 255
        imm = struct.unpack('<h', struct.pack('<H', word & 0xffff))[0]
        print(f'{ip:4d} {OP_NAMES.get(op, op):18s} a={a:3d} b={b:3d} c={c:3d} imm={imm}')


if __name__ == '__main__':
    main()
