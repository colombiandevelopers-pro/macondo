#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Verify (and optionally install) the devkitPro toolchains used by the native
GameCube, Wii, NDS, 3DS and Switch ports.

The default installation root is .toolchain/devkitPro. On Windows the bundled
devkitPro pacman is used with --install; on other hosts the script verifies the
expected files and prints the package command.
"""
import argparse
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEVKITPRO = ROOT / '.toolchain' / 'devkitPro'
PACKAGES = ('gamecube-dev', 'wii-dev', 'nds-dev', '3ds-dev', 'switch-dev')


def exe():
    return '.exe' if os.name == 'nt' else ''


def required_files():
    suffix = exe()
    return {
        'devkitPPC compiler': DEVKITPRO / 'devkitPPC' / 'bin' / f'powerpc-eabi-gcc{suffix}',
        'libogc (GameCube)': DEVKITPRO / 'libogc' / 'lib' / 'cube' / 'libogc.a',
        'libogc (Wii)': DEVKITPRO / 'libogc' / 'lib' / 'wii' / 'libogc.a',
        'libogc specs': DEVKITPRO / 'libogc' / 'share' / 'ogc.specs',
        'libogc Wii specs': DEVKITPRO / 'libogc' / 'share' / 'rvl.specs',
        'libwiiuse': DEVKITPRO / 'libogc' / 'lib' / 'wii' / 'libwiiuse.a',
        'elf2dol': DEVKITPRO / 'tools' / 'bin' / f'elf2dol{suffix}',
        'devkitARM compiler': DEVKITPRO / 'devkitARM' / 'bin' / f'arm-none-eabi-gcc{suffix}',
        'libnds': DEVKITPRO / 'libnds' / 'lib' / 'libnds9.a',
        'maxmod ARM9': DEVKITPRO / 'libnds' / 'lib' / 'libmm9.a',
        'calico ARM7': DEVKITPRO / 'calico' / 'bin' / 'ds7_maine.elf',
        'calico specs': DEVKITPRO / 'calico' / 'share' / 'ds9.specs',
        'calico ARM9 library': DEVKITPRO / 'calico' / 'lib' / 'libcalico_ds9.a',
        'NDS icon': DEVKITPRO / 'calico' / 'share' / 'nds-icon.bmp',
        'ndstool': DEVKITPRO / 'tools' / 'bin' / f'ndstool{suffix}',
        'libctru': DEVKITPRO / 'libctru' / 'lib' / 'libctru.a',
        '3DS icon': DEVKITPRO / 'libctru' / 'default_icon.png',
        '3DSX specs': DEVKITPRO / 'devkitARM' / 'arm-none-eabi' / 'lib' / '3dsx.specs',
        '3dsxtool': DEVKITPRO / 'tools' / 'bin' / f'3dsxtool{suffix}',
        'smdhtool': DEVKITPRO / 'tools' / 'bin' / f'smdhtool{suffix}',
        'devkitA64 compiler': DEVKITPRO / 'devkitA64' / 'bin' / f'aarch64-none-elf-gcc{suffix}',
        'libnx': DEVKITPRO / 'libnx' / 'lib' / 'libnx.a',
        'Switch specs': DEVKITPRO / 'libnx' / 'switch.specs',
        'Switch icon': DEVKITPRO / 'libnx' / 'default_icon.jpg',
        'elf2nro': DEVKITPRO / 'tools' / 'bin' / f'elf2nro{suffix}',
        'nacptool': DEVKITPRO / 'tools' / 'bin' / f'nacptool{suffix}',
    }


def missing_files():
    return {name: path for name, path in required_files().items() if not path.is_file()}


def install_windows():
    pacman = DEVKITPRO / 'msys2' / 'usr' / 'bin' / 'pacman.exe'
    if not pacman.is_file():
        raise SystemExit(f'Missing devkitPro pacman: {pacman}')
    print(f'Installing devkitPro packages: {" ".join(PACKAGES)}', flush=True)
    try:
        subprocess.run([str(pacman), '-S', '--needed', '--noconfirm', *PACKAGES],
                       cwd=DEVKITPRO, check=True)
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f'pacman failed ({error.returncode}). Run "{pacman} -Syu" once, then retry.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--install', action='store_true',
                        help='install missing packages with the bundled devkitPro pacman')
    args = parser.parse_args()

    if not DEVKITPRO.is_dir():
        raise SystemExit(
            f'Missing devkitPro installation: {DEVKITPRO}. Install devkitPro '
            '(https://devkitpro.org/wiki/Getting_Started) into .toolchain/devkitPro.')

    missing = missing_files()
    if missing and args.install:
        if os.name == 'nt':
            install_windows()
            missing = missing_files()
        else:
            print('Install the devkitPro packages with your package manager:')
            print('  sudo pacman -S ' + ' '.join(PACKAGES))
            missing = missing_files()

    if missing:
        print('Missing devkitPro components:')
        for name, path in missing.items():
            print(f'  - {name}: {path}')
        print('Re-run with --install on Windows, or use the devkitPro pacman.')
        return 1

    print(f'devkitPro toolchains are ready at {DEVKITPRO}')
    print('Available native targets: gamecube, wii, nds, 3ds, switch')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
