; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Fast IPL ROM upload loop for the SPC700 sound driver (see spc/driver.asm).
; void spcIplBytes(u8 *data, u16 length);
; Sends length bytes through the IPL handshake, continuing the transfer
; index kept in the C variable spc_ipl_index.

.include "hdr.asm"

.ACCU 16
.INDEX 16
.16BIT

.SECTION ".spcipl_text" SUPERFREE

spcIplBytes:
    php
    rep #$30
    lda 9,s                 ; length (1 P + 3 return + 4 pointer)
    beq @done
    tax
    lda 5,s                 ; data pointer, low 16 bits
    sta.b tcc__r0
    sep #$20
    lda 7,s                 ; data bank
    sta.b tcc__r0h
    lda.l spc_ipl_index
    sta.b tcc__r1
    ldy #0
@loop:
    lda [tcc__r0],y
    sta.l $2141
    lda.b tcc__r1
    sta.l $2140
@wait:
    cmp.l $2140
    bne @wait
    inc.b tcc__r1
    iny
    dex
    bne @loop
    lda.b tcc__r1
    sta.l spc_ipl_index
@done:
    plp
    rtl

.ENDS
