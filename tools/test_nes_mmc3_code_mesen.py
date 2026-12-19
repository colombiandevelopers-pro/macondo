# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise the automatic MMC3 code-banked fallback with an inflated fixture.

The fixture forces event code beyond 8 KiB so the third export profile is
selected. Generated files and ROM stay in a temporary directory.
"""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_port import Config, native_8bit
from nes_fixture_utils import copy_example
from test_nes_visual_mesen import PLATFORM_LUA, symbol

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'


def inflate(text, entity, count):
    start = text.index(f'ENTITY {entity} {{')
    marker = 'ON_UPDATE {'
    position = text.index(marker, start) + len(marker)
    block = '\n        if (score == 60000) {\n' + \
            ''.join('            v0 = v0 + 1;\n' for _ in range(count)) + \
            '        }\n'
    return text[:position] + block + text[position:]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    if not args.mesen.is_file() or not args.compiler.is_file():
        raise SystemExit('Missing Mesen or macoc')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-mmc3-code-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        source = project / 'main.maco'
        text = inflate(inflate(source.read_text(encoding='utf-8'), 'Controller', 100), 'Hero', 100)
        source.write_text(text, encoding='utf-8')
        pcode, rom = folder / 'game.pcode', folder / 'game.nes'
        build_dir = folder / 'build'
        subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(source), str(pcode)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        native_8bit(config, 'nes', source, pcode, rom, build_directory=build_dir)
        map_path = build_dir / 'code-banked' / 'game.map'
        if not map_path.is_file():
            raise AssertionError('automatic export did not select code banking')
        image = rom.read_bytes()
        prg_units = image[4] if len(image) > 7 else 0
        if image[:5] != b'NES\x1a\x04' or (image[6] >> 4) != 4 or len(image) != 16 + prg_units * 16384:
            raise AssertionError('automatic code-banked ROM has an unexpected header')
        map_text = map_path.read_text(encoding='ascii')
        section = map_text.split('Segment list:', 1)[1].split('Exports list', 1)[0]
        event_starts = [int(start, 16) for name, start in
                        re.findall(r'^(E_\w+)\s+([0-9A-Fa-f]{6})\s+', section, re.M)]
        if len(event_starts) < 2 or not all(0xa000 <= start < 0xc000 for start in event_starts):
            raise AssertionError('event segments were not packed into R7 banks')
        print(f'automatic code banking: {len(event_starts)} event segments across R7 banks', flush=True)
        script = PLATFORM_LUA
        for token, symbol_name in (('STATE', 'maco_v1'), ('ACTIVE', 'maco_active'),
                                   ('TYPE', 'maco_type'), ('POS', 'maco_p0'),
                                   ('LEVEL', 'maco_platform_level')):
            script = script.replace(token, hex(symbol(map_text, symbol_name)))
        lua = folder / 'probe.lua'
        lua.write_text(script, encoding='ascii')
        result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                 '--timeout=90', str(rom), str(lua)], cwd=ROOT,
                                capture_output=True, text=True, errors='replace', timeout=100)
        summary = next((line for line in result.stdout.splitlines()
                        if line.startswith(('RESULT ', 'TIMEOUT '))), None)
        if result.returncode or not summary or summary.startswith('TIMEOUT '):
            raise RuntimeError(f'code-banked game failed ({result.returncode}): {summary}\n'
                               f'{result.stdout}\n{result.stderr}')
        print(summary)


if __name__ == '__main__':
    main()
