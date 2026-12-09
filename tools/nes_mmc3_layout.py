# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Experimental MMC3 layout planner; it does not emit or enable a mapper.

The runtime can export NROM or a fixed 64 KiB MMC3 data-only profile. This
module explores broader layouts for resident sections and indivisible code/
resource chunks; production exports do not use its plans. No runtime code,
linker symbols or cross-bank call trampolines are generated here.
"""
from dataclasses import dataclass

BANK_BYTES = 8192
MAX_BANKS = 64  # MMC3 register bits 0..5 select 8 KiB PRG banks.
# $FFC0-$FFFF stays reserved for DMC/vector area, matching the NROM profile.
RESIDENT_BYTES = 2 * BANK_BYTES - 64
NROM_PRG_BYTES = 4 * BANK_BYTES - 64


@dataclass(frozen=True)
class Chunk:
    name: str
    size: int


@dataclass(frozen=True)
class Placement:
    name: str
    bank: int
    offset: int
    size: int
    kind: str


@dataclass(frozen=True)
class Layout:
    format: str
    mapper: int
    prg_bytes: int
    resident_bytes: int
    placements: tuple
    # True only for a plan that would require generated cross-bank call stubs.
    requires_banked_calls: bool


def _pack(chunks, kind, banks, placements):
    """First-fit pack indivisible chunks without crossing an 8 KiB boundary."""
    for chunk in chunks:
        if not chunk.name or chunk.size <= 0 or chunk.size > BANK_BYTES:
            raise ValueError(f'NES MMC3: {kind} chunk {chunk.name!r} must fit in one 8 KiB bank')
        selected = next((i for i, used in enumerate(banks) if used + chunk.size <= BANK_BYTES), None)
        if selected is None:
            selected = len(banks)
            banks.append(0)
        placements.append(Placement(chunk.name, selected, banks[selected], chunk.size, kind))
        banks[selected] += chunk.size


def plan(nrom_prg_bytes, resident_bytes, code_chunks=(), data_chunks=()):
    """Plan an automatic NROM/MMC3 candidate using measured linked sizes.

    ``nrom_prg_bytes`` is the actual linked PRG footprint, not padded ROM size.
    ``resident_bytes`` includes all always-visible code/data except vectors/DMC.
    Code chunks need far-call trampolines; data chunks need bank-aware reads.
    This planner alone cannot establish that either route is executable.
    """
    if nrom_prg_bytes < 0 or resident_bytes < 0:
        raise ValueError('NES: PRG sizes must be nonnegative')
    if nrom_prg_bytes <= NROM_PRG_BYTES:
        return Layout('NROM-256', 0, 32768, nrom_prg_bytes, (), False)
    if resident_bytes > RESIDENT_BYTES:
        raise ValueError(f'NES MMC3: resident code/data needs {resident_bytes} bytes; '
                         f'only {RESIDENT_BYTES} bytes fit before vectors/DMC')

    code_chunks = tuple(code_chunks)
    data_chunks = tuple(data_chunks)
    if not code_chunks and not data_chunks:
        raise ValueError('NES MMC3: no code or data was identified as bankable')
    placements = []
    banks = []
    _pack(code_chunks, 'code', banks, placements)
    code_bank_count = len(banks)
    # Separate code/data banks: mapper registers control these windows independently.
    data_banks = []
    data_placements = []
    _pack(data_chunks, 'data', data_banks, data_placements)
    placements.extend(Placement(p.name, p.bank + code_bank_count, p.offset, p.size, p.kind)
                      for p in data_placements)
    required_banks = max(4, code_bank_count + len(data_banks) + 2)
    prg_banks = 1 << (required_banks - 1).bit_length()
    if prg_banks > MAX_BANKS:
        raise ValueError(f'NES MMC3: requires {required_banks} PRG banks; maximum is {MAX_BANKS}')
    return Layout('MMC3', 4, prg_banks * BANK_BYTES, resident_bytes,
                  tuple(placements), bool(code_bank_count))
