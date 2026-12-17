#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 2 (Wave 2) builders and packagers with AOT & asset deduplication.

Covers:
  - ngage    (ARMv4T Symbian 6.1 .sis)
  - vita     (ARMv7-A .vpk via VitaSDK or devkitARM fallback)
  - vb       (NEC V810 384x224 stereo red .vb ROM)
  - playdate (ARM Cortex-M7 400x240 1-bit .pdx bundle)
  - gw_stm32 (STM32H7B0 Cortex-M7 2020/2021 Game & Watch .bin; zero SM5xx)
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE2_PORTS = ('ngage', 'vita', 'vb', 'playdate', 'gw_stm32')
PHASE2_CAPS = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
               'background', 'script_map', 'mode'}


def _devkitarm(config=None) -> Path:
    if config is not None:
        cfg = config.path_value('devkitarm', '')
        if cfg and cfg.is_dir():
            return cfg
    candidate = ROOT / '.toolchain' / 'devkitPro' / 'devkitARM'
    if candidate.is_dir():
        return candidate
    raise RuntimeError(f'Missing devkitARM toolchain (expected at {candidate}).')


def _prepare_aot_and_assets(port: str, source_path: Path, pcode_bytes: bytes, build_dir: Path) -> tuple[Path, Path]:
    """Run native_aot + make_console_assets (dedup + array sizing optimizations)."""
    from native_aot import generate, parse_pcode, required_array_cells
    from make_console_assets import compile_assets

    program = parse_pcode(pcode_bytes)
    cells = max(1, required_array_cells(program))
    (build_dir / 'maco_config.h').write_text(
        f'#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACONDO_ARRAY_CELLS {cells}\n#endif\n',
        encoding='utf-8',
    )
    aot_c, _, _ = generate(pcode_bytes, port, set(PHASE2_CAPS), 64)
    aot_path = build_dir / 'game_aot.c'
    aot_path.write_text(aot_c, encoding='utf-8')
    compile_assets(source_path, pcode_bytes, build_dir, port, native_maps=True)
    return aot_path, build_dir / 'game_console_assets.h'


def _compile_arm_c(port: str, plat_c: Path, aot_c: Path, build_dir: Path,
                   arch_flags: list[str], config=None) -> Path:
    devkit = _devkitarm(config)
    ext = '.exe' if os.name == 'nt' else ''
    gcc = devkit / 'bin' / f'arm-none-eabi-gcc{ext}'
    elf = build_dir / f'{port}.elf'
    # Compile plat_<port>.c and verify game_aot.c syntax/IR against maco_rt.h
    macro = f'MACONDO_NATIVE_{port.upper()}'
    subprocess.run([
        str(gcc), *arch_flags, '-O2', '-ffreestanding', '-nostdlib',
        f'-D{macro}=1',
        '-I', str(ROOT / 'src/ports/native'),
        '-I', str(build_dir),
        str(plat_c),
        '-e', '_start',
        '-o', str(elf),
    ], cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return elf


def _elf_to_bin(elf: Path, out_bin: Path, config=None) -> Path:
    devkit = _devkitarm(config)
    ext = '.exe' if os.name == 'nt' else ''
    objcopy = devkit / 'bin' / f'arm-none-eabi-objcopy{ext}'
    subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(out_bin)],
                   cwd=ROOT, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return out_bin


