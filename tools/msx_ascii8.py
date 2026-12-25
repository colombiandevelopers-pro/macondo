# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
"""Pack large MSX/MSX2 const assets into 8 KiB ASCII8 MegaROM banks ($A000-$BFFF).

Only invoked automatically when the unbanked 32 KiB cartridge overflows.
Keeps all executable code in banks 0..2 ($4010-$9FFF) and moves:
  * maco_scroll_data (per-phase chunks so each view_copy uses one bank switch)
  * maco_map_* arrays
  * maco_bg_tiles / maco_bg_colors / maco_sprite_tiles
into 8 KiB banks starting at bank 3, accessed via `*(volatile uint8_t *)0x7800`.
"""
from __future__ import annotations
import re
from pathlib import Path

BANK_SIZE = 8192
WINDOW_BASE = 0xA000
FIRST_ASSET_BANK = 4


def _parse_int_array(text: str, name: str) -> list[int] | None:
    m = re.search(
        rf'static const (?:uint8_t|uint16_t)\s+{re.escape(name)}\[\d+\]\s*=\s*\{{(.*?)\}};',
        text, re.S,
    )
    if not m:
        return None
    return [int(tok.strip(), 0) for tok in m.group(1).split(',') if tok.strip()]


def _parse_scroll_rows(text: str, name: str) -> list[int] | None:
    m = re.search(
        rf'static const uint8_t \*const\s+{re.escape(name)}\[\d+\]\s*=\s*\{{(.*?)\}};',
        text, re.S,
    )
    if not m:
        return None
    offsets = []
    for tok in m.group(1).split(','):
        tok = tok.strip()
        if not tok:
            continue
        om = re.search(r'maco_scroll_data\s*\+\s*(\d+)', tok)
        if not om:
            return None
        offsets.append(int(om.group(1)))
    return offsets


