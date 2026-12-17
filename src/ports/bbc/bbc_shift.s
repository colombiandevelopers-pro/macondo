; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
; Shift the BBC Mode 5 playfield one 8-pixel tile column left or right.
; Row 0 is left untouched so the HUD strip stays fixed. Each row occupies
; 320 bytes (20 cells of 16 bytes); only 19 cells (304 bytes) move.

.importzp ptr1, ptr2
.import _bbc_shift_left
.export _bbc_shift_frame

.segment "CODE"

_bbc_shift_frame:
    lda _bbc_shift_left
    bne @left

    ; right shift: memmove(base+16, base, 304) for rows 1..23
    ldx #23
    lda #$40
    sta ptr1
    lda #$5A
    sta ptr1+1
    lda #$50
    sta ptr2
    lda #$5A
    sta ptr2+1
@rr_row:
    ldy #47
@rr_hi:
    lda (ptr1),y
    sta (ptr2),y
    dey
    bpl @rr_hi
    dec ptr1+1
    dec ptr2+1
    ldy #255
@rr_lo:
    lda (ptr1),y
    sta (ptr2),y
    dey
    bpl @rr_lo
    ; advance both pointers by 320 bytes (0x140)
    lda ptr1
    clc
    adc #$40
    sta ptr1
    lda ptr1+1
    adc #$01
    sta ptr1+1
    lda ptr2
    clc
    adc #$40
    sta ptr2
    lda ptr2+1
    adc #$01
    sta ptr2+1
    dex
    bne @rr_row
    rts

@left:
    ; left shift: memmove(base, base+16, 304) for rows 1..23
    ldx #23
    lda #$50
    sta ptr1
    lda #$59
    sta ptr1+1
    lda #$40
    sta ptr2
    lda #$59
    sta ptr2+1
@lr_row:
    ldy #0
@lr_lo:
    lda (ptr1),y
    sta (ptr2),y
    iny
    bne @lr_lo
    inc ptr1+1
    inc ptr2+1
    ldy #0
@lr_hi:
    lda (ptr1),y
    sta (ptr2),y
    iny
    cpy #48
    bne @lr_hi
    ; advance both pointers by 64 bytes (0x40)
    lda ptr1
    clc
    adc #$40
    sta ptr1
    lda ptr1+1
    adc #$00
    sta ptr1+1
    lda ptr2
    clc
    adc #$40
    sta ptr2
    lda ptr2+1
    adc #$00
    sta ptr2+1
    dex
    bne @lr_row
    rts
