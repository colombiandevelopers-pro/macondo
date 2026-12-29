#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Tests for the Level 1 ports (documentation/ports que faltan - arquitectura final.txt).

Covers the Watara Supervision asset encoders and, when the cc65 snapshot and the
Potator libretro core are installed, an end-to-end build of the two reference
examples (platform8bitcolor and test_battery) plus a headless boot that must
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

ROOT = Path(__file__).resolve().parent.parent
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
EXAMPLES = {
    'platform8bitcolor': ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    'test_battery': ROOT / 'examples/test/test_battery/main.maco',
}
CC65 = emulator_paths.config_path('cc65', default='.toolchain/cc65')


class SupervisionAssets(unittest.TestCase):
    def test_quantize_uses_four_hardware_shades(self):
        shades = {assets.quantize(c, 'svision')[0] for c in
                  [(255, 255, 255), (170, 170, 170), (85, 85, 85), (0, 0, 0)]}
        self.assertEqual(shades, {0, 1, 2, 3})
        self.assertEqual(assets.quantize((255, 255, 255), 'svision')[0], 0)   # lightest
        self.assertEqual(assets.quantize((0, 0, 0), 'svision')[0], 3)         # darkest

    def test_background_tile_is_left_pixel_in_low_bits(self):
        row = [3, 0, 0, 0, 0, 0, 0, 1]
        tile = assets.encode_tile('svision', [row] + [[0] * 8] * 7)
        self.assertEqual(len(tile), 16)
        self.assertEqual(tile[0], 0x03)      # pixel 0 = shade 3 in bits 0-1
        self.assertEqual(tile[1], 0x40)      # pixel 7 = shade 1 in bits 6-7

    def test_sprite_tile_rows_interleave_shade_and_keep(self):
        row = [2, None, 3, None, None, None, None, 1]
        tile = assets.encode_tile('svision', [row] + [[None] * 8] * 7, sprite=True)
        self.assertEqual(len(tile), 32)
        # Row 0 = shade0, shade1, keep0, keep1; keep bits are set where transparent.
        self.assertEqual(tile[0], 2 | (3 << 4))          # pixels 0 and 2
        self.assertEqual(tile[1], 1 << 6)                # pixel 7
        self.assertEqual(tile[2], 0x0C | 0xC0)           # pixels 1 and 3 transparent
        self.assertEqual(tile[3], 0x3F)                  # pixels 4-6 transparent, 7 opaque
        self.assertEqual(tile[4:8], bytes((0, 0, 0xFF, 0xFF)))   # fully transparent row
    def test_tone_period_matches_register_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n0 5\n', encoding='ascii')
            notes = assets.parse_tones(path, 'svision')
        self.assertEqual(notes[0], (round(125000 / 440), 10))
        self.assertEqual(notes[1], (0, 5))

    def test_fade_darkens_towards_black(self):
        self.assertEqual(assets._fade_color('svision', 0, 8), 0)
        self.assertEqual(assets._fade_color('svision', 0, 0), 3)
        self.assertEqual(assets._fade_color('svision', 3, 0), 3)


