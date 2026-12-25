# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Shared SDCC/GBDK build acceleration helpers: configurable optimization budget,
parallel per-file compilation, content-hashed object cache, and banking heuristic."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Callable, Iterable, Sequence

_INCLUDE_RE = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.M)
_ARRAY_HEX_RE = re.compile(r'\b0[xX][0-9A-Fa-f]+\b')
_ARRAY_DECL_RE = re.compile(r'\bconst\s+(?:unsigned\s+char|uint8_t|int8_t|char)\s+\w+\s*\[\s*(\d+)\s*\]')


def sdcc_max_allocs(default: int = 3000) -> int:
    """Return `--max-allocs-per-node` budget (override via MACO_SDCC_MAX_ALLOCS)."""
    raw = os.environ.get('MACO_SDCC_MAX_ALLOCS', '').strip()
    if not raw:
        return default
    try:
        value = int(raw)
        return value if value > 0 else default
    except ValueError:
        return default


def sdcc_opt_flag(default: str = '--opt-code-speed') -> str:
    """Return SDCC optimization mode flag (override via MACO_SDCC_OPT=speed|size)."""
    raw = os.environ.get('MACO_SDCC_OPT', '').strip().lower()
    if not raw:
        return default
    if raw == 'speed':
        return '--opt-code-speed'
    if raw == 'size':
        return '--opt-code-size'
    if raw.startswith('--opt-'):
        return raw
    return default


def sdcc_jobs() -> int:
    """Return parallel compile worker count (override via MACO_SDCC_JOBS)."""
    raw = os.environ.get('MACO_SDCC_JOBS', '').strip()
    if raw:
        try:
            value = int(raw)
            if value >= 1:
                return value
        except ValueError:
            pass
    return max(1, min(os.cpu_count() or 1, 8))


def sdcc_cache_enabled() -> bool:
    """Return whether content-hashed SDCC object caching is enabled."""
    raw = os.environ.get('MACO_SDCC_CACHE', '1').strip().lower()
    return raw not in ('0', 'false', 'no', 'off')


def estimate_needs_banking(game_c: Path, assets_h: Path, unbanked_cap: int) -> bool:
    """Fast pre-check to avoid doomed unbanked compiles that later retry banked.

    Returns True when MACO_SDCC_FORCE_BANKED=1, compact maps are enabled, or
    static asset byte data alone leaves too little headroom for code/runtime.
    """
    if os.environ.get('MACO_SDCC_FORCE_BANKED', '').strip().lower() in ('1', 'true', 'yes', 'on'):
        return True
    if not assets_h.is_file():
        return False
    assets_text = assets_h.read_text(encoding='ascii', errors='replace')
    if 'MACO_GB_COMPACT_MAPS' in assets_text:
        return True
    # Estimate ROM bytes from declared const byte arrays; fall back to hex literal count.
    declared_bytes = sum(int(n) for n in _ARRAY_DECL_RE.findall(assets_text))
    hex_count = len(_ARRAY_HEX_RE.findall(assets_text))
    asset_est = max(declared_bytes, hex_count)
    # Reserve ~14 KiB for GBDK/runtime + generated AOT code baseline.
    code_reserve = 14 * 1024
    if game_c.is_file():
        # Rough heuristic: ~0.22 bytes of Z80 code per byte of generated C.
        code_reserve = max(code_reserve, int(game_c.stat().st_size * 0.22) + 8 * 1024)
    return asset_est + code_reserve > unbanked_cap


def _collect_local_headers(src: Path, include_dirs: Sequence[Path]) -> list[Path]:
    """Recursively discover local `#include "..."` headers for cache keying."""
    found: list[Path] = []
    seen: set[Path] = set()
    stack: list[Path] = [src]
    search_bases = [Path(d) for d in include_dirs]
    while stack:
        current = stack.pop()
        if current in seen or not current.is_file():
            continue
        seen.add(current)
        if current != src:
            found.append(current)
        try:
            text = current.read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for inc in _INCLUDE_RE.findall(text):
            candidates = [current.parent / inc, *(base / inc for base in search_bases)]
            for cand in candidates:
                resolved = cand.resolve()
                if resolved.is_file() and resolved not in seen:
                    stack.append(resolved)
                    break
    found.sort()
    return found


def _object_cache_key(compiler_flags: Sequence[str], src: Path, obj_suffix: str,
                      include_dirs: Sequence[Path]) -> str:
    h = hashlib.sha256()
    compiler = Path(str(compiler_flags[0]))
    try:
        st = compiler.stat()
        h.update(f'cc:{compiler.resolve()}:{st.st_size}:{st.st_mtime_ns}\n'.encode('utf-8'))
    except OSError:
        h.update(f'cc:{compiler}\n'.encode('utf-8'))
    h.update(('flags:' + '\0'.join(str(f) for f in compiler_flags) + f'\0ext:{obj_suffix}\n').encode('utf-8'))
    h.update(src.read_bytes())
    for hdr in _collect_local_headers(src, include_dirs):
        h.update(f'\n--hdr:{hdr.name}--\n'.encode('utf-8'))
        h.update(hdr.read_bytes())
    return h.hexdigest()


def compile_c_cached(
    run_fn: Callable,
    compiler_flags: Sequence,
    src: Path,
    obj: Path,
    cwd: Path,
    include_dirs: Sequence[Path],
    cache_dir: Path,
    env=None,
) -> bool:
    """Compile `src` -> `obj`, reusing a content-hashed cached object when possible.

    Returns True on cache hit, False on fresh compile.
    """
    use_cache = sdcc_cache_enabled()
    cached: Path | None = None
    if use_cache:
        cache_dir.mkdir(parents=True, exist_ok=True)
        key = _object_cache_key(compiler_flags, src, obj.suffix, include_dirs)
        cached = cache_dir / f'{key}{obj.suffix}'
        if cached.is_file() and cached.stat().st_size > 0:
            obj.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cached, obj)
            print(f'[sdcc-cache] hit {src.name}', flush=True)
            return True

    obj.parent.mkdir(parents=True, exist_ok=True)
    cmd = [*compiler_flags, '-c', str(src), '-o', str(obj)]
    if env is not None:
        run_fn(cmd, cwd, env)
    else:
        run_fn(cmd, cwd)

    if use_cache and cached is not None and obj.is_file() and obj.stat().st_size > 0:
        try:
            with tempfile.NamedTemporaryFile(dir=cache_dir, prefix='.tmp-', suffix=obj.suffix, delete=False) as tmp:
                tmp_path = Path(tmp.name)
            shutil.copy2(obj, tmp_path)
            os.replace(tmp_path, cached)
        except OSError:
            pass
    return False


def compile_batch_parallel(tasks: Iterable[Callable[[], object]], jobs: int | None = None) -> list:
    """Execute independent compile callables concurrently when more than one exists."""
    task_list = list(tasks)
    if not task_list:
        return []
    workers = jobs if jobs is not None else sdcc_jobs()
    if workers <= 1 or len(task_list) == 1:
        return [t() for t in task_list]
    results = [None] * len(task_list)
    with ThreadPoolExecutor(max_workers=min(workers, len(task_list))) as pool:
        future_map = {pool.submit(t): i for i, t in enumerate(task_list)}
        for fut in as_completed(future_map):
            results[future_map[fut]] = fut.result()
    return results
