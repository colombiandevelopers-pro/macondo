#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 3 PoC artifacts."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase3_ports import build_phase3_port  # noqa: E402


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


class Phase3EmulatorTests(unittest.TestCase):
    def test_pokemini_boots_when_bios_present(self):
        if not emulator_paths.available('pokemini'):
            self.skipTest('pokemini libretro core not installed')
        if not (emulator_paths.system_dir() / 'bios.min').is_file():
            self.skipTest('User-supplied Pokemon Mini BIOS (bios.min) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pm-', dir=ROOT / 'build') as tmp:
            rom = build_phase3_port('pokemini', Path(tmp) / 'pokemini_poc.min')
            ppm = _run_libretro_probe('pokemini', rom, frames=30)
            self.assertTrue(ppm.is_file())

    def test_x68000_boots_when_bios_present(self):
        if not emulator_paths.available('px68k'):
            self.skipTest('px68k libretro core not installed')
        keropi = emulator_paths.system_dir() / 'keropi'
        if not ((keropi / 'iplrom.dat').is_file() and (keropi / 'cgrom.dat').is_file()):
            self.skipTest('User-supplied X68000 BIOS (keropi/iplrom.dat + cgrom.dat) not present')
        with tempfile.TemporaryDirectory(prefix='maco-emu-x68k-', dir=ROOT / 'build') as tmp:
            xdf = build_phase3_port('x68000', Path(tmp) / 'x68000_poc.xdf')
            ppm = _run_libretro_probe('px68k', xdf, frames=45)
            self.assertTrue(ppm.is_file())

    def test_amiga_boots_when_bios_present(self):
        if not emulator_paths.available('puae'):
            self.skipTest('puae libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not any((sys_dir / f).is_file() for f in ('aros-rom.bin', 'kick31.rom', 'kick13.rom')):
            self.skipTest('Amiga Kickstart or AROS ROM not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-amiga-', dir=ROOT / 'build') as tmp:
            adf = build_phase3_port('amiga', Path(tmp) / 'amiga_poc.adf')
            ppm = _run_libretro_probe('puae', adf, frames=60)
            self.assertTrue(ppm.is_file())


if __name__ == '__main__':
    unittest.main()
