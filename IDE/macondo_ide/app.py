# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Application entry point."""
from __future__ import annotations

import argparse
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import sys
import traceback

from PySide6.QtCore import QLocale, QTimer, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPalette
from PySide6.QtWidgets import QApplication, QMessageBox

from .core import APP_NAME, CONFIG_DIR
from .window import MainWindow

STYLESHEET = """
QMainWindow, QDialog { background: #1b2230; }
QWidget { color: #d7e0ef; }
QMenuBar, QMenu, QToolBar, QStatusBar { background: #171d27; }
QMenuBar::item:selected, QMenu::item:selected { background: #34445c; }
QToolBar { border: 0; spacing: 6px; padding: 5px; }
QToolButton { padding: 6px 10px; border-radius: 4px; }
QToolButton:hover { background: #34445c; }
QToolButton:disabled { color: #68768b; }
QDockWidget::title { background: #222c3b; padding: 7px; }
QPlainTextEdit, QTreeView, QTreeWidget, QLineEdit, QSpinBox {
    background: #1b2230; selection-background-color: #3c5374;
    selection-color: #ffffff; border: 1px solid #2b374a;
}
QTreeView { padding: 4px; }
QTreeView::item { min-height: 23px; }
QHeaderView::section { background: #253044; padding: 4px; border: 0; }
QLineEdit, QSpinBox { padding: 5px; border-radius: 3px; }
QPushButton { background: #2d3b50; border: 1px solid #415470; padding: 6px 12px; border-radius: 4px; }
QPushButton:hover { background: #3b506b; }
QPushButton:disabled { color: #758197; background: #252e3d; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #171d27; padding: 9px 16px; border-bottom: 2px solid transparent; }
QTabBar::tab:selected { background: #253044; border-bottom: 2px solid #82c7ee; }
QTabBar::tab:hover { background: #2c394d; }
QSplitter::handle { background: #2b374a; }
QToolTip { color: #e4ecf8; background: #2d3b50; border: 1px solid #526986; padding: 5px; }
"""


def configure_app(app):
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("Macondo")
    app.setStyle("Fusion")
    app.setFont(QFont("Segoe UI", 10))
    palette = QPalette()
    for role, color in [(QPalette.ColorRole.Window, "#1b2230"), (QPalette.ColorRole.WindowText, "#d7e0ef"),
                        (QPalette.ColorRole.Base, "#1b2230"), (QPalette.ColorRole.AlternateBase, "#253044"),
                        (QPalette.ColorRole.Text, "#d7e0ef"), (QPalette.ColorRole.Button, "#2d3b50"),
                        (QPalette.ColorRole.ButtonText, "#d7e0ef"), (QPalette.ColorRole.Highlight, "#3c5374"),
                        (QPalette.ColorRole.HighlightedText, "#ffffff")]:
        palette.setColor(role, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(STYLESHEET)
    resources = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    icon = resources / "assets" / "macondo.svg"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Minimal Macondo script and resource IDE")
    parser.add_argument("paths", nargs="*", help="Files or a workspace directory to open")
    parser.add_argument("--no-session", action="store_true", help="Start without restoring the previous workspace")
    parser.add_argument("--smoke-test", action="store_true", help="Initialize the GUI and exit automatically (packaging diagnostics)")
    parser.add_argument("--config-dir", type=Path, default=CONFIG_DIR, help="Override the settings/session directory")
    args = parser.parse_args(argv)
    QLocale.setDefault(QLocale("en_US"))
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs)
    app = QApplication(sys.argv[:1])
    configure_app(app)
    try:
        args.config_dir.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(args.config_dir / "ide.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        logging.basicConfig(handlers=[handler], level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
    except OSError as error:
        QMessageBox.critical(None, "Cannot start Macondo IDE", f"The configuration directory is not writable:\n{error}")
        return 1

    def exception_hook(kind, value, tb):
        logging.error("Unhandled exception", exc_info=(kind, value, tb))
        QMessageBox.critical(None, "Unexpected error", f"{value}\n\nDetails were written to {args.config_dir / 'ide.log'}.")
    sys.excepthook = exception_hook
    window = MainWindow(args.config_dir, restore=not args.no_session)
    for item in args.paths:
        path = Path(item).resolve()
        if path.is_dir():
            window.set_root(path)
        else:
            window.open_file(path, adopt_root=True)
    window.show()
    if args.smoke_test:
        QTimer.singleShot(800, window.close)
    return app.exec()
