#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 4 ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase4_ports import (  # noqa: E402
    _cdi_master_path, _cdi_sdk_path, build_phase4_port,
)

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _compile_pcode(port: str, out_dir: Path, source: Path = SOURCE) -> bytes:
    pcode = out_dir / f'{port}-{source.parent.name}.pcode'
    subprocess.run([str(COMPILER), '--port', port, str(source), str(pcode)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return pcode.read_bytes()


def _run_libretro_probe(core_name: str, rom_path: Path, frames: int = 30,
                        presses=(), audio_wav: Path | None = None,
                        ppm_path: Path | None = None) -> Path:
    if ppm_path is None:
        ppm_path = rom_path.with_suffix('.ppm')
    core_dll = emulator_paths.core_path(core_name)
    command = [
        sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
        '--frames', str(frames),
        '--system-dir', str(emulator_paths.system_dir()),
    ]
    for press in presses:
        command += ['--press', press]
    if audio_wav is not None:
        command += ['--audio-wav', str(audio_wav)]
    command += [str(core_dll), str(rom_path), str(ppm_path)]
    subprocess.run(command, cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return ppm_path


def _pixel_stats(ppm_path: Path) -> tuple[int, int]:
    pixels = ppm_path.read_bytes().split(b'\n', 3)[3]
    nonblack = 0
    colors = set()
    for i in range(0, len(pixels), 3):
        color = pixels[i:i + 3]
        if color != b'\0\0\0':
            nonblack += 1
        colors.add(color)
    return nonblack, len(colors)


def _cdi_pixel_stats(ppm_path: Path) -> tuple[int, int]:
    # CD-i's MCD212 video path maps the CLUT black index to the broadcast
    # black floor (16,16,16) in same_cdi; treat values <= 24 as black.
    pixels = ppm_path.read_bytes().split(b'\n', 3)[3]
    nonblack = 0
    colors = set()
    for i in range(0, len(pixels), 3):
        r, g, b = pixels[i], pixels[i + 1], pixels[i + 2]
        if r > 24 or g > 24 or b > 24:
            nonblack += 1
        colors.add((r, g, b))
    return nonblack, len(colors)


def _pixel_diff(ppm_a: Path, ppm_b: Path) -> int:
    a = ppm_a.read_bytes().split(b'\n', 3)[3]
    b = ppm_b.read_bytes().split(b'\n', 3)[3]
    if len(a) != len(b):
        return max(len(a), len(b))
    return sum(1 for i in range(0, len(a), 3) if a[i:i + 3] != b[i:i + 3])


def _wav_peak(wav_path: Path) -> int:
    import struct
    import wave
    with wave.open(str(wav_path), 'rb') as wave_file:
        width = wave_file.getsampwidth()
        data = wave_file.readframes(wave_file.getnframes())
    if not data:
        return 0
    if width == 2:
        samples = struct.unpack('<%dh' % (len(data) // 2), data)
        return max(abs(sample) for sample in samples)
    return max(abs(byte - 0x80) for byte in data)


class Phase4EmulatorTests(unittest.TestCase):
    def test_pc88_boots_when_bios_present(self):
        if not emulator_paths.available('quasi88'):
            self.skipTest('quasi88 libretro core not installed')
        if not (emulator_paths.system_dir() / 'quasi88' / 'n88.rom').is_file():
            self.skipTest('User-supplied PC-88 BIOS (quasi88/n88.rom) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pc88-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                pcode = _compile_pcode('pc88', tmp_dir, source)
                d88 = build_phase4_port('pc88', tmp_dir / f'{tag}.d88',
                                        source_path=source, pcode_bytes=pcode)
                self.assertEqual(d88.stat().st_size, 348848)
                built[tag] = d88

            # platform8bitcolor: title, ENTER (RetroPad Y / Space), then RIGHT
            # to move the hero, collect the gem and update SCORE/HI.
            platform = built['platform8bitcolor']
            title = _run_libretro_probe('quasi88', platform, frames=1200,
                                        audio_wav=tmp_dir / 'p8_title.wav',
                                        ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 1000, 'PC-88 title frame is mostly black')
            self.assertGreater(colors, 4, 'PC-88 title frame is a flat color')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_title.wav'), 100,
                               'PC-88 title audio is silent')
            idle = _run_libretro_probe('quasi88', platform, frames=1500,
                                       presses=('Y:850-950',),
                                       ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_libretro_probe('quasi88', platform, frames=1500,
                                       presses=('Y:850-950', 'RIGHT:1050-1700'),
                                       audio_wav=tmp_dir / 'p8_play.wav',
                                       ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 1000, 'PC-88 gameplay frame is mostly black')
            self.assertGreater(colors, 4, 'PC-88 gameplay frame is a flat color')
            self.assertGreater(_pixel_diff(idle, play), 300,
                               'PC-88 Y/RIGHT input did not move the hero/score')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_play.wav'), 100,
                               'PC-88 gameplay audio is silent')

            # sprite_showcase: gallery renders; RIGHT moves the player and
            # FIRE (B) swaps the gem for a star.
            sprites = built['sprite_showcase']
            sp_idle = _run_libretro_probe('quasi88', sprites, frames=1229,
                                          ppm_path=tmp_dir / 'sp_idle.ppm')
            sp_input = _run_libretro_probe('quasi88', sprites, frames=1229,
                                           presses=('RIGHT:600-1300', 'B:1000-1300'),
                                           audio_wav=tmp_dir / 'sprites.wav',
                                           ppm_path=tmp_dir / 'sp_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'PC-88 sprite frame is mostly black')
            self.assertGreater(colors, 3, 'PC-88 sprite frame is a flat color')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 200,
                               'PC-88 RIGHT/B did not change the sprite scene')
            self.assertGreater(_wav_peak(tmp_dir / 'sprites.wav'), 100,
                               'PC-88 sprite audio is silent')

            # test_battery: HUD text/variables, animated player/orb and audio.
            battery = built['test_battery']
            bat_a = _run_libretro_probe('quasi88', battery, frames=1221,
                                        audio_wav=tmp_dir / 'battery.wav',
                                        ppm_path=tmp_dir / 'bat_a.ppm')
            bat_b = _run_libretro_probe('quasi88', battery, frames=1515,
                                        ppm_path=tmp_dir / 'bat_b.ppm')
            nonblack, colors = _pixel_stats(bat_a)
            self.assertGreater(nonblack, 500, 'PC-88 test battery frame is mostly black')
            self.assertGreater(colors, 3, 'PC-88 test battery frame is a flat color')
            self.assertGreater(_pixel_diff(bat_a, bat_b), 100,
                               'PC-88 test battery animation is frozen')
            self.assertGreater(_wav_peak(tmp_dir / 'battery.wav'), 100,
                               'PC-88 test battery audio is silent')

    def test_fmtowns_boots_when_bios_present(self):
        if not emulator_paths.available('geartowns'):
            self.skipTest('geartowns libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        bios_dirs = (sys_dir / 'geartowns', sys_dir, sys_dir / 'fmtowns')
        if not any((folder / 'FMT_SYS.ROM').is_file() for folder in bios_dirs):
            self.skipTest('User-supplied FM Towns BIOS (FMT_SYS.ROM etc.) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-towns-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            iso = build_phase4_port('fmtowns', tmp_dir / 'towns.iso',
                                    source_path=SOURCE,
                                    pcode_bytes=_compile_pcode('fmtowns', tmp_dir))
            ppm = _run_libretro_probe('geartowns', iso, frames=4500)
            header = ppm.read_bytes().split(b'\n', 3)
            self.assertEqual(header[0], b'P6')
            pixels = header[3]
            colors = {pixels[i:i + 3] for i in range(0, len(pixels), 3)}
            nonblack = sum(1 for i in range(0, len(pixels), 3)
                           if pixels[i:i + 3] != b'\0\0\0')
            self.assertGreater(len(colors), 4, 'FM Towns title screen is a flat color')
            self.assertGreater(nonblack, 30000, 'FM Towns title screen is mostly black')

    def test_cdi_boots_when_bios_present(self):
        core = 'same_cdi' if emulator_paths.available('same_cdi') else ('cdi2015' if emulator_paths.available('cdi2015') else '')
        if not core:
            self.skipTest('same_cdi / cdi2015 libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not any((sys_dir / f).is_file() for f in ('cdi200.rom', 'cdi220b.rom', 'cdimono1.zip')):
            self.skipTest('User-supplied CD-i BIOS not present in RetroArch system/')
        if _cdi_sdk_path() is None:
            self.skipTest('CD-i SDK (TwBurn cdi-sdk) not installed in .toolchain/cdi-sdk')
        if _cdi_master_path() is None:
            self.skipTest('native CD-i master (.toolchain/cdi-native-master/cdi_master.py) not installed')
        if not COMPILER.is_file():
            self.skipTest('compiler macoc not built')
        with tempfile.TemporaryDirectory(prefix='maco-emu-cdi-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                pcode = _compile_pcode('cdi', tmp_dir, source)
                cue = build_phase4_port('cdi', tmp_dir / f'{tag}.cue',
                                        source_path=source, pcode_bytes=pcode)
                self.assertTrue(cue.with_suffix('.bin').is_file())
                built[tag] = cue

            # The CD-i player shell needs a click (RetroPad A = pointer
            # button 1+2) to launch the application; the app starts around
            # host frame 960. RetroPad Y = button 1 (ENTER), B = button 2
            # (FIRE), and the D-pad moves the pointer by +-6 units, which the
            # runtime resets/recenters into LEFT/RIGHT/UP/DOWN.

            # platform8bitcolor: title, Y (ENTER) starts the level, RIGHT
            # walks the hero to the first gem (SCORE 10 / HI 10).
            platform = built['platform8bitcolor']
            title = _run_libretro_probe(
                core, platform, frames=1400, presses=('A:800-900',),
                audio_wav=tmp_dir / 'p8_title.wav',
                ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _cdi_pixel_stats(title)
            self.assertGreater(nonblack, 10000, 'CD-i title frame is mostly black')
            self.assertGreater(colors, 4, 'CD-i title frame is a flat color')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_title.wav'), 100,
                               'CD-i title audio is silent')
            idle = _run_libretro_probe(
                core, platform, frames=2200,
                presses=('A:800-900', 'Y:1500-1600'),
                ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_libretro_probe(
                core, platform, frames=2200,
                presses=('A:800-900', 'Y:1500-1600', 'RIGHT:1650-1800'),
                audio_wav=tmp_dir / 'p8_play.wav',
                ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _cdi_pixel_stats(play)
            self.assertGreater(nonblack, 10000, 'CD-i gameplay frame is mostly black')
            self.assertGreater(colors, 4, 'CD-i gameplay frame is a flat color')
            self.assertGreater(_pixel_diff(idle, play), 500,
                               'CD-i Y/RIGHT input did not move the hero/collect the gem')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_play.wav'), 100,
                               'CD-i gameplay audio is silent')

            # sprite_showcase: gallery renders; RIGHT moves the player and
            # FIRE (B) swaps the gem for a star.
            sprites = built['sprite_showcase']
            sp_idle = _run_libretro_probe(
                core, sprites, frames=2200, presses=('A:800-900',),
                ppm_path=tmp_dir / 'sp_idle.ppm')
            sp_input = _run_libretro_probe(
                core, sprites, frames=2200,
                presses=('A:800-900', 'RIGHT:1500-2000', 'B:1500-2200'),
                audio_wav=tmp_dir / 'sprites.wav',
                ppm_path=tmp_dir / 'sp_input.ppm')
            nonblack, colors = _cdi_pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'CD-i sprite frame is mostly black')
            self.assertGreater(colors, 3, 'CD-i sprite frame is a flat color')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               'CD-i RIGHT/B did not change the sprite scene')
            self.assertGreater(_wav_peak(tmp_dir / 'sprites.wav'), 100,
                               'CD-i sprite audio is silent')

            # test_battery: HUD text/variables, animated player/orb and audio.
            battery = built['test_battery']
            bat_a = _run_libretro_probe(
                core, battery, frames=1800, presses=('A:800-900',),
                audio_wav=tmp_dir / 'battery.wav',
                ppm_path=tmp_dir / 'bat_a.ppm')
            bat_b = _run_libretro_probe(
                core, battery, frames=2400, presses=('A:800-900',),
                ppm_path=tmp_dir / 'bat_b.ppm')
            nonblack, colors = _cdi_pixel_stats(bat_a)
            self.assertGreater(nonblack, 500, 'CD-i test battery frame is mostly black')
            self.assertGreater(colors, 3, 'CD-i test battery frame is a flat color')
            self.assertGreater(_pixel_diff(bat_a, bat_b), 200,
                               'CD-i test battery animation is frozen')
            self.assertGreater(_wav_peak(tmp_dir / 'battery.wav'), 100,
                               'CD-i test battery audio is silent')


if __name__ == '__main__':
    unittest.main()
