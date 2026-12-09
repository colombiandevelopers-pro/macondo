# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Verify constants, resource IDs and compiler/export asset discovery."""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from embed_desktop_resources import archive_entries
from pack_rom_resources import find_assets

ROOT = Path(__file__).resolve().parent.parent
COMPILER = Path(os.environ.get('MACO_TEST_COMPILER', ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')))


class AssetConstantsTests(unittest.TestCase):
    def test_native_assets_are_complete_and_packable(self):
        source = ROOT / 'examples/native_8bit_game/main.maco'
        self.assertEqual(find_assets(source, 'gb'), [
            ('sprite', 1, 'player.bmp'), ('sprite', 2, 'enemy.bmp'),
            ('sprite', 3, 'stars.bmp'), ('sprite', 4, 'life.bmp'),
            ('music', 4, 'music.m8t'), ('sound', 5, 'hit.m8t')])
        self.assertEqual(len(archive_entries(source)), 6)

    def test_chess_has_every_original_unique_sprite(self):
        source = ROOT / 'examples/chess/main.maco'
        assets = find_assets(source)
        self.assertEqual(len(assets), 63)
        self.assertEqual({ident for kind, ident, _ in assets if kind == 'sprite'}, set(range(1, 64)))
        self.assertEqual(len(archive_entries(source)), 63)
        paths = {ident: path for _, ident, path in assets}
        self.assertEqual(paths[1], 'examples/chess/assets/menu.bmp')
        self.assertEqual(paths[40], 'examples/chess/assets/white_1.bmp')
        self.assertEqual(paths[46], 'examples/chess/assets/black_1.bmp')
        self.assertEqual(paths[62], 'examples/chess/assets/portrait_11_happy.bmp')
        self.assertEqual(paths[63], 'examples/chess/assets/quote_11.bmp')

    def test_profile_generator_keeps_symbolic_assets_in_sync(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            (root / 'tools/chess').mkdir(parents=True)
            (root / 'examples/chess/modules').mkdir(parents=True)
            generator = root / 'tools/chess/generate_profiles.py'
            shutil.copy2(ROOT / 'tools/chess/generate_profiles.py', generator)
            subprocess.run([os.environ.get('PYTHON', os.sys.executable), str(generator)], check=True, capture_output=True)
            for name in ('portraits_assets.maco', 'portrait.maco', 'victory_quote.maco'):
                self.assertEqual((root / 'examples/chess/modules' / name).read_text(),
                                 (ROOT / 'examples/chess/modules' / name).read_text())

    @unittest.skipUnless(COMPILER.is_file(), 'Build macoc to verify compiled asset metadata')
    def test_compiler_metadata_matches_source_assets(self):
        with tempfile.TemporaryDirectory() as name:
            for source in (ROOT / 'examples/chess/main.maco', ROOT / 'examples/native_8bit_game/main.maco'):
                output = Path(name) / 'game.pcode'
                subprocess.run([str(COMPILER), str(source), str(output)], cwd=ROOT, check=True, capture_output=True)
                data = output.read_bytes()
                count = struct.unpack_from('<H', data, 10)[0]
                types = {1: 'sprite', 2: 'sound', 6: 'music'}
                compiled = []
                for i in range(count):
                    offset = 94 + i * 130
                    ident, kind = data[offset:offset+2]
                    path = data[offset+2:offset+130].split(b'\0')[0].decode('utf-8')
                    compiled.append((types[kind], ident, path))
                self.assertEqual(compiled, find_assets(source))


if __name__ == '__main__':
    unittest.main()
