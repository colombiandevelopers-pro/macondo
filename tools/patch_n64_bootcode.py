#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Patch a flat libdragon N64 ROM to use the open-source libdragon IPL3.

The generic bootcode installed by this tool is libdragon's compatibility IPL3
(boot/ipl3.c + boot/loader_compat.c), licensed GPL-2.0:

    https://github.com/DragonMinded/libdragon

It contains no Nintendo proprietary boot ROM code. It is a flat loader: it
initializes RDRAM, copies the payload from ROM offset 0x1000 to the address in
the ROM header (normally 0x80000400) and jumps to it. This is the bootcode used
by Macondo's native N64 export and by many homebrew ROMs on real hardware and
flashcarts (EverDrive, 64drive, etc.).

The tool is idempotent:
  * If the ROM already uses a libdragon IPL3 (compat/prod/dev), it is not
    rewritten. Only obviously broken header fields are fixed.
  * If the ROM uses the emulator-only Macondo IPL3, or an unknown/proprietary
    bootcode, it is replaced by the generic compatibility IPL3.
  * If the ROM does not look like a flat ROM (for example, a standard libdragon
    ELF/Rompak ROM), the tool refuses instead of risking an unbootable image.

Usage:
    python tools/patch_n64_bootcode.py ROM.z64
    python tools/patch_n64_bootcode.py ROM.z64 -o ROM-hardware.z64
    python tools/patch_n64_bootcode.py ROM.z64 --check
    python tools/patch_n64_bootcode.py ROM.z64 --in-place

This tool is for homebrew ROMs. Replacing a bootcode does not grant any right
to distribute a commercial ROM.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent

BOOT_START = 0x40
BOOT_END = 0x1000
BOOT_SIZE = BOOT_END - BOOT_START
ENTRY_POINT = 0x80000400
MAGIC = b"\x80\x37\x12\x40"
LIBDRAGON_BANNER = b"Libdragon IPL3"
# The Macondo emulator-only bootcode starts with "lui t0,0xA460".
EMULATOR_SIGNATURE = bytes.fromhex("3C08A460")
# First instructions of the flat-ROM bridge in Macondo's native export.
BRIDGE_SIGNATURE = bytes.fromhex("3C08A0008D090318")

# Exact hashes for the libdragon bootcodes shipped with this project.
KNOWN_BOOTCODES: Dict[str, Tuple[str, str, bool]] = {
    "f716a90b1d36ec4253d096790791256d3543455e54473a755ff8c3d1199b15d5":
        ("libdragon compat IPL3", "flat", True),
    "093581bf974de53755a97c65ad366a5bab48e9f02b80320ba5ba99b785c3d8b7":
        ("libdragon production IPL3", "elf", True),
    "a439577f56be98d164a21a533307b932c9ecdf6ed470b13e72658010bbd92252":
        ("libdragon development IPL3", "elf", True),
    "2c2e768fc86223b14499a25576fd80132cf62f04bec37d8b77f4c74e47011d9b":
        ("Macondo emulator-only IPL3", "emulator", False),
}


def classify_bootcode(boot: bytes) -> Tuple[str, str, bool]:
    """Return (name, kind, is_open_source) for a 0x40..0xFFF bootcode."""
    digest = hashlib.sha256(boot).hexdigest()
    if digest in KNOWN_BOOTCODES:
        return KNOWN_BOOTCODES[digest]
    if LIBDRAGON_BANNER in boot:
        return ("libdragon IPL3 (open source, unknown version)", "unknown", True)
    if boot.startswith(EMULATOR_SIGNATURE):
        return ("Macondo emulator-only IPL3", "emulator", False)
    return ("unknown/proprietary bootcode", "unknown", False)


