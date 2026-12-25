#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert video with audio into Macondo's portable ``macovideo`` intermediate.

The Python converter decodes any FFmpeg-supported source once and writes a
simple ``.macovideo`` file: manifest JSON, raw RGB24 frames and signed 16-bit
PCM audio.  Exporters then consume that neutral intermediate and automatically
scale it for each console profile (resolution, fps, palette size, RLE/XOR-delta
compression, audio rate and bit depth) without invoking FFmpeg again.

Formats:
* ``--format macovideo`` (default): source video -> ``.macovideo`` intermediate.
* ``--format mvid --port ps2``: source/.macovideo -> compressed MVID for the
  target console profile (used by the Macondo exporters).
* ``--format frames``: numbered BMPs + WAV for the small leaf-port assets.
"""
from __future__ import annotations

import argparse
import array
import json
import re
import struct
import subprocess
import sys
import tempfile
import wave
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from audio_decode import ffmpeg_executable

VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mov', '.mpg', '.mpeg', '.avi', '.mkv', '.webm', '.ogv'}
MPEG_EXTENSIONS = {'.mpg', '.mpeg'}
MACOVIDEO_EXTENSION = '.macovideo'
MPEG_PS_MAGIC = b'\x00\x00\x01\xba'
MACOVIDEO_MAGIC = b'MACOVID1'
MACOVIDEO_VERSION = 1
# magic, version, width, height, fps_num, fps_den, frame_count, pixel_format,
# audio_rate, audio_channels, audio_bits, audio_samples, metadata_len,
# frames_offset, audio_offset
_MACOVIDEO_HEADER = struct.Struct('<8s12IQQ')

# Canonical intermediate quality: high enough for every target profile below.
INTERMEDIATE_WIDTH = 320
INTERMEDIATE_HEIGHT = 240
INTERMEDIATE_FPS = 15
INTERMEDIATE_AUDIO_RATE = 22050
INTERMEDIATE_MAX_SECONDS = 12

# Per-target automatic scaling.  Every profile keeps the lite decoder's RAM and
# CPU cost small enough to run from a ROM or an external CD/DVD image.
PROFILES = {
    'windows':   {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'linux':     {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'macos':     {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'dreamcast': {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'ps2':       {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'psp':       {'width': 320, 'height': 240, 'fps': 12, 'colors': 128, 'audio_rate': 22050, 'audio_bits': 8,  'max_seconds': None},
    'xbox':      {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'xbox360':   {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'ps3':       {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'vita':      {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'gamecube':  {'width': 320, 'height': 240, 'fps': 12, 'colors': 128, 'audio_rate': 22050, 'audio_bits': 8,  'max_seconds': None},
    'wii':       {'width': 320, 'height': 240, 'fps': 12, 'colors': 128, 'audio_rate': 22050, 'audio_bits': 8,  'max_seconds': None},
    '3ds':       {'width': 320, 'height': 240, 'fps': 12, 'colors': 128, 'audio_rate': 22050, 'audio_bits': 8,  'max_seconds': None},
    'switch':    {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'android':   {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'portmaster':{'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    'wasm':      {'width': 320, 'height': 240, 'fps': 24, 'colors': 256, 'audio_rate': 32000, 'audio_bits': 16, 'max_seconds': None},
    # Saturn streams MVID v2 from CD-ROM via Yaul cdfs (no 1 MiB Work RAM cap).
    'saturn':    {'width': 160, 'height': 120, 'fps': 10, 'colors': 64,  'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 20, 'mvid_version': 2},
    # N64 streams straight from memory-mapped cartridge ROM (up to 64 MiB).
    'n64':       {'width': 256, 'height': 192, 'fps': 12, 'colors': 128, 'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 24, 'mvid_version': 2},
    'nds':       {'width': 256, 'height': 192, 'fps': 8,  'colors': 32,  'audio_rate': 8000,  'audio_bits': 4,  'max_seconds': 10,   'keyint': 16, 'mvid_version': 2},
    'msdos':     {'width': 320, 'height': 240, 'fps': 15, 'colors': 256, 'audio_rate': 22050, 'audio_bits': 16, 'max_seconds': None},
    'ngage':     {'width': 160, 'height': 120, 'fps': 10, 'colors': 32,  'audio_rate': 0,     'audio_bits': 0,  'max_seconds': 10,   'keyint': 20, 'mvid_version': 2},
    'pcfx':      {'width': 160, 'height': 120, 'fps': 10, 'colors': 64,  'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 20, 'mvid_version': 2},
    'gp32':      {'width': 160, 'height': 120, 'fps': 10, 'colors': 64,  'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': 10,   'keyint': 20, 'mvid_version': 2},
    'pippin':    {'width': 240, 'height': 180, 'fps': 12, 'colors': 128, 'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 24, 'mvid_version': 2},
    'fmtowns':   {'width': 240, 'height': 180, 'fps': 10, 'colors': 64,  'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 20, 'mvid_version': 2},
    '3do':       {'width': 240, 'height': 180, 'fps': 10, 'colors': 64,  'audio_rate': 16000, 'audio_bits': 4,  'max_seconds': None, 'keyint': 20, 'mvid_version': 2},
}

# Maximum video resolution each target accepts without downscaling.
# Compatible MPEG-PS sources <= max resolution are passed straight through.
CONSOLE_MAX_VIDEO_RES = {
    'windows':   (1920, 1080),
    'linux':     (1920, 1080),
    'macos':     (1920, 1080),
    'xbox360':   (1280, 720),
    'ps3':       (1280, 720),
    'switch':    (1280, 720),
    'android':   (1280, 720),
    'portmaster':(1280, 720),
    'wasm':      (1280, 720),
    'vita':      (960, 544),
    'xbox':      (640, 480),
    'gamecube':  (640, 480),
    'wii':       (640, 480),
    'ps2':       (640, 480),
    'dreamcast': (640, 480),
    'psp':       (480, 272),
    '3ds':       (400, 240),
    'ps1':       (320, 240),
    'n64':       (320, 240),
    'saturn':    (320, 240),
    'nds':       (256, 192),
    'msdos':     (320, 240),
    'ngage':     (160, 120),
    'pcfx':      (160, 120),
    'gp32':      (240, 180),
    'pippin':    (240, 180),
    'fmtowns':   (240, 180),
    '3do':       (240, 180),
}

# When transcoding an oversized non-MPEG source (e.g. 1146x480 .mp4), slow
# software-decode targets downscale so A/V stays smooth in real time.
# Compatible MPEG-PS streams <= CONSOLE_MAX_VIDEO_RES still pass through.
_SOFT_MPEG_ENCODE_CAP = {
    'dreamcast': (320, 240),
    'ps2':       (320, 240),
    'ps3':       (640, 360),
    'vita':      (480, 272),
    'msdos':     (320, 240),
}


def console_max_video_res(port: str) -> tuple[int, int]:
    """Return ``(max_w, max_h)`` that ``port`` accepts without downscaling."""
    return CONSOLE_MAX_VIDEO_RES.get(port, (320, 240))


def probe_video(source: Path) -> dict:
    """Inspect a video file with FFmpeg and return basic stream metadata."""
    source = Path(source)
    if not source.is_file():
        raise ValueError(f'Missing video source: {source}')
    ffmpeg = ffmpeg_executable()
    try:
        result = subprocess.run(
            [ffmpeg, '-hide_banner', '-i', str(source)],
            capture_output=True, text=True, errors='replace',
        )
    except FileNotFoundError as exc:
        raise ValueError(f'FFmpeg executable not found: {ffmpeg}') from exc
    info = (result.stderr or '') + '\n' + (result.stdout or '')
    width = height = 0
    fps = 24.0
    video_codec = ''
    audio_codec = ''
    audio_rate = 0
    for line in info.splitlines():
        if 'Video:' in line and not width:
            m_codec = re.search(r'Video:\s*([A-Za-z0-9_]+)', line)
            if m_codec:
                video_codec = m_codec.group(1).lower()
            m_res = re.search(r'\b(\d{2,5})x(\d{2,5})\b', line)
            if m_res:
                width, height = int(m_res.group(1)), int(m_res.group(2))
            m_fps = re.search(r'(\d+(?:\.\d+)?)\s*fps', line)
            if m_fps:
                fps = float(m_fps.group(1))
        elif 'Audio:' in line and not audio_codec:
            m_ac = re.search(r'Audio:\s*([A-Za-z0-9_]+)', line)
            if m_ac:
                audio_codec = m_ac.group(1).lower()
            m_sr = re.search(r'(\d{4,6})\s*Hz', line)
            if m_sr:
                audio_rate = int(m_sr.group(1))
    with source.open('rb') as handle:
        head = handle.read(4)
    return {
        'width': width, 'height': height, 'fps': fps,
        'video_codec': video_codec, 'audio_codec': audio_codec,
        'audio_rate': audio_rate, 'is_mpeg_ps': head == MPEG_PS_MAGIC,
    }


def _round16(value: int, *, ceil_limit: int | None = None) -> int:
    rounded = max(16, ((value + 8) // 16) * 16)
    if ceil_limit is not None:
        rounded = min(rounded, max(16, (ceil_limit // 16) * 16))
    return rounded


def prepare_mpeg1_for_port(source: Path, port: str) -> tuple[bytes, dict]:
    """Return MPEG-1/MP2 bytes tailored for ``port`` without unnecessary loss.

    - Already-compatible MPEG-PS streams whose resolution fits within the
      console's maximum resolution are passed straight through untouched.
    - Non-MPEG sources (e.g. ``.mp4``) that already fit within the console's
      maximum resolution keep their source resolution (rounded to multiples of
      16 for MPEG-1 macroblocks) instead of being downscaled to 320x240.
    - Only sources exceeding the console's resolution (or oversized sources on
      SH-4/EE software decoders) are downscaled, preserving aspect ratio.
    """
    source = Path(source)
    max_w, max_h = console_max_video_res(port)
    info = probe_video(source)
    src_w, src_h = info['width'], info['height']
    if info['is_mpeg_ps'] and src_w > 0 and src_h > 0 and src_w <= max_w and src_h <= max_h:
        data = source.read_bytes()
        return data, {
            'format': 'mpeg1-ps', 'port': port, 'passthrough': True,
            'width': src_w, 'height': src_h, 'fps': info['fps'], 'bytes': len(data),
        }
    cap_w, cap_h = (max_w, max_h)
    if (src_w > max_w or src_h > max_h) and port in _SOFT_MPEG_ENCODE_CAP:
        cap_w, cap_h = _SOFT_MPEG_ENCODE_CAP[port]
    if src_w > 0 and src_h > 0:
        if src_w <= cap_w and src_h <= cap_h:
            target_w = _round16(src_w, ceil_limit=max_w)
            target_h = _round16(src_h, ceil_limit=max_h)
        else:
            scale = min(cap_w / src_w, cap_h / src_h)
            target_w = _round16(int(round(src_w * scale)), ceil_limit=cap_w)
            target_h = _round16(int(round(src_h * scale)), ceil_limit=cap_h)
    else:
        target_w, target_h = (320, 240)
    area = target_w * target_h
    if area <= 320 * 240:
        vbr, maxr, bufs, abr, arate = '450k', '650k', '1000k', '64k', 32000
    elif area <= 480 * 272:
        vbr, maxr, bufs, abr, arate = '700k', '1000k', '1500k', '64k', 32000
    elif area <= 640 * 480:
        vbr, maxr, bufs, abr, arate = '1000k', '1400k', '2000k', '96k', 32000
    elif area <= 960 * 544:
        vbr, maxr, bufs, abr, arate = '1500k', '2100k', '3000k', '96k', 44100
    else:
        vbr, maxr, bufs, abr, arate = '2000k', '2800k', '4000k', '128k', 48000
    data, meta = encode_mpeg1(
        source, width=target_w, height=target_h, fps=int(round(info['fps'] or 24)),
        video_bitrate=vbr, maxrate=maxr, bufsize=bufs,
        audio_rate=arate, audio_bitrate=abr, max_seconds=None,
    )
    meta['port'] = port
    meta['passthrough'] = False
    meta['source_width'] = src_w
    meta['source_height'] = src_h
    return data, meta


def port_profile(port: str) -> dict:
    """Return the automatic video/audio budget for a Macondo target port."""
    return dict(PROFILES.get(port, PROFILES['windows']))


@dataclass
class Macovideo:
    """Easy-to-manipulate intermediate: RGB24 frame bytes + PCM16 audio."""
    width: int
    height: int
    fps: int
    frames: list[bytes]
    audio: bytes = b''
    audio_rate: int = 0
    audio_channels: int = 1
    audio_bits: int = 16
    metadata: dict = field(default_factory=dict)

    @property
    def frame_count(self) -> int:
        return len(self.frames)

    @property
    def frame_bytes(self) -> int:
        return self.width * self.height * 3

    @property
    def duration(self) -> float:
        return self.frame_count / self.fps if self.fps else 0.0

    def copy(self) -> 'Macovideo':
        return Macovideo(self.width, self.height, self.fps, list(self.frames),
                         bytes(self.audio), self.audio_rate, self.audio_channels,
                         self.audio_bits, dict(self.metadata))

    def save(self, path: Path) -> Path:
        path = Path(path)
        if path.suffix.lower() != MACOVIDEO_EXTENSION:
            path = path.with_suffix(MACOVIDEO_EXTENSION)
        path.parent.mkdir(parents=True, exist_ok=True)
        if self.width <= 0 or self.height <= 0 or not self.frames or self.fps <= 0:
            raise ValueError('macovideo requires positive dimensions, fps and frames')
        if any(len(frame) != self.frame_bytes for frame in self.frames):
            raise ValueError('macovideo frame size does not match dimensions')
        audio = bytes(self.audio)
        if self.audio and self.audio_bits != 16:
            raise ValueError('macovideo intermediate audio must be signed 16-bit PCM')
        metadata = json.dumps({'width': self.width, 'height': self.height,
                               'fps': self.fps, 'frames': len(self.frames),
                               'audio_rate': self.audio_rate,
                               'audio_channels': self.audio_channels,
                               'audio_bits': self.audio_bits,
                               **self.metadata}, separators=(',', ':')).encode('utf-8')
        frames_offset = _MACOVIDEO_HEADER.size + len(metadata)
        audio_offset = frames_offset + len(self.frames) * self.frame_bytes
        header = _MACOVIDEO_HEADER.pack(
            MACOVIDEO_MAGIC, MACOVIDEO_VERSION, self.width, self.height,
            self.fps, 1, len(self.frames), 0, self.audio_rate,
            self.audio_channels, self.audio_bits,
            len(audio) // max(1, self.audio_bits // 8 * self.audio_channels),
            len(metadata), frames_offset, audio_offset)
        path.write_bytes(header + metadata + b''.join(self.frames) + audio)
        return path


def read_macovideo(path: Path) -> Macovideo:
    path = Path(path)
    data = path.read_bytes()
    if len(data) < _MACOVIDEO_HEADER.size:
        raise ValueError(f'Truncated macovideo: {path}')
    fields = _MACOVIDEO_HEADER.unpack_from(data, 0)
    (magic, version, width, height, fps_num, fps_den, frame_count, pixel_format,
     audio_rate, audio_channels, audio_bits, audio_samples, metadata_len,
     frames_offset, audio_offset) = fields
    if magic != MACOVIDEO_MAGIC or version != MACOVIDEO_VERSION or pixel_format != 0:
        raise ValueError(f'Unsupported macovideo container: {path}')
    if not fps_num or not fps_den or width <= 0 or height <= 0 or frame_count <= 0:
        raise ValueError(f'Invalid macovideo header: {path}')
    frame_size = width * height * 3
    if frames_offset + frame_count * frame_size > len(data):
        raise ValueError(f'Truncated macovideo video payload: {path}')
    if audio_offset > len(data):
        raise ValueError(f'Invalid macovideo audio offset: {path}')
    metadata = {}
    if metadata_len:
        metadata = json.loads(data[_MACOVIDEO_HEADER.size:_MACOVIDEO_HEADER.size + metadata_len].decode('utf-8'))
    frames = [data[frames_offset + index * frame_size:
                   frames_offset + (index + 1) * frame_size] for index in range(frame_count)]
    audio = data[audio_offset:audio_offset + audio_samples * max(1, audio_bits // 8) * max(1, audio_channels)]
    return Macovideo(width, height, max(1, round(fps_num / fps_den)), frames, audio,
                     audio_rate, audio_channels, audio_bits, metadata)


def _run_bytes(command, text=False):
    try:
        result = subprocess.run(command, capture_output=True, text=text,
                                errors='replace' if text else None)
    except FileNotFoundError as exc:
        raise ValueError(f'FFmpeg executable not found: {command[0]}') from exc
    if result.returncode:
        detail = (result.stderr or result.stdout or '')
        if isinstance(detail, bytes):
            detail = detail.decode('utf-8', 'replace')
        lines = detail.strip().splitlines()
        raise ValueError('FFmpeg failed: ' + (lines[-1] if lines else 'unknown error'))
    return result.stdout


def _run(command):
    _run_bytes(command, text=True)


def decode_to_macovideo(source: Path, width: int = INTERMEDIATE_WIDTH,
                        height: int = INTERMEDIATE_HEIGHT, fps: int = INTERMEDIATE_FPS,
                        audio_rate: int = INTERMEDIATE_AUDIO_RATE,
                        max_seconds: int | None = INTERMEDIATE_MAX_SECONDS) -> Macovideo:
    """Decode a user video with FFmpeg into the neutral macovideo intermediate."""
    source = Path(source)
    if not source.is_file():
        raise ValueError(f'Missing video source: {source}')
    if width <= 0 or height <= 0 or width % 2 or height % 2:
        raise ValueError('macovideo dimensions must be positive and even')
    if fps <= 0 or audio_rate <= 0:
        raise ValueError('fps and audio rate must be positive')
    ffmpeg = ffmpeg_executable()
    video_command = [
        ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', str(source),
        '-an', '-vf', f'fps={fps},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black',
    ]
    max_frames = None
    if max_seconds is not None and max_seconds > 0:
        max_frames = max(1, fps * int(max_seconds))
        video_command += ['-frames:v', str(max_frames)]
    video_command += ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    raw_video = _run_bytes(video_command)
    frame_size = width * height * 3
    if len(raw_video) < frame_size:
        raise ValueError(f'FFmpeg produced no video frames: {source}')
    frame_count = len(raw_video) // frame_size
    if max_frames is not None:
        frame_count = min(frame_count, max_frames)
    frames = [bytes(raw_video[index * frame_size:(index + 1) * frame_size])
              for index in range(frame_count)]
    duration = frame_count / fps
    audio_command = [
        ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-i', str(source),
        '-map', '0:a:0?', '-vn', '-ac', '1', '-ar', str(audio_rate),
        '-c:a', 'pcm_s16le', '-t', f'{duration:.6f}', '-f', 's16le', '-',
    ]
    try:
        audio = bytes(_run_bytes(audio_command))
    except ValueError:
        audio = b''
    sample_bytes = 2
    if len(audio) % sample_bytes:
        audio = audio[:len(audio) - (len(audio) % sample_bytes)]
    return Macovideo(width, height, fps, frames, audio, audio_rate if audio else 0,
                     1, 16, {'source': source.name, 'converter': 'video_to_macondo'})


def _resize_rgb24(frame: bytes, source_width: int, source_height: int,
                  width: int, height: int) -> bytes:
    if width == source_width and height == source_height:
        return bytes(frame)
    x_map = [min(source_width - 1, x * source_width // width) * 3 for x in range(width)]
    out = bytearray(width * height * 3)
    target = 0
    for y in range(height):
        source_y = min(source_height - 1, y * source_height // height)
        row = frame[source_y * source_width * 3:(source_y + 1) * source_width * 3]
        for source_x in x_map:
            out[target:target + 3] = row[source_x:source_x + 3]
            target += 3
    return bytes(out)


def _resample_audio(audio: bytes, source_rate: int, target_rate: int,
                    target_samples: int) -> list[int]:
    if not audio or source_rate <= 0 or target_rate <= 0 or target_samples <= 0:
        return [0] * max(0, target_samples)
    samples = array.array('h')
    samples.frombytes(audio)
    if not samples:
        return [0] * target_samples
    result = []
    source_count = len(samples)
    step = source_rate / target_rate
    for index in range(target_samples):
        position = index * step
        first = int(position)
        if first >= source_count:
            result.append(0)
            continue
        fraction = position - first
        if first + 1 < source_count:
            value = samples[first] + (samples[first + 1] - samples[first]) * fraction
        else:
            value = samples[first]
        result.append(max(-32768, min(32767, int(round(value)))))
    return result


def _rle(indices: bytes) -> bytes:
    output = bytearray()
    i, length = 0, len(indices)
    while i < length:
        run = 1
        while i + run < length and indices[i + run] == indices[i] and run < 128:
            run += 1
        if run >= 3:
            output.extend((0x80 | (run - 1), indices[i]))
            i += run
            continue
        start = i
        i += 1
        while i < length and i - start < 128:
            if i + 2 < length and indices[i] == indices[i + 1] == indices[i + 2]:
                break
            i += 1
        output.append(i - start - 1)
        output.extend(indices[start:i])
    return bytes(output)


def _median_cut(histogram: Counter, colors: int):
    items = [(key, count) for key, count in histogram.items() if count]
    if len(items) <= colors:
        return [key for key, _ in sorted(items, key=lambda item: (-item[1], item[0]))]
    buckets = [items]
    while len(buckets) < colors:
        best_index, best_score = -1, -1
        for index, bucket in enumerate(buckets):
            if len(bucket) < 2:
                continue
            ranges = []
            for shift in (10, 5, 0):
                values = [((key >> shift) & 31) for key, _ in bucket]
                ranges.append(max(values) - min(values))
            score = max(ranges) * len(bucket)
            if score > best_score:
                best_index, best_score = index, score
        if best_index < 0:
            break
        bucket = buckets.pop(best_index)
        axis_ranges = []
        for shift in (10, 5, 0):
            values = [((key >> shift) & 31) for key, _ in bucket]
            axis_ranges.append(max(values) - min(values))
        shift = (10, 5, 0)[axis_ranges.index(max(axis_ranges))]
        bucket.sort(key=lambda item: ((item[0] >> shift) & 31, item[0]))
        total = sum(count for _, count in bucket)
        running = 0
        split = 1
        for index, (_, count) in enumerate(bucket):
            running += count
            if running * 2 >= total:
                split = min(max(index + 1, 1), len(bucket) - 1)
                break
        buckets.append(bucket[:split])
        buckets.append(bucket[split:])
    palette = []
    for bucket in buckets:
        if not bucket:
            continue
        total = sum(count for _, count in bucket)
        red = sum(((key >> 10) & 31) * count for key, count in bucket)
        green = sum(((key >> 5) & 31) * count for key, count in bucket)
        blue = sum((key & 31) * count for key, count in bucket)
        palette.append(((round(red / total) & 31) << 10) |
                       ((round(green / total) & 31) << 5) |
                       (round(blue / total) & 31))
    return palette[:colors]


def _palette_rgba5551(palette_rgb555: list[int]) -> list[int]:
    result = []
    for color in palette_rgb555:
        red = (color >> 10) & 31
        green = (color >> 5) & 31
        blue = color & 31
        result.append((red << 11) | (green << 6) | (blue << 1) | 1)
    return result


_IMA_INDEX_TABLE = (-1, -1, -1, -1, 2, 4, 6, 8, -1, -1, -1, -1, 2, 4, 6, 8)
_IMA_STEP_TABLE = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45,
    50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230,
    253, 279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876, 963,
    1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327,
    3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442,
    11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794,
    32767,
)
IMA_BLOCK_SAMPLES = 256
IMA_BLOCK_BYTES = 4 + (IMA_BLOCK_SAMPLES // 2)  # 132 bytes per 256 samples (4.125 b/sample)


def _encode_ima_adpcm_blocks(pcm: list[int]) -> bytes:
    """Encode mono PCM16 samples into seekable 256-sample IMA ADPCM blocks."""
    if not pcm:
        return b''
    out = bytearray()
    step_idx = 0
    for start in range(0, len(pcm), IMA_BLOCK_SAMPLES):
        block = pcm[start:start + IMA_BLOCK_SAMPLES]
        if len(block) < IMA_BLOCK_SAMPLES:
            block = list(block) + [0] * (IMA_BLOCK_SAMPLES - len(block))
        predictor = block[0]
        out.extend(struct.pack('<hBB', predictor, step_idx, 0))
        nibbles = bytearray(IMA_BLOCK_SAMPLES)
        for i in range(IMA_BLOCK_SAMPLES):
            step = _IMA_STEP_TABLE[step_idx]
            diff = block[i] - predictor
            code = 0
            if diff < 0:
                code = 8
                diff = -diff
            delta = step >> 3
            if diff >= step:
                code |= 4
                diff -= step
                delta += step
            step_half = step >> 1
            if diff >= step_half:
                code |= 2
                diff -= step_half
                delta += step_half
            step_q = step >> 2
            if diff >= step_q:
                code |= 1
                delta += step_q
            if code & 8:
                predictor -= delta
            else:
                predictor += delta
            if predictor > 32767:
                predictor = 32767
            elif predictor < -32768:
                predictor = -32768
            step_idx += _IMA_INDEX_TABLE[code]
            if step_idx < 0:
                step_idx = 0
            elif step_idx > 88:
                step_idx = 88
            nibbles[i] = code
        out.extend(nibbles[i] | (nibbles[i + 1] << 4) for i in range(0, IMA_BLOCK_SAMPLES, 2))
    return bytes(out)


def _quantize_frame_rgb555(frame: bytes, colors: int) -> tuple[list[int], bytes]:
    """Compute a median-cut RGBA5551 palette and indexed pixels for one frame."""
    histogram = Counter()
    for offset in range(0, len(frame), 3):
        key = ((frame[offset] >> 3) << 10) | ((frame[offset + 1] >> 3) << 5) | (frame[offset + 2] >> 3)
        histogram[key] += 1
    pal555 = _median_cut(histogram, colors) or [0]
    mapping = {}
    for key in histogram:
        r, g, b = (key >> 10) & 31, (key >> 5) & 31, key & 31
        best, best_d = 0, 1 << 30
        for idx, entry in enumerate(pal555):
            er, eg, eb = (entry >> 10) & 31, (entry >> 5) & 31, entry & 31
            d = (r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2
            if d < best_d:
                best, best_d = idx, d
                if d == 0:
                    break
        mapping[key] = best
    indexed = bytearray(len(frame) // 3)
    for px, offset in enumerate(range(0, len(frame), 3)):
        key = ((frame[offset] >> 3) << 10) | ((frame[offset + 1] >> 3) << 5) | (frame[offset + 2] >> 3)
        indexed[px] = mapping[key]
    return _palette_rgba5551(pal555), bytes(indexed)


def _map_frame_to_palette(frame: bytes, pal555: list[int], cache: dict[int, int]) -> bytes:
    indexed = bytearray(len(frame) // 3)
    for px, offset in enumerate(range(0, len(frame), 3)):
        key = ((frame[offset] >> 3) << 10) | ((frame[offset + 1] >> 3) << 5) | (frame[offset + 2] >> 3)
        mapped = cache.get(key)
        if mapped is None:
            r, g, b = (key >> 10) & 31, (key >> 5) & 31, key & 31
            best, best_d = 0, 1 << 30
            for idx, entry in enumerate(pal555):
                er, eg, eb = (entry >> 10) & 31, (entry >> 5) & 31, entry & 31
                d = (r - er) ** 2 + (g - eg) ** 2 + (b - eb) ** 2
                if d < best_d:
                    best, best_d = idx, d
                    if d == 0:
                        break
            mapped = best
            cache[key] = mapped
        indexed[px] = mapped
    return bytes(indexed)


def encode_mvid_from_macovideo(macovideo: "Macovideo | Path | str", port: str = 'windows',
                               profile: dict | None = None) -> tuple[bytes, dict]:
    """Scale a macovideo for ``port`` and return compressed MVID v1/v2 bytes + metadata.

    MVID v2 adds:
      - Block-based 4-bit IMA ADPCM audio (256 samples -> 132 bytes, 4x smaller than PCM16).
      - Periodic & scene-cut keyframes with optional per-keyframe palette updates (flag 0x04).
      - Repeat-previous-frame packets (flag 0x02, 1-byte payload).
    """
    mv = read_macovideo(Path(macovideo)) if not isinstance(macovideo, Macovideo) else macovideo
    profile = dict(profile or port_profile(port))
    width, height, fps = int(profile['width']), int(profile['height']), int(profile['fps'])
    if width % 2 or height % 2 or width > 1280 or height > 1024:
        raise ValueError('video dimensions must be even and at most 1280x1024')
    if fps < 1 or fps > 60 or not mv.frames:
        raise ValueError('invalid video fps or empty macovideo')
    version = int(profile.get('mvid_version', 2))
    if version not in (1, 2):
        version = 2
    max_seconds = profile.get('max_seconds', 12)
    if max_seconds is None or int(max_seconds) <= 0:
        target_frames = max(1, round(len(mv.frames) * fps / mv.fps))
    else:
        max_frames = max(1, fps * int(max_seconds))
        target_frames = max(1, min(max_frames, round(len(mv.frames) * fps / mv.fps)))
    frames = []
    for index in range(target_frames):
        time = index / fps
        source_index = min(len(mv.frames) - 1, round(time * mv.fps))
        frames.append(_resize_rgb24(mv.frames[source_index], mv.width, mv.height, width, height))
    duration = target_frames / fps
    raw_bits = int(profile.get('audio_bits', 4 if version == 2 else 16))
    if version == 2 and raw_bits == 4:
        audio_bits = 4
    elif raw_bits == 16:
        audio_bits = 16
    else:
        audio_bits = 8
    audio_rate = int(profile.get('audio_rate', 0))
    target_samples = round(duration * audio_rate)
    if mv.audio and mv.audio_rate and audio_rate > 0:
        pcm = _resample_audio(mv.audio, mv.audio_rate, audio_rate, target_samples)
    else:
        pcm = []
        audio_rate = 0
    flags = 0
    if pcm:
        if audio_bits == 4 and version == 2:
            audio = _encode_ima_adpcm_blocks(pcm)
            flags |= 0x01  # IMA ADPCM mono
        elif audio_bits == 16:
            audio = array.array('h', pcm).tobytes()
        else:
            audio = bytes((value >> 8) & 0xFF for value in pcm)
    else:
        audio = b''

    max_colors = max(2, min(256, int(profile.get('colors', 64))))
    if version == 2:
        flags |= 0x02  # keyframes / repeat / optional per-keyframe palettes
        keyint = max(1, int(profile.get('keyint', fps * 2)))
        # Initial global palette from frame 0 (replaced dynamically at scene cuts).
        cur_palette, first_indexed = _quantize_frame_rgb555(frames[0], max_colors)
        palette_rgba = cur_palette
        palette_count = len(palette_rgba)
        cur_pal555 = [(((c >> 11) & 31) << 10) | (((c >> 6) & 31) << 5) | ((c >> 1) & 31)
                      for c in cur_palette]
        pal_cache: dict[int, int] = {}
        compressed_frames = []
        previous = first_indexed
        keyframes = 1
        repeats = 0
        # Frame 0 is always a keyframe.
        compressed_frames.append(b'\x00' + _rle(first_indexed))
        for index in range(1, len(frames)):
            if frames[index] == frames[index - 1]:
                compressed_frames.append(b'\x02')
                repeats += 1
                continue
            indexed = _map_frame_to_palette(frames[index], cur_pal555, pal_cache)
            if indexed == previous:
                compressed_frames.append(b'\x02')
                repeats += 1
                continue
            changed = sum(1 for a, b in zip(indexed, previous) if a != b)
            scene_cut = changed * 100 >= len(indexed) * 55
            sparse_pal = len(cur_palette) < max_colors // 2
            if scene_cut or sparse_pal or (index % keyint == 0):
                new_pal, new_idx = _quantize_frame_rgb555(frames[index], max_colors)
                if new_pal != cur_palette:
                    cur_palette = new_pal
                    cur_pal555 = [(((c >> 11) & 31) << 10) | (((c >> 6) & 31) << 5) | ((c >> 1) & 31)
                                  for c in cur_palette]
                    pal_cache = {}
                    pal_blob = bytearray(struct.pack('<H', len(cur_palette)))
                    for c in cur_palette:
                        pal_blob.extend(struct.pack('<H', c))
                    compressed_frames.append(b'\x04' + bytes(pal_blob) + _rle(new_idx))
                    previous = new_idx
                else:
                    compressed_frames.append(b'\x00' + _rle(indexed))
                    previous = indexed
                keyframes += 1
                continue
            raw_rle = _rle(indexed)
            delta = bytes(a ^ b for a, b in zip(indexed, previous))
            delta_rle = _rle(delta)
            compressed_frames.append((b'\x01' + delta_rle) if len(delta_rle) < len(raw_rle)
                                     else (b'\x00' + raw_rle))
            previous = indexed
    else:
        histogram = Counter()
        for frame in frames:
            for offset in range(0, len(frame), 3):
                red, green, blue = frame[offset], frame[offset + 1], frame[offset + 2]
                histogram[((red >> 3) << 10) | ((green >> 3) << 5) | (blue >> 3)] += 1
        palette_rgb555 = _median_cut(histogram, max_colors) or [0]
        palette_rgba = _palette_rgba5551(palette_rgb555)
        palette_count = len(palette_rgba)
        pal_cache = {}
        indexed_frames = [_map_frame_to_palette(frame, palette_rgb555, pal_cache) for frame in frames]
        compressed_frames = []
        previous = bytes(width * height)
        keyframes = 1
        repeats = 0
        for index, indexed in enumerate(indexed_frames):
            raw_rle = _rle(indexed)
            if index == 0:
                compressed_frames.append(b'\x00' + raw_rle)
                previous = indexed
                continue
            delta = bytes(a ^ b for a, b in zip(indexed, previous))
            delta_rle = _rle(delta)
            compressed_frames.append((b'\x01' + delta_rle) if len(delta_rle) < len(raw_rle)
                                     else (b'\x00' + raw_rle))
            previous = indexed

    header_size = 24 + 2 * palette_count + 8 * len(compressed_frames)
    offset = header_size + len(audio)
    frame_table = []
    for data in compressed_frames:
        frame_table.append((offset, len(data)))
        offset += len(data)
    blob = bytearray(24)
    blob[:4] = b'MVID'
    struct.pack_into('<BBHHHHHHBBI', blob, 4, version, flags, width, height, fps,
                     palette_count, len(compressed_frames), audio_rate,
                     audio_bits if audio_rate else 8, 1, len(audio))
    for color in palette_rgba:
        blob.extend(struct.pack('<H', color))
    for frame_offset, frame_size in frame_table:
        blob.extend(struct.pack('<II', frame_offset, frame_size))
    blob.extend(audio)
    for data in compressed_frames:
        blob.extend(data)
    metadata = {
        'format': f'mvid-v{version}', 'version': version, 'flags': flags,
        'port': port, 'width': width, 'height': height,
        'fps': fps, 'frames': len(compressed_frames), 'colors': palette_count,
        'keyframes': keyframes, 'repeats': repeats,
        'audio_codec': 'ima-adpcm' if (flags & 1) else 'pcm',
        'audio_rate': audio_rate, 'audio_bits': audio_bits if audio_rate else 0,
        'audio_bytes': len(audio), 'compressed_bytes': len(blob),
        'raw_video_bytes': width * height * len(compressed_frames),
    }
    return bytes(blob), metadata


def is_mpeg_ps(data: bytes) -> bool:
    """Return True if bytes start with an MPEG-1/2 Program Stream pack header."""
    return len(data) >= 4 and data[:4] == MPEG_PS_MAGIC


def encode_mpeg1(source: Path, output: Path | None = None, *,
                 width: int = INTERMEDIATE_WIDTH, height: int = INTERMEDIATE_HEIGHT,
                 fps: int = 24, video_bitrate: str = '450k', maxrate: str = '650k',
                 bufsize: str = '1000k', audio_rate: int = 32000,
                 audio_bitrate: str = '64k', max_seconds: int | None = None) -> tuple[bytes, dict]:
    """Encode a video source to streaming MPEG-1 + MP2 (MPEG-PS) via FFmpeg.

    Preserves full duration when ``max_seconds`` is None and preserves source
    aspect ratio with black letterboxing so widescreen teasers are not stretched.
    """
    source = Path(source)
    if not source.is_file():
        raise ValueError(f'Missing video source: {source}')
    if width <= 0 or height <= 0 or width % 16 or height % 16:
        raise ValueError('MPEG-1 dimensions must be positive multiples of 16')
    # MPEG-1 video only permits standard framerates.
    valid_fps = (24, 25, 30)
    if fps not in valid_fps:
        fps = min(valid_fps, key=lambda candidate: abs(candidate - fps))
    if audio_rate not in (32000, 44100, 48000):
        audio_rate = 32000
    ffmpeg = ffmpeg_executable()
    with tempfile.TemporaryDirectory(prefix='maco-mpg-') as temp:
        target = Path(output) if output is not None else (Path(temp) / 'out.mpg')
        target.parent.mkdir(parents=True, exist_ok=True)
        vf = (f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
              f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,fps={fps}')
        command = [
            ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
            '-i', str(source),
        ]
        if max_seconds is not None and max_seconds > 0:
            command += ['-t', str(max_seconds)]
        command += [
            '-vf', vf,
            '-c:v', 'mpeg1video', '-b:v', video_bitrate,
            '-maxrate', maxrate, '-bufsize', bufsize,
            '-g', str(fps), '-bf', '0', '-pix_fmt', 'yuv420p',
            '-c:a', 'mp2', '-ac', '1', '-ar', str(audio_rate), '-b:a', audio_bitrate,
            '-f', 'mpeg', str(target),
        ]
        _run(command)
        if not target.is_file() or target.stat().st_size < 4:
            raise ValueError(f'FFmpeg produced empty MPEG-1 output for: {source}')
        data = target.read_bytes()
    meta = {
        'format': 'mpeg1-ps', 'width': width, 'height': height, 'fps': fps,
        'video_bitrate': video_bitrate, 'audio_rate': audio_rate,
        'audio_bitrate': audio_bitrate, 'bytes': len(data),
    }
    return data, meta


def encode_mvid(source: Path, port: str = 'windows', profile: dict | None = None) -> tuple[bytes, dict]:
    """Convenience: source video or ``.macovideo`` -> compressed MVID."""
    source = Path(source)
    if source.suffix.lower() == MACOVIDEO_EXTENSION:
        return encode_mvid_from_macovideo(source, port, profile)
    prof = dict(profile or port_profile(port))
    return encode_mvid_from_macovideo(
        decode_to_macovideo(
            source,
            width=int(prof['width']),
            height=int(prof['height']),
            fps=int(prof['fps']),
            audio_rate=int(prof.get('audio_rate') or INTERMEDIATE_AUDIO_RATE),
            max_seconds=prof.get('max_seconds'),
        ),
        port, prof,
    )


def convert_video(source: Path, output: Path, *, frames: int = 12, fps: float = 12.0,
                  width: int = 320, height: int = 240, frame_prefix: str = 'frame_',
                  audio_name: str | None = 'audio.wav', audio_rate: int = 16000,
                  trim_audio: bool = True) -> dict:
    """Extract numbered BMP frames and a matching PCM WAV (frame asset mode)."""
    source = Path(source)
    output = Path(output)
    if not source.is_file():
        raise ValueError(f'Missing video source: {source}')
    if frames < 1 or frames > 255:
        raise ValueError('frames must be in 1..255')
    if fps <= 0 or width < 8 or height < 8 or width % 2 or height % 2:
        raise ValueError('fps must be positive and video size must be even')
    output.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg_executable()
    duration = frames / fps
    with tempfile.TemporaryDirectory(prefix='maco-video-', dir=output) as temp:
        tmp = Path(temp)
        pattern = tmp / (frame_prefix + '%02d.bmp')
        filters = (f'fps={fps:g},scale={width}:{height}:flags=lanczos,'
                   f'tpad=stop_mode=clone:stop_duration={duration:g}')
        _run([str(ffmpeg), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
              '-i', str(source), '-an', '-vf', filters, '-frames:v', str(frames),
              '-start_number', '0', str(pattern)])
        extracted = sorted(tmp.glob(frame_prefix + '*.bmp'))
        if len(extracted) != frames:
            raise ValueError(f'FFmpeg produced {len(extracted)} frames, expected {frames}')
        for old in output.glob(frame_prefix + '*.bmp'):
            old.unlink()
        for index, frame in enumerate(extracted):
            frame.replace(output / f'{frame_prefix}{index:02d}.bmp')
        meta = {
            'source': source.name, 'width': width, 'height': height,
            'frames': frames, 'fps': fps, 'duration_seconds': duration,
            'frame_prefix': frame_prefix, 'audio': None,
        }
        if audio_name:
            wav_path = tmp / 'audio.wav'
            command = [str(ffmpeg), '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                       '-i', str(source), '-map', '0:a:0?', '-vn', '-ac', '1',
                       '-ar', str(audio_rate), '-c:a', 'pcm_s16le']
            if trim_audio:
                command += ['-t', f'{duration:g}']
            command += [str(wav_path)]
            _run(command)
            if not wav_path.is_file() or wav_path.stat().st_size <= 44:
                raise ValueError(f'Video has no usable audio stream: {source}')
            with wave.open(str(wav_path), 'rb') as audio:
                samples = audio.getnframes()
            wav_path.replace(output / audio_name)
            meta['audio'] = {'file': audio_name, 'rate': audio_rate, 'channels': 1,
                             'bits': 16, 'samples': samples}
        (output / 'video.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='input video with an audio stream')
    parser.add_argument('output', type=Path, help='destination .macovideo/.mvid file or frames directory')
    parser.add_argument('--format', choices=('macovideo', 'mvid', 'mpeg', 'frames'), default='macovideo')
    parser.add_argument('--port', default='windows', help='target console profile for --format mvid')
    parser.add_argument('--width', type=int, default=INTERMEDIATE_WIDTH)
    parser.add_argument('--height', type=int, default=INTERMEDIATE_HEIGHT)
    parser.add_argument('--fps', type=float, default=INTERMEDIATE_FPS)
    parser.add_argument('--seconds', type=int, default=INTERMEDIATE_MAX_SECONDS)
    parser.add_argument('--frames', type=int, default=12)
    parser.add_argument('--frame-prefix', default='frame_')
    parser.add_argument('--audio-name', default='audio.wav')
    parser.add_argument('--audio-rate', type=int, default=16000)
    parser.add_argument('--bitrate', default='450k', help='MPEG-1 video bitrate (e.g. 350k, 450k, 650k)')
    parser.add_argument('--colors', type=int, default=0, help='override palette size for MVID')
    parser.add_argument('--keyint', type=int, default=0, help='override keyframe interval for MVID v2')
    parser.add_argument('--mvid-version', type=int, choices=(1, 2), default=2)
    parser.add_argument('--no-audio', action='store_true')
    args = parser.parse_args(argv)
    if args.format == 'mpeg':
        target = args.output
        if target.suffix.lower() not in MPEG_EXTENSIONS:
            target = target / f'{args.source.stem}.mpg'
        raw_argv = argv if argv is not None else sys.argv[1:]
        limit = args.seconds if '--seconds' in raw_argv else None
        rate = args.audio_rate if '--audio-rate' in raw_argv else 32000
        data, meta = encode_mpeg1(args.source, target, width=args.width, height=args.height,
                                  fps=int(round(args.fps)) if int(round(args.fps)) in (24, 25, 30) else 24,
                                  video_bitrate=args.bitrate, audio_rate=rate,
                                  max_seconds=limit)
        print(f'Encoded MPEG-1/MP2 {target}: {meta["width"]}x{meta["height"]} '
              f'{meta["fps"]} fps ({meta["video_bitrate"]}), audio {meta["audio_rate"]} Hz, {len(data):,} bytes')
        return 0
    if args.format == 'macovideo':
        mv = decode_to_macovideo(args.source, args.width, args.height,
                                 round(args.fps), INTERMEDIATE_AUDIO_RATE, args.seconds)
        target = args.output
        if target.suffix.lower() != MACOVIDEO_EXTENSION:
            target = target / f'{args.source.stem}{MACOVIDEO_EXTENSION}'
        target = mv.save(target)
        print(f'Created macovideo {target}: {mv.width}x{mv.height} {mv.fps} fps, '
              f'{mv.frame_count} frames, audio {len(mv.audio) // 2} samples')
        return 0
    if args.format == 'mvid':
        raw_argv = argv if argv is not None else sys.argv[1:]
        prof = port_profile(args.port)
        prof['mvid_version'] = args.mvid_version
        if '--width' in raw_argv:
            prof['width'] = args.width
        if '--height' in raw_argv:
            prof['height'] = args.height
        if '--fps' in raw_argv:
            prof['fps'] = max(1, round(args.fps))
        if '--seconds' in raw_argv:
            prof['max_seconds'] = args.seconds if args.seconds > 0 else None
        if args.colors > 0:
            prof['colors'] = args.colors
        if args.keyint > 0:
            prof['keyint'] = args.keyint
        if args.no_audio:
            prof['audio_rate'] = 0
        blob, meta = encode_mvid(args.source, args.port, profile=prof)
        target = args.output
        if target.suffix.lower() != '.mvid':
            target = target / f'{args.source.stem}.mvid'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(blob)
        meta['file'] = target.name
        target.with_suffix('.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
        print(f'Encoded {args.source.name} for {args.port}: {meta["width"]}x{meta["height"]} '
              f'{meta["fps"]} fps {meta["colors"]} colours, {meta["frames"]} frames, '
              f'{meta["audio_rate"]} Hz/{meta["audio_bits"]}-bit audio, '
              f'{len(blob):,} bytes (raw {meta["raw_video_bytes"]:,})')
        return 0
    meta = convert_video(args.source, args.output, frames=args.frames, fps=args.fps,
                         width=args.width, height=args.height,
                         frame_prefix=args.frame_prefix,
                         audio_name=None if args.no_audio else args.audio_name,
                         audio_rate=args.audio_rate)
    print(f'Converted {meta["source"]}: {meta["frames"]} frames at '
          f'{meta["width"]}x{meta["height"]} {meta["fps"]:g} fps'
          + (f', audio {meta["audio"]["rate"]} Hz' if meta['audio'] else ''))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except ValueError as error:
        print(f'Error: {error}', file=sys.stderr)
        sys.exit(1)
