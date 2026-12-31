#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 5 (Wave 5) R&D PoC builders and ROM/CD packagers.

Covers:
  - pcfx      (NEC V810 + bootable PC-FX CUE/BIN CD image)
  - 3do       (ARM60 ARMv3 big-endian AIF + OperaFS ISO image)
  - ti99      (TMS9900 native AOT in a 16 KiB paged cartridge via TMS9900 GCC)
  - astrocade (Z80 native AOT in a banked 256 KiB cartridge + Blue Ram 32K)
  - loopy     (Hitachi SH-1/SH-2 big-endian native AOT 2 MiB cartridge ROM)
  - channelf  (Fairchild F8 native direct-asm AOT, 8 KiB padded cartridge via naken_asm)
  - odyssey2  (Intel 8048 native direct-asm AOT, 3 KiB flat cartridge via naken_asm)

No copyrighted BIOS or proprietary SDKs are used or distributed.
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PHASE5_PORTS = ('pcfx', '3do', 'ti99', 'astrocade', 'loopy', 'channelf', 'odyssey2')

DIRECT_ASM_SPECS = {
    'channelf': {'pad_size': 8192, 'fill': 0xFF},
    'odyssey2': {'pad_size': 3072, 'fill': 0x00},
}


def _mingw_env() -> dict[str, str]:
    env = os.environ.copy()
    mingw_bin = ROOT / '.toolchain' / 'mingw' / 'mingw64' / 'bin'
    if mingw_bin.is_dir():
        env['PATH'] = str(mingw_bin) + os.pathsep + env.get('PATH', '')
    return env


def naken_asm_path(config=None) -> Path:
    if config is not None:
        val = config.path_value('naken_asm', '')
        if val and val.is_file():
            return val
    candidate = ROOT / '.toolchain' / 'naken_asm' / ('naken_asm.exe' if os.name == 'nt' else 'naken_asm')
    if candidate.is_file():
        return candidate
    which = shutil.which('naken_asm')
    if which:
        return Path(which)
    raise RuntimeError(f'Missing naken_asm assembler (expected at {candidate}).')


