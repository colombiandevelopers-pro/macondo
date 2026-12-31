#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build Macondo desktop executables and console ports using maco.config."""
import argparse
import base64
import configparser
import hashlib
import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


class BuildError(Exception):
    pass


def host_name():
    return 'windows' if os.name == 'nt' else ('macos' if sys.platform == 'darwin' else 'linux')


class Config:
    def __init__(self, path):
        self.path = Path(path).resolve()
        self.root = self.path.parent
        self.host = host_name()
        self.parser = configparser.ConfigParser(interpolation=None)
        if self.path.is_file():
            with self.path.open(encoding='utf-8-sig') as file:
                self.parser.read_file(file)
        else:
            print(f'Warning: configuration not found: {self.path}; using defaults.', file=sys.stderr)

    def value(self, key, default=''):
        value = self.parser.get(self.host, key, fallback='').strip()
        return value or self.parser.get('common', key, fallback=default).strip() or default

    def path_value(self, key, default=''):
        value = self.value(key, default)
        if not value:
            return None
        path = Path(os.path.expanduser(value))
        return path if path.is_absolute() else self.root / path

    def tool(self, key, default, label=None, search_path=None):
        value = self.value(key, default)
        if not value:
            raise BuildError(f'Missing {label or key}. Set {key} in [{self.host}] of {self.path}.')
        if '/' in value or '\\' in value or Path(value).is_absolute():
            path = self.path_value(key, default)
            found = str(path) if path.is_file() else None
        else:
            found = shutil.which(value, path=search_path)
        if not found or (os.name != 'nt' and not os.access(found, os.X_OK)):
            raise BuildError(f'Missing {label or key}: {value}. Install it or set {key} in [{self.host}] of {self.path}.')
        return str(Path(found).resolve())

    def directory(self, key, default, required):
        path = self.path_value(key, default)
        if not path or not path.is_dir() or not (path / required).exists():
            raise BuildError(f'Missing {key}: {path} (expected {required}). Install the SDK or set {key} in [{self.host}] of {self.path}.')
        return path.resolve()


def require_file(path, description, config_key, config):
    if not path.is_file():
        raise BuildError(f'Missing {description}: {path}. Install it or set {config_key} in [{config.host}] of {config.path}.')
    if os.name != 'nt' and not os.access(path, os.X_OK) and description != 'libtonc library':
        raise BuildError(f'{description} is not executable: {path}. Install a build for {config.host}.')
    return str(path)


def run(args, cwd, env=None):
    print('+ ' + ' '.join(shlex.quote(str(arg)) for arg in args), flush=True)
    try:
        subprocess.run([str(arg) for arg in args], cwd=cwd, env=env, check=True)
    except FileNotFoundError as error:
        raise BuildError(f'Could not start required tool: {error.filename}') from error
    except OSError as error:
        raise BuildError(f'Could not start tool {args[0]}: {error}. Check that it supports {host_name()}.') from error
    except subprocess.CalledProcessError as error:
        raise BuildError(f'Command failed with exit code {error.returncode}: {args[0]}') from error


def py(config, script, *args, env=None):
    run([sys.executable, config.root / 'tools' / script, *args], config.root, env)


def validate_rom(config, operation, port, *args):
    py(config, 'check_console_rom.py', operation, '--port', port, *args)


def desktop_archive_version(runtime_data):
    if b'MCRES003' in runtime_data:
        return 'v3'
    if b'MCRES002' in runtime_data:
        return 'v2'
    return None


def desktop(config, port, source, pcode, output):
    key = 'runtime_' + port
    default = ('macorun.exe' if port == 'windows' else 'macorun') if port == config.host else ''
    runtime = config.path_value(key, default)
    if not runtime or not runtime.is_file():
        raise BuildError(f'Missing {port} runtime: {runtime or "not configured"}. Set {key} in [{config.host}] of {config.path} to a prebuilt {port} macorun.')
    runtime_data = runtime.read_bytes()
    magic = runtime_data[:4]
    formats = {'windows': [b'MZ'], 'linux': [b'\x7fELF'],
               'macos': [b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe', b'\xbe\xba\xfe\xca', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xce']}
    if not any(magic.startswith(item) for item in formats[port]):
        raise BuildError(f'Runtime {runtime} is not a {port} executable. Set {key} to the correct target runtime.')
    archive_version = desktop_archive_version(runtime_data)
    if archive_version is None:
        raise BuildError(f'Runtime {runtime} does not support embedded desktop resource archives.')
    output.parent.mkdir(parents=True, exist_ok=True)
    use_external_mac = b'MACONDO_EXTERNAL_MAC' in runtime_data
    with tempfile.NamedTemporaryFile(prefix='.maco-', dir=output.parent, delete=False) as file:
        staged = Path(file.name)
    try:
        shutil.copy2(runtime, staged)
        if use_external_mac:
            mac_path = output.parent / f'{port}.mac'
            with tempfile.NamedTemporaryFile(prefix='.maco-mac-', dir=output.parent, delete=False) as mfile:
                staged_mac = Path(mfile.name)
            try:
                with staged_mac.open('wb') as file:
                    file.write(pcode.read_bytes())
                    file.write(b'MCM2EMBED')
                py(config, 'embed_desktop_resources.py', source, staged_mac, port, archive_version)
                os.replace(staged_mac, mac_path)
            finally:
                staged_mac.unlink(missing_ok=True)
            os.replace(staged, output)
            print(f'Created {port} executable: {output} (+ {mac_path.name}: {mac_path.stat().st_size:,} B)')
        else:
            with staged.open('ab') as file:
                file.write(pcode.read_bytes())
                file.write(b'MCM2EMBED')
            py(config, 'embed_desktop_resources.py', source, staged, port, archive_version)
            os.replace(staged, output)
            print(f'Created {port} executable: {output}')
    finally:
        staged.unlink(missing_ok=True)


def gba(config, source, pcode, output):
    suffix = '.exe' if config.host == 'windows' else ''
    arm = config.directory('devkitarm', '.toolchain/devkitPro/devkitARM', 'arm-none-eabi/lib/gba.specs')
    tonc = config.directory('libtonc', '.toolchain/devkitPro/libtonc', 'include/tonc.h')
    require_file(tonc / 'lib/libtonc.a', 'libtonc library', 'libtonc', config)
    cc = require_file(arm / 'bin' / ('arm-none-eabi-gcc' + suffix), 'devkitARM compiler', 'devkitarm', config)
    objcopy = require_file(arm / 'bin' / ('arm-none-eabi-objcopy' + suffix), 'devkitARM objcopy', 'devkitarm', config)
    fix = config.tool('gbafix', '.toolchain/devkitPro/tools/bin/gbafix' + suffix, 'gbafix')
    build = config.root / 'build/exports/gba'
    build.mkdir(parents=True, exist_ok=True)
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    from make_gba_mode7_assets import has_gba_mode7_assets, build_gba_mode7_assets_h
    import hashlib
    code, program, translator = generate(pcode.read_bytes(), 'gba', {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'script_map'}, 32,
                                        max_array_cells=4096)
    gba_mode7 = has_gba_mode7_assets(program.assets, source)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    try:
        namespace = source.relative_to(config.root).as_posix()
    except ValueError:
        namespace = source.parent.name + '/' + source.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    (build / 'maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W 240\n#define MACO_VIEW_H 160\n'
        f'#define MACO_CAM_Y 80\n#define MACO_SAVE_ID 0x{save_id:08x}u\n'
        + ('#define MACO_GBA_MODE7 1\n' if gba_mode7 else '')
        + f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
        f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
        + ('#define MACO_SCRIPT_MAP_W 192\n' if translator.uses_script_map else '')
        + f'#define MACO_MAP_OVERLAY {1 if translator.uses_map_overlay else 0}\n'
        + ('#define MACO_MAP_PATCHES 64\n' if translator.uses_map_overlay else '')
        + '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        + '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        + '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        + '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
        + '#define MACO_HAS_HW_SPRITE_EX 1\n'
        + '#define MACO_HAS_HW_BLEND 1\n'
        + '#define MACO_HAS_HW_MOSAIC 1\n'
        + '#define MACO_HAS_HW_WINDOW 1\n'
        + '#define MACO_HAS_HW_AUDIO_PAN 1\n'
        + '#define maco_set_video_mode maco_gba_set_video_mode\n'
        + '#define maco_set_layer_scroll maco_gba_set_layer_scroll\n'
        + '#define maco_set_layer_affine maco_gba_set_layer_affine\n'
        + '#define maco_set_hdma_effect maco_gba_set_hdma_effect\n'
        + '#define maco_draw_sprite_ex maco_gba_draw_sprite_ex\n'
        + '#define maco_set_blend maco_gba_set_blend\n'
        + '#define maco_set_mosaic maco_gba_set_mosaic\n'
        + '#define maco_set_window maco_gba_set_window\n'
        + '#define maco_set_audio_pan maco_gba_set_audio_pan\n'
        + feature_defines(translator), encoding='ascii')
    if gba_mode7:
        (build / 'maco_assets.h').write_text(build_gba_mode7_assets_h(program.assets, source), encoding='ascii')
    else:
        (build / 'maco_assets.h').write_text(
            build_assets(program.assets, source, 'gba', SKY_DEFAULT, 80,
                         map_overlay=translator.uses_map_overlay or translator.uses_script_map),
            encoding='ascii')
    elf = build / 'macondo-gba.elf'
    with tempfile.NamedTemporaryFile(prefix='maco-gba-', suffix='.building', dir=build, delete=False) as file:
        staged = Path(file.name)
    try:
        native = config.root / 'src/ports/native'
        plat_src = native / ('plat_gba_mode7.c' if gba_mode7 else 'plat_gba.c')
        run([cc, '-I' + str(tonc / 'include'), '-I' + str(build), '-I' + str(native),
             '-mcpu=arm7tdmi', '-mthumb', '-O2', '-Wall', '-Wextra',
             '-ffunction-sections', '-fdata-sections',
             build / 'maco_game.c', native / 'maco_core.c', plat_src,
             '-Wl,-Map=' + str(build / 'game.map'), '-Wl,--gc-sections', '-o', elf,
             '-L' + str(tonc / 'lib'), '-ltonc', '-mthumb',
             '-specs=' + str(arm / 'arm-none-eabi/lib/gba.specs')], config.root)
        run([objcopy, '-O', 'binary', elf, staged], config.root)
        run([fix, staged, '-tMACONDO_PLATFORM', '-cMCPM', '-mGG'], config.root)
        validate_rom(config, 'finalize', 'gba', '--file', staged, '--output', output)
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(output.read_bytes(), 'gba')
    finally:
        staged.unlink(missing_ok=True)
    print(f'Created GBA ROM: {output}')


def java_environment(config):
    java = config.tool('java', 'java', 'Java 11+ JDK')
    env = os.environ.copy()
    env['MACO_JAVA'] = java
    env['JAVA_HOME'] = str(Path(java).parent.parent)
    env['PATH'] = str(Path(java).parent) + os.pathsep + env.get('PATH', '')
    return env


def genesis(config, source, pcode, output, benchmark=False):
    if benchmark:
        raise BuildError('Genesis VM benchmark is obsolete and has been removed.')
    from build_native_genesis import build
    return build(config, source, pcode, output, run)


def snes(config, source, pcode, output):
    suffix = '.exe' if config.host == 'windows' else ''
    sdk = config.directory('pvsneslib', '.toolchain/pvsneslib/pvsneslib', 'devkitsnes/snes_rules')
    for binary in ('816-tcc', 'wla-65816', 'wla-spc700', 'wlalink'):
        require_file(sdk / 'devkitsnes/bin' / (binary + suffix), 'PVSnesLib ' + binary, 'pvsneslib', config)
    gfx = require_file(sdk / 'devkitsnes/tools' / ('gfx4snes' + suffix), 'PVSnesLib gfx4snes', 'pvsneslib', config)
    brr = require_file(sdk / 'devkitsnes/tools' / ('snesbrr' + suffix), 'PVSnesLib snesbrr', 'pvsneslib', config)
    for binary in ('816-opt', 'constify'):
        require_file(sdk / 'devkitsnes/tools' / (binary + suffix), 'PVSnesLib ' + binary, 'pvsneslib', config)
    make = config.tool('make', 'make', 'GNU Make') if config.host != 'windows' else None
    bash = config.tool('bash', 'bash', 'MSYS2 Bash') if config.host == 'windows' else None
    if bash:
        require_file(Path(bash).parent / 'make.exe', 'MSYS2 make', 'bash', config)
        require_file(Path(bash).parent / 'cygpath.exe', 'MSYS2 cygpath', 'bash', config)
    build = config.root / 'build/exports/snes'
    build.mkdir(parents=True, exist_ok=True)
    py(config, 'pack_rom_resources.py', source, build, 'snes')
    py(config, 'make_snes_sprite_header.py', build / 'game_rom_manifest.json', build, gfx)
    py(config, 'make_snes_map_header.py', build / 'game_rom_manifest.json', build / 'game_snes_map.h')
    py(config, 'make_snes_background_header.py', build / 'game_rom_manifest.json', build / 'game_snes_bg.h')
    py(config, 'make_snes_audio_header.py', source, build / 'game_snes_audio.h', brr)
    # Console exports are native-only. Unsupported scripts must be reported,
    # never switched silently to an interpreter or P-code image.
    native_error = None
    try:
        from native_aot import generate, feature_defines
        code, _, translator = generate(pcode.read_bytes(), 'snes',
                                       {'text', 'tilemap', 'background', 'fade', 'save', 'audio', 'random', 'strings'}, 32,
                                       max_array_cells=4096)
    except ValueError as error:
        native_error = error
    if native_error is None:
        py(config, 'make_snes_native_level.py', build / 'game_rom_manifest.json', build / 'game_snes_level.h')
        py(config, 'make_snes_superfx.py', build / 'game_snes_sfx.h')
        import re
        bg_header = (build / 'game_snes_bg.h').read_text(encoding='ascii')
        for idx_s, size_s in re.findall(r'macondo_snes_background_(\d+)_tiles\[(\d+)\]', bg_header):
            is_m7 = f'macondo_snes_background_{idx_s}_m7map[' in bg_header
            limit = 16384 if is_m7 else 8192
            if int(size_s) > limit:
                label = '256 unique 8bpp Mode 7 tiles (16 KiB)' if is_m7 else '256 unique 4bpp tiles (8 KiB)'
                raise BuildError(f'SNES native port: each background may use at most {label}')
        superfx_env = os.environ.get('MACO_SNES_SUPERFX', '').strip() == '1'
        superfx_src = 'MACO_USE_SUPERFX' in source.read_text(encoding='utf-8', errors='ignore') if source.exists() else False
        use_superfx = 1 if (superfx_env or superfx_src) else 0
        (build / 'maco_game.c').write_text(code, encoding='ascii')
        snes_map_count = sum(1 for _ident, kind, _rel in translator.program.assets if kind == 4) if hasattr(translator, 'program') else 0
        if not snes_map_count:
            import json as _json
            try:
                _manifest = _json.loads((build / 'game_rom_manifest.json').read_text(encoding='utf-8'))
                snes_map_count = len({a['path'] for a in _manifest.get('assets', []) if a.get('type') == 4 and str(a.get('path', '')).lower().endswith('.json')})
            except Exception:
                snes_map_count = 0
        if not snes_map_count:
            snes_map_count = 1
        # Full-width 1:1 levels (every map has snes_unscaled) use the native
        # 256x224 view instead of the 320x240 virtual screen.
        snes_view = '#define MACO_VIEW_W 320\n#define MACO_VIEW_H 240\n#define MACO_CAM_Y 0\n'
        snes_level_text = (build / 'game_snes_level.h').read_text(encoding='ascii')
        if ('#define MACONDO_SNES_FULL_WIDTH 1' in snes_level_text and
                '#define MACONDO_SNES_WIDE_SCALED 1' not in snes_level_text):
            snes_view = '#define MACO_VIEW_W 256\n#define MACO_VIEW_H 224\n#define MACO_CAM_Y 0\n'
        (build / 'maco_config.h').write_text(
            '#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_TILED_SPRITE_Y_OFFSET 8\n' + snes_view +
            f'#define MACO_MAP_COUNT {snes_map_count}\n'
            f'#define MACO_SNES_SUPERFX {use_superfx}\n'
            f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
            '#define MACO_HAS_HW_VIDEO_MODE 1\n'
            '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
            '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
            '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
            '#define MACO_HAS_HW_BLEND 1\n'
            '#define MACO_HAS_HW_MOSAIC 1\n'
            '#define MACO_HAS_HW_WINDOW 1\n'
            '#define MACO_HAS_HW_REVERB 1\n'
            '#define MACO_HAS_HW_AUDIO_PAN 1\n'
            '#define maco_set_video_mode maco_snes_set_video_mode\n'
            '#define maco_set_layer_scroll maco_snes_set_layer_scroll\n'
            '#define maco_set_layer_affine maco_snes_set_layer_affine\n'
            '#define maco_set_hdma_effect maco_snes_set_hdma_effect\n'
            '#define maco_set_blend maco_snes_set_blend\n'
            '#define maco_set_mosaic maco_snes_set_mosaic\n'
            '#define maco_set_window maco_snes_set_window\n'
            '#define maco_set_reverb maco_snes_set_reverb\n'
            '#define maco_set_audio_pan maco_snes_set_audio_pan\n' + feature_defines(translator), encoding='ascii')
        port = config.root / 'src/ports/snes_native'
        # Assemble the SPC700 sound driver and embed it as a C array.
        spc_dir = build / 'spc'
        spc_dir.mkdir(exist_ok=True)
        run([sdk / 'devkitsnes/bin' / ('wla-spc700' + suffix), '-o', spc_dir / 'driver.o', port / 'spc/driver.asm'], config.root)
        (spc_dir / 'link.txt').write_text('[objects]\ndriver.o\n', encoding='ascii')
        run([sdk / 'devkitsnes/bin' / ('wlalink' + suffix), '-b', 'link.txt', 'driver.bin'], spc_dir)
        driver = (spc_dir / 'driver.bin').read_bytes()
        if not driver or len(driver) > 256:
            raise BuildError('SPC700 driver must assemble to 1..256 bytes at $0200')
        (build / 'game_snes_spc.h').write_text(
            '#pragma once\n#include <stdint.h>\nstatic const uint8_t macondo_snes_spc_driver[%d] = {%s};\n'
            % (len(driver), ', '.join(f'0x{b:02X}' for b in driver)), encoding='ascii')
        if sum(int(n) for n in re.findall(r'macondo_snes_audio_\d+\[(\d+)\]', (build / 'game_snes_audio.h').read_text(encoding='ascii'))) > 0xFF00 - 0x400:
            raise BuildError('SNES audio samples exceed the 63 KiB of SPC700 memory')
    else:
        raise BuildError(f'SNES native export rejected script: {native_error}')
    env = os.environ.copy()
    if config.host == 'windows':
        env['PATH'] = str(Path(bash).parent) + os.pathsep + env.get('PATH', '')
        def unix(path):
            try:
                return subprocess.check_output([bash, '-c', 'cygpath -u "$1"', 'maco', str(path)], env=env, text=True).strip()
            except (OSError, subprocess.CalledProcessError) as error:
                raise BuildError('MSYS2 cygpath is required to convert Windows paths.') from error
        sdk_path, port_path, build_path = map(unix, (sdk, port, build))
        if any(c.isspace() for c in sdk_path + port_path + build_path):
            raise BuildError('PVSnesLib Makefiles do not support spaces in SDK or project paths.')
        env['PVSNESLIB_HOME'] = sdk_path
        run([bash, '-c', 'set -e; cd "$1"; rm -f src/*.ps src/*.asp src/*.obj; make clean; make -j1 buildActual GENERATED_DIR="$2" SUPERFX="$3"', 'maco', port_path, build_path, str(use_superfx)], config.root, env)
    else:
        if any(c.isspace() for c in str(sdk) + str(port) + str(build)):
            raise BuildError('PVSnesLib Makefiles do not support spaces in SDK or project paths.')
        env['PVSNESLIB_HOME'] = str(sdk)
        run([make, '-C', port, 'clean'], config.root, env)
        run([make, '-C', port, 'buildActual', 'GENERATED_DIR=' + str(build), f'SUPERFX={use_superfx}'], config.root, env)
    rom = port / 'macondo_snes.sfc'
    validate_rom(config, 'check', 'snes', '--file', rom)
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(rom, output)
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'snes')
    print(f'Created SNES ROM: {output}')


