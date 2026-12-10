# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""SDK-independent checks for the five stage-one console ports."""
import json
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

import build_console_ports as console
import build_port
import bootstrap_console_sdks as bootstrap
import setup_dreamcast_sdk as dreamcast

ROOT = Path(__file__).resolve().parent.parent
COMPILER = os.environ.get('MACO_TEST_COMPILER')
CC = os.environ.get('MACO_TEST_CC') or shutil.which('gcc')


def pcode(port='n64', count=1):
    data = bytearray(console.DISK_HEADER_SIZE + count * 4)
    struct.pack_into('<IHBBHHH', data, 0, 0x4D434D32, count, console.PORTS[port]['id'], 0, 0, 0, 0)
    return data


class ValidationTests(unittest.TestCase):
    def test_all_target_ids_are_appended(self):
        self.assertEqual([x['id'] for x in console.PORTS.values()], [7, 8, 9, 10, 11])
        for port in console.PORTS:
            console.validate_pcode(pcode(port), port)

    def test_truncated_wrong_target_and_extra_data(self):
        for data in (b'', pcode()[:-1], pcode() + b'extra', pcode('saturn')):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                console.validate_pcode(data, 'n64')

    def test_bad_entry_and_asset_count_are_rejected(self):
        for offset in (8, 10):
            data = pcode()
            struct.pack_into('<H', data, offset, 97 if offset == 10 else 1)
            with self.assertRaises(ValueError):
                console.validate_pcode(data, 'n64')

    def test_neo_geo_code_budget(self):
        console.validate_pcode(pcode('neogeo', 2048), 'neogeo')
        with self.assertRaisesRegex(ValueError, '2048'):
            console.validate_pcode(pcode('neogeo', 2049), 'neogeo')

    def test_bootstrap_pins_source_revisions(self):
        for repo, revision in bootstrap.SDKS.values():
            self.assertIn('/', repo)
            self.assertRegex(revision, r'^[0-9a-f]{40}$')

    def test_unmanaged_project_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            compiled = root / 'game.pcode'
            compiled.write_bytes(pcode())
            project = root / 'user.project'
            project.mkdir()
            original = project / 'Makefile'
            original.write_text('user work\n')
            config = build_port.Config(ROOT / 'maco.config')
            with self.assertRaisesRegex(ValueError, 'unmanaged'):
                console.prepare(config, 'n64', root / 'game.maco', compiled, project)
            self.assertEqual(original.read_text(), 'user work\n')

    def test_native_failure_does_not_replace_previous_output(self):
        for port in ('jaguar', 'neogeo'):
            with tempfile.TemporaryDirectory() as name:
                root = Path(name)
                (root / 'maco.config').write_text('[common]\n')
                config = build_port.Config(root / 'maco.config')
                # Use real engine sources but temporary generated output.
                config.root = ROOT
                compiled = root / 'game.pcode'
                compiled.write_bytes(pcode(port))
                output = root / ('game' + console.PORTS[port]['suffix'])
                output.write_bytes(b'previous user output')
                with unittest.mock.patch.object(console, 'prepare') as prepare, \
                        unittest.mock.patch.object(console, 'build_m68k', side_effect=ValueError('native tool failed')):
                    with self.assertRaisesRegex(ValueError, 'native tool failed'):
                        console.build(config, port, root / 'game.maco', compiled, output, Mock(), build_port.BuildError)
                    prepare.assert_called_once()
                self.assertEqual(output.read_bytes(), b'previous user output')


class DreamcastEnvironmentTests(unittest.TestCase):
    def test_paths_are_relative_to_the_environment_file(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name) / '.toolchain/console-ports'
            kos, sh, arm = base / 'dreamcast', base / 'sh4-toolchain/sh-elf', base / 'arm-dc-toolchain/arm-eabi'
            text = dreamcast.environment_text(base / 'dreamcast-macondo.env', kos, sh, arm)
            self.assertIn('MACONDO_DC_BASE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"\n', text)
            self.assertIn('export KOS_BASE="$MACONDO_DC_BASE/dreamcast"\n', text)
            self.assertIn('export KOS_CC_BASE="$MACONDO_DC_BASE/sh4-toolchain/sh-elf"\n', text)
            self.assertIn('export DC_ARM_BASE="$MACONDO_DC_BASE/arm-dc-toolchain/arm-eabi"\n', text)
            self.assertIn('export KOS_GENROMFS="$MACONDO_DC_BASE/dreamcast/utils/genromfs/genromfs"\n', text)
            self.assertNotIn(Path(name).as_posix(), text)

    def test_tools_outside_the_tree_stay_absolute(self):
        with tempfile.TemporaryDirectory() as name:
            base = Path(name) / '.toolchain/console-ports'
            outside = Path(name) / 'external/kos'
            text = dreamcast.environment_text(base / 'dreamcast-macondo.env', outside,
                                              base / 'sh4-toolchain/sh-elf', base / 'arm-dc-toolchain/arm-eabi')
            self.assertIn('export KOS_BASE=' + shlex.quote(dreamcast.shell_path(outside)) + '\n', text)


@unittest.skipUnless(COMPILER, 'Set MACO_TEST_COMPILER to a freshly built macoc')
class IntegrationTests(unittest.TestCase):
    def test_sdk_free_project_and_pcode_for_every_console(self):
        with tempfile.TemporaryDirectory(prefix='maco console ') as name:
            root = Path(name)
            for port, profile in console.PORTS.items():
                compiled = root / (port + '.pcode')
                result = subprocess.run([COMPILER, '--port', port, str(ROOT / 'examples/console_smoke/main.maco'), str(compiled)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(compiled.read_bytes()[6], profile['id'])
                project = root / (port + '.project')
                result = subprocess.run([COMPILER, '--port', port, str(ROOT / 'examples/console_smoke/main.maco'), str(project)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual((project / 'game.pcode').read_bytes(), compiled.read_bytes())
                self.assertEqual(json.loads((project / 'port.json').read_text())['port'], port)
                self.assertTrue((project / 'src/backend.c').is_file())
                self.assertTrue((project / 'Makefile').is_file())

    @unittest.skipUnless(CC, 'Set MACO_TEST_CC to a native C99 compiler')
    def test_vm_input_and_hal_on_host(self):
        with tempfile.TemporaryDirectory(prefix='maco console VM ') as name:
            root = Path(name)
            compiled = root / 'smoke.pcode'
            result = subprocess.run([COMPILER, '--port', 'n64', str(ROOT / 'examples/console_smoke/main.maco'), str(compiled)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            from make_console_assets import compile_assets
            compile_assets(ROOT / 'examples/console_smoke/main.maco', compiled.read_bytes(), root, 'n64')
            runner = root / ('test.exe' if os.name == 'nt' else 'test')
            # Compile the exact shared HAL/VM, not a second VM implementation.
            args = [CC, '-std=c99', '-Wall', '-Wextra', '-Werror', '-DMACONDO_EXPERIMENTAL_CONSOLE',
                    '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE', '-I' + str(ROOT), '-I' + str(root),
                    str(ROOT / 'tools/test_console_runtime.c'), str(ROOT / 'src/ports/common/hal_console.c'),
                    str(ROOT / 'src/vm/vm.c'), str(ROOT / 'src/vm/pcode_memory.c'),
                    str(ROOT / 'src/ports/common/audio.c'), '-o', str(runner)]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            result = subprocess.run([str(runner), str(compiled)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == '__main__':
    unittest.main()
