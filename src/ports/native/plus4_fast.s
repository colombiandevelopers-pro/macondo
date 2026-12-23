; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Commodore Plus/4 (TED) hot loops for plat_plus4.c.
;
; The playfield is character rows 2..24 of the default TED video matrix
; (attributes at $0800, characters at $0C00): 23 rows x 40 columns = 920
; contiguous bytes in each matrix. A one-column scroll is a one-byte move of
; both blocks; the entering column is rewritten afterwards by write_column(),
; so the byte that wraps from one row into the next does not matter.
; Each loop body moves two cells of both matrices (about 11 cycles per byte,
; versus 40+ for the cc65 C loop).

        .export _p4_shift_left, _p4_shift_right, _p4_write_column, _p4_compose
        .export _p4_col_tiles, _p4_col_attrs, _p4_col_x
        .export _p4_comp_src, _p4_comp_under, _p4_comp_dst, _p4_comp_flip
        .import _p4_cur_bg, _p4_mirror
        .export _p4_sprite_cell, _p4_restore, _p4_cell_at, _p4_cell_char, _p4_cell_color
        .export _p4_chars_hi, _p4_dirty_n
        .export _p4_sprite, _p4_spr_frame, _p4_spr_qpal, _p4_spr_col, _p4_spr_row, _p4_dyn, _p4_dyn_base
        .import _p4_cur_spr
        .importzp ptr1, ptr2, ptr3, ptr4, sreg

SCR     = $0C00 + 80
ATT     = $0800 + 80

; dst[i] = src[i + 1], ascending, for i in base .. base + count - 1.
.macro  LEFT_CHUNK base, count
        .local loop
        ldx     #0
loop:   lda     SCR+base+1,x
        sta     SCR+base,x
        lda     ATT+base+1,x
        sta     ATT+base,x
        lda     SCR+base+2,x
        sta     SCR+base+1,x
        lda     ATT+base+2,x
        sta     ATT+base+1,x
        inx
        inx
.if count < 256
        cpx     #count
.endif
        bne     loop
.endmacro

; dst[i] = src[i - 1], descending, for i in base + count - 1 .. base.
.macro  RIGHT_CHUNK base, count
        .local loop
        ldx     #count-1
loop:   lda     SCR+base-1,x
        sta     SCR+base,x
        lda     ATT+base-1,x
        sta     ATT+base,x
        lda     SCR+base-2,x
        sta     SCR+base-1,x
        lda     ATT+base-2,x
        sta     ATT+base-1,x
        dex
        dex
        cpx     #$FF
        bne     loop
.endmacro

.segment "CODE"

_p4_shift_left:
        LEFT_CHUNK 0, 256
        LEFT_CHUNK 256, 256
        LEFT_CHUNK 512, 256
        LEFT_CHUNK 768, 152
        rts

_p4_shift_right:
        RIGHT_CHUNK 768, 152
        RIGHT_CHUNK 512, 256
        RIGHT_CHUNK 256, 256
        RIGHT_CHUNK 0, 256
        rts

; One playfield column: p4_col_tiles / p4_col_attrs point at the 23 entries
; of a precomputed world column (character, colour slot); p4_col_x is the
; screen column. The colour slot is translated through p4_cur_bg (the
; current faded TED colour of each slot). About 28 cycles per cell.
.segment "BSS"
_p4_col_tiles:  .res 2
_p4_col_attrs:  .res 2
_p4_col_x:      .res 1
_p4_comp_src:   .res 2
_p4_comp_under: .res 2
_p4_comp_dst:   .res 2
_p4_comp_flip:  .res 1

.segment "CODE"
_p4_write_column:
        lda     _p4_col_tiles
        sta     ptr1
        lda     _p4_col_tiles+1
        sta     ptr1+1
        lda     _p4_col_attrs
        sta     ptr2
        lda     _p4_col_attrs+1
        sta     ptr2+1
        ldx     _p4_col_x
