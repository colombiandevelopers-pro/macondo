#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install the Windows PortMaster (aarch64 glibc 2.31 + SDL2 + GLESv2) toolchain under .toolchain."""
import hashlib
import io
import json
import lzma
import os
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLCHAIN = ROOT / '.toolchain'
DOWNLOADS = TOOLCHAIN / 'downloads' / 'windows' / 'portmaster'

ZIG = (
    'zig-windows-x86_64-0.14.0.zip',
    'https://ziglang.org/download/0.14.0/zig-windows-x86_64-0.14.0.zip',
    'f53e5f9011ba20bbc3e0e6d0a9441b31eb227a97bac0e7d24172f1b8b27b4371',
)

UBUNTU_BASE = 'http://ports.ubuntu.com/ubuntu-ports/'
FOCAL_DEBS = [
    (
        'libsdl2-2.0-0_2.0.10+dfsg1-3_arm64.deb',
        UBUNTU_BASE + 'pool/universe/libs/libsdl2/libsdl2-2.0-0_2.0.10+dfsg1-3_arm64.deb',
        'e72dd51a9381540df229618550208f9dbc375b0e6e888aa97278f5fecb8cf6fd',
    ),
    (
        'libsdl2-dev_2.0.10+dfsg1-3_arm64.deb',
        UBUNTU_BASE + 'pool/universe/libs/libsdl2/libsdl2-dev_2.0.10+dfsg1-3_arm64.deb',
        'd52e8b667c9c6d8ad3b792c772d72db4b52f17d6df058e88569b3ed0baee2cab',
    ),
    (
        'libgles2_1.3.1-1_arm64.deb',
        UBUNTU_BASE + 'pool/main/libg/libglvnd/libgles2_1.3.1-1_arm64.deb',
        '472e98965cd8ccc8536f2a7e6f7fcae0c67056e1018ce206bff8361ca4657464',
    ),
    (
        'libgles-dev_1.3.1-1_arm64.deb',
        UBUNTU_BASE + 'pool/main/libg/libglvnd/libgles-dev_1.3.1-1_arm64.deb',
        '5ec50add6c92714aaa5509dd77df3a2a6220557d3bf0bea7704a544595f8286f',
    ),
    (
        'libglvnd0_1.3.1-1_arm64.deb',
        UBUNTU_BASE + 'pool/main/libg/libglvnd/libglvnd0_1.3.1-1_arm64.deb',
        'eef82b1ad201624beef7ba849069345adcc35e95a83afdd07198c96921f5ff7a',
    ),
    (
        'libegl-dev_1.3.1-1_arm64.deb',
        UBUNTU_BASE + 'pool/main/libg/libglvnd/libegl-dev_1.3.1-1_arm64.deb',
        '2d26b8e3d085792b9fc588a89cef229b129adbfe11ab4100c4367cb7177c430a',
    ),
    (
        'libgl-dev_1.3.1-1_arm64.deb',
        UBUNTU_BASE + 'pool/main/libg/libglvnd/libgl-dev_1.3.1-1_arm64.deb',
        'a6663cfb40ebb9ec76f3576640cf064d3681396ea75ecd622eb1519c7852f3dd',
    ),
]


def download(name, url, expected):
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / name
    if not target.is_file():
        print(f'Downloading {url}', flush=True)
        partial = target.with_suffix('.partial')
        request = urllib.request.Request(url, headers={'User-Agent': 'Macondo-PortMaster-setup'})
        try:
            with urllib.request.urlopen(request, timeout=240) as response, partial.open('wb') as output:
                while True:
                    block = response.read(1024 * 1024)
                    if not block:
                        break
                    output.write(block)
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != expected:
        raise SystemExit(f'Checksum mismatch for {target}: {digest} != {expected}')
    return target


def safe_extract_zip(archive, destination):
    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as source:
        for entry in source.infolist():
            path = (destination / entry.filename).resolve()
            if path != destination and destination not in path.parents:
                raise SystemExit(f'Unsafe archive path: {entry.filename}')
        source.extractall(destination)


