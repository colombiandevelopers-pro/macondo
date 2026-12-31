# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build AOT Jaguar and TMS9918 ports using locally installed generic tools."""
import json
import os
import re
import tempfile
from pathlib import Path
from native_aot import generate, feature_defines
from make_native_platform_assets import build as build_assets
from sdcc_build import (compile_batch_parallel, compile_c_cached, sdcc_max_allocs, sdcc_opt_flag)

PROFILES = {'jaguar': (320, 240, 0, 32, '.cof'),
            'sg1000': (256, 192, 48, 8, '.sg'), 'coleco': (256, 192, 48, 8, '.col')}


def validate_tms_layout(text, port):
    """Validate linked areas, not merely the padded file's length."""
    areas = {name: (int(addr, 16), int(size, 16)) for name, addr, size in
             re.findall(r'^(_\w+)\s+([0-9A-F]+)\s+([0-9A-F]+)\s*=', text, re.M)}
    if '_CODE' not in areas or '_DATA' not in areas:
        raise ValueError('SDCC map is missing code/data areas')
    rom_start = 0x8000 if port == 'coleco' else 0
    ram_start = 0x7000 if port == 'coleco' else 0xc000
    rom_end, ram_end = rom_start, ram_start
    for name, (addr, size) in areas.items():
        if not size:
            continue
        if name in ('_DATA', '_INITIALIZED', '_BSS', '_BSEG'):
            if addr < ram_start or addr + size > ram_start + 832:
                raise ValueError(f'{port}: {name} exceeds physical RAM with 192-byte stack reserve')
            ram_end = max(ram_end, addr + size)
        elif name in ('_CODE', '_HOME', '_INITIALIZER', '_GSINIT', '_GSFINAL'):
            if addr < rom_start or addr + size > rom_start + 32768:
                raise ValueError(f'{port}: {name} exceeds the unbanked 32 KiB ROM')
            rom_end = max(rom_end, addr + size)
    return {'rom_used': rom_end - rom_start, 'ram_used': ram_end - ram_start, 'stack_reserve': 192}


