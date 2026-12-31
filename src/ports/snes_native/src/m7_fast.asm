; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Fast 65816 Mode 7 HDMA channel builder (~7 ms for all 4 channels x 140 lines).
; Reads globals defined in platform.c:
;   u16 m7f_dst;     (WRAM offset of channel table in bank $7E, +4 = first entry)
;   u8  m7f_mag;     (|sin/2| or |cos/2|, 0..128)
;   u8  m7f_neg;     (0 = positive, 1 = negate output)
;   u8  m7f_use_tb;  (0 = m7_ta_lo/hi, 1 = m7_tb_lo/hi)
;   u8  m7_ta_lo[140], m7_ta_hi[140], m7_tb_lo[140], m7_tb_hi[140] (bank $7E)
;
; void m7_fill_chan_asm(void);

.include "hdr.asm"

.ACCU 16
.INDEX 16
.16BIT

.SECTION ".m7fast_text" SUPERFREE

m7_fill_chan_asm:
    php
    phb
    sep #$20
    rep #$10
    ; Set data bank to $7E for fast absolute WRAM reads/writes.
    lda #$7E
    pha
    plb

    ; Load WRMPYA ($4202) = m7f_mag once for all 140 scanlines.
    lda.w m7f_mag
    sta.l $004202

    ; Y = destination pointer (bank $7E, m7f_dst + 4)
    rep #$20
    lda.w m7f_dst
    clc
    adc #4
    tay
    sep #$20

    ; Choose table A (m7_ta_*) or B (m7_tb_*), and positive vs negated loop.
    lda.w m7f_use_tb
    bne @use_tb
    lda.w m7f_neg
    bne @ta_neg
    jmp @ta_pos
@ta_neg:
    jmp @ta_neg_loop
@use_tb:
    lda.w m7f_neg
    bne @tb_neg
    jmp @tb_pos
@tb_neg:
    jmp @tb_neg_loop

; ---- Table A, positive ----
@ta_pos:
    ldx #0
@ta_pos_0:
    lda.w m7_ta_lo,x
    sta.l $004203
    lda.w m7_ta_hi,x            ; 4c + 2c wait while HW mul computes
    beq @ta_pos_0_lo
    sta.b tcc__r0
    lda.l $004217               ; RDMPYH = (lo * mag) >> 8
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    sta.w $0000,y
    sep #$20
    bra @ta_pos_0_next
@ta_pos_0_lo:
    nop
    lda.l $004217
    sta.w $0000,y
    lda #0
    sta.w $0001,y
@ta_pos_0_next:
    iny
    iny
    inx
    cpx #127
    bne @ta_pos_0
    iny                         ; skip 0x8D repeat header at offset 258
@ta_pos_1:
    lda.w m7_ta_lo,x
    sta.l $004203
    lda.w m7_ta_hi,x
    beq @ta_pos_1_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    sta.w $0000,y
    sep #$20
    bra @ta_pos_1_next
@ta_pos_1_lo:
    nop
    lda.l $004217
    sta.w $0000,y
    lda #0
    sta.w $0001,y
@ta_pos_1_next:
    iny
    iny
    inx
    cpx #140
    bne @ta_pos_1
    plb
    plp
    rtl

; ---- Table A, negative ----
@ta_neg_loop:
    ldx #0
@ta_neg_0:
    lda.w m7_ta_lo,x
    sta.l $004203
    lda.w m7_ta_hi,x
    beq @ta_neg_0_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
    bra @ta_neg_0_next
@ta_neg_0_lo:
    nop
    lda.l $004217
    sta.b tcc__r1
    stz.b tcc__r1+1
    rep #$20
    lda.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
@ta_neg_0_next:
    iny
    iny
    inx
    cpx #127
    bne @ta_neg_0
    iny
@ta_neg_1:
    lda.w m7_ta_lo,x
    sta.l $004203
    lda.w m7_ta_hi,x
    beq @ta_neg_1_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
    bra @ta_neg_1_next
@ta_neg_1_lo:
    nop
    lda.l $004217
    sta.b tcc__r1
    stz.b tcc__r1+1
    rep #$20
    lda.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
@ta_neg_1_next:
    iny
    iny
    inx
    cpx #140
    bne @ta_neg_1
    plb
    plp
    rtl

; ---- Table B, positive ----
@tb_pos:
    ldx #0
@tb_pos_0:
    lda.w m7_tb_lo,x
    sta.l $004203
    lda.w m7_tb_hi,x
    beq @tb_pos_0_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    sta.w $0000,y
    sep #$20
    bra @tb_pos_0_next
@tb_pos_0_lo:
    nop
    lda.l $004217
    sta.w $0000,y
    lda #0
    sta.w $0001,y
@tb_pos_0_next:
    iny
    iny
    inx
    cpx #127
    bne @tb_pos_0
    iny
@tb_pos_1:
    lda.w m7_tb_lo,x
    sta.l $004203
    lda.w m7_tb_hi,x
    beq @tb_pos_1_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    sta.w $0000,y
    sep #$20
    bra @tb_pos_1_next
@tb_pos_1_lo:
    nop
    lda.l $004217
    sta.w $0000,y
    lda #0
    sta.w $0001,y
@tb_pos_1_next:
    iny
    iny
    inx
    cpx #140
    bne @tb_pos_1
    plb
    plp
    rtl

; ---- Table B, negative ----
@tb_neg_loop:
    ldx #0
@tb_neg_0:
    lda.w m7_tb_lo,x
    sta.l $004203
    lda.w m7_tb_hi,x
    beq @tb_neg_0_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
    bra @tb_neg_0_next
@tb_neg_0_lo:
    nop
    lda.l $004217
    sta.b tcc__r1
    stz.b tcc__r1+1
    rep #$20
    lda.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
@tb_neg_0_next:
    iny
    iny
    inx
    cpx #127
    bne @tb_neg_0
    iny
@tb_neg_1:
    lda.w m7_tb_lo,x
    sta.l $004203
    lda.w m7_tb_hi,x
    beq @tb_neg_1_lo
    sta.b tcc__r0
    lda.l $004217
    sta.b tcc__r1
    lda.b tcc__r0
    sta.l $004203
    stz.b tcc__r1+1
    nop
    rep #$20
    lda.l $004216
    clc
    adc.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
    bra @tb_neg_1_next
@tb_neg_1_lo:
    nop
    lda.l $004217
    sta.b tcc__r1
    stz.b tcc__r1+1
    rep #$20
    lda.b tcc__r1
    eor #$FFFF
    inc a
    sta.w $0000,y
    sep #$20
@tb_neg_1_next:
    iny
    iny
    inx
    cpx #140
    bne @tb_neg_1
    plb
    plp
    rtl

.ENDS
