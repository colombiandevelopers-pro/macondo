#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install software-rendering libretro cores into RetroArch; no BIOS/ROMs.

Cores are written to the RetroArch ``cores`` directory configured in
``maco.config`` (or ``MACONDO_RETROARCH_CORES``). Temporary downloads and the
resulting inventory live under ``build/`` or the system temporary directory,
never inside ``.toolchain``.
"""
import concurrent.futures
import json
import tempfile
from pathlib import Path

import emulator_paths
from bootstrap_console_sdks import download, extract

ROOT = Path(__file__).resolve().parent.parent
CACHE = Path(tempfile.gettempdir()) / 'macondo-retroarch-cores'
CORES = ('virtualjaguar', 'parallel_n64')
WAVE1_CORES = ('vice_x64sc', 'frodo', 'atari800', 'mednafen_lynx', 'mednafen_wswan', 'bluemsx')
WAVE2_CORES = ('fuse', 'crocods', 'cap32', 'applewin', 'b2', 'vice_xvic', 'prosystem')
# Neo Geo Pocket Color: the mednafen_ngp core does not require a BIOS file.
NGPC_CORES = ('mednafen_ngp',)


def main():
    target = emulator_paths.cores_dir()
    target.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)

    def install(name):
        url = f'https://buildbot.libretro.com/nightly/windows/x86_64/latest/{name}_libretro.dll.zip'
        archive = CACHE / (name + '_libretro.dll.zip')
        digest = download(url, archive)
        core = target / (name + '_libretro.dll')
        if not core.is_file():
            extract(archive, target, strip_root=False)
        print(f'{name}: {core}')
        return name, {'url': url, 'sha256': digest,
                      'note': 'Mutable upstream nightly URL; installed in RetroArch.'}

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        inventory = dict(executor.map(install, CORES + WAVE1_CORES + WAVE2_CORES + NGPC_CORES))
    report = ROOT / 'build' / 'console-emulators.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps(inventory, indent=2) + '\n', encoding='utf-8')
    print(f'Cores directory: {target}')


if __name__ == '__main__':
    main()
