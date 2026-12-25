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
from build_phase5_ports import (_3do_devkit_path, _loopy_toolchain,  # noqa: E402
                                naken_asm_path, _pcfx_bios_path, _ti99_toolchain_paths,
                                _z88dk_zcc, build_phase5_port)
from run_astrocade_mame import (find_astrocade_rompath, find_mame,  # noqa: E402
                                run_scenario)
from run_loopy_mame import (find_loopy_rompath,  # noqa: E402
                            run_scenario as run_loopy_scenario)
from run_ti99_mame import (find_ti99_rompath,  # noqa: E402
                           run_scenario as run_ti99_scenario)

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
    if core_name == 'mednafen_pcfx':
        # Beetle PC-FX packs the FX-PAD order only on the bitmask path, which
        # RetroArch uses; the legacy path leaks RetroPad IDs into the pad word.
        command.append('--input-bitmasks')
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
                                  presses=('RIGHT:1300-2200', 'A:1400-2300'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 300, 'PC-FX sprite frame is black')
            self.assertGreaterEqual(colors, 4, 'PC-FX sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               'PC-FX RIGHT/A did not change the gallery')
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

    def test_astrocade_runs_in_mame(self):
        mame = find_mame()
        if not mame:
            self.skipTest('standalone MAME not installed (set MACO_MAME or maco.config mame)')
        rompath = find_astrocade_rompath()
        if not rompath:
            self.skipTest('User-supplied Astrocade BIOS (astrocde.zip/astro.bin) not present in MAME rompath')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        try:
            zcc = _z88dk_zcc()
        except ValueError:
            self.skipTest('z88dk zcc for Astrocade not installed')
        if not zcc.is_file():
            self.skipTest('z88dk zcc for Astrocade not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-astrocade-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'astrocade', tmp_dir / f'{tag}.bin', source_path=source,
                    pcode_bytes=_compile_pcode('astrocade', tmp_dir, source))

            # platform8bitcolor: title -> ENTER play (SCORE 0) -> RIGHT collects
            # the first gem (SCORE 10, scrolled map).
            p8 = built['platform8bitcolor']
            result = run_scenario(
                p8, tmp_dir / 'p8', seconds=9,
                presses=[{'key': 'ENTER', 'start': 100, 'end': 108},
                         {'key': 'RIGHT', 'start': 195, 'end': 500}],
                captures=[{'name': 'title', 'start': 75, 'end': 97},
                          {'name': 'idle', 'start': 140, 'end': 190},
                          {'name': 'play', 'start': 430, 'end': 480}],
                focus={'title': (16, 118, 336, 214),
                       'idle': (16, 30, 336, 46),
                       'play': (16, 30, 336, 46)},
                wav=True)
            self.assertEqual(result['cart_bytes'], 262144)
            title = result['captures']['title']
            idle = result['captures']['idle']
            play = result['captures']['play']
            self.assertGreater(title['nonblack'], 10000, 'Astrocade title frame is black')
            self.assertGreaterEqual(title['colors'], 4, 'Astrocade title frame is flat')
            self.assertGreater(title['active_white'], 1200, 'Astrocade title text is incomplete')
            self.assertGreater(idle['nonblack'], 10000, 'Astrocade play frame is black')
            self.assertGreater(play['nonblack'], 10000, 'Astrocade play frame is black')
            self.assertGreaterEqual(play['colors'], 4, 'Astrocade play frame is flat')
            self.assertGreater(play['focus_white'], 300, 'Astrocade HUD score is missing')
            self.assertGreater(_pixel_diff(Path(title['ppm']), Path(play['ppm'])), 5000,
                               'Astrocade ENTER did not leave the title')
            self.assertGreater(_pixel_diff(Path(idle['ppm']), Path(play['ppm'])), 100,
                               'Astrocade RIGHT did not move/collect')
            self.assertGreater(result['wav']['peak'], 100, 'Astrocade audio is silent')

            # sprite_showcase: RIGHT moves the hero and FIRE swaps gem -> star.
            sprites = built['sprite_showcase']
            sprite_result = run_scenario(
                sprites, tmp_dir / 'sprites', seconds=6,
                presses=[{'key': 'RIGHT', 'start': 120, 'end': 300},
                         {'key': 'FIRE', 'start': 140, 'end': 320}],
                captures=[{'name': 'idle', 'start': 90, 'end': 130},
                          {'name': 'input', 'start': 220, 'end': 260}],
                focus={'idle': (32, 30, 216, 46),
                       'input': (32, 30, 216, 46)},
                wav=True)
            sp_idle = sprite_result['captures']['idle']
            sp_input = sprite_result['captures']['input']
            self.assertGreater(sp_idle['nonblack'], 1000, 'Astrocade sprite frame is black')
            self.assertGreaterEqual(sp_input['colors'], 4, 'Astrocade sprite frame is flat')
            self.assertGreater(_pixel_diff(Path(sp_idle['ppm']), Path(sp_input['ppm'])), 200,
                               'Astrocade RIGHT/FIRE did not change the gallery')
            self.assertGreater(sprite_result['wav']['peak'], 100,
                               'Astrocade sprite audio is silent')

            # test_battery: HUD text, tick counter and bouncing sprites animate.
            battery = built['test_battery']
            battery_result = run_scenario(
                battery, tmp_dir / 'battery', seconds=6,
                presses=[{'key': 'FIRE', 'start': 150, 'end': 160}],
                captures=[{'name': 'first', 'start': 90, 'end': 130},
                          {'name': 'second', 'start': 200, 'end': 250}],
                focus={'first': (16, 22, 336, 60),
                       'second': (16, 22, 336, 60)},
                wav=True)
            first = battery_result['captures']['first']
            second = battery_result['captures']['second']
            self.assertGreater(first['nonblack'], 1000, 'Astrocade battery frame is black')
            self.assertGreaterEqual(first['colors'], 3, 'Astrocade battery frame is flat')
            self.assertGreater(_pixel_diff(Path(first['ppm']), Path(second['ppm'])), 100,
                               'Astrocade test_battery did not animate')
            self.assertGreater(battery_result['wav']['peak'], 100,
                               'Astrocade battery audio is silent')

    def test_loopy_runs_in_mame(self):
        mame = find_mame()
        if not mame:
            self.skipTest('standalone MAME not installed (set MACO_MAME or maco.config mame)')
        rompath = find_loopy_rompath()
        if not rompath:
            self.skipTest('User-supplied Casio Loopy BIOS (casloopy.zip) not present in MAME rompath')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _loopy_toolchain() is None:
            self.skipTest('sh2eb-elf-gcc for Casio Loopy not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-loopy-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'loopy', tmp_dir / f'{tag}.bin', source_path=source,
                    pcode_bytes=_compile_pcode('loopy', tmp_dir, source))

            # platform8bitcolor: title -> ENTER play -> RIGHT collects the gem
            # (SCORE 10) and scrolls the map.
            p8 = built['platform8bitcolor']
            result = run_loopy_scenario(
                p8, tmp_dir / 'p8', seconds=5,
                presses=[{'key': 'ENTER', 'start': 90, 'end': 98},
                         {'key': 'RIGHT', 'start': 130, 'end': 250}],
                captures=[{'name': 'title', 'start': 30, 'end': 50},
                          {'name': 'idle', 'start': 112, 'end': 126},
                          {'name': 'play', 'start': 170, 'end': 230}],
                focus={'title': (0, 0, 256, 224),
                       'idle': (0, 0, 256, 24),
                       'play': (0, 0, 256, 24)})
            self.assertEqual(result['cart_bytes'], 2 * 1024 * 1024)
            title = result['captures']['title']
            idle = result['captures']['idle']
            play = result['captures']['play']
            self.assertGreater(title['nonblack'], 10000, 'Loopy title frame is black')
            self.assertGreaterEqual(title['colors'], 4, 'Loopy title frame is flat')
            self.assertGreater(title['active_white'], 500, 'Loopy title text is incomplete')
            self.assertGreater(idle['nonblack'], 10000, 'Loopy play frame is black')
            self.assertGreater(play['nonblack'], 10000, 'Loopy play frame is black')
            self.assertGreaterEqual(play['colors'], 4, 'Loopy play frame is flat')
            self.assertGreater(play['focus_white'], 100, 'Loopy HUD score is missing')
            self.assertGreater(_pixel_diff(Path(title['ppm']), Path(play['ppm'])), 300,
                               'Loopy ENTER did not leave the title')
            self.assertGreater(_pixel_diff(Path(idle['ppm']), Path(play['ppm'])), 100,
                               'Loopy RIGHT did not move the hero')
            # MAME 0.280's casloopy driver declares MACHINE_NO_SOUND, so the
            # emulator exposes no audio stream to capture for the audio check.
            self.assertIsNone(result['audio'])
            self.assertIn('MACHINE_NO_SOUND', result['audio_note'])

            # sprite_showcase: RIGHT moves the hero and FIRE swaps gem -> star.
            sprites = built['sprite_showcase']
            sprite_result = run_loopy_scenario(
                sprites, tmp_dir / 'sprites', seconds=5,
                presses=[{'key': 'RIGHT', 'start': 100, 'end': 220},
                         {'key': 'FIRE', 'start': 120, 'end': 230}],
                captures=[{'name': 'idle', 'start': 60, 'end': 95},
                          {'name': 'input', 'start': 180, 'end': 220}])
            sp_idle = sprite_result['captures']['idle']
            sp_input = sprite_result['captures']['input']
            self.assertGreater(sp_idle['nonblack'], 500, 'Loopy sprite frame is black')
            self.assertGreaterEqual(sp_idle['colors'], 4, 'Loopy sprite frame is flat')
            self.assertGreaterEqual(sp_input['colors'], 4, 'Loopy sprite input frame is flat')
            self.assertGreater(_pixel_diff(Path(sp_idle['ppm']), Path(sp_input['ppm'])), 200,
                               'Loopy RIGHT/FIRE did not change the gallery')
            self.assertIsNone(sprite_result['audio'])

            # test_battery: HUD text, tick counter and bouncing sprites animate.
            battery = built['test_battery']
            battery_result = run_loopy_scenario(
                battery, tmp_dir / 'battery', seconds=5,
                presses=[{'key': 'FIRE', 'start': 110, 'end': 118}],
                captures=[{'name': 'first', 'start': 60, 'end': 95},
                          {'name': 'second', 'start': 170, 'end': 220}])
            first = battery_result['captures']['first']
            second = battery_result['captures']['second']
            self.assertGreater(first['nonblack'], 500, 'Loopy battery frame is black')
            self.assertGreaterEqual(first['colors'], 3, 'Loopy battery frame is flat')
            self.assertGreater(_pixel_diff(Path(first['ppm']), Path(second['ppm'])), 100,
                               'Loopy test_battery did not animate')
            self.assertIsNone(battery_result['audio'])

    def test_ti99_runs_in_mame(self):
        mame = find_mame()
        if not mame:
            self.skipTest('standalone MAME not installed (set MACO_MAME or maco.config mame)')
        rompath = find_ti99_rompath()
        if not rompath:
            self.skipTest('User-supplied TI-99/4A console ROMs (ti99_4a.zip) not present in MAME rompath')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _ti99_toolchain_paths() is None:
            self.skipTest('TMS9900 GCC toolchain for TI-99/4A not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-ti99-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'ti99', tmp_dir / f'{tag}.bin', source_path=source,
                    pcode_bytes=_compile_pcode('ti99', tmp_dir, source))

            # platform8bitcolor: title -> START play (HUD, tiled sky) -> RIGHT
            # moves the hero, scrolls the Graphics II map and collects a gem.
            p8 = built['platform8bitcolor']
            result = run_ti99_scenario(
                p8, tmp_dir / 'p8', seconds=10,
                presses=[{'key': 'START', 'start': 250, 'end': 270},
                         {'key': 'RIGHT', 'start': 360, 'end': 500}],
                captures=[{'name': 'title', 'start': 230, 'end': 245},
                          {'name': 'idle', 'start': 325, 'end': 340},
                          {'name': 'play', 'start': 505, 'end': 520}],
                wav=True)
            self.assertEqual(result['cart_bytes'], 16384)
            title = result['captures']['title']
            idle = result['captures']['idle']
            play = result['captures']['play']
            self.assertGreater(title['nonblack'], 10000, 'TI-99 title frame is black')
            self.assertGreaterEqual(title['colors'], 4, 'TI-99 title frame is flat')
            self.assertGreater(title['white'], 200, 'TI-99 title text is incomplete')
            self.assertGreater(idle['nonblack'], 10000, 'TI-99 play frame is black')
            self.assertGreater(play['nonblack'], 10000, 'TI-99 play frame is black')
            self.assertGreaterEqual(play['colors'], 4, 'TI-99 play frame is flat')
            self.assertGreater(_pixel_diff(Path(title['ppm']), Path(play['ppm'])), 1000,
                               'TI-99 START did not leave the title')
            self.assertGreater(_pixel_diff(Path(idle['ppm']), Path(play['ppm'])), 500,
                               'TI-99 RIGHT did not move/scroll/collect')
            self.assertGreater(_wav_last_peak(Path(result['wav']['wav'])), 100,
                               'TI-99 SN94624 play audio is silent')

            # sprite_showcase: RIGHT moves the hero and B swaps gem -> star.
            sprites = built['sprite_showcase']
            sprite_result = run_ti99_scenario(
                sprites, tmp_dir / 'sprites', seconds=8,
                presses=[{'key': 'RIGHT', 'start': 230, 'end': 360},
                         {'key': 'B', 'start': 260, 'end': 360}],
                captures=[{'name': 'idle', 'start': 210, 'end': 225},
                          {'name': 'input', 'start': 365, 'end': 380}],
                wav=True)
            sp_idle = sprite_result['captures']['idle']
            sp_input = sprite_result['captures']['input']
            self.assertGreater(sp_idle['nonblack'], 300, 'TI-99 sprite frame is black')
            self.assertGreaterEqual(sp_input['colors'], 3, 'TI-99 sprite frame is flat')
            self.assertGreater(_pixel_diff(Path(sp_idle['ppm']), Path(sp_input['ppm'])), 200,
                               'TI-99 RIGHT/B did not change the gallery')
            self.assertGreater(_wav_last_peak(Path(sprite_result['wav']['wav'])), 100,
                               'TI-99 SN94624 sprite audio is silent')

            # test_battery: HUD text, values, player and orb animate.
            battery = built['test_battery']
            battery_result = run_ti99_scenario(
                battery, tmp_dir / 'battery', seconds=8,
                presses=[],
                captures=[{'name': 'first', 'start': 270, 'end': 285},
                          {'name': 'second', 'start': 360, 'end': 375}],
                wav=True)
            first = battery_result['captures']['first']
            second = battery_result['captures']['second']
            self.assertGreater(first['nonblack'], 300, 'TI-99 battery frame is black')
            self.assertGreaterEqual(first['colors'], 2, 'TI-99 battery frame is flat')
            self.assertGreater(_pixel_diff(Path(first['ppm']), Path(second['ppm'])), 100,
                               'TI-99 test_battery did not animate')
            self.assertGreater(_wav_last_peak(Path(battery_result['wav']['wav'])), 100,
                               'TI-99 SN94624 battery audio is silent')

    def test_channelf_boots_when_bios_present(self):
        if not emulator_paths.available('freechaf'):
            self.skipTest('freechaf libretro core not installed')
        if not _has_any_bios('sl31253.bin', 'sl31254.bin', 'sl90025.bin'):
            self.skipTest('User-supplied Channel F BIOS (sl31253.bin/sl31254.bin) not present in RetroArch system/')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        try:
            naken_asm_path()
        except RuntimeError:
            self.skipTest('naken_asm assembler not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-channelf-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'channelf', tmp_dir / f'{tag}.bin',
                    pcode_bytes=_compile_pcode('channelf', tmp_dir, source))

            # platform8bitcolor: title -> B (ENTER) play -> RIGHT moves/collects.
            p8 = built['platform8bitcolor']
            self.assertEqual(p8.stat().st_size, 8192)
            title = _run_probe('freechaf', p8, 30, ppm_path=tmp_dir / 'p8_title.ppm')
            play = _run_probe('freechaf', p8, 40, presses=('B:8-10',),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            right = _run_probe('freechaf', p8, 70,
                               presses=('B:8-10', 'RIGHT:15-65'),
                               ppm_path=tmp_dir / 'p8_right.ppm')
            _, title_colors = _pixel_stats(title)
            nonblack, play_colors = _pixel_stats(play)
            self.assertGreater(nonblack, 10000, 'Channel F title frame is black')
            self.assertGreaterEqual(title_colors, 2, 'Channel F title frame is flat')
            self.assertGreaterEqual(play_colors, 3, 'Channel F play frame is flat')
            self.assertGreater(_pixel_diff(title, play), 1000,
                               'Channel F B/ENTER did not leave the title')
            self.assertGreater(_pixel_diff(play, right), 100,
                               'Channel F RIGHT did not move/collect')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               'Channel F play audio is silent')

            # sprite_showcase: RIGHT moves the player and A (FIRE) lights the gem.
            sprites = built['sprite_showcase']
            sp_idle = _run_probe('freechaf', sprites, 30,
                                 ppm_path=tmp_dir / 'sp_idle.ppm')
            sp_input = _run_probe('freechaf', sprites, 60,
                                  presses=('RIGHT:8-45', 'A:10-30'),
                                  ppm_path=tmp_dir / 'sp_input.ppm')
            self.assertGreater(_pixel_stats(sp_idle)[0], 10000, 'Channel F sprite frame is black')
            self.assertGreaterEqual(_pixel_stats(sp_input)[1], 3, 'Channel F sprite input frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 1000,
                               'Channel F RIGHT/A did not change the gallery')

            # test_battery: HUD text and bouncing sprites animate with audio.
            battery = built['test_battery']
            first = _run_probe('freechaf', battery, 10,
                               audio_wav=tmp_dir / 'bat_first.wav',
                               ppm_path=tmp_dir / 'bat_first.ppm')
            second = _run_probe('freechaf', battery, 30,
                                ppm_path=tmp_dir / 'bat_second.ppm')
            self.assertGreater(_pixel_stats(first)[0], 10000, 'Channel F battery frame is black')
            self.assertGreaterEqual(_pixel_stats(first)[1], 2, 'Channel F battery frame is flat')
            self.assertGreater(_pixel_diff(first, second), 1000,
                               'Channel F battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'bat_first.wav'), 100,
                               'Channel F battery audio is silent')

    def test_odyssey2_boots_when_bios_present(self):
        if not emulator_paths.available('o2em'):
            self.skipTest('o2em libretro core not installed')
        if not _has_any_bios('o2rom.bin', 'g7400.bin', 'c52.bin'):
            self.skipTest('User-supplied Odyssey 2 BIOS (o2rom.bin) not present in RetroArch system/')
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        try:
            naken_asm_path()
        except RuntimeError:
            self.skipTest('naken_asm assembler not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-o2-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase5_port(
                    'odyssey2', tmp_dir / f'{tag}.bin',
                    pcode_bytes=_compile_pcode('odyssey2', tmp_dir, source))

            # platform8bitcolor: title -> B (Action = ENTER+FIRE) play -> RIGHT.
            p8 = built['platform8bitcolor']
            self.assertEqual(p8.stat().st_size, 3072)
            title = _run_probe('o2em', p8, 5, ppm_path=tmp_dir / 'p8_title.ppm')
            play = _run_probe('o2em', p8, 40, presses=('B:8-10',),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            right = _run_probe('o2em', p8, 70,
                               presses=('B:8-10', 'RIGHT:15-65'),
                               ppm_path=tmp_dir / 'p8_right.ppm')
            self.assertGreater(_pixel_stats(title)[0], 50000, 'Odyssey 2 title frame is black')
            self.assertGreaterEqual(_pixel_stats(title)[1], 3, 'Odyssey 2 title frame is flat')
            self.assertGreaterEqual(_pixel_stats(play)[1], 4, 'Odyssey 2 play frame is flat')
            self.assertGreater(_pixel_diff(title, play), 1000,
                               'Odyssey 2 B/ENTER did not leave the title')
            self.assertGreater(_pixel_diff(play, right), 200,
                               'Odyssey 2 RIGHT did not move/collect')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 100,
                               'Odyssey 2 play audio is silent')

            # sprite_showcase: RIGHT moves the hero in the gallery.
            sprites = built['sprite_showcase']
            sp_idle = _run_probe('o2em', sprites, 30,
                                 ppm_path=tmp_dir / 'sp_idle.ppm')
            sp_input = _run_probe('o2em', sprites, 60,
                                  presses=('RIGHT:8-45',),
                                  ppm_path=tmp_dir / 'sp_input.ppm')
            self.assertGreater(_pixel_stats(sp_idle)[0], 50000, 'Odyssey 2 sprite frame is black')
            self.assertGreaterEqual(_pixel_stats(sp_idle)[1], 4, 'Odyssey 2 sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 200,
                               'Odyssey 2 RIGHT did not move the hero')

            # test_battery: HUD text and bouncing sprites animate with audio.
            battery = built['test_battery']
            first = _run_probe('o2em', battery, 2,
                               audio_wav=tmp_dir / 'bat_first.wav',
                               ppm_path=tmp_dir / 'bat_first.ppm')
            second = _run_probe('o2em', battery, 20,
                                ppm_path=tmp_dir / 'bat_second.ppm')
            self.assertGreater(_pixel_stats(first)[0], 50000, 'Odyssey 2 battery frame is black')
            self.assertGreaterEqual(_pixel_stats(first)[1], 4, 'Odyssey 2 battery frame is flat')
            self.assertGreater(_pixel_diff(first, second), 100,
                               'Odyssey 2 battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'bat_first.wav'), 100,
                               'Odyssey 2 battery audio is silent')


if __name__ == '__main__':
    unittest.main()
