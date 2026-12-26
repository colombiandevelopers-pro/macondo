#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pure-Python GameCube (GCM) and unencrypted Wii ISO builder.

Packs a devkitPPC ``.dol`` executable, our cleanroom PowerPC apploader
(``src/ports/gamecube/apploader.c``), a standard Nintendo FST, and external
``ASSETS/*`` files into a single bootable ``.iso`` disc image with no
copyrighted keys or BIOS bytes.
"""
from __future__ import annotations

import hashlib
import struct
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

GC_MAGIC = 0xC2339F3D
WII_MAGIC = 0x5D1C9EA3
APPLOADER_MAGIC = b'MCAP'
APPLOADER_BASE = 0x81200000
APPLOADER_LOAD_OFF = 0x2440


def _align(value: int, bound: int) -> int:
    return (value + bound - 1) & ~(bound - 1)


def _pad_to(buf: bytearray, target: int) -> None:
    if len(buf) < target:
        buf.extend(b'\x00' * (target - len(buf)))


def _parse_dol(dol_bytes: bytes) -> tuple[int, list[tuple[int, int, int]]]:
    """Return (entry_point, [(file_off, load_addr, size), ...]) for non-empty sections."""
    if len(dol_bytes) < 0x100:
        raise ValueError('DOL file is truncated')
    text_offs = struct.unpack_from('>7I', dol_bytes, 0x00)
    data_offs = struct.unpack_from('>11I', dol_bytes, 0x1C)
    text_addrs = struct.unpack_from('>7I', dol_bytes, 0x48)
    data_addrs = struct.unpack_from('>11I', dol_bytes, 0x64)
    text_sizes = struct.unpack_from('>7I', dol_bytes, 0x90)
    data_sizes = struct.unpack_from('>11I', dol_bytes, 0xAC)
    entry = struct.unpack_from('>I', dol_bytes, 0xE0)[0]
    sections: list[tuple[int, int, int]] = []
    for off, addr, sz in zip((*text_offs, *data_offs), (*text_addrs, *data_addrs), (*text_sizes, *data_sizes)):
        if off and sz:
            sections.append((off, addr, sz))
    if not sections:
        raise ValueError('DOL has no loadable sections')
    if len(sections) > 18:
        raise ValueError('DOL exceeds 18 sections')
    return entry, sections


def build_apploader_blob(devkitppc: Path, exe_suffix: str = '') -> bytes:
    """Compile src/ports/gamecube/apploader.c into a flat PowerPC binary."""
    cache_dir = ROOT / 'build' / 'exports' / 'gc-apploader'
    cache_dir.mkdir(parents=True, exist_ok=True)
    src = ROOT / 'src' / 'ports' / 'gamecube' / 'apploader.c'
    ld_script = ROOT / 'src' / 'ports' / 'gamecube' / 'apploader.ld'
    cc = devkitppc / 'bin' / f'powerpc-eabi-gcc{exe_suffix}'
    objcopy = devkitppc / 'bin' / f'powerpc-eabi-objcopy{exe_suffix}'
    elf = cache_dir / 'apploader.elf'
    raw = cache_dir / 'apploader.bin'
    subprocess.run([
        str(cc), '-O2', '-mcpu=750', '-meabi', '-fno-pic', '-mno-sdata',
        '-ffreestanding', '-fno-builtin', '-nostdlib', '-Wall', '-Wextra',
        '-T', str(ld_script), str(src), '-o', str(elf),
    ], check=True)
    subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(raw)], check=True)
    data = raw.read_bytes()
    if APPLOADER_MAGIC not in data:
        raise ValueError('Compiled apploader is missing MCAP config block')
    return data


def _patch_apploader(template: bytes, is_wii: bool, dol_disc_off: int, entry: int,
                     sections: list[tuple[int, int, int]], fst_off: int, fst_size: int) -> bytes:
    code = bytearray(template)
    pos = code.find(APPLOADER_MAGIC)
    if pos < 0:
        raise ValueError('Apploader template missing MCAP marker')
    struct.pack_into('>IIIIII', code, pos,
                     0x4D434150, 1 if is_wii else 0, entry, fst_off, fst_size, len(sections))
    for i, (off, addr, sz) in enumerate(sections):
        struct.pack_into('>III', code, pos + 24 + i * 12, dol_disc_off + off, addr, sz)
    _pad_to(code, _align(len(code), 32))
    hdr = bytearray(0x20)
    date = b'2026/12/26'
    hdr[:len(date)] = date
    struct.pack_into('>III', hdr, 0x10, APPLOADER_BASE, len(code), 0)
    return bytes(hdr + code)


def _build_fst(files: list[tuple[str, int, int]], is_wii: bool) -> bytes:
    """Build a Nintendo FST for root + optional ASSETS/ directory + files.

    ``files`` is a sorted list of ``(basename, disc_byte_off, size)`` placed under
    ``ASSETS/``.
    """
    shift = 2 if is_wii else 0
    strings = bytearray()

    def add_name(name: str) -> int:
        off = len(strings)
        strings.extend(name.encode('ascii') + b'\x00')
        return off

    entries = bytearray()
    if files:
        total = 2 + len(files)
        # Root directory (index 0)
        entries.extend(struct.pack('>III', 0x01000000, 0, total))
        # ASSETS directory (index 1)
        assets_name = add_name('ASSETS')
        entries.extend(struct.pack('>III', 0x01000000 | assets_name, 0, total))
        for name, file_off, file_size in files:
            name_off = add_name(name)
            entries.extend(struct.pack('>III', name_off & 0x00FFFFFF, file_off >> shift, file_size))
    else:
        entries.extend(struct.pack('>III', 0x01000000, 0, 1))
    fst = entries + strings
    _pad_to(fst, _align(len(fst), 32))
    return bytes(fst)


def _game_id(title: str, is_wii: bool) -> bytes:
    prefix = 'R' if is_wii else 'G'
    digest = hashlib.sha256(title.encode('utf-8')).digest()
    alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
    code = prefix + ''.join(alphabet[b % len(alphabet)] for b in digest[:2]) + 'E'
    return code.encode('ascii')


def _build_boot_bi2(title: str, game_id: bytes, is_wii: bool,
                    dol_off: int, fst_off: int, fst_size: int) -> tuple[bytes, bytes]:
    boot = bytearray(0x440)
    boot[0:4] = game_id
    boot[4:6] = b'01'
    if is_wii:
        struct.pack_into('>I', boot, 0x18, WII_MAGIC)
        boot[0x60] = 1  # disable hash verification (homebrew unencrypted image)
        boot[0x61] = 1  # disable disc encryption
    else:
        struct.pack_into('>I', boot, 0x1C, GC_MAGIC)
    clean_title = (title.strip() or 'Macondo').encode('ascii', 'replace')[:0x3DF]
    boot[0x20:0x20 + len(clean_title)] = clean_title
    shift = 2 if is_wii else 0
    struct.pack_into('>IIII', boot, 0x420, dol_off >> shift, fst_off >> shift,
                     fst_size >> shift, fst_size >> shift)

    bi2 = bytearray(0x2000)
    struct.pack_into('>I', bi2, 0x04, 0x01800000)  # 24 MiB MEM1
    struct.pack_into('>I', bi2, 0x18, 1)           # Region: USA / NTSC
    return bytes(boot), bytes(bi2)


def _build_volume(dol_bytes: bytes, assets_dir: Path | None, title: str,
                  game_id: bytes, is_wii: bool, apploader_tpl: bytes) -> tuple[bytes, int]:
    """Build the unencrypted volume containing boot.bin, bi2, apploader, DOL, FST, and ASSETS/."""
    entry, sections = _parse_dol(dol_bytes)
    asset_paths: list[Path] = []
    if assets_dir is not None and assets_dir.is_dir():
        asset_paths = sorted(p for p in assets_dir.iterdir() if p.is_file())

    # Reserve placeholder space for apploader to calculate exact aligned offsets.
    dummy_app = _patch_apploader(apploader_tpl, is_wii, 0, entry, sections, 0, 0)
    dol_off = _align(APPLOADER_LOAD_OFF + len(dummy_app), 0x800)
    dol_end = dol_off + _align(len(dol_bytes), 0x800)

    # First pass for FST size.
    dummy_files = [(p.name, 0, p.stat().st_size) for p in asset_paths]
    dummy_fst = _build_fst(dummy_files, is_wii)
    fst_off = dol_end
    fst_size = len(dummy_fst)

    cursor = _align(fst_off + fst_size, 0x800)
    real_files: list[tuple[str, int, int]] = []
    file_blobs: list[tuple[int, bytes]] = []
    for p in asset_paths:
        blob = p.read_bytes()
        real_files.append((p.name, cursor, len(blob)))
        file_blobs.append((cursor, blob))
        cursor = _align(cursor + len(blob), 0x800)

    fst_bytes = _build_fst(real_files, is_wii)
    if len(fst_bytes) != fst_size:
        raise ValueError('FST size changed unexpectedly between passes')

    app_bytes = _patch_apploader(apploader_tpl, is_wii, dol_off, entry, sections, fst_off, fst_size)
    boot, bi2 = _build_boot_bi2(title, game_id, is_wii, dol_off, fst_off, fst_size)

    vol = bytearray()
    vol.extend(boot)
    vol.extend(bi2)
    _pad_to(vol, APPLOADER_LOAD_OFF)
    vol.extend(app_bytes)
    _pad_to(vol, dol_off)
    vol.extend(dol_bytes)
    _pad_to(vol, fst_off)
    vol.extend(fst_bytes)
    for file_off, blob in file_blobs:
        _pad_to(vol, file_off)
        vol.extend(blob)
    _pad_to(vol, _align(len(vol), 0x8000))
    return bytes(vol), len(asset_paths)


def write_gamecube_iso(dol_path: Path, assets_dir: Path | None, output_iso: Path,
                       title: str, devkitppc: Path, exe_suffix: str = '') -> int:
    """Create a bootable GameCube GCM/ISO disc image; returns asset file count."""
    dol_bytes = Path(dol_path).read_bytes()
    tpl = build_apploader_blob(devkitppc, exe_suffix)
    game_id = _game_id(title, is_wii=False)
    volume, count = _build_volume(dol_bytes, assets_dir, title, game_id, False, tpl)
    output_iso = Path(output_iso)
    output_iso.parent.mkdir(parents=True, exist_ok=True)
    output_iso.write_bytes(volume)
    return count


def write_wii_iso(dol_path: Path, assets_dir: Path | None, output_iso: Path,
                  title: str, devkitppc: Path, exe_suffix: str = '') -> int:
    """Create an unencrypted homebrew Wii ISO disc image (no common key); returns asset count."""
    dol_bytes = Path(dol_path).read_bytes()
    tpl = build_apploader_blob(devkitppc, exe_suffix)
    game_id = _game_id(title, is_wii=True)
    volume, count = _build_volume(dol_bytes, assets_dir, title, game_id, True, tpl)

    part_off = 0x50000
    data_off = 0x8000  # WiiBrew unencrypted partition data offset
    title_id = b'\x00\x01\x00\x00' + game_id

    disc = bytearray()
    # Outer disc header (unencrypted metadata + magic + disable flags)
    outer = bytearray(0x440)
    outer[0:4] = game_id
    outer[4:6] = b'01'
    struct.pack_into('>I', outer, 0x18, WII_MAGIC)
    outer[0x60] = 1  # disable hash verification
    outer[0x61] = 1  # disable encryption
    clean_title = (title.strip() or 'Macondo').encode('ascii', 'replace')[:0x3DF]
    outer[0x20:0x20 + len(clean_title)] = clean_title
    disc.extend(outer)

    # Partition table at 0x40000 (1 DATA partition at 0x50000)
    _pad_to(disc, 0x40028)
    struct.pack_into('>II', disc, 0x40000, 1, 0x40020 >> 2)
    struct.pack_into('>II', disc, 0x40020, part_off >> 2, 0)  # type 0 = DATA

    # Region metadata at 0x4E000
    _pad_to(disc, 0x4E004)
    struct.pack_into('>I', disc, 0x4E000, 1)  # USA
    _pad_to(disc, 0x50000)
    struct.pack_into('>I', disc, 0x4FFFC, 0xC3F81A8E)

    # Partition header at 0x50000 (synthetic unsigned Ticket + minimal TMD)
    tik = bytearray(0x2A4)
    struct.pack_into('>I', tik, 0x00, 0x00010001)  # RSA-2048 sig type placeholder
    tik[0x1DC:0x1E4] = title_id
    disc.extend(tik)

    tmd_off = 0x2C0
    tmd = bytearray(0x208)  # header (0x1E4) + 1 content record (0x24)
    struct.pack_into('>I', tmd, 0x00, 0x00010001)
    tmd[0x18C:0x194] = title_id
    struct.pack_into('>I', tmd, 0x194, 1)  # title_type
    struct.pack_into('>H', tmd, 0x1DE, 1)  # num_contents
    # Content record 0 (index 0, type 3 = shared/normal, size = len(volume))
    struct.pack_into('>IHHI', tmd, 0x1E4, 0, 0, 0x0003, 0)
    struct.pack_into('>Q', tmd, 0x1EC, len(volume))

    cert_off = _align(tmd_off + len(tmd), 0x20)
    cert = b'\x00' * 0x20

    _pad_to(disc, part_off + tmd_off)
    struct.pack_into('>IIIIIII', disc, part_off + 0x2A4,
                     len(tmd), tmd_off >> 2,
                     len(cert), cert_off >> 2,
                     0, data_off >> 2, len(volume) >> 2)
    disc.extend(tmd)
    _pad_to(disc, part_off + cert_off)
    disc.extend(cert)

    # Unencrypted partition payload (boot.bin + bi2 + apploader + DOL + FST + ASSETS/)
    _pad_to(disc, part_off + data_off)
    disc.extend(volume)
    _pad_to(disc, _align(len(disc), 0x8000))

    output_iso = Path(output_iso)
    output_iso.parent.mkdir(parents=True, exist_ok=True)
    output_iso.write_bytes(bytes(disc))
    return count
