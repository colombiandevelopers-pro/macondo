#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import make_ps1_audio_header as audio


class Ps1AudioTests(unittest.TestCase):
    def test_blocks_flags_padding_and_decoding(self):
        samples = [((i % 16) - 8) * 1024 for i in range(56)]
        encoded = audio.encode_adpcm(samples, True)
        self.assertEqual(len(encoded), 64)
        self.assertEqual(encoded[1], 4)
        self.assertEqual(encoded[17], 3)
        decoded = []
        for offset in (0, 16):
            shift = encoded[offset] & 15
            for byte in encoded[offset + 2:offset + 16]:
                for nibble in (byte & 15, byte >> 4):
                    decoded.append((nibble if nibble < 8 else nibble - 16) << (12 - shift))
        self.assertLessEqual(max(abs(a - b) for a, b in zip(samples, decoded)), 512)
        self.assertEqual(audio.encode_adpcm([100], True)[1], 7)
        oneshot = audio.encode_adpcm([100], False)
        self.assertEqual(oneshot[1], 1)
        self.assertEqual(oneshot[16:32], bytes((0, 7)) + bytes(14))

    def test_stereo_pcm_downmix(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'stereo.wav'
            with wave.open(str(path), 'wb') as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(22050)
                wav.writeframes(struct.pack('<hhhh', 2000, -1000, -3000, 1000))
            self.assertEqual(audio.read_wav(path), (22050, [500, -1000]))

    def test_empty_game_generates_valid_table(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'game.maco'
            output = Path(directory) / 'audio.h'
            source.write_text('WORLD {}\n')
            with patch('sys.argv', ['make_ps1_audio_header.py', str(source), str(output)]):
                audio.main()
            self.assertIn('#define MACONDO_PS1_AUDIO_COUNT 0', output.read_text())

    def test_audio_data_is_external_and_sector_aligned(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with wave.open(str(root / 'short.wav'), 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(1)
                wav.setframerate(8000)
                wav.writeframes(bytes([128]) * 56)
            source = root / 'game.maco'
            source.write_text('ASSET sound 1 "short.wav";\nASSET music 2 "short.wav";\n')
            output = root / 'audio.h'
            with patch('sys.argv', ['make_ps1_audio_header.py', str(source), str(output)]):
                audio.main()
            archive = (root / 'ps1_audio.dat').read_bytes()
            self.assertEqual(len(archive), 4096)
            self.assertEqual(archive[1], 0)
            self.assertEqual(archive[17], 1)
            self.assertEqual(archive[33], 7)
            self.assertEqual(archive[2049], 4)
            self.assertNotIn('static const uint8_t macondo_ps1_audio_data_', output.read_text())

    def test_assets_over_spu_limit_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'large.wav'
            with wave.open(str(path), 'wb') as wav:
                wav.setnchannels(1)
                wav.setsampwidth(1)
                wav.setframerate(8000)
                wav.writeframes(bytes([128]) * 28)
            source = root / 'game.maco'
            source.write_text('ASSET sound 1 "large.wav";\n')
            with patch.object(audio, 'SPU_RAM_END', audio.SPU_RAM_START + 63):
                with patch('sys.argv', ['make_ps1_audio_header.py', str(source), str(root / 'audio.h')]):
                    with self.assertRaisesRegex(ValueError, 'SPU RAM'):
                        audio.main()


if __name__ == '__main__':
    unittest.main()
