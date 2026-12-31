# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Keep the target profiles, the compiler macros and the exporters in sync.

tools/target_profiles.py is read by macorun (via the IDE), maco_check.py and
the IDE. These checks fail when an exporter or the preprocessor changes a
budget without updating the table, which is how gameplay drifts between the
desktop simulation and the console.
"""
from pathlib import Path
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import target_profiles  # noqa: E402

HEADER = (ROOT / 'src/compiler/platform_preprocessor.h').read_text(encoding='utf-8')
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')


def _c_list(name):
    body = re.search(name + r'\[\]\s*=\s*\{(.*?)\};', HEADER, re.S).group(1)
    body = re.sub(r'/\*.*?\*/', '', body, flags=re.S)
    return [item.strip().strip('"') for item in body.split(',') if item.strip()]


NAMES = [n.lower() for n in _c_list('platform_names')]
BITS = [int(v) for v in _c_list('platform_bits')]
WIDTHS = [int(v) for v in _c_list('platform_screen_w')]
HEIGHTS = [int(v) for v in _c_list('platform_screen_h')]
BUDGETS = {int(port): (int(entities), int(cells), int(cam))
           for port, entities, cells, cam in re.findall(r'\{(\d+),\s*(\d+),\s*(\d+),\s*(\d+)\}', HEADER)}


class ProfileTable(unittest.TestCase):
    def test_tables_have_one_entry_per_platform(self):
        self.assertEqual(len(NAMES), len(BITS))
        self.assertEqual(len(NAMES), len(WIDTHS))
        self.assertEqual(len(NAMES), len(HEIGHTS))

    def test_profiles_match_preprocessor(self):
        for port, profile in target_profiles.PROFILES.items():
            index = NAMES.index(port)
            self.assertEqual(BITS[index], profile.bits, f'{port}: MACONDO_PLATFORM_BITS vs family')
            self.assertIn(index, BUDGETS, f'{port}: missing from platform_budgets')
            self.assertEqual(BUDGETS[index], (profile.entities, profile.array_cells, profile.cam_y), port)

    def test_profiles_match_exporters(self):
        """Literal MACO_MAX_ENTITIES/VIEW/CAM_Y values written by the exporters."""
        build_port = (ROOT / 'tools/build_port.py').read_text(encoding='utf-8')
        genesis = (ROOT / 'tools/build_native_genesis.py').read_text(encoding='utf-8')
        platforms = (ROOT / 'tools/build_native_platforms.py').read_text(encoding='utf-8')
        consoles = (ROOT / 'tools/build_console_ports.py').read_text(encoding='utf-8')
        small = (ROOT / 'tools/native_small_console.py').read_text(encoding='utf-8')
        p = target_profiles.PROFILES
        self.assertIn("'gba', {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'script_map'}, 32", build_port)
        self.assertIn('#define MACO_VIEW_W 240\\n#define MACO_VIEW_H 160', build_port)
        self.assertIn('#define MACO_CAM_Y 80', build_port)
        self.assertEqual((p['gba'].entities, p['gba'].view_w, p['gba'].view_h, p['gba'].cam_y), (32, 240, 160, 80))
        self.assertIn('MACO_MAX_ENTITIES 80', build_port)
        self.assertEqual(p['ps1'].entities, 80)
        self.assertIn('MACO_MAX_ENTITIES 32\\n#define MACO_VIEW_W 320\\n#define MACO_VIEW_H 224\\n#define MACO_CAM_Y 16', genesis)
        self.assertIn('max_array_cells=1024', genesis)
        self.assertEqual((p['genesis'].entities, p['genesis'].array_cells, p['genesis'].view_h, p['genesis'].cam_y),
                         (32, 1024, 224, 16))
        for port, (w, h, cam) in {'gbc': (160, 144, 96), 'sms': (256, 192, 48), 'gg': (160, 144, 96),
                                  'pce': (256, 224, 16)}.items():
            self.assertIn(f"'{port}': ({w}, {h}, {cam},", build_port, port)
            self.assertEqual((p[port].view_w, p[port].view_h, p[port].cam_y, p[port].entities), (w, h, cam, 16), port)
        self.assertIn("(160, 144, 96) if gb_family else (256, 240, 0)", small)
        self.assertEqual((p['gb'].view_w, p['gb'].cam_y, p['gb'].entities, p['nes'].view_w, p['nes'].view_h, p['nes'].entities),
                         (160, 96, 16, 256, 240, 8))
        for port in ('sg1000', 'coleco'):
            self.assertIn(f"'{port}': (256, 192, 48, 8,", platforms)
        self.assertIn("'jaguar': (320, 240, 0, 32,", platforms)
        self.assertIn('max_array_cells=512)', build_port)  # MSX
        self.assertEqual(p['msx'].array_cells, 512)
        self.assertIn("array_budget = 512 if port == 'neogeo' else 4096", consoles)
        self.assertIn('entities = 32', consoles)
        for port in ('saturn', 'neogeo'):
            self.assertEqual(p[port].entities, 32, port)
        self.assertEqual(p['dreamcast'].entities, 200)
        self.assertEqual(p['n64'].entities, 200)
        self.assertEqual(p['neogeo'].array_cells, 512)
        self.assertIn("'msdos': 100", (ROOT / 'tools/native_aot.py').read_text(encoding='utf-8'))
        for port in ('msdos', 'wasm', 'gamecube', 'wii', 'nds', '3ds', 'psp', 'xbox'):
            self.assertEqual(p[port].entities, 100, port)
        for port in ('portmaster', 'switch', 'ps2', 'android', 'xbox360', 'dreamcast', 'n64', 'ps3'):
            self.assertEqual(p[port].entities, 200, port)

    def test_json_is_current(self):
        written = json.loads((ROOT / 'cfg/target_profiles.json').read_text(encoding='utf-8'))
        self.assertEqual(written, json.loads(json.dumps(target_profiles.document(), ensure_ascii=False)),
                         'run: python tools/target_profiles.py --json')

    def test_runtime_spec_round_trip(self):
        spec = target_profiles.get('gb').runtime_spec()
        self.assertIn('entities=16', spec)
        self.assertIn('view=160x144', spec)
        self.assertIn('cam_y=96', spec)
        self.assertNotIn('save', spec.split('features=')[1].split(','))


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class FamilyMacros(unittest.TestCase):
    SOURCE = '\n'.join([
        'int bits = MACONDO_PLATFORM_BITS;',
        '#if MACONDO_8BIT && platform_8_bit',
        'int family = 8;',
        '#elif MACONDO_16BIT && platform_16_bit',
        'int family = 16;',
        '#elif MACONDO_32BIT && platform_32_bit',
        'int family = 32;',
        '#else',
        'int family = 64;',
        '#endif',
        'int entities = MACONDO_MAX_ENTITIES;',
        'int cells = MACONDO_ARRAY_BUDGET;',
        'WORLD {', '}', ''])

    def preprocess(self, port, folder):
        source = folder / 'family.maco'
        source.write_text(self.SOURCE, encoding='ascii')
        output = folder / f'family-{port}.txt'
        result = subprocess.run([str(COMPILER), '--port', port, '--preprocess', str(source), str(output)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return output.read_text(encoding='utf-8')

    def test_family_macros(self):
        cases = {'gb': 8, 'nes': 8, 'genesis': 16, 'snes': 16, 'gba': 32, 'ps1': 32,
                 'n64': 64, 'windows': 64}
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            for port, bits in cases.items():
                text = self.preprocess(port, Path(name))
                self.assertIn(f'int bits = {bits};', text, port)
                self.assertIn(f'int family = {bits};', text, port)
            gb = self.preprocess('gb', Path(name))
            self.assertIn('int entities = 16;', gb)
            self.assertIn('int cells = 64;', gb)
            nes = self.preprocess('nes', Path(name))
            self.assertIn('int entities = 8;', nes)

    def test_warning_and_strict(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = folder / 'warn.maco'
            source.write_text('#if MACONDO_8BIT\n#warning "reduced build"\n#endif\nWORLD {\n}\n', encoding='ascii')
            ok = subprocess.run([str(COMPILER), '--port', 'gb', str(source), str(folder / 'w.pcode')],
                                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(ok.returncode, 0, ok.stderr)
            self.assertIn('warning: reduced build', ok.stderr)
            strict = subprocess.run([str(COMPILER), '--port', 'gb', '--strict', str(source), str(folder / 's.pcode')],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(strict.returncode, 0)
            self.assertIn('reduced build', strict.stderr)
            desktop = subprocess.run([str(COMPILER), '--strict', str(source), str(folder / 'd.pcode')],
                                     cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(desktop.returncode, 0, desktop.stderr)
            error = folder / 'error.maco'
            error.write_text('#error "not on this console"\nWORLD {\n}\n', encoding='ascii')
            failed = subprocess.run([str(COMPILER), str(error), str(folder / 'e.pcode')],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn('not on this console', failed.stderr)


if __name__ == '__main__':
    unittest.main()
