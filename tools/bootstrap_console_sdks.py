#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Download pinned upstream console SDK sources without global installation.

Archives and a SHA-256 inventory remain under .toolchain/console-ports.
SDK sources are not prebuilt compilers; consult each SDK's build instructions.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path
import shutil
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent.parent
SDKS = {
    'dreamcast': ('KallistiOS/KallistiOS', '869a1eec792abe3265f34a58f131447d410fec91'),
    'saturn': ('yaul-org/libyaul', '06cd7d07a86b135e2d50ae7958c89df95d250840'),
    'n64': ('DragonMinded/libdragon', 'e356bf3f56f7afbf7e5246329562f145965cfdfc'),
    'jaguar': ('cubanismo/jaguar-sdk', 'b806b6fb8c8f18f3a0e7ce1eef841a0a212bf480'),
    'neogeo': ('dciabrin/ngdevkit', '6962480b4aaab53c85235a383ff6ab8d59330bc1'),
    'neogeo-toolchain': ('dciabrin/ngdevkit-toolchain', '5479fbf10bfb214e1476412c62013244447a9f18'),
    'saturn-examples': ('yaul-org/libyaul-examples', 'bc6ced04834958121957272abb18055751f55601'),
    'neogeo-examples': ('dciabrin/ngdevkit-examples', '0c64698fe5e5b5a9ae120abec53d8536d0983cbb'),
}


def download(url, archive):
    if not archive.is_file():
        partial = archive.with_suffix('.partial')
        request = urllib.request.Request(url, headers={'User-Agent': 'Macondo-SDK-bootstrap'})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, partial.open('wb') as out:
                shutil.copyfileobj(response, out)
            if not zipfile.is_zipfile(partial):
                raise ValueError(f'Not a ZIP archive: {url}')
            partial.replace(archive)
        finally:
            partial.unlink(missing_ok=True)
    with archive.open('rb') as file:
        digest = hashlib.file_digest(file, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else hashlib.sha256(file.read()).hexdigest()
    return digest


def extract(archive, destination, strip_root=True):
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            parts = entry.filename.split('/')
            if strip_root:
                parts = parts[1:]
            relative = Path(*parts) if parts else Path('.')
            target = destination / relative
            if not target.resolve().is_relative_to(destination.resolve()):
                raise ValueError(f'Unsafe archive member: {entry.filename}')
            if entry.is_dir() or relative == Path('.'):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(entry) as inp, target.open('wb') as out:
                    shutil.copyfileobj(inp, out)
                mode = entry.external_attr >> 16
                if mode:
                    target.chmod(mode & 0o777)


def install(base, name, repo, revision):
    url = f'https://codeload.github.com/{repo}/zip/{revision}'
    archive = base / 'downloads' / f'{name}-{revision}.zip'
    sha = download(url, archive)
    destination = base / name
    marker = destination / '.macondo-revision'
    if not marker.is_file():
        if destination.exists() and any(destination.iterdir()):
            raise ValueError(f'Refusing to overwrite an unmanaged SDK directory: {destination}')
        extract(archive, destination)
        marker.write_text(revision + '\n', encoding='ascii')
    elif marker.read_text(encoding='ascii').strip() != revision:
        raise ValueError(f'Refusing to overwrite another SDK revision: {destination}')
    print(f'{name}: {destination}', flush=True)
    return name, {'repository': f'https://github.com/{repo}', 'revision': revision,
                  'url': url, 'sha256': sha, 'archive': str(archive.relative_to(base)), 'kind': 'source'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, default=ROOT / '.toolchain/console-ports')
    parser.add_argument('--n64-windows-toolchain', action='store_true', help='Also fetch upstream Windows MIPS64 GCC (about 100 MB)')
    args = parser.parse_args()
    base = args.destination.resolve()
    (base / 'downloads').mkdir(parents=True, exist_ok=True)
    inventory = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        futures = [executor.submit(install, base, name, *spec) for name, spec in SDKS.items()]
        for future in concurrent.futures.as_completed(futures):
            name, record = future.result()
            inventory[name] = record
    if args.n64_windows_toolchain:
        url = 'https://github.com/DragonMinded/libdragon/releases/download/toolchain-continuous-prerelease/gcc-toolchain-mips64-win64.zip'
        archive = base / 'downloads/gcc-toolchain-mips64-win64.zip'
        sha = download(url, archive)
        destination = base / 'n64-toolchain'
        if not (destination / '.macondo-installed').exists():
            extract(archive, destination, strip_root=False)
            (destination / '.macondo-installed').touch()
        inventory['n64-toolchain'] = {'url': url, 'sha256': sha, 'kind': 'windows-binaries',
                                      'note': 'Upstream continuous release; archive cached locally, not immutable upstream.'}
    (base / 'inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    print(f'Inventory: {base / "inventory.json"}')


if __name__ == '__main__':
    main()
