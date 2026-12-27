# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Append compressed, content-deduplicated resources to a desktop game exe."""

import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

from native_aot import (ASSET_FONT, ASSET_MUSIC, ASSET_SOUND, ASSET_SPRITE,
                        ASSET_TILE, ASSET_TILED, ASSET_VIDEO, OP_NAMES, parse_pcode)

ASSET_NATIVE_LIBRARY, ASSET_NATIVE_SYMBOL = 7, 8
from pack_rom_resources import find_assets, resolve, tiled_files
from video_to_macondo import (MACOVIDEO_EXTENSION, VIDEO_EXTENSIONS,
                              encode_mvid_from_macovideo,
                              prepare_mpeg1_for_port, read_macovideo)


ARCHIVE_MAGIC = b"MCRES003"
FOOTER_MAGIC = b"MCREND01"


def referenced_asset_keys(program):
    """Conservative P-code reachability for declared desktop resources.

    Dynamic entity graphs preserve every sprite/tile asset. Native plugins also
    preserve everything because external code may refer to resources at runtime.
    """
    assets = {(ident, kind) for ident, kind, _ in program.assets}
    if any(kind in (ASSET_NATIVE_LIBRARY, ASSET_NATIVE_SYMBOL) for _, kind in assets):
        return assets
    used = set()
    graph_is_dynamic = False
    tiled_is_used = False

    for word in program.words:
        name = OP_NAMES.get(word >> 24)
        a, b, c = (word >> 16) & 255, (word >> 8) & 255, word & 255
        if name == 'SET_PROP' and a == 2 or name in ('DRAW_SPRITE', 'DRAW_SPRITE_WORLD'):
            graph_is_dynamic = True
        elif name == 'DRAW_BACKGROUND':
            used.add((a, ASSET_SPRITE))
        elif name == 'SET_TILEMAP':
            used.add((a, ASSET_TILED))
            tiled_is_used = True
        elif name == 'START_SCROLL':
            used.add((b, a))
            tiled_is_used |= a == ASSET_TILED
        elif name in ('LOAD_RESOURCE', 'UNLOAD_RESOURCE'):
            used.add((a, b))
            tiled_is_used |= b == ASSET_TILED
        elif name == 'RESOURCE_READY':
            used.add((c, b))
            tiled_is_used |= b == ASSET_TILED
        elif name == 'PLAY_SOUND':
            used.add((a, ASSET_SOUND))
        elif name == 'PLAY_MUSIC':
            used.add((a, ASSET_MUSIC))
        elif name == 'PLAY_SOUND_HANDLE':
            used.add((b, ASSET_SOUND))
        elif name == 'PLAY_MUSIC_HANDLE':
            used.add((b, ASSET_MUSIC))
        elif name in ('PLAY_VIDEO', 'PAUSE_VIDEO', 'STOP_VIDEO'):
            if a or name != 'STOP_VIDEO':
                used.add((a, ASSET_VIDEO))
        elif name == 'SET_FONT':
            used.add((a, ASSET_FONT))

    if graph_is_dynamic:
        used.update((ident, kind) for ident, kind in assets
                    if kind in (ASSET_SPRITE, ASSET_TILE))
    if tiled_is_used:
        used.update((ident, ASSET_TILE) for ident, kind in assets if kind == ASSET_TILE)
    return used


def desktop_program(source, port):
    """Compile an intermediate file for the conservative resource scan."""
    root = Path(__file__).resolve().parent.parent
    compiler = root / ('macoc.exe' if os.name == 'nt' else 'macoc')
    if not compiler.is_file():
        raise ValueError(f'Build macoc before scanning resources: {compiler}')
    (root / 'build').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='maco-resource-scan-', dir=root / 'build') as temporary:
        pcode = Path(temporary) / 'game.pcode'
        result = subprocess.run([str(compiler), '--port', port, str(Path(source).resolve()), str(pcode)],
                                cwd=root, capture_output=True, text=True, errors='replace')
        if result.returncode:
            raise ValueError(result.stderr.strip() or 'Desktop resource analysis failed')
        return parse_pcode(pcode.read_bytes())


