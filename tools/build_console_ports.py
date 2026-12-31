#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Experimental native VM console projects and exports. Called by build_port.py."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile

PORTS = {
    'dreamcast': {'id': 7, 'sdk': 'kallistios', 'marker': 'Makefile.rules', 'suffix': '.elf', 'cpu': 'sh4'},
    'saturn': {'id': 8, 'sdk': 'libyaul', 'marker': 'share/build.pre.mk', 'suffix': '.cue', 'cpu': 'sh2'},
    'n64': {'id': 9, 'sdk': 'n64_inst', 'marker': 'mips64-elf/lib/libdragon.a', 'suffix': '.z64', 'cpu': 'mips'},
    'jaguar': {'id': 10, 'sdk': 'jaguar_sdk', 'marker': 'tools/build/jagdefs.mk', 'suffix': '.cof', 'cpu': 'm68k'},
    'neogeo': {'id': 11, 'sdk': 'ngdevkit', 'marker': 'include/ngdevkit/neogeo.h', 'suffix': '.zip', 'cpu': 'm68k'},
}
# Fixed desktop compiler disk layout, not sizeof(target PCodeHeader).
DISK_HEADER_SIZE = 14 + 16 * 5 + 96 * 130 + 64 * 130 + 2 + 64 * 164 + 2 + 32 * 6


def validate_pcode(data, port, native=False):
    if len(data) < DISK_HEADER_SIZE:
        raise ValueError('Truncated console P-code header.')
    magic, count, target, reserved, entry, assets, texts = struct.unpack_from('<IHBBHHH', data)
    if magic != 0x4D434D32 or target != PORTS[port]['id']:
        raise ValueError(f'P-code is not compiled for {port}. Use macoc --port {port}.')
    limit = 2048 if (port == 'neogeo' and not native) else 8192
    if count == 0 or count > limit or entry >= count or len(data) != DISK_HEADER_SIZE + count * 4:
        raise ValueError(f'Invalid {port} P-code length/entry (maximum {limit} instructions).')
    if assets > 96:
        raise ValueError('Too many P-code asset entries.')
    if texts > 64:
        raise ValueError('Too many P-code text entries.')
    variables = struct.unpack_from('<H', data, 14 + 16 * 5 + 96 * 130 + 64 * 130)[0]
    hud = struct.unpack_from('<H', data, DISK_HEADER_SIZE - 32 * 6 - 2)[0]
    if variables > 64 or hud > 32:
        raise ValueError('Invalid P-code variable/HUD counts.')


