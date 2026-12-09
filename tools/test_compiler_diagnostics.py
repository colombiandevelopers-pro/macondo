# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Original-source errors and default P-code output regression tests."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
COMPILER = Path(os.environ.get("MACO_TEST_COMPILER", ROOT / ("macoc.exe" if os.name == "nt" else "macoc"))).resolve()


@unittest.skipUnless(COMPILER.is_file(), "Build macoc or set MACO_TEST_COMPILER first")
class CompilerDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="maco diagnostics ")
        self.root = Path(self.temp.name)
        self.project = self.root / "project.with.dots"
        self.project.mkdir()
        self.cwd = self.root / "other working directory"
        self.cwd.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def write(self, name, text):
        path = self.project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def compile(self, source, output=None, port=None):
        args = [str(COMPILER)]
        if port:
            args += ["--port", port]
        args.append(str(source))
        if output:
            args.append(str(output))
        return subprocess.run(args, cwd=self.cwd, capture_output=True, text=True, timeout=10)

    def assert_error(self, result, source, line):
        self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f"{source.resolve()}:{line}: error:", result.stderr)
        self.assertNotIn("Successfully compiled", result.stdout)

    def test_default_output_is_beside_source_not_working_directory(self):
        source = self.write("my game.maco", "WORLD {\n}\n")
        result = self.compile(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(source.with_suffix(".pcode").is_file())
        self.assertFalse((self.cwd / "my game.pcode").exists())

    def test_default_output_with_port_is_still_pcode_only(self):
        source = self.write("my game.maco", "WORLD {}\n")
        result = self.compile(source, port="gba")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(source.with_suffix(".pcode").is_file())
        self.assertNotIn("Python", result.stderr)

    def test_explicit_output_is_respected(self):
        source = self.write("main.maco", "WORLD {}\n")
        output = self.cwd / "chosen.pcode"
        result = self.compile(source, output)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(output.is_file())
        self.assertFalse(source.with_suffix(".pcode").exists())

    def test_relative_source_default_output(self):
        source = self.write("main.maco", "WORLD {}\n")
        relative = os.path.relpath(source, self.cwd)
        result = self.compile(relative)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(source.with_suffix(".pcode").is_file())

    def test_screenshot_error_in_included_entity_header(self):
        source = self.write("main.maco", '#include "entities/controller.maco"\nWORLD {}\n')
        included = self.write("entities/controller.maco", "// first\n// second\n// third\nENTITY Controller { dsfdsfds345 454 dsfdsf ++++++++++++\nON_CREATE {\n}\n}\n")
        result = self.compile(source)
        self.assert_error(result, included, 4)
        self.assertIn("Unexpected text after '{'", result.stderr)
        self.assertFalse(source.with_suffix(".pcode").exists())

    def test_nested_include_semantic_error_uses_original_line(self):
        source = self.write("main.maco", '#include "modules/parent.maco"\nWORLD {}\n')
        self.write("modules/parent.maco", '// parent\n#include "child.maco"\n')
        child = self.write("modules/child.maco", '// comment\n#define VALUE 1\n\nENTITY Controller {\nON_CREATE {\n    unknown_variable = VALUE;\n}\n}\n')
        result = self.compile(source)
        self.assert_error(result, child, 6)
        self.assertIn("unknown_variable", result.stderr)

    def test_location_restored_after_returning_from_include(self):
        source = self.write("main.maco", '// first\n#include "values.maco"\n\nWORLD {\n    unknown_command();\n}\n')
        self.write("values.maco", '// definitions\n#define VALUE 7\nint score=0;\n')
        self.assert_error(self.compile(source), source, 5)

    def test_existing_expression_error_has_source_location(self):
        source = self.write("main.maco", "int score=0;\nWORLD {\nscore = 2 && 3;\n}\n")
        self.assert_error(self.compile(source), source, 3)

    def test_unknown_statement_is_not_silently_ignored(self):
        source = self.write("main.maco", "WORLD {\nrandom_garbage;\n}\n")
        self.assert_error(self.compile(source), source, 2)

    def test_malformed_statements_are_rejected(self):
        statements = ["spawn(Player, 0);", "spawn(Player,,3);", "spawn(Player,0,);",
                      "set_font(1) garbage;", "set_font(1;", "set_font(1)",
                      "int a b=1;", "float speed=garbage;", 'string title="ok" garbage;',
                      "ASSET sprite 1 missing_quotes;", "destroy(); nonsense;", "@!;", "ON_CREATE garbage"]
        for statement in statements:
            with self.subTest(statement=statement):
                source = self.write("main.maco", f"WORLD {{\n{statement}\n}}\n")
                self.assert_error(self.compile(source), source, 2)

    def test_unclosed_block_points_to_its_opener_in_include(self):
        source = self.write("main.maco", '#include "controller.maco"\n')
        included = self.write("controller.maco", "// comment\nENTITY Controller {\nON_CREATE {\n}\n")
        self.assert_error(self.compile(source), included, 2)

    def test_unexpected_closing_brace_is_rejected(self):
        source = self.write("main.maco", "WORLD {}\n}\n")
        self.assert_error(self.compile(source), source, 2)

    def test_deferred_function_error_uses_call_location(self):
        source = self.write("main.maco", '#include "controller.maco"\nWORLD {}\n')
        included = self.write("controller.maco", "ENTITY Controller {\nON_CREATE {\ncall(unknown);\n}\n}\n")
        self.assert_error(self.compile(source), included, 3)

    def test_preprocessor_errors_include_original_location(self):
        cases = ['#include missing_quotes', '#define', '#unknown directive', '#include "absent.maco"']
        for directive in cases:
            with self.subTest(directive=directive):
                source = self.write("main.maco", f"// header\n{directive}\nWORLD {{}}\n")
                result = self.compile(source)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(f"{source.resolve()}:2:", result.stderr)

    def test_comments_urls_strings_and_bom_are_preserved(self):
        source = self.write("main.maco", '\ufeff#define HOST 5\n/* comment\nstill a comment */\nstring title="https://HOST/{path}"; // comment\nint score=HOST;\nWORLD {\n}\n')
        result = self.compile(source)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"https://HOST/{path}", source.with_suffix(".pcode").read_bytes())

    def test_recursive_macro_does_not_hang(self):
        source = self.write("main.maco", "#define LOOP LOOP\nint score=LOOP;\nWORLD {}\n")
        self.assert_error(self.compile(source), source, 2)

    def test_long_lines_are_rejected_instead_of_truncated(self):
        source = self.write("main.maco", "// header\n" + "x" * 600 + ";\n")
        self.assert_error(self.compile(source), source, 2)

    def test_existing_output_is_not_overwritten_after_error(self):
        source = self.write("main.maco", "WORLD {\ninvalid;\n}\n")
        output = source.with_suffix(".pcode")
        output.write_bytes(b"previous successful build")
        self.assert_error(self.compile(source), source, 2)
        self.assertEqual(output.read_bytes(), b"previous successful build")

    def test_legacy_unbraced_events_remain_valid(self):
        source = self.write("main.maco", "ENTITY Player {\nON_CREATE\nx=1;\nON_UPDATE\nx += 1;\n}\nWORLD {\nspawn(Player,1,1);\n}\n")
        result = self.compile(source)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
