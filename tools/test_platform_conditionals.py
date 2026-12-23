# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Target #if selection must agree between the compiler and resource packagers."""
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from native_aot import parse_pcode, PORT_IDS
from pack_rom_resources import find_assets

ROOT = Path(__file__).resolve().parent.parent
CC = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')


@unittest.skipUnless(CC.is_file(), 'build macoc first')
class PlatformConditionals(unittest.TestCase):
    def run_source(self, source, port='windows', includes=None, preprocess=False):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            folder = Path(temporary); script = folder / 'main.maco'; out = folder / 'game.pcode'
            script.write_text(source)
            for name, text in (includes or {}).items():
                (folder / name).write_text(text)
            result = subprocess.run([str(CC), *(['--preprocess'] if preprocess else []), '--port', port, str(script), str(out)],
                                    capture_output=True, text=True)
            return result, out.read_bytes() if out.exists() else b''

    def test_examples_select_only_one_audio_format_for_each_target(self):
        for example in ('platform8bitcolor', 'native_8bit_game'):
            source = ROOT / 'examples/beginner' / example / 'main.maco'
            for port in ('windows', 'ps1', 'dreamcast', 'n64', 'saturn', 'neogeo', 'gb', 'gbc', 'nes', 'gba', 'sg1000', 'coleco', 'jaguar',
                         'msx', 'atari8', 'atari5200', 'lynx', 'c64', 'wswan', 'msdos', 'portmaster', 'wasm',
                         'gamecube', 'wii', 'nds', '3ds', 'switch', 'svision', 'arduboy', 'pockstat', 'vmu', 'megaduck', 'plus4', 'oric', 'x16', 'dragon', 'thomson', 'uzebox', 'pico', 'c128',
                         'msx2', 'samcoupe', 'x1', 'zxnext', 'mega65'):
                assets = find_assets(source, port)
                suffix = '.m8t' if port in ('gb', 'gbc', 'nes', 'gba', 'sg1000', 'coleco', 'jaguar',
                                            'msx', 'atari8', 'atari5200', 'lynx', 'c64', 'wswan', 'svision', 'arduboy', 'pockstat', 'vmu', 'megaduck', 'plus4', 'oric', 'x16', 'dragon', 'thomson', 'uzebox', 'pico', 'c128',
                                            'msx2', 'samcoupe', 'x1', 'zxnext', 'mega65') else '.wav'
                audio = [a for a in assets if a[0] in ('sound', 'music')]
                self.assertEqual(len(audio), 2)
                self.assertTrue(all(a[2].endswith(suffix) for a in audio), (example, port, audio))
                with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
                    out = Path(temporary) / 'game.pcode'
                    subprocess.run([str(CC), '--port', port, str(source), str(out)], check=True, capture_output=True)
                    program = parse_pcode(out.read_bytes())
                    compiled = [(i, t, p) for i, t, p in program.assets if t in (2, 6)]
                    self.assertEqual([(i, 2 if k == 'sound' else 6, p) for k, i, p in audio], compiled)

    def test_nested_conditions_includes_elif_and_uppercase_else(self):
        source = '''#if MACONDO_WIN || MACONDO_PS1 || MACONDO_DREAMCAST
#define VALUE 4
#if defined(MACONDO_WIN)
#include "value.maco"
#else
int x=VALUE;
#endif
#elif MACONDO_PLATFORM == MACONDO_PLATFORM_GBA
int x=8;
#ELSE
int x=16;
#endif
WORLD {}
'''
        for port, expected in (('windows', 5), ('dreamcast', 4), ('gba', 8), ('gb', 16)):
            result, data = self.run_source(source, port, {'value.maco': 'int x=5;\n'})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(parse_pcode(data).variables[0][-1], expected)

    def test_current_platform_and_os_aliases_are_compile_time_constants(self):
        result, data = self.run_source('int platform=current_platform;\nint gba=gba_os;\nWORLD {}\n', 'gba')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([v[-1] for v in parse_pcode(data).variables], [3, 3])

    def test_audio_source_capabilities_are_target_specific(self):
        source = '''int wav=MACONDO_SOUND_WAV;
int ogg=MACONDO_SOUND_OGG;
int mp3=MACONDO_SOUND_MP3;
int m8t=MACONDO_SOUND_M8T;
#if MACONDO_SOUND_OGG || MACONDO_SOUND_WAV || MACONDO_SOUND_MP3 || MACONDO_SOUND_M8T
int available=1;
#else
int available=0;
#endif
WORLD {}
'''
        expected = {
            'windows': [1, 1, 1, 1, 1], 'linux': [1, 1, 1, 1, 1],
            'macos': [1, 1, 1, 1, 1], 'ps1': [1, 1, 1, 0, 1],
            'dreamcast': [1, 1, 1, 0, 1], 'snes': [1, 0, 0, 1, 1],
            'n64': [1, 0, 0, 0, 1], 'neogeo': [1, 0, 0, 0, 1],
            'gba': [0, 0, 0, 1, 1], 'gb': [0, 0, 0, 1, 1],
        }
        for port, values in expected.items():
            result, data = self.run_source(source, port)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual([v[-1] for v in parse_pcode(data).variables], values, port)

    def test_inactive_include_and_definitions_have_no_effect(self):
        source = '#define V 2\n#if 0\n#include "missing.maco"\n#define V 9\n#else\nint x=V;\n#endif\nWORLD {}\n'
        result, data = self.run_source(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(parse_pcode(data).variables[0][-1], 2)

    def test_diagnostics_keep_original_line_after_skipped_branch(self):
        result, _ = self.run_source('#if 0\nignored\nignored\n#endif\nWORLD {\nunknown();\n}\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('main.maco:6: error:', result.stderr)
        for text in ('#else\nWORLD {}', '#if 1\nWORLD {}', '#if (1 || )\n#endif', '#if 1\n#else\n#else\n#endif'):
            result, _ = self.run_source(text)
            self.assertNotEqual(result.returncode, 0, text)


if __name__ == '__main__':
    unittest.main()