class ArduboyAssets(unittest.TestCase):
    def test_tile_is_eight_page_columns_with_top_pixel_in_bit_zero(self):
        # Shade 0 (lightest) is fully lit; background (4) stays dark.
        grid = [[0] * 8 for _ in range(8)]
        grid[3] = [4] * 8
        tile = assets.encode_tile('arduboy', grid)
        self.assertEqual(len(tile), 8)
        self.assertTrue(all(byte == 0xFF & ~(1 << 3) for byte in tile))

    def test_dither_densities_are_25_50_and_full(self):
        def lit(shade):
            tile = assets.encode_tile('arduboy', [[shade] * 8 for _ in range(8)])
            return sum(bin(b).count('1') for b in tile)
        self.assertEqual(lit(0), 64)          # white -> every pixel
        self.assertEqual(lit(1), 32)          # light grey -> 50 %
        self.assertEqual(lit(2), 16)          # dark grey -> 25 %
        self.assertEqual(lit(3), 0)           # black -> off

    def test_sprite_columns_interleave_pixels_and_opaque_mask(self):
        grid = [[None] * 8 for _ in range(8)]
        grid[0][0] = 0
        grid[7][0] = 3                         # opaque but dark: mask set, pixel off
        tile = assets.encode_tile('arduboy', grid, sprite=True)
        self.assertEqual(len(tile), 16)
        self.assertEqual(tile[0], 0x01)        # pixel bits of column 0
        self.assertEqual(tile[1], 0x81)        # mask bits of column 0
        self.assertEqual(tile[2:4], bytes((0, 0)))

    def test_tone_period_uses_timer3_formula(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n', encoding='ascii')
            notes = assets.parse_tones(path, 'arduboy')
        self.assertEqual(notes[0], (round(1000000 / 440), 10))


class PocketStationAssets(unittest.TestCase):
    def test_tile_is_eight_scanline_bytes_with_left_pixel_in_bit_zero(self):
        # Shade 3 (darkest) is solid black (bit set); background (4) stays paper white.
        grid = [[3] * 8 for _ in range(8)]
        grid[2] = [4] * 8
        grid[5][7] = 4
        tile = assets.encode_tile('pockstat', grid)
        self.assertEqual(len(tile), 8)
        self.assertEqual(tile[0], 0xFF)
        self.assertEqual(tile[2], 0x00)
        self.assertEqual(tile[5], 0x7F)                # pixel 7 (rightmost) clear -> bit 7

    def test_dither_densities_are_0_50_75_and_full_black(self):
        def black(shade):
            tile = assets.encode_tile('pockstat', [[shade] * 8 for _ in range(8)])
            return sum(bin(b).count('1') for b in tile)
        self.assertEqual(black(0), 0)          # white -> paper
        self.assertEqual(black(1), 32)         # light grey -> 50 %
        self.assertEqual(black(2), 48)         # dark grey -> 75 %
        self.assertEqual(black(3), 64)         # black -> every pixel

    def test_sprite_rows_interleave_pixels_and_opaque_mask(self):
        grid = [[None] * 8 for _ in range(8)]
        grid[0][0] = 3
        grid[0][7] = 0                         # opaque but white: mask set, pixel clear
        tile = assets.encode_tile('pockstat', grid, sprite=True)
        self.assertEqual(len(tile), 16)
        self.assertEqual(tile[0], 0x01)        # row 0 pixels
        self.assertEqual(tile[1], 0x81)        # row 0 opaque mask
        self.assertEqual(tile[2:4], bytes((0, 0)))

    def test_tone_period_is_half_period_of_the_timer_clock(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('440 10\n0 3\n', encoding='ascii')
            notes = assets.parse_tones(path, 'pockstat')
        self.assertEqual(notes[0], (round(999424 / 440), 10))
        self.assertEqual(notes[1], (0, 3))

    def test_card_image_has_valid_headers_and_checksums(self):
        import build_level1_ports as level1

        class Failure(Exception):
            pass
        code = bytes(range(256)) * 20
        image = level1.build_pockstat_gme(level1.build_pockstat_card(level1.build_pockstat_file(code)))
        self.assertEqual(len(image), 0x20F40)
        self.assertEqual(level1.validate_pockstat_image(image, Failure), 0x2000)
        card = image[0xF40:]
        self.assertEqual(card[0x2000:0x2002], b'SC')
        self.assertEqual(card[0x2052:0x2056], b'MCX0')
        self.assertEqual(int.from_bytes(card[0x205C:0x2060], 'little'), 0x02000280)
        self.assertEqual(card[0x2280:0x2280 + len(code)], code)
        broken = bytearray(image)
        broken[0xF40 + 128 + 20] ^= 1                  # directory entry no longer matches its XOR
        with self.assertRaises(Failure):
            level1.validate_pockstat_image(bytes(broken), Failure)
        with self.assertRaises(Failure):
            level1.validate_pockstat_image(image[:-1], Failure)

    def test_last_sector_is_reserved_for_save_variables(self):
        import build_level1_ports as level1
        # Code that ends inside the last 128 bytes of a block needs one more block.
        code = bytes([0x5A]) * (level1.POCKSTAT_BLOCK - level1.POCKSTAT_HEADER_SIZE - 0x40)
        data = level1.build_pockstat_file(code)
        self.assertEqual(data[3], 2)
        self.assertEqual(len(data), 2 * level1.POCKSTAT_BLOCK)
        self.assertEqual(data[-level1.POCKSTAT_SAVE_SECTOR:], bytes(level1.POCKSTAT_SAVE_SECTOR))


def _arm_ready():
    return COMPILER.is_file() and (emulator_paths.config_path('devkitarm', default='.toolchain/devkitPro/devkitARM') / 'bin/arm-none-eabi-gcc.exe').is_file()


# BIOS shell: Right twice opens the executable menu, fire launches, fire = START.
POKKET_NAV = ['RIGHT:60-66', 'RIGHT:90-96', 'A:150-156', 'A:200-206']


@unittest.skipUnless(_arm_ready(), 'macoc or devkitARM missing')
class PocketStationBuild(unittest.TestCase):
    def build(self, name, out):
        result = subprocess.run([str(COMPILER), '--port', 'pockstat', str(EXAMPLES[name]), str(out)],
                                cwd=ROOT, capture_output=True, text=True, errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout, out.read_bytes()

    def test_examples_build_valid_card_within_budget(self):
        import build_level1_ports as level1

        class Failure(Exception):
            pass
        with tempfile.TemporaryDirectory() as temporary:
            for name in EXAMPLES:
                text, data = self.build(name, Path(temporary) / (name + '.gme'))
                size = level1.validate_pockstat_image(data, Failure)
                self.assertLessEqual(size, level1.POCKSTAT_FILE_LIMIT)
                ram = int(re.search(r'([\d,]+) of [\d,]+ bytes RAM', text).group(1).replace(',', ''))
                self.assertLessEqual(ram, level1.POCKSTAT_RAM_LIMIT)

    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'pockstat', str(EXAMPLES['test_battery']),
                                 'x.bin'], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.gme', result.stderr)

    def test_headless_boot_renders_and_plays_audio(self):
        core = emulator_paths.cores_dir() / 'pokket_libretro.dll'
        if not core.is_file():
            self.skipTest('pokket libretro core missing')
        if not (emulator_paths.system_dir() / 'pocketstation.bin').is_file():
            self.skipTest('pocketstation.bin BIOS missing')
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name in EXAMPLES:
                rom = temp / (name + '.gme')
                self.build(name, rom)
                args = [sys.executable, str(runner), str(core), str(rom), str(temp / 'f.ppm'),
                        '--frames', '420', '--audio-wav', str(temp / 'a.wav'),
                        '--system-dir', str(emulator_paths.system_dir())]
                for press in POKKET_NAV:
                    args += ['--press', press]
                result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                                        errors='replace', timeout=600)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)
                # The game's square wave must sound after the BIOS menu (last two seconds).
                import wave
                import struct
                with wave.open(str(temp / 'a.wav')) as stream:
                    rate, channels = stream.getframerate(), stream.getnchannels()
                    count = stream.getnframes()
                    samples = struct.unpack(f'<{count * channels}h', stream.readframes(count))
                tail = samples[-2 * rate * channels:]
                edges = sum(1 for i in range(channels, len(tail), channels)
                            if (tail[i] > 0) != (tail[i - channels] > 0))
                self.assertGreater(max(abs(v) for v in tail), 0, name)
                self.assertGreater(edges, 100, f'{name}: no square wave in the game audio')

    def test_save_var_persists_in_flash_across_boots(self):
        """console_save_smoke increments a saved counter; the card is fed back."""
        import struct
        core = emulator_paths.cores_dir() / 'pokket_libretro.dll'
        if not core.is_file():
            self.skipTest('pokket libretro core missing')
        if not (emulator_paths.system_dir() / 'pocketstation.bin').is_file():
            self.skipTest('pocketstation.bin BIOS missing')
        import build_level1_ports as level1
        runner = ROOT / 'tools/run_libretro_frame.py'
        source = ROOT / 'examples/test/console_save_smoke/main.maco'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            rom = temp / 'save.gme'
            result = subprocess.run([str(COMPILER), '--port', 'pockstat', str(source), str(rom)],
                                    cwd=ROOT, capture_output=True, text=True, errors='replace')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            header = rom.read_bytes()[:level1.POCKSTAT_GME_HEADER]
            blocks = rom.read_bytes()[level1.POCKSTAT_GME_HEADER + level1.POCKSTAT_BLOCK + 3]
            sector = level1.POCKSTAT_BLOCK * (1 + blocks) - level1.POCKSTAT_SAVE_SECTOR
            for expected in (1, 2):
                card = temp / 'card.srm'
                args = [sys.executable, str(runner), str(core), str(rom), str(temp / 'f.ppm'),
                        '--frames', '420', '--save-ram-dump', str(card),
                        '--system-dir', str(emulator_paths.system_dir())]
                for press in POKKET_NAV:
                    args += ['--press', press]
                run = subprocess.run(args, cwd=ROOT, capture_output=True, text=True,
                                     errors='replace', timeout=600)
                self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
                data = card.read_bytes()
                self.assertEqual(len(data), level1.POCKSTAT_CARD_SIZE)
                magic, entry = struct.unpack_from('<2I', data, sector)
                self.assertEqual(magic, 0x4D41434F)
                self.assertEqual(entry, 0x80000000 | expected)
                rom.write_bytes(header + data)    # next boot reads the written flash


