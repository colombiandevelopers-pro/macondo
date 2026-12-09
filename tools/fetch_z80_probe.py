#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Fetch the pinned zlib-licensed Z80 CPU used by sound-driver regression tests."""
import hashlib
import json
from pathlib import Path
import urllib.request

REVISION='7ef8776f637a6424ac615da64de6b968b06de791'
URL=f'https://raw.githubusercontent.com/floooh/chips/{REVISION}/chips/z80.h'


def main():
    root=Path(__file__).resolve().parent.parent/'.toolchain/console-ports/z80-probe'
    root.mkdir(parents=True,exist_ok=True)
    target=root/'z80.h'
    if not target.is_file():
        with urllib.request.urlopen(URL,timeout=60) as response:
            data=response.read()
        if b'Copyright (c) 2021 Andre Weissflog' not in data or b'z80_tick(' not in data:
            raise ValueError('Unexpected Z80 probe source')
        target.write_bytes(data)
    (root/'inventory.json').write_text(json.dumps({'url':URL,'revision':REVISION,
        'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'license':'zlib/libpng'},indent=2)+'\n')
    print(target)


if __name__=='__main__': main()
