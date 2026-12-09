# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for the GBA/Jaguar/SG-1000/Coleco AOT builds."""
import re
import struct
import unittest
from pathlib import Path
from build_native_platforms import validate_tms_layout
from make_native_platform_assets import build, encode_rle16, nearest
from make_native_8bit_assets import build as build_gba, encode_tile, nes_boot_nametables, quantize, SKY_DEFAULT
from native_aot import generate, PORT_IDS, HEADER_SIZE, OP_NAMES
from test_native_aot import pcode, ROOT, COMPILER, CAPS

SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'


class LayoutTests(unittest.TestCase):
    def map(self, port, code_size=0x6000, ram_size=0x1d0):
        rom = 0x8100 if port == 'coleco' else 0x100
        ram = 0x7000 if port == 'coleco' else 0xc000
        return (f'_CODE {rom:08X} {code_size:08X} = bytes\n'
                f'_DATA {ram:08X} {ram_size:08X} = bytes\n')

    def test_layout_uses_physical_ram_and_reserves_stack(self):
        for port in ('sg1000', 'coleco'):
            self.assertEqual(validate_tms_layout(self.map(port), port)['ram_used'], 464)
            with self.assertRaisesRegex(ValueError, 'physical RAM'):
                validate_tms_layout(self.map(port, ram_size=833), port)
            with self.assertRaisesRegex(ValueError, '32 KiB'):
                validate_tms_layout(self.map(port, code_size=32768), port)
            with self.assertRaisesRegex(ValueError, 'missing'):
                validate_tms_layout('', port)

    def test_gba_4bpp_is_packed_little_nibble_first(self):
        grid = [list(range(8))] * 8
        self.assertEqual(encode_tile('gba', grid), bytes([0x10, 0x32, 0x54, 0x76]) * 8)
        self.assertEqual(quantize((255, 0, 0), 'gba')[0], 31)
        self.assertEqual(quantize((0, 0, 255), 'gba')[0], 31 << 10)
        self.assertGreaterEqual(nearest(SKY_DEFAULT), 1)

    def test_jaguar_rle16_roundtrips_and_splits_long_runs(self):
        values = [0x1234] * 70000 + [0xabcd] * 3
        encoded = encode_rle16(values)
        decoded = []
        for offset in range(0, len(encoded), 4):
            count = encoded[offset] | (encoded[offset + 1] << 8)
            pixel = encoded[offset + 2] | (encoded[offset + 3] << 8)
            decoded.extend([pixel] * count)
        self.assertEqual(decoded, values)
        self.assertEqual(len(encoded), 12)

    def test_nes_boot_nametables_include_tiles_and_attributes(self):
        cells = [0] * 600
        cells[0] = 1
        cells[1] = 2
        cells[40] = 3
        cells[41] = 1
        cells[16] = 2  # First metatile in the right nametable.
        tiles = [0, 0, 0, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
        palettes = [0] * 4 + [1] * 4 + [2] * 4 + [3] * 4
        data = nes_boot_nametables(cells, tiles, palettes)
        self.assertEqual(len(data), 2048)
        self.assertEqual(data[:4], [1, 2, 5, 6])
        self.assertEqual(data[32:36], [3, 4, 7, 8])
        self.assertEqual(data[960], 1 | (2 << 2) | (3 << 4) | (1 << 6))
        self.assertEqual(data[1024:1026], [5, 6])
        self.assertEqual(data[1024 + 960], 2)


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class NativePlatformTests(unittest.TestCase):
    def test_each_target_compiles_events_without_a_vm(self):
        for port in ('gba', 'jaguar', 'sg1000', 'coleco'):
            with self.subTest(port=port):
                code, program, _ = generate(pcode(SOURCE, port), port, CAPS, 8)
                self.assertEqual(program.port, PORT_IDS[port])
                self.assertIn('void maco_event_update', code)
                self.assertNotIn('vm_step', code)
                self.assertNotIn('MACONDO_PCODE', code)
                assets = build_gba(program.assets, SOURCE, port, SKY_DEFAULT, 80) if port == 'gba' else build(program.assets, SOURCE, port)
                if port in ('sg1000', 'coleco'):
                    self.assertIn('maco_scroll_rows_0[176]', assets)
                    self.assertIn('maco_scroll_data', assets)
                    self.assertIn('maco_sprite_color', assets)
                    count = int(re.search(r'MACO_BG_TILE_COUNT (\d+)', assets)[1])
                    self.assertLessEqual(count, 256)
                elif port == 'jaguar':
                    self.assertIn('maco_level_blocks_0[40]', assets)
                    self.assertIn('MACO_LEVEL_BLOCK_PIXELS 4096', assets)
                    self.assertIn('MACO_LEVEL_STORAGE_BYTES', assets)
                    self.assertIn('__attribute__((aligned(8)))', assets)
                    self.assertIn('maco_sprite_pixels_0_1', assets)
                else:
                    self.assertIn('MACO_BG_TILE_BYTES 32', assets)

    def test_jaguar_single_map_does_not_emit_a_second_rgb565_image(self):
        _, program, _ = generate(pcode(SOURCE, 'jaguar'), 'jaguar', CAPS, 8)
        maps = [asset for asset in program.assets if asset[1] == 4]
        self.assertTrue(maps)
        assets = [asset for asset in program.assets if asset[1] != 4] + maps[:1]
        generated = build(assets, SOURCE, 'jaguar')
        self.assertIn('maco_level_blocks_0[40]', generated)
        self.assertNotIn('maco_level_blocks_1[40]', generated)
        self.assertIn('#define MACO_LEVEL_MAP_1 0', generated)

    def test_new_ports_reject_bitmap_background_instead_of_ignoring_it(self):
        for port in ('gba', 'jaguar', 'sg1000', 'coleco'):
            data = bytearray(pcode(SOURCE, port))
            # Replace the first WORLD instruction with DRAW_BACKGROUND.
            entry = struct.unpack_from('<H', data, 8)[0]
            opcode = next(op for op, name in OP_NAMES.items() if name == 'DRAW_BACKGROUND')
            struct.pack_into('<I', data, HEADER_SIZE + entry * 4, opcode << 24 | 10 << 16)
            with self.assertRaisesRegex(ValueError, 'DRAW_BACKGROUND'):
                generate(data, port, {'text', 'tilemap', 'audio', 'fade', 'random'}, 8)

    def test_large_sprite_is_rejected(self):
        from unittest.mock import patch
        _, program, _ = generate(pcode(SOURCE, 'gba'), 'gba', CAPS, 32)
        sprite = next(a for a in program.assets if a[1] == 1)
        with patch('make_native_8bit_assets.read_pixels', return_value=[[(255, 0, 0)] * 32 for _ in range(16)]):
            with self.assertRaisesRegex(ValueError, '16x16'):
                build_gba([sprite], SOURCE, 'gba', SKY_DEFAULT, 80)


if __name__ == '__main__':
    unittest.main()
