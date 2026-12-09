#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate silent WAV fixtures used by test_ps1_audio_demand.maco."""
import wave
from pathlib import Path

root = Path(__file__).resolve().parent.parent
output = root / 'build' / 'exports' / 'ps1'
output.mkdir(parents=True, exist_ok=True)
for i in range(1, 4):
    with wave.open(str(output / f'demand-audio-{i}.wav'), 'wb') as wav:
        wav.setnchannels(1)
        wav.setsampwidth(1)
        wav.setframerate(8000)
        wav.writeframes(bytes([128]) * 320000)
