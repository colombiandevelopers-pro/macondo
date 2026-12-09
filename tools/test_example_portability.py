# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Portability checks for the extended-language examples.

The test does not need console SDKs: it compiles each target's P-code, runs the
native AOT translator and builds the same generated asset headers used by the
ROM exporters. This catches palette, audio-budget and opcode regressions that
would otherwise fail only after a full SDK build.
"""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

from native_aot import generate, parse_pcode
from make_native_8bit_assets import build as build_8bit, SKY_DEFAULT
from make_native_platform_assets import build as build_platform
import build_nano

COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')

GAMES = {
    'rpg': ROOT / 'examples/test/rpg_text_effects/main.maco',
    'cavern': ROOT / 'examples/hard/procedural_cavern/main.maco',
}
SMALL = ['gb', 'gbc', 'nes', 'sms', 'gg', 'pce', 'gba', 'genesis',
         'c64', 'vic20', 'zx', 'cpc', 'apple2', 'bbc', 'atari8', 'atari5200',
         'lynx', 'wswan', 'atari7800', 'ngpc']
PLATFORM = ['msx', 'sg1000', 'coleco', 'jaguar']
AOT = {
    'gba': ({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'script_map'}, 32, 4096),
    'genesis': ({'text', 'tilemap', 'audio', 'fade', 'random', 'strings', 'script_map'}, 8, 64),
    'snes': ({'text', 'tilemap', 'background', 'fade', 'save', 'audio', 'random', 'strings'}, 32, 4096),
    'ps1': ({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background', 'strings', 'script_map'}, 80, 4096),
    'dreamcast': ({'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background', 'mode', 'strings'}, 32, 4096),
    'n64': ({'text', 'tilemap', 'audio', 'fade', 'random', 'background', 'strings'}, 16, 64),
    'saturn': ({'text', 'tilemap', 'audio', 'fade', 'random', 'background', 'strings'}, 16, 64),
    'neogeo': ({'text', 'tilemap', 'audio', 'fade', 'random', 'strings'}, 16, 64),
    'jaguar': ({'text', 'tilemap', 'audio', 'fade', 'random', 'strings'}, 32, 4096),
}
NANO = ['atari2600', 'vectrex', 'intv']


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class ExamplePortability(unittest.TestCase):
    def compile_pcode(self, source, port, folder):
        output = folder / f'{source.parent.name}-{port}.pcode'
        result = subprocess.run([str(COMPILER), '--port', port, str(source), str(output)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return output.read_bytes()

    def test_assets_and_aot_for_all_native_targets(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            for label, source in GAMES.items():
                for port in SMALL:
                    data = self.compile_pcode(source, port, folder)
                    program = parse_pcode(data)
                    cam_y = 16 if port in ('gba', 'genesis') else 96
                    build_8bit(program.assets, source, port, SKY_DEFAULT, cam_y)
                for port in PLATFORM:
                    data = self.compile_pcode(source, port, folder)
                    program = parse_pcode(data)
                    build_platform(program.assets, source, port)
                ports = list(SMALL) + list(PLATFORM) + list(AOT)
                for port in ports:
                    if port == 'msx':
                        caps, entities, cells = ({'text', 'tilemap', 'audio', 'fade', 'random'}, 8, 64)
                    elif port in ('sg1000', 'coleco'):
                        caps, entities, cells = ({'text', 'tilemap', 'audio', 'fade', 'random'}, 8, 64)
                    elif port in AOT:
                        caps, entities, cells = AOT[port]
                    else:
                        caps, entities, cells = ({'text', 'tilemap', 'audio', 'fade', 'random'}, 8, 64)
                    data = self.compile_pcode(source, port, folder)
                    generate(data, port, caps, entities, max_array_cells=cells)
                self.assertTrue(True, label)

    def test_script_map_renderer_is_selected_by_usage(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            caps = {'text', 'tilemap', 'audio', 'fade', 'random', 'strings'}
            rpg = self.compile_pcode(GAMES['rpg'], 'gba', folder)
            rpg_code, _, rpg_tr = generate(rpg, 'gba', caps, 8, max_array_cells=1)
            self.assertFalse(rpg_tr.uses_script_map)
            self.assertNotIn('maco_map_generate', rpg_code)
            cave = self.compile_pcode(GAMES['cavern'], 'gba', folder)
            cave_code, _, cave_tr = generate(cave, 'gba', caps, 8, max_array_cells=1)
            self.assertTrue(cave_tr.uses_script_map)
            self.assertIn('maco_map_generate', cave_code)
            gb_rpg = self.compile_pcode(GAMES['rpg'], 'gb', folder)
            _, _, gb_rpg_tr = generate(gb_rpg, 'gb', caps, 8, max_array_cells=64)
            self.assertFalse(gb_rpg_tr.uses_map_overlay)
            gb_cave = self.compile_pcode(GAMES['cavern'], 'gb', folder)
            gb_code, _, gb_cave_tr = generate(gb_cave, 'gb', caps, 8, max_array_cells=64)
            self.assertTrue(gb_cave_tr.uses_map_overlay)
            self.assertIn('maco_map_set', gb_code)
            self.assertNotIn('maco_map_generate', gb_code)

    def test_nano_targets_reject_the_full_examples(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            for source in GAMES.values():
                for port in NANO:
                    data = self.compile_pcode(source, port, folder)
                    program = parse_pcode(data)
                    with self.assertRaises(ValueError) as raised:
                        build_nano.validate(program, port)
                    message = str(raised.exception)
                    self.assertIn(port, message, f'{source.name}: {message}')


if __name__ == '__main__':
    unittest.main()
