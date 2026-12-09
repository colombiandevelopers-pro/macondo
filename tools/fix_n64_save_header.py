#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Declare the native port's 4-kilobit EEPROM in the Advanced Homebrew Header."""
from pathlib import Path
import sys


def fix(path):
    path=Path(path)
    data=bytearray(path.read_bytes())
    if len(data)<64 or data[:4]!=b'\x80\x37\x12\x40':
        raise ValueError('Expected a big-endian .z64 ROM')
    data[0x3c:0x3e]=b'ED'
    data[0x3f]=0x10
    path.write_bytes(data)


if __name__=='__main__':
    fix(sys.argv[1])
