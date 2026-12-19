# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Verify automatic per-level NES tilesets in the code-banked profile.

The fixture rewrites the second map so it uses a different subset of the
shared tileset: level 1 then needs its own CHR-RAM contents instead of the
level 0 subset. The test builds through the normal automatic exporter,
checks that the level-tileset profile was selected, and uses Mesen to hash
CHR-RAM on both levels and confirm the rebuild is visible on screen.
"""
import argparse
import json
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
local ppu = emu.memType.nesPpuMemory
local STATE, ACTIVE, TYPE, POS = __STATE__, __ACTIVE__, __TYPE__, __POS__
local LEVEL = __LEVEL__
local frame, direction = 0, 1
local seen, done = {}, {}
local started = nil

local function chr_hash()
  local h = 0
  for a = 0, 4095, 16 do
    h = (h * 31 + emu.read(a, ppu) + emu.read(a + 7, ppu) * 3) % 65536
  end
  return h
end

local function pal_hash()
  local s = emu.getState()
  local h = 0
  for i = 0, 15 do
    h = (h * 31 + (s['ppu.paletteRam' .. i] or 0)) % 65536
  end
  return h
end

local function non_sky()
  local b = emu.getScreenBuffer()
  local sky = b[40 * 256 + 65]
  local n = 0
  for y = 0, 239 do
    for x = 0, 255 do
      if b[y * 256 + x] ~= sky then n = n + 1 end
    end
  end
  return n
end

emu.addEventCallback(function()
  local input = {}
  if frame >= 120 and emu.read16(STATE, mem) == 0 and frame % 90 < 12 then input.start = true end
  if frame >= 160 and direction == 1 then input.right = true end
  emu.setInput(input, 0)
end, emu.eventType.inputPolled)

emu.addEventCallback(function()
  frame = frame + 1
  local state = emu.read16(STATE, mem)
  local x = nil
  if state == 1 then
    for i = 0, 7 do
      if emu.read(ACTIVE + i, mem) ~= 0 then
        local t = emu.read(TYPE + i, mem)
        if t == 1 then emu.write(ACTIVE + i, 0, mem)
        elseif t == 0 then x = emu.read16(POS + i * 2, mem) end
      end
    end
  end
  if state == 1 and not started then started = frame end
  local lv = emu.read(LEVEL, mem)
  if lv ~= 0 and not seen[lv] then seen[lv] = frame end
  if lv == 0 and started and not done[0] and frame - started >= 70 then
    done[0] = true
    print(string.format('LEVEL0 chr=%04x pal=%04x pixels=%d', chr_hash(), pal_hash(), non_sky()))
  end
  if lv ~= 0 and seen[lv] and not done[lv] and frame - seen[lv] >= 70 then
    done[lv] = true
    print(string.format('LEVEL%d chr=%04x pal=%04x pixels=%d', lv, chr_hash(), pal_hash(), non_sky()))
  end
  if done[0] and done[1] then
    print('RESULT level_tilesets done')
    emu.stop(0)
  elseif frame > 2600 then
    print('TIMEOUT level_tilesets')
    emu.stop(2)
  end
end, emu.eventType.endFrame)
'''


def diversify_levels(project):
    """Add two extra maps and make the second pair use another tile subset."""
    # The example only ships two maps; declaring and using the extra pair is
    # what pushes the automatic exporter into the per-level tileset profile.
    for target, source in (('assets/level3.json', 'assets/level1.json'), ('assets/level4.json', 'assets/level2.json')):
        if not (project / target).exists():
            shutil.copyfile(project / source, project / target)
    source = project / 'main.maco'
    text = source.read_text(encoding='utf-8')
    text = text.replace('#define MAP_LEVEL_2 22\n',
                        '#define MAP_LEVEL_2 22\n#define MAP_LEVEL_3 23\n#define MAP_LEVEL_4 24\n')
    declaration = ('ASSET tiled MAP_LEVEL_3 "assets/level3.json";\n'
                   'ASSET tiled MAP_LEVEL_4 "assets/level4.json";\n')
    for anchor in ('ASSET tiled MAP_LEVEL_2 "assets/level2.json";\n',
                   'ASSET tiled MAP_LEVEL_2 "assets/level2_baked.json";\n'):
        if anchor in text:
            text = text.replace(anchor, anchor + declaration)
    source.write_text(text, encoding='utf-8')
    for name in ('assets/level2.json', 'assets/level4.json', 'assets/level2_baked.json'):
        path = project / name
        data = json.loads(path.read_text(encoding='utf-8'))
        for layer in data['layers']:
            if layer.get('type') != 'tilelayer':
                continue
            layer['data'] = [2 if gid == 1 else gid for gid in layer['data']]
        path.write_text(json.dumps(data, separators=(',', ':')), encoding='utf-8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    if not args.mesen.is_file() or not args.compiler.is_file():
        raise SystemExit('Missing Mesen or macoc')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-nes-levels-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        diversify_levels(project)
        source = project / 'main.maco'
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
        for index in range(4):
            if not re.search(rf'^NESLVL_{index}\s', section, re.M):
                raise AssertionError(f'level segment NESLVL_{index} missing')
        if not re.search(r'^NESSPR\s', section, re.M):
            raise AssertionError('sprite bank segment NESSPR missing')
        levels = re.findall(r'^NESLVL_(\d+)\s+([0-9A-Fa-f]{6})\s+[0-9A-Fa-f]{6}\s+([0-9A-Fa-f]+)',
                            section, re.M)
        if len(levels) != 4 or not all(0xa000 <= int(start, 16) < 0xc000
                                       for _i, start, _size in levels):
            raise AssertionError('level segments were not packed into R7 banks')
        script = LUA
        for token, symbol_name in (('__STATE__', 'maco_v1'), ('__ACTIVE__', 'maco_active'),
                                   ('__TYPE__', 'maco_type'), ('__POS__', 'maco_p0'),
                                   ('__LEVEL__', 'maco_platform_level')):
            script = script.replace(token, hex(symbol(map_text, symbol_name)))
        lua = folder / 'probe.lua'
        lua.write_text(script, encoding='ascii')
        result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                 '--timeout=120', str(rom), str(lua)], cwd=ROOT,
                                capture_output=True, text=True, errors='replace', timeout=140)
        lines = result.stdout.splitlines()
        summary = next((line for line in lines if line.startswith(('RESULT ', 'TIMEOUT '))), None)
        if result.returncode or not summary or summary.startswith('TIMEOUT '):
            raise RuntimeError(f'level tileset game failed ({result.returncode}): {summary}\n'
                               f'{result.stdout}\n{result.stderr}')
        hashes = {}
        palettes = {}
        pixels = {}
        for line in lines:
            match = re.match(r'^LEVEL(\d)\s+chr=([0-9a-f]{4})\s+pal=([0-9a-f]{4})\s+pixels=(\d+)$', line)
            if match:
                hashes[match.group(1)] = match.group(2)
                palettes[match.group(1)] = match.group(3)
                pixels[match.group(1)] = int(match.group(4))
        if set(hashes) != {'0', '1'}:
            raise AssertionError(f'missing level probes: {lines}')
        if hashes['0'] == hashes['1']:
            raise AssertionError('both levels loaded the same CHR-RAM tileset')
        if palettes['0'] == palettes['1']:
            raise AssertionError('both levels share the same background palette')
        if pixels['0'] < 1000 or pixels['1'] < 1000:
            raise AssertionError(f'level playfield stayed blank: {pixels}')
        print(f'level tilesets: CHR-RAM {hashes["0"]} -> {hashes["1"]}, '
              f'palette {palettes["0"]} -> {palettes["1"]}, '
              f'pixels {pixels["0"]}/{pixels["1"]}', flush=True)


if __name__ == '__main__':
    main()


