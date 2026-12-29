; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_65c816_math.asm - WLA-DX 65c816 assembly routines for SNES.
;
; Uses the SNES S-CPU hardware unsigned 8x8 -> 16 multiplier:
;   $4202 (WRMPYA) - 8-bit multiplicand A
;   $4203 (WRMPYB) - 8-bit multiplicand B (starts 8-cycle multiply)
;   $4216/$4217 (RDMPYL/RDMPYH) - 16-bit product
;
; Implements fast signed Q8.8 multiplication (fx_mul88_asm) using 4 partial
; products on the SNES hardware multiplier (far faster than software loops
; on the 3.58 MHz 65c816).

.include "hdr.asm"

.section ".text_fx_math" superfree

; ---------------------------------------------------------------------------
; fx16_t fx_mul88_asm(fx16_t a, fx16_t b)
; Stack (after jsr long / PVSnesLib 816-tcc cdecl, 16-bit A/X/Y):
;   5,s = a (16-bit signed Q8.8)
;   7,s = b (16-bit signed Q8.8)
; Returns:
;   tcc__r0 = (a * b) >> 8 (16-bit signed Q8.8)
; ---------------------------------------------------------------------------
fx_mul88_asm:
    php
    rep #$30
    lda 5,s         ; load a
    sta.b tcc__r1
    lda 7,s         ; load b
    sta.b tcc__r2

    ; Determine output sign: (a ^ b) & 0x8000
    eor.b tcc__r1
    sta.b tcc__r3   ; bit 15 = sign of product

    ; |a|
    lda.b tcc__r1
    bpl +
    eor #$ffff
    inc a
    sta.b tcc__r1
+
    ; |b|
    lda.b tcc__r2
    bpl +
    eor #$ffff
    inc a
    sta.b tcc__r2
+
    ; Compute (|a| * |b|) >> 8 using 8-bit SNES HW multiplier ($4202/$4203)
    ; a = (ah<<8) + al, b = (bh<<8) + bl
    ; result = ah*bh<<8 + ah*bl + al*bh + (al*bl>>8)
    sep #$20        ; 8-bit accumulator

    ; al * bl >> 8
    lda.b tcc__r1   ; al
    sta $4202
    lda.b tcc__r2   ; bl
    sta $4203
    nop
    nop
    nop
    nop
    lda $4217       ; high byte = (al*bl) >> 8
    sta.b tcc__r0
    stz.b tcc__r0+1

    ; + al * bh
    lda.b tcc__r1   ; al
    sta $4202
    lda.b tcc__r2+1 ; bh
    sta $4203
    nop
    nop
    nop
    nop
    rep #$20
    lda $4216
    clc
    adc.b tcc__r0
    sta.b tcc__r0

    ; + ah * bl
    sep #$20
    lda.b tcc__r1+1 ; ah
    sta $4202
    lda.b tcc__r2   ; bl
    sta $4203
    nop
    nop
    nop
    nop
    rep #$20
    lda $4216
    clc
    adc.b tcc__r0
    sta.b tcc__r0

    ; + (ah * bh) << 8
    sep #$20
    lda.b tcc__r1+1 ; ah
    sta $4202
    lda.b tcc__r2+1 ; bh
    sta $4203
    nop
    nop
    nop
    nop
    lda $4216       ; low byte shifted left 8 -> add to high byte of r0
    clc
    adc.b tcc__r0+1
    sta.b tcc__r0+1

    rep #$20
    ; Apply sign
    lda.b tcc__r3
    bpl +
    lda.b tcc__r0
    eor #$ffff
    inc a
    sta.b tcc__r0
+
    plp
    rtl

; ---------------------------------------------------------------------------
; int16_t fx_project_z_asm(int16_t val, uint8_t z_idx)
; Looks up inv = fx_inv_z_lut[z_idx] (Q8.8) and delegates to fx_mul88_asm.
; ---------------------------------------------------------------------------
fx_project_z_asm:
    php
    rep #$30
    lda 7,s         ; z_idx
    and #$00ff
    asl a           ; * 2 bytes per uint16_t entry
    tax
    lda.l fx_inv_z_lut,x
    pha             ; push b = inv_z
    lda 7,s         ; val (shifted by +2 after pha)
    pha             ; push a = val
    jsl fx_mul88_asm
    pla
    pla
    plp
    rtl

.ends
