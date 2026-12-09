# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""One-shot audio preview for chiptune tone lists and PCM/compressed files.

The Macondo IDE uses this widget when a ``.m8t``, ``.wav``, ``.ogg`` or ``.mp3``
file is opened.  ``.m8t`` files are small tone lists, so they are synthesised to
an in-memory WAV with the same 25% square wave used by the desktop runtime.
Other formats are handed to ``QMediaPlayer`` directly.  Playback never loops:
the source keeps playing once and then resets to the beginning.
"""
from __future__ import annotations

from pathlib import Path
import struct

from PySide6.QtCore import QBuffer, QIODevice, Qt, QUrl
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QPushButton, QSlider,
                               QVBoxLayout, QWidget)

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except ImportError as error:  # pragma: no cover - depends on the Qt installation
    QAudioOutput = QMediaPlayer = None
    _MULTIMEDIA_ERROR = error
else:
    _MULTIMEDIA_ERROR = None

SAMPLE_RATE = 22050
MIN_FREQUENCY = 64
MAX_FREQUENCY = 2000
MAX_NOTES = 255


def parse_m8t(text: str) -> list[tuple[int, int]]:
    """Parse the ``frequency frames`` tone list used by ``.m8t``."""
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
        if frequency and not (MIN_FREQUENCY <= frequency <= MAX_FREQUENCY):
            raise ValueError(f"line {number}: {frequency} Hz is outside {MIN_FREQUENCY}..{MAX_FREQUENCY} Hz")
        if not (1 <= frames <= 255):
            raise ValueError(f"line {number}: {frames} frames is outside 1..255")
        notes.append((frequency, frames))
        if len(notes) > MAX_NOTES:
            raise ValueError(f"more than {MAX_NOTES} notes")
    if not notes:
        raise ValueError("the .m8t file contains no notes")
    return notes


def synthesize_m8t(notes: list[tuple[int, int]], volume: int = 6500) -> bytes:
    """Return a complete mono 16-bit RIFF/WAVE file for a tone list."""
    samples = sum(frames for _, frames in notes) * SAMPLE_RATE // 60
    pcm = bytearray()
    sample_position = 0
    elapsed = 0
    for frequency, frames in notes:
        begin = sample_position
        elapsed += frames
        end = elapsed * SAMPLE_RATE // 60
        phase = 0
        while sample_position < end:
            value = 0
            if frequency:
                phase += frequency
                if phase >= SAMPLE_RATE:
                    phase -= SAMPLE_RATE
                value = volume if phase < SAMPLE_RATE // 4 else -volume
                edge = sample_position - begin
                remaining = end - sample_position
                if remaining < edge:
                    edge = remaining
                if edge < 110:
                    value = value * edge // 110
            pcm += struct.pack("<h", value)
            sample_position += 1
    payload = bytes(pcm)
    header = bytearray()
    header += b"RIFF"
    header += struct.pack("<I", 36 + len(payload))
    header += b"WAVEfmt "
    header += struct.pack("<IHHIIHH", 16, 1, 1, SAMPLE_RATE, SAMPLE_RATE * 2, 2, 16)
    header += b"data"
    header += struct.pack("<I", len(payload))
    return bytes(header) + payload


def describe_m8t(notes: list[tuple[int, int]]) -> str:
    frames = sum(frames for _, frames in notes)
    tones = [frequency for frequency, _ in notes if frequency]
    low = min(tones) if tones else 0
    high = max(tones) if tones else 0
    return (f"{len(notes)} events · {frames / 60:.2f} s · "
            f"{low}–{high} Hz · 25% square wave")


def _clock(milliseconds: int) -> str:
    seconds = max(0, milliseconds) // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


class AudioPlayer(QWidget):
    """Small one-shot player shown in an IDE tab."""

    def __init__(self, path, autoplay=True):
        super().__init__()
        if _MULTIMEDIA_ERROR is not None:
            raise ValueError(f"Qt Multimedia is not available: {_MULTIMEDIA_ERROR}")
        self.path = Path(path).resolve()
        suffix = self.path.suffix.lower()
        self._buffer = None
        self._tone_notes = None
        if suffix == ".m8t":
            self._tone_notes = parse_m8t(self.path.read_text(encoding="ascii"))
            payload = synthesize_m8t(self._tone_notes)
            self._buffer = QBuffer()
            self._buffer.setData(payload)
            self._buffer.open(QIODevice.OpenModeFlag.ReadOnly)

        self.player = QMediaPlayer(self)
        self.output = QAudioOutput(self)
        self.output.setVolume(0.8)
        self.player.setAudioOutput(self.output)
        try:
            self.player.setLoops(1)  # Play the file exactly once.
        except AttributeError:  # older Qt 6 releases loop once by default
            pass

        self.title = QLabel(f"<b>{self.path.name}</b>")
        self.title.setTextFormat(Qt.TextFormat.RichText)
        self.detail = QLabel(self._detail_text())
        self.detail.setWordWrap(True)

        self.play_button = QPushButton("Pause")
        self.stop_button = QPushButton("Stop")
        self.progress = QSlider(Qt.Orientation.Horizontal)
        self.progress.setRange(0, 0)
        self.time = QLabel("0:00 / 0:00")
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(80)
        self.volume.setMaximumWidth(120)
        self.volume.setToolTip("Volume")

        controls = QHBoxLayout()
        controls.addWidget(self.play_button)
        controls.addWidget(self.stop_button)
        controls.addWidget(self.progress, 1)
        controls.addWidget(self.time)
        controls.addWidget(QLabel("Volume"))
        controls.addWidget(self.volume)

        layout = QVBoxLayout(self)
        layout.addWidget(self.title)
        layout.addWidget(self.detail)
        layout.addLayout(controls)
        layout.addStretch(1)

        self.play_button.clicked.connect(self.toggle)
        self.stop_button.clicked.connect(self.stop)
        self.progress.sliderMoved.connect(self.player.setPosition)
        self.volume.valueChanged.connect(lambda value: self.output.setVolume(value / 100))
        self.player.positionChanged.connect(self.position_changed)
        self.player.durationChanged.connect(self.duration_changed)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.mediaStatusChanged.connect(self.media_status_changed)
        self.player.errorOccurred.connect(self.playback_error)

        if self._buffer is not None:
            self.player.setSourceDevice(self._buffer, QUrl("audio/wav"))
        else:
            self.player.setSource(QUrl.fromLocalFile(str(self.path)))
        if autoplay:
            self.player.play()

    def _detail_text(self) -> str:
        if self._tone_notes is not None:
            return describe_m8t(self._tone_notes)
        return f"{self.path.suffix.upper().lstrip('.')} audio · plays once, no loop"

    def toggle(self):
        state = self.player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        elif state == QMediaPlayer.PlaybackState.PausedState:
            self.player.play()
        else:
            self.player.setPosition(0)
            self.player.play()

    def stop(self):
        self.player.stop()
        self.progress.setValue(0)
        self.time.setText("0:00 / " + _clock(self.player.duration()))

    def position_changed(self, position):
        if not self.progress.isSliderDown():
            self.progress.setValue(position)
        self.time.setText(f"{_clock(position)} / {_clock(self.player.duration())}")

    def duration_changed(self, duration):
        self.progress.setRange(0, max(0, duration))
        self.time.setText(f"{_clock(self.player.position())} / {_clock(duration)}")

    def state_changed(self, state):
        self.play_button.setText("Pause" if state == QMediaPlayer.PlaybackState.PlayingState else "Play")

    def media_status_changed(self, status):
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.player.setPosition(0)
            self.progress.setValue(0)

    def playback_error(self, *_):
        message = self.player.errorString() or "unknown playback error"
        self.detail.setText(f"<span style='color:#b74c55'>Cannot play this file: {message}</span>")
