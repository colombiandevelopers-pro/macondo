; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Atari 8-bit sprite renderer for the smooth-scrolling 2bpp row buffers.
; Inputs in fixed scratch RAM:
;   $B900        base sprite tile index
;   $B901/$B902  sx (screen x - 8), signed 16-bit little endian
;   $B903/$B904  sy (screen y - 8), signed 16-bit little endian
;   $B905        horizontal flip flag
;   $B906        horizontal fine-scroll phase (0..7)
; The whole 16x16 sprite (four 8x8 quadrants) is drawn without C loop overhead.

.importzp ptr1, ptr2
.export _atari_draw_sprite_fast

.segment "CODE"

_atari_draw_sprite_fast:
    lda #0
    sta $B910                ; quadrant index
@qloop:
    ; qx = (q & 2) ? 8 : 0; if flip, qx = 8 - qx
    lda $B910
    and #2
    bne @bskip1
    jmp @qx_zero
@bskip1:
    lda #8
    beq @bskip2
    jmp @qx_set
@bskip2:
@qx_zero:
    lda #0
@qx_set:
    sta $B911
    lda $B905
    bne @bskip3
    jmp @qx_ok
@bskip3:
    lda $B911
    eor #8
    sta $B911
@qx_ok:
    ; px = sx + qx
    lda $B901
    clc
    adc $B911
    sta $B912
    lda $B902
    adc #0
    sta $B913
    ; skip if px <= -8 or px >= 160
    lda $B913
    bpl @bskip4
    jmp @px_neg
@bskip4:
    beq @bskip5
    jmp @qnext
@bskip5:
    lda $B912
    cmp #160
    bcc @bskip6
    jmp @qnext
@bskip6:
    jmp @px_ok
@px_neg:
    cmp #$FF
    beq @bskip7
    jmp @qnext
@bskip7:
    lda $B912
    cmp #$F9
    bcs @bskip8
    jmp @qnext
@bskip8:
@px_ok:
    ; fast-flag: px >= 0 && px + 8 <= 160  <=> high==0 && low<=152
    lda #0
    sta $B91E
    lda $B913
    beq @bskip9
    jmp @not_fast
@bskip9:
    lda $B912
    cmp #153
    bcc @bskip10
    jmp @not_fast
@bskip10:
    lda #1
    sta $B91E
@not_fast:
    ; py = sy + ((q & 1) ? 8 : 0)
    lda $B903
    sta $B914
    lda $B904
    sta $B915
    lda $B910
    and #1
    bne @bskip11
    jmp @qy_ok
@bskip11:
    lda $B914
    clc
    adc #8
    sta $B914
    bcs @bskip12
    jmp @qy_ok
@bskip12:
    inc $B915
@qy_ok:
    ; tile pointer = maco_sprite_tiles + (base + q) * 16
    lda $B900
    clc
    adc $B910
    ldx #0
    asl a
    bcs @bskip13
    jmp @m0
@bskip13:
    inx
@m0:
    asl a
    bcs @bskip14
    jmp @m1
@bskip14:
    inx
@m1:
    asl a
    bcs @bskip15
    jmp @m2
@bskip15:
    inx
@m2:
    asl a
    bcs @bskip16
    jmp @m3
@bskip16:
    inx
@m3:
    clc
    adc $B908
    sta ptr1
    txa
    adc $B909
    sta ptr1+1
    ; memx = px + phase
    lda $B912
    clc
    adc $B906
    sta $B918
    lda $B913
    adc #0
    sta $B919
    lda #8
    sta $B91A                ; rows remaining
@rowloop:
    ; py must be 0..191
    lda $B915
    beq @bskip17
    jmp @row_advance
@bskip17:
    lda $B914
    cmp #192
    bcc @bskip18
    jmp @row_advance
@bskip18:
    ; read 2-byte tile row
    ldy #0
    lda (ptr1),y
    sta $B91B                ; a
    iny
    lda (ptr1),y
    sta $B91C                ; b
    ora $B91B
    bne @bskip19
    jmp @row_advance
@bskip19:
    lda $B905
    bne @bskip20
    jmp @no_flip
@bskip20:
    ; mirror: new a = rev(b), new b = rev(a)
    ldy $B91C
    lda atari_rev2,y
    sta $B91D
    ldy $B91B
    lda atari_rev2,y
    sta $B91C
    lda $B91D
    sta $B91B
@no_flip:
    ; dest row pointer = $8000 + py*64
    lda $B914
    and #3
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    sta ptr2
    lda $B914
    lsr a
    lsr a
    clc
    adc #$80
    sta ptr2+1
    lda $B91E
    bne @bskip21
    jmp @clipped_row
