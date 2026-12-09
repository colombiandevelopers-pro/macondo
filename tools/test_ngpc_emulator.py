# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Optional headless Neo Geo Pocket Color probe.

The mednafen_ngp libretro core does not need a BIOS image.  The probe builds the
shared platform example, boots past the title screen and checks that the core
produces a non-blank frame.  It is skipped when the core or compiler is absent.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402
from test_wave1_ports import COMPILER, run as build_rom  # noqa: E402

CORE = emulator_paths.core_path('mednafen_ngp_libretro.dll')
SYSTEM = emulator_paths.system_dir()
RUNNER = ROOT / 'tools/run_libretro_frame.py'


class NgpcEmulatorTests(unittest.TestCase):
    def test_boots_past_the_title_screen(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if not CORE.is_file():
            self.skipTest(f'mednafen_ngp core not installed in {CORE.parent}')
        with tempfile.TemporaryDirectory(prefix='maco-ngpc-emu-') as temporary:
            temporary = Path(temporary)
            rom = temporary / 'game.ngc'
            build_rom('ngpc', rom)
            output = temporary / 'frame.ppm'
            audio = temporary / 'audio.wav'
            result = subprocess.run(
                [sys.executable, str(RUNNER), str(CORE), str(rom), str(output),
                 '--frames', '140', '--press', 'START:40-60', '--system-dir', str(SYSTEM),
                 '--audio-wav', str(audio)],
                cwd=ROOT, capture_output=True, text=True, errors='replace')
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            self.assertTrue(output.is_file())
            self.assertTrue(audio.is_file())
            line = next((text for text in reversed(result.stdout.splitlines())
                         if 'non-black pixels ' in text), '')
            nonblack = int(line.split('non-black pixels ', 1)[1]) if line else 0
            self.assertGreater(nonblack, 1000, result.stdout)
            line = next((text for text in reversed(result.stdout.splitlines())
                         if 'audio peak ' in text), '')
            peak = int(line.split('audio peak ', 1)[1]) if line else 0
            self.assertGreater(peak, 100, result.stdout)


if __name__ == '__main__':
    unittest.main()