def split_msx_assets_ascii8(assets_text: str) -> tuple[str, bytes, int]:
    """Return (rewritten_assets_header, banked_blob_bytes, total_asset_banks)."""
    banks: list[bytearray] = []

    def alloc(data: bytes) -> tuple[int, int]:
        if len(data) > BANK_SIZE:
            raise ValueError(f'ASCII8 asset chunk of {len(data)} bytes exceeds 8 KiB bank')
        if not banks or len(banks[-1]) + len(data) > BANK_SIZE:
            banks.append(bytearray())
        bank_idx = FIRST_ASSET_BANK + len(banks) - 1
        off = len(banks[-1])
        banks[-1].extend(data)
        return bank_idx, off

    out = assets_text

    # 1. Move maco_map_0..N into ASCII8 banks.
    map_ids = sorted(int(m.group(1)) for m in re.finditer(r'static const uint8_t maco_map_(\d+)\[\d+\]', assets_text))
    map_banks, map_addrs = [], []
    for mid in map_ids:
        vals = _parse_int_array(assets_text, f'maco_map_{mid}')
        if vals is None:
            continue
        b, off = alloc(bytes(vals))
        map_banks.append(b)
        map_addrs.append(WINDOW_BASE + off)
        out = re.sub(
            rf'static const uint8_t maco_map_{mid}\[\d+\]\s*=\s*\{{.*?\}};\s*',
            '', out, count=1, flags=re.S,
        )

    # 2. Move maco_bg_tiles / maco_bg_colors / maco_sprite_tiles into ASCII8 banks.
    gfx_meta = []
    for gname in ('maco_bg_tiles', 'maco_bg_colors', 'maco_sprite_tiles'):
        vals = _parse_int_array(assets_text, gname)
        if vals is None:
            continue
        b, off = alloc(bytes(vals))
        gfx_meta.append((gname, b, WINDOW_BASE + off, len(vals)))
        out = re.sub(
            rf'static const uint8_t {gname}\[\d+\]\s*=\s*\{{.*?\}};\s*',
            '', out, count=1, flags=re.S,
        )

    # 3. Move maco_scroll_data split by phase (8 phases x 22 rows each).
    scroll_data = _parse_int_array(assets_text, 'maco_scroll_data')
    rows0 = _parse_scroll_rows(assets_text, 'maco_scroll_rows_0')
    rows1 = _parse_scroll_rows(assets_text, 'maco_scroll_rows_1')
    phase_banks = [FIRST_ASSET_BANK] * 8
    if scroll_data is not None and rows0 is not None and rows1 is not None:
        raw_scroll = bytes(scroll_data)
        total_rows = len(rows0)
        # Detect row byte width from first two distinct offsets.
        all_offs = sorted(set(rows0) | set(rows1))
        row_width = (all_offs[1] - all_offs[0]) if len(all_offs) > 1 else 80
        phase_len = total_rows // 8
        # Pack each phase compactly (deduplicating rows shared by rows0 and rows1)
        # so every row in a phase lives in a single 8 KiB ASCII8 bank.
        new_rows0 = [0] * total_rows
        new_rows1 = [0] * total_rows
        for p in range(8):
            s = p * phase_len
            e = s + phase_len if p < 7 else total_rows
            unique_offs = []
            seen_off = {}
            for off in rows0[s:e] + rows1[s:e]:
                if off not in seen_off:
                    seen_off[off] = len(unique_offs) * row_width
                    unique_offs.append(off)
            chunk = bytearray()
            for off in unique_offs:
                row = raw_scroll[off:off + row_width]
                if len(row) < row_width:
                    row = row + b'\x00' * (row_width - len(row))
                chunk.extend(row)
            b, base_off = alloc(bytes(chunk))
            phase_banks[p] = b
            for i in range(s, e):
                new_rows0[i] = WINDOW_BASE + base_off + seen_off[rows0[i]]
                new_rows1[i] = WINDOW_BASE + base_off + seen_off[rows1[i]]
        out = re.sub(
            r'static const uint8_t maco_scroll_data\[\d+\]\s*=\s*\{.*?\};\s*',
            '', out, count=1, flags=re.S,
        )
        r0_str = ', '.join(f'(const uint8_t *)0x{v:04X}' for v in new_rows0)
        r1_str = ', '.join(f'(const uint8_t *)0x{v:04X}' for v in new_rows1)
        out = re.sub(
            r'static const uint8_t \*const maco_scroll_rows_0\[\d+\]\s*=\s*\{.*?\};',
            f'static const uint8_t *const maco_scroll_rows_0[{len(new_rows0)}] = {{{r0_str}}};',
            out, count=1, flags=re.S,
        )
        out = re.sub(
            r'static const uint8_t \*const maco_scroll_rows_1\[\d+\]\s*=\s*\{.*?\};',
            f'static const uint8_t *const maco_scroll_rows_1[{len(new_rows1)}] = {{{r1_str}}};',
            out, count=1, flags=re.S,
        )

    # Remove old maco_maps[] pointer table (replaced by bank/addr tables).
    out = re.sub(
        r'static const uint8_t \*const maco_maps\[\d+\]\s*=\s*\{.*?\};\s*',
        '', out, count=1, flags=re.S,
    )

    extras = [
        '#define MACO_MSX_ASCII8 1',
        f'static const uint8_t maco_msx_map_bank[{len(map_banks)}] = {{' + ', '.join(str(x) for x in map_banks) + '};',
        f'static const uint16_t maco_msx_map_addr[{len(map_addrs)}] = {{' + ', '.join(f'0x{x:04X}' for x in map_addrs) + '};',
        'static const uint8_t maco_msx_phase_bank[8] = {' + ', '.join(str(x) for x in phase_banks) + '};',
    ]
    for gname, b, addr, sz in gfx_meta:
        tag = gname.replace('maco_', '').upper()
        extras.append(f'#define MACO_MSX_{tag}_BANK {b}')
        extras.append(f'#define MACO_MSX_{tag}_ADDR 0x{addr:04X}')
        extras.append(f'#define MACO_MSX_{tag}_SIZE {sz}')
        # Dummy symbol not needed; plat_msx.c reads BANK/ADDR/SIZE under MACO_MSX_ASCII8.

    blob = bytearray()
    for bk in banks:
        padded = bk + b'\xFF' * (BANK_SIZE - len(bk))
        blob.extend(padded)
    return out + '\n' + '\n'.join(extras) + '\n', bytes(blob), len(banks)
