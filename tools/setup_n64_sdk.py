#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build downloaded libdragon and its minimal ROM tool inside .toolchain.

First run bootstrap_console_sdks.py --n64-windows-toolchain on Windows.
No global packages or system configuration are changed. MSYS2/GNU Make and a
native C compiler are prerequisites; Unix hosts also need native MIPS64 GCC.
"""
import argparse
import json
import os
from pathlib import Path
import sys

from build_port import BuildError, Config, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path(__file__).resolve().parent.parent / 'maco.config')
    parser.add_argument('--jobs', type=int, default=4)
    args = parser.parse_args()
    try:
        if args.jobs < 1:
            raise ValueError('--jobs must be positive')
        config = Config(args.config)
        source = config.directory('libdragon_source', '.toolchain/console-ports/n64', 'n64.mk')
        prefix = config.path_value('n64_inst', '.toolchain/console-ports/n64-toolchain').resolve()
        suffix = '.exe' if config.host == 'windows' else ''
        cross = prefix / ('bin/mips64-elf-gcc' + suffix)
        if not cross.is_file():
            raise ValueError(f'Missing cross compiler {cross}. Download/build a toolchain for this host first.')
        env = os.environ.copy()
        env['N64_INST'] = prefix.as_posix()
        if config.host == 'windows':
            bash = config.tool('bash', 'bash', 'MSYS2 Bash')
            env['PATH'] = str(Path(bash).parent) + os.pathsep + env.get('PATH', '')
            run([bash, '-c', 'export PATH="/usr/bin:$PATH"; exec make -C "$1" -j "$2" install N64_INST="$3"',
                 'macondo-n64-setup', source.as_posix(), str(args.jobs), prefix.as_posix()], config.root, env)
            native_cc = config.tool('native_cc', '.toolchain/mingw/mingw64/bin/gcc.exe', 'native C compiler')
        else:
            make = config.tool('make', 'make', 'GNU Make')
            run([make, '-C', source, '-j', str(args.jobs), 'install', 'N64_INST=' + str(prefix)], config.root, env)
            native_cc = config.tool('native_cc', 'cc', 'native C compiler')
        # Only n64tool is needed by our uncompressed ELF ROM pipeline. Building
        # it as C avoids upstream n64sym's strndup portability issue on MinGW.
        run([native_cc, '-O2', '-std=gnu11', '-I' + str(source / 'include'), source / 'tools/n64tool.c',
             '-o', prefix / ('bin/n64tool' + suffix)], config.root, env)
        (prefix / 'macondo-setup.json').write_text(json.dumps({
            'sdk_source': str(source), 'host': config.host, 'prefix': str(prefix),
            'rom_pipeline': 'libdragon open-source IPL3 + uncompressed ELF; no symbol table',
        }, indent=2) + '\n', encoding='utf-8')
        print(f'N64 SDK ready: {prefix}')
    except (BuildError, OSError, ValueError) as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
