; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Oric Atmos HIRES helpers for plat_oric.c (cc65 / ca65).
;
; Screen: 200 lines x 40 bytes at $A000. Every tile cell is one byte wide
; (6 pixels) and 8 lines high; the tile data is plane-major
; (maco_oric_planes: byte k of tile t at k * 256 + t) so each cell line is a
; single absolute,X load.
;
; Zero page: the program never returns to BASIC and replaces the ROM IRQ
; handler, so $50-$5F (BASIC work area) is free for these pointers.

        .export _or_sync_col, _or_cell, _or_sprite, _or_unsprite
        .export _or_irq, _or_ay_write, _or_read_keys
        .export _or_src, _or_shd, _or_dst, _or_tile, _or_rows, _or_mask, _or_save
        .export _or_ticks, _or_ay_reg
        .import _maco_oric_planes

PLANES  = _maco_oric_planes
ZP_DST  = $50
ZP_SRC  = $52
ZP_SHD  = $54
ZP_ROW  = $56
ZP_KEYS = $57

VIA_ORB  = $0300
VIA_T1CL = $0304
VIA_PCR  = $030C
VIA_ORA2 = $030F

.bss
_or_src:   .res 2
_or_shd:   .res 2
_or_dst:   .res 2
_or_save:  .res 2
_or_tile:  .res 1
_or_rows:  .res 1
_or_mask:  .res 1
_or_ay_reg: .res 1
_or_ticks: .res 2

.code

; Draw tile X at (ZP_DST): lines +0..+240 through (ZP_DST),Y and the last
; line (+280 = +256 +24) by bumping the high byte. About 106 cycles.
.macro BLIT
        ldy #0
        lda PLANES+0*256,x
        sta (ZP_DST),y
        ldy #40
        lda PLANES+1*256,x
        sta (ZP_DST),y
        ldy #80
        lda PLANES+2*256,x
        sta (ZP_DST),y
        ldy #120
        lda PLANES+3*256,x
        sta (ZP_DST),y
        ldy #160
        lda PLANES+4*256,x
        sta (ZP_DST),y
        ldy #200
        lda PLANES+5*256,x
        sta (ZP_DST),y
        ldy #240
        lda PLANES+6*256,x
        sta (ZP_DST),y
        inc ZP_DST+1
        ldy #24
        lda PLANES+7*256,x
        sta (ZP_DST),y
        dec ZP_DST+1
.endmacro

; or_cell: tile or_tile at screen address or_dst.
_or_cell:
        lda _or_dst
        sta ZP_DST
        lda _or_dst+1
        sta ZP_DST+1
        ldx _or_tile
        BLIT
        rts

; or_sync_col: compare the 23 tile ids at or_src with the column shadow at
; or_shd; redraw (and record) only the cells that differ. or_dst = screen
; address of the column's first playfield cell; cells are 320 bytes apart.
_or_sync_col:
        lda _or_src
        sta ZP_SRC
        lda _or_src+1
        sta ZP_SRC+1
        lda _or_shd
        sta ZP_SHD
        lda _or_shd+1
        sta ZP_SHD+1
        lda _or_dst
        sta ZP_DST
        lda _or_dst+1
        sta ZP_DST+1
        lda #0
        sta ZP_ROW
@loop:  ldy ZP_ROW
        lda (ZP_SRC),y
        cmp (ZP_SHD),y
        beq @next
        sta (ZP_SHD),y
        tax
        BLIT
@next:  clc
        lda ZP_DST
        adc #<320
        sta ZP_DST
        lda ZP_DST+1
        adc #>320
        sta ZP_DST+1
        inc ZP_ROW
        lda ZP_ROW
        cmp #23
        bne @loop
        rts

; Common setup for the sprite routines: ZP_SRC = or_src (2 bytes per line),
; ZP_DST = or_dst (first screen line), ZP_SHD = or_save (2 bytes per line).
sprite_setup:
        lda _or_src
        sta ZP_SRC
        lda _or_src+1
        sta ZP_SRC+1
        lda _or_dst
        sta ZP_DST
        lda _or_dst+1
        sta ZP_DST+1
        lda _or_save
        sta ZP_SHD
        lda _or_save+1
        sta ZP_SHD+1
        ldx _or_rows
        rts

