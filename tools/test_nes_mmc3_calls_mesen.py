# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Verify cross-bank-safe script function calls in the code-banked NES profile.

Small helpers called from other functions may be pinned into the fixed PRG
window, while larger or event-only functions are placed in R7 banks and called
through generated fixed-window thunks. The fixture forces code banking, defines
an outer and an inner function, validates each function's topology (fixed or
banked with an E_* segment and thunk), and checks in Mesen that both counters
advance while the game runs.
"""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_port import Config, native_8bit
from nes_fixture_utils import copy_example
from test_nes_visual_mesen import symbol

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'

LUA = r'''
local mem = emu.memType.nesMemory
local STATE, ACTIVE, TYPE, POS = __STATE__, __ACTIVE__, __TYPE__, __POS__
local OUTER, INNER = __OUTER__, __INNER__
local frame, stage = 0, 0
local last_outer = nil
emu.addEventCallback(function()
  local input = {}
  if frame >= 120 and emu.read16(STATE, mem) == 0 and frame % 90 < 12 then input.start = true end
  if frame >= 160 then input.right = true end
  emu.setInput(input, 0)
end, emu.eventType.inputPolled)
emu.addEventCallback(function()
  frame = frame + 1
  local state = emu.read16(STATE, mem)
  if state == 1 then
    for i = 0, 7 do
      if emu.read(ACTIVE + i, mem) ~= 0 and emu.read(TYPE + i, mem) == 1 then
        emu.write(ACTIVE + i, 0, mem)
      end
    end
  end
  if state == 1 and frame % 60 == 0 then
    local outer = emu.read16(OUTER, mem)
    local inner = emu.read16(INNER, mem)
    if last_outer and outer <= last_outer then
      print(string.format('RESULT calls fail outer=%d inner=%d', outer, inner))
      emu.stop(1)
    end
    last_outer = outer
    stage = stage + 1
    if stage == 1 and outer < 20 then
      print(string.format('RESULT calls fail outer=%d', outer))
      emu.stop(1)
    end
    if stage >= 5 then
      if inner ~= outer then
        print(string.format('RESULT calls fail outer=%d inner=%d', outer, inner))
        emu.stop(1)
      end
      print(string.format('RESULT calls ok outer=%d inner=%d', outer, inner))
      emu.stop(0)
    end
  end
  if frame > 1800 then
    print('TIMEOUT calls')
    emu.stop(2)
  end
end, emu.eventType.endFrame)
'''


def inflate(text, entity, count):
    start = text.index(f'ENTITY {entity} {{')
    marker = 'ON_UPDATE {'
    position = text.index(marker, start) + len(marker)
    block = '\n        if (score == 60000) {\n' + \
            ''.join('            v0 = v0 + 1;\n' for _ in range(count)) + \
            '        }\n'
    return text[:position] + block + text[position:]


def fixture_source(path):
    text = path.read_text(encoding='utf-8')
    text = inflate(inflate(text, 'Controller', 100), 'Hero', 100)
    text = text.replace(
        'int current_level = 0;\n',
        'int current_level = 0;\n'
        'int call_outer_total = 0;\n'
        'int call_inner_total = 0;\n'
        'FUNCTION call_inner() {\n'
        '    call_inner_total += 1;\n'
        '}\n'
        'FUNCTION call_outer() {\n'
        '    call_outer_total += 1;\n'
        '    call(call_inner);\n'
        '}\n', 1)
    anchor = '        if (game_state == 1) {\n#if MACONDO_POKEMINI\n            draw_text("SCORE"'
    if anchor not in text:
        raise ValueError('call fixture anchor changed')
    text = text.replace(anchor,
                        '        if (game_state == 1) {\n            call(call_outer);\n'
                        '#if MACONDO_POKEMINI\n            draw_text("SCORE"', 1)
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    if not args.mesen.is_file() or not args.compiler.is_file():
        raise SystemExit('Missing Mesen or macoc')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-nes-calls-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        source = project / 'main.maco'
        source.write_text(fixture_source(source), encoding='utf-8')
        pcode, rom = folder / 'game.pcode', folder / 'game.nes'
        build_dir = folder / 'build'
        subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(source), str(pcode)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        native_8bit(config, 'nes', source, pcode, rom, build_directory=build_dir)
        map_path = build_dir / 'code-banked' / 'game.map'
        if not map_path.is_file():
            raise AssertionError('automatic export did not select code banking')
        map_text = map_path.read_text(encoding='ascii')
        section = map_text.split('Segment list:', 1)[1].split('Exports list', 1)[0]
        body = (build_dir / 'code-banked' / 'game_body.inc').read_text(encoding='ascii')
        function_names = re.findall(r'void ev_(function_\d+)\(uint8_t s\) \{', body)
        if len(function_names) < 2:
            raise AssertionError(f'expected two script functions, found {function_names}')
        banked_count = 0
        for function in function_names:
            address = symbol(map_text, f'ev_{function}')
            banked = re.search(rf'#pragma code-name\(push, "E_{function}"\)', body) is not None
            if banked:
                banked_count += 1
                match = re.search(
                    rf'^E_{re.escape(function)}\s+([0-9A-Fa-f]{{6}})\s+[0-9A-Fa-f]{{6}}\s+([0-9A-Fa-f]+)',
                    section, re.M)
                if not match:
                    raise AssertionError(f'{function} has no banked E_ segment')
                start, size = int(match.group(1), 16), int(match.group(2), 16)
                if not (0xa000 <= start < 0xc000) or size > 8192:
                    raise AssertionError(f'{function} banked segment is outside R7')
                if not re.search(rf'\b_?maco_thunk_{re.escape(function)}\s+[0-9A-Fa-f]{{6}}\b', map_text):
                    raise AssertionError(f'{function} has no generated fixed-window thunk')
            elif address < 0xc000:
                raise AssertionError(f'{function} is neither banked nor in the fixed PRG window')
        outer = re.search(r'int16_t (maco_v\d+) = 0; /\* call_outer_total \*/', body)
        inner = re.search(r'int16_t (maco_v\d+) = 0; /\* call_inner_total \*/', body)
        if not outer or not inner:
            raise AssertionError('call counters are missing from the generated body')
        script = LUA
        for token, value in (('__STATE__', hex(symbol(map_text, 'maco_v1'))),
                             ('__ACTIVE__', hex(symbol(map_text, 'maco_active'))),
                             ('__TYPE__', hex(symbol(map_text, 'maco_type'))),
                             ('__POS__', hex(symbol(map_text, 'maco_p0'))),
                             ('__OUTER__', hex(symbol(map_text, outer.group(1)))),
                             ('__INNER__', hex(symbol(map_text, inner.group(1))))):
            script = script.replace(token, value)
        lua = folder / 'probe.lua'
        lua.write_text(script, encoding='ascii')
        result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                 '--timeout=100', str(rom), str(lua)], cwd=ROOT,
                                capture_output=True, text=True, errors='replace', timeout=120)
        summary = next((line for line in result.stdout.splitlines()
                        if line.startswith(('RESULT ', 'TIMEOUT '))), None)
        if result.returncode or not summary or not summary.startswith('RESULT calls ok'):
            raise RuntimeError(f'code-banked calls failed ({result.returncode}): {summary}\n'
                               f'{result.stdout}\n{result.stderr}')
        print(f'cross-bank calls: {len(function_names)} functions verified '
              f'({banked_count} banked, {len(function_names) - banked_count} fixed); {summary}', flush=True)


if __name__ == '__main__':
    main()
