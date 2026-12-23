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
                              core_files, default_core, default_settings, emulator_backend,
                              emulator_command, export_filename, iter_search_files,
                              load_core_catalog, load_retrobat_catalog, read_text,
                              retrobat_choices, selected_core, selected_retrobat,
                              replace_matches, save_json, load_json, PORTS, PORT_FAMILIES,
                              PORT_FAMILY_ORDER, port_base_label, port_family_tag, port_label)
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
                    "vic20": ".prg", "atari7800": ".a78", "ngpc": ".ngc", "msdos": ".exe",
                    "gamecube": ".dol", "wii": ".dol", "nds": ".nds", "3ds": ".3dsx",
                    "switch": ".nro"}
        for port, suffix in expected.items():
            self.assertEqual(PORTS[port], suffix)
            self.assertIn("experimental", port_label(port))
        self.assertEqual(port_label("ps1"), "PS1 (32bit)")
        self.assertEqual(port_label("nes"), "NES (8bit) (experimental)")
        self.assertEqual(port_label("snes"), "SNES (16bit)")
        self.assertEqual(port_label("atari2600"), "Atari 2600 (nano) (experimental)")
        self.assertTrue(port_label("pce").startswith("PC Engine (8bit)"))
        self.assertTrue(port_label("sg1000").startswith("SG-1000 (8bit)"))
        self.assertTrue(port_label("coleco").startswith("ColecoVision (8bit)"))
        self.assertTrue(port_label("ngpc").startswith("Neo Geo Pocket Color (8bit)"))

    def test_ports_sorted_by_family_then_name(self):
        self.assertEqual(set(PORTS), set(PORT_FAMILIES))
        keys = [(PORT_FAMILY_ORDER[PORT_FAMILIES[p]], port_base_label(p).lower()) for p in PORTS]
        self.assertEqual(keys, sorted(keys))
        for port in PORTS:
            self.assertIn(f"({port_family_tag(port)})", port_label(port))

    def test_msdos_export_uses_8_3_name_and_wraps_long_exe_for_dosbox_pure(self):
        self.assertEqual(export_filename(self.root / "main.maco", "msdos"), "main_dos.exe")
        self.assertEqual(export_filename(self.root / "platform8bit.maco", "msdos"), "platform.exe")
        retroarch = self.root / "retroarch.exe"
        retroarch.write_bytes(b"MZ")
        core = self.root / "cores" / "dosbox_pure_libretro.dll"
        core.parent.mkdir(parents=True, exist_ok=True)
        core.write_bytes(b"MZ")
        long_exe = self.root / "main-msdos.exe"
        long_exe.write_bytes(b"MZfake")
        catalog = {"ports": {"msdos": {"default": "dosbox_pure_libretro.dll", "cores": [{"file": "dosbox_pure_libretro.dll"}]}}}
        settings = {"retroarch": str(retroarch)}
        _, args, _ = emulator_command(settings, "msdos", long_exe, catalog)
        launched = next(Path(a) for a in reversed(args) if not a.startswith("-"))
        self.assertEqual(launched.suffix, ".zip")
        self.assertTrue(launched.is_file())
        short_exe = self.root / "main_dos.exe"
        short_exe.write_bytes(b"MZfake")
        _, args_short, _ = emulator_command(settings, "msdos", short_exe, catalog)
        self.assertEqual(next(Path(a) for a in reversed(args_short) if not a.startswith("-")).name,
                         "main_dos.exe")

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
        self.assertEqual(len(args), 4)
        self.assertTrue(args[0].startswith("--appendconfig="))
        self.assertEqual(args[1:], ["-L", str(core), str(rom.resolve())])
        # The launch config disables pause-on-focus-loss so IDE runs keep moving.
        launch_config = Path(args[0].split("=", 1)[1]).read_text(encoding="utf-8")
        self.assertIn('pause_nonactive = "false"', launch_config)
        self.assertIn('config_save_on_exit = "false"', launch_config)
        self.assertEqual(cwd, str(self.root))
        with self.assertRaises(ValueError):
            emulator_command(settings, "ngpc", rom, {})

    def test_retrobat_choice_and_launcher_command(self):
        launcher = self.root / "retrobat" / "emulationstation" / "emulatorLauncher.exe"
        launcher.parent.mkdir(parents=True)
        launcher.write_bytes(b"")
        rom = self.root / "game.nro"
        rom.write_bytes(b"NRO")
        catalog = {"launcher": str(launcher), "ports": {"switch": {
            "system": "switch", "default": "ryujinx", "emulators": [
                {"emulator": "ryujinx", "display": "Ryujinx", "available": True},
                {"emulator": "yuzu", "display": "yuzu", "available": False}]}}}
        settings = {"retrobat": str(launcher.parent.parent)}
        self.assertEqual(emulator_backend(settings, "switch", {}, catalog), "retrobat")
        self.assertEqual(selected_retrobat(settings, catalog, "switch")["emulator"], "ryujinx")
        program, args, cwd = emulator_command(settings, "switch", rom, {}, catalog)
        self.assertEqual(program, str(launcher))
        self.assertEqual(args, ["-system", "switch", "-emulator", "ryujinx",
                                "-rom", str(rom.resolve())])
        self.assertEqual(cwd, str(launcher.parent))
        self.assertEqual(retrobat_choices(catalog, "switch")[1]["available"], False)
        with self.assertRaises(ValueError):
            emulator_command({"retrobat": str(launcher.parent.parent),
                              "retrobat_emulator_map": {"switch": "yuzu"}},
                             "switch", rom, {}, catalog)

    def test_xbox_xemu_launches_the_xiso_companion(self):
        launcher = self.root / "retrobat" / "emulationstation" / "emulatorLauncher.exe"
        launcher.parent.mkdir(parents=True)
        launcher.write_bytes(b"")
        xbe = self.root / "game-xbox.xbe"
        xbe.write_bytes(b"XBEH")
        iso = xbe.with_suffix(".iso")
        iso.write_bytes(b"xiso")
        catalog = {"ports": {"xbox": {"system": "xbox", "default": "xemu",
                                      "emulators": [{"emulator": "xemu", "display": "xemu",
                                                     "available": True}]}}}
        settings = {"retrobat": str(launcher.parent.parent)}
        _, args, _ = emulator_command(settings, "xbox", xbe, {}, catalog)
        self.assertEqual(args[-1], str(iso.resolve()))
        iso.unlink()
        with self.assertRaises(ValueError):
            emulator_command(settings, "xbox", xbe, {}, catalog)

    def test_auto_backend_prefers_retroarch_and_falls_back_to_retrobat(self):
        core_catalog = {"ports": {"gba": {"default": "mgba_libretro.dll",
                                           "cores": [{"file": "mgba_libretro.dll"}]}}}
        retrobat_catalog = {"ports": {"gba": {"default": "mgba", "emulators": [
            {"emulator": "mgba", "display": "mGBA", "available": True}]}}}
        self.assertEqual(emulator_backend({}, "gba", core_catalog, retrobat_catalog),
                         "retroarch")
        self.assertEqual(emulator_backend({}, "switch", core_catalog,
                                          {"ports": {"switch": {"default": "ryujinx",
                                                                "emulators": [
                                                                    {"emulator": "ryujinx",
                                                                     "display": "Ryujinx",
                                                                     "available": True}]}}}),
                         "retrobat")
        forced = {"emulator_backend_map": {"gba": "retrobat"}}
        self.assertEqual(emulator_backend(forced, "gba", core_catalog, retrobat_catalog),
                         "retrobat")

    def test_load_retrobat_catalog_rejects_missing_or_invalid_files(self):
        self.assertEqual(load_retrobat_catalog(self.root), {})
        (self.root / "retrobat_systems.json").write_text('{"ports": 3}', encoding="utf-8")
        self.assertEqual(load_retrobat_catalog(self.root), {})
        save_json(self.root / "retrobat_systems.json", {"ports": {"switch": {}}})
        self.assertIn("switch", load_retrobat_catalog(self.root)["ports"])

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
