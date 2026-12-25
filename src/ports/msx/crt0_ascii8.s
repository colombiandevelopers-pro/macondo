; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; MSX1/MSX2 ASCII8 MegaROM startup for SDCC/ASxxxx.
; Maps 8 KiB banks 0, 1, 2 into $4000-$9FFF (fixed code) and leaves
; $A000-$BFFF ($7800 register) switchable for banked asset pages.
.module crt_msx_ascii8
.globl _main, s__INITIALIZER, l__INITIALIZER, s__INITIALIZED
.area _HOME
.area _CODE
.area _INITIALIZER
.area _GSINIT
.area _GSFINAL
.area _DATA
.area _INITIALIZED
.area _BSEG
.area _BSS
.area _HEAP
.area _CODE
boot:
    di
    im 1
    in a,(0xa8)
    ld b,a
    and #0x0c
    rlca
    rlca
    ld c,a
    ld a,b
    and #0xcf
    or c
    out (0xa8),a
    ; ASCII8 MegaROM bank init: $6800=1 ($6000-$7FFF), $7000=2 ($8000-$9FFF),
    ; $7800=3 ($A000-$BFFF, switched at runtime for asset reads).
    ld a,#1
    ld (0x6800),a
    ld a,#2
    ld (0x7000),a
    ld a,#3
    ld (0x7800),a
    ld sp,#0xf380
    ld hl,#0xc000
    ld de,#0xc001
    ld bc,#0x2fff
    ld (hl),#0
    ldir
    ld bc,#l__INITIALIZER
    ld a,b
    or c
    jr z,ready
    ld hl,#s__INITIALIZER
    ld de,#s__INITIALIZED
    ldir
ready:
    call _main
hang:
    jr hang
