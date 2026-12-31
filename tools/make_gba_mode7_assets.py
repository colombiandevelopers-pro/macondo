# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Build native GBA Mode 4 (240x160 8bpp) fast Mode 7 assets with 4 ROM mipmaps."""
import math
from collections import Counter
from make_native_8bit_assets import (
    resolve, read_pixels, ASSET_SPRITE, ASSET_SOUND, ASSET_MUSIC, parse_tones, c_array
)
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


def has_gba_mode7_assets(program_assets, source):
    for _ident, kind, rel in program_assets:
        if kind != ASSET_SPRITE:
            continue
        path = resolve(source, rel)
        if not path.is_file() or path.suffix.lower() not in ('.bmp', '.png'):
            continue
        try:
            img = read_pixels(path)
        except Exception:
            continue
        h, w = len(img), len(img[0]) if img else 0
        if w >= 128 and h >= 128 and w == h:
            return True
    return False


def build_gba_mode7_assets_h(program_assets, source):
    sprites = []
    audio = {}
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind == ASSET_SPRITE:
            sprites.append((ident, read_pixels(path)))
        elif kind in (ASSET_SOUND, ASSET_MUSIC) and path.suffix.lower() == '.m8t':
            audio.setdefault(kind, (ident, parse_tones(path, 'gba')))

    floor_id, floor_img = None, None
    sky_id, sky_img = None, None
    for ident, img in sprites:
        h, w = len(img), len(img[0]) if img else 0
        if floor_img is None and w >= 128 and h >= 128 and w == h:
            floor_id, floor_img = ident, img
        elif sky_img is None and w >= 200 and h <= 128 and w > h * 2:
            sky_id, sky_img = ident, img
    if floor_img is None:
        floor_id, floor_img = sprites[0]

    floor_orig_w = len(floor_img[0])
    floor_256 = _resize_box(floor_img, 256, 256)
    floor_128 = _resize_box(floor_256, 128, 128)
    floor_64 = _resize_box(floor_128, 64, 64)
    floor_32 = _resize_box(floor_64, 32, 32)
    sky_240 = _resize_box(sky_img, 240, 56) if sky_img else [[(132, 196, 255)] * 240 for _ in range(56)]

    spr_entries = []
    for ident, img in sprites:
        if ident in (floor_id, sky_id):
            continue
        h, w = len(img), len(img[0]) if img else 0
        if w > 128 or h > 128:
            scale = min(128.0 / w, 128.0 / h)
            img = _resize_nn(img, max(1, int(round(w * scale))), max(1, int(round(h * scale))))
        spr_entries.append((ident, img))

    pal = [0x0000] * 256
    f_sub = _pick_subpalette([floor_256], 63, _to_bgr555((30, 152, 52)))
    s_sub = _pick_subpalette([sky_240], 64, _to_bgr555((132, 196, 255)))
    sp_sub = _pick_subpalette([e[1] for e in spr_entries], 127, 0x0000)
    for i, c in enumerate(f_sub):
        pal[1 + i] = c
    for i, c in enumerate(s_sub):
        pal[64 + i] = c
    for i, c in enumerate(sp_sub):
        pal[128 + i] = c
    pal[255] = 0x7FFF

    f0_bytes = _quantize(floor_256, f_sub, 1, transparent_zero=False)
    f1_bytes = _quantize(floor_128, f_sub, 1, transparent_zero=False)
    f2_bytes = _quantize(floor_64, f_sub, 1, transparent_zero=False)
    f3_bytes = _quantize(floor_32, f_sub, 1, transparent_zero=False)
    sky_bytes = _quantize(sky_240, s_sub, 64, transparent_zero=False)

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
            per = max(1, min(2047, int(round(2048.0 - 131072.0 / hz)))) if hz > 0 else 0
            fr = max(1, min(255, int(round(ms * 60.0 / 1000.0))))
            periods.append(per)
            frames.append(fr)
        return ident, periods, frames

    mus_id, mus_p, mus_f = _audio(ASSET_MUSIC)
    sfx_id, sfx_p, sfx_f = _audio(ASSET_SOUND)
    world_shift = 2 if floor_orig_w >= 1024 else (1 if floor_orig_w >= 512 else 0)

    lines = [
        '/* Generated GBA Mode 4 (240x160 8bpp) fast Mode 7 assets with 4 ROM mipmaps. */',
        '#pragma once',
        '#include <stdint.h>',
        f'#define GBA_M7_SPR_ID_MAX {max_id}',
        f'#define GBA_M7_WORLD_SHIFT {world_shift}',
        f'#define GBA_M7_MUSIC_ID {mus_id}',
        f'#define GBA_M7_MUSIC_LEN {len(mus_p)}',
        f'#define GBA_M7_SFX_ID {sfx_id}',
        f'#define GBA_M7_SFX_LEN {len(sfx_p)}',
    ]
    lines += c_array('uint16_t', 'gba_m7_palette', pal, '0x{:04x}')
    lines += c_array('uint8_t', 'gba_m7_floor0', f0_bytes, '{}')
    lines += c_array('uint8_t', 'gba_m7_floor1', f1_bytes, '{}')
    lines += c_array('uint8_t', 'gba_m7_floor2', f2_bytes, '{}')
    lines += c_array('uint8_t', 'gba_m7_floor3', f3_bytes, '{}')
    lines += c_array('uint8_t', 'gba_m7_sky', sky_bytes, '{}')
    lines += c_array('uint8_t', 'gba_m7_font', font_bytes, '0x{:02x}')
    lines += c_array('uint8_t', 'gba_m7_spr_data', spr_data if spr_data else [0], '{}')
    lines += c_array('uint8_t', 'gba_m7_spr_slot', spr_slot[:max_id + 1], '{}')
    lines += c_array('uint16_t', 'gba_m7_spr_w', spr_w if spr_w else [1], '{}')
    lines += c_array('uint16_t', 'gba_m7_spr_h', spr_h if spr_h else [1], '{}')
    lines += c_array('uint32_t', 'gba_m7_spr_off', spr_off if spr_off else [0], '{}')
    lines += c_array('uint16_t', 'gba_m7_music_period', mus_p, '{}')
    lines += c_array('uint8_t', 'gba_m7_music_frames', mus_f, '{}')
    lines += c_array('uint16_t', 'gba_m7_sfx_period', sfx_p, '{}')
    lines += c_array('uint8_t', 'gba_m7_sfx_frames', sfx_f, '{}')
    return '\n'.join(lines) + '\n'
