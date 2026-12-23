; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Watara Supervision hot loops (65C02). The C layer stores the parameters in
; zero page and calls these routines without arguments, which avoids the cc65
; software-stack call overhead on every tile and sprite row.

        .export         _sv_blit_tile, _sv_blit_tile_lut, _sv_sprite_quad
        .exportzp       _sv_src, _sv_dst, _sv_L, _sv_R
        .exportzp       _sv_rows, _sv_shift, _sv_flip, _sv_lof, _sv_hif
        .import         _sv_rev2, _sv_fade_lut

        .zeropage
_sv_src:        .res    2       ; tile (or sprite row) source pointer
_sv_dst:        .res    2       ; VRAM destination pointer
_sv_L:          .res    2       ; shift-left table for the current sub-byte offset
_sv_R:          .res    2       ; shift-right (spill) table
_sv_rows:       .res    1
_sv_shift:      .res    1       ; 0..3 pixels of sub-byte offset
_sv_flip:       .res    1
_sv_lof:        .res    1       ; keep bits that fill the vacated low pixels
_sv_hif:        .res    1       ; keep bits that fill the vacated high pixels
t_cnt:          .res    1
t_d0:           .res    1
t_d1:           .res    1
t_k0:           .res    1
t_k1:           .res    1
o0:             .res    1
o1:             .res    1
o2:             .res    1
m0:             .res    1
m1:             .res    1
m2:             .res    1

        .code

; Copy an 8x8 two-bit tile (16 bytes, two bytes per row) to the LCD VRAM,
; whose rows are 48 bytes apart.
.proc   _sv_blit_tile
        ldx     #8
        ldy     #0
row:    lda     (_sv_src),y
        sta     (_sv_dst)
        iny
        lda     (_sv_src),y
        iny
        phy
        ldy     #1
        sta     (_sv_dst),y
        ply
        clc
        lda     _sv_dst
        adc     #48
        sta     _sv_dst
        bcc     :+
        inc     _sv_dst+1
:       dex
        bne     row
        rts
.endproc

; Same copy, passing every byte through the 256-entry _sv_fade_lut table
; (used while the screen is fading).
.proc   _sv_blit_tile_lut
        lda     #8
        sta     t_cnt
        ldy     #0
row:    lda     (_sv_src),y
        tax
        lda     _sv_fade_lut,x
        sta     (_sv_dst)
        iny
        lda     (_sv_src),y
        tax
        lda     _sv_fade_lut,x
        iny
        phy
        ldy     #1
        sta     (_sv_dst),y
        ply
        clc
        lda     _sv_dst
        adc     #48
        sta     _sv_dst
        bcc     :+
        inc     _sv_dst+1
:       dec     t_cnt
        bne     row
        rts
.endproc
; Draw _sv_rows rows of one 8x8 sprite quadrant. Each source row is four bytes
; (shade0, shade1, keep0, keep1); the keep mask is set for transparent pixels,
; so a row is dst = (dst & keep) | shade. With a sub-byte offset the 16-bit row
; is shifted through the _sv_L/_sv_R tables and spills into a third byte.
.proc   _sv_sprite_quad
next_row:
        lda     _sv_flip
        bne     flipped
        ldy     #0
        lda     (_sv_src),y
        sta     t_d0
        iny
        lda     (_sv_src),y
        sta     t_d1
        iny
        lda     (_sv_src),y
        sta     t_k0
        iny
        lda     (_sv_src),y
        sta     t_k1
        bra     loaded
flipped:
        ldy     #1
        lda     (_sv_src),y
        tax
        lda     _sv_rev2,x
        sta     t_d0
        dey
        lda     (_sv_src),y
        tax
        lda     _sv_rev2,x
        sta     t_d1
        ldy     #3
        lda     (_sv_src),y
        tax
        lda     _sv_rev2,x
        sta     t_k0
        dey
        lda     (_sv_src),y
        tax
        lda     _sv_rev2,x
        sta     t_k1
loaded:
        lda     _sv_shift
        bne     shifted
        lda     (_sv_dst)
        and     t_k0
        ora     t_d0
        sta     (_sv_dst)
        ldy     #1
        lda     (_sv_dst),y
        and     t_k1
        ora     t_d1
        sta     (_sv_dst),y
        bra     advance
shifted:
        ldy     t_d0
        lda     (_sv_L),y
        sta     o0
        lda     (_sv_R),y
        sta     o1
        ldy     t_k0
        lda     (_sv_L),y
        ora     _sv_lof
        sta     m0
        lda     (_sv_R),y
        sta     m1
        ldy     t_d1
        lda     (_sv_L),y
        ora     o1
        sta     o1
        lda     (_sv_R),y
        sta     o2
        ldy     t_k1
        lda     (_sv_L),y
        ora     m1
        sta     m1
        lda     (_sv_R),y
        ora     _sv_hif
        sta     m2
        lda     (_sv_dst)
        and     m0
        ora     o0
        sta     (_sv_dst)
        ldy     #1
        lda     (_sv_dst),y
        and     m1
        ora     o1
        sta     (_sv_dst),y
        iny
        lda     (_sv_dst),y
        and     m2
        ora     o2
        sta     (_sv_dst),y
advance:
        clc
        lda     _sv_src
        adc     #4
        sta     _sv_src
        bcc     :+
        inc     _sv_src+1
:       clc
        lda     _sv_dst
        adc     #48
        sta     _sv_dst
        bcc     :+
        inc     _sv_dst+1
:       dec     _sv_rows
        beq     done
        jmp     next_row
done:   rts
.endproc
