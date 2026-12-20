# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build and exercise an embedded desktop export without loose resources."""
import argparse
import random
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

from make_platform_animations import write_bmp

ROOT = Path(__file__).resolve().parent.parent


def make_archive_fixture(folder):
    source_dir = ROOT / 'examples/beginner/native_8bit_game'
    game = folder / 'game'
    shutil.copytree(source_dir, game)
    source = game / 'main.maco'
    text = source.read_text(encoding='utf-8')
    text = text.replace('ASSET sprite SPR_ENEMY "assets/enemy.bmp";',
                        'ASSET sprite SPR_ENEMY "assets/player_duplicate.bmp";')
    text = text.replace('ASSET sprite SPR_STARS "assets/stars.bmp";',
                        'ASSET sprite SPR_STARS "assets/stars_random.bmp";')
    text = text.replace('ASSET music MUSIC_THEME "assets/music.wav";',
                        'ASSET music MUSIC_THEME "assets/music.m8t";')
    text = text.replace('ASSET sound SFX_HIT "assets/hit.wav";',
                        'ASSET sound SFX_HIT "assets/hit.wav";\nASSET sound 99 "unused.wav";')
    source.write_text(text, encoding='utf-8')
    shutil.copy2(game / 'assets' / 'player.bmp', game / 'assets' / 'player_duplicate.bmp')
    rng = random.Random(0x4D41434F)
    pixels = [[(rng.randrange(256), rng.randrange(256), rng.randrange(256))
               for _ in range(300)] for _ in range(100)]
    write_bmp(game / 'assets' / 'stars_random.bmp', pixels)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    parser.add_argument('--runner', type=Path, default=ROOT / 'build/test-desktop-bundle.exe')
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='maco-bundle-test-', dir=ROOT / 'build') as name:
        folder = Path(name)
        source = make_archive_fixture(folder)
        exe = folder / 'game.exe'
        subprocess.run([str(args.compiler.resolve()), '--port', 'windows',
                        str(source.resolve()), str(exe)], cwd=ROOT, check=True)
        # The runner reads the archive and tests runtime loading; no source directory
        # is supplied to the resource resolver, so successes must come from the bundle.
        # hal_init should also clean a uniquely named orphan from a dead process.
        orphan = Path(tempfile.gettempdir()) / f'maco-music-4294967294-{uuid.uuid4().hex}.wav'
        orphan.write_bytes(b'orphan')
        try:
            subprocess.run([str(args.runner.resolve()), str(exe)], cwd=ROOT, check=True)
            if orphan.exists():
                raise AssertionError('stale music temp file was not removed at startup')
        finally:
            orphan.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