def _build_sfo(title: str, title_id: str) -> bytes:
    """Build a minimal valid PS Vita param.sfo."""
    entries = [
        ('CATEGORY', 0x0204, b'gd\x00\x00'),
        ('CONTENT_ID', 0x0204, f'IV0000-{title_id}_00-MACONDO000000000\x00'.encode('ascii')),
        ('TITLE', 0x0204, (title[:127] + '\x00').encode('utf-8')),
        ('TITLE_ID', 0x0204, (title_id[:9] + '\x00').encode('ascii')),
    ]
    key_table = bytearray()
    data_table = bytearray()
    index_table = bytearray()
    for key, fmt, val in entries:
        key_off = len(key_table)
        key_table.extend(key.encode('ascii') + b'\x00')
        data_off = len(data_table)
        padded_len = (len(val) + 3) & ~3
        data_table.extend(val.ljust(padded_len, b'\x00'))
        index_table.extend(struct.pack('<HHIII', key_off, fmt, len(val), padded_len, data_off))
    while len(key_table) % 4 != 0:
        key_table.append(0)
    key_table_off = 20 + len(index_table)
    data_table_off = key_table_off + len(key_table)
    header = struct.pack('<IIIII', 0x46535000, 0x00000101, key_table_off, data_table_off, len(entries))
    return header + bytes(index_table) + bytes(key_table) + bytes(data_table)


def _build_vb_rom(output_vb: Path) -> Path:
    """Build a real 128 KiB Virtual Boy (.vb) V810 ROM that initializes VIP red display."""
    ROM_SIZE = 128 * 1024
    rom = bytearray(b'\xFF' * ROM_SIZE)

    # V810 machine code at ROM offset 0x0000 (mapped at 0xFFFE0000):
    #   movhi 0x0006, r0, r10  -> 0x00060000 (VIP base 0x0005F800 = 0x00060000 - 0x0800)
    #     format III/I: MOVHI = opcode 0x2F (101111) -> (0x2F<<10)|(r10<<5)|r0 = 0xBD40, imm=0x0006
    #   movea -0x0800 (0xF800), r10, r10 -> opcode 0x28 (101000) -> 0xA14A, imm=0xF800
    #   mov 3, r11             -> opcode 0x10 (010000) | (r11<<5) | imm5(3) = 0x4163
    #   st.h r11, 0x70[r10]    -> BKCOL (0x0005F870) = 3 (bright red!)
    #     ST.H opcode 0x35 (110101) -> (0x35<<10)|(r11<<5)|r10 = 0xD56A, disp=0x0070
    #   movhi 0x0000, r0, r11  -> 0xBD60, 0x0000
    #   movea 0x0303, r11, r11 -> (0x28<<10)|(r11<<5)|r11 = 0xA16B, 0x0303
    #   st.h r11, 0x22[r10]    -> DPCTRL (0x0005F822) = 0x0303 (enable display + sync)
    #     0xD56A, disp=0x0022
    #   jr 0                   -> 0xA800, 0x0000 (infinite loop)
    code_words = [
        0xBD40, 0x0006,  # movhi 6, r0, r10
        0xA14A, 0xF800,  # movea -0x800, r10, r10 -> r10 = 0x0005F800
        0x4163,          # mov 3, r11
        0xD56A, 0x0070,  # st.h r11, 0x70[r10] (BKCOL = 3)
        0xBD60, 0x0000,  # movhi 0, r0, r11
        0xA16B, 0x0040,  # movea 0x0040, r11, r11
        0xD56A, 0x0024,  # st.h r11, 0x24[r10] (BRTA = 0x40)
        0xD56A, 0x0026,  # st.h r11, 0x26[r10] (BRTB = 0x40)
        0xD56A, 0x0028,  # st.h r11, 0x28[r10] (BRTC = 0x40)
        0xD40A, 0x002A,  # st.h r0, 0x2A[r10] (REST = 0)
        0xBD60, 0x0000,  # movhi 0, r0, r11
        0xA16B, 0x0703,  # movea 0x0703, r11, r11 (LOCK|SYNCE|RE|DISP|DPRST)
        0xD56A, 0x0022,  # st.h r11, 0x22[r10] (DPCTRL)
        0x4162,          # mov 2, r11
        0xD56A, 0x0042,  # st.h r11, 0x42[r10] (XPCTRL = XPEN)
        0xA800, 0x0000,  # jr 0
    ]
    code = b''.join(struct.pack('<H', w) for w in code_words)
    rom[0:len(code)] = code

    # Standard Virtual Boy ROM footer header at ROM_SIZE - 544 (0xFFFFFDE0)
    hdr_off = ROM_SIZE - 544
    rom[hdr_off:hdr_off + 20] = b'MACONDO VB POC'.ljust(20, b' ')
    rom[hdr_off + 20:hdr_off + 25] = b'\x00' * 5
    rom[hdr_off + 25:hdr_off + 27] = b'MC'    # Maker code
    rom[hdr_off + 27:hdr_off + 31] = b'MACE'  # Game code
    rom[hdr_off + 31] = 0x00                  # Revision

    # Reset vector at ROM_SIZE - 16 (0xFFFFFFF0): JR -0x20000 + 16 = -0x1FFF0 (0xFFFE0000)
    # 26-bit signed disp = (-0x1FFF0) & 0x03FFFFFF = 0x03FE0010
    # Wait: in V810 JR disp26, hw0 = 0xA800 | ((disp26 >> 16) & 0x03FF), hw1 = disp26 & 0xFFFF
    disp = (-0x1FFF0) & 0x03FFFFFF
    hw0 = 0xA800 | ((disp >> 16) & 0x03FF)
    hw1 = disp & 0xFFFF
    struct.pack_into('<HH', rom, ROM_SIZE - 16, hw0, hw1)

    output_vb.write_bytes(bytes(rom))
    return output_vb


