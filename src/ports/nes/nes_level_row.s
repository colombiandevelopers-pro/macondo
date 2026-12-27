; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; One nametable row for the NES per-level tileset profile. GPL-2.0.
; The caller sets the VRAM address, fills the parameters and gets exactly 32
; tile bytes written to $2007. Keeping the inner expansion in 6502 code drops a
; full ring rebuild from dozens of frames to a few; the C path would spend most
; of its time in 6502 helper calls for 8-bit indexing.
.setcpu "6502"
.ifndef MACO_MAP_WIDTH
.define MACO_MAP_WIDTH 40
.endif
MACO_MAP_COLS = MACO_MAP_WIDTH * 2

.export _maco_row_cells, _maco_row_meta
.export _maco_row_first, _maco_row_half, _maco_row_phys
.export _maco_nes_expand_row

.segment "ZEROPAGE"
row_cells:  .res 2
row_meta:   .res 2
row_ptr:    .res 2
row_index:  .res 2
row_col:    .res 1
row_wc:     .res 1

.segment "BSS"
_maco_row_cells: .res 2
_maco_row_meta:  .res 2
_maco_row_first: .res 1
_maco_row_half:  .res 1
_maco_row_phys:  .res 1

.segment "CODE"
.proc _maco_nes_expand_row
    lda _maco_row_cells
    sta row_cells
    lda _maco_row_cells+1
    sta row_cells+1
    lda _maco_row_meta
    sta row_meta
    lda _maco_row_meta+1
    sta row_meta+1
    lda #0
    sta row_col
@loop:
    ; wc = first + ((phys + col - first) & 63)
    lda row_col
    clc
    adc _maco_row_phys
    sec
    sbc _maco_row_first
    and #$3f
    clc
    adc _maco_row_first
    cmp #MACO_MAP_COLS
    bcs @sky
    sta row_wc
    lsr a
    tay
    lda (row_cells),y
    asl a
    sta row_index
    lda #0
    rol a
    sta row_index+1
    asl row_index
    rol row_index+1          ; row_index = meta * 4
    lda row_wc
    and #1
    clc
    adc row_index
    sta row_index
    lda row_index+1
    adc #0
    sta row_index+1
    lda row_index
    clc
    adc _maco_row_half
    sta row_index
    lda row_index+1
    adc #0
    sta row_index+1
    lda row_meta
    clc
    adc row_index
    sta row_ptr
    lda row_meta+1
    adc row_index+1
    sta row_ptr+1
    ldy #0
    lda (row_ptr),y
    bne @store
@sky:
    lda #0
@store:
    sta $2007
    inc row_col
    lda row_col
    cmp #32
    bne @loop
    rts
.endproc