.repeat 23, row
        ldy     #row
        lda     (ptr1),y
        sta     SCR+row*40,x
        lda     (ptr2),y
        tay
        lda     _p4_cur_bg,y
        sta     ATT+row*40,x
.endrepeat
        rts

; ---------------------------------------------------------------------------
; Software sprite cell. Inputs (BSS globals set by plat_plus4.c):
;   p4_cell_at    screen offset 0..999 of the cell
;   p4_comp_src   8 sprite pattern bytes
;   p4_comp_dst   RAM character that receives the composite
;   p4_cell_char  its character number, p4_cell_color its TED colour
;   p4_comp_flip  nonzero = mirror the pattern
; The cell's previous character and attribute are pushed on the dirty list
; (p4_dirty_*), then dst = charset[old char] | pattern and the cell shows dst.
; p4_restore pops the list in reverse order, so overlapping sprites restore
; correctly. p4_chars_hi = high byte of the character set address.
.segment "BSS"
_p4_cell_at:    .res 2
_p4_cell_char:  .res 1
_p4_cell_color: .res 1
_p4_chars_hi:   .res 1
_p4_dirty_n:    .res 1
p4_dirty_lo:    .res 32
p4_dirty_hi:    .res 32
p4_dirty_chr:   .res 32
p4_dirty_att:   .res 32

.segment "CODE"
_p4_sprite_cell:
        ldx     _p4_dirty_n
        cpx     #32
        bcc     @room
        rts                             ; dirty list full: skip the cell
@room:
        lda     _p4_cell_at
        sta     ptr1
        sta     ptr2
        sta     p4_dirty_lo,x
        lda     _p4_cell_at+1
        sta     p4_dirty_hi,x
        clc
        adc     #>$0C00
        sta     ptr1+1
        lda     _p4_cell_at+1
        clc
        adc     #>$0800
        sta     ptr2+1
        ldy     #0
        lda     (ptr2),y
        sta     p4_dirty_att,x
        lda     (ptr1),y
        sta     p4_dirty_chr,x
        inc     _p4_dirty_n
        ; ptr3 = charset + old char * 8
        ldx     #0
        stx     ptr3+1
        asl     a
        rol     ptr3+1
        asl     a
        rol     ptr3+1
        asl     a
        rol     ptr3+1
        sta     ptr3
        lda     ptr3+1
        clc
        adc     _p4_chars_hi
        sta     ptr3+1
        lda     _p4_comp_src
        sta     ptr4
        lda     _p4_comp_src+1
        sta     ptr4+1
        lda     _p4_comp_dst
        sta     sreg
        lda     _p4_comp_dst+1
        sta     sreg+1
        ldy     #7
        lda     _p4_comp_flip
        bne     @flip
@plain: lda     (ptr4),y
        ora     (ptr3),y
        sta     (sreg),y
        dey
        bpl     @plain
        bmi     @show
@flip:  lda     (ptr4),y
        tax
        lda     _p4_mirror,x
        ora     (ptr3),y
        sta     (sreg),y
        dey
        bpl     @flip
@show:  ldy     #0
        lda     _p4_cell_char
        sta     (ptr1),y
        lda     _p4_cell_color
        sta     (ptr2),y
        rts

; ---------------------------------------------------------------------------
; One 16x16 software sprite = four quarters (TL, BL, TR, BR) at character
; cell (p4_spr_col, p4_spr_row); columns wrap through 255 for x < 0.
; p4_spr_frame -> 32 pattern bytes, p4_spr_qpal -> 4 colour slots (indexes
; into p4_cur_spr). Empty or off-playfield quarters are skipped. Uses the
; running p4_dyn / p4_comp_dst allocation of the 32 RAM sprite characters.
.macpack longbranch
.segment "BSS"
_p4_spr_frame:  .res 2
_p4_spr_qpal:   .res 2
_p4_spr_col:    .res 1
_p4_spr_row:    .res 1
_p4_dyn:        .res 1
_p4_dyn_base:   .res 1
sp_col:         .res 1
sp_row:         .res 1
sp_sq:          .res 1

