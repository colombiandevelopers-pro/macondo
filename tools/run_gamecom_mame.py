#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Run a Macondo Game.com cartridge in standalone MAME (driver ``gamecom``).

The kernel ROMs come from the user's ``gamecom.zip`` (searched in the
``gamecom_rompath`` folders of maco.config); they
are never copied into the repository. The run is headless: keys are held by
ioport field name ("Up", "Left", "Button A", ...), PNG snapshots are taken
at the given frames, the audio is recorded to WAV and, with --dump, the
first 1 KiB of RAM and the CPU PC are written to ``ram_<frame>.txt``.

Usage: run_gamecom_mame.py GAME.bin OUTDIR --snap 120 --hold "Button A:60-62"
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
import emulator_paths  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
# Folders searched for gamecom.zip: gamecom_rompath in maco.config (';'-separated).
ROM_DIRS = tuple(emulator_paths.config_paths('gamecom_rompath', 'MACO_GAMECOM_ROMPATH'))


def make_lua(snaps, holds, dumps, dump_dir: Path, trace=None) -> str:
    last = max(list(snaps) + list(dumps) + [1] + ([trace[1]] if trace else []))
    lines = ['local snaps = {' + ','.join(str(s) for s in snaps) + '}',
             f'local trace_s = {trace[0] if trace else "nil"}',
             f'local trace_e = {trace[1] if trace else "nil"}',
             'if trace_s then manager.machine.debugger:command("go") end',
             'local dumps = {' + ','.join(str(s) for s in dumps) + '}',
             f'local dumpdir = {json.dumps(str(dump_dir).replace(chr(92), "/"))}',
             'local holds = {']
    for name, s, e in holds:
        lines.append(f'  {{name={json.dumps(name)}, s={s}, e={e}, fields={{}}}},')
    lines += [
        '}',
        'local frame = 0',
        'for tag, port in pairs(manager.machine.ioport.ports) do',
        '  for name, field in pairs(port.fields) do',
        '    for _, h in ipairs(holds) do',
        '      if name == h.name then h.fields[#h.fields + 1] = field end',
        '    end',
        '  end',
        'end',
        'local cpu = manager.machine.devices[":maincpu"]',
        'local mem = cpu.spaces["program"]',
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
        '  if trace_s and frame == trace_s then manager.machine.debugger:command("trace " .. dumpdir .. "/trace.log,maincpu") end',
        '  if trace_e and frame == trace_e then manager.machine.debugger:command("trace off,maincpu") end',
        '  for _, s in ipairs(dumps) do',
        '    if frame == s then',
        '      local f = io.open(dumpdir .. "/ram_" .. s .. ".txt", "w")',
        '      f:write(string.format("PC %04X\\n", cpu.state["PC"].value))',
        '      for a = 0, 1023, 16 do',
        '        local row = string.format("%04X:", a)',
        '        for i = 0, 15 do row = row .. string.format(" %02X", mem:read_u8(a + i)) end',
        '        f:write(row .. "\\n")',
        '      end',
        '      f:close()',
        '    end',
        '  end',
        f'  if frame == {last} + 2 then manager.machine:exit() end',
        'end)', '']
    return '\n'.join(lines)


# A cartridge that passes the kernel check is started at cold boot. For one
# that is only listed, --launch presses A on the menu's CARTRIDGE entry.
LAUNCH = ('Button A', 720, 726)


def run(rom: Path, out_dir: Path, snaps, holds=(), dumps=(), trace=None, launch=False) -> dict:
    rom, out_dir = Path(rom).resolve(), Path(out_dir).resolve()
    if launch:
        holds = [LAUNCH] + list(holds)
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = find_mame()
    rompath = ';'.join(str(d) for d in ROM_DIRS if (d / 'gamecom.zip').is_file())
    if not mame or not rompath:
        raise FileNotFoundError('MAME or the user gamecom.zip kernel set not found; '
                                'set mame / gamecom_rompath in maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-gamecom-', dir=ROOT / 'build') as tmp:
        temp = Path(tmp)
        for d in ('snap', 'cfg', 'nvram'):
            (temp / d).mkdir()
        lua = temp / 'run.lua'
        lua.write_text(make_lua(snaps, holds, dumps, out_dir, trace), encoding='ascii')
        wav = temp / 'audio.wav'
        cmd = [str(mame), 'gamecom', '-cart1', str(rom), '-rompath', rompath,
               '-cfg_directory', str(temp / 'cfg'), '-nvram_directory', str(temp / 'nvram'),
               '-snapshot_directory', str(temp / 'snap'), '-snapname', '%i',
               '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
               '-wavwrite', str(wav), '-autoboot_script', str(lua)]
        if trace:
            cmd += ['-debug', '-debugger', 'none']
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
    parser.add_argument('--dump', action='append', type=int, default=[], help='frame for a RAM dump')
    parser.add_argument('--trace', help='START-END frames for a MAME CPU trace (trace.log)')
    parser.add_argument('--launch', action='store_true', help='press A on the kernel menu (frame 720)')
    args = parser.parse_args()
    trace = tuple(int(v) for v in args.trace.split('-')) if args.trace else None
    holds = []
    for spec in args.hold:
        name, span = spec.rsplit(':', 1)
        s, e = span.split('-')
        holds.append((name, int(s), int(e)))
    print(json.dumps(run(args.rom, args.out_dir, args.snap or [900], holds, args.dump, trace,
                         launch=args.launch), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
