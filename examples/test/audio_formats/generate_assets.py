#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Regenerate the original synthetic audio used by the format test.

The PCM masters are synthesized locally; FFmpeg creates OGG and MP3 copies.
Run explicitly from the project root: python examples/test/audio_formats/generate_assets.py
This overwrites only the example's generated files under assets/.
"""
import math
import struct
import subprocess
import sys
import wave
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / 'tools'))
from audio_decode import ffmpeg_executable

RATE = 16000


def wave_file(path, duration, frequencies):
    frames = []
    for i in range(int(RATE * duration)):
        t = i / RATE
        note = min(len(frequencies) - 1, int(t / duration * len(frequencies)))
        local = t - note * duration / len(frequencies)
        remain = (note + 1) * duration / len(frequencies) - t
        envelope = min(1.0, local * 80, remain * 30)
        sample = int(11000 * max(0, envelope) * math.sin(2 * math.pi * frequencies[note] * t))
        frames.append(struct.pack('<h', sample))
    with wave.open(str(path), 'wb') as sound:
        sound.setparams((1, 2, RATE, 0, 'NONE', 'not compressed'))
        sound.writeframes(b''.join(frames))


def main():
    assets = HERE / 'assets'
    assets.mkdir(parents=True, exist_ok=True)
    wave_file(assets / 'music.wav', 1.5, (440, 554.37, 659.25, 880))
    wave_file(assets / 'effect.wav', 0.3, (880, 660, 440))
    (assets / 'music.m8t').write_text('440 22\n554 23\n659 22\n880 23\n', encoding='ascii')
    (assets / 'effect.m8t').write_text('880 6\n660 6\n440 6\n', encoding='ascii')
    ffmpeg = ffmpeg_executable()
    for stem in ('music', 'effect'):
        for extension, options in (('ogg', ['-c:a', 'libvorbis', '-q:a', '5']),
                                   ('mp3', ['-c:a', 'libmp3lame', '-b:a', '96k'])):
            subprocess.run([ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                            '-i', str(assets / f'{stem}.wav'), *options,
                            str(assets / f'{stem}.{extension}')], check=True)
    print(f'Generated WAV, OGG, MP3 and M8T assets in {assets}')


if __name__ == '__main__':
    main()
