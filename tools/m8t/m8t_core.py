# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Shared helpers for Macondo ``.m8t`` chiptune tone files.

The ``.m8t`` format is deliberately tiny: one ``frequency_hz frames`` pair per
line, where ``frames`` is measured at 60 Hz.  This module centralises parsing,
validation, note-name conversion and the small square-wave synthesiser used by
the converter and the preview player.
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

MIN_FREQUENCY = 64
MAX_FREQUENCY = 2000
MAX_NOTES = 255
MAX_FRAMES_PER_NOTE = 255
SAMPLE_RATE = 22050

NOTE_OFFSETS = {
    "C": 0,
    "C#": 1,
    "DB": 1,
    "D": 2,
    "D#": 3,
    "EB": 3,
    "E": 4,
    "FB": 4,
    "E#": 5,
    "F": 5,
    "F#": 6,
    "GB": 6,
    "G": 7,
    "G#": 8,
    "AB": 8,
    "A": 9,
    "A#": 10,
    "BB": 10,
    "B": 11,
    "CB": 11,
    "B#": 12,
}


def midi_to_hz(note: int) -> int:
    """Return the rounded frequency for a MIDI note number."""
    return int(round(440.0 * (2.0 ** ((note - 69) / 12.0))))


def note_to_midi(name: str) -> int | None:
    """Convert a tracker note name (``C-4``, ``C#4``, ``A4``, ``Stop``).

    Returns ``None`` for rests and note cuts.  Both ``C-4`` and ``C4`` spellings
    are accepted because FamiTracker, FamiStudio and hUGETracker differ.
    """
    text = name.strip().upper()
    if not text or text in {"...", "---", "STOP", "REST", "OFF", "==="}:
        return None
    text = text.replace(" ", "")
    if len(text) < 2:
        return None
    letter = text[0]
    if letter not in "ABCDEFG":
        return None
    index = 1
    accidental = ""
    if index < len(text) and text[index] in "#B":
        accidental = text[index]
        index += 1
    if index < len(text) and text[index] == "-":
        index += 1
    if index >= len(text) or not text[index].isdigit():
        return None
    octave = int(text[index:])
    key = letter + accidental
    if key not in NOTE_OFFSETS:
        return None
    return 12 * (octave + 1) + NOTE_OFFSETS[key]


def fold_frequency(frequency: int) -> int:
    """Fold a frequency by octaves until it fits the ``.m8t`` range."""
    if frequency <= 0:
        return 0
    value = int(frequency)
    while value > MAX_FREQUENCY and value > MIN_FREQUENCY:
        value = (value + 1) // 2
    while value < MIN_FREQUENCY:
        value *= 2
    return max(MIN_FREQUENCY, min(MAX_FREQUENCY, value))


def validate_note(frequency: int, frames: int) -> None:
    if frequency not in (0,) and not (MIN_FREQUENCY <= frequency <= MAX_FREQUENCY):
        raise ValueError(
            f"frequency {frequency} outside {MIN_FREQUENCY}..{MAX_FREQUENCY} Hz"
        )
    if not (1 <= frames <= MAX_FRAMES_PER_NOTE):
        raise ValueError(f"duration {frames} outside 1..{MAX_FRAMES_PER_NOTE} frames")


def parse_m8t(text: str) -> list[tuple[int, int]]:
    """Parse ``.m8t`` text into ``(frequency, frames)`` tuples."""
    notes: list[tuple[int, int]] = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) != 2:
            raise ValueError(f"line {number}: expected 'frequency frames'")
        try:
            frequency, frames = int(parts[0]), int(parts[1])
        except ValueError as error:
            raise ValueError(f"line {number}: {error}") from error
        validate_note(frequency, frames)
        notes.append((frequency, frames))
        if len(notes) > MAX_NOTES:
            raise ValueError(f"more than {MAX_NOTES} notes")
    if not notes:
        raise ValueError("empty .m8t file")
    return notes


def parse_m8t_file(path: str | Path) -> list[tuple[int, int]]:
    return parse_m8t(Path(path).read_text(encoding="ascii"))


