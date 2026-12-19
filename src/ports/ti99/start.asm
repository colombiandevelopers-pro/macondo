* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2
* Native TI-99/4A cartridge startup for a 16 KiB paged (2 x 8 KiB) PCB.
* Bank 0 carries the console header, startup, game/runtime code and core data.
* Bank 1 carries the VDP backend and SN94624 audio driver; the fixed switch
* trampolines at >7F00 exchange control between banks while sharing the 32 KiB
* expansion RAM (>2000..>3FFF) for code and variables. The standard 32 KiB
* console RAM upgrade must be enabled (it provides >2000..>3FFF).

        .text
        .global _start

        .byte 0xAA,0x01
        .word 0x0000
        .word 0x0000
        .word program_record
        .word 0x0000
program_record:
        .word 0x0000
        .word _start
        .byte 7
        .ascii "MACONDO"
        .even

_start:
        limi    0
        lwpi    >8300
        li      sp, >3FF0
        li      r1, __data_start
        li      r2, __data_end
        li      r3, __data_load
dloop:
        c       r1, r2
        jeq     ddone
        movb    *r3+, *r1+
        jmp     dloop
ddone:
        clr     r0
        li      r1, __bss_start
        li      r2, __bss_end
bloop:
        c       r1, r2
        jeq     bdone
        movb    r0, *r1+
        jmp     bloop
bdone:
* Clear the bank 1 BSS window (its own link starts at >3000).
        li      r1, >3000
        li      r2, >3F00
r1loop:
        c       r1, r2
        jeq     r1done
        movb    r0, *r1+
        jmp     r1loop
r1done:
        bl      @main
        jmp     $

        .section .tramp0_enter,"ax"
        clr @>6002
        .section .tramp0_exit,"ax"
        b *r11
