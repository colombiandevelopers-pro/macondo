# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build a self-contained, windowed application without engine/SDK duplication."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main():
    # Render the same vector artwork into a Windows executable icon.
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QGuiApplication, QIcon
    app = QGuiApplication.instance() or QGuiApplication([])
    icon = ROOT / "assets" / "macondo.ico"
    pixmap = QIcon(str(ROOT / "assets" / "macondo.svg")).pixmap(256, 256)
    if not pixmap.save(str(icon), "ICO"):
        raise SystemExit("Could not generate the application icon.")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
               "--name", "MacondoIDE", "--icon", str(icon), "--distpath", str(ROOT / "dist"),
               "--workpath", str(ROOT / "build"), "--specpath", str(ROOT),
               "--add-data", f"{ROOT / 'assets'}:assets",
               "--add-data", f"{ROOT.parent / 'tools' / 'm8t'}:tools/m8t",
               "--paths", str(ROOT),
               "--exclude-module", "PySide6.QtWebEngineCore", "--exclude-module", "PySide6.QtWebEngineWidgets",
               "--exclude-module", "PySide6.QtPdf", "--exclude-module", "PySide6.QtQml",
               str(ROOT / "main.py")]
    subprocess.run(command, cwd=ROOT, check=True)
    print(f"Build ready: {ROOT / 'dist' / 'MacondoIDE'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
