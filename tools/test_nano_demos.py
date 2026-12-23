# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the four Nano demo games on the Vectrex target."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import emulator_paths

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
DEMOS = ('nano_catch', 'vector_rocks', 'vcs_brick', 'intv_lander')
FREEINTV = emulator_paths.core_path('freeintv_libretro.dll')
INTV_SYSTEM = emulator_paths.system_dir()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Demos(unittest.TestCase):
    def test_each_demo_builds_a_vectrex_cartridge(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            for name in DEMOS:
                with self.subTest(demo=name):
                    source = ROOT / 'examples' / 'other' / name / 'main.maco'
                    output = Path(temporary) / f'{name}.vec'
                    result = subprocess.run(
                        [str(COMPILER), '--port', 'vectrex', str(source), str(output)],
                        cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    data = output.read_bytes()
                    self.assertEqual(data[:2], b'\x67\x20')
                    self.assertLessEqual(len(data), 0x8000)
                    self.assertIn(b'NANO VECTREX', data)

    def test_atari2600_builds_a_4k_cartridge(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            source = ROOT / 'examples' / 'other' / 'nano_catch' / 'main.maco'
            output = Path(temporary) / 'game.a26'
            result = subprocess.run(
                [str(COMPILER), '--port', 'atari2600', str(source), str(output)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = output.read_bytes()
            self.assertEqual(len(data), 0x1000)
            reset = data[0x0FFC] | (data[0x0FFD] << 8)
            self.assertNotEqual(reset, 0xFFFF)

    def test_intellivision_builds_a_boot_rom(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            source = ROOT / 'examples' / 'other' / 'nano_catch' / 'main.maco'
            output = Path(temporary) / 'game.int'
            result = subprocess.run(
                [str(COMPILER), '--port', 'intv', str(source), str(output)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = output.read_bytes()
            self.assertEqual(len(data), 0x1000)
            # BIDECLE 2 (program start): two big-endian words, low/high byte.
            start = (data[9] & 0xFF) | ((data[11] & 0xFF) << 8)
            self.assertTrue(0x5000 <= start < 0x5800)

    def test_all_four_demos_build_for_intellivision(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            for name in DEMOS:
                with self.subTest(demo=name):
                    source = ROOT / 'examples' / 'other' / name / 'main.maco'
                    output = Path(temporary) / f'{name}.int'
                    result = subprocess.run(
                        [str(COMPILER), '--port', 'intv', str(source), str(output)],
                        cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(output.stat().st_size, 0x1000)

    def test_two_entity_demos_build_for_atari2600(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            for name in ('nano_catch', 'vcs_brick', 'intv_lander'):
                with self.subTest(demo=name):
                    source = ROOT / 'examples' / 'other' / name / 'main.maco'
                    output = Path(temporary) / f'{name}.a26'
                    result = subprocess.run(
                        [str(COMPILER), '--port', 'atari2600', str(source), str(output)],
                        cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertEqual(output.stat().st_size, 0x1000)

    def test_gamecom_and_vsmile_build_cartridges(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            source = ROOT / 'examples' / 'other' / 'nano_catch' / 'main.maco'
            for port, size in (('gamecom', 0x8000), ('vsmile', 0x20000)):
                with self.subTest(port=port):
                    output = Path(temporary) / f'catch_{port}.bin'
                    result = subprocess.run(
                        [str(COMPILER), '--port', port, str(source), str(output)],
                        cwd=ROOT, capture_output=True, text=True)
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    data = output.read_bytes()
                    self.assertEqual(len(data), size)
                    if port == 'gamecom':
                        self.assertEqual(data[5:14], b'TigerDMGC')

    def test_vector_rocks_builds_for_atari2600(self):
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            source = ROOT / 'examples' / 'other' / 'vector_rocks' / 'main.maco'
            output = Path(temporary) / 'vector_rocks.a26'
            result = subprocess.run(
                [str(COMPILER), '--port', 'atari2600', str(source), str(output)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(output.stat().st_size, 0x1000)

    @unittest.skipUnless(
        FREEINTV.is_file() and (INTV_SYSTEM / 'exec.bin').is_file()
        and (INTV_SYSTEM / 'grom.bin').is_file(),
        'freeintv and its EXEC/GROM files are not installed')
    def test_vector_rocks_runs_and_scores_on_intellivision(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        import run_libretro_frame as probe
        with tempfile.TemporaryDirectory(prefix='maco-nano-') as temporary:
            temporary = Path(temporary)
            source = ROOT / 'examples' / 'other' / 'vector_rocks' / 'main.maco'
            rom = temporary / 'vector_rocks.int'
            result = subprocess.run(
                [str(COMPILER), '--port', 'intv', str(source), str(rom)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            ram = temporary / 'ram.bin'
            probe.run(str(FREEINTV), str(rom), 700, temporary / 'screen.ppm',
                      str(INTV_SYSTEM), False,
                      ['B:60-65', 'B:120-125', 'B:220-225', 'B:350-355',
                       'B:500-505'], str(ram))
            data = ram.read_bytes()
            # V_VARS lives at $0320; the libretro RAM view stores each word
            # as a 32-bit int (the probe reads 0x10000 words).
            score = int.from_bytes(data[0x320 * 4:0x320 * 4 + 4], 'little') & 0xFFFF
            self.assertGreaterEqual(score, 1)


if __name__ == '__main__':
    unittest.main(verbosity=2)
