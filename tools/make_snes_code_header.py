#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate a C array for SNES code bytes from a serialized P-code file."""

import argparse
import struct
from pathlib import Path


DISK_HEADER_SIZE = (
    14
    + 16 * 5
    + 96 * 130
    + 64 * 130
    + 2
    + 64 * 164
    + 2
    + 32 * 6
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pcode", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    data = args.pcode.read_bytes()
    if len(data) < DISK_HEADER_SIZE:
        raise SystemExit("P-code file is shorter than its serialized header")

    code_length = struct.unpack_from("<H", data, 4)[0]
    code_size = code_length * 4
    if DISK_HEADER_SIZE + code_size > len(data):
        raise SystemExit("P-code instruction stream is truncated")

    code = data[DISK_HEADER_SIZE : DISK_HEADER_SIZE + code_size]
    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "static const uint8_t macondo_snes_code[] = {",
    ]
    for offset in range(0, len(code), 16):
        chunk = code[offset : offset + 16]
        lines.append("    " + ", ".join(f"0x{value:02X}" for value in chunk) + ",")
    lines.extend(
        [
            "};",
            f"#define MACONDO_SNES_CODE_SIZE {len(code)}u",
            "",
        ]
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="ascii")


if __name__ == "__main__":
    main()
