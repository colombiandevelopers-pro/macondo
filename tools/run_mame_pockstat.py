#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Boot a PocketStation .gme in MAME (driver ``pockstat``) and keep the results.

The BIOS shell is started by the autoboot script: ``--press`` holds buttons
(field names: "Action Button", Right, Left, Down, Up) for a frame range, and
``--snap`` stores extra PNG snapshots. ``--peek`` reads 32-bit RAM words at the
end of the run (for the profiling counters), ``--wav`` records the audio mix.

  run_mame_pockstat.py game.gme out_dir --frames 600 --press "Action Button:100-110"
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402

# maco.config key mame (MACO_MAME overrides).
MAME = emulator_paths.config_path('mame', 'MACO_MAME', 'mame')


def run(rom, out_dir, frames=600, press='', snaps='', peek='', wav=None, rompath=None, timeout=300):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.glob('*.png'):
        old.unlink()
    env = dict(os.environ)
    env.update(MACO_SNAP_FRAMES=str(frames), MACO_PRESS=press, MACO_SNAPS=snaps, MACO_PEEK=peek,
               MACO_LOG=str(out_dir / 'peek.txt'), MACO_OUT=str(out_dir.resolve()).replace('\\', '/'))
    cmd = [str(MAME), 'pockstat', '-cart', str(Path(rom).resolve()),
           '-rompath', str(rompath or emulator_paths.system_dir()),
           '-snapshot_directory', str(out_dir.resolve()),
           '-cfg_directory', str(out_dir.resolve()), '-nvram_directory', str(out_dir.resolve()),
           '-autoboot_script', str(ROOT / 'tools/mame_pockstat.lua'),
           '-video', 'none', '-sound', 'none', '-nothrottle', '-skip_gameinfo',
           '-seconds_to_run', str(max(10, frames // 4))]
    if wav:
        cmd += ['-wavwrite', str(Path(wav).resolve())]
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors='replace',
                            timeout=timeout)
    shots = sorted(out_dir.rglob('*.png'))
    peeks = {}
    peek_file = out_dir / 'peek.txt'
    if peek_file.is_file():
        for line in peek_file.read_text().splitlines():
            _, addr, value = line.split()
            peeks[int(addr, 16)] = int(value)
    return result, shots, peeks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom')
    parser.add_argument('out_dir')
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--press', default='')
    parser.add_argument('--snap', default='')
    parser.add_argument('--peek', default='')
    parser.add_argument('--wav', default=None)
    args = parser.parse_args()
    result, shots, peeks = run(args.rom, args.out_dir, args.frames, args.press, args.snap,
                               args.peek, args.wav)
    print(f'mame exit {result.returncode}')
    print((result.stdout + result.stderr)[-1500:])
    for shot in shots:
        print('snapshot', shot)
    for addr, value in peeks.items():
        print(f'peek {addr:08x} = {value}')
    return 0 if shots else 1


if __name__ == '__main__':
    sys.exit(main())
