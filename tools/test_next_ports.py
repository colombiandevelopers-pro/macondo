#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression coverage for the native PS2, PSP, Xbox and Android ports.

The tests need a built macoc but no SDK: they validate P-code target IDs,
platform conditionals, AOT translation, asset preparation and IDE integration.
Full cross-builds are exercised by tools/validate_next_ports.py.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(ROOT / 'IDE'))
from native_aot import PORT_IDS, generate  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
CAPS = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
        'background', 'script_map', 'mode'}
PORTS = ('ps2', 'psp', 'xbox', 'android')


def pcode(source, port):
    with tempfile.TemporaryDirectory(prefix='maco-next-', dir=ROOT / 'build') as temp:
        output = Path(temp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(output)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        return output.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class NextPortTests(unittest.TestCase):
    def test_target_ids_are_stable(self):
        self.assertEqual(PORT_IDS['ps2'], 44)
        self.assertEqual(PORT_IDS['psp'], 45)
        self.assertEqual(PORT_IDS['xbox'], 46)
        self.assertEqual(PORT_IDS['android'], 47)

    def test_platform_conditionals_use_pcm_and_full_size_assets(self):
        from pack_rom_resources import find_assets
        for port in PORTS:
            assets = find_assets(SOURCE, port)
            audio = [a for a in assets if a[0] in ('sound', 'music')]
            self.assertEqual(len(audio), 2, port)
            self.assertTrue(all(a[2].endswith('.wav') for a in audio), (port, audio))
            sprites = [a for a in assets if a[0] == 'sprite']
            self.assertTrue(any(a[2].endswith('hero_idle.bmp') for a in sprites), port)
            maps = [a for a in assets if a[0] == 'tiled']
            self.assertTrue(any(a[2].endswith('level1_baked.json') for a in maps), port)

    def test_pcode_records_each_target(self):
        from native_aot import parse_pcode
        for port in PORTS:
            program = parse_pcode(pcode(SOURCE, port))
            self.assertEqual(program.port, PORT_IDS[port], port)

    def test_aot_translation_has_no_interpreter(self):
        for port in PORTS:
            code, _, translator = generate(pcode(SOURCE, port), port, CAPS, 64)
            self.assertIn('void maco_event_world(void)', code, port)
            self.assertIn('maco_spawn(', code, port)
            self.assertFalse('vm_' in code, port)

    def test_asset_pipeline_accepts_the_new_targets(self):
        from make_console_assets import compile_assets
        with tempfile.TemporaryDirectory(prefix='maco-next-assets-', dir=ROOT / 'build') as temp:
            build = Path(temp)
            data = pcode(SOURCE, 'ps2')
            for port in PORTS:
                target = build / port
                target.mkdir(parents=True, exist_ok=True)
                resources = compile_assets(SOURCE, data, target, port, native_maps=True)
                self.assertGreater(resources['graphics_bytes'], 0, port)
                self.assertGreater(resources['audio_bytes'], 0, port)
                self.assertFalse(resources['unsupported_audio'], port)
                self.assertEqual(resources['asset_storage'], 'disc', port)
                header = (target / 'game_console_assets.h').read_text(encoding='utf-8')
                audio_header = (target / 'game_console_audio.h').read_text(encoding='utf-8')
                self.assertIn('console_disc_graphics_init', header, port)
                self.assertNotIn('pixels_0[]', header, port)
                self.assertIn('console_disc_audio_init', audio_header, port)
                self.assertNotIn('pcm_0[]', audio_header, port)
                self.assertTrue((target / 'disc' / 'ASSETS' / 'GRAPHICS.BIN').is_file(), port)
                self.assertTrue((target / 'disc' / 'ASSETS' / 'AUDIO.BIN').is_file(), port)
            header = (build / 'ps2' / 'game_console_assets.h').read_text(encoding='utf-8')
            self.assertIn('src/ports/common/console_assets.h', header)

    def test_ide_lists_the_new_ports(self):
        from macondo_ide.core import EXPERIMENTAL_PORTS, PORTS as IDE_PORTS, PORT_NOTES, port_label
        expected = {'ps2': '.iso', 'psp': '.pbp', 'xbox': '.xbe', 'android': '.apk'}
        for port, suffix in expected.items():
            self.assertEqual(IDE_PORTS[port], suffix)
            self.assertIn(port, EXPERIMENTAL_PORTS)
            self.assertIn(port, PORT_NOTES)
            self.assertIn('experimental', port_label(port))

    def test_xbox_xiso_helper_targets_the_toolchain(self):
        import xbox_iso
        from build_port import Config
        config = Config(ROOT / 'maco.config')
        path = xbox_iso.tool_path(config)
        self.assertIn('.toolchain', path.as_posix())
        self.assertEqual(path.name, 'extract-xiso.exe' if sys.platform == 'win32' else 'extract-xiso')
        self.assertTrue(xbox_iso.source_file(config).name == 'extract-xiso.c')
        report = xbox_iso.status(config)
        self.assertIn('tool_exists', report)
        self.assertEqual(report['tool'], str(path))

    def test_compiler_rejects_wrong_output_extensions(self):
        for port, extension in (('ps2', '.iso'), ('psp', '.pbp'), ('xbox', '.xbe'), ('android', '.apk')):
            with tempfile.TemporaryDirectory(prefix='maco-next-ext-', dir=ROOT / 'build') as temp:
                output = Path(temp) / ('game' + ('.bin' if extension != '.apk' else '.zip'))
                result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertNotEqual(result.returncode, 0, port)
                self.assertIn(extension, result.stderr, port)


if __name__ == '__main__':
    unittest.main()
