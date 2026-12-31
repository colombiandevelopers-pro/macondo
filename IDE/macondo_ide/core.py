# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Filesystem, search and configuration helpers (no GUI dependencies)."""
from __future__ import annotations

import codecs
import configparser
import fnmatch
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

APP_NAME = "Macondo IDE"
IDE_ROOT = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
# A frozen executable lives under IDE/dist/MacondoIDE.
if getattr(sys, "frozen", False) and IDE_ROOT.parent.name == "dist":
    IDE_ROOT = IDE_ROOT.parent.parent
CONFIG_DIR = IDE_ROOT / "config"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp"}
AUDIO_SUFFIXES = {".m8t", ".wav", ".ogg", ".mp3"}
TEXT_SUFFIXES = {".maco", ".m8t", ".h", ".hpp", ".c", ".cpp", ".cc", ".json", ".xml", ".tmx", ".tsx", ".tmj", ".tsj", ".txt", ".md", ".config", ".ini", ".py", ".sh", ".ps1", ".toml", ".yaml", ".yml", ".csv", ".glsl", ".vert", ".frag"}
SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".toolchain", "node_modules", ".macondo-backups"}
MAX_TEXT_SIZE = 16 * 1024 * 1024
PORT_FAMILY_ORDER = {"nano": 0, 8: 1, 16: 2, 32: 3, 64: 4}
# Hardware family per port, mirroring platform_bits[] in src/compiler/platform_preprocessor.h
# and MACO_NANO in examples/common/platform_caps.maco.
PORT_FAMILIES: dict[str, str | int] = {
    # Nano interpreter targets
    "atari2600": "nano", "gamecom": "nano", "intv": "nano", "vectrex": "nano", "vsmile": "nano",
    # 8-bit family
    "apple2": 8, "arduboy": 8, "astrocade": 8, "atari5200": 8, "atari7800": 8, "atari8": 8,
    "bbc": 8, "c128": 8, "c64": 8, "channelf": 8, "coco": 8, "coleco": 8, "cpc": 8,
    "dragon": 8, "gb": 8, "gbc": 8, "gg": 8, "lynx": 8, "mega65": 8, "megaduck": 8,
    "msx": 8, "msx2": 8, "nes": 8, "ngpc": 8, "odyssey2": 8, "oric": 8, "pc88": 8,
    "pce": 8, "plus4": 8, "pokemini": 8, "samcoupe": 8, "sg1000": 8, "sms": 8,
    "svision": 8, "thomson": 8, "uzebox": 8, "vic20": 8, "vmu": 8, "x1": 8, "x16": 8,
    "zx": 8, "zxnext": 8,
    # 16-bit family
    "atarist": 16, "cdi": 16, "genesis": 16, "neogeo": 16, "neogeocd": 16, "pc98": 16,
    "pico": 16, "segacd": 16, "snes": 16, "supracan": 16, "ti99": 16, "wswan": 16, "x68000": 16,
    # 32-bit family
    "3do": 32, "3ds": 32, "amiga": 32, "archimedes": 32, "cd32": 32, "fmtowns": 32,
    "gamecube": 32, "gba": 32, "gp32": 32, "gw_stm32": 32, "jaguar": 32, "loopy": 32,
    "msdos": 32, "nds": 32, "ngage": 32, "pcfx": 32, "pippin": 32, "playdate": 32,
    "pockstat": 32, "ps1": 32, "psp": 32, "saturn": 32, "sega32x": 32, "vb": 32,
    "vita": 32, "wasm": 32, "wii": 32, "xbox": 32,
    # 64-bit family
    "android": 64, "dreamcast": 64, "linux": 64, "macos": 64, "n64": 64,
    "portmaster": 64, "ps2": 64, "ps3": 64, "switch": 64, "windows": 64, "xbox360": 64,
}
_PORT_SUFFIXES = {"windows": ".exe", "linux": "", "macos": "",
                  "vectrex": ".vec", "intv": ".int", "atari2600": ".a26",
                  "gba": ".gba", "genesis": ".bin", "snes": ".sfc", "ps1": ".cue",
                  "dreamcast": ".cdi", "saturn": ".cue", "n64": ".z64", "jaguar": ".cof", "neogeo": ".zip", "gb": ".gb", "nes": ".nes",
                  "gbc": ".gbc", "sms": ".sms", "gg": ".gg", "pce": ".pce", "sg1000": ".sg", "coleco": ".col",
                  "msx": ".rom", "atari8": ".xex", "atari5200": ".a52", "lynx": ".lnx", "c64": ".prg", "wswan": ".ws",
                  "zx": ".tap", "cpc": ".dsk", "apple2": ".dsk", "bbc": ".ssd", "vic20": ".prg", "atari7800": ".a78",
                  "ngpc": ".ngc", "msdos": ".exe", "portmaster": ".zip", "wasm": ".html",
                  "gamecube": ".iso", "wii": ".iso", "nds": ".nds", "3ds": ".3dsx", "switch": ".nro",
                  "ps2": ".iso", "psp": ".pbp", "xbox": ".xbe", "android": ".apk",
                  "pcfx": ".cue", "3do": ".iso", "ti99": ".bin", "astrocade": ".bin",
                  "loopy": ".bin", "channelf": ".bin", "odyssey2": ".bin",
                  "xbox360": ".iso", "pc88": ".d88", "fmtowns": ".iso", "cdi": ".cue",
                  "pokemini": ".min", "coco": ".ccc", "x68000": ".xdf", "amiga": ".adf", "ps3": ".pkg",
                  "ngage": ".sis", "vita": ".vpk", "vb": ".vb", "playdate": ".pdx", "gw_stm32": ".bin",
                  "neogeocd": ".cue", "segacd": ".cue", "atarist": ".st", "sega32x": ".32x", "svision": ".sv", "arduboy": ".hex", "pockstat": ".gme", "vmu": ".vms", "megaduck": ".bin", "plus4": ".prg", "oric": ".tap", "x16": ".prg", "dragon": ".cas", "thomson": ".k7", "uzebox": ".uze", "pico": ".bin", "c128": ".prg", "msx2": ".rom", "samcoupe": ".mgt", "x1": ".d88", "zxnext": ".nex", "mega65": ".prg", "cd32": ".iso", "pc98": ".hdm", "archimedes": ".img", "gp32": ".fxe", "supracan": ".bin", "vsmile": ".bin", "gamecom": ".bin", "pippin": ".iso"}
PORT_DISPLAY_NAMES = {
    "n64": "N64", "neogeo": "Neo Geo", "jaguar": "Atari Jaguar", "gbc": "Game Boy Color",
    "sms": "Master System", "gg": "Game Gear", "pce": "PC Engine",
    "sg1000": "SG-1000", "coleco": "ColecoVision", "atari8": "Atari 8-bit",
    "atari5200": "Atari 5200", "lynx": "Atari Lynx", "c64": "Commodore 64",
    "wswan": "WonderSwan", "msx": "MSX", "zx": "ZX Spectrum", "cpc": "Amstrad CPC",
    "apple2": "Apple II", "bbc": "BBC Micro", "vic20": "Commodore VIC-20",
    "atari7800": "Atari 7800", "ngpc": "Neo Geo Pocket Color", "msdos": "MS-DOS",
    "portmaster": "PortMaster", "wasm": "WebAssembly",
    "vectrex": "Vectrex", "intv": "Intellivision", "atari2600": "Atari 2600",
    "gamecube": "GameCube", "wii": "Wii", "nds": "Nintendo DS",
    "3ds": "Nintendo 3DS", "switch": "Switch",
    "ps2": "PlayStation 2", "psp": "PlayStation Portable",
    "xbox": "Xbox", "android": "Android",
    "pcfx": "PC-FX", "3do": "3DO", "ti99": "TI-99/4A",
    "astrocade": "Bally Astrocade", "loopy": "Casio Loopy",
    "channelf": "Fairchild Channel F", "odyssey2": "Odyssey 2",
    "xbox360": "Xbox 360", "pc88": "NEC PC-88",
    "fmtowns": "FM Towns", "cdi": "Philips CD-i",
    "pokemini": "Pokemon Mini", "coco": "TRS-80 CoCo",
    "x68000": "Sharp X68000", "amiga": "Amiga / AGA",
    "ps3": "PlayStation 3",
    "ngage": "Nokia N-Gage", "vita": "PS Vita",
    "vb": "Virtual Boy", "playdate": "Playdate",
    "gw_stm32": "Game & Watch (STM32)",
    "neogeocd": "Neo Geo CD", "segacd": "Sega CD",
    "atarist": "Atari ST / STE", "sega32x": "Sega 32X", "svision": "Watara Supervision",
    "arduboy": "Arduboy", "pockstat": "Sony PocketStation", "vmu": "Sega Dreamcast VMU",
    "megaduck": "Mega Duck / Cougar Boy", "plus4": "Commodore Plus/4", "oric": "Oric Atmos",
    "x16": "Commander X16", "dragon": "Dragon 32/64", "thomson": "Thomson MO5",
    "uzebox": "Uzebox", "pico": "Sega Pico", "c128": "Commodore 128", "msx2": "MSX2",
    "samcoupe": "SAM Coupe", "x1": "Sharp X1", "zxnext": "ZX Spectrum Next",
    "mega65": "MEGA65", "cd32": "Amiga CD32", "pc98": "NEC PC-98",
    "archimedes": "Acorn Archimedes", "gp32": "GamePark GP32", "supracan": "Super A'Can",
    "vsmile": "VTech V.Smile", "gamecom": "Tiger Game.com", "pippin": "Bandai Pippin",
}


def port_base_label(port: str) -> str:
    return PORT_DISPLAY_NAMES.get(
        port, port.upper() if port in {"gb", "nes", "gba", "snes", "ps1"} else port.capitalize())


def port_family_tag(port: str) -> str:
    family = PORT_FAMILIES.get(port, 64)
    return "nano" if family == "nano" else f"{family}bit"


def _port_sort_key(port: str) -> tuple[int, str]:
    family = PORT_FAMILIES.get(port, 64)
    return (PORT_FAMILY_ORDER.get(family, 99), port_base_label(port).lower())


PORTS = {port: _PORT_SUFFIXES[port] for port in sorted(_PORT_SUFFIXES, key=_port_sort_key)}
# Cached catalogues.  retroarch_cores.py and retrobat_systems.py write these
# files; the editor reads them at startup instead of scanning emulators.
CORE_CATALOG_FILE = "retroarch_cores.json"
RETROBAT_CATALOG_FILE = "retrobat_systems.json"
EXPERIMENTAL_PORTS = {"dreamcast", "saturn", "n64", "jaguar", "neogeo", "gb", "nes", "gbc", "sms", "gg", "pce",
                      "sg1000", "coleco", "msx", "atari8", "atari5200", "lynx", "c64", "wswan",
                      "zx", "cpc", "apple2", "bbc", "vic20", "atari7800", "ngpc", "msdos",
                      "portmaster", "wasm", "vectrex", "intv", "atari2600",
                      "gamecube", "wii", "nds", "3ds", "switch",
                      "ps2", "psp", "xbox", "android",
                      "pcfx", "3do", "ti99", "astrocade", "loopy", "channelf", "odyssey2",
                      "xbox360", "pc88", "fmtowns", "cdi",
                      "pokemini", "coco", "x68000", "amiga", "ps3",
                      "ngage", "vita", "vb", "playdate", "gw_stm32",
                      "neogeocd", "segacd", "atarist", "sega32x", "svision", "arduboy", "pockstat", "vmu", "megaduck", "plus4", "oric", "x16", "dragon", "thomson", "uzebox", "pico", "c128", "msx2", "samcoupe", "x1", "zxnext", "mega65", "cd32", "pc98", "archimedes", "gp32", "supracan", "vsmile", "gamecom", "pippin"}
