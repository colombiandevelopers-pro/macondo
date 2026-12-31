# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Level 4 native ports (documentation/ports que faltan - arquitectura final.txt).

- cd32        Amiga CD32: the Amiga native AOT runtime (src/ports/amiga) built
              for the 68EC020 with the AGA-safe copper setup, wrapped in an
              AmigaDOS hunk loader (src/ports/cd32/loader.asm) and a bootable
              ISO9660 image. The Commodore trademark sector is unpacked at build
              time from the user's own CD32 extended ROM by
              tools/cd32_tm_extract.c; it is never stored in the repository.

Every builder has the signature ``build(config, port, source, pcode, output,
run, BuildError)`` used by tools/build_port.py.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

LEVEL4_PORTS = ('cd32',)

# --------------------------------------------------------------------------
# ISO9660 writer (enough for small boot discs: root + one level of folders).
# --------------------------------------------------------------------------
SECTOR = 2048


def _both16(v: int) -> bytes:
    return struct.pack('<H', v) + struct.pack('>H', v)


def _both32(v: int) -> bytes:
    return struct.pack('<I', v) + struct.pack('>I', v)


_ISO_DATE = bytes([126, 1, 1, 0, 0, 0, 0])          # 2026-01-01 00:00:00 GMT
_PVD_DATE = b'2026010100000000\x00'


def _dir_record(name: bytes, lba: int, size: int, is_dir: bool) -> bytes:
    body = bytearray()
    body += bytes([0])                    # extended attribute length
    body += _both32(lba) + _both32(size) + _ISO_DATE
    body += bytes([2 if is_dir else 0, 0, 0]) + _both16(1)
    body += bytes([len(name)]) + name
    if len(name) % 2 == 0:
        body += b'\x00'
    return bytes([len(body) + 1]) + bytes(body)


