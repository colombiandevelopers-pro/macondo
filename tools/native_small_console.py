# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""General native GB/NES exports using the same event translator as other consoles.

The Mega Duck / Cougar Boy port (``megaduck``) is the Game Boy runtime built with GBDK's ``duck``
target: it shares the ``gb`` assets, configuration and platform layer."""
from pathlib import Path
from native_aot import generate, feature_defines
from make_native_8bit_assets import build, SKY_DEFAULT


def write_program(data, port, source, output):
    root = Path(__file__).resolve().parent.parent
    gb_family = port in ('gb', 'megaduck')
    entities = 16 if gb_family else 8
    code, program, translator = generate(data, port, {'text', 'tilemap', 'audio', 'fade', 'random'}, entities,
                                         max_array_cells=64)
    asset_port = 'gb' if gb_family else port
    width, height, cam_y = (160, 144, 96) if gb_family else (256, 240, 0)
    map_count = sum(1 for _ident, kind, _rel in program.assets if kind == 4)
    (output.parent / 'maco_config.h').write_text(
        f'#ifndef MACO_CONFIG_H\n#define MACO_CONFIG_H\n#define MACO_MAX_ENTITIES {entities}\n'
        '#define MACONDO_LOW_RESOURCE 1\n'
        f'#define MACO_VIEW_W {width}\n#define MACO_VIEW_H {height}\n#define MACO_CAM_Y {cam_y}\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n'
        f'#define MACO_MAP_COUNT {map_count}\n'
        f'#define MACO_MAP_OVERLAY {1 if (gb_family or port in ("gbc", "nes")) and getattr(translator, "uses_map_overlay", False) else 0}\n' +
        ('#define MACO_MAP_PATCHES 64\n#define MACO_MAP_COMPACT_PATCHES 1\n' if getattr(translator, "uses_map_overlay", False) else '') +
        ('#define MACO_DIRECT_KEYS 1\n' if port == 'nes' else '') +
        ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n#define MACO_HAS_HW_BLEND 1\n'
         '#define maco_set_layer_scroll maco_nes_set_layer_scroll\n'
         '#define maco_set_hdma_effect maco_nes_set_hdma_effect\n'
         '#define maco_set_blend maco_nes_set_blend\n' if port == 'nes' else '') +
        ('#define MACO_HAS_HW_LAYER_SCROLL 1\n#define MACO_HAS_HW_WINDOW 1\n#define MACO_HAS_HW_HDMA_EFFECT 1\n#define MACO_HAS_HW_AUDIO_PAN 1\n'
         '#define maco_set_layer_scroll maco_gbdk_set_layer_scroll\n'
         '#define maco_set_window maco_gbdk_set_window\n'
         '#define maco_set_hdma_effect maco_gbdk_set_hdma_effect\n'
         '#define maco_set_audio_pan maco_gbdk_set_audio_pan\n' if gb_family else '') +
        ('#define MACO_MONO_GB 1\n' if gb_family else '') + '#endif\n' + feature_defines(translator), encoding='ascii')
    sky = (255, 255, 255) if gb_family else SKY_DEFAULT
    (output.parent / 'maco_assets.h').write_text(build(program.assets, source, asset_port, sky, cam_y), encoding='ascii')
    # Keep the existing single-source linker setup, but include native C rather
    # than interpreting the intermediate file on the console. MMC3 builds pin
    # AOT event functions in R6; the normal NROM preprocessor ignores pragmas.
    if port == 'nes':
        code = ('#ifdef MACO_NES_MMC3\n#pragma code-name(push, "GAMECODE")\n'
                '#pragma rodata-name(push, "GAMEDATA")\n#endif\n' +
                code + '\n#ifdef MACO_NES_MMC3\n#pragma code-name(pop)\n#endif\n')
    code += '\n#define MACO_USE_AUDIO 1\n'
    code += '#include "maco_core.c"\n'
    code += '#include "' + ('plat_gbdk.c' if gb_family else 'plat_nes.c') + '"\n'
    if port == 'nes':
        code += '#ifdef MACO_NES_MMC3\n#pragma rodata-name(pop)\n#endif\n'
    output.write_text(code, encoding='ascii')
