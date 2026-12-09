#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Make a separately named experimental emulator-only ROM for boot diagnostics.
The primary .z64 keeps libdragon's bootstrap. Project64 3.x display compatibility
is still unverified; this diagnostic bootstrap is NOT suitable for hardware.
"""
import argparse
import subprocess
from pathlib import Path
from build_port import Config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    config = Config(root / 'maco.config')
    sdk = config.directory('n64_inst', '.toolchain/console-ports/n64-toolchain', 'mips64-elf/lib/libdragon.a')
    suffix = '.exe' if config.host == 'windows' else ''
    cc, objcopy = sdk / ('bin/mips64-elf-gcc' + suffix), sdk / ('bin/mips64-elf-objcopy' + suffix)
    folder = root / 'build/exports/n64-native'
    elf, binary = folder / 'emulator-ipl3.elf', folder / 'emulator-ipl3.bin'
    subprocess.run([str(cc), '-march=vr4300', '-mabi=32', '-nostdlib', '-Wl,-Ttext=0xa4000040,-e,_emu_ipl3',
                    str(root / 'src/ports/n64/emulator_ipl3.S'), '-o', str(elf)], check=True, cwd=root)
    subprocess.run([str(objcopy), '-O', 'binary', '-j', '.text', str(elf), str(binary)], check=True, cwd=root)
    code = binary.read_bytes()
    data = bytearray(args.source.read_bytes())
    if len(code) > 4032 or data[:4] != b'\x80\x37\x12\x40' or data[8:12] != b'\x80\x00\x04\x00' or data[4096:4100] == b'\x7fELF':
        raise ValueError('Expected a native flat N64 ROM')
    data[64:4096] = code.ljust(4032, b'\0')
    title = b'Macondo Emulator'
    data[32:52] = title.ljust(20, b' ')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(data)
    print(f'Created emulator-only ROM (NOT for hardware): {args.output}')


if __name__ == '__main__':
    main()
