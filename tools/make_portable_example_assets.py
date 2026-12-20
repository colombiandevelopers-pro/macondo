# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate explicit 16x16 variants beside each beginner/test example's assets.

Run deliberately; exporters never overwrite user artwork. Nearest-neighbour
resampling preserves pixel edges and source transparency.
"""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_console_assets import load_image
from make_platform_animations import write_bmp

ROOT = Path(__file__).resolve().parent.parent


def variant(source, destination, size=16, palette=None):
    image = load_image(ROOT / source)
    h, w = len(image), len(image[0])
    rows = [[image[min(h-1, y*h//size)][min(w-1, x*w//size)][:3] for x in range(size)] for y in range(size)]
    if palette:
        rows = [[p if tuple(p) == (255, 0, 255) else min(palette, key=lambda c: sum((c[i]-p[i])**2 for i in range(3))) for p in row] for row in rows]
    path = ROOT / destination
    path.parent.mkdir(parents=True, exist_ok=True)
    write_bmp(path, rows)


def main():
    for name in ('ship', 'laser', 'enemy', 'explosion'):
        variant(f'assets/sprites/{name}.bmp', f'examples/beginner/ship/assets/16/{name}.bmp')
    for name in ('player', 'enemy', 'stars', 'life'):
        variant(f'examples/beginner/native_8bit_game/assets/{name}.bmp', f'examples/beginner/native_8bit_game/assets/16/{name}.bmp')
    shared = {'hero_idle': 'hero_idle', 'hero_walk1': 'hero_walk1', 'hero_walk2': 'hero_walk2',
              'enemy1': 'blob_walk1', 'enemy2': 'blob_walk2', 'coin1': 'gem0', 'coin2': 'gem2'}
    for example in ('examples/beginner/sprite_showcase', 'examples/test/benchmark'):
        for dest, name in shared.items():
            variant(f'examples/beginner/platform8bitcolor/assets/{name}.bmp', f'{example}/assets/16/{dest}.bmp')
    for name in ('flip_arrow', 'star', 'gem', 'spark'):
        variant(f'examples/beginner/sprite_showcase/assets/{name}.bmp', f'examples/beginner/sprite_showcase/assets/16/{name}.bmp', palette=((16,16,16),(255,255,255),(216,120,0)))
    for name in ('tile_a', 'tile_b'):
        variant(f'examples/test/benchmark/assets/{name}.bmp', f'examples/test/benchmark/assets/16/{name}.bmp')
    tones = {'laser.m8t': '880 2\n660 2\n440 2\n', 'explosion.m8t': '160 3\n100 3\n64 4\n'}
    for example in ('examples/beginner/ship', 'examples/test/console_audio_smoke', 'examples/test/benchmark', 'examples/beginner/sprite_showcase'):
        assets = ROOT / example / 'assets'
        assets.mkdir(parents=True, exist_ok=True)
        for name, text in tones.items():
            (assets / name).write_text(text, encoding='ascii')
        (assets / 'theme.m8t').write_bytes((ROOT / 'examples/beginner/platform8bitcolor/assets/theme.m8t').read_bytes())


if __name__ == '__main__':
    main()
