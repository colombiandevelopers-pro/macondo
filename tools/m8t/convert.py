# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert chiptune projects from common trackers to Macondo ``.m8t`` tones.

Supported inputs
----------------
* FamiTracker text export (``File > Export text...``) for ``.txt`` files.
* FamiStudio text export (``File > Export > FamiStudio Text``).
* hUGETracker ``.uge`` project files (format versions 1 to 6).

Each source can contain several channels.  ``.m8t`` is monophonic, so the
converter selects one channel (by default the melodic channel with the most
notes) and writes a short, hardware-friendly tone list.

Examples
--------
    python tools/m8t/convert.py song.txt assets/music/chiptune/song.m8t
    python tools/m8t/convert.py song.uge out.m8t --channel "Pulse 1"
    python tools/m8t/convert.py song.txt out.m8t --max-seconds 8 --transpose 12
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from m8t_core import (  # noqa: E402
    MAX_FRAMES_PER_NOTE,
    MAX_NOTES,
    compress_notes,
    fold_frequency,
    format_m8t,
    limit_notes,
    midi_to_hz,
    note_to_midi,
    total_seconds,
)


class ConversionError(ValueError):
    """Raised when a source file cannot be understood."""


@dataclass
class Event:
    start: float
    duration: float
    midi: int | None


@dataclass
class Channel:
    name: str
    events: list[Event] = field(default_factory=list)
    melodic: bool = True

    def note_count(self) -> int:
        return sum(1 for event in self.events if event.midi is not None)


@dataclass
class Track:
    name: str = "Track"
    pattern_length: int = 64
    speed: int = 6
    tempo: int = 150
    patterns: dict[int, dict[int, list[int | None]]] = field(default_factory=dict)
    orders: list[tuple[int, list[int]]] = field(default_factory=list)
    channels: list[str] = field(default_factory=list)

    def row_frames(self) -> float:
        if self.speed <= 0 or self.tempo <= 0:
            return 6.0
        return max(1.0, self.speed * 150.0 / self.tempo)


# ---------------------------------------------------------------------------
# FamiTracker text export


def _ft_note(token: str) -> int | None:
    text = token.strip().upper()
    if not text or text in {"...", ".", "---", "==="}:
        return None
    return note_to_midi(text)


def parse_famitracker(text: str) -> list[Track]:
    tracks: list[Track] = []
    current: Track | None = None
    pattern_id: int | None = None
    saw_command = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.lower().startswith("end of export"):
            continue
        command, _, rest = line.partition(" ")
        command = command.upper()
        if command == "TRACK":
            fields = rest.strip()
            match = re.match(r'(\d+)\s+(\d+)\s+(\d+)\s*(?:"(.*)")?', fields)
            if not match:
                continue
            current = Track(
                name=match.group(4) or f"Track {len(tracks)}",
                pattern_length=max(1, int(match.group(1))),
                speed=int(match.group(2)),
                tempo=int(match.group(3)),
            )
            tracks.append(current)
            pattern_id = None
            saw_command = True
        elif command == "ORDER" and current is not None:
            frame_text, _, list_text = rest.partition(":")
            try:
                frame = int(frame_text.strip(), 16)
                patterns = [int(value, 16) for value in list_text.split()]
            except ValueError:
                continue
            current.orders.append((frame, patterns))
            saw_command = True
        elif command == "PATTERN" and current is not None:
            try:
                pattern_id = int(rest.strip(), 16)
            except ValueError:
                pattern_id = None
            if pattern_id is not None:
                current.patterns.setdefault(pattern_id, {})
            saw_command = True
        elif command == "ROW" and current is not None and pattern_id is not None:
            row_text, _, data = rest.partition(":")
            try:
                row = int(row_text.strip(), 16)
            except ValueError:
                continue
            cells = data.split(":")
            rows = current.patterns.setdefault(pattern_id, {})
            for channel, cell in enumerate(cells):
                tokens = cell.split()
                if not tokens:
                    continue
                token = tokens[0].strip().upper()
                value = -1 if token in {"===", "---"} else _ft_note(token)
                rows.setdefault(row, [None] * 16)
                while len(rows[row]) <= channel:
                    rows[row].append(None)
                rows[row][channel] = value
            saw_command = True
    if not tracks or not saw_command:
        raise ConversionError("not a FamiTracker text export")
    # FamiTracker defaults to five channels in text exports.
    for track in tracks:
        order_width = max((len(item[1]) for item in track.orders), default=5)
        track.channels = ["Pulse 1", "Pulse 2", "Triangle", "Noise", "DPCM"][:order_width]
    return tracks


