# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""User preferences and engine tool paths."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QFormLayout, QGroupBox,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
                               QSpinBox, QTabWidget, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from .core import (PORTS, console_matches_query, core_records, default_core,
                   emulator_backend, port_label, retrobat_choices, retrobat_default)


class SettingsDialog(QDialog):
    def __init__(self, settings, core_catalog=None, parent=None, retrobat_catalog=None):
        super().__init__(parent)
        self.setWindowTitle("Macondo Settings")
        self.resize(940, 760)
        self.values = dict(settings)
        self.catalog = core_catalog or {}
        self.retrobat_catalog = retrobat_catalog or {}
        self.paths = {}
        form = QFormLayout()
        for key, label, directory in [("engine_root", "Engine directory", True), ("compiler", "Compiler (macoc)", False), ("runtime", "Runtime (macorun)", False), ("retroarch", "RetroArch executable", False), ("retrobat", "RetroBat directory", True)]:
            field = QLineEdit(settings.get(key, ""))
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
                      "RetroBat launch uses its emulationstation/emulatorLauncher.exe and installed emulators.\n"
                      "Builds use the engine directory as their working directory for asset paths.")
        note.setWordWrap(True)

        self.core_combos = {}
        self.backend_combos = {}
        self.retrobat_combos = {}
        core_box = QGroupBox("Emulators per system (RetroArch and RetroBat)")
        core_layout = QVBoxLayout(core_box)
        scanned = self.catalog.get("retroarch") or "no cached list found"
        retrobat = self.retrobat_catalog.get("retrobat") or "no cached list found"
        core_note = QLabel(
            "Choose the launcher used by \"Run the game in the emulator\". Auto uses RetroArch when a "
            "compatible cached core exists and falls back to RetroBat when only one of its emulators "
            "supports the port. The IDE reads config/retroarch_cores.json and "
            "config/retrobat_systems.json at startup; rebuild them after installing or removing "
            "emulators from the engine directory with:\n"
            "python IDE/retroarch_cores.py\n"
            "python IDE/retrobat_systems.py\n"
            f"RetroArch cache: {scanned}\nRetroBat cache: {retrobat}")
        core_note.setWordWrap(True)
        self.core_table = QTableWidget(0, 4)
        self.core_table.setHorizontalHeaderLabels(
            ["System", "Launcher", "RetroArch core", "RetroBat emulator"])
        self.core_table.verticalHeader().setVisible(False)
        self.core_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.core_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.core_table.setMinimumHeight(220)
        self.core_table.setMaximumHeight(320)
        current_map = settings.get("retroarch_core_map", {})
        if not isinstance(current_map, dict):
            current_map = {}
        current_backend = settings.get("emulator_backend_map", {})
        if not isinstance(current_backend, dict):
            current_backend = {}
        current_retrobat = settings.get("retrobat_emulator_map", {})
        if not isinstance(current_retrobat, dict):
            current_retrobat = {}
        for row, port in enumerate(port for port in PORTS if port not in ("windows", "linux", "macos")):
            system = QTableWidgetItem(port_label(port))
            system.setData(Qt.ItemDataRole.UserRole, port)
            self.core_table.insertRow(row)
            self.core_table.setItem(row, 0, system)

            backend = QComboBox()
            detected = emulator_backend(settings, port, self.catalog, self.retrobat_catalog)
            auto_label = {"retroarch": "Auto — RetroArch", "retrobat": "Auto — RetroBat",
                          "custom": "Auto — Other emulator"}.get(
                detected, "Auto — no emulator detected")
            backend.addItem(auto_label, "")
            backend.addItem("RetroArch", "retroarch")
            backend.addItem("RetroBat", "retrobat")
            backend.addItem("Other emulator (custom)", "custom")
            chosen_backend = current_backend.get(port, "")
            backend_index = backend.findData(chosen_backend)
            backend.setCurrentIndex(backend_index if backend_index >= 0 else 0)
            self.core_table.setCellWidget(row, 1, backend)
            self.backend_combos[port] = backend

            combo = QComboBox()
            records = core_records(self.catalog, port)
            detected_core = next((record for record in records
                                  if record["file"] == default_core(self.catalog, port)), None)
            if records and detected_core:
                combo.addItem(f"Detected default — {detected_core['display']} ({detected_core['file']})", "")
                for record in records:
                    combo.addItem(f"{record['display']} ({record['file']})", record["file"])
                chosen = current_map.get(port, "")
                index = combo.findData(chosen)
                combo.setCurrentIndex(index if index >= 0 else 0)
            else:
                combo.addItem("No compatible core installed", "")
                combo.setEnabled(False)
            self.core_table.setCellWidget(row, 2, combo)
            self.core_combos[port] = combo

            retrobat_combo = QComboBox()
            rb_records = retrobat_choices(self.retrobat_catalog, port)
            rb_default = next((record for record in rb_records
                               if record["key"] == retrobat_default(self.retrobat_catalog, port)), None)
            if rb_records and rb_default:
                retrobat_combo.addItem(f"Detected default — {rb_default['display']}", "")
                for record in rb_records:
                    suffix = "" if record["available"] else " — not installed"
                    retrobat_combo.addItem(f"{record['display']}{suffix}", record["key"])
                chosen = current_retrobat.get(port, "")
                index = retrobat_combo.findData(chosen)
                retrobat_combo.setCurrentIndex(index if index >= 0 else 0)
            else:
                retrobat_combo.addItem("No RetroBat system/emulator", "")
                retrobat_combo.setEnabled(False)
            self.core_table.setCellWidget(row, 3, retrobat_combo)
            self.retrobat_combos[port] = retrobat_combo
        header = self.core_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search console / system…")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter_systems)
        core_layout.addWidget(core_note)
        core_layout.addWidget(self.search)
        core_layout.addWidget(self.core_table)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        general_tab = QWidget()
        general_layout = QVBoxLayout(general_tab)
        general_layout.addLayout(form)
        general_layout.addWidget(note)
        general_layout.addStretch(1)

        emulators_tab = QWidget()
        emulators_layout = QVBoxLayout(emulators_tab)
        emulators_layout.addWidget(core_box)

        tabs = QTabWidget()
        tabs.addTab(general_tab, "General")
        tabs.addTab(emulators_tab, "Emulators per system")

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

    def filter_systems(self, query: str = ""):
        for row in range(self.core_table.rowCount()):
            item = self.core_table.item(row, 0)
            port = item.data(Qt.ItemDataRole.UserRole) if item is not None else ""
            label = item.text() if item is not None else ""
            self.core_table.setRowHidden(
                row, not console_matches_query(query, str(port), label))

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
        backends = {port: combo.currentData() for port, combo in self.backend_combos.items()
                    if combo.currentData()}
        self.values["emulator_backend_map"] = backends
        retrobat_overrides = {port: combo.currentData() for port, combo in self.retrobat_combos.items()
                              if combo.currentData()}
        self.values["retrobat_emulator_map"] = retrobat_overrides
        return self.values
