#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate PCM WAV companions to the original example .m8t tone scores.
No external decoder is needed. Keeps the original tones for low-resource ports.
"""
import argparse
import math
import struct
import wave
from pathlib import Path


def render(source, output=None, rate=16000):
    output = Path(output) if output else Path(source).with_suffix('.wav')
    samples = []
    phase = 0.0
    for line in Path(source).read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        frequency, frames = map(int, line.split())
        if frequency < 0 or frequency > 4000 or not 1 <= frames <= 255:
            raise ValueError(f'Invalid tone: {source}: {line}')
        count = round(frames * rate / 60)
        attack = min(count // 2, max(1, rate // 200))
        for n in range(count):
            envelope = min(1.0, n / attack, (count - 1 - n) / attack)
            # A soft square-like waveform, less abrasive than a raw square.
            value = (math.sin(phase) + math.sin(phase * 3) / 5) if frequency else 0
            samples.append(round(value * 5500 * envelope))
            phase = (phase + frequency * 2 * math.pi / rate) % (2 * math.pi)
    output.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output), 'wb') as sound:
        sound.setnchannels(1); sound.setsampwidth(2); sound.setframerate(rate)
        sound.writeframes(struct.pack('<' + 'h' * len(samples), *samples))
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', type=Path, nargs='*')
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    sources = args.sources or [root / 'examples/platform8bit/assets/theme.m8t', root / 'examples/platform8bit/assets/gem.m8t',
                              root / 'examples/native_8bit_game/music.m8t', root / 'examples/native_8bit_game/hit.m8t']
    for source in sources:
        print(render(source))


if __name__ == '__main__':
    main()