.segment "RODATA"
row_lo: .repeat 25, r
        .byte   <(r * 40)
        .endrepeat
row_hi: .repeat 25, r
        .byte   >(r * 40)
        .endrepeat

.segment "CODE"
sprite_full:
        rts
_p4_sprite:
.repeat 4, q
.scope
        lda     _p4_spr_col
        clc
        adc     #(q >> 1)
        cmp     #40
        jcs     skip
        sta     sp_col
        lda     _p4_spr_row
        clc
        adc     #(q & 1)
        cmp     #25
        jcs     skip
        cmp     #2
        jcc     skip
        sta     sp_row
        ldx     #q
        lda     _p4_comp_flip
        beq     noflip
        ldx     #(q ^ 2)
noflip: stx     sp_sq
        txa
        asl     a
        asl     a
        asl     a
        clc
        adc     _p4_spr_frame
        sta     _p4_comp_src
        sta     ptr1
        lda     _p4_spr_frame+1
        adc     #0
        sta     _p4_comp_src+1
        sta     ptr1+1
        ldy     #7
        lda     #0
empty:  ora     (ptr1),y
        dey
        bpl     empty
        tax
        jeq     skip
        ldx     sp_row
        lda     row_lo,x
        clc
        adc     sp_col
        sta     _p4_cell_at
        lda     row_hi,x
        adc     #0
        sta     _p4_cell_at+1
        lda     _p4_spr_qpal
        sta     ptr2
        lda     _p4_spr_qpal+1
        sta     ptr2+1
        ldy     sp_sq
        lda     (ptr2),y
        tax
        lda     _p4_cur_spr,x
        sta     _p4_cell_color
        lda     _p4_dyn
        cmp     #32
        jcs     sprite_full
        clc
        adc     _p4_dyn_base
        sta     _p4_cell_char
        jsr     _p4_sprite_cell
        inc     _p4_dyn
        lda     _p4_comp_dst
        clc
        adc     #8
        sta     _p4_comp_dst
        lda     _p4_comp_dst+1
        adc     #0
        sta     _p4_comp_dst+1
skip:
.endscope
.endrepeat
        rts

_p4_restore:
        ldx     _p4_dirty_n
        beq     @done
@loop:  dex
        lda     p4_dirty_lo,x
        sta     ptr1
        sta     ptr2
        lda     p4_dirty_hi,x
        clc
        adc     #>$0C00
        sta     ptr1+1
        lda     p4_dirty_hi,x
        clc
        adc     #>$0800
        sta     ptr2+1
        ldy     #0
        lda     p4_dirty_chr,x
        sta     (ptr1),y
        lda     p4_dirty_att,x
        sta     (ptr2),y
        txa
        bne     @loop
        stx     _p4_dirty_n
@done:  rts

; Software sprite cell: dst[i] = under[i] | src[i] (src bit-reversed through
; p4_mirror when p4_comp_flip is set), i = 0..7.
_p4_compose:
        lda     _p4_comp_src
        sta     ptr1
        lda     _p4_comp_src+1
        sta     ptr1+1
        lda     _p4_comp_under
        sta     ptr2
        lda     _p4_comp_under+1
        sta     ptr2+1
        lda     _p4_comp_dst
        sta     ptr3
        lda     _p4_comp_dst+1
        sta     ptr3+1
        ldy     #7
        lda     _p4_comp_flip
        bne     @flip
@plain: lda     (ptr1),y
        ora     (ptr2),y
        sta     (ptr3),y
        dey
        bpl     @plain
        rts
@flip:  lda     (ptr1),y
        tax
        lda     _p4_mirror,x
        ora     (ptr2),y
        sta     (ptr3),y
        dey
        bpl     @flip
        rts
