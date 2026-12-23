#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Boot a Macondo VMU .vms game in MAME (driver ``svmu``) and keep the results.

The development BIOS (``-bios dev1004``) starts the first game in flash, so no
menu navigation is needed. ``--press`` holds P3 buttons (Up, Down, Left, Right,
"Button A", "Button B") for a frame range, ``--snap`` stores extra PNG
snapshots, ``--peek`` logs RAM bytes (application bank) at ``--peek-at`` frames,
``--wav`` records the audio. Config and nvram stay in the output directory.

  run_mame_vmu.py game.vms out_dir --frames 600 --press "Button A:240-246"
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402

# maco.config keys mame / vmu_rompath (MACO_MAME / MACO_MAME_ROMPATH override);
# the rompath falls back to the RetroArch system folder.
MAME = emulator_paths.config_path('mame', 'MACO_MAME', 'mame')
ROMPATH = emulator_paths.config_path('vmu_rompath', 'MACO_MAME_ROMPATH',
                                     emulator_paths.system_dir())


def available():
    return MAME.is_file() and (ROMPATH / 'svmu.zip').is_file()


def run(rom, out_dir, frames=600, press='', snaps='', peek='', peek_at='', wav=None, timeout=600,
        bios='dev1004'):
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    for old in out_dir.rglob('*.png'):
        old.unlink()
    for name in ('peek.txt',):
        if (out_dir / name).exists():
            (out_dir / name).unlink()
    env = dict(os.environ)
    env.update(MACO_SNAP_FRAMES=str(frames), MACO_PRESS=press, MACO_SNAPS=snaps, MACO_PEEK=peek,
               MACO_PEEK_AT=peek_at, MACO_LOG=str(out_dir / 'peek.txt'),
               MACO_OUT=str(out_dir).replace('\\', '/'))
    cmd = [str(MAME), 'svmu', '-bios', bios, '-quik', str(Path(rom).resolve()),
           '-rompath', str(ROMPATH), '-snapshot_directory', str(out_dir),
           '-cfg_directory', str(out_dir / 'cfg'), '-nvram_directory', str(out_dir / 'nvram'),
           '-autoboot_script', str(ROOT / 'tools/mame_vmu.lua'), '-autoboot_delay', '0',
           '-video', 'none', '-nothrottle', '-skip_gameinfo',
           '-seconds_to_run', str(max(10, frames // 30 + 10))]
    if wav:
        cmd += ['-sound', 'auto', '-wavwrite', str(Path(wav).resolve())]
    else:
        cmd += ['-sound', 'none']
    (out_dir / 'command.txt').write_text(subprocess.list2cmdline(cmd))
    result = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, errors='replace',
                            timeout=timeout, env=env)
    pngs = sorted((out_dir / 'svmu').glob('*.png'))
    peeks, snap_frames = {}, []
    peek_file = out_dir / 'peek.txt'
    if peek_file.is_file():
        for line in peek_file.read_text().splitlines():
            parts = line.split()
            if parts[0] == 'peek':
                peeks[(int(parts[1]), int(parts[2], 16))] = int(parts[3])
            elif parts[0] == 'snap':
                snap_frames.append(int(parts[1]))
            elif parts[0] == 'error':
                raise RuntimeError('MAME Lua: ' + line)
    shots = {}
    for frame, png in zip(snap_frames, pngs):
        target = out_dir / f'f{frame:05d}.png'
        if target.exists():
            target.unlink()
        png.rename(target)
        shots[frame] = target
    return result, shots, peeks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom')
    parser.add_argument('out_dir')
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--press', default='')
    parser.add_argument('--snap', default='')
    parser.add_argument('--peek', default='')
    parser.add_argument('--peek-at', default='')
    parser.add_argument('--wav', default=None)
    args = parser.parse_args()
    result, shots, peeks = run(args.rom, args.out_dir, args.frames, args.press, args.snap,
                               args.peek, args.peek_at, args.wav)
    print(f'mame exit {result.returncode}')
    print((result.stdout + result.stderr)[-1500:])
    for frame, shot in sorted(shots.items()):
        print('snapshot', frame, shot)
    for (frame, addr), value in sorted(peeks.items()):
        print(f'peek {frame} {addr:03x} = {value}')
    return 0 if shots else 1


if __name__ == '__main__':
    sys.exit(main())
