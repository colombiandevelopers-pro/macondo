# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise automatic NROM/MMC3 data-only selection and gameplay in Mesen.

All generated sources, maps and ROMs stay in a temporary directory.  The
compact platform fixture keeps the shared runtime and gameplay inside the
MMC3 data-only windows; the MMC3 variant then adds an expanded tile sheet and
extra sprite assets so NROM PRG overflows while the banked graphics/map
windows still fit.  Code banking is not covered by this test.
"""
import argparse
import json
import shutil
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from build_port import BuildError, Config, native_8bit, validate_nes_mmc3_data
from nes_fixture_utils import copy_example
from test_nes_visual_mesen import PLATFORM_LUA, symbol

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'

MINIMAL_SOURCE = '''// Compact platform fixture for NES NROM/MMC3 data-only checks.
#define SPR_HERO_IDLE 10
#define SPR_HERO_WALK 11
#define TILE_SET 20
#define MAP_LEVEL_1 21
#define MAP_LEVEL_2 22
#define SFX_GEM 30
#define MUSIC_THEME 31
ASSET tile TILE_SET "assets/tiles8.png";
ASSET tiled MAP_LEVEL_1 "assets/level1_baked.json";
ASSET tiled MAP_LEVEL_2 "assets/level2_baked.json";
ASSET sprite SPR_HERO_IDLE "assets/hero_idle.bmp";
ASSET sprite SPR_HERO_WALK "assets/hero_walk1.bmp";
ASSET sound SFX_GEM "assets/gem.m8t";
ASSET music MUSIC_THEME "assets/theme.m8t";
// EXTRA_ASSETS

int score = 0;
int game_state = 0;

ENTITY Hero {
    ON_CREATE {
        graph = SPR_HERO_IDLE;
    }
    ON_UPDATE {
        graph = SPR_HERO_IDLE;
        if (key_down(LEFT)) {
            graph = SPR_HERO_WALK;
        }
        if (key_down(RIGHT)) {
            graph = SPR_HERO_WALK;
        }
        if (game_state == 1) {
            if (x > 620) {
                set_tilemap(MAP_LEVEL_2);
                x = 32;
                y = 200;
            }
        }
    }
}

ENTITY Controller {
    ON_CREATE {
        v0 = 0;
    }
    ON_UPDATE {
        if (game_state == 0) {
            if (key_pressed(ENTER)) {
                score = 0;
                play_sound(SFX_GEM);
                set_tilemap(MAP_LEVEL_1);
                game_state = 1;
                spawn(Hero, 32, 200);
            }
        }
    }
}

WORLD {
    play_music(MUSIC_THEME);
    set_tilemap(MAP_LEVEL_1);
    spawn(Controller, 0, 0);
}
'''

BG_COLORS = ((0, 0, 0, 0), (96, 224, 64, 255), (176, 104, 48, 255),
             (255, 255, 255, 255))
SPRITE_COLORS = {' ': (255, 0, 255), 'A': (16, 16, 16), 'B': (255, 255, 255),
                 'C': (224, 40, 40)}
TOTAL_TILES = 62
UNIQUE_TILES = 35
EXTRA_SPRITES = 89
UNIQUE_SPRITES = 60
EXTRA_SPRITE_BASE = 167


def write_png(path, rows):
    width, height = len(rows[0]), len(rows)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for r, g, b, a in row:
            raw.extend((r, g, b, a))

    def chunk(kind, data):
        return (struct.pack('>I', len(data)) + kind + data +
                struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' +
                     chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)) +
                     chunk(b'IDAT', zlib.compress(bytes(raw), 9)) + chunk(b'IEND', b''))


def write_bmp(path, rows):
    stride = (16 * 3 + 3) & ~3
    pixels = bytearray()
    for row in reversed(rows):
        for ch in row:
            r, g, b = SPRITE_COLORS[ch]
            pixels.extend((b, g, r))
        pixels.extend(b'\0' * (stride - 16 * 3))
    header = b'BM' + struct.pack('<IHHI', 54 + len(pixels), 0, 0, 54)
    header += struct.pack('<IiiHHIIiiII', 40, 16, 16, 1, 24, 0, len(pixels),
                          2835, 2835, 0, 0)
    path.write_bytes(header + bytes(pixels))


def random_cell(seed, pos):
    value = (seed * 2654435761 + pos * 2246822519 + 3266489917) & 0xffffffff
    value ^= value >> 13
    value = (value * 1274126177) & 0xffffffff
    value ^= value >> 16
    return value & 3


def pattern_grid(index):
    grid = [[0] * 8 for _ in range(8)]
    for pos in range(8):
        grid[0][pos] = (index >> (2 * pos)) & 3
    for y in range(8):
        for x in range(8):
            pos = y * 8 + x
            if pos >= 8:
                grid[y][x] = random_cell(index + 1, pos)
    return grid


def make_tilesheet(project):
    tiles = []
    for tile in range(UNIQUE_TILES):
        rows = []
        for y in range(16):
            row = []
            for x in range(16):
                quadrant = (2 if y >= 8 else 0) + (1 if x >= 8 else 0)
                grid = pattern_grid(tile * 4 + quadrant)
                row.append(BG_COLORS[grid[y & 7][x & 7]])
            rows.append(row)
        tiles.append(rows)
    sheet = []
    for y in range(16):
        row = []
        for tile in range(TOTAL_TILES):
            row.extend(tiles[tile % UNIQUE_TILES][y])
        sheet.append(row)
    write_png(project / 'assets/tiles8.png', sheet)
    (project / 'assets/tiles8.tsj').write_text(json.dumps({
        'type': 'tileset', 'name': 'tiles8', 'tilewidth': 16, 'tileheight': 16,
        'columns': TOTAL_TILES, 'tilecount': TOTAL_TILES, 'image': 'tiles8.png',
        'imagewidth': TOTAL_TILES * 16, 'imageheight': 16,
        'tiles': [{'id': i, 'properties': [{'name': 'solid', 'type': 'bool', 'value': i < 3}]}
                  for i in range(TOTAL_TILES)],
    }, indent=2) + '\n', encoding='ascii')


def make_sprites(project):
    chars = ' ABC'
    for number in range(UNIQUE_SPRITES):
        rows = []
        for y in range(16):
            row = []
            for x in range(16):
                quadrant = (2 if y >= 8 else 0) + (1 if x >= 8 else 0)
                grid = pattern_grid(number * 4 + quadrant + 220)
                row.append(chars[grid[y & 7][x & 7]])
            rows.append(''.join(row))
        write_bmp(project / f'assets/pad_sprite_{number}.bmp', rows)


def padded_source(project):
    make_tilesheet(project)
    make_sprites(project)
    lines = []
    for number in range(EXTRA_SPRITES):
        asset = (f'assets/pad_sprite_{number}.bmp' if number < UNIQUE_SPRITES
                 else 'assets/hero_idle.bmp')
        lines.append(f'ASSET sprite {EXTRA_SPRITE_BASE + number} "{asset}";\n')
    return MINIMAL_SOURCE.replace('// EXTRA_ASSETS', ''.join(lines))


def overflow_source(text, statements):
    anchor = '    ON_UPDATE {\n        if (game_state == 0) {\n'
    if text.count(anchor) != 1:
        raise ValueError('overflow fixture anchor changed')
    filler = ''.join('                score = score + 1;\n' for _ in range(statements))
    block = ('    ON_UPDATE {\n        if (game_state == 0) {\n'
             '            if (score == 30000) {\n' + filler + '            }\n')
    return text.replace(anchor, block, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    for path in (args.mesen, args.compiler):
        if not path.is_file():
            raise SystemExit(f'Missing executable: {path}')
    (ROOT / 'build').mkdir(exist_ok=True)
    config = Config(ROOT / 'maco.config')
    with tempfile.TemporaryDirectory(prefix='maco-mmc3-game-', dir=ROOT / 'build') as name:
        folder = Path(name)
        project = copy_example(ROOT, folder, SOURCE_DIR)
        source = project / 'main.maco'
        base_source = MINIMAL_SOURCE.replace('// EXTRA_ASSETS', '')
        mmc3_text = None
        for variant in ('nrom', 'mmc3'):
            if variant == 'mmc3':
                mmc3_text = padded_source(project)
                source.write_text(mmc3_text, encoding='utf-8')
            else:
                source.write_text(base_source, encoding='utf-8')
            pcode, rom = folder / (variant + '.pcode'), folder / (variant + '.nes')
            build_dir = folder / (variant + '-build')
            subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(source), str(pcode)],
                           cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
            native_8bit(config, 'nes', source, pcode, rom, build_directory=build_dir)
            image = rom.read_bytes()
            map_text = (build_dir / 'game.map').read_text(encoding='ascii')
            if variant == 'nrom':
                if len(image) != 16 + 32768 or image[:8] != b'NES\x1a\x02\x00\x01\x00':
                    raise ValueError('small game did not preserve NROM output')
            else:
                layout = validate_nes_mmc3_data(image, map_text)
                print(f'MMC3 layout: {layout}', flush=True)
            script = PLATFORM_LUA
            for token, symbol_name in (('STATE', 'maco_v1'), ('ACTIVE', 'maco_active'),
                                       ('TYPE', 'maco_type'), ('POS', 'maco_p0'),
                                       ('LEVEL', 'maco_platform_level')):
                script = script.replace(token, hex(symbol(map_text, symbol_name)))
            lua = folder / (variant + '.lua')
            lua.write_text(script, encoding='ascii')
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout',
                                     '--timeout=90', str(rom), str(lua)], cwd=ROOT,
                                    capture_output=True, text=True, errors='replace', timeout=100)
            summary = next((line for line in result.stdout.splitlines()
                            if line.startswith(('RESULT ', 'TIMEOUT '))), None)
            if result.returncode or not summary or summary.startswith('TIMEOUT '):
                raise RuntimeError(f'{variant} game failed ({result.returncode}): {summary}\n'
                                   f'{result.stdout}\n{result.stderr}')
            print(f'{variant}: {summary}', flush=True)

        # When even the pinned MMC3 window is exceeded, a pre-existing output
        # must remain intact.  The filler overflows R6 while the padded sprite
        # assets keep NROM and code-banked layouts from succeeding either.
        source.write_text(overflow_source(mmc3_text, 900), encoding='utf-8')
        pcode, output = folder / 'overflow.pcode', folder / 'overflow.nes'
        subprocess.run([str(args.compiler.resolve()), '--port', 'nes', str(source), str(pcode)],
                       cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
        sentinel = b'existing-user-output'
        output.write_bytes(sentinel)
        try:
            native_8bit(config, 'nes', source, pcode, output, build_directory=folder / 'overflow-build')
        except BuildError as error:
            if '8 KiB R6 window' not in str(error):
                raise
        else:
            raise AssertionError('oversized pinned code/data unexpectedly produced a ROM')
        if output.read_bytes() != sentinel:
            raise AssertionError('failed MMC3 export replaced the pre-existing output')
        print('overflow: rejected without replacing the existing output', flush=True)


if __name__ == '__main__':
    main()
