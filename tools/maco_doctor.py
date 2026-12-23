#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Safe path diagnostics and repair for Macondo.

The tool checks the maco.config configuration, host executables, configured
tools/SDKs and IDE data. With --fix it repairs old paths after moving the
project, fills detectable tools and updates settings.json/session.json. It
does not download SDKs or convert Windows binaries to Linux/macOS binaries.
"""
from __future__ import annotations

import argparse
import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

HOSTS = ('windows', 'linux', 'macos')

# maco.config keys that contain paths or executables.
PATH_KEYS = {
    'python': 'file',
    'retroarch': 'file',
    'ffmpeg': 'file',
    'gbdk': 'dir',
    'cc65': 'dir',
    'neslib': 'dir',
    'z88dk': 'dir',
    'applecommander': 'file',
    'wonderful': 'dir',
    'ngpcraft': 'file',
    'djgpp': 'dir',
    'allegro4': 'dir',
    'cwsdstub': 'file',
    'zig': 'file',
    'portmaster_sysroot': 'dir',
    'emsdk': 'dir',
    'devkitpro': 'dir',
    'devkitppc': 'dir',
    'devkitarm': 'dir',
    'devkita64': 'dir',
    'libogc': 'dir',
    'libnds': 'dir',
    'libctru': 'dir',
    'libnx': 'dir',
    'calico': 'dir',
    'kallistios': 'dir',
    'libyaul': 'dir',
    'libdragon_source': 'dir',
    'n64_inst': 'dir',
    'n64_compat_ipl3': 'file',
    'jaguar_sdk': 'dir',
    'ngdevkit': 'dir',
    'ps2dev': 'dir',
    'pspdev': 'dir',
    'nxdk': 'dir',
    'xiso': 'any',
    'llvm': 'dir',
    'winflexbison': 'dir',
    'android_ndk': 'dir',
    'android_sdk': 'dir',
    'next_bash': 'file',
    'make': 'file',
    'cmake': 'file',
    'ninja': 'file',
    'bash': 'file',
    'java': 'file',
    'gbafix': 'file',
    'sgdk': 'dir',
    'pvsneslib': 'dir',
    'psn00bsdk': 'dir',
    'runtime_windows': 'file',
    'runtime_linux': 'file',
    'runtime_macos': 'file',
    'dreamcast_env': 'file',
    'sh4_toolchain': 'dir',
    'dreamcast_arm': 'dir',
    'dreamcast_objcopy': 'file',
    'cdi4dc': 'file',
    'native_cc': 'file',
    'xorrisofs': 'file',
    'mingw': 'dir',
    'raylib': 'dir',
    'sdcc': 'dir',
    'naken_asm': 'file',  # Phase 5 direct-asm backends: Fairchild F8 (.f8) and Intel 8048 (.8048)
    'v810_gcc': 'dir',
    'v810_llvm': 'dir',
    '3do_devkit': 'dir',
    'cdi_sdk': 'dir',
    'cdi_master': 'any',
    'playdate_sdk': 'dir',
    'playdate_host_cc': 'file',
    'coco_cmoc': 'file',
    'coco_cpp': 'file',
    'pokemini_cc88': 'file',
    'ps3dk': 'dir',
    'mame': 'file',
    'astrocade_rompath': 'dir',
    'coco_rompath': 'dir',
    'loopy_rompath': 'dir',
    'ti99_rompath': 'dir',
    'sh2eb_gcc': 'file',
    'tms9900_gcc': 'dir',
    'vitasdk': 'dir',
    'xsdk': 'dir',
    'xsdk_root': 'dir',
    'eka2l1': 'file',
    'gwemu': 'file',
}

NON_EXECUTABLE_FILE_KEYS = {
    'applecommander', 'cwsdstub', 'dreamcast_env', 'n64_compat_ipl3',
    'runtime_windows', 'runtime_linux', 'runtime_macos',
}

# Keys resolved by build_port with config.tool(): a name without separators
# is searched on PATH. The remaining keys are paths relative to maco.config.
TOOL_SEARCH_KEYS = {
    'python', 'retroarch', 'ffmpeg', 'make', 'cmake', 'ninja', 'bash',
    'java', 'zig', 'gbafix', 'ngpcraft', 'native_cc', 'xorrisofs',
    'next_bash', 'mame',
}

COMMAND_CANDIDATES = {
    'python': ('python3', 'python'),
    'make': ('make',),
    'cmake': ('cmake',),
    'ninja': ('ninja',),
    'bash': ('bash',),
    'java': ('java',),
    'ffmpeg': ('ffmpeg',),
    'retroarch': ('retroarch',),
    'zig': ('zig',),
    'native_cc': ('cc', 'gcc', 'clang'),
    'xorrisofs': ('xorrisofs',),
    'mame': ('mame', 'mame.exe'),
}

RELATIVE_CANDIDATES = {
    'gbdk': ('.toolchain/gbdk',),
    'cc65': ('.toolchain/cc65-snapshot', '.toolchain/cc65'),
    'sdcc': ('.toolchain/sdcc',),
    'neslib': ('.toolchain/neslib',),
    'z88dk': ('.toolchain/z88dk/z88dk',),
    'applecommander': ('.toolchain/applecommander/AppleCommander-ac-1.9.0.jar',),
    'wonderful': ('.toolchain/devkitPro/msys2/opt/wonderful',),
    'djgpp': ('.toolchain/djgpp/djgpp',),
    'allegro4': ('.toolchain/allegro4/DOSlegro-main',),
    'musashi': ('.toolchain/musashi',),
    'cwsdstub': ('.toolchain/djgpp/cwsdpmi/bin/CWSDSTUB.EXE',),
    'coco_cmoc': ('.toolchain/coco/cmoc/usr/bin/cmoc.exe',
                  '.toolchain/coco/cmoc/usr/bin/cmoc'),
    'coco_cpp': ('.toolchain/mingw/mingw64/bin/cpp.exe',
                 '.toolchain/mingw/mingw64/bin/cpp'),
    'pokemini_cc88': ('.toolchain/pokemini/c88tools/bin/cc88.exe',
                      '.toolchain/pokemini/c88tools/bin/cc88'),
    'portmaster_sysroot': ('.toolchain/portmaster/sysroot',),
    'devkitpro': ('.toolchain/devkitPro',),
    'devkitppc': ('.toolchain/devkitPro/devkitPPC',),
    'devkitarm': ('.toolchain/devkitPro/devkitARM',),
    'devkita64': ('.toolchain/devkitPro/devkitA64',),
    'libogc': ('.toolchain/devkitPro/libogc',),
    'libnds': ('.toolchain/devkitPro/libnds',),
    'libctru': ('.toolchain/devkitPro/libctru',),
    'libnx': ('.toolchain/devkitPro/libnx',),
    'calico': ('.toolchain/devkitPro/calico',),
    'kallistios': ('.toolchain/console-ports/dreamcast',),
    'dreamcast_env': ('.toolchain/console-ports/dreamcast-macondo.env',),
    'sh4_toolchain': ('.toolchain/console-ports/sh4-toolchain/sh-elf',),
    'dreamcast_arm': ('.toolchain/console-ports/arm-dc-toolchain/arm-eabi',),
    'dreamcast_objcopy': ('.toolchain/console-ports/sh4-toolchain/sh-elf/bin/sh-elf-objcopy.exe',),
    'cdi4dc': ('.toolchain/console-ports/img4dc/bin/cdi4dc.exe',),
    'xorrisofs': ('.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe',),
    'mingw': ('.toolchain/mingw/mingw64',),
    'raylib': ('.toolchain/raylib/raylib-5.5_win64_mingw-w64',),
    'native_cc': ('.toolchain/mingw/mingw64/bin/gcc.exe', '.toolchain/mingw/mingw64/bin/gcc'),
    'libdragon_source': ('.toolchain/console-ports/n64',),
    'n64_inst': ('.toolchain/console-ports/n64-toolchain',),
    'n64_compat_ipl3': ('.toolchain/console-ports/n64/boot/bin/ipl3_compat.z64',),
    'jaguar_sdk': ('.toolchain/console-ports/jaguar',),
    'ngdevkit': ('.toolchain/console-ports/neogeo',),
    'ps2dev': ('.toolchain/ps2dev',),
    'pspdev': ('.toolchain/pspdev',),
    'nxdk': ('.toolchain/next/xbox/nxdk',),
    'xiso': ('.toolchain/next/xbox/tools/extract-xiso',),
    'llvm': ('.toolchain/next/llvm',),
    'v810_llvm': ('.toolchain/llvm-v810',),
    '3do_devkit': ('.toolchain/3do-devkit',),
    'cdi_sdk': ('.toolchain/cdi-sdk',),
    'cdi_master': ('tools/cdi-native-master/cdi_master.py',),
    'playdate_sdk': ('.toolchain/playdate-sdk',),
    'playdate_host_cc': ('.toolchain/mingw/mingw64/bin/gcc.exe',),
    'sh2eb_gcc': ('.toolchain/console-ports/yaul-win64/sh2eb-elf/bin/sh2eb-elf-gcc.exe',
                  '.toolchain/console-ports/sh2eb-elf/bin/sh2eb-elf-gcc'),
    'tms9900_gcc': ('.toolchain/tms9900-gcc/tigcc',),
    'vitasdk': ('.toolchain/vitasdk',),
    'xsdk': ('.toolchain/xsdk-gcc',),
    'xsdk_root': ('.toolchain/xsdk',),
    'ps3dk': ('.toolchain/ps3dk/ps3-sdk-v0.39.0-windows-x86_64',),
    'winflexbison': ('.toolchain/next/winflexbison',),
    'android_ndk': ('.toolchain/android-ndk-r30',),
    'android_sdk': ('.toolchain/android-sdk',),
    'gwemu': ('.toolchain/gwemu/gwemu-portable.exe',),
}

MACHO_MAGICS = {
    b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\xca\xfe\xba\xbe',
    b'\xbe\xba\xfe\xca', b'\xce\xfa\xed\xfe', b'\xfe\xed\xfa\xce',
}

REPO_URL = 'https://github.com/colombiandevelopers-pro/macondo'
REPO_BUILDING_URL = REPO_URL + '/blob/main/BUILDING.md'

RESOURCE_URLS = {
    'python': 'https://www.python.org/downloads/',
    'retroarch': 'https://www.retroarch.com/',
    'retrobat': 'https://www.retrobat.ovh/',
    'ffmpeg': 'https://ffmpeg.org/download.html',
    'gbdk': 'https://github.com/gbdk-2020/gbdk-2020/releases',
    'cc65': 'https://cc65.github.io/',
    'neslib': 'https://github.com/clbr/neslib',
    'z88dk': 'https://z88dk.org/',
    'applecommander': 'https://github.com/AppleCommander/AppleCommander/releases',
    'wonderful': 'https://wonderful.asie.pl/',
    'ngpcraft': 'https://github.com/Tixul/NgpCraft_Toolchain/releases',
    'djgpp': 'https://github.com/andrewwutw/build-djgpp/releases',
    'allegro4': 'https://github.com/SuperIlu/DOSlegro',
    'cwsdstub': 'https://www.ibiblio.org/pub/micro/pc-stuff/freedos/files/util/system/cwdpmi/',
    'zig': 'https://ziglang.org/download/',
    'portmaster_sysroot': 'https://portmaster.games/',
    'emsdk': 'https://emscripten.org/docs/getting_started/downloads.html',
    'devkitpro': 'https://devkitpro.org/wiki/Getting_Started',
    'devkitppc': 'https://devkitpro.org/wiki/Getting_Started',
    'devkitarm': 'https://devkitpro.org/wiki/Getting_Started',
    'devkita64': 'https://devkitpro.org/wiki/Getting_Started',
    'libogc': 'https://devkitpro.org/wiki/Getting_Started',
    'libnds': 'https://devkitpro.org/wiki/Getting_Started',
    'libctru': 'https://devkitpro.org/wiki/Getting_Started',
    'libnx': 'https://devkitpro.org/wiki/Getting_Started',
    'calico': 'https://devkitpro.org/wiki/Getting_Started',
    'gbafix': 'https://devkitpro.org/wiki/Getting_Started',
    'kallistios': 'https://github.com/KallistiOS/KallistiOS',
    'libyaul': 'https://github.com/yaul-org/libyaul',
    'libdragon_source': 'https://github.com/DragonMinded/libdragon',
    'n64_inst': 'https://github.com/DragonMinded/libdragon/wiki/Installing-the-toolchain',
    'n64_compat_ipl3': 'https://github.com/DragonMinded/libdragon',
    'jaguar_sdk': 'https://github.com/cubanismo/jaguar-sdk',
    'ngdevkit': 'https://github.com/dciabrin/ngdevkit',
    'ps2dev': 'https://github.com/ps2dev/ps2dev/releases',
    'pspdev': 'https://github.com/pspdev/pspdev',
    'nxdk': 'https://github.com/XboxDev/nxdk',
    'xiso': 'https://github.com/XboxDev/nxdk',
    'llvm': 'https://github.com/llvm/llvm-project/releases',
    'cdi_sdk': 'https://github.com/TwBurn/cdi-sdk',
    'cdi_master': REPO_BUILDING_URL,
    'playdate_sdk': 'https://play.date/dev/',
    'playdate_host_cc': 'https://www.mingw-w64.org/',
    'coco_cmoc': 'https://github.com/mikedaley/cmoc',
    'coco_cpp': 'https://www.mingw-w64.org/',
    'pokemini_cc88': 'https://github.com/pokemon-mini/c88tools',
    'ps3dk': 'https://github.com/FirebirdTA01/PS3DK/releases',
    'mame': 'https://www.mamedev.org/',
    'sh2eb_gcc': 'https://github.com/yaul-org/libyaul',
    'tms9900_gcc': REPO_BUILDING_URL,
    'vitasdk': 'https://github.com/vitasdk/vdpm',
    'xsdk': 'https://github.com/xenosworks/xsdk',
    'xsdk_root': 'https://github.com/xenosworks/xsdk',
    'eka2l1': 'https://github.com/EKA2L1/EKA2L1',
    'gwemu': 'https://github.com/slash-proc/gwemu',
    'winflexbison': 'https://github.com/lexxmark/winflexbison/releases',
    'android_ndk': 'https://developer.android.com/studio',
    'android_sdk': 'https://developer.android.com/studio',
    'next_bash': 'https://git-scm.com/download/win',
    'make': 'https://www.gnu.org/software/make/',
    'cmake': 'https://cmake.org/download/',
    'ninja': 'https://github.com/ninja-build/ninja/releases',
    'bash': 'https://www.msys2.org/',
    'java': 'https://adoptium.net/temurin/releases/',
    'sgdk': 'https://github.com/Stephane-D/SGDK',
    'pvsneslib': 'https://github.com/alekmaul/pvsneslib/releases',
    'psn00bsdk': 'https://github.com/Lameguy64/PSn00bSDK/releases',
    'dreamcast_env': 'https://github.com/KallistiOS/KallistiOS',
    'runtime_windows': REPO_BUILDING_URL,
    'runtime_linux': REPO_BUILDING_URL,
    'runtime_macos': REPO_BUILDING_URL,
    'macoc': REPO_BUILDING_URL,
    'macorun': REPO_BUILDING_URL,
}


def resource_url(key: str) -> str | None:
    return RESOURCE_URLS.get(key)


def missing_resource_urls(findings: list['Finding']) -> list[tuple[str, str]]:
    rows = []
    seen = set()
    for finding in findings:
        if finding.level not in ('warn', 'error') or not finding.url:
            continue
        key = (finding.name, finding.url)
        if key in seen:
            continue
        seen.add(key)
        rows.append(key)
    return rows


@dataclass
class Finding:
    level: str  # ok, info, warn, error
    name: str
    message: str
    url: str | None = None


def host_name() -> str:
    return 'windows' if os.name == 'nt' else ('macos' if sys.platform == 'darwin' else 'linux')


def exe_suffix(host: str) -> str:
    return '.exe' if host == 'windows' else ''


def executable_format_ok(path: Path, host: str) -> bool:
    try:
        magic = path.read_bytes()[:4]
    except OSError:
        return False
    if host == 'windows':
        return magic[:2] == b'MZ'
    if host == 'linux':
        return magic == b'\x7fELF'
    return magic in MACHO_MAGICS


def is_absolute_config_value(value: str) -> bool:
    return (value.startswith('/') or value.startswith('\\') or
            bool(re.match(r'^[A-Za-z]:[/\\]', value)) or value.startswith('~'))


def is_windows_drive_path(value: str) -> bool:
    return bool(re.match(r'^[A-Za-z]:[/\\]', value))


def path_like_value(value: str) -> bool:
    return '/' in value or '\\' in value or is_absolute_config_value(value)


class ConfigFile:
    """Read compatible with build_port.Config and edit while preserving comments."""

    def __init__(self, path: Path, host: str):
        self.path = Path(path)
        self.host = host
        self.parser = configparser.ConfigParser(interpolation=None)
        self.lines: list[str] = []
        self.parse_error: str | None = None
        self._load()

    def _load(self) -> None:
        if not self.path.is_file():
            return
        with self.path.open(encoding='utf-8-sig', newline='') as stream:
            text = stream.read()
        self.lines = text.splitlines(keepends=True)
        try:
            self.parser.read_string(''.join(self.lines))
        except configparser.Error as error:
            self.parse_error = str(error)
            self.parser = configparser.ConfigParser(interpolation=None)

    def _reload_parser(self) -> None:
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(''.join(self.lines))
        self.parser = parser

    def value(self, key: str, default: str = '') -> str:
        value = self.parser.get(self.host, key, fallback='').strip()
        return value or self.parser.get('common', key, fallback=default).strip() or default

    def is_configured(self, key: str) -> bool:
        return (self.parser.has_option(self.host, key) or
                self.parser.has_option('common', key))

    def _newline(self) -> str:
        for line in self.lines:
            if line.endswith('\r\n'):
                return '\r\n'
            if line.endswith('\n'):
                return '\n'
        return '\n'

    @staticmethod
    def _line_key(line: str):
        body = line.rstrip('\r\n')
        ending = line[len(body):]
        stripped = body.lstrip()
        if not stripped or stripped.startswith(('#', ';', '[')) or '=' not in body:
            return None
        before, after = body.split('=', 1)
        key = before.strip()
        if not key:
            return None
        gap = after[:len(after) - len(after.lstrip())]
        prefix = before + '=' + gap
        value = after.lstrip().rstrip()
        return key, prefix, value, ending

    def _section_bounds(self, section: str):
        header = None
        for index, line in enumerate(self.lines):
            match = re.match(r'^\s*\[([^\]]+)\]', line)
            if not match:
                continue
            if header is not None:
                return header, index
            if match.group(1).strip().lower() == section.lower():
                header = index
        if header is not None:
            return header, len(self.lines)
        return None

    def set_value(self, section: str, key: str, value: str) -> bool:
        bounds = self._section_bounds(section)
        newline = self._newline()
        if bounds is None:
            if self.lines and not self.lines[-1].endswith(('\n', '\r')):
                self.lines[-1] += newline
            if self.lines and self.lines[-1].strip():
                self.lines.append(newline)
            self.lines.append(f'[{section}]{newline}')
            self.lines.append(f'{key} = {value}{newline}')
            self._reload_parser()
            return True
        header, end = bounds
        for index in range(header + 1, end):
            parsed = self._line_key(self.lines[index])
            if parsed and parsed[0].lower() == key.lower():
                if parsed[2] == value:
                    return False
                self.lines[index] = parsed[1] + value + parsed[3]
                self._reload_parser()
                return True
        insert = end
        while insert > header + 1 and not self.lines[insert - 1].strip():
            insert -= 1
        if insert > 0 and not self.lines[insert - 1].endswith(('\n', '\r')):
            self.lines[insert - 1] += newline
        self.lines.insert(insert, f'{key} = {value}{newline}')
        self._reload_parser()
        return True

    def rewrite_values(self, transform) -> list[tuple[str, str, str, str]]:
        """Apply transform(section, key, value) -> new value or None."""
        changes = []
        section = None
        for index, line in enumerate(self.lines):
            header = re.match(r'^\s*\[([^\]]+)\]', line)
            if header:
                section = header.group(1).strip().lower()
                continue
            if section is None:
                continue
            parsed = self._line_key(line)
            if not parsed:
                continue
            key, prefix, value, ending = parsed
            if key.lower() not in PATH_KEYS:
                continue
            updated = transform(section, key.lower(), value)
            if updated is not None and updated != value:
                self.lines[index] = prefix + updated + ending
                changes.append((section, key.lower(), value, updated))
        if changes:
            self._reload_parser()
        return changes

    def save(self) -> None:
        data = ''.join(self.lines).encode('utf-8')
        _atomic_write_bytes(self.path, data)


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(prefix='.maco-doctor-', dir=path.parent, delete=False) as tmp:
        temporary = Path(tmp.name)
        tmp.write(data)
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def load_json(path: Path):
    try:
        return json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        return None


def save_json(path: Path, data) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + '\n'
    _atomic_write_bytes(path, text.encode('utf-8'))


def resolve_config_entry(config: ConfigFile, key: str, root: Path, host: str):
    """Return (value, found_path_or_None, detail)."""
    value = config.value(key)
    if not value and key == 'python':
        env_value = os.environ.get('MACO_PYTHON', '').strip()
        if env_value:
            value = env_value
        else:
            value = 'python3'
    if not value:
        return '', None, ''
    expanded = os.path.expanduser(value)
    if host != 'windows' and is_windows_drive_path(expanded):
        return value, None, f'Windows absolute path on {host} host'
    if key in TOOL_SEARCH_KEYS and not path_like_value(expanded):
        found = shutil.which(value)
        return value, (Path(found) if found else None), found or f'{value} (not found on PATH)'
    path = Path(expanded)
    if not path.is_absolute():
        path = root / path
    if key == 'xiso' and host == 'windows' and not path.exists() and not path.suffix:
        alternative = path.with_name(path.name + '.exe')
        if alternative.exists():
            path = alternative
    return value, path, str(path)


def candidate_for_key(key: str, root: Path, host: str) -> str | None:
    kind = PATH_KEYS.get(key)
    if not kind:
        return None
    suffix = exe_suffix(host)

    for command in COMMAND_CANDIDATES.get(key, ()):
        if shutil.which(command):
            return command
    if key == 'python' and sys.version_info >= (3, 9):
        interpreter = Path(sys.executable)
        if interpreter.is_file():
            return str(interpreter)
    if key == 'java':
        java_home = os.environ.get('JAVA_HOME', '').strip()
        if java_home:
            java = Path(java_home) / 'bin' / ('java' + suffix)
            if java.is_file():
                return str(java)

    relative = list(RELATIVE_CANDIDATES.get(key, ()))
    if host == 'windows':
        relative += [
            '.toolchain/next/xbox/tools/extract-xiso.exe',
            '.toolchain/emsdk/emsdk-4.0.9',
            '.toolchain/common/ffmpeg/windows-x64/ffmpeg.exe',
            '.toolchain/devkitPro/tools/bin/gbafix.exe',
            '.toolchain/devkitPro/msys2/usr/bin/bash.exe',
            '.toolchain/zig/zig-windows-x86_64-0.14.0/zig.exe',
            '.toolchain/ngpc/ngpcraft/ngpcraft.exe',
            '.toolchain/sgdk/SGDK-master',
            '.toolchain/pvsneslib/pvsneslib',
            '.toolchain/psn00bsdk/PSn00bSDK-0.24-win32',
            '.toolchain/console-ports/yaul-win64/sh2eb-elf',
        ]
    else:
        relative += [
            '.toolchain/emsdk',
            '.toolchain/devkitPro/tools/bin/gbafix',
            '.toolchain/sgdk/' + host,
            '.toolchain/pvsneslib/' + host,
            '.toolchain/psn00bsdk/' + host,
        ]
    for item in relative:
        path = root / item
        if kind == 'dir' and path.is_dir():
            return item
        if kind == 'file' and path.is_file():
            return item
        if kind == 'any' and path.exists():
            return item

    if host == 'windows':
        known = {
            'retroarch': ['C:/RetroArch-Win64/retroarch.exe'],
            'next_bash': ['C:/Program Files/Git/bin/bash.exe',
                          'C:/Program Files/Git/usr/bin/bash.exe'],
            'gbafix': ['.toolchain/devkitPro/tools/bin/gbafix.exe'],
            'coco_cmoc': ['.toolchain/coco/cmoc/usr/bin/cmoc.exe'],
            'coco_cpp': ['.toolchain/mingw/mingw64/bin/cpp.exe'],
            'pokemini_cc88': ['.toolchain/pokemini/c88tools/bin/cc88.exe'],
            'mame': ['C:/retrobat/emulators/mame/mame.exe'],
            'astrocade_rompath': ['C:/retrobat/bios'],
            'coco_rompath': ['C:/retrobat/bios'],
            'loopy_rompath': ['C:/retrobat/bios'],
            'ti99_rompath': ['C:/retrobat/bios'],
        }.get(key, [])
        for item in known:
            path = Path(item)
            if (kind == 'dir' and path.is_dir()) or (kind == 'file' and path.is_file()):
                return item.replace('\\', '/')
    if key == 'retroarch':
        env_value = os.environ.get('MACONDO_RETROARCH', '').strip()
        if env_value and Path(os.path.expanduser(env_value)).is_file():
            return env_value
    return None


def config_entry_status(key: str, value: str, found: Path | None, root: Path,
                        config: ConfigFile, host: str) -> Finding:
    kind = PATH_KEYS[key]
    if not value:
        return Finding('info', key, 'no value in maco.config; default/PATH value will be used')
    url = resource_url(key)
    if found is None:
        if key == 'python':
            return Finding('error', key,
                           f'{value!r} was not found. Install Python 3.9+ or set python in [{host}] of {config.path}.',
                           url)
        return Finding('warn', key,
                       f'{value!r} was not found. Install the tool/SDK or fix {key} in [{host}] of {config.path}.',
                       url)
    resolved = found
    if kind == 'dir':
        if not resolved.is_dir():
            return Finding('warn', key, f'{value!r} is not a directory: {resolved}', url)
        return Finding('ok', key, f'directory: {resolved}')
    if kind == 'any':
        if not resolved.exists():
            return Finding('warn', key, f'{value!r} does not exist: {resolved}', url)
        return Finding('ok', key, f'exists: {resolved}')
    if not resolved.is_file():
        return Finding('warn', key, f'{value!r} is not a file: {resolved}', url)
    if host != 'windows' and key not in NON_EXECUTABLE_FILE_KEYS:
        if str(value).lower().endswith('.exe'):
            return Finding('warn', key,
                           f'{resolved} looks like a Windows binary; install the native {host} version ({key}).',
                           url)
        if not os.access(resolved, os.X_OK):
            return Finding('warn', key, f'{resolved} is not executable.', url)
    if key.startswith('runtime_'):
        target = key.split('_', 1)[1]
        if target in HOSTS and not executable_format_ok(resolved, target):
            return Finding('warn', key, f'{resolved} does not look like a valid executable for {target}.', url)
    if key == 'python':
        if resolved.name.lower().startswith('python') or os.access(resolved, os.X_OK):
            version = python_version(resolved)
            if version is None:
                return Finding('warn', key, f'{resolved}: could not query Python version.', url)
            if version < (3, 9):
                return Finding('error', key, f'{resolved}: Python {version[0]}.{version[1]} is older than 3.9.', url)
            return Finding('ok', key, f'Python {version[0]}.{version[1]}: {resolved}')
        return Finding('warn', key, f'{resolved} is not a Python executable.', url)
    return Finding('ok', key, f'{resolved}')


def python_version(executable: Path):
    try:
        result = subprocess.run(
            [str(executable), '-c', 'import sys; print("%d.%d" % sys.version_info[:2])'],
            capture_output=True, text=True, timeout=8, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    match = re.search(r'(\d+)\.(\d+)', result.stdout)
    return (int(match.group(1)), int(match.group(2))) if match else None


def check_macondo_config(config: ConfigFile, root: Path, host: str) -> list[Finding]:
    findings = []
    if not config.path.is_file():
        findings.append(Finding('error', 'maco.config', f'{config.path} does not exist.'))
        return findings
    if config.parse_error:
        findings.append(Finding('error', 'maco.config', f'INI syntax error: {config.parse_error}'))
        return findings
    findings.append(Finding('ok', 'maco.config', f'{config.path} (active section: [{host}])'))

    keys = {key for key in PATH_KEYS if config.is_configured(key)}
    if 'python' not in keys:
        keys.add('python')
    for key in sorted(keys, key=lambda item: (item != 'python', item)):
        value, found, _detail = resolve_config_entry(config, key, root, host)
        findings.append(config_entry_status(key, value, found, root, config, host))
    return findings


def relative_under(path: Path, base: Path):
    try:
        return path.resolve(strict=False).relative_to(base.resolve(strict=False))
    except ValueError:
        return None


def detect_retroarch(root: Path, host: str) -> str | None:
    found = shutil.which('retroarch')
    if found:
        return 'retroarch'
    if host == 'windows':
        candidate = Path('C:/RetroArch-Win64/retroarch.exe')
        if candidate.is_file():
            return str(candidate).replace('\\', '/')
    return None


def detect_retrobat(host: str) -> str | None:
    candidates = [os.environ.get('RETROBAT', '')]
    if host == 'windows':
        candidates += ['C:/retrobat', 'C:/RetroBat']
    for value in candidates:
        if value and Path(value).expanduser().is_dir():
            return str(Path(value).expanduser()).replace('\\', '/')
    return None


def check_ide(root: Path, host: str) -> list[Finding]:
    findings = []
    ide_dir = root / 'IDE'
    settings_path = ide_dir / 'config' / 'settings.json'
    session_path = ide_dir / 'config' / 'session.json'
    suffix = exe_suffix(host)

    if not settings_path.is_file():
        return [Finding('info', 'IDE', f'Did not find {settings_path}; skipping IDE checks.')]
    settings = load_json(settings_path)
    if not isinstance(settings, dict):
        return [Finding('warn', 'IDE settings', f'Could not read valid JSON from {settings_path}.', REPO_URL)]

    def ide_path(value):
        if not value:
            return None
        expanded = Path(os.path.expanduser(str(value)))
        return expanded if expanded.is_absolute() else ide_dir / expanded

    engine = ide_path(settings.get('engine_root'))
    expected_compiler = root / ('macoc' + suffix)
    expected_runtime = root / ('macorun' + suffix)
    compiler = ide_path(settings.get('compiler'))
    runtime = ide_path(settings.get('runtime'))
    if engine is None or engine.resolve(strict=False) != root.resolve():
        findings.append(Finding('warn', 'IDE engine_root',
                                f'{settings.get("engine_root", "")!r} does not match {root}; use --fix.',
                                REPO_BUILDING_URL))
    else:
        findings.append(Finding('ok', 'IDE engine_root', str(engine)))
    for label, value, expected in (('IDE compiler', compiler, expected_compiler),
                                   ('IDE runtime', runtime, expected_runtime)):
        if value is None or not value.is_file():
            findings.append(Finding('warn', label,
                                    f'{value!r} does not exist; expected {expected}. Use --fix.',
                                    REPO_BUILDING_URL))
        elif value.resolve(strict=False) != expected.resolve(strict=False):
            findings.append(Finding('warn', label,
                                    f'{value} does not match the current installation {expected}; use --fix.',
                                    REPO_BUILDING_URL))
        else:
            findings.append(Finding('ok', label, str(value)))

    for key, expect_dir in (('retroarch', False), ('retrobat', True)):
        raw = str(settings.get(key, '') or '').strip()
        if not raw:
            findings.append(Finding('info', key, 'Not configured in IDE settings.'))
            continue
        if not path_like_value(raw) and not expect_dir:
            found = shutil.which(raw)
            if found:
                findings.append(Finding('ok', 'IDE ' + key, found))
            else:
                findings.append(Finding('info', 'IDE ' + key,
                                        f'{raw!r}: will be searched on PATH when launching the emulator.'))
            continue
        path = ide_path(raw)
        valid = path.is_dir() if expect_dir else path.is_file()
        if valid:
            findings.append(Finding('ok', 'IDE ' + key, str(path)))
        else:
            findings.append(Finding('warn', 'IDE ' + key,
                                    f'{raw!r} does not exist; use --fix or configure the IDE.',
                                    resource_url(key)))

    if session_path.is_file():
        session = load_json(session_path)
        if isinstance(session, dict):
            session_root = session.get('root')
            if session_root:
                old_path = Path(str(session_root))
                if old_path.resolve(strict=False) != root.resolve():
                    findings.append(Finding('warn', 'IDE session',
                                            f'Session points to another root ({session_root}); use --fix.'))
                else:
                    findings.append(Finding('ok', 'IDE session', f'Session root: {session_root}'))
    for cache_name, script_name in (('retroarch_cores.json', 'retroarch_cores.py'),
                                    ('retrobat_systems.json', 'retrobat_systems.py')):
        cache_path = ide_dir / 'config' / cache_name
        if not cache_path.is_file():
            continue
        data = load_json(cache_path)
        if not isinstance(data, dict):
            continue
        stale = []
        for key in ('retroarch', 'cores_dir', 'info_dir', 'retrobat', 'launcher',
                    'systems_file', 'settings_file'):
            if key in data and isinstance(data[key], str) and path_like_value(data[key]):
                if not Path(data[key]).exists():
                    stale.append(key)
        if stale:
            findings.append(Finding('warn', 'IDE cache ' + cache_name,
                                    f'Stale paths ({", ".join(stale)}). Regenerate with: python IDE/{script_name}'))
    return findings


def run_diagnostics(root: Path, config_path: Path, host: str) -> list[Finding]:
    findings: list[Finding] = []
    for name in (
        'maco.config',
        'tools/build_port.py',
        'tools/gb_mbc_code.py',
        'tools/nes_mmc3_code.py',
        'tools/check_console_rom.py',
        'src/compiler/main_compiler.c',
    ):
        path = root / name
        if not path.exists():
            findings.append(Finding('error', 'structure', f'Missing {path}.', REPO_URL))
        else:
            findings.append(Finding('ok', 'structure', name))

    suffix = exe_suffix(host)
    for name in ('macoc', 'macorun'):
        path = root / (name + suffix)
        if not path.is_file():
            findings.append(Finding('error', name,
                                    f'{path} does not exist. Rebuild with the Makefiles for {host}.',
                                    resource_url(name)))
        elif not executable_format_ok(path, host):
            findings.append(Finding('error', name,
                                    f'{path} does not have a valid executable format for {host}; rebuild it.',
                                    resource_url(name)))
        else:
            findings.append(Finding('ok', name, str(path)))

    if not (root / '.toolchain').is_dir():
        findings.append(Finding('warn', '.toolchain',
                                '.toolchain/ does not exist (it is git-ignored); run the SDK installers.'))

    try:
        config = ConfigFile(config_path, host)
    except Exception as error:  # pragma: no cover - defensive check for unusual files
        findings.append(Finding('error', 'maco.config', f'Could not open {config_path}: {error}'))
    else:
        findings.extend(check_macondo_config(config, root, host))

    if host != 'windows':
        win_gcc = root / '.toolchain/devkitPro/devkitARM/bin/arm-none-eabi-gcc.exe'
        native_gcc = root / '.toolchain/devkitPro/devkitARM/bin/arm-none-eabi-gcc'
        if win_gcc.is_file() and not native_gcc.is_file():
            findings.append(Finding('warn', 'toolchain host',
                                    f'Windows binaries were detected in .toolchain; install native toolchains for {host}.'))

    findings.extend(check_ide(root, host))
    return findings


def map_old_path(value: str, old_root: Path, new_root: Path) -> str | None:
    if not isinstance(value, str) or not value:
        return None
    normalized = value.replace('\\', '/')
    old_norm = str(old_root).replace('\\', '/').rstrip('/')
    if not old_norm:
        return None
    case_insensitive = bool(re.match(r'^[A-Za-z]:/', old_norm)) or host_name() == 'windows'
    left = normalized.casefold() if case_insensitive else normalized
    right = old_norm.casefold() if case_insensitive else old_norm
    if left == right:
        return str(new_root)
    if not left.startswith(right + '/'):
        return None
    relative = normalized[len(old_norm) + 1:]
    if '..' in Path(relative).parts:
        return None
    return str(new_root / Path(relative))


def remap_session(data, old_roots: list[Path], new_root: Path):
    changes = []

    def walk(value):
        if isinstance(value, dict):
            return {key: walk(item) for key, item in value.items()}
        if isinstance(value, list):
            return [walk(item) for item in value]
        if isinstance(value, str):
            for old_root in old_roots:
                mapped = map_old_path(value, old_root, new_root)
                if mapped is not None and mapped != value:
                    changes.append((value, mapped))
                    return mapped
        return value

    return walk(data), changes


def apply_config_fixes(config_path: Path, host: str, root: Path, old_root: Path | None,
                       changes: list[str]) -> None:
    if not config_path.is_file():
        return
    try:
        config = ConfigFile(config_path, host)
    except Exception:
        return
    if config.parse_error:
        return

    def relocate(_section, key, value):
        if not value or not path_like_value(value):
            return None
        path = Path(os.path.expanduser(value))
        for base in [b for b in (old_root, root) if b is not None]:
            if not path.is_absolute():
                continue
            rel = relative_under(path, base)
            if rel is None:
                continue
            if base == old_root and not (root / rel).exists():
                continue
            if base == root and not path.exists():
                continue
            new_value = rel.as_posix() if str(rel) != '.' else '.'
            return new_value
        return None

    rewrites = config.rewrite_values(relocate)
    for section, key, old, new in rewrites:
        changes.append(f'maco.config [{section}] {key}: {old} -> {new}')

    # Auto-fill only existing keys (or python) that are empty or broken.
    keys = {key for key in PATH_KEYS if config.is_configured(key)}
    if 'python' not in keys:
        keys.add('python')
    for key in sorted(keys):
        value, found, _detail = resolve_config_entry(config, key, root, host)
        missing = found is None or (PATH_KEYS[key] == 'dir' and not found.is_dir()) or \
                  (PATH_KEYS[key] in ('file', 'any') and not found.exists())
        if not missing and value:
            continue
        candidate = candidate_for_key(key, root, host)
        if candidate is None:
            continue
        if config.parser.has_option(host, key):
            old = config.parser.get(host, key, fallback='')
        elif config.parser.has_option('common', key):
            old = config.parser.get('common', key, fallback='')
        else:
            old = ''
        if config.set_value(host, key, candidate):
            changes.append(f'maco.config [{host}] {key}: {old!r} -> {candidate!r}')

    if rewrites or any(change.startswith('maco.config') for change in changes):
        config.save()


def update_cache_paths(root: Path, changes: list[str]) -> None:
    settings = load_json(root / 'IDE/config/settings.json')
    if not isinstance(settings, dict):
        return
    retroarch = str(settings.get('retroarch', '') or '').strip()
    retrobat = str(settings.get('retrobat', '') or '').strip()
    if retroarch:
        ra_path = Path(os.path.expanduser(retroarch))
        if not ra_path.is_absolute():
            found = shutil.which(retroarch)
            ra_path = Path(found) if found else ra_path
        if ra_path.is_file():
            cache_path = root / 'IDE/config/retroarch_cores.json'
            cache = load_json(cache_path)
            if isinstance(cache, dict):
                updated = False
                values = {'retroarch': str(ra_path),
                          'cores_dir': str(ra_path.parent / 'cores'),
                          'info_dir': str(ra_path.parent / 'info')}
                for key, value in values.items():
                    if cache.get(key) != value and Path(value).exists():
                        old = cache.get(key)
                        cache[key] = value
                        changes.append(f'IDE/config/retroarch_cores.json {key}: {old!r} -> {value!r}')
                        updated = True
                if updated:
                    save_json(cache_path, cache)
    if retrobat:
        rb_path = Path(os.path.expanduser(retrobat))
        if rb_path.is_dir():
            cache_path = root / 'IDE/config/retrobat_systems.json'
            cache = load_json(cache_path)
            if isinstance(cache, dict):
                launcher = rb_path / 'emulationstation' / 'emulatorLauncher.exe'
                systems = rb_path / 'emulationstation' / '.emulationstation' / 'es_systems.cfg'
                settings_file = rb_path / 'emulationstation' / '.emulationstation' / 'es_settings.cfg'
                values = {'retrobat': str(rb_path), 'launcher': str(launcher),
                          'systems_file': str(systems), 'settings_file': str(settings_file)}
                updated = False
                for key, value in values.items():
                    if cache.get(key) != value and (Path(value).exists() or key == 'retrobat'):
                        old = cache.get(key)
                        cache[key] = value
                        changes.append(f'IDE/config/retrobat_systems.json {key}: {old!r} -> {value!r}')
                        updated = True
                if updated:
                    save_json(cache_path, cache)


def apply_fixes(root: Path, config_path: Path, host: str) -> list[str]:
    changes: list[str] = []
    ide_dir = root / 'IDE'
    settings_path = ide_dir / 'config' / 'settings.json'
    session_path = ide_dir / 'config' / 'session.json'
    suffix = exe_suffix(host)

    old_settings = load_json(settings_path)
    old_root = None
    if isinstance(old_settings, dict):
        old_value = old_settings.get('engine_root')
        if old_value:
            old_path = Path(os.path.expanduser(str(old_value)))
            if not old_path.is_absolute():
                old_path = ide_dir / old_path
            if old_path.resolve(strict=False) != root.resolve():
                old_root = old_path
    if old_root is None and session_path.is_file():
        session_for_root = load_json(session_path)
        if isinstance(session_for_root, dict) and session_for_root.get('root'):
            session_root = Path(str(session_for_root['root']))
            if session_root.resolve(strict=False) != root.resolve():
                old_root = session_root

    apply_config_fixes(config_path, host, root, old_root, changes)

    if isinstance(old_settings, dict):
        settings = dict(old_settings)
        desired = {
            'engine_root': str(root),
            'compiler': str(root / ('macoc' + suffix)),
            'runtime': str(root / ('macorun' + suffix)),
        }
        for key, value in desired.items():
            if settings.get(key) != value:
                changes.append(f'IDE/config/settings.json {key}: {settings.get(key)!r} -> {value!r}')
                settings[key] = value
        ra_raw = str(settings.get('retroarch', '') or '').strip()
        ra_path = Path(os.path.expanduser(ra_raw)) if ra_raw else None
        if ra_path is not None and not ra_path.is_absolute():
            found = shutil.which(ra_raw)
            ra_path = Path(found) if found else ra_path
        if ra_path is None or not ra_path.is_file():
            detected = detect_retroarch(root, host)
            if detected and detected != ra_raw:
                changes.append(f'IDE/config/settings.json retroarch: {ra_raw!r} -> {detected!r}')
                settings['retroarch'] = detected
        rb_raw = str(settings.get('retrobat', '') or '').strip()
        if not rb_raw or not Path(os.path.expanduser(rb_raw)).is_dir():
            detected = detect_retrobat(host)
            if detected and detected != rb_raw:
                changes.append(f'IDE/config/settings.json retrobat: {rb_raw!r} -> {detected!r}')
                settings['retrobat'] = detected
        if settings != old_settings:
            save_json(settings_path, settings)

    if session_path.is_file():
        session = load_json(session_path)
        if isinstance(session, dict):
            old_roots = []
            for candidate in (session.get('root'),
                              old_settings.get('engine_root') if isinstance(old_settings, dict) else None,
                              str(old_root) if old_root is not None else None):
                if candidate:
                    candidate_path = Path(str(candidate))
                    if candidate_path.resolve(strict=False) != root.resolve():
                        old_roots.append(candidate_path)
            remapped, session_changes = remap_session(session, old_roots, root)
            if remapped.get('root') != str(root):
                session_changes.append((str(remapped.get('root')), str(root)))
                remapped['root'] = str(root)
            if session_changes:
                save_json(session_path, remapped)
                changes.append(f'IDE/config/session.json: {len(session_changes)} path(s) updated')

    update_cache_paths(root, changes)
    return changes


def print_findings(findings: list[Finding]) -> tuple[int, int, int]:
    labels = {'ok': '[ OK ]', 'info': '[INFO]', 'warn': '[WARN]', 'error': '[FAIL]'}
    counts = {'ok': 0, 'info': 0, 'warn': 0, 'error': 0}
    for finding in findings:
        counts[finding.level] += 1
        print(f'{labels[finding.level]} {finding.name}: {finding.message}')
    return counts['ok'], counts['info'], counts['warn'], counts['error']


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parent.parent,
                        help='Macondo installation root (defaults to the script location).')
    parser.add_argument('--config', type=Path, default=None,
                        help='Path to maco.config (defaults to <root>/maco.config).')
    parser.add_argument('--host', choices=HOSTS, default=None,
                        help='Force the host section to check (defaults to the current OS).')
    parser.add_argument('--fix', action='store_true',
                        help='Apply safe path and configuration fixes.')
    parser.add_argument('--strict', action='store_true',
                        help='Return exit code 1 when warnings are also present.')
    args = parser.parse_args(argv)

    root = args.root.resolve()
    config_path = (args.config.resolve() if args.config else root / 'maco.config')
    host = args.host or host_name()

    print('Macondo Doctor')
    print(f'Root:   {root}')
    print(f'Host:   {host}')
    print(f'Config: {config_path}')
    print()

    if args.fix:
        changes = apply_fixes(root, config_path, host)
        if changes:
            print('Applied changes:')
            for change in changes:
                print('  - ' + change)
        else:
            print('No changes applied.')
        print()

    findings = run_diagnostics(root, config_path, host)
    ok, info, warn, errors = print_findings(findings)
    print()
    print(f'Summary: {ok} ok, {info} info, {warn} warnings, {errors} errors')
    missing = missing_resource_urls(findings)
    if missing:
        print()
        print('Missing resources and URLs to obtain them:')
        for name, url in missing:
            print(f'  - {name}: {url}')
    if errors or (args.strict and warn):
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
