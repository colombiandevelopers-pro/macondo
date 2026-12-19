# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise levels with more than 63 distinct metatiles on NES.

A level can use up to 256 local metatiles. Their quarter index is
``meta * 4 + quadrant``, which exceeds 255 from metatile 64 onwards; the fast
draw path must therefore use a 16-bit index. The fixture builds an 80-tile
sheet, fills two floor rows with all 80 GIDs, and compares the nametable that
Mesen renders against the generated metatile table.
"""
import argparse
import json
import re
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from build_port import Config, native_8bit
from nes_fixture_utils import copy_example

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'
COLUMNS, ROWS = 8, 10
TILE_COUNT = COLUMNS * ROWS
COLORS = ((224, 40, 40), (40, 192, 64), (48, 88, 224), (232, 208, 48))


def write_png(path, rows):
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))

    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))


def tile_pixel(tile, x, y):
    color = COLORS[(tile // 8) % 4]
    if (x * 5 + y * 3 + tile * 11) % 16 < 9:
        return color + (255,)
    return (0, 0, 0, 0)


def build_tileset(project):
    rows = []
    for y in range(ROWS * 16):
        row = []
        for x in range(COLUMNS * 16):
            row.append(tile_pixel((y // 16) * COLUMNS + x // 16, x % 16, y % 16))
        rows.append(row)
    write_png(project / 'assets' / 'tiles8.png', rows)
    (project / 'assets' / 'tiles8.tsj').write_text(json.dumps({
        'type': 'tileset', 'name': 'tiles8', 'tilewidth': 16, 'tileheight': 16,
        'columns': COLUMNS, 'tilecount': TILE_COUNT, 'image': 'tiles8.png',
        'imagewidth': COLUMNS * 16, 'imageheight': ROWS * 16,
        'tiles': [{'id': i, 'properties': [{'name': 'solid', 'type': 'bool', 'value': True}]}
                  for i in range(TILE_COUNT)],
    }, indent=2) + '\n', encoding='ascii')


def build_maps(project):
    data = [0] * (40 * 15)
    for x in range(40):
        data[13 * 40 + x] = 1 + (x * 2) % TILE_COUNT
        data[14 * 40 + x] = 1 + (x * 2 + 1) % TILE_COUNT
    payload = json.dumps({
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10',
        'orientation': 'orthogonal', 'renderorder': 'right-down',
        'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False, 'tilesets': [{'firstgid': 1, 'source': 'tiles8.tsj'}],
        'layers': [{'type': 'tilelayer', 'name': 'Level', 'width': 40, 'height': 15,
                    'x': 0, 'y': 0, 'opacity': 1, 'visible': True, 'data': data}],
    }) + '\n'
    for name in ('level1.json', 'level2.json', 'level3.json', 'level4.json'):
        (project / 'assets' / name).write_text(payload, encoding='ascii')
        (project / 'assets' / name.replace('.json', '_baked.json')).write_text(payload, encoding='ascii')


def patch_source(project):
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


def parse_array(text, name):
    match = re.search(rf'{name}\[(\d+)\] = \{{(.*?)\}};', text, re.S)
    if not match:
        raise AssertionError(f'{name} missing from maco_assets.h')
    return [int(value) for value in re.findall(r'\d+', match.group(2))]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    if not args.mesen.is_file() or not args.compiler.is_file():
        raise SystemExit('Missing Mesen or macoc')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-nes-metatiles-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        build_tileset(project)
        build_maps(project)
        patch_source(project)
        source = project / 'main.maco'
        pcode, rom = folder / 'game.pcode', folder / 'game.nes'
        build_dir = folder / 'build'
        subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(source), str(pcode)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        native_8bit(config, 'nes', source, pcode, rom, build_directory=build_dir)
        if not (build_dir / 'code-banked' / 'game.map').is_file():
            raise AssertionError('automatic export did not select code banking')
        header = (build_dir / 'code-banked' / 'maco_assets.h').read_text(encoding='ascii')
        meta_tile = parse_array(header, 'maco_l0_meta_tile')
        cells = parse_array(header, 'maco_l0_cells')
        if len(cells) != 600 or max(cells) < 64:
            raise AssertionError(f'fixture did not create enough metatiles (max {max(cells)})')
        ROW = 28
        expected = [meta_tile[cells[(ROW >> 1) * 40 + x // 2] * 4 + (ROW & 1) * 2 + (x & 1)]
                    for x in range(64)]
        script = f'''
local ppu = emu.memType.nesPpuMemory
local frame = 0
emu.addEventCallback(function()
  frame = frame + 1
  if frame == 150 then
    local out = {{}}
    for x = 0, 63 do
      local addr = 0x2000 + (x >= 32 and 0x400 or 0) + 28 * 32 + (x % 32)
      out[#out + 1] = string.format('%02x', emu.read(addr, ppu))
    end
    print('NT ' .. table.concat(out, ' '))
    print('RESULT metatiles done')
    emu.stop(0)
  end
  if frame > 400 then
    print('TIMEOUT metatiles')
    emu.stop(2)
  end
end, emu.eventType.endFrame)
'''
        lua = folder / 'probe.lua'
        lua.write_text(script, encoding='ascii')
        result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                 '--timeout=60', str(rom), str(lua)], cwd=ROOT,
                                capture_output=True, text=True, errors='replace', timeout=80)
        line = next((row for row in result.stdout.splitlines() if row.startswith('NT ')), None)
        summary = next((row for row in result.stdout.splitlines()
                        if row.startswith(('RESULT ', 'TIMEOUT '))), None)
        if result.returncode or not line or not summary or summary.startswith('TIMEOUT '):
            raise RuntimeError(f'metatile game failed ({result.returncode}): {summary}\n'
                               f'{result.stdout}\n{result.stderr}')
        actual = [int(value, 16) for value in line.split()[1:]]
        if actual != expected:
            missing = [(x, a, e) for x, (a, e) in enumerate(zip(actual, expected)) if a != e]
            raise AssertionError(f'nametable mismatch at {missing[:8]}')
        print(f'metatiles: {max(cells) + 1} local metatiles, floor row verified', flush=True)


if __name__ == '__main__':
    main()

