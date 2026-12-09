#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Windowed BigPEmu smoke test; captures title/gameplay with isolated settings.
Run using IDE/.venv/Scripts/python.exe (PySide6). Does not edit emulator settings.
This is visual evidence, not a CPU-timing or audio-quality assertion.
"""
import argparse
import ctypes
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emulator', required=True, type=Path)
    parser.add_argument('--rom', type=Path, default=ROOT / 'build/exports/platform8bit.cof')
    args = parser.parse_args()
    evidence = ROOT / 'build/exports/native-validation'
    evidence.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    user = ctypes.windll.user32
    user.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    proc = subprocess.Popen([str(args.emulator), str(args.rom.resolve()), '-cfgpathabs',
                             str(evidence / 'bigpemu.bigpcfg'), '-forcewidth', '960', '-forceheight', '720',
                             '-setcfgpropcat', 'Fullscreen', '0', 'Video', '-bginput'])
    result = {'emulator': str(args.emulator), 'rom': str(args.rom), 'captures': []}
    handles = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def find(hwnd, _):
        pid = ctypes.c_ulong()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == proc.pid and user.IsWindowVisible(ctypes.c_void_p(hwnd)):
            handles.append(hwnd)
        return True

    def capture(name):
        handles.clear()
        user.EnumWindows(callback_type(find), 0)
        if not handles:
            result['error'] = 'No emulator window (process exit: %s)' % proc.poll()
            return
        hwnd = handles[0]
        user.SetForegroundWindow(hwnd)
        image = app.primaryScreen().grabWindow(hwnd)
        path = evidence / ('jaguar-' + name + '.png')
        if image.save(str(path)):
            result['captures'].append(str(path))

    def key(code, down):
        scan = user.MapVirtualKeyW(code, 0)
        user.keybd_event(code, scan, (1 if code == 0x27 else 0) | (0 if down else 2), 0)

    def start():
        capture('title')
        key(ord('Q'), True)  # default Jaguar Pause mapping = Macondo ENTER
        QTimer.singleShot(200, lambda: key(ord('Q'), False))

    def move():
        capture('gameplay')
        key(0x27, True)
        key(ord('A'), True)
        QTimer.singleShot(150, lambda: key(ord('A'), False))
        QTimer.singleShot(1200, lambda: key(0x27, False))

    def finish():
        capture('after-input')
        result['process_alive'] = proc.poll() is None
        (evidence / 'jaguar-bigpemu.json').write_text(json.dumps(result, indent=2) + '\n')
        app.quit()

    QTimer.singleShot(3500, start)
    QTimer.singleShot(6000, move)
    QTimer.singleShot(8500, finish)
    try:
        app.exec()
    finally:
        for code in (ord('Q'), ord('A'), 0x27):
            key(code, False)
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=10)
    print(json.dumps(result, indent=2))
    return 0 if result.get('process_alive') and len(result['captures']) == 3 else 1


if __name__ == '__main__':
    raise SystemExit(main())
