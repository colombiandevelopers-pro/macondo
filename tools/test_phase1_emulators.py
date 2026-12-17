#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 1 ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase1_ports import build_phase1_port  # noqa: E402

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


def _run_libretro_probe(core_name: str, rom_path: Path, frames: int = 45,
                        presses=(), audio_wav: Path | None = None,
                        ppm_path: Path | None = None) -> Path:
    if ppm_path is None:
        ppm_path = rom_path.with_suffix('.ppm')
    command = [
        sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
        '--frames', str(frames),
        '--system-dir', str(emulator_paths.system_dir()),
    ]
    for press in presses:
        command += ['--press', press]
    if audio_wav is not None:
        command += ['--audio-wav', str(audio_wav)]
    command += [str(emulator_paths.core_path(core_name)), str(rom_path), str(ppm_path)]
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


@unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
class Phase1EmulatorTests(unittest.TestCase):
    def test_neogeocd_boots_when_bios_present(self):
        if not emulator_paths.available('neocd'):
            self.skipTest('neocd libretro core not installed')
        neocd_dir = emulator_paths.system_dir() / 'neocd'
        if not (neocd_dir / 'neocd.bin').is_file() and not (emulator_paths.system_dir() / 'neocd.zip').is_file():
            self.skipTest('User-supplied Neo Geo CD BIOS not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-ngcd-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for source in EXAMPLES:
                tag = source.parent.name
                cue = build_phase1_port('neogeocd', source,
                                        _compile_pcode('neogeocd', tmp_dir, source),
                                        tmp_dir / f'{tag}.cue')
                wav = tmp_dir / f'{tag}.wav'
                # The Front Loader BIOS waits for START on the disc check, then
                # loads the PRG from IPL.TXT around frame ~1140.
                ppm = _run_libretro_probe('neocd', cue, frames=1550,
                                          presses=('START:800-885',), audio_wav=wav)
                nonblack, colors = _pixel_stats(ppm)
                self.assertGreater(nonblack, 1000, f'{tag}: Neo Geo CD frame is black')
                self.assertGreater(colors, 4, f'{tag}: Neo Geo CD frame is a flat color')
                self.assertGreater(wav.stat().st_size, 44 * 100, f'{tag}: no audio captured')

    def test_segacd_boots_when_bios_present(self):
        core = 'genesis_plus_gx' if emulator_paths.available('genesis_plus_gx') else ('picodrive' if emulator_paths.available('picodrive') else '')
        if not core:
            self.skipTest('genesis_plus_gx / picodrive libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not any((sys_dir / f).is_file() for f in ('bios_CD_U.bin', 'bios_CD_E.bin', 'bios_CD_J.bin')):
            self.skipTest('User-supplied Sega CD BIOS not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-segacd-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            for source in EXAMPLES:
                tag = source.parent.name
                cue = build_phase1_port('segacd', source,
                                        _compile_pcode('segacd', tmp_dir, source),
                                        tmp_dir / f'{tag}.cue')
                wav = tmp_dir / f'{tag}.wav'
                # The BIOS waits for START on its CD-ROM screen; the licensed
                # security program then displays the logo and our IP loads the
                # native payload from ISO9660 into Word RAM.
                ppm = _run_libretro_probe(core, cue, frames=900,
                                          presses=('START:150-200',), audio_wav=wav)
                nonblack, colors = _pixel_stats(ppm)
                self.assertGreater(nonblack, 1000, f'{tag}: Sega CD frame is black')
                self.assertGreater(colors, 4, f'{tag}: Sega CD frame is a flat color')
                self.assertGreater(wav.stat().st_size, 44 * 100, f'{tag}: no audio captured')
                self.assertGreater(_wav_peak(wav), 100, f'{tag}: Sega CD audio is silent')

    def test_atarist_boots_when_tos_present(self):
        if not emulator_paths.available('hatari'):
            self.skipTest('hatari libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not any((sys_dir / f).is_file() for f in ('tos.img', 'etos1024k.img', 'etos192us.img')):
            self.skipTest('TOS / EmuTOS ROM not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-st-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                st = build_phase1_port('atarist', source,
                                       _compile_pcode('atarist', tmp_dir, source),
                                       tmp_dir / f'{tag}.st')
                built[tag] = st
                self.assertEqual(st.stat().st_size, 737280)

            # platform8bitcolor: title, then ENTER via RetroPad Y (Space),
            # then hold RIGHT to pick up the first gem and scroll the level.
            p8 = built['platform8bitcolor']
            title = _run_libretro_probe('hatari', p8, frames=1400,
                                        audio_wav=tmp_dir / 'p8_title.wav',
                                        ppm_path=tmp_dir / 'p8_title.ppm')
            title_wav = tmp_dir / 'p8_title.wav'
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 1000, 'Atari ST title frame is black')
            self.assertGreater(colors, 4, 'Atari ST title frame is a flat color')
            self.assertGreater(_wav_peak(title_wav), 100, 'Atari ST title audio is silent')
            idle = _run_libretro_probe('hatari', p8, frames=2200,
                                       presses=('Y:850-950',),
                                       ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_libretro_probe('hatari', p8, frames=2200,
                                       presses=('Y:850-950', 'RIGHT:1200-2400'),
                                       audio_wav=tmp_dir / 'p8_play.wav',
                                       ppm_path=tmp_dir / 'p8_play.ppm')
            play_wav = tmp_dir / 'p8_play.wav'
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 1000, 'Atari ST play frame is black')
            self.assertGreater(colors, 4, 'Atari ST play frame is a flat color')
            self.assertGreater(_pixel_diff(idle, play), 500,
                               'Atari ST RIGHT input did not move the player/scroll')
            self.assertGreater(_pixel_diff(title, play), 500,
                               'Atari ST Y/ENTER did not start the game')
            self.assertGreater(_wav_peak(play_wav), 100, 'Atari ST play audio is silent')

            # sprite_showcase: RIGHT moves the player and B (fire) swaps the
            # gem to a star, changing the rendered frame.
            sprites = built['sprite_showcase']
            sp_idle = _run_libretro_probe('hatari', sprites, frames=1500,
                                          ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_libretro_probe('hatari', sprites, frames=1500,
                                           presses=('RIGHT:900-1600', 'B:900-1600'),
                                           audio_wav=tmp_dir / 'sprites.wav',
                                           ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 200, 'Atari ST sprite frame is black')
            self.assertGreater(colors, 3, 'Atari ST sprite frame is a flat color')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 100,
                               'Atari ST RIGHT/B did not change the sprite scene')
            self.assertGreater(_wav_peak(tmp_dir / 'sprites.wav'), 100,
                               'Atari ST sprite audio is silent')

            # test_battery: static HUD text/variables and animated players/orbs.
            battery = built['test_battery']
            bat_a = _run_libretro_probe('hatari', battery, frames=1500,
                                        audio_wav=tmp_dir / 'battery.wav',
                                        ppm_path=tmp_dir / 'battery_a.ppm')
            bat_b = _run_libretro_probe('hatari', battery, frames=1900,
                                        ppm_path=tmp_dir / 'battery_b.ppm')
            nonblack, colors = _pixel_stats(bat_a)
            self.assertGreater(nonblack, 500, 'Atari ST test battery frame is black')
            self.assertGreater(colors, 3, 'Atari ST test battery frame is a flat color')
            self.assertGreater(_pixel_diff(bat_a, bat_b), 100,
                               'Atari ST test battery animation is frozen')
            self.assertGreater(_wav_peak(tmp_dir / 'battery.wav'), 100,
                               'Atari ST test battery audio is silent')

    def test_sega32x_boots_when_core_present(self):
        if not emulator_paths.available('picodrive'):
            self.skipTest('picodrive libretro core not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-32x-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            rom = build_phase1_port('sega32x', SOURCE, _compile_pcode('sega32x', tmp_dir), tmp_dir / 'sega32x.32x')
            ppm = _run_libretro_probe('picodrive', rom, frames=120)
            self.assertTrue(ppm.is_file())
            data = ppm.read_bytes().split(b'\n', 3)
            self.assertEqual(data[0], b'P6')
            pixels = data[3]
            nonblack = sum(1 for i in range(0, len(pixels), 3)
                           if pixels[i:i + 3] != b'\0\0\0')
            self.assertGreater(nonblack, 1000, '32X frame is black')


if __name__ == '__main__':
    unittest.main()
