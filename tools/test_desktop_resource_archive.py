# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Tests for the compressed/deduplicated desktop resource archive format."""
import struct
import sys
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from embed_desktop_resources import (ASSET_FONT, ASSET_MUSIC, ASSET_NATIVE_LIBRARY,
                                     ASSET_SOUND, ASSET_SPRITE, ASSET_TILE,
                                     ASSET_TILED, OP_NAMES, build_archive,
                                     referenced_asset_keys)  # noqa: E402


class DesktopResourceArchiveTests(unittest.TestCase):
    def test_resource_scan_keeps_dynamic_graphs_and_drops_unreferenced_types(self):
        opcode = {name: op for op, name in OP_NAMES.items()}
        def word(name, a=0, b=0, c=0):
            return (opcode[name] << 24) | (a << 16) | (b << 8) | c
        program = SimpleNamespace(
            assets=[(1, ASSET_SPRITE, 'a'), (2, ASSET_SPRITE, 'b'),
                    (3, ASSET_SOUND, 's'), (4, ASSET_MUSIC, 'm'),
                    (5, ASSET_TILED, 'map'), (6, ASSET_TILE, 'tile'),
                    (7, ASSET_FONT, 'font')],
            words=[word('PLAY_SOUND', 3), word('SET_TILEMAP', 5), word('SET_FONT', 7)])
        used = referenced_asset_keys(program)
        self.assertEqual(used, {(3, ASSET_SOUND), (5, ASSET_TILED),
                                 (6, ASSET_TILE), (7, ASSET_FONT)})

        program.words.append(word('SET_PROP', 2, 0))
        used = referenced_asset_keys(program)
        self.assertIn((1, ASSET_SPRITE), used)
        self.assertIn((2, ASSET_SPRITE), used)

        program.assets.append((8, ASSET_NATIVE_LIBRARY, 'plugin'))
        self.assertEqual(referenced_asset_keys(program), {(ident, kind) for ident, kind, _ in program.assets})

    def test_legacy_runtime_uses_inline_mcres002_payloads(self):
        data = b'legacy audio stream ' * 128
        archive, original_size, stored_size = build_archive(
            [('music.wav', 'music.wav', data)], version='v2')
        self.assertEqual(archive[:8], b'MCRES002')
        source_len, path_len, compressed_len, raw_len = struct.unpack_from('<HHQQ', archive, 12)
        cursor = 32 + source_len + path_len
        self.assertEqual(raw_len, len(data))
        self.assertEqual(zlib.decompress(archive[cursor:cursor + compressed_len], -15), data)
        self.assertEqual(original_size, len(data))
        self.assertEqual(stored_size, compressed_len)

    def test_compresses_only_when_smaller_and_deduplicates_payloads(self):
        repeated = b'level data repeated ' * 256
        incompressible = bytes(range(256))
        entries = [
            ('tiles/a.bin', 'assets/a.bin', repeated),
            ('tiles/b.bin', 'assets/b.bin', repeated),
            ('sound.raw', 'assets/sound.raw', incompressible),
        ]
        archive, original_size, stored_size = build_archive(entries)
        self.assertEqual(archive[:8], b'MCRES003')
        self.assertEqual(original_size, len(repeated) * 2 + len(incompressible))

        records = []
        cursor = 12
        for _ in entries:
            source_len, path_len, flags, offset, stored_len, raw_len = struct.unpack_from(
                '<HHIQQQ', archive, cursor)
            cursor += 32
            source = archive[cursor:cursor + source_len]
            cursor += source_len
            path = archive[cursor:cursor + path_len]
            cursor += path_len
            records.append((source, path, flags, offset, stored_len, raw_len))
            if not (flags & 2):
                self.assertEqual(offset, cursor)
                cursor += stored_len

        first, second, third = records
        self.assertTrue(first[2] & 1)
        self.assertFalse(first[2] & 2)
        self.assertTrue(second[2] & 2)
        self.assertEqual(first[3], second[3])
        self.assertEqual(first[4], second[4])
        self.assertFalse(third[2] & 1)
        self.assertEqual(third[4], third[5])
        self.assertLess(stored_size, original_size)
        self.assertEqual(zlib.decompress(archive[first[3]:first[3] + first[4]], -15), repeated)
        self.assertEqual(archive[third[3]:third[3] + third[4]], incompressible)


if __name__ == '__main__':
    unittest.main()
