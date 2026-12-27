# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Automatic banked ROM build fallback for GB/GBC (MBC5+RAM) and SMS/GG (Sega Mapper).

When a GB, GBC, SMS or Game Gear program exceeds its unbanked cartridge
window (32 KiB for GB/GBC, 48 KiB for SMS/GG), this module splits the build
across 16 KiB ROM banks:
- Bank 0 (fixed): resident runtime (`maco_core.c`, `plat_gbdk.c`), globals,
  text literals and dispatch tables.
- Bank 1: `maco_assets.h` data (tiles, sprites, maps, audio), accessed via
  `MACO_GB_ASSETS_BANK=1` bank switching in `plat_gbdk.c`.
- Banks 2..N: generated AOT `ev_*` functions marked `__banked`.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from sdcc_build import (compile_batch_parallel, compile_c_cached, sdcc_max_allocs,
                        sdcc_opt_flag, split_large_event_function)

BANK_SRC_BUDGET = 12000  # ~12 KiB of C source per bank compiles well under 16 KiB SM83.
MAX_MBC5_BANKS = 512     # MBC5 supports up to 8 MiB (512 x 16 KiB banks).

_FUNC_PROTO_RE = re.compile(r'^static\s+void\s+(ev_[A-Za-z0-9_]+)\s*\(uint8_t\s+s\)\s*;')
_FUNC_DEF_RE = re.compile(r'^static\s+void\s+(ev_[A-Za-z0-9_]+)\s*\(uint8_t\s+s\)\s*\{')
_TEXT_DEF_RE = re.compile(r'^static\s+const\s+char\s+(maco_text_[A-Za-z0-9_]+)\s*\[\]\s*=')
_VAR_DEF_RE = re.compile(r'^(int16_t|uint16_t|uint8_t|int8_t|char)\s+([A-Za-z0-9_]+)(\[[0-9]+\])?\s*(?:=[^;]*)?;')
_ASSET_ARR_RE = re.compile(r'^static\s+const\s+(.+?)\s+([A-Za-z0-9_]+)(\[[^\]]*\])\s*=')


def _run(args, cwd):
    print('+ ' + ' '.join(str(a) for a in args), flush=True)
    res = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, errors='replace')
    if res.stdout:
        print(res.stdout, end='')
    if res.stderr:
        print(res.stderr, end='')
    if res.returncode:
        raise RuntimeError(f'GBDK MBC5 build command failed (exit {res.returncode}): {args[0]}')
    return res


