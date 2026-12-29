; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_6502_math.s - Hand-tuned 6502 ASM math overrides for cc65 / ca65.
;
; Targets: NES (MMC3/NROM), C64 (6510), Apple II, Atari 8-bit/5200/7800,
;          BBC Micro, Oric, VIC-20, Plus/4, Commander X16, PC Engine (HuC6280).
;
; ABI: cc65 __fastcall__
;   fx16_t  __fastcall__ fx_mul88_asm(fx16_t a, fx16_t b);
;     entry: A/X = b (lo/hi), stack = a (16-bit signed Q8.8)
;     exit:  A/X = (a * b) >> 8 (16-bit signed Q8.8)
;
;   int16_t __fastcall__ fx_project_z_asm(int16_t val, uint8_t z_idx);
;     entry: A = z_idx, stack = val (16-bit signed)
;     exit:  A/X = (val * fx_inv_z_lut[z_idx]) >> 8

.setcpu "6502"

.export _fx_mul88_asm
.export _fx_project_z_asm
.import popax
.import _fx_inv_z_lut

.segment "ZEROPAGE"
fx_a:    .res 2
fx_b:    .res 2
fx_res:  .res 3     ; 24-bit unsigned accumulator (we only need bits 8..23)
fx_sgn:  .res 1
fx_cnt:  .res 1

.segment "CODE"

; Signed Q8.8 multiply core using ZP fx_a and fx_b -> A/X = (a*b)>>8
fx_mul88_core:
    ; Compute output sign (bit 7 of fx_a+1 ^ fx_b+1)
    lda fx_a+1
    eor fx_b+1
    sta fx_sgn

    ; |fx_a|
    lda fx_a+1
    bpl @a_pos
    sec
    lda #0
    sbc fx_a
    sta fx_a
    lda #0
    sbc fx_a+1
    sta fx_a+1
@a_pos:
    ; |fx_b|
    lda fx_b+1
    bpl @b_pos
    sec
    lda #0
    sbc fx_b
    sta fx_b
    lda #0
    sbc fx_b+1
    sta fx_b+1
@b_pos:
    ; Zero 24-bit accumulator
    lda #0
    sta fx_res
    sta fx_res+1
    sta fx_res+2

    ; Unsigned 16x16 shift-and-add (16 iterations, early-out if fx_a==0)
    ldx #16
@loop:
    lsr fx_a+1
    ror fx_a
    bcc @no_add
    clc
    lda fx_res+1
    adc fx_b
    sta fx_res+1
    lda fx_res+2
    adc fx_b+1
    sta fx_res+2
    jmp @shift_done
@no_add:
    clc
@shift_done:
    ror fx_res+2
    ror fx_res+1
    ror fx_res
    dex
    bne @loop

    ; Product >> 8 sits in fx_res (lo) / fx_res+1 (hi)
    ; Apply sign
    lda fx_sgn
    bpl @done
    sec
    lda #0
    sbc fx_res
    sta fx_res
    lda #0
    sbc fx_res+1
    sta fx_res+1
@done:
    lda fx_res
    ldx fx_res+1
    rts

; fx16_t __fastcall__ fx_mul88_asm(fx16_t a, fx16_t b)
_fx_mul88_asm:
    sta fx_b
    stx fx_b+1
    jsr popax
    sta fx_a
    stx fx_a+1
    jmp fx_mul88_core

; int16_t __fastcall__ fx_project_z_asm(int16_t val, uint8_t z_idx)
_fx_project_z_asm:
    ; A = z_idx (0..255). Look up uint16_t fx_inv_z_lut[z_idx].
    asl a               ; Carry = bit 7 (index >= 128)
    tay
    bcc @lo_half
    lda _fx_inv_z_lut+256,y
    sta fx_b
    lda _fx_inv_z_lut+257,y
    sta fx_b+1
    jmp @have_inv
@lo_half:
    lda _fx_inv_z_lut,y
    sta fx_b
    lda _fx_inv_z_lut+1,y
    sta fx_b+1
@have_inv:
    jsr popax
    sta fx_a
    stx fx_a+1
    jmp fx_mul88_core
