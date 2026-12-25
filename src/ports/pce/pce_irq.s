; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

;
; VDC interrupt handler for the native Macondo PC Engine port.
;
; The top 16 lines are a fixed HUD band: on vertical blank the horizontal
; scroll is reset to 0 and on the raster-counter interrupt (line 16) it is
; set to the camera position. The main program keeps the selected VDC
; register in _pce_vdc_reg; the handler re-selects it before returning so an
; interrupt between "select register" and "write data" cannot corrupt it.
;
        .export         _pce_level_x, _pce_vdc_reg
        .export         _pce_set_bank
        .importzp       vdc_flags
        .interruptor    maco_vdc_irq
        .constructor    pce_map_rom2

        .include        "pce.inc"

.bss
_pce_level_x:   .res    2
_pce_vdc_reg:   .res    1

.segment "ONCE"
; Map bank 4 (RODATA, placed right after the fixed 32 KiB image) into MPR2
; ($4000-$5FFF) before main() runs.
pce_map_rom2:
        lda     #4
        tam     #%00000100
        rts

.code
; void __fastcall__ pce_set_bank(uint8_t bank);
; Maps one 8 KiB HuCard bank into MPR3 ($6000-$7FFF). Code and the fixed
; 32 KiB image remain in MPR4-MPR7, so this can be called from anywhere.
_pce_set_bank:
        tam     #%00001000
        rts

maco_vdc_irq:
        bbr2    vdc_flags, @no_raster
        lda     #VDC_BXR
        sta     VDC_CTRL
        lda     _pce_level_x
        sta     VDC_DATA_LO
        lda     _pce_level_x+1
        sta     VDC_DATA_HI
@no_raster:
        bbr5    vdc_flags, @restore
        lda     #VDC_BXR
        sta     VDC_CTRL
        stz     VDC_DATA_LO
        stz     VDC_DATA_HI
@restore:
        lda     _pce_vdc_reg
        sta     VDC_CTRL
        clc                     ; let the other interruptors run
        rts