def extract_deb(deb_path, destination, symlinks):
    data = deb_path.read_bytes()
    if not data.startswith(b'!<arch>\n'):
        raise SystemExit(f'Not an ar/.deb archive: {deb_path}')
    pos = 8
    tar_payload = None
    tar_name = ''
    while pos + 60 <= len(data):
        header = data[pos:pos + 60]
        pos += 60
        if header[58:60] != b'`\n':
            raise SystemExit(f'Corrupt ar header in {deb_path}')
        name = header[0:16].decode('ascii', 'replace').strip().rstrip('/')
        size = int(header[48:58].decode('ascii').strip())
        payload = data[pos:pos + size]
        pos += size + (size % 2)
        if name.startswith('data.tar'):
            tar_name = name
            tar_payload = payload
            break
    if tar_payload is None:
        raise SystemExit(f'No data.tar.* found in {deb_path}')

    if tar_name.endswith('.xz'):
        raw_tar = lzma.decompress(tar_payload)
        stream = io.BytesIO(raw_tar)
        mode = 'r:'
    else:
        stream = io.BytesIO(tar_payload)
        mode = 'r:*'

    destination = destination.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=stream, mode=mode) as tf:
        for member in tf.getmembers():
            rel = member.name.lstrip('./')
            if not rel:
                continue
            target = (destination / rel).resolve()
            if target != destination and destination not in target.parents:
                raise SystemExit(f'Unsafe deb path: {member.name}')
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
            elif member.isreg():
                target.parent.mkdir(parents=True, exist_ok=True)
                src = tf.extractfile(member)
                if src is not None:
                    target.write_bytes(src.read())
            elif member.issym():
                symlinks.append((target, member.linkname))


def resolve_symlinks(destination, symlinks):
    destination = destination.resolve()
    # Multi-pass resolution in case of chained symlinks.
    for _ in range(4):
        remaining = []
        for link_path, target_name in symlinks:
            if link_path.exists():
                continue
            if target_name.startswith('/'):
                src = (destination / target_name.lstrip('/')).resolve()
            else:
                src = (link_path.parent / target_name).resolve()
            if src != destination and destination not in src.parents:
                continue
            if src.is_file():
                link_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, link_path)
            else:
                remaining.append((link_path, target_name))
        symlinks = remaining
        if not symlinks:
            break


def main():
    if os.name != 'nt':
        raise SystemExit('This installer is for Windows; install Zig 0.14+ and an Ubuntu 20.04 arm64 SDL2/GLES2 sysroot on your host.')

    zig_dir = TOOLCHAIN / 'zig' / 'zig-windows-x86_64-0.14.0'
    zig_exe = zig_dir / 'zig.exe'
    if zig_exe.is_file():
        print('Zig 0.14.0 already installed.')
    else:
        archive = download(*ZIG)
        print('Extracting Zig 0.14.0...', flush=True)
        safe_extract_zip(archive, TOOLCHAIN / 'zig')
        if not zig_exe.is_file():
            raise SystemExit(f'Expected zig.exe missing after extract: {zig_exe}')
        print(f'Installed Zig at {zig_dir}')

    sysroot = TOOLCHAIN / 'portmaster' / 'sysroot'
    sdl_h = sysroot / 'usr' / 'include' / 'SDL2' / 'SDL.h'
    gles_h = sysroot / 'usr' / 'include' / 'GLES2' / 'gl2.h'
    khr_h = sysroot / 'usr' / 'include' / 'KHR' / 'khrplatform.h'
    sdl_so = sysroot / 'usr' / 'lib' / 'aarch64-linux-gnu' / 'libSDL2.so'
    gles_so = sysroot / 'usr' / 'lib' / 'aarch64-linux-gnu' / 'libGLESv2.so'
    if sdl_h.is_file() and gles_h.is_file() and khr_h.is_file() and sdl_so.is_file() and gles_so.is_file():
        print('PortMaster Ubuntu 20.04 (focal) arm64 SDL2/GLES2 sysroot already installed.')
    else:
        symlinks = []
        for deb in FOCAL_DEBS:
            deb_path = download(*deb)
            print(f'Extracting {deb[0]}...', flush=True)
            extract_deb(deb_path, sysroot, symlinks)
        resolve_symlinks(sysroot, symlinks)
        for required in (sdl_h, gles_h, khr_h, sdl_so, gles_so):
            if not required.is_file():
                raise SystemExit(f'Missing expected sysroot file after extraction: {required}')
        print(f'Installed PortMaster sysroot at {sysroot}')

    inventory = {
        'zig': {
            'url': ZIG[1],
            'sha256': ZIG[2],
            'archive': ZIG[0],
            'destination': str(zig_dir.relative_to(TOOLCHAIN)),
        },
        'focal_arm64_debs': [
            {'name': name, 'url': url, 'sha256': sha} for name, url, sha in FOCAL_DEBS
        ],
        'sysroot': str(sysroot.relative_to(TOOLCHAIN)),
    }
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    (DOWNLOADS / 'inventory.json').write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
