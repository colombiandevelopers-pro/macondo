#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 1 (Wave 1) builders and packagers with AOT & asset deduplication.

Covers:
  - neogeocd (68000 ISO9660 CUE/BIN with IPL.TXT + PRG.PRG)
  - segacd   (68000 SEGADISCSYSTEM CUE/BIN)
  - atarist  (68000 720 KiB checksummed .st floppy image)
  - sega32x  (Genesis native AOT 68k game wrapped in a .32x ROM)
"""
from __future__ import annotations

import os
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE1_PORTS = ('neogeocd', 'segacd', 'atarist', 'sega32x')
PHASE1_CAPS = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
               'background', 'script_map', 'mode'}


def _mingw_env() -> dict[str, str]:
    env = os.environ.copy()
    mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw_bin.is_dir():
        env['PATH'] = str(mingw_bin) + os.pathsep + env.get('PATH', '')
    return env


def _naken_assemble(asm_file: Path, build_dir: Path, config=None) -> bytes:
    naken = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if os.name == 'nt' else 'naken_asm')
    if config is not None:
        cfg_naken = config.path_value('naken_asm', '')
        if cfg_naken and cfg_naken.is_file():
            naken = cfg_naken
    out = build_dir / f'{asm_file.stem}.bin'
    subprocess.run(
        [str(naken), '-b', '-o', str(out), str(asm_file)],
        cwd=ROOT, env=_mingw_env(), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    return out.read_bytes()


def _prepare_aot_and_assets(port: str, source_path: Path, pcode_bytes: bytes, build_dir: Path) -> None:
    from native_aot import generate, parse_pcode, required_array_cells
    from make_console_assets import compile_assets

    program = parse_pcode(pcode_bytes)
    cells = max(1, required_array_cells(program))
    (build_dir / 'maco_config.h').write_text(
        f'#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACONDO_ARRAY_CELLS {cells}\n#endif\n',
        encoding='utf-8',
    )
    aot_c, _, _ = generate(pcode_bytes, port, set(PHASE1_CAPS), 64)
    (build_dir / 'game_aot.c').write_text(aot_c, encoding='utf-8')
    compile_assets(source_path, pcode_bytes, build_dir, port, native_maps=True)


def _iso_dir_record(name: bytes, lba: int, size: int, is_dir: bool = False) -> bytes:
    rec_len = 33 + len(name)
    if rec_len % 2 == 1:
        rec_len += 1
    rec = bytearray(rec_len)
    rec[0] = rec_len
    struct.pack_into('<II', rec, 2, lba, lba)
    struct.pack_into('>II', rec, 6, lba, lba)
    struct.pack_into('<I', rec, 10, size)
    struct.pack_into('>I', rec, 14, size)
    rec[25] = 0x02 if is_dir else 0x00
    struct.pack_into('<HH', rec, 28, 1, 1)
    rec[32] = len(name)
    rec[33:33 + len(name)] = name
    return bytes(rec)


def _neogeocd_spr(c1: bytes, c2: bytes) -> bytes:
    """Convert cartridge C-ROM planes to Neo Geo CD .SPR interleaved words."""
    if len(c1) != len(c2) or len(c1) % 64:
        raise ValueError('Invalid Neo Geo C-ROM plane sizes')
    out = bytearray()
    for tile in range(len(c1) // 64):
        a = c1[tile * 64:(tile + 1) * 64]
        b = c2[tile * 64:(tile + 1) * 64]
        for i in range(0, 64, 2):
            out += bytes((a[i + 1], a[i], b[i + 1], b[i]))
    return bytes(out)


def _build_neogeocd_cue(output_cue: Path, build_dir: Path, source_path: Path,
                        pcode_bytes: bytes, config=None) -> Path:
    """Build a native AOT Neo Geo CD PRG/FIX/SPR/Z80/PCM ISO9660 CUE/BIN.

    The runtime is the same freestanding 68000 AOT core used by the cartridge
    Neo Geo port, linked as a RAM-loaded CD PRG with the Neo Geo CD header.
    """
    import hashlib
    import json
    import shutil
    import subprocess
    from native_aot import generate, parse_pcode, required_array_cells, feature_defines
    from make_console_assets import compile_assets
    from pack_neogeo import srom_font, crom_images, null_sound_driver
    from build_port import Config

    if config is None:
        config = Config(ROOT / 'maco.config')
    build_dir.mkdir(parents=True, exist_ok=True)
    program = parse_pcode(pcode_bytes)
    cells = max(1, required_array_cells(program))
    caps = set(PHASE1_CAPS)
    code, program, translator = generate(pcode_bytes, 'neogeocd', caps, 32,
                                          max_array_cells=512)
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    hw_defs = (
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define maco_set_video_mode maco_console_set_video_mode\n'
        '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_console_set_layer_affine\n'
        '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
    )
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 240\n#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
        '#define MACO_USE_STRINGS 1\n#define MACO_SCRIPT_MAP 0\n' +
        hw_defs +
        feature_defines(translator), encoding='ascii')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'neogeocd',
                                native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')
    try:
        namespace = source_path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_SAVE_NGH 0x{(save_id & 0x7fff) | 0x8000:04x}\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')

    exe = '.exe' if config.host == 'windows' else ''
    default_cc = '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc'
    cc = str(config.tool('console_m68k_cc', default_cc))
    cc_dir = Path(cc).parent
    objcopy = str(config.tool('console_m68k_objcopy',
                              str(cc_dir / ('objcopy' + exe)) if config.host == 'windows' else 'm68k-elf-objcopy'))
    libgcc = Path(config.path_value('console_m68k_libgcc', '.toolchain/sgdk/SGDK-master/lib/libgcc.a'))
    if config.host == 'windows' and not str(config.path_value('console_m68k_cc', '')).strip():
        cc_cmd = [cc, '-B' + str(cc_dir) + os.sep]
    else:
        cc_cmd = [cc, '-B' + str(cc_dir) + os.sep] if config.host == 'windows' else [cc]
    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    neogeo = ROOT / 'src/ports/neogeo'
    flags = ['-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
             '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
             '-DMACONDO_NATIVE_AOT', '-DMACONDO_NEOGEO', '-DMACONDO_CONSOLE_SAVE',
             '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
             '-DMACONDO_TARGET_PORT=69',
             '-I' + str(common / 'freestanding'), '-I' + str(build_dir),
             '-I' + str(native), '-I' + str(common), '-I' + str(neogeo)]
    sources = [build_dir / 'game_aot.c', native / 'maco_core.c', native / 'plat_console.c',
               neogeo / 'backend.c', neogeo / 'audio.c', common / 'raster.c',
               common / 'save.c', neogeo / 'storage.c', common / 'freestanding/memory.c']
    objects = []
    env = _mingw_env()
    for index, source in enumerate(sources):
        obj = build_dir / f'ngcd-{index}.o'
        subprocess.run([*cc_cmd, *flags, '-c', str(source), '-o', str(obj)],
                       cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        objects.append(obj)
    startup = build_dir / 'startup.o'
    subprocess.run([*cc_cmd, '-m68000', '-DMACONDO_NATIVE_AOT', '-I' + str(build_dir),
                    '-c', str(ROOT / 'src/ports/neogeocd/startup.S'), '-o', str(startup)],
                   cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    elf = build_dir / 'macondo.elf'
    subprocess.run([*cc_cmd, '-m68000', '-nostdlib', '-Wl,--gc-sections,-Map=' + str(build_dir / 'macondo.map'),
                    '-Wl,-T' + str(ROOT / 'src/ports/neogeo/link.ld'), '-o', str(elf),
                    str(startup), *map(str, objects), str(libgcc)],
                   cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    prg_path = build_dir / 'MACONDO.PRG'
    subprocess.run([objcopy, '-O', 'binary', str(elf), str(prg_path)],
                   cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    prg = bytearray(prg_path.read_bytes())
    if len(prg) > 1024 * 1024:
        raise ValueError(f'Neo Geo CD PRG exceeds the 1 MiB program limit ({len(prg)} bytes)')
    declared = 0x80000
    while declared < len(prg):
        declared <<= 1
    if declared > 1024 * 1024:
        raise ValueError('Neo Geo CD PRG size exceeds the 1 MiB header limit')
    if len(prg) < 0x10E:
        raise ValueError('Neo Geo CD PRG is too small')
    prg[0x10A:0x10E] = declared.to_bytes(4, 'big')
    prg_path.write_bytes(bytes(prg))

    # FIX tile data (128 KiB) and SPR tile data from the shared C-ROM packer.
    has_m7 = any(img.get('m7_floor_only') for img in resources['images'])
    if has_m7:
        c1, c2, tile_maps, _ = crom_images(resources['images'], include_maps=True, include_m7_dict=True)
    else:
        c1, c2, tile_maps = crom_images(resources['images'], include_maps=True)
    for image, tile_map in zip(resources['images'], tile_maps):
        expected = image.get('native_tile_map')
        if expected is not None and expected != tile_map:
            raise ValueError('Neo Geo CD asset tile remap differs from C-ROM order')
    spr = _neogeocd_spr(c1, c2)
    if len(spr) > 4 * 1024 * 1024:
        raise ValueError('Neo Geo CD SPR exceeds the 4 MiB sprite RAM')
    (build_dir / 'MACONDO.FIX').write_bytes(srom_font())
    (build_dir / 'MACONDO.SPR').write_bytes(spr)

    # Z80 sound driver and ADPCM-A sample memory.
    assembler = Path(config.tool('z80_asm', '.toolchain/sgdk/SGDK-master/bin/sjasm.exe'
                                 if config.host == 'windows' else 'sjasm'))
    z80_raw = build_dir / 'sound_driver.bin'
    if not assembler.is_file():
        raise ValueError(f'Missing Z80 assembler: {assembler}')
    subprocess.run([str(assembler), '-q', '-i' + str(build_dir),
                    str(neogeo / 'sound_driver.asm'), str(z80_raw)],
                   cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    z80 = z80_raw.read_bytes()
    if len(z80) < 0x69 or len(z80) > 0x10000 or z80[0] != 0xC3:
        raise ValueError('Invalid Neo Geo CD Z80 sound driver image')
    (build_dir / 'MACONDO.Z80').write_bytes(z80.ljust(0x10000, b'\0'))
    pcm = (build_dir / 'macondo-v1.bin').read_bytes()
    if len(pcm) > 1024 * 1024:
        raise ValueError('Neo Geo CD PCM exceeds the 1 MiB CD sample RAM')
    (build_dir / 'MACONDO.PCM').write_bytes(pcm)

    # Optional BIOS loading-screen PRG (all loading graphics disabled).
    logo = struct.pack('>HII', 0x0007, 0xFFFFFFFF, 0)
    for name in ('LOGO_J.PRG', 'LOGO_U.PRG', 'LOGO_E.PRG'):
        (build_dir / name).write_bytes(logo)
    (build_dir / 'ABS.TXT').write_bytes(b'Abstracted by SNK corporation\x1a')
    (build_dir / 'BIB.TXT').write_bytes(b'Bibliographiced by SNK corporation\x1a')
    (build_dir / 'CPY.TXT').write_bytes(b'Copyright by SNK corporation\x1a')
    ipl = (b'MACONDO.FIX,0,0\r\nMACONDO.SPR,0,0\r\nMACONDO.Z80,0,0\r\n'
           b'MACONDO.PCM,0,0\r\nMACONDO.PRG,0,0\r\n\x1a')
    (build_dir / 'IPL.TXT').write_bytes(ipl)

    xorriso = Path(config.path_value('xorrisofs',
                    '.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe'))
    if not xorriso.is_file():
        candidate = Path(str(xorriso) + '.exe')
        if candidate.is_file():
            xorriso = candidate
    if not xorriso.is_file():
        raise ValueError(f'Missing xorrisofs for Neo Geo CD: {xorriso}')
    files = ['MACONDO.FIX', 'MACONDO.SPR', 'MACONDO.Z80', 'MACONDO.PCM', 'MACONDO.PRG',
             'IPL.TXT', 'ABS.TXT', 'BIB.TXT', 'CPY.TXT',
             'LOGO_J.PRG', 'LOGO_U.PRG', 'LOGO_E.PRG']
    iso = build_dir / 'macondo.iso'
    subprocess.run([str(xorriso), '--norock', '-iso-level', '1', '-pad', '-N',
                    '-V', 'MACONDO', '-o', str(iso), *files],
                   cwd=build_dir, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    bin_path = output_cue.with_suffix('.bin')
    shutil.copyfile(iso, bin_path)
    output_cue.write_text(
        f'FILE "{bin_path.name}" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n',
        encoding='ascii')
    return output_cue


def _kosinski_decompress(src: bytes, offset: int, maxout: int = 0x8000) -> bytes:
    """Decompress a Sega Kosinski stream (used by the BIOS sub-CPU image)."""
    rp = offset
    wp = 0
    buf = bytearray()
    win = bytearray(0x2000)

    def read_byte() -> int:
        nonlocal rp
        if rp >= len(src):
            raise IndexError('truncated Kosinski stream')
        value = src[rp]
        rp += 1
        return value

    descriptor = read_byte() | (read_byte() << 8)
    bits_left = 16

    def pop_bit() -> int:
        nonlocal descriptor, bits_left
        value = descriptor & 1
        descriptor >>= 1
        bits_left -= 1
        if bits_left == 0:
            descriptor = read_byte() | (read_byte() << 8)
            bits_left = 16
        return value

    while True:
        if pop_bit():
            value = read_byte()
            buf.append(value)
            win[wp % 0x2000] = value
            wp += 1
        elif pop_bit():
            lo = read_byte()
            hi = read_byte()
            distance = (((hi & 0xF8) << 5) | lo)
            distance = (distance ^ 0x1FFF) + 1
            count = hi & 7
            if count:
                count += 2
            else:
                count = read_byte() + 1
                if count == 1:
                    break
                if count == 2:
                    continue
            for _ in range(count):
                value = win[(wp - distance) % 0x2000]
                buf.append(value)
                win[wp % 0x2000] = value
                wp += 1
        else:
            count = 2
            if pop_bit():
                count += 2
            if pop_bit():
                count += 1
            distance = (read_byte() ^ 0xFF) + 1
            for _ in range(count):
                value = win[(wp - distance) % 0x2000]
                buf.append(value)
                win[wp % 0x2000] = value
                wp += 1
        if len(buf) > maxout:
            raise ValueError('Kosinski stream too large')
    return bytes(buf)


def _extract_segacd_security_blob(bios: bytes) -> bytes:
    """Extract the region security program from a user-supplied Sega CD BIOS.

    The sub-CPU BIOS is Kosinski-compressed inside the 128 KiB boot ROM and
    contains the byte-for-byte reference copy of the disc security program
    (region US/EU/JP). We locate the compressed sub-CPU stream, decompress it
    and read the exact blob and length from its security compare routine. The
    blob is never stored in the repository; only the generated disc uses it.
    """
    import re
    marker = bytes.fromhex('4bf900a12001')
    pos = bios.find(marker)
    if pos < 0:
        raise ValueError('Sega CD BIOS does not contain the boot sequence marker')
    candidates = []
    for match in re.finditer(rb'\x41\xf9(....)', bios[pos:pos + 0x120], re.S):
        offset = int.from_bytes(match.group(1), 'big')
        if 0 < offset < len(bios):
            candidates.append(offset)
    seen = set()
    for offset in candidates:
        if offset in seen:
            continue
        seen.add(offset)
        try:
            out = _kosinski_decompress(bios, offset)
        except (IndexError, ValueError):
            continue
        if b'SEGADISC' not in out:
            continue
        for match in re.finditer(rb'\x43\xfa(..)\x30\x3c(..)\xb3\x48\x56\xc8\xff\xfc', out, re.S):
            disp = int.from_bytes(match.group(1), 'big', signed=True)
            count = int.from_bytes(match.group(2), 'big')
            start = match.start() + 2 + disp
            size = (count + 1) * 2
            if 0 <= start and start + size <= len(out):
                return bytes(out[start:start + size])
    raise ValueError('Sega CD security program not found in the supplied BIOS')


def _segacd_bios_bytes(config=None) -> bytes:
    candidates = []
    env_bios = os.environ.get('MACONDO_SEGACD_BIOS', '').strip()
    if env_bios:
        candidates.append(Path(env_bios))
    if config is not None:
        try:
            value = config.value('segacd_bios', '').strip()
        except Exception:
            value = ''
        if value:
            path = Path(value)
            candidates.append(path if path.is_absolute() else ROOT / path)
    try:
        import emulator_paths
        system_dir = emulator_paths.system_dir()
        for name in ('bios_CD_U.bin', 'bios_CD_E.bin', 'bios_CD_J.bin'):
            candidates.append(system_dir / name)
    except Exception:
        pass
    for path in candidates:
        if path.is_file() and path.stat().st_size >= 0x10000:
            try:
                return path.read_bytes()
            except OSError:
                continue
    raise ValueError(
        'Sega CD BIOS not found: place a legal bios_CD_U.bin / bios_CD_E.bin / '
        'bios_CD_J.bin in the configured RetroArch system/ directory or set '
        'segacd_bios in maco.config')


def _iso9660_find_file(iso: bytes, target: str) -> tuple[int, int]:
    sector = 2048
    pvd = iso[16 * sector:17 * sector]
    if len(pvd) < sector or pvd[1:6] != b'CD001':
        raise ValueError('missing ISO9660 primary volume descriptor')
    rec_len = pvd[156]
    rec = pvd[156:156 + rec_len]
    if not rec:
        raise ValueError('missing ISO9660 root directory record')
    root_lba = int.from_bytes(rec[2:6], 'little')
    root_size = int.from_bytes(rec[10:14], 'little')
    want = target.upper()

    def walk(lba: int, size: int):
        data = iso[lba * sector:lba * sector + size]
        pos = 0
        while pos + 33 <= len(data):
            length = data[pos]
            if length == 0:
                pos = (pos // sector + 1) * sector
                continue
            if pos + length > len(data):
                break
            name_len = data[pos + 32]
            raw_name = data[pos + 33:pos + 33 + name_len]
            if raw_name == b'\x00':
                name = '.'
            elif raw_name == b'\x01':
                name = '..'
            else:
                name = raw_name.decode('ascii', 'replace').split(';')[0].upper()
            extent = int.from_bytes(data[pos + 2:pos + 6], 'little')
            file_size = int.from_bytes(data[pos + 10:pos + 14], 'little')
            flags = data[pos + 25]
            if name == want and not (flags & 2):
                return extent, file_size
            if (flags & 2) and name not in ('.', '..'):
                found = walk(extent, file_size)
                if found:
                    return found
            pos += length
        return None

    result = walk(root_lba, root_size)
    if not result:
        raise ValueError(f'{target} not found in ISO9660 image')
    return result


def _externalize_segacd_assets(header: str) -> tuple[str, bytes, int]:
    """Move Genesis static const asset arrays out of maco_assets.h into ASSETS.BIN.

    Returns ``(new_header, assets_blob, wordram_offset)`` where ``assets_blob``
    is loaded near the top of 256 KiB Word RAM (0x200000 + wordram_offset).
    """
    import re
    pattern = re.compile(
        r'static\s+const\s+(uint8_t|uint16_t|uint32_t)\s+(\w+)\s*\[\d+\]\s*=\s*\{([^}]*)\};',
        re.S)
    blob = bytearray()
    entries: list[tuple[int, int, str, str, int]] = []
    for m in pattern.finditer(header):
        ctype, name, body = m.group(1), m.group(2), m.group(3)
        align = 4 if ctype == 'uint32_t' else 2 if ctype == 'uint16_t' else 1
        blob.extend(b'\x00' * ((-len(blob)) % align))
        off = len(blob)
        nums = [int(tok, 0) for tok in re.findall(r'-?(?:0[xX][0-9a-fA-F]+|\d+)', body)]
        fmt = {'uint8_t': 'B', 'uint16_t': 'H', 'uint32_t': 'I'}[ctype]
        mask = {'uint8_t': 0xFF, 'uint16_t': 0xFFFF, 'uint32_t': 0xFFFFFFFF}[ctype]
        blob.extend(struct.pack('>' + str(len(nums)) + fmt, *(v & mask for v in nums)))
        entries.append((m.start(), m.end(), ctype, name, off))
    if not blob:
        return header, b'', 0x40000
    assets_sectors = (len(blob) + 2047) // 2048
    wordram_offset = 0x40000 - assets_sectors * 2048
    if wordram_offset < 0x1000:
        raise ValueError(f'Sega CD ASSETS.BIN exceeds Word RAM ({len(blob):,} bytes)')
    main_base = 0x200000 + wordram_offset
    out = []
    pos = 0
    for start, end, ctype, name, off in entries:
        out.append(header[pos:start])
        out.append(f'#define {name} ((const {ctype} *)0x{main_base + off:06X}u)')
        pos = end
    out.append(header[pos:])
    return ''.join(out), bytes(blob), wordram_offset


def _build_segacd_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes, config) -> tuple[bytes, bytes, int, bytes, bool]:
    """Compile the native Genesis AOT game as a freestanding Sega CD payload.
    Returns (payload, assets_blob, wordram_offset, stamps_blob, is_asic_mode7)."""
    from native_aot import generate, feature_defines, PORT_IDS
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    from make_genesis_mode7_assets import has_mode7_assets, build_mode7_assets

    genesis_pcode = bytearray(pcode_bytes)
    genesis_pcode[6] = PORT_IDS['genesis']
    code, program, translator = generate(
        bytes(genesis_pcode), 'genesis',
        {'text', 'tilemap', 'background', 'audio', 'fade', 'random', 'strings', 'script_map'},
        32, max_array_cells=1024)
    is_asic = has_mode7_assets(program.assets, source_path)
    (build_dir / 'game.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 224\n#define MACO_CAM_Y 16\n#define MACONDO_LOW_RESOURCE 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
        f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
        + ('#define MACO_GEN_MODE7 1\n'
           '#define MACO_SCD_ASIC 1\n'
           '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
           '#define MACO_HAS_HW_SPRITE_EX 1\n'
           '#define maco_set_layer_affine maco_gen_set_layer_affine\n'
           '#define maco_draw_sprite_ex maco_gen_draw_sprite_ex\n'
           '#define MACO_HAS_HW_VIDEO_MODE 1\n'
           '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
           '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
           '#define MACO_HAS_HW_BLEND 1\n'
           '#define MACO_HAS_HW_WINDOW 1\n'
           '#define MACO_HAS_HW_AUDIO_PAN 1\n'
           '#define maco_set_video_mode maco_gen_set_video_mode\n'
           '#define maco_set_layer_scroll maco_gen_set_layer_scroll\n'
           '#define maco_set_hdma_effect maco_gen_set_hdma_effect\n'
           '#define maco_set_blend maco_gen_set_blend\n'
           '#define maco_set_window maco_gen_set_window\n'
           '#define maco_set_audio_pan maco_genesis_set_audio_pan\n' if is_asic else '')
        + feature_defines(translator), encoding='ascii')
    local_tones = sorted((source_path.parent / 'assets').rglob('*.m8t')) \
        if (source_path.parent / 'assets').is_dir() else []
    assets = []
    for ident, kind, rel in program.assets:
        if kind in (2, 6) and rel.lower().endswith('.wav'):
            tone = rel[:-4] + '.m8t'
            if (ROOT / rel).is_file() and (ROOT / tone).is_file():
                rel = tone
            elif (source_path.parent / rel).is_file() and (source_path.parent / tone).is_file():
                rel = tone
            elif local_tones:
                stem = Path(rel).stem.lower()
                exact = [p for p in local_tones if p.stem.lower() == stem]
                if exact:
                    rel = exact[0].relative_to(source_path.parent).as_posix()
                else:
                    fuzzy = [p for p in local_tones
                             if p.stem.lower() in stem or stem in p.stem.lower()]
                    if fuzzy:
                        rel = fuzzy[0].relative_to(source_path.parent).as_posix()
        assets.append((ident, kind, rel))
    if is_asic:
        raw_assets_h, stamps_blob = build_mode7_assets(assets, source_path, segacd_asic=True)
    else:
        raw_assets_h = build_assets(assets, source_path, 'genesis', SKY_DEFAULT, 16,
                                    map_overlay=translator.uses_map_overlay or translator.uses_script_map)
        stamps_blob = b''
    ext_assets_h, assets_blob, wordram_offset = _externalize_segacd_assets(raw_assets_h)
    (build_dir / 'maco_assets.h').write_text(ext_assets_h, encoding='ascii')

    exe = '.exe' if config.host == 'windows' else ''
    default_cc = '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc'
    cc = str(config.tool('console_m68k_cc', default_cc))
    if not Path(cc).is_absolute() and (ROOT / cc).exists():
        cc = str(ROOT / cc)
    cc_dir = Path(cc).parent
    objcopy = str(config.tool('console_m68k_objcopy',
                              str(cc_dir / ('objcopy' + exe)) if config.host == 'windows' else 'm68k-elf-objcopy'))
    if not Path(objcopy).is_absolute() and (ROOT / objcopy).exists():
        objcopy = str(ROOT / objcopy)
    libgcc = Path(str(config.path_value('console_m68k_libgcc',
                                        '.toolchain/sgdk/SGDK-master/lib/libgcc.a')))
    if not libgcc.is_absolute():
        libgcc = ROOT / libgcc
    if not Path(cc).is_file():
        raise ValueError(f'Missing 68000 compiler for Sega CD: {cc}')
    cc_cmd = [cc, '-B' + str(cc_dir) + os.sep] if config.host == 'windows' else [cc]
    env = _mingw_env()
    if config.host == 'windows':
        env['PATH'] = str(cc_dir) + os.pathsep + env.get('PATH', '')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    segacd = ROOT / 'src/ports/segacd'
    flags = [
        '-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_TARGET_PORT=70',
        '-I' + str(build_dir), '-I' + str(segacd),
        '-I' + str(common / 'freestanding'), '-I' + str(native),
    ]
    sources = [
        build_dir / 'game.c',
        native / 'maco_core.c',
        native / 'plat_genesis.c',
        segacd / 'plat_segacd.c',
        common / 'freestanding' / 'memory.c',
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'segacd-{index}.o'
        result = subprocess.run([*cc_cmd, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Sega CD compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace') + result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)
    startup = build_dir / 'segacd-startup.o'
    result = subprocess.run([*cc_cmd, '-m68000', '-DMACONDO_NATIVE_AOT', '-c',
                             str(segacd / 'startup.S'), '-o', str(startup)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Sega CD startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace') + result.stdout.decode('utf-8', 'replace'))
    elf = build_dir / 'macondo.elf'
    ld_script = segacd / ('payload_asic.ld' if is_asic else 'payload.ld')
    link = [*cc_cmd, '-m68000', '-nostdlib',
            '-Wl,--gc-sections,-Map=' + str(build_dir / 'macondo.map'),
            '-Wl,-T' + str(ld_script), '-o', str(elf),
            str(startup), *map(str, objects)]
    if libgcc.is_file():
        link.append(str(libgcc))
    result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Sega CD link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') + result.stdout.decode('utf-8', 'replace'))
    payload_path = build_dir / 'MACONDO.BIN'
    result = subprocess.run([objcopy, '-O', 'binary', str(elf), str(payload_path)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Sega CD objcopy failed:\n' + result.stderr.decode('utf-8', 'replace'))
    payload = payload_path.read_bytes()
    payload_base = 0x0E000 if is_asic else 0
    if payload_base + len(payload) > wordram_offset:
        raise ValueError(f'Sega CD payload ({len(payload):,} B at 0x{payload_base:X}) overlaps ASSETS.BIN at 0x{wordram_offset:X}')
    return payload, assets_blob, wordram_offset, stamps_blob, is_asic


def _build_segacd_cue(output_cue: Path, build_dir: Path, source_path: Path,
                      pcode_bytes: bytes, config=None) -> Path:
    """Build a bootable Sega CD / Mega-CD CUE/BIN with native AOT runtime.

    Layout: sector 0 holds the System ID, Mega Drive header, region security
    program extracted from the local legal BIOS, then our main-CPU IP loader;
    disc 0x1000 holds the sub-CPU SP loader; the native game payload lives in
    an ISO9660 file loaded to 256 KiB Word RAM through CD BIOS calls.
    """
    import shutil
    from build_port import Config

    if config is None:
        config = Config(ROOT / 'maco.config')
    build_dir.mkdir(parents=True, exist_ok=True)
    blob = _extract_segacd_security_blob(_segacd_bios_bytes(config))
    region = {0x64: 'E', 0xA1: 'J'}.get(blob[0x0B], 'U') if len(blob) > 0x0B else 'U'

    payload, assets_blob, wordram_offset, stamps_blob, is_asic = _build_segacd_payload(build_dir, source_path, pcode_bytes, config)
    (build_dir / 'MACONDO.BIN').write_bytes(payload)
    iso_inputs = ['MACONDO.BIN']
    if assets_blob:
        (build_dir / 'ASSETS.BIN').write_bytes(assets_blob)
        iso_inputs.append('ASSETS.BIN')
    if stamps_blob:
        (build_dir / 'STAMPS.BIN').write_bytes(stamps_blob)
        iso_inputs.append('STAMPS.BIN')

    xorriso = Path(config.path_value(
        'xorrisofs', '.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe'))
    if not xorriso.is_file():
        candidate = Path(str(xorriso) + '.exe')
        if candidate.is_file():
            xorriso = candidate
    if not xorriso.is_file():
        raise ValueError(f'Missing xorrisofs for Sega CD: {xorriso}')
    iso_path = build_dir / 'macondo.iso'
    xorriso_env = _mingw_env()
    xorriso_env['PATH'] = str(xorriso.parent) + os.pathsep + xorriso_env.get('PATH', '')
    result = subprocess.run(
        [str(xorriso), '--norock', '-iso-level', '1', '-pad', '-N',
         '-V', 'MACONDO', '-o', str(iso_path), *iso_inputs],
        cwd=build_dir, env=xorriso_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('xorrisofs failed for Sega CD:\n' +
                         result.stderr.decode('utf-8', 'replace') + result.stdout.decode('utf-8', 'replace'))
    iso = bytearray(iso_path.read_bytes())
    payload_lba, payload_size = _iso9660_find_file(bytes(iso), 'MACONDO.BIN')
    if payload_size != len(payload):
        raise ValueError(f'ISO9660 payload size mismatch: {payload_size} != {len(payload)}')
    payload_sectors = (len(payload) + 2047) // 2048
    if assets_blob:
        assets_lba, assets_size = _iso9660_find_file(bytes(iso), 'ASSETS.BIN')
        if assets_size != len(assets_blob):
            raise ValueError(f'ISO9660 ASSETS.BIN size mismatch: {assets_size} != {len(assets_blob)}')
        assets_sectors = (len(assets_blob) + 2047) // 2048
    else:
        assets_lba, assets_sectors = 0, 0
    if stamps_blob:
        stamps_lba, stamps_size = _iso9660_find_file(bytes(iso), 'STAMPS.BIN')
        if stamps_size != len(stamps_blob):
            raise ValueError(f'ISO9660 STAMPS.BIN size mismatch: {stamps_size} != {len(stamps_blob)}')
        stamps_sectors = (len(stamps_blob) + 2047) // 2048
    else:
        stamps_lba, stamps_sectors = 0, 0
    assets_sub_addr = 0x080000 + wordram_offset

    sp_name = 'sp_loader_asic.asm' if is_asic else 'sp_loader.asm'
    assets_h_text = (build_dir / 'maco_assets.h').read_text(encoding='ascii') if (build_dir / 'maco_assets.h').is_file() else ''
    scd_h32 = is_asic and ('#define MACO_GEN_SKY_TILE_W 32' in assets_h_text)
    asic_hdot, asic_vdot, asic_vcell = (256, 72, 8) if scd_h32 else (320, 136, 16)
    sp_source = (ROOT / 'src/ports/segacd' / sp_name).read_text(encoding='ascii')
    sp_source = (sp_source.replace('__PAYLOAD_LBA__', str(payload_lba))
                          .replace('__PAYLOAD_SECTORS__', str(payload_sectors))
                          .replace('__ASSETS_LBA__', str(assets_lba))
                          .replace('__ASSETS_SECTORS__', str(assets_sectors))
                          .replace('__ASSETS_SUB_ADDR__', f'0x{assets_sub_addr:06X}')
                          .replace('__STAMPS_LBA__', str(stamps_lba))
                          .replace('__STAMPS_SECTORS__', str(stamps_sectors))
                          .replace('__ASIC_HDOT__', str(asic_hdot))
                          .replace('__ASIC_VDOT__', str(asic_vdot))
                          .replace('__ASIC_VCELL__', str(asic_vcell)))
    sp_asm = build_dir / 'segacd_sp.asm'
    sp_asm.write_text(sp_source, encoding='ascii')
    sp_bytes = _naken_assemble(sp_asm, build_dir, config=config)
    if len(sp_bytes) > 0x7000:
        raise ValueError(f'Sega CD SP loader exceeds 28 KiB ({len(sp_bytes)} bytes)')

    ip_org = 0xFF0000 + len(blob)
    entry_addr = 0x20E000 if is_asic else 0x200000
    ip_source = (ROOT / 'src/ports/segacd/ip_loader.asm').read_text(encoding='ascii')
    ip_source = (ip_source.replace('__IP_ORG__', f'0x{ip_org:06X}')
                          .replace('__ENTRY_ADDR__', f'0x{entry_addr:06X}'))
    ip_asm = build_dir / 'segacd_ip.asm'
    ip_asm.write_text(ip_source, encoding='ascii')
    ip_bytes = _naken_assemble(ip_asm, build_dir, config=config)
    max_ip = 0x1000 - (0x200 + len(blob))
    if len(ip_bytes) > max_ip:
        raise ValueError(f'Sega CD IP loader exceeds boot area ({len(ip_bytes)} > {max_ip} bytes)')

    boot = bytearray(0x8000)
    sec0 = memoryview(boot)[0:2048]
    sec0[0x000:0x010] = b'SEGADISCSYSTEM  '
    sec0[0x010:0x01C] = b'MACONDO\x00' + b' ' * 4
    struct.pack_into('>HH', sec0, 0x01C, 0x0100, 0x0001)
    sec0[0x020:0x02C] = b'SEGAOS\x00' + b' ' * 5
    struct.pack_into('>HH', sec0, 0x02C, 0x0001, 0x0000)
    struct.pack_into('>IIIIIIII', sec0, 0x030,
                     0x00000800, 0x00000800, 0, 0,
                     0x00001000, 0x00007000, 0, 0)
    sec0[0x050:0x060] = b'12172026        '
    for i in range(0x060, 0x100):
        sec0[i] = 0x20
    title = ''.join(c if 32 <= ord(c) < 127 else ' ' for c in source_path.stem.upper())[:48].encode('ascii')
    sec0[0x100:0x110] = b'SEGA MEGA DRIVE '
    sec0[0x110:0x120] = b'(C)MACONDO 2026 '
    sec0[0x120:0x150] = title.ljust(48, b' ')
    sec0[0x150:0x180] = title.ljust(48, b' ')
    sec0[0x180:0x190] = b'GM 00000000-00  '
    sec0[0x190:0x1A0] = b'J6              '
    for i in range(0x1A0, 0x1F0):
        sec0[i] = 0x20
    sec0[0x1F0:0x200] = (region + ' ' * 15).encode('ascii')
    boot[0x200:0x200 + len(blob)] = blob
    ip_offset = 0x200 + len(blob)
    boot[ip_offset:ip_offset + len(ip_bytes)] = ip_bytes
    boot[0x1000:0x1000 + len(sp_bytes)] = sp_bytes
    iso[0:0x8000] = boot
    minimum = 150 * 2048
    if len(iso) < minimum:
        iso.extend(b'\x00' * (minimum - len(iso)))

    bin_path = output_cue.with_suffix('.bin')
    bin_path.write_bytes(bytes(iso))
    output_cue.write_text(
        f'FILE "{bin_path.name}" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n',
        encoding='ascii')
    return output_cue


def _build_atarist_payload(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                           config, external_assets: bool = False) -> bytes:
    """Compile the native AOT game as a freestanding Atari ST m68k payload."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header

    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    code, program, translator = generate(pcode_bytes, 'atarist', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('Atari ST native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 200\n'
        '#define MACO_CAM_Y 40\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n' +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, 'atarist',
                               native_maps=True, external_assets=external_assets)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    exe = '.exe' if config.host == 'windows' else ''
    default_cc = '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc'
    cc = str(config.tool('console_m68k_cc', default_cc))
    if not Path(cc).is_absolute() and (ROOT / cc).exists():
        cc = str(ROOT / cc)
    cc_dir = Path(cc).parent
    objcopy = str(config.tool('console_m68k_objcopy',
                              str(cc_dir / ('objcopy' + exe)) if config.host == 'windows' else 'm68k-elf-objcopy'))
    if not Path(objcopy).is_absolute() and (ROOT / objcopy).exists():
        objcopy = str(ROOT / objcopy)
    libgcc = Path(str(config.path_value('console_m68k_libgcc',
                                        '.toolchain/sgdk/SGDK-master/lib/libgcc.a')))
    if not libgcc.is_absolute():
        libgcc = ROOT / libgcc
    if not Path(cc).is_file():
        raise ValueError(f'Missing 68000 compiler for Atari ST: {cc}')
    cc_cmd = [cc, '-B' + str(cc_dir) + os.sep] if config.host == 'windows' else [cc]
    env = _mingw_env()
    if config.host == 'windows':
        env['PATH'] = str(cc_dir) + os.pathsep + env.get('PATH', '')

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/atarist'
    flags = [
        '-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-fno-strict-aliasing',
        '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
        *(['-DMACONDO_DISC_EXTERNAL_ASSETS'] if external_assets else []),
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_ATARIST', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=71',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(common / 'freestanding'), '-I' + str(native),
        '-I' + str(common), '-I' + str(port_dir),
    ]
    sources = [
        build_dir / 'game_aot.c',
        native / 'maco_core.c',
        native / 'plat_console.c',
        port_dir / 'backend.c',
        port_dir / 'audio.c',
        port_dir / 'storage.c',
        common / 'save.c',
        common / 'freestanding/memory.c',
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'st-{index}.o'
        result = subprocess.run([*cc_cmd, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Atari ST compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace') +
                             result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)
    startup = build_dir / 'st-startup.o'
    result = subprocess.run([*cc_cmd, '-m68000', '-DMACONDO_NATIVE_AOT', '-c',
                             str(port_dir / 'startup.S'), '-o', str(startup)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Atari ST startup assemble failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    elf = build_dir / 'macondo.elf'
    link = [*cc_cmd, '-m68000', '-nostdlib',
            '-Wl,--gc-sections,-Map=' + str(build_dir / 'macondo.map'),
            '-Wl,-T' + str(port_dir / 'link.ld'), '-o', str(elf),
            str(startup), *map(str, objects)]
    if libgcc.is_file():
        link.append(str(libgcc))
    result = subprocess.run(link, cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Atari ST link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload_path = build_dir / 'MACONDO.BIN'
    result = subprocess.run([objcopy, '-O', 'binary', str(elf), str(payload_path)],
                            cwd=build_dir, env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('Atari ST objcopy failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    payload = payload_path.read_bytes()
    if not payload:
        raise ValueError('Atari ST payload is empty')
    if len(payload) > 0x6B000:
        raise ValueError(f'Atari ST payload is too large ({len(payload)} bytes)')
    return payload


def _build_atarist_st(output_st: Path, build_dir: Path, source_path: Path,
                      pcode_bytes: bytes, config=None) -> Path:
    from build_port import Config
    if config is None:
        config = Config(ROOT / 'maco.config')
    build_dir.mkdir(parents=True, exist_ok=True)
    ST_SIZE = 80 * 2 * 9 * 512  # 737,280 bytes (720 KiB DS/DD Atari ST floppy)
    max_sectors = 80 * 2 * 9 - 9
    force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
    spill = force_spill
    payload = None
    if not force_spill:
        try:
            payload = _build_atarist_payload(build_dir, source_path, pcode_bytes, config)
            if (len(payload) + 511) // 512 > max_sectors:
                spill = True
        except ValueError as err:
            msg = str(err).lower()
            if any(k in msg for k in ('too large', 'overlaps', 'region `ram\' overflowed', 'ram overflowed')):
                spill = True
            else:
                raise
    if not spill:
        payload_sectors = (len(payload) + 511) // 512
        template = (ROOT / 'src/ports/atarist/boot.asm').read_text(encoding='ascii')
        boot_asm = build_dir / 'boot_generated.asm'
        boot_asm.write_text(template.replace('@PAYLOAD_SECTORS@', str(payload_sectors)),
                            encoding='ascii')
        boot = _naken_assemble(boot_asm, build_dir, config=config)
        if len(boot) > 510:
            raise ValueError(f'Atari ST boot sector exceeds 510 bytes ({len(boot)})')
        disk = bytearray(ST_SIZE)
        disk[:len(boot)] = boot
        words_sum = sum(struct.unpack_from('>H', disk, i)[0] for i in range(0, 510, 2))
        struct.pack_into('>H', disk, 510, (0x1234 - words_sum) & 0xFFFF)
        payload_offset = 9 * 512
        disk[payload_offset:payload_offset + len(payload)] = payload
        output_st.write_bytes(bytes(disk))
        return output_st

    print('[Atari ST] Game exceeds embedded 428 KiB RAM budget; switching automatically to disk-externalized ST assets.')
    spill_dir = build_dir / 'spill'
    spill_dir.mkdir(parents=True, exist_ok=True)
    payload = _build_atarist_payload(spill_dir, source_path, pcode_bytes, config, external_assets=True)
    cd_dir = spill_dir / 'cd'
    gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
    tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
    payload_sectors = (len(payload) + 511) // 512
    gfx_sectors = (len(gfx_blob) + 511) // 512
    tones_sectors = (len(tones_blob) + 511) // 512
    total_sectors = payload_sectors + gfx_sectors + tones_sectors
    if total_sectors > max_sectors:
        raise ValueError(
            f'Atari ST spilled image needs {total_sectors} sectors ({total_sectors * 512:,} B), '
            f'exceeding the 720 KiB floppy ({max_sectors} payload sectors).')
    arena_bytes = (gfx_sectors + tones_sectors) * 512
    template = (ROOT / 'src/ports/atarist/boot_spill.asm').read_text(encoding='ascii')
    boot_asm = spill_dir / 'boot_spill_generated.asm'
    boot_asm.write_text(
        template.replace('@PAYLOAD_SECTORS@', str(payload_sectors))
                .replace('@ARENA_BYTES@', str(arena_bytes))
                .replace('@GFX_SECTORS@', str(gfx_sectors))
                .replace('@GFX_BYTES@', str(len(gfx_blob)))
                .replace('@TONES_SECTORS@', str(tones_sectors))
                .replace('@TONES_BYTES@', str(len(tones_blob))),
        encoding='ascii')
    boot = _naken_assemble(boot_asm, spill_dir, config=config)
    if len(boot) > 510:
        raise ValueError(f'Atari ST spillover boot sector exceeds 510 bytes ({len(boot)})')
    disk = bytearray(ST_SIZE)
    disk[:len(boot)] = boot
    words_sum = sum(struct.unpack_from('>H', disk, i)[0] for i in range(0, 510, 2))
    struct.pack_into('>H', disk, 510, (0x1234 - words_sum) & 0xFFFF)
    payload_offset = 9 * 512
    gfx_offset = payload_offset + payload_sectors * 512
    tones_offset = gfx_offset + gfx_sectors * 512
    disk[payload_offset:payload_offset + len(payload)] = payload
    disk[gfx_offset:gfx_offset + len(gfx_blob)] = gfx_blob
    disk[tones_offset:tones_offset + len(tones_blob)] = tones_blob
    output_st.write_bytes(bytes(disk))
    print(f'[Atari ST] Spilled ST: code {len(payload):,} B + GRAPHICS.BIN {len(gfx_blob):,} B + TONES.BIN {len(tones_blob):,} B')
    return output_st


def _build_sega32x_rom(output_32x: Path, build_dir: Path, source_path: Path,
                       pcode_bytes: bytes, config=None) -> Path:
    """Build the selected game with the native Genesis backend and wrap it as
    a Sega 32X ROM (32X header + MARS check word).

    The 32X is backward-compatible with Mega Drive/Genesis software, so the
    existing SGDK native AOT runtime (sprites, TMS/tilemaps, text, scroll,
    input and audio) runs on the MD side instead of the old empty SH-2 stub.
    """
    from build_port import Config
    from build_native_genesis import build as build_native_genesis
    from native_aot import generate, PORT_IDS
    from make_genesis_mode7_assets import has_mode7_assets
    if config is None:
        config = Config(ROOT / 'maco.config')
    # The Genesis AOT translator validates that the intermediate target id is
    # Genesis; rewrite the header byte (offset 6) only for this sub-build.
    genesis_pcode = bytearray(pcode_bytes)
    genesis_pcode[6] = PORT_IDS['genesis']
    # Mode 7 games run natively on Dual Hitachi SH-2 @ 23 MHz (256-color 8bpp MARS framebuffer).
    _, probe_prog, _ = generate(
        bytes(genesis_pcode), 'genesis',
        {'text', 'tilemap', 'background', 'audio', 'fade', 'random', 'strings', 'script_map'},
        32, max_array_cells=1024)
    if has_mode7_assets(probe_prog.assets, source_path):
        from build_sega32x_sh2 import build_sega32x_sh2_rom
        return build_sega32x_sh2_rom(output_32x, build_dir, source_path, pcode_bytes, config)
    pcode_file = build_dir / 'sega32x.pcode'
    pcode_file.write_bytes(bytes(genesis_pcode))
    genesis_rom = build_dir / 'sega32x_genesis.bin'

    def run(args, cwd, env=None):
        subprocess.run([str(arg) for arg in args], cwd=cwd, env=env, check=True)

    build_native_genesis(config, source_path, pcode_file, genesis_rom, run)
    rom_bytes = bytearray(genesis_rom.read_bytes())
    ROM_SIZE = max(512 * 1024, 1 << max(0, (len(rom_bytes) - 1).bit_length()))
    if len(rom_bytes) < ROM_SIZE:
        rom_bytes.extend(b'\xff' * (ROM_SIZE - len(rom_bytes)))
    elif len(rom_bytes) > ROM_SIZE:
        rom_bytes = rom_bytes[:ROM_SIZE]
    # Mega Drive/32X ROM header: keep the Genesis vector table and code
    # (0x000-0x3FF except the header fields below). Do not overwrite code at
    # 0x800 with an SH-2 stub; the 32X header alone boots the MD program in
    # PicoDrive and BlastEm while preserving all game code/data.
    rom_bytes[0x100:0x110] = b'SEGA 32X        '
    rom_bytes[0x110:0x120] = b'(C)MACONDO 2026 '
    rom_bytes[0x3C0:0x3D0] = b'MARS CHECK MODE '
    struct.pack_into('>II', rom_bytes, 0x1A0, 0x00000000, ROM_SIZE - 1)
    csum = sum(struct.unpack_from('>H', rom_bytes, i)[0]
               for i in range(0x200, ROM_SIZE, 2)) & 0xFFFF
    struct.pack_into('>H', rom_bytes, 0x18E, csum)
    output_32x.write_bytes(bytes(rom_bytes))
    return output_32x


def build_phase1_port(port: str, source_path: Path, pcode_bytes: bytes, output_path: Path, config=None) -> Path:
    """Build a Phase 1 port with AOT translation and deduplicated console assets."""
    source_path = Path(source_path).resolve()
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix=f'maco-{port}-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        if port not in ('sega32x', 'neogeocd', 'segacd', 'atarist'):
            # These ports run their own native AOT pipelines.
            _prepare_aot_and_assets(port, source_path, pcode_bytes, build_dir)
        if port == 'neogeocd':
            return _build_neogeocd_cue(output_path, build_dir, source_path, pcode_bytes, config=config)
        if port == 'segacd':
            return _build_segacd_cue(output_path, build_dir, source_path, pcode_bytes, config=config)
        if port == 'atarist':
            return _build_atarist_st(output_path, build_dir, source_path, pcode_bytes, config=config)
        if port == 'sega32x':
            return _build_sega32x_rom(output_path, build_dir, source_path, pcode_bytes, config=config)
    raise ValueError(f'Unknown Phase 1 port: {port}')
