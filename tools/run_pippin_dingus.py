#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Run a Pippin CD image in the Macondo build of DingusPPC and save frames.

The emulator is built from upstream source with the validation hooks of
tools/emulators/dingusppc/apply_macondo_patch.py. The user's Kinka ROM
(``pippin_rom`` in maco.config) is copied into a work directory
(``pippin_work``, build/pippin-dingus-run when unset); DingusPPC splits option values at ':' so the disc is
passed with a path relative to that directory. The Pippin's CD-ROM drive is on
the MESH bus (--cdr_img2); on the Curio bus the ROM never finds a disc and
loops the "insert disc" animation.

Frames are refresh counts of the emulated Taos (60.13 Hz). Keys are SDL
scancodes held over frame ranges: 79 right, 80 left, 81 down, 82 up,
44 space, 40 return, 29 z, 27 x.

With --pad the arrow keys, Z/X/C/V (red/green/yellow/blue), Return/Tab/
Backspace (front buttons) and Q/W (triggers) drive the emulated AppleJack
pad instead of the keyboard. With --live-audio the sound is played on the
host and the run is held to real time.

Usage: run_pippin_dingus.py DISC.iso OUTDIR --snap 900 --snap 1200
           [--key 44:1000-1010] [--exit 1300] [--pad] [--live-audio]
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402

EXE = ROOT / 'tools' / 'emulators' / 'dingusppc' / 'bin' / 'dingusppc.exe'
# maco.config keys pippin_rom / pippin_work (MACO_PIPPIN_ROM / MACO_PIPPIN_WORK override).
ROM = emulator_paths.config_path('pippin_rom', 'MACO_PIPPIN_ROM')
WORK = emulator_paths.config_path('pippin_work', 'MACO_PIPPIN_WORK',
                                  ROOT / 'build' / 'pippin-dingus-run')


def bmp_to_png(src: Path, dst: Path) -> None:
    d = src.read_bytes()
    off = struct.unpack_from('<I', d, 10)[0]
    w, h = struct.unpack_from('<ii', d, 18)
    bpp = struct.unpack_from('<H', d, 28)[0] // 8
    stride = (w * bpp + 3) & ~3
    rows = []
    for y in range(abs(h)):
        sy = abs(h) - 1 - y if h > 0 else y
        row = d[off + sy * stride: off + sy * stride + w * bpp]
        rgb = bytearray()
        for x in range(0, w * bpp, bpp):
            rgb += bytes((row[x + 2], row[x + 1], row[x]))
        rows.append(b'\x00' + bytes(rgb))

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    dst.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, abs(h), 8, 2, 0, 0, 0))
                    + chunk(b'IDAT', zlib.compress(b''.join(rows), 6)) + chunk(b'IEND', b''))


def run(disc: Path, out_dir: Path, snaps, keys=(), exit_frame=None, timeout=1800,
        pad=False, live_audio=False) -> dict:
    disc, out_dir = Path(disc).resolve(), Path(out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if not EXE.is_file():
        raise FileNotFoundError(f'{EXE} not found: run tools/emulators/dingusppc/build_dingusppc.bat')
    if ROM is None or not ROM.is_file():
        raise FileNotFoundError(f'Pippin ROM (Kinka 1.3) not found: {ROM}; '
                                'set pippin_rom in maco.config or MACO_PIPPIN_ROM')
    WORK.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROM, WORK / 'pippin.rom')
    shutil.copyfile(disc, WORK / 'disc.iso')
    for old in out_dir.glob('frame_*'):
        old.unlink()
    env = os.environ.copy()
    env['DPPC_SNAP_DIR'] = str(out_dir)
    env['DPPC_SNAP_FRAMES'] = ','.join(str(s) for s in snaps)
    env['DPPC_EXIT_FRAME'] = str(exit_frame or (max(snaps) + 2))
    env['DPPC_FRAME_LOG'] = str(out_dir / 'frames.log')
    raw = out_dir / 'audio.raw'
    for old in (raw, out_dir / 'audio.raw.rate', out_dir / 'audio.wav'):
        old.unlink(missing_ok=True)
    env['DPPC_WAV'] = str(raw)
    if pad:
        env['DPPC_AJ_KEYS'] = '1'
    if live_audio:
        env['DPPC_AUDIO_LIVE'] = '1'
    if keys:
        env['DPPC_KEYS'] = ','.join(f'{sc}:{a}-{b}' for sc, a, b in keys)
    log = WORK / 'dingusppc.log'
    if log.is_file():
        log.unlink()
    cmd = [str(EXE), '-w', str(WORK), '-m', 'pippin', '-b', 'pippin.rom', '-r',
           '--deterministic', '--cdr_img2', 'disc.iso']
    if keys:
        # --deterministic alone drops keyboard input; the scripted holds are
        # injected at fixed emulated frames, so the run stays reproducible.
        cmd.append('--deterministic-mode=interactive')
    if os.environ.get('MACO_DPPC_VERBOSITY'):
        cmd += ['--log-verbosity', os.environ['MACO_DPPC_VERBOSITY']]
    result = subprocess.run(cmd, cwd=WORK, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, timeout=timeout)
    if log.is_file():
        shutil.copyfile(log, out_dir / 'dingusppc.log')
    summary = {'returncode': result.returncode, 'snaps': []}
    for bmp in sorted(out_dir.glob('frame_*.bmp')):
        png = bmp.with_suffix('.png')
        bmp_to_png(bmp, png)
        bmp.unlink()
        summary['snaps'].append(str(png))
    rate_file = out_dir / 'audio.raw.rate'
    if raw.is_file() and rate_file.is_file():
        rate = int(rate_file.read_text().strip() or 0)
        pcm = raw.read_bytes()
        pcm = pcm[:len(pcm) & ~3]
        wav = out_dir / 'audio.wav'
        wav.write_bytes(b'RIFF' + struct.pack('<I', 36 + len(pcm)) + b'WAVEfmt ' +
                        struct.pack('<IHHIIHH', 16, 1, 2, rate, rate * 4, 4, 16) +
                        b'data' + struct.pack('<I', len(pcm)) + pcm)
        raw.unlink()
        rate_file.unlink()
        summary['audio'] = {'wav': str(wav), 'rate': rate, 'seconds': round(len(pcm) / 4 / max(rate, 1), 2)}
    (out_dir / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    return summary


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('disc', type=Path)
    ap.add_argument('out_dir', type=Path)
    ap.add_argument('--snap', action='append', type=int, default=[])
    ap.add_argument('--key', action='append', default=[], help='SCANCODE:from-to')
    ap.add_argument('--exit', type=int)
    ap.add_argument('--pad', action='store_true',
                    help='route arrows/Z/X/C/V/Return/Tab/Backspace/Q/W to the AppleJack pad')
    ap.add_argument('--live-audio', action='store_true',
                    help='play the sound on the host and run in real time')
    args = ap.parse_args()
    keys = []
    for spec in args.key:
        sc, span = spec.split(':')
        a, b = span.split('-')
        keys.append((int(sc), int(a), int(b)))
    print(json.dumps(run(args.disc, args.out_dir, args.snap or [600], keys, args.exit,
                         pad=args.pad, live_audio=args.live_audio), indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
