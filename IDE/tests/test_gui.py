# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Offscreen editor, recovery, highlighting and compiler integration tests."""
import json
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtGui import QImage, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
from macondo_ide.app import configure_app
from macondo_ide.audio import AudioPlayer, parse_m8t, synthesize_m8t
from macondo_ide.core import IDE_ROOT, TextFile, load_json
from macondo_ide.editor import CodeEditor, ImageViewer
from macondo_ide.window import MainWindow

APP = QApplication.instance() or QApplication([])
configure_app(APP)

TEST_CATALOG = {
    "schema": 1,
    "cores_dir": "",
    "ports": {
        "snes": {"label": "SNES", "default": "snes9x_libretro.dll",
                 "cores": [{"file": "snes9x_libretro.dll", "id": "snes9x",
                            "name": "Snes9x", "display": "Nintendo - SNES (Snes9x)"},
                           {"file": "bsnes_libretro.dll", "id": "bsnes",
                            "name": "bsnes", "display": "Nintendo - SNES (bsnes)"}]},
        "n64": {"label": "N64", "default": "parallel_n64_libretro.dll",
                "cores": [{"file": "parallel_n64_libretro.dll", "id": "parallel_n64",
                           "name": "ParaLLEl N64", "display": "Nintendo - N64 (ParaLLEl)"}]},
        "ngpc": {"label": "Neo Geo Pocket Color", "default": "mednafen_ngp_libretro.dll",
                 "cores": [{"file": "mednafen_ngp_libretro.dll", "id": "mednafen_ngp",
                            "name": "Beetle NeoPop", "display": "SNK - Neo Geo Pocket (Beetle NeoPop)"},
                           {"file": "race_libretro.dll", "id": "race",
                            "name": "RACE", "display": "SNK - Neo Geo Pocket (RACE)"}]},
    },
}


class GuiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.profile = self.root / "profile"
        self.profile.mkdir()
        (self.profile / "retroarch_cores.json").write_text(
            json.dumps(TEST_CATALOG), encoding="utf-8")
        self.window = MainWindow(self.profile, restore=False)
        self.window.set_root(self.root)
        self.windows = [self.window]

    def tearDown(self):
        for window in self.windows:
            if window.process:
                window.process.kill()
                window.process.waitForFinished(3000)
            if window.search_worker:
                window.search_worker.requestInterruption()
                window.search_worker.wait(5000)
            for editor in window.editors():
                editor.document().setModified(False)
            window.close()
            window.deleteLater()
        APP.processEvents()
        self.temp.cleanup()

    def make_file(self, name="main.maco", text="WORLD {\n}\n"):
        path = self.root / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_open_duplicate_tabs_and_active_file(self):
        path = self.make_file()
        first = self.window.open_file(path)
        second = self.window.open_file(path)
        self.assertIs(first, second)
        self.assertEqual(self.window.tabs.count(), 2)
        self.assertEqual(self.window.selected_source(), path)

    def test_title_follows_active_tab_full_path(self):
        first = self.make_file("main.maco")
        second = self.make_file("controller.maco")
        self.window.open_file(first)
        self.assertIn(f"({first.resolve()})", self.window.windowTitle())
        self.window.open_file(second)
        self.assertIn(f"({second.resolve()})", self.window.windowTitle())
        self.window.open_file(first)
        self.assertIn(f"({first.resolve()})", self.window.windowTitle())
        self.assertNotIn(str(second.resolve()), self.window.windowTitle())

    def test_save_preserves_bom_and_crlf(self):
        path = self.root / "bom.maco"
        original = TextFile("WORLD {}\n", "utf-8-sig", "\r\n").to_bytes()
        path.write_bytes(original)
        editor = self.window.open_file(path)
        editor.appendPlainText("// added")
        self.assertTrue(self.window.save_editor(editor))
        self.assertEqual(path.read_bytes(), TextFile(editor.toPlainText(), "utf-8-sig", "\r\n").to_bytes())

    def test_external_change_requires_confirmation(self):
        path = self.make_file()
        editor = self.window.open_file(path)
        editor.appendPlainText("// local")
        path.write_text("// external", encoding="utf-8")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.window.save_editor(editor))
        self.assertEqual(path.read_text(), "// external")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Save):
            self.assertTrue(self.window.save_editor(editor))
        self.assertIn("// local", path.read_text())

    def test_find_and_replace_unicode_undo(self):
        editor = self.window.active_editor()
        editor.setPlainText("😀 score score\nSCORE")
        self.window.search.query.setText("score")
        self.window.find_text()
        self.assertEqual(editor.textCursor().selectedText(), "score")
        self.assertEqual(editor.textCursor().selectionStart(), 3)
        self.window.search.replacement.setText("points")
        self.window.replace_text(all_matches=True)
        self.assertEqual(editor.toPlainText(), "😀 points points\npoints")
        editor.undo()
        self.assertEqual(editor.toPlainText(), "😀 score score\nSCORE")

    def test_whole_word_single_replace(self):
        editor = self.window.active_editor()
        editor.setPlainText("score scoreboard score")
        self.window.search.query.setText("score")
        self.window.search.whole.setChecked(True)
        self.window.search.replacement.setText("points")
        self.window.find_text()
        self.window.replace_text()
        self.assertEqual(editor.toPlainText(), "points scoreboard score")

    def test_autoindent_and_line_numbers(self):
        editor = self.window.active_editor()
        editor.setPlainText("WORLD {")
        editor.moveCursor(QTextCursor.MoveOperation.End)
        QTest.keyClick(editor, Qt.Key.Key_Return)
        self.assertEqual(editor.toPlainText(), "WORLD {\n    ")
        self.assertGreater(editor.gutter_width(), 16)
        QTest.keyClick(editor, Qt.Key.Key_Backtab)
        self.assertEqual(editor.toPlainText(), "WORLD {\n")

    def test_process_retry_is_bounded(self):
        loop = QEventLoop()
        self.window.operation_finished.connect(loop.quit)
        self.window.start_process(sys.executable, ["-c", "print('[WinError 32] temporary lock'); raise SystemExit(1)"], str(self.root), retries=1)
        QTimer.singleShot(10000, loop.quit)
        loop.exec()
        APP.processEvents()
        output = self.window.output.toPlainText()
        self.assertEqual(output.count("Process finished with exit code 1."), 2)
        self.assertEqual(output.count("Temporary Windows file lock."), 1)
        self.assertIsNone(self.window.pending_retry)
        self.assertIsNone(self.window.process)

    def test_stop_cancels_pending_retry(self):
        self.window.pending_retry = ("unused", [], str(self.root), None, 1)
        self.window.retry_timer.start(10000)
        self.window.stop_process()
        self.assertFalse(self.window.retry_timer.isActive())
        self.assertIsNone(self.window.pending_retry)
        self.assertFalse(self.window.stop_action.isEnabled())

    def test_source_entrypoint(self):
        profile = self.root / "entrypoint-profile"
        result = subprocess.run([sys.executable, str(IDE_ROOT / "main.py"), "--smoke-test", "--no-session", "--config-dir", str(profile)], capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr.decode("utf-8", errors="replace"))
        self.assertTrue((profile / "session.json").is_file())

    def test_font_size_setting(self):
        editor = self.window.active_editor()
        settings = dict(self.window.settings, font_size=17, tab_width=2)
        editor.apply_settings(settings)
        self.assertEqual(editor.font().pointSize(), 17)
        self.assertEqual(editor.indent_size, 2)

    def test_highlighting_multiline_comment_and_strings(self):
        editor = self.window.active_editor()
        editor.setPlainText('/* comment\nstill comment */ WORLD { string s="http://host"; }')
        editor.highlighter.rehighlight()
        first = editor.document().firstBlock()
        second = first.next()
        self.assertEqual(first.userState(), 1)
        self.assertEqual(second.userState(), 0)
        formats = second.layout().formats()
        colors = {item.format.foreground().color().name() for item in formats}
        self.assertIn("#738399", colors)
        self.assertIn("#a6d9a8", colors)
        self.assertIn("#c4a7e7", colors)

    def test_json_and_xml_highlighting(self):
        for name, text in [("data.json", '{"name": "world", "count": 42}'), ("data.xml", '<root name="world"><!-- note --></root>')]:
            editor = self.window.open_file(self.make_file(name, text))
            editor.highlighter.rehighlight()
            colors = {r.format.foreground().color().name() for r in editor.document().firstBlock().layout().formats()}
            self.assertIn("#a6d9a8", colors)
            self.assertIn("#edba80", colors)

    def test_audio_double_click_launches_python_player_and_can_open_as_text(self):
        path = self.make_file("coin.m8t", "# coin\n523 2\n659 2\n")
        player_script = IDE_ROOT.parent / "tools" / "m8t" / "m8t_player.py"
        self.assertTrue(player_script.is_file())
        with patch("macondo_ide.window.subprocess.Popen") as popen:
            player = self.window.open_file(path)
            self.window.tree_open(self.window.model.index(str(path)))
        self.assertEqual(popen.call_count, 2)
        command = popen.call_args.args[0]
        self.assertEqual(Path(command[1]).resolve(), player_script.resolve())
        self.assertEqual(Path(command[2]).resolve(), path.resolve())
        self.assertIsNone(player)
        self.assertFalse(any(isinstance(self.window.tabs.widget(i), AudioPlayer)
                             for i in range(self.window.tabs.count())))
        self.window.checkpoint()
        data = load_json(self.profile / "session.json", {})
        self.assertFalse(any(item.get("path") == str(path) for item in data["tabs"]))
        editor = self.window.open_file(path, as_text=True)
        self.assertIsInstance(editor, CodeEditor)
        self.assertIn("523 2", editor.toPlainText())

    def test_image_viewer_png_jpg_bmp(self):
        image = QImage(32, 24, QImage.Format.Format_RGB32)
        image.fill(Qt.GlobalColor.red)
        for extension in ("png", "jpg", "bmp"):
            path = self.root / ("sprite." + extension)
            self.assertTrue(image.save(str(path)))
            viewer = self.window.open_file(path)
            self.assertIsInstance(viewer, ImageViewer)
            self.assertEqual(viewer.pixmap.size().width(), 32)
            viewer.zoom.setValue(200)
            self.assertEqual(viewer.label.width(), 64)
            viewer.actual_size()
            self.assertEqual(viewer.label.width(), 32)

    def test_session_recovers_modified_and_untitled(self):
        path = self.make_file()
        editor = self.window.open_file(path)
        editor.appendPlainText("// recovered 😀")
        editor.goto(2)
        untitled = self.window.new_file()
        untitled.insertPlainText("// unsaved")
        self.window.checkpoint()
        restored = MainWindow(self.profile)
        self.windows.append(restored)
        self.assertEqual(restored.root, self.root)
        recovered = next(e for e in restored.editors() if e.path == path)
        self.assertIn("recovered 😀", recovered.toPlainText())
        self.assertTrue(recovered.document().isModified())
        self.assertEqual(restored.active_editor().toPlainText(), "// unsaved")
        self.assertEqual(path.read_text(), "WORLD {\n}\n")

    def test_close_discard_does_not_restore_buffer(self):
        path = self.make_file()
        editor = self.window.open_file(path)
        editor.appendPlainText("// discard this")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Discard):
            self.assertTrue(self.window.close())
        data = load_json(self.profile / "session.json", {})
        item = next(t for t in data["tabs"] if t.get("path") == str(path))
        self.assertNotIn("buffer", item)

    def test_close_cancel_keeps_tab(self):
        editor = self.window.active_editor()
        editor.insertPlainText("// keep")
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            self.assertFalse(self.window.close_tab(0))
        self.assertEqual(self.window.tabs.count(), 1)

    def test_directory_worker_integration(self):
        self.make_file(text="int score=0;\n")
        self.window.search.query.setText("score")
        loop = QEventLoop()
        self.window.directory_search()
        worker = self.window.search_worker
        worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        APP.processEvents()
        self.assertEqual(self.window.last_search["count"], 1)
        self.assertEqual(self.window.search.results.topLevelItemCount(), 1)
        item = self.window.search.results.topLevelItem(0).child(0)
        self.window.open_search_hit(item, 0)
        self.assertEqual(self.window.active_editor().path, self.root / "main.maco")
        with patch.object(QMessageBox, "warning", return_value=QMessageBox.StandardButton.Yes):
            self.window.search.replacement.setText("points")
            self.window.directory_search(replacing=True)
        worker = self.window.search_worker
        loop = QEventLoop()
        worker.finished.connect(loop.quit)
        QTimer.singleShot(5000, loop.quit)
        loop.exec()
        APP.processEvents()
        self.assertEqual(self.window.active_editor().toPlainText(), "int points=0;\n", self.window.search.message.text() + self.window.output.toPlainText())
        self.assertFalse(self.window.active_editor().isReadOnly())
        self.assertTrue(self.window.tabs.isEnabled())

    def test_goto_unicode_column(self):
        editor = self.window.active_editor()
        editor.setPlainText("😀 score")
        editor.goto(1, 3)
        self.assertEqual(editor.textCursor().position(), 3)

    @unittest.skipUnless((IDE_ROOT.parent / "macoc.exe").is_file(), "Windows compiler not available")
    def test_failed_compile_does_not_run(self):
        source = self.make_file("broken.maco", '#include "missing_test_header.maco"\nWORLD {}\n')
        self.window.open_file(source)
        with patch.object(self.window, "run_pcode") as runtime:
            self.window.compile_source(run=True)
            process = self.window.process
            loop = QEventLoop()
            process.finished.connect(loop.quit)
            QTimer.singleShot(20000, loop.quit)
            loop.exec()
            APP.processEvents()
            runtime.assert_not_called()
        self.assertNotIn("exit code 0", self.window.output.toPlainText())

    @unittest.skipUnless((IDE_ROOT.parent / "macoc.exe").is_file(), "Windows compiler not available")
    def test_included_syntax_error_is_reported_without_running(self):
        included = self.make_file("controller.maco", "// header\nENTITY Controller { invalid 123 +++++\n}\n")
        source = self.make_file("main.maco", '#include "controller.maco"\nWORLD {}\n')
        self.window.open_file(source)
        with patch.object(self.window, "run_pcode") as runtime:
            self.window.compile_source(run=True)
            process = self.window.process
            loop = QEventLoop()
            process.finished.connect(loop.quit)
            QTimer.singleShot(10000, loop.quit)
            loop.exec()
            APP.processEvents()
            runtime.assert_not_called()
        self.assertIn(f"{included}:2: error:", self.window.output.toPlainText())
        self.assertFalse(source.with_suffix(".pcode").exists())

    def test_export_dialog_selects_console_and_destination(self):
        from macondo_ide.export import ExportDialog
        source = self.make_file("game.maco")
        dialog = ExportDialog(source, self.root / "out", "snes", self.window)
        self.assertEqual(dialog.port(), "snes")
        self.assertEqual(Path(dialog.output.text()), self.root / "out" / "game-snes.sfc")
        def select_port(name):
            for row in range(dialog.target.count()):
                if dialog.target.item(row).data(Qt.ItemDataRole.UserRole) == name:
                    dialog.target.setCurrentRow(row)
                    return
            raise AssertionError(f'port {name} is not listed')
        select_port("pce")
        self.assertEqual(Path(dialog.output.text()), self.root / "out" / "game-pce.pce")
        dialog.output.setText(str(self.root / "custom" / "mine.bin"))
        select_port("gbc")
        self.assertEqual(dialog.result_values(), ("gbc", self.root / "custom" / "mine.gbc"))
        dialog.deleteLater()
        with patch("macondo_ide.window.ExportDialog.exec", return_value=1), \
                patch("macondo_ide.window.ExportDialog.result_values", return_value=("sms", self.root / "a.sms")), \
                patch.object(self.window, "export_source") as export:
            self.window.export_dialog(source)
        export.assert_called_once_with("sms", source, self.root / "a.sms")
        self.assertEqual(self.window.settings["export_port"], "sms")

    def test_export_dialog_is_a_list_box_with_the_nano_ports(self):
        from PySide6.QtWidgets import QListWidget
        from macondo_ide.export import ExportDialog
        source = self.make_file("nano.maco")
        dialog = ExportDialog(source, self.root / "out", "intv", self.window)
        try:
            self.assertIsInstance(dialog.target, QListWidget)
            labels = {dialog.target.item(row).data(Qt.ItemDataRole.UserRole):
                      dialog.target.item(row).text() for row in range(dialog.target.count())}
            for port, label in (("vectrex", "Vectrex"), ("intv", "Intellivision"),
                                ("atari2600", "Atari 2600")):
                self.assertIn(port, labels)
                self.assertTrue(labels[port].startswith(label), labels[port])
            dialog_port = next(row for row in range(dialog.target.count())
                               if dialog.target.item(row).data(Qt.ItemDataRole.UserRole) == "intv")
            dialog.target.setCurrentRow(dialog_port)
            self.assertEqual(dialog.port(), "intv")
            self.assertEqual(Path(dialog.output.text()), self.root / "out" / "nano-intv.int")
        finally:
            dialog.deleteLater()

    def test_export_dialog_offers_retroarch_only_for_console_ports(self):
        from macondo_ide.export import ExportDialog
        source = self.make_file("emu.maco")
        dialog = ExportDialog(source, self.root / "out", "snes", self.window,
                              core_catalog=self.window.core_catalog,
                              core_map=self.window.settings.get("retroarch_core_map", {}))
        try:
            self.assertTrue(dialog.run_emulator.isEnabled())
            dialog.run_emulator.setChecked(True)
            self.assertTrue(dialog.run_after_export())
            for row in range(dialog.target.count()):
                if dialog.target.item(row).data(Qt.ItemDataRole.UserRole) == "windows":
                    dialog.target.setCurrentRow(row)
                    break
            self.assertFalse(dialog.run_emulator.isEnabled())
            self.assertFalse(dialog.run_after_export())
            for row in range(dialog.target.count()):
                if dialog.target.item(row).data(Qt.ItemDataRole.UserRole) == "n64":
                    dialog.target.setCurrentRow(row)
                    break
            self.assertTrue(dialog.run_emulator.isEnabled())
            self.assertTrue(dialog.run_after_export())
        finally:
            dialog.deleteLater()

    def test_export_and_settings_dialogs_have_console_search_filters(self):
        from PySide6.QtWidgets import QLineEdit
        from macondo_ide.export import ExportDialog
        from macondo_ide.settings import SettingsDialog
        source = self.make_file("search.maco")
        dialog = ExportDialog(source, self.root / "out", "snes", self.window)
        try:
            self.assertIsInstance(dialog.search, QLineEdit)
            dialog.search.setText("casio loopy")
            visible = {dialog.target.item(row).data(Qt.ItemDataRole.UserRole)
                       for row in range(dialog.target.count())
                       if not dialog.target.item(row).isHidden()}
            self.assertEqual(visible, {"loopy"})
            self.assertEqual(dialog.port(), "loopy")
            dialog.search.setText("GAME boy")
            visible = {dialog.target.item(row).data(Qt.ItemDataRole.UserRole)
                       for row in range(dialog.target.count())
                       if not dialog.target.item(row).isHidden()}
            self.assertIn("gb", visible)
            self.assertIn("gbc", visible)
            self.assertNotIn("snes", visible)
            dialog.search.clear()
            self.assertTrue(all(not dialog.target.item(row).isHidden()
                                for row in range(dialog.target.count())))
        finally:
            dialog.deleteLater()
        settings = SettingsDialog(self.window.settings, self.window.core_catalog, self.window)
        try:
            self.assertIsInstance(settings.search, QLineEdit)
            settings.search.setText("loopy")
            visible = []
            for row in range(settings.core_table.rowCount()):
                if not settings.core_table.isRowHidden(row):
                    item = settings.core_table.item(row, 0)
                    visible.append(item.data(Qt.ItemDataRole.UserRole))
            self.assertEqual(visible, ["loopy"])
            settings.search.clear()
            self.assertTrue(all(not settings.core_table.isRowHidden(row)
                                for row in range(settings.core_table.rowCount())))
        finally:
            settings.deleteLater()

    def test_settings_selects_a_cached_core_per_system(self):
        from macondo_ide.settings import SettingsDialog
        dialog = SettingsDialog(self.window.settings, self.window.core_catalog, self.window)
        try:
            combo = dialog.core_combos["ngpc"]
            self.assertEqual(combo.itemData(0), "")
            index = combo.findData("race_libretro.dll")
            self.assertGreaterEqual(index, 1)
            combo.setCurrentIndex(index)
            values = dialog.result_settings()
            self.assertEqual(values["retroarch_core_map"]["ngpc"], "race_libretro.dll")
            # Systems without a detected core are disabled and do not add an override.
            self.assertFalse(dialog.core_combos["bbc"].isEnabled())
        finally:
            dialog.deleteLater()

    @unittest.skipUnless((IDE_ROOT.parent / "macoc.exe").is_file(), "Windows compiler not available")
    def test_real_windows_export(self):
        source = self.make_file("export test.maco", "int score=0;\nWORLD {}\n")
        self.window.open_file(source)
        output = self.root / "export test.exe"
        with patch("macondo_ide.window.QFileDialog.getSaveFileName", return_value=(str(output), "")):
            self.window.export_source("windows")
        process = self.window.process
        self.assertIsNotNone(process)
        loop = QEventLoop()
        self.window.operation_finished.connect(loop.quit)
        QTimer.singleShot(30000, loop.quit)
        loop.exec()
        APP.processEvents()
        self.assertTrue(output.is_file(), self.window.output.toPlainText())
        self.assertEqual(output.read_bytes()[:2], b"MZ")
        self.assertIn("exit code 0", self.window.output.toPlainText())

    @unittest.skipUnless((IDE_ROOT.parent / "macoc.exe").is_file(), "Windows compiler not available")
    def test_real_compiler_process(self):
        source = self.make_file("integration.maco", "int score=0;\nWORLD {\n score += 1;\n}\n")
        workspace = self.root / "different workspace"
        workspace.mkdir()
        self.window.set_root(workspace)
        self.window.open_file(source)
        self.window.compile_source()
        process = self.window.process
        self.assertIsNotNone(process)
        loop = QEventLoop()
        process.finished.connect(loop.quit)
        QTimer.singleShot(20000, loop.quit)
        loop.exec()
        APP.processEvents()
        output = source.with_suffix(".pcode")
        self.assertTrue(output.is_file(), self.window.output.toPlainText())
        self.assertGreater(output.stat().st_size, 0)
        self.assertIn("exit code 0", self.window.output.toPlainText())
        self.assertIsNone(self.window.process)


if __name__ == "__main__":
    unittest.main()
