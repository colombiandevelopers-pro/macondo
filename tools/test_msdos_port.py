# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""End-to-end checks for the native MS-DOS (DJGPP + Allegro 4) port."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
SOURCE = ROOT / 'examples/beginner/platform8bitcolor/main.maco'
DJGPP_CC = emulator_paths.config_path('djgpp', default='.toolchain/djgpp/djgpp') / 'bin' / ('i586-pc-msdosdjgpp-gcc' + ('.exe' if os.name == 'nt' else ''))
ALLEGRO_LIB = emulator_paths.config_path('allegro4', default='.toolchain/allegro4/DOSlegro-main') / 'lib/liballeg.a'


def compile_msdos(port, output):
    result = subprocess.run([str(COMPILER), '--port', port, str(SOURCE), str(output)],
                            cwd=ROOT, capture_output=True, text=True, errors='replace')
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    return output.read_bytes()


class MsdosPortTests(unittest.TestCase):
    def setUp(self):
        if not COMPILER.is_file():
            self.skipTest('compiler not built')
        if not DJGPP_CC.is_file() or not ALLEGRO_LIB.is_file():
            self.skipTest('DJGPP or Allegro 4 toolchain not installed')
        self.temp = Path(tempfile.mkdtemp(prefix='maco-msdos-'))

    def tearDown(self):
        shutil.rmtree(self.temp, ignore_errors=True)

    def test_msdos_executable_and_optimizations(self):
        from console_binary import validate_native_console_artifact
        exe_path = self.temp / 'PLAT8.EXE'
        data = compile_msdos('msdos', exe_path)
        self.assertTrue(data.startswith(b'MZ'))
        validate_native_console_artifact(data, 'msdos')
        cfg = (ROOT / 'build/exports/msdos-native/maco_config.h').read_text(encoding='ascii')
        self.assertIn('#define MACO_ENABLE_ARRAYS 0', cfg)
        self.assertIn('#define MACO_ENABLE_MATH 0', cfg)
        self.assertIn('#define MACO_ENABLE_SCRIPT_MAP 0', cfg)
        self.assertIn('#define MACO_ENABLE_BACKGROUND 1', cfg)
        self.assertIn('#define MACONDO_ARRAY_CELLS 1', cfg)

    def test_dos_alias_builds_executable(self):
        from console_binary import validate_native_console_artifact
        data = compile_msdos('dos', self.temp / 'GAME.EXE')
        self.assertTrue(data.startswith(b'MZ'))
        validate_native_console_artifact(data, 'msdos')

    def test_dosbox_pure_boots_renders_and_plays_audio(self):
        import emulator_paths
        import wave
        core = emulator_paths.core_path('dosbox_pure')
        if not core.is_file():
            self.skipTest('dosbox_pure libretro core not installed')
        runner = ROOT / 'tools/run_libretro_frame.py'
        exe_path = self.temp / 'PLAT8.EXE'
        compile_msdos('msdos', exe_path)
        title_ppm = self.temp / 'title.ppm'
        title_wav = self.temp / 'title.wav'
        subprocess.run(
            [sys.executable, str(runner), str(core), str(exe_path), str(title_ppm),
             '--frames', '300', '--audio-wav', str(title_wav)],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        title_data = title_ppm.read_bytes()
        header, _, pixels = title_data.partition(b'\n255\n')
        w, h = map(int, header.split()[1:3])
        self.assertEqual((w, h), (320, 240))
        nonblack = sum(1 for i in range(0, len(pixels), 3) if pixels[i:i + 3] != b'\0\0\0')
        self.assertGreater(nonblack, 50000)
        with wave.open(str(title_wav), 'rb') as wav:
            frames = wav.readframes(wav.getnframes())
            self.assertTrue(any(frames))

        play_ppm = self.temp / 'play.ppm'
        subprocess.run(
            [sys.executable, str(runner), str(core), str(exe_path), str(play_ppm),
             '--frames', '360', '--press', 'START:180-210', '--press', 'RIGHT:240-320'],
            cwd=ROOT, check=True, capture_output=True, text=True,
        )
        self.assertNotEqual(title_data, play_ppm.read_bytes())
