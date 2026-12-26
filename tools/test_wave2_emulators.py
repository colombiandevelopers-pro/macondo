# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Optional headless emulator probes for the Wave-2 ports.

The libretro cores are installed in RetroArch by ``tools/fetch_console_emulators.py``.
This probe uses cores that provide their own replacement BIOS/boot path and checks
that the first few hundred frames are not uniformly black. It is a boot/render
smoke test, not gameplay or physical-hardware certification.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import emulator_paths
from test_wave2_ports import COMPILER, run as build_image

ROOT = Path(__file__).resolve().parent.parent
CORES = emulator_paths.cores_dir()
SYSTEM = emulator_paths.system_dir()
RUNNER = ROOT / 'tools/run_libretro_frame.py'

# target: (core, output suffix, frames, minimum non-black pixels, extra args)
TARGETS = {
    'cpc': ('cap32_libretro.dll', 'dsk', 420, 100, ('--core-option', 'cap32_autorun=enabled')),
    'apple2': ('applewin_libretro.dll', 'dsk', 300, 100, ()),
    'bbc': ('b2_libretro.dll', 'ssd', 600, 100, ()),
    'atari7800': ('prosystem_libretro.dll', 'a78', 180, 10, ()),
}


class Wave2EmulatorTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')

    def test_ports_boot_to_non_black_frames(self):
        tested = 0
        for target, (core, suffix, frames, minimum, extra_args) in TARGETS.items():
            with self.subTest(port=target):
                core_path = CORES / core
                if not core_path.is_file():
                    continue
                tested += 1
                with tempfile.TemporaryDirectory(prefix='maco-wave2-emu-') as temp:
                    temp = Path(temp)
                    image = temp / ('game.' + suffix)
                    build_image(target, image)
                    output = temp / 'frame.ppm'
                    result = subprocess.run(
                        [sys.executable, str(RUNNER), str(core_path), str(image), str(output),
                         '--frames', str(frames), '--system-dir', str(SYSTEM), *extra_args],
                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                    if result.returncode:
                        raise AssertionError(result.stdout + result.stderr)
                    self.assertTrue(output.is_file(), target)
                    marker = 'non-black pixels '
                    line = next((text for text in reversed(result.stdout.splitlines()) if marker in text), '')
                    nonblack = int(line.split(marker, 1)[1]) if marker in line else 0
                    self.assertGreater(nonblack, minimum,
                                       f'{target}: emulator frame is blank\n{result.stdout}')
                    print(f'{target}: {line}', file=sys.stderr)
        if not tested:
            self.skipTest(f'no Wave-2 libretro core is installed in {CORES}')


if __name__ == '__main__':
    unittest.main()
