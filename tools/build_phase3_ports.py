#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 3 (Wave 3) PoC builders and packagers.

Covers:
  - pokemini (S1C88 .min cartridge ROM)
  - coco     (6809 .ccc cartridge ROM via naken_asm)
  - x68000   (68000 1232 KiB .xdf floppy image via naken_asm)
  - amiga    (68000 880 KiB .adf bootblock image via naken_asm)
  - ps3      (Cell PPU64 ELF64 + SCE .self FSELF wrapper)

No copyrighted BIOS, Kickstart, or proprietary SDKs are distributed.
"""
from __future__ import annotations

import os
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE3_PORTS = ('pokemini', 'coco', 'x68000', 'amiga', 'ps3')


def _mingw_env() -> dict[str, str]:
    env = os.environ.copy()
    mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw_bin.is_dir():
        env['PATH'] = str(mingw_bin) + os.pathsep + env.get('PATH', '')
    return env


def _naken_assemble(asm_file: Path, config=None) -> bytes:
    naken = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if os.name == 'nt' else 'naken_asm')
    if config is not None:
        cfg_naken = config.path_value('naken_asm', '')
        if cfg_naken and cfg_naken.is_file():
            naken = cfg_naken
    with tempfile.TemporaryDirectory(prefix='maco-p3-asm-') as tmp:
        out = Path(tmp) / 'out.bin'
        subprocess.run(
            [str(naken), '-b', '-o', str(out), str(asm_file)],
            cwd=ROOT, env=_mingw_env(), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        return out.read_bytes()


def build_pokemini_min(output_min: Path, config=None) -> Path:
    """Build a valid 64 KiB Pokemon Mini (.min) S1C88 PoC cartridge ROM."""
    output_min = Path(output_min).resolve()
    output_min.parent.mkdir(parents=True, exist_ok=True)

    rom = bytearray(b'\xFF' * 65536)
    # Standard Pokemon Mini header starts at 0x2100
    rom[0x2100:0x2102] = b'MN'
    # Reset vector at 0x2102: JRL +0x00CE (jumps to 0x2102 + 3 + 0x00CE? No, JRL is 0xF3 disp_lo disp_hi)
    # 0x2102 + 3 + 0x00CB = 0x21D0
    rom[0x2102:0x2105] = bytes([0xF3, 0xCB, 0x00])
    # Fill IRQ vectors (0x2108..0x21A3) with RETI (0xF9) / NOP (0xFF)
    for off in range(0x2108, 0x21A4, 6):
        rom[off] = 0xF9  # RETI
    rom[0x21A4:0x21AC] = b'NINTENDO'
    rom[0x21AC:0x21B8] = b'MACONDO POC '.ljust(12, b' ')[:12]
    rom[0x21B8:0x21BC] = b'2P\x00\x00'

    # S1C88 code at 0x21D0:
    # Write PRC framebuffer (0x1000..0x12FF) and enable PRC display, then JRL -3 (infinite loop)
    # LD HL, #0x1000 (0xC5 0x00 0x10)
    # LD A, #0x55    (0xB0 0x55)
    # LD [HL], A     (0x98)
    # JRL -3         (0xF3 0xFD 0xFF)
    code = bytes([
        0xC5, 0x00, 0x10,
        0xB0, 0x55,
        0x98,
        0xF3, 0xFD, 0xFF,
    ])
    rom[0x21D0:0x21D0 + len(code)] = code

    output_min.write_bytes(bytes(rom))
    return output_min


def build_coco_ccc(output_ccc: Path, config=None) -> Path:
    """Assemble src/ports/coco/poc_coco.asm (6809) into an 8 KiB .ccc ROM."""
    output_ccc = Path(output_ccc).resolve()
    output_ccc.parent.mkdir(parents=True, exist_ok=True)
    raw = _naken_assemble(ROOT / 'src/ports/coco/poc_coco.asm', config=config)
    if len(raw) > 8192:
        raise RuntimeError(f'CoCo PoC exceeds 8192 bytes ({len(raw)})')
    output_ccc.write_bytes(raw + b'\xFF' * (8192 - len(raw)))
    return output_ccc


def build_x68000_xdf(output_xdf: Path, config=None) -> Path:
    """Assemble src/ports/x68000/poc_x68000.asm into a 1232 KiB .xdf floppy image."""
    output_xdf = Path(output_xdf).resolve()
    output_xdf.parent.mkdir(parents=True, exist_ok=True)
    boot = _naken_assemble(ROOT / 'src/ports/x68000/poc_x68000.asm', config=config)
    XDF_SIZE = 77 * 2 * 8 * 1024  # 1,261,568 bytes (standard 2HD X68000 floppy)
    disk = bytearray(XDF_SIZE)
    disk[:min(len(boot), 1024)] = boot[:1024]
    output_xdf.write_bytes(bytes(disk))
    return output_xdf


def _amiga_bootblock_checksum(bb: bytearray) -> int:
    """Compute standard AmigaDOS 1024-byte bootblock checksum (ones' complement sum)."""
    bb[4:8] = b'\x00\x00\x00\x00'
    total = 0
    for i in range(0, 1024, 4):
        val = struct.unpack_from('>I', bb, i)[0]
        total += val
        if total > 0xFFFFFFFF:
            total = (total & 0xFFFFFFFF) + 1
    return (~total) & 0xFFFFFFFF


def build_amiga_adf(output_adf: Path, config=None) -> Path:
    """Assemble src/ports/amiga/poc_amiga.asm into a checksummed 880 KiB .adf."""
    output_adf = Path(output_adf).resolve()
    output_adf.parent.mkdir(parents=True, exist_ok=True)
    boot = _naken_assemble(ROOT / 'src/ports/amiga/poc_amiga.asm', config=config)
    if len(boot) > 1024:
        raise RuntimeError(f'Amiga bootblock exceeds 1024 bytes ({len(boot)})')
    bb = bytearray(1024)
    bb[:len(boot)] = boot
    csum = _amiga_bootblock_checksum(bb)
    struct.pack_into('>I', bb, 4, csum)

    ADF_SIZE = 80 * 2 * 11 * 512  # 901,120 bytes (standard DD ADF)
    disk = bytearray(ADF_SIZE)
    disk[:1024] = bb
    output_adf.write_bytes(bytes(disk))
    return output_adf


def build_ps3_self(output_self: Path, config=None) -> Path:
    """Build a minimal PS3 SCE FSELF (.self) wrapping a big-endian ELF64 PPC64 stub."""
    output_self = Path(output_self).resolve()
    output_self.parent.mkdir(parents=True, exist_ok=True)

    # Minimal ELF64 big-endian PowerPC64 header (64 bytes) + 1 program header (56 bytes) + code
    code = struct.pack('>II', 0x38600000, 0x4E800020)  # li r3, 0; blr
    elf = bytearray(64 + 56 + len(code))
    elf[0:4] = b'\x7FELF'
    elf[4] = 2       # ELFCLASS64
    elf[5] = 2       # ELFDATA2MSB (big-endian)
    elf[6] = 1       # EV_CURRENT
    struct.pack_into('>HHIQQQIHHHHHH', elf, 16,
                     2,          # ET_EXEC
                     21,         # EM_PPC64
                     1,          # EV_CURRENT
                     0x10000,    # e_entry
                     64,         # e_phoff
                     0,          # e_shoff
                     0,          # e_flags
                     64,         # e_ehsize
                     56,         # e_phentsize
                     1,          # e_phnum
                     64, 0, 0)
    # Program header: PT_LOAD
    struct.pack_into('>IIQQQQQQ', elf, 64,
                     1, 5, 0, 0x10000, 0x10000, len(elf), len(elf), 0x10000)
    elf[120:120 + len(code)] = code

    # Minimal SCE\0 FSELF header (32 bytes) followed by ELF64
    sce = struct.pack('>IIQQQ',
                      0x53434500,  # "SCE\0"
                      2,           # version 2
                      0x00008001,  # FSELF flags
                      32,          # header_len / elf_offset
                      len(elf))    # file_size
    output_self.write_bytes(sce + bytes(elf))
    return output_self


def build_phase3_port(port: str, output_path: Path, config=None) -> Path:
    """Build a Phase 3 PoC ROM/disk/executable for ``port``."""
    output_path = Path(output_path).resolve()
    if port == 'pokemini':
        return build_pokemini_min(output_path, config=config)
    if port == 'coco':
        return build_coco_ccc(output_path, config=config)
    if port == 'x68000':
        return build_x68000_xdf(output_path, config=config)
    if port == 'amiga':
        return build_amiga_adf(output_path, config=config)
    if port == 'ps3':
        return build_ps3_self(output_path, config=config)
    raise ValueError(f'Unknown Phase 3 port: {port}')
