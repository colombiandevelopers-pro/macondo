#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Phase 5 (Wave 5) R&D PoC builders and ROM/CD packagers.

Covers:
  - pcfx      (NEC V810 + bootable PC-FX CUE/BIN CD image)
  - 3do       (ARM60 ARMv3 big-endian AIF + OperaFS ISO image)
  - ti99      (TMS9900 8 KiB cartridge ROM via naken_asm)
  - astrocade (Z80 native AOT in a banked 256 KiB cartridge + Blue Ram 32K)
  - loopy     (Hitachi SH-1 big-endian 64 KiB cartridge ROM via naken_asm)
  - channelf  (Fairchild F8 2 KiB cartridge ROM via naken_asm)
  - odyssey2  (Intel 8048 2 KiB cartridge ROM via naken_asm)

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

NAKEN_SPECS = {
    'ti99': {'asm': ROOT / 'src/ports/ti99/poc_ti99.asm', 'pad_size': 8192, 'fill': 0xFF},
    'loopy': {'asm': ROOT / 'src/ports/loopy/poc_loopy.asm', 'pad_size': 65536, 'fill': 0xFF},
    'channelf': {'asm': ROOT / 'src/ports/channelf/poc_channelf.asm', 'pad_size': 2048, 'fill': 0xFF},
    'odyssey2': {'asm': ROOT / 'src/ports/odyssey2/poc_odyssey2.asm', 'pad_size': 2048, 'fill': 0xFF},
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
    for candidate in (ROOT / 'pcfx.rom', Path('C:/RetroArch-Win64/system/pcfx.rom')):
        if candidate.is_file():
            return candidate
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


def _fix_pcfx_asm(text: str) -> str:
    """Work around the LLVM V810 VB backend emitting IN.B/IN.H for unsigned
    memory loads.  On Virtual Boy the I/O map aliases RAM, but on PC-FX IN/OUT
    address the separate port map.  Rewrite them to LD.B/LD.H + mask so all
    memory loads (including our 0x80000000-mapped I/O) use the memory bus."""
    import re
    out = []
    for line in text.splitlines():
        match = re.match(r'^(\s*)in\.([bhw])(\s+.+?,\s*(r\d+))\s*$', line)
        if not match:
            out.append(line)
            continue
        indent, width, operands, dst = match.groups()
        out.append(f'{indent}ld.{width}{operands}')
        if width == 'b':
            out.append(f'{indent}andi 0xff, {dst}, {dst}')
        elif width == 'h':
            out.append(f'{indent}andi 0xffff, {dst}, {dst}')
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
            'background', 'script_map', 'mode'}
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
            f'#define MACONDO_ARRAY_CELLS {max(1, translator.array_cells)}\n'
            '#define MACO_USE_STRINGS 1\n'
            '#define MACO_SCRIPT_MAP 0\n' +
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
            common / 'freestanding' / 'memory.c',
        ]
        flags = [
            '-target', 'v810-unknown-vb', '-mcpu=vb', '-O2', '-std=gnu11',
            '-ffreestanding', '-fno-builtin', '-fno-strict-aliasing',
            '-ffunction-sections', '-fdata-sections', '-fomit-frame-pointer',
            '-fno-asynchronous-unwind-tables', '-fno-unwind-tables',
            '-DMACONDO_NATIVE_AOT', '-DMACONDO_NATIVE_PCFX', '-DMACONDO_CONSOLE_SAVE',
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
            result = subprocess.run([clang, *flags, '-S', str(source), '-o', str(asm)],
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

        disc = bytearray(boot_sector) + sec1 + payload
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
        if old not in source:
            raise ValueError('3DO C90 transform pattern not found: ' + old[:80])
        return source.replace(old, new, 1)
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
            'background', 'script_map', 'mode'}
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
        '#define MACO_SCRIPT_MAP 0\n' + feature_defines(translator),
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


def build_phase5_port(port: str, output_path: Path, config=None,
                      source_path: Path | None = None, pcode_bytes: bytes | None = None) -> Path:
    """Build a Phase 5 native port or PoC ROM/CD image at ``output_path``."""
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
    if port in NAKEN_SPECS:
        spec = NAKEN_SPECS[port]
        with tempfile.TemporaryDirectory(prefix=f'maco-{port}-') as tmp:
            raw_out = Path(tmp) / f'{port}.bin'
            rom = _assemble_naken(spec['asm'], raw_out, spec['pad_size'], spec['fill'], config=config)
            output_path.write_bytes(rom)
            return output_path
    raise ValueError(f'Unknown Phase 5 port: {port}')