# Short explanations shown in the export dialog.
PORT_NOTES = {
    "dreamcast": "Self-boot MIL-CD (.cdi); graphics/audio are files on the disc, not embedded in the ELF. .elf is diagnostic only.",
    "genesis": "Native AOT of the selected script; 16x16 sprites, .m8t tones and RAM-only scores.",
    "gba": "Native AOT code; hardware tile scroll, 16x16 sprites, .m8t tones and SRAM (examples/platform8bit).",
    "jaguar": "Native AOT code; pre-rendered maps, blitter sprites and .m8t audio. RAM-only scores (examples/platform8bit).",
    "sg1000": "Native Z80; TMS9918 fixed palette, monochrome sprites, pixel-exact 8-phase scroll, 8 entities and .m8t tones.",
    "coleco": "Native Z80; TMS9918 fixed palette, monochrome sprites, pixel-exact 8-phase scroll, 8 entities. Requires emulator BIOS.",
    "n64": "Native AOT; pre-rendered maps, 16x16 sprites and PCM WAV. RAM-only scores. Tested in ParaLLEl; Project64 3.x display compatibility is still pending.",
    "saturn": "Native AOT; pre-rendered VDP2 maps, 16x16 sprites and PCM WAV; ordered fades. RAM-only scores (platform8bit).",
    "neogeo": "Native AOT; hardware map strips, 16x16 sprites and WAV converted to ADPCM-A. RAM-only scores; use the companion software-list XML in MAME.",
    "snes": "Native code (ahead-of-time compiled); unsupported scripts are rejected.",
    "gb": "Native AOT; 16x16 monochrome sprites, source functions, text, Tiled maps and .m8t tones; 8 entities.",
    "nes": "Native AOT; 16x16 sprites, source functions, text, Tiled maps and .m8t tones; 8 entities, NROM/CHR-RAM.",
    "gbc": "Native code; 16x16 colour sprites, Tiled platform maps and .m8t tones (see examples/platform8bit).",
    "sms": "Native code; 16x16 colour sprites, Tiled platform maps and .m8t tones (see examples/platform8bit).",
    "gg": "Native code; 16x16 colour sprites, Tiled platform maps and .m8t tones (see examples/platform8bit).",
    "pce": "Native code; 16x16 colour sprites, Tiled platform maps and .m8t tones (see examples/platform8bit).",
    "msx": "Native Z80; TMS9918 Graphics II, eight-phase scroll, monochrome sprites and AY tones.",
    "atari8": "Native 6502; ANTIC mode-E bitmap, software sprites, POKEY tones; requires BASIC disabled.",
    "atari5200": "Native 6502; ANTIC mode-E 160x128 viewport, software sprites and POKEY tones.",
    "lynx": "Native 65C02; direct 160x102 4bpp framebuffer, software sprites and compiled .m8t tables.",
    "c64": "Native 6502; VIC-II hires playfield, hardware sprites, raster-split HUD and SID tones.",
    "wswan": "Native V30MZ; libws 4bpp tile/sprite screen, streamed columns and .m8t tables.",
    "zx": "Native Z80; 256x192 software bitmap, ULA attributes, Kempston/QAOP input and beeper tones (.tap).",
    "cpc": "Native Z80; Mode 1 320x200 software bitmap, AY tones and K1 joystick/matrix input (.dsk); spills asset arrays to AMSDOS ASSETS.BIN @ $0800 when overflowing $4000..$B7FF.",
    "apple2": "Native 6502; HGR 280x192 software bitmap, one-bit speaker and keyboard input. ProDOS disk with GAME/STARTUP (.dsk); spills asset arrays to ASSETS @ $A000 when overflowing $4000..$9FFF.",
    "bbc": "Native 6502; Mode 5 160x256 software bitmap, SN76489 tones and matrix input (.ssd); automatically spills EXTCODE @ $0400 and ASSETS @ $0E00 via OSFILE when overflowing $1900..$579F.",
    "vic20": "Native 6502; VIC-I character playfield, software sprites, colour RAM and VIC tones; needs 8 KiB+ RAM (.prg).",
    "atari7800": "Native 6502; Maria 160A direct window (160x64), TIA tones and joystick; 4 KiB RAM profile (.a78).",
    "ngpc": "Native TLCS-900/H; K2GE 2bpp tiles, 64 sprites, 16 palettes, streamed columns and T6W28 tones (.ngc).",
    "msdos": "Native 32-bit DJGPP + Allegro 4; 320x240 RGB565 software framebuffer, Sound Blaster/PCM WAV audio and .SAV persistence (.exe).",
    "portmaster": "Native aarch64 (glibc 2.31) + SDL2 + OpenGL ES 2.0; external assets in $GAMEDIR/ASSETS/, dynamic screen scaling, gamecontrollerdb.txt and launch script (.zip).",
    "wasm": "Native WebAssembly (Emscripten + SDL2); self-contained HTML5 canvas, WebAudio PCM and localStorage persistence (.html).",
    "vectrex": "Native 6809 Nano runtime; vector shapes, BIOS text, 8 entities, original kernel (no BIOS ROM included).",
    "intv": "Native CP1610 Nano runtime; STIC cards, four entities, text/score, hand controller and PSG beep. Needs exec.bin/grom.bin.",
    "atari2600": "Native 6507 Nano runtime; two entities, TIA playfield graphics, joystick fire and TIA beep, no in-game text (README/port note).",
    "gamecube": "Native AOT (devkitPPC/libogc); bootable GCM disc image (.iso) with cleanroom PPC apploader and external ASSETS/ read via DVD_ReadPrio, 320x240 RGB565 GX texture, AESND PCM and 2048-byte memory-card saves (also accepts .dol).",
    "wii": "Native AOT (devkitPPC/libogc); unencrypted homebrew Wii disc image (.iso, no common key) with cleanroom PPC apploader and external ASSETS/ read via DI_Read, 320x240 GX texture, AESND PCM, Wii Remote input and sd:/ MCS3 saves (also accepts .dol).",
    "nds": "Native AOT (devkitARM/libnds); external assets under nitro:/ASSETS/, 320x240 BGR555 canvas on the mode-5 bitmap BG, maxmod PCM and sd:/ saves (.nds).",
    "3ds": "Native AOT (devkitARM/libctru); external assets in RomFS (romfs:/ASSETS/), 320x240 canvas on the top screen, NDSP PCM and sdmc:/ MCS3 saves (.3dsx).",
    "switch": "Native AOT (devkitA64/libnx); external assets in RomFS (romfs:/ASSETS/), 320x240 canvas scaled to 720p, audout PCM and MCS3 saves next to the NRO (.nro).",
    "ps2": "Native AOT CD/DVD ISO9660 image (.iso); SYSTEM.CNF + BOOT.ELF with external graphics, audio and video resources under ASSETS/ (loaded via libcdvd). gsKit 320x240 RGB565 framebuffer, embedded audsrv IOP module and libpad input.",
    "psp": "Native AOT; external assets packed in DATA.PSAR outside macondo.elf, GU 320x240 RGB565 framebuffer, hardware PCM audio and controller input (.pbp EBOOT).",
    "xbox": "Native AOT with nxdk/SDL2; external assets under D:\\ASSETS\\ (included in xISO), 320x240 scaled to 640x480, queued PCM audio and Xbox controller input (.xbe).",
    "android": "Native AOT NativeActivity; external assets stored in APK assets/ASSETS/ (loaded via AAssetManager), EGL/GLES2 320x240 canvas, OpenSL ES PCM audio and key/gamepad input (.apk).",
    "pcfx": "Phase 5 Native AOT (NEC PC-FX V810); bootable Mode-1 CUE/BIN CD image with KING BG0 256-colour bitmap video, FX-PAD input and SoundBox PSG tones. Boot sector template extracted at build time from user-supplied PC-FX BIOS; validated in mednafen_pcfx.",
    "3do": "Phase 5 Native AOT (3DO ARM60/Portfolio); trapexit 3do-devkit in .toolchain/3do-devkit (Norcroft ARM C, armlink, modbin, 3dt) builds a signed OperaFS .iso with 320x240 15-bit RGB video, sprites, tilemap, text, control pad input and square.dsp/mixer2x2 audio. Requires user-supplied 3DO BIOS in Opera; validated in opera.",
    "ti99": "Phase 5 Native AOT (TMS9900 + TMS9918A); 16 KiB paged cartridge (.bin) built with TMS9900 GCC 4.4 in .toolchain/tms9900-gcc/tigcc: Graphics II 256x192 quantized tilemaps, 16x16 hardware sprites, font text and SN94624 tone audio. Run in MAME ti99_4a with 32 KiB RAM upgrade and user-supplied ti99_4a.zip; validated.",
    "astrocade": "Phase 5 Native AOT (Z80); 256 KiB banked cartridge (.bin) with 160x102 2bpp bitmap, 4-colour sprites/text, Tiled maps, banked assets, Bally tone audio and Blue Ram 32K expansion. Run in MAME with -exp blue_ram_32k -cart game.bin and user-supplied Astrocade BIOS.",
    "loopy": "Phase 5 Native AOT (Hitachi SH7021 big-endian); 2 MiB cartridge ROM (.bin, 16-bit word byte-swapped for MAME's raw casloopy slot) with 256x224 8bpp bitmap VRAM, 8-bit palette sprites/text, DMA map rows and double-buffered VDP pages. D-pad/Start/A input via raw gamepad registers; .m8t tone assets play through the uPD937 MIDI synth over SCI1. MAME has no emulated Loopy sound (use LoopyMSE/CLoopy/Gloopy with the sound BIOS or real hardware to hear it); run in MAME with -cart game.bin and user-supplied casloopy.zip BIOS.",
    "channelf": "Phase 5 Native AOT (Fairchild F8); static zero-stack direct-asm backend assembles P-code to .f8 with naken_asm into an 8 KiB padded cartridge ROM (.bin), 128x64 hardware-rendered sprites/text/continuous tone audio; validated in FreeChaF with user-supplied Channel F BIOS.",
    "odyssey2": "Phase 5 Native AOT (Intel 8048 + 8244 VDC); static zero-stack direct-asm backend assembles P-code to .8048 with naken_asm into a 3 KiB flat cartridge ROM (.bin), 160x200 VDC sprites/text/continuous audio; validated in O2EM with user-supplied o2rom.bin BIOS.",
    "xbox360": "Phase 4 Native AOT (Xenon PowerPC, open-source xsdk in .toolchain/xsdk-gcc + .toolchain/xsdk); bootable XISO disc image (.iso) packing default.xex + xbox360.mac with 320x240 RGB565 canvas, 1280x720 display/VdSwap fallback, controller input and 48 kHz xsdk audio (also accepts .xex). Validated in Xenia Edge libretro.",
    "pc88": "Phase 4 Native AOT (NEC PC-88 Z80); z88dk +pc88 .d88 boot image with 640x200 8-colour GVRAM bitplanes, tilemap/sprites, keyboard-matrix input and YM2203 SSG tones. Spills TONES.BIN/GRAPHICS.BIN to D88 sectors (12 KiB cache @ 0xC000..0xEFFF + 256 B PPI sector streaming) when BSS >= 0xB800. Validated in Quasi88 with user-supplied PC-88 BIOS.",
    "fmtowns": "Phase 4 Native AOT (FM Towns x86/32-bit); DJGPP + IPL4 loader + ISO9660 (.iso). Requires FM Towns BIOS in system/geartowns (or configured system dir).",
    "cdi": "Phase 4 Native AOT (Philips CD-i SCC68070/CD-RTOS); TwBurn cdi-sdk (xcc/l68/fixmod) in .toolchain/cdi-sdk + native Green Book master (tools/cdi-native-master/cdi_master.py, no DOSBox) build a bootable .cue/.bin with a CD-RTOS module, 384x280 MCD212 CLUT7 video (320x240 4bpp canvas), text/sprites/tilemap, pointer/D-pad input and D_ASTRO soundmap audio. Requires user-supplied CD-i BIOS in same_cdi. Controls in RetroArch SAME CDi: press RetroPad A (keyboard X by default) on 'PLAY CD-I' to launch the disc; inside the game, D-pad/Arrows move, RetroPad Y (A) is ENTER and B (Z) is FIRE.",
    "pokemini": "Phase 3 Native AOT (Pokemon Mini S1C88); 64 KiB .min cartridge built with TASKING C88 c88tools in .toolchain/pokemini/c88tools: 96x64 1bpp PRC frame-buffer renderer, pre-shifted 16x16 sprites, maps, 5x7 text, input keypad and Timer3/PTM_C tones. Run in RetroArch PokeMini with user-supplied bios.min; validated.",
    "coco": "Phase 3 Native AOT (TRS-80 Color Computer 3 6809); 32 KiB .ccc cartridge built with CMOC/LWTOOLS: 160x192 4-colour GIME 2bpp sprites/text/tilemaps, hardware HVEN scrolling, PIA1 DAC tones and keyboard input. Run in MAME coco3 with 512 KiB RAM; validated.",
    "x68000": "Phase 3 Native AOT (Sharp X68000 68000); 1232 KiB .xdf loader uses IOCS _B_READ, 512x512 16-colour GVRAM mode 4 (320x200 game viewport), YM2151 OPM audio and PIA joystick input. Spills GRAPHICS.BIN/TONES.BIN to XDF sectors (MPA1 @ 0x0000F800) when exceeding 832 KiB RAM. Requires Keropi BIOS (iplrom.dat + cgrom.dat) in RetroArch system/keropi/; validated in px68k.",
    "amiga": "Phase 3 Native AOT (Amiga OCS/ECS 68000); checksummed 880 KiB .adf bootblock loads the game via trackdisk.device, 320x200 16-colour 4-bitplane video/copper, Paula audio and joystick input. Spills GRAPHICS.BIN/TONES.BIN to ADF sectors (MPA1 @ 0x0000F800) when exceeding 440 KiB Chip RAM. Validated in PUAE with AROS or Kickstart.",
    "ps3": "Phase 3 Native AOT (PlayStation 3 Cell PPU/RSX); installable .pkg (NPDRM EBOOT.BIN + PARAM.SFO + ICON0.PNG + external USRDIR/ASSETS/) built with the open-source PS3DK toolchain in .toolchain/ps3dk: 320x240 RGBA5551 software canvas scaled 3x on a 1280x720 RSX transfer-scale display, pad input and CellAudio 48 kHz stereo PCM. Run in RetroArch RPCS3 with legal local system/rpcs3 firmware (dev_flash); validated.",
    "ngage": "Phase 2 Native AOT (Nokia N-Gage ARMv4T); real Symbian 6.1 EKA1 E32 old-format SIS with 176x208 RGB444 HAL framebuffer, Windowserver IPC input and deduplicated assets; validated in EKA2L1 Qt (NEM-4). No EKA1 audio path yet.",
    "vita": "Phase 2 Native AOT (PS Vita ARMv7-A via open-source VitaSDK in .toolchain/vitasdk); signed .vpk (SELF eboot.bin + param.sfo + external app0:/ASSETS/) with SceDisplay 960x544 A8B8G8R8 output of a 320x240 RGB565 canvas scaled 2x, SceCtrl pad input and SceAudioOut 48 kHz stereo PCM; RAM-only saves. Validated in Vita3K libretro with legal local firmware.",
    "vb": "Phase 2 Native AOT (Virtual Boy V810); power-of-two .vb with software-rendered 384x224 2bpp VIP framebuffers (4 red shades), tilemap/sprites/text, VSU tones and serial gamepad input. Built with bundled .toolchain/llvm-v810; validated in mednafen_vb.",
    "playdate": "Phase 2 Native AOT (Playdate Cortex-M7 via SDK C API); 400x240 1-bit LCD (320x240 viewport) with glyph/sprites/tilemap, D-pad/A (ENTER) / B (FIRE) input and AudioSource square-wave tones. Builds pdex.dll (Simulator) and pdex.bin (device) into a .pdx; validated in Playdate Simulator 2.6.2.",
    "gw_stm32": "Phase 2 Native AOT (Game & Watch 2020/2021 STM32H7B0); real raw .bin with Cortex-M7 vector table/linker, LTDC 320x240 RGB565 framebuffer and GPIO input, compact runtime tilemaps; validated in GWemu (not SM5xx). Audio stub only.",
    "neogeocd": "Phase 1 Native AOT (Neo Geo CD 68000); ISO9660 IPL.TXT + PRG.PRG (.cue/.bin). Validated in NeoCD with user BIOS.",
    "segacd": "Phase 1 Native AOT (Sega CD / Mega-CD 68000); freestanding Genesis VDP/PSG runtime in Word RAM + ISO9660 payload, region security program extracted at build time from local legal BIOS (.cue/.bin). Validated in Genesis Plus GX and PicoDrive.",
    "atarist": "Phase 1 Native AOT (Atari ST/STE 68000); 720 KiB .st floppy with XBIOS Floprd boot-sector payload loader, Shifter 320x200 16-colour bitplanes, IKBD input and YM2149 tones. Spills GRAPHICS.BIN/TONES.BIN to ST sectors (MPA1 @ 0x0000F800) when exceeding 428 KiB RAM. Validated in Hatari with TOS/EmuTOS.",
    "svision": "Level 1 Native AOT (Watara Supervision 65C02); 32 KiB .sv cartridge built with the cc65 supervision target: 160x160 2-bit LCD with XPOS byte scrolling, deduplicated 2bpp tiles, masked software sprites, 5x7 text, two square channels. Validated in Potator and MAME svision.",
    "arduboy": "Level 1 Native AOT (Arduboy ATmega32u4); Intel HEX built with avr-gcc in .toolchain/avr-gcc: 128x64 SSD1306 1-bit with ordered-dither tiles in OLED page layout, masked sprites, pixel scrolling, flash-resident assets and one Timer3 piezo channel. Validated in Ardens.",
    "plus4": "Level 2 Native AOT (Commodore Plus/4, TED 7501/8501, 64 KiB); .prg built with the cc65 plus4 target: 40x25 hires characters with per-cell colours from the 121-colour TED palette, precomputed map columns, software sprites in characters, 2 TED tone channels. Validated in the VICE xplus4 libretro core.",
    "oric": "Level 2 Native AOT (Oric Atmos, 6502 at 1 MHz, 48 KiB); autorun .tap built with the cc65 atmos target: 240x200 HIRES with serial attributes (paper + per-scanline ink in columns 0-1, 38 six-pixel tile columns), precomputed map columns redrawn only where the tile changes, OR-drawn software sprites, AY-3-8912 tones through the VIA, keyboard matrix input. Validated in Oricutron.",
    "x16": "Level 2 Native AOT (Commander X16, 65C02 at 8 MHz, VERA); .prg built with the cc65 cx16 target: 4bpp tile layer 0 holding the whole 80x30 map with pixel-smooth hardware scroll, layer 1 text, 16x16 4bpp hardware sprites, 12-bit palettes with pre-faded tables, VERA PSG tones, KERNAL joystick_get input. Validated in x16emu r49.",
    "dragon": "Level 2 Native AOT (Dragon 32/64, Motorola 6809 at 0.89 MHz, 32 KiB); .cas cassette image (Dragon tape blocks, CLOADM:EXEC autorun) built with CMOC/LWTOOLS: PMODE 4 256x192 1bpp with luminance-dithered tiles, precomputed map columns redrawn only where the tile changes, pixel-exact masked software sprites (MUL shifts), 6-bit DAC tones during the frame wait, keyboard matrix input. Validated in XRoar.",
    "thomson": "Level 2 Native AOT (Thomson MO5, Motorola 6809 at 1 MHz, 48 KiB); built with CMOC/LWTOOLS: 320x200 forme/colour video RAM (two colours per 8x1 cell), tiles and sprites quantised to the 16-colour palette, pixel-exact software sprites, 1-bit buzzer tones, keyboard input. Validated in the Theodore libretro core.",
    "uzebox": "Level 2 Native AOT (Uzebox, ATmega644 at 28.636 MHz, 4 KiB RAM, 64 KiB flash); .uze image built with avr-gcc and Macondo's own video/sound kernel (not the official Uzebox kernel): 28x26 tiles of 8x8 at 1 byte per pixel (224x208), software sprites in 32 RAM tiles, coarse 8-pixel scrolling, two square-wave channels at the 15.7 kHz line rate, SNES pad. Validated in the Uzem libretro core.",
    "megaduck": "Level 2 Native AOT (Mega Duck / Cougar Boy, Sharp SM83); .bin cartridge built with GBDK-2020 (-msm83:duck) from the Game Boy runtime: 160x144 4-shade LCD, hardware tile scroll, 8x16 sprites, 2 square channels. Validated in the SameDuck libretro core.",
    "vmu": "Level 1 direct P-code to LC86K assembly (Sega Dreamcast VMU, Sanyo LC86K 8-bit); .vms game file assembled by tools/lc86k_asm.py: 48x32 1-bit LCD composed in 8-line bands, 8x8 tiles with pixel scrolling, masked 16x16 sprites, 3x5 font and a Timer 1 PWM square-wave channel. Validated in MAME (svmu). No libretro core.",
    "pockstat": "Level 1 Native AOT (Sony PocketStation ARM7TDMI); .gme memory-card image built with devkitARM: 32x32 1-bit LCD with ordered-dither tiles in scanline-word layout, masked sprites, pixel scrolling, flash-resident assets read with 16/32-bit loads and one Timer 1 DAC square-wave channel. Validated in MAME (pockstat) and the Pokket libretro core.",
    "pico": "Level 3 Native AOT (Sega Pico, 68000 + Mega Drive VDP, no Z80/YM2612); .bin cartridge with the \"SEGA PICO\" header built from the Genesis SGDK runtime: 320x224 tiles and hardware scroll, 16x16 sprites, SN76489 PSG music/effects, input from the Pico I/O port $800003 (red button = A, pen button = B/Start). Validated in the PicoDrive libretro core.",
    "c128": "Level 3 Native AOT (Commodore 128 in C128 mode, 8502, 40-column VIC-IIe); .prg loading at $1C01 built with the cc65 c128 target from the C64 runtime: hires character playfield with per-cell colours and pixel scroll, 8 hardware sprites, SID tones, joystick port 2. The CPU runs at 2 MHz (FAST) in the vertical border. Validated in the VICE x128 libretro core.",
    "msx2": "Level 3 Native AOT (MSX2, V9938); 32 KiB .rom from the MSX runtime in Graphic 3 (SCREEN 4) with sprite mode 2: 8 sprites per line, per-line sprite colours, pixel-exact 8-phase scroll, AY tones. Validated in blueMSX with the MSX2 C-BIOS machine.",
    "samcoupe": "Level 3 Native AOT (SAM Coupe, Z80B 6 MHz); bootable .mgt (z88dk +sam, SAMDOS) from the ZX runtime in MODE 1 (Spectrum layout), SAA1099 tones, keyboard/joystick on keys 6-0; spills asset arrays to SAMDOS ASSETS (track 70, VL1772 @ $4000) when overflowing RAM. Validated in MAME (samcoupe) with the user's ROM 3.0; also runs in SimCoupe.",
    "x1": "Level 3 Native AOT (Sharp X1, Z80A 4 MHz); IPL-bootable .d88 (z88dk +x1) from the ZX runtime with an X1 backend: RAM shadow flushed by dirty cells to the three GRB graphics planes through 16-bit OUT (C), CRTC start-address hardware scroll, PSG tones, PSG joystick; spills asset arrays to cylinders 35..39 (MB8877A @ $A000) when overflowing RAM. Validated in the X Millennium (x1) libretro core.",
    "zxnext": "Level 3 Native AOT (ZX Spectrum Next); .nex (z88dk +zxn) from the ZX runtime with the CPU at 28 MHz (NextReg $07), AY tones, Kempston/Sinclair/QAOP input; spills asset arrays into NEX bank 8 (MMU3 $6000..$7FFF) when overflowing RAM. Validated in ZEsarUX (TBBlue).",
    "mega65": "Level 3 Native AOT (MEGA65 in C64 mode); .prg from the C64 runtime with the CPU at 40.5 MHz (POKE 0,65): VIC-II character playfield, hardware sprites, SID tones. Validated in Xemu (xmega65) with the user's MEGA65.ROM.",
    "archimedes": "Level 4 Native AOT (Acorn Archimedes, RISC OS 3); Norcroft ARM C (3DO devkit) absolute program on a 720 KiB DOS disc (*LOAD ADFS::0.$.GAME 8000 then *GO 8000): mode 9 320x256 16 colours with two screen banks, OS_Byte key scan, Sound_Control tones. Spills GRAPHICS/TONES to the FAT12 disc and loads them into RMA via OS_Module/OS_File when exceeding 600 KiB Next slot. Validate with tools/run_archimedes_mame.py (MAME aa440, RISC OS 3.11).",
    "gp32": "Level 4 Native AOT (GamePark GP32, ARM920T); devkitARM .fxe for the Free Launcher plus an open boot ROM (<name>.bootrom.bin) for MAME: 320x240 RGBA5551 canvas rotated to the portrait LCD, GPIO buttons, 16 kHz PWM-IRQ square-wave tones on IIS. Validate with tools/run_gp32_mame.py.",
    "pc98": "Level 4 Native AOT (NEC PC-9801/9821); bootable 2HD .hdm whose IPL reads the game with INT 1Bh and enters flat 32-bit mode: 640x400 16-colour analog GVRAM (4 planes, pixel-doubled), keyboard 8251, SSG tones on the OPN/OPNA. Spills GRAPHICS.BIN/TONES.BIN via A20/Unreal Mode to 0x00100000 (MPA1 LE @ 0x0009F800) when exceeding 508 KiB conventional RAM. Needs a 386+; full speed with a 486-class clock (np2kai_clk_mult >= 16).",
    "cd32": "Level 4 Native AOT (Amiga CD32); bootable ISO9660 with an AmigaDOS loader and the Amiga runtime built for the 68EC020: 320x200 16-colour bitplanes + copper, CD32 pad, Paula tones. The boot trademark is unpacked from your kick40060.CD32.ext at build time.",
    "supracan": "Level 5 Native AOT (Funtech Super A'Can, 68000); flat cartridge .bin: level map on a hardware VDP scroll layer (deduplicated tiles), 16x16 sprites as VDP hardware sprites, text/HUD on a tile-order overlay layer uploaded by DMA, UM6619 PCM square tones. Validate with tools/emulators/supracan/acanemu.exe (MAME's driver is preliminary and needs umc6650.bin).",
    "vsmile": "Level 5 Nano (VTech V.Smile, Sunplus u'nSP); cartridge .bin with the Nano P-code interpreter written in u'nSP assembly: hardware sprites from the game's 16x16 sprite assets, 8x8 text tile layer, joystick over the UART, .m8t effects on SPU channel 0 and looping .m8t music on channel 1. Games outside the Nano subset build the portable fallback scene. Validate with tools/run_vsmile_mame.py (MAME vsmile + your vsmile.zip).",
    "gamecom": "Level 5 Nano (Tiger Game.com, Sharp SM8521); 32 KiB cartridge .bin with the Nano P-code interpreter in SM8500 assembly (tools/nanoasm/asm_sm8500.py): 200x160 4-shade LCD drawn with the LCD DMA (8x8 font, clipped 16x16 sprites from the game's assets, two VRAM pages), keypad input, .m8t effects on SG0 and looping .m8t music on SG1. The build writes the header check the kernel requires, so the console starts the game at power-on. Validate with tools/run_gamecom_mame.py (MAME gamecom + your gamecom.zip).",
    "pippin": "Level 5 Native AOT (Bandai Pippin, PowerPC 603); HFS CD .iso booted by Macondo's own 68k boot blocks (tools/pippin/boot.S), which load and relocate the bare PowerPC game image (devkitPPC + tools/pippin/elfimage.py) and enter it through the ROM's Mixed Mode; no Mac OS files are needed: 320x240 canvas doubled to the 640x480 Taos screen the ROM sets up (16 or 8 bpp), AppleJack pad switched to its native protocol and read through an ADB service routine, keyboard from the ROM key map, .m8t tones mixed into 22050 Hz stereo and streamed to the AWACS codec by DBDMA. Validate with tools/run_pippin_dingus.py (DingusPPC built in tools/emulators/dingusppc + your Kinka 1.3 ROM; --pad plays the AppleJack from the keyboard, --live-audio plays the sound in real time).",
    "sega32x": "Phase 1 Native AOT (Sega 32X); Genesis/MD 68k runtime with sprites, Tiled scroll, HUD text and audio wrapped in a 32X ROM (.32x). Validated in PicoDrive and BlastEm.",
}


