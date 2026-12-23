#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Level 1 ports from ``documentation/ports que faltan - arquitectura final.txt``.

  - svision  Watara Supervision (65C02, 160x160 2bpp LCD) -> 32 KiB .sv ROM
             built with the cc65 ``supervision`` target (no extra SDK).

Every port reuses the AOT translator (``native_aot``), the shared asset
generator (``make_native_8bit_assets``: deduplicated tiles/sprites, shared map
images, precomputed columns) and the common runtime ``maco_core.c`` so that the
optimisations of the existing native ports apply unchanged.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

LEVEL1_PORTS = ('svision', 'arduboy', 'pockstat', 'vmu')
SVISION_ROM_SIZE = 32768


def build_svision(config, source, pcode, output, run, BuildError):
    """Watara Supervision: AOT C -> cc65 -> 32 KiB cartridge image."""
    from build_port import require_file
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    suffix = '.exe' if config.host == 'windows' else ''
    linker = require_file(sdk / 'bin' / ('cl65' + suffix), 'cl65 linker', 'cc65', config)
    if not (sdk / 'lib/supervision.lib').is_file():
        raise BuildError(f'Missing cc65 Supervision library: {sdk / "lib/supervision.lib"} '
                         '(set cc65 in maco.config to a cc65 snapshot with the supervision target)')
    build = config.root / 'build/exports/svision-native'
    build.mkdir(parents=True, exist_ok=True)
    cam_y = 80                       # the 160-pixel view shows world rows 80..239
    code, program, translator = generate(pcode.read_bytes(), 'svision',
                                         {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                         max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 160\n#define MACO_VIEW_H 160\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n'
        + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'svision', SKY_DEFAULT, cam_y), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    # MACO_SV_PROFILE=1 overlays missed-frame / frame counters on the LCD.
    extra_defs = ['-DMACO_SV_PROFILE'] if os.environ.get('MACO_SV_PROFILE') else []
    extra_defs += os.environ.get('MACO_SV_DEFS', '').split()
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-svision-', dir=output.parent) as temporary:
        staged = Path(temporary) / 'game.sv'
        run([linker, '-t', 'supervision', '-Oirs', '-DMACONDO_LOW_RESOURCE', *extra_defs,
             '-I' + str(build), '-I' + str(native), '-m', build / 'game.map', '-o', staged,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_svision.c',
             native / 'svision_fast.s'],
            config.root, env)
        data = staged.read_bytes()
        validate_svision_rom(data, BuildError)
        os.replace(staged, output)
    print(f'Supervision: {len(data):,} of {SVISION_ROM_SIZE:,} bytes, view 160x160, '
          f'{translator.array_cells} array cells')
    print(f'Created native Supervision image: {output}')


def validate_svision_rom(data, BuildError):
    """Check size and the 65C02 vectors (NMI, RESET, IRQ at $FFFA..$FFFF)."""
    if len(data) != SVISION_ROM_SIZE:
        raise BuildError(f'Supervision ROM must be {SVISION_ROM_SIZE} bytes, got {len(data)} '
                         '(banked ROMs are not supported yet)')
    for name, offset in (('NMI', 0x7FFA), ('RESET', 0x7FFC), ('IRQ', 0x7FFE)):
        target = data[offset] | (data[offset + 1] << 8)
        if not 0x8000 <= target <= 0xFFFF:
            raise BuildError(f'Supervision {name} vector ${target:04X} is outside the ROM')




ARDUBOY_FLASH_LIMIT = 28672       # 32 KiB minus the 4 KiB Caterina bootloader
ARDUBOY_RAM_LIMIT = 2048          # 2.5 KiB of SRAM minus 512 bytes of stack


def parse_intel_hex(text, BuildError):
    """Validate every record checksum and return (highest flash address, bytes)."""
    top = base = count = 0
    seen_eof = False
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line:
            continue
        if not line.startswith(':') or len(line) < 11 or len(line) % 2 == 0:
            raise BuildError(f'Arduboy HEX: malformed record on line {number}')
        raw = bytes.fromhex(line[1:])
        if sum(raw) & 0xFF:
            raise BuildError(f'Arduboy HEX: bad checksum on line {number}')
        length, address, kind = raw[0], (raw[1] << 8) | raw[2], raw[3]
        if len(raw) != length + 5:
            raise BuildError(f'Arduboy HEX: wrong length on line {number}')
        if kind == 0:
            top = max(top, base + address + length)
            count += length
        elif kind == 1:
            seen_eof = True
        elif kind == 2:
            base = ((raw[4] << 8) | raw[5]) << 4
        elif kind == 4:
            base = ((raw[4] << 8) | raw[5]) << 16
    if not seen_eof:
        raise BuildError('Arduboy HEX: missing end-of-file record')
    return top, count


def build_arduboy(config, source, pcode, output, run, BuildError):
    """Arduboy (ATmega32u4): AOT C -> avr-gcc -> Intel HEX."""
    import subprocess
    from build_port import require_file
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    sdk = config.directory('avr_gcc', '.toolchain/avr-gcc/avr', 'bin/avr-gcc' +
                           ('.exe' if config.host == 'windows' else ''))
    suffix = '.exe' if config.host == 'windows' else ''
    gcc = require_file(sdk / 'bin' / ('avr-gcc' + suffix), 'avr-gcc', 'avr_gcc', config)
    objcopy = require_file(sdk / 'bin' / ('avr-objcopy' + suffix), 'avr-objcopy', 'avr_gcc', config)
    size_tool = require_file(sdk / 'bin' / ('avr-size' + suffix), 'avr-size', 'avr_gcc', config)
    build = config.root / 'build/exports/arduboy-native'
    build.mkdir(parents=True, exist_ok=True)
    cam_y = 152                      # same band as Pokemon Mini: ground at the bottom, room for HUD text
    code, program, translator = generate(pcode.read_bytes(), 'arduboy',
                                         {'text', 'tilemap', 'audio', 'fade', 'random'}, 8,
                                         max_array_cells=64)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 128\n#define MACO_VIEW_H 64\n'
        f'#define MACO_CAM_Y {cam_y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n'
        + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'arduboy', SKY_DEFAULT, cam_y), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    with tempfile.TemporaryDirectory(prefix='.maco-arduboy-', dir=output.parent) as temporary:
        elf = Path(temporary) / 'game.elf'
        hexfile = Path(temporary) / 'game.hex'
        run([gcc, '-mmcu=atmega32u4', '-DF_CPU=16000000UL', '-Os', '-std=gnu99',
             '-Wall', '-Wno-unused-variable', '-Wno-unused-function',
             '-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections',
             '-DMACONDO_LOW_RESOURCE', '-DMACONDO_NATIVE_AOT',
             *(['-DMACO_AB_PROFILE'] if os.environ.get('MACO_AB_PROFILE') else []),
             '-I' + str(build), '-I' + str(native),
             '-Wl,-Map,' + str(build / 'game.map'), '-o', elf,
             build / 'maco_game.c', native / 'maco_core.c', native / 'plat_arduboy.c'],
            config.root, env)
        run([objcopy, '-O', 'ihex', '-R', '.eeprom', elf, hexfile], config.root, env)
        sizes = subprocess.run([str(size_tool), '-A', str(elf)], env=env, capture_output=True,
                               text=True).stdout
        flash = ram = 0
        for line in sizes.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ('.text', '.data'):
                flash += int(parts[1])
            if len(parts) >= 2 and parts[0] in ('.data', '.bss', '.noinit'):
                ram += int(parts[1])
        if flash > ARDUBOY_FLASH_LIMIT:
            raise BuildError(f'Arduboy flash {flash:,} bytes exceeds {ARDUBOY_FLASH_LIMIT:,}')
        if ram > ARDUBOY_RAM_LIMIT:
            raise BuildError(f'Arduboy RAM {ram:,} bytes exceeds {ARDUBOY_RAM_LIMIT:,} '
                             '(512 bytes stay free for the stack)')
        text = hexfile.read_text(encoding='ascii')
        top, count = parse_intel_hex(text, BuildError)
        os.replace(hexfile, output)
    print(f'Arduboy: {flash:,} of {ARDUBOY_FLASH_LIMIT:,} bytes flash, {ram:,} of '
          f'{ARDUBOY_RAM_LIMIT:,} bytes RAM, view 128x64, {translator.array_cells} array cells')
    print(f'Created native Arduboy image: {output}')


