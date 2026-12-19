# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build a code-banked NES project with more than 60 levels.

The old exporter stopped at a fixed 60-level guard. The real ceiling is the
512 KiB MMC3 PRG budget enforced by the bank packer, so this test declares 70
small levels and checks that they are packed into R7 banks and that the ROM
stays within the mapper limits.
"""
import argparse
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_port import Config, native_8bit
from nes_fixture_utils import copy_example

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'
LEVELS = 70


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    if not args.compiler.is_file():
        raise SystemExit('Missing macoc')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-nes-many-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        source = project / 'main.maco'
        text = source.read_text(encoding='utf-8')
        defines, assets = [], []
        for index in range(3, LEVELS + 1):
            ident = 100 + index - 3
            defines.append(f'#define MAP_LEVEL_{index} {ident}\n')
            assets.append(f'ASSET tiled MAP_LEVEL_{index} "assets/level{index}.json";\n')
            shutil.copyfile(project / 'assets/level1.json', project / f'assets/level{index}.json')
        text = text.replace('#define MAP_LEVEL_2 22\n',
                            '#define MAP_LEVEL_2 22\n' + ''.join(defines))
        for anchor in ('ASSET tiled MAP_LEVEL_2 "assets/level2.json";\n',
                       'ASSET tiled MAP_LEVEL_2 "assets/level2_baked.json";\n'):
            if anchor in text:
                text = text.replace(anchor, anchor + ''.join(assets))
        source.write_text(text, encoding='utf-8')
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
        found = {int(match.group(1)) for match in
                 re.finditer(r'^NESLVL_(\d+)\s', section, re.M)}
        if found != set(range(LEVELS)):
            raise AssertionError(f'level segments missing: {sorted(set(range(LEVELS)) - found)[:8]}')
        image = rom.read_bytes()
        if len(image) > 16 + 512 * 1024:
            raise AssertionError(f'ROM exceeds 512 KiB: {len(image)} bytes')
        if image[:4] != b'NES\x1a' or (image[6] >> 4) != 4:
            raise AssertionError('many-level ROM is not an MMC3 image')
        print(f'many levels: {LEVELS} level banks, ROM {len(image)} bytes', flush=True)


if __name__ == '__main__':
    main()
