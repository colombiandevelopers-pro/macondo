; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Minimal Vectrex cartridge used to validate the Nano toolchain.
; Header per the documented cartridge format, then a rotating triangle.

        org     $0000

        include "vectrex.inc"

        fcb     $67,$20                 ; "g "
        fcc     "GCE 2026"
        fcb     $80
        fdb     music                   ; title music pointer
        fdb     $F850                   ; title height/width
        fdb     $20C8                   ; title y/x
        fcc     "NANO VEC"
        fcb     $80,$00                 ; end of line, end of header

main:
        jsr     Wait_Recal
        lda     #$7F
        sta     <VIA_t1_cnt_lo
        lda     #0
        ldb     #0
        jsr     Moveto_d
        jsr     Intensity_5F
        clr     >Vec_Misc_Count

        lda     #50
        ldb     #0
        jsr     Draw_Line_d
        lda     #-25
        ldb     #43
        jsr     Draw_Line_d
        lda     #-25
        ldb     #-43
        jsr     Draw_Line_d
        bra     main

music:
        fdb     $FEE8
        fdb     $FEB6
        fcb     $00,$80
        fcb     $00,$80
