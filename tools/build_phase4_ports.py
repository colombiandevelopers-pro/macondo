#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 4 (Wave 4) exploratory PoC builders and packagers.

Covers:
  - xbox360 (PowerPC64 XEX2 container; optional xsdk/libxenon)
  - pc88    (Z80 compiled with z88dk +pc88 -subtype=disk -> .d88)
  - fmtowns (x86 compiled with DJGPP + IPL4/ISO9660 -> .iso)
  - cdi     (68000 assembled with naken_asm + Green Book Mode-2 Form-1 -> .cue/.bin)

No copyrighted BIOS or proprietary SDKs are used or distributed.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE4_PORTS = ('xbox360', 'pc88', 'fmtowns', 'cdi')


def _mingw_env() -> dict[str, str]:
    env = os.environ.copy()
    mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw_bin.is_dir():
        env['PATH'] = str(mingw_bin) + os.pathsep + env.get('PATH', '')
    return env


_XSDK_IMAGE_CACHE: dict[str, bool] = {}


def _xsdk_toolchain_root(config=None) -> Path | None:
    """Locate the local powerpc-xsdk-elf GCC prefix built by xsdk."""
    candidates: list[Path] = []
    for env_name in ('XSDK_TOOLCHAIN', 'MACONDO_XSDK_TOOLCHAIN'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None:
        try:
            value = config.path_value('xsdk', '')
            if value:
                candidates.append(Path(value))
        except Exception:
            pass
    candidates.append(ROOT / '.toolchain' / 'xsdk-gcc')
    for candidate in candidates:
        if (candidate / 'bin' / 'powerpc-xsdk-elf-gcc').is_file():
            return candidate
    return None


def _xsdk_source_root(config=None) -> Path | None:
    """Locate the xsdk checkout with headers, linker script, elf2xex and libxsdk.a."""
    candidates: list[Path] = []
    for env_name in ('XSDK_ROOT', 'MACONDO_XSDK_ROOT'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None:
        try:
            value = config.path_value('xsdk_root', '')
            if value:
                candidates.append(Path(value))
        except Exception:
            pass
    candidates.append(ROOT / '.toolchain' / 'xsdk')
    for candidate in candidates:
        if ((candidate / 'include' / 'xsdk' / 'gpu.h').is_file() and
                (candidate / 'build' / 'libxsdk.a').is_file() and
                (candidate / 'src' / 'xsdk.ld').is_file() and
                (candidate / 'tools' / 'elf2xex.py').is_file()):
            return candidate
    return None


def _xsdk_docker_image() -> str:
    return os.environ.get('MACONDO_XSDK_IMAGE', 'macondo-xsdk:local')


def _xsdk_docker_ready() -> bool:
    if os.name != 'nt':
        return True
    if shutil.which('docker') is None:
        return False
    image = _xsdk_docker_image()
    if image not in _XSDK_IMAGE_CACHE:
        try:
            result = subprocess.run(
                ['docker', 'image', 'inspect', image],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
            _XSDK_IMAGE_CACHE[image] = result.returncode == 0
        except Exception:
            _XSDK_IMAGE_CACHE[image] = False
    return _XSDK_IMAGE_CACHE[image]


def _xsdk_llvm_paths(config=None) -> tuple[Path, Path, Path] | None:
    """Locate native Windows clang.exe, ld.lld.exe and the xsdk-gcc libgcc dir."""
    if os.name != 'nt':
        return None
    if os.environ.get('MACONDO_XSDK_FORCE_DOCKER') == '1':
        return None
    candidates: list[Path] = []
    for env_name in ('MACONDO_XSDK_LLVM', 'XSDK_LLVM'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None:
        for key in ('xsdk_llvm', 'llvm'):
            try:
                value = config.path_value(key, '')
                if value:
                    candidates.append(Path(value))
            except Exception:
                pass
    candidates.append(ROOT / '.toolchain' / 'next' / 'llvm')
    toolchain = _xsdk_toolchain_root(config)
    if toolchain is None:
        return None
    gcc_lib_root = toolchain / 'lib' / 'gcc' / 'powerpc-xsdk-elf'
    gcc_lib_dirs = sorted(gcc_lib_root.glob('*')) if gcc_lib_root.is_dir() else []
    gcc_lib_dir = next((d for d in reversed(gcc_lib_dirs) if (d / 'libgcc.a').is_file()), None)
    if gcc_lib_dir is None:
        return None
    for candidate in candidates:
        clang = candidate / 'bin' / 'clang.exe'
        lld = candidate / 'bin' / 'ld.lld.exe'
        if clang.is_file() and lld.is_file():
            return clang, lld, gcc_lib_dir
    return None


def _xbox360_ready(config=None) -> bool:
    """Whether the local xsdk toolchain is usable (native Windows LLVM or Docker)."""
    if _xsdk_toolchain_root(config) is None or _xsdk_source_root(config) is None:
        return False
    if os.name == 'nt' and _xsdk_llvm_paths(config) is not None:
        return True
    return _xsdk_docker_ready()


def build_xbox360_xex(output_xex: Path, config=None, source_path: Path | None = None,
                      pcode_bytes: bytes | None = None) -> Path:
    """Build the native AOT Xbox 360 game as an xsdk PowerPC XEX2 title."""
    import hashlib
    import json
    import shlex
    from build_port import Config
    from native_aot import HIGH_RES_ENTITY_CAPS, generate, feature_defines, parse_pcode, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header

    if source_path is None or pcode_bytes is None:
        raise ValueError('Xbox 360 native AOT build requires source and compiled P-code')
    output_xex = Path(output_xex).resolve()
    output_xex.parent.mkdir(parents=True, exist_ok=True)
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')

    toolchain = _xsdk_toolchain_root(config)
    xsdk = _xsdk_source_root(config)
    if toolchain is None or xsdk is None:
        raise ValueError(
            'Missing xsdk Xbox 360 toolchain (expected .toolchain/xsdk-gcc with '
            'bin/powerpc-xsdk-elf-gcc and .toolchain/xsdk with build/libxsdk.a; '
            'set XSDK_TOOLCHAIN/XSDK_ROOT)')
    llvm_paths = _xsdk_llvm_paths(config) if os.name == 'nt' else None
    use_native_llvm = llvm_paths is not None
    if os.name == 'nt' and not use_native_llvm and not _xsdk_docker_ready():
        raise ValueError(
            f'Missing native Windows LLVM (.toolchain/next/llvm) and Docker image '
            f'{_xsdk_docker_image()!r} for Xbox 360 builds')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    entities = HIGH_RES_ENTITY_CAPS['xbox360']
    code, program, translator = generate(pcode_bytes, 'xbox360', caps, entities,
                                         max_array_cells=4096)
    entities = translator.entity_slots
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
    if cells > 4096:
        raise ValueError(f'Xbox 360 array cell budget exceeded: {cells}')

    (ROOT / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-x360-', dir=ROOT / 'build') as temporary:
        build_dir = Path(temporary).resolve()
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            f'#define MACO_MAX_ENTITIES {entities}\n'
            '#define MACO_VIEW_W 320\n'
            '#define MACO_VIEW_H 240\n'
            '#define MACO_CAM_Y 0\n'
            f'#define MACONDO_ARRAY_CELLS {cells}\n'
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
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        game_name = (source_path.parent.name if source_path.stem.lower() == 'main'
                     else source_path.stem)
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '"\\' else '_'
                        for c in game_name.upper())[:16].strip() or 'MACONDO XBOX360'
        title_id = 0x4D410000 | (save_id & 0xFFFF)
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title[:16]}"\n', encoding='ascii')
        write_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'xbox360',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/xbox360'
        sources = [
            build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
            common / 'raster.c', common / 'text.c', common / 'audio.c', common / 'video.c', common / 'save.c',
            common / 'assets_mac.c',
            port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
            port_dir / 'plat_xbox360.c',
        ]
        use_docker = os.name == 'nt'

        def mapped(path: Path) -> str:
            if not use_docker:
                return str(path)
            return '/repo/' + Path(path).resolve().relative_to(ROOT).as_posix()

        cc = mapped(toolchain / 'bin' / 'powerpc-xsdk-elf-gcc')
        linker_script = mapped(xsdk / 'src' / 'xsdk.ld')
        libxsdk = mapped(xsdk / 'build' / 'libxsdk.a')
        elf2xex = mapped(xsdk / 'tools' / 'elf2xex.py')
        include_dirs = [build_dir, port_dir, native, common, xsdk / 'include']
        flags = [
            '-mcpu=cell', '-fno-pic', '-O2', '-std=gnu17', '-Wall', '-Wextra',
            '-fno-strict-aliasing',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_XBOX360', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
            '-DMACONDO_CONSOLE_PCM=1', '-DMACONDO_HAS_VIDEO', '-DMACONDO_DISABLE_PERSISTENCE',
            '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=55',
            *['-I' + mapped(path) for path in include_dirs],
        ]
        compile_steps = []
        compile_objects = []
        for index, source in enumerate(sources):
            obj = build_dir / f'x360-{index}.o'
            compile_objects.append(mapped(obj))
            compile_steps.append((
                f'CC {source.name}',
                [cc, *flags, '-c', mapped(source), '-o', mapped(obj)],
            ))
        raw_elf = build_dir / 'macondo.elf'
        xex_file = build_dir / 'macondo.xex'

        if use_native_llvm:
            clang, lld, gcc_lib_dir = llvm_paths
            compat_h = build_dir / 'xsdk_llvm_compat.h'
            compat_h.write_text(
                '#pragma once\n'
                '/* Suppress variadic xsdk_log_write calls from clang PPC32 objects\n'
                ' * against libxsdk.a compiled with GCC -mcall-xsdk varargs ABI. */\n'
                '#include "xsdk/log.h"\n'
                '#define xsdk_log_write(...) ((void)0)\n',
                encoding='ascii')
            xsdk_lib_dir = toolchain / 'powerpc-xsdk-elf' / 'lib'
            xsdk_inc_dir = toolchain / 'powerpc-xsdk-elf' / 'include'
            gcc_inc_dir = gcc_lib_dir / 'include'
            llvm_flags = [
                '--target=powerpc-unknown-elf', '-mcpu=970', '-m32', '-mbig-endian',
                '-fno-pic', '-fno-optimize-sibling-calls',
                '-fno-vectorize', '-fno-slp-vectorize',
                '-std=gnu17', '-Wall', '-Wextra', '-fno-strict-aliasing',
                '-ffreestanding', '-nostdinc',
                '-isystem', str(gcc_inc_dir),
                '-isystem', str(xsdk_inc_dir),
                '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_XBOX360', '-DMACONDO_CONSOLE_SAVE',
                '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
                '-DMACONDO_CONSOLE_PCM=1', '-DMACONDO_HAS_VIDEO', '-DMACONDO_DISABLE_PERSISTENCE',
                '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=55',
                '-include', str(compat_h),
                *['-I' + str(path) for path in include_dirs],
            ]
            # Keep backend.c and runtime sources at -O2 (clang -O0 on backend.c
            # passes a null front buffer to VdSwap in Xenia), while compiling
            # common/video.c and common/raster.c at -O0 to avoid LLVM PPC mcrf
            # emissions (unimplemented in Xenia) and the pl_mpeg -O1+ crash.
            llvm_objs = []
            for index, source in enumerate(sources):
                obj = build_dir / f'x360-{index}.o'
                llvm_objs.append(str(obj))
                opt_flag = (
                    '-O0' if source.parent == common and source.name in ('video.c', 'raster.c')
                    else '-O2'
                )
                result = subprocess.run(
                    [str(clang), *llvm_flags, opt_flag, '-c', str(source), '-o', str(obj)],
                    cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    raise ValueError(
                        f'Xbox 360 CC {source.name} failed:\n' +
                        result.stderr.decode('utf-8', 'replace')[-5000:] +
                        result.stdout.decode('utf-8', 'replace')[-2000:])
            llvm_link = [
                str(lld), '-static', '-T', str(xsdk / 'src' / 'xsdk.ld'),
                *llvm_objs, '-o', str(raw_elf),
                '-L', str(xsdk_lib_dir), '-L', str(gcc_lib_dir),
                '--start-group', '-lstdc++', str(xsdk / 'build' / 'libxsdk.a'),
                '-lc', '-lm', '-lgcc', '--end-group',
            ]
            llvm_pack = [
                sys.executable, str(xsdk / 'tools' / 'elf2xex.py'),
                '--title-id', f'0x{title_id:08X}', '--title-name', title,
                str(raw_elf), str(xex_file),
            ]
            for label, command in (('link', llvm_link), ('elf2xex', llvm_pack)):
                result = subprocess.run(
                    command, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    raise ValueError(
                        f'Xbox 360 {label} failed:\n' +
                        result.stderr.decode('utf-8', 'replace')[-5000:] +
                        result.stdout.decode('utf-8', 'replace')[-2000:])
        else:
            use_docker = os.name == 'nt'
            link_cmd = [
                cc, '-mcpu=cell', '-fno-pic', '-static', '-nostdlib',
                '-T', linker_script, *compile_objects, '-o', mapped(raw_elf),
                '-Wl,--start-group', '-lstdc++', libxsdk, '-lc', '-lm', '-lgcc',
                '-Wl,--end-group',
            ]
            pack_cmd = [
                ('python3' if use_docker else sys.executable), elf2xex,
                '--title-id', f'0x{title_id:08X}', '--title-name', title,
                mapped(raw_elf), mapped(xex_file),
            ]

            if use_docker:
                script_lines = ['set -e', f'cd {shlex.quote(mapped(build_dir))}']
                for label, command in compile_steps:
                    script_lines.append(f'echo {shlex.quote(label)}')
                    script_lines.append(shlex.join(command))
                script_lines.append("echo 'LD macondo.elf'")
                script_lines.append(shlex.join(link_cmd))
                script_lines.append("echo 'XEX macondo.xex'")
                script_lines.append(shlex.join(pack_cmd))
                script = '\n'.join(script_lines)
                result = subprocess.run(
                    ['docker', 'run', '--rm', '-v', f'{ROOT}:/repo', '-w', '/repo',
                     _xsdk_docker_image(), 'sh', '-c', script],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    detail = (result.stderr.decode('utf-8', 'replace') + '\n' +
                              result.stdout.decode('utf-8', 'replace'))[-6000:]
                    raise ValueError('Xbox 360 build failed:\n' + detail)
            else:
                for label, command in compile_steps:
                    result = subprocess.run(command, cwd=build_dir, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE)
                    if result.returncode:
                        raise ValueError(f'Xbox 360 {label} failed:\n' +
                                         result.stderr.decode('utf-8', 'replace')[-5000:] +
                                         result.stdout.decode('utf-8', 'replace')[-2000:])
                for label, command in (('link', link_cmd), ('elf2xex', pack_cmd)):
                    result = subprocess.run(command, cwd=build_dir, stdout=subprocess.PIPE,
                                            stderr=subprocess.PIPE)
                    if result.returncode:
                        raise ValueError(f'Xbox 360 {label} failed:\n' +
                                         result.stderr.decode('utf-8', 'replace')[-5000:] +
                                         result.stdout.decode('utf-8', 'replace')[-2000:])
        if not xex_file.is_file():
            raise ValueError('Xbox 360 build completed without producing macondo.xex')
        from xbox_iso import create_xiso, XisoError
        from mac_archive import pack_dir_to_mac
        stage = build_dir / 'iso-stage'
        stage.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(xex_file, stage / 'default.xex')
        assets_src = build_dir / 'disc' / 'ASSETS'
        if assets_src.is_dir():
            pack_dir_to_mac(assets_src, stage / 'xbox360.mac')
        iso_out = output_xex if output_xex.suffix.lower() == '.iso' else output_xex.with_suffix('.iso')
        if output_xex.suffix.lower() == '.iso':
            create_xiso(config, stage, iso_out, marker='default.xex')
        else:
            if xex_file.resolve() != output_xex:
                shutil.copyfile(xex_file, output_xex)
            if assets_src.is_dir():
                pack_dir_to_mac(assets_src, output_xex.parent / 'xbox360.mac')
            try:
                create_xiso(config, stage, iso_out, marker='default.xex')
            except XisoError as error:
                print(f'Note: Xbox 360 xISO not created ({error}). '
                      'Run tools/setup_next_ports.py to build extract-xiso.', file=sys.stderr)
    return output_xex


def _pc88_d88_sector_pos(d88: bytearray, lba: int) -> int:
    """Locate the 256-byte sector payload offset in a z88dk PC-88 .d88 image."""
    track_idx, sec_num = divmod(lba, 16)
    want_r = sec_num + 1
    if track_idx >= 164:
        raise ValueError(f'PC-88 D88 track index out of range: {track_idx}')
    trk_off = struct.unpack_from('<I', d88, 0x20 + track_idx * 4)[0]
    if trk_off == 0 or trk_off >= len(d88):
        raise ValueError(f'PC-88 D88 track {track_idx} is missing')
    pos = trk_off
    for _ in range(64):
        if pos + 16 > len(d88):
            break
        _, _, r, _, num_sec = struct.unpack_from('<BBBBH', d88, pos)
        data_size = struct.unpack_from('<H', d88, pos + 14)[0]
        if r == want_r:
            if data_size != 256:
                raise ValueError(f'PC-88 D88 sector {track_idx}:{want_r} size is {data_size}, expected 256')
            return pos + 16
        pos += 16 + data_size
        if num_sec == 0:
            break
    raise ValueError(f'PC-88 D88 sector {track_idx}:{want_r} not found')


def _pc88_compile_variant(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                          zcc: Path, env: dict[str, str], external_assets: bool = False):
    import hashlib
    import json
    import re
    from native_aot import generate, parse_pcode, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    parse_pcode(pcode_bytes)
    code, _, translator = generate(pcode_bytes, 'pc88', caps, 32, max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('PC-88 native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 640\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n' +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_SAVE_NGH 0x{(save_id & 0x7fff) | 0x8000:04x}\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'pc88',
                               native_maps=True, external_assets=external_assets)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    gfx_blob = tones_blob = b''
    if external_assets:
        cd_dir = build_dir / 'cd'
        gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
        tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
        tones_aligned = (len(tones_blob) + 15) & ~15
        if tones_aligned > 0x3000:
            raise ValueError(f'PC-88 TONES.BIN ({len(tones_blob)} B) exceeds the 12 KiB hidden RAM window')
        gfx_ram_base = 0xC000 + tones_aligned
        gfx_ram_bytes = min(len(gfx_blob), 0xF000 - gfx_ram_base)
        (build_dir / 'pc88_spill_info.h').write_text(
            '#pragma once\n'
            '#define PC88_TONES_RAM_BASE 0xC000u\n'
            f'#define PC88_TONES_MAX_BYTES {max(16, tones_aligned)}u\n'
            f'#define PC88_GFX_RAM_BASE 0x{gfx_ram_base:04X}u\n'
            f'#define PC88_GFX_RAM_BYTES {gfx_ram_bytes}u\n',
            encoding='ascii')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/pc88'
    sources = [
        build_dir / 'game_aot.c',
        build_dir / 'game_console_assets.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        port_dir / 'backend.c',
        port_dir / 'audio.c',
        port_dir / 'storage.c',
    ]
    zcc_args = [
        str(zcc), '+pc88', '-subtype=disk', '-vn', '-O2', '-compiler=sdcc',
        '-SO3', '--max-allocs-per-node25000', '-create-app', '-m',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PC88', '-DMACONDO_CONSOLE_SAVE',
        *(['-DMACONDO_DISC_EXTERNAL_ASSETS'] if external_assets else []),
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=56',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(native), '-I' + str(common),
        '-o', str(build_dir / 'maco_pc88'),
        *[str(source) for source in sources],
    ]
    result = subprocess.run(zcc_args, cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('PC-88 zcc build failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-8000:] +
                         result.stdout.decode('utf-8', 'replace')[-4000:])
    d88_file = build_dir / 'maco_pc88.d88'
    if not d88_file.is_file():
        raise ValueError(f'z88dk did not produce {d88_file.name}')
    bss_end = 0
    data_end = 0
    map_file = build_dir / 'maco_pc88.map'
    if map_file.is_file():
        map_text = map_file.read_text(errors='replace')
        match = re.search(r'__BSS_END_tail\s*=\s*\$([0-9A-Fa-f]+)', map_text)
        if match:
            bss_end = int(match.group(1), 16)
        match = re.search(r'__DATA_END_tail\s*=\s*\$([0-9A-Fa-f]+)', map_text)
        if match:
            data_end = int(match.group(1), 16)
    return d88_file, bss_end, data_end, gfx_blob, tones_blob


def build_pc88_d88(output_d88: Path, source_path: Path | None = None,
                   pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native PC-88 AOT game as a bootable .d88 floppy image."""
    from build_port import Config

    output_d88 = Path(output_d88).resolve()
    output_d88.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('pc88 build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')

    z88dk_dir = config.path_value('z88dk', '') if config is not None else None
    if z88dk_dir is None or not str(z88dk_dir):
        z88dk_dir = ROOT / '.toolchain' / 'z88dk' / 'z88dk'
    z88dk_dir = Path(z88dk_dir)
    ext = '.exe' if os.name == 'nt' else ''
    zcc = z88dk_dir / 'bin' / f'zcc{ext}'
    if not zcc.is_file():
        raise ValueError(f'Missing z88dk zcc for PC-88: {zcc}')

    env = os.environ.copy()
    env['ZCCCFG'] = str(z88dk_dir / 'lib' / 'config') + os.sep
    env['PATH'] = str(z88dk_dir / 'bin') + os.pathsep + env.get('PATH', '')

    with tempfile.TemporaryDirectory(prefix='.maco-pc88-', dir=output_d88.parent) as temporary:
        build_dir = Path(temporary)
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        normal_res = None
        if not force_spill:
            normal_res = _pc88_compile_variant(build_dir, source_path, pcode_bytes, zcc, env, external_assets=False)
            if normal_res[1] >= 0xB800:
                spill = True
        if not spill:
            shutil.copyfile(normal_res[0], output_d88)
            return output_d88

        print('[PC-88] Game exceeds 46 KiB low-RAM budget; switching automatically to hidden-RAM/D88 disk spillover.')
        spill_dir = build_dir / 'spill'
        spill_dir.mkdir(parents=True, exist_ok=True)
        d88_file, bss_end, data_end, gfx_blob, tones_blob = _pc88_compile_variant(
            spill_dir, source_path, pcode_bytes, zcc, env, external_assets=True)
        if bss_end >= 0xB800:
            raise ValueError(f'PC-88 spilled payload/BSS ends at 0x{bss_end:04x}, too close to the 0xC000 stack')
        d88 = bytearray(d88_file.read_bytes())
        # bootstrap.asm loads ((__DATA_END_tail) / 256) + 1 sectors starting at LBA 1 (T0 S2).
        code_sectors = (data_end // 256) + 1 if data_end else 180
        tones_lba = 1 + code_sectors
        tones_secs = (len(tones_blob) + 255) // 256
        gfx_lba = tones_lba + tones_secs
        gfx_secs = (len(gfx_blob) + 255) // 256
        if gfx_lba + gfx_secs > 40 * 2 * 16:
            raise ValueError('PC-88 spilled payload + assets exceed the 320 KiB 2D floppy capacity')

        # Patch pc88_disk_desc[2..3] = (tones_lba, gfx_lba) inside the concatenated code stream.
        code_stream = bytearray()
        sec_offsets = []
        for i in range(code_sectors):
            off = _pc88_d88_sector_pos(d88, 1 + i)
            sec_offsets.append(off)
            code_stream.extend(d88[off:off + 256])
        marker = struct.pack('<HH', 0xCAFE, 0x8801)
        mpos = code_stream.find(marker)
        if mpos < 0 or mpos + 8 > len(code_stream):
            raise ValueError('PC-88 spillover descriptor marker not found in linked binary')
        struct.pack_into('<HH', code_stream, mpos + 4, tones_lba, gfx_lba)
        for i, off in enumerate(sec_offsets):
            d88[off:off + 256] = code_stream[i * 256:(i + 1) * 256]

        # Write TONES.BIN and GRAPHICS.BIN into the trailing D88 sectors.
        for s in range(tones_secs):
            chunk = tones_blob[s * 256:(s + 1) * 256].ljust(256, b'\x00')
            off = _pc88_d88_sector_pos(d88, tones_lba + s)
            d88[off:off + 256] = chunk
        for s in range(gfx_secs):
            chunk = gfx_blob[s * 256:(s + 1) * 256].ljust(256, b'\x00')
            off = _pc88_d88_sector_pos(d88, gfx_lba + s)
            d88[off:off + 256] = chunk

        output_d88.write_bytes(bytes(d88))
        print(f'[PC-88] Spilled D88: code {data_end:,} B (BSS end 0x{bss_end:04x}) + '
              f'TONES.BIN {len(tones_blob):,} B (@LBA {tones_lba}) + '
              f'GRAPHICS.BIN {len(gfx_blob):,} B (@LBA {gfx_lba})')
    return output_d88


def _iso9660_find_file(iso_path: Path, wanted: str, sector: int = 2048) -> tuple[int, int]:
    """Return (lba, size) for a file in the root directory of an ISO9660 image."""
    data = iso_path.read_bytes()
    pvd = 16 * sector
    if data[pvd + 1:pvd + 6] != b'CD001':
        raise ValueError('FM Towns ISO is missing the ISO9660 primary volume descriptor')
    root_lba = struct.unpack_from('<I', data, pvd + 156 + 2)[0]
    root_size = struct.unpack_from('<I', data, pvd + 156 + 10)[0]
    base = root_lba * sector
    pos = 0
    while pos < root_size:
        length = data[base + pos]
        if length == 0:
            pos = ((pos // sector) + 1) * sector
            continue
        name_len = data[base + pos + 32]
        name = data[base + pos + 33:base + pos + 33 + name_len].decode('ascii', 'replace')
        lba = struct.unpack_from('<I', data, base + pos + 2)[0]
        size = struct.unpack_from('<I', data, base + pos + 10)[0]
        if name.split(';')[0].upper() == wanted.upper():
            return lba, size
        pos += length
    raise ValueError(f'FM Towns ISO does not contain {wanted}')


def _lba_to_bcd_msf(lba: int) -> tuple[int, int, int]:
    frames = lba + 150
    minute = frames // (60 * 75)
    second = (frames // 75) % 60
    frame = frames % 75
    def bcd(value: int) -> int:
        return ((value // 10) << 4) | (value % 10)
    return bcd(minute), bcd(second), bcd(frame)


def build_fmtowns_iso(output_iso: Path, source_path: Path | None = None,
                      pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native FM Towns AOT game as a self-booting IPL4 ISO9660 image."""
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header

    output_iso = Path(output_iso).resolve()
    output_iso.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('fmtowns build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')

    djgpp_dir = config.path_value('djgpp', '') if config is not None else ''
    if not djgpp_dir or not Path(djgpp_dir).is_dir():
        djgpp_dir = ROOT / '.toolchain' / 'djgpp' / 'djgpp'
    djgpp_dir = Path(djgpp_dir)
    suffix = '.exe' if os.name == 'nt' else ''
    gcc = djgpp_dir / 'bin' / f'i586-pc-msdosdjgpp-gcc{suffix}'
    ld = djgpp_dir / 'bin' / f'i586-pc-msdosdjgpp-ld{suffix}'
    objcopy = djgpp_dir / 'bin' / f'i586-pc-msdosdjgpp-objcopy{suffix}'
    for tool, label in ((gcc, 'DJGPP gcc'), (ld, 'DJGPP ld'), (objcopy, 'DJGPP objcopy')):
        if not tool.is_file():
            raise ValueError(f'Missing {label} for FM Towns: {tool}')
    nasm = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin' / f'nasm{suffix}'
    if not nasm.is_file():
        raise ValueError(f'Missing nasm for FM Towns: {nasm}')
    xorriso = Path(config.path_value('xorrisofs',
                    '.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe'))
    if not xorriso.is_file():
        candidate = Path(str(xorriso) + '.exe')
        if candidate.is_file():
            xorriso = candidate
    if not xorriso.is_file():
        raise ValueError(f'Missing xorrisofs for FM Towns: {xorriso}')

    env = os.environ.copy()
    env['PATH'] = str(djgpp_dir / 'bin') + os.pathsep + env.get('PATH', '')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    with tempfile.TemporaryDirectory(prefix='.maco-fmtowns-', dir=output_iso.parent) as temporary:
        build_dir = Path(temporary)
        program = parse_pcode(pcode_bytes)
        code, program, translator = generate(pcode_bytes, 'fmtowns', caps, 32,
                                             max_array_cells=512)
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            '#define MACO_MAX_ENTITIES 32\n'
            '#define MACO_VIEW_W 320\n'
            '#define MACO_VIEW_H 240\n'
            '#define MACO_CAM_Y 0\n'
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
        import hashlib
        import json
        try:
            namespace = source_path.resolve().relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                        for c in source_path.stem.upper())[:16].ljust(16)
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_SAVE_NGH 0x{(save_id & 0x7fff) | 0x8000:04x}\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
        write_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'fmtowns', native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/fmtowns'
        flags = ['-m32', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
                 '-ffunction-sections', '-fdata-sections', '-fno-stack-protector',
                 '-fno-pic', '-fno-pie', '-fno-asynchronous-unwind-tables',
                 '-Wall', '-Wextra',
                 '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_FMTOWNS', '-DMACONDO_CONSOLE_SAVE',
                 '-DMACONDO_NO_MODE7_MIPS',
                 '-DMACONDO_DISC_EXTERNAL_ASSETS',
                 '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
                 '-DVIDEO_STATIC_MAX_W=240u', '-DVIDEO_STATIC_MAX_H=180u',
                 '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=32768u',
                 '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
                 '-DMACONDO_TARGET_PORT=57',
                 '-I' + str(common / 'freestanding'), '-I' + str(build_dir),
                 '-I' + str(native), '-I' + str(common), '-I' + str(port_dir)]
        sources = [
            port_dir / 'startup.c',
            build_dir / 'game_aot.c',
            native / 'maco_core.c',
            native / 'plat_console.c',
            port_dir / 'backend.c',
            port_dir / 'audio.c',
            port_dir / 'storage.c',
            common / 'raster.c',
            common / 'video.c',
            common / 'save.c',
            common / 'freestanding/memory.c',
        ]
        objects = []
        for index, source in enumerate(sources):
            obj = build_dir / f'fmt-{index}.o'
            src_flags = [*flags, '-O3'] if source.name in ('video.c', 'audio.c', 'backend.c') else flags
            c_res = subprocess.run([str(gcc), *src_flags, '-c', str(source), '-o', str(obj)],
                                   cwd=build_dir, env=env,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if c_res.returncode:
                raise ValueError(f'FM Towns compile failed for {source.name}:\n' +
                                 c_res.stderr.decode('utf-8', 'replace') +
                                 c_res.stdout.decode('utf-8', 'replace'))
            objects.append(obj)
        elf = build_dir / 'payload.elf'
        libgcc = subprocess.check_output([str(gcc), '-m32', '-print-libgcc-file-name'],
                                         cwd=build_dir, env=env, text=True).strip()
        link_cmd = [str(ld), '-T', str(port_dir / 'link.ld'), '-o', str(elf), *map(str, objects)]
        if libgcc and Path(libgcc).is_file():
            link_cmd.append(libgcc)
        link_result = subprocess.run(link_cmd,
                       cwd=build_dir, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if link_result.returncode:
            raise ValueError('FM Towns link failed:\n' + link_result.stderr.decode('utf-8', 'replace') + link_result.stdout.decode('utf-8', 'replace'))
        payload_path = build_dir / 'PAYLOAD.BIN'
        subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(payload_path)],
                       cwd=build_dir, env=env, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        payload = payload_path.read_bytes()
        if not payload:
            raise ValueError('FM Towns payload is empty')
        bss_start = 0x00100000 + ((len(payload) + 3) & ~3)
        bss_end = 0x001F0000
        if bss_start > bss_end:
            raise ValueError(f'FM Towns payload is too large ({len(payload)} bytes)')

        iso = build_dir / 'game.iso'
        iso_files = ['PAYLOAD.BIN']
        cd_dir = build_dir / 'cd'
        if cd_dir.is_dir():
            for af in sorted(p for p in cd_dir.iterdir() if p.is_file()):
                shutil.copy2(af, build_dir / af.name)
                if af.name not in iso_files:
                    iso_files.append(af.name)
        subprocess.run([str(xorriso), '--norock', '-iso-level', '1', '-pad', '-N',
                        '-V', 'MACONDO', '-o', str(iso), *iso_files],
                       cwd=build_dir, env=env, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        payload_lba, payload_size = _iso9660_find_file(iso, 'PAYLOAD.BIN')
        if payload_size < len(payload):
            raise ValueError('FM Towns ISO payload is truncated')
        sectors = (len(payload) + 2047) // 2048
        end_lba = payload_lba + sectors - 1
        msf_start = _lba_to_bcd_msf(payload_lba)
        msf_end = _lba_to_bcd_msf(end_lba)
        boot_bin = build_dir / 'boot.bin'
        subprocess.run([
            str(nasm), '-f', 'bin', '-o', str(boot_bin), str(port_dir / 'boot.asm'),
            f'-DMSF0=0x{msf_start[0]:02x}', f'-DMSF1=0x{msf_start[1]:02x}', f'-DMSF2=0x{msf_start[2]:02x}',
            f'-DMSF3=0x{msf_end[0]:02x}', f'-DMSF4=0x{msf_end[1]:02x}', f'-DMSF5=0x{msf_end[2]:02x}',
            f'-DPAYLOAD_SECTORS={sectors}',
            f'-DBSS_START=0x{bss_start:08x}', f'-DBSS_END=0x{bss_end:08x}',
            '-DPAYLOAD_ENTRY=0x00100000',
        ], cwd=build_dir, env=env, check=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        boot = boot_bin.read_bytes()
        if len(boot) > 8192:
            raise ValueError(f'FM Towns IPL4 loader exceeds 8 KiB ({len(boot)} bytes)')
        image = bytearray(iso.read_bytes())
        image[:8192] = boot.ljust(8192, b'\0')
        output_iso.write_bytes(bytes(image))
    return output_iso

def _bcd(n: int) -> int:
    return ((n // 10) << 4) | (n % 10)


def _mode2_form1_sector(lba: int, user_data: bytes) -> bytes:
    """Wrap 2048 bytes of user data in a 2352-byte CD-i Mode-2 Form-1 raw sector."""
    sec = bytearray(2352)
    # Sync (12 bytes)
    sec[0:12] = b'\x00' + b'\xFF' * 10 + b'\x00'
    # MSF header (LBA + 150 frames pregap)
    total_frames = lba + 150
    minutes = total_frames // (60 * 75)
    seconds = (total_frames // 75) % 60
    frames = total_frames % 75
    sec[12:16] = bytes([_bcd(minutes), _bcd(seconds), _bcd(frames), 0x02])  # Mode 2
    # Subheader (8 bytes, duplicated): file=0, channel=0, submode=0x08 (Data), coding=0
    sub = bytes([0x00, 0x00, 0x08, 0x00])
    sec[16:24] = sub + sub
    sec[24:24 + 2048] = user_data[:2048].ljust(2048, b'\x00')
    return bytes(sec)


def _cdi_sdk_path(config=None) -> Path | None:
    """Locate the external TwBurn CD-i SDK (xcc/l68/fixmod + CD-i libs)."""
    candidates = []
    for key in ('MACONDO_CDI_SDK',):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('cdi_sdk', '')
        if value:
            candidates.append(value)
    candidates.append(ROOT / '.toolchain' / 'cdi-sdk')
    for root in candidates:
        if not root:
            continue
        root = Path(root)
        if ((root / 'DOS/BIN/xcc.exe').is_file() and
                (root / 'DOS/BIN/l68.exe').is_file() and
                (root / 'DOS/BIN/fixmod.exe').is_file() and
                (root / 'TOOLS/Master/VCDMASTR.EXE').is_file() and
                (root / 'OS9/CDI/LIB/CDI.L').is_file()):
            return root
    return None


def _cdi_master_path(config=None) -> Path | None:
    """Locate the native CD-i Green Book master (Python replacement for VCDMASTR)."""
    candidates = []
    value = os.environ.get('MACONDO_CDI_MASTER')
    if value:
        candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('cdi_master', '')
        if value:
            candidates.append(Path(value))
    candidates.append(ROOT / 'tools' / 'cdi-native-master' / 'cdi_master.py')
    for root in candidates:
        if root and Path(root).is_file():
            return Path(root)
    return None


def _build_cdi_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                       config) -> Path:
    """Compile the native AOT game as a CD-RTOS OS-9 module and master a disc."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_phase5_ports import _c90_plat_console
    sdk = _cdi_sdk_path(config)
    master = _cdi_master_path(config)
    if sdk is None:
        raise ValueError('Missing CD-i SDK (TwBurn cdi-sdk) in .toolchain/cdi-sdk '
                         'or MACONDO_CDI_SDK')
    if master is None:
        raise ValueError('Missing native CD-i master in tools/cdi-native-master '
                         'or MACONDO_CDI_MASTER')
    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'cdi', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('CD-i native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    hw_defs_cdi = (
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
        '#define MACO_VIEW_H 240\n'
        '#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        hw_defs_cdi +
        feature_defines(translator),
        encoding='ascii')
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
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'cdi',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/cdi'
    plat_c90 = build_dir / 'plat_console.c'
    plat_c90.write_text(_c90_plat_console(
        (native / 'plat_console.c').read_text(encoding='utf-8')), encoding='utf-8')
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', plat_c90,
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        port_dir / 'plat_cdi.c',
    ]
    env = os.environ.copy()
    env['MWOS'] = str(sdk)
    env['PATH'] = str(sdk / 'DOS/BIN') + os.pathsep + env.get('PATH', '')
    defs = sdk / 'OS9/CDI/DEFS'
    search = [build_dir, port_dir, port_dir / 'compat', native, common, defs]
    search_args = []
    for folder in search:
        search_args += ['-v=' + str(folder)]
    xcc = str(sdk / 'DOS/BIN/xcc.exe')
    objects = []
    for source in sources:
        obj = build_dir / (source.stem + '.r')
        cmd = [xcc, str(source), '-eas=.', '-tp=68K', '-r', '-o=7', '-t=10',
               '-dMACONDO_NATIVE_AOT=1', '-dMACONDO_NATIVE_CDI=1',
               '-dMACONDO_DISC_EXTERNAL_ASSETS=1',
               '-dMACONDO_CONSOLE_SAVE=1', '-dMACONDO_DISABLE_PERSISTENCE=1',
               '-dMACONDO_DISABLE_FILE_PCODE=1', '-dMACONDO_TARGET_PORT=58',
               *search_args]
        result = subprocess.run(cmd, cwd=build_dir, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode or not obj.is_file():
            raise ValueError('CD-i compile failed for ' + source.name + ':\n' +
                             result.stderr.decode('utf-8', 'replace') +
                             result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)

    (build_dir / 'BUILD').mkdir(exist_ok=True)
    (build_dir / 'DISK').mkdir(exist_ok=True)
    for name in ('COPYRGHT.TXT', 'ABSTRACT.TXT', 'BIBLIOGR.TXT', 'MESSAGE.TXT'):
        (build_dir / 'BUILD' / name).write_text('Macondo Game Engine\n', encoding='ascii')
    launch = build_dir / 'BUILD' / 'MACONDO'
    libs = ['CDI.L', 'CDISYS.L', 'CLIB.L', 'CIO.L', 'MATH.L', 'SYS.L', 'USR.L']
    link = [
        str(sdk / 'DOS/BIN/l68.exe'), '-a', '-n=macondo',
        '-o=BUILD\\MACONDO',
        str(sdk / 'OS9/CDI/LIB/CSTART.R'),
        *[str(o) for o in objects],
    ]
    for lib in libs:
        link.append('-l=' + str(sdk / 'OS9/CDI/LIB' / lib))
    link.append('-l=' + str(sdk / 'OS9/68000/LIB/os_csl.l'))
    result = subprocess.run(link, cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not launch.is_file():
        raise ValueError('CD-i link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    result = subprocess.run([str(sdk / 'DOS/BIN/fixmod.exe'), '-uo=0.0', 'BUILD\\MACONDO'],
                            cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('CD-i fixmod failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    build_cd = build_dir / 'build.cd'
    extra_defs = []
    extra_entries = []
    cd_dir = build_dir / 'cd'
    if cd_dir.is_dir():
        for af in sorted(p for p in cd_dir.iterdir() if p.is_file() and p.stat().st_size > 0):
            shutil.copy2(af, build_dir / 'BUILD' / af.name)
            sym = 'Asset_' + af.name.replace('.', '_')
            extra_defs.append(f'\tfile\t{sym}\tfrom "BUILD/{af.name}"\n')
            extra_entries.append(f'\t"{af.name}"\towner 0.0 protection 0x111\tfrom\t{sym}\n')
    build_cd.write_text('''options: -s

define
\talbum\t\t"Macondo"
\tpublisher\t"Macondo"
\tpreparer\t"Macondo"

\tvolume\t"Macondo"\tin\t"DISK/MACONDO.CDI"

\tcopyright\tfile\tCopyright\tfrom "BUILD/COPYRGHT.TXT"
\tabstract\tfile\tAbstract\tfrom "BUILD/ABSTRACT.TXT"
\tbiblio\t\tfile\tBiblio\t\tfrom "BUILD/BIBLIOGR.TXT"
\tmessage\t\t\t\t\t\t\tfrom "BUILD/MESSAGE.TXT"

\tapplication file\tMacondo\tfrom "BUILD/MACONDO"
''' + ''.join(extra_defs) + '''
{
\t"COPYRGHT.TXT"\towner 0.0 protection 0x111\tfrom\tCopyright
\t"ABSTRACT.TXT"\towner 0.0 protection 0x111\tfrom\tAbstract
\t"BIBLIOGR.TXT"\towner 0.0 protection 0x111\tfrom\tBiblio
\t"MACONDO"\towner 0.0 protection 0x555\tfrom\tMacondo
''' + ''.join(extra_entries) + '''}
''', encoding='ascii')
    (build_dir / 'DISK').mkdir(exist_ok=True)
    result = subprocess.run(
        [sys.executable, str(master), 'build.cd'],
        cwd=build_dir, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=180)
    cdi = build_dir / 'DISK' / 'MACONDO.CDI'
    if result.returncode or not cdi.is_file():
        raise ValueError('CD-i native master failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-1200:] +
                         result.stdout.decode('utf-8', 'replace')[-800:])
    return cdi


def build_cdi_cue(output_cue: Path, config=None, source_path: Path | None = None,
                  pcode_bytes: bytes | None = None) -> Path:
    """Build a native CD-i CUE/BIN (with source/pcode) or the legacy PoC image."""
    output_cue = Path(output_cue).resolve()
    output_cue.parent.mkdir(parents=True, exist_ok=True)
    bin_path = output_cue.with_suffix('.bin')
    if (source_path is not None and pcode_bytes is not None and
            _cdi_sdk_path(config) is not None and _cdi_master_path(config) is not None):
        work = ROOT / 'build'
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='maco-cdi-', dir=work) as tmp:
            cdi = _build_cdi_payload(Path(tmp), Path(source_path), pcode_bytes, config)
            data = cdi.read_bytes()
        if len(data) <= 150 * 2352:
            raise ValueError('CD-i mastering produced a truncated disc image')
        bin_bytes = data[150 * 2352:]
        bin_path.write_bytes(bin_bytes)
        output_cue.write_text(
            f'FILE "{bin_path.name}" BINARY\n'
            '  TRACK 01 MODE2/2352\n'
            '    INDEX 01 00:00:00\n', encoding='ascii')
        return output_cue

    naken = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if os.name == 'nt' else 'naken_asm')
    if config is not None:
        cfg_naken = config.path_value('naken_asm', '')
        if cfg_naken and cfg_naken.is_file():
            naken = cfg_naken

    with tempfile.TemporaryDirectory(prefix='maco-cdi-') as tmp:
        raw_mod = Path(tmp) / 'cdi.bin'
        subprocess.run(
            [str(naken), '-b', '-o', str(raw_mod), str(ROOT / 'src/ports/cdi/poc_cdi.asm')],
            cwd=ROOT, env=_mingw_env(), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        module_bytes = raw_mod.read_bytes()

    # Sector 16: CD-i Green Book PVD ("CD-I")
    pvd = bytearray(2048)
    pvd[0] = 0x01
    pvd[1:6] = b'CD-I '
    pvd[6] = 0x01
    pvd[8:40] = b'CD-RTOS'.ljust(32, b' ')
    pvd[40:72] = b'MACONDO_CDI'.ljust(32, b' ')

    term = bytearray(2048)
    term[0] = 0xFF
    term[1:6] = b'CD-I '
    term[6] = 0x01

    sectors = []
    for lba in range(32):
        if lba == 16:
            data = bytes(pvd)
        elif lba == 17:
            data = bytes(term)
        elif lba == 18:
            data = module_bytes
        else:
            data = b'\x00' * 2048
        sectors.append(_mode2_form1_sector(lba, data))

    bin_path.write_bytes(b''.join(sectors))
    cue_text = (
        f'FILE "{bin_path.name}" BINARY\n'
        f'  TRACK 01 MODE2/2352\n'
        f'    INDEX 01 00:00:00\n'
    )
    output_cue.write_text(cue_text, encoding='utf-8')
    return output_cue


def build_phase4_port(port: str, output_path: Path, config=None,
                      source_path: Path | None = None, pcode_bytes: bytes | None = None) -> Path:
    """Build a Phase 4 artifact for ``port``."""
    output_path = Path(output_path).resolve()
    if port == 'xbox360':
        return build_xbox360_xex(output_path, config=config,
                                 source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'pc88':
        return build_pc88_d88(output_path, source_path, pcode_bytes, config=config)
    if port == 'fmtowns':
        return build_fmtowns_iso(output_path, source_path, pcode_bytes, config=config)
    if port == 'cdi':
        return build_cdi_cue(output_path, config=config,
                             source_path=source_path, pcode_bytes=pcode_bytes)
    raise ValueError(f'Unknown Phase 4 port: {port}')
