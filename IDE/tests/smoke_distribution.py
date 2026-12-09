# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Launch the packaged GUI and report native error dialogs on startup failure."""
from pathlib import Path
import ctypes
from ctypes import wintypes
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def native_windows(pid):
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    texts = []

    def collect(hwnd, parameter):
        size = user32.GetWindowTextLengthW(hwnd)
        buffer = ctypes.create_unicode_buffer(size + 1)
        user32.GetWindowTextW(hwnd, buffer, size + 1)
        if buffer.value:
            texts.append(buffer.value)
        return True

    def visit(hwnd, parameter):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            collect(hwnd, 0)
            user32.EnumChildWindows(hwnd, callback_type(collect), 0)
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return texts


def main():
    command = [str(ROOT / "dist" / "MacondoIDE" / "MacondoIDE.exe"), "--smoke-test", "--no-session", "--config-dir", str(ROOT / "build" / "frozen-smoke"), str(ROOT.parent / "examples" / "platform" / "platform_game.maco")]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = process.communicate(timeout=15)
        code = process.returncode
        print(stdout.decode("utf-8", errors="replace"))
        print(stderr.decode("utf-8", errors="replace"))
        print(f"Packaged GUI exit code: {code}")
        if code:
            return code
        session = ROOT / "build" / "frozen-smoke" / "session.json"
        if not session.is_file():
            raise RuntimeError("The packaged application did not write its smoke-test session.")
        print(f"Workspace persistence verified: {session}")
        return 0
    except subprocess.TimeoutExpired:
        print("Packaged application did not exit. Native window text:")
        print("\n".join(native_windows(process.pid)))
        return 1
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
