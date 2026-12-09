# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Encoding tests for the in-house 6809 assembler used by the Vectrex port."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from nanoasm.asm6809 import Assembler, AsmError  # noqa: E402


def asm(source: str, origin: int = 0) -> bytes:
    return Assembler().assemble(source, origin).data


class Encodings(unittest.TestCase):
    def check(self, source: str, expected: str):
        self.assertEqual(asm(source).hex(' ').upper(), expected)

    def test_immediate_and_memory(self):
        self.check('lda #$12', '86 12')
        self.check('lda $1234', 'B6 12 34')
        self.check('lda <$12', '96 12')
        self.check('ldb #0', 'C6 00')
        self.check('sta $C880', 'B7 C8 80')
        self.check('clr $C823', '7F C8 23')
        self.check('addd #1000', 'C3 03 E8')
        self.check('std ,y', 'ED A4')
        self.check('ldy #$4000', '10 8E 40 00')

    def test_indexed(self):
        self.check('lda ,x', 'A6 84')
        self.check('lda 0,x', 'A6 84')
        self.check('lda 5,x', 'A6 05')
        self.check('lda -16,x', 'A6 10')
        self.check('lda 200,x', 'A6 89 00 C8')
        self.check('lda ,x+', 'A6 80')
        self.check('lda ,x++', 'A6 81')
        self.check('lda ,-x', 'A6 82')
        self.check('lda ,--x', 'A6 83')
        self.check('lda b,x', 'A6 85')
        self.check('lda d,x', 'A6 8B')
        self.check('lda ,y', 'A6 A4')
        self.check('lda [5,x]', 'A6 94 05')
        self.check('jmp [$1234]', '6E 9F 12 34')

    def test_control_flow(self):
        self.check('jsr $F192', 'BD F1 92')
        self.check('jmp $F354', '7E F3 54')
        self.check('rts', '39')
        self.check('mul', '3D')
        self.check('clra', '4F')
        self.check('pshs a,b,x', '34 16')
        self.check('puls pc', '35 80')
        self.check('pshs d', '34 06')
        self.check('tfr x,d', '1F 10')
        self.check('leax 1,x', '30 01')
        self.check('leay d,y', '31 AB')

    def test_branches(self):
        # start at 0: BRA +0 (to itself) is 20 FE.
        self.check('start: bra start', '20 FE')
        # LBRA to the following byte after the 3-byte instruction is 16 00 00.
        self.check('lbra next\nnext: nop', '16 00 00 12')

    def test_labels_and_expressions(self):
        source = '''
        org $100
base    equ $D000
start:  lda #<base
        lda #>base
        ldx #(base+4)
        fdb base, start
        '''
        self.assertEqual(Assembler().assemble(source, 0x100).data.hex(' ').upper(),
                         '86 00 86 D0 8E D0 04 D0 00 01 00')

    def test_data_directives(self):
        source = '''
        org $10
        fcb 1,2,3
        fdb $1234
        fcc "AB"
        rmb 2
        '''
        self.assertEqual(asm(source).hex(' ').upper(), '00 ' * 16 + '01 02 03 12 34 41 42 00 00')

    def test_local_labels(self):
        source = '''
a:      bra @done
        nop
@done:  rts
b:      bra @done
        nop
@done:  rts
        '''
        data = asm(source)
        # Each block is BRA +1 over a NOP, then RTS, so both @done labels resolve.
        self.assertEqual(data.hex(' ').upper(), '20 01 12 39 20 01 12 39')

    def test_out_of_range_branch_reports_use_long(self):
        with self.assertRaises(AsmError):
            asm('bra far\n' + 'nop\n' * 200 + 'far: rts')

    def test_org_moves_forward(self):
        self.assertEqual(asm('org $10\nfcb $AA').hex(' ').upper(),
                         '00 ' * 16 + 'AA')


if __name__ == '__main__':
    unittest.main(verbosity=2)
