#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Give each source game a stable, separate BIOS memory-card filename."""
import argparse
import zlib
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument('source', type=Path)
parser.add_argument('output', type=Path)
args = parser.parse_args()
root = Path(__file__).resolve().parent.parent
source = args.source.resolve()
try:
    identity = source.relative_to(root).as_posix().lower()
except ValueError:
    identity = source.as_posix().lower()
key = zlib.crc32(identity.encode('utf-8'))
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(f'#pragma once\n#define MACONDO_PS1_SAVE_PATH "bu00:BAMACONDO{key:08X}"\n', encoding='ascii')
