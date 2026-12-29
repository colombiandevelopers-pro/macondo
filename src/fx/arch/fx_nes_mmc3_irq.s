; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_nes_mmc3_irq.s - NES MMC3 scanline IRQ handler for OutRun / WorldRunner.
;
; Reads precomputed low-byte horizontal scroll values from _g_nes_fx_scroll_lo
; (populated by fx_hal_scanline_set_table in src/fx/hal/fx_hal_nes.c) and
; writes PPUSCROLL X ($2005) once per MMC3 IRQ band.
;
; Fixed-bank safe: does NOT write $8000/$8001 (PRG/CHR bank select).
; Call _fx_nes_mmc3_irq_arm once per NMI with A = scanlines per band.

.setcpu "6502"

.export _fx_nes_mmc3_irq_arm
.export _fx_nes_mmc3_irq_handler
.import _g_nes_fx_scroll_lo
.import _g_nes_fx_band_count
.import _g_nes_fx_band_idx

PPU_SCROLL   = $2005
MMC3_IRQ_LAT = $C000
MMC3_IRQ_RLD = $C001
MMC3_IRQ_DIS = $E000
MMC3_IRQ_ENA = $E001

.segment "CODE"

; void __fastcall__ fx_nes_mmc3_irq_arm(uint8_t band_lines);
_fx_nes_mmc3_irq_arm:
    sta MMC3_IRQ_LAT
    sta MMC3_IRQ_RLD
    lda #0
    sta _g_nes_fx_band_idx
    sta MMC3_IRQ_DIS
    sta MMC3_IRQ_ENA
    rts

; Install at MMC3 IRQ vector ($FFFE) or call from mapper IRQ trampoline.
_fx_nes_mmc3_irq_handler:
    pha
    txa
    pha
    ; Acknowledge MMC3 IRQ and re-arm for the next band
    sta MMC3_IRQ_DIS
    ldx _g_nes_fx_band_idx
    cpx _g_nes_fx_band_count
    bcs @done
    lda _g_nes_fx_scroll_lo,x
    sta PPU_SCROLL          ; Horizontal scroll X for this band
    lda #0
    sta PPU_SCROLL          ; Keep Y unchanged (dummy second write)
    inx
    stx _g_nes_fx_band_idx
    cpx _g_nes_fx_band_count
    bcs @done
    sta MMC3_IRQ_ENA
@done:
    pla
    tax
    pla
    rti
