#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regression tests for responsive UI macros and world-space sprite drawing."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import emulator_paths  # noqa: E402
from native_aot import OP_NAMES, feature_defines, generate, parse_pcode  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
CC = emulator_paths.config_path('native_cc', default='cc')
if not CC.is_file():
    CC = Path(shutil.which('gcc') or shutil.which('cc') or 'gcc')

WORLD_SOURCE = '''int g = 5;
ASSET tiled 1 "dummy.json";
ENTITY Guard {
    ON_UPDATE {
        v0 = 0;
    }
}
ENTITY Act {
    ON_UPDATE {
        draw_sprite_world(g, 40, 120);
        draw_sprite(g, 50, 60);
    }
}
WORLD {
    set_tilemap(1);
    spawn(Guard, 156, 40);
    spawn(Act, 200, 80);
}
'''


@unittest.skipUnless(COMPILER.is_file(), 'build compiler first')
class ResponsiveUiTests(unittest.TestCase):
    def compile_pcode(self, source, port, folder):
        output = folder / f'{source.stem}-{port}.pcode'
        result = subprocess.run([str(COMPILER), '--port', port, str(source), str(output)],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return output

    def test_responsive_macros_follow_viewport(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            include = Path(os.path.relpath(ROOT / 'examples/common/platform_caps.maco', folder)).as_posix()
            expected = {
                'windows': (320, 240, 0, 0, 0, 40, 30, 8, 16, 40, 8, 232),
                'loopy': (256, 224, 16, 1, 0, 32, 28, 8, 8, 16, 4, 216),
                'gb': (160, 144, 96, 1, 1, 20, 18, 8, 8, 16, 4, 136),
                'snes': (320, 240, 0, 0, 0, 32, 28, 10, 16, 40, 8, 232),
                'genesis': (320, 224, 16, 1, 0, 40, 28, 8, 8, 16, 4, 216),
            }
            for port, (w, h, cam, compact, tiny, cols, rows, char_w, step, content,
                       margin, prompt) in expected.items():
                output = folder / f'{port}.out'
                per_port = folder / f'{port}.maco'
                per_port.write_text(
                    f'#include "{include}"\n'
                    'int ui_w = MACO_UI_W;\n'
                    'int ui_h = MACO_UI_H;\n'
                    'int ui_cam = MACO_UI_CAM_Y;\n'
                    '#if MACO_UI_COMPACT\nint compact = 1;\n#else\nint compact = 0;\n#endif\n'
                    '#if MACO_UI_TINY\nint tiny = 1;\n#else\nint tiny = 0;\n#endif\n'
                    f'#if MACO_UI_COLS == {cols} && MACO_UI_ROWS == {rows}\nint grid_ok = 1;\n'
                    '#else\nint grid_ok = 0;\n#endif\n'
                    f'#if MACO_UI_CHAR_W == {char_w} && MACO_UI_HUD_STEP == {step} && '
                    f'MACO_UI_CONTENT_Y == {content} && MACO_UI_MARGIN_X == {margin} && '
                    f'MACO_UI_PROMPT_Y == {prompt}\nint layout_ok = 1;\n#else\nint layout_ok = 0;\n#endif\n'
                    'WORLD {\n}\n', encoding='ascii')
                result = subprocess.run(
                    [str(COMPILER), '--port', port, '--preprocess', str(per_port), str(output)],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                text = output.read_text(encoding='utf-8')
                self.assertIn(f'int ui_w = {w};', text, port)
                self.assertIn(f'int ui_h = {h};', text, port)
                self.assertIn(f'int ui_cam = {cam};', text, port)
                self.assertIn(f'int compact = {compact};', text, port)
                self.assertIn(f'int tiny = {tiny};', text, port)
                self.assertIn('int grid_ok = 1;', text, port)
                self.assertIn('int layout_ok = 1;', text, port)

    def test_compiler_and_aot_translate_world_sprites(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = folder / 'world.maco'
            source.write_text(WORLD_SOURCE, encoding='ascii')
            pcode = self.compile_pcode(source, 'loopy', folder)
            program = parse_pcode(pcode.read_bytes())
            ops = [OP_NAMES.get(word >> 24) for word in program.words]
            self.assertIn('DRAW_SPRITE_WORLD', ops)
            self.assertIn('DRAW_SPRITE', ops)
            code, _, translator = generate(
                pcode.read_bytes(), 'loopy',
                {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'background', 'mode'},
                32, max_array_cells=1024)
            self.assertIn('maco_draw_sprite_world((uint8_t)', code)
            self.assertIn('#define MACO_ENABLE_WORLD_SPRITES 1\n', feature_defines(translator))

    def test_aot_world_sprite_applies_camera(self):
        if not CC.is_file():
            self.skipTest('host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = folder / 'world.maco'
            source.write_text(WORLD_SOURCE, encoding='ascii')
            pcode = self.compile_pcode(source, 'loopy', folder)
            code, _, translator = generate(
                pcode.read_bytes(), 'loopy',
                {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'background', 'mode'},
                32, max_array_cells=1024)
            (folder / 'maco_config.h').write_text(
                '#pragma once\n#define MACO_MAX_ENTITIES 8\n'
                '#define MACO_VIEW_W 256\n#define MACO_VIEW_H 224\n#define MACO_CAM_Y 16\n'
                '#define MACO_MAP_COUNT 1\n'
                f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
                '#define MACO_USE_STRINGS 1\n' + feature_defines(translator), encoding='ascii')
            (folder / 'game.c').write_text(
                code + '\n#include "maco_core.c"\n', encoding='ascii')
            exe = folder / ('world_aot' + ('.exe' if os.name == 'nt' else ''))
            result = subprocess.run(
                [str(CC), '-O2', '-Wall', '-Wextra', '-std=c99',
                 '-I' + str(folder), '-I' + str(ROOT / 'src/ports/native'),
                 str(folder / 'game.c'), str(ROOT / 'tools/test_world_sprite_aot.c'),
                 '-o', str(exe)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run([str(exe)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('OK: AOT world sprite camera', run.stdout)

    def test_vm_world_sprite_applies_camera(self):
        if not CC.is_file():
            self.skipTest('host C compiler unavailable')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            source = folder / 'world.maco'
            source.write_text(WORLD_SOURCE, encoding='ascii')
            pcode = self.compile_pcode(source, 'windows', folder)
            exe = folder / ('world_vm' + ('.exe' if os.name == 'nt' else ''))
            result = subprocess.run(
                [str(CC), '-O2', '-Wall', '-Wextra', '-std=c99',
                 '-DMACONDO_DISABLE_PERSISTENCE',
                 str(ROOT / 'tools/test_world_sprite_vm.c'),
                 str(ROOT / 'src/vm/vm.c'), '-o', str(exe)],
                cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            run = subprocess.run([str(exe), str(pcode)], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn('OK: VM world sprite camera', run.stdout)

    def test_world_hud_positions_evaluate_constant_macros(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            caps = Path(os.path.relpath(ROOT / 'examples/common/platform_caps.maco',
                                        folder)).as_posix()
            source = folder / 'hud.maco'
            source.write_text(
                f'#include "{caps}"\n'
                'int fps = 0;\n'
                'WORLD {\n'
                '    draw_text("BENCH", (MACO_UI_W - 5 * MACO_UI_CHAR_W) / 2, MACO_UI_ROW1);\n'
                '    draw_var(fps, MACO_UI_SAFE_X, MACO_UI_ROW2);\n'
                '}\n', encoding='ascii')
            pcode = self.compile_pcode(source, 'windows', folder)
            program = parse_pcode(pcode.read_bytes())
            self.assertEqual(len(program.hud), 2)
            self.assertEqual(program.hud[0][2:], (140, 16))
            self.assertEqual(program.hud[1][2:], (8, 32))

    def test_responsive_ui_header_avoids_per_console_loopy_branch(self):
        assets = (ROOT / 'examples/hard/siege_of_avalon/config/platform_assets.maco').read_text(
            encoding='utf-8')
        self.assertIn('MACO_UI_COMPACT', assets)
        self.assertNotIn('MACONDO_LOOPY', assets)
        self.assertIn('draw_sprite_world(', (
            ROOT / 'examples/hard/siege_of_avalon/gameplay/01_castle_grid.maco').read_text(
                encoding='utf-8'))

    def test_colombia_slider_responsive_layout_gamecube_and_msdos(self):
        """GameCube and MS-DOS share the roomy 320x240 sprite layout.

        Both ports draw the 128x128 board at (96, 48) in 4x4 and at (112, 64)
        in 3x3.  They must use the 1:1 gallery frame map (not the SNES
        256x224 map, which shifts the board 32 px right of its slot) and keep
        HUD/prompt rows inside the 320x240 safe area.
        """
        frame = json.loads((ROOT / 'examples/hard/colombia_slider/assets/maps/frame_ps1.json')
                           .read_text(encoding='utf-8'))
        width = frame['width']
        cells = frame['layers'][0]['data']
        slot = [(i % width, i // width) for i, tile in enumerate(cells) if tile == 3]
        xs = [c * 16 for c, _ in slot]
        ys = [r * 16 for _, r in slot]
        self.assertEqual((min(xs), min(ys), max(xs) + 16, max(ys) + 16),
                         (96, 48, 224, 176))
        # 4x4 board fills the slot; 3x3 board is centred with 16 px margins.
        self.assertEqual((96, 48, 96 + 128, 48 + 128),
                         (min(xs), min(ys), max(xs) + 16, max(ys) + 16))
        self.assertEqual((112 - 16, 64 - 16, 112 + 96 + 16, 64 + 96 + 16),
                         (min(xs), min(ys), max(xs) + 16, max(ys) + 16))

        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as name:
            folder = Path(name)
            caps = Path(os.path.relpath(ROOT / 'examples/common/platform_caps.maco',
                                        folder)).as_posix()
            assets = Path(os.path.relpath(
                ROOT / 'examples/hard/colombia_slider/config/platform_assets.maco',
                folder)).as_posix()
            for port in ('gamecube', 'msdos'):
                source = folder / f'{port}.maco'
                output = folder / f'{port}.out'
                layout_ok = (
                    'SPR_BOARD_X == 96 && SPR_BOARD_Y == 48 && '
                    'SPR_BOARD_X3 == 112 && SPR_BOARD_Y3 == 64 && '
                    'BOARD_PX == 128 && OFFSET_X == 96 && OFFSET_Y == 48 && '
                    'CS_HUD_Y0 == 0 && CS_HUD_Y1 == 16 && CS_HUD_Y2 == 32 && '
                    'CS_PROMPT_Y == 232 && CS_CHAR_W == 8 && '
                    'MACO_UI_W == 320 && MACO_UI_H == 240 && !CS_COMPACT')
                source.write_text(
                    f'#include "{caps}"\n#include "{assets}"\n'
                    f'#if {layout_ok}\nint layout_ok = 1;\n#else\nint layout_ok = 0;\n#endif\n'
                    'WORLD {\n}\n', encoding='ascii')
                result = subprocess.run(
                    [str(COMPILER), '--port', port, '--preprocess', str(source), str(output)],
                    cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                text = output.read_text(encoding='utf-8')
                self.assertIn('int layout_ok = 1;', text, port)
                self.assertIn('frame_ps1.json', text, port)
                self.assertNotIn('frame_snes.json', text, port)


if __name__ == '__main__':
    unittest.main()
