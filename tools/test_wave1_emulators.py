# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Optional headless emulator probes for the Wave-1 ports.

The libretro cores are installed in RetroArch by ``tools/fetch_console_emulators.py``.
The system ROMs/BIOS files are not distributed with the project; the test skips a
target when its core or firmware image is absent. When a firmware image is
provided, the probe runs the compiled ROM for a few hundred frames and checks
that the core produced non-black pixels.
"""
import subprocess
import sys
import unittest
from pathlib import Path

import emulator_paths
from test_wave1_ports import COMPILER, run as build_rom

ROOT = Path(__file__).resolve().parent.parent
CORES = emulator_paths.cores_dir()
SYSTEM = emulator_paths.system_dir()
RUNNER = ROOT / 'tools/run_libretro_frame.py'

# target: (core, output suffix, frames, candidate firmware paths)
TARGETS = {
    'c64': ('frodo_libretro.dll', 'prg', 300, []),
    'atari8': ('atari800_libretro.dll', 'xex', 300, []),
    'atari5200': ('atari800_libretro.dll', 'a52', 300, []),
    'lynx': ('mednafen_lynx_libretro.dll', 'lnx', 180, ['lynxboot.img']),
    'wswan': ('mednafen_wswan_libretro.dll', 'ws', 180, []),
    'msx': ('bluemsx_libretro.dll', 'rom', 120,
            ['Machines/MSX - C-BIOS/cbios_main_msx1.rom', 'MSX.ROM', 'msx/MSX.ROM', 'msx/msx.rom']),
}


class Wave1EmulatorTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')

    def firmware(self, target):
        core, _suffix, _frames, candidates = TARGETS[target]
        if not (CORES / core).is_file():
            return None
        if not candidates:
            return True                 # core provides its own replacement OS
        for candidate in candidates:
            path = SYSTEM / candidate
            if path.is_file():
                return path
        return None

    def test_ports_boot_to_non_black_frames(self):
        tested = 0
        for target, (core, suffix, frames, _candidates) in TARGETS.items():
            with self.subTest(port=target):
                if not (CORES / core).is_file():
                    continue
                if self.firmware(target) is None:
                    continue
                tested += 1
                with __import__('tempfile').TemporaryDirectory(prefix='maco-emu-') as temp:
                    temp = Path(temp)
                    rom = temp / ('game.' + suffix)
                    build_rom(target, rom)
                    output = temp / 'frame.ppm'
                    result = subprocess.run(
                        [sys.executable, str(RUNNER), str(CORES / core), str(rom), str(output),
                         '--frames', str(frames), '--system-dir', str(SYSTEM)],
                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                    if result.returncode:
                        raise AssertionError(result.stdout + result.stderr)
                    self.assertTrue(output.is_file())
                    marker = 'non-black pixels '
                    line = next((text for text in reversed(result.stdout.splitlines()) if marker in text), '')
                    nonblack = int(line.split(marker, 1)[1]) if marker in line else 0
                    self.assertGreater(nonblack, 100, f'{target}: emulator frame is blank\n{result.stdout}')
                    print(f'{target}: {line}', file=sys.stderr)
        if not tested:
            self.skipTest(f'no Wave-1 core/firmware pair is installed in {CORES}')


if __name__ == '__main__':
    unittest.main()

