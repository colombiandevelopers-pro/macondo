#!/usr/bin/env python3
# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

"""Generate ``src/ports/native/uzebox_video.S``, the Uzebox video/sound kernel.

This is Macondo's own kernel, written from the hardware description (ATmega644
at 28.636 MHz, 8-bit resistor DAC on PORTC, composite sync on PB0, PWM audio on
OC2A, NTSC 1820 cycles x 262 lines). It does not use, copy or derive code from
the official Uzebox kernel.

Video mode (tile mode similar in spirit to the classic "RAM-tile overlay" idea):

  * 28 x 26 tiles of 8x8 pixels (224 x 208), one byte per pixel (BBGGGRRR),
    6 CPU cycles per pixel.
  * ``uze_vram`` (RAM) holds one tile index per cell. Indices below
    ``UZE_NRAM`` select a RAM tile (``uze_ramtiles``, 64 bytes each, used to
    overlay software sprites); higher indices select a flash tile.
  * The 208 active lines are rendered by one TIMER1_COMPA invocation that
    starts on the line before the first active line and follows the timer line
    by line; game code runs in the remaining 54 lines.

Every sync edge is placed with ``WAITT``: a TCNT1 poll (8-cycle loop) followed
by a 0..7 cycle compensation (``JITTER``), so the edges and the first pixel sit
on exact cycles whatever the interrupt latency was.

The pixel renderer is generated here because it is a fully unrolled code tree:
a tile's eight pixels are output from r2..r9 while the next tile's pixels are
loaded into the registers already shown, and the next-but-one tile index is
fetched, multiplied by 64 and compared with ``UZE_NRAM`` in the remaining
cycles. A flash tile needs ``lpm`` (3 cycles), a RAM tile ``ld`` (2 cycles) and
an address adjust, so the code after each per-tile branch is specialised by
the two tile types it touches. ``simulate`` runs the generated code on many
tile-type sequences and checks that every pixel is output exactly 6 cycles
after the previous one, from the right tile and row byte.

Run ``python tools/make_uzebox_kernel.py`` to regenerate the file;
``python tools/make_uzebox_kernel.py --check`` verifies it is up to date.
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / 'src/ports/native/uzebox_video.S'

CYCLES_PER_LINE = 1820
LINES = 262
COLS = 28
ROWS = 26
ACTIVE_LINES = ROWS * 8                 # 208
FIRST_ACTIVE = 38                       # uzem shows lines 30..253; centre the 208 lines
PIXEL_CYCLES = 6
# TCNT1 targets (cycles after the line start) of the sync edges.
T_LO = 20                               # active lines: falling edge
T_SH = 150                              # rising edge of the horizontal sync (uzem line marker)
T_EQA, T_EQB = 85, 85 + 910             # equalising pulses: rising edges, half a line apart
T_BRA, T_BRB = 760, 760 + 910           # broad (vertical sync) pulses: rising edges
WAIT_OUT = 21                           # cycles from a WAITT TCNT sample to the next instruction
SH_TO_PIXEL = 216                       # first pixel 216 cycles after the sync rise (centred in uzem's 1440-cycle window)

R = [f'r{2 + k}' for k in range(8)]     # pixel registers


# ---------------------------------------------------------------------------
# Instruction model (text + cycle cost + semantic tag for the simulator).

def ins(text, cyc, kind='op', **kw):
    item = {'text': text, 'cyc': cyc, 'kind': kind}
    item.update(kw)
    return item


def label(name):
    return {'text': f'{name}:', 'cyc': 0, 'kind': 'label', 'name': name}


def pad(n):
    out = []
    while n >= 2:
        out.append(ins('rjmp .+0', 2))
        n -= 2
    if n:
        out.append(ins('nop', 1))
    return out


def cycles(items):
    return sum(i['cyc'] for i in items)


def fill(items, budget):
    used = cycles(items)
    if used > budget:
        raise AssertionError(f'{used} cycles do not fit a {budget}-cycle gap: {[i["text"] for i in items]}')
    return list(items) + pad(budget - used)


def load(typ, k):
    if typ == 'F':
        return [ins(f'lpm {R[k]}, Z+', 3, 'load', typ='F', k=k)]
    if typ == 'R':
        return [ins(f'ld {R[k]}, Z+', 2, 'load', typ='R', k=k)]
    return []


def out(j, k):
    if 0 <= j < COLS:
        return ins(f'out _SFR_IO_ADDR(PORTC), {R[k]}', 1, 'out', tile=j, k=k)
    return ins('out _SFR_IO_ADDR(PORTC), r22', 1, 'outblack')


ADJ = [ins('add r30, r20', 1, 'adj'), ins('adc r31, r21', 1)]
LDT = ins('ld r16, X+', 2, 'ldt')
MUL = ins('mul r16, r17', 2, 'mul')
MOVWY = ins('movw r28, r0', 1, 'movwy')
ADDY = ins('add r28, r18', 1)
ADCY = ins('adc r29, r19', 1)
CPI = ins('cpi r16, UZE_NRAM', 1, 'cpi')
MOVWZ = ins('movw r30, r28', 1, 'movwz')


def has_addr(j):
    """Block j fetches/dispatches the type of tile j+2."""
    return j + 2 <= COLS - 1


def exists(t):
    return 0 <= t < COLS


def tag(j):
    return f'm{-j}' if j < 0 else str(j)


def rest_label(j, c, d):
    return f'.Lr{tag(j)}{c}{d}'


def entry_r_label(j, c):
    return f'.Le{tag(j)}{c}'


class Gen:
    def __init__(self):
        self.code = []
        self.stub = 0

    def emit(self, items):
        self.code.extend(items)

    def gaps0to4(self, j, c):
        a = has_addr(j)
        return [fill((ADJ if c == 'R' else []) + load(c, 0), 5),
                fill(load(c, 1) + ([LDT] if a else []), 5),
                fill(load(c, 2) + ([MUL] if a else []), 5),
                fill(load(c, 3) + ([MOVWY, ADDY] if a else []), 5),
                fill(load(c, 4) + ([ADCY, CPI] if a else []), 5)]

    def block_body(self, j, c):
        """Slots 0..5 of block j (tile j shown, tile j+1 of type c loaded)."""
        for k, gap in enumerate(self.gaps0to4(j, c)):
            self.emit([out(j, k)] + gap)
        self.emit([out(j, 5)])
        if has_addr(j):
            self.dispatch(j, c)
        else:
            self.static_tail(j, c)

    def dispatch(self, j, c):
        """Gap 5 of block j: branch on the type of tile j+2."""
        self.stub += 1
        stub = f'.Ls{self.stub}'
        self.emit(load(c, 5) + ([ins('nop', 1)] if c == 'R' else []))
        self.emit([ins(f'brsh {stub}', None, 'brsh', target=stub)])
        self.emit([ins('nop', 1), out(j, 6),
                   ins(f'rjmp {entry_r_label(j, c)}', 2, 'rjmp', target=entry_r_label(j, c))])
        self.emit([label(stub), out(j, 6)] + fill(load(c, 6), 3)
                  + [ins(f'rjmp {rest_label(j, c, "F")}', 2, 'rjmp', target=rest_label(j, c, 'F'))])

    def static_tail(self, j, c):
        """No more tile types to fetch: finish block j and the last tile."""
        self.emit(fill(load(c, 5), 5))
        self.emit([out(j, 6)] + fill(load(c, 6), 5))
        self.emit([out(j, 7)] + fill(load(c, 7), 5))
        t = j + 1
        while t < COLS:
            for k in range(8):
                self.emit([out(t, k)] + fill([], 5))
            t += 1
        self.emit([out(COLS, 0), ins('rjmp .Lline_done', 2, 'end')])

    def piece(self, j, c, d):
        """Block j gaps 6..7 (tile j+1, type c) and block j+1 (tile j+2, type d)."""
        if d == 'R':
            self.emit([label(entry_r_label(j, c))] + fill(load(c, 6), 3))
        self.emit([label(rest_label(j, c, d)), out(j, 7)]
                  + fill(load(c, 7) + ([MOVWZ] if exists(j + 2) else []), 5))
        self.block_body(j + 1, d)

    def kernel(self):
        # Head: address and type of tile 0, then block -1 (black) loads tile 0.
        self.emit([label('.Lhead'), LDT, MUL, MOVWY, ADDY, ADCY, MOVWZ, CPI,
                   ins('brsh .Lhf', None, 'brsh', target='.Lhf'),
                   ins('nop', 1), ins('rjmp .Lhr', 2, 'rjmp', target='.Lhr')])
        self.emit([label('.Lhf'), ins('rjmp .+0', 2)])
        self.block_body(-1, 'F')
        self.emit([label('.Lhr')])
        self.block_body(-1, 'R')
        for j in range(-1, COLS - 2):
            if not has_addr(j):
                continue
            for c in 'FR':
                for d in 'FR':
                    self.piece(j, c, d)
        return self.code


# ---------------------------------------------------------------------------
# Simulator: executes the generated code for a row of tile types.

def simulate(code, types):
    labels = {item['name']: n for n, item in enumerate(code) if item['kind'] == 'label'}
    pc = labels['.Lhead']
    time = 0
    x = 0
    t = mt = y = None
    z = None              # [tile, offset, adjusted]
    flag_flash = None
    regs = [None] * 8
    outs = []
    steps = 0
    while True:
        steps += 1
        if steps > 100000:
            raise AssertionError('simulation did not terminate')
        item = code[pc]
        kind = item['kind']
        pc += 1
        if kind == 'label':
            continue
        if kind == 'brsh':
            if flag_flash:
                time += 2
                pc = labels[item['target']]
            else:
                time += 1
            continue
        time += item['cyc']
        if kind == 'rjmp':
            pc = labels[item['target']]
        elif kind == 'end':
            break
        elif kind == 'ldt':
            if x >= len(types):
                raise AssertionError('VRAM read beyond the row')
            t = x
            x += 1
        elif kind == 'mul':
            mt = t
        elif kind == 'movwy':
            y = mt
        elif kind == 'cpi':
            flag_flash = types[t] == 'F'
        elif kind == 'movwz':
            z = [y, 0, False]
        elif kind == 'adj':
            z[2] = True
        elif kind == 'load':
            tile, offset, adjusted = z
            if types[tile] != item['typ'] or adjusted != (item['typ'] == 'R'):
                raise AssertionError(f'tile {tile} ({types[tile]}) read with {item["text"]} adjusted={adjusted}')
            regs[item['k']] = (tile, offset)
            z[1] += 1
        elif kind == 'out':
            outs.append((time, regs[item['k']], (item['tile'], item['k'])))
        elif kind == 'outblack':
            outs.append((time, None, None))
    real = [o for o in outs if o[2] is not None]
    if len(real) != COLS * 8:
        raise AssertionError(f'{len(real)} pixels output')
    first = real[0][0]
    for n, (when, got, want) in enumerate(real):
        if got != want:
            raise AssertionError(f'pixel {n}: register holds {got}, expected {want}')
        if when != first + PIXEL_CYCLES * n:
            raise AssertionError(f'pixel {n} at cycle {when}, expected {first + PIXEL_CYCLES * n}')
    if outs[-1][2] is not None or outs[-1][0] != first + PIXEL_CYCLES * COLS * 8:
        raise AssertionError('missing black pixel after the last tile')
    return first


def verify(code, trials=400):
    sequences = [['F'] * COLS, ['R'] * COLS, ['F', 'R'] * (COLS // 2), ['R', 'F'] * (COLS // 2)]
    rng = random.Random(83)
    sequences += [[rng.choice('FR') for _ in range(COLS)] for _ in range(trials)]
    firsts = {simulate(code, seq) for seq in sequences}
    if len(firsts) != 1:
        raise AssertionError(f'first pixel time depends on the tile types: {firsts}')
    return firsts.pop()


# ---------------------------------------------------------------------------
# Line table: bit 0 = equalising pulse at the line start, bit 1 = broad pulse,
# bits 2-3 = mid-line pulse for COMPB (1 equalising, 2 broad), bit 4 = first
# line after the picture (frame counter), bit 5 = line before the picture
# (enter the active-area renderer after its sync pulse).

def line_table():
    table = []
    for line in range(LINES):
        flags = 0
        if line in (0, 1, 2, 6, 7, 8):
            flags |= 0x01 | (1 << 2)
        elif line in (3, 4, 5):
            flags |= 0x02 | (2 << 2)
        if line == FIRST_ACTIVE + ACTIVE_LINES:
            flags |= 0x10
        if line == FIRST_ACTIVE - 1:
            flags |= 0x20
        table.append(flags)
    return table


HEADER = r'''/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Uzebox video / sound kernel for the Macondo native runtime.
 *
 * GENERATED by tools/make_uzebox_kernel.py -- edit the generator, not this file.
 *
 * Own implementation written from the hardware documentation (ATmega644
 * datasheet, NTSC 525/60 timing, Uzebox hardware description); it does not
 * contain code from the official Uzebox kernel.
 *
 *   PORTC      8-bit video DAC (BBGGGRRR), written once per pixel
 *   PB0        composite sync (an emulator such as uzem counts the writes
 *              that set PB0 as line starts)
 *   OC2A/PD7   audio PWM, one sample per line (15.7 kHz)
 *   Timer1     CTC, TOP 1819: COMPA = line start, COMPB (OCR1B 910) = the
 *              second half-line pulse of the vertical sync lines
 *
 * Picture: 28 x 26 tiles of 8x8 (224 x 208), lines %(first)d..%(last)d of %(lines)d.
 * The C side (plat_uzebox.c) owns the variables declared below as .extern.
 */
#include <avr/io.h>

#ifndef UZE_NRAM
#error UZE_NRAM (number of RAM tiles) must be defined
#endif

#define UZE_COLS %(cols)d
#define UZE_ACTIVE_LINES %(active)d
#define UZE_AFTER_ACTIVE %(after)d
#define UZE_LINES %(lines)d
#define UZE_T_LO %(t_lo)d
#define UZE_T_SH %(t_sh)d
#define UZE_T_PX %(t_px)d
#define UZE_T_EQA %(t_eqa)d
#define UZE_T_EQB %(t_eqb)d
#define UZE_T_BRA %(t_bra)d
#define UZE_T_BRB %(t_brb)d

    .extern uze_vram
    .extern uze_line
    .extern uze_frame
    .extern uze_bflags
    .extern uze_fmask
    .extern uze_tbase
    .extern uze_tdelta
    .extern uze_ph1
    .extern uze_st1
    .extern uze_vol1
    .extern uze_ph2
    .extern uze_st2
    .extern uze_vol2
    .extern uze_overrun

/* Delay 7 - (r & 7) cycles (fixed part: 7 cycles). */
.macro JITTER r, tmp
    sbrs \r, 0
    rjmp .+0
    sbrs \r, 1
    lpm \tmp, Z
    sbrc \r, 2
    rjmp 9f
    lpm \tmp, Z
    rjmp .+0
9:
.endm

/* Busy-wait until TCNT1 >= t, then continue exactly WAIT_OUT cycles after
   the TCNT1 value t (the 8-cycle poll granularity is compensated). */
.macro WAITT t, ra, rb
8:  lds \ra, _SFR_MEM_ADDR(TCNT1L)
    lds \rb, _SFR_MEM_ADDR(TCNT1H)
    subi \ra, lo8(\t)
    sbci \rb, hi8(\t)
    brcs 8b
    cpi \ra, 8
    brlo 7f
    sts uze_overrun, \ra
7:  JITTER \ra, \rb
.endm

/* One audio sample: two square-wave channels (16-bit phase accumulators,
   step = Hz * 65536 / 15734), mixed around 128 into OCR2A.
   Uses r16, r18, r19, r30, r31. */
.macro AUDIO
    lds r30, uze_ph1
    lds r31, uze_ph1+1
    lds r18, uze_st1
    lds r19, uze_st1+1
    add r30, r18
    adc r31, r19
    sts uze_ph1, r30
    sts uze_ph1+1, r31
    lds r16, uze_vol1
    sbrs r31, 7
    neg r16
    lds r30, uze_ph2
    lds r31, uze_ph2+1
    lds r18, uze_st2
    lds r19, uze_st2+1
    add r30, r18
    adc r31, r19
    sts uze_ph2, r30
    sts uze_ph2+1, r31
    lds r18, uze_vol2
    sbrs r31, 7
    neg r18
    add r16, r18
    subi r16, 0x80
    sts _SFR_MEM_ADDR(OCR2A), r16
.endm

    .section .progmem.uze_linetab,"a",@progbits
    .global uze_linetab
uze_linetab:
%(table)s

    .text

/* ---- line start ------------------------------------------------------ */
    .global TIMER1_COMPA_vect
TIMER1_COMPA_vect:
    push r16
    in r16, _SFR_IO_ADDR(SREG)
    push r16
    push r17
    push r18
    push r19
    push r24
    push r25
    push r30
    push r31
    lds r24, uze_line
    lds r25, uze_line+1
    movw r30, r24
    subi r30, lo8(-(uze_linetab))
    sbci r31, hi8(-(uze_linetab))
    lpm r17, Z
    sts uze_bflags, r17
    cbi _SFR_IO_ADDR(PORTB), 0
    sbrc r17, 0
    rjmp .La_eq
    rcall .La_work
    sbrc r17, 1
    rjmp .La_broad
    WAITT UZE_T_SH, r16, r18
    sbi _SFR_IO_ADDR(PORTB), 0
    sbrc r17, 5
    rjmp .La_active
    rjmp .La_exit
.La_broad:
    WAITT UZE_T_BRA, r16, r18
    sbi _SFR_IO_ADDR(PORTB), 0
    rjmp .La_exit
.La_eq:
    WAITT UZE_T_EQA, r16, r18
    sbi _SFR_IO_ADDR(PORTB), 0
    rcall .La_work
.La_exit:
    pop r31
    pop r30
    pop r25
    pop r24
    pop r19
    pop r18
    pop r17
    pop r16
    out _SFR_IO_ADDR(SREG), r16
    pop r16
    reti

/* Per-line housekeeping outside the picture: audio sample, line counter,
   frame counter. In: r24:r25 = line, r17 = line flags. */
.La_work:
    AUDIO
    adiw r24, 1
    cpi r24, lo8(UZE_LINES)
    ldi r16, hi8(UZE_LINES)
    cpc r25, r16
    brne 1f
    clr r24
    clr r25
1:  sts uze_line, r24
    sts uze_line+1, r25
    sbrs r17, 4
    ret
    lds r16, uze_frame
    inc r16
    sts uze_frame, r16
    ret

/* ---- active area: lines FIRST_ACTIVE.. rendered in one invocation ------ */
.La_active:
    push r0
    push r1
    push r2
    push r3
    push r4
    push r5
    push r6
    push r7
    push r8
    push r9
    push r10
    push r11
    push r12
    push r13
    push r14
    push r15
    push r20
    push r21
    push r22
    push r23
    push r26
    push r27
    push r28
    push r29
    clr r22
    lds r11, uze_fmask
    ldi r24, lo8(uze_vram)
    mov r12, r24
    ldi r24, hi8(uze_vram)
    mov r13, r24
    clr r10
    ldi r24, UZE_ACTIVE_LINES
    mov r14, r24
.Lline:
1:  sbis _SFR_IO_ADDR(TIFR1), OCF1A
    rjmp 1b
    ldi r24, (1 << OCF1A)
    out _SFR_IO_ADDR(TIFR1), r24
    WAITT UZE_T_LO, r24, r25
    cbi _SFR_IO_ADDR(PORTB), 0
    AUDIO
    bst r11, 7            ; fade: one bit per line phase, rotated every line
    lsl r11
    bld r11, 0
    WAITT UZE_T_SH, r24, r25
    sbi _SFR_IO_ADDR(PORTB), 0
    brts 2f
    jmp .Lline_done       ; line hidden by the fade: stays black
2:  WAITT UZE_T_PX, r24, r25
    movw r26, r12         ; X = VRAM row
    lds r18, uze_tbase    ; flash tiles: tbase + tile*64 + row*8
    lds r19, uze_tbase+1
    mov r16, r10
    lsl r16
    lsl r16
    lsl r16
    add r18, r16
    adc r19, r22
    lds r20, uze_tdelta   ; RAM tiles: + (ramtiles - tbase)
    lds r21, uze_tdelta+1
    ldi r17, 64
%(kernel)s
.Lline_done:
    inc r10
    ldi r24, 8
    cp r10, r24
    brne 3f
    clr r10
    ldi r24, UZE_COLS
    add r12, r24
    adc r13, r22
3:  dec r14
    breq 4f
    jmp .Lline
4:  ldi r24, lo8(UZE_AFTER_ACTIVE)
    sts uze_line, r24
    ldi r24, hi8(UZE_AFTER_ACTIVE)
    sts uze_line+1, r24
    ldi r24, (1 << OCF1B)  ; drop the COMPB matches seen during the picture
    out _SFR_IO_ADDR(TIFR1), r24
    pop r29
    pop r28
    pop r27
    pop r26
    pop r23
    pop r22
    pop r21
    pop r20
    pop r15
    pop r14
    pop r13
    pop r12
    pop r11
    pop r10
    pop r9
    pop r8
    pop r7
    pop r6
    pop r5
    pop r4
    pop r3
    pop r2
    pop r1
    pop r0
    jmp .La_exit

/* ---- mid-line pulses of the vertical sync lines ------------------------ */
    .global TIMER1_COMPB_vect
TIMER1_COMPB_vect:
    push r24
    in r24, _SFR_IO_ADDR(SREG)
    push r24
    push r25
    lds r24, uze_bflags
    sbrc r24, 3
    rjmp .Lb_broad
    sbrs r24, 2
    rjmp .Lb_exit
    cbi _SFR_IO_ADDR(PORTB), 0
    WAITT UZE_T_EQB, r24, r25
    sbi _SFR_IO_ADDR(PORTB), 0
    rjmp .Lb_exit
.Lb_broad:
    cbi _SFR_IO_ADDR(PORTB), 0
    WAITT UZE_T_BRB, r24, r25
    sbi _SFR_IO_ADDR(PORTB), 0
.Lb_exit:
    pop r25
    pop r24
    out _SFR_IO_ADDR(SREG), r24
    pop r24
    reti
'''

# Cycles from the instruction after WAITT UZE_T_PX to the first ``out`` of the
# kernel head: movw, lds x2, mov, lsl x3, add, adc, lds x2, ldi.
SETUP_CYCLES = 1 + 2 + 2 + 1 + 3 + 1 + 1 + 2 + 2 + 1


def generate():
    code = Gen().kernel()
    first = verify(code)                       # cycles from .Lhead to the first pixel
    t_px = T_SH + SH_TO_PIXEL - SETUP_CYCLES - first
    # SH happens at T_SH + WAIT_OUT (+2 for sbi); the first pixel at
    # T_PX + WAIT_OUT + SETUP + first (+1 for out). Both share WAIT_OUT.
    last_pixel = t_px + WAIT_OUT + SETUP_CYCLES + first + PIXEL_CYCLES * COLS * 8
    if last_pixel + 40 >= CYCLES_PER_LINE:
        raise AssertionError(f'picture ends at cycle {last_pixel}, too close to the next line')
    table = line_table()
    rows = []
    for i in range(0, LINES, 16):
        rows.append('    .byte ' + ', '.join(f'0x{v:02x}' for v in table[i:i + 16]))
    if LINES % 2:
        rows.append('    .byte 0')
    kernel_lines = []
    for item in code:
        if item['kind'] == 'label':
            kernel_lines.append(item['text'])
        else:
            kernel_lines.append('    ' + item['text'])
    text = HEADER % {
        'first': FIRST_ACTIVE, 'last': FIRST_ACTIVE + ACTIVE_LINES - 1, 'lines': LINES,
        'cols': COLS, 'active': ACTIVE_LINES, 'after': FIRST_ACTIVE + ACTIVE_LINES,
        't_lo': T_LO, 't_sh': T_SH, 't_px': t_px, 't_eqa': T_EQA, 't_eqb': T_EQB,
        't_bra': T_BRA, 't_brb': T_BRB,
        'table': '\n'.join(rows), 'kernel': '\n'.join(kernel_lines)}
    stats = {'first_pixel': first, 't_px': t_px, 'last_pixel': last_pixel,
             'instructions': sum(1 for i in code if i['kind'] != 'label')}
    return text, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('--check', action='store_true', help='fail if the committed file is out of date')
    parser.add_argument('--output', type=Path, default=OUTPUT)
    args = parser.parse_args()
    text, stats = generate()
    if args.check:
        current = args.output.read_text(encoding='ascii') if args.output.is_file() else ''
        if current.replace('\r\n', '\n') != text:
            print(f'{args.output} is out of date; run tools/make_uzebox_kernel.py', file=sys.stderr)
            return 1
        print(f'{args.output} is up to date ({stats})')
        return 0
    args.output.write_text(text, encoding='ascii', newline='\n')
    print(f'wrote {args.output}: {stats}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
