# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Test-profile selector helpers (no Qt needed)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from macondo_ide.core import (DESKTOP_PROFILE, build_command, check_command, default_settings,
                              find_profile, load_target_profiles, parity_command, profile_label,
                              profile_pcode_path, runtime_command)

ENGINE = Path(__file__).resolve().parents[2]


class ProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "cfg").mkdir()
        (self.root / "tools").mkdir()
        for name in ("maco_check.py", "test_profile_parity.py"):
            (self.root / "tools" / name).write_text("", encoding="utf-8")
        for name in ("macoc.exe", "macorun.exe"):
            (self.root / name).write_bytes(b"MZ")
        self.profile = {"port": "gb", "label": "Game Boy", "family": "8-bit", "view_w": 160,
                        "view_h": 144, "entities": 8,
                        "runtime_spec": "name=gb;entities=8;arrays=64;view=160x144;cam_y=96"}
        (self.root / "cfg/target_profiles.json").write_text(
            json.dumps({"profiles": [self.profile, {"port": "broken"}]}), encoding="utf-8")
        self.settings = dict(default_settings(), engine_root=str(self.root),
                             compiler=str(self.root / "macoc.exe"), runtime=str(self.root / "macorun.exe"))

    def tearDown(self):
        self.temp.cleanup()

    def test_profiles_are_loaded_and_invalid_entries_skipped(self):
        profiles = load_target_profiles(self.settings)
        self.assertEqual([p["port"] for p in profiles], ["gb"])
        self.assertIs(find_profile(profiles, "gb"), profiles[0])
        self.assertIsNone(find_profile(profiles, DESKTOP_PROFILE))
        self.assertIn("8-bit", profile_label(profiles[0]))
        self.assertIn("160x144", profile_label(profiles[0]))

    def test_profile_run_compiles_with_console_branches_next_to_source(self):
        source = self.root / "game" / "main.maco"
        source.parent.mkdir()
        source.write_text("WORLD {\n}\n", encoding="utf-8")
        pcode = profile_pcode_path(source, "gb")
        self.assertEqual(pcode, source.parent / "main.gb.pcode")
        _, args, _ = build_command(self.settings, source, pcode, "gb")
        self.assertEqual(args[:2], ["--port", "gb"])
        self.assertTrue(args[-1].endswith("main.gb.pcode"))
        program, run_args, _ = runtime_command(self.settings, pcode, self.profile)
        self.assertTrue(program.endswith("macorun.exe"))
        self.assertEqual(run_args[0], "--profile-spec")
        self.assertIn("entities=8", run_args[1])
        _, desktop_args, _ = runtime_command(self.settings, pcode, None)
        self.assertEqual(desktop_args, [str(pcode)])

    def test_check_and_parity_commands(self):
        source = self.root / "main.maco"
        source.write_text("WORLD {\n}\n", encoding="utf-8")
        _, args, cwd = check_command(self.settings, source, ["8-bit", "genesis"], strict=True)
        self.assertTrue(args[0].endswith("maco_check.py"))
        self.assertEqual(args.count("--port"), 2)
        self.assertIn("--strict", args)
        self.assertEqual(cwd, str(self.root))
        _, args, _ = parity_command(self.settings, source, "gb", 300)
        self.assertEqual(args[1:5], ["--port", "gb", "--frames", "300"])

    def test_engine_profile_table_is_shipped(self):
        settings = dict(default_settings(), engine_root=str(ENGINE))
        ports = {p["port"] for p in load_target_profiles(settings)}
        self.assertTrue({"gb", "nes", "genesis", "snes", "gba", "ps1", "n64"} <= ports)


if __name__ == "__main__":
    unittest.main()
