#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build the native PlayStation 2, PSP, Xbox and Android ports.

All four targets use the shared 320x240 RGB565 software rasterizer from
src/ports/{native,common}.  The AOT exporter emits the game as native C; no
P-code interpreter or VM source is linked.  Per-port backends only provide the
platform video, input, audio and storage glue.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from xbox_iso import XisoError, create_xiso

PORTS = {
    'ps2': {'id': 44, 'macro': 'PS2', 'suffix': '.iso', 'title': 'PlayStation 2'},
    'psp': {'id': 45, 'macro': 'PSP', 'suffix': '.pbp', 'title': 'PlayStation Portable'},
    'xbox': {'id': 46, 'macro': 'XBOX', 'suffix': '.xbe', 'title': 'Xbox'},
    'android': {'id': 47, 'macro': 'ANDROID', 'suffix': '.apk', 'title': 'Android'},
}

COMMON_SOURCES = ('maco_game.c', 'maco_core.c', 'plat_console.c',
                  'backend.c', 'text.c', 'raster.c', 'audio.c', 'save.c',
                  'storage.c', 'main_native.c')


def _exe(config):
    return '.exe' if config.host == 'windows' else ''


def _tool(config, key, default, label):
    return config.tool(key, default, label)


def _require(path, label, key, error):
    if not path.is_file():
        raise error(f'Missing {label}: {path}. Run tools/setup_next_ports.py or set {key} in maco.config.')
    return path


def _sources(config, port, build):
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    port_src = config.root / 'src/ports' / port
    sources = [
        build / 'maco_game.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        port_src / 'backend.c',
        common / 'text.c',
        common / 'raster.c',
        common / 'audio.c',
        common / 'video.c',
        common / 'save.c',
        port_src / 'storage.c',
        port_src / 'main_native.c',
    ]
    if port == 'ps2':
        sources.append(port_src / 'disc.c')
    elif port in ('android', 'psp'):
        sources.append(port_src / 'assets.c')
    elif port == 'xbox':
        sources.append(common / 'assets_stdio.c')
    return sources


def _write_psp_mpar(assets_dir: Path, psar_path: Path) -> int:
    """Pack external PSP resources into an MPAR archive for DATA.PSAR."""
    import struct
    files = sorted(p for p in assets_dir.iterdir() if p.is_file()) if assets_dir.is_dir() else []
    header_size = 8 + 32 * len(files)
    data_offset = (header_size + 15) & ~15
    table = bytearray(struct.pack('<4sI', b'MPAR', len(files)))
    body = bytearray(data_offset - header_size)
    cursor = data_offset
    for path in files:
        blob = path.read_bytes()
        rel = f'ASSETS/{path.name}'.encode('ascii')
        if len(rel) >= 24:
            raise ValueError(f'PSP asset path too long for MPAR table: {rel!r}')
        table.extend(struct.pack('<24sII', rel.ljust(24, b'\x00'), cursor, len(blob)))
        body.extend(blob)
        pad = (-len(blob)) % 16
        if pad:
            body.extend(b'\x00' * pad)
        cursor += len(blob) + pad
    psar_path.write_bytes(bytes(table) + bytes(body))
    return len(files)


def _flags(config, port, build, extra=()):
    info = PORTS[port]
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    port_src = config.root / 'src/ports' / port
    return [
        '-O2', '-std=gnu99', '-Wall', '-Wextra',
        '-ffunction-sections', '-fdata-sections',
        *extra,
        '-DMACONDO_NATIVE_AOT', f'-DMACONDO_NATIVE_{info["macro"]}',
        '-DMACONDO_CONSOLE_PCM', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_HAS_VIDEO',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        f'-DMACONDO_TARGET_PORT={info["id"]}',
        '-I' + str(build), '-I' + str(native), '-I' + str(common),
        '-I' + str(port_src),
    ]


def _publish(config, artifact, output, suffix, error):
    if not artifact.is_file():
        raise error(f'Expected {suffix} was not produced: {artifact}')
    output.parent.mkdir(parents=True, exist_ok=True)
    staged = output.with_name('.maco-' + output.name)
    try:
        shutil.copy2(artifact, staged)
        os.replace(staged, output)
    finally:
        staged.unlink(missing_ok=True)


