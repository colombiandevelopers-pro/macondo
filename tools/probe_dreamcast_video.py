# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Capture a stable Dreamcast title region over time using an isolated nullDC profile.

The top 180 virtual lines of platform8bitcolor's title are static. Actors are
below that region. Changes there after boot indicate unwanted framebuffer
writes/partial presentation. This is a visual regression probe, not an FPS test.
"""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
from test_console_gui import clone

ROOT = Path(__file__).resolve().parent.parent


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication, QImage, QPainter, QColor
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--emulator', required=True, type=Path)
    parser.add_argument('--rom', required=True, type=Path)
    parser.add_argument('--name', default='dreamcast-video')
    parser.add_argument('--samples', type=int, default=100)
    parser.add_argument('--gameplay', action='store_true', help='Start the game and check the static terrain/HUD, excluding the animated gem')
    args = parser.parse_args()
    root = ROOT / 'build/exports/native-validation'
    profile = root / ('profile-' + args.name)
    clone(args.emulator.parent, profile, ('data','Plugins'))
    cfg = profile/'nullDC.cfg'
    import re
    text = cfg.read_text(errors='replace').replace('Emulator.AutoStart=0','Emulator.AutoStart=1').replace('LoadDefaultImage=0','LoadDefaultImage=1')
    text = re.sub(r'^DefaultImage=.*$', 'DefaultImage='+args.rom.resolve().as_posix(), text, flags=re.M)
    cfg.write_text(text)
    app = QGuiApplication([])
    user = ctypes.windll.user32
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p,ctypes.POINTER(ctypes.c_ulong)]
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool,ctypes.c_void_p,ctypes.c_void_p)
    region = [0,0,640,360]
    ignored = [[580,248,48,48]] if args.gameplay else []  # animated gem at (300,136)
    result = {'rom':str(args.rom.resolve()),'samples':0,'changed_samples':[],'region':region,'ignored_regions':ignored,'gameplay':args.gameplay, 'baseline':None}
    log = (root/(args.name+'.log')).open('w',encoding='utf-8')
    env = os.environ.copy()
    for key in ('QT_PLUGIN_PATH','QT_QPA_PLATFORM_PLUGIN_PATH','QT_QPA_PLATFORM'): env.pop(key,None)
    proc = subprocess.Popen([str(profile/args.emulator.name)],cwd=profile,env=env,stdout=log,stderr=log)
    hwnd = None
    baseline = None
    timer = QTimer()

    def find_window(handle, _):
        nonlocal hwnd
        pid = ctypes.c_ulong(); user.GetWindowThreadProcessId(handle,ctypes.byref(pid))
        if pid.value == proc.pid and user.IsWindowVisible(handle):
            title = ctypes.create_unicode_buffer(1024); user.GetWindowTextW(handle,title,1024)
            if title.value.startswith('nullDC '):
                hwnd = handle
                result['window_title'] = title.value
        return True

    def sample():
        nonlocal baseline
        if hwnd is None or proc.poll() is not None: finish(); return
        pixmap = app.primaryScreen().grabWindow(hwnd)
        image = pixmap.toImage().copy(*region).convertToFormat(QImage.Format.Format_RGB888)
        # Screenshots can inherit Windows' high-DPI device ratio. The probe
        # rectangles are physical pixels, not Qt logical drawing coordinates.
        result['capture_device_pixel_ratio'] = image.devicePixelRatio()
        image.setDevicePixelRatio(1.0)
        if ignored:
            painter = QPainter(image)
            for rect in ignored: painter.fillRect(*rect,QColor(0,0,0))
            painter.end()
        digest = hashlib.sha256(bytes(image.constBits())).hexdigest()
        n = result['samples']; result['samples'] += 1
        if baseline is None:
            if args.gameplay:
                # Do not call a menu capture a successful gameplay test merely
                # because a Start key was injected. The title must disappear
                # and the game's SCORE/HIGH_SCORE HUD must be visible.
                title = pixmap.toImage().copy(100,90,260,45).convertToFormat(QImage.Format.Format_RGB888)
                hud = pixmap.toImage().copy(0,0,640,40).convertToFormat(QImage.Format.Format_RGB888)
                def has_bright_text(image):
                    pixels = bytes(image.constBits())
                    return any(pixels[i] > 180 and pixels[i + 1] > 180 and pixels[i + 2] > 180
                               for i in range(0, len(pixels) - 2, 3))
                if has_bright_text(title) or not has_bright_text(hud):
                    failed = root / (args.name + '-failed.png')
                    pixmap.save(str(failed))
                    result['failed_capture'] = str(failed)
                    result['error'] = 'Game did not start: title still visible or HUD missing'
                    finish(); return
                result['gameplay_verified'] = True
            baseline = digest
            path = root/(args.name+'-baseline.png'); pixmap.save(str(path)); result['baseline'] = str(path)
        elif digest != baseline:
            result['changed_samples'].append(n)
            if len(result['changed_samples']) <= 8: pixmap.save(str(root/(args.name+f'-change-{n:03d}.png')))
        if result['samples'] >= args.samples: finish()

    def begin():
        user.EnumWindows(callback_type(find_window),0)
        timer.timeout.connect(sample)
        if args.gameplay and hwnd is not None:
            # Attach to the foreground/target input queues so Windows' focus
            # lock cannot silently discard the automated Start press.
            user.GetForegroundWindow.restype = ctypes.c_void_p
            current_thread = ctypes.windll.kernel32.GetCurrentThreadId()
            target_thread = user.GetWindowThreadProcessId(ctypes.c_void_p(hwnd),None)
            foreground = user.GetForegroundWindow()
            foreground_thread = user.GetWindowThreadProcessId(foreground,None) if foreground else current_thread
            attached = {target_thread,foreground_thread} - {current_thread,0}
            for thread in attached: user.AttachThreadInput(current_thread,thread,True)
            try:
                user.ShowWindow(ctypes.c_void_p(hwnd),9)
                user.BringWindowToTop(ctypes.c_void_p(hwnd))
                user.SetForegroundWindow(ctypes.c_void_p(hwnd))
                user.SetFocus(ctypes.c_void_p(hwnd))
                result['focused'] = user.GetForegroundWindow() == hwnd
            finally:
                for thread in attached: user.AttachThreadInput(current_thread,thread,False)
            def start_game():
                user.keybd_event(0x10,user.MapVirtualKeyW(0x10,0),0,0)
                QTimer.singleShot(350,lambda: user.keybd_event(0x10,user.MapVirtualKeyW(0x10,0),2,0))
            # Allow the emulator's focus/input hooks to receive activation first.
            QTimer.singleShot(700,start_game)
            QTimer.singleShot(1700,start_game)
            QTimer.singleShot(4000,lambda: timer.start(100))
        else:
            timer.start(100)

    def finish():
        timer.stop()
        result['process_alive'] = proc.poll() is None
        (root/(args.name+'.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
        app.quit()

    QTimer.singleShot(25000,begin)
    QTimer.singleShot(25000 + args.samples*100 + 15000,finish)
    try: app.exec()
    finally:
        if proc.poll() is None: proc.terminate(); proc.wait(timeout=10)
        log.close()
    print(json.dumps(result,indent=2))
    return 0 if result['samples']==args.samples and not result['changed_samples'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
