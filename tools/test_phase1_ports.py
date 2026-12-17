#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression, AOT optimization, and build tests for Phase 1 ports."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, generate  # noqa: E402
from build_phase1_ports import PHASE1_CAPS, PHASE1_PORTS  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _compile_pcode(source: Path, port: str) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p1-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(out)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return out.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase1PortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['neogeocd'], 69)
        self.assertEqual(PORT_IDS['segacd'], 70)
        self.assertEqual(PORT_IDS['atarist'], 71)
        self.assertEqual(PORT_IDS['sega32x'], 72)

    def test_aot_and_dedup_assets_work_for_all_phase1_ports(self):
        from make_console_assets import compile_assets
        with tempfile.TemporaryDirectory(prefix='maco-p1-opt-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for port in PHASE1_PORTS:
                data = _compile_pcode(EXAMPLES[0], port)
                code, _, _ = generate(data, port, set(PHASE1_CAPS), 64)
                self.assertIn('void maco_event_world(void)', code, port)
                self.assertNotIn('vm_', code, port)
                if port == 'sega32x':
                    # sega32x uses the native Genesis AOT + SGDK asset
                    # pipeline; its full build is covered by the next test.
                    continue
                target_dir = tmp_dir / port
                target_dir.mkdir(parents=True, exist_ok=True)
                res = compile_assets(EXAMPLES[0], data, target_dir, port, native_maps=True)
                self.assertGreater(res['graphics_bytes'], 0, port)
                self.assertFalse(res['unsupported_audio'], port)
                if port == 'atarist':
                    self.assertEqual(res.get('format'), 'atarist-4bpp')

    def test_build_port_for_all_phase1_targets_on_examples(self):
        import hashlib
        from build_phase1_ports import (_extract_segacd_security_blob, _iso9660_find_file,
                                        _segacd_bios_bytes)
        try:
            segacd_bios = _segacd_bios_bytes()
            segacd_blob = _extract_segacd_security_blob(segacd_bios)
        except ValueError:
            segacd_bios = None
            segacd_blob = b''
        exts = {'neogeocd': '.cue', 'segacd': '.cue', 'atarist': '.st', 'sega32x': '.32x'}
        neogeocd_hashes = set()
        segacd_hashes = set()
        atarist_hashes = set()
        with tempfile.TemporaryDirectory(prefix='maco-p1-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for ex in EXAMPLES:
                for port, ext in exts.items():
                    if port == 'segacd' and segacd_bios is None:
                        continue
                    pcode = tmp_dir / f'{ex.parent.name}_{port}.pcode'
                    pcode.write_bytes(_compile_pcode(ex, port))
                    out = tmp_dir / f'{ex.parent.name}_{port}{ext}'
                    subprocess.run(
                        [sys.executable, str(ROOT / 'tools/build_port.py'),
                         port, str(ex), str(pcode), str(out)],
                        cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                    )
                    self.assertTrue(out.is_file())
                    if port == 'neogeocd':
                        data = out.with_suffix('.bin').read_bytes()
                        self.assertEqual(data[16 * 2048:16 * 2048 + 6], b'\x01CD001')
                        self.assertIn(b'IPL.TXT', data[18 * 2048:19 * 2048])
                        ipl = data[18 * 2048:19 * 2048]
                        for entry in (b'MACONDO.FIX', b'MACONDO.SPR', b'MACONDO.Z80',
                                      b'MACONDO.PCM', b'MACONDO.PRG'):
                            self.assertIn(entry, ipl)
                        neogeocd_hashes.add(hashlib.sha256(data).hexdigest())
                    elif port == 'segacd':
                        bin_path = out.with_suffix('.bin')
                        data = bin_path.read_bytes()
                        self.assertEqual(data[:16], b'SEGADISCSYSTEM  ')
                        self.assertIn(f'FILE "{bin_path.name}" BINARY', out.read_text(encoding='ascii'))
                        self.assertEqual(data[0x200:0x200 + len(segacd_blob)], segacd_blob)
                        self.assertEqual(data[0x1000:0x1000 + 11], b'MAIN-SUBCPU')
                        self.assertEqual(data[16 * 2048:16 * 2048 + 6], b'\x01CD001')
                        lba, size = _iso9660_find_file(data, 'MACONDO.BIN')
                        self.assertGreater(lba, 16)
                        self.assertGreater(size, 0)
                        segacd_hashes.add(hashlib.sha256(data).hexdigest())
                    elif port == 'atarist':
                        data = out.read_bytes()
                        self.assertEqual(len(data), 737280)
                        csum = sum(struct.unpack_from('>H', data, i)[0] for i in range(0, 512, 2)) & 0xFFFF
                        self.assertEqual(csum, 0x1234)
                        self.assertEqual(data[:2], b'\x60\x3c')
                        self.assertIn(b'\x4e\x4e', data[:510], 'boot sector lacks Floprd trap #14')
                        self.assertNotEqual(data[9 * 512:9 * 512 + 512], b'\x00' * 512,
                                            'Atari ST payload is missing')
                        atarist_hashes.add(hashlib.sha256(data).hexdigest())
                    elif port == 'sega32x':
                        data = out.read_bytes()
                        self.assertEqual(len(data), 524288)
                        self.assertEqual(data[0x100:0x110], b'SEGA 32X        ')
                        self.assertEqual(data[0x3C0:0x3D0], b'MARS CHECK MODE ')
        self.assertEqual(len(neogeocd_hashes), len(EXAMPLES),
                         'Neo Geo CD must produce a distinct disc per example')
        if segacd_bios is not None:
            self.assertEqual(len(segacd_hashes), len(EXAMPLES),
                             'Sega CD must produce a distinct disc per example')
        self.assertEqual(len(atarist_hashes), len(EXAMPLES),
                         'Atari ST must produce a distinct floppy image per example')

    def test_ide_lists_all_phase1_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {'neogeocd': '.cue', 'segacd': '.cue', 'atarist': '.st', 'sega32x': '.32x'}
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('(experimental)', port_label(port))


if __name__ == '__main__':
    unittest.main()
