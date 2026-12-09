#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Unit tests for the native ROM LZ block format and resource packing."""
import random
import unittest

from rom_compress import (BLOCK_SIZE, compress_block, compress_chunks,
                          decompress_block, worth_compressing)


class RomCompressTests(unittest.TestCase):
    def test_roundtrips_random_and_repetitive_blocks(self):
        cases = [
            bytes(range(256)),
            b'\0' * 256,
            b'ab' * 128,
            bytes(random.Random(7).randrange(256) for _ in range(256)),
            bytes((index // 8) & 3 for index in range(256)),
        ]
        for raw in cases:
            with self.subTest(raw=raw[:8]):
                packed = compress_block(raw)
                self.assertEqual(decompress_block(packed, len(raw)), raw)

    def test_roundtrips_partial_and_empty_blocks(self):
        for raw in (b'', b'x', b'abc', b'tile' * 37):
            packed = compress_block(raw)
            self.assertEqual(decompress_block(packed, len(raw)), raw)

    def test_chunks_keep_independent_history(self):
        raw = (b'\x01\x02\x03\x04' * 200) + (b'\x10\x20\x30' * 50)
        blob, chunks = compress_chunks(raw, BLOCK_SIZE)
        self.assertGreater(len(chunks), 1)
        output = bytearray()
        for offset, packed, out in chunks:
            output.extend(decompress_block(blob[offset:offset + packed], out))
        self.assertEqual(bytes(output), raw)

    def test_compression_only_when_total_smaller(self):
        repetitive = b'\0' * 4096
        blob, chunks = compress_chunks(repetitive)
        self.assertTrue(worth_compressing(len(repetitive), blob, chunks))
        noisy_rng = random.Random(11)
        noisy = bytes(noisy_rng.randrange(256) for _ in range(256))
        blob, chunks = compress_chunks(noisy)
        self.assertFalse(worth_compressing(len(noisy), blob, chunks))

    def test_decoder_is_available_to_the_console_layers(self):
        header = (__import__('pathlib').Path(__file__).resolve().parent.parent
                  / 'src/ports/native/maco_compress.h')
        text = header.read_text(encoding='ascii')
        self.assertIn('maco_lz_decompress', text)
        self.assertIn('maco_lz_expand', text)
        self.assertIn('MacoRomChunk', text)


if __name__ == '__main__':
    unittest.main()
