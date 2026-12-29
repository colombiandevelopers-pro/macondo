# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the six Wave-2 software-rendered native ports.

Compiles the shared colour platform example for ZX Spectrum, Amstrad CPC,
Apple II, BBC Micro, Commodore VIC-20 and Atari 7800, then verifies the
container header and that no interpreter/P-code marker leaked into the image.
Tests are skipped automatically when a host SDK is not installed.
"""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import emulator_paths

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / 'macoc.exe' if (ROOT / 'macoc.exe').is_file() else ROOT / 'macoc'
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
CC65 = emulator_paths.config_path('cc65', default='.toolchain/cc65')
Z88DK = emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk')
APPLE_COMMANDER = emulator_paths.config_path('applecommander', default='.toolchain/applecommander/AppleCommander-ac-1.9.0.jar')


def run(port, output):
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return output.read_bytes()


def tap_code_load(data):
    """Return the load address from the first ZX TAP CODE header block."""
    position = 0
    while position + 2 <= len(data):
        size = data[position] | (data[position + 1] << 8)
        block = data[position + 2:position + 2 + size]
        position += 2 + size
        if len(block) < 19 or block[0] != 0 or block[1] != 3:
            continue
        return block[14] | (block[15] << 8)
    return None


class Wave2PortTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        self.temp = Path(tempfile.mkdtemp(prefix='maco-wave2-'))

    def tearDown(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def test_zx_spectrum_tap(self):
        if not (Z88DK / 'lib/config/zx.cfg').is_file():
            self.skipTest('z88dk not installed')
        data = run('zx', self.temp / 'game.tap')
        self.assertGreater(len(data), 8192)
        self.assertEqual(tap_code_load(data), 0x8000)

    def test_amstrad_cpc_dsk(self):
        if not (Z88DK / 'lib/config/cpc.cfg').is_file():
            self.skipTest('z88dk not installed')
        data = run('cpc', self.temp / 'game.dsk')
        self.assertGreater(len(data), 65536)
        self.assertTrue(data.startswith(b'MV - CPCEMU') or data.startswith(b'EXTENDED'))

    def test_apple2_dsk(self):
        if not (CC65 / 'lib/apple2.lib').is_file() or not APPLE_COMMANDER.is_file():
            self.skipTest('cc65 Apple II or AppleCommander not installed')
        data = run('apple2', self.temp / 'game.dsk')
        self.assertEqual(len(data), 143360)
        self.assertTrue(any(data))
        java = emulator_paths.config_path('java', default='java')
        if java.is_file():
            listing = subprocess.run(
                [str(java), '-jar', str(APPLE_COMMANDER), '-l', str(self.temp / 'game.dsk')],
                capture_output=True, text=True, errors='replace')
            self.assertEqual(listing.returncode, 0, listing.stderr)
            self.assertIn('GAME BIN', listing.stdout)
            self.assertIn('A=$4000', listing.stdout)

    def test_bbc_micro_ssd(self):
        if not (CC65 / 'lib/none.lib').is_file():
            self.skipTest('cc65 none target not installed')
        data = run('bbc', self.temp / 'game.ssd')
        self.assertEqual(len(data), 102400)
        self.assertTrue(data.startswith(b'MACONDO'))

    def test_vic20_prg(self):
        if not (CC65 / 'lib/vic20.lib').is_file():
            self.skipTest('cc65 VIC-20 library not installed')
        data = run('vic20', self.temp / 'game.prg')
        self.assertGreater(len(data), 8192)
        self.assertNotIn(b'MACONDO_PCODE', data)

    def test_atari_7800_a78(self):
        if not (CC65 / 'lib/atari7800.lib').is_file():
            self.skipTest('cc65 Atari 7800 library not installed')
        data = run('atari7800', self.temp / 'game.a78')
        self.assertGreater(len(data), 16384)
        self.assertEqual(data[1:10], b'ATARI7800')

    def test_no_vm_or_pcode_markers(self):
        from console_binary import validate_native_console_artifact
        targets = [('zx', 'game.tap', Z88DK / 'lib/config/zx.cfg'),
                   ('cpc', 'game.dsk', Z88DK / 'lib/config/cpc.cfg'),
                   ('apple2', 'game.dsk', CC65 / 'lib/apple2.lib'),
                   ('bbc', 'game.ssd', CC65 / 'lib/none.lib'),
                   ('vic20', 'game.prg', CC65 / 'lib/vic20.lib'),
                   ('atari7800', 'game.a78', CC65 / 'lib/atari7800.lib')]
        for port, name, required in targets:
            if not required.is_file():
                continue
            if port == 'apple2' and not APPLE_COMMANDER.is_file():
                continue
            with self.subTest(port=port):
                validate_native_console_artifact(run(port, self.temp / name), port)


class Wave2AssetTests(unittest.TestCase):
    """The shared generator must emit each target's native bitmap layout."""

    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')

    def generated(self, port, cam_y):
        from test_native_aot import pcode
        from native_aot import generate
        from make_native_8bit_assets import build, SKY_DEFAULT
        code, program, _ = generate(pcode(SOURCE, port), port,
                                    {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                    max_array_cells=64)
        return code, build(program.assets, SOURCE, port, SKY_DEFAULT, cam_y)

    def test_zx_uses_one_bit_tiles_and_attributes(self):
        code, assets = self.generated('zx', 48)
        self.assertIn('MACO_BG_TILE_BYTES 8', assets)
        self.assertTrue('maco_colattr_0' in assets or 'maco_meta_tile_pal' in assets)
        self.assertIn('maco_bg_palette', assets)
        self.assertNotIn('vm_step', code)

    def test_cpc_and_bbc_use_two_bit_planar_tiles(self):
        from make_native_8bit_assets import encode_tile
        grid = [[(x + y) & 3 for x in range(8)] for y in range(8)]
        self.assertEqual(encode_tile('cpc', grid), encode_tile('bbc', grid))
        for port, cam in (('cpc', 40), ('bbc', 48)):
            with self.subTest(port=port):
                _, assets = self.generated(port, cam)
                self.assertIn('MACO_BG_TILE_BYTES 16', assets)
                self.assertNotIn('maco_colattr_0', assets)

    def test_apple2_is_monochrome_hgr(self):
        _, assets = self.generated('apple2', 48)
        self.assertIn('MACO_BG_TILE_BYTES 8', assets)
        self.assertIn('maco_meta_tile', assets)
        self.assertNotIn('maco_col_0', assets)

    def test_vic20_uses_quarter_palette_sprites_and_runtime_columns(self):
        _, assets = self.generated('vic20', 64)
        self.assertIn('MACO_SPRITE_QUARTER_PALETTES', assets)
        self.assertIn('maco_meta_tile', assets)
        self.assertNotIn('maco_col_0', assets)

    def test_atari7800_uses_shared_four_colour_tiles(self):
        _, assets = self.generated('atari7800', 176)
        self.assertIn('MACO_BG_TILE_BYTES 16', assets)
        self.assertNotIn('maco_colattr_0', assets)


if __name__ == '__main__':
    unittest.main()
