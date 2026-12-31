# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Automatic multi-bank ROM builder for SG-1000 (Sega Mapper) and ColecoVision (MegaCart).

Used automatically when an unbanked 32 KiB cartridge overflows.
Bank layouts (16 KiB banks):
  - SG-1000 (Sega Mapper):
      Bank 0 (fixed, $0000-$3FFF): startup, runtime, globals, dispatch stubs
      Bank 1 (switchable at $8000): small assets (maps, tiles, sprites, audio)
      Bank 2 (switchable at $8000): maco_scroll_data slice for level 0 + rows
      Bank 3 (switchable at $8000): maco_scroll_data slice for level 1 + rows
      Banks 4..N (switchable at $8000): generated AOT ev_* bodies
  - ColecoVision (MegaCart):
      Banks 0..N-1 (switchable at $C000, read $FFC0+b):
        Bank 0: small assets
        Bank 1: scroll level 0 slice + rows
        Bank 2: scroll level 1 slice + rows
        Banks 3..N-1: generated AOT ev_* bodies
      Last bank (fixed, $8000-$BFFF): header, startup, runtime, globals, stubs
"""
from __future__ import annotations

import re
from pathlib import Path
from sdcc_build import (compile_batch_parallel, compile_c_cached, sdcc_max_allocs, sdcc_opt_flag)

BANK_SRC_BUDGET = 9000  # Conservative C-source budget per 16 KiB Z80 bank.
MAX_TMS_BANKS = 32      # Up to 512 KiB (32 x 16 KiB banks).

_ARR_RE = re.compile(r'^static\s+const\s+(.+?)\s+([A-Za-z0-9_]+)(\[[^\]]*\])\s*=')
_FUNC_PROTO_RE = re.compile(r'^static\s+void\s+(ev_[A-Za-z0-9_]+)\s*\(uint8_t\s+s\)\s*;')
_FUNC_DEF_RE = re.compile(r'^static\s+void\s+(ev_[A-Za-z0-9_]+)\s*\(uint8_t\s+s\)\s*\{')
_HEX_RE = re.compile(r'\b0[xX][0-9A-Fa-f]+\b|\b\d+\b')
_SCROLL_PTR_RE = re.compile(r'maco_scroll_data\s*\+\s*(\d+)')


def _next_pow2(n: int, minimum: int) -> int:
    v = minimum
    while v < n:
        v *= 2
    return v


def _parse_ihx_banks(ihx_text: str) -> dict[int, dict[int, int]]:
    """Parse Intel HEX with extended linear address records into {bank: {addr: byte}}."""
    banks: dict[int, dict[int, int]] = {}
    upper = 0
    for raw in ihx_text.splitlines():
        line = raw.strip()
        if not line.startswith(':'):
            continue
        length = int(line[1:3], 16)
        addr = int(line[3:7], 16)
        rectype = int(line[7:9], 16)
        data = bytes.fromhex(line[9:9 + length * 2])
        if rectype == 0x04 and length == 2:
            upper = (data[0] << 8) | data[1]
        elif rectype == 0x00:
            bucket = banks.setdefault(upper, {})
            for i, b in enumerate(data):
                bucket[addr + i] = b
        elif rectype == 0x01:
            break
    return banks


def _extract_scroll_slice(scroll_bytes: list[int], row_exprs: str, arr_name: str, sym_name: str) -> tuple[str, str]:
    """Build a compact per-level scroll data array containing only referenced 80-byte rows."""
    offsets = [int(x) for x in _SCROLL_PTR_RE.findall(row_exprs)]
    if not offsets:
        return f'const uint8_t {sym_name}[1] = {{0}};\n', f'const uint8_t *const {arr_name}[1] = {{{sym_name}}};\n'
    # Keep each referenced offset mapped to a tight contiguous block (640-byte chunks).
    unique_blocks: dict[int, int] = {}
    new_bytes: list[int] = []
    # Determine block span: rows in maco_scroll_data are 640-byte strips (8x80).
    remapped: list[int] = []
    for off in offsets:
        base = (off // 640) * 640
        delta = off - base
        if base not in unique_blocks:
            unique_blocks[base] = len(new_bytes)
            chunk = scroll_bytes[base:base + 640]
            if len(chunk) < 640:
                chunk = chunk + [0] * (640 - len(chunk))
            new_bytes.extend(chunk)
        remapped.append(unique_blocks[base] + delta)

    rows_data = []
    for i in range(0, len(new_bytes), 16):
        rows_data.append('    ' + ', '.join(f'0x{b:02x}' for b in new_bytes[i:i + 16]) + ',')
    data_c = f'const uint8_t {sym_name}[{len(new_bytes)}] = {{\n' + '\n'.join(rows_data) + '\n};\n'
    ptr_items = [f'{sym_name} + {off}' for off in remapped]
    ptr_lines = []
    for i in range(0, len(ptr_items), 8):
        ptr_lines.append('    ' + ', '.join(ptr_items[i:i + 8]) + ',')
    rows_c = f'const uint8_t *const {arr_name}[{len(remapped)}] = {{\n' + '\n'.join(ptr_lines) + '\n};\n'
    return data_c, rows_c


def _split_assets(assets_h: Path, out_dir: Path, assets_bank: int, scroll0_bank: int, scroll1_bank: int):
    """Split maco_assets.h into extern header + banked C files for assets & scroll slices."""
    text = assets_h.read_text(encoding='ascii', errors='replace')
    lines = text.splitlines()
    header_lines: list[str] = [
        '#pragma once',
        '#include <stdint.h>',
        '#define MACO_TMS_BANKED 1',
        f'#define MACO_TMS_ASSETS_BANK {assets_bank}',
        f'#define MACO_TMS_SCROLL0_BANK {scroll0_bank}',
        f'#define MACO_TMS_SCROLL1_BANK {scroll1_bank}',
    ]
    asset_lines: list[str] = [
        f'#pragma codeseg CODE_{assets_bank}',
        f'#pragma constseg CODE_{assets_bank}',
        '#include <stdint.h>',
        '',
    ]
    scroll_bytes: list[int] = []
    scroll_rows: dict[str, str] = {}

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        m = _ARR_RE.match(line)
        if m:
            ctype, name, arr = m.group(1), m.group(2), m.group(3)
            block = [line]
            i += 1
            while i < n and not lines[i - 1].rstrip().endswith(';'):
                block.append(lines[i])
                i += 1
            joined = '\n'.join(block)
            if name == 'maco_scroll_data':
                body = joined.split('=', 1)[1]
                scroll_bytes = [int(x, 0) for x in _HEX_RE.findall(body)]
                continue
            if name in ('maco_scroll_rows_0', 'maco_scroll_rows_1'):
                scroll_rows[name] = joined.split('=', 1)[1]
                header_lines.append(f'extern const {ctype} {name}{arr};')
                continue
            header_lines.append(f'extern const {ctype} {name}{arr};')
            asset_lines.append(block[0].replace('static const ', 'const ', 1))
            asset_lines.extend(block[1:])
            continue
        if line.startswith('#pragma once'):
            i += 1
            continue
        header_lines.append(line)
        if line.startswith('#define ') or line.startswith('typedef '):
            asset_lines.append(line)
        i += 1

    (out_dir / 'maco_assets.h').write_text('\n'.join(header_lines) + '\n', encoding='ascii')
    assets_c = out_dir / 'tms_assets.c'
    assets_c.write_text('\n'.join(asset_lines) + '\n', encoding='ascii')

    s0_data, s0_rows = _extract_scroll_slice(
        scroll_bytes, scroll_rows.get('maco_scroll_rows_0', ''), 'maco_scroll_rows_0', 'maco_scroll_data_0')
    s1_data, s1_rows = _extract_scroll_slice(
        scroll_bytes, scroll_rows.get('maco_scroll_rows_1', ''), 'maco_scroll_rows_1', 'maco_scroll_data_1')

    scroll0_c = out_dir / 'tms_scroll0.c'
    scroll0_c.write_text(
        f'#pragma codeseg CODE_{scroll0_bank}\n#pragma constseg CODE_{scroll0_bank}\n#include <stdint.h>\n\n'
        + s0_data + '\n' + s0_rows, encoding='ascii')
    scroll1_c = out_dir / 'tms_scroll1.c'
    scroll1_c.write_text(
        f'#pragma codeseg CODE_{scroll1_bank}\n#pragma constseg CODE_{scroll1_bank}\n#include <stdint.h>\n\n'
        + s1_data + '\n' + s1_rows, encoding='ascii')
    return assets_c, scroll0_c, scroll1_c


def _split_game_c(c_text: str):
    """Split maco_game.c into (preamble, ev_protos, ev_bodies, tail)."""
    lines = c_text.splitlines()
    preamble: list[str] = []
    ev_protos: list[str] = []
    ev_bodies: list[tuple[str, str]] = []
    tail: list[str] = []
    i = 0
    n = len(lines)
    seen_ev = False
    while i < n:
        line = lines[i]
        mp = _FUNC_PROTO_RE.match(line)
        if mp:
            ev_protos.append(mp.group(1))
            i += 1
            continue
        md = _FUNC_DEF_RE.match(line)
        if md:
            seen_ev = True
            name = md.group(1)
            body = [line]
            depth = line.count('{') - line.count('}')
            i += 1
            while i < n and depth > 0:
                cur = lines[i]
                depth += cur.count('{') - cur.count('}')
                body.append(cur)
                i += 1
            ev_bodies.append((name, '\n'.join(body)))
            continue
        if not seen_ev:
            if not line.startswith('#include "maco_rt.h"') and not line.startswith('#include "maco_config.h"'):
                preamble.append(line)
        else:
            tail.append(line)
        i += 1
    return preamble, ev_protos, ev_bodies, tail


def _validate_ram(map_text: str, port: str) -> dict:
    areas = {name: (int(addr, 16), int(size, 16)) for name, addr, size in
             re.findall(r'^(_\w+)\s+([0-9A-F]+)\s+([0-9A-F]+)\s*=', map_text, re.M)}
    ram_start = 0x7000 if port == 'coleco' else 0xC000
    ram_end = ram_start
    for name, (addr, size) in areas.items():
        if not size:
            continue
        if name in ('_DATA', '_INITIALIZED', '_BSS', '_BSEG'):
            if addr < ram_start or addr + size > ram_start + 832:
                raise ValueError(f'{port}: {name} exceeds physical RAM with 192-byte stack reserve')
            ram_end = max(ram_end, addr + size)
    return {'ram_used': ram_end - ram_start, 'stack_reserve': 192}


def build_tms_banked(
    *,
    port: str,
    sdk: Path,
    cc: Path,
    assembler: Path,
    folder: Path,
    native: Path,
    staged: Path,
    run,
    cache_dir: Path,
) -> dict:
    """Build a multi-bank SG-1000 (Sega Mapper) or ColecoVision (MegaCart) ROM."""
    is_coleco = (port == 'coleco')
    mapper = 'megacart' if is_coleco else 'sega-mapper'
    mapper_label = 'MegaCart' if is_coleco else 'Sega Mapper'
    bank_dir = folder / ('megacart' if is_coleco else 'sega_mapper')
    bank_dir.mkdir(parents=True, exist_ok=True)

    # Bank indices for switchable data/code banks.
    assets_bank = 0 if is_coleco else 1
    scroll0_bank = 1 if is_coleco else 2
    scroll1_bank = 2 if is_coleco else 3
    first_ev_bank = 3 if is_coleco else 4

    assets_c, scroll0_c, scroll1_c = _split_assets(
        folder / 'maco_assets.h', bank_dir, assets_bank, scroll0_bank, scroll1_bank)

    preamble, _ev_protos, ev_bodies, tail = _split_game_c(
        (folder / 'maco_game.c').read_text(encoding='ascii', errors='replace'))
    if not ev_bodies:
        raise RuntimeError(f'{port}: banked fallback found no ev_* functions to place in banks')

    # Pack ev_* functions into 16 KiB switchable code banks.
    ev_banks: list[list[tuple[str, str]]] = []
    cur: list[tuple[str, str]] = []
    cur_chars = 0
    for item in ev_bodies:
        if cur and cur_chars + len(item[1]) > BANK_SRC_BUDGET:
            ev_banks.append(cur)
            cur = []
            cur_chars = 0
        cur.append(item)
        cur_chars += len(item[1])
    if cur:
        ev_banks.append(cur)

    # On Coleco MegaCart, fixed bank is the LAST bank (power-of-2, min 8 banks = 128 KiB).
    # On SG-1000 Sega Mapper, fixed bank is bank 0 (power-of-2, min 4 banks = 64 KiB).
    used_switch_end = first_ev_bank + len(ev_banks)
    if is_coleco:
        total_banks = _next_pow2(used_switch_end + 1, 8)
    else:
        total_banks = _next_pow2(used_switch_end, 4)
    if total_banks > MAX_TMS_BANKS:
        raise RuntimeError(f'{port}: {mapper_label} exceeded maximum {MAX_TMS_BANKS} banks ({MAX_TMS_BANKS * 16} KiB)')

    # Shared header for switchable ev_* bank files.
    set_bank_macro = (
        '#define TMS_SET_BANK(b) do { tms_cur_bank = (uint8_t)(b); '
        '(void)(*(volatile uint8_t *)(0xFFC0u + (uint8_t)(b))); } while (0)'
        if is_coleco else
        '#define TMS_SET_BANK(b) do { tms_cur_bank = (uint8_t)(b); '
        '(*(volatile uint8_t *)0xFFFFu) = (uint8_t)(b); } while (0)'
    )
    extern_vars = []
    fixed_preamble = []
    for line in preamble:
        tm = re.match(r'^static\s+const\s+char\s+(maco_text_[A-Za-z0-9_]+)\s*\[\]\s*=', line)
        if tm:
            extern_vars.append(f'extern const char {tm.group(1)}[];')
            fixed_preamble.append(line.replace('static const ', 'const ', 1))
            continue
        fm = re.match(r'^static\s+(int16_t|uint16_t|uint8_t|int8_t)\s+(maco_(?:sin|cos|atan2))\s*\(([^)]*)\)', line)
        if fm:
            extern_vars.append(f'extern {fm.group(1)} {fm.group(2)}({fm.group(3)});')
            fixed_preamble.append(line.replace('static ', '', 1))
            continue
        vm = re.match(r'^(int16_t|uint16_t|uint8_t|int8_t|char)\s+([A-Za-z0-9_]+)(\[[0-9]+\])?\s*(?:=[^;]*)?;', line)
        if vm:
            extern_vars.append(f'extern {vm.group(1)} {vm.group(2)}{vm.group(3) or ""};')
        fixed_preamble.append(line)
    shared_h = bank_dir / 'tms_shared.h'
    stub_protos = [f'void {name}(uint8_t s);' for name, _b in ev_bodies]
    shared_h.write_text(
        '#pragma once\n'
        '#include "maco_rt.h"\n'
        'extern uint8_t tms_cur_bank;\n'
        f'{set_bank_macro}\n'
        + '\n'.join(extern_vars) + '\n'
        + '\n'.join(stub_protos) + '\n',
        encoding='ascii',
    )

    # Emit each ev_* bank file with renamed _impl bodies (no static).
    bank_files: list[Path] = []
    bank_of_fn: dict[str, int] = {}
    for offset, group in enumerate(ev_banks):
        bnum = first_ev_bank + offset
        body_parts = [f'#pragma codeseg CODE_{bnum}', f'#pragma constseg CODE_{bnum}', '#include "tms_shared.h"', '']
        for name, body in group:
            bank_of_fn[name] = bnum
            renamed = re.sub(
                rf'^static\s+void\s+{re.escape(name)}\s*\(uint8_t\s+s\)',
                f'void {name}_impl(uint8_t s)',
                body,
                count=1,
            )
            body_parts.append(renamed)
        bf = bank_dir / f'tms_bank_{bnum}.c'
        bf.write_text('\n\n'.join(body_parts) + '\n', encoding='ascii')
        bank_files.append(bf)

    # Fixed-bank main file: globals + trampoline stubs (original names) + tail (maco_run/dispatch).
    main_parts = [
        '#include "tms_shared.h"',
        '\n'.join(fixed_preamble),
        '',
    ]
    for name, _b in ev_bodies:
        bnum = bank_of_fn[name]
        main_parts.append(f'extern void {name}_impl(uint8_t s);')
        main_parts.append(
            f'void {name}(uint8_t s) {{ uint8_t _p = tms_cur_bank; TMS_SET_BANK({bnum}); {name}_impl(s); TMS_SET_BANK(_p); }}'
        )
    main_parts.append('')
    main_parts.append('\n'.join(tail))
    main_c = bank_dir / 'tms_main.c'
    main_c.write_text('\n'.join(main_parts) + '\n', encoding='ascii')

    # Assemble startup CRT (same crt0 as unbanked).
    crt = bank_dir / 'crt0.rel'
    run([assembler, '-plosgff', crt, native / ('crt_coleco.s' if is_coleco else 'crt_sg1000.s')], bank_dir)

    max_allocs = sdcc_max_allocs()
    opt_flag = sdcc_opt_flag()
    inc_dirs = [bank_dir, folder, native]
    cc_flags = [
        cc, '-mz80', '--std-sdcc99', opt_flag, '--max-allocs-per-node', str(max_allocs),
        '-DMACONDO_LOW_RESOURCE', '-DMACO_TMS_BANKED=1',
        *(('-DMACO_COLECO=1',) if is_coleco else ()),
        '-I' + str(bank_dir), '-I' + str(folder), '-I' + str(native),
    ]
    all_c = [main_c, native / 'maco_core.c', native / 'plat_tms9918.c',
             assets_c, scroll0_c, scroll1_c, *bank_files]
    rel_objs = [bank_dir / f'bobj_{idx}_{src.stem}.rel' for idx, src in enumerate(all_c)]
    compile_batch_parallel([
        (lambda s=src, o=obj: compile_c_cached(run, cc_flags, s, o, bank_dir, inc_dirs, cache_dir))
        for src, obj in zip(all_c, rel_objs)
    ])

    win_addr = 0xC000 if is_coleco else 0x8000
    used_switch_banks = [assets_bank, scroll0_bank, scroll1_bank,
                         *(first_ev_bank + i for i in range(len(ev_banks)))]
    bank_loc_flags = [f'-Wl-b_CODE_{b}=0x{b:02x}{win_addr:04x}' for b in used_switch_banks]
    ihx = bank_dir / 'game.ihx'
    run([cc, '-mz80', '--no-std-crt0',
         '--code-loc', '0x8100' if is_coleco else '0x0100',
         '--data-loc', '0x7000' if is_coleco else '0xC000',
         *bank_loc_flags,
         '-L' + str(sdk / 'lib/z80'),
         '-o', ihx, crt, *rel_objs, 'z80.lib'], bank_dir)

    # Assemble flat ROM image from parsed bank records.
    rom = bytearray([0xFF] * (total_banks * 0x4000))
    parsed = _parse_ihx_banks(ihx.read_text(encoding='ascii', errors='replace'))

    fixed_rom_bank = (total_banks - 1) if is_coleco else 0
    fixed_base = 0x8000 if is_coleco else 0x0000
    fixed_max = 0x4000
    bank_limit = 0x3FC0 if is_coleco else 0x4000  # Avoid Coleco MegaCart $FFC0-$FFFF trigger zone.
    fixed_used = 0
    bank0_switch: dict[int, int] = {}
    for addr, byte in parsed.get(0, {}).items():
        if is_coleco and addr >= win_addr:
            bank0_switch[addr] = byte
            continue
        off = addr - fixed_base
        if off < 0 or off >= fixed_max:
            raise ValueError(f'{port}: fixed bank code/data overflows 16 KiB window at 0x{addr:04X}')
        rom[fixed_rom_bank * 0x4000 + off] = byte
        fixed_used = max(fixed_used, off + 1)

    max_switch_used = 0
    for b in used_switch_banks:
        bdata = bank0_switch if (is_coleco and b == 0) else parsed.get(b, {})
        b_used = 0
        for addr, byte in bdata.items():
            off = addr - win_addr
            if off < 0 or off >= bank_limit:
                raise ValueError(f'{port}: {mapper_label} bank {b} overflows window at 0x{addr:04X} (limit 0x{win_addr + bank_limit:04X})')
            rom[b * 0x4000 + off] = byte
            b_used = max(b_used, off + 1)
        max_switch_used = max(max_switch_used, b_used)

    ram_info = _validate_ram(ihx.with_suffix('.map').read_text(errors='replace'), port)
    staged.write_bytes(bytes(rom))
    warning = (
        f'WARNING [{port}]: ROM exceeds 32 KiB and uses automatic {mapper_label} banking '
        f'({len(rom) // 1024} KiB, {total_banks} banks). '
        f'It may NOT work on original real hardware without a compatible mapper cartridge.'
    )
    print(f'{port}: {mapper_label} banked build (fixed {fixed_used}/16384 B, max switch bank {max_switch_used}/{bank_limit} B, '
          f'{ram_info["ram_used"]}/832 RAM bytes + 192-byte stack reserve)', flush=True)
    print(warning, flush=True)
    return {
        'banked': True,
        'mapper': mapper,
        'bank_count': total_banks,
        'rom_used': fixed_used + sum(len(parsed.get(b, {})) for b in used_switch_banks),
        'fixed_bank_used': fixed_used,
        'hardware_warning': warning,
        **ram_info,
    }
