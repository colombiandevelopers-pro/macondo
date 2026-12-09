# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Tests for the Macondo Nano build path and the Vectrex cartridge output."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

from build_nano import NanoError, build_vectrex, validate  # noqa: E402
from native_aot import Program  # noqa: E402


def empty_blueprints():
    return [(0xFFFF, 0xFFFF, 0)] * 16


def program(words, blueprints=None, entry=0, texts=None, variables=None):
    return Program(33, entry, words, blueprints or empty_blueprints(), [], texts or [],
                   variables or [], [])


class Validation(unittest.TestCase):
    def test_minimal_world_is_accepted(self):
        used = validate(program([0x01010001, 0x22000000]), 'vectrex')
        self.assertIn('LOADI', used)
        self.assertIn('RET', used)

    def test_unsupported_opcode_is_rejected(self):
        # ARRAY_LOAD (68) is outside the Nano subset.
        with self.assertRaises(NanoError):
            validate(program([0x44000000, 0x22000000]), 'vectrex')

    def test_invalid_variable_is_rejected(self):
        # LOAD_VAR r0, var 99
        with self.assertRaises(NanoError):
            validate(program([0x1D630000, 0x22000000]), 'vectrex')

    def test_undeclared_spawn_is_rejected(self):
        # SPAWN blueprint 0 when the blueprint table says it is undefined.
        with self.assertRaises(NanoError):
            validate(program([0x10000100, 0x22000000]), 'vectrex')

    def test_spawn_of_declared_blueprint_is_accepted(self):
        blueprints = [(0xFFFF, 0xFFFF, 1)] + [(0xFFFF, 0xFFFF, 0)] * 15
        validate(program([0x10000100, 0x22000000], blueprints), 'vectrex')

    def test_intellivision_accepts_four_entity_types(self):
        blueprints = [(0xFFFF, 0xFFFF, 1)] * 4 + [(0xFFFF, 0xFFFF, 0)] * 12
        validate(program([], blueprints), 'intv')

    def test_intellivision_rejects_a_fifth_entity_type(self):
        blueprints = [(0xFFFF, 0xFFFF, 1)] * 5 + [(0xFFFF, 0xFFFF, 0)] * 11
        with self.assertRaises(NanoError):
            validate(program([], blueprints), 'intv')

    def test_intellivision_accepts_register_r8(self):
        # LOADI R8, 1
        validate(program([0x01080001]), 'intv')

    def test_atari2600_rejects_register_r8(self):
        # LOADI R8, 1; the 6502 runtime only keeps R0-R7.
        with self.assertRaises(NanoError):
            validate(program([0x01080001]), 'atari2600')


class VectrexRom(unittest.TestCase):
    def test_header_and_size(self):
        p = program([0x01010001, 0x22000000])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'test.vec'
            data = build_vectrex(p, output)
            self.assertEqual(data[:2], b'\x67\x20')
            self.assertLessEqual(len(data), 0x8000)
            self.assertEqual(output.read_bytes(), data)
            # The program words are stored big-endian after the kernel.
            self.assertIn(bytes.fromhex('01 01 00 01'), data)

    def test_text_is_uppercased_and_terminated(self):
        p = program([0x22000000], texts=[(0, 'hello\nworld')])
        with tempfile.TemporaryDirectory() as directory:
            data = build_vectrex(p, Path(directory) / 'text.vec')
        self.assertIn(b'HELLO WORLD\x80', data)


if __name__ == '__main__':
    unittest.main(verbosity=2)
