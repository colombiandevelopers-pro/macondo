#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Tests for the Level 2 ports (documentation/ports que faltan - arquitectura final.txt).

Mega Duck / Cougar Boy (``megaduck``): unit checks of the ROM validator, the
shared Game Boy asset formats the port reuses, the compiler integration
(platform macros, aliases, output extension), and, when GBDK-2020 with the
``duck`` target and the SameDuck libretro core are installed, an end-to-end
build of platform8bitcolor and test_battery plus a headless boot that must
render pixels and emit audio.
"""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import emulator_paths  # noqa: E402
import make_native_8bit_assets as assets  # noqa: E402
import build_level2_ports as level2  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
EXAMPLES = {
    'platform8bitcolor': ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    'test_battery': ROOT / 'examples/test/test_battery/main.maco',
}
GBDK = emulator_paths.config_path('gbdk', default='.toolchain/gbdk')


class Failure(Exception):
    pass


def _rom(size=32768, head=b'\xc3\x50\x01'):
    data = bytearray(b'\xff' * size)
    data[:len(head)] = head
    return bytes(data)


class MegaDuckRomValidator(unittest.TestCase):
    def test_valid_unbanked_image(self):
        self.assertEqual(level2.validate_megaduck_rom(_rom(), Failure), {'rom_used': 32768, 'banks': 2})

    def test_banked_image_size(self):
        self.assertEqual(level2.validate_megaduck_rom(_rom(65536), Failure)['banks'], 4)

    def test_wrong_sizes_are_rejected(self):
        for size in (16384, 32768 + 100, 4 * 1024 * 1024):
            with self.assertRaises(Failure):
                level2.validate_megaduck_rom(_rom(size), Failure)

    def test_game_boy_header_is_rejected(self):
        data = bytearray(_rom())
        data[0x104:0x108] = level2.NINTENDO_LOGO_HEAD
        with self.assertRaises(Failure):
            level2.validate_megaduck_rom(bytes(data), Failure)

    def test_empty_entry_point_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_megaduck_rom(b'\xff' * 32768, Failure)


class MegaDuckSharesGameBoyAssets(unittest.TestCase):
    """The port feeds the 'gb' asset branch: 4 shades, 2bpp planar tiles, GB tone periods."""

    def test_quantize_has_four_shades(self):
        shades = {assets.quantize(c, 'gb')[0] for c in
                  [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)]}
        self.assertEqual(len(shades), 4)

    def test_tile_is_16_bytes_two_bitplanes(self):
        grid = [[3] * 8] + [[0] * 8] * 7
        tile = assets.encode_tile('gb', grid)
        self.assertEqual(len(tile), 16)
        self.assertEqual(tile[2:], bytes(14))

    def test_tone_period_uses_game_boy_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n', encoding='ascii')
            notes = assets.parse_tones(path, 'gb')
        self.assertEqual(notes[0], (2048 - round(131072 / 440), 10))

    def test_small_console_maps_megaduck_to_gb_assets(self):
        text = (ROOT / 'tools/native_small_console.py').read_text(encoding='utf-8')
        self.assertIn("gb_family = port in ('gb', 'megaduck')", text)
        self.assertIn("asset_port = 'gb' if gb_family else port", text)

    def test_platform_layer_swaps_envelope_nybbles_for_duck(self):
        text = (ROOT / 'src/ports/native/plat_gbdk.c').read_text(encoding='utf-8')
        self.assertIn('defined(__TARGET_duck)', text)
        self.assertIn('NR12_REG = GB_ENV(0x73)', text)
        self.assertNotIn('defined(__TARGET_gb)\n#define MACO_COLOR', text)


class MegaDuckIntegration(unittest.TestCase):
    def test_port_ids_and_aliases(self):
        import native_aot
        for name in ('megaduck', 'duck', 'cougarboy'):
            self.assertEqual(native_aot.PORT_IDS[name], 77)
        self.assertIn('megaduck', native_aot.MAP_OVERLAY_PORTS)
        bytecode = (ROOT / 'src/vm/bytecode.h').read_text(encoding='utf-8')
        self.assertIn('#define PCODE_PORT_MEGADUCK 77', bytecode)
        self.assertEqual(level2.LEVEL2_BUILDERS['megaduck'], level2.build_megaduck)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'duck', str(EXAMPLES['test_battery']), 'x.gb'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.bin', result.stderr)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_platform_macros(self):
        from native_aot import parse_pcode
        names = ['MACONDO_MEGADUCK', 'MACONDO_GB', 'MACONDO_PLATFORM', 'MACONDO_8BIT', 'MACONDO_LOW_RESOURCE',
                 'MACONDO_SOUND_M8T', 'MACONDO_SOUND_WAV', 'MACONDO_HAS_STRINGS', 'MACONDO_SCREEN_W',
                 'MACONDO_SCREEN_H', 'MACONDO_HAS_MAP_OVERLAY', 'MACONDO_HAS_SCRIPT_MAPS', 'MACONDO_HAS_SAVE',
                 'MACONDO_MAX_ENTITIES', 'MACONDO_CAM_Y']
        expected = [1, 0, 77, 1, 1, 1, 0, 0, 160, 144, 1, 0, 0, 8, 96]
        # Only the active port's MACONDO_<NAME> is defined; #if treats the others as 0.
        source = ''.join(f'#if {name}\nint v{i}={name};\n#else\nint v{i}=0;\n#endif\n'
                         for i, name in enumerate(names)) + 'WORLD {}\n'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            src = Path(temporary) / 'main.maco'
            src.write_text(source, encoding='ascii')
            for alias in ('megaduck', 'duck', 'cougarboy'):
                out = Path(temporary) / f'{alias}.pcode'
                result = subprocess.run([str(COMPILER), '--port', alias, str(src), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = [v[-1] for v in parse_pcode(out.read_bytes()).variables]
                self.assertEqual(dict(zip(names, values)), dict(zip(names, expected)), alias)


def _gbdk_ready():
    return COMPILER.is_file() and (GBDK / 'lib/duck/duck.lib').is_file()


@unittest.skipUnless(_gbdk_ready(), 'macoc or GBDK duck target missing')
class MegaDuckBuild(unittest.TestCase):
    def build(self, name, out):
        result = subprocess.run([str(COMPILER), '--port', 'megaduck', str(EXAMPLES[name]), str(out)],
                                cwd=ROOT, capture_output=True, text=True, errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('Created native Mega Duck ROM', result.stdout + result.stderr)
        return out.read_bytes()

    def test_examples_build_and_boot(self):
        core = emulator_paths.cores_dir() / 'sameduck_libretro.dll'
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name in EXAMPLES:
                rom = temp / (name + '.bin')
                data = self.build(name, rom)
                level2.validate_megaduck_rom(data, Failure)
                self.assertNotEqual(data[0x104:0x108], level2.NINTENDO_LOGO_HEAD)
                if not core.is_file():
                    continue
                presses = ['--press', 'START:150-160'] if name == 'platform8bitcolor' else []
                result = subprocess.run(
                    [sys.executable, str(runner), str(core), str(rom), str(temp / 'f.ppm'),
                     '--frames', '400', '--audio-wav', str(temp / 'a.wav'),
                     '--system-dir', str(emulator_paths.system_dir()), *presses],
                    cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=600)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)
                self.assertGreater(int(re.search(r'audio peak (\d+)', text).group(1)), 0, text)
            if not core.is_file():
                self.skipTest('sameduck libretro core missing (ROMs were built and validated)')


def _prg(size=1000, load=0x1001):
    data = bytearray(size)
    data[0:2] = load.to_bytes(2, 'little')
    data[2:7] = b'\x0b\x10\x0a\x00\x9e'          # link, line 10, SYS
    return bytes(data)


class Plus4PrgValidator(unittest.TestCase):
    def test_valid_prg(self):
        info = level2.validate_plus4_prg(_prg(), Failure)
        self.assertEqual(info['prg_bytes'], 1000)

    def test_wrong_load_address_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_plus4_prg(_prg(load=0x0801), Failure)

    def test_missing_sys_stub_is_rejected(self):
        data = bytearray(_prg())
        data[6] = 0
        with self.assertRaises(Failure):
            level2.validate_plus4_prg(bytes(data), Failure)

    def test_oversize_program_is_rejected_with_budget(self):
        with self.assertRaises(Failure) as caught:
            level2.validate_plus4_prg(_prg(level2.PLUS4_PRG_LIMIT + 3), Failure)
        self.assertIn('budget', str(caught.exception))

    def test_bss_into_charset_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_plus4_prg(_prg(), Failure, bss_end=level2.PLUS4_CHARSET)


class Plus4TedAssets(unittest.TestCase):
    def test_palette_has_121_distinct_colours(self):
        self.assertEqual(len(assets.TED_PALETTE), 128)
        self.assertEqual(len(set(assets.TED_PALETTE)), 121)

    def test_quantize_returns_ted_colour_byte(self):
        index, rgb = assets.quantize((255, 255, 255), 'plus4')
        self.assertEqual(index & 15, 1)            # grey hue at the top luminance
        self.assertEqual(index >> 4, 7)
        index, _ = assets.quantize((0, 0, 0), 'plus4')
        self.assertEqual(index, 0)
        red, _ = assets.quantize((200, 40, 40), 'plus4')
        self.assertEqual(red & 15, 2)

    def test_fade_lowers_luminance_and_keeps_hue(self):
        color = (6 << 4) | 5
        self.assertEqual(assets._fade_color('plus4', color, 8), color)
        self.assertEqual(assets._fade_color('plus4', color, 0), 0)
        half = assets._fade_color('plus4', color, 4)
        self.assertEqual(half & 15, 5)
        self.assertLess(half >> 4, 6)

    def test_tile_is_one_bit_per_pixel(self):
        grid = [[1, 0, 0, 0, 0, 0, 0, 1]] + [[0] * 8] * 7
        self.assertEqual(assets.encode_tile('plus4', grid), bytes([0x81]) + bytes(7))

    def test_tone_period_uses_ted_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n0 5\n', encoding='ascii')
            notes = assets.parse_tones(path, 'plus4')
        self.assertEqual(notes, [(round(1024 - 110840 / 440), 10), (0, 5)])


class Plus4Integration(unittest.TestCase):
    def test_port_ids_and_aliases(self):
        import native_aot
        for name in ('plus4', 'c16', 'ted'):
            self.assertEqual(native_aot.PORT_IDS[name], 78)
        bytecode = (ROOT / 'src/vm/bytecode.h').read_text(encoding='utf-8')
        self.assertIn('#define PCODE_PORT_PLUS4    78', bytecode)
        self.assertEqual(level2.LEVEL2_BUILDERS['plus4'], level2.build_plus4)
        build_port = (ROOT / 'tools/build_port.py').read_text(encoding='utf-8')
        self.assertIn("'c16': 'plus4', 'ted': 'plus4'", build_port)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'c16', str(EXAMPLES['test_battery']), 'x.bin'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.prg', result.stderr)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_platform_macros(self):
        from native_aot import parse_pcode
        names = ['MACONDO_PLUS4', 'MACONDO_C64', 'MACONDO_PLATFORM', 'MACONDO_8BIT', 'MACONDO_LOW_RESOURCE',
                 'MACONDO_SOUND_M8T', 'MACONDO_SOUND_WAV', 'MACONDO_PCM_AUDIO', 'MACONDO_HAS_STRINGS',
                 'MACONDO_SCREEN_W', 'MACONDO_SCREEN_H', 'MACONDO_HAS_MAP_OVERLAY', 'MACONDO_HAS_SCRIPT_MAPS',
                 'MACONDO_HAS_SAVE', 'MACONDO_HAS_BACKGROUND', 'MACONDO_HAS_SCROLL']
        expected = [1, 0, 78, 1, 1, 1, 0, 0, 0, 320, 200, 0, 0, 0, 0, 0]
        source = ''.join(f'#if {name}\nint v{i}={name};\n#else\nint v{i}=0;\n#endif\n'
                         for i, name in enumerate(names)) + 'WORLD {}\n'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            src = Path(temporary) / 'main.maco'
            src.write_text(source, encoding='ascii')
            for alias in ('plus4', 'c16', 'ted'):
                out = Path(temporary) / f'{alias}.pcode'
                result = subprocess.run([str(COMPILER), '--port', alias, str(src), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = [v[-1] for v in parse_pcode(out.read_bytes()).variables]
                self.assertEqual(dict(zip(names, values)), dict(zip(names, expected)), alias)


def _cc65_plus4_ready():
    return COMPILER.is_file() and (emulator_paths.config_path('cc65', default='.toolchain/cc65') / 'lib/plus4.lib').is_file()


@unittest.skipUnless(_cc65_plus4_ready(), 'macoc or the cc65 plus4 target missing')
class Plus4Build(unittest.TestCase):
    def test_examples_build_and_boot(self):
        core = emulator_paths.cores_dir() / 'vice_xplus4_libretro.dll'
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name in EXAMPLES:
                prg = temp / (name + '.prg')
                result = subprocess.run([str(COMPILER), '--port', 'plus4', str(EXAMPLES[name]), str(prg)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn('Created native Plus/4 PRG', result.stdout + result.stderr)
                level2.validate_plus4_prg(prg.read_bytes(), Failure)
                if not core.is_file():
                    continue
                presses = ['--press', 'B:300-310'] if name == 'platform8bitcolor' else []
                result = subprocess.run(
                    [sys.executable, str(runner), str(core), str(prg), str(temp / 'f.ppm'),
                     '--frames', '600', '--audio-wav', str(temp / 'a.wav'),
                     '--system-dir', str(emulator_paths.system_dir()), *presses],
                    cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=900)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)
                self.assertGreater(int(re.search(r'audio peak (\d+)', text).group(1)), 0, text)
            if not core.is_file():
                self.skipTest('vice_xplus4 libretro core missing (PRGs were built and validated)')


def _tap(payload=1000, start=0x0501, autorun=0xC7):
    end = start + payload - 1
    header = bytes([0x16] * 4 + [0x24, 0, 0, 0x00, autorun, end >> 8, end & 255, start >> 8, start & 255, 0])
    return header + b'GAME\x00' + bytes(payload)


class OricTapValidator(unittest.TestCase):
    def test_valid_tap(self):
        info = level2.validate_oric_tap(_tap(), Failure)
        self.assertEqual((info['start'], info['payload'], info['autorun']), (0x0501, 1000, 0xC7))

    def test_not_a_tap_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_oric_tap(b'\x00' * 64, Failure)

    def test_wrong_load_address_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_oric_tap(_tap(start=0x0600), Failure)

    def test_load_only_tape_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_oric_tap(_tap(autorun=0), Failure)

    def test_oversize_program_is_rejected_with_budget(self):
        with self.assertRaises(Failure) as caught:
            level2.validate_oric_tap(_tap(payload=level2.ORIC_LIMIT + 1), Failure)
        self.assertIn('budget', str(caught.exception))

    def test_bss_into_stack_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_oric_tap(_tap(), Failure, bss_end=level2.ORIC_RAMEND - level2.ORIC_STACK + 1)


class OricAssets(unittest.TestCase):
    def test_quantize_uses_the_eight_oric_colours(self):
        self.assertEqual(assets.quantize((250, 10, 10), 'oric')[0], 1)
        self.assertEqual(assets.quantize((88, 176, 248), 'oric')[0], 6)     # default sky -> cyan paper
        self.assertEqual(assets.quantize((255, 255, 255), 'oric')[0], 7)

    def test_cell_byte_has_bit6_and_keeps_six_columns(self):
        grid = [[1, 0, 1, 0, 0, 0, 0, 1]] + [[0] * 8] * 7
        data = assets.encode_tile('oric', grid)
        self.assertEqual(len(data), 8)
        self.assertTrue(all(b & 0x40 for b in data))
        self.assertEqual(data[0], 0x40 | 0b100001)     # columns 0 and 7 kept, column 2 dropped

    def test_font_keeps_columns_zero_to_five(self):
        grid = [[0, 1, 1, 1, 1, 1, 0, 0]] + [[0] * 8] * 7
        self.assertEqual(assets.encode_tile('oric_font', grid)[0], 0x40 | 0b011111)

    def test_tone_period_uses_ay_1mhz_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n', encoding='ascii')
            self.assertEqual(assets.parse_tones(path, 'oric'), [(round(1000000 / (16 * 440)), 10)])

    def test_fade_reaches_black(self):
        self.assertEqual(assets._fade_color('oric', 6, 0), 0)
        self.assertEqual(assets._fade_color('oric', 6, 8), 6)


class X16PrgValidator(unittest.TestCase):
    def test_valid_prg(self):
        self.assertEqual(level2.validate_x16_prg(_prg(load=0x0801), Failure)['prg_bytes'], 1000)

    def test_wrong_load_address_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_x16_prg(_prg(load=0x1001), Failure)

    def test_oversize_program_is_rejected_with_budget(self):
        with self.assertRaises(Failure) as caught:
            level2.validate_x16_prg(_prg(level2.X16_LIMIT + 3, load=0x0801), Failure)
        self.assertIn('budget', str(caught.exception))


class X16VeraAssets(unittest.TestCase):
    def test_tile_is_4bpp_high_nibble_left(self):
        grid = [[1, 2, 3, 4, 5, 6, 7, 15]] + [[0] * 8] * 7
        data = assets.encode_tile('x16', grid)
        self.assertEqual(len(data), 32)
        self.assertEqual(data[:4], bytes([0x12, 0x34, 0x56, 0x7F]))

    def test_colour_is_vera_12bit_word(self):
        self.assertEqual(assets.quantize((255, 0, 0), 'x16')[0], 0x0F00)
        self.assertEqual(assets.quantize((0, 0, 255), 'x16')[0], 0x000F)
        self.assertEqual(assets._fade_color('x16', 0x0FFF, 4), 0x0777)

    def test_tone_word_uses_psg_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n', encoding='ascii')
            self.assertEqual(assets.parse_tones(path, 'x16'), [(round(440 * 131072 / 48828.125), 10)])


class OricX16Integration(unittest.TestCase):
    def test_port_ids_and_aliases(self):
        import native_aot
        for name in ('oric', 'atmos', 'oric1'):
            self.assertEqual(native_aot.PORT_IDS[name], 79)
        for name in ('x16', 'cx16', 'commanderx16'):
            self.assertEqual(native_aot.PORT_IDS[name], 80)
        bytecode = (ROOT / 'src/vm/bytecode.h').read_text(encoding='utf-8')
        self.assertIn('#define PCODE_PORT_ORIC     79', bytecode)
        self.assertIn('#define PCODE_PORT_X16      80', bytecode)
        self.assertEqual(level2.LEVEL2_BUILDERS['oric'], level2.build_oric)
        self.assertEqual(level2.LEVEL2_BUILDERS['x16'], level2.build_x16)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_wrong_extension_is_rejected(self):
        for port, bad, good in (('atmos', 'x.prg', '.tap'), ('cx16', 'x.tap', '.prg')):
            result = subprocess.run([str(COMPILER), '--port', port, str(EXAMPLES['test_battery']), bad],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(good, result.stderr)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_platform_macros(self):
        from native_aot import parse_pcode
        names = ['MACONDO_ORIC', 'MACONDO_X16', 'MACONDO_PLATFORM', 'MACONDO_8BIT', 'MACONDO_LOW_RESOURCE',
                 'MACONDO_SOUND_M8T', 'MACONDO_SOUND_WAV', 'MACONDO_HAS_STRINGS', 'MACONDO_SCREEN_W',
                 'MACONDO_SCREEN_H', 'MACONDO_HAS_SCRIPT_MAPS', 'MACONDO_HAS_SAVE']
        expected = {'oric': [1, 0, 79, 1, 1, 1, 0, 0, 304, 200, 0, 0],
                    'x16': [0, 1, 80, 1, 1, 1, 0, 0, 320, 240, 0, 0]}
        source = ''.join(f'#if {name}\nint v{i}={name};\n#else\nint v{i}=0;\n#endif\n'
                         for i, name in enumerate(names)) + 'WORLD {}\n'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            src = Path(temporary) / 'main.maco'
            src.write_text(source, encoding='ascii')
            for alias, port in (('oric', 'oric'), ('atmos', 'oric'), ('oric1', 'oric'),
                                ('x16', 'x16'), ('cx16', 'x16'), ('commanderx16', 'x16')):
                out = Path(temporary) / f'{alias}.pcode'
                result = subprocess.run([str(COMPILER), '--port', alias, str(src), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = [v[-1] for v in parse_pcode(out.read_bytes()).variables]
                self.assertEqual(dict(zip(names, values)), dict(zip(names, expected[port])), alias)


def _cc65_ready(target):
    return COMPILER.is_file() and (emulator_paths.config_path('cc65', default='.toolchain/cc65') / f'lib/{target}.lib').is_file()


@unittest.skipUnless(_cc65_ready('atmos') and _cc65_ready('cx16'), 'macoc or the cc65 atmos/cx16 targets missing')
class OricX16Build(unittest.TestCase):
    """Both examples build and pass the image validators (emulator runs: build/oric_run.py, build/x16_run.py)."""

    def test_examples_build(self):
        with tempfile.TemporaryDirectory() as temporary:
            for port, suffix, marker, validate in (
                    ('oric', '.tap', 'Created native Oric Atmos tape', level2.validate_oric_tap),
                    ('x16', '.prg', 'Created native Commander X16 PRG', level2.validate_x16_prg)):
                for name in EXAMPLES:
                    image = Path(temporary) / (name + suffix)
                    result = subprocess.run([str(COMPILER), '--port', port, str(EXAMPLES[name]), str(image)],
                                            cwd=ROOT, capture_output=True, text=True, errors='replace')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(marker, result.stdout + result.stderr)
                    validate(image.read_bytes(), Failure)


def _dragon_cas(payload=1000, load=None, exec_address=None):
    load = level2.DRAGON_LOAD_ADDRESS if load is None else load
    return level2.make_dragon_cas('GAME', load, load if exec_address is None else exec_address, bytes(payload))


class DragonCasValidator(unittest.TestCase):
    def test_valid_tape(self):
        info = level2.validate_dragon_cas(_dragon_cas(), Failure)
        self.assertEqual((info['load'], info['exec'], info['payload']), (0x1E00, 0x1E00, 1000))
        self.assertEqual(info['blocks'], 1 + 4 + 1)            # namefile, 4 x <=255-byte data blocks, EOF

    def test_block_checksum_is_verified(self):
        data = bytearray(_dragon_cas())
        data[300] ^= 0xFF
        with self.assertRaises(Failure):
            level2.validate_dragon_cas(bytes(data), Failure)

    def test_wrong_load_address_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_dragon_cas(_dragon_cas(load=0x0600), Failure)

    def test_exec_outside_program_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_dragon_cas(_dragon_cas(exec_address=0x1000), Failure)

    def test_oversize_program_is_rejected_with_budget(self):
        with self.assertRaises(Failure) as caught:
            level2.validate_dragon_cas(_dragon_cas(payload=level2.DRAGON_LIMIT + 1), Failure)
        self.assertIn('budget', str(caught.exception))

    def test_bss_into_stack_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_dragon_cas(_dragon_cas(), Failure, bss_end=level2.DRAGON_RAM_LIMIT + 1)

    def test_dragon_dos_binary_from_cmoc_is_parsed(self):
        body = bytes(range(16))
        data = bytes([0x55, 0x02, 0x1E, 0x00, 0x00, 16, 0x1E, 0x04, 0xAA]) + body
        self.assertEqual(level2.parse_decb_bin(data, Failure, 'x'), ([(0x1E00, body)], 0x1E04))


class DragonAssets(unittest.TestCase):
    def test_sky_and_transparent_pixels_are_off(self):
        import make_6809_assets as m
        sky = (88, 176, 248)
        self.assertEqual(m.dither_bit(sky, sky, 0, 0), 0)
        self.assertEqual(m.dither_bit(None, sky, 0, 0), 0)
        self.assertEqual(m.dither_bit((255, 255, 255), sky, 3, 3), 1)

    def test_dither_density_follows_luminance(self):
        import make_6809_assets as m
        sky = (0, 0, 255)
        dark = sum(m.dither_bit((60, 60, 60), sky, x, y) for x in range(4) for y in range(4))
        light = sum(m.dither_bit((200, 200, 200), sky, x, y) for x in range(4) for y in range(4))
        self.assertLess(dark, light)

    def test_sprite_frame_is_64_bytes_with_mirror(self):
        import make_6809_assets as m
        image = [[None] * 16 for _ in range(16)]
        image[0][0] = (255, 255, 255)
        data = m._dragon_sprite(image, (88, 176, 248))
        self.assertEqual(len(data), 64)
        self.assertEqual(data[0:2], bytes([0x80, 0x00]))
        self.assertEqual(data[32:34], bytes([0x00, 0x01]))      # mirrored copy

    def test_tone_period_follows_loop_timing(self):
        import make_6809_assets as m
        p = m.dragon_period(440)
        hz = m.DRAGON_CLOCK / (2 * (8 * p + m.DRAGON_TONE_OVERHEAD))
        self.assertAlmostEqual(hz, 440, delta=3)


def _thomson_k7(payload=1000, load=None):
    load = level2.THOMSON_LOAD_ADDRESS if load is None else load
    return level2.make_thomson_k7('GAME', [(load, bytes(payload))], load)


class ThomsonK7Validator(unittest.TestCase):
    def test_valid_tape(self):
        info = level2.validate_thomson_k7(_thomson_k7(), Failure)
        self.assertEqual((info['load'], info['exec'], info['payload']), (0x3000, 0x3000, 1000))

    def test_header_names_a_bin_file(self):
        data = _thomson_k7()
        self.assertEqual(data[:16], b'\x01' * 16)
        self.assertEqual(data[16:20], b'\x3C\x5A\x00\x10')
        self.assertEqual(data[20:31], b'GAME    BIN')
        self.assertNotIn(b'BAS\x00', data[:32])                 # Theodore autostarts LOADM"",,R

    def test_block_checksum_is_verified(self):
        data = bytearray(_thomson_k7())
        data[60] ^= 0x55
        with self.assertRaises(Failure):
            level2.validate_thomson_k7(bytes(data), Failure)

    def test_wrong_load_address_is_rejected(self):
        with self.assertRaises(Failure):
            level2.validate_thomson_k7(_thomson_k7(load=0x2200), Failure)

    def test_oversize_program_is_rejected_with_budget(self):
        with self.assertRaises(Failure) as caught:
            level2.validate_thomson_k7(_thomson_k7(payload=level2.THOMSON_LIMIT + 1), Failure)
        self.assertIn('budget', str(caught.exception))


class ThomsonAssets(unittest.TestCase):
    def test_row_keeps_two_colours_with_sky_as_background(self):
        import make_thomson_assets as m
        sky = m.nearest((88, 176, 248))
        red = m.nearest((255, 0, 0))
        forme, colour, lost = m.encode_row([sky, red, sky, red, sky, sky, sky, red], sky)
        self.assertEqual(colour, (red << 4) | sky)
        self.assertEqual(forme, 0b01010001)
        self.assertEqual(lost, 0)

    def test_third_colour_is_mapped_to_the_nearer_one(self):
        import make_thomson_assets as m
        black, white, grey = 0, 7, 8
        forme, colour, lost = m.encode_row([black] * 4 + [white] * 3 + [grey], black)
        self.assertEqual(lost, 1)
        self.assertEqual(colour, (white << 4) | black)

    def test_sprites_never_use_the_sky_colour(self):
        import make_thomson_assets as m
        sky = m.nearest((88, 176, 248))
        image = [[(0x90, 0x30, 0xC0)] * 16 for _ in range(16)]  # the purple blob: nearest colour is the sky
        data = m.encode_sprite(image, sky)
        self.assertEqual(len(data), 96)
        self.assertNotEqual(data[2] >> 4, sky)
        self.assertEqual(data[0:2], b'\xff\xff')

    def test_tone_period_follows_loop_timing(self):
        import make_thomson_assets as m
        p = m.thomson_period(440)
        hz = 1000000 / (2 * (8 * p + m.THOMSON_TONE_OVERHEAD))
        self.assertAlmostEqual(hz, 440, delta=3)


class DragonThomsonIntegration(unittest.TestCase):
    def test_port_ids_and_aliases(self):
        import native_aot
        for name in ('dragon', 'dragon32', 'dragon64', 'd32'):
            self.assertEqual(native_aot.PORT_IDS[name], 81)
        for name in ('thomson', 'mo5', 'to7'):
            self.assertEqual(native_aot.PORT_IDS[name], 82)
        bytecode = (ROOT / 'src/vm/bytecode.h').read_text(encoding='utf-8')
        self.assertIn('#define PCODE_PORT_DRAGON   81', bytecode)
        self.assertIn('#define PCODE_PORT_THOMSON  82', bytecode)
        self.assertEqual(level2.LEVEL2_BUILDERS['dragon'], level2.build_dragon)
        self.assertEqual(level2.LEVEL2_BUILDERS['thomson'], level2.build_thomson)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_wrong_extension_is_rejected(self):
        for port, bad, good in (('dragon64', 'x.bin', '.cas'), ('mo5', 'x.cas', '.k7')):
            result = subprocess.run([str(COMPILER), '--port', port, str(EXAMPLES['test_battery']), bad],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(good, result.stderr)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_platform_macros(self):
        from native_aot import parse_pcode
        names = ['MACONDO_DRAGON', 'MACONDO_THOMSON', 'MACONDO_COCO', 'MACONDO_PLATFORM', 'MACONDO_8BIT',
                 'MACONDO_LOW_RESOURCE', 'MACONDO_SOUND_M8T', 'MACONDO_SOUND_WAV', 'MACONDO_PCM_AUDIO',
                 'MACONDO_HAS_STRINGS', 'MACONDO_SCREEN_W', 'MACONDO_SCREEN_H', 'MACONDO_HAS_SCRIPT_MAPS',
                 'MACONDO_HAS_MAP_OVERLAY', 'MACONDO_HAS_SAVE', 'MACONDO_HAS_BACKGROUND', 'MACONDO_HAS_SCROLL']
        expected = {'dragon': [1, 0, 0, 81, 1, 1, 1, 0, 0, 0, 256, 192, 0, 0, 0, 0, 0],
                    'thomson': [0, 1, 0, 82, 1, 1, 1, 0, 0, 0, 320, 200, 0, 0, 0, 0, 0]}
        source = ''.join(f'#if {name}\nint v{i}={name};\n#else\nint v{i}=0;\n#endif\n'
                         for i, name in enumerate(names)) + 'WORLD {}\n'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            src = Path(temporary) / 'main.maco'
            src.write_text(source, encoding='ascii')
            for alias, port in (('dragon', 'dragon'), ('dragon32', 'dragon'), ('dragon64', 'dragon'),
                                ('d32', 'dragon'), ('thomson', 'thomson'), ('mo5', 'thomson'),
                                ('to7', 'thomson')):
                out = Path(temporary) / f'{alias}.pcode'
                result = subprocess.run([str(COMPILER), '--port', alias, str(src), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = [v[-1] for v in parse_pcode(out.read_bytes()).variables]
                self.assertEqual(dict(zip(names, values)), dict(zip(names, expected[port])), alias)


def _cmoc_ready():
    try:
        from build_phase3_ports import _coco_toolchain_paths
        tools = _coco_toolchain_paths()
    except Exception:  # noqa: BLE001 - optional toolchain
        return False
    return bool(COMPILER.is_file() and tools and (tools['lib'] / 'libcmoc-crt-dgn.a').is_file()
                and (tools['lib'] / 'libcmoc-crt-thm.a').is_file())


@unittest.skipUnless(_cmoc_ready(), 'macoc or CMOC/LWTOOLS (dgn/thm libraries) missing')
class DragonThomsonBuild(unittest.TestCase):
    """Both examples build for both ports and pass the tape validators; the MO5
    tapes boot in Theodore (XRoar runs: build/dragon_run.py)."""

    def test_examples_build_and_mo5_boots(self):
        core = emulator_paths.cores_dir() / 'theodore_libretro.dll'
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for port, suffix, marker, validate in (
                    ('dragon', '.cas', 'Created native Dragon cassette', level2.validate_dragon_cas),
                    ('thomson', '.k7', 'Created native Thomson MO5 tape', level2.validate_thomson_k7)):
                for name in EXAMPLES:
                    image = temp / f'{name}_mo5{suffix}'
                    result = subprocess.run([str(COMPILER), '--port', port, str(EXAMPLES[name]), str(image)],
                                            cwd=ROOT, capture_output=True, text=True, errors='replace')
                    self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    self.assertIn(marker, result.stdout + result.stderr)
                    validate(image.read_bytes(), Failure)
                    if port != 'thomson' or not core.is_file():
                        continue
                    result = subprocess.run(
                        [sys.executable, str(runner), str(core), str(image), str(temp / 'f.ppm'),
                         '--frames', '800', '--audio-wav', str(temp / 'a.wav'), '--press', 'START:100-110'],
                        cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=900)
                    text = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 0, text)
                    self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)
                    self.assertGreater(int(re.search(r'audio peak (\d+)', text).group(1)), 0, text)


class UzeImage(unittest.TestCase):
    def test_header_round_trip(self):
        image = level2.make_uze(bytes(range(256)) * 4, name='GAME')
        self.assertEqual(image[:6], b'UZEBOX')
        self.assertEqual(len(image), level2.UZE_HEADER_SIZE + 1024)
        info = level2.validate_uze(image, Failure)
        self.assertEqual((info['program'], info['name'], info['year']), (1024, 'GAME', 2026))

    def test_odd_program_is_padded_to_words(self):
        image = level2.make_uze(b'\x0c\x94\x00', name='X')
        self.assertEqual(level2.validate_uze(image, Failure)['program'], 4)

    def test_bad_images_are_rejected(self):
        image = bytearray(level2.make_uze(bytes(64)))
        for corrupt in (lambda d: d.__setitem__(0, ord('X')),          # magic
                        lambda d: d.__setitem__(7, 1),                 # target ATmega1284
                        lambda d: d.__setitem__(level2.UZE_HEADER_SIZE + 3, 1)):  # CRC
            data = bytearray(image)
            corrupt(data)
            with self.assertRaises(Failure):
                level2.validate_uze(bytes(data), Failure)
        with self.assertRaises(Failure):
            level2.validate_uze(bytes(image[:-2]), Failure)            # size field mismatch

    def test_flash_budget(self):
        with self.assertRaisesRegex(Failure, 'flash budget is 61,440'):
            level2.validate_uze(level2.make_uze(bytes(level2.UZE_MAX_PROGRAM + 2)), Failure)


class UzeboxKernel(unittest.TestCase):
    def test_generated_kernel_is_current_and_cycle_exact(self):
        import make_uzebox_kernel as k
        text, stats = k.generate()           # runs the cycle simulator on 404 tile-type rows
        committed = k.OUTPUT.read_text(encoding='ascii').replace('\r\n', '\n')
        self.assertEqual(committed, text, 'run tools/make_uzebox_kernel.py')
        self.assertLess(stats['last_pixel'] + 40, k.CYCLES_PER_LINE)

    def test_simulator_catches_a_wrong_load(self):
        import make_uzebox_kernel as k
        code = k.Gen().kernel()
        broken = [dict(i, text='ld r2, Z+', typ='R', cyc=2) if i['kind'] == 'load' and i['typ'] == 'F' else i
                  for i in code]
        with self.assertRaises(AssertionError):
            k.simulate(broken, ['F'] * k.COLS)

    def test_line_table_is_ntsc(self):
        import make_uzebox_kernel as k
        table = k.line_table()
        self.assertEqual(len(table), 262)
        self.assertEqual(sum(1 for v in table if v & 1), 6)     # equalising lines
        self.assertEqual(sum(1 for v in table if v & 2), 3)     # broad-pulse lines
        self.assertEqual(table.index(0x20) + 1, k.FIRST_ACTIVE)
        self.assertEqual(table.index(0x10), k.FIRST_ACTIVE + k.ACTIVE_LINES)
        self.assertEqual(k.T_EQB - k.T_EQA, 910)
        self.assertEqual(k.T_BRB - k.T_BRA, 910)


class UzeboxAssets(unittest.TestCase):
    def test_colour_format(self):
        import make_uzebox_assets as m
        self.assertEqual(m.rgb332((255, 0, 0)), 0x07)
        self.assertEqual(m.rgb332((0, 255, 0)), 0x38)
        self.assertEqual(m.rgb332((0, 0, 255)), 0xC0)
        self.assertEqual(m.rgb332((255, 255, 255)), 0xFF)
        self.assertEqual(m.dac_rgb(0xFF), (255, 255, 255))

    def test_sprite_transparency_key(self):
        import make_uzebox_assets as m
        image = [[None] * 16 for _ in range(16)]
        image[0][0] = (255, 0, 255)          # quantises to the key colour
        image[0][1] = (0, 0, 0)
        data = m.encode_sprite(image)
        self.assertEqual(len(data), 256)
        self.assertNotEqual(data[0], m.KEY)
        self.assertEqual((data[1], data[2]), (0, m.KEY))

    def test_font_and_tone(self):
        import make_uzebox_assets as m
        tile = m.font_tile(ord('A'), (88, 176, 248))
        self.assertEqual(len(tile), 64)
        self.assertIn(m.WHITE, tile)
        step = m.tone_step(440)
        self.assertAlmostEqual(step * m.LINE_RATE / 65536, 440, delta=0.5)


class UzeboxIntegration(unittest.TestCase):
    def test_port_ids_and_aliases(self):
        import native_aot
        self.assertEqual(native_aot.PORT_IDS['uzebox'], 83)
        self.assertEqual(native_aot.PORT_IDS['uze'], 83)
        bytecode = (ROOT / 'src/vm/bytecode.h').read_text(encoding='utf-8')
        self.assertIn('#define PCODE_PORT_UZEBOX   83', bytecode)
        self.assertEqual(level2.LEVEL2_BUILDERS['uzebox'], level2.build_uzebox)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'uze', str(EXAMPLES['test_battery']), 'x.bin'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.uze', result.stderr)

    @unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
    def test_platform_macros(self):
        from native_aot import parse_pcode
        names = ['MACONDO_UZEBOX', 'MACONDO_ARDUBOY', 'MACONDO_PLATFORM', 'MACONDO_8BIT',
                 'MACONDO_LOW_RESOURCE', 'MACONDO_SOUND_M8T', 'MACONDO_SOUND_WAV', 'MACONDO_PCM_AUDIO',
                 'MACONDO_HAS_STRINGS', 'MACONDO_SCREEN_W', 'MACONDO_SCREEN_H', 'MACONDO_HAS_SCRIPT_MAPS',
                 'MACONDO_HAS_MAP_OVERLAY', 'MACONDO_HAS_SAVE', 'MACONDO_HAS_BACKGROUND', 'MACONDO_HAS_SCROLL']
        expected = [1, 0, 83, 1, 1, 1, 0, 0, 0, 224, 208, 0, 0, 0, 0, 0]
        source = ''.join(f'#if {name}\nint v{i}={name};\n#else\nint v{i}=0;\n#endif\n'
                         for i, name in enumerate(names)) + 'WORLD {}\n'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            src = Path(temporary) / 'main.maco'
            src.write_text(source, encoding='ascii')
            for alias in ('uzebox', 'uze'):
                out = Path(temporary) / f'{alias}.pcode'
                result = subprocess.run([str(COMPILER), '--port', alias, str(src), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                values = [v[-1] for v in parse_pcode(out.read_bytes()).variables]
                self.assertEqual(dict(zip(names, values)), dict(zip(names, expected)), alias)


AVR_GCC = emulator_paths.config_path('avr_gcc', default='.toolchain/avr-gcc/avr') / 'bin' / ('avr-gcc.exe' if os.name == 'nt' else 'avr-gcc')


@unittest.skipUnless(COMPILER.is_file() and AVR_GCC.is_file(), 'macoc or avr-gcc missing')
class UzeboxBuild(unittest.TestCase):
    """Both examples build into valid .uze images; in uzem they show a picture
    and play audio (platform8bitcolor reaches gameplay with START)."""

    def test_examples_build_and_boot(self):
        core = emulator_paths.cores_dir() / 'uzem_libretro.dll'
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name in EXAMPLES:
                image = temp / f'{name}.uze'
                result = subprocess.run([str(COMPILER), '--port', 'uzebox', str(EXAMPLES[name]), str(image)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertIn('Created native Uzebox image', text)
                ram = int(re.search(r'([\d,]+) of [\d,]+ bytes RAM', text).group(1).replace(',', ''))
                self.assertLessEqual(ram, level2.UZE_RAM_LIMIT)
                level2.validate_uze(image.read_bytes(), Failure)
                if not core.is_file():
                    continue
                result = subprocess.run(
                    [sys.executable, str(runner), str(core), str(image), str(temp / 'f.ppm'),
                     '--frames', '300', '--audio-wav', str(temp / 'a.wav'), '--press', 'START:100-110'],
                    cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=600)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text[-2000:])
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50000, text[-2000:])
                self.assertGreater(int(re.search(r'audio peak (\d+)', text).group(1)), 0, text[-2000:])


if __name__ == '__main__':
    unittest.main()
