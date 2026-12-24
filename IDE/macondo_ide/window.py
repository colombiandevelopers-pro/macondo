# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Main workspace, session recovery and Macondo build integration."""
from __future__ import annotations

import base64
import hashlib
import json
import locale
import os
from pathlib import Path
import re
import subprocess
import sys

from PySide6.QtCore import QDir, QFileInfo, QProcess, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QTextCursor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QDockWidget,
                               QFileDialog, QFileIconProvider, QFileSystemModel, QInputDialog, QLabel,
                               QMainWindow, QMenu, QMessageBox, QPlainTextEdit,
                               QTabWidget, QToolBar, QTreeView, QTreeWidgetItem)

from . import __version__
from .core import (APP_NAME, AUDIO_SUFFIXES, CONFIG_DIR, DESKTOP_PROFILE, IDE_ROOT, IMAGE_SUFFIXES, PORTS,
                   TEXT_SUFFIXES, TextFile, atomic_write, build_command, check_command, decode_text,
                   default_settings, emulator_command, export_filename, find_profile, load_core_catalog,
                   load_retrobat_catalog, load_json, load_target_profiles, parity_command, profile_label,
                   profile_pcode_path, replace_matches, runtime_command, save_json, port_label)
from .audio import AudioPlayer
from .editor import CodeEditor, ImageViewer
from .export import ExportDialog
from .search import SearchPanel, SearchWorker
from .settings import SettingsDialog

FILE_FILTER = "Supported files (*.maco *.m8t *.h *.hpp *.c *.cpp *.json *.xml *.png *.jpg *.jpeg *.bmp *.wav *.ogg *.mp3 *.tmx *.tsx *.tmj *.tsj);;Text files (*.txt *.md *.ini *.config);;Audio files (*.m8t *.wav *.ogg *.mp3);;All files (*)"


def py_to_qt(text, offset):
    return len(text[:offset].encode("utf-16-le")) // 2


def qt_to_py(text, offset):
    return len(text.encode("utf-16-le")[:offset * 2].decode("utf-16-le", errors="ignore"))


class GenericFileIcons(QFileIconProvider):
    """Avoid shell icon extraction locking newly generated Windows executables."""

    def icon(self, info):
        if isinstance(info, QFileInfo):
            kind = QFileIconProvider.IconType.Folder if info.isDir() else QFileIconProvider.IconType.File
            return super().icon(kind)
        return super().icon(info)