def _avr_ready():
    return COMPILER.is_file() and (emulator_paths.config_path('avr_gcc', default='.toolchain/avr-gcc/avr') / 'bin/avr-gcc.exe').is_file()


@unittest.skipUnless(_avr_ready(), 'macoc or avr-gcc missing')
class ArduboyBuild(unittest.TestCase):
    def test_examples_build_valid_intel_hex_within_budget(self):
        import build_level1_ports as level1

        class Failure(Exception):
            pass
        with tempfile.TemporaryDirectory() as temporary:
            for name, source in EXAMPLES.items():
                out = Path(temporary) / (name + '.hex')
                result = subprocess.run([str(COMPILER), '--port', 'arduboy', str(source), str(out)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                top, count = level1.parse_intel_hex(out.read_text(), Failure)
                self.assertGreater(count, 1000)
                self.assertLessEqual(top, level1.ARDUBOY_FLASH_LIMIT)

    def test_corrupt_hex_is_rejected(self):
        import build_level1_ports as level1

        class Failure(Exception):
            pass
        with self.assertRaises(Failure):
            level1.parse_intel_hex(':020000040000FB\n:00000001FE\n', Failure)   # wrong checksum
        with self.assertRaises(Failure):
            level1.parse_intel_hex(':00000001FF\nnot hex\n', Failure)

    def test_headless_boot_renders_and_plays_audio(self):
        core = emulator_paths.cores_dir() / 'ardens_libretro.dll'
        if not core.is_file():
            self.skipTest('ardens libretro core missing')
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name, source in EXAMPLES.items():
                rom = temp / (name + '.hex')
                result = subprocess.run([str(COMPILER), '--port', 'arduboy', str(source), str(rom)],
                                        cwd=ROOT, capture_output=True, text=True, errors='replace')
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                result = subprocess.run(
                    [sys.executable, str(runner), str(core), str(rom), str(temp / 'f.ppm'),
                     '--frames', '240', '--audio-wav', str(temp / 'a.wav'),
                     '--system-dir', str(emulator_paths.system_dir())],
                    cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=600)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)


def _cc65_ready():
    return COMPILER.is_file() and (CC65 / 'lib/supervision.lib').is_file()


@unittest.skipUnless(_cc65_ready(), 'macoc or cc65 supervision library missing')
class SupervisionBuild(unittest.TestCase):
    def build(self, name, out):
        result = subprocess.run([str(COMPILER), '--port', 'svision', str(EXAMPLES[name]), str(out)],
                                cwd=ROOT, capture_output=True, text=True, errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return out.read_bytes()

    def test_examples_build_to_32k_with_valid_vectors(self):
        with tempfile.TemporaryDirectory() as temporary:
            for name in EXAMPLES:
                data = self.build(name, Path(temporary) / (name + '.sv'))
                self.assertEqual(len(data), 32768)
                for offset in (0x7FFA, 0x7FFC, 0x7FFE):
                    self.assertGreaterEqual(data[offset] | (data[offset + 1] << 8), 0x8000)

    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'svision', str(EXAMPLES['test_battery']),
                                 'x.bin'], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.sv', result.stderr)

    def test_headless_boot_renders_and_plays_audio(self):
        core = emulator_paths.cores_dir() / 'potator_libretro.dll'
        if not core.is_file():
            self.skipTest('potator libretro core missing')
        runner = ROOT / 'tools/run_libretro_frame.py'
        with tempfile.TemporaryDirectory() as temporary:
            temp = Path(temporary)
            for name in EXAMPLES:
                rom = temp / (name + '.sv')
                self.build(name, rom)
                result = subprocess.run(
                    [sys.executable, str(runner), str(core), str(rom), str(temp / 'f.ppm'),
                     '--frames', '240', '--audio-wav', str(temp / 'a.wav'),
                     '--system-dir', str(emulator_paths.system_dir())],
                    cwd=ROOT, capture_output=True, text=True, errors='replace', timeout=600)
                text = result.stdout + result.stderr
                self.assertEqual(result.returncode, 0, text)
                self.assertGreater(int(re.search(r'non-black pixels (\d+)', text).group(1)), 50, text)
                self.assertGreater(int(re.search(r'audio peak (\d+)', text).group(1)), 0, text)


class VmuAssembler(unittest.TestCase):
    """Encodings checked against the LC86K tables of Marcus Comstedt's VMS documentation."""

    def asm(self, text):
        import lc86k_asm
        return lc86k_asm.assemble(text)[0]

    def test_basic_encodings(self):
        data = self.asm('start: mov #1,acc\n bz start\n ld @r1\n st $180\n set1 psw,1\n'
                        ' bp p3,4,start\n callf start\n jmpf $1234\n ret\n .db 1,"ab"\n')
        self.assertEqual(data.hex(), '23000180fb051380f9017c4cf3200000211234a0016162')

    def test_alu_bit_and_indirect_forms(self):
        data = self.asm(' add #5\n subc $102\n xor @r2\n inc @r0\n dec 3\n push ie\n pop acc\n'
                        ' clr1 ie,7\n not1 ext,0\n mul\n div\n ldc\n xch @r3\n')
        self.assertEqual(data.hex(), '8105b302f664720361087100df08b80d3040c1c7')

    def test_far_branches_are_relaxed(self):
        import lc86k_asm
        data, labels = lc86k_asm.assemble('top: bz far\n .ds 300\nfar: dbnz 5,top\n br top\n')
        self.assertEqual(data[:5], bytes((0x90, 3, 0x21, labels['far'] >> 8, labels['far'] & 0xFF)))
        tail = data[labels['far']:]
        self.assertEqual(tail[:3], bytes((0x52, 5, 2)))              # dbnz 5,+2
        self.assertEqual(tail[3:5], bytes((0x01, 3)))                 # br over the jmpf
        self.assertEqual(tail[5:8], bytes((0x21, 0, 0)))              # jmpf top
        self.assertEqual(tail[8], 0x11)                               # br -> brf

    def test_out_of_range_values_are_errors(self):
        import lc86k_asm
        with self.assertRaises(lc86k_asm.AsmError):
            self.asm(' mov #300,acc\n')
        with self.assertRaises(lc86k_asm.AsmError):
            self.asm(' ld $200\n')
        with self.assertRaises(lc86k_asm.AsmError):
            self.asm(' jmp $1000\n')                                   # other 4K segment
        with self.assertRaises(lc86k_asm.AsmError):
            self.asm(' ld undefined_symbol\n')


class VmuSimulator(unittest.TestCase):
    def run_code(self, text, steps=200):
        import lc86k_asm
        from lc86k_sim import LC86K
        data, labels = lc86k_asm.assemble(text)
        cpu = LC86K(data)
        cpu.run(steps * 7, stop_pc={labels['done']})
        return cpu

    def test_mul_div_and_signed_compare(self):
        cpu = self.run_code(' mov #$12,acc\n mov #$34,c\n mov #$10,b\n mul\n st $10\n ld c\n st $11\n'
                            ' ld b\n st $12\n mov #0,acc\n mov #100,c\n mov #7,b\n div\n ld c\n st $13\n'
                            ' ld b\n st $14\n mov #$fe,acc\n xor #$80\n sub #$83\n'      # -2 < 3 signed
                            ' mov #0,$15\n bn psw,7,done\n mov #1,$15\ndone: br done\n')
        ram = cpu.ram[1]
        self.assertEqual((ram[0x12], ram[0x10], ram[0x11]), (0x01, 0x23, 0x40))       # $1234 * $10
        self.assertEqual((ram[0x13], ram[0x14]), (14, 2))                             # 100 / 7
        self.assertEqual(ram[0x15], 1)

    def test_xram_banks_and_work_ram_autoincrement(self):
        cpu = self.run_code(' mov #1,xbnk\n mov #$aa,$186\n mov #$10,vsel\n mov #5,vrmad1\n'
                            ' mov #7,vtrbf\n mov #9,vtrbf\ndone: br done\n')
        self.assertEqual(cpu.lcd()[17][:8], [1, 0, 1, 0, 1, 0, 1, 0])               # row 17 = bank 1
        self.assertEqual(cpu.work[5:7], bytes((7, 9)))


class VmuEncoders(unittest.TestCase):
    def test_sprite_block_variants_shift_and_flip(self):
        import build_vmu as vmu
        rows = [(0x8001, 0xC003)] + [(0, 0)] * 15
        block = vmu.sprite_block(rows)
        self.assertEqual(len(block), 16 * 16 * 6)
        # shift 0: keep clears the opaque pixels, data sets the lit ones
        self.assertEqual(block[0:6], bytes((0x3F, 0xFC, 0xFF, 0x80, 0x01, 0x00)))
        # shift 3 moves everything three pixels right across three bytes
        s3 = block[3 * 96:3 * 96 + 6]
        self.assertEqual(s3[3:], bytes((0x10, 0x00, 0x20)))
        # flipped variants mirror the row
        f0 = block[8 * 96:8 * 96 + 6]
        self.assertEqual(f0[3:5], bytes((0x80, 0x01)))
        self.assertEqual(f0[0:2], bytes((0x3F, 0xFC)))

    def test_glyph_cells_and_text_stamps(self):
        import build_vmu as vmu
        one = vmu.GLYPH['1']
        block = vmu.glyph_block(one)
        self.assertEqual(len(block), 8 * 6 * 4)
        self.assertEqual(block[0:4], bytes((0x0F, 0xFF, 0x40, 0x00)))   # row 0 of '1' = .#.
        col0, w, rows = vmu.render_cells([one, one], 6)                 # straddles two bytes
        self.assertEqual((col0, w), (0, 2))
        self.assertEqual(rows[0], ([0xFC, 0x03], [0x01, 0x10]))
        self.assertEqual(vmu.text_codes('ABCDEFGHIJKLMNOP', 40), [vmu.GLYPH[c] for c in 'AB'])

    def test_tone_table_uses_timer1_reload(self):
        import build_vmu as vmu
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'a.m8t'
            path.write_text('1000 6\n0 12\n200 60\n', encoding='ascii')
            table = vmu.tone_table(path, tick_hz=10)
        self.assertEqual(table[0:2], bytes((256 - 100, 1)))        # 100 cycles per period, 6 frames = 1 tick
        self.assertEqual(table[2:4], bytes((0, 2)))                 # rest
        self.assertEqual(table[4:6], bytes((256 - 250, 10)))        # 200 Hz raised one octave
        self.assertEqual(table[-2:], b'\x00\x00')

    def test_tables_fade_and_keys(self):
        import build_vmu as vmu
        fade = vmu.fade_table()
        self.assertEqual(fade[:4], bytes(4))                         # level 0: blank
        self.assertEqual(fade[32:36], bytes((0xFF,) * 4))            # level 8: everything
        keys = vmu.key_table()
        self.assertEqual(keys[0b000100], 1)                          # P3 left -> LEFT
        self.assertEqual(keys[0b010000], 16 | 64)                    # A -> FIRE + ENTER

    def test_vms_validation(self):
        import build_vmu as vmu
        good = bytearray(0x800)
        good[0:3] = bytes((0x21, 0x04, 0x80))
        good[0x130:0x134] = bytes((0x61, 0x08, 0xDF, 0x08))
        good[0x200:0x280] = vmu.vms_header()[:0x80]
        self.assertEqual(vmu.validate_vms(bytes(good)), 4)
        for broken in (bytes(good[:-1]), b'\0' + bytes(good[1:]), bytes(good[:0x130]) + bytes(0x6D0)):
            with self.assertRaises(vmu.VmuError):
                vmu.validate_vms(broken)

    def test_unsupported_features_fail_clearly(self):
        source = ('int a = 3;\nENTITY E {\n    ON_UPDATE {\n        x = x / a;\n    }\n}\n'
                  'WORLD {\n    spawn(E, 10, 10);\n}\n')
        if not COMPILER.is_file():
            self.skipTest('macoc missing')
        import build_vmu as vmu
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            temp = Path(temporary)
            (temp / 'main.maco').write_text(source)
            result = subprocess.run([str(COMPILER), '--port', 'vmu', str(temp / 'main.maco'),
                                     str(temp / 'g.pcode')], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            with self.assertRaisesRegex(vmu.VmuError, 'unsupported on vmu: DIV with a variable operand'):
                vmu.build((temp / 'g.pcode').read_bytes(), temp / 'main.maco', temp / 'g.vms')


@unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
class VmuBuild(unittest.TestCase):
    def build(self, name, out):
        result = subprocess.run([str(COMPILER), '--port', 'vmu', str(EXAMPLES[name]), str(out)],
                                cwd=ROOT, capture_output=True, text=True, errors='replace')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout, out.read_bytes()

    def test_examples_build_valid_vms_within_budget(self):
        import build_vmu as vmu
        with tempfile.TemporaryDirectory() as temporary:
            for name in EXAMPLES:
                text, data = self.build(name, Path(temporary) / (name + '.vms'))
                self.assertLessEqual(vmu.validate_vms(data), 128)
                ram = int(re.search(r'RAM (\d+) of 256', text).group(1))
                self.assertLessEqual(ram, 256)

    def test_wrong_extension_is_rejected(self):
        result = subprocess.run([str(COMPILER), '--port', 'vmu', str(EXAMPLES['test_battery']),
                                 'x.bin'], cwd=ROOT, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('.vms', result.stderr)

    def test_sprite_showcase_builds_with_random_properties(self):
        """The sprite gallery uses x = random(min, max) in a VMU entity."""
        import build_vmu as vmu
        source = ROOT / 'examples/beginner/sprite_showcase/main.maco'
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            out = Path(temporary) / 'showcase.vms'
            result = subprocess.run([str(COMPILER), '--port', 'vmu', str(source), str(out)],
                                    cwd=ROOT, capture_output=True, text=True, errors='replace')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertLessEqual(vmu.validate_vms(out.read_bytes()), 128)
            ram = int(re.search(r'RAM (\d+) of 256', result.stdout).group(1))
            self.assertLessEqual(ram, 256)

    def test_random_properties_match_the_vm_sequence(self):
        """Seed, xorshift state, narrow/wide ranges and reversed bounds agree with the VM."""
        import build_vmu as vmu
        import vmu_sim_run

        def s16(value):
            value &= 0xFFFF
            return value - 0x10000 if value & 0x8000 else value

        def advance(state):
            state = (state ^ (state << 7)) & 0xFFFF
            state = (state ^ (state >> 9)) & 0xFFFF
            return (state ^ (state << 8)) & 0xFFFF

        def random_range(state, low, high):
            low, high = s16(low), s16(high)
            if high <= low:
                return state, low
            state = advance(state)
            span = (high - low + 1) & 0xFFFF
            if span & ((span - 1) & 0xFFFF) == 0:
                offset = state & ((span - 1) & 0xFFFF)
            else:
                offset = state % span
            return state, s16(low + offset)

        state = (0x79F5 ^ ((1234 * 0x9E37) & 0xFFFF)) & 0xFFFF
        self.assertNotEqual(state, 0)
        calls = ((-1000, 1000), (-3, 3), (5, 5), (300, 100), (1, 4), (0, 1))
        for _ in range(3):
            expected = []
            for low, high in calls:
                state, value = random_range(state, low, high)
                expected.append(value)
        source = '''ENTITY E {
    ON_UPDATE {
        x = random(-1000, 1000);
        y = random(-3, 3);
        v0 = random(5, 5);
        v1 = random(300, 100);
        graph = random(1, 4);
        flip = random(0, 1);
    }
}
WORLD {
    seed_random(1234);
    spawn(E, 0, 0);
}
'''
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            temp = Path(temporary)
            (temp / 'main.maco').write_text(source, encoding='ascii')
            pcode = temp / 'g.pcode'
            result = subprocess.run([str(COMPILER), '--port', 'vmu', str(temp / 'main.maco'), str(pcode)],
                                    cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data, info = vmu.build(pcode.read_bytes(), temp / 'main.maco', temp / 'g.vms')
            labels = info['labels']
            cpu, _, _ = vmu_sim_run.run(data, labels, 3)
            ram = cpu.ram[(cpu.sfr[1] >> 1) & 1]
            random_state = ram[labels['rnd_lo']] | (ram[labels['rnd_hi']] << 8)
            self.assertEqual(random_state, state)
            base = labels['ent_base']
            got = [s16(ram[base] | (ram[base + 1] << 8)),
                   s16(ram[base + 2] | (ram[base + 3] << 8)),
                   s16(ram[base + 4] | (ram[base + 5] << 8)),
                   s16(ram[base + 6] | (ram[base + 7] << 8)),
                   ram[base + 8] & 0x7F, ram[base + 8] >> 7]
            self.assertEqual(got, expected)

    def test_simulated_frames_render_and_fit_the_tick(self):
        """Run the games on the host LC86K simulator: pixels on the LCD and work under 10 ms."""
        import build_vmu as vmu
        import vmu_sim_run
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            temp = Path(temporary)
            for name, frames, presses in (('test_battery', 20, ()),
                                          ('platform8bitcolor', 45, (('A', 36, 38),))):
                pcode = temp / (name + '.pcode')
                result = subprocess.run([str(COMPILER), '--port', 'vmu', str(EXAMPLES[name]), str(pcode)],
                                        cwd=ROOT, capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                data, info = vmu.build(pcode.read_bytes(), EXAMPLES[name], temp / (name + '.vms'))
                cpu, work, shots = vmu_sim_run.run(data, info['labels'], frames, presses)
                lit = sum(map(sum, shots[frames]))
                self.assertGreater(lit, 40, name)
                budget = vmu.CYCLES_PER_SECOND // vmu.TICK_HZ
                self.assertLess(sum(work[5:]) / len(work[5:]), budget, (name, work))
                self.assertTrue(any(state for _, state in cpu.tones), f'{name}: no tone started')


@unittest.skipUnless(COMPILER.is_file(), 'macoc missing')
class VmuMame(unittest.TestCase):
    def test_headless_boot_runs_at_tick_rate_and_plays_audio(self):
        import json
        import run_mame_vmu
        import build_vmu as vmu
        if not run_mame_vmu.available():
            self.skipTest('MAME or svmu.zip missing')
        with tempfile.TemporaryDirectory(dir=ROOT / 'build') as temporary:
            temp = Path(temporary)
            pcode = temp / 'tb.pcode'
            subprocess.run([str(COMPILER), '--port', 'vmu', str(EXAMPLES['test_battery']), str(pcode)],
                           cwd=ROOT, check=True, capture_output=True)
            data, info = vmu.build(pcode.read_bytes(), EXAMPLES['test_battery'], temp / 'tb.vms')
            labels = info['labels']
            peek = ','.join(f'{labels[n]:x}' for n in ('frames_lo', 'late_lo'))
            result, shots, peeks = run_mame_vmu.run(temp / 'tb.vms', temp / 'out', 420, '', '420',
                                                    peek, '120', temp / 'a.wav')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(420, shots)
            frames = peeks[(420, labels['frames_lo'])] - peeks[(120, labels['frames_lo'])]
            self.assertTrue(vmu.TICK_HZ * 5 - 2 <= frames <= vmu.TICK_HZ * 5 + 1, frames)   # 300 frames = 5 s
            self.assertEqual(peeks[(420, labels['late_lo'])], 0)
            import wav_tones
            _, _, rows = wav_tones.analyse(temp / 'a.wav')
            self.assertTrue(any(rms > 100 and 300 < freq < 1000 for _, rms, freq in rows))


if __name__ == '__main__':
    unittest.main()
