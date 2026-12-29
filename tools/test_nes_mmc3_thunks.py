# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Tests for the experimental MMC3 fixed-bank event thunk generator."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import emulator_paths
from nes_mmc3_thunks import EventThunk, emit_event_thunks

ROOT = Path(__file__).resolve().parent.parent
CA65 = emulator_paths.config_path('cc65', default='.toolchain/cc65') / 'bin' / ('ca65.exe' if os.name == 'nt' else 'ca65')


class ThunkGenerationTests(unittest.TestCase):
    def test_emits_fastcall_argument_and_bank_sequence(self):
        source = emit_event_thunks([
            EventThunk('maco_event_update', 'maco_ev_update', 1),
            EventThunk('maco_event_create', 'maco_ev_create', 2),
        ], segment='GAMECODE')
        self.assertIn('.segment "GAMECODE"', source)
        self.assertIn('.import _maco_ev_update', source)
        self.assertIn('.import _maco_ev_create', source)
        self.assertIn('.export _maco_event_update', source)
        self.assertEqual(source.count('sta _maco_mmc3_event_arg'), 2)
        self.assertIn('    lda #1\n    ldx #<_maco_ev_update\n    ldy #>_maco_ev_update\n'
                      '    jmp _maco_mmc3_call_event', source)
        self.assertIn('    lda #2\n    ldx #<_maco_ev_create\n    ldy #>_maco_ev_create',
                      source)
        self.assertTrue(source.endswith('\n'))

    def test_rejects_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, 'identifier'):
            emit_event_thunks([EventThunk('bad-name', 'target', 1)])
        with self.assertRaisesRegex(ValueError, 'identifier'):
            emit_event_thunks([EventThunk('ok', '1bad', 1)])
        with self.assertRaisesRegex(ValueError, 'outside'):
            emit_event_thunks([EventThunk('ok', 'target', 64)])
        with self.assertRaisesRegex(ValueError, 'outside'):
            emit_event_thunks([EventThunk('ok', 'target', True)])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            emit_event_thunks([EventThunk('ok', 'a', 1), EventThunk('ok', 'b', 2)])
        with self.assertRaisesRegex(ValueError, 'segment'):
            emit_event_thunks([], segment='bad segment')

    @unittest.skipUnless(CA65.is_file(), 'ca65 is not installed')
    def test_generated_source_assembles_for_nes(self):
        source = emit_event_thunks([
            EventThunk('maco_event_update', 'maco_ev_update', 1),
            EventThunk('maco_event_create', 'maco_ev_create', 2),
        ])
        with tempfile.TemporaryDirectory(prefix='maco-thunks-') as name:
            folder = Path(name)
            asm, obj = folder / 'thunks.s', folder / 'thunks.o'
            asm.write_text(source, encoding='ascii')
            env = os.environ.copy()
            cc65_home = emulator_paths.config_path('cc65', default='.toolchain/cc65')
            env['CC65_HOME'] = str(cc65_home)
            path = shutil.which('ca65', path=str(CA65.parent)) or str(CA65)
            subprocess.run([path, '-t', 'nes', '-o', str(obj), str(asm)],
                           cwd=ROOT, env=env, check=True)
            self.assertGreater(obj.stat().st_size, 0)


if __name__ == '__main__':
    unittest.main()
