# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Configuration, diagnostics and optional real-SDK integration tests."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import build_port

ROOT = Path(__file__).resolve().parent.parent


class GameBoyRamTests(unittest.TestCase):
    def test_map_requires_physical_ram_and_stack_space(self):
        def layout(data_size):
            end = 0xc0a0 + data_size
            return (f'_DATA 0000C0A0 {data_size:08X} = bytes\n'
                    f'_INITIALIZED {end:08X} 0000001B = bytes\n')
        build_port.validate_gb_ram(layout(0x299))
        with self.assertRaisesRegex(build_port.BuildError, 'WRAM overflow'):
            build_port.validate_gb_ram(layout(0x2219))
        with self.assertRaisesRegex(build_port.BuildError, 'stack'):
            build_port.validate_gb_ram(layout(0x1e50))
        with self.assertRaisesRegex(build_port.BuildError, 'missing RAM'):
            build_port.validate_gb_ram('')

    def test_related_ports_validate_and_report_ram(self):
        text = '_DATA 0000C0A0 00000299 = bytes\n_INITIALIZED 0000C339 0000001B = bytes\n'
        for port in ('gbc', 'sms', 'gg'):
            layout = build_port.validate_gbdk_ram(text, port)
            self.assertEqual(layout['stack_reserve'], 256)
            self.assertEqual(layout['ram_budget'], 7936)
            with self.assertRaisesRegex(build_port.BuildError, f'{port.upper()} WRAM overflow'):
                build_port.validate_gbdk_ram(
                    '_DATA 0000C0A0 00002219 = bytes\n_INITIALIZED 0000E2B9 0000001B = bytes\n', port)


class DesktopArchiveCompatibilityTests(unittest.TestCase):
    def test_selects_archive_version_supported_by_configured_runtime(self):
        self.assertEqual(build_port.desktop_archive_version(b'...MCRES003...'), 'v3')
        self.assertEqual(build_port.desktop_archive_version(b'...MCRES002...'), 'v2')
        self.assertIsNone(build_port.desktop_archive_version(b'not an archive-aware runtime'))


