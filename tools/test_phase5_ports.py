#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression and PoC build tests for Phase 5 (Wave 5) experimental ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, parse_pcode  # noqa: E402
from build_phase5_ports import PHASE5_PORTS, build_phase5_port  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'


def _compile_pcode(port: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p5-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(out)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase5PortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['pcfx'], 48)
        self.assertEqual(PORT_IDS['3do'], 49)
        self.assertEqual(PORT_IDS['ti99'], 50)
        self.assertEqual(PORT_IDS['astrocade'], 51)
        self.assertEqual(PORT_IDS['loopy'], 52)
        self.assertEqual(PORT_IDS['channelf'], 53)
        self.assertEqual(PORT_IDS['odyssey2'], 54)

    def test_pcode_records_each_phase5_target(self):
        for port in PHASE5_PORTS:
            program = parse_pcode(_compile_pcode(port))
            self.assertEqual(program.port, PORT_IDS[port], port)

    def test_build_port_and_headers_for_all_phase5_targets(self):
        exts = {
            'pcfx': '.cue',
            '3do': '.iso',
            'ti99': '.bin',
            'astrocade': '.bin',
            'loopy': '.bin',
            'channelf': '.bin',
            'odyssey2': '.bin',
        }
        with tempfile.TemporaryDirectory(prefix='maco-p5-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = tmp_dir / 'dummy.pcode'
            for port, ext in exts.items():
                pcode.write_bytes(_compile_pcode(port))
                out = tmp_dir / f'{port}_poc{ext}'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     port, str(SOURCE), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                self.assertTrue(out.is_file(), port)
                if port == 'pcfx':
                    bin_file = out.with_suffix('.bin')
                    self.assertTrue(bin_file.is_file())
                    data = bin_file.read_bytes()
                    self.assertEqual(data[:16], b'PC-FX:Hu_CD-ROM ')
                    self.assertEqual(data[16 * 2048:16 * 2048 + 6], b'\x01CD001')
                elif port == '3do':
                    data = out.read_bytes()
                    self.assertEqual(data[:8], bytes([0x01, 0x5A, 0x5A, 0x5A, 0x5A, 0x5A, 0x01, 0x00]))
                    self.assertIn(b'LaunchMe', data[2048:4096])
                elif port == 'ti99':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 8192)
                    self.assertEqual(data[:2], b'\xAA\x01')
                elif port == 'astrocade':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 8192)
                    self.assertEqual(data[0], 0x55)
                elif port == 'loopy':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 65536)
                    self.assertEqual(data[:4], b'\x0E\x00\x04\x00')
                elif port == 'channelf':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 2048)
                    self.assertEqual(data[:2], b'\x55\x2B')
                elif port == 'odyssey2':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 2048)

    def test_ide_lists_all_phase5_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {
            'pcfx': '.cue', '3do': '.iso', 'ti99': '.bin', 'astrocade': '.bin',
            'loopy': '.bin', 'channelf': '.bin', 'odyssey2': '.bin',
        }
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('(experimental)', port_label(port))


if __name__ == '__main__':
    unittest.main()