def build(config, port, source, pcode, output, run, error):
    width, height, cam_y, entities, suffix = PROFILES[port]
    if output.suffix != suffix:
        raise error(f'{port}: output must be {suffix} or .pcode')
    folder = config.root / 'build/exports' / (port + '-native')
    folder.mkdir(parents=True, exist_ok=True)
    caps = {'text', 'tilemap', 'audio', 'fade', 'random'}
    if port == 'jaguar':
        caps.update(('strings', 'background', 'mode'))
    array_budget = 4096 if port == 'jaguar' else 64
    code, program, translator = generate(pcode.read_bytes(), port, caps, entities,
                                        max_array_cells=array_budget)
    (folder / 'maco_game.c').write_text(code, encoding='ascii')
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    (folder / 'maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES {entities}\n#define MACO_VIEW_W {width}\n'
        f'#define MACO_VIEW_H {height}\n#define MACO_CAM_Y {cam_y}\n'
        f'#define MACO_MAP_COUNT {map_count}\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n' +
        ('#define MACO_USE_STRINGS 1\n'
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
         '#define maco_set_window maco_console_set_window\n' if port == 'jaguar' else '') +
        ('#define MACO_COLECO 1\n' if port == 'coleco' else '') +
        ('#define MACO_DIRECT_KEYS 1\n' if port in ('sg1000', 'coleco') else '') +
        (f'#define MACO_MAP_OVERLAY 1\n#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n'
         if port in ('sg1000', 'coleco') and translator.uses_map_overlay else '') +
        feature_defines(translator), encoding='ascii')
    asset_code = build_assets(program.assets, source, port,
                              map_overlay=translator.uses_map_overlay)
    (folder / 'maco_assets.h').write_text(asset_code, encoding='ascii')
    map_storage_match = re.search(r'^#define MACO_LEVEL_STORAGE_BYTES (\d+)u$', asset_code, re.M)
    map_storage_bytes = int(map_storage_match.group(1)) if map_storage_match else 0
    native = config.root / 'src/ports/native'
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.maco-native-', dir=output.parent) as temporary:
        staged = Path(temporary) / ('game' + suffix)
        if port == 'jaguar':
            cc = config.tool('console_m68k_cc', '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc')
            objcopy = config.tool('console_m68k_objcopy', str(Path(cc).with_name('objcopy.exe')) if config.host == 'windows' else 'm68k-elf-objcopy')
            libgcc = config.path_value('console_m68k_libgcc', '.toolchain/sgdk/SGDK-master/lib/libgcc.a')
            if not libgcc.is_file():
                raise error(f'Missing m68k libgcc: {libgcc}')
            common = config.root / 'src/ports/common'
            from console_font import write_header
            write_header(folder / 'game_console_font.h')
            args = [cc] + (['-B' + str(Path(cc).parent) + os.sep] if config.host == 'windows' else [])
            flags = ['-m68000', '-O3', '-std=gnu99', '-ffreestanding', '-fno-builtin',
                     '-ffunction-sections', '-fdata-sections', '-Wall', '-Wextra',
                     '-DMACONDO_JAGUAR', '-DMACONDO_NO_MODE7_MIPS',
                     '-I' + str(common / 'freestanding'), '-I' + str(common),
                     '-I' + str(native), '-I' + str(folder)]
            sources = [folder / 'maco_game.c', native / 'maco_core.c', native / 'plat_jaguar.c',
                       config.root / 'src/ports/jaguar/backend.c', common / 'raster.c', common / 'freestanding/memory.c']
            objects = []
            for i, src in enumerate(sources):
                obj = folder / f'aot-{i}.o'
                run([*args, *flags, '-c', src, '-o', obj], folder)
                objects.append(obj)
            crt = folder / 'startup.o'
            run([*args, '-m68000', '-c', config.root / 'src/ports/jaguar/startup.S', '-o', crt], folder)
            elf = folder / 'macondo.elf'
            run([*args, '-m68000', '-nostdlib', '-Wl,--gc-sections,-Map=' + str(folder / 'game.map'),
                 '-Wl,-T' + str(config.root / 'src/ports/jaguar/link.ld'), '-o', elf, crt, *objects, libgcc], folder)
            raw = folder / 'macondo.bin'
            run([objcopy, '-O', 'binary', elf, raw], folder)
            from console_binary import validate_native_elf, jaguar_coff
            validate_native_elf(elf.read_bytes(), 'jaguar')
            staged.write_bytes(jaguar_coff(elf.read_bytes(), raw.read_bytes()))
        else:
            sdk = config.directory('gbdk', '.toolchain/gbdk', 'lib/z80/z80.lib')
            exe = '.exe' if config.host == 'windows' else ''
            cc = sdk / ('bin/sdcc' + exe)
            assembler = sdk / ('bin/sdasz80' + exe)
            makebin = sdk / ('bin/makebin' + exe)
            for tool in (cc, assembler, makebin):
                if not tool.is_file():
                    raise error(f'Missing GBDK tool: {tool}')
            crt = folder / 'crt0.rel'
            run([assembler, '-plosgff', crt, native / ('crt_coleco.s' if port == 'coleco' else 'crt_sg1000.s')], folder)
            max_allocs = sdcc_max_allocs()
            opt_flag = sdcc_opt_flag()
            cc_flags = [cc, '-mz80', '--std-sdcc99', opt_flag, '--max-allocs-per-node', str(max_allocs),
                        '-DMACONDO_LOW_RESOURCE', '-I' + str(folder), '-I' + str(native)]
            cache_dir = config.root / 'build/cache/sdcc'
            c_sources = [folder / 'maco_game.c', native / 'maco_core.c', native / 'plat_tms9918.c']
            rel_objs = [folder / f'game-{i}.rel' for i in range(len(c_sources))]
            compile_batch_parallel([
                (lambda s=src, o=obj: compile_c_cached(run, cc_flags, s, o, folder, [folder, native], cache_dir))
                for src, obj in zip(c_sources, rel_objs)
            ])
            objects = [crt, *rel_objs]
            ihx = folder / 'game.ihx'
            need_banked = False
            try:
                run([cc, '-mz80', '--no-std-crt0', '--code-loc', '0x8100' if port == 'coleco' else '0x0100',
                     '--data-loc', '0x7000' if port == 'coleco' else '0xc000',
                     '-L' + str(sdk / 'lib/z80'), '-o', ihx, *objects, 'z80.lib'], folder)
                run([makebin, '-s', '65536', ihx, folder / 'game.full.bin'], folder)
                data = (folder / 'game.full.bin').read_bytes()
                start = 0x8000 if port == 'coleco' else 0
                if any(b != 255 for b in data[start + 32768:]):
                    need_banked = True
                else:
                    layout = validate_tms_layout(ihx.with_suffix('.map').read_text(errors='replace'), port)
                    staged.write_bytes(data[start:start + 32768])
                    print(f'{port}: {layout["rom_used"]} ROM bytes, {layout["ram_used"]}/832 RAM bytes + 192-byte stack reserve')
            except Exception as exc:
                if 'exceeds physical RAM' in str(exc):
                    raise
                need_banked = True
            if need_banked:
                mapper_name = 'MegaCart' if port == 'coleco' else 'Sega Mapper'
                print(f'{port}: unbanked 32 KiB cartridge overflow; retrying with automatic {mapper_name} banking.', flush=True)
                from tms_banked import build_tms_banked
                layout = build_tms_banked(
                    port=port, sdk=sdk, cc=cc, assembler=assembler, folder=folder,
                    native=native, staged=staged, run=run, cache_dir=cache_dir)
        manifest = {'port': port, 'runtime': 'native-aot', 'vm': False, 'source': str(source),
                    'entities': entities, 'hardware_tested': False, 'output_bytes': staged.stat().st_size,
                    'map_image_storage_bytes': map_storage_bytes}
        if port != 'jaguar':
            manifest.update(layout)
        (folder / 'native.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
        os.replace(staged, output)
    print(f'Created native {port} image: {output} ({output.stat().st_size:,} bytes; '
          f'{translator.array_cells} array cells / {translator.array_cells * 2:,} RAM bytes)')
    if port != 'jaguar' and layout.get('hardware_warning'):
        print(layout['hardware_warning'], flush=True)
    if port == 'jaguar':
        print(f'Jaguar map image payload: {map_storage_bytes:,} bytes before runtime expansion')
