# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate experimental fixed-bank cc65 uint8-event thunks for MMC3.

The thunks require mmc3_bank.s assembled with MACO_NES_CODE_BANKING=1. The
caller is responsible for matching bank IDs to the linker's physical banks and
for placing this code in a permanently visible region. This helper is not yet
wired to normal game exports.
"""
import re
from dataclasses import dataclass

IDENTIFIER = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')
SEGMENT = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*$')


@dataclass(frozen=True)
class EventThunk:
    name: str
    target: str
    bank: int


def emit_event_thunks(events, segment='GAMECODE'):
    """Return ca65 source for cc65 fastcall void event(uint8_t) wrappers."""
    if not SEGMENT.fullmatch(segment):
        raise ValueError(f'NES MMC3: invalid thunk segment {segment!r}')
    seen = set()
    targets = set()
    lines = ['; Generated fixed-window MMC3 event thunks.', '.setcpu "6502"',
             '.import _maco_mmc3_call_event', '.importzp _maco_mmc3_event_arg']
    for event in events:
        if not IDENTIFIER.fullmatch(event.name) or not IDENTIFIER.fullmatch(event.target):
            raise ValueError('NES MMC3: thunk names must be C identifiers')
        if event.name in seen:
            raise ValueError(f'NES MMC3: duplicate event thunk {event.name}')
        if type(event.bank) is not int or not 0 <= event.bank <= 63:
            raise ValueError(f'NES MMC3: event bank {event.bank!r} is outside 0..63')
        seen.add(event.name)
        targets.add(event.target)
    lines += [f'.import _{name}' for name in sorted(targets)]
    lines += [f'.export _{event.name}' for event in events]
    lines.append(f'.segment "{segment}"')
    for event in events:
        lines += [f'_{event.name}:', '    sta _maco_mmc3_event_arg',
                  f'    lda #{event.bank}', f'    ldx #<_{event.target}',
                  f'    ldy #>_{event.target}', '    jmp _maco_mmc3_call_event']
    return '\n'.join(lines) + '\n'
