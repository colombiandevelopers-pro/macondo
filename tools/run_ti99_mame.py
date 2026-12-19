#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a native banked TI-99/4A Macondo cartridge in standalone MAME.

The external MAME executable and user-supplied TI-99 console ROMs
(``ti99_4a.zip``) are referenced by path only and never copied into the repo.
The builder emits a 16 KiB paged cartridge (two 8 KiB banks); this runner wraps
it in a temporary ``.rpk`` with PCB type ``paged``, enables the console 32 KiB
RAM upgrade option in a temporary MAME config, boots the cartridge through the
TI-99 title menu (Enter, then 2), injects game keys, captures active 256x192
VDP frames via MAME's Lua ``snapshot_pixels()`` API and records the SN94624
audio stream with ``-wavwrite``.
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
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_astrocade_mame import (analyze_wav, find_mame,  # noqa: E402
                                write_png_rgb, write_ppm_rgb)

ROOT = Path(__file__).resolve().parent.parent

MAME_WIDTH = 280
MAME_HEIGHT = 216
ACTIVE_X0 = 12
ACTIVE_Y0 = 12
ACTIVE_X1 = 268
ACTIVE_Y1 = 204
ACTIVE_W = 256
ACTIVE_H = 192
WHITE_RGB = (255, 255, 255)

# TI-99 keyboard matrix coordinates (MAME ioport :COLx field masks).
KEYS = {
    'ENTER': (':COL0', 0x04),
    'START': (':COL0', 0x04),
    'LEFT': (':COL1', 0x20),    # S / cursor-left
    'RIGHT': (':COL2', 0x20),   # D / cursor-right
    'UP': (':COL2', 0x40),      # E / cursor-up
    'DOWN': (':COL1', 0x80),    # X / cursor-down
    'FIRE': (':COL3', 0x20),    # F / joystick fire
    'B': (':COL3', 0x20),
    'A': (':COL3', 0x20),
    '2': (':COL1', 0x10),
}

# TI-99 title menu: Enter selects the cartridge list, then '2' starts it.
BOOT_PRESSES = (
    ('ENTER', 30, 50),
    ('2', 100, 200),
)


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


def find_ti99_rompath(config=None) -> Path | None:
    """Locate the directory containing the user-supplied TI-99 console ROMs."""
    candidates: list[Path] = []
    for env_name in ('MACO_MAME_ROMPATH', 'MACO_TI99_ROMPATH',
                     'MACONDO_TI99_ROMPATH'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(_resolve(value))
    if config is not None and hasattr(config, 'path_value'):
        for key in ('ti99_rompath', 'mame_rompath'):
            value = config.path_value(key, '')
            if value:
                candidates.append(Path(value))
    for key in ('ti99_rompath', 'mame_rompath'):
        value = _config_value(key)
        if value:
            candidates.append(_resolve(value))
    candidates.extend([
        Path('C:/retrobat/bios'),
        Path('C:/retrobat/emulators/mame/roms'),
        Path('roms'),
    ])
    for candidate in candidates:
        if candidate.is_dir() and (candidate / 'ti99_4a.zip').is_file():
            return candidate
    return None


def _write_rpk(cart: Path, temp: Path) -> Path:
    data = cart.read_bytes()
    if len(data) != 16384:
        raise ValueError(
            f'TI-99 paged cartridge must be 16 KiB (two 8 KiB banks), got {len(data)} bytes')
    bank0 = temp / 'bank0.bin'
    bank1 = temp / 'bank1.bin'
    bank0.write_bytes(data[:8192])
    bank1.write_bytes(data[8192:])
    layout = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<romset>\n'
        '  <resources>\n'
        '    <rom id="romimage" file="bank0.bin"/>\n'
        '    <rom id="romimage2" file="bank1.bin"/>\n'
        '  </resources>\n'
        '  <configuration>\n'
        '    <pcb type="paged">\n'
        '      <socket id="rom_socket" uses="romimage"/>\n'
        '      <socket id="rom2_socket" uses="romimage2"/>\n'
        '    </pcb>\n'
        '  </configuration>\n'
        '</romset>\n'
    )
    rpk = temp / 'game.rpk'
    with zipfile.ZipFile(rpk, 'w', zipfile.ZIP_STORED) as archive:
        archive.writestr('layout.xml', layout)
        archive.write(bank0, 'bank0.bin')
        archive.write(bank1, 'bank1.bin')
    return rpk


