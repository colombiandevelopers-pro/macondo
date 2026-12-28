#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Unit tests for the ahead-of-time P-code translator (tools/native_aot.py).

They need macoc.exe (to produce the intermediate P-code) but no SDK or emulator.
"""
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
from native_aot import generate, parse_pcode  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
CAPS = {'text', 'tilemap', 'background', 'fade', 'save', 'audio', 'random'}


def pcode(source, port):
    with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
        output = Path(temp) / 'game.pcode'
        subprocess.run([str(COMPILER), '--port', port, str(source), str(output)], cwd=ROOT, check=True,
                       stdout=subprocess.DEVNULL)
        return output.read_bytes()


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class NativeAotTests(unittest.TestCase):
    def test_examples_translate_for_every_native_port(self):
        for source in ('examples/medium/platform/platform_game.maco', 'examples/beginner/platform8bitcolor/main.maco'):
            for port in ('snes', 'gbc', 'sms', 'gg', 'pce', 'gba', 'jaguar', 'sg1000', 'coleco'):
                code, program, _ = generate(pcode(ROOT / source, port), port, CAPS, 16)
                self.assertIn('void maco_event_world(void)', code)
                # Every goto has a matching label in the same file.
                labels = set(re.findall(r'^(L\d+):', code, re.M))
                for target in re.findall(r'goto (L\d+);', code):
                    self.assertIn(target, labels)
                self.assertNotIn('static int16_t r', code, 'registers must be event locals')

    def test_parallax_layers_translate_for_background_capable_ports(self):
        data = pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', 'dreamcast')
        code, _, _ = generate(data, 'dreamcast', CAPS, 16)
        self.assertIn('maco_draw_background(23, 2);', code)
        self.assertIn('maco_draw_background(19, 1);', code)
        self.assertIn('maco_draw_background(24, 0);', code)

    def test_expressions_are_folded(self):
        code, _, _ = generate(pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', 'gbc'), 'gbc', CAPS, 16)
        self.assertIn('if (!((maco_v1) == (2))) goto', code)
        self.assertIn('maco_p2[s] = (15);', code)

    def test_dead_register_elimination_keeps_modulo_condition(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'modulo.maco'
            source.write_text('int v = 0;\nint d = 2;\nint out = 0;\nWORLD {\n'
                              '    if (v % d == 1) {\n        out = 7;\n    }\n'
                              '    if (v % d == 0) {\n        out = 3;\n    }\n}\n',
                              encoding='ascii')
            data = pcode(source, 'gba')
        code, _, _ = generate(data, 'gba', CAPS, 16)
        # The register holding the modulo result feeds a folded equality test;
        # liveness must not mistake the '==' in the condition for an assignment.
        self.assertEqual(code.count('% r1) : 0;'), 2, code)
        self.assertIn('if (!(r0 == (1))) goto', code)
        self.assertIn('if (!(r0 == (0))) goto', code)

    def test_constant_divisor_folds_division_guard(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'divide.maco'
            source.write_text('int v = 10;\nint out = 0;\nWORLD {\n'
                              '    out = v / 2;\n    out = out % 4;\n}\n',
                              encoding='ascii')
            data = pcode(source, 'pce')
        code, _, _ = generate(data, 'pce', CAPS, 16)
        # Constant divisors must not keep a register guard or a variable
        # division, so cc65 can reduce the whole expression to a constant.
        self.assertIn('/ (2)', code)
        self.assertIn('% (4)', code)
        self.assertNotIn('? (int16_t)', code)

    def test_spawn_inside_an_event_checks_the_caller(self):
        code, _, _ = generate(pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', 'pce'), 'pce', CAPS, 16)
        self.assertIn('if (!maco_active[s] || maco_gen[s] != g) return;', code)

    def test_unsupported_features_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'metrics.maco'
            source.write_text('int fps=0;\nint ents=0;\nint spr=0;\nWORLD {\n    benchmark_metrics(fps, ents, spr);\n}\n', encoding='ascii')
            data = pcode(source, 'snes')
            code, _, _ = generate(data, 'snes', CAPS, 16)
            self.assertIn('maco_active_count()', code)
            self.assertIn('maco_drawn_sprites', code)
            map_src = Path(temp) / 'smap.maco'
            map_src.write_text('WORLD {\n    map_create(16, 12, 0);\n}\n', encoding='ascii')
            map_data = pcode(map_src, 'dreamcast')
            with self.assertRaises(ValueError):
                generate(map_data, 'snes', CAPS, 16)

    def test_arrays_reserve_only_declared_cells_and_respect_port_budget(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'array.maco'
            source.write_text('int values[12];\nWORLD {\n    values[0] = 7;\n}\n', encoding='ascii')
            data = pcode(source, 'dreamcast')
        code, _, translator = generate(data, 'dreamcast', CAPS, 32, max_array_cells=12)
        self.assertIn('maco_array_store(', code)
        self.assertEqual(translator.array_cells, 12)
        with self.assertRaisesRegex(ValueError, 'supports at most 11'):
            generate(data, 'dreamcast', CAPS, 32, max_array_cells=11)

    def test_banked_event_segments_emit_thunks_and_exported_events(self):
        data = pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', 'nes')
        code, _, translator = generate(data, 'nes', CAPS, 8, max_array_cells=64,
                                       event_segments=True)
        self.assertIn('#pragma code-name(push, "E_update_', code)
        self.assertIn('void ev_world(uint8_t s) {', code)
        self.assertIn('void maco_thunk_update_', code)
        self.assertIn('maco_thunk_update_', code)
        self.assertIn('void maco_thunk_world(uint8_t s);', code)
        self.assertIn('world', translator.event_names)
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'function.maco'
            source.write_text('int v0 = 0;\nFUNCTION helper() {\n    v0 = v0 + 1;\n}\n'
                              'ENTITY A {\n    ON_UPDATE {\n        call(helper);\n    }\n}\n'
                              'WORLD {\n}\n', encoding='ascii')
            data = pcode(source, 'nes')
        code, _, translator = generate(data, 'nes', CAPS, 8, max_array_cells=64,
                                       event_segments=True)
        self.assertIn('void ev_function_0(uint8_t s) {', code)
        self.assertIn('ev_function_0(s);', code)
        self.assertNotIn('push, "E_function_', code)
        self.assertNotIn('maco_thunk_function_', code)
        self.assertNotIn('function_0', translator.event_names)
        self.assertIn('function_0', translator.function_names)

    def test_small_port_rejects_arrays_over_hardware_budget(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'array.maco'
            source.write_text('int values[65];\nWORLD {}\n', encoding='ascii')
            data = pcode(source, 'dreamcast')
        with self.assertRaisesRegex(ValueError, 'supports at most 64'):
            generate(data, 'dreamcast', CAPS, 32, max_array_cells=64)

    def test_required_entity_slots_sizes_chess_and_respects_caps(self):
        from native_aot import required_entity_slots
        data = pcode(ROOT / 'examples/hard/chess/main.maco', 'msdos')
        program = parse_pcode(data)
        self.assertEqual(required_entity_slots(program, 100), 70)
        self.assertEqual(required_entity_slots(program, 200), 70)
        self.assertEqual(required_entity_slots(program, 64), 64)

    def test_chess_arrays_and_dynamic_sprites_translate_for_dreamcast(self):
        data = pcode(ROOT / 'examples/hard/chess/main.maco', 'dreamcast')
        code, _, _ = generate(data, 'dreamcast',
                              {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background'}, 32)
        self.assertIn('maco_array_load(', code)
        self.assertIn('maco_array_store(', code)
        self.assertIn('maco_draw_sprite(', code)

    def test_chess_backgrounds_translate_for_ps1_and_dreamcast(self):
        caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background'}
        for port in ('ps1', 'dreamcast'):
            with self.subTest(port=port):
                chess, _, _ = generate(pcode(ROOT / 'examples/hard/chess/main.maco', port), port, caps, 32)
                platform, _, _ = generate(
                    pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', port), port, caps, 32)
                self.assertIn('maco_background_id =', chess)
                self.assertIn('maco_draw_sprite((uint8_t)(maco_v63),', chess)
                self.assertIn('maco_load_resource(', chess)
                self.assertIn('maco_unload_resource(', chess)
                self.assertIn('maco_set_tilemap(0);', platform)
                self.assertIn('void maco_event_update', platform)
                self.assertNotIn('MACONDO_PCODE', chess + platform)

    def test_native_port_adapters_wire_ps1_maps_and_dreamcast_backgrounds(self):
        ps1 = (ROOT / 'src/ports/native/plat_ps1.c').read_text(encoding='utf-8')
        dreamcast = (ROOT / 'src/ports/native/plat_console.c').read_text(encoding='utf-8')
        self.assertIn('hal_register_asset(maco_asset_ids[i]', ps1)
        self.assertIn('hal_platform_solid(level, x, y)', ps1)
        self.assertIn('hal_draw_tilemap(scroll_x, maco_platform_level)', ps1)
        self.assertIn('console_disc_graphics_init()', dreamcast)
        self.assertIn('console_video_image(background', dreamcast)

    def test_set_mode_is_optional_per_platform(self):
        with tempfile.TemporaryDirectory(prefix='maco-aot-', dir=ROOT / 'build') as temp:
            source = Path(temp) / 'mode.maco'
            source.write_text('WORLD {\n    set_mode(640, 480);\n}\n', encoding='ascii')
            data = pcode(source, 'n64')
            code, _, _ = generate(data, 'n64', CAPS | {'mode'}, 32)
            self.assertIn('maco_set_mode(r1, r2);', code)
            code, _, _ = generate(data, 'n64', CAPS, 32)
            self.assertNotIn('maco_set_mode(', code)

    def test_port_must_match(self):
        data = pcode(ROOT / 'examples/beginner/platform8bitcolor/main.maco', 'gbc')
        with self.assertRaises(ValueError):
            generate(data, 'sms', CAPS, 16)


if __name__ == '__main__':
    unittest.main()
