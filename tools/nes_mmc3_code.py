# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Automatic MMC3 code-banked NES build used as the last export fallback.

Constants and resident helpers stay in the R6 bank 0 or fixed PRG windows;
generated AOT events are packed into R7 banks and dispatched through generated
thunks. Script functions stay in the fixed PRG window so an event running from
any bank can call them directly with the normal cc65 calling convention.
Resident helpers are emitted in their own segments so the linker planner can
move a subset into fixed PRG whenever both windows compete for room.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

from make_native_8bit_assets import (build as build_assets, SKY_DEFAULT,
                                     NesCodeBankingRequired)
from native_aot import generate, feature_defines, OP_NAMES
from nes_mmc3_thunks import EventThunk, emit_event_thunks

BANK = 8192
MAX_BANKS = 64  # MMC3 PRG bank registers cover 512 KiB.
CAPS = {'text', 'tilemap', 'audio', 'fade', 'random'}
HELPER_PREFIX = 'NESHELP_'


def _helper_segments(sizes):
    return sorted(name for name, size in sizes.items()
                  if name.startswith(HELPER_PREFIX) and size > 0)


def _parse_overflows(text):
    return {match.group(1): int(match.group(2))
            for match in re.finditer(
                r'overflows memory area\s+[\'"‘’]?([A-Za-z0-9_]+)[\'"‘’]?\s+by\s+(\d+)\s+bytes?',
                text)}


def _choose_fixed_helpers(helper_segments, sizes, min_bytes, max_bytes=None):
    """Choose a smallest subset of movable helpers whose size is in [min_bytes, max_bytes]."""
    if min_bytes <= 0:
        return ()
    items = [(sizes[name], name) for name in helper_segments if sizes.get(name, 0) > 0]
    reachable = {0: ()}
    for size, name in items:
        for total, chosen in list(reachable.items()):
            new_total = total + size
            if max_bytes is not None and new_total > max_bytes:
                continue
            if new_total not in reachable:
                reachable[new_total] = chosen + (name,)
    candidates = [total for total in reachable if total >= min_bytes]
    if not candidates:
        return None
    return reachable[min(candidates)]


def _tool(directory, name, host):
    suffix = '.exe' if host == 'windows' else ''
    path = directory / 'bin' / (name + suffix)
    if not path.is_file():
        raise ValueError(f'Missing cc65 tool: {path}')
    return path


def _run(args, cwd, env, failure):
    print('+ ' + ' '.join(str(arg) for arg in args), flush=True)
    try:
        result = subprocess.run([str(arg) for arg in args], cwd=cwd, env=env,
                                capture_output=True, text=True, errors='replace')
    except OSError as error:
        raise ValueError(f'{failure}: cannot start {args[0]}: {error}') from error
    if result.stdout:
        print(result.stdout, end='')
    if result.stderr:
        print(result.stderr, end='')
    if result.returncode:
        overflows = _parse_overflows(result.stdout + result.stderr)
        hint = ''
        if overflows:
            hints = {
                'FIXED': 'resident code exceeds the 16 KiB fixed window',
                'GAME': 'R6 bank 0 (events/constants/helpers) exceeds 8 KiB',
                'GFX': 'graphics exceed one 8 KiB bank',
                'MAP': 'maps exceed one 8 KiB bank',
            }
            area = next(iter(overflows))
            hint = ': ' + hints.get(area, f'{area} exceeds its window')
        err = ValueError(f'{failure}{hint}')
        err.overflows = overflows
        raise err
    return result


def _segment_sizes(obj, od65, env, cwd):
    result = subprocess.run([str(od65), '--dump-segments', str(obj)], cwd=cwd,
                            env=env, capture_output=True, text=True, check=True)
    sizes = {}
    for match in re.finditer(r'Name:\s+"([^"]+)"(?:(?!Name:).)*?Size:\s+(\d+)',
                             result.stdout, re.S):
        sizes[match.group(1)] = int(match.group(2))
    return sizes


def _pack(segments):
    banks, placement = [], {}
    for name, size in sorted(segments.items(), key=lambda item: (-item[1], item[0])):
        if size <= 0 or size > BANK:
            raise ValueError(f'{name} does not fit in one 8 KiB bank ({size} bytes)')
        for index, used in enumerate(banks):
            if used + size <= BANK:
                break
        else:
            index = len(banks)
            banks.append(0)
        placement[name] = (index + 1, banks[index])
        banks[index] += size
    return banks, placement


