#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Fetch local Windows SH4/ARM toolchains and the packaged libyaul SDK.

Does not install global packages or alter the registry. DreamSDK archives are
verified against Git LFS object hashes; other downloads get an audit digest.
"""
import concurrent.futures
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.request

from bootstrap_console_sdks import extract

BASE = Path(__file__).resolve().parent.parent / '.toolchain/console-ports'
REVISION = '58a8c591d0ec5e2522f8478dbb41caad36680b8a'
PACKAGES = {
    'sh4-toolchain': (
        f'https://media.githubusercontent.com/media/dreamsdk/setup-packages/{REVISION}/sh-elf-toolchain/sh-elf-20250707-gcc-13.4.0-binutils-2.44-newlib-4.5.0.20241231-x64/sh-elf-toolchain-bin.7z',
        '3fbbe722817f2b751799cf271ef6606a0798f83bf952ef8718af6d9b4f7d8a0c', '.7z'),
    'arm-dc-toolchain': (
        f'https://media.githubusercontent.com/media/dreamsdk/setup-packages/{REVISION}/arm-eabi-toolchain/arm-eabi-20250127-gcc-8.5.0-binutils-2.43.1-x64/arm-eabi-toolchain-bin.7z',
        '02f622268cf9e99b2e758d14a9b60c77390715bf869f32ec013bee5898e2e4b3', '.7z'),
    'img4dc': (
        f'https://media.githubusercontent.com/media/dreamsdk/setup-packages/{REVISION}/utilities/img4dc/20120512/img4dc-bin.7z',
        '01137d56294e2a337db7131db0bbdc6b453c7ffd4f3476ae93162ec52b0f5ab6', '.7z'),
    'yaul-win64': (
        'https://github.com/robertoduarte/yaul-win64/releases/download/v0.3.1-2024.01.25/yaul-0.3.1-win64-20240125.zip', '', '.zip'),
}


def fetch(url, path, expected=''):
    if not path.exists():
        partial = path.with_suffix('.partial')
        request = urllib.request.Request(url, headers={'User-Agent': 'Macondo-console-ports'})
        with urllib.request.urlopen(request, timeout=120) as inp, partial.open('wb') as out:
            while block := inp.read(1024 * 1024):
                out.write(block)
        partial.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and digest != expected:
        raise ValueError(f'Checksum mismatch: {path}')
    return digest


def main():
    downloads = BASE / 'downloads'
    downloads.mkdir(parents=True, exist_ok=True)
    seven = downloads / '7zr.exe'
    seven_hash = fetch('https://www.7-zip.org/a/7zr.exe', seven)

    def install(item):
        name, (url, expected, suffix) = item
        archive = downloads / (name + suffix)
        digest = fetch(url, archive, expected)
        target = BASE / name
        marker = target / '.macondo-package'
        if not marker.exists():
            if target.exists() and any(target.iterdir()):
                raise ValueError(f'Refusing to overwrite unmanaged SDK: {target}')
            if suffix == '.zip':
                extract(archive, target, strip_root=False)
            else:
                subprocess.run([str(seven), 'x', str(archive), '-o' + str(target), '-y'], check=True, stdout=subprocess.DEVNULL)
            marker.write_text(digest + '\n', encoding='ascii')
        elif marker.read_text(encoding='ascii').strip() != digest:
            raise ValueError(f'Installed SDK revision differs: {target}')
        print(f'{name}: {target}', flush=True)
        return name, {'url': url, 'sha256': digest, 'verified_git_lfs': bool(expected)}

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        records = dict(executor.map(install, PACKAGES.items()))
    records['7zr'] = {'url': 'https://www.7-zip.org/a/7zr.exe', 'sha256': seven_hash}
    (BASE / 'native-inventory.json').write_text(json.dumps(records, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
