# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Capture the real workspace without altering the user's saved session."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from macondo_ide.app import configure_app
from macondo_ide.core import IDE_ROOT, build_command
from macondo_ide.window import MainWindow


def main():
    app = QApplication([])
    configure_app(app)
    with tempfile.TemporaryDirectory() as profile:
        window = MainWindow(Path(profile), restore=False)
        engine = IDE_ROOT.parent
        example = engine / "examples" / "platform"
        window.set_root(example)
        window.open_file(example / "config" / "constants.maco")
        window.open_file(example / "platform_tiled_1.json")
        window.open_file(example / "platform_tiles.png")
        editor = window.open_file(example / "platform_game.maco")
        window.resize(1360, 900)
        window.show()
        output = IDE_ROOT / "build" / "preview" / "platform.pcode"
        output.parent.mkdir(parents=True, exist_ok=True)
        program, args, cwd = build_command(window.settings, editor.path, output)
        result = {"captured": False}

        def capture():
            if result["captured"]:
                return
            result["captured"] = True
            destination = IDE_ROOT / "docs" / "workspace.png"
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not window.grab().save(str(destination)):
                raise RuntimeError("Could not capture workspace preview.")
            print(f"Preview saved: {destination}")
            window.close()

        window.operation_finished.connect(lambda code: QTimer.singleShot(400, capture))
        window.start_process(program, args, cwd)
        QTimer.singleShot(20000, capture)
        return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
