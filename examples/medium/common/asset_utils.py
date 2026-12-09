# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Small, dependency-free helpers shared by the medium example asset builders.

Everything generated here is original: pixel patterns are defined in the
per-game make_assets.py files and audio is rendered from original .m8t tone
lists.  No third-party sprites, tiles or samples are used.
"""
from __future__ import annotations

import json
import math
import struct
import wave
import zlib
from pathlib import Path

MAGENTA = (255, 0, 255)


def bmp(path: Path, rows, colors):
    """Write a 24-bit BMP.  ' ' is always the magenta transparency colour."""
    width, height = len(rows[0]), len(rows)
    stride = (width * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(rows):
        for ch in row:
            r, g, b = colors.get(ch, MAGENTA) if ch != ' ' else MAGENTA
            pixels.extend((b, g, r))
        pixels.extend(b'\0' * (stride - width * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, width, height, 1, 24, 0,
                          len(pixels), 2835, 2835, 0, 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + pixels)


def png(path: Path, rows):
    """Write an RGBA PNG.  Each cell is an (r, g, b, a) tuple or None."""
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for pixel in row:
            raw.extend((0, 0, 0, 0) if pixel is None else pixel)

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack(
            '>I', zlib.crc32(kind + data) & 0xffffffff)

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(raw), 9)) +
                     chunk(b'IEND', b''))


def _tile_rows(pattern, colors, scale=1):
    rows = []
    for y, line in enumerate(pattern):
        row = []
        for ch in line:
            color = colors.get(ch) if ch != '.' else None
            if color is None:
                row.extend([None] * scale)
            else:
                row.extend([color + (255,)] * scale)
        rows.append(row)
    return rows


def tile_sheet(path: Path, tiles, colors, scale=1):
    """Compose a horizontal 16x16 tile sheet (or scaled for parallax strips)."""
    size = 16 * scale
    rows = [[] for _ in range(size)]
    for pattern in tiles:
        tile = _tile_rows(pattern, colors, scale)
        for y in range(size):
            rows[y].extend(tile[y])
    png(path, rows)


def tileset_json(path: Path, name: str, image: str, tile_count: int,
                 solid_ids=(), scale=1):
    size = 16 * scale
    data = {
        'type': 'tileset', 'name': name, 'tilewidth': size, 'tileheight': size,
        'columns': tile_count, 'tilecount': tile_count, 'image': image,
        'imagewidth': size * tile_count, 'imageheight': size,
        'tiles': [
            {'id': i, 'properties': [{'name': 'solid', 'type': 'bool',
                                      'value': i in solid_ids}]}
            for i in range(tile_count)
        ],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + '\n', encoding='ascii')


def tiled_map(path: Path, data, tsj_name: str, width=40, height=15,
              layer_name='Level'):
    """Write a one-layer 40x15 Tiled map accepted by the native exporters."""
    assert len(data) == width * height, (path, len(data))
    doc = {
        'type': 'map', 'version': '1.10', 'tiledversion': '1.10',
        'orientation': 'orthogonal', 'renderorder': 'right-down',
        'width': width, 'height': height, 'tilewidth': 16, 'tileheight': 16,
        'infinite': False,
        'tilesets': [{'firstgid': 1, 'source': tsj_name}],
        'layers': [{
            'type': 'tilelayer', 'name': layer_name, 'width': width,
            'height': height, 'x': 0, 'y': 0, 'opacity': 1, 'visible': True,
            'data': data,
        }],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')


def tones(path: Path, notes, comment: str):
    """Write a Macondo .m8t score: one 'frequency duration_frames' per line."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f'# {comment}: frequency_hz duration_frames']
    lines += [f'{freq} {frames}' for freq, frames in notes]
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


def render_wav(source: Path, output: Path | None = None, rate=16000):
    """Render an original .m8t score to the 16 kHz PCM WAV used by PCM ports."""
    output = Path(output) if output else Path(source).with_suffix('.wav')
    samples = []
    phase = 0.0
    for line in Path(source).read_text(encoding='ascii').splitlines():
        line = line.split('#', 1)[0].strip()
        if not line:
            continue
        frequency, frames = map(int, line.split())
        if frequency < 0 or frequency > 4000 or not 1 <= frames <= 255:
            raise ValueError(f'Invalid tone: {source}: {line}')
        count = round(frames * rate / 60)
        attack = min(count // 2, max(1, rate // 250))
        release = min(count // 2, max(1, rate // 140))
        is_sfx = frames <= 6
        for n in range(count):
            fade_in = min(1.0, n / attack)
            fade_out = min(1.0, (count - 1 - n) / release)
            # Short SFX decay snappily; musical notes hold with gentle articulation.
            decay = (1.0 - 0.55 * (n / max(1, count))) if is_sfx else (1.0 - 0.20 * (n / max(1, count)))
            envelope = min(fade_in, fade_out) * decay
            if frequency:
                # Warm retro square-ish pulse blend (odd harmonics 1, 3, 5).
                value = (
                    math.sin(phase)
                    + math.sin(phase * 3.0) * 0.34
                    + math.sin(phase * 5.0) * 0.16
                )
            else:
                value = 0.0
            samples.append(max(-32767, min(32767, round(value * 5200 * envelope))))
            phase = (phase + frequency * 2 * math.pi / rate) % (2 * math.pi)
    output.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output), 'wb') as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(rate)
        sound.writeframes(struct.pack('<' + 'h' * len(samples), *samples))
    return output


def blank_map(width=40, height=15, fill=0):
    return [fill] * (width * height)


def put(data, x, y, tile, width=40):
    if 0 <= x < width and 0 <= y < len(data) // width:
        data[y * width + x] = tile


def rect(data, x, y, w, h, tile, width=40):
    for yy in range(y, y + h):
        for xx in range(x, x + w):
            put(data, xx, yy, tile, width)


def script_map_calls(data, solids, function_name: str, start_x=0):
    """Generate Maco map_set/map_set_solid calls for the desktop script map.

    The most common cell becomes the map_create() fill tile, so large uniform
    areas (sky, HUD band, grass) cost one instruction instead of one call per
    cell.  This keeps top-down maps inside the 8K P-code budget.
    """
    from collections import Counter
    fill = Counter(data).most_common(1)[0][0]
    lines = [f'FUNCTION {function_name}() {{', f'    map_create(40, 15, {fill});']
    for y in range(15):
        for x in range(40):
            tile = data[y * 40 + x]
            if tile and tile != fill:
                lines.append(f'    map_set({x}, {y}, {tile});')
            if (x, y) in solids:
                lines.append(f'    map_set_solid({x}, {y}, 1);')
    lines.append('    map_enable();')
    lines.append('}')
    return lines
