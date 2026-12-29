#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for the remaining resource optimisations.

These cover sprite-frame dedup, NES quadrant pattern dedup, PS1 texture
dedup and the banked PC Engine asset layout. They do not need an emulator.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import make_native_8bit_assets as assets
import make_ps1_graphics_header as ps1

ROOT = Path(__file__).resolve().parent.parent
RED = (255, 0, 0)
BLUE = (0, 0, 255)


def solid(color):
    return [[color] * 16 for _ in range(16)]


def pattern(phase):
    return [[RED if ((x + y + phase) & 1) else (0, 0, 0) for x in range(16)]
            for y in range(16)]


def numbers(text):
    return [int(value) for value in re.findall(r'\d+', text)]


class SpriteDedupTests(unittest.TestCase):
    def build(self, port, images):
        def fake_read(path):
            return images[Path(path).name]

        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        program = [(1, assets.ASSET_SPRITE, 'a.bmp'), (2, assets.ASSET_SPRITE, 'b.bmp'),
                   (3, assets.ASSET_SPRITE, 'c.bmp')]
        with patch.object(assets, 'read_pixels', side_effect=fake_read):
            return assets.build(program, source, port, assets.SKY_DEFAULT)

    def test_identical_frames_share_one_block(self):
        images = {'a.bmp': solid(RED), 'b.bmp': solid(RED), 'c.bmp': solid(BLUE)}
        for port, per_frame in (('gbc', 4), ('sms', 8), ('pce', 1)):
            with self.subTest(port=port):
                text = self.build(port, images)
                count = int(re.search(r'MACO_SPRITE_TILE_COUNT (\d+)', text)[1])
                self.assertEqual(count, per_frame * 2)
                bases = numbers(re.search(r'maco_sprite_base\[\d+\] = \{([^}]*)\}', text)[1])
                self.assertEqual(bases[0], bases[1])
                self.assertNotEqual(bases[0], bases[2])

    def test_nes_deduplicates_each_quadrant_pattern(self):
        images = {'a.bmp': pattern(0), 'b.bmp': pattern(0), 'c.bmp': pattern(1)}
        text = self.build('nes', images)
        count = int(re.search(r'MACO_SPRITE_TILE_COUNT (\d+)', text)[1])
        self.assertLessEqual(count, 8)
        quads = numbers(re.search(r'maco_sprite_quadrant_tile\[\d+\] = \{([^}]*)\}', text)[1])
        self.assertEqual(quads[0:4], quads[4:8])
        self.assertNotEqual(quads[0:4], quads[8:12])


class Ps1TextureDedupTests(unittest.TestCase):
    def test_identical_tiles_share_one_vram_texture(self):
        red = [[(255, 0, 0, 255)] * 16 for _ in range(16)]
        green = [[(0, 255, 0, 255)] * 16 for _ in range(16)]
        rows = red + red + green
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            map_doc = {'orientation': 'orthogonal', 'width': 2, 'height': 1,
                       'tilewidth': 16, 'tileheight': 16,
                       'tilesets': [{'firstgid': 1, 'source': 'tiles.tsj'}],
                       'layers': [{'type': 'tilelayer', 'width': 2, 'height': 1, 'data': [1, 2]}]}
            tileset = {'tilewidth': 16, 'tileheight': 16, 'columns': 1, 'tilecount': 3,
                       'image': 'tiles.png'}
            (folder / 'map.json').write_text(json.dumps(map_doc))
            (folder / 'tiles.tsj').write_text(json.dumps(tileset))
            (folder / 'tiles.png').write_bytes(b'not used')
            output = folder / 'graphics.h'
            with patch.object(ps1, 'find_assets', return_value=[('tiled', 1, 'map.json')]), \
                 patch.object(ps1, 'resolve', side_effect=lambda _source, rel: folder / rel), \
                 patch.object(ps1, 'read_png', return_value=rows), \
                 patch.object(sys, 'argv', ['graphics', str(folder / 'game.maco'), str(output)]):
                ps1.main()
            text = output.read_text(encoding='ascii')
            self.assertIn('#define PS1_TEXTURE_COUNT 2', text)
            indices = numbers(re.search(r'ps1_sprite_textures\[\d+\] = \{([^}]*)\}', text)[1])
            self.assertEqual(indices[:3], [0, 0, 1])
            self.assertEqual((folder / 'ps1_textures.dat').stat().st_size % 2048, 0)


class SnesSpriteDedupTests(unittest.TestCase):
    def test_identical_frames_share_one_gfx4snes_block(self):
        import emulator_paths
        tool = emulator_paths.config_path('pvsneslib', default='.toolchain/pvsneslib/pvsneslib') / 'devkitsnes/tools/gfx4snes.exe'
        if not tool.is_file():
            self.skipTest('gfx4snes is not installed')
        source = ROOT / 'examples/beginner/platform8bitcolor/assets/hero_idle.bmp'
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            shutil.copyfile(source, folder / 'one.bmp')
            shutil.copyfile(source, folder / 'two.bmp')
            manifest = folder / 'manifest.json'
            manifest.write_text(json.dumps({'assets': [
                {'id': 10, 'type': 1, 'path': str(folder / 'one.bmp')},
                {'id': 11, 'type': 1, 'path': str(folder / 'two.bmp')},
            ]}))
            generated = folder / 'generated'
            subprocess.run([sys.executable, str(ROOT / 'tools/make_snes_sprite_header.py'),
                            str(manifest), str(generated), str(tool)], cwd=ROOT, check=True,
                           stdout=subprocess.DEVNULL)
            text = (generated / 'game_snes_gfx.h').read_text(encoding='ascii')
            entries = re.findall(r'\{(\d+), (\d+)\}', text)
            self.assertEqual(entries[0][1], entries[1][1])
            self.assertIn('#define MACONDO_SNES_SPRITE_COUNT 2', text)


class PceBankingTests(unittest.TestCase):
    def test_bank_packer_splits_streams_and_keeps_maps_contiguous(self):
        packer = assets.PceBankPacker()
        stream = bytes((index * 7) & 0xff for index in range(10000))
        descriptors = packer.add(stream)
        self.assertEqual([length for _, _, length in descriptors], [8192, 1808])
        self.assertEqual(len(packer.banks), 2)
        table = bytes(range(256)) * 20
        contiguous = packer.add(table, contiguous=True)
        self.assertEqual(contiguous[0][0], 5)
        self.assertEqual(contiguous[0][2], len(table))
        with self.assertRaises(ValueError):
            packer.add(b'x' * 8193, contiguous=True)

    def test_large_assets_move_to_hu_card_banks(self):
        source = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
        program = [(1, assets.ASSET_SPRITE, 'a.bmp')]
        with patch.object(assets, 'read_pixels', return_value=solid(RED)), \
             tempfile.TemporaryDirectory() as name:
            bank = Path(name) / 'banks.bin'
            text = assets.build(program, source, 'pce', assets.SKY_DEFAULT, 16,
                                bank_output=bank)
            self.assertIn('#define MACO_PCE_BANKED 1', text)
            self.assertNotIn('maco_bg_tiles[', text)
            self.assertIn('maco_pce_bg_chunks', text)
            self.assertIn('maco_pce_map', text)
            self.assertEqual(bank.stat().st_size % 8192, 0)
            self.assertGreater(bank.stat().st_size, 0)


if __name__ == '__main__':
    unittest.main()
