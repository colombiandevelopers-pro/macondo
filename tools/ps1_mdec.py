#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build PS1 hardware MDEC video archive (ps1_videos.dat + game_ps1_video.h).

Each declared ``ASSET video`` is transcoded via FFmpeg to letterboxed
256x192 @ 15 fps YUV420p + 20,160 Hz mono SPU ADPCM (48 blocks = 768 bytes
per frame, exact multiple of 64 for DMA), then encoded to real PlayStation
BS v2 frames by ``tools/ps1_mdec_enc.c`` for hardware MDEC decoding via
PSn00bSDK's ``psxpress.h``.
"""
from __future__ import annotations

import argparse
import os
import struct
import subprocess
import tempfile
from pathlib import Path

from audio_decode import ffmpeg_executable
from pack_rom_resources import find_assets, resolve
from video_to_macondo import probe_video

SECTOR_SIZE = 2048
PS1_VIDEO_WIDTH = 320
PS1_VIDEO_HEIGHT = 240
PS1_VIDEO_FPS = 12
PS1_VIDEO_QUANT = 12
# 48 ADPCM blocks * 28 samples = 1344 samples per frame @ 12 fps = 16128 Hz.
# 48 * 16 bytes = 768 bytes per frame (exact multiple of 64 bytes for SPU DMA).
PS1_ADPCM_BLOCKS_PER_FRAME = 48
PS1_AUDIO_RATE = PS1_ADPCM_BLOCKS_PER_FRAME * 28 * PS1_VIDEO_FPS  # 16128 Hz
PS1_AUDIO_BYTES_PER_FRAME = PS1_ADPCM_BLOCKS_PER_FRAME * 16       # 768 bytes
PS1_AUDIO_PITCH = PS1_AUDIO_RATE * 4096 // 44100                  # 1498
PS1_AUDIO_RING_SLOTS = 16
PMDC_MAGIC = 0x43444D50  # "PMDC"


def _find_host_cc(root: Path) -> str:
    env_cc = os.environ.get('HOST_CC') or os.environ.get('CC')
    if env_cc:
        return env_cc
    try:
        import emulator_paths
        configured = emulator_paths.config_path('native_cc')
        if configured and configured.is_file():
            return str(configured)
    except Exception:
        pass
    return 'cc'


def _ensure_encoder(root: Path) -> Path:
    src = root / 'tools/ps1_mdec_enc.c'
    out_dir = root / 'build/tools'
    out_dir.mkdir(parents=True, exist_ok=True)
    exe = out_dir / ('ps1_mdec_enc.exe' if os.name == 'nt' else 'ps1_mdec_enc')
    if not exe.is_file() or exe.stat().st_mtime < src.stat().st_mtime:
        cc = _find_host_cc(root)
        cmd = [cc, '-O2', '-std=c99', str(src), '-o', str(exe), '-lm']
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f'Failed to compile {src}:\n{result.stderr or result.stdout}')
    return exe


def _encode_adpcm_frame(pcm_bytes: bytes, slot_index: int) -> bytes:
    """Encode 1344 signed 16-bit mono samples into 48 independent PS1 ADPCM blocks."""
    expected = PS1_ADPCM_BLOCKS_PER_FRAME * 28
    count = len(pcm_bytes) // 2
    samples = list(struct.unpack(f'<{count}h', pcm_bytes[:count * 2])) if count else []
    if len(samples) < expected:
        samples.extend([0] * (expected - len(samples)))
    elif len(samples) > expected:
        samples = samples[:expected]

    out = bytearray()
    for blk in range(PS1_ADPCM_BLOCKS_PER_FRAME):
        chunk = samples[blk * 28:(blk + 1) * 28]
        low, high = min(chunk), max(chunk)
        shift = 12
        while shift and (high > (7 << (12 - shift)) or low < -(8 << (12 - shift))):
            shift -= 1
        step = 1 << (12 - shift)
        nibbles = [max(-8, min(7, round(v / step))) & 15 for v in chunk]
        flags = 0
        # Hardware circular ring of PS1_AUDIO_RING_SLOTS frames in SPU RAM.
        if slot_index == 0 and blk == 0:
            flags |= 4  # loop start
        if slot_index == PS1_AUDIO_RING_SLOTS - 1 and blk == PS1_ADPCM_BLOCKS_PER_FRAME - 1:
            flags |= 3  # loop end + jump to loop start
        out.extend((shift, flags))
        out.extend(nibbles[i] | (nibbles[i + 1] << 4) for i in range(0, 28, 2))
    return bytes(out)


def _encode_video_asset(root: Path, path: Path, width: int, height: int,
                        fps: int, qscale: int) -> tuple[bytes, int, int]:
    """Return (sector-aligned archive payload, frame_count, total_sectors)."""
    ffmpeg = ffmpeg_executable()
    encoder = _ensure_encoder(root)
    with tempfile.TemporaryDirectory(prefix='maco-ps1-mdec-') as tmp_name:
        tmp = Path(tmp_name)
        yuv_path = tmp / 'frames.yuv'
        bs_path = tmp / 'frames.bs'
        pcm_path = tmp / 'audio.s16'

        vf = (f'scale={width}:{height}:force_original_aspect_ratio=decrease,'
              f'pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:black,fps={fps}')
        r = subprocess.run([
            ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
            '-i', str(path), '-an', '-vf', vf,
            '-f', 'rawvideo', '-pix_fmt', 'yuv420p', str(yuv_path),
        ], capture_output=True, text=True)
        if r.returncode != 0 or not yuv_path.is_file():
            raise RuntimeError(f'FFmpeg YUV decode failed for {path}: {r.stderr}')

        r = subprocess.run([
            str(encoder), str(width), str(height), str(qscale),
            str(yuv_path), str(bs_path),
        ], capture_output=True, text=True)
        if r.returncode != 0 or not bs_path.is_file():
            raise RuntimeError(f'PS1 MDEC encoder failed for {path}: {r.stderr}')

        # Audio extraction is best-effort so silent videos still work.
        subprocess.run([
            ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
            '-i', str(path), '-map', '0:a:0?', '-vn', '-ac', '1',
            '-ar', str(PS1_AUDIO_RATE), '-c:a', 'pcm_s16le', '-f', 's16le', str(pcm_path),
        ], capture_output=True, text=True)
        pcm_data = pcm_path.read_bytes() if pcm_path.is_file() else b''

        raw_bs = bs_path.read_bytes()
        pos = 0
        frames = []
        while pos + 4 <= len(raw_bs):
            bs_len = struct.unpack_from('<I', raw_bs, pos)[0]
            pos += 4
            if pos + bs_len > len(raw_bs):
                break
            frames.append(raw_bs[pos:pos + bs_len])
            pos += bs_len
        if not frames:
            raise RuntimeError(f'No MDEC frames encoded from {path}')

        samples_bytes_per_frame = PS1_ADPCM_BLOCKS_PER_FRAME * 28 * 2
        records = []
        sector_counts = []
        for idx, bs in enumerate(frames):
            slot = idx % PS1_AUDIO_RING_SLOTS
            start = idx * samples_bytes_per_frame
            adpcm = _encode_adpcm_frame(pcm_data[start:start + samples_bytes_per_frame], slot)
            header = struct.pack('<IIII', PMDC_MAGIC, len(bs), len(adpcm), 0)
            payload = bytearray(header)
            payload.extend(bs)
            payload.extend(adpcm)
            rem = (-len(payload)) % SECTOR_SIZE
            if rem:
                payload.extend(bytes(rem))
            records.append(bytes(payload))
            sector_counts.append(len(payload) // SECTOR_SIZE)

        # Write frame sector-count table (uint16 LE per frame, padded to sectors).
        table = bytearray()
        for sc in sector_counts:
            if sc > 65535:
                raise RuntimeError(f'PS1 MDEC frame exceeds 65535 sectors: {sc}')
            table.extend(struct.pack('<H', sc))
        table_rem = (-len(table)) % SECTOR_SIZE
        if table_rem:
            table.extend(bytes(table_rem))

        archive = bytearray(table)
        for rec in records:
            archive.extend(rec)
        total_sectors = len(archive) // SECTOR_SIZE
        return bytes(archive), len(frames), total_sectors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--width', type=int, default=PS1_VIDEO_WIDTH)
    parser.add_argument('--height', type=int, default=0)
    parser.add_argument('--fps', type=int, default=PS1_VIDEO_FPS)
    parser.add_argument('--quant', type=int, default=PS1_VIDEO_QUANT)
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    entries = []
    archive = bytearray()
    seen = set()

    for kind, asset_id, relative_path in find_assets(args.source, 'ps1'):
        if kind != 'video':
            continue
        if asset_id in seen:
            raise ValueError(f'duplicate PS1 video asset ID: {asset_id}')
        seen.add(asset_id)
        path = resolve(args.source, relative_path)
        start_sector = len(archive) // SECTOR_SIZE
        # Fit height to source aspect (multiple of 16, max 240) so letterbox
        # bars do not waste PS1 CD bandwidth and MDEC/VLC CPU time.
        vid_w = args.width
        vid_h = args.height
        if vid_h <= 0:
            meta = probe_video(path)
            sw, sh = int(meta.get('width') or 0), int(meta.get('height') or 0)
            if sw > 0 and sh > 0:
                scaled_h = round(sh * vid_w / sw)
                vid_h = max(16, min(PS1_VIDEO_HEIGHT, ((scaled_h + 15) // 16) * 16))
            else:
                vid_h = PS1_VIDEO_HEIGHT
        blob, frame_count, total_sectors = _encode_video_asset(
            root, path, vid_w, vid_h, args.fps, args.quant
        )
        archive.extend(blob)
        entries.append((asset_id, vid_w, vid_h, args.fps,
                        frame_count, start_sector, total_sectors))
        print(f'Encoded PS1 MDEC video #{asset_id} ({path.name}): '
              f'{vid_w}x{vid_h} {args.fps} fps, {frame_count} frames, '
              f'{len(blob):,} bytes ({total_sectors} sectors)')

    lines = [
        '#pragma once',
        '#include <stdint.h>',
        '',
        'typedef struct {',
        '    uint16_t id;',
        '    uint16_t width;',
        '    uint16_t height;',
        '    uint16_t fps;',
        '    uint32_t frame_count;',
        '    uint32_t start_sector;',
        '    uint32_t total_sectors;',
        '    uint32_t audio_bytes_per_frame;',
        '    uint16_t audio_pitch;',
        '    uint16_t audio_ring_slots;',
        '} MacondoPs1Video;',
        '',
        f'static const MacondoPs1Video macondo_ps1_videos[{max(1, len(entries))}] = {{',
    ]
    for asset_id, w, h, fps, count, start_sector, total_sectors in entries:
        lines.append(
            f'    {{{asset_id}, {w}, {h}, {fps}, {count}u, {start_sector}u, '
            f'{total_sectors}u, {PS1_AUDIO_BYTES_PER_FRAME}u, {PS1_AUDIO_PITCH}u, {PS1_AUDIO_RING_SLOTS}u}},'
        )
    if not entries:
        lines.append('    {0},')
    lines.extend([
        '};',
        f'#define MACONDO_PS1_VIDEO_COUNT {len(entries)}',
        '',
    ])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    (args.output.parent / 'ps1_videos.dat').write_bytes(bytes(archive) if archive else bytes(SECTOR_SIZE))
    args.output.write_text('\n'.join(lines), encoding='ascii')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
