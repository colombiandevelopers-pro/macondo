#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the open-source NgpCraft TLCS-900/H toolchain under .toolchain.

NgpCraft replaces Toshiba's proprietary cc900/asm900/tulink/tuconv tools for
Neo Geo Pocket Color.  The Windows release is a self-contained executable, so
no compiler installation or registry changes are required.  The downloaded
archive and its SHA-256 are kept in .toolchain/downloads/windows/ngpc.
"""
import hashlib
import json
import os
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / 'ngpc'
DESTINATION = TOOLCHAIN / 'ngpc'
ARCHIVE = 'ngpcraft-0.1.0-alpha-windows.zip'
URL = ('https://github.com/Tixul/NgpCraft_Toolchain/releases/download/v0.2/'
       + ARCHIVE)
SHA256 = 'c0eebcb2be2fad8f652773c1b02d8bfe78a9a44abc7b72223a6e3d9129b3e4ab'


def download():
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / ARCHIVE
    if not target.is_file():
        print(f'Downloading {URL}', flush=True)
        partial = target.with_suffix('.partial')
        request = urllib.request.Request(URL, headers={'User-Agent': 'Macondo-NGPC-setup'})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, partial.open('wb') as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    output.write(block)
            with zipfile.ZipFile(partial) as archive:
                if archive.testzip() is not None:
                    raise SystemExit(f'Corrupt archive: {partial}')
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != SHA256:
        raise SystemExit(f'Checksum mismatch for {target}: {digest}')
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
        raise SystemExit('This installer is for Windows. Use the Linux/macOS NgpCraft release '
                         'from https://github.com/Tixul/NgpCraft_Toolchain/releases.')
    executable = DESTINATION / 'ngpcraft' / 'ngpcraft.exe'
    inventory = DOWNLOADS / 'inventory.json'
    record = {
        'ngpcraft': {
            'url': URL,
            'sha256': SHA256,
            'archive': ARCHIVE,
            'kind': 'windows-binaries',
            'version': '0.1.0-alpha (release v0.2)',
            'destination': str(executable.parent.relative_to(TOOLCHAIN)),
        },
    }
    if executable.is_file():
        inventory.parent.mkdir(parents=True, exist_ok=True)
        inventory.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
        print(f'NgpCraft already installed at {executable.parent}')
        return
    archive = download()
    DESTINATION.mkdir(parents=True, exist_ok=True)
    print(f'Extracting {archive.name}...', flush=True)
    safe_extract(archive, DESTINATION)
    if not executable.is_file():
        raise SystemExit(f'NgpCraft archive did not contain {executable}')
    inventory.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(f'Installed NgpCraft at {executable.parent}')


if __name__ == '__main__':
    main()
