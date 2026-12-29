#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Install VitaSDK into .toolchain/vitasdk on Windows (via vdpm / Git Bash)."""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VITASDK_DIR = ROOT / '.toolchain' / 'vitasdk'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Only check if VitaSDK is installed')
    args = parser.parse_args()

    gcc = VITASDK_DIR / 'bin' / ('arm-vita-eabi-gcc.exe' if os.name == 'nt' else 'arm-vita-eabi-gcc')
    if gcc.is_file():
        print(f'VitaSDK already installed: {gcc}')
        return 0
    if args.check:
        print(f'VitaSDK not found at {VITASDK_DIR}')
        return 1

    # Prefer configured bash from maco.config; Windows' WSL launcher stub (WindowsApps)
    # prints a misleading "/bin/bash not found" error on hosts without WSL.
    sys.path.insert(0, str(ROOT / 'tools'))
    import emulator_paths
    bash = None
    candidates = [
        emulator_paths.config_path('next_bash'),
        emulator_paths.config_path('bash'),
        shutil.which('bash'),
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            bash = str(candidate)
            break
    if not bash:
        print('Error: Git Bash or MSYS2 bash is required to bootstrap VitaSDK.', file=sys.stderr)
        return 1

    VITASDK_DIR.mkdir(parents=True, exist_ok=True)
    cmd = (
        f'export VITASDK="{VITASDK_DIR.as_posix()}" && '
        'git clone --depth 1 https://github.com/vitasdk/vdpm /tmp/maco-vdpm && '
        'cd /tmp/maco-vdpm && ./bootstrap-vitasdk.sh && ./install-all.sh'
    )
    print(f'+ {bash} -lc "{cmd}"')
    subprocess.run([str(bash), '-lc', cmd], check=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
