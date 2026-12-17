; Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

; MSX1 cartridge startup for SDCC/ASxxxx.
; The 16-byte "AB" header is emitted by tools/build_port.py at $4000; the
; linker places _CODE at $4010 so the BIOS jumps straight into boot.
.module crt_msx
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
    ; A 32 KiB cartridge spans 0x4000-0xBFFF. C-BIOS/MSX BIOS scans the ROM
    ; through page 1 (0x4000-0x7FFF); mirror that primary slot into page 2
    ; (0x8000-0xBFFF) before calling code placed above 0x7FFF.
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
    ld sp,#0xf380
    ; Initialised data lives at $c000; clear enough RAM for BSS + arrays.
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
