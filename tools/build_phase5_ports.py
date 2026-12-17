#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 5 (Wave 5) R&D PoC builders and ROM/CD packagers.

Covers:
  - pcfx      (NEC V810 + bootable PC-FX CUE/BIN CD image)
  - 3do       (ARM60 ARMv3 big-endian AIF + OperaFS ISO image)
  - ti99      (TMS9900 8 KiB cartridge ROM via naken_asm)
  - astrocade (Z80 8 KiB cartridge ROM via naken_asm)
  - loopy     (Hitachi SH-1 big-endian 64 KiB cartridge ROM via naken_asm)
  - channelf  (Fairchild F8 2 KiB cartridge ROM via naken_asm)
  - odyssey2  (Intel 8048 2 KiB cartridge ROM via naken_asm)

No copyrighted BIOS or proprietary SDKs are used or distributed.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE5_PORTS = ('pcfx', '3do', 'ti99', 'astrocade', 'loopy', 'channelf', 'odyssey2')

NAKEN_SPECS = {
    'ti99': {'asm': ROOT / 'src/ports/ti99/poc_ti99.asm', 'pad_size': 8192, 'fill': 0xFF},
    'astrocade': {'asm': ROOT / 'src/ports/astrocade/poc_astrocade.asm', 'pad_size': 8192, 'fill': 0xFF},
    'loopy': {'asm': ROOT / 'src/ports/loopy/poc_loopy.asm', 'pad_size': 65536, 'fill': 0xFF},
    'channelf': {'asm': ROOT / 'src/ports/channelf/poc_channelf.asm', 'pad_size': 2048, 'fill': 0xFF},
    'odyssey2': {'asm': ROOT / 'src/ports/odyssey2/poc_odyssey2.asm', 'pad_size': 2048, 'fill': 0xFF},
}


def _mingw_env() -> dict[str, str]:
    env = os.environ.copy()
    mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw_bin.is_dir():
        env['PATH'] = str(mingw_bin) + os.pathsep + env.get('PATH', '')
    return env


def naken_asm_path(config=None) -> Path:
    if config is not None:
        val = config.path_value('naken_asm', '')
        if val and val.is_file():
            return val
    candidate = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if os.name == 'nt' else 'naken_asm')
    if candidate.is_file():
        return candidate
    which = shutil.which('naken_asm')
    if which:
        return Path(which)
    raise RuntimeError(f'Missing naken_asm assembler (expected at {candidate}).')


