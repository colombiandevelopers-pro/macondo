# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Unit/regression coverage for native N64, Saturn and Neo Geo preparation."""
import json
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from build_port import Config
from build_console_ports import prepare, source_names, native_flags
from test_native_aot import ROOT, COMPILER, pcode
from pack_neogeo import pack


@unittest.skipUnless(COMPILER.is_file(), 'build macoc first')
class ConsoleAotTests(unittest.TestCase):
    def test_native_projects_have_events_but_no_interpreter_or_embedded_pcode(self):
        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        config = Config(ROOT / 'maco.config')
        for port in ('n64', 'saturn', 'neogeo', 'dreamcast'):
            with self.subTest(port=port), tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
                folder = Path(temporary); intermediate = folder / 'game.pcode'
                intermediate.write_bytes(pcode(source, port))
                project = folder / 'project'
                prepare(config, port, source, intermediate, project, native=True)
                manifest = json.loads((project / 'port.json').read_text())
                self.assertEqual(manifest['runtime'], 'native-aot')
                self.assertFalse(manifest['vm'])
                self.assertEqual(manifest['pcode_bytes'], 0)
                self.assertEqual(manifest['entities'], 32)
                self.assertFalse((project / 'game_console_pcode.h').exists())
                self.assertFalse((project / 'src/vm.c').exists())
                self.assertNotIn('vm', source_names(project))
                self.assertIn('game', source_names(project))
                self.assertIn('-DMACONDO_NATIVE_AOT', native_flags(config, project))
                graphics = (project / 'game_console_assets.h').read_text()
                if port == 'dreamcast':
                    self.assertIn('/cd/ASSETS/GRAPHICS.BIN', graphics)
                elif port == 'saturn':
                    self.assertIn('console_native_map_image', graphics)
                    self.assertIn('ASSETS/GRAPHICS.BIN', graphics)
                    self.assertNotIn('static const uint16_t pixels_', graphics)
                    self.assertEqual((project / 'cd/ASSETS/GRAPHICS.BIN').stat().st_size,
                                     json.loads((project / 'console_assets.json').read_text())['graphics_bytes'])
                    self.assertEqual((project / 'cd/ASSETS/AUDIO.BIN').stat().st_size,
                                     json.loads((project / 'console_assets.json').read_text())['audio_bytes'])
                else:
                    self.assertIn('console_native_map_image', graphics)
                    self.assertIn('{640,240,', graphics)
                if port == 'neogeo':
                    self.assertIn('native_tile_map_', graphics)
                if port == 'saturn':
                    makefile = (project / 'Makefile').read_text()
                    self.assertNotIn('src/vm.c', makefile)
                    self.assertIn('src/game.c', makefile)
                    self.assertIn('MACONDO_NATIVE_SATURN', graphics)
                    self.assertIn('MACONDO_DISC_EXTERNAL_ASSETS', makefile)
                if port == 'neogeo':
                    self.assertTrue((project / 'macondo-v1.bin').exists())

    def test_ps1_is_native_and_has_no_vm_sources(self):
        cmake = (ROOT / 'src/ports/ps1/CMakeLists.txt').read_text()
        self.assertIn('maco_game.c', cmake)
        self.assertIn('maco_core.c', cmake)
        self.assertIn('plat_ps1.c', cmake)
        self.assertNotIn('../../vm/vm.c', cmake)
        self.assertNotIn('pcode_memory', cmake)
        main = (ROOT / 'src/ports/ps1/main_native.c').read_text()
        self.assertIn('maco_native_start()', main)
        self.assertIn('maco_native_frame()', main)

    def test_software_list_sprite_region_is_not_word_swapped(self):
        program = bytearray(512); program[0x100:0x108] = b'NEO-GEO\0'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            output = Path(temporary) / 'native.zip'
            pack(bytes(program), output, name='native')
            root = ET.parse(output.with_suffix('.xml')).getroot()
            sprites = root.find("software/part/dataarea[@name='sprites']")
            self.assertNotEqual(sprites.get('width'), '16')
            self.assertTrue(all(rom.get('loadflag') == 'load16_byte' for rom in sprites))

    def test_neo_geo_zero_height_is_not_used_to_hide_strips(self):
        source = (ROOT / 'src/ports/neogeo/backend.c').read_text()
        shadow = (ROOT / 'src/ports/neogeo/native_display.h').read_text()
        self.assertIn('VRAM_DATA = 1;', shadow)
        self.assertIn('native_display_commit', source)
        self.assertIn('while (vblanks == ready)', source)
        self.assertIn('native_tile_key', shadow)
        self.assertIn('native_fixed_last', shadow)
        self.assertIn('console_image_tile', source)


if __name__ == '__main__':
    unittest.main()
