# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compare Jaguar map rendering with idle play versus sustained right input.

Usage: python tools/test_jaguar_scroll_performance.py game.cof [--frames 900]
The result measures libretro emulator throughput, not hardware frame time.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import emulator_paths

ROOT = Path(__file__).resolve().parent.parent
CORE = emulator_paths.core_path('virtualjaguar_libretro.dll')


def run_capture(runner, core, rom, image, frames, mode):
    env = os.environ.copy()
    env.pop('MACO_HEADLESS_SCROLL', None)
    env.pop('MACO_HEADLESS_GAMEPLAY', None)
    env['MACO_HEADLESS_SCROLL' if mode == 'scroll' else 'MACO_HEADLESS_GAMEPLAY'] = '1'
    result = subprocess.run([str(runner), str(core), str(rom), str(image), str(frames)],
                            cwd=ROOT, env=env, capture_output=True, text=True, check=True)
    match = re.search(r'frames=(\d+) elapsed_seconds=([0-9.]+) fps=([0-9.]+).*nonblack=(\d+)', result.stdout)
    if not match:
        raise ValueError('headless runner did not report timing/video metrics: ' + result.stdout)
    return {'frames': int(match.group(1)), 'elapsed_seconds': float(match.group(2)),
            'fps': float(match.group(3)), 'nonblack': int(match.group(4)),
            'stdout': result.stdout}


def ppm_pixels(path):
    data = path.read_bytes()
    header, dimensions, _max, pixels = data.split(b'\n', 3)
    if header != b'P6':
        raise ValueError(f'not a binary PPM: {path}')
    width, height = (int(value) for value in dimensions.split())
    if len(pixels) != width * height * 3:
        raise ValueError(f'truncated PPM frame: {path}')
    return width, height, pixels


def world_band_differences(first, second):
    width_a, height_a, a = ppm_pixels(first)
    width_b, height_b, b = ppm_pixels(second)
    if (width_a, height_a) != (width_b, height_b):
        raise ValueError('captured Jaguar frame dimensions differ')
    y0, y1 = 140, min(180, height_a)
    changed = 0
    for y in range(y0, y1):
        row_start = y * width_a * 3
        for x in range(width_a):
            offset = row_start + x * 3
            changed += a[offset:offset + 3] != b[offset:offset + 3]
    return changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('--frames', type=int, default=900)
    parser.add_argument('--core', type=Path, default=CORE)
    suffix = '.exe' if os.name == 'nt' else ''
    default_cc = (ROOT / '.toolchain/mingw/mingw64/bin/gcc.exe'
                  if os.name == 'nt' else Path(shutil.which('gcc') or 'gcc'))
    parser.add_argument('--runner', type=Path, default=ROOT / f'build/console_headless{suffix}')
    parser.add_argument('--compiler', type=Path, default=default_cc)
    args = parser.parse_args()
    if args.frames < 760:
        raise SystemExit('--frames must be at least 760 to cover startup and scroll input')
    if not args.rom.is_file() or not args.core.is_file():
        raise SystemExit('Jaguar ROM/core not found')
    if not args.runner.is_file():
        args.runner.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([str(args.compiler), '-O2', '-Wall', '-Wextra', '-std=c99',
                        str(ROOT / 'tools/console_headless.c'), '-o', str(args.runner)],
                       cwd=ROOT, check=True)

    with tempfile.TemporaryDirectory(prefix='maco-jaguar-scroll-', dir=ROOT / 'build') as name:
        folder = Path(name)
        idle_frame = folder / 'idle.ppm'
        scroll_frame = folder / 'scroll.ppm'
        idle = run_capture(args.runner, args.core, args.rom, idle_frame, args.frames, 'gameplay')
        scroll = run_capture(args.runner, args.core, args.rom, scroll_frame, args.frames, 'scroll')
        changed = world_band_differences(idle_frame, scroll_frame)
        if idle['nonblack'] == 0 or scroll['nonblack'] == 0 or changed == 0:
            raise SystemExit('scroll probe did not render a changing world band')
        print(f"idle: {idle['fps']:.2f} emulator fps; scroll: {scroll['fps']:.2f} emulator fps; "
              f"changed world-band pixels: {changed}")
        print('Timing is emulator throughput, not a physical Jaguar frame-rate guarantee.')


if __name__ == '__main__':
    main()
