#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native Macondo N-Gage E32/.sis in EKA2L1 Qt and capture the screen.

Windows-only automation around a local, user-installed EKA2L1 Qt frontend and
the NEM-4 firmware already installed with it:

* creates an isolated runtime folder (config + drive/ROM junctions) so the
  user's emulator data is never modified;
* extracts the E32 executable from the old-format SIS and drops it on drive E
  as ``E:\\sys\\bin\\Macondo.exe`` (``--install`` is supported too);
* launches ``eka2l1_qt.exe --debug-control-port <port> --run ...``;
* injects raw EKA key scancodes through the loopback control API
  (``/v1/input/key``) and schedules snapshots;
* captures the emulator window, detects the centered 176x208 guest screen and
  resamples it to a clean native-resolution PPM/PNG.

No emulator binary, firmware, BIOS or SDK is stored in the repository.  The
runner finds the local frontend via ``MACONDO_EKA2L1`` / ``maco.config``
``eka2l1`` (configured in ``maco.config`` or ``MACONDO_EKA2L1``).
"""
from __future__ import annotations

import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 176, 208
DEFAULT_DEVICES = """NEM-4:
  platver: epoc6
  manufacturer: (c)NMP
  firmcode: NEM-4
  model: V 4.03
  machine-uid: 270502937
  isolated-drives: false
