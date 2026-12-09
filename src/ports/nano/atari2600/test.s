; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Atari 2600 test kernel: playfield gradient. Used to validate the toolchain.
        .setcpu "6502"
        .include "nano2600.inc"

        .segment "CODE"
start:
        sei
        cld
        ldx     #$FF
        txs
        lda     #0
        sta     VBLANK
        sta     COLUBK
        sta     CTRLPF
        lda     #$0E
        sta     COLUPF
main:
        lda     #2
        sta     VSYNC
        sta     WSYNC
        sta     WSYNC
        sta     WSYNC
        lda     #0
        sta     VSYNC
        ldx     #37
vb_loop:
        sta     WSYNC
        dex
        bne     vb_loop
        lda     #0
        sta     VBLANK
        ldy     #0
row_loop:
        lda     #$FF
        sta     PF0
        lda     #$AA
        sta     PF1
        lda     #$55
        sta     PF2
        ldx     #16
line_loop:
        sta     WSYNC
        dex
        bne     line_loop
        iny
        cpy     #12
        bne     row_loop
        lda     #2
        sta     VBLANK
        ldx     #30
os_loop:
        sta     WSYNC
        dex
        bne     os_loop
        jmp     main

        .segment "VECTORS"
        .word   start, start, start
