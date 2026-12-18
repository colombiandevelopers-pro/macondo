#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native Bally Astrocade Macondo cartridge in standalone MAME.

The external MAME installation and the Astrocade BIOS are only referenced by
path; no emulator, BIOS or copyrighted firmware is copied into the repository.
The cartridge is a 256 KiB banked image built by ``build_phase5_ports.py`` and
requires the Blue Ram 32K expansion (``-exp blue_ram_32k``), which provides the
RAM at 0x6000-0xDFFF where the native Z80 game executes.

The runner injects keypad/joystick input through MAME's Lua ioport API, grabs
real 352x240 ARGB frames via ``video:snapshot_pixels()``, optionally records
the Bally sound-chip output with ``-wavwrite`` and selects the cleanest frame
of each capture window (highest white-pixel count in a text/HUD region) so a
torn mid-redraw frame is never chosen as evidence.  PNG/PPM/PCM/WAV files are
written to the requested output directory.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

MAME_WIDTH = 352
MAME_HEIGHT = 240
# Active 320x204 area of the 160x102 2x-scaled Astrocade display.
ACTIVE_X0, ACTIVE_Y0, ACTIVE_X1, ACTIVE_Y1 = 16, 22, 336, 226
WHITE_ARGB = 0xFFEEEEEE
PALETTE_ARGB = (0xFF000000, 0xFFEEEEEE, 0xFF609AFF, 0xFFFF4317)

