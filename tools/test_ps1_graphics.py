#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import make_ps1_graphics_header as graphics


class Ps1GraphicsTests(unittest.TestCase):
    def test_transparency_and_black(self):
        self.assertEqual(graphics.color16((255, 0, 255)), 0)
        self.assertEqual(graphics.color16((42, 42, 42, 0)), 0)
        self.assertNotEqual(graphics.color16((0, 0, 0)), 0)

    def test_example_maps_and_empty_game(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'graphics.h'
            source = Path(__file__).resolve().parent.parent / 'examples/medium/platform/platform_game.maco'
            with patch('sys.argv', ['graphics', str(source), str(output)]):
                graphics.main()
            text = output.read_text()
            self.assertIn('#define PS1_MAP_COUNT 2', text)
            self.assertNotIn('static const uint16_t ps1_pixels_', text)
            self.assertNotIn('static const uint32_t ps1_map_cells_', text)
            self.assertEqual((Path(directory) / 'ps1_textures.dat').stat().st_size % 2048, 0)
            self.assertIn(bytes.fromhex('0d000100'), (Path(directory) / 'ps1_maps.dat').read_bytes())
            self.assertIn('#define PS1_FONT_COUNT 1', text)
            source = Path(directory) / 'empty.maco'
            source.write_text('WORLD {}\n')
            with patch('sys.argv', ['graphics', str(source), str(output)]):
                graphics.main()
            self.assertIn('#define PS1_MAP_COUNT 0', output.read_text())

    def test_multiple_layers_tilesets_and_flips(self):
        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            shutil.copyfile(root / 'examples/medium/platform/assets/tiles/platform_tiles.png', tmp / 'tiles.png')
            tileset = {'tilewidth': 16, 'tileheight': 16, 'columns': 4, 'tilecount': 4,
                       'image': 'tiles.png', 'tiles': [{'id': 0, 'properties': [{'name': 'solid', 'value': True}]}]}
            (tmp / 'tiles.tsj').write_text(json.dumps(tileset))
            doc = {'type': 'map', 'orientation': 'orthogonal', 'width': 2, 'height': 1,
                   'tilewidth': 16, 'tileheight': 16,
                   'tilesets': [{'firstgid': 1, 'source': 'tiles.tsj'},
                                dict(tileset, firstgid=10)],
                   'layers': [{'type': 'tilelayer', 'width': 2, 'height': 1, 'data': [1, 0]},
                              {'type': 'tilelayer', 'visible': False, 'width': 2, 'height': 1,
                               'data': [0, 0xE000000A]}]}
            (tmp / 'map.json').write_text(json.dumps(doc))
            (tmp / 'game.maco').write_text('ASSET tiled 1 "map.json";\n')
            output = tmp / 'graphics.h'
            with patch('sys.argv', ['graphics', str(tmp / 'game.maco'), str(output)]):
                graphics.main()
            text = output.read_text()
            self.assertIn(bytes.fromhex('010001e0'), (tmp / 'ps1_maps.dat').read_bytes())
            self.assertIn('{2, 1, 2, {1, 0}, 0}', text)
            self.assertIn('#define PS1_TEXTURE_COUNT 4', text)

    def test_generated_png(self):
        root = Path(__file__).resolve().parent.parent
        rows = graphics.read_png(root / 'examples/medium/platform/assets/tiles/platform_tiles.png')
        self.assertEqual((len(rows), len(rows[0])), (16, 64))
        self.assertEqual(rows[0][0], (70, 180, 70, 255))
        self.assertEqual(rows[0][16], (0, 0, 0, 0))


if __name__ == '__main__':
    unittest.main()
