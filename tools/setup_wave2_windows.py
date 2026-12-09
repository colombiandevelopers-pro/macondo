#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the Windows Wave-2 helpers under .toolchain when they are absent.

z88dk 2.5 provides the Z80 compiler/libraries and TAP/DSK appmakers for the
ZX Spectrum and Amstrad CPC ports. AppleCommander 1.9.0 builds the ProDOS
disk image used by the Apple II port. cc65 and Java are configured separately
in maco.config; this script never overwrites an existing tool tree.
"""
import hashlib
import os
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / 'wave2'
Z88DK = ('z88dk-win32-2.5.zip',
         'https://github.com/z88dk/z88dk/releases/download/v2.5/z88dk-win32-2.5.zip',
         '7f3a1618d6abb0ae8933833f5db88712c56d3caac85474b14fdc152296a045a7')
APPLE_COMMANDER = ('AppleCommander-ac-1.9.0.jar',
                   'https://github.com/AppleCommander/AppleCommander/releases/download/1.9.0/AppleCommander-ac-1.9.0.jar',
                   '43f7112570139c6dc8dc89bcd09870ae1588b20ea7eb6ea500b6d407bbdba84d')


def download(name, url, expected):
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / name
    if not target.is_file():
        print(f'Downloading {url}', flush=True)
        with urllib.request.urlopen(url) as response, target.open('wb') as output:
            while True:
                block = response.read(1024 * 1024)
                if not block:
                    break
                output.write(block)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f'Checksum mismatch for {target}')
    return target


def safe_extract(archive, destination):
    destination = destination.resolve()
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            path = (destination / entry.filename).resolve()
            if path != destination and destination not in path.parents:
                raise SystemExit(f'Unsafe archive path: {entry.filename}')
        source.extractall(destination)


def main():
    if os.name != 'nt':
        raise SystemExit('This installer is for Windows; install z88dk and AppleCommander with your package manager.')
    z88_path = TOOLCHAIN / 'z88dk' / 'z88dk'
    if (z88_path / 'lib/config/zx.cfg').is_file():
        print('z88dk already installed.')
    else:
        archive = download(*Z88DK)
        destination = TOOLCHAIN / 'z88dk'
        destination.mkdir(parents=True, exist_ok=True)
        print('Extracting z88dk...', flush=True)
        safe_extract(archive, destination)
        print(f'Installed z88dk at {destination}')
    jar = TOOLCHAIN / 'applecommander' / APPLE_COMMANDER[0]
    if jar.is_file():
        print('AppleCommander already installed.')
    else:
        download(*APPLE_COMMANDER)
        jar.parent.mkdir(parents=True, exist_ok=True)
        (DOWNLOADS / APPLE_COMMANDER[0]).replace(jar)
        print(f'Installed AppleCommander at {jar}')


if __name__ == '__main__':
    main()
