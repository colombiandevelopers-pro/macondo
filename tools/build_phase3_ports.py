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


def _build_x68000_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                           config) -> bytes:
    """Compile the native AOT game as a freestanding X68000 m68k payload."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_port import Config
    if config is None:
        config = Config(ROOT / 'maco.config')
    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    code, program, translator = generate(pcode_bytes, 'x68000', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('X68000 native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '"\\' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'x68000',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    exe = '.exe' if config.host == 'windows' else ''
    default_cc = '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc'
    cc = str(config.tool('console_m68k_cc', default_cc))
    if not Path(cc).is_absolute() and (ROOT / cc).exists():
        cc = str(ROOT / cc)
    cc_dir = Path(cc).parent
    objcopy = str(config.tool('console_m68k_objcopy',
                              str(cc_dir / ('objcopy' + exe)) if config.host == 'windows' else 'm68k-elf-objcopy'))
    if not Path(objcopy).is_absolute() and (ROOT / objcopy).exists():
        objcopy = str(ROOT / objcopy)
    libgcc = Path(str(config.path_value('console_m68k_libgcc',
                                        '.toolchain/sgdk/SGDK-master/lib/libgcc.a')))
    if not libgcc.is_absolute():
        libgcc = ROOT / libgcc
    if not Path(cc).is_file():
        raise ValueError(f'Missing 68000 compiler for X68000: {cc}')
    cc_cmd = [cc, '-B' + str(cc_dir) + os.sep] if config.host == 'windows' else [cc]
    env = _mingw_env()
    if config.host == 'windows':
        env['PATH'] = str(cc_dir) + os.pathsep + env.get('PATH', '')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/x68000'
    flags = [
        '-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing',
        '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_X68000', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=61',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(common / 'freestanding'), '-I' + str(native),
        '-I' + str(common), '-I' + str(port_dir),
    ]
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        common / 'save.c', common / 'freestanding/memory.c',
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'x68-{index}.o'
        result = subprocess.run([*cc_cmd, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('X68000 compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace') +
                             result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)
    startup = build_dir / 'x68-startup.o'
    result = subprocess.run([*cc_cmd, '-m68000', '-DMACONDO_NATIVE_AOT', '-c',
                             str(port_dir / 'startup.S'), '-o', str(startup)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('X68000 startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    elf = build_dir / 'macondo.elf'
    link = [*cc_cmd, '-m68000', '-nostdlib',
            '-Wl,--gc-sections,-Map=' + str(build_dir / 'macondo.map'),
            '-Wl,-T' + str(port_dir / 'link.ld'), '-o', str(elf),
            str(startup), *map(str, objects)]
    if libgcc.is_file():
        link.append(str(libgcc))
    result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('X68000 link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload_path = build_dir / 'MACONDO.BIN'
    result = subprocess.run([objcopy, '-O', 'binary', str(elf), str(payload_path)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('X68000 objcopy failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload = payload_path.read_bytes()
    if not payload:
        raise ValueError('X68000 payload is empty')
    if len(payload) > 0xE0000:
        raise ValueError(f'X68000 payload is too large ({len(payload)} bytes)')
    return payload


def build_x68000_xdf(output_xdf: Path, config=None, source_path: Path | None = None,
                     pcode_bytes: bytes | None = None) -> Path:
    """Build a 1232 KiB .xdf floppy image (native project or boot PoC)."""
    output_xdf = Path(output_xdf).resolve()
    output_xdf.parent.mkdir(parents=True, exist_ok=True)
    XDF_SIZE = 77 * 2 * 8 * 1024
    if source_path is None or pcode_bytes is None:
        boot = _naken_assemble(ROOT / 'src/ports/x68000/poc_x68000.asm', config=config)
        disk = bytearray(XDF_SIZE)
        disk[:min(len(boot), 1024)] = boot[:1024]
        output_xdf.write_bytes(bytes(disk))
        return output_xdf
    with tempfile.TemporaryDirectory(prefix='maco-x68000-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        payload = _build_x68000_payload(build_dir, Path(source_path), pcode_bytes, config)
        payload_sectors = (len(payload) + 1023) // 1024
        if 1024 + payload_sectors * 1024 > XDF_SIZE:
            raise ValueError(f'X68000 payload exceeds the 2HD floppy ({len(payload)} bytes)')
        template = (ROOT / 'src/ports/x68000/boot.asm').read_text(encoding='ascii')
        boot_asm = build_dir / 'boot_generated.asm'
        boot_asm.write_text(template.replace('@PAYLOAD_BYTES@', str(payload_sectors * 1024)), encoding='ascii')
        boot = _naken_assemble(boot_asm, config=config)
        if len(boot) > 1024:
            raise ValueError(f'X68000 boot sector exceeds 1024 bytes ({len(boot)})')
        disk = bytearray(XDF_SIZE)
        disk[:len(boot)] = boot
        disk[1024:1024 + len(payload)] = payload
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


def _build_amiga_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                         config) -> bytes:
    """Compile the native AOT game as a freestanding Amiga m68k payload."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_port import Config
    if config is None:
        config = Config(ROOT / 'maco.config')

    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    code, program, translator = generate(pcode_bytes, 'amiga', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Amiga native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '"\\' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'amiga',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    exe = '.exe' if config.host == 'windows' else ''
    default_cc = '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc'
    cc = str(config.tool('console_m68k_cc', default_cc))
    if not Path(cc).is_absolute() and (ROOT / cc).exists():
        cc = str(ROOT / cc)
    cc_dir = Path(cc).parent
    objcopy = str(config.tool('console_m68k_objcopy',
                              str(cc_dir / ('objcopy' + exe)) if config.host == 'windows' else 'm68k-elf-objcopy'))
    if not Path(objcopy).is_absolute() and (ROOT / objcopy).exists():
        objcopy = str(ROOT / objcopy)
    libgcc = Path(str(config.path_value('console_m68k_libgcc',
                                        '.toolchain/sgdk/SGDK-master/lib/libgcc.a')))
    if not libgcc.is_absolute():
        libgcc = ROOT / libgcc
    if not Path(cc).is_file():
        raise ValueError(f'Missing 68000 compiler for Amiga: {cc}')
    cc_cmd = [cc, '-B' + str(cc_dir) + os.sep] if config.host == 'windows' else [cc]
    env = _mingw_env()
    if config.host == 'windows':
        env['PATH'] = str(cc_dir) + os.pathsep + env.get('PATH', '')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/amiga'
    flags = [
        '-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing',
        '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_AMIGA', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=62',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(common / 'freestanding'), '-I' + str(native),
        '-I' + str(common), '-I' + str(port_dir),
    ]
    sources = [
        build_dir / 'game_aot.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        port_dir / 'backend.c',
        port_dir / 'audio.c',
        port_dir / 'storage.c',
        common / 'save.c',
        common / 'freestanding/memory.c',
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'amiga-{index}.o'
        result = subprocess.run([*cc_cmd, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Amiga compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace') +
                             result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)
    startup = build_dir / 'amiga-startup.o'
    result = subprocess.run([*cc_cmd, '-m68000', '-DMACONDO_NATIVE_AOT', '-c',
                             str(port_dir / 'startup.S'), '-o', str(startup)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Amiga startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    elf = build_dir / 'macondo.elf'
    link = [*cc_cmd, '-m68000', '-nostdlib',
            '-Wl,--gc-sections,-Map=' + str(build_dir / 'macondo.map'),
            '-Wl,-T' + str(port_dir / 'link.ld'), '-o', str(elf),
            str(startup), *map(str, objects)]
    if libgcc.is_file():
        link.append(str(libgcc))
    result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Amiga link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload_path = build_dir / 'MACONDO.BIN'
    result = subprocess.run([objcopy, '-O', 'binary', str(elf), str(payload_path)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Amiga objcopy failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload = payload_path.read_bytes()
    if not payload:
        raise ValueError('Amiga payload is empty')
    if len(payload) > 0x6E000:
        raise ValueError(f'Amiga payload is too large ({len(payload)} bytes)')
    return payload


def build_amiga_adf(output_adf: Path, config=None, source_path: Path | None = None,
                    pcode_bytes: bytes | None = None) -> Path:
    """Build a checksummed 880 KiB Amiga .adf.

    With ``source_path``/``pcode_bytes`` this builds the native AOT payload
    and a bootblock trackloader; otherwise it emits the legacy PoC bootblock.
    """
    output_adf = Path(output_adf).resolve()
    output_adf.parent.mkdir(parents=True, exist_ok=True)
    ADF_SIZE = 80 * 2 * 11 * 512  # 901,120 bytes (standard DD ADF)
    if source_path is None or pcode_bytes is None:
        boot = _naken_assemble(ROOT / 'src/ports/amiga/poc_amiga.asm', config=config)
        if len(boot) > 1024:
            raise RuntimeError(f'Amiga bootblock exceeds 1024 bytes ({len(boot)})')
        bb = bytearray(1024)
        bb[:len(boot)] = boot
        csum = _amiga_bootblock_checksum(bb)
        struct.pack_into('>I', bb, 4, csum)
        disk = bytearray(ADF_SIZE)
        disk[:1024] = bb
        output_adf.write_bytes(bytes(disk))
        return output_adf

    with tempfile.TemporaryDirectory(prefix='maco-amiga-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        payload = _build_amiga_payload(build_dir, Path(source_path), pcode_bytes, config)
        payload_sectors = (len(payload) + 511) // 512
        if 1024 + payload_sectors * 512 > ADF_SIZE:
            raise ValueError(f'Amiga payload exceeds the 880 KiB floppy ({len(payload)} bytes)')
        template = (ROOT / 'src/ports/amiga/boot.asm').read_text(encoding='ascii')
        boot_asm = build_dir / 'boot_generated.asm'
        boot_asm.write_text(template.replace('@PAYLOAD_BYTES@', str(payload_sectors * 512)),
                            encoding='ascii')
        boot = _naken_assemble(boot_asm, config=config)
        if len(boot) > 1024:
            raise ValueError(f'Amiga bootblock exceeds 1024 bytes ({len(boot)})')
        bb = bytearray(1024)
        bb[:len(boot)] = boot
        csum = _amiga_bootblock_checksum(bb)
        struct.pack_into('>I', bb, 4, csum)
        disk = bytearray(ADF_SIZE)
        disk[:1024] = bb
        disk[1024:1024 + len(payload)] = payload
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


def build_phase3_port(port: str, output_path: Path, config=None,
                      source_path: Path | None = None,
                      pcode_bytes: bytes | None = None) -> Path:
    """Build a Phase 3 port ROM/disk/executable (Amiga project or PoC)."""
    output_path = Path(output_path).resolve()
    if port == 'pokemini':
        return build_pokemini_min(output_path, config=config)
    if port == 'coco':
        return build_coco_ccc(output_path, config=config)
    if port == 'x68000':
        return build_x68000_xdf(output_path, config=config, source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'amiga':
        return build_amiga_adf(output_path, config=config,
                               source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'ps3':
        return build_ps3_self(output_path, config=config)
    raise ValueError(f'Unknown Phase 3 port: {port}')
