# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Filesystem, search and configuration helpers (no GUI dependencies)."""
from __future__ import annotations

import codecs
import fnmatch
import json
import os
import re
import shutil
import sys
import tempfile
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
PORTS = {"windows": ".exe", "linux": "", "macos": "",
         "vectrex": ".vec", "intv": ".int", "atari2600": ".a26",
         "gba": ".gba", "genesis": ".bin", "snes": ".sfc", "ps1": ".cue",
         "dreamcast": ".cdi", "saturn": ".cue", "n64": ".z64", "jaguar": ".cof", "neogeo": ".zip", "gb": ".gb", "nes": ".nes",
         "gbc": ".gbc", "sms": ".sms", "gg": ".gg", "pce": ".pce", "sg1000": ".sg", "coleco": ".col",
         "msx": ".rom", "atari8": ".xex", "atari5200": ".a52", "lynx": ".lnx", "c64": ".prg", "wswan": ".ws",
         "zx": ".tap", "cpc": ".dsk", "apple2": ".dsk", "bbc": ".ssd", "vic20": ".prg", "atari7800": ".a78",
         "ngpc": ".ngc", "msdos": ".exe", "portmaster": ".zip", "wasm": ".html",
         "gamecube": ".dol", "wii": ".dol", "nds": ".nds", "3ds": ".3dsx", "switch": ".nro",
         "ps2": ".elf", "psp": ".pbp", "xbox": ".xbe", "android": ".apk",
         "pcfx": ".cue", "3do": ".iso", "ti99": ".bin", "astrocade": ".bin",
         "loopy": ".bin", "channelf": ".bin", "odyssey2": ".bin",
         "xbox360": ".xex", "pc88": ".d88", "fmtowns": ".iso", "cdi": ".cue",
         "pokemini": ".min", "coco": ".ccc", "x68000": ".xdf", "amiga": ".adf", "ps3": ".self",
         "ngage": ".sis", "vita": ".vpk", "vb": ".vb", "playdate": ".pdx", "gw_stm32": ".bin",
         "neogeocd": ".cue", "segacd": ".cue", "atarist": ".st", "sega32x": ".32x"}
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
                      "neogeocd", "segacd", "atarist", "sega32x"}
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
    "cpc": "Native Z80; Mode 1 320x200 software bitmap, AY tones and K1 joystick/matrix input (.dsk).",
    "apple2": "Native 6502; HGR 280x192 software bitmap, one-bit speaker and keyboard input. ProDOS disk with GAME/STARTUP (.dsk).",
    "bbc": "Native 6502; Mode 5 160x256 software bitmap, SN76489 tones and matrix input (.ssd).",
    "vic20": "Native 6502; VIC-I character playfield, software sprites, colour RAM and VIC tones; needs 8 KiB+ RAM (.prg).",
    "atari7800": "Native 6502; Maria 160A direct window (160x64), TIA tones and joystick; 4 KiB RAM profile (.a78).",
    "ngpc": "Native TLCS-900/H; K2GE 2bpp tiles, 64 sprites, 16 palettes, streamed columns and T6W28 tones (.ngc).",
    "msdos": "Native 32-bit DJGPP + Allegro 4; 320x240 RGB565 software framebuffer, Sound Blaster/PCM WAV audio and .SAV persistence (.exe).",
    "portmaster": "Native aarch64 (glibc 2.31) + SDL2 + OpenGL ES 2.0; dynamic screen scaling, gamecontrollerdb.txt and launch script (.zip).",
    "wasm": "Native WebAssembly (Emscripten + SDL2); self-contained HTML5 canvas, WebAudio PCM and localStorage persistence (.html).",
    "vectrex": "Native 6809 Nano runtime; vector shapes, BIOS text, 8 entities, original kernel (no BIOS ROM included).",
    "intv": "Native CP1610 Nano runtime; STIC cards, four entities, text/score, hand controller and PSG beep. Needs exec.bin/grom.bin.",
    "atari2600": "Native 6507 Nano runtime; two entities, TIA playfield graphics, joystick fire and TIA beep, no in-game text (README/port note).",
    "gamecube": "Native AOT (devkitPPC/libogc); 320x240 RGB565 GX texture, AESND PCM and 2048-byte memory-card saves (.dol).",
    "wii": "Native AOT (devkitPPC/libogc); 320x240 GX texture, AESND PCM, Wii Remote input and sd:/ MCS3 saves (.dol).",
    "nds": "Native AOT (devkitARM/libnds); 320x240 BGR555 canvas on the mode-5 bitmap BG, maxmod PCM and sd:/ saves (.nds).",
    "3ds": "Native AOT (devkitARM/libctru); 320x240 canvas on the top screen, NDSP PCM and sdmc:/ MCS3 saves (.3dsx).",
    "switch": "Native AOT (devkitA64/libnx); 320x240 canvas scaled to 720p, audout PCM and MCS3 saves next to the NRO (.nro).",
    "ps2": "Native AOT; gsKit 320x240 RGB565 framebuffer, embedded audsrv PCM audio and libpad input (.elf for ps2link/PCSX2).",
    "psp": "Native AOT; GU 320x240 RGB565 framebuffer, hardware PCM audio and controller input (.pbp EBOOT).",
    "xbox": "Native AOT with nxdk/SDL2; 320x240 scaled to 640x480, queued PCM audio and Xbox controller input (.xbe).",
    "android": "Native AOT NativeActivity; EGL/GLES2 320x240 canvas, OpenSL ES PCM audio and key/gamepad input (.apk).",
    "pcfx": "Phase 5 Native AOT (NEC PC-FX V810); bootable Mode-1 CUE/BIN CD image with KING BG0 256-colour bitmap video, FX-PAD input and SoundBox PSG tones. Boot sector template extracted at build time from user-supplied PC-FX BIOS; validated in mednafen_pcfx.",
    "3do": "Phase 5 Native AOT (3DO ARM60/Portfolio); trapexit 3do-devkit in .toolchain/3do-devkit (Norcroft ARM C, armlink, modbin, 3dt) builds a signed OperaFS .iso with 320x240 15-bit RGB video, sprites, tilemap, text, control pad input and square.dsp/mixer2x2 audio. Requires user-supplied 3DO BIOS in Opera; validated in opera.",
    "ti99": "Phase 5 R&D PoC (TMS9900 + TMS9918A); 8 KiB cartridge ROM (.bin) assembled with naken_asm. Requires TI-99/4A system ROMs in MAME.",
    "astrocade": "Phase 5 Native AOT (Z80); 256 KiB banked cartridge (.bin) with 160x102 2bpp bitmap, 4-colour sprites/text, Tiled maps, banked assets, Bally tone audio and Blue Ram 32K expansion. Run in MAME with -exp blue_ram_32k -cart game.bin and user-supplied Astrocade BIOS.",
    "loopy": "Phase 5 R&D PoC (Hitachi SH-1 big-endian); 64 KiB cartridge ROM (.bin). Experimental; MAME emulation is incomplete.",
    "channelf": "Phase 5 R&D PoC (Fairchild F8); 2 KiB cartridge ROM (.bin) assembled with naken_asm. Requires Channel F BIOS in FreeChaF/MAME.",
    "odyssey2": "Phase 5 R&D PoC (Intel 8048); 2 KiB cartridge ROM (.bin) assembled with naken_asm. Requires o2rom.bin BIOS in O2EM/MAME.",
    "xbox360": "Phase 4 PoC (Xenon PowerPC64); XEX2 executable (.xex). Requires RGH/JTAG on hardware; limited homebrew support in Xenia.",
    "pc88": "Phase 4 Native AOT (NEC PC-88 Z80); z88dk +pc88 .d88 boot image with 640x200 8-colour GVRAM bitplanes, tilemap/sprites, keyboard-matrix input and YM2203 SSG tones. Validated in Quasi88 with user-supplied PC-88 BIOS.",
    "fmtowns": "Phase 4 Native AOT (FM Towns x86/32-bit); DJGPP + IPL4 loader + ISO9660 (.iso). Requires FM Towns BIOS in system/geartowns (or configured system dir).",
    "cdi": "Phase 4 Native AOT (Philips CD-i SCC68070/CD-RTOS); TwBurn cdi-sdk (xcc/l68/fixmod) in .toolchain/cdi-sdk + native Green Book master (tools/cdi-native-master/cdi_master.py, no DOSBox) build a bootable .cue/.bin with a CD-RTOS module, 384x280 MCD212 CLUT7 video (320x240 4bpp canvas), text/sprites/tilemap, pointer/D-pad input and D_ASTRO soundmap audio. Requires user-supplied CD-i BIOS in same_cdi.",
    "pokemini": "Phase 3 PoC (S1C88); 64 KiB .min cartridge ROM. Validated in PokeMini with bios.min.",
    "coco": "Phase 3 PoC (TRS-80 CoCo 6809); 8 KiB .ccc Program Pak assembled with naken_asm.",
    "x68000": "Phase 3 Native AOT (Sharp X68000 68000); 1232 KiB .xdf loader uses IOCS _B_READ, 512x512 16-colour GVRAM mode 4 (320x200 game viewport), YM2151 OPM audio and PIA joystick input. Requires Keropi BIOS (iplrom.dat + cgrom.dat) in RetroArch system/keropi/; validated in px68k.",
    "amiga": "Phase 3 Native AOT (Amiga OCS/ECS 68000); checksummed 880 KiB .adf bootblock loads the game via trackdisk.device, 320x200 16-colour 4-bitplane video/copper, Paula audio and joystick input. Validated in PUAE with AROS or Kickstart.",
    "ps3": "Phase 3 PoC (Cell PPU64); SCE FSELF (.self). Requires ps3dev/PSL1GHT and legal PS3UPDAT.PUP in RPCS3.",
    "ngage": "Phase 2 Native AOT (Nokia N-Gage ARMv4T); Symbian 6.1 framebuffer 176x208, deduplicated assets (.sis).",
    "vita": "Phase 2 Native AOT (PS Vita ARMv7-A); 960x544 GXM/libvita2d, ux0:data saves, deduplicated assets (.vpk).",
    "vb": "Phase 2 Native AOT (Virtual Boy V810); power-of-two .vb with software-rendered 384x224 2bpp VIP framebuffers (4 red shades), tilemap/sprites/text, VSU tones and serial gamepad input. Built with bundled .toolchain/llvm-v810; validated in mednafen_vb.",
    "playdate": "Phase 2 Native AOT (Playdate Cortex-M7 via SDK C API); 400x240 1-bit LCD (320x240 viewport) with glyph/sprites/tilemap, D-pad/A (ENTER) / B (FIRE) input and AudioSource square-wave tones. Builds pdex.dll (Simulator) and pdex.bin (device) into a .pdx; validated in Playdate Simulator 2.6.2.",
    "gw_stm32": "Phase 2 Native AOT (Game & Watch 2020/2021 STM32H7B0); 320x240 RGB565 TFT + QSPI BIOS nano (.bin). Not SM5xx.",
    "neogeocd": "Phase 1 Native AOT (Neo Geo CD 68000); ISO9660 IPL.TXT + PRG.PRG (.cue/.bin). Validated in NeoCD with user BIOS.",
    "segacd": "Phase 1 Native AOT (Sega CD / Mega-CD 68000); freestanding Genesis VDP/PSG runtime in Word RAM + ISO9660 payload, region security program extracted at build time from local legal BIOS (.cue/.bin). Validated in Genesis Plus GX and PicoDrive.",
    "atarist": "Phase 1 Native AOT (Atari ST/STE 68000); 720 KiB .st floppy with XBIOS Floprd boot-sector payload loader, Shifter 320x200 16-colour bitplanes, IKBD input and YM2149 tones. Validated in Hatari with TOS/EmuTOS.",
    "sega32x": "Phase 1 Native AOT (Sega 32X); Genesis/MD 68k runtime with sprites, Tiled scroll, HUD text and audio wrapped in a 32X ROM (.32x). Validated in PicoDrive and BlastEm.",
}