def ps1(config, source, pcode, output):
    suffix = '.exe' if config.host == 'windows' else ''
    sdk = config.directory('psn00bsdk', '.toolchain/psn00bsdk/PSn00bSDK-0.24-win32', 'lib/libpsn00b/cmake/sdk.cmake')
    for name in ('mipsel-none-elf-gcc', 'mipsel-none-elf-g++', 'elf2x', 'mkpsxiso'):
        require_file(sdk / 'bin' / (name + suffix), 'PSn00bSDK ' + name, 'psn00bsdk', config)
    cmake = config.tool('cmake', 'cmake', 'CMake 3.21+')
    ninja = config.tool('ninja', 'ninja', 'Ninja')
    build = config.root / 'build/exports/ps1'
    build.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # Java is only required by the graphics converter when a font is declared.
    from pack_rom_resources import find_assets
    if any(kind == 'font' for kind, _, _ in find_assets(source)):
        env = java_environment(config)
    env['PSN00BSDK_LIBS'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    py(config, 'make_ps1_save_header.py', source, build / 'game_ps1_save.h', env=env)
    py(config, 'make_ps1_graphics_header.py', source, build / 'game_ps1_graphics.h', env=env)
    py(config, 'make_ps1_audio_header.py', source, build / 'game_ps1_audio.h', env=env)
    py(config, 'ps1_mdec.py', source, build / 'game_ps1_video.h', env=env)
    from native_aot import generate, feature_defines
    code, _, translator = generate(pcode.read_bytes(), 'ps1',
                                   {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background', 'strings', 'script_map', 'video'}, 80,
                                   max_array_cells=4096)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 80\n#define MACO_VIEW_W 320\n#define MACO_VIEW_H 240\n#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
        f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define MACO_HAS_HW_BLEND 1\n'
        '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
        '#define MACO_HAS_HW_WINDOW 1\n'
        '#define MACO_HAS_HW_REVERB 1\n'
        '#define MACO_HAS_HW_AUDIO_PAN 1\n'
        '#define maco_set_video_mode maco_ps1_set_video_mode\n'
        '#define maco_set_layer_scroll maco_ps1_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_ps1_set_layer_affine\n'
        '#define maco_draw_sprite_ex maco_ps1_draw_sprite_ex\n'
        '#define maco_set_blend maco_ps1_set_blend\n'
        '#define maco_set_hdma_effect maco_ps1_set_hdma_effect\n'
        '#define maco_set_window maco_ps1_set_window\n'
        '#define maco_set_reverb maco_ps1_set_reverb\n'
        '#define maco_set_audio_pan maco_ps1_set_audio_pan\n' + feature_defines(translator), encoding='ascii')
    run([cmake, '-S', config.root / 'src/ports/ps1', '-B', build, '-G', 'Ninja', '-Wno-dev',
         '-DCMAKE_MAKE_PROGRAM=' + ninja, '-DCMAKE_TOOLCHAIN_FILE=' + str(sdk / 'lib/libpsn00b/cmake/sdk.cmake'),
         '-DPSN00BSDK_TC=' + str(sdk), '-DPSN00BSDK_LIBS=' + str(sdk), '-DMACONDO_GENERATED_DIR=' + str(build)], config.root, env)
    run([cmake, '--build', build, '--target', 'macondo_disc'], config.root, env)
    cue, binary = build / 'macondo_ps1.cue', build / 'macondo_ps1.bin'
    if not cue.is_file() or not binary.is_file():
        raise BuildError(f'PSn00bSDK did not produce the expected CUE/BIN files in {build}.')
    output.parent.mkdir(parents=True, exist_ok=True)
    binary_output = output.with_suffix('.bin')
    from maco_asset_pipeline import atomic_verify_artifact
    staged_bin = binary_output.with_suffix('.bin.tmp')
    shutil.copy2(binary, staged_bin)
    # Never publish a truncated disc image (a parallel build once wrote 128 KiB).
    atomic_verify_artifact(staged_bin, binary_output, 700000)
    output.write_text(cue.read_text(encoding='ascii').replace('macondo_ps1.bin', binary_output.name), encoding='ascii')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(binary_output.read_bytes(), 'ps1')
    print(f'Created native PlayStation disc image: {output} and {binary_output}')


def validate_gbdk_ram(map_text, port='gb'):
    """Validate the shared 8 KiB WRAM window, preserving 256 bytes for stack."""
    areas = {}
    for name, address, size in re.findall(
            r'^(_DATA|_INITIALIZED|_BSS)\s+([0-9A-Fa-f]{8})\s+([0-9A-Fa-f]{8})\s+=',
            map_text, re.MULTILINE):
        areas[name] = (int(address, 16), int(size, 16))
    if '_DATA' not in areas or '_INITIALIZED' not in areas:
        raise BuildError(f'GBDK map is missing RAM sections; cannot validate {port.upper()} memory')
    ram_start, ram_end = 0xc000, 0xdf00
    for name, (address, size) in areas.items():
        if size and (address < ram_start or address + size > ram_end):
            raise BuildError(f'{port.upper()} WRAM overflow: {name} ends at 0x{address + size:04x}; '
                             'the 8 KiB RAM window must leave 256 bytes for stack')
    used_end = max((address + size for address, size in areas.values() if size), default=ram_start)
    return {'ram_used': used_end - ram_start,
            'ram_budget': ram_end - ram_start, 'stack_reserve': 256}


def validate_gb_ram(map_text):
    """Backward-compatible Game Boy RAM validator."""
    return validate_gbdk_ram(map_text, 'gb')


def validate_native_8bit_rom(data, port):
    """Enforce ROM windows for GBC (32 KiB or MBC5 up to 8 MiB) and SMS/GG (48 KiB or Sega Mapper up to 4 MiB)."""
    limits = {'gbc': 32 * 1024, 'sms': 48 * 1024, 'gg': 48 * 1024}
    if port not in limits:
        raise BuildError(f'No unbanked ROM limit is defined for {port}')
    limit = limits[port]
    if port == 'gbc' and len(data) >= 0x150 and data[0x0147] in (0x19, 0x1A, 0x1B):
        limit = 8 * 1024 * 1024
    elif port in ('sms', 'gg') and len(data) > limit and len(data) % 16384 == 0:
        limit = 4 * 1024 * 1024
    if len(data) > limit:
        raise BuildError(f'{port.upper()} ROM uses {len(data):,} bytes, exceeding the '
                         f'{limit:,}-byte cartridge window')
    if port == 'gbc' and len(data) < 0x150:
        raise BuildError('GBC ROM is too small to contain a cartridge header')
    return {'rom_used': len(data), 'rom_limit': limit}


def nes_nrom_usage(map_text):
    """Measure the linked NROM PRG area; do not infer banking from file size."""
    match = re.search(r'\b__PRG_LAST__\s+([0-9A-Fa-f]{6})\b', map_text)
    if not match:
        raise BuildError('NES linker map is missing __PRG_LAST__; cannot report PRG usage')
    end = int(match.group(1), 16)
    if end < 0x8000 or end > 0xffc0:
        raise BuildError(f'NES NROM PRG layout is outside its configured ROM area: 0x{end:04x}')
    return {'format': 'NROM-256', 'mapper': 0, 'prg_used': end - 0x8000,
            'prg_capacity': 0x7fc0}


def ld65_segment_usage(map_text):
    """Return ld65 output-segment ranges, excluding the earlier module listing."""
    marker = 'Segment list:'
    if marker not in map_text:
        raise BuildError('NES linker map is missing its segment list')
    section = map_text.split(marker, 1)[1].split('Exports list', 1)[0]
    result = {}
    for name, start, end, size in re.findall(
            r'^([A-Za-z][A-Za-z0-9_]*)\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+',
            section, re.MULTILINE):
        result[name] = (int(start, 16), int(end, 16), int(size, 16))
    return result


def validate_nes_mmc3_data(image, map_text):
    """Check the experimental data-only profile before publishing it."""
    if len(image) != 16 + 65536 or image[:8] != b'NES\x1a\x04\x00\x41\x00':
        raise BuildError('NES MMC3: invalid iNES header or 64 KiB PRG image')
    areas = ld65_segment_usage(map_text)
    ranges = {'STARTUP': (0xc000, 0xffc0), 'CODE': (0xc000, 0xffc0),
              'RODATA': (0xc000, 0xffc0), 'GAMECODE': (0x8000, 0xa000),
              'GAMEDATA': (0x8000, 0xa000), 'BANKGFX': (0xa000, 0xc000),
              'BANKMAP': (0xa000, 0xc000), 'VECTORS': (0xfffa, 0x10000)}
    if not all(name in areas for name in ('STARTUP', 'CODE', 'GAMECODE', 'BANKGFX', 'VECTORS')):
        raise BuildError('NES MMC3: linker map is missing a required resident or banked segment')
    for name, (lower, upper) in ranges.items():
        if name not in areas:
            continue
        start, _end, size = areas[name]
        if size and (start < lower or start + size > upper):
            raise BuildError(f'NES MMC3: {name} is outside its expected CPU window')
    nmi, reset, irq = struct.unpack_from('<HHH', image, len(image) - 6)
    if not all(0xc000 <= vector < 0xffc0 for vector in (nmi, reset, irq)):
        raise BuildError('NES MMC3: NMI, reset and IRQ vectors must point to fixed PRG')
    match = re.search(r'\b__FIXED_LAST__\s+([0-9A-Fa-f]{6})\b', map_text)
    if not match or not 0xc000 <= int(match.group(1), 16) <= 0xffc0:
        raise BuildError('NES MMC3: linker map is missing a valid fixed-PRG endpoint')
    fixed_bytes = int(match.group(1), 16) - 0xc000
    game_bytes = sum(areas.get(name, (0, 0, 0))[2] for name in ('GAMECODE', 'GAMEDATA'))
    gfx_bytes = areas['BANKGFX'][2]
    map_bytes = areas.get('BANKMAP', (0, 0, 0))[2]
    return {'format': 'MMC3 data-only', 'mapper': 4, 'prg_capacity': 65536,
            'fixed_bytes': fixed_bytes, 'fixed_capacity': 0x3fc0,
            'game_bytes': game_bytes, 'game_capacity': 0x2000,
            'gfx_bytes': gfx_bytes, 'gfx_capacity': 0x2000,
            'map_bytes': map_bytes, 'map_capacity': 0x2000}


def nes_mmc3_overflow_area(diagnostic):
    match = re.search(r'overflows memory area\s+[\'"‘’]?([A-Za-z0-9_]+)', diagnostic)
    return match.group(1) if match else None


def nes_mmc3_failure_hint(diagnostic):
    hints = {
        'FIXED': 'resident runtime/IRQ code exceeds the 16 KiB fixed window; '
                 'banking data or events cannot reduce it',
        'GAME': 'pinned event data exceeds its 8 KiB R6 window; '
                'move constants or helpers to the fixed window',
        'GFX': 'graphics exceed one 8 KiB MMC3 bank',
        'MAP': 'maps exceed one 8 KiB MMC3 bank',
    }
    area = nes_mmc3_overflow_area(diagnostic)
    return hints.get(area, 'the MMC3 layout does not fit its CPU windows')


def try_nes_mmc3_link(args, cwd, env):
    """Link the data-only profile and fail with a section-specific diagnosis."""
    print('+ ' + ' '.join(shlex.quote(str(arg)) for arg in args), flush=True)
    try:
        result = subprocess.run([str(arg) for arg in args], cwd=cwd, env=env,
                                capture_output=True, text=True, errors='replace')
    except OSError as error:
        raise BuildError(f'Could not start NES linker {args[0]}: {error}') from error
    if result.stdout:
        print(result.stdout, end='')
    if result.stderr:
        print(result.stderr, end='', file=sys.stderr)
    if result.returncode == 0:
        return
    hint = nes_mmc3_failure_hint(result.stdout + '\n' + result.stderr)
    raise BuildError(f'NES MMC3 data-only link failed: {hint}. No ROM was published.')


def try_nes_nrom_link(args, cwd, env):
    """Return False only for a PRG-area overflow; fail closed for all other errors."""
    print('+ ' + ' '.join(shlex.quote(str(arg)) for arg in args), flush=True)
    try:
        result = subprocess.run([str(arg) for arg in args], cwd=cwd, env=env,
                                capture_output=True, text=True, errors='replace')
    except OSError as error:
        raise BuildError(f'Could not start NES linker {args[0]}: {error}') from error
    if result.stdout:
        print(result.stdout, end='')
    if result.stderr:
        print(result.stderr, end='', file=sys.stderr)
    if result.returncode == 0:
        return True
    diagnostic = result.stdout + '\n' + result.stderr
    if re.search(r'overflows memory area\s+[\'"‘’]?PRG[\'"‘’]?', diagnostic, re.IGNORECASE):
        return False
    raise BuildError(f'NES NROM linker failed with exit code {result.returncode}; no ROM was published')


def prepare_neslib_native_audio(neslib, dest, disable_famitone=True, error_cls=BuildError):
    """Copy neslib into dest, export palette LUT pointers, and strip FamiTone when unused."""
    for name in ('crt0.s', 'display.sinc', 'neslib.sinc', 'famitone2.sinc'):
        shutil.copy2(neslib / name, dest / name)
    crt_copy = dest / 'crt0.s'
    crt_text = crt_copy.read_text(encoding='ascii')
    if crt_text.count('PAL_SPR_PTR:') != 1:
        raise error_cls('Unsupported neslib revision: palette pointers are not available for color mode')
    crt_text = crt_text.replace('PAL_SPR_PTR:', '.export PAL_BG_PTR, PAL_SPR_PTR\nPAL_SPR_PTR:', 1)
    if disable_famitone:
        if crt_text.count('.define FT_SFX_ENABLE   1') != 1 or crt_text.count('jsr FamiToneInit') != 1:
            raise error_cls('Unsupported neslib revision: cannot disable FamiTone init for native audio')
        crt_text = crt_text.replace('.define FT_SFX_ENABLE   1', '.define FT_SFX_ENABLE   0', 1)
        crt_text = crt_text.replace('jsr FamiToneInit', '; FamiTone disabled for Macondo native tones', 1)
    crt_copy.write_text(crt_text, encoding='ascii')
    neslib_copy = dest / 'neslib.sinc'
    text = neslib_copy.read_text(encoding='ascii')
    nmi_tokens = (
        '@doUpdate:\n\n\tlda #>OAM_BUF\t\t;update OAM',
        '@skipAll:\n\n\tlda <PPU_MASK_VAR\n\tsta PPU_MASK',
    )
    if any(text.count(token) != 1 for token in nmi_tokens):
        raise error_cls('Unsupported neslib revision: NMI hooks are unavailable for scroll split')
    text = text.replace(
        '\t.export _nesclock\n',
        '\t.export _nesclock\n\t.import _maco_nes_nmi_commit, _maco_nes_nmi_split\n',
        1,
    )
    text = text.replace(
        '@doUpdate:\n\n\tlda #>OAM_BUF\t\t;update OAM',
        '@doUpdate:\n\n\tjsr _maco_nes_nmi_commit\n\tbne @commitFrame\n\tjmp @skipUpd\n\n@commitFrame:\n\tlda #>OAM_BUF\t\t;update OAM',
        1,
    )
    text = text.replace(
        '@skipAll:\n\n\tlda <PPU_MASK_VAR\n\tsta PPU_MASK',
        '@skipAll:\n\n\tlda <PPU_MASK_VAR\n\tsta PPU_MASK\n\tand #%00011000\n\tbeq @noMacoSplit\n\tjsr _maco_nes_nmi_split\n@noMacoSplit:',
        1,
    )
    if disable_famitone:
        required = (
            'jsr FamiToneUpdate',
            '_music_play=FamiToneMusicPlay',
            '_music_stop=FamiToneMusicStop',
            '_music_pause=FamiToneMusicPause',
            '.include "famitone2.sinc"',
        )
        if any(text.count(token) != 1 for token in required):
            raise error_cls('Unsupported neslib revision: cannot disable FamiTone NMI for native audio')
        text = text.replace('jsr FamiToneUpdate', '; FamiTone disabled for Macondo native tones', 1)
        text = text.replace('_music_play=FamiToneMusicPlay', '_music_play:\n\trts', 1)
        text = text.replace('_music_stop=FamiToneMusicStop', '_music_stop:\n\trts', 1)
        text = text.replace('_music_pause=FamiToneMusicPause', '_music_pause:\n\trts', 1)
        text = text.replace('.include "famitone2.sinc"', '; FamiTone disabled for Macondo native tones', 1)
    neslib_copy.write_text(text, encoding='ascii')
    return crt_copy


def native_8bit(config, port, source, pcode, output, build_directory=None):
    from native_8bit import write_program
    from make_native_8bit_assets import NesCodeBankingRequired
    suffix = '.exe' if config.host == 'windows' else ''
    build = Path(build_directory) if build_directory is not None else config.root / 'build' / 'exports' / port
    build.mkdir(parents=True, exist_ok=True)
    generated = build / 'game.c'
    direct_code_banked = False
    try:
        write_program(pcode, port, generated, source)
    except NesCodeBankingRequired as error:
        if port != 'nes':
            raise
        direct_code_banked = True
        print(f'NES: {error}; selecting the banked level profile.', flush=True)
    except ValueError as error:
        if port != 'nes' or 'array' not in str(error).lower():
            raise
        direct_code_banked = True
        print(f'NES: {error}; retrying with MMC3 8 KiB PRG-RAM + banked code.', flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    nes_layout = None
    with tempfile.TemporaryDirectory(prefix='.maco-8bit-', dir=output.parent) as temp:
        temp = Path(temp)
        staged = temp / ('game.' + port)
        if port == 'gb':
            sdk = config.directory('gbdk', '.toolchain/gbdk', 'include/gb/gb.h')
            lcc = require_file(sdk / 'bin' / ('lcc' + suffix), 'GBDK lcc', 'gbdk', config)
            assets_text = (build / 'maco_assets.h').read_text(encoding='ascii', errors='replace') if (build / 'maco_assets.h').is_file() else ''
            if 'MACO_GB_COMPACT_MAPS' in assets_text:
                print('GB: compact multi-level maps enabled; using MBC5 bank switching.', flush=True)
                from gb_mbc_code import build_gb_mbc5
                build_gb_mbc5(lcc, 'gb', [], generated, build, staged, config.root,
                              ['-I' + str(config.root / 'src/ports/native')])
            else:
                run([lcc, '-Wf--opt-code-speed', '-Wf--max-allocs-per-node25000', '-I' + str(build), '-I' + str(config.root / 'src/ports/native'), '-S', '-o', build / 'game.asm', generated], config.root)
                try:
                    run([lcc, '-Wf--opt-code-speed', '-Wf--max-allocs-per-node25000', '-I' + str(build), '-I' + str(config.root / 'src/ports/native'), '-Wl-m', '-o', staged, generated], config.root)
                except BuildError:
                    print('GB: 32 KiB unbanked ROM overflow; retrying with MBC5 bank switching.', flush=True)
                    from gb_mbc_code import build_gb_mbc5
                    build_gb_mbc5(lcc, 'gb', [], generated, build, staged, config.root,
                                  ['-I' + str(config.root / 'src/ports/native')])
            if not staged.with_suffix('.map').is_file():
                raise BuildError('GBDK did not produce a link map for RAM validation')
            shutil.copy2(staged.with_suffix('.map'), build / 'game.map')
            validate_gb_ram((build / 'game.map').read_text(encoding='ascii'))
        elif direct_code_banked:
            from nes_mmc3_code import build_code_banked
            nes_layout = build_code_banked(config, source, pcode, staged, build / 'code-banked')
        else:
            sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
            neslib = config.directory('neslib', '.toolchain/neslib', 'crt0.s')
            compiler = require_file(sdk / 'bin' / ('cc65' + suffix), 'cc65 compiler', 'cc65', config)
            assembler = require_file(sdk / 'bin' / ('ca65' + suffix), 'ca65 assembler', 'cc65', config)
            linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
            if not (sdk / 'lib/nes.lib').is_file():
                raise BuildError(f'Missing cc65 NES library: {sdk / "lib/nes.lib"}. Build or install cc65.')
            env = os.environ.copy()
            env['CC65_HOME'] = str(sdk)
            env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
            asset_text = (build / 'maco_assets.h').read_text(encoding='ascii', errors='replace') if (build / 'maco_assets.h').is_file() else ''
            width_match = re.search(r'^#define MACO_MAP_WIDTH (\d+)', asset_text, re.M)
            nes_map_width = width_match.group(1) if width_match else '40'
            asm = build / 'game.s'
            run([compiler, '-t', 'nes', '-Oirs', '-DMACONDO_LOW_RESOURCE', '-I', neslib, '-I', build, '-I', config.root / 'src/ports/native', '-o', asm, generated], config.root, env)
            run([assembler, '-t', 'nes', '-o', temp / 'game.o', asm], config.root, env)
            # neslib's FamiTone NMI would overwrite the native tone player, and
            # Macondo's identity palette LUT needs PAL_BG_PTR/PAL_SPR_PTR exported.
            # Patch a temporary copy only; the installed SDK remains untouched.
            use_audio = '#define MACO_USE_AUDIO 1' in generated.read_text(encoding='ascii')
            crt = prepare_neslib_native_audio(neslib, temp, disable_famitone=use_audio)
            include_dir = temp
            run([assembler, '-t', 'nes', '-I', include_dir, '-o', temp / 'crt0.o', crt], config.root, env)
            run([assembler, '-t', 'nes', f'-DMACO_MAP_WIDTH={nes_map_width}',
                 '-o', temp / 'support.o', config.root / 'src/ports/nes/support.s'], config.root, env)
            nrom = [linker, '-t', 'nes', '-C', config.root / 'src/ports/nes/nrom.cfg',
                    '-vm', '-m', build / 'game.map', '-o', staged,
                    temp / 'crt0.o', temp / 'support.o', temp / 'game.o']
            if try_nes_nrom_link(nrom, config.root, env):
                nes_layout = nes_nrom_usage((build / 'game.map').read_text(encoding='ascii', errors='replace'))
            else:
                print('NES: NROM PRG overflow; attempting MMC3 with banked graphics/maps.', flush=True)
                bank_asm = temp / 'game-mmc3.s'
                run([compiler, '-t', 'nes', '-Oirs', '-DMACONDO_LOW_RESOURCE', '-DMACO_NES_MMC3',
                     '-I', neslib, '-I', build, '-I', config.root / 'src/ports/native',
                     '-o', bank_asm, generated], config.root, env)
                run([assembler, '-t', 'nes', '-o', temp / 'game-mmc3.o', bank_asm], config.root, env)
                run([assembler, '-t', 'nes', '-o', temp / 'mmc3_bank.o',
                     config.root / 'src/ports/nes/mmc3_bank.s'], config.root, env)
                try:
                    try_nes_mmc3_link([linker, '-t', 'nes', '-C', config.root / 'src/ports/nes/mmc3_data.cfg',
                                       '-vm', '-m', build / 'game.map', '-o', staged, temp / 'crt0.o',
                                       temp / 'support.o', temp / 'mmc3_bank.o', temp / 'game-mmc3.o'],
                                      config.root, env)
                    nes_layout = validate_nes_mmc3_data(
                        staged.read_bytes(),
                        (build / 'game.map').read_text(encoding='ascii', errors='replace'))
                except BuildError as data_error:
                    print(f'NES: data-only MMC3 failed: {data_error}', flush=True)
                    print('NES: attempting MMC3 with banked event code.', flush=True)
                    from nes_mmc3_code import build_code_banked
                    try:
                        nes_layout = build_code_banked(config, source, pcode, staged,
                                                       build / 'code-banked')
                    except (BuildError, ValueError) as code_error:
                        raise BuildError(
                            f'NES: no cartridge layout fits. Data-only MMC3 failed: {data_error}. '
                            f'Code-banked MMC3 failed: {code_error}. No ROM was published.') from code_error
        if not staged.is_file():
            raise BuildError(f'{port} compiler did not produce a ROM')
        image = staged.read_bytes()
        if port == 'gb':
            if len(image) < 32768 or len(image) % 16384 or image[0x104:0x108] != b'\xce\xed\x66\x66':
                raise BuildError('GBDK produced an invalid Game Boy ROM')
            checksum = 0
            for byte in image[0x134:0x14d]:
                checksum = (checksum - byte - 1) & 255
            if checksum != image[0x14d]:
                raise BuildError('GBDK produced an invalid Game Boy header checksum')
        elif nes_layout and nes_layout['mapper'] == 0:
            if len(image) != 16 + 32768 or image[:8] != b'NES\x1a\x02\x00\x01\x00':
                raise BuildError('cc65 produced an invalid NES NROM-256 ROM')
        elif not nes_layout or nes_layout['mapper'] != 4:
            raise BuildError('NES: no validated cartridge layout was selected')
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(image, port)
        os.replace(staged, output)
    if nes_layout and nes_layout['mapper'] == 0:
        print(f'NES: {nes_layout["format"]}, mapper {nes_layout["mapper"]}; '
              f'PRG {nes_layout["prg_used"]:,}/{nes_layout["prg_capacity"]:,} bytes used')
    elif nes_layout:
        bank_note = (f'event banks {nes_layout["event_banks"]}; '
                     if nes_layout.get('event_banks') else '')
        if nes_layout.get('level_count'):
            used = sum(nes_layout['level_bytes'])
            print(f'NES: {nes_layout["format"]}, mapper {nes_layout["mapper"]}; '
                  f'PRG {nes_layout["prg_capacity"]:,} bytes; {bank_note}'
                  f'{nes_layout["level_count"]} levels ({used:,} B), '
                  f'sprites {nes_layout["sprite_bytes"]:,}/{nes_layout["sprite_capacity"]:,} B; '
                  f'fixed {nes_layout["fixed_bytes"]:,}/{nes_layout["fixed_capacity"]:,} B, '
                  f'pinned code/data {nes_layout["game_bytes"]:,}/{nes_layout["game_capacity"]:,} B')
        else:
            print(f'NES: {nes_layout["format"]}, mapper {nes_layout["mapper"]}; '
                  f'PRG {nes_layout["prg_capacity"]:,} bytes; {bank_note}'
                  f'fixed {nes_layout["fixed_bytes"]:,}/{nes_layout["fixed_capacity"]:,} B '
                  f'({nes_layout["fixed_capacity"] - nes_layout["fixed_bytes"]:,} free), '
                  f'pinned code/data {nes_layout["game_bytes"]:,}/{nes_layout["game_capacity"]:,} B '
                  f'({nes_layout["game_capacity"] - nes_layout["game_bytes"]:,} free), '
                  f'graphics {nes_layout["gfx_bytes"]:,}/{nes_layout["gfx_capacity"]:,} B '
                  f'({nes_layout["gfx_capacity"] - nes_layout["gfx_bytes"]:,} free), '
                  f'maps {nes_layout["map_bytes"]:,}/{nes_layout["map_capacity"]:,} B '
                  f'({nes_layout["map_capacity"] - nes_layout["map_bytes"]:,} free)')
    print(f'Created native {port.upper()} ROM: {output}')


NATIVE_CONSOLES = {
    # view width, view height, camera y, ROM extension
    'gbc': (160, 144, 96, '.gbc'),
    'sms': (256, 192, 48, '.sms'),
    'gg': (160, 144, 96, '.gg'),
    'pce': (256, 224, 16, '.pce'),
}


def native_console(config, port, source, pcode, output):
    """GBC, SMS, GG and PCE: ahead-of-time C plus the shared native runtime."""
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    suffix = '.exe' if config.host == 'windows' else ''
    width, height, cam_y, _ = NATIVE_CONSOLES[port]
    build = config.root / 'build' / 'exports' / port
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), port, {'text', 'tilemap', 'audio', 'fade', 'random'}, 16,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 16\n'
        f'#define MACO_VIEW_W {width}\n#define MACO_VIEW_H {height}\n#define MACO_CAM_Y {cam_y}\n'
        '#ifndef MACONDO_LOW_RESOURCE\n#define MACONDO_LOW_RESOURCE 1\n#endif\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
        f'#define MACO_MAP_COUNT {map_count}\n'
        f'#define MACO_MAP_OVERLAY {1 if port in ("gbc", "sms", "gg") and translator.uses_map_overlay else 0}\n'
        + ('#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n' if port in ("gbc", "sms", "gg") and translator.uses_map_overlay else '')
        + ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
           '#define maco_set_layer_scroll maco_pce_set_layer_scroll\n'
           '#define maco_set_hdma_effect maco_pce_set_hdma_effect\n'
           '#define maco_set_audio_pan maco_pce_set_audio_pan\n' if port == 'pce' else '')
        + ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_WINDOW 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
           '#define maco_set_layer_scroll maco_gbdk_set_layer_scroll\n'
           '#define maco_set_window maco_gbdk_set_window\n'
           '#define maco_set_hdma_effect maco_gbdk_set_hdma_effect\n'
           '#define maco_set_audio_pan maco_gbdk_set_audio_pan\n' if port == 'gbc' else '')
        + ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n'
           '#define maco_set_layer_scroll maco_gbdk_set_layer_scroll\n'
           '#define maco_set_hdma_effect maco_gbdk_set_hdma_effect\n' if port == 'sms' else '')
        + ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
           '#define maco_set_layer_scroll maco_gbdk_set_layer_scroll\n'
           '#define maco_set_hdma_effect maco_gbdk_set_hdma_effect\n'
           '#define maco_set_audio_pan maco_gbdk_set_audio_pan\n' if port == 'gg' else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    bank_file = build / 'pce_banks.bin' if port == 'pce' else None
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, port, SKY_DEFAULT, cam_y, bank_output=bank_file),
        encoding='ascii')
    native = config.root / 'src/ports/native'
    sources = [build / 'maco_game.c', native / 'maco_core.c']
    output.parent.mkdir(parents=True, exist_ok=True)
    ram_layout = None
    rom_layout = None
    with tempfile.TemporaryDirectory(prefix='.maco-native-', dir=output.parent) as temp:
        temp = Path(temp)
        staged = temp / ('game' + NATIVE_CONSOLES[port][3])
        if port == 'pce':
            sdk = config.directory('cc65', '.toolchain/cc65', 'include/pce.h')
            linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
            if not (sdk / 'lib/pce.lib').is_file():
                raise BuildError(f'Missing cc65 PC Engine library: {sdk / "lib/pce.lib"}.')
            env = os.environ.copy()
            env['CC65_HOME'] = str(sdk)
            image = temp / 'game.bin'
            run([linker, '-t', 'pce', '-O', '-D__MACONDO_LOW_RESOURCE__=1', '-I', build, '-I', native, '-C', config.root / 'src/ports/pce/pce.cfg',
                 '-m', build / 'game.map', '-Ln', build / 'game.lbl', '-o', image,
                 *sources, native / 'plat_pce.c', config.root / 'src/ports/pce/pce_irq.s'], config.root, env)
            data = image.read_bytes()
            if not data or len(data) % 8192:
                raise BuildError('cc65 produced a PC Engine image that is not a multiple of 8 KiB')
            if len(data) != 40 * 1024:
                raise BuildError(f'PC Engine fixed image uses {len(data):,} bytes; expected 40,960')
            bank_data = bank_file.read_bytes() if bank_file and bank_file.is_file() else b''
            # ROM2 (bank 4, $4000-$5FFF) is at data[:8192]; ROM ($8000-$FFFF) is data[8192:].
            image_data = data[-8192:] + data[8192:-8192] + data[:8192] + bank_data
            limit = 2560 * 1024  # Up to 2.5 MiB HuCard (SF2 mapper)
            if len(image_data) > limit:
                raise BuildError(f'PC Engine HuCard uses {len(image_data):,} bytes; the HuCard limit is {limit:,}')
            if len(image_data) % 8192:
                raise BuildError('PC Engine banked image is not a multiple of 8 KiB')
            # cc65 places bank 0 last; HuCards expect it first (see cc65 pce docs).
            # Extra 8 KiB banks follow the fixed 32 KiB image and are mapped at $6000.
            staged.write_bytes(image_data)
            rom_layout = {'rom_used': len(image_data), 'rom_limit': limit}
            print(f'PC Engine ROM: {len(image_data):,}/{limit:,} bytes '
                  f'({len(image_data) // 8192} banks; {len(bank_data):,} banked asset bytes)')
        else:
            from sdcc_build import (compile_batch_parallel, compile_c_cached, estimate_needs_banking,
                                    sdcc_max_allocs, sdcc_opt_flag)
            sdk = config.directory('gbdk', '.toolchain/gbdk', 'include/gb/gb.h')
            lcc = require_file(sdk / 'bin' / ('lcc' + suffix), 'GBDK lcc', 'gbdk', config)
            target = {'gbc': ['-msm83:gb', '-Wm-yc', '-Wm-ynMACONDO'], 'sms': ['-mz80:sms'], 'gg': ['-mz80:gg']}[port]
            unbanked_cap = 32 * 1024 if port == 'gbc' else 48 * 1024
            max_allocs = sdcc_max_allocs()
            opt_flag = sdcc_opt_flag()
            assets_path = build / 'maco_assets.h'
            need_banked = estimate_needs_banking(build / 'maco_game.c', assets_path, unbanked_cap)
            if need_banked and port in ('sms', 'gg'):
                print(f'{port.upper()}: estimated ROM exceeds {unbanked_cap // 1024} KiB unbanked window; building directly with Sega Mapper.', flush=True)
            if not need_banked:
                try:
                    cache_dir = config.root / 'build/cache/sdcc'
                    cc_flags = [lcc, *target, f'-Wf{opt_flag}', f'-Wf--max-allocs-per-node{max_allocs}',
                                '-DMACONDO_LOW_RESOURCE', '-I' + str(build), '-I' + str(native)]
                    unbanked_sources = [*sources, native / 'plat_gbdk.c']
                    unbanked_objs = [temp / f'obj_{i}_{src.stem}.o' for i, src in enumerate(unbanked_sources)]
                    compile_batch_parallel([
                        (lambda s=src, o=obj: compile_c_cached(run, cc_flags, s, o, config.root, [build, native], cache_dir))
                        for src, obj in zip(unbanked_sources, unbanked_objs)
                    ])
                    run([lcc, *target, '-Wl-m', '-Wl-j', '-o', staged, *unbanked_objs], config.root)
                    if not staged.is_file() or staged.stat().st_size > unbanked_cap:
                        need_banked = True
                except BuildError:
                    need_banked = True
            if need_banked:
                mapper_label = 'MBC5+RAM' if port == 'gbc' else 'Sega Mapper'
                print(f'{port.upper()}: unbanked ROM overflow; retrying with {mapper_label} bank switching.', flush=True)
                from gb_mbc_code import build_gb_mbc5
                build_gb_mbc5(lcc, port, [native / 'maco_core.c', native / 'plat_gbdk.c'],
                              build / 'maco_game.c', build, staged, config.root,
                              ['-DMACONDO_LOW_RESOURCE', '-I' + str(native)])
            map_file = staged.with_suffix('.map')
            if not map_file.is_file():
                raise BuildError(f'{port} GBDK export did not produce a link map for RAM validation')
            shutil.copy2(map_file, build / 'game.map')
            ram_layout = validate_gbdk_ram(map_file.read_text(encoding='ascii', errors='replace'), port)
            rom_layout = validate_native_8bit_rom(staged.read_bytes(), port)
            if staged.with_suffix('.noi').is_file():
                shutil.copy2(staged.with_suffix('.noi'), build / 'game.noi')
        if not staged.is_file() or staged.stat().st_size < 8192:
            raise BuildError(f'{port} toolchain did not produce a ROM')
        os.replace(staged, output)
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), port)
    rom_size = output.stat().st_size
    print(f'Created native {port.upper()} ROM: {output} ({rom_size:,} bytes; '
          f'{translator.array_cells} array cells / {translator.array_cells * 2:,} RAM bytes)')
    if rom_layout:
        print(f'{port.upper()} ROM: {rom_layout["rom_used"]:,}/{rom_layout["rom_limit"]:,} bytes')
    if ram_layout:
        print(f'{port.upper()} WRAM: {ram_layout["ram_used"]:,}/{ram_layout["ram_budget"]:,} bytes '
              f'+ {ram_layout["stack_reserve"]}-byte stack reserve')