@bskip21:
    ; ---- fast unclipped row blit ----
    lda $B918
    and #3
    sta $B91F                ; sub
    ; shift source bytes a,b into alo/ahi/blo/bhi
    lda $B91F
    bne @bskip22
    jmp @sub0
@bskip22:
    cmp #1
    bne @bskip23
    jmp @sub1
@bskip23:
    cmp #2
    bne @bskip24
    jmp @sub2
@bskip24:
    ; sub3
    lda $B91B
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta $B920
    lda $B91B
    asl a
    asl a
    sta $B921
    lda $B91C
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    sta $B922
    lda $B91C
    asl a
    asl a
    sta $B923
    jmp @sub_done
@sub0:
    lda $B91B
    sta $B920
    lda #0
    sta $B921
    sta $B923
    lda $B91C
    sta $B922
    jmp @sub_done
@sub1:
    lda $B91B
    lsr a
    lsr a
    sta $B920
    lda $B91B
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    sta $B921
    lda $B91C
    lsr a
    lsr a
    sta $B922
    lda $B91C
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    sta $B923
    jmp @sub_done
@sub2:
    lda $B91B
    lsr a
    lsr a
    lsr a
    lsr a
    sta $B920
    lda $B91B
    asl a
    asl a
    asl a
    asl a
    sta $B921
    lda $B91C
    lsr a
    lsr a
    lsr a
    lsr a
    sta $B922
    lda $B91C
    asl a
    asl a
    asl a
    asl a
    sta $B923
@sub_done:
    ; masks: m0=mask(alo), m1=mask(ahi)|mask(blo), m2=mask(bhi)
    lda $B920
    jsr byte_mask
    sta $B924
    lda $B921
    jsr byte_mask
    sta $B925
    lda $B922
    jsr byte_mask
    ora $B925
    sta $B925
    lda $B923
    jsr byte_mask
    sta $B926
    ; destination byte offset = memx >> 2
    lda $B918
    lsr a
    lsr a
    tay
    ; byte 0
    lda $B924
    eor #$FF
    and (ptr2),y
    ora $B920
    sta (ptr2),y
    ; byte 1
    iny
    lda $B925
    eor #$FF
    sta $B927
    lda (ptr2),y
    and $B927
    sta $B928
    lda $B921
    ora $B922
    ora $B928
    sta (ptr2),y
    ; byte 2
    iny
    lda $B926
    eor #$FF
    sta $B927
    lda (ptr2),y
    and $B927
    ora $B923
    sta (ptr2),y
    jmp @row_advance
@clipped_row:
    ; per-pixel clipped path for sprites at the screen edges
    lda #0
    sta $B91F                ; bit index
@clip_bit:
    lda $B91F
    cmp #8
    bcs @bskip25
    jmp @lra1
@bskip25:
    jmp @row_advance
@lra1:
    and #4
    bne @bskip26
    jmp @use_a
@bskip26:
    lda $B91C
    jmp @got_byte
@use_a:
    lda $B91B
@got_byte:
    sta $B927
    lda $B91F
    and #3
    tay
    lda $B927
    cpy #0
    beq @bskip27
    jmp @c1
@bskip27:
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    jmp @got_pix
@c1:
    cpy #1
    beq @bskip28
    jmp @c2
@bskip28:
    lsr a
    lsr a
    lsr a
    lsr a
    and #3
    jmp @got_pix
@c2:
    cpy #2
    beq @bskip29
    jmp @c3
@bskip29:
    lsr a
    lsr a
    and #3
    jmp @got_pix
@c3:
    and #3
@got_pix:
    beq @bskip30
    jmp @lcp3
@bskip30:
    jmp @clip_next
@lcp3:
    sta $B928                ; pixel value 1..3
    lda $B912
    clc
    adc $B91F
    sta $B929
    lda $B913
    adc #0
    sta $B92A
    lda $B92A
    bne @bskip31
    jmp @lcp2
@bskip31:
    jmp @clip_next
@lcp2:
    lda $B929
    cmp #160
    bcs @bskip32
    jmp @lcp1
@bskip32:
    jmp @clip_next
@lcp1:
    clc
    adc $B906
    sta $B929                ; memx = dx + phase
    lsr a
    lsr a
    sta $B92B                ; byte index
    lda $B929
    and #3
    tax
    lda atari_pix_mask_tbl,x
    sta $B92C                ; mask
    lda $B928                ; pixel value
    ; place value: shift left by 6-2*sub using table
    cpx #0
    beq @bskip33
    jmp @cl1
@bskip33:
    asl a
    asl a
    asl a
    asl a
    asl a
    asl a
    jmp @cl_shifted
@cl1:
    cpx #1
    beq @bskip34
    jmp @cl2
