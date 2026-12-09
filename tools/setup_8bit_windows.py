#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the tested Windows 8-bit SDKs under .toolchain, without overwriting existing SDKs."""
import hashlib
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / '8bit'
ARCHIVES = (
    ('gbdk', 'gbdk-win64-4.6.0.zip',
     'https://github.com/gbdk-2020/gbdk-2020/releases/download/4.6.0/gbdk-win64.zip',
     'be247b674b81d990fdf50d1017c86c691833d80f539493b44c6b61af1ad21383', TOOLCHAIN),
    ('cc65-snapshot', 'cc65-snapshot-win32.zip',
     'https://sourceforge.net/projects/cc65/files/cc65-snapshot-win32.zip/download',
     'd638c45458d5d43583412010e2417705ad0962d4b9755152718aa5b0c6020979', TOOLCHAIN / 'cc65-snapshot'),
)
NESLIB_COMMIT = '46052dddca490f89de62fcf8d0f1751a6d7a99ae'


def cached_archive(name):
    """Use the organized cache; retain compatibility with the old root layout."""
    archive = DOWNLOADS / name
    legacy = TOOLCHAIN / name
    return legacy if not archive.exists() and legacy.is_file() else archive


def main():
    if os.name != 'nt':
        raise SystemExit('This installer is for Windows. See documentation/NATIVE_8BIT.md.')
    TOOLCHAIN.mkdir(exist_ok=True)
    for directory, name, url, expected, destination in ARCHIVES:
        if (TOOLCHAIN / directory).exists():
            print(f'Skipping existing {directory}; remove or move it manually to reinstall.')
            continue
        archive = cached_archive(name)
        if not archive.exists():
            DOWNLOADS.mkdir(parents=True, exist_ok=True)
            print(f'Downloading {url}', flush=True)
            with urllib.request.urlopen(url) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise SystemExit(f'Checksum mismatch for {name}; upstream snapshot may have changed.')
            archive.write_bytes(data)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
            raise SystemExit(f'Checksum mismatch for {archive}; do not extract it.')
        destination.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as source:
            base = destination.resolve()
            for entry in source.infolist():
                path = (base / entry.filename).resolve()
                if path != base and base not in path.parents:
                    raise SystemExit(f'Unsafe archive path: {entry.filename}')
            source.extractall(base)
        print(f'Installed {directory}')
    neslib = TOOLCHAIN / 'neslib'
    if neslib.exists():
        print('Skipping existing neslib.')
    else:
        subprocess.run(['git', 'clone', 'https://github.com/clbr/neslib.git', str(neslib)], check=True)
        subprocess.run(['git', '-C', str(neslib), 'checkout', '--detach', NESLIB_COMMIT], check=True)
        print(f'Installed neslib at {NESLIB_COMMIT}')


if __name__ == '__main__':
    main()
