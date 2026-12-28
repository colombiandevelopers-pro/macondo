"""Generate the scaled CHESS LITE resources.

Outputs:
  assets/*.bmp, assets/gb/*.bmp, assets/4c/*.bmp  16x16 sprites
  assets/board_tiles.png, assets/gb/board_tiles.png, assets/4c/board_tiles.png
  assets/maps/board_tiles*.tsj, assets/maps/board_map*.json (incl. SNES unscaled variant)
  assets/move.m8t, assets/move.wav

Sprite colours:
  full / 4c : K ink, W white, Y gold, G grey (<=3 opaque colours per 8x8 tile)
  gb        : A black, C light grey, D white (<=3 opaque colours, transparent)
Board tiles use C cream, B brown, K ink, W white; each 8x8 quadrant uses at
most three opaque colours so the same art works on GBC/NGPC four-colour tiles
and on the monochrome Game Boy palette.

Run from the repository root:
    python examples/hard/chess_lite/make_assets.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'medium' / 'common'))

from asset_utils import (MAGENTA, bmp, blank_map, put, render_wav, tiled_map,
                         tile_sheet, tileset_json, tones)

ASSETS = HERE / 'assets'
MAPS = HERE / 'assets' / 'maps'

# ---------------------------------------------------------------------------
# 16x16 piece masks: '.' transparent/bare, 'X' fill, 'O' outline/detail.
# ---------------------------------------------------------------------------
PAWN = [
    "................",
    "................",
    "......OOOO......",
    ".....OXXXXO.....",
    ".....OXXXXO.....",
    ".....OXXXXO.....",
    "......OXXO......",
    ".....OOOOOO.....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    ".....OXXXXO.....",
    "....OXXXXXXO....",
    "....OOOOOOOO....",
    "................",
]
KNIGHT = [
    "................",
    "................",
    "....OOO..OO.....",
    "...OXXXOOXXXO...",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXOXXXXXXXO..",
    "..OXXOXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "...OXXXXXXXXO...",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "...OXXXXXXXXO...",
    "...OOOOOOOOOO...",
    "................",
]
BISHOP = [
    "................",
    ".......OO.......",
    "......OXXO......",
    ".....OXXXXO.....",
    ".....OXOXXO.....",
    ".....OXXXXO.....",
    "......OXXO......",
    ".....OOOOOO.....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    ".....OXXXXO.....",
    "....OXXXXXXO....",
    "....OOOOOOOO....",
    "................",
]
ROOK = [
    "................",
    "..OOOOOOOOOOOO..",
    "..OXXOXXXXOXXO..",
    "..OXXOXXXXOXXO..",
    "..OOOOOOOOOOOO..",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    ".OXXXXXXXXXXXXO.",
    ".OOOOOOOOOOOOOO.",
    "................",
]
QUEEN = [
    "................",
    ".O..O..OO..O..O.",
    ".OXOXOXXXXOXOXO.",
    ".OXXXXXXXXXXXXO.",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "..OXXXXXXXXXXO..",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "..OXXXXXXXXXXO..",
    "..OOOOOOOOOOOO..",
    "................",
]
KING = [
    "................",
    ".......OO.......",
    ".......XX.......",
    "....OOOXXOOO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "....OXXXXXXO....",
    "...OXXXXXXXXO...",
    "...OXXXXXXXXO...",
    "..OXXXXXXXXXXO..",
    "..OOOOOOOOOOOO..",
    "................",
]

PIECES = {
    'pawn': PAWN, 'knight': KNIGHT, 'bishop': BISHOP,
    'rook': ROOK, 'queen': QUEEN, 'king': KING,
}
PIECE_ORDER = ['pawn', 'knight', 'bishop', 'rook', 'queen', 'king']

ARROW = [
    "                ",
    "                ",
    "   YYYYYYYYYY   ",
    "   YKKKKKKKKY   ",
    "   YYYYYYYYYY   ",
    "    YYYYYYYY    ",
    "    YKKKKKKY    ",
    "     YYYYYY     ",
    "     YKKKKY     ",
    "      YYYY      ",
    "      YKKY      ",
    "       YY       ",
    "       YY       ",
    "                ",
    "                ",
    "                ",
]

CURSOR = [
    "YYY          YYY",
    "YYY          YYY",
    "YYY          YYY",
    "YY            YY",
    "YY            YY",
    "YY            YY",
    "                ",
    "                ",
    "                ",
    "                ",
    "YY            YY",
    "YY            YY",
    "YY            YY",
    "YYY          YYY",
    "YYY          YYY",
    "YYY          YYY",
]

SELECT = [
    "                ",
    "                ",
    "              W ",
    "             WW ",
    "            WWW ",
    "           WWW  ",
    "          WWW   ",
    "   W     WWW    ",
    "   WW   WWW     ",
    "    WW WWW      ",
    "     WWWW       ",
    "      WW        ",
    "                ",
    "                ",
    "                ",
    "                ",
]

# Handy aliases used when converting the piece masks to sprites.
FULL_COLORS = {
    'K': (28, 28, 44), 'W': (255, 255, 255),
    'Y': (248, 208, 72), 'G': (132, 132, 148),
}
GB_SPRITE_COLORS = {
    'A': (0, 0, 0), 'C': (170, 170, 170), 'D': (255, 255, 255),
}
GB_TILE_COLORS = {
    'C': (170, 170, 170), 'B': (85, 85, 85),
    'K': (0, 0, 0), 'W': (255, 255, 255),
}
COLOR_TILE_COLORS = {
    'C': (240, 224, 176), 'B': (144, 96, 60),
    'K': (28, 28, 44), 'W': (255, 255, 255),
}

# C64 VIC-II hires characters: one foreground colour per 8x8 cell plus the
# global background (black).  Each 8x8 quadrant therefore uses at most two
# colours: black/background and one C64 palette colour.
C64_BLACK = (0, 0, 0)
C64_WHITE = (255, 255, 255)
C64_LIGHT = (184, 199, 111)   # C64 colour 7 (light yellow)
C64_DARK = (111, 79, 37)      # C64 colour 8 (brown)
C64_TILE_COLORS = {'K': C64_BLACK, 'W': C64_WHITE, 'C': C64_LIGHT, 'B': C64_DARK}


def make_think_frames():
    """Four 16x16 spinner frames (8 dots around a circle, 3 lit)."""
    import math
    frames = []
    for f in range(4):
        grid = [[' '] * 16 for _ in range(16)]
        for k in range(8):
            angle = k * math.pi / 4.0
            cx = int(round(7 + 5 * math.cos(angle)))
            cy = int(round(7 + 5 * math.sin(angle)))
            lit = ((k - f) % 8) < 3
            ch = 'Y' if lit else 'G'
            for dy in (0, 1):
                for dx in (0, 1):
                    x, y = cx + dx, cy + dy
                    if 0 <= x < 16 and 0 <= y < 16:
                        grid[y][x] = ch
        frames.append([''.join(row) for row in grid])
    return frames


def piece_sprite(mask, white=True, gb=False):
    rows = []
    for line in mask:
        out = []
        for ch in line:
            if ch == '.':
                out.append(' ')
            elif ch == 'X':
                # Filled body: white pieces use the light tone on both
                # palettes; black pieces use ink with light highlights.
                out.append(('D' if gb else 'W') if white else ('A' if gb else 'K'))
            else:
                # 'O' outline/detail: opposite tone so every piece reads as
                # a drawn sprite instead of a solid silhouette.
                out.append(('A' if gb else 'K') if white else ('D' if gb else 'W'))
        rows.append(''.join(out))
    return rows


def to_gb_sprite(rows):
    """Translate full/4c UI sprite characters to Game Boy shades."""
    table = {' ': ' ', 'K': 'A', 'W': 'A', 'Y': 'A', 'G': 'C'}
    return [''.join(table[ch] for ch in row) for row in rows]


def to_4c_sprite(rows):
    return rows


def check_sprite_quadrants(name, rows, colors, max_colors=3):
    assert len(rows) == 16 and all(len(row) == 16 for row in rows), name
    for qy in (0, 8):
        for qx in (0, 8):
            used = {colors[ch] for row in rows[qy:qy + 8]
                    for ch in row[qx:qx + 8] if ch != ' '}
            if len(used) > max_colors:
                raise AssertionError(
                    f'{name}: {len(used)} opaque colours in tile ({qx},{qy})')


def check_tile_quadrants(name, rows, max_colors=3):
    assert len(rows) == 16 and all(len(row) == 16 for row in rows), name
    for qy in (0, 8):
        for qx in (0, 8):
            used = {ch for row in rows[qy:qy + 8] for ch in row[qx:qx + 8]}
            if len(used) > max_colors:
                raise AssertionError(
                    f'{name}: {len(used)} colours in tile ({qx},{qy}): {sorted(used)}')


def empty_light_tile():
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            if (x == 0) or (y == 0) or (x == 15) or (y == 15):
                ch = 'B'
            else:
                ch = 'C'
            row.append(ch)
        rows.append(''.join(row))
    return rows


def empty_dark_tile():
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            if (x == 0) or (y == 0) or (x == 15) or (y == 15):
                ch = 'K'
            else:
                ch = 'B'
            row.append(ch)
        rows.append(''.join(row))
    return rows


def piece_tile(mask, bg, white):
    rows = []
    for y, line in enumerate(mask):
        out = []
        for x, ch in enumerate(line):
            if (x == 0) or (y == 0) or (x == 15) or (y == 15):
                out.append('K')
            elif ch == '.':
                out.append(bg)
            elif ch == 'X':
                out.append('W' if white else 'K')
            else:
                out.append('K' if white else 'W')
        rows.append(''.join(out))
    return rows


def build_board_tiles(mono=False):
    tiles = [empty_light_tile(), empty_dark_tile()]
    # White on light, white on dark, black on light, black on dark.
    for bg, white, n in (('C', True, 6), ('B', True, 6),
                         ('C', False, 6), ('B', False, 6)):
        for name in PIECE_ORDER:
            tiles.append(piece_tile(PIECES[name], bg, white))
    assert len(tiles) == 26
    for i, tile in enumerate(tiles):
        check_tile_quadrants(f'board tile {i + 1}', tile)
    return tiles


def c64_empty_tile(square):
    rows = []
    for y in range(16):
        row = []
        for x in range(16):
            row.append('K' if x in (0, 15) or y in (0, 15) else square)
        rows.append(''.join(row))
    return rows


def c64_piece_tile(mask, white, square):
    rows = []
    for y, line in enumerate(mask):
        out = []
        for x, ch in enumerate(line):
            piece = ch in ('X', 'O')
            if white:
                # Background is black; white pieces are white-on-black blocks.
                out.append('W' if piece and x not in (0, 15) and y not in (0, 15) else 'K')
            else:
                # Black pieces are black silhouettes carved out of the square
                # colour, with a black 1px border.
                if x in (0, 15) or y in (0, 15) or piece:
                    out.append('K')
                else:
                    out.append(square)
        rows.append(''.join(out))
    return rows


def build_c64_board_tiles():
    tiles = [c64_empty_tile('C'), c64_empty_tile('B')]
    for square, white in (('C', True), ('B', True), ('C', False), ('B', False)):
        for name in PIECE_ORDER:
            tiles.append(c64_piece_tile(PIECES[name], white, square))
    assert len(tiles) == 26
    for i, tile in enumerate(tiles):
        check_tile_quadrants(f'c64 board tile {i + 1}', tile)
    return tiles


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    MAPS.mkdir(parents=True, exist_ok=True)
    for sub in ('gb', '4c', 'c64'):
        (ASSETS / sub).mkdir(parents=True, exist_ok=True)

    think = make_think_frames()

    # ---- full-colour sprites (NES/SMS/GG UI, 16-bit/desktop pieces + UI) ----
    full_sprites = {
        'arrow': ARROW, 'cursor': CURSOR, 'select': SELECT,
        'think1': think[0], 'think2': think[1],
        'think3': think[2], 'think4': think[3],
    }
    for name in PIECE_ORDER:
        full_sprites[f'w_{name}'] = piece_sprite(PIECES[name], True)
        full_sprites[f'b_{name}'] = piece_sprite(PIECES[name], False)

    for name, rows in full_sprites.items():
        check_sprite_quadrants(name, rows, FULL_COLORS)
        bmp(ASSETS / f'{name}.bmp', rows, FULL_COLORS)

    # ---- four-colour sprites (GBC/NGPC) ----
    for name, rows in full_sprites.items():
        rows4 = to_4c_sprite(rows)
        check_sprite_quadrants(name + '_4c', rows4, FULL_COLORS)
        bmp(ASSETS / '4c' / f'{name}.bmp', rows4, FULL_COLORS)

    # ---- monochrome Game Boy sprites ----
    gb_sprites = {
        'arrow': to_gb_sprite(ARROW),
        'cursor': to_gb_sprite(CURSOR),
        'select': to_gb_sprite(SELECT),
    }
    for i, frame in enumerate(think):
        gb_sprites[f'think{i + 1}'] = to_gb_sprite(frame)
    for name in PIECE_ORDER:
        gb_sprites[f'w_{name}'] = piece_sprite(PIECES[name], True, gb=True)
        gb_sprites[f'b_{name}'] = piece_sprite(PIECES[name], False, gb=True)
    for name, rows in gb_sprites.items():
        check_sprite_quadrants(name + '_gb', rows, GB_SPRITE_COLORS)
        bmp(ASSETS / 'gb' / f'{name}.bmp', rows, GB_SPRITE_COLORS)

    # ---- board tile sheets ----
    tiles = build_board_tiles()
    tile_sheet(ASSETS / 'board_tiles.png', tiles, COLOR_TILE_COLORS)
    tile_sheet(ASSETS / 'gb' / 'board_tiles.png', tiles, GB_TILE_COLORS)
    tile_sheet(ASSETS / '4c' / 'board_tiles.png', tiles, COLOR_TILE_COLORS)
    (ASSETS / 'c64').mkdir(parents=True, exist_ok=True)
    c64_tiles = build_c64_board_tiles()
    tile_sheet(ASSETS / 'c64' / 'board_tiles.png', c64_tiles, C64_TILE_COLORS)

    tileset_json(MAPS / 'board_tiles.tsj', 'board_tiles',
                 '../board_tiles.png', len(tiles))
    tileset_json(MAPS / 'board_tiles_gb.tsj', 'board_tiles_gb',
                 '../gb/board_tiles.png', len(tiles))
    tileset_json(MAPS / 'board_tiles_4c.tsj', 'board_tiles_4c',
                 '../4c/board_tiles.png', len(tiles))
    tileset_json(MAPS / 'board_tiles_c64.tsj', 'board_tiles_c64',
                 '../c64/board_tiles.png', len(c64_tiles))

    # ---- responsive board maps -------------------------------------------
    # Mirrors BOARD_TX/BOARD_TY in config/config.maco: the 8x8 16px board is
    # centred horizontally and vertically in the playfield band below the HUD
    # (view_w, view_h, cam_y, hud_bottom), then snapped to the 16px cell grid.
    def board_cells(view_w, view_h, cam_y, hud_bottom):
        board_px = 8 * 16
        tx = ((view_w - board_px) // 2) // 16
        free_h = view_h - hud_bottom - board_px
        ideal_y = hud_bottom if free_h < 0 else hud_bottom + free_h // 2
        ty = (ideal_y + cam_y) // 16
        if ty * 16 - cam_y < hud_bottom:
            ty += 1
        elif ty * 16 - cam_y + board_px > view_h:
            ty -= 1
        return tx, ty

    def board_map(path, tsj, tx, ty, unscaled_snes=False):
        board = blank_map()
        for row in range(8):
            for col in range(8):
                put(board, tx + col, ty + row, 1 + ((row + col) & 1))
        tiled_map(path, board, tsj, layer_name='Board')
        if unscaled_snes:
            # SNES native port renders 1:1 in its 256x224 physical viewport
            # instead of scaling the 40x15 virtual 320x240 map.
            doc = json.loads(path.read_text(encoding='ascii'))
            doc['properties'] = [
                {'name': 'snes_unscaled', 'type': 'bool', 'value': True},
            ]
            path.write_text(json.dumps(doc, indent=2) + '\n', encoding='ascii')

    # Default 320x240 targets (desktop background / 32-bit sprite targets).
    DEFAULT_TX, DEFAULT_TY = board_cells(320, 240, 0, 24)
    board_map(MAPS / 'board_map.json', 'board_tiles.tsj', DEFAULT_TX, DEFAULT_TY)
    board_map(MAPS / 'board_map_gb.json', 'board_tiles_gb.tsj',
              *board_cells(160, 144, 96, 16))
    board_map(MAPS / 'board_map_4c.json', 'board_tiles_4c.tsj',
              *board_cells(160, 144, 96, 16))
    board_map(MAPS / 'board_map_sms.json', 'board_tiles.tsj',
              *board_cells(256, 192, 48, 16))
    board_map(MAPS / 'board_map_tms.json', 'board_tiles.tsj',
              *board_cells(256, 192, 48, 16))
    board_map(MAPS / 'board_map_wswan.json', 'board_tiles.tsj',
              *board_cells(224, 144, 96, 16))
    # C64 keeps its character-cell playfield rows (7..14) with the custom
    # sprite origin in config.maco.
    board_map(MAPS / 'board_map_c64.json', 'board_tiles_c64.tsj', 6, 7)
    # SNES physical viewport is 256x224 (unscaled map); HUD uses rows 0..1.
    board_map(MAPS / 'board_map_snes.json', 'board_tiles.tsj',
              *board_cells(256, 224, 0, 16), unscaled_snes=True)
    board_map(MAPS / 'board_map_nes.json', 'board_tiles.tsj',
              *board_cells(256, 240, 0, 24))
    board_map(MAPS / 'board_map_gba.json', 'board_tiles.tsj',
              *board_cells(240, 160, 80, 16))
    board_map(MAPS / 'board_map_genesis.json', 'board_tiles.tsj',
              *board_cells(320, 224, 16, 16))
    board_map(MAPS / 'board_map_pce.json', 'board_tiles.tsj',
              *board_cells(256, 224, 16, 16))

    # ---- desktop bitmap background (the desktop VM has no arbitrary Tiled
    # map renderer; the board is drawn as a 320x240 background and pieces as
    # sprites). Board rect matches board_map.json cells.
    (ASSETS / 'desktop').mkdir(parents=True, exist_ok=True)
    bg_colors = {'K': (18, 20, 34), 'C': (240, 224, 176),
                 'B': (144, 96, 60), 'D': (28, 28, 44)}
    board_x, board_y = DEFAULT_TX * 16, DEFAULT_TY * 16
    bg_rows = []
    for y in range(240):
        row = []
        for x in range(320):
            ch = 'K'
            if board_x <= x < board_x + 128 and board_y <= y < board_y + 128:
                bx, by = x - board_x, y - board_y
                col, rw = bx // 16, by // 16
                lx, ly = bx % 16, by % 16
                if lx in (0, 15) or ly in (0, 15):
                    ch = 'D'
                else:
                    ch = 'C' if ((col + rw) & 1) == 0 else 'B'
            row.append(ch)
        bg_rows.append(''.join(row))
    bmp(ASSETS / 'desktop' / 'board_bg.bmp', bg_rows, bg_colors)

    # ---- tiny move sound: tones for low-resource targets + PCM WAV + M8T ----
    tones(ASSETS / 'move.m8t', [(660, 2), (880, 2)], 'Chess Lite move')
    render_wav(ASSETS / 'move.m8t', ASSETS / 'move.wav')

    print(f'Generated CHESS LITE resources in {HERE}')


if __name__ == '__main__':
    main()
