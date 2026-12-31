#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 3 (Wave 3) PoC builders and packagers.

Covers:
  - pokemini (S1C88 .min cartridge ROM)
  - coco     (TRS-80 Color Computer 3 native AOT 32 KiB .ccc via CMOC/LWTOOLS)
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


def _pokemini_toolchain_paths(config=None):
    """Locate the local c88tools TASKING S1C88 compiler and srec_cat."""
    import shutil
    if config is None:
        try:
            from build_port import Config
            candidate = Config(ROOT / 'maco.config')
            if candidate.path.is_file():
                config = candidate
        except Exception:
            config = None
    ext = '.exe' if os.name == 'nt' else ''
    candidates = []
    for env_name in ('MACO_POKEMINI_CC88', 'MACO_CC88', 'MACONDO_CC88'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        for key in ('pokemini_cc88', 'pokemini_c88'):
            value = config.path_value(key, '')
            if value:
                candidates.append(Path(value))
    candidates.append(ROOT / '.toolchain' / 'pokemini' / 'c88tools' / 'bin' / f'cc88{ext}')
    cc88 = None
    for candidate in candidates:
        if candidate.is_dir():
            for relative in (f'bin/cc88{ext}', f'cc88{ext}'):
                item = candidate / relative
                if item.is_file():
                    cc88 = item
                    break
            if cc88 is not None:
                break
        elif candidate.is_file():
            cc88 = candidate
            break
        else:
            found = shutil.which(str(candidate))
            if found:
                cc88 = Path(found)
                break
    if cc88 is None:
        return None
    srec = cc88.with_name(f'srec_cat{ext}')
    if not srec.is_file():
        alt = cc88.parent.parent / 'srec_cat' / f'srec_cat{ext}'
        if alt.is_file():
            srec = alt
    tools_root = cc88.parent.parent
    include = tools_root / 'include'
    lib = tools_root / 'lib'
    if not srec.is_file() or not include.is_dir() or not lib.is_dir():
        return None
    return {'cc88': cc88, 'srec_cat': srec, 'include': include, 'lib': lib,
            'root': tools_root}


def _build_pokemini_native(output_min: Path, config=None,
                           source_path: Path | None = None,
                           pcode_bytes: bytes | None = None) -> Path:
    import hashlib
    import json
    import shutil
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_pokemini_header

    output_min = Path(output_min).resolve()
    output_min.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('Pokemon Mini native build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')
    toolchain = _pokemini_toolchain_paths(config)
    if toolchain is None:
        raise ValueError(
            'Missing Pokemon Mini S1C88 toolchain (expected '
            '.toolchain/pokemini/c88tools/bin/cc88.exe; set MACO_POKEMINI_CC88 or '
            'maco.config pokemini_cc88)')
    cc88 = toolchain['cc88'].resolve()
    srec_cat = toolchain['srec_cat'].resolve()
    tools_root = toolchain['root'].resolve()

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    with tempfile.TemporaryDirectory(prefix='.maco-pokemini-', dir=output_min.parent) as temporary:
        build_dir = Path(temporary)
        code, program, translator = generate(pcode_bytes, 'pokemini', caps, 8,
                                             max_array_cells=1024)
        if translator.uses_script_map:
            raise ValueError('Pokemon Mini native AOT does not support scripted tilemaps yet')
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
        if cells > 1024:
            raise ValueError(f'Pokemon Mini array cell budget exceeded: {cells}')
        cam_y = 152
        config_lines = [
            '#ifndef MACO_CONFIG_H',
            '#define MACO_CONFIG_H',
            '#define MACO_MAX_ENTITIES 8',
            '#define MACO_VIEW_W 96',
            '#define MACO_VIEW_H 64',
            f'#define MACO_CAM_Y {cam_y}',
            f'#define MACONDO_ARRAY_CELLS {cells}',
            '#define MACO_USE_STRINGS 1',
            '#define MACO_SCRIPT_MAP 0',
            feature_defines(translator),
            '#endif',
            '',
        ]
        (build_dir / 'maco_config.h').write_text('\n'.join(config_lines), encoding='ascii')
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"'
                        else '_' for c in source_path.stem.upper())[:16].ljust(16)
        (build_dir / 'game_console_save.h').write_text(
            '#ifndef MACO_POKEMINI_SAVE_H\n#define MACO_POKEMINI_SAVE_H\n'
            f'#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n#endif\n', encoding='ascii')
        write_pokemini_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'pokemini',
                                   native_maps=True, cam_y=cam_y)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/pokemini'
        sources = [
            ('game_aot.c', build_dir / 'game_aot.c'),
            ('game_console_assets.c', build_dir / 'game_console_assets.c'),
            ('maco_core.c', native / 'maco_core.c'),
            ('plat_console.c', native / 'plat_console.c'),
            ('backend.c', port_dir / 'backend.c'),
            ('audio.c', port_dir / 'audio.c'),
            ('storage.c', port_dir / 'storage.c'),
            ('plat_pokemini.c', port_dir / 'plat_pokemini.c'),
        ]
        for base_name, source in sources:
            target = build_dir / base_name
            if source.resolve() != target.resolve():
                target.write_bytes(source.read_bytes())
        (build_dir / 'startup.asm').write_bytes((port_dir / 'startup.asm').read_bytes())
        (build_dir / 'pm_helpers.asm').write_bytes((port_dir / 'pm_helpers.asm').read_bytes())

        env = os.environ.copy()
        path_parts = [str(cc88.parent)]
        env['PATH'] = os.pathsep.join(path_parts + [env.get('PATH', '')])
        env['C88INC'] = str(tools_root / 'include')
        env['C88LIB'] = str(tools_root / 'lib')
        defines = [
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_POKEMINI',
            '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE',
            '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=59',
        ]
        includes = [
            '-I' + (port_dir / 'compat').as_posix(),
            '-I' + build_dir.as_posix(),
            '-I' + native.as_posix(),
            '-I' + common.as_posix(),
            '-I' + (ROOT / 'src' / 'hal').as_posix(),
            '-I' + (ROOT / 'src' / 'vm').as_posix(),
            '-I' + port_dir.as_posix(),
        ]
        cflags = ['-Md', '-O1', '-v', '-d', 'pokemini', *includes, '-Tc-v', '-v']
        objects = []
        for base_name, _ in sources:
            obj_name = base_name[:-2] + '.obj'
            command = [cc88.as_posix(), '-c', '-o', obj_name, *defines, *cflags, base_name]
            result = subprocess.run(command, cwd=build_dir, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('Pokemon Mini C88 compile failed for ' + base_name + ':\n' +
                                 result.stdout.decode('utf-8', 'replace')[-4000:] +
                                 result.stderr.decode('utf-8', 'replace')[-8000:])
            objects.append(obj_name)
        result = subprocess.run(
            [cc88.as_posix(), '-c', '-o', 'startup.obj', *cflags, 'startup.asm'],
            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Pokemon Mini startup assembly failed:\n' +
                             result.stdout.decode('utf-8', 'replace')[-4000:] +
                             result.stderr.decode('utf-8', 'replace')[-8000:])
        result = subprocess.run(
            [cc88.as_posix(), '-c', '-o', 'pm_helpers.obj', *cflags, 'pm_helpers.asm'],
            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Pokemon Mini helper assembly failed:\n' +
                             result.stdout.decode('utf-8', 'replace')[-4000:] +
                             result.stderr.decode('utf-8', 'replace')[-8000:])
        objects.insert(0, 'startup.obj')
        objects.insert(1, 'pm_helpers.obj')
        result = subprocess.run(
            [cc88.as_posix(), '-Md', '-v', '-d', 'pokemini', '-Tlc-e -M -f2',
             '-o', 'game.sre', *objects],
            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Pokemon Mini link failed:\n' +
                             result.stdout.decode('utf-8', 'replace')[-6000:] +
                             result.stderr.decode('utf-8', 'replace')[-6000:])
        result = subprocess.run(
            [srec_cat.as_posix(), 'game.sre', '-o', 'game.min', '-binary'],
            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode or not (build_dir / 'game.min').is_file():
            raise ValueError('Pokemon Mini srec_cat conversion failed:\n' +
                             result.stdout.decode('utf-8', 'replace')[-4000:] +
                             result.stderr.decode('utf-8', 'replace')[-4000:])
        data = (build_dir / 'game.min').read_bytes()
        if len(data) > 65536:
            raise ValueError(f'Pokemon Mini native ROM is too large: {len(data)} bytes (> 65536)')
        if len(data) < 0x21D0 or data[0x2100:0x2102] != b'MN' or data[0x21A4:0x21AC] != b'NINTENDO':
            raise ValueError('Pokemon Mini linker output is missing the expected cartridge header')
        rom = bytearray(b'\xFF' * 65536)
        rom[:len(data)] = data
        output_min.write_bytes(bytes(rom))
    return output_min


def build_pokemini_min(output_min: Path, config=None,
                       source_path: Path | None = None,
                       pcode_bytes: bytes | None = None) -> Path:
    """Build a native Pokemon Mini .min cartridge (or legacy 64 KiB PoC)."""
    if source_path is not None and pcode_bytes is not None:
        return _build_pokemini_native(output_min, config=config,
                                      source_path=source_path, pcode_bytes=pcode_bytes)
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


def _coco_toolchain_paths(config=None):
    """Locate the CMOC/LWTOOLS 6809 toolchain and its C preprocessor."""
    import shutil
    if config is None:
        try:
            from build_port import Config
            candidate = Config(ROOT / 'maco.config')
            if candidate.path.is_file():
                config = candidate
        except Exception:
            config = None
    ext = '.exe' if os.name == 'nt' else ''

    def config_path(key):
        if config is not None and hasattr(config, 'path_value'):
            value = config.path_value(key, '')
            if value:
                return Path(value)
        return None

    cmoc = None
    candidates = []
    for env_name in ('MACO_CMOC', 'MACONDO_CMOC', 'MACO_COCO_CMOC'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    cfg_cmoc = config_path('coco_cmoc')
    if cfg_cmoc is not None:
        candidates.append(cfg_cmoc)
    candidates.append(ROOT / '.toolchain' / 'coco' / 'cmoc' / 'usr' / 'bin' / f'cmoc{ext}')
    candidates.append(Path(f'cmoc{ext}'))
    for candidate in candidates:
        if candidate.is_dir():
            for relative in (f'cmoc{ext}', f'usr/bin/cmoc{ext}', f'bin/cmoc{ext}'):
                item = candidate / relative
                if item.is_file():
                    cmoc = item
                    break
            if cmoc is not None:
                break
        elif candidate.is_file():
            cmoc = candidate
            break
        else:
            found = shutil.which(str(candidate))
            if found:
                cmoc = Path(found)
                break
    if cmoc is None:
        return None
    lwasm = cmoc.with_name(f'lwasm{ext}')
    lwlink = cmoc.with_name(f'lwlink{ext}')
    if not lwasm.is_file() or not lwlink.is_file():
        return None
    cpp = None
    candidates = []
    for env_name in ('MACO_COCO_CPP', 'MACO_CPP', 'MACONDO_CPP'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    cfg_cpp = config_path('coco_cpp')
    if cfg_cpp is not None:
        candidates.append(cfg_cpp)
    candidates.extend([
        ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin' / f'cpp{ext}',
        Path(f'cpp{ext}'),
    ])
    for candidate in candidates:
        if candidate.is_file():
            cpp = candidate
            break
        found = shutil.which(str(candidate))
        if found:
            cpp = Path(found)
            break
    if cpp is None:
        return None
    # CMOC installation layout: <prefix>/bin/cmoc and <prefix>/share/cmoc/lib.
    lib = cmoc.parent.parent / 'share' / 'cmoc' / 'lib'
    if not (lib / 'libcmoc-crt-ecb.a').is_file():
        return None
    return {'cmoc': cmoc, 'lwasm': lwasm, 'lwlink': lwlink, 'cpp': cpp, 'lib': lib}


def _coco_toolchain(config=None):
    """Return the local CMOC executable, or None when the toolchain is absent."""
    paths = _coco_toolchain_paths(config)
    return paths['cmoc'] if paths else None


def build_coco_ccc(output_ccc: Path, config=None, source_path: Path | None = None,
                   pcode_bytes: bytes | None = None) -> Path:
    """Build a native TRS-80 Color Computer 3 AOT game as a 32 KiB .ccc ROM.

    The 32 KiB cartridge image uses the CoCo 3 GIME 32K ROM map:
    $C000-$FDFF is file 0x0000-0x3DFF (crt, maco_core, generated game and
    initgl); $8000-$BFFF is file 0x4000-0x7FFF (platform runtime and asset
    tables).  A 14-byte boot stub at $C000 sets the stack to $7F00, masks
    interrupts, switches GIME to native 32K SCS mode ($FF90=0x47) and requests
    the 1.79 MHz high-speed clock ($FFD9).  Globals/stack live in CPU slot 3
    ($6000-$7FFF) and the GIME native 160x192 4-colour framebuffer double
    buffers live in physical RAM banks 0x30/0x31.
    """
    import hashlib
    import json
    import re
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_coco_header

    output_ccc = Path(output_ccc).resolve()
    output_ccc.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('CoCo native build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')
    toolchain = _coco_toolchain_paths(config)
    if toolchain is None:
        raise ValueError(
            'Missing CMOC/LWTOOLS CoCo toolchain (expected .toolchain/coco/cmoc/usr/bin/cmoc.exe; '
            'set MACO_CMOC / coco_cmoc and coco_cpp)')
    cmoc = toolchain['cmoc'].resolve()
    lwasm = toolchain['lwasm'].resolve()
    lwlink = toolchain['lwlink'].resolve()
    cpp = toolchain['cpp'].resolve()
    lib = toolchain['lib'].resolve()

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    with tempfile.TemporaryDirectory(prefix='.maco-coco-', dir=output_ccc.parent) as temporary:
        build_dir = Path(temporary)
        code, program, translator = generate(pcode_bytes, 'coco', caps, 16,
                                             max_array_cells=1024)
        if translator.uses_script_map:
            raise ValueError('CoCo native AOT does not support scripted tilemaps yet')
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
        if cells > 1024:
            raise ValueError(f'CoCo array cell budget exceeded: {cells}')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            '#define MACO_MAX_ENTITIES 16\n'
            '#define MACO_VIEW_W 160\n'
            '#define MACO_VIEW_H 192\n'
            '#define MACO_CAM_Y 48\n'
            f'#define MACONDO_ARRAY_CELLS {cells}\n'
            '#define MACO_USE_STRINGS 1\n'
            '#define MACO_SCRIPT_MAP 0\n' + feature_defines(translator),
            encoding='ascii')
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"'
                        else '_' for c in source_path.stem.upper())[:16].ljust(16)
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
        write_coco_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'coco',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/coco'
        sources = [
            ('game_aot.c', build_dir / 'game_aot.c'),
            ('game_console_assets.c', build_dir / 'game_console_assets.c'),
            ('maco_core.c', native / 'maco_core.c'),
            ('plat_console.c', native / 'plat_console.c'),
            ('backend.c', port_dir / 'backend.c'),
            ('audio.c', port_dir / 'audio.c'),
            ('storage.c', port_dir / 'storage.c'),
            ('plat_coco.c', port_dir / 'plat_coco.c'),
        ]
        for base_name, source in sources:
            target = build_dir / base_name
            if source.resolve() != target.resolve():
                target.write_bytes(source.read_bytes())
        (build_dir / 'coco_helpers.s').write_bytes((port_dir / 'coco_helpers.s').read_bytes())

        env = os.environ.copy()
        path_parts = [str(cmoc.parent), str(cpp.parent)]
        mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
        if mingw_bin.is_dir():
            path_parts.append(str(mingw_bin))
        env['PATH'] = os.pathsep.join(path_parts + [env.get('PATH', '')])
        defines = [
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_COCO', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
            '-DMACONDO_TARGET_PORT=60',
        ]
        includes = [
            '-I' + (port_dir / 'compat').as_posix(),
            '-I' + build_dir.as_posix(),
            '-I' + native.as_posix(),
            '-I' + common.as_posix(),
            '-I' + (ROOT / 'src' / 'hal').as_posix(),
            '-I' + (ROOT / 'src' / 'vm').as_posix(),
            '-I' + port_dir.as_posix(),
        ]
        low_code = {'backend.c', 'audio.c', 'storage.c'}
        for base_name, _ in sources:
            command = [
                cmoc.as_posix(), '--coco', '-S', '-O2',
                '--cpp=' + cpp.as_posix() + ' -P',
                '--lwasm=' + lwasm.as_posix(), '--lwlink=' + lwlink.as_posix(),
                *defines, *includes, base_name,
            ]
            result = subprocess.run(command, cwd=build_dir, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('CoCo CMOC compile failed for ' + base_name + ':\n' +
                                 result.stderr.decode('utf-8', 'replace')[-8000:] +
                                 result.stdout.decode('utf-8', 'replace')[-4000:])
            asm_path = build_dir / (base_name[:-2] + '.s')
            if not asm_path.is_file():
                raise ValueError('CMOC did not produce ' + asm_path.name)
            text = asm_path.read_text(encoding='utf-8', errors='replace')
            if base_name in low_code:
                if '\tSECTION\tcode\n' not in text:
                    raise ValueError('CoCo CMOC assembly is missing SECTION code in ' + base_name)
                text = text.replace('\tSECTION\tcode\n', '\tSECTION\tcode_low\n')
                asm_path.write_text(text, encoding='utf-8')

        asm_files = [base_name[:-2] + '.s' for base_name, _ in sources] + ['coco_helpers.s']
        objects = []
        for asm_name in asm_files:
            obj_name = asm_name[:-2] + '.o'
            result = subprocess.run([lwasm.as_posix(), '--6809', '-fobj', '-o', obj_name, asm_name],
                                    cwd=build_dir, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('CoCo lwasm failed for ' + asm_name + ':\n' +
                                 result.stdout.decode('utf-8', 'replace')[-4000:] +
                                 result.stderr.decode('utf-8', 'replace')[-4000:])
            objects.append(obj_name)

        # $C000: LDS #$7F00; ORCC #$50; LDA #$47; STA $FF90; STA $FFD9
        # (native 32K GIME SCS/MMU mode + fast 1.79 MHz clock), then fall into crt.
        boot = bytes.fromhex('10ce7f001a508647b7ff90b7ffd9')
        script = (
            'define basesympat s_%s\n'
            'define lensympat l_%s\n'
            f'section start load {0xC000 + len(boot):04x}\n'
            'section code\n'
            'section constructors_start\n'
            'section constructors\n'
            'section constructors_end\n'
            'section destructors_start\n'
            'section destructors\n'
            'section destructors_end\n'
            'section initgl_start\n'
            'section initgl\n'
            'section initgl_end\n'
            'section code_low load 8000\n'
            'section rodata\n'
            'section rwdata load 6000\n'
            'section bss,bss\n'
            'section program_end\n'
            'entry program_start\n'
        )
        (build_dir / 'coco.link').write_text(script, encoding='ascii')
        link_command = [
            lwlink.as_posix(), '--format=raw', '--output=out.raw',
            '--script=coco.link', '--map=out.map',
            '-L' + lib.as_posix(), '-lcmoc-crt-ecb', '-lcmoc-std-ecb',
            (lib / 'float-ctor.ecb_o').as_posix(), '-lcmoc-float-ecb',
            *objects,
        ]
        result = subprocess.run(link_command, cwd=build_dir, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('CoCo lwlink failed:\n' +
                             result.stdout.decode('utf-8', 'replace')[-6000:] +
                             result.stderr.decode('utf-8', 'replace')[-4000:])
        raw_path = build_dir / 'out.raw'
        map_path = build_dir / 'out.map'
        if not raw_path.is_file() or not map_path.is_file():
            raise ValueError('CoCo lwlink did not produce raw image/map')
        raw = raw_path.read_bytes()
        map_text = map_path.read_text(encoding='utf-8', errors='replace')
        sections = []
        for line in map_text.splitlines():
            match = re.match(
                r'Section: (\S+) \((.*)\) load at ([0-9A-Fa-f]+), length ([0-9A-Fa-f]+)',
                line)
            if match:
                sections.append((match.group(1), match.group(2),
                                 int(match.group(3), 16), int(match.group(4), 16)))
        if not sections:
            raise ValueError('CoCo linker map contains no sections')

        cart = bytearray(b'\xFF' * 32768)
        cart[:len(boot)] = boot
        position = 0
        bss_end = 0
        for name, obj, address, length in sections:
            if name == 'bss':
                if length:
                    bss_end = max(bss_end, address + length)
                continue
            chunk = raw[position:position + length]
            if len(chunk) != length:
                raise ValueError(f'CoCo raw image is shorter than map section {name} ({obj})')
            position += length
            if not length:
                continue
            if 0xC000 <= address < 0xFE00:
                if address + length > 0xFE00:
                    raise ValueError(f'CoCo upper ROM overflow in {name} ({obj}): '
                                     f'0x{address:04X}+0x{length:X} > 0xFDFF')
                offset = address - 0xC000
            elif 0x8000 <= address < 0xC000:
                if address + length > 0xC000:
                    raise ValueError(f'CoCo lower ROM overflow in {name} ({obj}): '
                                     f'0x{address:04X}+0x{length:X} > 0xBFFF')
                offset = 0x4000 + (address - 0x8000)
            elif 0x6000 <= address < 0x8000:
                if name != 'rwdata':
                    raise ValueError(f'Unexpected CoCo RAM section {name} ({obj})')
                continue
            else:
                raise ValueError(f'CoCo section outside cartridge mapping: '
                                 f'{name} ({obj}) at 0x{address:04X} len 0x{length:X}')
            cart[offset:offset + length] = chunk
        if position != len(raw):
            raise ValueError(f'CoCo linker raw output consumed {position} of {len(raw)} bytes')
        if bss_end > 0x7F00:
            raise ValueError(f'CoCo BSS ends at 0x{bss_end:04X}, above the 0x7F00 stack')
        output_ccc.write_bytes(bytes(cart))
    return output_ccc


def _build_x68000_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                           config, external_assets: bool = False) -> bytes:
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
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'x68000', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('X68000 native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    hw_defs_x68 = (
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define maco_set_video_mode maco_console_set_video_mode\n'
        '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_console_set_layer_affine\n'
        '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
    )
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        hw_defs_x68 +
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
                               native_maps=True, external_assets=external_assets)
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
        *(['-DMACONDO_DISC_EXTERNAL_ASSETS'] if external_assets else []),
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
    if len(payload) > 0xD0000:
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
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        payload = None
        if not force_spill:
            try:
                payload = _build_x68000_payload(build_dir, Path(source_path), pcode_bytes, config)
                if 1024 + ((len(payload) + 1023) // 1024) * 1024 > XDF_SIZE:
                    spill = True
            except ValueError as err:
                msg = str(err).lower()
                if any(k in msg for k in ('too large', 'overlaps', 'region `ram\' overflowed', 'ram overflowed')):
                    spill = True
                else:
                    raise
        if not spill:
            payload_sectors = (len(payload) + 1023) // 1024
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

        print('[X68000] Game exceeds embedded 832 KiB RAM budget; switching automatically to disk-externalized XDF assets.')
        spill_dir = build_dir / 'spill'
        spill_dir.mkdir(parents=True, exist_ok=True)
        payload = _build_x68000_payload(spill_dir, Path(source_path), pcode_bytes, config, external_assets=True)
        cd_dir = spill_dir / 'cd'
        gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
        tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
        payload_sectors = (len(payload) + 1023) // 1024
        gfx_read = ((len(gfx_blob) + 1023) // 1024) * 1024
        tones_read = ((len(tones_blob) + 1023) // 1024) * 1024
        arena_bytes = gfx_read + tones_read
        gfx_disk_off = 1024 + payload_sectors * 1024
        tones_disk_off = gfx_disk_off + gfx_read
        total_disk = tones_disk_off + tones_read
        if total_disk > XDF_SIZE:
            raise ValueError(
                f'X68000 spilled XDF needs {total_disk:,} bytes, exceeding the 1232 KiB floppy '
                f'({XDF_SIZE:,} bytes).')
        # Compute exact starting CHRN for asset sectors (8x1024 B/track, 2 heads).
        lba = 1 + payload_sectors
        cyl, rem = divmod(lba, 16)
        head, sec0 = divmod(rem, 8)
        asset_chrn = 0x03000000 | (cyl << 16) | (head << 8) | (sec0 + 1)
        # Keep arena in base 1 MiB RAM below 0x000E0000 when it fits, else 0x00100000 (2 MiB+).
        arena_addr = 0x00100000
        map_path = spill_dir / 'macondo.map'
        if map_path.is_file() and arena_bytes > 0:
            import re
            m = re.search(r'0x([0-9a-fA-F]+)\s+__bss_end\s*=', map_path.read_text(encoding='utf-8', errors='replace'))
            if m and 0x000E0000 - arena_bytes >= int(m.group(1), 16):
                arena_addr = 0x000E0000 - arena_bytes
        template = (ROOT / 'src/ports/x68000/boot_spill.asm').read_text(encoding='ascii')
        boot_asm = spill_dir / 'boot_spill_generated.asm'
        boot_asm.write_text(
            template.replace('@PAYLOAD_BYTES@', str(payload_sectors * 1024))
                    .replace('@ARENA_BYTES@', str(arena_bytes))
                    .replace('@ASSET_CHRN@', f'0x{asset_chrn:08X}')
                    .replace('@ARENA_ADDR@', f'0x{arena_addr:08X}')
                    .replace('@GFX_READ_BYTES@', str(gfx_read))
                    .replace('@GFX_BYTES@', str(len(gfx_blob)))
                    .replace('@TONES_BYTES@', str(len(tones_blob))),
            encoding='ascii')
        boot = _naken_assemble(boot_asm, config=config)
        if len(boot) > 1024:
            raise ValueError(f'X68000 spillover boot sector exceeds 1024 bytes ({len(boot)})')
        disk = bytearray(XDF_SIZE)
        disk[:len(boot)] = boot
        disk[1024:1024 + len(payload)] = payload
        disk[gfx_disk_off:gfx_disk_off + len(gfx_blob)] = gfx_blob
        disk[tones_disk_off:tones_disk_off + len(tones_blob)] = tones_blob
        output_xdf.write_bytes(bytes(disk))
        print(f'[X68000] Spilled XDF: code {len(payload):,} B + GRAPHICS.BIN {len(gfx_blob):,} B + TONES.BIN {len(tones_blob):,} B @ 0x{arena_addr:08X}')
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
                         config, extra_flags=(), cpu='-m68000',
                         asset_port: str = 'amiga') -> bytes:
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
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'amiga', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Amiga native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    hw_defs_x68 = (
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define maco_set_video_mode maco_console_set_video_mode\n'
        '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_console_set_layer_affine\n'
        '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
    )
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        hw_defs_x68 +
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
    resources = compile_assets(source_path, pcode_bytes, build_dir, asset_port,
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
        cpu, '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing', *extra_flags,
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
    result = subprocess.run([*cc_cmd, cpu, '-DMACONDO_NATIVE_AOT',
                             *[flag for flag in extra_flags if flag.startswith('-D')], '-c',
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
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        payload = None
        if not force_spill:
            try:
                payload = _build_amiga_payload(build_dir, Path(source_path), pcode_bytes, config)
                if 1024 + ((len(payload) + 511) // 512) * 512 > ADF_SIZE:
                    spill = True
            except ValueError as err:
                msg = str(err).lower()
                if any(k in msg for k in ('too large', 'overlaps', 'region `ram\' overflowed', 'ram overflowed')):
                    spill = True
                else:
                    raise
        if not spill:
            payload_sectors = (len(payload) + 511) // 512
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

        print('[Amiga] Game exceeds embedded 440 KiB Chip RAM budget; switching automatically to disk-externalized ADF assets.')
        spill_dir = build_dir / 'spill'
        spill_dir.mkdir(parents=True, exist_ok=True)
        payload = _build_amiga_payload(
            spill_dir, Path(source_path), pcode_bytes, config,
            extra_flags=('-DMACONDO_DISC_EXTERNAL_ASSETS',), asset_port='cd32')
        cd_dir = spill_dir / 'cd'
        gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
        tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
        payload_padded = ((len(payload) + 511) // 512) * 512
        gfx_read = ((len(gfx_blob) + 511) // 512) * 512
        tones_read = ((len(tones_blob) + 511) // 512) * 512
        gfx_disk_off = 1024 + payload_padded
        tones_disk_off = gfx_disk_off + gfx_read
        total_disk = tones_disk_off + tones_read
        if total_disk > ADF_SIZE:
            raise ValueError(
                f'Amiga spilled ADF needs {total_disk:,} bytes, exceeding the 880 KiB floppy '
                f'({ADF_SIZE:,} bytes). Export as cd32 (.iso) for larger games.')
        arena_bytes = gfx_read + tones_read
        # Safety check: fallback top-of-Chip-RAM arena must stay above __bss_end.
        map_path = spill_dir / 'macondo.map'
        if map_path.is_file() and arena_bytes > 0:
            import re
            m = re.search(r'0x([0-9a-fA-F]+)\s+__bss_end\s*=', map_path.read_text(encoding='utf-8', errors='replace'))
            if m:
                bss_end = int(m.group(1), 16)
                arena_base = 0x0007E000 - arena_bytes
                if arena_base < bss_end:
                    raise ValueError(
                        f'Amiga spilled assets ({arena_bytes:,} B) overlap BSS end 0x{bss_end:X} '
                        f'in 512 KiB Chip RAM. Export as cd32 (.iso) for larger games.')
        template = (ROOT / 'src/ports/amiga/boot_spill.asm').read_text(encoding='ascii')
        boot_asm = spill_dir / 'boot_spill_generated.asm'
        boot_asm.write_text(
            template.replace('@PAYLOAD_BYTES@', str(payload_padded))
                    .replace('@ARENA_BYTES@', str(arena_bytes))
                    .replace('@GFX_DISK_OFF@', str(gfx_disk_off))
                    .replace('@GFX_READ_BYTES@', str(gfx_read))
                    .replace('@GFX_BYTES@', str(len(gfx_blob)))
                    .replace('@TONES_DISK_OFF@', str(tones_disk_off))
                    .replace('@TONES_READ_BYTES@', str(tones_read))
                    .replace('@TONES_BYTES@', str(len(tones_blob))),
            encoding='ascii')
        boot = _naken_assemble(boot_asm, config=config)
        if len(boot) > 1024:
            raise ValueError(f'Amiga spillover bootblock exceeds 1024 bytes ({len(boot)})')
        bb = bytearray(1024)
        bb[:len(boot)] = boot
        csum = _amiga_bootblock_checksum(bb)
        struct.pack_into('>I', bb, 4, csum)
        disk = bytearray(ADF_SIZE)
        disk[:1024] = bb
        disk[1024:1024 + len(payload)] = payload
        disk[gfx_disk_off:gfx_disk_off + len(gfx_blob)] = gfx_blob
        disk[tones_disk_off:tones_disk_off + len(tones_blob)] = tones_blob
        output_adf.write_bytes(bytes(disk))
        print(f'[Amiga] Spilled ADF: code {len(payload):,} B + GRAPHICS.BIN {len(gfx_blob):,} B + TONES.BIN {len(tones_blob):,} B')
        return output_adf


def _ps3dk_root(config=None) -> Path | None:
    """Locate the local PS3DK Windows/Linux release without bundling it."""
    candidates = []
    env_root = os.environ.get('MACO_PS3DK') or os.environ.get('PS3DK')
    if env_root:
        candidates.append(Path(env_root))
    if config is not None and hasattr(config, 'path_value'):
        cfg = config.path_value('ps3dk', '')
        if cfg:
            candidates.append(cfg)
    base = ROOT / '.toolchain' / 'ps3dk'
    if base.is_dir():
        candidates.append(base)
        for child in sorted(base.iterdir()):
            if child.is_dir():
                candidates.append(child)
    candidates.append(ROOT / '.toolchain' / 'ps3dk' / 'ps3-sdk-v0.39.0-windows-x86_64')
    exe = '.exe' if os.name == 'nt' else ''
    for candidate in candidates:
        if (candidate / 'ppu/bin' / f'powerpc64-ps3-elf-gcc{exe}').is_file():
            return candidate.resolve()
    return None


def _write_ps3_icon_png(path: Path) -> None:
    """Write a minimal valid 320x176 RGB PNG icon for PS3 PKG packages."""
    import zlib
    width, height = 320, 176
    rows = bytearray()
    for y in range(height):
        rows.append(0)
        for x in range(width):
            border = x < 6 or x >= width - 6 or y < 6 or y >= height - 6
            if border:
                rows += b'\xf2\xc1\x4e'
            else:
                rows += bytes((24 + (x * 40) // width, 44 + (y * 70) // height, 92 + (x * 60) // width))
    def chunk(tag: bytes, payload: bytes) -> bytes:
        crc = zlib.crc32(tag + payload) & 0xFFFFFFFF
        return struct.pack('>I', len(payload)) + tag + payload + struct.pack('>I', crc)
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(bytes(rows), 6)) + chunk(b'IEND', b'')
    path.write_bytes(png)


def _build_ps3_native(output_path: Path, config=None, source_path: Path | None = None,
                      pcode_bytes: bytes | None = None) -> Path:
    """Compile the native AOT PS3 game with PS3DK and package a .pkg (or .self)."""
    import hashlib
    import json
    import shutil
    from xml.sax.saxutils import escape
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_port import Config
    if source_path is None or pcode_bytes is None:
        raise ValueError('PS3 native build requires source and compiled P-code')
    if config is None:
        config = Config(ROOT / 'maco.config')
    source_path = Path(source_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sdk = _ps3dk_root(config)
    if sdk is None:
        raise ValueError('Missing PS3DK toolchain (extract ps3-sdk-v*-windows-x86_64.zip '
                         'under .toolchain/ps3dk or set PS3DK)')
    exe = '.exe' if os.name == 'nt' else ''
    cc = sdk / 'ppu/bin' / f'powerpc64-ps3-elf-gcc{exe}'
    strip = sdk / 'ppu/bin' / f'powerpc64-ps3-elf-strip{exe}'
    sprxlinker = sdk / 'bin' / f'sprxlinker{exe}'
    make_self = sdk / 'bin' / f'make_self{exe}'
    make_self_npdrm = sdk / 'bin' / f'make_self_npdrm{exe}'
    sfo_tool = sdk / 'bin' / f'sfo{exe}'
    pkg_tool = sdk / 'bin' / f'pkg{exe}'
    for tool, label in ((cc, 'PS3 PPU compiler'), (strip, 'PS3 PPU strip'),
                        (sprxlinker, 'sprxlinker'), (make_self, 'make_self')):
        if not tool.is_file():
            raise ValueError(f'Missing {label} in PS3DK: {tool}')
    want_pkg = output_path.suffix.lower() == '.pkg'
    if want_pkg:
        for tool, label in ((make_self_npdrm, 'make_self_npdrm'), (sfo_tool, 'sfo'), (pkg_tool, 'pkg')):
            if not tool.is_file():
                raise ValueError(f'Missing {label} in PS3DK (required for .pkg export): {tool}')

    from native_aot import HIGH_RES_ENTITY_CAPS
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    entities = HIGH_RES_ENTITY_CAPS['ps3']
    code, program, translator = generate(pcode_bytes, 'ps3', caps, entities,
                                         max_array_cells=4096)
    entities = translator.entity_slots

    with tempfile.TemporaryDirectory(prefix='maco-ps3-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        title_id = f'MACO{save_id % 100000:05d}'
        content_id = f'UP0001-{title_id}_00-MACONDO000000000'
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '"\\' else '_'
                        for c in (source_path.parent.name if source_path.stem.lower() == 'main' else source_path.stem).upper())[:16].ljust(16)
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            f'#define MACO_MAX_ENTITIES {entities}\n'
            '#define MACO_VIEW_W 320\n'
            '#define MACO_VIEW_H 240\n'
            '#define MACO_CAM_Y 0\n'
            f'#define MACONDO_PS3_TITLE_ID "{title_id}"\n'
            f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
            '#define MACO_USE_STRINGS 1\n'
            f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
            '#define MACO_HAS_HW_VIDEO_MODE 1\n'
            '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
            '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
            '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
            '#define MACO_HAS_HW_SPRITE_EX 1\n'
            '#define MACO_HAS_HW_BLEND 1\n'
            '#define MACO_HAS_HW_MOSAIC 1\n'
            '#define MACO_HAS_HW_WINDOW 1\n'
            '#define MACO_HAS_HW_REVERB 1\n'
            '#define MACO_HAS_HW_AUDIO_PAN 1\n'
            '#define maco_set_video_mode maco_console_set_video_mode\n'
            '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
            '#define maco_set_layer_affine maco_console_set_layer_affine\n'
            '#define maco_set_hdma_effect maco_console_set_hdma_effect\n'
            '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
            '#define maco_set_blend maco_console_set_blend\n'
            '#define maco_set_mosaic maco_console_set_mosaic\n'
            '#define maco_set_window maco_console_set_window\n'
            '#define maco_set_reverb maco_console_set_reverb\n'
            '#define maco_set_audio_pan maco_console_set_audio_pan\n' +
            feature_defines(translator), encoding='ascii')
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
        write_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'ps3',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        env = _mingw_env()
        env['PS3DK'] = str(sdk)
        env['PS3DEV'] = sdk.as_posix()
        env['PSL1GHT'] = sdk.as_posix()
        env['PATH'] = os.pathsep.join([
            str(sdk / 'bin'), str(sdk / 'ppu/bin'), str(sdk / 'spu/bin'),
            env.get('PATH', '')])

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/ps3'
        includes = [
            '-I' + str(build_dir), '-I' + str(port_dir),
            '-I' + str(native), '-I' + str(common),
            '-isystem', str(sdk / 'ppu/include'),
        ]
        if (sdk / 'ppu/include/simdmath').is_dir():
            includes += ['-isystem', str(sdk / 'ppu/include/simdmath')]
        flags = [
            '-mcpu=cell', '-mhard-float', '-fmodulo-sched', '-O2', '-std=gnu11',
            '-ffunction-sections', '-fdata-sections', '-fno-strict-aliasing',
            '-Wall', '-Wextra',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PS3', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
            '-DMACONDO_CONSOLE_PCM=1', '-DMACONDO_HAS_VIDEO', '-DMACONDO_DISABLE_PERSISTENCE',
            '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=63',
            *includes,
        ]
        sources = [
            build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
            common / 'raster.c', common / 'text.c', common / 'audio.c', common / 'video.c', common / 'save.c',
            port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
            port_dir / 'assets.c', port_dir / 'plat_ps3.c',
        ]
        objects = []
        for index, source in enumerate(sources):
            obj = build_dir / f'ps3-{index}.o'
            src_flags = [*flags, '-O3', '-fno-math-errno'] if source.name in ('video.c', 'backend.c') else flags
            result = subprocess.run([str(cc), *src_flags, '-c', str(source), '-o', str(obj)],
                                    cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('PS3 compile failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-4000:] +
                                 result.stdout.decode('utf-8', 'replace')[-1500:])
            objects.append(obj)
        raw_elf = build_dir / 'macondo.elf'
        map_file = build_dir / 'macondo.map'
        link = [
            str(cc), '-mcpu=cell', '-mhard-float', '-fmodulo-sched',
            '-ffunction-sections', '-fdata-sections',
            '-Wl,--gc-sections,-Map=' + str(map_file),
            *map(str, objects), '-o', str(raw_elf),
            '-laudio', '-lrsx', '-lgcm_sys', '-lio', '-lsysutil', '-lrt', '-llv2', '-lm',
        ]
        result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PS3 link failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-4000:] +
                             result.stdout.decode('utf-8', 'replace')[-1500:])
        stripped = build_dir / 'macondo_stripped.elf'
        result = subprocess.run([str(strip), '-o', str(stripped), str(raw_elf)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PS3 strip failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-2000:])
        result = subprocess.run([str(sprxlinker), str(stripped)], cwd=build_dir, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PS3 sprxlinker failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-2000:])
        assets_src = build_dir / 'disc' / 'ASSETS'
        if want_pkg:
            pkg_root = build_dir / 'pkg'
            usrdir = pkg_root / 'USRDIR'
            usrdir.mkdir(parents=True, exist_ok=True)
            eboot_bin = usrdir / 'EBOOT.BIN'
            result = subprocess.run(
                [str(make_self_npdrm), str(stripped), str(eboot_bin), content_id],
                cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode or not eboot_bin.is_file():
                raise ValueError('PS3 make_self_npdrm failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-2500:] +
                                 result.stdout.decode('utf-8', 'replace')[-1000:])
            if assets_src.is_dir():
                shutil.copytree(assets_src, usrdir / 'ASSETS')
            sfo_xml = build_dir / 'sfo.xml'
            clean_title = title.strip() or 'Macondo'
            sfo_xml.write_text(
                '<?xml version="1.0" ?>\n'
                '<sfo>\n'
                '\t<value name="APP_VER" type="string">01.00</value>\n'
                '\t<value name="ATTRIBUTE" type="integer">0</value>\n'
                '\t<value name="BOOTABLE" type="integer">1</value>\n'
                '\t<value name="CATEGORY" type="string">HG</value>\n'
                '\t<value name="LICENSE" type="string">Macondo Game Engine (GPL-2.0).</value>\n'
                '\t<value name="PARENTAL_LEVEL" type="integer">0</value>\n'
                '\t<value name="PS3_SYSTEM_VER" type="string">03.5500</value>\n'
                '\t<value name="RESOLUTION" type="integer">63</value>\n'
                '\t<value name="SOUND_FORMAT" type="integer">279</value>\n'
                f'\t<value name="TITLE" type="string">{escape(clean_title)}</value>\n'
                f'\t<value name="TITLE_ID" type="string">{title_id}</value>\n'
                '\t<value name="VERSION" type="string">01.00</value>\n'
                '</sfo>\n', encoding='utf-8')
            param_sfo = pkg_root / 'PARAM.SFO'
            result = subprocess.run(
                [str(sfo_tool), '-f', str(sfo_xml), str(param_sfo)],
                cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode or not param_sfo.is_file():
                raise ValueError('PS3 sfo creation failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-2000:] +
                                 result.stdout.decode('utf-8', 'replace')[-1000:])
            _write_ps3_icon_png(pkg_root / 'ICON0.PNG')
            built_pkg = build_dir / 'macondo.pkg'
            result = subprocess.run(
                [str(pkg_tool), f'--contentid={content_id}', str(pkg_root), str(built_pkg)],
                cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode or not built_pkg.is_file():
                raise ValueError('PS3 pkg creation failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-2500:] +
                                 result.stdout.decode('utf-8', 'replace')[-1000:])
            output_path.write_bytes(built_pkg.read_bytes())
            # RetroArch's RPCS3 libretro core boots SELF executables, not .pkg
            # packages. Write a sibling .self next to the package so the IDE can
            # launch the exported game directly without installing the .pkg.
            built_self = build_dir / 'macondo.self'
            result = subprocess.run([str(make_self), str(stripped), str(built_self)],
                                    cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode or not built_self.is_file():
                raise ValueError('PS3 make_self failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-2500:] +
                                 result.stdout.decode('utf-8', 'replace')[-1000:])
            output_path.with_suffix('.self').write_bytes(built_self.read_bytes())
            if assets_src.is_dir():
                out_assets = output_path.parent / 'ASSETS'
                if out_assets.exists():
                    shutil.rmtree(out_assets)
                shutil.copytree(assets_src, out_assets)
        else:
            built_self = build_dir / 'macondo.self'
            result = subprocess.run([str(make_self), str(stripped), str(built_self)],
                                    cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode or not built_self.is_file():
                raise ValueError('PS3 make_self failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-2500:] +
                                 result.stdout.decode('utf-8', 'replace')[-1000:])
            output_path.write_bytes(built_self.read_bytes())
            if assets_src.is_dir():
                out_assets = output_path.parent / 'ASSETS'
                if out_assets.exists():
                    shutil.rmtree(out_assets)
                shutil.copytree(assets_src, out_assets)
    return output_path


def build_ps3_self(output_self: Path, config=None, source_path: Path | None = None,
                   pcode_bytes: bytes | None = None) -> Path:
    """Build a native PS3 signed .self, or the legacy SCE FSELF PoC stub."""
    if source_path is not None and pcode_bytes is not None:
        return _build_ps3_native(output_self, config=config, source_path=source_path,
                                 pcode_bytes=pcode_bytes)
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
        return build_pokemini_min(output_path, config=config,
                                  source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'coco':
        return build_coco_ccc(output_path, config=config,
                              source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'x68000':
        return build_x68000_xdf(output_path, config=config, source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'amiga':
        return build_amiga_adf(output_path, config=config,
                               source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'ps3':
        return build_ps3_self(output_path, config=config,
                              source_path=source_path, pcode_bytes=pcode_bytes)
    raise ValueError(f'Unknown Phase 3 port: {port}')