def _compile_objects(config, run, compiler, flags, sources, build, env=None):
    objects = []
    for index, source in enumerate(sources):
        obj = build / f'native-{index}.o'
        src_flags = [*flags, '-O3'] if source.name == 'video.c' else flags
        if env is None:
            run([str(compiler), *src_flags, '-c', str(source), '-o', str(obj)], config.root)
        else:
            command = [str(compiler), *src_flags, '-c', str(source), '-o', str(obj)]
            print('+ ' + ' '.join(str(arg) for arg in command), flush=True)
            result = subprocess.run(command, cwd=config.root, env=env,
                                    capture_output=True, text=True, errors='replace')
            if result.stdout:
                print(result.stdout, end='', flush=True)
            if result.stderr:
                print(result.stderr, end='', file=sys.stderr, flush=True)
            if result.returncode:
                raise RuntimeError(f'Compile failed for {source} (exit {result.returncode})')
        objects.append(obj)
    return objects


def _write_irx_header(irx: Path, header: Path) -> None:
    data = irx.read_bytes()
    lines = ['/* Generated from audsrv.irx: embedded PS2 IOP module. */',
             '#pragma once', '#include <stddef.h>',
             # SifExecModuleBuffer loads the module in place; keep the IRX data
             # 16-byte aligned for the IOP loader.
             f'static const unsigned char macondo_audsrv_irx[{len(data)}] __attribute__((aligned(16))) = {{']
    for i in range(0, len(data), 16):
        lines.append('    ' + ','.join(f'0x{b:02x}' for b in data[i:i + 16]) + ',')
    lines += ['};', f'#define MACONDO_AUDSRV_IRX_SIZE {len(data)}', '']
    header.write_text('\n'.join(lines), encoding='ascii')


def _write_ps2_iso(config, elf: Path, output: Path, error):
    """Create the bootable CD/DVD ISO9660 image with external PS2 resources."""
    xorriso = Path(config.path_value('xorrisofs',
                    '.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe'))
    if not xorriso.is_file():
        candidate = Path(str(xorriso) + '.exe')
        if candidate.is_file():
            xorriso = candidate
    if not xorriso.is_file():
        raise error(f'Missing xorrisofs for PS2 disc image: {xorriso}. Configure xorrisofs in maco.config.')
    assets = elf.parent / 'disc' / 'ASSETS'
    if not (assets / 'GRAPHICS.BIN').is_file() or not (assets / 'AUDIO.BIN').is_file():
        raise error(f'Missing PS2 disc resources in {assets} (expected GRAPHICS.BIN and AUDIO.BIN).')
    iso = output.with_suffix('.iso')
    staging = elf.parent / 'iso-stage'
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    try:
        (staging / 'SYSTEM.CNF').write_bytes(
            b'BOOT2 = cdrom0:\\BOOT.ELF;1\r\nVER = 1.00\r\nVMODE = NTSC\r\n')
        shutil.copy2(elf, staging / 'BOOT.ELF')
        shutil.copytree(assets, staging / 'ASSETS')
        staged_iso = staging / 'MACONDO.ISO'
        command = [str(xorriso), '--norock', '-iso-level', '1', '-pad', '-V', 'MACONDO',
                   '-graft-points', '-o', str(staged_iso), 'SYSTEM.CNF', 'BOOT.ELF',
                   'ASSETS/=ASSETS/']
        result = subprocess.run(command, cwd=staging, capture_output=True, text=True,
                                errors='replace')
        if result.returncode or not staged_iso.is_file():
            raise error('PS2 ISO creation failed:\n' + (result.stderr or result.stdout))
        with staged_iso.open('rb') as fp:
            fp.seek(16 * 2048)
            pvd = fp.read(6)
        if len(pvd) < 6 or pvd[1:6] != b'CD001':
            raise error(f'PS2 ISO validation failed (missing ISO9660 CD001 signature): {staged_iso}')
        _publish(config, staged_iso, iso, '.iso', error)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    print(f'Created PS2 disc image with external resources: {iso}')
    return iso


