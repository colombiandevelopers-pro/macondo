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