def _track_channels(track: Track) -> list[Channel]:
    channels = [Channel(name) for name in track.channels]
    for channel in channels:
        channel.melodic = "noise" not in channel.name.lower() and "dpcm" not in channel.name.lower()
    row_frames = track.row_frames()
    for channel_index, channel in enumerate(channels):
        sequences = []
        for frame, patterns in sorted(track.orders):
            if channel_index >= len(patterns):
                continue
            pattern_id = patterns[channel_index]
            pattern = track.patterns.get(pattern_id)
            if pattern:
                sequences.append((frame, pattern))
        if not sequences:
            continue
        # Empty frames still advance time.
        first_frame = sequences[0][0]
        last_frame = sequences[-1][0]
        by_frame = dict(sequences)
        current: Event | None = None
        for frame in range(first_frame, last_frame + 1):
            pattern = by_frame.get(frame)
            base_row = frame * track.pattern_length
            for row in range(track.pattern_length):
                cells = pattern.get(row) if pattern else None
                value = cells[channel_index] if cells and channel_index < len(cells) else None
                if cells is None or channel_index >= len(cells):
                    continue  # An absent cell sustains the previous note.
                if value is None:
                    continue  # An empty cell also sustains the previous note.
                start = (base_row + row) * row_frames
                if current is not None:
                    current.duration = start - current.start
                    if current.duration > 0:
                        channel.events.append(current)
                current = Event(start, row_frames, None if value < 0 else value)
        if current is not None:
            end = (last_frame + 1) * track.pattern_length * row_frames
            current.duration = end - current.start
            if current.duration > 0:
                channel.events.append(current)
    return channels


# ---------------------------------------------------------------------------
# FamiStudio text export

_ATTR_RE = re.compile(r'(\w+)=(?:"((?:[^"]|"")*)"|(\S+))')


def _fs_attrs(text: str) -> dict[str, str]:
    result: dict[str, str] = {}
    for match in _ATTR_RE.finditer(text):
        value = match.group(2) if match.group(2) is not None else match.group(3)
        result[match.group(1)] = value.replace('""', '"')
    return result


@dataclass
class FsPattern:
    name: str
    notes: list[tuple[int, int | None, int | None]] = field(default_factory=list)
    length: int = 64


@dataclass
class FsSong:
    name: str = "Song"
    pattern_length: int = 64
    note_length: int | None = None
    ft_speed: int | None = None
    ft_tempo: int | None = None
    channels: dict[str, list[FsPattern]] = field(default_factory=dict)
    patterns: dict[str, FsPattern] = field(default_factory=dict)
    instances: list[tuple[int, str, str]] = field(default_factory=list)

    def row_frames(self) -> float:
        if self.note_length and self.note_length > 0:
            return float(self.note_length)
        if self.ft_speed and self.ft_tempo:
            return max(1.0, self.ft_speed * 150.0 / self.ft_tempo)
        return 6.0


