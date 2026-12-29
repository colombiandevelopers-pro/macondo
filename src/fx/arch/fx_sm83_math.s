; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_sm83_math.s - Hand-tuned Sharp SM83 (Game Boy / GBC) ASM math overrides.
;
; ABI: GBDK-2020 / SDCC 4.x (-msm83 sdcccall(1))
;   fx16_t  fx_mul88_asm(fx16_t a [DE], fx16_t b [BC]) -> BC
;   int16_t fx_project_z_asm(int16_t val [DE], uint8_t z_idx [A]) -> BC

    .module fx_sm83_math
    .optsdcc -msm83 sdcccall(1)

    .globl  _fx_mul88_asm
    .globl  _fx_project_z_asm
    .globl  _fx_inv_z_lut

    .area   _DATA
fx_s_sgn:   .ds 1
fx_s_a:     .ds 2
fx_s_b:     .ds 2
fx_s_res:   .ds 3
fx_s_cnt:   .ds 1

    .area   _CODE

; Core: DE = a, BC = b -> BC = (a * b) >> 8
fx_sm83_mul88_core:
    ; Sign
    ld      a, d
    xor     b
    ld      (fx_s_sgn), a

    ; |a| -> DE
    bit     7, d
    jr      z, 1$
    xor     a
    sub     e
    ld      e, a
    sbc     a, a
    sub     d
    ld      d, a
1$:
    ; |b| -> BC
    bit     7, b
    jr      z, 2$
    xor     a
    sub     c
    ld      c, a
    sbc     a, a
    sub     b
    ld      b, a
2$:
    ld      a, e
    ld      (fx_s_a), a
    ld      a, d
    ld      (fx_s_a+1), a
    ld      a, c
    ld      (fx_s_b), a
    ld      a, b
    ld      (fx_s_b+1), a

    xor     a
    ld      (fx_s_res), a
    ld      (fx_s_res+1), a
    ld      (fx_s_res+2), a
    ld      a, #16
    ld      (fx_s_cnt), a

3$:
    ; Shift fx_s_a right
    ld      hl, #fx_s_a+1
    srl     (hl)
    dec     hl
    rr      (hl)
    jr      nc, 4$
    ; Add BC (|b|) to fx_s_res+1..+2
    ld      a, (fx_s_res+1)
    add     a, c
    ld      (fx_s_res+1), a
    ld      a, (fx_s_res+2)
    adc     a, b
    ld      (fx_s_res+2), a
    jr      5$
4$:
    or      a                   ; clear carry
5$:
    ; Shift 24-bit fx_s_res right with carry
    ld      hl, #fx_s_res+2
    rr      (hl)
    dec     hl
    rr      (hl)
    dec     hl
    rr      (hl)

    ld      hl, #fx_s_cnt
    dec     (hl)
    jr      nz, 3$

    ; Load (product >> 8) from fx_s_res+0..+1 into BC
    ld      a, (fx_s_res)
    ld      c, a
    ld      a, (fx_s_res+1)
    ld      b, a

    ; Apply sign
    ld      a, (fx_s_sgn)
    and     #0x80
    ret     z
    xor     a
    sub     c
    ld      c, a
    sbc     a, a
    sub     b
    ld      b, a
    ret

_fx_mul88_asm::
    jp      fx_sm83_mul88_core

_fx_project_z_asm::
    ; DE = val, A = z_idx (0..255)
    push    de
    ld      l, a
    ld      h, #0
    add     hl, hl
    ld      de, #_fx_inv_z_lut
    add     hl, de
    ld      a, (hl+)
    ld      c, a
    ld      b, (hl)
    pop     de
    jp      fx_sm83_mul88_core
