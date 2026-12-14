# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""RetroBat catalogue builder tests: systems, variants and availability."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import retrobat_systems


ES_SYSTEMS = """<?xml version="1.0"?>
<systemList>
  <system>
    <name>gamecube</name><fullname>GameCube</fullname>
    <extension>.iso .dol</extension>
    <emulators>
      <emulator name="dolphin"><core>dolphin</core></emulator>
      <emulator name="libretro"><cores><core>dolphin</core></cores></emulator>
    </emulators>
  </system>
  <system>
    <name>switch</name><fullname>Switch</fullname>
    <extension>.nro .xci</extension>
    <emulators>
      <emulator name="ryujinx"/>
      <emulator name="yuzu"/>
    </emulators>
  </system>
  <system>
    <name>nds</name><fullname>Nintendo DS</fullname>
    <extension>.nds</extension>
    <emulators>
      <emulator name="libretro"><cores><core>melonds</core><core>desmume</core></cores></emulator>
      <emulator name="melonds"/>
    </emulators>
  </system>
  <system>
    <name>3ds</name><fullname>Nintendo 3DS</fullname>
    <extension>.3dsx</extension>
    <emulators>
      <emulator name="citra"><cores><core>citra-qt</core></cores></emulator>
      <emulator name="libretro"><cores><core>citra</core></cores></emulator>
    </emulators>
  </system>
</systemList>
"""

ES_SETTINGS = """<?xml version="1.0"?>
<config>
  <string name="switch.emulator" value="ryujinx" />
</config>
"""


class RetroBatCatalogTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        es = self.root / "emulationstation" / ".emulationstation"
        es.mkdir(parents=True)
        (es / "es_systems.cfg").write_text(ES_SYSTEMS, encoding="utf-8")
        (es / "es_settings.cfg").write_text(ES_SETTINGS, encoding="utf-8")
        cores = self.root / "emulators" / "retroarch" / "cores"
        cores.mkdir(parents=True)
        (self.root / "emulators" / "retroarch" / "retroarch.exe").write_bytes(b"")
        for core in ("dolphin", "melonds", "desmume", "citra"):
            (cores / f"{core}_libretro.dll").write_bytes(b"")
        for folder, exe in (("dolphin-emu", "Dolphin.exe"), ("ryujinx", "Ryujinx.exe"),
                            ("citra", "citra-qt.exe")):
            path = self.root / "emulators" / folder
            path.mkdir(parents=True)
            (path / exe).write_bytes(b"")

    def tearDown(self):
        self.temp.cleanup()

    def test_builds_choices_and_detected_defaults(self):
        catalog = retrobat_systems.build_catalog(str(self.root))
        self.assertEqual(catalog["retrobat"], str(self.root))
        self.assertEqual(catalog["ports"]["gamecube"]["default"], "dolphin:dolphin")
        self.assertEqual(catalog["ports"]["switch"]["default"], "ryujinx")
        self.assertEqual(catalog["ports"]["nds"]["default"], "libretro:melonds")
        self.assertEqual(catalog["ports"]["3ds"]["default"], "citra:citra-qt")
        switch = {item["emulator"]: item for item in catalog["ports"]["switch"]["emulators"]}
        self.assertTrue(switch["ryujinx"]["available"])
        self.assertFalse(switch["yuzu"]["available"])
        citra = {item["core"]: item for item in catalog["ports"]["3ds"]["emulators"]
                 if item["emulator"] == "citra"}
        self.assertIn("citra-qt", citra)
        self.assertTrue(citra["citra-qt"]["available"])
        self.assertIn("RetroBat RetroArch", catalog["ports"]["nds"]["emulators"][0]["display"])

    def test_prefers_eden_for_switch_when_installed(self):
        es = self.root / "emulationstation" / ".emulationstation"
        (es / "es_settings.cfg").write_text('<?xml version="1.0"?><config/>', encoding="utf-8")
        systems = ES_SYSTEMS.replace('      <emulator name="ryujinx"/>',
                                     '      <emulator name="eden"/>\n      <emulator name="ryujinx"/>')
        (es / "es_systems.cfg").write_text(systems, encoding="utf-8")
        eden = self.root / "emulators" / "eden"
        eden.mkdir(parents=True)
        (eden / "eden.exe").write_bytes(b"")
        catalog = retrobat_systems.build_catalog(str(self.root))
        self.assertEqual(catalog["ports"]["switch"]["default"], "eden")
        switch = {item["emulator"]: item for item in catalog["ports"]["switch"]["emulators"]}
        self.assertTrue(switch["eden"]["available"])
        self.assertEqual(switch["eden"]["display"], "Eden")

    def test_main_writes_the_cache(self):
        output = self.root / "config" / "retrobat_systems.json"
        self.assertEqual(retrobat_systems.main(
            ["--retrobat", str(self.root), "--output", str(output)]), 0)
        data = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], retrobat_systems.SCHEMA)
        self.assertEqual(data["ports"]["gamecube"]["system"], "gamecube")


if __name__ == "__main__":
    unittest.main()
