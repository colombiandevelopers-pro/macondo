#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless libretro emulator probes for Phase 2 ports."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

import emulator_paths  # noqa: E402
import run_playdate_pdx  # noqa: E402
from build_phase2_ports import _v810_toolchain, build_phase2_port  # noqa: E402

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


def _run_libretro_probe(core_name: str, rom_path: Path, frames: int,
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


class Phase2EmulatorTests(unittest.TestCase):
    @unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
    def test_virtual_boy_boots_in_mednafen_vb(self):
        if not emulator_paths.available('mednafen_vb'):
            self.skipTest('mednafen_vb libretro core not installed')
        if _v810_toolchain() is None:
            self.skipTest('LLVM V810 toolchain not installed')
        with tempfile.TemporaryDirectory(prefix='maco-emu-vb-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                vb = build_phase2_port('vb', source,
                                       _compile_pcode('vb', tmp_dir, source),
                                       tmp_dir / f'{tag}.vb')
                built[tag] = vb
                data = vb.read_bytes()
                self.assertGreaterEqual(len(data), 0x2000)
                self.assertEqual(len(data) & (len(data) - 1), 0)

            # platform8bitcolor: title at 120 frames, then START enters the
            # level and holding RIGHT collects the first gem (SCORE 10).
            p8 = built['platform8bitcolor']
            title = _run_libretro_probe('mednafen_vb', p8, 120,
                                        audio_wav=tmp_dir / 'p8_title.wav',
                                        ppm_path=tmp_dir / 'p8_title.ppm')
            nonblack, colors = _pixel_stats(title)
            self.assertGreater(nonblack, 1000, 'Virtual Boy title frame is black')
            self.assertGreaterEqual(colors, 3, 'Virtual Boy title frame is flat')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_title.wav'), 100,
                               'Virtual Boy title audio is silent')
            idle = _run_libretro_probe('mednafen_vb', p8, 550,
                                       presses=('START:150-220',),
                                       ppm_path=tmp_dir / 'p8_idle.ppm')
            play = _run_libretro_probe('mednafen_vb', p8, 550,
                                       presses=('START:150-220', 'RIGHT:300-500'),
                                       audio_wav=tmp_dir / 'p8_play.wav',
                                       ppm_path=tmp_dir / 'p8_play.ppm')
            nonblack, colors = _pixel_stats(play)
            self.assertGreater(nonblack, 1000, 'Virtual Boy play frame is black')
            self.assertGreaterEqual(colors, 3, 'Virtual Boy play frame is flat')
            self.assertGreater(_pixel_diff(idle, play), 200,
                               'Virtual Boy RIGHT input did not move/collect')
            self.assertGreater(_pixel_diff(title, play), 500,
                               'Virtual Boy START did not leave the title')
            self.assertGreater(_wav_peak(tmp_dir / 'p8_play.wav'), 100,
                               'Virtual Boy play audio is silent')

            # sprite_showcase: RIGHT moves the player and FIRE swaps the gem
            # sprite for a star (the sprite sheet gallery is visible).
            sprites = built['sprite_showcase']
            sp_idle = _run_libretro_probe('mednafen_vb', sprites, 300,
                                          ppm_path=tmp_dir / 'sprites_idle.ppm')
            sp_input = _run_libretro_probe('mednafen_vb', sprites, 350,
                                           presses=('RIGHT:100-300', 'B:180-330'),
                                           audio_wav=tmp_dir / 'sprites.wav',
                                           ppm_path=tmp_dir / 'sprites_input.ppm')
            nonblack, colors = _pixel_stats(sp_input)
            self.assertGreater(nonblack, 500, 'Virtual Boy sprite frame is black')
            self.assertGreaterEqual(colors, 3, 'Virtual Boy sprite frame is flat')
            self.assertGreater(_pixel_diff(sp_idle, sp_input), 300,
                               'Virtual Boy RIGHT/B did not change the gallery')
            self.assertGreater(_wav_peak(tmp_dir / 'sprites.wav'), 100,
                               'Virtual Boy sprite audio is silent')

            # test_battery: HUD text, values, player and orb animate between
            # frames while the VSU keeps producing tone audio.
            battery = built['test_battery']
            b1 = _run_libretro_probe('mednafen_vb', battery, 250,
                                     audio_wav=tmp_dir / 'battery.wav',
                                     ppm_path=tmp_dir / 'battery_1.ppm')
            b2 = _run_libretro_probe('mednafen_vb', battery, 350,
                                     ppm_path=tmp_dir / 'battery_2.ppm')
            nonblack, colors = _pixel_stats(b1)
            self.assertGreater(nonblack, 500, 'Virtual Boy battery frame is black')
            self.assertGreaterEqual(colors, 2, 'Virtual Boy battery frame is flat')
            self.assertGreater(_pixel_diff(b1, b2), 50,
                               'Virtual Boy test_battery did not animate')
            self.assertGreater(_wav_peak(tmp_dir / 'battery.wav'), 100,
                               'Virtual Boy battery audio is silent')


    @unittest.skipUnless(COMPILER.is_file(), 'compiler not built')
    def test_playdate_native_examples_in_simulator(self):
        if sys.platform != 'win32':
            self.skipTest('Playdate Simulator automation requires Windows')
        sdk = run_playdate_pdx.find_playdate_sdk()
        simulator = run_playdate_pdx.find_playdate_simulator(sdk)
        if sdk is None or simulator is None:
            self.skipTest('Playdate SDK/Simulator not installed')
        if run_playdate_pdx.find_playdate_host_cc() is None:
            self.skipTest('host C compiler for pdex.dll not available')
        with tempfile.TemporaryDirectory(prefix='maco-emu-pd-', dir=ROOT / 'build') as tmp:
            tmp_dir = Path(tmp)
            built = {}
            for source in EXAMPLES:
                tag = source.parent.name
                built[tag] = build_phase2_port(
                    'playdate', source, _compile_pcode('playdate', tmp_dir, source),
                    tmp_dir / f'{tag}.pdx')
            # platform8bitcolor: 400x240 1-bpp title -> ENTER enters the level ->
            # holding RIGHT scrolls and collects the first gem (SCORE 10).
            result = run_playdate_pdx.run_pdx(
                built['platform8bitcolor'], duration_ms=3700,
                presses=['ENTER:650-820', 'RIGHT:1800-3500'],
                snapshots=['title@400', 'play@1600', 'right@3400'],
                wav_path=tmp_dir / 'p8.wav', snapshot_dir=tmp_dir)
            snapshots = result['snapshots']
            self.assertGreater(snapshots['title']['non_black'], 500)
            self.assertEqual(snapshots['title']['colors'], 2)
            self.assertGreater(snapshots['play']['non_black'], 400)
            masks = result['masks']
            self.assertGreater(run_playdate_pdx.pixel_diff(masks['title'], masks['play']), 300,
                               'Playdate ENTER did not leave the title')
            self.assertGreater(run_playdate_pdx.pixel_diff(masks['play'], masks['right']), 500,
                               'Playdate RIGHT did not move/scroll')
            audio = result['audio']
            self.assertGreater(audio['peak'], 100, 'Playdate title/play audio is silent')
            self.assertGreater(audio['active_ms'], 1000)
            self.assertTrue((tmp_dir / 'p8.wav').is_file())

            # sprite_showcase: title/labels/sprites visible; RIGHT moves sprites
            # and FIRE swaps the gem for a star.
            result = run_playdate_pdx.run_pdx(
                built['sprite_showcase'], duration_ms=2200,
                presses=['RIGHT:700-1700', 'FIRE:900-1500'],
                snapshots=['sprite_idle@450', 'sprite_input@1850'],
                wav_path=tmp_dir / 'sprites.wav', snapshot_dir=tmp_dir)
            snapshots = result['snapshots']
            self.assertGreater(snapshots['sprite_input']['non_black'], 150)
            self.assertEqual(snapshots['sprite_input']['colors'], 2)
            self.assertGreater(run_playdate_pdx.pixel_diff(
                result['masks']['sprite_idle'], result['masks']['sprite_input']), 80,
                'Playdate RIGHT/FIRE did not change sprite_showcase')
            self.assertGreater(result['audio']['peak'], 100,
                               'Playdate sprite audio is silent')
            self.assertTrue((tmp_dir / 'sprites.wav').is_file())

            # test_battery: text, tick/variable HUD, animated sprite and orb plus
            # continuous music/SFX tone output.
            result = run_playdate_pdx.run_pdx(
                built['test_battery'], duration_ms=1700,
                presses=['FIRE:1000-1150'],
                snapshots=['battery_1@600', 'battery_2@1400'],
                wav_path=tmp_dir / 'battery.wav', snapshot_dir=tmp_dir)
            snapshots = result['snapshots']
            self.assertGreater(snapshots['battery_1']['non_black'], 300)
            self.assertEqual(snapshots['battery_1']['colors'], 2)
            self.assertGreater(run_playdate_pdx.pixel_diff(
                result['masks']['battery_1'], result['masks']['battery_2']), 50,
                'Playdate test_battery did not animate')
            self.assertGreater(result['audio']['peak'], 100,
                               'Playdate battery audio is silent')
            self.assertGreater(result['audio']['active_ms'], 800)
            self.assertTrue((tmp_dir / 'battery.wav').is_file())

if __name__ == '__main__':
    unittest.main()
