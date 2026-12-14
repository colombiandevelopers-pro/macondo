#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the Windows WebAssembly (Emscripten SDK) toolchain under .toolchain."""
import hashlib
import json
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / 'wasm'

EMSDK_VERSION = '4.0.9'
EMSDK_ARCHIVE = f'emsdk-{EMSDK_VERSION}.zip'
EMSDK_URL = f'https://github.com/emscripten-core/emsdk/archive/refs/tags/{EMSDK_VERSION}.zip'
EMSDK_TARGET_REL = f'emsdk/emsdk-{EMSDK_VERSION}'


def download_emsdk():
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / EMSDK_ARCHIVE
    if not target.is_file():
        print(f'Downloading {EMSDK_URL}', flush=True)
        partial = target.with_suffix('.partial')
        request = urllib.request.Request(EMSDK_URL, headers={'User-Agent': 'Macondo-WASM-setup'})
        try:
            with urllib.request.urlopen(request, timeout=240) as response, partial.open('wb') as output:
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
    return target, hashlib.sha256(target.read_bytes()).hexdigest()


def safe_extract(archive, destination):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            path = (destination / entry.filename).resolve()
            if path != destination and destination not in path.parents:
                raise SystemExit(f'Unsafe archive path: {entry.filename}')
        source.extractall(destination)


def main():
    if os.name != 'nt':
        raise SystemExit('This installer is for Windows; install emsdk / emcc on your host.')

    emsdk_dir = TOOLCHAIN / EMSDK_TARGET_REL
    emcc_bat = emsdk_dir / 'upstream' / 'emscripten' / 'emcc.bat'
    if emcc_bat.is_file():
        print(f'Emscripten SDK already installed at {emsdk_dir}')
        return

    archive, sha256 = download_emsdk()
    if not (emsdk_dir / 'emsdk.bat').is_file():
        print(f'Extracting {EMSDK_ARCHIVE}...', flush=True)
        safe_extract(archive, TOOLCHAIN / 'emsdk')

    emsdk_bat = emsdk_dir / 'emsdk.bat'
    if not emsdk_bat.is_file():
        raise SystemExit(f'Expected emsdk.bat missing after extract: {emsdk_bat}')

    print(f'Installing Emscripten {EMSDK_VERSION} inside {emsdk_dir}...', flush=True)
    subprocess.run(['cmd.exe', '/c', str(emsdk_bat), 'install', EMSDK_VERSION], cwd=emsdk_dir, check=True)
    subprocess.run(['cmd.exe', '/c', str(emsdk_bat), 'activate', EMSDK_VERSION], cwd=emsdk_dir, check=True)

    if not emcc_bat.is_file():
        raise SystemExit(f'Expected emcc.bat missing after activation: {emcc_bat}')

    inventory = {
        'emsdk': {
            'version': EMSDK_VERSION,
            'url': EMSDK_URL,
            'sha256': sha256,
            'archive': EMSDK_ARCHIVE,
            'destination': str(emsdk_dir.relative_to(TOOLCHAIN)),
        },
    }
    (DOWNLOADS / 'inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    print(f'Installed Emscripten {EMSDK_VERSION} at {emsdk_dir}')


if __name__ == '__main__':
    main()
