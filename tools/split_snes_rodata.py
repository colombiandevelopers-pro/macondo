"""Split WLA-DX .rodata SUPERFREE labels into individual SUPERFREE sections.

constify packs every constant table from a C file into one .rodata section,
which overflows a single 32 KiB LoROM bank when a game has >7 SNES level maps.
Splitting each label into its own SUPERFREE section lets wlalink pack them
automatically across all available ROM banks.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

LABEL_RE = re.compile(r'^(macondo_snes_(?:level_map_\d+|background_\d+_[a-z0-9_]+)):$')


def main() -> None:
    asm_path = Path(sys.argv[1])
    lines = asm_path.read_text(encoding='utf-8').splitlines()
    out: list[str] = []
    in_rodata = False
    for line in lines:
        if line.strip() == '.SECTION ".rodata" SUPERFREE':
            in_rodata = True
            out.append(line)
            continue
        if in_rodata and line.strip() == '.ENDS':
            in_rodata = False
            out.append(line)
            continue
        if in_rodata:
            m = LABEL_RE.match(line.strip())
            if m:
                name = m.group(1)
                out.append('.ENDS')
                out.append(f'.SECTION ".rodata.{name}" SUPERFREE')
        out.append(line)
    asm_path.write_text('\n'.join(out) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