sprite_advance:
        clc
        lda ZP_SRC
        adc #2
        sta ZP_SRC
        bcc :+
        inc ZP_SRC+1
:       clc
        lda ZP_SHD
        adc #2
        sta ZP_SHD
        bcc :+
        inc ZP_SHD+1
:       clc
        lda ZP_DST
        adc #40
        sta ZP_DST
        bcc :+
        inc ZP_DST+1
:       rts

; or_sprite: OR or_rows lines of two pixel bytes into the bitmap, saving the
; bytes underneath. or_mask bit 0 / bit 1 enable the left / right byte
; (clipped columns are neither saved nor touched).
_or_sprite:
        jsr sprite_setup
@row:   lda _or_mask
        lsr a
        bcc @b1
        ldy #0
        lda (ZP_DST),y
        sta (ZP_SHD),y
        ora (ZP_SRC),y
        sta (ZP_DST),y
@b1:    lda _or_mask
        and #2
        beq @adv
        ldy #1
        lda (ZP_DST),y
        sta (ZP_SHD),y
        ora (ZP_SRC),y
        sta (ZP_DST),y
@adv:   jsr sprite_advance
        dex
        bne @row
        rts

; or_unsprite: write the saved bytes back (same or_dst / or_rows / or_mask).
_or_unsprite:
        jsr sprite_setup
@row:   lda _or_mask
        lsr a
        bcc @b1
        ldy #0
        lda (ZP_SHD),y
        sta (ZP_DST),y
@b1:    lda _or_mask
        and #2
        beq @adv
        ldy #1
        lda (ZP_SHD),y
        sta (ZP_DST),y
@adv:   jsr sprite_advance
        dex
        bne @row
        rts

; IRQ handler installed at $0244 (the Atmos hardware IRQ vector points
; there): VIA timer 1 runs free at 50 Hz; count the periods.
_or_irq:
        pha
        lda VIA_T1CL            ; acknowledge timer 1
        inc _or_ticks
        bne :+
        inc _or_ticks+1
:       pla
        rti

; void __fastcall__ or_ay_write(uint8_t value): AY register or_ay_reg.
; The AY sits behind VIA port A; CA2 = BC1 and CB2 = BDIR (PCR $FF latch
; address, $FD write data, $DD inactive).
_or_ay_write:
        pha
        lda _or_ay_reg
        sta VIA_ORA2
        lda #$FF
        sta VIA_PCR
        lda #$DD
        sta VIA_PCR
        pla
        sta VIA_ORA2
        lda #$FD
        sta VIA_PCR
        lda #$DD
        sta VIA_PCR
        rts

; Select keyboard column (A = AY port A value, 0 bit = column) and read
; the row chosen in VIA port B bits 0-2: Z flag clear when a key is down.
key_column:
        sta VIA_ORA2
        lda #$FD
        sta VIA_PCR
        lda #$DD
        sta VIA_PCR
        nop
        nop
        nop
        nop
        lda VIA_ORB
        and #$08
        rts

.macro KEY row_value, column_value, bits
        .local skip
        lda VIA_ORB
        and #$F8
        ora #row_value
        sta VIA_ORB
        lda #column_value
        jsr key_column
        beq skip
        lda ZP_KEYS
        ora #bits
        sta ZP_KEYS
skip:
.endmacro

; uint8_t or_read_keys(void): Macondo key bits from the keyboard matrix
; (row 4: space, up, left, down, right; row 7: return; row 1: escape).
; 1 left, 2 right, 4 up, 8 down, 16 fire, 32 escape, 64 enter.
_or_read_keys:
        lda #0
        sta ZP_KEYS
        lda #14                 ; AY register 14 = I/O port A (column select)
        sta VIA_ORA2
        lda #$FF
        sta VIA_PCR
        lda #$DD
        sta VIA_PCR
        KEY 4, $FE, 16|64       ; space
        KEY 4, $F7, 4           ; up
        KEY 4, $DF, 1           ; left
        KEY 4, $BF, 8           ; down
        KEY 4, $7F, 2           ; right
        KEY 7, $DF, 16|64       ; return
        KEY 1, $DF, 32          ; escape
        lda #$FF                ; release the columns
        jsr key_column
        lda ZP_KEYS
        ldx #0
        rts