def prepare(config, port, source, pcode, project, native=False):
    data = pcode.read_bytes()
    validate_pcode(data, port, native=native)
    if project.exists() and (not project.is_dir() or
                             (any(project.iterdir()) and not (project / 'port.json').is_file())):
        raise ValueError(f'Refusing to overwrite an unmanaged console project: {project}')
    if (project / 'port.json').is_file():
        previous = json.loads((project / 'port.json').read_text(encoding='utf-8'))
        if previous.get('port') != port or previous.get('engine_root') != str(config.root):
            raise ValueError(f'Console project belongs to a different target/installation: {project}')
    project.mkdir(parents=True, exist_ok=True)
    (project / 'src').mkdir(exist_ok=True)
    # Wrapper sources leave the user's engine sources untouched. Absolute include
    # paths are intentional: the prepared project belongs to this installation.
    originals = {'main.c': 'src/ports/common/main.c', 'hal.c': 'src/ports/common/hal_console.c',
                 'backend.c': f'src/ports/{port}/backend.c',
                 'raster.c': 'src/ports/common/raster.c', 'audio.c': 'src/ports/common/audio.c',
                 'video.c': 'src/ports/common/video.c',
                 'save.c': 'src/ports/common/save.c', 'storage.c': f'src/ports/{port}/storage.c'}
    array_cells = 0
    array_budget = 0
    if native:
        from native_aot import HIGH_RES_ENTITY_CAPS, generate, feature_defines
        caps = {'text', 'tilemap', 'audio', 'fade', 'save', 'random', 'strings', 'mode'}
        # Dreamcast/N64/Saturn have a free bitmap layer for the parallax strip
        # and full writable script_map support via plat_console.c.
        if port in ('dreamcast', 'n64', 'saturn', 'neogeo'):
            caps.add('background')
            if port != 'neogeo':
                caps.add('script_map')
                caps.add('video')
        entities = 32
        if port in HIGH_RES_ENTITY_CAPS:
            entities = HIGH_RES_ENTITY_CAPS[port]
        array_budget = 512 if port == 'neogeo' else 4096
        view_w, view_h, cam_y = {
            'dreamcast': (320, 240, 0), 'saturn': (320, 240, 0),
            'n64': (320, 240, 0), 'jaguar': (320, 240, 0),
            'neogeo': (320, 240, 0),
        }[port]
        code, _, translator = generate(data, port, caps, entities,
                                       max_array_cells=array_budget)
        entities = translator.entity_slots
        (project / 'src/game.c').write_text(code, encoding='ascii')
        array_cells = translator.array_cells
        (project / 'maco_config.h').write_text(
            f'#pragma once\n#define MACO_MAX_ENTITIES {entities}\n'
            f'#define MACO_VIEW_W {view_w}\n#define MACO_VIEW_H {view_h}\n'
            f'#define MACO_CAM_Y {cam_y}\n'
            f'#define MACONDO_ARRAY_CELLS {array_cells}\n'
            '#define MACO_USE_STRINGS 1\n'
            f'#define MACO_SCRIPT_MAP {1 if port in ("dreamcast", "saturn", "n64") and translator.uses_script_map else 0}\n'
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
        originals = {'main.c': ('src/ports/dreamcast/main_native.c' if port == 'dreamcast' else 'src/ports/native/plat_console.c'),
                     'core.c': 'src/ports/native/maco_core.c',
                     'plat.c': ('src/ports/native/plat_console.c' if port == 'dreamcast' else 'src/ports/native/plat_console.c'),
                     'backend.c': f'src/ports/{port}/backend.c', 'raster.c': 'src/ports/common/raster.c',
                     'audio.c': 'src/ports/common/audio.c', 'video.c': 'src/ports/common/video.c',
                     'save.c': 'src/ports/common/save.c', 'storage.c': f'src/ports/{port}/storage.c'}
        if port in ('dreamcast', 'n64'):
            originals['text.c'] = 'src/ports/common/text.c'
    if port=='neogeo':
        originals['audio.c']='src/ports/neogeo/audio.c'
    for name, original in originals.items():
        (project / 'src' / name).write_text('#include "' + (config.root / original).as_posix() + '"\n', encoding='utf-8')
    if not native and pcode.resolve() != (project / 'game.pcode').resolve():
        shutil.copy2(pcode, project / 'game.pcode')
    lines = ['#pragma once', '#include <stdint.h>', 'static const uint8_t MACONDO_PCODE[] = {']
    lines += ['    ' + ','.join(f'0x{b:02x}' for b in data[i:i+16]) + ',' for i in range(0, len(data), 16)]
    lines += ['};', f'#define MACONDO_PCODE_SIZE {len(data)}u', '']
    if not native:
        # Explicit .project diagnostics may inspect P-code, but normal exports never call this branch.
        (project / 'game_console_pcode.h').write_text('\n'.join(lines), encoding='ascii')
    try:
        namespace = source.resolve().relative_to(config.root).as_posix()
    except ValueError:
        namespace = source.parent.name + '/' + source.name
    save_id = int.from_bytes(hashlib.sha256(namespace.encode('utf-8')).digest()[:4], 'little')
    title=''.join(c if 32<=ord(c)<127 and c not in '\\"' else '_' for c in source.stem.upper())[:16].ljust(16)
    (project / 'game_console_save.h').write_text(
        f'#pragma once\n#define MACONDO_SAVE_ID 0x{save_id:08x}u\n#define MACONDO_SAVE_NAME "MC{save_id:08X}"\n'
        f'#define MACONDO_SAVE_NGH 0x{(save_id&0x7fff)|0x8000:04x}\n#define MACONDO_GAME_TITLE "{title}"\n', encoding='ascii')
    from console_font import write_header
    write_header(project / 'game_console_font.h')
    shutil.copy2(config.root / f'src/ports/{port}/Makefile', project / 'Makefile')
    if native and port == 'dreamcast':
        makefile = project / 'Makefile'
        text = makefile.read_text()
        text = text.replace('KOS_CFLAGS += -O2 -std=gnu99 -I.',
                            'KOS_CFLAGS += -O2 -std=gnu99 -I. -DMACONDO_HAS_VIDEO -I' +
                            (config.root / 'src/ports/native').as_posix() + ' -I' +
                            (config.root / 'src/ports/common').as_posix())
        text = text.replace('OBJECTS := main.o core.o game.o plat.o backend.o raster.o audio.o text.o save.o storage.o',
                            'OBJECTS := main.o core.o game.o plat.o backend.o raster.o audio.o video.o text.o save.o storage.o')
        makefile.write_text(text, encoding='utf-8')
    if native and port == 'saturn':
        (project / 'Makefile').write_text('# Generated Saturn native-AOT Makefile\n# VM/P-code sources are not linked.\ninclude $(YAUL_INSTALL_ROOT)/share/build.pre.mk\nSH_PROGRAM:= macondo\nSH_BUILD_DIR:= build\nSH_SRCS:= src/main.c src/core.c src/game.c src/backend.c src/raster.c src/audio.c src/video.c src/save.c src/storage.c\nSH_CFLAGS+= -O3 -std=gnu99 -ffunction-sections -fdata-sections -I. -DMACONDO_NATIVE_AOT -DMACONDO_NATIVE_SATURN -DMACONDO_DISC_EXTERNAL_ASSETS -DMACONDO_CONSOLE_PCM -DMACONDO_CONSOLE_SAVE -DMACONDO_HAS_VIDEO -DMACONDO_DISABLE_FILE_PCODE -DMACONDO_TARGET_PORT=8\nIP_TITLE:= Macondo Native\nIP_VERSION:= V1.000\nIP_RELEASE_DATE:= 20261204\nIP_AREAS:= JTUBKAEL\nIP_PERIPHERALS:= JAMKST\nIP_MASTER_STACK_ADDR:= 0x06004000\nIP_SLAVE_STACK_ADDR:= 0x06001E00\nIP_1ST_READ_ADDR:= 0x06004000\nIP_1ST_READ_SIZE:= 0\ninclude $(YAUL_INSTALL_ROOT)/share/build.post.iso-cue.mk\n', encoding='utf-8')
        text = (project / 'Makefile').read_text()
        text = text.replace('src/main.c src/hal.c src/backend.c src/vm.c src/pcode_memory.c src/raster.c src/audio.c src/save.c src/storage.c',
                            'src/main.c src/core.c src/game.c src/backend.c src/raster.c src/audio.c src/video.c src/save.c src/storage.c')
        text = text.replace('IP_TITLE:= Macondo VM', 'IP_TITLE:= Macondo Native')
        text = text.replace('SH_CFLAGS+= -O3', 'SH_CFLAGS+= -DMACONDO_NATIVE_AOT -DMACONDO_NATIVE_SATURN -DMACONDO_HAS_VIDEO -I' +
                            (config.root / 'src/ports/native').as_posix() + ' -I' + (config.root / 'src/ports/common').as_posix() + '\nSH_CFLAGS+= -O3')
        (project / 'Makefile').write_text(text, encoding='utf-8')
    variables = {'PYTHON': Path(sys.executable), 'ENGINE_ROOT': config.root, 'MACO_CONFIG': config.path,
                 'GAME_SOURCE': source, 'PROJECT_ROOT': project}
    (project / 'project.mk').write_text(''.join(f'{key} := {value.as_posix()}\n' for key, value in variables.items()), encoding='utf-8')
    from make_console_assets import compile_assets
    asset_count = struct.unpack_from('<H', data, 10)[0]
    font_declared = any(data[95+i*130] == 5 for i in range(asset_count))
    if native and font_declared:
        raise ValueError(f'Native {port}: only the built-in ASCII font is supported; use a VM .project for TTF fonts')
    java = config.tool('java', 'java', 'Java 11+ JDK for font conversion') if font_declared else None
    resources = compile_assets(source, data, project, port, java=java, native_maps=native)
    if resources['unsupported_audio']:
        print(f'Warning: {port} audio conversion is unavailable; {len(resources["unsupported_audio"])} audio assets will report not loaded.')
    manifest = {'port': port, 'stage': 'native AOT' if native else 'VM with disc resources' if port == 'dreamcast' else 'native VM with ROM graphics', 'source': str(source),
                'asset_storage': resources.get('asset_storage', 'disc' if port == 'dreamcast' else 'rom'),
                'video_bytes': resources.get('video_bytes', 0), 'video_count': resources.get('video_count', 0),
                'runtime': 'native-aot' if native else 'vm', 'vm': not native,
                'engine_root': str(config.root), 'pcode_bytes': 0 if native else len(data), 'entities': entities if native else 128,
                'assets': True, 'audio': True, 'persistence': True, 'save_id': f'{save_id:08x}',
                'graphics_bytes': resources['graphics_bytes'], 'unsupported_audio': resources['unsupported_audio'],
                'array_cells': array_cells, 'array_capacity': array_budget,
                'array_bytes': array_cells * 2,
                'native_link_implemented': True, 'hardware_tested': False,
                'known_rendering_issue': False}
    (project / 'port.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return project


def definitions(port):
    args = ['-DMACONDO_EXPERIMENTAL_CONSOLE', '-DMACONDO_CONSOLE_SAVE', '-DMACONDO_DISABLE_PERSISTENCE',
            '-DMACONDO_DISABLE_FILE_PCODE', f'-DMACONDO_TARGET_PORT={PORTS[port]["id"]}']
    if port in ('dreamcast', 'n64', 'saturn', 'jaguar'):
        args.append('-DMACONDO_CONSOLE_PCM')
    if port in ('dreamcast', 'n64', 'saturn'):
        args.append('-DMACONDO_HAS_VIDEO')
    if port == 'saturn':
        args.append('-DMACONDO_DISC_EXTERNAL_ASSETS')
    if port == 'neogeo':
        args.append('-DMACONDO_NEOGEO')
    if port == 'jaguar':
        args.extend(['-DMACONDO_CUSTOM_ENTRY', '-DMACONDO_JAGUAR'])
    return args


def source_names(project):
    manifest = json.loads((project / 'port.json').read_text(encoding='utf-8'))
    if manifest.get('runtime') != 'native-aot':
        return ('main', 'hal', 'backend', 'vm', 'pcode_memory', 'raster', 'audio', 'save', 'storage')
    if manifest.get('port') == 'dreamcast':
        return ('main', 'core', 'game', 'plat', 'backend', 'raster', 'audio', 'video', 'text', 'save', 'storage')
    if manifest.get('port') == 'n64':
        return ('main', 'core', 'game', 'backend', 'raster', 'audio', 'video', 'text', 'save', 'storage')
    if manifest.get('port') in ('saturn',):
        return ('main', 'core', 'game', 'backend', 'raster', 'audio', 'video', 'save', 'storage')
    return ('main', 'core', 'game', 'backend', 'raster', 'audio', 'save', 'storage')


def native_flags(config, project):
    if 'game' not in source_names(project):
        return []
    port = json.loads((project / 'port.json').read_text())['port']
    return ['-DMACONDO_NATIVE_AOT', *(['-DMACONDO_NATIVE_SATURN'] if port == 'saturn' else []),
            '-I' + str(config.root / 'src/ports/native'), '-I' + str(config.root / 'src/ports/common')]


def build_n64(config, project, output, run):
    sdk = config.directory('n64_inst', '.toolchain/console-ports/n64-toolchain', 'mips64-elf/lib/libdragon.a')
    suffix = '.exe' if config.host == 'windows' else ''
    compiler = sdk / ('bin/mips64-elf-gcc' + suffix)
    tool = sdk / ('bin/n64tool' + suffix)
    for file in (compiler, sdk / ('bin/mips64-elf-g++' + suffix), tool,
                 sdk / 'mips64-elf/lib/libdragonsys.a', sdk / 'mips64-elf/lib/n64.ld'):
        if not file.is_file():
            raise ValueError(f'Missing N64 dependency: {file}. Run tools/setup_n64_sdk.py or configure n64_inst.')
    flags = ['-march=vr4300', '-mtune=vr4300', '-mabi=o64', '-O2', '-std=gnu17', '-Wall', '-Wextra',
             '-ffunction-sections', '-fdata-sections', '-DN64', *definitions('n64'), *native_flags(config, project),
             '-I' + str(sdk / 'mips64-elf/include'), '-I' + str(project)]
    objects = []
    for name in source_names(project):
        obj = project / (name + '.o')
        src_flags = [*flags, '-O3'] if name in ('raster', 'backend', 'game', 'core') else flags
        run([compiler, *src_flags, '-c', project / 'src' / (name + '.c'), '-o', obj], project)
        objects.append(obj)
    if 'game' in source_names(project):
        for name, source in [('compat-startup', config.root / 'src/ports/n64/compat_startup.S'),
                             ('compat-vectors', config.root / 'src/ports/n64/compat_vectors.c')]:
            obj = project / (name + '.o')
            run([compiler, *flags, '-c', source, '-o', obj], project)
            objects.append(obj)
    elf = project / 'macondo.elf'
    linker = sdk / ('bin/mips64-elf-g++' + suffix)
    run([linker, '-march=vr4300', '-mabi=o64', '-o', elf, *objects,
         '-L' + str(sdk / 'mips64-elf/lib'), '-Wl,-Tn64.ld,--gc-sections,--wrap=__do_global_ctors',
         *(['-Wl,--undefined=macondo_compat_start'] if 'game' in source_names(project) else []),
         '-Wl,--start-group', '-ldragon', '-lc', '-lm', '-ldragonsys', '-lgcc', '-Wl,--end-group'], project)
    if 'game' in source_names(project):
        from n64_compat import install_vectors
        elf.write_bytes(install_vectors(elf.read_bytes()))
    from console_binary import validate_native_elf
    validate_native_elf(elf.read_bytes(), 'n64')
    if output.suffix == '.elf':
        return elf
    rom = project / 'macondo.z64'
    # n64tool's open-source IPL3 loads the ELF directly. Compression and the
    # optional symbol table are deliberately omitted; no proprietary boot ROM.
    if 'game' in source_names(project):
        # Project64 3.x does not execute the ELF-loading IPL3 reliably. Use
        # libdragon's original open-source flat loader, not a retail boot ROM.
        header = config.path_value('n64_compat_ipl3', '.toolchain/console-ports/n64/boot/bin/ipl3_compat.z64')
        if not header.is_file() or header.stat().st_size != 4096:
            raise ValueError(f'Missing libdragon compatibility IPL3: {header}. Configure n64_compat_ipl3.')
        raw = project / 'macondo.bin'
        objcopy = sdk / ('bin/mips64-elf-objcopy' + suffix)
        run([objcopy, '-O', 'binary', '--remove-section=.intvectors', elf, raw], project)
        run([tool, '--title', 'Macondo Native', '--header', header, '--output', rom, raw], project)
        image = bytearray(rom.read_bytes())
        validate_native_elf(elf.read_bytes(), 'n64')
        # The bridge is the first .boot contribution, before the SDK _start.
        struct.pack_into('>I', image, 8, 0x80000400)
        struct.pack_into('>I', image, 16, raw.stat().st_size)
        # Append cartridge-ROM video archive ("MVAR") after raw payload so large
        # full-length MVID v2 streams never consume N64 RDRAM.
        vid_files = sorted(project.glob('video_*.bin'))
        if vid_files:
            table_off = (0x1000 + raw.stat().st_size + 255) & ~255
            if len(image) < table_off:
                image.extend(b'\x00' * (table_off - len(image)))
            elif len(image) > table_off:
                # Never truncate existing image bytes; align past current end.
                table_off = (len(image) + 255) & ~255
                image.extend(b'\x00' * (table_off - len(image)))
            header_size = 8 + 16 * len(vid_files)
            payload_off = (table_off + header_size + 15) & ~15
            table = bytearray(struct.pack('>4sI', b'MVAR', len(vid_files)))
            blobs = bytearray(b'\x00' * (payload_off - (table_off + header_size)))
            cursor = payload_off
            for vf in vid_files:
                vid_id = int(vf.stem.split('_', 1)[1])
                vdata = vf.read_bytes()
                table.extend(struct.pack('>IIII', vid_id, cursor, len(vdata), 0))
                blobs.extend(vdata)
                pad = (-len(vdata)) % 16
                if pad:
                    blobs.extend(b'\x00' * pad)
                cursor += len(vdata) + pad
            image.extend(table)
            image.extend(blobs)
        rom.write_bytes(image)
    else:
        raise ValueError('N64 normal exports must use native AOT; VM ROM generation is disabled.')
    from fix_n64_save_header import fix
    fix(rom)
    return rom


def build_m68k(config, port, project, run, output=None):
    suffix = '.exe' if config.host == 'windows' else ''
    cc = config.tool('console_m68k_cc', '.toolchain/sgdk/SGDK-master/bin/gcc.exe' if config.host == 'windows' else 'm68k-elf-gcc')
    objcopy = config.tool('console_m68k_objcopy', str(Path(cc).with_name('objcopy' + suffix)) if config.host == 'windows' else 'm68k-elf-objcopy')
    libgcc = config.path_value('console_m68k_libgcc', '.toolchain/sgdk/SGDK-master/lib/libgcc.a')
    cc_args = [cc]
    if config.host == 'windows':
        # SGDK relocates cc1/as/ld next to its generic-named GCC driver.
        cc_args.append('-B' + str(Path(cc).parent) + os.sep)
    flags = ['-m68000', '-O2', '-std=gnu99', '-ffreestanding', '-fno-builtin', '-ffunction-sections', '-fdata-sections',
             '-Wall', '-Wextra', *definitions(port), *native_flags(config, project), '-I' + str(config.root / 'src/ports/common/freestanding'), '-I' + str(project)]
    sources = [project / 'src' / (name + '.c') for name in source_names(project)]
    sources.append(config.root / 'src/ports/common/freestanding/memory.c')
    objects = []
    for index, source in enumerate(sources):
        obj = project / f'native-{index}.o'
        run([*cc_args, *flags, '-c', source, '-o', obj], project)
        objects.append(obj)
    startup = project / 'startup.o'
    run([*cc_args, '-m68000', *native_flags(config, project), '-I'+str(project), '-c', config.root / f'src/ports/{port}/startup.S', '-o', startup], project)
    elf = project / 'macondo.elf'
    run([*cc_args, '-m68000', '-nostdlib', '-Wl,--gc-sections,-Map=' + str(project / 'macondo.map'),
         '-Wl,-T' + str(config.root / f'src/ports/{port}/link.ld'), '-o', elf, startup, *objects, libgcc], project)
    from console_binary import validate_native_elf
    validate_native_elf(elf.read_bytes(), port)
    raw = project / 'macondo.bin'
    run([objcopy, '-O', 'binary', elf, raw], project)
    if port == 'jaguar':
        from console_binary import jaguar_coff
        artifact = project / 'macondo.cof'
        artifact.write_bytes(jaguar_coff(elf.read_bytes(), raw.read_bytes()))
        return artifact
    from pack_neogeo import pack
    artifact = project / 'macondo.zip'
    resources = json.loads((project / 'console_assets.json').read_text(encoding='utf-8'))
    assembler=config.tool('z80_asm', '.toolchain/sgdk/SGDK-master/bin/sjasm.exe' if config.host=='windows' else 'sjasm', 'SjASM Z80 assembler')
    m1=project/'macondo-m1.bin'
    with tempfile.TemporaryDirectory(prefix='.sound-',dir=project) as folder:
        candidate=Path(folder)/'driver.bin'
        run([assembler,'-q','-i'+str(project),config.root/'src/ports/neogeo/sound_driver.asm',candidate],project)
        code=candidate.read_bytes()
        if len(code)<0x69 or len(code)>0x8000 or code[0]!=0xc3:
            raise ValueError('Invalid Neo Geo Z80 driver image')
        m1.write_bytes(code)
    chips = pack(raw.read_bytes(), artifact, name=output.stem if output else 'macondo', images=resources['images'],
                 m1=code.ljust(128*1024,b'\0'),v1=(project/'macondo-v1.bin').read_bytes())
    print(f'Neo Geo ROM chips: P1 {len(chips["1337-p1.p1"]):,} B; '
          f'C-ROM {len(chips["1337-c1.c1"]) + len(chips["1337-c2.c2"]):,} B')
    return artifact


def build(config, port, source, pcode, output, run, error):
    extra = '.elf' if port=='n64' else ('.cdi' if port=='dreamcast' else '')
    if output.suffix != '.project' and output.suffix not in (PORTS[port]['suffix'], extra):
        raise error(f'{port}: output must be {PORTS[port]["suffix"]}, .project or .pcode' + (f' (also {extra})' if extra else '') + '.')
    # Normal console-ROM exports are native AOT. A .project is diagnostic/SDK
    # material only and must never replace or masquerade as the final image.
    native = port in ('dreamcast', 'n64', 'saturn', 'jaguar', 'neogeo') and output.suffix != '.project'
    project = output if output.suffix == '.project' else config.root / 'build/exports' / (port + '-native' if native else port)
    # Never overwrite source/config/P-code files with a generated project.
    if project == config.root or project in (source, pcode):
        raise error('Unsafe console project output directory.')
    prepare(config, port, source, pcode, project, native=native)
    if output.suffix == '.project':
        print(f'Prepared experimental {port} project: {project} (not a ROM).')
        return
    if port == 'n64':
        artifact = build_n64(config, project, output, run)
    elif port in ('jaguar', 'neogeo'):
        artifact = build_m68k(config, port, project, run, output)
    else:
        profile = PORTS[port]
        default = '.toolchain/console-ports/' + ('dreamcast' if port == 'dreamcast' else 'saturn-install')
        sdk = config.directory(profile['sdk'], default, profile['marker'])
        make = config.tool('make', 'make', 'GNU Make')
        env = os.environ.copy()
        variable = 'KOS_BASE' if port == 'dreamcast' else 'YAUL_INSTALL_ROOT'
        env[variable] = str(sdk)
        if port == 'saturn':
            env['YAUL_ARCH_SH_PREFIX'] = config.value('yaul_sh_prefix', 'sh2eb-elf')
            env['YAUL_ARCH_M68K_PREFIX'] = config.value('yaul_m68k_prefix', 'm68kelb-elf')
            if config.host == 'windows':
                xorriso = config.path_value('xorrisofs', '.toolchain/console-ports/yaul-win64/msys2/usr/bin/xorrisofs.exe')
                if not xorriso.is_file() and Path(str(xorriso)+'.exe').is_file():
                    xorriso = Path(str(xorriso)+'.exe')
                if not xorriso.is_file():
                    raise error(f'Missing xorrisofs: {xorriso}. Configure xorrisofs in maco.config.')
                env['MAKE_ISO_XORRISOFS'] = xorriso.as_posix()
            else:
                env['MAKE_ISO_XORRISOFS'] = config.tool('xorrisofs', 'xorrisofs', 'xorrisofs')
        if config.host == 'windows':
            bash = config.tool('bash', 'bash', 'MSYS2 Bash')
            env['PATH'] = str(Path(bash).parent) + os.pathsep + str(sdk / 'bin') + os.pathsep + env['PATH']
            if port == 'dreamcast':
                setup = config.path_value('dreamcast_env', '.toolchain/console-ports/dreamcast-macondo.env')
                if not setup.is_file():
                    raise error(f'Missing local KOS environment: {setup}. Run tools/setup_dreamcast_sdk.py.')
                run([bash, '-c', 'export PATH="/usr/bin:$PATH"; source "$1" && exec make -C "$2" all',
                     'macondo-kos', setup.as_posix(), project.as_posix()], project, env)
            else:
                # Native GCC sees SDK and generated paths in forward-slash form.
                env['YAUL_INSTALL_ROOT'] = sdk.as_posix()
                env['MACO_XORRISOFS'] = env['MAKE_ISO_XORRISOFS'].replace('\\', '/')
                env['MACO_PYTHON'] = Path(sys.executable).as_posix()
                env['MAKE_ISO_XORRISOFS'] = (config.root / 'tools/xorrisofs_windows.sh').as_posix()
                run([bash, '-c', 'export PATH="/usr/bin:$PATH"; exec make -C "$1" all',
                     'macondo-yaul', project.as_posix()], project, env)
        else:
            run([make, '-C', project, 'all'], project, env)
        artifact = project / ('macondo.elf' if port == 'dreamcast' else 'macondo.cue')
        from console_binary import validate_native_elf
        native_elf = artifact if port == 'dreamcast' else project / 'build/macondo.elf'
        validate_native_elf(native_elf.read_bytes(), port)
        if port=='dreamcast' and output.suffix=='.cdi':
            from package_dreamcast import build as build_disc
            artifact=build_disc(config,project,run,source.stem.upper())
    if not artifact.is_file():
        raise error(f'{port} did not produce {artifact}.')
    output.parent.mkdir(parents=True, exist_ok=True)
    if port == 'saturn':
        # A CUE is not a self-contained executable. Never publish only its text.
        binary = artifact.with_suffix('.iso')
        if not binary.is_file():
            raise error(f'Missing Saturn disc image: {binary}')
        shutil.copy2(binary, output.with_suffix('.iso'))
        output.write_text(artifact.read_text(encoding='ascii').replace(binary.name, output.with_suffix('.iso').name), encoding='ascii')
    else:
        with tempfile.NamedTemporaryFile(prefix='.maco-console-', dir=output.parent, delete=False) as file:
            staged = Path(file.name)
        try:
            shutil.copy2(artifact, staged)
            os.replace(staged, output)
        finally:
            staged.unlink(missing_ok=True)
    if port == 'neogeo':
        for companion in ('.xml', '.neo'):
            src = artifact.with_suffix(companion)
            dst = output.with_suffix(companion)
            if src.is_file() and src.resolve() != dst.resolve():
                shutil.copy2(src, dst)
    if native:
        from console_binary import validate_native_console_artifact
        validate_native_console_artifact(output.read_bytes(), port)
    print(f'Created experimental {port} output: {output} (not hardware-tested).')