def _write_mame_cfg(cfg_dir: Path) -> None:
    cfg_dir.mkdir(parents=True, exist_ok=True)
    # The default ti99_4a MAME configuration has the optional 32 KiB console
    # RAM upgrade disabled (only scratchpad + 256 bytes?).  Enable it so the
    # Macondo cartridge's >2080..>3EFF data/BSS/stack window is writable.
    text = (
        '<?xml version="1.0"?>\n'
        '<mameconfig version="10">\n'
        '  <system name="ti99_4a">\n'
        '    <input>\n'
        '      <keyboard tag=":" enabled="1" />\n'
        '      <port tag=":datamux_16_8:RAM" type="CONFIG" mask="1" '
        'defvalue="0" value="1" />\n'
        '    </input>\n'
        '  </system>\n'
        '</mameconfig>\n'
    )
    (cfg_dir / 'ti99_4a.cfg').write_text(text, encoding='utf-8')


def _parse_window(spec) -> tuple[str, int, int]:
    if isinstance(spec, dict):
        return str(spec['name']), int(spec['start']), int(spec['end'])
    name, span = spec.split(':', 1)
    start, end = span.split('-', 1)
    return name.strip(), int(start), int(end)


def _parse_press(spec) -> tuple[str, int, int]:
    if isinstance(spec, dict):
        key = str(spec['key']).upper()
        start, end = int(spec['start']), int(spec['end'])
    else:
        key, span = spec.split(':', 1)
        start, end = (int(v) for v in span.split('-', 1))
        key = key.strip().upper()
    if key not in KEYS:
        raise ValueError(f'Unknown TI-99 input key: {key}')
    return key, start, end


def _lua_string(value: str) -> str:
    return json.dumps(value)


