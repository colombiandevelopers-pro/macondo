; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_gb_stat_isr.s - Game Boy / GBC STAT LYC scanline ISR for FX scroll tables.
;
; Writes hardware SCX ($FF43) directly from _g_z80_fx_scroll_x indexed by the
; current band index (_g_z80_fx_line_idx) and advances LYC ($FF45).

    .module fx_gb_stat_isr
    .optsdcc -msm83 sdcccall(1)

    .globl  _fx_gb_stat_isr
    .globl  _g_z80_fx_scroll_x
    .globl  _g_z80_fx_line_count
    .globl  _g_z80_fx_line_idx

    .area   _CODE

_fx_gb_stat_isr::
    push    af
    push    hl
    push    de

    ld      hl, #_g_z80_fx_line_idx
    ld      a, (hl)
    ld      e, a
    ld      hl, #_g_z80_fx_line_count
    cp      (hl)
    jr      nc, 1$

    ; SCX = _g_z80_fx_scroll_x[idx]
    ld      d, #0
    ld      hl, #_g_z80_fx_scroll_x
    add     hl, de
    ld      a, (hl)
    ldh     (#0x43), a          ; rSCX

    ; Advance index and next LYC (+2 scanlines per band for crisp 60 FPS)
    ld      hl, #_g_z80_fx_line_idx
    inc     (hl)
    ldh     a, (#0x45)          ; rLYC
    add     a, #2
    ldh     (#0x45), a
1$:
    pop     de
    pop     hl
    pop     af
    reti
