#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native Macondo Game & Watch firmware .bin in GWemu and capture frames.

Automation around a local GWemu (QEMU fork for the STM32H7B0 Game & Watch):
  * stages the raw firmware image as internal flash bank 1 (256 KiB);
  * writes a GNW_TIMELINE file with button events, screenshots and quit;
  * launches GWemu headless and decodes the 2x-upscaled 640x480 PNG dumps
    back into the native 320x240 RGB canvas;
  * exposes simple pixel statistics/diff helpers for validation tests.

No emulator binary, firmware, BIOS or SDK is stored in the repository.  The
runner finds GWemu via MACONDO_GWEMU/GWEMU, maco.config ``gwemu`` or the local
install under .toolchain/gwemu.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import struct
import subprocess
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 320, 240
BANK_SIZE = 256 * 1024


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


def find_gwemu() -> Path | None:
    """Locate the GWemu executable (never bundled in the repository)."""
    candidates: list[Path] = []
    for variable in ('MACONDO_GWEMU', 'GWEMU', 'GWEMU_BIN'):
        value = os.environ.get(variable)
        if value:
            candidates.append(Path(os.path.expanduser(value)))
    value = _config_value('gwemu', 'windows' if os.name == 'nt' else 'common')
    if value:
        path = Path(os.path.expanduser(value))
        candidates.append(path if path.is_absolute() else ROOT / path)
    candidates.extend([
        ROOT / '.toolchain' / 'gwemu' / 'gwemu-portable.exe',
        ROOT / '.toolchain' / 'gwemu' / 'gwemu.exe',
        Path('C:/otrosemuladores/gwemu/gwemu-portable.exe'),
        Path('C:/otrasherramientas/gwemu/gwemu-portable.exe'),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate.resolve()
    found = shutil.which('gwemu') or shutil.which('gwemu-portable')
    return Path(found).resolve() if found else None


def available() -> bool:
    return find_gwemu() is not None


def _paeth(a: int, b: int, c: int) -> int:
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def _decode_png(path: Path) -> bytes:
    """Decode a non-interlaced 8-bit PNG and return native 320x240 RGB bytes."""
    data = Path(path).read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise RuntimeError(f'not a PNG file: {path}')
    pos = 8
    width = height = depth = color = interlace = None
    idat = bytearray()
    while pos + 8 <= len(data):
        length = struct.unpack_from('>I', data, pos)[0]
        kind = data[pos + 4:pos + 8]
        payload = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b'IHDR':
            width, height, depth, color, _comp, _filt, interlace = struct.unpack(
                '>IIBBBBB', payload)
        elif kind == b'IDAT':
            idat.extend(payload)
        elif kind == b'IEND':
            break
    if width is None or height is None:
        raise RuntimeError(f'PNG missing IHDR: {path}')
    if depth != 8 or interlace != 0 or color not in (0, 2, 4, 6):
        raise RuntimeError(
            f'unsupported PNG format depth={depth} color={color} interlace={interlace}: {path}')
    bpp = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    stride = width * bpp
    raw = zlib.decompress(bytes(idat))
    if len(raw) < height * (stride + 1):
        raise RuntimeError(f'truncated PNG image data: {path}')
    rows: list[bytes] = []
    previous = bytearray(stride)
    offset = 0
    for _y in range(height):
        filt = raw[offset]
        offset += 1
        row = bytearray(raw[offset:offset + stride])
        offset += stride
        if filt == 1:
            for i in range(bpp, stride):
                row[i] = (row[i] + row[i - bpp]) & 0xFF
        elif filt == 2:
            for i in range(stride):
                row[i] = (row[i] + previous[i]) & 0xFF
        elif filt == 3:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif filt == 4:
            for i in range(stride):
                left = row[i - bpp] if i >= bpp else 0
                row[i] = (row[i] + _paeth(left, previous[i],
                                          previous[i - bpp] if i >= bpp else 0)) & 0xFF
        elif filt != 0:
            raise RuntimeError(f'unsupported PNG filter {filt}: {path}')
        rows.append(bytes(row))
        previous = row

    # QEMU/GWemu screenshots come out 2x-upscaled (640x480) with duplicated
    # pixels; reduce integer scale factors back to the native 320x240 panel.
    if width % WIDTH or height % HEIGHT:
        raise RuntimeError(f'unexpected GWemu screenshot size {width}x{height}: {path}')
    scale_x, scale_y = width // WIDTH, height // HEIGHT
    if scale_x != scale_y:
        raise RuntimeError(f'non-square GWemu screenshot scale {width}x{height}: {path}')
    scale = scale_x
    rgb = bytearray(WIDTH * HEIGHT * 3)
    out = 0
    for y in range(HEIGHT):
        row = rows[y * scale]
        for x in range(WIDTH):
            src = x * scale * bpp
            if color == 2:
                rgb[out] = row[src]
                rgb[out + 1] = row[src + 1]
                rgb[out + 2] = row[src + 2]
            elif color == 6:
                rgb[out] = row[src]
                rgb[out + 1] = row[src + 1]
                rgb[out + 2] = row[src + 2]
            elif color == 0:
                grey = row[src]
                rgb[out] = rgb[out + 1] = rgb[out + 2] = grey
            else:
                grey = row[src]
                alpha = row[src + 1]
                value = (grey * alpha + 127) // 255
                rgb[out] = rgb[out + 1] = rgb[out + 2] = value
            out += 3
    return bytes(rgb)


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

    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (struct.pack('>I', len(payload)) + kind + payload +
                struct.pack('>I', zlib.crc32(kind + payload) & 0xFFFFFFFF))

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


def _stage_firmware(firmware: Path, work_dir: Path) -> Path:
    data = Path(firmware).read_bytes()
    if not data:
        raise ValueError(f'empty firmware image: {firmware}')
    if len(data) > BANK_SIZE:
        raise ValueError(
            f'firmware image is {len(data)} bytes, larger than the {BANK_SIZE}-byte internal flash bank')
    if len(data) < BANK_SIZE:
        data = data + b'\xff' * (BANK_SIZE - len(data))
    bank1 = work_dir / 'bank1.bin'
    bank1.write_bytes(data)
    return bank1


def run_timeline(firmware: Path, work_dir: Path, timeline_text: str,
                 timeout: float = 40.0) -> dict[str, bytes]:
    """Run one firmware image with a GWemu ``GNW_TIMELINE`` script.

    Timeline screenshots are decoded from PNG back into native 320x240 RGB
    bytes and returned keyed by the screenshot file stem.
    """
    emulator = find_gwemu()
    if emulator is None:
        raise RuntimeError('GWemu executable not found')
    firmware = Path(firmware)
    work_dir = Path(work_dir)
    work_dir.mkdir(parents=True, exist_ok=True)
    _stage_firmware(firmware, work_dir)
    timeline_path = work_dir / 'timeline.txt'
    timeline_path.write_text(timeline_text, encoding='utf-8')
    env = os.environ.copy()
    for key in list(env):
        if key.startswith('GNW_PROFILE_') or key in (
                'GNW_TIMELINE_RECORD', 'GNW_AUTO_INPUT', 'GNW_CHECKPOINTS'):
            env.pop(key, None)
    env['GNW_TIMELINE'] = str(timeline_path.resolve())
    env['GNW_OUT'] = str(work_dir.resolve())
    command = [
        str(emulator), '-machine', 'gnw-h7b0',
        '-global', 'gnw-h7b0-soc.bank1-image=bank1.bin',
        '-display', 'none', '-monitor', 'none',
        '-audiodev', 'none,id=snd0',
        '-global', 'gnw-h7b0-sai1.audiodev=snd0',
    ]
    log_path = work_dir / 'gwemu.log'
    started = time.monotonic()
    try:
        result = subprocess.run(command, cwd=str(work_dir), env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        output = (exc.output or b'').decode('utf-8', 'replace')
        (log_path).write_text(output, encoding='utf-8')
        raise RuntimeError('GWemu timed out waiting for timeline quit:\n' + output[-2000:])
    elapsed = time.monotonic() - started
    output = result.stdout.decode('utf-8', 'replace')
    log_path.write_text(output, encoding='utf-8')
    if result.returncode != 0:
        raise RuntimeError(f'GWemu exited with code {result.returncode}:\n' + output[-3000:])
    snapshots: dict[str, bytes] = {}
    for raw_line in timeline_text.splitlines():
        line = raw_line.split('#', 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[1].lower() == 'screenshot':
            token = parts[2]
            shot = Path(token)
            if not shot.is_absolute():
                shot = work_dir / shot
            if not shot.is_file():
                raise RuntimeError(f'GWemu did not produce timeline screenshot {shot}:\n' + output[-2000:])
            snapshots[shot.stem] = _decode_png(shot)
    return snapshots


def run_script(firmware: Path, work_dir: Path, script: list[dict],
               timeout: float = 40.0) -> dict[str, bytes]:
    """Run a simple wait/key/press/snapshot script through ``run_timeline``.

    Actions use physical Game & Watch buttons (``left``, ``right``, ``up``,
    ``down``, ``a``, ``b``, ``game``, ``time``, ``start``, ``select``,
    ``pause``).  ``snapshot`` names are returned as keys in the result.
    """
    now = 0.0
    lines: list[str] = []
    for action in script:
        op = action.get('op', '')
        if op == 'wait':
            now += max(0.0, float(action.get('ms', 0))) / 1000.0
        elif op == 'snapshot':
            name = str(action['name'])
            if not name.lower().endswith('.png'):
                name += '.png'
            lines.append(f'{now:.3f} screenshot {name}')
        elif op == 'press':
            button = str(action['button']).lower()
            ms = float(action.get('ms', 100))
            lines.append(f'{now:.3f} hold {button} {max(0.01, ms / 1000.0):.3f}')
            now += max(0.01, ms / 1000.0)
        elif op == 'key':
            button = str(action['button']).lower()
            mode = str(action.get('action', 'down')).lower()
            if mode == 'down':
                lines.append(f'{now:.3f} down {button}')
            elif mode in ('up', 'release'):
                lines.append(f'{now:.3f} release {button}')
            else:
                raise ValueError(f'unknown key action {mode!r}')
        elif op == 'quit':
            lines.append(f'{now:.3f} quit')
        else:
            raise ValueError(f'unknown script action {op!r}')
    if not any(line.split()[1].lower() == 'quit' for line in lines if len(line.split()) >= 2):
        lines.append(f'{now + 0.25:.3f} quit')
    return run_timeline(firmware, work_dir, '\n'.join(lines) + '\n', timeout=timeout)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path, help='raw gw_stm32 .bin firmware')
    parser.add_argument('work_dir', type=Path, help='directory for staging, timeline and PNGs')
    parser.add_argument('--timeline', type=Path,
                        help='explicit GNW_TIMELINE file (contents copied into work_dir)')
    parser.add_argument('--script', help='JSON list of wait/key/press/snapshot actions')
    parser.add_argument('--ppm', nargs='*', default=[], help='snapshot stems to also write as PPM')
    parser.add_argument('--timeout', type=float, default=40.0)
    args = parser.parse_args()
    if args.script:
        import json
        script = json.loads(args.script)
        snapshots = run_script(args.firmware, args.work_dir, script, timeout=args.timeout)
    elif args.timeline:
        snapshots = run_timeline(args.firmware, args.work_dir,
                                 Path(args.timeline).read_text(encoding='utf-8'),
                                 timeout=args.timeout)
    else:
        raise SystemExit('specify --script or --timeline')
    for name in args.ppm or sorted(snapshots):
        if name in snapshots:
            _write_ppm(Path(args.work_dir) / f'{name}.ppm', snapshots[name])
    for name, rgb in snapshots.items():
        nonblack, colors = pixel_stats(rgb)
        print(f'{name}: nonblack={nonblack} colors={colors}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