def port_label(port: str) -> str:
    label = f"{port_base_label(port)} ({port_family_tag(port)})"
    return label + (" (experimental)" if port in EXPERIMENTAL_PORTS else "")


def _search_fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", str(text).casefold())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


_PORT_SEARCH_ALIASES = {
    "gb": "game boy",
    "gba": "game boy advance",
    "nes": "nintendo entertainment system",
    "snes": "super nintendo",
    "ps1": "playstation",
    "pce": "turbografx",
    "genesis": "mega drive",
    "ngpc": "neo geo pocket",
}


def console_matches_query(query: str, port: str, label: str | None = None) -> bool:
    """True when every word of *query* appears in the console label or port id.

    Diacritics and case are ignored so "pokemon", "CASIO loopy" or "game boy"
    all work and a multi-word query narrows the list without needing exact text.
    """
    tokens = _search_fold(query).split()
    if not tokens:
        return True
    shown = label if label is not None else port_label(port)
    alias = _PORT_SEARCH_ALIASES.get(port, "")
    haystack = _search_fold(f"{shown} {port} {alias}")
    return all(token in haystack for token in tokens)


def atomic_write(path: Path, data: bytes) -> None:
    """Replace a file only after all bytes have been written successfully."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".macondo-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists():
            shutil.copymode(path, temporary)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def load_json(path: Path, fallback):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return fallback


def save_json(path: Path, data) -> None:
    atomic_write(path, (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))


def default_retroarch() -> str:
    """Return the RetroArch executable configured for this machine."""
    env_value = os.environ.get("MACONDO_RETROARCH", "").strip()
    if env_value:
        return env_value
    configured = _maco_config_value(IDE_ROOT.parent, "retroarch")
    if configured:
        return configured
    return "retroarch"


def default_retrobat() -> str:
    """Return the RetroBat installation directory configured for this machine."""
    for value in (os.environ.get("RETROBAT", ""),
                  _maco_config_value(IDE_ROOT.parent, "retrobat")):
        if value and Path(value).expanduser().is_dir():
            return str(Path(value).expanduser())
    return ""


def default_other_emulators() -> str:
    """Return the extra standalone emulators directory configured for this machine."""
    for value in (os.environ.get("MACONDO_OTHER_EMULATORS", ""),
                  _maco_config_value(IDE_ROOT.parent, "other_emulators")):
        if value and Path(value).expanduser().is_dir():
            return str(Path(value).expanduser())
    return ""


def default_settings() -> dict:
    engine = IDE_ROOT.parent
    suffix = ".exe" if sys.platform == "win32" else ""
    return {"engine_root": str(engine), "compiler": str(engine / ("macoc" + suffix)),
            "runtime": str(engine / ("macorun" + suffix)),
            "retroarch": default_retroarch(), "retroarch_core_map": {},
            "retrobat": default_retrobat(), "retrobat_emulator_map": {},
            "other_emulators": default_other_emulators(), "custom_emulator_map": {},
            "emulator_backend_map": {},
            "font_size": 11,
            "tab_width": 4, "word_wrap": False, "restore_session": True,
            "search_globs": "*.maco;*.m8t;*.h;*.hpp;*.c;*.cpp;*.json;*.xml;*.txt;*.md;*.config;*.tmx;*.tsx;*.tmj;*.tsj",
            "search_max_kb": 2048, "export_port": "windows", "export_run_emulator": False,
            "test_profile": "desktop"}


def load_core_catalog(config_dir: Path) -> dict:
    """Read the per-port core catalogue cached by IDE/retroarch_cores.py."""
    data = load_json(Path(config_dir) / CORE_CATALOG_FILE, {})
    return data if isinstance(data, dict) and isinstance(data.get("ports"), dict) else {}


def load_retrobat_catalog(config_dir: Path) -> dict:
    """Read the system/emulator catalogue cached by IDE/retrobat_systems.py."""
    data = load_json(Path(config_dir) / RETROBAT_CATALOG_FILE, {})
    return data if isinstance(data, dict) and isinstance(data.get("ports"), dict) else {}


def core_records(catalog: dict, port: str) -> list[dict]:
    """Return the compatible core records (file/name/display) for one port."""
    entry = (catalog.get("ports") or {}).get(port) if isinstance(catalog, dict) else None
    items = entry.get("cores", []) if isinstance(entry, dict) else []
    records = []
    for item in items:
        if isinstance(item, str):
            records.append({"file": item, "name": item, "display": item})
        elif isinstance(item, dict) and item.get("file"):
            records.append({"file": str(item["file"]),
                            "name": str(item.get("name") or item["file"]),
                            "display": str(item.get("display") or item.get("name") or item["file"])})
    return records


def core_files(catalog: dict, port: str) -> list[str]:
    return [record["file"] for record in core_records(catalog, port)]


def default_core(catalog: dict, port: str) -> str:
    entry = (catalog.get("ports") or {}).get(port) if isinstance(catalog, dict) else None
    value = entry.get("default", "") if isinstance(entry, dict) else ""
    records = core_records(catalog, port)
    files = [record["file"] for record in records]
    if port == "nds":
        # NooDS boots homebrew ROMs without a retail BIOS and correctly advances
        # the NDS framebuffer loop used by Macondo's native .nds exports.
        homebrew = next((record["file"] for record in records
                         if record["file"].lower().startswith("noods")), "")
        if homebrew:
            return homebrew
    if port == "ps2":
        # LRPS2 (pcsx2_libretro.dll) presents black frames for PS2 ELF
        # homebrew in RetroArch. PCEE2 uses the upstream Vulkan output path
        # and renders the native PS2 exports correctly.
        homebrew = next((record["file"] for record in records
                         if record["file"].lower().startswith("pcee2")), "")
        if homebrew:
            return homebrew
    return value if value in files else (files[0] if files else "")


def selected_core(settings: dict, catalog: dict, port: str) -> str:
    """Choose the user's override, else the catalogue's detected default."""
    files = core_files(catalog, port)
    chosen = (settings.get("retroarch_core_map") or {}).get(port, "")
    if isinstance(chosen, str) and chosen in files:
        return chosen
    return default_core(catalog, port)


def retrobat_key(record: dict) -> str:
    """Stable identifier for one emulator/core pair in the RetroBat catalogue."""
    emulator = str(record.get("emulator") or record.get("name") or "").strip()
    core = str(record.get("core") or "").strip()
    return f"{emulator}:{core}" if core else emulator


def retrobat_choices(catalog: dict, port: str) -> list[dict]:
    """Return the RetroBat emulators declared for one Macondo port."""
    entry = (catalog.get("ports") or {}).get(port) if isinstance(catalog, dict) else None
    items = entry.get("emulators", []) if isinstance(entry, dict) else []
    records = []
    for item in items:
        if not isinstance(item, dict):
            continue
        emulator = str(item.get("emulator") or item.get("name") or "").strip()
        if not emulator:
            continue
        core = str(item.get("core") or "").strip()
        display = str(item.get("display") or emulator)
        records.append({"emulator": emulator, "core": core, "display": display,
                        "key": retrobat_key({"emulator": emulator, "core": core}),
                        "available": bool(item.get("available", True))})
    return records


def retrobat_default(catalog: dict, port: str) -> str:
    """Return the preferred RetroBat emulator key for one port."""
    entry = (catalog.get("ports") or {}).get(port) if isinstance(catalog, dict) else None
    value = str(entry.get("default", "")) if isinstance(entry, dict) else ""
    records = retrobat_choices(catalog, port)
    keys = [record["key"] for record in records]
    if value in keys:
        return value
    available = next((record for record in records if record["available"]), None)
    return available["key"] if available else (keys[0] if keys else "")


def selected_retrobat(settings: dict, catalog: dict, port: str) -> dict | None:
    """Choose the user's RetroBat emulator override, else the detected default."""
    records = retrobat_choices(catalog, port)
    wanted = str((settings.get("retrobat_emulator_map") or {}).get(port, ""))
    chosen = next((record for record in records if record["key"] == wanted), None)
    if chosen:
        return chosen
    default = retrobat_default(catalog, port)
    return next((record for record in records if record["key"] == default),
                records[0] if records else None)


