# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Macondo mini player for ``.m8t`` tone lists and common audio files.

The player opens a small window with a playlist and always plays a file once,
without looping.  ``.m8t`` tone lists are synthesised in memory with the same
25% square wave as the desktop runtime; ``.wav``, ``.ogg`` and ``.mp3`` files
are decoded by Qt Multimedia.

Usage
-----
    python tools/m8t/m8t_player.py
    python tools/m8t/m8t_player.py assets/music/chiptune/title_screen.m8t
    python tools/m8t/m8t_player.py song.wav other.ogg --volume 60

    # Validate files without opening the window:
    python tools/m8t/m8t_player.py --check assets/music/chiptune/*.m8t

Requirements: PySide6 with Qt Multimedia.  On Windows the player falls back to
``winsound`` for ``.m8t`` and ``.wav`` when Qt Multimedia is unavailable.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))

from m8t_core import parse_m8t_file, synthesize_wav  # noqa: E402

SUPPORTED_SUFFIXES = {".m8t", ".wav", ".ogg", ".mp3"}


def supported(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_SUFFIXES


def check_file(path: Path) -> str:
    """Validate one file and describe what the player will do."""
    if not path.is_file():
        raise ValueError("file does not exist")
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"unsupported extension {suffix or '(none)'}")
    if suffix == ".m8t":
        notes = parse_m8t_file(path)
        frames = sum(frames for _, frames in notes)
        tones = [frequency for frequency, _ in notes if frequency]
        return (f"{len(notes)} events, {frames / 60:.2f} s, "
                f"{min(tones) if tones else 0}..{max(tones) if tones else 0} Hz")
    return f"{path.stat().st_size} bytes"


def run_check(paths: list[Path]) -> int:
    failed = False
    for path in paths:
        try:
            print(f"{path}: {check_file(path)}")
        except (OSError, ValueError) as error:
            failed = True
            print(f"{path}: error: {error}", file=sys.stderr)
    return 1 if failed else 0


def run_playback_fallback(paths: list[Path], volume: int) -> int:
    """Last-resort playback without Qt; only WAV payloads are playable."""
    if not paths:
        return 0
    if sys.platform != "win32":
        print("Qt Multimedia is unavailable; install PySide6 to play audio.", file=sys.stderr)
        return 1
    import winsound

    for path in paths:
        suffix = path.suffix.lower()
        if suffix in {".ogg", ".mp3"}:
            print(f"{path}: winsound cannot decode {suffix}; install PySide6.", file=sys.stderr)
            continue
        temporary = None
        try:
            if suffix == ".m8t":
                notes = parse_m8t_file(path)
                handle, temporary = tempfile.mkstemp(prefix="macondo-", suffix=".wav")
                with open(handle, "wb") as stream:
                    stream.write(synthesize_wav(notes))
                target = temporary
            else:
                target = str(path)
            print(f"Playing {path} (once)")
            winsound.PlaySound(target, winsound.SND_FILENAME)
        finally:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
    return 0


def build_window(paths: list[Path], volume: int):
    from PySide6.QtCore import QBuffer, QIODevice, Qt, QUrl
    from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QLabel, QListWidget,
                                   QMainWindow, QPushButton, QSlider, QVBoxLayout,
                                   QWidget)
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

    class PlayerWindow(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle("Macondo Mini Player")
            self.resize(620, 380)
            self.setAcceptDrops(True)
            self.buffer = None
            self.index = -1
            self.loaded_path = None

            self.player = QMediaPlayer(self)
            self.output = QAudioOutput(self)
            self.output.setVolume(volume / 100)
            self.player.setAudioOutput(self.output)
            try:
                self.player.setLoops(1)
            except AttributeError:
                pass

            self.list = QListWidget()
            self.list.setAlternatingRowColors(True)
            self.list.currentRowChanged.connect(self.select_row)
            self.list.itemDoubleClicked.connect(lambda _: self.play())

            add = QPushButton("Add files…")
            remove = QPushButton("Remove")
            add.clicked.connect(self.add_dialog)
            remove.clicked.connect(self.remove_current)

            self.play_button = QPushButton("Play")
            self.stop_button = QPushButton("Stop")
            self.play_button.clicked.connect(self.toggle)
            self.stop_button.clicked.connect(self.stop)
            self.progress = QSlider(Qt.Orientation.Horizontal)
            self.progress.setRange(0, 0)
            self.progress.sliderMoved.connect(self.player.setPosition)
            self.clock = QLabel("0:00 / 0:00")
            self.volume = QSlider(Qt.Orientation.Horizontal)
            self.volume.setRange(0, 100)
            self.volume.setValue(volume)
            self.volume.setMaximumWidth(130)
            self.volume.valueChanged.connect(lambda value: self.output.setVolume(value / 100))
            self.status = QLabel("Drop .m8t, .wav, .ogg or .mp3 files here.")
            self.status.setWordWrap(True)

            buttons = QHBoxLayout()
            buttons.addWidget(add)
            buttons.addWidget(remove)
            buttons.addStretch(1)

            transport = QHBoxLayout()
            transport.addWidget(self.play_button)
            transport.addWidget(self.stop_button)
            transport.addWidget(self.progress, 1)
            transport.addWidget(self.clock)
            transport.addWidget(QLabel("Volume"))
            transport.addWidget(self.volume)

            layout = QVBoxLayout()
            layout.addLayout(buttons)
            layout.addWidget(self.list, 1)
            layout.addLayout(transport)
            layout.addWidget(self.status)
            central = QWidget()
            central.setLayout(layout)
            self.setCentralWidget(central)

            self.player.positionChanged.connect(self.position_changed)
            self.player.durationChanged.connect(self.duration_changed)
            self.player.playbackStateChanged.connect(self.state_changed)
            self.player.mediaStatusChanged.connect(self.media_status_changed)
            self.player.errorOccurred.connect(self.playback_error)

            if paths:
                self.add_paths(paths, autoplay=True)

        # -- playlist -----------------------------------------------------
        def add_dialog(self):
            names, _ = QFileDialog.getOpenFileNames(
                self, "Add audio", "",
                "Supported audio (*.m8t *.wav *.ogg *.mp3);;All files (*)")
            if names:
                self.add_paths([Path(name) for name in names])

        def add_paths(self, paths, autoplay=False):
            first = self.list.count()
            for path in paths:
                path = Path(path).resolve()
                if supported(path):
                    self.list.addItem(str(path))
            if self.list.count() > first:
                self.list.setCurrentRow(first)
                if autoplay:
                    self.play()

        def remove_current(self):
            row = self.list.currentRow()
            if row >= 0:
                if row == self.index:
                    self.stop()
                self.list.takeItem(row)

        def current_path(self) -> Path | None:
            item = self.list.currentItem()
            return Path(item.text()) if item else None

        # -- transport ----------------------------------------------------
        def select_row(self, row):
            if row != self.index:
                self.stop()
                self.index = -1
                self.loaded_path = None
                self.player.setSource(QUrl())
                if self.buffer is not None:
                    self.buffer.close()
                    self.buffer = None
                path = self.current_path()
                self.status.setText(str(path) if path else "No file selected.")
            self.index = row

        def load(self, path: Path) -> bool:
            try:
                if path.suffix.lower() == ".m8t":
                    payload = synthesize_wav(parse_m8t_file(path))
                    self.buffer = QBuffer(self)
                    self.buffer.setData(payload)
                    self.buffer.open(QIODevice.OpenModeFlag.ReadOnly)
                    self.player.setSourceDevice(self.buffer, QUrl("audio/wav"))
                else:
                    if self.buffer is not None:
                        self.buffer.close()
                        self.buffer = None
                    self.player.setSource(QUrl.fromLocalFile(str(path)))
                self.status.setText(f"Loaded {path.name} — plays once, no loop.")
                return True
            except (OSError, ValueError) as error:
                self.status.setText(f"Cannot load {path}: {error}")
                return False

        def play(self):
            path = self.current_path()
            if path is None:
                return
            if path != getattr(self, "loaded_path", None):
                if not self.load(path):
                    return
                self.loaded_path = path
            self.player.setPosition(0)
            self.player.play()

        def toggle(self):
            state = self.player.playbackState()
            if state == QMediaPlayer.PlaybackState.PlayingState:
                self.player.pause()
            elif state == QMediaPlayer.PlaybackState.PausedState:
                self.player.play()
            else:
                self.play()

        def stop(self):
            self.player.stop()
            self.progress.setValue(0)

        def state_changed(self, state):
            playing = state == QMediaPlayer.PlaybackState.PlayingState
            self.play_button.setText("Pause" if playing else "Play")

        def position_changed(self, position):
            if not self.progress.isSliderDown():
                self.progress.setValue(position)
            self.clock.setText(f"{clock(position)} / {clock(self.player.duration())}")

        def duration_changed(self, duration):
            self.progress.setRange(0, max(0, duration))

        def media_status_changed(self, status):
            if status == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
                self.progress.setValue(0)
                self.status.setText("Finished — press Play to hear it again.")

        def playback_error(self, *_):
            self.status.setText(f"Playback error: {self.player.errorString()}")

        # -- drag and drop ------------------------------------------------
        def dragEnterEvent(self, event):
            if event.mimeData().hasUrls():
                event.acceptProposedAction()

        def dropEvent(self, event):
            paths = [Path(url.toLocalFile()) for url in event.mimeData().urls()]
            self.add_paths(paths, autoplay=True)
            event.acceptProposedAction()

    def clock(milliseconds):
        seconds = max(0, milliseconds) // 1000
        return f"{seconds // 60}:{seconds % 60:02d}"

    return PlayerWindow()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Play .m8t, .wav, .ogg and .mp3 files once (no loop).")
    parser.add_argument("files", nargs="*", type=Path, help="audio files to open")
    parser.add_argument("--volume", type=int, default=80, help="initial volume 0..100 (default 80)")
    parser.add_argument("--check", action="store_true", help="validate the files and exit")
    args = parser.parse_args(argv)
    paths = [path for path in args.files if path.is_file() or not path.exists()]
    if args.check:
        return run_check(args.files)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return run_playback_fallback([path for path in paths if path.is_file()], args.volume)
    app = QApplication.instance() or QApplication(sys.argv[:1])
    window = build_window([path for path in paths if path.is_file()], max(0, min(100, args.volume)))
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