def validate_msx_layout(text):
    """Check MSX code below $C000 and data/BSS below the stack at $F380."""
    areas = {name: (int(addr, 16), int(size, 16)) for name, addr, size in
             re.findall(r'^(_\w+)\s+([0-9A-F]+)\s+([0-9A-F]+)\s*=', text, re.M)}
    if '_CODE' not in areas:
        raise BuildError('MSX map is missing the code area')
    code_end = 0x4010
    data_end = 0xC000
    for name, (addr, size) in areas.items():
        if not size:
            continue
        if name in ('_DATA', '_INITIALIZED', '_BSS', '_BSEG'):
            if addr < 0xC000 or addr + size > 0xF380:
                raise BuildError(f'MSX {name} exceeds RAM before the $F380 stack')
            data_end = max(data_end, addr + size)
        elif name in ('_CODE', '_HOME', '_INITIALIZER', '_GSINIT', '_GSFINAL'):
            if addr < 0x4010 or addr + size > 0xC000:
                raise BuildError(f'MSX {name} exceeds the 32 KiB cartridge window')
            code_end = max(code_end, addr + size)
    return {'rom_used': code_end - 0x4010, 'ram_used': data_end - 0xC000,
            'ram_limit': 0xF380 - 0xC000, 'stack_reserve': 0xFFFF - 0xF380}


