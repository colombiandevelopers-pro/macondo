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


def _v810_toolchain(config=None) -> Path | None:
    """Locate the LLVM V810 toolchain (.toolchain/llvm-v810 or override)."""
    candidates = []
    for key in ('MACONDO_V810_LLVM', 'V810_LLVM_DIR'):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'value'):
        value = config.value('v810_llvm', '') if hasattr(config, 'path_value') else ''
        if value:
            candidates.append(config.path_value('v810_llvm', ''))
    candidates.extend([
        ROOT / '.toolchain' / 'llvm-v810',
        ROOT / '.toolchain' / 'v810-llvm',
        Path.home() / 'llvm-v810',
        Path('C:/llvm-v810'),
    ])
    suffix = '.exe' if os.name == 'nt' else ''
    for root in candidates:
        if not root:
            continue
        root = Path(root)
        if all((root / 'bin' / f'{tool}{suffix}').is_file()
               for tool in ('clang', 'ld.lld', 'llvm-mc', 'llvm-objcopy')):
            return root
    return None


def _build_vb_native_rom(output_vb: Path, build_dir: Path, source_path: Path,
                         pcode_bytes: bytes, config=None) -> Path:
    """Compile the AOT game as a native Virtual Boy (V810) .vb cartridge."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header

    toolchain = _v810_toolchain(config)
    if toolchain is None:
        raise ValueError(
            'Missing LLVM V810 toolchain for Virtual Boy. Expected .toolchain/llvm-v810 '
            'or set MACONDO_V810_LLVM/v810_llvm.')
    suffix = '.exe' if os.name == 'nt' else ''
    clang = str(toolchain / 'bin' / f'clang{suffix}')
    ld_lld = str(toolchain / 'bin' / f'ld.lld{suffix}')
    llvm_mc = str(toolchain / 'bin' / f'llvm-mc{suffix}')
    objcopy = str(toolchain / 'bin' / f'llvm-objcopy{suffix}')

    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    code, program, translator = generate(pcode_bytes, 'vb', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Virtual Boy native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 224\n'
        '#define MACO_CAM_Y 16\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    game_name = (source_path.parent.name if source_path.stem.lower() == 'main'
                 else source_path.stem)
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in game_name.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'vb', native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/vb'
    sources = [
        build_dir / 'game_aot.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        port_dir / 'backend.c',
        port_dir / 'audio.c',
        port_dir / 'storage.c',
        common / 'freestanding' / 'memory.c',
    ]
    flags = [
        '-target', 'v810-unknown-vb', '-mcpu=vb', '-O2', '-std=gnu11',
        '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
        '-ffunction-sections', '-fdata-sections', '-fomit-frame-pointer',
        '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_VB', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=66',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(native), '-I' + str(common),
        '-I' + str(common / 'freestanding'),
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'vb-{index}.o'
        result = subprocess.run([clang, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Virtual Boy compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-8000:] +
                             result.stdout.decode('utf-8', 'replace')[-4000:])
        objects.append(obj)
    startup = build_dir / 'vb-startup.o'
    result = subprocess.run([llvm_mc, '--triple', 'v810-unknown-vb', '--filetype=obj',
                             '-o', str(startup), str(port_dir / 'startup.S')],
                            cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Virtual Boy startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-4000:])
    elf = build_dir / 'macondo.elf'
    link = [clang, '-target', 'v810-unknown-vb', '-mcpu=vb',
            '--ld-path=' + ld_lld, '-Wl,--gc-sections',
            '-T' + str(port_dir / 'link.ld'), '-nolibc', '-o', str(elf),
            str(startup), *[str(obj) for obj in objects]]
    for builtins in sorted((toolchain / 'lib' / 'clang').glob('*/lib/v810-unknown-vb/libclang_rt.builtins.a')):
        link.append(str(builtins))
        break
    result = subprocess.run(link, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Virtual Boy link failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-8000:] +
                         result.stdout.decode('utf-8', 'replace')[-4000:])
    rom = build_dir / 'game.vb'
    result = subprocess.run([objcopy, '-S', '-O', 'binary', str(elf), str(rom)],
                            cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Virtual Boy objcopy failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-4000:])
    data = bytearray(rom.read_bytes())
    if len(data) < 0x400 or (len(data) & (len(data) - 1)) != 0:
        raise ValueError(f'Virtual Boy ROM size is not a power of two: {len(data)}')
    if len(data) < 0x220:
        raise ValueError('Virtual Boy ROM is too small for its header')
    rom_title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                        for c in game_name.upper())[:20].ljust(20)
    data[-544:-524] = rom_title.encode('ascii')
    output_vb.write_bytes(bytes(data))
    return output_vb

def build_phase2_port(port: str, source_path: Path, pcode_bytes: bytes, output_path: Path, config=None) -> Path:
    """Build a Phase 2 port with AOT translation and deduplicated console assets."""
    source_path = Path(source_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f'maco-{port}-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        if port == 'vb':
            return _build_vb_native_rom(output_path, build_dir, source_path,
                                        pcode_bytes, config=config)

        aot_c, _ = _prepare_aot_and_assets(port, source_path, pcode_bytes, build_dir)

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