@bskip34:
    asl a
    asl a
    asl a
    asl a
    jmp @cl_shifted
@cl2:
    cpx #2
    beq @bskip35
    jmp @cl_shifted
@bskip35:
    asl a
    asl a
@cl_shifted:
    sta $B92D                ; placed value
    ; address = ptr2 (row base) + byte index
    ldx $B92B
    txa
    clc
    adc ptr2
    sta $B92E
    lda ptr2+1
    adc #0
    sta $B92F
    lda $B92C
    eor #$FF
    sta $B927
    ldx $B92B
    ; use self-indexed via (B92E) pointer? copy to zero-page temp? use ptr1? ptr1 holds tile ptr; don't clobber.
    ; use ptr2 itself temporarily with offset? ptr2 needed next row; save it in B930/31 first.
    lda ptr2
    sta $B930
    lda ptr2+1
    sta $B931
    lda $B92E
    sta ptr2
    lda $B92F
    sta ptr2+1
    ldy #0
    lda (ptr2),y
    and $B927
    ora $B92D
    sta (ptr2),y
    lda $B930
    sta ptr2
    lda $B931
    sta ptr2+1
@clip_next:
    inc $B91F
    jmp @clip_bit
@row_advance:
    ; advance source tile pointer and py, decrement row count
    lda ptr1
    clc
    adc #2
    sta ptr1
    bcs @bskip36
    jmp @p_ok
@bskip36:
    inc ptr1+1
@p_ok:
    inc $B914
    beq @bskip37
    jmp @py_lo_ok
@bskip37:
    inc $B915
@py_lo_ok:
    dec $B91A
    bne @bskip38
    jmp @lr_ok
@bskip38:
    jmp @rowloop
@lr_ok:
@qnext:
    inc $B910
    lda $B910
    cmp #4
    bcc @bskip39
    jmp @lqok
@bskip39:
    jmp @qloop
@lqok:
    rts

; A = v -> A = mask(v)
byte_mask:
    sta $B93E
    lsr a
    ora $B93E
    and #$55
    sta $B93E
    asl a
    ora $B93E
    rts

atari_pix_mask_tbl:
    .byte $C0,$F0,$FC,$FF

.segment "RODATA"
atari_rev2:
    .byte $00,$40,$80,$C0,$10,$50,$90,$D0,$20,$60,$A0,$E0,$30,$70,$B0,$F0
    .byte $04,$44,$84,$C4,$14,$54,$94,$D4,$24,$64,$A4,$E4,$34,$74,$B4,$F4
    .byte $08,$48,$88,$C8,$18,$58,$98,$D8,$28,$68,$A8,$E8,$38,$78,$B8,$F8
    .byte $0C,$4C,$8C,$CC,$1C,$5C,$9C,$DC,$2C,$6C,$AC,$EC,$3C,$7C,$BC,$FC
    .byte $01,$41,$81,$C1,$11,$51,$91,$D1,$21,$61,$A1,$E1,$31,$71,$B1,$F1
    .byte $05,$45,$85,$C5,$15,$55,$95,$D5,$25,$65,$A5,$E5,$35,$75,$B5,$F5
    .byte $09,$49,$89,$C9,$19,$59,$99,$D9,$29,$69,$A9,$E9,$39,$79,$B9,$F9
    .byte $0D,$4D,$8D,$CD,$1D,$5D,$9D,$DD,$2D,$6D,$AD,$ED,$3D,$7D,$BD,$FD
    .byte $02,$42,$82,$C2,$12,$52,$92,$D2,$22,$62,$A2,$E2,$32,$72,$B2,$F2
    .byte $06,$46,$86,$C6,$16,$56,$96,$D6,$26,$66,$A6,$E6,$36,$76,$B6,$F6
    .byte $0A,$4A,$8A,$CA,$1A,$5A,$9A,$DA,$2A,$6A,$AA,$EA,$3A,$7A,$BA,$FA
    .byte $0E,$4E,$8E,$CE,$1E,$5E,$9E,$DE,$2E,$6E,$AE,$EE,$3E,$7E,$BE,$FE
    .byte $03,$43,$83,$C3,$13,$53,$93,$D3,$23,$63,$A3,$E3,$33,$73,$B3,$F3
    .byte $07,$47,$87,$C7,$17,$57,$97,$D7,$27,$67,$A7,$E7,$37,$77,$B7,$F7
    .byte $0B,$4B,$8B,$CB,$1B,$5B,$9B,$DB,$2B,$6B,$AB,$EB,$3B,$7B,$BB,$FB
    .byte $0F,$4F,$8F,$CF,$1F,$5F,$9F,$DF,$2F,$6F,$AF,$EF,$3F,$7F,$BF,$FF
