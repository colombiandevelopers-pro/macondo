#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build the native devkitPro console ports (GameCube, Wii, NDS, 3DS, Switch).

The shared framebuffer runtime in src/ports/{native,common} is compiled with
each SDK and packaged into the platform's homebrew format. No P-code/VM
sources are linked.
"""
import os
import shutil
from pathlib import Path

PORTS = {
    'gamecube': {'id': 39, 'macro': 'GAMECUBE', 'suffix': '.iso', 'title': 'GameCube'},
    'wii': {'id': 40, 'macro': 'WII', 'suffix': '.iso', 'title': 'Wii'},
    'nds': {'id': 41, 'macro': 'NDS', 'suffix': '.nds', 'title': 'Nintendo DS'},
    '3ds': {'id': 42, 'macro': '3DS', 'suffix': '.3dsx', 'title': 'Nintendo 3DS'},
    'switch': {'id': 43, 'macro': 'SWITCH', 'suffix': '.nro', 'title': 'Nintendo Switch'},
}


def _exe(config):
    return '.exe' if config.host == 'windows' else ''


def _clean_title(text, limit):
    cleaned = ''.join(c if 32 <= ord(c) < 127 and c not in ';\\"' else '_' for c in text.upper())
    return cleaned[:limit] or 'MACONDO'


def _tool(config, key, path, label):
    return config.tool(key, str(path), label)


def _require(path, label, key, error):
    if not path.is_file():
        raise error(f'Missing {label}: {path}. Install devkitPro or set {key} in maco.config.')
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
    ]
    if port in ('nds', '3ds', 'switch'):
        sources.append(common / 'assets_stdio.c')
    elif port in ('gamecube', 'wii'):
        sources.append(config.root / 'src/ports/gamecube/assets_dvd.c')
    return sources


def _common_flags(config, port, build, extra):
    info = PORTS[port]
    native = config.root / 'src/ports/native'
    common = config.root / 'src/ports/common'
    return [
        '-O2', '-std=gnu99', '-Wall', '-Wextra', '-ffunction-sections', '-fdata-sections',
        *extra,
        '-DMACONDO_NATIVE_AOT', f'-DMACONDO_NATIVE_{info["macro"]}', '-DMACONDO_CONSOLE_PCM',
        *(['-DMACONDO_DISC_EXTERNAL_ASSETS', '-DMACONDO_EXTERNAL_ASSET_IO'] if port in ('nds', '3ds', 'switch', 'gamecube', 'wii') else []),
        *(['-DMACONDO_HAS_VIDEO'] if port in ('gamecube', 'wii', 'nds', '3ds', 'switch') else []),
        *(['-DMACONDO_NO_PL_MPEG'] if port == 'nds' else []),
        '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        f'-DMACONDO_TARGET_PORT={info["id"]}',
        '-I' + str(build), '-I' + str(native), '-I' + str(common),
    ]


def _compile(config, run, compiler, flags, sources, build, port=None):
    objects = []
    for index, source in enumerate(sources):
        obj = build / f'native-{index}.o'
        if source.name in ('video.c', 'raster.c'):
            src_flags = [*flags, '-O3', '-fno-math-errno']
            if port == 'nds':
                src_flags = [f for f in src_flags if f != '-mthumb'] + ['-marm', '-mthumb-interwork']
        else:
            src_flags = flags
        run([str(compiler), *src_flags, '-c', str(source), '-o', str(obj)], config.root)
        objects.append(obj)
    return objects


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


def build_ppc(config, port, source, pcode, output, run, error, prepare):
    info = PORTS[port]
    out_suffix = output.suffix.lower()
    if out_suffix not in ('.dol', '.iso'):
        raise error(f'{port}: output must be .iso, .dol, or .pcode.')
    exe = _exe(config)
    devkitpro = config.directory('devkitpro', '.toolchain/devkitPro', 'devkitPPC')
    devkitppc = config.directory('devkitppc', '.toolchain/devkitPro/devkitPPC',
                                 f'bin/powerpc-eabi-gcc{exe}')
    libogc = config.directory('libogc', '.toolchain/devkitPro/libogc', 'lib/cube/libogc.a')
    tools = config.directory('devkitpro_tools', str(devkitpro / 'tools'), f'bin/elf2dol{exe}')
    cc = devkitppc / 'bin' / f'powerpc-eabi-gcc{exe}'
    _require(cc, 'PowerPC compiler', 'devkitppc', error)

    build = config.root / 'build/exports' / f'{port}-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, port, source, pcode, build)
    arch = ['-DGEKKO', '-mogc' if port == 'gamecube' else '-mrvl',
            '-mcpu=750', '-meabi', '-mhard-float']
    flags = _common_flags(config, port, build, [*arch, '-I' + str(libogc / 'include')])
    objects = _compile(config, run, cc, flags, _sources(config, port, build), build)

    specs = libogc / 'share' / ('ogc.specs' if port == 'gamecube' else 'rvl.specs')
    library = libogc / 'lib' / ('cube' if port == 'gamecube' else 'wii')
    gcc_lib = devkitppc / 'powerpc-eabi' / 'lib'
    extra_libraries = ['-lwiiuse', '-lbte', '-ldi'] if port == 'wii' else []
    elf = build / 'macondo.elf'
    dol = build / 'macondo.dol'
    run([
        str(cc), '-specs=' + specs.as_posix(), '-Wl,--gc-sections',
        '-Wl,-Map=' + str(build / 'macondo.map'), '-o', str(elf),
        *map(str, objects),
        '-L' + str(library), '-L' + str(gcc_lib),
        '-Wl,--start-group', *extra_libraries, '-laesnd', '-logc', '-lfat', '-lm', '-Wl,--end-group',
    ], config.root)

    from console_binary import validate_dol, validate_native_console_artifact
    validate_native_console_artifact(elf.read_bytes(), port)
    elf2dol = _tool(config, 'elf2dol', tools / 'bin' / f'elf2dol{exe}', 'elf2dol')
    run([elf2dol, str(elf), str(dol)], config.root)
    validate_dol(dol.read_bytes(), port)

    from gcm_iso import write_gamecube_iso, write_wii_iso
    iso = build / 'macondo.iso'
    title = _clean_title(raw_title or f'MACONDO {info["title"].upper()}', 64)
    assets_dir = build / 'disc' / 'ASSETS'
    writer = write_gamecube_iso if port == 'gamecube' else write_wii_iso
    asset_count = writer(dol, assets_dir, iso, title, devkitppc, exe)

    if out_suffix == '.iso':
        _publish(config, iso, output, '.iso', error)
    else:
        _publish(config, dol, output, '.dol', error)
        _publish(config, iso, output.with_suffix('.iso'), '.iso', error)
    print(f'{info["title"]}: {dol.stat().st_size:,} DOL bytes, '
          f'{iso.stat().st_size:,} ISO bytes ({asset_count} disc asset files), '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native {info["title"]} image: {output}')


def build_nds(config, port, source, pcode, output, run, error, prepare):
    info = PORTS[port]
    if output.suffix.lower() != '.nds':
        raise error('nds: output must be .nds or .pcode.')
    exe = _exe(config)
    devkitarm = config.directory('devkitarm', '.toolchain/devkitPro/devkitARM',
                                 f'bin/arm-none-eabi-gcc{exe}')
    libnds = config.directory('libnds', '.toolchain/devkitPro/libnds', 'lib/libnds9.a')
    calico = config.directory('calico', '.toolchain/devkitPro/calico', 'share/ds9-legacy.specs')
    tools = config.directory('devkitpro_tools', str(devkitarm.parent / 'tools'),
                             f'bin/ndstool{exe}')
    cc = devkitarm / 'bin' / f'arm-none-eabi-gcc{exe}'
    _require(cc, 'ARM compiler', 'devkitarm', error)

    build = config.root / 'build/exports' / f'{port}-native'
    nitro_dir = build / 'nitrofiles'
    if nitro_dir.exists():
        shutil.rmtree(nitro_dir)
    translator, resources, raw_title = prepare(config, port, source, pcode, build)
    arch = ['-march=armv5te', '-mtune=arm946e-s', '-mthumb', '-DARM9', '-D__NDS__']
    flags = _common_flags(config, port, build, [
        *arch, '-I' + str(libnds / 'include'), '-I' + str(calico / 'include')])
    # The calico 1.2.0 runtime shipped with devkitPro predates the
    # threadStart/threadPause fix for threads paused or started from an IRQ
    # handler (s_deferredThread).  Compiling the current upstream file into the
    # ROM overrides the stale archive member without touching the toolchain.
    sources = _sources(config, port, build)
    sources.append(config.root / 'src/ports/nds/calico_thread_cold.c')
    sources.append(config.root / 'src/ports/nds/calico_pxi.c')
    sources.append(config.root / 'src/ports/nds/calico_sound.c')
    sources.append(config.root / 'src/ports/nds/stack_override.s')
    objects = _compile(config, run, cc, flags, sources, build, port=port)

    elf = build / 'macondo.elf'
    run([
        str(cc), '-specs=' + str((calico / 'share' / 'ds9-legacy.specs').resolve()), *arch,
        '-Wl,--gc-sections', '-Wl,-Map=' + str(build / 'macondo.map'), '-o', str(elf),
        *map(str, objects),
        '-L' + str(calico / 'lib'), '-L' + str(libnds / 'lib'),
        '-lnds9', '-lfat', '-lcalico_ds9', '-lm',
    ], config.root)

    from console_binary import validate_native_console_artifact, validate_nds
    validate_native_console_artifact(elf.read_bytes(), port)
    ndstool = _tool(config, 'ndstool', tools / 'bin' / f'ndstool{exe}', 'ndstool')
    rom = build / 'macondo.nds'
    title = _clean_title(raw_title or 'MACONDO', 12)
    # A 0x200-byte header keeps the ARM9 image outside the encrypted secure
    # area, which is the only layout melonDS can boot without a console BIOS
    # dump: with the default 0x4000 header melonDS attempts to decrypt the
    # secure area, fails, and never loads the ARM9 binary.  With 0x4000 the
    # emulator rejects the ROM with "Decryption failed!".
    nds_cmd = [
        ndstool, '-c', str(rom), '-h', '0x200', '-9', str(elf),
        '-7', str(calico / 'bin' / 'ds7_maine.elf'),
        '-b', str(calico / 'share' / 'nds-icon.bmp'),
        f'{title};MACONDO;built with devkitARM',
    ]
    nitrofiles = build / 'nitrofiles'
    if nitrofiles.is_dir() and any(nitrofiles.iterdir()):
        nds_cmd += ['-d', str(nitrofiles)]
    run(nds_cmd, config.root)
    validate_nds(rom.read_bytes(), port)
    _publish(config, rom, output, info['suffix'], error)
    print(f'Nintendo DS: {rom.stat().st_size:,} NDS bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native Nintendo DS ROM: {output}')


def build_3ds(config, port, source, pcode, output, run, error, prepare):
    info = PORTS[port]
    if output.suffix.lower() != '.3dsx':
        raise error('3ds: output must be .3dsx or .pcode.')
    exe = _exe(config)
    devkitarm = config.directory('devkitarm', '.toolchain/devkitPro/devkitARM',
                                 f'bin/arm-none-eabi-gcc{exe}')
    libctru = config.directory('libctru', '.toolchain/devkitPro/libctru', 'lib/libctru.a')
    tools = config.directory('devkitpro_tools', str(devkitarm.parent / 'tools'),
                             f'bin/3dsxtool{exe}')
    cc = devkitarm / 'bin' / f'arm-none-eabi-gcc{exe}'
    _require(cc, 'ARM compiler', 'devkitarm', error)

    build = config.root / 'build/exports' / f'{port}-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, port, source, pcode, build)
    arch = ['-march=armv6k', '-mtune=mpcore', '-mfloat-abi=hard', '-mtp=soft',
            '-mword-relocations', '-D__3DS__']
    flags = _common_flags(config, port, build, [*arch, '-I' + str(libctru / 'include')])
    objects = _compile(config, run, cc, flags, _sources(config, port, build), build)

    elf = build / 'macondo.elf'
    run([
        str(cc), '-specs=3dsx.specs', *arch, '-Wl,-Map=' + str(build / 'macondo.map'), '-o', str(elf),
        *map(str, objects),
        '-L' + str(libctru / 'lib'), '-lcitro2d', '-lcitro3d', '-lctru', '-lm',
    ], config.root)

    from console_binary import validate_3dsx, validate_native_console_artifact
    validate_native_console_artifact(elf.read_bytes(), port)
    smdhtool = _tool(config, 'smdhtool', tools / 'bin' / f'smdhtool{exe}', 'smdhtool')
    packer = _tool(config, '3dsxtool', tools / 'bin' / f'3dsxtool{exe}', '3dsxtool')
    smdh = build / 'macondo.smdh'
    title = _clean_title(raw_title or 'Macondo', 64)
    run([
        smdhtool, '--create', title, 'Native Macondo AOT build', 'Macondo Game Engine',
        str(libctru / 'default_icon.png'), str(smdh),
    ], config.root)
    artifact = build / 'macondo.3dsx'
    ctr_cmd = [packer, str(elf), str(artifact), '--smdh=' + str(smdh)]
    romfs_dir = build / 'disc'
    if (romfs_dir / 'ASSETS').is_dir() and any((romfs_dir / 'ASSETS').iterdir()):
        ctr_cmd.append('--romfs=' + str(romfs_dir))
    run(ctr_cmd, config.root)
    validate_3dsx(artifact.read_bytes(), port)
    _publish(config, artifact, output, info['suffix'], error)
    print(f'Nintendo 3DS: {artifact.stat().st_size:,} 3DSX bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native Nintendo 3DS executable: {output}')


def build_switch(config, port, source, pcode, output, run, error, prepare):
    info = PORTS[port]
    if output.suffix.lower() != '.nro':
        raise error('switch: output must be .nro or .pcode.')
    exe = _exe(config)
    devkitpro = config.directory('devkitpro', '.toolchain/devkitPro', 'devkitA64')
    devkita64 = config.directory('devkita64', '.toolchain/devkitPro/devkitA64',
                                 f'bin/aarch64-none-elf-gcc{exe}')
    libnx = config.directory('libnx', '.toolchain/devkitPro/libnx', 'lib/libnx.a')
    tools = config.directory('devkitpro_tools', str(devkitpro / 'tools'), f'bin/elf2nro{exe}')
    cc = devkita64 / 'bin' / f'aarch64-none-elf-gcc{exe}'
    _require(cc, 'AArch64 compiler', 'devkita64', error)

    build = config.root / 'build/exports' / f'{port}-native'
    disc_dir = build / 'disc'
    if disc_dir.exists():
        shutil.rmtree(disc_dir)
    translator, resources, raw_title = prepare(config, port, source, pcode, build)
    arch = ['-march=armv8-a+crc+crypto', '-mtune=cortex-a57', '-mtp=soft', '-fPIE',
            '-D__SWITCH__']
    flags = _common_flags(config, port, build, [*arch, '-I' + str(libnx / 'include')])
    objects = _compile(config, run, cc, flags, _sources(config, port, build), build)

    elf = build / 'macondo.elf'
    env = os.environ.copy()
    env['DEVKITPRO'] = devkitpro.as_posix()
    run([
        str(cc), '-specs=' + (libnx / 'switch.specs').as_posix(), *arch,
        '-Wl,-Map=' + str(build / 'macondo.map'), '-o', str(elf),
        *map(str, objects),
        '-L' + str(libnx / 'lib'),
        '-L' + str(devkitpro / 'portlibs' / 'switch' / 'lib'), '-lnx',
    ], config.root, env)

    from console_binary import validate_native_console_artifact, validate_nro
    validate_native_console_artifact(elf.read_bytes(), port)
    nacptool = _tool(config, 'nacptool', tools / 'bin' / f'nacptool{exe}', 'nacptool')
    packer = _tool(config, 'elf2nro', tools / 'bin' / f'elf2nro{exe}', 'elf2nro')
    nacp = build / 'control.nacp'
    title = _clean_title(raw_title or 'Macondo', 64)
    run([nacptool, '--create', title, 'Macondo Game Engine', '1.0.0', str(nacp)], config.root)
    artifact = build / 'macondo.nro'
    nro_cmd = [packer, str(elf), str(artifact), '--nacp=' + str(nacp),
               '--icon=' + str(libnx / 'default_icon.jpg')]
    romfs_dir = build / 'disc'
    if (romfs_dir / 'ASSETS').is_dir() and any((romfs_dir / 'ASSETS').iterdir()):
        nro_cmd.append('--romfsdir=' + str(romfs_dir))
    run(nro_cmd, config.root)
    validate_nro(artifact.read_bytes(), port)
    _publish(config, artifact, output, info['suffix'], error)
    print(f'Nintendo Switch: {artifact.stat().st_size:,} NRO bytes, '
          f'{resources["graphics_bytes"]:,} gfx bytes, {resources["audio_bytes"]:,} audio bytes, '
          f'{translator.array_cells} array cells')
    print(f'Created native Nintendo Switch executable: {output}')


def build(config, port, source, pcode, output, run, error, prepare):
    if port in ('gamecube', 'wii'):
        return build_ppc(config, port, source, pcode, output, run, error, prepare)
    if port == 'nds':
        return build_nds(config, port, source, pcode, output, run, error, prepare)
    if port == '3ds':
        return build_3ds(config, port, source, pcode, output, run, error, prepare)
    if port == 'switch':
        return build_switch(config, port, source, pcode, output, run, error, prepare)
    raise error(f'Unknown devkitPro port: {port}')