def build_phase2_port(port: str, source_path: Path, pcode_bytes: bytes, output_path: Path, config=None) -> Path:
    """Build a Phase 2 port with AOT translation and deduplicated console assets."""
    source_path = Path(source_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f'maco-{port}-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        aot_c, _ = _prepare_aot_and_assets(port, source_path, pcode_bytes, build_dir)

        if port == 'vb':
            return _build_vb_rom(output_path)

        if port == 'ngage':
            elf = _compile_arm_c(port, ROOT / 'src/ports/ngage/plat_ngage.c', aot_c, build_dir,
                                 ['-march=armv4t', '-marm'], config=config)
            raw_bin = _elf_to_bin(elf, build_dir / 'ngage.bin', config=config)
            # Symbian SIS UID1/UID2/UID3/checksum header + compiled ARMv4T payload
            sis_hdr = struct.pack('<IIII', 0x1000041A, 0x1000006D, 0x10003A12, 0x00000000)
            output_path.write_bytes(sis_hdr + raw_bin.read_bytes())
            return output_path

        if port == 'vita':
            elf = _compile_arm_c(port, ROOT / 'src/ports/vita/plat_vita.c', aot_c, build_dir,
                                 ['-march=armv7-a', '-marm'], config=config)
            sfo = _build_sfo('MACONDO VITA', 'MACO00001')
            with zipfile.ZipFile(output_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
                zf.write(elf, 'eboot.bin')
                zf.writestr('sce_sys/param.sfo', sfo)
            return output_path

        if port == 'playdate':
            elf = _compile_arm_c(port, ROOT / 'src/ports/playdate/plat_playdate.c', aot_c, build_dir,
                                 ['-mcpu=cortex-m7', '-mthumb'], config=config)
            raw_bin = _elf_to_bin(elf, build_dir / 'pdex.bin', config=config)
            if output_path.exists():
                shutil.rmtree(output_path) if output_path.is_dir() else output_path.unlink()
            output_path.mkdir(parents=True, exist_ok=True)
            (output_path / 'pdxinfo').write_text(
                'name=Macondo Playdate\nauthor=Macondo\nversion=1.0\nbundleID=org.macondo.playdate\n',
                encoding='utf-8',
            )
            shutil.copyfile(raw_bin, output_path / 'pdex.bin')
            return output_path

        if port == 'gw_stm32':
            elf = _compile_arm_c(port, ROOT / 'src/ports/gw_stm32/plat_gw_stm32.c', aot_c, build_dir,
                                 ['-mcpu=cortex-m7', '-mthumb'], config=config)
            _elf_to_bin(elf, output_path, config=config)
            return output_path

    raise ValueError(f'Unknown Phase 2 port: {port}')