def find_generic_ipl3(explicit: Optional[Path]) -> Tuple[Path, bytes]:
    """Locate and validate the open-source libdragon compatibility IPL3."""
    candidates: List[Path] = []
    if explicit:
        candidates.append(explicit)
    else:
        candidates.append(ROOT / ".toolchain/console-ports/n64/boot/bin/ipl3_compat.z64")
        candidates.append(Path.cwd() / ".toolchain/console-ports/n64/boot/bin/ipl3_compat.z64")
        config = ROOT / "maco.config"
        if config.is_file():
            match = re.search(r"^\s*n64_compat_ipl3\s*=\s*(\S.*?)\s*$",
                              config.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)
            if match:
                path = Path(match.group(1).strip().strip('"'))
                candidates.append(path if path.is_absolute() else ROOT / path)

    for path in candidates:
        if not path.is_file():
            continue
        data = path.read_bytes()
        if len(data) == BOOT_SIZE:
            boot = data
        elif len(data) >= BOOT_END and data[:4] == MAGIC:
            boot = data[BOOT_START:BOOT_END]
        else:
            continue
        if LIBDRAGON_BANNER not in boot:
            raise SystemExit(f"Refusing bootcode without the libdragon banner: {path}")
        return path, boot

    raise SystemExit(
        "Generic libdragon IPL3 not found. Pass --ipl3 PATH pointing to "
        "ipl3_compat.z64 (or a raw 4032-byte compat bootcode)."
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rom", type=Path, help="input .z64 ROM")
    parser.add_argument("-o", "--output", type=Path, help="output ROM")
    parser.add_argument("--in-place", action="store_true", help="overwrite the input ROM")
    parser.add_argument("--check", action="store_true", help="report what would change, do not write")
    parser.add_argument("--force", action="store_true",
                        help="rewrite the bootcode even if it is already open source")
    parser.add_argument("--ipl3", type=Path, help="path to the generic ipl3_compat.z64")
    args = parser.parse_args(argv)
    if args.in_place and args.output:
        parser.error("--in-place and --output are mutually exclusive")
    return args


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    rom_path: Path = args.rom
    if not rom_path.is_file():
        print(f"error: ROM not found: {rom_path}", file=sys.stderr)
        return 1

    rom = bytearray(rom_path.read_bytes())
    if len(rom) < BOOT_END + 0x100:
        print(f"error: ROM is too small: {len(rom)} bytes", file=sys.stderr)
        return 1
    if rom[:4] != MAGIC:
        print("error: expected a big-endian .z64 ROM (magic 80 37 12 40)", file=sys.stderr)
        return 1

    boot = bytes(rom[BOOT_START:BOOT_END])
    name, kind, open_source = classify_bootcode(boot)
    digest = hashlib.sha256(boot).hexdigest()
    entry = int.from_bytes(rom[8:12], "big")
    crc1 = int.from_bytes(rom[0x10:0x14], "big")
    payload_capacity = len(rom) - BOOT_END
    payload_size = crc1 if 0 < crc1 <= payload_capacity else payload_capacity
    payload = bytes(rom[BOOT_END:BOOT_END + min(payload_size, payload_capacity)])

    print(f"ROM:        {rom_path}")
    print(f"Bootcode:   {name} (sha256 {digest[:16]}...)")
    print(f"Entry:      0x{entry:08X}")
    print(f"CRC1/size:  0x{crc1:X} (payload capacity 0x{payload_capacity:X})")

    # A libdragon ELF/Rompak loader is already open source and must not be
    # replaced by the flat compatibility loader.
    if open_source and kind != "flat" and not args.force:
        print("Action:     none (ROM already uses an open-source libdragon IPL3)")
        return 0

    # If it already uses the flat compat loader, only fix the header fields that
    # the loader actually reads.
    if kind == "flat" and not args.force:
        changed = False
        if entry != ENTRY_POINT:
            print(f"Header:     entry 0x{entry:08X} -> 0x{ENTRY_POINT:08X}")
            rom[8:12] = ENTRY_POINT.to_bytes(4, "big")
            changed = True
        if crc1 == 0 or crc1 > payload_capacity:
            print(f"Header:     CRC1/size 0x{crc1:X} -> 0x{payload_capacity:X}")
            rom[0x10:0x14] = payload_capacity.to_bytes(4, "big")
            changed = True
        if not changed:
            print("Action:     none (already uses the generic libdragon compat IPL3)")
            return 0
        print("Action:     header fixed (bootcode unchanged)")
        if args.check:
            return 0
        output = rom_path if args.in_place else (args.output or rom_path.with_name(
            rom_path.stem + "-patched" + rom_path.suffix))
        output.write_bytes(rom)
        print(f"Output:     {output}")
        return 0

    # From here on, the bootcode is replaced. Only flat ROMs are supported.
    if entry != ENTRY_POINT:
        print(f"error: entry is 0x{entry:08X}, not the flat load address 0x{ENTRY_POINT:08X}",
              file=sys.stderr)
        print("error: this tool targets the Macondo flat layout (payload linked at 0x80000400).",
              file=sys.stderr)
        return 1
    if payload.startswith(b"\x7fELF"):
        print("error: payload starts with ELF; this is not a flat ROM.", file=sys.stderr)
        print("error: use libdragon's n64tool/production IPL3 for ELF/Rompak ROMs.",
              file=sys.stderr)
        return 1
    if not payload.startswith(BRIDGE_SIGNATURE):
        print("warning: payload does not start with the Macondo flat-ROM bridge; "
              "the generic IPL3 will still load it, but verify the result.",
              file=sys.stderr)

    ipl3_path, generic_boot = find_generic_ipl3(args.ipl3)
    print(f"Generic:    {ipl3_path}")
    print("Action:     replace bootcode with the libdragon compat IPL3 (GPL-2.0)")

    if args.check:
        return 0

    rom[BOOT_START:BOOT_END] = generic_boot
    rom[8:12] = ENTRY_POINT.to_bytes(4, "big")
    rom[0x10:0x14] = payload_size.to_bytes(4, "big")

    output = rom_path if args.in_place else (args.output or rom_path.with_name(
        rom_path.stem + "-patched" + rom_path.suffix))
    output.write_bytes(rom)

    # Verify the result before claiming success.
    check = output.read_bytes()
    if check[BOOT_START:BOOT_END] != generic_boot:
        print("error: verification failed (bootcode mismatch)", file=sys.stderr)
        return 1
    if int.from_bytes(check[8:12], "big") != ENTRY_POINT:
        print("error: verification failed (entry point)", file=sys.stderr)
        return 1
    if int.from_bytes(check[0x10:0x14], "big") != payload_size:
        print("error: verification failed (payload size)", file=sys.stderr)
        return 1

    print(f"Output:     {output}")
    print(f"Payload:    {payload_size} bytes copied from ROM 0x1000 to 0x{ENTRY_POINT:08X}")
    print("Note:       this bootcode is for hardware/flashcarts and accurate emulators.")
    print("            Project64 3.x may still need the emulator-only IPL3 + Interpreter.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
