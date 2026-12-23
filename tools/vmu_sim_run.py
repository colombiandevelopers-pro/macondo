#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Run a Macondo VMU game in the host LC86K simulator (no BIOS) and dump frames.

  vmu_sim_run.py game.vms labels.json out_dir --frames 60 --snap 10,60 --press A:20-22

Reports the work cycles of every frame (from the end of one frame wait to the
start of the next), which is what decides the VMU frame rate.
"""
from __future__ import annotations

import json
import sys
import zlib
import struct
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lc86k_sim import LC86K  # noqa: E402

BUTTONS = {'UP': 0, 'DOWN': 1, 'LEFT': 2, 'RIGHT': 3, 'A': 4, 'B': 5, 'MODE': 6, 'SLEEP': 7}


def write_png(path, rows, scale=8):
    h, w = len(rows), len(rows[0])
    raw = bytearray()
    for y in range(h * scale):
        raw.append(0)
        for x in range(w * scale):
            on = rows[y // scale][x // scale]
            raw += bytes((40, 40, 48) if on else (170, 182, 170))
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)
    png = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w * scale, h * scale, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b'')
    Path(path).write_bytes(png)


def run(image, labels, frames, presses=(), snaps=(), out_dir=None, max_cycles_per_frame=400000):
    cpu = LC86K(image)
    end_frame, sync = labels['end_frame'], labels['ef_sync']
    work, frame, start = [], 0, None
    shots = {}
    while frame < frames:
        pc = cpu.pc
        if pc == end_frame:
            if start is not None:
                work.append(cpu.cycles - start)
            frame += 1
            keys = 0xFF
            for name, a, b in presses:
                if a <= frame < b:
                    keys &= ~(1 << BUTTONS[name])
            cpu.keys = keys
            if frame in snaps or frame == frames:
                shots[frame] = cpu.lcd()
                if out_dir:
                    write_png(Path(out_dir) / f'sim_f{frame:04d}.png', shots[frame])
        if pc == sync:
            start = cpu.cycles
        cpu.step()
        if start is not None and cpu.cycles - start > max_cycles_per_frame:
            raise RuntimeError(f'frame {frame}: no end_frame after {max_cycles_per_frame} cycles (PC ${cpu.pc:04X})')
    return cpu, work, shots


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('vms', type=Path)
    parser.add_argument('labels', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--frames', type=int, default=60)
    parser.add_argument('--snap', default='')
    parser.add_argument('--press', default='')
    args = parser.parse_args()
    labels = json.loads(args.labels.read_text())
    presses = []
    for item in filter(None, args.press.split(',')):
        name, span = item.split(':')
        a, b = span.split('-')
        presses.append((name.upper(), int(a), int(b)))
    snaps = {int(s) for s in args.snap.split(',') if s}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    cpu, work, _ = run(args.vms.read_bytes(), labels, args.frames, presses, snaps, args.out_dir)
    print(f'frames {len(work)} work cycles min {min(work)} avg {sum(work) // len(work)} max {max(work)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
