# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import sys
from pathlib import Path

if len(sys.argv) < 3:
    raise SystemExit("Usage: embed_pcode.py input.pcode output.h [name]")

src = Path(sys.argv[1]).read_bytes()
out = Path(sys.argv[2])
out.parent.mkdir(parents=True, exist_ok=True)
name = sys.argv[3] if len(sys.argv) > 3 else "MACONDO_PCODE"
lines = ["#pragma once", "#ifdef SGDK_GCC", "#include <types.h>", "#else", "#include <stdint.h>", "#endif", "",
         f"static const uint8_t {name}[{len(src)}] = {{"]
for i in range(0, len(src), 12):
    lines.append("    " + " ".join(f"0x{b:02X}," for b in src[i:i+12]))
lines += ["};", "", f"#define MACONDO_PCODE_SIZE {len(src)}"]
out.write_text("\n".join(lines), encoding="utf-8")
