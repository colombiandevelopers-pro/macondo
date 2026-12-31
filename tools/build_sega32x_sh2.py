# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Build a native Sega 32X Dual Hitachi SH-2 @ 23 MHz Mode 7 ROM (.32x).

Uses full 256-color 8bpp packed-pixel linear framebuffer at 0x24000200,
hardware double-buffering (FSWAP), and Master+Slave SH-2 parallel scanline
Mode 7 rendering. Only invoked when a game contains Mode 7 assets (>16x16).
"""
import math
import os
import struct
import subprocess
from collections import Counter
from pathlib import Path
from make_native_8bit_assets import resolve, read_pixels, ASSET_SPRITE, ASSET_SOUND, ASSET_MUSIC, parse_tones, c_array
from make_genesis_mode7_assets import FONT_8X8


def _to_bgr555(rgb):
    r = (rgb[0] >> 3) & 31
    g = (rgb[1] >> 3) & 31
    b = (rgb[2] >> 3) & 31
    return (b << 10) | (g << 5) | r


def _dist555(a, b):
    ar, ag, ab = a & 31, (a >> 5) & 31, (a >> 10) & 31
    br, bg, bb = b & 31, (b >> 5) & 31, (b >> 10) & 31
    return (ar - br) ** 2 + (ag - bg) ** 2 + (ab - bb) ** 2


def _resize_nn(img, out_w, out_h):
    ih = len(img)
    iw = len(img[0]) if ih else 0
    if iw == out_w and ih == out_h:
        return img
    return [
        [img[(y * ih) // out_h][(x * iw) // out_w] for x in range(out_w)]
        for y in range(out_h)
    ]


def _pick_subpalette(images, count, fallback):
    counts = Counter()
    for img in images:
        for row in img:
            for p in row:
                if p is not None:
                    counts[_to_bgr555(p)] += 1
    ranked = [c for c, _ in counts.most_common()]
    chosen = ranked[:min(count // 2, len(ranked))]
    rem = [c for c in ranked if c not in chosen]
    while len(chosen) < count and rem:
        best = max(rem, key=lambda c: min(_dist555(c, s) for s in chosen) * (1.0 + math.log1p(counts[c])))
        chosen.append(best)
        rem.remove(best)
    while len(chosen) < count:
        chosen.append(fallback)
    return chosen


def _quantize(img, subpal, base_idx, transparent_zero=False):
    cache = {}
    out = []
    for row in img:
        for p in row:
            if p is None:
                out.append(0 if transparent_zero else base_idx)
                continue
            col = _to_bgr555(p)
            idx = cache.get(col)
            if idx is None:
                bi = 0
                bd = 999999
                for i, pc in enumerate(subpal):
                    d = _dist555(col, pc)
                    if d < bd:
                        bd = d
                        bi = i
                        if d == 0:
                            break
                idx = base_idx + bi
                cache[col] = idx
            out.append(idx)
    return out


def _resize_box(img, out_w, out_h):
    ih = len(img)
    iw = len(img[0]) if ih else 0
    if iw == out_w and ih == out_h:
        return img
    if iw < out_w or ih < out_h:
        return _resize_nn(img, out_w, out_h)
    out = []
    for y in range(out_h):
        y0 = (y * ih) // out_h
        y1 = max(y0 + 1, ((y + 1) * ih) // out_h)
        row = []
        for x in range(out_w):
            x0 = (x * iw) // out_w
            x1 = max(x0 + 1, ((x + 1) * iw) // out_w)
            cnt = Counter()
            for sy in range(y0, y1):
                srow = img[sy]
                for sx in range(x0, x1):
                    p = srow[sx]
                    if p is not None:
                        cnt[p] += 1
            row.append(cnt.most_common(1)[0][0] if cnt else None)
        out.append(row)
    return out


def build_mars_assets_h(program_assets, source):
    sprites = []
    audio = {}
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind == ASSET_SPRITE:
            sprites.append((ident, read_pixels(path)))
        elif kind in (ASSET_SOUND, ASSET_MUSIC) and path.suffix.lower() == '.m8t':
            audio.setdefault(kind, (ident, parse_tones(path, 'genesis')))

    floor_id, floor_img = None, None
    sky_id, sky_img = None, None
    for ident, img in sprites:
        h, w = len(img), len(img[0]) if img else 0
        if floor_img is None and w >= 128 and h >= 128 and w == h:
            floor_id, floor_img = ident, img
        elif sky_img is None and w >= 256 and h <= 128 and w > h * 2:
            sky_id, sky_img = ident, img
    if floor_img is None:
        floor_id, floor_img = sprites[0]

    floor_orig_w = len(floor_img[0])
    floor_256 = _resize_box(floor_img, 256, 256)
    world_shift = 2 if floor_orig_w >= 1024 else (1 if floor_orig_w >= 512 else 0)
    sky_320 = _resize_box(sky_img, 320, 88) if sky_img else [[(132, 196, 255)] * 320 for _ in range(88)]

    spr_entries = []
    for ident, img in sprites:
        if ident in (floor_id, sky_id):
            continue
        h, w = len(img), len(img[0]) if img else 0
        if w > 320 or h > 160:
            scale = min(320.0 / w, 160.0 / h)
            img = _resize_nn(img, max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        spr_entries.append((ident, img))

    # Build rich 256-color palette: 0=black/trans, 1..63=floor, 64..127=sky, 128..254=sprites, 255=white HUD.
    pal = [0x0000] * 256
    f_sub = _pick_subpalette([floor_256], 63, _to_bgr555((30, 152, 52)))
    s_sub = _pick_subpalette([sky_320], 64, _to_bgr555((132, 196, 255)))
    sp_sub = _pick_subpalette([e[1] for e in spr_entries], 127, 0x0000)
    for i, c in enumerate(f_sub):
        pal[1 + i] = c
    for i, c in enumerate(s_sub):
        pal[64 + i] = c
    for i, c in enumerate(sp_sub):
        pal[128 + i] = c
    pal[255] = 0x7FFF

    floor_bytes = _quantize(floor_256, f_sub, 1, transparent_zero=False)
    sky_bytes = _quantize(sky_320, s_sub, 64, transparent_zero=False)

    spr_slot = [255] * 256
    spr_w, spr_h, spr_off = [], [], []
    spr_data = []
    max_id = 0
    for slot_i, (ident, img) in enumerate(spr_entries):
        if ident < 256:
            spr_slot[ident] = slot_i
            max_id = max(max_id, ident)
        spr_off.append(len(spr_data))
        spr_h.append(len(img))
        spr_w.append(len(img[0]))
        spr_data.extend(_quantize(img, sp_sub, 128, transparent_zero=True))

    font_bytes = []
    for code in range(32, 96):
        font_bytes.extend(FONT_8X8.get(chr(code), FONT_8X8['?']))

    def _audio(kind):
        entry = audio.get(kind)
        if not entry:
            return 0, [0], [1]
        ident, events = entry
        periods, frames = [], []
        for hz, ms in events:
            per = max(1, min(1023, int(round(3579545.0 / (32.0 * hz))))) if hz > 0 else 0
            fr = max(1, min(255, int(round(ms * 60.0 / 1000.0))))
            periods.append(per)
            frames.append(fr)
        return ident, periods, frames

    mus_id, mus_p, mus_f = _audio(ASSET_MUSIC)
    sfx_id, sfx_p, sfx_f = _audio(ASSET_SOUND)

    lines = [
        '/* Generated Sega 32X 256-color Mode 7 assets for Dual SH-2. */',
        '#pragma once',
        '#include <stdint.h>',
        f'#define MARS_SPR_ID_MAX {max_id}',
        f'#define MARS_M7_WORLD_SHIFT {world_shift}',
        f'#define MARS_MUSIC_ID {mus_id}',
        f'#define MARS_MUSIC_LEN {len(mus_p)}',
        f'#define MARS_SFX_ID {sfx_id}',
        f'#define MARS_SFX_LEN {len(sfx_p)}',
    ]
    lines += c_array('uint16_t', 'mars_palette', pal, '0x{:04x}')
    lines += c_array('uint8_t', 'mars_m7_floor', floor_bytes, '{}')
    lines += c_array('uint8_t', 'mars_sky', sky_bytes, '{}')
    lines += c_array('uint8_t', 'mars_font', font_bytes, '0x{:02x}')
    lines += c_array('uint8_t', 'mars_spr_data', spr_data if spr_data else [0], '{}')
    lines += c_array('uint8_t', 'mars_spr_slot', spr_slot[:max_id + 1], '{}')
    lines += c_array('uint16_t', 'mars_spr_w', spr_w if spr_w else [1], '{}')
    lines += c_array('uint16_t', 'mars_spr_h', spr_h if spr_h else [1], '{}')
    lines += c_array('uint32_t', 'mars_spr_off', spr_off if spr_off else [0], '{}')
    lines += c_array('uint16_t', 'mars_music_period', mus_p, '{}')
    lines += c_array('uint8_t', 'mars_music_frames', mus_f, '{}')
    lines += c_array('uint16_t', 'mars_sfx_period', sfx_p, '{}')
    lines += c_array('uint8_t', 'mars_sfx_frames', sfx_f, '{}')
    return '\n'.join(lines) + '\n'


def build_sega32x_sh2_rom(output_32x: Path, build_dir: Path, source_path: Path,
                          pcode_bytes: bytes, config) -> Path:
    from native_aot import generate, feature_defines, PORT_IDS
    from build_phase1_ports import _naken_assemble, _mingw_env

    root = Path(__file__).resolve().parent.parent
    sh2_dir = root / 'src/ports/sega32x'
    native_dir = root / 'src/ports/native'
    common_dir = root / 'src/ports/common'

    sh2_cc = config.tool('sh2eb_gcc', 'sh2eb-elf-gcc', 'SH-2 big-endian GCC')
    sh2_cc = Path(sh2_cc)
    default_objcopy = str(sh2_cc.with_name('sh2eb-elf-objcopy' + ('.exe' if os.name == 'nt' else '')))
    sh2_objcopy = Path(config.tool('sh2eb_objcopy', default_objcopy, 'SH-2 big-endian objcopy'))
    if not sh2_cc.is_file():
        raise ValueError(f'Missing sh2eb-elf-gcc (set sh2eb_gcc in maco.config): {sh2_cc}')

    genesis_pcode = bytearray(pcode_bytes)
    genesis_pcode[6] = PORT_IDS['genesis']
    code, program, translator = generate(
        bytes(genesis_pcode), 'genesis',
        {'text', 'tilemap', 'background', 'audio', 'fade', 'random', 'strings', 'script_map'},
        32, max_array_cells=1024)

    (build_dir / 'game.c').write_text(code, encoding='ascii')
    (build_dir / 'maco_config.h').write_text(
        '#pragma once\n#define MACO_MAX_ENTITIES 32\n#define MACO_VIEW_W 320\n'
        '#define MACO_VIEW_H 224\n#define MACO_CAM_Y 16\n#define MACONDO_LOW_RESOURCE 1\n'
        f'#define MACONDO_ARRAY_CELLS {translator.array_cells}\n#define MACO_USE_STRINGS 1\n'
        '#define MACO_SCRIPT_MAP 0\n'
        '#define MACO_HAS_HW_VIDEO_MODE 1\n'
        '#define MACO_HAS_HW_LAYER_SCROLL 1\n'
        '#define MACO_HAS_HW_LAYER_AFFINE 1\n'
        '#define MACO_HAS_HW_SPRITE_EX 1\n'
        '#define MACO_HAS_HW_HDMA_EFFECT 1\n'
        '#define MACO_HAS_HW_BLEND 1\n'
        '#define MACO_HAS_HW_WINDOW 1\n'
        '#define MACO_HAS_HW_AUDIO_PAN 1\n'
        '#define maco_set_video_mode maco_32x_set_video_mode\n'
        '#define maco_set_layer_scroll maco_32x_set_layer_scroll\n'
        '#define maco_set_layer_affine maco_32x_set_layer_affine\n'
        '#define maco_draw_sprite_ex maco_32x_draw_sprite_ex\n'
        '#define maco_set_hdma_effect maco_32x_set_hdma_effect\n'
        '#define maco_set_blend maco_32x_set_blend\n'
        '#define maco_set_window maco_32x_set_window\n'
        '#define maco_set_audio_pan maco_32x_set_audio_pan\n'
        + feature_defines(translator), encoding='ascii')
    (build_dir / 'mars_assets.h').write_text(
        build_mars_assets_h(program.assets, source_path), encoding='ascii')

    env = _mingw_env()
    env['PATH'] = str(sh2_cc.parent) + __import__('os').pathsep + env.get('PATH', '')

    cflags = [
        '-m2', '-mb', '-O3', '-std=gnu99', '-ffreestanding', '-fno-builtin',
        '-ffunction-sections', '-fdata-sections',
        '-DMACONDO_NATIVE_AOT', '-DMACONDO_32X_SH2',
        '-I' + str(build_dir),
        '-I' + str(native_dir),
        '-I' + str(common_dir / 'freestanding'),
    ]
    sources = [
        build_dir / 'game.c',
        native_dir / 'maco_core.c',
        sh2_dir / 'mars_backend.c',
        common_dir / 'freestanding' / 'memory.c',
    ]
    objs = []
    for i, src in enumerate(sources):
        obj = build_dir / f'sh2_{i}.o'
        r = subprocess.run([str(sh2_cc), *cflags, '-c', str(src), '-o', str(obj)],
                           cwd=build_dir, env=env, capture_output=True, text=True)
        if r.returncode:
            raise ValueError(f'32X SH-2 compile failed ({src.name}):\n{r.stderr}\n{r.stdout}')
        objs.append(obj)

    crt_o = build_dir / 'sh2_crt0.o'
    r = subprocess.run([str(sh2_cc), '-m2', '-mb', '-c', str(sh2_dir / 'sh2_crt0.S'), '-o', str(crt_o)],
                       cwd=build_dir, env=env, capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f'32X SH-2 crt0 failed:\n{r.stderr}\n{r.stdout}')

    asm_o = build_dir / 'mars_m7_asm.o'
    r = subprocess.run([str(sh2_cc), '-m2', '-mb', '-c', str(sh2_dir / 'mars_m7_asm.S'), '-o', str(asm_o)],
                       cwd=build_dir, env=env, capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f'32X SH-2 asm failed:\n{r.stderr}\n{r.stdout}')

    elf = build_dir / 'mars_sh2.elf'
    r = subprocess.run([
        str(sh2_cc), '-m2', '-mb', '-nostdlib',
        '-Wl,--gc-sections,-T' + str(sh2_dir / 'sh2_boot.ld'),
        '-o', str(elf), str(crt_o), str(asm_o), *map(str, objs), '-lgcc',
    ], cwd=build_dir, env=env, capture_output=True, text=True)
    if r.returncode:
        raise ValueError(f'32X SH-2 link failed:\n{r.stderr}\n{r.stdout}')

    sh2_bin = build_dir / 'mars_sh2.bin'
    subprocess.run([str(sh2_objcopy), '-O', 'binary', str(elf), str(sh2_bin)],
                   cwd=build_dir, env=env, check=True)
    sh2_bytes = sh2_bin.read_bytes()

    md_hdr = _naken_assemble(sh2_dir / 'md_boot_32x.asm', build_dir, config=config)
    total_raw = 0x20000 + len(sh2_bytes)
    rom_size = max(512 * 1024, 1 << max(0, (total_raw - 1).bit_length()))
    if rom_size > 4 * 1024 * 1024:
        raise ValueError(f'Sega 32X SH-2 ROM exceeds 4 MiB ({total_raw:,} B)')
    rom = bytearray(b'\xFF' * rom_size)
    rom[:len(md_hdr)] = md_hdr
    rom[0x20000:0x20000 + len(sh2_bytes)] = sh2_bytes
    struct.pack_into('>II', rom, 0x1A0, 0x00000000, rom_size - 1)
    csum = sum(struct.unpack_from('>H', rom, i)[0] for i in range(0x200, rom_size, 2)) & 0xFFFF
    struct.pack_into('>H', rom, 0x18E, csum)
    output_32x.parent.mkdir(parents=True, exist_ok=True)
    output_32x.write_bytes(bytes(rom))
    print(f'Created native Sega 32X Dual SH-2 ROM: {output_32x} ({len(sh2_bytes):,} B SH-2 / {rom_size:,} B ROM)')
    return output_32x
