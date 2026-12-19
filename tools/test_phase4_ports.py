#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression, native AOT and PoC build tests for Phase 4 ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, parse_pcode  # noqa: E402
from build_phase4_ports import (  # noqa: E402
    PHASE4_PORTS, _cdi_master_path, _cdi_sdk_path, _xbox360_ready,
)

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _compile_pcode(port: str, source: Path = SOURCE) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p4-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(out)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase4PortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['xbox360'], 55)
        self.assertEqual(PORT_IDS['pc88'], 56)
        self.assertEqual(PORT_IDS['fmtowns'], 57)
        self.assertEqual(PORT_IDS['cdi'], 58)

    def test_pcode_records_each_phase4_target(self):
        for port in PHASE4_PORTS:
            program = parse_pcode(_compile_pcode(port))
            self.assertEqual(program.port, PORT_IDS[port], port)

    def test_build_port_and_headers_for_all_phase4_targets(self):
        exts = {'xbox360': '.xex', 'pc88': '.d88', 'fmtowns': '.iso', 'cdi': '.cue'}
        xbox_ready = _xbox360_ready()
        with tempfile.TemporaryDirectory(prefix='maco-p4-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = tmp_dir / 'dummy.pcode'
            for port, ext in exts.items():
                if port == 'xbox360' and not xbox_ready:
                    continue
                pcode.write_bytes(_compile_pcode(port))
                out = tmp_dir / f'{port}_poc{ext}'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     port, str(SOURCE), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                self.assertTrue(out.is_file(), port)
                if port == 'xbox360':
                    data = out.read_bytes()
                    self.assertEqual(data[:4], b'XEX2')
                    self.assertGreater(len(data), 100_000)
                elif port == 'pc88':
                    self.assertEqual(out.stat().st_size, 348848)
                elif port == 'fmtowns':
                    data = out.read_bytes()
                    self.assertEqual(data[:4], b'IPL4')
                    self.assertEqual(data[16 * 2048:16 * 2048 + 6], b'\x01CD001')
                    self.assertIn(b'PAYLOAD.BIN', data[18 * 2048:19 * 2048])
                elif port == 'cdi':
                    bin_file = out.with_suffix('.bin')
                    self.assertTrue(bin_file.is_file())
                    data = bin_file.read_bytes()
                    self.assertEqual(data[:12], b'\x00' + b'\xFF' * 10 + b'\x00')
                    pvd_off = 16 * 2352 + 24
                    self.assertEqual(data[pvd_off:pvd_off + 6], b'\x01CD-I ')

    def test_xbox360_builds_three_distinct_native_examples(self):
        import hashlib
        if not _xbox360_ready():
            self.skipTest('xsdk Xbox 360 toolchain/Docker image not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p4-xbox-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('xbox360', example))
                out = tmp_dir / f'{example.parent.name}.xex'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'xbox360', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(data[:4], b'XEX2')
                self.assertGreater(len(data), 100_000)
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_fmtowns_builds_three_distinct_native_examples(self):
        import hashlib
        with tempfile.TemporaryDirectory(prefix='maco-p4-towns-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example in EXAMPLES:
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('fmtowns', example))
                out = tmp_dir / f'{example.parent.name}.iso'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'fmtowns', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(data[:4], b'IPL4')
                self.assertEqual(data[16 * 2048:16 * 2048 + 6], b'\x01CD001')
                self.assertIn(b'PAYLOAD.BIN', data[18 * 2048:19 * 2048])
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_pc88_builds_three_distinct_native_examples(self):
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p4-pc88-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('pc88', example))
                out = tmp_dir / f'{example.parent.name}.d88'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'pc88', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 348848)
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_cdi_builds_three_distinct_native_examples(self):
        import hashlib
        if _cdi_sdk_path() is None:
            self.skipTest('CD-i SDK (TwBurn cdi-sdk) not installed in .toolchain/cdi-sdk')
        if _cdi_master_path() is None:
            self.skipTest('native CD-i master (tools/cdi-native-master/cdi_master.py) not installed')
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p4-cdi-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('cdi', example))
                out = tmp_dir / f'{example.parent.name}.cue'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'cdi', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                self.assertTrue(out.is_file())
                bin_file = out.with_suffix('.bin')
                self.assertTrue(bin_file.is_file())
                data = bin_file.read_bytes()
                self.assertGreater(len(data), 1_000_000)
                self.assertEqual(data[:12], b'\x00' + b'\xFF' * 10 + b'\x00')
                pvd_off = 16 * 2352 + 24
                self.assertEqual(data[pvd_off:pvd_off + 6], b'\x01CD-I ')
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_ide_lists_all_phase4_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {'xbox360': '.xex', 'pc88': '.d88', 'fmtowns': '.iso', 'cdi': '.cue'}
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('(experimental)', port_label(port))


if __name__ == '__main__':
    unittest.main()
