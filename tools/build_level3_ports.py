#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Level 3 ports from ``documentation/ports que faltan - arquitectura final.txt``.

  - pico      Sega Pico (68000 + Mega Drive VDP with SN76489 PSG, no Z80/YM2612)
              -> .bin cartridge. Reuses the native Genesis SGDK runtime
              (``plat_genesis.c`` built with ``MACO_PICO``): same AOT
              translator, same 4bpp assets, PSG tone music/effects. Only the
              input (Pico I/O at $800003) and the ROM header ("SEGA PICO")
              differ.
  - c128      Commodore 128 in C128 mode (8502, VIC-IIe 40 columns, SID)
              -> .prg at $1C01. Reuses the C64 runtime (``plat_c64.c`` with
              ``MACO_C128``) linked with the cc65 c128 target and
              ``src/ports/c64/c128-game.cfg``; handles the MMU ROM overlay at
              $C000 and uses 2 MHz FAST mode in the vertical border.
"""
from __future__ import annotations

import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LEVEL3_PORTS = ('pico', 'c128')
PICO_MIN_ROM = 128 * 1024
PICO_MAX_ROM = 4 * 1024 * 1024


def validate_pico_rom(data, BuildError):
    """The Pico header marks the cart with " PICO " at 0x100 (PicoDrive and
    MAME detect the machine from it). Checks: size, header, reset vector."""
    if len(data) < PICO_MIN_ROM or len(data) > PICO_MAX_ROM or len(data) & 1:
        raise BuildError(f'Sega Pico ROM must be 128 KiB..4 MiB, got {len(data)} bytes')
    if b' PICO ' not in data[0x100:0x110]:
        raise BuildError('Sega Pico ROM header at 0x100 does not contain "SEGA PICO"')
    entry = struct.unpack_from('>I', data, 4)[0]
    if not 0x200 <= entry < len(data):
        raise BuildError(f'Sega Pico reset vector 0x{entry:X} is outside the ROM')
    return {'rom_used': len(data), 'entry': entry}


def build_pico(config, source, pcode, output, run, BuildError):
    from build_native_genesis import build as build_native_genesis
    from native_aot import PORT_IDS
    build = config.root / 'build/exports/pico-native'
    build.mkdir(parents=True, exist_ok=True)
    # The Genesis AOT translator validates the target id; the script itself
    # was preprocessed for the Pico (MACONDO_PICO), only the header changes.
    data = bytearray(pcode.read_bytes())
    data[6] = PORT_IDS['genesis']
    genesis_pcode = build / 'pico.pcode'
    genesis_pcode.write_bytes(bytes(data))
    md_rom = build / 'pico_md.bin'
    build_native_genesis(config, source, genesis_pcode, md_rom, run,
                         variant='pico', defines=('MACO_PICO',))
    rom = bytearray(md_rom.read_bytes())
    size = max(PICO_MIN_ROM, 1 << max(0, (len(rom) - 1).bit_length()))
    rom.extend(b'\xff' * (size - len(rom)))
    rom[0x100:0x110] = b'SEGA PICO       '
    rom[0x110:0x120] = b'(C)MACONDO 2026 '
    rom[0x1F0:0x200] = b'JUE' + b' ' * 13     # region field: Pico carts are J/U/E
    struct.pack_into('>II', rom, 0x1A0, 0, size - 1)
    checksum = sum(struct.unpack_from('>H', rom, i)[0] for i in range(0x200, size, 2)) & 0xFFFF
    struct.pack_into('>H', rom, 0x18E, checksum)
    info = validate_pico_rom(rom, BuildError)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(bytes(rom))
    print(f'Created Sega Pico ROM: {output} ({info["rom_used"]:,} bytes, entry 0x{info["entry"]:X})')


C128_LOAD = 0x1C01
C128_HIMEM = 0xC000


def validate_c128_prg(data, BuildError):
    """C128-mode PRG: load address $1C01 (BASIC 7 start), a BASIC stub with
    SYS, and everything below the VIC bank 3 window at $C000."""
    if len(data) < 16 or data[:2] != C128_LOAD.to_bytes(2, 'little'):
        raise BuildError('C128 PRG must load at $1C01 (cc65 c128 BASIC stub)')
    if C128_LOAD + len(data) - 2 > C128_HIMEM:
        raise BuildError(f'C128 PRG uses {len(data):,} bytes; it must end below $C000 '
                         '(VIC bank 3 holds screen, charset and sprites)')
    if 0x9E not in data[2:14]:   # BASIC token SYS
        raise BuildError('C128 PRG has no BASIC SYS stub')
    return {'prg_bytes': len(data), 'end': C128_LOAD + len(data) - 2}


def build_c128(config, source, pcode, output, run, BuildError):
    """Commodore 128 (C128 mode, 40 columns): the C64 native runtime
    (``plat_c64.c`` with ``MACO_C128``) linked with the cc65 c128 target."""
    import os
    import re
    import tempfile
    from build_port import require_file
    from native_aot import generate, feature_defines, PORT_IDS
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    exe = '.exe' if config.host == 'windows' else ''
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    linker = require_file(sdk / 'bin' / ('cl65' + exe), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/c128.lib').is_file():
        raise BuildError(f'Missing cc65 C128 library: {sdk / "lib/c128.lib"}')
    build = config.root / 'build/exports/c128-native'
    build.mkdir(parents=True, exist_ok=True)
    data = bytearray(pcode.read_bytes())
    data[6] = PORT_IDS['c64']   # same AOT target; the script was preprocessed for C128
    code, program, translator = generate(bytes(data), 'c64',
                                         {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                         max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 320\n#define MACO_VIEW_H 200\n#define MACO_CAM_Y 56\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_C128 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        ('#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if translator.uses_map_overlay else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    sky = (0, 0, 0) if source.parent.name == 'chess_lite' else SKY_DEFAULT
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'c64', sky, 56,
                     map_overlay=translator.uses_map_overlay), encoding='ascii')
    native = config.root / 'src/ports/native'
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-c128-', dir=output.parent) as temporary:
        staged = Path(temporary) / 'game.prg'
        args = [linker, '-t', 'c128', '-C', config.root / 'src/ports/c64/c128-game.cfg',
                '-Oirs', '-DMACONDO_LOW_RESOURCE', '-DMACO_C128', '-I' + str(build), '-I' + str(native),
                '-m', build / 'game.map', '-o', staged,
                build / 'maco_game.c', native / 'maco_core.c', native / 'plat_c64.c']
        try:
            run(args, config.root, env)
        except BuildError:
            print('C128: -Oirs overflowed MAIN/BSS; retrying with -Ors (size optimization).')
            args[5] = '-Ors'
            run(args, config.root, env)
        prg = staged.read_bytes()
        info = validate_c128_prg(prg, BuildError)
        map_text = (build / 'game.map').read_text(encoding='ascii', errors='replace')
        bss = re.search(r'^BSS\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})', map_text, re.M)
        if bss and int(bss.group(2), 16) > C128_HIMEM:
            raise BuildError('C128 BSS overlaps the $C000 VIC bank window')
        os.replace(staged, output)
    print(f'Created native C128 PRG: {output} ({info["prg_bytes"]:,} bytes, ends ${info["end"]:04X}, '
          f'{translator.array_cells} array cells)')


ZX_FAMILY = {
    # port: (define, zcc target arguments, artifact suffixes appmake may emit)
    'samcoupe': ('MACO_SAM', ['+sam', '-compiler=sdcc', '-subtype=highram',
                              '-pragma-define:CLIB_DEFAULT_SCREEN_MODE=1',
                              '-pragma-define:CLIB_EXIT_SCREEN_MODE=-1'], ('.mgt',)),
    'zxnext': ('MACO_ZXNEXT', ['+zxn', '-vn', '-clib=sdcc_iy', '-zorg=32768', '-subtype=nex'], ('.nex',)),
    'x1': ('MACO_X1', ['+x1', '-compiler=sdcc'], ('.d88', '.2d')),
}


def _sam_mgt_add_assets(mgt_data: bytes, payload: bytes, start_track: int = 70, name: str = 'ASSETS') -> tuple[bytes, int]:
    """Write a SAMDOS CODE file at ``start_track`` (side 0, interleaved MGT) and add its directory entry."""
    import math
    if len(mgt_data) != 819200:
        raise ValueError(f'SAM Coupe MGT must be 819,200 bytes, got {len(mgt_data)}')
    img = bytearray(mgt_data)
    nsec = max(1, math.ceil(len(payload) / 510))
    if start_track + (nsec + 9) // 10 > 80:
        raise ValueError('SAM Coupe ASSETS exceed tracks 70..79')
    alloc_sectors = []
    trk, sec = start_track, 1
    for i in range(nsec):
        chunk = payload[i * 510:(i + 1) * 510].ljust(510, b'\0')
        next_trk, next_sec = (0, 0)
        if i + 1 < nsec:
            next_trk, next_sec = trk, sec + 1
            if next_sec > 10:
                next_trk += 1
                next_sec = 1
        off = (trk * 2) * 5120 + (sec - 1) * 512
        img[off:off + 510] = chunk
        img[off + 510] = next_trk
        img[off + 511] = next_sec
        alloc_sectors.append((trk, sec))
        trk, sec = next_trk, next_sec
    # Add SAMDOS directory entry (tracks 0..3 side 0, 2 entries per 512 B sector).
    for ei in range(80):
        esec = ei // 2
        et, es = divmod(esec, 10)
        eoff = (et * 2) * 5120 + es * 512 + (ei % 2) * 256
        if img[eoff] == 0:
            ent = bytearray(256)
            ent[0] = 19  # CODE file
            ent[1:11] = name[:10].ljust(10).encode('ascii')
            ent[11] = (nsec >> 8) & 0xFF
            ent[12] = nsec & 0xFF
            ent[13] = start_track
            ent[14] = 1
            for at, asec in alloc_sectors:
                bit_idx = (at - 4) * 10 + (asec - 1)
                if 0 <= bit_idx < 195 * 8:
                    ent[15 + (bit_idx >> 3)] |= (1 << (bit_idx & 7))
            # SAMDOS CODE length/start metadata (load $4000 = page 1, offset 0).
            ent[236] = 1  # start page (1 * 16384 = $4000)
            ent[237] = 0
            ent[238] = 0
            ent[239] = len(payload) // 16384
            ent[240] = len(payload) & 0xFF
            ent[241] = (len(payload) >> 8) & 0x3F
            img[eoff:eoff + 256] = ent
            return bytes(img), nsec
    raise ValueError('SAM Coupe MGT directory is full')


def _x1_d88_write_assets(d88_data: bytes, payload: bytes, start_cyl: int = 35, side: int = 0) -> tuple[bytes, int]:
    """Write externalized assets into unused cylinders (default 35..39 side 0) of a 2D D88 disk."""
    import math
    img = bytearray(d88_data)
    nsec = max(1, math.ceil(len(payload) / 256))
    cyl, sec = start_cyl, 1
    for i in range(nsec):
        if cyl >= 40:
            raise ValueError('Sharp X1 ASSETS exceed cylinders 35..39')
        t_idx = cyl * 2 + side
        t_off = int.from_bytes(img[0x20 + t_idx * 4:0x24 + t_idx * 4], 'little')
        if not t_off:
            raise ValueError(f'Sharp X1 D88 missing track {t_idx}')
        off = t_off
        found = False
        for _ in range(16):
            r = img[off + 2]
            sz = int.from_bytes(img[off + 14:off + 16], 'little')
            if r == sec and sz == 256:
                img[off + 16:off + 16 + 256] = payload[i * 256:(i + 1) * 256].ljust(256, b'\0')
                found = True
                break
            off += 16 + sz
        if not found:
            raise ValueError(f'Sharp X1 D88 track {t_idx} missing 256B sector {sec}')
        sec += 1
        if sec > 16:
            sec = 1
            cyl += 1
    return bytes(img), nsec


def _zxnext_nex_add_bank(nex_data: bytes, payload: bytes, bank: int = 8) -> bytes:
    """Append a 16 KiB RAM bank (default bank 8 -> 8K MMU pages 16/17) to a .nex V1.1 image."""
    if len(nex_data) < 512 or nex_data[:4] != b'Next':
        raise ValueError('Invalid ZX Next NEX image')
    if len(payload) > 16384:
        raise ValueError(f'ZX Next bank {bank} payload exceeds 16,384 B ({len(payload):,} B)')
    img = bytearray(nex_data)
    if img[18 + bank]:
        raise ValueError(f'ZX Next NEX image already contains bank {bank}')
    # Banks 0, 2, 5 precede bank 8 in NEX order; appending after them is valid.
    if any(img[18 + b] for b in range(bank + 1, 112)):
        raise ValueError(f'ZX Next NEX image already contains banks above bank {bank}')
    img[18 + bank] = 1
    img[9] = (img[9] + 1) & 0xFF
    img.extend(payload.ljust(16384, b'\0'))
    return bytes(img)


def build_zx_family(config, port, source, pcode, output, run, BuildError):
    """SAM Coupe, ZX Spectrum Next and Sharp X1 share the ZX native runtime
    (``plat_zx.c``): same AOT code, same 1-bpp tiles with ink/paper cell
    attributes, same software sprites; each machine gets its own video,
    sound and input backend through MACO_SAM / MACO_ZXNEXT / MACO_X1.
    ``samcoupe`` (.mgt), ``x1`` (.d88) and ``zxnext`` (.nex bank 8) support
    conditional spillover when overflowing RAM or when
    ``MACONDO_FORCE_DISK_SPILL=1``."""
    import os
    import re
    import shutil
    import tempfile
    from build_port import z88dk_env, _externalize_8bit_assets
    from native_aot import generate, feature_defines, PORT_IDS
    from make_native_8bit_assets import build as build_assets
    define, target, suffixes = ZX_FAMILY[port]
    zcc, env = z88dk_env(config)
    build = config.root / f'build/exports/{port}-native'
    build.mkdir(parents=True, exist_ok=True)
    data = bytearray(pcode.read_bytes())
    data[6] = PORT_IDS['zx']   # same AOT target; the script was preprocessed for this port
    code, program, translator = generate(bytes(data), 'zx', {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                         max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 256\n#define MACO_VIEW_H 192\n#define MACO_CAM_Y 48\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define {define} 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        ('#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if translator.uses_map_overlay else '') +
        '#endif\n' + feature_defines(translator), encoding='ascii')
    embedded_assets = build_assets(program.assets, source, 'zx', (0, 0, 0), 48,
                                   map_overlay=translator.uses_map_overlay)
    (build / 'maco_assets.h').write_text(embedded_assets, encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)

    def _compile_zx_fam(temp: Path, extra_defs: list[str]):
        staged = temp / 'game.bin'
        run([zcc, *target, '-SO3', '--max-allocs-per-node25000', '-create-app', f'-D{define}',
             '-DMACONDO_LOW_RESOURCE', *extra_defs, '-I' + str(build), '-I' + str(native), '-o', staged,
             '-m', build / 'maco_game.c', native / 'maco_core.c', native / 'plat_zx.c'], config.root, env)
        bss_end = 0
        for name in temp.iterdir():
            if name.suffix == '.map':
                shutil.copy2(name, build / 'game.map')
                m = re.search(r'__BSS_END_tail\s*=\s*\$([0-9A-Fa-f]+)', name.read_text(errors='replace'))
                if m:
                    bss_end = int(m.group(1), 16)
        found = [p for s in suffixes for p in sorted(temp.glob('*' + s))]
        if not found:
            raise BuildError(f'z88dk did not create a {"/".join(suffixes)} image for {port}: '
                             + ', '.join(p.name for p in temp.iterdir()))
        return found[0].read_bytes(), bss_end

    spill_cfg = {
        'samcoupe': (0x4000, 0x8000, 0xFC00),
        'x1': (0xA000, 0xE000, 0xF800),
        'zxnext': (0x6000, 0x8000, 0xFB00),
    }
    force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1' and port in spill_cfg
    with tempfile.TemporaryDirectory(prefix=f'.maco-{port}-', dir=output.parent) as temporary:
        temp = Path(temporary)
        spilled = False
        image = None
        bss_end = 0
        if not force_spill:
            try:
                image, bss_end = _compile_zx_fam(temp, [])
                if port in spill_cfg and bss_end > spill_cfg[port][2]:
                    print(f'[{port.upper()}] BSS end 0x{bss_end:04X} exceeds budget 0x{spill_cfg[port][2]:04X}; switching to spillover.')
                    spilled = True
            except BuildError:
                if port not in spill_cfg:
                    raise
                print(f'[{port.upper()}] Build exceeded RAM budget; switching automatically to spillover.')
                spilled = True
        else:
            spilled = True

        if spilled:
            base, max_end, _ = spill_cfg[port]
            patched, assets_blob = _externalize_8bit_assets(
                embedded_assets, base, max_end,
                r'maco_bg_tiles_lz|maco_sprite_tiles_lz|maco_map_\d+_lz|maco_bg_fade|maco_spr_fade|maco_bg_tiles|maco_sprite_tiles',
                port.upper())
            (build / 'maco_assets.h').write_text(patched, encoding='ascii')
            import math
            extra_defs = ['-DMACONDO_DISC_EXTERNAL_ASSETS']
            if port in ('samcoupe', 'x1'):
                sec_sz = 510 if port == 'samcoupe' else 256
                nsec = max(1, math.ceil(len(assets_blob) / sec_sz))
                extra_defs.append(f'-DMACO_SPILL_SECTORS={nsec}')
            spill_dir = temp / 'spill'
            spill_dir.mkdir()
            image, bss_end = _compile_zx_fam(spill_dir, extra_defs)
            if port == 'samcoupe':
                image, nsec = _sam_mgt_add_assets(image, assets_blob, 70, 'ASSETS')
                print(f'samcoupe (spilled): ASSETS {len(assets_blob):,} B ({nsec} sectors) @ ${base:04X}, '
                      f'BSS end 0x{bss_end:04X}')
            elif port == 'x1':
                image, nsec = _x1_d88_write_assets(image, assets_blob, 35, 0)
                print(f'x1 (spilled): ASSETS {len(assets_blob):,} B ({nsec} sectors) @ ${base:04X}, '
                      f'BSS end 0x{bss_end:04X}')
            else:
                image = _zxnext_nex_add_bank(image, assets_blob, 8)
                print(f'zxnext (spilled): ASSETS {len(assets_blob):,} B (NEX bank 8) @ ${base:04X}, '
                      f'BSS end 0x{bss_end:04X}')
        validate_zx_family(port, image, BuildError)
        output.write_bytes(image)
    print(f'Created native {port} image: {output} ({len(image):,} bytes, '
          f'{translator.array_cells} array cells)')


def validate_zx_family(port, data, BuildError):
    if port == 'samcoupe':
        if len(data) != 819200:
            raise BuildError(f'SAM Coupe MGT image must be 819,200 bytes, got {len(data):,}')
        if not any(data[:256]):
            raise BuildError('SAM Coupe MGT image has an empty directory')
    elif port == 'zxnext':
        if len(data) < 512 or data[:4] != b'Next':
            raise BuildError('ZX Next image has no "Next" NEX header')
    elif port == 'x1':
        if len(data) < 4096:
            raise BuildError('Sharp X1 disk image is too small')
        if not any(data[:0x20]) and not any(data[0x2B0:0x2D0]):
            raise BuildError('Sharp X1 disk image has no IPL boot sector')


def build(config, port, source, pcode, output, run, BuildError):
    if port in ZX_FAMILY:
        return build_zx_family(config, port, source, pcode, output, run, BuildError)
    if port == 'pico':
        return build_pico(config, source, pcode, output, run, BuildError)
    if port == 'c128':
        return build_c128(config, source, pcode, output, run, BuildError)
    if port == 'mega65':
        # MEGA65 in C64 mode (Xemu/hardware autodetect the $0801 load
        # address) with the C64 runtime switched to 40.5 MHz (MACO_MEGA65).
        from build_port import c64
        return c64(config, source, pcode, output, variant='mega65', defines=('MACO_MEGA65',))
    if port == 'msx2':
        from build_port import msx
        return msx(config, source, pcode, output, variant='msx2', defines=('MACO_MSX2',))
    raise BuildError(f'Unknown Level 3 port: {port}')
