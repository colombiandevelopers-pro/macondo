# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for the shared native GB/NES exporter."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from native_aot import VAR_INT_ARRAY
from native_small_console import write_program


class SmallConsoleTests(unittest.TestCase):
    def prepare(self, folder, port, variables):
        program = SimpleNamespace(variables=variables, assets=[])
        cells = max(((int(value) & 0xffff) + ((int(value) >> 16) & 0xffff)
                     for _, _, kind, _, value in variables if kind == VAR_INT_ARRAY), default=1)
        translator = SimpleNamespace(array_cells=cells)
        with patch('native_small_console.generate', return_value=('', program, translator)) as generate, \
             patch('native_small_console.build', return_value=''):
            write_program(b'', port, folder / 'source.maco', folder / 'game.c')
            self.assertEqual(generate.call_args.kwargs['max_array_cells'], 64)

    def test_small_console_uses_small_runtime_array_pool(self):
        for port in ('gb', 'nes'):
            with self.subTest(port=port), tempfile.TemporaryDirectory() as temp:
                folder = Path(temp)
                self.prepare(folder, port, [])
                config = (folder / 'maco_config.h').read_text(encoding='ascii')
                self.assertIn('#define MACONDO_LOW_RESOURCE 1', config)
                self.assertEqual('MACO_MONO_GB' in config, port == 'gb')

    def test_array_pool_matches_declared_array_size(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            self.prepare(folder, 'gb', [(0, 1, VAR_INT_ARRAY, 'a', (12 << 16) | 0)])
            config = (folder / 'maco_config.h').read_text(encoding='ascii')
            self.assertIn('#define MACONDO_ARRAY_CELLS 12', config)


if __name__ == '__main__':
    unittest.main()
