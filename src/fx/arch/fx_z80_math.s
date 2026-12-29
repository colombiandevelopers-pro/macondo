; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_z80_math.s - Hand-tuned Z80 ASM math overrides for SDCC (sdcccall(1)).
;
; Targets: Master System, Game Gear, SG-1000, MSX, ZX Spectrum, CPC,
;          ColecoVision, PC-88.
;
; ABI: SDCC Z80 sdcccall(1)
;   fx16_t  fx_mul88_asm(fx16_t a [HL], fx16_t b [DE]) -> DE
;   int16_t fx_project_z_asm(int16_t val [HL], uint8_t z_idx [stack]) -> DE

    .module fx_z80_math
    .optsdcc -mz80 sdcccall(1)

    .globl  _fx_mul88_asm
    .globl  _fx_project_z_asm
    .globl  _fx_inv_z_lut

    .area   _DATA
_fx_sgn:    .ds 1
_fx_a:      .ds 2
_fx_b:      .ds 2
_fx_res:    .ds 3

    .area   _CODE

; Core signed Q8.8 multiply: HL = a, DE = b -> DE = (a * b) >> 8
fx_mul88_core:
    ; Sign byte
    ld      a, h
    xor     d
    ld      (_fx_sgn), a

    ; |a| in HL
    bit     7, h
    jr      z, 1$
    xor     a
    sub     l
    ld      l, a
    sbc     a, a
    sub     h
    ld      h, a
1$:
    ; |b| in DE
    bit     7, d
    jr      z, 2$
    xor     a
    sub     e
    ld      e, a
    sbc     a, a
    sub     d
    ld      d, a
2$:
    ld      (_fx_a), hl
    ld      (_fx_b), de

    ; 16x16 -> 24 shift-and-add (16 iterations)
    xor     a
    ld      (_fx_res), a
    ld      (_fx_res+1), a
    ld      (_fx_res+2), a
    ld      b, #16
3$:
    ; Shift _fx_a right by 1
    ld      hl, #_fx_a+1
    srl     (hl)
    dec     hl
    rr      (hl)
    jr      nc, 4$
    ; Add _fx_b to _fx_res+1..+2
    ld      hl, (_fx_res+1)
    add     hl, de
    ld      (_fx_res+1), hl
4$:
    ; Shift 24-bit _fx_res right by 1 (carry from add above)
    ld      hl, #_fx_res+2
    rr      (hl)
    dec     hl
    rr      (hl)
    dec     hl
    rr      (hl)
    djnz    3$

    ; Load product >> 8 into DE
    ld      de, (_fx_res)
    ; Apply sign
    ld      a, (_fx_sgn)
    and     #0x80
    ret     z
    xor     a
    sub     e
    ld      e, a
    sbc     a, a
    sub     d
    ld      d, a
    ret

_fx_mul88_asm::
    jp      fx_mul88_core

_fx_project_z_asm::
    ; HL = val, stack (SP+2) = uint8_t z_idx
    push    hl
    ld      hl, #4
    add     hl, sp
    ld      e, (hl)
    ld      d, #0
    sla     e
    rl      d
    ld      hl, #_fx_inv_z_lut
    add     hl, de
    ld      e, (hl)
    inc     hl
    ld      d, (hl)
    pop     hl
    jp      fx_mul88_core