def build_ps2(config, source, pcode, output, run, error, prepare):
    info = PORTS['ps2']
    if output.suffix.lower() != '.iso':
        raise error('ps2: output must be .iso or .pcode.')
    exe = _exe(config)
    root = config.directory('ps2dev', '.toolchain/ps2dev', 'ee/bin')
    sdk = root / 'ps2sdk'
    gskit = root / 'gsKit'
    cc = root / 'ee' / 'bin' / f'mips64r5900el-ps2-elf-gcc{exe}'
    _require(cc, 'EE compiler', 'ps2dev', error)
    _require(sdk / 'ee' / 'lib' / 'libkernel.a', 'PS2SDK EE libraries', 'ps2dev', error)
    _require(sdk / 'ee' / 'lib' / 'libcdvd.a', 'PS2SDK libcdvd', 'ps2dev', error)
    _require(gskit / 'lib' / 'libgskit.a', 'gsKit', 'ps2dev', error)
    irx = sdk / 'iop' / 'irx' / 'audsrv.irx'
    _require(irx, 'audsrv IOP module', 'ps2dev', error)

    build = config.root / 'build/exports/ps2-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, 'ps2', source, pcode, build)
    _write_irx_header(irx, build / 'maco_audsrv_irx.h')
    if resources.get('asset_storage') != 'disc':
        raise error('ps2: expected external disc assets (asset_storage=disc).')

    flags = _flags(config, 'ps2', build, [
        '-D_EE', '-G0',
        '-DMACONDO_DISC_EXTERNAL_ASSETS',
        '-I' + str(sdk / 'ee' / 'include'),
        '-I' + str(sdk / 'common' / 'include'),
        '-I' + str(gskit / 'include'),
    ])
    env = os.environ.copy()
    env['PS2DEV'] = str(root)
    env['PS2SDK'] = str(sdk)
    env['GSKIT'] = str(gskit)
    paths = [root / 'ee' / 'bin', root / 'bin', sdk / 'bin',
             config.root / '.toolchain/mingw/mingw64/bin']
    env['PATH'] = os.pathsep.join(str(p) for p in paths) + os.pathsep + env.get('PATH', '')
    objects = _compile_objects(config, run, cc, flags, _sources(config, 'ps2', build), build, env)

    elf = build / 'macondo.elf'
    run([
        str(cc), f'-T{sdk / "ee" / "startup" / "linkfile"}',
        '-Wl,-zmax-page-size=128', '-Wl,--gc-sections',
        '-Wl,-Map=' + str(build / 'macondo.map'), '-o', str(elf),
        *map(str, objects),
        '-L' + str(sdk / 'ee' / 'lib'), '-L' + str(gskit / 'lib'),
        '-Wl,--start-group', '-lgskit', '-lgskit_toolkit', '-ldmakit',
        '-laudsrv', '-lcdvd', '-lpad', '-lpatches', '-lm', '-lc', '-lkernel',
        '-Wl,--end-group',
    ], config.root, env)

    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(elf.read_bytes(), 'ps2')
    iso = _write_ps2_iso(config, elf, output, error)
    print(f'PlayStation 2: {iso.stat().st_size:,} ISO bytes, {elf.stat().st_size:,} BOOT.ELF bytes, '
          f'{resources["graphics_bytes"]:,} external gfx bytes, '
          f'{resources["audio_bytes"]:,} external audio bytes, '
          f'{resources.get("video_bytes", 0):,} external video bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native PlayStation 2 CD/DVD image: {iso}')