def write_iso9660(path: Path, volume: str, system: str, files: dict[str, bytes],
                  reserved: dict[int, bytes] | None = None,
                  application_use: bytes = b'', min_sectors: int = 0) -> None:
    """Write an ISO9660 image.

    ``files`` maps ``"DIR/NAME"`` or ``"NAME"`` (upper case) to contents.
    ``reserved`` maps absolute sector numbers (>= 18) to data placed there
    before the path tables (used for the CD32 trademark sector).
    """
    reserved = dict(reserved or {})
    dirs: dict[str, dict[str, bytes]] = {'': {}}
    for name, data in files.items():
        folder, _, leaf = name.rpartition('/')
        dirs.setdefault(folder, {})[leaf] = data
    subdirs = sorted(d for d in dirs if d)
    next_lba = 18
    while next_lba in reserved:
        next_lba += (len(reserved[next_lba]) + SECTOR - 1) // SECTOR
    l_path, m_path = next_lba, next_lba + 1
    next_lba += 2
    dir_lba = {'': next_lba}
    next_lba += 1
    for d in subdirs:
        dir_lba[d] = next_lba
        next_lba += 1
    file_lba: dict[str, int] = {}
    for d in [''] + subdirs:
        for leaf in sorted(dirs[d]):
            key = f'{d}/{leaf}' if d else leaf
            file_lba[key] = next_lba
            next_lba += max(1, (len(dirs[d][leaf]) + SECTOR - 1) // SECTOR)
    total = max(next_lba, min_sectors)
    image = bytearray(total * SECTOR)

    def put(lba: int, data: bytes) -> None:
        image[lba * SECTOR:lba * SECTOR + len(data)] = data

    for lba, data in reserved.items():
        put(lba, data)
    # Directories.
    for d in [''] + subdirs:
        parent = ''
        rec = bytearray()
        rec += _dir_record(b'\x00', dir_lba[d], SECTOR, True)
        rec += _dir_record(b'\x01', dir_lba[parent], SECTOR, True)
        # ISO9660 requires the records sorted by identifier (cdfs stops a
        # lookup at the first name greater than the wanted one).
        entries = []
        if d == '':
            entries += [(sub, _dir_record(sub.encode('ascii'), dir_lba[sub], SECTOR, True))
                        for sub in subdirs]
        for leaf in dirs[d]:
            key = f'{d}/{leaf}' if d else leaf
            entries.append((leaf, _dir_record((leaf + ';1').encode('ascii'), file_lba[key],
                                              len(dirs[d][leaf]), False)))
        for _, record in sorted(entries):
            rec += record
        if len(rec) > SECTOR:
            raise ValueError('ISO directory larger than one sector')
        put(dir_lba[d], bytes(rec))
        for leaf in sorted(dirs[d]):
            key = f'{d}/{leaf}' if d else leaf
            put(file_lba[key], dirs[d][leaf])
    # Path tables (root = directory number 1).
    def path_table(big: bool) -> bytes:
        out = bytearray()
        entries = [(b'\x00', dir_lba[''], 1)] + [(s.encode('ascii'), dir_lba[s], 1) for s in subdirs]
        for name, lba, parent in entries:
            out += bytes([len(name), 0])
            out += struct.pack('>I' if big else '<I', lba)
            out += struct.pack('>H' if big else '<H', parent)
            out += name + (b'\x00' if len(name) % 2 else b'')
        return bytes(out)
    lpt, mpt = path_table(False), path_table(True)
    put(l_path, lpt)
    put(m_path, mpt)
    pvd = bytearray(SECTOR)
    pvd[0] = 1
    pvd[1:6] = b'CD001'
    pvd[6] = 1
    pvd[8:40] = system.encode('ascii')[:32].ljust(32)
    pvd[40:72] = volume.encode('ascii')[:32].ljust(32)
    pvd[80:88] = _both32(total)
    pvd[120:124] = _both16(1)
    pvd[124:128] = _both16(1)
    pvd[128:132] = _both16(SECTOR)
    pvd[132:140] = _both32(len(lpt))
    pvd[140:144] = struct.pack('<I', l_path)
    pvd[148:152] = struct.pack('>I', m_path)
    root = _dir_record(b'\x00', dir_lba[''], SECTOR, True)
    pvd[156:156 + len(root)] = root
    for off in (190, 318, 446, 574):
        pvd[off:off + 128] = b' ' * 128
    for off in (702, 739, 776):
        pvd[off:off + 37] = b' ' * 37
    pvd[813:830] = _PVD_DATE
    pvd[830:847] = _PVD_DATE
    pvd[847:864] = b'0' * 16 + b'\x00'
    pvd[864:881] = b'0' * 16 + b'\x00'
    pvd[881] = 1
    if application_use:
        pvd[883:883 + len(application_use)] = application_use
    put(16, bytes(pvd))
    term = bytearray(SECTOR)
    term[0] = 255
    term[1:6] = b'CD001'
    term[6] = 1
    put(17, bytes(term))
    path.write_bytes(bytes(image))


# --------------------------------------------------------------------------
# Amiga CD32
# --------------------------------------------------------------------------
# CDFS options read by the CD32 boot code from the PVD application-use field:
# "FS" (fast search, no data) and "TM" (trademark, 20 bytes; the second long
# word is the sector of the trademark data).
_CD32_TM_SECTOR = 18
_CD32_CDFS = (b'\x00' + b'FS\x00\x00' + b'TM\x00\x14' +
              struct.pack('>5I', 0, _CD32_TM_SECTOR, 0, 0, 0))


def _cd32_ext_rom(config) -> Path:
    candidates = []
    value = config.path_value('cd32_ext_rom', '') if hasattr(config, 'path_value') else ''
    if value:
        candidates.append(Path(value))
    try:
        import emulator_paths
        sysdir = emulator_paths.system_dir()
        candidates += [sysdir / 'kick40060.CD32.ext', sysdir / 'cd32ext.rom']
    except Exception:
        pass
    for candidate in candidates:
        if candidate.is_file() and candidate.stat().st_size == 0x80000:
            return candidate
    raise ValueError('Amiga CD32 needs the CD32 extended ROM (kick40060.CD32.ext, 512 KiB) '
                     'to unpack the boot trademark; set cd32_ext_rom or retroarch_system in maco.config')


def _cd32_tm_tool(config, BuildError) -> Path:
    exe = ROOT / 'build' / ('cd32_tm_extract' + ('.exe' if os.name == 'nt' else ''))
    source = ROOT / 'tools' / 'cd32_tm_extract.c'
    if exe.is_file() and exe.stat().st_mtime >= source.stat().st_mtime:
        return exe
    musashi = (config.path_value('musashi', '') if hasattr(config, 'path_value') else None) \
        or ROOT / '.toolchain/musashi'
    if not (musashi / 'm68kcpu.c').is_file():
        raise BuildError(f'Missing the Musashi 68k core (maco.config key "musashi"): {musashi}')
    if not (musashi / 'm68kops.c').is_file():
        maker = musashi / ('m68kmake' + ('.exe' if os.name == 'nt' else ''))
        cc = _host_cc(config)
        subprocess.run([cc, '-O2', str(musashi / 'm68kmake.c'), '-o', str(maker)], check=True)
        subprocess.run([str(maker)], cwd=musashi, check=True, stdout=subprocess.PIPE)
    cc = _host_cc(config)
    exe.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run([cc, '-O2', '-w', '-I' + str(musashi), str(source),
                             str(musashi / 'm68kcpu.c'), str(musashi / 'm68kops.c'),
                             str(musashi / 'm68kdasm.c'), str(musashi / 'softfloat/softfloat.c'),
                             '-o', str(exe)], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise BuildError('cd32_tm_extract build failed:\n' + result.stderr.decode('utf-8', 'replace'))
    return exe


def _host_cc(config) -> str:
    if config is not None and hasattr(config, 'tool'):
        return config.tool('native_cc', 'cc')
    return 'cc'


def cd32_trademark(config, BuildError) -> bytes:
    rom = _cd32_ext_rom(config)
    tool = _cd32_tm_tool(config, BuildError)
    with tempfile.TemporaryDirectory(prefix='maco-cd32tm-') as tmp:
        a, b = Path(tmp) / 'a.tm', Path(tmp) / 'b.tm'
        result = subprocess.run([str(tool), str(rom), str(a), str(b)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode or not a.is_file():
            raise BuildError('Cannot unpack the CD32 trademark from ' + str(rom) + ':\n' +
                             result.stderr.decode('utf-8', 'replace'))
        data = a.read_bytes()
    if len(data) != SECTOR or b'Commodore' not in data:
        raise BuildError(f'{rom} did not yield the CD32 trademark sector')
    return data


def _amiga_hunk(code: bytes) -> bytes:
    code = code + b'\x00' * (-len(code) % 4)
    longs = len(code) // 4
    return (struct.pack('>6I', 0x3F3, 0, 1, 0, 0, longs) +
            struct.pack('>2I', 0x3E9, longs) + code + struct.pack('>I', 0x3F2))


def build_cd32(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    from build_phase3_ports import _build_amiga_payload, _naken_assemble
    from native_aot import PORT_IDS
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(Path(pcode).read_bytes())
    data[6] = PORT_IDS['amiga']             # same AOT target (CD32 runs the Amiga runtime)
    trademark = cd32_trademark(config, BuildError)
    build_root = ROOT / 'build' / 'exports' / 'cd32-native'
    build_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-cd32-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        flags = ['-DMACONDO_AMIGA_CD32', '-DMACONDO_DISC_EXTERNAL_ASSETS']
        if os.environ.get('MACO_CD32_DEBUG') == '1':
            flags.append('-DMACONDO_AMIGA_CD32_DEBUG')
        payload = _build_amiga_payload(build_dir, Path(source), bytes(data), config,
                                       extra_flags=tuple(flags),
                                       cpu=os.environ.get('MACO_CD32_CPU', '-m68020'),
                                       asset_port='cd32')
        payload += b'\x00' * (-len(payload) % 4)
        cd_files = {}
        cd_dir = build_dir / 'cd'
        if cd_dir.is_dir():
            for af in sorted(p for p in cd_dir.iterdir() if p.is_file() and p.stat().st_size > 0):
                cd_files[af.name.upper()] = af.read_bytes()
        gfx_bytes = len(cd_files.get('GRAPHICS.BIN', b''))
        tones_bytes = len(cd_files.get('TONES.BIN', b''))
        arena_bytes = ((gfx_bytes + 15) & ~15) + ((tones_bytes + 15) & ~15)
        template = (ROOT / 'src/ports/cd32/loader.asm').read_text(encoding='ascii')
        loader_asm = build_dir / 'loader_generated.asm'
        loader_asm.write_text(
            template.replace('@PAYLOAD_BYTES@', str(len(payload)))
                    .replace('@GFX_BYTES@', str(gfx_bytes))
                    .replace('@TONES_BYTES@', str(tones_bytes))
                    .replace('@ARENA_BYTES@', str(arena_bytes)),
            encoding='ascii')
        loader = _naken_assemble(loader_asm, config=config)
        (build_root / 'MACONDO.BIN').write_bytes(payload)
        for name in ('macondo.map',):
            if (build_dir / name).is_file():
                (build_root / name).write_bytes((build_dir / name).read_bytes())
    executable = _amiga_hunk(loader + payload)
    (build_root / 'MACONDO').write_bytes(executable)
    title = ''.join(c for c in Path(source).parent.name.upper() if c.isalnum() or c == '_')[:31] or 'MACONDO'
    iso_entries = {'MACONDO': executable, 'S/STARTUP-SEQUENCE': b'MACONDO\n', **cd_files}
    write_iso9660(output, title, 'CDTV',
                  iso_entries,
                  reserved={_CD32_TM_SECTOR: trademark},
                  application_use=_CD32_CDFS, min_sectors=600)
    validate_cd32_iso(output)
    print(f'[CD32] payload {len(payload)} bytes, hunk {len(executable)} bytes, '
          f'ISO {output.stat().st_size} bytes')
    return output


def validate_cd32_iso(path: Path) -> None:
    iso = Path(path).read_bytes()
    pvd = iso[16 * SECTOR:17 * SECTOR]
    if pvd[1:6] != b'CD001' or pvd[8:12] != b'CDTV':
        raise ValueError('CD32 ISO: missing primary volume descriptor / CDTV system id')
    if pvd[883:883 + len(_CD32_CDFS)] != _CD32_CDFS:
        raise ValueError('CD32 ISO: missing CDFS FS/TM options')
    if b'Commodore' not in iso[_CD32_TM_SECTOR * SECTOR:(_CD32_TM_SECTOR + 1) * SECTOR]:
        raise ValueError('CD32 ISO: trademark sector is empty')
    if len(iso) % SECTOR:
        raise ValueError('CD32 ISO: size is not a multiple of 2048')


# --------------------------------------------------------------------------
# NEC PC-98 (2HD .hdm floppy, flat 32-bit x86 runtime)
# --------------------------------------------------------------------------
PC98_HDM_SIZE = 77 * 2 * 8 * 1024           # 1,261,568 bytes
PC98_BSS_LIMIT = 0x0008F000


def _djgpp_tools(config):
    djgpp_dir = config.path_value('djgpp', '') if hasattr(config, 'path_value') else ''
    if not djgpp_dir or not Path(djgpp_dir).is_dir():
        djgpp_dir = ROOT / '.toolchain' / 'djgpp' / 'djgpp'
    djgpp_dir = Path(djgpp_dir)
    suffix = '.exe' if os.name == 'nt' else ''
    tools = {name: djgpp_dir / 'bin' / f'i586-pc-msdosdjgpp-{name}{suffix}'
             for name in ('gcc', 'ld', 'objcopy', 'nm')}
    for name, tool in tools.items():
        if not tool.is_file():
            raise ValueError(f'Missing DJGPP {name}: {tool}')
    nasm = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin' / f'nasm{suffix}'
    if not nasm.is_file():
        raise ValueError(f'Missing nasm: {nasm}')
    env = os.environ.copy()
    env['PATH'] = str(djgpp_dir / 'bin') + os.pathsep + env.get('PATH', '')
    return tools, nasm, env


def _write_common_headers(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                          aot_port: str, view_h: int, cam_y: int, max_cells: int = 1024,
                          external_assets: bool = False, endian: str = '>'):
    """Translate the game (AOT) and write the shared console headers."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    if aot_port == 'gp32':
        caps.add('video')
    code, program, translator = generate(pcode_bytes, aot_port, caps, 32,
                                         max_array_cells=max_cells)
    if translator.uses_script_map:
        raise ValueError(f'{aot_port} native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    hw_defs = ''
    if aot_port in ('gp32', 'amiga', 'cd32', 'pc98', 'archimedes'):
        hw_defs = (
            '#define MACO_HAS_HW_VIDEO_MODE 1\n'
            '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
            '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
            '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
            '#define MACO_HAS_HW_SPRITE_EX 1\n'
            '#define MACO_HAS_HW_BLEND 1\n'
            '#define MACO_HAS_HW_MOSAIC 1\n'
            '#define MACO_HAS_HW_WINDOW 1\n'
            '#define MACO_HAS_HW_REVERB 1\n'
            '#define MACO_HAS_HW_AUDIO_PAN 1\n'
            '#define maco_set_video_mode maco_console_set_video_mode\n'
            '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
            '#define maco_set_layer_affine maco_console_set_layer_affine\n'
            '#define maco_set_hdma_effect maco_console_set_hdma_effect\n'
            '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
            '#define maco_set_blend maco_console_set_blend\n'
            '#define maco_set_mosaic maco_console_set_mosaic\n'
            '#define maco_set_window maco_console_set_window\n'
            '#define maco_set_reverb maco_console_set_reverb\n'
            '#define maco_set_audio_pan maco_console_set_audio_pan\n'
        )
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W 320\n'
        f'#define MACO_VIEW_H {view_h}\n#define MACO_CAM_Y {cam_y}\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n#define MACO_SCRIPT_MAP 0\n' +
        hw_defs +
        feature_defines(translator), encoding='ascii')
    try:
        namespace = source_path.relative_to(ROOT).as_posix()
    except ValueError:
        namespace = source_path.parent.name + '/' + source_path.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title = ''.join(c if 32 <= ord(c) < 127 and c not in '"\\' else '_'
                    for c in source_path.stem.upper())[:16].ljust(16)
    (build_dir / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
        f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    write_header(build_dir / 'game_console_font.h')
    resources = compile_assets(source_path, pcode_bytes, build_dir, aot_port, native_maps=True,
                               external_assets=external_assets, endian=endian)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')
    return translator


def _run(cmd, cwd, env, what):
    result = subprocess.run([str(c) for c in cmd], cwd=cwd, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError(f'{what} failed:\n' + result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    return result.stdout.decode('utf-8', 'replace')


def _compile_pc98_variant(build_dir: Path, source: Path, data: bytes, tools, env,
                          external_assets: bool = False):
    _write_common_headers(build_dir, source, data, 'amiga', 200, 40,
                          external_assets=external_assets, endian='<' if external_assets else '>')
    native, common, port_dir = ROOT / 'src/ports/native', ROOT / 'src/ports/common', ROOT / 'src/ports/pc98'
    flags = ['-m32', '-march=i386', '-mtune=i486', '-O2', '-std=gnu99', '-ffreestanding',
             '-fno-builtin', '-ffunction-sections', '-fdata-sections',
             '-fno-stack-protector', '-fno-pic', '-fno-pie', '-fno-asynchronous-unwind-tables',
             '-Wall', '-Wextra', '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_AMIGA',
             '-DMACONDO_NATIVE_PC98', '-DMACONDO_CONSOLE_SAVE',
             *(['-DMACONDO_DISC_EXTERNAL_ASSETS'] if external_assets else []),
             '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
             '-DMACONDO_TARGET_PORT=94',
             '-I' + str(build_dir), '-I' + str(port_dir), '-I' + str(common / 'freestanding'),
             '-I' + str(native), '-I' + str(common)]
    sources = [port_dir / 'startup.c', build_dir / 'game_aot.c', native / 'maco_core.c',
               native / 'plat_console.c', port_dir / 'backend.c', port_dir / 'audio.c',
               port_dir / 'storage.c', common / 'save.c', common / 'freestanding/memory.c']
    objects = []
    for index, src in enumerate(sources):
        obj = build_dir / f'p98-{index}.o'
        _run([tools['gcc'], *flags, '-c', src, '-o', obj], build_dir, env, f'PC-98 compile {src.name}')
        objects.append(obj)
    elf = build_dir / 'payload.elf'
    _run([tools['ld'], '--gc-sections', '-Map=' + str(build_dir / 'pc98.map'),
          '-T', port_dir / 'link.ld', '-o', elf, *objects], build_dir, env, 'PC-98 link')
    symbols = _run([tools['nm'], elf], build_dir, env, 'PC-98 nm')
    addr = {line.split()[-1]: int(line.split()[0], 16) for line in symbols.splitlines()
            if len(line.split()) == 3}
    bss_start = addr.get('__bss_start', addr.get('___bss_start'))
    bss_end = addr.get('__payload_end', addr.get('___payload_end'))
    if bss_start is None or bss_end is None:
        raise ValueError('PC-98 link map lacks __bss_start/__payload_end')
    payload_path = build_dir / 'PAYLOAD.BIN'
    _run([tools['objcopy'], '-O', 'binary', '-R', '.bss', elf, payload_path], build_dir, env, 'PC-98 objcopy')
    payload = payload_path.read_bytes()
    if not payload:
        raise ValueError('PC-98 payload is empty')
    return payload, bss_start, bss_end


def build_pc98(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    from native_aot import PORT_IDS
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    data = bytearray(Path(pcode).read_bytes())
    data[6] = PORT_IDS['amiga']        # same 4bpp chunky asset/AOT profile as the Amiga
    tools, nasm, env = _djgpp_tools(config)
    build_root = ROOT / 'build' / 'exports' / 'pc98-native'
    build_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-pc98-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        payload = bss_start = bss_end = None
        if not force_spill:
            try:
                payload, bss_start, bss_end = _compile_pc98_variant(build_dir, source, bytes(data), tools, env)
                if bss_end > PC98_BSS_LIMIT or 1 + ((len(payload) + 1023) // 1024) > PC98_HDM_SIZE // 1024:
                    spill = True
            except ValueError as err:
                msg = str(err).lower()
                if any(k in msg for k in ('exceeds', 'overlaps', 'budget')):
                    spill = True
                else:
                    raise
        if not spill:
            sectors = (len(payload) + 1023) // 1024
            bss_start = (max(bss_start, 0x10000 + len(payload)) + 3) & ~3
            bss_end = (bss_end + 3) & ~3
            boot = build_dir / 'boot.bin'
            _run([nasm, '-f', 'bin', '-o', boot, ROOT / 'src/ports/pc98/boot.asm',
                  f'-DPAYLOAD_SECTORS={sectors}', f'-DBSS_START=0x{bss_start:08x}',
                  f'-DBSS_END=0x{bss_end:08x}'], build_dir, env, 'PC-98 IPL')
            ipl = boot.read_bytes()
            if len(ipl) != 1024:
                raise ValueError(f'PC-98 IPL must be 1024 bytes ({len(ipl)})')
            image = bytearray(PC98_HDM_SIZE)
            image[:1024] = ipl
            image[1024:1024 + len(payload)] = payload
            output.write_bytes(bytes(image))
            (build_root / 'PAYLOAD.BIN').write_bytes(payload)
            (build_root / 'pc98.map').write_bytes((build_dir / 'pc98.map').read_bytes())
            print(f'[PC-98] payload {len(payload)} bytes, RAM end 0x{bss_end:05x} '
                  f'({PC98_BSS_LIMIT - bss_end} bytes free), {sectors} sectors, HDM {PC98_HDM_SIZE} bytes')
            return output

        print('[PC-98] Game exceeds 508 KiB conventional RAM budget; switching automatically to extended-RAM HDM spillover.')
        spill_dir = build_dir / 'spill'
        spill_dir.mkdir(parents=True, exist_ok=True)
        payload, bss_start, bss_end = _compile_pc98_variant(spill_dir, source, bytes(data), tools, env, external_assets=True)
        if bss_end > PC98_BSS_LIMIT:
            raise ValueError(f'PC-98 spilled code still needs {bss_end - 0x10000} bytes (> {PC98_BSS_LIMIT - 0x10000})')
        cd_dir = spill_dir / 'cd'
        gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
        tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
        payload_sectors = (len(payload) + 1023) // 1024
        gfx_read = ((len(gfx_blob) + 1023) // 1024) * 1024
        tones_read = ((len(tones_blob) + 1023) // 1024) * 1024
        asset_sectors = (gfx_read + tones_read) // 1024
        if 1 + payload_sectors + asset_sectors > PC98_HDM_SIZE // 1024:
            raise ValueError('PC-98 spilled payload + assets exceed the 1.2 MB 2HD disk')
        bss_start = (max(bss_start, 0x10000 + len(payload)) + 3) & ~3
        bss_end = (bss_end + 3) & ~3
        boot = spill_dir / 'boot_spill.bin'
        _run([nasm, '-f', 'bin', '-o', boot, ROOT / 'src/ports/pc98/boot_spill.asm',
              f'-DPAYLOAD_SECTORS={payload_sectors}',
              f'-DASSET_SECTORS={asset_sectors}',
              f'-DGFX_BYTES={len(gfx_blob)}',
              f'-DGFX_READ_BYTES={gfx_read}',
              f'-DTONES_BYTES={len(tones_blob)}',
              f'-DBSS_START=0x{bss_start:08x}',
              f'-DBSS_END=0x{bss_end:08x}'], spill_dir, env, 'PC-98 spillover IPL')
        ipl = boot.read_bytes()
        if len(ipl) != 1024:
            raise ValueError(f'PC-98 spillover IPL must be 1024 bytes ({len(ipl)})')
        gfx_off = 1024 + payload_sectors * 1024
        tones_off = gfx_off + gfx_read
        image = bytearray(PC98_HDM_SIZE)
        image[:1024] = ipl
        image[1024:1024 + len(payload)] = payload
        image[gfx_off:gfx_off + len(gfx_blob)] = gfx_blob
        image[tones_off:tones_off + len(tones_blob)] = tones_blob
        output.write_bytes(bytes(image))
        (build_root / 'PAYLOAD.BIN').write_bytes(payload)
        (build_root / 'pc98.map').write_bytes((spill_dir / 'pc98.map').read_bytes())
        print(f'[PC-98] Spilled HDM: code {len(payload):,} B + GRAPHICS.BIN {len(gfx_blob):,} B + TONES.BIN {len(tones_blob):,} B -> 0x00100000')
        return output


# --------------------------------------------------------------------------
# Acorn Archimedes (RISC OS 3, ARM2, Norcroft ARM C from the 3DO devkit)
# --------------------------------------------------------------------------
ARC_LOAD = 0x8000
ARC_SLOT_LIMIT = 0x8000 + 600 * 1024     # stays inside the default 640 KiB Next slot


def _norcroft(config):
    devkit = Path(config.path_value('3do_devkit', '')) if hasattr(config, 'path_value') else Path()
    if not (devkit / 'bin').is_dir():
        devkit = ROOT / '.toolchain' / '3do-devkit'
    host = 'win' if os.name == 'nt' else 'linux'
    exe = '.exe' if os.name == 'nt' else ''
    bindir = devkit / 'bin/compiler' / host
    tools = {name: bindir / f'{name}{exe}' for name in ('armcc', 'armasm', 'armlink')}
    for name, tool in tools.items():
        if not tool.is_file():
            raise ValueError(f'Missing Norcroft {name} (3DO devkit): {tool}')
    env = os.environ.copy()
    env['TDO_DEVKIT_PATH'] = str(devkit)
    env['PATH'] = str(bindir) + os.pathsep + env.get('PATH', '')
    return tools, env


def _write_arc_pitch(path: Path) -> None:
    """RISC OS (BBC) pitch p -> frequency * 16: 53 = middle C, 48 steps per octave."""
    values = [int(round(16 * 261.6256 * 2 ** ((p - 53) / 48))) for p in range(256)]
    lines = ['#pragma once', 'static const uint32_t arc_pitch_freq16[256] = {']
    lines += ['    ' + ','.join(str(v) for v in values[i:i + 16]) + ',' for i in range(0, 256, 16)]
    lines += ['};', '']
    path.write_text('\n'.join(lines), encoding='ascii')


def _compile_archimedes_variant(build_dir: Path, source: Path, data: bytes, tools, env,
                                external_assets: bool = False):
    import re
    from build_phase5_ports import _c90_plat_console
    _write_common_headers(build_dir, source, data, 'amiga', 200, 40,
                          external_assets=external_assets, endian='<' if external_assets else '>')
    _write_arc_pitch(build_dir / 'arc_pitch.h')
    for header in build_dir.glob('*.h'):        # Norcroft C90 has no GNU attributes
        text = header.read_text(encoding='latin-1')
        cleaned = re.sub(r'__attribute__\s*\(\((?:[^()]|\([^()]*\))*\)\)', '', text)
        if cleaned != text:
            header.write_text(cleaned, encoding='latin-1')
    native, common, port_dir = ROOT / 'src/ports/native', ROOT / 'src/ports/common', ROOT / 'src/ports/archimedes'
    plat = build_dir / 'plat_console.c'
    plat_text = _c90_plat_console((native / 'plat_console.c').read_text(encoding='utf-8'))
    # The generic RGBA canvas fallback (C99, unreachable for the 4bpp
    # Amiga-style backends) is excluded like on the 3DO.
    plat_text = plat_text.replace('#if !defined(MACONDO_NATIVE_3DO) && ',
                                  '#if !defined(MACONDO_NATIVE_ARCHIMEDES) && !defined(MACONDO_NATIVE_3DO) && ')
    plat_text = plat_text.replace(
        'static void overlay(void) {\n#ifdef MACONDO_NATIVE_CDI',
        'static void overlay(void) {\n#if defined(MACONDO_NATIVE_ARCHIMEDES)\n'
        '    if (fade_alpha) console_video_overlay(fade_r, fade_g, fade_b, fade_alpha);\n'
        '#elif defined(MACONDO_NATIVE_CDI)', 1)
    plat.write_text(plat_text, encoding='utf-8')
    flags = ['-O2', '-zpno_check_stack', '-littleend', '-za1', '-zi4', '-fpu', 'none',
             '-arch', '3', '-apcs', '3/32/nofp/noswst/wide/softfp',
             '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_AMIGA', '-DMACONDO_NATIVE_ARCHIMEDES',
             *(['-DMACONDO_DISC_EXTERNAL_ASSETS'] if external_assets else []),
             '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE',
             '-DMACONDO_DISABLE_FILE_PCODE', '-DMACONDO_TARGET_PORT=92',
             '-I' + str(build_dir), '-I' + str(port_dir), '-I' + str(port_dir / 'compat'),
             '-I' + str(ROOT / 'src/ports/3do/compat'),
             '-I' + str(native), '-I' + str(common)]
    sources = [build_dir / 'game_aot.c', native / 'maco_core.c', plat,
               port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'runtime.c']
    objects = []
    obj = build_dir / 'swi.o'
    _run([tools['armasm'], '-littleend', '-apcs', '3/32', port_dir / 'swi.s', '-o', obj],
         build_dir, env, 'Archimedes armasm')
    objects.append(obj)
    for index, src in enumerate(sources):
        obj = build_dir / f'arc-{index}.o'
        _run([tools['armcc'], *flags, '-c', src, '-o', obj], build_dir, env,
             f'Archimedes compile {src.name}')
        objects.append(obj)
    image = build_dir / 'GAME'
    _run([tools['armlink'], '-bin', '-ro-base', f'0x{ARC_LOAD:x}', '-nodebug', '-noscanlib',
          '-nozeropad', '-remove', '-map', '-symbols', str(build_dir / 'arc.sym'),
          '-o', image, *objects], build_dir, env, 'Archimedes link')
    payload = image.read_bytes()
    symbols = (build_dir / 'arc.sym').read_text(encoding='latin-1', errors='replace')
    zi_limit = None
    for line in symbols.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == 'Image$$ZI$$Limit':
            zi_limit = int(parts[1], 16)
    return payload, symbols, zi_limit


def build_archimedes(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    from native_aot import PORT_IDS
    from fat12_image import write_fat12_720k
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    data = bytearray(Path(pcode).read_bytes())
    data[6] = PORT_IDS['amiga']        # 4bpp chunky assets, same AOT profile as the Amiga
    tools, env = _norcroft(config)
    build_root = ROOT / 'build' / 'exports' / 'archimedes-native'
    build_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-arc-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        force_spill = os.environ.get('MACONDO_FORCE_DISK_SPILL') == '1'
        spill = force_spill
        payload = symbols = zi_limit = None
        if not force_spill:
            payload, symbols, zi_limit = _compile_archimedes_variant(
                build_dir, source, bytes(data), tools, env, external_assets=False)
            if zi_limit and zi_limit > ARC_SLOT_LIMIT:
                spill = True
        if not spill:
            write_fat12_720k(output, {'GAME': payload})
            (build_root / 'GAME').write_bytes(payload)
            (build_root / 'arc.sym').write_text(symbols, encoding='latin-1')
            end = f'0x{zi_limit:x}' if zi_limit else 'unknown'
            print(f'[Archimedes] image {len(payload)} bytes at &8000, RAM end {end}, disc 737280 bytes')
            return output

        print('[Archimedes] Game exceeds 600 KiB Next slot budget; switching automatically to RMA disc assets.')
        spill_dir = build_dir / 'spill'
        spill_dir.mkdir(parents=True, exist_ok=True)
        payload, symbols, zi_limit = _compile_archimedes_variant(
            spill_dir, source, bytes(data), tools, env, external_assets=True)
        if zi_limit and zi_limit > ARC_SLOT_LIMIT:
            raise ValueError(f'Archimedes spilled code still needs {zi_limit - ARC_LOAD} bytes of RAM; the '
                             f'budget is {ARC_SLOT_LIMIT - ARC_LOAD} bytes (default Next slot)')
        cd_dir = spill_dir / 'cd'
        files = {'GAME': payload}
        gfx_blob = (cd_dir / 'GRAPHICS.BIN').read_bytes() if (cd_dir / 'GRAPHICS.BIN').is_file() else b''
        tones_blob = (cd_dir / 'TONES.BIN').read_bytes() if (cd_dir / 'TONES.BIN').is_file() else b''
        if gfx_blob:
            files['GRAPHICS'] = gfx_blob
        if tones_blob:
            files['TONES'] = tones_blob
        write_fat12_720k(output, files)
        (build_root / 'GAME').write_bytes(payload)
        (build_root / 'arc.sym').write_text(symbols, encoding='latin-1')
    end = f'0x{zi_limit:x}' if zi_limit else 'unknown'
    print(f'[Archimedes] Spilled IMG: GAME {len(payload):,} B + GRAPHICS {len(gfx_blob):,} B + TONES {len(tones_blob):,} B -> RMA (RAM end {end})')
    return output


# --------------------------------------------------------------------------
# GamePark GP32 (ARM920T, devkitARM GCC): .fxe for the Free Launcher plus an
# open boot ROM image (LZSS-packed GXB) for emulator validation.
# --------------------------------------------------------------------------
GP32_ROM_SIZE = 0x80000
GP32_BOOT_PAYLOAD = 0x100
FXE_HEADER_SIZE = 1128


def lzss_pack(data: bytes) -> bytes:
    """Encoder for the bootrom.S decoder: flag byte (LSB first), match = 16-bit
    LE word with offset-1 in bits 0-11 and length-3 in bits 12-15."""
    out = bytearray()
    heads: dict[bytes, list[int]] = {}
    i, n = 0, len(data)
    while i < n:
        flag_pos = len(out)
        out.append(0)
        flags = 0
        for bit in range(8):
            if i >= n:
                break
            best_len, best_off = 0, 0
            if i + 3 <= n:
                key = data[i:i + 3]
                for cand in reversed(heads.get(key, ())):
                    off = i - cand
                    if off > 4096:
                        break
                    length = 3
                    limit = min(18, n - i)
                    while length < limit and data[cand + length] == data[i + length]:
                        length += 1
                    if length > best_len:
                        best_len, best_off = length, off
                        if length == 18:
                            break
            if best_len >= 3:
                flags |= 1 << bit
                v = ((best_len - 3) << 12) | (best_off - 1)
                out += bytes((v & 0xFF, v >> 8))
                step = best_len
            else:
                out.append(data[i])
                step = 1
            for k in range(i, min(i + step, n - 2)):
                lst = heads.setdefault(data[k:k + 3], [])
                lst.append(k)
                if len(lst) > 24:
                    del lst[0]
            i += step
        out[flag_pos] = flags
    return bytes(out)


def lzss_unpack(data: bytes, size: int) -> bytes:
    out = bytearray()
    i = 0
    while len(out) < size:
        flags = data[i]; i += 1
        for bit in range(8):
            if len(out) >= size:
                break
            if flags & (1 << bit):
                v = data[i] | (data[i + 1] << 8); i += 2
                off, length = (v & 0xFFF) + 1, (v >> 12) + 3
                for _ in range(length):
                    out.append(out[-off])
            else:
                out.append(data[i]); i += 1
    return bytes(out)


def _fxe(gxb: bytes, title: str) -> bytes:
    header = bytearray(FXE_HEADER_SIZE)
    header[0:4] = b'fxe '
    struct.pack_into('<I', header, 4, len(gxb))
    struct.pack_into('<I', header, 8, 0x454)
    header[12:44] = title.encode('ascii', 'replace')[:31].ljust(32, b'\0')
    header[44:76] = b'Macondo Engine'.ljust(32, b'\0')
    icon = bytearray(1024)
    for y in range(32):                         # simple framed icon
        for x in range(32):
            edge = x in (0, 31) or y in (0, 31)
            icon[x * 32 + y] = 0xFF if edge else (0x2A if (x // 4 + y // 4) & 1 else 0x4A)
    header[92:92 + 1024] = icon
    struct.pack_into('<I', header, 1116, len(gxb))
    struct.pack_into('<I', header, 1120, 4)
    struct.pack_into('<I', header, 1124, 0xFFFFFFFF)
    return bytes(header) + gxb


def _build_gp32_smc(cd_dir: Path, smc_path: Path) -> tuple[int, int]:
    """Build a MAME SmartMedia format-1 (.smc) card carrying cd/* files.

    Page 0 stores an "MVD1" directory (count + 24-byte entries: name[12],
    start_page u32 LE, size_bytes u32 LE, reserved u32 LE). Each file occupies
    contiguous 512-byte data pages (with 16 trailing 0xFF spare bytes).
    """
    files = sorted(p for p in cd_dir.iterdir() if p.is_file() and p.stat().st_size > 0) if cd_dir.is_dir() else []
    if not files:
        return 0, 0
    if len(files) > 20:
        raise ValueError(f'GP32 SMC supports at most 20 files (got {len(files)})')
    page_data = 512
    page_spare = 16
    page_total = page_data + page_spare
    entries = []
    cur_page = 1
    payloads = []
    for vf in files:
        blob = vf.read_bytes()
        name = vf.name.encode('ascii', 'replace')[:12].ljust(12, b'\0')
        entries.append((name, cur_page, len(blob)))
        n_pages = (len(blob) + page_data - 1) // page_data
        payloads.append((blob, n_pages))
        cur_page += max(1, n_pages)
    # Pick smallest standard Samsung SmartMedia geometry using 2 row addr cycles.
    geoms = (
        (0x4000, 4, 0xEC, 0xE6),  # 8 MiB
        (0x8000, 5, 0xEC, 0x73),  # 16 MiB
        (0x10000, 5, 0xEC, 0x75), # 32 MiB
    )
    chosen = None
    for num_pages, log2_ppb, id0, id1 in geoms:
        if cur_page <= num_pages:
            chosen = (num_pages, log2_ppb, id0, id1)
            break
    if chosen is None:
        raise ValueError(f'GP32 SMC videos exceed 32 MiB ({cur_page * page_data:,} bytes)')
    num_pages, log2_ppb, id0, id1 = chosen
    header = struct.pack('>BIIII', 0, page_data, page_total, num_pages, log2_ppb) + bytes((id0, id1, 0))
    dir_page = bytearray(page_data)
    dir_page[0:4] = b'MVD1'
    struct.pack_into('<I', dir_page, 4, len(entries))
    for i, (name, sp, sz) in enumerate(entries):
        off = 8 + i * 24
        dir_page[off:off + 12] = name
        struct.pack_into('<III', dir_page, off + 12, sp, sz, 0)
    spare = b'\xFF' * page_spare
    with smc_path.open('wb') as f:
        f.write(header)
        f.write(dir_page)
        f.write(spare)
        written = 1
        for blob, n_pages in payloads:
            padded = blob + b'\xFF' * (max(1, n_pages) * page_data - len(blob))
            for p in range(max(1, n_pages)):
                f.write(padded[p * page_data:(p + 1) * page_data])
                f.write(spare)
            written += max(1, n_pages)
        rem = num_pages - written
        blank_page = b'\xFF' * page_total
        if rem > 0:
            chunk = blank_page * 256
            while rem >= 256:
                f.write(chunk)
                rem -= 256
            if rem:
                f.write(blank_page * rem)
    return smc_path.stat().st_size, len(files)


def build_gp32(config, source: Path, pcode: Path, output: Path, run, BuildError) -> Path:
    output = Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    source = Path(source).resolve()
    data = Path(pcode).read_bytes()
    dka = Path(config.path_value('devkitarm', '')) if hasattr(config, 'path_value') else Path()
    if not (dka / 'bin').is_dir():
        dka = ROOT / '.toolchain/devkitPro/devkitARM'
    exe = '.exe' if os.name == 'nt' else ''
    gcc, objcopy = dka / 'bin' / f'arm-none-eabi-gcc{exe}', dka / 'bin' / f'arm-none-eabi-objcopy{exe}'
    for tool in (gcc, objcopy):
        if not tool.is_file():
            raise ValueError(f'Missing devkitARM tool: {tool}')
    env = os.environ.copy()
    env['PATH'] = str(dka / 'bin') + os.pathsep + env.get('PATH', '')
    build_root = ROOT / 'build' / 'exports' / 'gp32-native'
    build_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-gp32-', dir=ROOT / 'build') as tmp:
        build_dir = Path(tmp)
        _write_common_headers(build_dir, source, data, 'gp32', 240, 0)
        native, common, port_dir = ROOT / 'src/ports/native', ROOT / 'src/ports/common', ROOT / 'src/ports/gp32'
        cpu = ['-mcpu=arm920t', '-marm', '-mno-thumb-interwork']
        flags = [*cpu, '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
                 '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
                 '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_GP32', '-DMACONDO_CONSOLE_SAVE',
                 '-DMACONDO_NO_MODE7_MIPS',
                 '-DMACONDO_DISC_EXTERNAL_ASSETS',
                 '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
                 '-DVIDEO_STATIC_MAX_W=240u', '-DVIDEO_STATIC_MAX_H=180u',
                 '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=49152u',
                 '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
                 '-DMACONDO_TARGET_PORT=93',
                 '-I' + str(build_dir), '-I' + str(port_dir), '-I' + str(common / 'freestanding'),
                 '-I' + str(native), '-I' + str(common)]
        sources = [port_dir / 'start.S', build_dir / 'game_aot.c', native / 'maco_core.c',
                   native / 'plat_console.c', port_dir / 'backend.c', port_dir / 'audio.c',
                   port_dir / 'storage.c', common / 'raster.c', common / 'video.c', common / 'save.c',
                   common / 'freestanding/memory.c']
        objects = []
        for index, src in enumerate(sources):
            obj = build_dir / f'gp32-{index}.o'
            src_flags = [*flags, '-O3'] if src.name == 'video.c' else flags
            _run([gcc, *src_flags, '-c', src, '-o', obj], build_dir, env, f'GP32 compile {src.name}')
            objects.append(obj)
        elf = build_dir / 'game.elf'
        _run([gcc, *cpu, '-nostdlib', '-Wl,--gc-sections,-Map=' + str(build_dir / 'gp32.map'),
              '-T', port_dir / 'link.ld', '-o', elf, *objects, '-lgcc'], build_dir, env, 'GP32 link')
        gxb_path = build_dir / 'game.gxb'
        _run([objcopy, '-O', 'binary', elf, gxb_path], build_dir, env, 'GP32 objcopy')
        gxb = gxb_path.read_bytes()
        gxb += b'\0' * (-len(gxb) % 4)
        # Open boot ROM for emulators: vectors + clocks + LZSS unpacker + GXB.
        boot_elf = build_dir / 'boot.elf'
        _run([gcc, *cpu, '-nostdlib', '-Wl,-Ttext=0', '-o', boot_elf, port_dir / 'bootrom.S'],
             build_dir, env, 'GP32 boot ROM')
        boot_bin = build_dir / 'boot.bin'
        _run([objcopy, '-O', 'binary', boot_elf, boot_bin], build_dir, env, 'GP32 boot objcopy')
        boot = bytearray(boot_bin.read_bytes()[:GP32_BOOT_PAYLOAD])
        boot += b'\0' * (GP32_BOOT_PAYLOAD - len(boot))
        packed = lzss_pack(gxb)
        if lzss_unpack(packed, len(gxb)) != gxb:
            raise ValueError('GP32 LZSS self-check failed')
        struct.pack_into('<II', boot, 0xF8, len(gxb), len(packed))
        rom = bytes(boot) + packed
        title = source.parent.name
        output.write_bytes(_fxe(gxb, title))
        (build_root / 'game.gxb').write_bytes(gxb)
        (build_root / 'gp32.map').write_bytes((build_dir / 'gp32.map').read_bytes())
        if len(rom) > GP32_ROM_SIZE:
            print(f'[GP32] Note: packed boot ROM is {len(rom)} bytes (> {GP32_ROM_SIZE}); wrote FXE without .bootrom.bin')
        else:
            rom += b'\xFF' * (GP32_ROM_SIZE - len(rom))
            (build_root / 'gp32_open_boot.bin').write_bytes(rom)
            (output.with_suffix('.bootrom.bin')).write_bytes(rom)
        smc_out = output.with_suffix('.smc')
        smc_size, smc_count = _build_gp32_smc(build_dir / 'cd', smc_out)
        if smc_count:
            (build_root / 'game.smc').write_bytes(smc_out.read_bytes())
            print(f'[GP32] SMC {smc_size:,} bytes ({smc_count} asset file(s)): {smc_out}')
        elif smc_out.exists():
            smc_out.unlink()
    print(f'[GP32] GXB {len(gxb)} bytes, FXE {len(gxb) + FXE_HEADER_SIZE} bytes, '
          f'boot ROM payload {len(packed)} bytes packed ({100 * len(packed) // max(1, len(gxb))}%)')
    return output


BUILDERS = {'cd32': build_cd32, 'pc98': build_pc98, 'archimedes': build_archimedes, 'gp32': build_gp32}


def build(config, port, source, pcode, output, run, BuildError):
    try:
        builder = BUILDERS[port]
    except KeyError as error:
        raise BuildError(f'Unknown Level 4 port: {port}') from error
    try:
        return builder(config, Path(source), Path(pcode), Path(output), run, BuildError)
    except (ValueError, subprocess.CalledProcessError) as error:
        raise BuildError(str(error)) from error