def _make_lua(presses, captures, raw_dir: Path) -> str:
    groups = {}
    for key, start, end in list(BOOT_PRESSES) + list(presses):
        port, mask = KEYS[key]
        gid = f'{port}:{mask}'
        group = groups.setdefault(gid, {'port': port, 'mask': mask, 'intervals': []})
        group['intervals'].append((start, end))
    lines = [
        f'local outdir = {_lua_string(raw_dir.as_posix())}',
        'local ports = manager.machine.ioport.ports',
        'local groups = {',
    ]
    for gid in sorted(groups):
        group = groups[gid]
        intervals = ','.join(f'{{{s},{e}}}' for s, e in group['intervals'])
        lines.append(
            f'  {{id={_lua_string(gid)}, port={_lua_string(group["port"])}, '
            f'mask={group["mask"]}, intervals={{{intervals}}}}},')
    lines += [
        '}',
        'local fields = {}',
        'for gi, g in ipairs(groups) do',
        '  fields[gi] = {}',
        '  local port = ports[g.port]',
        '  if port then',
        '    for i = 0, 255 do',
        '      local field = port:field(i)',
        '      if field and field.mask == g.mask then',
        '        fields[gi][#fields[gi] + 1] = field',
        '      end',
        '    end',
        '  end',
        'end',
        'local function setgroup(gi, value)',
        '  for _, field in ipairs(fields[gi]) do field:set_value(value) end',
        'end',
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
        '  for gi, g in ipairs(groups) do',
        '    local active = false',
        '    for _, iv in ipairs(g.intervals) do',
        '      if frame >= iv[1] and frame <= iv[2] then active = true end',
        '    end',
        '    local want = active and 1 or 0',
        '    if state[gi] ~= want then',
        '      state[gi] = want',
        '      setgroup(gi, want)',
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


def _crop_to_rgb(raw: bytes) -> bytes:
    count = MAME_WIDTH * MAME_HEIGHT
    vals = struct.unpack('<%dI' % count, raw[:count * 4])
    rgb = bytearray(ACTIVE_W * ACTIVE_H * 3)
    pos = 0
    for y in range(ACTIVE_H):
        base = (ACTIVE_Y0 + y) * MAME_WIDTH + ACTIVE_X0
        for x in range(ACTIVE_W):
            value = vals[base + x]
            rgb[pos] = (value >> 16) & 0xFF
            rgb[pos + 1] = (value >> 8) & 0xFF
            rgb[pos + 2] = value & 0xFF
            pos += 3
    return bytes(rgb)


def _focus_region(focus):
    if focus is None:
        return 0, 0, ACTIVE_W, ACTIVE_H
    if isinstance(focus, dict):
        if 'region' in focus:
            x0, y0, x1, y1 = focus['region']
        else:
            x0, y0, x1, y1 = focus['x0'], focus['y0'], focus['x1'], focus['y1']
        return int(x0), int(y0), int(x1), int(y1)
    if isinstance(focus, (list, tuple)) and len(focus) == 4:
        return tuple(int(v) for v in focus)
    raise ValueError(f'Invalid focus region: {focus!r}')


def _frame_stats(raw: bytes, focus_region) -> dict:
    count = MAME_WIDTH * MAME_HEIGHT
    vals = struct.unpack('<%dI' % count, raw[:count * 4])
    x0, y0, x1, y1 = focus_region
    nonblack = 0
    white = 0
    focus_nonblack = 0
    focus_white = 0
    colors = set()
    for y in range(ACTIVE_H):
        row_base = (ACTIVE_Y0 + y) * MAME_WIDTH + ACTIVE_X0
        in_y = y0 <= y < y1
        for x in range(ACTIVE_W):
            value = vals[row_base + x] & 0x00FFFFFF
            colors.add(value)
            is_nonblack = value != 0
            is_white = ((value >> 16) & 0xFF, (value >> 8) & 0xFF, value & 0xFF) == WHITE_RGB
            if is_nonblack:
                nonblack += 1
            if is_white:
                white += 1
            if in_y and x0 <= x < x1:
                if is_nonblack:
                    focus_nonblack += 1
                if is_white:
                    focus_white += 1
    return {
        'width': ACTIVE_W, 'height': ACTIVE_H,
        'colors': len(colors), 'nonblack': nonblack, 'white': white,
        'focus_region': [x0, y0, x1, y1],
        'focus_nonblack': focus_nonblack, 'focus_white': focus_white,
    }


def run_scenario(cart: Path, out_dir: Path, seconds: float = 8.0, presses=(),
                 captures=(), wav: bool = False, focus=None,
                 mame: Path | None = None, rompath: Path | None = None,
                 save_candidates: bool = False) -> dict:
    """Run one native TI-99 scenario in MAME and extract active-screen frames."""
    cart = Path(cart).resolve()
    out_dir = Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    mame = Path(mame).resolve() if mame else find_mame()
    if not mame or not mame.is_file():
        raise FileNotFoundError(
            'Standalone MAME executable not found (set MACO_MAME or maco.config mame)')
    rompath = Path(rompath).resolve() if rompath else find_ti99_rompath()
    if not rompath or not rompath.is_dir():
        raise FileNotFoundError(
            'TI-99 console ROMs not found (set MACO_TI99_ROMPATH/MACO_MAME_ROMPATH); '
            'expected ti99_4a.zip in the MAME ROM path')

    press_list = [_parse_press(p) for p in presses]
    capture_list = [_parse_window(c) for c in captures]
    focus_map = focus or {}
    if isinstance(focus_map, (list, tuple)) and len(focus_map) == 4:
        focus_map = {name: focus_map for name, _, _ in capture_list}

    build_root = ROOT / 'build'
    temp_parent = str(build_root) if build_root.is_dir() else None
    with tempfile.TemporaryDirectory(prefix='maco-ti99-mame-', dir=temp_parent) as temporary:
        temp = Path(temporary)
        raw_dir = temp / 'raw'
        raw_dir.mkdir()
        cfg_dir = temp / 'cfg'
        snap_dir = temp / 'snap'
        nvram_dir = temp / 'nvram'
        cfg_dir.mkdir()
        snap_dir.mkdir()
        nvram_dir.mkdir()
        rpk = _write_rpk(cart, temp)
        _write_mame_cfg(cfg_dir)
        lua_path = temp / 'scenario.lua'
        lua_path.write_text(_make_lua(press_list, capture_list, raw_dir), encoding='ascii')
        wav_tmp = temp / 'audio.wav'
        command = [
            str(mame), 'ti99_4a', '-rompath', str(rompath),
            '-cartridge', str(rpk),
            '-cfg_directory', str(cfg_dir),
            '-snapshot_directory', str(snap_dir),
            '-nvram_directory', str(nvram_dir),
            '-video', 'none', '-sound', 'none', '-skip_gameinfo', '-nothrottle',
            '-seconds_to_run', str(seconds),
            '-autoboot_script', str(lua_path),
        ]
        if wav:
            command += ['-wavwrite', str(wav_tmp)]
        result = subprocess.run(
            command, cwd=temp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=max(60, int(seconds * 20) + 30))
        if result.returncode != 0:
            raise RuntimeError('MAME failed for TI-99 scenario:\n' + result.stdout[-4000:])

        summary = {
            'cart': str(cart), 'cart_bytes': cart.stat().st_size,
            'seconds': seconds, 'mame': str(mame), 'rompath': str(rompath),
            'width': ACTIVE_W, 'height': ACTIVE_H,
            'crop': [ACTIVE_X0, ACTIVE_Y0, ACTIVE_X1, ACTIVE_Y1],
            'captures': {}, 'wav': None,
        }
        for name, start, end in capture_list:
            files = sorted(raw_dir.glob(f'{name}_*.raw'))
            if not files:
                raise RuntimeError(f'No frames captured for {name} ({start}-{end})')
            region = _focus_region(focus_map.get(name))
            best = None
            candidates = []
            for path in files:
                raw = path.read_bytes()
                if len(raw) != MAME_WIDTH * MAME_HEIGHT * 4:
                    continue
                frame_no = int(path.stem.rsplit('_', 1)[1])
                stats = _frame_stats(raw, region)
                # A completed frame maximizes nonblack pixels; on ties pick
                # the latest frame in the window (settled, post-fade).
                score = (stats['nonblack'], frame_no)
                candidates.append((score, frame_no, path, stats))
                if best is None or score > best[0]:
                    best = (score, frame_no, path, stats)
            if best is None:
                raise RuntimeError(f'No valid 280x216 ARGB frame captured for {name}')
            score, frame_no, best_path, stats = best
            raw = best_path.read_bytes()
            rgb = _crop_to_rgb(raw)
            png_path = out_dir / f'{name}.png'
            ppm_path = out_dir / f'{name}.ppm'
            write_png_rgb(png_path, ACTIVE_W, ACTIVE_H, rgb)
            write_ppm_rgb(ppm_path, ACTIVE_W, ACTIVE_H, rgb)
            if save_candidates:
                cand_dir = out_dir / f'{name}_candidates'
                cand_dir.mkdir(exist_ok=True)
                for _, frame_item, path_item, _ in sorted(candidates):
                    frame_rgb = _crop_to_rgb(path_item.read_bytes())
                    write_png_rgb(cand_dir / f'{frame_item:06d}.png',
                                  ACTIVE_W, ACTIVE_H, frame_rgb)
            info = dict(stats)
            info.update({
                'frame': frame_no,
                'candidate_frames': len(candidates),
                'png': str(png_path),
                'ppm': str(ppm_path),
                'raw_sha256': hashlib.sha256(raw).hexdigest(),
            })
            summary['captures'][name] = info
        if wav:
            final_wav = out_dir / 'audio.wav'
            shutil.copyfile(wav_tmp, final_wav)
            summary['wav'] = analyze_wav(final_wav)
        summary['mame_output'] = result.stdout.strip()[-2000:]
        return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cart', type=Path, help='16 KiB paged TI-99 .bin cartridge')
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'build' / 'ti99_run')
    parser.add_argument('--seconds', type=float, default=8.0)
    parser.add_argument('--press', action='append', default=[],
                        help='KEY:start-end (MAME frames; ENTER/START/RIGHT/LEFT/UP/DOWN/FIRE/B)')
    parser.add_argument('--capture', action='append', default=[],
                        help='NAME:start-end capture window')
    parser.add_argument('--wav', action='store_true', help='record SN94624 output to audio.wav')
    parser.add_argument('--focus', action='append', default=[],
                        help='CAPTURE:x0,y0,x1,y1 focus region in active 256x192 coordinates')
    parser.add_argument('--mame', type=Path)
    parser.add_argument('--rompath', type=Path)
    parser.add_argument('--save-candidates', action='store_true')
    args = parser.parse_args()
    focus = None
    if args.focus:
        focus = {}
        for spec in args.focus:
            name, coords = spec.split(':', 1)
            focus[name.strip()] = tuple(int(v) for v in coords.split(','))
    summary = run_scenario(
        args.cart, args.out_dir, args.seconds, args.press, args.capture,
        args.wav, focus, args.mame, args.rompath, args.save_candidates)
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
