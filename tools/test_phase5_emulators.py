#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 5 ports.

Follows Section 6 of documentation/ports que faltan.txt:
platforms requiring copyrighted BIOS/system ROMs skip cleanly with a clear
message when the user-supplied BIOS file is not present in RetroArch system/.
"""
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
from build_phase2_ports import _v810_toolchain  # noqa: E402
from build_phase5_ports import (_3do_devkit_path, _pcfx_bios_path,  # noqa: E402
                                build_phase5_port)

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _has_any_bios(*candidates: str) -> bool:
    sys_dir = emulator_paths.system_dir()
    return any((sys_dir / name).is_file() for name in candidates)


def _compile_pcode(port: str, out_dir: Path, source: Path) -> bytes:
    pcode = out_dir / f'{port}-{source.parent.name}.pcode'
    subprocess.run([str(COMPILER), '--port', port, str(source), str(pcode)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return pcode.read_bytes()


def _run_libretro_probe(core_name: str, rom_path: Path, frames: int = 30) -> Path:
    ppm_path = rom_path.with_suffix('.ppm')
    core_dll = emulator_paths.core_path(core_name)
    subprocess.run(
        [sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
         '--frames', str(frames),
         '--system-dir', str(emulator_paths.system_dir()),
         str(core_dll), str(rom_path), str(ppm_path)],
        cwd=ROOT, check=True,
    )
    return ppm_path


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


class Phase5EmulatorTests(unittest.TestCase):
    def test_pcfx_boots_when_bios_present(self):
        if not emulator_paths.available('mednafen_pcfx'):
            self.skipTest('mednafen_pcfx libretro core not installed')
        if _pcfx_bios_path() is None:
            self.skipTest('User-supplied PC-FX BIOS (pcfx.rom) not present in RetroArch system/')
        if _v810_toolchain() is None:
            self.skipTest('LLVM V810 toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pcfx-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'pcfx', tmp_dir / f'{tag}.cue', source_path=source,
                    pcode_bytes=_compile_pcode('pcfx', tmp_dir, source))

            # platform8bitcolor: the BIOS takes about 1000 frames to load the
            # CD payload; the title is visible at 1600 and START+RIGHT reaches
            # the level with SCORE 10 at 2600 frames.
            p8 = built['platform8bitcolor']
            title = _run_probe('mednafen_pcfx', p8, 1600,
                               audio_wav=tmp_dir / 'p8_title.wav',
                               ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 5000, 'PC-FX title frame is black')
            self.assertGreaterEqual(colors, 4, 'PC-FX title frame is flat')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_title.wav'), 100,
                               'PC-FX title audio is silent')
            idle = _run_probe('mednafen_pcfx', p8, 2600,
                              presses=('START:1400-1700',),
                              ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_probe('mednafen_pcfx', p8, 2600,
                              presses=('START:1400-1700', 'RIGHT:1900-2500'),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 5000, 'PC-FX play frame is black')
            self.assertGreaterEqual(colors, 4, 'PC-FX play frame is flat')
            self.assertGreater(_pixel_diff(idle, play), 1000,
                               'PC-FX RIGHT input did not move/collect')
            self.assertGreater(_pixel_diff(title, play), 1000,
                               'PC-FX START did not leave the title')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               'PC-FX play audio is silent')

            # sprite_showcase: RIGHT moves the hero and FIRE swaps gem -> star.
            sprites = built['sprite_showcase']
            sp_idle = _run_probe('mednafen_pcfx', sprites, 1600,
                                 ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_probe('mednafen_pcfx', sprites, 2300,
                                  presses=('RIGHT:1300-2200', 'B:1400-2300'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'PC-FX sprite frame is black')
            self.assertGreaterEqual(colors, 4, 'PC-FX sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               'PC-FX RIGHT/B did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 100,
                               'PC-FX sprite audio is silent')

            # test_battery: HUD text, energy counter and orb animate.
            battery = built['test_battery']
            b1 = _run_probe('mednafen_pcfx', battery, 1600,
                            audio_wav=tmp_dir / 'battery.wav',
                            ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_probe('mednafen_pcfx', battery, 2100,
                            ppm_path=tmp_dir / 'battery_2.ppm')
            nonblack, colors = _pixel_stats(b1)
            self.assertGreater(nonblack, 500, 'PC-FX battery frame is black')
            self.assertGreaterEqual(colors, 3, 'PC-FX battery frame is flat')
            self.assertGreater(_pixel_diff(b1, b2), 100,
                               'PC-FX test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 100,
                               'PC-FX battery audio is silent')

    def test_3do_boots_when_bios_present(self):
        if not emulator_paths.available('opera'):
            self.skipTest('opera libretro core not installed')
        if not _has_any_bios('panafz10.bin', 'panafz1.bin', 'goldstar.bin', 'sanyotry.bin'):
            self.skipTest('User-supplied 3DO BIOS (e.g. panafz10.bin) not present in RetroArch system/')
        if _3do_devkit_path() is None:
            self.skipTest('3DO devkit (trapexit/3do-devkit) not installed')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        with tempfile.TemporaryDirectory(prefix='maco-emu-3do-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    '3do', tmp_dir / f'{tag}.iso', source_path=source,
                    pcode_bytes=_compile_pcode('3do', tmp_dir, source))

            # platform8bitcolor: Opera boot + Portfolio init are ready near
            # frame 900; START enters the level and RIGHT collects the first gem.
            p8 = built['platform8bitcolor']
            title = _run_probe('opera', p8, 1400,
                               audio_wav=tmp_dir / 'p8_title.wav',
                               ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 5000, '3DO title frame is black')
            self.assertGreaterEqual(colors, 4, '3DO title frame is flat')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_title.wav'), 100,
                               '3DO title audio is silent')
            idle = _run_probe('opera', p8, 2800,
                              presses=('START:1100-1400',),
                              ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_probe('opera', p8, 2800,
                              presses=('START:1100-1400', 'RIGHT:1700-2500'),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 5000, '3DO play frame is black')
            self.assertGreaterEqual(colors, 4, '3DO play frame is flat')
            self.assertGreater(_pixel_diff(idle, play), 100,
                               '3DO RIGHT input did not move/collect')
            self.assertGreater(_pixel_diff(title, play), 1000,
                               '3DO START did not leave the title')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               '3DO play audio is silent')

            # sprite_showcase: RIGHT moves the hero and B swaps gem -> star.
            sprites = built['sprite_showcase']
            sp_idle = _run_probe('opera', sprites, 1800,
                                 ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_probe('opera', sprites, 2400,
                                  presses=('RIGHT:1300-2300', 'B:1400-2400'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, '3DO sprite frame is black')
            self.assertGreaterEqual(colors, 3, '3DO sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               '3DO RIGHT/B did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 100,
                               '3DO sprite audio is silent')

            # test_battery: HUD text, tick counter and orb animate.
            battery = built['test_battery']
            b1 = _run_probe('opera', battery, 1800,
                            audio_wav=tmp_dir / 'battery.wav',
                            ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_probe('opera', battery, 2400,
                            ppm_path=tmp_dir / 'battery_2.ppm')
            nonblack, colors = _pixel_stats(b1)
            self.assertGreater(nonblack, 300, '3DO battery frame is black')
            self.assertGreaterEqual(colors, 3, '3DO battery frame is flat')
            self.assertGreater(_pixel_diff(b1, b2), 100,
                               '3DO test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 100,
                               '3DO battery audio is silent')

    def test_channelf_boots_when_bios_present(self):
        if not emulator_paths.available('freechaf'):
            self.skipTest('freechaf libretro core not installed')
        if not _has_any_bios('sl31253.bin', 'sl31254.bin', 'sl90025.bin'):
            self.skipTest('User-supplied Channel F BIOS (sl31253.bin/sl31254.bin) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-channelf-', dir=ROOT / 'build') as tmp:
            rom = build_phase5_port('channelf', Path(tmp) / 'channelf_poc.bin')
            ppm = _run_libretro_probe('freechaf', rom)
            self.assertTrue(ppm.is_file())

    def test_odyssey2_boots_when_bios_present(self):
        if not emulator_paths.available('o2em'):
            self.skipTest('o2em libretro core not installed')
        if not _has_any_bios('o2rom.bin', 'g7400.bin', 'c52.bin'):
            self.skipTest('User-supplied Odyssey 2 BIOS (o2rom.bin) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-o2-', dir=ROOT / 'build') as tmp:
            rom = build_phase5_port('odyssey2', Path(tmp) / 'odyssey2_poc.bin')
            ppm = _run_libretro_probe('o2em', rom)
            self.assertTrue(ppm.is_file())


if __name__ == '__main__':
    unittest.main()
