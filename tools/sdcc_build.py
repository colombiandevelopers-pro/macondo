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


_EVENT_LABEL_RE = re.compile(r'^(L\d+):\s*(.*)$')
_EVENT_GOTO_RE = re.compile(r'\bgoto\s+L(\d+)\s*;')
_EVENT_RETURN_RE = re.compile(r'\breturn\s*;')
_EVENT_SIG_RE = re.compile(r'^(?:static\s+)?void\s+(\w+)\s*\(')
_EVENT_REGS_RE = re.compile(r'^(u?int(?:8|16)_t)\s+(r\d+(?:\s*,\s*r\d+)*)\s*;\s*$')
_EVENT_G_DECL_RE = re.compile(r'^uint8_t\s+g\s*=\s*(.*?);\s*$')
_EVENT_ANY_DECL_RE = re.compile(r'^(?:static\s+)?(?:const\s+)?(?:u?int(?:8|16|32)_t|char|short|int|long)\b')
_EVENT_IDENT_RE = re.compile(r'\b(g|r\d+)\b')


def split_large_event_function(body: str, max_lines: int = 96, max_gotos: int = 24,
                               max_labels: int = 16) -> str:
    """Split a huge generated AOT event function into small helpers.

    SDCC's optimizer becomes super-linear on single functions with many
    labels/gotos (``update_formation`` in Nebula Vanguard is 471 lines and
    takes ~3 minutes by itself).  Each helper stays a contiguous sequence of
    basic blocks and returns the encoded next block through a tiny dispatcher;
    runtime semantics, including early returns, are preserved while compile
    time drops from minutes to a few seconds.
    """
    lines = body.splitlines()
    if not lines:
        return body
    open_idx = None
    for idx, line in enumerate(lines):
        if line.rstrip().endswith('{'):
            open_idx = idx
            break
    close_idx = len(lines) - 1
    while close_idx >= 0 and not lines[close_idx].strip():
        close_idx -= 1
    if open_idx is None or close_idx <= open_idx or lines[close_idx].strip() != '}':
        return body
    inner = lines[open_idx + 1:close_idx]
    goto_count = sum(len(_EVENT_GOTO_RE.findall(line)) for line in inner)
    label_count = sum(1 for line in inner if _EVENT_LABEL_RE.match(line.strip()))
    if goto_count < 55 and label_count < 40 and len(inner) < 300:
        return body
    signature = lines[open_idx]
    sig_match = _EVENT_SIG_RE.match(signature.strip())
    if not sig_match:
        return body
    name = sig_match.group(1)
    if not name.isidentifier():
        return body

    # Move the few generated locals (g, r0..rN) to per-event static globals so
    # helpers can share them without passing pointers on every access.
    declarations: list[tuple[str, str]] = []
    g_init: str | None = None
    pos = 0
    while pos < len(inner):
        text = inner[pos].strip()
        if not text or text == '(void)s;':
            pos += 1
            continue
        m_g = _EVENT_G_DECL_RE.match(text)
        if m_g:
            g_init = m_g.group(1)
            declarations.append(('uint8_t', 'g'))
            pos += 1
            continue
        m_regs = _EVENT_REGS_RE.match(text)
        if m_regs:
            ctype = m_regs.group(1)
            for reg in re.findall(r'r\d+', m_regs.group(2)):
                declarations.append((ctype, reg))
            pos += 1
            continue
        break
    remaining = inner[pos:]
    if any(_EVENT_ANY_DECL_RE.match(line.strip()) for line in remaining):
        return body

    # Normalize label-only lines and split accidental "L12: stmt" lines.
    normalized: list[str] = []
    for raw in remaining:
        stripped = raw.strip()
        if not stripped:
            continue
        m_label = _EVENT_LABEL_RE.match(stripped)
        if m_label:
            normalized.append(m_label.group(1) + ':')
            if m_label.group(2).strip():
                normalized.append('    ' + m_label.group(2).strip())
        else:
            normalized.append(raw.rstrip())

    renames = {reg: f'{name}_{reg}' for _t, reg in declarations}
    def rename(match: re.Match) -> str:
        token = match.group(1)
        return renames.get(token, token)
    normalized = [line if _EVENT_LABEL_RE.match(line.strip()) and line.strip().endswith(':')
                  else _EVENT_IDENT_RE.sub(rename, line) for line in normalized]

    # Split into basic-block units at labels; the first unit is the function
    # entry (empty if the body starts directly with a label).
    units: list[dict] = []
    current = {'label': None, 'lines': []}
    for line in normalized:
        m_label = _EVENT_LABEL_RE.match(line.strip())
        if m_label and line.strip().endswith(':'):
            if current['label'] is not None or current['lines']:
                units.append(current)
            current = {'label': m_label.group(1), 'lines': [line.strip()]}
        else:
            current['lines'].append(line)
    if current['label'] is not None or current['lines']:
        units.append(current)
    if not units:
        return body
    all_labels = {unit['label'] for unit in units if unit['label']}
    for unit in units:
        for line in unit['lines']:
            for target in _EVENT_GOTO_RE.findall(line):
                if f'L{target}' not in all_labels:
                    return body

    # Greedily pack contiguous units into helpers with bounded complexity.
    chunks: list[list[dict]] = []
    chunk: list[dict] = []
    chunk_lines = chunk_gotos = chunk_labels = 0
    for unit in units:
        unit_lines = len(unit['lines'])
        unit_gotos = sum(len(_EVENT_GOTO_RE.findall(line)) for line in unit['lines'])
        unit_labels = 1 if unit['label'] else 0
        if chunk and (chunk_lines + unit_lines > max_lines or
                      chunk_gotos + unit_gotos > max_gotos or
                      chunk_labels + unit_labels > max_labels):
            chunks.append(chunk)
            chunk = []
            chunk_lines = chunk_gotos = chunk_labels = 0
        chunk.append(unit)
        chunk_lines += unit_lines
        chunk_gotos += unit_gotos
        chunk_labels += unit_labels
    if chunk:
        chunks.append(chunk)

    # Assign encoded states: high byte = chunk, low byte = entry point.
    state_of: dict[str, tuple[int, int]] = {}
    chunk_states: list[list[tuple[int, dict]]] = []
    for c_idx, chunk in enumerate(chunks):
        entries: list[tuple[int, dict]] = []
        next_idx = 1
        for unit in chunk:
            if unit['label'] is None:
                local_idx = 0
            else:
                local_idx = next_idx
                next_idx += 1
                state_of[unit['label']] = (c_idx, local_idx)
            entries.append((local_idx, unit))
        chunk_states.append(entries)

    def encoded(chunk_idx: int, local_idx: int) -> int:
        return (chunk_idx << 8) | local_idx

    out: list[str] = []
    for ctype, var in declarations:
        out.append(f'static {ctype} {name}_{var};')
    if declarations:
        out.append('')

    for c_idx, entries in enumerate(chunk_states):
        chunk_start = len(out)
        chunk_label_set = {u['label'] for u in chunks[c_idx] if u['label']}
        out.append(f'static uint16_t {name}_part{c_idx}(uint8_t s, uint8_t state) {{')
        out.append('    (void)s;')
        out.append('    switch (state) {')
        for local_idx, unit in entries:
            target = f'maco_entry_{name}' if unit['label'] is None else unit['label']
            out.append(f'        case {local_idx}: goto {target};')
        out.append('        default: return 0xFFFF;')
        out.append('    }')
        for _local_idx, unit in entries:
            if unit['label'] is None:
                out.append(f'maco_entry_{name}:')
            for line in unit['lines']:
                stripped = line.strip()
                if unit['label'] is not None and stripped == unit['label'] + ':':
                    out.append(stripped)
                    continue
                def replace_goto(match: re.Match) -> str:
                    target_label = f'L{match.group(1)}'
                    if target_label in chunk_label_set:
                        return f'goto {target_label};'
                    t_chunk, t_local = state_of[target_label]
                    return f'return 0x{encoded(t_chunk, t_local):04X};'
                text = _EVENT_GOTO_RE.sub(replace_goto, line)
                text = _EVENT_RETURN_RE.sub('return 0xFFFF;', text)
                out.append(text)
        if c_idx + 1 < len(chunk_states):
            first_local = chunk_states[c_idx + 1][0][0]
            last_nonempty = ''
            for candidate in reversed(out[chunk_start:]):
                if candidate.strip() and candidate.strip() != '}':
                    last_nonempty = candidate.strip()
                    break
            terminal = (re.match(r'^return\s+0x[0-9A-F]+;$', last_nonempty) or
                        re.match(r'^goto\s+L\d+;$', last_nonempty) or
                        ('if (' not in last_nonempty and
                         re.search(r'\breturn\s+0x[0-9A-F]+;$', last_nonempty)))
            if not terminal:
                out.append(f'    return 0x{encoded(c_idx + 1, first_local):04X};')
        out.append('}')
        out.append('')

    out.append(signature)
    out.append('    uint16_t state = 0;')
    if g_init is not None:
        out.append(f'    {name}_g = {g_init};')
    out.append('    while (state != 0xFFFF) {')
    out.append('        switch ((uint8_t)(state >> 8)) {')
    for c_idx in range(len(chunk_states)):
        out.append(f'        case {c_idx}: state = {name}_part{c_idx}(s, (uint8_t)state); break;')
    out.append('        default: state = 0xFFFF; break;')
    out.append('        }')
    out.append('    }')
    out.append('}')
    return '\n'.join(out)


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
