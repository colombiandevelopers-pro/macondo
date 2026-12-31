#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 2 (Wave 2) builders and packagers with AOT & asset deduplication.

Covers:
  - ngage    (ARMv4T Symbian 6.1 .sis)
  - vita     (ARMv7-A native AOT .vpk via local open-source VitaSDK)
  - vb       (NEC V810 384x224 stereo red .vb ROM)
  - playdate (ARM Cortex-M7 400x240 1-bit .pdx bundle: Simulator pdex.dll + device pdex.bin via Playdate SDK)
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


def _vitasdk_root(config=None) -> Path | None:
    """Locate a local VitaSDK installation without bundling it in the repo."""
    candidates: list[Path] = []
    for key in ('MACONDO_VITASDK', 'VITASDK'):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        cfg = config.path_value('vitasdk', '')
        if cfg:
            candidates.append(cfg)
    candidates.append(ROOT / '.toolchain' / 'vitasdk')
    exe = '.exe' if os.name == 'nt' else ''
    for candidate in candidates:
        if ((candidate / 'bin' / f'arm-vita-eabi-gcc{exe}').is_file() and
                (candidate / 'bin' / f'vita-elf-create{exe}').is_file() and
                (candidate / 'bin' / f'vita-pack-vpk{exe}').is_file()):
            return candidate.resolve()
    return None


