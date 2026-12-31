#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Encode WAV sound/music assets to BRR and emit a PVSnesLib audio table."""

import argparse
import struct
import subprocess
import wave
from pathlib import Path

from pack_rom_resources import find_assets, resolve

SOUND_ASSET_TYPE = 2
MUSIC_ASSET_TYPE = 6
MAX_AUDIO_ASSETS = 16
TARGET_SAMPLE_RATE = 8000
MAX_LOROM_BANK_BYTES = 32760  # 3640 BRR blocks; safely fits a 32 KiB LoROM bank


def prepare_wav(source_path: Path, destination: Path):
    with wave.open(str(source_path), "rb") as source:
        channels = source.getnchannels()
        sample_width = source.getsampwidth()
        sample_rate = source.getframerate()
        frame_count = source.getnframes()
        raw = source.readframes(frame_count)

    samples = []
    frame_bytes = channels * sample_width
    for frame in range(frame_count):
        start = frame * frame_bytes
        channel_values = []
        for channel in range(channels):
            at = start + channel * sample_width
            if sample_width == 1:
                value = (raw[at] - 128) << 8
            else:
                value = struct.unpack_from("<h", raw, at)[0]
            channel_values.append(value)
        samples.append(sum(channel_values) // channels)

    target_count = max(1, (frame_count * TARGET_SAMPLE_RATE + sample_rate - 1) // sample_rate)
    converted = bytearray(target_count)
    for index in range(target_count):
        position = index * sample_rate / TARGET_SAMPLE_RATE
        left = min(frame_count - 1, int(position))
        right = min(frame_count - 1, left + 1)
        fraction = position - left
        value = round(samples[left] + (samples[right] - samples[left]) * fraction)
        converted[index] = max(0, min(255, 128 + (value >> 8)))

    with wave.open(str(destination), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(1)
        output.setframerate(TARGET_SAMPLE_RATE)
        output.writeframes(converted)


def synthesize_m8t(source_path: Path, destination: Path):
    """Render a .m8t tone list (Hz, frames at 60 Hz) as an 8 kHz square wave."""
    samples = bytearray()
    for line in source_path.read_text(encoding="ascii").splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        frequency, frames = map(int, line.split())
        count = frames * TARGET_SAMPLE_RATE // 60
        for index in range(count):
            if frequency:
                high = (index * frequency * 2 // TARGET_SAMPLE_RATE) % 2 == 0
                samples.append(128 + 40 if high else 128 - 40)
            else:
                samples.append(128)
    if not samples:
        raise ValueError(f"empty .m8t audio: {source_path}")
    # BRR blocks hold 16 samples; an unaligned loop makes snesbrr unroll it.
    samples.extend(b"\x80" * (-len(samples) % 16))
    with wave.open(str(destination), "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(1)
        output.setframerate(TARGET_SAMPLE_RATE)
        output.writeframes(bytes(samples))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("snesbrr", type=Path)
    args = parser.parse_args()

    assets = []
    for kind_name, asset_id, relative_path in find_assets(args.source, 'snes'):
        kind = SOUND_ASSET_TYPE if kind_name == "sound" else MUSIC_ASSET_TYPE if kind_name == "music" else 0
        path = resolve(args.source, relative_path)
        if kind not in (SOUND_ASSET_TYPE, MUSIC_ASSET_TYPE) or path.suffix.lower() not in (".wav", ".m8t"):
            continue
        if not path.is_file():
            raise FileNotFoundError(f"missing SNES audio asset: {path}")
        if path.suffix.lower() == ".m8t":
            assets.append((asset_id, kind, path, 4))
            continue
        with wave.open(str(path), "rb") as source:
            if source.getnchannels() not in (1, 2) or source.getsampwidth() not in (1, 2):
                raise ValueError(f"SNES audio expects 8/16-bit mono or stereo WAV: {path}")
            if source.getnframes() == 0:
                raise ValueError(f"empty WAV file: {path}")
        assets.append((asset_id, kind, path, 4))
    if len(assets) > MAX_AUDIO_ASSETS:
        raise ValueError(f"SNES audio table supports at most {MAX_AUDIO_ASSETS} WAV assets")

    # Text/save-only games have a valid empty audio table.
    work_dir = args.output.resolve().parent / "snes_audio_brr"
    work_dir.mkdir(parents=True, exist_ok=True)
    arrays = []
    for index, (asset_id, kind, path, pitch) in enumerate(assets):
        brr_path = work_dir / f"audio_{index}_{path.stem}.brr"
        prepared_path = work_dir / f"audio_{index}_{path.stem}.wav"
        if path.suffix.lower() == ".m8t":
            synthesize_m8t(path, prepared_path)
        else:
            prepare_wav(path, prepared_path)
        command = [str(args.snesbrr.resolve()), "-e"]
        if kind == MUSIC_ASSET_TYPE:
            command.extend(("-l", "0"))
        command.extend((str(prepared_path), str(brr_path)))
        subprocess.run(command, check=True)
        encoded = brr_path.read_bytes()
        if not encoded or len(encoded) % 9 or len(encoded) > 0xFFFF:
            raise ValueError(f"invalid or oversized BRR data generated for {path}")
        arrays.append((asset_id, kind, pitch, path.stem, encoded))

    region_blocks = (sum(len(data) for _, _, _, _, data in arrays) + 255) // 256
    if region_blocks > 255:
        raise ValueError("combined SNES BRR samples exceed the SPC700 sound-memory region")

    lines = [
        "#pragma once",
        "#include <stdint.h>",
        "",
        "#define MACONDO_SNES_AUDIO_REGION_BLOCKS " + str(region_blocks) + "u",
        "typedef struct { uint16_t id; uint16_t length; uint8_t type; uint8_t pitch; const uint8_t* data; uint16_t part_len; const uint8_t* data2; } MacondoSnesAudioInfo;",
        "",
    ]
    data_lines = []
    asm_lines = ["; Auto-generated SNES BRR audio sections (split per LoROM 32 KiB bank).", ""]
    chunks = []
    for index, (_asset_id, _kind, _pitch, _name, data) in enumerate(arrays):
        symbol = f"macondo_snes_audio_{index}"
        lines.append(f"extern const uint8_t {symbol}[{len(data)}];")
        part1 = data[:MAX_LOROM_BANK_BYTES]
        part2 = data[MAX_LOROM_BANK_BYTES:]
        sym2 = f"{symbol}_p2" if part2 else "0"
        if part2:
            data_lines.append(f"extern const uint8_t {sym2}[{len(part2)}];")
        chunks.append((symbol, len(part1), sym2))
        parts = [(symbol, part1)] + ([(sym2, part2)] if part2 else [])
        for part_sym, part_bytes in parts:
            asm_lines.append(f'.SECTION ".rodata.{part_sym}" SUPERFREE')
            asm_lines.append(f"{part_sym}:")
            for offset in range(0, len(part_bytes), 16):
                asm_lines.append("    .db " + ",".join(f"${value:02x}" for value in part_bytes[offset:offset + 16]))
            asm_lines.append(".ENDS")
            asm_lines.append("")
    if any(part2_sym != "0" for _, _, part2_sym in chunks):
        data_lines.append("")
    lines.extend(["", f"extern const MacondoSnesAudioInfo macondo_snes_audio[{max(1, len(arrays))}];"])
    data_lines.append(f"const MacondoSnesAudioInfo macondo_snes_audio[{max(1, len(arrays))}] = {{")
    if not arrays:
        data_lines.append('    {0, 0, 0, 0, 0, 0, 0},')
    for index, (asset_id, kind, pitch, _name, data) in enumerate(arrays):
        symbol, part1_len, sym2 = chunks[index]
        data_lines.append(f"    {{{asset_id}, {len(data)}, {kind}, {pitch}, {symbol}, {part1_len}, {sym2}}},")
    data_lines.extend(["};", ""])
    lines.extend([f"#define MACONDO_SNES_AUDIO_COUNT {len(arrays)}", ""])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines), encoding="ascii")
    data_path = args.output.with_name("game_snes_audio_data.inc")
    data_path.write_text("\n".join(data_lines), encoding="ascii")
    asm_path = args.output.with_name("game_snes_audio_data.asm")
    asm_path.write_text("\n".join(asm_lines), encoding="ascii")


if __name__ == "__main__":
    main()
