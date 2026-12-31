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
    Preserves exact 1:1 palettes when <= 15/16 unique Genesis colors exist,
    and otherwise enforces perceptual separation so grays/reds/blues never
    get crowded out by near-duplicate greens."""
    counts = Counter()
    for img in images:
        for row in img:
            for p in row:
                if p is not None:
                    counts[_to_md_color(p)] += 1
    unique_cols = [col for col, _ in counts.most_common() if col != bg_color]
    cap = 15 if bg_color < 0 else 15
    if bg_color >= 0 and len(unique_cols) <= 15:
        chosen = [bg_color] + unique_cols
        while len(chosen) < 16:
            chosen.append(0x0000)
        return chosen
    if bg_color < 0 and len(unique_cols) <= 15:
        chosen = [0x0000] + unique_cols
        while len(chosen) < 16:
            chosen.append(0x0000)
        return chosen

    chosen = [bg_color] if bg_color >= 0 else []
    import math
    # Pick distinct seed colors with minimum perceptual separation first
    remaining = list(unique_cols)
    min_d = 6
    while len(chosen) < (16 if bg_color >= 0 else 15) and remaining:
        picked = None
        for col in remaining:
            if not chosen or min(_md_color_dist(col, s) for s in chosen) >= min_d:
                picked = col
                break
        if picked is None:
            # Relax distance and pick farthest weighted by log(frequency)
            picked = max(
                remaining,
                key=lambda c: min(_md_color_dist(c, s) for s in chosen) * (1.0 + math.log1p(counts[c])),
            )
        chosen.append(picked)
        remaining.remove(picked)
    if bg_color < 0:
        chosen = [0x0000] + chosen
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


def is_large_mode7_assets(program_assets, source):
    """Return True when the game's Mode 7 floor asset is >= 768x768 (triggers
    auto SEGA SSF bank-switched H32 6-mipmap pipeline > 4 MB)."""
    for kind, ident, text in program_assets:
        if kind == ASSET_SPRITE:
            path = resolve(source, text)
            if path.is_file() and path.suffix.lower() in ('.bmp', '.png'):
                try:
                    img = read_pixels(path)
                except Exception:
                    continue
                h, w = len(img), len(img[0]) if img else 0
                if w >= 768 and h >= 768 and w == h:
                    return True
    return False


def build_mode7_assets(program_assets, source, segacd_asic=False, compiled_project_dir=None, ssf_mode=False, n_angles=64):
    """Generate inc/maco_assets.h for Sega Genesis (or Mega-CD ASIC) Mode 7.
    When segacd_asic=True, returns (header_text, stamps_blob).
    When compiled_project_dir is set, emits 4-level 512x512..64x64 mipmaps and 64
    precompiled 68000 Mode 7 scanline kernels with transposed DMA."""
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

    use_compiled = (compiled_project_dir is not None) and (not segacd_asic)
    grass_col = _to_md_color((30, 152, 52))
    mip_meta = None
    ssf_info = None
    if use_compiled and ssf_mode:
        # Native 1024x1024 wide circuit for 6-mipmap H32 SEGA SSF Mode 7!
        floor_1024 = _resize_mode(floor_img, 1024, 1024)
        floor_unique = sorted({_to_md_color(p) for row in floor_1024 for p in row if p is not None})
        if len(floor_unique) <= 16:
            cnt = Counter(_to_md_color(p) for row in floor_1024 for p in row if p is not None)
            floor_pal = [c for c, _ in cnt.most_common(16)]
            while len(floor_pal) < 16:
                floor_pal.append(0x0000)
            pal_lut = {c: i for i, c in enumerate(floor_pal)}
            floor_q = [[pal_lut.get(_to_md_color(p), 0) if p is not None else 0 for p in row] for row in floor_1024]
        else:
            floor_pal = _build_palette([floor_1024], grass_col)
            floor_q = _quantize_image(floor_1024, floor_pal, transparent_zero=False)
        floor_bytes = [0]
        stamps_blob = b''
        from make_genesis_ssf_mode7 import generate_ssf_bank0_sources
        ssf_info = generate_ssf_bank0_sources(floor_q, compiled_project_dir)
    elif use_compiled:
        # Native 512x512 Mode 7 track for 4-level cascading mipmap kernels!
        floor_512 = _resize_mode(floor_img, 512, 512)
        # Preserve exact 16-color Genesis palette if artwork is already <=16 colors!
        floor_unique = sorted({_to_md_color(p) for row in floor_512 for p in row if p is not None})
        if len(floor_unique) <= 16:
            # Keep deterministic order matching dominant grass at slot 0
            cnt = Counter(_to_md_color(p) for row in floor_512 for p in row if p is not None)
            floor_pal = [c for c, _ in cnt.most_common(16)]
            while len(floor_pal) < 16:
                floor_pal.append(0x0000)
            pal_lut = {c: i for i, c in enumerate(floor_pal)}
            floor_q = [[pal_lut.get(_to_md_color(p), 0) if p is not None else 0 for p in row] for row in floor_512]
        else:
            floor_pal = _build_palette([floor_512], grass_col)
            floor_q = _quantize_image(floor_512, floor_pal, transparent_zero=False)
        floor_bytes = [0]
        stamps_blob = b''
        from make_genesis_mode7_kernels import generate_compiled_mode7
        mip_meta = generate_compiled_mode7(floor_q, compiled_project_dir, n_angles=n_angles)
    else:
        # Downsample floor to 256x256 using majority-vote box filter to preserve curbs & lines.
        floor_256 = _resize_mode(floor_img, 256, 256)
        floor_pal = _build_palette([floor_256], grass_col)
        floor_q = _quantize_image(floor_256, floor_pal, transparent_zero=False)
        # Pre-double each 4-bit palette index into 0xCC so 68k ASM writes 2 chunky pixels per move.b.
        floor_bytes = [0] if segacd_asic else [((p & 0x0F) << 4) | (p & 0x0F) for row in floor_q for p in row]
        stamps_blob = _pack_stamps_16x16_4bpp(floor_q) if segacd_asic else b''

    # Pack sky into deduplicated 4bpp tiles.
    # SSF H32 uses 256x80 (32x10 tiles, horizon y=80); Sega CD ASIC preserves
    # 256x80 H32 skies 1:1 (exact 2x tile repeat in 64-tile BG_B, zero slicing)
    # and packs wider skies at 512x88 (full BG_B width, zero modulo seam).
    sky_in_w = len(sky_img[0]) if (sky_img is not None and sky_img) else 0
    sky_in_h = len(sky_img) if sky_img is not None else 0
    scd_h32_sky = segacd_asic and sky_img is not None and sky_in_w <= 256 and sky_in_h <= 80
    sky_h = 80 if (ssf_mode or scd_h32_sky) else 88
    sky_rows = sky_h // 8
    if sky_img is not None:
        if scd_h32_sky:
            sky_w = 256
        elif segacd_asic:
            sky_w = 512
        else:
            sky_w = 512 if (sky_in_w >= 400 and not ssf_mode) else (256 if ssf_mode else 320)
        sky_320 = _resize_mode(sky_img, sky_w, sky_h)
    else:
        sky_w = 256 if ssf_mode else 320
        sky_320 = [[(132, 196, 255) for _ in range(sky_w)] for _ in range(sky_h)]
    sky_tw = sky_w // 8
    # Index 0 is always transparent on Genesis VDP planes (shows PAL0[0] backdrop),
    # so keep sky_pal[0] unused (sentinel) and place all 15 opaque sky colors in 1..15.
    sky_pal = _build_palette([sky_320], -1)
    sky_pal[0] = _to_md_color((132, 196, 255))
    sky_q = _quantize_image(sky_320, sky_pal, transparent_zero=True)
    sky_tile_map = {}
    sky_tile_words = []
    sky_map = []
    for ty in range(sky_rows):
        for tx in range(sky_tw):
            tw = tuple(_pack_tile_4bpp(sky_q, tx * 8, ty * 8))
            idx = sky_tile_map.get(tw)
            if idx is None:
                idx = len(sky_tile_map)
                sky_tile_map[tw] = idx
                sky_tile_words.extend(tw)
            sky_map.append(idx)

    # Pack non-background sprites (column-major order for Genesis SAT!) with PAL1.
    # On SSF Mode 7 we also emit automatic 24/16/8 px hardware LODs when VRAM allows.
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
    spr_lod24_base = []
    spr_lod16_base = []
    spr_lod8_base = []
    emit_lods = bool(use_compiled and ssf_mode)
    # SSF H32 layout places BG_B at 0xA000 (tile 1280); SPR_BASE = 656 + sky_tiles.
    sky_tile_cnt = len(sky_tile_words) // 8
    spr_tile_budget = max(0, 1280 - (656 + sky_tile_cnt)) if emit_lods else 0

    def _pack_spr_colmajor(qimg):
        h, w = len(qimg), len(qimg[0])
        wt, ht = w // 8, h // 8
        bt = len(spr_tile_words) // 8
        for tx in range(wt):
            for ty in range(ht):
                spr_tile_words.extend(_pack_tile_4bpp(qimg, tx * 8, ty * 8))
        return bt, wt, ht

    max_id = 0
    for slot_idx, (ident, simg) in enumerate(spr_entries):
        if ident < 256:
            spr_slot[ident] = slot_idx
            max_id = max(max_id, ident)
        qimg = _quantize_image(simg, spr_pal, transparent_zero=True)
        base_tile, wt, ht = _pack_spr_colmajor(qimg)
        spr_base.append(base_tile)
        spr_wt.append(wt)
        spr_ht.append(ht)
        spr_lod24_base.append(0xFFFF)
        spr_lod16_base.append(0xFFFF)
        spr_lod8_base.append(0xFFFF)

    if emit_lods:
        base_cnt = len(spr_tile_words) // 8
        for slot_idx, (ident, simg) in enumerate(spr_entries):
            wt, ht = spr_wt[slot_idx], spr_ht[slot_idx]
            cur_cnt = len(spr_tile_words) // 8
            if wt == 4 and ht == 4:
                if cur_cnt + 9 <= spr_tile_budget:
                    q24 = _quantize_image(_resize_mode(simg, 24, 24), spr_pal, transparent_zero=True)
                    bt, _, _ = _pack_spr_colmajor(q24)
                    spr_lod24_base[slot_idx] = bt
                    cur_cnt += 9
                if cur_cnt + 4 <= spr_tile_budget:
                    q16 = _quantize_image(_resize_mode(simg, 16, 16), spr_pal, transparent_zero=True)
                    bt, _, _ = _pack_spr_colmajor(q16)
                    spr_lod16_base[slot_idx] = bt
                    cur_cnt += 4
                if cur_cnt + 1 <= spr_tile_budget:
                    q8 = _quantize_image(_resize_mode(simg, 8, 8), spr_pal, transparent_zero=True)
                    bt, _, _ = _pack_spr_colmajor(q8)
                    spr_lod8_base[slot_idx] = bt
            elif wt == 2 and ht == 2:
                if cur_cnt + 1 <= spr_tile_budget:
                    q8 = _quantize_image(_resize_mode(simg, 8, 8), spr_pal, transparent_zero=True)
                    bt, _, _ = _pack_spr_colmajor(q8)
                    spr_lod8_base[slot_idx] = bt
        print(f'[Genesis-SSF] Sprite LODs: base={base_cnt} tiles, total={len(spr_tile_words) // 8}/{spr_tile_budget} tiles')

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

    scd_world_w = len(floor_img[0]) if floor_img else 512
    scd_world_shift = 2 if scd_world_w >= 1024 else (1 if scd_world_w >= 512 else 0)
    lines = [
        '/* Generated Genesis Mode 7 assets (68k 256x256 floor + VDP sky + SAT sprites) */',
        '#pragma once',
        '#include <stdint.h>',
        f'#define MACO_GEN_M7_FLOOR_ID {floor_id}',
        f'#define MACO_GEN_M7_SKY_ID {sky_id if sky_id is not None else 0}',
        f'#define MACO_GEN_SKY_TILE_COUNT {len(sky_tile_words) // 8}',
        f'#define MACO_GEN_SKY_TILE_W {sky_tw}',
        f'#define MACO_SCD_WORLD_SHIFT {scd_world_shift}',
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
    if emit_lods:
        lines.append('#define MACO_GEN_HAS_LODS 1')
        lines += c_array('uint16_t', 'maco_sprite_lod24_base', spr_lod24_base if spr_lod24_base else [0xFFFF], '0x{:04x}')
        lines += c_array('uint16_t', 'maco_sprite_lod16_base', spr_lod16_base if spr_lod16_base else [0xFFFF], '0x{:04x}')
        lines += c_array('uint16_t', 'maco_sprite_lod8_base', spr_lod8_base if spr_lod8_base else [0xFFFF], '0x{:04x}')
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
    if mip_meta is not None:
        for lvl, m in enumerate(mip_meta):
            lines.append(f'#define MACO_M7_MIP{lvl}_H {m["h"]}')
            lines += c_array('uint32_t', f'maco_m7_mip{lvl}_lut', m['row_offsets'], '0x{:05x}')
    text = '\n'.join(lines) + '\n'
    if ssf_mode:
        return text, ssf_info
    return (text, stamps_blob) if segacd_asic else text
