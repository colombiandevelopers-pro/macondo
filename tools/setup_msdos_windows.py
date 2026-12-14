#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the Windows MS-DOS (DJGPP + Allegro 4 / DOSlegro) toolchain under .toolchain."""
import hashlib
import json
import os
import subprocess
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / 'msdos'

DJGPP = (
    'djgpp-mingw-gcc1220-standalone.zip',
    'https://github.com/andrewwutw/build-djgpp/releases/download/v3.4/djgpp-mingw-gcc1220-standalone.zip',
    '6f88b531d216f4d92668c960b5cde9a829b5611e06d2c3e431041e33f01c1a52',
)
DOSLEGRO = (
    'doslegro-main.zip',
    'https://github.com/SuperIlu/DOSlegro/archive/refs/heads/main.zip',
    '7576a3e10a2f40526b8d29d73427593cebd50f0f39229cb2d8e3c4294fdaac50',
)
CWSDPMI = (
    'csdpmi7b.zip',
    'https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/util/system/cwsdpmi/csdpmi7b.zip',
    'deacda0488e1cdd7c4a9f32fab45662b34c0ed6b2d7d4d13bc07041b62004a8c',
)


def download(name, url, expected):
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / name
    if not target.is_file():
        print(f'Downloading {url}', flush=True)
        partial = target.with_suffix('.partial')
        request = urllib.request.Request(url, headers={'User-Agent': 'Macondo-MSDOS-setup'})
        try:
            with urllib.request.urlopen(request, timeout=180) as response, partial.open('wb') as output:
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
    if digest != expected:
        raise SystemExit(f'Checksum mismatch for {target}: {digest} != {expected}')
    return target


def safe_extract(archive, destination):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            path = (destination / entry.filename).resolve()
            if path != destination and destination not in path.parents:
                raise SystemExit(f'Unsafe archive path: {entry.filename}')
        source.extractall(destination)


def to_msys(path):
    posix = path.resolve().as_posix()
    if len(posix) > 1 and posix[1] == ':':
        return '/' + posix[0].lower() + posix[2:]
    return posix


def main():
    if os.name != 'nt':
        raise SystemExit('This installer is for Windows; install i586-pc-msdosdjgpp-gcc and Allegro 4 on your host.')

    djgpp_dir = TOOLCHAIN / 'djgpp' / 'djgpp'
    djgpp_cc = djgpp_dir / 'bin' / 'i586-pc-msdosdjgpp-gcc.exe'
    if djgpp_cc.is_file():
        print('DJGPP already installed.')
    else:
        archive = download(*DJGPP)
        print('Extracting DJGPP...', flush=True)
        safe_extract(archive, TOOLCHAIN / 'djgpp')
        if not djgpp_cc.is_file():
            raise SystemExit(f'Expected DJGPP compiler missing after extract: {djgpp_cc}')
        print(f'Installed DJGPP at {djgpp_dir}')

    allegro_root = TOOLCHAIN / 'allegro4' / 'DOSlegro-main'
    allegro_lib = allegro_root / 'lib' / 'liballeg.a'
    if not (allegro_root / 'Makefile').is_file():
        archive = download(*DOSLEGRO)
        print('Extracting DOSlegro (Allegro 4.2.2)...', flush=True)
        safe_extract(archive, TOOLCHAIN / 'allegro4')

    if allegro_lib.is_file() and (allegro_root / 'include' / 'allegro.h').is_file():
        print('Allegro 4 (DOSlegro) already built.')
    else:
        bash = TOOLCHAIN / 'devkitPro' / 'msys2' / 'usr' / 'bin' / 'bash.exe'
        if not bash.is_file():
            raise SystemExit(f'Missing MSYS2 bash required to build Allegro 4: {bash}')
        djgpp_bin_msys = to_msys(djgpp_dir / 'bin')
        al_msys = to_msys(allegro_root)
        jobs = max(1, min(8, os.cpu_count() or 4))
        cmd = f'export PATH="{djgpp_bin_msys}:/usr/bin:/bin"; cd "{al_msys}" && make -j{jobs} lib'
        print(f'Building Allegro 4 (liballeg.a) with {jobs} jobs...', flush=True)
        subprocess.run([str(bash), '-c', cmd], check=True)
        if not allegro_lib.is_file():
            raise SystemExit(f'Failed to build {allegro_lib}')
        print(f'Built Allegro 4 library at {allegro_lib}')

    cwsdpmi_dir = TOOLCHAIN / 'djgpp' / 'cwsdpmi'
    cwsdstub = cwsdpmi_dir / 'bin' / 'CWSDSTUB.EXE'
    if cwsdstub.is_file():
        print('CWSDPMI / CWSDSTUB already installed.')
    else:
        archive = download(*CWSDPMI)
        print('Extracting CWSDPMI...', flush=True)
        safe_extract(archive, cwsdpmi_dir)
        if not cwsdstub.is_file():
            raise SystemExit(f'Expected CWSDSTUB missing after extract: {cwsdstub}')
        print(f'Installed CWSDPMI at {cwsdpmi_dir}')

    inventory = {
        'djgpp': {
            'url': DJGPP[1],
            'sha256': DJGPP[2],
            'archive': DJGPP[0],
            'destination': str(djgpp_dir.relative_to(TOOLCHAIN)),
        },
        'allegro4': {
            'url': DOSLEGRO[1],
            'sha256': DOSLEGRO[2],
            'archive': DOSLEGRO[0],
            'destination': str(allegro_root.relative_to(TOOLCHAIN)),
        },
        'cwsdpmi': {
            'url': CWSDPMI[1],
            'sha256': CWSDPMI[2],
            'archive': CWSDPMI[0],
            'destination': str(cwsdpmi_dir.relative_to(TOOLCHAIN)),
        },
    }
    (DOWNLOADS / 'inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
