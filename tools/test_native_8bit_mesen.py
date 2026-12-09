#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Build the native smoke example and verify its WORLD result in Mesen 2."""
import argparse
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mesen', required=True, type=Path, help='Path to Mesen 2 executable')
    parser.add_argument('--compiler', type=Path, default=ROOT / 'macoc.exe')
    args = parser.parse_args()
    mesen, compiler = args.mesen.resolve(), args.compiler.resolve()
    source = ROOT / 'examples/native_8bit_smoke/main.maco'
    with tempfile.TemporaryDirectory(prefix='maco-mesen-', dir=ROOT / 'build') as name:
        temp = Path(name)
        for port in ('gb', 'nes'):
            rom = temp / f'smoke.{port}'
            subprocess.run([str(compiler), '--port', port, str(source), str(rom)], cwd=ROOT, check=True)
            mapfile = (ROOT / 'build/exports' / port / 'game.map').read_text(encoding='ascii')
            pattern = r'^_INITIALIZED\s+([0-9A-Fa-f]+)' if port == 'gb' else r'^DATA\s+([0-9A-Fa-f]+)'
            match = re.search(pattern, mapfile, re.MULTILINE)
            if not match:
                raise RuntimeError(f'Cannot locate initialized variables in {port} link map')
            address = int(match.group(1), 16)
            memory = 'gameboyMemory' if port == 'gb' else 'nesMemory'
            script = temp / f'{port}.lua'
            script.write_text(f'''local frames = 0
emu.addEventCallback(function()
  frames = frames + 1
  if frames == 120 then
    local value = emu.read16({address}, emu.memType.{memory})
    emu.log("{port} WORLD value: " .. value)
    if value == 8 then emu.stop(0) else emu.stop(1) end
  end
end, emu.eventType.endFrame)
''', encoding='ascii')
            subprocess.run([str(mesen), '--testrunner', '--enableStdout', '--timeout=15', str(rom), str(script)],
                           cwd=ROOT, check=True, timeout=25)
            print(f'{port.upper()}: 120 frames, WORLD score = 8', flush=True)


if __name__ == '__main__':
    main()