def build_psp(config, source, pcode, output, run, error, prepare):
    info = PORTS['psp']
    if output.suffix.lower() != '.pbp':
        raise error('psp: output must be .pbp or .pcode.')
    exe = _exe(config)
    root = config.directory('pspdev', '.toolchain/pspdev', f'bin/psp-gcc{exe}')
    cc = root / 'bin' / f'psp-gcc{exe}'
    fixup = root / 'bin' / f'psp-fixup-imports{exe}'
    strip = root / 'bin' / f'psp-strip{exe}'
    mksfo = root / 'bin' / f'mksfo{exe}'
    pack = root / 'bin' / f'pack-pbp{exe}'
    _require(cc, 'PSP compiler', 'pspdev', error)
    _require(fixup, 'psp-fixup-imports', 'pspdev', error)
    _require(mksfo, 'mksfo', 'pspdev', error)
    _require(pack, 'pack-pbp', 'pspdev', error)
    _require(root / 'psp' / 'sdk' / 'lib' / 'libpspgu.a', 'PSP GU library', 'pspdev', error)

    build = config.root / 'build/exports/psp-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, 'psp', source, pcode, build)
    flags = _flags(config, 'psp', build, [
        '-D_PSP_FW_VERSION=660', '-G0',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-I' + str(root / 'psp' / 'sdk' / 'include'),
    ])
    env = os.environ.copy()
    env['PSPDEV'] = str(root)
    env['PATH'] = os.pathsep.join([str(root / 'bin'), str(root / 'psp' / 'bin')]) + os.pathsep + env.get('PATH', '')
    objects = _compile_objects(config, run, cc, flags, _sources(config, 'psp', build), build, env)

    elf = build / 'macondo.elf'
    # Do not pass -Wl,--gc-sections for PSP: with pspdev 15.2.0 it drops
    # .lib.ent/.rodata.sceNid and fills .sceStub.text with relocation data, so
    # the first imported call jumps into garbage (PPSSPP Bad Execution Address).
    run([
        str(cc), '-Wl,-Map=' + str(build / 'macondo.map'),
        '-o', str(elf), *map(str, objects),
        '-L' + str(root / 'psp' / 'sdk' / 'lib'), '-L' + str(root / 'psp' / 'lib'),
        '-lpspgu', '-lpspgum', '-lpspctrl', '-lpspaudio', '-lpsprtc',
        '-lpspdisplay', '-lpspge', '-lpspkernel', '-lm',
    ], config.root, env)
    # Newer pspdev resolves userland imports through .lib.stub; the legacy
    # fixup tool is a no-op for such ELFs and reports "no nid section".
    fixed = subprocess.run([str(fixup), str(elf)], cwd=config.root, env=env,
                           capture_output=True, text=True, errors='replace')
    if fixed.returncode:
        print(f'Note: psp-fixup-imports skipped: {(fixed.stderr or fixed.stdout).strip()}')
    stripped = elf
    run([str(strip), str(elf)], config.root, env)

    title = re.sub(r'[^ -~]', '_', (raw_title or 'Macondo'))[:52] or 'Macondo'
    sfo = build / 'PARAM.SFO'
    pbp = build / 'EBOOT.PBP'
    psar = build / 'DATA.PSAR'
    psar_count = _write_psp_mpar(build / 'disc' / 'ASSETS', psar)
    psar_arg = str(psar) if psar_count else 'NULL'
    run([str(mksfo), title, str(sfo)], config.root, env)
    run([str(pack), str(pbp), str(sfo), 'NULL', 'NULL', 'NULL', 'NULL',
         'NULL', str(stripped), psar_arg], config.root, env)

    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(elf.read_bytes(), 'psp')
    _publish(config, pbp, output, info['suffix'], error)
    print(f'PlayStation Portable: {pbp.stat().st_size:,} PBP bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native PlayStation Portable EBOOT: {output}')


def _find_bash(config):
    candidates = []
    configured = config.value('next_bash', '')
    if configured:
        path = Path(configured).expanduser()
        candidates.append(path if path.is_absolute() else config.root / path)
    candidates += [config.root / '.toolchain/devkitPro/msys2/usr/bin/bash.exe',
                   Path(r'C:\Program Files\Git\bin\bash.exe'),
                   Path(r'C:\Program Files\Git\usr\bin\bash.exe')]
    found = shutil.which('bash')
    if found:
        candidates.append(Path(found))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _msys_path(path):
    p = Path(path).resolve()
    drive = p.drive.rstrip(':').lower()
    if drive and len(drive) == 1:
        rest = p.as_posix()[len(p.drive):]
        return f'/{drive}{rest}'
    return p.as_posix()


def _clean_xbox_objects(sources, build):
    for source in sources:
        source.with_suffix('.obj').unlink(missing_ok=True)
        source.with_suffix('.c.d').unlink(missing_ok=True)
    (build / 'maco_game.obj').unlink(missing_ok=True)
    (build / 'maco_game.c.d').unlink(missing_ok=True)


