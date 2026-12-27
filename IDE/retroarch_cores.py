#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Rebuild the IDE's per-console RetroArch core catalogue.

The IDE deliberately does not scan RetroArch at startup: that would read dozens
of core DLLs and .info files every time the editor opens.  Run this script after
installing or removing cores and it writes ``config/retroarch_cores.json`` next
to the IDE settings.  The editor only reads that cached file.

The script reads RetroArch's own ``info/*.info`` metadata (or the equivalent
files next to the configured cores directory) and keeps a core for a Macondo
port when:

* its ``systemid`` is one of the systems that port emulates, and
* its ``supported_extensions`` includes the port's output extension.

``config/settings.json`` can still override the preferred core for one port
(``retroarch_core_map``); this script never rewrites those user choices.
"""
from __future__ import annotations

import argparse
import configparser
import ctypes
import datetime as _datetime
import json
import os
import shutil
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
ENGINE_ROOT = SCRIPT_DIR.parent
DEFAULT_OUTPUT = SCRIPT_DIR / "config" / "retroarch_cores.json"
DEFAULT_SETTINGS = SCRIPT_DIR / "config" / "settings.json"
MACO_CONFIG = ENGINE_ROOT / "maco.config"
DEFAULT_RETROARCH = Path("C:/RetroArch-Win64/retroarch.exe")
SCHEMA = 1

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
from macondo_ide.core import PORTS, port_label  # noqa: E402

PORT_EXTENSION = {port: suffix.lstrip(".") for port, suffix in PORTS.items()
                  if port not in ("windows", "linux", "macos") and suffix}
PORT_LABELS = {port: port_label(port).replace(" (experimental)", "")
               for port in PORT_EXTENSION}

# Only console ports with a file extension can be launched in RetroArch.
PORT_SYSTEMS = {
    "vectrex": ("vectrex",),
    "intv": ("intellivision",),
    "atari2600": ("atari_2600",),
    "gba": ("game_boy_advance",),
    "genesis": ("mega_drive",),
    "snes": ("super_nes",),
    "ps1": ("playstation",),
    "dreamcast": ("dreamcast",),
    "saturn": ("sega_saturn",),
    "n64": ("nintendo_64", "n64"),
    "jaguar": ("atari_jaguar",),
    "neogeo": ("neogeo", "neo_geo_cd"),
    "gb": ("game_boy",),
    "nes": ("nes",),
    "gbc": ("game_boy",),
    "sms": ("master_system", "mega_drive"),
    "gg": ("master_system", "mega_drive"),
    "pce": ("pc_engine",),
    "sg1000": ("master_system", "mega_drive", "colecovision"),
    "coleco": ("colecovision",),
    "msx": ("msx",),
    "atari8": ("atari_5200", "atari_8bit"),
    "atari5200": ("atari_5200",),
    "lynx": ("atari_lynx",),
    "c64": ("commodore_c64",),
    "wswan": ("wonderswan",),
    "zx": ("zx_spectrum",),
    "cpc": ("cpc",),
    "apple2": ("apple_ii",),
    "bbc": ("bbcmicro", "bbc_micro", "bbc", "acorn_bbc"),
    "vic20": ("commodore_vic20",),
    "atari7800": ("atari_7800",),
    "ngpc": ("neo_geo_pocket",),
    "msdos": ("dos",),
    "gamecube": ("gamecube",),
    "wii": ("gamecube", "wii"),
    "nds": ("nds",),
    "3ds": ("3ds",),
    "switch": ("switch", "nintendo_switch"),
    "ps2": ("playstation2",),
    "psp": ("playstation_portable",),
    "neogeocd": ("neo_geo_cd",),
    "segacd": ("mega_drive",),
    "atarist": ("atari_st",),
    "sega32x": ("mega_drive",),
    "vb": ("virtual_boy",),
    "vita": ("playstation_vita",),
    "pokemini": ("pokemon_mini",),
    "x68000": ("sharp_x68000",),
    "amiga": ("commodore_amiga",),
    "ps3": ("playstation3",),
    "pc88": ("pc_88",),
    "cdi": ("cdi",),
    "pcfx": ("pc_fx",),
    "3do": ("3do",),
    "channelf": ("channel_f",),
    "odyssey2": ("odyssey2",),
    "xbox360": ("xbox_360",),
    "fmtowns": ("fm_towns",),
    # Ports without a direct libretro core still get an explicit catalogue
    # entry so the IDE reports "no compatible core installed" instead of
    # claiming the entire core catalogue is missing.  gw_stm32 deliberately
    # does not match the "gw" core: that core emulates original LCD handhelds,
    # not the STM32 Game & Watch re-releases.
    "ngage": ("nokia_ngage",),
    "playdate": ("playdate",),
    "gw_stm32": ("stm32_game_and_watch",),
    "coco": ("trs_80_coco",),
    "ti99": ("ti_99_4a",),
    "astrocade": ("bally_astrocade",),
    "loopy": ("loopy", "casio_loopy"),
    # Level 1-4 ports with libretro cores (kept in sync with retroarch_cores.json).
    "arduboy": ("arduboy",),
    "c128": ("commodore_c128",),
    "plus4": ("commodore_plus4",),
    "megaduck": ("mega_duck",),
    "thomson": ("thomson_moto",),
    "uzebox": ("uzebox",),
    "svision": ("supervision",),
    "pc98": ("pc_98",),
    "pico": ("mega_drive",),
    "cd32": ("commodore_amiga",),
    "pockstat": ("pocketstation",),
    "msx2": ("msx",),
    "x1": ("sharp_x1",),
}

# Extra cores whose systemid only names the vendor family but that accept this
# port's media.  The extension check below still has to pass.
PORT_CORE_OVERRIDES = {
    "coleco": ("bluemsx",),
    "sg1000": ("bluemsx",),
    "msx": ("bluemsx", "fmsx"),
    "msx2": ("bluemsx", "fmsx"),
    # fbneo reports the generic FB Alpha systemid, but the CPS-1/2/3 variants
    # cannot open Macondo's Neo Geo build.  Prefer Geolith (.neo) which boots
    # arbitrary homebrew cartridges directly without a hardcoded ROM database.
    "neogeo": ("geolith", "fbneo", "fbneo_neogeo", "fbalpha2012_neogeo"),
    "bbc": ("b2",),
}

# Companion extensions emitted alongside a port's primary artifact.
PORT_EXTRA_EXTENSIONS = {
    "neogeo": ("neo",),
}

# Most useful core first.  The catalogue's "default" is the first installed
# match; users can override it in the IDE settings.
PREFERRED = {
    "vectrex": ("vecx", "vemulator"),
    "intv": ("freeintv",),
    "atari2600": ("stella", "stella2023", "stella2014", "tia"),
    "gba": ("mgba", "gpsp", "vbam", "vba_next", "mesen2"),
    "genesis": ("genesis_plus_gx", "picodrive", "blastem", "clownmdemu",
                "genesis_plus_gx_wide"),
    "snes": ("snes9x", "bsnes", "mesen-s", "mednafen_supafaust", "snes9x2005",
             "snes9x2005_plus", "snes9x2002", "bsnes2014_accuracy"),
    "ps1": ("mednafen_psx", "mednafen_psx_hw", "swanstation", "pcsx_rearmed"),
    "dreamcast": ("flycast", "parallel_dc"),
    "saturn": ("mednafen_saturn", "kronos", "yabause", "yabasanshiro"),
    "n64": ("parallel_n64", "mupen64plus_next", "n64emu"),
    "jaguar": ("virtualjaguar",),
    "neogeo": ("geolith", "fbneo", "fbneo_neogeo", "neocd"),
    "gb": ("gambatte", "sameboy", "gearboy", "tgbdual", "doublecherrygb",
           "mesen2", "mgba"),
    "nes": ("mesen", "nestopia", "fceumm", "quicknes", "rustynes", "mesen2"),
    "gbc": ("gambatte", "sameboy", "gearboy", "tgbdual", "doublecherrygb",
            "mesen2", "mgba"),
    "sms": ("genesis_plus_gx", "gearsystem", "smsplus", "picodrive", "blastem"),
    "gg": ("genesis_plus_gx", "gearsystem", "smsplus", "picodrive", "blastem"),
    "pce": ("mednafen_pce", "mednafen_pce_fast", "mednafen_supergrafx",
            "geargrafx"),
    "sg1000": ("genesis_plus_gx", "gearsystem", "bluemsx", "smsplus"),
    "coleco": ("gearcoleco", "bluemsx", "jollycv"),
    "msx": ("bluemsx", "fmsx"),
    "msx2": ("bluemsx", "fmsx"),
    "atari8": ("atari800",),
    "atari5200": ("atari800", "a5200"),
    "lynx": ("mednafen_lynx", "handy", "gearlynx", "holani"),
    "c64": ("vice_x64sc", "vice_x64", "vice_xscpu64"),
    "wswan": ("mednafen_wswan",),
    "zx": ("fuse",),
    "cpc": ("cap32", "crocods"),
    "apple2": ("applewin",),
    "bbc": ("b2",),
    "vic20": ("vice_xvic",),
    "atari7800": ("prosystem",),
    "ngpc": ("mednafen_ngp", "race"),
    "msdos": ("dosbox_pure", "dosbox_core", "dosbox_svn", "dosbox"),
    "gamecube": ("dolphin", "dolphin_launcher"),
    "wii": ("dolphin", "dolphin_launcher"),
    "nds": ("melondsds", "melonds", "desmume", "desmume2015"),
    "3ds": ("azahar", "citra", "citra_canary", "citra2018"),
    "switch": ("ryujinx", "yuzu", "sudachi"),
    # PCEE2 shares the modern PCSX2 Vulkan output path and renders Macondo ELF
    # homebrew; LRPS2 (pcsx2_libretro.dll) hands back black frames for ELFs.
    "loopy": ("gloopy", "casio_loopy"),
    "ps2": ("pcee2", "pcsx2", "swanstation", "lrps2"),
    "psp": ("ppsspp", "ppsspp_2021"),
    "neogeocd": ("neocd", "fbneo"),
    "segacd": ("genesis_plus_gx", "picodrive"),
    "atarist": ("hatari", "hatarib", "hatari2014"),
    "sega32x": ("picodrive",),
    "vb": ("mednafen_vb",),
    "vita": ("vita3k",),
    "pokemini": ("pokemini",),
    "x68000": ("px68k",),
    "amiga": ("puae", "puae2021"),
    "ps3": ("rpcs3",),
    "pc88": ("quasi88",),
    "cdi": ("same_cdi", "cdi2015"),
    "pcfx": ("mednafen_pcfx",),
    "3do": ("opera",),
    "channelf": ("freechaf",),
    "odyssey2": ("o2em",),
    "xbox360": ("xenia_edge",),
    "fmtowns": ("geartowns",),
    "arduboy": ("ardens",),
    "c128": ("vice_x128",),
    "plus4": ("vice_xplus4",),
    "megaduck": ("sameduck",),
    "thomson": ("theodore",),
    "uzebox": ("uzem",),
    "svision": ("potator",),
    "pc98": ("np2kai",),
    "pico": ("picodrive",),
    "cd32": ("puae", "puae2021"),
    "pockstat": ("pokket",),
    "msx2": ("bluemsx", "fmsx"),
    "x1": ("x1",),
}


def _host():
    return "windows" if os.name == "nt" else ("macos" if sys.platform == "darwin" else "linux")


def _resolve(value, base):
    path = Path(os.path.expanduser(str(value)))
    return path if path.is_absolute() else base / path


def _config_value(parser, key):
    for section in (_host(), "common"):
        if parser.has_section(section):
            value = parser.get(section, key, fallback="").strip()
            if value:
                return value
    return ""


def _read_maco_config():
    parser = configparser.ConfigParser(interpolation=None)
    if MACO_CONFIG.is_file():
        with MACO_CONFIG.open(encoding="utf-8-sig") as stream:
            parser.read_file(stream)
    return parser


def _read_ide_settings():
    try:
        data = json.loads(DEFAULT_SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def locate(retroarch=None, cores=None):
    """Return ``(retroarch_executable, cores_dir, info_dir)``."""
    config = _read_maco_config()
    settings = _read_ide_settings()

    if retroarch:
        executable = _resolve(retroarch, ENGINE_ROOT)
    elif os.environ.get("MACONDO_RETROARCH"):
        executable = _resolve(os.environ["MACONDO_RETROARCH"], ENGINE_ROOT)
    elif _config_value(config, "retroarch"):
        executable = _resolve(_config_value(config, "retroarch"), ENGINE_ROOT)
    elif settings.get("retroarch"):
        executable = _resolve(settings["retroarch"], SCRIPT_DIR)
    elif DEFAULT_RETROARCH.is_file():
        executable = DEFAULT_RETROARCH
    else:
        found = shutil.which("retroarch")
        executable = Path(found) if found else Path("retroarch")

    if cores:
        core_dir = _resolve(cores, ENGINE_ROOT)
    elif os.environ.get("MACONDO_RETROARCH_CORES"):
        core_dir = _resolve(os.environ["MACONDO_RETROARCH_CORES"], ENGINE_ROOT)
    elif _config_value(config, "retroarch_cores"):
        core_dir = _resolve(_config_value(config, "retroarch_cores"), ENGINE_ROOT)
    else:
        core_dir = executable.parent / "cores"

    info_dir = executable.parent / "info"
    if not info_dir.is_dir():
        candidate = core_dir.parent / "info"
        info_dir = candidate if candidate.is_dir() else info_dir
    return executable, core_dir, info_dir


def core_id(path):
    name = Path(path).name
    for suffix in ("_libretro.dll", "_libretro.so", "_libretro.dylib"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return Path(name).stem


def parse_info(path):
    """Parse the subset of a RetroArch .info file used by the catalogue."""
    values = {}
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return values
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] == '"':
            value = value[1:-1]
        values[key.strip().lower()] = value
    return values


def probe_core(path):
    """Best-effort fallback when a core has no .info file."""
    try:
        if os.name == "nt":
            library = ctypes.WinDLL(str(path))
        else:
            library = ctypes.CDLL(str(path))
    except OSError:
        return {}

    class SystemInfo(ctypes.Structure):
        _fields_ = [("library_name", ctypes.c_char_p),
                    ("library_version", ctypes.c_char_p),
                    ("valid_extensions", ctypes.c_char_p),
                    ("need_fullpath", ctypes.c_bool),
                    ("block_extract", ctypes.c_bool)]

    try:
        info = SystemInfo()
        library.retro_get_system_info(ctypes.byref(info))
    except (AttributeError, OSError, ctypes.ArgumentError):
        return {}
    extensions = (info.valid_extensions or b"").decode("utf-8", "replace")
    library_name = (info.library_name or b"").decode("utf-8", "replace")
    return {"library_name": library_name,
            "supported_extensions": extensions,
            "display_name": library_name}


def cores_in(directory):
    if not directory.is_dir():
        return []
    return sorted(path for path in directory.iterdir()
                  if path.is_file() and "_libretro." in path.name)


def build_catalog(retroarch=None, cores=None, probe_missing=False):
    executable, core_dir, info_dir = locate(retroarch, cores)
    installed = []
    for path in cores_in(core_dir):
        ident = core_id(path)
        metadata = parse_info(info_dir / f"{ident}_libretro.info")
        if not metadata and probe_missing:
            metadata = probe_core(path)
        if not metadata:
            metadata = {}
        extensions = [item.strip().lower()
                      for item in metadata.get("supported_extensions", "").split("|")
                      if item.strip()]
        record = {
            "file": path.name,
            "id": ident,
            "name": metadata.get("corename") or metadata.get("library_name") or ident,
            "display": metadata.get("display_name") or metadata.get("library_name") or ident,
            "systemid": metadata.get("systemid", "").strip().lower(),
            "systemname": metadata.get("systemname", "").strip(),
            "extensions": extensions,
        }
        installed.append(record)

    by_id = {record["id"].lower(): record for record in installed}
    ports = {}
    for port, systems in PORT_SYSTEMS.items():
        extension = PORT_EXTENSION.get(port, "")
        port_extensions = tuple(ext for ext in (extension, *PORT_EXTRA_EXTENSIONS.get(port, ())) if ext)
        allowed_ids = {value.lower() for value in systems}
        allowed_ids.update(value.lower() for value in PORT_CORE_OVERRIDES.get(port, ()))
        matches = []
        for record in installed:
            ident = record["id"].lower()
            if ident not in allowed_ids and record["systemid"] not in allowed_ids:
                continue
            if port_extensions and record["extensions"] and not any(ext in record["extensions"] for ext in port_extensions):
                continue
            if not record["extensions"] and ident not in allowed_ids:
                continue
            matches.append(record)

        rank = {value.lower(): index for index, value in enumerate(PREFERRED.get(port, ()))}
        matches.sort(key=lambda record: (rank.get(record["id"].lower(), len(rank)),
                                         record["display"].lower()))
        files = [record["file"] for record in matches]
        default = next((record["file"] for record in matches
                        if record["id"].lower() in rank), files[0] if files else "")
        ports[port] = {
            "label": PORT_LABELS.get(port, port.upper()),
            "default": default,
            "cores": [{key: record[key] for key in ("file", "id", "name", "display")}
                      for record in matches],
        }

    return {
        "schema": SCHEMA,
        "generated": _datetime.datetime.now(_datetime.timezone.utc).isoformat(timespec="seconds"),
        "retroarch": str(executable),
        "cores_dir": str(core_dir),
        "info_dir": str(info_dir),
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
    parser.add_argument("--retroarch", metavar="EXE",
                        help="RetroArch executable; defaults to maco.config/settings.json")
    parser.add_argument("--cores", metavar="DIR",
                        help="cores directory; defaults to <retroarch>/cores")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                        help=f"catalogue path (default: {DEFAULT_OUTPUT})")
    parser.add_argument("--probe-missing", action="store_true",
                        help="load cores without a .info file (slower, can crash a bad core)")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args(argv)

    catalog = build_catalog(args.retroarch, args.cores, args.probe_missing)
    _write_atomic(args.output, json.dumps(catalog, indent=2, ensure_ascii=False) + "\n")

    ports = catalog["ports"]
    supported = sum(1 for entry in ports.values() if entry["cores"])
    cores = {(record["file"]) for entry in ports.values() for record in entry["cores"]}
    print(f"{args.output}: {len(cores)} compatible core(s), "
          f"{supported}/{len(ports)} ports with a core")
    print(f"  RetroArch: {catalog['retroarch']}")
    print(f"  Cores:     {catalog['cores_dir']}")
    if args.verbose:
        for port, entry in ports.items():
            choices = ", ".join(record["file"] for record in entry["cores"]) or "-"
            print(f"  {port:8} {entry['default'] or '-':38} {choices}")
        missing = [port for port, entry in ports.items() if not entry["cores"]]
        if missing:
            print("  No compatible core for: " + ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
