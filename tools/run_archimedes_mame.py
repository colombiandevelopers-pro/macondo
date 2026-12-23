#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Run a Macondo Acorn Archimedes disc in standalone MAME (aa310, RISC OS 3).

The disc is a 720 KiB PC/FAT image (RISC OS DOSFS reads it). The runner types
the start command with MAME's natural keyboard after the desktop is up (F12
command line, ``*LOAD ADFS::0.$.GAME 8000`` and ``*GO 8000``), holds game keys
by ioport field name, saves PNG snapshots at chosen frames and records audio
with ``-wavwrite``. The user's ``aa310.zip`` / ``archimedes_keyboard.zip`` are
read from the MAME ROM path and never copied into the repository.

Usage:
  run_archimedes_mame.py DISC OUTDIR --snap 1500 --snap 1700
                         [--hold "Right:1550-1700"] [--type "1400:{ENTER}"]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_astrocade_mame import analyze_wav, find_mame  # noqa: E402
import emulator_paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BOOT_FRAME = 1250          # desktop is idle by then on RISC OS 3.11 (50 Hz)
BOOT_TEXT = '{F12}*LOAD ADFS::0.$.GAME 8000{ENTER}*GO 8000{ENTER}'


def find_rompath() -> str | None:
    """MAME rompath list from ``archimedes_rompath`` in maco.config
    (MACO_MAME_ROMPATH overrides): the re-split RISC OS chips written by
    tools/fix_arc_romset.py first, then the user's BIOS folder for the
    keyboard MCU and other devices."""
    paths = [str(p) for p in emulator_paths.config_paths('archimedes_rompath', 'MACO_MAME_ROMPATH')
             if (p / 'aa310.zip').is_file()]
    return ';'.join(paths) if paths else None


def make_lua(outfile_dir: Path, snaps, types, holds) -> str:
    lines = [f'local dumpf = {json.dumps((outfile_dir / "fields.txt").as_posix())}',
             'local snaps = {' + ','.join(str(s) for s in snaps) + '}',
             'local types = {']
    for frame, text in types:
        lines.append(f'  {{{frame}, {json.dumps(text)}}},')
    lines.append('}')
    lines.append('local holds = {')
    for name, start, end in holds:
        lines.append(f'  {{name={json.dumps(name.lower())}, s={start}, e={end}, fields={{}}}},')
    lines += [
        '}',
        'local frame = 0',
        'local last = 0',
        'for _, s in ipairs(snaps) do if s > last then last = s end end',
        'local function scan()',
        '  local f = io.open(dumpf, "w")',
        '  for tag, port in pairs(manager.machine.ioport.ports) do',
        '    for name, field in pairs(port.fields) do',
        '      if f then f:write(tag .. "\\t" .. name .. "\\n") end',
        '      for _, h in ipairs(holds) do',
        '        if string.lower(name) == h.name then h.fields[#h.fields + 1] = field end',
        '      end',
        '    end',
        '  end',
        '  if f then f:close() end',
        'end',
        'emu.register_frame_done(function()',
        '  frame = frame + 1',
        '  if frame == 2 then scan() end',
        '  for _, t in ipairs(types) do',
        '    if frame == t[1] then manager.machine.natkeyboard:post_coded(t[2]) end',
        '  end',
        '  for _, h in ipairs(holds) do',
        '    local v = (frame >= h.s and frame <= h.e) and 1 or 0',
        '    if h.state ~= v then',
        '      if v == 1 or h.state == 1 then',
        '        for _, fld in ipairs(h.fields) do fld:set_value(v) end',
        '      end',
        '      h.state = v',
        '    end',
        '  end',
        '  for _, s in ipairs(snaps) do',
        '    if frame == s then manager.machine.video:snapshot() end',
        '  end',
        '  if frame == last + 2 then manager.machine:exit() end',
        'end)',
        '']
    return '\n'.join(lines)


def run(disc: Path, out_dir: Path, snaps, types=(), holds=(), system='aa440', bios='311',
        boot_frame=BOOT_FRAME, ram=None) -> dict:
    disc, out_dir = Path(disc).resolve(), Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame, rompath = find_mame(), find_rompath()
    if not mame or not rompath:
        raise FileNotFoundError('MAME or aa310.zip not found (set mame / archimedes_rompath '
                                'in maco.config, or MACO_MAME / MACO_MAME_ROMPATH)')
    types = [(boot_frame, BOOT_TEXT)] + list(types)
    with tempfile.TemporaryDirectory(prefix='maco-arc-', dir=ROOT / 'build') as tmp:
        temp = Path(tmp)
        snap_dir, cfg_dir, nv_dir = temp / 'snap', temp / 'cfg', temp / 'nvram'
        for d in (snap_dir, cfg_dir, nv_dir):
            d.mkdir()
        lua = temp / 'run.lua'
        lua.write_text(make_lua(out_dir, snaps, types, holds), encoding='ascii')
        wav = temp / 'audio.wav'
        cmd = [str(mame), system, '-bios', bios, '-rompath', str(rompath), '-flop1', str(disc),
               '-cfg_directory', str(cfg_dir), '-nvram_directory', str(nv_dir),
               '-snapshot_directory', str(snap_dir), '-snapname', '%i',
               '-video', 'none', '-skip_gameinfo', '-nothrottle',
               '-sound', 'none', '-nosamples', '-wavwrite', str(wav),
               '-autoboot_script', str(lua)]
        if ram:
            cmd += ['-ramsize', ram]
        result = subprocess.run(cmd, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=1800)
        (out_dir / 'mame.log').write_text(result.stdout, encoding='utf-8')
        pngs = sorted(snap_dir.rglob('*.png'))
        summary = {'snaps': [], 'returncode': result.returncode}
        for frame, png in zip(sorted(snaps), pngs):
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
    parser.add_argument('disc', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--snap', action='append', type=int, default=[])
    parser.add_argument('--type', action='append', default=[], help='FRAME:coded text')
    parser.add_argument('--hold', action='append', default=[], help='FieldName:start-end')
    parser.add_argument('--system', default='aa440')
    parser.add_argument('--ram')
    parser.add_argument('--boot-frame', type=int, default=BOOT_FRAME)
    args = parser.parse_args()
    types = []
    for spec in args.type:
        frame, text = spec.split(':', 1)
        types.append((int(frame), text))
    holds = []
    for spec in args.hold:
        name, span = spec.rsplit(':', 1)
        s, e = span.split('-')
        holds.append((name, int(s), int(e)))
    summary = run(args.disc, args.out_dir, args.snap or [1500], types, holds,
                  system=args.system, boot_frame=args.boot_frame, ram=args.ram)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