def _ld65_config(path, total_banks, placement, gfx_bank=None, map_bank=None,
                 helper_segments=(), fixed_helpers=()):
    fixed_helpers = set(fixed_helpers)
    lines = [
        '# Generated MMC3 code-banked linker configuration.',
        'SYMBOLS {', '    __STACKSIZE__: type = weak, value = $0080;',
        '    __RAM_START__: type = export, value = $0300;',
        '    __RAM_SIZE__: type = export, value = $0500;',
        '    NES_MAPPER: type = weak, value = 4;',
        f'    NES_PRG_BANKS: type = weak, value = {total_banks // 2};',
        '    NES_CHR_BANKS: type = weak, value = 0;',
        '    NES_MIRRORING: type = weak, value = 1;', '}',
        'MEMORY {', '    ZP: start = $0000, size = $0100, type = rw, define = yes;',
        '    HEADER: start = $0000, size = $0010, file = %O, fill = yes;',
        '    GAME: start = $8000, size = $2000, file = %O, fill = yes, fillval = $FF, define = yes;',
    ]
    for bank in range(1, total_banks - 2):
        lines.append(f'    R7_{bank}: start = $A000, size = $2000, file = %O, '
                     'fill = yes, fillval = $FF, define = yes;')
    lines += [
        '    FIXED: start = $C000, size = $3FC0, file = %O, fill = yes, fillval = $FF, define = yes;',
        '    DMC: start = $FFC0, size = $003A, file = %O, fill = yes;',
        '    VECTORS: start = $FFFA, size = $0006, file = %O, fill = yes;',
        '    RAM: start = $0300, size = $0480, type = rw;',
        '    PRGRAM: start = $6000, size = $2000, type = rw;', '}', 'SEGMENTS {',
        '    HEADER: load = HEADER, type = ro;',
        '    STARTUP: load = FIXED, type = ro, define = yes;',
        '    LOWCODE: load = FIXED, type = ro, optional = yes;',
        '    INIT: load = FIXED, type = ro, define = yes, optional = yes;',
        '    ONCE: load = FIXED, type = ro, define = yes, optional = yes;',
        '    CODE: load = FIXED, type = ro, define = yes;',
        '    RODATA: load = FIXED, type = ro, define = yes;',
        '    GAMEDATA: load = GAME, type = ro, optional = yes, define = yes;',
        '    GAMECODE: load = GAME, type = ro, optional = yes, define = yes;',
    ]
    # Resident helpers can be placed in either the switchable R6 window
    # ($8000-$9FFF) or the fixed window ($C000-$FFFF). The exporter tries
    # subsets of them when both windows compete for room.
    for name in sorted(helper_segments):
        area = 'FIXED' if name in fixed_helpers else 'GAME'
        lines.append(f'    {name}: load = {area}, type = ro, optional = yes;')
    if gfx_bank is not None:
        lines.append(f'    BANKGFX: load = R7_{gfx_bank}, type = ro, optional = yes, define = yes;')
    if map_bank is not None:
        lines.append(f'    BANKMAP: load = R7_{map_bank}, type = ro, optional = yes, define = yes;')
    lines += [
        # Initialized DATA is copied to RAM by crt0 before any bank switch, so
        # its load image can live in the resident R6 bank 0. Keeping it out of
        # FIXED leaves the whole 16 KiB fixed window for resident code.
        '    DATA: load = GAME, run = RAM, type = rw, define = yes;',
        '    VECTORS: load = VECTORS, type = ro;',
        '    SAMPLES: load = DMC, type = ro, optional = yes;',
        # The MMC3 code-banked profile owns 8 KiB PRG-RAM at $6000-$7FFF.
        # Keeping BSS there leaves the 2 KiB internal RAM for DATA and the
        # 6502 stack, so larger scripts with map-overlay tables still fit.
        '    BSS: load = PRGRAM, type = bss, define = yes;',
        '    PRGRAM: load = PRGRAM, type = bss, optional = yes;',
        '    HEAP: load = RAM, type = bss, optional = yes;',
        '    ZEROPAGE: load = ZP, type = zp;',
    ]
    for name, (bank, _offset) in sorted(placement.items()):
        lines.append(f'    {name}: load = R7_{bank}, type = ro;')
    lines += ['}', 'FEATURES {',
              '    CONDES: segment = INIT, type = constructor, label = __CONSTRUCTOR_TABLE__, count = __CONSTRUCTOR_COUNT__;',
              '    CONDES: segment = RODATA, type = destructor, label = __DESTRUCTOR_TABLE__, count = __DESTRUCTOR_COUNT__;',
              '    CONDES: segment = RODATA, type = interruptor, label = __INTERRUPTOR_TABLE__, count = __INTERRUPTOR_COUNT__;',
              '}']
    path.write_text('\n'.join(lines) + '\n', encoding='ascii')


