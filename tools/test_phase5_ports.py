#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression and PoC build tests for Phase 5 (Wave 5) experimental ports."""
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))

from native_aot import PORT_IDS, parse_pcode  # noqa: E402
from build_phase5_ports import (PHASE5_PORTS, _3do_devkit_path,  # noqa: E402
                                _loopy_toolchain, naken_asm_path, _pcfx_bios_path,
                                _ti99_toolchain_paths, _z88dk_zcc, build_phase5_port)


def _astrocade_toolchain():
    try:
        zcc = _z88dk_zcc()
    except ValueError:
        return None
    return zcc if zcc.is_file() else None
from build_phase2_ports import _v810_toolchain  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _compile_pcode(port: str, source: Path = SOURCE) -> bytes:
    with tempfile.TemporaryDirectory(prefix='maco-p5-', dir=ROOT / 'build') as tmp:
        out = Path(tmp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(out)],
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
        pcfx_ready = _v810_toolchain() is not None and _pcfx_bios_path() is not None
        three_do_ready = _3do_devkit_path() is not None
        astrocade_ready = _astrocade_toolchain() is not None
        loopy_ready = _loopy_toolchain() is not None
        ti99_ready = _ti99_toolchain_paths() is not None
        with tempfile.TemporaryDirectory(prefix='maco-p5-build-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = tmp_dir / 'dummy.pcode'
            for port, ext in exts.items():
                if port == 'pcfx' and not pcfx_ready:
                    continue
                if port == '3do' and not three_do_ready:
                    continue
                if port == 'astrocade' and not astrocade_ready:
                    continue
                if port == 'loopy' and not loopy_ready:
                    continue
                if port == 'ti99' and not ti99_ready:
                    continue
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
                    self.assertGreaterEqual(len(data), 300 * 2048)
                    sect_off, sect_count, prog_off, prog_point = struct.unpack_from(
                        '<IIII', data, 0x800 + 0x20)
                    self.assertEqual(sect_off, 2)
                    self.assertGreaterEqual(sect_count, 1)
                    self.assertEqual((prog_off, prog_point), (0x8000, 0x8000))
                    self.assertIn(b'PLATFORM 8BIT', data)
                elif port == '3do':
                    data = out.read_bytes()
                    self.assertEqual(data[:8], bytes([0x01, 0x5A, 0x5A, 0x5A, 0x5A, 0x5A, 0x01, 0x00]))
                    self.assertGreater(len(data), 1_000_000)
                    self.assertIn(b'LaunchMe', data)
                elif port == 'ti99':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 16384)
                    self.assertEqual(data[:2], b'\xAA\x01')
                    self.assertNotEqual(data[8192:], b'\xFF' * 8192)
                elif port == 'astrocade':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 262144)
                    self.assertEqual(data[0x3F000:0x3F004], b'\xC3\x03\x20\xF3')
                    self.assertIn(b'PLATFORM 8BIT', data)
                elif port == 'loopy':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 2 * 1024 * 1024)
                    # MAME's raw casloopy slot stores each big-endian 16-bit
                    # word byte-swapped on disk; native vector address
                    # 0x0E000080 becomes 00 0E 80 00.
                    self.assertEqual(data[:4], b'\x00\x0E\x80\x00')
                    self.assertEqual(data[-2:], b'\xFF\xFF')
                elif port == 'channelf':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 8192)
                    self.assertEqual(data[:2], b'\x55\x2B')
                elif port == 'odyssey2':
                    data = out.read_bytes()
                    self.assertEqual(len(data), 3072)
                    self.assertEqual(data[:1], b'\xE5')
                    self.assertNotEqual(data, b'\x00' * 3072)

    def test_3do_builds_three_distinct_native_examples(self):
        if _3do_devkit_path() is None:
            self.skipTest('3DO devkit (trapexit/3do-devkit) not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p5-3do-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('3do', example))
                out = tmp_dir / f'{example.parent.name}.iso'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     '3do', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(data[:8], bytes([0x01, 0x5A, 0x5A, 0x5A, 0x5A, 0x5A, 0x01, 0x00]))
                self.assertGreater(len(data), 1_000_000)
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_astrocade_builds_three_distinct_native_examples(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _astrocade_toolchain() is None:
            self.skipTest('z88dk zcc for Astrocade not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACO TEST')
        with tempfile.TemporaryDirectory(prefix='maco-p5-astro-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('astrocade', example))
                out = tmp_dir / f'{example.parent.name}.bin'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'astrocade', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 262144)
                self.assertEqual(data[0x3F000:0x3F004], b'\xC3\x03\x20\xF3')
                loader = data[0x3F000:0x40000]
                self.assertIn(b'\xED\xB0', loader)
                self.assertIn(marker, data)
                banks = len([i for i in range(63) if data[i * 0x1000:(i + 1) * 0x1000 - 0x40] != b'\xFF' * 4032])
                self.assertGreaterEqual(banks, 8)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_loopy_builds_three_distinct_native_examples(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _loopy_toolchain() is None:
            self.skipTest('sh2eb-elf-gcc for Casio Loopy not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p5-loopy-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('loopy', example))
                out = tmp_dir / f'{example.parent.name}.bin'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'loopy', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 2 * 1024 * 1024)
                # Undo the 16-bit word byte swap to inspect the native ROM.
                native = bytearray(data)
                for offset in range(0, len(native), 2):
                    native[offset], native[offset + 1] = native[offset + 1], native[offset]
                self.assertEqual(bytes(native[:4]), b'\x0E\x00\x00\x80')
                fields = struct.unpack_from('>7I', native, 0)
                self.assertEqual(fields[0], 0x0E000080)
                self.assertEqual(fields[3], 0xFFFFFFFF)
                self.assertEqual(fields[4], 0x02000000)
                self.assertEqual(fields[5], 0x02001FFF)
                self.assertEqual(fields[6], 0xFFFFFFFE)
                self.assertEqual(bytes(native[0x1C:0x80]), b'\xFF' * 0x64)
                used_len = fields[1] - 0x0E000000 + 2
                self.assertGreater(used_len, 0x480)
                self.assertLessEqual(used_len, len(native))
                checksum = 0
                for offset in range(0x80, used_len, 2):
                    checksum = (checksum + struct.unpack_from('>H', native, offset)[0]) & 0xFFFFFFFF
                self.assertEqual(fields[2], checksum)
                self.assertEqual(bytes(native[used_len:used_len + 16]), b'\xFF' * 16)
                self.assertIn(marker, native)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_pcfx_builds_three_distinct_native_examples(self):
        if _v810_toolchain() is None:
            self.skipTest('LLVM V810 toolchain not installed')
        if _pcfx_bios_path() is None:
            self.skipTest('User-supplied PC-FX BIOS (pcfx.rom) not present')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO ENGINE TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p5-pcfx-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('pcfx', example))
                out = tmp_dir / f'{example.parent.name}.cue'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'pcfx', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.with_suffix('.bin').read_bytes()
                self.assertEqual(data[:16], b'PC-FX:Hu_CD-ROM ')
                self.assertEqual(struct.unpack_from('<I', data, 0x800 + 0x20)[0], 2)
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_ti99_builds_three_distinct_native_examples(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _ti99_toolchain_paths() is None:
            self.skipTest('TMS9900 GCC toolchain for TI-99/4A not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACONDO TEST BATTERY')
        with tempfile.TemporaryDirectory(prefix='maco-p5-ti99-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('ti99', example))
                out = tmp_dir / f'{example.parent.name}.bin'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'ti99', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 16384)
                self.assertEqual(data[:2], b'\xAA\x01')
                self.assertIn(marker, data[:8192])
                bank0 = data[:8192]
                bank1 = data[8192:]
                self.assertNotEqual(bank1, b'\xFF' * 8192)
                self.assertNotEqual(bank0, bank1)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_channelf_builds_three_distinct_native_examples(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        try:
            naken_asm_path()
        except RuntimeError:
            self.skipTest('naken_asm assembler not installed')
        import hashlib
        markers = (b'PLATFORM 8BIT', b'SPRITE LAB', b'MACO TEST')
        with tempfile.TemporaryDirectory(prefix='maco-p5-channelf-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example, marker in zip(EXAMPLES, markers):
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('channelf', example))
                out = tmp_dir / f'{example.parent.name}.bin'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'channelf', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 8192)
                self.assertEqual(data[:2], b'\x55\x2B')
                self.assertIn(marker, data)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

    def test_odyssey2_builds_three_distinct_native_examples(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        try:
            naken_asm_path()
        except RuntimeError:
            self.skipTest('naken_asm assembler not installed')
        import hashlib
        with tempfile.TemporaryDirectory(prefix='maco-p5-o2-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            hashes = set()
            for example in EXAMPLES:
                pcode = tmp_dir / f'{example.parent.name}.pcode'
                pcode.write_bytes(_compile_pcode('odyssey2', example))
                out = tmp_dir / f'{example.parent.name}.bin'
                subprocess.run(
                    [sys.executable, str(ROOT / 'tools/build_port.py'),
                     'odyssey2', str(example), str(pcode), str(out)],
                    cwd=ROOT, check=True, stdout=subprocess.DEVNULL,
                )
                data = out.read_bytes()
                self.assertEqual(len(data), 3072)
                self.assertEqual(data[:1], b'\xE5')
                self.assertNotEqual(data, b'\x00' * 3072)
                hashes.add(hashlib.sha256(data).hexdigest())
            self.assertEqual(len(hashes), len(EXAMPLES))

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