def parse_famistudio(text: str) -> list[FsSong]:
    songs: list[FsSong] = []
    song: FsSong | None = None
    channel: str | None = None
    pattern: FsPattern | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name, _, rest = line.partition(" ")
        attrs = _fs_attrs(line)
        if name == "Project":
            continue
        if name == "Song":
            song = FsSong(
                name=attrs.get("Name", "Song"),
                pattern_length=int(attrs.get("PatternLength", 64) or 64),
                note_length=int(attrs["NoteLength"]) if attrs.get("NoteLength") else None,
                ft_speed=int(attrs["FamiTrackerSpeed"]) if attrs.get("FamiTrackerSpeed") else None,
                ft_tempo=int(attrs["FamiTrackerTempo"]) if attrs.get("FamiTrackerTempo") else None,
            )
            songs.append(song)
            channel = None
            pattern = None
        elif name == "Channel" and song is not None:
            channel = attrs.get("Type", "Channel")
            song.channels.setdefault(channel, [])
            pattern = None
        elif name == "Pattern" and song is not None and channel is not None:
            pattern = FsPattern(name=attrs.get("Name", f"Pattern {len(song.patterns)}"))
            song.patterns[pattern.name] = pattern
            song.channels[channel].append(pattern)
        elif name == "Note" and pattern is not None:
            try:
                time = int(attrs.get("Time", "0"))
            except ValueError:
                continue
            value = attrs.get("Value", "")
            if value.lower() == "stop":
                midi = None
            else:
                midi = note_to_midi(value)
            duration = int(attrs["Duration"]) if attrs.get("Duration") else None
            pattern.notes.append((time, midi, duration))
        elif name == "PatternInstance" and song is not None:
            try:
                time = int(attrs.get("Time", "0"))
            except ValueError:
                continue
            song.instances.append((time, attrs.get("Pattern", ""), channel or ""))
    if not songs:
        raise ConversionError("not a FamiStudio text export")
    for song in songs:
        for patterns in song.channels.values():
            for pattern in patterns:
                length = song.pattern_length
                for time, _, duration in pattern.notes:
                    length = max(length, time + (duration or 1))
                pattern.length = length
    return songs


def _fs_channels(song: FsSong) -> list[Channel]:
    row_frames = song.row_frames()
    channels: list[Channel] = []
    for channel_name, patterns in song.channels.items():
        channel = Channel(channel_name)
        channel.melodic = "noise" not in channel_name.lower() and "dpcm" not in channel_name.lower()
        by_name = {pattern.name: pattern for pattern in patterns}
        instances = [(time, name) for time, name, owner in song.instances if owner == channel_name]
        if not instances:
            instances = [(index, pattern.name) for index, pattern in enumerate(patterns)]
        for time, pattern_name in instances:
            pattern = by_name.get(pattern_name) or song.patterns.get(pattern_name)
            if pattern is None:
                continue
            base = time * song.pattern_length
            ordered = sorted(pattern.notes, key=lambda item: item[0])
            for index, (offset, midi, duration) in enumerate(ordered):
                next_offset = ordered[index + 1][0] if index + 1 < len(ordered) else pattern.length
                length = duration if duration else max(1, next_offset - offset)
                channel.events.append(
                    Event((base + offset) * row_frames, max(1, length) * row_frames, midi)
                )
        channels.append(channel)
    return channels


# ---------------------------------------------------------------------------
# hUGETracker .uge (binary versions 1..6)


def _uge_note(code: int) -> int | None:
    # hUGETracker octave numbering is one lower than scientific pitch:
    # C-3 is roughly 65.4 Hz in hUGEDriver, i.e. MIDI 36 (C2).
    if 0 <= code <= 71:
        return 36 + code
    return None


def _read_i32(data: bytes, offset: int) -> int:
    if offset + 4 > len(data):
        raise ConversionError("truncated hUGETracker file")
    return struct.unpack_from("<i", data, offset)[0]


def _parse_uge_layout(data: bytes, version: int, instrument_size: int) -> tuple:
    cell_size = 13 if version <= 5 else 17
    wave_size = 16 * 33 if version == 1 else 16 * 32
    instrument_count = 15 if version <= 2 else 45
    offset = 4 + 3 * 256
    offset += instrument_count * instrument_size + wave_size
    ticks_per_row = _read_i32(data, offset)
    offset += 4
    if version >= 6:
        timer_enabled = data[offset] if offset < len(data) else 0
        offset += 1
        timer_divider = _read_i32(data, offset)
        offset += 4
    else:
        timer_enabled = 0
        timer_divider = 0
    pattern_count = _read_i32(data, offset)
    offset += 4
    if not (0 <= pattern_count <= 4096):
        raise ConversionError("invalid hUGETracker pattern count")
    patterns: dict[int, list[tuple[int, int, int, int, int]]] = {}
    for index in range(pattern_count):
        key = _read_i32(data, offset) if version >= 5 else index
        if version >= 5:
            offset += 4
        cells = []
        for _ in range(64):
            note = _read_i32(data, offset)
            instrument = _read_i32(data, offset + 4)
            volume = _read_i32(data, offset + 8)
            if cell_size == 17:
                effect = _read_i32(data, offset + 12)
                params = data[offset + 16]
            else:
                # Versions 1..5 use one byte for the effect and no parameter.
                effect = data[offset + 12] if offset + 12 < len(data) else 0
                params = 0
            offset += cell_size
            cells.append((note, instrument, volume, effect, params))
        patterns[key] = cells
    orders: list[list[int]] = []
    for _ in range(4):
        length = _read_i32(data, offset)
        offset += 4
        if not (0 <= length <= 4096) or offset + length * 4 > len(data):
            raise ConversionError("invalid hUGETracker order list")
        orders.append([_read_i32(data, offset + index * 4) for index in range(length)])
        offset += length * 4
    if version >= 2:
        for _ in range(16):
            length = _read_i32(data, offset)
            offset += 4
            if length < 0 or offset + length > len(data):
                raise ConversionError("invalid hUGETracker routine")
            offset += length
    if offset != len(data):
        raise ConversionError("hUGETracker structure does not end at file size")
    if not (1 <= ticks_per_row <= 255):
        raise ConversionError("invalid hUGETracker row duration")
    return patterns, orders, ticks_per_row, timer_enabled, timer_divider


