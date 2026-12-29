#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run the format example's M8T fallback on GB, NES, GBA or Genesis.

Usage: python tools/test_audio_tone_emulator.py --port gb --core /path/gambatte_libretro.dll
The selected SDK must be configured. This checks actual software-video and
nonzero core audio, not perceived quality or physical hardware.
"""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUFFIX = {'gb': '.gb', 'nes': '.nes', 'gba': '.gba', 'genesis': '.bin'}


def run(command):
    result = subprocess.run([str(x) for x in command], cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise RuntimeError(f'Command failed ({result.returncode}): {command}\n{result.stdout}\n{result.stderr}')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', choices=SUFFIX, required=True)
    parser.add_argument('--core', type=Path, required=True)
    import emulator_paths
    parser.add_argument('--cc', type=Path, default=emulator_paths.config_path('native_cc', default='gcc' if os.name == 'nt' else '/usr/bin/cc'))
    parser.add_argument('--frames', type=int, default=600)
    args = parser.parse_args()
    if args.frames < 240: parser.error('use at least 240 frames')
    compiler = ROOT/('macoc.exe' if os.name == 'nt' else 'macoc')
    with tempfile.TemporaryDirectory(dir=ROOT/'build', prefix='audio-tone-emulator-') as name:
        folder = Path(name)
        runner = folder/('runner.exe' if os.name == 'nt' else 'runner')
        command = [args.cc, '-O2', '-std=c99', ROOT/'tools/console_headless.c', '-o', runner]
        if os.name != 'nt': command.append('-ldl')
        run(command)
        rom = folder/('game'+SUFFIX[args.port])
        run([compiler, '--port', args.port, ROOT/'examples/test/audio_formats/main.maco', rom])
        result = run([runner, args.core.resolve(), rom, folder/'screen.ppm', str(args.frames)])
        match = re.search(r'audio_nonzero=(\d+)', result.stdout)
        if not match or int(match.group(1)) <= 1000:
            raise RuntimeError(f'No significant nonzero audio: {result.stdout}\n{result.stderr}')
        print(f'{args.port}: {args.frames} frames, {match.group(1)} nonzero audio samples')


if __name__ == '__main__':
    main()
