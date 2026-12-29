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
from build_phase3_ports import (  # noqa: E402
    _coco_toolchain_paths, _pokemini_toolchain_paths, _ps3dk_root, build_phase3_port,
)

COMPILER = ROOT / ('macoc.exe' if sys.platform == 'win32' else 'macoc')
EXAMPLES = (
    ROOT / 'examples/beginner/platform8bitcolor/main.maco',
    ROOT / 'examples/beginner/sprite_showcase/main.maco',
    ROOT / 'examples/test/test_battery/main.maco',
)


def _m68k_compiler_available() -> bool:
    import emulator_paths
    cc = emulator_paths.config_path('console_m68k_cc')
    if cc and cc.is_file():
        return True
    if sys.platform == 'win32':
        sgdk = emulator_paths.config_path('sgdk', default='.toolchain/sgdk/SGDK-master')
        return (sgdk / 'bin/gcc.exe').is_file()
    return shutil.which('m68k-elf-gcc') is not None


def _compile_pcode(port: str, out_dir: Path, source: Path) -> bytes:
    pcode = out_dir / f'{port}-{source.parent.name}.pcode'
    subprocess.run([str(COMPILER), '--port', port, str(source), str(pcode)],
                   cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    return pcode.read_bytes()


def _run_probe(core_name: str, rom_path: Path, frames: int, presses=(),
               audio_wav: Path | None = None, ppm_path: Path | None = None,
               wait_first_frame: bool = False, frame_delay_ms: int = 0) -> Path:
    if ppm_path is None:
        ppm_path = rom_path.with_suffix('.ppm')
    command = [
        sys.executable, str(ROOT / 'tools/run_libretro_frame.py'),
        '--frames', str(frames),
        '--system-dir', str(emulator_paths.system_dir()),
    ]
    if wait_first_frame:
        command.append('--wait-first-frame')
    if frame_delay_ms:
        command += ['--frame-delay-ms', str(frame_delay_ms)]
    for press in presses:
        command += ['--press', press]
    if audio_wav is not None:
        command += ['--audio-wav', str(audio_wav)]
    command += [str(emulator_paths.core_path(core_name)), str(rom_path), str(ppm_path)]
    if core_name == 'rpcs3':
        # The RPCS3 core can abort once while warming a fresh content hash;
        # the identical retry runs normally.
        result = None
        for _attempt in range(2):
            result = subprocess.run(command, cwd=ROOT, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE, text=True)
            if result.returncode == 0:
                break
        if result is None or result.returncode != 0:
            error = result.stderr[-1000:] if result is not None else 'no result'
            raise RuntimeError(f'run_libretro_frame.py failed: {error}')
    else:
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


def _pokemini_ink_map(ppm_path: Path) -> list[int]:
    """Sample the 96x64 logical LCD pixels from PokeMini's 4x 384x256 output."""
    parts = ppm_path.read_bytes().split(b'\n', 3)
    width, height = map(int, parts[1].split())
    if width < 384 or height < 256:
        return []
    pixels = parts[3]
    stride = width * 3
    bits = []
    for ly in range(64):
        row = (ly * 4 + 2) * stride
        for lx in range(96):
            offset = row + (lx * 4 + 2) * 3
            bits.append(1 if pixels[offset] < 128 else 0)
    return bits


def _pokemini_ink(ppm_path: Path) -> int:
    return sum(_pokemini_ink_map(ppm_path))


def _pokemini_diff(ppm_a: Path, ppm_b: Path) -> int:
    a = _pokemini_ink_map(ppm_a)
    b = _pokemini_ink_map(ppm_b)
    if not a or len(a) != len(b):
        return max(len(a), len(b))
    return sum(1 for x, y in zip(a, b) if x != y)


def _ps3_sample_map(ppm_path: Path) -> list[tuple[int, int, int]]:
    """Sample the centered 3x 320x240 canvas from RPCS3's 1280x720 output."""
    parts = ppm_path.read_bytes().split(b'\n', 3)
    width, height = map(int, parts[1].split())
    if width < 960 or height < 720:
        return []
    pixels = parts[3]
    x0 = (width - 960) // 2
    stride = width * 3
    out = []
    for ly in range(240):
        row = (ly * 3 + 1) * stride
        for lx in range(320):
            off = row + (x0 + lx * 3 + 1) * 3
            out.append((pixels[off], pixels[off + 1], pixels[off + 2]))
    return out


def _ps3_nonblack(ppm_path: Path) -> int:
    return sum(1 for p in _ps3_sample_map(ppm_path) if p != (0, 0, 0))


def _ps3_colors(ppm_path: Path) -> int:
    return len(set(_ps3_sample_map(ppm_path)))


def _ps3_diff(ppm_a: Path, ppm_b: Path) -> int:
    a = _ps3_sample_map(ppm_a)
    b = _ps3_sample_map(ppm_b)
    if not a or len(a) != len(b):
        return max(len(a), len(b))
    return sum(1 for x, y in zip(a, b) if x != y)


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

    def test_pokemini_native_examples_when_bios_present(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _pokemini_toolchain_paths() is None:
            self.skipTest('TASKING C88/S1C88 c88tools toolchain not installed')
        if not emulator_paths.available('pokemini'):
            self.skipTest('pokemini libretro core not installed')
        if not (emulator_paths.system_dir() / 'bios.min').is_file():
            self.skipTest('User-supplied Pokemon Mini BIOS (bios.min) not present in RetroArch system/')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pm-native-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase3_port(
                    'pokemini', tmp_dir / f'{tag}.min', source_path=source,
                    pcode_bytes=_compile_pcode('pokemini', tmp_dir, source))

            p8 = built['platform8bitcolor']
            title = _run_probe('pokemini', p8, 80,
                               ppm_path=tmp_dir / 'p8_title.ppm')
            play = _run_probe('pokemini', p8, 150, presses=('A:50-56',),
                              audio_wav=tmp_dir / 'p8_play.wav',
                              ppm_path=tmp_dir / 'p8_play.ppm')
            scroll = _run_probe('pokemini', p8, 220,
                                presses=('A:50-56', 'RIGHT:90-600'),
                                audio_wav=tmp_dir / 'p8_scroll.wav',
                                ppm_path=tmp_dir / 'p8_scroll.ppm')
            over = _run_probe('pokemini', p8, 340,
                              presses=('A:50-56', 'RIGHT:90-600'),
                              ppm_path=tmp_dir / 'p8_over.ppm')
            self.assertGreater(_pokemini_ink(title), 500, 'Pokemon Mini title frame is blank')
            self.assertGreater(_pokemini_ink(play), 300, 'Pokemon Mini play frame is blank')
            self.assertGreater(_pokemini_diff(title, play), 300,
                               'Pokemon Mini A/ENTER did not leave the title')
            self.assertGreater(_pokemini_diff(play, scroll), 300,
                               'Pokemon Mini RIGHT did not scroll/collect')
            self.assertGreater(_pokemini_diff(scroll, over), 500,
                               'Pokemon Mini game over screen did not change')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 1000,
                               'Pokemon Mini platform audio is silent')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_scroll.wav'), 1000,
                               'Pokemon Mini platform scroll audio is silent')

            sprites = built['sprite_showcase']
            sp_idle = _run_probe('pokemini', sprites, 200,
                                 ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_probe('pokemini', sprites, 200,
                                  presses=('RIGHT:20-190', 'B:20-190'),
                                  audio_wav=tmp_dir / 'sprites.wav',
                                  ppm_path=tmp_dir / 'sprites_input.ppm')
            self.assertGreater(_pokemini_ink(sp_idle), 300, 'Pokemon Mini sprite frame is blank')
            self.assertGreater(_pokemini_ink(sp_input), 300, 'Pokemon Mini sprite input frame is blank')
            self.assertGreater(_pokemini_diff(sp_idle, sp_input), 100,
                               'Pokemon Mini RIGHT/FIRE did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 1000,
                               'Pokemon Mini sprite audio is silent')

            battery = built['test_battery']
            b1 = _run_probe('pokemini', battery, 100,
                            audio_wav=tmp_dir / 'battery.wav',
                            ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_probe('pokemini', battery, 220,
                            ppm_path=tmp_dir / 'battery_2.ppm')
            self.assertGreater(_pokemini_ink(b1), 300, 'Pokemon Mini battery frame is blank')
            self.assertGreater(_pokemini_diff(b1, b2), 200,
                               'Pokemon Mini test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 1000,
                               'Pokemon Mini battery audio is silent')

    def test_ps3_native_examples_when_firmware_present(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _ps3dk_root() is None:
            self.skipTest('PS3DK toolchain not installed')
        if not emulator_paths.available('rpcs3'):
            self.skipTest('rpcs3 libretro core not installed')
        sys_dir = emulator_paths.system_dir()
        if not (sys_dir / 'rpcs3' / 'dev_flash' / 'sys' / 'internal').is_dir():
            self.skipTest('PS3 firmware (legal local system/rpcs3/dev_flash) not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-ps3-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase3_port(
                    'ps3', tmp_dir / f'{tag}.self', source_path=source,
                    pcode_bytes=_compile_pcode('ps3', tmp_dir, source))

            def probe(rom: Path, frames: int, **kwargs):
                return _run_probe('rpcs3', rom, frames, wait_first_frame=True,
                                  frame_delay_ms=16, **kwargs)

            p8 = built['platform8bitcolor']
            title = probe(p8, 350, ppm_path=tmp_dir / 'p8_title.ppm')
            play = probe(p8, 350, presses=('START:0-350',),
                         audio_wav=tmp_dir / 'p8_play.wav',
                         ppm_path=tmp_dir / 'p8_play.ppm')
            scroll = probe(p8, 430, presses=('START:0-430', 'RIGHT:340-420'),
                           audio_wav=tmp_dir / 'p8_scroll.wav',
                           ppm_path=tmp_dir / 'p8_scroll.ppm')
            over = probe(p8, 750, presses=('START:0-750', 'RIGHT:300-750'),
                         ppm_path=tmp_dir / 'p8_over.ppm')
            self.assertGreater(_ps3_nonblack(title), 1000, 'PS3 title frame is blank')
            self.assertGreater(_ps3_nonblack(play), 1000, 'PS3 play frame is blank')
            self.assertGreater(_ps3_nonblack(scroll), 1000, 'PS3 scroll frame is blank')
            self.assertGreater(_ps3_nonblack(over), 100, 'PS3 game over frame is blank')
            self.assertGreaterEqual(_ps3_colors(title), 4, 'PS3 title frame is flat')
            self.assertGreater(_ps3_diff(title, play), 300,
                               'PS3 START/ENTER did not leave the title')
            self.assertGreater(_ps3_diff(play, scroll), 300,
                               'PS3 RIGHT did not move/scroll/collect')
            self.assertGreater(_ps3_diff(scroll, over), 10000,
                               'PS3 game over screen did not change')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_play.wav'), 1000,
                               'PS3 platform audio is silent')
            self.assertGreater(_wav_last_peak(tmp_dir / 'p8_scroll.wav'), 1000,
                               'PS3 platform scroll audio is silent')

            sprites = built['sprite_showcase']
            sp_idle = probe(sprites, 350, ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = probe(sprites, 350, presses=('RIGHT:0-350', 'B:0-350'),
                             audio_wav=tmp_dir / 'sprites.wav',
                             ppm_path=tmp_dir / 'sprites_input.ppm')
            self.assertGreater(_ps3_nonblack(sp_idle), 300, 'PS3 sprite idle frame is blank')
            self.assertGreater(_ps3_nonblack(sp_input), 300, 'PS3 sprite input frame is blank')
            self.assertGreater(_ps3_diff(sp_idle, sp_input), 100,
                               'PS3 RIGHT/FIRE did not change the gallery')
            self.assertGreater(_wav_last_peak(tmp_dir / 'sprites.wav'), 1000,
                               'PS3 sprite audio is silent')

            battery = built['test_battery']
            b1 = probe(battery, 350, audio_wav=tmp_dir / 'battery.wav',
                       ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = probe(battery, 450, ppm_path=tmp_dir / 'battery_2.ppm')
            self.assertGreater(_ps3_nonblack(b1), 300, 'PS3 battery frame is blank')
            self.assertGreater(_ps3_diff(b1, b2), 200,
                               'PS3 test_battery did not animate')
            self.assertGreater(_wav_last_peak(tmp_dir / 'battery.wav'), 1000,
                               'PS3 battery audio is silent')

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

    def test_coco_boots_when_bios_present(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if _coco_toolchain_paths() is None:
            self.skipTest('CMOC/LWTOOLS CoCo toolchain not installed')
        import run_coco_mame
        mame = run_coco_mame.find_mame()
        if not mame:
            self.skipTest('standalone MAME executable not found for CoCo 3')
        rompath = run_coco_mame.find_coco_rompath()
        if not rompath:
            self.skipTest('legal CoCo 3 BIOS archives (coco3.zip/coco.zip) not present for MAME')
        with tempfile.TemporaryDirectory(prefix='maco-emu-coco-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase3_port(
                    'coco', tmp_dir / f'{tag}.ccc', source_path=source,
                    pcode_bytes=_compile_pcode('coco', tmp_dir, source))

            p8 = built['platform8bitcolor']
            p8_dir = tmp_dir / 'p8'
            result = run_coco_mame.run_scenario(
                p8, p8_dir, seconds=10.0,
                presses=('ENTER:180-186', 'RIGHT:280-540'),
                captures=('title:150-170', 'play:240-260', 'scroll:500-530'),
                wav=True, mame=mame, rompath=rompath,
            )
            title = p8_dir / 'title.ppm'
            play = p8_dir / 'play.ppm'
            scroll = p8_dir / 'scroll.ppm'
            self.assertGreater(result['captures']['title']['nonblack'], 30000,
                               'CoCo title frame is black')
            self.assertGreaterEqual(result['captures']['title']['colors'], 4,
                                    'CoCo title frame is flat')
            self.assertGreater(_pixel_diff(title, play), 500,
                               'CoCo ENTER did not leave the title')
            self.assertGreater(_pixel_diff(play, scroll), 1000,
                               'CoCo RIGHT did not scroll the map')
            self.assertGreater(result['wav']['peak'], 1000, 'CoCo p8 audio is silent')

            sprites = built['sprite_showcase']
            sp_dir = tmp_dir / 'sprite'
            sp = run_coco_mame.run_scenario(
                sprites, sp_dir, seconds=5.0,
                presses=('RIGHT:100-240', 'FIRE:130-240'),
                captures=('idle:90-110', 'input:200-220'),
                wav=True, mame=mame, rompath=rompath,
            )
            self.assertGreater(sp['captures']['idle']['nonblack'], 200,
                               'CoCo sprite idle frame is black')
            self.assertLess(sp['captures']['idle']['nonblack'], 5000,
                            'CoCo sprite idle frame captured before the black backdrop')
            self.assertGreater(sp['captures']['input']['nonblack'], 200,
                               'CoCo sprite frame is black')
            self.assertGreaterEqual(sp['captures']['input']['colors'], 3,
                                    'CoCo sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_dir / 'idle.ppm', sp_dir / 'input.ppm'), 50,
                               'CoCo RIGHT/FIRE did not change the gallery')
            self.assertGreater(sp['wav']['peak'], 1000, 'CoCo sprite audio is silent')

            battery = built['test_battery']
            bat_dir = tmp_dir / 'battery'
            bat = run_coco_mame.run_scenario(
                battery, bat_dir, seconds=6.0,
                captures=('first:100-120', 'second:200-220'),
                wav=True, mame=mame, rompath=rompath,
            )
            self.assertGreater(bat['captures']['first']['nonblack'], 300,
                               'CoCo battery frame is black')
            self.assertGreaterEqual(bat['captures']['first']['colors'], 3,
                                    'CoCo battery frame is flat')
            self.assertGreater(_pixel_diff(bat_dir / 'first.ppm', bat_dir / 'second.ppm'), 20,
                               'CoCo test_battery did not animate')
            self.assertGreater(bat['wav']['peak'], 1000, 'CoCo battery audio is silent')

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
