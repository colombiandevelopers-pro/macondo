# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Chiptune bank, converters and mini player tests (no compiler required)."""
from __future__ import annotations

import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools" / "m8t"
sys.path.insert(0, str(TOOLS))

import convert  # noqa: E402
import generate_example_assets  # noqa: E402
import m8t_core  # noqa: E402

MUSIC = ROOT / "assets" / "music" / "chiptune"
SOUNDS = ROOT / "assets" / "sounds" / "chiptune"


class BankTests(unittest.TestCase):
    def test_bank_has_fifty_unique_music_tracks_and_sounds(self):
        generated = sorted(MUSIC.glob("*.m8t"))
        effects = sorted(SOUNDS.glob("*.m8t"))
        self.assertEqual(len(generated), 50)
        self.assertEqual(len(effects), 50)
        digests = {hashlib.sha256(path.read_bytes()).hexdigest() for path in generated + effects}
        self.assertEqual(len(digests), 100, "every asset must be original")
        for path in generated + effects:
            notes = m8t_core.parse_m8t_file(path)
            self.assertTrue(notes)
            self.assertLessEqual(len(notes), m8t_core.MAX_NOTES)
            for frequency, frames in notes:
                if frequency:
                    self.assertGreaterEqual(frequency, m8t_core.MIN_FREQUENCY)
                    self.assertLessEqual(frequency, m8t_core.MAX_FREQUENCY)
                self.assertGreaterEqual(frames, 1)
                self.assertLessEqual(frames, m8t_core.MAX_FRAMES_PER_NOTE)

    def test_music_and_sounds_stay_short(self):
        for path in MUSIC.glob("*.m8t"):
            self.assertLessEqual(m8t_core.total_seconds(m8t_core.parse_m8t_file(path)), 12.0, path.name)
        for path in SOUNDS.glob("*.m8t"):
            self.assertLessEqual(m8t_core.total_seconds(m8t_core.parse_m8t_file(path)), 1.5, path.name)

    def test_generator_is_deterministic(self):
        before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in MUSIC.glob("*.m8t")}
        generate_example_assets.write_bank()
        after = {path.name: hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in MUSIC.glob("*.m8t")}
        self.assertEqual(before, after)

    def test_synthesised_wav_header(self):
        music_files = sorted(MUSIC.glob("*.m8t"))
        self.assertEqual(len(music_files), 50)
        notes = m8t_core.parse_m8t_file(music_files[0])
        payload = m8t_core.synthesize_wav(notes)
        self.assertEqual(payload[:4], b"RIFF")
        self.assertEqual(payload[8:12], b"WAVE")
        self.assertGreater(len(payload), 44)


