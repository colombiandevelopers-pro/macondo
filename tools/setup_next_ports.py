#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Download the PS2, PSP, Xbox and Android build dependencies into .toolchain.

Nothing is installed system-wide.  Existing directories are reused; pass
``--force-download`` to re-fetch archives.  The script records URL, size and
SHA-256 in .toolchain/next/inventory.json.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
NEXT = TOOLCHAIN / 'next'
DOWNLOADS = NEXT / 'downloads'

PS2_URL = 'https://github.com/ps2dev/ps2dev/releases/download/v2.0.0/ps2dev-windows-latest.tar.gz'
PSP_URL = 'https://github.com/dmang-dev/pspdev-win/releases/download/v2/pspdev-win-15.2.0-v2.zip'
PSP_LIBS_URL = 'https://github.com/dmang-dev/pspdev-win/releases/download/v2/pspdev-win-libraries-15.2.0-v2.zip'
NDK_URL = 'https://dl.google.com/android/repository/android-ndk-r30-windows.zip'
BUILD_TOOLS_URL = 'https://dl.google.com/android/repository/build-tools_r36_windows.zip'
PLATFORM_URL = 'https://dl.google.com/android/repository/platform-36_r02.zip'
LLVM_URL = 'https://github.com/llvm/llvm-project/releases/download/llvmorg-18.1.8/clang%2Bllvm-18.1.8-x86_64-pc-windows-msvc.tar.xz'
FLEX_URL = 'https://github.com/lexxmark/winflexbison/releases/download/v2.5.26/win_flex_bison-2.5.26.zip'
SEVEN_ZIP_URL = 'https://www.7-zip.org/a/7zr.exe'
SEVEN_ZIP_EXTRA_URL = 'https://www.7-zip.org/a/7z2501-extra.7z'
MSYS32 = 'https://repo.msys2.org/mingw/mingw32/'
MSYS32_PACKAGES = (
    'mingw-w64-i686-gcc-libs-15.2.0-14-any.pkg.tar.zst',
    'mingw-w64-i686-gmp-6.3.0-3-any.pkg.tar.zst',
    'mingw-w64-i686-isl-0.28-1-any.pkg.tar.zst',
    'mingw-w64-i686-mpfr-4.2.2-4-any.pkg.tar.zst',
    'mingw-w64-i686-mpc-1.4.1-1-any.pkg.tar.zst',
    'mingw-w64-i686-zstd-1.6.0-1-any.pkg.tar.zst',
    'mingw-w64-i686-libiconv-1.19.1-1-any.pkg.tar.zst',
    'mingw-w64-i686-libwinpthread-git-12.0.0.r747.g1a99f8514-1-any.pkg.tar.zst',
)
PS2_RUNTIME_DIRS = (
    ('ee', 'bin'),
    ('iop', 'bin'),
    ('ee', 'libexec/gcc/mips64r5900el-ps2-elf/15.2.0'),
    ('iop', 'libexec/gcc/mipsel-none-elf/15.2.0'),
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def download(url: str, name: str, force=False) -> Path:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / name
    if target.is_file() and target.stat().st_size and not force:
        print(f'Using cached {target.name} ({target.stat().st_size:,} bytes)')
        return target
    print(f'Downloading {url}')
    temporary = target.with_suffix(target.suffix + '.part')
    with urllib.request.urlopen(url) as response, temporary.open('wb') as stream:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            stream.write(block)
    temporary.replace(target)
    print(f'Downloaded {target.name} ({target.stat().st_size:,} bytes)')
    return target


def extract_tar(archive: Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as bundle:
        bundle.extractall(destination)


def extract_zip(archive: Path, destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as bundle:
        bundle.extractall(destination)


def move_tree(source: Path, destination: Path):
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(destination))


def install_ps2(force):
    if (TOOLCHAIN / 'ps2dev' / 'ee' / 'bin').is_dir():
        print('PS2DEV already installed')
    else:
        archive = download(PS2_URL, 'ps2dev-windows-latest.tar.gz', force)
        extract_tar(archive, TOOLCHAIN)
    install_ps2_runtime(force)


def seven_zip() -> Path:
    target = NEXT / '7zextra' / 'x64' / '7za.exe'
    if target.is_file():
        return target
    zr = download(SEVEN_ZIP_URL, '7zr.exe', True)
    extra = download(SEVEN_ZIP_EXTRA_URL, '7z-extra.7z', True)
    destination = NEXT / '7zextra'
    destination.mkdir(parents=True, exist_ok=True)
    subprocess.run([str(zr), 'x', '-y', f'-o{destination}', str(extra)], check=True)
    if not target.is_file():
        raise RuntimeError('Could not install the 7-Zip console extractor')
    return target


def install_ps2_runtime(force):
    """Install the 32-bit MSYS2 runtime DLLs omitted by the Windows PS2 release."""
    root = TOOLCHAIN / 'ps2dev'
    probe = root / 'ee' / 'bin' / 'libgmp-10.dll'
    if probe.is_file():
        print('PS2DEV runtime DLLs already installed')
        return
    seven = seven_zip()
    staging = NEXT / 'msys32-dlls'
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for package in MSYS32_PACKAGES:
        archive = download(MSYS32 + package, package, force)
        first = staging / (package + '.tar')
        first.mkdir()
        subprocess.run([str(seven), 'x', '-y', f'-o{first}', str(archive)], check=True)
        tars = list(first.glob('*.tar'))
        if not tars:
            raise RuntimeError(f'No tar payload in {package}')
        second = staging / (package + '.files')
        second.mkdir()
        subprocess.run([str(seven), 'x', '-y', f'-o{second}', str(tars[0])], check=True)
    dlls = list(staging.rglob('*.dll'))
    if not dlls:
        raise RuntimeError('No 32-bit runtime DLLs were extracted')
    for platform, folder in PS2_RUNTIME_DIRS:
        destination = root / platform / folder
        destination.mkdir(parents=True, exist_ok=True)
        for dll in dlls:
            shutil.copy2(dll, destination / dll.name)


def install_psp(force):
    if (TOOLCHAIN / 'pspdev' / 'bin' / 'psp-gcc.exe').is_file():
        print('PSPDEV already installed')
        return
    main = download(PSP_URL, 'pspdev-win-15.2.0-v2.zip', force)
    libs = download(PSP_LIBS_URL, 'pspdev-win-libraries-15.2.0-v2.zip', force)
    extract_zip(main, TOOLCHAIN / 'pspdev')
    extract_zip(libs, TOOLCHAIN / 'pspdev')


def install_android(force):
    ndk = TOOLCHAIN / 'android-ndk-r30' / 'toolchains' / 'llvm' / 'prebuilt' / 'windows-x86_64' / 'bin' / 'clang.exe'
    sdk = TOOLCHAIN / 'android-sdk'
    if not ndk.is_file():
        archive = download(NDK_URL, 'android-ndk-r30-windows.zip', force)
        extract_zip(archive, TOOLCHAIN)
    if not (sdk / 'build-tools').is_dir():
        archive = download(BUILD_TOOLS_URL, 'build-tools_r36_windows.zip', force)
        with tempfile.TemporaryDirectory(prefix='maco-tools-', dir=NEXT) as temporary:
            folder = Path(temporary)
            extract_zip(archive, folder)
            roots = [p for p in folder.iterdir() if p.is_dir()]
            if not roots:
                raise RuntimeError('build-tools archive is empty')
            move_tree(roots[0], sdk / 'build-tools' / '36.0.0')
    if not (sdk / 'platforms').is_dir():
        archive = download(PLATFORM_URL, 'platform-36_r02.zip', force)
        with tempfile.TemporaryDirectory(prefix='maco-platform-', dir=NEXT) as temporary:
            folder = Path(temporary)
            extract_zip(archive, folder)
            roots = [p for p in folder.iterdir() if p.is_dir()]
            if not roots:
                raise RuntimeError('platform archive is empty')
            move_tree(roots[0], sdk / 'platforms' / 'android-36')


def install_llvm(force):
    destination = NEXT / 'llvm'
    if (destination / 'bin' / 'clang.exe').is_file():
        print('LLVM already installed')
        return
    archive = download(LLVM_URL, 'clang+llvm-18.1.8-x86_64-pc-windows-msvc.tar.xz', force)
    staging = NEXT / 'llvm-extract'
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    print('Extracting LLVM (this may take a minute)...')
    with tarfile.open(archive, 'r:xz') as bundle:
        bundle.extractall(staging)
    roots = [p for p in staging.iterdir() if p.is_dir()]
    if not roots:
        raise RuntimeError('LLVM archive is empty')
    if destination.exists():
        shutil.rmtree(destination)
    shutil.move(str(roots[0]), str(destination))
    shutil.rmtree(staging, ignore_errors=True)


def install_flex(force):
    destination = NEXT / 'winflexbison'
    if (destination / 'win_flex.exe').is_file():
        print('winflexbison already installed')
        return
    archive = download(FLEX_URL, 'win_flex_bison-2.5.26.zip', force)
    extract_zip(archive, destination)


def install_nxdk():
    destination = NEXT / 'xbox' / 'nxdk'
    if (destination / 'Makefile').is_file():
        print('nxdk already cloned')
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(['git', 'clone', '--depth', '1', '--recursive',
                    'https://github.com/XboxDev/nxdk.git', str(destination)], check=True)


def install_xiso():
    """Build nxdk's extract-xiso packer used to create xemu disc images."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from xbox_iso import XisoError, ensure
    try:
        target = ensure()
    except XisoError as error:
        print(f'Warning: could not build the xISO packer: {error}', file=sys.stderr)
        return
    print(f'extract-xiso ready: {target}')


def write_inventory():
    entries = {}
    for archive in sorted(DOWNLOADS.glob('*')):
        if archive.is_file() and archive.stat().st_size:
            entries[archive.name] = {
                'size': archive.stat().st_size,
                'sha256': sha256(archive),
            }
    target = NEXT / 'inventory.json'
    target.write_text(json.dumps(entries, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'Wrote {target}')


def config_snippet():
    print('\nAdd these keys to [common] in maco.config if they are not present:')
    print('ps2dev = .toolchain/ps2dev')
    print('pspdev = .toolchain/pspdev')
    print('nxdk = .toolchain/next/xbox/nxdk')
    print('xiso = .toolchain/next/xbox/tools/extract-xiso')
    print('llvm = .toolchain/next/llvm')
    print('winflexbison = .toolchain/next/winflexbison')
    print('android_ndk = .toolchain/android-ndk-r30')
    print('android_sdk = .toolchain/android-sdk')
    print('next_bash = C:/Program Files/Git/bin/bash.exe')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force-download', action='store_true')
    parser.add_argument('--skip-xbox', action='store_true')
    parser.add_argument('--skip-android', action='store_true')
    args = parser.parse_args()
    NEXT.mkdir(parents=True, exist_ok=True)
    install_ps2(args.force_download)
    install_psp(args.force_download)
    if not args.skip_android:
        install_android(args.force_download)
    if not args.skip_xbox:
        install_nxdk()
        install_llvm(args.force_download)
        install_flex(args.force_download)
        install_xiso()
    write_inventory()
    config_snippet()
    return 0


if __name__ == '__main__':
    sys.exit(main())