def _assemble_naken(asm_file: Path, out_bin: Path, pad_size: int, fill: int, config=None) -> bytes:
    naken = naken_asm_path(config)
    subprocess.run(
        [str(naken), '-b', '-o', str(out_bin), str(asm_file)],
        cwd=ROOT, env=_mingw_env(), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    raw = out_bin.read_bytes()
    if len(raw) > pad_size:
        raise RuntimeError(f'{asm_file.name} output ({len(raw)} bytes) exceeds {pad_size} bytes')
    return raw + bytes([fill]) * (pad_size - len(raw))


def _minimal_v810_poc() -> bytes:
    """Emit a minimal little-endian NEC V810 PoC loop (valid V810 machine code).

    Instructions:
      - mov 0, r10        (0x0000 -> format I: 0x00 | imm5 | r10)
      - jr 0              (infinite self-loop: 26-bit PC-rel disp=0 -> 0xD0000000?
                           In V810: format IV opcode 101010 (0x2A) << 26 = 0xA8000000 ->
                           32-bit little-endian hw0=0xA800, hw1=0x0000)
      - nop (mov r0, r0)  (0x0000)
    """
    # V810 16-bit MOV r0, r0 = 0x0000; 32-bit JR 0 = 0xA800 0x0000 (hw0, hw1 LE)
    words = [0x0000, 0xA800, 0x0000, 0x0000]
    return b''.join(struct.pack('<H', w) for w in words)


def build_pcfx_cue(output_cue: Path, config=None) -> Path:
    """Build a bootable PC-FX Mode 1 CUE/BIN disc image."""
    output_cue = Path(output_cue).resolve()
    output_cue.parent.mkdir(parents=True, exist_ok=True)
    bin_path = output_cue.with_suffix('.bin')

    payload = None
    if config is not None:
        v810_dir = config.path_value('v810_gcc', '')
        if v810_dir and v810_dir.is_dir():
            gcc = v810_dir / 'bin' / ('v810-gcc.exe' if os.name == 'nt' else 'v810-gcc')
            objcopy = v810_dir / 'bin' / ('v810-objcopy.exe' if os.name == 'nt' else 'v810-objcopy')
            if gcc.is_file() and objcopy.is_file():
                with tempfile.TemporaryDirectory(prefix='maco-pcfx-') as tmp:
                    elf = Path(tmp) / 'pcfx.elf'
                    raw = Path(tmp) / 'pcfx.bin'
                    subprocess.run([str(gcc), '-O2', '-nostdlib', str(ROOT / 'src/ports/pcfx/plat_pcfx.c'), '-o', str(elf)], check=True)
                    subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(raw)], check=True)
                    payload = raw.read_bytes()
    if payload is None:
        payload = _minimal_v810_poc()

    SECTOR = 2048
    payload_sectors = max(1, (len(payload) + SECTOR - 1) // SECTOR)
    padded_payload = payload + b'\x00' * (payload_sectors * SECTOR - len(payload))

    # Sector 0: PC-FX boot header ("PC-FX:Hu_CD-ROM " at 0x0000)
    sec0 = bytearray(SECTOR)
    sec0[0x00:0x10] = b'PC-FX:Hu_CD-ROM '
    # Boot info block at 0x20: load_sector (u32 LE), sector_count (u32 LE), load_addr, entry_addr
    struct.pack_into('<IIII', sec0, 0x20, 1, payload_sectors, 0x00008000, 0x00008000)
    title = b'MACONDO PC-FX POC'.ljust(32, b' ')[:32]
    maker = b'MACONDO'.ljust(16, b' ')[:16]
    sec0[0x40:0x60] = title
    sec0[0x60:0x70] = maker

    # Pad up to sector 16 for ISO9660 Primary Volume Descriptor
    pre_iso_sectors = 16 - (1 + payload_sectors)
    if pre_iso_sectors < 0:
        pre_iso_sectors = 0

    pvd = bytearray(SECTOR)
    pvd[0] = 0x01
    pvd[1:6] = b'CD001'
    pvd[6] = 0x01
    pvd[8:40] = b'PC-FX'.ljust(32, b' ')
    pvd[40:72] = b'MACONDO_PCFX'.ljust(32, b' ')

    term = bytearray(SECTOR)
    term[0] = 0xFF
    term[1:6] = b'CD001'
    term[6] = 0x01

    disc = bytearray()
    disc.extend(sec0)
    disc.extend(padded_payload)
    disc.extend(b'\x00' * (pre_iso_sectors * SECTOR))
    disc.extend(pvd)
    disc.extend(term)
    # Pad to at least 32 sectors
    if len(disc) < 32 * SECTOR:
        disc.extend(b'\x00' * (32 * SECTOR - len(disc)))

    bin_path.write_bytes(bytes(disc))
    cue_text = (
        f'FILE "{bin_path.name}" BINARY\n'
        f'  TRACK 01 MODE1/2048\n'
        f'    INDEX 01 00:00:00\n'
    )
    output_cue.write_text(cue_text, encoding='utf-8')
    return output_cue


def _build_3do_aif(payload: bytes) -> bytes:
    """Wrap raw big-endian ARMv3 code in a 128-byte ARM Image Format (AIF) header."""
    header = bytearray(128)
    # Standard AIF header (big-endian ARM instructions)
    # 0x00: NOP (0xE1A00000) - decompress
    # 0x04: NOP (0xE1A00000) - self-reloc
    # 0x08: NOP (0xE1A00000) - zero-init
    # 0x0C: BL +0x70 (offset 0x0C -> 0x80 = 0xEB00001B) - image entry
    # 0x10: SWI 0x11 (0xEF000011) - OS exit
    struct.pack_into('>IIIII', header, 0x00,
                     0xE1A00000, 0xE1A00000, 0xE1A00000, 0xEB00001B, 0xEF000011)
    # 0x14: RO size, 0x18: RW size, 0x1C: debug size, 0x20: ZI size
    struct.pack_into('>IIII', header, 0x14, len(payload), 0, 0, 0)
    # 0x24: debug type, 0x28: image base (0), 0x2C: workspace, 0x30: address mode (32)
    struct.pack_into('>IIII', header, 0x24, 0, 0, 0, 32)
    return bytes(header) + payload


def build_3do_iso(output_iso: Path, config=None) -> Path:
    """Compile big-endian ARMv3 3DO PoC and pack into an OperaFS .iso image."""
    output_iso = Path(output_iso).resolve()
    output_iso.parent.mkdir(parents=True, exist_ok=True)

    devkitarm = None
    if config is not None:
        devkitarm = config.path_value('devkitarm', '')
    if devkitarm is None or not devkitarm.is_dir():
        candidate = ROOT / '.toolchain' / 'devkitPro' / 'devkitARM'
        if candidate.is_dir():
            devkitarm = candidate

    payload = None
    if devkitarm and devkitarm.is_dir():
        ext = '.exe' if os.name == 'nt' else ''
        gcc = devkitarm / 'bin' / f'arm-none-eabi-gcc{ext}'
        objcopy = devkitarm / 'bin' / f'arm-none-eabi-objcopy{ext}'
        if gcc.is_file() and objcopy.is_file():
            with tempfile.TemporaryDirectory(prefix='maco-3do-') as tmp:
                elf = Path(tmp) / '3do.elf'
                raw = Path(tmp) / '3do.bin'
                subprocess.run([
                    str(gcc), '-mbig-endian', '-march=armv4', '-marm',
                    '-mno-thumb-interwork', '-fno-builtin', '-ffreestanding',
                    '-Os', '-Wa,-march=armv3', '-nostdlib',
                    '-T', str(ROOT / 'src/ports/3do/link_3do.ld'),
                    str(ROOT / 'src/ports/3do/crt0_3do.s'),
                    str(ROOT / 'src/ports/3do/plat_3do.c'),
                    '-o', str(elf),
                ], check=True)
                subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(raw)], check=True)
                payload = raw.read_bytes()

    if payload is None:
        # Minimal big-endian ARMv3 fallback: mov r0, #0; mov pc, lr
        payload = struct.pack('>II', 0xE3A00000, 0xE1A0F00E)

    aif = _build_3do_aif(payload)
    SECTOR = 2048
    aif_sectors = max(1, (len(aif) + SECTOR - 1) // SECTOR)
    total_sectors = max(16, 2 + aif_sectors)

    # Sector 0: OperaFS Volume Header
    vol = bytearray(SECTOR)
    vol[0:8] = bytes([0x01, 0x5A, 0x5A, 0x5A, 0x5A, 0x5A, 0x01, 0x00])
    vol[0x28:0x48] = b'MACONDO3DO'.ljust(32, b'\x00')
    struct.pack_into('>II', vol, 0x4C, SECTOR, total_sectors)
    # Root directory block = 1, root dir blocks = 1
    struct.pack_into('>II', vol, 0x64, 1, 1)

    # Sector 1: OperaFS Root Directory containing LaunchMe at sector 2
    root_dir = bytearray(SECTOR)
    # Directory header: next_block=-1, prev_block=-1, flags=0, first_free=0x5C, first_entry=0x14
    struct.pack_into('>iiIII', root_dir, 0x00, -1, -1, 0, 0x5C, 0x14)
    # Entry for LaunchMe at 0x14 (72 bytes)
    entry_off = 0x14
    struct.pack_into('>IIII', root_dir, entry_off,
                     0x00000002,       # flags (file)
                     0x00000001,       # id
                     0x2A657865,       # type "*exe"
                     SECTOR)           # block size
    struct.pack_into('>III', root_dir, entry_off + 0x10,
                     len(aif),         # byteCount
                     0,                # avatarCount - 1
                     2)                # block number of LaunchMe
    root_dir[entry_off + 0x1C:entry_off + 0x3C] = b'LaunchMe'.ljust(32, b'\x00')

    disc = bytearray()
    disc.extend(vol)
    disc.extend(root_dir)
    disc.extend(aif + b'\x00' * (aif_sectors * SECTOR - len(aif)))
    if len(disc) < total_sectors * SECTOR:
        disc.extend(b'\x00' * (total_sectors * SECTOR - len(disc)))

    output_iso.write_bytes(bytes(disc))
    return output_iso


def build_phase5_port(port: str, output_path: Path, config=None) -> Path:
    """Build a Phase 5 PoC ROM/CD image for ``port`` at ``output_path``."""
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if port == 'pcfx':
        return build_pcfx_cue(output_path, config=config)
    if port == '3do':
        return build_3do_iso(output_path, config=config)
    if port in NAKEN_SPECS:
        spec = NAKEN_SPECS[port]
        with tempfile.TemporaryDirectory(prefix=f'maco-{port}-') as tmp:
            raw_out = Path(tmp) / f'{port}.bin'
            rom = _assemble_naken(spec['asm'], raw_out, spec['pad_size'], spec['fill'], config=config)
            output_path.write_bytes(rom)
            return output_path
    raise ValueError(f'Unknown Phase 5 port: {port}')
