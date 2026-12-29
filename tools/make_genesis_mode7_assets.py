# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Pack Mode 7 textures, scrolling sky, and VDP sprites for Sega Genesis (SGDK).

Invoked by tools/build_native_genesis.py only when a Genesis game contains
Mode 7 / oversized sprite assets (>16x16). Existing 16x16 Genesis games keep
their exact untouched path in tools/make_native_8bit_assets.py.
"""
from collections import Counter
from make_native_8bit_assets import resolve, read_pixels, ASSET_SPRITE, ASSET_SOUND, ASSET_MUSIC, parse_tones, c_array


FONT_8X8 = {
    ' ': (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
    '!': (0x18, 0x18, 0x18, 0x18, 0x18, 0x00, 0x18, 0x00),
    '"': (0x66, 0x66, 0x24, 0x00, 0x00, 0x00, 0x00, 0x00),
    '#': (0x6C, 0xFE, 0x6C, 0x6C, 0xFE, 0x6C, 0x00, 0x00),
    '$': (0x18, 0x7E, 0xC0, 0x7C, 0x06, 0xFC, 0x18, 0x00),
    '%': (0xC6, 0xCC, 0x18, 0x30, 0x66, 0xC6, 0x00, 0x00),
    '&': (0x38, 0x6C, 0x38, 0x76, 0xDC, 0xCC, 0x76, 0x00),
    "'": (0x18, 0x18, 0x30, 0x00, 0x00, 0x00, 0x00, 0x00),
    '(': (0x0C, 0x18, 0x30, 0x30, 0x30, 0x18, 0x0C, 0x00),
    ')': (0x30, 0x18, 0x0C, 0x0C, 0x0C, 0x18, 0x30, 0x00),
    '*': (0x00, 0x66, 0x3C, 0xFF, 0x3C, 0x66, 0x00, 0x00),
    '+': (0x00, 0x18, 0x18, 0x7E, 0x18, 0x18, 0x00, 0x00),
    ',': (0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x30, 0x00),
    '-': (0x00, 0x00, 0x00, 0x7E, 0x00, 0x00, 0x00, 0x00),
    '.': (0x00, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x00),
    '/': (0x06, 0x0C, 0x18, 0x30, 0x60, 0xC0, 0x00, 0x00),
    '0': (0x3C, 0x66, 0x6E, 0x76, 0x66, 0x66, 0x3C, 0x00),
    '1': (0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00),
    '2': (0x3C, 0x66, 0x06, 0x1C, 0x30, 0x60, 0x7E, 0x00),
    '3': (0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00),
    '4': (0x0C, 0x1C, 0x3C, 0x6C, 0x7E, 0x0C, 0x0C, 0x00),
    '5': (0x7E, 0x60, 0x7C, 0x06, 0x06, 0x66, 0x3C, 0x00),
    '6': (0x1C, 0x30, 0x60, 0x7C, 0x66, 0x66, 0x3C, 0x00),
    '7': (0x7E, 0x06, 0x0C, 0x18, 0x30, 0x30, 0x30, 0x00),
    '8': (0x3C, 0x66, 0x66, 0x3C, 0x66, 0x66, 0x3C, 0x00),
    '9': (0x3C, 0x66, 0x66, 0x3E, 0x06, 0x0C, 0x38, 0x00),
    ':': (0x00, 0x18, 0x18, 0x00, 0x18, 0x18, 0x00, 0x00),
    ';': (0x00, 0x18, 0x18, 0x00, 0x18, 0x18, 0x30, 0x00),
    '<': (0x0C, 0x18, 0x30, 0x60, 0x30, 0x18, 0x0C, 0x00),
    '=': (0x00, 0x00, 0x7E, 0x00, 0x7E, 0x00, 0x00, 0x00),
    '>': (0x30, 0x18, 0x0C, 0x06, 0x0C, 0x18, 0x30, 0x00),
    '?': (0x3C, 0x66, 0x06, 0x0C, 0x18, 0x00, 0x18, 0x00),
    '@': (0x3C, 0x66, 0x6E, 0x6E, 0x60, 0x62, 0x3C, 0x00),
    'A': (0x18, 0x3C, 0x66, 0x66, 0x7E, 0x66, 0x66, 0x00),
    'B': (0x7C, 0x66, 0x66, 0x7C, 0x66, 0x66, 0x7C, 0x00),
    'C': (0x3C, 0x66, 0x60, 0x60, 0x60, 0x66, 0x3C, 0x00),
    'D': (0x78, 0x6C, 0x66, 0x66, 0x66, 0x6C, 0x78, 0x00),
    'E': (0x7E, 0x60, 0x60, 0x7C, 0x60, 0x60, 0x7E, 0x00),
    'F': (0x7E, 0x60, 0x60, 0x7C, 0x60, 0x60, 0x60, 0x00),
    'G': (0x3C, 0x66, 0x60, 0x6E, 0x66, 0x66, 0x3E, 0x00),
    'H': (0x66, 0x66, 0x66, 0x7E, 0x66, 0x66, 0x66, 0x00),
    'I': (0x3C, 0x18, 0x18, 0x18, 0x18, 0x18, 0x3C, 0x00),
    'J': (0x06, 0x06, 0x06, 0x06, 0x66, 0x66, 0x3C, 0x00),
    'K': (0x66, 0x6C, 0x78, 0x70, 0x78, 0x6C, 0x66, 0x00),
    'L': (0x60, 0x60, 0x60, 0x60, 0x60, 0x60, 0x7E, 0x00),
    'M': (0x63, 0x77, 0x7F, 0x6B, 0x63, 0x63, 0x63, 0x00),
    'N': (0x66, 0x76, 0x7E, 0x7E, 0x6E, 0x66, 0x66, 0x00),
    'O': (0x3C, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x00),
    'P': (0x7C, 0x66, 0x66, 0x7C, 0x60, 0x60, 0x60, 0x00),
    'Q': (0x3C, 0x66, 0x66, 0x66, 0x6A, 0x6C, 0x36, 0x00),
    'R': (0x7C, 0x66, 0x66, 0x7C, 0x6C, 0x66, 0x66, 0x00),
    'S': (0x3C, 0x66, 0x60, 0x3C, 0x06, 0x66, 0x3C, 0x00),
    'T': (0x7E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00),
    'U': (0x66, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x00),
    'V': (0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x18, 0x00),
    'W': (0x63, 0x63, 0x63, 0x6B, 0x7F, 0x77, 0x63, 0x00),
    'X': (0x66, 0x66, 0x3C, 0x18, 0x3C, 0x66, 0x66, 0x00),
    'Y': (0x66, 0x66, 0x66, 0x3C, 0x18, 0x18, 0x18, 0x00),
    'Z': (0x7E, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x7E, 0x00),
    '[': (0x3C, 0x30, 0x30, 0x30, 0x30, 0x30, 0x3C, 0x00),
    '\\': (0xC0, 0x60, 0x30, 0x18, 0x0C, 0x06, 0x00, 0x00),
    ']': (0x3C, 0x0C, 0x0C, 0x0C, 0x0C, 0x0C, 0x3C, 0x00),
    '^': (0x18, 0x3C, 0x66, 0x00, 0x00, 0x00, 0x00, 0x00),
    '_': (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x7E, 0x00),
}


def _to_md_color(rgb):
    """Quantize (r,g,b) 8-bit tuple to Sega Genesis 9-bit BGR word (0x0BBB_GGG_RRR)."""
    r = (rgb[0] >> 5) & 7
    g = (rgb[1] >> 5) & 7
    b = (rgb[2] >> 5) & 7
    return (b << 9) | (g << 5) | (r << 1)


def _resize_nn(img, out_w, out_h):
    ih = len(img)
    iw = len(img[0]) if ih else 0
    if iw == out_w and ih == out_h:
        return img
    return [
        [img[(y * ih) // out_h][(x * iw) // out_w] for x in range(out_w)]
        for y in range(out_h)
    ]


def _resize_mode(img, out_w, out_h):
    """Downsample using majority/mode color per box so crisp lines & curbs stay intact."""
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
            counts = Counter()
            for sy in range(y0, y1):
                srow = img[sy]
                for sx in range(x0, x1):
                    p = srow[sx]
                    if p is not None:
                        counts[p] += 1
            row.append(counts.most_common(1)[0][0] if counts else None)
        out.append(row)
    return out


def _md_color_dist(a, b):
    """Luminance-weighted 9-bit BGR distance (cleaner greens, browns, yellows & sky blues)."""
    ar, ag, ab = (a >> 1) & 7, (a >> 5) & 7, (a >> 9) & 7
    br, bg, bb = (b >> 1) & 7, (b >> 5) & 7, (b >> 9) & 7
    return 2 * (ar - br) ** 2 + 4 * (ag - bg) ** 2 + (ab - bb) ** 2


def _build_palette(images, bg_color, max_colors=15):
    """Build a 16-entry Genesis palette (index 0 = bg_color/transparent).
    Balances dominant background colors with perceptually distinct accents (e.g. yellow sun, red curbs)."""
    counts = Counter()
    for img in images:
        for row in img:
            for p in row:
                if p is not None:
                    counts[_to_md_color(p)] += 1
    chosen = [bg_color]
    candidates = [col for col, _ in counts.most_common() if col != bg_color]
    # First pick top 8 most frequent colors, then fill remaining 7 by farthest-distance * log(count).
    import math
    for col in candidates[:8]:
        if col not in chosen and len(chosen) < 16:
            chosen.append(col)
    remaining = [c for c in candidates if c not in chosen]
    while len(chosen) < 16 and remaining:
        best_c = max(
            remaining,
            key=lambda c: min(_md_color_dist(c, s) for s in chosen) * (1.0 + math.log1p(counts[c])),
        )
        chosen.append(best_c)
        remaining.remove(best_c)
    while len(chosen) < 16:
        chosen.append(0x0000)
    return chosen


def _nearest_idx(col, pal, start=1):
    best_i = start
    best_d = 999999
    for i in range(start, len(pal)):
        d = _md_color_dist(col, pal[i])
        if d < best_d:
            best_d = d
            best_i = i
            if d == 0:
                break
    return best_i


def _quantize_image(img, pal, transparent_zero=True):
    start = 1 if transparent_zero else 0
    cache = {}
    out = []
    for row in img:
        qrow = []
        for p in row:
            if p is None:
                qrow.append(0)
            else:
                mc = _to_md_color(p)
                idx = cache.get(mc)
                if idx is None:
                    idx = _nearest_idx(mc, pal, start=start)
                    cache[mc] = idx
                qrow.append(idx)
        out.append(qrow)
    return out


def _pack_tile_4bpp(qimg, tx, ty):
    """Pack an 8x8 tile into 8 big-endian u32 words (Genesis VDP 4bpp format)."""
    words = []
    for r in range(8):
        w = 0
        for c in range(8):
            px = qimg[ty + r][tx + c] & 0xF
            w = (w << 4) | px
        words.append(w)
    return words


def _pack_font_tiles():
    """Pack 8x8 HUD font with 1px white foreground (idx 1) and 1px black drop shadow (idx 2)."""
    words = []
    for code in range(32, 96):
        ch = chr(code)
        rows = FONT_8X8.get(ch, FONT_8X8['?'])
        for r in range(8):
            fg = rows[r]
            prev = rows[r - 1] if r > 0 else 0
            # Shadow right of fg, below fg, and diagonal down-right.
            sh = ((fg >> 1) | prev | (prev >> 1)) & (~fg & 0xFF)
            w = 0
            for b in range(8):
                mask = 0x80 >> b
                if fg & mask:
                    px = 1
                elif sh & mask:
                    px = 2
                else:
                    px = 0
                w = (w << 4) | px
            words.append(w)
    return words


def has_mode7_assets(program_assets, source):
    for _, kind, rel in program_assets:
        if kind != ASSET_SPRITE:
            continue
        path = resolve(source, rel)
        img = read_pixels(path)
        if len(img) > 16 or (img and len(img[0]) > 16):
            return True
    return False


def _pack_stamps_16x16_4bpp(qimg):
    """Pack a 256x256 indexed image into 256 Mega-CD ASIC 16x16 4bpp stamps (32,768 B).
    Each stamp is 4 Genesis 8x8 tiles in column-major order: TL, BL, TR, BR."""
    out = bytearray()
    for sy in range(16):
        for sx in range(16):
            ox, oy = sx * 16, sy * 16
            for tx in (0, 8):
                for ty in (0, 8):
                    for r in range(8):
                        w = 0
                        for c in range(8):
                            px = qimg[oy + ty + r][ox + tx + c] & 0xF
                            w = (w << 4) | px
                        out.extend(w.to_bytes(4, 'big'))
    return bytes(out)


def build_mode7_assets(program_assets, source, segacd_asic=False):
    """Generate inc/maco_assets.h for Sega Genesis (or Mega-CD ASIC) Mode 7.
    When segacd_asic=True, returns (header_text, stamps_blob)."""
    sprites = []
    audio = {}
    for ident, kind, rel in program_assets:
        path = resolve(source, rel)
        if kind == ASSET_SPRITE:
            sprites.append((ident, read_pixels(path)))
        elif kind in (ASSET_SOUND, ASSET_MUSIC):
            if path.suffix.lower() == '.m8t':
                audio.setdefault(kind, (ident, parse_tones(path, 'genesis')))

    # Identify Mode 7 floor (largest square >=128) and sky (wide strip height<=128).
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

    # Downsample floor to 256x256 using majority-vote box filter to preserve curbs & lines.
    floor_256 = _resize_mode(floor_img, 256, 256)
    grass_col = _to_md_color((30, 152, 52))
    floor_pal = _build_palette([floor_256], grass_col)
    floor_q = _quantize_image(floor_256, floor_pal, transparent_zero=False)
    # Pre-double each 4-bit palette index into 0xCC so 68k ASM writes 2 chunky pixels per move.b.
    floor_bytes = [0] if segacd_asic else [((p & 0x0F) << 4) | (p & 0x0F) for row in floor_q for p in row]
    stamps_blob = _pack_stamps_16x16_4bpp(floor_q) if segacd_asic else b''

    # Pack sky into deduplicated 4bpp tiles.
    # Use native 512x88 (64x11 tiles) when the source is wide enough so BG_B wraps
    # seamlessly around all 64 columns without squishing the sun/clouds.
    if sky_img is not None:
        sw = len(sky_img[0]) if sky_img else 0
        sky_w = 512 if (not segacd_asic and sw >= 400) else 320
        sky_320 = _resize_mode(sky_img, sky_w, 88)
    else:
        sky_w = 320
        sky_320 = [[(132, 196, 255) for _ in range(320)] for _ in range(88)]
    sky_tw = sky_w // 8
    # Index 0 is always transparent on Genesis VDP planes (shows PAL0[0] backdrop),
    # so keep sky_pal[0] unused (sentinel) and place all 15 opaque sky colors in 1..15.
    sky_pal = _build_palette([sky_320], -1)
    sky_pal[0] = _to_md_color((132, 196, 255))
    sky_q = _quantize_image(sky_320, sky_pal, transparent_zero=True)
    sky_tile_map = {}
    sky_tile_words = []
    sky_map = []
    for ty in range(11):
        for tx in range(sky_tw):
            tw = tuple(_pack_tile_4bpp(sky_q, tx * 8, ty * 8))
            idx = sky_tile_map.get(tw)
            if idx is None:
                idx = len(sky_tile_map)
                sky_tile_map[tw] = idx
                sky_tile_words.extend(tw)
            sky_map.append(idx)

    # Pack non-background sprites (column-major order for Genesis SAT!) with PAL1.
    spr_entries = []
    for ident, img in sprites:
        if ident in (floor_id, sky_id):
            continue
        h, w = len(img), len(img[0]) if img else 0
        # Skip full-width thin HUD bar banners (e.g. 320x28): shrinking to 32x8 creates
        # an opaque box over BG_A text ("POS 4TH") on Genesis.
        if w >= 280 and h <= 36:
            continue
        # Fit Genesis SAT sprite sizes cleanly while preserving VRAM budget.
        if w > 64 or h > 64:
            tw = 32 if w >= h else max(8, ((w * 32 // h) + 7) & ~7)
            th = 32 if h >= w else max(8, ((h * 32 // w) + 7) & ~7)
            tw = min(32, max(8, tw))
            th = min(32, max(8, th))
            simg = _resize_mode(img, tw, th)
        elif w > 32 or h > 32:
            simg = _resize_mode(img, 32, 32)
        else:
            # Keep small indicators (e.g. 9x9 minimap dots) compact at 8x8 (1x1 tile).
            tw = 8 if w <= 12 else min(32, max(8, (w + 7) & ~7))
            th = 8 if h <= 12 else min(32, max(8, (h + 7) & ~7))
            simg = _resize_mode(img, tw, th)
        spr_entries.append((ident, simg))

    # Pass -1 sentinel so opaque black outlines (0x0000) are preserved inside 1..15
    # instead of being swallowed by transparent slot 0.
    spr_pal = _build_palette([s[1] for s in spr_entries], -1)
    spr_pal[0] = 0x0000
    spr_tile_words = []
    spr_slot = [255] * 256
    spr_base = []
    spr_wt = []
    spr_ht = []
    max_id = 0
    for slot_idx, (ident, simg) in enumerate(spr_entries):
        if ident < 256:
            spr_slot[ident] = slot_idx
            max_id = max(max_id, ident)
        qimg = _quantize_image(simg, spr_pal, transparent_zero=True)
        h, w = len(qimg), len(qimg[0])
        wt, ht = w // 8, h // 8
        base_tile = len(spr_tile_words) // 8
        # Genesis SAT sprites store tiles in column-major order (tx outer, ty inner).
        for tx in range(wt):
            for ty in range(ht):
                spr_tile_words.extend(_pack_tile_4bpp(qimg, tx * 8, ty * 8))
        spr_base.append(base_tile)
        spr_wt.append(wt)
        spr_ht.append(ht)

    font_words = _pack_font_tiles()
    # PAL3: idx 0 transparent, idx 1 crisp white fg, idx 2 opaque black shadow, idx 3 gold accent.
    text_pal = [0x0000, 0x0EEE, 0x0000, 0x04CE] + [0x0000] * 12

    def parse_audio_entry(kind, prefix):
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

    mus_id, mus_p, mus_f = parse_audio_entry(ASSET_MUSIC, 'music')
    sfx_id, sfx_p, sfx_f = parse_audio_entry(ASSET_SOUND, 'sfx')

    lines = [
        '/* Generated Genesis Mode 7 assets (68k 256x256 floor + VDP sky + SAT sprites) */',
        '#pragma once',
        '#include <stdint.h>',
        f'#define MACO_GEN_M7_FLOOR_ID {floor_id}',
        f'#define MACO_GEN_M7_SKY_ID {sky_id if sky_id is not None else 0}',
        f'#define MACO_GEN_SKY_TILE_COUNT {len(sky_tile_words) // 8}',
        f'#define MACO_GEN_SKY_TILE_W {sky_tw}',
        f'#define MACO_SPRITE_ID_MAX {max_id}',
        f'#define MACO_SPRITE_TILE_COUNT {len(spr_tile_words) // 8}',
        '#define MACO_BG_TILE_COUNT 64',
        '#define MACO_FONT_BASE 0',
        '#define MACO_MAP_COUNT 1',
        '#define MACO_BG_FADE_STRIDE 16',
        '#define MACO_SPR_FADE_STRIDE 16',
        f'#define MACO_MUSIC_ID {mus_id}',
        f'#define MACO_MUSIC_LEN {len(mus_p)}',
        f'#define MACO_SFX_ID {sfx_id}',
        f'#define MACO_SFX_LEN {len(sfx_p)}',
    ]
    lines += c_array('uint16_t', 'maco_gen_m7_pal', floor_pal, '0x{:04x}')
    lines += c_array('uint16_t', 'maco_spr_palette', spr_pal, '0x{:04x}')
    lines += c_array('uint16_t', 'maco_gen_sky_pal', sky_pal, '0x{:04x}')
    lines += c_array('uint16_t', 'maco_gen_text_pal', text_pal, '0x{:04x}')
    lines += c_array('uint8_t', 'maco_gen_m7_floor', floor_bytes, '{}')
    lines += c_array('uint32_t', 'maco_gen_sky_tiles', sky_tile_words, '0x{:08x}')
    lines += c_array('uint16_t', 'maco_gen_sky_map', sky_map, '{}')
    lines += c_array('uint32_t', 'maco_bg_tiles', font_words, '0x{:08x}')
    lines += c_array('uint32_t', 'maco_sprite_tiles', spr_tile_words if spr_tile_words else [0] * 8, '0x{:08x}')
    lines += c_array('uint8_t', 'maco_sprite_slot', spr_slot[:max_id + 1], '{}')
    lines += c_array('uint16_t', 'maco_sprite_base', spr_base if spr_base else [0], '{}')
    lines += c_array('uint8_t', 'maco_sprite_wt', spr_wt if spr_wt else [1], '{}')
    lines += c_array('uint8_t', 'maco_sprite_ht', spr_ht if spr_ht else [1], '{}')
    lines += c_array('uint16_t', 'maco_bg_palette', floor_pal, '0x{:04x}')
    lines += c_array('uint16_t', 'maco_bg_fade', floor_pal * 9, '0x{:04x}')
    lines += c_array('uint16_t', 'maco_spr_fade', spr_pal * 9, '0x{:04x}')
    lines += c_array('uint8_t', 'maco_meta_solid', [0], '{}')
    lines += c_array('uint8_t', 'maco_meta_tile', [0, 0, 0, 0], '{}')
    lines += ['static const uint8_t maco_map_0[1] = {0};',
              'static const uint8_t *const maco_maps[1] = {maco_map_0};']
    lines += c_array('uint16_t', 'maco_music_period', mus_p, '{}')
    lines += c_array('uint8_t', 'maco_music_frames', mus_f, '{}')
    lines += c_array('uint16_t', 'maco_sfx_period', sfx_p, '{}')
    lines += c_array('uint8_t', 'maco_sfx_frames', sfx_f, '{}')
    text = '\n'.join(lines) + '\n'
    return (text, stamps_blob) if segacd_asic else text
