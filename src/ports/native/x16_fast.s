; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
;
; Commander X16 KERNAL helpers for plat_x16.c (cc65 / ca65).

        .export _x16_joy, _x16_jiffy

JOYSTICK_GET = $FF56
RDTIM        = $FFDE

.bss
joy0:   .res 2

.code

; uint16_t x16_joy(void): SNES buttons of the keyboard joystick (0) and the
; first gamepad (1) when present, active high:
; low byte  B Y SELECT START UP DOWN LEFT RIGHT, high byte A X L R.
_x16_joy:
        lda #0
        jsr JOYSTICK_GET
        sta joy0
        stx joy0+1
        lda #1
        jsr JOYSTICK_GET
        cpy #0
        bne @single             ; Y = $FF: no gamepad 1
        and joy0
        sta joy0
        txa
        and joy0+1
        sta joy0+1
@single:
        lda joy0+1
        eor #$FF
        tax
        lda joy0
        eor #$FF
        rts

; uint16_t x16_jiffy(void): low 16 bits of the KERNAL 60 Hz jiffy clock.
_x16_jiffy:
        jsr RDTIM               ; A = low, X = middle, Y = high
        rts
