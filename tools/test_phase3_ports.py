#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression and PoC build tests for Phase 3 (Wave 3) experimental ports."""
import hashlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, parse_pcode  # noqa: E402
from build_phase3_ports import (PHASE3_PORTS, _coco_toolchain_paths,
                                _pokemini_toolchain_paths, _ps3dk_root)  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _m68k_compiler_available() -> bool:
    import emulator_paths
    cc = emulator_paths.config_path('console_m68k_cc')
    if cc and cc.is_file():
        return True
    if sys.platform == 'win32':
        sgdk = emulator_paths.config_path('sgdk', default='.toolchain/sgdk/SGDK-master')
        return (sgdk / 'bin/gcc.exe').is_file()
    return shutil.which('m68k-elf-gcc') is not None


def _coco_toolchain_available() -> bool:
    return _coco_toolchain_paths() is not None


def _pokemini_toolchain_available() -> bool:
    return _pokemini_toolchain_paths() is not None


def _ps3_toolchain_available() -> bool:
    return _ps3dk_root() is not None


def _compile_pcode(port: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p3-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(out)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase3PortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['pokemini'], 59)
        self.assertEqual(PORT_IDS['coco'], 60)
        self.assertEqual(PORT_IDS['x68000'], 61)
        self.assertEqual(PORT_IDS['amiga'], 62)
        self.assertEqual(PORT_IDS['ps3'], 63)

    def test_pcode_records_each_phase3_target(self):
        for port in PHASE3_PORTS:
            program = parse_pcode(_compile_pcode(port))
            self.assertEqual(program.port, PORT_IDS[port], port)

    def test_build_port_and_headers_for_all_phase3_targets(self):
        exts = {'pokemini': '.min', 'coco': '.ccc', 'x68000': '.xdf', 'amiga': '.adf', 'ps3': '.self'}
        with tempfile.TemporaryDirectory(prefix='maco-p3-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = tmp_dir / 'dummy.pcode'
            for port, ext in exts.items():
                if port in ('amiga', 'x68000') and not _m68k_compiler_available():
                    continue
                if port == 'coco' and not _coco_toolchain_available():
                    continue
                if port == 'pokemini' and not _pokemini_toolchain_available():
                    continue
                if port == 'ps3' and not _ps3_toolchain_available():
                    continue
                pcode.write_bytes(_compile_pcode(port))
                out = tmp_dir / f'{port}_poc{ext}'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     port, str(SOURCE), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                self.assertTrue(out.is_file(), port)
                data = out.read_bytes()
                if port == 'pokemini':
                    self.assertEqual(len(data), 65536)
                    self.assertEqual(data[0x2100:0x2102], b'MN')
                    self.assertEqual(data[0x21A4:0x21AC], b'NINTENDO')
                    self.assertEqual(data[0x21AC:0x21B0], b'MC64')
                    self.assertEqual(data[0x21B0:0x21BC], b'MACONDO AOT ')
                    self.assertIn(b'PLATFORM 8BIT', data)
                elif port == 'coco':
                    self.assertEqual(len(data), 32768)
                    self.assertEqual(data[:14], bytes.fromhex('10ce7f001a508647b7ff90b7ffd9'))
                    self.assertIn(b'PLATFORM 8BIT', data)
                elif port == 'x68000':
                    self.assertEqual(len(data), 1261568)
                elif port == 'amiga':
                    self.assertEqual(len(data), 901120)
                    self.assertEqual(data[:4], b'DOS\x00')
                elif port == 'ps3':
                    self.assertEqual(data[:4], b'SCE\x00')
                    self.assertGreater(len(data), 4096)

    def test_amiga_builds_three_distinct_native_examples(self):
        if not _m68k_compiler_available():
            self.skipTest('68000 compiler not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p3-amiga-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                subprocess.run([str(COMPILER), '--port', 'amiga', str(example), str(pcode)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                out = tmp_dir / f'{example.parent.name}.adf'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'amiga', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 901120)
                self.assertEqual(data[:4], b'DOS\x00')
                self.assertIn(marker, data)
                self.assertGreater(sum(1 for b in data[1024:] if b), 1000)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_x68000_builds_three_distinct_native_examples(self):
        if not _m68k_compiler_available():
            self.skipTest('68000 compiler not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p3-x68-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                subprocess.run([str(COMPILER), '--port', 'x68000', str(example), str(pcode)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                out = tmp_dir / f'{example.parent.name}.xdf'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'x68000', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 1261568)
                self.assertEqual(data[0], 0x60)
                self.assertIn(marker, data)
                self.assertGreater(sum(1 for b in data[1024:] if b), 1000)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_coco_builds_three_distinct_native_examples(self):
        if not _coco_toolchain_available():
            self.skipTest('CMOC/LWTOOLS CoCo toolchain not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACO TEST')
        with tempfile.TemporaryDirectory(prefix='maco-p3-coco-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                subprocess.run([str(COMPILER), '--port', 'coco', str(example), str(pcode)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                out = tmp_dir / f'{example.parent.name}.ccc'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'coco', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 32768)
                self.assertEqual(data[:14], bytes.fromhex('10ce7f001a508647b7ff90b7ffd9'))
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_pokemini_builds_three_distinct_native_examples(self):
        if not _pokemini_toolchain_available():
            self.skipTest('TASKING C88/S1C88 c88tools toolchain not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACO TEST')
        with tempfile.TemporaryDirectory(prefix='maco-p3-pm-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                subprocess.run([str(COMPILER), '--port', 'pokemini', str(example), str(pcode)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                out = tmp_dir / f'{example.parent.name}.min'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'pokemini', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 65536)
                self.assertEqual(data[0x2100:0x2102], b'MN')
                self.assertEqual(data[0x21A4:0x21AC], b'NINTENDO')
                self.assertEqual(data[0x21AC:0x21B0], b'MC64')
                self.assertEqual(data[0x21B0:0x21BC], b'MACONDO AOT ')
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_ps3_builds_three_distinct_native_examples(self):
        if not _ps3_toolchain_available():
            self.skipTest('PS3DK toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-p3-ps3-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example in EXAMPLES:
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                subprocess.run([str(COMPILER), '--port', 'ps3', str(example), str(pcode)],
                               cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
                out = tmp_dir / f'{example.parent.name}.pkg'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'ps3', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(data[:4], b'\x7fPKG')
                self.assertGreater(len(data), 4096)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_ide_lists_all_phase3_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {'pokemini': '.min', 'coco': '.ccc', 'x68000': '.xdf', 'amiga': '.adf', 'ps3': '.pkg'}
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('(experimental)', port_label(port))


if __name__ == '__main__':
    unittest.main()