def msx(config, source, pcode, output, variant='msx', defines=()):
    """MSX1 cartridge: SDCC Z80, TMS9918 Graphics II and AY tones.

    ``variant='msx2'`` builds the same runtime for the V9938 (``MACO_MSX2``:
    Graphic 3 with sprite mode 2) into its own export directory."""
    sdk = config.directory('gbdk', '.toolchain/gbdk', 'lib/z80/z80.lib')
    exe = '.exe' if config.host == 'windows' else ''
    cc = sdk / ('bin/sdcc' + exe)
    assembler = sdk / ('bin/sdasz80' + exe)
    makebin = sdk / ('bin/makebin' + exe)
    for tool in (cc, assembler, makebin):
        if not tool.is_file():
            raise BuildError(f'Missing GBDK tool: {tool}')
    from native_aot import generate, feature_defines
    from make_native_platform_assets import build as build_assets
    build = config.root / f'build/exports/{variant}-native'
    build.mkdir(parents=True, exist_ok=True)
    data = bytearray(pcode.read_bytes())
    if variant != 'msx':
        from native_aot import PORT_IDS
        data[6] = PORT_IDS['msx']   # same AOT target; the script was preprocessed for MSX2
    code, program, translator = generate(bytes(data), 'msx',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=512)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    (build / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 8\n#define MACO_VIEW_W 256\n'
        '#define MACO_VIEW_H 192\n#define MACO_CAM_Y 48\n'
        f'#define MACO_MAP_COUNT {map_count}\n'
        '#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define maco_set_layer_scroll maco_msx2_set_layer_scroll\n'
         if variant == 'msx2' else '') +
        (f'#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if translator.uses_map_overlay else '') +
        feature_defines(translator), encoding='ascii')
    assets_raw = build_assets(program.assets, source, 'msx', map_overlay=translator.uses_map_overlay)
    (build / 'maco_assets.h').write_text(assets_raw, encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix != '.rom':
        raise BuildError('msx: output must be .rom or .pcode')
    # Estimate whether the unbanked 32 KiB cartridge will overflow.
    est_assets = sum(int(m.group(1)) for m in re.finditer(r'static const uint8_t \w+\[(\d+)\]', assets_raw))
    est_code = len(code) // 3 + est_assets + 8000
    use_ascii8 = est_code > 32 * 1024
    ascii8_blob = b''
    ascii8_banks = 0
    if use_ascii8:
        from msx_ascii8 import split_msx_assets_ascii8
        assets_ascii8, ascii8_blob, ascii8_banks = split_msx_assets_ascii8(assets_raw)
        (build / 'maco_assets.h').write_text(assets_ascii8, encoding='ascii')
    with tempfile.TemporaryDirectory(prefix='.maco-msx-', dir=output.parent) as temporary:
        temp = Path(temporary)
        def _build_msx(ascii8_mode):
            crt_src = config.root / ('src/ports/msx/crt0_ascii8.s' if ascii8_mode else 'src/ports/msx/crt0.s')
            crt = build / ('crt0_ascii8.rel' if ascii8_mode else 'crt0.rel')
            run([assembler, '-plosgff', crt, crt_src], build)
            objects = [crt]
            opt_flags = ['--opt-code-size', '--max-allocs-per-node', '3000'] if ascii8_mode else [
                '--opt-code-speed', '--max-allocs-per-node', '25000']
            for i, src in enumerate([build / 'maco_game.c', native / 'maco_core.c', native / 'plat_msx.c']):
                obj = build / f'game-{i}.rel'
                run([cc, '-mz80', '--std-sdcc99', *opt_flags,
                     '-DMACONDO_LOW_RESOURCE', *(f'-D{name}' for name in defines),
                     '-I' + str(build), '-I' + str(native), '-c', src, '-o', obj], build)
                objects.append(obj)
            ihx = build / 'game.ihx'
            run([cc, '-mz80', '--no-std-crt0', '--code-loc', '0x4010', '--data-loc', '0xc000',
                 '-L' + str(sdk / 'lib/z80'), '-o', ihx, *objects, 'z80.lib'], build)
            image = temp / 'game.bin'
            run([makebin, '-s', '65536', ihx, image], build)
            return image, ihx

        if not use_ascii8:
            try:
                image, ihx = _build_msx(False)
                layout = validate_msx_layout(ihx.with_suffix('.map').read_text(errors='replace'))
                body = image.read_bytes()[0x4000:0xC000]
                if len(body) < 0x10:
                    raise BuildError('MSX linker produced an empty cartridge image')
                if any(byte != 0xFF for byte in body[0x8000 - 0x10:]):
                    raise BuildError('MSX cartridge exceeds the unbanked 32 KiB window')
            except BuildError:
                print(f'{variant.upper()}: exceeds 32 KiB unbanked window; switching to ASCII8 MegaROM mapper.')
                use_ascii8 = True
                from msx_ascii8 import split_msx_assets_ascii8
                assets_ascii8, ascii8_blob, ascii8_banks = split_msx_assets_ascii8(assets_raw)
                (build / 'maco_assets.h').write_text(assets_ascii8, encoding='ascii')

        if use_ascii8:
            image, ihx = _build_msx(True)
            map_text = ihx.with_suffix('.map').read_text(errors='replace')
            areas = {name: (int(addr, 16), int(size, 16)) for name, addr, size in
                     re.findall(r'^(_\w+)\s+([0-9A-F]+)\s+([0-9A-F]+)\s*=', map_text, re.M)}
            code_end = 0x4010
            data_end = 0xC000
            for name, (addr, size) in areas.items():
                if not size:
                    continue
                if name in ('_DATA', '_INITIALIZED', '_BSS', '_BSEG'):
                    if addr < 0xC000 or addr + size > 0xF380:
                        raise BuildError(f'MSX ASCII8 {name} exceeds RAM before $F380')
                    data_end = max(data_end, addr + size)
                elif name in ('_CODE', '_HOME', '_INITIALIZER', '_GSINIT', '_GSFINAL'):
                    if addr < 0x4010 or addr + size > 0xC000:
                        raise BuildError(f'MSX ASCII8 {name} exceeds 32 KiB fixed code window ($4010-$BFFF): end=0x{addr + size:X}')
                    code_end = max(code_end, addr + size)
            layout = {'rom_used': code_end - 0x4010, 'ram_used': data_end - 0xC000,
                      'ram_limit': 0xF380 - 0xC000, 'stack_reserve': 0xFFFF - 0xF380}
            fixed = bytearray(image.read_bytes()[0x4000:0xC000])
            header = bytearray(16)
            header[0:2] = b'AB'
            struct.pack_into('<H', header, 2, 0x4010)
            # Banks 0..3 ($0000-$7FFF): header + fixed code; Banks 4+ ($8000+): ASCII8 asset banks.
            rom = bytearray(bytes(header) + bytes(fixed[0x10:]) + ascii8_blob)
            # Pad to power-of-2 size (minimum 64 KiB for ASCII8 auto-detection).
            target_sz = 65536
            while target_sz < len(rom):
                target_sz *= 2
            rom.extend(b'\xFF' * (target_sz - len(rom)))
            staged = temp / 'game.rom'
            staged.write_bytes(bytes(rom))
            os.replace(staged, output)
            print(f'Created native {variant.upper()} ASCII8 MegaROM: {output} ({len(rom):,} bytes; '
                  f'{len(rom) // 8192} x 8 KiB banks, {ascii8_banks} asset banks, '
                  f'{translator.array_cells} array cells)')
            print(f'MSX ASCII8: fixed code {layout["rom_used"]:,}/32,752 bytes, '
                  f'RAM {layout["ram_used"]:,}/{layout["ram_limit"]:,} bytes')
            return
        header = bytearray(16)
        header[0:2] = b'AB'
        struct.pack_into('<H', header, 2, 0x4010)
        staged = temp / 'game.rom'
        staged.write_bytes(bytes(header) + body[0x10:0x8000])
        os.replace(staged, output)
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'msx')
    print(f'Created native {variant.upper()} ROM: {output} ({output.stat().st_size:,} bytes; '
          f'{translator.array_cells} array cells / {translator.array_cells * 2:,} RAM bytes)')
    print(f'MSX: code {layout["rom_used"]:,}/32,752 bytes, '
          f'RAM {layout["ram_used"]:,}/{layout["ram_limit"]:,} bytes, '
          f'{layout["stack_reserve"]}-byte stack reserve')


