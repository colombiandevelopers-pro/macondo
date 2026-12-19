#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native TRS-80 Color Computer 3 Macondo cartridge in standalone MAME.

The external MAME installation and the legal user-supplied CoCo ROM archives are
referenced by path only; no emulator, ROM or copyrighted firmware is copied into
the repository.  The cartridge is the native 32 KiB AOT image with the Macondo
boot stub at $C000 built by ``tools/build_port.py coco``.

MAME's ``coco3`` driver is run with 512 KiB RAM and the RGB monitor setting.
Because MAME's CoCo ROM archives are distributed split across ``coco.zip``,
``coco2.zip``, ``coco2b.zip``, ``coco3.zip`` and ``coco3p.zip``, the runner
merges the files present in the local BIOS directory into a temporary
``coco.zip`` inside its throwaway working directory.  Nothing is stored in the
repository.

Input is injected through MAME's live keyboard-matrix ioport fields (row 3 for
the directions/Space fire button, row 6 for Enter).  ``coco_wait_vsync`` and the
PIA1 6-bit DAC are clocked by real emulation, so ``-wavwrite`` captures actual
hardware-generated audio.  ``video:snapshot_pixels()`` returns the native
639x239 BGRA monitor raster; the runner extracts the active 160x192 logical
GIME pixels (four horizontal monitor pixels per logical pixel, rows 24..215)
and writes PNG/PPM evidence at that native game resolution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zipfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAME_WIDTH = 639
MAME_HEIGHT = 239
ACTIVE_WIDTH = 160
ACTIVE_HEIGHT = 192
ACTIVE_Y0 = 24
MAME_BYTES = MAME_WIDTH * MAME_HEIGHT * 4

KEYS = {
    'UP': (':row3', 'UP'),
    'DOWN': (':row3', 'DOWN'),
    'LEFT': (':row3', 'LEFT'),
    'RIGHT': (':row3', 'RIGHT'),
    'FIRE': (':row3', 'SPACE'),
    'ENTER': (':row6', 'ENTER'),
}


def _config_value(key: str) -> str:
    try:
        import configparser
        parser = configparser.ConfigParser(interpolation=None)
        if not (ROOT / 'maco.config').is_file():
            return ''
        with (ROOT / 'maco.config').open(encoding='utf-8-sig') as stream:
            parser.read_file(stream)
        for section in ('windows' if os.name == 'nt' else 'common', 'common'):
            if parser.has_section(section):
                value = parser.get(section, key, fallback='').strip()
                if value:
                    return value
    except Exception:
        pass
    return ''


def _resolve(value: str) -> Path:
    path = Path(os.path.expanduser(value))
    return path if path.is_absolute() else ROOT / path


