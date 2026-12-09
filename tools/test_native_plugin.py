# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compile a real shared library, script and headless VM to test ABI v1."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CC = Path(os.environ.get('MACO_TEST_CC', ROOT / '.toolchain/mingw/mingw64/bin/gcc.exe')) if os.name == 'nt' else Path(os.environ.get('MACO_TEST_CC', '/usr/bin/cc'))
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')


@unittest.skipUnless(CC.is_file() and COMPILER.is_file(), 'build macoc and supply MACO_TEST_CC')
class NativePluginTests(unittest.TestCase):
    def run_cmd(self, *args):
        result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_vm_calls_real_library_and_missing_library_fails(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='plugin-test-') as name:
            root = Path(name)
            suffix = '.dll' if os.name == 'nt' else '.dylib' if os.sys.platform == 'darwin' else '.so'
            library = root / ('sample' + suffix)
            plugin = root / 'plugin.c'
            plugin.write_text('''#include "native_plugin.h"
static int16_t call(void* p, uint8_t op, int16_t a, int16_t b) { (void)p; return (int16_t)(op + a * b); }
static const MacondoPluginV1 api = {1, sizeof(MacondoPluginV1), 0, 0, call};
MACONDO_PLUGIN_EXPORT const MacondoPluginV1* macondo_plugin_v1(void) { return &api; }
''')
            args = [CC, '-std=c99', '-shared', '-I' + str(ROOT / 'src/vm'), plugin, '-o', library]
            if os.name != 'nt': args.insert(2, '-fPIC')
            self.run_cmd(*args)
            script, pcode = root / 'game.maco', root / 'game.pcode'
            script.write_text(f'import "{library.name}";\nint result=0;\nWORLD {{\nnative_call(0, 2, 1 + 3, 5 + 2, result);\n}}\n')
            self.run_cmd(COMPILER, script, pcode)
            runner = root / ('runner.exe' if os.name == 'nt' else 'runner')
            args = [CC, '-std=c99', '-DMACONDO_NATIVE_PLUGINS', ROOT / 'tools/test_native_plugin_runner.c',
                    ROOT / 'src/vm/vm.c', ROOT / 'src/vm/native_plugin.c', '-o', runner]
            if os.name != 'nt' and os.sys.platform != 'darwin': args.append('-ldl')
            self.run_cmd(*args)
            self.run_cmd(runner, pcode, 'ok')
            library.rename(root / ('hidden' + suffix))
            self.run_cmd(runner, pcode, 'missing')
            plugin.write_text(plugin.read_text().replace('{1, sizeof(MacondoPluginV1)', '{99, sizeof(MacondoPluginV1)'))
            bad_args = [CC, '-std=c99', '-shared', '-I' + str(ROOT / 'src/vm'), plugin, '-o', library]
            if os.name != 'nt': bad_args.insert(2, '-fPIC')
            self.run_cmd(*bad_args)
            self.run_cmd(runner, pcode, 'missing')
            if os.name == 'nt':
                import shutil
                example = ROOT / 'examples/hard/chipmunk_game'
                shutil.copyfile(example / 'chipmunk_game.dll', root / 'chipmunk_game.dll')
                shutil.copyfile(example / 'menu_helpers.dll', root / 'menu_helpers.dll')
                self.run_cmd(COMPILER, '--port', 'windows', example / 'main.maco', pcode)
                self.run_cmd(runner, pcode, 'chipmunk')

    def test_named_symbols_from_two_libraries_and_missing_symbol(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='plugin-alias-') as name:
            root = Path(name)
            suffix = '.dll' if os.name == 'nt' else '.dylib' if os.sys.platform == 'darwin' else '.so'
            for i, body in enumerate(('a+b+*(int *)p', 'a*b+*(int *)p')):
                source = root / f'lib{i}.c'
                source.write_text('''#include "native_plugin.h"
#include <stdlib.h>
static void *create(void) { int *p = malloc(sizeof(*p)); if (p) *p = BIAS; return p; }
static void destroy(void *p) { free(p); }
static int16_t legacy(void *p,uint8_t op,int16_t a,int16_t b) {(void)p;(void)op;(void)a;(void)b;return 0;}
static const MacondoPluginV1 api = {1, sizeof(MacondoPluginV1), create, destroy, legacy};
MACONDO_PLUGIN_EXPORT const MacondoPluginV1* macondo_plugin_v1(void) {return &api;}
MACONDO_PLUGIN_EXPORT int16_t shared_name(void *p,int16_t a,int16_t b) {return (int16_t)(BODY);}
'''.replace('BODY', body).replace('BIAS', str(i + 1)))
                cmd = [CC, '-std=c99', '-shared', '-I' + str(ROOT/'src/vm'), source, '-o', root / f'lib{i}{suffix}']
                if os.name != 'nt': cmd.insert(2, '-fPIC')
                self.run_cmd(*cmd)
            script, pcode = root/'main.maco', root/'game.pcode'
            source = f'''import "lib0{suffix}";
import "lib1{suffix}";
native_function sum(0, "shared_name");
native_function product(1, "shared_name");
int result=0;
WORLD {{
    sum(0, 0);
    if (sum(1, 1) == 3) {{
        result = sum(product(1, 1), 3) + product(3, 7);
    }}
}}
'''
            script.write_text(source)
            self.run_cmd(COMPILER, script, pcode)
            runner = root / ('runner.exe' if os.name == 'nt' else 'runner')
            args = [CC, '-std=c99', '-DMACONDO_NATIVE_PLUGINS', ROOT/'tools/test_native_plugin_runner.c',
                    ROOT/'src/vm/vm.c', ROOT/'src/vm/native_plugin.c', '-o', runner]
            if os.name != 'nt' and os.sys.platform != 'darwin': args.append('-ldl')
            self.run_cmd(*args)
            self.run_cmd(runner, pcode, 'ok')
            script.write_text(source.replace('product(1, "shared_name")', 'product(1, "missing_symbol")'))
            self.run_cmd(COMPILER, script, pcode)
            result = self.run_cmd(runner, pcode, 'missing')
            self.assertIn('missing_symbol', result.stderr)

    def test_chipmunk_modules_compile_without_immediate_sprite_draws(self):
        from native_aot import parse_pcode, _NAMES
        example = ROOT / 'examples/hard/chipmunk_game'
        modules = example / 'modules'
        for name in ('menu.maco', 'bounce.maco', 'stack.maco', 'joints.maco',
                     'sensors.maco', 'filters.maco', 'entities.maco', 'scene_common.maco'):
            self.assertTrue((modules / name).is_file(), name)
        with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='chipmunk-modules-') as name:
            pcode = Path(name) / 'game.pcode'
            self.run_cmd(COMPILER, '--port', 'windows', example / 'main.maco', pcode)
            ops = [word >> 24 for word in parse_pcode(pcode.read_bytes()).words]
            self.assertNotIn(_NAMES.index('DRAW_SPRITE'), ops)
            self.assertGreaterEqual(ops.count(_NAMES.index('SPAWN')), 3)

    def test_chipmunk_example_physics(self):
        import ctypes
        folder = ROOT / 'examples/hard/chipmunk_game'
        library = folder / 'chipmunk_game.dll'
        if os.name != 'nt' or not library.exists():
            self.skipTest('the prebuilt example DLL is for Windows')
        dll = ctypes.CDLL(str(library))
        create = ctypes.CFUNCTYPE(ctypes.c_void_p)
        destroy = ctypes.CFUNCTYPE(None, ctypes.c_void_p)
        call = ctypes.CFUNCTYPE(ctypes.c_int16, ctypes.c_void_p, ctypes.c_uint8, ctypes.c_int16, ctypes.c_int16)
        class Api(ctypes.Structure):
            _fields_ = [('version', ctypes.c_uint32), ('size', ctypes.c_uint32),
                        ('create', create), ('destroy', destroy), ('call', call)]
        dll.macondo_plugin_v1.restype = ctypes.POINTER(Api)
        api = dll.macondo_plugin_v1().contents
        state = api.create()
        self.assertTrue(state)
        for name in ('lab_open', 'lab_step', 'lab_x', 'lab_y', 'lab_count', 'lab_sprite', 'lab_metric', 'lab_link_x'):
            func = getattr(dll, name)
            func.argtypes = [ctypes.c_void_p, ctypes.c_int16, ctypes.c_int16]
            func.restype = ctypes.c_int16
        try:
            for scene in range(1, 6):
                self.assertEqual(dll.lab_open(state, scene, 0), 1)
                self.assertGreaterEqual(dll.lab_count(state, 0, 0), 4)
                self.assertEqual(dll.lab_x(state, -1, 0), -1)
                if scene == 3:
                    self.assertEqual(dll.lab_metric(state, 5, 0), 5)
                    self.assertNotEqual(dll.lab_link_x(state, 0, 0), -1)
                if scene == 5:
                    platform = dll.lab_count(state, 0, 0) - 1
                    before = dll.lab_x(state, platform, 0)
                saw_point = saw_ray = False
                for _ in range(180):
                    dll.lab_step(state, 0, 0)
                    saw_point |= bool(dll.lab_metric(state, 2, 0))
                    saw_ray |= bool(dll.lab_metric(state, 3, 0))
                if scene != 3: self.assertGreater(dll.lab_metric(state, 0, 0), 0, scene)
                if scene == 3:
                    before = dll.lab_x(state, 4, 0)
                    for _ in range(60): dll.lab_step(state, 1, 0)
                    self.assertGreater(abs(dll.lab_x(state, 4, 0) - before), 2)
                if scene == 4:
                    self.assertGreater(dll.lab_metric(state, 1, 0), 0)
                    self.assertTrue(saw_point)
                    self.assertTrue(saw_ray)
                if scene == 5:
                    self.assertEqual(dll.lab_metric(state, 4, 0), 0)
                    self.assertNotEqual(dll.lab_x(state, platform, 0), before)
            self.assertEqual(dll.lab_open(state, 0, 0), 1)
            self.assertEqual(dll.lab_count(state, 0, 0), 0)
        finally:
            api.destroy(state)

    def test_reject_unsupported_target_and_invalid_calls(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='plugin-test-') as name:
            root = Path(name)
            script, output = root / 'game.maco', root / 'game.pcode'
            guarded = '#if MACONDO_WIN\nimport "test.dll";\nnative_function foo(0, "symbol");\n#endif\nWORLD {}\n'
            script.write_text(guarded)
            self.run_cmd(COMPILER, '--port', 'ps1', script, output)
            for source, port in [
                ('import "test.dll";\nWORLD {}\n', 'ps1'),
                ('int x=0;\nWORLD {\nnative_call(0, 0, 0, 0, x);\n}\n', 'windows'),
                ('import "test.dll";\nint x=0;\nWORLD {\nnative_call(0, 256, 0, 0, x);\n}\n', 'windows'),
                ('WORLD {\nimport "test.dll";\n}\n', 'windows'),
                ('native_function foo(0, "symbol");\nWORLD {}\n', 'windows'),
                ('import "test.dll";\nnative_function foo(0, "symbol");\nnative_function foo(0, "other");\nWORLD {}\n', 'windows'),
                ('import "test.dll";\nnative_function foo(1, "symbol");\nWORLD {}\n', 'windows'),
                ('import "test.dll";\nnative_function draw_text(0, "symbol");\nWORLD {}\n', 'windows'),
                ('import "test.dll";\nnative_function foo(0, "bad-symbol");\nWORLD {}\n', 'windows'),
                ('import "test.dll";\nnative_function foo(0, "symbol");\nWORLD {\nfoo(1);\n}\n', 'windows'),
                ('import "test.dll";\nnative_function foo(0, "symbol");\nint x=0;\nWORLD {\nx=foo(1,2,3);\n}\n', 'windows'),
                ('import "test.dll";\nWORLD {\nnative_function foo(0, "symbol");\n}\n', 'windows'),
            ]:
                script.write_text(source)
                result = subprocess.run([str(COMPILER), '--port', port, str(script), str(output)], cwd=ROOT, capture_output=True, text=True)
                self.assertNotEqual(result.returncode, 0, source)


if __name__ == '__main__':
    unittest.main()
