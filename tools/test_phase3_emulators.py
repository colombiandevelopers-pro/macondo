#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 3 ports."""
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
from build_phase3_ports import build_phase3_port  # noqa: E402

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _m68k_compiler_available() -> bool:
    if sys.platform == 'win32':
        return (ROOT / '.toolchain/sgdk/SGDK-master/bin/gcc.exe').is_file()
    return shutil.which('m68k-elf-gcc') is not None


def _compile_pcode(port: str, out_dir: Path, source: Path) -> bytes:
    pcode = out_dir / f'{port}-{source.parent.name}.pcode'
    subprocess.run([str(COMPILER), '--port', port, str(source), str(pcode)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return pcode.read_bytes()


def _run_probe(core_name: str, rom_path: Path, frames: int, presses=(),
               audio_wav: Path | None = None, ppm_path: Path | None = None) -> Path:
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
    nonblack, colors = 0, set()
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


def _wav_last_peak(wav_path: Path, seconds: float = 1.0) -> int:
    with wave.open(str(wav_path), 'rb') as wave_file:
        rate = wave_file.getframerate()
        channels = wave_file.getnchannels()
        data = wave_file.readframes(wave_file.getnframes())
        width = wave_file.getsampwidth()
    if not data:
        return 0
    if width == 2:
        samples = struct.unpack('<%dh' % (len(data) // 2), data)
    else:
        samples = [byte - 0x80 for byte in data]
    keep = max(1, int(rate * channels * seconds))
    tail = samples[-keep:]
    return max((abs(sample) for sample in tail), default=0)


class Phase3EmulatorTests(unittest.TestCase):
    def test_pokemini_boots_when_bios_present(self):
        if not emulator_paths.available('pokemini'):
            self.skipTest('pokemini libretro core not installed')
        if not (emulator_paths.system_dir() / 'bios.min').is_file():
            self.skipTest('User-supplied Pokemon Mini BIOS (bios.min) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pm-', dir=ROOT / 'build') as tmp:
            rom = build_phase3_port('pokemini', Path(tmp) / 'pokemini_poc.min')
            ppm = _run_probe('pokemini', rom, frames=30)
            self.assertTrue(ppm.is_file())

    def test_x68000_boots_when_bios_present(self):
        if not emulator_paths.available('px68k'):
            self.skipTest('px68k libretro core not installed')
        keropi = emulator_paths.system_dir() / 'keropi'
        if not ((keropi / 'iplrom.dat').is_file() and (keropi / 'cgrom.dat').is_file()):
            self.skipTest('User-supplied X68000 BIOS (keropi/iplrom.dat + cgrom.dat) not present')
        if not _m68k_compiler_available():
            self.skipTest('68000 compiler not installed')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        with tempfile.TemporaryDirectory(prefix='maco-emu-x68k-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase3_port(
                    'x68000', tmp_dir / f'{tag}.xdf', source_path=source,
                    pcode_bytes=_compile_pcode('x68000', tmp_dir, source))

            # platform8bitcolor: IOCS _B_READ loads the 181 KiB payload; title is
            # stable by ~1500 frames. RetroPad A (X68000 TRG2) is ENTER and B is FIRE.
            p8 = built['platform8bitcolor']
            title = _run_probe('px68k', p8, 1500,
                               audio_wav=tmp_dir / 'p8_title.wav',
                               ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 5000, 'X68000 title frame is black')
            self.assertGreaterEqual(colors, 4, 'X68000 title frame is flat')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_title.wav'), 100,
                               'X68000 title audio is silent')
            idle = _run_probe('px68k', p8, 2600, presses=('A:1300-1600',),
                              ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_probe('px68k', p8, 2600,
                              presses=('A:1300-1600', 'RIGHT:1700-2400'),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 5000, 'X68000 play frame is black')
            self.assertGreaterEqual(colors, 4, 'X68000 play frame is flat')
            self.assertGreater(_pixel_diff(idle, play), 100,
                               'X68000 RIGHT input did not move/collect')
            self.assertGreater(_pixel_diff(title, play), 100,
                               'X68000 A/TRG2 did not leave the title')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               'X68000 play audio is silent')

            sprites = built['sprite_showcase']
            sp_idle = _run_probe('px68k', sprites, 800,
                                 ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_probe('px68k', sprites, 1600,
                                  presses=('RIGHT:700-1500', 'B:800-1600'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'X68000 sprite frame is black')
            self.assertGreaterEqual(colors, 3, 'X68000 sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 200,
                               'X68000 RIGHT/B did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 100,
                               'X68000 sprite audio is silent')

            battery = built['test_battery']
            b1 = _run_probe('px68k', battery, 800,
                            audio_wav=tmp_dir / 'battery.wav',
                            ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_probe('px68k', battery, 1300,
                            ppm_path=tmp_dir / 'battery_2.ppm')
            nonblack, colors = _pixel_stats(b1)
            self.assertGreater(nonblack, 300, 'X68000 battery frame is black')
            self.assertGreaterEqual(colors, 3, 'X68000 battery frame is flat')
            self.assertGreater(_pixel_diff(b1, b2), 100,
                               'X68000 test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 100,
                               'X68000 battery audio is silent')

    def test_amiga_boots_when_bios_present(self):
        core_name = 'puae' if emulator_paths.available('puae') else (
            'puae2021' if emulator_paths.available('puae2021') else '')
        if not core_name:
            self.skipTest('puae libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not any((sys_dir / f).is_file() for f in ('kick13.rom', 'kick31.rom', 'kick34005.A500', 'aros-rom.bin')):
            self.skipTest('User-supplied Amiga Kickstart or AROS ROM not present in RetroArch system/')
        if not _m68k_compiler_available():
            self.skipTest('68000 compiler not installed')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        with tempfile.TemporaryDirectory(prefix='maco-emu-amiga-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase3_port(
                    'amiga', tmp_dir / f'{tag}.adf', source_path=source,
                    pcode_bytes=_compile_pcode('amiga', tmp_dir, source))

            # platform8bitcolor: bootblock reads the 180 KiB payload via
            # trackdisk.device; the sky-blue fade-in finishes around frame
            # 1200, START (second-fire line) enters the level and RIGHT
            # collects the first gem (SCORE 10).
            p8 = built['platform8bitcolor']
            title = _run_probe(core_name, p8, 1400,
                               audio_wav=tmp_dir / 'p8_title.wav',
                               ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 5000, 'Amiga title frame is black')
            self.assertGreaterEqual(colors, 4, 'Amiga title frame is flat')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_title.wav'), 100,
                               'Amiga title audio is silent')
            idle = _run_probe(core_name, p8, 2400,
                              presses=('START:1200-1500',),
                              ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_probe(core_name, p8, 2400,
                              presses=('START:1200-1500', 'RIGHT:1600-2300'),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 5000, 'Amiga play frame is black')
            self.assertGreaterEqual(colors, 4, 'Amiga play frame is flat')
            self.assertGreater(_pixel_diff(idle, play), 1000,
                               'Amiga RIGHT input did not move/collect')
            self.assertGreater(_pixel_diff(title, play), 1000,
                               'Amiga START did not leave the title')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               'Amiga play audio is silent')

            # sprite_showcase: RIGHT moves the hero and B/FIRE swaps gem -> star.
            sprites = built['sprite_showcase']
            sp_idle = _run_probe(core_name, sprites, 1800,
                                 ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_probe(core_name, sprites, 2400,
                                  presses=('RIGHT:1300-2300', 'B:1400-2400'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'Amiga sprite frame is black')
            self.assertGreaterEqual(colors, 4, 'Amiga sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               'Amiga RIGHT/B did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 100,
                               'Amiga sprite audio is silent')

            # test_battery: HUD text, frame counter and orb animate.
            battery = built['test_battery']
            b1 = _run_probe(core_name, battery, 1800,
                            audio_wav=tmp_dir / 'battery.wav',
                            ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_probe(core_name, battery, 2400,
                            ppm_path=tmp_dir / 'battery_2.ppm')
            nonblack, colors = _pixel_stats(b1)
            self.assertGreater(nonblack, 500, 'Amiga battery frame is black')
            self.assertGreaterEqual(colors, 3, 'Amiga battery frame is flat')
            self.assertGreater(_pixel_diff(b1, b2), 100,
                               'Amiga test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 100,
                               'Amiga battery audio is silent')


if __name__ == '__main__':
    unittest.main()
