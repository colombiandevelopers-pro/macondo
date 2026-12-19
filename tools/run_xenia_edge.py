#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Headless-ish RetroArch/Xenia Edge probe for native Xbox 360 XEX titles.

Xenia Edge's libretro frontend requires a Vulkan (or D3D12) hardware-render
context, which the tiny ctypes frontend in ``run_libretro_frame.py`` does not
provide.  This runner drives the installed RetroArch executable with a
temporary append-config: windowed Vulkan output, keyboard background input,
OSD disabled, ``--max-frames`` screenshot capture and optional FFmpeg MKV audio
recording.  Button presses use the same ``BUTTON:START-END`` frame ranges as
the libretro probe and are injected with keyboard input plus temporary window
focus on Windows.

The core and frontend are local, external resources; nothing is bundled here.
"""
from __future__ import annotations

import argparse
import configparser
import ctypes
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))
import emulator_paths  # noqa: E402

BUTTON_VK = {
    'B': 0x5A,       # z
    'A': 0x58,       # x
    'X': 0x43,       # c
    'Y': 0x56,       # v
    'START': 0x0D,   # enter
    'SELECT': 0xA1,  # rshift
    'UP': 0x57,      # w
    'DOWN': 0x53,    # s
    'LEFT': 0x41,    # a
    'RIGHT': 0x44,   # d
}


def find_retroarch() -> Path | None:
    candidate = emulator_paths.retroarch()
    if candidate.is_file():
        return candidate
    for name in ('retroarch.exe', 'retroarch'):
        found = shutil.which(name)
        if found:
            return Path(found)
    return None


def find_core() -> Path | None:
    candidate = emulator_paths.core_path('xenia_edge')
    return candidate if candidate.is_file() else None


def find_ffmpeg() -> Path | None:
    value = os.environ.get('MACONDO_FFMPEG')
    if value:
        path = Path(value)
        if path.is_file():
            return path
    parser = configparser.ConfigParser(interpolation=None)
    if (ROOT / 'maco.config').is_file():
        with (ROOT / 'maco.config').open(encoding='utf-8-sig') as stream:
            parser.read_file(stream)
        for section in ('windows', 'linux', 'macos', 'common'):
            if parser.has_section(section):
                raw = parser.get(section, 'ffmpeg', fallback='').strip()
                if raw:
                    path = Path(os.path.expanduser(raw))
                    path = path if path.is_absolute() else ROOT / path
                    if path.is_file():
                        return path
    for candidate in (
        ROOT / '.toolchain/common/ffmpeg/windows-x64/ffmpeg.exe',
        Path('C:/RetroArch-Win64/ffmpeg.exe'),
    ):
        if candidate.is_file():
            return candidate
    found = shutil.which('ffmpeg')
    return Path(found) if found else None


def parse_press(specs) -> list[tuple[str, int, int]]:
    ranges = []
    for spec in specs:
        try:
            name, span = spec.split(':', 1)
            start, end = span.split('-', 1)
            button = name.upper()
            if button not in BUTTON_VK:
                raise KeyError(button)
            ranges.append((button, int(start), int(end)))
        except (KeyError, ValueError) as error:
            raise ValueError(f'invalid --press value {spec!r}; use BUTTON:START-END') from error
    return ranges


def png_to_ppm(png_path: Path, ppm_path: Path) -> tuple[int, int]:
    """Decode RetroArch's 8-bit RGB/RGBA PNG screenshot to binary PPM."""
    data = png_path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'{png_path} is not a PNG file')
    position = 8
    idat = bytearray()
    width = height = bit_depth = colour_type = interlace = 0
    while position < len(data):
        length = struct.unpack_from('>I', data, position)[0]
        chunk_type = data[position + 4:position + 8]
        chunk = data[position + 8:position + 8 + length]
        position += 12 + length
        if chunk_type == b'IHDR':
            width, height, bit_depth, colour_type, _comp, _filt, interlace = struct.unpack('>IIBBBBB', chunk)
        elif chunk_type == b'IDAT':
            idat.extend(chunk)
        elif chunk_type == b'IEND':
            break
    if bit_depth != 8 or colour_type not in (0, 2, 4, 6) or interlace != 0:
        raise ValueError(f'unsupported PNG layout in {png_path}: depth={bit_depth} type={colour_type} interlace={interlace}')
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[colour_type]
    bpp = channels
    stride = width * bpp
    raw = zlib.decompress(bytes(idat))
    rows: list[bytes] = []
    previous = bytearray(stride)
    cursor = 0
    for _y in range(height):
        filter_type = raw[cursor]
        cursor += 1
        line = bytearray(raw[cursor:cursor + stride])
        cursor += stride
        if filter_type == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif filter_type == 2:
            for x in range(stride):
                line[x] = (line[x] + previous[x]) & 0xFF
        elif filter_type == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + previous[x]) >> 1)) & 0xFF
        elif filter_type == 4:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                up = previous[x]
                upper_left = previous[x - bpp] if x >= bpp else 0
                pa = abs(up - upper_left)
                pb = abs(left - upper_left)
                pc = abs(left + up - 2 * upper_left)
                predictor = left if pa <= pb and pa <= pc else (up if pb <= pc else upper_left)
                line[x] = (line[x] + predictor) & 0xFF
        elif filter_type != 0:
            raise ValueError(f'unsupported PNG filter {filter_type}')
        rows.append(bytes(line))
        previous = line
    rgb = bytearray()
    for line in rows:
        if colour_type in (2, 6):
            for x in range(0, stride, bpp):
                rgb.extend(line[x:x + 3])
        elif colour_type == 0:
            for value in line:
                rgb.extend((value, value, value))
        else:
            for x in range(0, stride, bpp):
                value = line[x]
                rgb.extend((value, value, value))
    ppm_path.write_bytes(b'P6\n%d %d\n255\n' % (width, height) + bytes(rgb))
    return width, height


