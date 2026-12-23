#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Locate the shared RetroArch installation, libretro cores and firmware.

``maco.config`` is authoritative: the ``[common] retroarch`` key points at the
frontend executable, while ``retroarch_cores`` and ``retroarch_system`` are
optional overrides. Environment variables ``MACONDO_RETROARCH``,
``MACONDO_RETROARCH_CORES`` and ``MACONDO_RETROARCH_SYSTEM`` take precedence.
No emulator binaries or copyrighted BIOS files live inside this repository.
"""
from __future__ import annotations

import configparser
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / 'maco.config'
DEFAULT_WINDOWS = Path('C:/RetroArch-Win64/retroarch.exe')


def _host():
    return 'windows' if os.name == 'nt' else ('macos' if sys.platform == 'darwin' else 'linux')


def _config_value(key: str) -> str:
    parser = configparser.ConfigParser(interpolation=None)
    if CONFIG.is_file():
        with CONFIG.open(encoding='utf-8-sig') as stream:
            parser.read_file(stream)
    for section in (_host(), 'common'):
        if parser.has_section(section):
            value = parser.get(section, key, fallback='').strip()
            if value:
                return value
    return ''


def _resolve(value: str) -> Path:
    path = Path(os.path.expanduser(value))
    return path if path.is_absolute() else ROOT / path


def config_path(key: str, env: str | None = None, default: str | Path | None = None) -> Path | None:
    """Resolve a path key: ``env`` variable first, then ``maco.config``
    (host section, then ``[common]``), then ``default``. Relative values are
    resolved against the repository root."""
    value = (os.environ.get(env, '') if env else '').strip() or _config_value(key)
    if value:
        return _resolve(value)
    return Path(default) if default else None


def config_paths(key: str, env: str | None = None, default=()) -> list[Path]:
    """Like :func:`config_path` for a ``;``-separated list of paths."""
    value = (os.environ.get(env, '') if env else '').strip() or _config_value(key)
    if value:
        return [_resolve(part.strip()) for part in value.split(';') if part.strip()]
    return [Path(p) for p in default]


def retroarch() -> Path:
    """Return the configured RetroArch executable (it may not exist yet)."""
    if os.environ.get('MACONDO_RETROARCH'):
        return _resolve(os.environ['MACONDO_RETROARCH'])
    value = _config_value('retroarch')
    if value:
        return _resolve(value)
    if sys.platform == 'win32' and DEFAULT_WINDOWS.is_file():
        return DEFAULT_WINDOWS
    return Path('retroarch' + ('.exe' if os.name == 'nt' else ''))


def retroarch_root() -> Path:
    executable = retroarch()
    return executable.parent if executable.parent != Path('.') else ROOT


def cores_dir() -> Path:
    if os.environ.get('MACONDO_RETROARCH_CORES'):
        return _resolve(os.environ['MACONDO_RETROARCH_CORES'])
    value = _config_value('retroarch_cores')
    return _resolve(value) if value else retroarch_root() / 'cores'


def system_dir() -> Path:
    if os.environ.get('MACONDO_RETROARCH_SYSTEM'):
        return _resolve(os.environ['MACONDO_RETROARCH_SYSTEM'])
    value = _config_value('retroarch_system')
    return _resolve(value) if value else retroarch_root() / 'system'


def core_path(name: str) -> Path:
    """Resolve a core by basename, with or without the libretro suffix."""
    filename = Path(name).name
    if not filename.endswith(('.dll', '.so', '.dylib')):
        filename += {'nt': '_libretro.dll', 'darwin': '_libretro.dylib'}.get(
            os.name, '_libretro.so')
    return cores_dir() / filename


def available(name: str) -> bool:
    return core_path(name).is_file()
