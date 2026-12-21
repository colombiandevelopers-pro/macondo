# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Host-side validation tests for native 8-bit entity/asset generation."""
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

import make_native_8bit_assets
import native_8bit
import native_8bit_game

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'examples/native_8bit_game/main.maco'
COMPILER = os.environ.get('MACO_TEST_COMPILER')


class AssetValidationTests(unittest.TestCase):
    def test_tone_assets_validate_input(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'game.maco'
            track = root / 'tone.m8t'
            data = bytearray(native_8bit.HEADER_SIZE)
            struct.pack_into('<H', data, 10, 1)
            data[94:96] = bytes((7, 6))
            data[96:96 + len(b'tone.m8t')] = b'tone.m8t'
            track.write_text('440 8\n0 4\n', encoding='ascii')
            _, _, audio = native_8bit_game.convert_tiles(data, source, 'gb')
            self.assertEqual(audio[6][0], 7)
            self.assertEqual(audio[6][1][1], (0, 4))
            track.write_text('440 0\n', encoding='ascii')
            with self.assertRaisesRegex(ValueError, 'invalid frequency or duration'):
                native_8bit_game.convert_tiles(data, source, 'gb')
            track.write_text('0 4\n' * 256, encoding='ascii')
            with self.assertRaisesRegex(ValueError, '1..255 notes'):
                native_8bit_game.convert_tiles(data, source, 'nes')

    def test_overlay_metatile_limits_by_port(self):
        for port in ('gb', 'gbc', 'nes', 'ngpc', 'ngp', 'sms', 'gg'):
            self.assertEqual(make_native_8bit_assets.overlay_metatile_limit(port, map_overlay=True), 62)
        for port in ('c64', 'wswan', 'zx'):
            self.assertIsNone(make_native_8bit_assets.overlay_metatile_limit(port, map_overlay=False))
            self.assertEqual(make_native_8bit_assets.overlay_metatile_limit(port, map_overlay=True), 62)
        self.assertIsNone(make_native_8bit_assets.overlay_metatile_limit('gba', map_overlay=False))
        self.assertEqual(make_native_8bit_assets.overlay_metatile_limit('gba', map_overlay=True), 254)

    def test_overlay_patch_runtime_guards(self):
        core = (ROOT / 'src/ports/native/maco_core.c').read_text(encoding='utf-8')
        header = (ROOT / 'src/ports/native/maco_rt.h').read_text(encoding='utf-8')
        self.assertIn('maco_overlay_patch_has_tile', header)
        self.assertIn('maco_overlay_patch_has_tile', core)
        for rel in ('plat_c64.c', 'plat_msx.c', 'plat_tms9918.c', 'plat_wswan.c'):
            src = (ROOT / 'src/ports/native' / rel).read_text(encoding='utf-8')
            self.assertIn('maco_overlay_patch_has_tile', src)
            self.assertNotIn('((word >> 10) & 0x3F) == 63', src)

    def test_nes_level_tilesets_overlay_lookup(self):
        nes = (ROOT / 'src/ports/native/plat_nes.c').read_text(encoding='utf-8')
        idx = nes.index('uint8_t plat_map_base_tile')
        snippet = nes[idx:idx + 600]
        self.assertIn('MACO_NES_LEVEL_TILESETS', snippet)
        self.assertIn('maco_level_cells', snippet)

    def test_bg_tile_2bpp_diagnostic_reports_tile_and_quadrant(self):
        grid = [[(0, 0, 0), (1, 1, 1), (2, 2, 2), (3, 3, 3), (4, 4, 4), (0, 0, 0), (0, 0, 0), (0, 0, 0)]
                for _ in range(8)]
        with self.assertRaisesRegex(ValueError, r'tile #7 in bad\.png \(8x8 quadrant at 8,0\) uses 5 colours'):
            make_native_8bit_assets._validate_bg_tile_2bpp(Path('bad.png'), 7, 8, 0, grid, 'gbc')

    def test_aot_silences_unused_s_for_functions(self):
        aot = (ROOT / 'tools/native_aot.py').read_text(encoding='utf-8')
        # C89 (cc65) requires (void)s; AFTER local variable declarations.
        self.assertIn("if self.function_context:\n            lines.append('    (void)s;')", aot)
        self.assertLess(aot.index("lines.append('    int16_t '"), aot.index('if self.function_context:\n            lines.append'))

    def test_tms9918_deduplicates_identical_8x8_quadrants(self):
        src = (ROOT / 'tools/make_native_platform_assets.py').read_text(encoding='utf-8')
        self.assertIn('grid_lookup = ', src)
        self.assertIn('free {len(grids) - 256}', src)
        self.assertIn('port keeps first {kind_label}', src)

    def test_gba_level_tilesets_runtime_hooks(self):
        gba = (ROOT / 'src/ports/native/plat_gba.c').read_text(encoding='utf-8')
        for sym in ('MACO_GBA_LEVEL_TILESETS', 'gba_load_level_tiles', 'maco_level_tiles',
                    'maco_level_meta_tile', 'maco_level_meta_solid', 'maco_level_cells',
                    'maco_level_bg_fade'):
            self.assertIn(sym, gba)
        self.assertIn('gba', make_native_8bit_assets.LEVEL_TILESET_PORTS)
        self.assertIn('nes', make_native_8bit_assets.LEVEL_TILESET_PORTS)
        # Exercise _gba_level_data on a real two-level tileset PNG
        tile_png = ROOT / 'examples/hard/colombia_slider/assets/ngpc/colombia_tiles.png'
        if tile_png.is_file():
            layer0 = ([1] * 600, set())
            layer1 = ([2] * 600, set())
            font_pal = [(0, 0, 0), (255, 255, 255)]
            levels = make_native_8bit_assets._gba_level_data(
                [layer0, layer1], tile_png, (0, 0, 0), font_pal,
                [b'\x00' * 32], {(b'\x00' * 32, 0): 0}, 0, set())
            self.assertEqual(len(levels), 2)
            self.assertEqual(levels[0]['tile_bytes'], levels[0]['tile_count'] * 32)
            self.assertEqual(len(levels[0]['cells']), 600)
            self.assertEqual(len(levels[1]['cells']), 600)

    def test_aot_fold_lookup_table(self):
        import native_aot
        tr = native_aot.Translator.__new__(native_aot.Translator)
        body = [
            '    maco_v5 = (10);',
            '    if (!((maco_v2) == (0))) goto L1;',
            '    maco_v5 = (100);',
            '    return;',
            'L1:',
            '    if (!((maco_v2) == (1))) goto L2;',
            '    maco_v5 = (200);',
            '    return;',
            'L2:',
            '    if (!((maco_v2) == (3))) goto L3;',
            '    maco_v5 = (400);',
            '    return;',
            'L3:',
            '    if (!((maco_v2) == (4))) goto L4;',
            '    maco_v5 = (500);',
            '    return;',
            'L4:',
        ]
        folded = tr._fold_lookup_table('function_99', body)
        self.assertIsNotNone(folded)
        self.assertIn('static const int16_t maco_lut_function_99[5] = {100, 200, 10, 400, 500};', folded[0])
        self.assertIn('((uint16_t)maco_v2 < 5u)', folded[2])

    def test_gb_gbc_level_tilesets_hooks_and_packer(self):
        gbdk = (ROOT / 'src/ports/native/plat_gbdk.c').read_text(encoding='utf-8')
        for sym in ('MACO_GB_LEVEL_TILESETS', 'gb_load_level_tiles', 'maco_level_tiles',
                    'maco_level_tile_count', 'maco_level_meta_tile', 'maco_level_meta_pal',
                    'maco_level_bg_fade'):
            self.assertIn(sym, gbdk)
        self.assertIn('gb', make_native_8bit_assets.LEVEL_TILESET_PORTS)
        self.assertIn('gbc', make_native_8bit_assets.LEVEL_TILESET_PORTS)
        tile_png = ROOT / 'examples/hard/colombia_slider/assets/ngpc/colombia_tiles.png'
        if tile_png.is_file():
            layer0 = ([1] * 600, set())
            layer1 = ([2] * 600, set())
            font_pal = [(0, 0, 0), (255, 255, 255)]
            levels = make_native_8bit_assets._gb_level_data(
                [layer0, layer1], tile_png, (0, 0, 0), font_pal,
                [b'\x00' * 16], {(b'\x00' * 16, 0): 0}, 0, set(), 'gbc')
            self.assertEqual(len(levels), 2)
            self.assertEqual(len(levels[0]['cells']), 600)
            self.assertEqual(len(levels[1]['cells']), 600)
            self.assertLessEqual(levels[0]['tile_count'], 256)

    def test_c64_banks_out_basic_rom_for_extra_ram(self):
        cfg = (ROOT / 'src/ports/c64/c64-game.cfg').read_text(encoding='utf-8')
        c64 = (ROOT / 'src/ports/native/plat_c64.c').read_text(encoding='utf-8')
        self.assertIn('value = $C000;', cfg)
        self.assertIn('*(volatile uint8_t *)0x01', c64)

    def test_c64_derives_columns_from_map_and_unpacks_compressed_maps(self):
        c64 = (ROOT / 'src/ports/native/plat_c64.c').read_text(encoding='utf-8')
        exporter = (ROOT / 'tools/make_native_8bit_assets.py').read_text(encoding='utf-8')
        self.assertNotIn('maco_col_0', c64)
        self.assertNotIn('maco_colattr_0', c64)
        self.assertIn('uint16_t q = ((uint16_t)meta << 2)', c64)
        self.assertIn("no_columns = port in ('vic20', 'apple2', 'bbc', 'atari8', 'c64')", exporter)
        self.assertIn("maco_lz_expand(maco_map_{image_id}_lz", exporter)


@unittest.skipUnless(COMPILER and SOURCE.is_file(), 'legacy native-game fixture/compiler is unavailable')
class NativeGameTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.programs = {}
        for port in ('gb', 'nes'):
            path = Path(cls.temp.name) / f'{port}.pcode'
            subprocess.run([COMPILER, '--port', port, str(SOURCE), str(path)], cwd=ROOT, check=True, capture_output=True)
            cls.programs[port] = path.read_bytes()

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_assets_and_native_code(self):
        for port in ('gb', 'nes'):
            with self.subTest(port=port):
                ids, tiles, audio = native_8bit_game.convert_tiles(self.programs[port], SOURCE, port)
                self.assertEqual(ids, {1: 1, 2: 2, 3: 3, 4: 4})
                self.assertEqual(len(tiles), 80)
                self.assertEqual(audio[6][0], 4)
                self.assertEqual(audio[2][0], 5)
                code = native_8bit_game.generate(self.programs[port], port, SOURCE)
                self.assertIn('static void event_update_0', code)
                self.assertIn('maco_audio_tick()', code)
                self.assertIn('++mco_tick', code)
                self.assertNotIn('switch (op)', code)
                self.assertNotIn('pcode[]', code)

    def test_rejects_bad_scroll_and_unsupported_opcode(self):
        data = bytearray(self.programs['gb'])
        words = [word[0] for word in struct.iter_unpack('<I', data[native_8bit.HEADER_SIZE:])]
        scroll = next(i for i, word in enumerate(words) if word >> 24 == 66)
        struct.pack_into('<I', data, native_8bit.HEADER_SIZE + (scroll - 1) * 4, words[scroll - 1] | 1)
        with self.assertRaisesRegex(ValueError, 'zero vertical speed'):
            native_8bit_game.generate(data, 'gb', SOURCE)
        data = bytearray(self.programs['gb'])
        struct.pack_into('<I', data, native_8bit.HEADER_SIZE, 255 << 24)
        with self.assertRaisesRegex(ValueError, 'opcode 255'):
            native_8bit_game.generate(data, 'gb', SOURCE)

    def test_rejects_wrong_target(self):
        with self.assertRaisesRegex(ValueError, 'target'):
            native_8bit_game.generate(self.programs['gb'], 'nes', SOURCE)


if __name__ == '__main__':
    unittest.main()
