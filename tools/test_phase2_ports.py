#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression, AOT optimization, and build tests for Phase 2 ports."""
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, generate, parse_pcode  # noqa: E402
from build_phase2_ports import (PHASE2_CAPS, PHASE2_PORTS, _devkitarm,  # noqa: E402
                                _playdate_host_cc, _playdate_sdk, _v810_toolchain)

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
)
VB_EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _compile_pcode(source: Path, port: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p2-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(out)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase2PortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['ngage'], 64)
        self.assertEqual(PORT_IDS['vita'], 65)
        self.assertEqual(PORT_IDS['vb'], 66)
        self.assertEqual(PORT_IDS['playdate'], 67)
        self.assertEqual(PORT_IDS['gw_stm32'], 68)

    def test_aot_and_dedup_assets_work_for_all_phase2_ports(self):
        from make_console_assets import compile_assets
        with tempfile.TemporaryDirectory(prefix='maco-p2-opt-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for port in PHASE2_PORTS:
                data = _compile_pcode(EXAMPLES[0], port)
                code, _, _ = generate(data, port, set(PHASE2_CAPS), 64)
                self.assertIn('void maco_event_world(void)', code, port)
                self.assertNotIn('vm_', code, port)
                target_dir = tmp_dir / port
                target_dir.mkdir(parents=True, exist_ok=True)
                res = compile_assets(EXAMPLES[0], data, target_dir, port, native_maps=True)
                self.assertGreater(res['graphics_bytes'], 0, port)
                self.assertFalse(res['unsupported_audio'], port)

    def test_build_port_for_all_phase2_targets_on_examples(self):
        exts = {'ngage': '.sis', 'vita': '.vpk', 'vb': '.vb', 'playdate': '.pdx', 'gw_stm32': '.bin'}
        has_v810 = _v810_toolchain() is not None
        has_playdate = _playdate_sdk() is not None and _playdate_host_cc() is not None
        with tempfile.TemporaryDirectory(prefix='maco-p2-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for ex in EXAMPLES:
                for port, ext in exts.items():
                    if port == 'vb' and not has_v810:
                        continue
                    if port == 'playdate' and not has_playdate:
                        continue
                    pcode = tmp_dir / f'{ex.parent.name}_{port}.pcode'
                    pcode.write_bytes(_compile_pcode(ex, port))
                    out = tmp_dir / f'{ex.parent.name}_{port}{ext}'
                    subprocess.run(
                        [sys.executable, str(ROOT / 'tools/build_port.py'),
                         port, str(ex), str(pcode), str(out)],
                        cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                    )
                    if port == 'playdate':
                        self.assertTrue((out / 'pdxinfo').is_file())
                        self.assertTrue((out / 'pdex.dll').is_file())
                        self.assertGreater((out / 'pdex.dll').stat().st_size, 5000)
                        if (out / 'pdex.bin').is_file():
                            self.assertGreater((out / 'pdex.bin').stat().st_size, 1000)
                    elif port == 'vita':
                        self.assertTrue(out.is_file())
                        with zipfile.ZipFile(out, 'r') as zf:
                            self.assertIn('eboot.bin', zf.namelist())
                            self.assertIn('sce_sys/param.sfo', zf.namelist())
                    elif port == 'vb':
                        data = out.read_bytes()
                        self.assertGreaterEqual(len(data), 0x400)
                        self.assertEqual(len(data) & (len(data) - 1), 0)
                        self.assertEqual(data[-544 + 25:-544 + 27], b'MC')
                        self.assertEqual(data[-544 + 27:-544 + 31], b'MACE')
                    else:
                        self.assertTrue(out.is_file())
                        self.assertGreater(out.stat().st_size, 0)

    def test_vb_builds_three_distinct_native_examples(self):
        if _v810_toolchain() is None:
            self.skipTest('LLVM V810 toolchain not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p2-vb-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(VB_EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode(example, 'vb'))
                out = tmp_dir / f'{example.parent.name}.vb'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'vb', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertGreaterEqual(len(data), 0x2000)
                self.assertEqual(len(data) & (len(data) - 1), 0)
                self.assertIn(marker, data)
                expected_title = example.parent.name.upper()[:20].ljust(20).encode('ascii')
                self.assertEqual(data[-544:-524], expected_title)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(VB_EXAMPLES))

    def test_playdate_builds_three_distinct_native_examples(self):
        if _playdate_sdk() is None or _playdate_host_cc() is None:
            self.skipTest('Playdate SDK or host C compiler not installed')
        import hashlib
        try:
            _devkitarm()
            has_device = True
        except Exception:
            has_device = False
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p2-pd-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(VB_EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode(example, 'playdate'))
                out = tmp_dir / f'{example.parent.name}.pdx'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'playdate', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                self.assertTrue((out / 'pdxinfo').is_file())
                dll = out / 'pdex.dll'
                self.assertTrue(dll.is_file())
                data = dll.read_bytes()
                self.assertGreater(len(data), 10000)
                self.assertIn(marker, data)
                if has_device:
                    device = out / 'pdex.bin'
                    self.assertTrue(device.is_file())
                    self.assertGreater(device.stat().st_size, 1000)
                    self.assertTrue(device.read_bytes().startswith(b'Playdate PDX'))
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(VB_EXAMPLES))

    def test_ide_lists_all_phase2_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {'ngage': '.sis', 'vita': '.vpk', 'vb': '.vb', 'playdate': '.pdx', 'gw_stm32': '.bin'}
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('(experimental)', port_label(port))


if __name__ == '__main__':
    unittest.main()
