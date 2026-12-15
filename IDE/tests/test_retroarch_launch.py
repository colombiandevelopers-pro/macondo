#!/usr/bin/env python3
"""Focused launcher regression tests; deliberately independent of PySide6."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import macondo_ide.core as core


class RetroArchLaunchTests(unittest.TestCase):
    def test_nds_prefers_homebrew_compatible_noods_core(self):
        catalog = {"ports": {"nds": {
            "default": "melonds_libretro.dll",
            "cores": [
                {"file": "melonds_libretro.dll", "name": "melonDS"},
                {"file": "noods_libretro.dll", "name": "NooDS"},
            ],
        }}}
        self.assertEqual(core.default_core(catalog, "nds"), "noods_libretro.dll")

    def test_ps2_prefers_pcee2_over_lrps2_for_elf_homebrew(self):
        catalog = {"ports": {"ps2": {
            "default": "pcsx2_libretro.dll",
            "cores": [
                {"file": "pcsx2_libretro.dll", "name": "LRPS2"},
                {"file": "pcee2_libretro.dll", "name": "PCEE2"},
            ],
        }}}
        self.assertEqual(core.default_core(catalog, "ps2"), "pcee2_libretro.dll")

    def test_retrobat_dolphin_homebrew_disables_focus_pause(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            launcher = root / "emulationstation" / "emulatorLauncher.exe"
            dolphin = root / "emulators" / "dolphin-emu" / "Dolphin.exe"
            rom = root / "battery.dol"
            for path in (launcher, dolphin, rom):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"test")
            catalog = {
                "retrobat": str(root),
                "launcher": str(launcher),
                "ports": {"gamecube": {
                    "system": "gamecube",
                    "default": "dolphin:dolphin",
                    "emulators": [{"emulator": "dolphin", "core": "dolphin",
                                   "available": True}],
                }},
            }
            with mock.patch.object(core.tempfile, "gettempdir", return_value=str(root)):
                program, args, _cwd = core.emulator_command(
                    {"retrobat": str(root)}, "gamecube", rom, {}, catalog)
            user_dir = root / core.DOLPHIN_LAUNCH_DIR
            self.assertEqual(program, str(dolphin))
            self.assertEqual(args, [
                "-u", str(user_dir),
                "-C", "Dolphin.Interface.PauseOnFocusLost=False",
                "-e", str(rom.resolve()),
            ])
            dolphin_ini = (user_dir / "Config" / "Dolphin.ini").read_text(encoding="utf-8")
            self.assertIn("[Interface]\nPauseOnFocusLost = False", dolphin_ini)
            self.assertIn("[Analytics]\nPermissionAsked = True\nEnabled = False", dolphin_ini)
            wiimote_ini = (user_dir / "Config" / "WiimoteNew.ini").read_text(encoding="utf-8")
            self.assertIn("[Wiimote1]\nDevice = DInput/0/Keyboard Mouse", wiimote_ini)
            self.assertIn("Buttons/A = `X`", wiimote_ini)
            self.assertIn("Buttons/+ = `RETURN`", wiimote_ini)
            self.assertIn("D-Pad/Up = `UP`", wiimote_ini)
            gc_ini = (user_dir / "Config" / "GCPadNew.ini").read_text(encoding="utf-8")
            self.assertIn("[GCPad1]\nDevice = DInput/0/Keyboard Mouse", gc_ini)
            self.assertIn("Buttons/Start = `RETURN`", gc_ini)
            self.assertIn("D-Pad/Right = `RIGHT`", gc_ini)

    def test_append_config_precedes_core_and_disables_focus_pause(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            retroarch = root / "retroarch.exe"
            retroarch.write_bytes(b"test")
            settings = {"retroarch": str(retroarch)}
            # Every port that can run through the libretro frontend gets the
            # launch-only appendconfig, including GameCube/Wii through Dolphin.
            for port, rom_name in (("nds", "game.nds"), ("gamecube", "game.dol"),
                                   ("wii", "game.dol")):
                libretro = root / "cores" / f"{port}_libretro.dll"
                rom = root / rom_name
                libretro.parent.mkdir(parents=True, exist_ok=True)
                libretro.write_bytes(b"test")
                rom.write_bytes(b"test")
                catalog = {
                    "cores_dir": str(libretro.parent),
                    "ports": {port: {
                        "default": libretro.name,
                        "cores": [{"file": libretro.name}],
                    }},
                }
                with mock.patch.object(core, "RETROARCH_LAUNCH_CONFIG", "macondo-test.cfg"):
                    program, args, _cwd = core.emulator_command(
                        settings, port, rom, catalog)

                self.assertEqual(program, str(retroarch))
                self.assertEqual(len(args), 4, port)
                self.assertTrue(args[0].startswith("--appendconfig="), port)
                self.assertEqual(args[1:3], ["-L", str(libretro)], port)
                self.assertEqual(Path(args[3]), rom, port)

                config = Path(args[0].split("=", 1)[1]).read_text(encoding="utf-8")
                self.assertIn('pause_nonactive = "false"', config)
                self.assertIn('config_save_on_exit = "false"', config)


if __name__ == "__main__":
    unittest.main()