def _split_assets_to_bank1(assets_h: Path, mbc_dir: Path) -> tuple[Path, list[Path], int]:
    """Move `maco_assets.h` static const arrays into Bank 1 (`gb_assets.c`).

    When `MACO_GB_COMPACT_MAPS` is active, keep the tiny `maco_meta_*` lookup
    tables resident in Bank 0 and spread `maco_map_*` arrays across MBC5 banks
    starting at bank 2, emitting `level_maps[]` and `maco_gb_map_banks[]` in
    Bank 0 so `plat_gbdk.c` can render up to 100 levels with one bank switch.
    """
    text = assets_h.read_text(encoding='ascii', errors='replace')
    compact_maps = 'MACO_GB_COMPACT_MAPS' in text
    map_list_m = re.search(r'// MACO_GB_MAP_LIST:\s*([0-9,]+)', text)
    map_image_ids = [int(x) for x in map_list_m.group(1).split(',')] if map_list_m else []
    header_lines: list[str] = []
    source_lines: list[str] = ['#pragma bank 1', '#include "maco_rt.h"', '']
    map_defs: list[tuple[str, list[str]]] = []

    lines = text.splitlines()
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = _ASSET_ARR_RE.match(line)
        if m:
            ctype, name, arr = m.group(1), m.group(2), m.group(3)
            if compact_maps and (name.startswith('maco_meta_') or name == 'maco_map_widths'):
                header_lines.append(line)
                i += 1
                while i < n and not lines[i - 1].rstrip().endswith(';'):
                    header_lines.append(lines[i])
                    i += 1
                continue
            if compact_maps and re.match(r'^maco_map_\d+$', name):
                size_m = re.search(r'\[(\d+)\]', arr)
                map_sz = int(size_m.group(1)) if size_m else 600
                body = [line.replace('static const ', 'const ', 1)]
                i += 1
                while i < n and not lines[i - 1].rstrip().endswith(';'):
                    body.append(lines[i])
                    i += 1
                header_lines.append(f'extern const {ctype} {name}{arr};')
                map_defs.append((name, body, map_sz))
                continue
            header_lines.append(f'extern const {ctype} {name}{arr};')
            source_lines.append(line.replace('static const ', 'const ', 1))
            i += 1
            while i < n and not lines[i - 1].rstrip().endswith(';'):
                source_lines.append(lines[i])
                i += 1
            continue
        m_ram = re.match(r'^static\s+(uint8_t|uint16_t|int8_t|int16_t)\s+(\w+)(\[[^\]]*\])\s*;\s*$', line)
        if m_ram:
            ctype, name, arr = m_ram.group(1), m_ram.group(2), m_ram.group(3)
            header_lines.append(f'extern {ctype} {name}{arr};')
            source_lines.append(f'{ctype} {name}{arr};')
            i += 1
            continue
        if line.startswith('static void maco_unpack_rom'):
            header_lines.append('void maco_unpack_rom(void) __banked;')
            source_lines.append('void maco_unpack_rom(void) __banked {')
            depth = line.count('{') - line.count('}')
            i += 1
            while i < n and depth > 0:
                cur = lines[i]
                depth += cur.count('{') - cur.count('}')
                source_lines.append(cur)
                i += 1
            continue
        if line.startswith('#ifndef ') or line.startswith('#define MACO_ASSETS_H') or line.startswith('#endif'):
            header_lines.append(line)
            i += 1
            continue
        header_lines.append(line)
        if line.startswith('#define ') or line.startswith('typedef ') or line.startswith('#include '):
            source_lines.append(line)
        i += 1

    map_files: list[Path] = []
    next_bank = 2
    bank_of: dict[str, int] = {}
    if compact_maps and map_defs:
        cur_bank: list[str] = []
        cur_bytes = 0
        MAPS_PER_BANK_BUDGET = 12000  # bytes per 16 KiB MBC5 bank
        for name, body, map_sz in map_defs:
            if cur_bank and cur_bytes + map_sz > MAPS_PER_BANK_BUDGET:
                mf = mbc_dir / f'gb_maps_{next_bank}.c'
                mf.write_text(f'#pragma bank {next_bank}\n#include <stdint.h>\n\n' + '\n'.join(cur_bank) + '\n',
                              encoding='ascii')
                map_files.append(mf)
                next_bank += 1
                cur_bank = []
                cur_bytes = 0
            bank_of[name] = next_bank
            cur_bank.extend(body)
            cur_bytes += map_sz
        if cur_bank:
            mf = mbc_dir / f'gb_maps_{next_bank}.c'
            mf.write_text(f'#pragma bank {next_bank}\n#include <stdint.h>\n\n' + '\n'.join(cur_bank) + '\n',
                          encoding='ascii')
            map_files.append(mf)
            next_bank += 1
    if compact_maps and (map_defs or map_image_ids):
        ids = map_image_ids if map_image_ids else [int(n.split('_')[-1]) for n, _b, _s in map_defs]
        header_lines.append(
            f'static const uint8_t *const level_maps[{len(ids)}] = {{'
            + ', '.join(f'maco_map_{mid}' for mid in ids) + '};')
        header_lines.append(
            f'static const uint8_t maco_gb_map_banks[{len(ids)}] = {{'
            + ', '.join(str(bank_of.get(f'maco_map_{mid}', 1)) for mid in ids) + '};')

    (mbc_dir / 'maco_assets.h').write_text('\n'.join(header_lines) + '\n', encoding='ascii')
    assets_c = mbc_dir / 'gb_assets.c'
    assets_c.write_text('\n'.join(source_lines) + '\n', encoding='ascii')
    return assets_c, map_files, next_bank


