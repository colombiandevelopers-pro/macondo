# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Exercise automatic NROM/MMC3 data-only selection and gameplay in Mesen.

All generated sources, maps and ROMs stay in a temporary directory. The large
fixture deliberately declares extra sprites so NROM PRG overflows while the
MMC3 graphics bank fits. Code banking is not covered by this test.
"""
import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from build_port import BuildError, Config, native_8bit, validate_nes_mmc3_data
from test_nes_visual_mesen import PLATFORM_LUA, symbol

ROOT = Path(__file__).resolve().parent.parent
SOURCE_DIR = ROOT / 'examples/beginner/platform8bitcolor'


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
        project = folder / 'project'
        shutil.copytree(SOURCE_DIR, project)
        source = project / 'main.maco'
        original = source.read_text(encoding='utf-8')
        for variant in ('nrom', 'mmc3'):
            if variant == 'mmc3':
                extra = ''.join(f'ASSET sprite {ident} "assets/hero_idle.bmp";\n' for ident in range(32, 62))
                anchor = '#endif\n// ASSET selection happens before compilation:'
                if original.count(anchor) != 1:
                    raise ValueError('example asset insertion anchor changed')
                source.write_text(original.replace(anchor, '#endif\n' + extra + '// ASSET selection happens before compilation:'), encoding='utf-8')
            else:
                source.write_text(original, encoding='utf-8')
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
                                       ('TYPE', 'maco_type'), ('POS', 'maco_p0'), ('LEVEL', 'maco_platform_level')):
                script = script.replace(token, hex(symbol(map_text, symbol_name)))
            lua = folder / (variant + '.lua')
            lua.write_text(script, encoding='ascii')
            result = subprocess.run([str(args.mesen.resolve()), '--testrunner', '--enableStdout', '--timeout=90',
                                     str(rom), str(lua)], cwd=ROOT, capture_output=True, text=True,
                                    errors='replace', timeout=100)
            summary = next((line for line in result.stdout.splitlines()
                            if line.startswith(('RESULT ', 'TIMEOUT '))), None)
            if result.returncode or not summary or summary.startswith('TIMEOUT '):
                raise RuntimeError(f'{variant} game failed ({result.returncode}): {summary}\n'
                                   f'{result.stdout}\n{result.stderr}')
            print(f'{variant}: {summary}', flush=True)

        # When even the pinned MMC3 window is exceeded, a pre-existing output
        # must remain intact. The sprite pool is already at its 64-entry limit,
        # so R6 is filled with a long string literal (generated code keeps
        # literals in GAMEDATA).
        extra = ''.join(f'ASSET sprite {ident} "assets/hero_idle.bmp";\n' for ident in range(32, 87))
        anchor = '#endif\n// ASSET selection happens before compilation:'
        text = original.replace(anchor, '#endif\n' + extra + '// ASSET selection happens before compilation:')
        start = text.index('ENTITY Controller {')
        marker = 'ON_UPDATE {'
        position = text.index(marker, start) + len(marker)
        filler = ''.join(f'            draw_text("{"ABC"[chunk] * 280}", 0, 0);\n' for chunk in range(3))
        text = text[:position] + (f'\n        if (score == 65000) {{\n{filler}        }}\n') + text[position:]
        source.write_text(text, encoding='utf-8')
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
