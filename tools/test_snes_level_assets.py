# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for SNES native level table generation."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SnesLevelAssetTests(unittest.TestCase):
    def test_single_map_aliases_second_level_instead_of_emitting_copy(self):
        example = ROOT / 'examples/beginner/platform8bitcolor'
        map_one = example / 'assets/level1.json'
        map_two = example / 'assets/level2.json'
        tiles = example / 'assets/tiles8.png'
        with tempfile.TemporaryDirectory(prefix='maco-snes-level-') as name:
            folder = Path(name)
            manifest = folder / 'manifest.json'
            header = folder / 'game_snes_level.h'
            manifest.write_text(json.dumps({'assets': [
                {'type': 4, 'path': str(map_one)},
                {'type': 3, 'path': str(tiles)},
            ]}), encoding='utf-8')
            subprocess.run([sys.executable, str(ROOT / 'tools/make_snes_native_level.py'),
                            str(manifest), str(header)], cwd=ROOT, check=True,
                           stdout=subprocess.DEVNULL)
            generated = header.with_name('game_snes_level_data.inc').read_text(encoding='ascii')
            declarations = [line for line in generated.splitlines()
                            if line.startswith('const uint16_t macondo_snes_level_map_')]
            self.assertEqual(len(declarations), 1)
            self.assertIn('#define macondo_snes_level_map_1 macondo_snes_level_map_0',
                          header.read_text(encoding='ascii'))

            manifest.write_text(json.dumps({'assets': [
                {'type': 4, 'path': str(map_one)},
                {'type': 4, 'path': str(map_two)},
                {'type': 3, 'path': str(tiles)},
            ]}), encoding='utf-8')
            subprocess.run([sys.executable, str(ROOT / 'tools/make_snes_native_level.py'),
                            str(manifest), str(header)], cwd=ROOT, check=True,
                           stdout=subprocess.DEVNULL)
            generated = header.with_name('game_snes_level_data.inc').read_text(encoding='ascii')
            declarations = [line for line in generated.splitlines()
                            if line.startswith('const uint16_t macondo_snes_level_map_')]
            self.assertEqual(len(declarations), 2)
            self.assertIn('extern const uint16_t macondo_snes_level_map_1[2048];',
                          header.read_text(encoding='ascii'))


if __name__ == '__main__':
    unittest.main()
