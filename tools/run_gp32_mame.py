#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Run a Macondo GP32 build in standalone MAME with the open boot ROM.

The builder writes ``<game>.bootrom.bin`` next to the ``.fxe``: exception
vectors, clocks, an LZSS unpacker and the game GXB, in place of the
firmware. This runner builds a temporary ``gp32.zip`` holding that image as
``gp32157e.bin`` plus the CPLD dump from the user's own ``gp32.zip``, starts
``mame gp32 -bios 157e`` headless, presses buttons by ioport field name,
saves PNG snapshots and records audio. MAME reports the boot ROM checksum as
wrong (expected: it is not the Game Park firmware).

Usage: run_gp32_mame.py GAME.bootrom.bin OUTDIR --snap 120 --hold START:60-70
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_astrocade_mame import analyze_wav, find_mame  # noqa: E402
import emulator_paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# The user's own gp32.zip (CPLD dump): gp32_bios_zip in maco.config.
USER_ZIP = emulator_paths.config_path('gp32_bios_zip', 'MACO_GP32_BIOS_ZIP')


def make_lua(snaps, holds) -> str:
    lines = ['local snaps = {' + ','.join(str(s) for s in snaps) + '}', 'local holds = {']
    for name, s, e in holds:
        lines.append(f'  {{name={json.dumps(name)}, s={s}, e={e}, fields={{}}}},')
    lines += [
        '}',
        'local frame, last = 0, 0',
        'for _, s in ipairs(snaps) do if s > last then last = s end end',
        'for tag, port in pairs(manager.machine.ioport.ports) do',
        '  for name, field in pairs(port.fields) do',
        '    for _, h in ipairs(holds) do',
        '      if name == h.name or name == "P1 " .. h.name then h.fields[#h.fields + 1] = field end',
        '    end',
        '  end',
        'end',
        'emu.register_frame_done(function()',
        '  frame = frame + 1',
        '  for _, h in ipairs(holds) do',
        '    local v = (frame >= h.s and frame <= h.e) and 1 or 0',
        '    if h.state ~= v then',
        '      for _, f in ipairs(h.fields) do f:set_value(v) end',
        '      h.state = v',
        '    end',
        '  end',
        '  for _, s in ipairs(snaps) do if frame == s then manager.machine.video:snapshot() end end',
        '  if frame == last + 2 then manager.machine:exit() end',
        'end)', '']
    return '\n'.join(lines)


def run(rom: Path, out_dir: Path, snaps, holds=(), smc: Path | None = None) -> dict:
    rom, out_dir = Path(rom).resolve(), Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = find_mame()
    user_zip = USER_ZIP if USER_ZIP and USER_ZIP.is_file() else None
    if not mame or not user_zip:
        raise FileNotFoundError('MAME or the user gp32.zip (for the CPLD dump) not found; '
                                'set mame / gp32_bios_zip in maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-gp32-', dir=ROOT / 'build') as tmp:
        temp = Path(tmp)
        romdir = temp / 'roms'
        romdir.mkdir()
        with zipfile.ZipFile(user_zip) as src, zipfile.ZipFile(romdir / 'gp32.zip', 'w') as dst:
            for name in src.namelist():
                if name.endswith('.jed'):
                    dst.writestr(name, src.read(name))
            dst.writestr('gp32157e.bin', rom.read_bytes())
        for d in ('snap', 'cfg', 'nvram'):
            (temp / d).mkdir()
        lua = temp / 'run.lua'
        lua.write_text(make_lua(snaps, holds), encoding='ascii')
        wav = temp / 'audio.wav'
        cmd = [str(mame), 'gp32', '-bios', '157e', '-rompath', str(romdir),
               '-cfg_directory', str(temp / 'cfg'), '-nvram_directory', str(temp / 'nvram'),
               '-snapshot_directory', str(temp / 'snap'), '-snapname', '%i',
               '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
               '-wavwrite', str(wav), '-autoboot_script', str(lua)]
        if smc is None:
            cand = rom.with_suffix('.smc')
            if not cand.is_file() and rom.name.lower().endswith('.bootrom.bin'):
                cand = Path(str(rom)[:-len('.bootrom.bin')] + '.smc')
            if cand.is_file():
                smc = cand
        if smc is not None and Path(smc).is_file():
            cmd += ['-memcard', str(Path(smc).resolve())]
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
    parser.add_argument('--hold', action='append', default=[], help='FIELD:start-end (START, A, B, ...)')
    parser.add_argument('--smc', type=Path, default=None, help='optional SmartMedia .smc card image')
    args = parser.parse_args()
    holds = []
    for spec in args.hold:
        name, span = spec.rsplit(':', 1)
        s, e = span.split('-')
        holds.append((name, int(s), int(e)))
    print(json.dumps(run(args.rom, args.out_dir, args.snap or [300], holds, smc=args.smc), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