def _split_generated_source(c_text: str):
    """Split native_aot / native_small_console C output into header, funcs, tail."""
    lines = c_text.splitlines()
    globals_lines = []
    extern_lines = []
    ev_protos = []
    ev_bodies = []
    tail_lines = []

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        if _FUNC_DEF_RE.match(line) or line.startswith('void maco_event_') or line.startswith('void maco_init_vars'):
            break
        m_proto = _FUNC_PROTO_RE.match(line)
        if m_proto:
            ev_protos.append(f'void {m_proto.group(1)}(uint8_t s) __banked;')
            i += 1
            continue
        m_text = _TEXT_DEF_RE.match(line)
        if m_text:
            globals_lines.append(line.replace('static const char ', 'const char ', 1))
            extern_lines.append(f'extern const char {m_text.group(1)}[];')
            i += 1
            continue
        m_var = _VAR_DEF_RE.match(line)
        if m_var:
            ctype, name, arr = m_var.group(1), m_var.group(2), m_var.group(3) or ''
            globals_lines.append(line)
            extern_lines.append(f'extern {ctype} {name}{arr};')
            i += 1
            continue
        if line.startswith('#include "maco_rt.h"') or line.startswith('/*'):
            i += 1
            continue
        globals_lines.append(line)
        i += 1

    # The script math LUT helpers are emitted as static functions in the
    # globals section. Banked event functions call them, so give them external
    # linkage in bank 0 and declare them in the shared header.
    math_prototypes = {
        'maco_sin': 'extern int16_t maco_sin(int16_t degrees);',
        'maco_cos': 'extern int16_t maco_cos(int16_t degrees);',
        'maco_atan2': 'extern int16_t maco_atan2(int16_t y, int16_t x);',
    }
    for idx, line in enumerate(globals_lines):
        for fn, proto in math_prototypes.items():
            if line.startswith(f'static int16_t {fn}('):
                globals_lines[idx] = line[len('static '):]
                if proto not in extern_lines:
                    extern_lines.append(proto)

    while i < n:
        line = lines[i]
        m_def = _FUNC_DEF_RE.match(line)
        if not m_def:
            break
        fn_name = m_def.group(1)
        body = [f'void {fn_name}(uint8_t s) __banked {{']
        depth = line.count('{') - line.count('}')
        i += 1
        while i < n and depth > 0:
            cur = lines[i]
            depth += cur.count('{') - cur.count('}')
            body.append(cur)
            i += 1
        ev_bodies.append((fn_name, '\n'.join(body)))

    while i < n:
        tail_lines.append(lines[i])
        i += 1

    return globals_lines, extern_lines, ev_protos, ev_bodies, tail_lines


