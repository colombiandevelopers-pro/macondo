#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build smoke test for the original medium console games.

Runs the original asset generators and compiles desktop P-code plus a
representative 8-bit / 16-bit set per game.  The full target matrix is
documented in examples/medium/README.md and each game's README; this test keeps
CI time bounded.
"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')

# game -> (source, {port: output suffix})
GAMES = {
    'nebula_vanguard': ('examples/medium/nebula_vanguard/main.maco',
                        {'windows': 'pcode', 'gb': 'gb', 'nes': 'nes', 'snes': 'sfc'}),
    'lumen_land': ('examples/medium/lumen_land/main.maco',
                   {'windows': 'pcode', 'gb': 'gb', 'nes': 'nes', 'snes': 'sfc'}),
    'echoes_of_alder': ('examples/medium/echoes_of_alder/main.maco',
                        {'windows': 'pcode', 'gb': 'gb', 'nes': 'nes', 'snes': 'sfc'}),
    # NES is not a supported target for Sugar Cascade (fixed helper bank).
    'sugar_cascade': ('examples/medium/sugar_cascade/main.maco',
                      {'windows': 'pcode', 'gb': 'gb', 'sms': 'sms'}),
    'nocturne_keep': ('examples/medium/nocturne_keep/main.maco',
                      {'windows': 'pcode', 'gb': 'gb', 'nes': 'nes', 'snes': 'sfc'}),
    'iron_meridian': ('examples/medium/iron_meridian/main.maco',
                      {'windows': 'pcode', 'gb': 'gb', 'nes': 'nes', 'snes': 'sfc'}),
}


@unittest.skipUnless(COMPILER.is_file(), 'build macoc first')
class MediumExamples(unittest.TestCase):
    def run_command(self, args):
        result = subprocess.run([str(COMPILER), *args], cwd=ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, (args, result.stdout + result.stderr))

    def test_assets_and_representative_ports(self):
        with tempfile.TemporaryDirectory(prefix='medium-', dir=ROOT / 'build') as temp:
            folder = Path(temp)
            for name, (source, ports) in GAMES.items():
                generator = ROOT / f'examples/medium/{name}/make_assets.py'
                result = subprocess.run([sys.executable, str(generator)], cwd=ROOT,
                                        capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, (generator, result.stdout + result.stderr))
                for port, suffix in ports.items():
                    output = folder / f'{name}-{port}.{suffix}'
                    if port == 'windows':
                        args = [str(ROOT / source), str(output)]
                    else:
                        args = ['--port', port, str(ROOT / source), str(output)]
                    self.run_command(args)
                    self.assertGreater(output.stat().st_size, 0, output)


if __name__ == '__main__':
    unittest.main()
