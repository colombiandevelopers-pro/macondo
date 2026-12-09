; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; ColecoVision cartridge header and freestanding SDCC startup.
; BIOS enters the cartridge at $800a. VDP interrupts remain disabled.
.module crt_coleco
.globl _main, s__INITIALIZER, l__INITIALIZER, s__INITIALIZED
.area _HEADER (ABS)
.org 0x8000
    .db 0x55,0xaa
    .dw 0x0000,0x0000,0x0000,0x0000
    .dw boot
    jp return_irq
    jp return_irq
    jp return_irq
    jp return_irq
    jp return_irq
    jp return_irq
    jp return_irq
    jp return_nmi
return_irq:
    ret
return_nmi:
    retn
.org 0x8040
boot:
    di
    ld sp,#0x7400
    ld hl,#0x7000
    ld de,#0x7001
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