def build_gb_mbc5(lcc, port: str, c_sources: list[Path], generated_game_c: Path,
                  build_dir: Path, staged_rom: Path, cwd: Path, extra_cflags: list[str]):
    """Compile a GB/GBC (MBC5+RAM) or SMS/GG (Sega Mapper) multi-bank ROM."""
    c_text = generated_game_c.read_text(encoding='ascii', errors='replace')
    globals_lines, extern_lines, ev_protos, ev_bodies, tail_lines = _split_generated_source(c_text)
    ev_bodies = [(name, split_large_event_function(body)) for name, body in ev_bodies]
    if not ev_bodies:
        raise RuntimeError(f'{port.upper()} banked fallback found no ev_* functions to bank')

    mbc_dir = build_dir / ('mbc5' if port in ('gb', 'gbc') else 'duck_banked' if port == 'megaduck' else 'sega_mapper')
    mbc_dir.mkdir(parents=True, exist_ok=True)

    assets_c, map_files, first_ev_bank = _split_assets_to_bank1(build_dir / 'maco_assets.h', mbc_dir)
    sdk_header = '<gb/gb.h>' if port in ('gb', 'gbc', 'megaduck') else '<sms/sms.h>'
    gbdk_arch = {'gb': '-msm83:gb', 'gbc': '-msm83:gb', 'megaduck': '-msm83:duck',
                 'sms': '-mz80:sms', 'gg': '-mz80:gg'}[port]

    shared_h = mbc_dir / 'gb_shared.h'
    shared_h.write_text(
        '#ifndef GB_SHARED_H\n#define GB_SHARED_H\n'
        f'#include "maco_rt.h"\n#include {sdk_header}\n'
        + '\n'.join(extern_lines) + '\n'
        + '\n'.join(ev_protos) + '\n#endif\n',
        encoding='ascii',
    )

    main_c = mbc_dir / 'gb_main.c'
    main_c.write_text(
        '#include "gb_shared.h"\n'
        + '\n'.join(globals_lines) + '\n'
        + '\n'.join(tail_lines) + '\n',
        encoding='ascii',
    )

    # Pack ev_* functions into 16 KiB ROM banks starting at bank 2 (bank 1 holds assets).
    banks: list[list[str]] = []
    cur_bank: list[str] = []
    cur_chars = 0
    for _name, body in ev_bodies:
        if cur_bank and cur_chars + len(body) > BANK_SRC_BUDGET:
            banks.append(cur_bank)
            cur_bank = []
            cur_chars = 0
        cur_bank.append(body)
        cur_chars += len(body)
    if cur_bank:
        banks.append(cur_bank)

    if len(banks) + first_ev_bank > MAX_MBC5_BANKS:
        raise RuntimeError(f'{port.upper()} MBC5 exceeded maximum {MAX_MBC5_BANKS} banks')

    bank_files: list[Path] = []
    for idx, bodies in enumerate(banks, start=first_ev_bank):
        bfile = mbc_dir / f'gb_bank_{idx}.c'
        bfile.write_text(
            f'#pragma bank {idx}\n#include "gb_shared.h"\n\n' + '\n\n'.join(bodies) + '\n',
            encoding='ascii',
        )
        bank_files.append(bfile)

    max_allocs = sdcc_max_allocs()
    opt_flag = sdcc_opt_flag()
    base_flags = [
        str(lcc),
        gbdk_arch,
        f'-Wf{opt_flag}',
        f'-Wf--max-allocs-per-node{max_allocs}',
        '-DMACO_GB_ASSETS_BANK=1',
        *extra_cflags,
        '-I' + str(mbc_dir),
        '-I' + str(build_dir),
    ]

    all_c = [main_c, assets_c, *map_files, *c_sources, *bank_files]
    obj_files = [mbc_dir / f'obj_{idx}_{src.stem}.o' for idx, src in enumerate(all_c)]
    include_dirs = [mbc_dir, build_dir, *(Path(f[2:]) for f in extra_cflags if f.startswith('-I'))]
    cache_dir = cwd / 'build/cache/sdcc'
    compile_batch_parallel([
        (lambda s=src, o=obj: compile_c_cached(_run, base_flags, s, o, cwd, include_dirs, cache_dir))
        for src, obj in zip(all_c, obj_files)
    ])

    if port in ('gb', 'gbc'):
        cart_flags = [
            *(('-Wm-yc',) if port == 'gbc' else ()),
            '-Wm-ynMACONDO',
            '-Wm-yt0x1B',  # MBC5 + RAM + Battery
            '-Wm-ya4',     # 32 KiB Cartridge SRAM (4 banks of 8 KiB)
            '-Wm-yoA',     # Auto ROM bank count (power of 2)
        ]
    elif port == 'megaduck':
        # No cartridge header on the Mega Duck; the bank register is at 0x0001.
        cart_flags = ['-Wm-yoA']
    else:
        cart_flags = ['-Wl-yoA']

    link_flags = [
        str(lcc),
        gbdk_arch,
        *cart_flags,
        '-Wl-m',
        '-Wl-j',
        '-o', str(staged_rom),
        *[str(o) for o in obj_files],
    ]
    _run(link_flags, cwd)
    mapper_name = 'MBC5+RAM' if port in ('gb', 'gbc') else 'Mega Duck banked' if port == 'megaduck' else 'Sega Mapper'
    print(f'{port.upper()}: {mapper_name} banked build (bank 0 + assets bank 1 + {len(map_files)} map bank(s) + {len(banks)} event bank(s), {staged_rom.stat().st_size:,} bytes)',
          flush=True)
    return len(banks) + first_ev_bank
