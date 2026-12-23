# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Rebuild the user's Archimedes RISC OS ROM chips with the file split used by
the installed MAME (the user's aa310.zip comes from an older romset whose
chips are split differently). Reads the user's own zip and writes the
re-split chips into a local MAME rompath outside the repository
(defaults from maco.config: ``archimedes_user_zip`` as input, ``mame``, and
aa310.zip in the first ``archimedes_rompath`` folder as output). Nothing is
downloaded."""
from __future__ import annotations

import argparse
import itertools
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import emulator_paths  # noqa: E402


def expected(mame: Path, system: str = 'aa310'):
    xml = subprocess.run([str(mame), '-listxml', system], capture_output=True, text=True).stdout
    root = ET.fromstring(xml[xml.index('<mame'):])
    out = {}
    for machine in root.findall('machine'):
        if machine.get('name') != system:
            continue
        for rom in machine.findall('rom'):
            out.setdefault(rom.get('bios'), []).append((rom.get('name'), rom.get('crc'), int(rom.get('size'))))
    return out


def candidates(chips: list[bytes]):
    """Yield (label, full image) for the plausible ways four chips form an image."""
    n = len(chips)
    for order in itertools.permutations(range(n)):
        parts = [chips[i] for i in order]
        yield f'concat{order}', b''.join(parts)
        inter = bytearray(sum(len(p) for p in parts))
        for lane, part in enumerate(parts):
            inter[lane::n] = part
        yield f'bytes{order}', bytes(inter)
        if n == 4:
            words = bytearray(len(inter))
            for half in range(2):
                a, b = parts[half * 2], parts[half * 2 + 1]
                seq = bytearray(len(a) * 2)
                seq[0::2], seq[1::2] = a, b
                words[half * len(seq):(half + 1) * len(seq)] = seq
            yield f'words{order}', bytes(words)


def splits(image: bytes, n: int):
    size = len(image) // n
    yield 'byte-lanes', [image[i::n] for i in range(n)]
    yield 'sequential', [image[i * size:(i + 1) * size] for i in range(n)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    rompaths = emulator_paths.config_paths('archimedes_rompath')
    parser.add_argument('--zip', default=emulator_paths.config_path('archimedes_user_zip'))
    parser.add_argument('--mame', default=emulator_paths.config_path('mame', 'MACO_MAME'))
    parser.add_argument('--out', default=rompaths[0] / 'aa310.zip' if rompaths else None)
    parser.add_argument('--bios', default='311')
    args = parser.parse_args()
    for name in ('zip', 'mame', 'out'):
        if not getattr(args, name):
            parser.error(f'--{name} is required (set archimedes_user_zip / mame / '
                         'archimedes_rompath in maco.config)')
    want = expected(Path(args.mame))
    target = [(name, crc, size) for name, crc, size in want.get(args.bios, []) if not name.startswith('cmos')]
    src = zipfile.ZipFile(args.zip)
    names = {info.filename: info for info in src.infolist()}
    prefix = {'311': '0296,04', '310': '0296,04', '300': '0270,25'}[args.bios]
    suffix = '-02' if args.bios == '311' else '-01'
    chips = [src.read(n) for n in sorted(names) if n.startswith(prefix) and suffix in n]
    if args.bios == '311' and 'riscos319.bin' in names:
        pass
    found = None
    for label, image in candidates(chips):
        for split_label, parts in splits(image, len(target)):
            if all(zlib.crc32(p) & 0xFFFFFFFF == int(crc, 16) for p, (_, crc, _) in zip(parts, target)):
                found = (label, split_label, parts)
                break
        if found:
            break
    if not found:
        print('No re-split of the user chips matches the installed MAME CRCs')
        return 1
    label, split_label, parts = found
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    keep = {}
    if out.is_file():
        with zipfile.ZipFile(out) as old:
            keep = {n: old.read(n) for n in old.namelist()}
    for (name, _, _), data in zip(target, parts):
        keep[name] = data
    for name in names:
        if name.startswith('cmos'):
            keep.setdefault(name, src.read(name))
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name, data in keep.items():
            z.writestr(name, data)
    print(f'OK bios {args.bios}: {label} -> {split_label}; wrote {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
