# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for the experimental native GB/NES lowering."""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import native_8bit as native


def inst(op, a=0, b=0, c=0):
    return op << 24 | a << 16 | b << 8 | c


def fixture(words, port='gb', value=0):
    header = bytearray(native.HEADER_SIZE)
    struct.pack_into('<IHBBHHH', header, 0, 0x4d434d32, len(words), {'gb': 12, 'nes': 13}[port], 0, 0, 0, 0)
    struct.pack_into('<H', header, native.VARIABLE_COUNT_OFFSET, 1)
    struct.pack_into('<HBB', header, native.VARIABLE_OFFSET, 0, 1, 1)
    struct.pack_into('<i', header, native.VARIABLE_OFFSET + 36, value)
    return header + struct.pack('<' + 'I' * len(words), *words)


class LoweringTests(unittest.TestCase):
    def test_native_scalar_and_forward_branch(self):
        # v0 = 32767 + 1; if (v0 < 0) v0 = 7
        words = [inst(28, 1, 0), inst(1, 2, 0, 1), inst(3, 1, 1, 2),
                 inst(29, 0, 1), inst(28, 0, 0), inst(1, 1), inst(11, 0, 0, 1),
                 inst(15, 0, 0, 10), inst(1, 1, 0, 7), inst(29, 0, 1), inst(34)]
        for port in ('gb', 'nes'):
            with self.subTest(port=port):
                result = native.generate(fixture(words, port, 32767), port)
                self.assertIn('if (!r0) goto L10;', result)
                self.assertNotIn('switch (', result)
                cc = os.environ.get('CC') or shutil.which('gcc')
                if not cc:
                    continue
                # Run exactly the generated WORLD code with a host C compiler.
                body = result[:result.index('void main(void)')].replace('#include <gb/gb.h>', '').replace('#include "neslib.h"', '')
                body += 'int main(void) { maco_world(); return v0 == 7 ? 0 : 1; }\n'
                with tempfile.TemporaryDirectory() as name:
                    source, binary = Path(name) / 'test.c', Path(name) / 'test.exe'
                    source.write_text(body, encoding='ascii')
                    subprocess.run([cc, '-std=c99', str(source), '-o', str(binary)], check=True)
                    subprocess.run([str(binary)], check=True)

    def test_rejects_unsupported_and_malformed_programs(self):
        with self.assertRaisesRegex(ValueError, 'SPAWN.*not supported'):
            native.generate(fixture([inst(16), inst(34)]), 'gb')
        with self.assertRaisesRegex(ValueError, 'backward jump'):
            native.generate(fixture([inst(0), inst(14), inst(34)]), 'gb')
        with self.assertRaisesRegex(ValueError, 'target does not match'):
            native.generate(fixture([inst(34)]), 'nes')
        with self.assertRaisesRegex(ValueError, 'invalid intermediate'):
            native.generate(fixture([inst(34)]) + b'garbage', 'gb')
        with self.assertRaisesRegex(ValueError, 'invalid register'):
            native.generate(fixture([inst(1, 16), inst(34)]), 'gb')
        with self.assertRaisesRegex(ValueError, 'invalid variable'):
            native.generate(fixture([inst(28, 0, 1), inst(34)]), 'gb')
        data = fixture([inst(34)])
        data[14 + 4] = 1
        with self.assertRaisesRegex(ValueError, 'entities'):
            native.generate(data, 'gb')


if __name__ == '__main__':
    unittest.main()