class NativeCartridgeRomTests(unittest.TestCase):
    def test_nes_nrom_link_map_reports_resident_prg(self):
        layout = build_port.nes_nrom_usage('__PRG_LAST__              00CD97  LA\n')
        self.assertEqual(layout['format'], 'NROM-256')
        self.assertEqual(layout['mapper'], 0)
        self.assertEqual(layout['prg_used'], 0x4d97)
        self.assertEqual(layout['prg_capacity'], 0x7fc0)
        with self.assertRaisesRegex(build_port.BuildError, 'missing __PRG_LAST__'):
            build_port.nes_nrom_usage('')
        with self.assertRaisesRegex(build_port.BuildError, 'outside'):
            build_port.nes_nrom_usage('__PRG_LAST__ 010000 LA')

    def test_nes_fallback_only_follows_prg_overflow(self):
        def result(code, error):
            return subprocess.CompletedProcess(['cl65'], code, '', error)
        with patch('build_port.subprocess.run', return_value=result(0, '')):
            self.assertTrue(build_port.try_nes_nrom_link(['cl65'], ROOT, {}))
        for quote in (("'", "'"), ('‘', '’')):
            message = f'Segment CODE overflows memory area {quote[0]}PRG{quote[1]} by 5 bytes'
            with patch('build_port.subprocess.run', return_value=result(1, message)):
                self.assertFalse(build_port.try_nes_nrom_link(['cl65'], ROOT, {}))
        with patch('build_port.subprocess.run', return_value=result(1, "overflows memory area 'RAM'")):
            with self.assertRaisesRegex(build_port.BuildError, 'no ROM was published'):
                build_port.try_nes_nrom_link(['cl65'], ROOT, {})
        with patch('build_port.subprocess.run', return_value=result(1, 'unresolved symbol')):
            with self.assertRaisesRegex(build_port.BuildError, 'no ROM was published'):
                build_port.try_nes_nrom_link(['cl65'], ROOT, {})

    def test_mmc3_profile_rejects_bad_vectors_and_segments(self):
        text = ('Segment list:\n'
                'Name Start End Size Align\n'
                'STARTUP 00C000 00C0FF 000100 00001\n'
                'CODE 00C100 00C1FF 000100 00001\n'
                'GAMECODE 008000 0080FF 000100 00001\n'
                'BANKGFX 00A000 00A0FF 000100 00001\n'
                'BANKMAP 00A000 00A0FF 000100 00001\n'
                'VECTORS 00FFFA 00FFFF 000006 00001\n'
                'Exports list by name:\n'
                '__FIXED_LAST__ 00C200 LA\n')
        image = bytearray(b'NES\x1a\x04\x00\x41\x00' + bytes(8 + 65536))
        image[-6:] = b'\x00\xc1\x00\xc0\x00\xc1'
        self.assertEqual(build_port.validate_nes_mmc3_data(image, text)['mapper'], 4)
        image[-6:] = b'\x00\x80\x00\xc0\x00\xc1'
        with self.assertRaisesRegex(build_port.BuildError, 'vectors'):
            build_port.validate_nes_mmc3_data(image, text)
        image[-6:] = b'\x00\xc1\x00\xc0\x00\xc1'
        with self.assertRaisesRegex(build_port.BuildError, 'GAMECODE'):
            build_port.validate_nes_mmc3_data(image, text.replace('GAMECODE 008000', 'GAMECODE 00A000'))

    def test_mmc3_failure_hints_identify_the_exhausted_window(self):
        self.assertIn('16 KiB fixed', build_port.nes_mmc3_failure_hint(
            "Segment 'CODE' overflows memory area 'FIXED' by 9 bytes"))
        self.assertIn('8 KiB R6', build_port.nes_mmc3_failure_hint(
            'Segment GAMEDATA overflows memory area ‘GAME’ by 102 bytes'))
        self.assertIn('graphics', build_port.nes_mmc3_failure_hint(
            'overflows memory area "GFX"'))
        self.assertIn('maps', build_port.nes_mmc3_failure_hint(
            'overflows memory area MAP'))
        self.assertIn('layout', build_port.nes_mmc3_failure_hint('nothing familiar'))
        self.assertIsNone(build_port.nes_mmc3_overflow_area('nothing familiar'))

    def test_unbanked_rom_windows_are_enforced(self):
        gbc = build_port.validate_native_8bit_rom(bytes(32 * 1024), 'gbc')
        self.assertEqual(gbc['rom_limit'], 32 * 1024)
        with self.assertRaisesRegex(build_port.BuildError, '32,768-byte'):
            build_port.validate_native_8bit_rom(bytes(32 * 1024 + 1), 'gbc')
        sms = build_port.validate_native_8bit_rom(bytes(48 * 1024), 'sms')
        self.assertEqual(sms['rom_limit'], 48 * 1024)
        with self.assertRaisesRegex(build_port.BuildError, '49,152-byte'):
            build_port.validate_native_8bit_rom(bytes(48 * 1024 + 1), 'gg')