def _engine_root(settings: dict) -> Path:
    value = str(settings.get("engine_root") or "").strip()
    return Path(value).expanduser() if value else IDE_ROOT.parent


def _maco_config_value(root: Path, key: str) -> str:
    """Read one tool/SDK path from the engine's maco.config, if present."""
    path = root / "maco.config"
    if not path.is_file():
        return ""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with path.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
    except (OSError, configparser.Error):
        return ""
    host = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")
    for section in (host, "common"):
        if parser.has_section(section):
            value = parser.get(section, key, fallback="").strip()
            if value:
                resolved = Path(os.path.expanduser(value))
                return str(resolved if resolved.is_absolute() else (root / resolved).resolve())
    return ""


def _maco_config_paths(root: Path, key: str, env_key: str = "") -> list[Path]:
    """Read a ';'-separated list of paths from env or maco.config."""
    raw = os.environ.get(env_key, "").strip() if env_key else ""
    if not raw:
        path = root / "maco.config"
        if path.is_file():
            parser = configparser.ConfigParser(interpolation=None)
            try:
                with path.open(encoding="utf-8-sig") as stream:
                    parser.read_file(stream)
            except (OSError, configparser.Error):
                return []
            host = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")
            for section in (host, "common"):
                if parser.has_section(section):
                    value = parser.get(section, key, fallback="").strip()
                    if value:
                        raw = value
                        break
    results = []
    for part in raw.split(";"):
        part = part.strip()
        if not part:
            continue
        resolved = Path(os.path.expanduser(part))
        results.append(resolved if resolved.is_absolute() else (root / resolved).resolve())
    return results


