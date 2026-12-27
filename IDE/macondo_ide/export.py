# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Modal dialog that selects the export console and the destination file."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QVBoxLayout)

from .core import (PORT_NOTES, PORTS, console_matches_query, core_records,
                   custom_emulator_entry, default_core, emulator_backend, export_filename,
                   port_label, selected_retrobat)


class ExportDialog(QDialog):
    """Choose a target (desktop or console) and where to write the build."""

    def __init__(self, source: Path, export_dir: Path, port: str | None = None,
                 parent=None, run_emulator: bool = False, core_catalog: dict | None = None,
                 core_map: dict | None = None, retrobat_catalog: dict | None = None,
                 backend_map: dict | None = None, retrobat_emulator_map: dict | None = None,
                 custom_emulator_map: dict | None = None, engine_root: str = "",
                 other_emulators: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Export Script")
        self.setModal(True)
        self.resize(700, 470)
        self.source = Path(source)
        self.export_dir = Path(export_dir)
        self.core_catalog = core_catalog or {}
        self.core_map = core_map if isinstance(core_map, dict) else {}
        self.retrobat_catalog = retrobat_catalog or {}
        self.backend_map = backend_map if isinstance(backend_map, dict) else {}
        self.retrobat_map = retrobat_emulator_map if isinstance(retrobat_emulator_map, dict) else {}
        self.custom_map = custom_emulator_map if isinstance(custom_emulator_map, dict) else {}
        self.engine_root = str(engine_root or "")
        self.other_emulators = str(other_emulators or "")
        self._emulator_choice = bool(run_emulator)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search console / platform…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_ports)
        self.target = QListWidget()
        self.target.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        for name in PORTS:
            item = QListWidgetItem(port_label(name))
            item.setData(Qt.ItemDataRole.UserRole, name)
            self.target.addItem(item)
        if port in PORTS:
            self.target.setCurrentRow(list(PORTS).index(port))
        else:
            self.target.setCurrentRow(0)
        self.output = QLineEdit()
        self.output.setText(str(self.suggestion(self.port())))
        browse = QPushButton("Browse…")
        browse.clicked.connect(self.browse)
        row = QHBoxLayout()
        row.addWidget(self.output)
        row.addWidget(browse)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.run_emulator = QCheckBox("Run the game in the emulator after exporting")
        self.core_label = QLabel()
        self.core_label.setWordWrap(True)
        self.run_emulator.toggled.connect(self._remember_emulator)
        self._update_emulator_choice()
        form = QFormLayout()
        form.addRow("Script", QLabel(str(self.source)))
        form.addRow("Search", self.search)
        form.addRow("Console / platform", self.target)
        form.addRow("Destination file", row)
        form.addRow("Emulator core", self.core_label)
        form.addRow("", self.run_emulator)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Export")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.note)
        layout.addWidget(buttons)
        self.previous_port = self.port()
        self.target.currentRowChanged.connect(self.port_changed)
        self.update_note()

    def filter_ports(self, query: str = ""):
        current = self.target.currentItem()
        first_visible = None
        for row in range(self.target.count()):
            item = self.target.item(row)
            port = item.data(Qt.ItemDataRole.UserRole)
            visible = console_matches_query(query, port, item.text())
            item.setHidden(not visible)
            if visible and first_visible is None:
                first_visible = row
        if current is not None and current.isHidden() and first_visible is not None:
            self.target.setCurrentRow(first_visible)

    def port(self) -> str:
        item = self.target.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item is not None else next(iter(PORTS))

    def suggestion(self, port: str) -> Path:
        return self.export_dir / export_filename(self.source, port)

    def port_changed(self, row=None):
        port = self.port()
        current = Path(self.output.text().strip()) if self.output.text().strip() else None
        # Keep a user-chosen directory/name; only follow the console's extension.
        if current is None or current == self.suggestion(self.previous_port):
            self.output.setText(str(self.suggestion(port)))
        else:
            suffix = PORTS[port]
            name = current.with_suffix(suffix) if suffix else current.with_suffix("")
            self.output.setText(str(name))
        self.previous_port = port
        self._update_emulator_choice()
        self.update_note()

    def _remember_emulator(self, checked):
        if self.run_emulator.isEnabled():
            self._emulator_choice = checked

    def _update_emulator_choice(self):
        port = self.port()
        emulator_settings = {"emulator_backend_map": self.backend_map,
                             "custom_emulator_map": self.custom_map,
                             "engine_root": self.engine_root,
                             "other_emulators": self.other_emulators}
        backend = emulator_backend(emulator_settings, port,
                                   self.core_catalog, self.retrobat_catalog)
        supported = backend in ("retroarch", "retrobat", "custom")
        self.run_emulator.setEnabled(supported)
        self.run_emulator.setChecked(supported and self._emulator_choice)
        if backend == "retroarch":
            records = core_records(self.core_catalog, port)
            wanted = self.core_map.get(port) or default_core(self.core_catalog, port)
            chosen = next((record for record in records if record["file"] == wanted),
                          records[0] if records else None)
            if chosen:
                self.core_label.setText(f"RetroArch — {chosen['display']} ({chosen['file']})")
            else:
                self.core_label.setText("RetroArch — no compatible core installed")
            self.run_emulator.setToolTip("Open the exported ROM in RetroArch with this console's "
                                         "selected core. Change it in Macondo > Settings.")
        elif backend == "retrobat":
            choice = selected_retrobat({"retrobat_emulator_map": self.retrobat_map},
                                       self.retrobat_catalog, port)
            if choice and choice.get("available", True):
                self.core_label.setText(f"RetroBat — {choice['display']}")
                self.run_emulator.setToolTip("Open the exported ROM with this RetroBat emulator. "
                                             "Change it in Macondo > Settings.")
            else:
                self.core_label.setText(
                    f"RetroBat — {choice['display']} is not installed" if choice
                    else "RetroBat — no compatible emulator installed")
                self.run_emulator.setEnabled(False)
                self.run_emulator.setChecked(False)
                self.run_emulator.setToolTip("No installed RetroBat emulator was detected for this console.")
        elif backend == "custom":
            entry = custom_emulator_entry(emulator_settings, port)
            name = entry["display"] if entry else port_label(port)
            self.core_label.setText(f"Other emulator — {name}")
            self.run_emulator.setToolTip("Open the exported file with the configured standalone emulator.")
        else:
            if core_records(self.core_catalog, port):
                self.core_label.setText("RetroArch — no compatible core installed")
            elif (self.retrobat_catalog.get("ports") or {}).get(port):
                self.core_label.setText("RetroBat — no compatible emulator installed")
            else:
                self.core_label.setText("No compatible RetroArch core or RetroBat emulator in the "
                                        "cached lists. Run IDE/retroarch_cores.py and "
                                        "IDE/retrobat_systems.py after installing one.")
            self.run_emulator.setToolTip("No compatible RetroArch core or RetroBat emulator was "
                                         "detected for this console.")

    def update_note(self):
        self.note.setText(PORT_NOTES.get(self.port(), ""))

    def browse(self):
        port = self.port()
        suffix = PORTS[port]
        pattern = f"{port_label(port)} (*{suffix});;All files (*)" if suffix else "All files (*)"
        name, _ = QFileDialog.getSaveFileName(self, f"Export to {port_label(port)}", self.output.text(), pattern)
        if name:
            self.output.setText(name)

    def result_values(self) -> tuple[str, Path]:
        port = self.port()
        output = Path(self.output.text().strip()).expanduser()
        suffix = PORTS[port]
        if suffix and output.suffix.lower() != suffix:
            output = output.with_suffix(suffix)
        return port, output

    def run_after_export(self) -> bool:
        return self.run_emulator.isEnabled() and self.run_emulator.isChecked()

    def accept(self):
        if not self.output.text().strip():
            self.note.setText("Choose a destination file.")
            return
        super().accept()
