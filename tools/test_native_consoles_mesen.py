#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build the native platform demos and measure them in Mesen 2.

For each console the ROM is driven by a scripted input sequence (title ->
start -> run right with periodic jumps). The Lua probe records, per video
frame, how many game-loop iterations ran (``plat_begin_frame`` calls) and
the CPU time from the start of a game step to ``plat_end_frame`` relative
to the frame length (master clock). It fails if any gameplay frame lags.

Usage:
  python tools/test_native_consoles_mesen.py --mesen C:/path/Mesen.exe [--ports gbc sms gg pce snes]
"""
import argparse
import re
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
PLATFORM = ROOT / 'examples/medium/platform/platform_game.maco'

# port: (example, rom suffix, Mesen cpu type, memory type, start button, jump button)
PORTS = {
    'gba': (EXAMPLE, '.gba', 'gba', 'gbaMemory', 'start', 'a'),
    'sg1000': (EXAMPLE, '.sg', 'sms', 'smsMemory', 'one', 'one'),
    'coleco': (EXAMPLE, '.col', 'sms', 'smsMemory', 'l', 'l'),
    'gbc': (EXAMPLE, '.gbc', 'gameboy', 'gameboyMemory', 'start', 'a'),
    'sms': (EXAMPLE, '.sms', 'sms', 'smsMemory', 'one', 'one'),
    'gg': (EXAMPLE, '.gg', 'sms', 'smsMemory', 'pause', 'one'),
    'pce': (EXAMPLE, '.pce', 'pce', 'pceMemory', 'run', 'i'),
    'snes': (EXAMPLE, '.sfc', 'snes', 'snesMemory', 'start', 'a'),
    'snes-platform': (PLATFORM, '.sfc', 'snes', 'snesMemory', 'start', 'a'),
}

LUA = r'''
local frame, loops, begin_clock, busy_max, busy_sum, busy_n = 0, 0, 0, 0, 0, 0
local total_loops = 0
local lag, per_frame_clock, last_clock = 0, 0, 0
local states = {}
local function game_state()
  if total_loops == 0 then return 0 end
  return emu.read16(STATE, emu.memType.MEM)
end
local stable = 0   -- consecutive frames in game_state 1 (steady gameplay)
emu.addMemoryCallback(function()
  loops = loops + 1
  total_loops = total_loops + 1
  begin_clock = emu.getState().masterClock
end, emu.callbackType.exec, BEGIN, BEGIN, emu.cpuType.CPU)
emu.addMemoryCallback(function()
  if stable > 30 and per_frame_clock > 0 and begin_clock > 0 then
    local busy = (emu.getState().masterClock - begin_clock) / per_frame_clock
    if busy > busy_max then busy_max = busy end
    busy_sum = busy_sum + busy
    busy_n = busy_n + 1
  end
end, emu.callbackType.exec, END, END, emu.cpuType.CPU)
emu.addEventCallback(function()
  local input = {}
  if frame >= 120 and frame < 126 then input.START = true end
  if frame >= 150 and frame < 700 then input.right = true end
  if frame >= 150 and (frame % 32) < 2 then input.JUMP = true end
  emu.setInput(input, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
  frame = frame + 1
  local clock = emu.getState().masterClock
  if last_clock > 0 then per_frame_clock = clock - last_clock end
  last_clock = clock
  if game_state() == 1 then stable = stable + 1 else stable = 0 end
  if stable > 30 and loops == 0 then lag = lag + 1; print('LAG frame=' .. frame) end
  loops = 0
  if frame % 60 == 0 then states[#states + 1] = game_state() end
  if frame == 720 then
    print('SCREENSHOT_HEX ' .. emu.takeScreenshot():gsub('.', function(c) return string.format('%02x', c:byte()) end))
    print('Total game loops: ' .. total_loops)
    print(string.format("RESULT lag=%d busy_max=%.3f busy_avg=%.3f states=%s", lag, busy_max,
      busy_n > 0 and busy_sum / busy_n or 0, table.concat(states, ",")))
    emu.stop(0)
  end
end, emu.eventType.endFrame)
'''


def symbols(port, build):
    """Return addresses of plat_begin_frame, plat_end_frame and maco_v1."""
    names = ('plat_begin_frame', 'plat_end_frame', 'maco_v1')
    if port == 'gba':
        text = (build / 'game.map').read_text(errors='replace')
        found = {m.group(2): int(m.group(1), 16) for m in re.finditer(r'^\s*(0x[0-9a-f]+)\s+(\w+)\s*$', text, re.M)}
        return [found[n] & ~1 for n in names]
    if port.startswith('snes'):
        text = (ROOT / 'src/ports/snes_native/macondo_snes.sym').read_text(errors='replace')
        found = {m.group(2): int(m.group(1), 16) for m in re.finditer(r'^([0-9a-f]{8}) (\S+)$', text, re.M)}
        return [found[n] for n in names]
    if port == 'pce':
        text = (build / 'game.lbl').read_text(errors='replace')
        found = {m.group(2): int(m.group(1), 16) for m in re.finditer(r'^al ([0-9A-F]+) \.(\S+)$', text, re.M)}
        return [found['_' + n] for n in names]
    text = (build / 'game.map').read_text(errors='replace')
    found = {}
    for m in re.finditer(r'([0-9A-F]{8})  (_\S+)', text):
        found.setdefault(m.group(2), int(m.group(1), 16))
    # GBDK map files truncate names; direct SDCC maps keep complete names.
    return [found.get('_' + n, found.get(('_' + n)[:9])) for n in names]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    parser.add_argument('--ports', nargs='+', choices=PORTS, default=['gba', 'sg1000', 'gbc', 'sms', 'gg', 'pce', 'snes', 'snes-platform'])
    parser.add_argument('--max-busy', type=float, default=0.95)
    args = parser.parse_args()
    failures = 0
    with tempfile.TemporaryDirectory(prefix='maco-native-', dir=ROOT / 'build') as temp:
        temp = Path(temp)
        for port in args.ports:
            source, suffix, cpu, mem, start, jump = PORTS[port]
            target = port.split('-')[0]
            rom = temp / (port + suffix)
            subprocess.run([str(args.compiler), '--port', target, str(source), str(rom)], cwd=ROOT, check=True,
                           stdout=subprocess.DEVNULL)
            begin, end, state = symbols(port, ROOT / 'build/exports' / (target + '-native' if target in ('sg1000', 'coleco') else target))
            script = temp / f'{port}.lua'
            probe = LUA.replace('BEGIN', hex(begin)).replace('END', hex(end)).replace('STATE', hex(state))
            probe = probe.replace('CPU', cpu).replace('MEM', mem).replace('START', start).replace('JUMP', jump)
            if target == 'gba':
                probe = probe.replace('120', '300').replace('126', '306').replace('150', '350')
            evidence = ROOT / 'build/exports/native-validation'
            evidence.mkdir(parents=True, exist_ok=True)
            script.write_text(probe, encoding='ascii')
            run = subprocess.run([str(args.mesen), '--testrunner', '--enableStdout', '--timeout=120', str(rom), str(script)],
                                 cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=180)
            screenshot = re.search(r'SCREENSHOT_HEX ([0-9a-f]+)', run.stdout)
            if screenshot:
                (evidence / (port + '.png')).write_bytes(bytes.fromhex(screenshot.group(1)))
            (evidence / (port + '.log')).write_text(re.sub(r'SCREENSHOT_HEX [0-9a-f]+', 'Screenshot saved.', run.stdout) + run.stderr, encoding='utf-8')
            match = re.search(r'RESULT lag=(\d+) busy_max=([\d.]+) busy_avg=([\d.]+) states=(\S*)', run.stdout)
            if not match:
                print(f'{port}: no result from Mesen (exit {run.returncode})')
                failures += 1
                continue
            lag, busy_max, busy_avg, states = int(match.group(1)), float(match.group(2)), float(match.group(3)), match.group(4)
            ok = lag == 0 and 0 < busy_max <= args.max_busy and '1' in states.split(',')
            failures += not ok
            print(f'{port:14s} lag frames={lag:3d}  CPU busy max={busy_max * 100:5.1f}%  avg={busy_avg * 100:5.1f}%  '
                  f'game_state per second={states}  {"OK" if ok else "FAIL"}', flush=True)
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
