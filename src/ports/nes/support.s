; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Storage expected by neslib's metasprite helpers.
.exportzp _oam_off
.segment "ZEROPAGE"
_oam_off: .res 1

; neslib normally interprets palette bytes as hue-only values and applies a
; global brightness lookup. Macondo stores full 6-bit NES color codes, so point
; both lookup tables at an identity map and let neslib perform its VBlank write.
.segment "CODE"
.importzp PAL_BG_PTR, PAL_SPR_PTR
.import _maco_nes_palette_lut
.export _maco_nes_use_palette_lut
.proc _maco_nes_use_palette_lut
    lda #<_maco_nes_palette_lut
    sta PAL_BG_PTR
    sta PAL_SPR_PTR
    lda #>_maco_nes_palette_lut
    sta PAL_BG_PTR+1
    sta PAL_SPR_PTR+1
    rts
.endproc

.segment "ZEROPAGE"
.export _maco_frame_ready, _maco_split_next_active, _maco_split_next_ctrl, _maco_split_next_x
_maco_frame_ready:       .res 1
_maco_split_next_active: .res 1
_maco_split_next_ctrl:   .res 1
_maco_split_next_x:      .res 1
split_active:            .res 1
split_ctrl:              .res 1
split_x:                 .res 1

st_cells: .res 2
st_r2:    .res 2
st_meta:  .res 2
st_out:   .res 2
st_ptr:   .res 2
st_qx2:   .res 1
st_row:   .res 1
st_p0:    .res 1
st_p1:    .res 1
st_p2:    .res 1
st_p3:    .res 1

.segment "BSS"
.export _maco_stream_cells, _maco_stream_r2, _maco_stream_meta, _maco_stream_out
.export _maco_stream_qx, _maco_stream_q2, _maco_stream_ahi, _maco_stream_alo, _maco_stream_hud
_maco_stream_cells: .res 2
_maco_stream_r2:    .res 2
_maco_stream_meta:  .res 2
_maco_stream_out:   .res 2
_maco_stream_qx:    .res 1
_maco_stream_q2:    .res 1
_maco_stream_ahi:   .res 1
_maco_stream_alo:   .res 1
_maco_stream_hud:   .res 1

; Map width in 16px cells (set from the generated assets header).
.ifndef MACO_MAP_WIDTH
.define MACO_MAP_WIDTH 40
.endif
MACO_MAP_COLS = MACO_MAP_WIDTH * 2
.segment "CODE"
.export _maco_nes_stream_tiles, _maco_nes_stream_attrs

; Expand 14 metatiles (rows 2..29) from _maco_stream_cells into _maco_stream_out (28 bytes).
.proc _maco_nes_stream_tiles
    lda _maco_stream_cells
    sta st_cells
    lda _maco_stream_cells+1
    sta st_cells+1
    lda _maco_stream_meta
    sta st_meta
    lda _maco_stream_meta+1
    sta st_meta+1
    lda _maco_stream_out
    sta st_out
    lda _maco_stream_out+1
    sta st_out+1
    lda _maco_stream_qx
    asl a
    sta st_qx2
    ldx #14
@loop:
    ldy #0
    lda (st_cells),y
    sta st_ptr
    lda #0
    asl st_ptr
    rol a
    asl st_ptr
    rol a
    asl st_ptr
    rol a
    tay
    lda st_ptr
    clc
    adc st_meta
    sta st_ptr
    tya
    adc st_meta+1
    sta st_ptr+1
    ldy st_qx2
    lda (st_ptr),y
    ldy #0
    sta (st_out),y
    lda st_qx2
    clc
    adc #4
    tay
    lda (st_ptr),y
    ldy #1
    sta (st_out),y
    lda st_out
    clc
    adc #2
    sta st_out
    bcc @noinc_out
    inc st_out+1
@noinc_out:
    lda st_cells
    clc
    adc #MACO_MAP_WIDTH
    sta st_cells
    bcc @noinc_cells
    inc st_cells+1
@noinc_cells:
    dex
    bne @loop
    rts
.endproc

