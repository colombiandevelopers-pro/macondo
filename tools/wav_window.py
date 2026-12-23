# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Peak / RMS / dominant frequency of a WAV window: wav_window.py FILE START_S END_S."""
import math
import struct
import sys
import wave


def analyse(path, start, end):
    with wave.open(path, 'rb') as w:
        rate, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        w.setpos(min(int(start * rate), w.getnframes()))
        frames = w.readframes(max(0, int((end - start) * rate)))
    count = len(frames) // (width * ch)
    samples = struct.unpack('<%dh' % (count * ch), frames[:count * ch * 2])[0::ch]
    if not samples:
        return {'samples': 0}
    peak = max(abs(s) for s in samples)
    rms = math.sqrt(sum(s * s for s in samples) / len(samples))
    crossings = sum(1 for a, b in zip(samples, samples[1:]) if (a < 0) != (b < 0))
    return {'start': start, 'end': end, 'peak': peak, 'rms': round(rms, 1),
            'approx_hz': round(crossings / 2 / (len(samples) / rate), 1)}


if __name__ == '__main__':
    print(analyse(sys.argv[1], float(sys.argv[2]), float(sys.argv[3])))
