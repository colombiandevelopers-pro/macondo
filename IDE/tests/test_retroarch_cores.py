# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Catalogue builder tests: metadata matching and preferred defaults."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import retroarch_cores


class RetroArchCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "retroarch.exe").write_bytes(b"")
        self.cores = self.root / "cores"
        self.info = self.root / "info"
        self.cores.mkdir()
        self.info.mkdir()

    def tearDown(self):
        self.temp.cleanup()

    def core(self, ident, systemid, extensions, display=None):
        (self.cores / f"{ident}_libretro.dll").write_bytes(b"")
        (self.info / f"{ident}_libretro.info").write_text(
            f'display_name = "{display or ident}"\n'
            f'supported_extensions = "{extensions}"\n'
            f'corename = "{ident}"\n'
            f'systemid = "{systemid}"\n', encoding="utf-8")

    def build(self):
        return retroarch_cores.build_catalog(
            str(self.root / "retroarch.exe"), str(self.cores))

    def test_extension_and_system_metadata_choose_the_cores(self):
        self.core("mednafen_ngp", "neo_geo_pocket", "ngp|ngc|ngpc|npc", "Beetle NeoPop")
        self.core("race", "neo_geo_pocket", "ngp|ngc", "RACE")
        self.core("gambatte", "game_boy", "gb|gbc", "Gambatte")
        self.core("mgba", "game_boy_advance", "gba", "mGBA")
        self.core("wrong_ngp", "game_boy", "ngc", "Wrong")
        catalog = self.build()
        ngpc = [record["file"] for record in catalog["ports"]["ngpc"]["cores"]]
        self.assertEqual(ngpc, ["mednafen_ngp_libretro.dll", "race_libretro.dll"])
        self.assertEqual(catalog["ports"]["ngpc"]["default"], "mednafen_ngp_libretro.dll")
        self.assertEqual([record["file"] for record in catalog["ports"]["gba"]["cores"]],
                         ["mgba_libretro.dll"])
        self.assertEqual(catalog["ports"]["bbc"]["cores"], [])

    def test_neogeo_rejects_generic_fb_alpha_variants(self):
        self.core("fbneo", "fb_alpha", "zip|7z", "FinalBurn Neo")
        self.core("fbalpha2012_neogeo", "fb_alpha", "zip", "FB Alpha 2012 Neo Geo")
        self.core("fbalpha2012_cps1", "fb_alpha", "zip", "FB Alpha 2012 CPS-1")
        self.core("geolith", "neogeo", "neo|cue|chd", "Geolith")
        catalog = self.build()
        files = [record["file"] for record in catalog["ports"]["neogeo"]["cores"]]
        self.assertIn("geolith_libretro.dll", files)
        self.assertEqual(catalog["ports"]["neogeo"]["default"], "geolith_libretro.dll")
        self.assertIn("fbneo_libretro.dll", files)
        self.assertIn("fbalpha2012_neogeo_libretro.dll", files)
        self.assertNotIn("fbalpha2012_cps1_libretro.dll", files)

    def test_loopy_matches_gloopy_metadata(self):
        self.core("gloopy", "loopy", "bin|loopy", "Casio - Loopy (Gloopy)")
        catalog = self.build()
        files = [record["file"] for record in catalog["ports"]["loopy"]["cores"]]
        self.assertIn("gloopy_libretro.dll", files)
        self.assertEqual(catalog["ports"]["loopy"]["default"], "gloopy_libretro.dll")

    def test_ps2_prefers_pcee2_for_elf_homebrew(self):
        self.core("pcsx2", "playstation2", "elf|iso", "Sony - PlayStation 2 (LRPS2)")
        self.core("pcee2", "playstation2", "iso|elf", "Sony - PlayStation 2 (PCEE2)")
        catalog = self.build()
        files = [record["file"] for record in catalog["ports"]["ps2"]["cores"]]
        self.assertEqual(files[0], "pcee2_libretro.dll")
        self.assertEqual(catalog["ports"]["ps2"]["default"], "pcee2_libretro.dll")

    def test_devkit_ports_match_their_cores(self):
        self.core("dolphin", "gamecube", "gcm|iso|dol", "Dolphin")
        self.core("melonds", "nds", "nds|ids|dsi", "melonDS")
        self.core("citra", "3ds", "3ds|3dsx|elf", "Citra")
        catalog = self.build()
        self.assertEqual(catalog["ports"]["gamecube"]["default"], "dolphin_libretro.dll")
        self.assertEqual(catalog["ports"]["wii"]["default"], "dolphin_libretro.dll")
        self.assertEqual(catalog["ports"]["nds"]["default"], "melonds_libretro.dll")
        self.assertEqual(catalog["ports"]["3ds"]["default"], "citra_libretro.dll")
        self.assertEqual(catalog["ports"]["switch"]["cores"], [])

    def test_main_writes_the_cached_file(self):
        self.core("fuse", "zx_spectrum", "tap|tzx", "Fuse")
        output = self.root / "config" / "retroarch_cores.json"
        self.assertEqual(retroarch_cores.main(
            ["--retroarch", str(self.root / "retroarch.exe"),
             "--cores", str(self.cores), "--output", str(output)]), 0)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], retroarch_cores.SCHEMA)
        self.assertEqual(data["ports"]["zx"]["default"], "fuse_libretro.dll")


if __name__ == "__main__":
    unittest.main()
