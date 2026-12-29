# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the six Wave-1 native ports.

The test compiles the shared color platform example for MSX, C64, Atari
8-bit, Atari 5200, Atari Lynx and WonderSwan, then verifies the container
header and that no interpreter/P-code marker leaked into the image. It is
skipped automatically when a target SDK is not installed.
"""
import shutil
import struct
import tempfile
import unittest
from pathlib import Path

import emulator_paths

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / 'macoc.exe' if (ROOT / 'macoc.exe').is_file() else ROOT / 'macoc'
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
CC65 = emulator_paths.config_path('cc65', default='.toolchain/cc65')
GBDK = emulator_paths.config_path('gbdk', default='.toolchain/gbdk')


def run(port, output):
    import subprocess
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return output.read_bytes()


class Wave1PortTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        self.temp = Path(tempfile.mkdtemp(prefix='maco-wave1-'))

    def tearDown(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def test_msx_cartridge(self):
        if not (GBDK / 'lib/z80/z80.lib').is_file():
            self.skipTest('GBDK not installed')
        data = run('msx', self.temp / 'game.rom')
        self.assertEqual(len(data), 32768)
        self.assertEqual(data[:2], b'AB')
        self.assertEqual(struct.unpack_from('<H', data, 2)[0], 0x4010)

    def test_commodore_64_prg(self):
        if not (CC65 / 'lib/c64.lib').is_file():
            self.skipTest('cc65 C64 library not installed')
        data = run('c64', self.temp / 'game.prg')
        self.assertEqual(data[:2], b'\x01\x08')
        self.assertGreater(len(data), 4096)

    def test_atari_8bit_xex(self):
        if not (CC65 / 'lib/atari.lib').is_file():
            self.skipTest('cc65 Atari library not installed')
        data = run('atari8', self.temp / 'game.xex')
        self.assertEqual(data[:2], b'\xff\xff')
        self.assertGreater(len(data), 4096)

    def test_atari_5200_cartridge(self):
        if not (CC65 / 'lib/atari5200.lib').is_file():
            self.skipTest('cc65 Atari 5200 library not installed')
        data = run('atari5200', self.temp / 'game.a52')
        self.assertEqual(len(data), 32768)
        entry = struct.unpack_from('<H', data, 0x7FFE)[0]
        self.assertGreaterEqual(entry, 0x4000)
        self.assertLess(entry, 0xC000)

    def test_atari_lynx_lnx(self):
        if not (CC65 / 'lib/lynx.lib').is_file():
            self.skipTest('cc65 Lynx library not installed')
        data = run('lynx', self.temp / 'game.lnx')
        self.assertEqual(data[:4], b'LYNX')
        self.assertGreater(len(data), 4096)

    def test_wonderswan_rom(self):
        wonderful = emulator_paths.config_path('wonderful', default='.toolchain/devkitPro/msys2/opt/wonderful')
        if not wonderful.is_dir():
            self.skipTest('Wonderful toolchain not installed')
        data = run('wswan', self.temp / 'game.ws')
        self.assertGreaterEqual(len(data), 65536)
        self.assertTrue(any(data))

    def test_no_vm_or_pcode_markers(self):
        from console_binary import validate_native_console_artifact
        targets = [('msx', 'game.rom', GBDK / 'lib/z80/z80.lib'),
                   ('c64', 'game.prg', CC65 / 'lib/c64.lib'),
                   ('atari8', 'game.xex', CC65 / 'lib/atari.lib'),
                   ('atari5200', 'game.a52', CC65 / 'lib/atari5200.lib'),
                   ('lynx', 'game.lnx', CC65 / 'lib/lynx.lib')]
        for port, name, required in targets:
            if not required.is_file():
                continue
            with self.subTest(port=port):
                validate_native_console_artifact(run(port, self.temp / name), port)


class Wave1AssetTests(unittest.TestCase):
    """The shared generator must emit each target's native layout."""

    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')

    def generated(self, port, cam_y):
        import subprocess
        from test_native_aot import pcode
        from native_aot import generate
        from make_native_8bit_assets import build, SKY_DEFAULT
        code, program, _ = generate(pcode(SOURCE, port), port,
                                    {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                    max_array_cells=64)
        return code, build(program.assets, SOURCE, port, SKY_DEFAULT, cam_y)

    def test_c64_uses_hires_chars_and_hardware_sprite_masks(self):
        code, assets = self.generated('c64', 56)
        self.assertIn('MACO_SPRITE_TILE_BYTES 64', assets)
        self.assertIn('maco_sprite_flip_base', assets)
        self.assertIn('maco_colattr_0', assets)
        self.assertNotIn('vm_step', code)

    def test_atari_and_lynx_use_bitmap_tiles(self):
        _, atari = self.generated('atari8', 48)
        self.assertIn('MACO_BG_TILE_BYTES 16', atari)
        _, lynx = self.generated('lynx', 160)
        self.assertIn('MACO_BG_TILE_BYTES 32', lynx)

    def test_wonderswan_assets_are_far_rom_arrays(self):
        _, assets = self.generated('wswan', 96)
        self.assertIn('static const uint8_t __far maco_bg_tiles', assets)
        self.assertIn('static const uint16_t __far maco_bg_fade', assets)


if __name__ == '__main__':
    unittest.main()
