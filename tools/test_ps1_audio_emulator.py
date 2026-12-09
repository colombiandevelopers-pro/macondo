#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Optional PS1 audio smoke test using PCSX-ReARMed's built-in HLE BIOS.

Usage: python tools/test_ps1_audio_emulator.py --core /path/pcsx_rearmed_libretro.dll
Requires the configured PS1 SDK and a host C compiler. It creates a temporary
CUE/BIN and runs the existing software-libretro probe for 300 and 600 frames.
No commercial BIOS is read. Nonzero samples and the changed format indicator
are smoke checks, not a listening test or physical-hardware certification.
"""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(args):
    result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise RuntimeError(f'Command failed ({result.returncode}): {args}\n{result.stdout}\n{result.stderr}')
    return result


def crop_ppm(path, left, top, width, height):
    data = path.read_bytes()
    magic, dims, maxval, pixels = data.split(b'\n', 3)
    if magic != b'P6' or maxval != b'255':
        raise ValueError(f'Unexpected PPM: {path}')
    w, h = map(int, dims.split())
    if left + width > w or top + height > h or len(pixels) != w*h*3:
        raise ValueError(f'Invalid PPM dimensions: {path}')
    return b''.join(pixels[(y*w+left)*3:(y*w+left+width)*3] for y in range(top, top+height))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--core', type=Path, required=True)
    parser.add_argument('--cc', type=Path, default=ROOT/'.toolchain/mingw/mingw64/bin/gcc.exe' if os.name == 'nt' else Path('/usr/bin/cc'))
    args = parser.parse_args()
    compiler = ROOT/('macoc.exe' if os.name == 'nt' else 'macoc')
    with tempfile.TemporaryDirectory(dir=ROOT/'build', prefix='audio-ps1-hle-') as name:
        out = Path(name)
        runner = out/('runner.exe' if os.name == 'nt' else 'runner')
        command = [args.cc, '-O2', '-std=c99', ROOT/'tools/console_headless.c', '-o', runner]
        if os.name != 'nt': command.append('-ldl')
        run(command)
        cue = out/'game.cue'
        run([compiler, '--port', 'ps1', ROOT/'examples/test/audio_formats/main.maco', cue])
        counts, captures = [], []
        for frames in (300, 600):
            capture = out/f'{frames}.ppm'
            result = run([runner, args.core.resolve(), cue, capture, str(frames)])
            text = result.stdout + result.stderr
            match = re.search(r'audio_nonzero=(\d+)', text)
            if not match or 'Using HLE BIOS' not in text:
                raise RuntimeError(f'PCSX-ReARMed HLE/audio metrics missing:\n{text}')
            counts.append(int(match.group(1)))
            captures.append(crop_ppm(capture, 0, 76, 25, 16))
        if counts[0] <= 0 or counts[1] <= counts[0] + 1000:
            raise RuntimeError(f'Insufficient audio samples across both runs: {counts}')
        if captures[0] == captures[1]:
            raise RuntimeError('The on-screen OGG/MP3 format indicator did not change')
        print(f'PCSX-ReARMed HLE: nonzero samples {counts}; format indicator changed')


if __name__ == '__main__':
    main()
