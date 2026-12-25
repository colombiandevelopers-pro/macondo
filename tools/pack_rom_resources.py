# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ASSET_TYPES = {"sprite": 1, "sound": 2, "tile": 3, "tiled": 4, "video": 9}


def find_assets(game_file, port=None):
    """Scan the *same preprocessed source* used by macoc, including target #if.

    Do not independently reimplement conditional selection in packagers: both
    branches must never be packaged (or an inactive include opened).
    """
    root = Path(__file__).resolve().parent.parent
    compiler = root / ('macoc.exe' if os.name == 'nt' else 'macoc')
    if not compiler.is_file():
        raise ValueError(f'Build macoc before scanning resources: {compiler}')
    target = port or os.environ.get('MACO_TARGET_PORT') or ('windows' if os.name == 'nt' else 'macos' if sys.platform == 'darwin' else 'linux')
    (root / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-assets-', dir=root / 'build') as temporary:
        preprocessed = Path(temporary) / 'source.maco'
        result = subprocess.run([str(compiler), '--preprocess', '--port', target, str(Path(game_file).resolve()), str(preprocessed)],
                                capture_output=True, text=True, errors='replace')
        if result.returncode:
            raise ValueError(result.stderr.strip() or 'Resource preprocessing failed')
        text = preprocessed.read_text(encoding='utf-8-sig')
    pattern = re.compile(r'^\s*ASSET\s+(\w+)\s+(0[xX][0-9a-fA-F]+|\d+)\s+"([^"]+)"', re.M)
    return [(kind.lower(), int(ident, 0), path) for kind, ident, path in pattern.findall(text)]


def resolve(base, rel):
    rel_path = Path(rel)
    if rel_path.is_absolute(): return rel_path
    base_path = Path(base)
    base_dir = base_path if base_path.is_dir() else base_path.parent
    candidates = [base_dir / rel, Path.cwd() / rel, Path.cwd() / "examples" / rel]
    for candidate in candidates:
        if candidate.exists(): return candidate
    return candidates[0]


def tiled_files(map_path):
    files = [map_path]
    try: doc = json.loads(map_path.read_text(encoding="utf-8"))
    except Exception: return files
    for tileset in doc.get("tilesets", []):
        external = tileset.get("source")
        if external:
            ts_path = resolve(map_path.parent, external)
            files.append(ts_path)
            try:
                ts = json.loads(ts_path.read_text(encoding="utf-8"))
                image = ts.get("image")
                if image: files.append(resolve(ts_path.parent, image))
            except Exception: pass
        else:
            image = tileset.get("image")
            if image: files.append(resolve(map_path.parent, image))
    return list(dict.fromkeys(files))


def main():
    if len(sys.argv) != 4:
        raise SystemExit("usage: pack_rom_resources.py game.maco output_directory port")
    game_file = sys.argv[1]; out_dir = Path(sys.argv[2]); port = sys.argv[3]
    out_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    c_lines = ["#pragma once", "#ifdef SGDK_GCC", "#include <types.h>", "#else", "#include <stdint.h>", "#endif", "", "typedef struct {", "    uint16_t id;", "    uint8_t type;", "    uint32_t size;", "    const uint8_t *data;", "} MacondoRomAsset;", ""]
    for kind, asset_id, rel in find_assets(game_file, port):
        if kind not in ASSET_TYPES: continue
        base = resolve(game_file, rel)
        resources = tiled_files(base) if kind == "tiled" else [base]
        for resource_index, path in enumerate(resources):
            if not path.exists():
                print(f"warning: resource not found: {path}"); continue
            data = path.read_bytes(); unique_id = asset_id + resource_index
            name = f"macondo_asset_{unique_id}_{kind}_{resource_index}"
            c_lines.append(f"static const uint8_t {name}[{len(data)}] = {{")
            for i in range(0, len(data), 12):
                c_lines.append("    " + " ".join(f"0x{b:02X}," for b in data[i:i+12]))
            c_lines += ["};", ""]
            entries.append((unique_id, ASSET_TYPES[kind], len(data), name, str(path.as_posix())))
    c_lines.append(f"static const MacondoRomAsset macondo_rom_assets[{len(entries)}] = {{")
    for asset_id, type_id, size, name, _ in entries:
        c_lines.append(f"    {{{asset_id}, {type_id}, {size}, {name}}},")
    c_lines.append("};")
    c_lines += ["", f"#define MACONDO_ROM_ASSET_COUNT {len(entries)}", f"#define MACONDO_ROM_PORT \"{port}\"", ""]
    (out_dir / "game_rom_resources.h").write_text("\n".join(c_lines), encoding="utf-8")
    manifest = {"port": port, "assets": [{"id": a, "type": t, "size": s, "name": n, "path": p} for a, t, s, n, p in entries]}
    (out_dir / "game_rom_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Packed {len(entries)} resources into {out_dir}/game_rom_resources.h")

if __name__ == "__main__": main()
