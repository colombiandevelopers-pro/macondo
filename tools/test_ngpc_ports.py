# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the Neo Geo Pocket Color native port.

The test compiles the shared colour platform example with the bundled NgpCraft
TLCS-900/H toolchain, verifies the 128 KiB .ngc container and cartridge header,
and checks that the asset generator emits the K2GE 2bpp layout.  It is skipped
when NgpCraft or the compiler is absent.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths
COMPILER = ROOT / 'macoc.exe' if (ROOT / 'macoc.exe').is_file() else ROOT / 'macoc'
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
NGPCRAFT = emulator_paths.config_path('ngpcraft', default='.toolchain/ngpc/ngpcraft/ngpcraft.exe')


def run(port, output):
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return output.read_bytes()


class NgpcPortTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if not NGPCRAFT.is_file():
            self.skipTest('NgpCraft toolchain not installed')
        self.temp = Path(tempfile.mkdtemp(prefix='maco-ngpc-'))

    def tearDown(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def test_neo_geo_pocket_color_rom(self):
        data = run('ngpc', self.temp / 'game.ngc')
        self.assertEqual(len(data), 128 * 1024)
        self.assertEqual(data[:28], b' LICENSED BY SNK CORPORATION')
        self.assertTrue(any(data))

    def test_ngp_alias_builds_the_same_container(self):
        data = run('ngp', self.temp / 'game.ngc')
        self.assertEqual(len(data), 128 * 1024)
        self.assertEqual(data[:28], b' LICENSED BY SNK CORPORATION')

    def test_no_vm_or_pcode_markers(self):
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(run('ngpc', self.temp / 'game.ngc'), 'ngpc')


class NgpcAssetTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')

    def generated(self):
        from test_native_aot import pcode
        from native_aot import generate
        from make_native_8bit_assets import build, SKY_DEFAULT
        code, program, _ = generate(pcode(SOURCE, 'ngpc'), 'ngpc',
                                    {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                    max_array_cells=64)
        return code, build(program.assets, SOURCE, 'ngpc', SKY_DEFAULT, 88)

    def test_k2ge_two_bit_tiles_and_per_cell_palettes(self):
        code, assets = self.generated()
        self.assertIn('MACO_BG_TILE_BYTES 16', assets)
        self.assertIn('maco_colattr_0', assets)
        self.assertIn('MACO_SPRITE_TILE_BASE', assets)
        self.assertIn('MACO_BG_FADE_STRIDE', assets)
        self.assertNotIn('vm_step', code)

    def test_tile_word_packs_leftmost_pixel_high(self):
        from make_native_8bit_assets import encode_tile
        grid = [[(x + y) & 3 for x in range(8)] for y in range(8)]
        data = encode_tile('ngpc', grid)
        self.assertEqual(len(data), 16)
        # Row 0 is 0,1,2,3,0,1,2,3 -> 0b0001101100011011 = 0x1B1B.
        self.assertEqual(data[0] | (data[1] << 8), 0x1B1B)


if __name__ == '__main__':
    unittest.main()