POCKSTAT_BLOCK = 0x2000           # one memory-card block = 64 frames of 128 bytes
POCKSTAT_CARD_SIZE = 0x20000      # 16 blocks; block 0 is the directory
POCKSTAT_GME_HEADER = 0xF40       # DexDrive .gme header in front of the raw card
POCKSTAT_GME_SIZE = POCKSTAT_GME_HEADER + POCKSTAT_CARD_SIZE
POCKSTAT_FILE_LIMIT = 15 * POCKSTAT_BLOCK
POCKSTAT_ENTRY = 0x02000280       # first word after the 0x280-byte file header
POCKSTAT_HEADER_SIZE = 0x280
POCKSTAT_SAVE_SECTOR = 0x80       # last flash sector of the file holds save variables
POCKSTAT_RAM_LIMIT = 0x600 - 0x100  # user RAM 0x200..0x7FF minus a 256-byte stack
POCKSTAT_FILENAME = b'BASLUSP00001MACONDO'    # byte 6 = 'P' marks a PocketStation executable
POCKSTAT_CAM_Y = 184              # 32-line window onto the 240-line world


def _xor(data):
    value = 0
    for byte in data:
        value ^= byte
    return value


def _pockstat_icons():
    """Colour icon (16x16, 4 bpp), palette and 32x32 mono icon of the 'M' logo."""
    glyph = ('10001', '11011', '10101', '10001', '10001')
    mono = [0] * 32
    for gy, row in enumerate(glyph):
        for gx, cell in enumerate(row):
            if cell == '1':
                for dy in range(5):
                    for dx in range(5):
                        mono[3 + gy * 5 + dy] |= 1 << (3 + gx * 5 + dx)
    for i in range(32):                                   # frame
        mono[0] |= 1 << i
        mono[31] |= 1 << i
        mono[i] |= 1 | (1 << 31)
    mono_bytes = b''.join(row.to_bytes(4, 'little') for row in mono)
    pixels = bytearray(128)
    for y in range(16):
        for x in range(16):
            gx, gy = (x - 1) // 3, (y - 2) // 2
            on = 0 <= gx < 5 and 0 <= gy < 5 and 1 <= x <= 15 and 2 <= y <= 11 and glyph[gy][gx] == '1'
            border = x in (0, 15) or y in (0, 15)
            color = 1 if on else (2 if border else 3)
            pixels[y * 8 + x // 2] |= color << (4 * (x & 1))   # low nibble = left pixel
    palette = [0x0000, 0x7FFF, 0x7C00, 0x2800] + [0] * 12     # BGR555
    return bytes(pixels), b''.join(c.to_bytes(2, 'little') for c in palette), mono_bytes


def build_pockstat_file(code, title='MACONDO'):
    """Wrap the linked code in a PocketStation executable (title sector, icons).

    The last 128-byte sector of the file stays zero: plat_pockstat.c stores the
    save variables there with SWI 03h (FlashWriteVirtual).
    """
    blocks = -(-(POCKSTAT_HEADER_SIZE + len(code) + POCKSTAT_SAVE_SECTOR) // POCKSTAT_BLOCK)
    color_icon, palette, mono = _pockstat_icons()
    head = bytearray(0x80)
    head[0:2] = b'SC'
    head[2] = 0x11                                        # one colour icon frame
    head[3] = blocks
    head[4:4 + len(title)] = title.encode('ascii')
    head[0x50:0x52] = (1).to_bytes(2, 'little')           # one file-viewer mono icon frame
    head[0x52:0x56] = b'MCX0'
    head[0x56] = 1                                        # one executable icon list entry
    head[0x57] = 0                                        # no BU 5Bh/5Ch functions
    head[0x5C:0x60] = POCKSTAT_ENTRY.to_bytes(4, 'little')    # ARM entry (bit 0 clear)
    head[0x60:0x80] = palette
    icon_list = bytearray(0x80)
    icon_list[0:2] = (1).to_bytes(2, 'little')            # animation length
    icon_list[2:4] = (1).to_bytes(2, 'little')            # delay in 1/30 s
    icon_list[4:8] = (0x02000200).to_bytes(4, 'little')   # frame stored at file offset 0x200
    data = bytes(head) + color_icon + mono + bytes(icon_list) + mono + code
    return data + bytes(blocks * POCKSTAT_BLOCK - len(data))


def build_pockstat_card(file_data, name=POCKSTAT_FILENAME):
    """Standard 128 KiB PlayStation memory card holding one executable file."""
    blocks = len(file_data) // POCKSTAT_BLOCK
    card = bytearray(b'\xFF' * POCKSTAT_CARD_SIZE)
    frames = [bytearray(128) for _ in range(64)]

    def seal(frame):
        frame[127] = _xor(frame[:127])
        return frame
    frames[0][0:2] = b'MC'
    seal(frames[0])
    for index in range(15):                               # directory entries, one per block
        frame = frames[1 + index]
        if index < blocks:
            frame[0:4] = (0x51 if index == 0 else 0x52 if index < blocks - 1 else 0x53).to_bytes(4, 'little')
            frame[4:8] = (len(file_data) if index == 0 else 0).to_bytes(4, 'little')
            frame[8:10] = (index + 1 if index < blocks - 1 else 0xFFFF).to_bytes(2, 'little')
            if index == 0:
                frame[10:10 + len(name)] = name
        else:
            frame[0:4] = (0xA0).to_bytes(4, 'little')
            frame[8:10] = b'\xFF\xFF'
        seal(frame)
    for index in range(16, 36):                           # broken sector list: none
        frames[index][0:4] = b'\xFF\xFF\xFF\xFF'
        seal(frames[index])
    for index in range(36, 63):
        frames[index] = bytearray(b'\xFF' * 128)
    frames[63] = bytearray(frames[0])
    card[0:POCKSTAT_BLOCK] = b''.join(bytes(frame) for frame in frames)
    card[POCKSTAT_BLOCK:POCKSTAT_BLOCK + len(file_data)] = file_data
    return bytes(card)


def build_pockstat_gme(card):
    header = bytearray(POCKSTAT_GME_HEADER)
    header[0:11] = b'123-456-STD'
    header[0x12] = 0x01
    return bytes(header) + card


def validate_pockstat_image(data, BuildError):
    """Check the .gme wrapper, directory checksums and the executable header."""
    if len(data) != POCKSTAT_GME_SIZE:
        raise BuildError(f'PocketStation image must be {POCKSTAT_GME_SIZE:,} bytes, got {len(data):,}')
    if data[:11] != b'123-456-STD':
        raise BuildError('PocketStation .gme header must start with "123-456-STD"')
    card = data[POCKSTAT_GME_HEADER:]
    for number in range(16):
        frame = card[number * 128:(number + 1) * 128]
        if _xor(frame[:127]) != frame[127]:
            raise BuildError(f'PocketStation card frame {number} has a bad checksum')
    if card[:2] != b'MC':
        raise BuildError('PocketStation card: missing "MC" header frame')
    entry = card[128:256]
    if entry[0] != 0x51:
        raise BuildError('PocketStation card: first directory entry is not an in-use first block')
    size = int.from_bytes(entry[4:8], 'little')
    if size % POCKSTAT_BLOCK or not POCKSTAT_BLOCK <= size <= POCKSTAT_FILE_LIMIT:
        raise BuildError(f'PocketStation file size {size:,} is not 1..15 whole 8 KiB blocks')
    if entry[10 + 6] != ord('P'):
        raise BuildError('PocketStation filename byte 6 must be "P"')
    blocks = size // POCKSTAT_BLOCK
    body = card[POCKSTAT_BLOCK:POCKSTAT_BLOCK + size]
    if body[0:2] != b'SC' or body[0x52:0x56] != b'MCX0' or body[3] != blocks:
        raise BuildError('PocketStation title sector: expected "SC", "MCX0" and the block count')
    entry_point = int.from_bytes(body[0x5C:0x60], 'little')
    if entry_point & 1 or not 0x02000200 <= entry_point < 0x02000000 + size:
        raise BuildError(f'PocketStation entry point 0x{entry_point:08X} is outside the file')
    if not any(body[entry_point - 0x02000000:entry_point - 0x02000000 + 16]):
        raise BuildError('PocketStation entry point holds no code')
    return size


def build_pockstat(config, source, pcode, output, run, BuildError):
    """Sony PocketStation: AOT C -> devkitARM (ARM7TDMI, Thumb) -> .gme memory card."""
    import re
    import subprocess
    from build_port import require_file
    from native_aot import generate, feature_defines
    from make_native_8bit_assets import build as build_assets, SKY_DEFAULT
    suffix = '.exe' if config.host == 'windows' else ''
    sdk = config.directory('devkitarm', '.toolchain/devkitPro/devkitARM',
                           'bin/arm-none-eabi-gcc' + suffix)
    gcc = require_file(sdk / 'bin' / ('arm-none-eabi-gcc' + suffix), 'arm-none-eabi-gcc', 'devkitarm', config)
    objcopy = require_file(sdk / 'bin' / ('arm-none-eabi-objcopy' + suffix), 'arm-none-eabi-objcopy',
                           'devkitarm', config)
    size_tool = require_file(sdk / 'bin' / ('arm-none-eabi-size' + suffix), 'arm-none-eabi-size',
                             'devkitarm', config)
    build = config.root / 'build/exports/pockstat-native'
    build.mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'pockstat',
                                         {'text', 'tilemap', 'audio', 'fade', 'random', 'save'}, 8,
                                         max_array_cells=64)
    # Flash cannot be read in 8-bit units: keep the small byte tables in RAM.
    code = re.sub(r'(?m)^(static )?const uint8_t ', r'\1uint8_t ', code)
    (build / 'maco_game.c').write_text(code, encoding='ascii')
    (build / 'maco_config.h').write_text(
        '#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES 8\n'
        '#define MACO_VIEW_W 32\n#define MACO_VIEW_H 32\n'
        f'#define MACO_CAM_Y {POCKSTAT_CAM_Y}\n'
        '#define MACO_MAP_COUNT 2\n#define MACONDO_LOW_RESOURCE 1\n#define MACO_DIRECT_KEYS 1\n'
        '#define MACO_TBL_CONST\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#endif\n'
        + feature_defines(translator), encoding='ascii')
    (build / 'maco_assets.h').write_text(
        build_assets(program.assets, source, 'pockstat', SKY_DEFAULT, POCKSTAT_CAM_Y), encoding='ascii')
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    cflags = ['-mcpu=arm7tdmi', '-mthumb', '-mthumb-interwork', '-Os', '-std=gnu99',
              '-ffreestanding', '-fno-strict-aliasing', '-fno-jump-tables',
              '-fno-tree-loop-distribute-patterns', '-fno-unwind-tables',
              '-fno-asynchronous-unwind-tables', '-ffunction-sections', '-fdata-sections',
              '-Wall', '-Wno-unused-variable', '-Wno-unused-function',
              '-DMACONDO_LOW_RESOURCE', '-DMACONDO_NATIVE_AOT',
              *(['-DMACO_PKS_PROFILE'] if os.environ.get('MACO_PKS_PROFILE') else []),
              *os.environ.get('MACO_PKS_DEFS', '').split(),
              '-I' + str(build), '-I' + str(native)]
    with tempfile.TemporaryDirectory(prefix='.maco-pockstat-', dir=output.parent) as temporary:
        temp = Path(temporary)
        objects = []
        for name, path in (('game', build / 'maco_game.c'), ('core', native / 'maco_core.c'),
                           ('plat', native / 'plat_pockstat.c'), ('crt0', native / 'pockstat_crt0.s')):
            obj = temp / (name + '.o')
            run([gcc, *cflags, '-c', path, '-o', obj], config.root, env)
            objects.append(obj)
        elf = temp / 'game.elf'
        run([gcc, '-mcpu=arm7tdmi', '-mthumb', '-mthumb-interwork', '-nostartfiles', '-nostdlib',
             '-Wl,--gc-sections', '-T', str(native / 'pockstat.ld'),
             '-Wl,-Map,' + str(build / 'game.map'), '-o', elf, *objects, '-lgcc'],
            config.root, env)
        binary = temp / 'game.bin'
        run([objcopy, '-O', 'binary', elf, binary], config.root, env)
        sizes = subprocess.run([str(size_tool), '-A', str(elf)], env=env, capture_output=True,
                               text=True).stdout
        ram = 0
        for line in sizes.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0] in ('.data', '.bss'):
                ram += int(parts[1])
        if ram > POCKSTAT_RAM_LIMIT:
            raise BuildError(f'PocketStation RAM {ram:,} bytes exceeds {POCKSTAT_RAM_LIMIT:,} '
                             '(user RAM is 1,536 bytes; 256 stay free for the stack)')
        code_bytes = binary.read_bytes()
        file_data = build_pockstat_file(code_bytes)
        if len(file_data) > POCKSTAT_FILE_LIMIT:
            raise BuildError(f'PocketStation file {len(file_data):,} bytes exceeds the '
                             f'{POCKSTAT_FILE_LIMIT:,}-byte (15 block) flash budget')
        image = build_pockstat_gme(build_pockstat_card(file_data))
        validate_pockstat_image(image, BuildError)
        staged = temp / 'game.gme'
        staged.write_bytes(image)
        os.replace(staged, output)
    print(f'PocketStation: {len(code_bytes):,} code+data bytes in {len(file_data) // POCKSTAT_BLOCK} of 15 '
          f'flash blocks ({len(file_data):,} bytes), {ram:,} of {POCKSTAT_RAM_LIMIT:,} bytes RAM, '
          f'view 32x32, {translator.array_cells} array cells')
    print(f'Created native PocketStation image: {output}')