def port_label(port: str) -> str:
    label = {"n64": "N64", "neogeo": "Neo Geo", "jaguar": "Atari Jaguar", "gbc": "Game Boy Color",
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
             "atarist": "Atari ST / STE", "sega32x": "Sega 32X"}.get(
        port, port.upper() if port in {"gb", "nes", "gba", "snes", "ps1"} else port.capitalize())
    return label + (" (experimental)" if port in EXPERIMENTAL_PORTS else "")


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
    if sys.platform == "win32":
        candidate = Path("C:/RetroArch-Win64/retroarch.exe")
        if candidate.is_file():
            return str(candidate)
    return "retroarch"


def default_retrobat() -> str:
    """Return the RetroBat installation directory configured for this machine."""
    candidates = [os.environ.get("RETROBAT", ""), "C:/retrobat", "C:/RetroBat"]
    for value in candidates:
        if value and Path(value).expanduser().is_dir():
            return str(Path(value).expanduser())
    return ""


def default_other_emulators() -> str:
    """Return the extra standalone emulators directory configured for this machine."""
    candidates = [os.environ.get("MACONDO_OTHER_EMULATORS", ""), "C:/otrosemuladores"]
    for value in candidates:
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
            "search_max_kb": 2048, "export_port": "windows", "export_run_emulator": False}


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


