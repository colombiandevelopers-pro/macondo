# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Filesystem and directory-search regression tests."""
import codecs
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macondo_ide.core import (TextFile, atomic_write, build_command, compile_pattern,
                              core_files, default_core, default_settings, emulator_command,
                              iter_search_files, load_core_catalog, read_text, selected_core,
                              replace_matches, save_json, load_json, PORTS, port_label)
from macondo_ide.search import SearchWorker


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_experimental_console_export_targets(self):
        expected = {"dreamcast": ".cdi", "saturn": ".cue", "n64": ".z64", "jaguar": ".cof", "neogeo": ".zip", "gb": ".gb", "nes": ".nes",
                    "gbc": ".gbc", "sms": ".sms", "gg": ".gg", "pce": ".pce", "sg1000": ".sg", "coleco": ".col",
                    "msx": ".rom", "atari8": ".xex", "atari5200": ".a52", "lynx": ".lnx", "c64": ".prg",
                    "wswan": ".ws", "zx": ".tap", "cpc": ".dsk", "apple2": ".dsk", "bbc": ".ssd",
                    "vic20": ".prg", "atari7800": ".a78", "ngpc": ".ngc"}
        for port, suffix in expected.items():
            self.assertEqual(PORTS[port], suffix)
            self.assertIn("experimental", port_label(port))
        self.assertEqual(port_label("ps1"), "PS1")
        self.assertTrue(port_label("pce").startswith("PC Engine"))
        self.assertTrue(port_label("sg1000").startswith("SG-1000"))
        self.assertTrue(port_label("coleco").startswith("ColecoVision"))
        self.assertTrue(port_label("ngpc").startswith("Neo Geo Pocket Color"))

    def test_m8t_tone_files_are_searchable_by_default(self):
        path = self.root / "music.m8t"
        path.write_text("440 12\n", encoding="ascii")
        self.assertIn(path, list(iter_search_files(self.root, default_settings()["search_globs"], 2)))
        self.assertEqual(read_text(path).text, "440 12\n")

    def test_roundtrip_encodings_and_line_endings(self):
        for encoding in ("utf-8", "utf-8-sig", "utf-16"):
            for newline in ("\n", "\r\n", "\r"):
                with self.subTest(encoding=encoding, newline=newline):
                    path = self.root / "file.maco"
                    data = TextFile("// café 😀\nWORLD {}\n", encoding, newline).to_bytes()
                    path.write_bytes(data)
                    document = read_text(path)
                    self.assertEqual(document.to_bytes(), data)
                    self.assertNotIn("\r", document.text)

    def test_binary_and_invalid_text_are_rejected(self):
        path = self.root / "binary.bin"
        path.write_bytes(b"abc\x00def")
        with self.assertRaises(ValueError):
            read_text(path)
        path.write_bytes(b"\xff\xfe\xff")
        with self.assertRaises(UnicodeError):
            read_text(path)

    def test_atomic_write_and_json(self):
        path = self.root / "nested" / "file.json"
        save_json(path, {"title": "café"})
        self.assertEqual(load_json(path, None), {"title": "café"})
        atomic_write(path, b"invalid")
        self.assertEqual(load_json(path, {}), {})
        self.assertEqual(list(path.parent.glob(".macondo-*")), [])

    def test_literal_and_regex_replacement(self):
        pattern = compile_pattern("score", whole=True)
        updated, count = replace_matches(pattern, "Score score scoreboard", r"\1", False)
        self.assertEqual((updated, count), (r"\1 \1 scoreboard", 2))
        updated, count = replace_matches(compile_pattern(r"(\w+)=(\d+)", regex=True), "x=42", r"\1 = \2", True)
        self.assertEqual(updated, "x = 42")
        with self.assertRaises(ValueError):
            compile_pattern("")

    def test_search_filters_and_skips(self):
        for name in ("main.maco", "types.h", "skip.png", ".venv/generated.maco", ".macondo-backups/old.maco", "nested/actor.MACO"):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("WORLD {}", encoding="utf-8")
        paths = {p.relative_to(self.root).as_posix() for p in iter_search_files(self.root, "*.maco;*.h", 2)}
        self.assertEqual(paths, {"main.maco", "types.h", "nested/actor.MACO"})

    def run_worker(self, **kwargs):
        result = []
        worker = SearchWorker(self.root, compile_pattern("score"), "*.maco", 2048, **kwargs)
        worker.completed.connect(result.append)
        worker.run()
        return result[0]

    def test_directory_replace_backup_and_stale_file(self):
        original = codecs.BOM_UTF8 + b"int score=0;\r\n// score\r\n"
        path = self.root / "main.maco"
        path.write_bytes(original)
        found = self.run_worker()
        self.assertEqual(found["count"], 2)
        replaced = self.run_worker(replacement="points", matches=found["files"])
        self.assertEqual(replaced["count"], 2)
        self.assertEqual(path.read_bytes(), original.replace(b"score", b"points"))
        self.assertEqual((Path(replaced["backup"]) / "main.maco").read_bytes(), original)
        stale = self.run_worker(replacement="value", matches=found["files"])
        self.assertEqual(len(stale["errors"]), 1)
        self.assertEqual(stale["changed"], [])

    def test_search_result_columns(self):
        (self.root / "test.maco").write_text("hello\n😀 score score\n", encoding="utf-8")
        result = self.run_worker()
        self.assertEqual(result["files"][0]["hits"], [(2, 3, "😀 score score"), (2, 9, "😀 score score")])

    def test_directory_search_cap(self):
        (self.root / "many.maco").write_text("score " * 10010, encoding="utf-8")
        result = self.run_worker()
        self.assertEqual(result["count"], 10000)
        self.assertTrue(result["truncated"])

    def test_retroarch_catalog_selects_the_user_core(self):
        catalog = {"ports": {"ngpc": {
            "default": "mednafen_ngp_libretro.dll",
            "cores": [{"file": "mednafen_ngp_libretro.dll", "name": "Beetle NeoPop",
                       "display": "SNK - Neo Geo Pocket (Beetle NeoPop)"},
                      {"file": "race_libretro.dll", "name": "RACE",
                       "display": "SNK - Neo Geo Pocket (RACE)"}]}}}
        self.assertEqual(core_files(catalog, "ngpc"),
                         ["mednafen_ngp_libretro.dll", "race_libretro.dll"])
        self.assertEqual(default_core(catalog, "ngpc"), "mednafen_ngp_libretro.dll")
        overridden = {"retroarch_core_map": {"ngpc": "race_libretro.dll"}}
        self.assertEqual(selected_core(overridden, catalog, "ngpc"), "race_libretro.dll")
        missing = {"retroarch_core_map": {"ngpc": "gone_libretro.dll"}}
        self.assertEqual(selected_core(missing, catalog, "ngpc"),
                         "mednafen_ngp_libretro.dll")
        self.assertEqual(core_files(catalog, "nes"), [])

    def test_emulator_command_uses_the_cached_core(self):
        emulator = self.root / "retroarch.exe"
        emulator.write_bytes(b"")
        core = self.root / "cores" / "mednafen_ngp_libretro.dll"
        core.parent.mkdir()
        core.write_bytes(b"")
        rom = self.root / "game.ngc"
        rom.write_bytes(b"ROM")
        catalog = {"cores_dir": str(core.parent), "ports": {"ngpc": {
            "default": "mednafen_ngp_libretro.dll",
            "cores": [{"file": "mednafen_ngp_libretro.dll", "name": "Beetle NeoPop",
                       "display": "Beetle NeoPop"}]}}}
        settings = {"retroarch": str(emulator), "retroarch_core_map": {}}
        program, args, cwd = emulator_command(settings, "ngpc", rom, catalog)
        self.assertEqual(program, str(emulator))
        self.assertEqual(args, ["-L", str(core), str(rom.resolve())])
        self.assertEqual(cwd, str(self.root))
        with self.assertRaises(ValueError):
            emulator_command(settings, "ngpc", rom, {})

    def test_load_core_catalog_rejects_missing_or_invalid_files(self):
        self.assertEqual(load_core_catalog(self.root), {})
        (self.root / "retroarch_cores.json").write_text('{"ports": 3}', encoding="utf-8")
        self.assertEqual(load_core_catalog(self.root), {})
        save_json(self.root / "retroarch_cores.json", {"ports": {"ngpc": {}}})
        self.assertIn("ngpc", load_core_catalog(self.root)["ports"])

    def test_build_argument_boundaries(self):
        compiler = self.root / "compiler with spaces.exe"
        compiler.write_bytes(b"")
        source = self.root / "game with spaces.maco"
        source.write_text("WORLD {}")
        settings = {"compiler": str(compiler), "engine_root": str(self.root)}
        program, args, cwd = build_command(settings, source, self.root / "game name.gba", "gba")
        self.assertEqual(args[:2], ["--port", "gba"])
        self.assertEqual(args[2], str(source.resolve()))
        self.assertEqual(len(args), 4)
        with self.assertRaises(ValueError):
            build_command(settings, self.root / "file.c", self.root / "out")


if __name__ == "__main__":
    unittest.main()
