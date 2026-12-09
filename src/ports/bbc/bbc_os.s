; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; BBC Micro MOS helpers for the Macondo native port.
.export _bbc_init_video
.export _bbc_wait_vsync
.export _bbc_oswrch
.code

_bbc_oswrch:
    jmp $ffee

; VDU 22,5 selects MODE 5; VDU 23,1,0... hides the hardware cursor; VDU 19 remaps colours.
_bbc_init_video:
    lda #22
    jsr $ffee
    lda #5
    jsr $ffee
    lda #23
    jsr $ffee
    lda #1
    jsr $ffee
    ldx #8
@cur:
    lda #0
    jsr $ffee
    dex
    bne @cur
    ldx #0
@ink:
    lda #19
    jsr $ffee
    txa
    jsr $ffee
    lda _bbc_ink_table,x
    jsr $ffee
    lda #0
    jsr $ffee
    jsr $ffee
    jsr $ffee
    inx
    cpx #4
    bne @ink
    rts

; OSBYTE 19 waits for the next vertical sync.
_bbc_wait_vsync:
    lda #19
    ldx #0
    ldy #0
    jmp $fff4

.rodata
_bbc_ink_table:
    .byte 0, 4, 6, 7
