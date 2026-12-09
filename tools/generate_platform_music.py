# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Create the small mono PCM loop used by the desktop platform example."""

import wave
from pathlib import Path


SAMPLE_RATE = 8000
NOTE_SECONDS = 0.25
MELODY_MIDI = (60, 64, 67, 72, 67, 64, 62, 60,
               60, 64, 69, 72, 74, 72, 69, 67)
OUTPUT = Path("assets/music/chiptune_theme.wav")


def main():
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    samples = bytearray()
    fade_samples = int(SAMPLE_RATE * 0.008)

    for midi_note in MELODY_MIDI:
        frequency = 440.0 * (2.0 ** ((midi_note - 69) / 12.0))
        note_samples = int(SAMPLE_RATE * NOTE_SECONDS)
        for index in range(note_samples):
            phase = (index * frequency / SAMPLE_RATE) % 1.0
            # Keep enough headroom for a clearly audible chiptune through
            # desktop speakers (the old +/-26 amplitude was very quiet).
            sample = 192 if phase < 0.5 else 64
            fade = min(1.0, index / fade_samples,
                       (note_samples - index - 1) / fade_samples)
            value = 128 + int((sample - 128) * max(0.0, fade))
            samples.append(max(0, min(255, value)))

    with wave.open(str(OUTPUT), "wb") as music:
        music.setnchannels(1)
        music.setsampwidth(1)
        music.setframerate(SAMPLE_RATE)
        music.writeframes(samples)

    print(f"Generated music: {OUTPUT} ({len(samples)} PCM audio bytes)")


if __name__ == "__main__":
    main()
