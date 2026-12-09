#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Visual emulator smoke tests with disposable portable profiles.
Uses PySide6 from IDE/.venv. Captures/logs are evidence, not an FPS assertion.
"""
import argparse
import ctypes
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def clone(source, target, directories):
    marker = target / '.macondo-emulator-profile'
    if target.exists() and any(target.iterdir()) and not marker.exists():
        raise ValueError(f'Refusing to overwrite unmanaged profile: {target}')
    target.mkdir(parents=True, exist_ok=True); marker.write_text(str(source))
    for file in source.iterdir():
        if file.is_file() and file.suffix.lower() in ('.exe', '.dll', '.cfg', '.ini', '.bin', '.fx', '.fxc') and file.name != 'vc_redist.x64.exe':
            shutil.copy2(file, target / file.name)
    for name in directories:
        if (source / name).is_dir():
            shutil.copytree(source / name, target / name, dirs_exist_ok=True)
    return target


def main():
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QGuiApplication
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', choices=('n64', 'saturn', 'dreamcast', 'neogeo', 'genesis'))
    parser.add_argument('--emulator', required=True, type=Path)
    parser.add_argument('--rom', required=True, type=Path)
    parser.add_argument('--n64-video', choices=('gliden64', 'project64', 'jabo'), default='gliden64')
    args = parser.parse_args()
    root = ROOT / 'build/exports/native-validation'
    profile = root / ('profile-' + args.port)
    env = os.environ.copy()
    for key in ('QT_PLUGIN_PATH', 'QT_QPA_PLATFORM_PLUGIN_PATH', 'QT_QPA_PLATFORM'):
        env.pop(key, None)
    rom = args.rom.resolve()
    if args.port == 'n64':
        clone(args.emulator.parent, profile, ('Config', 'Plugin', 'Lang'))
        import struct
        header = rom.read_bytes()[:64]
        crc1, crc2 = struct.unpack_from('>II', header, 16)
        with (profile / 'Config/Project64.rdb').open('a') as database:
            database.write(f'\n[{crc1:08X}-{crc2:08X}-C:{header[62]:X}]\nGood Name=Macondo Native\nCPU Type=Interpreter\n32bit=No\nRDRAM Size=8\nCounter Factor=1\nLinking=0\nSMM-Protect=1\n')
        if args.n64_video != 'gliden64':
            cfg = profile / 'Config/Project64.cfg'
            plugin = 'Project64-Video.dll' if args.n64_video == 'project64' else 'Jabo_Direct3D8.dll'
            cfg.write_text(cfg.read_text().replace('Graphics Dll Default=GFX\\GLideN64\\GLideN64.dll', 'Graphics Dll Default=GFX\\' + plugin))
        glide = profile / 'Plugin/GFX/GLideN64/GLideN64.ini'
        if glide.is_file():
            glide.write_text(glide.read_text().replace('copyFromRDRAM=0', 'copyFromRDRAM=1'))
        command = [str(profile / args.emulator.name), str(rom)]
        start, jump, coin = 0x0D, ord('X'), None
    elif args.port == 'saturn':
        clone(args.emulator.parent, profile, ('platforms', 'generic', 'imageformats', 'styles', 'tls', 'iconengines', 'multimedia', 'networkinformation', 'translations'))
        command = [str(profile / args.emulator.name), '-a', '-nb', '-i', str(rom)]
        env['APPDATA'] = str(profile / 'user'); env['LOCALAPPDATA'] = str(profile / 'user-local')
        start, jump, coin = 0x0D, ord('J'), None
    elif args.port == 'dreamcast':
        clone(args.emulator.parent, profile, ('data', 'Plugins'))
        cfg = profile / 'nullDC.cfg'
        text = cfg.read_text(errors='replace').replace('Emulator.AutoStart=0', 'Emulator.AutoStart=1').replace('LoadDefaultImage=0', 'LoadDefaultImage=1')
        import re
        text = re.sub(r'^DefaultImage=.*$', 'DefaultImage=' + rom.as_posix(), text, flags=re.M)
        cfg.write_text(text)
        command = [str(profile / args.emulator.name)]
        start, jump, coin = 0x10, ord('V'), None
    elif args.port == 'genesis':
        clone(args.emulator.parent, profile, ())
        cfg = profile / 'Fusion.ini'
        text = cfg.read_text(errors='replace')
        import re
        for key in ('SRMFiles', 'StateFiles', 'PatchFiles', 'ScreenshotPath'):
            text = re.sub(r'^' + key + r'=.*$', key + '=' + profile.as_posix(), text, flags=re.M)
        text = text.replace('FullScreen=1', 'FullScreen=0')
        cfg.write_text(text)
        command = [str(profile / args.emulator.name), str(rom)]
        start, jump, coin = 0x0D, ord('A'), None
    else:
        profile.mkdir(parents=True, exist_ok=True)
        hashes = profile / 'hash'; hashes.mkdir(exist_ok=True)
        import xml.etree.ElementTree as ET
        tree = ET.parse(rom.with_suffix('.xml'))
        name = rom.stem.replace('-', '_').lower()
        tree.getroot().find('software').set('name', name)
        tree.write(hashes / 'neogeo.xml', encoding='utf-8', xml_declaration=True)
        roms = profile / 'roms'; roms.mkdir(exist_ok=True)
        shutil.copy2(rom, roms / (name + '.zip'))
        command = [str(args.emulator), 'neogeo', '-cart1', 'neogeo:' + name,
                   '-rompath', str(args.emulator.parent / 'roms') + ';' + str(roms), '-hashpath', str(hashes),
                   '-cfg_directory', str(profile / 'cfg'), '-nvram_directory', str(profile / 'nvram'),
                   '-snapshot_directory', str(profile / 'snap'), '-skip_gameinfo', '-window', '-nomaximize', '-video', 'gdi']
        start, jump, coin = ord('1'), 0xA2, ord('5')
    root.mkdir(parents=True, exist_ok=True)
    app = QGuiApplication([])
    user = ctypes.windll.user32
    user.SetForegroundWindow.argtypes = [ctypes.c_void_p]
    user.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    output = root / (args.port + '-emulator.log')
    stream = output.open('w', encoding='utf-8')
    proc = subprocess.Popen(command, cwd=profile, env=env, stdout=stream, stderr=stream)
    result = {'command': command, 'profile': str(profile), 'captures': [], 'windows': [], 'visual_review_required': True}
    handles = []

    def visit(hwnd, _):
        pid = ctypes.c_ulong(); user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == proc.pid and user.IsWindowVisible(ctypes.c_void_p(hwnd)):
            buffer = ctypes.create_unicode_buffer(1024)
            user.GetWindowTextW(ctypes.c_void_p(hwnd), buffer, 1024)
            handles.append(hwnd)
            if buffer.value not in result['windows']: result['windows'].append(buffer.value)
        return True

    def capture(name):
        handles.clear(); user.EnumWindows(callback_type(visit), 0)
        if not handles: return
        hwnd = handles[0]; user.SetForegroundWindow(hwnd)
        path = root / (args.port + '-' + rom.stem + '-' + name + '.png')
        if app.primaryScreen().grabWindow(hwnd).save(str(path)): result['captures'].append(str(path))

    def key(code, down):
        if code is not None:
            flags = (1 if code == 0x27 else 0) | (0 if down else 2)
            if args.port == 'genesis':
                # Fusion uses DirectInput scan codes rather than WM_KEYDOWN.
                user.keybd_event(0, user.MapVirtualKeyW(code, 0), flags | 8, 0)
            else:
                user.keybd_event(code, user.MapVirtualKeyW(code, 0), flags, 0)

    def tap(code):
        key(code, True); QTimer.singleShot(350, lambda: key(code, False))

    def initial():
        capture('title')
        if coin: tap(coin)
        QTimer.singleShot(700, lambda: tap(start))

    def play():
        capture('gameplay'); tap(start)
        QTimer.singleShot(700, lambda: key(0x27, True))
        QTimer.singleShot(800, lambda: tap(jump))
        QTimer.singleShot(1900, lambda: key(0x27, False))

    def finish():
        capture('after-input'); result['process_alive'] = proc.poll() is None; result['returncode_before_close'] = proc.poll()
        result['error_dialog'] = any(title.lower() == 'error' for title in result['windows'])
        (root / (args.port + '-gui.json')).write_text(json.dumps(result, indent=2) + '\n')
        app.quit()

    delay = 17000 if args.port == 'dreamcast' else 6000
    QTimer.singleShot(delay, initial); QTimer.singleShot(delay + 3500, play); QTimer.singleShot(delay + 8000, finish)
    try:
        app.exec()
    finally:
        for code in (start, jump, coin, 0x27): key(code, False)
        if proc.poll() is None: proc.terminate(); proc.wait(timeout=10)
        stream.close()
    print(json.dumps(result, indent=2))
    return 0 if result.get('captures') and not result.get('error_dialog') else 1


if __name__ == '__main__':
    raise SystemExit(main())