def _mame_executable(root: Path) -> Path | None:
    value = os.environ.get("MACO_MAME", "").strip() or _maco_config_value(root, "mame")
    if value:
        path = Path(value).expanduser()
        if path.is_file():
            return path
    located = shutil.which("mame")
    return Path(located) if located else None


def _mame_rompath(root: Path, config_key: str, env_key: str, zip_name: str) -> str:
    dirs = _maco_config_paths(root, config_key, env_key)
    matched = [str(d) for d in dirs if (d / zip_name).is_file()]
    if matched:
        return ";".join(matched)
    return ";".join(str(d) for d in dirs)


def custom_emulator_entry(settings: dict, port: str) -> dict | None:
    """Return a configured or auto-detected standalone emulator."""
    entry = (settings.get("custom_emulator_map") or {}).get(port)
    if isinstance(entry, dict) and entry.get("command"):
        cmd = str(entry["command"])
        cmd_path = Path(cmd)
        if cmd_path.is_file() or shutil.which(cmd):
            return {"display": str(entry.get("display") or cmd_path.stem),
                    "command": cmd,
                    "args": [str(a) for a in (entry.get("args") or [])]}
    root = _engine_root(settings)
    base = str(settings.get("other_emulators") or default_other_emulators()).strip()
    if port == "ngage":
        candidates = []
        if base:
            candidates.append(Path(base) / "eka2l1" / ("eka2l1_qt.exe" if os.name == "nt" else "eka2l1_qt"))
        value = _maco_config_value(root, "eka2l1")
        if value:
            candidates.append(Path(value))
        candidates.append(root / ".toolchain" / "eka2l1" / "eka2l1_qt.exe")
        for eka in candidates:
            if eka.is_file():
                return {"display": "EKA2L1 (N-Gage)", "command": str(eka), "args": []}
    if port == "playdate":
        candidates = []
        value = _maco_config_value(root, "playdate_sdk")
        if value:
            sdk = Path(value)
            candidates += [sdk / "bin" / "PlaydateSimulator.exe", sdk / "bin" / "PlaydateSimulator"]
        candidates.append(root / ".toolchain" / "playdate-sdk" / "bin" / "PlaydateSimulator.exe")
        if base:
            candidates.append(Path(base) / "playdate-sdk" / "bin" / "PlaydateSimulator.exe")
        for simulator in candidates:
            if simulator.is_file():
                return {"display": "Playdate Simulator", "command": str(simulator), "args": []}
    if port == "gw_stm32":
        candidates = []
        value = _maco_config_value(root, "gwemu")
        if value:
            candidates.append(Path(value))
        candidates += [root / ".toolchain" / "gwemu" / "gwemu-portable.exe",
                       root / ".toolchain" / "gwemu" / "gwemu.exe"]
        if base:
            candidates.append(Path(base) / "gwemu" / "gwemu-portable.exe")
        for emulator in candidates:
            if emulator.is_file():
                return {"display": "GWemu (Game & Watch STM32)", "command": str(emulator), "args": []}
    if port == "oric":
        candidates = []
        value = _maco_config_value(root, "oricutron")
        if value:
            candidates.append(Path(value))
        retrobat = str(settings.get("retrobat") or default_retrobat()).strip()
        if retrobat:
            candidates.append(Path(retrobat) / "emulators" / "oricutron" / "Oricutron.exe")
        for oricutron in candidates:
            if oricutron.is_file():
                return {"display": "Oricutron (Oric Atmos)", "command": str(oricutron),
                        "args": ["-m", "atmos", "--turbotape", "on", "-t"]}
    if port == "dragon":
        emulator = _maco_config_value(root, "xroar")
        rompath = _maco_config_value(root, "dragon_rompath")
        if emulator and Path(emulator).is_file():
            # XRoar splits -rompath on ":", so a drive letter breaks it. Run from the
            # drive root and pass the drive-less path (/RetroArch-Win64/system).
            drive, tail = os.path.splitdrive(rompath.replace("\\", "/")) if rompath else ("", "")
            args = ["-rompath", tail] if tail else []
            entry = {"display": "XRoar (Dragon 32)", "command": emulator,
                     "args": ["-machine", "dragon32", *args, "-run"]}
            if drive:
                entry["cwd"] = drive + "/"
            return entry
    if port == "x16":
        emulator = _maco_config_value(root, "x16emu")
        rom = _maco_config_value(root, "x16_rom")
        if emulator and Path(emulator).is_file():
            args = ["-rom", rom] if rom and Path(rom).is_file() else []
            return {"display": "x16emu (Commander X16)", "command": emulator,
                    "args": [*args, "-run", "-prg"]}
    if port == "pippin":
        candidates = []
        value = _maco_config_value(root, "dingusppc")
        if value:
            candidates.append(Path(value))
        exe_name = "dingusppc.exe" if os.name == "nt" else "dingusppc"
        candidates.append(root / "tools" / "emulators" / "dingusppc" / "bin" / exe_name)
        if base:
            candidates.append(Path(base) / "dingusppc" / "bin" / exe_name)
            candidates.append(Path(base) / "dingusppc" / exe_name)
        for exe in candidates:
            if exe.is_file():
                return {"display": "DingusPPC (Bandai Pippin)", "command": str(exe), "args": []}
    if port == "supracan":
        candidates = []
        value = _maco_config_value(root, "acanemu")
        if value:
            candidates.append(Path(value))
        exe_name = "acanemu.exe" if os.name == "nt" else "acanemu"
        candidates.append(root / "tools" / "emulators" / "supracan" / exe_name)
        if base:
            candidates.append(Path(base) / "supracan" / exe_name)
        for exe in candidates:
            if exe.is_file():
                return {"display": "acanemu (Super A'Can)", "command": str(exe), "args": []}
    if port == "mega65":
        emulator = _maco_config_value(root, "xmega65")
        rom = _maco_config_value(root, "mega65_rom")
        if emulator and Path(emulator).is_file():
            args = ["-rom", rom] if rom and Path(rom).is_file() else []
            return {"display": "Xemu xmega65 (MEGA65)", "command": emulator,
                    "args": [*args, "-fastboot", "-prg"]}
    if port == "zxnext":
        emulator = _maco_config_value(root, "zesarux")
        if emulator and Path(emulator).is_file():
            return {"display": "ZEsarUX (ZX Spectrum Next)", "command": emulator,
                    "args": ["--noconfigfile", "--machine", "TBBlue",
                             "--tbblue-fast-boot-mode", "--nowelcomemessage", "--snap"]}
    if port == "samcoupe":
        emulator = _maco_config_value(root, "simcoupe")
        if emulator and Path(emulator).is_file():
            return {"display": "SimCoupe (SAM Coupe)", "command": emulator, "args": []}
    if port in ("gamecom", "vsmile", "vmu", "archimedes"):
        mame = _mame_executable(root)
        if mame is not None:
            specs = {
                "gamecom": ("MAME (Tiger Game.com)", "gamecom", "gamecom_rompath",
                            "MACO_GAMECOM_ROMPATH", "gamecom.zip", ["-cart1"]),
                "vsmile": ("MAME (VTech V.Smile)", "vsmile", "vsmile_rompath",
                           "MACO_VSMILE_ROMPATH", "vsmile.zip", ["-cart"]),
                "vmu": ("MAME (Dreamcast VMU)", "svmu", "vmu_rompath",
                        "MACO_MAME_ROMPATH", "svmu.zip", ["-bios", "dev1004", "-quik"]),
                "archimedes": ("MAME (Acorn Archimedes)", "aa440", "archimedes_rompath",
                               "MACO_MAME_ROMPATH", "aa310.zip", ["-bios", "311", "-flop1"]),
            }
            display, driver, key, env_key, zip_name, media_args = specs[port]
            rompath = _mame_rompath(root, key, env_key, zip_name)
            args = [driver, "-skip_gameinfo"]
            if rompath:
                args += ["-rompath", rompath]
            args += media_args
            return {"display": display, "command": str(mame), "args": args}
    if port == "gp32":
        mame = _mame_executable(root)
        if mame is not None:
            return {"display": "MAME (GamePark GP32)", "command": str(mame), "args": []}
    if port == "wasm":
        command = "cmd" if os.name == "nt" else ("open" if sys.platform == "darwin" else "xdg-open")
        located = shutil.which(command)
        if located:
            args = ["/c", "start", ""] if os.name == "nt" else []
            return {"display": "Default Web Browser", "command": located, "args": args}
    return None


def emulator_backend(settings: dict, port: str, catalog: dict | None = None,
                     retrobat_catalog: dict | None = None) -> str:
    """Return ``retroarch``, ``retrobat``, ``custom`` or an empty string for one port.

    An explicit choice in ``emulator_backend_map`` always wins.  Otherwise the
    IDE prefers RetroArch when a compatible core is cached, falls back to
    RetroBat, and finally checks ``other_emulators`` / ``custom_emulator_map``.
    """
    catalog = catalog or {}
    retrobat_catalog = retrobat_catalog or {}
    forced = str((settings.get("emulator_backend_map") or {}).get(port, "")).lower()
    if forced in ("retroarch", "retrobat", "custom"):
        return forced
    if core_files(catalog, port):
        return "retroarch"
    if any(record["available"] for record in retrobat_choices(retrobat_catalog, port)):
        return "retrobat"
    if custom_emulator_entry(settings, port):
        return "custom"
    return ""


@dataclass
class TextFile:
    text: str
    encoding: str = "utf-8"
    newline: str = "\n"

    def to_bytes(self, text: str | None = None) -> bytes:
        return (self.text if text is None else text).replace("\r\n", "\n").replace("\r", "\n").replace("\n", self.newline).encode(self.encoding)


def read_text(path: Path) -> TextFile:
    if path.stat().st_size > MAX_TEXT_SIZE:
        raise ValueError("This file exceeds the 16 MiB editor limit.")
    return decode_text(path.read_bytes())


