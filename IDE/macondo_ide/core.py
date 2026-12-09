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
         "ngpc": ".ngc"}
# Cached catalogue written by IDE/retroarch_cores.py.  The editor reads this
# file at startup instead of scanning RetroArch's cores and .info files.
CORE_CATALOG_FILE = "retroarch_cores.json"
EXPERIMENTAL_PORTS = {"dreamcast", "saturn", "n64", "jaguar", "neogeo", "gb", "nes", "gbc", "sms", "gg", "pce",
                      "sg1000", "coleco", "msx", "atari8", "atari5200", "lynx", "c64", "wswan",
                      "zx", "cpc", "apple2", "bbc", "vic20", "atari7800", "ngpc",
                      "vectrex", "intv", "atari2600"}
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
    "vectrex": "Native 6809 Nano runtime; vector shapes, BIOS text, 8 entities, original kernel (no BIOS ROM included).",
    "intv": "Native CP1610 Nano runtime; STIC cards, four entities, text/score, hand controller and PSG beep. Needs exec.bin/grom.bin.",
    "atari2600": "Native 6507 Nano runtime; two entities, TIA playfield graphics, joystick fire and TIA beep, no in-game text (README/port note).",
}


def port_label(port: str) -> str:
    label = {"n64": "N64", "neogeo": "Neo Geo", "jaguar": "Atari Jaguar", "gbc": "Game Boy Color",
             "sms": "Master System", "gg": "Game Gear", "pce": "PC Engine",
             "sg1000": "SG-1000", "coleco": "ColecoVision", "atari8": "Atari 8-bit",
             "atari5200": "Atari 5200", "lynx": "Atari Lynx", "c64": "Commodore 64",
             "wswan": "WonderSwan", "msx": "MSX", "zx": "ZX Spectrum", "cpc": "Amstrad CPC",
             "apple2": "Apple II", "bbc": "BBC Micro", "vic20": "Commodore VIC-20",
             "atari7800": "Atari 7800", "ngpc": "Neo Geo Pocket Color",
             "vectrex": "Vectrex", "intv": "Intellivision", "atari2600": "Atari 2600"}.get(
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


def default_settings() -> dict:
    engine = IDE_ROOT.parent
    suffix = ".exe" if sys.platform == "win32" else ""
    return {"engine_root": str(engine), "compiler": str(engine / ("macoc" + suffix)),
            "runtime": str(engine / ("macorun" + suffix)),
            "retroarch": default_retroarch(), "retroarch_core_map": {},
            "font_size": 11,
            "tab_width": 4, "word_wrap": False, "restore_session": True,
            "search_globs": "*.maco;*.m8t;*.h;*.hpp;*.c;*.cpp;*.json;*.xml;*.txt;*.md;*.config;*.tmx;*.tsx;*.tmj;*.tsj",
            "search_max_kb": 2048, "export_port": "windows", "export_run_emulator": False}


def load_core_catalog(config_dir: Path) -> dict:
    """Read the per-port core catalogue cached by IDE/retroarch_cores.py."""
    data = load_json(Path(config_dir) / CORE_CATALOG_FILE, {})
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
    files = core_files(catalog, port)
    return value if value in files else (files[0] if files else "")


def selected_core(settings: dict, catalog: dict, port: str) -> str:
    """Choose the user's override, else the catalogue's detected default."""
    files = core_files(catalog, port)
    chosen = (settings.get("retroarch_core_map") or {}).get(port, "")
    if isinstance(chosen, str) and chosen in files:
        return chosen
    return default_core(catalog, port)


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


def emulator_command(settings: dict, port: str, rom: Path,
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
    return str(emulator), ["-L", str(core), str(rom.resolve())], str(emulator.parent)