if os.name == 'nt':
    from ctypes import wintypes as _wt

    _USER32 = ctypes.WinDLL('user32', use_last_error=True)
    _KERNEL32 = ctypes.WinDLL('kernel32', use_last_error=True)
    _KERNEL32.GetCurrentThreadId.restype = _wt.DWORD
    _ENUM_PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, _wt.HWND, _wt.LPARAM)

    def _windows_of(pid: int) -> list[int]:
        result: list[int] = []

        def callback(hwnd, _lparam):
            process_id = _wt.DWORD()
            _USER32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
            if process_id.value == pid and _USER32.IsWindowVisible(hwnd):
                result.append(int(hwnd))
            return True

        _USER32.EnumWindows(_ENUM_PROC(callback), 0)
        return result

    def _focus_window(hwnd: int) -> bool:
        for _attempt in range(40):
            if _USER32.IsWindow(hwnd) and _USER32.GetForegroundWindow() == hwnd:
                return True
            foreground = _USER32.GetForegroundWindow()
            foreground_tid = _USER32.GetWindowThreadProcessId(foreground, None)
            current_tid = _KERNEL32.GetCurrentThreadId()
            target_tid = _USER32.GetWindowThreadProcessId(hwnd, None)
            if foreground_tid:
                _USER32.AttachThreadInput(current_tid, foreground_tid, True)
            if target_tid:
                _USER32.AttachThreadInput(current_tid, target_tid, True)
            _USER32.ShowWindow(hwnd, 9)  # SW_RESTORE
            _USER32.BringWindowToTop(hwnd)
            _USER32.SetForegroundWindow(hwnd)
            _USER32.SetFocus(hwnd)
            if foreground_tid:
                _USER32.AttachThreadInput(current_tid, foreground_tid, False)
            if target_tid:
                _USER32.AttachThreadInput(current_tid, target_tid, False)
            if _USER32.GetForegroundWindow() == hwnd:
                return True
            time.sleep(0.04)
        return False

    def _refresh_window(pid: int, fallback: int) -> int:
        windows = _windows_of(pid)
        for candidate in windows:
            title = ctypes.create_unicode_buffer(64)
            _USER32.GetWindowTextW(candidate, title, 64)
            if title.value == 'RetroArch' or 'RetroArch' in title.value:
                return candidate
        if windows:
            return windows[0]
        return fallback if fallback and _USER32.IsWindow(fallback) else 0

    def _key_event(vk: int, down: bool) -> None:
        scan = _USER32.MapVirtualKeyW(vk, 0)
        _USER32.keybd_event(vk, scan, 0 if down else 2, 0)


