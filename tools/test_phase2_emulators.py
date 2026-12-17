#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 2 ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase2_ports import build_phase2_port  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'


class Phase2EmulatorTests(unittest.TestCase):
    @unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
    def test_virtual_boy_boots_in_mednafen_vb(self):
        if not emulator_paths.available('mednafen_vb'):
            self.skipTest('mednafen_vb libretro core not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-vb-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = tmp_dir / 'vb.pcode'
            subprocess.run([str(COMPILER), '--port', 'vb', str(SOURCE), str(pcode)],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            vb_rom = build_phase2_port('vb', SOURCE, pcode.read_bytes(), tmp_dir / 'vb_poc.vb')
            ppm = tmp_dir / 'vb_poc.ppm'
            subprocess.run(
                [sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
                 '--frames', '30',
                 '--system-dir', str(emulator_paths.system_dir()),
                 str(emulator_paths.core_path('mednafen_vb')), str(vb_rom), str(ppm)],
                cwd=ROOT, check=True,
            )
            self.assertTrue(ppm.is_file())


if __name__ == '__main__':
    unittest.main()
