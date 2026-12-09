#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Convert declared PCM WAV assets to PlayStation SPU ADPCM samples."""

import argparse
import struct
import wave
from pathlib import Path

from pack_rom_resources import find_assets, resolve
from audio_decode import pcm_source

SPU_RAM_START = 0x1010  # Capture buffers and the SDK's dummy sample precede this.
SPU_RAM_END = 0x80000
TYPES = {"sound": 2, "music": 6}


def read_wav(path):
    with wave.open(str(path), "rb") as wav:
        channels, width, rate, count = (wav.getnchannels(), wav.getsampwidth(),
                                        wav.getframerate(), wav.getnframes())
        if channels not in (1, 2) or width not in (1, 2) or not 1 <= rate <= 44100 or not count:
            raise ValueError(f"PS1 audio requires nonempty 8/16-bit mono/stereo PCM WAV at 1-44100 Hz: {path}")
        data = wav.readframes(count)
        if len(data) != count * channels * width:
            raise ValueError(f"Truncated PCM WAV: {path}")
    samples = []
    for frame in range(count):
        values = []
        for channel in range(channels):
            offset = (frame * channels + channel) * width
            values.append((data[offset] - 128) << 8 if width == 1 else
                          struct.unpack_from("<h", data, offset)[0])
        samples.append(sum(values) // channels)
    return rate, samples


def encode_adpcm(samples, loop):
    """Use predictor 0: independent 28-sample blocks, with SPU loop flags."""
    block_count = (len(samples) + 27) // 28
    output = bytearray()
    for block_index in range(block_count):
        block = samples[block_index * 28:(block_index + 1) * 28]
        block += [0] * (28 - len(block))
        # SPU decoder: signed nibble * 2^(12-shift), with shift in 0..12.
        low, high = min(block), max(block)
        shift = 12
        while shift and (high > (7 << (12 - shift)) or low < -(8 << (12 - shift))):
            shift -= 1
        step = 1 << (12 - shift)
        nibbles = [max(-8, min(7, round(value / step))) & 15 for value in block]
        flags = (4 if loop and block_index == 0 else 0)
        if block_index == block_count - 1:
            flags |= 3 if loop else 1
        output.extend((shift, flags))
        output.extend(nibbles[i] | (nibbles[i + 1] << 4) for i in range(0, 28, 2))
    # Non-looping voices jump here after their end flag. A silent repeating block
    # also avoids audible garbage on hardware that keeps fetching after key-off.
    if not loop:
        output.extend(bytes((0, 7)) + bytes(14))
    # DMA transfers read complete 64-byte blocks; keep padding inside the array.
    output.extend(bytes((-len(output)) % 64))
    return bytes(output)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assets = []
    seen = set()
    address = SPU_RAM_START
    for kind, asset_id, relative_path in find_assets(args.source, 'ps1'):
        if kind not in TYPES:
            continue
        if (kind, asset_id) in seen:
            raise ValueError(f"duplicate PS1 {kind} asset ID: {asset_id}")
        seen.add((kind, asset_id))
        path = resolve(args.source, relative_path)
        with pcm_source(path, 'ps1') as decoded:
            rate, samples = read_wav(decoded)
        encoded = encode_adpcm(samples, kind == "music")
        if len(encoded) > SPU_RAM_END - SPU_RAM_START:
            raise ValueError(f"PS1 audio asset exceeds available SPU RAM: {path}")
        silent_offset = ((len(samples) + 27) // 28) * 16 if kind == "sound" else 0
        frames = (len(samples) * 60 + rate - 1) // rate + 2 if kind == "sound" else 0
        assets.append((asset_id, TYPES[kind], rate, address, silent_offset, frames, encoded))
        address += len(encoded)

    lines = ["#pragma once", "#include <stdint.h>", "",
             "typedef struct { uint16_t id; uint8_t type; uint16_t pitch; uint32_t size; uint32_t loop_offset; uint32_t frames; uint32_t offset; } MacondoPs1Audio;", ""]
    archive = bytearray()
    offsets = []
    for _, _, _, _, _, _, data in assets:
        offsets.append(len(archive))
        archive.extend(data)
        archive.extend(bytes((-len(archive)) % 2048))
    # A dummy entry keeps the header valid for games with no audio assets.
    lines.append(f"static const MacondoPs1Audio macondo_ps1_audio[{max(1, len(assets))}] = {{")
    for index, (asset_id, kind, rate, _sample_address, silent_offset, frames, data) in enumerate(assets):
        lines.append(f"    {{{asset_id}, {kind}, {rate * 4096 // 44100}, {len(data)}, {silent_offset}, {frames}, {offsets[index]}}},")
    if not assets:
        lines.append("    {0},")
    lines.extend(["};", f"#define MACONDO_PS1_AUDIO_COUNT {len(assets)}", ""])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    (args.output.parent / 'ps1_audio.dat').write_bytes(archive or bytes(2048))
    args.output.write_text("\n".join(lines), encoding="ascii")
    print(f"Encoded {len(assets)} PS1 audio assets ({address - SPU_RAM_START} bytes total)")


if __name__ == "__main__":
    main()