def _config_header(translator, gfx_bank, map_bank, map_count, level_tilesets=False,
                   body_code=''):
    lines = ['#ifndef MACO_CONFIG_H', '#define MACO_CONFIG_H', '#define MACO_MAX_ENTITIES 8',
             '#define MACONDO_LOW_RESOURCE 1', '#define MACO_VIEW_W 256', '#define MACO_VIEW_H 240',
             '#define MACO_CAM_Y 0',
             f'#define MACONDO_ARRAY_CELLS {translator.array_cells}',
             f'#define MACO_MAP_COUNT {map_count}',
             f'#define MACO_MAP_OVERLAY {1 if translator.uses_map_overlay else 0}',
             *((['#define MACO_MAP_PATCHES 64', '#define MACO_MAP_COMPACT_PATCHES 1']) if translator.uses_map_overlay else []),
             '#define MACO_DIRECT_KEYS 1', '#define MACO_DIRECT_SPRITE 1',
             '#define MACO_NES_MMC3 1', '#define MACO_NES_CODE_BANKING 1']
    if level_tilesets:
        lines.append('#define MACO_NES_LEVEL_TILESETS 1')
    else:
        lines += [f'#define MACO_GFX_BANK {gfx_bank}', f'#define MACO_MAP_BANK {map_bank}']
    defs = feature_defines(translator).rstrip()
    if body_code:
        if 'maco_save_var(' not in body_code and 'maco_restore_var(' not in body_code:
            defs = re.sub(r'^#define MACO_ENABLE_SAVE 1$', '#define MACO_ENABLE_SAVE 0', defs, flags=re.M)
        lines.append(f'#define MACO_NES_HAS_MAP_INFO {1 if "maco_map_info(" in body_code else 0}')
        lines.append(f'#define MACO_NES_HAS_MAP_SOLID {1 if "maco_map_solid_at(" in body_code else 0}')
        lines.append(f'#define MACO_NES_HAS_STOP_SFX {1 if "maco_stop_sound_effects(" in body_code else 0}')
        lines.append(f'#define MACO_NES_HAS_ACTIVE_COUNT {1 if "maco_active_count(" in body_code else 0}')
        if 'maco_set_blend(' in body_code:
            lines.append('#define MACO_NES_HAS_BLEND 1')
            lines.append('#define MACO_HAS_HW_BLEND 1')
            lines.append('#define maco_set_blend maco_nes_set_blend')
        else:
            lines.append('#define MACO_NES_HAS_BLEND 0')
    else:
        lines.append('#define MACO_NES_HAS_MAP_INFO 1')
        lines.append('#define MACO_NES_HAS_MAP_SOLID 1')
        lines.append('#define MACO_NES_HAS_STOP_SFX 1')
        lines.append('#define MACO_NES_HAS_ACTIVE_COUNT 1')
        lines.append('#define MACO_NES_HAS_BLEND 0')
    lines.append(defs)
    lines.append('#endif')
    return '\n'.join(lines) + '\n'


def _assemble_neslib(folder, neslib, assembler, env, cwd):
    from build_port import prepare_neslib_native_audio
    crt = Path(prepare_neslib_native_audio(neslib, folder, disable_famitone=True, error_cls=ValueError))
    # BSS lives in MMC3 PRG-RAM ($6000-$7FFF), so enable it before cc65's
    # zerobss startup loop clears that segment. Also declare the 8 KiB
    # PRG-RAM bank in the iNES header for emulators that inspect byte 8.
    text = crt.read_text(encoding='ascii')
    if text.count('jsr\tzerobss') != 1 or text.count('.res 8,0') != 1:
        raise ValueError('NES code banking: unsupported neslib crt0 startup layout')
    text = text.replace('    jsr\tzerobss',
                        '    lda #$80\n    sta $A001\n    jsr\tzerobss', 1)
    text = text.replace('.res 8,0', '.byte 1\n\t.res 7,0', 1)
    crt.write_text(text, encoding='ascii')
    _run([assembler, '-t', 'nes', '-I', folder, '-o', folder / 'crt0.o', crt], cwd, env,
         'NES code banking: crt0 assembly failed')