def parse_huguetracker(data: bytes) -> tuple[list[Channel], int]:
    if len(data) < 4 + 3 * 256:
        raise ConversionError("file is too small to be an hUGETracker project")
    version = _read_i32(data, 0)
    if version not in range(1, 7):
        raise ConversionError(f"unsupported hUGETracker format version {version}")
    candidates = range(1300, 1450) if version >= 6 else range(280, 360)
    parsed = None
    instrument_size = 0
    for size in candidates:
        try:
            parsed = _parse_uge_layout(data, version, size)
            instrument_size = size
            break
        except (ConversionError, struct.error, IndexError):
            continue
    if parsed is None:
        raise ConversionError("could not locate hUGETracker pattern data")
    patterns, orders, ticks_per_row, _, _ = parsed
    row_frames = float(max(1, min(255, ticks_per_row)))
    names = ["Pulse 1", "Pulse 2", "Wave", "Noise"]
    channels: list[Channel] = []
    for channel_index, name in enumerate(names):
        channel = Channel(name)
        channel.melodic = name != "Noise"
        order = orders[channel_index] if channel_index < len(orders) else []
        row_base = 0
        current: Event | None = None
        for pattern_key in order:
            cells = patterns.get(pattern_key)
            for row in range(64):
                note_code = cells[row][0] if cells else 90
                midi = _uge_note(note_code)
                if cells is not None and note_code != 90:
                    if current is not None:
                        current.duration = row_base * row_frames - current.start
                        channel.events.append(current)
                        current = None
                    if midi is not None:
                        current = Event(row_base * row_frames, row_frames, midi)
                row_base += 1
            if current is not None:
                # Do not carry held notes across a pattern boundary.
                current.duration = row_base * row_frames - current.start
                channel.events.append(current)
                current = None
        channels.append(channel)
    return channels, instrument_size


# ---------------------------------------------------------------------------
# Channel selection and output


def select_channel(channels: list[Channel], requested: str | None) -> Channel:
    candidates = [channel for channel in channels if channel.events]
    if not candidates:
        raise ConversionError("the source contains no notes")
    if requested:
        lowered = requested.lower()
        for channel in candidates:
            if channel.name.lower() == lowered:
                return channel
        for channel in candidates:
            if lowered in channel.name.lower():
                return channel
        try:
            index = int(requested)
        except ValueError:
            index = -1
        if 0 <= index < len(candidates):
            return candidates[index]
        raise ConversionError(
            "unknown channel; available: " + ", ".join(channel.name for channel in candidates)
        )
    melodic = [channel for channel in candidates if channel.melodic]
    pool = melodic or candidates
    return max(pool, key=lambda channel: channel.note_count())


