; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; Freestanding SG-1000 startup for SDCC/ASxxxx. 1 KiB physical RAM.
.module crt_sg1000
.globl _main, s__INITIALIZER, l__INITIALIZER, s__INITIALIZED
.area _HEADER (ABS)
.org 0x0000
    di
    jp boot
.org 0x0038
    reti
.org 0x0066
    retn
.org 0x0080
boot:
    ld sp,#0xc400
    ld hl,#0xc000
    ld de,#0xc001
    ld bc,#0x03ff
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
