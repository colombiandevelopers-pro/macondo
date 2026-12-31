#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Level 5 native AOT ports (experimental hardware with home-built emulators).

    supracan  Funtech Super A'Can: flat big-endian 68000 cartridge (.bin).
              Validated with tools/emulators/supracan (acanemu).
    pippin    Bandai Pippin: bare PowerPC game image (devkitPPC +
              tools/pippin/elfimage.py) on an HFS CD (.iso) booted by our
              own 68k boot blocks (tools/pippin/boot.S); no Mac OS files.
              Validated with tools/run_pippin_dingus.py (DingusPPC + the
              user's Kinka ROM).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SUPRACAN_RAM_END = 0x00FCF000            # 60 KiB of work RAM, 4 KiB stack


def _run(cmd, cwd, env, what):
    result = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(f'{what} failed:\n' + result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    return result.stdout.decode('utf-8', 'replace')


def _write_headers(build_dir: Path, source_path: Path, pcode_bytes: bytes, aot_port: str,
                   asset_port: str, view_h: int, cam_y: int, max_cells: int = 1024,
                   max_entities: int = 32, hw_caps: bool = False, allow_script_map: bool = False):
    """Translate the game (AOT profile `aot_port`) and emit assets for `asset_port`."""
    from native_aot import generate, feature_defines, parse_pcode, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, _program, translator = generate(pcode_bytes, aot_port, caps, max_entities,
                                          max_array_cells=max_cells)
    if translator.uses_script_map and not allow_script_map:
        raise ValueError(f'{asset_port} native AOT does not support scripted tilemaps yet')
    cells = max(1, required_array_cells(parse_pcode(pcode_bytes))) if allow_script_map else max(1, translator.array_cells)
    if cells > max_cells:
        raise ValueError(f'{asset_port} array cell budget exceeded: {cells} > {max_cells}')
    entities = translator.entity_slots if max_entities > 32 else 32
    hw_defs = ''
    if hw_caps:
        hw_defs = (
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
            '#define maco_set_audio_pan maco_console_set_audio_pan\n'
        )
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES {entities}\n#define MACO_VIEW_W 320\n'
        f'#define MACO_VIEW_H {view_h}\n#define MACO_CAM_Y {cam_y}\n'
        f'#define MACONDO_ARRAY_CELLS {cells}\n'
        '#define MACO_USE_STRINGS 1\n'
        f'#define MACO_SCRIPT_MAP {1 if (allow_script_map and translator.uses_script_map) else 0}\n' +
        hw_defs +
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
    resources = compile_assets(source_path, pcode_bytes, build_dir, asset_port, native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')
    return translator


# --------------------------------------------------------------------------
# Funtech Super A'Can (68000 cartridge)
# --------------------------------------------------------------------------
def _m68k_tools(config):
    exe = '.exe' if os.name == 'nt' else ''
    default_cc = str(ROOT / '.toolchain/sgdk/SGDK-master/bin' / ('gcc' + exe))
    cc = Path(str(config.tool('console_m68k_cc', default_cc))) if hasattr(config, 'tool') else Path(default_cc)
    if not cc.is_absolute():
        cc = ROOT / cc
    if not cc.is_file():
        raise ValueError(f'Missing 68000 GCC for Super A\'Can: {cc}')
    cc_dir = cc.parent
    objcopy = cc_dir / ('objcopy' + exe)
    nm = cc_dir / ('nm' + exe)
    if hasattr(config, 'path_value'):
        libgcc = Path(config.path_value('console_m68k_libgcc', '.toolchain/sgdk/SGDK-master/lib/libgcc.a'))
    else:
        libgcc = ROOT / '.toolchain/sgdk/SGDK-master/lib/libgcc.a'
    env = os.environ.copy()
    env['PATH'] = str(cc_dir) + os.pathsep + env.get('PATH', '')
    cc_cmd = [str(cc), '-B' + str(cc_dir) + os.sep] if os.name == 'nt' else [str(cc)]
    return cc_cmd, objcopy, nm, libgcc, env


def build_supracan(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    from native_aot import PORT_IDS, HIGH_RES_ENTITY_CAPS
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    data = bytearray(Path(pcode).read_bytes())
    data[6] = PORT_IDS['amiga']        # same 4bpp AOT profile as the Amiga/CD32/PC-98 ports
    cc_cmd, objcopy, nm, libgcc, env = _m68k_tools(config)
    build_root = ROOT / 'build' / 'exports' / 'supracan-native'
    build_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-acan-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        _write_headers(build_dir, source, bytes(data), 'amiga', 'supracan', 200, 40, hw_caps=True)
        native, common = ROOT / 'src/ports/native', ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/supracan'
        flags = ['-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
                 '-fno-strict-aliasing', '-ffunction-sections', '-fdata-sections',
                 '-Wall', '-Wextra', '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_AMIGA',
                 '-DMACONDO_NATIVE_SUPRACAN', '-DMACONDO_CONSOLE_SAVE',
                 '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
                 '-DMACONDO_TARGET_PORT=95',
                 '-I' + str(build_dir), '-I' + str(port_dir), '-I' + str(common / 'freestanding'),
                 '-I' + str(native), '-I' + str(common)]
        sources = [build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
                   port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
                   common / 'save.c', common / 'freestanding/memory.c']
        objects = []
        for index, src in enumerate(sources):
            obj = build_dir / f'acan-{index}.o'
            _run([*cc_cmd, *flags, '-c', src, '-o', obj], build_dir, env, f'Super A\'Can compile {src.name}')
            objects.append(obj)
        crt0 = build_dir / 'acan-crt0.o'
        _run([*cc_cmd, '-m68000', '-c', port_dir / 'crt0.S', '-o', crt0], build_dir, env,
             'Super A\'Can crt0')
        elf = build_dir / 'supracan.elf'
        link = [*cc_cmd, '-m68000', '-nostdlib', '-Wl,--gc-sections,-Map=' + str(build_dir / 'supracan.map'),
                '-Wl,-T' + str(port_dir / 'link.ld'), '-o', elf, crt0, *objects]
        if libgcc.is_file():
            link.append(libgcc)
        _run(link, build_dir, env, 'Super A\'Can link')
        symbols = _run([nm, elf], build_dir, env, 'Super A\'Can nm')
        addr = {line.split()[-1]: int(line.split()[0], 16) for line in symbols.splitlines()
                if len(line.split()) == 3}
        bss_end = addr.get('__bss_end')
        rom_end = addr.get('__rom_end')
        if bss_end is None or rom_end is None:
            raise ValueError('Super A\'Can link map lacks __bss_end/__rom_end')
        rom_path = build_dir / 'rom.bin'
        _run([objcopy, '-O', 'binary', '-R', '.bss', elf, rom_path], build_dir, env, 'Super A\'Can objcopy')
        rom = bytearray(rom_path.read_bytes())
        if len(rom) < rom_end:
            rom += bytes(rom_end - len(rom))
        if len(rom) & 1:
            rom.append(0xFF)
        if len(rom) > 0x400000:
            raise ValueError(f'Super A\'Can ROM is {len(rom)} bytes; the cartridge space is 4 MiB')
        output.write_bytes(bytes(rom))
        (build_root / 'supracan.map').write_bytes((build_dir / 'supracan.map').read_bytes())
        (build_root / 'supracan.elf').write_bytes(elf.read_bytes())
        assets = json.loads((build_dir / 'console_assets.json').read_text(encoding='utf-8'))
        import re
        header = (build_dir / 'game_console_assets.h').read_text(encoding='utf-8')
        tile_sets = re.findall(r'^\s*\{(\d+),(\d+),(\d+),(\d+),0x[0-9a-f]+u,(?:supracan_map_pixels_\d+|NULL)',
                               header, re.M)
        for image, tiles, cols, rows in tile_sets:
            state = 'hardware layer' if int(tiles) else 'too many tiles, software fallback'
            print(f'[Super A\'Can] map image {image}: {cols}x{rows} cells, {tiles} unique tiles ({state})')
    ram_used = bss_end - 0x00FC0000
    print(f'[Super A\'Can] ROM {len(rom)} bytes, work RAM {ram_used} bytes '
          f'({SUPRACAN_RAM_END - bss_end} bytes free before the 4 KiB stack), '
          f'graphics {assets.get("graphics_bytes", 0)} bytes')
    return output


# --------------------------------------------------------------------------
# Bandai Pippin (PowerPC 603 game image booted by our own boot blocks, HFS CD)
# --------------------------------------------------------------------------
def _ppc_tools(config):
    exe = '.exe' if os.name == 'nt' else ''
    base = ''
    if hasattr(config, 'path_value'):
        base = config.path_value('devkitppc', '')
    dkp = Path(base) if base else ROOT / '.toolchain/devkitPro/devkitPPC'
    cc = dkp / 'bin' / f'powerpc-eabi-gcc{exe}'
    if not cc.is_file():
        raise ValueError(f'Missing devkitPPC compiler for the Pippin port: {cc}')
    env = os.environ.copy()
    env['PATH'] = str(dkp / 'bin') + os.pathsep + env.get('PATH', '')
    return cc, env


def _pippin_boot_blocks(config, build_dir: Path) -> bytes:
    """Assemble tools/pippin/boot.S (68020) into the 1024-byte boot blocks."""
    cc_cmd, objcopy, _nm, _libgcc, env = _m68k_tools(config)
    obj, raw = build_dir / 'pippin-boot.o', build_dir / 'pippin-boot.bin'
    _run([*cc_cmd, '-m68020', '-x', 'assembler', '-Wa,--register-prefix-optional', '-c',
          ROOT / 'tools/pippin/boot.S', '-o', obj], build_dir, env, 'Pippin boot blocks assemble')
    _run([objcopy, '-O', 'binary', '-j', '.text', obj, raw], build_dir, env, 'Pippin boot blocks objcopy')
    boot = raw.read_bytes()
    if len(boot) != 1024 or boot[:2] != b'LK':
        raise ValueError(f'Pippin boot blocks are {len(boot)} bytes, expected 1024 starting with LK')
    return boot


def build_pippin(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    import sys
    from native_aot import PORT_IDS, HIGH_RES_ENTITY_CAPS
    sys.path.insert(0, str(ROOT / 'tools' / 'pippin'))
    from elfimage import Elf, build_image, collect_relocs
    from make_disc import build_disc
    output = Path(output).resolve()
    if output.suffix.lower() != '.iso':
        raise ValueError('pippin: output must be .iso or .pcode')
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    data = bytearray(Path(pcode).read_bytes())
    data[6] = PORT_IDS['pippin']        # 320x240 RGBA5551 native AOT profile with Vita-parity features
    cc, env = _ppc_tools(config)
    build_root = ROOT / 'build' / 'exports' / 'pippin-native'
    build_root.mkdir(parents=True, exist_ok=True)
    port_dir = ROOT / 'src/ports/pippin'
    with tempfile.TemporaryDirectory(prefix='maco-pippin-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        _write_headers(build_dir, source, bytes(data), 'pippin', 'pippin', 240, 0,
                       max_cells=4096,
                       max_entities=HIGH_RES_ENTITY_CAPS.get('pippin', 200),
                       hw_caps=True, allow_script_map=True)
        native, common = ROOT / 'src/ports/native', ROOT / 'src/ports/common'
        cpu = ['-mcpu=603', '-mbig-endian', '-mhard-float', '-fPIC', '-msdata=none', '-G0',
               '-Wa,-mregnames']
        flags = [*cpu, '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
                 '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
                 '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PIPPIN', '-DMACONDO_CONSOLE_SAVE',
                 '-DMACONDO_NO_MODE7_MIPS',
                 '-DMACONDO_DISC_EXTERNAL_ASSETS',
                 '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
                 '-DVIDEO_STATIC_MAX_W=240u', '-DVIDEO_STATIC_MAX_H=180u',
                 '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=32768u',
                 '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
                 '-DMACONDO_TARGET_PORT=98',
                 '-I' + str(build_dir), '-I' + str(port_dir), '-I' + str(common / 'freestanding'),
                 '-I' + str(native), '-I' + str(common)]
        # Diagnostics, e.g. MACO_PIPPIN_DEFINES=MACO_PIPPIN_PAD_DEBUG (AppleJack
        # state and key map bytes drawn at the bottom of the screen).
        flags += ['-D' + d for d in os.environ.get('MACO_PIPPIN_DEFINES', '').split(',') if d.strip()]
        sources = [port_dir / 'start.S', build_dir / 'game_aot.c', native / 'maco_core.c',
                   native / 'plat_console.c', port_dir / 'backend.c', port_dir / 'audio.c',
                   port_dir / 'storage.c', common / 'raster.c', common / 'video.c', common / 'save.c',
                   common / 'freestanding/memory.c']
        objects = []
        for index, src in enumerate(sources):
            obj = build_dir / f'pippin-{index}.o'
            src_flags = [*flags, '-O3'] if src.name == 'video.c' else flags
            _run([cc, *src_flags, '-c', src, '-o', obj], build_dir, env, f'Pippin compile {src.name}')
            objects.append(obj)
        elf_path = build_dir / 'macondo.elf'
        _run([cc, *cpu, '-nostdlib', '-Wl,--gc-sections,--emit-relocs,-Map=' + str(build_dir / 'pippin.map'),
              '-T', port_dir / 'link.ld', '-o', elf_path, *objects, '-lgcc'], build_dir, env, 'Pippin link')
        elf = Elf(elf_path.read_bytes())
        image, mem_size = build_image(elf)
        relocs = collect_relocs(elf)
        boot = _pippin_boot_blocks(config, build_dir)
        extra_files = []
        cd_dir = build_dir / 'cd'
        if cd_dir.is_dir():
            for af in sorted(p for p in cd_dir.iterdir() if p.is_file()):
                if af.stat().st_size > 0:
                    extra_files.append((af.name, af.read_bytes()))
        disc = build_disc(boot, image, relocs, mem_size, volume_name='Macondo',
                          extra_files=extra_files)
        (build_root / 'macondo.img').write_bytes(image)
        (build_root / 'boot.bin').write_bytes(boot)
        (build_root / 'macondo.elf').write_bytes(elf_path.read_bytes())
        (build_root / 'pippin.map').write_bytes((build_dir / 'pippin.map').read_bytes())
        staged = output.with_name('.maco-' + output.name)
        staged.write_bytes(disc)
        os.replace(staged, output)
    print(f'[Pippin] image {len(image):,} bytes ({mem_size:,} with bss, {len(relocs)} relocations), '
          f'CD {len(disc):,} bytes; boots with Macondo boot blocks, no system disc')
    return output


BUILDERS = {'supracan': build_supracan, 'pippin': build_pippin}


def build(config, port, source, pcode, output, run, BuildError):
    try:
        builder = BUILDERS[port]
    except KeyError as error:
        raise BuildError(f'Unknown Level 5 port: {port}') from error
    try:
        return builder(config, Path(source), Path(pcode), Path(output), run, BuildError)
    except (ValueError, subprocess.CalledProcessError) as error:
        raise BuildError(str(error)) from error