def _write_xiso(config, xbe, output):
    """Write the xemu disc companion for an nxdk XBE build.

    The .xbe remains the primary homebrew artifact; xemu needs an xISO that
    contains default.xbe.  A missing packer is a note, not a build failure, so
    the XBE still works on hardware and in Cxbx-Reloaded.
    """
    iso = Path(output).with_suffix('.iso')
    try:
        create_xiso(config, xbe.parent, iso)
    except XisoError as error:
        print(f'Note: Xbox xISO not created ({error}). '
              'Run tools/setup_next_ports.py to build extract-xiso.', file=sys.stderr)
        return None
    print(f'Created Xbox xISO for xemu: {iso}')
    return iso


def build_xbox(config, source, pcode, output, run, error, prepare):
    info = PORTS['xbox']
    if output.suffix.lower() != '.xbe':
        raise error('xbox: output must be .xbe or .pcode.')
    nxdk = config.directory('nxdk', '.toolchain/next/xbox/nxdk', 'Makefile')
    bash = _find_bash(config)
    if bash is None:
        raise error('xbox: a MINGW64-compatible bash is required. Install Git for Windows or set next_bash.')
    msys_make = bash.with_name('make.exe')
    make = msys_make if msys_make.is_file() else _tool(config, 'make', 'make', 'GNU make')

    build = config.root / 'build/exports/xbox-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, 'xbox', source, pcode, build)
    project = build / 'nxdk-project'
    project.mkdir(parents=True, exist_ok=True)
    sources = _sources(config, 'xbox', build)
    cflags = [flag.replace('\\', '/') for flag in _flags(config, 'xbox', build, [
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
    ]) if not flag.startswith('-std=')]
    cflags = ['-O3' if flag == '-O2' else flag for flag in cflags] + ['-fno-math-errno']
    title = re.sub(r'[^ -~]', '_', (raw_title or 'Macondo'))[:40] or 'Macondo'
    relative_sources = ['$(CURDIR)/' + os.path.relpath(p, project).replace('\\', '/') for p in sources]
    makefile = [
        f'XBE_TITLE = {title}',
        'NXDK_DIR ?= ' + _msys_path(nxdk),
        'NXDK_SDL = y',
        'OUTPUT_DIR = bin',
        'SRCS = ' + ' \\\n       '.join(relative_sources),
        'NXDK_CFLAGS += ' + ' '.join(cflags),
        'include $(NXDK_DIR)/Makefile',
        'NXDK_CFLAGS := $(filter-out -DUSBH_USE_EXTERNAL_CONFIG=%,$(NXDK_CFLAGS))',
        "NXDK_CFLAGS += '-DUSBH_USE_EXTERNAL_CONFIG=<usbh_config_xbox.h>'",
        'NXDK_CXXFLAGS := $(filter-out -DUSBH_USE_EXTERNAL_CONFIG=%,$(NXDK_CXXFLAGS))',
        "NXDK_CXXFLAGS += '-DUSBH_USE_EXTERNAL_CONFIG=<usbh_config_xbox.h>'",
        '',
    ]
    (project / 'Makefile').write_text('\n'.join(makefile), encoding='utf-8')
    _clean_xbox_objects(sources, build)

    llvm = config.path_value('llvm', '.toolchain/next/llvm')
    flex = config.path_value('winflexbison', '.toolchain/next/winflexbison')
    env = os.environ.copy()
    path_parts = [nxdk / 'bin', config.root / '.toolchain/mingw/mingw64/bin', project]
    if llvm and llvm.is_dir():
        path_parts.append(llvm / 'bin')
    if flex and flex.is_dir():
        path_parts.append(flex)
    path_text = ':'.join(_msys_path(p) for p in path_parts)
    env['PATH'] = os.pathsep.join(str(p) for p in path_parts) + os.pathsep + env.get('PATH', '')
    env['NXDK_DIR'] = str(nxdk)
    env['MSYSTEM'] = 'MINGW64'
    env.pop('CC', None)
    env.pop('CXX', None)
    script = (
        'set -e; '
        'export MSYSTEM=MINGW64; '
        f'export NXDK_DIR="{_msys_path(nxdk)}"; '
        f'export PATH="{path_text}:$PATH"; '
        f'unset CC CXX; '
        f'cd "{_msys_path(project)}"; '
        f'"{_msys_path(make)}" SHELL=/usr/bin/bash -j2'
    )
    try:
        run([str(bash), '-lc', script], config.root, env)
        xbe = project / 'bin' / 'default.xbe'
        if not xbe.is_file():
            raise error(f'xbox: nxdk did not produce {xbe}')
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(xbe.read_bytes(), 'xbox')
        assets_src = build / 'disc' / 'ASSETS'
        if assets_src.is_dir():
            xbe_assets = xbe.parent / 'ASSETS'
            if xbe_assets.exists():
                shutil.rmtree(xbe_assets)
            shutil.copytree(assets_src, xbe_assets)
        _publish(config, xbe, output, info['suffix'], error)
        if assets_src.is_dir():
            out_assets = output.parent / 'ASSETS'
            if out_assets.exists():
                shutil.rmtree(out_assets)
            shutil.copytree(assets_src, out_assets)
        _write_xiso(config, xbe, output)
    finally:
        _clean_xbox_objects(sources, build)
    print(f'Xbox: {xbe.stat().st_size:,} XBE bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native Xbox executable: {output}')


