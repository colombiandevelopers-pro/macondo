# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end compiler/VM checks for math, string and tilemap extensions."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
CC = ROOT / ('.toolchain/mingw/mingw64/bin/gcc.exe' if os.name == 'nt' else 'cc')


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class ExtendedLanguage(unittest.TestCase):
    def test_math_strings_and_maps(self):
        if not CC.is_file():
            self.skipTest('host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            pcode = folder / 'extended.pcode'
            source = ROOT / 'tools/test_maco_extended.maco'
            result = subprocess.run([str(COMPILER), str(source), str(pcode)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            exe = folder / 'extended.exe'
            result = subprocess.run([str(CC), '-O2', '-Wall', '-Wextra', '-std=c99',
                                     '-DMACONDO_DISABLE_PERSISTENCE',
                                     str(ROOT / 'tools/test_maco_extended.c'),
                                     str(ROOT / 'src/vm/vm.c'), '-o', str(exe)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(exe), str(pcode)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('OK: extended math, strings and scripted tilemaps', result.stdout)

    def test_console_rejections_and_math_acceptance(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            cases = [
                ('string-gb', 'string a="";\nint b=0;\nWORLD {\nlen(a,b);\n}\n', False, 'gb'),
                ('string-snes', 'string a="";\nint b=0;\nWORLD {\nlen(a,b);\n}\n', True, 'snes'),
                ('tilemap-snes', 'int a=0;\nWORLD {\nmap_create(2,2,0);\n}\n', False, 'snes'),
                ('edit-gb', 'int a=0;\nWORLD {\nmap_set(1,1,2);\n}\n', True, 'gb'),
                ('generate-gb', 'int a=0;\nWORLD {\nmap_generate(4,4,1,2,1);\n}\n', False, 'gb'),
                ('math-snes', 'int a=0;\nWORLD {\na=sin(90);\n}\n', True, 'snes'),
            ]
            for label, text, success, port in cases:
                source = folder / f'{label}.maco'
                source.write_text(text, encoding='ascii')
                result = subprocess.run([str(COMPILER), '--port', port, str(source),
                                         str(folder / f'{label}.pcode')],
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode == 0, success,
                                 f'{label}: {result.stdout}{result.stderr}')

    def test_aot_string_services(self):
        from native_aot import generate
        if not CC.is_file():
            self.skipTest('host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = ROOT / 'tools/test_maco_strings_aot.maco'
            pcode = folder / 'strings.pcode'
            result = subprocess.run([str(COMPILER), '--port', 'gba', str(source), str(pcode)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            code, _, _ = generate(pcode.read_bytes(), 'gba',
                                  {'text', 'tilemap', 'audio', 'fade', 'random', 'strings'},
                                  8, max_array_cells=1)
            (folder / 'game.c').write_text(code, encoding='ascii')
            (folder / 'maco_config.h').write_text(
                '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
                '#define MACO_VIEW_W 240\n#define MACO_VIEW_H 160\n#define MACO_CAM_Y 80\n'
                '#define MACO_MAP_COUNT 1\n#define MACONDO_LOW_RESOURCE 1\n'
                '#define MACONDO_ARRAY_CELLS 64\n#define MACO_USE_STRINGS 1\n#endif\n',
                encoding='ascii')
            exe = folder / 'strings.exe'
            result = subprocess.run([str(CC), '-O2', '-Wall', '-Wextra', '-std=c99',
                                     '-I' + str(folder), '-I' + str(ROOT / 'src/ports/native'),
                                     str(folder / 'game.c'),
                                     str(ROOT / 'tools/test_maco_strings_aot.c'),
                                     str(ROOT / 'src/ports/native/maco_core.c'),
                                     '-o', str(exe)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('OK: AOT string services', result.stdout)

    def test_aot_scripted_tilemap(self):
        from native_aot import generate
        if not CC.is_file():
            self.skipTest('host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = ROOT / 'tools/test_maco_script_map_aot.maco'
            pcode = folder / 'map.pcode'
            result = subprocess.run([str(COMPILER), '--port', 'gba', str(source), str(pcode)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            code, _, _ = generate(pcode.read_bytes(), 'gba',
                                  {'text', 'tilemap', 'audio', 'fade', 'random', 'script_map'},
                                  8, max_array_cells=1)
            (folder / 'game.c').write_text(code, encoding='ascii')
            (folder / 'maco_config.h').write_text(
                '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
                '#define MACO_VIEW_W 240\n#define MACO_VIEW_H 160\n#define MACO_CAM_Y 80\n'
                '#define MACO_MAP_COUNT 1\n#define MACONDO_LOW_RESOURCE 1\n'
                '#define MACONDO_ARRAY_CELLS 64\n#define MACO_SCRIPT_MAP 1\n#endif\n',
                encoding='ascii')
            exe = folder / 'map.exe'
            result = subprocess.run([str(CC), '-O2', '-Wall', '-Wextra', '-std=c99',
                                     '-I' + str(folder), '-I' + str(ROOT / 'src/ports/native'),
                                     str(folder / 'game.c'),
                                     str(ROOT / 'tools/test_maco_script_map_aot.c'),
                                     str(ROOT / 'src/ports/native/maco_core.c'),
                                     '-o', str(exe)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn('OK: AOT scripted tilemap', result.stdout)

    def test_console_trig_lut_is_conditional(self):
        from native_aot import generate
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            cases = [
                ('sine', 'int a=0;\nWORLD {\na=sin(90)+cos(0);\n}\n', True, False),
                ('atan', 'int a=0;\nWORLD {\na=atan2(1,1);\n}\n', False, True),
                ('plain', 'int a=0;\nWORLD {\na=min(2,3)+max(1,4);\n}\n', False, False),
            ]
            for label, text, wants_sin, wants_atan in cases:
                source = folder / f'{label}.maco'
                pcode = folder / f'{label}.pcode'
                source.write_text(text, encoding='ascii')
                result = subprocess.run([str(COMPILER), '--port', 'sms', str(source), str(pcode)],
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                code, _, translator = generate(pcode.read_bytes(), 'sms',
                                               {'text', 'tilemap', 'audio', 'fade', 'random'},
                                               8, max_array_cells=64)
                self.assertEqual('maco_sin_table' in code, wants_sin, label)
                self.assertEqual('maco_atan_table' in code, wants_atan, label)


if __name__ == '__main__':
    unittest.main()