KEYS = {
    'UP': (':ctrl1:joy:HANDLE', 0x01),
    'DOWN': (':ctrl1:joy:HANDLE', 0x02),
    'LEFT': (':ctrl1:joy:HANDLE', 0x04),
    'RIGHT': (':ctrl1:joy:HANDLE', 0x08),
    'FIRE': (':ctrl1:joy:HANDLE', 0x10),
    'ENTER': (':KEYPAD0', 0x20),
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
        Path('mame.exe'),
        Path('mame'),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
        found = shutil.which(str(candidate))
        if found:
            return Path(found)
    return None


def find_astrocade_rompath(config=None) -> Path | None:
    candidates: list[Path] = []
    for env_name in ('MACO_MAME_ROMPATH', 'MACO_ASTROCADE_ROMPATH',
                     'MACONDO_ASTROCADE_ROMPATH', 'MACONDO_ASTROCDE_ROM_PATH'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(_resolve(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('astrocade_rompath', '')
        if value:
            candidates.append(Path(value))
    value = _config_value('astrocade_rompath')
    if value:
        candidates.append(_resolve(value))
    candidates.extend([
        Path('C:/retrobat/bios'),
        Path('C:/retrobat/emulators/mame/roms'),
        Path('roms'),
    ])
    for candidate in candidates:
        if not candidate.is_dir():
            continue
        if (candidate / 'astrocde.zip').is_file() or (candidate / 'astro.bin').is_file():
            return candidate
    return None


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


def argb_to_rgb(raw: bytes, width: int = MAME_WIDTH, height: int = MAME_HEIGHT) -> tuple[bytes, tuple[int, ...]]:
    count = width * height
    vals = struct.unpack('<%dI' % count, raw[:count * 4])
    rgb = bytearray(count * 3)
    for i, value in enumerate(vals):
        rgb[i * 3] = (value >> 16) & 0xFF
        rgb[i * 3 + 1] = (value >> 8) & 0xFF
        rgb[i * 3 + 2] = value & 0xFF
    return bytes(rgb), vals


def image_stats(raw: bytes, width: int = MAME_WIDTH, height: int = MAME_HEIGHT) -> dict:
    _, vals = argb_to_rgb(raw, width, height)
    colors = len(set(vals))
    nonblack = sum(1 for value in vals if (value & 0x00FFFFFF) != 0)
    return {'colors': colors, 'nonblack': nonblack, 'width': width, 'height': height}


def _parse_window(spec, label: str) -> tuple[str, int, int]:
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
        raise ValueError(f'Unknown Astrocade input key: {key}')
    return key, int(start), int(end)


def _lua_string(value: str) -> str:
    return json.dumps(value)


def _make_lua(presses, captures, raw_dir: Path) -> str:
    lines = [
        f'local outdir = {_lua_string(raw_dir.as_posix())}',
        'local ports = manager.machine.ioport.ports',
        'local keydefs = {',
        '  UP={port=":ctrl1:joy:HANDLE",mask=0x01},',
        '  DOWN={port=":ctrl1:joy:HANDLE",mask=0x02},',
        '  LEFT={port=":ctrl1:joy:HANDLE",mask=0x04},',
        '  RIGHT={port=":ctrl1:joy:HANDLE",mask=0x08},',
        '  FIRE={port=":ctrl1:joy:HANDLE",mask=0x10},',
        '  ENTER={port=":KEYPAD0",mask=0x20},',
        '}',
        'local fields = {}',
        'for name, def in pairs(keydefs) do',
        '  fields[name] = {}',
        '  local port = ports[def.port]',
        '  if port then',
        '    for i = 0, 255 do',
        '      local field = port:field(i)',
        '      if field and field.mask == def.mask then fields[name][#fields[name] + 1] = field end',
        '    end',
        '  end',
        'end',
        'local function setkey(name, value)',
        '  for _, field in ipairs(fields[name] or {}) do field:set_value(value) end',
        'end',
        'local presses = {',
    ]
    for key, start, end in presses:
        lines.append(f'  {{key={_lua_string(key)}, s={start}, e={end}}},')
    lines += [
        '}',
        'local captures = {',
    ]
    for name, start, end in captures:
        lines.append(f'  {{name={_lua_string(name)}, s={start}, e={end}}},')
    lines += [
        '}',
        'local state = {}',
        'local frame = 0',
        'local finished = false',
        'emu.register_frame_done(function()',
        '  if finished then return end',
        '  frame = frame + 1',
        '  for _, pr in ipairs(presses) do',
        '    local want = (frame >= pr.s and frame <= pr.e) and 1 or 0',
        '    if state[pr.key] ~= want then',
        '      state[pr.key] = want',
        '      setkey(pr.key, want)',
        '    end',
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
        'end)',
        '',
    ]
    return '\n'.join(lines)


def analyze_wav(wav_path: Path) -> dict:
    result = {
        'wav': str(wav_path) if wav_path else None,
        'peak': 0, 'rms': 0.0, 'nonzero': 0, 'samples': 0,
        'sample_rate': 0, 'channels': 0, 'seconds': 0.0,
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
    else:
        samples = tuple(byte - 0x80 for byte in data)
    if samples:
        result['peak'] = max(abs(value) for value in samples)
        result['rms'] = round(math.sqrt(sum(value * value for value in samples) / len(samples)), 2)
        result['nonzero'] = sum(1 for value in samples if value)
        result['samples'] = len(samples)
    result['sample_rate'] = rate
    result['channels'] = channels
    result['seconds'] = round(frames / rate, 3) if rate else 0.0
    return result


def _focus_region(name: str, focus) -> tuple[int, int, int, int]:
    if focus is None:
        return ACTIVE_X0, ACTIVE_Y0, ACTIVE_X1, ACTIVE_Y1
    if isinstance(focus, dict):
        x0, y0, x1, y1 = focus['region'] if 'region' in focus else (
            focus['x0'], focus['y0'], focus['x1'], focus['y1'])
        return int(x0), int(y0), int(x1), int(y1)
    if isinstance(focus, (list, tuple)) and len(focus) == 4:
        return tuple(int(v) for v in focus)
    raise ValueError(f'Invalid focus for capture {name}: {focus!r}')


def run_scenario(cart: Path, out_dir: Path, seconds: float = 4.0, presses=(),
                 captures=(), wav: bool = False, focus=None, mame: Path | None = None,
                 rompath: Path | None = None, save_candidates: bool = False) -> dict:
    """Run one Astrocade scenario in MAME and extract selected frames/audio.

    ``presses`` and ``captures`` accept dict records or ``NAME:start-end``
    frame strings (input keys: UP/DOWN/LEFT/RIGHT/FIRE/ENTER).  ``focus`` maps
    a capture name to a raw 352x240 region (x0,y0,x1,y1) whose white-pixel
    count selects the un-torn frame from each capture window.
    """
    cart = Path(cart).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = Path(mame).resolve() if mame else find_mame()
    if not mame or not mame.is_file():
        raise FileNotFoundError('Standalone MAME executable not found (set MACO_MAME or maco.config mame)')
    rompath = Path(rompath).resolve() if rompath else find_astrocade_rompath()
    if not rompath or not rompath.is_dir():
        raise FileNotFoundError('Astrocade BIOS directory not found (set MACO_MAME_ROMPATH); expected astrocde.zip/astro.bin')

    press_list = [_parse_press(p) for p in presses]
    capture_list = [_parse_window(c, 'capture') for c in captures]
    focus_map = focus or {}
    if isinstance(focus_map, (list, tuple)) and len(focus_map) == 4:
        focus_map = {name: focus_map for name, _, _ in capture_list}

    build_root = ROOT / 'build'
    temp_parent = str(build_root) if build_root.is_dir() else None
    with tempfile.TemporaryDirectory(prefix='maco-astro-mame-', dir=temp_parent) as temporary:
        temp = Path(temporary)
        raw_dir = temp / 'raw'
        raw_dir.mkdir()
        cfg_dir = temp / 'cfg'
        snap_dir = temp / 'snap'
        cfg_dir.mkdir()
        snap_dir.mkdir()
        lua_path = temp / 'scenario.lua'
        lua_path.write_text(_make_lua(press_list, capture_list, raw_dir), encoding='ascii')
        wav_tmp = temp / 'audio.wav' if wav else None
        command = [
            str(mame), 'astrocde', '-rompath', str(rompath),
            '-exp', 'blue_ram_32k', '-cart', str(cart),
            '-cfg_directory', str(cfg_dir), '-snapshot_directory', str(snap_dir),
            '-video', 'none', '-skip_gameinfo', '-nothrottle',
            '-seconds_to_run', str(seconds),
            '-autoboot_script', str(lua_path),
        ]
        if wav_tmp is not None:
            command += ['-wavwrite', str(wav_tmp)]
        else:
            command += ['-sound', 'none']
        result = subprocess.run(command, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=max(60, int(seconds * 20) + 30))
        if result.returncode != 0:
            raise RuntimeError('MAME failed for Astrocade scenario:\n' + result.stdout[-4000:])

        summary = {
            'cart': str(cart), 'cart_bytes': cart.stat().st_size,
            'seconds': seconds, 'mame': str(mame), 'rompath': str(rompath),
            'captures': {}, 'wav': None,
        }
        for name, start, end in capture_list:
            files = sorted(raw_dir.glob(f'{name}_*.raw'))
            if not files:
                raise RuntimeError(f'No frames captured for {name} ({start}-{end})')
            region = _focus_region(name, focus_map.get(name))
            x0, y0, x1, y1 = region
            best = None
            stats_list = []
            for path in files:
                raw = path.read_bytes()
                if len(raw) != MAME_WIDTH * MAME_HEIGHT * 4:
                    continue
                vals = struct.unpack('<%dI' % (MAME_WIDTH * MAME_HEIGHT), raw)
                focus_white = 0
                total_white = 0
                active_white = 0
                for y in range(MAME_HEIGHT):
                    base = y * MAME_WIDTH
                    for x in range(MAME_WIDTH):
                        if vals[base + x] == WHITE_ARGB:
                            total_white += 1
                            if ACTIVE_X0 <= x < ACTIVE_X1 and ACTIVE_Y0 <= y < ACTIVE_Y1:
                                active_white += 1
                            if x0 <= x < x1 and y0 <= y < y1:
                                focus_white += 1
                frame_no = int(path.stem.rsplit('_', 1)[1])
                # A complete frame contains every sprite and text glyph, so
                # it maximizes the white-pixel count; torn/mid-redraw frames
                # (including frames between clearing sprites and clearing
                # text) contain strictly fewer drawn elements.
                score = (active_white, focus_white, total_white)
                stats_list.append((score, frame_no, path))
                if best is None or score > best[0]:
                    best = (score, frame_no, path)
            if best is None:
                raise RuntimeError(f'No valid 352x240 ARGB frame captured for {name}')
            score, frame_no, best_path = best
            raw = best_path.read_bytes()
            rgb, _ = argb_to_rgb(raw)
            png_path = out_dir / f'{name}.png'
            ppm_path = out_dir / f'{name}.ppm'
            write_png_rgb(png_path, MAME_WIDTH, MAME_HEIGHT, rgb)
            write_ppm_rgb(ppm_path, MAME_WIDTH, MAME_HEIGHT, rgb)
            if save_candidates:
                candidates_dir = out_dir / f'{name}_candidates'
                candidates_dir.mkdir(exist_ok=True)
                for score_item, frame_item, path_item in stats_list:
                    frame_rgb, _ = argb_to_rgb(path_item.read_bytes())
                    write_png_rgb(candidates_dir / f'{frame_item:06d}.png',
                                  MAME_WIDTH, MAME_HEIGHT, frame_rgb)
            info = image_stats(raw)
            info.update({
                'frame': frame_no,
                'candidate_frames': len(stats_list),
                'focus_region': list(region),
                'active_white': score[0],
                'focus_white': score[1],
                'total_white': score[2],
                'png': str(png_path),
                'ppm': str(ppm_path),
                'raw_sha256': __import__('hashlib').sha256(raw).hexdigest(),
            })
            summary['captures'][name] = info
        if wav_tmp is not None:
            final_wav = out_dir / 'audio.wav'
            shutil.copyfile(wav_tmp, final_wav)
            summary['wav'] = analyze_wav(final_wav)
        summary['mame_output'] = result.stdout.strip()[-2000:]
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cart', type=Path, help='256 KiB Astrocade .bin cartridge')
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'build' / 'astro_run')
    parser.add_argument('--seconds', type=float, default=4.0)
    parser.add_argument('--press', action='append', default=[], help='KEY:start-end (MAME frames)')
    parser.add_argument('--capture', action='append', default=[], help='NAME:start-end capture window')
    parser.add_argument('--wav', action='store_true', help='record Bally sound chip output to audio.wav')
    parser.add_argument('--mame', type=Path)
    parser.add_argument('--rompath', type=Path)
    parser.add_argument('--save-candidates', action='store_true')
    args = parser.parse_args()
    summary = run_scenario(args.cart, args.out_dir, args.seconds, args.press,
                           args.capture, args.wav, mame=args.mame, rompath=args.rompath,
                           save_candidates=args.save_candidates)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