def c64(config, source, pcode, output, variant='c64', defines=()):
    """Commodore 64: AOT code, VIC-II character playfield and SID tones."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    compiler = require_file(sdk / 'bin' / ('cc65' + ('.exe' if config.host == 'windows' else '')), 'cc65 compiler', 'cc65', config)
    assembler = require_file(sdk / 'bin' / ('ca65' + ('.exe' if config.host == 'windows' else '')), 'ca65 assembler', 'cc65', config)
    linker = require_file(sdk / 'bin' / ('cl65' + ('.exe' if config.host == 'windows' else '')), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/c64.lib').is_file():
        raise BuildError(f'Missing cc65 C64 library: {sdk / "lib/c64.lib"}')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / f'build/exports/{variant}-native'
    build.mkdir(parents=True, exist_ok=True)
    data = bytearray(pcode.read_bytes())
    if variant != 'c64':
        from native_aot import PORT_IDS
        data[6] = PORT_IDS['c64']   # same AOT target (MEGA65 runs the C64 runtime)
    code, program, translator = generate(bytes(data), 'c64',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 320\n#define MACO_VIEW_H 200\n#define MACO_CAM_Y 56\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n#define maco_set_layer_scroll maco_c64_set_layer_scroll\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        (f'#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if translator.uses_map_overlay else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    # Chess Lite uses the C64 hires 1bpp playfield with a black shared
    # background so white/black pieces and the menu text keep contrast.
    sky = (0, 0, 0) if source.parent.name == 'chess_lite' else SKY_DEFAULT
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'c64', sky, 56,
                     map_overlay=translator.uses_map_overlay),
        encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-c64-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.prg'
        c64_args = [linker, '-t', 'c64', '-C', config.root / 'src/ports/c64/c64-game.cfg',
                    '-Oirs', '-DMACONDO_LOW_RESOURCE', *(f'-D{name}' for name in defines),
                    '-I' + str(build), '-I' + str(native),
                    '-m', build / 'game.map', '-o', staged,
                    build / 'maco_game.c', native / 'maco_core.c', native / 'plat_c64.c']
        try:
            run(c64_args, config.root, env)
        except BuildError:
            print('C64: -Oirs overflowed MAIN/BSS; retrying automatically with -Ors (size optimization).')
            c64_args[5] = '-Ors'
            run(c64_args, config.root, env)
        data = staged.read_bytes()
        if len(data) < 3 or data[:2] != b'\x01\x08':
            raise BuildError('cc65 did not produce a C64 BASIC-stub PRG')
        if len(data) > 0xC000 - 0x0801:
            raise BuildError(f'C64 PRG uses {len(data):,} bytes; the fixed VIC bank needs it below $C000')
        map_text = (build / 'game.map').read_text(encoding='ascii', errors='replace')
        ram = re.search(r'^BSS\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})', map_text, re.M)
        ram_end = int(ram.group(2), 16) if ram else 0
        ram_used = int(ram.group(3), 16) if ram else 0
        if ram_end and ram_end > 0xC000:
            raise BuildError('C64 BSS overlaps the $C000 VIC bank window')
        os.replace(staged, output)
        print(f'C64: {len(data):,} PRG bytes, BSS {ram_used:,} bytes, '
              f'{translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'c64')
    print(f'Created native {variant.upper()} PRG: {output}')


def atari_family(config, port, source, pcode, output):
    """Atari 8-bit / 5200: ANTIC mode-E bitmap and POKEY tones."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    lib = 'atari5200.lib' if port == 'atari5200' else 'atari.lib'
    if not (sdk / 'lib' / lib).is_file():
        raise BuildError(f'Missing cc65 {port} library: {sdk / "lib" / lib}')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports' / (port + '-native')
    build.mkdir(parents=True, exist_ok=True)
    if port == 'atari5200':
        view_h, cam_y, screen, dl, cfg = 128, 112, 0x0800, 0x1D00, 'atari5200-game.cfg'
    else:
        view_h, cam_y, screen, dl, cfg = 192, 48, 0x8000, 0xB000, 'atari-game.cfg'
    code, program, translator = generate(pcode.read_bytes(), port,
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        f'#define MACO_VIEW_W 160\n#define MACO_VIEW_H {view_h}\n#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACO_SCREEN_ADDR 0x{screen:04X}u\n#define MACO_DL_ADDR 0x{dl:04X}u\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, port, SKY_DEFAULT, cam_y), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-atari-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / ('game.' + ('a52' if port == 'atari5200' else 'xex'))
        sources = [build / 'maco_game.c', native / 'maco_core.c', native / 'plat_atari.c']
        if port == 'atari8':
            sources.append(native / 'atari8_fast.s')
        run([linker, '-t', 'atari' if port == 'atari8' else 'atari5200',
             '-C', config.root / 'src/ports/atari' / cfg, '-Oirs',
             '-DMACONDO_LOW_RESOURCE', '-I' + str(build), '-I' + str(native),
             '-m', build / 'game.map', '-o', staged] + sources, config.root, env)
        data = staged.read_bytes()
        if port == 'atari8' and (len(data) < 8 or data[:2] != b'\xff\xff'):
            raise BuildError('cc65 did not produce an Atari executable (XEX)')
        if port == 'atari5200' and len(data) < 0x8000:
            raise BuildError('cc65 did not produce a 32 KiB Atari 5200 cartridge image')
        os.replace(staged, output)
        print(f'{port}: {len(data):,} bytes, view 160x{view_h}, '
              f'{translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), port)
    print(f'Created native {port} image: {output}')


def lynx(config, source, pcode, output):
    """Atari Lynx: AOT code with a direct 160x102 four-bit framebuffer."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/lynx.lib').is_file():
        raise BuildError(f'Missing cc65 Lynx library: {sdk / "lib/lynx.lib"}')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/lynx-native'
    build.mkdir(parents=True, exist_ok=True)
    cam_y = 160
    code, program, translator = generate(pcode.read_bytes(), 'lynx',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 160\n#define MACO_VIEW_H 96\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define maco_draw_sprite_ex maco_lynx_draw_sprite_ex\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'lynx', SKY_DEFAULT, cam_y), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-lynx-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.lnx'
        run([linker, '-t', 'lynx', '-Oirs', '-DMACONDO_LOW_RESOURCE',
             '-I' + str(build), '-I' + str(native), '-m', build / 'game.map', '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_lynx.c'], config.root, env)
        data = staged.read_bytes()
        if len(data) < 64 or data[:4] != b'LYNX':
            raise BuildError('cc65 did not produce a Lynx .lnx image')
        os.replace(staged, output)
        print(f'Lynx: {len(data):,} bytes, view 160x96, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'lynx')
    print(f'Created native Lynx image: {output}')


WSWAN_MAKEFILE = r'''# Generated by tools/build_port.py for WonderSwan Color.
WONDERFUL_TOOLCHAIN ?= /opt/wonderful
TARGET = wswan/medium
include $(WONDERFUL_TOOLCHAIN)/target/$(TARGET)/makedefs.mk

NAME := game
INCLUDEDIRS := include
SOURCEDIRS := src
DEFINES :=
LIBS := -lws
LIBDIRS := $(WF_ARCH_LIBDIRS)
BUILDDIR := build
ELF := build/$(NAME).elf
ELF_STAGE1 := build/$(NAME)_stage1.elf
ROM := $(NAME).ws

SOURCES_S := $(shell find -L $(SOURCEDIRS) -name "*.s")
SOURCES_C := $(shell find -L $(SOURCEDIRS) -name "*.c")
INCLUDEFLAGS := $(foreach path,$(INCLUDEDIRS),-I$(path)) $(foreach path,$(LIBDIRS),-isystem $(path)/include)
LIBDIRSFLAGS := $(foreach path,$(LIBDIRS),-L$(path)/lib)
ASFLAGS += -x assembler-with-cpp $(DEFINES) $(WF_ARCH_CFLAGS) $(INCLUDEFLAGS) -ffunction-sections -fdata-sections -fno-common
CFLAGS += -std=gnu11 -Wall $(DEFINES) $(WF_ARCH_CFLAGS) $(INCLUDEFLAGS) -ffunction-sections -fdata-sections -fno-common -O2
LDFLAGS := -T$(WF_LDSCRIPT) $(LIBDIRSFLAGS) $(filter-out -u __wse_tiles_2bpp -u __wse_color_palette,$(WF_ARCH_LDFLAGS)) $(LIBS)
BUILDROMFLAGS :=
OBJS := $(addsuffix .o,$(addprefix $(BUILDDIR)/,$(SOURCES_S))) $(addsuffix .o,$(addprefix $(BUILDDIR)/,$(SOURCES_C)))
DEPS := $(OBJS:.o=.d)

.PHONY: all clean
all: $(ROM)
$(ROM) $(ELF): $(ELF_STAGE1)
	@echo "  ROM     $@"
	$(BUILDROM) -o $(ROM) --output-elf $(ELF) $(BUILDROMFLAGS) $<
$(ELF_STAGE1): $(OBJS)
	@echo "  LD      $@"
	$(CC) -r -o $(ELF_STAGE1) $(OBJS) $(WF_CRT0) $(LDFLAGS)
clean:
	$(RM) $(ROM) $(BUILDDIR)
$(BUILDDIR)/%.s.o : %.s
	@mkdir -p $(@D)
	$(CC) $(ASFLAGS) -MMD -MP -c -o $@ $<
$(BUILDDIR)/%.c.o : %.c
	@mkdir -p $(@D)
	$(CC) $(CFLAGS) -MMD -MP -c -o $@ $<
-include $(DEPS)
'''


def wswan(config, source, pcode, output):
    """WonderSwan Color: libws tile/sprite screen with the shared 4bpp assets."""
    bash = config.tool('bash', 'bash', 'MSYS2 Bash')
    wonderful = config.path_value('wonderful', '.toolchain/devkitPro/msys2/opt/wonderful')
    if not wonderful or not wonderful.is_dir():
        raise BuildError(f'Missing Wonderful Toolchain: {wonderful}. Install it under '
                         'devkitPro/msys2/opt/wonderful or set wonderful in maco.config.')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/wswan-native'
    include = build / 'include'
    src_dir = build / 'src'
    include.mkdir(parents=True, exist_ok=True)
    src_dir.mkdir(parents=True, exist_ok=True)
    cam_y = 96
    code, program, translator = generate(pcode.read_bytes(), 'wswan',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 16,
                                        max_array_cells=1024)
    (src_dir / 'maco_game.c').write_text(code, encoding='ascii')
    (include / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 16\n'
        '#define MACO_VIEW_W 224\n#define MACO_VIEW_H 144\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_WINDOW 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
        '#define maco_set_layer_scroll maco_ws_set_layer_scroll\n'
        '#define maco_set_window maco_ws_set_window\n'
        '#define maco_set_audio_pan maco_ws_set_audio_pan\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        (f'#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if translator.uses_map_overlay else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    (include / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'wswan', SKY_DEFAULT, cam_y,
                     map_overlay=translator.uses_map_overlay), encoding='ascii')
    native = config.root / 'src/ports/native'
    for name in ('maco_rt.h', 'maco_compress.h'):
        shutil.copy2(native / name, include / name)
    for name in ('maco_core.c', 'plat_wswan.c'):
        shutil.copy2(native / name, src_dir / name)
    (build / 'Makefile').write_text(WSWAN_MAKEFILE, encoding='ascii')
    output.parent.mkdir(parents=True, exist_ok=True)
    project = subprocess.check_output([bash, '-lc', 'cygpath -u "$1"', 'maco', str(build)],
                                     text=True).strip()
    wf_msys = subprocess.check_output([bash, '-lc', 'cygpath -u "$1"', 'maco', str(wonderful)],
                                      text=True).strip()
    env = os.environ.copy()
    env['PATH'] = str(Path(bash).parent) + os.pathsep + env.get('PATH', '')
    run([bash, '-lc', 'source "$1"/bin/wf-env && cd "$2" && make clean && make -j2',
         'maco', wf_msys, project], config.root, env)
    rom = build / 'game.ws'
    if not rom.is_file():
        raise BuildError('WonderSwan Makefile did not produce game.ws')
    shutil.copy2(rom, output)
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'wswan')
    print(f'Created native WonderSwan ROM: {output} ({output.stat().st_size:,} bytes; '
          f'{translator.array_cells} array cells)')


def z88dk_env(config):
    """Return (zcc, env) for the locally installed z88dk 2.5 tree."""
    root = config.path_value('z88dk', '.toolchain/z88dk/z88dk')
    if not root:
        raise BuildError('Missing z88dk. Install z88dk 2.5 or set z88dk in maco.config.')
    zcc = root / ('bin/zcc.exe' if config.host == 'windows' else 'bin/zcc')
    if not zcc.is_file():
        raise BuildError(f'Missing z88dk: {root}. Install z88dk 2.5 or set z88dk in maco.config.')
    env = os.environ.copy()
    env['ZCCCFG'] = str(root / 'lib/config') + os.sep
    env['PATH'] = str(root / 'bin') + os.pathsep + env.get('PATH', '')
    return zcc, env


def z88dk_source(config, port, source, pcode, cam_y, view_w, view_h, caps=None):
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports' / (port + '-native')
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), port,
                                        caps or {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    sky = (0, 0, 0) if port == 'zx' else SKY_DEFAULT
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        f'#define MACO_VIEW_W {view_w}\n#define MACO_VIEW_H {view_h}\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        (f'#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if port == 'zx' and translator.uses_map_overlay else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, port, sky, cam_y,
                     map_overlay=translator.uses_map_overlay), encoding='ascii')
    return build, translator


def vic20(config, source, pcode, output):
    """Commodore VIC-20 with 8 KiB+ RAM: VIC-I characters and software sprites."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/vic20.lib').is_file():
        raise BuildError(f'Missing cc65 VIC-20 library: {sdk / "lib/vic20.lib"}')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/vic20-native'
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'vic20',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 176\n#define MACO_VIEW_H 176\n#define MACO_CAM_Y 64\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_SCREEN_ADDR 0x1000u\n#define MACO_CHARSET_ADDR 0x1800u\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'vic20', SKY_DEFAULT, 64), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-vic20-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.prg'
        run([linker, '-t', 'vic20', '-C', config.root / 'src/ports/vic20/vic20-game.cfg',
             '-Oirs', '-DMACONDO_LOW_RESOURCE', '-I' + str(build), '-I' + str(native),
             '-m', build / 'game.map', '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_vic20.c'], config.root, env)
        data = staged.read_bytes()
        if len(data) < 4096 or data[:2] != b'\x01\x12':
            raise BuildError('cc65 did not produce a VIC-20 PRG at $1201')
        os.replace(staged, output)
        print(f'VIC-20: {len(data):,} PRG bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'vic20')
    print(f'Created native VIC-20 PRG: {output}')


def _externalize_8bit_assets(header_text: str, base_addr: int, max_end: int,
                             pattern_names: str, label: str) -> tuple[str, bytes]:
    """Move matching static const asset arrays out of RAM/RODATA into a binary blob."""
    pattern = re.compile(
        r'static const (uint8_t|uint16_t) '
        r'(' + pattern_names + r')'
        r'\[\d+\]\s*=\s*\{([^}]*)\};',
        re.MULTILINE,
    )
    blob = bytearray()

    def repl(match):
        ctype, name, body = match.group(1), match.group(2), match.group(3)
        values = [int(tok.strip(), 0) for tok in body.split(',') if tok.strip()]
        if ctype == 'uint16_t' and (len(blob) & 1):
            blob.append(0)
        addr = base_addr + len(blob)
        if ctype == 'uint16_t':
            for v in values:
                blob.extend(struct.pack('<H', v & 0xFFFF))
        else:
            blob.extend(bytes(v & 0xFF for v in values))
        return f'#define {name} ((const {ctype} *)0x{addr:04X}u)'

    patched = pattern.sub(repl, header_text)
    if not blob:
        raise BuildError(f'{label} spillover found no asset arrays to externalize')
    if base_addr + len(blob) > max_end:
        raise BuildError(f'{label} externalized ASSETS ({len(blob):,} B) exceed '
                         f'0x{base_addr:04X}..0x{max_end - 1:04X} ({max_end - base_addr:,} B)')
    return patched, bytes(blob)


def _apple2_externalize_assets(header_text: str, base_addr: int = 0xA000) -> tuple[str, bytes]:
    """Move Apple II asset arrays out of RODATA into a binary blob mapped at $A000."""
    return _externalize_8bit_assets(
        header_text, base_addr, 0xC000,
        r'maco_(?:bg_tiles|sprite_tiles|map_\d+|meta_tile|meta_solid|'
        r'music_period|music_frames|sfx_period|sfx_frames)',
        'Apple II',
    )


def _cpc_dsk_add_file(dsk_data: bytes, filename: str, payload: bytes, load_addr: int = 0x0800) -> bytes:
    """Append a binary file with a 128-byte AMSDOS header to a z88dk Extended CPC DSK."""
    dsk = bytearray(dsk_data)
    if not dsk.startswith(b'EXTENDED CPC DSK'):
        raise BuildError('Expected an Extended CPC DSK image for spillover')
    # Locate track starts and 512-byte sector offsets across all 40 tracks.
    track_sectors: list[list[tuple[int, int]]] = []
    off = 0x100
    for _ in range(40):
        if off + 0x100 > len(dsk) or dsk[off:off + 10] != b'Track-Info':
            break
        nsec = dsk[off + 0x15]
        pos = off + 0x100
        secs = []
        for s in range(nsec):
            r = dsk[off + 0x18 + s * 8 + 2]
            sz = 128 << dsk[off + 0x18 + s * 8 + 3]
            secs.append((r, pos))
            pos += sz
        track_sectors.append(sorted(secs))
        off = pos
    if len(track_sectors) < 4:
        raise BuildError('CPC DSK has too few tracks')

    def blk_sec_offsets(blk: int) -> tuple[int, int]:
        ls0 = 2 * 9 + blk * 2
        t0, s0 = divmod(ls0, 9)
        t1, s1 = divmod(ls0 + 1, 9)
        return track_sectors[t0][s0][1], track_sectors[t1][s1][1]

    # Parse directory (blocks 0 and 1 -> Track 2 sectors 0x41..0x44).
    dir_secs = [track_sectors[2][i][1] for i in range(4)]
    dir_bytes = bytearray().join(dsk[p:p + 512] for p in dir_secs)
    used_max = 1
    free_entry = None
    for idx in range(64):
        ent = dir_bytes[idx * 32:(idx + 1) * 32]
        if ent[0] == 0xE5:
            if free_entry is None:
                free_entry = idx
            continue
        if ent[0] < 16:
            for b in ent[16:32]:
                if b > used_max:
                    used_max = b
    if free_entry is None:
        raise BuildError('CPC DSK directory is full')

    base, _, ext = filename.upper().partition('.')
    name11 = base[:8].ljust(8).encode('ascii') + ext[:3].ljust(3).encode('ascii')
    hdr = bytearray(128)
    hdr[0] = 0
    hdr[1:12] = name11
    hdr[18] = 2                                          # binary
    struct.pack_into('<H', hdr, 21, load_addr)
    struct.pack_into('<H', hdr, 24, len(payload))
    struct.pack_into('<H', hdr, 26, load_addr)
    struct.pack_into('<I', hdr, 64, len(payload))
    struct.pack_into('<H', hdr, 67, sum(hdr[:67]) & 0xFFFF)
    full = bytes(hdr) + payload
    num_blocks = (len(full) + 1023) // 1024
    if num_blocks > 16:
        raise BuildError(f'CPC ASSETS.BIN ({len(full):,} B) exceeds single AMSDOS extent (16 KiB)')
    first_blk = used_max + 1
    max_blks = ((len(track_sectors) - 2) * 9) // 2
    if first_blk + num_blocks > max_blks:
        raise BuildError('CPC DSK is full for spilled ASSETS.BIN')

    for k in range(num_blocks):
        chunk = full[k * 1024:(k + 1) * 1024].ljust(1024, b'\xE5')
        p0, p1 = blk_sec_offsets(first_blk + k)
        dsk[p0:p0 + 512] = chunk[:512]
        dsk[p1:p1 + 512] = chunk[512:]

    entry = bytearray(32)
    entry[0] = 0
    entry[1:12] = name11
    entry[12] = 0
    entry[15] = (len(full) + 127) // 128
    for k in range(num_blocks):
        entry[16 + k] = first_blk + k
    dir_bytes[free_entry * 32:(free_entry + 1) * 32] = entry
    for i, p in enumerate(dir_secs):
        dsk[p:p + 512] = dir_bytes[i * 512:(i + 1) * 512]
    return bytes(dsk)


def _apple2_make_assets_contiguous(dsk: bytearray, num_game_blocks: int, num_asset_blocks: int) -> None:
    """Place ASSETS data blocks immediately after GAME data blocks while keeping ProDOS valid."""
    # Parse volume directory block 2 for ASSETS entry (storage_type 2 = sapling).
    blk2 = 2 * 512
    for i in range(1, 13):
        ent_off = blk2 + 4 + i * 39
        st = dsk[ent_off] >> 4
        nl = dsk[ent_off] & 0x0F
        if st == 2 and dsk[ent_off + 1:ent_off + 1 + nl] == b'ASSETS':
            idx_blk = dsk[ent_off + 17] | (dsk[ent_off + 18] << 8)
            idx_off = idx_blk * 512
            old_blocks = [dsk[idx_off + j] | (dsk[idx_off + 256 + j] << 8) for j in range(num_asset_blocks)]
            # Find highest allocated block across GAME + ASSETS + idx_blk.
            expected_start = 9 + (num_game_blocks - 1)
            new_data_blocks = list(range(expected_start, expected_start + num_asset_blocks))
            new_idx_blk = expected_start + num_asset_blocks
            if new_idx_blk >= 280:
                raise BuildError('Apple II ProDOS disk is full for spilled ASSETS')
            # Verify all target blocks belong solely to ASSETS (old_blocks + idx_blk).
            allowed = set(old_blocks) | {idx_blk}
            targets = set(new_data_blocks) | {new_idx_blk}
            if targets != allowed:
                raise BuildError(f'Unexpected ProDOS ASSETS layout: {sorted(allowed)} vs {sorted(targets)}')
            payload_blocks = [bytes(dsk[b * 512:(b + 1) * 512]) for b in old_blocks]
            for nb, content in zip(new_data_blocks, payload_blocks):
                dsk[nb * 512:(nb + 1) * 512] = content
            new_idx = bytearray(512)
            for j, nb in enumerate(new_data_blocks):
                new_idx[j] = nb & 0xFF
                new_idx[256 + j] = (nb >> 8) & 0xFF
            dsk[new_idx_blk * 512:(new_idx_blk + 1) * 512] = new_idx
            dsk[ent_off + 17] = new_idx_blk & 0xFF
            dsk[ent_off + 18] = (new_idx_blk >> 8) & 0xFF
            return
    raise BuildError('Apple II ProDOS directory does not contain ASSETS')


def _apple2_install_boot0(sdk, suffix, temp, dsk_path, data_len, asset_len=0):
    """Write a 256-byte Disk II Boot0 to Track 0 Sector 0 so the image boots straight into $4000."""
    num_blocks = (data_len + 511) // 512
    code_end_page = 0x40 + num_blocks * 2 if asset_len else 0x40 + ((data_len + 255) // 256)
    if code_end_page > (0xA0 if asset_len else 0xBF):
        raise BuildError(f'Apple II GAME binary too large for $4000..$BEFF ({data_len} bytes)')
    num_asset_blocks = (asset_len + 511) // 512 if asset_len else 0
    asset_end_page = 0xA0 + num_asset_blocks * 2 if asset_len else code_end_page
    if asset_end_page > 0xC0:
        raise BuildError(f'Apple II ASSETS binary too large for $A000..$BFFF ({asset_len} bytes)')
    dsk = bytearray(dsk_path.read_bytes())
    # Sanity-check AppleCommander placed GAME sequentially across ProDOS blocks 7, 9..N.
    idx_lo = dsk[8 * 512:8 * 512 + 256]
    idx_hi = dsk[8 * 512 + 256:8 * 512 + 512]
    blocks = [idx_lo[i] | (idx_hi[i] << 8) for i in range(num_blocks)]
    expected_blocks = [7] + list(range(9, 8 + num_blocks))
    if blocks != expected_blocks:
        raise BuildError(f'Unexpected ProDOS block layout for Apple II GAME: {blocks[:10]}')
    if asset_len:
        _apple2_make_assets_contiguous(dsk, num_blocks, num_asset_blocks)
    ca65 = require_file(sdk / 'bin' / ('ca65' + suffix), 'ca65 assembler', 'cc65', None)
    ld65 = require_file(sdk / 'bin' / ('ld65' + suffix), 'ld65 linker', 'cc65', None)
    if asset_len:
        page_advance = f"""    inc $27
    lda $27
    cmp #${asset_end_page:02X}
    beq boot_done
    cmp #${code_end_page:02X}
    bne @no_a0
    lda #$A0
    sta $27
@no_a0:"""
    else:
        page_advance = f"""    inc $27
    lda $27
    cmp #${code_end_page:02X}
    beq boot_done"""
    asm = f""".setcpu "6502"
.org $0800
    .byte $01
start:
    sei
    cld
    lda #$00
    sta $26
    sta $3D
    sta $3F
    lda #$40
    sta $27
    lda #$0E
    sta $3E
wait_hdr:
    jsr wait_sync
    cmp #$96
    bne wait_hdr
    jsr read44
    jsr read44
    cmp $3D
    bne wait_hdr
    jsr read44
    lsr a
    bcc @even
    ora #$08
@even:
    cmp $3E
    bne wait_hdr
    jsr wait_sync
    cmp #$AD
    beq read_data
retry_hdr:
    jmp wait_hdr
read_data:
    lda #$00
    ldx #$56
@sec_loop:
    ldy $C0EC
    bpl @sec_loop
    eor $02D6,y
    dex
    sta $0300,x
    bne @sec_loop
    ldy #$00
@pri_loop:
    ldx $C0EC
    bpl @pri_loop
    eor $02D6,x
    sta ($26),y
    iny
    bne @pri_loop
@chk:
    ldx $C0EC
    bpl @chk
    eor $02D6,x
    bne retry_hdr
@decode:
    ldx #$56
@post_inner:
    dex
    bmi @decode
    lda ($26),y
    lsr $0300,x
    rol a
    lsr $0300,x
    rol a
    sta ($26),y
    iny
    bne @post_inner
{page_advance}
    inc $3E
    lda $3E
    cmp #$10
    bne retry_hdr
    inc $3D
    jsr half_step
    jsr half_step
    lda #$00
    ldx $3D
    cpx #$01
    bne @set_w
    lda #$02
@set_w:
    sta $3E
    jmp wait_hdr
boot_done:
    lda $C0E8
    lda #$00
    sta $73
    lda #$A0
    sta $74
    cli
    jmp $4000
wait_sync:
@w1:
    lda $C0EC
    bpl @w1
    cmp #$D5
    bne @w1
@w2:
    lda $C0EC
    bpl @w2
    cmp #$AA
    bne @w1
@w3:
    lda $C0EC
    bpl @w3
    rts
read44:
    lda $C0EC
    bpl read44
    sec
    rol a
    sta $3C
@r2:
    lda $C0EC
    bpl @r2
    and $3C
    rts
half_step:
    ldx $3F
    lda $C0E0,x
    inx
    inx
    txa
    and #$06
    sta $3F
    tax
    lda $C0E1,x
    lda #$40
    jmp $FCA8
"""
    src = temp / 'boot0.s'
    obj = temp / 'boot0.o'
    cfg = temp / 'boot0.cfg'
    out = temp / 'boot0.bin'
    src.write_text(asm, encoding='ascii')
    cfg.write_text('MEMORY { ZP: start=0, size=$100; RAM: start=$0800, size=$100; }\n'
                   'SEGMENTS { CODE: load=RAM, type=ro; }\n', encoding='ascii')
    run([ca65, str(src), '-o', str(obj)], temp)
    run([ld65, '-C', str(cfg), str(obj), '-o', str(out)], temp)
    boot0 = out.read_bytes()
    if len(boot0) > 256:
        raise BuildError(f'Apple II Boot0 exceeded 256 bytes ({len(boot0)})')
    dsk[0:256] = boot0.ljust(256, b'\x00')
    dsk_path.write_bytes(dsk)


def apple2(config, source, pcode, output):
    """Apple II: HGR software renderer and a ProDOS disk image (conditional $A000 spillover)."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/apple2.lib').is_file():
        raise BuildError(f'Missing cc65 Apple II library: {sdk / "lib/apple2.lib"}')
    java = config.tool('java', 'java', 'Java 11+')
    jar = config.path_value('applecommander', '.toolchain/applecommander/AppleCommander-ac-1.9.0.jar')
    if not jar or not jar.is_file():
        raise BuildError(f'Missing AppleCommander: {jar}. Set applecommander in maco.config.')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/apple2-native'
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'apple2',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 280\n#define MACO_VIEW_H 192\n#define MACO_CAM_Y 48\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    embedded_assets = build_assets(program.assets, source, 'apple2', SKY_DEFAULT, 48)
    (build / 'maco_assets.h').write_text(embedded_assets, encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')

    def _compile_apple2(temp: Path) -> bytes:
        binary = temp / 'game.bin'
        run([linker, '-t', 'apple2', '-C', config.root / 'src/ports/apple2/apple2-game.cfg',
             '-Oirs', '-DMACONDO_LOW_RESOURCE', '-I' + str(build), '-I' + str(native),
             '-m', build / 'game.map', '-o', binary,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_apple2.c'], config.root, env)
        raw = binary.read_bytes()
        if len(raw) < 4096:
            raise BuildError('cc65 did not produce an Apple II binary')
        return raw[0x3A:] if len(raw) >= 0x3A else raw

    with tempfile.TemporaryDirectory(prefix='.maco-apple2-', dir=output.parent) as temporary:
        temp = Path(temporary)
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        data = None
        assets_blob = b''
        if not force_spill:
            try:
                data = _compile_apple2(temp)
            except BuildError:
                spill = True
        if spill:
            print('[Apple II] Game exceeds $4000..$9FFF RAM budget; switching automatically to ProDOS $A000 ASSETS spillover.')
            patched_header, assets_blob = _apple2_externalize_assets(embedded_assets, 0xA000)
            (build / 'maco_assets.h').write_text(patched_header, encoding='ascii')
            data = _compile_apple2(temp)
        staged = temp / 'game.dsk'
        run([java, '-jar', jar, '-pro140', staged, 'MACONDO'], temp)
        try:
            subprocess.run([java, '-jar', str(jar), '-p', str(staged), 'GAME', 'BIN', '0x4000'],
                           cwd=temp, input=data, check=True)
            if assets_blob:
                subprocess.run([java, '-jar', str(jar), '-p', str(staged), 'ASSETS', 'BIN', '0xA000'],
                               cwd=temp, input=assets_blob, check=True)
            subprocess.run([java, '-jar', str(jar), '-p', str(staged), 'STARTUP', 'TXT', '0x0800'],
                           cwd=temp, input=b'-GAME\r', check=True)
        except subprocess.CalledProcessError as error:
            raise BuildError(f'AppleCommander failed to add files: {error}') from error
        if staged.stat().st_size != 143360:
            raise BuildError('AppleCommander did not produce a 140 KiB ProDOS disk')
        _apple2_install_boot0(sdk, suffix, temp, staged, len(data), len(assets_blob))
        os.replace(staged, output)
        if assets_blob:
            print(f'Apple II (spilled): GAME {len(data):,} B @ $4000 + ASSETS {len(assets_blob):,} B @ $A000, '
                  f'{translator.array_cells} array cells')
        else:
            print(f'Apple II: {len(data):,} binary bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'apple2')
    print(f'Created native Apple II disk: {output}')


def bbc(config, source, pcode, output):
    """BBC Micro Mode 5 software renderer packaged as a DFS SSD image (conditional DFS spillover)."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    from bbc_ssd import make_ssd
    build = config.root / 'build/exports/bbc-native'
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'bbc',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 160\n#define MACO_VIEW_H 192\n#define MACO_CAM_Y 48\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    embedded_assets = build_assets(program.assets, source, 'bbc', SKY_DEFAULT, 48)
    (build / 'maco_assets.h').write_text(embedded_assets, encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'

    def _link_bbc(temp: Path, spill_mode: bool):
        binary = temp / 'game.bin'
        cfg = config.root / ('src/ports/bbc/bbc-spill.cfg' if spill_mode else 'src/ports/bbc/bbc-game.cfg')
        opt = '-Ors' if spill_mode else '-Oirs'
        extra = ['-DMACONDO_DISC_EXTERNAL_ASSETS', '-Wa', '-D,MACONDO_DISC_EXTERNAL_ASSETS'] if spill_mode else []
        run([linker, '-t', 'none', '-C', cfg, opt, '-DMACONDO_LOW_RESOURCE', *extra,
             '-I' + str(build), '-I' + str(native),
             '-m', build / 'game.map', '-o', binary,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_bbc.c',
             config.root / 'src/ports/bbc/bbc_os.s', config.root / 'src/ports/bbc/bbc_shift.s'], temp, env)
        return binary.read_bytes()

    with tempfile.TemporaryDirectory(prefix='.maco-bbc-', dir=output.parent) as temporary:
        temp = Path(temporary)
        spilled = force_spill
        data = None
        if not spilled:
            try:
                data = _link_bbc(temp, False)
            except BuildError as exc:
                if 'overflow' not in str(exc).lower() and 'exit code 1' not in str(exc).lower():
                    raise
                print('[BBC] Game exceeds $1900..$579F RAM budget; switching automatically to DFS spillover.')
                spilled = True
        extra_files = ()
        if spilled:
            patched, assets_blob = _externalize_8bit_assets(
                embedded_assets, 0x0E00, 0x16A0,
                r'maco_bg_tiles|maco_sprite_tiles|maco_map_\d+', 'BBC Micro')
            (build / 'maco_assets.h').write_text(patched, encoding='ascii')
            data = _link_bbc(temp, True)
            ext_path = temp / 'ext.bin'
            ext_bytes = ext_path.read_bytes() if ext_path.is_file() else b''
            extra_files = [('ASSETS', assets_blob, 0x0E00, 0x0E00)]
            if ext_bytes:
                extra_files.insert(0, ('EXT', ext_bytes, 0x0400, 0x0400))
        if len(data) < 4096:
            raise BuildError('cc65 did not produce a BBC Micro binary')
        make_ssd(output, data, 0x1900, 0x1900, extra_files=extra_files)
        if spilled:
            ext_len = len(extra_files[0][1]) if extra_files and extra_files[0][0] == 'EXT' else 0
            print(f'BBC Micro (spilled): GAME {len(data):,} B @ $1900 + EXT {ext_len:,} B @ $0400 + '
                  f'ASSETS {len(assets_blob):,} B @ $0E00, {translator.array_cells} array cells')
        else:
            print(f'BBC Micro: {len(data):,} binary bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'bbc')
    print(f'Created native BBC Micro SSD: {output}')


def zx(config, source, pcode, output):
    """ZX Spectrum 48K: z88dk +zx, software bitmap and .tap output."""
    zcc, env = z88dk_env(config)
    build, translator = z88dk_source(config, 'zx', source, pcode, 48, 256, 192)
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-zx-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.bin'
        run([zcc, '+zx', '-vn', '-clib=sdcc_iy', '-SO3', '--max-allocs-per-node25000', '-zorg=32768', '-create-app',
             '-I' + str(build), '-I' + str(native), '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_zx.c'], config.root, env)
        tap = staged.with_suffix('.tap')
        if not tap.is_file():
            # appmake names the tape after the output when -create-app is used.
            candidates = sorted(temp.glob('*.tap'))
            if not candidates:
                raise BuildError('z88dk did not create a ZX Spectrum .tap')
            tap = candidates[0]
        shutil.copy2(tap, output)
        print(f'ZX Spectrum: {output.stat().st_size:,} TAP bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'zx')
    print(f'Created native ZX Spectrum TAP: {output}')


def cpc(config, source, pcode, output):
    """Amstrad CPC: z88dk +cpc, Mode 1 software bitmap and .dsk (conditional $0800 spillover)."""
    zcc, env = z88dk_env(config)
    build, translator = z88dk_source(config, 'cpc', source, pcode, 40, 320, 200)
    embedded_assets = (build / 'maco_assets.h').read_text(encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)

    def _compile_cpc(temp: Path, spill_mode: bool):
        staged = temp / 'game.bin'
        extra = ['-DMACONDO_DISC_EXTERNAL_ASSETS'] if spill_mode else []
        run([zcc, '+cpc', '-vn', '-compiler=sdcc', '-clib=default', '-SO3', '--max-allocs-per-node25000',
             '-zorg=16384', '-subtype=dsk', '-create-app', '-m', *extra,
             '-I' + str(build), '-I' + str(native), '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_cpc.c'], config.root, env)
        dsk = next(iter(sorted(temp.glob('*.dsk'))), None)
        if dsk is None:
            raise BuildError('z88dk did not create an Amstrad CPC .dsk')
        data = dsk.read_bytes()
        if not data.startswith((b'MV - CPCEMU', b'EXTENDED')):
            raise BuildError('z88dk produced an unrecognised Amstrad CPC disk image')
        bss_end = 0
        map_file = next(iter(sorted(temp.glob('*.map'))), None)
        if map_file is not None:
            m = re.search(r'__BSS_END_tail\s*=\s*\$([0-9A-Fa-f]+)', map_file.read_text(errors='replace'))
            if m:
                bss_end = int(m.group(1), 16)
        return data, bss_end

    with tempfile.TemporaryDirectory(prefix='.maco-cpc-', dir=output.parent) as temporary:
        temp = Path(temporary)
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        data = None
        if not force_spill:
            try:
                data, bss_end = _compile_cpc(temp, False)
                if bss_end >= 0xB800:
                    spill = True
            except BuildError:
                spill = True
        if spill:
            print('[CPC] Game exceeds $4000..$B7FF RAM budget; switching automatically to AMSDOS $0800 ASSETS.BIN spillover.')
            patched, assets_blob = _externalize_8bit_assets(
                embedded_assets, 0x0800, 0x4000,
                r'maco_(?:bg_tiles_lz|bg_tiles|sprite_tiles_lz|sprite_tiles|map_\d+_lz|map_\d+|'
                r'meta_tile|meta_solid|music_period|music_frames|sfx_period|sfx_frames)',
                'CPC',
            )
            (build / 'maco_assets.h').write_text(patched, encoding='ascii')
            spill_tmp = temp / 'spill'
            spill_tmp.mkdir(parents=True, exist_ok=True)
            data, bss_end = _compile_cpc(spill_tmp, True)
            if bss_end >= 0xB800:
                raise BuildError(f'CPC spilled payload/BSS ends at 0x{bss_end:04x}, overlapping screen/AMSDOS')
            data = _cpc_dsk_add_file(data, 'ASSETS.BIN', assets_blob, 0x0800)
            output.write_bytes(data)
            print(f'Amstrad CPC (spilled): ASSETS.BIN {len(assets_blob):,} B @ $0800, BSS end 0x{bss_end:04x}, '
                  f'{len(data):,} DSK bytes')
        else:
            output.write_bytes(data)
            print(f'Amstrad CPC: {len(data):,} DSK bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'cpc')
    print(f'Created native Amstrad CPC disk: {output}')


def atari7800(config, source, pcode, output):
    """Atari 7800: Maria 160A direct-mode window and TIA tones."""
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/atari7800.lib').is_file():
        raise BuildError(f'Missing cc65 Atari 7800 library: {sdk / "lib/atari7800.lib"}')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/atari7800-native'
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'atari7800',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 160\n#define MACO_VIEW_H 64\n#define MACO_CAM_Y 176\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'atari7800', SKY_DEFAULT, 176), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-7800-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.a78'
        run([linker, '-t', 'atari7800', '-C', config.root / 'src/ports/atari/atari7800-game.cfg',
             '--force-import', '__EXEHDR__', '-Oirs', '-DMACONDO_LOW_RESOURCE',
             '-I' + str(build), '-I' + str(native), '-m', build / 'game.map', '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_atari7800.c'], config.root, env)
        data = staged.read_bytes()
        if len(data) < 128 or data[1:10] != b'ATARI7800':
            raise BuildError('cc65 did not produce an Atari 7800 .a78 header')
        os.replace(staged, output)
        print(f'Atari 7800: {len(data):,} A78 bytes, {translator.array_cells} array cells')
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'atari7800')
    print(f'Created native Atari 7800 cartridge: {output}')


NGPC_MAIN = '''/* Generated by tools/build_port.py for Neo Geo Pocket Color. */
typedef signed char int8_t;
typedef unsigned char uint8_t;
typedef signed short int16_t;
typedef unsigned short uint16_t;
typedef signed long int32_t;
typedef unsigned long uint32_t;
#define MACO_STDINT 1

extern void main(void);
typedef void (*Entry)(void);

const char  cart_licensed[28] = " LICENSED BY SNK CORPORATION";
const Entry cart_entry        = main;
const short cart_id           = 0;
const short cart_system       = 0x1000;
const char  cart_title[12]    = "{title}";
const long  cart_reserved[4]  = {{ 0, 0, 0, 0 }};

#include "../support/maco_game.c"
#include "../support/maco_core.c"
#include "../support/plat_ngpc.c"
'''


def ngpc(config, source, pcode, output):
    """Neo Geo Pocket Color: K2GE 2bpp tiles, hardware sprites and T6W28 audio."""
    ngpcraft = config.tool('ngpcraft', '.toolchain/ngpc/ngpcraft/ngpcraft.exe',
                           'NgpCraft toolchain')
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    build = config.root / 'build/exports/ngpc-native'
    src_dir = build / 'src'
    support = build / 'support'
    include = build / 'include'
    src_dir.mkdir(parents=True, exist_ok=True)
    support.mkdir(parents=True, exist_ok=True)
    include.mkdir(parents=True, exist_ok=True)
    cam_y = 88
    code, program, translator = generate(pcode.read_bytes(), 'ngpc',
                                        {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                        max_array_cells=64)
    (support / 'maco_game.c').write_text(code, encoding='ascii')
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    (include / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 16\n'
        '#define MACO_VIEW_W 160\n#define MACO_VIEW_H 152\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        f'#define MACO_MAP_COUNT {map_count}\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACO_MAP_OVERLAY {1 if translator.uses_map_overlay else 0}\n'
        + ('#define MACO_MAP_PATCHES 64\n' if translator.uses_map_overlay else '') +
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_WINDOW 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
        '#define maco_set_layer_scroll maco_ngpc_set_layer_scroll\n'
        '#define maco_set_window maco_ngpc_set_window\n'
        '#define maco_set_audio_pan maco_ngpc_set_audio_pan\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n' + feature_defines(translator), encoding='ascii')
    (include / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'ngpc', SKY_DEFAULT, cam_y), encoding='ascii')
    native = config.root / 'src/ports/native'
    for name in ('maco_rt.h', 'maco_compress.h'):
        shutil.copy2(native / name, include / name)
    for name in ('maco_core.c', 'plat_ngpc.c'):
        shutil.copy2(native / name, support / name)
    if source.stem.lower() == 'main' and source.parent.name:
        title_source = source.parent.name
    else:
        title_source = source.stem
    title = re.sub(r'[^A-Za-z0-9 _-]', ' ', title_source).upper()[:12].ljust(12)
    (src_dir / 'main.c').write_text(NGPC_MAIN.format(title=title), encoding='ascii')
    output.parent.mkdir(parents=True, exist_ok=True)
    staged = build / 'game.ngc'
    staged.unlink(missing_ok=True)
    run([ngpcraft, 'build', str(build), '-o', str(staged)], config.root)
    if not staged.is_file() or staged.stat().st_size < 128 * 1024:
        raise BuildError('NgpCraft did not produce a 128 KiB Neo Geo Pocket Color ROM')
    data = staged.read_bytes()
    if data[:28] != b' LICENSED BY SNK CORPORATION':
        raise BuildError('Neo Geo Pocket Color ROM is missing the cartridge header')
    shutil.copy2(staged, output)
    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(output.read_bytes(), 'ngpc')
    print(f'Neo Geo Pocket Color: {len(data):,} bytes, view 160x152, '
          f'{translator.array_cells} array cells')


def msdos(config, source, pcode, output):
    """MS-DOS (32-bit DJGPP + Allegro 4): RGB565 software framebuffer and PCM WAV/OGG/MP3."""
    if output.suffix.lower() != '.exe':
        raise BuildError('msdos: output must be .exe or .pcode.')
    djgpp = config.directory('djgpp', '.toolchain/djgpp/djgpp', 'bin/i586-pc-msdosdjgpp-gcc' + ('.exe' if config.host == 'windows' else ''))
    allegro = config.directory('allegro4', '.toolchain/allegro4/DOSlegro-main', 'lib/liballeg.a')
    if not (allegro / 'include' / 'allegro.h').is_file():
        raise BuildError(f'Missing Allegro 4 headers in {allegro / "include"}')
    suffix = '.exe' if config.host == 'windows' else ''
    cc = require_file(djgpp / 'bin' / ('i586-pc-msdosdjgpp-gcc' + suffix), 'DJGPP compiler', 'djgpp', config)
    from native_aot import HIGH_RES_ENTITY_CAPS, generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    import hashlib
    build = config.root / 'build/exports/msdos-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    build.mkdir(parents=True, exist_ok=True)
    pcode_bytes = pcode.read_bytes()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'background', 'script_map', 'mode', 'video'}
    entities = HIGH_RES_ENTITY_CAPS['msdos']
    code, program, translator = generate(pcode_bytes, 'msdos', caps, entities, max_array_cells=4096)
    entities = translator.entity_slots
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    try:
        namespace = source.resolve().relative_to(config.root).as_posix()
    except ValueError:
        namespace = source.parent.name + '/' + source.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_' for c in source.stem.upper())[:16].ljust(16)
    (build / 'maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES {entities}\n'
        '#define MACO_VIEW_W 320\n#define MACO_VIEW_H 240\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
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
        '#define maco_set_audio_pan maco_console_set_audio_pan\n' + feature_defines(translator),
        encoding='ascii')
    (build / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n',
        encoding='ascii')
    write_header(build / 'game_console_font.h')
    asset_count = struct.unpack_from('<H', pcode_bytes, 10)[0]
    font_declared = any(pcode_bytes[95 + i * 130] == 5 for i in range(asset_count))
    java = config.tool('java', 'java', 'Java 11+ JDK for font conversion') if font_declared else None
    resources = compile_assets(source, pcode_bytes, build, 'msdos', java=java, native_maps=True)
    if resources['unsupported_audio']:
        print(f'Warning: msdos audio conversion is unavailable; {len(resources["unsupported_audio"])} audio assets will report not loaded.')
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    msdos_src = config.root / 'src/ports/msdos'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['PATH'] = str(djgpp / 'bin') + os.pathsep + env.get('PATH', '')
    flags = [
        '-O2', '-march=i386', '-mtune=i586', '-std=gnu99', '-fgnu89-inline',
        '-Wall', '-Wextra', '-ffunction-sections', '-fdata-sections',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_MSDOS', '-DMACONDO_CONSOLE_PCM',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-DMACONDO_HAS_VIDEO',
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=36',
        '-I' + str(build), '-I' + str(native), '-I' + str(common), '-I' + str(allegro / 'include'),
    ]
    sources = [
        build / 'maco_game.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        msdos_src / 'main_native.c',
        msdos_src / 'backend.c',
        common / 'raster.c',
        common / 'audio.c',
        common / 'video.c',
        common / 'save.c',
        common / 'assets_mac.c',
        msdos_src / 'storage.c',
    ]
    with tempfile.TemporaryDirectory(prefix='.maco-msdos-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.exe'
        objects = []
        for index, src in enumerate(sources):
            obj = build / f'msdos-{index}.o'
            src_flags = [*flags, '-O3', '-fno-math-errno'] if src.name == 'video.c' else flags
            run([cc, *src_flags, '-c', src, '-o', obj], config.root, env)
            objects.append(obj)
        run([cc, '-s', '-Wl,--gc-sections,-Map=' + str(build / 'game.map'),
             '-o', staged, *objects, '-L' + str(allegro / 'lib'), '-lalleg', '-lm'], config.root, env)
        data = staged.read_bytes()
        if len(data) < 64 or data[:2] != b'MZ':
            raise BuildError('DJGPP did not produce an MS-DOS MZ executable')
        stub_path = config.path_value('cwsdstub', '.toolchain/djgpp/cwsdpmi/bin/CWSDSTUB.EXE')
        if stub_path and stub_path.is_file():
            cblp, cp = struct.unpack_from('<HH', data, 2)
            coff_off = (cp - 1) * 512 + cblp if cblp else cp * 512
            if coff_off < len(data) and data[coff_off:coff_off + 2] == b'\x4c\x01':
                data = stub_path.read_bytes() + data[coff_off:]
                staged.write_bytes(data)
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(data, 'msdos')
        os.replace(staged, output)
        from mac_archive import pack_dir_to_mac
        mac_path = output.parent / 'msdos.mac'
        pack_dir_to_mac(build / 'disc' / 'ASSETS', mac_path)
        print(f'MS-DOS: {len(data):,} EXE bytes, msdos.mac {mac_path.stat().st_size:,} B, {resources["graphics_bytes"]:,} gfx bytes, '
              f'{resources["audio_bytes"]:,} audio bytes, {translator.array_cells} array cells')
    print(f'Created native MS-DOS executable: {output}')


def _prepare_native_framebuffer_build(config, port, source, pcode, build_dir, entities=None):
    """Shared AOT, config, save metadata, font and console asset setup for RGB565 ports."""
    from native_aot import HIGH_RES_ENTITY_CAPS, generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header

    build_dir.mkdir(parents=True, exist_ok=True)
    pcode_bytes = pcode.read_bytes()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'background', 'script_map', 'mode', 'video'}
    if port in ('dreamcast', 'saturn', 'n64', 'ps2', 'psp', 'xbox', 'android',
                'gamecube', 'wii', 'nds', '3ds', 'switch', 'portmaster', 'wasm'):
        caps.add('video')
    if entities is None:
        entities = HIGH_RES_ENTITY_CAPS.get(port, 64)
    code, _, translator = generate(pcode_bytes, port, caps, entities, max_array_cells=4096)
    entities = translator.entity_slots
    (build_dir / 'maco_game.c').write_text(code, encoding='ascii')
    try:
        namespace = source.resolve().relative_to(config.root).as_posix()
    except ValueError:
        namespace = source.parent.name + '/' + source.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    raw_title = source.parent.name if source.stem.lower() == 'main' and source.parent.name else source.stem
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_' for c in raw_title.upper())[:24] or 'MACONDO'
    (build_dir / 'maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES {entities}\n'
        '#define MACO_VIEW_W 320\n#define MACO_VIEW_H 240\n'
        # Tiled maps wider than 40 columns (e.g. 180-250 column SMB1-length
        # levels): without this the core clamps actor X and the camera to a
        # 640 px world, so the map stops scrolling after 320 px.
        '#define MACO_PLAT_WORLD_WIDTH 1\n'
        # Without it maco_core.c assumes 2 maps: set_tilemap() ignores every
        # later level and change_level() wraps after the second.
        f'#define MACO_MAP_COUNT {sum(1 for _i, kind, _r in translator.p.assets if kind == 4)}\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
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
        '#define maco_set_audio_pan maco_console_set_audio_pan\n' + feature_defines(translator),
        encoding='ascii',
    )
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n',
        encoding='ascii',
    )
    write_header(build_dir / 'game_console_font.h')
    asset_count = struct.unpack_from('<H', pcode_bytes, 10)[0]
    font_declared = any(pcode_bytes[95 + i * 130] == 5 for i in range(asset_count))
    java = config.tool('java', 'java', 'Java 11+ JDK for font conversion') if font_declared else None
    resources = compile_assets(source, pcode_bytes, build_dir, port, java=java, native_maps=True)
    if resources['unsupported_audio']:
        print(f'Warning: {port} audio conversion is unavailable; {len(resources["unsupported_audio"])} audio assets will report not loaded.')
    return translator, resources, raw_title


def _portmaster_slug(source):
    base = source.parent.name if source.stem.lower() == 'main' and source.parent.name else source.stem
    slug = re.sub(r'[^A-Za-z0-9_-]+', '_', base).strip('_').lower()
    return slug or 'macondo_game'


def portmaster(config, source, pcode, output):
    """PortMaster: aarch64 glibc 2.31 ELF, SDL2 + OpenGL ES 2.0, dynamic resolution (.zip)."""
    if output.suffix.lower() != '.zip':
        raise BuildError('portmaster: output must be .zip or .pcode.')
    default_zig = '.toolchain/zig/zig-windows-x86_64-0.14.0/zig.exe' if config.host == 'windows' else 'zig'
    zig = config.tool('zig', default_zig, 'Zig compiler (for aarch64 glibc 2.31)')
    sysroot = config.directory('portmaster_sysroot', '.toolchain/portmaster/sysroot', 'usr/include/SDL2/SDL.h')
    require_file(sysroot / 'usr/include/GLES2/gl2.h', 'PortMaster GLES2 headers', 'portmaster_sysroot', config)
    if not (sysroot / 'usr/lib/aarch64-linux-gnu/libSDL2.so').is_file():
        raise BuildError(f'Missing aarch64 libSDL2.so in {sysroot / "usr/lib/aarch64-linux-gnu"}')
    if not (sysroot / 'usr/lib/aarch64-linux-gnu/libGLESv2.so').is_file():
        raise BuildError(f'Missing aarch64 libGLESv2.so in {sysroot / "usr/lib/aarch64-linux-gnu"}')

    build = config.root / 'build/exports/portmaster-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = _prepare_native_framebuffer_build(config, 'portmaster', source, pcode, build)
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    pm_src = config.root / 'src/ports/portmaster'
    slug = _portmaster_slug(source)

    env = os.environ.copy()
    zig_cache = build / '.zig-cache'
    zig_cache.mkdir(parents=True, exist_ok=True)
    env['ZIG_LOCAL_CACHE_DIR'] = str(zig_cache)
    env['ZIG_GLOBAL_CACHE_DIR'] = str(zig_cache)

    flags = [
        'cc', '-target', 'aarch64-linux-gnu.2.31',
        '-O2', '-std=gnu99', '-Wall', '-Wextra',
        '-ffunction-sections', '-fdata-sections',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PORTMASTER', '-DMACONDO_CONSOLE_PCM',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-DMACONDO_HAS_VIDEO',
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=37',
        '-I' + str(build), '-I' + str(native), '-I' + str(common),
        '-I' + str(sysroot / 'usr/include'),
        '-I' + str(sysroot / 'usr/include/aarch64-linux-gnu'),
        '-I' + str(sysroot / 'usr/include/SDL2'),
    ]
    sources = [
        build / 'maco_game.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        pm_src / 'main_native.c',
        pm_src / 'backend.c',
        common / 'raster.c',
        common / 'audio.c',
        common / 'video.c',
        common / 'save.c',
        common / 'assets_stdio.c',
        pm_src / 'storage.c',
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-pm-', dir=output.parent) as temporary:
        temp = Path(temporary)
        elf_path = temp / slug
        objects = []
        for index, src in enumerate(sources):
            obj = build / f'pm-{index}.o'
            src_flags = [*flags, '-O3', '-fno-math-errno'] if src.name in ('video.c', 'backend.c') else flags
            run([zig, *src_flags, '-c', src, '-o', obj], config.root, env)
            objects.append(obj)
        run([
            zig, 'cc', '-target', 'aarch64-linux-gnu.2.31',
            '-s', '-Wl,--gc-sections', '-Wl,--as-needed',
            '-Wl,-rpath,$ORIGIN/libs',
            '-o', elf_path, *objects,
            '-L' + str(sysroot / 'usr/lib/aarch64-linux-gnu'),
            '-lSDL2', '-lGLESv2', '-lm', '-lpthread', '-ldl',
        ], config.root, env)
        elf_data = elf_path.read_bytes()
        from console_binary import validate_native_console_artifact, validate_portmaster_elf
        validate_native_console_artifact(elf_data, 'portmaster')
        validate_portmaster_elf(elf_data, max_glibc=(2, 31))

        launch_sh = (
            '#!/bin/bash\n'
            '\n'
            'XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}\n'
            '\n'
            'if [ -d "/opt/system/Tools/PortMaster/" ]; then\n'
            '  controlfolder="/opt/system/Tools/PortMaster"\n'
            'elif [ -d "/opt/tools/PortMaster/" ]; then\n'
            '  controlfolder="/opt/tools/PortMaster"\n'
            'elif [ -d "$XDG_DATA_HOME/PortMaster/" ]; then\n'
            '  controlfolder="$XDG_DATA_HOME/PortMaster"\n'
            'else\n'
            '  controlfolder="/roms/ports/PortMaster"\n'
            'fi\n'
            '\n'
            'source $controlfolder/control.txt\n'
            '[ -f "${controlfolder}/mod_${CFW_NAME}.txt" ] && source "${controlfolder}/mod_${CFW_NAME}.txt"\n'
            'get_controls\n'
            '\n'
            f'GAMEDIR="/$directory/ports/{slug}"\n'
            'cd "$GAMEDIR" || exit 1\n'
            '\n'
            '> "$GAMEDIR/log.txt" && exec > >(tee "$GAMEDIR/log.txt") 2>&1\n'
            '\n'
            'export LD_LIBRARY_PATH="$GAMEDIR/libs:$LD_LIBRARY_PATH"\n'
            'export SDL_GAMECONTROLLERCONFIG="$sdl_controllerconfig"\n'
            'if [ -z "$SDL_GAMECONTROLLERCONFIG_FILE" ] && [ -f "$controlfolder/gamecontrollerdb.txt" ]; then\n'
            '  export SDL_GAMECONTROLLERCONFIG_FILE="$controlfolder/gamecontrollerdb.txt"\n'
            'fi\n'
            'export MACONDO_SAVE_DIR="$GAMEDIR/saves"\n'
            'mkdir -p "$GAMEDIR/saves"\n'
            '\n'
            f'$GPTOKEYB "{slug}" &\n'
            f'command -v pm_platform_helper >/dev/null 2>&1 && pm_platform_helper "$GAMEDIR/{slug}"\n'
            f'./{slug}\n'
            'command -v pm_finish >/dev/null 2>&1 && pm_finish\n'
        )
        manifest = {
            'version': 3,
            'name': f'{slug}.zip',
            'items': [f'{slug}.sh', slug],
            'items_opt': [],
            'attr': {
                'title': raw_title,
                'porter': 'Macondo Game Engine',
                'desc': f'Macondo native PortMaster build ({slug}).',
                'inst': 'Copy to your PortMaster ports directory and launch from Ports.',
                'genres': ['arcade'],
                'arch': ['aarch64'],
                'runtime': None,
            },
        }
        staged_zip = temp / 'portmaster.zip'
        with zipfile.ZipFile(staged_zip, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
            sh_info = zipfile.ZipInfo(f'{slug}.sh')
            sh_info.external_attr = (0o100755 << 16)
            zf.writestr(sh_info, launch_sh.encode('utf-8'))

            bin_info = zipfile.ZipInfo(f'{slug}/{slug}')
            bin_info.external_attr = (0o100755 << 16)
            zf.writestr(bin_info, elf_data)

            zf.writestr(f'{slug}/port.json', json.dumps(manifest, indent=2) + '\n')

            assets_dir = build / 'disc' / 'ASSETS'
            if assets_dir.is_dir():
                for asset_file in sorted(p for p in assets_dir.iterdir() if p.is_file()):
                    zf.write(asset_file, f'{slug}/ASSETS/{asset_file.name}',
                             compress_type=zipfile.ZIP_STORED)

            libs_dir = zipfile.ZipInfo(f'{slug}/libs/')
            libs_dir.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(libs_dir, b'')

            saves_dir = zipfile.ZipInfo(f'{slug}/saves/')
            saves_dir.external_attr = (0o40755 << 16) | 0x10
            zf.writestr(saves_dir, b'')

        os.replace(staged_zip, output)
        print(f'PortMaster (aarch64 glibc 2.31): {len(elf_data):,} ELF bytes, '
              f'{output.stat().st_size:,} ZIP bytes, {resources["graphics_bytes"]:,} gfx bytes, '
              f'{resources["audio_bytes"]:,} audio bytes, {translator.array_cells} array cells')
    print(f'Created native PortMaster bundle: {output}')


def _extract_single_file_wasm(html_text):
    match = re.search(
        r'(?:data:application/(?:wasm|octet-stream);base64,|["\'])(AGFzbQ[A-Za-z0-9+/=]+)',
        html_text,
    )
    if not match:
        raise BuildError('Emscripten single-file output did not embed a WebAssembly binary.')
    wasm_bytes = base64.b64decode(match.group(1))
    if not wasm_bytes.startswith(b'\x00asm\x01\x00\x00\x00'):
        raise BuildError('Embedded WebAssembly payload is missing the \\0asm header.')
    return wasm_bytes


def wasm(config, source, pcode, output):
    """WebAssembly (Emscripten + SDL2): self-contained HTML5/WASM bundle (.html)."""
    if output.suffix.lower() != '.html':
        raise BuildError('wasm: output must be .html or .pcode.')
    suffix = '.bat' if config.host == 'windows' else ''
    default_emsdk = '.toolchain/emsdk/emsdk-4.0.9' if config.host == 'windows' else '.toolchain/emsdk'
    emsdk = config.directory('emsdk', default_emsdk, f'upstream/emscripten/emcc{suffix}')
    emcc = emsdk / 'upstream' / 'emscripten' / f'emcc{suffix}'

    build = config.root / 'build/exports/wasm-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, _ = _prepare_native_framebuffer_build(config, 'wasm', source, pcode, build)
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    wasm_src = config.root / 'src/ports/wasm'

    env = os.environ.copy()
    env['EMSDK'] = str(emsdk)
    env['EM_CACHE'] = str(emsdk / 'upstream' / 'emscripten' / 'cache')
    path_parts = [str(emsdk), str(emsdk / 'upstream' / 'emscripten')]
    node_dirs = sorted((emsdk / 'node').glob('*/bin')) if (emsdk / 'node').is_dir() else []
    if node_dirs:
        env['EMSDK_NODE'] = str(node_dirs[0] / ('node.exe' if config.host == 'windows' else 'node'))
        path_parts.insert(1, str(node_dirs[0]))
    py_dirs = sorted((emsdk / 'python').glob('*')) if (emsdk / 'python').is_dir() else []
    for py_dir in py_dirs:
        py_exe = py_dir / ('python.exe' if config.host == 'windows' else 'bin/python3')
        if py_exe.is_file():
            env['EMSDK_PYTHON'] = str(py_exe)
            break
    env['PATH'] = os.pathsep.join(path_parts) + os.pathsep + env.get('PATH', '')

    flags = [
        '-O2', '-std=gnu99', '-Wall', '-Wextra',
        '-ffunction-sections', '-fdata-sections',
        '-sUSE_SDL=2',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_WASM', '-DMACONDO_CONSOLE_PCM',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-DMACONDO_HAS_VIDEO',
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=38',
        '-I' + str(build), '-I' + str(native), '-I' + str(common),
    ]
    sources = [
        build / 'maco_game.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        wasm_src / 'main_native.c',
        wasm_src / 'backend.c',
        common / 'raster.c',
        common / 'audio.c',
        common / 'video.c',
        common / 'save.c',
        common / 'assets_mac.c',
        wasm_src / 'storage.c',
    ]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-wasm-', dir=output.parent) as temporary:
        temp = Path(temporary)
        staged = temp / 'game.html'
        objects = []
        for index, src in enumerate(sources):
            obj = build / f'wasm-{index}.o'
            src_flags = [*flags, '-O3', '-fno-math-errno'] if src.name in ('video.c', 'backend.c') else flags
            run([emcc, *src_flags, '-c', src, '-o', obj], config.root, env)
            objects.append(obj)
        run([
            emcc, '-O2', '-sUSE_SDL=2', '-sINITIAL_MEMORY=67108864', '-sALLOW_MEMORY_GROWTH=1', '-sSINGLE_FILE=1',
            '-sEXPORTED_RUNTIME_METHODS=["FS","addRunDependency","removeRunDependency"]',
            '-Wl,--gc-sections',
            '--shell-file', str(wasm_src / 'shell.html'),
            '-o', staged, *objects,
        ], config.root, env)
        html_text = staged.read_text(encoding='utf-8')
        wasm_bytes = _extract_single_file_wasm(html_text)
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(wasm_bytes, 'wasm')
        from mac_archive import pack_dir_to_mac
        mac_path = output.parent / 'wasm.mac'
        pack_dir_to_mac(build / 'disc' / 'ASSETS', mac_path)
        # Embed the asset archive as base64 so the exported HTML also runs when
        # opened directly (file://), where fetch('wasm.mac') is blocked. The
        # standalone wasm.mac sidecar is still written for old launchers.
        import base64
        embedded = base64.b64encode(mac_path.read_bytes()).decode('ascii')
        marker = '@@MACONDO_MAC_BASE64@@'
        if marker not in html_text:
            raise BuildError('wasm: shell is missing the embedded asset placeholder')
        html_text = html_text.replace(marker, embedded, 1)
        output.write_text(html_text, encoding='utf-8')
        print(f'WebAssembly: {len(wasm_bytes):,} WASM bytes, {output.stat().st_size:,} HTML bytes, '
              f'wasm.mac {mac_path.stat().st_size:,} B (embedded), '
              f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
              f'{translator.array_cells} array cells')
    print(f'Created native WebAssembly bundle: {output}')


def _output_bytes(output):
    """Size of the exported artifact; directory bundles (.pdx) are summed."""
    if output is None or not output.exists():
        return None
    if output.is_dir():
        return sum(path.stat().st_size for path in output.rglob('*') if path.is_file())
    return output.stat().st_size


def _capacity_line(port, output):
    """Uniform capacity report: final artifact size against the target's ROM/media limit."""
    size = _output_bytes(output)
    if size is None:
        return None
    try:
        from check_console_rom import ROM_LIMITS
    except ImportError:
        ROM_LIMITS = {}
    # Limits enforced by the native exporters themselves (validate_native_8bit_rom,
    # the PC Engine banked image, the SG-1000/Coleco and NES MMC3 builders and
    # build_native_genesis.py) take precedence over the generic table.
    limits = dict(ROM_LIMITS)
    limits.update({'gbc': 8 * 1024 * 1024, 'sms': 4 * 1024 * 1024, 'gg': 4 * 1024 * 1024,
                   'pce': 2560 * 1024, 'sg1000': 32 * 1024, 'coleco': 32 * 1024,
                   'nes': 512 * 1024 + 16, 'genesis': 4 * 1024 * 1024})
    limit = limits.get(port)
    if not limit:
        return f'  capacity: {size:,} B output (no fixed media limit for {port})'
    return f'  capacity: {size:,} / {limit:,} B media limit ({size * 100 / limit:.1f}%)'


def _print_export_summary(port, diag_report=None, error=None, output=None):
    """Print a concise end-of-export summary of optimizations, conversions, or errors."""
    stream = sys.stderr if error is not None else sys.stdout
    print(f'=== Export summary ({port}) ===', file=stream)
    if error is not None:
        print('  status: ERROR', file=stream)
        print(f'  error: {error}', file=stream)
        return
    status = diag_report.get('status', 'OK') if diag_report else 'OK'
    optimizations = []
    warnings = []
    converted = []
    if diag_report:
        converted = list(diag_report.get('converted', []))
        for diag in diag_report.get('diagnostics', []):
            code = diag.get('code', '')
            if code in ('SPRITE_FLIP_DEDUP', 'COMPRESSION_SELECTED', 'MAP_OVERLAY', 'TOP_TILE_CONTRIBUTORS'):
                optimizations.append(diag.get('message', ''))
            elif diag.get('severity') == 'WARN' and code != 'PALETTE_CONVERSIONS':
                warnings.append(diag.get('message', ''))
    # Also surface in-process asset/palette conversions even when --diagnose was omitted.
    if not converted and 'make_native_8bit_assets' in sys.modules:
        ops = list(getattr(sys.modules['make_native_8bit_assets'], 'LAST_PALETTE_CONVERSIONS', []))
        if ops:
            converted = [{'op': op, 'count': ops.count(op)} for op in dict.fromkeys(ops)]
            if status == 'OK':
                status = 'OK_WITH_CONVERSIONS'
    print(f'  status: {status}', file=stream)
    if optimizations:
        print('  optimizations:', file=stream)
        for item in optimizations:
            print(f'    - {item}', file=stream)
    else:
        print('  optimizations: none reported', file=stream)
    if converted:
        total_ops = sum(item.get('count', 1) for item in converted)
        sample = '; '.join(item['op'] for item in converted[:4])
        suffix = ' ...' if len(converted) > 4 else ''
        print(f'  conversions ({total_ops} ops, {len(converted)} kinds): {sample}{suffix}', file=stream)
    else:
        print('  conversions: none', file=stream)
    capacity = _capacity_line(port, output)
    if capacity:
        print(capacity, file=stream)
    for item in warnings:
        print(f'  warning: {item}', file=stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(Path(__file__).resolve().parent.parent / 'maco.config'))
    parser.add_argument('port', choices=['windows', 'linux', 'macos', 'gba', 'genesis', 'snes', 'ps1',
                                        'dreamcast', 'saturn', 'n64', 'jaguar', 'neogeo', 'gb', 'nes',
                                        'gbc', 'sms', 'gg', 'pce', 'sg1000', 'coleco', 'msx', 'atari8',
                                        'atari5200', 'lynx', 'c64', 'wswan',
                                        'zx', 'cpc', 'apple2', 'bbc', 'vic20', 'atari7800',
                                        'ngpc', 'ngp', 'vectrex', 'intv', 'atari2600', 'msdos', 'dos',
                                        'portmaster', 'wasm', 'web', 'emscripten',
                                        'gamecube', 'gc', 'ngc', 'wii', 'nds', 'ds', '3ds', '3dsx',
                                        'switch', 'nx', 'ps2', 'psp', 'xbox', 'android', 'apk',
                                        'pcfx', 'pc-fx', '3do', 'opera', 'ti99', 'ti-99', 'ti994a',
                                        'astrocade', 'bally', 'loopy', 'casio-loopy',
                                        'channelf', 'channel-f', 'ves',
                                        'odyssey2', 'videopac', 'o2',
                                        'xbox360', '360', 'xenon',
                                        'pc88', 'pc-88',
                                        'fmtowns', 'fm-towns', 'towns',
                                        'cdi', 'cd-i',
                                        'pokemini', 'pm', 'coco', 'trs80',
                                        'x68000', 'x68k', 'amiga', 'aga', 'ps3',
                                        'ngage', 'n-gage', 'vita', 'psvita',
                                        'vb', 'virtualboy', 'playdate', 'pd',
                                        'gw_stm32', 'gw-stm32', 'gameandwatch',
                                        'neogeocd', 'ngcd', 'segacd', 'megacd',
                                        'atarist', 'st', 'ste', 'sega32x', '32x',
                                        'svision', 'sv', 'supervision', 'watara', 'arduboy', 'ab', 'pockstat', 'pocketstation', 'pks', 'vmu', 'svmu', 'dcvmu',
                                        'megaduck', 'duck', 'cougarboy', 'plus4', 'c16', 'ted',
                                        'oric', 'atmos', 'oric1', 'x16', 'cx16', 'commanderx16',
                                        'dragon', 'dragon32', 'dragon64', 'd32', 'thomson', 'mo5', 'to7',
                                        'uzebox', 'uze', 'pico', 'segapico', 'c128', 'commodore128',
                                        'msx2', 'samcoupe', 'sam', 'x1', 'sharpx1', 'zxnext', 'next',
                                        'mega65', 'm65', 'cd32', 'amigacd32', 'archimedes', 'arc', 'riscos',
                                        'gp32', 'pc98', 'pc-98', 'pc9801',
                                        'supracan', 'acan', 'superacan', 'vsmile', 'gamecom', 'game.com',
                                        'pippin', 'atmark'])
    parser.add_argument('source', type=Path)
    parser.add_argument('pcode', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--diagnose', action='store_true',
                        help='Run maco_asset_pipeline hardware preflight before invoking the port SDK')
    args = parser.parse_args()
    try:
        config = Config(args.config)
        # Helpers may execute in-process or in subprocesses; use the same
        # explicit configuration even when invoked from another directory.
        os.environ['MACO_BUILD_CONFIG'] = str(config.path)
        os.environ['MACO_TARGET_PORT'] = args.port
        source, pcode, output = (path.resolve() for path in (args.source, args.pcode, args.output))
        os.chdir(config.root)
        if not source.is_file():
            raise BuildError(f'Missing source file: {source}')
        if not pcode.is_file():
            raise BuildError(f'Missing P-code file: {pcode}')
        aliases = {'dos': 'msdos', 'web': 'wasm', 'emscripten': 'wasm',
                   'gc': 'gamecube', 'ngc': 'gamecube', 'ds': 'nds',
                   '3dsx': '3ds', 'nx': 'switch', 'apk': 'android',
                   'pc-fx': 'pcfx', 'opera': '3do', 'ti-99': 'ti99', 'ti994a': 'ti99',
                   'bally': 'astrocade', 'casio-loopy': 'loopy',
                   'channel-f': 'channelf', 'ves': 'channelf',
                   'videopac': 'odyssey2', 'o2': 'odyssey2',
                   '360': 'xbox360', 'xenon': 'xbox360',
                   'pc-88': 'pc88', 'fm-towns': 'fmtowns', 'towns': 'fmtowns',
                   'cd-i': 'cdi', 'pm': 'pokemini', 'trs80': 'coco',
                   'x68k': 'x68000', 'aga': 'amiga',
                   'n-gage': 'ngage', 'psvita': 'vita', 'virtualboy': 'vb',
                   'pd': 'playdate', 'gw-stm32': 'gw_stm32', 'gameandwatch': 'gw_stm32',
                   'ngcd': 'neogeocd', 'megacd': 'segacd', 'st': 'atarist',
                   'ste': 'atarist', '32x': 'sega32x',
                   'sv': 'svision', 'supervision': 'svision', 'watara': 'svision',
                   'ab': 'arduboy', 'pocketstation': 'pockstat', 'pks': 'pockstat', 'svmu': 'vmu', 'dcvmu': 'vmu',
                   'duck': 'megaduck', 'cougarboy': 'megaduck',
                   'c16': 'plus4', 'ted': 'plus4',
                   'atmos': 'oric', 'oric1': 'oric', 'cx16': 'x16', 'commanderx16': 'x16',
                   'dragon32': 'dragon', 'dragon64': 'dragon', 'd32': 'dragon',
                   'mo5': 'thomson', 'to7': 'thomson', 'uze': 'uzebox',
                   'segapico': 'pico', 'commodore128': 'c128', 'sam': 'samcoupe',
                   'sharpx1': 'x1', 'next': 'zxnext', 'm65': 'mega65',
                   'amigacd32': 'cd32', 'arc': 'archimedes', 'riscos': 'archimedes',
                   'pc-98': 'pc98', 'pc9801': 'pc98',
                   'acan': 'supracan', 'superacan': 'supracan', 'game.com': 'gamecom',
                   'atmark': 'pippin'}
        args.port = aliases.get(args.port, args.port)
        diag_report = None
        if args.diagnose:
            from maco_asset_pipeline import AssetPipelineError, diagnose_project
            diag_dir = config.root / 'build' / 'exports' / args.port / 'diagnostics'
            try:
                diag_report = diagnose_project(args.port, source, diag_dir, pcode=pcode)
            except AssetPipelineError as error:
                raise BuildError(str(error)) from error
            if diag_report['status'] == 'ERROR':
                raise BuildError(f'Asset diagnostic failed for {args.port}; see {diag_dir / "maco_hw_caps.json"}')
        if args.port in ('windows', 'linux', 'macos'):
            desktop(config, args.port, source, pcode, output)
        elif args.port in ('vectrex', 'intv', 'atari2600', 'vsmile', 'gamecom'):
            from build_nano import build as build_nano
            build_nano(pcode.read_bytes(), args.port, output, source=source)
        elif args.port == 'msx':
            msx(config, source, pcode, output)
        elif args.port == 'c64':
            c64(config, source, pcode, output)
        elif args.port in ('atari8', 'atari5200'):
            atari_family(config, args.port, source, pcode, output)
        elif args.port == 'lynx':
            lynx(config, source, pcode, output)
        elif args.port == 'wswan':
            wswan(config, source, pcode, output)
        elif args.port == 'vic20':
            vic20(config, source, pcode, output)
        elif args.port == 'apple2':
            apple2(config, source, pcode, output)
        elif args.port == 'bbc':
            bbc(config, source, pcode, output)
        elif args.port == 'zx':
            zx(config, source, pcode, output)
        elif args.port == 'cpc':
            cpc(config, source, pcode, output)
        elif args.port == 'atari7800':
            atari7800(config, source, pcode, output)
        elif args.port in ('ngpc', 'ngp'):
            ngpc(config, source, pcode, output)
        elif args.port == 'msdos':
            msdos(config, source, pcode, output)
        elif args.port == 'portmaster':
            portmaster(config, source, pcode, output)
        elif args.port == 'wasm':
            wasm(config, source, pcode, output)
        elif args.port in ('gamecube', 'wii', 'nds', '3ds', 'switch'):
            from build_devkit_ports import build as build_devkit
            build_devkit(config, args.port, source, pcode, output, run, BuildError,
                         _prepare_native_framebuffer_build)
        elif args.port in ('ps2', 'psp', 'xbox', 'android'):
            from build_next_ports import build as build_next
            build_next(config, args.port, source, pcode, output, run, BuildError,
                       _prepare_native_framebuffer_build)
        elif args.port == 'pcfx':
            from build_phase5_ports import build_phase5_port
            build_phase5_port('pcfx', output, config=config,
                              source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port == '3do':
            from build_phase5_ports import build_phase5_port
            build_phase5_port(args.port, output, config=config,
                              source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port in ('ti99', 'astrocade', 'loopy', 'channelf', 'odyssey2'):
            from build_phase5_ports import build_phase5_port
            native_ports = ('ti99', 'astrocade', 'loopy', 'channelf', 'odyssey2')
            build_phase5_port(args.port, output, config=config,
                              source_path=source if args.port in native_ports else None,
                              pcode_bytes=pcode.read_bytes() if args.port in native_ports else None)
        elif args.port == 'fmtowns':
            from build_phase4_ports import build_fmtowns_iso
            build_fmtowns_iso(output, source, pcode.read_bytes(), config=config)
        elif args.port == 'pc88':
            from build_phase4_ports import build_pc88_d88
            build_pc88_d88(output, source, pcode.read_bytes(), config=config)
        elif args.port == 'cdi':
            from build_phase4_ports import build_cdi_cue
            build_cdi_cue(output, config=config,
                          source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port == 'xbox360':
            from build_phase4_ports import build_phase4_port
            build_phase4_port(args.port, output, config=config,
                              source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port in ('pokemini', 'coco', 'ps3'):
            from build_phase3_ports import build_phase3_port
            build_phase3_port(args.port, output, config=config,
                              source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port in ('amiga', 'x68000'):
            from build_phase3_ports import build_phase3_port
            build_phase3_port(args.port, output, config=config,
                              source_path=source, pcode_bytes=pcode.read_bytes())
        elif args.port in ('ngage', 'vita', 'vb', 'playdate', 'gw_stm32'):
            from build_phase2_ports import build_phase2_port
            build_phase2_port(args.port, source, pcode.read_bytes(), output, config=config)
        elif args.port in ('svision', 'arduboy', 'pockstat', 'vmu'):
            from build_level1_ports import build as build_level1
            build_level1(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('megaduck', 'plus4', 'oric', 'x16', 'dragon', 'thomson', 'uzebox'):
            from build_level2_ports import build as build_level2
            build_level2(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('pico', 'c128', 'msx2', 'samcoupe', 'x1', 'zxnext', 'mega65'):
            from build_level3_ports import build as build_level3
            build_level3(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('cd32', 'archimedes', 'gp32', 'pc98'):
            from build_level4_ports import build as build_level4
            build_level4(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('supracan', 'pippin'):
            from build_level5_ports import build as build_level5
            build_level5(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('neogeocd', 'segacd', 'atarist', 'sega32x'):
            from build_phase1_ports import build_phase1_port
            build_phase1_port(args.port, source, pcode.read_bytes(), output, config=config)
        elif args.port in ('gb', 'nes'):
            native_8bit(config, args.port, source, pcode, output)
        elif args.port in NATIVE_CONSOLES:
            native_console(config, args.port, source, pcode, output)
        elif args.port == 'jaguar' and output.suffix == '.project':
            # Diagnostic-only legacy VM project; never used for the normal .cof ROM export.
            from build_console_ports import build
            build(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('jaguar', 'sg1000', 'coleco'):
            from build_native_platforms import build
            build(config, args.port, source, pcode, output, run, BuildError)
        elif args.port in ('dreamcast', 'saturn', 'n64', 'neogeo'):
            from build_console_ports import build
            build(config, args.port, source, pcode, output, run, BuildError)
        else:
            {'gba': gba, 'genesis': genesis, 'snes': snes, 'ps1': ps1}[args.port](config, source, pcode, output)
    except (BuildError, configparser.Error, OSError, ValueError) as error:
        print(f'Error: {error}', file=sys.stderr)
        _print_export_summary(args.port, error=error)
        return 1
    _print_export_summary(args.port, diag_report=diag_report, output=output)
    return 0


if __name__ == '__main__':
    sys.exit(main())