def _build_vita_vpk(output_vpk: Path, build_dir: Path, source_path: Path,
                    pcode_bytes: bytes, config=None) -> Path:
    """Compile the native AOT game with VitaSDK and package a real .vpk."""
    import hashlib
    import json
    from native_aot import HIGH_RES_ENTITY_CAPS, generate, feature_defines, required_array_cells, parse_pcode
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_port import Config

    if config is None:
        config = Config(ROOT / 'maco.config')
    sdk = _vitasdk_root(config)
    if sdk is None:
        raise ValueError(
            'Missing VitaSDK toolchain (expected .toolchain/vitasdk with bin/arm-vita-eabi-gcc; '
            'set VITASDK or maco.config vitasdk)')
    exe = '.exe' if os.name == 'nt' else ''
    bindir = sdk / 'bin'
    gcc = bindir / f'arm-vita-eabi-gcc{exe}'
    elf_create = bindir / f'vita-elf-create{exe}'
    make_fself = bindir / f'vita-make-fself{exe}'
    mksfoex = bindir / f'vita-mksfoex{exe}'
    pack_vpk = bindir / f'vita-pack-vpk{exe}'
    for tool, label in ((gcc, 'Vita ARM compiler'), (elf_create, 'vita-elf-create'),
                        (make_fself, 'vita-make-fself'), (mksfoex, 'vita-mksfoex'),
                        (pack_vpk, 'vita-pack-vpk')):
        if not tool.is_file():
            raise ValueError(f'Missing {label} in VitaSDK: {tool}')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    max_entities = HIGH_RES_ENTITY_CAPS.get('vita', 200)
    code, program, translator = generate(pcode_bytes, 'vita', caps, max_entities,
                                         max_array_cells=4096)
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
    if cells > 4096:
        raise ValueError(f'Vita array cell budget exceeded: {cells}')
    entities = translator.entity_slots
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
                    for c in game_name.upper())[:20] or 'MACONDO VITA'
    title_id = 'MACO' + f'{(save_id >> 12) & 0xFFFFF:05X}'
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title[:16].ljust(16)}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'vita',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/vita'
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
        common / 'raster.c', common / 'text.c', common / 'audio.c', common / 'video.c', common / 'save.c',
        common / 'assets_stdio.c',
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        port_dir / 'plat_vita.c',
    ]
    env = os.environ.copy()
    env['VITASDK'] = str(sdk)
    env['PATH'] = str(bindir) + os.pathsep + env.get('PATH', '')
    flags = [
        '-O2', '-std=gnu11', '-ffunction-sections', '-fdata-sections',
        '-fno-strict-aliasing', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_VITA', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_CONSOLE_PCM=1', '-DMACONDO_HAS_VIDEO', '-DMACONDO_DISABLE_PERSISTENCE',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=65',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(native), '-I' + str(common),
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'vita-{index}.o'
        src_flags = [*flags, '-O3', '-marm', '-mfpu=neon', '-fno-math-errno'] if source.name in ('video.c', 'backend.c', 'raster.c', 'plat_console.c') else flags
        result = subprocess.run([str(gcc), *src_flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Vita compile failed for ' + source.name + ':\n' +
                             result.stderr.decode('utf-8', 'replace')[-5000:] +
                             result.stdout.decode('utf-8', 'replace')[-2000:])
        objects.append(obj)
    raw_elf = build_dir / 'macondo.elf'
    link = [
        str(gcc), '-Wl,-q', '-Wl,--gc-sections',
        *map(str, objects), '-o', str(raw_elf),
        '-lSceDisplay_stub', '-lSceCtrl_stub', '-lSceAudio_stub', '-lSceSysmem_stub',
        '-lSceProcessmgr_stub', '-lSceKernelThreadMgr_stub', '-lScePower_stub',
        '-lm',
    ]
    result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Vita link failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-5000:] +
                         result.stdout.decode('utf-8', 'replace')[-2000:])
    velf = build_dir / 'macondo.velf'
    result = subprocess.run([str(elf_create), str(raw_elf), str(velf)], cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Vita vita-elf-create failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:] +
                         result.stdout.decode('utf-8', 'replace')[-1500:])
    eboot = build_dir / 'eboot.bin'
    result = subprocess.run([str(make_fself), '-c', str(velf), str(eboot)], cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not eboot.is_file():
        raise ValueError('Vita vita-make-fself failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:] +
                         result.stdout.decode('utf-8', 'replace')[-1500:])
    param = build_dir / 'param.sfo'
    result = subprocess.run([str(mksfoex), '-s', f'TITLE_ID={title_id}', title, str(param)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode or not param.is_file():
        raise ValueError('Vita vita-mksfoex failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:] +
                         result.stdout.decode('utf-8', 'replace')[-1500:])
    vpk_cmd = [str(pack_vpk), '-s', str(param), '-b', str(eboot)]
    vita_assets = build_dir / 'disc' / 'ASSETS'
    if vita_assets.is_dir():
        for asset_file in sorted(p for p in vita_assets.iterdir() if p.is_file()):
            vpk_cmd += ['-a', f'{asset_file}=ASSETS/{asset_file.name}']
    vpk_cmd.append(str(output_vpk))
    result = subprocess.run(vpk_cmd, cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not output_vpk.is_file():
        raise ValueError('Vita vita-pack-vpk failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:] +
                         result.stdout.decode('utf-8', 'replace')[-1500:])
    return output_vpk


def _build_ngage_sis(output_sis: Path, build_dir: Path, source_path: Path,
                     pcode_bytes: bytes, config=None) -> Path:
    """Compile the native AOT game as an EKA1 E32 executable and old-SIS."""
    import hashlib
    import json
    from native_aot import generate, feature_defines, parse_pcode, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header
    from ngage_e32 import build_e32_from_elf, build_sis_old
    from build_port import Config

    if config is None:
        config = Config(ROOT / 'maco.config')
    source_path = Path(source_path).resolve()
    devkit = _devkitarm(config)
    suffix = '.exe' if os.name == 'nt' else ''
    gcc = devkit / 'bin' / f'arm-none-eabi-gcc{suffix}'
    if not gcc.is_file():
        raise ValueError(f'Missing devkitARM ARM compiler: {gcc}')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'ngage', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('N-Gage native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
    if cells > 1024:
        raise ValueError(f'N-Gage array cell budget exceeded: {cells}')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 176\n'
        '#define MACO_VIEW_H 208\n'
        '#define MACO_CAM_Y 16\n'
        f'#define MACONDO_ARRAY_CELLS {cells}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n'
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
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in game_name.upper())[:20].strip() or 'MACONDO'
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title[:16]}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'ngage',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/ngage'
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
        common / 'raster.c', common / 'text.c', common / 'audio.c', common / 'video.c', common / 'save.c',
        common / 'freestanding' / 'memory.c',
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        port_dir / 'assets.c', port_dir / 'plat_ngage.c',
    ]
    flags = [
        '-march=armv4t', '-mcpu=arm7tdmi', '-marm', '-mfloat-abi=soft',
        '-O2', '-std=gnu11', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing', '-fno-pic', '-fno-pie', '-fno-common',
        '-ffunction-sections', '-fdata-sections',
        '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
        '-fomit-frame-pointer', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_NGAGE',
        '-DMACONDO_NO_MODE7_MIPS',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-DMACONDO_CONSOLE_PCM=1',
        '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
        '-DVIDEO_STATIC_MAX_W=176u', '-DVIDEO_STATIC_MAX_H=144u',
        '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=32768u',
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE',
        '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=64',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(native), '-I' + str(common),
        '-I' + str(common / 'freestanding'),
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'ngage-{index}.o'
        src_flags = [*flags, '-O3'] if source.name in ('video.c', 'raster.c', 'backend.c') else flags
        result = subprocess.run([str(gcc), *src_flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('N-Gage compile failed for ' + source.name + ':\n' +
                             result.stderr.decode('utf-8', 'replace')[-6000:] +
                             result.stdout.decode('utf-8', 'replace')[-2000:])
        objects.append(obj)
    syscall_obj = build_dir / 'ngage-syscalls.o'
    result = subprocess.run([str(gcc), '-march=armv4t', '-mcpu=arm7tdmi', '-marm',
                             '-mfloat-abi=soft', '-c', str(port_dir / 'syscalls.S'),
                             '-o', str(syscall_obj)],
                            cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('N-Gage syscall assembly failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:])
    objects.append(syscall_obj)
    libgcc = subprocess.check_output([str(gcc), '-print-libgcc-file-name'],
                                     text=True).strip()
    elf = build_dir / 'macondo-ngage.elf'
    link = [
        str(gcc), '-march=armv4t', '-mcpu=arm7tdmi', '-marm', '-mfloat-abi=soft',
        '-nostdlib', '-nostartfiles', '-Wl,--gc-sections', '-Wl,--emit-relocs',
        '-Wl,-T,' + str(port_dir / 'ngage.ld'),
        '-Wl,-Map=' + str(build_dir / 'macondo-ngage.map'),
        '-o', str(elf), *map(str, objects), libgcc,
    ]
    result = subprocess.run(link, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not elf.is_file():
        raise ValueError('N-Gage link failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-6000:] +
                         result.stdout.decode('utf-8', 'replace')[-2000:])
    package_uid = 0x20000000 | ((save_id & 0x0FFFFFFF) or 1)
    e32 = build_e32_from_elf(elf, uid3=package_uid)
    extra_files = []
    cd_dir = build_dir / 'cd'
    if cd_dir.is_dir():
        for af in sorted(p for p in cd_dir.iterdir() if p.is_file() and p.stat().st_size > 0):
            extra_files.append((f'!:\\macondo\\MC{save_id:08X}\\{af.name}', af.name, af.read_bytes()))
    sis = build_sis_old(e32, package_name=('Macondo ' + title)[:32],
                        package_uid=package_uid,
                        dest_path='!:\\sys\\bin\\Macondo.exe',
                        source_name='Macondo.exe',
                        extra_files=extra_files)
    output_sis.write_bytes(sis)
    return output_sis


def _build_gw_stm32_bin(output_bin: Path, build_dir: Path, source_path: Path,
                        pcode_bytes: bytes, config=None) -> Path:
    """Compile the native AOT game as a real STM32H7B0 Game & Watch firmware .bin."""
    import hashlib
    import json
    from native_aot import generate, feature_defines, parse_pcode, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header

    source_path = Path(source_path).resolve()
    devkit = _devkitarm(config)
    suffix = '.exe' if os.name == 'nt' else ''
    gcc = devkit / 'bin' / f'arm-none-eabi-gcc{suffix}'
    objcopy = devkit / 'bin' / f'arm-none-eabi-objcopy{suffix}'
    for tool, label in ((gcc, 'ARM compiler'), (objcopy, 'ARM objcopy')):
        if not tool.is_file():
            raise ValueError(f'Missing devkitARM {label}: {tool}')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'gw_stm32', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Game & Watch native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
    if cells > 1024:
        raise ValueError(f'Game & Watch array cell budget exceeded: {cells}')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 240\n'
        '#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {cells}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n'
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
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in game_name.upper())[:20].strip() or 'MACONDO GW'
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title[:16]}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'gw_stm32',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/gw_stm32'
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
        common / 'raster.c', common / 'text.c', common / 'audio.c', common / 'save.c',
        common / 'freestanding' / 'memory.c',
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        port_dir / 'plat_gw_stm32.c',
    ]
    flags = [
        '-mcpu=cortex-m7', '-mthumb', '-mfloat-abi=soft',
        '-Os', '-std=gnu11', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing', '-fno-common',
        '-ffunction-sections', '-fdata-sections',
        '-fno-tree-loop-distribute-patterns',
        '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
        '-fomit-frame-pointer', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_GW_STM32',
        '-DMACONDO_NO_MODE7_MIPS',
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE',
        '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=68',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(native), '-I' + str(common),
        '-I' + str(common / 'freestanding'),
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'gw-{index}.o'
        result = subprocess.run([str(gcc), *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Game & Watch compile failed for ' + source.name + ':\n' +
                             result.stderr.decode('utf-8', 'replace')[-6000:] +
                             result.stdout.decode('utf-8', 'replace')[-2000:])
        objects.append(obj)
    startup_obj = build_dir / 'gw-startup.o'
    result = subprocess.run([str(gcc), '-mcpu=cortex-m7', '-mthumb', '-mfloat-abi=soft',
                             '-c', str(port_dir / 'startup.S'), '-o', str(startup_obj)],
                            cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Game & Watch startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:])
    objects.insert(0, startup_obj)
    libgcc = subprocess.check_output([str(gcc), '-mthumb', '-march=armv6s-m', '-mfloat-abi=soft',
                                      '-print-libgcc-file-name'],
                                     text=True).strip()
    elf = build_dir / 'macondo-gw.elf'
    link = [
        str(gcc), '-mcpu=cortex-m7', '-mthumb', '-mfloat-abi=soft',
        '-nostdlib', '-nostartfiles', '-Wl,--gc-sections',
        '-Wl,-T,' + str(port_dir / 'gw_stm32.ld'),
        '-Wl,-Map=' + str(build_dir / 'macondo-gw.map'),
        '-o', str(elf), *map(str, objects), libgcc,
    ]
    result = subprocess.run(link, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not elf.is_file():
        raise ValueError('Game & Watch link failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-6000:] +
                         result.stdout.decode('utf-8', 'replace')[-2000:])
    result = subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(output_bin)],
                            cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not output_bin.is_file():
        raise ValueError('Game & Watch objcopy failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-3000:])
    if output_bin.stat().st_size > 256 * 1024:
        raise ValueError(f'Game & Watch firmware image exceeds the 256 KiB internal flash bank: '
                         f'{output_bin.stat().st_size} bytes')
    return output_bin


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
            'background', 'script_map', 'mode', 'video'}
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
        '#define MACO_SCRIPT_MAP 0\n'
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define MACO_HAS_HW_BLEND 1\n'
        '#define MACO_HAS_HW_MOSAIC 1\n'
        '#define MACO_HAS_HW_WINDOW 1\n'
        '#define maco_set_video_mode maco_console_set_video_mode\n'
        '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_console_set_layer_affine\n'
        '#define maco_set_hdma_effect maco_console_set_hdma_effect\n'
        '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
        '#define maco_set_blend maco_console_set_blend\n'
        '#define maco_set_mosaic maco_console_set_mosaic\n'
        '#define maco_set_window maco_console_set_window\n' +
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


def _playdate_sdk(config=None) -> Path | None:
    """Locate the Playdate SDK (pdc + C API + simulator)."""
    candidates = []
    value = os.environ.get('PLAYDATE_SDK_PATH') or os.environ.get('MACONDO_PLAYDATE_SDK')
    if value:
        candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('playdate_sdk', '')
        if value:
            candidates.append(Path(value))
    candidates.extend([
        ROOT / '.toolchain' / 'playdate-sdk',
    ])
    for root in candidates:
        if root and (root / 'bin' / 'pdc.exe').is_file() and (root / 'C_API' / 'pd_api.h').is_file():
            return root
    return None


def _playdate_host_cc(config=None) -> Path | None:
    """Locate a host C compiler for the simulator pdex.dll/pdex.so."""
    candidates = []
    if config is not None and hasattr(config, 'tool'):
        try:
            candidates.append(Path(config.tool('playdate_host_cc', '')))
        except Exception:
            pass
    candidates.extend([
        ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin' / 'gcc.exe',
        Path('gcc'),
        Path('cc'),
        Path('clang'),
    ])
    for c in candidates:
        if not c:
            continue
        text = str(c)
        if c.is_file():
            return c
        found = shutil.which(text)
        if found:
            return Path(found)
    return None


def _playdate_simulator(config=None) -> Path | None:
    """Locate the Playdate Simulator executable (Windows/macOS/Linux)."""
    sdk = _playdate_sdk(config)
    roots = []
    value = os.environ.get('MACONDO_PLAYDATE_SIMULATOR') or os.environ.get('PLAYDATE_SIMULATOR')
    if value:
        roots.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        configured = config.path_value('playdate_simulator', '')
        if configured:
            roots.append(Path(configured))
    if sdk is not None:
        for name in ('PlaydateSimulator.exe', 'PlaydateSimulator', 'Playdate Simulator'):
            roots.append(sdk / 'bin' / name)
    for p in roots:
        if p and p.is_file():
            return p
    return None


def _build_playdate_pdx(output_path: Path, build_dir: Path, source_path: Path,
                        pcode_bytes: bytes, config=None) -> Path:
    """Compile the native AOT game for Playdate simulator + device and package .pdx."""
    import hashlib
    import json
    from native_aot import generate, feature_defines, parse_pcode, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header

    sdk = _playdate_sdk(config)
    host_cc = _playdate_host_cc(config)
    if sdk is None or host_cc is None:
        raise ValueError(
            'Playdate SDK or host C compiler unavailable: install the Playdate SDK '
            'in .toolchain/playdate-sdk (or set playdate_sdk in maco.config) and a '
            'host gcc (playdate_host_cc / .toolchain/mingw/mingw64/bin/gcc.exe)')
    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'playdate', caps, 64,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Playdate native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 64\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 240\n'
        '#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {cells}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' + feature_defines(translator),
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
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'playdate',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/playdate'
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
        common / 'save.c',
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        port_dir / 'assets.c', port_dir / 'plat_playdate.c',
    ]
    defines = [
        '-DMACONDO_NATIVE_AOT=1', '-DMACONDO_NATIVE_PLAYDATE=1',
        '-DMACONDO_DISC_EXTERNAL_ASSETS=1',
        '-DMACONDO_CONSOLE_SAVE=1', '-DMACONDO_DISABLE_PERSISTENCE=1',
        '-DMACONDO_DISABLE_FILE_PCODE=1', '-DMACONDO_TARGET_PORT=67',
    ]
    incs = ['-I', str(build_dir), '-I', str(port_dir), '-I', str(native),
            '-I', str(common), '-I', str(sdk / 'C_API'),
            '-I', str(sdk / 'C_API' / 'pd_api')]
    source_dir = build_dir / 'Source'
    source_dir.mkdir(exist_ok=True)

    # Simulator build: host DLL loaded by PlaydateSimulator.
    sim_dll = source_dir / 'pdex.dll'
    sim_cmd = [str(host_cc), '-shared', '-O2', '-std=gnu11', '-fno-strict-aliasing',
               '-DTARGET_SIMULATOR=1', '-DTARGET_EXTENSION=1', '-D_WINDLL=1',
               *defines, *incs, *[str(s) for s in sources], '-o', str(sim_dll), '-lm']
    if os.name != 'nt':
        sim_cmd.insert(2, '-fPIC')
    sim_env = os.environ.copy()
    sim_env['PATH'] = str(host_cc.parent) + os.pathsep + sim_env.get('PATH', '')
    result = subprocess.run(sim_cmd, cwd=build_dir, env=sim_env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not sim_dll.is_file():
        raise ValueError('Playdate simulator compile failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-1500:])

    # Device build: ARM Cortex-M7 ELF via devkitARM (optional if absent).
    try:
        devkit = _devkitarm(config)
    except Exception:
        devkit = None
    if devkit is not None:
        arm_ext = '.exe' if os.name == 'nt' else ''
        arm_gcc = devkit / 'bin' / f'arm-none-eabi-gcc{arm_ext}'
        arm_strip = devkit / 'bin' / f'arm-none-eabi-strip{arm_ext}'
        if arm_gcc.is_file():
            elf = build_dir / 'pdex.elf'
            arm_cmd = [
                str(arm_gcc), '-mthumb', '-mcpu=cortex-m7', '-mfloat-abi=hard',
                '-mfpu=fpv5-sp-d16', '-D__FPU_USED=1', '-O2',
                '-falign-functions=16', '-fomit-frame-pointer',
                '-ffunction-sections', '-fdata-sections', '-mword-relocations',
                '-fno-common', '-ffreestanding', '-fno-builtin',
                '-DTARGET_PLAYDATE=1', '-DTARGET_EXTENSION=1',
                *defines, *incs, *[str(s) for s in sources],
                str(port_dir / 'device_libc.c'),
                '-nostdlib', '-nostartfiles', '-T',
                str(sdk / 'C_API' / 'buildsupport' / 'link_map.ld'),
                '-Wl,-Map=' + str(build_dir / 'pdex.map') +
                ',--cref,--gc-sections,--no-warn-mismatch,--emit-relocs',
                '-o', str(elf),
            ]
            arm_env = os.environ.copy()
            arm_env['PATH'] = str(arm_gcc.parent) + os.pathsep + arm_env.get('PATH', '')
            arm_result = subprocess.run(arm_cmd, cwd=build_dir, env=arm_env,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if arm_result.returncode or not elf.is_file():
                raise ValueError('Playdate device compile failed:\n' +
                                 arm_result.stderr.decode('utf-8', 'replace')[-1500:])
            if arm_strip.is_file():
                subprocess.run([str(arm_strip), '--strip-unneeded', '-R', '.comment', '-g',
                                str(elf), '-o', str(source_dir / 'pdex.elf')],
                               cwd=build_dir, check=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            else:
                shutil.copyfile(elf, source_dir / 'pdex.elf')

    (source_dir / 'pdxinfo').write_text(
        'name=Macondo Playdate\n'
        'author=Macondo\n'
        'description=Macondo native AOT game\n'
        'version=1.0\n'
        'bundleID=org.macondo.playdate\n'
        'imagePath=\n', encoding='ascii')
    cd_dir = build_dir / 'cd'
    if cd_dir.is_dir():
        pd_assets = source_dir / 'ASSETS'
        pd_assets.mkdir(exist_ok=True)
        for af in sorted(p for p in cd_dir.iterdir() if p.is_file() and p.stat().st_size > 0):
            shutil.copy2(af, pd_assets / af.name)
    pdc = sdk / 'bin' / 'pdc.exe'
    if output_path.exists():
        shutil.rmtree(output_path) if output_path.is_dir() else output_path.unlink()
    result = subprocess.run(
        [str(pdc), '-sdkpath', str(sdk), str(source_dir), str(output_path)],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not (output_path / 'pdxinfo').is_file():
        raise ValueError('Playdate pdc packaging failed:\n' +
                         result.stderr.decode('utf-8', 'replace')[-1200:] +
                         result.stdout.decode('utf-8', 'replace')[-800:])
    return output_path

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
        if port == 'playdate':
            return _build_playdate_pdx(output_path, build_dir, source_path,
                                       pcode_bytes, config=config)
        if port == 'vita':
            return _build_vita_vpk(output_path, build_dir, source_path,
                                   pcode_bytes, config=config)
        if port == 'ngage':
            return _build_ngage_sis(output_path, build_dir, source_path,
                                    pcode_bytes, config=config)
        if port == 'gw_stm32':
            return _build_gw_stm32_bin(output_path, build_dir, source_path,
                                       pcode_bytes, config=config)

        aot_c, _ = _prepare_aot_and_assets(port, source_path, pcode_bytes, build_dir)

    raise ValueError(f'Unknown Phase 2 port: {port}')