def custom_emulator_entry(settings: dict, port: str) -> dict | None:
    """Return a configured or auto-detected standalone emulator from ``other_emulators``."""
    entry = (settings.get("custom_emulator_map") or {}).get(port)
    if isinstance(entry, dict) and entry.get("command"):
        cmd = str(entry["command"])
        cmd_path = Path(cmd)
        if cmd_path.is_file() or shutil.which(cmd):
            return {"display": str(entry.get("display") or cmd_path.stem),
                    "command": cmd,
                    "args": [str(a) for a in (entry.get("args") or [])]}
    base = str(settings.get("other_emulators") or default_other_emulators()).strip()
    if base and port == "ngage":
        eka = Path(base) / "eka2l1" / ("eka2l1_qt.exe" if os.name == "nt" else "eka2l1_qt")
        if eka.is_file():
            return {"display": "EKA2L1 (N-Gage)", "command": str(eka), "args": []}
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
    candidates.append(Path("C:/retrobat/emulationstation/emulatorLauncher.exe"))
    candidates.append(Path("C:/RetroBat/emulationstation/emulatorLauncher.exe"))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[0]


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
Buttons/A = `X`
Buttons/B = `Z`
Buttons/1 = `1`
Buttons/2 = `C`
Buttons/- = Q
Buttons/+ = `RETURN`
Buttons/Home = `HOME`
D-Pad/Up = `UP`
D-Pad/Down = `DOWN`
D-Pad/Left = `LEFT`
D-Pad/Right = `RIGHT`
Extension = None"""
DOLPHIN_GCPAD1_SECTION = """[GCPad1]
Device = DInput/0/Keyboard Mouse
Buttons/A = `X`
Buttons/B = `Z`
Buttons/Start = `RETURN`
D-Pad/Up = `UP`
D-Pad/Down = `DOWN`
D-Pad/Left = `LEFT`
D-Pad/Right = `RIGHT`"""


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
    """Launch a DOL in standalone Dolphin without focus pause or missing keys."""
    rom = Path(rom).expanduser()
    if port not in ("gamecube", "wii") or rom.suffix.lower() != ".dol":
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
        cmd_path = Path(entry["command"])
        cwd = str(cmd_path.parent) if cmd_path.is_file() else str(rom.resolve().parent)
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