def build_vmu(config, source, pcode, output, run, BuildError):
    """Sega Dreamcast VMU (LC86K): direct P-code -> LC86K assembly -> .vms mini-game."""
    import build_vmu as vmu
    build = config.root / 'build/exports/vmu-native'
    build.mkdir(parents=True, exist_ok=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-vmu-', dir=output.parent) as temporary:
        staged = Path(temporary) / 'game.vms'
        try:
            data, info = vmu.build(pcode.read_bytes(), source, staged, listing=build / 'game.s')
            vmu.validate_vms(data, BuildError)
            import json
            (build / 'game_labels.json').write_text(json.dumps(info['labels'], indent=0), encoding='ascii')
        except (vmu.VmuError, vmu.lc86k_asm.AsmError) as error:
            raise BuildError(str(error)) from error
        os.replace(staged, output)
    print(f'VMU: {info["bytes"]:,} bytes = {info["blocks"]} of 128 blocks (code+data {info["code"]:,}), '
          f'RAM {info["ram"]} of 256 bytes, {info["tiles"]} tiles, {info["sprites"]} sprite frames, '
          f'{info["stamps"]} text stamps, view 48x32 at {info["tick_hz"]} Hz')
    print(f'Created VMU game: {output}')


LEVEL1_BUILDERS = {'svision': build_svision, 'arduboy': build_arduboy, 'pockstat': build_pockstat,
                   'vmu': build_vmu}


def build(config, port, source, pcode, output, run, BuildError):
    try:
        builder = LEVEL1_BUILDERS[port]
    except KeyError as error:
        raise BuildError(f'unknown Level 1 port: {port}') from error
    builder(config, source, pcode, output, run, BuildError)