def _find_build_tools(sdk: Path) -> Path:
    candidates = sorted((sdk / 'build-tools').glob('*'))
    for candidate in reversed(candidates):
        if (candidate / 'aapt2.exe').is_file() or (candidate / 'aapt2').is_file():
            return candidate
    raise FileNotFoundError(sdk / 'build-tools')


def _find_platform(sdk: Path) -> Path:
    candidates = sorted((sdk / 'platforms').glob('android-*'))
    for candidate in reversed(candidates):
        if (candidate / 'android.jar').is_file():
            return candidate
    raise FileNotFoundError(sdk / 'platforms')


def _apk_manifest(build: Path, title: str, package: str) -> Path:
    manifest = f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{package}">
    <uses-sdk android:minSdkVersion="24" android:targetSdkVersion="36" />
    <uses-feature android:glEsVersion="0x00020000" android:required="true" />
    <application android:label="{title}" android:hasCode="false"
        android:allowBackup="false" android:extractNativeLibs="true">
        <activity android:name="android.app.NativeActivity"
            android:configChanges="orientation|keyboardHidden|screenSize"
            android:screenOrientation="landscape"
            android:exported="true">
            <meta-data android:name="android.app.lib_name" android:value="macondo" />
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
'''
    path = build / 'AndroidManifest.xml'
    path.write_text(manifest, encoding='utf-8')
    return path


def _android_keystore(config, error):
    java = Path(config.tool('java', 'java', 'Java 11+'))
    keytool = java.with_name('keytool.exe' if os.name == 'nt' else 'keytool')
    if not keytool.is_file():
        keytool = Path(shutil.which('keytool') or keytool)
    if not keytool.is_file():
        raise error('android: keytool is required to create the debug signing key. Install a JDK or set java in maco.config.')
    keystore = config.root / '.toolchain/next/android/debug.keystore'
    if not keystore.is_file():
        keystore.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            str(keytool), '-genkeypair', '-v', '-keystore', str(keystore),
            '-storepass', 'android', '-alias', 'androiddebugkey',
            '-keypass', 'android', '-keyalg', 'RSA', '-keysize', '2048',
            '-validity', '10000', '-dname', 'CN=Android Debug,O=Android,C=US',
        ], check=True, cwd=config.root)
    return keystore


def build_android(config, source, pcode, output, run, error, prepare):
    info = PORTS['android']
    if output.suffix.lower() != '.apk':
        raise error('android: output must be .apk or .pcode.')
    exe = _exe(config)
    ndk = config.directory('android_ndk', '.toolchain/android-ndk-r30',
                           'toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe')
    sdk = config.directory('android_sdk', '.toolchain/android-sdk', 'build-tools')
    toolchain = ndk / 'toolchains/llvm/prebuilt/windows-x86_64'
    cc = toolchain / 'bin' / f'clang{exe}'
    _require(cc, 'Android NDK clang', 'android_ndk', error)
    build_tools = _find_build_tools(sdk)
    platform = _find_platform(sdk)
    aapt2 = build_tools / ('aapt2.exe' if os.name == 'nt' else 'aapt2')
    zipalign = build_tools / ('zipalign.exe' if os.name == 'nt' else 'zipalign')
    apksigner = build_tools / 'lib' / 'apksigner.jar'
    _require(aapt2, 'aapt2', 'android_sdk', error)
    _require(platform / 'android.jar', 'Android platform', 'android_sdk', error)

    build = config.root / 'build/exports/android-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, 'android', source, pcode, build)
    flags = _flags(config, 'android', build, [
        '--target=aarch64-linux-android24', '-fPIC', '-DANDROID',
        '-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO',
        '-I' + str(ndk / 'sources/android/native_app_glue'),
    ])
    sources = _sources(config, 'android', build)
    sources.append(ndk / 'sources/android/native_app_glue' / 'android_native_app_glue.c')
    objects = _compile_objects(config, run, cc, flags, sources, build)

    so = build / 'lib' / 'arm64-v8a' / 'libmacondo.so'
    so.parent.mkdir(parents=True, exist_ok=True)
    run([
        str(cc), '--target=aarch64-linux-android24', '-shared', '-fPIC',
        '-Wl,--gc-sections', '-Wl,-soname,libmacondo.so',
        '-o', str(so), *map(str, objects),
        '-landroid', '-llog', '-lEGL', '-lGLESv2', '-lOpenSLES', '-lm', '-ldl',
    ], config.root)

    slug = re.sub(r'[^a-z0-9]+', '_', (source.parent.name or source.stem).lower()).strip('_') or 'game'
    package = f'org.macondo.{slug}'
    manifest = _apk_manifest(build, re.sub(r'[<>&"]', '_', raw_title or 'Macondo')[:40], package)
    unsigned = build / 'macondo-unsigned.apk'
    run([
        str(aapt2), 'link', '-o', str(unsigned), '-I', str(platform / 'android.jar'),
        '--manifest', str(manifest), '--min-sdk-version', '24',
        '--target-sdk-version', '36', '--version-code', '1', '--version-name', '1.0',
    ], config.root)
    with zipfile.ZipFile(unsigned, 'a', compression=zipfile.ZIP_DEFLATED) as archive:
        archive.write(so, 'lib/arm64-v8a/libmacondo.so')
        assets_dir = build / 'disc' / 'ASSETS'
        if assets_dir.is_dir():
            for asset_file in sorted(p for p in assets_dir.iterdir() if p.is_file()):
                # Store uncompressed so AAsset_seek/AAsset_read stream directly.
                archive.write(asset_file, f'assets/ASSETS/{asset_file.name}',
                              compress_type=zipfile.ZIP_STORED)

    aligned = build / 'macondo-aligned.apk'
    if zipalign.is_file():
        run([str(zipalign), '-f', '4', str(unsigned), str(aligned)], config.root)
    else:
        shutil.copy2(unsigned, aligned)

    keystore = _android_keystore(config, error)
    java = config.tool('java', 'java', 'Java 11+')
    signed = build / 'macondo.apk'
    if apksigner.is_file():
        run([
            java, '-jar', str(apksigner), 'sign',
            '--ks', str(keystore), '--ks-pass', 'pass:android',
            '--key-pass', 'pass:android', '--out', str(signed), str(aligned),
        ], config.root)
    else:
        shutil.copy2(aligned, signed)

    from console_binary import validate_native_console_artifact
    validate_native_console_artifact(so.read_bytes(), 'android')
    _publish(config, signed, output, info['suffix'], error)
    print(f'Android: {signed.stat().st_size:,} APK bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native Android package: {output}')


def build(config, port, source, pcode, output, run, error, prepare):
    if port == 'ps2':
        return build_ps2(config, source, pcode, output, run, error, prepare)
    if port == 'psp':
        return build_psp(config, source, pcode, output, run, error, prepare)
    if port == 'xbox':
        return build_xbox(config, source, pcode, output, run, error, prepare)
    if port == 'android':
        return build_android(config, source, pcode, output, run, error, prepare)
    raise error(f'Unknown next-generation port: {port}')
