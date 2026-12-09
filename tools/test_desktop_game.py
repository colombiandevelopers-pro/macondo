# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise the editor's exact source -> P-code -> runtime resource path."""
import argparse
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GAME = ROOT / 'examples/native_8bit_game'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    parser.add_argument('--runner', type=Path, default=ROOT / 'build/test-desktop-game.exe')
    parser.add_argument('--chess-runner', type=Path, default=ROOT / 'build/test-desktop-chess.exe')
    args = parser.parse_args()
    # Match the IDE: P-code sits beside the source, runtime cwd is engine root.
    for game, runner in ((GAME, args.runner), (ROOT / 'examples/chess', args.chess_runner)):
        with tempfile.NamedTemporaryFile(prefix='.maco-resource-test-', suffix='.pcode', dir=game, delete=False) as file:
            pcode = Path(file.name)
        try:
            subprocess.run([str(args.compiler.resolve()), str(game / 'main.maco'), str(pcode)], cwd=ROOT, check=True)
            subprocess.run([str(runner.resolve()), str(pcode)], cwd=ROOT, check=True)
        finally:
            pcode.unlink(missing_ok=True)


if __name__ == '__main__':
    main()