def decode_text(raw: bytes) -> TextFile:
    """Decode one consistent file snapshot without reading the path twice."""
    if len(raw) > MAX_TEXT_SIZE:
        raise ValueError("This file exceeds the 16 MiB editor limit.")
    if raw.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    elif raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        encoding = "utf-16"
    else:
        encoding = "utf-8"
        if b"\x00" in raw:
            raise ValueError("This appears to be a binary file, not editable text.")
    text = raw.decode(encoding)  # No silent encoding fallback or data loss.
    newline = "\r\n" if "\r\n" in text else ("\r" if "\r" in text else "\n")
    return TextFile(text.replace("\r\n", "\n").replace("\r", "\n"), encoding, newline)


def compile_pattern(query: str, case: bool = False, whole: bool = False, regex: bool = False) -> re.Pattern:
    if not query:
        raise ValueError("Enter text to search for.")
    pattern = query if regex else re.escape(query)
    if whole:
        pattern = r"(?<!\w)(?:" + pattern + r")(?!\w)"
    return re.compile(pattern, re.MULTILINE | (0 if case else re.IGNORECASE))


def replace_matches(pattern: re.Pattern, text: str, replacement: str, regex: bool) -> tuple[str, int]:
    return pattern.subn(replacement if regex else lambda match: replacement, text)


def iter_search_files(root: Path, globs: str, max_kb: int, cancelled=lambda: False) -> Iterator[Path]:
    patterns = [p.strip() for p in globs.split(";") if p.strip()] or ["*"]
    for directory, dirs, names in os.walk(root, followlinks=False):
        if cancelled():
            return
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(directory) / d).is_symlink())
        for name in sorted(names):
            if cancelled():
                return
            path = Path(directory) / name
            if path.is_symlink() or not any(fnmatch.fnmatch(name.lower(), p.lower()) for p in patterns):
                continue
            try:
                if path.stat().st_size <= max_kb * 1024:
                    yield path
            except OSError:
                continue


def build_command(settings: dict, source: Path, output: Path, port: str | None = None) -> tuple[str, list[str], str]:
    if source.suffix.lower() != ".maco":
        raise ValueError("Select a .maco source file before compiling or exporting.")
    compiler = Path(settings["compiler"]).expanduser()
    root = Path(settings["engine_root"]).expanduser()
    if not compiler.is_file():
        raise ValueError("Compiler not found. Set its path in Macondo > Settings.")
    if not root.is_dir():
        raise ValueError("Engine directory not found. Update Macondo > Settings.")
    args = (["--port", port] if port else []) + [str(source.resolve()), str(output.resolve())]
    return str(compiler), args, str(root)


DESKTOP_PROFILE = "desktop"
PROFILE_FILE = Path("cfg") / "target_profiles.json"


def load_target_profiles(settings: dict) -> list[dict]:
    """Target profiles written by tools/target_profiles.py (empty if missing)."""
    data = load_json(_engine_root(settings) / PROFILE_FILE, {})
    profiles = data.get("profiles", []) if isinstance(data, dict) else []
    return [p for p in profiles if isinstance(p, dict) and p.get("port") and p.get("runtime_spec")]


def find_profile(profiles: list[dict], port: str) -> dict | None:
    return next((p for p in profiles if p.get("port") == port), None)


def profile_label(profile: dict) -> str:
    return (f"{profile.get('family', '?')} · {profile.get('label', profile['port'])} "
            f"({profile.get('view_w')}x{profile.get('view_h')}, {profile.get('entities')} entidades)")


def profile_pcode_path(source: Path, port: str) -> Path:
    """P-code compiled with the console's #if branches, next to the source so
    relative assets resolve exactly as in the desktop build."""
    return source.with_name(f"{source.stem}.{port}.pcode")


def runtime_command(settings: dict, pcode: Path, profile: dict | None = None) -> tuple[str, list[str], str]:
    runtime = Path(settings["runtime"])
    if not runtime.is_file():
        raise ValueError("Runtime not found. Configure macorun in Macondo > Settings.")
    args = ["--profile-spec", str(profile["runtime_spec"])] if profile else []
    return str(runtime), args + [str(pcode)], str(_engine_root(settings))


def python_executable(settings: dict) -> str:
    """Python used by the engine tools: maco.config, then PATH, then the IDE's own."""
    configured = _maco_config_value(_engine_root(settings), "python")
    if configured and Path(configured).is_file():
        return configured
    found = shutil.which("python3" if os.name != "nt" else "python") or shutil.which("python")
    if found:
        return found
    if not getattr(sys, "frozen", False):
        return sys.executable
    raise ValueError("Python not found. Set 'python' in maco.config.")


def check_command(settings: dict, source: Path, ports: list[str], strict: bool = False) -> tuple[str, list[str], str]:
    """tools/maco_check.py: translate the script for each console without SDKs."""
    root = _engine_root(settings)
    script = root / "tools" / "maco_check.py"
    if not script.is_file():
        raise ValueError(f"Missing {script}.")
    args = [str(script), str(source.resolve()), "--compiler", str(Path(settings["compiler"]))]
    for port in ports:
        args += ["--port", port]
    if strict:
        args.append("--strict")
    return python_executable(settings), args, str(root)


def parity_command(settings: dict, source: Path, port: str, frames: int = 900) -> tuple[str, list[str], str]:
    """tools/test_profile_parity.py: desktop VM vs native AOT, frame by frame."""
    root = _engine_root(settings)
    script = root / "tools" / "test_profile_parity.py"
    if not script.is_file():
        raise ValueError(f"Missing {script}.")
    return (python_executable(settings),
            [str(script), "--port", port, "--frames", str(frames), str(source.resolve())], str(root))


def export_filename(source: Path, port: str) -> str:
    """Suggest a target-compatible output filename for an exported script."""
    suffix = PORTS[port]
    if port == "msdos":
        clean = re.sub(r"[^A-Za-z0-9_]", "_", source.stem).strip("_") or "game"
        stem = f"{clean}_dos" if len(clean) <= 4 else clean[:8]
        return f"{stem}{suffix}"
    return f"{source.stem}-{port}{suffix}"


def _is_dos_8_3_exe(name: str) -> bool:
    stem, ext = os.path.splitext(name)
    return ext.lower() == ".exe" and 1 <= len(stem) <= 8 and bool(re.fullmatch(r"[A-Za-z0-9_-]+", stem))


def _dosbox_pure_package(rom: Path) -> Path:
    bundle = rom.with_suffix(".zip")
    rom_stat = rom.stat()
    if bundle.is_file() and bundle.stat().st_mtime >= rom_stat.st_mtime:
        return bundle
    fd, temporary = tempfile.mkstemp(prefix=".macondo-dos-", suffix=".zip", dir=rom.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.write(rom, "GAME.EXE")
            mac = rom.parent / "msdos.mac"
            if mac.is_file():
                archive.write(mac, "msdos.mac")
        os.replace(temporary, bundle)
    except Exception:
        Path(temporary).unlink(missing_ok=True)
        raise
    return bundle


def _xbox_disc(emulator: str, rom: Path) -> Path:
    """Return the xISO companion xemu needs, or keep the .xbe for other emulators.

    xemu opens Xbox disc images (xdvdfs/xiso) and does not launch a bare XBE.
    Macondo writes ``<game>.iso`` next to every exported ``<game>.xbe``.
    Cxbx-Reloaded still accepts the .xbe, so only xemu/xbased are rewritten.
    """
    if rom.suffix.lower() != ".xbe":
        return rom
    if not any(name in emulator.lower() for name in ("xemu", "xbased")):
        return rom
    iso = rom.with_suffix(".iso")
    if iso.is_file():
        return iso
    raise ValueError(f"xemu needs the xISO companion {iso.name}, but it is missing. "
                     "Re-export the game so Macondo writes it, and run "
                     "python tools/setup_next_ports.py if extract-xiso is not installed.")


RETROARCH_LAUNCH_CONFIG = "macondo-retroarch-launch.cfg"


def retroarch_launch_config() -> Path | None:
    """Write the appendconfig that keeps IDE-launched games running.

    RetroArch's ``pause_nonactive`` pauses the core as soon as its window loses
    focus.  The IDE starts the emulator detached, so the editor keeps focus and
    the game froze on its first frame (black on GameCube/Wii, white on NDS).
    An appendconfig disables that pause for the launch only.
    """
    path = Path(tempfile.gettempdir()) / RETROARCH_LAUNCH_CONFIG
    try:
        path.write_text(
            'pause_nonactive = "false"\n'
            'config_save_on_exit = "false"\n',
            encoding="utf-8",
        )
    except OSError:
        return None
    return path


def _retroarch_command(settings: dict, port: str, rom: Path,
                       catalog: dict | None = None) -> tuple[str, list[str], str]:
    """Build a RetroArch command for one exported ROM, or raise ValueError."""
    catalog = catalog or {}
    core_name = selected_core(settings, catalog, port)
    if not core_name:
        if not (catalog.get("ports") or {}).get(port):
            raise ValueError("The RetroArch core list is not available. "
                             "Run IDE/retroarch_cores.py from the engine directory, then reopen the IDE.")
        raise ValueError(f"No compatible RetroArch core is installed for {port_label(port)}. "
                         "Run IDE/retroarch_cores.py to rebuild the core list.")
    raw_emulator = settings.get("retroarch", "")
    emulator = Path(raw_emulator).expanduser()
    if not emulator.is_file():
        located = shutil.which(raw_emulator) if raw_emulator else None
        emulator = Path(located) if located else emulator
    if not emulator.is_file():
        raise ValueError("RetroArch not found. Set it in Macondo > Settings.")
    candidates = [emulator.parent / "cores" / core_name]
    cached_cores = catalog.get("cores_dir")
    if cached_cores:
        candidates.append(Path(cached_cores).expanduser() / core_name)
    core = next((path for path in candidates if path.is_file()), candidates[0])
    if not core.is_file():
        raise ValueError(f"RetroArch core not found: {core}. Install it in RetroArch's cores directory "
                         "or run IDE/retroarch_cores.py to refresh the list.")
    rom = Path(rom).expanduser()
    if port == "neogeo" and core.name.lower().startswith("geolith") and rom.suffix.lower() != ".neo":
        neo = rom.with_suffix(".neo")
        if neo.is_file():
            rom = neo
        else:
            raise ValueError(f"Geolith requires {neo}. Re-export the Neo Geo project to generate it.")
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    if port == "ps3" and rom.suffix.lower() == ".pkg":
        # RPCS3's libretro core cannot boot a .pkg directly; use the companion
        # .self written next to it by the PS3 exporter.
        companion = rom.with_suffix(".self")
        if companion.is_file():
            rom = companion
    if port == "xbox":
        rom = _xbox_disc(core.name, rom)
    if port == "msdos" and core.name.lower().startswith("dosbox_pure") and not _is_dos_8_3_exe(rom.name):
        # DOSBox Pure executes the filename literally on its mounted DOS drive,
        # which rejects names longer than 8.3 unless wrapped inside a ZIP.
        rom = _dosbox_pure_package(rom)
    args = []
    launch_config = retroarch_launch_config()
    if launch_config is not None:
        args.append(f"--appendconfig={launch_config}")
    args += ["-L", str(core), str(rom.resolve())]
    return str(emulator), args, str(emulator.parent)


def retrobat_launcher(settings: dict, catalog: dict | None = None) -> Path:
    """Resolve RetroBat's emulatorLauncher executable from settings/cache."""
    catalog = catalog or {}
    raw = str(catalog.get("launcher") or settings.get("retrobat") or "").strip()
    candidates = []
    if raw:
        path = Path(raw).expanduser()
        if path.is_dir():
            candidates.append(path / "emulationstation" / "emulatorLauncher.exe")
            candidates.append(path / "EmulationStation" / "emulatorLauncher.exe")
        else:
            candidates.append(path)
            if path.parent.name.lower() == "emulationstation":
                candidates.insert(0, path)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0] if candidates else Path("emulatorLauncher.exe")