; Look up maco_meta_pal[(A * 4) | X] & 3, returning palette in A.
.proc pal_lookup
    sta st_ptr
    lda #0
    asl st_ptr
    rol a
    asl st_ptr
    rol a
    sta st_ptr+1
    txa
    ora st_ptr
    clc
    adc st_meta
    sta st_ptr
    lda st_ptr+1
    adc st_meta+1
    sta st_ptr+1
    ldy #0
    lda (st_ptr),y
    and #3
    rts
.endproc

; Emit 8 attribute updates (ahi, alo, byte) into _maco_stream_out (24 bytes).
.proc _maco_nes_stream_attrs
    lda _maco_stream_cells
    sta st_cells
    lda _maco_stream_cells+1
    sta st_cells+1
    lda _maco_stream_r2
    sta st_r2
    lda _maco_stream_r2+1
    sta st_r2+1
    lda _maco_stream_meta
    sta st_meta
    lda _maco_stream_meta+1
    sta st_meta+1
    lda _maco_stream_out
    sta st_out
    lda _maco_stream_out+1
    sta st_out+1
    lda #0
    sta st_row
@loop:
    ldy #0
    lda _maco_stream_ahi
    sta (st_out),y
    iny
    lda _maco_stream_alo
    sta (st_out),y
    clc
    adc #8
    sta _maco_stream_alo
    lda st_row
    bne @top_lookup
    lda _maco_stream_hud
    bmi @top_lookup
    and #3
    sta st_p0
    sta st_p1
    jmp @bot
@top_lookup:
    ldy #0
    lda (st_cells),y
    ldx _maco_stream_qx
    jsr pal_lookup
    sta st_p0
    ldy #0
    lda (st_r2),y
    ldx _maco_stream_q2
    jsr pal_lookup
    sta st_p1
@bot:
    lda st_row
    cmp #7
    bne @bot_lookup
    lda _maco_stream_hud
    and #3
    sta st_p2
    sta st_p3
    jmp @pack
@bot_lookup:
    ldy #MACO_MAP_WIDTH
    lda (st_cells),y
    ldx _maco_stream_qx
    jsr pal_lookup
    sta st_p2
    ldy #MACO_MAP_WIDTH
    lda (st_r2),y
    ldx _maco_stream_q2
    jsr pal_lookup
    sta st_p3
@pack:
    lda st_p3
    asl a
    asl a
    ora st_p2
    asl a
    asl a
    ora st_p1
    asl a
    asl a
    ora st_p0
    ldy #2
    sta (st_out),y
    lda st_out
    clc
    adc #3
    sta st_out
    bcc @noinc_out
    inc st_out+1
@noinc_out:
    lda st_cells
    clc
    adc #MACO_MAP_COLS
    sta st_cells
    bcc @noinc_c0
    inc st_cells+1
@noinc_c0:
    lda st_r2
    clc
    adc #MACO_MAP_COLS
    sta st_r2
    bcc @noinc_c2
    inc st_r2+1
@noinc_c2:
    inc st_row
    lda st_row
    cmp #8
    beq @done
    jmp @loop
@done:
    rts
.endproc

.export _maco_nes_nmi_commit, _maco_nes_nmi_split
; Commit next frame's scroll-split parameters if the main thread finished its frame.
; Returns A=1 (Z=0) when OAM/VRAM updates should run, or A=0 (Z=1) on a lag frame.
.proc _maco_nes_nmi_commit
    lda _maco_frame_ready
    beq @skip
    lda #0
    sta _maco_frame_ready
    lda _maco_split_next_active
    sta split_active
    lda _maco_split_next_ctrl
    sta split_ctrl
    lda _maco_split_next_x
    sta split_x
    lda #1
@skip:
    rts
.endproc

; Perform the Sprite-0 scroll split inside NMI so lag frames keep the HUD and
; playfield split aligned instead of snapping back to scroll 0.
.proc _maco_nes_nmi_split
    lda split_active
    beq @done
    ldx #0
@wait_clr:
    bit $2002
    bvc @wait_hit_init
    dex
    bne @wait_clr
@wait_hit_init:
    ldy #4
    ldx #0
@wait_hit:
    bit $2002
    bvs @hit
    dex
    bne @wait_hit
    dey
    bne @wait_hit
    rts
@hit:
    lda split_ctrl
    sta $2000
    lda split_x
    sta $2005
    lda #0
    sta $2005
@done:
    rts
.endproc
