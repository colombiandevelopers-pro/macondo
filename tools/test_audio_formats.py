# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Compile the audio example for every target and exercise its VM events."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from native_aot import parse_pcode, generate
from pack_rom_resources import find_assets, resolve

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / 'examples/test/audio_formats/main.maco'
COMPILER = ROOT / ('macoc.exe' if os.name == 'nt' else 'macoc')
CC = Path(os.environ.get('MACO_TEST_CC', ROOT / '.toolchain/mingw/mingw64/bin/gcc.exe')) if os.name == 'nt' else Path(os.environ.get('MACO_TEST_CC', '/usr/bin/cc'))
PORTS = ('windows', 'linux', 'macos', 'ps1', 'dreamcast', 'gba', 'genesis', 'snes',
         'saturn', 'n64', 'jaguar', 'neogeo', 'gb', 'nes', 'gbc', 'sms', 'gg', 'pce', 'sg1000', 'coleco',
         'msx', 'atari8', 'atari5200', 'lynx', 'c64', 'wswan')
COMPRESSED = {'windows', 'linux', 'macos', 'ps1', 'dreamcast'}
WAV = {'snes', 'saturn', 'n64', 'neogeo'}


@unittest.skipUnless(COMPILER.is_file(), 'build macoc first')
class AudioFormatsTests(unittest.TestCase):
    def run_checked(self, *args):
        result = subprocess.run([str(x) for x in args], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def test_target_assets_match_pcode_and_exist(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build', prefix='audio-formats-') as name:
            out = Path(name)/'game.pcode'
            for port in PORTS:
                with self.subTest(port=port):
                    self.run_checked(COMPILER, '--port', port, GAME, out)
                    program = parse_pcode(out.read_bytes())
                    found = find_assets(GAME, port)
                    suffixes = [Path(path).suffix for _, _, path in found]
                    self.assertEqual(suffixes, ['.ogg', '.mp3', '.ogg', '.mp3'] if port in COMPRESSED else
                                     ['.wav', '.wav'] if port in WAV else ['.m8t', '.m8t'])
                    self.assertEqual([(ident, 6 if kind == 'music' else 2, path) for kind, ident, path in found], program.assets)
                    for _, _, path in found: self.assertTrue(resolve(GAME, path).is_file())
                    if port in ('ps1', 'dreamcast'):
                        code, _, _ = generate(out.read_bytes(), port, {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'background'}, 80)
                        self.assertIn('maco_play_music', code)

    def test_console_converters_produce_all_four_samples(self):
        from unittest.mock import patch
        from audio_decode import ffmpeg_executable
        from make_console_audio import compile_audio
        import make_ps1_audio_header
        try:
            ffmpeg = ffmpeg_executable()
        except ValueError as exc:
            self.skipTest(str(exc))
        import shutil
        if not (Path(ffmpeg).is_file() or shutil.which(ffmpeg)):
            self.skipTest('configure FFmpeg to test console conversion')
        with tempfile.TemporaryDirectory(dir=ROOT/'build', prefix='audio-formats-build-') as name:
            root = Path(name)
            with patch('sys.argv', ['make_ps1_audio_header.py', str(GAME), str(root/'game_ps1_audio.h')]):
                make_ps1_audio_header.main()
            self.assertIn('MACONDO_PS1_AUDIO_COUNT 4', (root/'game_ps1_audio.h').read_text())
            self.assertTrue(any((root/'ps1_audio.dat').read_bytes()))
            declarations = [(ident, 6 if kind == 'music' else 2, resolve(GAME, path))
                            for kind, ident, path in find_assets(GAME, 'dreamcast')]
            unsupported, size = compile_audio(declarations, root, 'dreamcast', ROOT/'src/ports/common/audio.h')
            self.assertEqual(unsupported, [])
            self.assertEqual((root/'disc/ASSETS/AUDIO.BIN').stat().st_size, size)
            self.assertTrue(any((root/'disc/ASSETS/AUDIO.BIN').read_bytes()))
            self.assertIn('#define CONSOLE_PCM_COUNT 4', (root/'game_console_audio.h').read_text())
            if CC.is_file():
                # Run the real Dreamcast PCM disk loader/mixer for each
                # converted OGG/MP3 music and effect, without a console SDK.
                runner = root/('mixer.exe' if os.name == 'nt' else 'mixer')
                self.run_checked(CC, '-O2', '-std=c99', '-DMACONDO_TARGET_PORT=7',
                                 '-DMACONDO_CONSOLE_PCM', '-I'+str(root), '-I'+str(ROOT),
                                 ROOT/'tools/test_audio_formats_mixer.c', '-o', runner)
                self.run_checked(runner, root/'disc/ASSETS/AUDIO.BIN')

    @unittest.skipUnless(CC.is_file(), 'set MACO_TEST_CC to run the headless VM')
    def test_automatic_music_and_effect_sequence(self):
        with tempfile.TemporaryDirectory(dir=ROOT/'build', prefix='audio-formats-vm-') as name:
            root = Path(name)
            runner = root/('runner.exe' if os.name == 'nt' else 'runner')
            self.run_checked(CC, '-std=c99', ROOT/'tools/test_audio_formats_runner.c', ROOT/'src/vm/vm.c', '-o', runner)
            for port in PORTS:
                with self.subTest(port=port):
                    out = root/'game.pcode'
                    self.run_checked(COMPILER, '--port', port, GAME, out)
                    self.run_checked(runner, out, 'compressed' if port in COMPRESSED else 'fallback')


if __name__ == '__main__':
    unittest.main()
