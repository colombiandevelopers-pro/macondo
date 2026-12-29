#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Save persistence across two boots for native ports with a file system.

examples/test/console_save_smoke increments a saved counter: the MCS3 packet
written by src/ports/common/save.c must hold 1 after the first boot and 2
after the second. Each test skips when its SDK, core or legal BIOS/firmware is
missing, and restores the emulator's storage when it finishes.
"""
import hashlib
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/test/console_save_smoke/main.maco'
RUNNER = ROOT / 'tools/run_libretro_frame.py'


def save_id(source: Path = SOURCE) -> int:
    """MACONDO_SAVE_ID used by the native builders: SHA-256 of the source path."""
    namespace = source.resolve().relative_to(ROOT).as_posix()
    return int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')


def packet_values(data: bytes, offset: int = 0) -> list[int]:
    length = struct.unpack_from('<H', data, offset + 8)[0]
    values, pos = [], offset + 12
    while pos + 6 <= offset + length:
        _key, _kind, size = struct.unpack_from('<IBB', data, pos)
        if size == 4:
            values.append(struct.unpack_from('<i', data, pos + 6)[0])
        pos += 6 + size
    return values


def image_packets(image: bytes, ident: int) -> list[list[int]]:
    """MCS3 packets for one game in a FAT disk image (file data is cluster aligned)."""
    needle = b'MCS3' + struct.pack('<I', ident)
    found, pos = [], image.find(needle)
    while pos >= 0:
        if pos % 512 == 0:
            found.append(packet_values(image, pos))
        pos = image.find(needle, pos + 1)
    return found


def run_core(core: str, rom: Path, ppm: Path, frames: int, *extra: str) -> None:
    command = [sys.executable, str(RUNNER), str(emulator_paths.core_path(core)), str(rom), str(ppm),
               '--frames', str(frames), '--system-dir', str(emulator_paths.system_dir()), *extra]
    # RPCS3 can abort once while warming a fresh content hash; the retry runs normally.
    for _attempt in range(2 if core == 'rpcs3' else 1):
        result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, errors='replace')
        if result.returncode == 0:
            return
    raise AssertionError(f'{core} run failed: {result.stdout[-800:]}{result.stderr[-800:]}')


def build(port: str, output: Path) -> Path:
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout[-3000:] + result.stderr[-3000:])
    return output


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class ConsoleSavePersistence(unittest.TestCase):
    def test_nds_save_persists_on_the_dldi_sd_card(self):
        if not emulator_paths.config_path('calico', default='.toolchain/devkitPro/calico').is_dir():
            self.skipTest('devkitPro calico/libnds not installed')
        if not emulator_paths.available('melondsds'):
            self.skipTest('melonDS DS libretro core not installed')
        folder = emulator_paths.system_dir() / 'melonDS DS'
        card = folder / 'dldi_sd_card.bin'
        if not card.is_file() or not (folder / 'bios9.bin').is_file():
            self.skipTest('melonDS DS SD image or BIOS missing')
        with tempfile.TemporaryDirectory(prefix='maco-save-nds-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            backups = []
            for item in (card, card.with_name(card.name + '.idx')):
                if item.is_file():
                    backups.append((item, tmp_dir / item.name))
                    shutil.copy2(item, tmp_dir / item.name)
            try:
                rom = build('nds', tmp_dir / 'save.nds')
                for expected in (1, 2):
                    run_core('melondsds', rom, tmp_dir / f'boot{expected}.ppm', 300)
                    self.assertIn([expected], image_packets(card.read_bytes(), save_id()))
            finally:
                for item, copy in backups:
                    shutil.copy2(copy, item)

    def test_ps3_save_persists_in_dev_hdd0_game_folder(self):
        from build_phase3_ports import _ps3dk_root
        if _ps3dk_root() is None:
            self.skipTest('PS3DK toolchain not installed')
        if not emulator_paths.available('rpcs3'):
            self.skipTest('rpcs3 libretro core not installed')
        hdd = emulator_paths.system_dir() / 'rpcs3/dev_hdd0'
        if not (emulator_paths.system_dir() / 'rpcs3/dev_flash/sys/internal').is_dir():
            self.skipTest('PS3 firmware (legal local system/rpcs3/dev_flash) not installed')
        save = hdd / 'game/MACONDO00/USRDIR' / f'MC{save_id():08X}.SAV'
        with tempfile.TemporaryDirectory(prefix='maco-save-ps3-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            save.unlink(missing_ok=True)
            try:
                rom = build('ps3', tmp_dir / 'save.self')
                values = []
                for boot in (1, 2):
                    # RPCS3 compiles the PPU modules before the game runs. A
                    # retried run may boot the game twice, so only require
                    # the counter to start at 1 or more and grow per boot.
                    run_core('rpcs3', rom, tmp_dir / f'boot{boot}.ppm', 700,
                             '--wait-first-frame', '--frame-delay-ms', '16')
                    self.assertTrue(save.is_file(), f'{save} was not written')
                    values.append(packet_values(save.read_bytes()))
                self.assertEqual(len(values[0]), 1)
                self.assertGreaterEqual(values[0][0], 1)
                self.assertGreater(values[1][0], values[0][0])
            finally:
                save.unlink(missing_ok=True)
                for folder in (save.parent, save.parent.parent):
                    if folder.is_dir() and not any(folder.iterdir()):
                        folder.rmdir()


    def test_vb_save_persists_in_cartridge_sram(self):
        if not emulator_paths.available('mednafen_vb'):
            self.skipTest('mednafen_vb libretro core not installed')
        if not emulator_paths.config_path('v810_llvm', default='.toolchain/llvm-v810').is_dir():
            self.skipTest('llvm-v810 toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-save-vb-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            rom = build('vb', tmp_dir / 'save.vb')
            previous = None
            for expected in (1, 2):
                sram = tmp_dir / f'boot{expected}.srm'
                extra = ['--save-ram-dump', str(sram)]
                if previous:
                    extra += ['--save-ram-load', str(previous)]
                run_core('mednafen_vb', rom, tmp_dir / f'boot{expected}.ppm', 240, *extra)
                # 8-bit cartridge RAM: one byte per even address.
                data = sram.read_bytes()[0::2]
                self.assertEqual(data[:4], b'MCV1')
                self.assertEqual(struct.unpack_from('<I', data, 4)[0], save_id())
                self.assertEqual(struct.unpack_from('<i', data, 12)[0], expected)
                previous = sram

    def test_x68000_save_persists_in_system_sram(self):
        if not emulator_paths.available('px68k'):
            self.skipTest('px68k libretro core not installed')
        sram = emulator_paths.system_dir() / 'keropi/sram.dat'
        if not sram.is_file():
            self.skipTest('px68k keropi/sram.dat (with the legal IPL ROMs) not present')
        with tempfile.TemporaryDirectory(prefix='maco-save-x68-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            backup = tmp_dir / 'sram.dat'
            shutil.copy2(sram, backup)
            try:
                rom = build('x68000', tmp_dir / 'save.xdf')
                for expected in (1, 2):
                    run_core('px68k', rom, tmp_dir / f'boot{expected}.ppm', 900)
                    data = sram.read_bytes()
                    self.assertEqual(data[:8], backup.read_bytes()[:8], 'system settings changed')
                    self.assertEqual(data[0x3800:0x3804], b'MCS3')
                    self.assertEqual(packet_values(data, 0x3800), [expected])
            finally:
                shutil.copy2(backup, sram)

    def test_3do_save_persists_in_nvram(self):
        if not emulator_paths.available('opera'):
            self.skipTest('opera libretro core not installed')
        if not emulator_paths.config_path('3do_devkit', default='.toolchain/3do-devkit').is_dir():
            self.skipTest('3do-devkit not installed')
        with tempfile.TemporaryDirectory(prefix='maco-save-3do-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            rom = build('3do', tmp_dir / 'macondo_save_test.iso')
            # Opera keeps one NVRAM image per game, named after the disc.
            nvram = emulator_paths.system_dir() / 'opera/per_game/macondo_save_test.0.srm'
            nvram.unlink(missing_ok=True)
            needle = b'MCV1' + struct.pack('<I', save_id())
            try:
                for expected in (1, 2):
                    run_core('opera', rom, tmp_dir / f'boot{expected}.ppm', 1600)
                    self.assertTrue(nvram.is_file(), f'{nvram} was not written')
                    data = nvram.read_bytes()
                    pos = data.find(needle)
                    self.assertGreaterEqual(pos, 0, 'no MCV1 file in NVRAM')
                    self.assertEqual(struct.unpack_from('<i', data, pos + 12)[0], expected)
            finally:
                nvram.unlink(missing_ok=True)


if __name__ == '__main__':
    unittest.main()
