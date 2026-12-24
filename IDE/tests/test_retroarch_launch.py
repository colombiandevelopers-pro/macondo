#!/usr/bin/env python3
"""Focused launcher regression tests; deliberately independent of PySide6."""
import struct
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

    def test_toolchain_emulators_are_auto_detected_per_port(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            simulator = root / ".toolchain" / "playdate-sdk" / "bin" / "PlaydateSimulator.exe"
            gwemu = root / ".toolchain" / "gwemu" / "gwemu-portable.exe"
            for path in (simulator, gwemu):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"MZ")
            settings = {"engine_root": str(root)}
            for port, expected in (("playdate", simulator), ("gw_stm32", gwemu)):
                entry = core.custom_emulator_entry(settings, port)
                self.assertIsNotNone(entry, port)
                self.assertEqual(Path(entry["command"]), expected, port)
                self.assertEqual(core.emulator_backend(settings, port, {}, {}), "custom", port)

    def test_gw_stm32_custom_emulator_stages_flash_and_uses_gwemu_machine(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            emulator = root / "gwemu" / "gwemu-portable.exe"
            emulator.parent.mkdir(parents=True)
            emulator.write_bytes(b"MZ")
            firmware = root / "game-gw_stm32.bin"
            firmware.write_bytes(b"\x00\x04\x01\x20FIRMWARE")
            settings = {"custom_emulator_map": {"gw_stm32": {
                "display": "GWemu", "command": str(emulator), "args": []}}}
            with mock.patch.object(core.tempfile, "gettempdir", return_value=str(root)):
                program, args, cwd = core.emulator_command(settings, "gw_stm32", firmware, {}, {})
            self.assertEqual(program, str(emulator))
            self.assertEqual(args, ["-machine", "gnw-h7b0",
                                    "-global", "gnw-h7b0-soc.bank1-image=bank1.bin"])
            staged = Path(cwd) / "bank1.bin"
            self.assertEqual(staged.stat().st_size, core.GW_STM32_FLASH_SIZE)
            self.assertTrue(staged.read_bytes().startswith(b"\x00\x04\x01\x20FIRMWARE"))
            self.assertEqual(staged.read_bytes()[len(b"\x00\x04\x01\x20FIRMWARE"):][:4], b"\xff\xff\xff\xff")

    def test_ngage_custom_emulator_prepares_isolated_eka2l1_run(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            emulator_dir = root / "eka2l1"
            emulator = emulator_dir / "eka2l1_qt.exe"
            emulator.parent.mkdir(parents=True)
            emulator.write_bytes(b"MZ")
            firmware = emulator_dir / "data" / "roms" / "nem-4" / "SYM.ROM"
            firmware.parent.mkdir(parents=True)
            firmware.write_bytes(b"ROM")
            (emulator_dir / "data" / "devices.yml").write_text(
                "NEM-4:\n  firmcode: NEM-4\n", encoding="utf-8")
            (emulator_dir / "resources").mkdir()
            (emulator_dir / "config.yml").write_text(
                "device: 2\nlog-write: true\n", encoding="utf-8")

            payload = b"E32-PAYLOAD"
            sis = root / "game-ngage.sis"
            file_ptr = 116
            position = file_ptr + 40
            raw = bytearray(position + len(payload))
            struct.pack_into("<II", raw, 0, 0x1000006D, 0x1000006D)
            struct.pack_into("<H", raw, 20, 1)
            struct.pack_into("<I", raw, 52, file_ptr)
            struct.pack_into("<III", raw, file_ptr + 28,
                             len(payload), position, len(payload))
            raw[position:position + len(payload)] = payload
            sis.write_bytes(bytes(raw))

            settings = {"custom_emulator_map": {"ngage": {
                "display": "EKA2L1 (N-Gage)", "command": str(emulator),
                "args": ["--fullscreen"]}}}
            with mock.patch.object(core.tempfile, "gettempdir", return_value=str(root)):
                program, args, cwd = core.emulator_command(settings, "ngage", sis, {}, {})

            self.assertEqual(program, str(emulator))
            self.assertEqual(args, ["--fullscreen", "--run", "E:\\sys\\bin\\Macondo.exe"])
            env_dir = Path(cwd)
            self.assertEqual(env_dir.parent, root)
            self.assertEqual(
                (env_dir / "data" / "drives" / "e" / "sys" / "bin" / "Macondo.exe").read_bytes(),
                payload)
            config = (env_dir / "config.yml").read_text(encoding="utf-8")
            self.assertIn("device: 0", config)
            self.assertIn("data-storage: data", config)
            self.assertIn("log-write: false", config)
            self.assertTrue((env_dir / "data" / "roms" / "nem-4" / "SYM.ROM").is_file())

    def test_ngage_custom_emulator_reports_missing_firmware(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            emulator = root / "eka2l1" / "eka2l1_qt.exe"
            emulator.parent.mkdir(parents=True)
            emulator.write_bytes(b"MZ")
            sis = root / "game-ngage.sis"
            sis.write_bytes(b"\0" * 116)
            settings = {"custom_emulator_map": {"ngage": {
                "display": "EKA2L1 (N-Gage)", "command": str(emulator),
                "args": []}}}
            with self.assertRaises(ValueError):
                core.emulator_command(settings, "ngage", sis, {}, {})

    def test_pippin_custom_emulator_stages_rom_and_iso_for_dingusppc(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root / "tools" / "emulators" / "dingusppc" / "bin" / "dingusppc.exe"
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b"MZ")
            kinka = root / "Bandai Pippin Kinka ROM 1.3"
            kinka.write_bytes(b"KINKA-ROM")
            work = root / "pippin-work"
            iso = root / "game-pippin.iso"
            iso.write_bytes(b"ISO-IMAGE")
            (root / "maco.config").write_text(
                f"[windows]\npippin_rom = {kinka.as_posix()}\n"
                f"pippin_work = {work.as_posix()}\n",
                encoding="utf-8")
            settings = {"engine_root": str(root)}
            entry = core.custom_emulator_entry(settings, "pippin")
            self.assertIsNotNone(entry)
            self.assertEqual(Path(entry["command"]), exe)
            self.assertEqual(core.emulator_backend(settings, "pippin", {}, {}), "custom")
            with mock.patch.dict("os.environ", {"MACO_PIPPIN_ROM": "", "MACO_PIPPIN_WORK": ""}):
                program, args, cwd = core.emulator_command(settings, "pippin", iso, {}, {})
            self.assertEqual(program, str(exe))
            self.assertEqual(Path(cwd), work)
            self.assertEqual(args, ["-w", str(work), "-m", "pippin",
                                    "-b", "pippin.rom", "-r", "--deterministic",
                                    "--deterministic-mode=interactive",
                                    "--cdr_img2", "disc.iso"])
            self.assertEqual((work / "pippin.rom").read_bytes(), b"KINKA-ROM")
            self.assertEqual((work / "disc.iso").read_bytes(), b"ISO-IMAGE")

    def test_extra_standalone_and_mame_emulators_are_auto_detected(self):
        import zipfile
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            acan = root / "tools" / "emulators" / "supracan" / "acanemu.exe"
            mame = root / "mame" / "mame.exe"
            xmega65 = root / "xemu" / "xmega65.exe"
            mega65_rom = root / "xemu" / "mega65.rom"
            zesarux = root / "zesarux" / "zesarux.exe"
            simcoupe = root / "simcoupe" / "SimCoupe.exe"
            bios_dir = root / "bios"
            bios_dir.mkdir(parents=True)
            for path in (acan, mame, xmega65, mega65_rom, zesarux, simcoupe):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"MZ")
            for zname in ("gamecom.zip", "vsmile.zip", "svmu.zip", "aa310.zip"):
                (bios_dir / zname).write_bytes(b"PK")
            gp32_zip = bios_dir / "gp32.zip"
            with zipfile.ZipFile(gp32_zip, "w") as zf:
                zf.writestr("cpld.jed", b"JED")
                zf.writestr("orig.bin", b"ORIG")
            (root / "maco.config").write_text(
                f"[windows]\n"
                f"mame = {mame.as_posix()}\n"
                f"xmega65 = {xmega65.as_posix()}\n"
                f"mega65_rom = {mega65_rom.as_posix()}\n"
                f"zesarux = {zesarux.as_posix()}\n"
                f"simcoupe = {simcoupe.as_posix()}\n"
                f"gamecom_rompath = {bios_dir.as_posix()}\n"
                f"vsmile_rompath = {bios_dir.as_posix()}\n"
                f"vmu_rompath = {bios_dir.as_posix()}\n"
                f"archimedes_rompath = {bios_dir.as_posix()}\n"
                f"gp32_bios_zip = {gp32_zip.as_posix()}\n",
                encoding="utf-8")
            settings = {"engine_root": str(root)}
            expected = {
                "supracan": acan,
                "mega65": xmega65,
                "zxnext": zesarux,
                "samcoupe": simcoupe,
                "gamecom": mame,
                "vsmile": mame,
                "vmu": mame,
                "archimedes": mame,
                "gp32": mame,
            }
            for port, exe in expected.items():
                entry = core.custom_emulator_entry(settings, port)
                self.assertIsNotNone(entry, port)
                self.assertEqual(Path(entry["command"]), exe, port)
                self.assertEqual(core.emulator_backend(settings, port, {}, {}), "custom", port)

            # Verify GP32 packages CPLD .jed + .bootrom.bin into a temp gp32.zip.
            fxe = root / "game.fxe"
            bootrom = root / "game.bootrom.bin"
            fxe.write_bytes(b"FXE")
            bootrom.write_bytes(b"BOOTROM")
            with mock.patch.object(core.tempfile, "gettempdir", return_value=str(root)):
                with mock.patch.dict("os.environ", {"MACO_MAME": "", "MACO_GP32_BIOS_ZIP": ""}):
                    program, args, cwd = core.emulator_command(settings, "gp32", fxe, {}, {})
            self.assertEqual(program, str(mame))
            self.assertIn("gp32", args)
            self.assertIn("-bios", args)
            packaged = Path(cwd) / "roms" / "gp32.zip"
            self.assertTrue(packaged.is_file())
            with zipfile.ZipFile(packaged) as zf:
                self.assertEqual(set(zf.namelist()), {"cpld.jed", "gp32157e.bin"})
                self.assertEqual(zf.read("gp32157e.bin"), b"BOOTROM")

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
