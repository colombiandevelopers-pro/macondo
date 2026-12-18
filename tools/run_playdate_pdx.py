#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native Macondo .pdx in the Playdate Simulator and capture LCD/audio.

Windows-only automation around the external Playdate SDK/Simulator:

* launches ``PlaydateSimulator.exe <game>.pdx``;
* closes the first-run eList/SDK Update dialogs if they appear;
* drives the default Simulator keyboard layout (``Arrows A S``):
  arrow keys = D-pad, ``S`` = Playdate A (Macondo ENTER), ``A`` = Playdate B
  (Macondo FIRE);
* captures the real 400x240 1-bpp LCD through ``PrintWindow`` (cropped from
  the Simulator window) as PNG/PPM;
* records the Simulator audio stream through SDL's ``disk`` audio driver into
  a local raw PCM file (16-bit stereo, 44100 Hz) and converts the trimmed
  capture to WAV.

No SDK, Simulator, BIOS or generated Playdate data is stored in the repo; the
SDK lives in ``.toolchain/playdate-sdk`` (gitignored) or is configured with
``playdate_sdk`` / ``PLAYDATE_SDK_PATH``.  The Simulator keeps its virtual
disk under ``<sdk>/Disk``; the runner seeds ``volume=10`` in
``Disk/System/Data/global.settings`` because a directly launched game starts
with the simulated device volume at 0 otherwise.
"""
from __future__ import annotations

import argparse
import array
import ctypes
import ctypes.wintypes as wt
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PD_WIDTH = 400
PD_HEIGHT = 240
LCD_BLACK = (48, 46, 39)
LCD_WHITE = (176, 174, 167)

# Default Simulator keyboard layout "Arrows A S": name -> (VK, extended)
PD_KEYS = {
    'LEFT': (0x25, True),
    'UP': (0x26, True),
    'RIGHT': (0x27, True),
    'DOWN': (0x28, True),
    'ENTER': (0x53, False),  # keyboard S -> Playdate A button
    'FIRE': (0x41, False),   # keyboard A -> Playdate B button
}

WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_CLOSE = 0x0010
BM_CLICK = 0x00F5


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


def find_playdate_sdk(config=None) -> Path | None:
    """Locate the Playdate SDK (pdc + C API + Simulator)."""
    candidates: list[Path] = []
    value = os.environ.get('PLAYDATE_SDK_PATH') or os.environ.get('MACONDO_PLAYDATE_SDK')
    if value:
        candidates.append(Path(os.path.expanduser(value)))
    if config is not None and hasattr(config, 'path_value'):
        resolved = config.path_value('playdate_sdk', '')
        if resolved:
            candidates.append(Path(resolved))
    value = _config_value('playdate_sdk', 'windows' if os.name == 'nt' else 'common')
    if value:
        path = Path(os.path.expanduser(value))
        candidates.append(path if path.is_absolute() else ROOT / path)
    candidates.extend([
        ROOT / '.toolchain' / 'playdate-sdk',
        Path('C:/otrosemuladores/playdate-sdk'),
        Path('C:/otrosemuladores/PlaydateSDK'),
    ])
    for root in candidates:
        if (root / 'bin' / 'pdc.exe').is_file() and (root / 'C_API' / 'pd_api.h').is_file():
            return root
    return None


def find_playdate_simulator(sdk: Path | None = None, config=None) -> Path | None:
    """Locate the Playdate Simulator executable."""
    candidates: list[Path] = []
    value = os.environ.get('MACONDO_PLAYDATE_SIMULATOR') or os.environ.get('PLAYDATE_SIMULATOR')
    if value:
        candidates.append(Path(os.path.expanduser(value)))
    sdk = sdk or find_playdate_sdk(config)
    if sdk is not None:
        candidates.extend([
            sdk / 'bin' / 'PlaydateSimulator.exe',
            sdk / 'bin' / 'PlaydateSimulator',
            sdk / 'bin' / 'Playdate Simulator',
        ])
    candidates.extend([
        Path('C:/otrosemuladores/playdate-sdk/bin/PlaydateSimulator.exe'),
        Path('C:/otrosemuladores/PlaydateSimulator.exe'),
    ])
    for path in candidates:
        if path.is_file():
            return path
    return None


def find_playdate_host_cc(config=None) -> Path | None:
    """Locate a host C compiler used to build the Simulator pdex.dll."""
    candidates: list[Path] = []
    if config is not None and hasattr(config, 'path_value'):
        resolved = config.path_value('playdate_host_cc', '')
        if resolved:
            candidates.append(Path(resolved))
        elif hasattr(config, 'tool'):
            try:
                candidates.append(Path(config.tool('playdate_host_cc', '')))
            except Exception:
                pass
    value = _config_value('playdate_host_cc', 'windows' if os.name == 'nt' else 'common')
    if value:
        path = Path(os.path.expanduser(value))
        candidates.append(path if path.is_absolute() else ROOT / path)
    candidates.extend([
        ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin' / 'gcc.exe',
        Path('gcc.exe'),
        Path('gcc'),
        Path('cc'),
        Path('clang'),
    ])
    for candidate in candidates:
        if not candidate:
            continue
        if candidate.is_file():
            return candidate
        found = shutil.which(str(candidate))
        if found:
            return Path(found)
    return None


def ensure_simulator_audio(sdk: Path) -> None:
    """Seed the simulated device volume in the SDK's local virtual disk.

    Only the gitignored SDK ``Disk`` folder is touched.  Without ``volume=10``
    the Simulator still invokes the audio callback but mixes silence when a
    game is launched directly (the setup/launcher normally seeds the value).
    """
    settings = sdk / 'Disk' / 'System' / 'Data' / 'global.settings'
    if not settings.exists():
        try:
            settings.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        settings.write_text('volume=10\n', encoding='utf-8')
        return
    text = settings.read_text(encoding='utf-8', errors='replace')
    lines = [line for line in text.splitlines() if not line.startswith('volume=')]
    lines.append('volume=10')
    settings.write_text('\n'.join(lines) + '\n', encoding='utf-8')


def _parse_press(spec: str) -> tuple[str, int, int]:
    try:
        name, span = spec.split(':', 1)
        start, end = span.split('-', 1)
        return name.strip().upper(), int(start), int(end)
    except Exception as error:
        raise ValueError(f'Invalid press specification: {spec!r} (expected NAME:start_ms-end_ms)') from error


def _parse_snapshot(spec: str) -> tuple[str, int]:
    try:
        name, at = spec.rsplit('@', 1)
        return name.strip(), int(at)
    except Exception as error:
        raise ValueError(f'Invalid snapshot specification: {spec!r} (expected name@ms)') from error


def write_png_rgb(path: Path, width: int, height: int, mask: bytes) -> None:
    raw = bytearray()
    white = b'\xff\xff\xff'
    black = b'\x00\x00\x00'
    for y in range(height):
        raw.append(0)
        row = mask[y * width:(y + 1) * width]
        raw.extend(b''.join(white if value else black for value in row))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 0xffffffff)

    path.write_bytes(
        b'\x89PNG\r\n\x1a\n'
        + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
        + chunk(b'IEND', b'')
    )


def write_ppm_rgb(path: Path, width: int, height: int, mask: bytes) -> None:
    out = bytearray(f'P6\n{width} {height}\n255\n'.encode('ascii'))
    white = b'\xff\xff\xff'
    black = b'\x00\x00\x00'
    for value in mask:
        out.extend(white if value else black)
    path.write_bytes(bytes(out))


def pixel_diff(a: bytes, b: bytes) -> int:
    if len(a) != len(b):
        return max(len(a), len(b))
    return sum(1 for x, y in zip(a, b) if x != y)


def analyze_audio_raw(raw_path: Path, wav_path: Path | None = None) -> dict:
    """Convert SDL disk-audio raw PCM (s16le stereo 44.1 kHz) to trimmed WAV."""
    result = {
        'raw_size': 0, 'frames': 0, 'active_frames': 0, 'active_ms': 0.0,
        'peak': 0, 'rms': 0.0, 'sample_rate': 44100, 'channels': 2,
        'wav': str(wav_path) if wav_path else None,
        'dominant_hz': [],
    }
    if not raw_path.is_file():
        return result
    data = raw_path.read_bytes()
    result['raw_size'] = len(data)
    usable = len(data) // 4 * 4
    if usable == 0:
        return result
    samples = array.array('h')
    samples.frombytes(data[:usable])
    if sys.byteorder != 'little':
        samples.byteswap()
    frames = len(samples) // 2
    result['frames'] = frames
    first = None
    last = None
    peak = 0
    for index in range(frames):
        left = samples[index * 2]
        right = samples[index * 2 + 1]
        if left or right:
            if first is None:
                first = index
            last = index
            mag = abs(left)
            if abs(right) > mag:
                mag = abs(right)
            if mag > peak:
                peak = mag
    if first is None:
        return result
    active_samples = samples[first * 2:(last + 1) * 2]
    active_frames = last - first + 1
    energy = sum(float(value) * float(value) for value in active_samples)
    rms = math.sqrt(energy / max(1, len(active_samples))) / 32768.0
    result.update({
        'active_frames': active_frames,
        'active_ms': round(active_frames * 1000.0 / 44100.0, 1),
        'peak': int(peak),
        'rms': round(rms, 5),
    })
    if wav_path is not None:
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        payload = array.array('h', active_samples)
        if sys.byteorder != 'little':
            payload.byteswap()
        with wave.open(str(wav_path), 'wb') as out:
            out.setnchannels(2)
            out.setsampwidth(2)
            out.setframerate(44100)
            out.writeframes(payload.tobytes())
    # Rising zero crossings estimate the frequencies present in the capture.
    left = active_samples[0::2]
    crossings = []
    prev = left[0] if left else 0
    for index in range(1, len(left)):
        cur = left[index]
        if prev <= 0 < cur:
            crossings.append(index)
        prev = cur
    bins: dict[int, int] = {}
    for a, b in zip(crossings, crossings[1:]):
        period = b - a
        if period <= 0:
            continue
        hz = 44100.0 / period
        if 100.0 <= hz <= 1600.0:
            key = int(round(hz / 10.0) * 10)
            bins[key] = bins.get(key, 0) + 1
    result['dominant_hz'] = [
        {'hz': hz, 'crossings': count}
        for hz, count in sorted(bins.items(), key=lambda item: -item[1])[:8]
    ]
    return result


class _Win32:
    """Small ctypes facade for the Simulator window automation."""

    _instance = None

    def __init__(self):
        if os.name != 'nt':
            raise RuntimeError('Playdate Simulator automation requires Windows')
        from ctypes import wintypes
        self.user32 = ctypes.windll.user32
        self.gdi32 = ctypes.windll.gdi32
        self.kernel32 = ctypes.windll.kernel32
        u = self.user32
        g = self.gdi32
        g.HDC = ctypes.c_void_p
        g.HBITMAP = ctypes.c_void_p
        g.HGDIOBJ = ctypes.c_void_p
        self.wt = wintypes
        u.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetWindowRect.restype = wintypes.BOOL
        u.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
        u.GetClientRect.restype = wintypes.BOOL
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextLengthW.restype = ctypes.c_int
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.restype = ctypes.c_int
        u.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetClassNameW.restype = ctypes.c_int
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.IsWindowVisible.restype = wintypes.BOOL
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.GetWindowThreadProcessId.restype = wintypes.DWORD
        u.EnumWindows.argtypes = [ctypes.c_void_p, wintypes.LPARAM]
        u.EnumWindows.restype = wintypes.BOOL
        u.EnumChildWindows.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.LPARAM]
        u.EnumChildWindows.restype = wintypes.BOOL
        u.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.PostMessageW.restype = wintypes.BOOL
        u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        u.SendMessageW.restype = wintypes.LPARAM
        u.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
        u.MapVirtualKeyW.restype = wintypes.UINT
        u.GetWindowDC.argtypes = [wintypes.HWND]
        u.GetWindowDC.restype = wintypes.HDC
        u.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
        u.ReleaseDC.restype = ctypes.c_int
        u.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
        u.PrintWindow.restype = wintypes.BOOL
        g.CreateCompatibleDC.argtypes = [wintypes.HDC]
        g.CreateCompatibleDC.restype = wintypes.HDC
        g.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
        g.CreateCompatibleBitmap.restype = wintypes.HBITMAP
        g.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
        g.SelectObject.restype = wintypes.HGDIOBJ
        g.DeleteObject.argtypes = [wintypes.HGDIOBJ]
        g.DeleteObject.restype = wintypes.BOOL
        g.DeleteDC.argtypes = [wintypes.HDC]
        g.DeleteDC.restype = wintypes.BOOL
        g.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
        g.GetDIBits.restype = ctypes.c_int
        try:
            u.SetProcessDPIAware()
        except Exception:
            pass

    @classmethod
    def get(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def window_text(self, hwnd) -> str:
        length = self.user32.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(length + 2)
        self.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value

    def class_name(self, hwnd) -> str:
        buf = ctypes.create_unicode_buffer(128)
        self.user32.GetClassNameW(hwnd, buf, 128)
        return buf.value

    def window_rect(self, hwnd) -> tuple[int, int, int, int]:
        rect = self.wt.RECT()
        self.user32.GetWindowRect(hwnd, ctypes.byref(rect))
        return rect.left, rect.top, rect.right, rect.bottom

    def process_windows(self, pid: int, visible_only: bool = True):
        result = []

        def callback(hwnd, lparam):
            pid_out = self.wt.DWORD()
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
            if pid_out.value == pid and (not visible_only or self.user32.IsWindowVisible(hwnd)):
                result.append((hwnd, self.class_name(hwnd), self.window_text(hwnd),
                               self.window_rect(hwnd)))
            return True

        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, self.wt.HWND, self.wt.LPARAM)(callback)
        self.user32.EnumWindows(proc, 0)
        return result

    def children(self, hwnd):
        result = []

        def callback(child, lparam):
            result.append((child, self.class_name(child), self.window_text(child),
                           self.window_rect(child)))
            return True

        proc = ctypes.WINFUNCTYPE(ctypes.c_bool, self.wt.HWND, self.wt.LPARAM)(callback)
        self.user32.EnumChildWindows(hwnd, proc, 0)
        return result

    def grab_window(self, hwnd):
        left, top, right, bottom = self.window_rect(hwnd)
        width, height = right - left, bottom - top
        if width <= 0 or height <= 0:
            return None
        hdc = self.user32.GetWindowDC(hwnd)
        mem = self.gdi32.CreateCompatibleDC(hdc)
        bmp = self.gdi32.CreateCompatibleBitmap(hdc, width, height)
        old = self.gdi32.SelectObject(mem, bmp)

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [
                ('biSize', self.wt.DWORD), ('biWidth', self.wt.LONG),
                ('biHeight', self.wt.LONG), ('biPlanes', self.wt.WORD),
                ('biBitCount', self.wt.WORD), ('biCompression', self.wt.DWORD),
                ('biSizeImage', self.wt.DWORD), ('biXPelsPerMeter', self.wt.LONG),
                ('biYPelsPerMeter', self.wt.LONG), ('biClrUsed', self.wt.DWORD),
                ('biClrImportant', self.wt.DWORD),
            ]

        header = BITMAPINFOHEADER()
        header.biSize = ctypes.sizeof(header)
        header.biWidth = width
        header.biHeight = -height
        header.biPlanes = 1
        header.biBitCount = 32
        header.biCompression = 0
        buffer = ctypes.create_string_buffer(width * height * 4)
        ok = self.user32.PrintWindow(hwnd, mem, 2)
        if not ok:
            ok = self.user32.PrintWindow(hwnd, mem, 0)
        self.gdi32.GetDIBits(mem, bmp, 0, height, buffer, ctypes.byref(header), 0)
        self.gdi32.SelectObject(mem, old)
        self.gdi32.DeleteObject(bmp)
        self.gdi32.DeleteDC(mem)
        self.user32.ReleaseDC(hwnd, hdc)
        return width, height, buffer.raw

    def post_key(self, hwnd, name: str, down: bool) -> None:
        vk, extended = PD_KEYS[name]
        scancode = self.user32.MapVirtualKeyW(vk, 0)
        lparam = 1 | (scancode << 16)
        if extended:
            lparam |= 1 << 24
        if not down:
            lparam |= (1 << 30) | (1 << 31)
        self.user32.PostMessageW(hwnd, WM_KEYDOWN if down else WM_KEYUP, vk, lparam)


def _lcd_rect(win: _Win32, hwnd) -> tuple[int, int, int, int] | None:
    """Locate the LCD content rectangle inside the Simulator window."""
    main_left, main_top, _, _ = win.window_rect(hwnd)
    candidates = []
    for child, cls, text, (left, top, right, bottom) in win.children(hwnd):
        width, height = right - left, bottom - top
        if text == 'box' and 390 <= width <= 460 and 230 <= height <= 300:
            candidates.append((width * height, left - main_left + 1, top - main_top + 1,
                               width - 2, height - 2))
    if candidates:
        candidates.sort()
        _, x, y, width, height = candidates[0]
        return x, y, width, height
    return None


def _lcd_mask(win: _Win32, hwnd, geometry):
    grabbed = win.grab_window(hwnd)
    if grabbed is None:
        return None
    width, height, pixels = grabbed
    rect = _lcd_rect(win, hwnd) or geometry
    x0, y0, lcd_w, lcd_h = rect
    if lcd_w != PD_WIDTH or lcd_h != PD_HEIGHT:
        # Scale fallback for unusual zoom factors (nearest neighbour).
        scale_x = lcd_w / PD_WIDTH
        scale_y = lcd_h / PD_HEIGHT
    else:
        scale_x = scale_y = 1.0
    mask = bytearray(PD_WIDTH * PD_HEIGHT)
    out = 0
    for y in range(PD_HEIGHT):
        sy = y0 + min(int(y * scale_y), lcd_h - 1)
        row = sy * width * 4
        for x in range(PD_WIDTH):
            sx = x0 + min(int(x * scale_x), lcd_w - 1)
            off = row + sx * 4
            # Simulator LCD is only black (39,46,48) and white (167,174,176).
            if pixels[off + 1] >= 110:
                mask[out] = 1
            out += 1
    return rect, bytes(mask)


def _snapshot_stats(mask: bytes) -> dict:
    white = sum(mask)
    colors = 2 if 0 < white < len(mask) else (1 if white else 0)
    return {'width': PD_WIDTH, 'height': PD_HEIGHT,
            'non_black': white, 'colors': colors}


def run_pdx(pdx: Path, duration_ms: int = 3000, presses=(), snapshots=(),
            wav_path: Path | None = None, snapshot_dir: Path | None = None,
            write_ppm: bool = False, sdk: Path | None = None,
            simulator: Path | None = None, audio: bool = True,
            startup_timeout: float = 20.0) -> dict:
    """Run one native .pdx and return LCD snapshot + audio measurements.

    ``presses`` is an iterable of ``(button, start_ms, end_ms)`` or strings
    ``BUTTON:start_ms-end_ms`` relative to the first non-empty game frame.
    ``snapshots`` is an iterable of ``(name, at_ms)`` or ``name@ms`` strings.
    """
    win = _Win32.get()
    sdk = Path(sdk) if sdk else find_playdate_sdk()
    if sdk is None:
        raise RuntimeError('Playdate SDK not found (configure playdate_sdk or PLAYDATE_SDK_PATH)')
    simulator = Path(simulator) if simulator else find_playdate_simulator(sdk)
    if simulator is None or not simulator.is_file():
        raise RuntimeError('Playdate Simulator executable not found')
    pdx = Path(pdx).resolve()
    if not pdx.is_dir() or not (pdx / 'pdxinfo').is_file():
        raise RuntimeError(f'Invalid .pdx directory: {pdx}')
    parsed_presses = []
    for item in presses:
        if isinstance(item, str):
            parsed_presses.append(_parse_press(item))
        else:
            parsed_presses.append((str(item[0]).upper(), int(item[1]), int(item[2])))
    parsed_snapshots = []
    for item in snapshots:
        if isinstance(item, str):
            parsed_snapshots.append(_parse_snapshot(item))
        else:
            parsed_snapshots.append((str(item[0]), int(item[1])))
    for name, _, _ in parsed_presses:
        if name not in PD_KEYS:
            raise ValueError(f'Unknown Playdate button {name!r}; expected one of {sorted(PD_KEYS)}')

    ensure_simulator_audio(sdk)
    temp_dir = Path(tempfile.mkdtemp(prefix='maco-playdate-', dir=ROOT / 'build'))
    raw_audio = temp_dir / 'sdlaudio.raw'
    env = os.environ.copy()
    if audio:
        env['SDL_AUDIODRIVER'] = 'disk'
        env['SDL_DISKAUDIOFILE'] = str(raw_audio)
    else:
        env.pop('SDL_AUDIODRIVER', None)
        env.pop('SDL_DISKAUDIOFILE', None)

    process = subprocess.Popen([str(simulator), str(pdx)], cwd=str(simulator.parent), env=env)
    main_window = None
    geometry = (47, 86, PD_WIDTH, PD_HEIGHT)
    result = {
        'pdx': str(pdx), 'simulator': str(simulator), 'sdk': str(sdk),
        'duration_ms': 0, 'snapshots': {}, 'presses': [],
        'audio': {'raw_size': 0, 'frames': 0, 'active_frames': 0, 'active_ms': 0.0,
                  'peak': 0, 'rms': 0.0, 'sample_rate': 44100, 'channels': 2,
                  'wav': str(wav_path) if wav_path else None, 'dominant_hz': []},
    }
    try:
        deadline = time.monotonic() + startup_timeout
        while time.monotonic() < deadline:
            windows = win.process_windows(process.pid)
            for hwnd, cls, title, _ in windows:
                if cls == '#32770':
                    win.user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
                elif title == 'SDK Update':
                    for child, child_cls, text, _ in win.children(hwnd):
                        if child_cls == 'Button' and text in ("Don't show this update again", 'Continue'):
                            win.user32.SendMessageW(child, BM_CLICK, 0, 0)
                            break
            mains = [w for w in windows if w[1] == 'wxWindowNR' and w[2] == 'Playdate Simulator']
            if mains:
                main_window = mains[0][0]
                break
            time.sleep(0.2)
        if main_window is None:
            raise RuntimeError('Playdate Simulator window did not appear')
        found = _lcd_rect(win, main_window)
        if found:
            geometry = found

        # Wait for the first real game frame (non-empty LCD).
        game_start = None
        poll_deadline = time.monotonic() + startup_timeout
        while time.monotonic() < poll_deadline:
            if process.poll() is not None:
                raise RuntimeError(f'Playdate Simulator exited early ({process.returncode})')
            captured = _lcd_mask(win, main_window, geometry)
            if captured:
                rect, mask = captured
                geometry = rect
                if sum(mask) >= 80:
                    game_start = time.monotonic()
                    break
            time.sleep(0.1)
        if game_start is None:
            raise RuntimeError('Playdate game did not draw an initial frame')

        # Build the chronological event list.
        events = []
        for button, start_ms, end_ms in parsed_presses:
            events.append((start_ms, 0, 'down', button))
            events.append((end_ms, 1, 'up', button))
        for name, at_ms in parsed_snapshots:
            events.append((at_ms, 2, 'snap', name))
        events.sort(key=lambda item: (item[0], item[1]))
        started = time.monotonic()
        result['presses'] = [{'button': b, 'start_ms': s, 'end_ms': e}
                             for b, s, e in parsed_presses]
        snap_masks: dict[str, bytes] = {}
        for at_ms, _, kind, value in events:
            target = started + at_ms / 1000.0
            delay = target - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            if kind == 'down':
                win.post_key(main_window, value, True)
            elif kind == 'up':
                win.post_key(main_window, value, False)
            else:
                captured = _lcd_mask(win, main_window, geometry)
                if captured:
                    geometry, mask = captured
                    snap_masks[value] = mask
                    stats = _snapshot_stats(mask)
                    result['snapshots'][value] = stats
        end_time = started + max(0.0, duration_ms / 1000.0)
        remaining = end_time - time.monotonic()
        if remaining > 0:
            time.sleep(remaining)
        result['duration_ms'] = int(round((time.monotonic() - started) * 1000.0))
        for name, _ in parsed_snapshots:
            if name not in snap_masks:
                captured = _lcd_mask(win, main_window, geometry)
                if captured:
                    geometry, mask = captured
                    snap_masks[name] = mask
                    result['snapshots'][name] = _snapshot_stats(mask)
        result['masks'] = {name: mask for name, mask in snap_masks.items()}

        # Close the Simulator so SDL flushes the disk audio stream.
        win.user32.PostMessageW(main_window, WM_CLOSE, 0, 0)
        try:
            process.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2.0)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2.0)
        if audio:
            result['audio'] = analyze_audio_raw(raw_audio, wav_path)
        shutil.rmtree(temp_dir, ignore_errors=True)

    if snapshot_dir is not None:
        snapshot_dir = Path(snapshot_dir)
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        for name, mask in result.get('masks', {}).items():
            png_path = snapshot_dir / f'{name}.png'
            write_png_rgb(png_path, PD_WIDTH, PD_HEIGHT, mask)
            result['snapshots'][name]['png'] = str(png_path)
            if write_ppm:
                ppm_path = snapshot_dir / f'{name}.ppm'
                write_ppm_rgb(ppm_path, PD_WIDTH, PD_HEIGHT, mask)
                result['snapshots'][name]['ppm'] = str(ppm_path)
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdx', required=True, type=Path, help='native .pdx bundle')
    parser.add_argument('--duration-ms', type=int, default=3000,
                        help='capture length after the first game frame (default 3000)')
    parser.add_argument('--press', action='append', default=[],
                        help='BUTTON:start_ms-end_ms (LEFT/RIGHT/UP/DOWN/ENTER/FIRE)')
    parser.add_argument('--snapshot', action='append', default=[],
                        help='name@ms snapshot time relative to the first game frame')
    parser.add_argument('--wav', type=Path, help='write trimmed 44.1 kHz stereo WAV')
    parser.add_argument('--out-dir', type=Path, default=None,
                        help='directory for snapshot PNG/PPM files')
    parser.add_argument('--ppm', action='store_true', help='also write PPM snapshots')
    parser.add_argument('--no-audio', action='store_true', help='disable SDL disk audio capture')
    parser.add_argument('--json', action='store_true', help='print the result as JSON')
    args = parser.parse_args(argv)
    try:
        result = run_pdx(args.pdx, duration_ms=args.duration_ms, presses=args.press,
                         snapshots=args.snapshot, wav_path=args.wav,
                         snapshot_dir=args.out_dir, write_ppm=args.ppm,
                         audio=not args.no_audio)
    except Exception as error:
        print(f'Error: {error}', file=sys.stderr)
        return 1
    result.pop('masks', None)
    if args.json:
        print(json.dumps(result, indent=1))
    else:
        print(f'Captured {args.pdx} in {result["duration_ms"]} ms')
        for name, stats in result['snapshots'].items():
            print(f'  {name}: white={stats["non_black"]} colors={stats["colors"]} {stats.get("png", "")}')
        audio = result['audio']
        print(f'  audio: peak={audio["peak"]} rms={audio["rms"]} active={audio["active_ms"]} ms'
              + (f' -> {audio["wav"]}' if audio.get('wav') else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
