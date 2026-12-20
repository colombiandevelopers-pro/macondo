#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Portable asset packager and hardware diagnostician.

All heavy work happens at build time on the PC: corruption checks, flip-aware
tile deduplication, palette merging/quantisation, adaptive compression and
hardware-budget validation. The packager first TRIES to convert a resource to
fit the port; only when no valid representation exists does it report an error.

Packed cells use one shared 16-bit layout::

    tile_index | (flip_x << 8) | (flip_y << 9)

``tile_index`` is 8 bits (a NES pattern table holds 256 tiles) and the two flip
bits describe the orientation of that tile. NES backgrounds resolve the flips
at build time because the PPU cannot mirror nametable tiles; sprites keep them
and hand them to OAM, which flips in hardware.

Usage:
  python tools/maco_asset_pipeline.py --port nes --sheet <tiles.png> --out <dir>
  python tools/maco_asset_pipeline.py --port <port|all> --source <main.maco> --out <dir>
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_ps1_graphics_header import load_image  # noqa: E402
from make_native_8bit_assets import quantize as native_quantize  # noqa: E402


class AssetPipelineError(Exception):
    """Fatal contract violation detected before invoking any console SDK."""


# Shared map-cell layout: bits 0-7 tile index, bit 8 flip X, bit 9 flip Y.
GID_TILE_MASK = 0x00FF
GID_FLIP_X = 0x0100
GID_FLIP_Y = 0x0200
GID_MASK = GID_TILE_MASK | GID_FLIP_X | GID_FLIP_Y


def pack_gid(tile_index, flip_x=False, flip_y=False):
    """Encode one map cell as ``tile_index | (flip_x << 8) | (flip_y << 9)``."""
    if not 0 <= tile_index <= GID_TILE_MASK:
        raise AssetPipelineError(
            f"[GID_RANGE] tile index {tile_index} does not fit in 8 bits")
    return tile_index | (GID_FLIP_X if flip_x else 0) | (GID_FLIP_Y if flip_y else 0)


def unpack_gid(cell):
    """Return ``(tile_index, flip_x, flip_y)`` for one packed map cell."""
    if not 0 <= cell <= GID_MASK:
        raise AssetPipelineError(
            f"[GID_RANGE] map cell 0x{cell:04x} is outside the 10-bit format")
    return cell & GID_TILE_MASK, bool(cell & GID_FLIP_X), bool(cell & GID_FLIP_Y)


@dataclass(frozen=True)
class HardwareProfile:
    port: str
    arch_bits: int
    view: Tuple[int, int]
    bg_tiles_max: int
    sprite_tiles_max: int
    bpp: int
    colors_per_tile_max: int
    bg_palettes_max: int
    sprite_palettes_max: int
    hw_tile_flip: bool
    sprite_index_bits: int
    gid_index_mask: int
    sprites_per_frame: int
    sprites_per_line: int
    vblank_dma_bytes: int
    patch_queue_max: int
    supported_compression: Tuple[str, ...]
    rom_alignment: int
    c_defines: Dict[str, str] = field(default_factory=dict)