def retrobat_dolphin_executable(settings: dict, catalog: dict | None = None) -> Path | None:
    """Find RetroBat's standalone Dolphin binary for direct homebrew DOL launch."""
    catalog = catalog or {}
    root = str(catalog.get("retrobat") or settings.get("retrobat") or "").strip()
    candidates = []
    if root:
        path = Path(root).expanduser()
        if path.name.lower() == "emulatorlauncher.exe":
            path = path.parent.parent
        candidates.extend((
            path / "emulators" / "dolphin-emu" / "Dolphin.exe",
            path / "emulators" / "dolphin" / "Dolphin.exe",
        ))
    launcher = retrobat_launcher(settings, catalog)
    if launcher.parent.name.lower() == "emulationstation":
        root = launcher.parent.parent
        candidates.append(root / "emulators" / "dolphin-emu" / "Dolphin.exe")
    return next((candidate for candidate in candidates if candidate.is_file()), None)


DOLPHIN_LAUNCH_DIR = "macondo-dolphin-user"
DOLPHIN_WIIMOTE1_SECTION = """[Wiimote1]
Device = DInput/0/Keyboard Mouse
Buttons/A = `Z` | `SPACE`
Buttons/B = `X`
Buttons/1 = `C`
Buttons/2 = `V`
Buttons/- = `RSHIFT`
Buttons/+ = `RETURN`
Buttons/Home = `HOME`
D-Pad/Up = `UP`
D-Pad/Down = `DOWN`
D-Pad/Left = `LEFT`
D-Pad/Right = `RIGHT`
Extension = None"""
DOLPHIN_GCPAD1_SECTION = """[GCPad1]
Device = DInput/0/Keyboard Mouse
Buttons/A = `Z` | `SPACE`
Buttons/B = `X`
Buttons/X = `C`
Buttons/Y = `V`
Buttons/Z = `RSHIFT`
Buttons/Start = `RETURN`
Triggers/L = `Q`
Triggers/R = `E`
D-Pad/Up = `UP`
D-Pad/Down = `DOWN`
D-Pad/Left = `LEFT`
D-Pad/Right = `RIGHT`
Main Stick/Up = `W`
Main Stick/Down = `S`
Main Stick/Left = `A`
Main Stick/Right = `D`"""


def _set_ini_key(text: str, section: str, key: str, value: str) -> str:
    lines = text.splitlines()
    start = None
    end = len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if start is not None:
                end = index
                break
            if stripped.lower() == f"[{section.lower()}]":
                start = index
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        lines.append(f"{key} = {value}")
        return "\n".join(lines) + "\n"
    for index in range(start + 1, end):
        if "=" in lines[index] and lines[index].split("=", 1)[0].strip().lower() == key.lower():
            lines[index] = f"{key} = {value}"
            return "\n".join(lines) + "\n"
    insert_at = end
    while insert_at > start + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, f"{key} = {value}")
    return "\n".join(lines) + "\n"


def _replace_ini_section(text: str, section: str, block: str) -> str:
    lines = text.splitlines()
    start = None
    end = len(lines)
    for index, line in enumerate(lines):
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if start is not None:
                end = index
                break
            if stripped.lower() == f"[{section.lower()}]":
                start = index
    replacement = block.strip().splitlines()
    if start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines.extend(replacement)
    else:
        lines[start:end] = replacement
    return "\n".join(lines) + "\n"


def dolphin_launch_user_dir(dolphin: Path) -> Path:
    """Create a launch-only Dolphin user folder with working keyboard controls.

    RetroBat's portable Dolphin profile is configured for its libretro flow:
    player 1 has no explicit standalone controller binding and focus-loss pause
    is enabled.  Standalone Dolphin launched from the IDE starts behind the
    editor, so the game stayed paused on its first frame (the title screen)
    and ignored keyboard input.  Copy the existing Config, disable focus-loss
    pause, and bind player 1 on both the Wii Remote and GameCube pad to
    keyboard arrows + X (action) + Enter (start).
    """
    user_dir = Path(tempfile.gettempdir()) / DOLPHIN_LAUNCH_DIR
    config_dir = user_dir / "Config"
    config_dir.mkdir(parents=True, exist_ok=True)
    source_config = dolphin.parent / "User" / "Config"
    if source_config.is_dir():
        for entry in source_config.iterdir():
            if entry.is_file():
                try:
                    shutil.copy2(entry, config_dir / entry.name)
                except OSError:
                    pass

    def read(name: str) -> str:
        path = config_dir / name
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    dolphin_ini = _set_ini_key(read("Dolphin.ini"), "Interface", "PauseOnFocusLost", "False")
    dolphin_ini = _set_ini_key(dolphin_ini, "Analytics", "PermissionAsked", "True")
    dolphin_ini = _set_ini_key(dolphin_ini, "Analytics", "Enabled", "False")
    (config_dir / "Dolphin.ini").write_text(dolphin_ini, encoding="utf-8")

    wiimote_ini = _replace_ini_section(read("WiimoteNew.ini"), "Wiimote1",
                                       DOLPHIN_WIIMOTE1_SECTION)
    (config_dir / "WiimoteNew.ini").write_text(wiimote_ini, encoding="utf-8")

    gc_pad_ini = _replace_ini_section(read("GCPadNew.ini"), "GCPad1",
                                      DOLPHIN_GCPAD1_SECTION)
    (config_dir / "GCPadNew.ini").write_text(gc_pad_ini, encoding="utf-8")
    return user_dir


def _dolphin_homebrew_command(settings: dict, port: str, rom: Path,
                              catalog: dict) -> tuple[str, list[str], str] | None:
    """Launch a DOL or ISO in standalone Dolphin without focus pause or missing keys."""
    rom = Path(rom).expanduser()
    if port not in ("gamecube", "wii") or rom.suffix.lower() not in (".dol", ".iso"):
        return None
    choice = selected_retrobat(settings, catalog, port)
    if not choice or choice["emulator"].lower() not in ("dolphin", "dolphin-emu"):
        return None
    dolphin = retrobat_dolphin_executable(settings, catalog)
    if not dolphin:
        return None
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    user_dir = dolphin_launch_user_dir(dolphin)
    return (str(dolphin),
            ["-u", str(user_dir),
             "-C", "Dolphin.Interface.PauseOnFocusLost=False",
             "-e", str(rom.resolve())],
            str(dolphin.parent))


EKA2L1_LAUNCH_DIR = "macondo-eka2l1-ngage"
EKA2L1_DEFAULT_DEVICES = """NEM-4:
  platver: epoc6
  manufacturer: (c)NMP
  firmcode: NEM-4
  model: V 4.03
  machine-uid: 270502937
  isolated-drives: false
"""


def _eka2l1_firmware(emulator: Path) -> tuple[Path | None, Path | None]:
    """Return (roms directory with nem-4/SYM.ROM, optional devices.yml)."""
    roots = [
        emulator.parent / "data",
    ]
    env_data = os.environ.get("MACONDO_EKA2L1_DATA", "").strip()
    if env_data:
        roots.insert(0, Path(os.path.expanduser(env_data)))
    configured_data = _maco_config_value(IDE_ROOT.parent, "eka2l1_data")
    if configured_data:
        path = Path(os.path.expanduser(configured_data))
        roots.append(path if path.is_absolute() else IDE_ROOT.parent / path)
    for data in roots:
        roms = data / "roms"
        if (roms / "nem-4" / "SYM.ROM").is_file():
            devices = data / "devices.yml"
            return roms, devices if devices.is_file() else None
        if (data / "firmware" / "SYM.ROM").is_file():
            return data, None
    return None, None


def _extract_sis_files(sis_bytes: bytes) -> list[tuple[str, bytes]]:
    """Extract all files from an uncompressed Symbian 6.x old SIS."""
    if len(sis_bytes) < 116:
        raise ValueError("truncated SIS")
    _uid1, uid2 = struct.unpack_from("<II", sis_bytes, 0)
    if uid2 not in (0x1000006D, 0x10003A12):
        raise ValueError("unexpected SIS type UID")
    num_files = struct.unpack_from("<H", sis_bytes, 20)[0]
    if num_files < 1:
        raise ValueError("SIS contains no files")
    file_ptr = struct.unpack_from("<I", sis_bytes, 52)[0]
    extracted: list[tuple[str, bytes]] = []
    for index in range(num_files):
        off = file_ptr + index * 48
        if off + 48 > len(sis_bytes):
            raise ValueError("SIS file record table out of bounds")
        _s_len, _s_ptr, d_len, d_ptr, stored_len, position, original_len = struct.unpack_from(
            "<7I", sis_bytes, off + 12)
        if not original_len or stored_len == 0 or position + stored_len > len(sis_bytes):
            raise ValueError("SIS file record has invalid payload bounds")
        if original_len != stored_len:
            raise ValueError("compressed SIS payloads are not supported")
        if d_ptr + d_len > len(sis_bytes):
            raise ValueError("SIS destination path out of bounds")
        dest = sis_bytes[d_ptr:d_ptr + d_len].decode("utf-16le")
        extracted.append((dest, sis_bytes[position:position + stored_len]))
    return extracted


def _extract_sis_e32(sis_bytes: bytes) -> bytes:
    """Extract the E32 executable from an uncompressed Symbian 6.x old SIS."""
    return _extract_sis_files(sis_bytes)[0][1]


def _junction(link: Path, target: Path) -> None:
    """Create a directory junction (or fall back to a copy) for EKA2L1 data."""
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.exists():
        return
    target = target.resolve()
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 0:
            return
    else:
        try:
            os.symlink(target, link, target_is_directory=target.is_dir())
            return
        except OSError:
            pass
    if target.is_dir():
        shutil.copytree(target, link, dirs_exist_ok=True)
    else:
        shutil.copy2(target, link)


def _patch_eka2l1_config(text: str) -> str:
    replacements = {
        "log-write": "false",
        "log-read": "false",
        "log-ipc": "false",
        "log-svc": "false",
        "log-passed": "false",
        "log-exports": "false",
        "log-filter": '"*:warning"',
        "device": "0",
        "data-storage": "data",
        "integer-scaling": "true",
        "hide-system-apps": "true",
    }
    found = set()
    lines = []
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_-]+):(.*)$", line)
        if match and match.group(1) in replacements:
            key = match.group(1)
            line = f"{key}: {replacements[key]}"
            found.add(key)
        lines.append(line)
    for key, value in replacements.items():
        if key not in found:
            lines.append(f"{key}: {value}")
    return "\n".join(lines) + "\n"


GW_STM32_FLASH_SIZE = 256 * 1024


def _gw_stm32_command(entry: dict, rom: Path) -> tuple[str, list[str], str]:
    """Stage a raw STM32 Game & Watch firmware and launch it in GWemu."""
    executable = Path(entry["command"]).expanduser()
    if not executable.is_file():
        located = shutil.which(entry["command"])
        if located:
            executable = Path(located)
    if not executable.is_file():
        raise ValueError("GWemu executable not found. Check maco.config or Macondo > Settings.")
    rom = Path(rom).expanduser()
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    if rom.suffix.lower() != ".bin":
        raise ValueError("GWemu needs the exported Game & Watch .bin firmware.")
    data = rom.read_bytes()
    if not data:
        raise ValueError(f"The exported firmware is empty: {rom}")
    if len(data) > GW_STM32_FLASH_SIZE:
        raise ValueError(f"The firmware is {len(data)} bytes, larger than the "
                         f"{GW_STM32_FLASH_SIZE}-byte internal flash bank.")
    tag = hashlib.sha1(str(executable.parent).lower().encode("utf-8", "replace")).hexdigest()[:10]
    env_dir = Path(tempfile.gettempdir()) / f"macondo-gwemu-stm32-{tag}"
    env_dir.mkdir(parents=True, exist_ok=True)
    (env_dir / "bank1.bin").write_bytes(data + b"\xff" * (GW_STM32_FLASH_SIZE - len(data)))
    args = [*entry.get("args", []), "-machine", "gnw-h7b0",
            "-global", "gnw-h7b0-soc.bank1-image=bank1.bin"]
    return str(executable), args, str(env_dir)