def find_mame(config=None) -> Path | None:
    candidates: list[Path] = []
    for env_name in ('MACO_MAME', 'MACONDO_MAME'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(_resolve(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('mame', '')
        if value:
            candidates.append(Path(value))
    value = _config_value('mame')
    if value:
        candidates.append(_resolve(value))
    candidates.extend([
        Path('C:/retrobat/emulators/mame/mame.exe'),
        Path('C:/Users/Incheon/Downloads/emulators/neogeo mame0289b_x64/mame.exe'),
        Path('mame.exe'), Path('mame'),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
        found = shutil.which(str(candidate))
        if found:
            return Path(found)
    return None


def _has_coco3_rom(directory: Path) -> bool:
    if (directory / 'coco3.rom').is_file():
        return True
    for archive in ('coco3.zip', 'coco.zip'):
        path = directory / archive
        if not path.is_file():
            continue
        try:
            with zipfile.ZipFile(path) as handle:
                if 'coco3.rom' in handle.namelist():
                    return True
        except (OSError, zipfile.BadZipFile):
            continue
    return False


def find_coco_rompath(config=None) -> Path | None:
    candidates: list[Path] = []
    for env_name in ('MACO_MAME_ROMPATH', 'MACO_COCO_ROMPATH',
                     'MACONDO_COCO_ROMPATH'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(_resolve(value))
    if config is not None and hasattr(config, 'path_value'):
        for key in ('coco_rompath', 'mame_rompath'):
            value = config.path_value(key, '')
            if value:
                candidates.append(Path(value))
    for key in ('coco_rompath', 'mame_rompath'):
        value = _config_value(key)
        if value:
            candidates.append(_resolve(value))
    candidates.extend([
        Path('C:/retrobat/bios'),
        Path('C:/retrobat/emulators/mame/roms'),
        Path('roms'),
    ])
    for candidate in candidates:
        if candidate.is_dir() and _has_coco3_rom(candidate):
            return candidate
    return None


def merge_coco_roms(source_dir: Path, destination_dir: Path) -> list[str]:
    """Merge split local CoCo ROM zips into a temporary coco.zip."""
    destination_dir.mkdir(parents=True, exist_ok=True)
    merged_path = destination_dir / 'coco.zip'
    sources: list[str] = []
    written: set[str] = set()
    with zipfile.ZipFile(merged_path, 'w', zipfile.ZIP_DEFLATED) as output:
        for archive in ('coco.zip', 'coco2.zip', 'coco2b.zip',
                        'coco3.zip', 'coco3p.zip'):
            path = source_dir / archive
            if not path.is_file():
                continue
            try:
                with zipfile.ZipFile(path) as input_zip:
                    for item in input_zip.infolist():
                        if item.is_dir() or item.filename in written:
                            continue
                        output.writestr(item, input_zip.read(item.filename))
                        written.add(item.filename)
                sources.append(archive)
            except (OSError, zipfile.BadZipFile):
                continue
        for loose in ('coco3.rom', 'coco3p.rom', 'bas10.rom', 'bas12.rom',
                      'bas13.rom', 'extbas11.rom', 'chargen-15ie.bin'):
            path = source_dir / loose
            if path.is_file() and loose not in written:
                output.write(path, loose)
                written.add(loose)
                sources.append(loose)
    if 'coco3.rom' not in written:
        merged_path.unlink(missing_ok=True)
        raise FileNotFoundError(
            f'No CoCo 3 ROM (coco3.rom) found in {source_dir}; expected '
            'legal coco3.zip/coco.zip BIOS archives')
    return sources


def write_png_rgb(path: Path, width: int, height: int, rgb: bytes) -> None:
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(rgb[y * stride:(y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 0xffffffff)

    path.write_bytes(
        b'\x89PNG\r\n\x1a\n'
        + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
        + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
        + chunk(b'IEND', b'')
    )


def write_ppm_rgb(path: Path, width: int, height: int, rgb: bytes) -> None:
    header = f'P6\n{width} {height}\n255\n'.encode('ascii')
    path.write_bytes(header + bytes(rgb))


def _active_pixels(raw: bytes) -> list[tuple[int, int, int]]:
    if len(raw) != MAME_BYTES:
        raise ValueError(f'Unexpected CoCo snapshot size {len(raw)} (expected {MAME_BYTES})')
    pixels: list[tuple[int, int, int]] = []
    for ly in range(ACTIVE_HEIGHT):
        row = ((ACTIVE_Y0 + ly) * MAME_WIDTH) * 4
        for lx in range(ACTIVE_WIDTH):
            offset = row + (lx * 4) * 4
            # MAME snapshot_pixels() is little-endian BGRA/XRGB: B,G,R,X.
            pixels.append((raw[offset + 2], raw[offset + 1], raw[offset]))
    return pixels


def active_raw_to_rgb(raw: bytes) -> tuple[bytes, list[tuple[int, int, int]]]:
    pixels = _active_pixels(raw)
    rgb = bytearray(len(pixels) * 3)
    for i, (red, green, blue) in enumerate(pixels):
        rgb[i * 3] = red
        rgb[i * 3 + 1] = green
        rgb[i * 3 + 2] = blue
    return bytes(rgb), pixels


def analyze_wav(wav_path: Path) -> dict:
    result = {
        'wav': str(wav_path) if wav_path else None,
        'peak': 0, 'rms': 0.0, 'nonzero': 0, 'samples': 0,
        'sample_rate': 0, 'channels': 0, 'seconds': 0.0,
        'min': 0, 'max': 0, 'transitions': 0,
    }
    if not wav_path or not wav_path.is_file():
        return result
    with wave.open(str(wav_path), 'rb') as handle:
        channels = handle.getnchannels()
        width = handle.getsampwidth()
        rate = handle.getframerate()
        frames = handle.getnframes()
        data = handle.readframes(frames)
    if width == 2:
        samples = struct.unpack('<%dh' % (len(data) // 2), data)
    elif width == 1:
        samples = tuple(byte - 0x80 for byte in data)
    else:
        samples = ()
    if samples:
        result['peak'] = max(abs(value) for value in samples)
        result['rms'] = round(math.sqrt(sum(value * value for value in samples) / len(samples)), 2)
        result['nonzero'] = sum(1 for value in samples if value)
        result['samples'] = len(samples)
        result['min'] = min(samples)
        result['max'] = max(samples)
        result['transitions'] = sum(1 for i in range(1, len(samples)) if samples[i] != samples[i - 1])
    result['sample_rate'] = rate
    result['channels'] = channels
    result['seconds'] = round(frames / rate, 3) if rate else 0.0
    return result


def _parse_window(spec) -> tuple[str, int, int]:
    if isinstance(spec, dict):
        return str(spec['name']), int(spec['start']), int(spec['end'])
    name, span = spec.split(':', 1)
    start, end = span.split('-', 1)
    return name.strip(), int(start), int(end)


def _parse_press(spec) -> tuple[str, int, int]:
    if isinstance(spec, dict):
        return str(spec['key']).upper(), int(spec['start']), int(spec['end'])
    key, span = spec.split(':', 1)
    start, end = span.split('-', 1)
    key = key.strip().upper()
    if key not in KEYS:
        raise ValueError(f'Unknown CoCo input key: {key}')
    return key, int(start), int(end)


def _lua_string(value: str) -> str:
    return json.dumps(value)


def _make_lua(presses, captures, raw_dir: Path, stop_frame: int) -> str:
    lines = [
        f'local outdir = {_lua_string(raw_dir.as_posix())}',
        'local ports = manager.machine.ioport.ports',
        'local screen_port = ports[":screen_config"]',
        'if screen_port and screen_port.fields then',
        '  local monitor = screen_port.fields["Monitor Type"]',
        '  if monitor then monitor:set_value(1) end',
        'end',
        'local fields = {}',
        'local function bind(name, portname, fieldname)',
        '  local port = ports[portname]',
        '  if port and port.fields then fields[name] = port.fields[fieldname] end',
        'end',
        'bind("UP", ":row3", "UP")',
        'bind("DOWN", ":row3", "DOWN")',
        'bind("LEFT", ":row3", "LEFT")',
        'bind("RIGHT", ":row3", "RIGHT")',
        'bind("FIRE", ":row3", "SPACE")',
        'bind("ENTER", ":row6", "ENTER")',
        'local active = {}',
        'local function apply(name, want)',
        '  local field = fields[name]',
        '  if not field then active[name] = want; return end',
        '  if want then',
        '    field:set_value(1)',
        '  elseif active[name] then',
        '    local ok = pcall(function() field:clear_value() end)',
        '    if not ok then field:set_value(0) end',
        '  end',
        '  active[name] = want',
        'end',
        'local presses = {',
    ]
    for key, start, end in presses:
        lines.append(f'  {{key={_lua_string(key)}, s={start}, e={end}}},')
    lines += ['}', 'local captures = {']
    for name, start, end in captures:
        lines.append(f'  {{name={_lua_string(name)}, s={start}, e={end}}},')
    lines += [
        '}',
        'local frame = 0',
        'local finished = false',
        'emu.register_frame_done(function()',
        '  if finished then return end',
        '  frame = frame + 1',
        '  local wanted = {}',
        '  for _, pr in ipairs(presses) do',
        '    if frame >= pr.s and frame <= pr.e then wanted[pr.key] = true end',
        '  end',
        '  for name, _ in pairs({UP=1,DOWN=1,LEFT=1,RIGHT=1,FIRE=1,ENTER=1}) do',
        '    apply(name, wanted[name] and true or false)',
        '  end',
        '  local capture = false',
        '  for _, c in ipairs(captures) do',
        '    if frame >= c.s and frame <= c.e then capture = true; break end',
        '  end',
        '  if capture then',
        '    local pix = manager.machine.video:snapshot_pixels()',
        '    for _, c in ipairs(captures) do',
        '      if frame >= c.s and frame <= c.e then',
        '        local path = outdir .. "/" .. c.name .. "_" .. string.format("%06d", frame) .. ".raw"',
        '        local file = io.open(path, "wb")',
        '        if file then file:write(pix); file:close() end',
        '      end',
        '    end',
        '  end',
        f'  if frame >= {stop_frame} then finished = true; manager.machine:exit() end',
        'end)',
        '',
    ]
    return '\n'.join(lines)


def _focus_region(focus) -> tuple[int, int, int, int]:
    if focus is None:
        return 0, 0, ACTIVE_WIDTH, ACTIVE_HEIGHT
    if isinstance(focus, dict):
        if 'region' in focus:
            x0, y0, x1, y1 = focus['region']
        else:
            x0, y0, x1, y1 = focus['x0'], focus['y0'], focus['x1'], focus['y1']
        return int(x0), int(y0), int(x1), int(y1)
    if isinstance(focus, (list, tuple)) and len(focus) == 4:
        return tuple(int(v) for v in focus)
    raise ValueError(f'Invalid focus region: {focus!r}')


def run_scenario(cart: Path, out_dir: Path, seconds: float = 4.0, presses=(),
                 captures=(), wav: bool = False, focus=None, mame: Path | None = None,
                 rompath: Path | None = None, save_candidates: bool = False) -> dict:
    """Run one CoCo 3 scenario in MAME and extract selected frames/audio."""
    cart = Path(cart).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = Path(mame).resolve() if mame else find_mame()
    if not mame or not mame.is_file():
        raise FileNotFoundError('Standalone MAME executable not found (set MACO_MAME or maco.config mame)')
    rompath = Path(rompath).resolve() if rompath else find_coco_rompath()
    if not rompath or not rompath.is_dir():
        raise FileNotFoundError(
            'CoCo 3 BIOS directory not found (set MACO_MAME_ROMPATH or maco.config '
            'coco_rompath); expected legal coco3.zip/coco.zip archives')

    press_list = [_parse_press(p) for p in presses]
    capture_list = [_parse_window(c) for c in captures]
    focus_map = focus or {}
    if isinstance(focus_map, (list, tuple)) and len(focus_map) == 4:
        focus_map = {name: focus_map for name, _, _ in capture_list}

    stop_frame = max(1, int(round(seconds * 60)))
    for _, _, end in list(press_list) + list(capture_list):
        stop_frame = max(stop_frame, int(end) + 2)
    mame_seconds = max(seconds, stop_frame / 60.0 + 0.5)

    build_root = ROOT / 'build'
    temp_parent = str(build_root) if build_root.is_dir() else None
    with tempfile.TemporaryDirectory(prefix='maco-coco-mame-', dir=temp_parent) as temporary:
        temp = Path(temporary)
        raw_dir = temp / 'raw'
        raw_dir.mkdir()
        cfg_dir = temp / 'cfg'
        snap_dir = temp / 'snap'
        cfg_dir.mkdir()
        snap_dir.mkdir()
        merged_dir = temp / 'roms'
        bios_sources = merge_coco_roms(rompath, merged_dir)
        lua_path = temp / 'scenario.lua'
        lua_path.write_text(
            _make_lua(press_list, capture_list, raw_dir, stop_frame),
            encoding='ascii',
        )
        wav_tmp = temp / 'audio.wav' if wav else None
        command = [
            str(mame), 'coco3', '-rompath', str(merged_dir),
            '-cart', str(cart), '-ramsize', '512K',
            '-cfg_directory', str(cfg_dir), '-snapshot_directory', str(snap_dir),
            '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
            '-seconds_to_run', str(mame_seconds),
            '-autoboot_script', str(lua_path),
        ]
        if wav_tmp is not None:
            command += ['-wavwrite', str(wav_tmp)]
        result = subprocess.run(
            command, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=max(60, int(mame_seconds * 20) + 30),
        )
        if result.returncode != 0:
            raise RuntimeError('MAME failed for CoCo scenario:\n' + result.stdout[-4000:])

        summary = {
            'cart': str(cart), 'cart_bytes': cart.stat().st_size,
            'seconds': seconds, 'mame': str(mame), 'rompath': str(rompath),
            'bios_sources': bios_sources,
            'width': ACTIVE_WIDTH, 'height': ACTIVE_HEIGHT,
            'native_width': MAME_WIDTH, 'native_height': MAME_HEIGHT,
            'active_crop': [0, ACTIVE_Y0, ACTIVE_WIDTH, ACTIVE_HEIGHT],
            'captures': {}, 'wav': None,
        }
        for name, start, end in capture_list:
            files = sorted(raw_dir.glob(f'{name}_*.raw'))
            if not files:
                raise RuntimeError(f'No frames captured for {name} ({start}-{end})')
            region = _focus_region(focus_map.get(name))
            x0, y0, x1, y1 = region
            best = None
            stats_list = []
            for path in files:
                raw = path.read_bytes()
                if len(raw) != MAME_BYTES:
                    continue
                pixels = _active_pixels(raw)
                focus_white = 0
                active_white = 0
                for ly in range(ACTIVE_HEIGHT):
                    base = ly * ACTIVE_WIDTH
                    for lx in range(ACTIVE_WIDTH):
                        if pixels[base + lx] == (255, 255, 255):
                            active_white += 1
                            if x0 <= lx < x1 and y0 <= ly < y1:
                                focus_white += 1
                frame_no = int(path.stem.rsplit('_', 1)[1])
                score = (focus_white, active_white)
                stats_list.append((score, frame_no, path))
                if best is None or score > best[0]:
                    best = (score, frame_no, path)
            if best is None:
                raise RuntimeError(f'No valid 639x239 CoCo snapshot captured for {name}')
            score, frame_no, best_path = best
            raw = best_path.read_bytes()
            rgb, pixels = active_raw_to_rgb(raw)
            png_path = out_dir / f'{name}.png'
            ppm_path = out_dir / f'{name}.ppm'
            write_png_rgb(png_path, ACTIVE_WIDTH, ACTIVE_HEIGHT, rgb)
            write_ppm_rgb(ppm_path, ACTIVE_WIDTH, ACTIVE_HEIGHT, rgb)
            if save_candidates:
                candidate_dir = out_dir / f'{name}_candidates'
                candidate_dir.mkdir(exist_ok=True)
                for _, frame_item, path_item in sorted(stats_list):
                    frame_rgb, _ = active_raw_to_rgb(path_item.read_bytes())
                    write_png_rgb(candidate_dir / f'{frame_item:06d}.png',
                                  ACTIVE_WIDTH, ACTIVE_HEIGHT, frame_rgb)
            colors = len(set(pixels))
            nonblack = sum(1 for pixel in pixels if pixel != (0, 0, 0))
            info = {
                'width': ACTIVE_WIDTH, 'height': ACTIVE_HEIGHT,
                'colors': colors, 'nonblack': nonblack,
                'frame': frame_no,
                'candidate_frames': len(stats_list),
                'focus_region': [x0, y0, x1, y1],
                'focus_white': score[0],
                'active_white': score[1],
                'png': str(png_path), 'ppm': str(ppm_path),
                'raw_sha256': hashlib.sha256(raw).hexdigest(),
            }
            summary['captures'][name] = info
        if wav_tmp is not None:
            final_wav = out_dir / 'audio.wav'
            shutil.copyfile(wav_tmp, final_wav)
            summary['wav'] = analyze_wav(final_wav)
        summary['mame_output'] = result.stdout.strip()[-2000:]
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cart', type=Path, help='32 KiB CoCo 3 .ccc cartridge')
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'build' / 'coco_run')
    parser.add_argument('--seconds', type=float, default=4.0)
    parser.add_argument('--press', action='append', default=[], help='KEY:start-end (MAME frames)')
    parser.add_argument('--capture', action='append', default=[], help='NAME:start-end capture window')
    parser.add_argument('--wav', action='store_true', help='record PIA1 DAC output to audio.wav')
    parser.add_argument('--mame', type=Path)
    parser.add_argument('--rompath', type=Path)
    parser.add_argument('--save-candidates', action='store_true')
    args = parser.parse_args()
    summary = run_scenario(
        args.cart, args.out_dir, args.seconds, args.press, args.capture,
        args.wav, mame=args.mame, rompath=args.rompath,
        save_candidates=args.save_candidates,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
