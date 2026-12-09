# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Small byte-oriented LZSS used by the tight-ROM native console exports.

The format is deliberately simple so the 6502/Z80/GBZ80 decoders stay tiny:

  * a control byte 0..127 starts a literal run of ``control + 1`` bytes;
  * a control byte 128..255 starts a match of ``(control & 127) + 3`` bytes
    (3..130) and is followed by one offset byte (1..255).

Each block is independent and writes at most 256 bytes, which lets a console
expand one block into a small static buffer and then copy it to VRAM.  Blocks
also work as a complete resource when the caller can afford a RAM destination.
"""
from __future__ import annotations

MAX_OFFSET = 255
MAX_MATCH = 130
MIN_MATCH = 3
BLOCK_SIZE = 256


def compress_block(data: bytes) -> bytes:
    """Compress one independent block (the decoder starts with no history)."""
    data = bytes(data)
    size = len(data)
    if not size:
        return b''
    positions = {}
    for index in range(size - MIN_MATCH + 1):
        positions.setdefault(data[index:index + MIN_MATCH], []).append(index)

    out = bytearray()
    literals = bytearray()

    def flush_literals():
        while literals:
            count = min(128, len(literals))
            out.append(count - 1)
            out.extend(literals[:count])
            del literals[:count]

    index = 0
    while index < size:
        best_length, best_offset = 0, 0
        if index + MIN_MATCH <= size:
            candidates = positions.get(data[index:index + MIN_MATCH], ())
            for candidate in reversed(candidates):
                if candidate >= index:
                    continue
                if index - candidate > MAX_OFFSET:
                    break
                length = MIN_MATCH
                limit = min(MAX_MATCH, size - index)
                while length < limit and data[candidate + length] == data[index + length]:
                    length += 1
                if length > best_length:
                    best_length, best_offset = length, index - candidate
                    if length == limit:
                        break
        if best_length >= MIN_MATCH:
            flush_literals()
            out.append(0x80 | (best_length - MIN_MATCH))
            out.append(best_offset)
            index += best_length
        else:
            literals.append(data[index])
            index += 1
    flush_literals()
    return bytes(out)


def decompress_block(data: bytes, output_length: int) -> bytes:
    """Decode one block. Used by tests and by build-time validation."""
    data = bytes(data)
    out = bytearray()
    index = 0
    while index < len(data) and len(out) < output_length:
        control = data[index]
        index += 1
        if control & 0x80:
            if index >= len(data):
                raise ValueError('truncated LZ match')
            offset = data[index]
            index += 1
            if not 1 <= offset <= len(out):
                raise ValueError(f'invalid LZ offset {offset}')
            length = min((control & 0x7f) + MIN_MATCH, output_length - len(out))
            for _ in range(length):
                out.append(out[-offset])
        else:
            length = min(control + 1, output_length - len(out))
            if index + length > len(data):
                raise ValueError('truncated LZ literal run')
            out.extend(data[index:index + length])
            index += length
    if len(out) != output_length:
        raise ValueError(f'LZ block produced {len(out)} of {output_length} bytes')
    return bytes(out)


def compress_chunks(data: bytes, chunk_size: int = BLOCK_SIZE):
    """Return ``(blob, chunks)``; each chunk is ``(offset, packed_len, out_len)``."""
    if chunk_size < 1 or chunk_size > 0xffff:
        raise ValueError('invalid compression chunk size')
    data = bytes(data)
    blob = bytearray()
    chunks = []
    for start in range(0, len(data), chunk_size):
        raw = data[start:start + chunk_size]
        packed = compress_block(raw)
        chunks.append((len(blob), len(packed), len(raw)))
        blob.extend(packed)
    return bytes(blob), chunks


def worth_compressing(raw_size: int, blob: bytes, chunks) -> bool:
    """Only spend ROM on a compressed resource when the total really shrinks."""
    return bool(chunks) and len(blob) + 6 * len(chunks) + 6 < raw_size