class ConfigTests(unittest.TestCase):
    def test_relative_absolute_and_path_tools(self):
        with tempfile.TemporaryDirectory(prefix='maco config ') as name:
            root = Path(name)
            (root / 'maco.config').write_text(
                '[common]\nexample = relative/example\n[' + build_port.host_name() +
                ']\nexample = folder with spaces/file\ntool = ' + sys.executable.replace('\\', '/') + '\n', encoding='utf-8')
            config = build_port.Config(root / 'maco.config')
            self.assertEqual(config.path_value('example'), root / 'folder with spaces/file')
            self.assertEqual(Path(config.tool('tool', '')).resolve(), Path(sys.executable).resolve())
            self.assertEqual(Path(config.tool('missing', 'python' if os.name == 'nt' else 'python3')).name.lower().split('.')[0], 'python' if os.name == 'nt' else 'python3')

    def test_missing_dependency_names_configuration_key(self):
        with tempfile.TemporaryDirectory() as name:
            config = build_port.Config(Path(name) / 'maco.config')
            with self.assertRaisesRegex(build_port.BuildError, 'devkitarm.*maco.config'):
                config.directory('devkitarm', 'missing', 'arm-none-eabi/lib/gba.specs')

    def test_8bit_cache_organized_and_legacy_paths(self):
        from unittest.mock import patch
        import setup_8bit_windows as setup
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            downloads = root / 'downloads/windows/8bit'
            legacy = root / 'gbdk-win64-4.6.0.zip'
            with patch.object(setup, 'TOOLCHAIN', root), patch.object(setup, 'DOWNLOADS', downloads):
                self.assertEqual(setup.cached_archive(legacy.name), downloads/legacy.name)
                legacy.write_bytes(b'old')
                self.assertEqual(setup.cached_archive(legacy.name), legacy)
                downloads.mkdir(parents=True)
                (downloads/legacy.name).write_bytes(b'new')
                self.assertEqual(setup.cached_archive(legacy.name), downloads/legacy.name)

    def test_wrong_desktop_runtime_is_rejected(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'runtime').write_bytes(b'not a runtime')
            (root / 'maco.config').write_text(f'[{build_port.host_name()}]\nruntime_linux = runtime\n')
            config = build_port.Config(root / 'maco.config')
            with self.assertRaisesRegex(build_port.BuildError, 'not a linux executable'):
                build_port.desktop(config, 'linux', root / 'game.maco', root / 'game.pcode', root / 'game')


@unittest.skipUnless(os.environ.get('MACO_TEST_COMPILER'), 'Set MACO_TEST_COMPILER to test macoc integration')
class CompilerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix='maco build ')
        cls.root = Path(cls.temp.name)
        (cls.root / 'tools').mkdir()
        for file in ('build_port.py', 'pack_rom_resources.py', 'embed_desktop_resources.py'):
            shutil.copy2(ROOT / 'tools' / file, cls.root / 'tools' / file)
        cls.compiler = cls.root / ('macoc.exe' if os.name == 'nt' else 'macoc')
        shutil.copy2(os.environ['MACO_TEST_COMPILER'], cls.compiler)
        (cls.root / 'maco.config').write_text('[common]\npython = ' + sys.executable.replace('\\', '/') + '\n', encoding='utf-8')
        (cls.root / 'game.maco').write_text('int score=0;\nWORLD {\nscore += 1;\n}\n', encoding='ascii')

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def compile(self, *args):
        return subprocess.run([str(self.compiler), *args], cwd=self.root.parent, capture_output=True, text=True)

    def test_gba_pcode_does_not_require_python_or_sdk(self):
        out = self.root / 'game.pcode'
        config = self.root / 'maco.config'
        original = config.read_text(encoding='utf-8')
        try:
            config.write_text('[common]\npython = missing/python\n', encoding='utf-8')
            result = self.compile('--port', 'gba', str(self.root / 'game.maco'), str(out))
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertGreater(out.stat().st_size, 0)
        finally:
            config.write_text(original, encoding='utf-8')

    @unittest.skipUnless(os.name == 'nt' and Path('C:/Program Files/PyManager/python.exe').is_file(), 'Requires the Windows Python launcher in Program Files')
    def test_python_path_with_spaces(self):
        config = self.root / 'maco.config'
        original = config.read_text(encoding='utf-8')
        try:
            config.write_text('[windows]\npython = C:/Program Files/PyManager/python.exe\n', encoding='utf-8')
            result = self.compile('--port', 'gba', str(self.root / 'game.maco'), str(self.root / 'game.gba'))
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('Missing devkitarm', result.stderr)
        finally:
            config.write_text(original, encoding='utf-8')

    def test_missing_sdk_is_reported_from_other_working_directory(self):
        result = self.compile('--port', 'gba', str(self.root / 'game.maco'), str(self.root / 'game.gba'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Missing devkitarm', result.stderr)
        self.assertIn(str(self.root / 'maco.config'), result.stderr)

    def test_missing_cross_target_runtime_is_reported(self):
        target = 'linux' if build_port.host_name() != 'linux' else 'windows'
        result = self.compile('--port', target, str(self.root / 'game.maco'), str(self.root / 'game.bin'))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('runtime_' + target, result.stderr)


if __name__ == '__main__':
    unittest.main()
