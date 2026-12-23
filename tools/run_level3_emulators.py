#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Headless validation of the Level 3 ports that have no libretro core.

  zxnext    ZEsarUX (TBBlue, fast boot) loads the .nex, runs for N seconds,
            dumps $4000-$FFFF and the audio stream; the ULA screen
            ($4000 bitmap + $5800 attributes) is rendered to PNG/PPM.
  samcoupe  MAME ``samcoupe`` boots the .mgt (types BOOT), a Lua hook saves
            the screen at the requested frame and ``-wavwrite`` records audio.
  mega65    Xemu ``xmega65`` loads the C64-mode .prg with ``-prg`` and saves
            a PNG screenshot on exit (``-screenshot``) after N seconds.

Emulators and BIOS/ROM files are read from the paths configured in
maco.config (``zesarux``, ``mame``, ``xmega65``, ``mega65_rom``,
``samcoupe_roms``), defaulting to C:/otrosemuladores; nothing is copied into
the repository. Output: ``<out>.png``, ``<out>.ppm``, ``<out>.wav`` and a
``non-black pixels N`` / ``audio peak N`` summary on stdout.
"""
from __future__ import annotations

import argparse
import array
import configparser
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import wave
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULTS = {
    'zesarux': 'C:/otrosemuladores/zesarux/ZEsarUX_windows-13.1/zesarux.exe',
    'mame': 'C:/retrobat/emulators/mame/mame.exe',
    'xmega65': 'C:/otrosemuladores/xemu/xmega65.exe',
    'mega65_rom': 'C:/otrosemuladores/mega65.rom',
    'samcoupe_roms': 'C:/otrosemuladores/SamCoupeROMs.zip',
}
ZX_PALETTE = [(0, 0, 0), (0, 0, 0xD7), (0xD7, 0, 0), (0xD7, 0, 0xD7), (0, 0xD7, 0), (0, 0xD7, 0xD7),
              (0xD7, 0xD7, 0), (0xD7, 0xD7, 0xD7), (0, 0, 0), (0, 0, 0xFF), (0xFF, 0, 0), (0xFF, 0, 0xFF),
              (0, 0xFF, 0), (0, 0xFF, 0xFF), (0xFF, 0xFF, 0), (0xFF, 0xFF, 0xFF)]


def config_path(key: str) -> Path:
    parser = configparser.ConfigParser(interpolation=None)
    cfg = ROOT / 'maco.config'
    if cfg.is_file():
        with cfg.open(encoding='utf-8-sig') as stream:
            parser.read_file(stream)
    for section in ('windows' if os.name == 'nt' else 'linux', 'common'):
        if parser.has_section(section) and parser.get(section, key, fallback='').strip():
            value = Path(parser.get(section, key).strip())
            return value if value.is_absolute() else ROOT / value
    return Path(DEFAULTS[key])


def write_png(path: Path, width: int, height: int, rgb: bytes, scale: int = 2) -> None:
    rows = []
    for y in range(height):
        row = rgb[y * width * 3:(y + 1) * width * 3]
        if scale > 1:
            row = b''.join(row[x * 3:x * 3 + 3] * scale for x in range(width))
        rows.extend([b'\x00' + row] * scale)

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body) & 0xffffffff)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width * scale, height * scale, 8, 2, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b''))


def write_ppm(path: Path, width: int, height: int, rgb: bytes) -> None:
    path.write_bytes(f'P6\n{width} {height}\n255\n'.encode() + rgb)


def zx_screen(ram: bytes) -> bytes:
    """Render a ULA screen from memory starting at $4000."""
    out = bytearray(256 * 192 * 3)
    for y in range(192):
        line = ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)
        for col in range(32):
            bits = ram[line + col]
            attr = ram[0x1800 + (y >> 3) * 32 + col]
            bright = 8 if attr & 0x40 else 0
            ink, paper = ZX_PALETTE[(attr & 7) | bright], ZX_PALETTE[((attr >> 3) & 7) | bright]
            for b in range(8):
                o = (y * 256 + col * 8 + b) * 3
                out[o:o + 3] = bytes(ink if bits & (0x80 >> b) else paper)
    return bytes(out)


def raw_peak(path: Path) -> int:
    """Peak of a raw signed 8-bit stream (ZEsarUX --aofile) scaled to 16 bits."""
    if not path.is_file():
        return 0
    data = path.read_bytes()
    if not data:
        return 0
    values = array.array('b', data)
    return (max(values) - min(values)) * 128


def wav_peak(path: Path) -> int:
    try:
        with wave.open(str(path), 'rb') as sound:
            frames = sound.readframes(sound.getnframes())
            if sound.getsampwidth() != 2:
                return 1 if any(frames) else 0
        samples = array.array('h', frames)
        return max((abs(s) for s in samples), default=0)
    except (OSError, wave.Error, EOFError):
        return 0


def summary(out: Path, width: int, height: int, rgb: bytes, peak: int) -> None:
    write_ppm(out.with_suffix('.ppm'), width, height, rgb)
    write_png(out.with_suffix('.png'), width, height, rgb)
    nonblack = sum(1 for i in range(0, len(rgb), 3) if rgb[i:i + 3] != b'\x00\x00\x00')
    print(f'{out.with_suffix(".ppm")}: {width}x{height}, non-black pixels {nonblack}')
    print(f'{out.with_suffix(".wav")}: audio peak {peak}')


def run_zesarux(rom: Path, out: Path, seconds: int) -> int:
    exe = config_path('zesarux')
    if not exe.is_file():
        print(f'SKIP: missing ZEsarUX: {exe}')
        return 2
    with tempfile.TemporaryDirectory(prefix='maco-zesarux-') as tmp:
        tmp = Path(tmp)
        audio = tmp / 'audio.raw'
        port = 10123
        args = [str(exe), '--noconfigfile', '--nodisableconsole', '--machine', 'TBBlue', '--tbblue-fast-boot-mode',
                '--vo', 'null', '--ao', 'null', '--aofile', str(audio), '--nowelcomemessage', '--quickexit',
                '--enable-remoteprotocol', '--remoteprotocol-port', str(port),
                '--exit-after', str(seconds + 30), '--snap', str(rom.resolve())]
        proc = subprocess.Popen(args, cwd=exe.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        time.sleep(seconds)
        try:
            if os.environ.get('MACO_ZXN_SPEED_PROBE'):
                # Two screens one second apart (speed check of the HUD tick).
                first = zrcp_read_memory(port, 0x4000, 6912)
                write_png(out.with_name(out.stem + '_t0.png'), 256, 192, zx_screen(first))
                time.sleep(1.0)
                second = zrcp_read_memory(port, 0x4000, 6912)
                write_png(out.with_name(out.stem + '_t1.png'), 256, 192, zx_screen(second))
            screen = zrcp_read_memory(port, 0x4000, 6912)
        except (OSError, ValueError) as error:
            proc.kill()
            proc.wait()
            print(f'FAIL: ZEsarUX remote protocol: {error}')
            return 1
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait()
        width, height, rgb = 256, 192, zx_screen(screen)
        peak = raw_peak(audio)
        if audio.is_file():
            data = array.array('b', audio.read_bytes())
            with wave.open(str(out.with_suffix('.wav')), 'wb') as sound:
                sound.setnchannels(1); sound.setsampwidth(2); sound.setframerate(15600)
                sound.writeframes(array.array('h', (v * 256 for v in data)).tobytes())
    summary(out, width, height, rgb, peak)
    return 0


def zrcp_read_memory(port: int, address: int, length: int) -> bytes:
    """ZEsarUX remote protocol (ZRCP): 'read-memory ADDR LEN' answers hex."""
    import socket
    with socket.create_connection(('127.0.0.1', port), timeout=10) as sock:
        import re

        def command(text: str, want_hex: int = 0) -> str:
            sock.sendall(text.encode() + b'\n')
            buffer = b''
            deadline = time.time() + 10
            while time.time() < deadline:
                try:
                    chunk = sock.recv(65536)
                except socket.timeout:
                    break
                if not chunk:
                    break
                buffer += chunk
                done = buffer.rstrip().endswith(b'command>')
                if done and (not want_hex or re.search(rb'[0-9A-Fa-f]{%d}' % want_hex, buffer)):
                    break
            return buffer.decode(errors='replace')
        command('')
        time.sleep(0.3)
        reply = command(f'read-memory {address} {length}', want_hex=length * 2)
    runs = re.findall(r'[0-9A-Fa-f]{64,}', reply)
    hexdigits = max(runs, key=len) if runs else ''
    hexdigits = hexdigits[:len(hexdigits) // 2 * 2]
    data = bytes.fromhex(hexdigits[:length * 2])
    if len(data) < length:
        raise OSError(f'short read-memory reply ({len(data)} bytes): {reply[:200]!r}')
    return data


def zesarux_last_frame(data: bytes, log: str) -> tuple[int, int, bytes]:
    """ZEsarUX --vofile writes consecutive raw frames; find the geometry by
    trying the window sizes it uses (with/without border, zoom 1/2) for
    24-bit and 32-bit pixels, and return the last frame as RGB."""
    import re
    sizes = [(int(w), int(h)) for w, h in re.findall(r'(\d{3})\s*[xX]\s*(\d{3})', log)]
    sizes += [(352, 296), (320, 256), (256, 192), (704, 592), (640, 512), (360, 288), (352, 288)]
    for bpp in (3, 4, 2):
        for w, h in sizes:
            frame = w * h * bpp
            if frame and len(data) % frame == 0 and len(data) >= frame:
                raw = data[-frame:]
                if bpp == 3:
                    return w, h, raw
                if bpp == 4:
                    return w, h, b''.join(raw[i:i + 3][::-1] for i in range(0, frame, 4))
                out = bytearray()
                for i in range(0, frame, 2):
                    v = raw[i] | (raw[i + 1] << 8)
                    out += bytes((((v >> 11) & 31) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3))
                return w, h, bytes(out)
    raise SystemExit(f'FAIL: unknown ZEsarUX video geometry for {len(data)} bytes')


SAM_ROM_NAMES = {'ROM30': 'rom30.z5', 'ROM31': 'rom31.z5', 'ROM25': 'rom25.z5', 'ROM24': 'rom24.z5',
                 'ROM21': 'rom21.z5', 'ROM20': 'rom20.z5', 'ROM181': 'rom181.z5', 'ROM18': 'rom18.z5',
                 'ROM14': 'rom14.z5', 'ROM13': 'rom13.z5', 'ROM12': 'rom12.z5', 'ROM10': 'rom10.z5',
                 'ROM04': 'rom04.z5', 'ROM01': 'rom01.z5'}


def run_mame_sam(rom: Path, out: Path, frames: int, presses: list[str]) -> int:
    mame, roms = config_path('mame'), config_path('samcoupe_roms')
    if not mame.is_file() or not roms.is_file():
        print(f'SKIP: missing MAME ({mame}) or SAM Coupe ROMs ({roms})')
        return 2
    with tempfile.TemporaryDirectory(prefix='maco-sam-') as tmp:
        tmp = Path(tmp)
        (tmp / 'roms').mkdir()
        with zipfile.ZipFile(roms) as source, zipfile.ZipFile(tmp / 'roms/samcoupe.zip', 'w') as target:
            for info in source.infolist():
                name = SAM_ROM_NAMES.get(Path(info.filename).name.upper())
                if name:
                    target.writestr(name, source.read(info))
        snap = tmp / 'frame.raw'
        key_lines = []
        for item in presses:
            key, _, span = item.partition(':')
            start, _, end = span.partition('-')
            key_lines.append(f'  {{"{key}", {int(start)}, {int(end or start)}}},')
        lua = tmp / 'probe.lua'
        lua.write_text(
            'local frame = 0\n'
            'local presses = {\n' + '\n'.join(key_lines) + '\n}\n'
            'local function field(name)\n'
            '  for _, port in pairs(manager.machine.ioport.ports) do\n'
            '    for fname, f in pairs(port.fields) do if fname == name then return f end end\n'
            '  end\n'
            'end\n'
            'emu.register_frame_done(function()\n'
            '  frame = frame + 1\n'
            + (f'  if frame == 2 then local lf = io.open([[{tmp / "fields.txt"}]], "w")\n'
               '    for pn, port in pairs(manager.machine.ioport.ports) do\n'
               '      for fname, f in pairs(port.fields) do lf:write(pn .. " | " .. fname .. "\\n") end\n'
               '    end lf:close() end\n' if os.environ.get('MACO_LIST_FIELDS') else '') +
            '  local state = {}\n'
            '  for _, p in ipairs(presses) do\n'
            '    local on = frame >= p[2] and frame <= p[3]\n'
            '    state[p[1]] = state[p[1]] or on\n'
            '  end\n'
            '  for name, on in pairs(state) do\n'
            '    local f = field(name)\n'
            '    if f then f:set_value(on and 1 or 0) end\n'
            '  end\n'
            f'  if frame == {frames} then\n'
            '    local s = manager.machine.screens[":screen"]\n'
            '    local w, h = s.width, s.height\n'
            '    local px = s:pixels()\n'
            f'    local f = io.open([[{snap}]], "wb")\n'
            '    f:write(string.pack("<I4I4", w, h)) f:write(px) f:close()\n'
            '    manager.machine:exit()\n'
            '  end\n'
            'end)\n', encoding='ascii')
        wav = out.with_suffix('.wav').resolve()   # MAME runs in the temp dir
        args = [str(mame), 'samcoupe', '-bios', '30', '-rompath', str(tmp / 'roms'), '-flop1', str(rom.resolve()),
                '-video', 'none', '-sound', 'none', '-nothrottle', '-skip_gameinfo', '-wavwrite', str(wav),
                '-autoboot_delay', '3', '-autoboot_command', 'boot\\n', '-autoboot_script', str(lua),
                '-seconds_to_run', str(frames // 50 + 30)]
        result = subprocess.run(args, cwd=tmp, capture_output=True, text=True, timeout=600)
        if (tmp / 'fields.txt').is_file():
            shutil.copy2(tmp / 'fields.txt', out.with_suffix('.fields.txt'))
        if not snap.is_file():
            print('FAIL: MAME produced no frame\n' + (result.stdout + result.stderr)[-2000:])
            return 1
        data = snap.read_bytes()
        w, h = struct.unpack_from('<II', data)
        pixels = data[8:]
        rgb = bytearray()
        for i in range(0, w * h * 4, 4):
            b, g, r = pixels[i], pixels[i + 1], pixels[i + 2]
            rgb += bytes((r, g, b))
    summary(out, w, h, bytes(rgb), wav_peak(wav))
    return 0


def close_windows(pid: int, dialogs_only: bool) -> None:
    """Windows only: press OK on message boxes of ``pid`` (class #32770) or,
    with dialogs_only=False, also send WM_CLOSE to its main windows."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    WM_CLOSE, WM_COMMAND, IDOK = 0x0010, 0x0111, 1
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            found.append((hwnd, name.value))
        return True
    user32.EnumWindows(callback, 0)
    for hwnd, cls in found:
        if cls == '#32770':
            user32.PostMessageW(hwnd, WM_COMMAND, IDOK, 0)
        elif not dialogs_only:
            user32.PostMessageW(hwnd, WM_CLOSE, 0, 0)


def press_return(pid: int) -> None:
    """Post a RETURN key press to the emulator's main (SDL) window."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    WM_KEYDOWN, WM_KEYUP, VK_RETURN = 0x0100, 0x0101, 0x0D
    targets = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def callback(hwnd, _lparam):
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user32.IsWindowVisible(hwnd):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(hwnd, name, 64)
            if name.value != '#32770':
                targets.append(hwnd)
        return True
    user32.EnumWindows(callback, 0)
    for hwnd in targets:
        user32.SetForegroundWindow(hwnd)
        user32.PostMessageW(hwnd, WM_KEYDOWN, VK_RETURN, 0x001C0001)
        time.sleep(0.1)
        user32.PostMessageW(hwnd, WM_KEYUP, VK_RETURN, 0xC01C0001)


def run_xmega65(rom: Path, out: Path, seconds: int) -> int:
    exe, mrom = config_path('xmega65'), config_path('mega65_rom')
    if not exe.is_file() or not mrom.is_file():
        print(f'SKIP: missing xmega65 ({exe}) or MEGA65.ROM ({mrom})')
        return 2
    with tempfile.TemporaryDirectory(prefix='maco-xemu-') as tmp:
        tmp = Path(tmp)
        shot = tmp / 'shot.png'
        args = [str(exe), '-rom', str(mrom), '-prg', str(rom.resolve()), '-screenshot', str(shot),
                '-fastboot', '-nosound', '-syscon', '-virtsd', '-sdimg', str(tmp)]
        log = open(out.with_suffix('.log'), 'w', encoding='utf-8', errors='replace')
        proc = subprocess.Popen(args, cwd=exe.parent, stdout=log, stderr=subprocess.STDOUT)
        # First runs show modal message boxes (e.g. "Cannot load I2C
        # reg-space"); dismiss them while the program runs.
        start = time.time()
        deadline = start + seconds
        returns = [3, 5, 7]   # first run: RETURN leaves the on-boarding utility
        while time.time() < deadline:
            time.sleep(0.5)
            if os.name == 'nt':
                close_windows(proc.pid, dialogs_only=True)
                if returns and time.time() - start >= returns[0]:
                    returns.pop(0)
                    press_return(proc.pid)
        # A graceful close (WM_CLOSE) runs Xemu's shutdown callback, which
        # writes the -screenshot PNG; a hard kill would skip it.
        if os.name == 'nt':
            for _ in range(20):
                close_windows(proc.pid, dialogs_only=False)
                if proc.poll() is not None:
                    break
                time.sleep(0.5)
        else:
            proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        if not shot.is_file():
            print('FAIL: xmega65 produced no screenshot')
            return 1
        shutil.copy2(shot, out.with_suffix('.png'))
    print(f'{out.with_suffix(".png")}: screenshot saved')
    try:
        width, height, rgb = read_png_rgb(out.with_suffix('.png'))
    except (ValueError, zlib.error) as error:
        print(f'WARN: cannot decode screenshot: {error}')
        return 0
    # The screen is drawn over a solid background colour (not black), so
    # count the pixels that differ from the dominant colour.
    from collections import Counter
    pixels = [rgb[i:i + 3] for i in range(0, len(rgb), 3)]
    background = Counter(pixels).most_common(1)[0][0]
    content = sum(1 for p in pixels if p != background)
    print(f'{out.with_suffix(".png")}: {width}x{height}, non-black pixels {content} (non-background)')
    return 0


def read_png_rgb(path: Path) -> tuple[int, int, bytes]:
    """Decode a non-interlaced 8-bit RGB/RGBA PNG (Xemu screenshots)."""
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('not a PNG')
    pos, idat, header, plte = 8, b'', None, b''
    while pos < len(data):
        length, tag = struct.unpack_from('>I4s', data, pos)
        body = data[pos + 8:pos + 8 + length]
        if tag == b'IHDR':
            header = struct.unpack('>IIBBBBB', body)
        elif tag == b'PLTE':
            plte = body
        elif tag == b'IDAT':
            idat += body
        pos += 12 + length
    if not header:
        raise ValueError('no IHDR')
    width, height, depth, colour, _, _, interlace = header
    indexed = colour == 3 and depth in (1, 2, 4, 8) and plte
    if interlace or not (indexed or (depth == 8 and colour in (2, 6))):
        raise ValueError(f'unsupported PNG (depth {depth}, colour {colour}, interlace {interlace})')
    bpp = 1 if indexed else 3 if colour == 2 else 4
    stride = (width * depth + 7) // 8 if indexed else width * bpp
    raw = zlib.decompress(idat)
    out, prev = bytearray(), bytearray(stride)
    for y in range(height):
        kind = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if kind == 1:
                line[x] = (line[x] + a) & 255
            elif kind == 2:
                line[x] = (line[x] + b) & 255
            elif kind == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif kind == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        prev = line
        if indexed:
            per_byte, mask = 8 // depth, (1 << depth) - 1
            for x in range(width):
                shift = 8 - depth * (x % per_byte + 1)
                index = (line[x // per_byte] >> shift) & mask
                out += plte[index * 3:index * 3 + 3]
        elif bpp == 3:
            out += line
        else:
            for x in range(width):
                out += line[x * 4:x * 4 + 3]
    return width, height, bytes(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('port', choices=['zxnext', 'samcoupe', 'mega65'])
    parser.add_argument('rom', type=Path)
    parser.add_argument('output', type=Path, help='output path stem (.png/.ppm/.wav are added)')
    parser.add_argument('--seconds', type=int, default=12)
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--press', action='append', default=[], metavar='FIELD:START-END')
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.port == 'zxnext':
        return run_zesarux(args.rom, args.output, args.seconds)
    if args.port == 'samcoupe':
        # Leave the ROM intro with Space, then F9 (BOOT) loads SAMDOS and the
        # auto-run game from the z88dk .mgt.
        presses = ['Space:150-156', 'F9:250-256'] + args.press
        frames = 1500 if args.frames == 600 else args.frames
        return run_mame_sam(args.rom, args.output, frames, presses)
    return run_xmega65(args.rom, args.output, args.seconds)


if __name__ == '__main__':
    sys.exit(main())
