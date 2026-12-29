#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Rebuild the IDE's RetroBat system/emulator catalogue.

The IDE does not scan RetroBat every time it opens.  This script reads
RetroBat's ``es_systems.cfg`` and ``es_settings.cfg`` and writes a small cached
catalogue to ``config/retrobat_systems.json``.  The editor uses that cache to
offer a second launcher backend next to RetroArch:

* ``libretro`` systems are launched through RetroBat's bundled RetroArch;
* standalone systems (Dolphin, melonDS, Citra, Ryujinx, PPSSPP, PCSX2, …) are
  launched through RetroBat's ``emulatorLauncher.exe``.

Run it after installing, removing or reconfiguring RetroBat emulators:

    python IDE/retrobat_systems.py
    python IDE/retrobat_systems.py --verbose
"""
from __future__ import annotations

import argparse
import datetime as _datetime
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ENGINE_ROOT = SCRIPT_DIR.parent
DEFAULT_OUTPUT = SCRIPT_DIR / "config" / "retrobat_systems.json"
DEFAULT_SETTINGS = SCRIPT_DIR / "config" / "settings.json"
SCHEMA = 1

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from macondo_ide.core import PORTS, port_label  # noqa: E402

# Macondo port -> RetroBat system name.  Ports without a matching RetroBat
# system are intentionally omitted (desktop, PortMaster, WebAssembly, VIC-20).
PORT_SYSTEMS = {
    "vectrex": "vectrex",
    "intv": "intellivision",
    "atari2600": "atari2600",
    "gba": "gba",
    "genesis": "megadrive",
    "snes": "snes",
    "ps1": "psx",
    "dreamcast": "dreamcast",
    "saturn": "saturn",
    "n64": "n64",
    "jaguar": "jaguar",
    "neogeo": "neogeo",
    "gb": "gb",
    "nes": "nes",
    "gbc": "gbc",
    "sms": "mastersystem",
    "gg": "gamegear",
    "pce": "pcengine",
    "sg1000": "sg1000",
    "coleco": "colecovision",
    "msx": "msx1",
    "atari8": "atari800",
    "atari5200": "atari5200",
    "lynx": "lynx",
    "c64": "c64",
    "wswan": "wswan",
    "zx": "zxspectrum",
    "cpc": "amstradcpc",
    "apple2": "apple2",
    "bbc": "bbcmicro",
    "atari7800": "atari7800",
    "ngpc": "ngpc",
    "msdos": "dos",
    "gamecube": "gamecube",
    "wii": "wii",
    "nds": "nds",
    "3ds": "3ds",
    "switch": "switch",
    "ps2": "ps2",
    "psp": "psp",
    "xbox": "xbox",
    "neogeocd": "neogeocd",
    "segacd": "megacd",
    "atarist": "atarist",
    "sega32x": "sega32x",
    "vb": "virtualboy",
    "vita": "psvita",
    "ngage": "ngage",
    # gw_stm32 is deliberately omitted: RetroBat's "gameandwatch" system and
    # the "gw" core emulate original LCD handhelds (.mgw), not STM32 2020/2021
    # re-releases or Macondo's raw .bin firmware.
    "pokemini": "pokemini",
    "coco": "coco",
    "x68000": "x68000",
    "amiga": "amiga500",
    "ps3": "ps3",
    "xbox360": "xbox360",
    "pc88": "pc88",
    "fmtowns": "fmtowns",
    "cdi": "cdi",
    "pcfx": "pcfx",
    "3do": "3do",
    "ti99": "ti99",
    "astrocade": "astrocade",
    "loopy": "casloopy",
    "channelf": "channelf",
    "odyssey2": "odyssey2",
}

# RetroBat stores some standalone emulators under a different folder name.
EMULATOR_FOLDERS = {
    "dolphin": "dolphin-emu",
    "dolphin-emu": "dolphin-emu",
    "melonds": "melonds",
    "melondsds": "melonds",
    "desmume": "desmume",
    "citra": "citra",
    "citra-canary": "citra-canary",
    "lime3ds": "lime3ds",
    "eden": "eden",
    "citron": "citron",
    "ryujinx": "ryujinx",
    "sudachi": "sudachi",
    "suyu": "suyu",
    "yuzu": "yuzu",
    "yuzu-early-access": "yuzu-early-access",
    "ppsspp": "ppsspp",
    "pcsx2": "pcsx2",
    "pcsx2-16": "pcsx2-16",
    "play": "play",
    "xemu": "xemu",
    "flycast": "flycast",
    "redream": "redream",
    "demul": "demul",
    "mednafen": "mednafen",
    "bizhawk": "bizhawk",
    "ssf": "ssf",
    "mupen64": "mupen64",
    "project64": "project64",
    "simple64": "simple64",
    "ares": "ares",
    "mame": "mame",
    "hbmame": "hbmame",
    "fbneo": "fbneo",
    "snes9x": "snes9x",
    "stella": "stella",
    "applewin": "applewin",
    "capriceforever": "capriceforever",
    "fpinball": "fpinball",
}

DISPLAY_NAMES = {
    "libretro": "RetroBat RetroArch",
    "dolphin": "Dolphin",
    "melonds": "melonDS",
    "citra": "Citra",
    "citra-canary": "Citra Canary",
    "lime3ds": "Lime3DS",
    "eden": "Eden",
    "citron": "Citron",
    "ryujinx": "Ryujinx",
    "sudachi": "Sudachi",
    "suyu": "Suyu",
    "yuzu": "yuzu",
    "yuzu-early-access": "yuzu Early Access",
    "ppsspp": "PPSSPP",
    "pcsx2": "PCSX2",
    "pcsx2-16": "PCSX2 1.6",
    "xemu": "xemu",
    "flycast": "Flycast",
    "redream": "Redream",
    "mednafen": "Mednafen",
    "bizhawk": "BizHawk",
    "ssf": "SSF",
    "mupen64": "Mupen64Plus",
    "project64": "Project64",
    "simple64": "Simple64",
}

# Preferred RetroBat emulator per Macondo port when several are installed.
PREFERRED = {
    "gamecube": ("dolphin", "libretro:dolphin"),
    "wii": ("dolphin", "libretro:dolphin"),
    "nds": ("libretro:melondsds", "melonds", "libretro:melonds",
            "libretro:desmume", "libretro:desmume2015"),
    "3ds": ("libretro:azahar", "azahar", "citra", "lime3ds", "citra-canary", "libretro:citra"),
    "switch": ("eden", "ryujinx", "sudachi", "citron", "suyu", "yuzu", "yuzu-early-access"),
    "ps2": ("pcsx2", "libretro:pcsx2", "play"),
    "psp": ("ppsspp", "libretro:ppsspp"),
    "xbox": ("xemu", "cxbx-reloaded"),
    "dreamcast": ("flycast", "redream", "libretro:flycast"),
    "saturn": ("libretro:mednafen_saturn", "libretro:kronos", "ssf", "mednafen"),
    "n64": ("libretro:mupen64plus_next", "libretro:parallel_n64",
            "mupen64", "simple64", "project64"),
    "ps1": ("duckstation", "libretro:swanstation", "libretro:mednafen_psx_hw",
            "libretro:mednafen_psx", "libretro:pcsx_rearmed"),
}

HOST = "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")


def _resolve(value, base):
    path = Path(os.path.expanduser(str(value)))
    return path if path.is_absolute() else base / path


def _read_ide_settings():
    try:
        data = json.loads(DEFAULT_SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def locate(retrobat=None):
    """Return the RetroBat root directory."""
    settings = _read_ide_settings()
    configured = ""
    cfg = ENGINE_ROOT / "maco.config"
    if cfg.is_file():
        import configparser
        parser = configparser.ConfigParser(interpolation=None)
        with cfg.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
        for section in ("windows" if os.name == "nt" else "linux", "common"):
            if parser.has_section(section) and parser.get(section, "retrobat", fallback="").strip():
                configured = parser.get(section, "retrobat").strip()
                break
    candidates = [retrobat, os.environ.get("RETROBAT"), settings.get("retrobat"), configured]
    for value in candidates:
        if not value:
            continue
        path = _resolve(value, ENGINE_ROOT)
        if path.is_file() and path.name.lower() == "emulatorlauncher.exe":
            path = path.parent.parent
        if path.is_dir():
            return path
    return Path(configured) if configured else Path("retrobat")


def _systems_file(retrobat: Path):
    candidates = [
        retrobat / "emulationstation" / ".emulationstation" / "es_systems.cfg",
        retrobat / "system" / "templates" / "emulationstation" / "es_systems.cfg",
    ]
    return next((path for path in candidates if path.is_file()), candidates[0])


def _settings_file(retrobat: Path):
    candidates = [
        retrobat / "emulationstation" / ".emulationstation" / "es_settings.cfg",
    ]
    return next((path for path in candidates if path.is_file()), candidates[0])


def _read_es_settings(path: Path) -> dict:
    values = {}
    if not path.is_file():
        return values
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        return values
    for item in root.findall(".//*[@name]"):
        name = item.get("name", "")
        value = item.get("value", "")
        if name:
            values[name] = value
    return values


def _normalise_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _available_executable(retrobat: Path, emulator: str) -> bool:
    folder_name = EMULATOR_FOLDERS.get(emulator.lower(), emulator)
    folder = retrobat / "emulators" / folder_name
    if not folder.is_dir():
        # Case-insensitive match for installations with different casing.
        emulators = retrobat / "emulators"
        if emulators.is_dir():
            wanted = _normalise_name(folder_name)
            folder = next((item for item in emulators.iterdir()
                           if item.is_dir() and _normalise_name(item.name) == wanted), folder)
    if not folder.is_dir():
        return False
    for pattern in ("*.exe", "*.bat", "*.cmd", "*.AppImage"):
        if any(folder.glob(pattern)):
            return True
    # Some builds nest the executable one directory deeper.
    return any(any(folder.glob(f"*/{pattern}")) for pattern in ("*.exe", "*.bat", "*.cmd"))


def _libretro_core(retrobat: Path, core: str) -> Path:
    cores = retrobat / "emulators" / "retroarch" / "cores"
    for suffix in ("_libretro.dll", "_libretro.so", "_libretro.dylib"):
        candidate = cores / f"{core}{suffix}"
        if candidate.is_file():
            return candidate
    return cores / f"{core}_libretro.dll"


def _display(emulator: str, core: str) -> str:
    label = DISPLAY_NAMES.get(emulator.lower(), emulator.replace("-", " ").title())
    if core:
        return f"{label} — {core}"
    return label


def _core_display(retrobat: Path, core: str) -> str:
    info = retrobat / "emulators" / "retroarch" / "info" / f"{core}_libretro.info"
    if info.is_file():
        try:
            for raw in info.read_text(encoding="utf-8", errors="replace").splitlines():
                if raw.strip().lower().startswith("corename") and "=" in raw:
                    return raw.split("=", 1)[1].strip().strip('"')
        except OSError:
            pass
    return core


def _parse_system(node: ET.Element) -> dict | None:
    name = (node.findtext("name") or "").strip().lower()
    if not name:
        return None
    extensions = [item.strip().lower().lstrip(".")
                  for item in (node.findtext("extension") or "").split()
                  if item.strip()]
    emulators = []
    for item in node.findall("./emulators/emulator"):
        emulator = (item.get("name") or "").strip()
        if not emulator:
            continue
        # "libretro" lists real RetroArch cores in <cores>; standalone
        # emulators use <core> or <cores> for their executable/variant option.
        core_nodes = item.findall("./cores/core")
        if emulator != "libretro":
            core_nodes += item.findall("./core")
        variants = []
        seen = set()
        for core_node in core_nodes:
            value = (core_node.text or "").strip()
            if not value or value in seen:
                continue
            seen.add(value)
            variants.append({"core": value,
                             "incompatible": (core_node.get("incompatible_extensions") or "").split(),
                             "default_core": core_node.get("default") == "true"})
        if not variants:
            variants = [{"core": "", "incompatible": [], "default_core": False}]
        emulators.append({"emulator": emulator, "cores": variants})
    return {"system": name, "label": (node.findtext("fullname") or name).strip(),
            "extensions": extensions, "emulators": emulators}


def _choices(parsed: dict, retrobat: Path, port: str, es_settings: dict) -> list[dict]:
    suffix = PORTS.get(port, "").lstrip(".").lower()
    records = []
    for item in parsed["emulators"]:
        emulator = item["emulator"]
        for variant in item["cores"]:
            core = variant["core"]
            incompatible = [value.strip().lower().lstrip(".") for value in variant["incompatible"]
                            if value.strip()]
            if suffix and any(value in (suffix, f".{suffix}") for value in incompatible):
                continue
            if emulator == "libretro":
                available = _libretro_core(retrobat, core).is_file()
                display = f"RetroBat RetroArch — {_core_display(retrobat, core)}"
            else:
                available = _available_executable(retrobat, emulator)
                display = _display(emulator, "")
                if core:
                    display = f"{display} ({core})"
            records.append({
                "emulator": emulator,
                "core": core,
                "display": display,
                "available": bool(available),
                "default_core": variant["default_core"],
            })
    return records


def _choose_default(port: str, records: list[dict], es_settings: dict, system: str) -> str:
    def key(record):
        return f"{record['emulator']}:{record['core']}" if record["core"] else record["emulator"]

    configured_emulator = str(es_settings.get(f"{system}.emulator", "")).strip()
    configured_core = str(es_settings.get(f"{system}.core", "")).strip()
    if configured_emulator:
        match = next((record for record in records
                      if record["emulator"] == configured_emulator
                      and (not configured_core or record["core"] == configured_core)), None)
        if match:
            return key(match)
    configured = f"{configured_emulator}:{configured_core}" if configured_core else configured_emulator
    keys = [key(record) for record in records]
    if configured in keys:
        return configured
    rank = {value.lower(): index for index, value in enumerate(PREFERRED.get(port, ()))}

    def rank_of(record):
        full = key(record).lower()
        emulator = record["emulator"].lower()
        return min(rank.get(full, len(rank)), rank.get(emulator, len(rank)))

    available = [record for record in records if record["available"]]
    if available:
        available.sort(key=lambda record: (rank_of(record),
                                           record["emulator"].lower() != "libretro",
                                           not record["default_core"], record["display"].lower()))
        return key(available[0])
    if records:
        records.sort(key=lambda record: (rank_of(record), record["display"].lower()))
        return key(records[0])
    return ""


def build_catalog(retrobat=None):
    root = locate(retrobat)
    systems_path = _systems_file(root)
    settings_path = _settings_file(root)
    es_settings = _read_es_settings(settings_path)
    parsed = {}
    if systems_path.is_file():
        try:
            tree = ET.parse(systems_path)
            for node in tree.getroot().findall(".//system"):
                system = _parse_system(node)
                if system:
                    parsed[system["system"]] = system
        except (OSError, ET.ParseError):
            parsed = {}

    ports = {}
    for port, system in PORT_SYSTEMS.items():
        parsed_system = parsed.get(system)
        if not parsed_system:
            continue
        records = _choices(parsed_system, root, port, es_settings)
        ports[port] = {
            "label": port_label(port).replace(" (experimental)", ""),
            "system": system,
            "system_label": parsed_system["label"],
            "extensions": parsed_system["extensions"],
            "default": _choose_default(port, records, es_settings, system),
            "emulators": [{key: record[key] for key in
                           ("emulator", "core", "display", "available")}
                          for record in records],
        }

    launcher = root / "emulationstation" / "emulatorLauncher.exe"
    return {
        "schema": SCHEMA,
        "generated": _datetime.datetime.now(_datetime.timezone.utc).isoformat(timespec="seconds"),
        "retrobat": str(root),
        "launcher": str(launcher),
        "systems_file": str(systems_path),
        "settings_file": str(settings_path),
        "ports": ports,
    }


def _write_atomic(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--retrobat", metavar="DIR",
                        help="RetroBat directory; defaults to settings.json, RETROBAT or maco.config")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help=f"catalogue path (default: {DEFAULT_OUTPUT})")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    catalog = build_catalog(args.retrobat)
    _write_atomic(args.output, json.dumps(catalog, indent=2, ensure_ascii=False) + "\n")

    entries = catalog["ports"]
    with_choices = sum(1 for entry in entries.values() if entry["emulators"])
    available = sum(1 for entry in entries.values()
                    if any(record["available"] for record in entry["emulators"]))
    print(f"{args.output}: {available}/{len(PORT_SYSTEMS)} ports with an installed RetroBat emulator "
          f"({with_choices} systems listed)")
    print(f"  RetroBat: {catalog['retrobat']}")
    print(f"  Systems:  {catalog['systems_file']}")
    if args.verbose:
        for port, entry in entries.items():
            choices = ", ".join(record["emulator"] + (f":{record['core']}" if record["core"] else "")
                                for record in entry["emulators"]) or "-"
            print(f"  {port:10} {entry['default'] or '-':28} {choices}")
        missing = [port for port in PORT_SYSTEMS if port not in entries]
        if missing:
            print("  Missing RetroBat systems: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
