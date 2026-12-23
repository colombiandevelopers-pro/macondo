#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Run a Macondo V.Smile cartridge in standalone MAME (driver ``vsmile``).

The BIOS comes from the user's ``vsmile.zip`` (searched in the
``vsmile_rompath`` folders of maco.config); with a
cartridge inserted the console boots the cartridge directly. The run is
headless: pad inputs are held by ioport field name ("Joypad Up",
"Joypad Left", "Green", "OK", ...), PNG snapshots are taken at the given
frames and the audio is recorded to WAV.

Usage: run_vsmile_mame.py GAME.bin OUTDIR --snap 300 --hold "OK:120-130"
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_astrocade_mame import analyze_wav, find_mame  # noqa: E402
from run_gp32_mame import make_lua  # noqa: E402
import emulator_paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# Folders searched for vsmile.zip: vsmile_rompath in maco.config (';'-separated).
ROM_DIRS = tuple(emulator_paths.config_paths('vsmile_rompath', 'MACO_VSMILE_ROMPATH'))


def run(rom: Path, out_dir: Path, snaps, holds=(), machine='vsmile') -> dict:
    rom, out_dir = Path(rom).resolve(), Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = find_mame()
    rompath = ';'.join(str(d) for d in ROM_DIRS if (d / 'vsmile.zip').is_file())
    if not mame or not rompath:
        raise FileNotFoundError('MAME or the user vsmile.zip BIOS set not found; '
                                'set mame / vsmile_rompath in maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-vsmile-', dir=ROOT / 'build') as tmp:
        temp = Path(tmp)
        for d in ('snap', 'cfg', 'nvram'):
            (temp / d).mkdir()
        lua = temp / 'run.lua'
        lua.write_text(make_lua(snaps, holds), encoding='ascii')
        wav = temp / 'audio.wav'
        cmd = [str(mame), machine, '-cart', str(rom), '-rompath', rompath,
               '-cfg_directory', str(temp / 'cfg'), '-nvram_directory', str(temp / 'nvram'),
               '-snapshot_directory', str(temp / 'snap'), '-snapname', '%i',
               '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
               '-wavwrite', str(wav), '-autoboot_script', str(lua)]
        result = subprocess.run(cmd, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=1800)
        (out_dir / 'mame.log').write_text(result.stdout, encoding='utf-8')
        summary = {'returncode': result.returncode, 'snaps': []}
        for frame, png in zip(sorted(snaps), sorted((temp / 'snap').rglob('*.png'))):
            target = out_dir / f'frame_{frame:05d}.png'
            shutil.copyfile(png, target)
            summary['snaps'].append(str(target))
        if wav.is_file():
            shutil.copyfile(wav, out_dir / 'audio.wav')
            summary['wav'] = analyze_wav(out_dir / 'audio.wav')
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('rom', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--snap', action='append', type=int, default=[])
    parser.add_argument('--hold', action='append', default=[], help='FIELD:start-end')
    args = parser.parse_args()
    holds = []
    for spec in args.hold:
        name, span = spec.rsplit(':', 1)
        s, e = span.split('-')
        holds.append((name, int(s), int(e)))
    print(json.dumps(run(args.rom, args.out_dir, args.snap or [300], holds), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