def run(core_path: Path, rom_path: Path, frames: int, ppm_path: Path,
        presses=(), audio_wav: Path | None = None,
        retroarch_path: Path | None = None, ffmpeg_path: Path | None = None,
        system_dir: Path | None = None, timeout_slack: float = 40.0) -> tuple[int, int, int, int]:
    if os.name != 'nt':
        raise RuntimeError('Xenia Edge RetroArch probe automation currently requires Windows')
    retroarch = retroarch_path or find_retroarch()
    if retroarch is None or not retroarch.is_file():
        raise RuntimeError('RetroArch executable not found')
    if not core_path.is_file():
        raise RuntimeError(f'Xenia Edge core not found: {core_path}')
    core_path = core_path.resolve()
    rom_path = rom_path.resolve()
    ppm_path = Path(ppm_path).resolve()
    ppm_path.parent.mkdir(parents=True, exist_ok=True)
    output_dir = ppm_path.parent
    system = (system_dir or emulator_paths.system_dir()).resolve()
    ranges = parse_press(presses)
    ffmpeg = ffmpeg_path or find_ffmpeg()
    if audio_wav is not None and (ffmpeg is None or not ffmpeg.is_file()):
        raise RuntimeError('FFmpeg executable not found for Xenia Edge audio capture')
    with tempfile.TemporaryDirectory(prefix='maco-xenia-', dir=output_dir) as temporary:
        temp_dir = Path(temporary)
        png_path = temp_dir / 'frame.png'
        log_path = temp_dir / 'retroarch.log'
        mkv_path = temp_dir / 'audio.mkv'
        append_config = temp_dir / 'append.cfg'
        save_dir = temp_dir / 'saves'
        state_dir = temp_dir / 'states'
        save_dir.mkdir()
        state_dir.mkdir()
        append_config.write_text(
            'config_save_on_exit = "false"\n'
            'video_driver = "vulkan"\n'
            'video_fullscreen = "false"\n'
            'video_windowed_fullscreen = "false"\n'
            'video_windowed_position_width = 640\n'
            'video_windowed_position_height = 360\n'
            'video_font_enable = "false"\n'
            'notification_show_autoconfig = "false"\n'
            'notification_show_refresh_rate = "false"\n'
            'input_keyboard_background = "true"\n'
            'input_player1_up = "w"\n'
            'input_player1_down = "s"\n'
            'input_player1_left = "a"\n'
            'input_player1_right = "d"\n'
            'input_player1_b = "z"\n'
            'input_player1_a = "x"\n'
            'input_player1_x = "c"\n'
            'input_player1_y = "v"\n'
            'input_player1_start = "enter"\n'
            'input_player1_select = "rshift"\n'
            'audio_driver = "wasapi"\n'
            'audio_enable = "true"\n'
            'pause_on_focus = "false"\n'
            f'libretro_directory = "{emulator_paths.cores_dir().as_posix()}"\n'
            f'system_directory = "{system.as_posix()}"\n'
            f'savefile_directory = "{save_dir.as_posix()}"\n'
            f'savestate_directory = "{state_dir.as_posix()}"\n'
            f'screenshot_directory = "{temp_dir.as_posix()}"\n',
            encoding='ascii')
        command = [
            str(retroarch), '--appendconfig', str(append_config),
            '--verbose', '--log-file', str(log_path),
            '--max-frames', str(frames), '--max-frames-ss',
            '--max-frames-ss-path', str(png_path),
        ]
        if audio_wav is not None:
            command += ['--record', str(mkv_path)]
        command += ['-L', str(core_path), str(rom_path)]
        process = subprocess.Popen(command, cwd=str(ROOT),
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t0 = time.time()
        hwnd = None
        while time.time() - t0 < 20.0 and process.poll() is None:
            windows = _windows_of(process.pid)
            if windows:
                hwnd = windows[0]
                break
            time.sleep(0.03)
        if hwnd is None:
            if process.poll() is None:
                process.kill()
            log_tail = log_path.read_text(encoding='utf-8', errors='replace')[-3000:] if log_path.is_file() else ''
            raise RuntimeError('RetroArch did not open a window for Xenia Edge' + (':\n' + log_tail if log_tail else ''))
        t_window = time.time()
        debug_keys = bool(os.environ.get('MACONDO_XENIA_DEBUG'))
        if ranges:
            # Keyboard injection and process wait overlap: run the wait loop
            # with scheduled events interleaved below.
            events: dict[int, list[tuple[str, bool]]] = {}
            for button, start, end in ranges:
                events.setdefault(start, []).append((button, True))
                events.setdefault(end, []).append((button, False))
            for frame in sorted(events):
                target = t_window + frame / 60.0
                for button, down in events[frame]:
                    vk = BUTTON_VK[button]
                    if down:
                        wake = max(time.time(), target - 0.30)
                        while time.time() < wake and process.poll() is None:
                            time.sleep(min(0.02, max(0.0, wake - time.time())))
                        if process.poll() is not None:
                            break
                        hwnd = _refresh_window(process.pid, hwnd)
                        focused = _focus_window(hwnd)
                        time.sleep(0.22)
                        if _USER32.GetForegroundWindow() != hwnd:
                            focused = _focus_window(hwnd)
                        if not focused and debug_keys:
                            print(f'run_xenia_edge: focus failed for {button} at frame {frame}', file=sys.stderr)
                        _key_event(vk, True)
                    else:
                        wake = max(time.time(), target - 0.03)
                        while time.time() < wake and process.poll() is None:
                            time.sleep(min(0.02, max(0.0, wake - time.time())))
                        if process.poll() is not None:
                            break
                        hwnd = _refresh_window(process.pid, hwnd)
                        if _USER32.GetForegroundWindow() != hwnd:
                            _focus_window(hwnd)
                            time.sleep(0.05)
                        _key_event(vk, False)
        deadline = t_window + frames / 60.0 + timeout_slack
        try:
            process.wait(timeout=max(5.0, deadline - time.time()))
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
            raise RuntimeError(f'RetroArch did not exit within {timeout_slack}s slack for {frames} frames')
        if process.returncode != 0:
            log_tail = log_path.read_text(encoding='utf-8', errors='replace')[-3000:] if log_path.is_file() else ''
            raise RuntimeError(f'RetroArch exited with {process.returncode}' + (':\n' + log_tail if log_tail else ''))
        if not png_path.is_file():
            log_tail = log_path.read_text(encoding='utf-8', errors='replace')[-3000:] if log_path.is_file() else ''
            raise RuntimeError('Xenia Edge probe produced no screenshot' + (':\n' + log_tail if log_tail else ''))
        width, height = png_to_ppm(png_path, ppm_path)
        if audio_wav is not None:
            audio_wav = Path(audio_wav).resolve()
            audio_wav.parent.mkdir(parents=True, exist_ok=True)
            extract = subprocess.run(
                [str(ffmpeg), '-y', '-loglevel', 'error', '-i', str(mkv_path),
                 '-vn', '-acodec', 'pcm_s16le', str(audio_wav)],
                cwd=str(ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if extract.returncode:
                raise RuntimeError('FFmpeg audio extraction failed:\n' +
                                   extract.stderr.decode('utf-8', 'replace')[-3000:])
    # Compute the non-black count for a run_libretro_frame-like message.
    pixels = ppm_path.read_bytes().split(b'\n', 3)[3]
    nonblack = sum(1 for i in range(0, len(pixels), 3) if pixels[i:i + 3] != b'\0\0\0')
    peak = 0
    if audio_wav is not None:
        import wave
        with wave.open(str(audio_wav), 'rb') as stream:
            raw = stream.readframes(stream.getnframes())
            if raw:
                if stream.getsampwidth() == 2:
                    samples = struct.unpack('<%dh' % (len(raw) // 2), raw)
                    peak = max(abs(value) for value in samples)
                else:
                    peak = max(abs(value - 0x80) for value in raw)
    return width, height, nonblack, peak


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--frames', type=int, default=300)
    parser.add_argument('--press', action='append', default=[], metavar='BUTTON:START-END')
    parser.add_argument('--audio-wav', type=Path, default=None)
    parser.add_argument('--core', type=Path, default=None)
    parser.add_argument('--retroarch', type=Path, default=None)
    parser.add_argument('--ffmpeg', type=Path, default=None)
    parser.add_argument('--system-dir', type=Path, default=None)
    args = parser.parse_args()
    core = args.core or find_core()
    if core is None:
        print('Xenia Edge libretro core not found (expected RetroArch cores/xenia_edge_libretro.dll)',
              file=sys.stderr)
        return 2
    width, height, nonblack, peak = run(
        core, args.rom, args.frames, args.output, args.press,
        args.audio_wav, args.retroarch, args.ffmpeg, args.system_dir)
    print(f'{args.output}: {width}x{height}, non-black pixels {nonblack}')
    if args.audio_wav is not None:
        print(f'{args.audio_wav}: audio peak {peak}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
