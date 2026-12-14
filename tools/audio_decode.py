# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Decode compressed source audio on the build host, never on the console.

FFmpeg is optional for WAV-only projects. MACONDO_FFMPEG overrides the host's
ffmpeg setting in maco.config; absent either, FFmpeg is searched on PATH. The
temporary WAV is removed on success and failure; sources are never modified.
"""
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import tempfile
import wave


def ffmpeg_executable():
    """Resolve on the build host, lazily so WAV-only projects need no FFmpeg."""
    override = os.environ.get('MACONDO_FFMPEG', '').strip()
    if override:
        return override
    from build_port import BuildError, Config
    config_file = os.environ.get('MACO_BUILD_CONFIG') or Path(__file__).resolve().parent.parent / 'maco.config'
    config = Config(config_file)
    if config.value('ffmpeg'):
        try:
            return config.tool('ffmpeg', '', 'FFmpeg')
        except BuildError as exc:
            raise ValueError(str(exc)) from exc
    return 'ffmpeg'


HOST_DECODE_PORTS = {
    'ps1', 'dreamcast', 'msdos', 'portmaster', 'wasm', 'gamecube', 'wii',
    'nds', '3ds', 'switch', 'ps2', 'psp', 'xbox', 'android',
}


@contextmanager
def pcm_source(path, port):
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix != '.wav' and (port not in HOST_DECODE_PORTS or suffix not in ('.ogg', '.mp3')):
        raise ValueError(f'{port} audio requires PCM WAV' +
                         (' or OGG/MP3' if port in HOST_DECODE_PORTS else '') + f': {path}')
    if not path.is_file():
        raise ValueError(f'Audio source does not exist: {path}')
    if suffix == '.wav':
        yield path
        return
    ffmpeg = ffmpeg_executable()
    with tempfile.TemporaryDirectory(prefix='macondo-audio-') as folder:
        output = Path(folder) / 'decoded.wav'
        command = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                   '-i', str(path), '-map', '0:a:0', '-vn', '-c:a', 'pcm_s16le']
        command.append(str(output))
        def run(args):
            try:
                result = subprocess.run(args, capture_output=True, text=True, check=False)
            except FileNotFoundError as exc:
                raise ValueError('FFmpeg is required to convert OGG/MP3 for ' + port +
                                 '; configure ffmpeg in maco.config, set MACONDO_FFMPEG or install it on PATH') from exc
            except OSError as exc:
                raise ValueError(f'Could not start FFmpeg {ffmpeg}: {exc}') from exc
            if result.returncode:
                raise ValueError(f'FFmpeg could not decode {path}: {result.stderr.strip()}')
        run(command)
        # Preserve the source rate whenever the destination supports it. Only
        # resample compressed inputs exceeding the hardware driver's ceiling.
        with wave.open(str(output), 'rb') as decoded:
            rate = decoded.getframerate()
        maximum = 44100 if port == 'ps1' else 48000
        if rate > maximum:
            adjusted = Path(folder) / 'resampled.wav'
            run([ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                 '-i', str(output), '-c:a', 'pcm_s16le', '-ar', str(maximum), str(adjusted)])
            output = adjusted
        yield output
