#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native Casio Loopy Macondo cartridge in standalone MAME.

The external MAME installation and the user-supplied Loopy BIOS are referenced
by path only; no emulator, BIOS or copyrighted firmware is copied into the
repository.  The cartridge is a 2 MiB native AOT image built by
``build_phase5_ports.py`` for MAME's raw ``casloopy`` slot (16-bit word
byte-swapped on disk).

MAME's ``casloopy`` driver has a 256x224 VDP raster display and no
emulated sound (``MACHINE_NO_SOUND``), so this runner captures real video
frames through the Lua ioport/video APIs but only reports that audio is not
exposed by the driver.  Input is injected through the live gamepad registers
(:CONTROLLER_0 Start/A/B/C and :CONTROLLER_1 D-pad).  The cleanest frame of
each capture window is selected by white-pixel count.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LOOPY_WIDTH = 256
LOOPY_HEIGHT = 224
WHITE_ARGB = 0xFFFFFFFF

KEYS = {
    'UP': (':CONTROLLER_1', 1),
    'DOWN': (':CONTROLLER_1', 2),
    'LEFT': (':CONTROLLER_1', 4),
    'RIGHT': (':CONTROLLER_1', 8),
    'FIRE': (':CONTROLLER_0', 256),   # button A
    'B': (':CONTROLLER_0', 2048),     # button B
    'C': (':CONTROLLER_0', 1024),     # button C
    'ENTER': (':CONTROLLER_0', 2),    # Start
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


def find_loopy_rompath(config=None) -> Path | None:
    candidates: list[Path] = []
    for env_name in ('MACO_MAME_ROMPATH', 'MACO_LOOPY_ROMPATH',
                     'MACONDO_LOOPY_ROMPATH'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(_resolve(value))
    if config is not None and hasattr(config, 'path_value'):
        for key in ('loopy_rompath', 'astrocade_rompath'):
            value = config.path_value(key, '')
            if value:
                candidates.append(Path(value))
    for key in ('loopy_rompath', 'astrocade_rompath'):
        value = _config_value(key)
        if value:
            candidates.append(_resolve(value))
    candidates.extend([
        Path('C:/retrobat/bios'),
        Path('C:/retrobat/emulators/mame/roms'),
        Path('roms'),
    ])
    for candidate in candidates:
        if candidate.is_dir() and (candidate / 'casloopy.zip').is_file():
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
    path.write_bytes(f'P6\n{width} {height}\n255\n'.encode('ascii') + bytes(rgb))


def argb_to_rgb(raw: bytes, width: int = LOOPY_WIDTH, height: int = LOOPY_HEIGHT) -> tuple[bytes, tuple[int, ...]]:
    count = width * height
    vals = struct.unpack('<%dI' % count, raw[:count * 4])
    rgb = bytearray(count * 3)
    for i, value in enumerate(vals):
        rgb[i * 3] = (value >> 16) & 0xFF
        rgb[i * 3 + 1] = (value >> 8) & 0xFF
        rgb[i * 3 + 2] = value & 0xFF
    return bytes(rgb), vals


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
        raise ValueError(f'Unknown Loopy input key: {key}')
    return key, int(start), int(end)


def _lua_string(value: str) -> str:
    return json.dumps(value)


def _make_lua(presses, captures, raw_dir: Path) -> str:
    lines = [
        f'local outdir = {_lua_string(raw_dir.as_posix())}',
        'local ports = manager.machine.ioport.ports',
        'local fields = {}',
        'local function bind(name, portname, index)',
        '  local port = ports[portname]',
        '  local field = port and port:field(index) or nil',
        '  fields[name] = field',
        'end',
        'bind("UP", ":CONTROLLER_1", 1)',
        'bind("DOWN", ":CONTROLLER_1", 2)',
        'bind("LEFT", ":CONTROLLER_1", 4)',
        'bind("RIGHT", ":CONTROLLER_1", 8)',
        'bind("FIRE", ":CONTROLLER_0", 256)',
        'bind("B", ":CONTROLLER_0", 2048)',
        'bind("C", ":CONTROLLER_0", 1024)',
        'bind("ENTER", ":CONTROLLER_0", 2)',
        'local function setkey(name, value)',
        '  local field = fields[name]',
        '  if field then field:set_value(value) end',
        'end',
        'local presses = {',
    ]
    for key, start, end in presses:
        lines.append(f'  {{key={_lua_string(key)}, s={start}, e={end}}},')
    lines += [
        '}',
        'local press_map = {}',
        'for _, pr in ipairs(presses) do',
        '  press_map[pr.key] = press_map[pr.key] or {}',
        '  table.insert(press_map[pr.key], pr)',
        'end',
        'local captures = {',
    ]
    for name, start, end in captures:
        lines.append(f'  {{name={_lua_string(name)}, s={start}, e={end}}},')
    lines += [
        '}',
        'local state = {}',
        'local frame = 0',
        'emu.register_frame_done(function()',
        '  frame = frame + 1',
        '  for key, list in pairs(press_map) do',
        '    local want = 0',
        '    for _, pr in ipairs(list) do',
        '      if frame >= pr.s and frame <= pr.e then want = 1; break end',
        '    end',
        '    if state[key] ~= want then',
        '      state[key] = want',
        '      setkey(key, want)',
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


def _focus_region(focus):
    if focus is None:
        return 0, 0, LOOPY_WIDTH, LOOPY_HEIGHT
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
                 captures=(), focus=None, mame: Path | None = None,
                 rompath: Path | None = None, save_candidates: bool = False) -> dict:
    """Run one Loopy scenario in MAME and save selected 256x224 PNG/PPM frames."""
    cart = Path(cart).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = Path(mame).resolve() if mame else find_mame()
    if not mame or not mame.is_file():
        raise FileNotFoundError('Standalone MAME executable not found (set MACO_MAME or maco.config mame)')
    rompath = Path(rompath).resolve() if rompath else find_loopy_rompath()
    if not rompath or not rompath.is_dir():
        raise FileNotFoundError('Casio Loopy BIOS directory not found (set MACO_MAME_ROMPATH); expected casloopy.zip')

    press_list = [_parse_press(p) for p in presses]
    capture_list = [_parse_window(c) for c in captures]
    focus_map = focus or {}
    if isinstance(focus_map, (list, tuple)) and len(focus_map) == 4:
        focus_map = {name: focus_map for name, _, _ in capture_list}

    build_root = ROOT / 'build'
    temp_parent = str(build_root) if build_root.is_dir() else None
    with tempfile.TemporaryDirectory(prefix='maco-loopy-mame-', dir=temp_parent) as temporary:
        temp = Path(temporary)
        raw_dir = temp / 'raw'
        raw_dir.mkdir()
        cfg_dir = temp / 'cfg'
        snap_dir = temp / 'snap'
        cfg_dir.mkdir()
        snap_dir.mkdir()
        lua_path = temp / 'scenario.lua'
        lua_path.write_text(_make_lua(press_list, capture_list, raw_dir), encoding='ascii')
        command = [
            str(mame), 'casloopy', '-rompath', str(rompath),
            '-cart', str(cart),
            '-cfg_directory', str(cfg_dir), '-snapshot_directory', str(snap_dir),
            '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
            '-seconds_to_run', str(seconds),
            '-autoboot_script', str(lua_path),
        ]
        result = subprocess.run(command, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, timeout=max(60, int(seconds * 20) + 30))
        if result.returncode != 0:
            raise RuntimeError('MAME failed for Loopy scenario:\n' + result.stdout[-4000:])

        summary = {
            'cart': str(cart), 'cart_bytes': cart.stat().st_size,
            'seconds': seconds, 'mame': str(mame), 'rompath': str(rompath),
            'width': LOOPY_WIDTH, 'height': LOOPY_HEIGHT,
            'captures': {},
            'audio': None,
            'audio_note': 'MAME 0.280 casloopy driver declares MACHINE_NO_SOUND; no audio stream is exposed',
        }
        for name, start, end in capture_list:
            files = sorted(raw_dir.glob(f'{name}_*.raw'))
            if not files:
                raise RuntimeError(f'No frames captured for {name} ({start}-{end})')
            x0, y0, x1, y1 = _focus_region(focus_map.get(name))
            best = None
            candidates = []
            for path in files:
                raw = path.read_bytes()
                if len(raw) != LOOPY_WIDTH * LOOPY_HEIGHT * 4:
                    continue
                vals = struct.unpack('<%dI' % (LOOPY_WIDTH * LOOPY_HEIGHT), raw)
                focus_white = 0
                active_white = 0
                for y in range(LOOPY_HEIGHT):
                    base = y * LOOPY_WIDTH
                    for x in range(LOOPY_WIDTH):
                        if vals[base + x] == WHITE_ARGB:
                            active_white += 1
                            if x0 <= x < x1 and y0 <= y < y1:
                                focus_white += 1
                frame_no = int(path.stem.rsplit('_', 1)[1])
                score = (focus_white, active_white)
                candidates.append((score, frame_no, path))
                if best is None or score > best[0]:
                    best = (score, frame_no, path)
            if best is None:
                raise RuntimeError(f'No valid 256x224 ARGB frame captured for {name}')
            score, frame_no, best_path = best
            raw = best_path.read_bytes()
            rgb, _ = argb_to_rgb(raw)
            png_path = out_dir / f'{name}.png'
            ppm_path = out_dir / f'{name}.ppm'
            write_png_rgb(png_path, LOOPY_WIDTH, LOOPY_HEIGHT, rgb)
            write_ppm_rgb(ppm_path, LOOPY_WIDTH, LOOPY_HEIGHT, rgb)
            if save_candidates:
                cand_dir = out_dir / f'{name}_candidates'
                cand_dir.mkdir(exist_ok=True)
                for _, frame_item, path_item in sorted(candidates):
                    frame_rgb, _ = argb_to_rgb(path_item.read_bytes())
                    write_png_rgb(cand_dir / f'{frame_item:06d}.png',
                                  LOOPY_WIDTH, LOOPY_HEIGHT, frame_rgb)
            vals = struct.unpack('<%dI' % (LOOPY_WIDTH * LOOPY_HEIGHT), raw)
            info = {
                'width': LOOPY_WIDTH, 'height': LOOPY_HEIGHT,
                'colors': len(set(vals)),
                'nonblack': sum(1 for v in vals if (v & 0x00FFFFFF) != 0),
                'frame': frame_no,
                'candidate_frames': len(candidates),
                'focus_region': [x0, y0, x1, y1],
                'focus_white': score[0],
                'active_white': score[1],
                'png': str(png_path), 'ppm': str(ppm_path),
                'raw_sha256': hashlib.sha256(raw).hexdigest(),
            }
            summary['captures'][name] = info
        summary['mame_output'] = result.stdout.strip()[-2000:]
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cart', type=Path, help='2 MiB Loopy .bin cartridge')
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'build' / 'loopy_run')
    parser.add_argument('--seconds', type=float, default=4.0)
    parser.add_argument('--press', action='append', default=[], help='KEY:start-end (MAME frames)')
    parser.add_argument('--capture', action='append', default=[], help='NAME:start-end capture window')
    parser.add_argument('--mame', type=Path)
    parser.add_argument('--rompath', type=Path)
    parser.add_argument('--save-candidates', action='store_true')
    args = parser.parse_args()
    summary = run_scenario(args.cart, args.out_dir, args.seconds, args.press,
                           args.capture, mame=args.mame, rompath=args.rompath,
                           save_candidates=args.save_candidates)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