def archive_entries(source, port=None):
    entries = []
    seen = set()
    root = Path.cwd().resolve()
    port = port or os.environ.get('MACO_TARGET_PORT') or (
        'windows' if os.name == 'nt' else 'macos' if sys.platform == 'darwin' else 'linux')
    program = desktop_program(source, port)
    used_assets = referenced_asset_keys(program)
    kind_ids = {'sprite': ASSET_SPRITE, 'sound': ASSET_SOUND, 'tile': ASSET_TILE,
                'tiled': ASSET_TILED, 'font': ASSET_FONT, 'music': ASSET_MUSIC,
                'video': ASSET_VIDEO}

    for kind, asset_id, declared_path in find_assets(source, port):
        asset_type = kind_ids.get(kind)
        if asset_type is not None and (asset_id, asset_type) not in used_assets:
            continue
        resource = resolve(source, declared_path).resolve()
        if kind == 'video' or (kind == 'sprite' and resource.suffix.lower() in (VIDEO_EXTENSIONS | {MACOVIDEO_EXTENSION})):
            suffix = resource.suffix.lower()
            if suffix == '.mvid':
                data = resource.read_bytes()
            elif suffix == MACOVIDEO_EXTENSION:
                intermediate = read_macovideo(resource)
                data, _meta = encode_mvid_from_macovideo(intermediate, port)
            else:
                # Preserve source resolution up to the desktop cap (1080p);
                # compatible MPEG-PS streams are passed straight through.
                data, _meta = prepare_mpeg1_for_port(resource, port)
            key = (declared_path, declared_path)
            if key not in seen:
                seen.add(key)
                entries.append((declared_path, declared_path, data))
            continue
        files = tiled_files(resource) if kind == "tiled" else [resource]
        for index, path in enumerate(files):
            path = path.resolve()
            if not path.is_file():
                raise FileNotFoundError(f"resource not found: {path}")
            try:
                bundle_path = path.relative_to(root).as_posix()
            except ValueError:
                # External resources are still packaged without preserving an
                # absolute path in the archive or executable.
                digest = hashlib.sha256(str(path).encode("utf-8")).hexdigest()[:16]
                bundle_path = (Path("__external__") / digest / path.name).as_posix()
            source_key = declared_path if index == 0 else ""
            key = (source_key, bundle_path)
            if key in seen:
                continue
            seen.add(key)
            entries.append((source_key, bundle_path, path.read_bytes()))
    return entries


def build_archive(entries, version='v3'):
    """Build a resource archive for MCRES002 runtimes or the optimized MCRES003 format."""
    if version not in ('v2', 'v3'):
        raise ValueError(f'unsupported desktop resource archive version: {version}')
    archive_magic = b'MCRES002' if version == 'v2' else ARCHIVE_MAGIC
    archive = bytearray(archive_magic + struct.pack('<I', len(entries)))
    payloads = {}
    original_bytes = 0
    stored_bytes = 0

    for source_key, bundle_path, data in entries:
        source_bytes = source_key.encode('utf-8')
        bundle_bytes = bundle_path.encode('utf-8')
        if len(source_bytes) > 32768 or len(bundle_bytes) > 32768:
            raise ValueError('resource path is too long')

        compressor = zlib.compressobj(level=9, method=zlib.DEFLATED, wbits=-15)
        compressed_data = compressor.compress(data) + compressor.flush()
        if version == 'v2':
            archive += struct.pack('<HHQQ', len(source_bytes), len(bundle_bytes),
                                   len(compressed_data), len(data))
            archive += source_bytes + bundle_bytes + compressed_data
            stored_bytes += len(compressed_data)
        else:
            compressed = len(compressed_data) < len(data)
            stored = compressed_data if compressed else data
            digest = hashlib.sha256(data).digest()
            shared = payloads.get(digest)
            if shared is not None and shared[4] == data:
                payload_offset, stored_size, original_size, shared_compressed, _ = shared
                flags = (1 if shared_compressed else 0) | 2
            else:
                payload_offset = len(archive) + 32 + len(source_bytes) + len(bundle_bytes)
                stored_size = len(stored)
                original_size = len(data)
                flags = 1 if compressed else 0

            archive += struct.pack('<HHIQQQ', len(source_bytes), len(bundle_bytes), flags,
                                   payload_offset, stored_size, original_size)
            archive += source_bytes + bundle_bytes
            if not (flags & 2):
                archive += stored
                payloads[digest] = (payload_offset, stored_size, original_size, compressed, data)
                stored_bytes += stored_size
        original_bytes += len(data)

    return bytes(archive), original_bytes, stored_bytes


def main():
    if len(sys.argv) not in (3, 4, 5):
        raise SystemExit("usage: embed_desktop_resources.py game.maco executable.exe [port] [v2|v3]")
    source = sys.argv[1]
    executable = Path(sys.argv[2])
    port = sys.argv[3] if len(sys.argv) >= 4 else None
    version = sys.argv[4] if len(sys.argv) == 5 else 'v3'
    entries = archive_entries(source, port)
    archive, original_bytes, stored_bytes = build_archive(entries, version)

    for attempt in range(10):
        try:
            with executable.open("ab") as output:
                output.write(archive)
                output.write(struct.pack("<Q", len(archive)))
                output.write(FOOTER_MAGIC)
            break
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.25)
    print(f"Embedded {len(entries)} desktop resources in {executable} (MCRES00{2 if version == 'v2' else 3}): "
          f"{stored_bytes:,} stored / {original_bytes:,} original bytes")


if __name__ == "__main__":
    main()
