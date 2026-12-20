#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Unit and asset-builder tests for the NES flip map cells.

The shared cell layout is ``tile_index | (flip_x << 8) | (flip_y << 9)``.
Background cells must be resolved when the builder composes metatiles (the
NES PPU cannot mirror nametable tiles); sprite cells keep the flips because
OAM applies them in hardware.
"""
import json
import re
import struct
import tempfile
import unittest
import zlib
from pathlib import Path

from maco_asset_pipeline import (AssetPipelineError, FlipPacker, GID_FLIP_X,
                                 GID_FLIP_Y, pack_gid, unpack_gid)
from make_native_8bit_assets import (ASSET_SPRITE, ASSET_TILED, ASSET_TILE,
                                    SKY_DEFAULT, build, flip_grid)


def write_png(path, rows):
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for pixel in row:
            raw.extend(pixel)

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))

    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))


def pattern(x, y):
    """Asymmetric 8x8 stamp: every flip is distinguishable."""
    if (x * 3 + y * 5) % 11 < 4:
        return (252, 160, 68, 255)
    if (x + 2 * y) % 9 < 3:
        return (0, 0, 0, 255)
    return (0, 0, 0, 0)


def sprite_rows(base):
    """16x16 sprite whose quadrants are the four orientations of ``base``."""
    stamp = [[pattern((x + base) % 8, (y + base) % 8) for x in range(8)] for y in range(8)]
    quadrants = {
        (0, 0): stamp,
        (0, 8): stamp[::-1],
        (8, 0): [row[::-1] for row in stamp],
        (8, 8): [row[::-1] for row in stamp[::-1]],
    }
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            row.append(quadrants[(x // 8 * 8, y // 8 * 8)][y % 8][x % 8])
        rows.append(row)
    return rows


def decode_nes_tile(data):
    low, high = data[:8], data[8:]
    return [[((low[y] >> (7 - x)) & 1) | (((high[y] >> (7 - x)) & 1) << 1)
             for x in range(8)] for y in range(8)]


def array_values(text, name):
    match = re.search(rf'\b{name}\[(\d+)\] = \{{(.*?)\}};', text, re.S)
    if not match:
        raise AssertionError(f'{name} missing from generated header')
    return [int(value, 0) for value in re.findall(r'0x[0-9a-fA-F]+|\d+', match.group(2))]


def metatile_grid(meta, meta_tile, bg_tiles):
    grid = [[0] * 16 for _ in range(16)]
    for qy in range(2):
        for qx in range(2):
            tile = decode_nes_tile(bg_tiles[meta_tile[meta * 4 + qy * 2 + qx]])
            for y in range(8):
                for x in range(8):
                    grid[qy * 8 + y][qx * 8 + x] = tile[y][x]
    return grid


class CellFormatTest(unittest.TestCase):
    def test_pack_round_trip(self):
        for tile in (0, 1, 255):
            for flip_x in (False, True):
                for flip_y in (False, True):
                    cell = pack_gid(tile, flip_x, flip_y)
                    self.assertEqual(unpack_gid(cell), (tile, flip_x, flip_y))
                    self.assertEqual(cell & 0xFF, tile)
        self.assertEqual(pack_gid(7, True, False), 7 | GID_FLIP_X)
        self.assertEqual(pack_gid(7, False, True), 7 | GID_FLIP_Y)
        self.assertEqual(pack_gid(7, True, True), 7 | GID_FLIP_X | GID_FLIP_Y)

    def test_pack_rejects_out_of_range(self):
        with self.assertRaises(AssetPipelineError):
            pack_gid(256)
        with self.assertRaises(AssetPipelineError):
            unpack_gid(0x400)

    def test_flip_packer_reuses_every_orientation(self):
        rows = [[(x + y) % 3 for x in range(8)] for y in range(8)]
        base = tuple(v for row in rows for v in row)
        packer = FlipPacker()
        first = packer.add(base)
        self.assertEqual(packer.add(base), first)
        for flip_x, flip_y in ((True, False), (False, True), (True, True)):
            flipped = tuple(v for row in flip_grid(rows, flip_x, flip_y) for v in row)
            cell = packer.add(flipped)
            self.assertEqual(unpack_gid(cell), (0, flip_x, flip_y))
            self.assertEqual(packer.resolve(cell), flipped)
        self.assertEqual(len(packer.tiles), 1)

    def test_flip_packer_without_hardware_flip_keeps_variants(self):
        rows = [[(x + y) % 3 for x in range(8)] for y in range(8)]
        base = tuple(v for row in rows for v in row)
        flipped = tuple(v for row in flip_grid(rows, True) for v in row)
        packer = FlipPacker(allow_flip=False)
        self.assertEqual(unpack_gid(packer.add(base)), (0, False, False))
        self.assertEqual(unpack_gid(packer.add(flipped)), (1, False, False))
        self.assertEqual(len(packer.tiles), 2)


class BundleMapTest(unittest.TestCase):
    def test_export_writes_the_gid_map(self):
        from maco_asset_pipeline import BundleBuilder, PROFILES, export
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-nes-bundle-')))
        rows = [[pattern(x, y) for x in range(8)] +
                [pattern(7 - x, y) for x in range(8)] for y in range(8)]
        write_png(folder / 'sheet.png', rows)
        builder = BundleBuilder(PROFILES['nes'])
        builder.ingest_sheet('sheet', folder / 'sheet.png')
        self.assertEqual(len(builder.unique_tiles), 1)
        cells = builder.cell_map
        self.assertEqual(unpack_gid(cells[0]), (0, False, False))
        self.assertEqual(unpack_gid(cells[1]), (0, True, False))
        export(builder, folder / 'out', 64)
        raw = (folder / 'out' / 'map.bin').read_bytes()
        self.assertEqual([raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)], cells)
        header = (folder / 'out' / 'maco_hw_caps.h').read_text(encoding='utf-8')
        self.assertEqual(header.count('#define MACO_SPRITE_IDX_T '), 1)


class ProjectDiagnosticsTest(unittest.TestCase):
    def test_diagnose_nes_examples(self):
        from maco_asset_pipeline import diagnose_project
        root = Path(__file__).resolve().parent.parent
        compiler = root / ('macoc.exe' if __import__('os').name == 'nt' else 'macoc')
        if not compiler.is_file():
            self.skipTest('macoc compiler not available')
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-nes-diag-')))
        p8 = diagnose_project('nes', root / 'examples/beginner/platform8bitcolor/main.maco',
                              folder / 'p8', compiler=compiler)
        self.assertEqual(p8['status'], 'OK')
        self.assertEqual(p8['metrics']['bg_tiles'], 83)
        self.assertEqual(p8['metrics']['sprite_tiles'], 18)
        self.assertEqual(p8['metrics']['sprite_quadrants'], 36)
        self.assertTrue(p8['metrics']['sprite_quadrant_mode'])
        self.assertEqual(p8['assets_by_kind'].get('sprite'), 9)
        self.assertEqual(p8['assets_by_kind'].get('music'), 1)

        cs = diagnose_project('nes', root / 'examples/hard/colombia_slider/main.maco',
                              folder / 'cs', compiler=compiler)
        self.assertEqual(cs['status'], 'OK')
        self.assertEqual(cs['metrics']['bg_tiles'], 189)
        self.assertEqual(cs['metrics']['sprite_tiles'], 7)
        self.assertEqual(cs['metrics']['sprite_quadrants'], 28)
        self.assertTrue(cs['metrics']['sprite_quadrant_mode'])
        self.assertTrue(cs['metrics']['map_overlay'])
        self.assertEqual(cs['assets_by_kind'].get('sprite'), 7)
        self.assertEqual(cs['assets_by_kind'].get('music'), 1)
        header = (folder / 'cs' / 'maco_hw_caps.h').read_text(encoding='utf-8')
        self.assertEqual(header.count('#define MACO_SPRITE_IDX_T '), 1)

    def test_port_inspectors_cover_registered_ports(self):
        from maco_asset_pipeline import PORT_INSPECTORS, diagnose_project
        expected = ('nes', 'gb', 'gbc', 'sms', 'gg', 'pce', 'ngpc', 'gba', 'genesis', 'snes', 'ps1')
        self.assertTrue(set(expected).issubset(PORT_INSPECTORS))
        root = Path(__file__).resolve().parent.parent
        compiler = root / ('macoc.exe' if __import__('os').name == 'nt' else 'macoc')
        if not compiler.is_file():
            self.skipTest('macoc compiler not available')
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-9port-diag-')))
        source = root / 'examples/beginner/platform8bitcolor/main.maco'
        for port in expected:
            report = diagnose_project(port, source, folder / port, compiler=compiler)
            self.assertEqual(report['port'], port)
            self.assertIn(report['status'], ('OK', 'OK_WITH_CONVERSIONS'))
            self.assertIn('metrics', report)
            self.assertIn('diagnostics', report)
            manifest = json.loads((folder / port / 'maco_hw_caps.json').read_text(encoding='utf-8'))
            self.assertEqual(manifest['port'], port)
            caps_h = (folder / port / 'maco_hw_caps.h').read_text(encoding='utf-8')
            self.assertEqual(caps_h.count('#define MACO_SPRITE_IDX_T '), 1)
            if port in ('genesis', 'snes', 'ps1'):
                self.assertEqual(report['metrics']['compression'], 'LZSS')


class AutoConversionTest(unittest.TestCase):
    def test_palettes_merge_and_record_conversions_when_limit_reached(self):
        from make_native_8bit_assets import Palettes
        pals = Palettes(size=4, limit=2, zero=(0, 0, 0), port='gbc')
        self.assertEqual(pals.place({(255, 0, 0), (200, 0, 0), (150, 0, 0)}), 0)
        self.assertEqual(pals.place({(0, 0, 255), (0, 0, 200), (0, 0, 150)}), 1)
        merged = pals.place({(240, 10, 10)})
        self.assertEqual(merged, 0)
        self.assertEqual(pals.index(merged, (240, 10, 10)), 3)
        self.assertTrue(any('palette merged' in op for op in pals.conversions))
        self.assertTrue(any('(nearest)' in op for op in pals.conversions))

    def test_image_auto_pads_and_normalizes_partial_alpha(self):
        from maco_asset_pipeline import load_and_verify_image
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-pad-')))
        rows = [[(200, 50, 50, 128 if x == 0 else 64) for x in range(6)] for _ in range(5)]
        write_png(folder / 'odd.png', rows)
        conversions = []
        norm = load_and_verify_image(folder / 'odd.png', conversions=conversions)
        self.assertEqual((len(norm), len(norm[0])), (8, 8))
        self.assertEqual(norm[0][0][3], 255)
        self.assertEqual(norm[0][1][3], 0)
        self.assertEqual(norm[7][7][3], 0)
        self.assertTrue(any('partial alpha normalized' in op for op in conversions))
        self.assertTrue(any('padded 6x5 -> 8x8' in op for op in conversions))

    def test_bundle_reduces_excess_colors_per_tile(self):
        from maco_asset_pipeline import BundleBuilder, PROFILES
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-col-')))
        palette = [(r, g, b, 255) for r, g, b in (
            (10, 10, 10), (250, 10, 10), (10, 250, 10),
            (10, 10, 250), (250, 250, 10), (250, 10, 250),
        )]
        rows = [[palette[(x + y) % len(palette)] for x in range(8)] for y in range(8)]
        write_png(folder / 'rich.png', rows)
        builder = BundleBuilder(PROFILES['nes'])
        builder.ingest_sheet('rich', folder / 'rich.png')
        self.assertEqual(len(builder.unique_tiles), 1)
        self.assertTrue(any('tile colors reduced' in op for op in builder.conversions))


class BackgroundMapTest(unittest.TestCase):
    def build_project(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-nes-flip-')))
        rows = [[pattern(x, y) for x in range(16)] for y in range(16)]
        write_png(folder / 'tiles.png', rows)
        data = [0] * 600
        data[0] = 1
        data[1] = 0x80000001
        data[2] = 0x40000001
        data[3] = 0xC0000001
        (folder / 'map.json').write_text(json.dumps({
            'type': 'map', 'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
            'tilesets': [{'firstgid': 1}],
            'layers': [{'type': 'tilelayer', 'width': 40, 'height': 15, 'data': data}],
        }), encoding='utf-8')
        assets = [(1, ASSET_TILE, 'tiles.png'), (2, ASSET_TILED, 'map.json')]
        return build(assets, folder, 'nes', SKY_DEFAULT)

    def test_flipped_cells_become_materialised_metatiles(self):
        header = self.build_project()
        cells = array_values(header, 'maco_map_0')
        self.assertEqual(cells[:4], [1, 2, 3, 4])
        self.assertEqual(cells[4], 0)
        meta_tile = array_values(header, 'maco_meta_tile')
        bg_tiles = [bytes(tile) for tile in
                    zip(*[iter(array_values(header, 'maco_bg_tiles'))] * 16)]
        normal = metatile_grid(1, meta_tile, bg_tiles)
        self.assertEqual(metatile_grid(2, meta_tile, bg_tiles), flip_grid(normal, True, False))
        self.assertEqual(metatile_grid(3, meta_tile, bg_tiles), flip_grid(normal, False, True))
        self.assertEqual(metatile_grid(4, meta_tile, bg_tiles), flip_grid(normal, True, True))

    def test_level_tileset_profile_resolves_flips_too(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-nes-flip-')))
        rows = [[pattern(x, y) for x in range(16)] for y in range(16)]
        write_png(folder / 'tiles.png', rows)
        data = [0] * 600
        data[0] = 1
        data[1] = 0x80000001
        (folder / 'map.json').write_text(json.dumps({
            'type': 'map', 'width': 40, 'height': 15, 'tilewidth': 16, 'tileheight': 16,
            'tilesets': [{'firstgid': 1}],
            'layers': [{'type': 'tilelayer', 'width': 40, 'height': 15, 'data': data}],
        }), encoding='utf-8')
        assets = [(1, ASSET_TILE, 'tiles.png'), (2, ASSET_TILED, 'map.json')]
        header = build(assets, folder, 'nes', SKY_DEFAULT, level_tilesets=True)
        cells = array_values(header, 'maco_l0_cells')
        self.assertEqual(cells[0], 1)
        self.assertNotEqual(cells[1], cells[0])
        meta_tile = array_values(header, 'maco_l0_meta_tile')
        tiles = [bytes(tile) for tile in
                 zip(*[iter(array_values(header, 'maco_l0_tiles'))] * 16)]
        normal = metatile_grid(cells[0], meta_tile, tiles)
        mirrored = metatile_grid(cells[1], meta_tile, tiles)
        self.assertEqual(mirrored, flip_grid(normal, True, False))


class SpriteFlipTest(unittest.TestCase):
    def test_oam_flips_share_one_pattern_per_sprite(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='maco-nes-spr-')))
        assets = []
        for index in range(3):
            write_png(folder / f's{index}.png', sprite_rows(index + 1))
            assets.append((index + 1, ASSET_SPRITE, f's{index}.png'))
        header = build(assets, folder, 'nes', SKY_DEFAULT)
        self.assertIn('#define MACO_SPRITE_TILE_COUNT 3', header)
        self.assertIn('#define MACO_SPRITE_QUADRANT_TILES 1', header)
        attrs = array_values(header, 'maco_sprite_quadrant_pal')
        # Quadrant order is TL, BL, TR, BR: vertical, horizontal, both.
        base = attrs[0] & 3
        self.assertEqual(attrs[0:4], [base, base | 0x80, base | 0x40, base | 0xC0])
        tiles = array_values(header, 'maco_sprite_quadrant_tile')
        self.assertEqual(tiles[0:4], [0, 0, 0, 0])


if __name__ == '__main__':
    unittest.main()
