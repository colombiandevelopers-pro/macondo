#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for conditional disk spillover on Group C1 16/32-bit floppy ports.

Verifies for amiga (.adf), atarist (.st), x68000 (.xdf), pc98 (.hdm) and
archimedes (.img) that:
  - Normal small-game builds stay 100% embedded (no spillover markers or files).
  - Forced-spill builds (MACONDO_FORCE_DISK_SPILL=1) automatically switch to
    externalized disc assets, shrink the embedded code payload, and emit valid
    bootable disk images containing the external asset blobs.
"""
from __future__ import annotations

import os
import re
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
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'


def _fat12_entries(img: bytes) -> dict[str, int]:
    """Read root-directory filename -> byte size from a 720 KiB FAT12 image."""
    sector_size, spc, reserved, fats, root_entries = struct.unpack_from('<HBHBH', img, 11)
    fat_sectors = struct.unpack_from('<H', img, 22)[0]
    root_off = (reserved + fats * fat_sectors) * sector_size
    out: dict[str, int] = {}
    for i in range(root_entries):
        entry = img[root_off + i * 32:root_off + (i + 1) * 32]
        if entry[0] == 0x00:
            break
        if entry[0] == 0xE5 or (entry[11] & 0x08):
            continue
        base = entry[:8].decode('ascii', 'replace').rstrip()
        ext = entry[8:11].decode('ascii', 'replace').rstrip()
        name = f'{base}.{ext}' if ext else base
        out[name] = struct.unpack_from('<I', entry, 28)[0]
    return out


def _compile_pcode(port: str, tmp_dir: Path) -> Path:
    out = tmp_dir / f'{port}.pcode'
    subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(out)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out


def _build(port: str, pcode: Path, output: Path, force_spill: bool) -> str:
    env = os.environ.copy()
    if force_spill:
        env['MACONDO_FORCE_DISK_SPILL'] = '1'
    else:
        env.pop('MACONDO_FORCE_DISK_SPILL', None)
    res = subprocess.run(
        [sys.executable, str(ROOT / 'tools/build_port.py'),
         port, str(SOURCE), str(pcode), str(output)],
        cwd=ROOT, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    )
    return res.stdout


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class C1DiskSpilloverTests(unittest.TestCase):
    def _assert_bootblock_spill(self, port: str, ext: str, disk_size: int,
                                boot_bytes: int, magic_check) -> None:
        with tempfile.TemporaryDirectory(prefix=f'maco-spill-{port}-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode(port, tmp_dir)
            normal_out = tmp_dir / f'normal{ext}'
            spill_out = tmp_dir / f'spill{ext}'

            normal_log = _build(port, pcode, normal_out, force_spill=False)
            self.assertNotIn('switching automatically', normal_log)
            normal_data = normal_out.read_bytes()
            self.assertEqual(len(normal_data), disk_size)
            magic_check(normal_data)
            self.assertNotIn(b'GRAPHICS.BIN', normal_data[:boot_bytes])
            self.assertNotIn(b'TONES.BIN', normal_data[:boot_bytes])

            spill_log = _build(port, pcode, spill_out, force_spill=True)
            self.assertIn('switching automatically', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertEqual(len(spill_data), disk_size)
            magic_check(spill_data)
            self.assertIn(b'GRAPHICS.BIN', spill_data[:boot_bytes])
            self.assertIn(b'TONES.BIN', spill_data[:boot_bytes])
            self.assertIn(b'PLATFORM 8BIT', spill_data[boot_bytes:])

            m_gfx = re.search(r'GRAPHICS\.BIN\s+([0-9,]+)\s+B', spill_log)
            m_tones = re.search(r'TONES\.BIN\s+([0-9,]+)\s+B', spill_log)
            self.assertIsNotNone(m_gfx, spill_log)
            self.assertIsNotNone(m_tones, spill_log)
            self.assertGreater(int(m_gfx.group(1).replace(',', '')), 0)
            self.assertGreater(int(m_tones.group(1).replace(',', '')), 0)

    def test_amiga_adf_conditional_spillover(self):
        if not (emulator_paths.config_path('sgdk', default='.toolchain/sgdk/SGDK-master') / 'bin/gcc.exe').is_file():
            self.skipTest('m68k compiler not installed')
        self._assert_bootblock_spill(
            'amiga', '.adf', 901120, 1024,
            lambda d: self.assertEqual(d[:4], b'DOS\x00'),
        )

    def test_atarist_st_conditional_spillover(self):
        if not (emulator_paths.config_path('sgdk', default='.toolchain/sgdk/SGDK-master') / 'bin/gcc.exe').is_file():
            self.skipTest('m68k compiler not installed')
        self._assert_bootblock_spill(
            'atarist', '.st', 737280, 512,
            lambda d: self.assertEqual(d[0], 0x60),
        )

    def test_x68000_xdf_conditional_spillover(self):
        if not (emulator_paths.config_path('sgdk', default='.toolchain/sgdk/SGDK-master') / 'bin/gcc.exe').is_file():
            self.skipTest('m68k compiler not installed')
        self._assert_bootblock_spill(
            'x68000', '.xdf', 1261568, 1024,
            lambda d: self.assertEqual(d[0], 0x60),
        )

    def test_pc98_hdm_conditional_spillover(self):
        if not (emulator_paths.config_path('djgpp', default='.toolchain/djgpp/djgpp') / 'bin/i586-pc-msdosdjgpp-gcc.exe').is_file():
            self.skipTest('DJGPP toolchain not installed')
        self._assert_bootblock_spill(
            'pc98', '.hdm', 1261568, 1024,
            lambda d: self.assertEqual(d[3:11], b'MACONDO '),
        )

    def test_archimedes_img_conditional_spillover(self):
        if not (emulator_paths.config_path('3do_devkit', default='.toolchain/3do-devkit') / 'bin/compiler/win/armcc.exe').is_file():
            self.skipTest('Norcroft ARM compiler not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-arc-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('archimedes', tmp_dir)
            normal_out = tmp_dir / 'normal.img'
            spill_out = tmp_dir / 'spill.img'

            normal_log = _build('archimedes', pcode, normal_out, force_spill=False)
            self.assertNotIn('switching automatically', normal_log)
            normal_data = normal_out.read_bytes()
            self.assertEqual(len(normal_data), 737280)
            normal_files = _fat12_entries(normal_data)
            self.assertEqual(set(normal_files), {'GAME'})

            spill_log = _build('archimedes', pcode, spill_out, force_spill=True)
            self.assertIn('switching automatically', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertEqual(len(spill_data), 737280)
            spill_files = _fat12_entries(spill_data)
            self.assertEqual(set(spill_files), {'GAME', 'GRAPHICS', 'TONES'})
            self.assertLess(spill_files['GAME'], normal_files['GAME'])
            self.assertGreater(spill_files['GRAPHICS'], 0)
            self.assertGreater(spill_files['TONES'], 0)

    def test_pc88_d88_conditional_spillover(self):
        if not (emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk') / 'bin/zcc.exe').is_file():
            self.skipTest('z88dk toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-pc88-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('pc88', tmp_dir)
            normal_out = tmp_dir / 'normal.d88'
            spill_out = tmp_dir / 'spill.d88'

            normal_log = _build('pc88', pcode, normal_out, force_spill=False)
            self.assertNotIn('switching automatically', normal_log)
            normal_data = normal_out.read_bytes()
            self.assertEqual(len(normal_data), 348848)
            marker = struct.pack('<HH', 0xCAFE, 0x8801)
            self.assertNotIn(marker, normal_data)

            spill_log = _build('pc88', pcode, spill_out, force_spill=True)
            self.assertIn('switching automatically', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertEqual(len(spill_data), 348848)
            pos = spill_data.find(marker)
            self.assertGreater(pos, 0)
            tones_lba, gfx_lba = struct.unpack_from('<HH', spill_data, pos + 4)
            self.assertGreater(tones_lba, 0)
            self.assertGreater(gfx_lba, tones_lba)
            self.assertIn('TONES.BIN', spill_log)
            self.assertIn('GRAPHICS.BIN', spill_log)

    def test_apple2_dsk_conditional_spillover(self):
        if not (emulator_paths.config_path('cc65', default='.toolchain/cc65') / 'bin/cl65.exe').is_file():
            self.skipTest('cc65 toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-a2-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('apple2', tmp_dir)
            normal_out = tmp_dir / 'normal.dsk'
            spill_out = tmp_dir / 'spill.dsk'

            normal_log = _build('apple2', pcode, normal_out, force_spill=False)
            self.assertNotIn('switching automatically', normal_log)
            normal_data = normal_out.read_bytes()
            self.assertEqual(len(normal_data), 143360)
            self.assertNotIn(b'ASSETS', normal_data[2 * 512:3 * 512])

            spill_log = _build('apple2', pcode, spill_out, force_spill=True)
            self.assertIn('switching automatically', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertEqual(len(spill_data), 143360)
            self.assertIn(b'ASSETS', spill_data[2 * 512:3 * 512])
            m_norm = re.search(r'Apple II:\s+([0-9,]+)\s+binary bytes', normal_log)
            m_game = re.search(r'GAME\s+([0-9,]+)\s+B @ \$4000', spill_log)
            self.assertIsNotNone(m_norm, normal_log)
            self.assertIsNotNone(m_game, spill_log)
            self.assertLess(int(m_game.group(1).replace(',', '')), int(m_norm.group(1).replace(',', '')))

    def test_cpc_dsk_conditional_spillover(self):
        if not (emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk') / 'bin/zcc.exe').is_file():
            self.skipTest('z88dk toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-cpc-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('cpc', tmp_dir)
            normal_out = tmp_dir / 'normal.dsk'
            spill_out = tmp_dir / 'spill.dsk'

            normal_log = _build('cpc', pcode, normal_out, force_spill=False)
            self.assertNotIn('switching automatically', normal_log)
            normal_data = normal_out.read_bytes()
            self.assertTrue(normal_data.startswith(b'EXTENDED CPC DSK'))
            self.assertNotIn(b'ASSETS  BIN', normal_data)

            spill_log = _build('cpc', pcode, spill_out, force_spill=True)
            self.assertIn('switching automatically', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertTrue(spill_data.startswith(b'EXTENDED CPC DSK'))
            self.assertIn(b'ASSETS  BIN', spill_data)
            self.assertIn('ASSETS.BIN', spill_log)

    def test_bbc_ssd_auto_spillover(self):
        if not (emulator_paths.config_path('cc65', default='.toolchain/cc65') / 'bin/cl65.exe').is_file():
            self.skipTest('cc65 toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-bbc-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('bbc', tmp_dir)
            out = tmp_dir / 'auto.ssd'
            log = _build('bbc', pcode, out, force_spill=False)
            self.assertIn('switching automatically', log)
            data = out.read_bytes()
            self.assertEqual(len(data), 102400)
            self.assertIn(b'ASSETS', data[:256])
            self.assertIn(b'EXT', data[:256])

    def test_samcoupe_mgt_conditional_spillover(self):
        if not (emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk') / 'bin/zcc.exe').is_file():
            self.skipTest('z88dk toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-sam-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('samcoupe', tmp_dir)
            normal_out = tmp_dir / 'normal.mgt'
            spill_out = tmp_dir / 'spill.mgt'

            normal_log = _build('samcoupe', pcode, normal_out, force_spill=False)
            self.assertNotIn('(spilled)', normal_log)
            self.assertNotIn(b'ASSETS    ', normal_out.read_bytes()[:4096])

            spill_log = _build('samcoupe', pcode, spill_out, force_spill=True)
            self.assertIn('samcoupe (spilled)', spill_log)
            spill_data = spill_out.read_bytes()
            self.assertEqual(len(spill_data), 819200)
            self.assertIn(b'ASSETS    ', spill_data[:4096])

    def test_x1_d88_conditional_spillover(self):
        if not (emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk') / 'bin/zcc.exe').is_file():
            self.skipTest('z88dk toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-x1-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('x1', tmp_dir)
            normal_out = tmp_dir / 'normal.d88'
            spill_out = tmp_dir / 'spill.d88'

            normal_log = _build('x1', pcode, normal_out, force_spill=False)
            self.assertNotIn('(spilled)', normal_log)
            n_t70 = int.from_bytes(normal_out.read_bytes()[0x20 + 70 * 4:0x24 + 70 * 4], 'little')
            self.assertTrue(all(b == 0xFF for b in normal_out.read_bytes()[n_t70 + 16:n_t70 + 272]))

            spill_log = _build('x1', pcode, spill_out, force_spill=True)
            self.assertIn('x1 (spilled)', spill_log)
            s_data = spill_out.read_bytes()
            s_t70 = int.from_bytes(s_data[0x20 + 70 * 4:0x24 + 70 * 4], 'little')
            self.assertFalse(all(b == 0xFF for b in s_data[s_t70 + 16:s_t70 + 272]))

    def test_zxnext_nex_conditional_spillover(self):
        if not (emulator_paths.config_path('z88dk', default='.toolchain/z88dk/z88dk') / 'bin/zcc.exe').is_file():
            self.skipTest('z88dk toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-spill-zxn-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            pcode = _compile_pcode('zxnext', tmp_dir)
            normal_out = tmp_dir / 'normal.nex'
            spill_out = tmp_dir / 'spill.nex'

            normal_log = _build('zxnext', pcode, normal_out, force_spill=False)
            self.assertNotIn('(spilled)', normal_log)
            n_data = normal_out.read_bytes()
            self.assertEqual(n_data[9], 2)
            self.assertEqual(n_data[18 + 8], 0)

            spill_log = _build('zxnext', pcode, spill_out, force_spill=True)
            self.assertIn('zxnext (spilled)', spill_log)
            s_data = spill_out.read_bytes()
            self.assertEqual(len(s_data), 49664)
            self.assertEqual(s_data[9], 3)
            self.assertEqual(s_data[18 + 8], 1)

    def test_auto_spillover_triggers_without_env_flag(self):
        """Verify builders enter spillover automatically on overflow without MACONDO_FORCE_DISK_SPILL."""
        from unittest import mock
        import build_phase1_ports as p1
        import build_phase3_ports as p3
        import build_level4_ports as l4
        import build_phase4_ports as p4

        from build_port import Config
        cfg = Config(ROOT / 'maco.config')

        with tempfile.TemporaryDirectory(prefix='maco-spill-auto-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            old = os.environ.pop('MACONDO_FORCE_DISK_SPILL', None)
            try:
                # 1) Amiga: overflow ValueError triggers spillover without env flag.
                amiga_pcode = _compile_pcode('amiga', tmp_dir)
                orig_amiga = p3._build_amiga_payload
                calls = []
                def fake_amiga(*args, **kwargs):
                    calls.append(kwargs.get('extra_flags', ()))
                    if not calls[-1]:
                        raise ValueError('Amiga payload is too large (500000 bytes)')
                    return orig_amiga(*args, **kwargs)
                with mock.patch.object(p3, '_build_amiga_payload', side_effect=fake_amiga):
                    out = tmp_dir / 'auto_amiga.adf'
                    p3.build_amiga_adf(out, config=cfg, source_path=SOURCE, pcode_bytes=amiga_pcode.read_bytes())
                self.assertEqual(len(calls), 2)
                self.assertIn(b'GRAPHICS.BIN', out.read_bytes()[:1024])

                # 2) Atari ST: overflow ValueError triggers spillover without env flag.
                st_pcode = _compile_pcode('atarist', tmp_dir)
                st_dir = tmp_dir / 'st_build'
                st_dir.mkdir()
                orig_st = p1._build_atarist_payload
                calls_st = []
                def fake_st(*args, **kwargs):
                    calls_st.append(kwargs.get('external_assets', False))
                    if not calls_st[-1]:
                        raise ValueError('Atari ST payload is too large (500000 bytes)')
                    return orig_st(*args, **kwargs)
                with mock.patch.object(p1, '_build_atarist_payload', side_effect=fake_st):
                    out = tmp_dir / 'auto_st.st'
                    p1._build_atarist_st(out, st_dir, SOURCE, st_pcode.read_bytes(), config=cfg)
                self.assertEqual(calls_st, [False, True])
                self.assertIn(b'GRAPHICS.BIN', out.read_bytes()[:512])

                # 3) X68000: overflow ValueError triggers spillover without env flag.
                x68_pcode = _compile_pcode('x68000', tmp_dir)
                orig_x68 = p3._build_x68000_payload
                calls_x68 = []
                def fake_x68(*args, **kwargs):
                    calls_x68.append(kwargs.get('external_assets', False))
                    if not calls_x68[-1]:
                        raise ValueError('X68000 payload is too large (900000 bytes)')
                    return orig_x68(*args, **kwargs)
                with mock.patch.object(p3, '_build_x68000_payload', side_effect=fake_x68):
                    out = tmp_dir / 'auto_x68.xdf'
                    p3.build_x68000_xdf(out, cfg, SOURCE, x68_pcode.read_bytes())
                self.assertEqual(calls_x68, [False, True])
                self.assertIn(b'GRAPHICS.BIN', out.read_bytes()[:1024])

                # 4) PC-98: bss_end > PC98_BSS_LIMIT triggers spillover without env flag.
                pc98_pcode = _compile_pcode('pc98', tmp_dir)
                orig_pc98 = l4._compile_pc98_variant
                calls_pc98 = []
                def fake_pc98(*args, **kwargs):
                    calls_pc98.append(kwargs.get('external_assets', False))
                    if not calls_pc98[-1]:
                        return b'x' * 1024, 0x10400, l4.PC98_BSS_LIMIT + 16
                    return orig_pc98(*args, **kwargs)
                with mock.patch.object(l4, '_compile_pc98_variant', side_effect=fake_pc98):
                    out = tmp_dir / 'auto_pc98.hdm'
                    l4.build_pc98(cfg, SOURCE, pc98_pcode, out, None, RuntimeError)
                self.assertEqual(calls_pc98, [False, True])
                self.assertIn(b'GRAPHICS.BIN', out.read_bytes()[:1024])

                # 5) Archimedes: zi_limit > ARC_SLOT_LIMIT triggers spillover without env flag.
                arc_pcode = _compile_pcode('archimedes', tmp_dir)
                orig_arc = l4._compile_archimedes_variant
                calls_arc = []
                def fake_arc(*args, **kwargs):
                    calls_arc.append(kwargs.get('external_assets', False))
                    if not calls_arc[-1]:
                        return b'x' * 1024, '', l4.ARC_SLOT_LIMIT + 16
                    return orig_arc(*args, **kwargs)
                with mock.patch.object(l4, '_compile_archimedes_variant', side_effect=fake_arc):
                    out = tmp_dir / 'auto_arc.img'
                    l4.build_archimedes(cfg, SOURCE, arc_pcode, out, None, RuntimeError)
                self.assertEqual(calls_arc, [False, True])
                self.assertEqual(set(_fat12_entries(out.read_bytes())), {'GAME', 'GRAPHICS', 'TONES'})

                # 6) PC-88: bss_end >= 0xB800 triggers spillover without env flag.
                pc88_pcode = _compile_pcode('pc88', tmp_dir)
                orig_pc88 = p4._pc88_compile_variant
                calls_pc88 = []
                def fake_pc88(*args, **kwargs):
                    calls_pc88.append(kwargs.get('external_assets', False))
                    if not calls_pc88[-1]:
                        return tmp_dir / 'none.d88', 0xB900, 0xB000, b'', b''
                    return orig_pc88(*args, **kwargs)
                with mock.patch.object(p4, '_pc88_compile_variant', side_effect=fake_pc88):
                    out = tmp_dir / 'auto_pc88.d88'
                    p4.build_pc88_d88(out, SOURCE, pc88_pcode.read_bytes(), config=cfg)
                self.assertEqual(calls_pc88, [False, True])
                self.assertIn(struct.pack('<HH', 0xCAFE, 0x8801), out.read_bytes())
            finally:
                if old is not None:
                    os.environ['MACONDO_FORCE_DISK_SPILL'] = old


if __name__ == '__main__':
    unittest.main()