def format_m8t(
    notes: list[tuple[int, int]],
    header: str | None = None,
    source: str | None = None,
) -> str:
    """Serialise notes to canonical ASCII ``.m8t`` text."""
    if not notes:
        raise ValueError("refusing to write an empty .m8t file")
    if len(notes) > MAX_NOTES:
        raise ValueError(f"more than {MAX_NOTES} notes")
    lines: list[str] = []
    if header:
        for line in header.replace("\r", "\n").split("\n"):
            lines.append(f"# {line}".rstrip())
    if source:
        lines.append(f"# source: {source}".rstrip())
    for frequency, frames in notes:
        validate_note(int(frequency), int(frames))
        lines.append(f"{int(frequency)} {int(frames)}")
    return "\n".join(lines) + "\n"


def total_frames(notes: list[tuple[int, int]]) -> int:
    return sum(frames for _, frames in notes)


def total_seconds(notes: list[tuple[int, int]]) -> float:
    return total_frames(notes) / 60.0


def compress_notes(notes: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Merge adjacent equal tones without exceeding the per-note frame limit."""
    result: list[list[int]] = []
    for frequency, frames in notes:
        if frames <= 0:
            continue
        if (result and result[-1][0] == frequency
                and result[-1][1] + frames <= MAX_FRAMES_PER_NOTE):
            result[-1][1] += frames
        else:
            result.append([frequency, frames])
    return [(frequency, frames) for frequency, frames in result]


def limit_notes(
    notes: list[tuple[int, int]],
    max_notes: int = MAX_NOTES,
    max_seconds: float | None = None,
) -> list[tuple[int, int]]:
    """Trim a converted song to the small-console note/time budget."""
    output: list[tuple[int, int]] = []
    frames = 0
    frame_limit = int(max_seconds * 60) if max_seconds else None
    for frequency, duration in notes:
        if len(output) >= max_notes:
            break
        if frame_limit is not None and frames + duration > frame_limit:
            remaining = frame_limit - frames
            if remaining > 0 and len(output) < max_notes:
                output.append((frequency, remaining))
            break
        output.append((frequency, duration))
        frames += duration
    while output and output[-1][0] == 0:
        output.pop()
    return output


def synthesize_wav(
    notes: list[tuple[int, int]],
    path: str | Path | None = None,
    sample_rate: int = SAMPLE_RATE,
    volume: int = 6500,
) -> bytes:
    """Render a square-wave PCM WAV and optionally write it to ``path``.

    The synthesiser mirrors ``src/hal/m8t_wave.h``: a 25% duty square wave with
    a short fade at both edges to avoid clicks.  The returned bytes are a
    complete RIFF/WAVE file, so callers can also feed them to an in-memory
    audio API.
    """
    if not notes:
        raise ValueError("cannot synthesise empty notes")
    total = total_frames(notes)
    samples = (total * sample_rate) // 60
    pcm = bytearray()
    sample_position = 0
    elapsed = 0
    for frequency, frames in notes:
        begin = sample_position
        elapsed += frames
        end = (elapsed * sample_rate) // 60
        phase = 0
        while sample_position < end:
            value = 0
            if frequency:
                phase += frequency
                if phase >= sample_rate:
                    phase -= sample_rate
                value = volume if phase < sample_rate // 4 else -volume
                edge = sample_position - begin
                remaining = end - sample_position
                if remaining < edge:
                    edge = remaining
                if edge < 110:
                    value = (value * edge) // 110
            pcm += struct.pack("<h", int(value))
            sample_position += 1
    payload = bytes(pcm)
    buffer = bytearray()
    buffer += b"RIFF"
    buffer += struct.pack("<I", 36 + len(payload))
    buffer += b"WAVEfmt "
    buffer += struct.pack("<IHHIIHH", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16)
    buffer += b"data"
    buffer += struct.pack("<I", len(payload))
    buffer += payload
    if path is not None:
        Path(path).write_bytes(bytes(buffer))
    return bytes(buffer)


def write_wav(notes: list[tuple[int, int]], path: str | Path, **kwargs) -> None:
    synthesize_wav(notes, path, **kwargs)


def describe_notes(notes: list[tuple[int, int]]) -> str:
    seconds = total_seconds(notes)
    tonal = [frequency for frequency, _ in notes if frequency]
    low = min(tonal) if tonal else 0
    high = max(tonal) if tonal else 0
    return (
        f"{len(notes)} events, {total_frames(notes)} frames "
        f"({seconds:.2f}s), {low}..{high} Hz"
    )