class ConverterTests(unittest.TestCase):
    def convert_text(self, text, suffix=".txt"):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / f"song{suffix}"
            source.write_text(text, encoding="utf-8")
            return convert.convert_file(source)

    def test_famitracker_text(self):
        text = """# FamiTracker text export 0.4.6
TITLE "Test"
AUTHOR "Macondo"
COPYRIGHT "2026"
MACHINE 0
FRAMERATE 0
COLUMNS : 3 3 3 3 3
TRACK  16   6 150 "Test Track"

ORDER 00 : 00 00 00 00 00

PATTERN 00
ROW 00 : C-4 00 0F 000 ... : E-4 00 0F 000 ... : G-4 00 0F 000 ... : ... .. . ... ... : ... .. . ... ...
ROW 01 : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ...
ROW 02 : D-4 00 0F 000 ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ...
ROW 03 : === 00 0F 000 ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ...
ROW 04 : E-4 00 0F 000 ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ...
# End of export
"""
        notes, title, seconds = self.convert_text(text)
        self.assertEqual(title, "Test Track")
        self.assertGreater(len(notes), 0)
        self.assertLessEqual(len(notes), m8t_core.MAX_NOTES)
        self.assertGreater(seconds, 0)
        self.assertEqual(notes[0][0], m8t_core.midi_to_hz(60))  # C-4
        self.assertIn((0, 6), notes)  # explicit === cut becomes a short rest

    def test_famistudio_text(self):
        text = """Project Version="4.4.0" TempoMode="FamiStudio"
\tSong Name="FS Test" Length="2" LoopPoint="0" PatternLength="16" BeatLength="4" NoteLength="6" Groove="0" GroovePaddingMode="Middle"
\t\tChannel Type="Square1"
\t\t\tPattern Name="Pattern 0"
\t\t\t\tNote Time="0" Value="C4" Duration="4" Instrument="Lead"
\t\t\t\tNote Time="4" Value="E4" Duration="2" Instrument="Lead"
\t\t\tPatternInstance Time="0" Pattern="Pattern 0"
\t\t\tPatternInstance Time="1" Pattern="Pattern 0"
\t\tChannel Type="Square2"
\t\t\tPattern Name="Pattern 0"
\t\t\t\tNote Time="0" Value="G4" Duration="8" Instrument="Lead"
\t\t\tPatternInstance Time="0" Pattern="Pattern 0"
"""
        notes, title, seconds = self.convert_text(text)
        self.assertEqual(title, "FS Test")
        self.assertEqual(notes[0][0], m8t_core.midi_to_hz(60))  # C4
        self.assertGreater(seconds, 0.5)
        self.assertLessEqual(len(notes), m8t_core.MAX_NOTES)

    def test_famistudio_duplicate_pattern_names_and_stop(self):
        text = """Project TempoMode="FamiStudio" Name="Export" Author="Macondo"
\tSong Name="Duplicate" Color="#808080" Folder="" Length="4" LoopPoint="0" PatternLength="8" BeatLength="4" NoteLength="6" Groove="0" GroovePaddingMode="Middle"
\t\tChannel Type="Square1"
\t\t\tPattern Name="Pattern 0"
\t\t\t\tNote Time="0" Value="C4" Duration="2" Instrument="Lead"
\t\t\t\tNote Time="4" Value="Stop"
\t\t\tPatternInstance Time="0" Pattern="Pattern 0"
\t\t\tPatternInstance Time="2" Pattern="Pattern 0"
\t\tChannel Type="Square2"
\t\t\tPattern Name="Pattern 0"
\t\t\t\tNote Time="0" Value="E4" Duration="8" Instrument="Lead"
\t\t\tPatternInstance Time="0" Pattern="Pattern 0"
\t\t\tPatternInstance Time="1" Pattern="Pattern 0"
"""
        notes, title, seconds = self.convert_text(text)
        self.assertEqual(title, "Duplicate")
        # Square 1 has the most notes, so it is selected by default.
        self.assertEqual(notes[0][0], m8t_core.midi_to_hz(60))  # C4
        self.assertEqual(notes[1], (0, 84))  # Stop and the gap become one rest
        self.assertEqual(notes[2][0], m8t_core.midi_to_hz(60))  # slot 2 repeats C4
        # Trailing silence is removed: 12 + 84 + 12 = 108 frames.
        self.assertAlmostEqual(seconds, 108 / 60.0)

    def test_channel_selection_and_transpose(self):
        text = """# FamiTracker text export 0.4.6
TRACK  16   6 150 "Channels"
COLUMNS : 3 3 3 3 3
ORDER 00 : 00 00 00 00 00

PATTERN 00
ROW 00 : C-4 00 0F 000 ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ... : ... .. . ... ...
"""
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "song.txt"
            source.write_text(text, encoding="utf-8")
            notes, _, _ = convert.convert_file(source, channel="Pulse 1", transpose=12)
        self.assertEqual(notes[0][0], m8t_core.midi_to_hz(72))

    def test_binary_project_errors_are_actionable(self):
        for suffix in (".ftm", ".fms", ".uge"):
            with tempfile.TemporaryDirectory() as temporary:
                source = Path(temporary) / f"song{suffix}"
                source.write_bytes(b"not a real project")
                if suffix == ".uge":
                    with self.assertRaises(convert.ConversionError):
                        convert.convert_file(source)
                else:
                    with self.assertRaisesRegex(convert.ConversionError, "Export"):
                        convert.convert_file(source)

    def test_huguetracker_v6_binary(self):
        instrument_size = 1386
        ticks = 6
        pattern_cells = bytearray()
        for row in range(64):
            note = 12 if row == 0 else 90  # C-4 in hUGETracker numbering, then no note.
            pattern_cells += struct.pack("<iiiiB", note, 1, 0, 0, 0)
        routines = b"".join(struct.pack("<i", 0) for _ in range(16))
        orders = b"".join(struct.pack("<ii", 1, 0) for _ in range(4))
        data = bytearray()
        data += struct.pack("<i", 6)
        data += b"\x00" * (3 * 256)
        data += b"\x00" * (45 * instrument_size)
        data += b"\x00" * (16 * 32)
        data += struct.pack("<i", ticks)
        data += b"\x00"  # timer disabled
        data += struct.pack("<i", 0)
        data += struct.pack("<i", 1)  # pattern count
        data += struct.pack("<i", 0)  # pattern key
        data += pattern_cells
        data += orders
        data += routines
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "song.uge"
            source.write_bytes(bytes(data))
            notes, _, seconds = convert.convert_file(source)
        self.assertEqual(notes[0][0], m8t_core.midi_to_hz(48))
        self.assertAlmostEqual(seconds, 64 * ticks / 60, places=2)


class PlayerTests(unittest.TestCase):
    def test_check_mode_validates_generated_assets(self):
        music_files = sorted(MUSIC.glob("*.m8t"))
        effect_files = sorted(SOUNDS.glob("*.m8t"))
        self.assertGreaterEqual(len(music_files), 1)
        self.assertGreaterEqual(len(effect_files), 1)
        files = [str(music_files[0]), str(effect_files[0])]
        result = subprocess.run([sys.executable, str(TOOLS / "m8t_player.py"), "--check", *files],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("events", result.stdout)

    def test_check_mode_rejects_unknown_extension(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "song.xyz"
            source.write_bytes(b"x")
            result = subprocess.run([sys.executable, str(TOOLS / "m8t_player.py"), "--check", str(source)],
                                    capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unsupported", result.stderr)


if __name__ == "__main__":
    unittest.main()