class MainWindow(QMainWindow):
    operation_finished = Signal(int)

    def __init__(self, config_dir=None, restore=True):
        super().__init__()
        self.config_dir = Path(config_dir or CONFIG_DIR)
        self.settings = default_settings()
        saved = load_json(self.config_dir / "settings.json", {})
        if isinstance(saved, dict):
            self.settings.update({k: v for k, v in saved.items() if k in self.settings})
        for key in ("engine_root", "compiler", "runtime", "retroarch", "retrobat"):
            value = str(self.settings.get(key, "")).strip()
            if not value:
                continue
            path = Path(value).expanduser()
            self.settings[key] = str((IDE_ROOT / path).resolve() if not path.is_absolute() else path)
        self.root = Path(self.settings["engine_root"])
        if not self.root.is_dir():
            self.root = IDE_ROOT.parent
        # Cached at startup: rebuilding is the job of the two catalogue scripts.
        self.core_catalog = load_core_catalog(self.config_dir)
        self.retrobat_catalog = load_retrobat_catalog(self.config_dir)
        self.last_directory = self.root
        self.recent_files = []
        self.search_worker = None
        self.last_search = None
        self.last_search_signature = None
        self.search_locked = []
        self.process = None
        self.process_callback = None
        self.pending_retry = None
        self.retry_timer = QTimer(self)
        self.retry_timer.setSingleShot(True)
        self.retry_timer.timeout.connect(self.retry_process)
        self.process_output_tail = ""
        self.process_retries = 0
        self.process_command = None
        self.untitled_counter = 0
        self.restoring = False
        self.closing = False
        self.resize(1240, 800)
        self.setMinimumSize(780, 520)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.update_status)
        self.setCentralWidget(self.tabs)
        self.create_tree()
        self.create_search()
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumBlockCount(5000)
        self.output_dock = QDockWidget("Build Output", self)
        self.output_dock.setObjectName("output")
        self.output_dock.setWidget(self.output)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.output_dock)
        self.output_dock.hide()
        self.create_actions()
        self.status_label = QLabel()
        self.statusBar().addPermanentWidget(self.status_label)
        self.set_root(self.root)
        if restore and self.settings.get("restore_session", True):
            self.restore_session()
        if not self.tabs.count():
            self.new_file()
        self.update_status()
        self.autosave = QTimer(self)
        self.autosave.setInterval(20000)
        self.autosave.timeout.connect(self.checkpoint)
        self.autosave.start()
        self.resizeDocks([self.tree_dock], [255], Qt.Orientation.Horizontal)
        QApplication.instance().applicationStateChanged.connect(self.application_state_changed)
        if not self.core_catalog and not self.retrobat_catalog:
            self.statusBar().showMessage(
                "Emulator lists not found. Run IDE/retroarch_cores.py and IDE/retrobat_systems.py "
                "to enable emulator launch.", 12000)

    def application_state_changed(self, state):
        if state == Qt.ApplicationState.ApplicationActive and not self.closing:
            self.check_external_changes()

    def create_tree(self):
        self.model = QFileSystemModel(self)
        self.file_icons = GenericFileIcons()
        self.model.setIconProvider(self.file_icons)
        self.model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot)
        self.model.setReadOnly(True)
        self.tree = QTreeView()
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(True)
        for column in range(1, 4):
            self.tree.hideColumn(column)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.doubleClicked.connect(self.tree_open)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree_dock = QDockWidget("Explorer", self)
        self.tree_dock.setObjectName("explorer")
        self.tree_dock.setWidget(self.tree)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.tree_dock)

    def create_search(self):
        self.search = SearchPanel(self.settings)
        self.search.find_requested.connect(self.find_text)
        self.search.replace_requested.connect(self.replace_text)
        self.search.scan_requested.connect(self.directory_search)
        self.search.cancel_requested.connect(self.cancel_search)
        self.search.browse_requested.connect(self.browse_search_root)
        self.search.results.itemActivated.connect(self.open_search_hit)
        self.search_dock = QDockWidget("Find and Replace", self)
        self.search_dock.setObjectName("search")
        self.search_dock.setWidget(self.search)
        self.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.search_dock)
        self.search_dock.hide()

    def action(self, menu, text, callback, shortcut=None, checkable=False, checked=False):
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(QKeySequence(shortcut))
        action.setCheckable(checkable)
        if checkable:
            action.setChecked(checked)
        action.triggered.connect(callback)
        menu.addAction(action)
        return action

    def create_actions(self):
        menu = self.menuBar().addMenu("&File")
        self.new_action = self.action(menu, "&New File", lambda: self.new_file(), "Ctrl+N")
        self.open_action = self.action(menu, "&Open File…", self.open_file_dialog, "Ctrl+O")
        self.folder_action = self.action(menu, "Open &Directory…", self.open_directory, "Ctrl+Shift+O")
        self.recent_menu = menu.addMenu("Recent Files")
        menu.addSeparator()
        self.save_action = self.action(menu, "&Save", lambda: self.save_current(), "Ctrl+S")
        self.action(menu, "Save &As…", lambda: self.save_current(save_as=True), "Ctrl+Shift+S")
        self.action(menu, "Save A&ll", self.save_all, "Ctrl+Alt+S")
        self.action(menu, "Reload from Disk…", self.reload_current)
        menu.addSeparator()
        self.action(menu, "&Close Tab", lambda: self.close_tab(self.tabs.currentIndex()), "Ctrl+W")
        self.action(menu, "Close All Tabs", self.close_all)
        self.action(menu, "E&xit", self.close, "Alt+F4")
        menu = self.menuBar().addMenu("&Edit")
        for text, method, shortcut in [("Undo", "undo", "Ctrl+Z"), ("Redo", "redo", "Ctrl+Y"), ("Cut", "cut", "Ctrl+X"), ("Copy", "copy", "Ctrl+C"), ("Paste", "paste", "Ctrl+V"), ("Select All", "selectAll", "Ctrl+A")]:
            self.action(menu, text, lambda checked=False, name=method: self.edit_command(name), shortcut)
        menu.addSeparator()
        self.action(menu, "Find…", lambda: self.show_search(False), "Ctrl+F")
        self.action(menu, "Replace…", lambda: self.show_search(False, True), "Ctrl+H")
        self.action(menu, "Find Next", lambda: self.find_text(False), "F3")
        self.action(menu, "Find Previous", lambda: self.find_text(True), "Shift+F3")
        self.action(menu, "Find in Directory…", lambda: self.show_search(True), "Ctrl+Shift+F")
        self.action(menu, "Replace in Directory…", lambda: self.show_search(True, True), "Ctrl+Shift+H")
        self.action(menu, "Go to Line…", self.go_to_line, "Ctrl+G")
        menu = self.menuBar().addMenu("&View")
        for dock in (self.tree_dock, self.search_dock, self.output_dock):
            menu.addAction(dock.toggleViewAction())
        self.tree_dock.toggleViewAction().setShortcut(QKeySequence("Ctrl+B"))
        self.tabbar_action = self.action(menu, "Show Tab Bar", lambda checked: self.tabs.tabBar().setVisible(checked), checkable=True, checked=True)
        self.action(menu, "Next Tab", lambda: self.cycle_tab(1), "Ctrl+Tab")
        self.action(menu, "Previous Tab", lambda: self.cycle_tab(-1), "Ctrl+Shift+Tab")
        self.action(menu, "Word Wrap", self.toggle_wrap, checkable=True, checked=self.settings["word_wrap"])
        menu = self.menuBar().addMenu("&Macondo")
        self.compile_action = self.action(menu, "Compile Selected Script", lambda: self.compile_source(), "F7")
        self.run_action = self.action(menu, "Compile and Run", lambda: self.compile_source(run=True), "F5")
        self.export_action = self.action(menu, "Export Selected Script…", lambda: self.export_dialog(), "Ctrl+E")
        self.export_actions = [self.export_action]
        self.stop_action = self.action(menu, "Stop Build / Run", self.stop_process, "Shift+F5")
        self.stop_action.setEnabled(False)
        menu.addSeparator()
        # Target profiles: run the game on the desktop with the limits of a
        # console, and check it before exporting (no console SDK needed).
        self.check_action = self.action(menu, "Check Script for Test Profile", lambda: self.check_source(), "Ctrl+F7")
        self.check_all_action = self.action(menu, "Check Script for All Profiles", lambda: self.check_source(every=True))
        self.parity_action = self.action(menu, "Compare Desktop vs Console (frame by frame)",
                                         lambda: self.compare_source(), "Ctrl+Shift+F7")
        self.export_actions += [self.check_action, self.check_all_action, self.parity_action]
        menu.addSeparator()
        self.action(menu, "Settings…", self.open_settings)
        self.action(menu, "Open Engine Configuration", self.open_engine_config)
        self.action(menu, "Open Build Documentation", lambda: self.open_file(Path(self.settings["engine_root"]) / "BUILDING.md"))
        self.action(menu, "Show Engine Directory", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.settings["engine_root"])))
        menu = self.menuBar().addMenu("&Help")
        self.action(menu, "IDE Guide", lambda: self.open_file(IDE_ROOT / "README.md"))
        self.action(menu, "About", lambda: QMessageBox.about(self, "About Macondo IDE", f"Macondo IDE {__version__}\nA minimal PySide6 workspace for Macondo scripts and assets.\nLicensed under GNU GPL version 2."))
        toolbar = QToolBar("Main", self)
        toolbar.setObjectName("main_toolbar")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        for action in (self.new_action, self.open_action, self.folder_action, self.save_action):
            toolbar.addAction(action)
        toolbar.addSeparator()
        for action in (self.compile_action, self.run_action, self.export_action, self.stop_action):
            toolbar.addAction(action)
        toolbar.addSeparator()
        toolbar.addWidget(QLabel(" Test profile: "))
        self.profile_combo = QComboBox()
        self.profile_combo.setObjectName("test_profile")
        self.profile_combo.setToolTip(
            "Compile and Run (F5) uses this profile: the console's #if branches and assets,\n"
            "its entity cap, screen size, camera and frame rate. Warnings appear in Build Output.")
        self.populate_profiles()
        self.profile_combo.currentIndexChanged.connect(self.profile_changed)
        toolbar.addWidget(self.profile_combo)
        toolbar.addAction(self.check_action)

    def populate_profiles(self):
        self.target_profiles = load_target_profiles(self.settings)
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        self.profile_combo.addItem("Desktop (no limits)", DESKTOP_PROFILE)
        for profile in self.target_profiles:
            self.profile_combo.addItem(profile_label(profile), profile["port"])
        wanted = self.settings.get("test_profile", DESKTOP_PROFILE)
        index = self.profile_combo.findData(wanted)
        self.profile_combo.setCurrentIndex(index if index >= 0 else 0)
        self.profile_combo.blockSignals(False)

    def profile_changed(self, _index):
        self.settings["test_profile"] = self.profile_combo.currentData() or DESKTOP_PROFILE
        save_json(self.config_dir / "settings.json", self.settings)
        self.update_status()

    def current_profile(self):
        port = self.settings.get("test_profile", DESKTOP_PROFILE)
        return None if port == DESKTOP_PROFILE else find_profile(self.target_profiles, port)

    def editors(self):
        return [self.tabs.widget(i) for i in range(self.tabs.count()) if isinstance(self.tabs.widget(i), CodeEditor)]

    def active_editor(self):
        widget = self.tabs.currentWidget()
        return widget if isinstance(widget, CodeEditor) else None

    def error(self, title, error):
        box = QMessageBox(QMessageBox.Icon.Warning, title, str(error), parent=self)
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.exec()

    def add_editor(self, editor, name=None):
        self.untitled_counter += 1
        editor.untitled_name = name or f"Untitled {self.untitled_counter}.maco"
        index = self.tabs.addTab(editor, "")
        editor.document().modificationChanged.connect(lambda _: self.update_tab(editor))
        editor.cursorPositionChanged.connect(self.update_status)
        self.update_tab(editor)
        self.tabs.setCurrentIndex(index)
        editor.setFocus()
        return editor

    def new_file(self):
        return self.add_editor(CodeEditor(self.settings))

    def update_tab(self, editor):
        index = self.tabs.indexOf(editor)
        if index < 0:
            return
        self.tabs.setTabText(index, (editor.path.name if editor.path else editor.untitled_name) + (" •" if editor.document().isModified() else ""))
        self.tabs.setTabToolTip(index, str(editor.path) if editor.path else "Unsaved file")
        self.update_status()

    def update_status(self, *_):
        widget = self.tabs.currentWidget()
        path = getattr(widget, "path", None)
        title = f"{path.name} ({path})" if path else "Workspace"
        self.setWindowTitle(f"{title} — {APP_NAME}")
        editor = self.active_editor()
        if hasattr(self, "status_label"):
            if editor:
                cursor = editor.textCursor()
                newline = {"\n": "LF", "\r\n": "CRLF", "\r": "CR"}[editor.file_info.newline]
                self.status_label.setText(f"Ln {cursor.blockNumber() + 1}, Col {cursor.positionInBlock() + 1}   |   {editor.file_info.encoding.upper()} / {newline}")
            else:
                if isinstance(widget, AudioPlayer):
                    self.status_label.setText("Audio player (one-shot playback)")
                elif isinstance(widget, ImageViewer):
                    self.status_label.setText("Image viewer")
                else:
                    self.status_label.setText("Ready")

    def set_root(self, root):
        self.root = Path(root).resolve()
        self.model.setRootPath(str(self.root))
        self.tree.setRootIndex(self.model.index(str(self.root)))
        self.tree_dock.setWindowTitle(f"Explorer — {self.root.name or self.root}")
        self.search.root.setText(str(self.root))
        self.last_directory = self.root

    def open_directory(self):
        path = QFileDialog.getExistingDirectory(self, "Open directory", str(self.last_directory))
        if path:
            self.set_root(Path(path))
            self.tree_dock.show()
            self.checkpoint()

    def open_file_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(self, "Open files", str(self.last_directory), FILE_FILTER)
        for path in paths:
            self.open_file(Path(path), adopt_root=True)

    def play_audio_file(self, path):
        """Launch the standalone Macondo Python player for an audio file."""
        path = Path(path).resolve()
        engine_root = Path(self.settings.get("engine_root", IDE_ROOT.parent.parent))
        candidates = [
            engine_root / "tools" / "m8t" / "m8t_player.py",
        ]
        if getattr(sys, "frozen", False):
            executable_dir = Path(sys.executable).resolve().parent
            candidates.extend([
                executable_dir / "tools" / "m8t" / "m8t_player.py",
                executable_dir / "_internal" / "tools" / "m8t" / "m8t_player.py",
            ])
        player_script = next((item for item in candidates if item.is_file()), candidates[0])
        if not player_script.is_file():
            self.error("Python player not found", f"Missing player script: {player_script}")
            return False
        python = Path(sys.executable)
        if getattr(sys, "frozen", False):
            frozen_dir = Path(sys.executable).resolve().parent
            candidates = [
                engine_root / "IDE" / ".venv" / "Scripts" / "python.exe",
                frozen_dir / "python.exe",
                frozen_dir / "_internal" / "python.exe",
                Path(os.environ.get("PYTHON", "python.exe")),
            ]
            python = next((item for item in candidates if item.is_file()), Path(os.environ.get("PYTHON", "python.exe")))
        try:
            subprocess.Popen([str(python), str(player_script), str(path)], cwd=str(engine_root))
            self.status_label.setText(f"Opened Python player: {path.name}")
            return True
        except (OSError, subprocess.SubprocessError) as error:
            self.error("Cannot open Python player", error)
            return False

    def open_file(self, path, adopt_root=False, as_text=False):
        path = Path(path).resolve()
        suffix = path.suffix.lower()
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            if getattr(widget, "path", None) != path:
                continue
            if as_text and not isinstance(widget, CodeEditor):
                continue
            if not as_text and isinstance(widget, CodeEditor) and suffix in AUDIO_SUFFIXES:
                continue
            self.tabs.setCurrentIndex(index)
            return widget
        try:
            if suffix in AUDIO_SUFFIXES and not as_text:
                self.play_audio_file(path)
                return None
            elif suffix in IMAGE_SUFFIXES:
                widget = ImageViewer(path)
                index = self.tabs.addTab(widget, path.name)
                self.tabs.setTabToolTip(index, str(path))
                self.tabs.setCurrentIndex(index)
            else:
                widget = self.add_editor(CodeEditor(self.settings, path))
            if adopt_root and not path.is_relative_to(self.root):
                self.set_root(path.parent)
            self.last_directory = path.parent
            self.recent_files = [str(path)] + [p for p in self.recent_files if p != str(path)]
            self.recent_files = self.recent_files[:15]
            self.refresh_recent()
            self.tree.setCurrentIndex(self.model.index(str(path)))
            return widget
        except (OSError, UnicodeError, ValueError, RuntimeError) as error:
            if not self.restoring:
                self.error("Cannot open file", error)
            return None

    def refresh_recent(self):
        self.recent_menu.clear()
        for path in self.recent_files:
            self.action(self.recent_menu, path, lambda checked=False, p=path: self.open_file(Path(p), adopt_root=True))
        if not self.recent_files:
            self.recent_menu.addAction("No recent files").setEnabled(False)

    def tree_open(self, index):
        path = Path(self.model.filePath(index))
        if path.is_file():
            if path.suffix.lower() in AUDIO_SUFFIXES:
                self.play_audio_file(path)
            else:
                self.open_file(path)

    def tree_menu(self, point):
        index = self.tree.indexAt(point)
        if not index.isValid():
            return
        self.tree.setCurrentIndex(index)
        path = Path(self.model.filePath(index))
        menu = QMenu(self)
        if path.is_file():
            self.action(menu, "Open", lambda: self.open_file(path))
            if path.suffix.lower() in AUDIO_SUFFIXES:
                self.action(menu, "Play Sound File", lambda: self.play_audio_file(path))
            if path.suffix.lower() in AUDIO_SUFFIXES and path.suffix.lower() in TEXT_SUFFIXES:
                self.action(menu, "Open as Text", lambda: self.open_file(path, as_text=True))
        self.action(menu, "Open Containing Directory", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(path if path.is_dir() else path.parent))))
        self.action(menu, "Use as Workspace Directory", lambda: self.set_root(path if path.is_dir() else path.parent))
        self.action(menu, "Find in Directory…", lambda: self.search_directory_from_tree(path))
        if path.suffix.lower() == ".maco":
            menu.addSeparator()
            self.action(menu, "Compile Script", lambda: self.compile_source(source=path))
            self.action(menu, "Export…", lambda: self.export_dialog(path))
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def search_directory_from_tree(self, path):
        self.show_search(True)
        self.search.root.setText(str(path if path.is_dir() else path.parent))

    def save_current(self, save_as=False):
        editor = self.active_editor()
        return self.save_editor(editor, save_as) if editor else True

    def save_editor(self, editor, save_as=False):
        if not self.tabs.isEnabled():
            self.error("Directory operation in progress", "Wait for directory replacement to finish before saving files.")
            return False
        path = editor.path
        if save_as or path is None:
            suggestion = path or self.last_directory / editor.untitled_name
            name, _ = QFileDialog.getSaveFileName(self, "Save file", str(suggestion), "Macondo script (*.maco);;All files (*)")
            if not name:
                return False
            path = Path(name).resolve()
            if any(other is not editor and other.path == path for other in self.editors()):
                self.error("Cannot save file", "This path is already open in another tab.")
                return False
        try:
            if path == editor.path and path.exists() and path.read_bytes() != editor.disk_bytes:
                answer = QMessageBox.warning(self, "File changed on disk", "The file was changed outside this editor. Overwrite those changes?", QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                if answer != QMessageBox.StandardButton.Save:
                    return False
            data = editor.file_info.to_bytes(editor.toPlainText())
            atomic_write(path, data)
            editor.path = path
            editor.disk_bytes = data
            editor.file_info.text = editor.toPlainText()
            editor.highlighter.suffix = path.suffix.lower()
            editor.highlighter.rehighlight()
            editor.document().setModified(False)
            self.last_directory = path.parent
            self.update_tab(editor)
            self.statusBar().showMessage(f"Saved {path.name}", 3000)
            return True
        except (OSError, UnicodeError) as error:
            self.error("Cannot save file", error)
            return False

    def save_all(self):
        for editor in self.editors():
            if editor.document().isModified() or editor.path is None:
                if not self.save_editor(editor):
                    return False
        return True

    def confirm_editor(self, editor):
        if not editor.document().isModified():
            return True
        answer = QMessageBox.question(self, "Unsaved changes", f"Save changes to {editor.path.name if editor.path else editor.untitled_name}?", QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Save)
        if answer == QMessageBox.StandardButton.Cancel:
            return False
        return self.save_editor(editor) if answer == QMessageBox.StandardButton.Save else True

    def close_tab(self, index):
        if index < 0 or self.search_locked:
            return False
        widget = self.tabs.widget(index)
        if isinstance(widget, CodeEditor) and not self.confirm_editor(widget):
            return False
        self.tabs.removeTab(index)
        widget.deleteLater()
        self.checkpoint()
        return True

    def close_all(self):
        while self.tabs.count():
            if not self.close_tab(self.tabs.count() - 1):
                break

    def reload_editor(self, editor):
        try:
            if editor.path.stat().st_size > 16 * 1024 * 1024:
                raise ValueError("This file exceeds the 16 MiB editor limit.")
            raw = editor.path.read_bytes()
            info = decode_text(raw)
            position = editor.textCursor().position()
            scroll = editor.verticalScrollBar().value()
            editor.setPlainText(info.text)
            editor.file_info = info
            editor.disk_bytes = raw
            editor.document().setModified(False)
            cursor = editor.textCursor()
            cursor.setPosition(min(position, editor.document().characterCount() - 1))
            editor.setTextCursor(cursor)
            editor.verticalScrollBar().setValue(scroll)
            return True
        except (OSError, UnicodeError, ValueError) as error:
            self.error("Cannot reload file", error)
            return False

    def reload_current(self):
        editor = self.active_editor()
        if editor and editor.path:
            if editor.document().isModified() and QMessageBox.question(self, "Reload file", "Discard the unsaved changes and reload from disk?") != QMessageBox.StandardButton.Yes:
                return
            self.reload_editor(editor)

    def check_external_changes(self):
        if self.restoring or self.search_locked:
            return
        for editor in self.editors():
            if editor.path and not editor.document().isModified():
                try:
                    if editor.path.read_bytes() != editor.disk_bytes:
                        self.reload_editor(editor)
                except OSError:
                    pass

    def edit_command(self, name):
        focused = QApplication.focusWidget()
        target = focused if hasattr(focused, name) else self.active_editor()
        if target and hasattr(target, name):
            getattr(target, name)()

    def cycle_tab(self, delta):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + delta) % self.tabs.count())

    def toggle_wrap(self, checked):
        self.settings["word_wrap"] = checked
        for editor in self.editors():
            editor.apply_settings(self.settings)

    def go_to_line(self):
        editor = self.active_editor()
        if editor:
            value, ok = QInputDialog.getInt(self, "Go to line", "Line number", editor.textCursor().blockNumber() + 1, 1, editor.blockCount())
            if ok:
                editor.goto(value)

    def show_search(self, directory=False, replacement=False):
        self.search_dock.show()
        self.search_dock.raise_()
        editor = self.active_editor()
        if editor and editor.textCursor().hasSelection():
            text = editor.textCursor().selectedText()
            if "\u2029" not in text:
                self.search.query.setText(text)
        self.search.query.setFocus()
        self.search.query.selectAll()
        if directory and not self.search.root.text():
            self.search.root.setText(str(self.root))

    def select_match(self, editor, text, match):
        cursor = editor.textCursor()
        cursor.setPosition(py_to_qt(text, match.start()))
        cursor.setPosition(py_to_qt(text, match.end()), QTextCursor.MoveMode.KeepAnchor)
        editor.setTextCursor(cursor)
        editor.centerCursor()

    def find_text(self, backwards=False):
        editor = self.active_editor()
        if not editor:
            return
        try:
            pattern = self.search.pattern()
            text = editor.toPlainText()
            cursor = editor.textCursor()
            start = qt_to_py(text, cursor.selectionStart() if backwards else cursor.selectionEnd())
            matches = list(pattern.finditer(text))
            if not matches:
                self.search.message.setText("No matches in the active file.")
                return
            if backwards:
                candidates = [m for m in matches if m.end() <= start and (m.start() != start or m.end() != start)]
                match = candidates[-1] if candidates else matches[-1]
            else:
                candidates = [m for m in matches if m.start() >= start]
                # Move past a zero-width match on repeated requests.
                if getattr(editor, "last_zero", None) == (pattern.pattern, start) and candidates and candidates[0].start() == candidates[0].end() == start:
                    candidates = candidates[1:]
                match = candidates[0] if candidates else matches[0]
            self.select_match(editor, text, match)
            editor.last_zero = (pattern.pattern, match.start()) if match.start() == match.end() else None
            self.search.message.setText(f"Match {matches.index(match) + 1} of {len(matches)} (search wraps).")
        except (ValueError, re.error) as error:
            self.error("Invalid search", error)

    def replace_text(self, all_matches=False):
        editor = self.active_editor()
        if not editor or editor.isReadOnly():
            return
        try:
            pattern = self.search.pattern()
            text = editor.toPlainText()
            replacement, regex = self.search.replacement.text(), self.search.regex.isChecked()
            if all_matches:
                updated, count = replace_matches(pattern, text, replacement, regex)
                if count:
                    cursor = editor.textCursor()
                    cursor.beginEditBlock()
                    cursor.select(QTextCursor.SelectionType.Document)
                    cursor.insertText(updated)
                    cursor.endEditBlock()
                self.search.message.setText(f"Replaced {count} matches in the active file. Undo is available.")
            else:
                cursor = editor.textCursor()
                start, end = qt_to_py(text, cursor.selectionStart()), qt_to_py(text, cursor.selectionEnd())
                match = pattern.match(text, start)
                if match is not None and match.end() == end and (cursor.hasSelection() or start == end):
                    cursor.insertText(match.expand(replacement) if regex else replacement)
                    editor.setTextCursor(cursor)
                self.find_text()
        except (ValueError, re.error, IndexError) as error:
            self.error("Invalid replacement", error)

    def browse_search_root(self):
        path = QFileDialog.getExistingDirectory(self, "Search directory", self.search.root.text())
        if path:
            self.search.root.setText(path)

    def directory_search(self, replacing=False):
        if self.search_worker and self.search_worker.isRunning():
            return
        try:
            pattern = self.search.pattern()
            root = Path(self.search.root.text()).resolve()
            if not root.is_dir():
                raise ValueError("Select an existing search directory.")
            signature = self.search.signature()
            if replacing:
                if not self.last_search or self.last_search_signature != signature or self.last_search["truncated"] or self.last_search["cancelled"]:
                    raise ValueError("Run a complete directory search with these options before replacing.")
                if not self.last_search["files"]:
                    raise ValueError("There are no directory matches to replace.")
                affected = {Path(item["path"]) for item in self.last_search["files"]}
                if any(editor.path in affected and editor.document().isModified() for editor in self.editors()):
                    raise ValueError("Save the modified files in these results, then search again before replacing.")
                # Validate regex replacement even if the first file happens to contain no matches.
                if self.search.regex.isChecked():
                    pattern.sub(self.search.replacement.text(), "")
                answer = QMessageBox.warning(self, "Replace directory results", f"Replace {self.last_search['count']} matches in {len(affected)} files?\n\nOriginal files will be backed up under:\n{root / '.macondo-backups'}\n\nChanged files are skipped. This operation is not part of editor Undo.", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                if answer != QMessageBox.StandardButton.Yes:
                    return
                self.search_locked = [(e, e.isReadOnly()) for e in self.editors() if e.path in affected]
                for editor, _ in self.search_locked:
                    editor.setReadOnly(True)
                self.tabs.setEnabled(False)
            worker = SearchWorker(root, pattern, self.search.globs.text(), int(self.settings["search_max_kb"]), self.search.replacement.text() if replacing else None, self.search.regex.isChecked(), self.last_search["files"] if replacing else None)
            self.search_worker = worker
            self.search.set_busy(True)
            self.search.message.setText("Replacing…" if replacing else "Searching…")
            worker.completed.connect(lambda result: self.directory_completed(result, replacing, signature))
            worker.finished.connect(lambda: self.search_thread_finished(worker))
            worker.start()
        except (ValueError, re.error) as error:
            self.error("Directory search", error)

    def search_thread_finished(self, worker):
        if self.search_worker is worker:
            self.search_worker = None
        worker.deleteLater()

    def cancel_search(self):
        if self.search_worker:
            self.search_worker.requestInterruption()

    def directory_completed(self, result, replacing, signature):
        self.search.set_busy(False)
        if replacing:
            for editor, read_only in self.search_locked:
                if str(editor.path) in result["changed"]:
                    self.reload_editor(editor)
                editor.setReadOnly(read_only)
            self.search_locked = []
            self.tabs.setEnabled(True)
            self.last_search = None
            self.search.results.clear()
            message = f"Replaced {result['count']} matches in {len(result['changed'])} files. Backups: {result['backup']}"
        else:
            self.last_search, self.last_search_signature = result, signature
            self.search.results.clear()
            root = Path(signature[4]).resolve()
            for item in result["files"]:
                parent = QTreeWidgetItem([str(Path(item["path"]).relative_to(root)) + f" ({len(item['hits'])})"])
                self.search.results.addTopLevelItem(parent)
                for line, column, preview in item["hits"]:
                    child = QTreeWidgetItem([preview, str(line), str(column)])
                    child.setData(0, Qt.ItemDataRole.UserRole, (item["path"], line, column))
                    parent.addChild(child)
                parent.setExpanded(len(result["files"]) < 20)
            message = f"{result['count']} matches in {len(result['files'])} files."
        if result["cancelled"]:
            message += " Cancelled; results may be incomplete."
        if result["truncated"]:
            message += " Stopped at 10,000 matches. Narrow the search before replacing."
        if result["errors"]:
            message += f" {len(result['errors'])} errors (see Build Output)."
            self.output.appendPlainText("\n".join(result["errors"]))
            self.output_dock.show()
        self.search.message.setText(message)

    def open_search_hit(self, item, column):
        data = item.data(0, Qt.ItemDataRole.UserRole)
        if data:
            widget = self.open_file(Path(data[0]))
            if isinstance(widget, CodeEditor):
                widget.goto(data[1], data[2])

    def selected_source(self):
        widget = self.tabs.currentWidget()
        path = getattr(widget, "path", None)
        if path and path.suffix.lower() == ".maco":
            return path
        path = Path(self.model.filePath(self.tree.currentIndex()))
        if path.is_file() and path.suffix.lower() == ".maco":
            return path
        raise ValueError("Open or select a .maco script first.")

    def prepare_source(self, source=None):
        editor = self.active_editor()
        if source is None and editor and editor.path is None:
            if not self.save_editor(editor):
                return None
        if self.search_worker and self.search_worker.isRunning():
            raise ValueError("Wait for the directory operation to finish before building.")
        if self.process is not None or self.pending_retry is not None:
            raise ValueError("A build or game is already running. Stop it first.")
        source = Path(source) if source else self.selected_source()
        if any(e.document().isModified() for e in self.editors()):
            if QMessageBox.question(self, "Save before building", "Save all modified files before building?", QMessageBox.StandardButton.SaveAll | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.SaveAll) != QMessageBox.StandardButton.SaveAll:
                return None
            if not self.save_all():
                return None
        return source

    def compile_source(self, run=False, source=None):
        try:
            source = self.prepare_source(source)
            if source is None:
                return
            profile = self.current_profile()
            if profile:
                # Same #if branches, assets and P-code as the console export;
                # macorun then applies the console limits (--profile-spec).
                output = profile_pcode_path(source, profile["port"])
                program, args, cwd = build_command(self.settings, source, output, profile["port"])
            else:
                output = source.with_suffix(".pcode")
                program, args, cwd = build_command(self.settings, source, output)
            output.parent.mkdir(parents=True, exist_ok=True)
            callback = (lambda: self.run_pcode(output, profile)) if run else None
            self.start_process(program, args, cwd, callback)
        except (OSError, ValueError) as error:
            self.error("Cannot compile", error)

    def check_source(self, every=False, source=None):
        """Translate the script for the console(s) like the exporter, without SDKs."""
        try:
            source = self.prepare_source(source)
            if source is None:
                return
            profile = self.current_profile()
            if every:
                ports = [p["port"] for p in self.target_profiles]
            elif profile:
                ports = [profile["port"]]
            else:
                ports = ["8-bit", "16-bit"]  # desktop selected: check the tightest families
            if not ports:
                raise ValueError("No target profiles found (cfg/target_profiles.json).")
            program, args, cwd = check_command(self.settings, source, ports)
            self.start_process(program, args, cwd)
        except (OSError, ValueError) as error:
            self.error("Cannot check script", error)

    def compare_source(self, source=None):
        """Run the desktop VM and the native AOT core side by side on the same input."""
        try:
            source = self.prepare_source(source)
            if source is None:
                return
            profile = self.current_profile()
            if not profile:
                raise ValueError("Select a console in 'Test profile' first.")
            program, args, cwd = parity_command(self.settings, source, profile["port"])
            self.start_process(program, args, cwd)
        except (OSError, ValueError) as error:
            self.error("Cannot compare", error)

    def export_dialog(self, source=None):
        """Ask for the console and destination in one modal dialog, then export."""
        try:
            source = Path(source) if source else self.selected_source()
        except ValueError as error:
            self.error("Cannot export", error)
            return
        dialog = ExportDialog(source, self.root / "build" / "exports", self.settings.get("export_port"),
                              parent=self, run_emulator=self.settings.get("export_run_emulator", False),
                              core_catalog=self.core_catalog,
                              core_map=self.settings.get("retroarch_core_map", {}),
                              retrobat_catalog=self.retrobat_catalog,
                              backend_map=self.settings.get("emulator_backend_map", {}),
                              retrobat_emulator_map=self.settings.get("retrobat_emulator_map", {}),
                              custom_emulator_map=self.settings.get("custom_emulator_map", {}),
                              engine_root=self.settings.get("engine_root", ""),
                              other_emulators=self.settings.get("other_emulators", ""))
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        port, output = dialog.result_values()
        run_emulator = dialog.run_after_export()
        self.settings["export_port"] = port
        self.settings["export_run_emulator"] = run_emulator
        save_json(self.config_dir / "settings.json", self.settings)
        if run_emulator:
            self.export_source(port, source, output, run_emulator=True)
        else:
            self.export_source(port, source, output)

    def export_source(self, port, source=None, output=None, run_emulator=False):
        try:
            source = self.prepare_source(source)
            if source is None:
                return
            suffix = PORTS[port]
            if output is None:
                suggestion = self.root / "build" / "exports" / export_filename(source, port)
                name, _ = QFileDialog.getSaveFileName(self, f"Export to {port}", str(suggestion), f"{port} output (*{suffix});;All files (*)")
                if not name:
                    return
                output = name
            output = Path(output)
            if suffix and output.suffix.lower() != suffix:
                output = output.with_suffix(suffix)
                if output.exists() and QMessageBox.question(self, "Replace output", f"Replace the existing output {output.name}?") != QMessageBox.StandardButton.Yes:
                    return
            if output.resolve() == source.resolve():
                raise ValueError("The export output must not overwrite the source script.")
            program, args, cwd = build_command(self.settings, source, output, port)
            output.parent.mkdir(parents=True, exist_ok=True)
            retries = 3 if sys.platform == "win32" and port in {"windows", "linux", "macos"} else 0
            callback = (lambda: self.run_exported_game(port, output)) if run_emulator else None
            self.start_process(program, args, cwd, callback=callback, retries=retries)
        except (OSError, ValueError) as error:
            self.error("Cannot export", error)

    def run_exported_game(self, port, output):
        try:
            program, args, cwd = emulator_command(self.settings, port, output, self.core_catalog,
                                                  self.retrobat_catalog)
        except (OSError, ValueError) as error:
            self.error("Cannot run emulator", error)
            return
        self.output_dock.show()
        self.output.appendPlainText(f"\nLaunching emulator:\n> {subprocess.list2cmdline([program] + args)}\n")
        if port == "pippin" and "dingusppc" in Path(program).stem.lower():
            env = os.environ.copy()
            env.setdefault("DPPC_AJ_KEYS", "1")
            env.setdefault("DPPC_AUDIO_LIVE", "1")
            try:
                subprocess.Popen([program, *args], cwd=cwd, env=env)
                return
            except OSError as error:
                self.error("Cannot run emulator", error)
                return
        started, _pid = QProcess.startDetached(program, args, cwd)
        if not started:
            self.error("Cannot run emulator", f"The emulator could not start: {program}")

    def run_pcode(self, path, profile=None):
        try:
            program, args, cwd = runtime_command(self.settings, Path(path), profile)
        except ValueError as error:
            self.error("Cannot run", error)
            return
        self.start_process(program, args, cwd, clear=False)

    def set_process_busy(self, busy):
        for action in [self.compile_action, self.run_action] + self.export_actions:
            action.setEnabled(not busy)
        self.stop_action.setEnabled(busy)

    def start_process(self, program, args, cwd, callback=None, clear=True, retries=0):
        self.output_dock.show()
        self.output_dock.raise_()
        if clear:
            self.output.clear()
        self.output.appendPlainText(f"Working directory: {cwd}\n> {subprocess.list2cmdline([program] + args)}\n")
        process = QProcess(self)
        process.setWorkingDirectory(str(cwd))
        process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        process.readyReadStandardOutput.connect(lambda: self.read_process_output(process))
        process.finished.connect(lambda code, status: self.process_finished(process, code, status))
        process.errorOccurred.connect(lambda error: self.process_error(process, error))
        self.process, self.process_callback = process, callback
        self.process_command = (program, args, cwd, callback)
        self.process_retries = retries
        self.process_output_tail = ""
        self.set_process_busy(True)
        process.start(program, args)

    def read_process_output(self, process):
        raw = bytes(process.readAllStandardOutput())
        if raw:
            try:
                text = raw.decode("utf-8")
            except UnicodeError:
                text = raw.decode(locale.getpreferredencoding(False), errors="replace")
            self.process_output_tail = (self.process_output_tail + text)[-16384:]
            self.output.moveCursor(QTextCursor.MoveOperation.End)
            self.output.insertPlainText(text)
            self.output.ensureCursorVisible()

    def process_error(self, process, error):
        self.output.appendPlainText(f"\nProcess error: {process.errorString()}")
        if error == QProcess.ProcessError.FailedToStart and self.process is process:
            self.process, self.process_callback = None, None
            self.set_process_busy(False)
            process.deleteLater()
            self.operation_finished.emit(-1)

    def process_finished(self, process, code, status):
        self.read_process_output(process)
        self.output.appendPlainText(f"\nProcess finished with exit code {code}.")
        callback = self.process_callback if self.process is process and code == 0 and status == QProcess.ExitStatus.NormalExit else None
        retry = (self.process is process and code != 0 and self.process_retries > 0
                 and "[WinError 32]" in self.process_output_tail and not self.closing)
        if self.process is process:
            self.process, self.process_callback = None, None
        process.deleteLater()
        if retry:
            self.pending_retry = (*self.process_command, self.process_retries - 1)
            self.output.appendPlainText(f"\nTemporary Windows file lock. Retrying desktop export in 0.6 seconds ({self.process_retries} retries remaining)…")
            self.retry_timer.start(600)
            return
        self.set_process_busy(False)
        self.operation_finished.emit(code)
        if callback and not self.closing:
            QTimer.singleShot(0, callback)

    def retry_process(self):
        if self.pending_retry and not self.closing:
            program, args, cwd, callback, retries = self.pending_retry
            self.pending_retry = None
            self.start_process(program, args, cwd, callback, clear=False, retries=retries)

    def stop_process(self):
        self.retry_timer.stop()
        self.pending_retry = None
        self.process_retries = 0
        if not self.process:
            self.set_process_busy(False)
        if self.process:
            self.process_callback = None
            pid = self.process.processId()
            if sys.platform == "win32" and pid:
                QProcess.startDetached("taskkill", ["/PID", str(pid), "/T", "/F"])
            else:
                self.process.kill()
            self.output.appendPlainText("\nStop requested.")

    def open_settings(self):
        dialog = SettingsDialog(self.settings, self.core_catalog, self, self.retrobat_catalog)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.settings = dialog.result_settings()
            for editor in self.editors():
                editor.apply_settings(self.settings)
            self.search.globs.setText(self.settings["search_globs"])
            self.checkpoint()

    def open_engine_config(self):
        path = Path(self.settings["engine_root"]) / "maco.config"
        if path.exists():
            self.open_file(path)
        else:
            self.error("Configuration not found", f"No maco.config exists in {path.parent}.")

    def session_data(self, discarded=None):
        discarded = discarded or set()
        tabs = []
        active = -1
        for i in range(self.tabs.count()):
            widget = self.tabs.widget(i)
            if isinstance(widget, AudioPlayer):
                continue  # Never restore a tab that would start playing by itself.
            modified = isinstance(widget, CodeEditor) and widget.document().isModified() and widget not in discarded
            path = getattr(widget, "path", None)
            if widget in discarded and not path:
                continue
            item = {"path": str(path) if path else None, "type": "text" if isinstance(widget, CodeEditor) else "image"}
            if i == self.tabs.currentIndex():
                active = len(tabs)
            if isinstance(widget, CodeEditor):
                item.update(cursor=widget.textCursor().position(), scroll=widget.verticalScrollBar().value(), name=widget.untitled_name,
                            encoding=widget.file_info.encoding, newline=widget.file_info.newline)
                if modified or not path:
                    item["buffer"] = widget.toPlainText()
                    item["modified"] = modified
                    item["disk_digest"] = hashlib.sha256(widget.disk_bytes).hexdigest() if widget.disk_bytes is not None else None
            elif isinstance(widget, ImageViewer):
                item.update(zoom=widget.zoom.value(), fit=widget.fit.isChecked())
            tabs.append(item)
        selected = self.model.filePath(self.tree.currentIndex())
        return {"version": 1, "root": str(self.root), "last_directory": str(self.last_directory),
                "tabs": tabs, "active": active, "selected": selected, "recent": self.recent_files,
                "show_tab_bar": self.tabbar_action.isChecked(),
                "geometry": bytes(self.saveGeometry().toBase64()).decode("ascii"),
                "layout": bytes(self.saveState().toBase64()).decode("ascii")}

    def checkpoint(self):
        if self.restoring or self.closing:
            return
        try:
            save_json(self.config_dir / "settings.json", self.settings)
            save_json(self.config_dir / "session.json", self.session_data())
        except OSError as error:
            self.statusBar().showMessage(f"Cannot save workspace recovery: {error}", 10000)

    def restore_session(self):
        data = load_json(self.config_dir / "session.json", {})
        if not isinstance(data, dict):
            return
        self.restoring = True
        try:
            root = Path(data.get("root", str(self.root)))
            if root.is_dir():
                self.set_root(root)
            for item in data.get("tabs", []):
                path = Path(item["path"]) if item.get("path") else None
                widget = self.open_file(path) if path and path.is_file() else None
                if item.get("type") == "text":
                    if not widget and "buffer" in item:
                        widget = self.add_editor(CodeEditor(self.settings), item.get("name"))
                        widget.path = path  # Missing files can be recovered to the same location.
                    if not isinstance(widget, CodeEditor):
                        continue
                    if "buffer" in item:
                        widget.setPlainText(item["buffer"])
                        widget.file_info = TextFile(item["buffer"], item.get("encoding", "utf-8"), item.get("newline", "\n"))
                        if widget.disk_bytes is not None and hashlib.sha256(widget.disk_bytes).hexdigest() != item.get("disk_digest"):
                            widget.disk_bytes = b""  # Force an external-change warning before overwriting.
                        widget.document().setModified(item.get("modified", True))
                    cursor = widget.textCursor()
                    cursor.setPosition(min(max(0, item.get("cursor", 0)), widget.document().characterCount() - 1))
                    widget.setTextCursor(cursor)
                    widget.verticalScrollBar().setValue(item.get("scroll", 0))
                    self.update_tab(widget)
                elif isinstance(widget, ImageViewer):
                    widget.zoom.setValue(item.get("zoom", 100))
                    widget.fit.setChecked(item.get("fit", False))
            if self.tabs.count():
                self.tabs.setCurrentIndex(min(max(0, data.get("active", 0)), self.tabs.count() - 1))
            self.recent_files = data.get("recent", [])[:15]
            self.refresh_recent()
            self.tabbar_action.setChecked(data.get("show_tab_bar", True))
            self.tabs.tabBar().setVisible(self.tabbar_action.isChecked())
            directory = Path(data.get("last_directory", str(self.root)))
            if directory.is_dir():
                self.last_directory = directory
            if data.get("geometry"):
                self.restoreGeometry(base64.b64decode(data["geometry"]))
            if data.get("layout"):
                self.restoreState(base64.b64decode(data["layout"]))
            selected = data.get("selected")
            if selected:
                QTimer.singleShot(300, lambda: self.tree.setCurrentIndex(self.model.index(selected)))
        except (OSError, ValueError, TypeError, KeyError) as error:
            self.statusBar().showMessage(f"Some workspace items could not be restored: {error}", 10000)
        finally:
            self.restoring = False

    def closeEvent(self, event):
        if self.search_worker and self.search_worker.isRunning():
            self.cancel_search()
            self.statusBar().showMessage("Cancelling directory operation. Close again when it has finished.", 6000)
            event.ignore()
            return
        discarded = set()
        for editor in self.editors():
            was_modified = editor.document().isModified()
            if not self.confirm_editor(editor):
                event.ignore()
                return
            if was_modified and editor.document().isModified():
                discarded.add(editor)
        if self.process or self.pending_retry:
            if QMessageBox.question(self, "Process running", "Stop the running build or game and exit?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
        try:
            save_json(self.config_dir / "settings.json", self.settings)
            save_json(self.config_dir / "session.json", self.session_data(discarded))
        except OSError as error:
            self.error("Cannot save workspace", error)
            event.ignore()
            return
        self.closing = True
        self.autosave.stop()
        if self.process or self.pending_retry:
            self.stop_process()
            if self.process:
                self.process.waitForFinished(3000)
                if self.process:
                    self.process.kill()
                    self.process.waitForFinished(1000)
        event.accept()
