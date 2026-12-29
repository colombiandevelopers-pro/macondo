; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; fx_sms_line_isr.s - Sega Master System / Game Gear VDP Line Interrupt ISR.
;
; Updates VDP register 8 (BG horizontal scroll) via control port $BF from
; _g_z80_fx_scroll_x[_g_z80_fx_line_idx] for OutRun / WorldRunner road curves.

    .module fx_sms_line_isr
    .optsdcc -mz80 sdcccall(1)

    .globl  _fx_sms_line_isr
    .globl  _g_z80_fx_scroll_x
    .globl  _g_z80_fx_line_count
    .globl  _g_z80_fx_line_idx

    .area   _CODE

_fx_sms_line_isr::
    push    af
    push    hl
    push    de

    ld      hl, #_g_z80_fx_line_idx
    ld      a, (hl)
    ld      e, a
    ld      hl, #_g_z80_fx_line_count
    cp      (hl)
    jr      nc, 1$

    ld      d, #0
    ld      hl, #_g_z80_fx_scroll_x
    add     hl, de
    ld      a, (hl)
    out     (#0xBF), a          ; Data byte: new X scroll
    ld      a, #0x88            ; VDP register 8 write command
    out     (#0xBF), a

    ld      hl, #_g_z80_fx_line_idx
    inc     (hl)
1$:
    pop     de
    pop     hl
    pop     af
    ei
    reti
