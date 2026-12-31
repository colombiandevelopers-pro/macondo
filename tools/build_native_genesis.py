# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""SGDK build of the selected game through native AOT, with no fixed demo/VM.

``variant`` and ``defines`` let machines that share the Mega Drive VDP (Sega
Pico) reuse the same runtime in their own project directory.
"""
from pathlib import Path
import shutil
from native_aot import generate, feature_defines
from make_native_8bit_assets import build as build_assets, SKY_DEFAULT


def build(config, source, pcode, output, run, variant='genesis', defines=()):
    from build_port import java_environment
    sdk = config.directory('sgdk', '.toolchain/sgdk/SGDK-master', 'makefile.gen')
    env = java_environment(config)
    env['PATH'] = str(sdk / 'bin') + __import__('os').pathsep + env['PATH']
    project = config.root / f'build/exports/{variant}-native/project'
    for sub in ('src', 'inc', 'res'):
        (project / sub).mkdir(parents=True, exist_ok=True)
    code, program, translator = generate(pcode.read_bytes(), 'genesis',
                                        {'text', 'tilemap', 'background', 'audio', 'fade', 'random', 'strings', 'script_map'}, 32,
                                        max_array_cells=1024)
    from make_genesis_mode7_assets import has_mode7_assets, is_large_mode7_assets, build_mode7_assets
    gen_mode7 = has_mode7_assets(program.assets, source)
    use_fast_m7 = gen_mode7 and ('MACO_SCD_ASIC' not in defines)
    # Auto-activate SEGA SSF bank switching ONLY when the game uses a large (>=768x768) Mode 7 world.
    # Sega Pico has 4 MiB carts and no SSF mapper, so it always uses the 512x512 fast path.
    use_ssf_m7 = use_fast_m7 and ('MACO_PICO' not in defines) and is_large_mode7_assets(program.assets, source)
    (project / 'src/game.c').write_text(code, encoding='ascii')
    view_w = 256 if use_ssf_m7 else 320
    (project / 'inc/maco_config.h').write_text(
        f'#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W {view_w}\n#define MACO_VIEW_H 224\n#define MACO_CAM_Y 16\n#define MACONDO_LOW_RESOURCE 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
        f'#define MACO_SCRIPT_MAP {1 if translator.uses_script_map else 0}\n'
        + ('#define MACO_SCRIPT_MAP_W 192\n' if translator.uses_script_map else '')
        + ('#define MACO_GEN_MODE7 1\n'
           + ('#define MACO_GEN_FAST_MODE7 1\n' if use_fast_m7 else '')
           + ('#define MACO_GEN_SSF_MODE7 1\n' if use_ssf_m7 else '')
           + '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
           '#define MACO_HAS_HW_SPRITE_EX 1\n'
           '#define MACO_HAS_HW_MODE7_API 1\n'
           '#define MACO_HAS_HW_FRAME_DELTA 1\n'
           '#define MACO_HAS_HW_MODE7_SUBPX 1\n'
           '#define maco_set_layer_affine maco_gen_set_layer_affine\n'
           '#define maco_draw_sprite_ex maco_gen_draw_sprite_ex\n'
           '#define maco_mode7_set_options maco_gen_mode7_set_options\n'
           '#define maco_mode7_horizon maco_gen_mode7_horizon\n'
           '#define maco_mode7_project maco_gen_mode7_project\n'
           '#define maco_mode7_unproject maco_gen_mode7_unproject\n'
           '#define maco_frame_delta maco_gen_frame_delta\n'
           '#define maco_mode7_subpx maco_gen_mode7_subpx\n' if gen_mode7 else '')
        + '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
        '#define MACO_HAS_HW_BLEND 1\n'
        '#define MACO_HAS_HW_WINDOW 1\n'
        + ('#define MACO_HAS_HW_AUDIO_PAN 1\n'
           '#define maco_set_audio_pan maco_genesis_set_audio_pan\n'
           if 'MACO_PICO' not in defines else '')
        + '#define maco_set_video_mode maco_gen_set_video_mode\n'
        '#define maco_set_layer_scroll maco_gen_set_layer_scroll\n'
        '#define maco_set_hdma_effect maco_gen_set_hdma_effect\n'
        '#define maco_set_blend maco_gen_set_blend\n'
        '#define maco_set_window maco_gen_set_window\n' + feature_defines(translator)
        + ''.join(f'#define {name} 1\n' for name in defines), encoding='ascii')
    ssf_info = None
    if gen_mode7:
        if use_ssf_m7:
            assets_h, ssf_info = build_mode7_assets(program.assets, source, compiled_project_dir=project, ssf_mode=True)
            (project / 'inc/maco_assets.h').write_text(assets_h, encoding='ascii')
            for stale in ('out/release/src/m7_kernels.o', 'out/release/_deps/src/m7_kernels.d'):
                sp = project / stale
                if sp.exists():
                    sp.unlink()
        else:
            (project / 'inc/maco_assets.h').write_text(
                build_mode7_assets(program.assets, source,
                                   compiled_project_dir=(project if use_fast_m7 else None),
                                   n_angles=(32 if 'MACO_PICO' in defines else 64)),
                encoding='ascii')
            for stale in ('src/m7_ssf_tables.c',):
                sp = project / stale
                if sp.exists():
                    sp.unlink()
            if not use_fast_m7:
                for stale in ('src/m7_kernels.s', 'src/m7_dma.s'):
                    sp = project / stale
                    if sp.exists():
                        sp.unlink()
    else:
        for stale in ('src/m7_kernels.s', 'src/m7_dma.s', 'src/m7_ssf_tables.c'):
            sp = project / stale
            if sp.exists():
                sp.unlink()
        (project / 'inc/maco_assets.h').write_text(
            build_assets(program.assets, source, 'genesis', SKY_DEFAULT, 16,
                         map_overlay=translator.uses_map_overlay or translator.uses_script_map),
            encoding='ascii')
    (project / 'inc/stdint.h').write_text('#ifndef MACO_GENESIS_STDINT_H\n#define MACO_GENESIS_STDINT_H\n#include <types.h>\n#endif\n', encoding='ascii')
    for name in ('maco_rt.h',):
        shutil.copy2(config.root / 'src/ports/native' / name, project / 'inc' / name)
    for name, original in (('core.c', 'maco_core.c'), ('main.c', 'plat_genesis.c')):
        (project / 'src' / name).write_text('#include "maco_config.h"\n#include "' + (config.root / 'src/ports/native' / original).as_posix() + '"\n', encoding='ascii')
    def make_path(path):
        s = path.as_posix()
        return '/' + s[0].lower() + s[2:] if config.host == 'windows' and len(s) > 2 and s[1] == ':' else s
    gdk, proj = make_path(sdk), make_path(project)
    if any(c.isspace() for c in gdk + proj):
        raise ValueError('SGDK does not support spaces in SDK/project paths')
    make = sdk / 'bin/make.exe' if config.host == 'windows' else config.tool('make', 'make')
    args = [make, f'GDK={gdk}', f'GDK_WIN={gdk}', f'INC_LIB={gdk}/inc', f'SRC_LIB={gdk}/src', '-f', f'{gdk}/makefile.gen', '-C', proj]
    extra = '-ffunction-sections -fdata-sections -Wl,--gc-sections'
    if config.host == 'windows':
        extra = '-I' + sdk.as_posix() + '/inc ' + extra
    args.append('EXTRA_FLAGS=' + extra)
    run(args, config.root, env)
    rom = project / 'out/release/rom.bin'
    if not rom.is_file():
        raise ValueError('SGDK did not produce the selected native game')
    if use_ssf_m7:
        from make_genesis_ssf_mode7 import assemble_and_pack_ssf_rom
        bank0_elf = project / 'out/release/rom.out'
        size = assemble_and_pack_ssf_rom(rom, bank0_elf, project, ssf_info, sdk, output)
        print(f'Created native Genesis SEGA SSF ROM: {output} ({size:,} ROM bytes)')
    else:
        size = rom.stat().st_size
        limit = 4 * 1024 * 1024
        if size > limit:
            raise ValueError(f'Genesis ROM uses {size:,} bytes, exceeding the {limit:,}-byte cartridge limit')
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(rom, output)
        print(f'Created native {"Genesis" if variant == "genesis" else variant} ROM: {output} ({size:,}/{limit:,} ROM bytes)')