def _assemble_naken(asm_file: Path, out_bin: Path, pad_size: int, fill: int, config=None) -> bytes:
    naken = naken_asm_path(config)
    subprocess.run(
        [str(naken), '-b', '-o', str(out_bin), str(asm_file)],
        cwd=ROOT, env=_mingw_env(), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    raw = out_bin.read_bytes()
    if len(raw) > pad_size:
        raise RuntimeError(f'{asm_file.name} output ({len(raw)} bytes) exceeds {pad_size} bytes')
    return raw + bytes([fill]) * (pad_size - len(raw))


def _pcfx_bios_path(config=None) -> Path | None:
    """Locate the user-supplied PC-FX BIOS ROM (never bundled in the repo)."""
    value = os.environ.get('MACONDO_PCFX_BIOS')
    if value and Path(value).is_file():
        return Path(value)
    if config is not None and hasattr(config, 'path_value'):
        direct = config.path_value('pcfx_bios', '')
        if direct and direct.is_file():
            return direct
        sysdir = config.path_value('retroarch_system', '')
        if sysdir and (sysdir / 'pcfx.rom').is_file():
            return sysdir / 'pcfx.rom'
    try:
        import emulator_paths
        candidate = emulator_paths.system_dir() / 'pcfx.rom'
        if candidate.is_file():
            return candidate
    except Exception:
        pass
    if (ROOT / 'pcfx.rom').is_file():
        return ROOT / 'pcfx.rom'
    return None


def _pcfx_boot_sector(bios_path: Path) -> bytes:
    """Extract the standard 2048-byte PC-FX boot sector from the local BIOS.

    The BIOS validates sector 0 against its built-in PC-FX:Hu_CD-ROM template;
    the template is extracted at build time from the user's legal BIOS copy
    instead of storing any proprietary blob in the repository.
    """
    data = Path(bios_path).read_bytes()
    magic = b'PC-FX:Hu_CD-ROM '
    needle = magic + b'\x82\xb1\x82\xcc'
    offset = data.find(needle)
    if offset < 0 or offset + 2048 > len(data):
        raise ValueError(f'PC-FX BIOS {bios_path} does not contain the standard boot sector template')
    return data[offset:offset + 2048]


# V810 instructions that overwrite the PSW condition flags.
_V810_FLAG_SETTERS = {
    'add', 'addi', 'sub', 'cmp', 'and', 'andi', 'or', 'ori', 'xor', 'xori', 'not',
    'shl', 'shr', 'sar', 'mul', 'mulu', 'div', 'divu', 'caxi',
    'addf.s', 'subf.s', 'mulf.s', 'divf.s', 'cmpf.s', 'cvt.ws', 'cvt.sw', 'trnc.sw',
}
# Instructions that neither read nor write the flags and keep falling through.
_V810_FLAG_NEUTRAL = {
    'mov', 'movea', 'movhi', 'ld.b', 'ld.h', 'ld.w', 'st.b', 'st.h', 'st.w',
    'in.b', 'in.h', 'in.w', 'out.b', 'out.h', 'out.w', 'nop',
}


def _v810_flags_live_after(lines: list[str], index: int, limit: int = 48) -> bool:
    """True if the PSW flags at lines[index] may still be read later on.

    Scans forward until a flag consumer (conditional branch or SETF: live), a
    flag-setting instruction or a call/return (dead).  Anything unknown, an
    unconditional jump to a label or running out of the budget is treated as
    live, so the caller keeps the flags intact."""
    import re
    steps = 0
    for line in lines[index + 1:]:
        code = line.split('#', 1)[0].strip()
        code = re.sub(r'^[\w.$]+:\s*', '', code)  # leading label
        if not code or code.startswith('.'):
            continue
        steps += 1
        if steps > limit:
            return True
        mnemonic = code.split(None, 1)[0].lower()
        if mnemonic == 'setf' or (mnemonic.startswith('b') and mnemonic != 'br'):
            return True
        if mnemonic in _V810_FLAG_SETTERS:
            return False
        if mnemonic in ('jal', 'reti', 'halt', 'trap') or code.lower().startswith('jmp [r31]'):
            return False
        if mnemonic in _V810_FLAG_NEUTRAL:
            continue
        return True
    return True


def _fix_pcfx_asm(text: str) -> str:
    """Work around the LLVM V810 VB backend emitting IN.B/IN.H for unsigned
    memory loads.  On Virtual Boy the I/O map aliases RAM, but on PC-FX IN/OUT
    address the separate port map.  Rewrite them to LD.B/LD.H + mask so all
    memory loads (including our 0x80000000-mapped I/O) use the memory bus.

    IN.* does not touch the PSW, so the backend freely schedules it between a
    CMP and the conditional branch that reads it.  The ANDI mask does change
    Z/S/OV: when the flags are still live the mask is wrapped in STSR/LDSR of
    the PSW (sr5) through r1, the assembler temporary the compiler never
    allocates.  Without this, e.g. `cmp; in.b; bge` became `cmp; ld.b; andi;
    bge` and the branch tested the mask result instead of the comparison."""
    import re
    lines = text.splitlines()
    out = []
    for index, line in enumerate(lines):
        match = re.match(r'^(\s*)in\.([bhw])(\s+.+?,\s*(r\d+))\s*$', line)
        if not match:
            out.append(line)
            continue
        indent, width, operands, dst = match.groups()
        if width == 'w':
            out.append(f'{indent}ld.w{operands}')
            continue
        mask = '0xff' if width == 'b' else '0xffff'
        keep_flags = _v810_flags_live_after(lines, index)
        if keep_flags:
            out.append(f'{indent}stsr sr5, r1')
        out.append(f'{indent}ld.{width}{operands}')
        out.append(f'{indent}andi {mask}, {dst}, {dst}')
        if keep_flags:
            out.append(f'{indent}ldsr r1, sr5')
    return '\n'.join(out) + '\n'


_PCFX_BRANCH_INVERSE = {
    'be': 'bne', 'bne': 'be', 'bz': 'bnz', 'bnz': 'bz',
    'bh': 'bnh', 'bnh': 'bh', 'bl': 'bnc', 'bc': 'bnc', 'bnc': 'bc',
    'blt': 'bge', 'bge': 'blt', 'ble': 'bgt', 'bgt': 'ble',
    'bv': 'bnv', 'bnv': 'bv', 'bn': 'bp', 'bp': 'bn',
}


def _assemble_pcfx_asm(asm_path: Path, obj_path: Path, llvm_mc: str):
    """Assemble PC-FX assembly, expanding conditional branches that no longer
    fit in the 9-bit format after IN->LD + ANDI expansion."""
    import re
    for _ in range(200):
        result = subprocess.run(
            [llvm_mc, '--triple', 'v810-unknown-vb', '--filetype=obj',
             '-o', str(obj_path), str(asm_path)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode == 0:
            return
        stderr = result.stderr.decode('utf-8', 'replace')
        lines = asm_path.read_text(encoding='utf-8').splitlines()
        error_lines = []
        for match in re.finditer(re.escape(str(asm_path)) + r':(\d+):\d+: error: offset value .* out of range', stderr):
            error_lines.append(int(match.group(1)))
        if not error_lines:
            raise ValueError('PC-FX assemble failed:\n' + stderr[-8000:] +
                             result.stdout.decode('utf-8', 'replace')[-4000:])
        line_index = max(error_lines) - 1
        branch = lines[line_index]
        match = re.match(r'^(\s*)(br|[a-z]+)\s+(\S+)\s*(?:#.*)?$', branch)
        if not match:
            raise ValueError('PC-FX assemble failed:\n' + stderr[-8000:])
        indent, mnemonic, target = match.groups()
        if mnemonic == 'br':
            lines[line_index] = f'{indent}jr {target}'
        elif mnemonic in _PCFX_BRANCH_INVERSE:
            skip = f'.Lpcfx_long_{line_index}_{len(lines)}'
            lines[line_index:line_index + 1] = [
                f'{indent}{_PCFX_BRANCH_INVERSE[mnemonic]} {skip}',
                f'{indent}jr {target}',
                f'{skip}:',
            ]
        else:
            raise ValueError(f'PC-FX cannot relax out-of-range branch: {branch.strip()}')
        asm_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    raise ValueError('PC-FX assembly branch relaxation did not converge')

def build_pcfx_cue(output_cue: Path, source_path: Path | None = None,
                   pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native PC-FX AOT game as a bootable Mode 1 CUE/BIN image."""
    from build_phase2_ports import _v810_toolchain
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    import hashlib
    import json

    output_cue = Path(output_cue).resolve()
    output_cue.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('PC-FX build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    toolchain = _v810_toolchain(config)
    if toolchain is None:
        raise ValueError(
            'Missing LLVM V810 toolchain for PC-FX. Expected .toolchain/llvm-v810 '
            'or set MACONDO_V810_LLVM/v810_llvm.')
    bios_path = _pcfx_bios_path(config)
    if bios_path is None:
        raise ValueError(
            'Missing user-supplied PC-FX BIOS (pcfx.rom) in RetroArch system/ '
            'or set MACONDO_PCFX_BIOS')
    boot_sector = _pcfx_boot_sector(bios_path)

    suffix = '.exe' if os.name == 'nt' else ''
    clang = str(toolchain / 'bin' / f'clang{suffix}')
    ld_lld = str(toolchain / 'bin' / f'ld.lld{suffix}')
    llvm_mc = str(toolchain / 'bin' / f'llvm-mc{suffix}')
    objcopy = str(toolchain / 'bin' / f'llvm-objcopy{suffix}')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, 'pcfx', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('PC-FX native AOT does not support scripted tilemaps yet')
    (ROOT / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-pcfx-', dir=output_cue.parent) as tmp:
        build_dir = Path(tmp)
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            '#define MACO_MAX_ENTITIES 32\n'
            '#define MACO_VIEW_W 256\n'
            '#define MACO_VIEW_H 240\n'
            '#define MACO_CAM_Y 0\n'
            '#define MACO_PLAT_WORLD_WIDTH 1\n'
            # Without it maco_core.c assumes 2 maps: set_tilemap() ignores
            # every later level and change_level() wraps after the second.
            f'#define MACO_MAP_COUNT {sum(1 for _i, kind, _r in translator.p.assets if kind == 4)}\n'
            f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
            '#define MACO_USE_STRINGS 1\n'
            '#define MACO_SCRIPT_MAP 0\n'
            '#define MACO_HAS_HW_VIDEO_MODE 1\n'
            '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
            '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
            '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
            '#define MACO_HAS_HW_SPRITE_EX 1\n'
            '#define MACO_HAS_HW_BLEND 1\n'
            '#define MACO_HAS_HW_MOSAIC 1\n'
            '#define MACO_HAS_HW_WINDOW 1\n'
            '#define maco_set_video_mode maco_console_set_video_mode\n'
            '#define maco_set_layer_scroll maco_console_set_layer_scroll\n'
            '#define maco_set_layer_affine maco_console_set_layer_affine\n'
            '#define maco_set_hdma_effect maco_console_set_hdma_effect\n'
            '#define maco_draw_sprite_ex maco_console_draw_sprite_ex\n'
            '#define maco_set_blend maco_console_set_blend\n'
            '#define maco_set_mosaic maco_console_set_mosaic\n'
            '#define maco_set_window maco_console_set_window\n' +
            feature_defines(translator), encoding='ascii')
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        game_name = (source_path.parent.name if source_path.stem.lower() == 'main'
                     else source_path.stem)
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                        for c in game_name.upper())[:16].ljust(16)
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
        write_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'pcfx',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/pcfx'
        sources = [
            build_dir / 'game_aot.c',
            native / 'maco_core.c',
            native / 'plat_console.c',
            port_dir / 'backend.c',
            port_dir / 'audio.c',
            port_dir / 'storage.c',
            common / 'video.c',
            common / 'freestanding' / 'memory.c',
        ]
        flags = [
            '-target', 'v810-unknown-vb', '-mcpu=vb', '-O2', '-std=gnu11',
            '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
            '-ffunction-sections', '-fdata-sections', '-fomit-frame-pointer',
            '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PCFX', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISC_EXTERNAL_ASSETS',
            '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
            '-DVIDEO_STATIC_MAX_W=176u', '-DVIDEO_STATIC_MAX_H=144u',
            '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=49152u',
            '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
            '-DMACONDO_TARGET_PORT=48',
            '-I' + str(build_dir), '-I' + str(port_dir),
            '-I' + str(native), '-I' + str(common),
            '-I' + str(common / 'freestanding'),
        ]
        objects = []
        for index, source in enumerate(sources):
            asm = build_dir / f'pcfx-{index}.s'
            obj = build_dir / f'pcfx-{index}.o'
            src_flags = [*flags, '-O3'] if source.name == 'video.c' else flags
            result = subprocess.run([clang, *src_flags, '-S', str(source), '-o', str(asm)],
                                    cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('PC-FX compile failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-8000:] +
                                 result.stdout.decode('utf-8', 'replace')[-4000:])
            asm.write_text(_fix_pcfx_asm(asm.read_text(encoding='utf-8')), encoding='utf-8')
            _assemble_pcfx_asm(asm, obj, llvm_mc)
            objects.append(obj)
        startup = build_dir / 'pcfx-startup.o'
        result = subprocess.run([llvm_mc, '--triple', 'v810-unknown-vb', '--filetype=obj',
                                 '-o', str(startup), str(port_dir / 'startup.S')],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PC-FX startup assemble failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-4000:])
        elf = build_dir / 'macondo.elf'
        link = [clang, '-target', 'v810-unknown-vb', '-mcpu=vb',
                '--ld-path=' + ld_lld, '-Wl,--gc-sections',
                '-T' + str(port_dir / 'link.ld'), '-nolibc', '-o', str(elf),
                str(startup), *[str(obj) for obj in objects]]
        for builtins in sorted((toolchain / 'lib' / 'clang').glob('*/lib/v810-unknown-vb/libclang_rt.builtins.a')):
            link.append(str(builtins))
            break
        result = subprocess.run(link, cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PC-FX link failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-8000:] +
                             result.stdout.decode('utf-8', 'replace')[-4000:])
        payload_path = build_dir / 'payload.bin'
        result = subprocess.run([objcopy, '-O', 'binary', str(elf), str(payload_path)],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PC-FX objcopy failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-4000:])
        payload = payload_path.read_bytes()
        if not payload or len(payload) > 0x001E0000:
            raise ValueError(f'PC-FX payload is empty or too large ({len(payload)} bytes)')
        payload_sectors = (len(payload) + 2047) // 2048
        payload += b'\x00' * (payload_sectors * 2048 - len(payload))

        sec1 = bytearray(2048)
        disc_title = ''.join(c if 32 <= ord(c) < 127 else '_'
                             for c in game_name.upper())[:31].encode('ascii')
        sec1[0:32] = disc_title + b'\x00' * (32 - len(disc_title))
        struct.pack_into('<IIII', sec1, 0x20, 2, payload_sectors, 0x8000, 0x8000)
        sec1[0x30:0x34] = b'MC\x00\x00'
        sec1[0x34:0x70] = b'MACONDO'.ljust(60, b'\x00')
        struct.pack_into('<IHH', sec1, 0x70, 0, 0x0100, 1)
        sec1[0x78:0x80] = b'20261217'

        extra_blobs = bytearray()
        mpa_entries = []
        cd_dir = build_dir / 'cd'
        next_lba = 2 + payload_sectors
        first_video = None
        if cd_dir.is_dir():
            for af in sorted(p for p in cd_dir.iterdir() if p.is_file()):
                data_bytes = af.read_bytes()
                if not data_bytes:
                    continue
                if len(mpa_entries) >= 16:
                    raise ValueError('PC-FX MPA1 directory supports at most 16 files')
                mpa_entries.append((af.name.upper(), next_lba, len(data_bytes)))
                if first_video is None and af.name.upper().startswith('V') and af.name.upper().endswith('.BIN'):
                    first_video = (next_lba, len(data_bytes))
                pad = (-len(data_bytes)) % 2048
                extra_blobs.extend(data_bytes)
                if pad:
                    extra_blobs.extend(b'\x00' * pad)
                next_lba += (len(data_bytes) + 2047) // 2048
        if first_video is not None:
            sec1[0x80:0x84] = b'MVD1'
            struct.pack_into('<II', sec1, 0x84, first_video[0], first_video[1])
        if mpa_entries:
            sec1[0x90:0x94] = b'MPA1'
            struct.pack_into('<I', sec1, 0x94, len(mpa_entries))
            for idx, (fname, lba, size_bytes) in enumerate(mpa_entries):
                off = 0x98 + idx * 28
                enc = fname.encode('ascii')[:15].ljust(16, b'\x00')
                sec1[off:off + 16] = enc
                struct.pack_into('<III', sec1, off + 16, lba, size_bytes, 0)

        disc = bytearray(boot_sector) + sec1 + payload + extra_blobs
        while len(disc) < 300 * 2048:
            disc += b'\x00' * 2048
        bin_path = output_cue.with_suffix('.bin')
        bin_path.write_bytes(bytes(disc))
        output_cue.write_text(
            f'FILE "{bin_path.name}" BINARY\n'
            '  TRACK 01 MODE1/2048\n'
            '    INDEX 01 00:00:00\n', encoding='utf-8')
    return output_cue
def _build_3do_aif(payload: bytes) -> bytes:
    """Wrap raw big-endian ARMv3 code in a 128-byte ARM Image Format (AIF) header."""
    header = bytearray(128)
    # Standard AIF header (big-endian ARM instructions)
    # 0x00: NOP (0xE1A00000) - decompress
    # 0x04: NOP (0xE1A00000) - self-reloc
    # 0x08: NOP (0xE1A00000) - zero-init
    # 0x0C: BL +0x70 (offset 0x0C -> 0x80 = 0xEB00001B) - image entry
    # 0x10: SWI 0x11 (0xEF000011) - OS exit
    struct.pack_into('>IIIII', header, 0x00,
                     0xE1A00000, 0xE1A00000, 0xE1A00000, 0xEB00001B, 0xEF000011)
    # 0x14: RO size, 0x18: RW size, 0x1C: debug size, 0x20: ZI size
    struct.pack_into('>IIII', header, 0x14, len(payload), 0, 0, 0)
    # 0x24: debug type, 0x28: image base (0), 0x2C: workspace, 0x30: address mode (32)
    struct.pack_into('>IIII', header, 0x24, 0, 0, 0, 32)
    return bytes(header) + payload

def _3do_devkit_path(config=None) -> Path | None:
    """Locate the trapexit 3do-devkit (compiler, SDK headers/libs, 3dt/modbin)."""
    candidates = []
    for key in ('MACONDO_3DO_DEVKIT', 'TDO_DEVKIT_PATH'):
        value = os.environ.get(key)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('3do_devkit', '')
        if value:
            candidates.append(value)
    candidates.append(ROOT / '.toolchain' / '3do-devkit')
    exe = '.exe' if os.name == 'nt' else ''
    host = 'win' if os.name == 'nt' else 'linux'
    for root in candidates:
        if not root:
            continue
        root = Path(root)
        if ((root / 'bin/compiler' / host / f'armcc{exe}').is_file() and
                (root / 'bin/tools' / host / f'3dt{exe}').is_file() and
                (root / 'lib/3do/lib3do.lib').is_file() and
                (root / 'takeme/System').is_dir()):
            return root
    return None


def _c90_plat_console(text: str) -> str:
    """Convert the shared C99 plat_console.c to ARM SDT C90 for the 3DO build."""
    def rep(old, new, source):
        if old in source:
            return source.replace(old, new, 1)
        # The shared source evolves; when a construct was already reorganised
        # (or moved behind a target guard) there is nothing to rewrite.
        return source
    t = text
    t = rep("""static const ConsoleAsset* console_asset(uint8_t id, uint8_t type) {
    for (unsigned i = 0; i < CONSOLE_ASSET_COUNT; i++)""",
            """static const ConsoleAsset* console_asset(uint8_t id, uint8_t type) {
    unsigned i;
    for (i = 0; i < CONSOLE_ASSET_COUNT; i++)""", t)
    t = rep("""static uint8_t asset_ready(uint8_t id, uint8_t type) {
    for (uint8_t i = 0; i < maco_asset_count; i++)""",
            """static uint8_t asset_ready(uint8_t id, uint8_t type) {
    uint8_t i;
    for (i = 0; i < maco_asset_count; i++)""", t)
    t = rep("""void plat_init(void) {
    render_mode = 0;""",
            """void plat_init(void) {
    unsigned i;
    render_mode = 0;""", t)
    t = rep("    for (unsigned i = 0; i < 256; i++) sprite_image[i] = 0xffff;\n    for (unsigned i = 0; i < CONSOLE_ASSET_COUNT; i++)",
            "    for (i = 0; i < 256; i++) sprite_image[i] = 0xffff;\n    for (i = 0; i < CONSOLE_ASSET_COUNT; i++)", t)
    t = rep("""static void draw_parallax(int16_t scroll) {
    int layer;
    for (layer = MACO_BACKGROUND_LAYERS - 1; layer >= 0; --layer) {
        const ConsoleImage* image = background_image_layer((uint8_t)layer);
        if (!image || !image->width || image->height >= 240) continue;
        int16_t offset = (int16_t)((uint16_t)(scroll / (2 << layer)) % image->width);""",
            """static void draw_parallax(int16_t scroll) {
    int layer;
    int16_t offset;
    for (layer = MACO_BACKGROUND_LAYERS - 1; layer >= 0; --layer) {
        const ConsoleImage* image = background_image_layer((uint8_t)layer);
        if (!image || !image->width || image->height >= 240) continue;
        offset = (int16_t)((uint16_t)(scroll / (2 << layer)) % image->width);""", t)
    t = rep("""static void draw_scroll(void) {
    const ConsoleImage* image;
    if (!scroll_active) return;""",
            """static void draw_scroll(void) {
    const ConsoleImage* image;
    int y, x;
    if (!scroll_active) return;""", t)
    t = rep("""    for (int y = -scroll_y; y < MACO_VIEW_H; y += image->height)
        for (int x = -scroll_x; x < MACO_VIEW_W; x += image->width)""",
            """    for (y = -scroll_y; y < MACO_VIEW_H; y += image->height)
        for (x = -scroll_x; x < MACO_VIEW_W; x += image->width)""", t)
    t = rep("""void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    if (fade_left) {""",
            """void plat_end_frame(uint8_t tiled, int16_t scroll_x) {
    const ConsoleImage *background;
    bool parallax;
    unsigned i;
    uint8_t layer, next;
    if (fade_left) {""", t)
    t = rep("""    const ConsoleImage *background = background_image();
    /* Short images are parallax strips; 320x240 images keep the historical
     * full-frame background behavior. */
    bool parallax = false;
    for (uint8_t layer = 0; layer < MACO_BACKGROUND_LAYERS; ++layer) {""",
            """    background = background_image();
    /* Short images are parallax strips; 320x240 images keep the historical
     * full-frame background behavior. */
    parallax = false;
    for (layer = 0; layer < MACO_BACKGROUND_LAYERS; ++layer) {""", t)
    t = rep("    for (unsigned i = 0; i < sprite_count; i++) {",
            "    for (i = 0; i < sprite_count; i++) {", t)
    t = rep("    for (unsigned i = 0; i < text_count; i++) {",
            "    for (i = 0; i < text_count; i++) {", t)
    t = rep("    uint8_t next = console_input_poll();\n    pressed = next & ~keys; keys = next;",
            "    next = console_input_poll();\n    pressed = next & ~keys; keys = next;", t)
    return t


def _build_3do_native(build_dir: Path, source_path: Path, pcode_bytes: bytes,
                      config, devkit: Path) -> Path:
    """Compile the native AOT game with the 3DO SDK armcc, link and pack ISO."""
    import hashlib
    import json
    from native_aot import generate, feature_defines
    from make_console_assets import compile_assets
    from console_font import write_header
    from build_port import Config
    if config is None:
        config = Config(ROOT / 'maco.config')
    source_path = Path(source_path).resolve()
    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode', 'video'}
    code, program, translator = generate(pcode_bytes, '3do', caps, 32,
                                         max_array_cells=1024)
    if translator.uses_script_map:
        raise ValueError('3DO native AOT does not support scripted tilemaps yet')
    (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n'
        '#define MACO_MAX_ENTITIES 32\n'
        '#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 240\n'
        '#define MACO_CAM_Y 0\n'
        f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
        '#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n'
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
        + feature_defines(translator),
        encoding='ascii')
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
    resources = compile_assets(source_path, pcode_bytes, build_dir, '3do',
                               native_maps=True)
    (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

    host = 'win' if os.name == 'nt' else 'linux'
    exe = '.exe' if os.name == 'nt' else ''
    bindir = devkit / 'bin/compiler' / host
    toolsdir = devkit / 'bin/tools' / host
    armcc = str(bindir / f'armcc{exe}')
    armlink = str(bindir / f'armlink{exe}')
    modbin = str(toolsdir / f'modbin{exe}')
    packer = str(toolsdir / f'3dt{exe}')
    env = os.environ.copy()
    env['TDO_DEVKIT_PATH'] = str(devkit)
    env['PATH'] = os.pathsep.join([str(bindir), str(toolsdir), env.get('PATH', '')])

    native = ROOT / 'src/ports/native'
    common = ROOT / 'src/ports/common'
    port_dir = ROOT / 'src/ports/3do'
    flags = [
        '-O2', '-zpno_check_stack', '-bigend', '-za1', '-zi4',
        '-fpu', 'none', '-arch', '3',
        '-apcs', '3/32/nofp/swst/wide/softfp',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_3DO', '-DMACONDO_CONSOLE_SAVE',
        '-DMACONDO_NO_MODE7_MIPS',
        '-DMACONDO_DISC_EXTERNAL_ASSETS',
        '-DMACONDO_HAS_VIDEO', '-DMACONDO_NO_PL_MPEG', '-DMACONDO_VIDEO_FREESTANDING',
        '-DVIDEO_STATIC_MAX_W=240u', '-DVIDEO_STATIC_MAX_H=180u',
        '-DVIDEO_STATIC_MAX_FRAMES=1200u', '-DVIDEO_STATIC_FRAME_CAP=49152u',
        '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
        '-DMACONDO_TARGET_PORT=49',
        '-I' + str(build_dir), '-I' + str(port_dir),
        '-I' + str(port_dir / 'compat'),
        '-I' + str(devkit / 'include/3do'),
        '-I' + str(devkit / 'include/community'),
        '-I' + str(native), '-I' + str(common),
    ]
    plat_c90 = build_dir / 'plat_console.c'
    plat_c90.write_text(_c90_plat_console(
        (native / 'plat_console.c').read_text(encoding='utf-8')), encoding='utf-8')
    sources = [
        build_dir / 'game_aot.c', native / 'maco_core.c', plat_c90,
        port_dir / 'backend.c', port_dir / 'audio.c', port_dir / 'storage.c',
        common / 'video.c',
        port_dir / 'plat_3do.c',
    ]
    objects = []
    for index, source in enumerate(sources):
        obj = build_dir / f'3do-{index}.o'
        result = subprocess.run([armcc, *flags, '-c', str(source), '-o', str(obj)],
                                cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('3DO compile failed:\n' +
                             result.stderr.decode('utf-8', 'replace') +
                             result.stdout.decode('utf-8', 'replace'))
        objects.append(obj)

    launchme = build_dir / 'LaunchMe'
    libs = [
        '3dlib.lib', 'audio.lib', 'codec.lib', 'compression.lib', 'cpluslib.lib',
        'DataAcq.lib', 'DataAcqShuttle.lib', 'DS.lib', 'DSShuttle.lib',
        'exampleslib.lib', 'filesystem.lib', 'graphics.lib', 'input.lib',
        'international.lib', 'intmath.lib', 'lib3do.lib', 'music.lib',
        'mvelib.lib', 'operamath.lib', 'pgl.lib', 'string.lib',
        'Subscriber.lib', 'swi.lib',
    ]
    lib_paths = [str(devkit / 'lib/3do' / name) for name in libs
                 if (devkit / 'lib/3do' / name).is_file()]
    for name in ('cpplib.lib', 'example_folio.lib', 'svc_funcs.lib',
                 'svc_mem.lib', 'libc.lib'):
        candidate = devkit / 'lib/community' / name
        if candidate.is_file():
            lib_paths.append(str(candidate))
    link = [
        armlink, '-o', str(launchme),
        '-match', '0x1', '-nodebug', '-noscanlib', '-nozeropad', '-remove',
        '-aif', '-reloc', '-dupok', '-ro-base', '0',
        str(devkit / 'lib/3do/cstartup.o'),
        *lib_paths,
        *map(str, objects),
    ]
    result = subprocess.run(link, cwd=build_dir, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('3DO link failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    result = subprocess.run(
        [modbin, '--name=MACONDO', '--time', '--stack=16384',
         str(launchme), str(launchme)],
        cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode:
        raise ValueError('3DO modbin failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))

    takeme = build_dir / 'takeme'
    shutil.copytree(devkit / 'takeme/System', takeme / 'System')
    for name in ('AppStartup', 'BannerScreen'):
        shutil.copy2(devkit / 'takeme' / name, takeme / name)
    shutil.copy2(launchme, takeme / 'LaunchMe')
    cd_dir = build_dir / 'cd'
    if cd_dir.is_dir():
        for af in sorted(p for p in cd_dir.iterdir() if p.is_file()):
            shutil.copy2(af, takeme / af.name)
    iso = build_dir / 'game.iso'
    result = subprocess.run(
        [packer, 'pack', str(takeme), '-o', str(iso)],
        cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode or not iso.is_file():
        raise ValueError('3DO 3dt pack failed:\n' +
                         result.stderr.decode('utf-8', 'replace') +
                         result.stdout.decode('utf-8', 'replace'))
    return iso


def build_3do_iso(output_iso: Path, config=None, source_path: Path | None = None,
                  pcode_bytes: bytes | None = None) -> Path:
    """Build a native 3DO game ISO (with source/pcode) or the legacy PoC ISO."""
    output_iso = Path(output_iso).resolve()
    output_iso.parent.mkdir(parents=True, exist_ok=True)
    if source_path is not None and pcode_bytes is not None:
        devkit = _3do_devkit_path(config)
        if devkit is None:
            raise ValueError('Missing 3DO devkit (trapexit/3do-devkit) in '
                             '.toolchain/3do-devkit or MACONDO_3DO_DEVKIT')
        work = ROOT / 'build'
        work.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='maco-3do-', dir=work) as tmp:
            iso = _build_3do_native(Path(tmp), Path(source_path), pcode_bytes,
                                    config, devkit)
            shutil.copy2(iso, output_iso)
        return output_iso

    # Legacy PoC path (no game source): tiny AIF image in a minimal OperaFS ISO.
    devkitarm = None
    if config is not None:
        devkitarm = config.path_value('devkitarm', '')
    if devkitarm is None or not devkitarm.is_dir():
        candidate = ROOT / '.toolchain' / 'devkitPro' / 'devkitARM'
        if candidate.is_dir():
            devkitarm = candidate

    payload = None
    if devkitarm and devkitarm.is_dir():
        ext = '.exe' if os.name == 'nt' else ''
        gcc = devkitarm / 'bin' / f'arm-none-eabi-gcc{ext}'
        objcopy = devkitarm / 'bin' / f'arm-none-eabi-objcopy{ext}'
        if gcc.is_file() and objcopy.is_file():
            with tempfile.TemporaryDirectory(prefix='maco-3do-') as tmp:
                elf = Path(tmp) / '3do.elf'
                raw = Path(tmp) / '3do.bin'
                subprocess.run([
                    str(gcc), '-mbig-endian', '-march=armv4', '-marm',
                    '-mno-thumb-interwork', '-fno-builtin', '-ffreestanding',
                    '-Os', '-Wa,-march=armv3', '-nostdlib',
                    '-T', str(ROOT / 'src/ports/3do/link_3do.ld'),
                    str(ROOT / 'src/ports/3do/crt0_3do.s'),
                    str(ROOT / 'src/ports/3do/poc_3do.c'),
                    '-o', str(elf),
                ], check=True)
                subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(raw)], check=True)
                payload = raw.read_bytes()

    if payload is None:
        payload = struct.pack('>II', 0xE3A00000, 0xE1A0F00E)

    aif = _build_3do_aif(payload)
    SECTOR = 2048
    aif_sectors = max(1, (len(aif) + SECTOR - 1) // SECTOR)
    total_sectors = max(16, 2 + aif_sectors)

    vol = bytearray(SECTOR)
    vol[0:8] = bytes([0x01, 0x5A, 0x5A, 0x5A, 0x5A, 0x5A, 0x01, 0x00])
    vol[0x28:0x48] = b'MACONDO3DO'.ljust(32, b'\x00')
    struct.pack_into('>II', vol, 0x4C, SECTOR, total_sectors)
    struct.pack_into('>II', vol, 0x64, 1, 1)

    root_dir = bytearray(SECTOR)
    struct.pack_into('>iiIII', root_dir, 0x00, -1, -1, 0, 0x5C, 0x14)
    entry_off = 0x14
    struct.pack_into('>IIII', root_dir, entry_off,
                     0x00000002, 0x00000001, 0x2A657865, SECTOR)
    struct.pack_into('>III', root_dir, entry_off + 0x10,
                     len(aif), 0, 2)
    root_dir[entry_off + 0x1C:entry_off + 0x3C] = b'LaunchMe'.ljust(32, b'\x00')

    disc = bytearray()
    disc.extend(vol)
    disc.extend(root_dir)
    disc.extend(aif + b'\x00' * (aif_sectors * SECTOR - len(aif)))
    if len(disc) < total_sectors * SECTOR:
        disc.extend(b'\x00' * (total_sectors * SECTOR - len(disc)))
    output_iso.write_bytes(bytes(disc))
    return output_iso

def _z88dk_zcc(config=None) -> Path:
    import os
    z88dk_dir = None
    if config is not None and hasattr(config, 'path_value'):
        z88dk_dir = config.path_value('z88dk', '')
    if not z88dk_dir or not str(z88dk_dir):
        z88dk_dir = ROOT / '.toolchain' / 'z88dk' / 'z88dk'
    z88dk_dir = Path(z88dk_dir)
    ext = '.exe' if os.name == 'nt' else ''
    zcc = z88dk_dir / 'bin' / f'zcc{ext}'
    if not zcc.is_file():
        raise ValueError(f'Missing z88dk zcc for Astrocade: {zcc}')
    return zcc


def _map_symbol(map_text: str, name: str) -> int:
    for line in map_text.splitlines():
        parts = line.split()
        if parts and parts[0] == name and '= $' in line:
            return int(line.split('= $', 1)[1].split()[0], 16)
    raise ValueError(f'Symbol {name} not found in z88dk map')


def build_astrocade_rom(output_bin: Path, source_path: Path | None = None,
                        pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native Astrocade AOT game as a 256 KiB banked .bin.

    Code and variables execute from the Blue Ram 32K expansion at 0x6000;
    banks 0..7 hold the z88dk image copied by the autostart loader in the
    fixed bank (last 4 KiB), and banks 8..62 hold 2bpp assets. The MAME
    command line must mount ``-exp blue_ram_32k``.
    """
    import hashlib
    import json
    import os
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header

    output_bin = Path(output_bin).resolve()
    output_bin.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('astrocade native build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')
    zcc = _z88dk_zcc(config)
    z88dk_dir = zcc.parent.parent
    env = os.environ.copy()
    env['ZCCCFG'] = str(z88dk_dir / 'lib' / 'config') + os.sep
    env['PATH'] = str(z88dk_dir / 'bin') + os.pathsep + env.get('PATH', '')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    with tempfile.TemporaryDirectory(prefix='.maco-astrocade-', dir=output_bin.parent) as temporary:
        build_dir = Path(temporary)
        code, program, translator = generate(pcode_bytes, 'astrocade', caps, 16,
                                             max_array_cells=1024)
        if translator.uses_script_map:
            raise ValueError('Astrocade native AOT does not support scripted tilemaps yet')
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
        if cells > 1024:
            raise ValueError(f'Astrocade array cell budget exceeded: {cells}')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            '#define MACO_MAX_ENTITIES 16\n'
            '#define MACO_VIEW_W 160\n'
            '#define MACO_VIEW_H 102\n'
            '#define MACO_CAM_Y 138\n'
            f'#define MACONDO_ARRAY_CELLS {cells}\n'
            '#define MACO_USE_STRINGS 1\n' + feature_defines(translator),
            encoding='ascii')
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
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'astrocade',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/astrocade'
        sources = [
            build_dir / 'game_aot.c',
            build_dir / 'game_console_assets.c',
            native / 'maco_core.c',
            native / 'plat_console.c',
            port_dir / 'backend.c',
            port_dir / 'audio.c',
            port_dir / 'storage.c',
            port_dir / 'plat_astrocade.c',
            port_dir / 'crt_stub.asm',
        ]
        zcc_args = [
            str(zcc), '+astrocde', '-subtype=default', '-vn', '-O2', '-compiler=sdcc',
            '-m',
            '-pragma-define:CRT_ORG_CODE=0x6000',
            '-pragma-define:REGISTER_SP=0xDFF0',
            '-pragma-define:CRT_MODEL=0',
            '-pragma-define:CRT_TRIM_BSS=1',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_ASTROCADE', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
            '-DMACONDO_TARGET_PORT=51',
            '-I' + str(build_dir), '-I' + str(port_dir),
            '-I' + str(native), '-I' + str(common),
            '-I' + str(ROOT / 'src' / 'hal'),
            '-o', str(build_dir / 'maco'),
            *[str(source) for source in sources],
        ]
        result = subprocess.run(zcc_args, cwd=build_dir, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Astrocade zcc build failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-8000:] +
                             result.stdout.decode('utf-8', 'replace')[-4000:])
        image_path = build_dir / 'maco'
        map_path = build_dir / 'maco.map'
        if not image_path.is_file() or not map_path.is_file():
            raise ValueError('z88dk did not produce the Astrocade code image/map')
        code_image = image_path.read_bytes()
        map_text = map_path.read_text(encoding='utf-8', errors='replace')
        entry = _map_symbol(map_text, 'start')
        bss_end = _map_symbol(map_text, '__BSS_END_tail')
        code_banks = (len(code_image) + 4031) // 4032
        if code_banks > 8:
            raise ValueError(f'Astrocade code image ({len(code_image)} bytes) exceeds banks 0..7')
        if bss_end > 0xDF00:
            raise ValueError(f'Astrocade BSS ends at 0x{bss_end:04x}, too close to the 0xDFF0 stack')

        loader_lines = ['.z80', '.org 0x2000', '  jp loader', 'loader:', '  di']
        offset = 0
        bank = 0
        while offset < len(code_image):
            chunk = min(4032, len(code_image) - offset)
            loader_lines += [
                f'  ld a, (0x{0x3FC0 + bank:04X})',
                '  ld hl, 0x3000',
                f'  ld de, 0x{0x6000 + offset:04X}',
                f'  ld bc, 0x{chunk:04X}',
                '  ldir',
            ]
            offset += chunk
            bank += 1
        loader_lines.append(f'  jp 0x{entry:04X}')
        loader_asm = build_dir / 'loader.asm'
        loader_asm.write_text('\n'.join(loader_lines) + '\n', encoding='ascii')
        loader = _assemble_naken(loader_asm, build_dir / 'loader_raw.bin', 4096, 0xFF,
                                 config=config)
        if len(loader) != 4096:
            raise ValueError('Astrocade loader must fit the fixed 4 KiB bank')

        asset_bytes = (build_dir / 'astrocade_assets.bin').read_bytes()
        if len(asset_bytes) % 4032:
            raise ValueError('Astrocade asset bank data is not bank-aligned')
        asset_banks = len(asset_bytes) // 4032
        if resources.get('asset_banks_start') != 8:
            raise ValueError('Astrocade asset banks must start at cart bank 8')
        if 8 + asset_banks > 63:
            raise ValueError('Astrocade assets exceed cartridge banks 8..62')

        cart = bytearray(b'\xFF') * 0x40000
        for index in range(code_banks):
            chunk = code_image[index * 4032:(index + 1) * 4032]
            base = index * 0x1000
            cart[base:base + len(chunk)] = chunk
        for index in range(asset_banks):
            chunk = asset_bytes[index * 4032:(index + 1) * 4032]
            base = (8 + index) * 0x1000
            cart[base:base + 4032] = chunk
        cart[0x3F000:0x40000] = loader
        output_bin.write_bytes(bytes(cart))
    return output_bin


def _loopy_toolchain(config=None):
    """Locate the big-endian SH-2 ELF GCC toolchain for the Loopy port."""
    import os
    if config is None:
        try:
            from build_port import Config
            candidate = Config(ROOT / 'maco.config')
            if candidate.path.is_file():
                config = candidate
        except Exception:
            config = None
    ext = '.exe' if os.name == 'nt' else ''
    name = f'sh2eb-elf-gcc{ext}'
    candidates = []
    for env_name in ('MACO_SH2EB_GCC', 'MACONDO_SH2EB_GCC'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('sh2eb_gcc', '')
        if value:
            candidates.append(Path(value))
    candidates.extend([
        ROOT / '.toolchain' / 'console-ports' / 'yaul-win64' / 'sh2eb-elf' / 'bin' / name,
        ROOT / '.toolchain' / 'console-ports' / 'sh2eb-elf' / 'bin' / name,
        Path(name),
    ])
    for candidate in candidates:
        if candidate.is_file():
            return candidate
        found = shutil.which(str(candidate))
        if found:
            return Path(found)
    return None


def build_loopy_rom(output_bin: Path, source_path: Path | None = None,
                    pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native Casio Loopy AOT game as a 2 MiB cartridge .bin.

    The SH7021 executes big-endian code from the cartridge at 0x0E000000 with
    work RAM at 0x09000000 and the RH-7500 VDP at 0x0C000000. The output image
    is padded to 2 MiB and byte-swapped per 16-bit word to match MAME's raw
    casloopy cartridge slot format (little-endian words on disk, big-endian
    CPU access). The header receives the BIOS-required ROM range and checksum.
    """
    import hashlib
    import json
    import os
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header

    output_bin = Path(output_bin).resolve()
    output_bin.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('loopy native build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')
    gcc = _loopy_toolchain(config)
    if gcc is None:
        raise ValueError('Missing SH-2 big-endian GCC for Loopy (sh2eb-elf-gcc; expected in .toolchain/console-ports/yaul-win64/sh2eb-elf/bin or set MACO_SH2EB_GCC)')
    ext = '.exe' if os.name == 'nt' else ''
    objcopy = gcc.with_name(f'sh2eb-elf-objcopy{ext}')
    if not objcopy.is_file():
        raise ValueError(f'Missing sh2eb-elf-objcopy next to {gcc}')

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    with tempfile.TemporaryDirectory(prefix='.maco-loopy-', dir=output_bin.parent) as temporary:
        build_dir = Path(temporary)
        code, program, translator = generate(pcode_bytes, 'loopy', caps, 200,
                                             max_array_cells=4096)
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
        if cells > 4096:
            raise ValueError(f'Loopy array cell budget exceeded: {cells}')
        entities = translator.entity_slots
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            f'#define MACO_MAX_ENTITIES {entities}\n'
            '#define MACO_VIEW_W 256\n'
            '#define MACO_VIEW_H 224\n'
            '#define MACO_CAM_Y 16\n'
            f'#define MACONDO_ARRAY_CELLS {cells}\n'
            '#define MACO_USE_STRINGS 1\n'
            f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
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
            '#define maco_set_audio_pan maco_console_set_audio_pan\n' + feature_defines(translator),
            encoding='ascii')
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
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'loopy',
                                   native_maps=True)
        if resources.get('asset_banks') and resources.get('asset_banks') > 0:
            raise ValueError('Unexpected banked assets for Loopy')
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/loopy'
        c_sources = [
            build_dir / 'game_aot.c',
            build_dir / 'game_console_assets.c',
            native / 'maco_core.c',
            native / 'plat_console.c',
            port_dir / 'backend.c',
            port_dir / 'audio.c',
            port_dir / 'storage.c',
            port_dir / 'plat_loopy.c',
            port_dir / 'loopy_libc.c',
        ]
        asm_sources = [
            port_dir / 'crt0.s',
            port_dir / 'sh1_libgcc.s',
        ]
        elf = build_dir / 'loopy.elf'
        map_path = build_dir / 'loopy.map'
        raw_path = build_dir / 'loopy_native.bin'
        from loopy_sh1 import (patch_assembly, overflow_branch_lines,
                               pcrel_overflow_lines, expand_overflow_branches,
                               expand_overflow_pcrel_loads)
        compile_flags = [
            '-m2', '-mb', '-O2', '-fno-delayed-branch', '-fno-jump-tables',
            '-ffreestanding', '-fno-builtin',
            '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
            '-fomit-frame-pointer', '-fno-strict-aliasing',
            '-fno-tree-loop-distribute-patterns',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_LOOPY', '-DMACONDO_CONSOLE_SAVE',
            '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
            '-DMACONDO_TARGET_PORT=52',
            '-I' + str(build_dir), '-I' + str(port_dir),
            '-I' + str(native), '-I' + str(common), '-I' + str(ROOT / 'src' / 'hal'),
        ]
        # The Casio Loopy SH7021 is an SH-1 CPU and the Yaul GCC only targets
        # SH-2, so compile to assembly, rewrite the SH-2-only instructions
        # (BRAF/DT/MUL.L), and let the assembler enforce --isa=sh.
        objects = []
        for source in c_sources:
            asm_path = build_dir / (source.stem + '.s')
            obj_path = build_dir / (source.stem + '.o')
            result = subprocess.run([str(gcc), *compile_flags, '-S', '-o',
                                     str(asm_path), str(source)],
                                    cwd=build_dir, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('Loopy sh2eb-elf-gcc compile failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-8000:])
            asm_path.write_text(
                patch_assembly(asm_path.read_text(encoding='utf-8'), source.name),
                encoding='utf-8')
            branch_tag = [0]
            for _attempt in range(200):
                result = subprocess.run([str(gcc), '-m2', '-mb', '-c', '-Wa,--isa=sh',
                                         '-o', str(obj_path), str(asm_path)],
                                        cwd=build_dir, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE)
                if not result.returncode:
                    break
                error_text = result.stderr.decode('utf-8', 'replace')
                overflows = overflow_branch_lines(error_text)
                pcrel = pcrel_overflow_lines(error_text)
                if not overflows and not pcrel:
                    raise ValueError('Loopy SH-1 assembly failed:\n' +
                                     error_text[-8000:])
                asm_lines = asm_path.read_text(encoding='utf-8').splitlines()
                if overflows:
                    expand_overflow_branches(asm_lines, overflows, branch_tag)
                else:
                    expand_overflow_pcrel_loads(asm_lines, pcrel, branch_tag)
                asm_path.write_text('\n'.join(asm_lines) + '\n', encoding='utf-8')
            else:
                raise ValueError('Loopy SH-1 branch relaxation did not converge')
            if result.returncode:
                raise ValueError('Loopy SH-1 assembly failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-8000:])
            objects.append(obj_path)
        for source in asm_sources:
            obj_path = build_dir / (source.stem + '.o')
            result = subprocess.run([str(gcc), '-m2', '-mb', '-c', '-Wa,--isa=sh',
                                     '-o', str(obj_path), str(source)],
                                    cwd=build_dir, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('Loopy SH-1 assembly failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-8000:])
            objects.append(obj_path)
        command = [
            str(gcc), '-m2', '-mb', '-nostdlib', '-nostartfiles',
            '-Wl,-T,' + str(port_dir / 'loopy.ld'),
            '-Wl,-Map=' + str(map_path),
            '-Wl,--gc-sections',
            '-o', str(elf),
            *[str(obj) for obj in objects],
        ]
        result = subprocess.run(command, cwd=build_dir, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('Loopy SH-1 link failed:\n' +
                             result.stderr.decode('utf-8', 'replace')[-8000:] +
                             result.stdout.decode('utf-8', 'replace')[-4000:])
        if not elf.is_file():
            raise ValueError('Loopy toolchain did not produce an ELF image')
        result = subprocess.run([str(objcopy), '-O', 'binary', str(elf), str(raw_path)],
                                cwd=build_dir, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if result.returncode or not raw_path.is_file():
            raise ValueError('Loopy objcopy failed:\n' + result.stderr.decode('utf-8', 'replace')[-4000:])
        native_data = bytearray(raw_path.read_bytes())
        if len(native_data) < 0x500 or len(native_data) & 1:
            raise ValueError(f'Loopy native image has unexpected size {len(native_data)}')
        rom_size = 2 * 1024 * 1024
        if len(native_data) > rom_size:
            raise ValueError(f'Loopy cartridge image ({len(native_data)} bytes) exceeds 2 MiB')
        checksum = 0
        for offset in range(0x80, len(native_data), 2):
            checksum = (checksum + struct.unpack_from('>H', native_data, offset)[0]) & 0xFFFFFFFF
        struct.pack_into('>I', native_data, 0, 0x0E000080)
        struct.pack_into('>I', native_data, 4, 0x0E000000 + len(native_data) - 2)
        struct.pack_into('>I', native_data, 8, checksum)
        struct.pack_into('>I', native_data, 12, 0xFFFFFFFF)
        struct.pack_into('>I', native_data, 16, 0x02000000)
        struct.pack_into('>I', native_data, 20, 0x02001FFF)
        struct.pack_into('>I', native_data, 24, 0xFFFFFFFE)
        native_data.extend(b'\xFF' * (rom_size - len(native_data)))
        for offset in range(0, rom_size, 2):
            native_data[offset], native_data[offset + 1] = native_data[offset + 1], native_data[offset]
        output_bin.write_bytes(bytes(native_data))
    return output_bin


def _ti99_toolchain_paths(config=None):
    """Locate the local TMS9900 GCC 4.4 (tigcc) toolchain + Cygwin DLLs."""
    import os
    if config is None:
        try:
            from build_port import Config
            candidate = Config(ROOT / 'maco.config')
            if candidate.path.is_file():
                config = candidate
        except Exception:
            config = None
    exe = '.exe' if os.name == 'nt' else ''
    candidates = []
    for env_name in ('MACO_TMS9900_GCC', 'MACONDO_TMS9900_GCC', 'TMS9900_GCC'):
        value = os.environ.get(env_name)
        if value:
            candidates.append(Path(value))
    if config is not None and hasattr(config, 'path_value'):
        value = config.path_value('tms9900_gcc', '')
        if value:
            candidates.append(Path(value))
    base = ROOT / '.toolchain' / 'tms9900-gcc'
    candidates.extend([base / 'tigcc', base])
    if base.is_dir():
        for child in sorted(base.iterdir()):
            if child.is_dir():
                candidates.append(child)
                if (child / 'tigcc').is_dir():
                    candidates.append(child / 'tigcc')
    for root in candidates:
        root = Path(root)
        if not ((root / 'gcc').is_dir() or (root / 'tigcc').is_dir()):
            continue
        if not (root / 'gcc').is_dir() and (root / 'tigcc').is_dir():
            root = root / 'tigcc'
        gcc = root / 'gcc' / 'bin' / f'tms9900-gcc{exe}'
        asm = root / 'binutils' / 'bin' / f'tms9900-as{exe}'
        ld = root / 'binutils' / 'bin' / f'tms9900-ld{exe}'
        objcopy = root / 'binutils' / 'bin' / f'tms9900-objcopy{exe}'
        if gcc.is_file() and asm.is_file() and ld.is_file() and objcopy.is_file():
            return {'root': root.resolve(), 'gcc': gcc.resolve(),
                    'as': asm.resolve(), 'ld': ld.resolve(),
                    'objcopy': objcopy.resolve()}
    return None


def _elf_phdrs(data: bytes):
    """Return PT_LOAD program headers from a big-endian ELF32 image."""
    import struct
    if data[:4] != b'\x7fELF' or data[4] != 1 or data[5] != 2:
        raise ValueError('TI-99 linker output is not a big-endian ELF32 file')
    phoff = struct.unpack_from('>I', data, 28)[0]
    phentsize = struct.unpack_from('>H', data, 42)[0]
    phnum = struct.unpack_from('>H', data, 44)[0]
    result = []
    for i in range(phnum):
        values = struct.unpack_from('>IIIIIIII', data, phoff + i * phentsize)
        if values[0] == 1:  # PT_LOAD
            result.append({'offset': values[1], 'vaddr': values[2],
                           'paddr': values[3], 'filesz': values[4],
                           'memsz': values[5]})
    return result


def _pack_ti99_bank(data: bytes, bank_name: str) -> bytes:
    """Extract one 8 KiB >6000 cartridge bank (including ROM-loaded .data)."""
    cart = bytearray(b'\xFF' * 8192)
    for segment in _elf_phdrs(data):
        if 0x6000 <= segment['paddr'] < 0x8000 and segment['filesz']:
            offset = segment['paddr'] - 0x6000
            length = segment['filesz']
            if offset + length > len(cart):
                raise ValueError(
                    f'TI-99 {bank_name} ROM image overflow: {offset + length} > 8192 bytes')
            cart[offset:offset + length] = data[segment['offset']:
                                                segment['offset'] + length]
    return bytes(cart)


def build_ti99_rom(output_bin: Path, source_path: Path | None = None,
                   pcode_bytes: bytes | None = None, config=None) -> Path:
    """Build the native AOT TI-99/4A game as a 16 KiB paged (2 x 8K) cartridge.

    Bank 0 holds the console header/startup/game/core runtime, while bank 1
    holds the VDP backend, its Graphics II assets and the SN94624 audio driver.
    Cross-bank calls use fixed trampolines at >7F00/>7F04/>7FD8/>7FDC/>7FE0;
    the 32 KiB expansion RAM is shared (bank 0 >2080..>2FFF, bank 1
    >3000..>3EFF, stack down from >3FF0). Unreachable function sections are
    pruned before linking because the TMS9900 binutils ignore --gc-sections.
    """
    import hashlib
    import json
    from build_port import Config
    from native_aot import generate, parse_pcode, feature_defines, required_array_cells
    from make_console_assets import compile_assets
    from console_font import write_header
    from ti99_elf import (global_definitions, linked_symbol_values,
                          parse_elf32_be, prune_object, reachable_sections)

    output_bin = Path(output_bin).resolve()
    output_bin.parent.mkdir(parents=True, exist_ok=True)
    if source_path is None or pcode_bytes is None:
        raise ValueError('TI-99 native build requires source and compiled P-code')
    source_path = Path(source_path).resolve()
    if config is None:
        config = Config(ROOT / 'maco.config')
    tools = _ti99_toolchain_paths(config)
    if tools is None:
        raise ValueError('Missing TMS9900 GCC toolchain for TI-99/4A (expected '
                         '.toolchain/tms9900-gcc/tigcc or set tms9900_gcc/TMS9900_GCC)')
    root = tools['root']
    gcc = tools['gcc']
    assembler = tools['as']
    linker = tools['ld']
    objcopy = tools['objcopy']

    caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings',
            'background', 'script_map', 'mode'}
    with tempfile.TemporaryDirectory(prefix='maco-ti99-', dir=ROOT / 'build') as temporary:
        build_dir = Path(temporary)
        code, program, translator = generate(pcode_bytes, 'ti99', caps, 32,
                                             max_array_cells=1024)
        if translator.uses_script_map:
            raise ValueError('TI-99 native AOT does not support scripted tilemaps yet')
        (build_dir / 'game_aot.c').write_text(code, encoding='ascii')
        cells = max(1, required_array_cells(parse_pcode(pcode_bytes)))
        if cells > 1024:
            raise ValueError(f'TI-99 array cell budget exceeded: {cells}')
        (build_dir / 'maco_config.h').write_text(
            '#pragma once\n'
            '#define MACO_MAX_ENTITIES 32\n'
            '#define MACO_VIEW_W 256\n'
            '#define MACO_VIEW_H 192\n'
            '#define MACO_CAM_Y 24\n'
            f'#define MACONDO_ARRAY_CELLS {cells}\n'
            '#define MACO_USE_STRINGS 1\n'
            '#define MACO_SCRIPT_MAP 0\n' +
            feature_defines(translator), encoding='ascii')
        try:
            namespace = source_path.relative_to(ROOT).as_posix()
        except ValueError:
            namespace = source_path.parent.name + '/' + source_path.name
        save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
        title = ''.join(c if 32 <= ord(c) < 127 and c not in '\\"' else '_'
                        for c in source_path.parent.name.upper())[:16].ljust(16)
        (build_dir / 'game_console_save.h').write_text(
            f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n'
            f'#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
            f'#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
        write_header(build_dir / 'game_console_font.h')
        resources = compile_assets(source_path, pcode_bytes, build_dir, 'ti99',
                                   native_maps=True)
        (build_dir / 'console_assets.json').write_text(json.dumps(resources), encoding='utf-8')

        env = os.environ.copy()
        env['PATH'] = os.pathsep.join([
            str(root / 'cygwin'), str(root), str(root / 'gcc' / 'bin'),
            str(root / 'binutils' / 'bin'),
            str(root / 'gcc' / 'libexec' / 'gcc' / 'tms9900' / '4.4.0'),
            env.get('PATH', '')])
        native = ROOT / 'src/ports/native'
        common = ROOT / 'src/ports/common'
        port_dir = ROOT / 'src/ports/ti99'
        bank0_sources = [
            ('game_aot', build_dir / 'game_aot.c'),
            ('maco_core', native / 'maco_core.c'),
            ('plat_console', native / 'plat_console.c'),
            ('memory', common / 'freestanding' / 'memory.c'),
            ('storage', port_dir / 'storage.c'),
            ('plat_ti99', port_dir / 'plat_ti99.c'),
        ]
        bank1_sources = [
            ('backend', port_dir / 'backend.c'),
            ('audio', port_dir / 'audio.c'),
        ]
        # TMS9900 GCC 4.4 miscompiles some indexed copies/loops at -Os (and
        # ICEs in maco_core at -O1); -fno-gcse/-fno-tree-ter plus split array
        # lookups in the shared runtime avoid bogus symbol+offset references.
        flags = [
            '-Os', '-fno-gcse', '-fno-tree-ter',
            '-fno-inline-small-functions', '-std=gnu99',
            '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
            '-fno-common', '-ffunction-sections', '-fdata-sections',
            '-fomit-frame-pointer', '-fno-asynchronous-unwind-tables',
            '-fno-unwind-tables', '-Wall', '-Wextra',
            f'-B{(root / "binutils" / "bin").as_posix()}/tms9900-',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_TI99',
            '-DMACONDO_DISABLE_PERSISTENCE', '-DMACONDO_DISABLE_FILE_PCODE',
            '-DMACONDO_DISABLE_SAVE_CODEC', '-DMACONDO_TARGET_PORT=50',
            '-I' + str(build_dir), '-I' + str(port_dir),
            '-I' + str(native), '-I' + str(common),
            '-I' + str(port_dir / 'compat'),
            '-I' + str(common / 'freestanding'),
        ]

        def compile_c(source: Path, obj: Path) -> None:
            result = subprocess.run([str(gcc), *flags, '-c', str(source), '-o', str(obj)],
                                    cwd=build_dir, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('TI-99 compile failed for ' + source.name + ':\n' +
                                 result.stderr.decode('utf-8', 'replace')[-6000:] +
                                 result.stdout.decode('utf-8', 'replace')[-2000:])

        def assemble(source: Path, obj: Path) -> None:
            result = subprocess.run([str(assembler), str(source), '-o', str(obj)],
                                    cwd=build_dir, env=env,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode:
                raise ValueError('TI-99 assemble failed for ' + source.name + ':\n' +
                                 result.stderr.decode('utf-8', 'replace')[-3000:])

        def link_elf(linker_script: Path, map_file: Path, elf_file: Path,
                     objects: list[Path]) -> None:
            result = subprocess.run(
                [str(linker), '-T', str(linker_script), f'-Map={map_file}',
                 '-o', str(elf_file), *map(str, objects)],
                cwd=build_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if result.returncode or not elf_file.is_file():
                raise ValueError('TI-99 link failed:\n' +
                                 result.stderr.decode('utf-8', 'replace')[-6000:] +
                                 result.stdout.decode('utf-8', 'replace')[-2000:])

        bank0_items = []
        for label, source in bank0_sources:
            obj = build_dir / f'b0-{label}.o'
            compile_c(source, obj)
            bank0_items.append({'label': label, 'raw': obj,
                                'parsed': parse_elf32_be(obj), 'prune': True})
        bank1_items = []
        for label, source in bank1_sources:
            obj = build_dir / f'b1-{label}.o'
            compile_c(source, obj)
            bank1_items.append({'label': label, 'raw': obj,
                                'parsed': parse_elf32_be(obj), 'prune': True})

        startup = build_dir / 'start.o'
        assemble(port_dir / 'start.asm', startup)
        bank1_asm = build_dir / 'bank1_asm.o'
        assemble(port_dir / 'bank1.asm', bank1_asm)
        start_item = {'label': 'start', 'raw': startup,
                      'parsed': parse_elf32_be(startup), 'prune': False}
        bank1_asm_parsed = parse_elf32_be(bank1_asm)

        linker_symbols = {'__data_start', '__data_end', '__data_load',
                          '__bss_start', '__bss_end'}

        # First discover which bank1 functions bank0's reachable sections call.
        pre_parsed = [start_item['parsed']] + [item['parsed'] for item in bank0_items]
        _, pre_unresolved = reachable_sections(pre_parsed, {'_start', 'main'})
        b1_defs = global_definitions([bank1_asm_parsed] +
                                     [item['parsed'] for item in bank1_items])
        exported = set()
        for name in sorted(pre_unresolved):
            if name in linker_symbols:
                continue
            if name not in b1_defs:
                raise ValueError(
                    f'TI-99 unresolved symbol outside bank 0/1: {name}')
            _, _, sym = b1_defs[name]
            if sym['type'] == 1:  # STT_OBJECT
                raise ValueError(
                    f'TI-99 cross-bank data reference is not supported: {name}')
            exported.add(name)
        if not exported:
            raise ValueError('TI-99 build found no bank1 functions to export')

        # Prune bank1 C objects and link bank1 (backend + audio + fixed asm).
        b1_parsed_all = [bank1_asm_parsed] + [item['parsed'] for item in bank1_items]
        reach1, unresolved1 = reachable_sections(b1_parsed_all, exported)
        unresolved1 -= linker_symbols
        if unresolved1:
            raise ValueError('TI-99 unresolved bank1 symbols: ' +
                             ', '.join(sorted(unresolved1)[:12]))
        bank1_objects = [bank1_asm]
        for index, item in enumerate(bank1_items):
            keep = {shndx for oi, shndx in reach1 if oi == index + 1}
            pruned = build_dir / f'b1-{item["label"]}-pruned.o'
            prune_object(objcopy, item['parsed'], keep, pruned)
            bank1_objects.append(pruned)
        bank1_elf = build_dir / 'bank1.elf'
        link_elf(port_dir / 'link_bank1.ld', build_dir / 'bank1.map',
                 bank1_elf, bank1_objects)
        bank1_linked = parse_elf32_be(bank1_elf)
        data_sec = next((sec for sec in bank1_linked['sections']
                         if sec['name_str'] == '.data'), None)
        if data_sec is not None and data_sec['size']:
            raise ValueError(
                f'TI-99 bank1 has {data_sec["size"]} bytes of initialised .data '
                '(bank1 startup data copy is not implemented; initialise in code)')
        bank1_values = linked_symbol_values(bank1_linked)
        bank1_addrs = {}
        for name in sorted(exported):
            addr = bank1_values.get(name)
            if addr is None or not (0x6000 <= addr < 0x7F00):
                raise ValueError(
                    f'TI-99 bank1 function {name} has invalid address {addr!r}')
            bank1_addrs[name] = addr

        # Emit bank0 wrappers: load bank1 target into scratch R0, jump to the
        # fixed >7F00 bank switch.  The fixed trampoline tail-calls R0.
        wrapper_lines = ['* Generated TI-99 bank0-to-bank1 call wrappers', '\t.text']
        for name in sorted(exported):
            wrapper_lines.extend([
                f'\t.global {name}', f'{name}:',
                f'\tli r0, >{bank1_addrs[name]:04X}', '\tb @>7F00',
            ])
        wrappers_asm = build_dir / 'wrappers.asm'
        wrappers_asm.write_text('\n'.join(wrapper_lines) + '\n', encoding='ascii')
        wrappers_obj = build_dir / 'wrappers.o'
        assemble(wrappers_asm, wrappers_obj)
        wrappers_parsed = parse_elf32_be(wrappers_obj)

        # Prune bank0 C objects against the real call graph (including wrappers).
        b0_parsed_all = [start_item['parsed'], wrappers_parsed] + [
            item['parsed'] for item in bank0_items]
        reach0, unresolved0 = reachable_sections(b0_parsed_all, {'_start', 'main'})
        unresolved0 -= linker_symbols
        if unresolved0:
            raise ValueError('TI-99 unresolved bank0 symbols: ' +
                             ', '.join(sorted(unresolved0)[:12]))
        bank0_objects = [startup, wrappers_obj]
        for index, item in enumerate(bank0_items):
            keep = {shndx for oi, shndx in reach0 if oi == index + 2}
            pruned = build_dir / f'b0-{item["label"]}-pruned.o'
            prune_object(objcopy, item['parsed'], keep, pruned)
            bank0_objects.append(pruned)
        bank0_elf = build_dir / 'bank0.elf'
        link_elf(port_dir / 'link_bank0.ld', build_dir / 'bank0.map',
                 bank0_elf, bank0_objects)
        bank0_data = bank0_elf.read_bytes()
        bank1_data = bank1_elf.read_bytes()
        bank0_image = _pack_ti99_bank(bank0_data, 'bank0')
        bank1_image = _pack_ti99_bank(bank1_data, 'bank1')
        if bank0_image[:2] != b'\xAA\x01':
            raise ValueError('TI-99 cartridge header missing (expected AA 01)')
        output_bin.write_bytes(bank0_image + bank1_image)
    return output_bin


def build_direct_asm_rom(port: str, output_path: Path, pcode_bytes: bytes,
                         config=None) -> Path:
    """Compile P-code through the zero-stack F8/8048 direct assembly backend."""
    from direct_asm_backend import F8Compiler, O2Compiler
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if pcode_bytes is None:
        raise ValueError(f'{port} native AOT build requires compiled P-code')
    spec = DIRECT_ASM_SPECS.get(port)
    if spec is None:
        raise ValueError(f'Unknown direct-assembly port: {port}')
    compiler = (F8Compiler if port == 'channelf' else O2Compiler)(bytes(pcode_bytes))
    asm_text = compiler.generate()
    with tempfile.TemporaryDirectory(prefix=f'maco-{port}-') as tmp:
        asm_file = Path(tmp) / f'{port}.asm'
        asm_file.write_text(asm_text, encoding='ascii')
        raw_out = Path(tmp) / f'{port}.bin'
        rom = _assemble_naken(asm_file, raw_out, spec['pad_size'], spec['fill'], config=config)
    output_path.write_bytes(rom)
    return output_path


def build_phase5_port(port: str, output_path: Path, config=None,
                      source_path: Path | None = None, pcode_bytes: bytes | None = None) -> Path:
    """Build a Phase 5 native port or ROM/CD image at ``output_path``."""
    output_path = Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if port == 'pcfx':
        return build_pcfx_cue(output_path, source_path=source_path,
                              pcode_bytes=pcode_bytes, config=config)
    if port == '3do':
        return build_3do_iso(output_path, config=config,
                             source_path=source_path, pcode_bytes=pcode_bytes)
    if port == 'astrocade' and source_path is not None and pcode_bytes is not None:
        return build_astrocade_rom(output_path, source_path=source_path,
                                   pcode_bytes=pcode_bytes, config=config)
    if port == 'loopy' and source_path is not None and pcode_bytes is not None:
        return build_loopy_rom(output_path, source_path=source_path,
                               pcode_bytes=pcode_bytes, config=config)
    if port == 'ti99':
        if source_path is None or pcode_bytes is None:
            raise ValueError('TI-99 native AOT build requires source and compiled P-code')
        return build_ti99_rom(output_path, source_path=source_path,
                              pcode_bytes=pcode_bytes, config=config)
    if port in DIRECT_ASM_SPECS:
        if pcode_bytes is None:
            raise ValueError(f'{port} native AOT build requires compiled P-code')
        return build_direct_asm_rom(port, output_path, pcode_bytes, config=config)
    raise ValueError(f'Unknown Phase 5 port: {port}')
