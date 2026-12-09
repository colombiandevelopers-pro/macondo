# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Search controls and cancellable directory work outside the GUI thread."""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QTreeWidget, QVBoxLayout, QWidget)

from .core import atomic_write, compile_pattern, decode_text, iter_search_files, replace_matches


class SearchWorker(QThread):
    completed = Signal(object)

    def __init__(self, root, pattern, globs, max_kb, replacement=None, regex=False, matches=None):
        super().__init__()
        self.root, self.pattern, self.globs = Path(root), pattern, globs
        self.max_kb, self.replacement, self.regex, self.matches = max_kb, replacement, regex, matches

    def run(self):
        result = {"files": [], "errors": [], "count": 0, "cancelled": False, "truncated": False, "changed": [], "backup": ""}
        try:
            if self.replacement is None:
                self.scan(result)
            else:
                self.replace(result)
        except Exception as error:
            result["errors"].append(str(error))
        result["cancelled"] = self.isInterruptionRequested()
        self.completed.emit(result)

    def scan(self, result):
        for path in iter_search_files(self.root, self.globs, self.max_kb, self.isInterruptionRequested):
            if self.isInterruptionRequested():
                break
            try:
                raw = path.read_bytes()
                document = decode_text(raw)
                hits = []
                offset = 0
                # Directory matching is intentionally line-based; editor regex supports multiline.
                for number, line in enumerate(document.text.splitlines(keepends=True), 1):
                    for match in self.pattern.finditer(line.rstrip("\r\n")):
                        hits.append((number, match.start() + 1, line.rstrip()[:300]))
                        result["count"] += 1
                        if result["count"] >= 10000:
                            result["truncated"] = True
                            break
                    if result["truncated"]:
                        break
                    offset += len(line)
                if hits:
                    result["files"].append({"path": str(path), "digest": hashlib.sha256(raw).hexdigest(), "hits": hits})
                if result["truncated"]:
                    break
            except (UnicodeError, ValueError):
                continue  # Non-text files are deliberately excluded.
            except OSError as error:
                result["errors"].append(f"{path}: {error}")

    def replace(self, result):
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        backup_root = self.root / ".macondo-backups" / stamp
        result["backup"] = str(backup_root)
        for item in self.matches:
            if self.isInterruptionRequested():
                break
            path = Path(item["path"])
            try:
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != item["digest"]:
                    raise ValueError("File changed since the search. Search again before replacing.")
                document = decode_text(raw)
                chunks, count = [], 0
                for line in document.text.splitlines(keepends=True):
                    ending = "\n" if line.endswith("\n") else ""
                    updated, replacements = replace_matches(self.pattern, line[:-1] if ending else line, self.replacement, self.regex)
                    chunks.append(updated + ending)
                    count += replacements
                new_bytes = document.to_bytes("".join(chunks))
                if new_bytes != raw:
                    atomic_write(backup_root / path.relative_to(self.root), raw)
                    # Recheck immediately before publication; backups always precede writes.
                    if path.read_bytes() != raw:
                        raise ValueError("File changed during replacement; no changes were written.")
                    atomic_write(path, new_bytes)
                    result["changed"].append(str(path))
                    result["count"] += count
            except (OSError, UnicodeError, ValueError, re.error) as error:
                result["errors"].append(f"{path}: {error}")


class SearchPanel(QWidget):
    find_requested = Signal(bool)
    replace_requested = Signal(bool)
    scan_requested = Signal(bool)
    cancel_requested = Signal()
    browse_requested = Signal()

    def __init__(self, settings):
        super().__init__()
        self.query = QLineEdit()
        self.query.setPlaceholderText("Find text or a regular expression")
        self.replacement = QLineEdit()
        self.replacement.setPlaceholderText("Replacement text")
        self.case = QCheckBox("Match case")
        self.whole = QCheckBox("Whole word")
        self.regex = QCheckBox("Regular expression")
        self.root = QLineEdit()
        self.globs = QLineEdit(settings["search_globs"])
        self.results = QTreeWidget()
        self.results.setHeaderLabels(["File / matching line", "Line", "Column"])
        self.results.setColumnWidth(0, 620)
        self.message = QLabel("Search the active file or a directory. Directory search is line-based.")
        self.message.setWordWrap(True)
        form = QFormLayout()
        form.addRow("Find", self.query)
        form.addRow("Replace with", self.replacement)
        options = QHBoxLayout()
        for widget in (self.case, self.whole, self.regex):
            options.addWidget(widget)
        options.addStretch()
        file_actions = QHBoxLayout()
        for text, callback in [("Previous", lambda: self.find_requested.emit(True)), ("Next", lambda: self.find_requested.emit(False)),
                               ("Replace", lambda: self.replace_requested.emit(False)), ("Replace all in file", lambda: self.replace_requested.emit(True))]:
            button = QPushButton(text)
            button.clicked.connect(callback)
            file_actions.addWidget(button)
        directory = QHBoxLayout()
        directory.addWidget(QLabel("Directory"))
        directory.addWidget(self.root, 2)
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse_requested.emit)
        directory.addWidget(browse)
        directory.addWidget(QLabel("Files"))
        directory.addWidget(self.globs, 2)
        self.search_button = QPushButton("Find in directory")
        self.search_button.clicked.connect(lambda: self.scan_requested.emit(False))
        self.replace_button = QPushButton("Replace directory results…")
        self.replace_button.clicked.connect(lambda: self.scan_requested.emit(True))
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setEnabled(False)
        self.cancel_button.clicked.connect(self.cancel_requested.emit)
        folder_actions = QHBoxLayout()
        for widget in (self.search_button, self.replace_button, self.cancel_button):
            folder_actions.addWidget(widget)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addLayout(options)
        layout.addLayout(file_actions)
        layout.addLayout(directory)
        layout.addLayout(folder_actions)
        layout.addWidget(self.message)
        layout.addWidget(self.results)
        self.query.returnPressed.connect(lambda: self.find_requested.emit(False))

    def pattern(self):
        return compile_pattern(self.query.text(), self.case.isChecked(), self.whole.isChecked(), self.regex.isChecked())

    def signature(self):
        return (self.query.text(), self.case.isChecked(), self.whole.isChecked(), self.regex.isChecked(), self.root.text(), self.globs.text())

    def set_busy(self, busy):
        self.search_button.setEnabled(not busy)
        self.replace_button.setEnabled(not busy)
        self.cancel_button.setEnabled(busy)
        for widget in (self.root, self.query, self.replacement, self.case, self.whole, self.regex, self.globs):
            widget.setEnabled(not busy)