def events_to_notes(channel: Channel, transpose: int = 0) -> list[tuple[int, int]]:
    events = sorted((event for event in channel.events if event.duration > 0), key=lambda item: item.start)
    notes: list[tuple[int, int]] = []
    cursor = 0.0
    for event in events:
        start = max(cursor, event.start)
        gap = start - cursor
        while gap >= 1:
            chunk = int(min(MAX_FRAMES_PER_NOTE, gap))
            notes.append((0, chunk))
            gap -= chunk
            cursor += chunk
        duration = int(round(event.duration))
        if duration <= 0:
            duration = 1
        frequency = 0 if event.midi is None else fold_frequency(midi_to_hz(event.midi + transpose))
        # A .m8t note lasts at most 255 frames, so split long held notes.
        remaining = duration
        while remaining > 0 and len(notes) < MAX_NOTES:
            chunk = min(MAX_FRAMES_PER_NOTE, remaining)
            notes.append((frequency, chunk))
            remaining -= chunk
        cursor = start + duration
    # A .m8t file starts playing immediately, so drop leading silence (common
    # when the selected channel enters after an intro).
    while notes and notes[0][0] == 0:
        notes.pop(0)
    return compress_notes(notes)


def convert_file(
    source: Path,
    channel: str | None = None,
    transpose: int = 0,
    max_notes: int = MAX_NOTES,
    max_seconds: float = 30.0,
) -> tuple[list[tuple[int, int]], str, float]:
    suffix = source.suffix.lower()
    raw = source.read_bytes()
    if suffix == ".txt":
        text = raw.decode("utf-8", errors="replace")
        if "FamiTracker text export" in text or re.search(r"(?im)^\s*TRACK\s+\d+", text):
            tracks = parse_famitracker(text)
            track = tracks[0]
            channels = _track_channels(track)
            title = track.name
        elif re.search(r"(?im)^\s*Project\b.*\bTempoMode=", text):
            songs = parse_famistudio(text)
            song = songs[0]
            channels = _fs_channels(song)
            title = song.name
        else:
            raise ConversionError("unrecognised text export (expected FamiTracker or FamiStudio text)")
    elif suffix in {".uge", ".hugesong"}:
        channels, _ = parse_huguetracker(raw)
        title = source.stem
    elif suffix == ".ftm":
        raise ConversionError(
            "binary FamiTracker projects are not parsed directly; "
            "use File > Export text... in FamiTracker and convert the .txt file"
        )
    elif suffix == ".fms":
        raise ConversionError(
            "binary FamiStudio projects are not parsed directly; "
            "use File > Export > FamiStudio Text and convert the .txt file"
        )
    elif suffix in {".asm", ".s"}:
        raise ConversionError(
            "hUGETracker .asm exports are not parsed directly; convert the .uge project instead"
        )
    elif suffix == ".c":
        raise ConversionError(
            "hUGETracker .c exports are not parsed directly; convert the .uge project instead"
        )
    else:
        raise ConversionError(f"unsupported input extension: {suffix or '(none)'}")
    selected = select_channel(channels, channel)
    notes = events_to_notes(selected, transpose=transpose)
    notes = limit_notes(notes, max_notes=max_notes, max_seconds=max_seconds)
    if not notes:
        raise ConversionError("conversion produced no notes")
    return notes, title, total_seconds(notes)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path, help="FamiTracker/FamiStudio .txt or hUGETracker .uge/.hugesong")
    parser.add_argument("output", type=Path, nargs="?", help="output .m8t file (omit with --stdout)")
    parser.add_argument("--channel", help="channel name or index (default: melodic channel with most notes)")
    parser.add_argument("--transpose", type=int, default=0, help="semitones to add (12 = one octave up)")
    parser.add_argument("--max-notes", type=int, default=MAX_NOTES, help="event budget (default 255)")
    parser.add_argument("--max-seconds", type=float, default=30.0, help="time budget (default 30 seconds)")
    parser.add_argument("--title", help="comment title written into the .m8t file")
    parser.add_argument("--stdout", action="store_true", help="print the .m8t text instead of writing a file")
    args = parser.parse_args(argv)
    try:
        notes, title, seconds = convert_file(
            args.source,
            channel=args.channel,
            transpose=args.transpose,
            max_notes=max(1, args.max_notes),
            max_seconds=max(0.1, args.max_seconds),
        )
    except (ConversionError, OSError, UnicodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    header = f"{args.title or title}: converted by tools/m8t/convert.py\n{args.source.name}, {len(notes)} events, {seconds:.2f}s"
    text = format_m8t(notes, header=header, source=str(args.source))
    if args.stdout or args.output is None:
        sys.stdout.write(text)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="ascii", newline="\n")
        print(f"{args.output}: {len(notes)} events, {seconds:.2f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
