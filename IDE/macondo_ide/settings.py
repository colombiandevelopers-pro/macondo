# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""User preferences and engine tool paths."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout)

from .core import PORTS, core_records, default_core, port_label


class SettingsDialog(QDialog):
    def __init__(self, settings, core_catalog=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Macondo Settings")
        self.resize(780, 720)
        self.values = dict(settings)
        self.catalog = core_catalog or {}
        self.paths = {}
        form = QFormLayout()
        for key, label, directory in [("engine_root", "Engine directory", True), ("compiler", "Compiler (macoc)", False), ("runtime", "Runtime (macorun)", False), ("retroarch", "Emulator (RetroArch)", False)]:
            field = QLineEdit(settings[key])
            self.paths[key] = field
            button = QPushButton("Browse…")
            button.clicked.connect(lambda checked=False, f=field, d=directory: self.browse(f, d))
            row = QHBoxLayout()
            row.addWidget(field)
            row.addWidget(button)
            form.addRow(label, row)
        self.font_size = QSpinBox()
        self.font_size.setRange(8, 32)
        self.font_size.setValue(settings["font_size"])
        self.tab_width = QSpinBox()
        self.tab_width.setRange(2, 8)
        self.tab_width.setValue(settings["tab_width"])
        self.max_kb = QSpinBox()
        self.max_kb.setRange(1, 16384)
        self.max_kb.setSuffix(" KiB")
        self.max_kb.setValue(settings["search_max_kb"])
        self.wrap = QCheckBox("Wrap long lines")
        self.wrap.setChecked(settings["word_wrap"])
        self.restore = QCheckBox("Restore workspace and unsaved buffers on startup")
        self.restore.setChecked(settings["restore_session"])
        self.globs = QLineEdit(settings["search_globs"])
        form.addRow("Editor font size", self.font_size)
        form.addRow("Indent width (spaces)", self.tab_width)
        form.addRow("Maximum search file size", self.max_kb)
        form.addRow("Default file patterns", self.globs)
        form.addRow(self.wrap)
        form.addRow(self.restore)
        note = QLabel("Toolchain/SDK paths are configured in the engine's maco.config.\n"
                      "Use Macondo > Open Engine Configuration to edit that file.\n"
                      "RetroArch loads cores from its cores/ directory and BIOS/firmware from its system/ directory.\n"
                      "Builds use the engine directory as their working directory for asset paths.")
        note.setWordWrap(True)

        self.core_combos = {}
        core_box = QGroupBox("RetroArch cores per system")
        core_layout = QVBoxLayout(core_box)
        scanned = self.catalog.get("retroarch") or "no cached list found"
        core_note = QLabel(
            "Choose the core used by \"Run the game in the emulator\". The IDE reads the cached "
            "config/retroarch_cores.json at startup and never scans RetroArch by itself. After "
            "installing or removing cores, rebuild the list from the engine directory with:\n"
            "python IDE/retroarch_cores.py\n"
            f"Cached from: {scanned}")
        core_note.setWordWrap(True)
        self.core_table = QTableWidget(0, 2)
        self.core_table.setHorizontalHeaderLabels(["System", "Core"])
        self.core_table.verticalHeader().setVisible(False)
        self.core_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.core_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.core_table.setMinimumHeight(180)
        self.core_table.setMaximumHeight(240)
        current_map = settings.get("retroarch_core_map", {})
        if not isinstance(current_map, dict):
            current_map = {}
        for row, port in enumerate(port for port in PORTS if port not in ("windows", "linux", "macos")):
            system = QTableWidgetItem(port_label(port))
            system.setData(Qt.ItemDataRole.UserRole, port)
            self.core_table.insertRow(row)
            self.core_table.setItem(row, 0, system)
            combo = QComboBox()
            records = core_records(self.catalog, port)
            detected = next((record for record in records
                             if record["file"] == default_core(self.catalog, port)), None)
            if records and detected:
                combo.addItem(f"Detected default — {detected['display']} ({detected['file']})", "")
                for record in records:
                    combo.addItem(f"{record['display']} ({record['file']})", record["file"])
                chosen = current_map.get(port, "")
                index = combo.findData(chosen)
                combo.setCurrentIndex(index if index >= 0 else 0)
            else:
                combo.addItem("No compatible core installed", "")
                combo.setEnabled(False)
            self.core_table.setCellWidget(row, 1, combo)
            self.core_combos[port] = combo
        header = self.core_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        core_layout.addWidget(core_note)
        core_layout.addWidget(self.core_table)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(note)
        layout.addWidget(core_box)
        layout.addWidget(buttons)

    def browse(self, field, directory):
        value = QFileDialog.getExistingDirectory(self, "Select directory", field.text()) if directory else QFileDialog.getOpenFileName(self, "Select executable", field.text())[0]
        if value:
            field.setText(value)

    def result_settings(self):
        self.values.update({key: field.text().strip() for key, field in self.paths.items()})
        self.values.update(font_size=self.font_size.value(), tab_width=self.tab_width.value(),
                           search_max_kb=self.max_kb.value(), word_wrap=self.wrap.isChecked(),
                           restore_session=self.restore.isChecked(), search_globs=self.globs.text())
        overrides = {}
        for port, combo in self.core_combos.items():
            core = combo.currentData()
            if core:
                overrides[port] = core
        self.values["retroarch_core_map"] = overrides
        return self.values
