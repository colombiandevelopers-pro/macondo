# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Host conversion regressions; use configured FFmpeg, PATH or MACONDO_FFMPEG."""
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from audio_decode import ffmpeg_executable, pcm_source
from make_console_audio import compile_audio
import make_ps1_audio_header

ROOT = Path(__file__).resolve().parents[1]
try:
    FFMPEG = ffmpeg_executable()
    FFMPEG = shutil.which(FFMPEG) or (FFMPEG if Path(FFMPEG).is_file() else None)
except ValueError:
    FFMPEG = None


class AudioConversionTests(unittest.TestCase):
    def test_ffmpeg_config_host_override_and_environment(self):
        import sys
        from build_port import host_name
        with tempfile.TemporaryDirectory(prefix='maco config ') as name:
            root = Path(name)
            tool = root / ('ffmpeg.exe' if os.name == 'nt' else 'ffmpeg')
            shutil.copyfile(sys.executable, tool)
            if os.name != 'nt': tool.chmod(0o755)
            config = root / 'maco.config'
            config.write_text('[common]\nffmpeg = missing\n[' + host_name() + ']\nffmpeg = ' + tool.name + '\n')
            # Bare names search PATH; relative paths with a slash use the config root.
            config.write_text(config.read_text().replace('ffmpeg = ' + tool.name, 'ffmpeg = ./' + tool.name))
            with patch.dict(os.environ, {'MACO_BUILD_CONFIG': str(config), 'MACONDO_FFMPEG': ''}):
                self.assertEqual(Path(ffmpeg_executable()), tool.resolve())
                with patch.dict(os.environ, {'MACONDO_FFMPEG': 'explicit-override'}):
                    self.assertEqual(ffmpeg_executable(), 'explicit-override')
            config.write_text('[common]\nffmpeg = ./not-present\n')
            with patch.dict(os.environ, {'MACO_BUILD_CONFIG': str(config), 'MACONDO_FFMPEG': ''}):
                with self.assertRaisesRegex(ValueError, 'ffmpeg.*maco.config'):
                    ffmpeg_executable()

    def test_missing_ffmpeg_is_reported(self):
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / 'track.ogg'
            source.write_bytes(b'not an audio file')
            with patch.dict(os.environ, {'MACONDO_FFMPEG': str(Path(name) / 'not-found-ffmpeg')}):
                with self.assertRaisesRegex(ValueError, 'FFmpeg is required'):
                    with pcm_source(source, 'ps1'):
                        pass

    @unittest.skipUnless(FFMPEG and Path(FFMPEG).is_file(), 'set MACONDO_FFMPEG or install FFmpeg')
    def test_invalid_compressed_audio_fails_without_modifying_source(self):
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / 'bad.mp3'
            source.write_bytes(b'not audio')
            with patch.dict(os.environ, {'MACONDO_FFMPEG': FFMPEG}):
                with self.assertRaisesRegex(ValueError, 'could not decode'):
                    with pcm_source(source, 'dreamcast'):
                        pass
            self.assertEqual(source.read_bytes(), b'not audio')

    def test_wav_does_not_require_ffmpeg(self):
        with tempfile.TemporaryDirectory() as name:
            source = Path(name) / 'track.wav'
            source.write_bytes(b'original')
            with patch.dict(os.environ, {'MACONDO_FFMPEG': str(Path(name) / 'not-found-ffmpeg')}):
                with pcm_source(source, 'ps1') as converted:
                    self.assertEqual(converted, source)
                    self.assertEqual(converted.read_bytes(), b'original')

    @unittest.skipUnless(FFMPEG and Path(FFMPEG).is_file(), 'set MACONDO_FFMPEG or install FFmpeg')
    def test_compressed_inputs_generate_ps1_and_dreamcast_audio(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'build', prefix='audio-test-') as name:
            root = Path(name)
            wav = root / 'source.wav'
            with wave.open(str(wav), 'wb') as out:
                out.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                out.writeframes(b''.join(struct.pack('<hh', (i % 200 - 100) * 100, (i % 200 - 100) * 100) for i in range(4800)))
            for ext, codec in (('.ogg', 'libvorbis'), ('.mp3', 'libmp3lame')):
                source = root / ('audio' + ext)
                result = subprocess.run([FFMPEG, '-nostdin', '-v', 'error', '-y', '-i', str(wav), '-c:a', codec, str(source)], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                # Check the shipped Windows Raylib actually has these decoders,
                # independent of audio-device availability.
                raylib = ROOT / 'raylib.dll'
                if os.name == 'nt' and raylib.is_file():
                    import ctypes
                    class Wave(ctypes.Structure):
                        _fields_ = [('frameCount', ctypes.c_uint), ('sampleRate', ctypes.c_uint),
                                    ('sampleSize', ctypes.c_uint), ('channels', ctypes.c_uint), ('data', ctypes.c_void_p)]
                    dll = ctypes.CDLL(str(raylib))
                    dll.LoadWaveFromMemory.argtypes = [ctypes.c_char_p, ctypes.c_void_p, ctypes.c_int]
                    dll.LoadWaveFromMemory.restype = Wave
                    dll.UnloadWave.argtypes = [Wave]
                    data = source.read_bytes()
                    buffer = ctypes.create_string_buffer(data)
                    decoded = dll.LoadWaveFromMemory(ext.encode(), buffer, len(data))
                    self.assertTrue(decoded.data, ext)
                    self.assertGreater(decoded.frameCount, 0)
                    dll.UnloadWave(decoded)
                with patch.dict(os.environ, {'MACONDO_FFMPEG': FFMPEG}):
                    with pcm_source(source, 'ps1') as converted:
                        self.assertEqual(make_ps1_audio_header.read_wav(converted)[0], 44100)
                        temporary = converted
                    self.assertFalse(temporary.exists())
                    game = root / 'game.maco'
                    game.write_text(f'ASSET sound 1 "{source.name}";\nWORLD {{}}\n')
                    with patch('sys.argv', ['make_ps1_audio_header.py', str(game), str(root / 'audio.h')]):
                        make_ps1_audio_header.main()
                    self.assertIn('MACONDO_PS1_AUDIO_COUNT 1', (root / 'audio.h').read_text())
                    unsupported, size = compile_audio([(1, 2, source)], root, 'dreamcast', ROOT / 'src/ports/common/audio.h')
                    self.assertEqual(unsupported, [])
                    self.assertGreater(size, 0)
                    self.assertEqual((root / 'disc/ASSETS/AUDIO.BIN').stat().st_size, size)


if __name__ == '__main__':
    unittest.main()
