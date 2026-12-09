# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Host-side validation tests for native 8-bit entity/asset generation."""
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import native_8bit
import native_8bit_game

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'examples/native_8bit_game/main.maco'
COMPILER = os.environ.get('MACO_TEST_COMPILER')


class AssetValidationTests(unittest.TestCase):
    def test_tone_assets_validate_input(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'game.maco'
            track = root / 'tone.m8t'
            data = bytearray(native_8bit.HEADER_SIZE)
            struct.pack_into('<H', data, 10, 1)
            data[94:96] = bytes((7, 6))
            data[96:96 + len(b'tone.m8t')] = b'tone.m8t'
            track.write_text('440 8\n0 4\n', encoding='ascii')
            _, _, audio = native_8bit_game.convert_tiles(data, source, 'gb')
            self.assertEqual(audio[6][0], 7)
            self.assertEqual(audio[6][1][1], (0, 4))
            track.write_text('440 0\n', encoding='ascii')
            with self.assertRaisesRegex(ValueError, 'invalid frequency or duration'):
                native_8bit_game.convert_tiles(data, source, 'gb')
            track.write_text('0 4\n' * 256, encoding='ascii')
            with self.assertRaisesRegex(ValueError, '1..255 notes'):
                native_8bit_game.convert_tiles(data, source, 'nes')


@unittest.skipUnless(COMPILER and SOURCE.is_file(), 'legacy native-game fixture/compiler is unavailable')
class NativeGameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.programs = {}
        for port in ('gb', 'nes'):
            path = Path(cls.temp.name) / f'{port}.pcode'
            subprocess.run([COMPILER, '--port', port, str(SOURCE), str(path)], cwd=ROOT, check=True, capture_output=True)
            cls.programs[port] = path.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_assets_and_native_code(self):
        for port in ('gb', 'nes'):
            with self.subTest(port=port):
                ids, tiles, audio = native_8bit_game.convert_tiles(self.programs[port], SOURCE, port)
                self.assertEqual(ids, {1: 1, 2: 2, 3: 3, 4: 4})
                self.assertEqual(len(tiles), 80)
                self.assertEqual(audio[6][0], 4)
                self.assertEqual(audio[2][0], 5)
                code = native_8bit_game.generate(self.programs[port], port, SOURCE)
                self.assertIn('static void event_update_0', code)
                self.assertIn('maco_audio_tick()', code)
                self.assertIn('++mco_tick', code)
                self.assertNotIn('switch (op)', code)
                self.assertNotIn('pcode[]', code)

    def test_rejects_bad_scroll_and_unsupported_opcode(self):
        data = bytearray(self.programs['gb'])
        words = [word[0] for word in struct.iter_unpack('<I', data[native_8bit.HEADER_SIZE:])]
        scroll = next(i for i, word in enumerate(words) if word >> 24 == 66)
        struct.pack_into('<I', data, native_8bit.HEADER_SIZE + (scroll - 1) * 4, words[scroll - 1] | 1)
        with self.assertRaisesRegex(ValueError, 'zero vertical speed'):
            native_8bit_game.generate(data, 'gb', SOURCE)
        data = bytearray(self.programs['gb'])
        struct.pack_into('<I', data, native_8bit.HEADER_SIZE, 255 << 24)
        with self.assertRaisesRegex(ValueError, 'opcode 255'):
            native_8bit_game.generate(data, 'gb', SOURCE)

    def test_rejects_wrong_target(self):
        with self.assertRaisesRegex(ValueError, 'target'):
            native_8bit_game.generate(self.programs['gb'], 'nes', SOURCE)


if __name__ == '__main__':
    unittest.main()
