#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 5 PoC ROMs/CDs.

Follows Section 6 of documentation/ports que faltan.txt:
platforms requiring copyrighted BIOS/system ROMs skip cleanly with a clear
message when the user-supplied BIOS file is not present in RetroArch system/.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase5_ports import build_phase5_port  # noqa: E402


def _has_any_bios(*candidates: str) -> bool:
    sys_dir = emulator_paths.system_dir()
    return any((sys_dir / name).is_file() for name in candidates)


def _run_libretro_probe(core_name: str, rom_path: Path, frames: int = 30) -> Path:
    ppm_path = rom_path.with_suffix('.ppm')
    core_dll = emulator_paths.core_path(core_name)
    subprocess.run(
        [sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
         '--frames', str(frames),
         '--system-dir', str(emulator_paths.system_dir()),
         str(core_dll), str(rom_path), str(ppm_path)],
        cwd=ROOT, check=True,
    )
    return ppm_path


class Phase5EmulatorTests(unittest.TestCase):
    def test_pcfx_boots_when_bios_present(self):
        if not emulator_paths.available('mednafen_pcfx'):
            self.skipTest('mednafen_pcfx libretro core not installed')
        if not _has_any_bios('pcfx.rom'):
            self.skipTest('User-supplied PC-FX BIOS (pcfx.rom) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pcfx-', dir=ROOT / 'build') as tmp:
            cue = build_phase5_port('pcfx', Path(tmp) / 'pcfx_poc.cue')
            ppm = _run_libretro_probe('mednafen_pcfx', cue)
            self.assertTrue(ppm.is_file())

    def test_3do_boots_when_bios_present(self):
        if not emulator_paths.available('opera'):
            self.skipTest('opera libretro core not installed')
        if not _has_any_bios('panafz10.bin', 'panafz1.bin', 'goldstar.bin', 'sanyotry.bin'):
            self.skipTest('User-supplied 3DO BIOS (e.g. panafz10.bin) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-3do-', dir=ROOT / 'build') as tmp:
            iso = build_phase5_port('3do', Path(tmp) / '3do_poc.iso')
            ppm = _run_libretro_probe('opera', iso)
            self.assertTrue(ppm.is_file())

    def test_channelf_boots_when_bios_present(self):
        if not emulator_paths.available('freechaf'):
            self.skipTest('freechaf libretro core not installed')
        if not _has_any_bios('sl31253.bin', 'sl31254.bin', 'sl90025.bin'):
            self.skipTest('User-supplied Channel F BIOS (sl31253.bin/sl31254.bin) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-channelf-', dir=ROOT / 'build') as tmp:
            rom = build_phase5_port('channelf', Path(tmp) / 'channelf_poc.bin')
            ppm = _run_libretro_probe('freechaf', rom)
            self.assertTrue(ppm.is_file())

    def test_odyssey2_boots_when_bios_present(self):
        if not emulator_paths.available('o2em'):
            self.skipTest('o2em libretro core not installed')
        if not _has_any_bios('o2rom.bin', 'g7400.bin', 'c52.bin'):
            self.skipTest('User-supplied Odyssey 2 BIOS (o2rom.bin) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-o2-', dir=ROOT / 'build') as tmp:
            rom = build_phase5_port('odyssey2', Path(tmp) / 'odyssey2_poc.bin')
            ppm = _run_libretro_probe('o2em', rom)
            self.assertTrue(ppm.is_file())


if __name__ == '__main__':
    unittest.main()