# Single source of truth: the same numbers the ports' C code and .maco #if
# conditions must agree with. NES is the prototype target; GB/Genesis are kept
# for reference so the table can grow port by port.
PROFILES: Dict[str, HardwareProfile] = {
    "nes": HardwareProfile(
        port="nes", arch_bits=8, view=(256, 240),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=4, sprite_palettes_max=4, hw_tile_flip=True,
        sprite_index_bits=8, gid_index_mask=0x03FF, sprites_per_frame=64,
        sprites_per_line=8, vblank_dma_bytes=2048, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_NES": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint16_t"}),
    "gb": HardwareProfile(
        port="gb", arch_bits=8, view=(160, 144),
        # GB/GBC share one 256-tile 8-bit pattern index space (+1 reserved).
        bg_tiles_max=255, sprite_tiles_max=255, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=1, sprite_palettes_max=2, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=40,
        sprites_per_line=10, vblank_dma_bytes=160, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_GB": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "gbc": HardwareProfile(
        port="gbc", arch_bits=8, view=(160, 144),
        bg_tiles_max=255, sprite_tiles_max=255, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=8, sprite_palettes_max=8, hw_tile_flip=True,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=40,
        sprites_per_line=10, vblank_dma_bytes=320, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_GBC": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "sms": HardwareProfile(
        port="sms", arch_bits=8, view=(256, 192),
        bg_tiles_max=255, sprite_tiles_max=255, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=True,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=64,
        sprites_per_line=8, vblank_dma_bytes=512, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_SMS": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "gg": HardwareProfile(
        port="gg", arch_bits=8, view=(160, 144),
        bg_tiles_max=255, sprite_tiles_max=255, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=True,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=64,
        sprites_per_line=8, vblank_dma_bytes=512, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_GG": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "pce": HardwareProfile(
        port="pce", arch_bits=8, view=(256, 224),
        bg_tiles_max=448, sprite_tiles_max=512, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x07FF, sprites_per_frame=64,
        sprites_per_line=16, vblank_dma_bytes=2048, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_PCE": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "ngpc": HardwareProfile(
        port="ngpc", arch_bits=8, view=(160, 152),
        # NGPC shares 512 tiles of Character RAM between BG and sprites.
        bg_tiles_max=512, sprite_tiles_max=512, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x01FF, sprites_per_frame=64,
        sprites_per_line=64, vblank_dma_bytes=1024, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_NGPC": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "gba": HardwareProfile(
        port="gba", arch_bits=32, view=(240, 160),
        bg_tiles_max=448, sprite_tiles_max=1024, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x03FF, sprites_per_frame=128,
        sprites_per_line=128, vblank_dma_bytes=16384, patch_queue_max=64,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_GBA": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "c64": HardwareProfile(
        port="c64", arch_bits=8, view=(320, 200),
        bg_tiles_max=256, sprite_tiles_max=32, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=8, vblank_dma_bytes=256, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_C64": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "vic20": HardwareProfile(
        port="vic20", arch_bits=8, view=(176, 184),
        # VIC-20 shares one 256-character set between BG and sprites.
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=8, vblank_dma_bytes=128, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_VIC20": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "wswan": HardwareProfile(
        port="wswan", arch_bits=16, view=(224, 144),
        bg_tiles_max=512, sprite_tiles_max=512, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x01FF, sprites_per_frame=128,
        sprites_per_line=32, vblank_dma_bytes=1024, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_WSWAN": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "atari8": HardwareProfile(
        port="atari8", arch_bits=8, view=(160, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=1, sprite_palettes_max=4, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=4, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_ATARI8": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "atari5200": HardwareProfile(
        port="atari5200", arch_bits=8, view=(160, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=1, sprite_palettes_max=4, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=4, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_ATARI5200": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "atari7800": HardwareProfile(
        port="atari7800", arch_bits=8, view=(160, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=8, sprite_palettes_max=8, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=32,
        sprites_per_line=16, vblank_dma_bytes=512, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_ATARI7800": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "lynx": HardwareProfile(
        port="lynx", arch_bits=8, view=(160, 102),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=True,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=64,
        sprites_per_line=64, vblank_dma_bytes=512, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_LYNX": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "apple2": HardwareProfile(
        port="apple2", arch_bits=8, view=(280, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=8, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_APPLE2": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "bbc": HardwareProfile(
        port="bbc", arch_bits=8, view=(320, 256),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=8, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_BBC": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "msx": HardwareProfile(
        port="msx", arch_bits=8, view=(256, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=32,
        sprites_per_line=4, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_MSX": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "zx": HardwareProfile(
        port="zx", arch_bits=8, view=(256, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=8, sprite_palettes_max=8, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=8,
        sprites_per_line=8, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_ZX": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "cpc": HardwareProfile(
        port="cpc", arch_bits=8, view=(160, 200),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=1, sprite_palettes_max=1, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=16,
        sprites_per_line=8, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_CPC": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "ngp": HardwareProfile(
        port="ngp", arch_bits=8, view=(160, 152),
        bg_tiles_max=512, sprite_tiles_max=512, bpp=2, colors_per_tile_max=4,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x01FF, sprites_per_frame=64,
        sprites_per_line=64, vblank_dma_bytes=1024, patch_queue_max=64,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_NGP": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "sg1000": HardwareProfile(
        port="sg1000", arch_bits=8, view=(256, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=32,
        sprites_per_line=4, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_SG1000": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "coleco": HardwareProfile(
        port="coleco", arch_bits=8, view=(256, 192),
        bg_tiles_max=256, sprite_tiles_max=256, bpp=1, colors_per_tile_max=2,
        bg_palettes_max=16, sprite_palettes_max=16, hw_tile_flip=False,
        sprite_index_bits=8, gid_index_mask=0x00FF, sprites_per_frame=32,
        sprites_per_line=4, vblank_dma_bytes=256, patch_queue_max=0,
        supported_compression=("NONE", "RLE"), rom_alignment=16,
        c_defines={"MACONDO_COLECO": "1", "MACO_SPRITE_IDX_T": "uint8_t",
                   "MACO_GID_T": "uint8_t"}),
    "dreamcast": HardwareProfile(
        port="dreamcast", arch_bits=32, view=(640, 480),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=2048,
        c_defines={"MACONDO_DREAMCAST": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "saturn": HardwareProfile(
        port="saturn", arch_bits=32, view=(320, 224),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=2048,
        c_defines={"MACONDO_SATURN": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "n64": HardwareProfile(
        port="n64", arch_bits=32, view=(320, 240),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=64,
        c_defines={"MACONDO_N64": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "neogeo": HardwareProfile(
        port="neogeo", arch_bits=16, view=(320, 224),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=381,
        sprites_per_line=96, vblank_dma_bytes=16384, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=32,
        c_defines={"MACONDO_NEOGEO": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "jaguar": HardwareProfile(
        port="jaguar", arch_bits=32, view=(320, 240),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=512,
        sprites_per_line=512, vblank_dma_bytes=32768, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=64,
        c_defines={"MACONDO_JAGUAR": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "msdos": HardwareProfile(
        port="msdos", arch_bits=32, view=(320, 200),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_MSDOS": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "wasm": HardwareProfile(
        port="wasm", arch_bits=32, view=(320, 240),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_WASM": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "windows": HardwareProfile(
        port="windows", arch_bits=64, view=(640, 480),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_DESKTOP": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "linux": HardwareProfile(
        port="linux", arch_bits=64, view=(640, 480),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_DESKTOP": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "macos": HardwareProfile(
        port="macos", arch_bits=64, view=(640, 480),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_DESKTOP": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "portmaster": HardwareProfile(
        port="portmaster", arch_bits=64, view=(640, 480),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=16,
        c_defines={"MACONDO_PORTMASTER": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "genesis": HardwareProfile(
        port="genesis", arch_bits=16, view=(320, 224),
        bg_tiles_max=2048, sprite_tiles_max=2048, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=4, sprite_palettes_max=4, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x07FF, sprites_per_frame=80,
        sprites_per_line=20, vblank_dma_bytes=7168, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=32,
        c_defines={"MACONDO_GENESIS": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "snes": HardwareProfile(
        port="snes", arch_bits=16, view=(256, 224),
        bg_tiles_max=1024, sprite_tiles_max=512, bpp=4, colors_per_tile_max=16,
        bg_palettes_max=8, sprite_palettes_max=8, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0x03FF, sprites_per_frame=128,
        sprites_per_line=34, vblank_dma_bytes=4096, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=32,
        c_defines={"MACONDO_SNES": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
    "ps1": HardwareProfile(
        port="ps1", arch_bits=32, view=(320, 240),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "LZSS"), rom_alignment=2048,
        c_defines={"MACONDO_PS1": "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"}),
}

MAX_REPAINT_LATENCY = 30  # frames; a half-second repaint is a design error


def load_and_verify_image(
    path: Path,
    *,
    strict: bool = False,
    conversions: Optional[List[str]] = None,
) -> List[List[Tuple[int, int, int, int]]]:
    if not path.is_file() or path.stat().st_size == 0:
        raise AssetPipelineError(f"[CORRUPT_IMAGE] missing or empty file: {path}")
    try:
        rows = load_image(path)
    except (OSError, ValueError, IndexError) as error:
        raise AssetPipelineError(f"[CORRUPT_IMAGE] unreadable image {path}: {error}") from error
    height, width = len(rows), len(rows[0]) if rows else 0
    if not width or not height:
        raise AssetPipelineError(f"[ALIGNMENT_ERROR] {path} is empty ({width}x{height})")
    normalized: List[List[Tuple[int, int, int, int]]] = []
    partial_alpha_count = 0
    for row in rows:
        out_row: List[Tuple[int, int, int, int]] = []
        for pixel in row:
            if len(pixel) > 3:
                alpha = pixel[3]
                if alpha not in (0, 255):
                    if strict:
                        raise AssetPipelineError(f"[ALPHA_ERROR] {path} uses partial alpha {alpha}")
                    alpha = 255 if alpha >= 128 else 0
                    partial_alpha_count += 1
                out_row.append((pixel[0], pixel[1], pixel[2], alpha))
            else:
                rgb = (pixel[0], pixel[1], pixel[2])
                if rgb == (255, 0, 255):
                    out_row.append((0, 0, 0, 0))
                else:
                    out_row.append((rgb[0], rgb[1], rgb[2], 255))
        normalized.append(out_row)
    if partial_alpha_count and conversions is not None:
        conversions.append(f"partial alpha normalized ({partial_alpha_count} px in {path.name})")
    if width % 8 or height % 8:
        if strict:
            raise AssetPipelineError(
                f"[ALIGNMENT_ERROR] {path} ({width}x{height}) is not a multiple of 8x8")
        pad_w = (width + 7) & ~7
        pad_h = (height + 7) & ~7
        for row in normalized:
            row.extend([(0, 0, 0, 0)] * (pad_w - width))
        for _ in range(pad_h - height):
            normalized.append([(0, 0, 0, 0)] * pad_w)
        if conversions is not None:
            conversions.append(f"padded {width}x{height} -> {pad_w}x{pad_h} ({path.name})")
    return normalized


def _flip(pixels: Tuple[int, ...], fx: bool, fy: bool) -> Tuple[int, ...]:
    rows = [pixels[r * 8:(r + 1) * 8] for r in range(8)]
    if fy:
        rows = rows[::-1]
    if fx:
        rows = [row[::-1] for row in rows]
    return tuple(p for row in rows for p in row)


class FlipPacker:
    """Flip-aware 8x8 deduplication whose cells are ``pack_gid()`` values.

    The first orientation seen becomes the canonical tile. Later orientations
    of the same pixels reuse it and only set the flip bits, so a map cell is
    ``tile_index | (flip_x << 8) | (flip_y << 9)``. Callers that cannot mirror
    in hardware resolve the cell with :meth:`resolve`; sprite tables keep the
    flips for OAM.
    """

    def __init__(self, allow_flip=True):
        self.allow_flip = allow_flip
        self.tiles = []
        self.lookup = {}

    @staticmethod
    def key(pixels):
        return bytes(pixels)

    def add(self, pixels):
        """Pack one 8x8 grid and return its cell."""
        pixels = tuple(pixels)
        digest = self.key(pixels)
        found = self.lookup.get(digest)
        if found is not None:
            return pack_gid(*found)
        index = len(self.tiles)
        self.tiles.append(pixels)
        self.lookup[digest] = (index, False, False)
        if self.allow_flip:
            for flip_x, flip_y in ((True, False), (False, True), (True, True)):
                self.lookup.setdefault(self.key(_flip(pixels, flip_x, flip_y)),
                                       (index, flip_x, flip_y))
        return pack_gid(index)

    def resolve(self, cell):
        """Return the pixels of ``cell`` in the requested orientation."""
        index, flip_x, flip_y = unpack_gid(cell)
        if index >= len(self.tiles):
            raise AssetPipelineError(f"[GID_RANGE] tile {index} is not packed")
        return _flip(self.tiles[index], flip_x, flip_y)


def _distance(a, b) -> int:
    return sum((a[i] - b[i]) ** 2 for i in range(3))


class BundleBuilder:
    def __init__(self, profile: HardwareProfile):
        self.profile = profile
        self.flip_packer = FlipPacker(profile.hw_tile_flip)
        self.palettes: List[Tuple[Tuple[int, int, int, int], ...]] = []
        self.entries: List[Dict] = []
        self.conversions: List[str] = []

    @property
    def unique_tiles(self):
        return self.flip_packer.tiles

    @property
    def cell_map(self):
        """One packed GID per sheet cell, in ingestion order."""
        return [entry["gid"] for entry in self.entries]

    def _native(self, color):
        """Round a colour to the port's hardware precision (shared engine table)."""
        r, g, b = native_quantize(color[:3], self.profile.port)[1]
        return (r, g, b, 255)

    def _register_palette(self, colors) -> int:
        opaque = sorted({self._native(c) for c in colors if c[3] == 255})
        norm = tuple([(0, 0, 0, 0)] + opaque)
        norm_set = set(norm)
        for index, existing in enumerate(self.palettes):
            if norm_set.issubset(set(existing)):
                return index
            if set(existing).issubset(norm_set):
                self.palettes[index] = norm
                return index
        if len(self.palettes) < self.profile.bg_palettes_max:
            self.palettes.append(norm)
            return len(self.palettes) - 1
        # Unrepresentable as a new palette: merge into the nearest one and let
        # per-pixel quantisation below approximate the colours (recorded).
        best = min(range(len(self.palettes)),
                   key=lambda i: sum(min(_distance(c, e) for e in self.palettes[i]) for c in norm))
        self.conversions.append(
            f"palette merged into #{best} (limit {self.profile.bg_palettes_max})")
        return best

    def _color_index(self, palette, px) -> int:
        px = self._native(px)
        try:
            return palette.index(px)
        except ValueError:
            best = min(range(1, len(palette)), key=lambda i: _distance(palette[i], px))
            self.conversions.append(f"colour {px[:3]} -> {palette[best][:3]} (nearest)")
            return best

    def _reduce_tile_colors(self, block: List[Tuple[int, int, int, int]],
                            source_label: str) -> List[Tuple[int, int, int, int]]:
        max_opaque = max(1, self.profile.colors_per_tile_max - 1)
        counts: Dict[Tuple[int, int, int, int], int] = {}
        for px in block:
            if px[3] == 255:
                counts[px] = counts.get(px, 0) + 1
        if len(counts) <= max_opaque:
            return block
        keep = [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:max_opaque]]
        remap = {}
        for c in counts:
            if c not in keep:
                remap[c] = min(keep, key=lambda k: _distance(c, k))
        self.conversions.append(
            f"tile colors reduced {len(counts) + 1} -> {max_opaque + 1} ({source_label})")
        return [remap.get(px, px) if px[3] == 255 else px for px in block]

    def ingest_sheet(self, name: str, path: Path) -> None:
        rows = load_and_verify_image(path, conversions=self.conversions)
        height, width = len(rows), len(rows[0])
        for ty in range(0, height, 8):
            for tx in range(0, width, 8):
                block = [rows[ty + y][tx + x] for y in range(8) for x in range(8)]
                block = self._reduce_tile_colors(block, f"{name}@({tx},{ty})")
                colors = list(dict.fromkeys(block))
                pal_id = self._register_palette(colors)
                pal = self.palettes[pal_id]
                indexed = tuple(0 if px[3] == 0 else self._color_index(pal, px) for px in block)
                gid = self.flip_packer.add(indexed)
                tile_id, fx, fy = unpack_gid(gid)
                self.entries.append({"tile_id": tile_id, "pal_id": pal_id,
                                     "flip_x": fx, "flip_y": fy, "gid": gid,
                                     "empty": not any(indexed),
                                     "colors": len(colors),
                                     "source": f"{name}@({tx},{ty})"})


def compress_rle(data: bytes) -> bytes:
    out, i, n = bytearray(), 0, len(data)
    while i < n:
        run = 1
        while i + run < n and data[i] == data[i + run] and run < 130:
            run += 1
        if run >= 3:
            out += bytes((0x80 | (run - 3), data[i]))
            i += run
        else:
            start, lit = i, 0
            while i < n and lit < 128:
                if i + 2 < n and data[i] == data[i + 1] == data[i + 2]:
                    break
                i += 1
                lit += 1
            out.append(lit - 1)
            out += data[start:start + lit]
    return bytes(out)


def compress_lzss(data: bytes, window: int = 0x1000, max_len: int = 18) -> bytes:
    """LZSS: flag byte (1 = match) + 12-bit offset / 4-bit length pairs."""
    out, i, flag_pos, bits, flags = bytearray(), 0, 0, 0, 0
    while i < len(data):
        if bits == 0:
            flag_pos = len(out)
            out.append(0)
            flags, bits = 0, 8
        best_len, best_off = 0, 0
        for j in range(max(0, i - window), i):
            length = 0
            while (length < max_len and i + length < len(data)
                   and data[j + length] == data[i + length]):
                length += 1
            if length > best_len:
                best_len, best_off = length, i - j
        if best_len >= 3:
            flags |= 1 << (8 - bits)
            value = ((best_off - 1) << 4) | (best_len - 3)
            out += bytes((value & 0xFF, value >> 8))
            i += best_len
        else:
            out.append(data[i])
            i += 1
        bits -= 1
    out[flag_pos] = flags
    return bytes(out)


# Runtime unpackers (~35 lines of C, no malloc) emitted beside the data when
# the selected algorithm is not NONE. They run from ROM in a few scanlines.
UNPACK_C = """/* AUTOGENERATED by tools/maco_asset_pipeline.py */
#include <stdint.h>

uint16_t maco_unpack_rle(const uint8_t *src, uint8_t *dst, uint16_t dst_len) {
    uint16_t out = 0;
    while (out < dst_len) {
        uint8_t ctrl = *src++;
        if (ctrl & 0x80) {
            uint8_t run = (uint8_t)((ctrl & 0x7F) + 3), value = *src++;
            while (run-- && out < dst_len) dst[out++] = value;
        } else {
            uint8_t lit = (uint8_t)(ctrl + 1);
            while (lit-- && out < dst_len) dst[out++] = *src++;
        }
    }
    return out;
}

uint16_t maco_unpack_lzss(const uint8_t *src, uint8_t *dst, uint16_t dst_len) {
    uint16_t out = 0;
    uint8_t flags = 0, bits = 0;
    while (out < dst_len) {
        if (!bits) { flags = *src++; bits = 8; }
        if (flags & 1) {
            uint16_t value = (uint16_t)src[0] | ((uint16_t)src[1] << 8);
            src += 2;
            uint16_t offset = (uint16_t)((value >> 4) + 1), length = (uint16_t)((value & 15) + 3);
            while (length-- && out < dst_len) { dst[out] = dst[out - offset]; out++; }
        } else {
            dst[out++] = *src++;
        }
        flags >>= 1;
        bits--;
    }
    return out;
}
"""


def select_best_compression(raw: bytes, profile: HardwareProfile) -> Tuple[str, bytes]:
    best_algo, best_blob = "NONE", raw
    min_gain = 64  # never pay the unpacker cost for a tiny block
    if "RLE" in profile.supported_compression:
        rle = compress_rle(raw)
        if len(rle) + min_gain < len(best_blob):
            best_algo, best_blob = "RLE", rle
    if "LZSS" in profile.supported_compression:
        lz = compress_lzss(raw)
        if len(lz) + min_gain < len(best_blob):
            best_algo, best_blob = "LZSS", lz
    return best_algo, best_blob


def validate_contract(builder: BundleBuilder, max_dirty_cells: int):
    """Return (unrecoverable violations, repaint latency frames)."""
    profile = builder.profile
    violations = []
    max_index = (1 << profile.sprite_index_bits) - 1
    if len(builder.unique_tiles) > max_index:
        violations.append(f"[OVERFLOW_INDEX] {len(builder.unique_tiles)} tiles exceed "
                          f"{profile.sprite_index_bits}-bit indices ({max_index})")
    if len(builder.unique_tiles) > profile.bg_tiles_max:
        violations.append(f"[VRAM_OVERFLOW] {len(builder.unique_tiles)} unique tiles > "
                          f"bg_tiles_max ({profile.bg_tiles_max}); rescale the source art")
    for index, tile in enumerate(builder.unique_tiles):
        if len(set(tile)) > profile.colors_per_tile_max:
            violations.append(f"[COLOR_OVERFLOW] tile #{index} needs "
                              f"{len(set(tile))} colours > {profile.colors_per_tile_max}")
            break
    bytes_per_tile = 64 * profile.bpp // 8
    cells_per_frame = max(1, profile.vblank_dma_bytes // bytes_per_tile)
    if profile.patch_queue_max:
        cells_per_frame = min(cells_per_frame, profile.patch_queue_max)
    latency = (max_dirty_cells + cells_per_frame - 1) // cells_per_frame
    if latency > MAX_REPAINT_LATENCY:
        violations.append(f"[VBLANK_LATENCY] full repaint needs {latency} frames "
                          f"({cells_per_frame} cells/frame) > {MAX_REPAINT_LATENCY}")
    return violations, latency


def export(builder: BundleBuilder, out_dir: Path, max_dirty_cells: int) -> None:
    profile = builder.profile
    violations, latency = validate_contract(builder, max_dirty_cells)
    if violations:
        raise AssetPipelineError(f"hardware contract failed for [{profile.port}]:\n  - "
                                 + "\n  - ".join(violations))
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_tiles = bytes(px for tile in builder.unique_tiles for px in tile)
    algo, blob = select_best_compression(raw_tiles, profile)
    cells = builder.cell_map
    width = profile.sprite_index_bits
    index_type = "uint8_t" if width <= 8 else "uint16_t" if width <= 16 else "uint32_t"
    header = ["/* AUTOGENERATED by tools/maco_asset_pipeline.py - DO NOT EDIT */",
              "#pragma once", "#include <stdint.h>", ""]
    defines = dict(profile.c_defines)
    defines["MACO_SPRITE_IDX_T"] = index_type
    header += [f"#define {key} {value}" for key, value in defines.items()]
    header += [f"#define MACO_BG_TILE_COUNT {len(builder.unique_tiles)}",
               f"#define MACO_PALETTE_COUNT {len(builder.palettes)}",
               f"#define MACO_PATCH_QUEUE_MAX {profile.patch_queue_max}",
               f"#define MACO_PATCH_LATENCY_FRAMES {latency}",
               f"#define MACO_GID_TILE_MASK 0x{GID_TILE_MASK:04x}",
               f"#define MACO_GID_FLIP_X 0x{GID_FLIP_X:04x}",
               f"#define MACO_GID_FLIP_Y 0x{GID_FLIP_Y:04x}",
               f"#define MACO_COMPRESSION_{algo} 1", ""]
    target = out_dir / "maco_hw_caps.h"
    tmp = target.with_suffix(".h.tmp")
    tmp.write_text("\n".join(header), encoding="utf-8")
    (out_dir / "tiles.bin").write_bytes(blob)
    # Little-endian 16-bit cells; the builder consumes this map instead of
    # rediscovering flips from the sheet.
    (out_dir / "map.bin").write_bytes(
        b"".join(bytes((cell & 0xFF, cell >> 8)) for cell in cells))
    if algo != "NONE":
        (out_dir / "maco_unpack.c").write_text(UNPACK_C, encoding="utf-8")
    manifest = out_dir / "maco_hw_caps.json"
    manifest.write_text(json.dumps(
        {"port": profile.port, "status": "OK_WITH_CONVERSIONS" if builder.conversions else "OK",
         "converted": [{"op": op, "count": builder.conversions.count(op)}
                       for op in dict.fromkeys(builder.conversions)],
         "tiles": len(builder.unique_tiles), "cells": len(cells),
         "flipped_cells": sum(1 for cell in cells if cell & (GID_FLIP_X | GID_FLIP_Y)),
         "palettes": len(builder.palettes), "patch_latency_frames": latency,
         "compression": algo}, indent=2), encoding="utf-8")
    tmp.replace(target)  # atomic: never publish a half-written artifact
    print(f"[{profile.port.upper()}] OK | tiles {len(builder.unique_tiles)}/"
          f"{profile.bg_tiles_max} | cells {len(cells)} | palettes {len(builder.palettes)}/"
          f"{profile.bg_palettes_max} | repaint {latency} frame(s) | "
          f"compression {algo} ({len(raw_tiles)}B -> {len(blob)}B)")
    if builder.conversions:
        unique = list(dict.fromkeys(builder.conversions))
        print(f"     converted ({len(builder.conversions)} ops, {len(unique)} kinds): "
              + "; ".join(unique[:4]) + (" ..." if len(unique) > 4 else ""))


def atomic_verify_artifact(tmp_path: Path, final_path: Path, min_bytes: int,
                           magic: Tuple[Tuple[int, bytes], ...] = ()) -> None:
    """Publish ``tmp_path`` as ``final_path`` only after size/header checks.

    Catches truncated ROMs and disc images (the parallel PS1 build once wrote a
    128 KiB ``.bin``) before they replace a good artifact.
    """
    data = Path(tmp_path).read_bytes()
    if len(data) < min_bytes:
        raise AssetPipelineError(f"[TRUNCATED_ARTIFACT] {final_path}: {len(data)}B < {min_bytes}B")
    for offset, signature in magic:
        if data[offset:offset + len(signature)] != signature:
            raise AssetPipelineError(
                f"[BAD_HEADER] {final_path}: expected {signature!r} at 0x{offset:X}")
    Path(tmp_path).replace(final_path)  # same filesystem: atomic publish


def _extract_define(header: str, name: str, default: int = 0) -> int:
    match = re.search(rf"#define\s+{re.escape(name)}\s+(\d+)\b", header)
    return int(match.group(1)) if match else default


def _extract_c_array_bytes(header: str, name: str) -> List[int]:
    match = re.search(rf"\b{re.escape(name)}\[(\d+)\]\s*=\s*\{{(.*?)\}};", header, re.S)
    if not match:
        return []
    return [int(v, 0) for v in re.findall(r"0x[0-9a-fA-F]+|\d+", match.group(2))]


def _check_budget(diagnostics: List[Dict], label: str, used: int, limit: int,
                  warn_ratio: float = 0.85, hint: str = "") -> None:
    if limit <= 0:
        return
    if used > limit:
        entry = {"severity": "ERROR", "code": f"{label.upper().replace(' ', '_')}_OVERFLOW",
                 "message": f"{label}: {used}/{limit} exceeds hardware budget"}
        if hint:
            entry["hint"] = hint
        diagnostics.append(entry)
    elif used >= int(limit * warn_ratio):
        entry = {"severity": "WARN", "code": f"{label.upper().replace(' ', '_')}_HIGH",
                 "message": f"{label}: {used}/{limit} ({used * 100 // limit}% used)"}
        if hint:
            entry["hint"] = hint
        diagnostics.append(entry)
    else:
        diagnostics.append({"severity": "OK", "code": f"{label.upper().replace(' ', '_')}_OK",
                            "message": f"{label}: {used}/{limit}"})


def _compile_pcode(port: str, source: Path, pcode: Optional[Path],
                   compiler: Optional[Path], root: Path) -> bytes:
    if pcode is not None:
        pcode_path = pcode.resolve()
        if not pcode_path.is_file():
            raise AssetPipelineError(f"[MISSING_PCODE] pcode file not found: {pcode_path}")
        return pcode_path.read_bytes()
    exe = compiler or (root / ("macoc.exe" if os.name == "nt" else "macoc"))
    if not exe.is_file():
        raise AssetPipelineError(f"[MISSING_COMPILER] cannot find compiler: {exe}")
    with tempfile.TemporaryDirectory(prefix="maco-diag-") as temp:
        pcode_path = Path(temp) / "game.pcode"
        proc = subprocess.run(
            [str(exe), "--port", port, str(source), str(pcode_path)],
            cwd=root, capture_output=True, text=True)
        if proc.returncode != 0 or not pcode_path.is_file():
            raise AssetPipelineError(
                f"[COMPILE_FAILED] macoc failed for {source} ({port}):\n"
                f"{proc.stderr.strip() or proc.stdout.strip()}")
        return pcode_path.read_bytes()


def _resolve_asset_path(source: Path, root: Path, rel: str) -> Path:
    candidates = [source.parent / rel, root / rel, Path(rel)]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return root / rel


def _assets_by_kind(assets) -> Dict[str, int]:
    from make_native_8bit_assets import (ASSET_MUSIC, ASSET_SOUND, ASSET_SPRITE,
                                         ASSET_TILE, ASSET_TILED)
    kind_names = {ASSET_SPRITE: "sprite", ASSET_SOUND: "sound", ASSET_TILE: "tile",
                  ASSET_TILED: "tiled_map", ASSET_MUSIC: "music"}
    counts: Dict[str, int] = {}
    for _ident, kind, _rel in assets:
        name = kind_names.get(kind, f"kind_{kind}")
        counts[name] = counts.get(name, 0) + 1
    return counts


def _finalize_project_report(profile: HardwareProfile, source: Path, out_dir: Path,
                             report: Dict, extra_defines: Dict[str, object],
                             assets_header: Optional[str] = None) -> Dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    width = profile.sprite_index_bits
    index_type = "uint8_t" if width <= 8 else "uint16_t" if width <= 16 else "uint32_t"
    defines = dict(profile.c_defines)
    defines["MACO_SPRITE_IDX_T"] = index_type
    for key, value in extra_defines.items():
        defines[key] = str(value)
    defines["MACO_GID_TILE_MASK"] = f"0x{GID_TILE_MASK:04x}"
    defines["MACO_GID_FLIP_X"] = f"0x{GID_FLIP_X:04x}"
    defines["MACO_GID_FLIP_Y"] = f"0x{GID_FLIP_Y:04x}"

    caps_lines = [
        "/* AUTOGENERATED by tools/maco_asset_pipeline.py - DO NOT EDIT */",
        "#pragma once", "#include <stdint.h>", "",
    ]
    caps_lines += [f"#define {k} {v}" for k, v in defines.items()]
    caps_lines.append("")
    target_h = out_dir / "maco_hw_caps.h"
    tmp_h = target_h.with_suffix(".h.tmp")
    tmp_h.write_text("\n".join(caps_lines), encoding="utf-8")
    if assets_header is not None:
        (out_dir / "maco_assets.h").write_text(assets_header, encoding="ascii")
    (out_dir / "maco_hw_caps.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    tmp_h.replace(target_h)

    metrics = report["metrics"]
    print(f"[{profile.port.upper()}] {report['status']} | {source.name} | "
          f"assets {report['assets_total']} {report['assets_by_kind']}")
    print(f"     BG/tiles {metrics.get('bg_tiles', 0)}/{profile.bg_tiles_max} | "
          f"sprites {metrics.get('sprite_tiles', 0)}/{profile.sprite_tiles_max} | "
          f"arrays {metrics.get('array_cells', 0)}"
          + (f" | compression {metrics['compression']}" if "compression" in metrics else ""))
    for diag in report["diagnostics"]:
        print(f"     [{diag['severity']}] {diag['message']}")
    return report


def _inspect_native_8bit(profile: HardwareProfile, source: Path, pcode_bytes: bytes,
                         out_dir: Path, root: Path, *, max_array_cells: int,
                         cam_y: int, sky: Tuple[int, int, int],
                         max_entities: int = 8,
                         caps: Optional[set] = None) -> Dict:
    """Inspector for ports backed by ``make_native_8bit_assets``."""
    from native_aot import generate as aot_generate

    if caps is None:
        caps = {"text", "tilemap", "audio", "fade", "random"}
    try:
        _code, program, translator = aot_generate(
            pcode_bytes, profile.port, caps, max_entities, max_array_cells=max_array_cells)
        array_cells = translator.array_cells
        map_overlay = bool(getattr(translator, "uses_map_overlay", False))
        aot_status = "OK"
    except Exception as error:
        raise AssetPipelineError(f"[AOT_FAILED] {type(error).__name__}: {error}") from error

    diagnostics: List[Dict] = []
    assets_by_kind = _assets_by_kind(program.assets)
    import make_native_8bit_assets as native_assets
    try:
        header = native_assets.build(program.assets, source, profile.port, sky, cam_y)
    except ValueError as error:
        raise AssetPipelineError(
            f"[ASSET_BUILD_FAILED] {profile.port}: {error}") from error
    pal_conversions = list(getattr(native_assets, "LAST_PALETTE_CONVERSIONS", []))
    bg_tiles = _extract_define(header, "MACO_BG_TILE_COUNT")
    spr_tiles = _extract_define(header, "MACO_SPRITE_TILE_COUNT")
    quad_mode = bool(_extract_define(header, "MACO_SPRITE_QUADRANT_TILES"))
    meta_count = _extract_define(header, "MACO_META_COUNT")
    map_count = _extract_define(header, "MACO_MAP_COUNT")
    quad_attrs = _extract_c_array_bytes(header, "maco_sprite_quadrant_pal")
    quad_count = len(quad_attrs)
    oam_flip_quads = sum(1 for attr in quad_attrs if attr & 0xC0)
    oam_saved_tiles = max(0, quad_count - spr_tiles) if quad_mode else 0

    _check_budget(diagnostics, "BG tiles", bg_tiles, profile.bg_tiles_max,
                  hint="Reduce unique 8x8 background tiles or share patterns across maps.")
    _check_budget(diagnostics, "Sprite tiles", spr_tiles, profile.sprite_tiles_max,
                  hint="Enable flip deduplication or reduce sprite frames.")
    if profile.port in ("gb", "gbc", "sms", "gg"):
        shared_tiles = bg_tiles + 1 + spr_tiles
        _check_budget(diagnostics, "Shared pattern space", shared_tiles, 256,
                      hint="BG + sprite tiles (+1 reserved) share the 256-tile 8-bit index space.")
    elif profile.port in ("ngpc", "ngp"):
        shared_tiles = bg_tiles + spr_tiles
        _check_budget(diagnostics, "Shared Character RAM", shared_tiles, 512,
                      hint="NGPC BG + sprite tiles share 512 tiles of Character RAM.")
    elif profile.port == "vic20":
        shared_tiles = bg_tiles + spr_tiles
        _check_budget(diagnostics, "Shared character set", shared_tiles, 256,
                      hint="VIC-20 BG + sprite characters share a single 256-character set.")
    _check_budget(diagnostics, f"Array cells ({profile.port.upper()})", array_cells,
                  max_array_cells, warn_ratio=0.95,
                  hint="Exceeding the default array window requires banked PRG-RAM.")

    if profile.port == "nes":
        if quad_mode:
            diagnostics.append({
                "severity": "OK",
                "code": "SPRITE_FLIP_DEDUP",
                "message": (f"Sprite quadrant dedup active: {quad_count} quadrants -> "
                            f"{spr_tiles} unique 8x8 tiles (saved {oam_saved_tiles}, "
                            f"{oam_flip_quads} flipped via OAM)")
            })
        else:
            diagnostics.append({
                "severity": "OK",
                "code": "SPRITE_QUADRANT_DIRECT",
                "message": f"Sprite quadrant dedup skipped (direct layout: {spr_tiles} tiles)"
            })
    if map_overlay:
        diagnostics.append({
            "severity": "OK",
            "code": "MAP_OVERLAY",
            "message": "Dynamic map overlay enabled (patches queued during VBlank)."
        })

    if pal_conversions:
        unique_ops = list(dict.fromkeys(pal_conversions))
        diagnostics.append({
            "severity": "WARN",
            "code": "PALETTE_CONVERSIONS",
            "message": (f"Converted ({len(pal_conversions)} ops, {len(unique_ops)} kinds): "
                        + "; ".join(unique_ops[:3]) + (" ..." if len(unique_ops) > 3 else "")),
        })

    severities = {d["severity"] for d in diagnostics}
    if "ERROR" in severities:
        status = "ERROR"
    elif pal_conversions:
        status = "OK_WITH_CONVERSIONS"
    elif "WARN" in severities:
        status = "OK_WITH_WARNINGS"
    else:
        status = "OK"
    report = {
        "port": profile.port,
        "source": str(source),
        "status": status,
        "aot_status": aot_status,
        "assets_total": len(program.assets),
        "assets_by_kind": assets_by_kind,
        "converted": [{"op": op, "count": pal_conversions.count(op)}
                      for op in dict.fromkeys(pal_conversions)],
        "metrics": {
            "bg_tiles": bg_tiles,
            "bg_tiles_max": profile.bg_tiles_max,
            "sprite_tiles": spr_tiles,
            "sprite_tiles_max": profile.sprite_tiles_max,
            "sprite_quadrants": quad_count,
            "sprite_oam_flipped_quadrants": oam_flip_quads,
            "sprite_tiles_saved": oam_saved_tiles,
            "sprite_quadrant_mode": quad_mode,
            "metatiles": meta_count,
            "maps": map_count,
            "array_cells": array_cells,
            "map_overlay": map_overlay,
            "generated_header_bytes": len(header),
        },
        "diagnostics": diagnostics,
    }
    extra_defines = {
        "MACO_BG_TILE_COUNT": bg_tiles,
        "MACO_SPRITE_TILE_COUNT": spr_tiles,
        "MACO_SPRITE_QUADRANT_TILES": 1 if quad_mode else 0,
        "MACO_META_COUNT": meta_count,
        "MACO_MAP_COUNT": map_count,
    }
    return _finalize_project_report(profile, source, out_dir, report, extra_defines,
                                    assets_header=header)


def _inspect_bundled_project(profile: HardwareProfile, source: Path, pcode_bytes: bytes,
                             out_dir: Path, root: Path, *, max_entities: int,
                             max_array_cells: int, caps: set) -> Dict:
    """PC-side preflight inspector for 16/32-bit ports (Genesis, SNES, PS1)."""
    from native_aot import generate as aot_generate, parse_pcode
    from make_native_8bit_assets import ASSET_SPRITE, ASSET_TILE

    try:
        if profile.port in ("windows", "linux", "macos"):
            program = parse_pcode(pcode_bytes)
            array_cells = 0
            map_overlay = False
            aot_status = "DESKTOP_PCODE"
        else:
            _code, program, translator = aot_generate(
                pcode_bytes, profile.port, caps, max_entities, max_array_cells=max_array_cells)
            array_cells = translator.array_cells
            map_overlay = bool(getattr(translator, "uses_map_overlay", False))
            aot_status = "OK"
    except Exception as error:
        raise AssetPipelineError(f"[AOT_FAILED] {type(error).__name__}: {error}") from error

    diagnostics: List[Dict] = []
    assets_by_kind = _assets_by_kind(program.assets)
    builder = BundleBuilder(profile)
    missing_assets: List[str] = []
    seen_paths: Dict[str, List[int]] = {}
    sheet_contrib: List[Tuple[str, int]] = []
    bad_images = 0
    bg_cells = 0
    sprite_cells = 0

    for ident, kind, rel in program.assets:
        path = _resolve_asset_path(source, root, rel)
        norm_key = str(path.resolve()) if path.is_file() else rel
        seen_paths.setdefault(norm_key, []).append(ident)
        if not path.is_file() or path.stat().st_size == 0:
            missing_assets.append(rel)
            diagnostics.append({
                "severity": "ERROR",
                "code": "MISSING_ASSET",
                "message": f"Missing or empty asset #{ident}: {rel}"
            })
            continue
        if kind in (ASSET_TILE, ASSET_SPRITE):
            before_entries = len(builder.entries)
            before_unique = len(builder.unique_tiles)
            try:
                builder.ingest_sheet(path.stem, path)
                added = len(builder.entries) - before_entries
                new_unique = len(builder.unique_tiles) - before_unique
                if new_unique:
                    sheet_contrib.append((rel, new_unique))
                if kind == ASSET_TILE:
                    bg_cells += added
                else:
                    sprite_cells += added
            except AssetPipelineError as error:
                bad_images += 1
                diagnostics.append({
                    "severity": "WARN",
                    "code": "IMAGE_CHECK_WARN",
                    "message": str(error)
                })

    dup_paths = [(k, ids) for k, ids in seen_paths.items() if len(ids) > 1]
    if dup_paths:
        diagnostics.append({
            "severity": "WARN",
            "code": "DUPLICATE_ASSET_PATH",
            "message": f"{len(dup_paths)} duplicate asset file reference(s) detected (can share indices)."
        })

    raw_tiles = bytes(px for tile in builder.unique_tiles for px in tile)
    algo, blob = select_best_compression(raw_tiles, profile)
    flipped_cells = sum(1 for entry in builder.entries if entry["flip_x"] or entry["flip_y"])
    empty_cells = sum(1 for entry in builder.entries if entry.get("empty"))
    unique_tiles = len(builder.unique_tiles)
    est_bytes_per_tile = 64 * profile.bpp // 8
    vram_bytes = unique_tiles * est_bytes_per_tile

    _check_budget(diagnostics, "Unique 8x8 tiles", unique_tiles, profile.bg_tiles_max,
                  hint="Deduplicate frames or rescale source sheets.")
    if unique_tiles >= int(profile.bg_tiles_max * 0.85) and sheet_contrib:
        top = sorted(sheet_contrib, key=lambda x: -x[1])[:3]
        diagnostics.append({
            "severity": "OK",
            "code": "TOP_TILE_CONTRIBUTORS",
            "message": "Top tile contributors: " + ", ".join(f"{Path(r).name} (+{n})" for r, n in top)
        })
    _check_budget(diagnostics, f"Array cells ({profile.port.upper()})", array_cells,
                  max_array_cells, warn_ratio=0.95)
    if missing_assets:
        diagnostics.append({
            "severity": "ERROR",
            "code": "MISSING_ASSETS_SUMMARY",
            "message": f"{len(missing_assets)} missing asset file(s) detected before SDK build."
        })
    if unique_tiles:
        diagnostics.append({
            "severity": "OK",
            "code": "COMPRESSION_SELECTED",
            "message": (f"Compression {algo}: {len(raw_tiles)}B -> {len(blob)}B "
                        f"(VRAM ~{vram_bytes}B at {profile.bpp}bpp, "
                        f"{flipped_cells} flip-reused, {empty_cells} empty cell(s))")
        })
    if builder.conversions:
        unique_ops = list(dict.fromkeys(builder.conversions))
        diagnostics.append({
            "severity": "OK",
            "code": "ASSET_CONVERSIONS",
            "message": (f"Converted ({len(builder.conversions)} ops, {len(unique_ops)} kinds): "
                        + "; ".join(unique_ops[:3]) + (" ..." if len(unique_ops) > 3 else ""))
        })

    severities = {d["severity"] for d in diagnostics}
    if "ERROR" in severities:
        status = "ERROR"
    elif builder.conversions:
        status = "OK_WITH_CONVERSIONS"
    elif "WARN" in severities:
        status = "OK_WITH_WARNINGS"
    else:
        status = "OK"
    report = {
        "port": profile.port,
        "source": str(source),
        "status": status,
        "aot_status": aot_status,
        "assets_total": len(program.assets),
        "assets_by_kind": assets_by_kind,
        "converted": [{"op": op, "count": builder.conversions.count(op)}
                      for op in dict.fromkeys(builder.conversions)],
        "metrics": {
            "bg_tiles": unique_tiles,
            "bg_tiles_max": profile.bg_tiles_max,
            "sprite_tiles": sprite_cells,
            "sprite_tiles_max": profile.sprite_tiles_max,
            "bg_cells": bg_cells,
            "flipped_cells": flipped_cells,
            "palettes": len(builder.palettes),
            "array_cells": array_cells,
            "map_overlay": map_overlay,
            "vram_bytes_estimate": vram_bytes,
            "compression": algo,
            "raw_bytes": len(raw_tiles),
            "packed_bytes": len(blob),
            "bad_images": bad_images,
        },
        "diagnostics": diagnostics,
    }
    extra_defines = {
        "MACO_BG_TILE_COUNT": unique_tiles,
        "MACO_PALETTE_COUNT": len(builder.palettes),
        f"MACO_COMPRESSION_{algo}": 1,
    }
    return _finalize_project_report(profile, source, out_dir, report, extra_defines)


def _inspect_nes(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=0, sky=SKY_DEFAULT)


def _inspect_gb(profile, source, pcode_bytes, out_dir, root):
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=96, sky=(255, 255, 255))


def _inspect_gbc(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=96, sky=SKY_DEFAULT)


def _inspect_sms(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=48, sky=SKY_DEFAULT)


def _inspect_gg(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=96, sky=SKY_DEFAULT)


def _inspect_pce(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=16, sky=SKY_DEFAULT)


def _inspect_ngpc(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=88, sky=SKY_DEFAULT)


def _inspect_gba(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(
        profile, source, pcode_bytes, out_dir, root,
        max_array_cells=4096, cam_y=80, sky=SKY_DEFAULT, max_entities=32,
        caps={"text", "tilemap", "audio", "fade", "save", "random", "strings", "script_map"})


def _inspect_c64(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=0, sky=SKY_DEFAULT)


def _inspect_vic20(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=64, sky=SKY_DEFAULT)


def _inspect_wswan(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=1024, cam_y=96, sky=SKY_DEFAULT)


def _inspect_atari8(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=0, sky=SKY_DEFAULT)


def _inspect_atari7800(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=176, sky=SKY_DEFAULT)


def _inspect_lynx(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=160, sky=SKY_DEFAULT)


def _inspect_apple2(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=48, sky=SKY_DEFAULT)


def _inspect_msx(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=512, cam_y=0, sky=SKY_DEFAULT)


def _inspect_ngp(profile, source, pcode_bytes, out_dir, root):
    from make_native_8bit_assets import SKY_DEFAULT
    return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                max_array_cells=64, cam_y=88, sky=SKY_DEFAULT)


def _inspect_high_tier(profile, source, pcode_bytes, out_dir, root):
    return _inspect_bundled_project(
        profile, source, pcode_bytes, out_dir, root, max_entities=64, max_array_cells=4096,
        caps={"text", "tilemap", "audio", "fade", "save", "random", "background",
              "strings", "script_map"})


def _inspect_genesis(profile, source, pcode_bytes, out_dir, root):
    return _inspect_bundled_project(
        profile, source, pcode_bytes, out_dir, root, max_entities=40, max_array_cells=2048,
        caps={"text", "tilemap", "audio", "fade", "random", "background", "save"})


def _inspect_snes(profile, source, pcode_bytes, out_dir, root):
    return _inspect_bundled_project(
        profile, source, pcode_bytes, out_dir, root, max_entities=32, max_array_cells=1024,
        caps={"text", "tilemap", "audio", "fade", "random", "background", "save"})


def _inspect_ps1(profile, source, pcode_bytes, out_dir, root):
    return _inspect_bundled_project(
        profile, source, pcode_bytes, out_dir, root, max_entities=80, max_array_cells=4096,
        caps={"text", "tilemap", "audio", "fade", "save", "random", "background",
              "strings", "script_map"})


# Registry of project-level inspectors: add a new port by adding one entry here.
PORT_INSPECTORS = {
    "nes": _inspect_nes,
    "gb": _inspect_gb,
    "gbc": _inspect_gbc,
    "sms": _inspect_sms,
    "gg": _inspect_gg,
    "pce": _inspect_pce,
    "ngpc": _inspect_ngpc,
    "ngp": _inspect_ngp,
    "gba": _inspect_gba,
    "c64": _inspect_c64,
    "vic20": _inspect_vic20,
    "wswan": _inspect_wswan,
    "atari8": _inspect_atari8,
    "atari5200": _inspect_atari8,
    "atari7800": _inspect_atari7800,
    "lynx": _inspect_lynx,
    "apple2": _inspect_apple2,
    "bbc": _inspect_apple2,
    "msx": _inspect_msx,
    "zx": _inspect_atari8,
    "cpc": _inspect_atari8,
    "sg1000": _inspect_high_tier,
    "coleco": _inspect_high_tier,
    "genesis": _inspect_genesis,
    "snes": _inspect_snes,
    "ps1": _inspect_ps1,
    "dreamcast": _inspect_high_tier,
    "saturn": _inspect_high_tier,
    "n64": _inspect_high_tier,
    "neogeo": _inspect_high_tier,
    "jaguar": _inspect_high_tier,
    "msdos": _inspect_high_tier,
    "wasm": _inspect_high_tier,
    "windows": _inspect_high_tier,
    "linux": _inspect_high_tier,
    "macos": _inspect_high_tier,
    "portmaster": _inspect_high_tier,
}


# Native 8/16-bit ports that share make_native_8bit_assets.py but do not yet
# have a dedicated tuned entry in PROFILES / PORT_INSPECTORS.
GENERIC_NATIVE_8BIT_PORTS = {
    "c64", "vic20", "atari8", "atari5200", "atari7800",
    "lynx", "wswan", "apple2", "bbc", "msx", "zx", "cpc", "ngp",
}


def _fallback_profile(port: str) -> HardwareProfile:
    """Create a conservative PC-preflight profile for any other Macondo port."""
    macro = "MACONDO_" + re.sub(r"[^A-Za-z0-9]", "_", port).upper()
    return HardwareProfile(
        port=port, arch_bits=32, view=(320, 240),
        bg_tiles_max=4096, sprite_tiles_max=4096, bpp=8, colors_per_tile_max=256,
        bg_palettes_max=64, sprite_palettes_max=64, hw_tile_flip=True,
        sprite_index_bits=16, gid_index_mask=0xFFFF, sprites_per_frame=1024,
        sprites_per_line=1024, vblank_dma_bytes=65536, patch_queue_max=0,
        supported_compression=("NONE", "RLE", "LZSS"), rom_alignment=16,
        c_defines={macro: "1", "MACO_SPRITE_IDX_T": "uint16_t",
                   "MACO_GID_T": "uint16_t"})


def _inspect_generic_port(profile: HardwareProfile, source: Path, pcode_bytes: bytes,
                          out_dir: Path, root: Path) -> Dict:
    """Universal PC-side asset preflight for any port outside the tuned table."""
    if profile.port in GENERIC_NATIVE_8BIT_PORTS:
        from make_native_8bit_assets import SKY_DEFAULT
        return _inspect_native_8bit(profile, source, pcode_bytes, out_dir, root,
                                    max_array_cells=64, cam_y=0, sky=SKY_DEFAULT)
    return _inspect_bundled_project(
        profile, source, pcode_bytes, out_dir, root, max_entities=64, max_array_cells=4096,
        caps={"text", "tilemap", "audio", "fade", "save", "random", "background",
              "strings", "script_map"})


def diagnose_project(port: str, source: Path, out_dir: Path,
                     pcode: Optional[Path] = None,
                     compiler: Optional[Path] = None) -> Dict:
    """Package and diagnose a ``.maco`` project's assets for any Macondo port."""
    inspector = PORT_INSPECTORS.get(port)
    profile = PROFILES.get(port) or _fallback_profile(port)
    root = Path(__file__).resolve().parent.parent
    source = source.resolve()
    if not source.is_file():
        raise AssetPipelineError(f"[MISSING_SOURCE] source file not found: {source}")
    pcode_bytes = _compile_pcode(port, source, pcode, compiler, root)
    if inspector is None:
        return _inspect_generic_port(profile, source, pcode_bytes, out_dir, root)
    return inspector(profile, source, pcode_bytes, out_dir, root)


def diagnose_all_ports(source: Path, out_dir: Path,
                       compiler: Optional[Path] = None) -> Dict:
    """Run every registered port inspector on ``source`` and write ``summary.json``."""
    out_dir.mkdir(parents=True, exist_ok=True)
    results: Dict[str, Dict] = {}
    failed = 0
    for port in PORT_INSPECTORS:
        try:
            results[port] = diagnose_project(port, source, out_dir / port, compiler=compiler)
        except AssetPipelineError as error:
            failed += 1
            results[port] = {"port": port, "status": "ERROR", "error": str(error)}
            print(f"[{port.upper()}] ERROR | {error}")
    summary = {
        "source": str(source.resolve()),
        "ports_total": len(PORT_INSPECTORS),
        "ports_error": failed + sum(1 for r in results.values() if r.get("status") == "ERROR" and "error" not in r),
        "ports": results,
    }
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"\n=== SUMMARY ({source.name}) ===")
    for port, item in results.items():
        status = item.get("status", "ERROR")
        metrics = item.get("metrics", {})
        if metrics:
            print(f"  {port:8s} {status:20s} BG {metrics.get('bg_tiles', 0):4d}/{metrics.get('bg_tiles_max', 0):<4d} "
                  f"SPR {metrics.get('sprite_tiles', 0):3d} ARR {metrics.get('array_cells', 0)}")
        else:
            print(f"  {port:8s} {status:20s} {item.get('error', '')}")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True,
                        help="Target port name (tuned: " + ", ".join(sorted(PROFILES)) + "; or 'all', or any Macondo port)")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--sheet", type=Path, action="append")
    group.add_argument("--source", type=Path, help="Macondo .maco project to package and diagnose")
    parser.add_argument("--pcode", type=Path, help="Optional precompiled .pcode (with --source)")
    parser.add_argument("--compiler", type=Path, help="Optional path to macoc executable (with --source)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-dirty-cells", type=int, default=64)
    args = parser.parse_args()
    try:
        if args.port == "all":
            if args.source is None:
                raise AssetPipelineError("[INVALID_ARGS] --port all requires --source <main.maco>")
            summary = diagnose_all_ports(args.source, args.out, args.compiler)
            return 1 if summary["ports_error"] else 0
        if args.source is not None:
            report = diagnose_project(args.port, args.source, args.out, args.pcode, args.compiler)
            return 1 if report["status"] == "ERROR" else 0
        builder = BundleBuilder(PROFILES.get(args.port) or _fallback_profile(args.port))
        for sheet in args.sheet:
            builder.ingest_sheet(sheet.stem, sheet)
        export(builder, args.out, args.max_dirty_cells)
    except AssetPipelineError as error:
        print(error, file=sys.stderr)
        return 1
    flips = sum(1 for entry in builder.entries if entry["flip_x"] or entry["flip_y"])
    print(f"     entries {len(builder.entries)} | flip-reused {flips} | "
          f"unique 8x8 {len(builder.unique_tiles)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