def _ngage_emulator_command(entry: dict, rom: Path) -> tuple[str, list[str], str]:
    """Prepare an isolated EKA2L1 environment and launch the exported SIS.

    EKA2L1 does not accept a bare .sis path: it runs an installed executable
    virtually with ``--run``.  Extract the E32 from the old-format SIS into a
    temporary drive E, link the user's firmware/resources and keep the user's
    own emulator data untouched.
    """
    executable = Path(entry["command"]).expanduser()
    if not executable.is_file():
        located = shutil.which(entry["command"])
        if located:
            executable = Path(located)
    if not executable.is_file():
        raise ValueError("EKA2L1 executable not found. Check Macondo > Settings.")
    rom = Path(rom).expanduser()
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    if rom.suffix.lower() != ".sis":
        raise ValueError("EKA2L1 needs the exported N-Gage .sis package.")
    try:
        sis_files = _extract_sis_files(rom.read_bytes())
    except ValueError as error:
        raise ValueError(f"{rom.name} is not a compatible old-format Symbian SIS: {error}")
    roms, devices = _eka2l1_firmware(executable)
    if roms is None:
        raise ValueError("EKA2L1 NEM-4 firmware (SYM.ROM) not found. "
                         "Install an N-Gage device firmware in EKA2L1 first.")
    tag = hashlib.sha1(str(executable.parent).lower().encode("utf-8", "replace")).hexdigest()[:10]
    env_dir = Path(tempfile.gettempdir()) / f"{EKA2L1_LAUNCH_DIR}-{tag}"
    env_dir.mkdir(parents=True, exist_ok=True)
    resources = executable.parent / "resources"
    if resources.is_dir():
        _junction(env_dir / "resources", resources)
    for name in ("bindings", "compat"):
        source = executable.parent / name
        if source.is_dir():
            _junction(env_dir / name, source)
    source_config = executable.parent / "config.yml"
    base_config = source_config.read_text(encoding="utf-8-sig") if source_config.is_file() else ""
    (env_dir / "config.yml").write_text(_patch_eka2l1_config(base_config), encoding="utf-8")
    data = env_dir / "data"
    data.mkdir(parents=True, exist_ok=True)
    _junction(data / "roms", roms)
    if devices is not None:
        shutil.copy2(devices, data / "devices.yml")
    else:
        (data / "devices.yml").write_text(EKA2L1_DEFAULT_DEVICES, encoding="utf-8")
    source_z = roms.parent / "drives" / "z"
    if source_z.is_dir():
        _junction(data / "drives" / "z", source_z)
    try:
        for dest, blob in sis_files:
            rel = dest.lstrip("!:").lstrip("\\/")
            if not rel:
                continue
            target = data / "drives" / "e" / Path(*re.split(r"[\\/]+", rel))
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)
    except OSError as error:
        raise ValueError(f"Could not update the EKA2L1 launch environment: {error}")
    args = [*entry.get("args", []), "--run", "E:\\sys\\bin\\Macondo.exe"]
    return str(executable), args, str(env_dir)


def _pippin_emulator_command(settings: dict, entry: dict,
                             rom: Path) -> tuple[str, list[str], str]:
    """Stage the Pippin Kinka ROM and exported CD ISO for DingusPPC.

    DingusPPC splits option values at ':', so both the ROM and the ISO are
    copied into the work directory and passed by relative filename.  The
    Pippin CD-ROM drive sits on the MESH bus (--cdr_img2); on Curio the ROM
    never detects the disc.
    """
    executable = Path(entry["command"]).expanduser()
    if not executable.is_file():
        located = shutil.which(entry["command"])
        if located:
            executable = Path(located)
    if not executable.is_file():
        raise ValueError("DingusPPC executable not found. Build it with "
                         "tools/emulators/dingusppc/build_dingusppc.bat or set "
                         "it in Macondo > Settings.")
    rom = Path(rom).expanduser()
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    if rom.suffix.lower() != ".iso":
        raise ValueError("DingusPPC needs the exported Bandai Pippin .iso disc image.")
    root = _engine_root(settings)
    pippin_rom_raw = (os.environ.get("MACO_PIPPIN_ROM")
                      or _maco_config_value(root, "pippin_rom"))
    pippin_rom = Path(pippin_rom_raw).expanduser() if pippin_rom_raw else None
    if pippin_rom is None or not pippin_rom.is_file():
        raise ValueError("Pippin ROM (Kinka 1.3) not found. Set pippin_rom in "
                         "maco.config or MACO_PIPPIN_ROM.")
    work_raw = (os.environ.get("MACO_PIPPIN_WORK")
                or _maco_config_value(root, "pippin_work"))
    work = Path(work_raw).expanduser() if work_raw else (root / "build" / "pippin-dingus-run")
    work.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(pippin_rom, work / "pippin.rom")
    shutil.copyfile(rom, work / "disc.iso")
    # --deterministic activates the DPPC_AUDIO_LIVE=1 real-time audio drain
    # (throttled to 1x speed via SDL audio queue); interactive mode keeps input.
    args = [*entry.get("args", []), "-w", str(work), "-m", "pippin",
            "-b", "pippin.rom", "-r", "--deterministic",
            "--deterministic-mode=interactive", "--cdr_img2", "disc.iso"]
    return str(executable), args, str(work)


def _gp32_emulator_command(settings: dict, entry: dict,
                           rom: Path) -> tuple[str, list[str], str]:
    """Package the exported GP32 open boot ROM with the user's CPLD dump for MAME."""
    executable = Path(entry["command"]).expanduser()
    if not executable.is_file():
        located = shutil.which(entry["command"])
        if located:
            executable = Path(located)
    if not executable.is_file():
        raise ValueError("MAME executable not found. Set mame in maco.config.")
    rom = Path(rom).expanduser()
    bootrom = rom
    if not rom.name.lower().endswith(".bootrom.bin"):
        candidate = rom.with_suffix(".bootrom.bin")
        if candidate.is_file():
            bootrom = candidate
    if not bootrom.is_file():
        raise ValueError(f"GP32 boot ROM image not found: {bootrom}. "
                         "Re-export the GP32 project to generate the .bootrom.bin companion.")
    root = _engine_root(settings)
    user_zip_raw = os.environ.get("MACO_GP32_BIOS_ZIP", "").strip() or _maco_config_value(root, "gp32_bios_zip")
    user_zip = Path(user_zip_raw).expanduser() if user_zip_raw else None
    if user_zip is None or not user_zip.is_file():
        raise ValueError("GP32 BIOS zip (gp32.zip, for the CPLD dump) not found. "
                         "Set gp32_bios_zip in maco.config or MACO_GP32_BIOS_ZIP.")
    tag = hashlib.sha1(str(bootrom.resolve()).lower().encode("utf-8", "replace")).hexdigest()[:10]
    env_dir = Path(tempfile.gettempdir()) / f"macondo-gp32-mame-{tag}"
    rom_dir = env_dir / "roms"
    for d in (rom_dir, env_dir / "cfg", env_dir / "nvram"):
        d.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(user_zip) as src, zipfile.ZipFile(rom_dir / "gp32.zip", "w") as dst:
        for name in src.namelist():
            if name.endswith(".jed"):
                dst.writestr(name, src.read(name))
        dst.writestr("gp32157e.bin", bootrom.read_bytes())
    args = [*entry.get("args", []), "gp32", "-bios", "157e",
            "-rompath", str(rom_dir),
            "-cfg_directory", str(env_dir / "cfg"),
            "-nvram_directory", str(env_dir / "nvram"),
            "-skip_gameinfo"]
    smc = rom.with_suffix(".smc")
    if not smc.is_file() and rom.name.lower().endswith(".bootrom.bin"):
        smc = Path(str(rom)[:-len(".bootrom.bin")] + ".smc")
    if smc.is_file():
        args += ["-memcard", str(smc)]
    return str(executable), args, str(env_dir)


def _retrobat_command(settings: dict, port: str, rom: Path,
                      catalog: dict | None = None) -> tuple[str, list[str], str]:
    """Build a RetroBat emulatorLauncher command for one exported ROM."""
    catalog = catalog or {}
    entry = (catalog.get("ports") or {}).get(port)
    if not isinstance(entry, dict):
        raise ValueError(f"RetroBat does not provide a system for {port_label(port)}. "
                         "Run IDE/retrobat_systems.py after installing RetroBat.")
    choice = selected_retrobat(settings, catalog, port)
    if not choice:
        raise ValueError(f"No RetroBat emulator is available for {port_label(port)}. "
                         "Run IDE/retrobat_systems.py to rebuild the emulator list.")
    if not choice.get("available", True):
        raise ValueError(f"RetroBat reports that {choice['display']} is not installed. "
                         "Install it in RetroBat or rebuild the emulator list.")
    launcher = retrobat_launcher(settings, catalog)
    if not launcher.is_file():
        raise ValueError("RetroBat launcher not found. Set the RetroBat directory in Macondo > Settings.")
    rom = Path(rom).expanduser()
    if not rom.is_file():
        raise ValueError(f"The exported file does not exist: {rom}")
    if port == "xbox":
        rom = _xbox_disc(str(choice.get("emulator") or ""), rom)
    system = str(entry.get("system") or port)
    args = ["-system", system, "-emulator", choice["emulator"]]
    if choice.get("core"):
        args += ["-core", choice["core"]]
    args += ["-rom", str(rom.resolve())]
    return str(launcher), args, str(launcher.parent)


def emulator_command(settings: dict, port: str, rom: Path, catalog: dict | None = None,
                     retrobat_catalog: dict | None = None) -> tuple[str, list[str], str]:
    """Build the command for one exported ROM using the selected backend.

    The IDE uses RetroArch when a compatible cached core exists and RetroBat
    otherwise.  ``emulator_backend_map`` can force either backend per port.
    """
    catalog = catalog or {}
    retrobat_catalog = retrobat_catalog or {}
    backend = emulator_backend(settings, port, catalog, retrobat_catalog)
    if backend == "custom":
        entry = custom_emulator_entry(settings, port)
        if not entry:
            raise ValueError(f"No custom emulator configured for {port_label(port)}.")
        if port == "ngage" and "eka2l1" in Path(entry["command"]).stem.lower():
            return _ngage_emulator_command(entry, rom)
        if port == "gw_stm32" and "gwemu" in Path(entry["command"]).stem.lower():
            return _gw_stm32_command(entry, rom)
        if port == "pippin" and "dingusppc" in Path(entry["command"]).stem.lower():
            return _pippin_emulator_command(settings, entry, rom)
        if port == "gp32" and "mame" in Path(entry["command"]).stem.lower():
            return _gp32_emulator_command(settings, entry, rom)
        cmd_path = Path(entry["command"])
        cwd = str(cmd_path.parent) if cmd_path.is_file() else str(rom.resolve().parent)
        if entry.get("cwd"):
            cwd = str(entry["cwd"])
        return entry["command"], [*entry["args"], str(rom.resolve())], cwd
    if backend == "retrobat":
        dolphin_command = _dolphin_homebrew_command(
            settings, port, rom, retrobat_catalog)
        if dolphin_command:
            return dolphin_command
        return _retrobat_command(settings, port, rom, retrobat_catalog)
    if backend == "retroarch":
        try:
            return _retroarch_command(settings, port, rom, catalog)
        except ValueError:
            forced = str((settings.get("emulator_backend_map") or {}).get(port, "")).lower()
            fallback = any(record["available"] for record in retrobat_choices(retrobat_catalog, port))
            if forced == "retroarch" or not fallback:
                raise
            # The cached core may have been removed: use RetroBat if it can run it.
            return _retrobat_command(settings, port, rom, retrobat_catalog)
    has_catalog = bool((catalog.get("ports") or {}).get(port) or
                       (retrobat_catalog.get("ports") or {}).get(port))
    if not has_catalog:
        if catalog.get("ports") or retrobat_catalog.get("ports"):
            raise ValueError(f"No compatible RetroArch core or RetroBat emulator is installed for "
                             f"{port_label(port)}. Rebuild the emulator lists to refresh them.")
        raise ValueError("No emulator catalogue is available. Run IDE/retroarch_cores.py "
                         "and/or IDE/retrobat_systems.py from the engine directory, then reopen the IDE.")
    raise ValueError(f"No compatible RetroArch core or RetroBat emulator is installed for "
                     f"{port_label(port)}. Rebuild the emulator lists to refresh them.")
