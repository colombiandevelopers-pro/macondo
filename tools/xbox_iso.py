#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pack an nxdk Xbox build folder into an xISO (xdvdfs) image for xemu.

xemu boots Xbox disc images, not a bare ``default.xbe``.  nxdk ships the
BSD-licensed ``extract-xiso`` sources; this module builds them once with the
MinGW compiler already required by the Xbox port and keeps the executable under
``.toolchain/next/xbox/tools``.  The image is created with ``-m`` so the .xbe
media flags are left untouched, as xemu recommends for homebrew.

Run ``python tools/xbox_iso.py --check`` to verify the tool, or
``python tools/xbox_iso.py --create <folder> <output.iso>`` to pack manually.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TOOL = Path('.toolchain/next/xbox/tools/extract-xiso')
DEFAULT_NXDK = Path('.toolchain/next/xbox/nxdk')
RELATIVE_SOURCE = Path('tools/extract-xiso/extract-xiso.c')


class XisoError(RuntimeError):
    """The xISO packer is missing or could not create the image."""


def _exe() -> str:
    return '.exe' if os.name == 'nt' else ''


def _root(config=None) -> Path:
    return Path(config.root) if config is not None else ROOT


def _value(config, key: str) -> str:
    return str(config.value(key, '')).strip() if config is not None else ''


def tool_path(config=None) -> Path:
    """Return the configured or default packer path (it may not exist yet)."""
    root = _root(config)
    configured = _value(config, 'xiso')
    path = config.path_value('xiso', configured) if (config is not None and configured) else root / DEFAULT_TOOL
    path = Path(path)
    if not path.suffix:
        path = path.with_name(path.name + _exe())
    return path


def nxdk_root(config=None) -> Path:
    """Return the installed nxdk tree that carries the extract-xiso sources."""
    root = _root(config)
    configured = _value(config, 'nxdk')
    if config is not None and configured:
        return Path(config.path_value('nxdk', configured))
    return root / DEFAULT_NXDK


def source_file(config=None) -> Path:
    return nxdk_root(config) / RELATIVE_SOURCE


def compiler_path(config=None) -> Path:
    """Find a host C compiler for the tiny extract-xiso utility."""
    root = _root(config)
    configured = _value(config, 'xiso_cc')
    if config is not None and configured:
        candidate = Path(config.path_value('xiso_cc', configured))
        if candidate.is_file():
            return candidate
        located = shutil.which(configured)
        if located:
            return Path(located)
        raise XisoError(f'Configured xISO compiler not found: {configured}')
    if os.name == 'nt':
        native = _value(config, 'native_cc')
        if config is not None and native:
            bundled = Path(config.path_value('native_cc', native))
            if bundled.is_file():
                return bundled
        else:
            try:
                import emulator_paths
                bundled = emulator_paths.config_path('native_cc')
                if bundled and bundled.is_file():
                    return bundled
            except Exception:
                pass
    for name in (('gcc', 'cc') if os.name != 'nt' else ('gcc', 'clang', 'cc')):
        located = shutil.which(name)
        if located:
            return Path(located)
    raise XisoError('No C compiler found to build extract-xiso. '
                    'Install MinGW/GCC or set xiso_cc in maco.config.')


def _target_defines() -> list[str]:
    if os.name == 'nt':
        return []  # MinGW defines _WIN32 itself.
    if sys.platform == 'darwin':
        return ['-D__DARWIN__']
    return ['-D__LINUX__']


def ensure(config=None) -> Path:
    """Build extract-xiso once if needed and return its executable path."""
    target = tool_path(config)
    if target.is_file():
        return target
    source = source_file(config)
    if not source.is_file():
        raise XisoError(f'extract-xiso source not found: {source}. '
                        'Run tools/setup_next_ports.py to install nxdk.')
    compiler = compiler_path(config)
    target.parent.mkdir(parents=True, exist_ok=True)
    command = [str(compiler), '-O2', *_target_defines(), '-o', str(target), str(source)]
    print('Building xISO packer: ' + ' '.join(str(part) for part in command), flush=True)
    result = subprocess.run(command, cwd=str(_root(config)), capture_output=True,
                            text=True, errors='replace')
    if result.returncode or not target.is_file():
        target.unlink(missing_ok=True)
        detail = (result.stderr or result.stdout or '').strip()
        raise XisoError(f'Could not build extract-xiso with {compiler}'
                        + (f': {detail}' if detail else ''))
    return target


def create_xiso(config, folder, output, marker: str = 'default.xbe') -> Path:
    """Create ``output`` from ``folder`` (which holds ``marker``, e.g. ``default.xbe`` or ``default.xex``)."""
    folder = Path(folder).resolve()
    output = Path(output).resolve()
    if not (folder / marker).is_file():
        raise XisoError(f'Xbox build folder does not contain {marker}: {folder}')
    tool = ensure(config)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.unlink(missing_ok=True)
    # Absolute paths avoid extract-xiso resolving the folder relative to the
    # caller.  -m keeps the .xbe media flags untouched; xemu boots homebrew.
    command = [str(tool), '-m', '-c', str(folder), str(output)]
    result = subprocess.run(command, cwd=str(folder), capture_output=True,
                            text=True, errors='replace')
    if result.returncode or not output.is_file() or not output.stat().st_size:
        output.unlink(missing_ok=True)
        detail = (result.stderr or result.stdout or '').strip()
        raise XisoError(f'extract-xiso could not create {output}'
                        + (f': {detail}' if detail else ''))
    return output


def status(config=None) -> dict:
    """Report whether the packer and its sources are available."""
    target = tool_path(config)
    source = source_file(config)
    try:
        compiler = str(compiler_path(config))
    except XisoError:
        compiler = ''
    return {
        'tool': str(target),
        'tool_exists': target.is_file(),
        'source': str(source),
        'source_exists': source.is_file(),
        'compiler': compiler,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='report the packer/source paths without building')
    parser.add_argument('--create', nargs=2, metavar=('FOLDER', 'OUTPUT'),
                        help='pack a folder containing default.xbe into an xISO')
    args = parser.parse_args(argv)
    try:
        if args.check:
            print(json.dumps(status(), indent=2))
            return 0
        if args.create:
            iso = create_xiso(None, Path(args.create[0]), Path(args.create[1]))
            print(f'Created xISO: {iso}')
            return 0
        print(ensure(None))
        return 0
    except XisoError as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