"""

# EKA1 scancodes accepted by the EKA2L1 control API and mapped by backend.c.
KEY_CODES = {
    'LEFT': 'left',
    'RIGHT': 'right',
    'UP': 'up',
    'DOWN': 'down',
    'ENTER': 'ok',
    'FIRE': '1',
}


def _config_value(key: str, host: str = 'common') -> str:
    try:
        import configparser
        parser = configparser.ConfigParser(interpolation=None)
        if not (ROOT / 'maco.config').is_file():
            return ''
        with (ROOT / 'maco.config').open(encoding='utf-8-sig') as stream:
            parser.read_file(stream)
        for section in (host, 'common'):
            if parser.has_section(section):
                value = parser.get(section, key, fallback='').strip()
                if value:
                    return value
    except Exception:
        pass
    return ''


def find_eka2l1() -> Path | None:
    """Locate the EKA2L1 Qt executable (never bundled in the repository)."""
    candidates = []
    for variable in ('MACONDO_EKA2L1', 'EKA2L1'):
        value = os.environ.get(variable)
        if value:
            candidates.append(Path(os.path.expanduser(value)))
    value = _config_value('eka2l1', 'windows' if os.name == 'nt' else 'common')
    if value:
        path = Path(os.path.expanduser(value))
        candidates.append(path if path.is_absolute() else ROOT / path)
    candidates.extend([
        ROOT / '.toolchain' / 'eka2l1' / 'eka2l1_qt.exe',
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    found = shutil.which('eka2l1_qt'
                         + ('.exe' if os.name == 'nt' else ''))
    return Path(found).resolve() if found else None


def find_firmware(emulator: Path) -> tuple[Path | None, Path | None]:
    """Return (roms directory with nem-4/SYM.ROM, devices.yml)."""
    roots = [
        emulator.parent / 'data',
    ]
    configured_data = _config_value('eka2l1_data', 'windows' if os.name == 'nt' else 'common')
    if configured_data:
        path = Path(os.path.expanduser(configured_data))
        roots.append(path if path.is_absolute() else ROOT / path)
    env_data = os.environ.get('MACONDO_EKA2L1_DATA', '').strip()
    if env_data:
        roots.insert(0, Path(os.path.expanduser(env_data)))
    for data in roots:
        roms = data / 'roms'
        if (roms / 'nem-4' / 'SYM.ROM').is_file():
            devices = data / 'devices.yml'
            return roms, devices if devices.is_file() else None
        firmware = data / 'firmware' / 'SYM.ROM'
        if firmware.is_file():
            return data, None
    return None, None



def free_control_port() -> int:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        return int(sock.getsockname()[1])

def available() -> bool:
    if os.name != 'nt':
        return False
    emulator = find_eka2l1()
    if emulator is None:
        return False
    roms, _ = find_firmware(emulator)
    return roms is not None


def _extract_sis_files(sis_bytes: bytes) -> list[tuple[str, bytes]]:
    """Extract all files from our uncompressed Symbian 6.x old SIS."""
    if len(sis_bytes) < 116:
        raise ValueError('truncated SIS')
    _, uid2 = struct.unpack_from('<II', sis_bytes, 0)
    if uid2 not in (0x1000006D, 0x10003A12):
        raise ValueError('unexpected SIS type UID')
    num_files = struct.unpack_from('<H', sis_bytes, 20)[0]
    if num_files < 1:
        raise ValueError('SIS contains no files')
    file_ptr = struct.unpack_from('<I', sis_bytes, 52)[0]
    extracted: list[tuple[str, bytes]] = []
    for index in range(num_files):
        off = file_ptr + index * 48
        if off + 48 > len(sis_bytes):
            raise ValueError('SIS file record table out of bounds')
        _, _, d_len, d_ptr, stored_len, position, original_len = struct.unpack_from(
            '<7I', sis_bytes, off + 12)
        if not original_len or stored_len == 0 or position + stored_len > len(sis_bytes):
            raise ValueError('SIS file record has invalid payload bounds')
        if original_len != stored_len:
            raise ValueError('compressed SIS payloads are not supported')
        if d_ptr + d_len > len(sis_bytes):
            raise ValueError('SIS destination path out of bounds')
        dest = sis_bytes[d_ptr:d_ptr + d_len].decode('utf-16le')
        extracted.append((dest, sis_bytes[position:position + stored_len]))
    return extracted


def _extract_e32(sis_bytes: bytes) -> bytes:
    """Extract the E32 image from our uncompressed Symbian 6.x old SIS."""
    return _extract_sis_files(sis_bytes)[0][1]


def _junction(link: Path, target: Path) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        return
    target = target.resolve()
    if os.name == 'nt':
        result = subprocess.run(
            ['cmd', '/c', 'mklink', '/J', str(link), str(target)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode != 0:
            if target.is_dir():
                shutil.copytree(target, link, dirs_exist_ok=True)
            else:
                shutil.copy2(target, link)
    else:
        try:
            os.symlink(target, link, target_is_directory=target.is_dir())
        except OSError:
            if target.is_dir():
                shutil.copytree(target, link, dirs_exist_ok=True)
            else:
                shutil.copy2(target, link)


def _patch_config(text: str) -> str:
    replacements = {
        'log-write': 'false',
        'log-read': 'false',
        'log-ipc': 'false',
        'log-svc': 'false',
        'log-passed': 'false',
        'log-exports': 'false',
        'log-filter': '"*:warning"',
        'device': '0',
        'data-storage': 'data',
        'integer-scaling': 'true',
        'hide-system-apps': 'true',
    }
    found = set()
    lines = []
    for line in text.splitlines():
        match = re.match(r'^([A-Za-z0-9_-]+):(.*)$', line)
        if match and match.group(1) in replacements:
            key = match.group(1)
            line = f'{key}: {replacements[key]}'
            found.add(key)
        lines.append(line)
    for key, value in replacements.items():
        if key not in found:
            lines.append(f'{key}: {value}')
    return '\n'.join(lines) + '\n'


def prepare_env(env_dir: Path, sis_path: Path | None = None, e32_path: Path | None = None,
                emulator: Path | None = None) -> Path:
    """Create an isolated EKA2L1 runtime folder with Macondo.exe on drive E."""
    if os.name != 'nt':
        raise RuntimeError('EKA2L1 Qt automation requires Windows')
    emulator = emulator or find_eka2l1()
    if emulator is None:
        raise RuntimeError('EKA2L1 Qt executable not found')
    roms, devices = find_firmware(emulator)
    if roms is None:
        raise RuntimeError('NEM-4 SYM.ROM firmware not found')
    env_dir.mkdir(parents=True, exist_ok=True)
    resources = emulator.parent / 'resources'
    if resources.is_dir():
        _junction(env_dir / 'resources', resources)
    for name in ('bindings', 'compat'):
        source = emulator.parent / name
        if source.is_dir():
            _junction(env_dir / name, source)
    source_config = emulator.parent / 'config.yml'
    base_config = source_config.read_text(encoding='utf-8-sig') if source_config.is_file() else ''
    (env_dir / 'config.yml').write_text(_patch_config(base_config), encoding='utf-8')
    data = env_dir / 'data'
    data.mkdir(parents=True, exist_ok=True)
    _junction(data / 'roms', roms)
    if devices is not None and devices.is_file():
        shutil.copy2(devices, data / 'devices.yml')
    else:
        (data / 'devices.yml').write_text(DEFAULT_DEVICES, encoding='utf-8')
    # Share the already extracted ROM file-system (Z:) read-only.
    source_z = roms.parent / 'drives' / 'z'
    if source_z.is_dir():
        _junction(data / 'drives' / 'z', source_z)
    target = data / 'drives' / 'e' / 'sys' / 'bin' / 'Macondo.exe'
    target.parent.mkdir(parents=True, exist_ok=True)
    if sis_path is not None:
        for dest, blob in _extract_sis_files(Path(sis_path).read_bytes()):
            rel = dest.lstrip('!:').lstrip('\\/')
            if not rel:
                continue
            out = data / 'drives' / 'e' / Path(*re.split(r'[\\/]+', rel))
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(blob)
    elif e32_path is not None:
        target.write_bytes(Path(e32_path).read_bytes())
    return data


def _write_ppm(path: Path, rgb: bytes, width: int = WIDTH, height: int = HEIGHT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(f'P6\n{width} {height}\n255\n'.encode('ascii') + rgb)


def _write_png(path: Path, rgb: bytes, width: int = WIDTH, height: int = HEIGHT) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF))

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 6))
    png += chunk(b'IEND', b'')
    path.write_bytes(png)


def pixel_stats(rgb: bytes) -> tuple[int, int]:
    nonblack, colors = 0, set()
    for index in range(0, len(rgb), 3):
        color = rgb[index:index + 3]
        if color != b'\0\0\0':
            nonblack += 1
        colors.add(color)
    return nonblack, len(colors)


def pixel_diff(a: bytes, b: bytes) -> int:
    if len(a) != len(b):
        return max(len(a), len(b))
    return sum(1 for index in range(0, len(a), 3) if a[index:index + 3] != b[index:index + 3])


if os.name == 'nt':
    user32 = ctypes.windll.user32
    gdi32 = ctypes.windll.gdi32
    user32.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
    user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    user32.IsWindowVisible.argtypes = [wt.HWND]
    user32.IsWindowVisible.restype = wt.BOOL
    user32.GetWindowTextLengthW.argtypes = [wt.HWND]
    user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.SetForegroundWindow.argtypes = [wt.HWND]
    user32.BringWindowToTop.argtypes = [wt.HWND]
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.CreateCompatibleBitmap.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int]
    gdi32.CreateCompatibleBitmap.restype = wt.HBITMAP
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                             ctypes.c_int, wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]
    gdi32.BitBlt.restype = wt.BOOL
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    gdi32.GetDIBits.argtypes = [wt.HDC, wt.HBITMAP, wt.UINT, wt.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wt.UINT]
    gdi32.GetDIBits.restype = ctypes.c_int
    user32.SetProcessDPIAware()
else:
    user32 = None
    gdi32 = None


def windows_for_pid(pid: int) -> list[tuple[int, str]]:
    if os.name != 'nt':
        return []
    found: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def callback(hwnd, _lparam):
        owner = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            length = user32.GetWindowTextLengthW(hwnd)
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            found.append((int(hwnd), buffer.value))
        return True

    user32.EnumWindows(callback, 0)
    return found


def _capture_window_bgra(hwnd: int) -> tuple[int, int, bytes]:
    rect = wt.RECT()
    if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        raise RuntimeError('GetWindowRect failed')
    width = max(1, rect.right - rect.left)
    height = max(1, rect.bottom - rect.top)
    screen_dc = user32.GetDC(0)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    old = gdi32.SelectObject(mem_dc, bitmap)
    # CAPTUREBLT (0x40000000) | SRCCOPY (0x00CC0020)
    if not gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc,
                        rect.left, rect.top, 0x40CC0020):
        gdi32.SelectObject(mem_dc, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(0, screen_dc)
        raise RuntimeError('BitBlt failed')

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ('biSize', wt.DWORD), ('biWidth', wt.LONG), ('biHeight', wt.LONG),
            ('biPlanes', wt.WORD), ('biBitCount', wt.WORD), ('biCompression', wt.DWORD),
            ('biSizeImage', wt.DWORD), ('biXPelsPerMeter', wt.LONG),
            ('biYPelsPerMeter', wt.LONG), ('biClrUsed', wt.DWORD),
            ('biClrImportant', wt.DWORD),
        ]

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(header)
    header.biWidth = width
    header.biHeight = -height  # top-down rows
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer,
                    ctypes.byref(header), 0)
    gdi32.SelectObject(mem_dc, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(mem_dc)
    user32.ReleaseDC(0, screen_dc)
    return width, height, buffer.raw


def capture_native_screen(hwnd: int) -> bytes:
    """Capture the EKA2L1 window and resample the centered 176x208 screen."""
    user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.08)
    width, height, bgra = _capture_window_bgra(hwnd)

    def pixel(x: int, y: int) -> tuple[int, int, int]:
        offset = (y * width + x) * 4
        blue, green, red = bgra[offset], bgra[offset + 1], bgra[offset + 2]
        return red, green, blue

    # The guest screen is the widest long column band that differs from the
    # window's private margin color.
    bg = pixel(min(30, width - 1), height // 2)
    y_start, y_end = int(height * 0.08), int(height * 0.93)
    samples = max(1, len(range(y_start, y_end, 2)))
    counts = []
    for x in range(width):
        count = sum(1 for y in range(y_start, y_end, 2) if pixel(x, y) != bg)
        counts.append(count)
    threshold = int(samples * 0.35)
    runs = []
    start = None
    for x, count in enumerate(counts):
        if count > threshold:
            if start is None:
                start = x
        elif start is not None:
            runs.append((start, x - 1))
            start = None
    if start is not None:
        runs.append((start, width - 1))
    runs = [run for run in runs if run[1] - run[0] > 40]
    if not runs:
        raise RuntimeError('EKA2L1 screen region not found in window capture')
    x0, x1 = max(runs, key=lambda run: run[1] - run[0])

    row_samples = max(1, len(range(x0, x1 + 1, 3)))
    rows = []
    for y in range(height):
        margin = pixel(max(0, x0 - 5), y)
        count = sum(1 for x in range(x0, x1 + 1, 3) if pixel(x, y) != margin)
        rows.append(count)
    row_threshold = int(row_samples * 0.5)
    row_runs = []
    start = None
    for y, count in enumerate(rows):
        if count > row_threshold:
            if start is None:
                start = y
        elif start is not None:
            row_runs.append((start, y - 1))
            start = None
    if start is not None:
        row_runs.append((start, height - 1))
    row_runs = [run for run in row_runs if run[1] - run[0] > 40]
    if not row_runs:
        raise RuntimeError('EKA2L1 screen rows not found in window capture')
    y0, y1 = max(row_runs, key=lambda run: run[1] - run[0])

    sw = x1 - x0 + 1
    sh = y1 - y0 + 1
    rgb = bytearray(WIDTH * HEIGHT * 3)
    out = 0
    for j in range(HEIGHT):
        sy = y0 + min(sh - 1, int((j + 0.5) * sh / HEIGHT))
        for i in range(WIDTH):
            sx = x0 + min(sw - 1, int((i + 0.5) * sw / WIDTH))
            red, green, blue = pixel(sx, sy)
            rgb[out] = red
            rgb[out + 1] = green
            rgb[out + 2] = blue
            out += 3
    return bytes(rgb)


class NgageSession:
    """One EKA2L1 run of a Macondo N-Gage executable."""

    def __init__(self, sis_path: Path, env_dir: Path, control_port: int = 8124,
                 startup_timeout: float = 20.0):
        if os.name != 'nt':
            raise RuntimeError('EKA2L1 Qt automation requires Windows')
        self.sis_path = Path(sis_path)
        self.env_dir = Path(env_dir)
        self.control_port = control_port
        self.startup_timeout = startup_timeout
        self.process = None
        self.hwnd = None
        self._stdout = None
        self._stderr = None

    def __enter__(self):
        emulator = find_eka2l1()
        if emulator is None:
            raise RuntimeError('EKA2L1 Qt executable not found')
        prepare_env(self.env_dir, sis_path=self.sis_path, emulator=emulator)
        self._stdout = (self.env_dir / 'run.out').open('wb')
        self._stderr = (self.env_dir / 'run.err').open('wb')
        self.process = subprocess.Popen(
            [str(emulator), '--debug-control-port', str(self.control_port),
             '--run', 'E:\\sys\\bin\\Macondo.exe'],
            cwd=str(self.env_dir), stdout=self._stdout, stderr=self._stderr)
        self._wait_ready()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()

    def close(self):
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=3.0)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
        for handle in (self._stdout, self._stderr):
            if handle is not None:
                try:
                    handle.close()
                except Exception:
                    pass
        self._stdout = self._stderr = None
        self.process = None
        self.hwnd = None

    def _api(self, path: str, payload=None, timeout: float = 3.0):
        url = f'http://127.0.0.1:{self.control_port}{path}'
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        request = urllib.request.Request(
            url, data=data, headers={'Content-Type': 'application/json'},
            method='POST' if payload is not None else 'GET')
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
        return json.loads(body.decode('utf-8')) if body else None

    def _wait_ready(self):
        deadline = time.time() + self.startup_timeout
        started = False
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise RuntimeError('EKA2L1 exited during startup')
            try:
                status = self._api('/v1/status', timeout=1.0)
                started = bool(status.get('started'))
                if started:
                    break
            except Exception:
                pass
            time.sleep(0.1)
        if not started:
            raise RuntimeError('EKA2L1 control API did not start')
        # Find the Qt main window.
        while time.time() < deadline:
            windows = windows_for_pid(self.process.pid)
            for hwnd, title in windows:
                if 'EKA2L1' in title:
                    self.hwnd = hwnd
                    break
            if self.hwnd is not None:
                break
            time.sleep(0.1)
        if self.hwnd is None:
            raise RuntimeError('EKA2L1 window did not appear')
        # Wait until the guest actually renders a non-blank screen.
        while time.time() < deadline:
            try:
                rgb = capture_native_screen(self.hwnd)
                _, colors = pixel_stats(rgb)
                if colors > 2:
                    break
            except Exception:
                pass
            time.sleep(0.15)
        else:
            raise RuntimeError('EKA2L1 did not render the Macondo screen')

    def key_down(self, key: str) -> None:
        code = KEY_CODES.get(key.upper(), key)
        self._api('/v1/input/key', {'key': code, 'action': 'down'})

    def key_up(self, key: str) -> None:
        code = KEY_CODES.get(key.upper(), key)
        self._api('/v1/input/key', {'key': code, 'action': 'up'})

    def capture(self) -> bytes:
        if self.hwnd is None:
            raise RuntimeError('emulator window is not open')
        return capture_native_screen(self.hwnd)

    def snapshot(self, ppm_path: Path | None = None, png_path: Path | None = None) -> bytes:
        rgb = self.capture()
        if ppm_path is not None:
            _write_ppm(Path(ppm_path), rgb)
        if png_path is not None:
            _write_png(Path(png_path), rgb)
        return rgb


def run_script(sis_path: Path, env_dir: Path, script: list[dict],
               control_port: int = 8124) -> dict[str, bytes]:
    """Run a timeline of wait/key/snapshot actions against one SIS.

    Actions are dictionaries:
      {"op": "wait", "ms": 1000}
      {"op": "key", "key": "ENTER", "action": "down"|"up"}
      {"op": "press", "key": "ENTER", "ms": 120}
      {"op": "snapshot", "name": "title", "ppm": ..., "png": ..., "at_ms": 0}
    ``at_ms`` on snapshot schedules it relative to the previous action by
    waiting first.
    """
    snapshots: dict[str, bytes] = {}
    with NgageSession(sis_path, env_dir, control_port=control_port) as session:
        for action in script:
            if action.get('at_ms'):
                time.sleep(max(0, action['at_ms']) / 1000.0)
            op = action.get('op')
            if op == 'wait':
                time.sleep(max(0, action.get('ms', 0)) / 1000.0)
            elif op == 'key':
                if action['action'] == 'down':
                    session.key_down(action['key'])
                else:
                    session.key_up(action['key'])
            elif op == 'press':
                session.key_down(action['key'])
                time.sleep(max(10, action.get('ms', 120)) / 1000.0)
                session.key_up(action['key'])
            elif op == 'snapshot':
                rgb = session.snapshot(action.get('ppm'), action.get('png'))
                snapshots[action.get('name', f'shot{len(snapshots)}')] = rgb
            else:
                raise ValueError(f'unknown action {op!r}')
    return snapshots


def _summary(rgb: bytes) -> dict:
    nonblack, colors = pixel_stats(rgb)
    return {'nonblack': nonblack, 'colors': colors}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sis', type=Path)
    parser.add_argument('--env', type=Path, required=True)
    parser.add_argument('--port', type=int, default=8124)
    parser.add_argument('--script', type=Path,
                        help='JSON timeline (see run_script); default captures one frame')
    parser.add_argument('--ppm', type=Path)
    parser.add_argument('--png', type=Path)
    parser.add_argument('--json', type=Path)
    args = parser.parse_args()
    if args.script is not None:
        script = json.loads(args.script.read_text(encoding='utf-8'))
        result = run_script(args.sis, args.env, script, control_port=args.port)
        summary = {name: _summary(rgb) for name, rgb in result.items()}
        if args.json:
            args.json.write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print(json.dumps(summary, indent=2))
        return 0
    with NgageSession(args.sis, args.env, control_port=args.port) as session:
        rgb = session.snapshot(args.ppm, args.png)
    summary = _summary(rgb)
    if args.json:
        args.json.write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