def _validate(image, map_text, total_banks, placement, sizes, gfx_bank=None,
              map_bank=None, level_count=0, helper_segments=(), fixed_helpers=()):
    if len(image) != 16 + total_banks * BANK:
        raise ValueError('NES code banking: PRG image length does not match its header')
    header = bytes((0x4e, 0x45, 0x53, 0x1a, total_banks // 2, 0, 0x41, 0, 1, 0, 0, 0, 0, 0, 0, 0))
    if image[:16] != header:
        raise ValueError('NES code banking: invalid iNES header or mapper')
    section = map_text.split('Segment list:', 1)[1].split('Exports list', 1)[0]
    areas = {}
    for name, start, _end, size in re.findall(
            r'^([A-Za-z][A-Za-z0-9_]*)\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+([0-9A-Fa-f]{6})\s+',
            section, re.MULTILINE):
        areas[name] = (int(start, 16), int(size, 16))
    for name, (bank, offset) in placement.items():
        start, size = areas[name]
        if not 0xa000 <= start < 0xc000 or size != sizes[name] or offset + size > BANK:
            raise ValueError(f'NES code banking: {name} is outside its assigned R7 bank')
    for name in ('GAMECODE', 'GAMEDATA'):
        if name in areas:
            start, size = areas[name]
            if start < 0x8000 or start + size > 0xa000:
                raise ValueError(f'NES code banking: {name} is outside R6 bank 0')
    for name in ('STARTUP', 'CODE', 'RODATA'):
        start, size = areas[name]
        if size and start < 0xc000:
            raise ValueError(f'NES code banking: {name} is not in fixed PRG')
    fixed_helpers = set(fixed_helpers)
    fixed_helper_bytes = 0
    game_helper_bytes = 0
    for name in helper_segments:
        if name not in areas:
            continue
        start, size = areas[name]
        if name in fixed_helpers:
            if size and (start < 0xc000 or start + size > 0xffc0):
                raise ValueError(f'NES code banking: {name} is outside fixed PRG')
            fixed_helper_bytes += size
        else:
            if size and (start < 0x8000 or start + size > 0xa000):
                raise ValueError(f'NES code banking: {name} is outside R6 bank 0')
            game_helper_bytes += size
    nmi = int.from_bytes(image[-6:-4], 'little')
    reset = int.from_bytes(image[-4:-2], 'little')
    irq = int.from_bytes(image[-2:], 'little')
    if not all(0xc000 <= vector < 0xffc0 for vector in (nmi, reset, irq)):
        raise ValueError('NES code banking: interrupt vectors are not in fixed PRG')
    fixed_start, fixed_size = areas['STARTUP']
    layout = {'format': 'MMC3 code-banked', 'mapper': 4, 'prg_capacity': total_banks * BANK,
              'event_banks': max((bank for bank, _ in placement.values()), default=0),
              'fixed_bytes': areas['CODE'][1] + fixed_size + fixed_helper_bytes,
              'fixed_capacity': 0x3fc0,
              'game_bytes': sum(areas.get(name, (0, 0))[1] for name in ('GAMECODE', 'GAMEDATA')) + game_helper_bytes,
              'game_capacity': BANK}
    if level_count:
        sprites = areas['NESSPR'][1]
        levels = [areas[f'NESLVL_{index}'][1] for index in range(level_count)]
        layout.update({'level_count': level_count, 'level_bytes': levels,
                       'level_capacity': BANK, 'sprite_bytes': sprites,
                       'sprite_capacity': BANK})
    else:
        layout.update({'gfx_bytes': areas['BANKGFX'][1], 'gfx_capacity': BANK,
                       'map_bytes': areas['BANKMAP'][1], 'map_capacity': BANK})
    return layout


def build_code_banked(config, source, pcode, staged, build_directory):
    """Generate, pack, link and validate a code-banked NES image.

    Raises ValueError/BuildError with a section-specific diagnostic. ``staged``
    is written only after the image validates, so a previous output is safe.
    """
    folder = Path(build_directory)
    folder.mkdir(parents=True, exist_ok=True)
    sdk = config.directory('cc65', '.toolchain/cc65', 'include/stdint.h')
    neslib = config.directory('neslib', '.toolchain/neslib', 'crt0.s')
    cc = _tool(sdk, 'cc65', config.host)
    assembler = _tool(sdk, 'ca65', config.host)
    linker = _tool(sdk, 'cl65', config.host)
    od65 = _tool(sdk, 'od65', config.host)
    env = os.environ.copy()
    env['CC65_HOME'] = str(sdk)
    env['PATH'] = str(sdk / 'bin') + os.pathsep + env.get('PATH', '')
    use_prgram = False
    try:
        code, program, translator = generate(pcode.read_bytes(), 'nes', CAPS, 8,
                                             max_array_cells=64, event_segments=True)
    except ValueError as err:
        if 'array' not in str(err).lower():
            raise
        use_prgram = True
        code, program, translator = generate(pcode.read_bytes(), 'nes', CAPS, 8,
                                             max_array_cells=1024, event_segments=True)
        print(f'NES: expanding arrays ({translator.array_cells} cells) into MMC3 8 KiB PRG-RAM ($6000-$7FFF).',
              flush=True)
    if use_prgram:
        code = re.sub(
            r'^(int16_t\s+maco_arr_[^;]+;)',
            r'#pragma bss-name(push, "PRGRAM")\n\1\n#pragma bss-name(pop)',
            code,
            flags=re.M,
        )
        code = code.replace(
            'void maco_init_vars(void) {\n',
            'void maco_init_vars(void) {\n    *(volatile uint8_t *)0xA001 = 0x80;\n',
            1,
        )
    base_code = code

    def prepare_code(pinned):
        body_text = base_code
        event_list = sorted(translator.event_names)
        for fn_name in sorted(translator.function_names):
            decl = f'void ev_{fn_name}(uint8_t s);'
            defn = f'\nvoid ev_{fn_name}(uint8_t s) {{'
            if decl in body_text and defn in body_text:
                if fn_name not in pinned:
                    body_text = body_text.replace(
                        decl, f'{decl}\nvoid maco_thunk_{fn_name}(uint8_t s);', 1)
                    start_idx = body_text.index(defn) + 1
                    end_idx = body_text.index('\n}\n', start_idx) + 3
                    body = body_text[start_idx:end_idx]
                    wrapped = (f'#pragma code-name(push, "E_{fn_name}")\n'
                               f'{body}#pragma code-name(pop)\n')
                    body_text = body_text[:start_idx] + wrapped + body_text[end_idx:]
                    body_text = body_text.replace(f'ev_{fn_name}(s);', f'maco_thunk_{fn_name}(s);')
                    event_list.append(fn_name)
        event_list = sorted(set(event_list))
        init_sig = '\nvoid maco_init_vars(void) {\n    uint16_t i;\n'
        world_sig = '\n}\n#endif\nvoid maco_event_world(void) {'
        if world_sig not in body_text:
            world_sig = '\n}\nvoid maco_event_world(void) {'
        if init_sig in body_text and world_sig in body_text:
            endif_line = '#endif\n' if '#endif' in world_sig else ''
            body_text = body_text.replace(
                init_sig,
                '\n#pragma code-name(push, "E_init_vars")\nvoid ev_init_vars(uint8_t s) {\n    uint16_t i;\n    (void)s;\n',
                1,
            ).replace(
                world_sig,
                '\n}\n#pragma code-name(pop)\nvoid maco_thunk_init_vars(uint8_t s);\n'
                f'void maco_init_vars(void) {{ maco_thunk_init_vars(0); }}\n{endif_line}void maco_event_world(void) {{',
                1,
            )
            event_list = sorted(set(event_list) | {'init_vars'})
        return body_text, event_list

    code, events = prepare_code(set())
    map_count = max(1, sum(1 for _ident, kind, _rel in program.assets if kind == 4))
    try:
        asset_text = build_assets(program.assets, source, 'nes', SKY_DEFAULT, 0)
        level_tilesets = False
    except NesCodeBankingRequired:
        asset_text = build_assets(program.assets, source, 'nes', SKY_DEFAULT, 0,
                                  level_tilesets=True)
        level_tilesets = True
        print('NES: banked level profile: per-level tilesets and maps.', flush=True)
    if translator.uses_map_overlay:
        # NES_FAST_PLAT is disabled for map-overlay builds, so the fixed-window
        # solid bitmaps are dead weight in RODATA (120 bytes per map).
        asset_text = asset_text.replace('#define MACO_NES_SOLID_BITS 1\n', '')
        asset_text = asset_text.replace('#define maco_solid_bits_1 maco_solid_bits_0\n', '')
        asset_text = re.sub(r'static const uint8_t maco_solid_bits_\d+\[\d+\] = \{[^}]*\};\n', '', asset_text)
    (folder / 'maco_assets.h').write_text(asset_text, encoding='ascii')
    width_match = re.search(r'^#define MACO_MAP_WIDTH (\d+)', asset_text, re.M)
    nes_map_width = width_match.group(1) if width_match else '40'
    (folder / 'game.c').write_text(
        '#include "maco_config.h"\n#pragma rodata-name(push, "GAMEDATA")\n'
        '#include "game_body.inc"\n#pragma rodata-name(pop)\n'
        '#define MACO_USE_AUDIO 1\n#pragma static-locals(push, on)\n'
        '#include "maco_core.c"\n#include "plat_nes.c"\n#pragma static-locals(pop)\n',
        encoding='ascii')
    (folder / 'maco_config.h').write_text(
        _config_header(translator, 1, 2, map_count, level_tilesets, code), encoding='ascii')
    compile_args = [cc, '-t', 'nes', '-Oirs', '-DMACONDO_LOW_RESOURCE', '-DMACO_NES_MMC3',
                    '-DMACO_NES_CODE_BANKING', '-I', neslib, '-I', folder,
                    '-I', config.root / 'src/ports/native']

    def write_body(static_locals):
        # AOT rejects recursion, so generated event/function locals can live in
        # static storage (much faster on cc65's software stack). Keep the
        # pragma around the generated body only; fall back to stack locals if
        # the target project's RAM area cannot hold them.
        prefix = '#pragma static-locals(push, on)\n' if static_locals else ''
        suffix = '\n#pragma static-locals(pop)\n' if static_locals else ''
        (folder / 'game_body.inc').write_text(prefix + code + suffix, encoding='ascii')

    static_locals = True
    for attempt in range(2):
        write_body(static_locals)
        _run([*compile_args, '-o', folder / 'game.s', folder / 'game.c'], config.root, env,
             'NES code banking: C compilation failed')
        _run([assembler, '-t', 'nes', '-o', folder / 'game.o', folder / 'game.s'],
             config.root, env, 'NES code banking: assembly failed')
        sizes = _segment_sizes(folder / 'game.o', od65, env, config.root)
        # Link-time RAM also holds ~90 bytes from crt0/support/library BSS.
        # BSS lives in MMC3 PRG-RAM ($6000-$7FFF) for this profile, so only
        # DATA competes with the internal RAM / stack reservation.
        if static_locals and sizes.get('DATA', 0) + 90 > 0x480:
            static_locals = False
            continue
        break
    # Pin frequently called helper functions into the fixed CODE window when
    # room remains there. Direct calls from banked events remove thunk bank
    # switches for small collision/physics/drawing helpers.
    called_from_function = set()
    for name, begin, end in translator.split_events():
        if not name.startswith('function_'):
            continue
        for word in program.words[begin:end]:
            if OP_NAMES.get(word >> 24) == 'CALL':
                called_from_function.add(f'function_{word & 0xffff}')
    # Fixed-area usage is the resident game segments plus crt0/support/
    # neslib code, the startup vectors and the per-event thunk table.
    other_fixed = 3900 + 11 * len(events)
    fixed_free = 0x3fc0 - (
        sizes.get('CODE', 0) + sizes.get('RODATA', 0) + sizes.get('DATA', 0) + other_fixed)
    pin_budget = fixed_free - 32
    candidates = []
    if pin_budget > 0:
        for fn_name in translator.function_names:
            if fn_name not in called_from_function:
                continue
            size = sizes.get(f'E_{fn_name}', 0)
            # Pin only small helpers. Moving a large script function into
            # the 16 KiB fixed bank can overflow it and forces whole event
            # bodies out of their R7 bank for little call-overhead benefit.
            if 0 < size <= min(pin_budget, 256):
                candidates.append((size, fn_name))
    pinned = set()
    used = 0
    for size, fn_name in sorted(candidates):
        if used + size <= pin_budget:
            pinned.add(fn_name)
            used += size
    if pinned:
        code, events = prepare_code(pinned)
        write_body(static_locals)
    for segment_attempt in range(2):
        event_segments = {f'E_{event}': sizes.get(f'E_{event}', 0) for event in events}
        missing = [name for name, size in event_segments.items() if not size]
        if missing:
            raise ValueError(f'NES code banking: missing event segment(s) {", ".join(missing)}')
        extra_segments = {}
        if level_tilesets:
            for index in range(map_count):
                name = f'NESLVL_{index}'
                extra_segments[name] = sizes.get(name, 0)
            extra_segments['NESSPR'] = sizes.get('NESSPR', 0)
            missing = [name for name, size in extra_segments.items() if not size]
            if missing:
                raise ValueError(f'NES code banking: missing level segment(s) {", ".join(missing)}')
        all_segments = dict(event_segments)
        all_segments.update(extra_segments)
        try:
            banks, placement = _pack(all_segments)
            break
        except ValueError:
            if segment_attempt or 'MACO_NO_INLINE_ARRAYS' in compile_args:
                raise
            # Inlining every array access can push one huge script function
            # past one 8 KiB R7 bank. Retry with the callable runtime
            # helpers, which keeps such functions bankable.
            compile_args.append('-DMACO_NO_INLINE_ARRAYS')
            _run([*compile_args, '-o', folder / 'game.s', folder / 'game.c'], config.root, env,
                 'NES code banking: array fallback C compilation failed')
            _run([assembler, '-t', 'nes', '-o', folder / 'game.o', folder / 'game.s'],
                 config.root, env, 'NES code banking: array fallback assembly failed')
            sizes = _segment_sizes(folder / 'game.o', od65, env, config.root)
    gfx_bank = map_bank = None
    if level_tilesets:
        required = len(banks) + 2
        total_banks = 8
        while total_banks < required:
            total_banks *= 2
        if total_banks > MAX_BANKS:
            raise ValueError('NES code banking: levels and events require more than 512 KiB')
    else:
        if len(banks) > MAX_BANKS - 4:
            raise ValueError('NES code banking: too many event banks for MMC3')
        gfx_bank = len(banks) + 1
        map_bank = len(banks) + 2
        required = 1 + len(banks) + 2 + 2
        total_banks = 8
        while total_banks < required:
            total_banks *= 2
        if total_banks > MAX_BANKS:
            raise ValueError('NES code banking: required PRG exceeds 512 KiB')
    (folder / 'maco_config.h').write_text(
        _config_header(translator, gfx_bank or 1, map_bank or 2, map_count, level_tilesets, code),
        encoding='ascii')
    _run([*compile_args, '-o', folder / 'game.s', folder / 'game.c'], config.root, env,
         'NES code banking: final C compilation failed')
    _run([assembler, '-t', 'nes', '-o', folder / 'game.o', folder / 'game.s'],
         config.root, env, 'NES code banking: final assembly failed')
    final_sizes = _segment_sizes(folder / 'game.o', od65, env, config.root)
    for name, (bank, offset) in placement.items():
        size = final_sizes.get(name, 0)
        if size != all_segments[name] or offset + size > BANK:
            raise ValueError(f'NES code banking: {name} changed size after bank assignment')
    config_path = folder / 'game.cfg'
    helper_segments = _helper_segments(final_sizes)
    fixed_helpers = ()
    _ld65_config(config_path, total_banks, placement, gfx_bank, map_bank,
                 helper_segments, fixed_helpers)
    thunks = folder / 'thunks.s'
    thunks.write_text(emit_event_thunks(
        [EventThunk(f'maco_thunk_{event}', f'ev_{event}', placement[f'E_{event}'][0])
         for event in events], segment='CODE'), encoding='ascii')
    _run([assembler, '-t', 'nes', '-o', folder / 'thunks.o', thunks], config.root, env,
         'NES code banking: thunk assembly failed')
    objects = [folder / 'crt0.o', folder / 'support.o', folder / 'mmc3_bank.o',
               folder / 'thunks.o']
    if level_tilesets:
        level_banks = ', '.join(str(placement[f'NESLVL_{index}'][0])
                                for index in range(map_count))
        levels_asm = (
            '; Generated by tools/nes_mmc3_code.py\n.segment "RODATA"\n'
            '.export _maco_nes_level_bank\n_maco_nes_level_bank:\n'
            f'    .byte {level_banks}\n'
            '.export _maco_nes_level_count\n_maco_nes_level_count:\n'
            f'    .byte {map_count}\n'
            '.export _maco_nes_sprite_bank\n_maco_nes_sprite_bank:\n'
            f'    .byte {placement["NESSPR"][0]}\n')
        (folder / 'levels.s').write_text(levels_asm, encoding='ascii')
        _run([assembler, '-t', 'nes', '-o', folder / 'levels.o', folder / 'levels.s'],
             config.root, env, 'NES code banking: level table assembly failed')
        objects.append(folder / 'levels.o')
        _run([assembler, '-t', 'nes', f'-DMACO_MAP_WIDTH={nes_map_width}',
              '-o', folder / 'rows.o',
              config.root / 'src/ports/nes/nes_level_row.s'], config.root, env,
             'NES code banking: level row assembly failed')
        objects.append(folder / 'rows.o')
    _run([assembler, '-t', 'nes', '-D', 'MACO_NES_CODE_BANKING=1',
          '-o', folder / 'mmc3_bank.o', config.root / 'src/ports/nes/mmc3_bank.s'],
         config.root, env, 'NES code banking: mapper routine assembly failed')
    _assemble_neslib(folder, neslib, assembler, env, config.root)
    _run([assembler, '-t', 'nes', f'-DMACO_MAP_WIDTH={nes_map_width}',
          '-o', folder / 'support.o',
          config.root / 'src/ports/nes/support.s'], config.root, env,
         'NES code banking: support assembly failed')
    objects.append(folder / 'game.o')
    image_path = folder / 'game.nes'
    map_path = folder / 'game.map'
    try:
        _run([linker, '-t', 'nes', '-C', config_path, '-vm', '-m', map_path, '-o', image_path,
              *objects], config.root, env, 'NES code banking: link failed')
    except ValueError as link_error:
        message = str(link_error)
        if '-Oirs' not in compile_args or ('FIXED' not in message and 'GAME' not in message
                                            and 'R6 bank 0' not in message
                                            and 'fixed window' not in message):
            raise
        # cc65's -Oi inlines runtime helpers at every call site; dropping -i
        # keeps identical semantics while freeing hundreds of bytes in GAME/FIXED.
        print('NES code banking: GAME/FIXED overflow with -Oirs; retrying with -Ors.', flush=True)
        compact_args = ['-Ors' if arg == '-Oirs' else arg for arg in compile_args]
        _run([*compact_args, '-o', folder / 'game.s', folder / 'game.c'], config.root, env,
             'NES code banking: compact C compilation failed')
        _run([assembler, '-t', 'nes', '-o', folder / 'game.o', folder / 'game.s'],
             config.root, env, 'NES code banking: compact assembly failed')
        final_sizes = _segment_sizes(folder / 'game.o', od65, env, config.root)
        all_segments = {name: final_sizes.get(name, 0) for name in all_segments}
        banks, placement = _pack(all_segments)
        if level_tilesets:
            required = len(banks) + 2
        else:
            gfx_bank = len(banks) + 1
            map_bank = len(banks) + 2
            required = 1 + len(banks) + 2 + 2
        total_banks = 8
        while total_banks < required:
            total_banks *= 2
        if total_banks > MAX_BANKS:
            raise ValueError('NES code banking: compact PRG exceeds 512 KiB') from link_error
        (folder / 'maco_config.h').write_text(
            _config_header(translator, gfx_bank or 1, map_bank or 2, map_count, level_tilesets, code),
            encoding='ascii')
        _run([*compact_args, '-o', folder / 'game.s', folder / 'game.c'], config.root, env,
             'NES code banking: compact final C compilation failed')
        _run([assembler, '-t', 'nes', '-o', folder / 'game.o', folder / 'game.s'],
             config.root, env, 'NES code banking: compact final assembly failed')
        final_sizes = _segment_sizes(folder / 'game.o', od65, env, config.root)
        helper_segments = _helper_segments(final_sizes)
        fixed_helpers = ()
        _ld65_config(config_path, total_banks, placement, gfx_bank, map_bank,
                     helper_segments, fixed_helpers)
        thunks.write_text(emit_event_thunks(
            [EventThunk(f'maco_thunk_{event}', f'ev_{event}', placement[f'E_{event}'][0])
             for event in events], segment='CODE'), encoding='ascii')
        _run([assembler, '-t', 'nes', '-o', folder / 'thunks.o', thunks], config.root, env,
             'NES code banking: compact thunk assembly failed')
        try:
            _run([linker, '-t', 'nes', '-C', config_path, '-vm', '-m', map_path, '-o', image_path,
                  *objects], config.root, env, 'NES code banking: compact link failed')
        except ValueError as compact_error:
            overflows = getattr(compact_error, 'overflows', {})
            game_overflow = overflows.get('GAME', 0)
            fixed_overflow = overflows.get('FIXED', 0)
            if not game_overflow or fixed_overflow or not helper_segments:
                raise
            print('NES code banking: GAME overflow with -Ors; balancing runtime helpers between GAME and FIXED.',
                  flush=True)
            placed = False
            last_error = compact_error
            need = game_overflow
            fixed_cap = None
            tried = set()
            for _ in range(len(helper_segments) + 4):
                fixed = _choose_fixed_helpers(helper_segments, final_sizes, need, fixed_cap)
                if fixed is None or fixed in tried:
                    break
                tried.add(fixed)
                moved = sum(final_sizes[name] for name in fixed)
                _ld65_config(config_path, total_banks, placement, gfx_bank, map_bank,
                             helper_segments, fixed)
                try:
                    _run([linker, '-t', 'nes', '-C', config_path, '-vm', '-m', map_path,
                          '-o', image_path, *objects], config.root, env,
                         'NES code banking: helper placement link failed')
                    fixed_helpers = fixed
                    placed = True
                    break
                except ValueError as placement_error:
                    ov = getattr(placement_error, 'overflows', {})
                    if not ov or set(ov) - {'GAME', 'FIXED'}:
                        raise
                    last_error = placement_error
                    if 'FIXED' in ov:
                        new_cap = moved - ov['FIXED']
                        fixed_cap = new_cap if fixed_cap is None else min(fixed_cap, new_cap)
                    if 'GAME' in ov:
                        need = max(need, moved + ov['GAME'])
            if not placed:
                raise last_error
    image = image_path.read_bytes()
    map_text = map_path.read_text(encoding='ascii', errors='replace')
    layout = _validate(image, map_text, total_banks, placement, final_sizes, gfx_bank,
                       map_bank, level_count=map_count if level_tilesets else 0,
                       helper_segments=helper_segments, fixed_helpers=fixed_helpers)
    Path(staged).write_bytes(image)
    return layout
