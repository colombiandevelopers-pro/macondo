/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

/* Super A'Can cartridge startup. The cartridge ROM is mapped at 0x000000
 * (big-endian 16-bit bus) and starts with the 68000 exception vectors.
 * Work RAM is 64 KiB at 0xFC0000 (mirrored up to 0xFFFFFF); the stack grows
 * down from its end. _start masks interrupts, copies .data from ROM, clears
 * .bss and enters maco_run. The vertical blank NMI (level 7, enabled by the
 * backend through VDP register 0x1F0) only bumps sc_vblank_count. GPL-2.0. */
    .section .vectors,"a"
    .long   0x00FD0000          /* initial SSP: end of work RAM */
    .long   _start
    .rept   29
    .long   sc_default_exception
    .endr
    .long   sc_vblank_handler   /* 31: level 7 autovector (VBL) */
    .rept   32
    .long   sc_default_exception
    .endr

    .section .text.start,"ax"
    .globl  _start
_start:
    move.w  #0x2700,%sr
    movea.l #0x00FD0000,%sp
    lea     __data_load,%a0
    lea     __data_start,%a1
    lea     __data_end,%a2
1:  cmpa.l  %a2,%a1
    bcc.s   2f
    move.b  (%a0)+,(%a1)+
    bra.s   1b
2:  lea     __bss_start,%a0
    lea     __bss_end,%a1
    moveq   #0,%d0
3:  cmpa.l  %a1,%a0
    bcc.s   4f
    move.b  %d0,(%a0)+
    bra.s   3b
4:  jsr     maco_run
5:  bra.s   5b

    .globl  sc_vblank_handler
sc_vblank_handler:
    addq.w  #1,sc_vblank_count
    tst.w   0x00F00000          /* acknowledge the VDP interrupt flags */
    rte

    .globl  sc_default_exception
sc_default_exception:
    rte

    .section .bss
    .align  2
    .globl  sc_vblank_count
sc_vblank_count:
    .space  2
