#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Summarise a (square-wave) WAV recording: RMS and dominant frequency per window."""
import struct
import sys
import wave


def analyse(path, window=0.1):
    with wave.open(str(path), 'rb') as w:
        rate, channels, width, frames = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        raw = w.readframes(frames)
    if width != 2:
        raise ValueError('16-bit WAV expected')
    samples = struct.unpack('<' + 'h' * (len(raw) // 2), raw)[::channels]
    step = int(rate * window)
    out = []
    for start in range(0, len(samples) - step, step):
        chunk = samples[start:start + step]
        mean = sum(chunk) / len(chunk)
        rms = (sum((s - mean) ** 2 for s in chunk) / len(chunk)) ** 0.5
        crossings = sum(1 for a, b in zip(chunk, chunk[1:]) if (a - mean) < 0 <= (b - mean))
        out.append((start / rate, rms, crossings / window))
    return rate, len(samples) / rate, out


if __name__ == '__main__':
    rate, seconds, rows = analyse(sys.argv[1])
    print(f'{rate} Hz, {seconds:.2f} s')
    for t, rms, freq in rows:
        print(f'{t:6.2f}s rms {rms:8.1f} freq {freq:7.1f} Hz')
